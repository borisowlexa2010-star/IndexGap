# -*- coding: utf-8 -*-
"""
`indexgap mcp` — MCP-сервер на stdio, только стандартная библиотека.

JSON-RPC 2.0, по сообщению в строке. Поддерживаются обе схемы протокола:
рукопожатие `initialize` (ревизии 2024-11-05 … 2025-11-25) и ревизия
2026-07-28 без сессии — `server/discover` и версия протокола в `_meta`
каждого запроса. Возможность у сервера одна — инструменты (`tools`).

**Инструмент — одна запись в TOOLS.** Запись говорит, какой команде он
соответствует, какие аргументы инструмента в какие флаги превращаются, где
лежит JSON результата и какие аргументы ходят в сеть. Инструменты с ключом
`api` (check, doctor, markets, sitemap) зовут функцию `indexgap.api` с
именованными аргументами: она возвращает данные и строки хода работы (`log`)
и ничего не печатает. Остальные пока выполняют команду в том же процессе
через `cli.main`: её печать собирается в журнал, а JSON читается из файла,
который она записала, или из её вывода. `argv` в ответе — равносильная
командная строка.

Правила безопасности, которые здесь не обойти:

- stdout принадлежит протоколу. Перед запуском дескриптор 1 копируется для
  ответов, а на его место встаёт stderr: что бы ни напечатал код пакета или
  запущенный им процесс (браузер у `fetch --render`), в поток JSON-RPC оно
  не попадёт.
- Сеть — только с `send: true`. Аргумент, который ходит в сеть (`--live`,
  `--probe-bots`, URL вместо файла sitemap…), без него — ошибка инструмента
  с объяснением, а не тихий запрос.
- Пишется только в `out_dir`. Не задан — во временный каталог, путь к которому
  возвращается. Отчёты, sitemap и манифест ложатся туда же.
- Пути аргументов и `out_dir` — только внутри каталога, где запущен сервер,
  или каталогов из INDEXGAP_MCP_ROOTS. Хранилище ключей и файлы `.env` не
  читаются никогда, а значения ключей в ответе заменены на `***`.
"""

from __future__ import annotations

import contextlib
import csv
import io
import json
import os
import re
import sys
import tempfile
import traceback

from . import stability
from .i18n import N_, tr

SERVER_NAME = "indexgap"
# Рукопожатие `initialize`: новая версия первой. Клиент, назвавший одну из
# них, получает её же; назвавший незнакомую — самую новую из этих.
HANDSHAKE_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
STATELESS_VERSIONS = ("2026-07-28",)
VERSION_KEY = "io.modelcontextprotocol/protocolVersion"
SERVER_INFO_KEY = "io.modelcontextprotocol/serverInfo"

PARSE_ERROR, INVALID_REQUEST, METHOD_NOT_FOUND, INVALID_PARAMS, INTERNAL_ERROR = (
    -32700, -32600, -32601, -32602, -32603)
UNSUPPORTED_VERSION = -32022

MAX_TEXT = 200_000


# ── реестр инструментов ──────────────────────────────────────────────────────
#
# Параметр: (имя, тип JSON Schema, флаг CLI, описание, свойства).
#   флаг "" — позиционный аргумент; "-" — не передаётся в CLI (обрабатывается
#   отдельно); тип "boolean" превращается в флаг без значения, "array" —
#   в повторённый флаг.
#   свойства: "required" — обязательный; "net" — ходит в сеть, нужен send;
#   "url" — ходит в сеть, только если значение — адрес http(s); "path" —
#   путь, который должен лежать внутри разрешённых каталогов (`allowed_roots`);
#   "path?" — то же, если значение похоже на путь (brand: файл или имя).

def P(name, kind, flag, about, *props):
    return {"name": name, "type": kind, "flag": flag, "about": about, "props": set(props)}


_ROOT = P("root", "string", "", N_("каталог со сборкой или страницами; по умолчанию из indexgap.json"), "path")
_SITE = P("site", "string", "--site", N_("адрес сайта целиком, со схемой"))
_CONFIG = P("config", "string", "--config", N_("путь к indexgap.json"), "path")
_PROFILE = P("profile", "string", "--profile", N_("тип контента: catalog, events, ugc"))
_SITEMAP = P("sitemap", "array", "--sitemap",
             N_("путь к sitemap.xml; адрес http(s) скачивается и требует send: true"), "url", "path")
_INDEXED = P("indexed", "array", "--indexed",
             N_("выгрузки индексации: [движок=]файл (CSV, XLSX, JSON)"), "path")
