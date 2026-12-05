# -*- coding: utf-8 -*-
"""
Наряды на починку: находки проверки → задания, по которым работает агент.

Симметрия с `plan`. Там бриф пишется ДО генерации и говорит, какой должна
быть новая страница. Здесь бриф пишется ПОСЛЕ проверки и говорит, что именно
на существующей странице не так и чем это чинится.

**Пакет по-прежнему ничего не пишет и не переписывает.** Он формулирует
задачу; текст пишет человек или агент. Это не осторожность, а условие, при
котором проверки вообще имеют смысл: главная находка пакета сверяет числа
на странице со строкой датасета, и если бы те же числа подставил сам пакет,
проверка проверяла бы себя и всегда была бы зелёной.

Три правила раскладки, без которых наряды превратились бы в тот же шум,
что и отчёт из трёх тысяч строк:

  * **Свойство шаблона — один наряд, а не три тысячи.** Код, срабатывающий
    почти на всех страницах (или почти на всех страницах одного языка),
    чинится один раз в шаблоне. Такие находки уходят в `_template.md`.
  * **Дубли чинятся группами.** 588 почти-дублей на живом каталоге — это
    72 группы. Наряд выписывается на группу: одна страница остаётся, остальные
    разводятся по интентам. Наряд на страницу тут бесполезен: в одиночку
    её не починить.
  * **Свойства сайта — отдельно.** robots.txt, hreflang-кластер, разметка
    относятся к сайту, а не к странице, и живут в `_site.md`.
"""

from __future__ import annotations

import os
import re
from collections import defaultdict

from . import findings as _findings
from .core import SourceError
from .i18n import tr

# Что делать — императивом. Описание кода объясняет, что случилось;
# здесь сказано, что с этим делать руками.
# Тексты живут в реестре находок (`indexgap.findings.TABLE`); здесь — вид
# только для чтения под прежним именем.
FIX = _findings.FIX

# Находки, которые чинятся один раз в шаблоне, а не постранично.
GROUPED = {"near-duplicate", "similar"}
# Находки о сайте целиком (`scope: "site"` в реестре находок).
SITE_LEVEL = _findings.SITE_LEVEL

HEADER = "<!-- indexgap-brief -->"


# Предел имени файла — 255 байт; кириллица — два байта на букву.
_NAME_BYTES = 150


def _fit(name: str) -> str:
    """Часть пути, которая влезет в имя файла: длинная — обрезка и хеш."""
    if len(name.encode("utf-8")) <= _NAME_BYTES:
        return name
    import hashlib
    digest = hashlib.blake2b(name.encode("utf-8"), digest_size=4).hexdigest()
    cut = name.encode("utf-8")[:_NAME_BYTES - len(digest) - 1].decode("utf-8", "ignore")
    return f"{cut.rstrip('-')}-{digest}"


def _slug(url: str) -> str:
    from urllib.parse import unquote
    path = re.sub(r"^https?://[^/]+", "", url or "")
    # Адрес страницы закодирован (%D0%B0…): без раскодирования кириллический
    # путь давал имя из обломков кодировки длиннее 255 байт, и запись падала.
    path = unquote(path).strip("/")
    path = re.sub(r"[^\w\-/]+", "-", path, flags=re.UNICODE).strip("-/")
    path = "/".join(_fit(part) for part in path.split("/"))
    return path or "index"


def _fix(code: str) -> str:
    found = FIX.get(code)
    return tr(found) if found else ""


def _where(page, root: str) -> str:
    """
    Путь к файлу — от корня проекта, то есть от текущего каталога. Путь от
    каталога страниц (`plumbing/dallas/index.html` вместо
    `out/plumbing/dallas/index.html`) из корня проекта не существует.
    Если страницы лежат вне текущего каталога — от каталога страниц.
    """
    path = getattr(page, "path", "") or ""
    if not path:
        return path
    # Прямые слэши на любой системе: наряд читают и люди, и агенты, и путь в
    # нём должен совпадать с тем, что лежит в репозитории.
    for base in (os.getcwd(), root):
        if not base:
            continue
        try:
            # realpath с обеих сторон: на macOS /var — это /private/var.
            rel = os.path.relpath(os.path.realpath(path), os.path.realpath(base))
        except ValueError:                     # разные диски в Windows
            continue
        if not rel.startswith(".."):
            return rel.replace(os.sep, "/")
    return path.replace(os.sep, "/")


def _is_built(page) -> bool:
    """HTML — результат сборки; Markdown — исходник, его и правят."""
    return (getattr(page, "path", "") or "").lower().endswith((".html", ".htm"))


def _built_note() -> str:
    return tr("Это собранный файл: правка в нём пропадёт при следующей сборке. Чини "
              "источник — шаблон, строку данных или генератор — и пересобери. Путь "
              "показывает, какой шаблон и какая строка дали эту страницу.")


