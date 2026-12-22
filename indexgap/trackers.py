# -*- coding: utf-8 -*-
"""
Выгрузки трекеров позиций: `plan --positions` и `ctr-gap --positions`.

Трекер (Topvisor, Semrush Position Tracking, Ahrefs Rank Tracker, SE Ranking,
Serpstat, SISTRIX, Keys.so) знает три вещи, которых нет в списке ключей:
позицию сайта по запросу, адрес, который ранжируется, и частоту запроса.
Показов и кликов у него нет, поэтому в кривую CTR такие строки не идут.
Зато по ним видно разрыв: какой спрос уже обслужен страницей в топе, какой
стоит рядом с топом и какой не обслужен ничем.

Трекер узнаётся по шапке (`signature` в `data/trackers.json`) или по имени
файла; метка `topvisor=файл.csv` сильнее догадки. Столбцы ищутся по
синонимам на русском и английском. Формат сверен с документацией только у
Ahrefs (API v3 rank-tracker/overview); у остальных — `"confirmed": false`,
и вывод это говорит.

Позиции по датам в столбцах (широкая выгрузка: `2026-11-30`, `30.11.2026`,
`example.com_20261130` и рядом `…_landing`) сводятся к последней дате.

Файлы читаются общими помощниками чтения таблиц (`gsc.read_tables`), здесь —
только сопоставление столбцов.
"""

from __future__ import annotations

import datetime
import json
import os
import re

from . import refdata, sources
from .core import SourceError, read_text, url_key
from .i18n import N_, tr

DATA_FILE = "trackers.json"
FIELDS = ("keyword", "position", "url", "volume", "date")
# Ключ ни запросом, ни позицией не делают служебные поля Ahrefs и других.
_KEYWORD_AVOID = ("difficulty", "kd", "intent", "_prev", "count", "words", "frozen",
                  "has_data", "parent", "тег", "tags", "group", "групп")
# Полосы позиций: подпись, нижняя и верхняя граница включительно.
BANDS = (("1–3", 1, 3), ("4–10", 4, 10), ("11–20", 11, 20), ("21–100", 21, 100))
ABSENT = "absent"
TOP = 10
# Проверка на одну-три страницы выдачи: «нет позиции» может значить «не смотрели».
SHALLOW = 30
_NOT_RANKED = {"", "-", "—", "–", "0", "n/a", "na", "none", "null", "нет", "не найден",
               "не найдено", ">100", "100+", "> 100", "not in top 100", "not found"}

BAND_TITLE = {
    "1–3": N_("позиции 1–3"),
    "4–10": N_("позиции 4–10"),
    "11–20": N_("позиции 11–20 — рядом с топом"),
    "21–100": N_("позиции 21–100"),
    ABSENT: N_("нет в выдаче или дальше 100"),
}


def data() -> dict:
    found = refdata.load(DATA_FILE)
    if not isinstance(found.get("trackers"), list) or not found["trackers"]:
        raise SourceError(tr("Справочник {a0} не читается: {a1}. Переустанови пакет.",
                             a0=DATA_FILE, a1="no trackers"))
    return found


def trackers() -> list:
    return list(data()["trackers"])


def by_id(ident: str) -> dict:
    ident = str(ident or "").strip().lower()
    for item in trackers():
        names = {item["id"], item["title"].lower()} | {f.lower() for f in item.get("files") or ()}
        if ident in names:
            return item
    return {}


def known_labels() -> str:
    return ", ".join(t["id"] for t in trackers())


# ── шапка ─────────────────────────────────────────────────────────────────────

def _norm(cell) -> str:
    text = str(cell or "").replace("﻿", "").strip().lower()
    return " ".join(text.replace("ё", "е").split())


_DATE_PATTERNS = (
    (re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)"), (1, 2, 3)),
    (re.compile(r"(?<!\d)(\d{2})\.(\d{2})\.(\d{4})(?!\d)"), (3, 2, 1)),
    (re.compile(r"(?<!\d)(\d{4})(\d{2})(\d{2})(?!\d)"), (1, 2, 3)),
)


