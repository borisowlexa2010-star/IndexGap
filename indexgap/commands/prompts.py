# -*- coding: utf-8 -*-
"""
`indexgap prompts lint|pack` как функция: набор вопросов для замера ИИ-ответов.

`run("lint", …)` проверяет prompts.csv и возвращает находки (`issues`) и
счёт вопросов; `run("pack", …)` пишет памятку для ручного сбора ответов в
`out` и возвращает, куда и сколько вопросов. Сеть не нужна.
"""

from __future__ import annotations

import os

from ..core import write_file
from ..messages import Sink, say, to
from ._common import _serialize_issues
from ._lazy import LazyModule
from ._result import Result, options

prompts_mod = LazyModule("prompts_mod", "prompts", globals())


def run(action: str, csv: str, *, brand: str = "", category_words: str = "",
        out: str = "paste-pack.md", engines: str = "", strict: bool = False,
        on_message: Sink = None) -> Result:
    """
    Набор вопросов — то же, что `indexgap prompts lint|pack prompts.csv`.

    lint: `brand` — название или brand.json, `category_words` — слова
    категории через запятую (или список); `exit_code` — 1 при `strict` и
    критичных находках. pack: пишет памятку в `out` для папок движков
    `engines` (через запятую или список; по умолчанию — все известные).
    """
    if action not in ("lint", "pack"):
        raise ValueError(f"action must be 'lint' or 'pack', not {action!r}")
    csv = os.fspath(csv)
    if not isinstance(category_words, str):
        category_words = ",".join(category_words)
    if not isinstance(engines, str):
        engines = ",".join(engines)
    with to(on_message):
        return _run(options(run, locals()))


def _run(args) -> Result:
    prompt_set = prompts_mod.read_prompts(args.csv)
    for problem in prompt_set["problems"]:
        say(f"  ! {problem}")
    rows = prompt_set["rows"]
    if args.action == "pack":
        engines = [e.strip() for e in args.engines.split(",") if e.strip()] \
            or list(prompts_mod.DEFAULT_ENGINES)
        write_file(args.out, prompts_mod.pack(prompt_set, engines))
        return Result({"action": "pack", "out": args.out, "prompts": len(rows),
                       "engines": engines, "problems": list(prompt_set["problems"]),
                       "sha256": prompt_set.get("sha256")})
    brand = prompts_mod.load_brand(args.brand) if args.brand else None
    words = [w.strip() for w in args.category_words.split(",") if w.strip()]
    issues = prompts_mod.lint(prompt_set, brand, words)
    discovery = sum(1 for r in rows if not r["branded"])
    critical = sum(1 for i in issues if i[0] == "critical")
    data = {"action": "lint", "prompts": len(rows), "discovery": discovery,
            "branded": len(rows) - discovery, "issues": _serialize_issues(issues),
            "problems": list(prompt_set["problems"]), "sha256": prompt_set.get("sha256"),
            "brand_checked": bool(brand),
            "category_words_checked": bool(words or (brand or {}).get("category_words"))}
    return Result(data, exit_code=1 if (args.strict and critical) else 0,
                  context={"options": args, "issues": issues})
