# -*- coding: utf-8 -*-
"""markets — English. Карта рынков, Не-Google слой, Яндекс Вебмастер, Wordstat."""

MESSAGES = {
    # ── markets.py ──────────────────────────────────────────────────────────
    "markets в indexgap.json — список кодов стран (\"RU\", \"KZ\"), а там {a0}":
        "markets in indexgap.json is a list of country codes (\"RU\", \"KZ\"), but it holds {a0}",
    "рынков {a0} в карте нет — известны: {a1}":
        "markets {a0} are not on the map — known: {a1}",
    "рынок {a0}: на индекс {a1} приходится {a2}% поиска, а выгрузки консоли «{a3}» в прогоне нет — добавь --indexed {a4}=файл":
        "market {a0}: the {a1} index serves {a2}% of searches, and this run has no export "
        "from “{a3}” — add --indexed {a4}=file",
    "\nНе-Google слой (рынки {a0}):": "\nThe non-Google layer (markets {a0}):",
    "  на этих рынках других поисковиков с отдельной консолью нет":
        "  these markets have no other search engine with a console of its own",
    "выгрузка есть": "export present",
    "выгрузки нет — консоль обязательна": "no export — this console is required",
    "выгрузки нет, по желанию": "no export, optional",
    "! {a0}: выгрузки нет, а это главный поисковик рынков проекта":
        "! {a0}: no export, and it is the main search engine of the project's markets",
    "  Подключено — значит, в прогоне есть выгрузка --indexed этой консоли. Какие консоли нужны рынкам, печатает `indexgap markets`.":
        "  Present means this run has an --indexed export from that console. "
        "`indexgap markets` prints which consoles the markets need.",

    # ── cli.py: indexgap markets ────────────────────────────────────────────
    "карта рынков: какие поисковики и консоли нужны странам проекта":
        "market map: which search engines and consoles the project's countries need",
    "коды стран через запятую; по умолчанию — \"markets\" из indexgap.json":
        "comma-separated country codes; by default \"markets\" from indexgap.json",
    "путь к indexgap.json; по умолчанию ищется в текущем каталоге":
        "path to indexgap.json; by default looked up in the current directory",
    "вывести карту в JSON": "print the map as JSON",
    "Рынки не заданы: --countries RU,KZ или \"markets\": [\"RU\", \"KZ\"] в indexgap.json. Известны: {a0}":
        "No markets given: --countries RU,KZ or \"markets\": [\"RU\", \"KZ\"] in "
        "indexgap.json. Known: {a0}",
    "Рынки из {a0}: {a1}": "Markets from {a0}: {a1}",
    "Доли поиска — {a0}; месяц указан у каждой страны. Это справка о том, где ищут люди, а не прогноз трафика сайта.":
        "Search shares — {a0}; each country shows its month. This says where people "
        "search, not what traffic a site will get.",
    "своей консоли нет": "no console of its own",
    " (индекс {a0})": " ({a0} index)",
    "\nОбязательные консоли (у индекса от {a0}% поиска хотя бы на одном рынке):":
        "\nRequired consoles (the index serves {a0}% of searches or more in at least one market):",
    "      {a0} — в doctor: --indexed {a1}=файл": "      {a0} — in doctor: --indexed {a1}=file",
    "По желанию: {a0}": "Optional: {a0}",
    "\nГде ИИ-ответы берут страницы (поверхность → индекс):":
        "\nWhere AI answers take pages from (surface → index):",
    " (частично)": " (partly)",
    "\nСпрос: {a0}": "\nDemand: {a0}",
    "\nВ doctor те же рынки задаются полем \"markets\" в indexgap.json: появится блок «Не-Google слой» и находка market-engine-missing, если выгрузки нужной консоли в прогоне нет.":
        "\nFor doctor, set the same markets as \"markets\" in indexgap.json: it adds the "
        "“non-Google layer” block and the market-engine-missing finding when the run "
        "has no export from a console the markets need.",

    # ── cli.py: notify --yandex-recrawl ─────────────────────────────────────
    "с --send ещё и поставить изменённые адреса в очередь переобхода Яндекс Вебмастера, в пределах суточной квоты из API. Токен — YANDEX_WEBMASTER_TOKEN":
        "with --send, also put the changed URLs into the Yandex Webmaster recrawl queue, "
        "within the daily quota read from the API. Token: YANDEX_WEBMASTER_TOKEN",
    "--yandex-recrawl --send: нужен OAuth-токен Яндекс Вебмастера в переменной окружения {a0}.":
        "--yandex-recrawl --send: needs a Yandex Webmaster OAuth token in the {a0} "
        "environment variable.",
    "Яндекс Вебмастер, переобход: {a0} URL встали бы в очередь. Бесплатно; сколько примет — решит суточная квота сайта, её прочитаю из API при --send (токен — {a1}).":
        "Yandex Webmaster recrawl: {a0} URLs would be queued. Free; how many are taken "
        "depends on the site's daily quota, read from the API with --send (token: {a1}).",
    "Яндекс Вебмастер, переобход: суточная квота {a0}, осталось {a1}":
        "Yandex Webmaster recrawl: daily quota {a0}, {a1} left",
    "  в очередь переобхода: {a0} из {a1}": "  queued for recrawl: {a0} of {a1}",
    "  ! остановился: {a0}": "  ! stopped: {a0}",
    "  не поместились в квоту: {a0} — Яндекс узнает о них через IndexNow, в очередь Вебмастера они не встанут повторно":
        "  over the quota: {a0} — Yandex learns about them through IndexNow; they will "
        "not be queued in Webmaster again",

    # ── yandex_webmaster.py ─────────────────────────────────────────────────
    "Для переобхода в Яндекс Вебмастере нужен OAuth-токен в переменной окружения {a0}.":
        "A Yandex Webmaster recrawl needs an OAuth token in the {a0} environment variable.",
    "токен не принят — проверь {a0} и права приложения на Вебмастер":
        "the token was refused — check {a0} and the app's Webmaster permission",
    "сайт не найден или не подтверждён в Вебмастере этого аккаунта":
        "the site is not found or not verified in this account's Webmaster",
    "суточная квота переобхода исчерпана — остальное уйдёт завтра":
        "the daily recrawl quota is used up — the rest goes tomorrow",
    "адрес не принят: он не с этого сайта или записан неверно":
        "the URL was refused: it is not on this site or is malformed",
    "сайта {a0} нет среди сайтов этого аккаунта Вебмастера — добавь и подтверди его":
        "{a0} is not among this Webmaster account's sites — add and verify it",

    # ── sources.py: Wordstat ────────────────────────────────────────────────
    "частотность для Яндекса — {a0}: {a1}, не больше {a2} запросов в час и {a3} в сутки (данные {a4}; {a5})":
        "Yandex search volumes — {a0}: {a1}, at most {a2} requests an hour and {a3} a day "
        "(as of {a4}; {a5})",
    "API Директа ответил {a0}: {a1}. Повтор не поможет — бери частотность из {a2} ({a3})":
        "The Direct API answered {a0}: {a1}. Retrying will not help — take search volumes "
        "from {a2} ({a3})",

    # ── находки ─────────────────────────────────────────────────────────────
    "robots.txt закрывает YandexAdditional: Алиса AI не возьмёт материалы сайта в свои ответы; на поиск Яндекса не влияет":
        "robots.txt blocks YandexAdditional: Alice AI will not use the site's material in "
        "its answers; Yandex Search is not affected",
    "Если ответы Алисы AI нужны, убери `Disallow` из группы `User-agent: YandexAdditional` в robots.txt. Если запрет сознательный, оставь его и добавь находку в `ignore`.":
        "If Alice AI's answers matter, remove the `Disallow` from the "
        "`User-agent: YandexAdditional` group in robots.txt. If the block is deliberate, keep "
        "it and add the finding to `ignore`.",
    "Подключи сайт к консоли этого поисковика, выгрузи страницы и передай выгрузку в doctor через --indexed (например --indexed yandex=webmaster.csv). Какие консоли нужны рынкам проекта, печатает `indexgap markets`.":
        "Add the site to that search engine's console, export the pages and pass the export "
        "to doctor with --indexed (for example --indexed yandex=webmaster.csv). "
        "`indexgap markets` prints which consoles the project's markets need.",
    "В robots.txt закрыт YandexAdditional: материалы сайта не попадут в ответы Алисы AI.":
        "robots.txt blocks YandexAdditional: the site's material will not reach Alice AI's answers.",
    "У рынка проекта есть поисковик с долей от 10%, а данных по нему в прогоне нет.":
        "A project market has a search engine with a share of 10% or more, and the run has no "
        "data for it.",
}
