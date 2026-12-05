# -*- coding: utf-8 -*-
"""crawl_import — English. `indexgap crawlers --import`, bot-blocked-cdn, ai-never-crawled."""

MESSAGES = {
    # ── crawl_import.py ─────────────────────────────────────────────────────
    "Cloudflare Logpush (http_requests, JSON-строки)":
        "Cloudflare Logpush (http_requests, JSON lines)",
    "Ahrefs Bot Analytics (API v3, crawled-pages-by-crawler)":
        "Ahrefs Bot Analytics (API v3, crawled-pages-by-crawler)",
    "access-лог сервера или общий CSV": "server access log or the common CSV",
    "Файл {a0} не найден.": "File {a0} not found.",
    "{a0} — каталог; нужен файл выгрузки.": "{a0} is a directory; an export file is needed.",
    "{a0}: ни одна строка не похожа на Cloudflare Logpush http_requests — нужны JSON-строки с полями {a1}, {a2} и {a3}. Поля, которых нет в задании Logpush, приходят пустыми: добавь их в field_names.":
        "{a0}: no line looks like Cloudflare Logpush http_requests — JSON lines with the fields "
        "{a1}, {a2} and {a3} are needed. Fields left out of the Logpush job arrive empty: add "
        "them to field_names.",
    "{a0}: нет полей {a1} и {a2}. Поддержан ответ Ahrefs API v3 bot-analytics/crawled-pages-by-crawler (JSON или output=csv); образца выгрузки из интерфейса Ahrefs нет, и угадывать её колонки я не буду.":
        "{a0}: the fields {a1} and {a2} are missing. Supported is the Ahrefs API v3 "
        "bot-analytics/crawled-pages-by-crawler response (JSON or output=csv); there is no "
        "sample of the export from the Ahrefs interface, and its columns will not be guessed.",
    "{a0}: не похоже ни на access-лог (combined nginx/Apache или JSON-строки), ни на общий CSV с колонками date,bot,url,status.":
        "{a0}: looks neither like an access log (combined nginx/Apache or JSON lines) nor like "
        "the common CSV with the columns date,bot,url,status.",
    "Формат {a0} не поддержан — есть {a1}.": "Format {a0} is not supported — there is {a1}.",
    "В выгрузке ({a0}) нет ни одного визита известного бота.":
        "The export ({a0}) has no visit from a known bot.",
    "{a0}: это не ответ Ahrefs bot-analytics — нет списка \"stats\".":
        "{a0}: this is not an Ahrefs bot-analytics response — there is no \"stats\" list.",
    "{a0}: JSON не читается ({a1}).": "{a0}: the JSON cannot be read ({a1}).",
    "ни бот ИИ-поиска, ни ассистент по запросу человека эту страницу в выгрузке ни разу не получили":
        "no AI-search bot and no assistant acting on a person's request ever received this "
        "page in the export",

    # ── report.py, repair.py ────────────────────────────────────────────────
    "Браузер получает главную, а бот поисковика или ИИ — отказ или страницу проверки: его не пускает CDN или защита от ботов.":
        "The browser gets the home page and a search or AI bot gets a refusal or a challenge "
        "page: the CDN or bot protection is turning it away.",
    "Страницу сайта ни бот ИИ-поиска, ни ассистент по запросу человека в выгрузке ни разу не получили.":
        "No AI-search bot and no assistant acting on a person's request ever received this "
        "page in the export.",
    "Открой правила CDN и защиты от ботов (Cloudflare: Security → Bots и AI Crawl Control; Vercel: Firewall) и разреши этого бота — лучше по проверенному списку ботов, а не по User-Agent. Проверь потом по логам CDN, что настоящий бот получает 200.":
        "Open the CDN and bot-protection rules (Cloudflare: Security → Bots and AI Crawl "
        "Control; Vercel: Firewall) and allow this bot — preferably through the verified-bots "
        "list rather than by User-Agent. Then check in the CDN logs that the real bot gets 200.",
    "Проверь, что страница есть в sitemap и на неё ведут внутренние ссылки, что robots.txt и CDN пускают OAI-SearchBot, Claude-SearchBot и PerplexityBot (doctor --probe-bots), и что текст отдаётся в исходном HTML. Сообщи о странице через `indexgap indexnow push --source manifest`.":
        "Check that the page is in the sitemap and has internal links to it, that robots.txt "
        "and the CDN let OAI-SearchBot, Claude-SearchBot and PerplexityBot in (doctor "
        "--probe-bots), and that the text is in the source HTML. Announce the page with "
        "`indexgap indexnow push --source manifest`.",

    # ── cli.py: indexgap crawlers ───────────────────────────────────────────
    "визиты ботов из Cloudflare Logpush, Ahrefs Bot Analytics или access-лога: по индексам за 30 дней и страницы, которых ИИ-боты не получали":
        "bot visits from Cloudflare Logpush, Ahrefs Bot Analytics or an access log: by index "
        "over 30 days, and the pages AI bots never received",
    "формат выгрузки: cloudflare — Logpush http_requests (JSON-строки); ahrefs-bot — ответ Ahrefs API v3 bot-analytics/crawled-pages-by-crawler (JSON или CSV); raw — access-лог (combined или JSON-строки) или общий CSV date,bot,url,status":
        "export format: cloudflare — Logpush http_requests (JSON lines); ahrefs-bot — the "
        "Ahrefs API v3 bot-analytics/crawled-pages-by-crawler response (JSON or CSV); raw — an "
        "access log (combined or JSON lines) or the common CSV date,bot,url,status",
    "файл": "file",
    "файлы выгрузки, можно .gz": "export files, .gz allowed",
    "каталог сборки: страницы сайта для ai-never-crawled (нужен --site)":
        "build directory: the site's pages for ai-never-crawled (needs --site)",
    "адрес сайта целиком: для путей без хоста и для --root":
        "full site address: for paths without a host and for --root",
    "sitemap.xml (путь или URL) — список страниц для ai-never-crawled":
        "sitemap.xml (path or URL) — the page list for ai-never-crawled",
    "окно отчёта в днях до последнего дня в выгрузке, по умолчанию {a0}":
        "report window in days up to the last day in the export, {a0} by default",
    "записать общие строки (date, bot, url, status, index, visits) в CSV":
        "write the common rows (date, bot, url, status, index, visits) to CSV",
    "записать отчёт в JSON": "write the report as JSON",
    "--days — число дней окна, от 1.": "--days is the window in days, 1 or more.",
    "Каталог сборки задан, а адреса сайта нет: добавь --site https://… — страницы сравниваются с выгрузкой по полным адресам.":
        "A build directory is given but no site address: add --site https://… — pages are "
        "matched with the export by full address.",
    "В {a0} нет ни одной страницы (.html, .htm, .md, .markdown).":
        "{a0} has no pages (.html, .htm, .md, .markdown).",
    "Общие строки (date, bot, url, status): {a0}": "Common rows (date, bot, url, status): {a0}",
    "Данные: {a0}": "Data: {a0}",
    "Выгрузка: {a0}; файлов {a1}, визитов известных ботов {a2}":
        "Export: {a0}; {a1} file(s), {a2} visit(s) from known bots",
    "  ! {a0}: {a1} строк(и) не прочитаны — не тот формат или нет нужных полей":
        "  ! {a0}: {a1} line(s) not read — a different format or the needed fields are missing",
    "  ! {a0}: боты не из реестра indexgap/data/bots.json не считаются: {a1}":
        "  ! {a0}: bots outside the indexgap/data/bots.json registry are not counted: {a1}",
    "  Ahrefs пометил {a0} запрос(ов) как поддельные (spoofed) — они не считаются.":
        "  Ahrefs marked {a0} request(s) as spoofed — they are not counted.",
    "  Строка Ahrefs — сумма запросов бота к странице за период выгрузки, дата — последний запрос; кода ответа в ней нет.":
        "  An Ahrefs row is the bot's requests to a page summed over the export period, dated "
        "by the last request; it carries no status code.",
    "\nВизиты по индексам за {a0} дн.: {a1} — {a2}": "\nVisits by index over {a0} day(s): {a1} — {a2}",
    ", с ошибкой {a0}": ", {a0} with an error",
    "  {a0:<12} {a1:>7} визит(ов), {a2:>5} стр.{a3}  ({a4})":
        "  {a0:<12} {a1:>7} visit(s), {a2:>5} page(s){a3}  ({a4})",
    "  Нет визитов: {a0}": "  No visits: {a0}",
    "  ! {a0} визит(ов) без даты — в окно они не попали":
        "  ! {a0} visit(s) without a date — left out of the window",
    "\nСписок страниц не задан: с --sitemap или каталогом сборки и --site отчёт назовёт страницы, которых боты ИИ не получали (ai-never-crawled).":
        "\nNo page list given: with --sitemap, or a build directory and --site, the report names "
        "the pages AI bots never received (ai-never-crawled).",
    "сборка": "build",
    "\nБоты ИИ-поиска и ассистенты по запросу человека не получили ни разу {a0} из {a1} страниц ({a2}):":
        "\nAI-search bots and assistants acting on a person's request never received {a0} of "
        "{a1} page(s) ({a2}):",
    "  … и ещё {a0} — полный список в --json": "  … and {a0} more — the full list is in --json",
    "  ! в выгрузке нет ни одного визита бота ИИ-поиска или ассистента — проверь robots.txt, защиту CDN (doctor --probe-bots) и то, что выгрузка их включает":
        "  ! the export has no visit from an AI-search bot or assistant — check robots.txt, the "
        "CDN protection (doctor --probe-bots) and that the export includes them",
}
