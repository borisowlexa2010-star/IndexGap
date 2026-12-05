# -*- coding: utf-8 -*-
"""
`indexgap diff` как функция: две сборки одного сайта до деплоя.

`run()` возвращает данные — те же ключи, что `diff` пишет в JSON рядом с
HTML-отчётом (`site`, `old`, `new`, `redirects`, `summary`, `items`,
`removed`, `closed`, …, `findings`) — и файлов не пишет. Пару
HTML-отчёт + JSON пишет `save()` — её зовут командная строка (`--out`) и
`indexgap.api.diff(out=…)`.
"""

from __future__ import annotations

import os
from collections import Counter
from types import SimpleNamespace
from urllib.parse import urlsplit

from ..core import SourceError, check_site_url
from ..i18n import tr
from ..messages import Sink, say, to
from ._common import (_analyse, _load, _read_rows, _serialize_issues, _write_json,
                      apply_project_defaults, check_out_path, compare_baseline, report_pair,
                      stamp)
from ._lazy import LazyModule
from ._result import Result, options

checks = LazyModule("checks", "checks", globals())
diffs = LazyModule("diffs", "diff", globals())
report = LazyModule("report", "report", globals())

# Находки, которые `diff` уже назвал своими словами: noindex на странице,
# которая закрылась, — это `page-closed`, а не ещё и новая находка `noindex`.
DIFF_SAID = {"noindex", "canonical-elsewhere", "still-draft", "nosnippet"}


def run(old: str, new: str, *, site: str = "", home: str = None, config: str = "",
        profile: str = "", no_checks: bool = False, dataset: str = "",
        keyword: str = "keyword", strict: bool = False, on_message: Sink = None) -> Result:
    """
    Две сборки до деплоя — то же, что `indexgap diff OLD NEW`.

    Исчезнувшие страницы, закрывшиеся от индекса, правки шаблона на многих
    страницах сразу, срезанный текст, новые страницы и — без `no_checks` —
    новые находки `check` в NEW против OLD. Файлов не пишет. `exit_code` —
    1 только при `strict` и критичных строках.
    """
    old, new = os.fspath(old), os.fspath(new)
    dataset = os.fspath(dataset or "")
    with to(on_message):
        return _run(options(run, locals()))


def _build_findings(root: str, pages: list, site: str, args, config: str) -> list:
    """
    Находки `check` по одной сборке — тем же `_analyse`, что и у `check`,
    иначе «новая находка» в diff значила бы не то же, что в базовой линии.
    Строки хода анализа глушатся (ошибки и предупреждения остаются): обе
    сборки рассказали бы о себе по разу, а нужна одна разница.
    """
    from .. import messages
    ns = SimpleNamespace(root=root, site=site, home=args.home, config=config,
                         profile=args.profile, dataset=args.dataset or None,
                         keyword=args.keyword,
                         no_content=False, no_aeo=False, robots=None, sitemap=None)
    parent = messages._SINK.get()

    def errors_only(text, err):
        if err and parent is not None:
            parent(text, err)

    with to(errors_only):
        got = _analyse(ns, pages=pages)
    return got["analysis"]["issues"]