def _header_date(cell: str) -> str:
    """Дата в заголовке столбца (`2026-11-30`, `30.11.2026`, `site_20261130`) или пустая строка."""
    for pattern, order in _DATE_PATTERNS:
        found = pattern.search(cell)
        if not found:
            continue
        y, m, d = (int(found.group(i)) for i in order)
        try:
            return datetime.date(y, m, d).isoformat()
        except ValueError:
            continue
    return ""


def _value_date(cell) -> str:
    return _header_date(_norm(cell)[:10]) if cell else ""


def _wide(header: list) -> dict:
    """{дата: {"position": i, "url": i}} — позиции по датам в столбцах."""
    out = {}
    for i, cell in enumerate(header):
        day = _header_date(cell)
        if not day:
            continue
        slot = out.setdefault(day, {})
        if any(w in cell for w in ("landing", "url", "страниц", "адрес")):
            slot.setdefault("url", i)
        elif any(w in cell for w in ("volume", "частот", "diff", "change", "изменен",
                                     "type", "тип")):
            continue
        else:
            slot.setdefault("position", i)
    return {d: s for d, s in out.items() if "position" in s}


def resolve(header: list, tracker: dict = None) -> dict:
    """
    Номера столбцов {"keyword", "position", "url", "volume", "date", "wide"}.

    Сначала точные совпадения со синонимами, потом вхождения; столбец,
    уже занятый одним полем, другому не достаётся. `wide` — позиции по датам.
    """
    ref = data()
    header = [_norm(h) for h in header]
    aliases = {f: [_norm(a) for a in ref["common_columns"].get(f, ())] for f in FIELDS}
    for f, extra in ((tracker or {}).get("columns") or {}).items():
        aliases.setdefault(f, [])
        aliases[f] = [_norm(a) for a in extra] + aliases[f]
    avoid = {f: [_norm(a) for a in ref.get("avoid", {}).get(f, ())] for f in FIELDS}
    avoid["keyword"] = list(_KEYWORD_AVOID)
    wide = _wide(header)
    taken = {i for slot in wide.values() for i in slot.values()}
    out = {f: -1 for f in FIELDS}
    for exact in (True, False):
        for field in FIELDS:
            if out[field] >= 0:
                continue
            for i, cell in enumerate(header):
                if i in taken or not cell or any(a in cell for a in avoid[field]):
                    continue
                hit = cell in aliases[field] if exact else any(
                    a in cell for a in aliases[field] if len(a) > 2)
                if hit:
                    out[field] = i
                    taken.add(i)
                    break
    out["wide"] = wide if out["position"] < 0 else {}
    return out


def detect(header: list, path: str) -> dict:
    """Трекер по шапке (сильнее) и имени файла; пустой словарь — не узнан."""
    cells = [_norm(h) for h in header]
    joined = " | ".join(cells)
    name = os.path.basename(path).lower()
    best, score = {}, 0
    for item in trackers():
        got = 0
        if any(_norm(s) in joined for s in item.get("signature") or ()):
            got = 2
        elif any(f in name for f in item.get("files") or ()):
            got = 1
        if got > score:
            best, score = item, got
    return best


# ── значения ──────────────────────────────────────────────────────────────────

def _position(cell):
    text = _norm(cell)
    if text in _NOT_RANKED or text.startswith((">", "–", "—")):
        return None
    from .doctor import _number
    value = _number(text.split()[0] if text else "")
    if value <= 0 or value > 1000:
        return None
    return int(value) if value == int(value) else round(value, 1)


def _volume(cell):
    from .doctor import _number
    text = str(cell or "").strip()
    if not text or _norm(text) in _NOT_RANKED:
        return None
    value = _number(text, integer=True)
    return int(value) if value >= 0 else None


def _url(cell) -> str:
    text = str(cell or "").strip()
    if text.startswith(("http://", "https://", "/")):
        return text
    if re.match(r"^[\w.-]+\.[a-z]{2,}(/|$)", text, re.I):
        return "https://" + text
    return ""


# ── файл ──────────────────────────────────────────────────────────────────────