def _verify(verify: str, site: str) -> list:
    command = verify or f"indexgap check{' --site ' + site if site else ''}"
    return ["", tr("Проверить результат (после пересборки, если страницы собираются):"),
            "", "```bash", command, "```"]


def _requirements(cfg: dict, profile_title: str = "", has_rows: bool = True,
                  unmatched: bool = False) -> list:
    """Чему страница обязана удовлетворять после починки — из настроек проекта."""
    out = []
    if profile_title:
        out.append(tr("профиль: {a0}", a0=tr(profile_title)))
    out.append(tr("объём основного текста: не меньше {a0} слов", a0=cfg.get("thin_words", 250)))
    out.append(tr("title {a0}–{a1} знаков ширины, description {a2}–{a3}",
                  a0=cfg.get("title_min", 20), a1=cfg.get("title_max", 65),
                  a2=cfg.get("description_min", 70), a3=cfg.get("description_max", 165)))
    out.append(tr("похожесть с соседними страницами ниже {a0:.2f}",
                  a0=cfg.get("near_duplicate", 0.8)))
    # Требовать сверки чисел с датасетом там, где датасета нет, — значит
    # выдать заведомо непроверяемое требование.
    if has_rows and not unmatched:
        out.append(tr("ни одного числа, которого нет в строке датасета"))
    elif unmatched:
        out.append(tr("страница не сопоставлена со строкой датасета — её числа НЕ "
                      "проверялись. Если это страница строки, назови строку: `keyword:` "
                      "во фронтматтере или <meta name=\"keyword\"> в шаблоне"))
    return out


