# -*- coding: utf-8 -*-
"""topvisor — English. `indexgap topvisor projects|positions|answers`, Topvisor API v2."""

MESSAGES = {
    # ── topvisor.py ─────────────────────────────────────────────────────────
    "Для Topvisor API нужны {a0}: ключ API и номер пользователя (Настройки аккаунта Топвизора → API; ключ выдаётся после пополнения баланса). Сохранить: indexgap integrations set {a1}":
        "The Topvisor API needs {a0}: the API key and the user ID (Topvisor account "
        "settings → API; a key is issued only after the balance is topped up). Save it: "
        "indexgap integrations set {a1}",
    "ошибка API": "API error",
    "ключ не принят — проверь {a0} и {a1}": "the key was refused — check {a0} and {a1}",
    "лимит API: не больше 5 одновременных запросов с IP и на User-Id — повтори позже":
        "API limit: at most 5 concurrent requests per IP and per User-Id — try again later",
    "пустой ответ API": "empty API response",
    "выборка длиннее {a0} страниц — остальное не прочитано":
        "the listing is longer than {a0} pages — the rest was not read",
    "проекта {a0} нет среди проектов этого аккаунта":
        "project {a0} is not among this account's projects",
    "у проекта {a0} нет регионов с индексом {a1}; есть: {a2}":
        "project {a0} has no regions with index {a1}; it has: {a2}",
    "у проекта {a0} нет включённых регионов": "project {a0} has no enabled regions",
    "в проекте {a0} нет регионов Яндекса или Google — ответов ИИ там нет":
        "project {a0} has no Yandex or Google regions — there are no AI answers there",
    "в окне {a0} — {a1} проверок позиций не было":
        "there were no rank checks between {a0} and {a1}",
    "{a0}: дата в виде ГГГГ-ММ-ДД, а не «{a1}»": "{a0}: a date as YYYY-MM-DD, not “{a1}”",
    "--from {a0} позже --to {a1}": "--from {a0} is later than --to {a1}",
    "--regions: индексы регионов числами через запятую (их печатает indexgap topvisor projects), а не «{a0}»":
        "--regions: region indexes as numbers separated by commas (indexgap topvisor "
        "projects prints them), not “{a0}”",

    # ── cli.py: indexgap topvisor ───────────────────────────────────────────
    "topvisor {a0}: нужен --project-id — номер проекта Топвизора (его печатает indexgap topvisor projects).":
        "topvisor {a0}: --project-id is required — the Topvisor project ID (indexgap "
        "topvisor projects prints it).",
    "--project-id: номер проекта Топвизора числом, а не «{a0}»":
        "--project-id: the Topvisor project ID as a number, not “{a0}”",
    "Topvisor API, пробный прогон: в сеть не хожу. С --fetch уйдут эти запросы (бесплатно; ключ — {a0}, пользователь — {a1}):":
        "Topvisor API, dry run: no network. With --fetch these requests go out (free; "
        "key: {a0}, user: {a1}):",
    "  Результат лёг бы в {a0}": "  The result would go to {a0}",
    "Topvisor: проектов {a0}": "Topvisor: {a0} projects",
    "    регион {a0}: {a1}, {a2} (ключ {a3}, язык {a4}, устройство {a5})":
        "    region {a0}: {a1}, {a2} (key {a3}, language {a4}, device {a5})",
    "  JSON → {a0}": "  JSON → {a0}",
    "Topvisor, позиции проекта {a0} за {a1} — {a2}: строк {a3}, ключей {a4}, дат {a5}":
        "Topvisor, positions of project {a0} for {a1} — {a2}: {a3} rows, {a4} keywords, "
        "{a5} dates",
    "  CSV → {a0}; дальше: indexgap plan --positions topvisor={a0} или indexgap ctr-gap … --positions topvisor={a0}":
        "  CSV → {a0}; next: indexgap plan --positions topvisor={a0} or indexgap ctr-gap … "
        "--positions topvisor={a0}",
    "Topvisor, ответы ИИ проекта {a0} на {a1}: ключей {a2}, ответов {a3} (Алиса AI — alice, Google AI Overviews — aioverview)":
        "Topvisor, AI answers of project {a0} on {a1}: {a2} keywords, {a3} answers (Alice "
        "AI is alice, Google AI Overviews is aioverview)",
    "  JSON → {a0}; дальше: indexgap cite --import-answers {a0} --prompts prompts.csv --brand brand.json — вопросы набора должны совпадать с ключами проекта":
        "  JSON → {a0}; next: indexgap cite --import-answers {a0} --prompts prompts.csv "
        "--brand brand.json — the prompts of the set must match the project's keywords",
    "  Ответов нет: в проекте не включён сбор ответов ИИ или блока не было. Тексты Топвизор хранит один месяц.":
        "  No answers: collecting AI answers is off in the project, or there was no AI "
        "block. Topvisor keeps the texts for one month.",
    "Topvisor API: projects — проекты и регионы; positions — позиции в CSV для plan и ctr-gap; answers — ответы Алисы AI и AI Overviews для cite --import-answers":
        "Topvisor API: projects — projects and regions; positions — rankings as CSV for "
        "plan and ctr-gap; answers — Alice AI and AI Overviews answers for cite "
        "--import-answers",
    "projects — проекты, поисковики и индексы регионов; positions — история позиций; answers — тексты ответов ИИ по ключам":
        "projects — projects, search engines and region indexes; positions — ranking "
        "history; answers — AI answer texts per keyword",
    "номер проекта Топвизора; для positions и answers":
        "the Topvisor project ID; for positions and answers",
    "индексы регионов проекта через запятую; по умолчанию все включённые":
        "the project's region indexes separated by commas; all enabled ones by default",
    "начало периода; по умолчанию 30 дней назад": "start of the period; 30 days ago by default",
    "конец периода; по умолчанию сегодня. answers берёт последнюю дату проверки в периоде":
        "end of the period; today by default. answers takes the last check date in the "
        "period",
    "файл результата: positions — CSV (по умолчанию topvisor-positions.csv), answers — JSON (topvisor-answers.json), projects — JSON по желанию":
        "result file: positions — CSV (topvisor-positions.csv by default), answers — JSON "
        "(topvisor-answers.json), projects — optional JSON",
    "действительно сходить в Topvisor API; без него — пробный прогон, который печатает запросы":
        "actually call the Topvisor API; without it — a dry run that prints the requests",
    '    регион {a0}: {a1}, {a2} — ответов {a3}':
        '    region {a0}: {a1}, {a2} — answers {a3}',
    '  Алиса AI: по региону Яндекса ответов нет. Обычно это значит, что в проекте Топвизора не включён сбор ответов ИИ для Яндекса.':
        '  Alice AI: no answers for a Yandex region. This usually means that AI answer collection is not turned on for Yandex in the Topvisor project.',
    '  Ответы из разных регионов лягут в замер как повторы одного вопроса; для одного рынка выбери его через --regions.':
        '  Answers from different regions enter the measurement as repeats of one prompt; for a single market, pick it with --regions.',
    'Топвизор: проекты и регионы':
        'Topvisor: projects and regions',
    'Проекты аккаунта Топвизора с поисковиками и индексами регионов — их ждут topvisor_positions и topvisor_answers. Только чтение. Сеть — с fetch и send: true; без них показывает запросы, которые ушли бы. Ключи TOPVISOR_API_KEY и TOPVISOR_USER_ID берутся из окружения или хранилища.':
        "The Topvisor account's projects with search engines and region indexes, which topvisor_positions and topvisor_answers need. Read-only. The network needs fetch and send: true; without them it shows the requests it would send. TOPVISOR_API_KEY and TOPVISOR_USER_ID come from the environment or the key store.",
    'Топвизор: позиции в Яндексе и Google':
        'Topvisor: Yandex and Google rankings',
    'История позиций проекта Топвизора: ключ, позиция, адрес, частота, дата, поисковик, регион. CSV в out_dir читает indexgap plan --positions. Только чтение. Сеть — с fetch и send: true; без них показывает запросы.':
        'The ranking history of a Topvisor project: keyword, position, URL, volume, date, engine, region. indexgap plan --positions reads the CSV in out_dir. Read-only. The network needs fetch and send: true; without them it shows the requests.',
    'Топвизор: ответы Алисы AI и Google AI Overviews':
        'Topvisor: Alice AI and Google AI Overviews answers',
    'Тексты и источники ответов ИИ по ключам проекта Топвизора на последнюю дату проверки; файл из out_dir читает cite_import. Нужен включённый в проекте сбор ответов ИИ. Только чтение. Сеть — с fetch и send: true; без них показывает запросы.':
        "Texts and sources of AI answers for a Topvisor project's keywords on the last check date; cite_import reads the file in out_dir. AI answer collection must be on in the project. Read-only. The network needs fetch and send: true; without them it shows the requests.",
    'номер проекта Топвизора (его даёт topvisor_projects)':
        'the Topvisor project ID (topvisor_projects returns it)',
    'индексы регионов через запятую, например 1,2; по умолчанию все':
        'region indexes separated by commas, e.g. 1,2; all by default',
    'начало периода, ГГГГ-ММ-ДД; по умолчанию 30 дней назад':
        'start of the period, YYYY-MM-DD; 30 days ago by default',
    'конец периода, ГГГГ-ММ-ДД; по умолчанию сегодня':
        'end of the period, YYYY-MM-DD; today by default',
    'сходить в Topvisor API':
        'call the Topvisor API',
}