_DATASET = P("dataset", "string", "--dataset", N_("семантика (CSV или XLSX) для сверки фактов"), "path")
_SEND = P("send", "boolean", "-",
          N_("разрешить сеть: без него аргументы, которые ходят в сеть, отклоняются"))
_TV_PROJECT = P("project_id", "string", "--project-id",
                N_("номер проекта Топвизора (его даёт topvisor_projects)"), "required")
_TV_REGIONS = P("regions", "string", "--regions",
                N_("индексы регионов через запятую, например 1,2; по умолчанию все"))
_TV_FROM = P("from", "string", "--from", N_("начало периода, ГГГГ-ММ-ДД; по умолчанию 30 дней назад"))
_TV_TO = P("to", "string", "--to", N_("конец периода, ГГГГ-ММ-ДД; по умолчанию сегодня"))
_TV_FETCH = P("fetch", "boolean", "--fetch", N_("сходить в Topvisor API"), "net")

TOOLS = [
    {"name": "doctor", "command": ["doctor"], "api": "doctor",
     "out": ("--out", "indexgap-doctor.json"),
     "title": N_("Воронка: сгенерировано → sitemap → индекс"),
     "about": N_("Воронка от сгенерированных страниц через sitemap к индексам поисковиков "
                 "по выгрузкам консолей, логам ботов и замерам цитирования; возвращает JSON "
                 "отчёта doctor. Локально; live, probe_bots, probe_robots, verify_bots, online "
                 "(все четыре сразу) и sitemap по адресу ходят в сеть и требуют send: true; "
                 "send с market CN отправляет китайские страницы в Baidu."),
     "params": [_ROOT, _SITE, _CONFIG, _PROFILE, _SITEMAP, _INDEXED,
                P("logs", "array", "--logs", N_("access-логи сервера (combined, JSON, .gz)"), "path"),
                P("cite", "array", "--cite", N_("результаты indexgap cite (JSON)"), "path"),
                P("market", "array", "--market", N_("рынок, например CN")),
                P("baseline", "string", "--baseline", N_("прошлый JSON doctor для сравнения"), "path"),
                P("live", "boolean", "--live", N_("проверить вживую адреса, которых нет на сайте"), "net"),
                P("probe_bots", "boolean", "--probe-bots", N_("открыть главную как боты ИИ"), "net"),
                P("probe_robots", "boolean", "--probe-robots", N_("прочитать живой robots.txt"), "net"),
                P("verify_bots", "boolean", "--verify-bots", N_("проверить адреса ботов по DNS"), "net"),
                P("online", "boolean", "--online",
                  N_("все чтения из сети команды сразу: live, probe_bots, probe_robots, "
                     "verify_bots"), "net"),
                dict(_SEND, flag="--send")]},
    {"name": "check", "command": ["check"], "api": "check",
     "out": ("--out", "indexgap-check.json"),
     "title": N_("Проверка сгенерированных страниц"),
     "about": N_("Все локальные проверки сборки: выдуманные числа, индексация, дубли, "
                 "hreflang, заголовки, разметка, машинная читаемость; возвращает JSON "
                 "отчёта check. Без сети, если sitemap — файл."),
     "params": [_ROOT, _SITE, _CONFIG, _PROFILE, _SITEMAP, _INDEXED, _DATASET,
                P("keyword", "string", "--keyword", N_("колонка с ключом в датасете")),
                P("robots", "string", "--robots", N_("путь к robots.txt проекта"), "path"),
                P("baseline", "string", "--baseline", N_("прошлый JSON check: старые находки — долг"), "path"),
                P("no_content", "boolean", "--no-content", N_("пропустить проверки текста")),
                P("no_aeo", "boolean", "--no-aeo", N_("пропустить проверки машинной читаемости")),
                P("forms", "boolean", "--forms", N_("искать формы без поля «Откуда вы о нас узнали?»")),
                _SEND]},
    {"name": "diff", "command": ["diff"], "out": ("--out", "indexgap-diff.json"),
     "title": N_("Две сборки: что сломает деплой"),
     "about": N_("Сравнивает сборку с прода и новую: пропавшие и закрытые страницы, "
                 "смена заголовков по шаблону, новые критичные находки. Без сети."),
     "params": [P("old", "string", "", N_("каталог сборки, которая сейчас на проде"), "required", "path"),
                P("new", "string", "", N_("каталог новой сборки"), "required", "path"),
                _SITE, _CONFIG, _PROFILE, _DATASET,
                P("no_checks", "boolean", "--no-checks", N_("только сравнение страниц, без check"))]},
    {"name": "cite_import", "command": ["cite"], "out": ("--out", "indexgap-cite.json"),
     "title": N_("Разбор ответов ИИ"),
     "about": N_("Разбирает ответы ИИ, собранные заранее (папка answers/<engine>/<id>.md, "
                 "open-geo, canonry, JSON cite), по prompts.csv и brand.json: кого называют, "
                 "рекомендуют и цитируют. Ничего не спрашивает у ИИ и ничего не тратит; "
                 "fetch скачивает процитированные страницы и требует send: true."),
     # Аргумент `import_answers` — как флаг CLI `--import-answers`; старое имя
     # `import` принимается молча (stability.MCP_ARG_ALIASES), в схеме его нет.
     "params": [P("import_answers", "array", "--import-answers", N_("ответы: каталог или файл; можно несколько"), "required", "path"),
                P("prompts", "string", "--prompts", N_("prompts.csv с вопросами"), "required", "path"),
                P("brand", "string", "--brand", N_("brand.json или название бренда"), "required", "path?"),
                _SITE,
                P("facts", "boolean", "--facts", N_("сверить цены и проценты из ответов с сайтом")),
                P("root", "string", "--root", N_("каталог сборки сайта для facts"), "path"),
                _DATASET,
                P("fetch", "boolean", "--fetch", N_("скачать процитированные страницы"), "net"),
                P("online", "boolean", "--online", N_("все чтения из сети команды; здесь — то же, что fetch"), "net"),
                _SEND]},
    {"name": "markets", "command": ["markets", "--json"], "api": "markets",
     "rename": {"market": "countries"}, "out": None,
     "title": N_("Карта рынков"),
     "about": N_("Какие поисковики, консоли и ИИ-поверхности нужны странам проекта, с "
                 "долями поиска и датой. Без сети."),
     # Старое имя `countries` принимается молча (stability.MCP_ARG_ALIASES).
     "params": [P("market", "string", "--market",
                  N_("рынки: коды стран или группы (ARAB, GCC) через запятую, например RU,KZ")),
                _CONFIG]},
    {"name": "integrations", "command": ["integrations", "--json"], "out": None,
     "title": N_("Внешние сервисы и ключи"),
     "about": N_("Какие ключи внешних сервисов заданы в окружении и где взять остальные. "
                 "Значения ключей не возвращаются. send: true проверяет каждый ключ одним "
                 "бесплатным запросом. В ответе и блок connectors: какие коннекторы (MCP) "
                 "дают данные для какого шага IndexGap и в каком формате файла; сам "
                 "IndexGap их не вызывает."),
     "params": [dict(_SEND, flag="--send"),
                P("connectors", "boolean", "--connectors",
                  N_("вернуть только справочник коннекторов, без ключей и сети"))]},
    {"name": "analytics", "command": ["analytics"], "out": ("--out", "indexgap-analytics.json"),
     "title": N_("Аналитика переходов из ИИ"),
     "about": N_("Регулярное выражение канала AI для GA4, сегмент Яндекс Метрики и поле "
                 "формы «Откуда вы о нас узнали?». Без сети."),
     "params": [P("ga4", "boolean", "--ga4", N_("только GA4")),
                P("metrika", "boolean", "--metrika", N_("только Яндекс Метрика")),
                P("form", "boolean", "--form", N_("только поле формы")),
                P("form_lang", "string", "--form-lang", N_("язык поля формы"))]},
    {"name": "listings", "command": ["listings"], "out": ("--out", "indexgap-listings.csv"),
     "title": N_("Каталоги и площадки"),
     "about": N_("Короткий чек-лист каталогов и площадок для продукта из brand.json. "
                 "fetch проверяет страницы из listings и требует send: true."),
     "params": [P("brand", "string", "--brand", N_("brand.json или название бренда"), "required", "path?"),
                P("only", "string", "--only", N_("группы через запятую")),
                P("fetch", "boolean", "--fetch", N_("скачать страницы из listings"), "net"),
                P("online", "boolean", "--online", N_("все чтения из сети команды; здесь — то же, что fetch"), "net"),
                _SEND]},
    {"name": "topvisor_projects", "command": ["topvisor", "projects"],
     "out": ("--out", "topvisor-projects.json"),
     "title": N_("Топвизор: проекты и регионы"),
     "about": N_("Проекты аккаунта Топвизора с поисковиками и индексами регионов — их ждут "
                 "topvisor_positions и topvisor_answers. Только чтение. Сеть — с fetch и "
                 "send: true; без них показывает запросы, которые ушли бы. Ключи "
                 "TOPVISOR_API_KEY и TOPVISOR_USER_ID берутся из окружения или хранилища."),
     "params": [_TV_FETCH, _SEND]},
    {"name": "topvisor_positions", "command": ["topvisor", "positions"],
     "out": ("--out", "topvisor-positions.csv"),
     "title": N_("Топвизор: позиции в Яндексе и Google"),
     "about": N_("История позиций проекта Топвизора: ключ, позиция, адрес, частота, дата, "
                 "поисковик, регион. CSV в out_dir читает indexgap plan --positions. Только "
                 "чтение. Сеть — с fetch и send: true; без них показывает запросы."),
     "params": [_TV_PROJECT, _TV_REGIONS, _TV_FROM, _TV_TO, _TV_FETCH, _SEND]},
    {"name": "topvisor_answers", "command": ["topvisor", "answers"],
     "out": ("--out", "topvisor-answers.json"),
     "title": N_("Топвизор: ответы Алисы AI и Google AI Overviews"),
     "about": N_("Тексты и источники ответов ИИ по ключам проекта Топвизора на последнюю "
                 "дату проверки; файл из out_dir читает cite_import. Нужен включённый в "
                 "проекте сбор ответов ИИ. Только чтение. Сеть — с fetch и send: true; без "
                 "них показывает запросы."),
     "params": [_TV_PROJECT, _TV_REGIONS, _TV_FROM, _TV_TO, _TV_FETCH, _SEND]},
    {"name": "sitemap", "command": ["sitemap"], "api": "sitemap", "out": "dir",
     "title": N_("Собрать sitemap"),
     "about": N_("Собирает sitemap из найденных страниц в out_dir (шарды, честный lastmod); "
                 "манифест публикации — там же. Пишет только в out_dir. Без сети."),
     "params": [_ROOT, _SITE, _CONFIG, _PROFILE,
                P("public_prefix", "string", "--public-prefix",
                  N_("путь на сайте, если out_dir не корень публикации"))]},
    {"name": "prompts_lint", "command": ["prompts", "lint"], "out": None, "text": True,
     "title": N_("Проверить набор вопросов"),
     "about": N_("Проверяет prompts.csv до сбора ответов: бренд в вопросах без бренда, "
                 "слова категории, дубли, слишком мало вопросов. Без сети."),
     "params": [P("csv", "string", "", N_("prompts.csv"), "required", "path"),
                P("brand", "string", "--brand", N_("brand.json или название бренда"), "path?"),
                P("category_words", "string", "--category-words", N_("слова категории через запятую"))]},
    {"name": "profiles", "command": ["profiles"], "out": None, "text": True,
     "title": N_("Профили типов контента"),
     "about": N_("Профили типов контента с порогами. Без сети."),
     "params": []},
    {"name": "skills", "command": None, "out": None,
     "title": N_("Скиллы пакета"),
     "about": N_("Скиллы IndexGap: имя, языки и назначение. Без сети."),
     "params": []},
]


