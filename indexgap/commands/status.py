# -*- coding: utf-8 -*-
"""
`indexgap status` (и `indexgap` без команды) как функция: состояние проекта.

`run()` возвращает, что уже есть у проекта: найденный indexgap.json
(`config`), сайт и каталог страниц, быструю сводку `check`, данные для
`doctor` (sitemap сборки и выгрузки консолей), рынки, сколько интеграций
подключено, и следующие команды (`next`). Сеть не трогается.
"""

from __future__ import annotations

import os
import shlex
from collections import Counter
from types import SimpleNamespace

from ..core import SourceError
from ..i18n import tr
from ..messages import Sink, to
from ._common import _analyse, _config_data, _cwd_cite_config, apply_project_defaults
from ._lazy import LazyModule
from ._result import Result, options

markets = LazyModule("markets", "markets", globals())

# Выгрузки консолей, которые узнаются по имени файла: движок для --indexed.
EXPORT_HINTS = (("gsc", "google"), ("search-console", "google"), ("searchconsole", "google"),
                ("google", "google"), ("bing", "bing"), ("yandex", "yandex"),
                ("webmaster", "yandex"))
# Файлы `bing pull` и `yandex pull` без списка страниц в индексе: в `--indexed`
# им нельзя, хотя в имени и стоит движок.
NOT_PAGES = ("bing-queries.csv", "bing-crawl-issues.csv", "yandex-queries.csv",
             "yandex-problems.csv")
EXPORT_EXT = (".csv", ".zip", ".xlsx")


def run(*, root: str = "", site: str = "", config: str = "", on_message: Sink = None) -> Result:
    """
    Состояние проекта — то, что печатает `indexgap status`.

    Без indexgap.json возвращает `{"config": None}`. Иначе: `config`,
    `site`, `root`, `check` (страниц, критичных, внимание — или None и
    причина в `check_error`), `sitemap`, `exports` (движок и путь),
    `markets`, `integrations` (`configured`, `total`) и `next` — до трёх
    следующих команд с готовыми флагами (`command`, `why`).
    """
    root = os.fspath(root or "")
    config = os.fspath(config or "")
    with to(on_message):
        return _run(options(run, locals()))


def _posix(path: str) -> str:
    """Путь для печатной команды: с `/` вместо `\\` в Windows."""
    return path.replace(os.sep, "/") if os.sep != "/" else path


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
            if low in NOT_PAGES:
                continue
            if not low.endswith(EXPORT_EXT) or not os.path.isfile(os.path.join(folder, name)):
                continue
            engine = next((e for hint, e in EXPORT_HINTS if hint in low), "")
            if engine:
                found.append((engine, os.path.join(folder, name)))
    return found


def _check_defaults() -> dict:
    """Параметры `check` по умолчанию — как у `indexgap check` без флагов."""
    import inspect

    from . import check
    return {name: p.default for name, p in inspect.signature(check.run).parameters.items()
            if name != "on_message" and p.default is not inspect.Parameter.empty}


def _status_check(args) -> tuple:
    """(сводка находок или None, причина, если check не прошёл). Строки хода глушатся."""
    from .. import messages
    ns = SimpleNamespace(**_check_defaults())
    ns.root, ns.site, ns.config = args.root, args.site or "", args.config or ""
    ns.sitemap, ns.indexed = None, None
    parent = messages._SINK.get()

    def errors_only(text, err):
        if err and parent is not None:
            parent(text, err)

    try:
        with to(errors_only):
            got = _analyse(ns)
    except SourceError as exc:
        return None, str(exc).strip().splitlines()[0]
    levels = Counter(i[0] for i in got["analysis"]["issues"])
    return {"pages": len(got["pages"]), "critical": levels.get("critical", 0),
            "warning": levels.get("warning", 0)}, ""


def _run(args) -> Result:
    path = apply_project_defaults(args)
    if not path:
        return Result({"config": None}, context={"options": args})
    base = os.path.dirname(os.path.abspath(path))
    data = _config_data(path)
    nexts = []

    # check — всегда: он локальный и дешёвый.
    if args.root and os.path.isdir(args.root):
        summary, why = _status_check(args)
    else:
        summary, why = None, tr("каталога страниц нет")
    if summary:
        nexts.append(("indexgap check", tr("полный отчёт и первые три правки")
                      if summary["critical"] or summary["warning"]
                      else tr("отчёт и JSON для CI")))
    else:
        nexts.append(("indexgap check", tr("увидеть ошибку целиком")))

    # doctor — когда есть с чем сверять: sitemap сборки или выгрузки консолей.
    sitemap = os.path.join(args.root, "sitemap.xml") if args.root else ""
    sitemap = sitemap if sitemap and os.path.isfile(sitemap) else ""
    exports = _console_exports(base)
    if sitemap or exports:
        command = "indexgap doctor" + "".join(
            f" --indexed {engine}={shlex.quote(_rel(p))}" for engine, p in exports)
        nexts.append((command, tr("где страницы теряются между sitemap и индексом")))

    # engines — когда заданы рынки.
    codes, _bad = markets.parse(data.get("markets"))
    if codes:
        nexts.append(("indexgap engines", tr("какие индексы рынков покрыты и что сделать "
                                             "сегодня")))

    # integrations — одна строка, без сети.
    from .. import integrations as integ
    counted = integ.run(send=False, cite_cfg=_cwd_cite_config())
    if not counted["configured"]:
        nexts.append(("indexgap integrations", tr("какие ключи что открывают")))

    result = {
        "config": path, "site": args.site or "", "root": args.root or "",
        "check": summary, "check_error": why or None,
        "sitemap": sitemap or None,
        "exports": [{"engine": engine, "path": p} for engine, p in exports],
        "markets": codes,
        "integrations": {"configured": counted["configured"], "total": counted["total"]},
        "next": [{"command": command, "why": reason} for command, reason in nexts[:3]],
    }
    return Result(result, context={"options": args})
