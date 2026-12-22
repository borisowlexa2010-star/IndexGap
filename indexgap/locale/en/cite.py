# -*- coding: utf-8 -*-
"""cite — замер цитируемости в ИИ-поиске, English."""

MESSAGES = {
    # ── ход выполнения ────────────────────────────────────────────────────────
    "Домен: {a0}": "Domain: {a0}",
    "Спросим: {a0}": "Will ask: {a0}",
    "Вопросов: {a0}   Прогонов на вопрос: {a1}   Всего вызовов: {a2}":
        "Questions: {a0}   Runs per question: {a1}   Calls in total: {a2}",
    "Вопросы взяты из семантики: {a0} шт.":
        "Questions taken from the keyword set: {a0}",
    "\nЭто пробный прогон: ничего не отправлено. Чтобы спросить по-настоящему — добавь --send. Вызовы платные, счёт придёт на твои ключи.":
        "\nThis was a dry run: nothing was sent. To ask for real, add --send. The "
        "calls cost money, and the bill lands on your keys.",
    "  … и ещё {a0}": "  … and {a0} more",
    "\nДоля прогонов, где домен попал в источники:":
        "\nShare of runs where the domain appeared in the sources:",
    "\nВопросы, где не процитировали ни разу: {a0} из {a1}":
        "\nQuestions with no citation at all: {a0} of {a1}",
    "      вместо вас: {a0}": "      cited instead: {a0}",
    "\nДанные: {a0}": "\nData: {a0}",

    # ── чего не хватает ───────────────────────────────────────────────────────
    "Ни одного ключа не найдено. Нужен хотя бы один:":
        "No key was found. At least one is needed:",
    "\n  Это единственная часть пакета, которой нужны ключи и деньги. Всё остальное работает без них.":
        "\n  This is the only part of the package that needs keys and money. "
        "Everything else works without them.",
    "ни одного ключа не найдено. Замер цитируемости — единственная часть пакета, которой нужны ключи и деньги; всё остальное работает без них.\n    Нужен хотя бы один:\n      {a0}":
        "no key was found. Measuring citations is the only part of this package "
        "that needs keys and money; everything else works without them.\n"
        "    At least one is needed:\n      {a0}",
    "нет ключа для {a0}: задай {a1}": "no key for {a0}: set {a1}",
    "Не указан домен, по которому считать цитируемость.\n    --domain example.com, либо `site` в indexgap.json.":
        "No domain given to look for in the sources.\n"
        "    --domain example.com, or `site` in indexgap.json.",
    "не указан домен: --domain example.com": "no domain given: --domain example.com",
    "Не заданы вопросы. Цитируют в ответе на вопрос пользователя, а не на запрос о компании, поэтому вопросы нужны настоящие.\n    --prompts questions.txt, или --prompt \"…\" несколько раз,\n    или --dataset keywords.csv, чтобы взять их из семантики.":
        "No questions given. Citations happen in answers to a user's question, "
        "not to a query about your company, so the questions have to be real "
        "ones.\n    --prompts questions.txt, or --prompt \"…\" repeated,\n"
        "    or --dataset keywords.csv to take them from your keyword set.",
    "Файл с вопросами {a0} не найден.": "Questions file {a0} not found.",
    "{a0}: ни одного вопроса.": "{a0}: not a single question.",
    "Неизвестный провайдер: {a0}. Доступны: {a1}":
        "Unknown provider: {a0}. Available: {a1}",
    "неизвестный провайдер: {a0}": "unknown provider: {a0}",
    "{a0} ответил {a1}. {a2}\n    Чаще всего это чужое имя модели или ключ без доступа к поиску. Имя модели задаётся в indexgap.json, раздел `cite`.":
        "{a0} answered {a1}. {a2}\n    Usually that is a model name it does not "
        "know, or a key without access to search. The model name goes in "
        "indexgap.json, section `cite`.",
    "{a0} недоступен: {a1}": "{a0} is unreachable: {a1}",
    "{a0} вернул не JSON": "{a0} did not return JSON",

    # ── оговорки, без которых цифру нельзя показывать ─────────────────────────
    "Замерен API, а не приложение. Совпадение с тем, что видит человек в ChatGPT или Gemini, есть, равенства нет — и в первую очередь потому, что в приложении поиск включается иначе.":
        "What was measured is the API, not the app. It overlaps with what a "
        "person sees in ChatGPT or Gemini, but it is not the same thing — first "
        "of all because search is triggered differently in the app.",
    "Ответ недетерминирован: тот же вопрос дважды даёт разные источники. Поэтому в таблице доля прогонов, а не «да/нет». Одного прогона не хватает ни на какой вывод.":
        "The answer is not deterministic: the same question twice returns "
        "different sources. That is why the table shows a share of runs, not "
        "yes/no. One run is not enough for any conclusion.",
    "Цитируемость почти не зависит от того, что можно поправить в файлах проекта. По данным Ahrefs на 75 000 брендов она сильнее всего связана с упоминаниями вне сайта (0,66–0,74), а с числом страниц — 0,19. Этот замер — термометр, а не лечение.":
        "Being cited depends very little on anything you can fix in the project's "
        "files. Across 75,000 brands Ahrefs found it correlates most with "
        "mentions off your site (0.66–0.74) and with page count at 0.19. This "
        "measurement is a thermometer, not a cure.",
    "Единственный из четырёх, кто по замыслу отвечает с источниками. Ближе всех к тому, что видит человек в самом сервисе.":
        "The only one of the four designed to answer with sources. The closest to "
        "what a person sees in the service itself.",
    "Поиск включается инструментом, и модель сама решает, искать ли. В самом ChatGPT это работает иначе — цифры близки, но не равны.":
        "Search is switched on by a tool, and the model decides whether to search "
        "at all. In ChatGPT itself this works differently — the numbers are close, "
        "not equal.",
    "Grounding через API — не то же самое, что AI Overviews в обычной выдаче Google. Считать одним нельзя.":
        "Grounding through the API is not the same as AI Overviews in Google's "
        "ordinary results. They cannot be counted as one thing.",
    "Ищет и по вебу, и по X. Доля источников из X в ответах заметна — это особенность сервиса, а не вашего сайта.":
        "It searches both the web and X. The share of X sources in the answers is "
        "noticeable — that is a property of the service, not of your site.",

    # ── справка по аргументам ─────────────────────────────────────────────────
    "замер цитируемости в ИИ-поиске (нужны свои ключи)":
        "measure citations in AI search (needs your own keys)",
    "домен, который ищем в источниках": "the domain to look for in the sources",
    "название бренда — ищется в тексте ответа":
        "the brand name — looked for in the answer text",
    "файл с вопросами, по одному в строке": "file of questions, one per line",
    "вопрос; можно повторять": "a question; repeatable",
    "взять вопросы из семантики": "take the questions from the keyword set",
    "сколько вопросов взять из семантики":
        "how many questions to take from the keyword set",
    "кого спрашивать; по умолчанию всех, чей ключ найден. all — то же, но с одной строкой о "
    "пропущенных без ключа. brave — позиции в выдаче Brave Search (BRAVE_API_KEY), только по "
    "имени":
        "who to ask; by default everyone whose key was found. all does the same and adds one "
        "line naming the providers skipped for lack of a key. brave gives positions in Brave "
        "Search results (BRAVE_API_KEY) and is only used when named",
    "Пропущены без ключа ({a0}): {a1}": "Skipped, no key ({a0}): {a1}",
    "провайдер": "provider",
    "способ": "collected via",
    "вопросов": "prompts",
    "цитируют": "cite you",
    "ошибок": "errors",
    "; способ сбора: {a0}": "; collected via: {a0}",
    "есть ли домен в последнем индексе Common Crawl: два-три бесплатных запроса к "
    "index.commoncrawl.org, без ключа; домен — из значения, --domain или indexgap.json":
        "whether the domain is in the latest Common Crawl index: two or three free requests to "
        "index.commoncrawl.org, no key; the domain comes from the value, --domain or "
        "indexgap.json",
    "прогонов на вопрос: ответ недетерминирован, одного мало":
        "runs per question: the answer is not deterministic, one is not enough",
    "действительно спросить; без него — пробный прогон":
        "actually ask; without it this is a dry run",
    '{a0}: не JSON замера cite ({a1})':
        '{a0}: not a cite measurement JSON ({a1})',
    '{a0}: это не результат `indexgap cite --send` — нет поля results':
        '{a0}: this is not the output of `indexgap cite --send` — there is no results field',
    'Файл замера {a0} не найден.':
        'Measurement file {a0} not found.',

    # ── 1.33: Brave Search — поисковая выдача, не ответ ИИ ─────────────────────
    "      конкуренты: {a0}": "      competitors: {a0}",
    "      сторонние страницы выше вас: {a0}": "      third-party pages above you: {a0}",
    "  ! Brave — поисковая выдача, а не ответ ИИ: в отчёте «позиция в Brave», отдельно от цитирований и рекомендаций.":
        "  ! Brave is a search results page, not an AI answer: the report says “position in "
        "Brave”, apart from citations and recommendations.",
    "  ! Это позиция в Brave, а не «цитирует Claude»: Claude ищет не в каждом ответе, и с 05.2026 у Anthropic второй поисковый субпроцессор.":
        "  ! This is a position in Brave, not “Claude cites you”: Claude does not search in "
        "every answer, and since 05.2026 Anthropic has a second search subprocessor.",
    "  Brave не сообщает точного числа: это страницы, которые он отдал в выдаче.":
        "  Brave does not report an exact count: these are the pages it returned.",
    "  Brave отдаёт не больше {a0} результатов на запрос site:, а показано не всё: настоящее число страниц в индексе больше.":
        "  Brave returns at most {a0} results for a site: query and there were more: the real "
        "number of indexed pages is higher.",
    "  ваш домен в топ-20 Brave: {a0} из {a1} вопросов, в топ-10: {a2}":
        "  your domain in the Brave top 20: {a0} of {a1} questions, in the top 10: {a2}",
    "--brave-site: нужен домен, например example.com":
        "--brave-site: a domain is required, e.g. example.com",
    "Brave Search API вернул не JSON": "Brave Search API returned something other than JSON",
    "Brave Search API недоступен: {a0}": "Brave Search API is unreachable: {a0}",
    "Brave Search API ответил {a0}. {a1}": "Brave Search API answered {a0}. {a1}",
    "Brave Search API: запросов {a0} (по одному на вопрос, топ-{a1}), около ${a2:.3f} — {a3} $ за 1000 запросов, {a4} $ бесплатных кредитов в месяц (цена на {a5})":
        "Brave Search API: {a0} requests (one per question, top {a1}), about ${a2:.3f}: ${a3} "
        "per 1,000 requests, ${a4} of free credits a month (price as of {a5})",
    "Brave Search — поисковая выдача, не ответ ИИ (топ-20 на вопрос):":
        "Brave Search, a search results page and not an AI answer (top 20 per question):",
    "Brave, site:{a0}: видно страниц — {a1} (запросов: {a2})":
        "Brave, site:{a0}: pages visible: {a1} (requests: {a2})",
    "Brave, site:{a0}: до {a1} запросов по {a2} результатов, не больше ${a3:.3f} ({a4} $ за 1000 запросов, цена на {a5})":
        "Brave, site:{a0}: up to {a1} requests of {a2} results, at most ${a3:.3f} (${a4} per "
        "1,000 requests, price as of {a5})",
    "Нет ключа Brave Search API: задай {a0}": "No Brave Search API key: set {a0}",
    "нет ключа Brave Search API: задай {a0}": "no Brave Search API key: set {a0}",
    "в топ-20 Brave нет": "not in the Brave top 20",
    "позиция в Brave: {a0}": "position in Brave: {a0}",
    "сколько страниц сайта видно в Brave по запросу site: (до 10 запросов, нужны BRAVE_API_KEY и --send)":
        "how many of the site's pages Brave shows for a site: query (up to 10 requests; needs "
        "BRAVE_API_KEY and --send)",
    "  ! домен бренда не задан, цитирование вашего сайта не посчитать: добавь --site https://… или domain в brand.json":
        "  ! the brand's domain is not set, so citations of your site cannot be counted: add "
        "--site https://… or domain in brand.json",
}
