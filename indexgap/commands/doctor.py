# -*- coding: utf-8 -*-
"""
`indexgap doctor` как функция: воронка «сгенерировано → sitemap → индекс».

`run()` возвращает данные разбора — те же ключи, что `doctor` пишет в JSON
рядом с HTML-отчётом (схема `indexgap/schema/doctor.schema.json`). Сами
файлы отчёта пишет `save()` (командная строка, MCP, `api.doctor(out=…)`). В сеть функция ходит только по явным
аргументам: `live`, `probe_bots`, `probe_robots`, `verify_bots` (или
`online=True` — все чтения сразу) и `send` — отправка в Baidu с `market="CN"`.
"""

from __future__ import annotations

import os
from collections import Counter
from urllib.parse import urlsplit

from ..core import SourceError
from ..i18n import tr
from ..messages import Sink, say, to
from ._common import (_collect_indexed, _default_sitemap, _given_files_exist, _guess_robots,
                      _home_url, _load, _note_stack_fix, _print_stack, _serialize_issues,
                      _sitemap_hreflang, _sitemap_notes, _sitemaps, _warn_undeclared,
                      _write_json, apply_project_defaults, as_list, check_out_path,
                      report_pair, stamp)
from ._lazy import LazyModule
from ._result import Result, options

aeo = LazyModule("aeo", "aeo", globals())
ai_languages = LazyModule("ai_languages", "ai_languages", globals())
google_ai = LazyModule("google_ai", "google_ai", globals())
browsers = LazyModule("browsers", "browsers", globals())
checks = LazyModule("checks", "checks", globals())
china = LazyModule("china", "china", globals())
cite = LazyModule("cite", "cite", globals())
crawlers = LazyModule("crawlers", "crawlers", globals())
doctor = LazyModule("doctor", "doctor", globals())
history = LazyModule("history", "history", globals())
indexnow = LazyModule("indexnow", "indexnow", globals())
keystore = LazyModule("keystore", "keys", globals())
markets = LazyModule("markets", "markets", globals())
report = LazyModule("report", "report", globals())
settings = LazyModule("settings", "settings", globals())
sources = LazyModule("sources", "sources", globals())
stacks = LazyModule("stacks", "stacks", globals())

# Чтения из сети, которые включает `online=True` (как флаг `--online`).
ONLINE = ("live", "probe_bots", "probe_robots", "verify_bots")


def run(root: str = "", site: str = "", *, home: str = None, config: str = "",
        profile: str = "", sitemap=None, live: bool = False, indexed=None, logs=None,
        baseline: str = "", history: str = "", probe_bots: bool = False,
        probe_robots: bool = False, verify_bots: bool = False, online: bool = False,
        cite=None, market=None, send: bool = False, on_message: Sink = None) -> Result:
    """
    Разбор потерь — то же, что `indexgap doctor`.

    Нужен хотя бы один источник: `sitemap` (без него — sitemap.xml сборки),
    `indexed`, `logs`, `probe_bots` или рынок CN. Повторяемые флаги
    (`sitemap`, `indexed`, `logs`, `cite`, `market`) — строка или список.
    `history` — папка истории: прогон сохраняется туда, рядом рисуется
    trend.html. Возвращает `Result` с данными отчёта; `exit_code` — 1, если
    отправка в Baidu не принята целиком.
    """
    if online:
        live = probe_bots = probe_robots = verify_bots = True
    sitemap, indexed, logs = as_list(sitemap), as_list(indexed), as_list(logs)
    cite, market = as_list(cite), as_list(market)
    root = os.fspath(root or "")
    with to(on_message):
        return _run(options(run, locals()))


