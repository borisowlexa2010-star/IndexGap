# -*- coding: utf-8 -*-
"""
Откуда берутся списки страниц — и что каждый список на самом деле доказывает.

Панель вебмастера у человека есть не всегда, а Ahrefs, Semrush, Screaming Frog,
Serpstat, Netpeak или выгрузка из аналитики — почти у каждого. Читать их надо,
но приравнивать друг к другу нельзя: это разные утверждения о мире.

  * **Панель вебмастера** (Search Console, Bing, Яндекс, Naver, Seznam) —
    единственный прямой ответ на вопрос «знает ли поисковик про эту страницу».
    Всё остальное — косвенные признаки.
  * **Аналитика** (GA4, Matomo, Plausible, Umami, Cloudflare) — визит был,
    значит страница точно в индексе. Но только для тех страниц, куда кто-то
    зашёл: молчание аналитики не значит «нет в индексе».
  * **Краулер** (Screaming Frog, Sitebulb, JetOctopus, OnCrawl, Netpeak Spider) —
    обход, а не индекс. Краулер дошёл до страницы; поисковик мог не дойти
    или дойти и отбраковать. Полезно для достижимости, бесполезно для индексации.
  * **Сторонний индекс** (Ahrefs, Semrush, Serpstat, Moz, Similarweb) — это
    их собственный обход и их оценка, а не индекс Google. Хороший прокси
    и плохой источник истины: у Ahrefs страница может быть, а у Google нет,
    и наоборот.

Практический вывод, ради которого модуль и написан: воронку можно строить
на любом из этих источников, но подпись шага обязана меняться вместе
с источником. «Хотя бы в одном индексе» и «известно Ahrefs» — разные строки,
и подменять одну другой значит врать пользователю уверенным тоном.

Форматы читаются те, в которых эти инструменты реально отдают данные:
CSV с любым разделителем и любой кодировкой, XLSX (без сторонних библиотек —
это zip с XML внутри), JSON и NDJSON, простой список адресов в txt,
и XML-карта сайта.
"""

from __future__ import annotations

import csv
import io
import json
import os
import re

from . import core
from .core import SourceError, read_text
from .i18n import N_, tr

# ── что источник доказывает ───────────────────────────────────────────────────

INDEX = "index"            # панель вебмастера
ANALYTICS = "analytics"    # аналитика посещений
CRAWL = "crawl"            # обход краулером
THIRDPARTY = "thirdparty"  # чужой индекс
CITATION = "citation"      # ИИ-ассистент сослался на страницу в ответе
LIST = "list"              # просто список адресов

KIND_TITLE = {
    INDEX: N_("панель вебмастера"),
    ANALYTICS: N_("аналитика"),
    CRAWL: N_("краулер"),
    THIRDPARTY: N_("сторонний индекс"),
    CITATION: N_("цитирование в ИИ-ответах"),
    LIST: N_("список адресов"),
}

KIND_PROVES = {
    INDEX: N_("поисковик знает про страницу — прямой ответ"),
    ANALYTICS: N_("на страницу был визит, значит она в индексе; молчание не значит обратного"),
    CRAWL: N_("краулер дошёл до страницы — это обход, а не индексация"),
    THIRDPARTY: N_("страница есть в индексе стороннего сервиса, а не поисковика"),
    CITATION: N_("ИИ-ассистент сослался на страницу в ответе, значит она у него "
                 "в индексе. Данные — выборка: отсутствие цитирований об индексации "
                 "не говорит ничего"),
    LIST: N_("просто перечень адресов — что он значит, знаешь только ты"),
}


# ── чьи бывают выгрузки ───────────────────────────────────────────────────────
#
# file: подстроки в имени файла. header: подстроки в заголовках столбцов.
# Совпадение по имени файла считается уверенным, по заголовкам — нет:
# у половины инструментов шапка «URL, Clicks, Impressions» и различить их
# нельзя, а тихо выдуманная метка сливает две выгрузки в одну.

