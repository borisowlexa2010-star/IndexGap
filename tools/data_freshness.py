#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Сколько лет справочным данным пакета.

Каждый `indexgap/data/*.json` несёт `source` и `date`, а отдельные записи —
свои даты (`date` у страны в markets.json, `checked` у площадки в
listings.json). Инструмент печатает возраст каждого файла и каждой датированной
записи, отмечает то, что старше порога (90 дней по умолчанию), и называет
страницы из `tools/vendor_watch.json`, которые обновили бы эти данные.

Дата «2026-09» считается последним днём месяца: месяц — это период, и данные
за сентябрь не старше 30 сентября. Диапазон «2026-06…2026-09» берётся по
самой ранней дате: свежесть набора определяет его самая старая часть. Дату,
которую не удалось прочитать, инструмент называет, а не пропускает.

Запуск:
    python3 tools/data_freshness.py
    python3 tools/data_freshness.py --max-age 60 --json
    python3 tools/data_freshness.py --strict     # код 1, если есть устаревшее
"""

from __future__ import annotations

import argparse
import calendar
import datetime
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "indexgap" / "data"
WATCH = ROOT / "tools" / "vendor_watch.json"

# Ключи свежести. `since` сюда не входит: это дата начала события
# («с 2026-10-18 Direct отвечает 509»), а не дата проверки.
DATE_KEYS = ("date", "checked", "as_of", "updated", "verified")
_LABEL_KEYS = ("id", "name", "host", "domain", "engine", "key")
_PART = re.compile(r"(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?")


def parse_date(value) -> datetime.date | None:
    """«2026-12-04», «2026-12», «2026», «2026-06…2026-09» → дата или None."""
    if not isinstance(value, str):
        return None
    found = []
    for year, month, day in _PART.findall(value):
        try:
            y = int(year)
            if day:
                found.append(datetime.date(y, int(month), int(day)))
            elif month:
                m = int(month)
                found.append(datetime.date(y, m, calendar.monthrange(y, m)[1]))
            else:
                found.append(datetime.date(y, 12, 31))
        except ValueError:
            return None
    return min(found) if found else None


def age(today: datetime.date, when: datetime.date) -> int:
    """Дней с даты. Текущий месяц («2026-12» в начале декабря) — ноль, а не
    отрицательный возраст."""
    return max(0, (today - when).days)


def _label(node: dict, fallback: str) -> str:
    for key in _LABEL_KEYS:
        value = node.get(key)
        if isinstance(value, str):
            return value
    return fallback


def dated_items(data, path: str = "") -> list[tuple[str, str, str]]:
    """Все даты свежести ниже верхнего уровня → [(путь, ключ, значение)]."""
    found = []
    if isinstance(data, dict):
        for key, value in data.items():
            sub = f"{path}.{key}" if path else key
            if path and key in DATE_KEYS and isinstance(value, str):
                found.append((path, key, value))
            elif isinstance(value, (dict, list)):
                found.extend(dated_items(value, sub))
    elif isinstance(data, list):
        for i, value in enumerate(data):
            if isinstance(value, dict):
                sub = f"{path}[{_label(value, str(i))}]"
            else:
                sub = f"{path}[{i}]"
            found.extend(dated_items(value, sub))
    return found


def watchers(watch_sources: list[dict]) -> dict[str, list[str]]:
    """`indexgap/data/x.json` → id страниц, которые его обновляют."""
    result: dict[str, list[str]] = {}
    for entry in watch_sources:
        for target in entry.get("affects") or []:
            if target.startswith("indexgap/data/"):
                result.setdefault(target, []).append(entry["id"])
    return result


def check_file(path: Path, today: datetime.date, max_age: int,
               watch_map: dict[str, list[str]]) -> dict:
    rel = f"indexgap/data/{path.name}"
    res = {"file": rel, "date": None, "age_days": None, "stale": False,
           "problems": [], "items": [], "watch": watch_map.get(rel, [])}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        res["problems"].append(f"не читается: {exc}")
        return res
    if not isinstance(data, dict):
        res["problems"].append("верхний уровень — не объект, нет source/date")
        return res
    if not data.get("source"):
        res["problems"].append("нет поля source")
    raw = data.get("date")
    res["date"] = raw
    when = parse_date(raw)
    if raw is None:
        res["problems"].append("нет поля date")
    elif when is None:
        res["problems"].append(f"дата не читается: {raw!r}")
    else:
        res["age_days"] = age(today, when)
        res["stale"] = res["age_days"] > max_age
    for where, key, value in dated_items(data):
        when = parse_date(value)
        item = {"path": where, "key": key, "date": value,
                "age_days": age(today, when) if when else None}
        item["stale"] = when is not None and item["age_days"] > max_age
        if when is None:
            item["problem"] = "дата не читается"
        if item["stale"] or when is None:
            res["items"].append(item)
    if not res["watch"]:
        res["problems"].append("ни одна страница в tools/vendor_watch.json его не обновляет")
    return res


def scan(data_dir: Path = DATA, *, today: datetime.date | None = None, max_age: int = 90,
         watch_sources: list[dict] | None = None) -> list[dict]:
    today = today or datetime.date.today()
    watch_map = watchers(watch_sources or [])
    return [check_file(p, today, max_age, watch_map) for p in sorted(Path(data_dir).glob("*.json"))]


def format_text(results: list[dict], max_age: int) -> str:
    out = [f"Справочные данные indexgap/data — порог {max_age} дн."]
    for res in results:
        age = f"{res['age_days']} дн." if res["age_days"] is not None else "?"
        flag = "УСТАРЕЛО" if res["stale"] else ("ок" if res["age_days"] is not None else "??")
        out.append(f"\n{flag:8} {res['file']}  date={res['date']}  возраст {age}")
        for item in res["items"]:
            if item.get("problem"):
                out.append(f"         запись {item['path']}: {item['key']}={item['date']!r} — {item['problem']}")
            else:
                out.append(f"         запись {item['path']}: {item['key']}={item['date']} "
                           f"({item['age_days']} дн.) — старше порога")
        for problem in res["problems"]:
            out.append(f"         {problem}")
        if (res["stale"] or res["items"]) and res["watch"]:
            out.append(f"         обновить по: {', '.join(res['watch'])}")
    stale = sum(1 for r in results if r["stale"] or any(i["stale"] for i in r["items"]))
    out.append(f"\nФайлов: {len(results)}, с устаревшими данными: {stale}.")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Возраст справочных данных indexgap/data.")
    ap.add_argument("--max-age", type=int, default=90, help="порог в днях (90)")
    ap.add_argument("--today", help="считать от этой даты (ГГГГ-ММ-ДД)")
    ap.add_argument("--data", default=str(DATA))
    ap.add_argument("--watch", default=str(WATCH))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--strict", action="store_true", help="код 1, если есть устаревшее")
    args = ap.parse_args(argv)
    today = datetime.date.fromisoformat(args.today) if args.today else None
    try:
        sources = json.loads(Path(args.watch).read_text(encoding="utf-8"))["sources"]
    except (OSError, ValueError, KeyError):
        sources = []
    results = scan(Path(args.data), today=today, max_age=args.max_age, watch_sources=sources)
    if args.json:
        print(json.dumps({"max_age_days": args.max_age, "files": results},
                         ensure_ascii=False, indent=1))
    else:
        print(format_text(results, args.max_age))
    stale = any(r["stale"] or any(i["stale"] for i in r["items"]) for r in results)
    return 1 if args.strict and stale else 0


if __name__ == "__main__":
    sys.exit(main())