def _run(args) -> Result:
    _given_files_exist(args)
    # База читается до работы: тот же файл может быть и базой, и результатом.
    previous = doctor.load_run(args.baseline) if getattr(args, "baseline", "") else None
    history_dir = getattr(args, "history", "") or ""
    # Файл вместо папки истории раньше обнаруживался после записи отчёта:
    # код 2 при готовых файлах на диске.
    if history_dir and os.path.exists(history_dir) and not os.path.isdir(history_dir):
        raise SourceError(tr("--history {a0} — это файл, а нужна папка истории.",
                             a0=history_dir))
    if history_dir and history.foreign_trend(history_dir):
        raise SourceError(tr("{a0} уже существует и это не график пакета.\n    Перезаписывать "
                             "чужой файл я не буду — укажи другую папку --history.",
                             a0=history.foreign_trend(history_dir)))
    baseline_label = args.baseline if getattr(args, "baseline", "") else ""
    if previous is None and history_dir:
        previous = history.latest(history_dir)
        baseline_label = (previous or {}).get("_path", "")
    config_path = apply_project_defaults(args)
    _default_sitemap(args)
    pages = _load(args)
    _sitemap_hreflang(args, pages)
    project = settings.resolve(args.root, pages, explicit=args.config or config_path)
    cn = _china_market(args, project)
    stack = stacks.detect(args.root, pages, project.get("checks"))
    _print_stack(stack)
    # Та же достижимость, что у check: ссылки закрытых в robots.txt страниц
    # поисковик не читает.
    robots_path = getattr(args, "robots", None) or _guess_robots(args)
    blocked, robots = set(), None
    if robots_path and not (urlsplit(args.site or "").path.strip("/")
                            and not getattr(args, "robots", None)):
        robots = aeo.read_robots(robots_path)
        blocked = aeo.blocked_urls(pages, robots)
    analysis = checks.run_all(pages, home_url=_home_url(args, pages),
                              cfg=project.get("checks"),
                              language=project.get("language", ""), blocked=blocked)
    analysis["robots_blocked"] = sorted(blocked)
    notes = list(analysis.get("notes") or [])
    _note_stack_fix(stack, analysis["issues"], notes)

    sitemap_urls = None
    if args.sitemap:
        sm = _sitemaps(args)
        if not sm["urls"] and sm["errors"]:
            raise SourceError(
                tr("sitemap не прочитан: {a0}\n    Пока он не читается, сверять не с чем — «потеряно всё» в такой ситуации было бы враньём.", a0=sm['errors'][0]))
        notes += _sitemap_notes(args, sm)
        sitemap_urls = sm["urls"]
        _warn_undeclared(_guess_robots(args), args.sitemap, args.root, args.site)
        # Бывшая заметка «у всех адресов один lastmod» — теперь находка: в JSON
        # и HTML она идёт с остальными, а в консоли печатается, как печаталась.
        faked = doctor.fake_lastmod(sm)
        analysis["issues"] = checks.sort_issues(analysis["issues"] + faked)
    rejected = {}
    by_engine, by_source, cited, impressions = _collect_indexed(args, rejected)
    cited = dict(cited or {})
    for path in getattr(args, "cite", None) or ():
        measured = cite.read_result(path)
        for name, counts in measured["cited"].items():
            merged = cited.setdefault(name, {})
            for url, n in counts.items():
                merged[url] = merged.get(url, 0) + n
            say(tr("Цитирование — {a0}: {a1} страниц(ы), {a2} прогонов с цитатой",
                   a0=sources.title_of(name), a1=sum(1 for n in counts.values() if n > 0),
                   a2=sum(counts.values())))
    logs = crawlers.read_logs(getattr(args, "logs", None) or [], site=args.site or "")
    verdicts = None
    if logs and getattr(args, "verify_bots", False):
        verdicts = crawlers.verify(logs)
        logs = crawlers.without_spoofed(logs, verdicts.pop("_spoofed"))
    probe_bots = getattr(args, "probe_bots", False)
    if probe_bots and not urlsplit(args.site or "").netloc:
        raise SourceError(tr("--probe-bots открывает главную сайта — нужен --site с "
                             "полным адресом, например --site https://example.com"))
    probe_robots = getattr(args, "probe_robots", False)
    if probe_robots and not urlsplit(args.site or "").netloc:
        raise SourceError(tr("--probe-robots читает robots.txt сайта — нужен --site с "
                             "полным адресом, например --site https://example.com"))
    if (sitemap_urls is None and not by_engine and not by_source and not cited
            and not logs and not rejected and not probe_bots and not cn
            and not probe_robots):
        raise SourceError(
            tr("Нужен хотя бы --sitemap, --indexed, --logs или --probe-bots, иначе сверять не с чем.\n    --sitemap ./public/sitemap.xml\n    --indexed google=gsc.csv --indexed bing=bing.csv\n    --logs /var/log/nginx/access.log"))

    market_codes, market_bad = markets.parse(project.get("markets"))
    if market_bad:
        notes.append(markets.unknown_note(market_bad))
    # Браузеры людей по логам: поисковик по умолчанию зависит от страны, а она
    # известна, только если рынок у проекта один.
    visitor_browsers = (browsers.summary(Counter(logs.get("people_browsers") or {}),
                                         country=market_codes[0] if len(market_codes) == 1 else "")
                        if logs else None)
    market_layer = (markets.layer(market_codes, by_engine=by_engine, cited=cited)
                    if market_codes else None)
    if market_layer and market_layer["issues"]:
        analysis["issues"] = checks.sort_issues(analysis["issues"] + market_layer["issues"])
    if config_path:
        # Проект с indexgap.json — проект, а не разовый прогон: у него должен
        # быть свой ключ IndexNow и файл ключа в сборке.
        missing = indexnow.finding(indexnow.read_json(config_path), config_path, args.root)
        if missing:
            analysis["issues"] = checks.sort_issues(analysis["issues"] + missing)
    # Языки страниц против языков AI Overviews и AI Mode: есть ли на языке
    # сайта ИИ-ответы Google вообще.
    ai_langs = ai_languages.coverage(pages, market_codes)
    if ai_langs["issues"]:
        analysis["issues"] = checks.sort_issues(analysis["issues"] + ai_langs["issues"])

    funnel_result = doctor.funnel(pages, sitemap_urls, None,
                                  by_engine=by_engine, by_source=by_source,
                                  cited=cited, impressions=impressions,
                                  robots_blocked=analysis.get("robots_blocked"),
                                  rejected=rejected)
    causes = doctor.explain(funnel_result, analysis)
    cross = doctor.cross_engine(funnel_result, pages)
    segments = doctor.segments(funnel_result, pages)
    crawl = crawlers.coverage(pages, logs, verified=verdicts, robots=robots) if logs else {}
    if crawl:
        funnel_result["steps"].append({
            "id": "ai-fetched", "name": tr("Открыто ИИ-поиском (по логам)"),
            "count": crawl["ai_fetched_count"],
            "lost": crawl["publishable"] - crawl["ai_fetched_count"],
            "why": tr("ни бот ИИ-поиска, ни визит по запросу человека страницу не открывали"),
            "base": "indexable"})
    ai_seg = doctor.ai_segments(pages, crawl) if crawl else None

    # Сеть и отправка — до отрисовки: командная строка печатает итог разом.
    probe = crawlers.probe_bots(args.site) if probe_bots else None
    if probe and probe.get("blocked"):
        analysis["issues"] = checks.sort_issues(analysis["issues"]
                                                + crawlers.blocked_issues(probe))
    exit_code = 0
    china_result = china_issues = push_info = None
    zh = 0
    if cn:
        china_result = china.check(pages, robots=robots, root=args.root, probe=probe,
                                   issues=analysis["issues"])
        upgraded = china_result.pop("js_shell")
        china_result["shells"] = len(upgraded)
        analysis["issues"] = checks.sort_issues(
            china.replace_js_shell(analysis["issues"], upgraded) + china_result["issues"])
        notes += china_result["notes"]
        china_issues = list(china_result["issues"])
        china_result["push"], push_info = _baidu_push(args, pages, robots)
        if china_result["push"].get("failed"):
            exit_code = 1
        china_result["issues"] = _serialize_issues(china_result["issues"])
    else:
        zh = sum(1 for p in pages if china.is_zh(p))
    robots_probe = (crawlers.probe_robots(args.site, robots_path or "")
                    if probe_robots else None)
    foreign = doctor.foreign_urls(funnel_result, args.site)
    live = None
    if (foreign.get("other_hosts") or foreign.get("missing")) and getattr(args, "live", False):
        live = doctor.verify_live(foreign)
    specs = list(getattr(args, "indexed", None) or [])
    near = doctor.near_page_one(specs, pages, args.site, notes=notes)

    run = {"site": args.site, "funnel": funnel_result, "segments": segments,
           "ai_crawlers": crawl or None, "ai_segments": ai_seg}
    # Сравнение считается до отчёта: HTML — то, чем делятся, и выпавшие
    # страницы должны быть в нём, а не только в консоли и JSON.
    trend_broken = False
    try:
        trend = doctor.compare_runs(run, previous) if previous is not None else None
    except (TypeError, KeyError, AttributeError, ValueError):
        # Прогон, поправленный руками, ронял doctor трассировкой после всей работы.
        trend, trend_broken = None, True
    referrals = (logs or {}).get("ai_referrals")
    map_referrals = (logs or {}).get("map_referrals")
    browser_agents = (logs or {}).get("ai_agents")
    data = stamp({"site": args.site, "funnel": funnel_result,
                  "stack": stack,
                  "causes": causes, "cross_engine": cross,
                  "segments": segments,
                  **({"baseline": dict(path=baseline_label, **trend)} if trend else {}),
                  "ai_crawlers": crawl or None, "ai_segments": ai_seg,
                  "ai_referrals": referrals,
                  "map_referrals": map_referrals,
                  "ai_browser_agents": browser_agents,
                  "visitor_browsers": visitor_browsers,
                  "foreign": foreign, "live": live, "near_page_one": near,
                  "bot_probe": probe,
                  **({"markets": {k: v for k, v in market_layer.items()
                                  if k != "issues"}} if market_layer else {}),
                  **({"china": china_result} if china_result is not None else {}),
                  "robots_probe": robots_probe,
                  "google_ai_languages": {**{k: v for k, v in ai_langs.items()
                                             if k != "issues"},
                                          "control_url": google_ai.CONTROL_URL},
                  "notes": notes,
                  # HTML отсылает «полный список — в JSON»: он здесь.
                  "issues": _serialize_issues(analysis.get("issues") or [])})
    saved = chart = ""
    if history_dir:
        saved = history.save(history_dir, run)
        chart = history.render(history_dir, args.site or "")
    return Result(data, exit_code=exit_code, context={
        "options": args, "analysis": analysis, "funnel": funnel_result, "causes": causes,
        "cross": cross, "segments": segments, "crawl": crawl, "ai_segments": ai_seg,
        "trend": trend, "trend_broken": trend_broken, "baseline_label": baseline_label,
        "probe": probe, "stack": stack, "robots_probe": robots_probe, "notes": notes,
        "china_issues": china_issues, "push": push_info, "zh": zh,
        "market_layer": market_layer, "ai_languages": ai_langs,
        "history": (saved, chart) if history_dir else None})


