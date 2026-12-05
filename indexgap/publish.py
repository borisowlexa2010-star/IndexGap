# -*- coding: utf-8 -*-
"""
Шаг «техническая обвязка»: sitemap и сообщение поисковикам об изменениях.

Две вещи, которые на конвейере из сотен страниц ломаются предсказуемо:

  * sitemap. Лимит — 50 000 URL и 50 МБ на файл, поэтому нужен индекс и шардинг.
    И lastmod: если он проставляется датой сборки, то у всех страниц он одинаков
    и бесполезен. Здесь lastmod меняется только когда реально изменился текст.

  * IndexNow. Отправлять весь sitemap на каждый деплой — расход краул-квоты
    впустую. Отправляется только то, что изменилось по содержимому,
    и только то, что вообще индексируемо.

Главный урок аудита: **состояние sitemap и состояние отправки — разные вещи.**
Сборка sitemap раньше пересобирала манифест с нуля и стирала отметки
об отправке, поэтому после каждой сборки в IndexNow уезжал весь сайт.
Теперь запись в манифест только дополняет существующую.
"""

from __future__ import annotations

import json
import os
import re
from datetime import date
from urllib.parse import urlparse

from . import refdata
from .core import USER_AGENT, SourceError, no_redirect_opener, url_key, write_file
from .i18n import tr


def escape(data: str) -> str:
    """
    То же, что `xml.sax.saxutils.escape`: &, < и > для текста XML.

    Свой — потому что `xml.sax.saxutils` при импорте тянет urllib.request
    (а с ним http.client, ssl и email), и офлайновый `check` платил за сеть.
    """
    return data.replace("&", "&amp;").replace(">", "&gt;").replace("<", "&lt;")

MAX_URLS_PER_FILE = 45000          # запас к лимиту 50 000
MAX_BYTES_PER_FILE = 50_000_000    # запас к лимиту 50 МБ (52 428 800 байт)
MAX_LOC_LENGTH = 2048              # адрес длиннее протокол не принимает
# Эндпоинт и лимит батча — из `indexgap/data/indexnow.json` (FAQ indexnow.org):
# протокол принимает до 10 000 адресов в одном запросе, больше — не бывает.
INDEXNOW_BATCH = min(int(refdata.load("indexnow.json")["batch_limit"]), 10000)
INDEXNOW_ENDPOINT = refdata.load("indexnow.json")["endpoint"]

KEY_RE = re.compile(r"^[A-Za-z0-9-]{8,128}$")
# Переменная, из которой `indexnow push --source manifest` берёт ключ без --key (через `keys.get`).
KEY_ENV = "INDEXNOW_KEY"


def check_key(key: str) -> str:
    """
    Ключ протокола становится именем файла в корне сайта, поэтому он обязан
    быть безобидным. Раньше в него можно было передать путь с `../`.

    Исключение — `SourceError`, а не `ValueError`: текст сообщения написан
    для человека, и он должен доходить до него без питоновского стека.
    """
    key = (key or "").strip()
    if not KEY_RE.match(key):
        raise SourceError(
            tr("Ключ IndexNow — это 8–128 символов из латиницы, цифр и дефиса, которые ты придумываешь сам (например uuid без скобок).\n    Он же станет именем файла в корне сайта: /<ключ>.txt"))
    return key


def _days_between(a: str, b: str) -> int:
    try:
        return abs((date.fromisoformat(b) - date.fromisoformat(a)).days)
    except (ValueError, TypeError):
        return 0


DRAFT_STATUSES = {"draft", "черновик", "todo", "wip", "unpublished"}


def is_draft(page, today: str = None) -> bool:
    """
    Черновик на языке своего генератора.

    `status: draft` ставит сам пакет, но у генераторов свои слова: Hugo пишет
    `draft: true`, Jekyll — `published: false`, и оба не собирают страницу с
    датой публикации в будущем. Раньше понималось только первое, и черновики
    Hugo уезжали в sitemap и в IndexNow.

    Поле `date` сюда не входит намеренно: у события это дата события, и
    будущее событие — как раз то, что нужно показать поисковику.
    """
    meta = {str(k).lower().replace("-", "_"): v for k, v in (page.meta or {}).items()}
    if str(meta.get("status", "")).strip().lower() in DRAFT_STATUSES:
        return True
    if str(meta.get("draft", "")).strip().lower() in ("true", "yes", "1"):
        return True
    if str(meta.get("published", "")).strip().lower() in ("false", "no", "0"):
        return True
    today = today or date.today().isoformat()
    for key in ("publishdate", "publish_date"):
        value = str(meta.get(key, "")).strip().strip("'\"")[:10]
        if re.match(r"^\d{4}-\d{2}-\d{2}$", value) and value > today:
            return True
    return False


