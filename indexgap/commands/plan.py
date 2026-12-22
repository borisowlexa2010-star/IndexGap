# -*- coding: utf-8 -*-
"""
`indexgap plan` как функция: разбор семантики и заготовки под генерацию.

`run()` возвращает разбор — те же ключи, что `plan --json-out` пишет в
файл (`total`, `keep`, `rejected`, `near_synonyms`, `warnings`,
`positions`). С `write=True` раскладывает заготовки в `out_dir`; что
записано — в `tasks` (в JSON-файл разбора это поле не идёт).
"""

from __future__ import annotations

import os
import string

from ..core import SourceError
from ..i18n import tr
from ..messages import Sink, say, to
from ._common import as_list, resolve_keyword_field, stamp
from ._lazy import LazyModule
from ._result import Result, options

generate = LazyModule("generate", "generate", globals())


def run(dataset: str = "", *, keyword: str = "keyword", positions=None,
        out_dir: str = "content", pattern: str = "{slug}/index.md", min_words: int = 350,
        min_filled: float = 0.0, brief: str = None, write: bool = False,
        on_message: Sink = None) -> Result:
    """
    Разбор семантики — то же, что `indexgap plan`.

    `dataset` — CSV или XLSX с ключами; без него ключи берутся из выгрузок
    трекера позиций `positions` (путь или список, можно `topvisor=файл`).
    Без `write` файлов не создаёт. `exit_code` — 1, если часть заготовок не
    записалась.
    """
    dataset = os.fspath(dataset or "")
    positions = as_list(positions)
    with to(on_message):
        return _run(options(run, locals()))


def _run(args) -> Result:
    # Доля — от 0 до 1: `--min-filled 5` молча отбраковывал все строки,
    # даже заполненные целиком.
    if not 0 <= args.min_filled <= 1:
        raise SourceError(tr("--min-filled — доля заполненных колонок, от 0 до 1 "
                             "(например 0.5), а не {a0}", a0=args.min_filled))
    if args.min_words < 0:
        raise SourceError(tr("--min-words не может быть отрицательным"))
    positions = None
    if args.positions:
        from .. import trackers
        positions = trackers.load(args.positions)
    elif not args.dataset:
        raise SourceError(tr("Нужен датасет с семантикой (CSV или XLSX) или выгрузка трекера "
                             "позиций: --positions topvisor.csv"))
    own_dataset = bool(args.dataset)
    if own_dataset:
        data = generate.read_dataset(args.dataset)
    else:
        data = trackers.as_dataset(positions["rows"])
        args.dataset = args.positions[0]
        args.keyword = "keyword"
    rows, fields = data["rows"], data["fields"]
    for problem in data["problems"]:
        say(f"  ! {problem}")
    if data["encoding"] not in ("utf-8", "utf-8-sig"):
        say(tr("  ! файл прочитан как {a0}; для надёжности пересохрани его в UTF-8", a0=data['encoding']))
    if not rows:
        raise SourceError(tr("{a0}: ни одной строки с данными.", a0=args.dataset))
    resolve_keyword_field(args, fields, args.dataset)

    generate.check_pattern(args.pattern, fields)

    cfg = {"min_fields_filled": args.min_filled} if args.min_filled else {}
    # Собственный slug — адрес целиком, только если шаблон пути не берёт
    # других колонок: `{city}/{slug}` разводит одинаковые slug по каталогам.
    names = {name.split(".")[0].split("[")[0] for _l, name, _s, _c
             in string.Formatter().parse(args.pattern) if name}
    cfg["own_slug_is_path"] = names <= {"slug"}
    lines = data.get("lines")
    audit = generate.audit_dataset(rows, fields, args.keyword, cfg, lines=lines)

    position_gap = ranked = wrong = None
    if positions is not None:
        position_gap = trackers.gap(positions["rows"])
        ranked = trackers.overlap(positions["rows"], [k for _i, k, _s, _r in audit["keep"]])
        # Без датасета адреса взяты из самого трекера: сверять их не с чем.
        if own_dataset:
            wrong = trackers.wrong_page(positions, trackers.assigned_pages(rows, args.keyword))

    result = Result(stamp({
        "positions": None if positions is None else {
            "files": positions["files"], "gap": position_gap, "ranked": ranked, "wrong_page": wrong,
            "markets": trackers.gap_by_market(positions["markets"])},
        "total": audit["total"],
        "keep": [{"row": lines[i] if lines else i + 2, "keyword": k, "slug": s,
                  "intent": generate.query_intent(k)}
                 for i, k, s, _ in audit["keep"]],
        "rejected": audit["rejected"],
        "near_synonyms": [{"kept": a, "dropped": b} for a, b, _ in audit["near_synonyms"]],
        "warnings": audit["warnings"],
    }), context={"options": args, "audit": audit, "positions": positions,
                 "position_gap": position_gap, "ranked": ranked, "wrong_page": wrong})

    if args.write:
        text = tr(generate.DEFAULT_BRIEF)
        if args.brief:
            from ..core import read_text
            text, _ = read_text(args.brief)
        tasks = generate.write_tasks(audit, args.out_dir, args.keyword,
                                     path_pattern=args.pattern,
                                     brief=text,
                                     min_words=args.min_words)
        result["tasks"] = {"out_dir": args.out_dir, "written": tasks["written"],
                           "skipped": tasks["skipped"], "failed": tasks["failed"]}
        # Незаписанная строка — не успех: CI и агент читают код возврата.
        result.exit_code = 1 if tasks["failed"] else 0
    return result