def _json_rows(path: str, tracker: dict) -> list:
    """JSON Ahrefs API: {"overviews": […]} или список объектов → таблица."""
    try:
        payload = json.loads(read_text(path)[0])
    except (ValueError, RecursionError):
        return []
    items = None
    if isinstance(payload, list):
        items = payload
    elif isinstance(payload, dict):
        keys = list((tracker or {}).get("json_keys") or ())
        for t in trackers():
            keys += [k for k in t.get("json_keys") or () if k not in keys]
        for key in keys + ["keywords", "rows", "items", "data"]:
            if isinstance(payload.get(key), list):
                items = payload[key]
                break
    items = [i for i in items or () if isinstance(i, dict)]
    if not items:
        return []
    keys = []
    for item in items:
        for k in item:
            if k not in keys:
                keys.append(k)

    def cell(value):
        if isinstance(value, list):
            return " ".join(str(v) for v in value)
        return "" if value is None else str(value)
    return [keys] + [[cell(i.get(k)) for k in keys] for i in items]


def _tables(path: str, tracker: dict) -> list:
    from . import gsc
    if not _is_zip(path) and (path.lower().endswith(".json")
                              or read_text(path)[0].lstrip()[:1] in "[{"):
        rows = _json_rows(path, tracker)
        if rows:
            return [(os.path.basename(path), rows)]
    return gsc.read_tables(path)


def _is_zip(path: str) -> bool:
    with open(path, "rb") as fh:
        return fh.read(2) == b"PK"


def _header_row(rows: list) -> int:
    """Номер строки шапки: над таблицей бывает название отчёта и пустые строки."""
    for i, row in enumerate(rows[:15]):
        col = resolve(row)
        if col["keyword"] >= 0 and (col["position"] >= 0 or col["wide"]):
            return i
    return -1