TOOLS = {
    # цитирование в ИИ-ответах. Столбец-подпись `citations` не встречается
    # больше ни у одного инструмента: по нему источник узнаётся уверенно.
    # Замер `indexgap cite`: подаётся в doctor через --cite, не через --indexed,
    # поэтому ни по имени файла, ни по шапке не узнаётся.
    "cite-perplexity": {"kind": CITATION, "title": N_("Perplexity (замер indexgap cite)"),
                        "file": (), "header": ()},
    "cite-openai":   {"kind": CITATION, "title": N_("ChatGPT API (замер indexgap cite)"),
                      "file": (), "header": ()},
    "cite-gemini":   {"kind": CITATION, "title": N_("Gemini API (замер indexgap cite)"),
                      "file": (), "header": ()},
    "cite-xai":      {"kind": CITATION, "title": N_("Grok (замер indexgap cite)"),
                      "file": (), "header": ()},
    "copilot":       {"kind": CITATION, "title": "Bing AI Performance (Copilot)",
                      "file": ("aiperformance", "ai-performance", "ai_performance",
                               "copilot"),
                      "header": ("citations", "citation share", "grounding query"),
                      "signature": ("citations",)},

    # панели вебмастера
    # Имя архива Google даёт сам: `<домен>-Performance-on-Search-<дата>.zip`,
    # на любом языке панели. Шапка в русской панели — «Популярные страницы»
    # (без «самые»); в «Kлики» первая буква латинская — опечатка самого Google.
    "google":        {"kind": INDEX, "title": "Google Search Console",
                      "file": ("gsc", "search-console", "searchconsole", "google",
                               "performance-on-search"),
                      "header": ("top pages", "популярные страницы",
                                 "clicks", "impressions", "ctr", "position")},
    "bing":          {"kind": INDEX, "title": "Bing Webmaster Tools",
                      "file": ("bing", "bwt", "wmt", "webmaster"),
                      "header": ("avg. click position", "avg click position",
                                 "clicks", "impressions")},

    "yandex":        {"kind": INDEX, "title": N_("Яндекс.Вебмастер"),
                      "file": ("yandex", "яндекс", "вебмастер"),
                      "header": ("адрес страницы", "показы", "переходы",
                                 "статус", "последнее посещение")},
    "naver":         {"kind": INDEX, "title": "Naver Search Advisor",
                      "file": ("naver",), "header": ("링크", "주소")},
    "seznam":        {"kind": INDEX, "title": "Seznam Webmaster",
                      "file": ("seznam",), "header": ("odkaz", "stránka")},

    # аналитика
    "ga4":           {"kind": ANALYTICS, "title": "Google Analytics 4",
                      "file": ("ga4", "analytics", "googleanalytics", "google-analytics",
                               "google_analytics"),
                      "header": ("page path", "landing page", "sessions",
                                 "views", "путь к странице", "сеансы")},
    "matomo":        {"kind": ANALYTICS, "title": "Matomo",
                      "file": ("matomo", "piwik"),
                      "header": ("unique pageviews", "bounce rate", "label")},
    "plausible":     {"kind": ANALYTICS, "title": "Plausible",
                      "file": ("plausible",),
                      "header": ("visitors", "pageviews", "bounce_rate")},
    "umami":         {"kind": ANALYTICS, "title": "Umami",
                      "file": ("umami",), "header": ("views", "visitors")},
    "cloudflare":    {"kind": ANALYTICS, "title": "Cloudflare Web Analytics",
                      "file": ("cloudflare",), "header": ("requests", "page views")},

    # краулеры
    "screamingfrog": {"kind": CRAWL, "title": "Screaming Frog",
                      "file": ("screamingfrog", "screaming-frog", "screaming_frog",
                               "internal_all", "internal_html"),
                      "header": ("status code", "indexability",
                                 "indexability status", "crawl depth")},
    "sitebulb":      {"kind": CRAWL, "title": "Sitebulb",
                      "file": ("sitebulb",),
                      "header": ("http status code", "crawl source",
                                 "internal url count")},
    "jetoctopus":    {"kind": CRAWL, "title": "JetOctopus",
                      "file": ("jetoctopus",), "header": ("crawl", "status_code")},
    "oncrawl":       {"kind": CRAWL, "title": "OnCrawl",
                      "file": ("oncrawl",), "header": ("urlpath", "fetched")},
    "netpeak":       {"kind": CRAWL, "title": "Netpeak Spider",
                      "file": ("netpeak",), "header": ("код ответа", "глубина")},
    "sitemap":       {"kind": CRAWL, "title": N_("карта сайта"),
                      "file": ("sitemap",), "header": ()},

    # сторонние индексы
    "ahrefs":        {"kind": THIRDPARTY, "title": "Ahrefs",
                      "file": ("ahrefs",),
                      "header": ("url rating", "domain rating", "traffic value",
                                 "current url", "keywords count", "top keyword")},
    "semrush":       {"kind": THIRDPARTY, "title": "Semrush",
                      "file": ("semrush",),
                      "header": ("traffic (%)", "number of keywords",
                                 "traffic cost", "page url")},

    "serpstat":      {"kind": THIRDPARTY, "title": "Serpstat",
                      "file": ("serpstat",), "header": ("потенциальный трафик",)},
    "moz":           {"kind": THIRDPARTY, "title": "Moz",
                      "file": ("moz",), "header": ("page authority", "spam score")},
    "similarweb":    {"kind": THIRDPARTY, "title": "Similarweb",
                      "file": ("similarweb",), "header": ()},
    "keyso":         {"kind": THIRDPARTY, "title": "Keys.so",
                      "file": ("keyso", "keys.so"), "header": ("ключей у страницы",)},
}