def build(pages: list, analysis: dict, cfg: dict = None,
          template_notes: list = None, rows_by_key: dict = None,
          profile_title: str = "", site: str = "", root: str = "",
          verify: str = "", stack: dict = None) -> list:
    """
    Собирает наряды. Возвращает список словарей: имя файла, заголовок, тело.

    `stack` — на чём собран сайт (`stacks.detect`): у `js-shell` к общему
    совету добавляется совет под этот стек.

    Ничего не пишет на диск — это делает `write`.
    """
    from .checks import CONFIG as CHECK_DEFAULTS

    # Пороги в требованиях наряда должны быть теми же, по которым выписана
    # находка. Свои значения по умолчанию здесь означали бы «почини до 250
    # слов» там, где проверка требует 400.
    cfg = {**CHECK_DEFAULTS, **(cfg or {})}
    by_page = defaultdict(list)
    site_issues, grouped_issues = [], []
    # Код шаблона → адреса, которые забирает его наряд. Заметка без адресов
    # (простая строка) забирает код со всего сайта.
    template_codes = {}
    for note in template_notes or ():
        match = re.search(r"`([a-z\-]+)`", note)
        if match:
            scope = getattr(note, "urls", None) or None
            have = template_codes.get(match.group(1), set())
            template_codes[match.group(1)] = (None if scope is None or have is None
                                              else have | scope)

    for level, url, code, message in analysis.get("issues", ()):
        if code in SITE_LEVEL or not url or url == "robots.txt":
            site_issues.append((level, url, code, message))
        elif code in GROUPED:
            grouped_issues.append((level, url, code, message))
        elif code in template_codes and (template_codes[code] is None
                                         or url in template_codes[code]):
            continue                      # уйдёт в наряд на шаблон
        else:
            by_page[url].append((level, code, message))

    from .stacks import fix_line
    stack_fix = fix_line(stack)

    def advise(code: str) -> list:
        fix = _fix(code)
        out = [f"  {tr('Что делать:')} {fix}"] if fix else []
        if code == "js-shell" and stack_fix:
            out.append(f"  {stack_fix}")
        return out

    briefs = []
    known = {p.url: p for p in pages}
    requirements = _requirements(cfg, profile_title, bool(rows_by_key))

    # ── шаблон ────────────────────────────────────────────────────────────────
    if template_notes:
        body = [tr("Эти находки срабатывают почти на всех страницах. Это свойство "
                   "шаблона, а не список страниц: правится один раз в шаблоне "
                   "и исчезает везде."), ""]
        for note in template_notes:
            body.append(f"- {note}")
            match = re.search(r"`([a-z\-]+)`", note)
            body += advise(match.group(1)) if match else []
        body += _verify(verify, site)
        briefs.append({"name": "_template.md", "kind": "template",
                       "title": tr("Починка шаблона"), "body": "\n".join(body),
                       "count": len(template_notes)})

    # ── сайт целиком ──────────────────────────────────────────────────────────
    if site_issues:
        body = [tr("Свойства сайта, а не отдельных страниц: robots.txt, разметка, "
                   "связи языковых версий."), ""]
        for _level, _url, code, message in site_issues:
            body.append(f"- `{code}` — {message}")
            body += advise(code)
        body += _verify(verify, site)
        briefs.append({"name": "_site.md", "kind": "site",
                       "title": tr("Починка на уровне сайта"),
                       "body": "\n".join(body), "count": len(site_issues)})

    # ── группы дублей ─────────────────────────────────────────────────────────
    from .checks import _clusters

    # Пара, оба конца которой приняты через ignore, — решение владельца:
    # «в счёт и в наряды не идут» касается и наряда на группу.
    accepted_dup = {url for _l, url, code, _m in analysis.get("accepted") or ()
                    if code == "near-duplicate"}
    still_dup = {url for _l, url, code, _m in analysis.get("issues", ())
                 if code == "near-duplicate"}
    accepted_dup -= still_dup
    pairs = [(a.url, b.url, j) for a, b, j in analysis.get("duplicates", ())
             if j >= cfg.get("near_duplicate", 0.8)
             and not (a.url in accepted_dup and b.url in accepted_dup)]
    edges = [(a, b) for a, b, _j in pairs]
    alike = defaultdict(float)
    for a, b, j in pairs:
        alike[a] = max(alike[a], j)
        alike[b] = max(alike[b], j)
    for number, group in enumerate(_clusters(edges), 1):
        if len(group) < 2:
            continue
        members = [known.get(url) for url in group]
        langs = {(p.lang or "").lower().split("-")[0] for p in members if p is not None}
        langs.discard("")
        rows = [(rows_by_key or {}).get(url) for url in group]
        distinct = {tuple(sorted((r or {}).items())) for r in rows if r}
        if len(langs) > 1:
            # Непереведённая версия: canonical на одну из них выбросит язык.
            advice = tr("Что делать: страницы на разных языках совпадают текстом — "
                        "перевод не сделан. Переведи каждую версию. Canonical на одну "
                        "из них выбросит языковую версию из поиска.")
        elif len(distinct) > 1:
            # Двадцать четыре города из разных строк — дублирует их шаблон.
            advice = tr("Что делать: страницы собраны из разных строк датасета — "
                        "дублирует их шаблон, а не интент. Чини шаблон: больше данных "
                        "своей строки, разделы, которые зависят от данных. Склеивать их "
                        "canonical'ом нельзя — пропадут настоящие страницы.")
        elif not all(rows):
            # Строки датасета известны не для всех страниц группы: франкфурт
            # и штутгарт без --dataset выглядят одинаково. Приказ склеить их
            # убрал бы настоящую страницу города.
            advice = tr("Что делать: сначала реши, один ли это интент. Если страницы "
                        "отвечают на разные запросы (город, модель, услуга) — дублирует "
                        "их шаблон: дай каждой больше данных своей строки и разделы, "
                        "которые от них зависят; canonical здесь спрятал бы настоящие "
                        "страницы. Если интент один — оставь одну страницу основной, "
                        "а с остальных поставь canonical на неё или убери лишнюю строку "
                        "из датасета (её покажет `indexgap plan`).")
        else:
            advice = tr("Что делать: выбери одну страницу как основную и разведи "
                        "остальные по разным интентам — у каждой должен быть свой "
                        "вопрос, на который она отвечает. Если развести нечем — это "
                        "один интент: убери лишнюю строку из датасета (её покажет "
                        "`indexgap plan`) или поставь с остальных страниц canonical на "
                        "основную.")
        # Код находки называется и здесь: по нему наряд сверяют с отчётом.
        body = ["`near-duplicate` — "
                + tr("{a0} страниц почти совпадают друг с другом. Поисковик "
                     "оставит в индексе одну.", a0=len(group)), "", advice,
                tr("Обычные ссылки на соседние страницы и хабы оставь: ссылка не "
                   "делает страницы разными, но и не вредит им."), "",
                tr("Страницы группы (наибольшее совпадение с другой страницей группы):")]
        for url in group:
            page = known.get(url)
            where = f" — `{_where(page, root)}`" if page is not None else ""
            body.append(f"- {url}{where} — {alike[url]:.0%}")
        body += _verify(verify, site)
        # Имя — от первого адреса группы, а не от её номера: одна новая пара
        # раньше перенумеровывала сотни файлов, и каждый коммит нарядов был
        # шумом во всю их ширину.
        briefs.append({"name": f"_duplicates/{_fit(_slug(sorted(group)[0]).replace('/', '--'))}.md",
                       "kind": "group",
                       "title": tr("Группа почти-дублей №{a0}", a0=number),
                       "body": "\n".join(body), "count": len(group)})

    # ── постранично ───────────────────────────────────────────────────────────
    from .checks import weight
    order = {"critical": 0, "warning": 1, "info": 2}
    for url in sorted(by_page, key=lambda u: (
            min(order.get(l, 3) for l, _c, _m in by_page[u]), -len(by_page[u]), u)):
        found = by_page[url]
        page = known.get(url)
        body = []
        if page is not None:
            body.append(tr("Файл: `{a0}`", a0=_where(page, root)))
            if _is_built(page):
                body.append(_built_note())
        body.append(tr("Адрес: {a0}", a0=url))
        body.append("")
        body.append(tr("Что не так:"))
        for level, code, message in sorted(found, key=lambda i: (order.get(i[0], 3),
                                                                 weight(i[1]))):
            body.append(f"- **`{code}`** ({level}) — {message}")
            body += advise(code)
        row = (rows_by_key or {}).get(url)
        if row:
            body += ["", tr("Данные строки датасета — единственный источник чисел "
                            "для этой страницы:")]
            for key, value in row.items():
                if (value or "").strip():
                    body.append(f"- {key}: {value}")
        body += ["", tr("Чему страница должна удовлетворять после починки:")]
        own = (_requirements(cfg, profile_title, True, unmatched=True)
               if rows_by_key and not row else requirements)
        for line in own:
            body.append(f"- {line}")
        body += ["", tr("Ничего не выдумывать. Если данных нет, раздел не пишем.")]
        body += _verify(verify, site)
        briefs.append({"name": _slug(url) + ".md", "kind": "page", "url": url,
                       "title": tr("Починка страницы"), "body": "\n".join(body),
                       "count": len(found),
                       "worst": min(order.get(l, 3) for l, _c, _m in found)})
    return _unique_names(briefs)