def _china_market(args, project: dict) -> bool:
    """
    Рынок CN — из `--market` или из `"markets"` в indexgap.json. Ключ для
    `--send` проверяется до работы: узнать о нём после всего прогона обидно.
    """
    raw = getattr(args, "market", None)
    if raw:
        # Те же правила, что у --market других команд: запятые, псевдонимы
        # (KSA, UAE) и группы (ARAB, GCC) из markets.json.
        good, bad = markets.parse(raw)
        raw = good + bad
    given = china.markets(raw)
    for code in sorted(given - set(china.MARKETS_SUPPORTED)):
        say(tr("--market {a0}: отдельных проверок для этого рынка в doctor нет, "
               "есть только для CN", a0=code))
    cn = "CN" in (given | china.markets(None, project.get("markets")))
    if getattr(args, "send", False):
        if not cn:
            raise SourceError(tr("--send в doctor отправляет китайские страницы в Baidu "
                                 "и работает только вместе с --market CN"))
        if not china.push_site(args.site or ""):
            raise SourceError(tr("для отправки в Baidu нужен --site с полным адресом, "
                                 "например --site https://example.com"))
        if not keystore.get(china.TOKEN_ENV):
            raise SourceError(tr("для --send нужен ключ Baidu link push в переменной "
                                 "окружения {a0}: Baidu Search Resource Platform → "
                                 "普通收录 → API提交", a0=china.TOKEN_ENV))
    return cn


