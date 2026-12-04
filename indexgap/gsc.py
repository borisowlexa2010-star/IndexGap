# -*- coding: utf-8 -*-
"""
Выгрузки показов Search Console — строками «запрос, страница, дата, клики,
показы, позиция», а не списком адресов.

`sources` читает любую таблицу и выбирает из неё адреса страниц: для воронки
индекса этого хватает. Для CTR нужно другое — каждая строка с числами,
запросом и, если есть, датой. Модуль отдельный, чтобы им пользовались и
`indexgap ctr-gap`, и другие команды, которым нужны показы по дням.

Читаются только форматы, у которых есть живой образец или документация:

  * кнопка «Экспорт» в отчёте «Эффективность» Search Console — zip с CSV
    (`Queries.csv`, `Pages.csv`, `Dates.csv`, …) или книга xlsx с теми же
    листами. Заголовки переведены на язык панели: «Популярные запросы»,
    «Kлики» (с латинской K — так у Google), «Показы», «CTR», «Позиция»;
  * CSV в духе API Search Console: `date,page,query,clicks,impressions,ctr,position`;
  * ответы Ahrefs API `gsc-pages` (`page, clicks, impressions, ctr, position,
    top_keyword`), `gsc-keywords` (`keyword, top_url, …`) и
    `gsc-ctr-by-position` (`position, average_ctr_percent, keyword_count`) —
    JSON или CSV с теми же именами полей, как они описаны в документации API;
  * выдача с признаком AI Overview: столбец `serp_features` (значения
    `ai_overview`, `ai_overview_found`, `ai_overview_sitelink` — словарь
    Ahrefs) или да/нет-столбец `ai_overview`;
  * ответ SERP API DataForSEO, Google Organic (live/advanced, task_get/advanced):
    `tasks[].result[]` с `keyword` и `items[].type` (`organic`, `ai_overview`) —
    разбирает `connectors.dataforseo_serp_table`.

Строка-запись: {"level", "query", "page", "date", "clicks", "impressions",
"position", "aio", "source"}. `level` — что в строке: `pair` (запрос и
страница), `query`, `page`, `date` (итог сайта за день).
"""

from __future__ import annotations

import datetime
import json
import os
import re

from . import connectors, core, sources
from .core import SourceError, read_text
from .i18n import tr

PAIR, QUERY, PAGE, DATE = "pair", "query", "page", "date"

# Заголовок столбца с запросом на языках панели и у Ahrefs.
QUERY_WORDS = ("query", "queries", "запрос", "keyword", "suchanfrage", "consulta",
               "requête", "requete", "zoekopdracht", "zapytanie", "dotaz", "sorgu",
               "kysely", "lekérdezés", "ερώτημα", "interogare", "sökfråga", "søgning",
               "kueri", "truy vấn", "クエリ", "查询", "查詢", "검색어", "คำค้นหา")
# Ни запросом, ни страницей строки они не делают: это подсказка о самом
# частом запросе страницы или число запросов.
_NOT_QUERY = ("top_keyword", "top keyword", "count", "keywords_count", "keyword_count",
              "keyword_list", "difficulty")
DATE_WORDS = ("date", "дата", "datum", "fecha", "data", "date", "tarih", "päivä",
              "dátum", "ημερομηνία", "ngày", "tanggal", "日付", "日期", "날짜", "วันที่")
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")
# Признак AI Overview. Значения — словарь Ahrefs (`serp_features`).
AIO_COLUMNS = ("serp_features", "serp features", "ai_overview", "ai overview", "aio")
_AIO_TOKEN = re.compile(r"ai[_ ]overview", re.I)
_TRUE = {"1", "true", "yes", "y", "да", "x", "+"}


def _doctor():
    from . import doctor
    return doctor


# ── таблицы ───────────────────────────────────────────────────────────────────