def _unique_names(briefs: list) -> list:
    """
    У каждого наряда свой файл. `/rent/new.york/` и `/rent/new-york/` дают
    одно имя `rent/new-york.md`, и второй наряд затирал первый: критичная
    находка оставалась без наряда, а счётчик файлов врал. Имя без регистра —
    на macOS и Windows `Rent.md` и `rent.md` тоже один файл. Простое имя
    достаётся первому по адресу, остальным — `-2`, `-3`, стабильно между
    прогонами.
    """
    groups = defaultdict(list)
    for brief in briefs:
        groups[brief["name"].lower()].append(brief)
    taken = set(groups)
    for same in groups.values():
        if len(same) < 2:
            continue
        same.sort(key=lambda b: (b.get("url") or "", b.get("body") or ""))
        stem = same[0]["name"][:-3]
        n = 1
        for brief in same[1:]:
            while True:
                n += 1
                name = f"{stem}-{n}.md"
                if name.lower() not in taken:
                    break
            taken.add(name.lower())
            brief["name"] = name
    return briefs


def write(briefs: list, out_dir: str, limit: int = 0) -> dict:
    """
    Раскладывает наряды по файлам. Существующие наряды перезаписывает —
    это отчёт, а не исходник; пользовательских правок в нём быть не должно.
    """
    if not out_dir:
        raise SourceError(tr("не указан каталог для нарядов"))
    root = os.path.abspath(out_dir)
    shared = [b for b in briefs if b["kind"] != "page"]
    pages = [b for b in briefs if b["kind"] == "page"]
    pages.sort(key=lambda b: (b.get("worst", 3), -b["count"]))
    skipped = 0
    if limit and len(pages) > limit:
        skipped = len(pages) - limit
        pages = pages[:limit]

    # Наряды прошлого прогона, которых в этом нет, убираются: задание на
    # страницу, которую уже удалили или починили, — устаревшее задание.
    # Убирается только то, что несёт метку наряда; чужие файлы не трогаются.
    keep = {os.path.normpath(os.path.join(root, b["name"])) for b in shared + pages}
    for base, _dirs, files in os.walk(root):
        for name in files:
            path = os.path.normpath(os.path.join(base, name))
            if path in keep or not name.endswith(".md"):
                continue
            try:
                with open(path, "r", encoding="utf-8", errors="ignore") as fh:
                    mine = fh.read(len(HEADER) + 8).lstrip().startswith(HEADER)
                if mine:
                    os.remove(path)
            except OSError:
                pass

    written = []
    for brief in shared + pages:
        path = os.path.join(root, brief["name"])
        os.makedirs(os.path.dirname(path) or root, exist_ok=True)
        text = (f"{HEADER}\n---\nkind: {brief['kind']}\n"
                + (f"url: {brief['url']}\n" if brief.get("url") else "")
                + f"findings: {brief['count']}\n---\n\n"
                + f"# {brief['title']}\n\n{brief['body']}\n")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        written.append(os.path.relpath(path, root))
    return {"written": written, "skipped": skipped, "dir": root}
