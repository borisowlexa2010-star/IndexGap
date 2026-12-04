# -*- coding: utf-8 -*-
"""status — English. `indexgap` without a command, grouped `--help`, default --brand/--sitemap."""

MESSAGES = {
    # ── indexgap status ─────────────────────────────────────────────────────
    "состояние проекта: какие шаги уже с данными, сводка check и следующие команды. Без "
    "сети; то же, что indexgap без команды":
        "project status: which steps already have data, a check summary and the next "
        "commands. No network; the same as indexgap with no command",
    "indexgap — состояние проекта (без сети)\n": "indexgap — project status (no network)\n",
    "indexgap.json не найден: проект ещё не настроен.":
        "No indexgap.json found: the project is not set up yet.",
    "\nДальше:": "\nNext:",
    "  indexgap init                      — в корне проекта: indexgap.json и скиллы для "
    "агента":
        "  indexgap init                      — in the project root: indexgap.json and the "
        "agent skills",
    "  indexgap fetch https://example.com --out-dir ./live   — если сборки нет: скачать "
    "живой сайт и проверить его":
        "  indexgap fetch https://example.com --out-dir ./live   — when there is no build: "
        "download the live site and check it",
    "  indexgap --help                    — все команды по группам":
        "  indexgap --help                    — every command, by group",
    "Проект: {a0}": "Project: {a0}",
    "  сайт: {a0}": "  site: {a0}",
    "  страницы: {a0}": "  pages: {a0}",
    "не задан (\"site\" в indexgap.json)": "not set (\"site\" in indexgap.json)",
    "не заданы (\"pages\" в indexgap.json)": "not set (\"pages\" in indexgap.json)",
    "каталога страниц нет": "the pages directory does not exist",
    "\n  check         страниц {a0}: критичных {a1}, внимание {a2}":
        "\n  check         {a0} pages: {a1} critical, {a2} warnings",
    "\n  check         не запустился: {a0}": "\n  check         did not run: {a0}",
    "полный отчёт и первые три правки": "the full report and the first three fixes",
    "отчёт и JSON для CI": "the report and the JSON for CI",
    "увидеть ошибку целиком": "see the whole error",
    "  doctor        есть данные: {a0}": "  doctor        has data: {a0}",
    "  doctor        нет данных: нужен sitemap.xml в сборке или выгрузка консоли (gsc.csv, "
    "bing.csv) рядом с indexgap.json":
        "  doctor        no data: needs sitemap.xml in the build or a console export "
        "(gsc.csv, bing.csv) next to indexgap.json",
    "где страницы теряются между sitemap и индексом":
        "where pages get lost between the sitemap and the index",
    "  engines       рынки: {a0}": "  engines       markets: {a0}",
    "  engines       рынки не заданы: \"markets\": [\"US\"] в indexgap.json":
        "  engines       no markets: \"markets\": [\"US\"] in indexgap.json",
    "какие индексы рынков покрыты и что сделать сегодня":
        "which of the markets' indexes are covered and what to do today",
    "  integrations  подключено {a0} из {a1}": "  integrations  {a0} of {a1} connected",
    "какие ключи что открывают": "which keys unlock what",

    # ── группы в indexgap --help ────────────────────────────────────────────
    "Каждый день": "Every day",
    "Индексация": "Indexing",
    "Видимость в ИИ": "AI visibility",
    "Настройка": "Setup",
    "Разовые": "One-off",
    "Другие": "Other",
    "КОМАНДА": "COMMAND",
    "Без команды — состояние проекта и следующие шаги (то же, что `indexgap status`). "
    "Справка команды: indexgap <команда> --help.":
        "With no command — the project status and the next steps (the same as `indexgap "
        "status`). Help for a command: indexgap <command> --help.",

    # ── значения по умолчанию ───────────────────────────────────────────────
    "sitemap: {a0} — из сборки; другой задаётся --sitemap":
        "sitemap: {a0} — from the build; pass --sitemap for another one",
    "путь или URL sitemap.xml; по умолчанию sitemap.xml в каталоге страниц, если он там есть":
        "path or URL of sitemap.xml; by default sitemap.xml in the pages directory, if it is "
        "there",
    "Бренд: {a0} — по умолчанию; другой задаётся --brand":
        "Brand: {a0} — the default; pass --brand for another one",
    "Нужен бренд: --brand brand.json (или название). По умолчанию берётся \"brand\" из "
    "indexgap.json или brand.json рядом с ним.":
        "A brand is needed: --brand brand.json (or the name). By default it is \"brand\" from "
        "indexgap.json or brand.json next to it.",
    "напечатать карту рынков — то же, что indexgap markets":
        "print the market map — the same as indexgap markets",
}