def _run(args) -> Result:
    for root in (args.old, args.new):
        if not os.path.isdir(root):
            raise SourceError(tr("Каталога {a0} нет. Проверь путь.", a0=root)
                              if not os.path.exists(root) else
                              tr("{a0} — это файл, а нужен каталог со страницами.", a0=root))
    if os.path.realpath(args.old) == os.path.realpath(args.new):
        raise SourceError(tr("OLD и NEW — один и тот же каталог {a0}: сравнивать нечего. "
                             "Нужны две сборки — та, что на проде, и новая.", a0=args.old))
    probe = SimpleNamespace(root=args.new, site=args.site, config=args.config,
                            profile=args.profile, dataset=args.dataset)
    config = apply_project_defaults(probe)
    if not probe.site:
        # Как у check: адрес часто лежит в файлах новой сборки.
        from ..install import detect_site
        guessed = detect_site(args.new, ".")
        if guessed:
            probe.site = guessed
            say(tr("Адрес сайта взят из файлов рядом со страницами: {a0} — если не так, "
                   "укажи --site", a0=guessed))
    if not probe.site:
        raise SourceError(tr("Не указан адрес сайта: добавь --site https://… — или запиши "
                             "`site` в indexgap.json."))
    site = check_site_url(probe.site)
    args.site = site
    profile = args.profile or probe.profile
    # Один датасет на обе сборки: так выдуманное число в NEW — новая находка.
    # Читается здесь, вне заглушённого анализа: ошибка в пути и догадка
    # о колонке с ключом должны быть видны.
    args.dataset = probe.dataset or ""
    if args.dataset and not args.no_checks:
        rows = _read_rows(args)
        say(tr("Датасет — {a0}: строк {a1}, сверяется с обеими сборками",
               a0=args.dataset, a1=len(rows)))

    say(tr("Было — {a0}", a0=args.old))
    old_pages = _load(SimpleNamespace(root=args.old, site=site))
    say(tr("Стало — {a0}", a0=args.new))
    new_pages = _load(SimpleNamespace(root=args.new, site=site))

    rules, redirect_files = diffs.read_redirects(args.new, urlsplit(site).netloc)
    if redirect_files:
        say(tr("Редиректы новой сборки: {a0} — правил {a1}",
               a0=", ".join(redirect_files), a1=len(rules)))
    else:
        say(tr("Файлов редиректов (_redirects, netlify.toml, vercel.json) рядом с новой "
               "сборкой нет: исчезнувшая страница считается 404"))
    result = diffs.compare(old_pages, new_pages, rules)
    items = diffs.items(result)

    findings = None
    if not args.no_checks:
        args.profile = profile
        before = _build_findings(args.old, old_pages, site, args, config)
        after = _build_findings(args.new, new_pages, site, args, config)
        # Страница, уехавшая редиректом в новую сборку, уносит с собой и свои
        # находки: в NEW они не новые.
        delta = compare_baseline(after, diffs.moved_findings(
            _serialize_issues(before), result, new_pages))
        said = {i[1] for i in items if i[2] in ("page-closed", "nosnippet-added")}
        shown = shown_warnings = 0
        raised = set()
        for item in delta["new"]:
            if item["level"] not in ("critical", "warning"):
                continue
            if item["code"] in DIFF_SAID and item["url"] in said:
                # Строка diff уже названа, но уровень берётся у check: новый
                # запрет сниппета там критичен, и --strict должен его видеть.
                if item["code"] == "nosnippet":
                    raised.add(item["url"])
                continue
            # Новые «внимание» тоже строки отчёта: битая ссылка на удалённую
            # страницу — warning, и карточка «внимание» показывала ноль.
            items.append((item["level"], item["url"], "new-finding",
                          f"{item['code']} — {item['message']}"))
            shown += item["level"] == "critical"
            shown_warnings += item["level"] == "warning"
        items = [("critical",) + tuple(i[1:]) if i[2] == "nosnippet-added" and i[1] in raised
                 else i for i in items]
        findings = {
            "new": delta["new"], "fixed": delta["fixed"],
            # Без тех, что уже названы как закрывшиеся страницы: счёт сходится
            # с числом строк `new-finding` в отчёте.
            "new_critical": shown,
            "new_warning": shown_warnings,
            "fixed_critical": sum(1 for i in delta["fixed"] if i.get("level") == "critical"),
        }
    items = checks.sort_issues(items)
    counts = Counter(i[0] for i in items)
    summary = {level: counts.get(level, 0) for level in ("critical", "warning", "info")}
    data = stamp({
        "site": site,
        "old": {"root": args.old, "pages": result["old_pages"]},
        "new": {"root": args.new, "pages": result["new_pages"]},
        "redirects": redirect_files,
        "dataset": (args.dataset or None) if findings is not None else None,
        "summary": summary,
        "items": _serialize_issues(items),
        **{k: result[k] for k in ("removed", "closed", "opened", "nosnippet", "shrunk",
                                  "template_changes", "added")},
        "findings": findings,
    })
    return Result(data, exit_code=1 if (summary["critical"] and args.strict) else 0,
                  context={"options": args, "compare": result, "items": items,
                           "findings": findings, "summary": summary,
                           "redirect_files": redirect_files})


def save(result: Result, out: str = "indexgap-diff.html") -> tuple:
    """
    HTML-отчёт и данные рядом с ним — то, что пишет `diff --out`.

    `out` — имя отчёта (`.html`) или данных (`.json`), второй файл ложится
    рядом. Чужой файл не перезаписывается (SourceError). Возвращает пути
    (html, json).
    """
    ctx = result.context
    opts = ctx["options"]
    html_path = report.build_diff(ctx["compare"], ctx["items"], ctx["findings"],
                                  out_path=check_out_path(report_pair(out)[0]),
                                  site=result["site"], old_root=opts.old, new_root=opts.new,
                                  redirect_files=ctx["redirect_files"])
    json_path = report_pair(out)[1]
    _write_json(json_path, dict(result))
    return html_path, json_path
