# -*- coding: utf-8 -*-
"""
Командная строка. Восемь команд, каждая делает ровно одну вещь.

    indexgap init                                    ← первое, что делает человек
    indexgap plan    keywords.csv --keyword keyword
    indexgap check   ./content --site https://example.com
    indexgap diff    ./prod ./out --site https://example.com
    indexgap sitemap ./content --site https://example.com --out-dir ./public
    indexgap indexnow push ./content --source manifest --site https://example.com --key <свой-ключ>
    indexgap doctor  ./content --site https://example.com --sitemap ./public/sitemap.xml
    indexgap fetch   https://example.com --out-dir ./live   ← когда сборки нет

Ничего не отправляется наружу без явного флага --send.

Правила вывода, добытые аудитом: никаких трейсбеков там, где виновата опечатка
в пути; никаких молчаливых нулей; отчёты разных команд не затирают друг друга.
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import re
import shlex
import sys
from collections import Counter, defaultdict
from urllib.parse import urlsplit

from . import argparse_ru
from . import i18n
from . import stability
from .i18n import N_, tr
from .core import (SourceError, check_site_url, default_jobs, load_pages, read_json_object,
                   write_file)
from . import messages
# Общая часть команд живёт в indexgap.commands._common; здесь — под прежними
# именами для команд, которые ещё не вынесены, и для тестов.
from .commands._common import (
    _activate_env_file, AEO_CODES, _analyse, apply_project_defaults, _build_sitemap_urls,
    check_json_path, check_out_path, _check_report_pair, compare_baseline, _config_data,
    _config_markets, CONTENT_CODES, _default_brand, _DUP_CODES, FACT_CODES, FORMS_CODES,
    _given_files_exist, _guess_robots, _home_url, JSON_SCHEMA, _load, _project_config,
    PROJECT_FILES, _read_rows, _read_url_list, REPORT_MARK, report_pair, _serialize_issues,
    _single_project, _sitemaps, _SUBJECT_CODES, _write_json)
from .commands import _common

# Прежние имена cli.*, на которые опираются тесты и внешний код 2.x.
_REEXPORTED = (AEO_CODES, CONTENT_CODES, FORMS_CODES, JSON_SCHEMA, REPORT_MARK, _DUP_CODES,
               _SUBJECT_CODES, _build_sitemap_urls, _guess_robots, _home_url)


def _echo(fn):
    """Помощник библиотеки, вызванный вне `main`, печатает свои строки в stdout."""
    import functools

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        with messages.to(messages.stdout):
            return fn(*args, **kwargs)
    return wrapper


_describe_project = _echo(_common._describe_project)
_collect_indexed = _echo(_common._collect_indexed)


def _china_market(args, project: dict) -> bool:
    """Рынок CN для doctor (indexgap.commands.doctor), строки — в stdout."""
    from .commands import doctor as command
    return _echo(command._china_market)(args, project)


class _LazyModule:
    """
    Модуль пакета, который загружается при первом обращении.

    Раньше cli.py импортировал полсотни модулей сразу, и `indexgap --help`
    платил за разбор HTML, регулярные выражения проверок и urllib, которые ему
    не нужны. Заместитель стоит под тем же именем (`aeo`, `checks`…): первое
    обращение к атрибуту загружает модуль и подменяет им себя в пространстве
    имён cli, так что дальше код работает с настоящим модулем, а `cli.aeo`
    снаружи — тот же модуль, что `indexgap.aeo`.
    """

    __slots__ = ("_alias", "_name")

    def __init__(self, alias: str, name: str):
        object.__setattr__(self, "_alias", alias)
        object.__setattr__(self, "_name", name)

    def _load(self):
        module = importlib.import_module(f"{__package__}.{self._name}")
        globals()[self._alias] = module
        return module

    def __getattr__(self, attr):
        return getattr(self._load(), attr)

    def __setattr__(self, attr, value):
        setattr(self._load(), attr, value)

    def __delattr__(self, attr):
        delattr(self._load(), attr)

    def __repr__(self):
        return f"<lazy module {__package__}.{self._name}>"


aeo = _LazyModule("aeo", "aeo")
ai_browsers = _LazyModule("ai_browsers", "ai_browsers")
browsers = _LazyModule("browsers", "browsers")
ai_languages = _LazyModule("ai_languages", "ai_languages")
analytics = _LazyModule("analytics", "analytics")
bing_webmaster = _LazyModule("bing_webmaster", "bing_webmaster")
brave = _LazyModule("brave", "brave")
checks = _LazyModule("checks", "checks")
china = _LazyModule("china", "china")
cite = _LazyModule("cite", "cite")
content = _LazyModule("content", "content")
crawl_import = _LazyModule("crawl_import", "crawl_import")
crawlers = _LazyModule("crawlers", "crawlers")
ctr_gap = _LazyModule("ctr_gap", "ctr_gap")
doctor = _LazyModule("doctor", "doctor")
domaincheck = _LazyModule("domaincheck", "domaincheck")
engines = _LazyModule("engines", "engines")
engines_map = _LazyModule("engines_map", "engines_map")
entity = _LazyModule("entity", "entity")
fetch = _LazyModule("fetch", "fetch")
freshness = _LazyModule("freshness", "freshness")
indexnow = _LazyModule("indexnow", "indexnow")
generate = _LazyModule("generate", "generate")
history = _LazyModule("history", "history")
install = _LazyModule("install", "install")
listings = _LazyModule("listings", "listings")
markets = _LazyModule("markets", "markets")
portfolio = _LazyModule("portfolio", "portfolio")
profiles = _LazyModule("profiles", "profiles")
publish = _LazyModule("publish", "publish")
repair = _LazyModule("repair", "repair")
report = _LazyModule("report", "report")
settings = _LazyModule("settings", "settings")
sources = _LazyModule("sources", "sources")
stacks = _LazyModule("stacks", "stacks")
yandex_webmaster = _LazyModule("yandex_webmaster", "yandex_webmaster")
gsc = _LazyModule("gsc", "gsc")
diffs = _LazyModule("diffs", "diff")
pagetypes = _LazyModule("pagetypes", "pagetypes")
keystore = _LazyModule("keystore", "keys")
prompts_mod = _LazyModule("prompts_mod", "prompts")


def _setup_output():
    """
    Русский вывод не должен ронять консоль Windows.

    cp866 — кодировка cmd.exe по умолчанию, cp1251 Python берёт, когда stdout
    уходит в пайп, то есть при запуске через агента. Раньше первая же строка
    с тире валила команду с UnicodeEncodeError, и отчёт не создавался вовсе.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
        except (AttributeError, ValueError, OSError):
            pass


# Команды, которые читают ключи: им `--env-file` и после имени команды.
# До команды (`indexgap --env-file .env …`) флаг принимает любая.
KEY_COMMANDS = ("cite", "notify", "indexnow", "doctor", "integrations")


def _print_baseline(path: str, diff: dict) -> None:
    new = diff["new"]
    crit = [i for i in new if i["level"] == "critical"]
    print(tr("Против базовой линии {a0}: новых находок {a1}, из них критичных {a2}; "
             "исчезло {a3}.", a0=path, a1=len(new), a2=len(crit), a3=len(diff["fixed"])))
    for item in (crit or new)[:5]:
        print(f"  + {item['level']:<8} {item['code']:<22} {item['url']}")
    if len(crit or new) > 5:
        print(tr("  … и ещё {a0}", a0=len(crit or new) - 5))
    if diff.get("accepted"):
        print(tr("  находок базы, принятых с тех пор через ignore: {a0} — они на "
                 "сайте и в «исчезло» не входят", a0=len(diff["accepted"])))
    unchecked = diff.get("unchecked") or []
    facts = sum(1 for i in unchecked if i.get("code") in FACT_CODES)
    off = diff.get("facts_off")
    if off == "--no-content":
        print(tr("  ! база снята со сверкой фактов по датасету, а в этом прогоне её "
                 "выключил --no-content: {a0} находок сверки не проверены и в "
                 "«исчезло» не входят, а новые числа не сверялись. Запусти без "
                 "--no-content", a0=facts))
    elif off and off is not True:
        print(tr("  ! база снята со сверкой фактов по датасету, а профиль «{a1}» "
                 "фактов не сверяет: {a0} находок сверки не проверены и в «исчезло» "
                 "не входят", a0=facts, a1=off))
    elif off:
        print(tr("  ! база снята со сверкой фактов по датасету, этот прогон — без "
                 "неё: {a0} находок сверки не проверены и в «исчезло» не входят, "
                 "а новые числа не сверялись. Передай тот же --dataset",
                 a0=facts))
    if diff.get("checks_off"):
        print(tr("  ! база снята с проверками, выключенными в этом прогоне ({a0}): "
                 "{a1} находок базы не проверены и в «исчезло» не входят",
                 a0=", ".join(diff["checks_off"]), a1=len(unchecked) - facts))
    elif len(unchecked) > facts:
        print(tr("  находок базы из проверок, выключенных в этом прогоне: {a0} — их "
                 "не искали, и в «исчезло» они не входят", a0=len(unchecked) - facts))
    if diff.get("duplicate_method_changed"):
        # Сайт перешёл порог exact_below: LSH находит пары с вероятностью, и
        # пропавший дубль может оказаться пропущенным, а не исправленным.
        gone = sum(1 for i in diff["fixed"] if i.get("code") in ("near-duplicate", "similar"))
        print(tr("  ! база искала дубли методом «{a0}», этот прогон — «{a1}» (порог "
                 "exact_below): из исчезнувших {a2} — находки о дублях, их сравнение "
                 "приблизительно. Для точной сверки задай тот же метод через "
                 "checks.exact_below", a0=diff["duplicate_method_changed"][0],
                 a1=diff["duplicate_method_changed"][1], a2=gone))


# ── команды ───────────────────────────────────────────────────────────────────


def _call(fn, args, **extra):
    """
    Библиотечная функция команды с полями argparse: передаются те поля
    `args`, которые она принимает. Файлы отчёта и печать — дело командной строки.
    """
    import inspect
    params = inspect.signature(fn).parameters
    kwargs = {name: getattr(args, name) for name in params
              if name != "on_message" and hasattr(args, name)}
    kwargs.update(extra)
    return fn(**kwargs)


def cmd_check(args):
    from .commands import check
    _given_files_exist(args)
    _check_report_pair(args.out)
    result = _call(check.run, args)
    ctx = result.context
    analysis, notes = ctx["analysis"], ctx["notes"]
    html_path, json_path = check.save(result, args.out)

    for note in notes[len(ctx["loaded"]):]:
        print(f"  ! {note}")

    crit = sum(1 for i in analysis["issues"] if i[0] == "critical")
    warn = sum(1 for i in analysis["issues"] if i[0] == "warning")
    # Сироты и похожие пары считаются по тексту и ссылкам. У пустой оболочки
    # ни того, ни другого нет, поэтому показывать её в этих счётчиках —
    # значит четыре раза сообщить об одной беде.
    reported = sum(1 for i in analysis["issues"] if i[2] == "orphan")
    if analysis.get("duplicates_sampled"):
        # Пары групп-клонов показаны выборкой: число не сравнить с попарным
        # прогоном, где 399 клонов дают 79 401 пару.
        print(tr("Критично: {a0}   Внимание: {a1}   Сирот: {a2}   Похожих пар: {a3} (выборка: группы клонов сравнивались с образцом)", a0=crit, a1=warn, a2=reported, a3=len(analysis['duplicates'])))
    else:
        print(tr("Критично: {a0}   Внимание: {a1}   Сирот: {a2}   Похожих пар: {a3}", a0=crit, a1=warn, a2=reported, a3=len(analysis['duplicates'])))
    _print_first_things(analysis["issues"], ctx["stack"])
    _print_templates(ctx["templates"])
    print(tr("Отчёт: {a0}\nДанные: {a1}", a0=html_path, a1=json_path))
    if ctx["diff"] is not None:
        _print_baseline(args.baseline, ctx["diff"])
    return result.exit_code


def _print_first_things(issues, stack=None):
    """
    Три пункта, с которых начинают. Скилл обещает их — теперь они есть.

    Раньше порядок решало только количество. Находка уровня сайта — одна
    правка с самым большим радиусом, но по числу она всегда единица: robots.txt,
    закрывший сайт от всех поисковиков, уступал пятидесяти тонким страницам и
    в список не попадал вовсе. Поэтому находки уровня сайта идут первыми, а
    вместо числа у них написано «сайт».
    """
    from collections import Counter
    from .repair import SITE_LEVEL
    counts = Counter(code for level, _, code, _ in issues if level == "critical")
    warned = Counter(code for level, _, code, _ in issues if level == "warning")
    if warned:
        # Число предупреждений без названий ничего не говорит.
        print(tr("Внимание по видам: {a0}", a0=", ".join(
            f"{code} {n}" for code, n in warned.most_common(4))
            + (tr(" и ещё {a0}", a0=len(warned) - 4) if len(warned) > 4 else "")))
    if not counts:
        return
    site = sorted((c for c in counts if c in SITE_LEVEL), key=checks.weight)
    rest = [c for c, _ in counts.most_common() if c not in SITE_LEVEL]
    import textwrap
    print(tr("Чинить в этом порядке:"))
    for code in (site + rest)[:3]:
        label = tr("сайт") if code in SITE_LEVEL else str(counts[code])
        print(f"  {label:>5}  {code}")
        # Совет печатается целиком и по ширине терминала: обрезанный на
        # восьмидесятом символе, он кончался ровно перед тем, что делать.
        for line in textwrap.wrap(report._help(code), width=68):
            print(f"         {line}")
        if code == "js-shell" and stacks.fix_line(stack):
            # Общий совет верен для всех стеков и потому мало кому помогает.
            for line in textwrap.wrap(stacks.fix_line(stack), width=68):
                print(f"         {line}")


def _print_templates(templates: list, limit: int = 5) -> None:
    """Пять самых рискованных шаблонов. Шаблон без риска не печатается."""
    risky = [t for t in templates if t["risk"] > 0][:limit]
    if not risky:
        return
    print(tr("Самые рискованные шаблоны (риск 0–100):"))
    for t in risky:
        top = ", ".join(c["code"] for c in t["top_codes"])
        print(tr("  {a0:>3}  {a1}  — {a2} стр., критично на {a3:.0%}, внимание на {a4:.0%}; {a5}",
                 a0=t["risk"], a1=t["pattern"], a2=t["pages"], a3=t["critical_share"],
                 a4=t["warning_share"], a5=top))


def cmd_brief(args):
    """
    Наряды на починку: те же находки, но в виде заданий рядом со страницами.

    Отчёт отвечает на вопрос «что со мной не так», наряд — «что мне сделать».
    Между ними на живом каталоге разница в две тысячи строк: находки схлопнуты
    в свойства шаблона, дубли собраны в группы, страницы отсортированы
    по тяжести. Текст по-прежнему пишет человек или агент — пакет только
    формулирует задачу. Логика — indexgap.commands.brief.
    """
    from .commands import brief
    result = _call(brief.run, args)
    by_kind = result["kinds"]
    page_briefs = by_kind.get("page", 0)
    if not result["briefs"]:
        print(tr("\nЧинить нечего: ни одной находки, на которую выписывается наряд."))
        return 0

    print(tr("\nНарядов: {a0}", a0=len(result["briefs"])))
    if by_kind.get("template"):
        print(tr("  шаблон — 1 наряд вместо находок почти на всех страницах"))
    if by_kind.get("site"):
        print(tr("  сайт целиком — 1 наряд: robots.txt, разметка, языковые версии"))
    if by_kind.get("group"):
        print(tr("  групп почти-дублей — {a0}: чинятся группой, поштучно нельзя",
                 a0=by_kind['group']))
    if page_briefs:
        shown = result["pages"]
        print(tr("  страниц — {a0}", a0=page_briefs)
              + (tr(" (запишем {a0} самых тяжёлых)", a0=shown)
                 if shown < page_briefs else ""))

    if not args.write:
        print(tr("\nЭто пробный прогон: ни одного файла не создано. "
                 "Чтобы разложить наряды — добавь --write."))
        return 0

    print(tr("\nЗаписано в {a0}: {a1} файл(ов)",
             a0=result['dir'], a1=len(result['written'])))
    if result["skipped"]:
        print(tr("  не выписано на {a0} страниц(ы): предел --limit. "
                 "Почини эти и прогони ещё раз — часть остальных уйдёт вместе "
                 "с шаблоном.", a0=result['skipped']))
    print(tr("Наряды перезаписываются при каждом прогоне: это отчёт, "
             "а не исходник. Свои правки держи в страницах, а не в них."))
    return 0


def cmd_sitemap(args):
    """Логика — indexgap.commands.sitemap; здесь — сводка в консоль."""
    from .commands import sitemap
    result = _call(sitemap.run, args)
    print(tr("Включено: {a0}   Исключено (noindex, canonical, черновики): {a1}", a0=result['included'], a1=result['excluded']))
    if result["drafts"]:
        print(tr("  черновиков не опубликовано: {a0} (status: draft во фронтматтере)", a0=len(result['drafts'])))
    for path in result["files"]:
        print(f"  {path}")
    for path in result["removed"]:
        print(tr("  удалён устаревший шард: {a0}", a0=path))
    for line in result["warnings"]:
        print(line)
    before = result["previous_included"]
    if (isinstance(before, int) and not isinstance(before, bool) and before >= 5
            and result["included"] * 2 < before):
        # Шаблон раздела получил noindex, а главная осталась открытой: запрет
        # «всё закрыто» тут не срабатывает, а sitemap молча худеет вдвое.
        print(tr("  ! в sitemap {a0} адрес(ов), в прошлый раз было {a1}: больше половины "
                 "выпало разом. Проверь noindex и canonical в шаблонах и X-Robots-Tag "
                 "хостинга — чаще всего так выглядит правило, закрывшее целый раздел",
                 a0=result["included"], a1=before))
    if result["too_long"]:
        print(tr("  ! {a0} адрес(ов) длиннее {a1} символов — поисковик такой адрес из sitemap "
                 "не примет, укороти slug: {a2}", a0=len(result["too_long"]),
                 a1=publish.MAX_LOC_LENGTH - 1, a2=result["too_long"][0][:120] + "…"))
    if args.out_dir and not args.public_prefix and result["shards"]:
        print(tr("  ! шардов больше одного: если ./public не корень сайта, укажи --public-prefix, иначе индекс будет ссылаться не туда"))
    return 0


# ── IndexNow по портфелю и Bing Webmaster API ─────────────────────────────────


def cmd_indexnow(args):
    """
    `indexnow setup|push`; логика и строки хода работы — indexgap.commands.indexnow:
    отправка печатает ответ каждого батча по мере того, как он приходит.
    """
    from .commands import indexnow as command
    return _call(command.run, args).exit_code


def _changed_for_bing(project: dict, args) -> list:
    """Изменившиеся адреса для `bing submit --changed` — тем же путём, что у IndexNow."""
    if args.source == "git":
        return indexnow.from_git(project.get("root") or ".", project["site"], args.since)["urls"]
    config = project.get("config") or ""
    sitemap = args.sitemap
    if not sitemap and config:
        own = indexnow.section(indexnow.read_json(config))
        sitemap = indexnow._resolve(os.path.dirname(os.path.abspath(config)),
                                    str(own.get("sitemap") or ""))
    if not sitemap:
        raise SourceError(tr("--changed: нужен --sitemap или \"indexnow\": {\"sitemap\": …} "
                             "в indexgap.json."))
    since = args.since or indexnow.last_push(indexnow.log_path(config, project.get("root")),
                                             project["site"])
    return indexnow.from_sitemap(sitemap, since, project["site"], fetch=args.fetch)["urls"]


def cmd_bing(args):
    project = _single_project(args)
    site = project["site"]
    if not site:
        raise SourceError(tr("Нужен адрес сайта: --site https://example.com или site в "
                             "indexgap.json."))
    if args.action == "pull":
        print(tr("Bing Webmaster API: запросы, страницы и ошибки обхода для {a0}. Запросы "
                 "бесплатны; ключ — {a1}.", a0=site, a1=bing_webmaster.key_env()))
        result = bing_webmaster.pull(site, args.out_dir)
        if result["stopped"]:
            print(tr("  ! остановился: {a0}", a0=result["stopped"]))
            return 1
        labels = {"queries": tr("запросы"), "pages": tr("страницы"),
                  "crawl": tr("ошибки обхода")}
        for name, path in result["files"].items():
            print(tr("  {a0}: {a1} строк → {a2}", a0=labels[name], a1=result["rows"][name],
                     a2=path))
        for error in result["errors"]:
            print(f"  ! {error}")
        print(tr("  Отчёт Copilot / AI Performance через API не отдаётся и здесь не "
                 "поддерживается: формат выгрузки ещё не подтверждён образцом."))
        return 1 if result["errors"] else 0

    if args.urls:
        urls = _read_url_list(args.urls)
    elif args.changed:
        urls = _changed_for_bing(project, args)
    else:
        raise SourceError(tr("Что отправлять? --urls файл со списком или --changed — адреса с "
                             "lastmod sitemap не раньше --since."))
    host = (urlsplit(site).hostname or "").lower()
    foreign = [u for u in urls if (urlsplit(u).hostname or "").lower() != host]
    if foreign:
        urls = [u for u in urls if u not in set(foreign)]
        print(tr("  {a0} адрес(ов) не с {a1} пропущено", a0=len(foreign), a1=host))
    result = bing_webmaster.submit(urls, site, dry_run=not args.send)
    if not args.send:
        print(tr("Bing URL Submission API: {a0} URL, батчей по {a1}: {a2}. Бесплатно; "
                 "расходует суточную квоту сайта — её прочитаю из API при --send (ключ — "
                 "{a3}). Обычно хватает IndexNow: этот путь — запасной.",
                 a0=len(urls), a1=bing_webmaster.batch_limit(), a2=result["batches"],
                 a3=bing_webmaster.key_env()))
        for url in urls[:10]:
            print(f"    {url}")
        if len(urls) > 10:
            print(tr("    … и ещё {a0}", a0=len(urls) - 10))
        return 0
    quota = result.get("quota") or {}
    if quota:
        print(tr("Bing: квота на сегодня {a0}, на месяц {a1}", a0=quota.get("daily"),
                 a1=quota.get("monthly")))
    print(tr("  отправлено {a0} из {a1}", a0=len(result["sent"]), a1=len(urls)))
    if result["stopped"]:
        print(tr("  ! остановился: {a0}", a0=result["stopped"]))
        return 1
    if result["left"]:
        print(tr("  не поместились в квоту: {a0} — Bing узнает о них через IndexNow",
                 a0=len(result["left"])))
    return 0


def cmd_doctor(args):
    """Логика — indexgap.commands.doctor; здесь — консоль, HTML и JSON."""
    from .commands import doctor as command
    _given_files_exist(args)
    _check_report_pair(args.out)
    result = _call(command.run, args)
    ctx = result.context
    opts, analysis, funnel_result = ctx["options"], ctx["analysis"], ctx["funnel"]
    notes, cross, causes, probe = ctx["notes"], ctx["cross"], ctx["causes"], ctx["probe"]

    print()
    for step in funnel_result["steps"]:
        lost = tr("  (потеряно {a0}: {a1})", a0=step['lost'], a1=step['why']) if step.get("lost") else ""
        print(f"  {step['name']:<28} {step['count']:>6}{lost}")

    _print_sitemap_detail(funnel_result)
    _print_segments(ctx["segments"])
    _print_crawlers(ctx["crawl"], ctx["ai_segments"])
    for line in ai_browsers.lines(result["ai_browser_agents"]):
        print(line)
    _print_ai_referrals(result["ai_referrals"])
    _print_map_referrals(result["map_referrals"])
    for line in browsers.lines(result["visitor_browsers"]):
        print(line)
    _print_probe(probe)
    if ctx["china_issues"] is not None:
        _print_china(dict(result["china"], issues=ctx["china_issues"]))
        _print_baidu_push(ctx["push"])
        _print_demand()
    elif ctx["zh"]:
        print(tr("\nКитайских страниц (zh-*): {a0}. Проверки готовности к Baidu — "
                 "doctor --market CN", a0=ctx["zh"]))
    _print_robots_probe(ctx["robots_probe"])

    if cross:
        print(tr("\nСравнение поисковиков:"))
        for c in cross:
            if c["count"]:
                print(f"  {c['count']:>5}  {c['kind']}")
                print(f"         {c['note']}")

    for note in funnel_result.get("foreign") or ():
        print(f"\n  ! {note}")

    _print_citations(funnel_result)
    markets.print_layer(ctx["market_layer"])
    ai_languages.print_block(ctx["ai_languages"])
    foreign = result["foreign"]
    _print_foreign(foreign)
    if foreign.get("other_hosts") or foreign.get("missing"):
        if opts.live:
            _print_live(result["live"])
        else:
            print(tr("         Выгрузка показывает прошлое. Что из этого уже исправлено, "
                     "покажет --live (проверит каждый адрес по сети)."))

    near = result["near_page_one"]
    if near:
        print(tr("\nУ первой страницы выдачи — {a0} страниц(ы): позиция 8–20 и показы есть. "
                 "Доработать их дешевле, чем писать новые:", a0=len(near)))
        for row in near[:10]:
            # Позиция у каждого поисковика своя: строка называет свой, а рядом —
            # где та же страница стоит у остальных.
            elsewhere = ", ".join(f"{n}: {p}" for n, p in (row.get("elsewhere") or {}).items())
            print(f"  {row['position']:>5}  {row['impressions']:>7}  {row['engine']:<8} {row['url']}"
                  + (f"  ({elsewhere})" if elsewhere else ""))

    if causes:
        print(tr("\nПочему у страниц нет показов:") if funnel_result.get("impressions_only")
              else tr("\nПочему страницы не в индексе:"))
        for c in causes:
            print(f"  {c['count']:>5}  {c['cause']}\n         → {c['fix']}")

    for note in notes:
        print(f"  ! {note}")
    for issue in analysis["issues"]:
        if issue[2] == "lastmod-fake":
            print(f"  ! {issue[3]}")

    baseline_label, trend = ctx["baseline_label"], ctx["trend"]
    if ctx["trend_broken"]:
        print(tr("  ! прошлый прогон {a0} повреждён — сравнение с ним пропущено",
                 a0=baseline_label))
    if trend is not None:
        _print_trend(trend, baseline_label)
    path, json_path = command.save(result, args.out)
    print(tr("\nОтчёт: {a0}\nДанные: {a1}", a0=path, a1=json_path))
    if ctx["history"]:
        print(tr("История: {a0} — график {a1}", a0=ctx["history"][0], a1=ctx["history"][1]))
    print(tr("Проверки текста здесь не запускались — это делает `indexgap check`."))
    return result.exit_code


