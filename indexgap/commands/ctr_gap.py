# -*- coding: utf-8 -*-
"""
`indexgap ctr-gap` как функция: CTR ниже кривой самого сайта.

`run()` читает выгрузки показов (Search Console, Ahrefs) и возвращает те же
ключи, что `ctr-gap --out` пишет в JSON (`curve`, `targets`, `issues`,
`curve_ref`, `compare`, `demand_without_page`, `positions`, …). Сеть не
нужна. Файлов не пишет: JSON — `save()`, `ctr_targets.csv` —
`save_targets()`.
"""

from __future__ import annotations

import datetime
import os

from ..core import SourceError
from ..i18n import tr
from ..messages import Sink, to
from ._common import (_load, _serialize_issues, _write_json, apply_project_defaults, as_list,
                      stamp)
from ._lazy import LazyModule
from ._result import Result, options

ctr_gap = LazyModule("ctr_gap", "ctr_gap", globals())
gsc = LazyModule("gsc", "gsc", globals())
pagetypes = LazyModule("pagetypes", "pagetypes", globals())


def run(exports, *, dir: str = "", site: str = "", config: str = "", serp=None,
        min_impressions: int = None, min_rows: int = None, compare: str = "",
        window: int = None, positions=None, on_message: Sink = None) -> Result:
    """
    CTR ниже кривой сайта — то же, что `indexgap ctr-gap`.

    `exports` — путь или список выгрузок показов; `dir` и `site` — сборка,
    откуда берутся текущие title и description (по умолчанию из
    indexgap.json); `serp` — выгрузки выдачи с AI Overview; `compare` —
    дата вида 2026-11-03 для сравнения двух окон по `window` дней;
    `positions` — выгрузки трекера позиций. Пороги по умолчанию — как у
    флагов команды.
    """
    exports, serp, positions = as_list(exports), as_list(serp), as_list(positions)
    dir = os.fspath(dir or "")
    if min_impressions is None:
        min_impressions = ctr_gap.MIN_IMPRESSIONS
    if min_rows is None:
        min_rows = ctr_gap.MIN_ROWS
    if window is None:
        window = ctr_gap.WINDOW
    with to(on_message):
        return _run(options(run, locals()))


def compare_date(value: str):
    """Дата `--compare` (или None без неё); не дата — SourceError."""
    if not value:
        return None
    try:
        return datetime.date.fromisoformat(value.strip())
    except ValueError:
        raise SourceError(tr("--compare {a0}: нужна дата вида 2026-11-03.", a0=value))


def _run(args) -> Result:
    when = compare_date(args.compare)
    loaded = gsc.load(args.exports)
    if args.serp:
        extra = gsc.load(args.serp)
        for key, value in extra["serp"].items():
            loaded["serp"][key] = loaded["serp"].get(key, False) or value
        loaded["tables"] += extra["tables"]
        loaded["notes"] += extra["notes"]
    comparison = ctr_gap.compare(loaded["records"], when, args.window) if when else None

    # Текущие title и description — из сборки, как у остальных команд:
    # --dir и --site или indexgap.json.
    args.root = args.dir or None
    apply_project_defaults(args)
    pages = {}
    if args.root and os.path.isdir(args.root):
        pages = {p.key: p for p in _load(args)}
    elif args.dir:
        raise SourceError(tr("Каталога {a0} нет. Проверь путь.", a0=args.dir))
    result = ctr_gap.analyse(loaded, min_impressions=args.min_impressions,
                             min_rows=args.min_rows, pages=pages, site=args.site or "")
    demand = None
    if pages:
        # Спрос без страницы: намерения запросов против типов страниц сборки.
        demand = pagetypes.demand_without_page(loaded["records"], list(pages.values()),
                                               site=args.site or "")
    position_gap = tracked = None
    if args.positions:
        from .. import trackers
        tracked = trackers.load(args.positions)
        queries = {gsc.norm_query(r["query"]) for r in loaded["records"] if r["query"]}
        position_gap = trackers.gap(tracked["rows"], pages=pages or None,
                                    site=args.site or "", queries=queries or None)
    context = {"options": args, "loaded": loaded, "analysis": result, "comparison": comparison,
               "demand": demand, "tracked": tracked, "position_gap": position_gap,
               "pages": pages}
    if position_gap is not None:
        position_gap = {"files": tracked["files"], **position_gap,
                        "markets": trackers.gap_by_market(tracked["markets"])}
    data = stamp({"curve": result["levels"], "targets": result["targets"],
            "issues": _serialize_issues(result["issues"]),
            "curve_ref": result["curve_ref"], "compare": comparison,
            "demand_without_page": demand, "positions": position_gap,
            "min_impressions": result["min_impressions"], "min_rows": result["min_rows"],
            "lost_clicks_note": "model: impressions * (bucket median CTR - CTR)"})
    return Result(data, context=context)


def save(result: Result, path: str) -> str:
    """
    Данные в JSON — то, что пишет `ctr-gap --out`. Запросы из Search
    Console — данные владельца сайта: чужой файл не затирается, запись
    атомарная.
    """
    _write_json(path, dict(result))
    return path


def save_targets(result: Result, path: str) -> str:
    """Цели для правки сниппетов — `ctr_targets.csv` (`ctr-gap --targets`)."""
    ctr_gap.write_targets(result["targets"], path)
    return path
