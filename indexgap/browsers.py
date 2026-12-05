# -*- coding: utf-8 -*-
"""
Обычные браузеры как источник трафика: какой поисковик у посетителя под рукой.

У каждого браузера свой поисковик по умолчанию (часто разный по странам) и
свои поверхности поиска: подсказки адресной строки, Safari Suggestions,
Siri и Spotlight, ленты новой вкладки. От них зависит, в каком индексе люди
ищут сайт на самом деле: посетители на Яндекс Браузере ищут в Яндексе, на
Edge — в Bing, на Whale — в Naver, хотя «все сидят в Google».

Встроенные браузеры приложений (Instagram, Facebook, WeChat, TikTok, LINE,
Telegram) поиска не имеют вовсе, а реферер у них часто пустой: такой визит в
аналитике становится «прямым заходом».

Справочник — `data/browsers.json`: у каждой записи источники и `checked`.
Порядок записей в нём — порядок проверки User-Agent: сначала приложения,
потом браузеры со своим токеном поверх UA Chrome/Safari, общие WebView, и
только в конце Chrome, Firefox и Safari. Brave, Vivaldi, Arc и другие,
которые прячутся под Chrome, по UA не отличить — и сводка это говорит.
"""

from __future__ import annotations

import re
from collections import Counter
from functools import lru_cache

from . import refdata
from .i18n import tr

DATA_FILE = "browsers.json"

GROUPS = ("major", "legacy", "open-source", "regional", "in-app")
STATUSES = ("active", "maintenance", "retired")
ENGINES = ("Blink", "Gecko", "WebKit", "Trident", "other")

# Страны EEA: для них подходит строка `"regions": ["EEA"]` (экран выбора по DMA).
EEA = frozenset("AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI "
                "ES SE IS LI NO".split())

# Доля визитов, начиная с которой не-Google поисковик стоит назвать.
NOTABLE_SHARE = 0.05


def data() -> dict:
    """Справочник браузеров (`browsers.json`)."""
    return refdata.load(DATA_FILE)


def entries(ref: dict = None) -> list:
    """Записи справочника в порядке проверки User-Agent."""
    ref = ref or data()
    return [e for e in ref.get("browsers") or () if isinstance(e, dict)]


def by_id(ref: dict = None) -> dict:
    return {e["id"]: e for e in entries(ref)}


@lru_cache(maxsize=1)
def _patterns() -> tuple:
    out = []
    for entry in entries():
        pattern = (entry.get("ua") or {}).get("pattern")
        if pattern:
            out.append((entry["id"], re.compile(pattern)))
    return tuple(out)


@lru_cache(maxsize=8192)
def classify(user_agent: str):
    """
    Id браузера по User-Agent или None. Первое совпадение сверху вниз:
    Instagram раньше Facebook, WeChat раньше QQ Browser, Edge и Opera раньше
    Chrome, Safari — последним. Кэш: в логе одни и те же UA повторяются.
    """
    if not user_agent:
        return None
    for browser_id, regex in _patterns():
        if regex.search(user_agent):
            return browser_id
    return None


def default_search(browser_id: str, country: str = "") -> dict:
    """
    Строка `default_search` для браузера и страны: сначала точная страна,
    потом EEA, потом `WW`, иначе первая строка (Atom известен только в RU).
    Пустой словарь — поиска у браузера нет (встроенные браузеры приложений)
    или браузер неизвестен.
    """
    entry = by_id().get(browser_id) or {}
    rows = [r for r in entry.get("default_search") or () if isinstance(r, dict)]
    country = (country or "").upper()
    for wanted in ([country] if country else []) + (["EEA"] if country in EEA else []) + ["WW"]:
        for row in rows:
            if wanted in (row.get("regions") or ()):
                return row
    return rows[0] if rows else {}


def default_index(browser_id: str, country: str = "") -> str:
    """
    Индекс, в который уходит поиск из браузера: id из engines_map.json, иначе
    будущий id (`pending_index`), иначе пустая строка.
    """
    row = default_search(browser_id, country)
    return row.get("index") or row.get("pending_index") or ""


def summary(counts: Counter, country: str = "", limit: int = 10) -> dict:
    """
    Сводка браузеров людей из `{id браузера: визиты}` (`read_logs`; пустой id —
    браузер не узнан).
    `country` — страна сайта, если она одна: от неё зависит поисковик по умолчанию.
    """
    ref = by_id()
    total = sum(counts.values())
    if not total:
        return {"total": 0, "browsers": [], "in_app": {"visits": 0, "share": 0.0, "apps": []},
                "unknown": 0, "default_indexes": [], "country": country or None}

    def share(n):
        return round(n / total, 4)

    rows = []
    for browser_id, visits in counts.most_common():
        if not browser_id:
            continue
        entry = ref.get(browser_id) or {}
        rows.append({"id": browser_id, "name": entry.get("name", browser_id),
                     "group": entry.get("group", ""), "visits": visits, "share": share(visits)})
    in_app = [r for r in rows if r["group"] == "in-app"]
    indexes = Counter()
    for browser_id, visits in counts.items():
        if not browser_id or (ref.get(browser_id) or {}).get("group") == "in-app":
            continue
        indexes[default_index(browser_id, country) or "unknown"] += visits
    known = sum(n for i, n in indexes.items() if i != "unknown")
    return {"total": total, "browsers": rows[:limit],
            "in_app": {"visits": sum(r["visits"] for r in in_app),
                       "share": share(sum(r["visits"] for r in in_app)),
                       "apps": [r["id"] for r in in_app]},
            "unknown": counts.get("", 0),
            "default_indexes": [{"index": i, "visits": n,
                                 "share": round(n / known, 4) if known and i != "unknown" else None}
                                for i, n in indexes.most_common()],
            "country": country or None}


def _index_title(index: str) -> str:
    from . import engines_map
    if index in engines_map.data()["indexes"]:
        return engines_map.index_info(index)["title"]
    return index


def lines(result: dict, limit: int = 6) -> list:
    """Блок «Браузеры посетителей» для консоли doctor --logs: несколько строк."""
    if not result or not result.get("total"):
        return []
    out = ["", tr("Браузеры посетителей (люди, запросы страниц): {a0}", a0=result["total"])]
    top = ", ".join(f"{r['name']} {r['share']:.0%}" for r in result["browsers"][:limit])
    out.append(f"  {top}")
    in_app = result["in_app"]
    if in_app["visits"]:
        out.append(tr("  Встроенные браузеры приложений: {a0} — поиска в них нет, реферер "
                      "часто пустой, в аналитике это «прямые» заходы",
                      a0=f"{in_app['share']:.0%}"))
    shares = [r for r in result["default_indexes"] if r["share"] is not None]
    other = [r for r in shares if r["index"] != "google" and r["share"] >= NOTABLE_SHARE]
    if other:
        out.append(tr("  Поиск по умолчанию в браузерах посетителей: {a0}",
                      a0=", ".join(f"{_index_title(r['index'])} {r['share']:.0%}"
                                   for r in shares if r["share"] >= NOTABLE_SHARE)))
    return out
