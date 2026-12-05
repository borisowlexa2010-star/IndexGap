# -*- coding: utf-8 -*-
"""report — English. В основном это словарь кодов находок: он и есть язык,
на котором человек читает отчёт."""

MESSAGES = {
    # ── шаблоны страницы отчёта ───────────────────────────────────────────────
    '<!doctype html><!-- indexgap-report --><html lang="ru"><head><meta charset="utf-8">\n<meta name="viewport" content="width=device-width,initial-scale=1">\n<title>{a0}{a1}</title>\n<style>{a2}</style></head><body><div class="wrap">\n<h1>{a3}</h1>\n<p class="sub">{a4} · {a5} страниц · {a6}</p>\n\n{a7}\n\n<div class="cards">\n  <div class="card"><div class="n">{a8}</div><div class="l">страниц разобрано</div></div>\n  <div class="card"><div class="n bad">{a9}</div><div class="l">критично</div></div>\n  <div class="card"><div class="n warn">{a10}</div><div class="l">внимание</div></div>\n  <div class="card"><div class="n bad">{a11}</div><div class="l">сирот без входящих ссылок</div></div>\n  <div class="card"><div class="n bad">{a12}</div><div class="l">пар похожих страниц</div></div>\n</div>\n\n{a13}\n\n{a14}\n{a15}\n{a16}\n\n<h2>Все находки по причинам</h2>\n{a17}\n\n<h2>Похожие страницы</h2>\n<div class="scroll"><table><thead><tr><th>страница</th><th>похожа на</th>\n<th class="n">совпадение</th></tr></thead><tbody>{a18}</tbody></table></div>\n{a19}\n<p class="note">Совпадение выше порога означает, что поисковик, скорее всего, оставит\nв индексе одну страницу из пары. На конвейере это происходит, когда шаблон\nдаёт больше текста, чем подставляемые данные.</p>\n</div></body></html>':
        '<!doctype html><!-- indexgap-report --><html lang="en"><head><meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
        '<title>{a0}{a1}</title>\n<style>{a2}</style></head><body><div class="wrap">\n'
        '<h1>{a3}</h1>\n<p class="sub">{a4} · {a5} pages · {a6}</p>\n\n{a7}\n\n'
        '<div class="cards">\n'
        '  <div class="card"><div class="n">{a8}</div><div class="l">pages parsed</div></div>\n'
        '  <div class="card"><div class="n bad">{a9}</div><div class="l">critical</div></div>\n'
        '  <div class="card"><div class="n warn">{a10}</div><div class="l">warnings</div></div>\n'
        '  <div class="card"><div class="n bad">{a11}</div><div class="l">orphans with no inbound links</div></div>\n'
        '  <div class="card"><div class="n bad">{a12}</div><div class="l">pairs of similar pages</div></div>\n'
        '</div>\n\n{a13}\n\n{a14}\n{a15}\n{a16}\n\n<h2>Every finding by cause</h2>\n{a17}\n\n'
        '<h2>Similar pages</h2>\n'
        '<div class="scroll"><table><thead><tr><th>page</th><th>similar to</th>\n'
        '<th class="n">overlap</th></tr></thead><tbody>{a18}</tbody></table></div>\n{a19}\n'
        '<p class="note">An overlap above the threshold means the engine will most\n'
        'likely keep one page of the pair. In a generated pipeline this happens when\n'
        'the template contributes more text than the data does.</p>\n</div></body></html>',
    '<!doctype html><!-- indexgap-report --><html lang="ru"><head><meta charset="utf-8">\n<meta name="viewport" content="width=device-width,initial-scale=1">\n<title>Портфель — сводный отчёт</title>\n<style>{a0}{a1}</style></head><body><div class="wrap">\n<h1>Портфель</h1>\n<p class="sub">{a2} проектов · {a3} страниц · {a4} критичных\n· {a5}</p>\n\n{a6}\n{a7}\n{a8}\n{a9}\n{a10}\n{a11}\n</div></body></html>':
        '<!doctype html><!-- indexgap-report --><html lang="en"><head><meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
        '<title>Portfolio — combined report</title>\n'
        '<style>{a0}{a1}</style></head><body><div class="wrap">\n<h1>Portfolio</h1>\n'
        '<p class="sub">{a2} projects · {a3} pages · {a4} critical\n· {a5}</p>\n\n'
        '{a6}\n{a7}\n{a8}\n{a9}\n{a10}\n{a11}\n</div></body></html>',
    '</tbody></table></div><p class="note">Пороги у профилей разные намеренно: 250 слов — норма для гайда и приговор для карточки события, а сверка фактов бессмысленна там, где датасета нет.</p>':
        '</tbody></table></div><p class="note">Profiles use different thresholds on '
        'purpose: 250 words is normal for a guide and absurd for an event card, and '
        'fact-checking is meaningless where there is no dataset.</p>',
    '</tbody></table></div><p class="note">Разбор адресный: конкретные URL по каждой причине (до 50 на причину) лежат в JSON. Страница может попасть сразу в несколько причин — так и бывает.</p>':
        '</tbody></table></div><p class="note">The breakdown is addressable: the '
        'actual URLs behind each cause (up to 50 per cause) are in the JSON. A page can land in several '
        'causes at once — that is normal.</p>',
    '</tbody></table></div><p class="note">Страница, которой нет нигде, — почти всегда техническая проблема. Страница, которая есть в одном индексе и нет в другом, — уже вопрос оценки качества или скорости конкретного поисковика, и техническими правками обычно не лечится.</p>':
        '</tbody></table></div><p class="note">A page missing everywhere is almost '
        'always a technical problem. A page present in one index and absent from '
        'another is a question of that engine\'s quality judgement or speed, and '
        'technical fixes rarely help.</p>',
    '<br><span style="color:var(--warn)">Срабатывает почти на всех страницах всех проектов — это вопрос к порогу, а не к страницам.</span>':
        '<br><span style="color:var(--warn)">Fires on nearly every page of every '
        'project — that is a question about the threshold, not about the pages.</span>',
    '<div class="empty">Ничего не найдено.</div>': '<div class="empty">Nothing found.</div>',
    '<div class="first"><strong>Критичных находок нет.</strong> Дальше смотри в Search Console и Вебмастере: локальные проверки своё сказали.</div>':
        '<div class="first"><strong>No critical findings.</strong> From here look in '
        'Search Console and the other webmaster panels: the local checks have said '
        'what they can.</div>',
    '<div class="first"><strong>Начни с этого</strong><ol>':
        '<div class="first"><strong>Start here</strong><ol>',
    '<div class="pcard err"><div class="nm">{a0}</div><div class="pr">не проверен</div><div class="row" style="display:block">{a1}</div></div>':
        '<div class="pcard err"><div class="nm">{a0}</div><div class="pr">not '
        'checked</div><div class="row" style="display:block">{a1}</div></div>',
    '<div class="scroll"><table><thead><tr><th></th><th>код</th><th>что это</th>':
        '<div class="scroll"><table><thead><tr><th></th><th>code</th><th>what it means</th>',
    '<h2>Воронка конвейера</h2>': '<h2>The pipeline funnel</h2>',
    '<h2>Личное у каждого</h2><p class="note">Эти находки встретились ровно в одном проекте. Их чинят по месту, в отличие от общих граблей выше.</p><div class="grp-body"><ul>':
        '<h2>Specific to one project</h2><p class="note">These findings appeared in '
        'exactly one project. They are fixed locally, unlike the shared problems '
        'above.</p><div class="grp-body"><ul>',
    '<h2>Не проверены</h2><div class="grp-body"><ul>':
        '<h2>Not checked</h2><div class="grp-body"><ul>',
    '<h2>Общее в настройке сайтов</h2><p class="note">Это свойства сайта целиком, а не страниц: robots.txt, разметка, доступность краулерам. Доля страниц здесь бессмысленна, поэтому просто «есть».</p>':
        '<h2>Shared in how the sites are set up</h2><p class="note">These are '
        'properties of a whole site rather than of pages: robots.txt, markup, '
        'crawler access. A share of pages would be meaningless here, so it is just '
        '“present”.</p>',
    '<h2>Общие грабли на страницах</h2><div class="empty">Ни одна страничная находка не повторилась в двух проектах — либо проектов мало, либо они действительно разные.</div>':
        '<h2>Problems shared across pages</h2><div class="empty">No page-level '
        'finding repeated across two projects — either there are too few projects, '
        'or they really are that different.</div>',
    '<h2>Общие грабли на страницах</h2><p class="note">Находки, встретившиеся минимум в двух проектах. В ячейках — доля затронутых страниц проекта: сто находок на трёх тысячах страниц и десять на двадцати — одна болезнь разной громкости. Это уже не баг конкретного сайта, а свойство того, как эти сайты собираются: чинить надо привычку.</p>':
        '<h2>Problems shared across pages</h2><p class="note">Findings that appeared '
        'in at least two projects. Each cell shows the share of that project\'s '
        'pages: a hundred findings across three thousand pages and ten across '
        'twenty are the same disease at different volumes. This is no longer a bug '
        'in one site but a property of how these sites get built — the habit is what '
        'needs fixing.</p>',
    '<h2>Профили, по которым считали</h2><div class="scroll"><table><thead><tr><th>профиль</th><th>тип контента</th><th>что важно помнить</th></tr></thead><tbody>':
        '<h2>Profiles the numbers were computed with</h2><div class="scroll"><table>'
        '<thead><tr><th>profile</th><th>content type</th><th>worth remembering</th>'
        '</tr></thead><tbody>',
    '<h2>Сравнение поисковиков</h2><div class="scroll"><table><thead><tr><th>где страница</th><th class="n">страниц</th><th>что это значит</th></tr></thead><tbody>':
        '<h2>Engine by engine</h2><div class="scroll"><table><thead><tr><th>where the '
        'page is</th><th class="n">pages</th><th>what that means</th></tr></thead><tbody>',
    '<h2>Что пакет сказал о самих проектах</h2><div class="grp-body"><ul>':
        '<h2>What the tool said about the projects themselves</h2><div class="grp-body"><ul>',
    '<li><strong>{a0}</strong> — {a1} стр.: {a2}</li>':
        '<li><strong>{a0}</strong> — {a1} pages: {a2}</li>',
    '<p class="note">Каждый переход теряет страницы. Потери на разных переходах лечатся по-разному, поэтому важно видеть, где именно они происходят. Учти: экспорт «Страницы» из Search Console — это отчёт о показах, и страница в индексе без показов в него не попадает.</p>':
        '<p class="note">Every step loses pages, and losses at different steps are '
        'cured differently — which is why it matters where exactly they happen. Note '
        'that the Search Console “Pages” export is an impressions report: a page that '
        'is indexed but had no impressions will not appear in it.</p>',
    '<p class="note">Показано разделов: {a0} из {a1}. Остальные — в JSON.</p>':
        '<p class="note">Showing {a0} of {a1} sections. The rest are in the JSON.</p>',
    '<p class="note">Принято намеренно (ignore в indexgap.json): {a0} — в счёт не идут; список — в JSON, в поле accepted.</p>':
        '<p class="note">Accepted on purpose (ignore in indexgap.json): {a0} — not '
        'counted; the list is in the JSON, field accepted.</p>',
    '<p class="note">Показано 60 пар из {a0}. Остальные — в JSON.</p>':
        '<p class="note">Showing 60 pairs of {a0}. The rest are in the JSON.</p>',
    '<p class="note">Показано {a0} из {a1}. Полный список — в JSON рядом с отчётом.</p>':
        '<p class="note">Showing {a0} of {a1}. The full list is in the JSON next to '
        'the report.</p>',
    '<td class="n share">есть</td>': '<td class="n share">yes</td>',
    '<tr><td colspan="3" style="color:var(--fg3)">Похожих страниц не найдено.</td></tr>':
        '<tr><td colspan="3" style="color:var(--fg3)">No similar pages found.</td></tr>',

    # ── словарь кодов находок ─────────────────────────────────────────────────
    "Canonical ведёт на другую страницу — эта отдаёт ей вес и сама из индекса выпадает.":
        "The canonical points at another page — this one hands over its weight and "
        "drops out of the index.",
    "H1 больше одного.": "More than one H1.",
    "Title короче рекомендованного.": "Title shorter than recommended.",
    "Title обрежется в выдаче.": "Title will be cut off in the results.",
    "robots.txt закрывает сайт целиком.": "robots.txt blocks the whole site.",
    "robots.txt не проверялся.": "robots.txt was not checked.",
    "robots.txt не прочитался — проверь путь в --robots.":
        "robots.txt could not be read — check the path in --robots.",
    "Анкоры вида «здесь» и «подробнее» не передают смысл.":
        "Anchors like “here” and “read more” carry no meaning.",
    "Блок JSON-LD не парсится — для поисковика его нет.":
        "The JSON-LD block does not parse — for a search engine it does not exist.",
    "В robots.txt закрыт краулер ИИ-поисковика.":
        "robots.txt blocks an AI-search crawler.",
    "В robots.txt нет строки Sitemap.": "robots.txt has no Sitemap line.",
    "В блоке JSON-LD нет @type.": "The JSON-LD block has no @type.",
    "В исходном HTML почти нет текста. Краулеры ИИ-поиска не исполняют JavaScript и увидят пустую страницу.":
        "There is almost no text in the source HTML. AI-search crawlers do not "
        "execute JavaScript and will see an empty page.",
    "В разметке FAQ есть вопросы, которых нет на странице. Это риск ручных санкций.":
        "The FAQ markup contains questions that are not on the page. That risks a "
        "manual action.",
    "В файле остался блок брифа или TODO — он уедет в текст страницы.":
        "A brief or TODO block is still in the file — it will ship inside the page "
        "text.",
    "В фронтматтере `status: draft`. Страница попадёт в сборку недописанной — допиши или исключи из публикации.":
        "The frontmatter says `status: draft`. The page will ship unfinished — "
        "finish it or exclude it from publication.",
    "Дата на странице прошла, а страница открыта для индексации. Поисковик показывает людям то, чего уже нет: закрой noindex, поставь редирект на актуальное или перепиши в отчёт о прошедшем.":
        "The date on the page has passed while the page stays open to indexing. The "
        "engine is showing people something that no longer exists: close it with "
        "noindex, redirect to the current one, or rewrite it as a report on what "
        "happened.",
    "На странице идёт бессрочная серия событий, а рядом размечено прошедшее разовое событие: страница актуальна, но устаревшая дата вводит в заблуждение.":
        "The page runs an open-ended series of events, and next to it sits a past one-off event: the page is current, but the stale date misleads.",
    "Дата прошла, и страница уже закрыта от индексации — так и надо. Строка справочная.":
        "The date has passed and the page is already closed to indexing — as it "
        "should be. This line is informational.",
    "Длина description вне рекомендованного диапазона.":
        "Description length is outside the recommended range.",
    "Замечание к самому файлу: кодировка, фронтматтер, разметка.":
        "A note about the file itself: encoding, frontmatter, markup.",
    "Запрещён сниппет. Страница может быть в индексе, но не появится ни в расширенной выдаче, ни в ответах ИИ-поиска.":
        "Snippets are forbidden. The page may be indexed, but it will appear "
        "neither in rich results nor in AI-search answers.",
    "Изображения без alt.": "Images without alt text.",
    "На странице нет заголовков — структуры нет.":
        "The page has no headings — there is no structure.",
    "Ссылка ведёт на страницу сборки, но в форме, которую хостинг не отдаёт: другой регистр букв, /about.html при about/index.html, /faq/ при faq.html. url_key сводит формы в одну страницу, живой сервер — нет, и отвечает 404.":
        "The link leads to a page of the build, but in a form the host does not serve: other letter case, /about.html for about/index.html, /faq/ for faq.html. The checks treat these forms as one page; the live server does not, and answers 404.",
    "Canonical указывает на саму страницу, но в форме, которой раскладка файлов не отдаёт: /about/ при about.html, /a.html или /a при a/index.html. Живой сервер отвечает на этот адрес 404 или редиректом, а он же уходит в sitemap и hreflang.":
        "The canonical points at the page itself, but in a form the file layout does not serve: /about/ for about.html, /a.html or /a for a/index.html. The live server answers that address with a 404 or a redirect, and the same address goes into the sitemap and hreflang.",
    "Заглушка-редирект ведёт на главную. Поисковик считает редирект удалённой страницы на главную мягким 404; заглушка с текстом статьи — обычно ошибка шаблона.":
        "A redirect stub leads to the home page. A search engine treats a removed "
        "page redirected to the home page as a soft 404; a stub that still carries "
        "an article's text is usually a template bug.",
    "Картинка, на которую ссылается страница, не лежит в сборке: на живом сайте это 404 и пустое место на странице.":
        "An image the page refers to is not in the build: on the live site it is a 404 and an empty space on the page.",
    "Ссылка ведёт на страницу, которой в сборке нет: на живом сайте это 404. Чаще всего шаблон ссылается на строку данных, которую фильтр не пропустил в генерацию. Убери ссылку из шаблона или верни страницу.":
        "The link points at a page the build does not have: a 404 on the live "
        "site. Most often the template links to a data row that a filter kept out "
        "of generation. Remove the link from the template or bring the page back.",
    "На странице осталось незаполненное место шаблона — `{{city}}`, `%CITY%`, `undefined`, `NaN`, пустое место в заголовке или lorem ipsum. Читатель и поисковик видят шов генератора. Чинится в данных или в шаблоне, а не на странице.":
        "A template slot was left unfilled — `{{city}}`, `%CITY%`, `undefined`, `NaN`, an empty place in the title, or lorem ipsum. Readers and search engines see the generator's seam. It is fixed in the data or the template, not on the page.",
    "В тексте остался ответ модели вместо текста страницы: «As an AI language model…», «Certainly! Here is…». Такую страницу видно сразу, и её нельзя публиковать.":
        "The model's reply was left in place of the page text: “As an AI language model…”, “Certainly! Here is…”. Such a page is obvious at a glance and must not be published.",
    "В слове стоят буквы другого алфавита, похожие на свои: латинская «c» в «cтоимость», кириллическая «а» в «lаmp». Глазом не видно, а поиск такое слово не находит, и экранный диктор читает его по буквам.":
        "A word contains look-alike letters from another alphabet: a Latin “c” in a Russian word, a Cyrillic “a” in an English word. The eye does not see it, but search does not find such a word and a screen reader spells it out letter by letter.",
    "В HTML осталась разметка Markdown — «**жирный**», «## Заголовок», «[текст](адрес)»: текст вставили из ответа модели или редактора как есть, и читатель видит звёздочки и решётки.":
        "Markdown left in the HTML — “**bold**”, “## Heading”, “[text](address)”: the text was pasted from a model's reply or an editor as is, and readers see asterisks and hashes.",
    "Часть текста прочитана не в той кодировке: «CafÃ©», «â€™». Обычно это данные, сохранённые в UTF-8 и прочитанные как Latin-1 где-то в конвейере.":
        "Part of the text was read in the wrong encoding: “CafÃ©”, “â€™”. Usually it is data saved as UTF-8 and read as Latin-1 somewhere in the pipeline.",
    "robots.txt не пускает поисковик на эту страницу: она есть в сборке и, скорее всего, в sitemap, но текст её прочитан не будет.":
        "robots.txt does not let the search engine into this page: it is in the build and most likely in the sitemap, but its text will not be read.",
    "Разметка называет цену, рейтинг или число отзывов, которых нет в видимом тексте. Google требует, чтобы структурированные данные повторяли страницу.":
        "The markup names a price, a rating or a review count the visible text does not show. Google requires structured data to repeat the page.",
    "Микроданные или RDFa называют цену, которой нет в видимом тексте: значение стоит в атрибуте content, и видит его только поисковик. Google требует, чтобы структурированные данные повторяли страницу.":
        "Microdata or RDFa names a price the visible text does not show: the value sits in a content attribute that only search engines read. Google requires structured data to repeat the page.",
    "Страница раздела не ссылается на часть своих страниц: до них доходят только через sitemap, и вес раздела до них не доходит.":
        "The section page does not link to some of its pages: they are reached only through the sitemap, and the section's weight does not reach them.",
    "В заголовке прошлый год: страница обещает свежесть, а выглядит заброшенной.":
        "A past year in the heading: the page promises freshness and looks abandoned.",
    "title и H1 говорят о разном — поисковик может переписать заголовок в выдаче.":
        "The title and the H1 talk about different things — the search engine may rewrite the title in results.",
    "Нет og:title или og:image — ссылка на страницу в соцсетях и мессенджерах выходит без превью.":
        "No og:title or og:image — a link to the page in social networks and messengers shows without a preview.",
    "Нет meta viewport — на телефоне страница не адаптирована, а Google индексирует мобильную версию.":
        "No meta viewport — the page is not adapted to phones, and Google indexes the mobile version.",
    "HTML тяжелее 2 МБ: Googlebot читает первые 2 МБ, хвост страницы в индекс не попадает.":
        "HTML heavier than 2 MB: Googlebot reads the first 2 MB, the tail of the page does not reach the index.",
    "Картинки тяжелее 1 МБ замедляют загрузку на телефоне.":
        "Images heavier than 1 MB slow loading down on a phone.",
    "Сверка с датасетом покрыла меньше половины страниц: числа остальных не проверены, и «критичных 0» ничего о них не говорит.":
        "The dataset check covered less than half of the pages: the numbers of the rest were not checked, and \"0 critical\" says nothing about them.",
    "На страницу не ведёт ни одна внутренняя ссылка. В sitemap она есть, но краулер до неё не дойдёт. Поставь ссылки с хабовых страниц раздела.":
        "No internal link points at this page. It is in the sitemap, but the "
        "crawler will not get there. Link to it from the section's hub pages.",
    "Не нашлось ни одного абзаца.": "No paragraph was found.",
    "Не указан автор или организация.": "No author or organisation is given.",
    "Нет H1 — поисковику нечем определить тему страницы.":
        "No H1 — the engine has nothing to determine the page's topic from.",
    "Нет meta description — поисковик соберёт сниппет сам.":
        "No meta description — the engine will assemble a snippet itself.",
    "Нет title.": "No title.",
    "Нет машиночитаемой даты.": "No machine-readable date.",
    "Нет ни списков, ни таблиц.": "Neither lists nor tables.",
    "Ни один подзаголовок не сформулирован как вопрос. Это эвристика из корреляционных исследований, а не требование поисковика: вопросы в подзаголовках упрощают цитирование, но переписывать под них живой текст не обязательно.":
        "Not a single subheading is phrased as a question. This is a heuristic from "
        "correlation studies, not a search engine requirement: question subheadings "
        "make a page easier to quote, but there is no need to rewrite good text "
        "around them.",
    "Одинаковое начало текста на многих страницах.":
        "Many pages open with the same sentence.",
    "Одинаковый description у нескольких страниц.":
        "Several pages share the same description.",
    "Одинаковый title у нескольких страниц — склейка в выдаче.":
        "Several pages share the same title — they will be collapsed in the results.",
    "Одинаковый скелет заголовков на многих страницах — для поисковика это признак штамповки.":
        "The same heading skeleton across many pages — to a search engine that reads "
        "as stamping.",
    "От главной до страницы нельзя дойти по ссылкам.":
        "The page cannot be reached from the home page by following links.",
    "Отчёт конвейера": "Pipeline report",
    "Очень длинные абзацы плохо извлекаются.":
        "Very long paragraphs extract badly.",
    "Первый абзац длинноват для цитирования. Это эвристика, а не правило поисковика: ИИ-ответы чаще берут короткий самостоятельный ответ, но длинный абзац их не запрещает.":
        "The first paragraph is a bit long to quote. This is a heuristic, not a "
        "search engine rule: AI answers more often lift a short self-contained "
        "answer, but a long paragraph does not rule a page out.",
    "Первый абзац слишком короткий для самостоятельного ответа.":
        "The first paragraph is too short to stand as an answer.",
    "Первый абзац — разгон, а не ответ. Именно первый абзац цитируют ИИ-поиск и блок быстрых ответов.":
        "The first paragraph is a run-up, not an answer. The first paragraph is "
        "exactly what AI search and the featured-answer block quote.",
    "Похожа на другую страницу, но ниже порога дубля. Повод посмотреть.":
        "Similar to another page but below the duplicate threshold. Worth a look.",
    "Почти совпадает с другой страницей. Поисковик оставит одну. Если у страниц разные запросы (город, модель, услуга), дай каждой свои данные — canonical здесь спрячет страницы, ради которых их делали. Если запрос один — оставь одну страницу и уведи остальные на неё.":
        "Nearly identical to another page. The engine will keep one. If the pages "
        "target different queries (city, model, service), give each its own data — "
        "a canonical here would hide the very pages they were built for. If the "
        "query is the same, keep one page and send the rest to it.",
    "Слишком много кликов от главной.": "Too many clicks from the home page.",
    "Страница закрыта от индексации. Если это ошибка шаблона — убери мета-тег robots или заголовок X-Robots-Tag.":
        "The page is closed to indexing. If that is a template mistake, remove the "
        "robots meta tag or the X-Robots-Tag header.",
    "Текста меньше порога. Порог правится в indexgap.json — для карточки товара 250 слов абсурдны, для гайда нормальны.":
        "Less text than the threshold. The threshold lives in indexgap.json — 250 "
        "words is absurd for a product card and normal for a guide.",
    "Числа со словами, которых нет в данных. Часть таких — обычная речь («3 шага», «5 звёзд»), часть — выдумка агента. Список для просмотра глазами, а не приговор.":
        "Numbers with words that do not appear in your data. Some of these are "
        "ordinary phrasing (“3 steps”, “5 stars”), some are invented by the model. "
        "A list to read with your own eyes, not a verdict.",
    "Число в тексте, которого нет в данных. Проверь по строке датасета и либо исправь, либо убери утверждение.":
        "A number in the text that is not in your data. Check it against the "
        "dataset row and either correct it or drop the claim.",
    "Шаблон вытеснил содержание: уникального текста меньше четверти.":
        "The template has crowded out the content: less than a quarter of the text "
        "is unique.",
    "внимание": "warning",
    "критично": "critical",
    "мелочь": "minor",
    "похожих пар": "similar pairs",
    "сирот": "orphans",
    "страниц": "pages",

    # ── главная-заглушка и запаркованные переводы ─────────────────────
    "Переводы закрыты от индекса и отдают canonical оригиналу — правилом шаблона, а не постранично.":
        "Translations are closed from the index and hand their canonical to the "
        "original — by a template rule, not page by page.",

    # ── заголовок причин зависит от того, что доказывает выгрузка ──────
    "<h2>Почему страницы не в индексе</h2>":
        "<h2>Why pages are not indexed</h2>",
    "<div class=\"scroll\"><table><thead><tr><th>причина</th><th class=\"n\">страниц</th><th>что делать</th></tr></thead><tbody>":
        "<div class=\"scroll\"><table><thead><tr><th>cause</th><th class=\"n\">pages</th><th>what to do</th></tr></thead><tbody>",
    "<h2>Почему у страниц нет показов</h2>":
        "<h2>Why pages have no impressions</h2>",
    "\nПочему у страниц нет показов:":
        "\nWhy pages have no impressions:",

    # ── риск по шаблонам ──────────────────────────────────────────────────────
    '<h2>Риск по шаблонам</h2><div class="scroll"><table><thead><tr><th>шаблон</th><th class="n">страниц</th><th class="n">критично</th><th class="n">внимание</th><th>частые коды</th><th class="n">риск</th></tr></thead><tbody>':
        '<h2>Risk by template</h2><div class="scroll"><table><thead><tr><th>template</th>'
        '<th class="n">pages</th><th class="n">critical</th><th class="n">warnings</th>'
        '<th>frequent codes</th><th class="n">risk</th></tr></thead><tbody>',
    '</tbody></table></div><p class="note">Риск 0–100 — средняя по страницам шаблона тяжесть самой тяжёлой находки: критичная весит от 0,5 до 1 в зависимости от кода, внимание — от 0,15 до 0,3. В «other» сложены шаблоны меньше десяти страниц.</p>':
        '</tbody></table></div><p class="note">Risk 0–100 is the average, over the '
        'template\'s pages, of the severity of each page\'s worst finding: a critical '
        'one weighs 0.5 to 1 depending on the code, a warning 0.15 to 0.3. Templates '
        'under ten pages are folded into “other”.</p>',

    # ── diff ──────────────────────────────────────────────────────────────────
    "Страница была в старой сборке и пропала из новой. Если она была открыта для индекса и редиректа на неё нет — на живом сайте по адресу с показами будет 404. Верни страницу или поставь 301 на ближайшую замену.":
        "The page was in the old build and is missing from the new one. If it was open "
        "to indexing and nothing redirects it, the live site will answer 404 at an "
        "address that had impressions. Bring the page back or add a 301 to the closest "
        "replacement.",
    "Страница пропала или стала заглушкой, но адрес переведён редиректом — посетители и вес уйдут по нему. Проверь, что цель редиректа существует.":
        "The page is gone or became a stub, but the address is redirected — visitors "
        "and link equity follow it. Make sure the redirect target exists.",
    "Страница была открыта для индекса и закрылась: появился noindex, canonical стал вести на другую страницу или она стала черновиком. Если это сделал шаблон — закроется весь раздел.":
        "The page was open to indexing and is now closed: noindex appeared, the "
        "canonical points to another page, or it became a draft. If the template did "
        "this, the whole section closes.",
    "Появился запрет сниппета: страница останется в индексе, но пропадёт из ответов ИИ-поиска и расширенной выдачи.":
        "A snippet ban appeared: the page stays indexed but disappears from AI-search "
        "answers and rich results.",
    "Текст сократился больше чем вдвое. Обычно это поломка генератора или данных, а не правка редактора.":
        "The text shrank by more than half. Usually that is a broken generator or "
        "dataset, not an editor's change.",
    "title, H1 или description поменялись у многих страниц одного шаблона сразу — это правка шаблона. Убедись, что она намеренная: поисковик переоценит все эти страницы.":
        "title, H1 or description changed on many pages of one template at once — a "
        "template change. Make sure it is intended: the engine will re-evaluate all "
        "these pages.",
    "Находка `check`, которой в старой сборке не было.":
        "A `check` finding that the old build did not have.",
    "Страница была закрыта от индекса и открылась.":
        "The page was closed to indexing and is now open.",
    "Новые страницы по шаблонам адресов.": "New pages by URL template.",
    '<!doctype html><!-- indexgap-report --><html lang="ru"><head><meta charset="utf-8">\n<meta name="viewport" content="width=device-width,initial-scale=1">\n<title>Что сломает деплой{a0}</title>\n<style>{a1}</style></head><body><div class="wrap">\n<h1>Что сломает деплой</h1>\n<p class="sub">{a2} · было {a3} → стало {a4} · {a5}</p>\n<div class="cards">\n  <div class="card"><div class="n">{a6}</div><div class="l">страниц было</div></div>\n  <div class="card"><div class="n">{a7}</div><div class="l">страниц стало</div></div>\n  <div class="card"><div class="n bad">{a8}</div><div class="l">критично</div></div>\n  <div class="card"><div class="n warn">{a9}</div><div class="l">внимание</div></div>\n  <div class="card"><div class="n">{a10}</div><div class="l">исчезло страниц</div></div>\n  <div class="card"><div class="n">{a11}</div><div class="l">новых страниц</div></div>\n</div>\n<p class="note">{a12}</p>\n{a13}\n<h2>Изменения по видам</h2>\n{a14}\n{a15}\n</div></body></html>':
        '<!doctype html><!-- indexgap-report --><html lang="en"><head><meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
        '<title>What the deploy breaks{a0}</title>\n<style>{a1}</style></head><body><div class="wrap">\n'
        '<h1>What the deploy breaks</h1>\n<p class="sub">{a2} · before {a3} → after {a4} · {a5}</p>\n'
        '<div class="cards">\n'
        '  <div class="card"><div class="n">{a6}</div><div class="l">pages before</div></div>\n'
        '  <div class="card"><div class="n">{a7}</div><div class="l">pages after</div></div>\n'
        '  <div class="card"><div class="n bad">{a8}</div><div class="l">critical</div></div>\n'
        '  <div class="card"><div class="n warn">{a9}</div><div class="l">warnings</div></div>\n'
        '  <div class="card"><div class="n">{a10}</div><div class="l">pages gone</div></div>\n'
        '  <div class="card"><div class="n">{a11}</div><div class="l">new pages</div></div>\n'
        '</div>\n<p class="note">{a12}</p>\n{a13}\n<h2>Changes by kind</h2>\n{a14}\n{a15}\n'
        '</div></body></html>',
    '<p class="note">Проверки check по обеим сборкам: новых критичных {a0}, новых «внимание» {a1}, исчезло критичных {a2}. Полные списки — в JSON.</p>':
        '<p class="note">check findings on both builds: {a0} new critical, {a1} new '
        'warnings, {a2} critical gone. The full lists are in the JSON.</p>',
    "Редиректы учтены: {a0}.": "Redirects taken into account: {a0}.",
    "Файлов редиректов рядом с новой сборкой нет: исчезнувшая страница считается 404.":
        "No redirect files next to the new build: a page that disappears counts as a 404.",
    '<h2>Правки шаблонов</h2><div class="scroll"><table><thead><tr><th>шаблон</th><th>поле</th><th class="n">страниц</th><th>например</th></tr></thead><tbody>':
        '<h2>Template changes</h2><div class="scroll"><table><thead><tr><th>template</th>'
        '<th>field</th><th class="n">pages</th><th>for example</th></tr></thead><tbody>',
    '<div class="empty">Сборки не различаются ничем, что видит поисковик.</div>':
        '<div class="empty">The builds differ in nothing a search engine sees.</div>',
    "lang страницы говорит одно, а текст написан другим письмом: поисковик и экранный диктор поймут язык неверно.":
        "The page's lang says one thing and the text is written in another script: search "
        "engines and screen readers will get the language wrong.",
    '<h2>Разрывы по разделам</h2>':
        '<h2>Gaps by section</h2>',
    '<p class="note">По сайту до конца воронки дошло {a0:.0%}. Выделены разделы, которые теряют заметно больше остального сайта: причина там обычно одна на весь раздел — шаблон, перелинковка или sitemap раздела.</p>':
        '<p class="note">Across the site, {a0:.0%} reached the end of the funnel. Highlighted are the sections that lose noticeably more than the rest of the site: the cause there is usually one for the whole section — its template, internal links or sitemap.</p>',
    '<div class="scroll"><table><thead><tr><th>бот</th><th>зачем приходит</th><th class="n">запросов</th><th class="n">страниц сайта</th><th class="n">страниц с ошибкой</th></tr></thead><tbody>':
        '<div class="scroll"><table><thead><tr><th>bot</th><th>why it comes</th><th class="n">requests</th><th class="n">site pages</th><th class="n">pages with errors</th></tr></thead><tbody>',
    '<div class="scroll"><table><thead><tr><th>раздел</th><th class="n">страниц</th><th class="n">не открыто</th><th class="n">по запросу человека</th><th class="n">открыто</th></tr></thead><tbody>':
        '<div class="scroll"><table><thead><tr><th>section</th><th class="n">pages</th><th class="n">not opened</th><th class="n">on a person\'s request</th><th class="n">opened</th></tr></thead><tbody>',
    '<div class="scroll"><table><thead><tr><th>раздел</th><th class="n">страниц</th><th class="n">нет в sitemap</th><th class="n">нет в индексе</th><th class="n">дошло</th>':
        '<div class="scroll"><table><thead><tr><th>section</th><th class="n">pages</th><th class="n">not in sitemap</th><th class="n">not indexed</th><th class="n">reached</th>',
    '<h2>Боты по логам сервера</h2>':
        '<h2>Bots in the server logs</h2>',
    '<h3>Что ИИ-поиск не открывал, по разделам</h3>':
        '<h3>What AI search did not open, by section</h3>',
    '<p class="note">Обучающие боты (GPTBot, ClaudeBot, CCBot) на цитирование сегодня не влияют, поэтому в «открыто ИИ-поиском» не считаются. «По запросу человека» — ассистент открыл страницу, отвечая на чей-то вопрос.</p>':
        '<p class="note">Training bots (GPTBot, ClaudeBot, CCBot) do not affect today\'s citations, so they are not counted in "opened by AI search". "On a person\'s request" means an assistant opened the page while answering someone\'s question.</p>',
    '<th class="n">процитировано</th>':
        '<th class="n">cited</th>',
    'alt есть, но это заглушка или имя файла: ни поиску, ни диктору он ничего не говорит.':
        'The alt is there, but it is a placeholder or a file name: it tells neither search nor a screen reader anything.',
    'alt написан не тем письмом, что страница: шаблон alt не переведён.':
        'The alt is written in a different script than the page: the alt template was not translated.',
    'Текст страницы на другом языке, чем её lang: тело страницы не переведено.':
        "The page's text is in a different language than its lang: the page body was not translated.",
    'Цена или процент в переводе не совпадает с оригиналом: читатель этой версии видит другую цифру.':
        'A price or percentage in the translation differs from the original: readers of this version see another number.',
    '<li><strong>{a0}</strong> — весь сайт: {a1}</li>':
        '<li><strong>{a0}</strong> — whole site: {a1}</li>',
    'Страницы одного шаблона почти дотянули до порога дубля: одна правка общего текста — и они станут критичными разом.':
        'Pages of one template are close to the duplicate threshold: one edit to the shared text and they all become critical at once.',
    'Несколько веток раздела закрыты от индекса целиком — одним правилом шаблона. Решение это или ошибка, скажет sitemap.':
        'Several branches of a section are closed to indexing as a whole, by one template rule. The sitemap tells whether it is a decision or a mistake.',
    'Ссылки hreflang стоят в <body>: поисковики читают их только из <head>, и версии не связаны.':
        'hreflang links sit in <body>: search engines read them only from <head>, so the versions are not linked.',
    '<h3>Боты ИИ-поиска получили ошибку на страницах из сборки ({a0})</h3>':
        '<h3>AI search bots got an error on pages in the build ({a0})</h3>',
    '<div class="scroll"><table><thead><tr><th>бот</th><th>страница</th><th>ответ</th></tr></thead><tbody>':
        '<div class="scroll"><table><thead><tr><th>bot</th><th>page</th><th>response</th></tr></thead><tbody>',
    '<p class="note">Показано адресов: {a0} из {a1}. Остальные — в JSON.</p>':
        '<p class="note">Addresses shown: {a0} of {a1}. The rest are in the JSON.</p>',
    '<p class="note">В выгрузке только страницы, которые поисковик отказался индексировать. Про остальные страницы она ничего не говорит, и потерянными на шаге индекса они не считаются.</p>':
        '<p class="note">The export lists only pages the search engine declined to '
        'index. It says nothing about the other pages, so they are not counted as '
        'lost at the index step.</p>',
    '<h3>Поисковик сам называет не проиндексированными ({a0})</h3>':
        '<h3>Reported as not indexed by the search engine itself ({a0})</h3>',
    '<div class="scroll"><table><thead><tr><th>страница</th><th>причина от поисковика</th></tr></thead><tbody>':
        '<div class="scroll"><table><thead><tr><th>page</th><th>reason given by the search engine</th></tr></thead><tbody>',
    '… и ещё {a0}': '… and {a0} more',
    'Прогоны для разных сайтов — сравнение почти ничего не значит.':
        'The runs are for different sites — the comparison means little.',
    'Данные для шага «{a0}» есть только в одном из прогонов — этот шаг и разделы не сравниваются.':
        'Data for the “{a0}” step is in only one of the runs — that step and the '
        'sections are not compared.',
    'Индекс в прогонах взят из разных источников ({a0} → {a1}) — шаг индекса и разделы не сравниваются.':
        'The runs take the index from different sources ({a0} → {a1}) — the index '
        'step and the sections are not compared.',
    'Источники индекса другие (добавлены: {a0}; убраны: {a1}) — шаг индекса и разделы не сравниваются.':
        'The index sources differ (added: {a0}; removed: {a1}) — the index step and '
        'the sections are not compared.',
    '<div class="scroll"><table><thead><tr><th>шаг воронки</th><th class="n">было</th><th class="n">стало</th><th class="n">разница</th></tr></thead><tbody>':
        '<div class="scroll"><table><thead><tr><th>funnel step</th><th class="n">before</th><th class="n">now</th><th class="n">change</th></tr></thead><tbody>',
    'Разрыв закрыт: {a0}': 'Gap closed: {a0}',
    'Разрыв ИИ-поиска закрыт: {a0}': 'AI-search gap closed: {a0}',
    '{a0}: потеряно было {a1}, стало {a2} ({a3:+d})': '{a0}: lost was {a1}, now {a2} ({a3:+d})',
    'Вернулись в индекс ({a0}):': 'Back in the index ({a0}):',
    'Вернулись в sitemap ({a0}):': 'Back in the sitemap ({a0}):',
    'Боты пропали из логов: {a0} — проверь robots.txt и защиту CDN.':
        'Bots gone from the logs: {a0} — check robots.txt and the CDN protection.',
    'Боты появились в логах: {a0}': 'Bots new in the logs: {a0}',
    'Ничего не изменилось.': 'Nothing changed.',
    '<h2>С прошлого прогона</h2>': '<h2>Since the previous run</h2>',
    'Сравнение с {a0}': 'Compared with {a0}',
    # 1.31: страница цен, lastmod, главная по User-Agent
    "Страница цен, а цен в исходном HTML нет: таблицу тарифов рисует скрипт или она картинкой. ИИ-поиск возьмёт цены с чужих сайтов.":
        "A pricing page with no prices in its raw HTML: a script draws the plan table, or it is an image. AI search will take prices from other sites.",
    "Почти у всех адресов sitemap один и тот же lastmod — дата сборки, а не правки. Поисковик перестаёт верить этим датам.":
        "Almost every address in the sitemap has the same lastmod: the build date, not an edit. Search engines stop trusting these dates.",
    " · проверка браузера": " · browser check",
    "браузер": "browser",
    "<h2>Главная по User-Agent</h2>": "<h2>The home page by User-Agent</h2>",
    '<div class="scroll"><table><thead><tr><th>кто</th><th class="n">ответ</th><th>title</th><th>что это значит</th></tr></thead><tbody>':
        '<div class="scroll"><table><thead><tr><th>who</th><th class="n">response</th><th>title</th><th>what it means</th></tr></thead><tbody>',
    '<h2>Стек и как его видят боты</h2>': '<h2>The stack and how bots see it</h2>',
    '<div class="scroll"><table><thead><tr><th>боты</th><th>JavaScript</th><th>что увидят здесь</th></tr></thead><tbody>':
        '<div class="scroll"><table><thead><tr><th>bots</th><th>JavaScript</th><th>what they will see here</th></tr></thead><tbody>',
    'Строка Content-Signal в robots.txt просит не строить по сайту поисковый индекс (search=no).':
        'A Content-Signal line in robots.txt asks not to build a search index from the site (search=no).',
    'Строка Content-Signal в robots.txt просит не брать материалы сайта в ответы ИИ (ai-input=no).':
        "A Content-Signal line in robots.txt asks not to use the site's content in AI answers (ai-input=no).",
    '<h2>robots.txt на сайте</h2>':
        '<h2>robots.txt on the site</h2>',
    "На языке части страниц сайта пакет не может подтвердить ИИ-ответы Google (AI Overviews, AI Mode).":
        "For the language of some of the site's pages the package cannot confirm Google's AI "
        "answers (AI Overviews, AI Mode).",
    "Страница на арабском, фарси, урду или иврите без dir=\"rtl\": текст выведен слева направо.":
        "An Arabic, Persian, Urdu or Hebrew page without dir=\"rtl\": the text is laid out "
        "left to right.",
}