def read(spec: str) -> dict:
    """
    Одна выгрузка трекера → {"file", "tracker", "title", "confirmed", "date",
    "rows": [{"keyword", "url", "position", "volume", "date"}], "notes"}.

    `spec` — путь или `трекер=путь`. Строки одного ключа (регионы, поисковики,
    дни) сводятся в одну: последняя дата, лучшая позиция, наибольшая частота.
    """
    label, path = sources.parse_spec(spec)
    if not os.path.exists(path):
        raise SourceError(tr("Файл не найден: {a0}", a0=path))
    if os.path.isdir(path):
        raise SourceError(tr("{a0} — это каталог, а нужен файл выгрузки.", a0=path))
    forced = {}
    if label:
        forced = by_id(label)
        if not forced:
            raise SourceError(tr("--positions {a0}: трекер «{a1}» не знаком. Известны: {a2}",
                                 a0=spec, a1=label, a2=known_labels()))
    found, header, body, col = None, [], [], None
    for name, rows in _tables(path, forced):
        start = _header_row(rows)
        if start < 0:
            continue
        header, body = rows[start], rows[start + 1:]
        found = name
        break
    if found is None:
        first = []
        for _name, rows in _tables(path, forced)[:1]:
            first = next((r for r in rows if any(str(c).strip() for c in r)), [])
        raise SourceError(tr(
            "{a0}: это не выгрузка позиций — нужен столбец ключа (keyword, «Запрос», "
            "«Ключевая фраза») и позиции (position, «Позиция» или позиции по датам в "
            "столбцах). Заголовки: {a1}", a0=path,
            a1=", ".join(str(c) for c in first[:10]) or "—"))
    tracker = forced or detect(header, path)
    if not tracker:
        raise SourceError(tr(
            "{a0}: трекер не узнан ни по шапке, ни по имени файла. Назови его меткой: "
            "--positions topvisor={a0}. Известны: {a1}. Заголовки: {a2}",
            a0=path, a1=known_labels(), a2=", ".join(str(c) for c in header[:10])))
    col = resolve(header, tracker)
    merged = {}
    latest = ""
    market_col = _market_columns(header)
    markets = {}
    for raw in body:
        def get(i):
            return raw[i] if 0 <= i < len(raw) else ""
        keyword = " ".join(str(get(col["keyword"])).split())
        if not keyword:
            continue
        position, url, day = None, "", ""
        if col["wide"]:
            for stamp in sorted(col["wide"], reverse=True):
                slot = col["wide"][stamp]
                value = str(get(slot["position"])).strip()
                if value == "" and stamp != max(col["wide"]):
                    continue
                position, day = _position(value), stamp
                url = _url(get(slot.get("url", -1)))
                break
        else:
            position = _position(get(col["position"]))
            day = _value_date(get(col["date"])) if col["date"] >= 0 else ""
        if not url:
            url = _url(get(col["url"]))
        volume = _volume(get(col["volume"])) if col["volume"] >= 0 else None
        latest = max(latest, day)
        row = {"keyword": keyword, "url": url, "position": position, "volume": volume,
               "date": day}
        if market_col:
            where = {f: str(get(i)).strip() for f, i in market_col.items()}
            slot = markets.setdefault(tuple(sorted(where.items())), dict(where, merged={}))
            _merge(slot["merged"], dict(row))
            row["market"] = market_name(where)
        _merge(merged, row)
    if len(markets) < 2:
        # Рынок один — свод и есть разрез, подписывать строки незачем.
        markets = {}
        for row in merged.values():
            row.pop("market", None)
    notes = []
    if markets:
        notes.append(tr("{a0}: в файле несколько поисковиков и регионов ({a1}). Общий свод "
                        "берёт по ключу лучшую позицию и наибольшую частоту из всех, и они "
                        "могут быть из разных мест; решай по разрезу ниже.",
                        a0=os.path.basename(path), a1=len(markets)))
    if not tracker.get("confirmed"):
        notes.append(tr("{a0}: формат выгрузки не сверен с документацией вендора — столбцы "
                        "найдены по синонимам: ключ «{a1}», позиция «{a2}», адрес «{a3}», "
                        "частота «{a4}». Проверь, что это они.",
                        a0=tracker["title"], a1=_label(header, col["keyword"]),
                        a2=_label(header, col["position"]) if not col["wide"]
                        else tr("по датам, последняя {a0}", a0=max(col["wide"])),
                        a3=_label(header, col["url"]) if col["url"] >= 0 or not col["wide"]
                        else tr("по датам"), a4=_label(header, col["volume"])))
    if col["volume"] < 0:
        notes.append(tr("{a0}: столбца частоты нет — спрос по полосам позиций не посчитать, "
                        "только число ключей.", a0=os.path.basename(path)))
    return {"file": path, "tracker": tracker["id"], "title": tracker["title"],
            "confirmed": bool(tracker.get("confirmed")), "date": latest,
            "rows": list(merged.values()), "notes": notes,
            "markets": [{"engine": m.get("engine", ""), "region": m.get("region", ""),
                         "region_index": m.get("region_index", ""),
                         "rows": list(m["merged"].values())} for m in markets.values()]}


def _market_columns(header: list) -> dict:
    """
    Столбцы поисковика и региона — только точные имена (их пишет `indexgap
    topvisor positions`): догадка по вхождению приняла бы за регион что угодно.
    """
    names = [_norm(h) for h in header]
    found = {f: names.index(n) for f, n in (("engine", "engine"), ("region", "region"),
                                            ("region_index", "topvisor_region_index"))
             if n in names}
    return found if "engine" in found else {}


def market_name(item: dict) -> str:
    name = ", ".join(x for x in (item.get("engine"), item.get("region")) if x)
    return f"{name} (#{item['region_index']})" if item.get("region_index") else name


def _merge(merged: dict, row: dict) -> None:
    """Строка ключа в свод: последняя дата, лучшая позиция, наибольшая частота."""
    key = row["keyword"].lower()
    old = merged.get(key)
    if old is None:
        merged[key] = row
        return
    if row["date"] > old["date"]:
        if row["volume"] is None:
            row["volume"] = old["volume"]
        merged[key] = row
        return
    if row["date"] < old["date"]:
        return
    if row["position"] is not None and (old["position"] is None
                                        or row["position"] < old["position"]):
        old["position"], old["url"] = row["position"], row["url"] or old["url"]
        if "market" in row:
            old["market"] = row["market"]
    if row["volume"] is not None and (old["volume"] is None or row["volume"] > old["volume"]):
        old["volume"] = row["volume"]