def _common():
    return [P("out_dir", "string", "-",
              N_("куда писать отчёты; по умолчанию — новый временный каталог")),
            P("lang", "string", "-", N_("язык журнала: en или ru"))]


def tool_definitions() -> list:
    """Описания для tools/list. Текст — на языке вывода сервера."""
    tools = []
    for spec in TOOLS:
        properties, required = {}, []
        for param in spec["params"] + _common():
            schema = {"type": param["type"], "description": tr(param["about"])}
            if param["type"] == "array":
                schema["items"] = {"type": "string"}
            if param["name"] == "lang":
                schema["enum"] = ["en", "ru"]
            properties[param["name"]] = schema
            if "required" in param["props"]:
                required.append(param["name"])
        network = any(p["props"] & {"net", "url"} or p["name"] == "send"
                      for p in spec["params"])
        level = stability.of(spec["command"][0]) if spec["command"] else stability.STABLE
        about = tr(spec["about"])
        if level == stability.EXPERIMENTAL:
            about = tr("Экспериментальная команда: вывод и флаги могут измениться в "
                       "минорном выпуске. ") + about
        tool = {"name": spec["name"], "title": tr(spec["title"]),
                "description": about,
                # Стабильность команды (STABILITY.md) — в расширяемом поле MCP.
                "_meta": {"indexgap/stability": level},
                "inputSchema": {"type": "object", "properties": properties,
                                "additionalProperties": False},
                "annotations": {"title": tr(spec["title"]),
                                "readOnlyHint": spec["out"] is None,
                                "destructiveHint": False,
                                "idempotentHint": True,
                                "openWorldHint": network}}
        if required:
            tool["inputSchema"]["required"] = required
        tools.append(tool)
    return tools


