# -*- coding: utf-8 -*-
"""
`indexgap crawlers --import-format`: визиты ботов из чужих выгрузок в один формат.

Логи сервера есть не у всех: сайт за Cloudflare видит запросы в Logpush, а
Ahrefs Bot Analytics сам сводит, какие боты какие страницы открывали. Каждый
источник называет поля по-своему, поэтому сначала всё приводится к общим
строкам — дата, бот, адрес, код ответа (плюс индекс бота и число визитов), —
а отчёт считается уже по ним:

  * визиты по индексам (google, bing, yandex, openai…) за последние N дней —
    индекс берётся из реестра ботов `indexgap/data/bots.json`;
  * `ai-never-crawled` — страницы сайта (из sitemap или сборки), которые ни
    бот ИИ-поиска, ни ассистент по запросу человека ни разу не получили.

Форматы — только документированные, без догадок:

  * `cloudflare` — Logpush, набор http_requests, JSON-строки (по умолчанию у
    Logpush). Поля: EdgeStartTimestamp (unixnano, unix или rfc3339 —
    `timestamp_format` задания), ClientRequestHost, ClientRequestURI
    (или ClientRequestPath), ClientRequestUserAgent, EdgeResponseStatus,
    ClientRequestMethod. Поля, не включённые в задание Logpush, приходят как
    null — без User-Agent и адреса строка не читается, и это сказано.
  * `ahrefs-bot` — ответ Ahrefs API v3 bot-analytics/crawled-pages-by-crawler
    (JSON `{"stats": [...]}` или CSV из `output=csv`) с полями bot_name,
    bot_category, count, last_event_time, page. Образца выгрузки из интерфейса
    Ahrefs нет, поэтому интерфейсный CSV не поддерживается. Строка API — это
    сумма запросов бота к странице за запрошенный период, дата — последний
    запрос; кода ответа в ней нет. Запросы, которые Ahrefs пометил
    `(spoofed)`, не считаются.
  * `raw` — access-лог сервера (combined nginx/Apache или JSON-строки — те же,
    что читает `doctor --logs`) либо уже готовый общий CSV.

Сеть не нужна: читаются только файлы.
"""

from __future__ import annotations

import csv
import json
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote, urlsplit

from . import accesslog, crawlers, tabular
from .core import SourceError, url_key, write_dicts
from .i18n import N_, tr

FORMATS = ("cloudflare", "ahrefs-bot", "raw")
# Общие строки: первые четыре — формат обмена, остальные — то, что из него следует.
COLUMNS = ("date", "bot", "url", "status", "index", "visits")
DEFAULT_DAYS = 30

# Поля Cloudflare Logpush, набор http_requests.
CF_TIME = "EdgeStartTimestamp"
CF_HOST = "ClientRequestHost"
CF_URI = ("ClientRequestURI", "ClientRequestPath")
CF_UA = "ClientRequestUserAgent"
CF_STATUS = "EdgeResponseStatus"
CF_METHOD = "ClientRequestMethod"

# Поля Ahrefs API v3: bot-analytics/crawled-pages-by-crawler.
AH_BOT = "bot_name"
AH_PAGE = "page"
AH_COUNT = "count"
AH_TIME = "last_event_time"
# Код ответа — документированное поле фильтра; в выгрузке бывает, если его выбрали.
AH_STATUS = "bot_http_status_code"
_SPOOFED = re.compile(r"\(spoofed\)\s*$", re.I)

FORMAT_TITLE = {
    "cloudflare": N_("Cloudflare Logpush (http_requests, JSON-строки)"),
    "ahrefs-bot": N_("Ahrefs Bot Analytics (API v3, crawled-pages-by-crawler)"),
    "raw": N_("access-лог сервера или общий CSV"),
}

