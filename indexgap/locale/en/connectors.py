# -*- coding: utf-8 -*-
"""connectors — коннекторы (MCP) как источники данных, English."""

MESSAGES = {
    # ── статус MCP ────────────────────────────────────────────────────────────
    "официальный удалённый MCP": "official remote MCP",
    "официальный локальный MCP": "official local MCP",
    "только неофициальный MCP": "unofficial MCP only",
    "MCP не нужен": "no MCP needed",
    "MCP не подтверждён": "MCP not confirmed",

    # ── шаги IndexGap ─────────────────────────────────────────────────────────
    "индекс: doctor --indexed": "index: doctor --indexed",
    "CTR: ctr-gap": "CTR: ctr-gap",
    "AI Overview в выдаче: ctr-gap --serp": "AI Overview in results: ctr-gap --serp",
    "ссылки: domain-check --links": "links: domain-check --links",
    "визиты ботов: crawlers --import-format": "bot visits: crawlers --import-format",
    "профили бренда: entity": "brand profiles: entity",
    "ответы ИИ: cite": "AI answers: cite",
    "семантика: plan": "keyword sets: plan",

    # ── таблица ───────────────────────────────────────────────────────────────
    "Коннекторы (MCP). IndexGap их не ставит и не вызывает: агент выгружает данные через коннектор в файл, команда IndexGap читает файл без сети.":
        "Connectors (MCP). IndexGap neither installs nor calls them: the agent exports data "
        "through the connector to a file, and an IndexGap command reads the file offline.",
    "Справочник от {a0}: indexgap/data/connectors.json.":
        "Registry dated {a0}: indexgap/data/connectors.json.",
    "Какой коннектор для какого шага:": "Which connector for which step:",
    "      подключить: {a0}": "      connect: {a0}",
    "      осторожно: {a0}": "      caution: {a0}",
    "      не сделано: {a0}": "      not done: {a0}",
    "      проверено: {a0}": "      verified: {a0}",

    # ── DataForSEO ────────────────────────────────────────────────────────────
    "{a0}: DataForSEO вернул задачи с ошибкой ({a1}) — выдачи в файле нет.":
        "{a0}: DataForSEO returned failed tasks ({a1}) — the file has no results page.",
    "{a0}: похоже на ответ DataForSEO, но выдача не найдена — нужен SERP API Google Organic (live/advanced или task_get/advanced): tasks[].result[] с keyword и items[].type. Найдены поля: {a1}":
        "{a0}: looks like a DataForSEO response, but no results page was found — the Google "
        "Organic SERP API is needed (live/advanced or task_get/advanced): tasks[].result[] "
        "with keyword and items[].type. Fields found: {a1}",

    # ── integrations ──────────────────────────────────────────────────────────
    "Коннекторы (MCP) — данные для шагов IndexGap, сам пакет их не вызывает:":
        "Connectors (MCP) — data for IndexGap steps; the package itself never calls them:",
    "Как подключить каждый и что проверено: indexgap integrations --connectors.":
        "How to connect each one and what was verified: indexgap integrations --connectors.",
    "только таблица коннекторов (MCP): какой сервис для какого шага IndexGap и в каком формате. Без сети":
        "only the connectors (MCP) table: which service for which IndexGap step and in which "
        "format. No network",
    "выгрузка выдачи с признаком AI Overview: столбец serp_features (значение ai_overview, как у Ahrefs) или ai_overview да/нет и столбец запроса; либо JSON SERP API DataForSEO (Google Organic, items с type organic и ai_overview)":
        "a results-page export with an AI Overview flag: a serp_features column (value "
        "ai_overview, as in Ahrefs) or an ai_overview yes/no column and a query column; or "
        "DataForSEO SERP API JSON (Google Organic, items of type organic and ai_overview)",
}