# ── вызов ────────────────────────────────────────────────────────────────────

class ToolError(Exception):
    """Ошибка аргументов: уходит модели как результат с isError, а не как сбой протокола."""


ROOTS_ENV = "INDEXGAP_MCP_ROOTS"


def allowed_roots() -> list:
    """
    Каталоги, внутри которых инструменты читают и пишут: каталог, где запущен
    сервер (проект), или список из INDEXGAP_MCP_ROOTS через os.pathsep.

    Модель, которой подсунули текст со страницы, могла попросить `cite_import`
    прочитать ~/.ssh или хранилище ключей и получить его текст в ответе.
    """
    roots = _env_roots() or [os.getcwd()]
    return [os.path.realpath(os.path.expanduser(p.strip())) for p in roots]


def _env_roots() -> list:
    raw = os.environ.get(ROOTS_ENV) or ""
    return [p for p in raw.split(os.pathsep) if p.strip()]


_warned_broad_root = False


def _broad_root(path: str) -> bool:
    """Домашний каталог или корень файловой системы — не каталог проекта."""
    real = os.path.realpath(path)
    home = os.path.realpath(os.path.expanduser("~"))
    return real == home or os.path.dirname(real) == real


def warn_broad_root(stream=None) -> bool:
    """
    Один раз предупреждает, что сервер запущен из ~ или из `/` без INDEXGAP_MCP_ROOTS.

    Клиенты MCP часто запускают сервер из домашнего каталога, и тогда «каталог
    проекта» — это весь дом: ~/.ssh, почта, чужие проекты. Ключи сервер не
    отдаст и так, но остальное — отдаст. Отказывать не стоит (это сломало бы
    рабочие настройки), а сказать — стоит. Только в stderr: stdout — канал
    JSON-RPC, лишняя строка там ломает протокол.
    """
    global _warned_broad_root
    if _warned_broad_root or _env_roots():
        return False
    try:
        cwd = os.getcwd()
    except OSError:
        return False
    if not _broad_root(cwd):
        return False
    _warned_broad_root = True
    print("indexgap mcp: " + tr(
        "сервер запущен в {a0} — домашнем каталоге или корне файловой системы, и "
        "инструменты могут читать и писать всё внутри него. Перечисли каталоги проектов "
        "в {a1} (через «{a2}») в настройках env клиента MCP",
        a0=cwd, a1=ROOTS_ENV, a2=os.pathsep), file=stream or sys.stderr, flush=True)
    return True


