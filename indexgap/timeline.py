# -*- coding: utf-8 -*-
"""
`indexgap timeline`: история публикаций и правок рядом с результатами.

У большого контентного сайта тысячи страниц и годы истории, и главный вопрос
к ним — что сработало, а что нет, и как это связано с тем, когда страницу
опубликовали и как правили. `history.py` хранит прогоны doctor, `freshness.py`
смотрит на даты в разметке, но страницу с её правками и её показами не
связывало ничто.

Что берётся:

  * **История файла** — из git: дата публикации — первый коммит файла, правки —
    следующие, с числом добавленных и удалённых строк. Один вызов
    `git log -M --numstat` на весь каталог, переименования прослеживаются, как
    с `--follow`, но без тысячи отдельных вызовов. Без git — даты из
    фронтматтера и JSON-LD (`date`, `lastmod`, `datePublished`, `dateModified`)
    и `<lastmod>` из sitemap.
  * **Результаты** — выгрузки «Эффективность → Страницы» Search Console, Bing
    или Вебмастера: либо с колонкой даты (выгрузка API: дата, страница, клики,
    показы), либо по одной на период (период — в имени файла или в метке
    `google@2026-01-01..2026-01-28=pages.csv`).
  * По желанию — замеры `indexgap cite` (цитирования в ИИ-ответах) и история
    прогонов doctor (`--history`: была ли страница в индексе).

Что выдаётся: по каждой странице — дата публикации, число правок, последняя
существенная правка, тренд кликов и показов и для каждой существенной правки
сравнение «до» и «после» на равных окнах. По сайту — когорты по месяцу
публикации, страницы без показов, угасающие страницы, правки, совпавшие
с падением, и разбивка по разделам.

Причинности здесь нет и быть не может: это совпадение по времени. Поэтому
каждая правка сравнивается с изменением всего сайта за те же дни — так
сезонность и обновления поиска хотя бы видны, а не приписываются правке.
"""

from __future__ import annotations

import datetime
import json
import math
import os
import re
import subprocess
from collections import Counter, defaultdict
from itertools import accumulate
from urllib.parse import urljoin

from .core import SourceError, url_key, write_dicts
from .i18n import N_, tr

CONFIG = {
    # Окно сравнения «до» и «после», дней. 28 — как у Search Console: четыре
    # полные недели, будни и выходные поровну.
    "window": 28,
    # Правка меньше этого числа строк (добавлено + удалено) — не существенная:
    # поправленная дата, опечатка, ссылка.
    "min_lines": 10,
    # Существенные правки ближе этого числа дней — одна правка: так обычно
    # выглядит «переписал, на следующий день поправил».
    "cluster_days": 7,
    # Страница без единого показа за столько дней данных после публикации.
    "never_days": 90,
    # Ниже этих сумм за оба окна сравнение не делается — «мало данных».
    "min_clicks": 20,
    "min_impressions": 100,
    # Насколько изменение с поправкой на весь сайт должно отличаться от нуля,
    # чтобы назвать его ростом или падением.
    "threshold": 0.2,
    # Доля дней окна, за которые есть данные, — иначе окно не сравнивается.
    "coverage": 0.9,
    # Возраст страницы для когорт, дней.
    "ages": (30, 90, 180, 365),
}

VERDICTS = {
    "rose": N_("выросло после правки"),
    "fell": N_("упало после правки"),
    "no_change": N_("заметной разницы нет"),
    "too_little_data": N_("слишком мало данных"),
}

TRENDS = {
    "rose": N_("растёт"),
    "fell": N_("падает"),
    "no_change": N_("без заметных изменений"),
    "too_little_data": N_("мало данных"),
}

DISCLAIMER = N_(
    "Это совпадение по времени, а не доказательство причины: показы и клики меняются "
    "от сезонности, обновлений поиска и изменений всего сайта. Поэтому каждая правка "
    "сравнивается с изменением всего сайта за те же дни.")

SOURCE_TITLES = {
    "git": N_("git"),
    "frontmatter": N_("фронтматтер"),
    "jsonld": N_("JSON-LD"),
    "sitemap": N_("lastmod в sitemap"),
    "": N_("неизвестно"),
}

_PUBLISHED_KEYS = ("date", "published", "pubdate", "date_published", "datepublished",
                   "publishdate", "publish_date", "created", "created_at")
_MODIFIED_KEYS = ("lastmod", "updated", "modified", "last_modified", "datemodified",
                  "date_modified", "updated_at", "lastmodified")
_DATE_WORDS = ("date", "дата", "day", "день", "datum", "fecha", "data", "jour", "giorno",
               "tarih", "tanggal", "ngày", "päivä", "dátum", "ημερομηνία",
               "日付", "日期", "날짜", "วันที่")
_ISO = re.compile(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})")
_DMY = re.compile(r"^(\d{1,2})\.(\d{1,2})\.(\d{4})")
_COMPACT = re.compile(r"^(\d{4})(\d{2})(\d{2})$")
_PERIOD = re.compile(r"(\d{4}-\d{2}-\d{2})\s*(?:\.\.|_|--|—|to|to_|-)\s*(\d{4}-\d{2}-\d{2})")


