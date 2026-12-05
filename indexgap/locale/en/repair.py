# -*- coding: utf-8 -*-
"""repair — наряды на починку, English.

Императив здесь важнее гладкости: это задание, которое человек или агент
берёт в работу. «Consider revising» — не задание.
"""

MESSAGES = {
    # ── что делать: сверка с датасетом ────────────────────────────────────────
    "Найди это число в строке датасета. Если его там нет — убери утверждение целиком или замени на то, что есть в данных. Не подбирай похожее число: страница про визы с выдуманным сроком — это вред человеку, а не недобор трафика.":
        "Find this number in the dataset row. If it is not there, drop the claim "
        "entirely or replace it with something the data does contain. Do not pick "
        "a similar-looking number: a visa page with an invented processing time "
        "harms the reader, it is not merely lost traffic.",
    "Просмотри эти числа глазами. Часть — обычная речь, часть — выдумка. Оставь только то, что можешь подтвердить.":
        "Read these numbers with your own eyes. Some are ordinary turns of "
        "phrase, some are invented. Keep only what you can confirm.",
    "Удали блок брифа или TODO из файла.":
        "Delete the brief block or the TODO from the file.",
    "Допиши страницу и убери `status: draft` из фронтматтера. Пока метка стоит, страница не попадёт ни в sitemap, ни в IndexNow.":
        "Finish the page and remove `status: draft` from the front matter. While "
        "the mark is there, the page goes into neither the sitemap nor IndexNow.",

    # ── что делать: индексация ────────────────────────────────────────────────
    "Убери мета-тег robots или заголовок X-Robots-Tag, если закрытие от индексации не было задумано. Если было — оставь и не трогай эту находку.":
        "Remove the robots meta tag or the X-Robots-Tag header if closing this page off was not intended. If "
        "it was, leave it and ignore this finding.",
    "Убери `nosnippet` или `max-snippet:0`: без права на сниппет страница не попадёт ни в расширенную выдачу, ни в ответы ИИ-поиска.":
        "Remove `nosnippet` or `max-snippet:0`: without the right to a snippet the "
        "page reaches neither rich results nor AI answers.",
    "Проверь шаблон: canonical должен указывать на саму страницу. Сейчас она отдаёт вес другой и выпадает из индекса.":
        "Check the template: the canonical must point at the page itself. Right "
        "now it hands its weight to another page and drops out of the index.",
    "Пиши ссылку в той форме, в какой страница лежит в сборке: тот же регистр букв, /about/ для about/index.html, /faq.html или /faq для faq.html. Если хостинг сам перенаправляет эту форму — добавь правило в _redirects, netlify.toml или vercel.json, и находка уйдёт.":
        "Write the link in the form the page has in the build: the same letter case, /about/ for about/index.html, /faq.html or /faq for faq.html. If the host redirects that form itself, add the rule to _redirects, netlify.toml or vercel.json and the finding goes away.",
    "Пиши canonical в той форме, в какой страница лежит в сборке: /about/ для about/index.html, /about.html или /about для about.html — обычно это настройка trailingSlash генератора. Если хостинг отдаёт эту форму сам — cleanUrls или trailingSlash в vercel.json, правило в _redirects или netlify.toml, — находка уйдёт.":
        "Write the canonical in the form the page has in the build: /about/ for about/index.html, /about.html or /about for about.html — usually this is the generator's trailingSlash setting. If the host serves that form itself — cleanUrls or trailingSlash in vercel.json, a rule in _redirects or netlify.toml — the finding goes away.",
    "Веди заглушку не на главную, а на страницу, которая заменила старую по смыслу. Если редирект на главную поставил шаблон на страницы с текстом, найди в шаблоне meta refresh и убери его.":
        "Point the stub at the page that replaced the old one in meaning, not at "
        "the home page. If a template put the redirect to the home page on pages "
        "with text, find the meta refresh in the template and remove it.",
    "Найди, откуда шаблон берёт адреса этих картинок: файл переименован, не скопирован в сборку или путь записан от другой папки. Положи файл в сборку или исправь путь.":
        "Find where the template takes these image addresses from: the file was renamed, not copied into the build, or the path is written from another folder. Put the file into the build or fix the path.",
    "Ссылки ведут на страницы, которых нет в сборке. Найди, откуда шаблон берёт эти адреса, и либо убери ссылку, либо сгенерируй страницу. Если сервер перенаправляет эти адреса — проверь, что перенаправление действительно есть.":
        "The links point at pages the build does not have. Find where the "
        "template takes these addresses from, and either remove the link or "
        "generate the page. If the server redirects these addresses, check that "
        "the redirect really exists.",
    "Найди, откуда приходит пустое значение: строка датасета без поля, опечатка в имени переменной шаблона или поле, которое генератор не подставляет. Почини данные или шаблон и пересобери — править готовую страницу бесполезно, следующая сборка вернёт шов.":
        "Find where the empty value comes from: a dataset row missing the field, a typo in a template variable, or a field the generator does not fill. Fix the data or the template and rebuild — editing the built page is useless, the next build brings the seam back.",
    "Перегенерируй или перепиши этот текст. В конвейере отбрасывай ответы модели с отказом или вступлением до того, как они попадут в шаблон.":
        "Regenerate or rewrite this text. In the pipeline, drop model replies that refuse or open with a preamble before they reach the template.",
    "Перепечатай слово в одной раскладке. Если такие слова приходят из данных, проверяй колонки на смесь алфавитов до генерации.":
        "Retype the word in one keyboard layout. If such words come from the data, check the columns for mixed alphabets before generating.",
    "Преобразуй Markdown в HTML до публикации или убери разметку из текста. В конвейере прогоняй ответы модели через рендер Markdown, а не вставляй их в шаблон как есть.":
        "Convert the Markdown to HTML before publishing, or remove the markup from the text. In the pipeline, render a model's reply as Markdown instead of pasting it into the template as is.",
    "Найди шаг конвейера, где UTF-8 читается как Latin-1 или cp1252 (обычно импорт CSV или ответ API), и укажи кодировку явно. Пересобери страницы.":
        "Find the pipeline step where UTF-8 is read as Latin-1 or cp1252 (usually a CSV import or an API response) and set the encoding explicitly. Rebuild the pages.",
    "Найди правило Disallow, которое закрывает этот раздел, и реши: если раздел должен быть в поиске — убери правило; если нет — убери страницы из sitemap и поставь на них noindex (его поисковик увидит, только если обход разрешён).":
        "Find the Disallow rule that closes this section and decide: if the section belongs in search, remove the rule; if not, take the pages out of the sitemap and put noindex on them (the engine sees it only if crawling is allowed).",
    "Хаб, листинг и главная ценны ссылками, а не словами: закрывать их нельзя. Страницу строки наполни фактами из её строки данных; если фактов нет — спроси, нужна ли эта страница. Порог — `checks.thin_words` в indexgap.json: понижай его, только если этот тип контента законно короткий, а не дописывай воду.":
        "A hub, a listing or the home page is valuable for its links, not its words: never close them. Fill a row's page with facts from its data row; if there are none, ask whether the page should exist. The threshold is `checks.thin_words` in indexgap.json: lower it only if this content type is legitimately short, and do not pad the text.",
    "Это собранный файл: правка в нём пропадёт при следующей сборке. Чини источник — шаблон, строку данных или генератор — и пересобери. Путь показывает, какой шаблон и какая строка дали эту страницу.":
        "This is a built file: an edit in it is lost on the next build. Fix the source — the template, the data row or the generator — and rebuild. The path shows which template and which row produced this page.",
    "Проверить результат (после пересборки, если страницы собираются):":
        "Check the result (after rebuilding, if the pages are built):",
    "страница не сопоставлена со строкой датасета — её числа НЕ проверялись. Если это страница строки, назови строку: `keyword:` во фронтматтере или <meta name=\"keyword\"> в шаблоне":
        "the page is not matched to a dataset row — its numbers were NOT checked. If it is a row's page, name the row: `keyword:` in the front matter or <meta name=\"keyword\"> in the template",
    "Что делать: страницы на разных языках совпадают текстом — перевод не сделан. Переведи каждую версию. Canonical на одну из них выбросит языковую версию из поиска.":
        "What to do: pages in different languages share their text — the translation was not done. Translate each version. A canonical to one of them would drop a language version from search.",
    "Что делать: страницы собраны из разных строк датасета — дублирует их шаблон, а не интент. Чини шаблон: больше данных своей строки, разделы, которые зависят от данных. Склеивать их canonical'ом нельзя — пропадут настоящие страницы.":
        "What to do: the pages are built from different dataset rows — the template duplicates them, not the intent. Fix the template: more of each row's own data, sections that depend on the data. Never merge them with a canonical — real pages would disappear.",
    "Что делать: выбери одну страницу как основную и разведи остальные по разным интентам — у каждой должен быть свой вопрос, на который она отвечает. Если развести нечем — это один интент: убери лишнюю строку из датасета (её покажет `indexgap plan`) или поставь с остальных страниц canonical на основную.":
        "What to do: choose one page as the main one and move the rest to different intents — each needs its own question to answer. If there is nothing to separate them with, it is one intent: remove the extra row from the dataset (`indexgap plan` shows it) or point the others' canonical at the main page.",
    "Обычные ссылки на соседние страницы и хабы оставь: ссылка не делает страницы разными, но и не вредит им.":
        "Keep the ordinary links to neighbouring pages and hubs: a link does not make pages different, but it does not hurt them either.",
    "Страницы группы (наибольшее совпадение с другой страницей группы):":
        "Pages of the group (the highest similarity to another page of the group):",
    "Бери числа разметки из того же поля строки данных, что и текст страницы. Если на странице цены нет — убери её и из разметки, а не наоборот.":
        "Take the markup's numbers from the same field of the data row as the page text. If the page shows no price, remove it from the markup too, not the other way round.",
    "Подставляй в content у itemprop=\"price\" то же поле, что выводится текстом рядом. Если цены на странице нет — убери её и из разметки, а не наоборот.":
        "Fill the content of itemprop=\"price\" from the same field that is printed as text beside it. If the page shows no price, remove it from the markup too, not the other way round.",
    "Пусть шаблон раздела выводит ссылки на все страницы раздела — списком, по алфавиту или с пагинацией. Ссылки только из sitemap и случайных блоков «похожие» не в счёт.":
        "Make the section template link to every page of the section — as a list, alphabetically or with pagination. Links only from the sitemap and stray \"related\" blocks do not count.",
    "Убери год из шаблона заголовка или подставляй текущий из данных сборки. Если страница — история того года, поставь ей дату публикации.":
        "Drop the year from the heading template or fill in the current one from the build's data. If the page is that year's history, give it a publication date.",
    "Своди title и H1 к одному обещанию: пусть оба берут главный запрос строки, а бренд остаётся в хвосте title.":
        "Make the title and the H1 one promise: both take the row's main query, and the brand stays at the end of the title.",
    "Добавь в шаблон og:title и og:image — картинку страницы или раздела, не логотип на все страницы.":
        "Add og:title and og:image to the template — an image of the page or the section, not one logo for every page.",
    "Добавь в шаблон <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">.":
        "Add <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"> to the template.",
    "Найди, что раздувает HTML: встроенные данные для гидратации, inline-SVG, огромные таблицы. Вынеси их в отдельные файлы или разбей страницу.":
        "Find what inflates the HTML: embedded hydration data, inline SVG, huge tables. Move them to separate files or split the page.",
    "Сожми картинки и отдай WebP или AVIF; для превью — отдельные уменьшенные копии.":
        "Compress the images and serve WebP or AVIF; make separate small copies for previews.",
    "Свяжи страницы со строками: добавь в датасет колонку slug или url с адресом страницы, или пиши ключ строки в `keyword:` во фронтматтере, или <meta name=\"keyword\"> в шаблоне.":
        "Bind pages to rows: add a slug or url column with the page address to the dataset, or write the row key into `keyword:` in the front matter, or <meta name=\"keyword\"> in the template.",
    "Поставь ссылки на эту страницу с хабовых страниц раздела. Анкор — описательный, не «подробнее».":
        "Link to this page from the section's hub pages. Make the anchor "
        "descriptive, not “read more”.",
    "Добавь путь от главной: страница есть в sitemap, но краулер до неё не доходит.":
        "Add a path from the home page: the page is in the sitemap, but a crawler "
        "never reaches it.",
    "Подними страницу выше в структуре или дай на неё ссылку с более близкой к главной.":
        "Move the page higher in the structure, or link to it from a page closer "
        "to the home page.",

    # ── что делать: текст ─────────────────────────────────────────────────────
    "Добавь то, что отличает эту страницу от соседних: конкретику из её строки данных. Шаблонного текста должно стать меньше, чем своего.":
        "Add what makes this page different from its neighbours: the specifics "
        "from its own data row. There should end up being less boilerplate than "
        "text of its own.",
    "Поменяй структуру заголовков под данные этой строки. Одинаковый скелет на всех страницах читается как штамповка.":
        "Change the heading structure to follow this row's data. The same skeleton "
        "on every page reads as stamped out.",
    "Перепиши первый абзац так, чтобы он отвечал на запрос именно этой страницы.":
        "Rewrite the opening paragraph so that it answers this page's query in "
        "particular.",
    "Добавь title.": "Add a title.",
    "Удлини title до рекомендованного диапазона.":
        "Lengthen the title into the recommended range.",
    "Сократи title: в выдаче он обрежется.":
        "Shorten the title: it will be truncated in the results.",
    "Добавь meta description.": "Add a meta description.",
    "Приведи description к рекомендованной длине.":
        "Bring the description to the recommended length.",
    "Добавь H1 — по нему поисковик определяет тему страницы.":
        "Add an H1 — it is what tells a search engine the page's topic.",
    "Оставь один H1, остальные понизь до H2.":
        "Keep one H1 and demote the rest to H2.",
    "Добавь структуру заголовков.": "Add a heading structure.",
    "Сделай title уникальным: сейчас он совпадает с другими страницами, и в выдаче они склеятся.":
        "Make the title unique: right now it matches other pages, and the results "
        "will collapse them together.",
    "Сделай description уникальным.": "Make the description unique.",
    "Замени анкоры на описательные: из ссылки должно быть понятно, куда она ведёт.":
        "Replace the anchors with descriptive ones: the link should say where it "
        "leads.",
    "Почини сам файл — кодировку или фронтматтер. Пока он читается неверно, остальные находки на нём недостоверны.":
        "Fix the file itself — its encoding or its front matter. While it is read "
        "wrongly, every other finding on it is unreliable.",
    "Событие прошло, а страница открыта для индексации. Закрой noindex, поставь редирект на актуальное или перепиши в отчёт о прошедшем.":
        "The event is over and the page is still open to indexing. Close it with "
        "noindex, redirect to the current one, or rewrite it as a report on what "
        "happened.",
    "Нужен серверный рендеринг или пререндер: краулеры ИИ-поиска не исполняют JavaScript. Это правится в сборке сайта, а не в тексте страницы.":
        "This needs server-side rendering or prerendering: AI-search crawlers do "
        "not execute JavaScript. It is fixed in the site's build, not in the "
        "page's text.",

    # ── что делать: попасть в ответ ───────────────────────────────────────────
    "Убери разгон из первого абзаца: он должен быть прямым ответом на запрос. Именно его цитируют.":
        "Cut the run-up from the opening paragraph: it should be a direct answer "
        "to the query. That paragraph is the one that gets quoted.",
    "Расширь первый абзац до самостоятельного ответа.":
        "Expand the opening paragraph into an answer that stands on its own.",
    "Сократи первый абзац: длинный блок не цитируют целиком.":
        "Shorten the opening paragraph: a long block does not get quoted whole.",
    "Переформулируй часть подзаголовков как вопросы: формат «вопрос → ответ» цитируется заметно чаще.":
        "Reword some of the subheadings as questions: the question → answer shape "
        "is quoted noticeably more often.",
    "Разбей длинные абзацы подзаголовками.":
        "Break the long paragraphs up with subheadings.",
    "Добавь списки или таблицы: структурные элементы повышают шанс попасть в ответ.":
        "Add lists or tables: structural elements raise the chance of making it "
        "into an answer.",
    "Добавь машиночитаемую дату — в JSON-LD или фронтматтер.":
        "Add a machine-readable date — in JSON-LD or in the front matter.",
    "Укажи автора или организацию.": "Name an author or an organisation.",
    "Почини JSON-LD: сейчас он не парсится, и для поисковика его нет.":
        "Fix the JSON-LD: it does not parse, so as far as a search engine is "
        "concerned it is not there.",
    "Убери из разметки FAQ вопросы, которых нет на странице, или добавь их в текст. Разметка, не совпадающая со страницей, — риск санкций.":
        "Remove from the FAQ markup any question that is not on the page, or add "
        "it to the text. Markup that does not match the page risks a penalty.",
    "Добавь alt изображениям.": "Add alt text to the images.",

    # ── что делать: языковые версии ───────────────────────────────────────────
    "Добавь в кластер ссылку на саму страницу: без self-ссылки кластер невалиден целиком.":
        "Add a link to the page itself into the cluster: without a self-reference "
        "the whole cluster is invalid.",
    "Сделай связь взаимной: односторонняя отбрасывается целиком, а не учитывается частично.":
        "Make the link reciprocal: a one-way link is discarded entirely, not "
        "counted in part.",
    "Шаблон печатает кластер главной на каждой странице. Кластер должен собираться из переводов ЭТОЙ страницы.":
        "The template prints the home page's cluster on every page. The cluster "
        "has to be built from the translations of THIS page.",
    "Верни canonical на саму страницу: сейчас он уводит на другой язык и отменяет hreflang.":
        "Point the canonical back at the page itself: right now it leads to "
        "another language and cancels hreflang.",
    "Добавь альтернативы для языковых версий этой страницы.":
        "Declare alternates for this page's language versions.",
    "Поправь код языка: чаще всего вместо языка написана страна. Адрес альтернативы пиши так же, как canonical версии: /de/a/ для de/a/index.html, /de/a.html для de/a.html.":
        "Fix the language code: usually a country has been written where a "
        "language belongs. Write the alternate address exactly as the version's "
        "canonical: /de/a/ for de/a/index.html, /de/a.html for de/a.html.",

    # ── что делать: сайт целиком ──────────────────────────────────────────────
    "Убери `Disallow: /` — сейчас сайт закрыт от всех поисковиков.":
        "Remove `Disallow: /` — right now the site is closed to every search "
        "engine.",
    "Реши сознательно, нужен ли этот краулер, и открой его в robots.txt, если нужен.":
        "Decide deliberately whether you want this crawler, and open it up in "
        "robots.txt if you do.",
    "Добавь строку `Sitemap:` в robots.txt.":
        "Add a `Sitemap:` line to robots.txt.",
    "Положи robots.txt в корень сайта или укажи путь к нему через --robots. Пока файла нет, проверки доступа краулеров не сделаны — это не значит, что доступ открыт.":
        "Put robots.txt in the site root, or pass its path with --robots. While "
        "the file is missing, the crawler-access checks have not run — which does "
        "not mean access is open.",
    "Создай robots.txt: без него нельзя ни закрыть лишнее, ни указать sitemap.":
        "Create a robots.txt: without one you can neither close anything off nor "
        "point at a sitemap.",

    # ── тело наряда ───────────────────────────────────────────────────────────
    "Починка шаблона": "Fixing the template",
    "Починка на уровне сайта": "Fixing the site as a whole",
    "Группа почти-дублей №{a0}": "Near-duplicate group no. {a0}",
    "Починка страницы": "Fixing one page",
    "Что делать:": "What to do:",
    "Эти находки срабатывают почти на всех страницах. Это свойство шаблона, а не список страниц: правится один раз в шаблоне и исчезает везде.":
        "These findings fire on nearly every page. That is a property of the "
        "template, not a list of pages: fix it once in the template and it "
        "disappears everywhere.",
    "Свойства сайта, а не отдельных страниц: robots.txt, разметка, связи языковых версий.":
        "Properties of the site rather than of any one page: robots.txt, markup, "
        "the links between language versions.",
    "{a0} страниц почти совпадают друг с другом. Поисковик оставит в индексе одну.":
        "{a0} pages nearly coincide with one another. A search engine will keep "
        "one of them in the index.",
    "Файл: `{a0}`": "File: `{a0}`",
    "Адрес: {a0}": "Address: {a0}",
    "Что не так:": "What is wrong:",
    "Данные строки датасета — единственный источник чисел для этой страницы:":
        "The dataset row — the only source of numbers for this page:",
    "Чему страница должна удовлетворять после починки:":
        "What the page has to satisfy once fixed:",
    "профиль: {a0}": "profile: {a0}",
    "объём основного текста: не меньше {a0} слов":
        "body text: at least {a0} words",
    "title {a0}–{a1} знаков ширины, description {a2}–{a3}":
        "title {a0}–{a1} display columns, description {a2}–{a3}",
    "похожесть с соседними страницами ниже {a0:.2f}":
        "similarity to neighbouring pages below {a0:.2f}",
    "ни одного числа, которого нет в строке датасета":
        "not a single number that is absent from the dataset row",
    "Ничего не выдумывать. Если данных нет, раздел не пишем.":
        "Invent nothing. If the data is not there, the section is not written.",
    "не указан каталог для нарядов": "no directory given for the briefs",

    # ── вывод команды ─────────────────────────────────────────────────────────
    "наряды на починку: находки проверки — заданиями рядом со страницами":
        "repair briefs: the check's findings as work orders beside the pages",
    "куда класть наряды": "where to put the briefs",
    "сколько нарядов на страницы выписать: сначала самые тяжёлые. 0 — все":
        "how many page briefs to write: the heaviest first. 0 means all of them",
    "семантика (CSV или XLSX): её строки попадают в наряд как единственный источник чисел":
        "the keyword set (CSV or XLSX): its rows go into the brief as the only "
        "source of numbers",
    "действительно создать файлы; без него — пробный прогон":
        "actually create the files; without it this is a dry run",
    "\nНарядов: {a0}": "\nBriefs: {a0}",
    "  шаблон — 1 наряд вместо находок почти на всех страницах":
        "  the template — 1 brief instead of findings on nearly every page",
    "  сайт целиком — 1 наряд: robots.txt, разметка, языковые версии":
        "  the site as a whole — 1 brief: robots.txt, markup, language versions",
    "  групп почти-дублей — {a0}: чинятся группой, поштучно нельзя":
        "  near-duplicate groups — {a0}: fixed as a group, never one at a time",
    "  страниц — {a0}": "  pages — {a0}",
    " (запишем {a0} самых тяжёлых)": " (writing the {a0} heaviest)",
    "\nЧинить нечего: ни одной находки, на которую выписывается наряд.":
        "\nNothing to fix: not one finding that a brief is written for.",
    "\nЭто пробный прогон: ни одного файла не создано. Чтобы разложить наряды — добавь --write.":
        "\nThis was a dry run: not one file was created. To lay the briefs out, "
        "add --write.",
    "\nЗаписано в {a0}: {a1} файл(ов)": "\nWritten to {a0}: {a1} file(s)",
    "  не выписано на {a0} страниц(ы): предел --limit. Почини эти и прогони ещё раз — часть остальных уйдёт вместе с шаблоном.":
        "  {a0} page(s) got no brief: the --limit cap. Fix these, run again, and "
        "some of the rest will go away with the template.",
    "Наряды перезаписываются при каждом прогоне: это отчёт, а не исходник. Свои правки держи в страницах, а не в них.":
        "The briefs are overwritten on every run: they are a report, not a source "
        "file. Keep your own edits in the pages, not in them.",

    # ── находки, у которых наряд раньше выходил пустым ────────────────────────
    "Реши, что делать с группой целиком. Разные запросы (города, модели) — дай каждой странице свои данные из датасета: цены, адреса, отзывы, а не другое имя в том же тексте. Один запрос — оставь одну страницу и уведи остальные на неё редиректом. Одну страницу из группы починить нельзя.":
        "Decide what to do with the whole group. Different queries (cities, "
        "models): give each page its own data from the dataset — prices, "
        "addresses, reviews — not another name in the same text. One query: keep "
        "one page and redirect the rest to it. A single page out of the group "
        "cannot be fixed alone.",
    "Проверь, не выросли ли эти страницы из двух ключей с одним интентом. Если да — объединяй; если нет, добавь каждой то, чего нет у соседней.":
        "Check whether these pages grew out of two keywords with one "
        "intent. If they did, merge them; if not, give each of them what "
        "the other one has not got.",
    "Убери прошедшее разовое событие из JSON-LD и текста или перенеси его на страницу архива. Серию не трогай: она идёт, и страница нужна в индексе.":
        "Remove the past one-off event from the JSON-LD and the text, or move it to an archive page. Leave the series alone: it is running, and the page belongs in the index.",
    "Реши, чем стала страница: архивом или невыполнимым обещанием. Архив пометь датой окончания прямо в тексте, обещание убери из индекса.":
        "Decide what the page has become: an archive or a promise it can no "
        "longer keep. Mark an archive with its end date in the text itself, "
        "and take the promise out of the index.",
    "Убери из кластера адреса, которых нет среди страниц сайта, или исправь их. Сейчас кластер ссылается в пустоту, и поисковик вправе не считать его вовсе.":
        "Remove the addresses that are not among the site's pages from the "
        "cluster, or correct them. Right now the cluster points at nothing, "
        "and a search engine is entitled to disregard it entirely.",
    "Оставь у каждого кода один адрес и называй каждую версию одним и тем же кодом на всех страницах кластера.":
        "Keep one address per code, and call each version by the same code on "
        "every page of the cluster.",
    "Пиши в href альтернатив полный адрес: схему, хост и путь.":
        "Write the full address in each alternate's href: scheme, host and path.",
    "Приведи объявленный язык в соответствие с языком текста. Пока они расходятся, поисковик показывает страницу не тем читателям — и считает это правильным результатом.":
        "Bring the declared language in line with the language the text is "
        "written in. While they disagree, the engine shows the page to the "
        "wrong readers — and counts that as a correct result.",
    "Открой страницу-альтернативу для индексации или убери её из кластера: закрытая цель ослабляет весь кластер.":
        "Open the alternate page for indexing or drop it from the cluster: "
        "a blocked target weakens the whole cluster.",
    "Добавь `@type` в блок JSON-LD. Без него разметка разбирается, но не значит ничего.":
        "Add `@type` to the JSON-LD block. Without it the markup parses and "
        "means nothing.",
    "Начни страницу абзацем, который отвечает на её запрос. Сейчас на ней нет ничего, что можно процитировать как ответ.":
        "Open the page with a paragraph that answers its own query. As it "
        "stands there is nothing on it that can be quoted as an answer.",

    # ── главная-заглушка и запаркованные переводы ─────────────────────
    "Реши по каждому языку. Перевод готов — открой его: свой canonical и index. Не готов — держи закрытым, но убери hreflang и с него, и со ссылающихся на него страниц: сейчас сигналы спорят, и поисковик выбирает сам.":
        "Decide per language. If a translation is ready, open it: its own "
        "canonical and index. If it is not, keep it closed, but remove hreflang "
        "from it and from the pages that point at it: right now the signals "
        "contradict each other and the search engine picks for itself.",
    "Поставь в шаблоне <html lang> по языку текста. На многоязычном сайте бери его из данных страницы, а не из общего шаблона.":
        "Set <html lang> in the template to the language of the text. On a multilingual "
        "site take it from the page's data, not from the shared template.",
    'Замени заглушку в alt описанием того, что на картинке, — из данных строки, а не именем файла.':
        "Replace the placeholder alt with a description of what the image shows — from the row's data, not the file name.",
    'Переведи шаблон alt на язык страницы или собирай alt из данных строки на её языке.':
        "Translate the alt template into the page's language, or build the alt from the row's data in that language.",
    'Переведи тело страницы или закрой её от индекса, пока перевода нет: непереведённая страница в кластере hreflang выдаётся там, где читатель ждёт свой язык.':
        'Translate the page body, or close it from the index until there is a translation: an untranslated page in an hreflang cluster is served where the reader expects their own language.',
    'Сверь цифру перевода с оригиналом и с данными: обычно перевод сделан со старой версии страницы или число переписано вручную. Цифры в переводах лучше подставлять из тех же данных, что и в оригинале.':
        'Check the translated number against the original and the data: usually the translation was made from an older version of the page or the number was retyped by hand. Fill numbers in translations from the same data as the original.',
    'Дай страницам шаблона свои данные — числа, условия, примеры для каждой строки — а не только подставленное название. Правь общий текст, глядя на эту находку: каждая общая фраза приближает весь шаблон к порогу дубля.':
        "Give the template's pages their own data — numbers, conditions, examples for each row — not only a substituted name. Edit the shared text with this finding in view: every shared sentence moves the whole template closer to the duplicate threshold.",
    'Реши по ветке целиком. Закрытие задумано — убери эти страницы из sitemap и перелинковки, чтобы краулер не тратил на них обход. Не задумано — найди условие в шаблоне, которое ставит noindex этим веткам, и почини его один раз.':
        'Decide for the whole branch. If the closing is intended, take these pages out of the sitemap and the internal links so crawlers do not spend their visits on them. If not, find the template condition that sets noindex on these branches and fix it once.',
    'Перенеси <link rel="alternate" hreflang> в <head> шаблона: компонент, который выводит переключатель языков в теле страницы, — не место для разметки альтернатив.':
        'Move <link rel="alternate" hreflang> into the template\'s <head>: the component that renders the language switcher in the page body is not the place for alternates markup.',
    'Что делать: сначала реши, один ли это интент. Если страницы отвечают на разные запросы (город, модель, услуга) — дублирует их шаблон: дай каждой больше данных своей строки и разделы, которые от них зависят; canonical здесь спрятал бы настоящие страницы. Если интент один — оставь одну страницу основной, а с остальных поставь canonical на неё или убери лишнюю строку из датасета (её покажет `indexgap plan`).':
        "What to do: first decide whether this is one intent. If the pages target different queries (city, model, service), the template duplicates them: give each more of its own row's data and sections that depend on it; a canonical here would hide real pages. If it is one intent, keep one page as the main one and point the others' canonical at it, or remove the extra row from the dataset (`indexgap plan` shows it).",
    # 1.31
    "Отдай цены в серверном HTML текстом: сумма, валюта и срок оплаты у каждого тарифа. Переключатель «месяц/год» и калькулятор могут остаться скриптом, но хотя бы одна цена тарифа должна стоять в разметке, а не в картинке и не в JSON для скрипта.":
        "Serve prices as text in the server HTML: amount, currency and billing period for every plan. The monthly/yearly toggle and the calculator can stay in a script, but at least one price per plan has to be in the markup, not in an image and not in JSON for a script.",
    "Бери lastmod из даты правки страницы — коммита файла, поля `updated` во фронтматтере или хэша текста (`indexgap sitemap` делает так), а не из времени сборки. Не знаешь дату честно — лучше не ставь lastmod вовсе.":
        "Take lastmod from the date the page was edited (the file's commit, an `updated` front-matter field, or a text hash, which is what `indexgap sitemap` does), not from the build time. If you cannot know the date honestly, leave lastmod out.",
    'Поставь в строке Content-Signal `search=yes`. Если запрет задуман для ИИ, оставь `ai-train=no` (обучение) или `ai-input=no` (ответы ИИ). Если строку дописывает Cloudflare, это настройка Security → Settings → AI Crawler and Agent access policies, а не файл проекта.':
        'Set `search=yes` in the Content-Signal line. If the opt-out is meant for AI, keep `ai-train=no` (training) or `ai-input=no` (AI answers). If Cloudflare adds the line, it is the Security → Settings → AI Crawler and Agent access policies setting, not a project file.',
    'Реши сознательно, нужны ли ответы ИИ: если нужны — убери `ai-input=no` из строки Content-Signal (для запрета обучения достаточно `ai-train=no`). Если строку дописывает Cloudflare, это настройка Security → Settings → AI Crawler and Agent access policies.':
        'Decide deliberately whether you want AI answers: if you do, remove `ai-input=no` from the Content-Signal line (`ai-train=no` is enough to opt out of training). If Cloudflare adds the line, it is the Security → Settings → AI Crawler and Agent access policies setting.',
    "Открой справку Google об AI Overviews и AI Mode и проверь, есть ли там этот язык. Нет — ИИ-ответов Google на нём не будет, и силы лучше вложить в обычную выдачу и в поисковики, где этот язык обслуживается. Есть — добавь находку в `ignore`.":
        "Open Google's help pages on AI Overviews and AI Mode and check whether the language "
        "is listed. If it is not, there are no Google AI answers in it, and the effort is "
        "better spent on regular results and on search engines that serve the language. If "
        "it is, add the finding to `ignore`.",
    # ── что делать: сравнение двух сборок (`indexgap diff`) ────────────────────
    "Верни страницу в сборку или поставь 301 с её адреса на ближайшую по смыслу страницу. Редирект на главную не годится: поисковик считает его тем же 404.":
        "Put the page back into the build, or add a 301 from its address to the closest "
        "page by meaning. A redirect to the home page will not do: search engines treat it "
        "as the same 404.",
    "Открой цель редиректа и убедись, что она есть в новой сборке и отвечает на тот же запрос, что и старая страница.":
        "Open the redirect target and make sure it exists in the new build and answers the "
        "same query as the old page.",
    "Найди, что закрыло страницу: noindex, canonical на другую страницу, черновик или правило перезаписи. Если закрывать не собирались — верни как было до выкладки; если это шаблон — поправь шаблон.":
        "Find what closed the page: noindex, a canonical to another page, a draft flag or a "
        "rewrite rule. If closing it was not intended, revert it before the release; if the "
        "template did it, fix the template.",
    "Убери nosnippet (или data-nosnippet с основного текста), если запрет не нужен по закону или договору: без сниппета страницу не процитирует ни выдача, ни ИИ-ответ.":
        "Remove nosnippet (or data-nosnippet from the main text) unless the ban is required "
        "by law or contract: without a snippet neither the results page nor an AI answer can "
        "quote the page.",
    "Сравни старую и новую страницу. Если текст пропал из-за пустой строки датасета или сломанного шаблона — почини генерацию и пересобери; если сократили намеренно — проверь, что ответ на запрос остался.":
        "Compare the old and the new page. If the text is gone because of an empty dataset "
        "row or a broken template, fix the generation and rebuild; if it was cut on purpose, "
        "check that the answer to the query is still there.",
    "Проверь на двух-трёх страницах шаблона, что новые title, H1, description или форма адреса — намеренные. Если адреса поменялись, поставь 301 со старых адресов на новые.":
        "Check on two or three pages of the template that the new title, H1, description or "
        "URL form is intended. If the addresses changed, add 301s from the old addresses to "
        "the new ones.",
    "Почини находку так же, как в `indexgap check`: открой её код в наряде `indexgap repair` — новая сборка не должна приносить новых проблем.":
        "Fix the finding as you would in `indexgap check`: look its code up in the "
        "`indexgap repair` brief — a new build should not bring new problems.",
    "Убедись, что страницу открыли намеренно и она готова к индексу: не черновик, не дубль, есть в sitemap.":
        "Make sure the page was opened on purpose and is ready for the index: not a draft, "
        "not a duplicate, listed in the sitemap.",
    "Проверь новые шаблоны адресов: страницы есть в sitemap, на них ведут ссылки с хабов, и они не дублируют уже опубликованные.":
        "Check the new URL templates: the pages are in the sitemap, hubs link to them, and "
        "they do not duplicate pages already published.",
    "Поставь в шаблоне <html lang=\"ar\" dir=\"rtl\"> (для фарси, урду и иврита — их lang). На двуязычном сайте бери dir из языка страницы, а отступы задавай логическими свойствами CSS (margin-inline-start), а не left/right.":
        "Put <html lang=\"ar\" dir=\"rtl\"> in the template (for Persian, Urdu and Hebrew, "
        "their lang). On a bilingual site take dir from the page's language, and set "
        "spacing with logical CSS properties (margin-inline-start) rather than left/right.",
}
