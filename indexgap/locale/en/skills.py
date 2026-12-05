# -*- coding: utf-8 -*-
"""skills, mcp — English. Скиллы для любого агента, ZIP для claude.ai, MCP-сервер."""

MESSAGES = {
    # ── agent_skills.py ─────────────────────────────────────────────────────
    "глобальный каталог Cursor по документации — ~/.agents/skills; старые версии читали ~/.cursor/skills":
        "Cursor's documented global folder is ~/.agents/skills; older versions read ~/.cursor/skills",
    "любой агент с AGENTS.md": "any agent that reads AGENTS.md",
    "## IndexGap: скиллы для programmatic SEO": "## IndexGap: skills for programmatic SEO",
    "Перед работой со сгенерированными страницами, sitemap, IndexNow или ИИ-поиском открой подходящий скилл и следуй ему:":
        "Before working on generated pages, the sitemap, IndexNow or AI search, open the "
        "matching skill and follow it:",
    "Команды — `indexgap …`. Если её нет: `uvx indexgap …` (без установки) или `pipx install indexgap`.":
        "The commands are `indexgap …`. If it is missing: `uvx indexgap …` (no install) or "
        "`pipx install indexgap`.",
    "нет таких скиллов: {a0}. Есть: {a1}": "no such skills: {a0}. Available: {a1}",
    "нет поля name": "the name field is missing",
    "нет поля description": "the description field is missing",
    "неизвестный агент {a0}. Есть: {a1}": "unknown agent {a0}. Available: {a1}",
    "область установки — global или project, а не {a0}":
        "the install scope is global or project, not {a0}",
    "name {a0}: только строчные латинские буквы, цифры и дефис, не длиннее {a1} символов":
        "name {a0}: lowercase Latin letters, digits and hyphens only, at most {a1} characters",
    "description длиной {a0} символов, а можно не больше {a1}":
        "description is {a0} characters long, the limit is {a1}",
    "{a0}: фронтматтер не подходит для загрузки: {a1}":
        "{a0}: the frontmatter is not valid for upload: {a1}",
    "name {a0} не совпадает с папкой {a1}": "name {a0} does not match the folder {a1}",
    "{a0} — символическая ссылка; писать по ней не стал.":
        "{a0} is a symbolic link; it was not written to.",

    # ── cli.py: skills, mcp ─────────────────────────────────────────────────
    "создан": "created",
    "обновлён": "updated",
    "без изменений": "unchanged",
    "Скиллы indexgap ({a0}):\n": "indexgap skills ({a0}):\n",
    "\nАгенты для install --agent: {a0}": "\nAgents for install --agent: {a0}",
    "Установить: indexgap skills install --global  (или --project <каталог>)":
        "Install: indexgap skills install --global  (or --project <directory>)",
    "\nАрхивов: {a0}. Загрузка в claude.ai и Claude Desktop: Customize → Skills → добавить скилл → выбрать ZIP. Один архив — один скилл.":
        "\nArchives: {a0}. To upload in claude.ai or Claude Desktop: Customize → Skills → "
        "add a skill → choose the ZIP. One archive is one skill.",
    "--global и --project вместе не бывают: выбери одно":
        "--global and --project cannot be used together: choose one",
    "{a0} ({a1}): {a2}": "{a0} ({a1}): {a2}",
    "  документация: {a0}": "  documentation: {a0}",
    "\nПоставлено в текущий проект. Для всех проектов сразу: indexgap skills install --global":
        "\nInstalled into the current project. For every project at once: "
        "indexgap skills install --global",
    "скиллы для агентов: список, установка без клона репозитория, ZIP для claude.ai":
        "skills for agents: list, install without cloning the repository, ZIPs for claude.ai",
    "list — что есть; install — поставить агенту; pack — ZIP на каждый скилл для загрузки в claude.ai и Claude Desktop":
        "list — what there is; install — install for an agent; pack — one ZIP per skill "
        "to upload to claude.ai and Claude Desktop",
    "для всех проектов: в домашний каталог агента":
        "for every project: into the agent's home directory",
    "в проект DIR; по умолчанию — текущий каталог":
        "into the project DIR; by default the current directory",
    "claude-code (по умолчанию), codex, cursor, gemini или generic; можно через запятую или несколько раз":
        "claude-code (default), codex, cursor, gemini or generic; comma-separated or repeated",
    "только эти скиллы, через запятую: review или indexgap-review":
        "only these skills, comma-separated: review or indexgap-review",
    "показать, что и куда было бы записано, ничего не записывая":
        "show what would be written where, without writing anything",
    "pack: каталог для ZIP": "pack: directory for the ZIP files",
    "list: вывести список в JSON": "list: print the list as JSON",
    "MCP-сервер на stdio: команды пакета как инструменты для Claude Desktop, Claude Code, Cursor, VS Code":
        "stdio MCP server: the package's commands as tools for Claude Desktop, Claude Code, "
        "Cursor, VS Code",
    "pack: укажи каталог для архивов — --out DIR":
        "pack: name a directory for the archives — --out DIR",
    "для всех проектов": "every project",
    "пробный прогон, ничего не записано": "dry run, nothing written",
    "установлено": "installed",

    # ── mcp_server.py ───────────────────────────────────────────────────────
    "каталог со сборкой или страницами; по умолчанию из indexgap.json":
        "directory with the build or pages; by default from indexgap.json",
    "путь к indexgap.json": "path to indexgap.json",
    "путь к sitemap.xml; адрес http(s) скачивается и требует send: true":
        "path to sitemap.xml; an http(s) URL is downloaded and needs send: true",
    "выгрузки индексации: [движок=]файл (CSV, XLSX, JSON)":
        "indexing exports: [engine=]file (CSV, XLSX, JSON)",
    "семантика (CSV или XLSX) для сверки фактов": "keyword dataset (CSV or XLSX) for fact-checking",
    "разрешить сеть: без него аргументы, которые ходят в сеть, отклоняются":
        "allow the network: without it, arguments that go over the network are refused",
    "Инструменты IndexGap читают сборку сайта и выгрузки и возвращают JSON. В сеть они ходят только с send: true, пишут только в out_dir.":
        "IndexGap tools read a site build and exports and return JSON. They use the network "
        "only with send: true and write only to out_dir.",
    "Воронка: сгенерировано → sitemap → индекс": "Funnel: generated → sitemap → index",
    "Воронка от сгенерированных страниц через sitemap к индексам поисковиков по выгрузкам консолей, логам ботов и замерам цитирования; возвращает JSON отчёта doctor. Локально; live, probe_bots, probe_robots, verify_bots, online (все четыре сразу) и sitemap по адресу ходят в сеть и требуют send: true; send с market CN отправляет китайские страницы в Baidu.":
        "The funnel from generated pages through the sitemap to search engine indexes, from "
        "console exports, bot logs and citation measurements; returns the doctor report JSON. "
        "Local; live, probe_bots, probe_robots, verify_bots, online (all four at once) and a "
        "sitemap URL use the network and need send: true; send with market CN pushes the "
        "Chinese pages to Baidu.",
    "все чтения из сети команды сразу: live, probe_bots, probe_robots, verify_bots":
        "every network read of the command at once: live, probe_bots, probe_robots, "
        "verify_bots",
    "все чтения из сети команды; здесь — то же, что fetch":
        "every network read of the command; here the same as fetch",
    "рынки: коды стран или группы (ARAB, GCC) через запятую, например RU,KZ":
        "markets: country codes or groups (ARAB, GCC), comma-separated, for example RU,KZ",
    "Проверка сгенерированных страниц": "Check generated pages",
    "Все локальные проверки сборки: выдуманные числа, индексация, дубли, hreflang, заголовки, разметка, машинная читаемость; возвращает JSON отчёта check. Без сети, если sitemap — файл.":
        "Every local check of a build: invented numbers, indexing, duplicates, hreflang, "
        "headings, markup, machine readability; returns the check report JSON. No network "
        "when the sitemap is a file.",
    "Две сборки: что сломает деплой": "Two builds: what a deploy breaks",
    "Сравнивает сборку с прода и новую: пропавшие и закрытые страницы, смена заголовков по шаблону, новые критичные находки. Без сети.":
        "Compares the production build with the new one: pages that disappear or close, "
        "titles changed across a template, new critical findings. No network.",
    "Разбор ответов ИИ": "Score AI answers",
    "Разбирает ответы ИИ, собранные заранее (папка answers/<engine>/<id>.md, open-geo, canonry, JSON cite), по prompts.csv и brand.json: кого называют, рекомендуют и цитируют. Ничего не спрашивает у ИИ и ничего не тратит; fetch скачивает процитированные страницы и требует send: true.":
        "Scores AI answers collected beforehand (an answers/<engine>/<id>.md folder, "
        "open-geo, canonry, cite JSON) against prompts.csv and brand.json: who is named, "
        "recommended and cited. Asks no AI anything and spends nothing; fetch downloads the "
        "cited pages and needs send: true.",
    "Карта рынков": "Market map",
    "Какие поисковики, консоли и ИИ-поверхности нужны странам проекта, с долями поиска и датой. Без сети.":
        "Which search engines, consoles and AI surfaces the project's countries need, with "
        "search shares and their date. No network.",
    "Внешние сервисы и ключи": "External services and keys",
    "Какие ключи внешних сервисов заданы в окружении и где взять остальные. Значения ключей не возвращаются. send: true проверяет каждый ключ одним бесплатным запросом. В ответе и блок connectors: какие коннекторы (MCP) дают данные для какого шага IndexGap и в каком формате файла; сам IndexGap их не вызывает.":
        "Which external service keys are set in the environment and where to get the rest. "
        "Key values are never returned. send: true checks each key with one free request. "
        "The answer also has a connectors block: which connectors (MCP) supply data for which "
        "IndexGap step and in which file format; IndexGap itself never calls them.",
    "вернуть только справочник коннекторов, без ключей и сети":
        "return only the connector registry, without keys or network",
    "Аналитика переходов из ИИ": "Analytics for AI visits",
    "Регулярное выражение канала AI для GA4, сегмент Яндекс Метрики и поле формы «Откуда вы о нас узнали?». Без сети.":
        "The AI channel regular expression for GA4, a Yandex Metrica segment and a “How did "
        "you hear about us?” form field. No network.",
    "Каталоги и площадки": "Directories and platforms",
    "Короткий чек-лист каталогов и площадок для продукта из brand.json. fetch проверяет страницы из listings и требует send: true.":
        "A short checklist of directories and platforms for the product in brand.json. fetch "
        "checks the pages under listings and needs send: true.",
    "Собрать sitemap": "Build a sitemap",
    "Собирает sitemap из найденных страниц в out_dir (шарды, честный lastmod); манифест публикации — там же. Пишет только в out_dir. Без сети.":
        "Builds the sitemap from the pages found into out_dir (shards, an honest lastmod); the "
        "publishing manifest goes there too. Writes only to out_dir. No network.",
    "Проверить набор вопросов": "Lint a prompt set",
    "Проверяет prompts.csv до сбора ответов: бренд в вопросах без бренда, слова категории, дубли, слишком мало вопросов. Без сети.":
        "Lints prompts.csv before answers are collected: the brand in discovery prompts, "
        "category words, duplicates, too few prompts. No network.",
    "Профили типов контента": "Content-type profiles",
    "Профили типов контента с порогами. Без сети.": "Content-type profiles with their thresholds. No network.",
    "Скиллы пакета": "Package skills",
    "Скиллы IndexGap: имя, языки и назначение. Без сети.":
        "IndexGap skills: name, languages and purpose. No network.",
    "куда писать отчёты; по умолчанию — новый временный каталог":
        "where to write reports; by default a new temporary directory",
    "язык журнала: en или ru": "log language: en or ru",
    "неизвестные аргументы: {a0}": "unknown arguments: {a0}",
    "обрезано: полный отчёт — в files внутри out_dir":
        "truncated: the full report is among files in out_dir",
    "access-логи сервера (combined, JSON, .gz)": "server access logs (combined, JSON, .gz)",
    "результаты indexgap cite (JSON)": "indexgap cite results (JSON)",
    "рынок, например CN": "market, for example CN",
    "прошлый JSON doctor для сравнения": "a previous doctor JSON to compare with",
    "проверить вживую адреса, которых нет на сайте": "check live the URLs missing from the site",
    "открыть главную как боты ИИ": "open the home page as AI bots",
    "прочитать живой robots.txt": "read the live robots.txt",
    "проверить адреса ботов по DNS": "verify bot addresses by DNS",
    "прошлый JSON check: старые находки — долг": "a previous check JSON: old findings count as debt",
    "искать формы без поля «Откуда вы о нас узнали?»":
        "look for forms without a “How did you hear about us?” field",
    "только сравнение страниц, без check": "compare pages only, without check",
    "ответы: каталог или файл; можно несколько": "answers: a directory or file; several allowed",
    "prompts.csv с вопросами": "prompts.csv with the prompts",
    "brand.json или название бренда": "brand.json or the brand name",
    "сверить цены и проценты из ответов с сайтом": "check prices and percentages in the answers against the site",
    "каталог сборки сайта для facts": "site build directory for facts",
    "скачать процитированные страницы": "download the cited pages",
    "коды стран через запятую, например RU,KZ": "country codes, comma-separated, for example RU,KZ",
    "только GA4": "GA4 only",
    "только Яндекс Метрика": "Yandex Metrica only",
    "только поле формы": "the form field only",
    "язык поля формы": "language of the form field",
    "группы через запятую": "groups, comma-separated",
    "скачать страницы из listings": "download the pages under listings",
    "путь на сайте, если out_dir не корень публикации": "path on the site if out_dir is not the publishing root",
    "prompts.csv": "prompts.csv",
    "слова категории через запятую": "category words, comma-separated",
    "{a0} — true или false": "{a0} is true or false",
    "{a0} — строка": "{a0} is a string",
    "{a0} ходит в сеть: добавь send: true, если это и нужно":
        "{a0} uses the network: add send: true if that is what you want",
    "lang — en или ru": "lang is en or ru",
    "arguments — объект": "arguments must be an object",
    "out_dir — строка": "out_dir is a string",
    "нужен аргумент {a0}": "argument {a0} is required",
    "{a0} — список строк": "{a0} is a list of strings",
}