# Заголовки, которые встречаются у всех и потому ничего не различают.
GENERIC_HEADERS = frozenset({
    "url", "page", "адрес", "страница", "страницы", "link", "ссылка",
    "path", "views", "clicks", "sessions", "crawl",
})

# Колонка с адресом. Инструментов много, слов для «страницы» — тоже.
URL_COLUMN_HINTS = (
    "url", "страниц", "page", "адрес", "address", "top pages", "landing",
    "current url", "final url", "destination", "путь", "path", "loc",
    "link", "ссылка", "링크", "주소", "odkaz", "stránka", "ページ", "网址",
)

# Колонка с ключевым словом — для `plan`, где датасет тоже приходит
# из Ahrefs, Semrush, Wordstat или Keys.so, а не только из своей таблицы.
KEYWORD_COLUMN_HINTS = (
    "keyword", "ключ", "запрос", "query", "фраза", "phrase", "search term",
    "поисковый запрос", "term", "kw",
)


def guess_column(header: list, hints: tuple) -> int:
    """Номер столбца, чей заголовок похож на нужный. -1, если непохож никакой."""
    lowered = [str(h or "").strip().lower() for h in header]
    for i, name in enumerate(lowered):
        if name in hints:                       # точное совпадение важнее
            return i
    for i, name in enumerate(lowered):
        if any(hint in name for hint in hints):
            return i
    return -1


# ── чтение таблиц ─────────────────────────────────────────────────────────────

