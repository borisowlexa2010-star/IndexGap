# -*- coding: utf-8 -*-
"""findings — реестр находок (описание и починка каждого кода), English.

Ключи — поля `help` и `fix` таблицы `indexgap.findings.TABLE`, в её порядке:
по семействам, как страницы документации. Описание объясняет, что случилось;
починка — императив, задание, которое человек или агент берёт в работу.
"""

MESSAGES = {
    "Число в тексте, которого нет в данных. Проверь по строке датасета и либо исправь, либо убери утверждение.":
        "A number in the text that is not in your data. Check it against the dataset "
        "row and either correct it or drop the claim.",
    "Найди это число в строке датасета. Если его там нет — убери утверждение целиком или замени на то, что есть в данных. Не подбирай похожее число: страница с выдуманным сроком или ценой — это вред человеку, а не недобор трафика.":
        "Find this number in the dataset row. If it is not there, drop the claim "
        "entirely or replace it with something the data does contain. Do not pick a "
        "similar-looking number: a page with an invented deadline or price harms "
        "the reader, it is not merely lost traffic.",
    "Числа со словами, которых нет в данных. Часть таких — обычная речь («3 шага», «5 звёзд»), часть — выдумка агента. Список для просмотра глазами, а не приговор.":
        "Numbers with words that do not appear in your data. Some of these are "
        "ordinary phrasing (“3 steps”, “5 stars”), some are invented by the model. A "
        "list to read with your own eyes, not a verdict.",
    "Просмотри эти числа глазами. Часть — обычная речь, часть — выдумка. Оставь только то, что можешь подтвердить.":
        "Read these numbers with your own eyes. Some are ordinary turns of phrase, "
        "some are invented. Keep only what you can confirm.",
    "Сверка с датасетом покрыла меньше половины страниц: числа остальных не проверены, и «критичных 0» ничего о них не говорит.":
        "The dataset check covered less than half of the pages: the numbers of the "
        "rest were not checked, and \"0 critical\" says nothing about them.",
    "Свяжи страницы со строками: добавь в датасет колонку slug или url с адресом страницы, или пиши ключ строки в `keyword:` во фронтматтере, или <meta name=\"keyword\"> в шаблоне.":
        "Bind pages to rows: add a slug or url column with the page address to the "
        "dataset, or write the row key into `keyword:` in the front matter, or <meta "
        "name=\"keyword\"> in the template.",
    "Замечание к самому файлу: кодировка, фронтматтер, разметка.":
        "A note about the file itself: encoding, frontmatter, markup.",
    "Почини сам файл — кодировку или фронтматтер. Пока он читается неверно, остальные находки на нём недостоверны.":
        "Fix the file itself — its encoding or its front matter. While it is read "
        "wrongly, every other finding on it is unreliable.",
    "В фронтматтере `status: draft`. Страница попадёт в сборку недописанной — допиши или исключи из публикации.":
        "The frontmatter says `status: draft`. The page will ship unfinished — finish "
        "it or exclude it from publication.",
    "Допиши страницу и убери `status: draft` из фронтматтера. Пока метка стоит, страница не попадёт ни в sitemap, ни в IndexNow.":
        "Finish the page and remove `status: draft` from the front matter. While the "
        "mark is there, the page goes into neither the sitemap nor IndexNow.",
    "В файле остался блок брифа или TODO — он уедет в текст страницы.":
        "A brief or TODO block is still in the file — it will ship inside the page "
        "text.",
    "Удали блок брифа или TODO из файла.":
        "Delete the brief block or the TODO from the file.",
    "На странице осталось незаполненное место шаблона — `{{city}}`, `%CITY%`, `undefined`, `NaN`, пустое место в заголовке или lorem ipsum. Читатель и поисковик видят шов генератора. Чинится в данных или в шаблоне, а не на странице.":
        "A template slot was left unfilled — `{{city}}`, `%CITY%`, `undefined`, "
        "`NaN`, an empty place in the title, or lorem ipsum. Readers and search "
        "engines see the generator's seam. It is fixed in the data or the template, "
        "not on the page.",
    "Найди, откуда приходит пустое значение: строка датасета без поля, опечатка в имени переменной шаблона или поле, которое генератор не подставляет. Почини данные или шаблон и пересобери — править готовую страницу бесполезно, следующая сборка вернёт шов.":
        "Find where the empty value comes from: a dataset row missing the field, a "
        "typo in a template variable, or a field the generator does not fill. Fix the "
        "data or the template and rebuild — editing the built page is useless, the "
        "next build brings the seam back.",
    "В тексте остался ответ модели вместо текста страницы: «As an AI language model…», «Certainly! Here is…». Такую страницу видно сразу, и её нельзя публиковать.":
        "The model's reply was left in place of the page text: “As an AI language "
        "model…”, “Certainly! Here is…”. Such a page is obvious at a glance and must "
        "not be published.",
    "Перегенерируй или перепиши этот текст. В конвейере отбрасывай ответы модели с отказом или вступлением до того, как они попадут в шаблон.":
        "Regenerate or rewrite this text. In the pipeline, drop model replies that "
        "refuse or open with a preamble before they reach the template.",
    "Часть текста прочитана не в той кодировке: «CafÃ©», «â€™». Обычно это данные, сохранённые в UTF-8 и прочитанные как Latin-1 где-то в конвейере.":
        "Part of the text was read in the wrong encoding: “CafÃ©”, “â€™”. Usually it "
        "is data saved as UTF-8 and read as Latin-1 somewhere in the pipeline.",
    "Найди шаг конвейера, где UTF-8 читается как Latin-1 или cp1252 (обычно импорт CSV или ответ API), и укажи кодировку явно. Пересобери страницы.":
        "Find the pipeline step where UTF-8 is read as Latin-1 or cp1252 (usually a "
        "CSV import or an API response) and set the encoding explicitly. Rebuild the "
        "pages.",
    "В слове стоят буквы другого алфавита, похожие на свои: латинская «c» в «cтоимость», кириллическая «а» в «lаmp». Глазом не видно, а поиск такое слово не находит, и экранный диктор читает его по буквам.":
        "A word contains look-alike letters from another alphabet: a Latin “c” in a "
        "Russian word, a Cyrillic “a” in an English word. The eye does not see it, "
        "but search does not find such a word and a screen reader spells it out "
        "letter by letter.",
    "Перепечатай слово в одной раскладке. Если такие слова приходят из данных, проверяй колонки на смесь алфавитов до генерации.":
        "Retype the word in one keyboard layout. If such words come from the data, "
        "check the columns for mixed alphabets before generating.",
    "В HTML осталась разметка Markdown — «**жирный**», «## Заголовок», «[текст](адрес)»: текст вставили из ответа модели или редактора как есть, и читатель видит звёздочки и решётки.":
        "Markdown left in the HTML — “**bold**”, “## Heading”, “[text](address)”: the "
        "text was pasted from a model's reply or an editor as is, and readers see "
        "asterisks and hashes.",
    "Преобразуй Markdown в HTML до публикации или убери разметку из текста. В конвейере прогоняй ответы модели через рендер Markdown, а не вставляй их в шаблон как есть.":
        "Convert the Markdown to HTML before publishing, or remove the markup from "
        "the text. In the pipeline, render a model's reply as Markdown instead of "
        "pasting it into the template as is.",
    "Страница закрыта от индексации. Если это ошибка шаблона — убери мета-тег robots или заголовок X-Robots-Tag.":
        "The page is closed to indexing. If that is a template mistake, remove the "
        "robots meta tag or the X-Robots-Tag header.",
    "Убери мета-тег robots или заголовок X-Robots-Tag, если закрытие от индексации не было задумано. Если было — оставь и не трогай эту находку.":
        "Remove the robots meta tag or the X-Robots-Tag header if closing this page "
        "off was not intended. If it was, leave it and ignore this finding.",
    "Несколько веток раздела закрыты от индекса целиком — одним правилом шаблона. Решение это или ошибка, скажет sitemap.":
        "Several branches of a section are closed to indexing as a whole, by one "
        "template rule. The sitemap tells whether it is a decision or a mistake.",
    "Реши по ветке целиком. Закрытие задумано — убери эти страницы из sitemap и перелинковки, чтобы краулер не тратил на них обход. Не задумано — найди условие в шаблоне, которое ставит noindex этим веткам, и почини его один раз.":
        "Decide for the whole branch. If the closing is intended, take these pages "
        "out of the sitemap and the internal links so crawlers do not spend their "
        "visits on them. If not, find the template condition that sets noindex on "
        "these branches and fix it once.",
    "Запрещён сниппет. Страница может быть в индексе, но не появится ни в расширенной выдаче, ни в ответах ИИ-поиска.":
        "Snippets are forbidden. The page may be indexed, but it will appear neither "
        "in rich results nor in AI-search answers.",
    "Убери `nosnippet` или `max-snippet:0`: без права на сниппет страница не попадёт ни в расширенную выдачу, ни в ответы ИИ-поиска.":
        "Remove `nosnippet` or `max-snippet:0`: without the right to a snippet the "
        "page reaches neither rich results nor AI answers.",
    "Больше половины основного текста стоит внутри data-nosnippet. Страница в индексе, но цитировать этот текст в сниппете и в ответах ИИ-поиска нельзя.":
        "More than half of the main text is inside data-nosnippet. The page is "
        "indexed, but that text cannot be quoted in a snippet or in AI-search answers.",
    "Сними data-nosnippet с обёртки статьи и оставь его только на том, что цитировать нельзя: цены партнёров, персональные данные, юридические оговорки.":
        "Take data-nosnippet off the article wrapper and keep it only on what must "
        "not be quoted: partner prices, personal data, legal disclaimers.",
    "В robots стоит noarchive без nocache. Bing оставляет страницу в выдаче, но не берёт её в ответы Copilot.":
        "robots has noarchive without nocache. Bing keeps the page in its results "
        "but leaves it out of Copilot answers.",
    "Убери noarchive: кэш Google закрыт, и другого заметного действия у директивы не осталось. Если копию страницы показывать нельзя (платный доступ), добавь nocache — тогда Copilot покажет хотя бы адрес, заголовок и сниппет.":
        "Remove noarchive: Google's cache is gone, and the directive has no other "
        "noticeable effect left. If a copy of the page must not be shown (a "
        "paywall), add nocache — Copilot then shows at least the URL, title and "
        "snippet.",
    "Canonical ведёт на другую страницу — эта отдаёт ей вес и сама из индекса выпадает.":
        "The canonical points at another page — this one hands over its weight and "
        "drops out of the index.",
    "Проверь шаблон: canonical должен указывать на саму страницу. Сейчас она отдаёт вес другой и выпадает из индекса.":
        "Check the template: the canonical must point at the page itself. Right now "
        "it hands its weight to another page and drops out of the index.",
    "На страницу не ведёт ни одна внутренняя ссылка. В sitemap она есть, но краулер до неё не дойдёт. Поставь ссылки с хабовых страниц раздела.":
        "No internal link points at this page. It is in the sitemap, but the crawler "
        "will not get there. Link to it from the section's hub pages.",
    "Поставь ссылки на эту страницу с хабовых страниц раздела. Анкор — описательный, не «подробнее».":
        "Link to this page from the section's hub pages. Make the anchor descriptive, "
        "not “read more”.",
    "От главной до страницы нельзя дойти по ссылкам.":
        "The page cannot be reached from the home page by following links.",
    "Добавь путь от главной: страница есть в sitemap, но краулер до неё не доходит.":
        "Add a path from the home page: the page is in the sitemap, but a crawler "
        "never reaches it.",
    "Ссылка ведёт на страницу, которой в сборке нет: на живом сайте это 404. Чаще всего шаблон ссылается на строку данных, которую фильтр не пропустил в генерацию. Убери ссылку из шаблона или верни страницу.":
        "The link points at a page the build does not have: a 404 on the live site. "
        "Most often the template links to a data row that a filter kept out of "
        "generation. Remove the link from the template or bring the page back.",
    "Ссылки ведут на страницы, которых нет в сборке. Найди, откуда шаблон берёт эти адреса, и либо убери ссылку, либо сгенерируй страницу. Если сервер перенаправляет эти адреса — проверь, что перенаправление действительно есть.":
        "The links point at pages the build does not have. Find where the template "
        "takes these addresses from, and either remove the link or generate the page. "
        "If the server redirects these addresses, check that the redirect really "
        "exists.",
    "Заглушка-редирект ведёт на главную. Поисковик считает редирект удалённой страницы на главную мягким 404; заглушка с текстом статьи — обычно ошибка шаблона.":
        "A redirect stub leads to the home page. A search engine treats a removed "
        "page redirected to the home page as a soft 404; a stub that still carries an "
        "article's text is usually a template bug.",
    "Веди заглушку не на главную, а на страницу, которая заменила старую по смыслу. Если редирект на главную поставил шаблон на страницы с текстом, найди в шаблоне meta refresh и убери его.":
        "Point the stub at the page that replaced the old one in meaning, not at the "
        "home page. If a template put the redirect to the home page on pages with "
        "text, find the meta refresh in the template and remove it.",
    "Ссылка ведёт на страницу сборки, но в форме, которую хостинг не отдаёт: другой регистр букв, /about.html при about/index.html, /faq/ при faq.html. url_key сводит формы в одну страницу, живой сервер — нет, и отвечает 404.":
        "The link leads to a page of the build, but in a form the host does not "
        "serve: other letter case, /about.html for about/index.html, /faq/ for "
        "faq.html. The checks treat these forms as one page; the live server does "
        "not, and answers 404.",
    "Пиши ссылку в той форме, в какой страница лежит в сборке: тот же регистр букв, /about/ для about/index.html, /faq.html или /faq для faq.html. Если хостинг сам перенаправляет эту форму — добавь правило в _redirects, netlify.toml или vercel.json, и находка уйдёт.":
        "Write the link in the form the page has in the build: the same letter case, "
        "/about/ for about/index.html, /faq.html or /faq for faq.html. If the host "
        "redirects that form itself, add the rule to _redirects, netlify.toml or "
        "vercel.json and the finding goes away.",
    "Canonical указывает на саму страницу, но в форме, которой раскладка файлов не отдаёт: /about/ при about.html, /a.html или /a при a/index.html. Живой сервер отвечает на этот адрес 404 или редиректом, а он же уходит в sitemap и hreflang.":
        "The canonical points at the page itself, but in a form the file layout does "
        "not serve: /about/ for about.html, /a.html or /a for a/index.html. The live "
        "server answers that address with a 404 or a redirect, and the same address "
        "goes into the sitemap and hreflang.",
    "Пиши canonical в той форме, в какой страница лежит в сборке: /about/ для about/index.html, /about.html или /about для about.html — обычно это настройка trailingSlash генератора. Если хостинг отдаёт эту форму сам — cleanUrls или trailingSlash в vercel.json, правило в _redirects или netlify.toml, — находка уйдёт.":
        "Write the canonical in the form the page has in the build: /about/ for "
        "about/index.html, /about.html or /about for about.html — usually this is the "
        "generator's trailingSlash setting. If the host serves that form itself — "
        "cleanUrls or trailingSlash in vercel.json, a rule in _redirects or "
        "netlify.toml — the finding goes away.",
    "Страница раздела не ссылается на часть своих страниц: до них доходят только через sitemap, и вес раздела до них не доходит.":
        "The section page does not link to some of its pages: they are reached only "
        "through the sitemap, and the section's weight does not reach them.",
    "Пусть шаблон раздела выводит ссылки на все страницы раздела — списком, по алфавиту или с пагинацией. Ссылки только из sitemap и случайных блоков «похожие» не в счёт.":
        "Make the section template link to every page of the section — as a list, "
        "alphabetically or with pagination. Links only from the sitemap and stray "
        "\"related\" blocks do not count.",
    "Слишком много кликов от главной.":
        "Too many clicks from the home page.",
    "Подними страницу выше в структуре или дай на неё ссылку с более близкой к главной.":
        "Move the page higher in the structure, or link to it from a page closer to "
        "the home page.",
    "В исходном HTML почти нет текста. Краулеры ИИ-поиска не исполняют JavaScript и увидят пустую страницу.":
        "There is almost no text in the source HTML. AI-search crawlers do not "
        "execute JavaScript and will see an empty page.",
    "Нужен серверный рендеринг или пререндер: краулеры ИИ-поиска не исполняют JavaScript. Это правится в сборке сайта, а не в тексте страницы.":
        "This needs server-side rendering or prerendering: AI-search crawlers do not "
        "execute JavaScript. It is fixed in the site's build, not in the page's text.",
    "HTML тяжелее 2 МБ: Googlebot читает первые 2 МБ, хвост страницы в индекс не попадает.":
        "HTML heavier than 2 MB: Googlebot reads the first 2 MB, the tail of the page "
        "does not reach the index.",
    "Найди, что раздувает HTML: встроенные данные для гидратации, inline-SVG, огромные таблицы. Вынеси их в отдельные файлы или разбей страницу.":
        "Find what inflates the HTML: embedded hydration data, inline SVG, huge "
        "tables. Move them to separate files or split the page.",
    "Текста меньше порога. Порог правится в indexgap.json — для карточки товара 250 слов абсурдны, для гайда нормальны.":
        "Less text than the threshold. The threshold lives in indexgap.json — 250 "
        "words is absurd for a product card and normal for a guide.",
    "Хаб, листинг и главная ценны ссылками, а не словами: закрывать их нельзя. Страницу строки наполни фактами из её строки данных; если фактов нет — спроси, нужна ли эта страница. Порог — `checks.thin_words` в indexgap.json: понижай его, только если этот тип контента законно короткий, а не дописывай воду.":
        "A hub, a listing or the home page is valuable for its links, not its words: "
        "never close them. Fill a row's page with facts from its data row; if there "
        "are none, ask whether the page should exist. The threshold is "
        "`checks.thin_words` in indexgap.json: lower it only if this content type is "
        "legitimately short, and do not pad the text.",
    "Шаблон вытеснил содержание: уникального текста меньше четверти.":
        "The template has crowded out the content: less than a quarter of the text is "
        "unique.",
    "Добавь то, что отличает эту страницу от соседних: конкретику из её строки данных. Шаблонного текста должно стать меньше, чем своего.":
        "Add what makes this page different from its neighbours: the specifics from "
        "its own data row. There should end up being less boilerplate than text of "
        "its own.",
    "Одинаковый скелет заголовков на многих страницах — для поисковика это признак штамповки.":
        "The same heading skeleton across many pages — to a search engine that reads "
        "as stamping.",
    "Поменяй структуру заголовков под данные этой строки. Одинаковый скелет на всех страницах читается как штамповка.":
        "Change the heading structure to follow this row's data. The same skeleton on "
        "every page reads as stamped out.",
    "Одинаковое начало текста на многих страницах.":
        "Many pages open with the same sentence.",
    "Перепиши первый абзац так, чтобы он отвечал на запрос именно этой страницы.":
        "Rewrite the opening paragraph so that it answers this page's query in "
        "particular.",
    "Почти совпадает с другой страницей. Поисковик оставит одну. Если у страниц разные запросы (город, модель, услуга), дай каждой свои данные — canonical здесь спрячет страницы, ради которых их делали. Если запрос один — оставь одну страницу и уведи остальные на неё.":
        "Nearly identical to another page. The engine will keep one. If the pages "
        "target different queries (city, model, service), give each its own data — a "
        "canonical here would hide the very pages they were built for. If the query "
        "is the same, keep one page and send the rest to it.",
    "Реши, что делать с группой целиком. Разные запросы (города, модели) — дай каждой странице свои данные из датасета: цены, адреса, отзывы, а не другое имя в том же тексте. Один запрос — оставь одну страницу и уведи остальные на неё редиректом. Одну страницу из группы починить нельзя.":
        "Decide what to do with the whole group. Different queries (cities, models): "
        "give each page its own data from the dataset — prices, addresses, reviews — "
        "not another name in the same text. One query: keep one page and redirect the "
        "rest to it. A single page out of the group cannot be fixed alone.",
    "Похожа на другую страницу, но ниже порога дубля. Повод посмотреть.":
        "Similar to another page but below the duplicate threshold. Worth a look.",
    "Проверь, не выросли ли эти страницы из двух ключей с одним интентом. Если да — объединяй; если нет, добавь каждой то, чего нет у соседней.":
        "Check whether these pages grew out of two keywords with one intent. If they "
        "did, merge them; if not, give each of them what the other one has not got.",
    "Страницы одного шаблона почти дотянули до порога дубля: одна правка общего текста — и они станут критичными разом.":
        "Pages of one template are close to the duplicate threshold: one edit to the "
        "shared text and they all become critical at once.",
    "Дай страницам шаблона свои данные — числа, условия, примеры для каждой строки — а не только подставленное название. Правь общий текст, глядя на эту находку: каждая общая фраза приближает весь шаблон к порогу дубля.":
        "Give the template's pages their own data — numbers, conditions, examples for "
        "each row — not only a substituted name. Edit the shared text with this "
        "finding in view: every shared sentence moves the whole template closer to "
        "the duplicate threshold.",
    "Очень длинные абзацы плохо извлекаются.":
        "Very long paragraphs extract badly.",
    "Разбей длинные абзацы подзаголовками.":
        "Break the long paragraphs up with subheadings.",
    "Нет title.":
        "No title.",
    "Добавь title.":
        "Add a title.",
    "Title короче рекомендованного.":
        "Title shorter than recommended.",
    "Удлини title до рекомендованного диапазона.":
        "Lengthen the title into the recommended range.",
    "Title обрежется в выдаче.":
        "Title will be cut off in the results.",
    "Сократи title: в выдаче он обрежется.":
        "Shorten the title: it will be truncated in the results.",
    "Одинаковый title у нескольких страниц — склейка в выдаче.":
        "Several pages share the same title — they will be collapsed in the results.",
    "Сделай title уникальным: сейчас он совпадает с другими страницами, и в выдаче они склеятся.":
        "Make the title unique: right now it matches other pages, and the results "
        "will collapse them together.",
    "Нет meta description — поисковик соберёт сниппет сам.":
        "No meta description — the engine will assemble a snippet itself.",
    "Добавь meta description.":
        "Add a meta description.",
    "Длина description вне рекомендованного диапазона.":
        "Description length is outside the recommended range.",
    "Приведи description к рекомендованной длине.":
        "Bring the description to the recommended length.",
    "Одинаковый description у нескольких страниц.":
        "Several pages share the same description.",
    "Сделай description уникальным.":
        "Make the description unique.",
    "Нет H1 — поисковику нечем определить тему страницы.":
        "No H1 — the engine has nothing to determine the page's topic from.",
    "Добавь H1 — по нему поисковик определяет тему страницы.":
        "Add an H1 — it is what tells a search engine the page's topic.",
    "H1 больше одного.":
        "More than one H1.",
    "Оставь один H1, остальные понизь до H2.":
        "Keep one H1 and demote the rest to H2.",
    "На странице нет заголовков — структуры нет.":
        "The page has no headings — there is no structure.",
    "Добавь структуру заголовков.":
        "Add a heading structure.",
    "title и H1 говорят о разном — поисковик может переписать заголовок в выдаче.":
        "The title and the H1 talk about different things — the search engine may "
        "rewrite the title in results.",
    "Своди title и H1 к одному обещанию: пусть оба берут главный запрос строки, а бренд остаётся в хвосте title.":
        "Make the title and the H1 one promise: both take the row's main query, and "
        "the brand stays at the end of the title.",
    "Нет ни списков, ни таблиц.":
        "Neither lists nor tables.",
    "Добавь списки или таблицы: структурные элементы повышают шанс попасть в ответ.":
        "Add lists or tables: structural elements raise the chance of making it into "
        "an answer.",
    "Изображения без alt.":
        "Images without alt text.",
    "Добавь alt изображениям.":
        "Add alt text to the images.",
    "alt есть, но это заглушка или имя файла: ни поиску, ни диктору он ничего не говорит.":
        "The alt is there, but it is a placeholder or a file name: it tells neither "
        "search nor a screen reader anything.",
    "Замени заглушку в alt описанием того, что на картинке, — из данных строки, а не именем файла.":
        "Replace the placeholder alt with a description of what the image shows — "
        "from the row's data, not the file name.",
    "alt написан не тем письмом, что страница: шаблон alt не переведён.":
        "The alt is written in a different script than the page: the alt template was "
        "not translated.",
    "Переведи шаблон alt на язык страницы или собирай alt из данных строки на её языке.":
        "Translate the alt template into the page's language, or build the alt from "
        "the row's data in that language.",
    "Анкоры вида «здесь» и «подробнее» не передают смысл.":
        "Anchors like “here” and “read more” carry no meaning.",
    "Замени анкоры на описательные: из ссылки должно быть понятно, куда она ведёт.":
        "Replace the anchors with descriptive ones: the link should say where it "
        "leads.",
    "Нет og:title или og:image — ссылка на страницу в соцсетях и мессенджерах выходит без превью.":
        "No og:title or og:image — a link to the page in social networks and "
        "messengers shows without a preview.",
    "Добавь в шаблон og:title и og:image — картинку страницы или раздела, не логотип на все страницы.":
        "Add og:title and og:image to the template — an image of the page or the "
        "section, not one logo for every page.",
    "Нет meta viewport — на телефоне страница не адаптирована, а Google индексирует мобильную версию.":
        "No meta viewport — the page is not adapted to phones, and Google indexes the "
        "mobile version.",
    "Добавь в шаблон <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">.":
        "Add <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"> to "
        "the template.",
    "Картинки тяжелее 1 МБ замедляют загрузку на телефоне.":
        "Images heavier than 1 MB slow loading down on a phone.",
    "Сожми картинки и отдай WebP или AVIF; для превью — отдельные уменьшенные копии.":
        "Compress the images and serve WebP or AVIF; make separate small copies for "
        "previews.",
    "Картинка, на которую ссылается страница, не лежит в сборке: на живом сайте это 404 и пустое место на странице.":
        "An image the page refers to is not in the build: on the live site it is a "
        "404 and an empty space on the page.",
    "Найди, откуда шаблон берёт адреса этих картинок: файл переименован, не скопирован в сборку или путь записан от другой папки. Положи файл в сборку или исправь путь.":
        "Find where the template takes these image addresses from: the file was "
        "renamed, not copied into the build, or the path is written from another "
        "folder. Put the file into the build or fix the path.",
    "Переводы закрыты от индекса и отдают canonical оригиналу — правилом шаблона, а не постранично.":
        "Translations are closed from the index and hand their canonical to the "
        "original — by a template rule, not page by page.",
    "Реши по каждому языку. Перевод готов — открой его: свой canonical и index. Не готов — держи закрытым, но убери hreflang и с него, и со ссылающихся на него страниц: сейчас сигналы спорят, и поисковик выбирает сам.":
        "Decide per language. If a translation is ready, open it: its own canonical "
        "and index. If it is not, keep it closed, but remove hreflang from it and "
        "from the pages that point at it: right now the signals contradict each other "
        "and the search engine picks for itself.",
    "Сайт мультиязычный, а у страницы нет ни одной альтернативы.":
        "The site is multilingual and this page declares no alternate at all.",
    "Добавь альтернативы для языковых версий этой страницы.":
        "Declare alternates for this page's language versions.",
    "В кластере hreflang нет ссылки на саму страницу. Без self-ссылки кластер невалиден целиком.":
        "The hreflang cluster has no link to the page itself. Without a "
        "self-reference the whole cluster is invalid.",
    "Добавь в кластер ссылку на саму страницу: без self-ссылки кластер невалиден целиком.":
        "Add a link to the page itself into the cluster: without a self-reference the "
        "whole cluster is invalid.",
    "Односторонняя связь hreflang: обратной ссылки нет. Google отбрасывает такую связь, а не учитывает частично.":
        "A one-way hreflang link: there is no link back. Google discards such a link "
        "rather than counting it partly.",
    "Сделай связь взаимной: односторонняя отбрасывается целиком, а не учитывается частично.":
        "Make the link reciprocal: a one-way link is discarded entirely, not counted "
        "in part.",
    "Код языка в hreflang неверен — частая подмена языка страной, — или адрес альтернативы в форме, которой сборка не отдаёт.":
        "The hreflang language code is wrong — usually a country code where a "
        "language belongs — or an alternate address is in a form the build does not "
        "serve.",
    "Поправь код языка: чаще всего вместо языка написана страна. Адрес альтернативы пиши так же, как canonical версии: /de/a/ для de/a/index.html, /de/a.html для de/a.html.":
        "Fix the language code: usually a country has been written where a language "
        "belongs. Write the alternate address exactly as the version's canonical: "
        "/de/a/ for de/a/index.html, /de/a.html for de/a.html.",
    "Альтернатива указывает на страницу, которой нет среди разобранных — взаимность не проверить.":
        "The alternate points at a page that is not among the parsed ones — "
        "reciprocity cannot be checked.",
    "Убери из кластера адреса, которых нет среди страниц сайта, или исправь их. Сейчас кластер ссылается в пустоту, и поисковик вправе не считать его вовсе.":
        "Remove the addresses that are not among the site's pages from the cluster, "
        "or correct them. Right now the cluster points at nothing, and a search "
        "engine is entitled to disregard it entirely.",
    "Код в self-ссылке не совпадает с lang страницы.":
        "The code in the self-reference does not match the page's lang.",
    "Приведи объявленный язык в соответствие с языком текста. Пока они расходятся, поисковик показывает страницу не тем читателям — и считает это правильным результатом.":
        "Bring the declared language in line with the language the text is written "
        "in. While they disagree, the engine shows the page to the wrong readers — "
        "and counts that as a correct result.",
    "Версии кластера противоречат друг другу: один код у двух адресов или разные коды у одного.":
        "The versions of a cluster contradict each other: one code for two addresses, "
        "or different codes for one.",
    "Оставь у каждого кода один адрес и называй каждую версию одним и тем же кодом на всех страницах кластера.":
        "Keep one address per code, and call each version by the same code on every "
        "page of the cluster.",
    "Адреса в hreflang записаны без схемы и хоста.":
        "hreflang addresses are written without a scheme and host.",
    "Пиши в href альтернатив полный адрес: схему, хост и путь.":
        "Write the full address in each alternate's href: scheme, host and path.",
    "lang страницы говорит одно, а текст написан другим письмом: поисковик и экранный диктор поймут язык неверно.":
        "The page's lang says one thing and the text is written in another script: "
        "search engines and screen readers will get the language wrong.",
    "Поставь в шаблоне <html lang> по языку текста. На многоязычном сайте бери его из данных страницы, а не из общего шаблона.":
        "Set <html lang> in the template to the language of the text. On a "
        "multilingual site take it from the page's data, not from the shared "
        "template.",
    "Текст страницы на другом языке, чем её lang: тело страницы не переведено.":
        "The page's text is in a different language than its lang: the page body was "
        "not translated.",
    "Переведи тело страницы или закрой её от индекса, пока перевода нет: непереведённая страница в кластере hreflang выдаётся там, где читатель ждёт свой язык.":
        "Translate the page body, or close it from the index until there is a "
        "translation: an untranslated page in an hreflang cluster is served where the "
        "reader expects their own language.",
    "Страница на арабском, фарси, урду или иврите без dir=\"rtl\": текст выведен слева направо.":
        "An Arabic, Persian, Urdu or Hebrew page without dir=\"rtl\": the text is laid "
        "out left to right.",
    "Поставь в шаблоне <html lang=\"ar\" dir=\"rtl\"> (для фарси, урду и иврита — их lang). На двуязычном сайте бери dir из языка страницы, а отступы задавай логическими свойствами CSS (margin-inline-start), а не left/right.":
        "Put <html lang=\"ar\" dir=\"rtl\"> in the template (for Persian, Urdu and "
        "Hebrew, their lang). On a bilingual site take dir from the page's language, "
        "and set spacing with logical CSS properties (margin-inline-start) rather "
        "than left/right.",
    "Цена или процент в переводе не совпадает с оригиналом: читатель этой версии видит другую цифру.":
        "A price or percentage in the translation differs from the original: readers "
        "of this version see another number.",
    "Сверь цифру перевода с оригиналом и с данными: обычно перевод сделан со старой версии страницы или число переписано вручную. Цифры в переводах лучше подставлять из тех же данных, что и в оригинале.":
        "Check the translated number against the original and the data: usually the "
        "translation was made from an older version of the page or the number was "
        "retyped by hand. Fill numbers in translations from the same data as the "
        "original.",
    "Canonical ведёт на другую языковую версию — это отменяет hreflang.":
        "The canonical points at another language version — that cancels hreflang.",
    "Верни canonical на саму страницу: сейчас он уводит на другой язык и отменяет hreflang.":
        "Point the canonical back at the page itself: right now it leads to another "
        "language and cancels hreflang.",
    "Альтернатива закрыта от индексации или отдаёт canonical другой странице.":
        "The alternate is closed to indexing, or its canonical points elsewhere.",
    "Открой страницу-альтернативу для индексации или убери её из кластера: закрытая цель ослабляет весь кластер.":
        "Open the alternate page for indexing or drop it from the cluster: a blocked "
        "target weakens the whole cluster.",
    "Шаблон печатает один и тот же кластер hreflang на всех страницах — связей между версиями нет.":
        "The template prints the same hreflang cluster on every page — there are no "
        "links between the versions.",
    "Шаблон печатает кластер главной на каждой странице. Кластер должен собираться из переводов ЭТОЙ страницы.":
        "The template prints the home page's cluster on every page. The cluster has "
        "to be built from the translations of THIS page.",
    "Ссылки hreflang стоят в <body>: поисковики читают их только из <head>, и версии не связаны.":
        "hreflang links sit in <body>: search engines read them only from <head>, so "
        "the versions are not linked.",
    "Перенеси <link rel=\"alternate\" hreflang> в <head> шаблона: компонент, который выводит переключатель языков в теле страницы, — не место для разметки альтернатив.":
        "Move <link rel=\"alternate\" hreflang> into the template's <head>: the "
        "component that renders the language switcher in the page body is not the "
        "place for alternates markup.",
    "Ни один подзаголовок не сформулирован как вопрос. Это эвристика из корреляционных исследований, а не требование поисковика: вопросы в подзаголовках упрощают цитирование, но переписывать под них живой текст не обязательно.":
        "Not a single subheading is phrased as a question. This is a heuristic from "
        "correlation studies, not a search engine requirement: question subheadings "
        "make a page easier to quote, but there is no need to rewrite good text "
        "around them.",
    "Переформулируй часть подзаголовков как вопросы: формат «вопрос → ответ» цитируется заметно чаще.":
        "Reword some of the subheadings as questions: the question → answer shape is "
        "quoted noticeably more often.",
    "Не нашлось ни одного абзаца.":
        "No paragraph was found.",
    "Начни страницу абзацем, который отвечает на её запрос. Сейчас на ней нет ничего, что можно процитировать как ответ.":
        "Open the page with a paragraph that answers its own query. As it stands "
        "there is nothing on it that can be quoted as an answer.",
    "Первый абзац слишком короткий для самостоятельного ответа.":
        "The first paragraph is too short to stand as an answer.",
    "Расширь первый абзац до самостоятельного ответа.":
        "Expand the opening paragraph into an answer that stands on its own.",
    "Первый абзац длинноват для цитирования. Это эвристика, а не правило поисковика: ИИ-ответы чаще берут короткий самостоятельный ответ, но длинный абзац их не запрещает.":
        "The first paragraph is a bit long to quote. This is a heuristic, not a "
        "search engine rule: AI answers more often lift a short self-contained "
        "answer, but a long paragraph does not rule a page out.",
    "Сократи первый абзац: длинный блок не цитируют целиком.":
        "Shorten the opening paragraph: a long block does not get quoted whole.",
    "Первый абзац — разгон, а не ответ. Именно первый абзац цитируют ИИ-поиск и блок быстрых ответов.":
        "The first paragraph is a run-up, not an answer. The first paragraph is "
        "exactly what AI search and the featured-answer block quote.",
    "Убери разгон из первого абзаца: он должен быть прямым ответом на запрос. Именно его цитируют.":
        "Cut the run-up from the opening paragraph: it should be a direct answer to "
        "the query. That paragraph is the one that gets quoted.",
    "Блок JSON-LD не парсится — для поисковика его нет.":
        "The JSON-LD block does not parse — for a search engine it does not exist.",
    "Почини JSON-LD: сейчас он не парсится, и для поисковика его нет.":
        "Fix the JSON-LD: it does not parse, so as far as a search engine is "
        "concerned it is not there.",
    "В блоке JSON-LD нет @type.":
        "The JSON-LD block has no @type.",
    "Добавь `@type` в блок JSON-LD. Без него разметка разбирается, но не значит ничего.":
        "Add `@type` to the JSON-LD block. Without it the markup parses and means "
        "nothing.",
    "В разметке FAQ есть вопросы, которых нет на странице. Это риск ручных санкций.":
        "The FAQ markup contains questions that are not on the page. That risks a "
        "manual action.",
    "Убери из разметки FAQ вопросы, которых нет на странице, или добавь их в текст. Разметка, не совпадающая со страницей, — риск санкций.":
        "Remove from the FAQ markup any question that is not on the page, or add it "
        "to the text. Markup that does not match the page risks a penalty.",
    "Разметка называет цену, рейтинг или число отзывов, которых нет в видимом тексте. Google требует, чтобы структурированные данные повторяли страницу.":
        "The markup names a price, a rating or a review count the visible text does "
        "not show. Google requires structured data to repeat the page.",
    "Бери числа разметки из того же поля строки данных, что и текст страницы. Если на странице цены нет — убери её и из разметки, а не наоборот.":
        "Take the markup's numbers from the same field of the data row as the page "
        "text. If the page shows no price, remove it from the markup too, not the "
        "other way round.",
    "Микроданные или RDFa называют цену, которой нет в видимом тексте: значение стоит в атрибуте content, и видит его только поисковик. Google требует, чтобы структурированные данные повторяли страницу.":
        "Microdata or RDFa names a price the visible text does not show: the value "
        "sits in a content attribute that only search engines read. Google requires "
        "structured data to repeat the page.",
    "Подставляй в content у itemprop=\"price\" то же поле, что выводится текстом рядом. Если цены на странице нет — убери её и из разметки, а не наоборот.":
        "Fill the content of itemprop=\"price\" from the same field that is printed as "
        "text beside it. If the page shows no price, remove it from the markup too, "
        "not the other way round.",
    "Не указан автор или организация.":
        "No author or organisation is given.",
    "Укажи автора или организацию.":
        "Name an author or an organisation.",
    "Нет машиночитаемой даты.":
        "No machine-readable date.",
    "Добавь машиночитаемую дату — в JSON-LD или фронтматтер.":
        "Add a machine-readable date — in JSON-LD or in the front matter.",
    "В robots.txt закрыт краулер ИИ-поисковика.":
        "robots.txt blocks an AI-search crawler.",
    "Реши сознательно, нужен ли этот краулер, и открой его в robots.txt, если нужен.":
        "Decide deliberately whether you want this crawler, and open it up in "
        "robots.txt if you do.",
    "В robots.txt закрыт YandexAdditional: материалы сайта не попадут в ответы Алисы AI.":
        "robots.txt blocks YandexAdditional: the site's material will not reach Alice "
        "AI's answers.",
    "Если ответы Алисы AI нужны, убери `Disallow` из группы `User-agent: YandexAdditional` в robots.txt. Если запрет сознательный, оставь его и добавь находку в `ignore`.":
        "If Alice AI's answers matter, remove the `Disallow` from the `User-agent: "
        "YandexAdditional` group in robots.txt. If the block is deliberate, keep it "
        "and add the finding to `ignore`.",
    "Строка Content-Signal в robots.txt просит не брать материалы сайта в ответы ИИ (ai-input=no).":
        "A Content-Signal line in robots.txt asks not to use the site's content in AI "
        "answers (ai-input=no).",
    "Реши сознательно, нужны ли ответы ИИ: если нужны — убери `ai-input=no` из строки Content-Signal (для запрета обучения достаточно `ai-train=no`). Если строку дописывает Cloudflare, это настройка Security → Settings → AI Crawler and Agent access policies.":
        "Decide deliberately whether you want AI answers: if you do, remove "
        "`ai-input=no` from the Content-Signal line (`ai-train=no` is enough to opt "
        "out of training). If Cloudflare adds the line, it is the Security → Settings "
        "→ AI Crawler and Agent access policies setting.",
    "Строка Content-Signal в robots.txt просит не строить по сайту поисковый индекс (search=no).":
        "A Content-Signal line in robots.txt asks not to build a search index from "
        "the site (search=no).",
    "Поставь в строке Content-Signal `search=yes`. Если запрет задуман для ИИ, оставь `ai-train=no` (обучение) или `ai-input=no` (ответы ИИ). Если строку дописывает Cloudflare, это настройка Security → Settings → AI Crawler and Agent access policies, а не файл проекта.":
        "Set `search=yes` in the Content-Signal line. If the opt-out is meant for AI, "
        "keep `ai-train=no` (training) or `ai-input=no` (AI answers). If Cloudflare "
        "adds the line, it is the Security → Settings → AI Crawler and Agent access "
        "policies setting, not a project file.",
    "Страница цен, а цен в исходном HTML нет: таблицу тарифов рисует скрипт или она картинкой. ИИ-поиск возьмёт цены с чужих сайтов.":
        "A pricing page with no prices in its raw HTML: a script draws the plan "
        "table, or it is an image. AI search will take prices from other sites.",
    "Отдай цены в серверном HTML текстом: сумма, валюта и срок оплаты у каждого тарифа. Переключатель «месяц/год» и калькулятор могут остаться скриптом, но хотя бы одна цена тарифа должна стоять в разметке, а не в картинке и не в JSON для скрипта.":
        "Serve prices as text in the server HTML: amount, currency and billing period "
        "for every plan. The monthly/yearly toggle and the calculator can stay in a "
        "script, but at least one price per plan has to be in the markup, not in an "
        "image and not in JSON for a script.",
    "robots.txt закрывает сайт целиком.":
        "robots.txt blocks the whole site.",
    "Убери `Disallow: /` — сейчас сайт закрыт от всех поисковиков.":
        "Remove `Disallow: /` — right now the site is closed to every search engine.",
    "robots.txt не пускает поисковик на эту страницу: она есть в сборке и, скорее всего, в sitemap, но текст её прочитан не будет.":
        "robots.txt does not let the search engine into this page: it is in the build "
        "and most likely in the sitemap, but its text will not be read.",
    "Найди правило Disallow, которое закрывает этот раздел, и реши: если раздел должен быть в поиске — убери правило; если нет — убери страницы из sitemap и поставь на них noindex (его поисковик увидит, только если обход разрешён).":
        "Find the Disallow rule that closes this section and decide: if the section "
        "belongs in search, remove the rule; if not, take the pages out of the "
        "sitemap and put noindex on them (the engine sees it only if crawling is "
        "allowed).",
    "В robots.txt нет строки Sitemap.":
        "robots.txt has no Sitemap line.",
    "Добавь строку `Sitemap:` в robots.txt.":
        "Add a `Sitemap:` line to robots.txt.",
    "robots.txt не прочитался — проверь путь в --robots.":
        "robots.txt could not be read — check the path in --robots.",
    "Положи robots.txt в корень сайта или укажи путь к нему через --robots. Пока файла нет, проверки доступа краулеров не сделаны — это не значит, что доступ открыт.":
        "Put robots.txt in the site root, or pass its path with --robots. While the "
        "file is missing, the crawler-access checks have not run — which does not "
        "mean access is open.",
    "robots.txt не проверялся.":
        "robots.txt was not checked.",
    "Создай robots.txt: без него нельзя ни закрыть лишнее, ни указать sitemap.":
        "Create a robots.txt: without one you can neither close anything off nor "
        "point at a sitemap.",
    "Почти у всех адресов sitemap один и тот же lastmod — дата сборки, а не правки. Поисковик перестаёт верить этим датам.":
        "Almost every address in the sitemap has the same lastmod: the build date, "
        "not an edit. Search engines stop trusting these dates.",
    "Бери lastmod из даты правки страницы — коммита файла, поля `updated` во фронтматтере или хэша текста (`indexgap sitemap` делает так), а не из времени сборки. Не знаешь дату честно — лучше не ставь lastmod вовсе.":
        "Take lastmod from the date the page was edited (the file's commit, an "
        "`updated` front-matter field, or a text hash, which is what `indexgap "
        "sitemap` does), not from the build time. If you cannot know the date "
        "honestly, leave lastmod out.",
    "У рынка проекта есть поисковик с долей от 10%, а данных по нему в прогоне нет.":
        "A project market has a search engine with a share of 10% or more, and the "
        "run has no data for it.",
    "Подключи сайт к консоли этого поисковика, выгрузи страницы и передай выгрузку в doctor через --indexed (например --indexed yandex=webmaster.csv). Какие консоли нужны рынкам проекта, печатает `indexgap markets`.":
        "Add the site to that search engine's console, export the pages and pass the "
        "export to doctor with --indexed (for example --indexed "
        "yandex=webmaster.csv). `indexgap markets` prints which consoles the "
        "project's markets need.",
    "На языке части страниц сайта пакет не может подтвердить ИИ-ответы Google (AI Overviews, AI Mode).":
        "For the language of some of the site's pages the package cannot confirm "
        "Google's AI answers (AI Overviews, AI Mode).",
    "Открой справку Google об AI Overviews и AI Mode и проверь, есть ли там этот язык. Нет — ИИ-ответов Google на нём не будет, и силы лучше вложить в обычную выдачу и в поисковики, где этот язык обслуживается. Есть — добавь находку в `ignore`.":
        "Open Google's help pages on AI Overviews and AI Mode and check whether the "
        "language is listed. If it is not, there are no Google AI answers in it, and "
        "the effort is better spent on regular results and on search engines that "
        "serve the language. If it is, add the finding to `ignore`.",
    "Индекс проекта красный: нет ни одного подтверждённого факта доступа к нему, или его бот закрыт.":
        "A project index is red: not one confirmed fact of access to it, or its bot "
        "is blocked.",
    "Закрой первый недостающий факт из строки индекса в `indexgap engines`: открой бота в robots.txt и в защите CDN, подключи консоль и передай выгрузку через --indexed, принеси логи (--logs или --visits). Один индекс покрывает все свои интерфейсы: какие — печатает `indexgap markets`.":
        "Close the first missing fact in the index's row of `indexgap engines`: open "
        "the bot in robots.txt and in the CDN protection, connect the console and "
        "pass its export with --indexed, bring logs (--logs or --visits). One index "
        "covers all of its interfaces: `indexgap markets` prints which.",
    "Ответы ИИ-интерфейсов этих индексов не замерены: цитируют ли сайт, не видно.":
        "The AI interfaces of these indexes are not measured: whether they cite the "
        "site is not visible.",
    "Замерь ответы интерфейсов этих индексов: `indexgap cite --send` с ключом провайдера или `indexgap cite --import-answers` с ответами, собранными в приложениях, и передай результат в `indexgap engines --cite`.":
        "Measure the answers of these indexes' interfaces: `indexgap cite --send` "
        "with a provider key or `indexgap cite --import-answers` with answers collected in "
        "the apps, and pass the result to `indexgap engines --cite`.",
    "У проекта не настроен IndexNow: нет ключа в indexgap.json или файла ключа в сборке.":
        "The project has no IndexNow set up: no key in indexgap.json or no key file "
        "in the build.",
    "Запусти `indexgap indexnow setup` в проекте (или `--portfolio portfolio.json` для всех сразу): он создаст ключ, положит файл ключа в каталог публикации и запишет ключ в indexgap.json. После деплоя проверь, что /<ключ>.txt открывается на сайте, и отправляй изменения `indexgap indexnow push --changed --send`.":
        "Run `indexgap indexnow setup` in the project (or `--portfolio "
        "portfolio.json` for all of them): it makes a key, writes the key file to the "
        "publish directory and records the key in indexgap.json. After the deploy, "
        "check that /<key>.txt opens on the site, and send changes with `indexgap "
        "indexnow push --changed --send`.",
    "Китайская страница тянет ресурсы с хостов, которые из материкового Китая не загружаются.":
        "A Chinese page pulls resources from hosts that do not load from mainland "
        "China.",
    "Шрифты, скрипты аналитики и капчу отдавай со своего домена или с CDN, который работает в Китае; видео — с китайской площадки или своим файлом. Страница не должна ждать хост, который не ответит.":
        "Serve fonts, analytics scripts and the captcha from your own domain or from "
        "a CDN that works in China; video from a Chinese platform or as your own "
        "file. The page must not wait for a host that will not answer.",
    "Сайт на хостинге, который не гарантирует доступность из материкового Китая.":
        "The site is on hosting that does not guarantee availability from mainland "
        "China.",
    "Проверь «抓取诊断» (диагностику обхода) в Baidu Search Resource Platform до вложений в китайский контент. Не проходит — подними статическое зеркало в Гонконге или Сингапуре на своём домене.":
        "Run “抓取诊断” (crawl diagnosis) in Baidu Search Resource Platform before "
        "investing in Chinese content. If it fails — set up a static mirror in Hong "
        "Kong or Singapore on your own domain.",
    "Сайт не подтверждён в Baidu Search Resource Platform.":
        "The site is not verified in Baidu Search Resource Platform.",
    "Подтверди сайт в Baidu Search Resource Platform: meta baidu-site-verification в <head> главной или файл baidu_verify_*.html в корне сайта.":
        "Verify the site in Baidu Search Resource Platform: a baidu-site-verification "
        "meta tag in the <head> of the home page or a baidu_verify_*.html file at the "
        "site root.",
    "Китайская версия многоязычного сайта не связана hreflang с другими языками.":
        "The Chinese version of a multilingual site is not linked to the other "
        "languages with hreflang.",
    "Свяжи китайскую версию hreflang со всеми языковыми версиями страницы (zh-CN, zh-TW — отдельными кодами) и поставь ей <html lang> с тем же кодом.":
        "Link the Chinese version with hreflang to every language version of the page "
        "(zh-CN and zh-TW as separate codes) and give it an <html lang> with the same "
        "code.",
    "robots.txt не пускает Baiduspider на страницы для Китая.":
        "robots.txt keeps Baiduspider out of the pages for China.",
    "Убери правило Disallow, которое закрывает Baiduspider (или `*`) для китайских страниц, если они должны быть в Baidu.":
        "Remove the Disallow rule that closes the Chinese pages to Baiduspider (or to "
        "`*`) if they are meant to be in Baidu.",
    "Браузер получает главную, а бот поисковика или ИИ — отказ или страницу проверки: его не пускает CDN или защита от ботов.":
        "The browser gets the home page and a search or AI bot gets a refusal or a "
        "challenge page: the CDN or bot protection is turning it away.",
    "Открой правила CDN и защиты от ботов (Cloudflare: Security → Bots и AI Crawl Control; Vercel: Firewall) и разреши этого бота — лучше по проверенному списку ботов, а не по User-Agent. Проверь потом по логам CDN, что настоящий бот получает 200.":
        "Open the CDN and bot-protection rules (Cloudflare: Security → Bots and AI "
        "Crawl Control; Vercel: Firewall) and allow this bot — preferably through the "
        "verified-bots list rather than by User-Agent. Then check in the CDN logs "
        "that the real bot gets 200.",
    "Страницу сайта ни бот ИИ-поиска, ни ассистент по запросу человека в выгрузке ни разу не получили.":
        "No AI-search bot and no assistant acting on a person's request ever received "
        "this page in the export.",
    "Проверь, что страница есть в sitemap и на неё ведут внутренние ссылки, что robots.txt и CDN пускают OAI-SearchBot, Claude-SearchBot и PerplexityBot (doctor --probe-bots), и что текст отдаётся в исходном HTML. Сообщи о странице через `indexgap indexnow push --source manifest`.":
        "Check that the page is in the sitemap and has internal links to it, that "
        "robots.txt and the CDN let OAI-SearchBot, Claude-SearchBot and PerplexityBot "
        "in (doctor --probe-bots), and that the text is in the source HTML. Announce "
        "the page with `indexgap indexnow push --source manifest`.",
    "Дата на странице прошла, а страница открыта для индексации. Поисковик показывает людям то, чего уже нет: закрой noindex, поставь редирект на актуальное или перепиши в отчёт о прошедшем.":
        "The date on the page has passed while the page stays open to indexing. The "
        "engine is showing people something that no longer exists: close it with "
        "noindex, redirect to the current one, or rewrite it as a report on what "
        "happened.",
    "Событие прошло, а страница открыта для индексации. Закрой noindex, поставь редирект на актуальное или перепиши в отчёт о прошедшем.":
        "The event is over and the page is still open to indexing. Close it with "
        "noindex, redirect to the current one, or rewrite it as a report on what "
        "happened.",
    "На странице идёт бессрочная серия событий, а рядом размечено прошедшее разовое событие: страница актуальна, но устаревшая дата вводит в заблуждение.":
        "The page runs an open-ended series of events, and next to it sits a past "
        "one-off event: the page is current, but the stale date misleads.",
    "Убери прошедшее разовое событие из JSON-LD и текста или перенеси его на страницу архива. Серию не трогай: она идёт, и страница нужна в индексе.":
        "Remove the past one-off event from the JSON-LD and the text, or move it to "
        "an archive page. Leave the series alone: it is running, and the page belongs "
        "in the index.",
    "Дата прошла, и страница уже закрыта от индексации — так и надо. Строка справочная.":
        "The date has passed and the page is already closed to indexing — as it "
        "should be. This line is informational.",
    "Реши, чем стала страница: архивом или невыполнимым обещанием. Архив пометь датой окончания прямо в тексте, обещание убери из индекса.":
        "Decide what the page has become: an archive or a promise it can no longer "
        "keep. Mark an archive with its end date in the text itself, and take the "
        "promise out of the index.",
    "В заголовке прошлый год: страница обещает свежесть, а выглядит заброшенной.":
        "A past year in the heading: the page promises freshness and looks abandoned.",
    "Убери год из шаблона заголовка или подставляй текущий из данных сборки. Если страница — история того года, поставь ей дату публикации.":
        "Drop the year from the heading template or fill in the current one from the "
        "build's data. If the page is that year's history, give it a publication "
        "date.",
    "Страница была в старой сборке и пропала из новой. Если она была открыта для индекса и редиректа на неё нет — на живом сайте по адресу с показами будет 404. Верни страницу или поставь 301 на ближайшую замену.":
        "The page was in the old build and is missing from the new one. If it was "
        "open to indexing and nothing redirects it, the live site will answer 404 at "
        "an address that had impressions. Bring the page back or add a 301 to the "
        "closest replacement.",
    "Верни страницу в сборку или поставь 301 с её адреса на ближайшую по смыслу страницу. Редирект на главную не годится: поисковик считает его тем же 404.":
        "Put the page back into the build, or add a 301 from its address to the "
        "closest page by meaning. A redirect to the home page will not do: search "
        "engines treat it as the same 404.",
    "Страница была открыта для индекса и закрылась: появился noindex, canonical стал вести на другую страницу или она стала черновиком. Если это сделал шаблон — закроется весь раздел.":
        "The page was open to indexing and is now closed: noindex appeared, the "
        "canonical points to another page, or it became a draft. If the template did "
        "this, the whole section closes.",
    "Найди, что закрыло страницу: noindex, canonical на другую страницу, черновик или правило перезаписи. Если закрывать не собирались — верни как было до выкладки; если это шаблон — поправь шаблон.":
        "Find what closed the page: noindex, a canonical to another page, a draft "
        "flag or a rewrite rule. If closing it was not intended, revert it before the "
        "release; if the template did it, fix the template.",
    "Страница пропала или стала заглушкой, но адрес переведён редиректом — посетители и вес уйдут по нему. Проверь, что цель редиректа существует.":
        "The page is gone or became a stub, but the address is redirected — visitors "
        "and link equity follow it. Make sure the redirect target exists.",
    "Открой цель редиректа и убедись, что она есть в новой сборке и отвечает на тот же запрос, что и старая страница.":
        "Open the redirect target and make sure it exists in the new build and "
        "answers the same query as the old page.",
    "title, H1 или description поменялись у многих страниц одного шаблона сразу — это правка шаблона. Убедись, что она намеренная: поисковик переоценит все эти страницы.":
        "title, H1 or description changed on many pages of one template at once — a "
        "template change. Make sure it is intended: the engine will re-evaluate all "
        "these pages.",
    "Проверь на двух-трёх страницах шаблона, что новые title, H1, description или форма адреса — намеренные. Если адреса поменялись, поставь 301 со старых адресов на новые.":
        "Check on two or three pages of the template that the new title, H1, "
        "description or URL form is intended. If the addresses changed, add 301s from "
        "the old addresses to the new ones.",
    "Текст сократился больше чем вдвое. Обычно это поломка генератора или данных, а не правка редактора.":
        "The text shrank by more than half. Usually that is a broken generator or "
        "dataset, not an editor's change.",
    "Сравни старую и новую страницу. Если текст пропал из-за пустой строки датасета или сломанного шаблона — почини генерацию и пересобери; если сократили намеренно — проверь, что ответ на запрос остался.":
        "Compare the old and the new page. If the text is gone because of an empty "
        "dataset row or a broken template, fix the generation and rebuild; if it was "
        "cut on purpose, check that the answer to the query is still there.",
    "Появился запрет сниппета: страница останется в индексе, но пропадёт из ответов ИИ-поиска и расширенной выдачи.":
        "A snippet ban appeared: the page stays indexed but disappears from AI-search "
        "answers and rich results.",
    "Убери nosnippet (или data-nosnippet с основного текста), если запрет не нужен по закону или договору: без сниппета страницу не процитирует ни выдача, ни ИИ-ответ.":
        "Remove nosnippet (or data-nosnippet from the main text) unless the ban is "
        "required by law or contract: without a snippet neither the results page nor "
        "an AI answer can quote the page.",
    "Страница была закрыта от индекса и открылась.":
        "The page was closed to indexing and is now open.",
    "Убедись, что страницу открыли намеренно и она готова к индексу: не черновик, не дубль, есть в sitemap.":
        "Make sure the page was opened on purpose and is ready for the index: not a "
        "draft, not a duplicate, listed in the sitemap.",
    "Новые страницы по шаблонам адресов.":
        "New pages by URL template.",
    "Проверь новые шаблоны адресов: страницы есть в sitemap, на них ведут ссылки с хабов, и они не дублируют уже опубликованные.":
        "Check the new URL templates: the pages are in the sitemap, hubs link to "
        "them, and they do not duplicate pages already published.",
    "Находка `check`, которой в старой сборке не было.":
        "A `check` finding that the old build did not have.",
    "Почини находку так же, как в `indexgap check`: открой её код в наряде `indexgap repair` — новая сборка не должна приносить новых проблем.":
        "Fix the finding as you would in `indexgap check`: look its code up in the "
        "`indexgap repair` brief — a new build should not bring new problems.",
    "Форма заявки без поля «Откуда вы о нас узнали?»: переходы из ИИ-ассистентов без referrer в аналитике выглядят прямыми заходами.":
        "A lead form without a “How did you hear about us?” field: visits from AI "
        "assistants that carry no referrer look like direct visits in analytics.",
    "Добавь в форму заявки необязательное поле «Откуда вы о нас узнали?» с вариантами ChatGPT, Perplexity, Google AI, Алиса, Claude и «другое». Готовый HTML печатает `indexgap analytics --form`; ответы сводите с каналом «AI» в GA4 и сегментом Метрики.":
        "Add an optional “How did you hear about us?” field to the lead form with "
        "ChatGPT, Perplexity, Google AI, Alice, Claude and “other”. `indexgap "
        "analytics --form` prints the HTML; read the answers next to the “AI” channel "
        "in GA4 and the Metrica segment.",
    "В истории домена страницы-дорвеи: заголовки из повторов и перечней ключей.":
        "The domain's history has doorway pages: titles made of repeats and keyword "
        "lists.",
    "Не покупай: прошлый дорвей тянет за собой и ссылки, и историю, которые придётся отмывать дольше, чем растить новый домен.":
        "Do not buy: a former doorway brings links and a history that take longer to "
        "clean up than growing a new domain.",
    "В истории домена казино, фарма, взрослый контент или микрозаймы — вне ниши проекта.":
        "The domain's history has casino, pharma, adult or payday-loan content "
        "outside the project's niche.",
    "Не покупай: новая тема на домене с историей казино или фармы — ровно пример злоупотребления истёкшими доменами из правил Google.":
        "Do not buy: a new topic on a domain with a casino or pharma history is "
        "exactly the expired domain abuse example in Google's policies.",
    "В истории домена главная со множеством ссылок на посторонние сайты — след PBN.":
        "In the domain's history the homepage links to many unrelated sites — a PBN "
        "trace.",
    "Открой снимки сам: ссылки на десятки посторонних сайтов с главной — обычно сеть сайтов для продажи ссылок. Если так — не покупай.":
        "Open the snapshots yourself: a homepage linking to dozens of unrelated sites "
        "is usually a network built to sell links. If so, do not buy.",
    "Язык сайта на домене менялся.":
        "The language of the site on the domain changed.",
    "Проверь по снимкам, когда сменился владелец; ссылки и репутация до смены к твоей теме и языку не относятся.":
        "Use the snapshots to see when the owner changed; links and reputation from "
        "before the change do not belong to your topic and language.",
    "Домен стоял на парковке или продавался.":
        "The domain was parked or for sale.",
    "Парковка после истечения — обычное дело; смотри снимки до неё.":
        "Parking after expiry is common; look at the snapshots before it.",
    "Тема прошлого сайта почти не совпадает с темой проекта.":
        "The topic of the former site barely matches the project's topic.",
    "Не рассчитывай на прошлое домена: тему не продолжить. Покупай, только если нравится имя, и строй сайт как новый.":
        "Do not count on the domain's past: the topic cannot be continued. Buy it "
        "only for the name, and build the site as a new one.",
    "В архиве долгий провал: домен мог простаивать или сменить владельца.":
        "A long gap in the archive: the domain may have lapsed or changed hands.",
    "Посмотри снимки до и после провала: другой сайт после него — другая история, прежние ссылки к нему не относятся.":
        "Look at the snapshots before and after the gap: a different site after it is "
        "a different history, and the old links do not belong to it.",
    "Анкоры входящих ссылок — казино, фарма, взрослый контент вне ниши проекта.":
        "Anchors of inbound links are casino, pharma or adult terms outside the "
        "project's niche.",
    "Не покупай или будь готов отклонить эти ссылки: анкоры не по нише — след прошлой ссылочной манипуляции.":
        "Do not buy, or be ready to disavow these links: off-niche anchors are a "
        "trace of past link manipulation.",
    "Всплеск новых ссылок за месяц, в разы выше обычного.":
        "A spike of new links in one month, several times the usual.",
    "Открой ссылки этого месяца в выгрузке: всплеск — часто купленные или автоматические ссылки. Не покупай, пока не ясно, откуда они.":
        "Open that month's links in the export: a spike is often bought or automated "
        "links. Do not buy until you know where they came from.",
    "CTR ниже медианы самого сайта для этой позиции: сниппет собирает меньше кликов, чем соседи.":
        "CTR below the site's own median for this position: the snippet gets fewer "
        "clicks than its neighbours.",
    "Открой страницу из ctr_targets.csv и перепиши title и description так, чтобы они прямо отвечали на запрос: что человек получит, цена, срок или год, если они важны. Проверь, что поисковик показывает твой title, а не переписанный. Через две-три недели сравни окна: `indexgap ctr-gap … --compare ДАТА_ПРАВКИ`.":
        "Open the page from ctr_targets.csv and rewrite the title and description so "
        "they answer the query directly: what the reader gets, the price, the term or "
        "the year if they matter. Check that the search engine shows your title "
        "rather than a rewritten one. Two or three weeks later compare the windows: "
        "`indexgap ctr-gap … --compare EDIT_DATE`.",
    "В выдаче по запросу есть AI Overview: низкий CTR не обязательно вина сниппета.":
        "The results page for the query has an AI Overview: low CTR is not "
        "necessarily the snippet's fault.",
    "Сниппет здесь вторичен: над ссылками стоит ответ AI Overview. Сделай страницу источником, который этот ответ цитирует, — прямой ответ в первом абзаце и факты текстом, — и не меряй её CTR кривой обычной выдачи.":
        "The snippet matters less here: an AI Overview answer sits above the links. "
        "Make the page a source worth quoting in that answer — a direct answer in the "
        "first paragraph and the facts as text — and do not judge its CTR by the "
        "curve of ordinary results.",
    "Вопрос без бренда называет бренд: он меряет только то, знает ли ИИ имя.":
        "A discovery prompt names the brand: it only measures whether AI knows the "
        "name.",
    "Перепиши вопрос без названия бренда или поставь ему branded=1: тогда он пойдёт только в сверку фактов.":
        "Rewrite the prompt without the brand name, or set branded=1 so that it goes "
        "to the facts check only.",
    "В вопросе словами покупателя стоит слово категории.":
        "A buyer-words prompt contains a category word.",
    "Перепиши вопрос словами покупателя: задача или боль вместо названия категории («клиенты платят с опозданием», а не «программа для счетов»).":
        "Rewrite the prompt in buyer words: the job or the pain instead of the "
        "category name (“clients pay late”, not “invoicing software”).",
    "Вопросов словами покупателя меньше трети набора.":
        "Fewer than a third of the prompts are in buyer words.",
    "Допиши вопросы словами покупателя, пока их не станет хотя бы треть: каждый вопрос категории — ещё раз словами покупателя.":
        "Add buyer-words prompts until they are at least a third: each category "
        "prompt once more in buyer words.",
    "Вопросов без бренда меньше двадцати: доли слишком шумные.":
        "Fewer than twenty discovery prompts: the rates are too noisy.",
    "Доведи набор до 20–30 вопросов без бренда, сохранив пропорции типов.":
        "Bring the set to 20–30 discovery prompts, keeping the proportions of the "
        "types.",
    "Два почти одинаковых вопроса в наборе.":
        "Two near-identical prompts in the set.",
    "Оставь один из двух вопросов или поменяй во втором тип, персону или страну.":
        "Keep one of the two prompts, or change the type, persona or country of the "
        "second.",
    "Ответы рекомендуют бренд, которого нет в brand.json.":
        "The answers recommend a brand that is not in brand.json.",
    "Добавь бренд в competitors в brand.json (с доменом и псевдонимами) и повтори разбор.":
        "Add the brand to competitors in brand.json (with its domain and aliases) and "
        "score again.",
    "На вопрос ни один ответ не рекомендует никого.":
        "No answer to the prompt recommends anyone.",
    "Опубликуй самый ясный ответ на этот вопрос: страница, озаглавленная точным вопросом покупателя, с прямым ответом в первом абзаце.":
        "Publish the clearest answer to this question: a page titled with the buyer's "
        "exact question, with a direct answer in the first paragraph.",
    "Ответ ссылается на ваш сайт, но бренд не называет.":
        "The answer cites your site but does not name the brand.",
    "Открой процитированную страницу и начни её с того, кто вы, для кого и сколько стоите: страницу уже берут источником, но не находят в ней повода назвать вас.":
        "Open the cited page and start it with who you are, who it is for and what it "
        "costs: the page is already used as a source but gives no reason to name you.",
    "Доля рекомендаций, в которых процитирована ваша же страница.":
        "The share of recommendations in which your own page is cited.",
    "Если доля высокая, добивайся упоминаний на сторонних страницах, которые цитируют ответы (`--targets`): рекомендации, которые держатся только на своём сайте, легко теряются.":
        "If the share is high, work on mentions on the third-party pages the answers "
        "cite (`--targets`): recommendations that rest only on your own site are "
        "easily lost.",
    "ИИ называет о бренде цену или процент, которых нет на сайте.":
        "AI states a price or percentage about the brand that is not on the site.",
    "Исправь источник, на который сослался ответ: свою устаревшую страницу поправь, у чужой страницы сравнения попроси исправить цифру. На своём сайте держи цену текстом на странице цен, а не картинкой.":
        "Fix the source the answer cited: correct your own outdated page, and ask the "
        "owner of a third-party comparison page to correct the figure. On your site, "
        "keep the price as text on the pricing page, not in an image.",
    "Профиль бренда на сторонней площадке говорит о нём не то, что brand.json.":
        "A profile of the brand on a third-party site says something other than "
        "brand.json.",
    "Исправь факт в профиле на площадке (или в brand.json, если устарел он): ИИ-ответ собирает «кто вы» из таких профилей и повторит то, что там написано.":
        "Correct the fact in the profile on that site (or in brand.json, if that is "
        "the stale one): an AI answer builds who you are from such profiles and "
        "repeats what they say.",
    "Домена нет в последнем индексе Common Crawl.":
        "The domain is not in the latest Common Crawl index.",
    "Проверь, что robots.txt и CDN пускают CCBot и отдают ему 200, а страницы есть в sitemap; новый домен попадает в обход не сразу — повтори проверку после следующего обхода.":
        "Check that robots.txt and the CDN let CCBot in and answer it with 200, and "
        "that the pages are in the sitemap; a new domain is not crawled at once, so "
        "check again after the next crawl.",
    "На ключевой карте рынка проекта у бренда нет карточки.":
        "The brand has no listing on a key map of the project's market.",
    "Заведи карточку в кабинете этой карты (Google Business Profile, Яндекс Бизнес, 2ГИС, Naver Smart Place…), пройди проверку владельца и впиши адрес карточки в profiles в brand.json.":
        "Create the listing in this map's owner console (Google Business Profile, "
        "Yandex Business, 2GIS, Naver Smart Place…), complete the owner verification "
        "and add the listing address to profiles in brand.json.",
    "Ссылка на сайт из карточки на карте без меток UTM.":
        "The website link in a map listing has no UTM tags.",
    "Поставь в ссылку на сайт в карточке метки UTM — например utm_source=google-maps&utm_medium=maps&utm_campaign=listing — и добавь канал «Maps» из `indexgap analytics` в GA4.":
        "Add UTM tags to the website link in the listing — for example "
        "utm_source=google-maps&utm_medium=maps&utm_campaign=listing — and add the "
        "\"Maps\" channel from `indexgap analytics` to GA4.",
    "Нет страницы типа, который сайты этого бизнеса обычно держат (цены, документация, доставка…).":
        "A page type that sites of this kind of business usually have is missing "
        "(pricing, docs, shipping…).",
    "Сделай страницу этого типа с отдельным адресом и ссылкой из меню или подвала: цены — с ценами текстом, сравнение — с именем конкурента в заголовке, документацию — открытой для индексации. Если тип бизнесу не нужен, прими находку через ignore.":
        "Make a page of this type with its own address and a link from the menu or "
        "the footer: pricing with the prices as text, a comparison with the rival's "
        "name in the heading, docs open for indexing. If the business does not need "
        "the type, accept the finding through ignore.",
    "Цены на странице тарифов только текстом: нет Offer с price в разметке.":
        "Prices on the pricing page are text only: no Offer with a price in the "
        "markup.",
    "Добавь на страницу цен JSON-LD: Product или SoftwareApplication с offers (Offer или AggregateOffer) — price, priceCurrency и название тарифа, — те же цифры, что в тексте.":
        "Add JSON-LD to the pricing page: Product or SoftwareApplication with offers "
        "(Offer or AggregateOffer) — price, priceCurrency and the plan name — the "
        "same numbers as the text.",
    "Страница сравнения не называет конкурента из своего адреса ни в title, ни в H1.":
        "A comparison page does not name the rival from its address in the title or "
        "the H1.",
    "Назови конкурента в title и H1 так, как его ищут: «Lumenly vs Keystone», «Альтернативы Keystone».":
        "Name the rival in the title and the H1 the way people search for it: "
        "“Lumenly vs Keystone”, “Keystone alternatives”.",
    "Карточка товара без Product/Offer или без цены, валюты, наличия в разметке.":
        "A product page without Product/Offer markup, or without price, currency or "
        "availability in it.",
    "Добавь в шаблон карточки JSON-LD Product: name, image и offers с price, priceCurrency и availability — из тех же данных, что видимый текст, — или передай товары фидом Merchant Center.":
        "Add JSON-LD Product to the product template: name, image and offers with "
        "price, priceCurrency and availability, from the same data as the visible "
        "text — or submit the products in a Merchant Center feed.",
    "Статья без max-image-preview:large: крупную картинку в Discover это правило и разрешает.":
        "An article without max-image-preview:large: this rule is what allows a large "
        "image in Discover.",
    "Добавь в шаблон статьи <meta name=\"robots\" content=\"max-image-preview:large\"> и крупную картинку (от 1200 px по ширине).":
        "Add <meta name=\"robots\" content=\"max-image-preview:large\"> to the article "
        "template and a large image (at least 1200 px wide).",
    "У местного бизнеса нет разметки LocalBusiness с названием и адресом.":
        "A local business has no LocalBusiness markup with a name and an address.",
    "Добавь JSON-LD LocalBusiness (или подтип: Dentist, Plumber, Restaurant…) с name, address, telephone и openingHoursSpecification — теми же, что на картах.":
        "Add JSON-LD LocalBusiness (or a subtype: Dentist, Plumber, Restaurant…) with "
        "name, address, telephone and openingHoursSpecification — the same as on the "
        "maps.",
    "Сайт приложения не ссылается ни на App Store, ни на Google Play.":
        "An app's website links neither to the App Store nor to Google Play.",
    "Поставь на главную и в подвал ссылки на страницу приложения в App Store (apps.apple.com) и Google Play (play.google.com/store/apps).":
        "Link the app's App Store page (apps.apple.com) and Google Play page "
        "(play.google.com/store/apps) from the home page and the footer.",
    "Есть ссылка на App Store, но нет Smart App Banner (apple-itunes-app).":
        "There is an App Store link but no Smart App Banner (apple-itunes-app).",
    "Добавь в <head> страниц <meta name=\"apple-itunes-app\" content=\"app-id=ID_ПРИЛОЖЕНИЯ\">.":
        "Add <meta name=\"apple-itunes-app\" content=\"app-id=YOUR_APP_ID\"> to the "
        "<head> of the pages.",
    "Страница вакансии без JobPosting, без его обязательных свойств или закрытая вакансия без validThrough в прошлом.":
        "A job page without JobPosting, without its required properties, or a closed "
        "job without a past validThrough.",
    "Размечай JSON-LD JobPosting каждую вакансию на её собственной странице: title, description, datePosted, hiringOrganization и jobLocation (для удалённой работы — applicantLocationRequirements и jobLocationType TELECOMMUTE). Закрытую вакансию сними (404/410), убери с неё разметку или поставь validThrough прошедшей датой.":
        "Mark up each job with JSON-LD JobPosting on its own page: title, "
        "description, datePosted, hiringOrganization and jobLocation (for remote "
        "work, applicantLocationRequirements and jobLocationType TELECOMMUTE). Take a "
        "closed job down (404/410), remove its markup or set validThrough to a past "
        "date.",
    "Видеоплеер на странице без VideoObject или VideoObject без name, thumbnailUrl, uploadDate.":
        "A video player on the page without VideoObject, or VideoObject without name, "
        "thumbnailUrl, uploadDate.",
    "Добавь на страницу с плеером JSON-LD VideoObject: name, thumbnailUrl, uploadDate (ISO 8601 с часовым поясом) и contentUrl (файл видео) или embedUrl (адрес плеера), а не адрес страницы.":
        "Add JSON-LD VideoObject to the page with the player: name, thumbnailUrl, "
        "uploadDate (ISO 8601 with a time zone) and contentUrl (the video file) or "
        "embedUrl (the player address), not the address of the page.",
    "Новостной sitemap нарушает правила Google или у издания его нет.":
        "The news sitemap breaks Google's rules, or a publisher has none.",
    "Держи отдельный новостной sitemap: в каждом <url> один <news:news> с <news:publication> (name как в Google News, language — код ISO 639), <news:publication_date> в формате W3C и <news:title>; только статьи последних двух дней, не больше 1000 записей на файл. Объяви его в robots.txt и Search Console.":
        "Keep a separate news sitemap: one <news:news> in each <url> with "
        "<news:publication> (name as in Google News, language as an ISO 639 code), "
        "<news:publication_date> in W3C format and <news:title>; articles of the last "
        "two days only, at most 1,000 entries per file. Declare it in robots.txt and "
        "Search Console.",
    "Карточки товаров без условий возврата и доставки ни в Offer, ни на уровне организации.":
        "Product pages without return and shipping conditions, neither in the Offer "
        "nor at the organization level.",
    "Опиши общие условия на уровне организации: Organization (или OnlineStore) с hasMerchantReturnPolicy (MerchantReturnPolicy: applicableCountry и returnPolicyCategory или merchantReturnLink) и hasShippingService (ShippingService с shippingConditions) — или в Offer каждой карточки: hasMerchantReturnPolicy и shippingDetails. Либо задай их в Merchant Center.":
        "Describe the conditions once for the organization: Organization (or "
        "OnlineStore) with hasMerchantReturnPolicy (MerchantReturnPolicy: "
        "applicableCountry and returnPolicyCategory, or merchantReturnLink) and "
        "hasShippingService (ShippingService with shippingConditions) — or in the "
        "Offer of each product: hasMerchantReturnPolicy and shippingDetails. Or set "
        "them in Merchant Center.",
    'Первый ответ одинаков у многих страниц: меняется только название.':
        'The first answer is the same on many pages: only the name changes.',
    'Начни ответ с того, что верно только для этой страницы: числа, срока, условия или «да/нет» из её строки данных. Проверка простая: замени название — если ответ остался верным, он ничего не говорит об этой странице.':
        'Open the answer with something true of this page only: a number, a deadline, a condition or a yes/no from its data row. A simple test: swap the name — if the answer is still true, it says nothing about this page.',
}
