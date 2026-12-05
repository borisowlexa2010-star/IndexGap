# -*- coding: utf-8 -*-
"""
Стабильный программный интерфейс indexgap. / Stable Python API.

Всё, что здесь перечислено в `__all__`, сохраняет имя и смысл в пределах
мажорной версии. Остальные модули пакета — внутренние: их функции меняются
вместе с командами.

    from indexgap import api

    result = api.check("out/", site="https://lumenly.example")
    for issue in result["issues"]:
        print(issue["level"], issue["code"], issue["url"])

    api.finding("robots-blocks-all").weight     # 1
    api.schema("check")["required"]             # ключи, которые есть всегда
    api.version()                                # "2.4.0"

`check` и `doctor` запускают ту же команду, что и командная строка, и
возвращают те же данные, что она пишет в JSON рядом с отчётом (поле
`schema` — версия формата). Сеть они трогают только по флагам, которые
переданы явно в `args` (`--live`, `--probe-bots` и т. п. или общий `--online`,
который включает все чтения из сети команды), как и сама команда. Имена флагов
— те же, что в командной строке (словарь флагов — STABILITY.md); устаревшие
имена работают и предупреждают в stderr, а значит и в `output`.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
from typing import Dict, Iterable, List, Optional, Tuple

from . import __version__
from . import findings as _findings
from .findings import Finding

__all__ = ["version", "check", "doctor", "findings", "finding", "families", "commands",
           "schema", "Finding", "IndexgapError"]


class IndexgapError(RuntimeError):
    """Команда завершилась ошибкой; `output` — то, что она напечатала."""

    def __init__(self, message: str, code: int, output: str = ""):
        super().__init__(message)
        self.code = code
        self.output = output


def version() -> str:
    """Версия установленного пакета, например "2.4.0"."""
    return __version__


def findings() -> Dict[str, Finding]:
    """Реестр находок только для чтения: код → `Finding` (семейство, вес, область, описание, починка)."""
    return _findings.FINDINGS


def finding(code: str) -> Optional[Finding]:
    """Одна находка реестра по коду или None, если такого кода нет."""
    return _findings.get(code)


def families() -> Dict[str, Tuple[str, ...]]:
    """Семейства проверок по порядку документации: slug → коды."""
    return _findings.families()


def commands() -> List[Dict[str, Optional[str]]]:
    """
    Команды командной строки и их стабильность.

    Каждая запись: `name`, `stability` ("stable", "experimental" или
    "deprecated") и `replacement` — чем заменить устаревшую команду (иначе None).
    Правила — STABILITY.md.
    """
    from . import cli, stability
    names = list(cli.build_parser()._subparsers_map)
    return [{"name": name, "stability": stability.of(name),
             "replacement": stability.DEPRECATED_COMMANDS.get(name)} for name in names]


_SCHEMAS = ("check", "doctor", "brief")


def schema(name: str) -> dict:
    """
    JSON Schema (draft 2020-12) данных команды: "check", "doctor" или "brief".

    Схемы лежат в пакете (`indexgap/schema/<name>.schema.json`) и описывают
    JSON, который пишут `check` и `doctor` (и возвращают `check()` и
    `doctor()` здесь), и наряды `brief` в виде списка записей. Объекты открыты:
    в минорном выпуске ключи могут добавиться. Каждый вызов отдаёт свежую
    копию — её можно менять. Неизвестное имя — `ValueError`.
    """
    if name not in _SCHEMAS:
        raise ValueError(f"unknown schema {name!r}: expected one of {', '.join(_SCHEMAS)}")
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema",
                        f"{name}.schema.json")
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _run(command: str, root: str, site: Optional[str], args: Iterable[str],
         out_name: str) -> dict:
    from . import cli
    with tempfile.TemporaryDirectory(prefix="indexgap-api-") as tmp:
        argv = [command]
        if root:
            argv.append(os.fspath(root))
        if site:
            argv += ["--site", site]
        argv += [str(a) for a in args]
        argv += ["--out", os.path.join(tmp, out_name)]
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = cli.main(argv)
        output = buffer.getvalue()
        json_path = os.path.join(tmp, os.path.splitext(out_name)[0] + ".json")
        if not os.path.isfile(json_path):
            raise IndexgapError(f"indexgap {command} failed (exit code {code})",
                                code or 2, output)
        with open(json_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    if isinstance(data, dict):
        data["exit_code"] = code or 0
        data["output"] = output
    return data


def check(root: str = "", site: Optional[str] = None, *, args: Iterable[str] = ()) -> dict:
    """
    Все локальные проверки каталога сборки — то же, что `indexgap check`.

    `root` — каталог со страницами (по умолчанию из indexgap.json), `site` —
    адрес сайта. `args` — остальные флаги команды как в командной строке,
    например `["--dataset", "rows.csv", "--strict"]`; `--out` задаёт сама
    функция. Возвращает данные отчёта (`issues`, `pages`, `schema`, …) плюс
    `exit_code` и напечатанный текст в `output`. Если команда не дошла до
    отчёта, бросает `IndexgapError`.
    """
    return _run("check", root, site, args, "indexgap-check.html")


def doctor(root: str = "", site: Optional[str] = None, *, args: Iterable[str] = ()) -> dict:
    """
    Воронка «сгенерировано → sitemap → индекс» — то же, что `indexgap doctor`.

    Аргументы — как у `check`; выгрузки передаются флагами в `args`, например
    `["--sitemap", "out/sitemap.xml", "--indexed", "google=gsc.csv"]`.
    Возвращает данные отчёта (`funnel`, `causes`, `segments`, …) плюс
    `exit_code` и `output`.
    """
    return _run("doctor", root, site, args, "indexgap-doctor.html")
