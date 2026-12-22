# -*- coding: utf-8 -*-
"""checks, sources, profiles — English."""

MESSAGES = {
    "{a0} страниц(ы) связаны с остальным сайтом только через hreflang: ссылок <a> на них с других языковых версий нет (так устроен переключатель языков в виде списка). Поисковик их находит, поэтому недостижимыми они не считаются; человеку без переключателя туда не попасть.":
        "{a0} page(s) are joined to the rest of the site by hreflang alone: no <a> "
        "link leads to them from other language versions (that is how a "
        "drop-down language switcher works). A search engine finds them, so they "
        "are not counted as unreachable; a person without the switcher cannot "
        "get there.",
    "верхняя граница должна быть больше нижней": "the upper bound must be above the lower one",
    "настройка «{a0}» = {a1}: {a2}": "setting “{a0}” = {a1}: {a2}",
    "настройка «{a0}» должна быть числом, а в конфиге стоит {a1}":
        "setting “{a0}” must be a number, but the config has {a1}",
    "настройка «{a0}» мне не знакома и не действует":
        "setting “{a0}” is not one I know and has no effect",
    "нужна доля от 0 до 1 — например 0.8, а не 80":
        "a share between 0 and 1 is needed — 0.8, for instance, not 80",
    "нужно целое число не меньше 1": "a whole number of at least 1 is needed",
    "полос не может быть больше, чем перестановок (minhash_perms)":
        "there cannot be more bands than permutations (minhash_perms)",
    "порог «похожих» не может быть выше порога почти-дублей":
        "the “similar” threshold cannot be above the near-duplicate one",
    "у {a0} страниц(ы) на языках, где страниц меньше {a1}, — на такой выборке вердикт был бы случайным":
        "for {a0} page(s) in languages with fewer than {a1} pages — on such a "
        "sample the verdict would be chance",
    # ── checks ────────────────────────────────────────────────────────────────
    "Из сравнения дублей исключено {a0} страниц: noindex, canonical на другую страницу или черновик.":
        "Excluded {a0} pages from duplicate comparisons: noindex, a canonical "
        "pointing elsewhere, or draft status.",
" и ещё {a0}": " and {a0} more",
    "H1 на странице {a0}, нужен один": "{a0} H1 headings on the page, one is needed",
    "`{a0}` — на {a1} страницах из {a2} ({a3:.0%}). Это свойство шаблона, а не список страниц: чинится один раз в шаблоне и исчезает везде.":
        "`{a0}` — on {a1} pages out of {a2} ({a3:.0%}). That is a property of the "
        "template, not a list of pages: fix it once in the template and it is "
        "gone everywhere.",
    "canonical указывает на {a0} — страница отдаёт вес другой":
        "canonical points at {a0} — this page hands its weight to another one",
    "description {a0} символов": "description is {a0} characters",
    " ({a0} знаков: иероглифы и полноширинные считаются за два)":
        " ({a0} characters: CJK and fullwidth ones count as two)",
    "title {a0} символов": "title is {a0} characters",
    "title {a0} символов, обрежется в выдаче":
        "title is {a0} characters — it will be cut off in the results",
    "{a0} групп(ы) страниц оказались настолько похожи, что сравнивались с образцом группы, а не попарно — иначе счёт занял бы часы. Пары внутри такой группы показаны не все.":
        "{a0} group(s) of pages were so alike that they were compared against a "
        "representative of the group rather than pairwise — otherwise the count "
        "would take hours. Not every pair inside such a group is listed.",
    "{a0} кликов от главной — краулер доходит редко":
        "{a0} clicks from the home page — crawlers rarely get that far",
    "в исходном HTML нет текста — его рисует JavaScript, а краулеры ИИ-поиска его не исполняют":
        "no text in the source HTML — JavaScript draws it, and AI-search crawlers "
        "do not execute JavaScript",
    "главной страницы нет среди разобранных файлов, поэтому глубина клика и недостижимость не считались. Проверь --site и корень каталога.":
        "the home page is not among the parsed files, so click depth and "
        "unreachability were not computed. Check --site and the root directory.",
    "до страницы ведут только ссылки со страниц, закрытых в robots.txt, а их поисковик не читает":
        "only pages closed in robots.txt link here, and a search engine does not "
        "read them",
    "до страницы нельзя дойти от главной по ссылкам":
        "the page cannot be reached from the home page by following links",
    "запрещён сниппет: страница может быть в индексе, но в ответы ИИ-поиска и в расширенную выдачу не попадёт":
        "snippets are forbidden: the page may sit in the index, but it will not "
        "appear in AI-search answers or rich results",
    "{a0}% основного текста стоит внутри data-nosnippet: цитировать его в сниппете и в ответах ИИ-поиска нельзя":
        "{a0}% of the main text is inside data-nosnippet: it cannot be quoted in a "
        "snippet or in AI-search answers",
    "в robots стоит noarchive без nocache: Bing не берёт такую страницу в ответы Copilot, хотя в выдаче она остаётся":
        "robots has noarchive without nocache: Bing leaves such a page out of "
        "Copilot answers, although it stays in the results",
    "на странице нет заголовков": "the page has no headings",
    "нет H1 — поисковику нечем определить, о чём страница":
        "no H1 — the engine has nothing to tell what the page is about",
    "нет meta description": "no meta description",
    "нет title": "no title",
    "нет данных": "no data",
    "{a0} вместо {a1}": "{a0} instead of {a1}",
    "ссылки расходятся со страницей регистром букв: {a0}{a1}. GitHub Pages, S3 и nginx на Linux различают регистр и отдают на них 404":
        "links differ from the page in letter case: {a0}{a1}. GitHub Pages, S3 "
        "and nginx on Linux are case-sensitive and answer them with a 404",
    "ссылки в форме, которой нет в сборке: {a0}{a1}. Сервер сводит формы адреса только по своим правилам: GitHub Pages и S3 отдают `about/index.html` по /about/, но не по /about.html, а `faq.html` — по /faq.html, но не по /faq/; на такие ссылки они отвечают 404":
        "links in a form the build does not have: {a0}{a1}. A server maps URL "
        "forms only by its own rules: GitHub Pages and S3 serve `about/index.html` "
        "at /about/ but not at /about.html, and `faq.html` at /faq.html but not at "
        "/faq/; such links get a 404",
    "canonical объявляет адрес {a0}, а страница лежит как {a1}: GitHub Pages, Netlify, Cloudflare Pages, S3 и nginx отвечают на {a0} редиректом на {a1}. Тот же адрес уходит в sitemap и hreflang":
        "the canonical declares {a0}, but the page is laid out as {a1}: GitHub "
        "Pages, Netlify, Cloudflare Pages, S3 and nginx answer {a0} with a redirect "
        "to {a1}. The same address goes into the sitemap and hreflang",
    "canonical объявляет адрес {a0}, а страница лежит как {a1}: этой формы сборка не отдаёт, и GitHub Pages, S3 и nginx отвечают на {a0} 404. Тот же адрес уходит в sitemap и hreflang":
        "the canonical declares {a0}, but the page is laid out as {a1}: the build "
        "does not serve that form, and GitHub Pages, S3 and nginx answer {a0} with "
        "a 404. The same address goes into the sitemap and hreflang",
    "картинок, которых нет в сборке: {a0} — {a1}{a2}. На живом сайте это 404: на месте картинки будет пусто":
        "images that are not in the build: {a0} — {a1}{a2}. On the live site they are "
        "404s, and the page shows an empty space",
    "ссылок на страницы, которых нет в сборке: {a0} — {a1}{a2}. На живом сайте это 404, если сервер их не перенаправляет":
        "links to pages that are not in the build: {a0} — {a1}{a2}. On the live "
        "site they are 404s unless the server redirects them",
    "слишком глубокая вложенность": "nesting too deep",
    "раздел {a0}: закрыто от индекса {a1} страниц из {a2}. Похоже на решение, а не на ошибку — старые версии документации, черновики, служебные копии. Если так и задумано, делать ничего не нужно; находки noindex там понижены до сведений":
        "section {a0}: {a1} of {a2} pages are closed to indexing. That looks like a "
        "decision, not a mistake — old documentation versions, drafts, service copies. "
        "If it is intended, nothing needs doing; the noindex findings there are "
        "lowered to info",
    "canonical указывает на {a0}, а это другая страница: другое имя и почти нет общего текста. Так бывает, когда шаблон берёт адрес из чужой переменной; страница просит убрать её из индекса":
        "the canonical points to {a0}, which is a different page: another name "
        "and almost no text in common. That is what a template does when it takes "
        "the address from the wrong variable; this page is asking to be dropped "
        "from the index",
    "canonical указывает на {a0}, а это другая страница: текст почти тот же, но другие имя, title и H1 — копия шаблона под другой запрос. Страница просит убрать её из индекса":
        "the canonical points to {a0}, which is a different page: nearly the same "
        "text, but another name, title and H1 — a template copy built for another "
        "query. This page is asking to be dropped from the index",
    " (на эту же страницу ведут canonical ещё {a0} стр.)":
        " ({a0} more page(s) point their canonical to the same page)",
    "копия страницы {a0}: canonical указывает на неё, и та в сборке открыта — так и должно быть, если это вариант (печатная версия, второй адрес)":
        "a copy of {a0}: the canonical points there, and that page is open in the "
        "build — as it should be if this is a variant (a print version, a second address)",
    "ссылки на страницах не несут префикса {a0}: сайт живёт под ним, а ссылки ведут от корня домена — на живом сайте это 404. Задай базовый путь в генераторе (pathPrefix, baseURL, basePath) и пересобери. Из-за этого же все страницы выглядят сиротами.":
        "the links on the pages lack the prefix {a0}: the site lives under it, but "
        "the links start at the domain root — on the live site they are 404s. Set "
        "the base path in the generator (pathPrefix, baseURL, basePath) and rebuild. "
        "This is also why every page looks like an orphan.",
    "ignore в indexgap.json должен быть объектом: {\"код\": [\"/путь/*\"]} или {\"код\": true}":
        "ignore in indexgap.json must be an object: {\"code\": [\"/path/*\"]} or {\"code\": true}",
    "ignore: кода «{a0}» нет": "ignore: there is no code “{a0}”",
    "ignore: у «{a0}» нужен список путей или true, а стоит {a1}":
        "ignore: “{a0}” needs a list of paths or true, and it is {a1}",
    "все ссылки на страницу записаны в форме, которой сборка не отдаёт (см. wrong-link-form): GitHub Pages, S3 и nginx отвечают на них 404, и на живом сайте до неё не дойти по ссылкам":
        "every link to this page uses a form the build does not serve (see "
        "wrong-link-form): GitHub Pages, S3 and nginx answer them with a 404, so on the "
        "live site no link reaches it",
    "от главной до страницы доходят только через ссылки в форме, которой сборка не отдаёт (см. wrong-link-form): на живом сайте это 404":
        "the page is reached from the home page only through links in a form the "
        "build does not serve (see wrong-link-form): on the live site that is a 404",
    "ни одна внутренняя ссылка не ведёт на страницу":
        "no internal link points at this page",
    "объём текста ≈ {a0} — тонкая страница":
        "about {a0} words of text — a thin page",
    "попарное сравнение": "pairwise comparison",
    "похожа на {a0:.0%} на {a1}{a2}": "{a0:.0%} similar to {a1}{a2}",
    "похоже, каталог не соответствует корню сайта: ссылки на страницах короче их собственных адресов на один сегмент. Из-за этого все страницы выглядят сиротами, и такой же сдвиг уедет в sitemap.\n    Проверь, какой каталог отображается в корень {a0} — сейчас это {a1}":
        "the directory does not seem to match the site root: links on the pages "
        "are one segment shorter than the pages' own addresses. That makes every "
        "page look orphaned, and the same shift will end up in the sitemap.\n"
        "    Check which directory maps to the root of {a0} — right now it is {a1}",
    "почти-дубли образуют {a0} групп(ы), в самой большой {a1} страниц. Чинится по группам: одна остаётся, остальные переписываются под другой интент или отдают ей canonical.":
        "the near-duplicates form {a0} group(s), the largest holding {a1} pages. "
        "Fix them by group: one page stays, the rest are rewritten for a "
        "different intent or point their canonical at it.",
    "пустых JS-каркасов: {a0} из {a1} ({a2:.0%}). На этих страницах не считались объём текста, уникальность, дубли и ссылки — в исходном HTML их неоткуда взять. Это одна беда, а не четыре: появится серверный HTML — проверки заработают.":
        "empty JavaScript shells: {a0} of {a1} ({a2:.0%}). Text volume, "
        "uniqueness, duplicates and links were not measured on these pages — "
        "there is nothing in the source HTML to measure. This is one problem, "
        "not four: once server-rendered HTML appears, the checks start working.",
    "совпадает на {a0:.0%} со страницей {a1}{a2} — поисковик оставит в индексе одну":
        "{a0:.0%} identical to {a1}{a2} — the engine will keep one of them",
    "страниц {a0}, для оценки шаблонности нужно хотя бы {a1} — на меньшей выборке результат меняется от одной добавленной страницы":
        "{a0} pages, and at least {a1} are needed to judge boilerplate — on a "
        "smaller sample one added page changes the answer",
    "страница закрыта от индексации — если это не задумано, трафика не будет":
        "the page is closed to indexing — unless that is deliberate, there will "
        "be no traffic",
    "такой же description ещё у {a0} страниц": "{a0} other pages share this description",
    "такой же title ещё у {a0} страниц": "{a0} other pages share this title",
    "только {a0:.0%} текста уникально — остальное шаблон":
        "only {a0:.0%} of the text is unique — the rest is template",
    "шаблонность не оценивалась: ": "boilerplate was not measured: ",

    # ── sources ───────────────────────────────────────────────────────────────
    "{a0} — это каталог, а нужен файл выгрузки.":
        "{a0} is a directory — an export file is needed.",
    "{a0}: в книге нет ни одного листа.": "{a0}: the workbook has no sheets.",
    "{a0}: файл начинается как zip-архив, но не открывается ни как xlsx, ни как книга Excel. Если это архив выгрузки — распакуй его и передай файл изнутри; если книга — пересохрани её или отдай CSV.":
        "{a0}: the file starts like a zip archive but opens neither as xlsx nor "
        "as an Excel workbook. If it is an export archive, unpack it and pass the "
        "file inside; if it is a workbook, re-save it or give CSV instead.",
    "Есть хотя бы в одном источнике": "In at least one source",
    "Известно поисковику или было посещено": "Known to an engine, or visited",
    "Известно стороннему сервису (не индекс поисковика)":
        "Known to a third-party service (not a search engine's index)",
    "Найдено краулером (это обход, а не индекс)":
        "Found by a crawler (that is a crawl, not an index)",
    "Файл не найден: {a0}": "File not found: {a0}",
    "{a0}: архив не читается — файл повреждён или скачался не полностью.":
        "{a0}: the archive cannot be read — the file is damaged or the "
        "download did not finish.",
    "{a0}: внутри архива нет таблицы с адресами страниц. Если это выгрузка "
    "из Search Console, распакуй архив и передай из него файл со страницами "
    "(`Pages.csv`, в русской панели «Страницы.csv»).":
        "{a0}: no table inside the archive holds page addresses. If this is a "
        "Search Console export, unpack it and pass the file listing pages "
        "(`Pages.csv`; localised panels translate the name).",
    "Хотя бы в одном индексе": "In at least one index",
    "Яндекс.Вебмастер": "Yandex.Webmaster",
    "аналитика": "analytics",
    "карта сайта": "sitemap",
    "краулер": "crawler",
    "краулер дошёл до страницы — это обход, а не индексация":
        "a crawler reached the page — that is a crawl, not indexation",
    "на страницу был визит, значит она в индексе; молчание не значит обратного":
        "the page had a visit, so it is indexed; silence does not prove the opposite",
    "панель вебмастера": "webmaster panel",
    "поисковик знает про страницу — прямой ответ":
        "the engine knows about the page — a direct answer",
    "просто перечень адресов — что он значит, знаешь только ты":
        "just a list of addresses — only you know what it means",
    "список адресов": "list of addresses",
    "сторонний индекс": "third-party index",
    "страница есть в индексе стороннего сервиса, а не поисковика":
        "the page is in a third-party service's index, not a search engine's",

    # ── profiles ──────────────────────────────────────────────────────────────
    "\n    Что они значат — `indexgap profiles` и раздел «Профили типов контента» в "
    "руководстве (docs/guide.html).":
        "\n    What they mean: `indexgap profiles` and the guide's section “Content-type "
        "profiles” (docs/guide.html).",
    "Афиша, расписания, площадки. Страницы живут недолго: главная беда не дубли, а прошедшее событие, оставшееся в индексе.":
        "Listings, schedules, venues. These pages are short-lived: the main "
        "problem is not duplication but an event that has passed while the page "
        "stays in the index.",
    "В настройках проекта раздел `{a0}` должен быть объектом с порогами, а не {a1}.\n    Путь к страницам записывается полем `pages`, не `content` — поправь indexgap.json.":
        "In the project settings the `{a0}` section must be an object of "
        "thresholds, not {a1}.\n    The path to the pages goes in the `pages` "
        "field, not `content` — fix indexgap.json.",
    "Главное здесь — тонкие страницы и глубина: обсуждение из двух реплик индексировать нечем, а лента прячет старое глубоко.":
        "What matters here is thin pages and depth: a two-reply thread has "
        "nothing to index, and a feed buries older items deep.",
    "Даты обязаны быть машиночитаемыми: в JSON-LD `Event.startDate` или во фронтматтере. Иначе ни проверить, ни показать в выдаче.":
        "Dates must be machine-readable: in JSON-LD `Event.startDate` or in the "
        "frontmatter. Otherwise they can neither be checked nor shown in results.",
    "Десятки страниц, а не тысячи. Дубли не проблема; проблема — машинная читаемость и попадание в ответы ИИ-поиска.":
        "Dozens of pages, not thousands. Duplication is not the issue; machine "
        "readability and getting into AI-search answers are.",
    "Здесь окупается AEO-часть: прямой ответ в первом абзаце, вопросные подзаголовки, валидная разметка, открытые ИИ-краулеры.":
        "This is where the AEO checks pay off: a direct answer in the first "
        "paragraph, question-shaped subheadings, valid markup, AI crawlers not "
        "blocked.",
    "Каталог или справочник": "Catalogue or directory",
    "Лендинги продукта или SaaS": "Product or SaaS landing pages",
    "На двух десятках страниц статистика дублей и шаблонности недостоверна — пакет это скажет сам, и спорить не надо.":
        "Across twenty pages the duplicate and boilerplate statistics are not "
        "reliable — the tool says so itself, and it is right.",
    "Обсуждения, отзывы, публикации людей. Страницы не порождаются датасетом, поэтому половина проверок пакета здесь неприменима — и честнее их выключить, чем показывать пустой результат.":
        "Threads, reviews, things people posted. These pages are not generated "
        "from a dataset, so half the checks do not apply — and switching them off "
        "is more honest than showing an empty result.",
    "Одинаковый скелет заголовков на всех страницах — первый признак того, что шаблон вытеснил содержание.":
        "The same heading skeleton on every page is the first sign that the "
        "template has crowded out the content.",
    "Пользовательский контент и лента": "User-generated content and feeds",
    "Профиль «{a0}» неизвестен. Доступны: ": "Unknown profile “{a0}”. Available: ",
    "раздел freshness в indexgap.json не действует: сроки дат проверяет только профиль events, а выбран «{a0}»":
        "the freshness section in indexgap.json has no effect: dates are checked only "
        "by the events profile, and “{a0}” is selected",
    "Прошедшее событие, открытое для индексации, — мусор в выдаче и удар по доверию. Проверка `stale-event` смотрит именно это.":
        "An event that has passed while still open to indexing is junk in the "
        "results and a hit to trust. That is exactly what `stale-event` looks at.",
    "Сверка фактов здесь главная: цифры на странице обязаны быть в строке датасета.":
        "Fact-checking matters most here: a number on the page must exist in the "
        "dataset row.",
    "Сверка фактов не делается: датасета нет, сверять не с чем. Если пакет промолчал — это не «всё хорошо», это «нечем проверять».":
        "Fact-checking does not run: there is no dataset to check against. "
        "Silence here does not mean “all good”, it means “nothing to check with”.",
    "События и даты": "Events and dates",
    "Страницы порождаются строками данных: города, страны, услуги, товары. Классический programmatic — то, ради чего пакет и писался.":
        "Pages generated from data rows: cities, countries, services, products. "
        "Classic programmatic SEO — what this package was written for.",
    "Шаблонность почти не показательна: общая обвязка ленты одинакова по определению.":
        "Boilerplate tells you almost nothing here: a feed's shared chrome is "
        "identical by definition.",

    # ── главная-заглушка и запаркованные переводы ─────────────────────
    "главная {a0} — заглушка-редирект на {a1}. Глубина клика и недостижимость считаются от {a1}: из самой заглушки ссылок нет, и без этого весь сайт выглядел бы недостижимым.":
        "the home page {a0} is a redirect stub pointing to {a1}. Click depth "
        "and reachability are measured from {a1}: the stub itself has no links, "
        "and without this the whole site would look unreachable.",
    "заглушек-редиректов: {a0}. Как страницы они не проверялись — поисковик видит то, куда они ведут.":
        "redirect stubs: {a0}. They were not checked as pages — a search "
        "engine sees where they lead.",
    "{a0} страниц(ы) на {a1} язык(ах) закрыты noindex и отдают canonical той же странице на «{a2}». Это одно правило шаблона, а не {a0} проблем. По языкам: {a3}.":
        "{a0} page(s) in {a1} language(s) are closed with noindex and point "
        "their canonical at the same page in “{a2}”. That is one template rule, "
        "not {a0} problems. By language: {a3}.",
    "{a0} из них всё ещё объявляют hreflang: он называет их равноправными версиями, а canonical — дублями, и поисковик выберет сам.":
        "{a0} of them still declare hreflang: it calls them equal versions "
        "while the canonical calls them duplicates, and the search engine will "
        "pick for itself.",
    "запаркованные переводы: {a0} страниц(ы) сведены в одну находку, снято {a1} повторов — у каждой страницы было до семи находок с одной причиной.":
        "parked translations: {a0} page(s) folded into a single finding, {a1} "
        "repeats removed — each page carried up to seven findings with one "
        "cause.",

    # ── цитирование в ИИ-ответах (Bing AI Performance) ─────────────────
    "ИИ-ассистент сослался на страницу в ответе, значит она у него в индексе. Данные — выборка: отсутствие цитирований об индексации не говорит ничего":
        "an AI assistant used the page as a source in an answer, so the page is "
        "in its index. The data is a sample: no citations says nothing about "
        "indexing",
    "цитирование в ИИ-ответах":
        "citations in AI answers",
    "`{a0}` — на {a1} страницах шаблона {a2} из {a3}. По сайту это {a4:.0%}, но страницы одного шаблона и чинятся один раз — в этом шаблоне.":
        "`{a0}` — on {a1} pages of the template {a2} out of {a3}. That is {a4:.0%} "
        "of the site, but pages of one template are fixed once — in that template.",
    "ссылки на страницах ведут на {a0}, а сайт проверяется как {a1}: для пакета это чужой сайт, и страницы выглядят сиротами. Если {a0} — тот же сайт (старый домен, github.io за CNAME), задай его в --site или поправь адрес сайта в генераторе — на живом сайте каждая такая ссылка идёт через редирект.":
        "links on the pages point to {a0}, while the site is checked as {a1}: to the "
        "package that is another site, and the pages look orphaned. If {a0} is the "
        "same site (an old domain, github.io behind a CNAME), pass it as --site or "
        "fix the site address in the generator — live, every such link goes through "
        "a redirect.",
    'страница закрыта от индексации, но стоит в sitemap — противоречие: если закрытие не задумано, трафика не будет':
        'the page is closed from indexing but listed in the sitemap, which is a contradiction: if the closing is not intended, there will be no traffic',
    "до страницы ведут только ссылки nofollow — со страниц с meta robots nofollow или с rel=\"nofollow\", — а по ним краулер не идёт":
        "only nofollow links lead here — from pages with meta robots nofollow or "
        "with rel=\"nofollow\" — and a crawler does not follow them",
    "заглушка-редирект ведёт на страницу, которой нет в сборке: {a0}. На живом сайте это 404 за редиректом":
        "the redirect stub leads to a page that is not in the build: {a0}. "
        "On the live site that is a 404 behind a redirect",
    "заглушка-редирект ведёт по кругу: {a0}. Браузер покажет ошибку «слишком много переадресаций», поисковик страницу не получит":
        "the redirect stub leads round in a loop: {a0}. A browser shows a "
        "'too many redirects' error, and a search engine gets no page",
    "страница с текстом (около {a0} слов) сразу перебрасывает на главную — текста поисковик не увидит, а редирект на главную он считает мягким 404. Чаще всего это ошибка шаблона":
        "a page with text (about {a0} words) redirects straight to the home page: "
        "a search engine will not see the text, and it treats a redirect to the "
        "home page as a soft 404. Usually this is a template bug",
    "заглушка-редирект ведёт на главную — поисковик считает такой редирект мягким 404: лучше вести на ближайшую по смыслу страницу":
        "the redirect stub leads to the home page: a search engine treats such a "
        "redirect as a soft 404, so point it at the closest page in meaning",
    'шаблон {a0}: {a1} страниц(ы) совпадают между собой до {a2:.0%} при пороге почти-дубля {a3:.0%}. Одна правка общего текста — и они станут критичными дублями. Разведи их своими данными, пока это сведения':
        'template {a0}: {a1} pages match each other by up to {a2:.0%}, and the near-duplicate threshold is {a3:.0%}. One edit to the shared text and they become critical duplicates. Give them their own data while this is still a warning',
    '{a0} страниц(ы) этого шаблона порог уже перешли.':
        '{a0} pages of this template have already crossed it.',
    'в {a0} закрыты noindex целиком {a1} ветк(и) из {a2} — {a3} страниц: {a4}{a5}. Это одно правило шаблона, а не {a3} проблем. Если закрытие задумано, убери эти страницы и из sitemap — тогда находка станет сведением':
        'in {a0}, {a1} of {a2} branches are closed with noindex as a whole — {a3} pages: {a4}{a5}. That is one template rule, not {a3} problems. If the closing is intended, take these pages out of the sitemap too, and the finding becomes info',
    'В sitemap их нет — похоже на решение, а не на ошибку шаблона.':
        'They are not in the sitemap — that looks like a decision, not a template mistake.',
    "noindex сверен с sitemap.xml сборки: {a0} закрытых страниц в нём нет — это решение, а не ошибка, и они понижены до сведений. Остальная сверка с sitemap идёт только с --sitemap":
        "noindex was checked against the build's sitemap.xml: {a0} closed pages are not listed in it — that is a decision, not a mistake, and they are lowered to info. Everything else is checked against the sitemap only with --sitemap",
    "noindex не сверен с sitemap: в нём {a0} из {a1} открытых страниц — список неполный, устарел или собран для другого адреса. «Нет в sitemap» по нему не значит «убрана намеренно», и закрытые страницы остаются критичными":
        "noindex was not checked against the sitemap: it lists {a0} of {a1} open pages — the list is partial, stale or built for another address. \"Not in the sitemap\" does not mean \"left out on purpose\" there, and the closed pages stay critical",
    "в раздел {a0} ведут ссылки на {a1} разных страниц, а ни одной страницы этого раздела в сборке нет. Если раздел собирает этот же генератор, он выпал из сборки, и на живом сайте это 404; если его отдаёт другое приложение, всё в порядке.":
        "links lead to {a1} different pages in the {a0} section, but the build has no "
        "pages of that section at all. If this generator builds the section, it dropped "
        "out of the build and these are 404s on the live site; if another application "
        "serves it, all is well.",
    'canonical указывает на {a0} — та же страница, но по другому адресу, а сайт живёт по {a1}. Поисковик считает эту страницу копией того адреса, в sitemap она не идёт':
        'canonical points at {a0}: the same page, but on another address, and the site lives at {a1}. A search engine treats this page as a copy of that address; it is left out of the sitemap',
    "ссылки ведут на адреса, которые fetch не скачивал: {a0} — {a1}{a2}. Битыми они не считаются: проверить их поможет indexgap fetch --crawl":
        "links lead to addresses that fetch did not download: {a0} — {a1}{a2}. They are not "
        "counted as broken: indexgap fetch --crawl will check them",
}