def _print_baidu_push(info: dict) -> None:
    """Baidu link push: пробный прогон — сколько адресов ушло бы, отправка — ответы."""
    urls = info["urls"]
    if not urls:
        print(tr("  Baidu push: отправлять нечего — открытых для Baiduspider "
                 "китайских страниц нет."))
        return
    if not info["send"]:
        print(tr("  Baidu push, пробный прогон: {a0} URL ушли бы в Baidu — бесплатно, в "
                 "пределах суточной квоты сайта. Отправить — --send, ключ в {a1}.",
                 a0=len(urls), a1=china.TOKEN_ENV))
        for url in urls[:5]:
            print(f"    {url}")
        if len(urls) > 5:
            print(tr("    … и ещё {a0}", a0=len(urls) - 5))
        if not info["site"]:
            print(tr("    Для отправки нужен --site с полным адресом."))
        return
    outcome = info["outcome"]
    for r in outcome["results"]:
        line = tr("  Baidu push, батч {a0}: {a1}", a0=r.get("batch"), a1=r.get("status"))
        if r.get("error"):
            line += f" — {r['error']}"
        print(line)
    print(tr("  Baidu принял {a0} из {a1}; осталось квоты на сегодня: {a2}",
             a0=len(outcome["accepted"]), a1=len(urls),
             a2="—" if outcome.get("remain") is None else outcome["remain"]))


def _print_china(result: dict) -> None:
    """Блок «Китай и Baidu»: что мешает, без обещаний позиций."""
    print(tr("\nКитай и Baidu (--market CN): китайских страниц {a0}, из них для "
             "материка (zh-CN, zh-Hans, zh) — {a1}", a0=result["zh"], a1=result["mainland"]))
    by_code = {}
    for issue in result["issues"]:
        by_code.setdefault(issue[2], []).append(issue)
    for code, found in sorted(by_code.items(), key=lambda kv: (checks.LEVEL_ORDER.get(kv[1][0][0], 3),
                                                           checks.weight(kv[0]))):
        print(f"  ! {code} ({len(found)}): {found[0][3]}")
    if result.get("shells"):
        print(tr("  ! js-shell на страницах для материка: {a0} — для Baidu это важнее, "
                 "Baiduspider исполняет JavaScript хуже Googlebot", a0=result["shells"]))
    if not by_code and not result.get("shells"):
        print(tr("  Препятствий для Baidu не найдено."))
    if not result.get("probed"):
        print(tr("  Хостинг не проверялся: заголовки ответа читаются только вместе с "
                 "--probe-bots (он ходит в сеть)."))


def _print_demand() -> None:
    import textwrap
    for line in textwrap.wrap(tr(china.DEMAND_NOTE), width=74, break_on_hyphens=False):
        print(f"  {line}")


def _print_probe(probe) -> None:
    """Главная глазами браузера и ботов ИИ — с оговоркой, без которой её читать нельзя."""
    if not probe:
        return
    print(tr("\nГлавная по User-Agent ({a0}):", a0=probe["url"]))

    def status(row):
        if row.get("status") is None:
            return row.get("error") or "—"
        return f"{row['status']}" + (tr(" проверка браузера") if row.get("challenge") else "")

    print(f"  {tr('браузер'):<16} {status(probe['browser'])}")
    for row in probe["bots"]:
        mark = "!" if row["verdict"] in ("blocked", "differs") else " "
        print(f"{mark} {row['name']:<16} {status(row):<24} {tr(crawlers.PROBE_VERDICT[row['verdict']])}")
    print(f"  ! {probe['caveat']}")


def _print_robots_probe(probe) -> None:
    """robots.txt хоста против robots.txt сборки: разница и находки по Content-Signal."""
    if not probe:
        return
    print(tr("\nrobots.txt на сайте ({a0}):", a0=probe["url"]))
    for line in probe.get("summary") or ():
        print(f"  {line}")
    for sign, rows in (("+", probe["added"]), ("-", probe["removed"])):
        for row in rows[:12]:
            print(f"    {sign} {row}")
        if len(rows) > 12:
            print(tr("    … ещё {a0} — все в JSON", a0=len(rows) - 12))
    for level, _where, code, message in probe["issues"]:
        print(f"  {'!!' if level == 'critical' else '! '} [{code}] {message}")
    for note in probe["notes"]:
        print(f"  · {note}")
    if probe["warning"]:
        print(f"  ! {probe['warning']}")


def cmd_fetch(args):
    """Живой сайт → каталог для `check`, когда сборки нет."""
    def progress(done, total):
        print(tr("  скачано {a0} из {a1}…", a0=done, a1=total), flush=True)

    manifest = fetch.run(args.site, args.out_dir, sitemaps=args.sitemap, limit=args.limit,
                         all_pages=args.all, delay=args.delay, jobs=args.jobs,
                         progress=progress, follow=args.crawl, render_pages=args.render,
                         browser=args.browser, no_sandbox=args.browser_no_sandbox)
    return fetch.print_summary(args.out_dir, manifest)


def _print_segments(result: dict, limit: int = 8) -> None:
    """Где разрыв по разделам: подсвеченные — первыми и с пометкой."""
    rows = (result or {}).get("rows") or []
    highlighted = (result or {}).get("highlighted") or []
    if not rows or not any(r["lost"] for r in rows):
        return
    site = result["site"]
    print(tr("\nРазрывы по разделам (дошло до конца воронки по сайту: {a0:.0%}):",
             a0=site["coverage"]))
    marked = {h["segment"] for h in highlighted}
    shown = highlighted + [r for r in rows if r["segment"] not in marked]
    for row in shown[:limit]:
        flag = tr("  ← разрыв здесь") if row["segment"] in marked else ""
        if row.get("cited"):
            flag = tr("  процитировано {a0}", a0=row["cited"]) + flag
        print(tr("  {a3:<24} потеряно {a0:>4} из {a1:<5} дошло {a2:>4.0%}{a4}",
                 a0=row["lost"], a1=row["pages"], a2=row["coverage"],
                 a3=row["segment"], a4=flag))
    if len(shown) > limit:
        print(tr("  … ещё разделов: {a0} — все в JSON", a0=len(shown) - limit))
    if highlighted:
        print(tr("         Подсвеченный раздел теряет заметно больше остального сайта: "
                 "причина обычно общая для раздела — шаблон, перелинковка или "
                 "sitemap этого раздела, а не каждая страница по отдельности."))


def _print_trend(trend: dict, path: str, limit: int = 8) -> None:
    """С прошлого прогона: сначала то, что ухудшилось, — это и есть новые разрывы."""
    print(tr("\nС прошлого прогона ({a0}):", a0=path))
    if trend.get("site_changed"):
        print(tr("  ! прогоны для разных сайтов — сравнение почти ничего не значит"))
    quiet = True
    names = {"index": tr("индекс"), "sitemap": "sitemap",
             "logs": tr("Открыто ИИ-поиском (по логам)")}
    for step in trend.get("not_compared") or ():
        quiet = False
        print(tr("  ! данные для шага «{a0}» есть только в одном из прогонов — "
                 "этот шаг и разделы не сравниваются", a0=names.get(step, step)))
    swapped = trend.get("index_sources")
    changed = trend.get("sources_changed") or {}
    if swapped:
        quiet = False
        print(tr("  ! индекс в прогонах взят из разных источников ({a0} → {a1}) — шаг "
                 "индекса и разделы не сравниваются",
                 a0=", ".join(swapped["before"]), a1=", ".join(swapped["after"])))
    elif changed:
        quiet = False
        print(tr("  ! источники индекса другие (добавлены: {a0}; убраны: {a1}) — "
                 "шаг индекса и разделы не сравниваются",
                 a0=", ".join(changed.get("added") or ()) or "—",
                 a1=", ".join(changed.get("removed") or ()) or "—"))
    for step in trend["steps"]:
        quiet = False
        print(tr("  {a0:<30} {a1:>6} → {a2:<6} ({a3:+d})",
                 a0=step["name"].strip(), a1=step["before"], a2=step["after"], a3=step["delta"]))
    for key, title in (("segments", tr("Новые разрывы по разделам: {a0}")),
                       ("ai_segments", tr("Новые разрывы ИИ-поиска по разделам: {a0}"))):
        part = trend.get(key) or {}
        if part.get("new_gaps"):
            quiet = False
            print("  ! " + title.format(a0=", ".join(part["new_gaps"])))
        for row in (part.get("rows") or [])[:limit]:
            if row["delta"] > 0:
                quiet = False
                print(tr("  {a0:<24} потеряно было {a1}, стало {a2} ({a3:+d})",
                         a0=row["segment"], a1=row["before"], a2=row["after"], a3=row["delta"]))
        if part.get("closed_gaps"):
            quiet = False
            if key == "ai_segments":
                print(tr("  ✓ разрыв ИИ-поиска закрыт: {a0}", a0=", ".join(part["closed_gaps"])))
            else:
                print(tr("  ✓ разрыв закрыт: {a0}", a0=", ".join(part["closed_gaps"])))
    for field, title in (("newly_not_indexed", tr("Выпали из индекса ({a0}):")),
                         ("newly_off_sitemap", tr("Выпали из sitemap ({a0}):"))):
        urls = trend.get(field) or []
        if urls:
            quiet = False
            print("  " + title.format(a0=len(urls)))
            for url in urls[:limit]:
                print(f"         {url}")
            if len(urls) > limit:
                print(tr("         … и ещё {a0}", a0=len(urls) - limit))
    back = len(trend.get("recovered") or ()) + len(trend.get("back_in_sitemap") or ())
    if back:
        quiet = False
        print(tr("  ✓ вернулись в индекс: {a0}, в sitemap: {a1}",
                 a0=len(trend.get("recovered") or ()), a1=len(trend.get("back_in_sitemap") or ())))
    bots = trend.get("bots") or {}
    if bots.get("gone"):
        quiet = False
        print(tr("  ! боты пропали из логов: {a0} — проверь robots.txt и защиту CDN",
                 a0=", ".join(bots["gone"])))
    if bots.get("appeared"):
        quiet = False
        print(tr("  боты появились в логах: {a0}", a0=", ".join(bots["appeared"])))
    if quiet:
        print(tr("  ничего не изменилось"))


def _print_crawlers(crawl: dict, ai_seg: dict = None, limit: int = 12) -> None:
    """Кто из ботов приходил, сколько страниц сайта открыл и где получил ошибку."""
    if not crawl:
        return
    print(tr("\nБоты по логам ({a0} строк):", a0=crawl["lines"]))
    period = crawl.get("period")
    if period:
        print(tr("  период лога: {a0} — {a1} (UTC)",
                 a0=period["first"].replace("T", " ")[:16],
                 a1=period["last"].replace("T", " ")[:16]))
    for row in crawl["bots"][:limit]:
        print(tr("  {a0:<20} {a1:<24} запросов {a2:>6}  страниц {a3:>5} из {a4}{a5}",
                 a0=row["name"], a1=tr(crawlers.PURPOSE_TITLE[row["purpose"]]),
                 a2=row["hits"], a3=row["pages"], a4=row["of"],
                 a5=tr("  ошибок на {a0} стр.", a0=row["errors"]) if row["errors"] else ""))
    errors = crawl.get("errors") or []
    ai_errors = [e for e in errors if e["purpose"] in crawlers.AI_PURPOSES]
    if ai_errors:
        print(tr("\nБоты ИИ-поиска получили ошибку на страницах, которые есть в сборке ({a0}):",
                 a0=len(ai_errors)))
        # Одна причина на много страниц — одна строка: 403 на всех двадцати
        # не нужно перечислять двадцать раз.
        grouped = {}
        for e in ai_errors:
            for status in e["statuses"]:
                grouped.setdefault((e["bot"], status), []).append(e["url"])
        for (bot, status), urls in sorted(grouped.items(), key=lambda kv: -len(kv[1])):
            print(tr("  {a0:<18} {a1}  на {a2} стр., например {a3}",
                     a0=bot, a1=status, a2=len(urls), a3=urls[0]))
    missing = crawl.get("ai_not_fetched") or []
    if missing:
        print(tr("\nИИ-поиск не открывал {a0} из {a1} страниц, пригодных к индексации.",
                 a0=len(missing), a1=crawl["publishable"]))
    if ai_seg and ai_seg.get("rows") and any(r["lost"] for r in ai_seg["rows"]):
        marked = {h["segment"] for h in ai_seg.get("highlighted") or []}
        shown = list(ai_seg.get("highlighted") or []) + [
            r for r in ai_seg["rows"] if r["segment"] not in marked]
        print(tr("  По разделам (открыто ИИ-поиском по сайту: {a0:.0%}):",
                 a0=ai_seg["site"]["coverage"]))
        for row in shown[:8]:
            flag = tr("  ← разрыв здесь") if row["segment"] in marked else ""
            print(tr("  {a3:<24} не открыто {a0:>4} из {a1:<5} открыто {a2:>4.0%}{a4}",
                     a0=row["lost"], a1=row["pages"], a2=row["coverage"],
                     a3=row["segment"], a4=flag))
    for note in crawl.get("notes") or ():
        print(f"  ! {note}")
    for name, row in sorted((crawl.get("verified") or {}).items()):
        if row["spoofed"]:
            print(tr("  ! {a0}: {a1} адрес(ов) не принадлежат оператору — {a2} запрос(ов) "
                     "исключены как подделка", a0=name, a1=row["spoofed"], a2=row["spoofed_hits"]))
        elif row["genuine"] and not row["unknown"]:
            print(tr("  ✓ {a0}: все {a1} адрес(ов) подтверждены", a0=name, a1=row["genuine"]))
        elif row["unknown"]:
            print(tr("  {a0}: не проверено {a1} адрес(ов) — оператор не публикует диапазоны",
                     a0=name, a1=row["unknown"]))


def _print_ai_referrals(referrals, limit: int = 8) -> None:
    """Люди, пришедшие из ИИ-ассистентов, — по реферу или utm_source (data/ai_referrers.json)."""
    if referrals is None:
        return
    if not referrals["total"]:
        print(tr("\nПереходов людей из ИИ-ассистентов по реферу в логах нет. Переходы из "
                 "приложений (ChatGPT, Алиса) часто приходят без referrer — их ловит поле "
                 "формы: indexgap analytics --form"))
        return
    print(tr("\nЛюди из ИИ-ассистентов (по реферу и utm_source): {a0} переход(ов)",
             a0=referrals["total"]))
    for row in referrals["assistants"][:limit]:
        print(f"  {row['name']:<20} {row['visits']:>6}")
    if referrals["pages"]:
        print(tr("  Страницы входа:"))
        for row in referrals["pages"][:limit]:
            print(f"  {row['visits']:>6}  {row['path']}")
    print(tr("  Это нижняя граница: переходы без referrer (приложение ChatGPT, Алиса) "
             "здесь не видны."))


def _print_map_referrals(referrals, limit: int = 8) -> None:
    """Люди с карт — по реферу веб-карты или utm_source из карточки (data/maps.json)."""
    if not referrals or not referrals["total"]:
        return
    print(tr("\nЛюди с карт (по реферу и utm_source): {a0} переход(ов)", a0=referrals["total"]))
    for row in referrals["maps"][:limit]:
        print(f"  {row['name']:<20} {row['visits']:>6}")
    if referrals["pages"]:
        print(tr("  Страницы входа:"))
        for row in referrals["pages"][:limit]:
            print(f"  {row['visits']:>6}  {row['path']}")
    print(tr("  Это нижняя граница: приложения карт обычно не передают referrer, а переход "
             "с google.com/maps без меток выглядит как поиск. Ссылки в карточках размечай "
             "UTM — indexgap maps --brand brand.json."))


def _print_sitemap_detail(funnel_result: dict, limit: int = 10) -> None:
    """
    Какие именно страницы расходятся с sitemap.

    «Потеряно 1» без адреса — не задание. Эти списки считались всегда, но
    жили только в JSON: в консоли стояло число, и искать страницу приходилось
    самому.
    """
    groups = (
        (funnel_result.get("missing_from_sitemap"),
         "missing"),
        (funnel_result.get("closed_in_sitemap"),
         "closed"),
        (funnel_result.get("stale_in_sitemap_urls")
         or ["https:" + k if k.startswith("//") else k
             for k in funnel_result.get("stale_in_sitemap") or ()],
         "stale"),
    )
    for urls, kind in groups:
        if not urls:
            continue
        if kind == "missing":
            title = tr("Открыты для индексации, а в sitemap их нет ({a0}):", a0=len(urls))
        elif kind == "closed":
            title = tr("Закрыты от индексации, а в sitemap стоят ({a0}) — sitemap просит "
                       "обойти то, что запрещено индексировать:", a0=len(urls))
        else:
            title = tr("В sitemap есть, а среди страниц сайта нет ({a0}):", a0=len(urls))
        print("\n" + title)
        for url in urls[:limit]:
            print(f"         {url}")
        if len(urls) > limit:
            print(tr("         … и ещё {a0}", a0=len(urls) - limit))


def _print_foreign(foreign: dict, limit: int = 10) -> None:
    """Что поисковик знает, а среди страниц сайта нет — по смыслу, а не списком."""
    other, missing, files = (foreign.get("other_hosts") or [],
                             foreign.get("missing") or [], foreign.get("files") or [])
    if other:
        # Самое важное: чужой хост в индексе — это чаще всего стенд, админка
        # или служебный сервис, которые не должны попадать в поиск вовсе.
        print(tr("\nПоисковик знает адреса на других хостах ({a0}):", a0=len(other)))
        for host, n in foreign.get("by_host", {}).items():
            print(f"  {n:>5}  {host}")
        print(tr("         → стенды, админки и служебные сервисы в поиске не нужны: "
                 "отдай на этих хостах X-Robots-Tag: noindex или закрой их входом. "
                 "Проверь каждый — выгрузка показывает прошлое, не текущее."))
    if missing:
        print(tr("\nПоисковик знает страницы, которых нет среди файлов сайта ({a0}):",
                 a0=len(missing)))
        for url in missing[:limit]:
            print(f"         {url}")
        print(tr("         → удалены или переименованы. Если у страницы был трафик — "
                 "перенаправь её 301 на ближайшую живую; если нет — 410 достаточно."))
    if files:
        print(tr("\nВ веб-выдаче есть файлы, а не страницы ({a0}) — обычно это "
                 "не беда, но стоит знать.", a0=len(files)))


def _print_live(live: dict) -> None:
    """Живой ответ: что уже в порядке, а что ещё ждёт руки."""
    done, todo, unknown = live["done"], live["todo"], live["unknown"]
    print(tr("\nПроверено вживую: {a0} из {a1} уже в порядке — перенаправлены, "
             "удалены или закрыты от индекса.", a0=len(done), a1=live["checked"]))
    if todo:
        print(tr("Требует действий:"))
        for item in todo:
            if item["kind"] == "host":
                why = tr("открыт для индексации: отвечает 200 без noindex. Страница входа тоже страница — закрой хост заголовком X-Robots-Tag: noindex")
            else:
                why = tr("отвечает {a0}, а среди файлов сайта её нет — локальная "
                         "сборка устарела или страница собирается не отсюда",
                         a0=item["status"])
            print(f"  {item['status']:>5}  {item.get('url') or item['key']}")
            print(f"         → {why}")
    if unknown:
        print(tr("Не удалось проверить ({a0}): нет ответа, сервер занят (429, 5xx) или редиректы не закончились.",
                 a0=len(unknown)))
    if live["total"] > live["checked"]:
        print(tr("Проверены первые {a0} из {a1}.", a0=live["checked"], a1=live["total"]))


def _print_citations(funnel_result: dict, limit: int = 10) -> None:
    """Что ИИ-ассистент берёт в ответы — и что берёт, хотя не должен бы."""
    top = funnel_result.get("cited_top") or []
    if not top:
        return
    counts = dict(top)
    closed = funnel_result.get("cited_closed") or []
    unknown = funnel_result.get("cited_unknown") or []
    if closed:
        # Важнее всего остального: страница закрыта от индекса, а ИИ продолжает
        # отдавать её как источник. Если закрыто по политике — это не про трафик.
        print(tr("\nЦитируется в ИИ-ответах, хотя закрыто от индекса ({a0}):",
                 a0=len(closed)))
        for url in sorted(closed, key=lambda u: -counts.get(u, 0))[:limit]:
            print(f"  {counts.get(url, 0):>6}  {url}")
        print(tr("         → страница убрана из поиска, но продолжает быть "
                 "источником ответов. Если закрыта сознательно — проверь, "
                 "устраивает ли это тебя; ассистент обновит выборку не сразу."))
    if unknown:
        print(tr("\nЦитируется, но такой страницы среди файлов сайта нет ({a0}):",
                 a0=len(unknown)))
        for key in unknown[:limit]:
            print(f"         {key}")
        print(tr("         → удалена, переименована или не попала в сборку. "
                 "Ответы ИИ ведут людей на неё до сих пор."))
    other = funnel_result.get("cited_other_hosts") or []
    if other:
        print(tr("\nЦитируется страница другого хоста ({a0}) — к этой сборке она не "
                 "относится:", a0=len(other)))
        for url in sorted(other, key=lambda u: -counts.get(u, 0))[:limit]:
            print(f"  {counts.get(url, 0):>6}  {url}")
    off_map = funnel_result.get("cited_not_in_sitemap") or []
    if off_map:
        print(tr("\nЦитируется, но в sitemap нет ({a0}):", a0=len(off_map)))
        for url in sorted(off_map, key=lambda u: -counts.get(u, 0))[:limit]:
            print(f"  {counts.get(url, 0):>6}  {url}")
        print(tr("         → ИИ нашёл и использует страницу, которую ты в sitemap "
                 "не отдаёшь. Если убрал сознательно — ничего делать не нужно."))
    print(tr("\nЧаще всего цитируется:"))
    for url, n in top[:limit]:
        print(f"  {n:>6}  {url}")


def cmd_plan(args):
    """Логика — indexgap.commands.plan; здесь — сводка разбора и JSON-файл."""
    from .commands import plan
    if args.json and args.write:
        # Чужой файл на месте разбора — отказ до того, как разложены заготовки.
        check_json_path(args.json)
    result = _call(plan.run, args)
    ctx = result.context
    audit = ctx["audit"]
    print(tr("Строк в датасете: {a0}", a0=audit['total']))
    print(tr("К генерации:      {a0}", a0=len(audit['keep'])))
    print(tr("Отбраковано:      {a0}", a0=len(audit['rejected'])))
    reasons = {}
    for r in audit["rejected"]:
        reasons[r["reason"]] = reasons.get(r["reason"], 0) + 1
    for reason, n in sorted(reasons.items(), key=lambda kv: -kv[1]):
        print(f"    {n:>5}  {reason}")
    for warning in audit["warnings"]:
        print(f"  ! {warning}")
    intents = Counter(item["intent"] for item in result["keep"])
    if audit["keep"]:
        # Подсказка, с чего начинать: страницы под покупку приводят клиентов.
        print(tr("Намерение запросов: покупка {a0}, выбор {a1}, информация {a2}, неясно {a3}",
                 a0=intents["transactional"], a1=intents["commercial"],
                 a2=intents["informational"], a3=intents[""]))
    if audit["near_synonyms"]:
        print(tr("\nОдин интент, разные формулировки (показаны первые 10 из {a0}):", a0=len(audit['near_synonyms'])))
        for a, b, _ in audit["near_synonyms"][:10]:
            print(f"    «{a}»  ↔  «{b}»")
        print(tr("    Оставлена первая. Если это разные страницы — поправь ключи."))

    if ctx["positions"] is not None:
        from . import trackers
        for line in trackers.render(ctx["positions"], ctx["position_gap"]):
            print(line)
        ranked = ctx["ranked"]
        if ranked:
            print(tr("  Под {a0} ключей из плана трекер уже видит страницу в топ-20 — новая "
                     "заготовка будет с ней конкурировать; сначала реши, усиливать ли "
                     "старую:", a0=len(ranked)))
            for row in ranked[:10]:
                print(f"    {trackers.item_line(row)}")

    if args.json:
        _write_json(args.json, {k: v for k, v in result.items() if k != "tasks"})
        print(tr("Разбор целиком: {a0}", a0=args.json))

    if not args.write:
        print(tr("\nЭто разбор без записи. Чтобы создать заготовки — добавь --write."))
        return 0
    tasks = result["tasks"]
    print(tr("\nСоздано заготовок: {a0} в {a1}", a0=len(tasks['written']), a1=args.out_dir))
    if tasks["skipped"]:
        print(tr("Пропущено (файл уже есть): {a0}", a0=len(tasks['skipped'])))
    for failure in tasks["failed"][:10]:
        print(f"  ! «{failure['keyword']}»: {failure['reason']}")
    if tasks["failed"]:
        print(tr("  Не записано строк: {a0}", a0=len(tasks['failed'])))
    if tasks["written"]:
        print(tr("Дальше: попроси агента заполнить их по брифу внутри каждого файла."))
    return result.exit_code


def _posix(path: str) -> str:
    """Путь для печатной команды: с `/` вместо `\\` в Windows."""
    return path.replace(os.sep, "/") if os.sep != "/" else path


