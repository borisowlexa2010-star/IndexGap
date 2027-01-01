# -*- coding: utf-8 -*-
"""analytics — English. `indexgap analytics`, `check --forms`, люди из ИИ в `doctor --logs`."""

MESSAGES = {
    # indexgap analytics
    "настройки аналитики для переходов из ИИ: GA4, Яндекс Метрика, поле формы. Без сети":
        "analytics setup for visits from AI assistants: GA4, Yandex Metrica, a form field. "
        "No network",
    "регулярное выражение для своей группы каналов «AI» в GA4":
        "the regular expression for your own “AI” channel group in GA4",
    "условие сегмента Яндекс Метрики по реферу":
        "the Yandex Metrica segment condition on the referrer",
    "HTML поля «Откуда вы о нас узнали?»": "the HTML of a “How did you hear about us?” field",
    "язык поля формы; по умолчанию — язык вывода":
        "language of the form field; the output language by default",
    "записать ещё и в файл: .json — данные, иначе текст Markdown":
        "also write to a file: .json for data, anything else for Markdown text",
    "Справочник {a0} не читается: {a1}. Переустанови пакет.":
        "The reference file {a0} cannot be read: {a1}. Reinstall the package.",
    "ai_referrers.json: «{a0}» — не доменное имя":
        "ai_referrers.json: “{a0}” is not a domain name",
    "## GA4: своя группа каналов «AI»": "## GA4: your own “AI” channel group",
    "Администратор → Отображение данных → Группы каналов → создай группу (копию стандартной) "
    "и добавь канал «AI» с условием «Источник сеанса» соответствует регулярному выражению:":
        "Admin → Data display → Channel groups → create a group (a copy of the default one) "
        "and add an “AI” channel with the condition Session source matches regex:",
    "Поставь канал «AI» выше Referral: GA4 относит сеанс к первому подходящему каналу сверху, "
    "и под Referral переходы из ИИ заберёт он.":
        "Put the “AI” channel above Referral: GA4 assigns a session to the first matching "
        "channel from the top, and below Referral the AI visits go to Referral.",
    "Встроенный канал AI Assistant (с {a0}) не включает Perplexity, а переходы из приложения "
    "ChatGPT часто приходят без referrer и попадают в Direct или Unassigned — их ловит поле "
    "формы ниже.":
        "The built-in AI Assistant channel (since {a0}) leaves out Perplexity, and clicks from "
        "the ChatGPT app often arrive without a referrer and land in Direct or Unassigned — the "
        "form field below catches those.",
    "Не вошло: {a0} — в GA4 источник сеанса это домен без пути, и по домену это обычный "
    "поиск. Такие переходы видит сегмент Метрики.":
        "Left out: {a0} — in GA4 the session source is a domain without a path, and by domain "
        "this is ordinary search. The Metrica segment sees these visits.",
    "## Яндекс Метрика: сегмент «Переходы из ИИ»": "## Yandex Metrica: an “AI visits” segment",
    "Сегмент → условие по полю «Реферер» → «соответствует регулярному выражению»:":
        "Segment → a condition on the Referrer field → “matches regular expression”:",
    "То же для API Метрики (параметр filters):": "The same for the Metrica API (the filters parameter):",
    "Отдельного источника для ИИ в Метрике нет, а Алиса не ставит UTM-меток: переход виден "
    "только по реферу. Точка записана как [.] — так выражение одинаково работает и в "
    "интерфейсе, и внутри кавычек фильтра API.":
        "Metrica has no separate source for AI, and Alice sets no UTM tags: the visit shows only "
        "in the referrer. The dot is written as [.] so the expression works the same in the "
        "interface and inside the quotes of an API filter.",
    "## Google: переходы из AI Overviews и AI Mode": "## Google: visits from AI Overviews and AI Mode",
    "Реферер у них тот же, что у обычного поиска, поэтому ни канал «AI», ни сегмент по реферу "
    "их не видят. Исключение — посетители из Великобритании: для них Google добавляет в адрес "
    "страницы {a0}.":
        "Their referrer is the same as ordinary search, so neither the “AI” channel nor the "
        "referrer segment sees them. The exception is visitors in the United Kingdom: for them "
        "Google adds {a0} to the page URL.",
    "GA4: в отчёте или исследовании фильтр «Целевая страница + строка запроса» содержит {a0}.":
        "GA4: in a report or exploration, filter Landing page + query string contains {a0}.",
    "Метрика: сегмент «Страница входа» содержит {a0}; для API (параметр filters): {a1}":
        "Metrica: a segment where Landing page contains {a0}; for the API (the filters "
        "parameter): {a1}",
    "Это только Великобритания, а не весь трафик из ответов Google. Редиректы сайта должны "
    "сохранять параметры адреса, иначе метка теряется.":
        "This is the UK only, not all traffic from Google's AI answers. The site's redirects "
        "must keep the URL parameters, or the mark is lost.",
    "По всем странам клики и показы из ответов Google даёт отчёт по генеративному ИИ в Search "
    "Console: выгрузи его и запусти indexgap google-ai.":
        "For all countries, clicks and impressions from Google's AI answers are in the "
        "generative AI report in Search Console: export it and run indexgap google-ai.",
    "## Поле формы «Откуда вы о нас узнали?»": "## The “How did you hear about us?” form field",
    "Переход без referrer (приложение ChatGPT, ответ Алисы, совет из чата) аналитика не "
    "опознает, а человек ответит сам. Поле лучше оставить необязательным: обязательное "
    "отнимает заявки.":
        "Analytics cannot recognise a visit without a referrer (the ChatGPT app, an Alice "
        "answer, advice from a chat), but the person can say. Keep the field optional: a "
        "required one costs leads.",
    "Найти формы заявки без такого поля: indexgap check --forms":
        "Find lead forms without such a field: indexgap check --forms",
    "Домены ассистентов: {a0} (indexgap/data/ai_referrers.json, {a1})":
        "Assistant domains: {a0} (indexgap/data/ai_referrers.json, {a1})",

    # check --forms
    "найти формы заявки без поля «Откуда вы о нас узнали?» (находка no-source-field)":
        "find lead forms without a “How did you hear about us?” field (the no-source-field "
        "finding)",
    "форма заявки без поля «Откуда вы о нас узнали?»: переход из приложения ИИ-ассистента "
    "часто приходит без referrer и в аналитике выглядит прямым заходом, а ответ человека в "
    "форме его сохранит. Готовое поле печатает `indexgap analytics --form`":
        "a lead form without a “How did you hear about us?” field: a click from an AI "
        "assistant's app often arrives without a referrer and looks like a direct visit in "
        "analytics, while the person's answer in the form keeps it. `indexgap analytics "
        "--form` prints a ready field",

    # doctor --logs
    "\nПереходов людей из ИИ-ассистентов по реферу в логах нет. Переходы из приложений "
    "(ChatGPT, Алиса) часто приходят без referrer — их ловит поле формы: indexgap analytics "
    "--form":
        "\nThe logs show no visits by people from AI assistants by referrer. Clicks from the "
        "apps (ChatGPT, Alice) often arrive without a referrer — a form field catches them: "
        "indexgap analytics --form",
    "\nЛюди из ИИ-ассистентов (по реферу, utm_source и googsrc): {a0} переход(ов)":
        "\nPeople from AI assistants (by referrer, utm_source and googsrc): {a0} visit(s)",
    "  Страницы входа:": "  Landing pages:",
    "  Это нижняя граница: переходы без referrer (приложение ChatGPT, Алиса) здесь не видны.":
        "  This is a lower bound: visits without a referrer (the ChatGPT app, Alice) are not "
        "seen here.",
}
