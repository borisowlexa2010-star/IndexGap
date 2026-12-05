# -*- coding: utf-8 -*-
"""ai_browsers, Brave Answers, browser-assistant answer folders — English."""

MESSAGES = {
    "по токену в User-Agent": "by the token in the User-Agent",
    "по заголовку Signature-Agent (подпись не проверялась)":
        "by the Signature-Agent header (signature not verified)",
    "подписанный агент без Signature-Agent": "signed agent without Signature-Agent",
    "Агенты ИИ-браузеров (отдельно от краулеров и от людей): {a0} запрос(ов)":
        "AI browser agents (apart from crawlers and from people): {a0} request(s)",
    ", 401/403: {a0}": ", 401/403: {a0}",
    "стр.: {a0}": "pages: {a0}",
    "  Страницы, которые открывали агенты:": "  Pages the agents opened:",
    "  Подпись Web Bot Auth здесь не проверяется — только читается заголовок. Проверяет её CDN (Cloudflare, Vercel, Akamai, HUMAN).":
        "  The Web Bot Auth signature is not verified here — only the header is read. The CDN "
        "verifies it (Cloudflare, Vercel, Akamai, HUMAN).",
    "Агентов ИИ-браузеров в логе не найдено.": "No AI browser agents found in the log.",
    "  В логе нет заголовка Signature-Agent: подписанные агенты (облачный браузер ChatGPT, часть запросов Google-Agent) видны только по нему. Пиши его в лог: Cloudflare Logpush — RequestHeaders (custom fields), nginx — $http_signature_agent в JSON-формате, Caddy — request.headers.":
        "  The log has no Signature-Agent header: signed agents (ChatGPT's cloud browser, some "
        "Google-Agent requests) are visible only by it. Log it: Cloudflare Logpush — "
        "RequestHeaders (custom fields), nginx — $http_signature_agent in a JSON format, "
        "Caddy — request.headers.",
    "  Не отличить от человека: {a0} — они шлют обычный User-Agent браузера и не подписывают запросы. Их визиты в этом логе посчитаны как визиты людей.":
        "  Indistinguishable from a person: {a0} — they send the browser's ordinary User-Agent "
        "and do not sign requests. Their visits are counted as people's visits in this log.",
    "Ответ Brave Search с цитатами — тот же индекс, из которого отвечает Leo в браузере Brave, но это не сам Leo. Цена по документации Brave: 4 $ за 1000 поисков и 5 $ за миллион токенов (вход и выход), тариф Answers. Страна и язык поиска — `cite.brave-answers.country` и `.language` в indexgap.json.":
        "A Brave Search answer with citations — the same index Leo answers from in the Brave "
        "browser, but not Leo itself. Price per Brave's documentation: $4 per 1,000 searches "
        "and $5 per million tokens (input and output), Answers plan. Search country and "
        "language: `cite.brave-answers.country` and `.language` in indexgap.json.",
    "ассистент ИИ-браузера; API Sonar — тот же индекс, но не сам Comet":
        "AI browser assistant; the Sonar API is the same index, but not Comet itself",
    "ассистент ИИ-браузера": "AI browser assistant",
    "ассистент ИИ-браузера; индекс Brave Search": "AI browser assistant; Brave Search index",
    "Ассистенты ИИ-браузеров (Comet, Neon, Dia, Leo, Genspark, Fellou, Opera AI, Duck.ai, Kagi Assistant) спрашивай в новой пустой вкладке: с открытой страницей ассистент отвечает по ней, а не ищет. Copilot в Edge клади в `copilot`, Gemini в Chrome — в `gemini`, Алису AI в Яндекс Браузере — в `alice`, чат-бот Firefox — в папку его провайдера (`claude`, `chatgpt`…).":
        "Ask AI browser assistants (Comet, Neon, Dia, Leo, Genspark, Fellou, Opera AI, "
        "Duck.ai, Kagi Assistant) in a new empty tab: with a page open the assistant answers "
        "from that page instead of searching. Put Copilot in Edge into `copilot`, Gemini in "
        "Chrome into `gemini`, Alice AI in Yandex Browser into `alice`, and the Firefox "
        "chatbot into its provider's folder (`claude`, `chatgpt`…).",
    "ассистент браузера DuckDuckGo; модели OpenAI, Anthropic и других":
        "DuckDuckGo browser assistant; models by OpenAI, Anthropic and others",
    "ассистент браузера Orion; результаты поиска Kagi":
        "Orion browser assistant; Kagi search results",
}