def _secret_place(real: str) -> bool:
    """Хранилище ключей и файлы .env не отдаются ни при каких корнях."""
    from . import keys
    store = os.path.realpath(os.path.dirname(keys.store_path()))
    name = os.path.basename(real).lower()
    return (_within(real, store) or name == keys.FILE_NAME
            or name == ".env" or name.startswith(".env."))


def _within(path: str, root: str) -> bool:
    try:
        return os.path.commonpath([path, root]) == root
    except ValueError:                        # разные диски Windows
        return False


def check_path(value: str, name: str, roots: list = None) -> None:
    """Путь аргумента — внутри разрешённых каталогов и не к ключам. Иначе ToolError."""
    real = os.path.realpath(os.path.abspath(os.path.expanduser(value)))
    if _secret_place(real):
        raise ToolError(tr("{a0}: {a1} — файл ключей; сервер MCP его не читает",
                           a0=name, a1=value))
    roots = allowed_roots() if roots is None else roots
    if not any(_within(real, root) for root in roots):
        raise ToolError(tr("{a0}: {a1} — вне каталога проекта ({a2}). Сервер MCP читает и "
                           "пишет только там; другие каталоги перечисли в {a3}",
                           a0=name, a1=value, a2=os.pathsep.join(roots), a3=ROOTS_ENV))


def _path_of(param: dict, value: str) -> str:
    """Путь в значении аргумента — или пусто, если это адрес или имя бренда."""
    if _is_url(value):
        return ""
    if param["name"] == "indexed" and re.match(r"^[A-Za-z][\w-]*=", value) \
            and not os.path.exists(value):
        value = value.split("=", 1)[1]        # движок=файл
    if "path?" in param["props"] and not (
            os.path.exists(value) or value.lower().endswith(".json")
            or "/" in value or os.sep in value):
        return ""                             # brand: название, а не файл
    return value


def _is_url(value: str) -> bool:
    return str(value).lower().startswith(("http://", "https://"))


def resolve_aliases(spec: dict, arguments: dict) -> dict:
    """
    Старые имена аргументов (stability.MCP_ARG_ALIASES) → новые, молча, как в
    2.4. Переданы оба — значения складываются, как повторённый флаг.
    """
    if not isinstance(arguments, dict):
        return arguments
    known = {p["name"]: p for p in spec["params"] + _common()}
    out = dict(arguments)
    for old, new in stability.MCP_ARG_ALIASES.items():
        if old not in out or old in known or new not in known:
            continue
        value = out.pop(old)
        if new not in out or out[new] in (None, "", []):
            out[new] = value
        elif known[new]["type"] == "array":
            as_list = (lambda v: v if isinstance(v, list) else [v])
            out[new] = as_list(out[new]) + as_list(value)
        elif isinstance(out[new], str) and isinstance(value, str) and value:
            out[new] = f"{out[new]},{value}"
    return out