def cmd_init(args):
    """Установка в проект: скиллы для агента и конфиг с тем, что отличает проект."""
    result = install.run(args.dir, site=args.site, content=args.content,
                         profile=args.profile, dataset=args.dataset,
                         force=args.force, agents=args.agents)
    d = result["detected"]

    print(tr("Проект: {a0}\n", a0=result['root']))
    print(tr("Что понято про проект:"))
    print(tr("  страницы   {a0}", a0=d['content'] or tr('НЕ НАЙДЕНЫ'))
          + (tr("   (угадано — проверь)") if d["content"] and d["content_guessed"] else ""))
    print(tr("  сайт       {a0}", a0=d['site'] or tr('НЕ НАЙДЕН — впиши в indexgap.json'))
          + (tr("   (угадано — проверь)") if d["site"] and d["site_guessed"] else ""))
    print(tr("  тип        {a0}   ({a1})", a0=d['profile'], a1=d['profile_why']))
    if d["dataset"]:
        print(tr("  датасет    {a0}", a0=d['dataset']))
    else:
        print(tr("  датасет    не найден — сверка фактов работать не будет"))

    print(tr("\nЧто установлено:"))
    for path in result["skills"]:
        print(f"  {path}")
    written = result["config_written"]
    print(f"  {os.path.basename(result['config'])}"
          + (tr("   (уже был, вписано из флагов: {a0})", a0=", ".join(written))
             if isinstance(written, list) else "" if written else tr("   (уже был, не тронут)")))
    if result["gitignore"]:
        print(tr("  .gitignore — дописаны служебные файлы"))
    if result["agents"]:
        print(tr("  {a0} — блок для Codex", a0=os.path.basename(result['agents'])))

    print(tr("\nСкиллы подхватит агент в этом проекте: Claude Code читает .claude/skills сам."))
    if not result["agents"]:
        print(tr("Если работаешь в Codex — добавь блок в AGENTS.md: `indexgap init --agents`"))

    if not d["site"] or not d["content"]:
        # Тупик закрывается готовой командой, а не советом «впиши куда-нибудь».
        if not d["content"]:
            print(tr("\n! Каталог со страницами найти не удалось."))
        if not d["site"]:
            print(tr("\n! Адрес сайта определить не удалось."))
        print(tr("  Назови их сам:"))
        print("  indexgap init --site " + (shlex.quote(d["site"].rstrip("/")) or "https://example.com")
              + " --content " + (shlex.quote(d["content"]) if d["content"]
                                 else tr("<каталог со страницами>")) + " --force")
        return 1

    print(tr("\nСледующая команда:"))
    # Каталог с пробелом (`./my pages`) без кавычек давал «unrecognized arguments».
    # Путь в команде — с прямыми слэшами: так его понимают и POSIX-оболочки,
    # и PowerShell, а `.\\my pages` в одинарных кавычках — только Windows.
    dataset = f" --dataset {shlex.quote(_posix(d['dataset']))}" if d["dataset"] else ""
    print(f"  indexgap check {shlex.quote(_posix(d['content']))} --site {shlex.quote(d['site'].rstrip('/'))}{dataset}")
    if args.key:
        key = install.new_indexnow_key()
        print(tr("\nНовый ключ IndexNow для ЭТОГО проекта: {a0}", a0=key))
        print(tr("  Он привязан к домену файлом в корне сайта. Ключ от другого проекта здесь не сработает — протокол ответит 403."))
        print(tr("  indexgap indexnow push {a0} --source manifest --site {a1} --key {a2} --write-key --key-dir <каталог публикации>", a0=shlex.quote(_posix(d['content'])), a1=shlex.quote(d['site'].rstrip('/')), a2=key))
    return 0


def cmd_portfolio(args):
    _check_report_pair(args.out)
    specs = portfolio.read_portfolio(args.portfolio)
    print(tr("Проектов в портфеле: {a0}", a0=len(specs)))
    results = []
    # Файлы отчётов проектов проверяются до работы, как --out у `check`: путь
    # из JSON портфеля затирал чужой файл, а «beta/x» и «beta x» давали одно
    # имя в --reports, и второй отчёт молча заменял первый.
    taken = {}
    key_of = lambda out: os.path.normcase(os.path.abspath(report_pair(out)[0]))
    for spec in specs:
        if not spec.get("out") and args.reports:
            stem, n = portfolio.report_name(spec["name"]), 1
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
        result = portfolio.run_one(spec)
        results.append(result)
        if result["error"]:
            print(f"  ✗ {spec['name']}: {result['error'].splitlines()[0]}")
            continue
        counts = result["counts"]
        line = tr("  · {a0:<20} {a1:>6} стр.  критично {a2:>4}  внимание {a3:>4}  [{a4}]", a0=spec['name'], a1=result['pages'], a2=counts.get('critical', 0), a3=counts.get('warning', 0), a4=result['profile'])
        if result.get("indexes"):
            line += tr("  индексы {a0}", a0=engines_map.summary_cell(result["indexes"]))
        print(line)

    patterns = portfolio.common_patterns(results)
    uniques = portfolio.unique_findings(results)

    page_patterns = [p for p in patterns if p.get("scope", "page") == "page"]
    site_patterns = [p for p in patterns if p.get("scope") == "site"]
    if page_patterns:
        print(tr("\nОбщие грабли на страницах (доля страниц проекта):"))
        # Критичное — в первую очередь: десяток сведений не должен вытеснять его.
        shown = sorted(page_patterns, key=lambda p: p["level"] != "critical")[:10]
        for p in shown:
            shares = ", ".join(f"{n} {p['detail'][n]['share']:.0%}" for n in p["projects"])
            mark = tr("  ← похоже на непонастроенный порог") if p.get("threshold_suspect") else ""
            print(tr("  {a0:<24} {a1} проекта: {a2}{a3}", a0=p['code'], a1=p['project_count'], a2=shares, a3=mark))
        if len(page_patterns) > len(shown):
            print(tr("         … и ещё {a0}", a0=len(page_patterns) - len(shown)))
        if any(p.get("threshold_suspect") for p in page_patterns):
            print(tr("    Порог, срабатывающий почти на всех страницах всех проектов, —\n    это вопрос к порогу, а не к страницам. Правится в indexgap.json\n    или профилем: `indexgap profiles`."))
    else:
        print(tr("\nНи одна страничная находка не повторилась в двух проектах."))
    if site_patterns:
        print(tr("\nОбщее в настройке сайтов:"))
        for p in site_patterns[:6]:
            print(f"  {p['code']:<24} {', '.join(p['projects'])}")

    path = report.build_portfolio(results, patterns, uniques,
                                  out_path=report_pair(args.out)[0])
    json_path = report_pair(args.out)[1]
    _write_json(json_path, {
        # Название профиля хранится русским ключом словаря, как и в HTML.
        "projects": [{k: (tr(v) if k == "profile_title" and v else v)
                      for k, v in r.items() if k != "issues"} for r in results],
        "patterns": patterns,
        "unique": uniques,
    })
    print(tr("\nСводный отчёт: {a0}\nДанные: {a1}", a0=path, a1=json_path))
    failed = [r for r in results if r["error"]]
    if failed:
        print(tr("Не проверено проектов: {a0}", a0=len(failed)))
    total_critical = sum((r.get("counts") or {}).get("critical", 0) for r in results)
    # Ни один проект не проверен — это ошибка, а не «всё хорошо», и без --strict.
    if results and len(failed) == len(results):
        return 2
    return 1 if (args.strict and (failed or total_critical)) else 0


def cmd_cite(args):
    """
    Замер цитируемости в ИИ-поиске.

    Единственная команда пакета, которой нужны ключи и деньги. Поэтому она
    по умолчанию ничего не отправляет: сначала показывает, кого и о чём
    спросит и сколько это будет стоить вызовов.
    """
    # Прогонов меньше одного не бывает: раньше `--runs -3` печаталось и
    # сохранялось как есть, хотя спрашивали по разу, а `--limit 0` всё равно
    # брал один вопрос.
    if args.runs < 1:
        raise SourceError(tr("--runs — число прогонов на вопрос, не меньше 1"))
    if args.limit < 1:
        raise SourceError(tr("--limit — сколько вопросов взять из семантики, не меньше 1"))
    project = apply_project_defaults(args)
    if getattr(args, "import_", None):
        return _cite_import(args)
    if getattr(args, "against", "") and getattr(args, "baseline", "") and \
            _scored(args.against) + _scored(args.baseline):
        return _cite_against(args)
    if getattr(args, "brave_site", ""):
        return _cite_brave_site(args)
    if getattr(args, "common_crawl", None) is not None:
        return _cite_common_crawl(args)
    if getattr(args, "facts", False) or (getattr(args, "targets", "")
                                         and "brave" not in (args.provider or ())):
        raise SourceError(tr("--facts и --targets работают с ответами: добавь "
                             "--import-answers answers/ (или --import-answers cite.json)"))
    baseline = cite.load_result(args.baseline) if getattr(args, "baseline", "") else None
    if getattr(args, "against", ""):
        if baseline is None:
            raise SourceError(tr("--against сравнивает с прошлым замером: добавь --baseline old.json"))
        _print_cite_compare(cite.compare(cite.load_result(args.against), baseline))
        return 0
    domain = args.domain or ""
    if not domain and getattr(args, "site", ""):
        domain = re.sub(r"^https?://", "", args.site).split("/")[0]
    if not domain:
        raise SourceError(
            tr("Не указан домен, по которому считать цитируемость.\n"
               "    --domain example.com, либо `site` в indexgap.json."))

    if args.prompts:
        prompts = cite.read_prompts(args.prompts)
    elif args.prompt:
        prompts = list(args.prompt)
    elif getattr(args, "dataset", ""):
        rows = _read_rows(args)
        prompts = cite.prompts_from_keywords(rows, args.keyword, args.limit)
        if prompts:
            print(tr("Вопросы взяты из семантики: {a0} шт.", a0=len(prompts)))
    else:
        prompts = []
    if not prompts:
        raise SourceError(
            tr("Не заданы вопросы. Цитируют в ответе на вопрос пользователя, "
               "а не на запрос о компании, поэтому вопросы нужны настоящие.\n"
               "    --prompts questions.txt, или --prompt \"…\" несколько раз,\n"
               "    или --dataset keywords.csv, чтобы взять их из семантики."))

    # Brave — поисковая выдача, а не ИИ: спрашивается только по имени
    # (`--provider brave`), а не «всеми, у кого есть ключ».
    serp = "brave" in (args.provider or ())
    every = "all" in (args.provider or ())
    if every:
        # `--provider all` — все ИИ-провайдеры, у кого есть ключ; остальные
        # пропускаются одной строкой, а не ошибкой. Brave сюда не входит: это
        # выдача, а не ответ ИИ, и спрашивается только по имени.
        chosen = sorted(cite.PROVIDERS)
    else:
        chosen = [p for p in (args.provider or cite.available()) if p != "brave"]
    unknown = [p for p in chosen if p not in cite.PROVIDERS]
    if unknown:
        raise SourceError(tr("Неизвестный провайдер: {a0}. Доступны: {a1}",
                             a0=", ".join(unknown),
                             a1=", ".join(sorted(cite.PROVIDERS))))
    ready = [p for p in chosen if p in cite.available()]
    if every and ready:
        note = cite.skipped_note(chosen)
        if note:
            print(note)
    if not ready and (chosen or not serp):
        print(tr("Ни одного ключа не найдено. Нужен хотя бы один:"), file=sys.stderr)
        for line in cite.missing_keys(chosen):
            print(f"  {line}", file=sys.stderr)
        print(tr("\n  Это единственная часть пакета, которой нужны ключи "
                 "и деньги. Всё остальное работает без них."), file=sys.stderr)
        print(tr("  Что подключено и где взять ключ: indexgap integrations"), file=sys.stderr)
        if not serp:
            return 2
    if serp and not brave.key():
        print(tr("Нет ключа Brave Search API: задай {a0}", a0=brave.ENV[0]), file=sys.stderr)
        return 2

    calls = len(prompts) * len(ready) * max(1, args.runs)
    print(tr("Домен: {a0}", a0=domain))
    if ready:
        print(tr("Спросим: {a0}", a0=", ".join(cite.PROVIDERS[p]["title"] for p in ready)))
        print(tr("Вопросов: {a0}   Прогонов на вопрос: {a1}   Всего вызовов: {a2}",
                 a0=len(prompts), a1=args.runs, a2=calls))
        for note in cite.notes_for(ready):
            print(f"  ! {note}")
    if serp:
        meta = brave.info()
        print(tr("Brave Search API: запросов {a0} (по одному на вопрос, топ-{a1}), около "
                 "${a2:.3f} — {a3} $ за 1000 запросов, {a4} $ бесплатных кредитов в месяц "
                 "(цена на {a5})", a0=len(prompts), a1=meta["max_count"],
                 a2=brave.cost(len(prompts)), a3=meta["price_usd_per_1000"],
                 a4=meta["monthly_credit_usd"], a5=meta["date"]))
        print(tr("  ! Brave — поисковая выдача, а не ответ ИИ: в отчёте «позиция в Brave», "
                 "отдельно от цитирований и рекомендаций."))

    # Путь проверяется до платных вызовов: раньше деньги тратились, а потом
    # результат выбрасывался, потому что файл «уже существует».
    if args.send:
        check_json_path(os.path.splitext(args.out)[0] + ".json")
    if not args.send:
        print(tr("\nЭто пробный прогон: ничего не отправлено. Чтобы спросить "
                 "по-настоящему — добавь --send. Вызовы платные, счёт придёт "
                 "на твои ключи."))
        for prompt in prompts[:10]:
            print(f"  · {prompt}")
        if len(prompts) > 10:
            print(tr("  … и ещё {a0}", a0=len(prompts) - 10))
        return 0

    done = {"n": 0}
    total = calls + (len(prompts) if serp else 0)

    def step(prompt, provider):
        done["n"] += 1
        print(f"  {done['n']}/{total}  {provider}", end="\r", flush=True)

    brand_cfg = _cite_brand(args, domain)
    if ready:
        result = cite.measure(prompts, domain, brand_cfg["brand"] if args.brand else "",
                              ready, args.runs,
                              cfg=(_project_config(project) or {}).get("cite"),
                              on_step=step)
    else:
        result = {"results": [], "errors": [], "domain": brand_cfg["domain"],
                  "brand": args.brand, "providers": [], "runs": args.runs,
                  "collected_via": "api", "answers": [], "notes": []}
    serp_result = brave.measure(prompts, brand_cfg, on_step=step) if serp else None
    print(" " * 40, end="\r")

    if ready:
        _print_cite_measure(result)
        from . import aeo_hosts
        result["host_types"] = aeo_hosts.breakdown(
            [[cite._host(u) for u in a.get("urls") or ()] for a in result["answers"]], brand_cfg)
        print("")
        for line in aeo_hosts.lines(result["host_types"], "api"):
            print(line)
    if serp_result is not None:
        result["brave"] = serp_result
        print("")
        for line in brave.report_lines(serp_result):
            print(line)
        if args.targets:
            from . import aeo_facts
            rows = aeo_facts.build_targets({"answers": brave.target_answers(serp_result)},
                                           brand_cfg,
                                           fetch=aeo_facts.fetch_page if args.fetch else None)
            for row in rows:
                row["source"] = "brave"
            aeo_facts.write_targets(rows, args.targets)
            serp_result["targets"] = {"path": args.targets, "count": len(rows)}
            print(tr("Цели: {a0} страниц → {a1}", a0=len(rows), a1=args.targets))

    if args.prompts and args.prompts.lower().endswith(".csv"):
        result["prompts_sha256"] = prompts_mod.read_prompts(args.prompts)["sha256"]
    if baseline is not None:
        before = baseline.get("prompts_sha256")
        if before and result.get("prompts_sha256") and before != result["prompts_sha256"]:
            path = os.path.splitext(args.out)[0] + ".json"
            _write_json(path, result)
            raise SourceError(tr("Замеры не сравнимы: набор вопросов разный (хеш prompts.csv "
                                 "{a0} → {a1}). Данные записаны в {a2}, сравнения нет.",
                                 a0=before[:12], a1=result["prompts_sha256"][:12], a2=path))
        result["baseline"] = dict(path=args.baseline, **cite.compare(result, baseline))
        _print_cite_compare(result["baseline"])
    path = os.path.splitext(args.out)[0] + ".json"
    _write_json(path, result)
    print(tr("\nДанные: {a0}", a0=path))
    return 0


def _cite_brand(args, domain: str) -> dict:
    """
    Бренд для замера: brand.json (с конкурентами) или просто имя. Домен
    из --domain дополняет brand.json, где его нет.
    """
    value = (args.brand or "").strip()
    own = prompts_mod.host(re.sub(r"^[a-z][a-z0-9+.-]*://", "", domain or "", flags=re.I))
    if value and (value.lower().endswith(".json") or os.path.isfile(value)):
        brand_cfg = prompts_mod.load_brand(value)
    else:
        brand_cfg = prompts_mod.normalize_brand({"brand": value or own or "-"}, "--brand")
    if own and not brand_cfg.get("domain"):
        brand_cfg["domain"] = own
    return brand_cfg


def _print_cite_measure(result: dict) -> None:
    """Сводная таблица по провайдерам и вопросы, где не процитировали ни разу."""
    table = result.get("summary_table") or cite.summary_table(result)
    print(tr("\nДоля прогонов, где домен попал в источники:"))
    print(f"  {tr('провайдер'):<18} {tr('способ'):<10} {tr('вопросов'):>9} "
          f"{tr('цитируют'):>14} {tr('называют'):>14} {tr('ошибок'):>7}")
    for row in table:
        title = cite.PROVIDERS.get(row["provider"], {}).get("title", row["provider"])
        cited = f"{row['cited']}/{row['runs']} ({row['cited_share']:.0%})"
        named = f"{row['brand_mentions']}/{row['runs']} ({row['mention_share']:.0%})"
        print(f"  {title:<18} {row['collected_via']:<10} {row['prompts']:>9} {cited:>14} "
              f"{named:>14} {row['failed']:>7}")

    weak = [r for r in result["results"] if r["cited"] == 0]
    if weak:
        print(tr("\nВопросы, где не процитировали ни разу: {a0} из {a1}",
                 a0=len(weak), a1=len(result["results"])))
        for row in weak[:8]:
            rivals = ", ".join(h for h, _ in row["top_competitors"][:3])
            print(f"  · [{row['provider']}] {row['prompt'][:60]}")
            if rivals:
                print(tr("      вместо вас: {a0}", a0=rivals))
    for line in result["errors"][:5]:
        print(f"  ! {line}")


def _cite_brave_site(args) -> int:
    """`cite --brave-site домен`: сколько страниц сайта Brave отдаёт по site:."""
    domain = prompts_mod.host(args.brave_site)
    if not domain:
        raise SourceError(tr("--brave-site: нужен домен, например example.com"))
    meta = brave.info()
    limit = int(meta["max_offset"]) + 1
    print(tr("Brave, site:{a0}: до {a1} запросов по {a2} результатов, не больше ${a3:.3f} "
             "({a4} $ за 1000 запросов, цена на {a5})", a0=domain, a1=limit,
             a2=meta["max_count"], a3=brave.cost(limit), a4=meta["price_usd_per_1000"],
             a5=meta["date"]))
    if not brave.key():
        print(tr("Нет ключа Brave Search API: задай {a0}", a0=brave.ENV[0]), file=sys.stderr)
        return 2
    path = os.path.splitext(args.out)[0] + ".json"
    if not args.send:
        print(tr("\nЭто пробный прогон: ничего не отправлено. Чтобы спросить "
                 "по-настоящему — добавь --send. Вызовы платные, счёт придёт "
                 "на твои ключи."))
        return 0
    check_json_path(path)
    found = brave.site(domain)
    for line in brave.site_lines(found):
        print(line)
    _write_json(path, {"results": [], "domain": domain, "brave_site": found})
    print(tr("\nДанные: {a0}", a0=path))
    return 0


def _cite_common_crawl(args) -> int:
    """`cite --common-crawl`: есть ли домен в последнем индексе Common Crawl."""
    value = args.common_crawl or getattr(args, "domain", "") or getattr(args, "site", "") or ""
    domain = prompts_mod.host(value)
    if not domain:
        raise SourceError(tr("--common-crawl: нужен домен — --common-crawl example.com, "
                             "--domain или site в indexgap.json"))
    from .aeo_facts import fetch_page
    data = entity.load()
    print(tr("Common Crawl: {a0} — бесплатные запросы к {a1} (список обходов и последний "
             "индекс), без ключа", a0=domain, a1=urlsplit(data["common_crawl"]["collinfo"]).netloc))
    found = entity.common_crawl(domain, fetch_page, data)
    if found["index"]:
        print(tr("  индекс: {a0}", a0=found["index"]))
    if found["status"] == "found":
        print(tr("  есть: {a0} снимков в выборке, например {a1}",
                 a0=len(found["captures"]), a1=found["captures"][0]["url"]))
    elif found["status"] == "?":
        print(tr("  не проверено: {a0} — это не «нет в индексе», повтори позже "
                 "(сервер индекса строго ограничивает частоту запросов)", a0=found["why"]))
    for level, where, code, message in entity.common_crawl_issues(found):
        print(f"  {level:<8} {code:<22} {where}  {message}")
    return 0


def _scored_data(path: str):
    """Разбор `cite --import-answers` из файла — или None, если это замер через API."""
    from .aeo_score import SCHEMA
    data = read_json_object(path)
    return data if data is not None and data.get("schema") == SCHEMA else None


def _scored(path: str) -> int:
    """1, если это разбор `cite --import-answers`, а не замер через API."""
    return int(_scored_data(path) is not None)


def _load_scored(path: str) -> dict:
    data = _scored_data(path)
    if data is None:
        raise SourceError(tr("{a0}: это не разбор `indexgap cite --import-answers`. Разбор ответов "
                             "сравнивается только с разбором, а замер через API — с замером.",
                             a0=path))
    return data


def _cite_against(args) -> int:
    from . import aeo_score
    diff = aeo_score.compare(_load_scored(args.against), _load_scored(args.baseline))
    _print_scored_compare(diff)
    return 0


def _print_scored_compare(diff: dict) -> None:
    names = {"recommended": tr("рекомендуют"), "mention": tr("называют"),
             "own_citation": tr("цитируют ваш сайт")}
    print(tr("\nС прошлого разбора (тот же prompts.csv, тот же способ сбора):"))
    if not diff["rows"]:
        print(tr("  сравнивать нечего: в одном из разборов нет заполненных цифр"))
    for row in diff["rows"]:
        (a, n1), (b, n2) = row["before"], row["after"]
        mark = (tr("заметно (p={a0:.2f})", a0=row["p"]) if row["notable"]
                else tr("в пределах шума"))
        print(tr("  [{a0}] {a1:<20} {a2}/{a3} → {a4}/{a5}  ({a6:+.0%})  {a7}",
                 a0=row["collected_via"], a1=names.get(row["metric"], row["metric"]),
                 a2=a, a3=n1, a4=b, a5=n2, a6=row["delta"], a7=mark))


def _cite_import(args) -> int:
    """
    Разбор готовых ответов: ничего не отправляется, ключи не нужны.

    Сеть трогается только с --fetch: для --targets, --facts на живом сайте
    и для проверки первого предложения своей процитированной страницы.
    """
    from . import aeo_import, aeo_score, aeo_facts
    if not args.prompts or not args.prompts.lower().endswith(".csv"):
        raise SourceError(tr("Для разбора ответов нужен набор вопросов: --prompts prompts.csv "
                             "(id, prompt, words, type, persona, country, branded). Без него "
                             "не понять, какой ответ на какой вопрос."))
    if not args.brand and not _default_brand(args, required=False):
        raise SourceError(tr("Для разбора ответов нужен бренд: --brand brand.json (или имя)."))
    brand = prompts_mod.load_brand(args.brand)
    if args.domain and not brand.get("domain"):
        brand["domain"] = prompts_mod.host(args.domain)
    prompt_set = prompts_mod.read_prompts(args.prompts)
    for problem in prompt_set["problems"]:
        print(f"  ! {problem}")
    raw = []
    for path in args.import_:
        loaded = aeo_import.load(path)
        vias = Counter(a.get("collected_via") for a in loaded["answers"])
        print(tr("{a0}: {a1}, ответов {a2}", a0=path, a1=loaded["format"],
                 a2=len(loaded["answers"]))
              + (tr("; способ сбора: {a0}", a0=", ".join(
                  f"{via} {n}" for via, n in sorted(vias.items()))) if vias else ""))
        for name in loaded["skipped"]:
            print(tr("  ! {a0} лежит вне папки движка и пропущен: нужен answers/<engine>/<id>.md",
                     a0=name))
        raw += loaded["answers"]
    out = os.path.splitext(args.out)[0] + ".json"
    kept = aeo_score.kept_lists(out)
    result = aeo_score.score(raw, prompt_set, brand, kept)

    if args.fetch:
        m = aeo_score.Matcher(brand)
        fetched = {}
        for r in result["answers"]:
            if r["cited_own"] and m.me not in r["named"]:
                for url in r["own_urls"][:3]:
                    if url not in fetched:
                        got = aeo_facts.fetch_page(url)
                        if got.get("status") == 200:
                            fetched[url] = ("named" if aeo_score.first_sentence_names(got["html"], m)
                                            else "not-named")
        if fetched:
            result["findings"] = aeo_score.issue_dicts(
                aeo_score.findings(result["answers"], m, fetched))

    if args.facts:
        if args.root:
            if not args.site:
                raise SourceError(tr("--facts с --root: нужен и --site https://…, чтобы у страниц "
                                     "были адреса"))
            pages = aeo_facts.pages_from_root(args.root, check_site_url(args.site))
        elif args.dataset:
            pages = aeo_facts.pages_from_rows(generate.read_dataset(args.dataset)["rows"])
        elif args.fetch and args.site:
            pages, errors = aeo_facts.pages_from_live(result, check_site_url(args.site))
            for line in errors[:5]:
                print(f"  ! {line}")
        else:
            raise SourceError(tr("--facts сверяет ответы с сайтом: укажи --root каталог сборки "
                                 "и --site, или --dataset, или --fetch и --site для живого сайта."))
        checked = aeo_facts.check_facts(result, pages, brand)
        result["facts"] = checked["facts"]
        result["findings"] += aeo_score.issue_dicts(checked["issues"])

    if args.targets:
        rows = aeo_facts.build_targets(result, brand,
                                       fetch=aeo_facts.fetch_page if args.fetch else None)
        aeo_facts.write_targets(rows, args.targets)
        result["targets"] = {"path": args.targets, "count": len(rows),
                             "groups": dict(Counter(r["group"] for r in rows))}

    refusal = None
    if args.baseline:
        try:
            result["baseline"] = dict(path=args.baseline,
                                      **aeo_score.compare(result, _load_scored(args.baseline)))
        except SourceError as exc:
            refusal = exc

    _write_json(out, result)
    md = os.path.splitext(out)[0] + ".md"
    write_file(md, aeo_score.markdown(result))

    lines = aeo_score.report_lines(result)
    print("")
    for line in lines:
        print(line)
    if result["unmatched"]:
        print(tr("\nНе привязаны к вопросам ({a0}): {a1}", a0=len(result["unmatched"]),
                 a1=", ".join(result["unmatched"][:8])))
    for line in result["bad_loss"]:
        print(tr("  ! loss «{a0}» — не из списка {a1}", a0=line,
                 a1=", ".join(aeo_score.LOSS)))
    unfilled = sum(1 for r in result["answers"]
                   if not r.get("branded") and r.get("recommended") is None)
    if unfilled:
        print(tr("\nСписки recommended не заполнены у {a0} ответов: прочитай ответ и впиши "
                 "бренды, которые он рекомендует, по порядку ([] — никого), и loss, если вас "
                 "среди них нет. Повторный запуск их сохранит.", a0=unfilled))
    if result["findings"]:
        print(tr("\nНаходки:"))
        for f in result["findings"][:20]:
            print(f"  {f['level']:<8} {f['code']:<22} {f['url']}  {f['message'][:160]}")
    if result.get("facts"):
        print(tr("\nФакты: неверных {a0}, совпало {a1}, нечем проверить {a2}",
                 a0=len(result["facts"]["wrong"]), a1=result["facts"]["confirmed"],
                 a2=len(result["facts"]["unverifiable"])))
    if result.get("targets"):
        print(tr("Цели: {a0} страниц → {a1}", a0=result["targets"]["count"], a1=args.targets))
        if not args.fetch:
            print(tr("  страницы не скачивались: добавь --fetch, чтобы узнать, есть ли на них вы "
                     "и конкуренты"))
    if result.get("baseline"):
        _print_scored_compare(result["baseline"])
    print(tr("\nДанные: {a0}\nОтчёт: {a1}", a0=out, a1=md))
    if refusal is not None:
        raise refusal
    return 0


