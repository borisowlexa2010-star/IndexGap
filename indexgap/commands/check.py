# -*- coding: utf-8 -*-
"""
`indexgap check` как функция: все локальные проверки сборки.

`run()` возвращает данные отчёта — те же ключи, что `check` пишет в JSON
рядом с HTML-отчётом (схема `indexgap/schema/check.schema.json`) — и
файлов не пишет. HTML-отчёт и JSON рядом с ним пишет `save()` — её зовут
командная строка (`--out`), MCP-сервер и `indexgap.api.check(out=…)`.
"""

from __future__ import annotations

import os

from ..core import SourceError
from ..i18n import tr
from ..messages import Sink, say, to
from ._common import (AEO_CODES, CONTENT_CODES, FACT_CODES, FORMS_CODES, PAGETYPE_CODES,
                      _analyse, _collect_indexed, _duplicates_json, _given_files_exist,
                      _guess_robots, _serialize_issues, _sitemap_notes, _sitemaps,
                      _warn_undeclared, _write_json, as_list, baseline_coverage,
                      baseline_method, check_out_path, compare_baseline, load_baseline,
                      report_pair, stamp)
from ._lazy import LazyModule
from ._result import Result, options

checks = LazyModule("checks", "checks", globals())
doctor = LazyModule("doctor", "doctor", globals())
report = LazyModule("report", "report", globals())


def run(root: str = "", site: str = "", *, home: str = None, config: str = "",
        profile: str = "", sitemap=None, indexed=None, dataset: str = None,
        keyword: str = "keyword", robots: str = None, no_content: bool = False,
        no_aeo: bool = False, strict: bool = False, baseline: str = None,
        forms: bool = False, on_message: Sink = None) -> Result:
    """
    Все локальные проверки каталога сборки — то же, что `indexgap check`.

    Аргументы — флаги команды (`--no-aeo` → `no_aeo=True`); `sitemap` и
    `indexed` — путь или список путей. Сеть не нужна: sitemap по адресу
    читается, только если он передан адресом. Возвращает `Result` — словарь
    данных отчёта; `exit_code` — код возврата командной строки (1 только
    при `strict` и критичных находках). Ошибка входа — `SourceError`.
    """
    sitemap, indexed = as_list(sitemap), as_list(indexed)
    root = os.fspath(root or "")
    with to(on_message):
        return _run(options(run, locals()))