def parse_day(value):
    """Дата из ячейки, фронтматтера или имени файла; None, если её нет."""
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    text = str(value or "").strip()
    if not text:
        return None
    for pattern, order in ((_ISO, (1, 2, 3)), (_DMY, (3, 2, 1)), (_COMPACT, (1, 2, 3))):
        found = pattern.search(text) if pattern is _ISO else pattern.match(text)
        if found:
            try:
                return datetime.date(*(int(found.group(i)) for i in order))
            except ValueError:
                return None
    return None


# ── история файлов ────────────────────────────────────────────────────────────

def _git(args: list, cwd: str) -> str:
    try:
        done = subprocess.run(["git"] + args, cwd=cwd, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, check=False)
    except OSError:
        return None
    if done.returncode != 0:
        return None
    return done.stdout.decode("utf-8", errors="surrogateescape")


def _commit_day(stamp: str):
    try:
        return datetime.datetime.fromisoformat(stamp.strip().replace("Z", "+00:00")).date()
    except ValueError:
        return parse_day(stamp)


def git_history(root: str) -> tuple:
    """
    ({путь относительно корня репозитория: [правка, …]}, корень репозитория, заметки).

    Правка — {"date", "added", "removed", "commit"}, от старой к новой; первая —
    публикация. Переименования прослеживаются: история файла начинается с
    первого коммита под старым именем. Не репозиторий или нет git — ({}, "", []).
    """
    top = _git(["rev-parse", "--show-toplevel"], root)
    if not top:
        return {}, "", []
    top = top.strip()
    notes = []
    if (_git(["rev-parse", "--is-shallow-repository"], root) or "").strip() == "true":
        notes.append(tr("репозиторий склонирован не полностью (shallow): первый коммит в нём — "
                        "не публикация, и даты публикации старых страниц занижены. "
                        "Нужен git fetch --unshallow"))
    # Дата коммита, а не автора: на сайт правка попадает, когда её влили.
    out = _git(["-c", "core.quotepath=off", "log", "-M", "--numstat", "-z",
                "--format=%x01%H%x09%cI", "--", "."], root)
    if out is None:
        return {}, "", notes
    commits = []
    for chunk in out.split("\x01")[1:]:
        head, _, body = chunk.partition("\x00")
        sha, _, stamp = head.partition("\t")
        day = _commit_day(stamp)
        if day is None:
            continue
        tokens = body.lstrip("\n").split("\x00")
        changes, i = [], 0
        while i < len(tokens):
            token = tokens[i].lstrip("\n")
            i += 1
            if not token:
                continue
            parts = token.split("\t")
            if len(parts) < 3:
                continue
            added, removed, path = parts[0], parts[1], parts[2]
            old = None
            if path == "":
                # Переименование: «добавлено\tудалено\t» NUL старое NUL новое.
                old = tokens[i] if i < len(tokens) else ""
                path = tokens[i + 1] if i + 1 < len(tokens) else ""
                i += 2
                if not path:
                    continue
            changes.append((old, path, _count(added), _count(removed)))
        commits.append((sha, day, changes))

    files = {}
    for sha, day, changes in reversed(commits):
        for old, path, added, removed in changes:
            events = files.pop(old, []) if old else files.get(path, [])
            events.append({"date": day, "added": added, "removed": removed,
                           "commit": sha[:12], "renamed_from": old or ""})
            files[path] = events
    return files, top, notes


def _count(value: str):
    """Число строк из numstat; у двоичного файла там «-» — размер неизвестен."""
    try:
        return int(value)
    except ValueError:
        return None


def _lines(event: dict):
    if event.get("added") is None or event.get("removed") is None:
        return None
    return event["added"] + event["removed"]


def _meta_dates(page) -> dict:
    """Даты из фронтматтера и JSON-LD: {"published": (дата, источник), "modified": …}."""
    found = {}
    for key, value in (page.meta or {}).items():
        name = str(key).lower().replace("-", "_")
        day = parse_day(value) if not isinstance(value, (dict, list)) else None
        if not day:
            continue
        if name in _PUBLISHED_KEYS and "published" not in found:
            found["published"] = (day, "frontmatter")
        elif name in _MODIFIED_KEYS and "modified" not in found:
            found["modified"] = (day, "frontmatter")
    for raw in page.jsonld or ():
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError):
            continue
        nodes = data if isinstance(data, list) else [data]
        nodes = [n for item in nodes if isinstance(item, dict)
                 for n in ([item] + [g for g in item.get("@graph") or () if isinstance(g, dict)])]
        for node in nodes:
            for field, slot in (("datePublished", "published"), ("dateModified", "modified")):
                day = parse_day(node.get(field))
                if day and slot not in found:
                    found[slot] = (day, "jsonld")
    return found


# ── результаты: выгрузки показов ──────────────────────────────────────────────

