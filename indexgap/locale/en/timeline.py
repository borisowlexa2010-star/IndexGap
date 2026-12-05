# -*- coding: utf-8 -*-
"""timeline — публикации и правки рядом с показами (модуль и команда), English."""

MESSAGES = {
    # ── вердикты и тренды ─────────────────────────────────────────────────────
    "выросло после правки": "rose after the edit",
    "упало после правки": "fell after the edit",
    "заметной разницы нет": "no clear change",
    "слишком мало данных": "too little data",
    "растёт": "rising",
    "падает": "falling",
    "без заметных изменений": "no clear change",
    "мало данных": "too little data",
    "Это совпадение по времени, а не доказательство причины: показы и клики меняются от "
    "сезонности, обновлений поиска и изменений всего сайта. Поэтому каждая правка "
    "сравнивается с изменением всего сайта за те же дни.":
        "This is correlation in time, not proof of cause: impressions and clicks move with "
        "seasonality, search updates and changes across the whole site. That is why every "
        "edit is compared with the change of the whole site over the same days.",
    "git": "git",
    "фронтматтер": "front matter",
    "JSON-LD": "JSON-LD",
    "lastmod в sitemap": "sitemap lastmod",
    "неизвестно": "unknown",

    # ── заметки модуля ────────────────────────────────────────────────────────
    "репозиторий склонирован не полностью (shallow): первый коммит в нём — не публикация, "
    "и даты публикации старых страниц занижены. Нужен git fetch --unshallow":
        "the repository is a shallow clone: its first commit is not the publication, and "
        "old pages get publication dates that are too late. Run git fetch --unshallow",
    "--search-performance {a0}: период пишется как 2026-01-01..2026-01-28":
        "--search-performance {a0}: write the period as 2026-01-01..2026-01-28",
    "{a0}: не нашёл столбец показов. Нужна выгрузка «Эффективность → Страницы» (клики, "
    "показы по страницам). Заголовки файла: {a1}":
        "{a0}: no impressions column found. Use the Performance → Pages export (clicks and "
        "impressions per page). Headers in the file: {a1}",
    "{a0}: не нашёл колонку с адресами страниц.": "{a0}: no column with page URLs found.",
    "{a0}: в выгрузке нет колонки с датой, и период не указан. Назови файл с периодом "
    "(pages-2026-01-01_2026-01-28.csv) или укажи его: --search-performance google@2026-01-01..2026-01-28={a0}":
        "{a0}: the export has no date column and no period was given. Put the period in the "
        "file name (pages-2026-01-01_2026-01-28.csv) or pass it: "
        "--search-performance google@2026-01-01..2026-01-28={a0}",
    "{a0}: ни одной строки со страницей и показами.":
        "{a0}: not a single row with a page and impressions.",
    "{a0}: период {a1}…{a2} перекрывается с {a3} — файл пропущен, иначе показы за одни и те "
    "же дни сложились бы дважды":
        "{a0}: the period {a1}…{a2} overlaps {a3} — the file is skipped, otherwise the same "
        "days would be counted twice",
    "в sitemap у большинства страниц один lastmod ({a0}) — это дата сборки, а не правки; как "
    "дата правки он не используется":
        "most pages in the sitemap share one lastmod ({a0}) — that is the build date, not an "
        "edit; it is not used as an edit date",
    "сводка по сайту и вердикты считаются по {a0} — у него больше всего показов; остальные "
    "поисковики — в сравнениях каждой правки":
        "the site summary and the verdicts use {a0}, which has the most impressions; the "
        "other engines are in each edit's comparisons",
    "{a0}: в замере нет даты — взята дата изменения файла {a1}":
        "{a0}: the run has no date — the file's modification date {a1} is used",
    "каталог не в git (или git не установлен): даты публикации взяты из фронтматтера, "
    "JSON-LD и sitemap, число правок неизвестно":
        "the folder is not in git (or git is not installed): publication dates come from "
        "front matter, JSON-LD and the sitemap, and the number of edits is unknown",
    "{a0} страниц(ы) нет в истории git — их даты взяты из разметки, если они там есть":
        "{a0} page(s) are not in the git history — their dates come from the markup, where "
        "it has them",

    # ── команда ───────────────────────────────────────────────────────────────
    "--sitemap {a0}: timeline не ходит в сеть — сохрани sitemap в файл и передай путь к нему":
        "--sitemap {a0}: timeline does not use the network — save the sitemap to a file and "
        "pass its path",
    "--history {a0}: нужна папка истории doctor.": "--history {a0}: a doctor history folder is needed.",
    "--out {a0}: имя должно кончаться на .json или .csv":
        "--out {a0}: the name must end in .json or .csv",
    "--out {a0} уже существует и это не таблица timeline.\n    Перезаписывать чужой файл я не "
    "буду — укажи другое имя.":
        "--out {a0} already exists and is not a timeline table.\n    I will not overwrite "
        "someone else's file — choose another name.",
    "--window — не меньше 7 дней, --min-lines и --never-days — больше нуля":
        "--window must be at least 7 days, --min-lines and --never-days above zero",
    "\nСтраниц: {a0}; дата публикации известна у {a1} ({a2}); существенно правились: {a3} "
    "(правка — от {a4} строк)":
        "\nPages: {a0}; publication date known for {a1} ({a2}); substantively edited: {a3} "
        "(an edit is {a4}+ lines)",
    "Данные {a0}: {a1} … {a2}, дней с данными {a3}; адресов не из сборки: {a4}":
        "{a0} data: {a1} … {a2}, days with data {a3}; URLs not in the build: {a4}",
    "\nРезультатов нет: добавь --search-performance с выгрузкой «Эффективность → Страницы» (с колонкой "
    "даты или по файлу на период), чтобы связать правки с показами.":
        "\nNo results: add --search-performance with a Performance → Pages export (with a date column or "
        "one file per period) to link edits with impressions.",
    "\nКогорты по месяцу публикации: доля страниц с {a0} за первые N дней":
        "\nCohorts by publication month: share of pages with {a0} in their first N days",
    "кликами": "clicks",
    "показами": "impressions",
    "\nОпубликовано по месяцам:": "\nPublished per month:",
    "{a0} дн.: {a1}% из {a2}": "{a0} d: {a1}% of {a2}",
    "\nВесь сайт ({a0}): клики {a1} → {a2}, показы {a3} → {a4} (прошлые {a5} дней → последние)":
        "\nWhole site ({a0}): clicks {a1} → {a2}, impressions {a3} → {a4} (previous {a5} "
        "days → last)",
    "Правки, {a0} дней до и после: ": "Edits, {a0} days before and after: ",
    "\nПравки, после которых стало хуже, чем у сайта в те же дни:":
        "\nEdits followed by a drop larger than the whole site's over the same days:",
    "  {a0}  {a1}: {a2} ({a3}), весь сайт {a4}": "  {a0}  {a1}: {a2} ({a3}), whole site {a4}",
    "клики": "clicks",
    "показы": "impressions",
    "\nУгасающие страницы (был пик, потом два окна подряд ниже): {a0}":
        "\nDecaying pages (a peak, then two windows in a row well below it): {a0}",
    "  {a0}: пик {a1} показов ({a2}), сейчас {a3}; весь сайт от того пика {a4}":
        "  {a0}: peak {a1} impressions ({a2}), now {a3}; whole site since that peak {a4}",
    "\nНи одного показа за {a0}+ дней данных после публикации: {a1}":
        "\nNot a single impression in {a0}+ days of data after publication: {a1}",
    "\nРазделы:": "\nSections:",
    "  {a0}  страниц {a1}, правились {a2}": "  {a0}  pages {a1}, edited {a2}",
    "; с результатом {a0}%, {a1} → {a2}, угасают {a3}, без показов {a4}":
        "; with results {a0}%, {a1} → {a2}, decaying {a3}, no impressions {a4}",

    # ── справка ───────────────────────────────────────────────────────────────
    "история публикаций и правок рядом с показами и кликами: какой контент сработал. Без сети":
        "publication and edit history next to impressions and clicks: which content worked. "
        "No network",
    "каталог с контентом (лучше — в git); по умолчанию из indexgap.json":
        "the content folder (ideally a git repository); by default from indexgap.json",
    "выгрузка «Эффективность → Страницы» (Search Console, Bing, Вебмастер): с колонкой даты "
    "или одна на период — период в имени файла или в метке "
    "google@2026-01-01..2026-01-28=pages.csv. Можно повторять":
        "a Performance → Pages export (Search Console, Bing, Yandex Webmaster): with a date "
        "column or one per period — the period in the file name or in the label "
        "google@2026-01-01..2026-01-28=pages.csv. Can be repeated",
    "sitemap.xml на диске: его lastmod — дата правки, если нет git":
        "a sitemap.xml on disk: its lastmod is the edit date when there is no git",
    "замер indexgap cite: цитирования страниц в ИИ-ответах. Можно повторять":
        "an indexgap cite run: citations of pages in AI answers. Can be repeated",
    "папка истории doctor: была ли страница в индексе в каждом прогоне":
        "a doctor history folder: whether the page was indexed in each run",
    "окно сравнения до и после правки, дней (по умолчанию 28)":
        "the before/after comparison window around an edit, in days (default 28)",
    "правка от стольких строк (добавлено + удалено) считается существенной (по умолчанию 10)":
        "an edit of at least this many lines (added + removed) counts as substantive "
        "(default 10)",
    "через сколько дней данных без единого показа страница попадает в список «без показов» "
    "(по умолчанию 90)":
        "after how many days of data without a single impression a page is listed as "
        "\"no impressions\" (default 90)",
    "сколько строк каждого списка печатать": "how many rows of each list to print",
    "записать результат: .json — всё, .csv — строка на страницу. Можно повторять":
        "write the result: .json — everything, .csv — one row per page. Can be repeated",
}
