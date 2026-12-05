# -*- coding: utf-8 -*-
"""
Выгрузки статистики карточек на картах: `indexgap maps --stats`.

Рядом с Business Profile Performance API (`maps --gbp-performance`, формат подтверждён)
читаются выгрузки кабинетов:

  * Яндекс Бизнес — «Статистика → Профиль на Яндексе», график в Excel
    (справка yandex.ru/support/business-priority/stat.html называет метрики
    «Переходов в профиль компании», «Проложено маршрутов», «Нажатий
    «Позвонить»», «Переходов на сайт» и группировку по дням, неделям,
    месяцам, но не столбцы файла);
  * Apple Business Connect — Insights, кнопка Download, CSV (справка Apple
    видна только в выдаче поиска: Place card views, Website, Call, Directions);
  * 2ГИС — статистика личного кабинета (справку открыть не удалось).

Ни у одного вендора столбцы файла не описаны, поэтому чтение терпимое:
синонимы метрик по-русски и по-английски лежат в `data/maps.json`
(`perf.aliases`), там же — страница, дата проверки и `"confirmed": false`.
Метрики бывают в столбцах (строка — день) или в строках (столбец — день,
либо «Итого»): понимаются оба вида. Строка «Итого» / «Total» в сумму не идёт,
чтобы не сложить дни дважды.

Итог — та же строка, что у `maps.read_perf`: показы в картах, звонки,
маршруты, клики на сайт. «Показы» у каждой карты свои: у Google — показы
карточки (уникальные пользователи за день), у Яндекса — переходы в профиль,
у Apple — просмотры карточки; вывод это оговаривает.
"""

from __future__ import annotations

import os

from . import sources
from .core import SourceError
from .i18n import tr

# Метрика выгрузки → столбец таблицы `maps` (как в maps.PERF_COLUMNS).
TARGET = {"views": "views_maps", "directions": "directions", "calls": "calls",
          "website": "website"}
METRICS = ("views", "directions", "calls", "website")
_TOTAL = ("итого", "всего", "total", "totals", "sum", "сумма", "grand total")


def providers() -> list:
    """Карты, чью выгрузку читает `--stats`: у них в perf есть aliases."""
    from . import maps
    return [s for s in maps.services() if (s.get("perf") or {}).get("aliases")]


def labels() -> str:
    return ", ".join(_short(s) for s in providers())


def _short(service: dict) -> str:
    return {"yandex-maps": "yandex", "apple-maps": "apple"}.get(service["id"], service["id"])


def by_label(label: str) -> dict:
    label = _norm(label)
    for service in providers():
        perf = service["perf"]
        names = {service["id"], _short(service), _norm(service["name"]),
                 _norm(perf.get("import", ""))}
        if label in names:
            return service
    return {}


def _norm(cell) -> str:
    text = str(cell or "").replace("﻿", "").strip().lower().replace("ё", "е")
    for quote in "«»\"“”'":
        text = text.replace(quote, "")
    return " ".join(text.split())


def _metric(cell: str, aliases: dict) -> str:
    """Метрика по заголовку или подписи строки; точное совпадение важнее вхождения."""
    text = _norm(cell)
    if not text:
        return ""
    for metric in METRICS:
        if text in (_norm(a) for a in aliases.get(metric, ())):
            return metric
    for metric in METRICS:
        if any(len(_norm(a)) > 3 and _norm(a) in text for a in aliases.get(metric, ())):
            return metric
    return ""


def _number(cell):
    from .doctor import _number as parse
    text = str(cell or "").strip()
    if not text:
        return None
    value = parse(text, integer=True)
    if value < 0:
        value = parse(text)
    return value if value >= 0 else None


def _date(cell) -> str:
    from .trackers import _header_date
    return _header_date(_norm(cell))


def detect(rows: list, path: str) -> dict:
    """Карта по словам в первых строках (сильнее) и по имени файла."""
    text = " | ".join(_norm(c) for row in rows[:15] for c in row)
    name = os.path.basename(path).lower()
    best, score = {}, 0
    for service in providers():
        perf = service["perf"]
        got = 0
        if any(_norm(s) in text for s in perf.get("signature") or ()):
            got = 2
        elif any(f in name for f in perf.get("files") or ()):
            got = 1
        if got > score:
            best, score = service, got
    return best


def _by_columns(rows: list, aliases: dict) -> dict:
    """Метрики в столбцах: шапка — первая строка, где узнана хоть одна метрика."""
    for start, header in enumerate(rows[:15]):
        cols = {}
        for i, cell in enumerate(header):
            metric = _metric(cell, aliases)
            if metric and metric not in cols:
                cols[metric] = i
        if not cols:
            continue
        totals = {m: 0 for m in cols}
        dates, numbers = set(), 0
        date_col = next((i for i, c in enumerate(header)
                         if _norm(c) in ("дата", "date", "день", "day", "период", "period",
                                         "неделя", "week", "месяц", "month")), -1)
        for row in rows[start + 1:]:
            first = _norm(row[0]) if row else ""
            if first in _TOTAL:
                continue
            stamp = _date(row[date_col]) if 0 <= date_col < len(row) else ""
            got = False
            for metric, i in cols.items():
                value = _number(row[i]) if i < len(row) else None
                if value is not None:
                    totals[metric] += value
                    got = True
                    numbers += 1
            if got and stamp:
                dates.add(stamp)
        # Подпись метрики в строке, а не в шапке: чисел под ней нет.
        return {"totals": totals, "dates": dates} if numbers else {}
    return {}