def _baidu_push(args, pages: list, robots) -> tuple:
    """
    Baidu link push: без --send — сколько адресов ушло бы, с ним — отправка.
    Baidu в IndexNow не участвует, `indexgap indexnow push` до него не доходит.

    Возвращает итог для JSON и то, что командная строка печатает о нём:
    адреса, сайт и ответы по батчам.
    """
    urls = china.push_urls(pages, robots, args.site or "")
    out = {"urls": len(urls), "sent": False}
    site = china.push_site(args.site or "") if urls else ""
    info = {"urls": urls, "site": site, "send": bool(getattr(args, "send", False)),
            "outcome": None}
    if not urls or not info["send"]:
        return out, info
    outcome = china.submit_baidu(urls, site, keystore.get(china.TOKEN_ENV),
                                 dry_run=False)
    info["outcome"] = outcome
    accepted = outcome["accepted"]
    out.update(sent=True, accepted=len(accepted), remain=outcome.get("remain"),
               results=outcome["results"], failed=len(accepted) < len(urls))
    return out, info


def save(result: Result, out: str = "indexgap-doctor.html") -> tuple:
    """
    HTML-отчёт и данные рядом с ним — то, что пишет `doctor --out`.
    Возвращает пути (html, json).
    """
    ctx = result.context
    path = report.build(ctx["analysis"], ctx["funnel"], ctx["causes"],
                        out_path=check_out_path(report_pair(out)[0]),
                        site=ctx["options"].site, cross=ctx["cross"], notes=ctx["notes"],
                        title=tr("Разбор потерь"), segments=ctx["segments"],
                        crawl=ctx["crawl"], ai_segments=ctx["ai_segments"],
                        trend=ctx["trend"], baseline=ctx["baseline_label"], probe=ctx["probe"],
                        stack=ctx["stack"], robots_probe=ctx["robots_probe"])
    json_path = report_pair(out)[1]
    _write_json(json_path, dict(result))
    return path, json_path