def _json_tables(text: str, name: str) -> list:
    """JSON Ahrefs API (`{"pages": […]}`, `{"keywords": […]}`, `{"metrics": […]}`) или список."""
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        return []
    if connectors.looks_like_dataforseo(data):
        # Ответ SERP API DataForSEO: выдача по запросам, а не таблица строк.
        return connectors.dataforseo_serp_table(data, name)
    found = []
    if isinstance(data, dict):
        for key in ("pages", "keywords", "metrics", "rows", "items", "data"):
            if isinstance(data.get(key), list):
                found.append((f"{name}:{key}", data[key]))
    elif isinstance(data, list):
        found.append((name, data))
    out = []
    for label, items in found:
        items = [i for i in items if isinstance(i, dict)]
        keys = []
        for item in items:
            for k in item:
                if k not in keys:
                    keys.append(k)
        if not keys:
            continue

        def cell(value):
            if isinstance(value, list):
                return " ".join(str(v) for v in value)
            return "" if value is None else str(value)
        out.append((label, [keys] + [[cell(i.get(k)) for k in keys] for i in items]))
    return out


def read_tables(path: str) -> list:
    """
    Все таблицы файла: [(имя, строки)].

    Архив Search Console и книга xlsx отдают все листы — запросы, страницы
    и даты нужны вместе, а `sources.read_table` оставляет один, где больше
    адресов.
    """
    import zipfile
    if not os.path.exists(path):
        raise SourceError(tr("Файл не найден: {a0}", a0=path))
    if os.path.isdir(path):
        raise SourceError(tr("{a0} — это каталог, а нужен файл выгрузки.", a0=path))
    base = os.path.basename(path)
    with open(path, "rb") as fh:
        head = fh.read(4)
    if head[:2] == b"PK":
        out = []
        try:
            with zipfile.ZipFile(path) as archive:
                names = [n for n in archive.namelist()
                         if not n.endswith("/") and "__MACOSX" not in n]
                if any(n.startswith("xl/") for n in names):
                    shared = []
                    if "xl/sharedStrings.xml" in names:
                        root = core.parse_xml(sources._member(archive, "xl/sharedStrings.xml", path))
                        for si in root:
                            shared.append("".join(t.text or "" for t in si.iter(sources._XML_NS + "t")))
                    for sheet in sorted(n for n in names if sources._SHEET_RE.search(n)):
                        rows = sources._sheet_rows(
                            core.parse_xml(sources._member(archive, sheet, path)), shared)
                        out.append((f"{base}:{os.path.basename(sheet)}", rows))
                    return out
                tables = [n for n in names if n.lower().endswith((".csv", ".tsv", ".txt"))]
                total = sum(archive.getinfo(n).file_size for n in tables)
                if core.too_big(total):
                    raise SourceError(tr("{a0}: таблицы внутри архива вместе больше {a1} МБ — "
                                         "читать не стал", a0=path,
                                         a1=core.MAX_INPUT_BYTES // (1024 * 1024)))
                for name in tables:
                    raw = sources._member(archive, name, path)
                    for codec in ("utf-8-sig", "utf-8", "cp1251", "latin-1"):
                        try:
                            text = raw.decode(codec)
                            break
                        except UnicodeDecodeError:
                            continue
                    out.append((f"{base}:{os.path.basename(name)}", sources._rows_from_text(text)))
        except zipfile.BadZipFile:
            raise SourceError(tr("{a0}: архив не читается — файл повреждён "
                                 "или скачался не полностью.", a0=path))
        return out
    text, _ = read_text(path)
    stripped = text.lstrip()
    if stripped[:1] in "[{" or path.lower().endswith(".json"):
        tables = _json_tables(text, base)
        if tables:
            return tables
    return [(base, sources._rows_from_text(text))]


# ── столбцы ───────────────────────────────────────────────────────────────────

def _header(rows: list) -> list:
    return [str(h or "").strip().lower() for h in (rows[0] if rows else [])]


def _address(value) -> bool:
    return str(value or "").strip().startswith(("http://", "https://", "/"))


def _share(rows: list, col: int, test) -> float:
    values = [r[col] for r in rows[1:201] if col < len(r) and str(r[col] or "").strip()]
    if not values:
        return 0.0
    return sum(1 for v in values if test(v)) / len(values)


def _find(header: list, words: tuple, avoid: tuple = ()) -> int:
    """Номер столбца, чей заголовок содержит одно из слов; точное совпадение важнее."""
    best, score = -1, 0
    for i, cell in enumerate(header):
        if not cell or any(w in cell for w in avoid):
            continue
        if cell in words:
            got = 2
        elif any(w in cell for w in words):
            got = 1
        else:
            continue
        if got > score:
            best, score = i, got
    return best


def columns(rows: list) -> dict:
    """
    Какие столбцы есть в таблице: {"query", "page", "date", "clicks",
    "impressions", "position", "ctr", "aio", "ref_ctr"} → номер или -1.

    Слова панели на разных языках — общие с `doctor` (`_IMPRESSION_WORDS`
    и соседи): одна правка словаря чинит обе команды.
    """
    d = _doctor()
    header = _header(rows)
    out = {k: -1 for k in ("query", "page", "date", "clicks", "impressions",
                           "position", "ctr", "aio", "ref_ctr", "page_header")}
    if not header:
        return out
    pick = d._column(header, d._IMPRESSION_WORDS, avoid=d._POSITION_WORDS + d._RATE_WORDS)
    out["impressions"] = -1 if pick is None else pick
    pick = d._column(header, d._CLICK_WORDS,
                     avoid=d._POSITION_WORDS + d._IMPRESSION_WORDS + d._RATE_WORDS)
    out["clicks"] = -1 if pick is None else pick
    pick = d._column(header, d._POSITION_WORDS)
    out["position"] = -1 if pick is None else pick
    out["ctr"] = next((i for i, h in enumerate(header)
                       if h == "ctr" or h.endswith(" ctr") or h.startswith("ctr ")), -1)
    out["ref_ctr"] = header.index("average_ctr_percent") if "average_ctr_percent" in header else -1
    out["aio"] = next((i for i, h in enumerate(header) if h in AIO_COLUMNS), -1)
    q = _find(header, QUERY_WORDS, avoid=_NOT_QUERY)
    if q >= 0 and _share(rows, q, _address) < 0.5:
        out["query"] = q
    taken = {v for k, v in out.items() if v >= 0}
    pages = [i for i in range(len(header)) if i not in taken
             and _share(rows, i, _address) >= 0.5]
    if pages:
        out["page"] = pages[0]
        out["page_header"] = pages[0]
    dates = [i for i in range(len(header)) if i not in taken and i not in pages
             and _share(rows, i, lambda v: bool(_ISO_DATE.match(str(v).strip()))) >= 0.5]
    if dates:
        hinted = [i for i in dates if any(w in header[i] for w in DATE_WORDS)]
        out["date"] = (hinted or dates)[0]
    return out


def _date(value):
    text = str(value or "").strip()[:10]
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        return None


def _aio(value) -> bool:
    text = str(value or "").strip()
    return bool(_AIO_TOKEN.search(text)) or text.lower() in _TRUE


def _ctr_value(cell) -> float:
    """CTR из ячейки — доля. `4,5%` и `4.5` — проценты, `0.045` — доля."""
    text = str(cell or "").strip()
    number = _doctor()._number(text)
    if number < 0:
        return -1.0
    if text.endswith("%") or number > 1:
        return number / 100
    return number


def norm_query(text: str) -> str:
    return " ".join(str(text or "").lower().split())


# ── разбор ────────────────────────────────────────────────────────────────────

def parse_table(name: str, rows: list) -> dict:
    """
    Одна таблица → {"records", "curve_ref", "serp", "skipped"}.

    `curve_ref` — средний CTR по позициям из Ahrefs `gsc-ctr-by-position`;
    `serp` — {запрос: есть ли AI Overview} из таблицы без показов.
    """
    d = _doctor()
    out = {"records": [], "curve_ref": [], "serp": {}, "skipped": ""}
    if not rows or len(rows) < 2:
        out["skipped"] = "empty"
        return out
    col = columns(rows)
    header = _header(rows)

    if col["ref_ctr"] >= 0 and col["position"] >= 0 and col["impressions"] < 0:
        for row in rows[1:]:
            if max(col["ref_ctr"], col["position"]) >= len(row):
                continue
            pos, ctr = d._number(row[col["position"]]), d._number(row[col["ref_ctr"]])
            if pos > 0 and ctr >= 0:
                kw = (d._number(row[header.index("keyword_count")], integer=True)
                      if "keyword_count" in header and header.index("keyword_count") < len(row)
                      else -1)
                out["curve_ref"].append({"position": pos, "ctr": ctr / 100,
                                         "keywords": int(kw) if kw >= 0 else None})
        return out

    if col["impressions"] < 0:
        if col["query"] >= 0 and col["aio"] >= 0:
            for row in rows[1:]:
                if max(col["query"], col["aio"]) < len(row) and str(row[col["query"]]).strip():
                    key = norm_query(row[col["query"]])
                    out["serp"][key] = out["serp"].get(key, False) or _aio(row[col["aio"]])
            return out
        out["skipped"] = "no-impressions"
        return out

    has_query, has_page, has_date = col["query"] >= 0, col["page"] >= 0, col["date"] >= 0
    if has_query and has_page:
        # `top_url` Ahrefs — лучшая страница запроса, а не разбивка по страницам.
        level = QUERY if header[col["page"]].startswith("top") else PAIR
    elif has_query:
        level = QUERY
    elif has_page:
        level = PAGE
    elif has_date:
        level = DATE
    else:
        out["skipped"] = "no-key"
        return out
    if level != DATE and col["position"] < 0:
        out["skipped"] = "no-position"
        return out
    if col["clicks"] < 0 and col["ctr"] < 0:
        out["skipped"] = "no-clicks"
        return out

    for row in rows[1:]:
        def get(key):
            i = col[key]
            return row[i] if 0 <= i < len(row) else ""
        impressions = d._number(get("impressions"), integer=True)
        if impressions <= 0:
            continue
        if col["clicks"] >= 0:
            clicks = d._number(get("clicks"), integer=True)
        else:
            rate = _ctr_value(get("ctr"))
            clicks = round(impressions * rate) if rate >= 0 else -1
        if clicks < 0:
            continue
        position = d._number(get("position")) if col["position"] >= 0 else -1.0
        if level != DATE and position <= 0:
            continue
        query = str(get("query")).strip() if has_query else ""
        page = str(get("page")).strip() if has_page else ""
        if level in (PAIR, QUERY) and not query:
            continue
        if level == PAGE and not page:
            continue
        day = _date(get("date")) if has_date else None
        if has_date and day is None:
            continue
        out["records"].append({
            "level": level, "query": query, "page": page, "date": day,
            "clicks": int(clicks), "impressions": int(impressions),
            "position": position if position > 0 else None,
            "aio": _aio(get("aio")) if col["aio"] >= 0 else None,
            "source": name})
    return out


def load(paths: list) -> dict:
    """
    Несколько выгрузок → {"records", "curve_ref", "serp", "tables", "notes"}.

    `tables` — что прочитано из каждой таблицы: имя, уровень, строк. Таблица,
    в которой нет нужных столбцов, не роняет прогон, а попадает в `notes`
    с заголовками — человек видит, что именно не узнано.
    """
    out = {"records": [], "curve_ref": [], "serp": {}, "tables": [], "notes": []}
    for path in paths or ():
        unread, used = [], 0
        for name, rows in read_tables(path):
            got = parse_table(name, rows)
            out["records"] += got["records"]
            out["curve_ref"] += got["curve_ref"]
            for key, value in got["serp"].items():
                out["serp"][key] = out["serp"].get(key, False) or value
            levels = sorted({r["level"] for r in got["records"]})
            out["tables"].append({"name": name, "levels": levels,
                                  "rows": len(got["records"]),
                                  "curve_ref": len(got["curve_ref"]),
                                  "serp": len(got["serp"])})
            used += len(got["records"]) + len(got["curve_ref"]) + len(got["serp"])
            if got["skipped"] in ("no-position", "no-clicks", "no-key", "no-impressions"):
                unread.append((name, rows))
        # Страны, устройства и фильтры из архива Search Console пропускаются
        # молча; вслух — только файл, из которого не взято ничего.
        if not used:
            for name, rows in unread[:3]:
                out["notes"].append(tr(
                    "{a0}: столбцы не узнаны (нужны показы, клики или CTR, позиция и запрос, "
                    "страница или дата) — таблица пропущена. Заголовки: {a1}",
                    a0=name, a1=", ".join(str(c) for c in (rows[0] if rows else [])[:8])))
    return out