def _by_rows(rows: list, aliases: dict) -> dict:
    """Метрики в строках: подпись в любой ячейке, числа — в остальных (или в «Итого»)."""
    header = rows[0] if rows else []
    total_col = next((i for i, c in enumerate(header) if _norm(c) in _TOTAL), -1)
    dates = {i: _date(c) for i, c in enumerate(header) if _date(c)}
    totals = {}
    for row in rows:
        metric, at = "", -1
        for i, cell in enumerate(row):
            metric = _metric(cell, aliases)
            if metric:
                at = i
                break
        if not metric or metric in totals:
            continue
        if 0 <= total_col < len(row) and _number(row[total_col]) is not None:
            totals[metric] = _number(row[total_col])
            continue
        values = [_number(c) for i, c in enumerate(row) if i != at]
        values = [v for v in values if v is not None]
        if values:
            totals[metric] = sum(values)
    used = set(dates.values()) if totals else set()
    return {"totals": totals, "dates": used} if totals else {}


def read(spec: str) -> dict:
    """
    `[yandex|apple|2gis=]файл` → строка таблицы карт:
    {"file", "provider", "title", "first", "last", "days", "metrics",
    "views_maps", "views_search", "calls", "directions", "website", "confirmed"}.
    """
    from . import gsc, maps
    label, path = sources.parse_spec(spec)
    if not os.path.exists(path):
        raise SourceError(tr("Файл не найден: {a0}", a0=path))
    if os.path.isdir(path):
        raise SourceError(tr("{a0} — это каталог, а нужен файл выгрузки.", a0=path))
    forced = {}
    if label:
        forced = by_label(label)
        if not forced:
            raise SourceError(tr("--stats {a0}: карта «{a1}» не знакома. Известны: {a2}",
                                 a0=spec, a1=label, a2=labels()))
    tables = gsc.read_tables(path)
    first_rows = next((rows for _n, rows in tables if rows), [])
    service = forced or detect(first_rows, path)
    if not service:
        raise SourceError(tr(
            "{a0}: чья это выгрузка, не понять ни по словам в файле, ни по имени. Назови "
            "карту меткой: --stats yandex={a0}. Известны: {a1}", a0=path, a1=labels()))
    aliases = service["perf"]["aliases"]
    got = {}
    for _name, rows in tables:
        rows = [r for r in rows if any(str(c).strip() for c in r)]
        got = _by_columns(rows, aliases) or _by_rows(rows, aliases)
        if got:
            break
    if not got:
        heads = ", ".join(str(c) for c in (first_rows[0] if first_rows else [])[:8]) or "—"
        raise SourceError(tr(
            "{a0}: метрики {a1} не узнаны (ищутся показы или переходы в карточку, маршруты, "
            "звонки, клики на сайт). Заголовки: {a2}",
            a0=path, a1=maps.title(service), a2=heads))
    dates = sorted(got["dates"])
    row = {"file": path, "provider": service["id"], "title": maps.title(service),
           "product": service["perf"].get("product", ""),
           "first": dates[0] if dates else "", "last": dates[-1] if dates else "",
           "days": len(dates), "metrics": {k: _int(v) for k, v in got["totals"].items()},
           "views_search": None,
           "confirmed": bool(service["perf"].get("confirmed")),
           "source": service["perf"].get("source", ""),
           "checked": service["perf"].get("date", "")}
    for metric, key in TARGET.items():
        value = got["totals"].get(metric)
        row[key] = None if value is None else _int(value)
    return row


def _int(value):
    return int(value) if float(value) == int(value) else round(value, 1)


def gbp_row(perf: dict) -> dict:
    """Строка `maps --gbp-performance` в общем виде таблицы по провайдерам."""
    return dict(perf, provider="google-maps", title="Google Business Profile",
                confirmed=True)


def render(rows: list) -> list:
    """Таблица по картам: Google рядом с выгрузками кабинетов, столбцы — как у --gbp-performance."""
    from . import maps
    lines = []
    heads = [tr(label) for _key, label, _names in maps.PERF_COLUMNS]
    lines.append("  " + f"{'':<24}" + tr("период") + " " * 18
                 + "  ".join(f"{h:>15}" for h in heads))
    for row in rows:
        span = f"{row['first']}…{row['last']}" if row["first"] else "—"
        cells = "  ".join(f"{('—' if row[k] is None else row[k]):>15}"
                          for k, _l, _n in maps.PERF_COLUMNS)
        lines.append(f"  {row['title'][:23]:<24}{span:<24}{cells}  "
                     f"{os.path.basename(row['file'])}")
    if any(r["provider"] == "google-maps" for r in rows):
        lines.append(tr("  Показы — уникальные пользователи за день (так считает API); звонки — "
                        "нажатия кнопки, а не состоявшиеся разговоры."))
    others = [r for r in rows if r["provider"] != "google-maps"]
    if others:
        lines.append(tr("  «Показы в Картах» у каждой карты свои: у Яндекса — переходы в "
                        "профиль, у Apple — просмотры карточки, у 2ГИС — просмотры карточки. "
                        "Сравнивай динамику одной карты, а не карты между собой."))
    for row in others:
        if not row["confirmed"]:
            lines.append(tr("  {a0}: столбцы выгрузки не описаны в справке ({a1}, проверено "
                            "{a2}) — метрики найдены по синонимам: {a3}. Сверь итог с "
                            "кабинетом.", a0=row["title"], a1=row["source"] or "—",
                            a2=row["checked"] or "—",
                            a3=", ".join(f"{k}={v}" for k, v in row["metrics"].items())))
    return lines
