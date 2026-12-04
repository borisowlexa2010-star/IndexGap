# -*- coding: utf-8 -*-
"""entity — English. Профили бренда вне сайта и Common Crawl: `indexgap entity`, `cite --common-crawl`."""

MESSAGES = {
    "профили бренда вне сайта (Crunchbase, Wikidata, отзывы, карты) и сверка фактов с brand.json":
        "the brand's profiles off the site (Crunchbase, Wikidata, reviews, maps) and a check of "
        "their facts against brand.json",
    "brand.json (brand, domain, facts, profiles) или название бренда; по умолчанию \"brand\" "
    "из indexgap.json или brand.json рядом с ним":
        "brand.json (brand, domain, facts, profiles) or the brand name; by default \"brand\" "
        "from indexgap.json or brand.json next to it",
    "есть ли домен в последнем индексе Common Crawl: два-три бесплатных запроса к "
    "index.commoncrawl.org, без ключа; домен — из значения или domain в brand.json. То же, "
    "что cite --common-crawl":
        "whether the domain is in the latest Common Crawl index: two or three free requests to "
        "index.commoncrawl.org, no key; the domain comes from the value or the domain in "
        "brand.json. The same as cite --common-crawl",
    "скачать профили из brand.json (Wikidata — через API по QID) и сверить факты. Без флага сеть "
    "не трогается":
        "download the profiles listed in brand.json (Wikidata through its API by QID) and check "
        "their facts. Without the flag the network is not touched",
    "записать чек-лист и находки в JSON": "write the checklist and the findings to JSON",
    "код возврата 1, если факты в профилях расходятся с brand.json — для CI":
        "exit code 1 when facts in the profiles differ from brand.json — for CI",

    "Справочники о компаниях": "Company databases",
    "Отзывы и рейтинги": "Reviews and ratings",
    "Магазины приложений": "App stores",
    "Карты и справочники организаций": "Maps and business directories",
    "Другие профили из brand.json": "Other profiles from brand.json",
    "страница часто закрыта входом — тогда статус «не прочитано»":
        "the page is often behind a login, and then it is reported as unread",
    "с --fetch читается через API Wikidata по QID": "with --fetch it is read through the "
                                                    "Wikidata API by QID",
    "название": "name",
    "год основания": "founding year",
    "адрес": "address",
    "телефон": "phone",
    "почта": "email",
    "цены": "prices",
    "сайт": "website",
    "совпадает": "matches",
    "расходится": "differs",
    "адрес не указан": "no address given",

    "{a0}: facts — объект с полями name, founded, address, phone, email, prices":
        "{a0}: facts must be an object with the fields name, founded, address, phone, email, "
        "prices",
    "{a0}: facts.{a1} — строка, число или список строк":
        "{a0}: facts.{a1} must be a string, a number or a list of strings",
    "{a0}: profiles — объект, где у площадки адрес или список адресов":
        "{a0}: profiles must be an object mapping a site to an address or a list of addresses",
    "нет QID: в profiles.wikidata нужен Q-номер или адрес элемента":
        "no QID: profiles.wikidata needs a Q number or the item's address",
    "ответ Wikidata — не JSON": "the Wikidata answer is not JSON",
    "{a0}: на странице профиля нет названия «{a1}» — профиль чужой, переименован или устарел":
        "{a0}: the profile page does not name “{a1}” — it belongs to someone else, was renamed "
        "or is out of date",
    "{a0}, {a1}: в профиле «{a2}», а в brand.json «{a3}»":
        "{a0}, {a1}: the profile says “{a2}”, brand.json says “{a3}”",

    "Профили «{a0}» вне сайта (справочник от {a1})":
        "Profiles of “{a0}” off the site (reference list of {a1})",
    "Факты из brand.json: {a0}": "Facts from brand.json: {a0}",
    "  ! В brand.json нет facts — сверять нечего, кроме названия. Пример: \"facts\": "
    "{\"founded\": 2019, \"phone\": \"+1 …\", \"prices\": [\"$29\"]}":
        "  ! brand.json has no facts, so only the name can be checked. Example: \"facts\": "
        "{\"founded\": 2019, \"phone\": \"+1 …\", \"prices\": [\"$29\"]}",
    "каталог — в indexgap listings": "the directory is also in indexgap listings",
    "рынки: {a0}": "markets: {a0}",
    "\nАдресов профилей в brand.json нет: добавь \"profiles\": {\"crunchbase\": \"https://…\", "
    "\"wikidata\": \"Q…\"}, чтобы сверить факты с --fetch.":
        "\nbrand.json lists no profile addresses: add \"profiles\": {\"crunchbase\": "
        "\"https://…\", \"wikidata\": \"Q…\"} to check the facts with --fetch.",
    "\nПрофили не скачивались: добавь --fetch, чтобы сверить факты на них с brand.json.":
        "\nThe profiles were not downloaded: add --fetch to check their facts against "
        "brand.json.",
    "  Не прочитано страниц: {a0} — это не расхождение: откройте их сами.":
        "  Unread pages: {a0} — that is not a mismatch: open them yourself.",
    "\nСходятся ли факты о бренде в профилях (Crunchbase, Wikidata, отзывы, карты) — "
    "indexgap entity.":
        "\nWhether the facts about the brand agree across its profiles (Crunchbase, Wikidata, "
        "reviews, maps): indexgap entity.",
    "\nКаталоги и обзорные площадки для ссылок и упоминаний — indexgap listings.":
        "\nDirectories and review sites for links and mentions: indexgap listings.",

    "--common-crawl: нужен домен — --common-crawl example.com, --domain или site в indexgap.json":
        "--common-crawl needs a domain: --common-crawl example.com, --domain or site in "
        "indexgap.json",
    "Common Crawl: {a0} — бесплатные запросы к {a1} (список обходов и последний индекс), без "
    "ключа":
        "Common Crawl: {a0} — free requests to {a1} (the list of crawls and the latest index), "
        "no key",
    "  индекс: {a0}": "  index: {a0}",
    "  есть: {a0} снимков в выборке, например {a1}":
        "  present: {a0} captures in the sample, for example {a1}",
    "  не проверено: {a0} — это не «нет в индексе», повтори позже (сервер индекса строго "
    "ограничивает частоту запросов)":
        "  not checked: {a0} — that is not “not in the index”; try again later (the index "
        "server rate-limits strictly)",
    "collinfo.json не прочитан": "collinfo.json could not be read",
    "Домена {a0} нет в последнем индексе Common Crawl ({a1}): на этих обходах учат модели и "
    "строят часть поисковых индексов":
        "The domain {a0} is not in the latest Common Crawl index ({a1}): models are trained and "
        "some search indexes are built on these crawls",
    "Домен {a0} есть в индексе Common Crawl ({a1}), но ни одного ответа 200: CCBot получил {a2}":
        "The domain {a0} is in the Common Crawl index ({a1}) but has no 200 response: CCBot got "
        "{a2}",

    "Профиль бренда на сторонней площадке говорит о нём не то, что brand.json.":
        "A profile of the brand on a third-party site says something other than brand.json.",
    "Домена нет в последнем индексе Common Crawl.":
        "The domain is not in the latest Common Crawl index.",
    "Исправь факт в профиле на площадке (или в brand.json, если устарел он): ИИ-ответ собирает "
    "«кто вы» из таких профилей и повторит то, что там написано.":
        "Correct the fact in the profile on that site (or in brand.json, if that is the stale "
        "one): an AI answer builds who you are from such profiles and repeats what they say.",
    "Проверь, что robots.txt и CDN пускают CCBot и отдают ему 200, а страницы есть в sitemap; "
    "новый домен попадает в обход не сразу — повтори проверку после следующего обхода.":
        "Check that robots.txt and the CDN let CCBot in and answer it with 200, and that the "
        "pages are in the sitemap; a new domain is not crawled at once, so check again after "
        "the next crawl.",
}