def build_argv(spec: dict, arguments: dict, out_dir: str) -> list:
    """Аргументы инструмента → argv команды. Нарушение правил — ToolError."""
    arguments = resolve_aliases(spec, arguments)
    known = {p["name"]: p for p in spec["params"] + _common()}
    unknown = sorted(set(arguments) - set(known))
    if unknown:
        raise ToolError(tr("неизвестные аргументы: {a0}", a0=", ".join(unknown)))
    send = arguments.get("send") is True
    argv = list(spec["command"] or [])
    positional = []
    for param in spec["params"]:
        name, value = param["name"], arguments.get(param["name"])
        if value is None or value is False or value == "" or value == []:
            if "required" in param["props"]:
                raise ToolError(tr("нужен аргумент {a0}", a0=name))
            continue
        kind = param["type"]
        if kind == "boolean" and not isinstance(value, bool):
            raise ToolError(tr("{a0} — true или false", a0=name))
        if kind == "string" and not isinstance(value, str):
            raise ToolError(tr("{a0} — строка", a0=name))
        if kind == "array":
            if isinstance(value, str):
                value = [value]
            if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                raise ToolError(tr("{a0} — список строк", a0=name))
        values = value if isinstance(value, list) else [value]
        if not send and ("net" in param["props"]
                         or ("url" in param["props"] and any(_is_url(v) for v in values))):
            raise ToolError(tr("{a0} ходит в сеть: добавь send: true, если это и нужно",
                               a0=name))
        if param["props"] & {"path", "path?"}:
            for item in values:
                path = _path_of(param, item)
                if path:
                    check_path(path, name)
        if param["flag"] == "-":
            continue
        if param["flag"] == "":
            positional += values
        elif kind == "boolean":
            argv.append(param["flag"])
        else:
            for item in values:
                argv += [param["flag"], item]
    if spec["out"] == "dir":
        argv += ["--out-dir", out_dir,
                 "--manifest", os.path.join(out_dir, ".indexgap-manifest.json")]
    elif spec["out"]:
        flag, name = spec["out"]
        argv += [flag, os.path.join(out_dir, name)]
    lang = arguments.get("lang")
    if lang:
        if lang not in ("en", "ru"):
            raise ToolError(tr("lang — en или ru"))
        argv += ["--lang", lang]
    # Позиционные — после `--`: путь, начинающийся с дефиса, не станет флагом.
    return argv + (["--"] + positional if positional else [])


def _run_cli(argv: list) -> tuple:
    """Команда в этом же процессе; всё, что она печатает, — в журнал."""
    from . import cli, i18n
    was = i18n.get_lang()
    buf = io.StringIO()
    code = 0
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            try:
                code = cli.main(argv)
            except SystemExit as exc:          # argparse: ошибка аргументов
                code = exc.code if isinstance(exc.code, int) else 2
    finally:
        i18n.set_lang(was)
    return code or 0, buf.getvalue()


def _skills_data() -> dict:
    from . import agent_skills
    return {"skills": [{"name": s["name"], "langs": s["langs"],
                        "purpose": {lang: agent_skills.purpose(text)
                                    for lang, text in s["description"].items()}}
                       for s in agent_skills.catalog()],
            "agents": sorted(agent_skills.AGENTS)}