_MONTHS = {m: i for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
_ISO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")
_CLF = re.compile(r"^(\d{1,2})/([A-Za-z]{3})/(\d{4})")


def to_date(value) -> str:
    """
    День запроса `ГГГГ-ММ-ДД` (UTC для чисел) или пустая строка. Понимает
    unix-время в секундах, миллисекундах и наносекундах (Logpush unixnano),
    ISO 8601 / RFC 3339 и время combined-лога `10/Oct/2026:13:55:36 +0000`.
    """
    if value is None or isinstance(value, bool):
        return ""
    text = str(value).strip()
    if re.fullmatch(r"\d+(\.\d+)?", text):
        number = float(text)
        if number > 1e16:
            number /= 1e9
        elif number > 1e11:
            number /= 1e3
        try:
            return datetime.fromtimestamp(number, timezone.utc).strftime("%Y-%m-%d")
        except (OverflowError, OSError, ValueError):
            return ""
    found = _ISO.match(text)
    if found:
        return "-".join(found.groups()) if _valid(*map(int, found.groups())) else ""
    found = _CLF.match(text)
    if found and found.group(2).lower() in _MONTHS:
        day, month, year = int(found.group(1)), _MONTHS[found.group(2).lower()], int(found.group(3))
        return f"{year:04d}-{month:02d}-{day:02d}" if _valid(year, month, day) else ""
    return ""


def _valid(year: int, month: int, day: int) -> bool:
    try:
        datetime(year, month, day)
        return True
    except ValueError:
        return False


def _open(path: str):
    return accesslog.open_log(path, kind="export")


def _broken(path: str, broken: list) -> None:
    """Обрезанный .gz: прочитанное до обрыва засчитано, но молчать об обрыве нельзя."""
    if broken:
        raise SourceError(tr("Лог {a0} повреждён или обрезан ({a1}) — прочитать из него "
                             "ничего не удалось.", a0=path, a1=broken[0][1]))


def _row(date: str, name: str, url: str, status, visits: int = 1) -> dict:
    return {"date": date, "bot": name, "url": url,
            "status": int(status) if str(status or "").isdigit() else "",
            "index": crawlers.index_of(name), "visits": visits}


def _url(target: str, host: str, site: str) -> str:
    """Полный адрес: хост из записи сильнее --site, путь — от корня хоста."""
    target = str(target or "")
    if urlsplit(target).scheme:
        return target.split("#")[0]
    host = str(host or "").strip().lower()
    base = f"https://{host}" if host else crawlers.origin(site)
    path = target.split("#")[0]
    return (base or "") + (path if path.startswith("/") else "/" + path)


def _bot_name(text: str) -> str:
    """Имя бота из реестра: по точному имени (Ahrefs пишет имена) или по User-Agent."""
    lowered = (text or "").strip().lower()
    for bot in crawlers.REGISTRY:
        if bot["name"].lower() == lowered and bot.get("token"):
            return bot["name"]
    found = crawlers.identify(text or "")
    return found[0] if found else ""


# ── форматы ──────────────────────────────────────────────────────────────────

def read_cloudflare(path: str, site: str = "") -> dict:
    rows, lines, unread, humans, broken = [], 0, 0, 0, []
    with _open(path) as fh:
        for raw in accesslog.lines(fh, path, broken):
            raw = raw.strip()
            if not raw:
                continue
            lines += 1
            try:
                record = json.loads(raw)
            except ValueError:
                unread += 1
                continue
            if not isinstance(record, dict):
                unread += 1
                continue
            ua = record.get(CF_UA)
            target = next((record[k] for k in CF_URI if record.get(k)), "")
            if not ua or not target:
                unread += 1
                continue
            method = str(record.get(CF_METHOD) or "GET").upper()
            if method not in ("GET", "HEAD"):
                continue
            name = _bot_name(str(ua))
            if not name:
                humans += 1
                continue
            rows.append(_row(to_date(record.get(CF_TIME)), name,
                             _url(target, record.get(CF_HOST), site), record.get(CF_STATUS)))
    if not rows:
        _broken(path, broken)
    if lines and not rows and unread == lines:
        raise SourceError(tr(
            "{a0}: ни одна строка не похожа на Cloudflare Logpush http_requests — нужны "
            "JSON-строки с полями {a1}, {a2} и {a3}. Поля, которых нет в задании Logpush, "
            "приходят пустыми: добавь их в field_names.",
            a0=path, a1=CF_UA, a2=CF_URI[0], a3=CF_TIME))
    return {"rows": rows, "lines": lines, "unread": unread, "skipped": humans}


def _ahrefs_records(path: str) -> list:
    broken = []
    with _open(path) as fh:
        text = "".join(accesslog.lines(fh, path, broken))
    if not text.strip():
        _broken(path, broken)
    stripped = text.lstrip()
    if stripped.startswith("{") or stripped.startswith("["):
        try:
            data = json.loads(stripped)
        except ValueError as exc:
            raise SourceError(tr("{a0}: JSON не читается ({a1}).", a0=path, a1=exc))
        records = data.get("stats") if isinstance(data, dict) else data
        if not isinstance(records, list):
            raise SourceError(tr(
                "{a0}: это не ответ Ahrefs bot-analytics — нет списка \"stats\".", a0=path))
        return [r for r in records if isinstance(r, dict)]
    return list(tabular.dict_reader(stripped))


def read_ahrefs(path: str, site: str = "") -> dict:
    records = _ahrefs_records(path)
    if records and not ({AH_BOT, AH_PAGE} <= set(records[0])):
        raise SourceError(tr(
            "{a0}: нет полей {a1} и {a2}. Поддержан ответ Ahrefs API v3 "
            "bot-analytics/crawled-pages-by-crawler (JSON или output=csv); образца выгрузки "
            "из интерфейса Ahrefs нет, и угадывать её колонки я не буду.",
            a0=path, a1=AH_BOT, a2=AH_PAGE))
    rows, spoofed, unknown = [], 0, Counter()
    for record in records:
        name_raw = str(record.get(AH_BOT) or "").strip()
        page = str(record.get(AH_PAGE) or "").strip()
        if not name_raw or not page:
            continue
        try:
            visits = int(float(record.get(AH_COUNT) or 1))
        except (TypeError, ValueError):
            visits = 1
        if _SPOOFED.search(name_raw):
            spoofed += visits
            continue
        name = _bot_name(name_raw)
        if not name:
            unknown[name_raw] += visits
            continue
        rows.append(_row(to_date(record.get(AH_TIME)), name, _url(page, "", site),
                         record.get(AH_STATUS), visits=max(visits, 0)))
    return {"rows": rows, "lines": len(records), "unread": 0, "skipped": sum(unknown.values()),
            "spoofed": spoofed, "unknown_bots": dict(unknown.most_common(10))}


def read_raw(path: str, site: str = "") -> dict:
    broken = []
    with _open(path) as fh:
        first = next(accesslog.lines(fh, path, broken), "")
        if not first:
            _broken(path, broken)
        # Общий CSV бывает и с `;` (русский Excel): разделитель — как у всех таблиц.
        dialect = tabular.sniff(first)
        header = [c.strip().lower() for c in first.strip().split(dialect.delimiter)]
        if header[:4] == list(COLUMNS[:4]):
            fh.seek(0)
            return _read_common(fh, dialect)
        fh.seek(0)
        rows, lines, unread = [], 0, 0
        for raw in accesslog.lines(fh, path, broken):
            if not raw.strip():
                continue
            lines += 1
            hit = crawlers.parse_line(raw)
            if not hit:
                unread += 1
                continue
            if hit["method"] not in ("GET", "HEAD"):
                continue
            found = crawlers.identify(hit["ua"])
            if not found:
                continue
            try:
                urlsplit(hit["target"])
            except ValueError:
                continue
            host = crawlers._public_host(hit.get("host"))
            target = hit["target"]
            if not urlsplit(target).scheme:
                target = unquote(target)
            rows.append(_row(to_date(hit.get("time")), found[0], _url(target, host, site),
                             hit.get("status")))
    if not rows:
        _broken(path, broken)
    if lines and not rows and unread == lines:
        raise SourceError(tr(
            "{a0}: не похоже ни на access-лог (combined nginx/Apache или JSON-строки), ни на "
            "общий CSV с колонками date,bot,url,status.", a0=path))
    return {"rows": rows, "lines": lines, "unread": unread, "skipped": 0}


def _read_common(fh, dialect) -> dict:
    rows = []
    for record in csv.DictReader(fh, dialect=dialect):
        name = _bot_name(record.get("bot") or "") or (record.get("bot") or "").strip()
        if not name or not record.get("url"):
            continue
        try:
            visits = int(record.get("visits") or 1)
        except ValueError:
            visits = 1
        rows.append(_row(to_date(record.get("date")), name, record["url"].strip(),
                         record.get("status"), visits=visits))
    return {"rows": rows, "lines": len(rows), "unread": 0, "skipped": 0}


READERS = {"cloudflare": read_cloudflare, "ahrefs-bot": read_ahrefs, "raw": read_raw}


def read(fmt: str, paths: list, site: str = "") -> dict:
    """Файлы выгрузки → общие строки и счётчики по чтению."""
    if fmt not in READERS:
        raise SourceError(tr("Формат {a0} не поддержан — есть {a1}.",
                             a0=fmt, a1=", ".join(FORMATS)))
    out = {"format": fmt, "files": [], "rows": [], "spoofed": 0}
    for path in paths:
        part = READERS[fmt](path, site)
        out["rows"] += part["rows"]
        out["spoofed"] += part.get("spoofed", 0)
        out["files"].append({"path": path, "lines": part["lines"], "rows": len(part["rows"]),
                             "unread": part["unread"], "skipped": part["skipped"],
                             **({"unknown_bots": part["unknown_bots"]}
                                if part.get("unknown_bots") else {})})
    if not out["rows"]:
        raise SourceError(tr("В выгрузке ({a0}) нет ни одного визита известного бота.",
                             a0=", ".join(paths)))
    return out


def write_csv(rows: list, path: str) -> None:
    write_dicts(path, COLUMNS, rows, make_dirs=True)


# ── отчёт ────────────────────────────────────────────────────────────────────

def _fetched(row: dict) -> bool:
    """Получил ли бот страницу: 2xx или 304; без кода (Ahrefs) — визит засчитывается."""
    status = row.get("status")
    if status == "" or status is None:
        return True
    return 200 <= int(status) < 300 or int(status) == 304


def report(rows: list, pages: list = None, days: int = DEFAULT_DAYS) -> dict:
    """
    Визиты по индексам за `days` дней до последнего дня в данных и страницы,
    которых боты ИИ (поиск и запросы людей) не получили ни разу.

    `pages` — адреса страниц сайта (sitemap или сборка); без них
    `ai-never-crawled` не считается.
    """
    purposes = {b["name"]: b["purpose"] for b in crawlers.REGISTRY}
    dated = [r["date"] for r in rows if r.get("date")]
    end = max(dated) if dated else ""
    start = ""
    if end:
        start = (datetime.strptime(end, "%Y-%m-%d") - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    window = [r for r in rows if r.get("date") and start <= r["date"] <= end]
    undated = sum(r.get("visits", 1) for r in rows if not r.get("date"))
    by_index = {}
    for row in window:
        index = row.get("index") or crawlers.index_of(row["bot"]) or "—"
        slot = by_index.setdefault(index, {"index": index, "visits": 0, "pages": set(),
                                           "bots": Counter(), "errors": 0})
        slot["visits"] += row.get("visits", 1)
        slot["pages"].add(url_key(row["url"].split("?")[0]))
        slot["bots"][row["bot"]] += row.get("visits", 1)
        if not _fetched(row):
            slot["errors"] += row.get("visits", 1)
    indexes = sorted(({"index": s["index"], "visits": s["visits"], "pages": len(s["pages"]),
                       "errors": s["errors"],
                       "bots": [{"name": n, "visits": v} for n, v in s["bots"].most_common()]}
                      for s in by_index.values()), key=lambda s: (-s["visits"], s["index"]))
    searched = {b["index"] for b in crawlers.REGISTRY
                if b.get("token") and b["purpose"] in (crawlers.SEARCH, crawlers.AI_SEARCH)}
    silent = sorted(searched - set(by_index))

    ai_rows = [r for r in rows if purposes.get(r["bot"]) in crawlers.AI_PURPOSES]
    ai_keys = {url_key(r["url"].split("?")[0]) for r in ai_rows if _fetched(r)}
    never, issues = None, []
    if pages is not None:
        never = [u for u in pages if url_key(u) not in ai_keys]
        for url in never:
            issues.append(("info", url, "ai-never-crawled", tr(
                "ни бот ИИ-поиска, ни ассистент по запросу человека эту страницу в выгрузке ни "
                "разу не получили")))
    return {"start": start, "end": end, "days": days, "undated_visits": undated,
            "visits": sum(r.get("visits", 1) for r in window),
            "indexes": indexes, "no_visits": silent,
            "ai_visits": sum(r.get("visits", 1) for r in ai_rows),
            "pages": len(pages) if pages is not None else None,
            "ai_never_crawled": never, "issues": issues}