_ISO_DAY = re.compile(r"(\d{4}-\d{2}-\d{2})")


def _day(value) -> str:
    """Дата `YYYY-MM-DD` из ISO-строки или даты по RFC 822 — или пустая строка."""
    text = str(value or "").strip().strip("'\"")
    found = _ISO_DAY.match(text)
    if found:
        return found.group(1)
    try:
        from email.utils import parsedate_to_datetime
        return parsedate_to_datetime(text).date().isoformat()
    except (TypeError, ValueError, IndexError, OverflowError):
        return ""


def is_expired(page, today: str = None) -> bool:
    """
    Страница, срок которой вышел.

    Hugo не публикует страницу с `expiryDate` (он же `unpublishDate`) в
    прошлом, а `<meta name="robots" content="unavailable_after: …">` просит
    поисковик убрать её из выдачи после даты. Обе раньше уезжали в sitemap.
    Сегодняшняя дата истёкшей не считается: часовой пояс неизвестен.
    """
    today = today or date.today().isoformat()
    meta = {str(k).lower().replace("-", "_"): v for k, v in (page.meta or {}).items()}
    for key in ("expirydate", "expiry_date", "unpublishdate", "unpublish_date"):
        day = _day(meta.get(key, ""))
        if day and day < today:
            return True
    # Дата по RFC 822/850 сама содержит запятую (`Mon, 21 Sep 2020 …`), а
    # директивы robots делятся запятыми: значение берётся по кускам, пока не
    # прочитается.
    robots = page.robots or ""
    for found in re.finditer(r"(?:^|,)\s*unavailable_after\s*:", robots, re.I):
        rest = robots[found.end():].split(",")
        day = ""
        for n in range(1, min(len(rest), 3) + 1):
            day = _day(",".join(rest[:n]))
            if day:
                break
        if day and day < today:
            return True
    return False


def indexable(page, origin: bool = True) -> bool:
    """
    Страница, которую вообще имеет смысл показывать поисковику. `origin=False`
    не считает закрытием canonical на `http://`/`www.`-версию самой страницы.
    """
    if page.noindex:
        return False
    if is_expired(page):
        return False
    # Черновик не публикуется. Раньше страница со `status: draft` спокойно
    # уезжала и в sitemap, и в очередь IndexNow: проверка смотрела только
    # на noindex и canonical, а `status` ставит в каждую заготовку сам пакет.
    if is_draft(page):
        return False
    # Заглушка-редирект — не страница: поисковик видит то, куда она ведёт.
    from .checks import redirect_target
    if redirect_target(page):
        return False
    if page.canonical:
        # Сравнение по ключу: относительный canonical `/visa/` — это та же
        # страница, а не «другая». Раньше такие страницы молча выпадали
        # из sitemap, хотя с ними всё в порядке.
        # Canonical на `http://` или `www.`-версию — другой адрес, хотя ключ
        # тот же (`core._settle_canonical_origins`).
        return (url_key(page.canonical) == page.key
                and not (origin and page.__dict__.get("_canonical_origin")))
    return True


_SHARD_NAME = re.compile(r"^sitemap-\d+\.xml$")
_LASTMOD = re.compile(r"^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})?)?$")


def ascii_url(url: str) -> str:
    """
    Адрес с хостом в punycode: протокол sitemap требует URL по RFC 3986, а
    путь и так закодирован. `https://пример.example/` → `https://xn--e1afmkfd.example/`.
    """
    parts = urlparse(url)
    host = parts.hostname or ""
    if not host or host.isascii():
        return url
    try:
        encoded = host.encode("idna").decode("ascii")
    except UnicodeError:
        return url
    netloc = parts.netloc
    at = netloc.rfind("@") + 1
    rest = netloc[at:]
    port = rest[len(rest.split(":")[0]):] if not rest.startswith("[") else ""
    return parts._replace(netloc=netloc[:at] + encoded + port).geturl()


def _shard_loc(base_url: str, public_prefix: str, name: str) -> str:
    from urllib.parse import quote
    # Префикс — путь на сайте: пробел и кириллица в <loc> кодируются, как в
    # адресах страниц.
    prefix = quote((public_prefix or "").strip("/"), safe="/%-._~!$&'()*+,;=:@")
    parts = [ascii_url(base_url).rstrip("/")]
    if prefix:
        parts.append(prefix)
    parts.append(name)
    return "/".join(parts)