def call_tool(name: str, arguments: dict) -> dict:
    """Результат tools/call: {content, structuredContent, isError}."""
    spec = next((t for t in TOOLS if t["name"] == name), None)
    if spec is None:
        raise KeyError(name)
    arguments = arguments or {}
    try:
        if not isinstance(arguments, dict):
            raise ToolError(tr("arguments — объект"))
        arguments = resolve_aliases(spec, arguments)
        if spec["command"] is None:
            build_argv(spec, arguments, "")
            return _result({"tool": name, "exit_code": 0, "data": _skills_data()}, False)
        out_dir = arguments.get("out_dir") or ""
        if out_dir and not isinstance(out_dir, str):
            raise ToolError(tr("out_dir — строка"))
        if out_dir:
            check_path(out_dir, "out_dir")
        if spec["out"] is not None:
            out_dir = os.path.abspath(out_dir) if out_dir else tempfile.mkdtemp(prefix="indexgap-mcp-")
            os.makedirs(out_dir, exist_ok=True)
        argv = build_argv(spec, arguments, out_dir)
    except ToolError as exc:
        return _result({"tool": name, "error": str(exc)}, True)

    if spec.get("api"):
        return _call_api(name, spec, arguments, argv, out_dir)
    code, log = _run_cli(argv)
    payload = {"tool": name, "exit_code": code, "argv": ["indexgap"] + argv}
    data = None
    try:
        if spec["out"] is None and not spec.get("text"):
            start = log.find("{")
            data = json.loads(log[start:]) if start >= 0 else None
            log = log[:start] if start >= 0 else log
        elif isinstance(spec["out"], tuple):
            path = os.path.join(out_dir, spec["out"][1])
            if os.path.isfile(path):
                if path.endswith(".csv"):
                    with open(path, encoding="utf-8-sig", newline="") as fh:
                        data = list(csv.DictReader(fh))
                else:
                    with open(path, encoding="utf-8") as fh:
                        data = json.load(fh)
    except (ValueError, OSError) as exc:
        payload["data_error"] = str(exc)
    if out_dir:
        payload["out_dir"] = out_dir
        payload["files"] = sorted(
            os.path.relpath(os.path.join(d, f), out_dir).replace(os.sep, "/")
            for d, _, names in os.walk(out_dir) for f in names)
    payload["log"] = log.strip()
    if data is not None:
        payload["data"] = data
    return _result(payload, code == 2)


def api_kwargs(spec: dict, arguments: dict, out_dir: str) -> dict:
    """
    Аргументы инструмента → именованные аргументы функции `indexgap.api`.
    Проверены они уже в build_argv (сеть, пути, типы).
    """
    rename = spec.get("rename") or {}
    kwargs = {}
    for param in spec["params"]:
        value = arguments.get(param["name"])
        if param["flag"] == "-" or value is None or value is False or value == "" \
                or value == []:
            continue
        if param["type"] == "array" and isinstance(value, str):
            value = [value]
        kwargs[rename.get(param["name"], param["name"])] = value
    if spec["out"] == "dir":
        kwargs.update(out_dir=out_dir, manifest=os.path.join(out_dir, ".indexgap-manifest.json"))
    elif spec["out"]:
        kwargs["out"] = os.path.join(out_dir, spec["out"][1])
    if arguments.get("lang"):
        kwargs["lang"] = arguments["lang"]
    return kwargs


def _call_api(name: str, spec: dict, arguments: dict, argv: list, out_dir: str) -> dict:
    """Инструмент через `indexgap.api`: без командной строки и без перехвата stdout."""
    from . import api
    data = None
    try:
        data = getattr(api, spec["api"])(**api_kwargs(spec, arguments, out_dir))
        code, log = data.pop("exit_code"), data.pop("output")
    except api.IndexgapError as exc:
        code, log = exc.code, exc.output
    payload = {"tool": name, "exit_code": code, "argv": ["indexgap"] + argv}
    if out_dir:
        payload["out_dir"] = out_dir
        payload["files"] = sorted(
            os.path.relpath(os.path.join(d, f), out_dir).replace(os.sep, "/")
            for d, _, names in os.walk(out_dir) for f in names)
    payload["log"] = log.strip()
    if data is not None:
        payload["data"] = data
    return _result(payload, code == 2)


def _result(payload: dict, is_error: bool) -> dict:
    from . import keys
    # Журнал команды и её JSON уходят модели: значения ключей — только `***`.
    text = keys.mask_report(json.dumps(payload, ensure_ascii=False, indent=1, default=str))
    try:
        payload = json.loads(text)
    except ValueError:                        # маска задела разметку JSON — отдаём текст
        payload = {"text": text}
    if len(text) > MAX_TEXT:
        # Отчёт на тысячи страниц не помещается в контекст модели: в тексте
        # — начало и путь к файлу, целиком он в structuredContent и на диске.
        text = text[:MAX_TEXT] + "\n… " + tr("обрезано: полный отчёт — в files внутри out_dir")
    return {"content": [{"type": "text", "text": text}],
            "structuredContent": payload, "isError": bool(is_error)}


# ── протокол ─────────────────────────────────────────────────────────────────

def _version() -> str:
    from . import __version__
    return __version__


def _capabilities() -> dict:
    return {"tools": {"listChanged": False}}


def _instructions() -> str:
    return tr("Инструменты IndexGap читают сборку сайта и выгрузки и возвращают JSON. "
              "В сеть они ходят только с send: true, пишут только в out_dir.")