def _label(header: list, i: int) -> str:
    return str(header[i]).strip() if 0 <= i < len(header) else "—"


def load(specs: list) -> dict:
    """Несколько выгрузок → {"files": [...], "rows": [...]}; один ключ — одна строка."""
    out = {"files": [], "rows": [], "notes": [], "markets": []}
    seen = {}
    for spec in specs or ():
        got = read(spec)
        out["files"].append({"file": got["file"], "tracker": got["tracker"],
                             "title": got["title"], "confirmed": got["confirmed"],
                             "date": got["date"], "rows": len(got["rows"])})
        out["notes"] += got["notes"]
        out["markets"] += [dict(m, tracker=got["tracker"]) for m in got["markets"]]
        for row in got["rows"]:
            key = row["keyword"].lower()
            old = seen.get(key)
            if old is None or (row["position"] is not None and (
                    old["position"] is None or row["position"] < old["position"])):
                seen[key] = dict(row, tracker=got["tracker"])
    out["rows"] = list(seen.values())
    return out


# ── разрыв ────────────────────────────────────────────────────────────────────

def band(position) -> str:
    if position is None:
        return ABSENT
    for label, low, high in BANDS:
        if low <= position <= high:
            return label
    return ABSENT


def gap(rows: list, pages: dict = None, site: str = "", queries: set = None) -> dict:
    """
    Полосы позиций со спросом и списки разрыва.

    `near` — позиции 4–20 по убыванию частоты: страница есть, до топа близко.
    `absent` — спрос, который не обслужен ничем (нет в выдаче или дальше 100).
    `not_in_build` — адрес трекера, которого нет в сборке (если она передана).
    `no_impressions` — ключи в топ-20, которых нет в выгрузке Search Console
    (если она передана): другой поисковик или регион, либо страница не та.
    """
    from urllib.parse import urljoin
    bands = {label: {"keywords": 0, "volume": 0} for label, _l, _h in BANDS}
    bands[ABSENT] = {"keywords": 0, "volume": 0}
    near, absent, missing, unseen = [], [], [], []
    for row in rows:
        label = band(row["position"])
        bands[label]["keywords"] += 1
        bands[label]["volume"] += row["volume"] or 0
        if label in ("4–10", "11–20"):
            near.append(row)
        elif label == ABSENT:
            absent.append(row)
        if pages and row["url"] and row["position"] is not None:
            key = url_key(urljoin(site or "", row["url"]))
            if key and key not in pages:
                missing.append(row)
        if queries is not None and row["position"] is not None and row["position"] <= 20:
            if " ".join(row["keyword"].lower().split()) not in queries:
                unseen.append(row)

    def order(items):
        return sorted(items, key=lambda r: (-(r["volume"] or 0), r["position"] or 999,
                                            r["keyword"]))
    total = sum(r["volume"] or 0 for r in rows)
    return {"keywords": len(rows), "volume": total,
            "has_volume": any(r["volume"] is not None for r in rows),
            "bands": bands, "near": order(near), "absent": order(absent),
            "not_in_build": order(missing) if pages else None,
            "no_impressions": order(unseen) if queries is not None else None}


def gap_by_market(markets: list) -> list:
    """Тот же разрыв отдельно по каждому поисковику и региону выгрузки."""
    out = []
    for market in markets or ():
        got = gap(market["rows"])
        deepest = max((r["position"] for r in market["rows"] if r["position"] is not None),
                      default=None)
        out.append({"deepest": deepest,
                    "shallow": bool(got["absent"]) and deepest is not None
                    and deepest <= SHALLOW,
                    "engine": market["engine"], "region": market["region"],
                    "region_index": market["region_index"],
                    "date": max((r["date"] for r in market["rows"]), default=""),
                    **{k: got[k] for k in ("keywords", "volume", "has_volume", "bands",
                                           "near", "absent")}})
    return sorted(out, key=lambda m: (m["engine"], m["region"], m["region_index"]))


