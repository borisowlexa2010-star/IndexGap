# -*- coding: utf-8 -*-
"""
`indexgap brief` как функция: наряды на починку по находкам `check`.

`run()` возвращает записи нарядов (`briefs` — список по схеме
`indexgap/schema/brief.schema.json`) и, если `write=True`, раскладывает их
файлами в `out_dir`.
"""

from __future__ import annotations

import os
from collections import Counter

from ..core import SourceError
from ..i18n import tr
from ..messages import Sink, to
from ._common import _analyse, _check_command
from ._lazy import LazyModule
from ._result import Result, options

repair = LazyModule("repair", "repair", globals())


def run(root: str = "", site: str = "", *, home: str = None, config: str = "",
        profile: str = "", out_dir: str = "indexgap-briefs", limit: int = 50,
        dataset: str = None, keyword: str = "keyword", robots: str = None,
        no_content: bool = False, no_aeo: bool = False, write: bool = False,
        on_message: Sink = None) -> Result:
    """
    Наряды на починку — то же, что `indexgap brief`.

    Без `write` ничего не пишет (пробный прогон). Возвращает `Result`:
    `briefs` — записи нарядов (name, kind, title, body, count …), `kinds` —
    сколько нарядов какого вида, `pages` — сколько нарядов на страницы
    выписано бы при `limit`; с `write` ещё `dir`, `written` и `skipped`.
    """
    root = os.fspath(root or "")
    with to(on_message):
        return _run(options(run, locals()))


def _run(args) -> Result:
    if args.limit < 0:
        raise SourceError(tr("--limit не может быть отрицательным"))
    got = _analyse(args)
    pages, project, analysis = got["pages"], got["project"], got["analysis"]

    briefs = repair.build(
        pages, analysis, cfg=project.get("checks"),
        template_notes=got["template_notes"],
        rows_by_key=(got["content"] or {}).get("matched"),
        profile_title=project.get("_profile_title", ""), site=args.site,
        root=args.root, verify=_check_command(args), stack=got["stack"])
    by_kind = Counter(b["kind"] for b in briefs)
    page_briefs = by_kind.get("page", 0)
    data = {"site": args.site, "briefs": briefs, "kinds": dict(by_kind),
            "pages": min(page_briefs, args.limit) if args.limit else page_briefs,
            "written": [], "skipped": 0, "dir": None}
    if briefs and args.write:
        written = repair.write(briefs, args.out_dir, args.limit)
        data.update(dir=written["dir"], written=list(written["written"]),
                    skipped=written["skipped"])
    return Result(data, context={"options": args})
