# -*- coding: utf-8 -*-
"""ctr_gap — English. `indexgap ctr-gap`: CTR below the site's own curve."""

MESSAGES = {
    # cli
    "где CTR ниже кривой самого сайта на той же позиции: выгрузка Search Console или Ahrefs → "
    "находки и ctr_targets.csv. Без сети":
        "where CTR is below the site's own curve at the same position: a Search Console or "
        "Ahrefs export → findings and ctr_targets.csv. No network",
    "выгрузка показов: экспорт Search Console (zip, xlsx или Queries.csv/Pages.csv, на любом "
    "языке панели), CSV date,page,query,clicks,impressions,ctr,position или JSON/CSV Ahrefs "
    "gsc-pages, gsc-keywords, gsc-ctr-by-position":
        "a performance export: Search Console export (zip, xlsx or Queries.csv/Pages.csv, in "
        "any console language), CSV date,page,query,clicks,impressions,ctr,position, or Ahrefs "
        "gsc-pages, gsc-keywords, gsc-ctr-by-position as JSON/CSV",
    "каталог сборки: оттуда берутся текущие title и description; по умолчанию из indexgap.json":
        "the build directory: current titles and descriptions are read from it; defaults to "
        "indexgap.json",
    "порог показов для находки ctr-below-curve (по умолчанию {a0})":
        "impressions threshold for the ctr-below-curve finding (default {a0})",
    "сколько строк нужно корзине позиций, чтобы её медиана считалась (по умолчанию {a0})":
        "how many rows a position bucket needs for its median to count (default {a0})",
    "сравнить окно до даты и окно с неё; окна равные и полные, иначе команда откажется считать":
        "compare the window before the date with the window starting on it; the windows are "
        "equal and complete, or the command refuses",
    "длина каждого окна --compare в днях (по умолчанию {a0})":
        "length of each --compare window in days (default {a0})",
    "куда записать цели для правки сниппетов; пустая строка — не писать":
        "where to write the snippet targets; an empty string writes nothing",
    "записать ещё и данные в JSON": "also write the data as JSON",
    "\nСборка не передана: title и description в ctr_targets.csv пустые. Добавь --dir ./public "
    "--site https://…":
        "\nNo build given: titles and descriptions in ctr_targets.csv are empty. Add --dir "
        "./public --site https://…",
    "Цели для правки сниппетов: {a0}": "Snippet targets: {a0}",
    "--compare {a0}: нужна дата вида 2026-11-03.": "--compare {a0}: a date like 2026-11-03 is needed.",

    # ctr_gap
    "запрос + страница": "query + page",
    "запросы": "queries",
    "страницы": "pages",
    "итоги по дням": "daily totals",
    " по запросу «{a0}»": " for the query “{a0}”",
    "в выдаче{a0} есть AI Overview: CTR {a1}% на позиции {a2} ниже медианы сайта для корзины "
    "{a3} ({a4}%), но ответ стоит над ссылками — низкий CTR здесь не обязательно вина сниппета":
        "the results page{a0} has an AI Overview: CTR {a1}% at position {a2} is below the "
        "site's median for bucket {a3} ({a4}%), but the answer sits above the links — low CTR "
        "here is not necessarily the snippet's fault",
    "CTR {a0}% на позиции {a1}{a2} ниже медианы сайта для корзины {a3} ({a4}%) при {a5} "
    "показах; модель: около {a6} недополученных кликов за период":
        "CTR {a0}% at position {a1}{a2} is below the site's median for bucket {a3} ({a4}%) with "
        "{a5} impressions; model: about {a6} clicks missed over the period",
    "--window должно быть не меньше 1 дня.": "--window must be at least 1 day.",
    "--compare: в выгрузке нет дат. Нужна выгрузка по дням: CSV со столбцом date "
    "(date,page,query,clicks,impressions,ctr,position) или Dates.csv из экспорта Search Console.":
        "--compare: the export has no dates. A daily export is needed: a CSV with a date column "
        "(date,page,query,clicks,impressions,ctr,position) or Dates.csv from the Search Console "
        "export.",
    "--compare {a0}: окна должны быть равными и полными — {a1} дней до ({a2} … {a3}) и {a1} "
    "дней после ({a4} … {a5}). В выгрузке дней до: {a6}, после: {a7}; данные есть с {a8} по "
    "{a9}. Неравные окна сравнивают число дней, а не сниппет — выбери другую дату или --window, "
    "либо выгрузи недостающие дни.":
        "--compare {a0}: the windows must be equal and complete — {a1} days before ({a2} … "
        "{a3}) and {a1} days after ({a4} … {a5}). The export has {a6} days before and {a7} "
        "after; data runs from {a8} to {a9}. Unequal windows compare the number of days, not "
        "the snippet — pick another date or --window, or export the missing days.",
    "Прочитано: {a0} — {a1}": "Read: {a0} — {a1}",
    "средний CTR Ahrefs по позициям": "Ahrefs average CTR by position",
    "признаки выдачи для {a0} запросов": "SERP features for {a0} queries",
    "Строк с запросом или страницей, позицией и показами нет — кривую строить не из чего.":
        "No rows with a query or page, a position and impressions — nothing to build the curve "
        "from.",
    "Кривая CTR сайта — {a0}, строк: {a1} (медиана по корзине; в кривую идут строки от {a2} "
    "показов, без строк с AI Overview)":
        "The site's CTR curve — {a0}, rows: {a1} (median per bucket; rows with {a2}+ "
        "impressions count, rows with an AI Overview do not)",
    "  позиция {a0:<5} нет строк": "  position {a0:<5} no rows",
    "  позиция {a0:<5} медиана {a1}% — строк {a2}, меньше {a3}: мало данных, находок в корзине "
    "нет":
        "  position {a0:<5} median {a1}% — {a2} rows, fewer than {a3}: too little data, no "
        "findings in this bucket",
    "  позиция {a0:<5} медиана {a1}%  (строк {a2})": "  position {a0:<5} median {a1}%  ({a2} rows)",
    "\nДля сравнения — средний CTR из Ahrefs gsc-ctr-by-position (среднее, а не медиана; в "
    "находках не используется): {a0}":
        "\nFor comparison — average CTR from Ahrefs gsc-ctr-by-position (a mean, not a median; "
        "not used for findings): {a0}",
    "Строк ниже кривой при пороге {a0} показов нет.":
        "No rows below the curve at a threshold of {a0} impressions.",
    "Ниже кривой своего сайта: {a0} (порог {a1} показов). Недополученные клики — модель "
    "«показы × (медиана − CTR)», а не прогноз: около {a2}.":
        "Below the site's own curve: {a0} (threshold {a1} impressions). Missed clicks are a "
        "model, “impressions × (median − CTR)”, not a forecast: about {a2}.",
    "  … и ещё {a0} — все в ctr_targets.csv": "  … and {a0} more — all in ctr_targets.csv",
    "  {a0} адресов из выгрузки нет в сборке — их title и description в ctr_targets.csv пустые.":
        "  {a0} URLs from the export are not in the build — their title and description in "
        "ctr_targets.csv are empty.",
    "  Чинится сниппет: title и description, которые отвечают на запрос. Накрутка кликов — спам "
    "по правилам поисковиков; пакет её не предлагает.":
        "  The fix is the snippet: a title and description that answer the query. Click "
        "inflation is spam under search engines' rules; the package does not suggest it.",
    "Сравнение до и после {a0}: два окна по {a1} дней":
        "Before and after {a0}: two windows of {a1} days",
    "до": "before",
    "после": "after",
    "  {a0:<6} {a1} … {a2}: клики {a3}, показы {a4}, CTR {a5}%, позиция {a6}":
        "  {a0:<6} {a1} … {a2}: clicks {a3}, impressions {a4}, CTR {a5}%, position {a6}",
    "  Больше всего изменились клики:": "  Largest click changes:",
    "    {a0:+d}  {a1}: CTR {a2}% → {a3}%": "    {a0:+d}  {a1}: CTR {a2}% → {a3}%",
    "  Свежие два-три дня Search Console ещё досчитывает: окно после, которое кончается вчера, "
    "занижено.":
        "  Search Console is still finalising the last two or three days: an after-window that "
        "ends yesterday is understated.",

    # report, repair
    "CTR ниже медианы самого сайта для этой позиции: сниппет собирает меньше кликов, чем соседи.":
        "CTR below the site's own median for this position: the snippet gets fewer clicks than "
        "its neighbours.",
    "В выдаче по запросу есть AI Overview: низкий CTR не обязательно вина сниппета.":
        "The results page for the query has an AI Overview: low CTR is not necessarily the "
        "snippet's fault.",
    "Открой страницу из ctr_targets.csv и перепиши title и description так, чтобы они прямо "
    "отвечали на запрос: что человек получит, цена, срок или год, если они важны. Проверь, что "
    "поисковик показывает твой title, а не переписанный. Через две-три недели сравни окна: "
    "`indexgap ctr-gap … --compare ДАТА_ПРАВКИ`.":
        "Open the page from ctr_targets.csv and rewrite the title and description so they "
        "answer the query directly: what the reader gets, the price, the term or the year if "
        "they matter. Check that the search engine shows your title rather than a rewritten "
        "one. Two or three weeks later compare the windows: "
        "`indexgap ctr-gap … --compare EDIT_DATE`.",
    "Сниппет здесь вторичен: над ссылками стоит ответ AI Overview. Сделай страницу источником, "
    "который этот ответ цитирует, — прямой ответ в первом абзаце и факты текстом, — и не меряй "
    "её CTR кривой обычной выдачи.":
        "The snippet matters less here: an AI Overview answer sits above the links. Make the "
        "page a source worth quoting in that answer — a direct answer in the first paragraph "
        "and the facts as text — and do not judge its CTR by the curve of ordinary results.",
}