def overlap(rows: list, keywords: list) -> list:
    """Ключи датасета, у которых трекер уже видит страницу в топ-20: риск каннибализации."""
    known = {r["keyword"].lower(): r for r in rows}
    out = []
    for keyword in keywords:
        row = known.get(" ".join(str(keyword).lower().split()))
        if row and row["url"] and row["position"] is not None and row["position"] <= 20:
            out.append(row)
    return sorted(out, key=lambda r: (r["position"], r["keyword"]))


# Столбцы датасета, где стоит страница, назначенная запросу. Только точные
# имена: `source_url` или `image_url` — адреса о другом.
PAGE_COLUMNS = ("url", "page", "page_url", "target_url", "landing", "landing_page", "target",
                "target_page", "target_path", "страница", "адрес", "адрес_страницы", "целевая_страница",
                "целевой_url", "посадочная", "посадочная_страница")


def assigned_pages(rows: list, keyword_field: str) -> dict:
    """{ключ в нижнем регистре: назначенный адрес} из датасета; нет столбца — пусто."""
    fields = {}
    for row in rows:
        for name in row:
            fields.setdefault(re.sub(r"[\s-]+", "_", str(name or "").strip().lower()), name)
    column = next((fields[c] for c in PAGE_COLUMNS
                   if c in fields and fields[c] != keyword_field), None)
    out = {}
    for row in rows if column else ():
        keyword = " ".join(str(row.get(keyword_field) or "").lower().split())
        url = _url(row.get(column))
        if keyword and url:
            out.setdefault(keyword, url)
    return out


def _same_page(one: str, other: str) -> bool:
    """Один адрес: `/a` и `https://site.example/a/` — да, чужой хост — нет."""
    from urllib.parse import urljoin
    if one.startswith("/"):
        one = urljoin(other, one)
    elif other.startswith("/"):
        other = urljoin(one, other)
    return url_key(one) == url_key(other)


def wrong_page(loaded: dict, assigned: dict) -> dict:
    """
    Запросы, по которым ранжируется не та страница, что им назначена.

    Каждый рынок отдельно: в Яндексе может стоять нужная страница, а в Google —
    соседняя. `checked` — позиций с адресом у ключей, которым страница назначена.
    """
    if not assigned:
        return None
    markets = loaded.get("markets") or [{"rows": loaded["rows"]}]
    checked, wrong = 0, []
    for market in markets:
        for row in market["rows"]:
            want = assigned.get(" ".join(row["keyword"].lower().split()))
            if not want or not row["url"] or row["position"] is None:
                continue
            checked += 1
            if not _same_page(row["url"], want):
                wrong.append(dict(row, expected=want, market=market_name(market)))
    wrong.sort(key=lambda r: (-(r["volume"] or 0), r["position"], r["keyword"], r["market"]))
    return {"checked": checked, "wrong": wrong}


def render_wrong(result: dict, limit: int = TOP) -> list:
    if not result or not result["checked"]:
        return []
    wrong = result["wrong"]
    if not wrong:
        return [tr("  Назначенная страница ранжируется по всем проверенным позициям: {a0}",
                   a0=result["checked"])]
    lines = [tr("  Ранжируется не та страница, что назначена запросу: {a0} из {a1} позиций "
                "(первые {a2}). По каждой реши: усилить назначенную или закрепить запрос за "
                "той, что уже в выдаче:", a0=len(wrong), a1=result["checked"],
                a2=min(limit, len(wrong)))]
    for row in wrong[:limit]:
        lines.append("    " + item_line(row))
        lines.append(tr("      назначена: {a0}", a0=row["expected"]))
    return lines


def as_dataset(rows: list) -> dict:
    """Строки трекера как датасет `plan`: keyword, url, position, volume."""
    fields = ["keyword", "url", "position", "volume"]
    out = []
    for row in sorted(rows, key=lambda r: (-(r["volume"] or 0), r["keyword"])):
        out.append({"keyword": row["keyword"], "url": row["url"],
                    "position": "" if row["position"] is None else str(row["position"]),
                    "volume": "" if row["volume"] is None else str(row["volume"])})
    return {"rows": out, "fields": fields, "encoding": "utf-8", "delimiter": "",
            "problems": [], "lines": list(range(2, len(out) + 2))}