def _spec(spec: str) -> tuple:
    """`google@2026-01-01..2026-01-28=pages.csv` → ("google", (начало, конец) или None, путь)."""
    from . import sources
    name, path = sources.parse_spec(spec)
    period = None
    if "@" in name:
        name, _, span = name.partition("@")
        found = _PERIOD.search(span)
        if not found:
            raise SourceError(tr("--search-performance {a0}: период пишется как 2026-01-01..2026-01-28",
                                 a0=spec))
        period = (parse_day(found.group(1)), parse_day(found.group(2)))
    if period is None:
        found = _PERIOD.search(os.path.basename(path))
        if found and parse_day(found.group(1)) and parse_day(found.group(2)):
            period = (parse_day(found.group(1)), parse_day(found.group(2)))
    if period and (None in period or period[0] > period[1]):
        raise SourceError(tr("--search-performance {a0}: период пишется как 2026-01-01..2026-01-28",
                             a0=spec))
    return name.strip(), period, path


def _date_column(rows: list, start: int):
    from .doctor import _column
    header = [str(h or "").strip().lower() for h in rows[0]]
    sample = rows[start:start + 50]
    hinted = _column(header, _DATE_WORDS) if start else None

    def share(col):
        got = [parse_day(r[col]) for r in sample if col < len(r) and str(r[col]).strip()]
        return (sum(1 for d in got if d) / len(got)) if got else 0.0

    if hinted is not None and share(hinted) >= 0.8:
        return hinted
    width = max((len(r) for r in sample), default=0)
    for col in range(width):
        if share(col) >= 0.8:
            return col
    return None


def read_performance(path: str, site: str, period=None) -> dict:
    """
    Одна выгрузка показов → {"rows": [(ключ, начало, конец, клики, показы)],
    "clicks": есть ли клики, "span": (начало, конец)}.

    Строка с датой — один день; выгрузка без даты относится к периоду целиком.
    """
    from .doctor import (_CLICK_WORDS, _IMPRESSION_WORDS, _POSITION_WORDS, _RATE_WORDS,
                         _column, _number, _read_rows, _url_column)
    rows, _ = _read_rows(path)
    if not rows or len(rows) < 2:
        raise SourceError(tr("{a0}: файл пустой.", a0=path))
    header = [str(h or "").strip().lower() for h in rows[0]]
    imp = _column(header, _IMPRESSION_WORDS, avoid=_POSITION_WORDS + _RATE_WORDS)
    if imp is None:
        raise SourceError(tr(
            "{a0}: не нашёл столбец показов. Нужна выгрузка «Эффективность → Страницы» "
            "(клики, показы по страницам). Заголовки файла: {a1}",
            a0=path, a1=", ".join(str(c) for c in rows[0][:8])))
    clicks = _column(header, _CLICK_WORDS, avoid=_POSITION_WORDS + _IMPRESSION_WORDS + _RATE_WORDS)
    col, start = _url_column(rows)
    if col is None:
        raise SourceError(tr("{a0}: не нашёл колонку с адресами страниц.", a0=path))
    day_col = _date_column(rows, start) if period is None else None
    if period is None and day_col is None:
        raise SourceError(tr(
            "{a0}: в выгрузке нет колонки с датой, и период не указан. Назови файл с "
            "периодом (pages-2026-01-01_2026-01-28.csv) или укажи его: "
            "--search-performance google@2026-01-01..2026-01-28={a0}", a0=path))
    out = []
    for row in rows[start:]:
        if max(col, imp) >= len(row):
            continue
        value = str(row[col]).strip()
        if not value or not value.startswith(("http://", "https://", "/")):
            continue
        shown = _number(row[imp], integer=True)
        if shown < 0:
            continue
        got = (_number(row[clicks], integer=True)
               if clicks is not None and clicks < len(row) else -1)
        if period is None:
            day = parse_day(row[day_col]) if day_col < len(row) else None
            if day is None:
                continue
            first = last = day
        else:
            first, last = period
        out.append((url_key(urljoin(site or "", value)), first, last,
                    max(got, 0.0), shown))
    if not out:
        raise SourceError(tr("{a0}: ни одной строки со страницей и показами.", a0=path))
    return {"rows": out, "clicks": clicks is not None,
            "span": (min(r[1] for r in out), max(r[2] for r in out))
            if period is None else period}


