# -*- coding: utf-8 -*-
"""
Коннекторы (MCP), которыми пользуются рядом с IndexGap, — как источники данных.

Пакет не ставит, не запускает и не вызывает ни один MCP-сервер. Схема одна:
агент получает данные через коннектор (Ahrefs, DataForSEO, Cloudflare…),
сохраняет их файлом, а команда IndexGap читает файл без сети. Справочник —
`data/connectors.json`: у каждого сервиса статус MCP (official-remote,
official-local, unofficial, none, unknown), адрес или пакет, как подключить,
какая команда читает его выгрузку и в каком формате, что не сделано и почему,
и что именно проверено и как. У неофициальных серверов — предупреждение:
такой сервер получает ключ API человека, его код надо прочитать до запуска.

Здесь же — разбор выгрузок, формат которых сверен с документацией вендора:

  * DataForSEO SERP API, Google Organic (live/advanced и task_get/advanced):
    `{"tasks": [{"result": [{"keyword", "items": [{"type": "organic"},
    {"type": "ai_overview"}, …]}]}]}`. Каждый `result` превращается в строку
    таблицы `keyword, serp_features` — ту же, что `ctr-gap --serp` читает из
    Ahrefs. Принимается весь ответ, список `tasks`, одна задача или сами
    `result`.

Выгрузки позиций трекеров (Topvisor, Semrush, SE Ranking…) читает модуль
`trackers` (`plan --positions`, `ctr-gap --positions`): формат сверен только у
Ahrefs Rank Tracker, остальные — по синонимам столбцов. В кривую CTR позиции
без показов не идут.
"""

from __future__ import annotations

import os

from . import products
from .core import SourceError
from .i18n import N_, get_lang, tr

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "connectors.json")

MCP_STATUSES = ("official-remote", "official-local", "unofficial", "none", "unknown")
MCP_TITLES = {
    "official-remote": N_("официальный удалённый MCP"),
    "official-local": N_("официальный локальный MCP"),
    "unofficial": N_("только неофициальный MCP"),
    "none": N_("MCP не нужен"),
    "unknown": N_("MCP не подтверждён"),
}
# Шаги IndexGap, которым коннектор даёт данные. Порядок — порядок вывода.
STEPS = ("index", "ctr", "serp", "links", "crawlers", "entity", "cite", "keywords")
STEP_TITLES = {
    "index": N_("индекс: doctor --indexed"),
    "ctr": N_("CTR: ctr-gap"),
    "serp": N_("AI Overview в выдаче: ctr-gap --serp"),
    "links": N_("ссылки: domain-check --links"),
    "crawlers": N_("визиты ботов: crawlers --import-format"),
    "entity": N_("профили бренда: entity"),
    "cite": N_("ответы ИИ: cite"),
    "keywords": N_("семантика: plan"),
}

# Типы элементов выдачи DataForSEO, по которым видно, что это ответ SERP API.
DFS_SERP_TYPES = ("organic", "ai_overview")


def _local(value) -> str:
    """Текст справочника на языке вывода: {"ru": …, "en": …} или строка."""
    if isinstance(value, dict):
        return str(value.get(get_lang()) or value.get("en") or value.get("ru") or "")
    return str(value or "")


def load_registry(path: str = None) -> dict:
    """data/connectors.json. Сломанный файл — пустой справочник."""
    from . import refdata
    try:
        data = refdata.load(path or "connectors.json")
    except SourceError:
        return {"connectors": [], "source": "", "date": ""}
    if not isinstance(data.get("connectors"), list):
        return {"connectors": [], "source": "", "date": ""}
    return data


def entries(registry: dict = None) -> list:
    """Коннекторы на языке вывода: тексты уже выбраны, статус MCP проверен."""
    registry = load_registry() if registry is None else registry
    out = []
    for raw in registry.get("connectors") or ():
        if not isinstance(raw, dict) or not raw.get("id"):
            continue
        mcp = raw.get("mcp") if raw.get("mcp") in MCP_STATUSES else "unknown"
        feeds = []
        for feed in raw.get("feeds") or ():
            if not isinstance(feed, dict) or not feed.get("command"):
                continue
            step = feed.get("step") if feed.get("step") in STEPS else ""
            feeds.append({"step": step, "command": str(feed["command"]),
                          "format": _local(feed.get("format"))})
        out.append({
            "id": str(raw["id"]),
            "title": str(raw.get("title") or raw["id"]),
            "kind": str(raw.get("kind") or ""),
            "mcp": mcp,
            "mcp_title": tr(MCP_TITLES[mcp]),
            "mcp_url": str(raw.get("mcp_url") or ""),
            "package": str(raw.get("package") or ""),
            "env": [str(v) for v in raw.get("env") or ()],
            "connect": _local(raw.get("connect")),
            "feeds": feeds,
            "safety": _local(raw.get("safety")),
            "verified": _local(raw.get("verified")),
            "pending": _local(raw.get("pending")),
            # Новое в 2.4: id продукта в реестре (products.json); у SEO-сервисов — None.
            "canonical_id": products.canonical(raw["id"], "connectors"),
        })
    return out