def _run(args) -> Result:
    _given_files_exist(args)
    # База читается до работы: тот же файл может быть и базой, и результатом.
    baseline = load_baseline(args.baseline) if args.baseline else None
    coverage_before = (baseline_coverage(args.baseline, baseline)
                       if baseline is not None else {})
    got = _analyse(args, show_stack=True)
    pages, analysis = got["pages"], got["analysis"]
    notes, content_result, aeo_result = got["notes"], got["content"], got["aeo"]
    # Замечания загрузки уже напечатаны, но в отчёт и JSON идут тоже.
    loaded = list(getattr(args, "_load_problems", None) or [])
    notes[:0] = loaded

    funnel_result = causes = cross = segments = None
    sitemap_urls = None
    rejected = {}
    by_engine, by_source, cited, impressions = _collect_indexed(args, rejected)
    if args.sitemap:
        sm = _sitemaps(args)
        if not sm["urls"] and sm["errors"]:
            # Как у doctor: sitemap просили сверить, а он не читается — это
            # ошибка входа, а не зелёная проверка с примечанием.
            raise SourceError(tr("sitemap не прочитан: {a0}", a0=sm["errors"][0]))
        notes += _sitemap_notes(args, sm)
        if sm["urls"]:
            sitemap_urls = sm["urls"]
            analysis["issues"] = checks.sort_issues(
                checks.closed_against_sitemap(analysis["issues"], notes, pages, sitemap_urls,
                                              complete=not sm["errors"]))
            got["template_notes"] = checks.template_wide(analysis["issues"], len(pages),
                                                         pages=pages)
            got["templates"] = checks.template_risk(analysis["issues"], pages)
        else:
            say(tr("    Сверка с sitemap пропущена — это не значит, что страниц в нём нет."))
        _warn_undeclared(args.robots or _guess_robots(args), args.sitemap, args.root, args.site)
    if sitemap_urls is not None or by_engine or by_source or cited or rejected:
        funnel_result = doctor.funnel(pages, sitemap_urls, None,
                                      by_engine=by_engine, by_source=by_source,
                                      cited=cited, impressions=impressions,
                                      robots_blocked=analysis.get("robots_blocked"),
                                      rejected=rejected)
        causes = doctor.explain(funnel_result, analysis)
        cross = doctor.cross_engine(funnel_result, pages)
        segments = doctor.segments(funnel_result, pages)

    notes += got["template_notes"]
    listed_stubs = checks.stubs_in_sitemap(pages, sitemap_urls)
    if listed_stubs:
        notes.append(tr(
            "в sitemap стоят заглушки-редиректы ({a0}): {a1}. Поисковик отметит их как "
            "страницы с переадресацией — в sitemap нужен адрес, куда они ведут.",
            a0=len(listed_stubs), a1=", ".join(listed_stubs[:5])
            + (tr(" и ещё {a0}", a0=len(listed_stubs) - 5) if len(listed_stubs) > 5 else "")))

    # Покрытие сверки — и в HTML: человек читает отчёт, а не консоль.
    coverage_notes = []
    if content_result and (content_result["matched"] or content_result["unmatched"]):
        coverage_notes.append(tr("Сверено с датасетом: {a0} из {a1}",
                                 a0=content_result['matched_rows'], a1=len(pages)))
        orphan_rows = content_result.get("rows_without_page") or []
        if orphan_rows:
            coverage_notes.append(tr("  строк датасета без страницы: {a0} — например: {a1}",
                                     a0=len(orphan_rows), a1=", ".join(orphan_rows[:10])).strip())
    coverage = {"facts": bool(content_result and content_result.get("facts_checked")),
                "aeo": aeo_result is not None, "content": content_result is not None,
                "forms": bool(getattr(args, "forms", False)),
                "pagetypes": bool(got["project"].get("_page_types"))}
    diff = None
    if baseline is not None:
        facts_off = bool(coverage_before.get("facts") and not coverage["facts"])
        unchecked, off = set(FACT_CODES if facts_off else ()), []
        # Проверка выключена в этом прогоне, а в базе шла (или база старая и
        # не записала, что шло): её находки не проверены, а не исправлены.
        for name, codes in (("aeo", AEO_CODES), ("content", CONTENT_CODES),
                            ("forms", FORMS_CODES), ("pagetypes", PAGETYPE_CODES)):
            if coverage_before.get(name, True) and not coverage[name]:
                unchecked |= codes
                off.append(name)
        diff = compare_baseline(analysis["issues"], baseline,
                                accepted=analysis.get("accepted"), unchecked=unchecked)
        if facts_off and got["project"].get("_skip_facts"):
            # Датасет передан, сверку выключил профиль или флаг: «передай тот
            # же --dataset» тут — неверный совет.
            facts_off = got["project"].get("_profile") or True
        elif facts_off and args.no_content:
            facts_off = "--no-content"
        diff["facts_off"] = facts_off
        diff["checks_off"] = off
        method_before, method_now = baseline_method(args.baseline), analysis.get("duplicate_method")
        diff["duplicate_method_changed"] = ([method_before, method_now]
                                            if method_before and method_now
                                            and method_before != method_now else None)
    data = stamp({
        "site": args.site,
        "pages": len(pages),
        "notes": notes,
        "issues": _serialize_issues(analysis["issues"]),
        "accepted": _serialize_issues(analysis.get("accepted") or []),
        # Какие проверки шли: следующий --baseline отличит выключенную
        # проверку от исправленных находок.
        "coverage": coverage,
        "orphans": analysis["graph"]["orphans"],
        "unreachable": analysis["graph"]["unreachable"],
        **_duplicates_json(analysis),
        "duplicate_method": analysis.get("duplicate_method"),
        "duplicate_method_label": analysis.get("duplicate_method_label"),
        "duplicates_sampled": bool(analysis.get("duplicates_sampled")),
        "unique_share": analysis["unique_share"],
        "funnel": funnel_result,
        "causes": causes,
        "cross_engine": cross,
        "segments": segments,
        "repeated_skeletons": (content_result or {}).get("repeated_skeletons"),
        "unmatched": (content_result or {}).get("unmatched"),
        "rows_without_page": (content_result or {}).get("rows_without_page"),
        "robots": (aeo_result or {}).get("robots"),
        "templates": got["templates"],
        "stack": got["stack"],
        **({"page_types": analysis["page_types"]} if analysis.get("page_types") else {}),
        **({"baseline": dict(path=args.baseline, **diff)} if baseline is not None else {}),
    })
    crit = sum(1 for i in analysis["issues"] if i[0] == "critical")
    if diff is not None:
        # С базой сборку валят только новые критичные находки: старые — долг.
        crit = sum(1 for i in diff["new"] if i["level"] == "critical")
    return Result(data, exit_code=1 if (crit and args.strict) else 0, context={
        "options": args, "analysis": analysis, "funnel": funnel_result, "causes": causes,
        "cross": cross, "segments": segments, "notes": notes, "loaded": loaded,
        "coverage_notes": coverage_notes, "templates": got["templates"],
        "stack": got["stack"], "diff": diff})


def save(result: Result, out: str = "indexgap-check.html") -> tuple:
    """
    HTML-отчёт и данные рядом с ним — то, что пишет `check --out`.

    `out` — имя отчёта (`.html`) или данных (`.json`), второй файл ложится
    рядом. Чужой файл не перезаписывается (SourceError). Возвращает пути
    (html, json).
    """
    ctx = result.context
    opts = ctx["options"]
    html_path = report.build(ctx["analysis"], ctx["funnel"], ctx["causes"],
                             out_path=check_out_path(report_pair(out)[0]), site=opts.site,
                             cross=ctx["cross"], notes=ctx["coverage_notes"] + ctx["notes"],
                             title=tr("Проверка перед публикацией"),
                             templates=ctx["templates"], segments=ctx["segments"])
    json_path = report_pair(out)[1]
    _write_json(json_path, dict(result))
    return html_path, json_path
