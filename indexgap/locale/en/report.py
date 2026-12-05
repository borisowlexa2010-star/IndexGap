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

    # ── подписи отчёта (описания кодов — в locale/en/findings.py) ──────────────
    "Отчёт конвейера": "Pipeline report",
    "внимание": "warning",
    "критично": "critical",
    "мелочь": "minor",
    "похожих пар": "similar pairs",
    "сирот": "orphans",
    "страниц": "pages",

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
    '<li><strong>{a0}</strong> — весь сайт: {a1}</li>':
        '<li><strong>{a0}</strong> — whole site: {a1}</li>',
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
    " · проверка браузера": " · browser check",
    "браузер": "browser",
    "<h2>Главная по User-Agent</h2>": "<h2>The home page by User-Agent</h2>",
    '<div class="scroll"><table><thead><tr><th>кто</th><th class="n">ответ</th><th>title</th><th>что это значит</th></tr></thead><tbody>':
        '<div class="scroll"><table><thead><tr><th>who</th><th class="n">response</th><th>title</th><th>what it means</th></tr></thead><tbody>',
    '<h2>Стек и как его видят боты</h2>': '<h2>The stack and how bots see it</h2>',
    '<div class="scroll"><table><thead><tr><th>боты</th><th>JavaScript</th><th>что увидят здесь</th></tr></thead><tbody>':
        '<div class="scroll"><table><thead><tr><th>bots</th><th>JavaScript</th><th>what they will see here</th></tr></thead><tbody>',
    '<h2>robots.txt на сайте</h2>':
        '<h2>robots.txt on the site</h2>',
}