class Series:
    """
    Показы и клики одного поисковика по дням: суммы за любое окно за O(1).

    Выгрузка за период раскладывается по его дням поровну: для окна, которое
    режет период, это лучшее, что можно сказать, не выдумывая.
    """

    def __init__(self, engine: str, start, end, has_clicks: bool):
        self.engine = engine
        self.start, self.end = start, end
        self.size = (end - start).days + 1
        self.has_clicks = has_clicks
        self._covered = [0] * self.size
        self._site = ([0.0] * self.size, [0.0] * self.size)
        self._pages = {}
        self._prefix = None

    def add(self, key: str, first, last, clicks: float, shown: float, keep: bool) -> None:
        days = (last - first).days + 1
        a = (first - self.start).days
        for i in range(a, a + days):
            self._covered[i] = 1
            self._site[0][i] += clicks / days
            self._site[1][i] += shown / days
        if keep:
            arrays = self._pages.get(key)
            if arrays is None:
                arrays = self._pages[key] = ([0.0] * self.size, [0.0] * self.size)
            for i in range(a, a + days):
                arrays[0][i] += clicks / days
                arrays[1][i] += shown / days

    def finish(self) -> None:
        def prefix(values):
            return [0] + list(accumulate(values))
        self._prefix = {
            None: (prefix(self._site[0]), prefix(self._site[1])),
            "covered": prefix(self._covered),
        }
        for key, (c, i) in self._pages.items():
            self._prefix[key] = (prefix(c), prefix(i))
        self._pages = self._site = None

    def _clip(self, first, last) -> tuple:
        a = max((first - self.start).days, 0)
        b = min((last - self.start).days, self.size - 1)
        return a, b

    def coverage(self, first, last) -> float:
        days = (last - first).days + 1
        if days <= 0:
            return 0.0
        a, b = self._clip(first, last)
        if a > b:
            return 0.0
        covered = self._prefix["covered"]
        return (covered[b + 1] - covered[a]) / days

    def covered_days(self, first, last) -> int:
        a, b = self._clip(first, last)
        if a > b:
            return 0
        covered = self._prefix["covered"]
        return covered[b + 1] - covered[a]

    def total(self, key, first, last) -> tuple:
        """(клики, показы) страницы (`key`) или всего сайта (None) за окно."""
        a, b = self._clip(first, last)
        sums = self._prefix.get(key)
        if a > b or sums is None:
            return 0.0, 0.0
        return sums[0][b + 1] - sums[0][a], sums[1][b + 1] - sums[1][a]

    def has(self, key) -> bool:
        return key in self._prefix


def load_series(specs: list, site: str, keys: set, notes: list) -> dict:
    """{поисковик: Series}. Перекрывающиеся выгрузки одного поисковика не складываются."""
    from . import sources
    parsed = defaultdict(list)
    for spec in specs or ():
        name, period, path = _spec(spec)
        if not name:
            guessed, _kind, _sure = sources.identify(path, _header(path))
            name = guessed or "google"
        data = read_performance(path, site, period)
        taken = parsed[name]
        first, last = data["span"]
        clash = next((p for p, d in taken if not (last < d["span"][0] or first > d["span"][1])),
                     None)
        if clash:
            notes.append(tr("{a0}: период {a1}…{a2} перекрывается с {a3} — файл пропущен, "
                            "иначе показы за одни и те же дни сложились бы дважды",
                            a0=path, a1=first, a2=last, a3=clash))
            continue
        taken.append((path, data))
    out = {}
    for name, files in parsed.items():
        if not files:
            continue
        start = min(d["span"][0] for _, d in files)
        end = max(d["span"][1] for _, d in files)
        series = Series(name, start, end, any(d["clicks"] for _, d in files))
        unmatched = set()
        for _path, data in files:
            for key, first, last, c, i in data["rows"]:
                if key not in keys and key.split("?", 1)[0] in keys:
                    key = key.split("?", 1)[0]
                keep = key in keys
                if not keep:
                    unmatched.add(key)
                series.add(key, first, last, c, i, keep)
        series.finish()
        series.unmatched = len(unmatched)
        out[name] = series
    return out


def _header(path: str) -> list:
    from .doctor import read_indexed_header
    return read_indexed_header(path)


# ── обновления Google ─────────────────────────────────────────────────────────

UPDATES_FILE = "google_updates.json"


def google_updates(first, last) -> list:
    """
    Подтверждённые обновления ранжирования Google, чья раскатка задела дни
    [first, last]: [{"name", "type", "start", "end"}], от старых к новым.
    """
    from . import refdata
    out = []
    for item in refdata.load(UPDATES_FILE, require={"updates": list}).get("updates"):
        start, end = parse_day(item["start"]), parse_day(item["end"])
        if start <= last and end >= first:
            out.append({k: item[k] for k in ("name", "type", "start", "end")})
    return sorted(out, key=lambda u: (u["start"], u["name"]))


def updates_line(updates: list) -> str:
    """`December 2026 core update (2026-12-02 … 2026-12-18)` через запятую."""
    return ", ".join(f"{u['name']} ({u['start']} … {u['end']})" for u in updates)


# ── сравнение окон ────────────────────────────────────────────────────────────

