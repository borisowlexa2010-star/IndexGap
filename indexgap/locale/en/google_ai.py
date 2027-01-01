# -*- coding: utf-8 -*-
"""google_ai — English. `indexgap google-ai`, напоминание в doctor, обновления в timeline."""

MESSAGES = {
    # cli
    "отчёт Search Console по генеративному ИИ: какие страницы Google показывает в AI Overviews "
    "и AI Mode, какие нет и где нет кликов. Без сети":
        "the Search Console generative AI report: which pages Google shows in AI Overviews and "
        "AI Mode, which it does not, and where there are no clicks. No network",
    "выгрузка отчёта (zip, xlsx или Pages.csv) или ответ Search Analytics API со scope "
    "generativeAi; несколько файлов — разделы одного сайта":
        "the report export (zip, xlsx or Pages.csv) or a Search Analytics API response with "
        "scope generativeAi; several files are sections of one site",
    "обычная выгрузка «Эффективность» за тот же период: покажет страницы, которые есть в "
    "поиске, но не в ответах ИИ. Можно повторять":
        "the ordinary Performance export for the same period: shows the pages that are in search "
        "but not in AI answers. Repeatable",
    "список проиндексированных страниц — то же, что у doctor. Можно повторять":
        "a list of indexed pages, the same as in doctor. Repeatable",
    "порог показов для списков «без кликов» и «нет в ответах ИИ» (по умолчанию 100)":
        "impressions threshold for the “no clicks” and “not in AI answers” lists (default 100)",
    "--min-impressions — больше нуля": "--min-impressions must be above zero",
    "--out {a0} уже существует и это не таблица google-ai.\n    Перезаписывать чужой файл я не "
    "буду — укажи другое имя.":
        "--out {a0} already exists and is not a google-ai table.\n    I will not overwrite "
        "someone else's file; give another name.",

    # google_ai
    "{a0}: это обычный отчёт «Эффективность» — в нём есть запросы или позиция, а в отчёте по "
    "генеративному ИИ Google их не даёт. Нужная выгрузка: {a1} → «Экспорт». Обычный отчёт "
    "передай через --search-performance.":
        "{a0}: this is the ordinary Performance report: it has queries or a position, and Google "
        "gives neither in the generative AI report. The export needed: {a1} → Export. Pass the "
        "ordinary report with --search-performance.",
    "{a0}: не нашёл ни страниц, ни дат с показами. Заголовки: {a1}\n    Нужна выгрузка отчёта "
    "по генеративному ИИ: {a2} → «Экспорт».":
        "{a0}: found neither pages nor dates with impressions. Headers: {a1}\n    The generative "
        "AI report export is needed: {a2} → Export.",
    "--search-performance {a0}: не нашёл столбец страниц с показами. Нужна выгрузка "
    "«Эффективность → Страницы».":
        "--search-performance {a0}: found no page column with impressions. The Performance → "
        "Pages export is needed.",
    "в выгрузке нет кликов — Google показывает их в этом отчёте с 1 декабря 2026; выгрузи "
    "отчёт заново с включённым показателем «Клики»":
        "the export has no clicks. Google has shown them in this report since December 1, 2026; "
        "export it again with the Clicks metric on",
    "ещё {a0} страниц нет в ответах ИИ, но и в обычном поиске у них меньше {a1} показов — "
    "начинать с них не стоит":
        "{a0} more pages are not in AI answers, but they have fewer than {a1} impressions in "
        "ordinary search too, so do not start with them",
    "в выгрузке ровно {a0} строк — это предел Search Console. Страницы, которой в ней нет, "
    "может не быть только из-за предела: выгрузи отчёт по разделам сайта (фильтр «Страница») "
    "и передай все файлы сразу":
        "the export has exactly {a0} rows, which is Search Console's limit. A page may be "
        "missing only because of the limit: export the report by site section (the Page filter) "
        "and pass all the files at once",
    "в обычной выгрузке ровно {a0} строк — предел Search Console; остальные страницы сайта "
    "здесь не проверены":
        "the ordinary export has exactly {a0} rows, Search Console's limit; the site's other "
        "pages are not checked here",
    "в выгрузке нет таблицы страниц — выгрузи отчёт целиком (zip или xlsx), а не один график":
        "the export has no page table: export the whole report (zip or xlsx), not just the chart",
    "периоды выгрузок разные: ответы ИИ {a0} … {a1}, обычный поиск {a2} … {a3} — для честного "
    "сравнения выгрузи один и тот же":
        "the exports cover different periods: AI answers {a0} … {a1}, ordinary search {a2} … "
        "{a3}. Export the same one for a fair comparison",
    "Ответы ИИ в Google Поиске (AI Overviews и AI Mode): страниц с показами {a0}, показов {a1}, "
    "кликов {a2}, CTR {a3}":
        "AI answers in Google Search (AI Overviews and AI Mode): pages shown {a0}, impressions "
        "{a1}, clicks {a2}, CTR {a3}",
    "Период: {a0} … {a1}": "Period: {a0} … {a1}",
    "Показов в ответах ИИ нет. Причин обычно две: их слишком мало или сайт исключён из функций "
    "генеративного ИИ — проверь {a0}":
        "No impressions in AI answers. Usually for one of two reasons: there are too few, or the "
        "site is excluded from generative AI features. Check {a0}",
    "Чаще всего в ответах ИИ:": "Most often in AI answers:",
    "{a0} — показов {a1}, кликов {a2}": "{a0}: impressions {a1}, clicks {a2}",
    "{a0} — показов {a1}": "{a0}: impressions {a1}",
    "{a0} — показов в обычном поиске {a1}": "{a0}: impressions in ordinary search {a1}",
    "Показываются в ответах ИИ, но без кликов (показов от {a0}): {a1}":
        "Shown in AI answers but without clicks (from {a0} impressions): {a1}",
    "  Ответ уже дан в выдаче. Дай на странице то, чего в нём нет: расчёт, таблицу, форму, "
    "условия для своего случая. Ноль кликов в выгрузке бывает и тогда, когда Google не "
    "раскрывает число.":
        "  The answer is already given in the results. Put on the page what it lacks: a "
        "calculation, a table, a form, the terms for a specific case. The export also shows zero "
        "clicks when Google does not disclose the number.",
    "Нет в выгрузке отчёта по ИИ (она обрезана, это ещё не отсутствие): {a0}":
        "Not in the AI report export (it is cut, so this is not proof of absence): {a0}",
    "Есть в поиске, но не показываются в ответах ИИ: {a0}":
        "In search but not shown in AI answers: {a0}",
    "  Проверь на них прямой ответ в начале и факты текстом (`indexgap check`), а также "
    "nosnippet и max-snippet: они закрывают текст страницы для ответов ИИ.":
        "  Check them for a direct answer at the top and facts as text (`indexgap check`), and "
        "for nosnippet and max-snippet, which keep the page's text out of AI answers.",
    "По разделам (в ответах ИИ / нет):": "By section (in AI answers / not):",
    "Чтобы увидеть страницы, которых в ответах ИИ нет, добавь --search-performance с обычной "
    "выгрузкой «Эффективность» за тот же период или --indexed со списком проиндексированных "
    "страниц.":
        "To see the pages that are not in AI answers, add --search-performance with the ordinary "
        "Performance export for the same period, or --indexed with a list of indexed pages.",
    "Запросов и позиций Google в этом отчёте не даёт; приложение Gemini в него не входит.":
        "Google gives no queries or positions in this report, and it does not include the Gemini "
        "app.",

    # doctor
    "  показ сайта в этих ответах включается и выключается в Search Console, по страницам "
    "этого не видно — проверь: {a0}\n  запрет Google-Extended в robots.txt на AI Overviews и "
    "AI Mode не влияет":
        "  whether the site may appear in these answers is set in Search Console and cannot be "
        "seen from the pages, so check it: {a0}\n  blocking Google-Extended in robots.txt does "
        "not affect AI Overviews or AI Mode",

    # timeline
    "      в эти дни шло обновление Google: {a0}":
        "      a Google update was rolling out in these days: {a0}",
    "  Падение рядом с обновлением Google не доказывает, что виновата правка: сравни страницу "
    "с соседями по разделу, которых не правили.":
        "  A drop next to a Google update does not prove the edit is to blame: compare the page "
        "with unedited pages in the same section.",
    "  в эти дни шли обновления Google: {a0}":
        "  Google updates in these days: {a0}",
}
