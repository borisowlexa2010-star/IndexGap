# -*- coding: utf-8 -*-
"""
Стабильный программный интерфейс indexgap. / Stable Python API.

Всё, что здесь перечислено в `__all__`, сохраняет имя и смысл в пределах
мажорной версии. Остальные модули пакета — внутренние: их функции меняются
вместе с командами.

    from indexgap import api

    result = api.check("out/", site="https://lumenly.example", dataset="rows.csv")
    for issue in result["issues"]:
        print(issue["level"], issue["code"], issue["url"])

    api.finding("robots-blocks-all").weight     # 1
    api.schema("check")["required"]             # ключи, которые есть всегда
    api.version()                                # "3.0.0"

Функции команд (`check`, `doctor`, `brief`, `plan`, `sitemap`, `indexnow`,
`markets`, `engines`) с 3.0 вызывают библиотечные функции
`indexgap.commands` напрямую: без командной строки, без argv и без перехвата
stdout. Они ничего не печатают — ни в stdout, ни в stderr — и возвращают
словарь: те же данные, что команда пишет в JSON (для `check` и `doctor` —
по схеме `api.schema(...)`, поле `schema` — версия формата), плюс
`exit_code` — код возврата командной строки — и `output` — строки хода
работы, которые командная строка напечатала бы до итоговой сводки.

Параметры — флаги команды как именованные аргументы Python: `--no-aeo` →
`no_aeo=True`, `--indexed google=gsc.csv` → `indexed=["google=gsc.csv"]`.
Прежний способ — список флагов в `args` — работает: он разбирается тем же
разборщиком, что и командная строка, но команда не запускается. Сеть
функции трогают только по явно переданным аргументам (`live=True`,
`probe_bots=True`, `online=True` — все чтения команды сразу, `fetch=True`),
а во внешний сервис пишет только `send=True` — те же правила, что у флагов
(STABILITY.md). Ошибка входа — `IndexgapError` с кодом 2.
"""

from __future__ import annotations

import json
import os
from typing import Dict, Iterable, List, Optional, Tuple

from . import __version__
from . import findings as _findings
from . import messages as _messages
from .findings import Finding

__all__ = ["version", "check", "doctor", "brief", "plan", "sitemap", "indexnow", "markets",
           "engines", "findings", "finding", "families", "commands", "schema", "Finding",
           "IndexgapError"]


class IndexgapError(RuntimeError):
    """Команда завершилась ошибкой; `output` — её строки хода работы и текст ошибки."""

    def __init__(self, message: str, code: int, output: str = ""):
        super().__init__(message)
        self.code = code
        self.output = output