def compare(before: tuple, after: tuple, site_before: tuple, site_after: tuple,
            cfg: dict, has_clicks: bool = True) -> dict:
    """
    Сравнение двух равных окон страницы с поправкой на весь сайт.

    Мерило — клики, если их хватает, иначе показы. Ожидание «после» — «до»,
    умноженное на изменение всего сайта: так сезонность и общий сдвиг не
    приписываются странице. Рост или падение называются, только если
    отклонение от ожидания больше порога и больше двойного шума счёта.
    """
    metric = None
    if has_clicks and before[0] + after[0] >= cfg["min_clicks"]:
        metric = 0
    elif before[1] + after[1] >= cfg["min_impressions"]:
        metric = 1
    out = {"metric": None if metric is None else ("clicks", "impressions")[metric],
           "clicks_before": round(before[0], 1), "clicks_after": round(after[0], 1),
           "impressions_before": round(before[1], 1), "impressions_after": round(after[1], 1),
           "site_change": None, "change": None, "adjusted_change": None}
    if metric is None:
        out["verdict"] = "too_little_data"
        return out
    b, a = before[metric], after[metric]
    sb, sa = site_before[metric], site_after[metric]
    ratio = (sa / sb) if sb > 0 else None
    if ratio is not None:
        out["site_change"] = round(ratio - 1, 3)
    if b > 0:
        out["change"] = round(a / b - 1, 3)
    expected = b * ratio if ratio is not None else b
    if expected > 0:
        out["adjusted_change"] = round(a / expected - 1, 3)
    noise = 2 * math.sqrt(a + expected)
    if expected > 0:
        shift = a / expected - 1
        if abs(shift) < cfg["threshold"] or abs(a - expected) <= noise:
            out["verdict"] = "no_change"
        else:
            out["verdict"] = "rose" if shift > 0 else "fell"
    else:
        out["verdict"] = "rose" if a > noise else "no_change"
    return out


def _window_compare(series: Series, key: str, pivot, cfg: dict, published=None) -> dict:
    """До: [pivot − окно, pivot − 1]; после: [pivot + 1, pivot + окно]. День правки не входит."""
    w = cfg["window"]
    one = datetime.timedelta(days=1)
    b0, b1 = pivot - datetime.timedelta(days=w), pivot - one
    a0, a1 = pivot + one, pivot + datetime.timedelta(days=w)
    windows = {"before": [b0.isoformat(), b1.isoformat()],
               "after": [a0.isoformat(), a1.isoformat()]}
    if (series.coverage(b0, b1) < cfg["coverage"] or series.coverage(a0, a1) < cfg["coverage"]
            or (published is not None and b0 < published)):
        result = {"verdict": "too_little_data", "metric": None}
        result["reason"] = ("before_publish" if published is not None and b0 < published
                            else "no_data")
    else:
        result = compare(series.total(key, b0, b1), series.total(key, a0, a1),
                         series.total(None, b0, b1), series.total(None, a0, a1),
                         cfg, series.has_clicks)
    result["windows"] = windows
    result["engine"] = series.engine
    if series.engine == "google" and result["metric"] is not None:
        # Сравнение с сайтом убирает общий сдвиг, но не сдвиг одной страницы:
        # обновление бьёт по страницам неравномерно.
        updates = google_updates(b0, a1)
        if updates:
            result["google_updates"] = updates
    return result


def _decay(series: Series, key: str, cfg: dict, published=None):
    """
    Угасание: пик окна показов, потом два последних окна подряд заметно ниже —
    и ниже не только вместе со всем сайтом. None, если не угасает.
    """
    w = datetime.timedelta(days=cfg["window"])
    one = datetime.timedelta(days=1)
    windows = []
    last = series.end
    while True:
        first = last - w + one
        if series.coverage(first, last) < cfg["coverage"]:
            break
        if published is not None and first < published:
            break
        windows.append((first, last, series.total(key, first, last)[1],
                        series.total(None, first, last)[1]))
        last = first - one
    if len(windows) < 3:
        return None
    peak = max(range(len(windows)), key=lambda i: windows[i][2])
    top = windows[peak]
    if peak < 2 or top[2] < cfg["min_impressions"]:
        return None

    def kept(window):
        raw = window[2] / top[2]
        site = (window[3] / top[3]) if top[3] > 0 else 1.0
        return raw, (raw / site if site > 0 else raw), site

    now_raw, now_adj, now_site = kept(windows[0])
    prev_raw, prev_adj, _ = kept(windows[1])
    if now_adj <= 0.5 and prev_adj <= 0.7:
        return {"peak_window": [top[0].isoformat(), top[1].isoformat()],
                "peak_impressions": round(top[2], 1),
                "last_impressions": round(windows[0][2], 1),
                "kept": round(now_raw, 3), "site_kept": round(now_site, 3)}
    return None


# ── сборка ────────────────────────────────────────────────────────────────────

def _section(url: str) -> str:
    from .doctor import _prefix, _segment_parts
    return _prefix(_segment_parts(url)[:1])


def _cluster(events: list, cfg: dict) -> list:
    """Существенные правки, слитые по близости: [{date, lines, commits}]."""
    out = []
    gap = datetime.timedelta(days=cfg["cluster_days"])
    for event in events:
        lines = _lines(event)
        if lines is not None and lines < cfg["min_lines"]:
            continue
        if out and event["date"] - out[-1]["last"] <= gap:
            out[-1]["last"] = event["date"]
            out[-1]["commits"].append(event["commit"])
            if lines is None or out[-1]["lines"] is None:
                out[-1]["lines"] = None
            else:
                out[-1]["lines"] += lines
            continue
        out.append({"date": event["date"], "last": event["date"], "lines": lines,
                    "commits": [event["commit"]] if event.get("commit") else []})
    return out


