# -*- coding: utf-8 -*-
"""
Сверка трёх множеств — ответ на вопрос «конвейер отработал, а трафика нет, почему».

    сгенерировано  →  попало в sitemap  →  попало в индекс  →  даёт показы

Каждый переход теряет страницы, и потери на разных переходах лечатся по-разному.
Без этой воронки причина не видна: в интерфейсе Search Console страницы просто
«обнаружены, но не проиндексированы», без объяснения.

Данные берутся из выгрузок, а не из API: никаких ключей и подписок. Панель
вебмастера — прямой источник, но её нет не у всех, поэтому читаются и выгрузки
из Ahrefs, Semrush, Screaming Frog, Sitebulb, GA4, Matomo и других — в CSV,
XLSX, JSON или просто списком адресов. Что каждый источник доказывает, а что
нет, разбирает `sources.py`, и подпись шага воронки меняется вместе
с источником: «хотя бы в одном индексе» и «известно Ahrefs» — разные строки.

Три вещи, исправленные после аудита:

  * **сравнение по ключу URL.** Search Console экспортирует кириллические
    адреса в процент-кодировании, и раньше ни один из них не сходился
    с адресом страницы: воронка показывала «в индексе 0» на живом сайте;
  * **никакого молчаливого нуля.** Нечитаемый sitemap рисовал «потеряно всё»,
    а неопознанная колонка URL просто убирала раздел индексации из отчёта.
    Теперь и то и другое — явное сообщение;
  * **экспорт «Страницы» из Search Console — это отчёт о показах**, а не
    об индексации. Страница в индексе без показов туда не попадает, и на новом
    сайте воронка систематически завышает потери. Об этом сказано вслух.
"""

from __future__ import annotations

import os
import re
from collections import Counter

from . import sources
from .core import url_key, SourceError, lazy_re, strip_www
from .crawlers import origin
from .i18n import tr

SITEMAP_NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"


def _keys(urls) -> set:
    return {url_key(u) for u in urls if u}


# Сколько sitemap-файлов читается за один прогон. Индекс с чужого сервера
# решает, сколько запросов сделает пакет; без потолка один адрес превращался
# в девятьсот запросов, а на глубине три — в десятки тысяч.
MAX_SITEMAPS = 200


def _host(url: str) -> str:
    from urllib.parse import urlsplit
    return strip_www((urlsplit(url).netloc or "").lower())