def _rekeyed(manifest: dict, pages: list) -> dict:
    """
    Манифест, в котором записи стоят под нынешними адресами страниц.

    Запись ищется по ключу адреса, а не по строке: `/a/` и `/a` — одна
    страница. Форма адреса может смениться (страница стала объявлять canonical
    без слэша, обновился пакет), и запись под прежней формой терять нельзя:
    вместе с ней теряются `lastmod` и отметка об отправке.
    """
    manifest = dict(manifest or {})
    current = {p.key: p.url for p in pages}
    for url in [u for u in manifest if not u.startswith("_")]:
        now = current.get(url_key(url))
        if now and now != url:
            entry = manifest.pop(url)
            manifest.setdefault(now, entry)
    return manifest


def same_content(stored, page) -> bool:
    """
    Записанный в манифест хэш описывает нынешнее содержимое страницы.

    Хэш без префикса версии записан пакетом до 1.30 и сверяется по старому
    правилу: иначе обновление пакета пометило бы изменившимся весь сайт —
    `lastmod` сегодня у каждой страницы и весь сайт в очереди IndexNow.
    """
    if not isinstance(stored, str) or not stored:
        return False
    if stored == page.content_hash:
        return True
    # Страница без старого хэша (своя обёртка над Page) — сверять не с чем.
    legacy = getattr(page, "legacy_content_hash", None)
    return ":" not in stored and legacy is not None and stored == legacy


def _upgrade_entry(entry: dict, page) -> None:
    """Старый хэш, который ещё совпадает, тихо заменяется новым — тем же содержимым."""
    for field in ("hash", "notified"):
        stored = entry.get(field)
        if isinstance(stored, str) and stored != page.content_hash \
                and same_content(stored, page):
            entry[field] = page.content_hash


def upgrade_hashes(manifest: dict, pages: list) -> tuple:
    """
    Копия манифеста, где совпадающие хэши версии 1 переведены на версию 2.

    Не совпавший старый хэш остаётся как есть: страница действительно
    изменилась, и это должны увидеть sitemap и indexnow push. Возвращает манифест
    и число обновлённых записей.
    """
    manifest = _rekeyed(manifest, pages)
    count = 0
    for p in pages:
        entry = manifest.get(p.url)
        if isinstance(entry, dict):
            entry = dict(entry)
            _upgrade_entry(entry, p)
            if entry != manifest[p.url]:
                manifest[p.url] = entry
                count += 1
    return manifest, count


def _out_key(out_dir: str, base_dir: str = None) -> str:
    """
    Каталог вывода так, как он записывается в манифест: относительно каталога
    манифеста, а не абсолютным путём — манифест коммитят, и в CI checkout
    лежит в другом месте.
    """
    base = os.path.abspath(base_dir or os.getcwd())
    try:
        rel = os.path.relpath(os.path.abspath(out_dir), base)
    except ValueError:                     # другой диск в Windows
        rel = os.path.abspath(out_dir)
    return rel.replace(os.sep, "/")


def _own_files(out_dir: str, manifest: dict, base_dir: str = None) -> list:
    """
    Имена файлов, которые пакет записал именно в этот каталог.

    Раньше в манифесте хранились только имена (`_shards`), без каталога, и
    sitemap.xml, записанный в любой другой --out-dir, делал «своим» каждый
    sitemap.xml — а sitemap-1.xml из чужой папки удалялся как устаревший шард.
    Манифест прошлых версий без `_outputs` читается по-старому.
    """
    manifest = manifest or {}
    outputs = manifest.get("_outputs")
    if isinstance(outputs, dict):
        listed = outputs.get(_out_key(out_dir, base_dir))
    else:
        listed = manifest.get("_shards")
    if not isinstance(listed, list):
        return []
    return [name for name in listed if isinstance(name, str)]


def foreign_sitemap(out_dir: str, manifest: dict, base_dir: str = None) -> str:
    """
    Путь к sitemap.xml, который написал не пакет, — или пустая строка.

    Своим файл считается, если он записан в манифесте за этим каталогом: пакет
    заносит туда всё, что создаёт. Файл без записи — чужой, и молча заменять
    его нельзя.
    """
    path = os.path.join(out_dir, "sitemap.xml")
    if not os.path.isfile(path):
        return ""
    if "sitemap.xml" in _own_files(out_dir, manifest, base_dir):
        return ""
    return path