def _sitemap_lastmods(lastmods) -> dict:
    out = {}
    for item in lastmods or ():
        for url, stamp in (item.get("stamps") or {}).items():
            day = parse_day(stamp)
            if day:
                out[url_key(url)] = day
    # Одна дата у большинства страниц — дата сборки, а не правки.
    if len(out) >= 5:
        common, count = Counter(out.values()).most_common(1)[0]
        if count / len(out) > 0.5:
            return {"__fake__": common}
    return out


def _citations(paths: list, keys: set, notes: list) -> dict:
    """{ключ: [{"date", "hits", "source"}]} из замеров cite."""
    from . import cite
    out = defaultdict(list)
    for path in paths or ():
        data = cite.load_result(path)
        when = (parse_day(data.get("date") or data.get("_saved") or "")
                or parse_day(os.path.basename(path)))
        if when is None:
            when = datetime.date.fromtimestamp(os.path.getmtime(path))
            notes.append(tr("{a0}: в замере нет даты — взята дата изменения файла {a1}",
                            a0=path, a1=when))
        got = cite.read_result(path)
        hits = Counter()
        for bucket in got["cited"].values():
            for url, n in bucket.items():
                hits[url_key(url)] += n
        for key, n in hits.items():
            if key in keys:
                out[key].append({"date": when.isoformat(), "hits": n,
                                 "source": os.path.basename(path)})
    return out


def _index_history(folder: str, keys: set) -> dict:
    """{ключ: [{"date", "indexed"}]} из прогонов doctor с выгрузкой индекса."""
    from . import history
    out = defaultdict(list)
    for path in history.runs(folder):
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        funnel = data.get("funnel") if isinstance(data, dict) else None
        if not isinstance(funnel, dict) or not funnel.get("has_index"):
            continue
        when = datetime.datetime.fromtimestamp(history._when(path)).date()
        missing = {url_key(u) for u in funnel.get("not_indexed") or () if isinstance(u, str)}
        for key in keys:
            out[key].append({"date": when.isoformat(), "indexed": key not in missing})
    return out