# ── вывод ─────────────────────────────────────────────────────────────────────

def item_line(row: dict) -> str:
    pos = "—" if row["position"] is None else row["position"]
    vol = "—" if row["volume"] is None else row["volume"]
    where = f" → {row['url']}" if row["url"] else ""
    if row.get("market") and row["position"] is not None:
        where = f" [{row['market']}]" + where
    return tr("«{a0}»: позиция {a1}, частота {a2}{a3}", a0=row["keyword"], a1=pos, a2=vol,
              a3=where)


def render(loaded: dict, result: dict, limit: int = TOP) -> list:
    lines = [tr("\nПозиции трекера (без показов и кликов: в кривую CTR не идут):")]
    for f in loaded["files"]:
        state = tr("формат сверен") if f["confirmed"] else tr("формат не сверен, по синонимам")
        lines.append(tr("  Прочитано: {a0} — {a1}, ключей {a2}{a3}; {a4}",
                        a0=os.path.basename(f["file"]), a1=f["title"], a2=f["rows"],
                        a3=tr(", дата {a0}", a0=f["date"]) if f["date"] else "", a4=state))
    for note in loaded["notes"]:
        lines.append(f"  ! {note}")
    for label in [b[0] for b in BANDS] + [ABSENT]:
        got = result["bands"][label]
        if result["has_volume"]:
            lines.append(tr("  {a0:<38} ключей {a1:>5}, частота {a2:>8}",
                            a0=tr(BAND_TITLE[label]), a1=got["keywords"], a2=got["volume"]))
        else:
            lines.append(tr("  {a0:<38} ключей {a1:>5}", a0=tr(BAND_TITLE[label]),
                            a1=got["keywords"]))
    if result["near"]:
        lines.append(tr("  Рядом с топом — страница есть, дотянуть сниппет, ссылки и текст "
                        "(первые {a0} по частоте):", a0=min(limit, len(result["near"]))))
        lines += ["    " + item_line(r) for r in result["near"][:limit]]
    if result["absent"]:
        lines.append(tr("  Спрос без позиции — страницы под запрос нет или она не "
                        "ранжируется (первые {a0}):", a0=min(limit, len(result["absent"]))))
        lines += ["    " + item_line(r) for r in result["absent"][:limit]]
    if result["not_in_build"]:
        lines.append(tr("  Адрес из трекера не найден в сборке ({a0}) — страница переехала "
                        "или ранжируется не та:", a0=len(result["not_in_build"])))
        lines += ["    " + item_line(r) for r in result["not_in_build"][:limit]]
    if result["no_impressions"]:
        lines.append(tr("  В топ-20 трекера, но в выгрузке Search Console запроса нет ({a0}): "
                        "другой поисковик или регион трекера, либо спрос ниже порога "
                        "панели:", a0=len(result["no_impressions"])))
        lines += ["    " + item_line(r) for r in result["no_impressions"][:limit]]
    for market in gap_by_market(loaded.get("markets")):
        bands = market["bands"]
        lines.append(tr("  {a0}: 1–3 — {a1}, 4–10 — {a2}, 11–20 — {a3}, 21–100 — {a4}, "
                        "нет в выдаче — {a5}", a0=market_name(market),
                        a1=bands["1–3"]["keywords"], a2=bands["4–10"]["keywords"],
                        a3=bands["11–20"]["keywords"], a4=bands["21–100"]["keywords"],
                        a5=bands[ABSENT]["keywords"]))
        if market["shallow"]:
            lines.append(tr("    ! ниже позиции {a0} в файле ничего нет: возможно, трекер глубже "
                            "не проверяет, и «нет в выдаче» здесь значит «глубже {a0}»",
                            a0=market["deepest"]))
        if market["near"]:
            lines.append(tr("    рядом с топом:"))
            lines += ["      " + item_line(r) for r in market["near"][:3]]
        if market["absent"]:
            lines.append(tr("    спрос без позиции:"))
            lines += ["      " + item_line(r) for r in market["absent"][:3]]
    lines.append(tr("  Частота — оценка трекера, а не показы: разрыв — подсказка, где "
                    "спрос, а не прогноз трафика."))
    return lines