class Server:
    def __init__(self):
        self.initialized = False

    def handle(self, message) -> object:
        """Один разобранный JSON → ответ (dict, list или None для уведомлений)."""
        if isinstance(message, list):
            if not message:
                return _error(None, INVALID_REQUEST, "empty batch")
            replies = [r for r in (self.handle(m) for m in message) if r is not None]
            return replies or None
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" \
                or not isinstance(message.get("method", ""), str):
            return _error(message.get("id") if isinstance(message, dict) else None,
                          INVALID_REQUEST, "invalid request")
        if "method" not in message:
            return None                      # ответ клиента на наш запрос — не ждём
        method, rid = message["method"], message.get("id")
        params = message.get("params") or {}
        notification = "id" not in message
        if not isinstance(params, dict):
            return None if notification else _error(rid, INVALID_PARAMS, "params must be an object")
        stateless = (params.get("_meta") or {}).get(VERSION_KEY) if isinstance(
            params.get("_meta"), dict) else None
        if stateless and stateless not in STATELESS_VERSIONS + HANDSHAKE_VERSIONS:
            return None if notification else _error(
                rid, UNSUPPORTED_VERSION, "unsupported protocol version",
                {"supported": list(STATELESS_VERSIONS + HANDSHAKE_VERSIONS),
                 "requested": stateless})
        try:
            result = self.dispatch(method, params)
        except _RpcError as exc:
            return None if notification else _error(rid, exc.code, exc.message, exc.data)
        except Exception as exc:              # noqa: BLE001 — сервер не должен падать
            traceback.print_exc(file=sys.stderr)
            from . import keys
            return None if notification else _error(rid, INTERNAL_ERROR, keys.mask(exc))
        if notification:
            return None
        if stateless in STATELESS_VERSIONS and isinstance(result, dict):
            result.setdefault("resultType", "complete")
            result.setdefault("_meta", {})[SERVER_INFO_KEY] = {
                "name": SERVER_NAME, "version": _version()}
        return {"jsonrpc": "2.0", "id": rid, "result": result}

    def dispatch(self, method: str, params: dict):
        if method == "initialize":
            asked = params.get("protocolVersion")
            version = asked if asked in HANDSHAKE_VERSIONS else HANDSHAKE_VERSIONS[0]
            self.initialized = True
            return {"protocolVersion": version, "capabilities": _capabilities(),
                    "serverInfo": {"name": SERVER_NAME, "title": "IndexGap",
                                   "version": _version()},
                    "instructions": _instructions()}
        if method == "server/discover":
            return {"supportedVersions": list(STATELESS_VERSIONS + HANDSHAKE_VERSIONS),
                    "capabilities": _capabilities(),
                    "serverInfo": {"name": SERVER_NAME, "version": _version()},
                    "instructions": _instructions(), "ttlMs": 0}
        if method == "ping":
            return {}
        if method.startswith("notifications/"):
            return {}
        if method == "tools/list":
            return {"tools": tool_definitions()}
        if method == "tools/call":
            name = params.get("name")
            if not isinstance(name, str):
                raise _RpcError(INVALID_PARAMS, "tools/call needs a tool name")
            try:
                return call_tool(name, params.get("arguments") or {})
            except KeyError:
                raise _RpcError(INVALID_PARAMS, f"Unknown tool: {name}")
        raise _RpcError(METHOD_NOT_FOUND, f"Method not found: {method}")


class _RpcError(Exception):
    def __init__(self, code, message, data=None):
        super().__init__(message)
        self.code, self.message, self.data = code, message, data


def _error(rid, code, message, data=None) -> dict:
    error = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    return {"jsonrpc": "2.0", "id": rid, "error": error}


def _protocol_stream():
    """
    Поток для ответов — копия настоящего stdout; на место дескриптора 1
    встаёт stderr. Печать кода пакета и дочерних процессов уходит в журнал
    клиента, а не в JSON-RPC.
    """
    try:
        sys.stdout.flush()
        fd = os.dup(1)
        os.dup2(2, 1)
        return os.fdopen(fd, "wb", buffering=0)
    except (OSError, AttributeError, ValueError):
        return sys.__stdout__.buffer


def serve(stdin=None, stdout=None) -> int:
    """Цикл чтения: строка — сообщение, ответ — строка. Конец ввода — выход."""
    reader = stdin if stdin is not None else sys.stdin.buffer
    writer = stdout if stdout is not None else _protocol_stream()
    warn_broad_root()
    server = Server()
    while True:
        raw = reader.readline()
        if not raw:
            break
        line = raw.decode("utf-8", "replace").strip() if isinstance(raw, bytes) else raw.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError:
            reply = _error(None, PARSE_ERROR, "parse error")
        else:
            reply = server.handle(message)
        if reply is not None:
            data = (json.dumps(reply, ensure_ascii=False, default=str) + "\n").encode("utf-8")
            writer.write(data)
            writer.flush()
    return 0