def build(pages: list, root: str, site: str, perf_specs: list = None, sitemap_lastmods=None,
          cite_paths: list = None, history_dir: str = "", cfg: dict = None) -> dict:
    """Всё вместе: страницы с историей и результатами, сводка по сайту, заметки."""
    from .publish import indexable
    cfg = {**CONFIG, **(cfg or {})}
    notes = []
    pages = [p for p in pages if indexable(p)]
    keys = {p.key for p in pages}

    files, top, git_notes = git_history(root)
    notes += git_notes
    real_top = os.path.realpath(top) if top else ""
    lastmods = _sitemap_lastmods(sitemap_lastmods)
    if "__fake__" in lastmods:
        notes.append(tr("в sitemap у большинства страниц один lastmod ({a0}) — это дата "
                        "сборки, а не правки; как дата правки он не используется",
                        a0=lastmods["__fake__"]))
        lastmods = {}

    series = load_series(perf_specs, site, keys, notes)
    main = max(series.values(), key=lambda s: s.total(None, s.start, s.end)[1]) if series else None
    if main is not None and len(series) > 1:
        notes.append(tr("сводка по сайту и вердикты считаются по {a0} — у него больше всего "
                        "показов; остальные поисковики — в сравнениях каждой правки",
                        a0=main.engine))
    citations = _citations(cite_paths, keys, notes)
    index_runs = _index_history(history_dir, keys) if history_dir else {}

    rows = []
    for page in sorted(pages, key=lambda p: p.url):
        rel = ""
        if real_top:
            rel = os.path.relpath(os.path.realpath(page.path), real_top).replace(os.sep, "/")
        events = files.get(rel) or []
        meta = _meta_dates(page)
        row = {"url": page.url, "path": os.path.relpath(page.path, root).replace(os.sep, "/"),
               "section": _section(page.url), "published": None, "published_source": "",
               "edits": None, "substantive_edits": None, "last_edit": None,
               "last_substantive_edit": None, "changes": [],
               "former_paths": sorted({e["renamed_from"] for e in events if e["renamed_from"]})}
        if events:
            row["published"] = events[0]["date"]
            row["published_source"] = "git"
            later = events[1:]
            row["edits"] = len(later)
            row["last_edit"] = later[-1]["date"] if later else None
            clusters = _cluster(later, cfg)
        else:
            if "published" in meta:
                row["published"], row["published_source"] = meta["published"]
            modified = meta.get("modified") or ((lastmods[page.key], "sitemap")
                                                if page.key in lastmods else None)
            clusters = []
            if modified and (row["published"] is None or modified[0] > row["published"]):
                row["last_edit"] = modified[0]
                row["edit_source"] = modified[1]
                # Размер правки без git неизвестен: она считается существенной,
                # и это сказано в поле `lines: null`.
                clusters = [{"date": modified[0], "last": modified[0], "lines": None,
                             "commits": []}]
        row["substantive_edits"] = len(clusters)
        row["last_substantive_edit"] = clusters[-1]["last"] if clusters else None

        published = row["published"]
        for i, cluster in enumerate(clusters):
            item = {"date": cluster["date"].isoformat(),
                    "until": cluster["last"].isoformat(),
                    "lines": cluster["lines"], "commits": cluster["commits"],
                    "results": {}}
            following = clusters[i + 1]["date"] if i + 1 < len(clusters) else None
            for name, s in sorted(series.items()):
                got = _window_compare(s, page.key, cluster["last"], cfg, published)
                if following and following <= cluster["last"] + datetime.timedelta(
                        days=cfg["window"]):
                    got["next_edit_inside"] = following.isoformat()
                item["results"][name] = got
            if main is not None:
                verdict = item["results"][main.engine]["verdict"]
                item["verdict"] = verdict
                item["label"] = tr(VERDICTS[verdict])
            row["changes"].append(item)

        if main is not None:
            w = datetime.timedelta(days=cfg["window"])
            one = datetime.timedelta(days=1)
            l0, l1 = main.end - w + one, main.end
            p0, p1 = l0 - w, l0 - one
            last, prev = main.total(page.key, l0, l1), main.total(page.key, p0, p1)
            trend = {"engine": main.engine,
                     "last": [l0.isoformat(), l1.isoformat()],
                     "previous": [p0.isoformat(), p1.isoformat()],
                     "clicks_last": round(last[0], 1), "clicks_previous": round(prev[0], 1),
                     "impressions_last": round(last[1], 1),
                     "impressions_previous": round(prev[1], 1)}
            if (main.coverage(p0, l1) < cfg["coverage"]
                    or (published is not None and p0 < published)):
                trend["verdict"] = "too_little_data"
            else:
                trend["verdict"] = compare(prev, last, main.total(None, p0, p1),
                                           main.total(None, l0, l1), cfg,
                                           main.has_clicks)["verdict"]
            trend["label"] = tr(TRENDS[trend["verdict"]])
            row["trend"] = trend
            all_time = main.total(page.key, main.start, main.end)
            row["clicks_total"] = round(all_time[0], 1)
            row["impressions_total"] = round(all_time[1], 1)
            row["decay"] = _decay(main, page.key, cfg, published)
            since = max(published or main.start, main.start)
            days = main.covered_days(since, main.end)
            row["never_impressions"] = bool(
                days >= cfg["never_days"] and main.total(page.key, since, main.end)[1] <= 0)
        if page.key in citations:
            row["ai_citations"] = sorted(citations[page.key], key=lambda c: c["date"])
        if page.key in index_runs:
            row["index_history"] = index_runs[page.key]
        rows.append(row)

    sources = Counter(r["published_source"] for r in rows)
    if pages and not files:
        notes.append(tr("каталог не в git (или git не установлен): даты публикации взяты из "
                        "фронтматтера, JSON-LD и sitemap, число правок неизвестно"))
    elif files and sources.get("git", 0) < len(rows):
        notes.append(tr("{a0} страниц(ы) нет в истории git — их даты взяты из разметки, "
                        "если они там есть", a0=len(rows) - sources.get("git", 0)))
    return {
        "site": site,
        "window": cfg["window"],
        "min_lines": cfg["min_lines"],
        "never_days": cfg["never_days"],
        "engine": main.engine if main is not None else None,
        "engines": {name: {"start": s.start.isoformat(), "end": s.end.isoformat(),
                           "days_with_data": s.covered_days(s.start, s.end),
                           "clicks": s.has_clicks, "urls_not_in_build": s.unmatched}
                    for name, s in sorted(series.items())},
        "dates_from": {k or "unknown": v for k, v in sorted(sources.items())},
        "pages": rows,
        "summary": summarize(rows, main, cfg),
        "notes": notes,
        "disclaimer": tr(DISCLAIMER),
    }