_SHEET_RE = re.compile(r"xl/worksheets/sheet\d+\.xml$")
_XML_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def _member(archive, name: str, path: str) -> bytes:
    """Файл из архива — с потолком на размер после распаковки."""
    info = archive.getinfo(name)
    limit = core.MAX_INPUT_BYTES
    if core.too_big(info.file_size):
        raise SourceError(tr("{a0}: «{a1}» внутри архива больше {a2} МБ — читать не стал",
                             a0=path, a1=name, a2=limit // (1024 * 1024)))
    # Размер в заголовке архива пишет тот, кто архив собрал, — поэтому
    # потолок держится и при самом чтении.
    with archive.open(name) as fh:
        data = fh.read(limit + 1)
    if core.too_big(len(data)):
        raise SourceError(tr("{a0}: «{a1}» внутри архива больше {a2} МБ — читать не стал",
                             a0=path, a1=name, a2=limit // (1024 * 1024)))
    return data


def _read_xlsx(path: str) -> list:
    """
    XLSX без сторонних библиотек: это zip с XML внутри.

    Ahrefs, Semrush и Screaming Frog по умолчанию отдают xlsx, и раньше
    пакет на него просто ругался «распакуй сам». Человек, который не
    программирует, на этом и заканчивал.
    """
    import zipfile
    try:
        with zipfile.ZipFile(path) as book:
            names = book.namelist()
            shared = []
            if "xl/sharedStrings.xml" in names:
                root = core.parse_xml(_member(book, "xl/sharedStrings.xml", path))
                for si in root:
                    shared.append("".join(t.text or "" for t in si.iter(_XML_NS + "t")))
            sheets = sorted(n for n in names if _SHEET_RE.search(n))
            if not sheets:
                raise SourceError(tr("{a0}: в книге нет ни одного листа.", a0=path))
            # В книге бывает несколько листов, и адреса не обязательно на
            # первом: у выгрузки Search Console первым идёт лист запросов.
            # Берётся тот, где адресов больше, — как и в архиве с CSV.
            best, best_score = None, -1
            for sheet in sheets:
                rows = _sheet_rows(core.parse_xml(_member(book, sheet, path)), shared)
                score = _url_score(rows)
                if score > best_score:
                    best, best_score = rows, score
            return best
    except zipfile.BadZipFile:
        raise SourceError(
            tr("{a0}: файл начинается как zip-архив, но не открывается ни как xlsx, ни как книга Excel. Если это архив выгрузки — распакуй его и передай файл изнутри; если книга — пересохрани её или отдай CSV.", a0=path))


def _column_of(ref: str) -> int:
    """`D3` → 3: номер столбца из ссылки ячейки, с нуля. -1, если ссылки нет."""
    letters = "".join(ch for ch in (ref or "") if ch.isalpha()).upper()
    if not letters:
        return -1
    index = 0
    for ch in letters:
        index = index * 26 + (ord(ch) - ord("A") + 1)
    return index - 1


def _sheet_rows(root, shared: list) -> list:
    """
    Строки листа. Значение ставится в свой столбец по ссылке ячейки (`r="D3"`).

    Excel, openpyxl и xlsxwriter пустые ячейки не пишут вовсе. Читай их подряд —
    строка с пропуском съезжает влево, адрес попадает в чужой столбец, и
    страница молча выпадает из выгрузки.
    """
    rows = []
    for row in root.iter(_XML_NS + "row"):
        values = []
        for cell in row.iter(_XML_NS + "c"):
            kind = cell.get("t")
            if kind == "inlineStr":
                node = cell.find(_XML_NS + "is")
                text = "".join(t.text or "" for t in node.iter(_XML_NS + "t")) \
                    if node is not None else ""
            else:
                node = cell.find(_XML_NS + "v")
                text = node.text if node is not None and node.text else ""
                if kind == "s" and text.isdigit():
                    index = int(text)
                    text = shared[index] if index < len(shared) else ""
            column = _column_of(cell.get("r"))
            if column > len(values) and column < 16384:
                values.extend([""] * (column - len(values)))
            values.append(text)
        rows.append(values)
    return rows


def _read_lines(text: str) -> list:
    """Простой список адресов: по одному в строке."""
    return [[line.strip()] for line in text.splitlines() if line.strip()]


def _read_json(text: str) -> list:
    """
    JSON или NDJSON. Ищем словари с полем-адресом, иначе — строки-адреса.
    Возвращаем таблицу, чтобы дальше работал общий путь.
    """
    data = None
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        items = []
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                items.append(json.loads(line))
            except (ValueError, RecursionError):
                return []
        data = items
    if isinstance(data, dict):
        for key in ("pages", "rows", "items", "results", "data", "urls"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
        else:
            data = [data]
    if not isinstance(data, list) or not data:
        return []
    if all(isinstance(x, str) for x in data):
        return [[x] for x in data]
    keys = []
    for item in data:
        if isinstance(item, dict):
            for k in item:
                if k not in keys:
                    keys.append(k)
    if not keys:
        return []
    return [keys] + [[str(item.get(k, "")) for k in keys]
                     for item in data if isinstance(item, dict)]


def _read_xml_locs(text: str) -> list:
    # Без ленивого квантора между двумя `\s*`: тот вариант на четырёх
    # килобайтах подобранного ввода думал сорок секунд.
    locs = (u.strip() for u in re.findall(r"<loc>([^<]*)</loc>", text))
    return [[u] for u in locs if u]


def read_table(path: str) -> tuple:
    """
    Любой из живых форматов → (строки, кодировка).

    Порядок проверок идёт от подписи файла к расширению, а не наоборот:
    выгрузку из Ahrefs люди регулярно сохраняют как `.csv`, будучи xlsx.
    """
    import zipfile
    if not os.path.exists(path):
        raise SourceError(tr("Файл не найден: {a0}", a0=path))
    if os.path.isdir(path):
        raise SourceError(tr("{a0} — это каталог, а нужен файл выгрузки.", a0=path))

    with open(path, "rb") as fh:
        head = fh.read(4)
    if head[:2] == b"PK":
        # xlsx и zip с CSV внутри начинаются одинаково. Различает их не
        # расширение, а наличие книги внутри.
        try:
            with zipfile.ZipFile(path) as archive:
                # Минимальный xlsx бывает и без xl/workbook.xml, поэтому
                # признак книги — сам каталог xl/, а не отдельный файл.
                is_workbook = any(n.startswith("xl/")
                                  for n in archive.namelist())
        except zipfile.BadZipFile:
            is_workbook = True          # пусть объяснит чтение книги
        if is_workbook:
            return _read_xlsx(path), "xlsx"
        return _read_zip_tables(path), "zip"

    text, encoding = read_text(path)
    stripped = text.lstrip()
    lower = path.lower()

    if stripped[:1] in "[{" or lower.endswith((".json", ".ndjson", ".jsonl")):
        rows = _read_json(text)
        if rows:
            return rows, encoding
    if stripped[:1] == "<" or lower.endswith(".xml"):
        rows = _read_xml_locs(text)
        if rows:
            return rows, encoding

    return _rows_from_text(text), encoding


_BARE_URL = re.compile(r"^(?:https?://|/)\S*$")
# `sep=;` — подсказка Excel о разделителе в первой строке CSV.
_SEP_HINT = re.compile(r'^\s*"?sep=.?"?\s*$', re.I)


def _rows_from_text(text: str) -> list:
    """Текст таблицы → строки. Отдельно, потому что нужен и внутри архива."""
    # NUL в ячейке: Python до 3.11 отвергал из-за него всю выгрузку.
    text = text.replace("\x00", "")
    # GA4 начинает CSV с шапки из строк `# …` и пустой строки. Судить о том,
    # таблица это или список, по первой физической строке нельзя: шапка
    # превращала выгрузку в список из одной ячейки на строку.
    lines = text.splitlines(keepends=True)
    start = 0
    while start < len(lines) and (not lines[start].strip()
                                  or lines[start].lstrip().startswith("#")
                                  or _SEP_HINT.match(lines[start])):
        start += 1
    # Заголовок отчёта над таблицей («Pages report», пустая строка, шапка):
    # строки без разделителя, за которыми идёт таблица, — не список адресов.
    probe = start
    while (probe < len(lines) and probe - start < 3
           and not any(ch in lines[probe] for ch in ",;\t|")
           and not _BARE_URL.match(lines[probe].strip())):
        probe += 1
    if (probe > start and probe < len(lines) and any(ch in lines[probe] for ch in ",;\t|")
            and not _BARE_URL.match(lines[probe].strip())):
        start = probe
    text = "".join(lines[start:])
    first = text.splitlines()[0] if text.strip() else ""
    if not any(ch in first for ch in ",;\t|"):
        return _read_lines(text)
    # Список адресов без шапки, где в самом адресе есть запятая или `;`:
    # `?x=1,2`, `;jsessionid=`. Разбор как CSV резал адрес на запятой.
    sample = [line.strip() for line in text.splitlines()[:50] if line.strip()]
    if sample and all(_BARE_URL.match(line) for line in sample):
        return _read_lines(text)

    try:
        dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    # Предел модуля csv — 131 072 символа на ячейку. Ячейка длиннее (текст
    # страницы в выгрузке краулера) роняла команду трейсбеком.
    csv.field_size_limit(core.MAX_INPUT_BYTES)
    try:
        return list(csv.reader(io.StringIO(text, newline=""), dialect))
    except csv.Error as exc:
        raise SourceError(tr("таблица не читается ({a0})", a0=exc))


def _url_score(rows: list) -> int:
    """Сколько в таблице ячеек, похожих на адрес. Лист без адресов нам не нужен."""
    score = 0
    for row in rows[1:200]:
        for cell in row:
            value = str(cell or "").strip()
            if value.startswith(("http://", "https://")) or value.startswith("/"):
                score += 1
                break
    return score


def _read_zip_tables(path: str) -> list:
    """
    Архив с таблицами внутри — не книга xlsx.

    Кнопка Export в Google Search Console отдаёт именно такой zip: внутри
    `Pages.csv`, `Queries.csv`, `Countries.csv` и остальные. Оба формата
    начинаются на `PK`, и раньше архив уходил в чтение книги — человек
    получал «в книге нет листов» и никакой подсказки.

    Имена внутри архива GSC переводит на язык панели (`Страницы.csv`),
    поэтому нужный лист выбирается по содержимому: тот, где больше всего
    похожих на адреса ячеек. Лист запросов адресов не содержит и проигрывает.
    """
    import zipfile
    best, best_score = None, 0
    try:
        with zipfile.ZipFile(path) as archive:
            members = [n for n in archive.namelist()
                       if not n.endswith("/") and "__MACOSX" not in n]
            # Потолок — на все таблицы архива вместе, а не на каждую: zip в
            # 2,5 МБ из десяти таблиц по 99 МБ занимал doctor на минуты.
            tables = [n for n in members if n.lower().endswith((".csv", ".tsv", ".txt"))]
            total = sum(archive.getinfo(n).file_size for n in tables)
            for name in tables:
                if core.too_big(total):
                    raise SourceError(tr("{a0}: таблицы внутри архива вместе больше {a1} МБ — "
                                         "читать не стал", a0=path,
                                         a1=core.MAX_INPUT_BYTES // (1024 * 1024)))
                try:
                    raw = _member(archive, name, path)
                except SourceError:
                    raise
                except Exception:
                    continue
                total += max(0, len(raw) - archive.getinfo(name).file_size)
                for codec in ("utf-8-sig", "utf-8", "cp1251", "latin-1"):
                    try:
                        text = raw.decode(codec)
                        break
                    except UnicodeDecodeError:
                        continue
                else:
                    continue
                rows = _rows_from_text(text)
                score = _url_score(rows)
                if score > best_score:
                    best, best_score = rows, score
    except zipfile.BadZipFile:
        raise SourceError(tr("{a0}: архив не читается — файл повреждён "
                             "или скачался не полностью.", a0=path))

    if best is None:
        raise SourceError(tr(
            "{a0}: внутри архива нет таблицы с адресами страниц. Если это "
            "выгрузка из Search Console, распакуй архив и передай из него "
            "файл со страницами (`Pages.csv`, в русской панели "
            "«Страницы.csv»).", a0=path))
    return best


# Строка «Issue» в Metadata.csv: так Search Console подписывает выгрузку
# одной причины из отчёта «Индексирование страниц». Есть она только у причин,
# по которым страница НЕ в индексе.
_ISSUE_KEYS = {"issue", "reason", "проблема", "причина", "problem", "problème",
               "problema", "grund", "motivo", "問題", "问题", "probleem", "sorun", "문제"}


def zip_issue(path: str) -> str:
    """
    Причина, по которой страницы из архива не в индексе, — или пустая строка.

    Архив «Crawled - currently not indexed» внешне не отличается от архива
    проиндексированных страниц: тот же Table.csv с адресами. Отличает их одна
    строка в соседнем Metadata.csv, и без неё список отвергнутых страниц
    читался как доказательство индекса.
    """
    import zipfile
    try:
        with zipfile.ZipFile(path) as archive:
            if any(n.startswith("xl/") for n in archive.namelist()):
                return _xlsx_issue(archive, path)
            for name in archive.namelist():
                if name.endswith("/") or "__MACOSX" in name:
                    continue
                if not name.lower().endswith((".csv", ".tsv", ".txt")):
                    continue
                if archive.getinfo(name).file_size > 64 * 1024:
                    continue
                try:
                    raw = archive.read(name)
                except Exception:
                    continue
                # Как у Table.csv рядом: Metadata.csv, пересохранённый в Excel,
                # бывает в UTF-16 или cp1251 — и тогда «не в индексе» терялось.
                if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
                    text = raw.decode("utf-16", "replace")
                else:
                    for codec in ("utf-8-sig", "cp1251"):
                        try:
                            text = raw.decode(codec)
                            break
                        except UnicodeDecodeError:
                            text = raw.decode("utf-8-sig", "replace")
                for row in _rows_from_text(text):
                    if (len(row) >= 2 and str(row[0]).strip().lower() in _ISSUE_KEYS
                            and str(row[1]).strip()):
                        return str(row[1]).strip()
    except (zipfile.BadZipFile, OSError):
        return ""
    return ""


def _issue_in(rows: list) -> str:
    for row in rows:
        if (len(row) >= 2 and str(row[0]).strip().lower() in _ISSUE_KEYS
                and str(row[1]).strip()):
            return str(row[1]).strip()
    return ""


def _xlsx_issue(book, path: str) -> str:
    """Та же строка «Issue» на листе Metadata книги xlsx."""
    names = book.namelist()
    try:
        shared = []
        if "xl/sharedStrings.xml" in names:
            root = core.parse_xml(_member(book, "xl/sharedStrings.xml", path))
            for si in root:
                shared.append("".join(t.text or "" for t in si.iter(_XML_NS + "t")))
        for sheet in sorted(n for n in names if _SHEET_RE.search(n)):
            if book.getinfo(sheet).file_size > 64 * 1024:
                continue
            found = _issue_in(_sheet_rows(core.parse_xml(_member(book, sheet, path)), shared))
            if found:
                return found
    except (SourceError, ValueError, SyntaxError):
        return ""
    return ""


def signature_of(header: list) -> tuple:
    """(имя, вид) по столбцу-подписи — или пустые строки, если подписи нет."""
    lowered = {str(h or "").strip().lower() for h in (header or [])}
    for tool, meta in TOOLS.items():
        if any(sig in lowered for sig in meta.get("signature", ())):
            return tool, meta["kind"]
    return "", ""


# ── чей это файл ──────────────────────────────────────────────────────────────

def identify(path: str, header: list) -> tuple:
    """
    Возвращает (имя, вид, уверенно ли).

    Имя файла — сильный признак: человек сам назвал файл `ahrefs-pages.csv`.
    Заголовки — слабый: у панели вебмастера и у стороннего сервиса они
    совпадают почти дословно. При ничьей честный ответ — «не знаю»:
    выдуманная метка сливает две выгрузки в одну и убивает сравнение,
    ради которого отчёт и строится.
    """
    lowered = {str(h or "").strip().lower() for h in (header or [])}
    # Столбец-подпись: есть только у одного инструмента, поэтому решает
    # уверенно и раньше имени файла. `bing-pages.csv` стал неоднозначен —
    # у Bing два экспорта, а столбца `citations` у панели индекса нет.
    tool, kind = signature_of(header)
    if tool:
        return tool, kind, True

    named = _tool_in_name(path)
    if named:
        return named, TOOLS[named]["kind"], True

    # Строка «Issue» в Metadata — подпись выгрузки причины из Search Console.
    if zip_issue(path):
        return "google", TOOLS["google"]["kind"], True

    scores = {}
    for tool, meta in TOOLS.items():
        # Универсальные слова не голосуют: «url» и «page» есть в любой выгрузке,
        # и на живом JSON из двух полей `url, status` они уверенно назначали
        # файл краулером Sitebulb. Решают только различающие заголовки.
        hints = tuple(h for h in meta["header"] if h not in GENERIC_HEADERS)
        if not hints:
            continue
        # Признак голосует один раз, сколько бы столбцов его ни содержало:
        # в выгрузке Ahrefs три столбца со словом position («Previous
        # position», «Current position», «Position change»), и три голоса
        # делали её Search Console.
        score = sum(1 for hint in hints if any(hint in h for h in lowered))
        # Точное совпадение редкого заголовка весит больше общего вхождения.
        score += sum(1 for hint in hints if hint in lowered)
        if score:
            scores[tool] = score
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    if not ranked or ranked[0][1] < 2:
        return "", "", False
    if len(ranked) > 1 and ranked[0][1] == ranked[1][1]:
        return "", "", False
    return ranked[0][0], TOOLS[ranked[0][0]]["kind"], False


# Домен сайта в начале имени: так называют файлы Search Console, Ahrefs и
# Semrush. В нём случайно находились имена инструментов.
_LEADING_DOMAIN = re.compile(r"^(?:[a-z0-9-]+\.)+[a-z]{2,}(?=[-_ .])")


def _tool_in_name(path: str) -> str:
    """
    Инструмент, названный в имени файла целым словом, — или пустая строка.

    Раньше искалась подстрока, и находилась она в имени сайта: `bing` в
    `plumbing-pros.com` и `climbing.shop`, `gsc` в `dogscare.com`. Теперь
    домен в начале имени отбрасывается, а совпадение должно быть словом.
    Из нескольких берётся то, что стоит раньше, а при равенстве — длиннее:
    `yandex-webmaster` — это Яндекс, `google-analytics` — аналитика.
    """
    name = os.path.splitext(os.path.basename(path).lower())[0]
    name = _LEADING_DOMAIN.sub("", name)
    best = None
    for tool, meta in TOOLS.items():
        for hint in meta["file"]:
            found = re.search(r"(?<![a-z0-9а-яё])" + re.escape(hint) + r"(?![a-z0-9а-яё])", name)
            if found:
                rank = (found.start(), -len(hint))
                if best is None or rank < best[0]:
                    best = (rank, tool)
    return best[1] if best else ""


def nearest_tool(name: str) -> str:
    """Самое похожее известное имя источника — для подсказки при опечатке."""
    import difflib
    close = difflib.get_close_matches((name or "").lower(), list(TOOLS) + ["gsc"], n=1, cutoff=0.6)
    return close[0] if close else ""


def kind_of(name: str) -> str:
    """Вид источника по его имени. Незнакомое имя — просто список адресов."""
    meta = TOOLS.get((name or "").lower())
    return meta["kind"] if meta else LIST


def title_of(name: str) -> str:
    meta = TOOLS.get((name or "").lower())
    return tr(meta["title"]) if meta else name


def parse_spec(spec: str) -> tuple:
    """
    `google=exports/gsc.csv` -> ("google", "exports/gsc.csv")
    `ahrefs=pages.xlsx`      -> ("ahrefs", "pages.xlsx")
    `exports/bing.csv`       -> ("", "exports/bing.csv") — определим сами
    """
    # Путь, который существует, — путь, даже если в нём есть знак равенства:
    # `x/utm=1/pages.csv` читался как метка `x/utm` и файл `1/pages.csv`.
    if os.path.exists(spec):
        return "", spec.strip()
    if "=" in spec:
        name, _, path = spec.partition("=")
        name = name.strip().lower()
        if name and not os.path.exists(name):     # защита от путей вида C:=...
            return name, path.strip()
    return "", spec.strip()


def describe(names: list) -> list:
    """Что каждый переданный источник на самом деле доказывает."""
    lines, seen = [], set()
    for name in names:
        kind = kind_of(name)
        if kind in seen:
            continue
        seen.add(kind)
        lines.append(f"{tr(KIND_TITLE[kind])}: {tr(KIND_PROVES[kind])}")
    return lines


def index_grade(names: list) -> str:
    """
    Какой подписью честно назвать шаг воронки при таком наборе источников.
    """
    kinds = {kind_of(n) for n in names if n}
    if not kinds:
        return ""
    if kinds == {INDEX}:
        return tr("Хотя бы в одном индексе")
    if kinds <= {INDEX, ANALYTICS}:
        return tr("Известно поисковику или было посещено")
    if kinds == {CRAWL}:
        return tr("Найдено краулером (это обход, а не индекс)")
    if kinds == {THIRDPARTY}:
        return tr("Известно стороннему сервису (не индекс поисковика)")
    return tr("Есть хотя бы в одном источнике")


# ── частотность: откуда брать спрос (справочно) ──────────────────────────────
#
# Пакет частотность не скачивает: семантика приходит готовым файлом (`plan`),
# в том числе выгрузкой Wordstat. Справка нужна, чтобы назвать рабочий путь:
# методы Wordstat в API Директа с 18.10.2026 не отвечают, замена — Wordstat
# в Yandex Cloud Search API. Цена и лимиты — `indexgap/data/yandex.json`,
# с датой: они меняются чаще, чем код.

def wordstat() -> dict:
    """Справка о Wordstat в Yandex Cloud Search API: цена, лимиты, дата."""
    from . import refdata
    return refdata.load("yandex.json")["wordstat"]


def wordstat_note() -> str:
    from . import refdata
    info = wordstat()
    limits = info.get("limits") or {}
    return tr("частотность для Яндекса — {a0}: {a1}, не больше {a2} запросов в час и {a3} в "
              "сутки (данные {a4}; {a5})",
              a0=info.get("title", "Wordstat"), a1=refdata.text(info.get("price_note")),
              a2=limits.get("per_hour", "?"), a3=limits.get("per_day", "?"),
              a4=info.get("date", ""), a5=info.get("docs", ""))


def direct_api_error(status) -> str:
    """
    Понятные слова для ошибки API Директа при запросе частотности.

    Код 509 у методов Wordstat — не перегрузка, которую можно переждать:
    методы выключены, и повтор ничего не даст.
    """
    from . import refdata
    moved = (wordstat().get("direct_api") or {})
    try:
        code = int(status)
    except (TypeError, ValueError):
        return ""
    if code != int(moved.get("http_status") or 509):
        return ""
    return tr("API Директа ответил {a0}: {a1}. Повтор не поможет — бери частотность из {a2} "
              "({a3})", a0=code, a1=refdata.text(moved.get("note")),
              a2=wordstat().get("title", "Wordstat"), a3=wordstat().get("docs", ""))