def _fetch_sitemap(source: str) -> bytes:
    """Байты sitemap с диска или по сети. Любая беда — SourceError словами."""
    import http.client
    import urllib.error
    import urllib.request
    from . import core
    if source.startswith(("http://", "https://")):
        from urllib.parse import quote
        # Пробел или кириллица в адресе роняли http.client раньше запроса.
        url = quote(source, safe=":/?&=%#+,;@~-._!$'()*[]")
        try:
            with urllib.request.urlopen(core.request(url), timeout=30) as resp:
                data = resp.read(core.MAX_INPUT_BYTES + 1)
        except urllib.error.HTTPError as exc:
            raise SourceError(tr("{a0} отдал {a1}", a0=source, a1=exc.code))
        except (urllib.error.URLError, http.client.HTTPException,
                OSError, ValueError) as exc:
            raise SourceError(tr("{a0} не читается: {a1}", a0=source, a1=exc))
    else:
        if not os.path.exists(source):
            raise SourceError(tr("файл {a0} не найден", a0=source))
        # Каталог, именованный канал или /dev/zero файлом не считаются:
        # чтение из них либо падает, либо не кончается.
        if not os.path.isfile(source):
            raise SourceError(tr("{a0} — не обычный файл", a0=source))
        if core.too_big(os.path.getsize(source)):
            raise SourceError(tr("{a0}: больше {a1} МБ — читать не стал", a0=source,
                                 a1=core.MAX_INPUT_BYTES // (1024 * 1024)))
        try:
            with open(source, "rb") as fh:
                data = fh.read()
        except OSError as exc:
            raise SourceError(tr("{a0} не читается: {a1}", a0=source, a1=exc))
    if core.too_big(len(data)):
        raise SourceError(tr("{a0}: больше {a1} МБ — читать не стал", a0=source,
                             a1=core.MAX_INPUT_BYTES // (1024 * 1024)))
    if data[:2] == b"\x1f\x8b":
        try:
            data = core.gunzip(data)
        except SourceError as exc:
            raise SourceError(f"{source}: {exc}")
    return data


def _child_sitemap(source: str, loc: str, shared=()) -> tuple:
    """
    Куда идти за дочерним файлом индекса: (источник, ошибка).

    Индекс не выбирает, что пакету читать. Индекс из сети ведёт только на свой
    же хост и только по http(s): иначе чужой sitemap называл дочерним локальный
    путь, и тот читался, или адрес во внутренней сети, и туда уходил запрос.
    Индекс с диска ищет дочерние файлы рядом с собой — по пути из адреса
    (`/en/sitemap.xml` → `en/sitemap.xml`), потом по имени — и не выходит за
    свой каталог. По имени — только если это имя у дочерних файлов индекса
    одно: `en/sitemap.xml` и `de/sitemap.xml` (`shared`) по имени не ищутся,
    иначе пропавший `de/` подменялся посторонним `sitemap.xml` рядом.
    """
    from urllib.parse import unquote, urlsplit
    remote = loc.startswith(("http://", "https://"))
    if source.startswith(("http://", "https://")):
        if not remote:
            return "", tr("{a0}: дочерний адрес не http(s), не читается", a0=loc)
        if _host(loc) != _host(source):
            return "", tr("{a0}: дочерний sitemap на другом хосте не читается — "
                          "если он ваш, передайте его отдельным --sitemap", a0=loc)
        return loc, ""
    base = os.path.realpath(os.path.dirname(os.path.abspath(source)))
    me = os.path.realpath(source)
    path = unquote(urlsplit(loc).path if remote else loc).lstrip("/")
    # Путь из адреса привёл к самому индексу — он ссылается на себя. Идти за
    # таким «дочерним» файлом в сеть нельзя: это был бы запрос ради петли.
    if os.path.realpath(os.path.join(base, path)) == me:
        return "", tr("{a0}: индекс ссылается сам на себя", a0=loc)
    candidates = [os.path.join(base, path)]
    if os.path.basename(path) not in shared:
        candidates.append(os.path.join(base, os.path.basename(path)))
    for candidate in candidates:
        real = os.path.realpath(candidate)
        inside = real == base or real.startswith(base + os.sep)
        if inside and real != me and os.path.isfile(real):
            return real, ""
    # Индекс с диска в сеть не ходит: проверка без --live остаётся без сети,
    # а сохранённая копия чужого индекса не выбирает, куда пакету слать запрос.
    # Без этого sitemap.xml из чужого PR посылал запрос из CI на любой адрес,
    # внутренний тоже, и вписывал ответ в отчёт.
    if remote:
        return "", tr("{a0}: дочерний файл не найден рядом с индексом, а в сеть "
                      "индекс с диска не ведёт — передайте его отдельным --sitemap",
                      a0=loc)
    return "", tr("{a0}: дочерний файл не найден рядом с индексом", a0=loc)


def read_sitemap(source: str, _depth: int = 0, _seen: set = None,
                 fetcher=None, _stack: tuple = ()) -> dict:
    """
    Читает sitemap с диска или по URL, разворачивает sitemap-index.

    Возвращает {"urls": [...], "error": "...", "warnings": [...]} — раньше при
    любой ошибке возвращался пустой список, и опечатка в пути выглядела как
    «сайт не попал в sitemap целиком». `warnings` — нарушения протокола,
    из-за которых поисковик может отвергнуть файл; адреса из него читаются.

    `fetcher(source) -> bytes` заменяет чтение: `fetch` так сохраняет каждый
    файл индекса и не идёт за редиректом на чужой хост. Беда — SourceError.
    """
    from .core import parse_xml
    if _depth > 3:
        return {"urls": [], "error": tr("слишком глубокая вложенность sitemap-индексов")}
    _seen = set() if _seen is None else _seen
    key = source if source.startswith(("http://", "https://")) else os.path.realpath(source)
    # Петля — это ошибка, и молчать о ней нельзя: индекс, сославшийся на себя,
    # давал ноль адресов без единого слова, и воронка сообщала, что из sitemap
    # выпал весь сайт. Петля — это файл, который уже читается выше по цепочке;
    # файл, прочитанный раньше по соседней ветке, — просто повтор.
    if key in _stack:
        return {"urls": [], "error": tr("{a0}: индекс ссылается сам на себя", a0=source)}
    if key in _seen:
        return {"urls": [], "error": "", "repeat": True}
    if len(_seen) >= MAX_SITEMAPS:
        return {"urls": [], "error": tr(
            "больше {a0} sitemap-файлов за один прогон — остальные не читались",
            a0=MAX_SITEMAPS)}
    _seen.add(key)
    try:
        data = (fetcher or _fetch_sitemap)(source)
        root = parse_xml(data)
    except SourceError as exc:
        text = str(exc)
        return {"urls": [], "error": text if source in text else f"{source}: {text}"}

    warnings = []
    namespace = root.tag[1:].split("}", 1)[0] if root.tag.startswith("{") else ""
    if namespace.split("://", 1)[-1] != SITEMAP_NS.strip("{}").split("://", 1)[-1]:
        warnings.append(tr(
            "{a0}: корневой элемент не в пространстве имён {a1} ({a2}) — Search Console "
            "отвергает такой файл как «неверное пространство имён»",
            a0=source, a1=SITEMAP_NS.strip("{}"), a2=namespace or tr("не объявлено")))
    tag = root.tag.rsplit("}", 1)[-1]
    if tag == "sitemapindex":
        urls, errors, alternates, repeated, stamps, news = [], [], {}, False, [], []
        locs = []
        for sm in [e for e in root
                   if e.tag.rsplit("}", 1)[-1] == "sitemap"]:
            loc = next((c.text for c in sm
                        if c.tag.rsplit("}", 1)[-1] == "loc" and c.text), "")
            if loc and loc.strip() not in locs:
                locs.append(loc.strip())
        from urllib.parse import unquote, urlsplit
        names = Counter(os.path.basename(unquote(urlsplit(loc).path)) for loc in locs)
        shared = {name for name, n in names.items() if n > 1}
        for loc in locs:
            child, problem = _child_sitemap(source, loc, shared)
            if child:
                result = read_sitemap(child, _depth + 1, _seen, fetcher, _stack + (key,))
                urls.extend(result["urls"])
                stamps.extend(result.get("stamps") or [""] * len(result["urls"]))
                _merge_alternates(alternates, result.get("alternates"))
                warnings += [w for w in result.get("warnings") or () if w not in warnings]
                news += result.get("news") or []
                problem = result["error"]
                repeated = repeated or bool(result.get("repeat"))
            if problem and problem not in errors:
                errors.append(problem)
            if len(_seen) >= MAX_SITEMAPS and problem:
                break
        if not urls and not errors and not repeated:
            errors.append(tr("{a0}: индекс не дал ни одного адреса", a0=source))
        return {"urls": urls, "error": "; ".join(errors[:5]), "alternates": alternates,
                "warnings": warnings, "stamps": stamps, "news": news}

    # Только <url>/<loc>: у <image:loc> и <video:loc> то же имя, и 831
    # картинка каталога виз засчитывалась страницами sitemap.
    urls, alternates, lastmods, stamps, news = [], {}, [], [], []
    for url in root:
        if url.tag.rsplit("}", 1)[-1] != "url":
            continue
        loc = next((el.text.strip() for el in url
                    if el.text and el.tag.rsplit("}", 1)[-1] == "loc"), "")
        if not loc:
            continue
        urls.append(loc)
        own = [el.text.strip() for el in url
               if el.text and el.text.strip() and el.tag.rsplit("}", 1)[-1] == "lastmod"]
        lastmods += own
        stamps.append(own[0] if own else "")
        # hreflang можно объявить и здесь, в `<xhtml:link>`: Google считает
        # sitemap равноправным способом. Раньше эта разметка не читалась, и
        # каждая переведённая страница получала «нет hreflang».
        links = [(el.get("hreflang", "").strip(), el.get("href", "").strip())
                 for el in url
                 if el.tag.rsplit("}", 1)[-1] == "link" and el.get("hreflang")
                 and "alternate" in (el.get("rel") or "").lower()]
        if links:
            _merge_alternates(alternates, {loc: links})
        entry = _news_entry(url)
        if entry is not None:
            news.append(dict(entry, loc=loc))
    if not urls:
        return {"urls": [], "error": tr("{a0}: в файле нет ни одного <loc>", a0=source)}
    warnings += _urlset_warnings(source, urls, lastmods, len(data))
    return {"urls": urls, "error": "", "alternates": alternates, "warnings": warnings,
            "stamps": stamps,
            "news": [{"source": source, "entries": news}] if news else []}


NEWS_NS = "{http://www.google.com/schemas/sitemap-news/0.9}"


def _news_entry(url) -> dict:
    """
    `<news:news>` внутри `<url>` новостного sitemap Google: название и язык
    издания, дата публикации, заголовок. Пустые поля — пустые строки: их
    отсутствие и есть то, о чём скажет проверка. Нет `<news:news>` — None.
    """
    block = next((el for el in url if el.tag == NEWS_NS + "news"), None)
    if block is None:
        return None

    def text(parent, name):
        el = parent.find(NEWS_NS + name) if parent is not None else None
        return (el.text or "").strip() if el is not None else ""

    publication = block.find(NEWS_NS + "publication")
    return {"name": text(publication, "name"), "language": text(publication, "language"),
            "date": text(block, "publication_date"), "title": text(block, "title"),
            "blocks": sum(1 for el in url if el.tag == NEWS_NS + "news")}


# Пределы протокола sitemaps.org для одного файла: файл больше поисковик
# отвергает целиком.
MAX_SITEMAP_URLS = 50000
MAX_SITEMAP_BYTES = 50 * 1024 * 1024
_W3C_DATE = re.compile(r"^(\d{4})(?:-(\d{2})(?:-(\d{2})"
                       r"(?:T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2}))?)?)?$")


def _urlset_warnings(source: str, urls: list, lastmods: list, size: int) -> list:
    """Нарушения протокола в одном `<urlset>`, из-за которых файл или его даты не в счёт."""
    from datetime import date, timedelta
    warnings = []
    if len(urls) > MAX_SITEMAP_URLS or size > MAX_SITEMAP_BYTES:
        warnings.append(tr(
            "{a0}: {a1} адресов, {a2} МБ — больше предела протокола ({a3} адресов и "
            "{a4} МБ на файл). Поисковик может отвергнуть файл целиком: разбей его на "
            "части под sitemap-индексом", a0=source, a1=len(urls),
            a2=round(size / (1024 * 1024), 1), a3=MAX_SITEMAP_URLS,
            a4=MAX_SITEMAP_BYTES // (1024 * 1024)))
    relative = [u for u in urls if not u.lower().startswith(("http://", "https://"))]
    if relative:
        warnings.append(tr(
            "{a0}: {a1} <loc> — не полные адреса ({a2}). Протокол требует адрес со схемой "
            "и хостом, поисковик такие строки пропускает — и здесь они ни с одной "
            "страницей не совпадут", a0=source, a1=len(relative), a2=", ".join(relative[:3])))
    bad, future = [], []
    horizon = (date.today() + timedelta(days=1)).isoformat()
    for value in lastmods:
        found = _W3C_DATE.match(value)
        try:
            day = date(*(int(n or 1) for n in found.groups())).isoformat() if found else ""
        except ValueError:
            day = ""
        if not day:
            bad.append(value)
        elif day > horizon:
            future.append(value)
    if bad:
        warnings.append(tr(
            "{a0}: {a1} <lastmod> — не дата W3C ({a2}): поисковик такие даты не принимает",
            a0=source, a1=len(bad), a2=", ".join(sorted(set(bad))[:3])))
    if future:
        warnings.append(tr(
            "{a0}: {a1} <lastmod> — в будущем ({a2}): поисковик таким датам не верит",
            a0=source, a1=len(future), a2=", ".join(sorted(set(future))[:3])))
    # Одна дата сборки у всех адресов — уже не заметка, а находка `lastmod-fake`
    # (`fake_lastmod`): она нужна и в `check`, и в счёте, и в наряде.
    return warnings


URL_COLUMN_HINTS = sources.URL_COLUMN_HINTS


def read_sitemaps(sources, fetcher=None) -> dict:
    """
    Несколько sitemap-файлов сразу: объединённый список адресов и ошибки по каждому.

    robots.txt на живом сайте объявлял три файла, а принимался один: один давал
    13 адресов, все три — 94, и шаг «в sitemap» занижался всемеро. Сломанный
    файл не прячет остальные — его ошибка называется отдельно.
    """
    if isinstance(sources, str):
        sources = [sources]
    urls, seen, errors, alternates, warnings, dated, news = [], set(), [], {}, [], [], []
    for source in sources or ():
        result = read_sitemap(source, fetcher=fetcher)
        news += result.get("news") or []
        if result.get("error"):
            errors.append(f"{source}: {result['error']}")
        warnings += [w for w in result.get("warnings") or () if w not in warnings]
        for url in result.get("urls") or ():
            if url not in seen:
                seen.add(url)
                urls.append(url)
        _merge_alternates(alternates, result.get("alternates"))
        if result.get("urls"):
            dated.append({"source": source, "built": _built_on(source),
                          "stamps": dict(zip(result["urls"], result.get("stamps") or ()))})
    return {"urls": urls, "errors": errors, "alternates": alternates, "warnings": warnings,
            "lastmods": dated, "news": news}


def _built_on(source: str) -> list:
    """
    Дни, когда файл появился: дата записи файла на диске, а у файла из сети —
    день чтения. Оба часовых пояса, местный и UTC: сборка за полночь по UTC
    не должна прятать совпадение.
    """
    from datetime import datetime, timezone
    when = None
    if not source.startswith(("http://", "https://")):
        try:
            when = os.path.getmtime(source)
        except OSError:
            return []
    moment = (datetime.fromtimestamp(when, timezone.utc) if when is not None
              else datetime.now(timezone.utc))
    return sorted({moment.date().isoformat(), moment.astimezone().date().isoformat()})


# Меньше адресов — и одна дата у всех ничего не значит: сайт из пяти страниц
# честно выкладывают за один день.
FAKE_LASTMOD_MIN = 10
FAKE_LASTMOD_SHARE = 0.9
_MIDNIGHT = re.compile(r"T00:00(?::00(?:\.0+)?)?(?:Z|[+-]00:00)?$")


def _stamp_key(value: str) -> tuple:
    """(значение для сравнения, есть ли время дня): полночь — это голая дата."""
    value = (value or "").strip()
    if "T" not in value or _MIDNIGHT.search(value):
        return value[:10], False
    return value, True


def fake_lastmod(sm: dict, label=None) -> list:
    """
    Находки `lastmod-fake`: у 90% адресов sitemap и больше один и тот же
    <lastmod>, и это либо метка времени до секунды, либо дата, когда файл записан.

    Такой lastmod ставит сборка, а не правка: поисковик перестаёт ему верить и
    не узнаёт по нему, что на самом деле изменилось. Одинаковая голая дата в
    другой день бывает честной — сайт выложен за один день, — и не трогается.
    Меньше `FAKE_LASTMOD_MIN` адресов не оцениваются вовсе.
    """
    label = label or (lambda s: s if "://" in s else os.path.basename(s) or s)
    issues = []
    for item in (sm or {}).get("lastmods") or ():
        stamps = item.get("stamps") or {}
        total = len(stamps)
        keys = [_stamp_key(v) for v in stamps.values() if v]
        if total < FAKE_LASTMOD_MIN or not keys:
            continue
        (value, timed), count = Counter(keys).most_common(1)[0]
        if count < FAKE_LASTMOD_SHARE * total:
            continue
        where = label(item.get("source") or "")
        if timed:
            issues.append(("warning", where, "lastmod-fake", tr(
                "{a0}: у {a1} из {a2} адресов один и тот же <lastmod> {a3} — метка до "
                "секунды, это время сборки, а не правки. Поисковик перестаёт верить таким "
                "датам и не узнаёт по ним, что изменилось", a0=where, a1=count, a2=total,
                a3=value)))
        elif value in (item.get("built") or ()):
            issues.append(("warning", where, "lastmod-fake", tr(
                "{a0}: у {a1} из {a2} адресов <lastmod> {a3} — день, когда записан сам "
                "sitemap: дату ставит сборка, а не правка, и поисковик перестаёт ей "
                "верить. Если сегодня правда изменились почти все страницы (правка "
                "шаблона, первая публикация), находка уйдёт сама", a0=where, a1=count,
                a2=total, a3=value)))
    return issues


def _merge_alternates(into: dict, more) -> None:
    """
    Объединяет hreflang одного адреса из разных <url> и файлов. Поисковик
    складывает их, а `update` оставлял последний: итог зависел от порядка
    --sitemap.
    """
    for loc, links in (more or {}).items():
        have = into.setdefault(loc, [])
        for link in links:
            if link not in have:
                have.append(link)


def apply_sitemap_alternates(pages: list, alternates: dict) -> int:
    """
    Отдаёт страницам hreflang, объявленный в sitemap. Возвращает, скольким.

    Разметка в самой странице сильнее: у страницы со своей разметкой sitemap
    только дополняет её кодами и адресами, которых в ней нет. Тема, которая
    печатает в <head> один `x-default`, иначе прятала весь кластер из sitemap.
    """
    by_key = {url_key(loc): links for loc, links in (alternates or {}).items()}
    given = 0
    for page in pages:
        links = by_key.get(page.key)
        if not links:
            continue
        own = getattr(page, "alternates", None)
        if not own:
            page.alternates = list(links)
            given += 1
            continue
        codes = {code.strip().lower() for code, _ in own}
        extra = [(code, href) for code, href in links if code.strip().lower() not in codes]
        if extra:
            page.alternates = list(own) + extra
            given += 1
    return given


def undeclared_sitemaps(robots_path: str, given) -> list:
    """
    Sitemap-файлы, которые robots.txt объявляет, а сверке не передали.

    Переданный файл узнаётся и по полному адресу, и по имени: скачанная копия
    `sitemap-landings.xml` — тот же файл, что объявлен по адресу.
    """
    if not robots_path:
        return []
    from .aeo import read_robots
    declared = (read_robots(robots_path) or {}).get("sitemaps") or []
    if isinstance(given, str):
        given = [given]
    def name(value):
        return os.path.basename(str(value).split("?")[0].rstrip("/")).lower()
    full = {str(g).rstrip("/") for g in given or ()}
    names = {name(g) for g in given or ()}
    return [s for s in declared
            if s.rstrip("/") not in full and name(s) not in names]


# Файлы, а не страницы: картинка в веб-выдаче — не потерянная страница.
_FILE = re.compile(r"\.(?:webp|png|jpe?g|gif|svg|avif|ico|pdf|zip|mp4|webm|mp3|"
                   r"css|js|json|xml|txt|woff2?)$", re.I)


def foreign_urls(funnel_result: dict, site: str = "") -> dict:
    """
    То, что поисковик знает, а среди страниц сайта нет, — по смыслу.

    Раньше это только считалось. На живом сайте сообщества среди таких адресов были
    тестовый стенд и внутренний GitLab — самое важное в выгрузке, и оно не
    доходило до человека. Чужие хосты, файлы и пропавшие страницы требуют
    разного: закрыть, ничего не делать, перенаправить.
    """
    def host(key):
        return key.lstrip("/").split("/", 1)[0].lower()

    bare = strip_www

    # Печатается и сохраняется адрес, как он стоял в выгрузке, а не ключ
    # сравнения: `//demo.example/rent/nowhere` не откроешь и не найдёшь в панели.
    exported = funnel_result.get("exported") or {}

    def address(key):
        return exported.get(key) or ("https:" + key if key.startswith("//") else key)

    home = bare(host(url_key(site))) if site else ""
    other, files, missing, by_host = [], [], [], {}
    for key in funnel_result.get("indexed_unknown") or ():
        where = bare(host(key))
        path = key.lstrip("/").partition("/")[2]
        if home and where != home:
            other.append(address(key))
            by_host[where] = by_host.get(where, 0) + 1
        elif _FILE.search(path.split("?")[0]):
            files.append(address(key))
        else:
            missing.append(address(key))
    return {"other_hosts": sorted(other), "files": sorted(files),
            "missing": sorted(missing), "by_host": dict(sorted(by_host.items())),
            "exported": dict(funnel_result.get("exported") or {})}


def _probe(url: str, timeout: int = 10) -> tuple:
    """
    (код ответа, заголовки) одного адреса — без следования редиректам.

    Следуй он за 301, перенаправленная страница выглядела бы живой: вернулся
    бы 200 конечного адреса. Представляется именем пакета, как любой его запрос.
    """
    import urllib.error
    from .core import no_redirect_opener, request

    def headers_of(message) -> dict:
        out = dict(message or {})
        # Заголовок может прийти дважды, а dict оставляет один: сервер слал
        # `nofollow` и отдельно `noindex`, и хост считался открытым.
        every = (message.get_all("X-Robots-Tag")
                 if hasattr(message, "get_all") else None)
        if every:
            out["X-Robots-Tag"] = ", ".join(every)
        return out

    opener = no_redirect_opener()
    try:
        response = opener.open(request(url), timeout=timeout)
        headers = headers_of(response.headers)
        # Хост закрывают и тегом в странице. Хватит начала: <meta robots> в <head>.
        if "html" in str(headers.get("Content-Type", "")).lower():
            try:
                headers["_body"] = response.read(65536).decode("utf-8", "replace")
            except Exception:
                pass
        return response.status, headers
    except urllib.error.HTTPError as error:
        return error.code, headers_of(error.headers)
    except Exception:
        return None, {}


# Чьё правило считается: общее или адресованное поисковику.
_SEARCH_BOTS = ("googlebot", "bingbot", "yandex", "yandexbot", "duckduckbot",
                "slurp", "baiduspider", "applebot")
_META_ROBOTS = re.compile(
    r"<meta\b[^>]{0,300}?\bname\s*=\s*[\"']?(?:robots|googlebot)[\"']?[^>]{0,300}>", re.I)
_META_CONTENT = re.compile(r"\bcontent\s*=\s*[\"']([^\"']{0,200})[\"']", re.I)


def _closed_by_robots(header: str, body: str = "") -> bool:
    """
    Закрыта ли страница от индекса: `noindex` или `none`, в заголовке или в теге.

    Правило с именем бота (`otherbot: noindex`) закрывает только от него —
    общим оно считается лишь для поисковиков.
    """
    for part in str(header or "").split(","):
        agent, _, rule = part.strip().lower().rpartition(":")
        if agent and agent.strip() not in _SEARCH_BOTS:
            continue
        if rule.strip() in ("noindex", "none"):
            return True
    for tag in _META_ROBOTS.findall(body or ""):
        content = _META_CONTENT.search(tag)
        if content and {"noindex", "none"} & {
                t.strip().lower() for t in content.group(1).split(",")}:
            return True
    return False


def verify_live(foreign: dict, limit: int = 50, timeout: int = 10) -> dict:
    """
    Что из «поисковик знает, а на сайте нет» ещё требует действий.

    Выгрузка показывает прошлое: на живом сайте событий четыре «пропавшие» страницы из
    пяти уже отдавали 301, на живом сайте сообщества шесть чужих хостов из семи уже были
    закрыты noindex. Сделанное отделяется от несделанного по живому ответу.

    Пропавшая страница в порядке, если отдаёт 3xx, 404 или 410; живой ответ 200
    значит, что на сайте она есть, а в файлах нет — сборка устарела. Чужой хост
    в порядке, если закрыт `X-Robots-Tag: noindex`, стоит за входом (401/403)
    или исчез. Недоступный адрес не записывается в сделанное.
    """
    from urllib.parse import quote, urljoin, urlsplit, urlunsplit
    done, todo, unknown, details = [], [], [], {}
    exported = foreign.get("exported") or {}
    items = ([(k, "host") for k in foreign.get("other_hosts") or ()]
             + [(k, "page") for k in foreign.get("missing") or ()])

    def address(key):
        # Спрашивается адрес из выгрузки, а не ключ: у ключа нет слэша, `.html`
        # и `www`, и живая страница отвечала на него 301 или 404.
        url = exported.get(key) or ("https:" + key if key.startswith("//") else key)
        parts = urlsplit(url)
        return urlunsplit((parts.scheme, parts.netloc,
                           quote(parts.path, safe="/%:@!$&'()*+,;=~-._"),
                           quote(parts.query, safe="=&%:@!$'()*+,;/?~-._"), ""))

    def lower(headers):
        return {str(k).lower(): str(v) for k, v in (headers or {}).items()}

    for key, kind in items[:limit]:
        url = address(key)
        status, headers = _probe(url, timeout=timeout)
        lowered = lower(headers)
        stuck = False
        if kind == "host":
            # Редирект внутри хоста ничего не закрывает: корень GitLab отвечает
            # 302 на страницу входа, а та — 200 без noindex. Идём по цепочке и
            # судим по последнему ответу. Редирект на другой хост — хост выведен.
            home_host = urlsplit(url).hostname
            for _ in range(5):
                if not (status and 300 <= status < 400):
                    break
                if not lowered.get("location"):
                    stuck = True
                    break
                target = urljoin(url, lowered["location"])
                if urlsplit(target).hostname != home_host:
                    break
                url = target
                status, headers = _probe(url, timeout=timeout)
                lowered = lower(headers)
            else:
                # Пять переходов и всё ещё редирект внутри хоста — петля.
                stuck = bool(status and 300 <= status < 400)
        info = {"key": key, "kind": kind, "status": status, "url": url,
                "location": lowered.get("location", ""),
                "robots": lowered.get("x-robots-tag", "")}
        details[key] = info
        # Нет ответа, сервер занят или просит подождать, цепочка не кончилась —
        # это «не знаю», а не «в порядке» и не «открыт».
        if status is None or status == 429 or status >= 500 or stuck:
            unknown.append(key)
            continue
        closed = _closed_by_robots(info["robots"], lowered.get("_body", ""))
        if kind == "page":
            ok = 300 <= status < 400 or status in (404, 410) or closed
            if not ok and status != 200:
                unknown.append(key)
                continue
        else:
            # Сюда 3xx доходит только как уход на другой хост.
            ok = (closed or status in (401, 403, 404, 410) or 300 <= status < 400)
            if not ok and status != 200:
                unknown.append(key)
                continue
        (done if ok else todo).append(key if ok else info)
    return {"done": done, "todo": todo, "unknown": unknown, "details": details,
            "checked": min(len(items), limit), "total": len(items)}


def _read_rows(csv_path: str) -> tuple:
    """CSV, XLSX, JSON, NDJSON, XML или список адресов — всё через `sources`."""
    return sources.read_table(csv_path)


def read_indexed_header(csv_path: str) -> list:
    """Заголовки экспорта — нужны, чтобы понять, чья это выгрузка."""
    try:
        rows, _ = _read_rows(csv_path)
    except SourceError:
        return []
    return rows[0] if rows else []


def read_indexed(csv_path: str, site: str = "", index_status: bool = False) -> dict:
    """
    Выгрузка чего угодно, где есть адреса страниц: панель вебмастера, Ahrefs,
    Semrush, Screaming Frog, GA4, Matomo, просто список.

    Колонка с адресом ищется по заголовку, а если заголовки непонятные —
    по содержимому первой строки. Формат у всех разный, адрес есть у всех.

    Отдельно про относительные пути: GA4 и Matomo выгружают `/guide/visa/`,
    а не полный адрес. Без `site` такая выгрузка читалась как пустая, и отчёт
    уверенно сообщал «в индексе ноль» — худший вид ошибки. Теперь путь
    достраивается до адреса, а если `site` не передан, об этом говорится вслух.
    """
    rows, encoding = _read_rows(csv_path)
    if not rows:
        raise SourceError(tr("{a0}: файл пустой.", a0=csv_path))

    col, start = _url_column(rows)
    if col is None:
        raise SourceError(
            tr("{a0}: не нашёл колонку с адресами страниц.\n    Заголовки файла: ", a0=csv_path) + ", ".join(str(c) for c in rows[0][:8]) + tr("\n    Нужен экспорт, где есть столбец с адресами (в Search Console — «Страницы», не «Запросы»)."))

    # Статус читается только у панели вебмастера: `status: ok` в произвольном
    # списке — чьё угодно поле, а не слово поисковика.
    status_col = _status_column(rows, start) if index_status else None
    # Путь `/en/rent/` в выгрузке — от корня хоста, а не от --site с префиксом.
    base = origin(site)
    out, seen, relative, skipped, excluded = [], set(), 0, 0, {}
    for row in rows[start:]:
        if col >= len(row):
            continue
        value = str(row[col]).strip().strip('"')
        if not value:
            continue
        status = (str(row[status_col]).strip()
                  if status_col is not None and status_col < len(row) else "")
        if status_col is not None and not _is_indexed_status(status):
            if value.startswith("/") and base:
                value = base + value
            if value.startswith(("http://", "https://")):
                excluded[value] = status or tr("статус не указан")
            continue
        if value.startswith("/"):
            relative += 1
            if not base:
                skipped += 1
                continue
            value = base + value
        elif not value.startswith(("http://", "https://")):
            continue
        if value not in seen:
            seen.add(value)
            out.append(value)

    notes = []
    if relative and base:
        notes.append(tr("{a0}: {a1} адресов были относительными путями — достроены до {a2}/…", a0=os.path.basename(csv_path), a1=relative, a2=base))
    if skipped:
        notes.append(tr("{a0}: {a1} строк содержат пути вида /guide/… без домена, а --site не задан — они пропущены. Передай --site, чтобы их учесть.", a0=os.path.basename(csv_path), a1=skipped))
    if not out and not excluded:
        raise SourceError(
            tr("{a0}: колонка «{a1}» нашлась, но ни одного адреса в ней нет.", a0=csv_path, a1=rows[0][col] if col < len(rows[0]) else col)
            + (tr("\n    В файле только относительные пути — передай --site.")
               if relative else ""))
    return {"urls": out, "encoding": encoding, "notes": notes, "excluded": excluded}


def _looks_like_address(value) -> bool:
    return str(value or "").strip().strip('"').startswith(("http://", "https://", "/"))


def _url_column(rows: list) -> tuple:
    """
    (номер столбца с адресами, с какой строки начинаются данные).

    Столбец выбирается по содержимому, а заголовок только разрешает спор.
    Search Console переводит заголовок на язык панели («Die häufigsten
    Seiten», «上位のページ»), и поиск по словам отвергал немецкую, испанскую
    и японскую выгрузки, а у Plausible выбирал `pageviews`, потому что в нём
    есть слово page.
    """
    sample = rows[1:51] or rows[:1]
    width = max((len(r) for r in rows[:51]), default=0)
    counts = [sum(1 for r in sample if i < len(r) and _looks_like_address(r[i]))
              for i in range(width)]
    best = max(counts, default=0)
    hinted = sources.guess_column(rows[0], URL_COLUMN_HINTS)
    if best == 0:
        # Данных нет или в них нет адресов — остаётся только заголовок.
        if hinted >= 0 and not _looks_like_address(rows[0][hinted]):
            return hinted, 1
        col = next((i for i, c in enumerate(rows[0]) if _looks_like_address(c)), None)
        return col, 0
    col = counts.index(best)
    if hinted >= 0 and hinted < width and counts[hinted] * 2 >= best:
        col = hinted
    # Первая строка — заголовок, только если в выбранном столбце у неё не адрес:
    # список без заголовка, начинавшийся с `/locations/berlin/`, терял первую
    # страницу, потому что в ней есть слово loc.
    start = 0 if col < len(rows[0]) and _looks_like_address(rows[0][col]) else 1
    return col, start


# Столбцы, где поисковик сам говорит, в индексе ли страница.
_STATUS_HEADERS = ("coverage state", "coverage", "coverage status", "abdeckung",
                   "verdict", "index status",
                   "indexing status", "indexing state", "status", "статус",
                   "состояние", "состояние индексации")


def _header_words(cell) -> str:
    """`coverageState`, `coverage_state`, `Coverage State` → `coverage state`."""
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(cell or "").strip())
    return " ".join(text.replace("_", " ").split()).lower()


# `200 OK`, `301 Moved Permanently` — код с фразой, тоже ответ сервера.
_HTTP_LINE = re.compile(r"(\d{3})\s+(.+)")
# Фразы HTTP-ответа: столбец из одних таких — код сервера, а не индекс.
_HTTP_REASONS = {"ok", "moved permanently", "found", "see other", "not modified",
                 "temporary redirect", "permanent redirect", "forbidden", "not found",
                 "gone", "internal server error", "bad gateway", "service unavailable",
                 "gateway timeout", "no response"}
_INDEXED = lazy_re(
    r"(?<!not )(?<!не )\b(indexed|в поиске|в индексе|проиндексирован\w*|pass|valid)\b"
    # Вердикты панели на других языках: «Gesendet und indexiert», «Indexée, bien
    # que bloquée…», «已编入索引». Отрицания к ним — в _NOT_INDEXED.
    r"|\bindexiert|\bindexad[ao]s?\b|\bindexée?s?\b|\bindicizzat|geïndexeerd|zindeksowan"
    r"|已编入索引|已建立索引|dizine eklendi|색인이 생성됨|색인되었",
    re.I)
# «Indexed: No», «Indexed — No», «Indexed? false», «Non-indexed», «De-indexed»,
# «В поиске нет»: слово indexed здесь есть, а смысл обратный.
_SEP = r"[\s:?()=\-\u2013\u2014/]*"
_NEGATED = (r"\bindexed" + _SEP + r"(?:no|n|false|0|нет)\b(?!\s+\w)|\b(?:non|de|un)-?indexed\b"
            r"|\b(?:not yet|never|no longer|previously|formerly|was) indexed\b"
            r"|(?:в поиске|в индексе)" + _SEP + r"(?:нет|no)\b(?!\s+\w)|\bнет в (?:поиске|индексе)")
_NOT_INDEXED = lazy_re(
    _NEGATED + r"|nicht indexiert|sin indexar|no indexad|non index[ée]|não indexad|non indicizzat"
    r"|niet geïndexeerd|niezindeksowan|nie zindeksowan|未编入索引|未建立索引|dizine eklenmedi"
    r"|생성되지 않|색인되지 않"
    r"|not indexed|not in index|unknown to|excluded|исключ|не проиндексир|не в поиске|"
    r"не в индексе|currently not|blocked|заблокир|duplicate|дубл|малоцен|"
    r"redirect|редирект|soft 404|not found|не найден|noindex|error|ошибк|fail",
    re.I)


_SURELY_INDEXED = lazy_re(
    r"^\s*(?:submitted and )?indexed\b(?!" + _SEP + r"(?:no|n|false|0|нет)\b(?!\s+\w))|\burl is on google\b|\bpage is indexed\b"
    r"|^\s*(?:отправлена и )?проиндексирован", re.I)


def _status_column(rows: list, start: int):
    """Номер столбца со статусом индексации — или None, если такого нет."""
    if start == 0 or not rows:
        return None
    found = []
    for i, cell in enumerate(rows[0]):
        header = _header_words(cell)
        if header not in _STATUS_HEADERS:
            continue
        values = [str(r[i]).strip() for r in rows[1:51] if i < len(r) and str(r[i]).strip()]
        # «Status: 200», «Status: OK», «200 OK» — ответ сервера, а не слово поисковика.
        if not values or all(v.isdigit() or v.lower() in _HTTP_REASONS
                             or (_HTTP_LINE.fullmatch(v) and _HTTP_LINE.fullmatch(v).group(2).lower()
                                 in _HTTP_REASONS)
                             for v in values):
            continue
        # Порядок в _STATUS_HEADERS — от самого точного: у краулера рядом
        # стоят «Status» (ответ сервера) и «Coverage» (вердикт поисковика),
        # и выбор по порядку столбцов в файле брал не тот.
        found.append((_STATUS_HEADERS.index(header), i))
    return min(found)[1] if found else None


def _is_indexed_status(status: str) -> bool:
    """
    В индексе ли страница, по слову самого поисковика.

    «Submitted» из журнала отправки, «URL is unknown to Google», «Исключена:
    дубль» — всё это строки с адресом, и раньше каждая засчитывалась как
    страница в индексе. Засчитывается только то, что сказано прямо.
    """
    # Неразрывный пробел между словами — тот же пробел.
    status = " ".join(str(status or "").split())
    if not status:
        return False
    # «Indexed, though blocked by robots.txt» — в индексе, хотя и со словом
    # «blocked»; «URL is on Google» — вердикт проверки URL. Прямые слова о
    # том, что адрес в индексе, проверяются раньше слов об исключении.
    if _SURELY_INDEXED.search(status):
        return True
    if _NOT_INDEXED.search(status):
        return False
    return bool(_INDEXED.search(status))


def count_pages(urls) -> int:
    """
    Сколько страниц, а не написаний адреса: `/a/`, `/a`, `http://www…/a/index.html`
    и `/a/?utm_source=x` (если `/a/` в списке тоже есть) — одна страница.
    """
    keys = {url_key(u) for u in urls or () if u}
    keys.discard("")
    plain = {k for k in keys if "?" not in k}
    return len({k.split("?", 1)[0] if k.split("?", 1)[0] in plain else k for k in keys})


def read_citations(csv_path: str, site: str = "") -> dict:
    """
    Выгрузка Bing Webmaster Tools → AI Performance → Pages: {адрес: цитирований}.

    Формат снят с живого кабинета: `"Page","Citations"`, каждое поле в кавычках,
    конец строки `\r\n`. Число нужно целиком, а не только адрес: «процитирована
    1 866 раз» и «один раз» — разные страницы.

    У той же панели есть вторая выгрузка — по запросам (`Grounding Query`). Адресов
    в ней нет. Прочитанная молча, она дала бы «ничего не цитируется», поэтому её
    отвергаем с подсказкой, какой файл нужен.
    """
    rows, _ = _read_rows(csv_path)
    if not rows:
        raise SourceError(tr("{a0}: файл пустой.", a0=csv_path))
    header = [str(h or "").strip().lower() for h in rows[0]]
    if "grounding query" in header and not any(
            h in ("page", "url", "address") for h in header):
        raise SourceError(tr(
            "{a0}: это выгрузка запросов (Grounding Queries) — адресов страниц в "
            "ней нет. В Bing Webmaster Tools → AI Performance переключись на "
            "вкладку Pages и выгрузи её.", a0=csv_path))

    url_col = sources.guess_column(rows[0], URL_COLUMN_HINTS)
    count_col = next((i for i, h in enumerate(header) if h == "citations"), -1)
    if url_col < 0 or count_col < 0:
        raise SourceError(tr(
            "{a0}: нужны столбцы с адресом и с числом цитирований. Заголовки файла: {a1}",
            a0=csv_path, a1=", ".join(str(c) for c in rows[0][:8])))

    base = origin(site)
    out = {}
    for row in rows[1:]:
        if max(url_col, count_col) >= len(row):
            continue
        url = str(row[url_col]).strip().strip('"')
        if url.startswith("/") and base:
            url = base + url
        if not url.startswith(("http://", "https://")):
            continue
        # Число цитирований — целое. Разряды в нём пишут запятой, пробелом,
        # неразрывным и узким пробелом и точкой; `1 866` с узким пробелом
        # выбрасывал строку, а `1.866` читался как единица.
        raw = re.sub(r"[\s\u00a0\u202f\u2009,']", "", str(row[count_col]))
        if re.fullmatch(r"\d{1,3}(\.\d{3})+", raw):
            raw = raw.replace(".", "")
        try:
            count = int(float(raw))
        except ValueError:
            continue
        out[url] = out.get(url, 0) + count
    if not out:
        raise SourceError(tr("{a0}: ни одной строки с адресом и числом цитирований.",
                             a0=csv_path))
    return out


UI_EXPORT_CAP = 1000


def read_sources(specs: list, site: str = "") -> dict:
    """
    Читает несколько выгрузок сразу и помнит, чем каждая является.

    Спека — либо `имя=путь`, либо просто путь. Имя может быть поисковиком
    (`google=`, `bing=`) или инструментом (`ahrefs=`, `screamingfrog=`, `ga4=`):
    от этого зависит не метка в отчёте, а смысл шага воронки.

    Возвращает `by_engine` (только панели вебмастера — то, что вправе называться
    индексом) и `by_source` (всё подряд, включая краулеры и сторонние сервисы).
    """
    out, extra, notes, unlabeled, kinds, cited = {}, {}, [], set(), {}, {}
    impressions, listed, excluded = set(), set(), {}
    for spec in specs or ():
        name, path = sources.parse_spec(spec)
        header = read_indexed_header(path)
        if name:
            kind = sources.kind_of(name)
            if name not in sources.TOOLS:
                # Незнакомая метка молча становилась «просто списком»: опечатка
                # `gogle=` убирала из воронки шаг индекса без единого слова.
                close = sources.nearest_tool(name)
                notes.append(tr("{a0}: метка «{a1}» мне не знакома, файл засчитан как "
                                "список адресов", a0=os.path.basename(path), a1=name)
                             + (tr(" — возможно, имелось в виду «{a0}»", a0=close)
                                if close else ""))
            # Подпись в самом файле сильнее метки, которую ему дали: выгрузка
            # цитирований под именем `bing=` читалась как индекс Bing.
            signed, signed_kind = sources.signature_of(header)
            if signed and signed_kind != kind:
                notes.append(tr(
                    "{a0}: помечен как «{a1}», но по столбцам это {a2} — прочитан как {a2}",
                    a0=os.path.basename(path), a1=name, a2=tr(sources.KIND_TITLE[signed_kind])))
                name, kind = signed, signed_kind
        else:
            guessed, kind, confident = sources.identify(path, header)
            name = guessed or os.path.splitext(os.path.basename(path))[0].lower()
            kind = kind or sources.LIST
            if not confident:
                unlabeled.add(name)
                notes.append(
                    tr("{a0}: не удалось уверенно определить источник, файл засчитан как «{a1}» ({a2}). Если это не так, укажи явно: --indexed google={a3} или --indexed ahrefs={a4}", a0=os.path.basename(path), a1=name, a2=tr(sources.KIND_TITLE[kind]), a3=path, a4=path))
        if kind == sources.CITATION:
            # Не индекс, а шаг после него. Слитая в индекс выборка из 93 страниц
            # объявила бы непроиндексированным всё остальное.
            kinds[name] = kind
            counts = read_citations(path, site)
            if name in cited:
                # Две выгрузки (январь и февраль) — цитирования складываются,
                # как у --cite; слияние словарей молча теряло первую.
                notes.append(tr("две выгрузки цитирований помечены как «{a0}» — "
                                "цитирования сложены; если периоды пересекаются, "
                                "числа завышены", a0=name))
            merged = cited.setdefault(name, {})
            for url, n in counts.items():
                merged[url] = merged.get(url, 0) + n
            continue
        # «Эффективность» из Search Console — отчёт о показах: страница в индексе
        # без показов в него не попадает. Узнаётся по столбцу показов.
        if kind == sources.INDEX:
            (impressions if _has_impressions(header, path) else listed).add(name)
        result = read_indexed(path, site, index_status=kind == sources.INDEX)
        notes += result.get("notes", [])
        urls = set(result["urls"])
        if kind == sources.INDEX and len(urls) + len(result.get("excluded") or {}) == UI_EXPORT_CAP:
            # Интерфейс Search Console отдаёт не больше 1000 строк — и отчёт
            # «Эффективность», и примеры в «Индексировании страниц».
            notes.append(tr(
                "{a0}: ровно {a1} адресов — это потолок выгрузки из интерфейса Search "
                "Console, а не размер индекса. Всё, что не влезло, воронка посчитает "
                "«не в индексе»; полный список дают API или массовая выгрузка в BigQuery",
                a0=os.path.basename(path), a1=UI_EXPORT_CAP))
        if kind == sources.INDEX:
            dropped = dict(result.get("excluded") or {})
            issue = sources.zip_issue(path)
            # «Indexed, though blocked by robots.txt» и «Page indexed without
            # content» — тоже причины из «Индексирования страниц», но страницы
            # в них в индексе.
            if issue and not _is_indexed_status(issue):
                # Архив одной причины из «Индексирования страниц»: всё, что
                # в нём есть, поисковик индексировать отказался.
                dropped.update({url: issue for url in urls})
                urls = set()
            if dropped:
                excluded.setdefault(name, {}).update(dropped)
                reasons = Counter(dropped.values()).most_common(3)
                notes.append(tr(
                    "{a0}: {a1} адрес(ов) поисковик сам называет не проиндексированными "
                    "({a2}) — проиндексированными они не засчитаны",
                    a0=os.path.basename(path), a1=len(dropped),
                    a2="; ".join(f"{reason} — {n}" for reason, n in reasons)))
            if not urls:
                kinds[name] = kind
                continue
        kinds[name] = kind
        target = out if kind == sources.INDEX else extra
        if name in target:
            notes.append(tr("две выгрузки помечены как «{a0}» — они объединены; если это разные источники, задай метки явно", a0=name))
            target[name] |= urls
        else:
            target[name] = urls

    if not out and extra:
        notes.append(
            tr("панели вебмастера среди выгрузок нет. Воронка построена на том, что есть, но подпись шага это учитывает: ")
            + "; ".join(sources.describe(list(extra))) + ".")
    # Две выгрузки под одной меткой, и одна из них — настоящий список индекса:
    # отсутствие в нём уже что-то значит, и метка больше не «только показы».
    return {"by_engine": out, "by_source": extra, "kinds": kinds, "cited": cited,
            "impressions": sorted(impressions - listed), "excluded": excluded,
            "notes": notes, "unlabeled": sorted(unlabeled)}


# Слова заголовков из панелей на разных языках. Сравнение — по вхождению,
# поэтому «impression» ловит и «Impressions», и «Impressões».
_POSITION_WORDS = ("position", "позиция", "позиція", "posición", "posizione", "posição",
                   "positie", "pozycja", "posisi", "konum", "sıralama", "vị trí",
                   "pozice", "sijainti", "pozíció", "θέση", "poziție", "poziţie", "placering",
                   "掲載順位", "排名", "순위")
_IMPRESSION_WORDS = ("impression", "impr", "показ", "impresion", "impress",
                     "affichage", "wyświetl", "vertoning", "gösterim", "visning",
                     "tayangan", "hiển thị", "zobrazení", "näyttökerr", "megjelenés",
                     "εμφανίσεις", "afișări", "afişări",
                     "表示回数", "展示", "曝光", "노출", "การแสดงผล")
# «Kлики» с латинской K — так пишет сама русская панель Search Console.
_CLICK_WORDS = ("click", "клик", "kлик", "клік", "переход", "clic", "klick", "klik", "tıklama",
                "napsautu", "kattint", "κλικ",
                "nhấp", "クリック", "点击", "點擊", "클릭", "การคลิก")
# CTR на некоторых языках назван через клики: «Klickrate», «Tỷ lệ nhấp».
_RATE_WORDS = ("ctr", "rate", "taux", "tasa", "quote", "oran", "rasio", "tỷ lệ",
               "współczynnik", "доля", "частка")
NEAR_FROM, NEAR_TO, NEAR_MIN_IMPRESSIONS = 8.0, 20.0, 50


def _number(cell, integer: bool = False) -> float:
    """
    Число из ячейки выгрузки; -1, если числа нет.

    Показы и клики — целые, и разделитель в них может быть только разрядным:
    `3,000`, `1.234`, `1 234` — тысячи, а не три и не одна целая. У позиции
    запятая десятичная: `9,4` — это 9.4.
    """
    text = re.sub(r"[\s\u00a0\u202f\u2009']", "", str(cell or "")).rstrip("%")
    if integer and re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", text):
        text = re.sub(r"[.,]", "", text)
    if "," in text and "." in text:
        # Десятичный знак — тот, что стоит последним.
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return -1.0


def _column(header: list, words: tuple, avoid: tuple = ()):
    """
    Столбец, чей заголовок назван одним из слов, — или None.

    Целый заголовок сильнее целого слова в нём, а целое слово — вхождения:
    «Средняя позиция показа» содержит «показ», но столбцом показов не стала
    бы, даже стой она перед «Показами», — заголовки со словами из `avoid`
    не рассматриваются вовсе.
    """
    best, score = None, 0
    for i, cell in enumerate(header):
        if any(w in cell for w in avoid):
            continue
        if cell in words:
            got = 3
        elif any(re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", cell) for w in words):
            got = 2
        elif any(w in cell for w in words):
            got = 1
        else:
            continue
        if got > score:
            best, score = i, got
    return best


def _performance_rows(path: str, site: str, built: dict, notes: list) -> dict:
    """
    {ключ страницы: [показы, клики или None, сумма позиций с весом показов]}
    из одной выгрузки показов — или пустой словарь, если это не она.

    Строки одной страницы складываются: Search Console делит её на `#раздел`,
    http и https, ссылки с `?utm_…`. Раньше из них оставалась самая крупная,
    и показы занижались.
    """
    from urllib.parse import urljoin
    try:
        rows, _ = _read_rows(path)
    except SourceError:
        return {}
    if not rows:
        return {}
    header = [str(h or "").strip().lower() for h in rows[0]]
    imp = _column(header, _IMPRESSION_WORDS, avoid=_POSITION_WORDS + _RATE_WORDS)
    if imp is None:
        return {}
    pos = _column(header, _POSITION_WORDS)
    clicks = _column(header, _CLICK_WORDS,
                     avoid=_POSITION_WORDS + _IMPRESSION_WORDS + _RATE_WORDS)
    col, start = _url_column(rows)
    if col is None:
        return {}
    if pos is None:
        notes.append(tr(
            "{a0}: столбец показов есть, а столбца позиции я не узнал — страницы "
            "у первой страницы выдачи по этому файлу не искались. Заголовки файла: {a1}",
            a0=os.path.basename(path), a1=", ".join(str(c) for c in rows[0][:8])))
        return {}
    out = {}
    for row in rows[start:]:
        if max(col, imp, pos) >= len(row):
            continue
        key = url_key(urljoin(site or "", str(row[col]).strip()))
        # `/a/?utm_source=…` — это страница `/a/`, если такой с параметрами нет.
        if key not in built and key.split("?", 1)[0] in built:
            key = key.split("?", 1)[0]
        if key not in built:
            continue
        impressions = _number(row[imp], integer=True)
        position = _number(row[pos])
        if impressions < 0 or position <= 0:
            continue
        got = out.setdefault(key, [0, None, 0.0])
        got[0] += impressions
        got[2] += position * impressions
        if clicks is not None and clicks < len(row) and _number(row[clicks], integer=True) >= 0:
            got[1] = (got[1] or 0) + _number(row[clicks], integer=True)
    return out


def near_page_one(specs: list, pages: list, site: str = "", notes: list = None) -> list:
    """
    Страницы у первой страницы выдачи: средняя позиция 8–20 и заметные показы.

    Берётся из выгрузки показов («Эффективность → Страницы»), где есть столбцы
    показов и позиции. Страница там уже нравится поисковику: доработать её
    дешевле, чем написать новую. Учитываются только страницы, которые есть в
    сборке и открыты для индекса, — исчезнувшие и закрытые этим списком не
    чинятся.

    Позиция у каждого поисковика своя, поэтому каждая строка называет свой,
    а в `elsewhere` — позиции той же страницы у остальных: десятое место
    в Bing при тридцать пятом в Google — не та же новость, что десятое в Google.
    """
    from .publish import indexable
    notes = notes if notes is not None else []
    built = {p.key: p.url for p in pages if indexable(p)}
    by_engine = {}
    for spec in specs or ():
        name, path = sources.parse_spec(spec)
        if not name:
            guessed, _kind, _sure = sources.identify(path, read_indexed_header(path))
            name = guessed or os.path.splitext(os.path.basename(path))[0].lower()
        got = _performance_rows(path, site, built, notes)
        if not got:
            continue
        # Одна и та же выгрузка, переданная дважды (`--indexed google=…`), не
        # удваивает показы: из двух файлов одного поисковика берётся больший.
        if sum(v[0] for v in got.values()) > sum(
                v[0] for v in by_engine.get(name, {}).values()):
            by_engine[name] = got

    positions = {}
    for name, got in by_engine.items():
        for key, (impressions, _clicks, weighted) in got.items():
            if impressions > 0:
                positions.setdefault(key, {})[name] = round(weighted / impressions, 1)
    out = []
    for name, got in by_engine.items():
        for key, (impressions, clicks, _weighted) in got.items():
            position = positions.get(key, {}).get(name)
            if position is None or impressions < NEAR_MIN_IMPRESSIONS:
                continue
            if NEAR_FROM <= position <= NEAR_TO:
                out.append({"url": built[key], "engine": name,
                            "impressions": int(impressions),
                            "clicks": None if clicks is None else int(clicks),
                            "position": position,
                            "elsewhere": {n: p for n, p in sorted(positions[key].items())
                                          if n != name}})
    return sorted(out, key=lambda r: (-r["impressions"], r["url"], r["engine"]))


def _has_impressions(header, path: str = "") -> bool:
    """
    Отчёт о показах, а не об индексе.

    Узнаётся по устройству, а не по точному слову: в режиме сравнения периодов
    столбец зовётся «Last 28 days Impressions», в японской панели — «表示回数»,
    и оба раза страницы без показов назывались непроиндексированными. CTR
    считается только от показов и на всех языках пишется одинаково.
    """
    cells = [str(h or "").strip().lower() for h in header or ()]
    if any(word in cell for cell in cells for word in _IMPRESSION_WORDS):
        return True
    if any(cell == "ctr" or cell.endswith(" ctr") or cell.startswith("ctr ") for cell in cells):
        return True
    return "performance-on-search" in os.path.basename(path or "").lower()


def funnel(pages: list, sitemap_urls: list = None, indexed_urls: list = None,
           by_engine: dict = None, by_source: dict = None,
           cited: dict = None, impressions: list = None,
           robots_blocked=None, rejected: dict = None) -> dict:
    """
    Строит воронку и, главное, объясняет каждую потерю.

    `rejected` — `{источник: {адрес: причина}}`: страницы, которые панель
    вебмастера сама назвала не проиндексированными («Crawled - currently not
    indexed»). Они потеряны на шаге индекса даже тогда, когда в выгрузке нет
    ни одной проиндексированной строки. Про страницы, которых в такой
    выгрузке нет, она не говорит ничего — их потерянными не считаем.

    `robots_blocked` — страницы, которые robots.txt не пускает обходить: к
    индексации они не открыты, как и закрытые noindex.
    Возвращает как числа, так и конкретные списки URL — чинить надо адресно.

    Всё сравнение идёт по ключу URL: `/виза/`, `/%D0%B2%D0%B8%D0%B7%D0%B0/`
    и `/виза/index.html` — одна страница.
    """
    from .publish import indexable

    display = {url_key(p.url): p.url for p in pages}
    generated = set(display)
    # Отчёт о показах решается по каждому источнику отдельно: выгрузка
    # «Эффективность» рядом со списками Bing и Яндекса не становится списком
    # индекса Google. Показы доказывают, что страница в индексе, а их
    # отсутствие не доказывает ничего.
    live_panels = [n for n, u in (by_engine or {}).items() if u]
    shown = {n for n in live_panels if n in set(impressions or ())}
    # Все панели — отчёты о показах, и других свидетельств индексации нет.
    impressions_only = bool(live_panels) and not (by_source or {}) and all(
        n in shown for n in live_panels)
    disallowed = _keys(robots_blocked or ()) & generated
    publishable = {url_key(p.url) for p in pages if indexable(p)} - disallowed
    blocked = generated - publishable

    def show(keys):
        return sorted(display.get(k, k) for k in keys)

    def fold(keys):
        # `/a/?utm_source=newsletter` — это страница `/a/`: если адреса с
        # такими параметрами среди страниц нет, а без них есть, он её и значит.
        # Иначе метка в ссылке из рассылки объявляла страницу «удалённой».
        out = set()
        for key in keys:
            bare = key.split("?", 1)[0]
            out.add(bare if key not in generated and bare in generated else key)
        return out

    in_sitemap = fold(_keys(sitemap_urls or [])) if sitemap_urls is not None else None
    # Панели вебмастера и всё остальное считаются вместе, но помнят, кто есть кто:
    # от состава зависит, как честно назвать шаг.
    panels = {name: fold(_keys(urls)) for name, urls in (by_engine or {}).items() if urls}
    others = {name: fold(_keys(urls)) for name, urls in (by_source or {}).items() if urls}
    engines_keys = dict(panels)
    engines_keys.update(others)
    # Адрес, как он стоял в выгрузке: ключ для сравнения теряет слэш, `.html`
    # и `www`, а спрашивать живой сайт нужно ровно о том, что знает поисковик.
    exported = {}
    for urls in list((by_engine or {}).values()) + list((by_source or {}).values()) \
            + [indexed_urls or ()]:
        for url in urls or ():
            exported.setdefault(url_key(url), url)
    # Вердикт поисковика «не в индексе» — по каждому источнику, с причиной.
    reasons, rejected_by = {}, {}
    for name in sorted(rejected or {}):
        keys = set()
        for url, reason in sorted((rejected[name] or {}).items()):
            for key in fold({url_key(url)}):
                reasons.setdefault(key, str(reason or ""))
                keys.add(key)
        if keys:
            rejected_by[name] = keys
    # Выгрузка только из отказов: шаг индекса не исчезает, но знает лишь
    # о названных страницах. Без этого прогон, где поисковик выкинул всё,
    # выглядел зеленее прогона, где выкинул почти всё.
    partial_index = False
    if engines_keys and indexed_urls is None:
        in_index = set().union(*engines_keys.values())
    elif indexed_urls is not None:
        in_index = fold(_keys(indexed_urls))
    elif rejected_by:
        in_index, partial_index = set(), True
    else:
        in_index = None
    rejected_keys = set(reasons)

    missing_from_sitemap = show(publishable - in_sitemap) if in_sitemap is not None else []
    stale_in_sitemap = sorted(in_sitemap - generated) if in_sitemap is not None else []
    # Показывать — как записано в sitemap: ключ теряет `www`, слэш и `.html`,
    # и отчёт выдавал `https://example.com/en/start`, которого в
    # sitemap нет, — на сайте, где все адреса sitemap с `www`.
    as_listed = {}
    for url in sitemap_urls or ():
        for key in fold({url_key(url)}):
            as_listed.setdefault(key, url)
    stale_listed = [as_listed.get(k, k) for k in stale_in_sitemap]
    # Закрытая страница в sitemap — противоречие: сайт просит её обойти и
    # запрещает индексировать. Раньше оно считалось, но нигде не показывалось.
    closed_in_sitemap = show(in_sitemap & blocked) if in_sitemap is not None else []

    known = in_sitemap & publishable if in_sitemap is not None else publishable
    if partial_index:
        lost_keys = known & rejected_keys
    else:
        lost_keys = known - in_index if in_index is not None else set()
    not_indexed = show(lost_keys)
    # Причина — только для потерянных: страница, которую один поисковик
    # отверг, а другой проиндексировал, в «не в индексе» не входит.
    not_indexed_reasons = {display.get(k, k): reasons[k]
                           for k in sorted(lost_keys & rejected_keys)}
    indexed_unknown = sorted(in_index - generated) if in_index is not None else []

    steps = [
        # `id` — для машин: `name` переведён и на русском CI-раннере другой.
        {"id": "generated", "name": tr("Сгенерировано"), "count": len(generated)},
        {"id": "indexable", "name": tr("Пригодно к индексации"), "count": len(publishable),
         "lost": len(blocked),
         "why": (tr("noindex, canonical на другую страницу или Disallow в robots.txt")
                 if disallowed else tr("noindex или canonical на другую страницу"))},
    ]
    if in_sitemap is not None:
        steps.append({"id": "in-sitemap", "name": tr("В sitemap"),
                      "count": len(in_sitemap & publishable),
                      "lost": len(publishable - in_sitemap),
                      "why": tr("страница есть на диске, но в sitemap не попала")})
    if partial_index:
        steps.append({"id": "indexed", "name": tr("Не отклонено поисковиком"),
                      "count": len(known - lost_keys), "lost": len(lost_keys),
                      "why": tr("поисковик сам назвал страницу не проиндексированной"),
                      # Счёт — верхняя граница: про страницы вне выгрузки
                      # она не говорит, и с полным списком индекса не сравнивается.
                      "partial": True})
    elif in_index is not None:
        # Счёт и потери берутся от одного множества `known`, иначе воронка
        # росла: закрытая от индексации страница, ещё сидящая в индексе,
        # давала «в индексе 3» после «в sitemap 2».
        label = sources.index_grade(list(engines_keys)) or tr("Хотя бы в одном индексе")
        why = tr("источник знает про URL, но страницы в нём нет")
        if impressions_only:
            # Отчёт о показах, а не об индексе: на молодом сайте «потеряно 26»
            # значило «у 26 страниц не было показов», и пакет называл это
            # непроиндексированностью.
            label = tr("С показами в поиске")
            why = tr("показов за период не было — страница в индексе без показов "
                     "в эту выгрузку не попадает")
        steps.append({"id": "with-impressions" if impressions_only else "indexed",
                      "name": label, "count": len(known & in_index),
                      "lost": len(known - in_index), "why": why})
        for name in sorted(engines_keys):
            hit = engines_keys[name] & known
            kind = sources.kind_of(name)
            if name in shown:
                steps.append({"id": "in-source",
                              "name": tr("  из них с показами в {a0}", a0=name),
                              "count": len(hit),
                              "lost": len((known & in_index) - hit),
                              "why": tr("показов в {a0} за период не было — страница "
                                        "в индексе без показов в эту выгрузку не "
                                        "попадает", a0=name),
                              "engine": name, "kind": kind, "measure": "impressions"})
                continue
            suffix = ("" if kind == sources.INDEX
                      else f" ({tr(sources.KIND_TITLE[kind])})")
            steps.append({"id": "in-source", "name": tr("  из них в {a0}{a1}", a0=name, a1=suffix),
                          "count": len(hit),
                          "lost": len((known & in_index) - hit),
                          "why": tr("есть в других источниках, но не в {a0}", a0=name),
                          "engine": name, "kind": kind, "measure": "index"})

    # Цитирование — последний шаг, а не вклад в индекс. База — то, что точно в
    # индексе, если индекс известен; иначе всё пригодное.
    # Варианты одного адреса складываются: `/a/`, `/a` и `/a/index.html` —
    # одна страница, и раньше из трёх строк оставалась последняя.
    cited_keys, cited_urls = {}, {}
    for name, counts in (cited or {}).items():
        merged = {}
        for u, n in (counts or {}).items():
            if not n or n <= 0:
                # Строка «Citations: 0» — страница, которую не цитировали.
                continue
            for key in fold({url_key(u)}):
                merged[key] = merged.get(key, 0) + n
                # Печатается адрес, как его процитировали: ключ сравнения
                # `//blog.demo.example/post` не откроешь.
                cited_urls.setdefault(key, u)
        if merged:
            cited_keys[name] = merged
    cited_closed, cited_unknown, cited_top, cited_off_map = [], [], [], []
    cited_other = []
    if cited_keys:
        # База — индексируемые страницы, а не «в sitemap»: цитирование
        # доказывает, что ИИ страницу нашёл, и sitemap тут ни при чём. Иначе
        # процитированная страница, которой нет в sitemap, тихо выпадала.
        # И не «в индексе»: выгрузка показов Google, где страницы нет, не
        # отменяет того, что Copilot её процитировал.
        base = publishable
        every = {}
        for counts in cited_keys.values():
            for k, n in counts.items():
                every[k] = every.get(k, 0) + n
        for name in sorted(cited_keys):
            hit = set(cited_keys[name]) & base
            # Без «потеряно»: отсутствие цитирований — не потеря, данные выборка.
            steps.append({
                "id": "cited",
                "name": tr("Цитируется: {a0}", a0=sources.title_of(name)),
                "count": len(hit), "lost": None,
                "engine": name, "kind": sources.CITATION})
        # ИИ цитирует страницу, которую сайт закрыл от индекса: страница
        # продолжает работать как источник, хотя владелец её убрал.
        cited_closed = show(set(every) & blocked)
        # Чужой хост (поддомен, который cite собирает вместе с доменом) — не
        # «удалённая страница этой сборки», а другой сайт.
        def bare_host(key):
            return strip_www(key.lstrip("/").split("/", 1)[0].lower())
        own = {bare_host(k) for k in generated}

        def shown_url(key):
            return display.get(key) or cited_urls.get(key) or key
        missing = [k for k in every if k not in generated]
        cited_unknown = sorted(shown_url(k) for k in missing if bare_host(k) in own)
        cited_other = sorted(shown_url(k) for k in missing if bare_host(k) not in own)
        if in_sitemap is not None:
            # Заглушка-редирект в sitemap не входит и не должна: её цитируют,
            # потому что люди ссылаются на домен, а не потому, что её забыли.
            from .checks import redirect_target
            stubs = {url_key(p.url) for p in pages if redirect_target(p)}
            cited_off_map = show((set(every) & publishable) - in_sitemap - stubs)
        cited_top = sorted(((shown_url(k), n) for k, n in every.items()),
                           key=lambda kv: -kv[1])

    foreign = []
    if shown and any(name not in shown for name in panels):
        for name in sorted(shown):
            foreign.append(tr(
                "{a0} — отчёт о показах, а не список индекса: страница без показов в нём "
                "не значит «нет в индексе», поэтому в сравнение поисковиков он не входит",
                a0=name))
    # Краулер и сторонний сервис поднимают цифру шага, не поднимая индексацию.
    # Без этой оговорки добавление выгрузки Screaming Frog выглядело бы как
    # улучшение — самый дорогой вид уверенной неправды.
    if panels and others:
        foreign.append(
            tr("в шаг засчитаны источники, которые индексом не являются ({a0}). Реальную индексацию показывают строки панелей: {a1}.", a0=', '.join(sorted(others)), a1=', '.join(sorted(panels))))
    elif others and not panels:
        foreign.append(
            tr("панели вебмастера среди выгрузок нет, поэтому строгого ответа «в индексе или нет» здесь не будет: ")
            + "; ".join(sources.describe(list(others))) + ".")
    if in_sitemap and generated and not (in_sitemap & generated):
        hosts = sorted({k.lstrip("/").split("/", 1)[0] for k in in_sitemap})
        foreign.append(tr(
            "ни один из {a0} адресов sitemap не совпал с адресами сайта: в sitemap "
            "записан хост {a1}. Страницы на месте — в sitemap не тот адрес сайта "
            "(частая причина — он собран с адресом dev-сервера или превью).",
            a0=len(in_sitemap), a1=", ".join(hosts[:3])))
    if partial_index:
        unlisted = len(known - rejected_keys)
        if generated and not (rejected_keys & generated):
            foreign.append(tr(
                "ни один из {a0} адресов выгрузки не совпал с адресами сайта. Скорее всего, это экспорт другого проекта или другой домен (проверь --site). Раздел индексации ниже смысла не имеет.", a0=len(rejected_keys)))
        elif unlisted:
            foreign.append(tr(
                "в выгрузке ({a0}) только страницы, которые поисковик отказался "
                "индексировать: они потеряны на шаге индекса. Про остальные {a1} "
                "стр. выгрузка ничего не говорит, и потерянными они не считаются",
                a0=", ".join(sorted(rejected_by)), a1=unlisted))
    if in_index is not None and generated and not (in_index & generated) and in_index:
        foreign.append(
            tr("ни один из {a0} адресов выгрузки не совпал с адресами сайта. Скорее всего, это экспорт другого проекта или другой домен (проверь --site). Раздел индексации ниже смысла не имеет.", a0=len(in_index)))

    return {
        "steps": steps,
        "foreign": foreign,
        "by_engine": {name: show(keys & generated) for name, keys in engines_keys.items()},
        "engine_keys": {name: sorted(keys) for name, keys in engines_keys.items()},
        # Только списки индекса: по выгрузке показов о «нет в индексе» не судят.
        "panel_keys": {name: sorted(keys) for name, keys in panels.items()
                       if name not in shown},
        "impressions": sorted(shown),
        "kinds": {name: sources.kind_of(name)
                  for name in sorted(set(engines_keys) | set(rejected_by))},
        "proves": sources.describe(list(engines_keys)),
        "display": display,
        "blocked": show(blocked),
        "robots_blocked": show(disallowed),
        "missing_from_sitemap": missing_from_sitemap,
        "stale_in_sitemap": stale_in_sitemap,
        "stale_in_sitemap_urls": stale_listed,
        "not_indexed": not_indexed,
        "not_indexed_reasons": not_indexed_reasons,
        "rejected_by": {name: sorted(keys) for name, keys in rejected_by.items()},
        "index_partial": partial_index,
        "indexed_unknown": indexed_unknown,
        "closed_in_sitemap": closed_in_sitemap,
        "exported": {k: exported[k] for k in indexed_unknown if k in exported},
        "has_sitemap": in_sitemap is not None,
        "has_index": in_index is not None,
        "cited_closed": cited_closed,
        "cited_unknown": cited_unknown,
        "cited_other_hosts": cited_other,
        "cited_top": cited_top,
        "cited_not_in_sitemap": cited_off_map,
        "impressions_only": impressions_only,
    }


def cross_engine(funnel_result: dict, pages: list) -> list:
    """
    Сравнивает индексы разных поисковиков. Это меняет диагноз.

    Страница, которой нет НИГДЕ, — почти всегда техническая проблема:
    её не обошли или отбраковали по формальным признакам.
    Страница, которая есть в одном индексе и нет в другом, — уже другое:
    краулер её обошёл и принял, значит дело не в технике, а в оценке
    качества конкретным поисковиком либо в разной скорости индексации.

    Страницы, закрытые от индексации намеренно, в «нигде» не попадают:
    раньше сознательный noindex выглядел как авария.

    Сравниваются только панели вебмастера. Ставить в один ряд «есть в Google»
    и «Screaming Frog дошёл» нельзя: это утверждения о разных вещах, и вывод
    «страница есть у одного и нет у другого» из такой пары был бы бессмыслицей,
    поданной уверенным тоном.
    """
    from .publish import indexable

    panels = funnel_result.get("panel_keys")
    if panels is None:                      # старый вызов без разделения
        panels = funnel_result.get("engine_keys") or {}
    by_engine = {name: set(keys) for name, keys in panels.items()}
    if len(by_engine) < 2:
        return []

    display = funnel_result.get("display") or {}
    expected = {url_key(p.url) for p in pages if indexable(p)}
    everywhere = set.intersection(*by_engine.values()) & expected
    anywhere = set.union(*by_engine.values()) & expected

    def show(keys):
        return sorted(display.get(k, k) for k in keys)

    out = [{
        "id": "everywhere",
        "kind": tr("везде"),
        "count": len(everywhere),
        "note": tr("во всех подключённых индексах — здесь вопросов нет"),
        "urls": [],
    }]

    # «Нет только в X» — есть во всех остальных. Раньше это было «нет в X, но
    # есть хоть в одном другом»: с тремя поисковиками страница из одного
    # индекса попадала в «нет только в» двух других, и сумма превышала сайт.
    only = set()
    for name, keys in sorted(by_engine.items()):
        others = [v for n, v in by_engine.items() if n != name]
        missing = (set.intersection(*others) & expected) - keys
        only |= missing
        if missing:
            out.append({
                "id": "missing-only", "engine": name,
                "kind": tr("нет только в {a0}", a0=name),
                "count": len(missing),
                "note": tr("другие поисковики страницу приняли, значит она доступна и валидна. Причина на стороне {a0}: оценка качества или более медленная индексация — техническими правками это обычно не лечится", a0=name),
                "urls": show(missing)[:50],
            })

    partly = anywhere - everywhere - only
    if partly:
        out.append({
            "id": "partly",
            "kind": tr("не во всех"),
            "count": len(partly),
            "note": tr("приняты одними поисковиками и не приняты несколькими другими — "
                       "страница доступна, а решения поисковиков расходятся"),
            "urls": show(partly)[:50],
        })

    nowhere = expected - anywhere
    if nowhere:
        out.append({
            "id": "nowhere",
            "kind": tr("нигде"),
            "count": len(nowhere),
            "note": tr("ни один поисковик не добавил в индекс — это техническая проблема, ищите причину в разделе ниже"),
            "urls": show(nowhere)[:50],
        })
    return out


def explain(funnel_result: dict, analysis: dict) -> list:
    """
    Связывает потери с найденными причинами: не просто «40 страниц не в индексе»,
    а «из них 31 сирота, 6 почти-дубли». Это и есть то, что нельзя нагуглить.

    Страница может попасть сразу в несколько причин — так и есть в жизни,
    и раньше вторая причина терялась вместе с нужной правкой.
    """
    out = []
    not_indexed = _keys(funnel_result.get("not_indexed", []))
    if not not_indexed:
        return out

    display = funnel_result.get("display") or {}
    graph = analysis["graph"]
    config = analysis["config"]

    orphans = _keys(set(graph["orphans"]) | set(graph["unreachable"]))
    # Только настоящие дубли: «похожа на 57%» — не повод ставить canonical,
    # а раньше разбор потерь предписывал именно это.
    near = analysis["config"].get("near_duplicate", 0.8)
    dupes = _keys({p.url for pair in analysis["duplicates"]
                   if pair[2] >= near for p in pair[:2]})
    # Тот же объём, что в находке `thin`: для иероглифики слово — не мера.
    from .checks import text_volume
    thin = _keys({p.url for p in analysis["pages"]
                  if text_volume(p) < config["thin_words"]})
    deep = _keys({u for u, d in graph["depth"].items() if d > config["max_click_depth"]})
    no_title = _keys({p.url for p in analysis["pages"] if not p.title})

    # `id` — для машин: `cause` переведён и на другом языке другой.
    buckets = [
        ("orphans", tr("сироты и недостижимые от главной"), not_indexed & orphans,
         tr("добавить ссылки на них с хабовых страниц раздела")),
        ("near-duplicates", tr("почти-дубли других страниц"), not_indexed & dupes,
         tr("переписать под разные интенты или оставить одну, а с остальных поставить canonical на неё — связывать их ссылками между собой нельзя")),
        # Не «убрать из индекса»: закрытая noindex страница строки данных —
        # потерянная страница, а не вылеченная. Совет убран из находки `thin`
        # в 1.13.0 и оставался только здесь.
        ("thin", tr("тонкие страницы"), not_indexed & thin,
         tr("наполнить фактами из строки данных или объединить с близкими "
            "страницами — закрывать их от индекса не нужно")),
        ("too-deep", tr("глубже допустимого клика"), not_indexed & deep,
         tr("поднять выше в структуре")),
        ("no-title", tr("без title"), not_indexed & no_title,
         tr("заполнить title — без него страница почти не имеет шансов")),
    ]
    explained = set()
    for code, name, keys, fix in buckets:
        if keys:
            explained |= keys
            out.append({"id": code, "cause": name, "count": len(keys), "fix": fix,
                        "urls": sorted(display.get(k, k) for k in keys)[:50]})

    rest = not_indexed - explained
    if rest and funnel_result.get("impressions_only"):
        out.append({"id": "no-impressions",
                    "cause": tr("показов за период нет, других причин локально не видно"),
                    "count": len(rest),
                    "fix": tr("для новых страниц и молодого сайта это обычно. Индексацию "
                              "показывает Search Console → Индексирование → Страницы, "
                              "а не эта выгрузка"),
                    "urls": sorted(display.get(k, k) for k in rest)[:50]})
    elif rest:
        out.append({"id": "unexplained", "cause": tr("причина не установлена локально"),
                    "count": len(rest),
                    "fix": tr("проверить в Search Console статус конкретных URL и время с публикации"),
                    "urls": sorted(display.get(k, k) for k in rest)[:50]})
    return out


# ── разрывы по разделам ───────────────────────────────────────────────────────

# Раздел меньше этого не подсвечивается: на трёх страницах любая доля — шум.
SEGMENT_MIN = 5
# Сколько страниц раздел должен потерять, чтобы его назвали.
SEGMENT_MIN_LOST = 3


def _segment_parts(url: str) -> list:
    """
    Путь страницы по сегментам, без файла в конце: `/rent/moscow.html` и
    `/rent/moscow/` лежат в разделе `/rent/`, а не каждая в своём.
    """
    from urllib.parse import unquote, urlsplit
    path = unquote(urlsplit(url).path if "://" in (url or "") else (url or ""))
    parts = [p for p in path.split("/") if p]
    if parts and not path.endswith("/"):
        parts = parts[:-1]                      # последний — файл или сама страница
    return parts


def _prefix(parts: list) -> str:
    return "/" + "".join(p + "/" for p in parts)


def segments(funnel_result: dict, pages: list = None) -> dict:
    """
    Где именно разрыв: те же потери воронки, разложенные по разделам сайта.

    «40 страниц не в индексе» не говорит, что чинить. «35 из них — /rent/,
    где в индексе 12% при 80% по сайту» говорит: беда в шаблоне или в
    перелинковке одного раздела, а не в сайте. Поэтому раздел подсвечивается,
    только когда он теряет заметно больше остального сайта — иначе это просто
    размер раздела, а не его проблема.
    """
    from .publish import indexable

    funnel_result = funnel_result or {}
    pages = pages or []
    disallowed = _keys(funnel_result.get("robots_blocked") or ())
    publishable = {url_key(p.url): p.url for p in pages
                   if indexable(p) and url_key(p.url) not in disallowed}

    no_sitemap = _keys(funnel_result.get("missing_from_sitemap") or [])
    not_indexed = _keys(funnel_result.get("not_indexed") or [])
    has_sitemap = bool(funnel_result.get("has_sitemap"))
    has_index = bool(funnel_result.get("has_index"))
    if not (has_sitemap or has_index):
        return {"base": "", "rows": [], "highlighted": []}
    # Процитированные ИИ страницы — отдельная колонка: подсветки по ним нет,
    # цитирования — выборка, и «не процитирован» не значит «потерян».
    cited = _keys(u for u, _ in funnel_result.get("cited_top") or ())

    def stats(keys: set) -> dict:
        in_map = keys - no_sitemap
        known = in_map if has_sitemap else keys
        lost_index = known & not_indexed
        out = {
            "pages": len(keys),
            "missing_from_sitemap": len(keys & no_sitemap) if has_sitemap else None,
            "not_indexed": len(lost_index) if has_index else None,
            # Доля дошедших до конца воронки: из пригодных — в sitemap и в индексе.
            "reached": len(known - lost_index) if has_index else len(in_map),
        }
        if cited:
            out["cited"] = len(keys & cited)
        return out

    return section_gaps(publishable, stats)


def ai_segments(pages: list, crawl: dict) -> dict:
    """
    Разрывы ИИ-поиска по разделам: какие разделы боты ИИ-поиска и визиты по
    запросу человека обходят стороной. Обучающие боты не считаются — на то,
    процитируют ли страницу сегодня, они не влияют.
    """
    from .publish import indexable
    from . import crawlers

    if not crawl:
        return {"base": "", "rows": [], "highlighted": []}
    publishable = {url_key(p.url): p.url for p in (pages or []) if indexable(p)}
    fetched = crawl.get("fetched") or {}
    seen = _keys(fetched.get(crawlers.AI_SEARCH, []) + fetched.get(crawlers.AI_USER, []))
    user = _keys(fetched.get(crawlers.AI_USER, []))

    def stats(keys: set) -> dict:
        return {"pages": len(keys), "reached": len(keys & seen),
                "ai_user": len(keys & user)}

    return section_gaps(publishable, stats)


def section_gaps(publishable: dict, stats) -> dict:
    """
    Общее ядро разбивки по разделам: `stats(keys)` считает для набора страниц
    `pages` и `reached` (дошедшие), остальное — колонки как есть.

    Уровень разбивки выбирается сам: если почти всё лежит в одном разделе
    (`/blog/…` на блоге), смотреть надо на уровень ниже — иначе таблица из
    одной строки повторяет общую цифру.
    """
    if len(publishable) < SEGMENT_MIN:
        return {"base": "", "rows": [], "highlighted": []}
    parts = {key: _segment_parts(url) for key, url in publishable.items()}

    # Спускаемся, пока один подраздел держит почти весь сайт.
    base = []
    while True:
        under = [p for p in parts.values() if p[:len(base)] == base]
        children = Counter(p[len(base)] for p in under if len(p) > len(base))
        if not children:
            break
        child, n = children.most_common(1)[0]
        if n < 0.8 * len(under) or len(children) > 1 and n == len(under):
            break
        if n < 0.8 * len(publishable):
            break
        # Внутри одни отдельные страницы (/rent/city00/, /rent/city01/…) —
        # спуск дал бы таблицу из разделов по одной странице.
        inner = Counter(p[len(base) + 1] for p in under
                        if len(p) > len(base) + 1 and p[len(base)] == child)
        if not inner or max(inner.values()) < 2:
            break
        base = base + [child]

    site = stats(set(publishable))
    site_lost = site["pages"] - site["reached"]

    groups = {}
    for key, p in parts.items():
        if p[:len(base)] != base:
            # Страницы вне раздела, куда спустились, — своей строкой на уровне,
            # где они расходятся с ним: иначе /buy/ рядом с большим /rent/
            # пропадал из таблицы целиком, хотя в итогах по сайту учтён.
            cut = next(i for i in range(len(base)) if i >= len(p) or p[i] != base[i])
            groups.setdefault(_prefix(p[:cut + 1] if cut < len(p) else p), set()).add(key)
            continue
        rest = p[len(base):]
        for depth in (1, 2):
            if len(rest) >= depth:
                groups.setdefault(_prefix(base + rest[:depth]), set()).add(key)
        if not rest:
            groups.setdefault(_prefix(base), set()).add(key)

    rows = []
    for prefix, keys in groups.items():
        row = {"segment": prefix, **stats(keys)}
        row["lost"] = row["pages"] - row["reached"]
        row["coverage"] = row["reached"] / row["pages"]
        row["depth"] = prefix.count("/") - 1 - len(base)
        # Подсветка: раздел заметно хуже ОСТАЛЬНОГО сайта и теряет не единицы.
        # Не «хуже среднего»: один плохой раздел сам тянет среднее вниз, и на
        # сайте из двух разделов тот, где потеряно 75%, не выделялся при 39%
        # по сайту — хотя во втором потеряна одна страница из двадцати.
        rate = row["lost"] / row["pages"]
        others = site["pages"] - row["pages"]
        rest = (site_lost - row["lost"]) / others if others else 1.0
        row["rest_lost_share"] = rest if others else None
        row["highlight"] = (row["pages"] >= SEGMENT_MIN
                            and row["lost"] >= SEGMENT_MIN_LOST
                            and others >= SEGMENT_MIN
                            and rate >= max(1.5 * rest, rest + 0.2))
        rows.append(row)

    # Подраздел подсвеченного раздела не повторяет его — только если сам
    # сосредотачивает потери (тогда виноват именно он, а не весь раздел).
    chosen = []
    for row in sorted(rows, key=lambda r: (r["depth"], -r["lost"], r["segment"])):
        if not row["highlight"]:
            continue
        parent = next((c for c in chosen if row["segment"].startswith(c["segment"])), None)
        if parent and row["lost"] < 0.8 * parent["lost"]:
            continue
        if parent:
            chosen.remove(parent)
        chosen.append(row)

    top = sorted((r for r in rows if r["depth"] <= 1),
                 key=lambda r: (-r["lost"], r["segment"]))
    return {
        "base": _prefix(base),
        "site": {**site, "lost": site_lost,
                 "coverage": site["reached"] / site["pages"]},
        "rows": top,
        "highlighted": sorted(chosen, key=lambda r: (-r["lost"], r["segment"])),
    }


# ── динамика: этот прогон против прошлого ──────────────────────────────────────

def load_run(path: str) -> dict:
    """JSON прошлого `doctor` — то, что он сам пишет рядом с отчётом."""
    import json
    if not os.path.exists(path):
        raise SourceError(tr("Прошлый прогон {a0} не найден.", a0=path))
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        raise SourceError(tr("{a0}: не JSON прогона doctor ({a1})", a0=path, a1=exc))
    if not isinstance(data, dict) or not isinstance(data.get("funnel"), dict):
        raise SourceError(tr("{a0}: это не данные `indexgap doctor` — нет поля funnel", a0=path))
    if not valid_run(data):
        raise SourceError(tr("{a0}: данные прогона doctor повреждены или правлены руками — "
                             "сравнивать с ними нельзя", a0=path))
    return data


def valid_run(data) -> bool:
    """
    Прогон, с которым можно сравнивать: поля того вида, что пишет `doctor`.
    Правленный руками или битый файл истории ронял сравнение трассировкой —
    уже после того, как новый прогон был записан.
    """
    def num(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool)

    def strs(v):
        return v is None or (isinstance(v, list) and all(isinstance(u, str) for u in v))

    if not isinstance(data, dict) or not isinstance(data.get("funnel"), dict):
        return False
    f = data["funnel"]
    steps = f.get("steps")
    if steps is not None and not (isinstance(steps, list) and all(
            isinstance(s, dict) and (s.get("count") is None or num(s["count"]))
            and all(isinstance(s.get(k) or "", str) for k in ("id", "name", "engine"))
            for s in steps)):
        return False
    if not all(strs(f.get(k)) for k in ("not_indexed", "missing_from_sitemap", "blocked")):
        return False
    for key in ("engine_keys", "kinds", "display", "rejected_by"):
        if f.get(key) is not None and not isinstance(f[key], dict):
            return False
    if not all(strs(v) for key in ("engine_keys", "rejected_by")
               for v in (f.get(key) or {}).values()):
        return False
    for key in ("segments", "ai_segments"):
        part = data.get(key)
        if part is None:
            continue
        if not isinstance(part, dict):
            return False
        rows, marked = part.get("rows") or [], part.get("highlighted") or []
        if not (isinstance(rows, list) and isinstance(marked, list)):
            return False
        if not all(isinstance(r, dict) and isinstance(r.get("segment"), str) and num(r.get("lost"))
                   for r in rows):
            return False
        if not all(isinstance(h, dict) and isinstance(h.get("segment"), str) for h in marked):
            return False
    crawl = data.get("ai_crawlers")
    if crawl is not None:
        bots = crawl.get("bots") if isinstance(crawl, dict) else None
        if not isinstance(crawl, dict) or not (bots is None or isinstance(bots, list) and all(
                isinstance(b, dict) and isinstance(b.get("name"), str) and num(b.get("pages"))
                for b in bots)):
            return False
    return data.get("_saved") is None or isinstance(data["_saved"], str)


def _step_key(step: dict) -> tuple:
    return (step.get("id"), step.get("engine") or "")


def compare_runs(current: dict, previous: dict) -> dict:
    """
    Что изменилось с прошлого прогона. Разрыв ценнее всего в момент, когда он
    появился: «раздел /rent/ потерял 40 страниц за неделю» указывает на
    конкретный деплой, а «в /rent/ не хватает 40 страниц» — нет.

    Сравниваются ключи страниц, а не адреса как строки: смена слэша или
    кодировки между прогонами — не выпадение из индекса.
    """
    cur_f, old_f = current.get("funnel") or {}, previous.get("funnel") or {}

    # Индекс из другого источника (краулер вместо панели Google, Bing вместо
    # Google) — не «страницы вернулись в индекс»: сравнивать шаг нечем.
    def sources_of(funnel):
        got = funnel.get("engine_keys")
        names = set(got) if isinstance(got, dict) else set()
        # Выгрузка одних отказов — тот же источник индекса, что и его список.
        names |= set(funnel.get("rejected_by") or ())
        return sorted(names) if names else None
    src_now, src_was = sources_of(cur_f), sources_of(old_f)
    swapped = bool(src_now and src_was and src_now != src_was)

    old_steps = {_step_key(s): s for s in old_f.get("steps") or () if isinstance(s, dict)}
    steps = []
    for step in cur_f.get("steps") or ():
        before = old_steps.get(_step_key(step))
        if before is None:
            continue
        if swapped and step.get("id") in ("indexed", "with-impressions"):
            continue
        # «Не отклонено поисковиком» и «в индексе» считают разное: разница
        # между ними — не движение страниц. Выпавшие видны списком ниже.
        if bool(step.get("partial")) != bool(before.get("partial")):
            continue
        delta = (step.get("count") or 0) - (before.get("count") or 0)
        if delta:
            steps.append({"id": step.get("id"), "name": step.get("name"),
                          "before": before.get("count") or 0,
                          "after": step.get("count") or 0, "delta": delta})

    # Шаг без входных данных в одном из прогонов — не «всё вернулось», а
    # «сравнить нечем»: прогон без --indexed даёт пустой not_indexed.
    def has(funnel, flag):
        return bool(funnel.get(flag, True))

    # Набор источников индекса сменился (добавили выгрузку Bing) — шаг индекса
    # вырос не потому, что страницы вернулись. Имена из файлов без метки не
    # считаются: недельная выгрузка под новым именем — тот же источник.
    def named(funnel):
        return {n for n in (funnel.get("kinds") or funnel.get("engine_keys") or {})
                if str(n).lower() in sources.TOOLS}
    sources_changed = {}
    if has(cur_f, "has_index") and has(old_f, "has_index") and named(cur_f) != named(old_f):
        sources_changed = {"added": sorted(named(cur_f) - named(old_f)),
                           "removed": sorted(named(old_f) - named(cur_f))}
        steps = [s for s in steps if s["id"] not in ("indexed", "with-impressions")]

    def in_index(funnel):
        keys = funnel.get("engine_keys")
        if not isinstance(keys, dict):
            return None
        return {k for urls in keys.values() for k in urls or ()}

    def moved(field, flag):
        if not (has(cur_f, flag) and has(old_f, flag)):
            return [], []
        if field == "not_indexed" and sources_changed:
            return [], []
        now, was = _keys(cur_f.get(field) or ()), _keys(old_f.get(field) or ())
        shown = {url_key(u): u for u in list(old_f.get(field) or ()) + list(cur_f.get(field) or ())}
        gone, came = was - now, now - was
        # Страница уходит из списка и тогда, когда выпала раньше по воронке:
        # стала noindex, удалена, ушла из sitemap. Это не «вернулась».
        if field == "not_indexed":
            idx_now, idx_was = in_index(cur_f), in_index(old_f)
            if idx_now is not None:
                gone = {k for k in gone if k in idx_now}
            if idx_was is not None:
                came = {k for k in came if k in idx_was}
        elif isinstance(cur_f.get("display"), dict):
            live = set(cur_f["display"]) - _keys(cur_f.get("blocked") or ())
            gone = {k for k in gone if k in live}
        return (sorted(shown[k] for k in came), sorted(shown[k] for k in gone))

    newly_lost, recovered = moved("not_indexed", "has_index") if not swapped else ([], [])
    in_index_now = cur_f.get("engine_keys")
    if isinstance(in_index_now, dict) and in_index_now:
        # Ушла из «не в индексе» — ещё не «вернулась»: страницу удалили,
        # закрыли noindex или убрали из sitemap. Вернулась та, что в индексе.
        now_keys = set().union(*(set(v) for v in in_index_now.values()))
        recovered = [u for u in recovered if url_key(u) in now_keys]
    newly_off_map, back_on_map = moved("missing_from_sitemap", "has_sitemap")
    same_inputs = (not swapped and not sources_changed
                   and all(has(cur_f, f) == has(old_f, f) for f in ("has_index", "has_sitemap")))
    # Логи ботов были только в одном прогоне: шаг «открыто ИИ-поиском» и
    # разделы ИИ-поиска сравнивать не с чем.
    logs_differ = bool(current.get("ai_crawlers")) != bool(previous.get("ai_crawlers"))

    def sections(key):
        if (key == "segments" and not same_inputs) or (key == "ai_segments" and logs_differ):
            # Потери раздела считаются по другим шагам — разница ничего не значит.
            return {"rows": [], "new_gaps": [], "closed_gaps": []}
        if key == "ai_segments" and not (current.get(key) and previous.get(key)):
            # Без --logs в одном из прогонов разделов ИИ-поиска нет вовсе:
            # «разрыв закрыт» значило бы только «логов не дали».
            return {"rows": [], "new_gaps": [], "closed_gaps": []}
        cur = {r["segment"]: r for r in ((current.get(key) or {}).get("rows") or ())}
        old = {r["segment"]: r for r in ((previous.get(key) or {}).get("rows") or ())}
        hl_now = {h["segment"] for h in ((current.get(key) or {}).get("highlighted") or ())}
        hl_was = {h["segment"] for h in ((previous.get(key) or {}).get("highlighted") or ())}
        rows = []
        for name in sorted(set(cur) & set(old)):
            delta = cur[name]["lost"] - old[name]["lost"]
            if delta:
                rows.append({"segment": name, "before": old[name]["lost"],
                             "after": cur[name]["lost"], "delta": delta})
        rows.sort(key=lambda r: (-abs(r["delta"]), r["segment"]))
        return {"rows": rows, "new_gaps": sorted(hl_now - hl_was),
                "closed_gaps": sorted(hl_was - hl_now)}

    bots_now = {b["name"]: b for b in ((current.get("ai_crawlers") or {}).get("bots") or ())}
    bots_was = {b["name"]: b for b in ((previous.get("ai_crawlers") or {}).get("bots") or ())}
    bots = {
        "appeared": sorted(set(bots_now) - set(bots_was)) if bots_was else [],
        "gone": sorted(set(bots_was) - set(bots_now)) if bots_now else [],
        "pages": [{"name": n, "before": bots_was[n]["pages"], "after": bots_now[n]["pages"],
                   "delta": bots_now[n]["pages"] - bots_was[n]["pages"]}
                  for n in sorted(set(bots_now) & set(bots_was))
                  if bots_now[n]["pages"] != bots_was[n]["pages"]],
    }
    return {
        "steps": steps,
        "newly_not_indexed": newly_lost, "recovered": recovered,
        "newly_off_sitemap": newly_off_map, "back_in_sitemap": back_on_map,
        "segments": sections("segments"), "ai_segments": sections("ai_segments"),
        "bots": bots,
        # Шаги, которые были только в одном из прогонов: «индекс», «sitemap».
        "not_compared": [f[4:] for f in ("has_index", "has_sitemap")
                         if has(cur_f, f) != has(old_f, f)] + (["logs"] if logs_differ else []),
        "sources_changed": sources_changed,
        "site_changed": (current.get("site") or "") != (previous.get("site") or ""),
        "index_sources": {"before": src_was, "after": src_now} if swapped else None,
    }