def summarize(rows: list, main, cfg: dict) -> dict:
    """Сводка по сайту: когорты, страницы без показов, угасание, правки и падения, разделы."""
    out = {"pages": len(rows),
           "published_known": sum(1 for r in rows if r["published"]),
           "edited": sum(1 for r in rows if r["substantive_edits"])}
    verdicts = Counter(c.get("verdict") for r in rows for c in r["changes"] if c.get("verdict"))
    out["edit_verdicts"] = dict(sorted(verdicts.items()))

    cohorts = defaultdict(list)
    for row in rows:
        if row["published"]:
            cohorts[row["published"].strftime("%Y-%m")].append(row)
    table = []
    for month in sorted(cohorts):
        entry = {"month": month, "pages": len(cohorts[month]), "ages": {}}
        if main is not None:
            for age in cfg["ages"]:
                measured = hit = 0
                span = datetime.timedelta(days=age - 1)
                for row in cohorts[month]:
                    first = row["published"]
                    if main.coverage(first, first + span) < cfg["coverage"]:
                        continue
                    measured += 1
                    got = main.total(_key(row), first, first + span)
                    hit += 1 if (got[0] if main.has_clicks else got[1]) > 0 else 0
                if measured:
                    entry["ages"][str(age)] = {"measured": measured, "with_results": hit,
                                               "share": round(hit / measured, 3)}
        table.append(entry)
    out["cohorts"] = table
    out["cohort_measure"] = ("clicks" if main is not None and main.has_clicks
                             else "impressions" if main is not None else None)

    if main is not None:
        out["never_impressions"] = [r["url"] for r in rows if r.get("never_impressions")]
        decaying = [r for r in rows if r.get("decay")]
        out["decaying"] = [{"url": r["url"], **r["decay"]}
                           for r in sorted(decaying, key=lambda r: r["decay"]["kept"])]
        fell = []
        for row in rows:
            for change in row["changes"]:
                if change.get("verdict") == "fell":
                    got = change["results"][main.engine]
                    fell.append({"url": row["url"], "date": change["date"],
                                 "lines": change["lines"], "metric": got["metric"],
                                 "change": got["change"], "site_change": got["site_change"],
                                 "adjusted_change": got["adjusted_change"],
                                 "google_updates": got.get("google_updates") or []})
        out["edits_with_drops"] = sorted(fell, key=lambda f: (f["adjusted_change"] or 0))
        trends = Counter(r["trend"]["verdict"] for r in rows if r.get("trend"))
        out["trends"] = dict(sorted(trends.items()))
        w = datetime.timedelta(days=cfg["window"])
        one = datetime.timedelta(days=1)
        l0 = main.end - w + one
        site_last = main.total(None, l0, main.end)
        site_prev = main.total(None, l0 - w, l0 - one)
        out["google_updates"] = (google_updates(l0 - w, main.end)
                                 if main.engine == "google" else [])
        out["site"] = {"clicks_last": round(site_last[0], 1),
                       "clicks_previous": round(site_prev[0], 1),
                       "impressions_last": round(site_last[1], 1),
                       "impressions_previous": round(site_prev[1], 1)}

    sections = defaultdict(list)
    for row in rows:
        sections[row["section"]].append(row)
    table = []
    for name, members in sorted(sections.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        entry = {"section": name, "pages": len(members),
                 "edited": sum(1 for r in members if r["substantive_edits"])}
        ages = sorted((main.end if main is not None else datetime.date.today())
                      - r["published"] for r in members if r["published"])
        entry["median_age_days"] = ages[len(ages) // 2].days if ages else None
        if main is not None:
            with_trend = [r for r in members if r.get("trend")]
            measure = "clicks" if main.has_clicks else "impressions"
            entry["measure"] = measure
            entry["last"] = round(sum(r["trend"][measure + "_last"] for r in with_trend), 1)
            entry["previous"] = round(sum(r["trend"][measure + "_previous"]
                                          for r in with_trend), 1)
            entry["with_results"] = sum(1 for r in with_trend if r["trend"][measure + "_last"] > 0)
            entry["share_with_results"] = round(entry["with_results"] / len(members), 3)
            entry["decaying"] = sum(1 for r in members if r.get("decay"))
            entry["never_impressions"] = sum(1 for r in members if r.get("never_impressions"))
            entry["edits_fell"] = sum(1 for r in members for c in r["changes"]
                                      if c.get("verdict") == "fell")
            entry["edits_rose"] = sum(1 for r in members for c in r["changes"]
                                      if c.get("verdict") == "rose")
        table.append(entry)
    out["sections"] = table
    return out


def _key(row: dict) -> str:
    return url_key(row["url"])


# ── вывод ─────────────────────────────────────────────────────────────────────

CSV_FIELDS = ("url", "section", "published", "published_source", "edits", "substantive_edits",
              "last_substantive_edit", "last_edit_verdict", "clicks_last", "clicks_previous",
              "impressions_last", "impressions_previous", "trend", "decaying",
              "never_impressions", "ai_citations", "indexed")


def csv_rows(result: dict) -> list:
    out = []
    for row in result["pages"]:
        trend = row.get("trend") or {}
        last_change = row["changes"][-1] if row["changes"] else {}
        index = row.get("index_history") or []
        cited = row.get("ai_citations") or []
        out.append({
            "url": row["url"], "section": row["section"],
            "published": row["published"].isoformat() if row["published"] else "",
            "published_source": row["published_source"],
            "edits": "" if row["edits"] is None else row["edits"],
            "substantive_edits": row["substantive_edits"],
            "last_substantive_edit": (row["last_substantive_edit"].isoformat()
                                      if row["last_substantive_edit"] else ""),
            "last_edit_verdict": last_change.get("verdict", ""),
            "clicks_last": trend.get("clicks_last", ""),
            "clicks_previous": trend.get("clicks_previous", ""),
            "impressions_last": trend.get("impressions_last", ""),
            "impressions_previous": trend.get("impressions_previous", ""),
            "trend": trend.get("verdict", ""),
            "decaying": "yes" if row.get("decay") else ("no" if "decay" in row else ""),
            "never_impressions": ("yes" if row.get("never_impressions")
                                  else ("no" if "never_impressions" in row else "")),
            "ai_citations": cited[-1]["hits"] if cited else "",
            "indexed": ("" if not index else ("yes" if index[-1]["indexed"] else "no")),
        })
    return out


def write_csv(result: dict, path: str) -> None:
    write_dicts(path, CSV_FIELDS, csv_rows(result))
