# -*- coding: utf-8 -*-
"""cli — English. Всё, что человек видит в терминале."""

MESSAGES = {
    "--home {a0}: такой страницы нет среди разобранных файлов. Укажи адрес страницы сборки — полный или путь от --site.":
        "--home {a0}: there is no such page among the parsed files. Give the address "
        "of a page in the build — a full one or a path from --site.",
    "{a0} уже существует и это не график пакета.\n    Перезаписывать чужой файл я не буду — укажи другую папку --history.":
        "{a0} already exists and is not this tool's chart.\n    I will not overwrite "
        "someone else's file — pick another --history folder.",
    "  ! прошлый прогон {a0} повреждён — сравнение с ним пропущено":
        "  ! the previous run {a0} is damaged — the comparison with it was skipped",
    "{a0}: один файл отчёта у двух проектов — «{a1}» и «{a2}»":
        "{a0}: two projects share one report file — “{a1}” and “{a2}”",
    "в тексте страницы есть «TODO» — если это пометка автора, а не предмет текста, страница не дописана":
        "the page text contains “TODO” — if it is the author's note rather than "
        "the subject of the text, the page is unfinished",
    "{a0} — это каталог, а нужен файл.": "{a0} is a directory, a file is needed.",
    "--no-content выключает сверку фактов: датасет прочитан, но с ним ничего не сверялось. Молчание здесь — не «всё хорошо»":
        "--no-content turns off fact-checking: the dataset was read, but nothing "
        "was checked against it. Silence here does not mean all good",
    "{a0} уже существует и это не данные отчёта indexgap.\n    Перезаписывать чужой файл я не буду — укажи другое имя через --out.":
        "{a0} already exists and is not indexgap report data.\n    I will not "
        "overwrite someone else's file — choose another name with --out.",
    "{a0} — символическая ссылка или ведёт за пределы проекта. Писать по ней не стал: убери ссылку или положи на её место обычный файл.":
        "{a0} is a symbolic link or leads outside the project. It was not written "
        "to: remove the link or put an ordinary file in its place.",
    "    Он записан в {a0}. Закоммить его: без него в CI так будет при каждой сборке.":
        "    It is written to {a0}. Commit it: without it CI will do this on every build.",
    "  ! манифеста нет — первый прогон: всё считается новым, у всех страниц сегодняшний lastmod.":
        "  ! there is no manifest — a first run: everything counts as new and every "
        "page gets today's lastmod.",
    "{a0} уже существует, и написал его не indexgap. Заменять без спроса не стал.\n    Если заменить нужно — добавь --force; если нет — укажи другой каталог через --out-dir.":
        "{a0} already exists and indexgap did not write it. It was not replaced "
        "without asking.\n    To replace it, add --force; otherwise choose another "
        "directory with --out-dir.",
    "Манифеста {a0} нет, поэтому новыми считаются все страницы, и --send отправил бы сайт целиком.\n    Если это и есть первая отправка — добавь --first. Если манифест потерялся (чистая сборка в CI) — верни его: повторно слать весь сайт при каждом деплое нельзя.":
        "There is no manifest at {a0}, so every page counts as new and --send would "
        "submit the whole site.\n    If this really is the first submission, add "
        "--first. If the manifest was lost (a clean build in CI), restore it: the "
        "whole site must not be resubmitted on every deploy.",
    "Принято, ключ ещё проверяется (202). Очередь очищена.":
        "Accepted, key validation pending (202). The queue is clear.",
    "заменить sitemap.xml, даже если его написал не indexgap, и записать его, даже если все страницы закрыты":
        "replace sitemap.xml even if indexgap did not write it, and write it even "
        "when every page is closed",
    "первая отправка: манифеста ещё нет, и уйти должен весь сайт":
        "first submission: there is no manifest yet and the whole site should go",
    "принято, ключ ещё проверяется — убедись, что файл ключа открывается по своему адресу":
        "accepted, key validation pending — make sure the key file opens at its address",
    "путь к манифесту; по умолчанию рядом с indexgap.json":
        "path to the manifest; next to indexgap.json by default",
    "сервер перенаправил запрос — ничего не отправлено":
        "the server redirected the request — nothing was submitted",
    "\n! Адрес сайта определить не удалось.":
        "\n! Could not determine the site address.",
    "\n! Каталог со страницами найти не удалось.":
        "\n! Could not find the directory with pages.",
    "  Назови их сам:": "  Name them yourself:",
    "<каталог со страницами>": "<directory with pages>",
    "НЕ НАЙДЕНЫ": "NOT FOUND",
    "Внимание по видам: {a0}": "Warnings by kind: {a0}",
    " и далее": " and more",
    " или ": " or ",
    "<адрес сайта>": "<site address>",
    "НЕ НАЙДЕН — впиши в indexgap.json": "NOT FOUND — put it in indexgap.json",
    "в файле остался блок брифа или TODO — страница не дописана":
        "a brief block or a TODO is left in the file — the page is unfinished",
    "\nНи одна страничная находка не повторилась в двух проектах.":
        "\nNo page-level finding repeated across two projects.",
    "\nНовый ключ IndexNow для ЭТОГО проекта: {a0}":
        "\nA new IndexNow key for THIS project: {a0}",
    "\nОбщее в настройке сайтов:": "\nShared in how the sites are set up:",
    "\nОбщие грабли на страницах (доля страниц проекта):":
        "\nProblems shared across pages (as a share of each project's pages):",
    "\nОдин интент, разные формулировки (показаны первые 10 из {a0}):":
        "\nOne intent, different wordings (showing the first 10 of {a0}):",
    "\nОтчёт: {a0}\nДанные: {a1}": "\nReport: {a0}\nData: {a1}",
    "\nПочему страницы не в индексе:": "\nWhy pages are not indexed:",
    "\nПрервано.": "\nInterrupted.",
    "\nСводный отчёт: {a0}\nДанные: {a1}": "\nCombined report: {a0}\nData: {a1}",
    "\nСкиллы подхватит агент в этом проекте: Claude Code читает .claude/skills сам.":
        "\nYour agent will pick the skills up in this project: Claude Code reads "
        ".claude/skills on its own.",
    "\nСледующая команда:": "\nNext command:",
    "\nСоздано заготовок: {a0} в {a1}": "\nStubs created: {a0} in {a1}",
    "\nСравнение поисковиков:": "\nEngine by engine:",
    "\nЧто установлено:": "\nWhat was installed:",
    "\nЭто разбор без записи. Чтобы создать заготовки — добавь --write.":
        "\nThis was an audit with nothing written. To create the stubs, add --write.",
    "    Оставлена первая. Если это разные страницы — поправь ключи.":
        "    The first one was kept. If these really are different pages, fix the "
        "keywords.",
    "    Порог, срабатывающий почти на всех страницах всех проектов, —\n    это вопрос к порогу, а не к страницам. Правится в indexgap.json\n    или профилем: `indexgap profiles`.":
        "    A threshold that fires on nearly every page of every project is\n"
        "    a question about the threshold, not about the pages. Change it in\n"
        "    indexgap.json or with a profile: `indexgap profiles`.",
    "    С --send это отправит ВЕСЬ сайт. Если это не то, что нужно, восстанови .indexgap-manifest.json из истории.":
        "    With --send this would submit the WHOLE site. If that is not what you "
        "want, restore .indexgap-manifest.json from history.",
    "    Сверка с sitemap пропущена — это не значит, что страниц в нём нет.":
        "    The sitemap comparison was skipped — that does not mean the pages are "
        "missing from it.",
    "    Укажи каталог публикации: --key-dir ./public":
        "    Name the publish directory: --key-dir ./public",
    "   (угадано — проверь)": "   (guessed — check it)",
    "   (уже был, не тронут)": "   (already there, untouched)",
    "   (уже был, вписано из флагов: {a0})": "   (already there; updated from the flags: {a0})",
    "  ! --write-key без --key-dir: файл ключа должен лежать в КОРНЕ САЙТА, а не рядом с исходниками.":
        "  ! --write-key without --key-dir: the key file must sit at the SITE ROOT, "
        "not next to your sources.",
    "  ! колонка с ключом не названа `keyword` — взята «{a0}». Если это не она, укажи явно: --keyword <имя колонки>":
        "  ! the keyword column is not called `keyword` — took “{a0}”. If that is "
        "the wrong one, say so: --keyword <column name>",
    "  ! манифест был повреждён и прочитан как пустой — у всех страниц будет сегодняшний lastmod":
        "  ! the manifest was corrupt and read as empty — every page will get "
        "today's lastmod",
    "  ! манифест повреждён и прочитан как пустой — очередь считается с нуля.":
        "  ! the manifest is corrupt and was read as empty — the queue starts from "
        "scratch.",
    "  ! файл прочитан как {a0}; для надёжности пересохрани его в UTF-8":
        "  ! the file was read as {a0}; to be safe, re-save it as UTF-8",
    "  ! шардов больше одного: если ./public не корень сайта, укажи --public-prefix, иначе индекс будет ссылаться не туда":
        "  ! more than one shard: if ./public is not the site root, pass "
        "--public-prefix, or the index will point to the wrong place",
    "  (потеряно {a0}: {a1})": "  (lost {a0}: {a1})",
    "  .gitignore — дописаны служебные файлы":
        "  .gitignore — working files appended",
    "  indexgap indexnow push {a0} --source manifest --site {a1} --key {a2} --write-key --key-dir <каталог публикации>":
        "  indexgap indexnow push {a0} --source manifest --site {a1} --key {a2} --write-key --key-dir "
        "<publish directory>",
    "  {a0:<24} {a1} проекта: {a2}{a3}": "  {a0:<24} {a1} projects: {a2}{a3}",
    "  {a0} — блок для Codex": "  {a0} — the block for Codex",
    "  · {a0:<20} {a1:>6} стр.  критично {a2:>4}  внимание {a3:>4}  [{a4}]":
        "  · {a0:<20} {a1:>6} pages  critical {a2:>4}  warnings {a3:>4}  [{a4}]",
    "  Не записано строк: {a0}": "  Rows not written: {a0}",
    "  Он привязан к домену файлом в корне сайта. Ключ от другого проекта здесь не сработает — протокол ответит 403.":
        "  It is bound to the domain by a file at the site root. A key from another "
        "project will not work here — the protocol answers 403.",
    "  батч {a0}: {a1}": "  batch {a0}: {a1}",
    "  датасет    {a0}": "  dataset    {a0}",
    "  датасет    не найден — сверка фактов работать не будет":
        "  dataset    not found — fact-checking will not run",
    "  не покрыто → {a0}": "  not covered → {a0}",
    "  не получат → {a0}": "  will not be told → {a0}",
    "  не сопоставлено: {a0} (проверь keyword во фронтматтере или имена папок)":
        "  unmatched: {a0} (check the keyword in the frontmatter, or the folder names)",
    "  он должен открываться как {a0}/{a1}.txt":
        "  it must be reachable at {a0}/{a1}.txt",
    "  сайт       {a0}": "  site       {a0}",
    "  страницы   {a0}": "  pages      {a0}",
    "  тип        {a0}   ({a1})": "  type       {a0}   ({a1})",
    "  ! {a0} адрес(ов) в sitemap закрыты в {a1} (Disallow) — поисковик их не обойдёт: {a2}. Открой раздел или закрой страницы noindex.":
        "  ! {a0} address(es) in the sitemap are blocked in {a1} (Disallow) — the search "
        "engine will not crawl them: {a2}. Open the section or close those pages with noindex.",
    "  ! {a0} адрес(ов) длиннее {a1} символов — поисковик такой адрес из sitemap не примет, укороти slug: {a2}":
        "  ! {a0} address(es) are longer than {a1} characters — a search engine will not "
        "accept such an address from a sitemap; shorten the slug: {a2}",
    "  удалён устаревший шард: {a0}": "  removed a stale shard: {a0}",
    "  черновиков не опубликовано: {a0} (status: draft во фронтматтере)":
        "  drafts held back: {a0} (status: draft in the frontmatter)",
    "  что это доказывает → {a0}": "  what that proves → {a0}",
    "  ← похоже на непонастроенный порог": "  ← looks like a misconfigured threshold",
    ", просрочено {a0}": ", {a0} stale",
    "--out {a0} уже существует и это не отчёт пакета.\n    Перезаписывать чужой файл я не буду — укажи другое имя.":
        "--out {a0} already exists and is not one of this tool's reports.\n"
        "    I will not overwrite someone else's file — pick another name.",
    "--out {a0} — это каталог. Укажи имя файла, например {a1}":
        "--out {a0} is a directory. Give a file name, for example {a1}",
    "CSV с семантикой": "keyword CSV",
    "JSON с описанием проектов": "JSON describing the projects",
    "URL главной; по умолчанию — сам --site":
        "URL of the home page; defaults to --site itself",
    "URL файла ключа, если он не в корне":
        "URL of the key file, if it is not at the root",
    "[движок=]файл.csv": "[engine=]file.csv",
    "[источник=]файл": "[source=]file",
    "sitemap не прочитан: {a0}\n    Пока он не читается, сверять не с чем — «потеряно всё» в такой ситуации было бы враньём.":
        "sitemap not read: {a0}\n    Until it can be read there is nothing to "
        "compare against — reporting “everything lost” here would be a lie.",
    "{a0} не читается: {a1}.\n    Это файл настроек проекта. Поправь его или удали и запусти `indexgap init` заново.":
        "{a0} cannot be read: {a1}.\n    This is the project settings file. Fix it, "
        "or delete it and run `indexgap init` again.",
    "{a0} — это файл, а нужен каталог со страницами.":
        "{a0} is a file — a directory of pages is needed.",
    "{a0}: ни одной строки с данными.": "{a0}: not a single data row.",
    "В {a0} нет ни одной страницы (.html, .htm, .md, .markdown).\n    Если страницы лежат глубже — укажи нужный подкаталог.":
        "There is not a single page in {a0} (.html, .htm, .md, .markdown).\n"
        "    If the pages sit deeper, name the subdirectory.",
    "Включено: {a0}   Исключено (noindex, canonical, черновики): {a1}":
        "Included: {a0}   Excluded (noindex, canonical, drafts): {a1}",
    "Дальше: попроси агента заполнить их по брифу внутри каждого файла.":
        "Next: ask your agent to fill them in, following the brief inside each file.",
    "Датировано страниц: {a0} из {a1}": "Pages carrying a date: {a0} of {a1}",
    "Если работаешь в Codex — добавь блок в AGENTS.md: `indexgap init --agents`":
        "Working in Codex? Add the block to AGENTS.md: `indexgap init --agents`",
    "Индексация — {a0}": "Indexation — {a0}",
    "К генерации:      {a0}": "To generate:      {a0}",
    "Каталога {a0} нет. Проверь путь.": "There is no {a0} directory. Check the path.",
    "Колонки «{a0}» в {a1} нет.\n    Есть: {a2}\n    Укажи нужную: --keyword <имя колонки>":
        "There is no “{a0}” column in {a1}.\n    There is: {a2}\n"
        "    Name the right one: --keyword <column name>",
    "Колонки с ключевым словом в {a0} не нашлось.\n    Есть: {a1}\n    Укажи нужную: --keyword <имя колонки>":
        "No keyword column was found in {a0}.\n    There is: {a1}\n"
        "    Name the right one: --keyword <column name>",
    "Контроль качества programmatic-конвейера":
        "Quality control for a programmatic SEO pipeline",
    "Критично: {a0}   Внимание: {a1}   Сирот: {a2}   Похожих пар: {a3}":
        "Critical: {a0}   Warnings: {a1}   Orphans: {a2}   Similar pairs: {a3}",
    "Критично: {a0}   Внимание: {a1}   Сирот: {a2}   Похожих пар: {a3} (выборка: группы клонов сравнивались с образцом)":
        "Critical: {a0}   Warnings: {a1}   Orphans: {a2}   Similar pairs: {a3} "
        "(a sample: clone groups were compared against a representative)",
    "Не проверено проектов: {a0}": "Projects not checked: {a0}",
    "Не хватает данных о проекте.\n    Либо укажи их явно: indexgap check ./content --site https://example.com\n    Либо один раз выполни `indexgap init` в корне проекта — тогда\n    ежедневная команда станет просто `indexgap check`.":
        "Not enough is known about the project.\n"
        "    Either say it outright: indexgap check ./content --site https://example.com\n"
        "    Or run `indexgap init` once at the project root — after that\n"
        "    the daily command is just `indexgap check`.",
    "Новых: {a0}   Изменённых: {a1}   Без изменений: {a2}   Пропало: {a3}":
        "New: {a0}   Changed: {a1}   Unchanged: {a2}   Gone: {a3}",
    "Отбраковано:      {a0}": "Rejected:         {a0}",
    "Отправлено, очередь очищена.": "Submitted, the queue is clear.",
    "Отправлять нечего.": "Nothing to submit.",
    "Отчёт: {a0}\nДанные: {a1}": "Report: {a0}\nData: {a1}",
    "Получат уведомление ({a0}): {a1}": "Will be notified ({a0}): {a1}",
    "Принято {a0} из {a1}. Принятые отмечены и повторно не поедут; остальные останутся в очереди.":
        "{a0} of {a1} accepted. The accepted ones are marked and will not be sent "
        "again; the rest stay in the queue.",
    "Проверка перед публикацией": "Pre-publish review",
    "Проверки текста здесь не запускались — это делает `indexgap check`.":
        "Text checks did not run here — `indexgap check` does that.",
    "Проект — ": "Project — ",
    "Проект: {a0}\n": "Project: {a0}\n",
    "Проектов в портфеле: {a0}": "Projects in the portfolio: {a0}",
    "Пропущено (файл уже есть): {a0}": "Skipped (the file already exists): {a0}",
    "Профили типов контента:\n": "Content-type profiles:\n",
    "Профиль — {a0} ({a1})": "Profile — {a0} ({a1})",
    "Прочие источники — {a0}": "Other sources — {a0}",
    "Разбор потерь": "Where the pages went",
    "Разбор целиком: {a0}": "Full breakdown: {a0}",
    "Разобрано страниц: {a0}": "Pages parsed: {a0}",
    "Сверено с датасетом: {a0} из {a1}": "Checked against the dataset: {a0} of {a1}",
    "Строк в датасете: {a0}": "Rows in the dataset: {a0}",
    "Файл ключа: {a0}": "Key file: {a0}",
    "Чинить в этом порядке:": "Fix in this order:",
    "сайт": "site",
    "Что понято про проект:": "What was worked out about the project:",
    "Это пробный прогон: {a0} URL готовы к отправке. Чтобы отправить — добавь --send.":
        "This was a dry run: {a0} URLs are ready to submit. To actually send them, "
        "add --send.",

    # ── справка по аргументам ─────────────────────────────────────────────────
    "адрес сайта целиком; по умолчанию из indexgap.json":
        "the full site address; taken from indexgap.json by default",
    "адрес сайта, если определить не удалось":
        "the site address, if it could not be worked out",
    "воронка: сгенерировано → sitemap → индексы поисковиков":
        "the funnel: generated → sitemap → search engine indexes",
    "все локальные проверки и отчёт": "every local check, plus the report",
    "выгрузка индексации или цитирований Copilot из Bing AI Performance; несколько раз для разных источников":
        "an indexation export or Copilot citations from Bing AI Performance; repeat it for different sources",
    "выгрузка со списком страниц: панель вебмастера, Ahrefs, Semrush, Screaming Frog, GA4, цитирования Copilot из Bing AI Performance и другие. CSV, XLSX, JSON или список адресов. Можно указывать несколько раз: --indexed google=gsc.csv --indexed ahrefs=pages.xlsx. Источник определяется сам; метка нужна, когда имя файла ни о чём не говорит":
        "an export listing pages: a webmaster panel, Ahrefs, Semrush, Screaming "
        "Frog, GA4, Copilot citations from Bing AI Performance and others. CSV, "
        "XLSX, JSON or a plain list of addresses. Repeat "
        "it as needed: --indexed google=gsc.csv --indexed ahrefs=pages.xlsx. The "
        "source is detected on its own; a label is only needed when the filename "
        "says nothing",
    "действительно отправить; без него — пробный прогон":
        "actually submit; without it this is a dry run",
    "действительно создать файлы": "actually create the files",
    "доля заполненных колонок, ниже которой строка отбраковывается (по умолчанию 0 — не отбраковывать)":
        "the share of filled columns below which a row is rejected (default 0 — "
        "reject nothing)",
    "единиц измерения в датасете нет — сверка идёт по всем числам":
        "the dataset has no units — every number is checked",
    "единицы фактов ({a0}): {a1}": "fact units ({a0}): {a1}",
    "из датасета": "from the dataset",
    "из конфига": "from the config",
    "какие бывают типы контента и чем отличаются":
        "what content types exist and how they differ",
    "каталог для отдельных отчётов по каждому проекту":
        "directory for the per-project reports",
    "каталог проекта": "project directory",
    "каталог публикации": "publish directory",
    "каталог со страницами": "directory of pages",
    "каталог со страницами; по умолчанию из indexgap.json":
        "directory of pages; taken from indexgap.json by default",
    "ключ IndexNow: 8–128 символов латиницы и цифр, который ты придумываешь сам. Без флага — "
    "из \"indexnow\" в indexgap.json, потом INDEXNOW_KEY из окружения или хранилища ключей":
        "the IndexNow key: 8–128 latin characters and digits that you invent yourself. Without "
        "the flag, the one under \"indexnow\" in indexgap.json, then INDEXNOW_KEY from the "
        "environment or the key store",
    "колонка с ключом": "the keyword column",
    "колонка с ключом в датасете": "the keyword column in the dataset",
    "  строк датасета без страницы: {a0} — например: {a1}":
        "  dataset rows without a page: {a0} — for example: {a1}",
    "Принято намеренно (ignore в indexgap.json): {a0} — в счёт и в наряды не идут":
        "Accepted on purpose (ignore in indexgap.json): {a0} — not counted and no briefs",
    "Намерение запросов: покупка {a0}, выбор {a1}, информация {a2}, неясно {a3}":
        "Query intent: buying {a0}, choosing {a1}, learning {a2}, unclear {a3}",
    "\nУ первой страницы выдачи — {a0} страниц(ы): позиция 8–20 и показы есть. Доработать их дешевле, чем писать новые:":
        "\nNear page one — {a0} page(s) at positions 8–20 with impressions. Improving "
        "them is cheaper than writing new ones:",
    "{a0}: у проекта «{a1}» поле `{a2}` должно быть строкой.": "{a0}: project “{a1}”: `{a2}` must be a string.",
    "{a0}: у проекта «{a1}» поле `indexed` должно быть списком строк.": "{a0}: project “{a1}”: `indexed` must be a list of strings.",
    "{a0}: значение `{a1}` должно быть строкой, а там {a2}.": "{a0}: `{a1}` must be a string, and it is {a2}.",
    "Адрес сайта взят из файлов рядом со страницами: {a0} — если не так, укажи --site":
        "The site address was taken from the files beside the pages: {a0} — if that is wrong, pass --site",
    "Не указан адрес сайта: добавь --site https://… — или запиши `site` в indexgap.json.":
        "The site address is missing: add --site https://… — or write `site` into indexgap.json.",
    "{a0} {a1}: такого файла нет.": "{a0} {a1}: there is no such file.",
    "  Порядок: сначала деплой — и проверь, что изменённая страница и файл ключа уже открываются на сайте, — потом --send. Отправленное отмечается, и после раннего --send поисковик обойдёт старую версию.":
        "  Order: deploy first — and check that the changed page and the key file "
        "already open on the site — then --send. What is sent is marked, and after an "
        "early --send the search engine crawls the old version.",
    "  ! в последнем отчёте check ({a0}) у отправляемых страниц {a1} критичных находок — сначала почини и пересобери, потом отправляй":
        "  ! the last check report ({a0}) has {a1} critical findings on the pages to be "
        "sent — fix and rebuild first, then send",
    "  ! robots.txt указывает на sitemap, которого нет в сборке: {a0} — на живом сайте это скорее всего 404. Исправь строку Sitemap: или собери этот файл":
        "  ! robots.txt points at a sitemap that is not in the build: {a0} — on the "
        "live site it is most likely a 404. Fix the Sitemap: line or build that file",
    "{a0}: сюда нельзя записать манифест — sitemap не строился. Укажи другое место через --manifest.":
        "{a0}: the manifest cannot be written here — the sitemap was not built. "
        "Choose another place with --manifest.",
    "\n{a0}: не удалось записать или прочитать ({a1}).": "\n{a0}: could not write or read it ({a1}).",
    "Базовой линии {a0} нет. Её делают обычным прогоном:\n    indexgap check --out {a0}\n    и коммитят вместе с проектом.":
        "There is no baseline at {a0}. It is made by an ordinary run:\n"
        "    indexgap check --out {a0}\n    and committed with the project.",
    "{a0} — не данные прогона indexgap check. Базовой линией служит JSON, который пишет `indexgap check`.":
        "{a0} is not data from an indexgap check run. The baseline is the JSON "
        "that `indexgap check` writes.",
    "Против базовой линии {a0}: новых находок {a1}, из них критичных {a2}; исчезло {a3}.":
        "Against the baseline {a0}: new findings {a1}, critical among them {a2}; "
        "gone {a3}.",
    "  … и ещё {a0}": "  … and {a0} more",
    "данные прошлого прогона: находки, которые в них уже были, считаются долгом, и --strict валит сборку только на новых":
        "data from an earlier run: findings already in it count as known debt, "
        "and --strict fails the build only on new ones",
    "куда положить HTML-отчёт; данные для машин ложатся рядом, с расширением .json. Имя с .json — это имя данных, отчёт тогда рядом, .html":
        "where to write the HTML report; the machine-readable data goes next to "
        "it with a .json extension. A name ending in .json names the data, and "
        "the report goes next to it as .html",
    "конфиг: {a0}": "config: {a0}",
    "куда записать разбор целиком": "where to write the full breakdown",
    "куда класть заготовки": "where to put the stubs",
    "куда писать; по умолчанию рядом со страницами":
        "where to write; next to the pages by default",
    "куда положить файл ключа — это КОРЕНЬ САЙТА":
        "where to put the key file — this is the SITE ROOT",
    "не ходить за реестром участников, взять встроенный список":
        "do not fetch the participant registry, use the built-in list",
    "ненулевой код возврата при критичных находках — для CI":
        "exit non-zero when there are critical findings — for CI",
    "один прогон по нескольким проектам и сводный разбор":
        "one run across several projects, plus a combined breakdown",
    "перезаписать существующий indexgap.json": "overwrite an existing indexgap.json",
    "пропустить проверки машинной читаемости":
        "skip the machine-readability checks",
    "пропустить проверки текста": "skip the text checks",
    "путь или URL sitemap.xml для сверки":
        "path or URL of sitemap.xml to compare against",
    "путь к indexgap.json; по умолчанию ищется рядом со страницами":
        "path to indexgap.json; looked for next to the pages by default",
    "путь к robots.txt проекта": "path to the project's robots.txt",
    "путь, по которому файлы будут доступны на сайте, если --out-dir не корень публикации":
        "the path the files will be served under, if --out-dir is not the publish root",
    "разобрать семантику и разложить заготовки под генерацию":
        "audit the keyword set and lay out stubs for generation",
    "сверка фактов и швов шаблона выключена профилем «{a0}»: страницы не порождаются датасетом, сверять не с чем. Молчание здесь — не «всё хорошо»":
        "the “{a0}” profile switches off fact-checking and template-seam detection: "
        "these pages are not generated from a dataset, so there is nothing to check "
        "against. Silence here does not mean “all good”",
    "сгенерировать новый ключ IndexNow для этого проекта":
        "mint a new IndexNow key for this project",
    "семантика (CSV или XLSX) — включает сверку фактов с данными строк":
        "the keyword set (CSV or XLSX) — switches on fact-checking against the rows",
    "собрать sitemap с шардингом и честным lastmod":
        "build a sitemap with sharding and an honest lastmod",
    "создать AGENTS.md для Codex, если его нет":
        "create AGENTS.md for Codex if it is missing",
    "создать файл ключа": "create the key file",
    "сообщить об изменившихся страницах через IndexNow; "
    "то же, что indexnow push --source manifest":
        "tell IndexNow which pages changed; same as indexnow push --source manifest",
    "тип контента: catalog, events, ugc, product":
        "content type: catalog, events, ugc, product",
    "тип контента: catalog, events, ugc, product. Меняет пороги и набор проверок — см. `indexgap profiles`":
        "content type: catalog, events, ugc, product. Changes thresholds and which "
        "checks run — see `indexgap profiles`",
    "установить в проект: скиллы для агента и конфиг":
        "install into this project: the agent skills and a config",
    "файл со своим шаблоном брифа вместо стандартного":
        "a file with your own brief template instead of the default",
    "шаблон пути": "path template",
    "язык: {a0}": "language: {a0}",
    "не определён": "not detected",

    # ── цитирование в ИИ-ответах (Bing AI Performance) ─────────────────
    "\nЦитируется в ИИ-ответах, хотя закрыто от индекса ({a0}):":
        "\nCited in AI answers, though closed from the index ({a0}):",
    "\nЦитируется, но такой страницы среди файлов сайта нет ({a0}):":
        "\nCited, but no such page among the site's files ({a0}):",
    "\nЧаще всего цитируется:":
        "\nMost cited:",
    "         → страница убрана из поиска, но продолжает быть источником ответов. Если закрыта сознательно — проверь, устраивает ли это тебя; ассистент обновит выборку не сразу.":
        "→ the page was removed from search but still serves as a source for "
        "answers. If it was closed on purpose, check that this is acceptable; "
        "the assistant will not refresh its sample straight away.",
    "         → удалена, переименована или не попала в сборку. Ответы ИИ ведут людей на неё до сих пор.":
        "→ deleted, renamed or left out of the build. AI answers still send "
        "people to it.",
    "Цитирование — {a0}: {a1} страниц(ы), {a2} цитирований":
        "Citations — {a0}: {a1} page(s), {a2} citations",
    "\nЦитируется, но в sitemap нет ({a0}):":
        "\nCited, but not in the sitemap ({a0}):",
    "         → ИИ нашёл и использует страницу, которую ты в sitemap не отдаёшь. Если убрал сознательно — ничего делать не нужно.":
        "         → the AI found and uses a page you do not list in the sitemap. If you left it out on purpose, nothing to do.",

    # ── несколько sitemap и адреса вне сайта ─────────────────────────────
    "\nВ веб-выдаче есть файлы, а не страницы ({a0}) — обычно это не беда, но стоит знать.":
        "\nWeb results include files rather than pages ({a0}) — usually harmless, but worth knowing.",
    "\nПоисковик знает адреса на других хостах ({a0}):":
        "\nThe search engine knows addresses on other hosts ({a0}):",
    "\nПоисковик знает страницы, которых нет среди файлов сайта ({a0}):":
        "\nThe search engine knows pages that are not among the site's files ({a0}):",
    "         → стенды, админки и служебные сервисы в поиске не нужны: отдай на этих хостах X-Robots-Tag: noindex или закрой их входом. Проверь каждый — выгрузка показывает прошлое, не текущее.":
        "         → staging, admin and internal services have no business in search: send X-Robots-Tag: noindex on those hosts or put them behind a login. Check each one — the export shows the past, not the present.",
    "         → удалены или переименованы. Если у страницы был трафик — перенаправь её 301 на ближайшую живую; если нет — 410 достаточно.":
        "         → deleted or renamed. If a page had traffic, 301 it to the nearest live page; if not, 410 is enough.",
    "  ! robots.txt объявляет ещё {a0} sitemap-файл(а), которых нет в сверке, — шаг «в sitemap» будет занижен. Добавь:":
        "  ! robots.txt declares {a0} more sitemap file(s) that are not part of the check — the “in sitemap” step will come out low. Add:",

    # ── doctor --live ─────────────────────────────────────────────────────
    "\nПроверено вживую: {a0} из {a1} уже в порядке — перенаправлены, удалены или закрыты от индекса.":
        "\nChecked live: {a0} of {a1} are already fine — redirected, removed or closed from the index.",
    "         Выгрузка показывает прошлое. Что из этого уже исправлено, покажет --live (проверит каждый адрес по сети).":
        "         The export shows the past. --live will show which of these are already fixed (it checks each address over the network).",
    "Не удалось проверить ({a0}): нет ответа, сервер занят (429, 5xx) или редиректы не закончились.":
        "Could not check ({a0}): no answer, the server is busy (429, 5xx) or the "
        "redirects never ended.",
    "Проверены первые {a0} из {a1}.":
        "Checked the first {a0} of {a1}.",
    "Требует действий:":
        "Needs action:",
    "отвечает {a0}, а среди файлов сайта её нет — локальная сборка устарела или страница собирается не отсюда":
        "answers {a0}, but is not among the site's files — the local build is stale or the page is built elsewhere",
    "открыт для индексации: отвечает 200 без noindex. Страница входа тоже страница — закрой хост заголовком X-Robots-Tag: noindex":
        "open to indexing: answers 200 without noindex. A login page is still a page — close the host with X-Robots-Tag: noindex",
    "проверить вживую адреса, которые поисковик знает, а на сайте их нет: стоит ли редирект, закрыт ли хост. Ходит в сеть":
        "check live the addresses the engine knows but the site does not contain: is there a redirect, is the host closed. Uses the network",
    "Все {a0} страниц закрыты от индекса (noindex, canonical, черновики) — пустой sitemap не записан.\n    Проверь noindex в шаблоне и X-Robots-Tag в _headers, netlify.toml, vercel.json. Если так и задумано — добавь --force.":
        "All {a0} pages are closed to indexing (noindex, canonical, drafts) — an empty "
        "sitemap was not written.\n    Check noindex in the template and X-Robots-Tag in "
        "_headers, netlify.toml, vercel.json. If this is intended, add --force.",
    "robots.txt в сборке не действует: сайт живёт под /{a0}/, а поисковики читают только {a1}://{a2}/robots.txt. Правила из него не проверялись; настоящий файл хоста можно передать через --robots":
        "robots.txt in the build has no effect: the site lives under /{a0}/, and "
        "search engines read only {a1}://{a2}/robots.txt. Its rules were not "
        "checked; pass the host's real file with --robots",

    # ── риск по шаблонам ──────────────────────────────────────────────────────
    "Самые рискованные шаблоны (риск 0–100):": "Riskiest templates (risk 0–100):",
    "  {a0:>3}  {a1}  — {a2} стр., критично на {a3:.0%}, внимание на {a4:.0%}; {a5}":
        "  {a0:>3}  {a1}  — {a2} pages, critical on {a3:.0%}, warnings on {a4:.0%}; {a5}",

    # ── diff ──────────────────────────────────────────────────────────────────
    "Было — {a0}": "Before — {a0}",
    "Стало — {a0}": "After — {a0}",
    "Страниц было {a0}, стало {a1}: исчезло {a2}, новых {a3}":
        "Pages before {a0}, after {a1}: {a2} gone, {a3} new",
    "Критично: {a0}   Внимание: {a1}   К сведению: {a2}":
        "Critical: {a0}   Warnings: {a1}   Info: {a2}",
    "OLD и NEW — один и тот же каталог {a0}: сравнивать нечего. Нужны две сборки — та, что на проде, и новая.":
        "OLD and NEW are the same directory {a0}: there is nothing to compare. "
        "Two builds are needed — the one in production and the new one.",
    "Редиректы новой сборки: {a0} — правил {a1}": "Redirects of the new build: {a0} — {a1} rules",
    "Файлов редиректов (_redirects, netlify.toml, vercel.json) рядом с новой сборкой нет: исчезнувшая страница считается 404":
        "No redirect files (_redirects, netlify.toml, vercel.json) next to the new build: "
        "a page that disappears counts as a 404",
    "  новые по шаблонам: {a0}": "  new by template: {a0}",
    "Находки check: новых критичных {a0}, новых «внимание» {a1}; исчезло критичных {a2}":
        "check findings: {a0} new critical, {a1} new warnings; {a2} critical gone",
    "  правка шаблона {a0}: {a1} изменился на {a2} из {a3} — «{a4}» → «{a5}»":
        "  template change {a0}: {a1} changed on {a2} of {a3} — “{a4}” → “{a5}”",
    "две сборки до деплоя: что этот деплой сломает":
        "two builds before a deploy: what this deploy will break",
    "каталог сборки, которая сейчас на проде": "directory of the build that is in production now",
    "каталог новой сборки": "directory of the new build",
    "путь к indexgap.json; по умолчанию ищется рядом с новой сборкой":
        "path to indexgap.json; looked up next to the new build by default",
    "не прогонять проверки check по обеим сборкам — только сравнение страниц":
        "do not run the check findings on both builds — compare pages only",
    "семантика (CSV или XLSX) для обеих сборок — тогда сравниваются и числа, которых нет в данных":
        "keyword dataset (CSV or XLSX) for both builds — then numbers that are not "
        "in the data are compared too",
    "Датасет — {a0}: строк {a1}, сверяется с обеими сборками":
        "Dataset — {a0}: {a1} rows, matched against both builds",
    "  скачано {a0} из {a1}…": "  fetched {a0} of {a1}…",
    "URL sitemap; по умолчанию — из robots.txt, иначе /sitemap.xml":
        "sitemap URL; by default from robots.txt, otherwise /sitemap.xml",
    "адрес сайта целиком, со схемой": "the full site address, with the scheme",
    "куда сложить страницы; каталог должен быть новым или пустым":
        "where to put the pages; the directory must be new or empty",
    "пауза между запросами одного потока, в секундах":
        "pause between requests of one worker, in seconds",
    "скачать все страницы из sitemap, без потолка":
        "fetch every page in the sitemap, with no cap",
    "скачать живой сайт по sitemap в каталог для check — когда сборки нет. Ходит в сеть":
        "download a live site from its sitemap into a directory for check — when "
        "there is no build. Uses the network",
    "сколько запросов идёт одновременно, от 1 до {a0}":
        "how many requests run at once, 1 to {a0}",
    "сколько страниц скачать, по умолчанию {a0}; 0 — все, только вместе с --all":
        "how many pages to fetch, {a0} by default; 0 means all, only together with --all",
    "идти и по ссылкам: от главной и адресов sitemap, в ширину; покажет страницы, которых "
    "нет в sitemap, и адреса sitemap, на которые не ведёт ни одна ссылка":
        "follow links too: from the home page and the sitemap addresses, breadth first; "
        "shows pages missing from the sitemap and sitemap addresses no link leads to",
    "сохранять DOM, который нарисовал установленный Chrome или Chromium, а не исходный "
    "HTML — для страниц, которые рисует JavaScript":
        "save the DOM an installed Chrome or Chromium rendered instead of the raw HTML — "
        "for pages that JavaScript draws",
    "путь к браузеру для --render, если он не нашёлся сам":
        "path to the browser for --render when it is not found on its own",
    "запускать браузер без песочницы — только в одноразовом контейнере под root":
        "run the browser without its sandbox — only in a throwaway container as root",
    "  ! скиллы в .claude/skills/ от другой версии indexgap: {a0}. Обнови их командой `indexgap init` в корне проекта — indexgap.json она не трогает":
        "  ! skills in .claude/skills/ come from another indexgap version: {a0}. Run "
        "`indexgap init` in the project root to update them — it leaves indexgap.json alone",
    '\nРазрывы по разделам (дошло до конца воронки по сайту: {a0:.0%}):':
        '\nGaps by section (reached the end of the funnel across the site: {a0:.0%}):',
    '  ← разрыв здесь':
        '  ← the gap is here',
    '  {a3:<24} потеряно {a0:>4} из {a1:<5} дошло {a2:>4.0%}{a4}':
        '  {a3:<24} lost {a0:>4} of {a1:<5} reached {a2:>4.0%}{a4}',
    '  … ещё разделов: {a0} — все в JSON':
        '  … {a0} more section(s) — all of them in the JSON',
    '         Подсвеченный раздел теряет заметно больше остального сайта: причина обычно общая для раздела — шаблон, перелинковка или sitemap этого раздела, а не каждая страница по отдельности.':
        '         A highlighted section loses noticeably more than the rest of the site: the cause is usually shared by the whole section — its template, its internal links or its sitemap — not each page on its own.',
    '\nБоты ИИ-поиска получили ошибку на страницах, которые есть в сборке ({a0}):':
        '\nAI search bots got an error on pages that exist in the build ({a0}):',
    '\nБоты по логам ({a0} строк):':
        '\nBots in the logs ({a0} lines):',
    '\nИИ-поиск не открывал {a0} из {a1} страниц, пригодных к индексации.':
        '\nAI search never opened {a0} of {a1} indexable pages.',
    '\nС прошлого замера:':
        '\nSince the previous measurement:',
    '      новые среди источников: {a0}':
        '      new among the sources: {a0}',
    '      пропали из источников: {a0}':
        '      gone from the sources: {a0}',
    '  ! домен в замерах разный — сравнение почти ничего не значит':
        '  ! the two measurements are for different domains — the comparison means little',
    '  {a0:<18} {a1}  на {a2} стр., например {a3}':
        '  {a0:<18} {a1}  on {a2} page(s), e.g. {a3}',
    '  {a0:<18} {a1}/{a2} → {a3}/{a4}  ({a5:+.0%})  {a6}':
        '  {a0:<18} {a1}/{a2} → {a3}/{a4}  ({a5:+.0%})  {a6}',
    '  {a0:<20} {a1:<24} запросов {a2:>6}  страниц {a3:>5} из {a4}{a5}':
        '  {a0:<20} {a1:<24} requests {a2:>6}  pages {a3:>5} of {a4}{a5}',
    '  {a3:<24} не открыто {a0:>4} из {a1:<5} открыто {a2:>4.0%}{a4}':
        '  {a3:<24} not opened {a0:>4} of {a1:<5} opened {a2:>4.0%}{a4}',
    '  Вопросы с заметным сдвигом:':
        '  Questions with a notable shift:',
    '  Не сравнивались — есть только в одном замере: новых {a0}, убранных {a1}':
        '  Not compared — present in one measurement only: {a0} new, {a1} removed',
    '  Ни по одному вопросу сдвиг не выходит за шум: прогонов на вопрос мало. Больше --runs — меньше шума.':
        '  No question shifted beyond noise: there are few runs per question. More --runs, less noise.',
    '  По разделам (открыто ИИ-поиском по сайту: {a0:.0%}):':
        '  By section (opened by AI search across the site: {a0:.0%}):',
    '  общих пар «вопрос × провайдер» нет — сравнивать нечего':
        '  no question × provider pair is in both — nothing to compare',
    '  ошибок на {a0} стр.':
        '  errors on {a0} page(s)',
    '  процитировано {a0}':
        '  cited {a0}',
    '--against сравнивает с прошлым замером: добавь --baseline old.json':
        '--against compares with a previous measurement: add --baseline old.json',
    'access-лог сервера (combined или JSON-строки, можно .gz): какие страницы забирали боты ИИ-поиска; несколько раз для нескольких файлов':
        "the server's access log (combined or JSON lines, .gz is fine): which pages AI search bots fetched; repeat for several files",
    'access.log':
        'access.log',
    'Нужен хотя бы --sitemap, --indexed, --logs или --probe-bots, иначе сверять не с чем.\n    --sitemap ./public/sitemap.xml\n    --indexed google=gsc.csv --indexed bing=bing.csv\n    --logs /var/log/nginx/access.log':
        'At least --sitemap, --indexed, --logs or --probe-bots is needed, otherwise there is nothing to compare with.\n    --sitemap ./public/sitemap.xml\n    --indexed google=gsc.csv --indexed bing=bing.csv\n    --logs /var/log/nginx/access.log',
    'Открыто ИИ-поиском (по логам)':
        'Opened by AI search (logs)',
    'Цитирование — {a0}: {a1} страниц(ы), {a2} прогонов с цитатой':
        'Citations — {a0}: {a1} page(s), {a2} run(s) with a citation',
    'в пределах шума':
        'within noise',
    'заметно (p={a0:.2f})':
        'notable (p={a0:.2f})',
    'ни бот ИИ-поиска, ни визит по запросу человека страницу не открывали':
        "neither an AI search bot nor a person's request opened the page",
    'прошлый замер: показать, что изменилось, и что из этого не шум':
        'a previous measurement: show what changed and which of it is not noise',
    'результат `indexgap cite --send`: процитированные страницы идут в воронку и в разбивку по разделам':
        'the output of `indexgap cite --send`: cited pages join the funnel and the gaps by section',
    'сравнить --baseline с готовым замером, ничего не отправляя':
        'compare --baseline with an existing measurement, sending nothing',
    '\nС прошлого прогона ({a0}):':
        '\nSince the previous run ({a0}):',
    '  ! {a0}: {a1} адрес(ов) не принадлежат оператору — {a2} запрос(ов) исключены как подделка':
        '  ! {a0}: {a1} address(es) do not belong to the operator — {a2} request(s) dropped as spoofed',
    '  ! боты пропали из логов: {a0} — проверь robots.txt и защиту CDN':
        '  ! bots gone from the logs: {a0} — check robots.txt and the CDN protection',
    '  ! прогоны для разных сайтов — сравнение почти ничего не значит':
        '  ! the runs are for different sites — the comparison means little',
    '  {a0:<24} потеряно было {a1}, стало {a2} ({a3:+d})':
        '  {a0:<24} lost was {a1}, now {a2} ({a3:+d})',
    '  {a0:<30} {a1:>6} → {a2:<6} ({a3:+d})':
        '  {a0:<30} {a1:>6} → {a2:<6} ({a3:+d})',
    '  {a0}: не проверено {a1} адрес(ов) — оператор не публикует диапазоны':
        '  {a0}: {a1} address(es) not checked — the operator publishes no ranges',
    '  боты появились в логах: {a0}':
        '  bots new in the logs: {a0}',
    '  ничего не изменилось':
        '  nothing changed',
    '  ✓ {a0}: все {a1} адрес(ов) подтверждены':
        '  ✓ {a0}: all {a1} address(es) confirmed',
    '  ✓ вернулись в индекс: {a0}, в sitemap: {a1}':
        '  ✓ back in the index: {a0}, in the sitemap: {a1}',
    '  ✓ разрыв закрыт: {a0}':
        '  ✓ gap closed: {a0}',
    'Выпали из sitemap ({a0}):':
        'Dropped out of the sitemap ({a0}):',
    'Выпали из индекса ({a0}):':
        'Dropped out of the index ({a0}):',
    'Новые разрывы ИИ-поиска по разделам: {a0}':
        'New AI-search gaps by section: {a0}',
    'Новые разрывы по разделам: {a0}':
        'New gaps by section: {a0}',
    'проверить адреса ботов из --logs по опубликованным диапазонам и DNS и исключить поддельных. Ходит в сеть':
        'check the bot addresses from --logs against published ranges and DNS and drop spoofed ones. Uses the network',
    'прошлый JSON doctor: что выпало и что вернулось с того прогона, какие разделы стали разрывом':
        'a previous doctor JSON: what dropped out and came back since that run, which sections became gaps',
    'История: {a0} — график {a1}':
        'History: {a0} — chart {a1}',
    'папка истории: прогон сохраняется туда, сравнивается с прошлым из неё, а рядом рисуется trend.html':
        'a history folder: the run is saved there, compared with the previous one in it, and trend.html is drawn beside it',
    "в датасете {a0} нет ни одной строки — числа страниц не сверялись":
        "the dataset {a0} has no rows — the numbers on the pages were not checked",
    '  находок базы, принятых с тех пор через ignore: {a0} — они на сайте и в «исчезло» не входят':
        '  baseline findings accepted since then through ignore: {a0} — they are still on the site and are not counted as gone',
    '  ! база снята со сверкой фактов по датасету, этот прогон — без неё: {a0} находок сверки не проверены и в «исчезло» не входят, а новые числа не сверялись. Передай тот же --dataset':
        '  ! the baseline was made with fact-checking against a dataset, this run without it: {a0} fact findings were not checked and are not counted as gone, and new numbers were not checked. Pass the same --dataset',
    '  ! база искала дубли методом «{a0}», этот прогон — «{a1}» (порог exact_below): из исчезнувших {a2} — находки о дублях, их сравнение приблизительно. Для точной сверки задай тот же метод через checks.exact_below':
        '  ! the baseline searched for duplicates with “{a0}”, this run with “{a1}” (the exact_below threshold): {a2} of the gone findings are about duplicates, and that comparison is approximate. For an exact comparison set the same method with checks.exact_below',
    '  ! база снята со сверкой фактов по датасету, а в этом прогоне её выключил --no-content: {a0} находок сверки не проверены и в «исчезло» не входят, а новые числа не сверялись. Запусти без --no-content':
        '  ! the baseline was made with fact-checking against a dataset, and in this run --no-content turned it off: {a0} fact findings were not checked and are not counted as gone, and new numbers were not checked. Run without --no-content',
    '  ! база снята со сверкой фактов по датасету, а профиль «{a1}» фактов не сверяет: {a0} находок сверки не проверены и в «исчезло» не входят':
        '  ! the baseline was made with fact-checking against a dataset, and the "{a1}" profile does not check facts: {a0} fact findings were not checked and are not counted as gone',
    '  находок базы из проверок, выключенных в этом прогоне: {a0} — их не искали, и в «исчезло» они не входят':
        '  baseline findings from checks turned off in this run: {a0} — they were not looked for and are not counted as gone',
    '{a0}: находка базовой линии записана не так, как её пишет `indexgap check`: {a1}':
        '{a0}: a baseline finding is not written the way `indexgap check` writes it: {a1}',
    '  ! индекс в прогонах взят из разных источников ({a0} → {a1}) — шаг индекса и разделы не сравниваются':
        '  ! the runs took the index from different sources ({a0} → {a1}) — the index step and the sections are not compared',
    '  ✓ разрыв ИИ-поиска закрыт: {a0}':
        '  ✓ AI-search gap closed: {a0}',
    'индекс':
        'index',
    '  ! данные для шага «{a0}» есть только в одном из прогонов — этот шаг и разделы не сравниваются':
        '  ! only one of the runs has data for the "{a0}" step — that step and the sections are not compared',
    '\nЦитируется страница другого хоста ({a0}) — к этой сборке она не относится:':
        '\nCited pages on another host ({a0}) — they are not part of this build:',
    "noindex сверен с sitemap.xml сборки: {a0} закрытых страниц в нём нет — это решение, а не ошибка, и они понижены до сведений. Остальная сверка с sitemap идёт только с --sitemap":
        "noindex was checked against the build's sitemap.xml: {a0} closed pages are not listed in it — that is a decision, not a mistake, and they are lowered to info. Everything else is checked against the sitemap only with --sitemap",
    "в sitemap стоят заглушки-редиректы ({a0}): {a1}. Поисковик отметит их как страницы с переадресацией — в sitemap нужен адрес, куда они ведут.":
        "the sitemap lists redirect stubs ({a0}): {a1}. Search engines will report them as pages with redirect — the sitemap needs the address they lead to.",
    " и ещё {a0}": " and {a0} more",
    'sitemap прочитан не целиком: {a0}. Шаг «в sitemap» и список «нет в sitemap» неполные':
        'the sitemap was not read in full: {a0}. The “in the sitemap” step and the “missing from the sitemap” list are incomplete',
    '  ! {a0} адрес(ов) в sitemap взяты из canonical в форме, которой раскладка файлов не отдаёт (check: canonical-form) — хостинг ответит редиректом или 404: {a1}. Поправь canonical':
        '  ! {a0} sitemap address(es) come from a canonical in a form the file layout does not serve (check: canonical-form) — the host will answer with a redirect or a 404: {a1}. Fix the canonical',
    '--public-prefix — путь на сайте ({a0}), а не адрес: шарды лежат на том же хосте, что и --site. Например: --public-prefix sitemaps':
        '--public-prefix is a path on the site ({a0}), not an address: the shards live on the same host as --site. For example: --public-prefix sitemaps',
    '  ! в sitemap {a0} адрес(ов), в прошлый раз было {a1}: больше половины выпало разом. Проверь noindex и canonical в шаблонах и X-Robots-Tag хостинга — чаще всего так выглядит правило, закрывшее целый раздел':
        '  ! the sitemap has {a0} address(es), last time it had {a1}: more than half dropped out at once. Check noindex and canonical in the templates and the host’s X-Robots-Tag — this is usually a rule that closed a whole section',
    '{a0} адрес(ов) в sitemap — не на {a1}, а на другой схеме или хосте ({a2}): каждый из них отвечает редиректом, и Search Console отметит их как «страница с переадресацией». В sitemap нужны адреса как в --site':
        '{a0} sitemap address(es) are not on {a1} but on another scheme or host ({a2}): each of them answers with a redirect, and Search Console will report them as “page with redirect”. The sitemap needs addresses as in --site',
    '  ! {a0} адрес(ов) в sitemap перехватывает правило хостинга (redirects в vercel.json, `301!`/`404!` в _redirects) раньше файла — поисковик получит редирект или ошибку, а не страницу: {a1}':
        '  ! {a0} sitemap address(es) are caught by a host rule (redirects in vercel.json, `301!`/`404!` in _redirects) before the file — the search engine gets a redirect or an error, not the page: {a1}',
    '  ! {a0} объявляет другой sitemap ({a1}), а записан {a2} — поисковик будет читать объявленный. Пропиши в robots.txt `Sitemap: {a2}`':
        '  ! {a0} declares a different sitemap ({a1}), but {a2} was written — search engines will read the declared one. Add `Sitemap: {a2}` to robots.txt',
    '  ! источники индекса другие (добавлены: {a0}; убраны: {a1}) — шаг индекса и разделы не сравниваются':
        '  ! the index sources are different (added: {a0}; removed: {a1}) — the index step and the sections are not compared',
    '--min-filled — доля заполненных колонок, от 0 до 1 (например 0.5), а не {a0}':
        '--min-filled is the share of filled columns, from 0 to 1 (for example 0.5), not {a0}',
    '--min-words не может быть отрицательным':
        '--min-words cannot be negative',
    'сколько слов требовать в брифе каждой заготовки':
        'how many words the brief of each stub asks for',
    '--runs — число прогонов на вопрос, не меньше 1':
        '--runs is the number of runs per question, at least 1',
    '--limit — сколько вопросов взять из семантики, не меньше 1':
        '--limit is how many questions to take from the keyword set, at least 1',
    '--history {a0} — это файл, а нужна папка истории.':
        '--history {a0} is a file, but a history folder is needed.',
    '--out пустой: укажи имя файла отчёта, например indexgap-check.html':
        '--out is empty: give the report a file name, for example indexgap-check.html',
    '  ! база снята с проверками, выключенными в этом прогоне ({a0}): {a1} находок базы не проверены и в «исчезло» не входят':
        '  ! the baseline was taken with checks that are off in this run ({a0}): {a1} baseline findings were not checked and are not counted as gone',
    # 1.31: doctor --probe-bots
    "открыть главную как браузер и как каждый бот с документированным User-Agent (indexgap/data/bots.json: OpenAI, Anthropic, Perplexity, Mistral, Meta, Googlebot, bingbot, Baiduspider) и сравнить ответы: отказ только боту — находка bot-blocked-cdn. Ходит в сеть":
        "open the home page as a browser and as every bot with a documented User-Agent "
        "(indexgap/data/bots.json: OpenAI, Anthropic, Perplexity, Mistral, Meta, Googlebot, "
        "bingbot, Baiduspider) and compare the responses: a refusal to the bot alone is the "
        "bot-blocked-cdn finding. Uses the network",
    "--probe-bots открывает главную сайта — нужен --site с полным адресом, например --site https://example.com":
        "--probe-bots opens the site's home page, so it needs --site with a full address, for example --site https://example.com",
    "\nГлавная по User-Agent ({a0}):": "\nThe home page by User-Agent ({a0}):",
    " проверка браузера": " browser check",
    "Кто что увидит:": "Who will see what:",
    '\nrobots.txt на сайте ({a0}):':
        '\nrobots.txt on the site ({a0}):',
    '--probe-robots читает robots.txt сайта — нужен --site с полным адресом, например --site https://example.com':
        "--probe-robots reads the site's robots.txt — it needs --site with a full address, e.g. --site https://example.com",
    'нет ответа: {a0}':
        'no answer: {a0}',
    'Сайт отдаёт Cloudflare ({a0}).':
        'The site is served by Cloudflare ({a0}).',
    'robots.txt на сайте ответил {a0} — поисковики читают такой ответ иначе, чем файл':
        'robots.txt on the site answered {a0} — search engines read such an answer differently from a file',
    'В robots.txt на сайте есть блок «BEGIN Cloudflare Managed content»: Cloudflare ставит его перед файлом сайта (управляемый robots.txt, Bot Preference Sync). В сборке этих строк нет — правятся они в настройках Cloudflare, а не в проекте':
        'The live robots.txt has a "BEGIN Cloudflare Managed content" block: Cloudflare puts it in front of the site\'s own file (managed robots.txt, Bot Preference Sync). The build does not have these lines — they are changed in the Cloudflare settings, not in the project',
    'robots.txt на сайте отличается от robots.txt сборки: строк добавлено {a0}, пропало {a1}':
        "robots.txt on the site differs from the build's robots.txt: {a0} lines added, {a1} gone",
    '  период лога: {a0} — {a1} (UTC)':
        '  log period: {a0} — {a1} (UTC)',
    'прочитать robots.txt сайта по сети и сравнить с robots.txt сборки: что дописал CDN (управляемый robots.txt Cloudflare, строки Content-Signal). Ходит в сеть':
        "read the site's robots.txt over the network and compare it with the build's robots.txt: what the CDN added (Cloudflare managed robots.txt, Content-Signal lines). Uses the network",
    'robots.txt на сайте совпадает с robots.txt сборки':
        "robots.txt on the site matches the build's robots.txt",
    '    … ещё {a0} — все в JSON':
        '    … {a0} more — all in the JSON',
    "{a0}… и ещё {a1}": "{a0}… and {a1} more",
    # 2.4: словарь флагов — --online и --market.
    "включить все чтения из сети этой команды: {a0}. Во внешние сервисы ничего не пишет — "
    "для этого только --send":
        "turn on every network read of this command: {a0}. Writes nothing to outside "
        "services — only --send does that",
    "рынки: коды стран или группы (ARAB, GCC) через запятую, можно повторять; по умолчанию — "
    "\"markets\" из indexgap.json":
        "markets: country codes or groups (ARAB, GCC), comma-separated, may be repeated; "
        "by default \"markets\" from indexgap.json",
}
