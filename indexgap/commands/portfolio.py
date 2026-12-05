# -*- coding: utf-8 -*-
"""
`indexgap portfolio` как функция: один прогон по нескольким проектам.

`run()` возвращает данные — те же ключи, что `portfolio` пишет в JSON
рядом со сводным HTML-отчётом (`projects`, `patterns`, `unique`). Отчёты
отдельных проектов пишутся, только если их просили: поле `out` проекта в
JSON портфеля или каталог `reports`. Сводную пару HTML + JSON пишет
`save()` — её зовут командная строка (`--out`) и
`indexgap.api.portfolio(out=…)`.
"""

from __future__ import annotations

import os

from ..core import SourceError
from ..i18n import tr
from ..messages import Sink, say, to
from ._common import _check_report_pair, _write_json, report_pair, stamp
from ._lazy import LazyModule
from ._result import Result, options

engines_map = LazyModule("engines_map", "engines_map", globals())
portfolio_mod = LazyModule("portfolio_mod", "portfolio", globals())
report = LazyModule("report", "report", globals())


def run(portfolio: str, *, reports: str = "", strict: bool = False,
        on_message: Sink = None) -> Result:
    """
    Портфель проектов — то же, что `indexgap portfolio portfolio.json`.

    `reports` — каталог для отчётов по каждому проекту. `exit_code` — 2,
    если не проверен ни один проект; 1 при `strict` и непроверенных
    проектах или критичных находках; иначе 0.
    """
    portfolio = os.fspath(portfolio)
    reports = os.fspath(reports or "")
    with to(on_message):
        return _run(options(run, locals()))


def _run(args) -> Result:
    specs = portfolio_mod.read_portfolio(args.portfolio)
    say(tr("Проектов в портфеле: {a0}", a0=len(specs)))
    results = []
    # Файлы отчётов проектов проверяются до работы, как --out у `check`: путь
    # из JSON портфеля затирал чужой файл, а «beta/x» и «beta x» давали одно
    # имя в --reports, и второй отчёт молча заменял первый.
    taken = {}

    def key_of(out):
        return os.path.normcase(os.path.abspath(report_pair(out)[0]))

    for spec in specs:
        if not spec.get("out") and args.reports:
            stem, n = portfolio_mod.report_name(spec["name"]), 1
            path = os.path.join(args.reports, stem + ".html")
            while key_of(path).lower() in {k.lower() for k in taken}:
                n += 1
                path = os.path.join(args.reports, f"{stem}-{n}.html")
            spec["out"] = path
        if spec.get("out"):
            key = key_of(spec["out"])
            if key in taken:
                raise SourceError(tr("{a0}: один файл отчёта у двух проектов — «{a1}» и «{a2}»",
                                     a0=spec["out"], a1=taken[key], a2=spec["name"]))
            taken[key] = spec["name"]
            _check_report_pair(spec["out"])
    for spec in specs:
        result = portfolio_mod.run_one(spec)
        results.append(result)
        if result["error"]:
            say(f"  ✗ {spec['name']}: {result['error'].splitlines()[0]}")
            continue
        counts = result["counts"]
        line = tr("  · {a0:<20} {a1:>6} стр.  критично {a2:>4}  внимание {a3:>4}  [{a4}]",
                  a0=spec['name'], a1=result['pages'], a2=counts.get('critical', 0),
                  a3=counts.get('warning', 0), a4=result['profile'])
        if result.get("indexes"):
            line += tr("  индексы {a0}", a0=engines_map.summary_cell(result["indexes"]))
        say(line)

    patterns = portfolio_mod.common_patterns(results)
    uniques = portfolio_mod.unique_findings(results)
    data = stamp({
        # Название профиля хранится русским ключом словаря, как и в HTML.
        "projects": [{k: (tr(v) if k == "profile_title" and v else v)
                      for k, v in r.items() if k != "issues"} for r in results],
        "patterns": patterns,
        "unique": uniques,
    })
    failed = [r for r in results if r["error"]]
    total_critical = sum((r.get("counts") or {}).get("critical", 0) for r in results)
    # Ни один проект не проверен — это ошибка, а не «всё хорошо», и без --strict.
    if results and len(failed) == len(results):
        code = 2
    else:
        code = 1 if (args.strict and (failed or total_critical)) else 0
    return Result(data, exit_code=code, context={
        "options": args, "results": results, "patterns": patterns, "uniques": uniques,
        "failed": failed})


def save(result: Result, out: str = "indexgap-portfolio.html") -> tuple:
    """
    Сводный HTML-отчёт и данные рядом с ним — то, что пишет `portfolio --out`.
    Возвращает пути (html, json).
    """
    ctx = result.context
    path = report.build_portfolio(ctx["results"], ctx["patterns"], ctx["uniques"],
                                  out_path=report_pair(out)[0])
    json_path = report_pair(out)[1]
    _write_json(json_path, dict(result))
    return path, json_path
