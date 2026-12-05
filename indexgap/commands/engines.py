# -*- coding: utf-8 -*-
"""
`indexgap engines` как функция: покрытие индексов — зелёный, жёлтый, красный.

`run()` возвращает те же ключи, что печатает `engines --json`: `source`,
`date` и `projects` (по проекту на строку портфеля или один проект).
Сеть не нужна: читаются только файлы.
"""

from __future__ import annotations

import os

from ..core import SourceError
from ..messages import Sink, say, to
from ._common import (_config_data, _guess_robots, _serialize_issues, apply_project_defaults,
                      as_list)
from ._lazy import LazyModule
from ._result import Result, options

engines_map = LazyModule("engines_map", "engines_map", globals())
markets = LazyModule("markets", "markets", globals())
portfolio_mod = LazyModule("portfolio_mod", "portfolio", globals())


def run(*, config: str = "", portfolio: str = "", countries=None, site: str = "",
        robots: str = "", indexed=None, doctor=None, logs=None, visits=None, cite=None,
        strict: bool = False, on_message: Sink = None) -> Result:
    """
    Покрытие индексов — то же, что `indexgap engines --json`.

    Повторяемые входы (`indexed`, `doctor`, `logs`, `visits`, `cite`,
    `countries`) — строка или список. `portfolio` — JSON портфеля: по
    проекту в `projects`. `exit_code` — 1 при `strict` и красных индексах.
    """
    countries, indexed, doctor, logs = (as_list(countries), as_list(indexed),
                                        as_list(doctor), as_list(logs))
    visits, cite = as_list(visits), as_list(cite)
    with to(on_message):
        args = options(run, locals(), root=None)
        results = _portfolio(args) if args.portfolio else [_single(args)]
        red = sum(r["counts"]["red"] for r in results if not r.get("error"))
        data = {"source": engines_map.data().get("source"),
                "date": engines_map.data().get("date"),
                "projects": [{k: v for k, v in r.items() if k != "issues"}
                             | {"issues": _serialize_issues(r.get("issues") or [])}
                             for r in results]}
        return Result(data, exit_code=1 if (args.strict and red) else 0,
                      context={"options": args, "results": results})


def _single(args) -> dict:
    path = apply_project_defaults(args)
    value = args.countries or None
    if value is None and path:
        value = _config_data(path).get("markets")
    codes, bad = markets.parse(value)
    if bad:
        say(f"  ! {markets.unknown_note(bad)}")
    robots = args.robots or (_guess_robots(args) if args.root and os.path.isdir(args.root) else "")
    ev = engines_map.evidence(indexed=args.indexed, doctor=args.doctor, logs=args.logs,
                              visits=args.visits, cite=args.cite, robots=robots,
                              site=args.site or "")
    result = engines_map.coverage(codes, ev)
    result["robots"] = robots
    result["name"] = args.site or ""
    return result


def _portfolio(args) -> list:
    specs = portfolio_mod.read_portfolio(args.portfolio)
    results = []
    for spec in specs:
        try:
            result = portfolio_mod.engines_coverage(spec)
        except SourceError as exc:
            results.append({"name": spec["name"], "error": str(exc)})
            continue
        result["name"] = spec["name"]
        results.append(result)
    return results