def cmd_prompts(args) -> int:
    """Проверка набора вопросов и памятка для ручного сбора ответов."""
    prompt_set = prompts_mod.read_prompts(args.csv)
    for problem in prompt_set["problems"]:
        print(f"  ! {problem}")
    if args.action == "pack":
        engines = [e.strip() for e in args.engines.split(",") if e.strip()] \
            or list(prompts_mod.DEFAULT_ENGINES)
        text = prompts_mod.pack(prompt_set, engines)
        write_file(args.out, text)
        print(tr("Памятка: {a0} — вопросов {a1}", a0=args.out, a1=len(prompt_set["rows"])))
        return 0
    brand = prompts_mod.load_brand(args.brand) if args.brand else None
    words = [w.strip() for w in args.category_words.split(",") if w.strip()]
    issues = prompts_mod.lint(prompt_set, brand, words)
    discovery = sum(1 for r in prompt_set["rows"] if not r["branded"])
    print(tr("Вопросов: {a0}, без бренда {a1}, с брендом {a2}",
             a0=len(prompt_set["rows"]), a1=discovery, a2=len(prompt_set["rows"]) - discovery))
    if not brand:
        print(tr("  ! без --brand не проверено, нет ли бренда в вопросах без бренда"))
    if not words and not (brand or {}).get("category_words"):
        print(tr("  ! без --category-words не проверено, нет ли слов категории в вопросах "
                 "словами покупателя"))
    for level, where, code, message in issues:
        print(f"  {level:<8} {code:<28} {where}  {message}")
    if not issues:
        print(tr("Находок нет."))
    critical = sum(1 for i in issues if i[0] == "critical")
    return 1 if (args.strict and critical) else 0


def _print_cite_compare(diff: dict, limit: int = 10) -> None:
    """Сравнение с прошлым замером: заметное — отдельно от шума."""
    print(tr("\nС прошлого замера:"))
    if diff.get("domain_changed"):
        print(tr("  ! домен в замерах разный — сравнение почти ничего не значит"))
    if not diff["providers"]:
        print(tr("  общих пар «вопрос × провайдер» нет — сравнивать нечего"))
    for row in diff["providers"]:
        (a, n1), (b, n2) = row["before"], row["after"]
        mark = (tr("заметно (p={a0:.2f})", a0=row["p"]) if row["notable"]
                else tr("в пределах шума"))
        title = cite.PROVIDERS.get(row["provider"], {}).get("title", row["provider"])
        print(tr("  {a0:<18} {a1}/{a2} → {a3}/{a4}  ({a5:+.0%})  {a6}",
                 a0=title, a1=a, a2=n1, a3=b, a4=n2, a5=row["delta"], a6=mark))
        if row["competitors_new"]:
            print(tr("      новые среди источников: {a0}", a0=", ".join(row["competitors_new"][:5])))
        if row["competitors_gone"]:
            print(tr("      пропали из источников: {a0}", a0=", ".join(row["competitors_gone"][:5])))
    notable = [r for r in diff["rows"] if r["notable"]]
    if notable:
        print(tr("  Вопросы с заметным сдвигом:"))
        for r in sorted(notable, key=lambda r: -abs(r["delta"]))[:limit]:
            print(f"    {r['delta']:+.0%}  [{r['provider']}] {r['prompt'][:60]}")
    elif diff["rows"]:
        print(tr("  Ни по одному вопросу сдвиг не выходит за шум: прогонов на вопрос мало. "
                 "Больше --runs — меньше шума."))
    if diff["only_now"] or diff["only_before"]:
        print(tr("  Не сравнивались — есть только в одном замере: новых {a0}, убранных {a1}",
                 a0=len(diff["only_now"]), a1=len(diff["only_before"])))


def cmd_crawlers(args):
    """Визиты ботов из Cloudflare Logpush, Ahrefs Bot Analytics или лога: по индексам."""
    from .publish import indexable
    if args.days < 1:
        raise SourceError(tr("--days — число дней окна, от 1."))
    if args.root and not args.site:
        raise SourceError(tr("Каталог сборки задан, а адреса сайта нет: добавь --site "
                             "https://… — страницы сравниваются с выгрузкой по полным адресам."))
    data = crawl_import.read(args.fmt, args.files, site=args.site or "")
    pages, pages_from = None, ""
    if args.sitemap:
        sm = doctor.read_sitemaps(args.sitemap)
        if not sm["urls"] and sm["errors"]:
            raise SourceError(tr("sitemap не прочитан: {a0}", a0=sm["errors"][0]))
        pages, pages_from = sm["urls"], "sitemap"
    elif args.root:
        site = check_site_url(args.site)
        loaded, problems = load_pages(args.root, site, jobs=default_jobs())
        for problem in problems:
            print(f"  ! {problem}")
        if not loaded:
            raise SourceError(tr("В {a0} нет ни одной страницы (.html, .htm, .md, .markdown).",
                                 a0=args.root))
        pages, pages_from = [p.url for p in loaded if indexable(p)], "build"
    result = crawl_import.report(data["rows"], pages, days=args.days)
    _print_crawler_import(data, result, pages_from)
    if args.out:
        crawl_import.write_csv(data["rows"], args.out)
        print(tr("Общие строки (date, bot, url, status): {a0}", a0=args.out))
    if args.json:
        payload = {"format": data["format"], "files": data["files"],
                   "spoofed": data["spoofed"], "pages_from": pages_from,
                   **{k: v for k, v in result.items() if k != "issues"},
                   "issues": _serialize_issues(result["issues"])}
        _write_json(args.json, payload)
        print(tr("Данные: {a0}", a0=args.json))
    return 0


def _print_crawler_import(data: dict, result: dict, pages_from: str) -> None:
    visits = sum(r.get("visits", 1) for r in data["rows"])
    print(tr("Выгрузка: {a0}; файлов {a1}, визитов известных ботов {a2}",
             a0=tr(crawl_import.FORMAT_TITLE[data["format"]]), a1=len(data["files"]), a2=visits))
    for part in data["files"]:
        if part.get("unread"):
            print(tr("  ! {a0}: {a1} строк(и) не прочитаны — не тот формат или нет нужных полей",
                     a0=part["path"], a1=part["unread"]))
        if part.get("unknown_bots"):
            print(tr("  ! {a0}: боты не из реестра indexgap/data/bots.json не считаются: {a1}",
                     a0=part["path"], a1=", ".join(part["unknown_bots"])))
    if data.get("spoofed"):
        print(tr("  Ahrefs пометил {a0} запрос(ов) как поддельные (spoofed) — они не считаются.",
                 a0=data["spoofed"]))
    if data["format"] == "ahrefs-bot":
        print(tr("  Строка Ahrefs — сумма запросов бота к странице за период выгрузки, дата — "
                 "последний запрос; кода ответа в ней нет."))
    if result["end"]:
        print(tr("\nВизиты по индексам за {a0} дн.: {a1} — {a2}",
                 a0=result["days"], a1=result["start"], a2=result["end"]))
        for row in result["indexes"]:
            bots = ", ".join(f"{b['name']} {b['visits']}" for b in row["bots"][:3])
            errors = tr(", с ошибкой {a0}", a0=row["errors"]) if row["errors"] else ""
            print(tr("  {a0:<12} {a1:>7} визит(ов), {a2:>5} стр.{a3}  ({a4})",
                     a0=row["index"], a1=row["visits"], a2=row["pages"], a3=errors, a4=bots))
        if result["no_visits"]:
            print(tr("  Нет визитов: {a0}", a0=", ".join(result["no_visits"])))
    if result["undated_visits"]:
        print(tr("  ! {a0} визит(ов) без даты — в окно они не попали", a0=result["undated_visits"]))
    never = result["ai_never_crawled"]
    if never is None:
        print(tr("\nСписок страниц не задан: с --sitemap или каталогом сборки и --site отчёт "
                 "назовёт страницы, которых боты ИИ не получали (ai-never-crawled)."))
        return
    source = "sitemap" if pages_from == "sitemap" else tr("сборка")
    print(tr("\nБоты ИИ-поиска и ассистенты по запросу человека не получили ни разу {a0} из "
             "{a1} страниц ({a2}):", a0=len(never), a1=result["pages"], a2=source))
    for url in never[:20]:
        print(f"  ai-never-crawled  {url}")
    if len(never) > 20:
        print(tr("  … и ещё {a0} — полный список в --json-out", a0=len(never) - 20))
    if not result["ai_visits"]:
        print(tr("  ! в выгрузке нет ни одного визита бота ИИ-поиска или ассистента — проверь "
                 "robots.txt, защиту CDN (doctor --probe-bots) и то, что выгрузка их включает"))


def cmd_markets(args):
    """Логика — indexgap.commands.markets; здесь — таблица или JSON."""
    from .commands import markets as command
    result = _call(command.run, args)
    ctx = result.context
    codes, bad, path = ctx["codes"], ctx["unknown"], ctx["config"]
    if bad:
        print(f"  ! {markets.unknown_note(bad)}")
    if not codes:
        print(tr("Рынки не заданы: --market RU,KZ или \"markets\": [\"RU\", \"KZ\"] в "
                 "indexgap.json. Известны: {a0}", a0=", ".join(markets.known())))
        return result.exit_code
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    data, rows, countries = ctx["data"], result["consoles"], result["markets"]
    if path:
        print(tr("Рынки из {a0}: {a1}", a0=path, a1=", ".join(codes)))
    print(tr("Доли поиска — {a0}; месяц указан у каждой страны. Это справка о том, где "
             "ищут люди, а не прогноз трафика сайта.", a0=data.get("source", "")))
    for c in countries:
        print(f"\n{c['code']} — {c['name']} ({c['date']})")
        if c.get("note"):
            print(f"  {'~ ' if c.get('approx') else ''}{c['note']}")
        for e in c["engines"]:
            info = markets.index_info(e["index"])
            console = info.get("console") or tr("своей консоли нет")
            via = (tr(" (индекс {a0})", a0=info["title"])
                   if e["index"] != e["engine"] else "")
            print(f"  {e['title']:<12} {e['label'] + '%':>8}  {console}{via}")
    required = [r for r in rows if r["required"]]
    optional = [r for r in rows if not r["required"]]
    print(tr("\nОбязательные консоли (у индекса от {a0}% поиска хотя бы на одном рынке):",
             a0=markets.fmt(result["threshold"])))
    for r in required:
        where = ", ".join(f"{m['code']} {m['label']}%" for m in r["markets"])
        print(f"  {r['console']:<32} {where}")
        print(tr("      {a0} — в doctor: --indexed {a1}=файл", a0=r["url"],
                 a1=r["export"] or r["index"]))
    if optional:
        print(tr("По желанию: {a0}", a0=", ".join(r["console"] for r in optional)))
    print(tr("\nГде ИИ-ответы берут страницы (поверхность → индекс):"))
    for group in result["surfaces"]:
        names = ", ".join(s["surface"] + (tr(" (частично)") if s["partial"] else "")
                          for s in group["surfaces"])
        print(f"  {group['title']}: {names}")
        for s in group["surfaces"]:
            if s["note"]:
                print(f"      {s['surface']}: {s['note']}")
    if "wordstat" in result:
        print(tr("\nСпрос: {a0}", a0=sources.wordstat_note()))
    print(tr("\nВ doctor те же рынки задаются полем \"markets\" в indexgap.json: появится "
             "блок «Не-Google слой» и находка market-engine-missing, если выгрузки нужной "
             "консоли в прогоне нет."))
    return 0


def cmd_engines(args):
    """Логика — indexgap.commands.engines; здесь — таблица или JSON."""
    from .commands import engines as command
    result = _call(command.run, args)
    results = result.context["results"]
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, default=sorted))
        return 0
    for r in results:
        if r.get("error"):
            print(f"  ✗ {r['name']}: {r['error'].splitlines()[0]}")
            continue
        engines_map.print_table(r, r.get("name") or "")
        for level, _where, code, message in r["issues"]:
            print(f"  {'!' if level == 'warning' else '·'} {code}: {message}")
        print()
    if not any(r.get("sources") for r in results if not r.get("error")):
        print(tr("Фактов в прогоне нет: добавь --indexed, --doctor, --logs, --visits или "
                 "--cite. Без них цвет говорит только о том, чего не известно."))
    return result.exit_code