def build_sitemap(pages: list, out_dir: str, base_url: str,
                  manifest: dict = None, today: str = None,
                  public_prefix: str = "", base_dir: str = None,
                  force: bool = False) -> dict:
    """
    Пишет sitemap.xml (или sitemap.xml-индекс + шарды) в out_dir.

    Шард `sitemap-N.xml`, который уже лежит в out_dir и не записан в манифесте
    за этим каталогом, — чужой: без `force` сборка отказывается (SourceError),
    ничего не записав.

    `public_prefix` — путь, по которому шарды будут доступны на сайте, если
    out_dir не совпадает с корнем публикации. Без него индекс ссылается
    на корень, файлы лежат в подпапке, и ни один URL не доезжает.

    Манифест дополняется, а не переписывается: поле `notified` принадлежит
    команде indexnow push и не должно исчезать при сборке sitemap.

    `base_dir` — каталог манифеста: относительно него записывается, в какой
    каталог легли файлы.
    """
    today = today or date.today().isoformat()
    manifest = _rekeyed(manifest, pages)
    included = sorted([p for p in pages if indexable(p)], key=lambda p: p.url)

    new_manifest = {k: dict(v) for k, v in manifest.items()
                    if isinstance(v, dict) and not str(k).startswith("_")}
    live = {p.url for p in pages}
    # Записи удалённых страниц не копятся вечно: на каталоге с ротацией
    # манифест разрастался до тысяч мёртвых URL, а «Пропало: 1530»
    # в каждом прогоне превращалось в шум. Держим месяц — на случай,
    # если страницу вернут, — и убираем.
    for url, entry in list(new_manifest.items()):
        if url in live:
            entry.pop("missing_since", None)
            continue
        since = entry.get("missing_since") or today
        if _days_between(since, today) > 30:
            del new_manifest[url]
        else:
            entry["missing_since"] = since
    entries = []
    for p in included:
        h = p.content_hash
        prev = manifest.get(p.url)
        prev = prev if isinstance(prev, dict) else {}
        lastmod = prev.get("lastmod") if same_content(prev.get("hash"), p) else None
        # Дата из манифеста попадает в XML как есть — значит, это должна быть
        # дата, а не что угодно, что туда вписали.
        if not (isinstance(lastmod, str) and _LASTMOD.match(lastmod)):
            lastmod = today
        entry = dict(prev)
        # Совпавшая по старому правилу отметка об отправке переходит на новый
        # хэш: indexnow push не должен считать страницу изменившейся из-за версии.
        _upgrade_entry(entry, p)
        # Вернувшаяся страница забывает дату исчезновения. Раньше она её
        # хранила, и при следующем исчезновении запись удалялась сразу —
        # вместе с lastmod и отметкой об отправке.
        entry.pop("missing_since", None)
        entry["hash"] = h
        entry["lastmod"] = lastmod
        new_manifest[p.url] = entry
        entries.append((p.url, lastmod))

    os.makedirs(out_dir, exist_ok=True)
    written = []

    head = ['<?xml version="1.0" encoding="UTF-8"?>',
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    rows = [f"  <url><loc>{escape(ascii_url(url))}</loc><lastmod>{escape(lastmod)}</lastmod></url>"
            for url, lastmod in entries]

    def write_urlset(path, chunk):
        lines = list(head) + [row for _entry, row in chunk]
        lines.append("</urlset>")
        write_file(path, "\n".join(lines) + "\n")
        written.append(path)

    # Старые шарды от прошлой, более крупной сборки нужно убрать: иначе
    # поисковик продолжит ходить по файлам с несуществующими URL.
    # Но убирать можно ТОЛЬКО то, что пакет создал сам и записал в манифест:
    # поиск по маске сносил чужие sitemap-news.xml и sitemap-images.xml.
    # И только по имени, которое пакет сам даёт шардам: манифест из чужого
    # репозитория называл «шардом» `../../что-угодно`, и файл удалялся.
    # И только из того каталога, куда пакет их записал: имя без каталога
    # удаляло sitemap-1.xml чужой утилиты в другом --out-dir.
    stale = {os.path.join(out_dir, name)
             for name in _own_files(out_dir, manifest, base_dir)
             if _SHARD_NAME.match(name)}

    # Шард режется и по числу адресов, и по размеру: длинные кириллические
    # адреса в процент-кодировании давали 58 МБ в одном файле при 45 000 URL.
    shards, chunk, size = [], [], 0
    budget = MAX_BYTES_PER_FILE - sum(len(line) + 1 for line in head) - len("</urlset>\n")
    for entry, row in zip(entries, rows):
        weight = len(row.encode("utf-8")) + 1
        if chunk and (len(chunk) >= MAX_URLS_PER_FILE or size + weight > budget):
            shards.append(chunk)
            chunk, size = [], 0
        chunk.append((entry, row))
        size += weight
    shards.append(chunk)

    own = set(_own_files(out_dir, manifest, base_dir))
    foreign = [os.path.join(out_dir, f"sitemap-{i}.xml") for i in range(1, len(shards) + 1)
               if len(shards) > 1 and f"sitemap-{i}.xml" not in own
               and os.path.exists(os.path.join(out_dir, f"sitemap-{i}.xml"))]
    if foreign and not force:
        raise SourceError(tr(
            "{a0} уже существует, и написал его не indexgap. Заменять без спроса не "
            "стал.\n    Если заменить нужно — добавь --force; если нет — укажи другой "
            "каталог через --out-dir.", a0=foreign[0]))

    if len(shards) == 1:
        write_urlset(os.path.join(out_dir, "sitemap.xml"), shards[0])
    else:
        for i, chunk in enumerate(shards, 1):
            path = os.path.join(out_dir, f"sitemap-{i}.xml")
            write_urlset(path, chunk)
            stale.discard(path)
        index_lines = ['<?xml version="1.0" encoding="UTF-8"?>',
                       '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
        for i, chunk in enumerate(shards, 1):
            loc = _shard_loc(base_url, public_prefix, f"sitemap-{i}.xml")
            newest = max(lastmod for (_url, lastmod), _row in chunk)
            index_lines.append(
                f"  <sitemap><loc>{escape(loc)}</loc><lastmod>{newest}</lastmod></sitemap>")
        index_lines.append("</sitemapindex>")
        path = os.path.join(out_dir, "sitemap.xml")
        write_file(path, "\n".join(index_lines) + "\n")
        written.append(path)

    removed = []
    for path in sorted(stale):
        if os.path.basename(path) == "sitemap.xml":
            continue
        try:
            os.remove(path)
            removed.append(path)
        except OSError:
            pass
    names = sorted(os.path.basename(p) for p in written)
    new_manifest["_shards"] = names
    # Сколько адресов ушло в sitemap: следующий прогон сравнит, не обвалился ли он.
    new_manifest["_included"] = len(entries)
    outputs = manifest.get("_outputs")
    outputs = {k: v for k, v in outputs.items() if isinstance(v, list)} \
        if isinstance(outputs, dict) else {}
    outputs[_out_key(out_dir, base_dir)] = names
    new_manifest["_outputs"] = outputs

    return {
        "manifest": new_manifest,
        "files": written,
        "removed": removed,
        "included": len(entries),
        "excluded": len(pages) - len(entries),
        "drafts": sorted(p.url for p in pages if is_draft(p)),
        "too_long": [url for url, _ in entries if len(url) >= MAX_LOC_LENGTH],
        "shards": len(shards) if len(shards) > 1 else 0,
    }


def diff_changed(pages: list, manifest: dict) -> dict:
    """
    Что изменилось с прошлой ОТПРАВКИ — по содержимому, не по дате файла.

    Сравнение идёт с полем `notified`, а не с `hash`: сборка sitemap обновляет
    `hash` и не должна при этом «съедать» очередь на отправку.
    """
    manifest = _rekeyed(manifest, pages)
    new, changed, unchanged = [], [], []
    for p in pages:
        if not indexable(p):
            continue
        entry = manifest.get(p.url)
        prev = entry.get("notified") if isinstance(entry, dict) else None
        if prev is None:
            new.append(p.url)
        elif not same_content(prev, p):
            changed.append(p.url)
        else:
            unchanged.append(p.url)
    known = {u for u in manifest if not u.startswith("_")}
    removed = sorted(known - {p.url for p in pages})
    return {"new": sorted(new), "changed": sorted(changed),
            "unchanged": sorted(unchanged), "removed": removed}


def mark_notified(manifest: dict, pages: list, urls: list) -> dict:
    """Отмечает успешно отправленные URL. Вызывается только после реальной отправки."""
    # Раз манифест всё равно пишется, совпавшие старые хэши переходят на новые.
    manifest, _count = upgrade_hashes(manifest, pages)
    by_url = {p.url: p for p in pages}
    for url in urls:
        page = by_url.get(url)
        if page is None:
            continue
        entry = dict(manifest.get(url) or {})
        entry["notified"] = page.content_hash
        manifest[url] = entry
    return manifest


def write_key_file(out_dir: str, key: str) -> str:
    """Файл подтверждения владения, который требует протокол."""
    key = check_key(key)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{key}.txt")
    # Файл публичный по протоколу: права по umask, внутри только сам ключ.
    # Запись не идёт сквозь ссылку, подложенную под именем файла ключа.
    write_file(path, key)
    return path


def _open(req, timeout: int = 30):
    """
    Запрос без следования редиректам.

    Редирект на POST выполнять нельзя: urllib превратил бы его в GET, получил
    бы 200 от какой-нибудь страницы — и адреса отметились бы отправленными,
    хотя не отправлено ничего.
    """
    return no_redirect_opener().open(req, timeout=timeout)


def submit_indexnow(urls: list, base_url: str, key: str,
                    key_location: str = None, dry_run: bool = True,
                    timeout: int = 30) -> dict:
    """
    Отправляет URL батчами. По умолчанию dry_run — ничего не шлёт, только показывает,
    что ушло бы: на конвейере ошибиться и залить мусор проще, чем кажется.

    Возвращает и результаты батчей, и список реально принятых URL. Раньше отказ
    на середине обнулял всю очередь, включая подтверждённые батчи, — и они
    уезжали повторно на следующем запуске.
    """
    import urllib.error
    import urllib.request
    key = check_key(key)
    host = urlparse(base_url).netloc
    key_location = key_location or f"{base_url.rstrip('/')}/{key}.txt"
    results, accepted, pending = [], [], False

    for i in range(0, len(urls), INDEXNOW_BATCH):
        batch = urls[i:i + INDEXNOW_BATCH]
        payload = {"host": host, "key": key, "keyLocation": key_location, "urlList": batch}
        if dry_run:
            results.append({"batch": len(batch), "status": "dry-run", "sample": batch[:3]})
            continue
        req = urllib.request.Request(
            INDEXNOW_ENDPOINT,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json; charset=utf-8",
                     "User-Agent": USER_AGENT},
            method="POST",
        )
        try:
            with _open(req, timeout) as resp:
                result = {"batch": len(batch), "status": resp.status}
                if 200 <= resp.status < 300:
                    accepted.extend(batch)
                if resp.status == 202:
                    # Принято, но ключ ещё не проверен: если файл ключа не
                    # откроется, адреса обработаны не будут.
                    pending = True
                    result["error"] = tr("принято, ключ ещё проверяется — убедись, "
                                         "что файл ключа открывается по своему адресу")
                results.append(result)
        except urllib.error.HTTPError as e:
            results.append({"batch": len(batch), "status": e.code,
                            "error": _explain_indexnow(e.code)})
            # Ошибка ключа или формата повторится на каждом батче — смысла
            # долбить сервер двадцатью заведомо провальными запросами нет.
            if e.code in (400, 403, 422, 429) or e.code >= 500 or 300 <= e.code < 400:
                results.append({"batch": 0, "status": "stopped",
                                "error": tr("остановился, чтобы не усугублять; принятые батчи сохранены")})
                break
        except Exception as e:                       # noqa: BLE001
            # urlopen оборачивает в URLError не всё: таймаут чтения прилетает
            # голым TimeoutError, обрыв keep-alive — RemoteDisconnected,
            # и раньше они уносили наружу весь результат вместе с уже
            # подтверждёнными батчами.
            reason = getattr(e, "reason", e)
            results.append({"batch": len(batch), "status": "network",
                            "error": f"{type(e).__name__}: {reason}"})
            break
    return {"results": results, "accepted": accepted, "pending": pending}


def _explain_indexnow(code: int) -> str:
    return {
        400: tr("неверный формат запроса"),
        403: tr("ключ не найден по keyLocation — проверь, что файл лежит в корне и доступен"),
        422: tr("URL не принадлежат указанному host, либо ключ не совпадает"),
        429: tr("слишком часто — притормози и повтори позже"),
        301: tr("сервер перенаправил запрос — ничего не отправлено"),
        302: tr("сервер перенаправил запрос — ничего не отправлено"),
        307: tr("сервер перенаправил запрос — ничего не отправлено"),
        308: tr("сервер перенаправил запрос — ничего не отправлено"),
    }.get(code, tr("неизвестная ошибка"))
