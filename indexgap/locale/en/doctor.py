# -*- coding: utf-8 -*-
"""doctor, aeo — English."""

MESSAGES = {
    "{a0}: таблицы внутри архива вместе больше {a1} МБ — читать не стал":
        "{a0}: the tables inside the archive add up to more than {a1} MB — not read",
    "Disallow: / для всех агентов, кроме {a0} — остальные поисковики и ИИ-поиск сайт не видят":
        "Disallow: / for every agent except {a0} — other search engines and AI "
        "search cannot see the site",
    "ни один из {a0} адресов sitemap не совпал с адресами сайта: в sitemap записан хост {a1}. Страницы на месте — в sitemap не тот адрес сайта (частая причина — он собран с адресом dev-сервера или превью).":
        "none of the {a0} sitemap addresses matched the site's addresses: the "
        "sitemap is written for the host {a1}. The pages are there — the sitemap "
        "carries the wrong site address (often it was built with a dev-server or "
        "preview address).",
    "Открыты для индексации, а в sitemap их нет ({a0}):":
        "Open to indexing but missing from the sitemap ({a0}):",
    "Закрыты от индексации, а в sitemap стоят ({a0}) — sitemap просит обойти то, что запрещено индексировать:":
        "Closed to indexing but listed in the sitemap ({a0}) — the sitemap asks "
        "for a crawl of what must not be indexed:",
    "В sitemap есть, а среди страниц сайта нет ({a0}):":
        "In the sitemap but not among the site's pages ({a0}):",
    "         … и ещё {a0}": "         … and {a0} more",
    " — возможно, имелось в виду «{a0}»": " — perhaps “{a0}” was meant",
    "{a0}: метка «{a1}» мне не знакома, файл засчитан как список адресов":
        "{a0}: the label “{a1}” is not one I know, the file was counted as a plain "
        "list of addresses",
    "таблица не читается ({a0})": "the table cannot be read ({a0})",
    "Amazon не будет использовать страницу":
        "Amazon will not use the page",
    "ByteDance не будет использовать страницу":
        "ByteDance will not use the page",
    "Claude не сможет открыть страницу по прямой просьбе пользователя":
        "Claude will not be able to open the page when a user asks it to",
    "Common Crawl не возьмёт страницу в свой набор (им пользуются многие модели)":
        "Common Crawl will not take the page into its corpus (many models draw on it)",
    "Meta не будет использовать страницу для обучения":
        "Meta will not use the page for training",
    "Perplexity не сможет открыть страницу по прямой просьбе пользователя":
        "Perplexity will not be able to open the page when a user asks it to",
    "{a0}: {a1} адрес(ов) поисковик сам называет не проиндексированными ({a2}) — проиндексированными они не засчитаны":
        "{a0}: the search engine itself reports {a1} address(es) as not indexed "
        "({a2}) — they are not counted as indexed",
    "Не отклонено поисковиком": "Not rejected by the engine",
    "поисковик сам назвал страницу не проиндексированной":
        "the search engine itself reports the page as not indexed",
    "в выгрузке ({a0}) только страницы, которые поисковик отказался индексировать: они потеряны на шаге индекса. Про остальные {a1} стр. выгрузка ничего не говорит, и потерянными они не считаются":
        "the export ({a0}) lists only pages the search engine declined to index: "
        "they are lost at the index step. The export says nothing about the other "
        "{a1} page(s), so they are not counted as lost",
    "{a0}: помечен как «{a1}», но по столбцам это {a2} — прочитан как {a2}":
        "{a0}: labelled “{a1}”, but its columns say {a2} — read as {a2}",
    "статус не указан": "no status given",
    "{a0} — не обычный файл":
        "{a0} is not a regular file",
    "{a0}: «{a1}» внутри архива больше {a2} МБ — читать не стал":
        "{a0}: “{a1}” inside the archive is over {a2} MB — not read",
    "{a0}: больше {a1} МБ — читать не стал":
        "{a0}: over {a1} MB — not read",
    "{a0}: дочерний sitemap на другом хосте не читается — если он ваш, передайте его отдельным --sitemap":
        "{a0}: a child sitemap on another host is not followed — if it is yours, "
        "pass it as a separate --sitemap",
    "{a0}: дочерний адрес не http(s), не читается":
        "{a0}: the child address is not http(s) and is not read",
    "{a0}: дочерний файл не найден рядом с индексом":
        "{a0}: the child file was not found next to the index",
    "{a0}: дочерний файл не найден рядом с индексом, а в сеть индекс с диска не ведёт — передайте его отдельным --sitemap":
        "{a0}: the child file was not found next to the index, and an index "
        "read from disk does not lead to the network — pass it as a separate --sitemap",
    "{a0}: индекс не дал ни одного адреса":
        "{a0}: the index produced no addresses",
    "{a0}: индекс ссылается сам на себя":
        "{a0}: the index refers to itself",
    "больше {a0} sitemap-файлов за один прогон — остальные не читались":
        "more than {a0} sitemap files in one run — the rest were not read",
    "в XML объявлен DOCTYPE — такой файл не читается: ни sitemap, ни выгрузке он не нужен":
        "the XML declares a DOCTYPE — such a file is not read: neither a sitemap "
        "nor an export needs one",
    "не удалось распаковать gzip ({a0})":
        "could not unpack gzip ({a0})",
    "после распаковки больше {a0} МБ — читать не стал":
        "over {a0} MB once unpacked — not read",
    "это не похоже на XML ({a0})":
        "this does not look like XML ({a0})",
    # ── doctor ────────────────────────────────────────────────────────────────
    "\n    В файле только относительные пути — передай --site.":
        "\n    The file holds only relative paths — pass --site.",
    "\n    Нужен экспорт, где есть столбец с адресами (в Search Console — «Страницы», не «Запросы»).":
        "\n    An export with a column of addresses is needed (in Search Console "
        "that is “Pages”, not “Queries”).",
    "  из них в {a0}{a1}": "  of those in {a0}{a1}",
    "noindex, canonical на другую страницу или Disallow в robots.txt":
        "noindex, a canonical pointing elsewhere, or Disallow in robots.txt",
    "две выгрузки цитирований помечены как «{a0}» — цитирования сложены; если периоды пересекаются, числа завышены":
        "two citation exports are labelled \"{a0}\" — their citations are added up; if the periods overlap, the numbers are inflated",
    "noindex или canonical на другую страницу":
        "noindex, or a canonical pointing elsewhere",
    "{a0} не читается: {a1}": "{a0} cannot be read: {a1}",
    "{a0} отдал {a1}": "{a0} returned {a1}",
    "{a0}: {a1} адресов были относительными путями — достроены до {a2}/…":
        "{a0}: {a1} addresses were relative paths — completed against {a2}/…",
    "{a0}: {a1} строк содержат пути вида /guide/… без домена, а --site не задан — они пропущены. Передай --site, чтобы их учесть.":
        "{a0}: {a1} rows hold paths like /guide/… with no domain and --site was not "
        "given, so they were skipped. Pass --site to count them.",
    "{a0}: в файле нет ни одного <loc>": "{a0}: the file has no <loc> at all",
    "{a0}: колонка «{a1}» нашлась, но ни одного адреса в ней нет.":
        "{a0}: the “{a1}” column was found, but it holds no addresses.",
    "{a0}: не нашёл колонку с адресами страниц.\n    Заголовки файла: ":
        "{a0}: could not find a column of page addresses.\n    File headers: ",
"{a0}: не удалось уверенно определить источник, файл засчитан как «{a1}» ({a2}). Если это не так, укажи явно: --indexed google={a3} или --indexed ahrefs={a4}":
        "{a0}: could not identify the source with confidence, the file was counted "
        "as “{a1}” ({a2}). If that is wrong, say so explicitly: --indexed "
        "google={a3} or --indexed ahrefs={a4}",
    "{a0}: файл пустой.": "{a0}: the file is empty.",
"В sitemap": "In the sitemap",
    "Пригодно к индексации": "Indexable",
    "Сгенерировано": "Generated",
    "Хотя бы в одном индексе": "In at least one index",
    "без title": "no title",
    "в шаг засчитаны источники, которые индексом не являются ({a0}). Реальную индексацию показывают строки панелей: {a1}.":
        "this step counts sources that are not an index ({a0}). Real indexation is "
        "shown by the panel rows: {a1}.",
    "везде": "everywhere",
    "во всех подключённых индексах — здесь вопросов нет":
        "in every index you connected — nothing to ask here",
    "глубже допустимого клика": "deeper than the click budget",
    "две выгрузки помечены как «{a0}» — они объединены; если это разные источники, задай метки явно":
        "two exports are labelled “{a0}” — they were merged; if these are different "
        "sources, label them explicitly",
    "наполнить фактами из строки данных или объединить с близкими страницами — закрывать их от индекса не нужно":
        "fill them with facts from their data row, or merge them with close pages — "
        "there is no need to close them to indexing",
    "добавить ссылки на них с хабовых страниц раздела":
        "link to them from the section's hub pages",
    "другие поисковики страницу приняли, значит она доступна и валидна. Причина на стороне {a0}: оценка качества или более медленная индексация — техническими правками это обычно не лечится":
        "the other engines accepted the page, so it is reachable and valid. The "
        "reason sits with {a0}: a quality judgement or slower indexing — technical "
        "fixes rarely help with that",
    "есть в других источниках, но не в {a0}":
        "present in other sources, absent from {a0}",
    "заполнить title — без него страница почти не имеет шансов":
        "fill in the title — without one the page has almost no chance",
    "источник знает про URL, но страницы в нём нет":
        "the source knows the URL, but the page is not in it",
    "нет только в {a0}": "missing only from {a0}",
    "ни один из {a0} адресов выгрузки не совпал с адресами сайта. Скорее всего, это экспорт другого проекта или другой домен (проверь --site). Раздел индексации ниже смысла не имеет.":
        "not one of the {a0} addresses in the export matched the site's addresses. "
        "Most likely this is an export from another project or another domain "
        "(check --site). The indexation section below is meaningless.",
    "ни один поисковик не добавил в индекс — это техническая проблема, ищите причину в разделе ниже":
        "no engine added them to its index — that is a technical problem, look for "
        "the cause in the section below",
    "нигде": "nowhere",
    "панели вебмастера среди выгрузок нет, поэтому строгого ответа «в индексе или нет» здесь не будет: ":
        "there is no webmaster panel among the exports, so there will be no strict "
        "“indexed or not” answer here: ",
    "панели вебмастера среди выгрузок нет. Воронка построена на том, что есть, но подпись шага это учитывает: ":
        "there is no webmaster panel among the exports. The funnel is built on what "
        "there is, and the step label says so: ",
    "переписать под разные интенты или оставить одну, а с остальных поставить canonical на неё — связывать их ссылками между собой нельзя":
        "rewrite them for different intents, or keep one and point the others' "
        "canonical at it — linking them to each other is not the fix",
    "поднять выше в структуре": "move them up in the structure",
    "почти-дубли других страниц": "near-duplicates of other pages",
    "причина не установлена локально": "no cause could be established locally",
    "проверить в Search Console статус конкретных URL и время с публикации":
        "check the status of specific URLs in Search Console, and how long ago they "
        "were published",
    "сироты и недостижимые от главной":
        "orphaned, or unreachable from the home page",
    "слишком глубокая вложенность sitemap-индексов":
        "sitemap indexes nested too deeply",
    "страница есть на диске, но в sitemap не попала":
        "the page is on disk but never made it into the sitemap",
    "тонкие страницы": "thin pages",
    "файл {a0} не найден": "file {a0} not found",

    # ── aeo ───────────────────────────────────────────────────────────────────
    "Anthropic не будет использовать страницу":
        "Anthropic will not use the page",
    "Apple Intelligence не будет использовать страницу":
        "Apple Intelligence will not use the page",
    "Bing не проиндексирует страницу — а вместе с ним Copilot":
        "Bing will not index the page — and Copilot goes with it",
    "Mistral не будет использовать страницу для обучения":
        "Mistral will not use the page for training",
    "Mistral не покажет страницу в ответах с поиском":
        "Mistral will not show the page in answers that use search",
    "ChatGPT не покажет страницу в ответах своего поиска":
        "ChatGPT will not show the page in its search answers",
    "ChatGPT не сможет открыть страницу по прямой просьбе пользователя":
        "ChatGPT will not be able to open the page when a user asks it to",
    "Claude не покажет страницу в ответах с поиском":
        "Claude will not show the page in answers that use search",
    "Disallow: / для всех агентов — сайт закрыт от всех поисковиков целиком":
        "Disallow: / for every agent — the whole site is closed to every search engine",
    "Gemini не будет использовать страницу ни для обучения, ни для ответов с опорой на "
    "источники (приложения Gemini, grounding в Gemini API и Vertex AI); на Google Поиск и "
    "AI Overviews не влияет":
        "Gemini will use the page neither for training nor for grounded answers (the Gemini "
        "apps, grounding in the Gemini API and Vertex AI); Google Search and AI Overviews are "
        "not affected",
    "страница цен, а в исходном HTML нет ни одной цены — краулеры ИИ-поиска не исполняют "
    "JavaScript и не читают картинки и возьмут цены со сторонних сайтов. Если цен на сайте "
    "нет намеренно (по запросу), прими находку через ignore":
        "a pricing page with no price anywhere in its raw HTML — AI-search crawlers do not "
        "run JavaScript or read images, so they will take prices from third-party sites. If "
        "the site deliberately shows no prices (on request), accept the finding with ignore",
    "Алиса AI (ассистент Яндекса) не будет брать материалы страницы в свои ответы; на поиск "
    "Яндекса не влияет":
        "Alice AI (Yandex's assistant) will not use the page's material in its answers; Yandex "
        "Search is not affected",
    "OpenAI не будет использовать страницу для обучения (на показ в поиске это не влияет)":
        "OpenAI will not use the page for training (this does not affect appearing "
        "in search)",
    "Perplexity не проиндексирует страницу": "Perplexity will not index the page",
    "robots.txt не найден — это не ошибка, но и не контроль: передай путь через --robots, чтобы проверить":
        "robots.txt was not found — not an error, but not a check either: pass its "
        "path with --robots to have it checked",
    "robots.txt не пускает поисковик на страницу (правило «Disallow: {a0}») — текст он не прочитает, ссылки и sitemap ведут сюда зря":
        "robots.txt does not let the search engine into the page (rule “Disallow: {a0}”) — "
        "it will not read the text; the links and the sitemap lead here for nothing",
    "не во всех": "not in all",
    "приняты одними поисковиками и не приняты несколькими другими — страница доступна, а решения поисковиков расходятся":
        "accepted by some engines and not by several others — the page is reachable, "
        "the engines' decisions differ",
    "в JSON-LD {a0}, а на странице таких чисел нет — разметка должна повторять видимое, иначе это риск ручных санкций":
        "the JSON-LD says {a0}, and the page shows no such numbers — markup has to repeat "
        "what is visible, otherwise it risks a manual action",
    "в микроданных {a0}, а на странице таких чисел нет — разметка должна повторять видимое, иначе это риск ручных санкций":
        "the microdata says {a0}, and the page shows no such numbers — markup has to repeat "
        "what is visible, otherwise it risks a manual action",
    "robots.txt не прочитан: {a0}": "robots.txt was not read: {a0}",
    "{a0} абзац(ев) длиннее {a1} символов — такой блок трудно процитировать целиком":
        "{a0} paragraph(s) longer than {a1} characters — a block like that is hard "
        "to quote whole",
    "{a0} вопрос(ов) из FAQPage нет в видимом тексте — разметка, не совпадающая со страницей, это риск ручных санкций":
        "{a0} question(s) from FAQPage are missing from the visible text — markup "
        "that does not match the page risks a manual action",
    "{a0} закрыт: {a1}": "{a0} is blocked: {a1}",
    "{a0} изображени(й) без alt": "{a0} image(s) without alt text",
    "{a0} — это каталог, а нужен файл": "{a0} is a directory — a file is needed",
    "Проверено то, что не мешает машине взять ответ со страницы. Попадание в ответы ИИ-поиска определяется в основном вне сайта: упоминания и позиция в обычной выдаче. Пакет на это не влияет.":
        "What was checked is whether anything stops a machine from taking an answer "
        "off the page. Getting cited in AI search is decided mostly off-site: "
        "mentions elsewhere and your position in the classic results. This package "
        "does not affect that.",
    "блок JSON-LD не парсится ({a0}) — для поисковика его просто нет":
        "the JSON-LD block does not parse ({a0}) — for a search engine it simply "
        "is not there",
    "в robots.txt не указан Sitemap — строка `Sitemap: https://…/sitemap.xml` стоит копейки":
        "robots.txt names no Sitemap — the line `Sitemap: https://…/sitemap.xml` "
        "costs nothing",
    "в блоке JSON-LD нет @type": "the JSON-LD block has no @type",
    "{a0} — не число JSON": "{a0} is not a JSON number",
    "в тексте нет ни списков, ни таблиц — структурные элементы повышают шанс попасть в ответ":
        "the text has neither lists nor tables — structural elements raise the "
        "chance of being used in an answer",
    "вопросов среди подзаголовков {a0} из {a1} — формат «вопрос → ответ» цитируется заметно чаще":
        "{a0} of {a1} subheadings are questions — the “question → answer” shape is "
        "quoted noticeably more often",
    "не нашёл ни одного абзаца — цитировать нечего":
        "no paragraph found — there is nothing to quote",
    "не указан автор или организация — сигнал E-E-A-T":
        "no author or organisation is given — an E-E-A-T signal",
    "нет машиночитаемой даты публикации или обновления":
        "no machine-readable published or updated date",
    "первый абзац {a0} символов — для цитирования лучше уложить ответ в {a1}":
        "the first paragraph is {a0} characters — to be quoted, an answer is better "
        "kept within {a1}",
    "первый абзац короче {a0} символов — на самостоятельный ответ не тянет":
        "the first paragraph is shorter than {a0} characters — not enough to stand "
        "as an answer",
    "первый абзац начинается с разгона «{a0}…» — ИИ-поиск цитирует ответ, а не вступление":
        "the first paragraph opens with a run-up, “{a0}…” — AI search quotes the "
        "answer, not the introduction",
    "файла {a0} нет": "there is no file {a0}",

    # ── цитирование в ИИ-ответах (Bing AI Performance) ─────────────────
    "{a0}: ни одной строки с адресом и числом цитирований.":
        "{a0}: not a single row with an address and a citation count.",
    "{a0}: нужны столбцы с адресом и с числом цитирований. Заголовки файла: {a1}":
        "{a0}: an address column and a citation-count column are needed. File "
        "headers: {a1}",
    "{a0}: это выгрузка запросов (Grounding Queries) — адресов страниц в ней нет. В Bing Webmaster Tools → AI Performance переключись на вкладку Pages и выгрузи её.":
        "{a0}: this is the queries export (Grounding Queries) — it holds no "
        "page addresses. In Bing Webmaster Tools → AI Performance, switch to "
        "the Pages tab and export that.",
    "Цитируется: {a0}":
        "Cited: {a0}",

    # ── отчёт о показах — не индекс ─────────────────────────────────────
    "С показами в поиске":
        "With impressions in search",
    "для новых страниц и молодого сайта это обычно. Индексацию показывает Search Console → Индексирование → Страницы, а не эта выгрузка":
        "usual for new pages and a young site. Indexing is shown in Search Console → Indexing → Pages, not in this export",
    "показов за период не было — страница в индексе без показов в эту выгрузку не попадает":
        "no impressions in the period — an indexed page with no impressions does not appear in this export",
    "показов за период нет, других причин локально не видно":
        "no impressions in the period, and no other cause visible locally",
    "  из них с показами в {a0}":
        "  of those with impressions in {a0}",
    "показов в {a0} за период не было — страница в индексе без показов в эту выгрузку не попадает":
        "no impressions in {a0} in the period — an indexed page with no impressions "
        "does not appear in this export",
    "{a0} — отчёт о показах, а не список индекса: страница без показов в нём не значит «нет в индексе», поэтому в сравнение поисковиков он не входит":
        "{a0} is an impressions report, not an index list: a page without impressions "
        "in it does not mean “not indexed”, so it is left out of the engine comparison",
    # ── у первой страницы выдачи ────────────────────────────────────────
    "{a0}: столбец показов есть, а столбца позиции я не узнал — страницы у первой страницы выдачи по этому файлу не искались. Заголовки файла: {a1}":
        "{a0}: there is an impressions column but no position column I recognise — "
        "pages close to page one were not looked for in this file. File headers: {a1}",
    "{a0}: ровно {a1} адресов — это потолок выгрузки из интерфейса Search Console, а не размер индекса. Всё, что не влезло, воронка посчитает «не в индексе»; полный список дают API или массовая выгрузка в BigQuery":
        "{a0}: exactly {a1} URLs — that is the cap of a Search Console UI export, "
        "not the size of the index. Whatever did not fit will count as \"not "
        "indexed\" in the funnel; the API or the BigQuery bulk export gives the "
        "full list",
    'ChatGPT API (замер indexgap cite)':
        'ChatGPT API (indexgap cite measurement)',
    'Gemini API (замер indexgap cite)':
        'Gemini API (indexgap cite measurement)',
    'Grok (замер indexgap cite)':
        'Grok (indexgap cite measurement)',
    'Perplexity (замер indexgap cite)':
        'Perplexity (indexgap cite measurement)',
    '{a0} — каталог; нужен файл лога (можно .gz).':
        '{a0} is a directory; a log file is needed (.gz is fine).',
    "{a0}: {a1} из {a2} запросов получили 401/403. Похоже, его отсекает защита CDN или WAF, а не robots.txt (у Cloudflare — политики AI Crawler and Agent access и AI Crawl Control) — страницы для этого ИИ-поиска закрыты, хотя robots.txt их разрешает":
        "{a0}: {a1} of {a2} requests got 401/403. It looks like CDN or WAF protection is cutting it off, not robots.txt (on Cloudflare: the AI Crawler and Agent access policies and AI Crawl Control) — the pages are closed to this AI search even though robots.txt allows them",
    'В логах ({a0} строк) нет ни одного известного бота. Либо это не access-лог (нужен формат combined nginx/Apache или JSON-строки), либо User-Agent в нём не пишется.':
        'The logs ({a0} lines) contain no known bot. Either this is not an access log (the combined nginx/Apache format or JSON lines is needed), or it does not record the User-Agent.',
    'ИИ по запросу человека':
        "AI on a person's request",
    'ИИ-поиск':
        'AI search',
    'Лог {a0} не найден.':
        'Log {a0} not found.',
    'в логах нет ни одного бота ИИ-поиска (OAI-SearchBot, Claude-SearchBot, PerplexityBot) и ни одного визита по запросу человека. Для ИИ-ответов сайт пока невидим — проверь robots.txt и защиту CDN':
        "the logs show no AI search bot (OAI-SearchBot, Claude-SearchBot, PerplexityBot) and no visit on a person's request. The site is invisible to AI answers for now — check robots.txt and the CDN protection",
    'обучение моделей':
        'model training',
    'поисковик':
        'search engine',
    'все {a0} изображени(й) с пустым alt="" — так помечают украшения; если среди них есть фото по теме страницы, им нужен alt':
        'all {a0} image(s) have an empty alt="" — that marks decoration; if any of them is a photo about the page\'s subject, it needs an alt',
    'страница на lang=«{a0}», а alt изображений написан другим письмом ({a1}): похоже, шаблон alt не переведён':
        'the page is lang="{a0}", but its image alts are in another script ({a1}): the alt template looks untranslated',
    'страница на lang=«{a0}», а alt изображений написан на другом языке ({a1}): похоже, шаблон alt не переведён':
        'the page is lang="{a0}", but its image alts are in another language ({a1}): the alt template looks untranslated',
    'у {a0} из {a1} изображений alt ничего не говорит: {a2} — это заглушка или имя файла, а не описание':
        '{a0} of {a1} image alts say nothing: {a2} — a placeholder or a file name, not a description',
    '{a0}: не JSON прогона doctor ({a1})':
        '{a0}: not a doctor run JSON ({a1})',
    '{a0}: это не данные `indexgap doctor` — нет поля funnel':
        '{a0}: this is not `indexgap doctor` output — there is no funnel field',
    'Бот определён по User-Agent, а его может подделать кто угодно. Адреса не проверялись — это делает --verify-bots (ходит в сеть)':
        'Bots are identified by User-Agent, which anyone can fake. Addresses were not checked — --verify-bots does that (uses the network)',
    'Прошлый прогон {a0} не найден.':
        'Previous run {a0} not found.',
    'страница закрыта от индексации и убрана из sitemap — похоже на решение, а не на ошибку шаблона':
        'the page is closed from indexing and left out of the sitemap — that looks like a decision, not a template error',
    'страница объявляет lang=«{a0}», а текст написан на другом языке ({a1}) — похоже, тело страницы не переведено':
        'the page declares lang="{a0}", but its text is in another language ({a1}) — the page body looks untranslated',
    'Динамика воронки':
        'Funnel over time',
    'Каждая точка — один прогон `indexgap doctor --history`. Наведи на точку, чтобы увидеть число.':
        'Each point is one `indexgap doctor --history` run. Hover a point to see the number.',
    'Папку истории {a0} не создать: {a1}':
        'Cannot create the history folder {a0}: {a1}',
    'прогонов: {a0}':
        'runs: {a0}',
    'в переводе {a0}, а в оригинале ({a1}) {a2} — цифра разошлась при переводе или осталась старой':
        'the translation says {a0}, the original ({a1}) says {a2} — the number drifted in translation or was left from an older version',
    'в переводе цены перепутаны между позициями: {a0}, а в оригинале ({a1}) {a2}':
        'the translation pairs prices with the wrong items: {a0}, while the original ({a1}) has {a2}',
    'Disallow: / для Googlebot — Google не обходит сайт целиком':
        'Disallow: / for Googlebot: Google does not crawl any page of the site',
    'Disallow: / для {a0} — сайт закрыт от этих поисковиков':
        'Disallow: / for {a0}: the site is closed to these search engines',
    '{a0} не пускают на {a1} из {a2} открытых страниц (правило «Disallow: {a3}»): {a4}':
        '{a0} is kept off {a1} of {a2} open pages (rule “Disallow: {a3}”): {a4}',
    'в {a0} запрос(ах) ботов к страницам не нашёлся код ответа — открыл ли бот эти страницы, по логу не понять, и в шаг «открыто» они не засчитаны. Проверь, в каком поле лог пишет статус':
        '{a0} bot request(s) to pages have no response status — the log does not show whether the bot got those pages, so they are not counted as opened. Check which field the log writes the status to',
    '{a0}: корневой элемент не в пространстве имён {a1} ({a2}) — Search Console отвергает такой файл как «неверное пространство имён»':
        '{a0}: the root element is not in the {a1} namespace ({a2}) — Search Console rejects such a file as “incorrect namespace”',
    '{a0}: {a1} адресов, {a2} МБ — больше предела протокола ({a3} адресов и {a4} МБ на файл). Поисковик может отвергнуть файл целиком: разбей его на части под sitemap-индексом':
        '{a0}: {a1} addresses, {a2} MB — over the protocol limit ({a3} addresses and {a4} MB per file). A search engine may reject the whole file: split it into parts under a sitemap index',
    '{a0}: {a1} <loc> — не полные адреса ({a2}). Протокол требует адрес со схемой и хостом, поисковик такие строки пропускает — и здесь они ни с одной страницей не совпадут':
        '{a0}: {a1} <loc> values are not full addresses ({a2}). The protocol requires a scheme and a host, search engines skip such entries — and here they match none of the pages',
    '{a0}: {a1} <lastmod> — не дата W3C ({a2}): поисковик такие даты не принимает':
        '{a0}: {a1} <lastmod> values are not W3C dates ({a2}): search engines do not accept them',
    '{a0}: {a1} <lastmod> — в будущем ({a2}): поисковик таким датам не верит':
        '{a0}: {a1} <lastmod> values are in the future ({a2}): search engines do not trust them',
    "{a0}: у {a1} из {a2} адресов один и тот же <lastmod> {a3} — метка до секунды, это "
    "время сборки, а не правки. Поисковик перестаёт верить таким датам и не узнаёт по ним, "
    "что изменилось":
        "{a0}: {a1} of {a2} addresses share one <lastmod> {a3}, a timestamp down to the "
        "second — that is the build time, not an edit. Search engines stop trusting such "
        "dates and cannot tell from them what changed",
    "{a0}: у {a1} из {a2} адресов <lastmod> {a3} — день, когда записан сам sitemap: дату "
    "ставит сборка, а не правка, и поисковик перестаёт ей верить. Если сегодня правда "
    "изменились почти все страницы (правка шаблона, первая публикация), находка уйдёт сама":
        "{a0}: {a1} of {a2} addresses have <lastmod> {a3}, the day the sitemap itself was "
        "written: the build sets the date, not an edit, and search engines stop trusting it. "
        "If almost every page really changed today (a template edit, a first launch), the "
        "finding will go away on its own",
    'не объявлено':
        'not declared',
    'Лог {a0} повреждён или обрезан ({a1}) — прочитать из него ничего не удалось.':
        'Log {a0} is corrupt or truncated ({a1}) — nothing could be read from it.',
    '{a0}: {a1} из {a2} запросов получили 401/403, и robots.txt сайта тоже закрывает ему весь сайт — для этого ИИ-поиска страницы закрыты дважды':
        "{a0}: {a1} of {a2} requests got 401/403, and the site's robots.txt also closes the whole site to it — the pages are closed to this AI search twice",
    '{a0}: robots.txt сайта закрывает ему весь сайт, а по логу он открыл {a1} стр. Настоящий бот robots.txt соблюдает — похоже, User-Agent подделан (проверит --verify-bots) или на сервере другой robots.txt':
        "{a0}: the site's robots.txt closes the whole site to it, yet the log shows it opened {a1} page(s). A genuine bot obeys robots.txt — the User-Agent looks spoofed (--verify-bots checks this), or the server has a different robots.txt",
    '{a0}: robots.txt ответил ему {a1} ({a2} из {a3} запросов). Ответ 5xx на robots.txt краулеры читают как «сайт обходить нельзя»':
        '{a0}: robots.txt answered it with {a1} ({a2} of {a3} requests). Crawlers read a 5xx robots.txt as “do not crawl the site”',
    'лог {a0} обрезан или повреждён — прочитано только то, что было до места поломки':
        'log {a0} is truncated or corrupt — only the lines before the damage were read',
    '{a0}: данные прогона doctor повреждены или правлены руками — сравнивать с ними нельзя':
        '{a0}: the doctor run data is damaged or was edited by hand — it cannot be compared against',
    # 1.31: crawlers.probe_bots
    "Проверка шла с вашего адреса с подставленным User-Agent. CDN и защита от ботов (Cloudflare и другие) узнают настоящих ботов по IP, поэтому результат может ошибаться в обе стороны: поддельного бота блокируют, когда настоящий проходит, и пропускают, когда настоящего не пускают. Подтверждение — в логах CDN или файрвола; главный источник о ботах — --logs.":
        "The check ran from your own address with a substituted User-Agent. CDNs and bot protection (Cloudflare and others) recognise real bots by IP, so the result can be wrong both ways: a fake bot gets blocked while the real one passes, and gets through while the real one is refused. Confirm in the CDN or firewall logs; the primary source on bots is --logs.",
    "как у браузера": "same as the browser",
    "браузер прошёл, а этот User-Agent — нет: похоже, CDN или защита от ботов не пускают бота":
        "the browser got through and this User-Agent did not: the CDN or bot protection looks to be refusing the bot",
    "ответ не такой, как у браузера": "a different response from the browser's",
    "браузеру тоже отказано — сравнивать не с чем": "the browser was refused too, so there is nothing to compare with",
    "нет ответа": "no answer",
    'Content-Signal для User-agent: {a0} — ai-train=no: сайт запрещает обучать на нём модели. На поиск и ответы ИИ этот сигнал не влияет':
        'Content-Signal for User-agent: {a0} — ai-train=no: the site forbids training models on it. This signal does not affect search or AI answers',
    'Content-Signal use ({a0}) — расширение формата, которое Cloudflare пока испытывает: immediate — ничего не хранить, reference — индекс, цитата и ссылка, full — пересказ и воспроизведение. Соблюдают его не все краулеры':
        'Content-Signal use ({a0}) — an extension of the format Cloudflare is still testing: immediate — store nothing, reference — index, excerpt and link back, full — summarise and reproduce. Not every crawler honours it',
    'Content-Signal для User-agent: {a0} — search=no: сайт просит не строить по нему поисковый индекс и не показывать его в результатах поиска. Если запрет задуман только для ИИ, нужен search=yes и ai-train=no или ai-input=no':
        'Content-Signal for User-agent: {a0} — search=no: the site asks not to build a search index from it and not to show it in search results. If the opt-out was meant for AI only, it needs search=yes with ai-train=no or ai-input=no',
    'Content-Signal для User-agent: {a0} — ai-input=no: сайт просит не брать его материалы в ответы ИИ (RAG, grounding, ИИ-ответы поиска). Краулеры, которые соблюдают Content Signals, не возьмут страницы в ответы — для ИИ-поиска это то же, что закрыть его ботов':
        'Content-Signal for User-agent: {a0} — ai-input=no: the site asks not to use its content in AI answers (RAG, grounding, AI search answers). Crawlers that honour Content Signals will not take its pages into answers — for AI search this is the same as blocking its bots',
    'Сайт за Cloudflare, и robots.txt на сайте запрещает обучение моделей. Действие, выбранное в Cloudflare для Training, применяется и к краулерам смешанного назначения — тем, что собирают и поиск, и обучение: если там стоит Block, а не Disallow, такие краулеры получают отказ на границе, а не только строку в robots.txt. Проверь Security → Settings → AI Crawler and Agent access policies и AI Crawl Control, а в --logs — нет ли 403 у Googlebot, bingbot и Applebot.':
        'The site is behind Cloudflare, and the live robots.txt forbids model training. The action chosen in Cloudflare for Training also applies to mixed-purpose crawlers — those that collect for both search and training: if it is set to Block rather than Disallow, such crawlers are refused at the edge, not just given a robots.txt line. Check Security → Settings → AI Crawler and Agent access policies and AI Crawl Control, and in --logs whether Googlebot, bingbot and Applebot get 403.',
    # 1.33: bots.json, bot-blocked-cdn
    "проверка браузера": "browser check",
    "{a0} (индекс {a1}): браузер получил страницу, а этот бот — {a2}. Это бот обучения, на индекс и ответы сегодня он не влияет; если закрывать его не собирались — проверь правила CDN":
        "{a0} (index {a1}): the browser got the page and this bot got {a2}. It is a training "
        "bot and does not affect the index or today's answers; if you did not mean to shut "
        "it out, check the CDN rules",
    "{a0} (индекс {a1}): браузер получил страницу, а этот бот — {a2}. Похоже, его не пускает CDN или защита от ботов, хотя robots.txt тут ни при чём":
        "{a0} (index {a1}): the browser got the page and this bot got {a2}. The CDN or bot "
        "protection looks to be refusing it; robots.txt has nothing to do with it",
    'ответ тот же ещё у {a0} страниц, меняется только название: «{a1}»':
        'the same answer appears on {a0} more pages with only the name changed: “{a1}”',
}