def cmd_analytics(args) -> int:
    """Готовые настройки для учёта переходов из ИИ-ассистентов. Ничего не отправляет."""
    parts = tuple(name for name in ("ga4", "metrika", "form") if getattr(args, name, False)) \
        or ("ga4", "metrika", "form")
    lang = args.form_lang or ("ru" if i18n.get_lang() == "ru" else "en")
    result = analytics.build(parts, form_lang=lang)
    lines = analytics.render(result)
    for line in lines:
        print(line)
    if args.out:
        if args.out.lower().endswith(".json"):
            write_file(args.out, json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        else:
            write_file(args.out, "\n".join(lines) + "\n")
        print(tr("Записано: {a0}", a0=args.out))
    return 0


def cmd_listings(args) -> int:
    """Чек-лист каталогов. Сеть — только с --fetch и только по адресам из brand.json."""
    _default_brand(args)
    brand = prompts_mod.load_brand(args.brand)
    data = listings.load()
    only = [g.strip() for g in args.only.split(",") if g.strip()]
    rows, skipped = listings.checklist(data, only)
    urls = listings.brand_listings(args.brand)
    from .aeo_facts import fetch_page
    result = listings.run(brand, data, rows, urls, fetch=fetch_page if args.fetch else None)
    low, high = (list(data.get("enough") or (10, 20)) + [10, 20])[:2]
    print(tr("Каталоги и площадки для «{a0}» (справочник от {a1})",
             a0=brand["brand"], a1=data.get("date", "")))
    print(tr("  ! Больше {a0}–{a1} каталогов на домен не нужно: массовую регистрацию в "
             "низкокачественных каталогах Google относит к ссылочному спаму. Выбирай те, "
             "где тебя ищут покупатели.", a0=low, a1=high))
    for group, title in listings.GROUPS:
        mine = [r for r in result if r["group"] == group]
        if not mine:
            continue
        print(f"\n{tr(title)}")
        for row in mine:
            link = tr(listings.LINK.get(row["link"], listings.LINK["unverified"]))
            if row["checked"]:
                link += tr(" (проверено {a0})", a0=row["checked"])
            note = tr(listings.NOTES[row["note"]]) if row["note"] in listings.NOTES else ""
            state = ""
            if args.fetch:
                state = f"[{tr(listings.STATUS[row['status']])}] "
            print(f"  {state}{row['name']:<28} {link}" + (f"; {note}" if note else "")
                  + (f"  {row['url']}" if row["url"] else ""))
            for page in row["pages"]:
                why = f" — {page['why']}" if page["status"] == "?" and page["why"] else ""
                print(f"      {tr(listings.STATUS[page['status']])}: {page['url']}{why}")
    if skipped:
        print(tr("\nНе предлагаются:"))
        for entry in skipped:
            note = tr(listings.NOTES[entry["note"]]) if entry.get("note") in listings.NOTES else ""
            print(f"  {entry['name']}" + (f" — {note}" if note else ""))
    if args.fetch and not any(r["listing_urls"] for r in result):
        print(tr("\nПроверять нечего: в brand.json нет listings — адресов карточек или страниц "
                 "каталогов, например \"listings\": {\"SaaSHub\": \"https://…\"}."))
    elif not args.fetch and urls:
        print(tr("\nАдреса из listings не скачивались: добавь --fetch, чтобы проверить, "
                 "есть ли на них бренд."))
    unread = sum(1 for r in result for p in r["pages"] if p["status"] == "?")
    if unread:
        print(tr("  Не прочитано страниц: {a0} — это не «нет»: откройте их сами.", a0=unread))
    print(tr("\nСходятся ли факты о бренде в профилях (Crunchbase, Wikidata, отзывы, карты) — "
             "indexgap entity."))
    if args.out:
        listings.write_csv(result, args.out)
        print(tr("Чек-лист: {a0}", a0=args.out))
    return 0


def cmd_domain_check(args) -> int:
    """Домен перед покупкой. Сеть — только с --fetch, только архив Wayback Machine."""
    data = domaincheck.load()
    domains = []
    for value in args.domains:
        name = domaincheck.normalize_domain(value)
        if name not in domains:
            domains.append(name)
    samples = args.samples or data["samples"]["default"]
    if not data["samples"]["min"] <= samples <= data["samples"]["max"]:
        raise SourceError(tr("--samples: от {a0} до {a1}", a0=data["samples"]["min"],
                             a1=data["samples"]["max"]))
    for flag, value in (("--from", args.since), ("--to", args.until)):
        if value and not re.fullmatch(r"\d{4,14}", value):
            raise SourceError(tr("{a0}: дата цифрами, от ГГГГ до ГГГГММДДччммсс", a0=flag))
    if args.delay < 0:
        raise SourceError(tr("--delay: не меньше нуля"))
    links = {}
    for entry in args.links or []:
        name, _, path = entry.rpartition("=") if "=" in entry else ("", "", entry)
        if name:
            name = domaincheck.normalize_domain(name)
        elif len(domains) == 1:
            name = domains[0]
        else:
            raise SourceError(tr("--links для нескольких доменов пишется как ДОМЕН=файл.csv"))
        if name not in domains:
            raise SourceError(tr("--links: домена {a0} нет среди проверяемых", a0=name))
        links[name] = domaincheck.read_links(path)
    project = domaincheck.project_topic(args.project, args.topic, data["topic"]["terms"])
    if not project:
        raise SourceError(tr("Тема проекта пуста: в {a0} нет ни category_words, ни страниц с "
                             "заголовками. Добавь --topic \"слова темы\".", a0=args.project))
    if not args.fetch and not args.offline:
        print(tr("Сеть не трогалась. С --fetch будут запрошены (пауза {a0} с между "
                 "запросами, User-Agent пакета):", a0=args.delay or data["delay_seconds"]))
        for name in domains:
            print(f"  {domaincheck.cdx_url(name, args.since, args.until, data)}")
            print(tr("    и до {a0} снимков главной в сыром виде (id_)", a0=samples))
        print(tr("Или --cdx-file с сохранённым ответом CDX (output=json)."))
        return 0
    fetcher = None
    if args.fetch:
        fetcher = domaincheck.Fetcher(args.delay or data["delay_seconds"], data["timeout_seconds"])
    results = []
    for name in domains:
        snapshots = {}
        if fetcher is not None:
            status, body, error = fetcher.get(domaincheck.cdx_url(name, args.since, args.until, data))
            if status != 200:
                raise SourceError(tr("CDX API для {a0} не ответил: {a1}", a0=name,
                                     a1=error or f"HTTP {status}"))
            rows = domaincheck.parse_cdx(domaincheck.decode(body), name)
            for row in domaincheck.sample(rows, samples):
                code, page, _ = fetcher.get(domaincheck.snapshot_url(row, data))
                if code == 200 and page:
                    snapshots[row["timestamp"]] = domaincheck.decode(page)
            if args.save:
                _save_domain(args.save, name, body, snapshots)
        else:
            rows = domaincheck.offline_rows(args.offline, name, len(domains) > 1)
            snapshots = domaincheck.offline_snapshots(
                args.snapshots or (args.offline if os.path.isdir(args.offline) else ""), name, rows)
        results.append(domaincheck.check(name, project, rows, snapshots, links.get(name),
                                         samples, data))
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0
    for result in results:
        _print_domain(result)
    print(tr("\nПолитика Google: «expired domain abuse» — покупка истёкшего домена, чтобы "
             "поднять в поиске малополезный контент на его прошлой репутации, — спам. "
             "Продолжать тему прошлого сайта для людей можно. {a0}", a0=data["policy_url"]))
    print(tr("Только публичные данные архива: ничего не куплено и никуда не отправлено."))
    return 0


def _save_domain(directory: str, name: str, body: bytes, snapshots: dict) -> None:
    # Имена безопасны: домен проверен `normalize_domain`, метка времени — цифры.
    os.makedirs(os.path.join(directory, name), exist_ok=True)
    write_file(os.path.join(directory, f"{name}.json"), body)
    for ts, page in snapshots.items():
        write_file(os.path.join(directory, name, f"{ts}.html"), page)


def _print_domain(result: dict) -> None:
    hist = result["history"]
    print(f"\n{result['domain']}")
    if hist["count"]:
        print(tr("  Архив: {a0} снимков главной (не чаще одного в месяц), с {a1} по {a2}",
                 a0=hist["count"], a1=hist["first"], a2=hist["last"]))
        print("    " + ", ".join(f"{y}: {n}" for y, n in hist["years"].items()))
        for gap in hist["gaps"]:
            print(tr("    провал {a0} мес.: {a1} → {a2}", a0=gap["months"], a1=gap["from"],
                     a2=gap["to"]))
    else:
        print(tr("  Архив: снимков главной нет"))
    for snap in result["snapshots"]:
        if snap["status"] != "ok":
            print(tr("  {a0}  не прочитан  {a1}", a0=snap["date"], a1=snap["url"]))
            continue
        lang = snap["text_lang"] or snap["lang"] or "?"
        print(f"  {snap['date']}  [{lang}]  {snap['title'][:90] or '—'}")
        if snap["text"]:
            print(f"      {snap['text'][:140]}")
    topic = result["topic"]
    print(tr("  Совпадение темы с проектом: {a0} ({a1}% веса слов проекта)",
             a0=tr(domaincheck.TOPIC[topic["level"]]), a1=round(100 * topic["share"])))
    if result["links"] is None:
        print(tr("  Ссылки: выгрузки нет (--links) — spam-anchors и link-spike не проверялись"))
    for finding in result["findings"]:
        print(f"  [{finding['level']}] {finding['code']}: {finding['message']}")
    print(tr("  Вердикт: {a0} — {a1}", a0=result["verdict"],
             a1=tr(domaincheck.VERDICTS[result["verdict"]])))
    for reason in result["reasons"]:
        print(f"    • {reason}")


def cmd_ctr_gap(args) -> int:
    """CTR ниже кривой самого сайта. Без сети: только выгрузки и сборка."""
    import datetime
    when = None
    if args.compare:
        try:
            when = datetime.date.fromisoformat(args.compare.strip())
        except ValueError:
            raise SourceError(tr("--compare {a0}: нужна дата вида 2026-11-03.", a0=args.compare))
    if args.out:
        check_json_path(args.out)       # до разбора, а не после него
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
    for line in ctr_gap.render(result, loaded, comparison):
        print(line)
    demand = None
    if pages:
        # Спрос без страницы: намерения запросов против типов страниц сборки.
        demand = pagetypes.demand_without_page(loaded["records"], list(pages.values()),
                                               site=args.site or "")
        for line in pagetypes.render_demand(demand):
            print(line)
    position_gap = None
    if args.positions:
        from . import trackers
        tracked = trackers.load(args.positions)
        queries = {gsc.norm_query(r["query"]) for r in loaded["records"] if r["query"]}
        position_gap = trackers.gap(tracked["rows"], pages=pages or None,
                                    site=args.site or "", queries=queries or None)
        for line in trackers.render(tracked, position_gap):
            print(line)
        position_gap = {"files": tracked["files"], **position_gap}
    if not pages:
        print(tr("\nСборка не передана: title и description в ctr_targets.csv пустые. "
                 "Добавь --dir ./public --site https://…"))
    if args.targets:
        ctr_gap.write_targets(result["targets"], args.targets)
        print(tr("Цели для правки сниппетов: {a0}", a0=args.targets))
    if args.out:
        data = {"curve": result["levels"], "targets": result["targets"],
                "issues": _serialize_issues(result["issues"]),
                "curve_ref": result["curve_ref"], "compare": comparison,
                "demand_without_page": demand, "positions": position_gap,
                "min_impressions": result["min_impressions"], "min_rows": result["min_rows"],
                "lost_clicks_note": "model: impressions * (bucket median CTR - CTR)"}
        # Запросы из Search Console — данные владельца сайта: чужой файл не
        # затирается, а запись атомарная, как у остальных отчётов.
        _write_json(args.out, data)
        print(tr("Записано: {a0}", a0=args.out))
    return 0
def cmd_entity(args) -> int:
    """Профили бренда вне сайта и сверка фактов. Сеть — только с --fetch."""
    if getattr(args, "common_crawl", None) is not None:
        if not args.common_crawl:
            brand_file = _default_brand(args, required=False)
            domain = (prompts_mod.load_brand(brand_file).get("domain") if brand_file else "")
            args.common_crawl = (domain[0] if isinstance(domain, (list, tuple)) and domain
                                 else domain) or ""
        return _cite_common_crawl(args)
    _default_brand(args)
    brand = prompts_mod.load_brand(args.brand)
    data = entity.load()
    mine = entity.brand_entity(args.brand, data)
    from .aeo_facts import fetch_page
    result = entity.run(brand, data, mine, fetch=fetch_page if args.fetch else None)
    print(tr("Профили «{a0}» вне сайта (справочник от {a1})",
             a0=brand["brand"], a1=data.get("date", "")))
    if mine["facts"]:
        print(tr("Факты из brand.json: {a0}", a0="; ".join(
            f"{tr(entity.FACTS[k])}: {', '.join(v)}" for k, v in mine["facts"].items() if v)))
    else:
        print(tr("  ! В brand.json нет facts — сверять нечего, кроме названия. Пример: "
                 "\"facts\": {\"founded\": 2019, \"phone\": \"+1 …\", \"prices\": [\"$29\"]}"))
    for group, title in entity.GROUPS:
        mine_rows = [r for r in result["rows"] if r["group"] == group]
        if not mine_rows:
            continue
        print(f"\n{tr(title)}")
        for row in mine_rows:
            state = tr(entity.STATUS.get(row["status"], ""))
            extra = []
            if row["note"] in entity.NOTES:
                extra.append(tr(entity.NOTES[row["note"]]))
            if row["listings"]:
                extra.append(tr("каталог — в indexgap listings"))
            if row["markets"]:
                extra.append(tr("рынки: {a0}", a0=", ".join(row["markets"])))
            print((f"  [{state}] {row['name']:<26}" + (f" {'; '.join(extra)}" if extra else ""))
                  .rstrip())
            for url in row["profile_urls"]:
                if not row["pages"]:
                    print(f"      {url}")
            for page in row["pages"]:
                why = f" — {page['why']}" if page["status"] == "?" and page["why"] else ""
                print(f"      {tr(entity.STATUS[page['status']])}: {page['url']}{why}")
                for fact, state, theirs, ours in page["facts"]:
                    print(f"        {tr(entity.FACTS[fact])}: {tr(entity.STATUS[state])} "
                          f"({theirs or '—'} / {ours or '—'})")
    has_urls = any(r["profile_urls"] for r in result["rows"])
    if not has_urls:
        print(tr("\nАдресов профилей в brand.json нет: добавь \"profiles\": {\"crunchbase\": "
                 "\"https://…\", \"wikidata\": \"Q…\"}, чтобы сверить факты с --fetch."))
    elif not args.fetch:
        print(tr("\nПрофили не скачивались: добавь --fetch, чтобы сверить факты на них с "
                 "brand.json."))
    unread = sum(1 for r in result["rows"] for p in r["pages"] if p["status"] == "?")
    if unread:
        print(tr("  Не прочитано страниц: {a0} — это не расхождение: откройте их сами.",
                 a0=unread))
    if result["issues"]:
        print(tr("\nНаходки:"))
        for level, where, code, message in result["issues"]:
            print(f"  {level:<8} {code:<22} {where}  {message}")
    print(tr("\nКаталоги и обзорные площадки для ссылок и упоминаний — indexgap listings."))
    if args.out:
        payload = {"brand": brand["brand"], "date": data.get("date", ""),
                   "facts": mine["facts"], "profiles": result["rows"],
                   "findings": [{"level": lv, "url": u, "code": c, "message": m}
                                for lv, u, c, m in result["issues"]]}
        _write_json(args.out, payload)
        print(tr("Записано: {a0}", a0=args.out))
    return 1 if (args.strict and result["issues"]) else 0


def cmd_maps(args) -> int:
    """Карты по рынкам, карточки из brand.json, NAP с --fetch, выгрузка --gbp-performance."""
    from . import maps as maps_mod
    value, path = (args.countries, "") if args.countries else _config_markets(args)
    codes, bad = markets.parse(value)
    if bad:
        print(f"  ! {markets.unknown_note(bad)}")
    data = maps_mod.data()
    _default_brand(args, required=False)
    brand = prompts_mod.load_brand(args.brand) if args.brand else None
    mine = None
    entity_data = entity.load()
    if args.brand:
        mine = maps_mod.brand_maps(args.brand, entity_data)
    where = (brand or {}).get("domain") or args.brand or "brand.json"
    if isinstance(where, (list, tuple)):
        where = where[0] if where else "brand.json"
    result = maps_mod.check(codes, mine, str(where))
    fetched = None
    if args.fetch and mine is not None:
        from .aeo_facts import fetch_page
        fetched = maps_mod.fetch_profiles(brand, entity_data, mine, fetch_page)
        result["issues"] += fetched["issues"]
    perf = [maps_mod.read_perf(p) for p in args.perf or ()]
    from . import maps_import
    stats = [maps_import.read(s) for s in args.stats or ()]
    if args.json or args.out:
        payload = {"source": data.get("source"), "date": data.get("date"), "markets": codes,
                   "rows": result["rows"], "perf": perf, "stats": stats,
                   "profiles": (fetched or {}).get("rows") or [],
                   "findings": [{"level": lv, "url": u, "code": c, "message": m}
                                for lv, u, c, m in result["issues"]]}
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 1 if (args.strict and result["issues"]) else 0
        _write_json(args.out, payload)
    if not codes and not perf and not stats:
        print(tr("Рынки не заданы: --market RU,KZ или \"markets\": [\"RU\", \"KZ\"] в "
                 "indexgap.json. Известны: {a0}", a0=", ".join(markets.known())))
    if path and codes:
        print(tr("Рынки из {a0}: {a1}", a0=path, a1=", ".join(codes)))
    if codes:
        print(tr("Карты по рынкам (справочник от {a0}). Это справка о том, где ищут "
                 "организации, а не прогноз переходов.", a0=data.get("date", "")))
    for row in result["rows"]:
        country = markets.country(row["code"])
        print(f"\n{row['code']} — {country['name']}")
        for kind in ("key", "also"):
            for item in row[kind]:
                state = (f"[{tr(maps_mod.STATE[item['state']])}] "
                         if item["state"] != "unknown" else "")
                print(f"  {state}{tr(maps_mod.KIND[kind]):<9} {item['name']:<14} "
                      f"{item['product']} — {item['why']}")
    if fetched is not None:
        print(tr("\nСверка карточек с brand.json (название, индекс, телефон):"))
        if not fetched["rows"]:
            print(tr("  Адресов карточек в brand.json нет: добавь \"profiles\": "
                     "{\"google-maps\": \"https://…\"}."))
        for row in fetched["rows"]:
            for page in row["pages"]:
                why = f" — {page['why']}" if page["status"] == "?" and page["why"] else ""
                print(f"  [{tr(entity.STATUS[page['status']])}] {row['name']}: "
                      f"{page['url']}{why}")
                for fact, state, theirs, ours in page["facts"]:
                    print(f"      {tr(entity.FACTS[fact])}: {tr(entity.STATUS[state])} "
                          f"({theirs or '—'} / {ours or '—'})")
    elif mine is not None and any(mine["profiles"].values()):
        print(tr("\nКарточки не скачивались: добавь --fetch, чтобы сверить название, индекс "
                 "и телефон с brand.json."))
    if perf or stats:
        print(tr("\nТрафик карточек по картам: Google Business Profile (Performance API) "
                 "и выгрузки кабинетов"))
        for line in maps_import.render([maps_import.gbp_row(r) for r in perf] + stats):
            print(line)
    if result["issues"]:
        print(tr("\nНаходки:"))
        for level, where_, code, message in result["issues"]:
            print(f"  {level:<8} {code:<22} {where_}  {message}")
    if codes and mine is None:
        print(tr("\nЕсть ли карточки на этих картах, проверит --brand brand.json (поле "
                 "profiles, как у indexgap entity)."))
    print(tr("Переходы с карт в GA4 и Метрике — indexgap analytics; в логах — doctor --logs. "
             "Выгрузки Яндекс Бизнеса, Apple Business Connect и 2ГИС — --stats "
             "yandex=файл.xlsx (столбцы читаются по синонимам)."))
    if args.out:
        print(tr("Записано: {a0}", a0=args.out))
    return 1 if (args.strict and result["issues"]) else 0


def _profile_business() -> str:
    """Хвост справки --profile: профили бизнеса с проверкой типов страниц."""
    return tr("; бизнес: saas, ecommerce, local, media, marketplace, app, devtools, ymyl — "
              "с проверкой типов страниц")


def _profile_help() -> str:
    return (tr("тип контента: catalog, events, ugc. Меняет пороги и набор проверок — см. `indexgap profiles`")
            + _profile_business())


def cmd_profiles(args):
    print(tr("Профили типов контента:\n"))
    for name in sorted(profiles.PROFILES):
        profile = profiles.PROFILES[name]
        print(f"  {name}  —  {tr(profile['title'])}")
        print(f"      {tr(profile['about'])}")
        for note in profile["notes"]:
            print(f"      · {tr(note)}")
        # Сами пороги: менять их в indexgap.json — осознанно, видя исходные.
        values = []
        for section in ("checks", "content", "aeo"):
            for key, value in sorted((profile.get(section) or {}).items()):
                values.append(f"{section}.{key} = {value}")
        if values:
            print("      " + ", ".join(values))
        if profile.get("page_types"):
            print(tr("      типы страниц: {a0}", a0=", ".join(
                f"{t}{'!' if level == 'warning' else ''}"
                for t, level in profile["page_types"].items())))
        print()
    return 0


_MARKS = {"ok": "OK", "rejected": "!!", "limited": "~", "network": "?", "unknown": "?",
          "skipped_paid": "-", "skipped_env": "-", "not_set": "-"}


def cmd_integrations(args):
    """
    Что подключено из внешних сервисов. Без --send сеть не трогается;
    значения ключей не печатаются никогда.
    """
    from . import integrations as integ
    action = getattr(args, "action", "") or "list"
    if action != "list":
        return {"setup": _integrations_setup, "set": _integrations_set,
                "unset": _integrations_unset, "where": _integrations_where}[action](args)
    from . import connectors
    if getattr(args, "connectors", False):
        # Только справочник коннекторов: ни ключей, ни сети.
        block = connectors.summary()
        if args.json:
            print(json.dumps(block, ensure_ascii=False, indent=2))
        else:
            print("\n".join(connectors.lines(block)))
        return 0
    result = integ.run(send=args.send, cite_cfg=_cwd_cite_config())
    result["connectors"] = connectors.summary()
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    keyed = [i for i in result["integrations"] if i["env"]]
    keyless = [i for i in result["integrations"] if not i["env"]]
    print(tr("Внешние интеграции. Значения ключей не печатаются; без --send сеть "
             "не трогается.\n"))
    for item in keyed:
        mark = "+" if item["configured"] else " "
        state = (tr("задана: {a0} ({a1})", a0=item["set"],
                    a1=tr(integ.SOURCE_TITLES.get(item.get("source"), integ.SOURCE_TITLES["env"])))
                 if item["configured"]
                 else tr("не задана: {a0}", a0=tr(" или ").join(item["env"])))
        print(f"  [{mark}] {item['title']}  —  {state}")
        print(tr("      для чего: {a0}", a0=item["what_for"]))
        if item["missing_extra"] and item["configured"]:
            print(tr("      нужна ещё: {a0}", a0=", ".join(item["missing_extra"])))
        if not item["configured"]:
            print(tr("      без неё: {a0}", a0=item["without"]))
            print(tr("      где взять ключ: {a0}",
                     a0=item["docs_url"] or tr("см. документацию сервиса")))
        _print_integration_check(item)
    if keyless:
        print(tr("\nБез ключа в окружении:"))
        for item in keyless:
            print(f"  ·  {item['title']}  —  {item['what_for']}")
            print(f"      {item['without']}")
            if item["docs_url"]:
                print(tr("      документация: {a0}", a0=item["docs_url"]))
            _print_integration_check(item)
    print(tr("\nПодключено: {a0} из {a1}.", a0=result["configured"], a1=result["total"]))
    if not args.send:
        print(tr("Проверить ключи живым запросом: indexgap integrations --send — только "
                 "бесплатные запросы, платные пропускаются."))
    print(tr("Хранилище ключей: {a0}. Ввести ключи по шагам: indexgap integrations setup; "
             "откуда какой ключ: indexgap integrations where.", a0=result.get("store", "")))
    block = result["connectors"]
    print()
    print(tr("Коннекторы (MCP) — данные для шагов IndexGap, сам пакет их не вызывает:"))
    for step in connectors.STEPS:
        if step in block["steps"]:
            print(f"  {tr(connectors.STEP_TITLES[step])}: {', '.join(block['steps'][step])}")
    print(tr("Как подключить каждый и что проверено: indexgap integrations --connectors."))
    return 0


def _cwd_cite_config() -> dict:
    """Раздел `cite` из indexgap.json текущего каталога: адрес и регион провайдеров."""
    for name in PROJECT_FILES:
        data = _project_config(os.path.join(os.getcwd(), name))
        if data:
            cite_cfg = data.get("cite")
            return cite_cfg if isinstance(cite_cfg, dict) else {}
    return {}


def _integration_items():
    from . import integrations as integ
    return integ, integ.entries()


def _print_check_result(check) -> None:
    if not check:
        return
    print(f"      {_MARKS.get(check['status'], '?')} {check['advice']}")
    if check.get("hint"):
        print(tr("        проверить одним платным вопросом: {a0}", a0=check["hint"]))


def _variable_for(name: str, items: list) -> str:
    """NAME — имя переменной или интеграции (`openai` → OPENAI_API_KEY)."""
    from . import integrations as integ
    item = integ.find(name, items)
    if item is not None and name not in item["env"] + item["extra_env"]:
        if not item["env"]:
            raise SourceError(tr("{a0}: этой интеграции ключ не нужен", a0=name))
        return item["env"][0]
    return keystore.check_name(name)


def _read_secret_stdin(name: str) -> str:
    """Значение из stdin: из пайпа — целиком, в терминале — скрытым вводом."""
    import getpass
    if sys.stdin is not None and sys.stdin.isatty():
        return getpass.getpass(tr("{a0} (ввод скрыт): ", a0=name))
    raw = sys.stdin.read() if sys.stdin is not None else ""
    return raw.strip()


def _integrations_set(args) -> int:
    integ, items = _integration_items()
    if not args.name:
        raise SourceError(tr("Какой ключ сохранить? indexgap integrations set OPENAI_API_KEY "
                             "< файл_с_ключом"))
    name = _variable_for(args.name, items)
    value = _read_secret_stdin(name)
    if not value.strip():
        raise SourceError(tr("{a0}: на вход ничего не пришло. Ключ читается из stdin: "
                             "printf %s \"$KEY\" | indexgap integrations set {a0}", a0=name))
    path = keystore.write(name, value, force=args.force)
    print(tr("Сохранено: {a0} → {a1} (значение не печатается).", a0=name, a1=path))
    if keystore.lookup(name)[1] in ("env", "project"):
        print(tr("  Учти: {a0} задана и в {a1} — она сильнее хранилища.",
                 a0=name, a1=tr(integ.SOURCE_TITLES[keystore.source(name)])))
    if integ.find(name, items) is None:
        print(tr("  {a0} пакету пока не известна: её не читает ни одна интеграция.", a0=name))
    if args.send:
        _print_check_result(integ.check_one(name, cite_cfg=_cwd_cite_config()))
    return 0


def _integrations_unset(args) -> int:
    integ, items = _integration_items()
    if not args.name:
        raise SourceError(tr("Какой ключ убрать? indexgap integrations unset OPENAI_API_KEY"))
    name = _variable_for(args.name, items)
    path = keystore.store_path()
    if keystore.remove(name, path):
        print(tr("Убрано из хранилища: {a0} ({a1}).", a0=name, a1=path))
    else:
        print(tr("В хранилище {a0} не было: {a1}.", a0=name, a1=path))
    left = keystore.source(name)
    if left:
        print(tr("  {a0} всё ещё задана в {a1}.", a0=name, a1=tr(integ.SOURCE_TITLES[left])))
    return 0


def _integrations_where(args) -> int:
    """Откуда берётся каждый ключ. Только имена и источники — никогда значения."""
    integ, items = _integration_items()
    state = keystore.status()
    names = []
    for item in items:
        for name in item["env"] + item["extra_env"]:
            if name not in names:
                names.append(name)
    found = keystore.sources_map(names)
    extra = [n for n in sorted(set(keystore.read_file(state["store"])))
             if n not in names]
    rows = [{"name": n, "source": found.get(n, ""),
             "integration": (integ.find(n, items) or {}).get("name", "")} for n in names]
    rows += [{"name": n, "source": "store", "integration": ""} for n in extra]
    if args.json:
        print(json.dumps({**state, "keys": rows}, ensure_ascii=False, indent=2))
        return 0
    print(tr("Откуда берутся ключи: окружение → файл проекта → хранилище ключей. "
             "Значения не печатаются.\n"))
    print(tr("  хранилище ключей: {a0}", a0=state["store"]) + (
        "" if state["store_exists"] else tr(" (ещё не создано)")))
    if state["store_exists"] and state["store_private"] is False:
        print(tr("    ! читается не только тобой: chmod 600 {a0}", a0=state["store"]))
    if state["project_file"]:
        print(tr("  файл проекта: {a0}", a0=state["project_file"]) + (
            "" if state["project_exists"] else tr(" (файла нет)")))
    else:
        print(tr("  файл проекта: не подключён (\"env_file\" в indexgap.json или --env-file)"))
    print()
    for row in rows:
        source = row["source"]
        label = tr(integ.SOURCE_TITLES[source]) if source else tr("не задана")
        mark = "+" if source else " "
        print(f"  [{mark}] {row['name']:<28} {label}")
    return 0


def _integrations_setup(args) -> int:
    """
    Ввод ключей по шагам: сгруппировано по цели, ввод скрыт, Enter — пропуск.
    С `--send` после каждого введённого ключа — та же бесплатная проверка, что
    у списка. Без него сеть не трогается: правило пакета — сеть только по
    явному флагу.
    """
    import getpass
    integ, items = _integration_items()
    if sys.stdin is None or not sys.stdin.isatty():
        raise SourceError(tr("setup спрашивает ключи в терминале. Для скриптов и CI: "
                             "indexgap integrations set NAME < файл, либо переменные "
                             "окружения из секретов CI."))
    path = keystore.store_path()
    keystore.guard(path, args.force)
    check = bool(args.send)
    print(tr("Настройка ключей. Сохраняются в {a0} (права 600, только для тебя). Ввод "
             "скрыт; Enter — пропустить.", a0=path))
    if check:
        print(tr("После ввода ключ проверяется одним бесплатным запросом, где такой есть."))
    else:
        print(tr("Ключи не проверяются: сеть — только с --send "
                 "(indexgap integrations setup --send)."))
    groups = [args.group] if args.group else list(integ.GROUPS)
    saved = 0
    try:
        for group in groups:
            members = [i for i in items if i["env"] and i["group"] == group]
            if not members:
                continue
            print("\n== " + tr(integ.GROUP_TITLES[group]) + " ==")
            for item in members:
                print(f"\n  {item['title']}  —  {item['what_for']}")
                print(tr("    цена: {a0}", a0=tr(integ.COSTS.get(item["cost"], integ.COSTS[""]))))
                print(tr("    где взять ключ: {a0}",
                         a0=item["docs_url"] or tr("см. документацию сервиса")))
                wrote = False
                for name in item["env"][:1] + item["extra_env"]:
                    where = keystore.source(name)
                    if where:
                        print(tr("    {a0} уже задана ({a1}); Enter — оставить как есть",
                                 a0=name, a1=tr(integ.SOURCE_TITLES[where])))
                    value = getpass.getpass(f"    {name}: ")
                    if not value.strip():
                        continue
                    keystore.write(name, value, force=args.force, path=path)
                    saved += 1
                    wrote = True
                    print(tr("    сохранено (значение не печатается)"))
                    if where in ("env", "project"):
                        print(tr("    учти: {a0} из {a1} сильнее хранилища", a0=name,
                                 a1=tr(integ.SOURCE_TITLES[where])))
                if wrote and check:
                    _print_check_result(integ.check_one(item["name"],
                                                        cite_cfg=_cwd_cite_config()))
    except (EOFError, KeyboardInterrupt):
        print(tr("\nОстановлено. Уже сохранённые ключи остаются."))
    print(tr("\nСохранено ключей: {a0}. Проверить все: indexgap integrations --send; "
             "откуда какой: indexgap integrations where.", a0=saved))
    return 0


def _print_integration_check(item: dict) -> None:
    check = item.get("check")
    if not check or check["status"] == "not_set":
        return
    _print_check_result(check)


def _percent(value) -> str:
    return "—" if value is None else f"{value * 100:+.0f}%"


def cmd_timeline(args) -> int:
    """
    История публикаций и правок рядом с показами и кликами: что сработало.
    Сеть не трогается; всё — из git, файлов на диске и выгрузок.
    """
    from . import timeline
    for item in args.sitemap or ():
        if "://" in item:
            raise SourceError(tr("--sitemap {a0}: timeline не ходит в сеть — сохрани sitemap "
                                 "в файл и передай путь к нему", a0=item))
    _given_files_exist(args)
    for flag, values in (("--search-performance", args.perf), ("--cite", args.cite_runs)):
        for spec in values or ():
            path = sources.parse_spec(spec)[1] if flag == "--search-performance" else spec
            if not os.path.exists(path):
                raise SourceError(tr("{a0} {a1}: такого файла нет.", a0=flag, a1=path))
    if args.history and not os.path.isdir(args.history):
        raise SourceError(tr("--history {a0}: нужна папка истории doctor.", a0=args.history))
    for out in args.out or ():
        if not out.lower().endswith((".json", ".csv")):
            raise SourceError(tr("--out {a0}: имя должно кончаться на .json или .csv",
                                 a0=out))
        if out.lower().endswith(".json"):
            check_json_path(out)
        elif os.path.exists(out) and not _own_timeline_csv(out):
            raise SourceError(tr("--out {a0} уже существует и это не таблица timeline.\n    "
                                 "Перезаписывать чужой файл я не буду — укажи другое имя.",
                                 a0=out))
    if args.window < 7 or args.min_lines < 1 or args.never_days < 1:
        raise SourceError(tr("--window — не меньше 7 дней, --min-lines и --never-days — "
                             "больше нуля"))
    apply_project_defaults(args)
    pages = _load(args)
    lastmods = None
    if args.sitemap:
        lastmods = _sitemaps(args).get("lastmods")
    result = timeline.build(pages, args.root, args.site, perf_specs=args.perf,
                            sitemap_lastmods=lastmods, cite_paths=args.cite_runs,
                            history_dir=args.history,
                            cfg={"window": args.window, "min_lines": args.min_lines,
                                 "never_days": args.never_days})
    _print_timeline(result, args.top)
    for out in args.out or ():
        if out.lower().endswith(".json"):
            _write_json(out, {"timeline": result})
        else:
            timeline.write_csv(result, out)
        print(tr("Записано: {a0}", a0=out))
    return 0


def _own_timeline_csv(path: str) -> bool:
    from . import timeline
    try:
        with open(path, encoding="utf-8", errors="ignore") as fh:
            return fh.readline().strip() == ",".join(timeline.CSV_FIELDS)
    except OSError:
        return False


def _print_timeline(result: dict, top: int) -> None:
    from . import timeline
    summary = result["summary"]
    titles = {k or "": tr(v) for k, v in timeline.SOURCE_TITLES.items()}
    dates = ", ".join(f"{titles.get('' if k == 'unknown' else k, k)} {v}"
                      for k, v in result["dates_from"].items())
    print(tr("\nСтраниц: {a0}; дата публикации известна у {a1} ({a2}); существенно "
             "правились: {a3} (правка — от {a4} строк)",
             a0=summary["pages"], a1=summary["published_known"], a2=dates,
             a3=summary["edited"], a4=result["min_lines"]))
    for name, info in result["engines"].items():
        print(tr("Данные {a0}: {a1} … {a2}, дней с данными {a3}; адресов не из сборки: {a4}",
                 a0=name, a1=info["start"], a2=info["end"], a3=info["days_with_data"],
                 a4=info["urls_not_in_build"]))
    for note in result["notes"]:
        print(f"  ! {note}")
    if not result["engines"]:
        print(tr("\nРезультатов нет: добавь --search-performance с выгрузкой «Эффективность → "
                 "Страницы» (с колонкой даты или по файлу на период), чтобы связать правки с показами."))

    if summary["cohorts"]:
        measure = summary.get("cohort_measure")
        if measure:
            print(tr("\nКогорты по месяцу публикации: доля страниц с {a0} за первые N дней",
                     a0=tr("кликами") if measure == "clicks" else tr("показами")))
        else:
            print(tr("\nОпубликовано по месяцам:"))
        for entry in summary["cohorts"][-24:]:
            cells = "  ".join(
                tr("{a0} дн.: {a1}% из {a2}", a0=age, a1=round(v["share"] * 100),
                   a2=v["measured"]) for age, v in entry["ages"].items())
            print(f"  {entry['month']}  {entry['pages']:>5}  {cells}")

    if result["engines"]:
        site = summary["site"]
        print(tr("\nВесь сайт ({a0}): клики {a1} → {a2}, показы {a3} → {a4} "
                 "(прошлые {a5} дней → последние)",
                 a0=result["engine"], a1=round(site["clicks_previous"]),
                 a2=round(site["clicks_last"]), a3=round(site["impressions_previous"]),
                 a4=round(site["impressions_last"]), a5=result["window"]))
        verdicts = summary["edit_verdicts"]
        if verdicts:
            print(tr("Правки, {a0} дней до и после: ", a0=result["window"]) + ", ".join(
                f"{tr(timeline.VERDICTS[k])} — {v}" for k, v in verdicts.items()))
        drops = summary["edits_with_drops"]
        if drops:
            print(tr("\nПравки, после которых стало хуже, чем у сайта в те же дни:"))
            for item in drops[:top]:
                print(tr("  {a0}  {a1}: {a2} ({a3}), весь сайт {a4}",
                         a0=item["date"], a1=item["url"], a2=_percent(item["change"]),
                         a3=tr("клики") if item["metric"] == "clicks" else tr("показы"),
                         a4=_percent(item["site_change"])))
        decaying = summary["decaying"]
        if decaying:
            print(tr("\nУгасающие страницы (был пик, потом два окна подряд ниже): {a0}",
                     a0=len(decaying)))
            for item in decaying[:top]:
                print(tr("  {a0}: пик {a1} показов ({a2}), сейчас {a3}; весь сайт от "
                         "того пика {a4}",
                         a0=item["url"], a1=round(item["peak_impressions"]),
                         a2=item["peak_window"][0], a3=round(item["last_impressions"]),
                         a4=_percent(item["site_kept"] - 1)))
        never = summary["never_impressions"]
        if never:
            print(tr("\nНи одного показа за {a0}+ дней данных после публикации: {a1}",
                     a0=result["never_days"], a1=len(never)))
            for url in never[:top]:
                print(f"  {url}")

    if summary["sections"]:
        print(tr("\nРазделы:"))
        for entry in summary["sections"][:top]:
            line = tr("  {a0}  страниц {a1}, правились {a2}", a0=entry["section"],
                      a1=entry["pages"], a2=entry["edited"])
            if "last" in entry:
                line += tr("; с результатом {a0}%, {a1} → {a2}, угасают {a3}, "
                           "без показов {a4}",
                           a0=round(entry["share_with_results"] * 100),
                           a1=round(entry["previous"]), a2=round(entry["last"]),
                           a3=entry["decaying"], a4=entry["never_impressions"])
            print(line)
    print(f"\n{result['disclaimer']}")


# Находки, которые `diff` уже назвал своими словами: noindex на странице,
# которая закрылась, — это `page-closed`, а не ещё и новая находка `noindex`.
_DIFF_SAID = {"noindex", "canonical-elsewhere", "still-draft", "nosnippet"}


def _build_findings(root: str, pages: list, site: str, args, config: str) -> list:
    """
    Находки `check` по одной сборке — тем же `_analyse`, что и у `check`,
    иначе «новая находка» в diff значила бы не то же, что в базовой линии.
    Вывод анализа глушится: обе сборки рассказали бы о себе по разу,
    а нужна одна разница.
    """
    ns = argparse.Namespace(root=root, site=site, home=args.home, config=config,
                            profile=args.profile, dataset=args.dataset or None,
                            keyword=args.keyword,
                            no_content=False, no_aeo=False, robots=None, sitemap=None)
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        got = _analyse(ns, pages=pages)
    return got["analysis"]["issues"]


def cmd_diff(args):
    """
    Две сборки одного сайта до деплоя: что этот деплой сломает.

    Исчезнувшие страницы, закрывшиеся от индекса, правки шаблона на многих
    страницах сразу, срезанный текст, новые страницы и — если не `--no-checks`
    — новые находки `check` в NEW против OLD.
    """
    _check_report_pair(args.out)
    for root in (args.old, args.new):
        if not os.path.isdir(root):
            raise SourceError(tr("Каталога {a0} нет. Проверь путь.", a0=root)
                              if not os.path.exists(root) else
                              tr("{a0} — это файл, а нужен каталог со страницами.", a0=root))
    if os.path.realpath(args.old) == os.path.realpath(args.new):
        raise SourceError(tr("OLD и NEW — один и тот же каталог {a0}: сравнивать нечего. "
                             "Нужны две сборки — та, что на проде, и новая.", a0=args.old))
    probe = argparse.Namespace(root=args.new, site=args.site, config=args.config,
                               profile=args.profile, dataset=args.dataset)
    config = apply_project_defaults(probe)
    if not probe.site:
        # Как у check: адрес часто лежит в файлах новой сборки.
        from .install import detect_site
        guessed = detect_site(args.new, ".")
        if guessed:
            probe.site = guessed
            print(tr("Адрес сайта взят из файлов рядом со страницами: {a0} — если не так, "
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
        print(tr("Датасет — {a0}: строк {a1}, сверяется с обеими сборками",
                 a0=args.dataset, a1=len(rows)))

    print(tr("Было — {a0}", a0=args.old))
    old_pages = _load(argparse.Namespace(root=args.old, site=site))
    print(tr("Стало — {a0}", a0=args.new))
    new_pages = _load(argparse.Namespace(root=args.new, site=site))

    rules, redirect_files = diffs.read_redirects(args.new, urlsplit(site).netloc)
    if redirect_files:
        print(tr("Редиректы новой сборки: {a0} — правил {a1}",
                 a0=", ".join(redirect_files), a1=len(rules)))
    else:
        print(tr("Файлов редиректов (_redirects, netlify.toml, vercel.json) рядом с новой "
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
            if item["code"] in _DIFF_SAID and item["url"] in said:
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

    html_path = report.build_diff(result, items, findings,
                                  out_path=check_out_path(report_pair(args.out)[0]),
                                  site=site, old_root=args.old, new_root=args.new,
                                  redirect_files=redirect_files)
    json_path = report_pair(args.out)[1]
    _write_json(json_path, {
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

    print(tr("Страниц было {a0}, стало {a1}: исчезло {a2}, новых {a3}",
             a0=result["old_pages"], a1=result["new_pages"], a2=len(result["removed"]),
             a3=result["added"]["total"]))
    if result["added"]["by_pattern"]:
        print(tr("  новые по шаблонам: {a0}", a0=", ".join(
            f"{a['pattern']} {a['pages']}" for a in result["added"]["by_pattern"][:5])))
    for change in result["template_changes"]:
        if change["template"]:
            example = change["examples"][0]
            print(tr("  правка шаблона {a0}: {a1} изменился на {a2} из {a3} — «{a4}» → «{a5}»",
                     a0=change["pattern"], a1=diffs.FIELD_LABEL[change["field"]],
                     a2=change["changed"], a3=change["pages"], a4=example["old"][:60],
                     a5=example["new"][:60]))
    if findings is not None:
        print(tr("Находки check: новых критичных {a0}, новых «внимание» {a1}; "
                 "исчезло критичных {a2}", a0=findings["new_critical"],
                 a1=findings["new_warning"], a2=findings["fixed_critical"]))
    print(tr("Критично: {a0}   Внимание: {a1}   К сведению: {a2}",
             a0=summary["critical"], a1=summary["warning"], a2=summary["info"]))
    grouped = defaultdict(list)
    for level, url, code, _ in items:
        if level != "info":
            grouped[(level, code)].append(url)
    for (level, code), urls in grouped.items():
        more = tr(" и ещё {a0}", a0=len(urls) - 3) if len(urls) > 3 else ""
        label = tr(report.LEVEL_LABEL.get(level, ("", level))[1])
        print(f"  {label:<8} {code:<18} {len(urls):>5}  {', '.join(urls[:3])}{more}")
    print(tr("Отчёт: {a0}\nДанные: {a1}", a0=html_path, a1=json_path))
    return 1 if (summary["critical"] and args.strict) else 0


def cmd_skills(args) -> int:
    """Скиллы пакета: список, установка для любого агента, ZIP для claude.ai."""
    from . import agent_skills
    if args.action == "list":
        skills = agent_skills.catalog()
        lang = args.lang or i18n.get_lang()
        if args.json:
            print(json.dumps([{"name": s["name"], "langs": s["langs"],
                               "purpose": agent_skills.purpose(
                                   s["description"].get(lang) or s["description"]["ru"])}
                              for s in skills], ensure_ascii=False, indent=2))
            return 0
        print(tr("Скиллы indexgap ({a0}):\n", a0=len(skills)))
        for skill in skills:
            text = skill["description"].get(lang) or skill["description"]["ru"]
            print(f"  {skill['name']:<22} {','.join(skill['langs']):<6} "
                  f"{agent_skills.purpose(text)}")
        print(tr("\nАгенты для install --agent: {a0}", a0=", ".join(agent_skills.AGENTS)))
        print(tr("Установить: indexgap skills install --global  (или --project <каталог>)"))
        return 0
    if args.action == "pack":
        if not args.out:
            raise SourceError(tr("pack: укажи каталог для архивов — --out DIR"))
        made = agent_skills.pack(args.out, lang=args.lang or "en", only=args.only)
        for path in made:
            print(f"  {path}")
        print(tr("\nАрхивов: {a0}. Загрузка в claude.ai и Claude Desktop: Customize → "
                 "Skills → добавить скилл → выбрать ZIP. Один архив — один скилл.",
                 a0=len(made)))
        return 0
    if args.is_global and args.project:
        raise SourceError(tr("--global и --project вместе не бывают: выбери одно"))
    lang = args.lang or i18n.get_lang()
    agents = []
    for value in args.agent or ["claude-code"]:
        agents += [a.strip() for a in value.split(",") if a.strip()]
    scope = "global" if args.is_global else "project"
    status_text = {"created": tr("создан"), "updated": tr("обновлён"),
                   "unchanged": tr("без изменений")}
    for agent in dict.fromkeys(agents):
        result = agent_skills.plan(agent, scope, args.project or ".", lang, args.only)
        if not args.dry_run:
            agent_skills.write(result)
        print(tr("{a0} ({a1}): {a2}", a0=tr(result["title"]),
                 a1=tr("для всех проектов") if scope == "global" else result["root"],
                 a2=tr("пробный прогон, ничего не записано") if args.dry_run
                 else tr("установлено")))
        for item in result["files"]:
            print(f"  [{status_text[item['status']]}] {item['path']}")
            if args.dry_run and item.get("block") and item["status"] != "unchanged":
                print("\n".join("      " + line for line in item["block"].splitlines()))
        for note in result["notes"]:
            print(f"  ! {tr(note)}")
        print(tr("  документация: {a0}", a0=result["docs"]))
    if not args.is_global and not args.project:
        print(tr("\nПоставлено в текущий проект. Для всех проектов сразу: "
                 "indexgap skills install --global"))
    return 0


# ── indexgap без команды: состояние проекта ──────────────────────────────────

# Выгрузки консолей, которые узнаются по имени файла: движок для --indexed.
_EXPORT_HINTS = (("gsc", "google"), ("search-console", "google"), ("searchconsole", "google"),
                 ("google", "google"), ("bing", "bing"), ("yandex", "yandex"),
                 ("webmaster", "yandex"))
_EXPORT_EXT = (".csv", ".zip", ".xlsx")


def _rel(path: str) -> str:
    """Путь для команды, которую человек скопирует: относительный, если он короче."""
    try:
        rel = os.path.relpath(path)
    except ValueError:                         # другой диск в Windows
        return _posix(path)
    return _posix(rel if len(rel) < len(path) else path)


def _console_exports(base: str) -> list:
    """[(движок, путь)] выгрузок консолей рядом с indexgap.json и в exports/."""
    found = []
    for folder in (base, os.path.join(base, "exports")):
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        for name in names:
            low = name.lower()
            if not low.endswith(_EXPORT_EXT) or not os.path.isfile(os.path.join(folder, name)):
                continue
            engine = next((e for hint, e in _EXPORT_HINTS if hint in low), "")
            if engine:
                found.append((engine, os.path.join(folder, name)))
    return found


def _status_check(args) -> tuple:
    """(сводка находок или None, причина, если check не прошёл). Печать проглатывается."""
    import contextlib
    import io
    argv = ["check", args.root, "--site", args.site or ""]
    if args.config:
        argv += ["--config", args.config]
    ns = build_parser().parse_args(argv)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            got = _analyse(ns)
    except SourceError as exc:
        return None, str(exc).strip().splitlines()[0]
    levels = Counter(i[0] for i in got["analysis"]["issues"])
    return {"pages": len(got["pages"]), "critical": levels.get("critical", 0),
            "warning": levels.get("warning", 0)}, ""


def cmd_status(args) -> int:
    """
    `indexgap` без команды (и `indexgap status`): что уже есть у проекта,
    быстрая сводка check и две-три следующие команды с готовыми флагами.
    Сеть не трогается.
    """
    args.root = getattr(args, "root", "") or ""
    args.site = getattr(args, "site", "") or ""
    args.config = getattr(args, "config", "") or ""
    path = apply_project_defaults(args)
    print(tr("indexgap — состояние проекта (без сети)\n"))
    if not path:
        print(tr("indexgap.json не найден: проект ещё не настроен."))
        print(tr("\nДальше:"))
        print(tr("  indexgap init                      — в корне проекта: indexgap.json и "
                 "скиллы для агента"))
        print(tr("  indexgap fetch https://example.com --out-dir ./live   — если сборки нет: "
                 "скачать живой сайт и проверить его"))
        print(tr("  indexgap --help                    — все команды по группам"))
        return 0
    base = os.path.dirname(os.path.abspath(path))
    data = _config_data(path)
    print(tr("Проект: {a0}", a0=_rel(path)))
    print(tr("  сайт: {a0}", a0=args.site or tr("не задан (\"site\" в indexgap.json)")))
    print(tr("  страницы: {a0}", a0=_rel(args.root) if args.root
             else tr("не заданы (\"pages\" в indexgap.json)")))
    nexts = []

    # check — всегда: он локальный и дешёвый.
    if args.root and os.path.isdir(args.root):
        summary, why = _status_check(args)
    else:
        summary, why = None, tr("каталога страниц нет")
    if summary:
        print(tr("\n  check         страниц {a0}: критичных {a1}, внимание {a2}",
                 a0=summary["pages"], a1=summary["critical"], a2=summary["warning"]))
        nexts.append(("indexgap check", tr("полный отчёт и первые три правки")
                      if summary["critical"] or summary["warning"]
                      else tr("отчёт и JSON для CI")))
    else:
        print(tr("\n  check         не запустился: {a0}", a0=why))
        nexts.append(("indexgap check", tr("увидеть ошибку целиком")))

    # doctor — когда есть с чем сверять: sitemap сборки или выгрузки консолей.
    sitemap = os.path.join(args.root, "sitemap.xml") if args.root else ""
    sitemap = sitemap if sitemap and os.path.isfile(sitemap) else ""
    exports = _console_exports(base)
    if sitemap or exports:
        have = ([_rel(sitemap)] if sitemap else []) + [_rel(p) for _, p in exports]
        print(tr("  doctor        есть данные: {a0}", a0=", ".join(have)))
        command = "indexgap doctor" + "".join(
            f" --indexed {engine}={shlex.quote(_rel(p))}" for engine, p in exports)
        nexts.append((command, tr("где страницы теряются между sitemap и индексом")))
    else:
        print(tr("  doctor        нет данных: нужен sitemap.xml в сборке или выгрузка "
                 "консоли (gsc.csv, bing.csv) рядом с indexgap.json"))

    # engines — когда заданы рынки.
    codes, _bad = markets.parse(data.get("markets"))
    if codes:
        print(tr("  engines       рынки: {a0}", a0=", ".join(codes)))
        nexts.append(("indexgap engines", tr("какие индексы рынков покрыты и что сделать "
                                             "сегодня")))
    else:
        print(tr("  engines       рынки не заданы: \"markets\": [\"US\"] в indexgap.json"))

    # integrations — одна строка, без сети.
    from . import integrations as integ
    counted = integ.run(send=False, cite_cfg=_cwd_cite_config())
    print(tr("  integrations  подключено {a0} из {a1}",
             a0=counted["configured"], a1=counted["total"]))
    if not counted["configured"]:
        nexts.append(("indexgap integrations", tr("какие ключи что открывают")))

    print(tr("\nДальше:"))
    width = max(len(c) for c, _ in nexts[:3])
    for command, why in nexts[:3]:
        print(f"  {command:<{width}}  — {why}")
    return 0


def cmd_mcp(args) -> int:
    """MCP-сервер на stdio: stdout отдан протоколу, журнал — в stderr."""
    from . import mcp_server
    return mcp_server.serve()


# ── разбор аргументов ─────────────────────────────────────────────────────────

def preset_language(argv=None):
    """
    Язык надо знать ДО того, как построен разборщик аргументов.

    Тексты `--help` вычисляются в момент сборки парсера, то есть раньше, чем
    argparse доберётся до `--lang`. Поэтому флаг вычитывается из argv руками:
    иначе `indexgap --lang en check --help` печатал бы русскую справку.
    """
    argv = list(sys.argv[1:] if argv is None else argv)
    lang = ""
    for i, item in enumerate(argv):
        # argparse принимает и сокращение (`--la en`): его надо узнать и здесь.
        name, eq, value = item.partition("=")
        if len(name) < 3 or not "--lang".startswith(name):
            continue
        if eq:
            lang = value
        elif i + 1 < len(argv):
            lang = argv[i + 1]
    # Неизвестное значение (`--lang xx`) argparse всё равно отвергнет, но
    # ошибка должна прийти на языке из INDEXGAP_LANG, а не на запасном
    # английском.
    if lang.strip().lower() not in i18n.LANGS:
        lang = ""
    return i18n.set_lang(lang)


# Группы команд в `indexgap --help`: что делают каждый день, а что — раз.
COMMAND_GROUPS = (
    (N_("Каждый день"), ("status", "init", "check", "diff", "brief", "sitemap", "indexnow")),
    (N_("Индексация"), ("doctor", "engines", "markets", "bing", "crawlers", "ctr-gap",
                        "timeline", "maps")),
    (N_("Видимость в ИИ"), ("cite", "prompts", "analytics", "entity", "listings")),
    (N_("Настройка"), ("integrations", "skills", "mcp", "profiles")),
    (N_("Разовые"), ("plan", "fetch", "portfolio", "domain-check")),
)


class _RootParser(argparse.ArgumentParser):
    """
    Корневой разборщик со справкой по группам.

    argparse печатает команды одним списком в порядке объявления — сорок
    строк, где `init` соседствует с `domain-check`. Здесь они разложены по
    тому, как часто их запускают; общие флаги (`--lang`, `--env-file`)
    показаны один раз, здесь, а не в справке каждой команды.
    """

    command_help: dict = None

    def format_help(self):
        import shutil
        import textwrap
        formatter = self._get_formatter()
        formatter.add_usage(self.usage, self._actions, self._mutually_exclusive_groups)
        formatter.add_text(self.description)
        out = [formatter.format_help().rstrip("\n")]
        known = dict(self.command_help or {})
        # Та же ширина, что у argparse: окно терминала без двух знаков.
        width = max(40, min(100, shutil.get_terminal_size().columns - 2))
        listed = set()
        groups = list(COMMAND_GROUPS)
        rest = tuple(n for n in known if not any(n in names for _, names in groups))
        if rest:
            groups.append((N_("Другие"), rest))
        for title, names in groups:
            out.append(f"\n{tr(title)}:")
            for name in names:
                if name not in known or name in listed:
                    continue
                listed.add(name)
                mark = stability.label(name)
                text = f"{mark} {known[name]}" if mark else known[name]
                lines = textwrap.wrap(text, width - 18) or [""]
                out.append(f"  {name:<14}  {lines[0]}")
                out.extend(f"  {'':<14}  {line}" for line in lines[1:])
        formatter = self._get_formatter()
        formatter.start_section(argparse._("options"))
        formatter.add_arguments([a for a in self._actions
                                 if not isinstance(a, argparse._SubParsersAction)])
        formatter.end_section()
        formatter.add_text(self.epilog)
        out.append("\n" + formatter.format_help().rstrip("\n"))
        return "\n".join(out) + "\n"


# ── словарь флагов (2.4) ─────────────────────────────────────────────────────
#
# Правила — раздел «Flag vocabulary» в STABILITY.md:
#   * во внешний сервис пишет только `--send`;
#   * любое чтение из сети включается явно: точечным флагом (`--fetch`,
#     `--live`, `--probe-bots`…) или общим `--online` — он включает все чтения
#     команды, перечисленные в ONLINE_READS;
#   * одно имя флага — один смысл во всех командах. Если смысл разный, у
#     каждого своё имя, а старое остаётся тихим синонимом (stability.FLAG_ALIASES).

# Команда → её флаги чтения из сети, которые включает `--online`.
ONLINE_READS = {
    "indexnow": ("--fetch",),
    "bing": ("--fetch",),
    "cite": ("--fetch",),
    "listings": ("--fetch",),
    "domain-check": ("--fetch",),
    "entity": ("--fetch",),
    "maps": ("--fetch",),
    "doctor": ("--live", "--probe-bots", "--probe-robots", "--verify-bots"),
    # `integrations --send` только читает: один бесплатный запрос на ключ.
    "integrations": ("--send",),
}


def _flag_dest(flag: str) -> str:
    return flag.lstrip("-").replace("-", "_")


def _online(p, command: str) -> None:
    """Общий флаг `--online`: включает чтения из сети команды из ONLINE_READS."""
    p.add_argument("--online", action="store_true",
                   help=tr("включить все чтения из сети этой команды: {a0}. Во внешние "
                           "сервисы ничего не пишет — для этого только --send",
                           a0=", ".join(ONLINE_READS[command])))


def _apply_online(args) -> None:
    """`--online` → точечные флаги команды. Что включил он, а не человек, — в `_online_set`."""
    if not getattr(args, "online", False):
        return
    turned = []
    for flag in ONLINE_READS.get(getattr(args, "cmd", None), ()):
        dest = _flag_dest(flag)
        if not getattr(args, dest, False):
            setattr(args, dest, True)
            turned.append(dest)
    args._online_set = turned


class _Renamed:
    """
    Действие флага, у которого есть устаревшее имя.

    Старое имя — тот же флаг (тот же dest, тот же разбор), но его
    использование записывается в `_deprecated_flags` пространства имён, а
    `_warn_deprecated` печатает предупреждение в stderr. В справке старое
    имя не показывается (`_FlagHelpFormatter`).
    """

    def __init__(self, *args, old_names=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.old_names = dict(old_names or {})

    def __call__(self, parser, namespace, values, option_string=None):
        key = self.old_names.get(option_string)
        if key:
            used = list(getattr(namespace, "_deprecated_flags", None) or ())
            if key not in used:
                used.append(key)
            namespace._deprecated_flags = used
        super().__call__(parser, namespace, values, option_string)


class _RenamedStore(_Renamed, argparse._StoreAction):
    pass


class _RenamedAppend(_Renamed, argparse._AppendAction):
    pass


class _RenamedStoreTrue(_Renamed, argparse._StoreTrueAction):
    pass


_RENAMED_ACTIONS = {None: _RenamedStore, "store": _RenamedStore,
                    "append": _RenamedAppend, "store_true": _RenamedStoreTrue}


def _renamed(p, new: str, old: str, key: str, **kwargs):
    """Флаг под новым именем `new`; `old` — устаревший синоним (ключ `key` в stability)."""
    kwargs["action"] = _RENAMED_ACTIONS[kwargs.get("action")]
    kwargs.setdefault("dest", _flag_dest(new))
    return p.add_argument(new, old, old_names={old: key}, **kwargs)


def _add_aliases(commands: dict) -> None:
    """
    Старые имена флагов (stability.FLAG_ALIASES) — тихие синонимы, как в 2.4,
    но без предупреждения. Если новое имя — один флаг, старое становится вторым
    именем того же действия: тот же dest, тот же разбор, и точное старое имя
    сильнее сокращения (`plan --json FILE` — это `--json-out FILE`, а не
    сокращение). В справке старое имя не показывается (`_FlagHelpFormatter`).
    Особые случаи — скрытые флаги с поведением 2.4 (`_apply_aliases`).
    """
    for (command, old), new in stability.FLAG_ALIASES.items():
        sub = commands[command]
        if stability.same_flag(new):
            action = sub._option_string_actions[new]
            action.option_strings.append(old)
            action.old_names = dict(getattr(action, "old_names", None) or {}, **{old: ""})
            sub._option_string_actions[old] = action
        elif old == "--gsc":
            # `--gsc ФАЙЛ` — то же, что `--indexed google=ФАЙЛ` (дописывается в конец).
            sub.add_argument(old, help=argparse.SUPPRESS)
        else:
            # `engines --map` — карта рынков; `integrations --no-check` ничего не делает.
            sub.add_argument(old, action="store_true", help=argparse.SUPPRESS)


def _apply_aliases(args) -> None:
    """Особые старые флаги → то, что они делали в 2.4. Молча."""
    gsc = getattr(args, "gsc", None)
    if gsc:
        args.indexed = list(getattr(args, "indexed", None) or []) + [f"google={gsc}"]
    if getattr(args, "cmd", None) == "engines" and getattr(args, "map", False):
        args.func = cmd_markets


def _market(p) -> None:
    """`--market` для команд, где выбираются рынки (dest — countries)."""
    p.add_argument("--market", dest="countries",
                   action="append", metavar="RU,KZ",
                   help=tr("рынки: коды стран или группы (ARAB, GCC) через запятую, можно "
                           "повторять; по умолчанию — \"markets\" из indexgap.json"))


class _FlagHelpFormatter(argparse.HelpFormatter):
    """Справка команды без устаревших имён флагов: они работают, но не советуются."""

    def _format_action_invocation(self, action):
        old = getattr(action, "old_names", None)
        if not old:
            return super()._format_action_invocation(action)
        saved = action.option_strings
        action.option_strings = [o for o in saved if o not in old]
        try:
            return super()._format_action_invocation(action)
        finally:
            action.option_strings = saved


def _common(p):
    """Флаги проекта, общие для команд, читающих страницы: каталог, сайт, конфиг."""
    p.add_argument("root", nargs="?", default="",
                   help=tr("каталог со страницами; по умолчанию из indexgap.json"))
    p.add_argument("--site", default="",
                   help=tr("адрес сайта целиком; по умолчанию из indexgap.json"))
    p.add_argument("--home", help=tr("URL главной; по умолчанию — сам --site"))
    p.add_argument("--config", default="",
                   help=tr("путь к indexgap.json; по умолчанию ищется рядом со страницами"))
    p.add_argument("--profile", default="",
                   help=_profile_help())


def _add_setup_parsers(sub):
    """Состояние и установка: status, init, skills, mcp."""
    p = sub.add_parser("status",
                       help=tr("состояние проекта: какие шаги уже с данными, сводка check и "
                               "следующие команды. Без сети; то же, что indexgap без команды"))
    p.add_argument("--config", default="",
                   help=tr("путь к indexgap.json; по умолчанию ищется в текущем каталоге"))
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("init",
                       help=tr("установить в проект: скиллы для агента и конфиг"))
    p.add_argument("dir", nargs="?", default=".", help=tr("каталог проекта"))
    p.add_argument("--site", default="", help=tr("адрес сайта, если определить не удалось"))
    p.add_argument("--content", default="", help=tr("каталог со страницами"))
    p.add_argument("--profile", default="",
                   help=tr("тип контента: catalog, events, ugc")
                   + _profile_business())
    p.add_argument("--dataset", default="", help=tr("CSV с семантикой"))
    p.add_argument("--new-key", dest="key", action="store_true",
                   help=tr("сгенерировать новый ключ IndexNow для этого проекта"))
    p.add_argument("--agents", action="store_true",
                   help=tr("создать AGENTS.md для Codex, если его нет"))
    p.add_argument("--force", action="store_true",
                   help=tr("перезаписать существующий indexgap.json"))
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("skills",
                       help=tr("скиллы для агентов: список, установка без клона репозитория, "
                               "ZIP для claude.ai"))
    p.add_argument("action", choices=("list", "install", "pack"),
                   help=tr("list — что есть; install — поставить агенту; pack — ZIP на "
                           "каждый скилл для загрузки в claude.ai и Claude Desktop"))
    p.add_argument("--global", dest="is_global", action="store_true",
                   help=tr("для всех проектов: в домашний каталог агента"))
    p.add_argument("--project", default="", metavar="DIR",
                   help=tr("в проект DIR; по умолчанию — текущий каталог"))
    p.add_argument("--agent", action="append", metavar="NAME",
                   help=tr("claude-code (по умолчанию), codex, cursor, gemini или generic; "
                           "можно через запятую или несколько раз"))
    p.add_argument("--only", default="", metavar="NAMES",
                   help=tr("только эти скиллы, через запятую: review или indexgap-review"))
    p.add_argument("--dry-run", action="store_true",
                   help=tr("показать, что и куда было бы записано, ничего не записывая"))
    p.add_argument("--out", default="", metavar="DIR", help=tr("pack: каталог для ZIP"))
    p.add_argument("--json", action="store_true", help=tr("list: вывести список в JSON"))
    p.set_defaults(func=cmd_skills)

    p = sub.add_parser("mcp",
                       help=tr("MCP-сервер на stdio: команды пакета как инструменты для "
                               "Claude Desktop, Claude Code, Cursor, VS Code"))
    p.set_defaults(func=cmd_mcp)


def _add_build_parsers(sub):
    """Сборка и её проверка: plan, check, diff, brief, sitemap."""
    p = sub.add_parser("plan", help=tr("разобрать семантику и разложить заготовки под генерацию"))
    p.add_argument("dataset", nargs="?", default="",
                   help=tr("CSV с семантикой; без него ключи берутся из --positions"))
    p.add_argument("--keyword", default="keyword", help=tr("колонка с ключом"))
    p.add_argument("--positions", action="append", metavar="[topvisor=]FILE",
                   help=tr("выгрузка трекера позиций (Topvisor, Semrush, Ahrefs Rank Tracker, "
                           "SE Ranking, Serpstat, SISTRIX, Keys.so): позиции, адрес и "
                           "частота → разрыв по полосам позиций; трекер узнаётся по шапке, "
                           "метка сильнее; можно несколько"))
    p.add_argument("--out-dir", default="content", help=tr("куда класть заготовки"))
    p.add_argument("--pattern", default="{slug}/index.md", help=tr("шаблон пути"))
    p.add_argument("--min-words", type=int, default=350,
                   help=tr("сколько слов требовать в брифе каждой заготовки"))
    p.add_argument("--min-filled", type=float, default=0.0,
                   help=tr("доля заполненных колонок, ниже которой строка отбраковывается (по умолчанию 0 — не отбраковывать)"))
    p.add_argument("--brief", help=tr("файл со своим шаблоном брифа вместо стандартного"))
    p.add_argument("--json-out", dest="json",
                   help=tr("куда записать разбор целиком"))
    p.add_argument("--write", action="store_true", help=tr("действительно создать файлы"))
    p.set_defaults(func=cmd_plan)

    p = sub.add_parser("check", help=tr("все локальные проверки и отчёт"))
    _common(p)
    p.add_argument("--sitemap", action="append",
                   help=tr("путь или URL sitemap.xml для сверки"))
    p.add_argument("--indexed", action="append", metavar=tr("[источник=]файл"),
                   help=tr("выгрузка со списком страниц: панель вебмастера, Ahrefs, Semrush, Screaming Frog, GA4, цитирования Copilot из Bing AI Performance и другие. CSV, XLSX, JSON или список адресов. Можно указывать несколько раз: --indexed google=gsc.csv --indexed ahrefs=pages.xlsx. Источник определяется сам; метка нужна, когда имя файла ни о чём не говорит"))
    p.add_argument("--out", default="indexgap-check.html",
                   help=tr("куда положить HTML-отчёт; данные для машин ложатся рядом, с расширением .json. Имя с .json — это имя данных, отчёт тогда рядом, .html"))
    p.add_argument("--dataset", help=tr("семантика (CSV или XLSX) — включает сверку фактов с данными строк"))
    p.add_argument("--keyword", default="keyword", help=tr("колонка с ключом в датасете"))
    p.add_argument("--robots", help=tr("путь к robots.txt проекта"))
    p.add_argument("--no-content", action="store_true", help=tr("пропустить проверки текста"))
    p.add_argument("--no-aeo", action="store_true",
                   help=tr("пропустить проверки машинной читаемости"))
    p.add_argument("--strict", action="store_true",
                   help=tr("ненулевой код возврата при критичных находках — для CI"))
    p.add_argument("--baseline", metavar="JSON",
                   help=tr("данные прошлого прогона: находки, которые в них уже были, "
                           "считаются долгом, и --strict валит сборку только на новых"))
    p.add_argument("--forms", action="store_true",
                   help=tr("найти формы заявки без поля «Откуда вы о нас узнали?» "
                           "(находка no-source-field)"))
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("diff", help=tr("две сборки до деплоя: что этот деплой сломает"))
    p.add_argument("old", help=tr("каталог сборки, которая сейчас на проде"))
    p.add_argument("new", help=tr("каталог новой сборки"))
    p.add_argument("--site", default="",
                   help=tr("адрес сайта целиком; по умолчанию из indexgap.json"))
    p.add_argument("--home", help=tr("URL главной; по умолчанию — сам --site"))
    p.add_argument("--config", default="",
                   help=tr("путь к indexgap.json; по умолчанию ищется рядом с новой сборкой"))
    p.add_argument("--profile", default="",
                   help=_profile_help())
    p.add_argument("--out", default="indexgap-diff.html",
                   help=tr("куда положить HTML-отчёт; данные для машин ложатся рядом, с расширением .json. Имя с .json — это имя данных, отчёт тогда рядом, .html"))
    p.add_argument("--no-checks", action="store_true",
                   help=tr("не прогонять проверки check по обеим сборкам — только сравнение страниц"))
    p.add_argument("--dataset", default="",
                   help=tr("семантика (CSV или XLSX) для обеих сборок — тогда сравниваются и числа, которых нет в данных"))
    p.add_argument("--keyword", default="keyword", help=tr("колонка с ключом в датасете"))
    p.add_argument("--strict", action="store_true",
                   help=tr("ненулевой код возврата при критичных находках — для CI"))
    p.set_defaults(func=cmd_diff)

    p = sub.add_parser("brief",
                       help=tr("наряды на починку: находки проверки — заданиями рядом со страницами"))
    _common(p)
    p.add_argument("--out-dir", default="indexgap-briefs",
                   help=tr("куда класть наряды"))
    p.add_argument("--limit", type=int, default=50,
                   help=tr("сколько нарядов на страницы выписать: сначала самые тяжёлые. 0 — все"))
    p.add_argument("--dataset", help=tr("семантика (CSV или XLSX): её строки попадают в наряд как единственный источник чисел"))
    p.add_argument("--keyword", default="keyword", help=tr("колонка с ключом в датасете"))
    p.add_argument("--robots", help=tr("путь к robots.txt проекта"))
    p.add_argument("--no-content", action="store_true", help=tr("пропустить проверки текста"))
    p.add_argument("--no-aeo", action="store_true",
                   help=tr("пропустить проверки машинной читаемости"))
    p.add_argument("--write", action="store_true",
                   help=tr("действительно создать файлы; без него — пробный прогон"))
    p.set_defaults(func=cmd_brief)

    p = sub.add_parser("sitemap", help=tr("собрать sitemap с шардингом и честным lastmod"))
    _common(p)
    p.add_argument("--out-dir", help=tr("куда писать; по умолчанию рядом со страницами"))
    p.add_argument("--force", action="store_true",
                   help=tr("заменить sitemap.xml, даже если его написал не indexgap, и записать его, даже если все страницы закрыты"))
    p.add_argument("--manifest", help=tr("путь к манифесту; по умолчанию рядом с indexgap.json"))
    p.add_argument("--public-prefix", default="",
                   help=tr("путь, по которому файлы будут доступны на сайте, если --out-dir не корень публикации"))
    p.set_defaults(func=cmd_sitemap)


def _add_alias_parsers(sub):
    """
    Старые команды — тихие синонимы (stability.COMMAND_ALIASES). Разбор — ровно
    как в 2.4, в справке и списке команд их нет.
    """
    # `notify` — это `indexnow push --source manifest`: те же флаги и вывод,
    # что в 2.4, а код один — cmd_indexnow.
    p = sub.add_parser("notify", description=tr("сообщить об изменившихся страницах через "
                                                "IndexNow; то же, что indexnow push "
                                                "--source manifest"))
    _common(p)
    p.add_argument("--key", default="",
                   help=tr("ключ IndexNow: 8–128 символов латиницы и цифр, который ты "
                           "придумываешь сам. Без флага — из \"indexnow\" в indexgap.json, "
                           "потом INDEXNOW_KEY из окружения или хранилища ключей"))
    p.add_argument("--key-location", help=tr("URL файла ключа, если он не в корне"))
    p.add_argument("--out-dir", help=tr("каталог публикации"))
    p.add_argument("--key-dir", help=tr("куда положить файл ключа — это КОРЕНЬ САЙТА"))
    p.add_argument("--write-key", action="store_true", help=tr("создать файл ключа"))
    p.add_argument("--send", action="store_true",
                   help=tr("действительно отправить; без него — пробный прогон"))
    p.add_argument("--first", action="store_true",
                   help=tr("первая отправка: манифеста ещё нет, и уйти должен весь сайт"))
    p.add_argument("--manifest", help=tr("путь к манифесту; по умолчанию рядом с indexgap.json"))
    p.add_argument("--offline", action="store_true",
                   help=tr("не ходить за реестром участников, взять встроенный список"))
    p.add_argument("--yandex-recrawl", action="store_true",
                   help=tr("с --send ещё и поставить изменённые адреса в очередь переобхода "
                           "Яндекс Вебмастера, в пределах суточной квоты из API. Токен — "
                           "YANDEX_WEBMASTER_TOKEN"))
    p.set_defaults(func=cmd_indexnow, action="push", source="manifest", portfolio="",
                   urls="")


def _add_submit_parsers(sub):
    """Отправка в поисковики: indexnow, bing."""
    p = sub.add_parser("indexnow",
                       help=tr("IndexNow для проекта или всего портфеля: setup — ключ и файл "
                               "ключа, push — изменившиеся адреса"))
    p.add_argument("action", choices=("setup", "push"),
                   help=tr("setup — ключ, файл ключа и запись в indexgap.json; push — отправить "
                           "изменившиеся адреса"))
    p.add_argument("root", nargs="?", default="",
                   help=tr("push --source manifest: каталог со страницами; по умолчанию из "
                           "indexgap.json"))
    p.add_argument("--portfolio", default="", metavar="portfolio.json",
                   help=tr("все проекты портфеля, у каждого свой ключ"))
    p.add_argument("--config", default="",
                   help=tr("путь к indexgap.json; по умолчанию ищется в текущем каталоге и выше"))
    p.add_argument("--site", default="",
                   help=tr("адрес сайта целиком; по умолчанию из indexgap.json"))
    p.add_argument("--key-dir", default="",
                   help=tr("setup: куда положить файл ключа — КОРЕНЬ публикации; по умолчанию "
                           "public/ или static/ рядом с indexgap.json"))
    p.add_argument("--rotate", action="store_true",
                   help=tr("setup: выдать новый ключ, даже если он уже есть"))
    p.add_argument("--key", default="",
                   help=tr("push: ключ, если его нет в indexgap.json"))
    p.add_argument("--changed", action="store_true",
                   help=tr("push: изменившиеся адреса — по lastmod sitemap или по git diff"))
    p.add_argument("--urls", default="", metavar="urls.txt",
                   help=tr("push: готовый список адресов, по одному в строке"))
    p.add_argument("--source", choices=("sitemap", "git", "manifest"), default="sitemap",
                   help=tr("push: откуда брать изменения — lastmod sitemap, git diff или "
                           "манифест содержимого; по умолчанию sitemap"))
    p.add_argument("--sitemap", default="",
                   help=tr("sitemap.xml сборки; по умолчанию \"indexnow\".sitemap из "
                           "indexgap.json или поле sitemap проекта в портфеле"))
    p.add_argument("--since", default="",
                   help=tr("sitemap: дата YYYY-MM-DD (по умолчанию — последняя принятая "
                           "отправка из журнала); git: ревизия, например HEAD~1"))
    p.add_argument("--first", action="store_true",
                   help=tr("первая отправка: журнала ещё нет, и уйти должен весь sitemap"))
    p.add_argument("--fetch", action="store_true",
                   help=tr("разрешить скачать sitemap по адресу в сети"))
    _online(p, "indexnow")
    p.add_argument("--send", action="store_true",
                   help=tr("действительно отправить; без него — пробный прогон"))
    # Флаги режима manifest.
    p.add_argument("--manifest", help=tr("путь к манифесту; по умолчанию рядом с indexgap.json"))
    p.add_argument("--key-location", help=tr("URL файла ключа, если он не в корне"))
    p.add_argument("--out-dir", help=tr("каталог публикации"))
    p.add_argument("--write-key", action="store_true", help=tr("создать файл ключа"))
    p.add_argument("--offline", action="store_true",
                   help=tr("не ходить за реестром участников, взять встроенный список"))
    p.add_argument("--yandex-recrawl", action="store_true",
                   help=tr("с --send ещё и поставить изменённые адреса в очередь переобхода "
                           "Яндекс Вебмастера, в пределах суточной квоты из API. Токен — "
                           "YANDEX_WEBMASTER_TOKEN"))
    p.set_defaults(func=cmd_indexnow)

    p = sub.add_parser("bing",
                       help=tr("Bing Webmaster API: pull — запросы, страницы и ошибки обхода в "
                               "CSV; submit — URL Submission API"))
    p.add_argument("action", choices=("pull", "submit"),
                   help=tr("pull — выгрузить данные консоли; submit — отправить адреса"))
    p.add_argument("--config", default="",
                   help=tr("путь к indexgap.json; по умолчанию ищется в текущем каталоге и выше"))
    p.add_argument("--site", default="",
                   help=tr("адрес сайта, как он записан в Bing Webmaster Tools; по умолчанию "
                           "из indexgap.json"))
    p.add_argument("--out-dir", default=".",
                   help=tr("pull: куда положить bing-queries.csv, bing-pages.csv и "
                           "bing-crawl-issues.csv"))
    p.add_argument("--urls", default="", metavar="urls.txt",
                   help=tr("submit: список адресов, по одному в строке"))
    p.add_argument("--changed", action="store_true",
                   help=tr("submit: изменившиеся адреса, как у indexnow push --changed"))
    p.add_argument("--source", choices=("sitemap", "git"), default="sitemap",
                   help=tr("submit --changed: откуда брать изменения; по умолчанию sitemap"))
    p.add_argument("--sitemap", default="", help=tr("submit --changed: sitemap.xml сборки"))
    p.add_argument("--since", default="",
                   help=tr("submit --changed: дата YYYY-MM-DD или ревизия git"))
    p.add_argument("--fetch", action="store_true",
                   help=tr("разрешить скачать sitemap по адресу в сети"))
    _online(p, "bing")
    p.add_argument("--send", action="store_true",
                   help=tr("submit: действительно отправить; без него — пробный прогон"))
    p.set_defaults(func=cmd_bing)


def _add_visibility_parsers(sub):
    """Видимость за пределами сборки: portfolio, cite, prompts, analytics,
    listings, domain-check, ctr-gap, entity, maps."""
    p = sub.add_parser("portfolio",
                       help=tr("один прогон по нескольким проектам и сводный разбор"))
    p.add_argument("portfolio", help=tr("JSON с описанием проектов"))
    p.add_argument("--out", default="indexgap-portfolio.html",
                   help=tr("куда положить HTML-отчёт; данные для машин ложатся рядом, с расширением .json. Имя с .json — это имя данных, отчёт тогда рядом, .html"))
    p.add_argument("--reports", default="",
                   help=tr("каталог для отдельных отчётов по каждому проекту"))
    p.add_argument("--strict", action="store_true",
                   help=tr("ненулевой код возврата при критичных находках — для CI"))
    p.set_defaults(func=cmd_portfolio)

    p = sub.add_parser("cite",
                       help=tr("замер цитируемости в ИИ-поиске (нужны свои ключи)"))
    p.add_argument("--domain", default="", help=tr("домен, который ищем в источниках"))
    p.add_argument("--site", default="", help=tr("адрес сайта целиком; по умолчанию из indexgap.json"))
    p.add_argument("--brand", default="", help=tr("название бренда — ищется в тексте ответа"))
    p.add_argument("--prompts", default="", help=tr("файл с вопросами, по одному в строке"))
    p.add_argument("--prompt", action="append", help=tr("вопрос; можно повторять"))
    p.add_argument("--dataset", default="", help=tr("взять вопросы из семантики"))
    p.add_argument("--keyword", default="keyword", help=tr("колонка с ключом в датасете"))
    p.add_argument("--limit", type=int, default=10, help=tr("сколько вопросов взять из семантики"))
    p.add_argument("--provider", action="append",
                   choices=sorted(list(cite.PROVIDERS) + ["brave", "all"]),
                   help=tr("кого спрашивать; по умолчанию всех, чей ключ найден. all — то же, "
                           "но с одной строкой о пропущенных без ключа. brave — позиции в "
                           "выдаче Brave Search (BRAVE_API_KEY), только по имени"))
    p.add_argument("--runs", type=int, default=3,
                   help=tr("прогонов на вопрос: ответ недетерминирован, одного мало"))
    p.add_argument("--send", action="store_true",
                   help=tr("действительно спросить; без него — пробный прогон"))
    p.add_argument("--out", default="indexgap-cite.json")
    p.add_argument("--baseline", default="", metavar="old-cite.json",
                   help=tr("прошлый замер: показать, что изменилось, и что из этого не шум"))
    p.add_argument("--against", default="", metavar="new-cite.json",
                   help=tr("сравнить --baseline с готовым замером, ничего не отправляя"))
    p.add_argument("--import-answers", dest="import_",
                   action="append", metavar="answers/",
                   help=tr("разобрать готовые ответы: каталог answers/<engine>/<id>.md "
                           "(папки движков — chatgpt, claude, gemini, perplexity, copilot, "
                           "alice, gigachat, deepseek, qwen, quark, reddit, comet, neon, dia, leo и другие из `indexgap "
                           "prompts pack`), артефакт open-geo v1, выгрузку canonry v1 или JSON "
                           "indexgap cite; можно повторять. Нужны --prompts prompts.csv и --brand"))
    p.add_argument("--facts", action="store_true",
                   help=tr("сверить цены и проценты из ответов с сайтом: --root со сборкой, "
                           "--dataset или --fetch с --site"))
    p.add_argument("--root", default="", help=tr("каталог сборки сайта для --facts"))
    p.add_argument("--targets", default="", metavar="targets.csv",
                   help=tr("записать страницы, которые цитируют ответы, без своего сайта "
                           "и сайтов конкурентов; с --provider brave — сторонние страницы "
                           "из топ-20 Brave (source=brave)"))
    p.add_argument("--brave-site", default="", metavar="example.com",
                   help=tr("сколько страниц сайта видно в Brave по запросу site: (до 10 "
                           "запросов, нужны BRAVE_API_KEY и --send)"))
    p.add_argument("--common-crawl", nargs="?", const="", default=None, metavar="example.com",
                   help=tr("есть ли домен в последнем индексе Common Crawl: два-три бесплатных "
                           "запроса к index.commoncrawl.org, без ключа; домен — из значения, "
                           "--domain или indexgap.json"))
    p.add_argument("--fetch", action="store_true",
                   help=tr("скачать процитированные страницы: для --targets, --facts и "
                           "находки cited-not-named. Без флага сеть не трогается"))
    _online(p, "cite")
    p.set_defaults(func=cmd_cite)

    p = sub.add_parser("prompts",
                       help=tr("набор вопросов для замера ИИ-ответов: проверка и памятка"))
    p.add_argument("action", choices=("lint", "pack"),
                   help=tr("lint — проверить набор, pack — собрать памятку для ручного сбора"))
    p.add_argument("csv", help=tr("prompts.csv: id, prompt, words, type, persona, country, branded"))
    p.add_argument("--brand", default="", help=tr("название бренда или brand.json"))
    p.add_argument("--category-words", default="",
                   help=tr("слова категории через запятую: в вопросах словами покупателя "
                           "их быть не должно"))
    p.add_argument("--out", default="paste-pack.md", help=tr("куда записать памятку (pack)"))
    p.add_argument("--engines", default="",
                   help=tr("папки движков через запятую; по умолчанию {a0}",
                           a0=", ".join(prompts_mod.DEFAULT_ENGINES)))
    p.add_argument("--strict", action="store_true",
                   help=tr("ненулевой код возврата при критичных находках — для CI"))
    p.set_defaults(func=cmd_prompts)

    p = sub.add_parser("analytics",
                       help=tr("настройки аналитики для переходов из ИИ: GA4, Яндекс Метрика, "
                               "поле формы. Без сети"))
    p.add_argument("--ga4", action="store_true",
                   help=tr("регулярное выражение для своей группы каналов «AI» в GA4"))
    p.add_argument("--metrika", action="store_true",
                   help=tr("условие сегмента Яндекс Метрики по реферу"))
    p.add_argument("--form", action="store_true",
                   help=tr("HTML поля «Откуда вы о нас узнали?»"))
    p.add_argument("--form-lang", choices=sorted(analytics.FORM_TEXT), default="",
                   help=tr("язык поля формы; по умолчанию — язык вывода"))
    p.add_argument("--out", default="",
                   help=tr("записать ещё и в файл: .json — данные, иначе текст Markdown"))
    p.set_defaults(func=cmd_analytics)

    p = sub.add_parser("listings",
                       help=tr("чек-лист каталогов и площадок для продукта; с --fetch — "
                               "есть ли вы на их страницах"))
    p.add_argument("--brand", default="",
                   help=tr("brand.json (brand, domain, listings) или название бренда; по "
                           "умолчанию \"brand\" из indexgap.json или brand.json рядом с ним"))
    p.add_argument("--only", default="",
                   help=tr("группы через запятую: {a0}",
                           a0=", ".join(g for g, _ in listings.GROUPS)))
    p.add_argument("--fetch", action="store_true",
                   help=tr("скачать страницы из listings в brand.json и поискать на них "
                           "бренд и домен. Без флага сеть не трогается"))
    _online(p, "listings")
    p.add_argument("--out", default="", metavar="listings.csv",
                   help=tr("записать чек-лист в CSV"))
    p.set_defaults(func=cmd_listings)

    p = sub.add_parser("domain-check",
                       help=tr("домен перед покупкой: история в Wayback Machine, тема, следы "
                               "спама, ссылки из выгрузки и вердикт. Сеть — только с --fetch"))
    p.add_argument("domains", nargs="+", metavar="DOMAIN", help=tr("домены для проверки"))
    p.add_argument("--project", required=True,
                   help=tr("тема проекта: indexgap.json, brand.json или каталог сборки"))
    p.add_argument("--topic", default="", help=tr("добавить слова темы проекта"))
    p.add_argument("--links", action="append", metavar="[DOMAIN=]links.csv",
                   help=tr("выгрузка ссылок: поля API Ahrefs (referring-domains, anchors) или "
                           "CSV domain,anchor,first_seen"))
    p.add_argument("--fetch", action="store_true",
                   help=tr("запросить CDX API и снимки архива. Без флага сеть не трогается"))
    _online(p, "domain-check")
    p.add_argument("--cdx-file", dest="offline",
                   default="", metavar="cdx.json",
                   help=tr("сохранённый ответ CDX (output=json) или каталог с <домен>.json"))
    p.add_argument("--snapshots", default="", metavar="DIR",
                   help=tr("каталог сохранённых снимков <timestamp>.html для --cdx-file"))
    p.add_argument("--save", default="", metavar="DIR",
                   help=tr("с --fetch: сохранить ответ CDX и снимки для --cdx-file"))
    p.add_argument("--samples", type=int, default=0,
                   help=tr("сколько снимков читать, от 5 до 10 (по умолчанию 8)"))
    p.add_argument("--from", dest="since", default="", metavar="YYYY",
                   help=tr("с какой даты смотреть архив (from в CDX)"))
    p.add_argument("--to", dest="until", default="", metavar="YYYY",
                   help=tr("по какую дату смотреть архив (to в CDX)"))
    p.add_argument("--delay", type=float, default=0.0,
                   help=tr("пауза между запросами в секундах (по умолчанию 2)"))
    p.add_argument("--json", action="store_true",
                   help=tr("напечатать результат в JSON — для скриптов и агентов"))
    p.set_defaults(func=cmd_domain_check)
    p = sub.add_parser("ctr-gap",
                       help=tr("где CTR ниже кривой самого сайта на той же позиции: выгрузка "
                               "Search Console или Ahrefs → находки и ctr_targets.csv. Без сети"))
    p.add_argument("exports", nargs="+", metavar="gsc.csv",
                   help=tr("выгрузка показов: экспорт Search Console (zip, xlsx или "
                           "Queries.csv/Pages.csv, на любом языке панели), CSV "
                           "date,page,query,clicks,impressions,ctr,position или JSON/CSV "
                           "Ahrefs gsc-pages, gsc-keywords, gsc-ctr-by-position"))
    p.add_argument("--dir", default="",
                   help=tr("каталог сборки: оттуда берутся текущие title и description; "
                           "по умолчанию из indexgap.json"))
    p.add_argument("--site", default="",
                   help=tr("адрес сайта целиком; по умолчанию из indexgap.json"))
    p.add_argument("--config", default="",
                   help=tr("путь к indexgap.json; по умолчанию ищется рядом со страницами"))
    p.add_argument("--serp", action="append", metavar="serp.csv",
                   help=tr("выгрузка выдачи с признаком AI Overview: столбец serp_features "
                           "(значение ai_overview, как у Ahrefs) или ai_overview да/нет и "
                           "столбец запроса; либо JSON SERP API DataForSEO (Google Organic, "
                           "items с type organic и ai_overview)"))
    p.add_argument("--min-impressions", type=int, default=ctr_gap.MIN_IMPRESSIONS,
                   help=tr("порог показов для находки ctr-below-curve (по умолчанию {a0})",
                           a0=ctr_gap.MIN_IMPRESSIONS))
    p.add_argument("--min-rows", type=int, default=ctr_gap.MIN_ROWS,
                   help=tr("сколько строк нужно корзине позиций, чтобы её медиана считалась "
                           "(по умолчанию {a0})", a0=ctr_gap.MIN_ROWS))
    p.add_argument("--compare", default="", metavar="YYYY-MM-DD",
                   help=tr("сравнить окно до даты и окно с неё; окна равные и полные, "
                           "иначе команда откажется считать"))
    p.add_argument("--window", type=int, default=ctr_gap.WINDOW,
                   help=tr("длина каждого окна --compare в днях (по умолчанию {a0})",
                           a0=ctr_gap.WINDOW))
    p.add_argument("--positions", action="append", metavar="[topvisor=]FILE",
                   help=tr("выгрузка трекера позиций: полосы позиций со спросом, ключи рядом "
                           "с топом и без позиции, адреса трекера вне сборки и ключи "
                           "топ-20 без показов в Search Console; в кривую CTR не идёт"))
    p.add_argument("--targets", default="ctr_targets.csv",
                   help=tr("куда записать цели для правки сниппетов; пустая строка — не писать"))
    p.add_argument("--out", default="", metavar="ctr-gap.json",
                   help=tr("записать ещё и данные в JSON"))
    p.set_defaults(func=cmd_ctr_gap)
    p = sub.add_parser("entity",
                       help=tr("профили бренда вне сайта (Crunchbase, Wikidata, отзывы, карты) "
                               "и сверка фактов с brand.json"))
    p.add_argument("--brand", default="",
                   help=tr("brand.json (brand, domain, facts, profiles) или название бренда; "
                           "по умолчанию \"brand\" из indexgap.json или brand.json рядом с ним"))
    p.add_argument("--config", default="",
                   help=tr("путь к indexgap.json; по умолчанию ищется в текущем каталоге"))
    p.add_argument("--common-crawl", nargs="?", const="", default=None, metavar="example.com",
                   help=tr("есть ли домен в последнем индексе Common Crawl: два-три бесплатных "
                           "запроса к index.commoncrawl.org, без ключа; домен — из значения "
                           "или domain в brand.json. То же, что cite --common-crawl"))
    p.add_argument("--fetch", action="store_true",
                   help=tr("скачать профили из brand.json (Wikidata — через API по QID) и "
                           "сверить факты. Без флага сеть не трогается"))
    _online(p, "entity")
    p.add_argument("--out", default="", metavar="entity.json",
                   help=tr("записать чек-лист и находки в JSON"))
    p.add_argument("--strict", action="store_true",
                   help=tr("код возврата 1, если факты в профилях расходятся с brand.json — "
                           "для CI"))
    p.set_defaults(func=cmd_entity)

    p = sub.add_parser("maps",
                       help=tr("карты (Google Maps, Яндекс Карты, 2ГИС, Naver…): какие карточки "
                               "нужны рынкам проекта, есть ли они в brand.json, сверка NAP и "
                               "выгрузка Business Profile Performance API"))
    _market(p)
    p.add_argument("--config", default="",
                   help=tr("путь к indexgap.json; по умолчанию ищется в текущем каталоге"))
    p.add_argument("--brand", default="",
                   help=tr("brand.json: profiles — адреса карточек, website_links — ссылки на "
                           "сайт из карточек, facts — название, адрес, телефон; по умолчанию "
                           "\"brand\" из indexgap.json или brand.json рядом с ним"))
    p.add_argument("--fetch", action="store_true",
                   help=tr("скачать карточки из brand.json и сверить название, индекс и "
                           "телефон. Без флага сеть не трогается"))
    _online(p, "maps")
    p.add_argument("--gbp-performance", dest="perf",
                   action="append", metavar="gbp.json",
                   help=tr("JSON-ответ Business Profile Performance API "
                           "(fetchMultiDailyMetricsTimeSeries); можно несколько"))
    p.add_argument("--stats", action="append", metavar="[yandex|apple|2gis=]FILE",
                   help=tr("выгрузка статистики кабинета: Яндекс Бизнес (Excel), Apple "
                           "Business Connect Insights (CSV), 2ГИС; карта узнаётся по "
                           "столбцам или имени файла, метка сильнее; можно несколько"))
    p.add_argument("--json", action="store_true", help=tr("вывести результат в JSON"))
    p.add_argument("--out", default="", metavar="maps.json",
                   help=tr("записать результат и находки в JSON"))
    p.add_argument("--strict", action="store_true",
                   help=tr("код возврата 1, если есть находки — для CI"))
    p.set_defaults(func=cmd_maps)


def _add_index_parsers(sub):
    """Индексация и данные: profiles, crawlers, markets, engines, integrations,
    timeline, doctor, fetch."""
    p = sub.add_parser("profiles", help=tr("какие бывают типы контента и чем отличаются"))
    p.set_defaults(func=cmd_profiles)

    p = sub.add_parser("crawlers",
                       help=tr("визиты ботов из Cloudflare Logpush, Ahrefs Bot Analytics или "
                               "access-лога: по индексам за 30 дней и страницы, которых ИИ-боты "
                               "не получали"))
    p.add_argument("--import-format", dest="fmt", required=True,
                   choices=list(crawl_import.FORMATS),
                   help=tr("формат выгрузки: cloudflare — Logpush http_requests (JSON-строки); "
                           "ahrefs-bot — ответ Ahrefs API v3 bot-analytics/"
                           "crawled-pages-by-crawler (JSON или CSV); raw — access-лог "
                           "(combined или JSON-строки) или общий CSV date,bot,url,status"))
    p.add_argument("files", nargs="+", metavar=tr("файл"),
                   help=tr("файлы выгрузки, можно .gz"))
    p.add_argument("--root", default="",
                   help=tr("каталог сборки: страницы сайта для ai-never-crawled (нужен --site)"))
    p.add_argument("--site", default="",
                   help=tr("адрес сайта целиком: для путей без хоста и для --root"))
    p.add_argument("--sitemap", action="append",
                   help=tr("sitemap.xml (путь или URL) — список страниц для ai-never-crawled"))
    p.add_argument("--days", type=int, default=crawl_import.DEFAULT_DAYS,
                   help=tr("окно отчёта в днях до последнего дня в выгрузке, по умолчанию "
                           "{a0}", a0=crawl_import.DEFAULT_DAYS))
    p.add_argument("--out", default="", metavar="crawls.csv",
                   help=tr("записать общие строки (date, bot, url, status, index, visits) в CSV"))
    p.add_argument("--json-out", dest="json", default="",
                   metavar="crawlers.json", help=tr("записать отчёт в JSON"))
    p.set_defaults(func=cmd_crawlers)

    p = sub.add_parser("markets",
                       help=tr("карта рынков: какие поисковики и консоли нужны странам проекта"))
    _market(p)
    p.add_argument("--config", default="",
                   help=tr("путь к indexgap.json; по умолчанию ищется в текущем каталоге"))
    p.add_argument("--json", action="store_true", help=tr("вывести карту в JSON"))
    p.set_defaults(func=cmd_markets)
    p = sub.add_parser("engines",
                       help=tr("покрытие индексов: какие индексы проекта зелёные, жёлтые и "
                               "красные и что сделать сегодня"))
    p.add_argument("--config", default="",
                   help=tr("путь к indexgap.json; по умолчанию ищется в текущем каталоге"))
    p.add_argument("--portfolio", default="", metavar="portfolio.json",
                   help=tr("JSON портфеля: таблица по каждому проекту"))
    _market(p)
    p.add_argument("--site", default="", help=tr("адрес сайта целиком; по умолчанию из indexgap.json"))
    p.add_argument("--robots", default="", help=tr("robots.txt сайта; по умолчанию ищется у страниц"))
    p.add_argument("--indexed", action="append", metavar=tr("движок=файл.csv"),
                   help=tr("выгрузка консоли, как у doctor; несколько раз для разных консолей"))
    p.add_argument("--doctor", action="append", metavar="indexgap-doctor.json",
                   help=tr("JSON doctor: подключённые консоли, ИИ-боты по логам, --probe-bots "
                           "и bot-blocked-cdn"))
    p.add_argument("--logs", action="append", metavar="access.log",
                   help=tr("access-лог сервера, как у doctor --logs"))
    p.add_argument("--visits", action="append", metavar="crawler-visits.json",
                   help=tr("JSON визитов краулеров: строки {date, bot, index, url, status}, "
                           "например из indexgap crawlers --import-format"))
    p.add_argument("--cite", action="append", metavar="indexgap-cite.json",
                   help=tr("замер indexgap cite: какие интерфейсы замерены"))
    p.add_argument("--json", action="store_true", help=tr("вывести покрытие в JSON"))
    p.add_argument("--strict", action="store_true",
                   help=tr("ненулевой код возврата, если есть красные индексы — для CI"))
    p.set_defaults(func=cmd_engines, root=None)
    p = sub.add_parser("integrations",
                       help=tr("внешние сервисы и ключи: что подключено и где взять "
                               "недостающее. С --send — проверка живым запросом"))
    p.add_argument("action", nargs="?", default="list",
                   choices=("list", "setup", "set", "unset", "where"),
                   help=tr("list — список (по умолчанию); setup — ввести ключи по шагам; "
                           "set NAME — сохранить ключ из stdin; unset NAME — убрать; "
                           "where — откуда берётся каждый ключ"))
    p.add_argument("name", nargs="?", default="",
                   help=tr("для set и unset: переменная (OPENAI_API_KEY) или интеграция (openai)"))
    p.add_argument("--send", action="store_true",
                   help=tr("проверить каждый заданный ключ одним бесплатным запросом; "
                           "где бесплатного нет — пропустить. Ходит в сеть. С set и "
                           "setup — проверить сохранённый ключ"))
    _online(p, "integrations")
    p.add_argument("--group", choices=("ai", "index", "cdn", "markets", "other"),
                   help=tr("для setup: только одна группа — ai (ответы ИИ), index "
                           "(индексация), cdn (логи и CDN), markets (рынки)"))
    p.add_argument("--force", action="store_true",
                   help=tr("писать хранилище ключей, даже если его путь внутри рабочей "
                           "копии git"))
    p.add_argument("--connectors", action="store_true",
                   help=tr("только таблица коннекторов (MCP): какой сервис для какого шага "
                           "IndexGap и в каком формате. Без сети"))
    p.add_argument("--json", action="store_true",
                   help=tr("напечатать результат в JSON — для скриптов и агентов"))
    p.set_defaults(func=cmd_integrations)

    p = sub.add_parser("timeline",
                       help=tr("история публикаций и правок рядом с показами и кликами: "
                               "какой контент сработал. Без сети"))
    p.add_argument("root", nargs="?", default="",
                   help=tr("каталог с контентом (лучше — в git); по умолчанию из indexgap.json"))
    p.add_argument("--site", default="",
                   help=tr("адрес сайта целиком; по умолчанию из indexgap.json"))
    p.add_argument("--config", default="",
                   help=tr("путь к indexgap.json; по умолчанию ищется рядом со страницами"))
    p.add_argument("--search-performance", dest="perf",
                   action="append", metavar="[google[@START..END]=]pages.csv",
                   help=tr("выгрузка «Эффективность → Страницы» (Search Console, Bing, "
                           "Вебмастер): с колонкой даты или одна на период — период в имени "
                           "файла или в метке google@2026-01-01..2026-01-28=pages.csv. "
                           "Можно повторять"))
    p.add_argument("--sitemap", action="append",
                   help=tr("sitemap.xml на диске: его lastmod — дата правки, если нет git"))
    p.add_argument("--cite", dest="cite_runs", action="append", metavar="cite.json",
                   help=tr("замер indexgap cite: цитирования страниц в ИИ-ответах. "
                           "Можно повторять"))
    p.add_argument("--history", default="",
                   help=tr("папка истории doctor: была ли страница в индексе в каждом прогоне"))
    p.add_argument("--window", type=int, default=28,
                   help=tr("окно сравнения до и после правки, дней (по умолчанию 28)"))
    p.add_argument("--min-lines", type=int, default=10,
                   help=tr("правка от стольких строк (добавлено + удалено) считается "
                           "существенной (по умолчанию 10)"))
    p.add_argument("--never-days", type=int, default=90,
                   help=tr("через сколько дней данных без единого показа страница попадает "
                           "в список «без показов» (по умолчанию 90)"))
    p.add_argument("--top", type=int, default=10,
                   help=tr("сколько строк каждого списка печатать"))
    p.add_argument("--out", action="append", metavar="timeline.json|timeline.csv",
                   help=tr("записать результат: .json — всё, .csv — строка на страницу. "
                           "Можно повторять"))
    p.set_defaults(func=cmd_timeline)

    p = sub.add_parser("doctor", help=tr("воронка: сгенерировано → sitemap → индексы поисковиков"))
    _common(p)
    p.add_argument("--sitemap", action="append",
                   help=tr("путь или URL sitemap.xml; по умолчанию sitemap.xml в каталоге "
                           "страниц, если он там есть"))
    p.add_argument("--live", action="store_true",
                   help=tr("проверить вживую адреса, которые поисковик знает, а на "
                           "сайте их нет: стоит ли редирект, закрыт ли хост. Ходит в сеть"))
    p.add_argument("--indexed", action="append", metavar=tr("[движок=]файл.csv"),
                   help=tr("выгрузка индексации или цитирований Copilot из Bing AI Performance; несколько раз для разных источников"))
    p.add_argument("--logs", action="append", metavar=tr("access.log"),
                   help=tr("access-лог сервера (combined или JSON-строки, можно .gz): какие страницы забирали боты ИИ-поиска; несколько раз для нескольких файлов"))
    p.add_argument("--baseline", default="", metavar="old-doctor.json",
                   help=tr("прошлый JSON doctor: что выпало и что вернулось с того прогона, какие разделы стали разрывом"))
    p.add_argument("--history", default="", metavar="reports/",
                   help=tr("папка истории: прогон сохраняется туда, сравнивается с прошлым из неё, а рядом рисуется trend.html"))
    p.add_argument("--probe-bots", action="store_true",
                   help=tr("открыть главную как браузер и как каждый бот с документированным "
                           "User-Agent (indexgap/data/bots.json: OpenAI, Anthropic, Perplexity, "
                           "Mistral, Meta, Googlebot, bingbot, Baiduspider) и сравнить ответы: "
                           "отказ только боту — находка bot-blocked-cdn. Ходит в сеть"))
    p.add_argument("--probe-robots", action="store_true",
                   help=tr("прочитать robots.txt сайта по сети и сравнить с robots.txt "
                           "сборки: что дописал CDN (управляемый robots.txt Cloudflare, "
                           "строки Content-Signal). Ходит в сеть"))
    p.add_argument("--verify-bots", action="store_true",
                   help=tr("проверить адреса ботов из --logs по опубликованным диапазонам и DNS и исключить поддельных. Ходит в сеть"))
    _online(p, "doctor")
    p.add_argument("--cite", action="append", metavar="indexgap-cite.json",
                   help=tr("результат `indexgap cite --send`: процитированные страницы идут в воронку и в разбивку по разделам"))
    p.add_argument("--market", action="append", metavar="CN",
                   help=tr("рынок: CN — проверки готовности к Китаю и Baidu (недоступные из "
                           "Китая ресурсы, hreflang, Baiduspider в robots.txt, подтверждение "
                           "в Baidu, хостинг по заголовкам --probe-bots). Можно взять из "
                           "\"markets\" в indexgap.json"))
    p.add_argument("--send", action="store_true",
                   help=tr("с --market CN: отправить китайские страницы в Baidu link push "
                           "(ключ в BAIDU_PUSH_TOKEN); без флага — пробный прогон"))
    p.add_argument("--out", default="indexgap-doctor.html",
                   help=tr("куда положить HTML-отчёт; данные для машин ложатся рядом, с расширением .json. Имя с .json — это имя данных, отчёт тогда рядом, .html"))
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("fetch",
                       help=tr("скачать живой сайт по sitemap в каталог для check — "
                               "когда сборки нет. Ходит в сеть"))
    p.add_argument("site", help=tr("адрес сайта целиком, со схемой"))
    p.add_argument("--out-dir", required=True,
                   help=tr("куда сложить страницы; каталог должен быть новым или пустым"))
    p.add_argument("--sitemap", action="append",
                   help=tr("URL sitemap; по умолчанию — из robots.txt, иначе /sitemap.xml"))
    p.add_argument("--limit", type=int, default=None,
                   help=tr("сколько страниц скачать, по умолчанию {a0}; 0 — все, "
                           "только вместе с --all", a0=fetch.DEFAULT_LIMIT))
    p.add_argument("--all", action="store_true",
                   help=tr("скачать все страницы из sitemap, без потолка"))
    p.add_argument("--delay", type=float, default=0.5,
                   help=tr("пауза между запросами одного потока, в секундах"))
    p.add_argument("--jobs", type=int, default=4,
                   help=tr("сколько запросов идёт одновременно, от 1 до {a0}",
                           a0=fetch.MAX_JOBS))
    p.add_argument("--crawl", action="store_true",
                   help=tr("идти и по ссылкам: от главной и адресов sitemap, в ширину; "
                           "покажет страницы, которых нет в sitemap, и адреса sitemap, "
                           "на которые не ведёт ни одна ссылка"))
    p.add_argument("--render", action="store_true",
                   help=tr("сохранять DOM, который нарисовал установленный Chrome или "
                           "Chromium, а не исходный HTML — для страниц, которые рисует JavaScript"))
    p.add_argument("--browser", metavar="PATH",
                   help=tr("путь к браузеру для --render, если он не нашёлся сам"))
    p.add_argument("--browser-no-sandbox", action="store_true",
                   help=tr("запускать браузер без песочницы — только в одноразовом "
                           "контейнере под root"))
    p.set_defaults(func=cmd_fetch)


def _warn_deprecated(args) -> None:
    """Устаревшие команды и флаги: работают как раньше, предупреждение — в stderr."""
    if getattr(args, "cmd", None) in stability.DEPRECATED_COMMANDS:
        stability.warn(args.cmd)
    # Старые имена переименованных флагов (`_renamed`): работают, но предупреждают.
    for key in getattr(args, "_deprecated_flags", None) or ():
        stability.warn(key)


def build_parser():
    ap = _RootParser(
        prog="indexgap", description=tr("Контроль качества programmatic-конвейера"),
        epilog=tr("Без команды — состояние проекта и следующие шаги (то же, что "
                  "`indexgap status`). Справка команды: indexgap <команда> --help."))
    from . import __version__
    ap.add_argument("--version", action="version", version=f"indexgap {__version__}")
    # Без команды — `status`: человек, набравший `indexgap`, видит, что делать.
    # Справка команды — обычная argparse: группы команд из _RootParser нужны
    # только корню. По умолчанию подразборщик наследует класс корня, и
    # `indexgap doctor --help` печатал пустые заголовки «Каждый день:» и т. д.
    sub = ap.add_subparsers(dest="cmd", metavar=tr("КОМАНДА"),
                            parser_class=argparse.ArgumentParser)
    ap.command_help = {}
    _add_parser = sub.add_parser

    def add_parser(name, **kwargs):
        ap.command_help[name] = kwargs.get("help") or ""
        mark = stability.label(name)
        # Справка команды не показывает устаревшие имена флагов.
        kwargs.setdefault("formatter_class", _FlagHelpFormatter)
        if mark and "description" not in kwargs:
            # Экспериментальная или устаревшая команда говорит об этом и в
            # своей справке, а не только в `indexgap --help`.
            kwargs["description"] = f"{mark} {kwargs.get('help') or ''}".strip()
        return _add_parser(name, **kwargs)

    sub.add_parser = add_parser

    _add_setup_parsers(sub)
    _add_build_parsers(sub)
    _add_submit_parsers(sub)
    _add_visibility_parsers(sub)
    _add_index_parsers(sub)
    ap._subparsers_map = dict(sub.choices)
    _add_aliases(ap._subparsers_map)
    # Старые команды (stability.COMMAND_ALIASES) — после карты команд: в
    # справке, списке команд и документации их нет, но они работают.
    sub.add_parser = _add_parser
    _add_alias_parsers(sub)
    ap._aliases_map = {name: sub.choices[name] for name in stability.COMMAND_ALIASES}
    return ap


def _fill_late_positionals(parser, args, extra: list) -> list:
    """
    Необязательный позиционный аргумент, записанный после флагов.

    До Python 3.13 argparse отдаёт пустое значение позиционному `nargs="?"`,
    как только встретил первый флаг, и каталог в конце —
    `indexnow push --source manifest ./public` — становится «лишним
    аргументом». Здесь такие хвосты раздаются пустым необязательным
    позиционным аргументам команды по порядку; Python 3.13+ сюда их уже
    не присылает.
    """
    name = getattr(args, "cmd", None)
    sub = (getattr(parser, "_subparsers_map", {}).get(name)
           or getattr(parser, "_aliases_map", {}).get(name))
    if sub is None or not extra:
        return extra
    rest = list(extra)
    for action in sub._actions:
        if not rest or rest[0].startswith("-"):
            break
        if action.option_strings or action.nargs != "?":
            continue
        if getattr(args, action.dest, action.default) != action.default:
            continue
        value = action.type(rest[0]) if callable(action.type) else rest[0]
        if action.choices is not None and value not in action.choices:
            break
        setattr(args, action.dest, value)
        rest.pop(0)
    return rest

def main(argv=None):
    _setup_output()
    preset_language(argv)
    argparse_ru.install()
    parser = build_parser()
    # `--lang` принимается и до команды, и после неё: человек пишет
    # `indexgap --lang en check` и `indexgap check --lang en` примерно поровну.
    lang_help = tr("язык вывода: en или ru. По умолчанию — из INDEXGAP_LANG "
                   "или системной локали, иначе английский")
    parser.add_argument("--lang", choices=i18n.LANGS, help=lang_help)
    # `--env-file` — так же до и после команды: файл ключей проекта (.env),
    # подключённый явно. Сам по себе .env не читается никогда.
    env_help = tr("подключить файл ключей проекта (.env): ключи из него берутся, если в "
                  "окружении их нет. Без флага — только \"env_file\" из indexgap.json")
    parser.add_argument("--env-file", default=argparse.SUPPRESS, metavar=".env",
                        help=env_help)
    # После команды флаги тоже принимаются, но в её справке не повторяются:
    # они общие и описаны один раз, в `indexgap --help`.
    for name, subparser in [*getattr(parser, "_subparsers_map", {}).items(),
                            *getattr(parser, "_aliases_map", {}).items()]:
        subparser.add_argument("--lang", choices=i18n.LANGS, help=argparse.SUPPRESS)
        if name in KEY_COMMANDS:
            subparser.add_argument("--env-file", default=argparse.SUPPRESS, metavar=".env",
                                   help=argparse.SUPPRESS)
    args, extra = parser.parse_known_args(argv)
    extra = _fill_late_positionals(parser, args, extra)
    if extra:
        parser.error("unrecognized arguments: %s" % " ".join(extra))
    if getattr(args, "cmd", None) is None:
        # `indexgap` без команды — состояние проекта, а не ошибка argparse.
        args.func = cmd_status
    if getattr(args, "lang", None):
        # Разобранный флаг — последнее слово: сокращение, которое preset не
        # узнал, иначе молча не действовало.
        i18n.set_lang(args.lang)
    # Один запуск — каждое предупреждение об устаревшем не больше одного раза.
    stability.reset()
    _warn_deprecated(args)
    _apply_aliases(args)
    _apply_online(args)
    out = sys.stdout
    sys.stdout = _PipeGuard(out)
    try:
        # Строки хода работы библиотечных функций команд — в stdout и stderr,
        # как раньше печатала сама командная строка.
        with messages.to(messages.stdout):
            _activate_env_file(args)
            return args.func(args)
    except SourceError as exc:
        # Текст ошибки мог унести ключ (ответ сервера, адрес с токеном).
        print(f"\n{keystore.mask(exc)}", file=sys.stderr)
        return 2
    except BrokenPipeError:
        # `indexgap check … | head` — обычная идиома. Отчёт на диск уже записан,
        # и ненулевой код агент прочитает как «команда упала».
        try:
            sys.stdout.close()
        except Exception:                      # noqa: BLE001
            pass
        return 0
    except KeyboardInterrupt:
        print(tr("\nПрервано."), file=sys.stderr)
        return 130
    except OSError as exc:
        # Каталог только для чтения, диск полон, нет прав: одна строка с путём
        # вместо трассировки. BrokenPipeError — тоже OSError, он выше.
        where = exc.filename or ""
        print(tr("\n{a0}: не удалось записать или прочитать ({a1}).", a0=where,
                 a1=exc.strerror or exc), file=sys.stderr)
        return 2
    finally:
        if sys.stdout is not out and isinstance(sys.stdout, _PipeGuard):
            sys.stdout = out


class _PipeGuard:
    """
    stdout, который переживает закрытый пайп.

    `indexgap check --strict | head -1`: пайп рвётся на второй строке, ещё
    до анализа. Раньше это обрывало команду с кодом 0 — отчёта нет, а
    провалившийся --strict выглядел пройденным. Теперь вывод после разрыва
    уходит в никуда, а команда доделывает работу и возвращает свой код.
    """

    def __init__(self, stream):
        self._stream = stream
        self._broken = False

    def _silence(self):
        self._broken = True
        try:
            devnull = os.open(os.devnull, os.O_WRONLY)
            os.dup2(devnull, self._stream.fileno())
            os.close(devnull)
        except (OSError, ValueError, AttributeError):
            pass

    def write(self, text):
        if self._broken:
            return len(text)
        try:
            return self._stream.write(text)
        except BrokenPipeError:
            self._silence()
            return len(text)

    def flush(self):
        if self._broken:
            return
        try:
            self._stream.flush()
        except BrokenPipeError:
            self._silence()

    def __getattr__(self, name):
        return getattr(self._stream, name)


if __name__ == "__main__":
    sys.exit(main())