def by_step(items: list) -> dict:
    """{шаг: [названия коннекторов]} — какие коннекторы кормят какой шаг."""
    out = {step: [] for step in STEPS}
    for item in items:
        for feed in item["feeds"]:
            if feed["step"] and item["title"] not in out[feed["step"]]:
                out[feed["step"]].append(item["title"])
    return {step: names for step, names in out.items() if names}


def summary(registry: dict = None) -> dict:
    """Блок для `integrations --json`: коннекторы, шаги, источник и дата справочника."""
    registry = load_registry() if registry is None else registry
    items = entries(registry)
    return {"connectors": items, "steps": by_step(items),
            "source": str(registry.get("source") or ""), "date": str(registry.get("date") or "")}


def lines(block: dict) -> list:
    """Таблица «Коннекторы (MCP)» для консоли."""
    out = [tr("Коннекторы (MCP). IndexGap их не ставит и не вызывает: агент выгружает "
              "данные через коннектор в файл, команда IndexGap читает файл без сети."),
           tr("Справочник от {a0}: indexgap/data/connectors.json.", a0=block.get("date") or "—")]
    steps = block.get("steps") or {}
    if steps:
        out.append("")
        out.append(tr("Какой коннектор для какого шага:"))
        for step in STEPS:
            if step in steps:
                out.append(f"  {tr(STEP_TITLES[step])}: {', '.join(steps[step])}")
    for item in block.get("connectors") or ():
        out.append("")
        where = item["mcp_url"] or item["package"]
        out.append(f"  {item['title']}  —  {item['mcp_title']}" + (f": {where}" if where else ""))
        if item["connect"]:
            out.append(tr("      подключить: {a0}", a0=item["connect"]))
        for feed in item["feeds"]:
            out.append(f"      → {feed['command']}: {feed['format']}")
        if item["safety"]:
            out.append(tr("      осторожно: {a0}", a0=item["safety"]))
        if item["pending"]:
            out.append(tr("      не сделано: {a0}", a0=item["pending"]))
        if item["verified"]:
            out.append(tr("      проверено: {a0}", a0=item["verified"]))
    return out


# ── DataForSEO SERP API ───────────────────────────────────────────────────────

def _dfs_results(data) -> list:
    """Объекты `result` из ответа целиком, списка задач, задачи или самих result."""
    if isinstance(data, dict) and "tasks" in data:
        data = data["tasks"]
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        return []
    results = []
    for entry in data:
        if not isinstance(entry, dict):
            continue
        if "result" in entry and "keyword" not in entry:
            results += [r for r in entry.get("result") or () if isinstance(r, dict)]
        else:
            results.append(entry)
    return results


def looks_like_dataforseo(data) -> bool:
    """Ответ DataForSEO: `tasks` с `path` или `result`, либо result с keyword и items."""
    if isinstance(data, dict) and isinstance(data.get("tasks"), list):
        return True
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list) or not data:
        return False
    first = data[0]
    return isinstance(first, dict) and (
        ("result" in first and "path" in first)
        or ("keyword" in first and isinstance(first.get("items"), list)
            and "se_domain" in first))


def dataforseo_serp_table(data, name: str) -> list:
    """
    Ответ SERP API DataForSEO → [(имя, строки)] с шапкой keyword, serp_features.

    Задачи с ошибкой (status_code не 20000) пропускаются; если не прочитано
    ни одной выдачи, это ошибка с перечнем найденных полей, а не тихий ноль.
    """
    failed = []
    if isinstance(data, dict) and isinstance(data.get("tasks"), list):
        for task in data["tasks"]:
            if isinstance(task, dict) and task.get("status_code") not in (None, 20000):
                failed.append(f"{task.get('status_code')} {task.get('status_message') or ''}".strip())
    rows = [["keyword", "serp_features"]]
    unknown = set()
    for result in _dfs_results(data):
        keyword = str(result.get("keyword") or "").strip()
        items = result.get("items")
        if not keyword or not isinstance(items, list):
            unknown.update(str(k) for k in result)
            continue
        types = [str(i.get("type")) for i in items if isinstance(i, dict) and i.get("type")]
        if not types and isinstance(result.get("item_types"), list):
            types = [str(t) for t in result["item_types"]]
        rows.append([keyword, " ".join(dict.fromkeys(types))])
    if len(rows) == 1:
        if failed:
            raise SourceError(tr("{a0}: DataForSEO вернул задачи с ошибкой ({a1}) — выдачи в "
                                 "файле нет.", a0=name, a1="; ".join(failed[:3])))
        raise SourceError(tr("{a0}: похоже на ответ DataForSEO, но выдача не найдена — нужен "
                             "SERP API Google Organic (live/advanced или task_get/advanced): "
                             "tasks[].result[] с keyword и items[].type. Найдены поля: {a1}",
                             a0=name, a1=", ".join(sorted(unknown)[:12]) or "—"))
    return [(f"{name}:dataforseo-serp", rows)]