def version() -> str:
    """Версия установленного пакета, например "3.0.0"."""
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
    `doctor()` здесь), и наряды `brief` в виде списка записей (поле
    `briefs` у `brief()` здесь). Объекты открыты: в минорном выпуске ключи
    могут добавиться. Каждый вызов отдаёт свежую копию — её можно менять.
    Неизвестное имя — `ValueError`.
    """
    if name not in _SCHEMAS:
        raise ValueError(f"unknown schema {name!r}: expected one of {', '.join(_SCHEMAS)}")
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema",
                        f"{name}.schema.json")
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


# ── команды ──────────────────────────────────────────────────────────────────

def _jsonable(value) -> object:
    """
    Данные — такими, какими их прочитал бы JSON-файл команды: кортежи —
    списки, множества — отсортированные списки, ключи в тексте ошибок — `***`.
    """
    from . import keys

    def default(obj):
        if isinstance(obj, (set, frozenset)):
            return sorted(obj)
        return str(obj)

    text = json.dumps(value, ensure_ascii=False, default=default)
    return json.loads(keys.mask_report(text))


def _flags(command: str, positional: list, args: Iterable[str], sink) -> dict:
    """
    Флаги командной строки (`args` из 2.x) → именованные аргументы функции.

    Разбирает тот же разборщик, что у `indexgap <команда>`, но команду не
    запускает. Ошибка разбора — IndexgapError; предупреждения об устаревших
    флагах уходят в `output`.
    """
    import argparse

    from . import cli, i18n, stability

    class _Stop(Exception):
        pass

    parser = cli.build_parser()
    sub = parser._subparsers_map[command]
    sub.add_argument("--lang", choices=i18n.LANGS, help=argparse.SUPPRESS)
    sub.add_argument("--env-file", default=argparse.SUPPRESS, help=argparse.SUPPRESS)

    def error(message):
        raise _Stop(f"indexgap {command}: error: {message}")

    for p in (parser, sub):
        p.error = error
    argv = [command] + [str(a) for a in positional] + [str(a) for a in args]
    try:
        ns, extra = parser.parse_known_args(argv)
        extra = cli._fill_late_positionals(parser, ns, extra)
        if extra:
            error("unrecognized arguments: %s" % " ".join(extra))
    except _Stop as exc:
        raise IndexgapError(str(exc), 2, str(exc) + "\n")
    cli._apply_aliases(ns)
    cli._apply_online(ns)
    with _messages.to(sink):
        for key in getattr(ns, "_deprecated_flags", None) or ():
            stability.warn(key, stream=_messages.Stream(err=True))
    return {k: v for k, v in vars(ns).items() if not k.startswith("_")
            and k not in ("cmd", "func")}


def _run(command: str, module: str, positional: dict, args: Iterable[str],
         options: dict, out: Optional[str] = None) -> dict:
    """Библиотечная функция команды: сообщения — в `output`, ошибка — IndexgapError."""
    import importlib
    import inspect

    from . import i18n, keys, stability
    from .commands import _common
    from .core import SourceError

    lib = importlib.import_module(f".commands.{module}", __package__)
    params = inspect.signature(lib.run).parameters
    unknown = sorted(set(options) - set(params) - {"lang", "env_file"})
    if unknown or "on_message" in options:
        raise TypeError(f"{command}() got unexpected keyword argument(s): "
                        f"{', '.join(unknown or ['on_message'])}")
    collector = _messages.Collector()
    stability.reset()
    kwargs = {}
    if args:
        # Позиционные аргументы команды (каталог, датасет, действие) — в том
        # же порядке, что в командной строке; адрес сайта — флаг --site.
        cli_positional = [os.fspath(v) for k, v in positional.items() if k != "site" and v]
        kwargs.update(_flags(command, cli_positional, args, collector))
    for name, value in positional.items():
        if value or name not in kwargs:
            kwargs[name] = value
    kwargs.update(options)
    lang = kwargs.pop("lang", None)
    env_file = kwargs.pop("env_file", "") or ""
    kwargs = {k: v for k, v in kwargs.items() if k in params and k != "on_message"}
    was = i18n.get_lang()
    try:
        if lang:
            i18n.set_lang(lang)
        with _messages.to(collector):
            from types import SimpleNamespace
            _common._activate_env_file(SimpleNamespace(env_file=env_file,
                                                       config=kwargs.get("config", "")))
            result = lib.run(**kwargs, on_message=collector)
            if out:
                lib.save(result, out)
    except SourceError as exc:
        text = keys.mask(exc)
        raise IndexgapError(text, 2, collector.text + f"\n{text}\n")
    except OSError as exc:
        where = exc.filename or ""
        text = f"{where}: {exc.strerror or exc}"
        raise IndexgapError(text, 2, collector.text + f"\n{text}\n")
    finally:
        i18n.set_lang(was)
    data = _jsonable(result)
    if not isinstance(data, dict):
        data = {"data": data}
    data["exit_code"] = result.exit_code
    data["output"] = keys.mask_report(collector.text)
    return data


def check(root: str = "", site: Optional[str] = None, *, args: Iterable[str] = (),
          out: Optional[str] = None, **options) -> dict:
    """
    Все локальные проверки каталога сборки — то же, что `indexgap check`.

    `root` — каталог со страницами (по умолчанию из indexgap.json), `site` —
    адрес сайта. Остальное — флаги команды именованными аргументами:
    `dataset="rows.csv"`, `sitemap=["public/sitemap.xml"]`,
    `indexed=["google=gsc.csv"]`, `baseline="old.json"`, `strict=True`,
    `no_aeo=True` … (или по-старому списком флагов в `args`). `out` —
    записать ещё HTML-отчёт и JSON, как `--out`. Возвращает данные отчёта
    (`issues`, `pages`, `schema`, …) плюс `exit_code` и `output`. Если
    команда не дошла до отчёта, бросает `IndexgapError`.
    """
    return _run("check", "check", {"root": root, "site": site or ""}, args, options, out)


def doctor(root: str = "", site: Optional[str] = None, *, args: Iterable[str] = (),
           out: Optional[str] = None, **options) -> dict:
    """
    Воронка «сгенерировано → sitemap → индекс» — то же, что `indexgap doctor`.

    Аргументы — как у `check`; выгрузки: `sitemap=["out/sitemap.xml"]`,
    `indexed=["google=gsc.csv"]`, `logs=["access.log"]`. В сеть — только
    `live`, `probe_bots`, `probe_robots`, `verify_bots`, `online`; `send=True`
    с `market="CN"` отправляет страницы в Baidu. Возвращает данные отчёта
    (`funnel`, `causes`, `segments`, …) плюс `exit_code` и `output`.
    """
    return _run("doctor", "doctor", {"root": root, "site": site or ""}, args, options, out)


def brief(root: str = "", site: Optional[str] = None, *, args: Iterable[str] = (),
          **options) -> dict:
    """
    Наряды на починку — то же, что `indexgap brief`.

    Возвращает `briefs` — записи нарядов (схема `api.schema("brief")`),
    `kinds` — сколько нарядов какого вида, и, с `write=True`, `dir`,
    `written`, `skipped` — что разложено файлами в `out_dir`.
    """
    return _run("brief", "brief", {"root": root, "site": site or ""}, args, options)


def plan(dataset: str = "", *, args: Iterable[str] = (), **options) -> dict:
    """
    Разбор семантики — то же, что `indexgap plan`.

    Возвращает разбор (`total`, `keep`, `rejected`, `near_synonyms`,
    `warnings`, `positions` — как `--json-out`), с `write=True` — ещё `tasks`.
    """
    return _run("plan", "plan", {"dataset": dataset}, args, options)


def sitemap(root: str = "", site: Optional[str] = None, *, args: Iterable[str] = (),
            **options) -> dict:
    """
    Собрать sitemap — то же, что `indexgap sitemap`: пишет sitemap в
    `out_dir` (по умолчанию к страницам) и манифест. Возвращает сводку:
    `included`, `excluded`, `files`, `removed`, `warnings`, …
    """
    return _run("sitemap", "sitemap", {"root": root, "site": site or ""}, args, options)


def indexnow(action: str, root: str = "", *, args: Iterable[str] = (), **options) -> dict:
    """
    IndexNow — то же, что `indexgap indexnow setup|push`. Без `send=True` —
    пробный прогон: ничего не отправляется. Возвращает, что сделано или
    ушло бы (`projects`, `urls`, `outcome` …).
    """
    if action not in ("setup", "push"):
        raise ValueError(f"action must be 'setup' or 'push', not {action!r}")
    return _run("indexnow", "indexnow", {"action": action, "root": root}, args, options)


def markets(countries=None, *, args: Iterable[str] = (), **options) -> dict:
    """
    Карта рынков — то же, что `indexgap markets --json`: `countries` — коды
    стран или группы ("RU,KZ", ["ARAB"]); по умолчанию из indexgap.json.
    """
    if countries is not None:
        options["countries"] = countries
    return _run("markets", "markets", {}, args, options)


def engines(*, args: Iterable[str] = (), **options) -> dict:
    """
    Покрытие индексов — то же, что `indexgap engines --json`: `source`,
    `date` и `projects`. Только файлы, сеть не нужна.
    """
    return _run("engines", "engines", {}, args, options)
