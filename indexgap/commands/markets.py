# -*- coding: utf-8 -*-
"""
`indexgap markets` как функция: какие поисковики и консоли нужны рынкам.

`run()` возвращает карту — те же ключи, что печатает `markets --json`
(`source`, `date`, `threshold`, `markets`, `consoles`, `surfaces` и
`wordstat` для рынков Яндекса).
"""

from __future__ import annotations

from ..messages import Sink, to
from ._common import _config_markets, as_list
from ._lazy import LazyModule
from ._result import Result, options

markets = LazyModule("markets", "markets", globals())
sources = LazyModule("sources", "sources", globals())


def run(countries=None, *, config: str = "", on_message: Sink = None) -> Result:
    """
    Карта рынков — то же, что `indexgap markets --json`.

    `countries` — коды стран или группы (ARAB, GCC): строка через запятую или
    список; по умолчанию — `"markets"` из indexgap.json. Рынков нет —
    `markets` и `consoles` пусты, а `exit_code` — 2, если были только
    нераспознанные коды (их список — в `Result.context["unknown"]`).
    """
    countries = as_list(countries)
    with to(on_message):
        args = options(run, locals(), root="", site="")
        value, path = (args.countries, "") if args.countries else _config_markets(args)
        codes, bad = markets.parse(value)
        context = {"codes": codes, "unknown": bad, "config": path}
        if not codes:
            return Result({"markets": [], "consoles": []}, exit_code=2 if bad else 0,
                          context=context)
        data = markets.data()
        rows = markets.consoles(codes)
        countries = [markets.country(c) for c in codes]
        result = {"source": data.get("source"), "date": data.get("date"),
                  "threshold": markets.threshold(), "markets": countries,
                  "consoles": rows, "surfaces": markets.surfaces(),
                  **({"wordstat": sources.wordstat()} if any(
                      e["index"] == "yandex" for c in countries
                      for e in c["engines"]) else {})}
        return Result(result, context=dict(context, data=data))
