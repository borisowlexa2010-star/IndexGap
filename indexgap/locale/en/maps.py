# -*- coding: utf-8 -*-
"""maps — English. Карты: `indexgap maps`, группа «Maps» в analytics, переходы с карт в doctor --logs."""

MESSAGES = {
    # cli: indexgap maps
    "карты (Google Maps, Яндекс Карты, 2ГИС, Naver…): какие карточки нужны рынкам проекта, "
    "есть ли они в brand.json, сверка NAP и выгрузка Business Profile Performance API":
        "maps (Google Maps, Yandex Maps, 2GIS, Naver…): which listings the project's markets "
        "need, whether brand.json has them, a NAP check and the Business Profile Performance "
        "API export",
    "brand.json: profiles — адреса карточек, website_links — ссылки на сайт из карточек, "
    "facts — название, адрес, телефон; по умолчанию \"brand\" из indexgap.json или "
    "brand.json рядом с ним":
        "brand.json: profiles — listing addresses, website_links — the website links in the "
        "listings, facts — name, address, phone; by default \"brand\" from indexgap.json or "
        "brand.json next to it",
    "скачать карточки из brand.json и сверить название, индекс и телефон. Без флага сеть не "
    "трогается":
        "download the listings from brand.json and check the name, postal code and phone. "
        "Without the flag the network is not touched",
    "JSON-ответ Business Profile Performance API (fetchMultiDailyMetricsTimeSeries); можно "
    "несколько":
        "a JSON response of the Business Profile Performance API "
        "(fetchMultiDailyMetricsTimeSeries); may be repeated",
    "вывести результат в JSON": "print the result as JSON",
    "записать результат и находки в JSON": "write the result and the findings to JSON",
    "код возврата 1, если есть находки — для CI": "exit code 1 when there are findings — for CI",

    "Карты по рынкам (справочник от {a0}). Это справка о том, где ищут организации, а не "
    "прогноз переходов.":
        "Maps by market (reference dated {a0}). It says where people look for businesses; it "
        "does not forecast visits.",
    "\nСверка карточек с brand.json (название, индекс, телефон):":
        "\nListings checked against brand.json (name, postal code, phone):",
    "  Адресов карточек в brand.json нет: добавь \"profiles\": {\"google-maps\": \"https://…\"}.":
        "  brand.json has no listing addresses: add \"profiles\": {\"google-maps\": \"https://…\"}.",
    "\nКарточки не скачивались: добавь --fetch, чтобы сверить название, индекс и телефон с "
    "brand.json.":
        "\nThe listings were not downloaded: add --fetch to check the name, postal code and phone "
        "against brand.json.",
    "\nGoogle Business Profile: выгрузка Performance API":
        "\nGoogle Business Profile: Performance API export",
    "период": "period",
    "  Показы — уникальные пользователи за день (так считает API); звонки — нажатия кнопки, а "
    "не состоявшиеся разговоры.":
        "  Views count a user once a day (as the API does); calls are taps on the button, not "
        "calls that took place.",
    "\nЕсть ли карточки на этих картах, проверит --brand brand.json (поле profiles, как у "
    "indexgap entity).":
        "\n--brand brand.json checks whether you have listings on these maps (the profiles field, "
        "as in indexgap entity).",
    "Переходы с карт в GA4 и Метрике — indexgap analytics; в логах — doctor --logs. Выгрузки "
    "Яндекс Бизнеса, Apple Business Connect и 2ГИС пока не читаются: их столбцы не "
    "подтверждены.":
        "Map traffic in GA4 and Metrica: indexgap analytics; in the logs: doctor --logs. Exports "
        "of Yandex Business, Apple Business Connect and 2GIS are not read yet: their columns are "
        "not confirmed.",

    # maps.py
    "ключевая": "key",
    "ещё": "also",
    "карточка есть": "listed",
    "карточки нет": "not listed",
    "brand.json не задан": "no brand.json",
    "показы в Картах": "views on Maps",
    "показы в Поиске": "views on Search",
    "звонки": "calls",
    "маршруты": "directions",
    "клики на сайт": "website clicks",
    "## GA4 и Метрика: группа «Maps» — переходы с карт":
        "## GA4 and Metrica: a \"Maps\" group for visits from maps",
    "GA4: в той же своей группе каналов добавь канал «Maps» с условием «Источник сеанса» "
    "соответствует регулярному выражению:":
        "GA4: in the same custom channel group add a \"Maps\" channel where Session source "
        "matches the regular expression:",
    "или «Канал сеанса» (medium) точно совпадает с {a0}. Поставь «Maps» выше Organic Search и "
    "Referral.":
        "or Session medium exactly matches {a0}. Put \"Maps\" above Organic Search and Referral.",
    "Без меток клик из карточки Google часто записывается как google / organic, а из "
    "приложений карт — как прямой заход: размечай ссылку на сайт в каждой карточке (indexgap "
    "maps --brand brand.json покажет, какую).":
        "Without tags a click from a Google listing is often recorded as google / organic, and "
        "one from a map app as a direct visit: tag the website link in every listing (indexgap "
        "maps --brand brand.json shows which).",
    "Яндекс Метрика: сегмент «Переходы с карт», условие по полю «Реферер»:":
        "Yandex Metrica: a \"Visits from maps\" segment, condition on the Referrer field:",
    "Пути вроде yandex.ru/maps видны, только если карта передала полный адрес: по умолчанию "
    "браузер отдаёт чужому сайту лишь домен. Действия в самой карточке Яндекса — в отчёте "
    "«Целевые события на Яндексе».":
        "Paths such as yandex.ru/maps are visible only when the map sent the full address: by "
        "default a browser gives another site only the domain. Actions inside the Yandex "
        "listing are in the \"Target events on Yandex\" report.",
    "Домены карт: {a0} (indexgap/data/maps.json, {a1})": "Map hosts: {a0} (indexgap/data/maps.json, {a1})",
    "{a0}: website_links — объект, где у карты адрес сайта из её карточки":
        "{a0}: website_links is an object mapping a map to the website address in its listing",
    "{a0}: это не ответ Business Profile Performance API — нет "
    "multiDailyMetricTimeSeries[].dailyMetricTimeSeries[]. Другие выгрузки карт пока не "
    "читаются: их столбцы не подтверждены.":
        "{a0}: not a Business Profile Performance API response — no "
        "multiDailyMetricTimeSeries[].dailyMetricTimeSeries[]. Other map exports are not read "
        "yet: their columns are not confirmed.",
    "{a0}: значение {a1} у {a2} — не число": "{a0}: value {a1} of {a2} is not a number",
    "{a0}: на рынках {a1} это ключевая карта, а карточки {a2} в brand.json нет (profiles)":
        "{a0}: a key map in {a1}, and brand.json has no {a2} listing (profiles)",
    "{a0}: ссылка на сайт в карточке без UTM — переход с карты в аналитике сольётся с поиском "
    "или прямыми заходами. Например: {a1}":
        "{a0}: the website link in the listing has no UTM tags — a visit from the map will merge "
        "with search or direct visits in analytics. For example: {a1}",

    # doctor --logs
    "\nЛюди с карт (по реферу и utm_source): {a0} переход(ов)":
        "\nPeople from maps (by referrer and utm_source): {a0} visit(s)",
    "  Это нижняя граница: приложения карт обычно не передают referrer, а переход с "
    "google.com/maps без меток выглядит как поиск. Ссылки в карточках размечай UTM — indexgap "
    "maps --brand brand.json.":
        "  This is a lower bound: map apps usually send no referrer, and an untagged visit from "
        "google.com/maps looks like search. Tag the links in your listings with UTM — indexgap "
        "maps --brand brand.json.",

    # repair / report
    "Заведи карточку в кабинете этой карты (Google Business Profile, Яндекс Бизнес, 2ГИС, "
    "Naver Smart Place…), пройди проверку владельца и впиши адрес карточки в profiles в "
    "brand.json.":
        "Create the listing in this map's owner console (Google Business Profile, Yandex "
        "Business, 2GIS, Naver Smart Place…), complete the owner verification and add the "
        "listing address to profiles in brand.json.",
    "Поставь в ссылку на сайт в карточке метки UTM — например "
    "utm_source=google-maps&utm_medium=maps&utm_campaign=listing — и добавь канал «Maps» из "
    "`indexgap analytics` в GA4.":
        "Add UTM tags to the website link in the listing — for example "
        "utm_source=google-maps&utm_medium=maps&utm_campaign=listing — and add the \"Maps\" "
        "channel from `indexgap analytics` to GA4.",
    "На ключевой карте рынка проекта у бренда нет карточки.":
        "The brand has no listing on a key map of the project's market.",
    "Ссылка на сайт из карточки на карте без меток UTM.":
        "The website link in a map listing has no UTM tags.",
}
