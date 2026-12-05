# -*- coding: utf-8 -*-
"""pagetypes, business profiles — English. Типы страниц и профили бизнеса: check --profile, ctr-gap."""

MESSAGES = {
    # pagetypes: console
    "Типы страниц: {a0}": "Page types: {a0}",
    "; нет: {a0}": "; missing: {a0}",
    "\nСпрос без страницы (намерения запросов выгрузки и типы страниц сборки):":
        "\nDemand without a page (intents of the exported queries against the page types of the build):",
    "  у каждого намерения со спросом есть страница подходящего типа":
        "  every intent with demand has a page of a matching type",
    "  {a0}: {a1} запросов, {a2} показов — нет страницы типа {a3}. Например: {a4}":
        "  {a0}: {a1} queries, {a2} impressions — no page of type {a3}. For example: {a4}",
    "  Это подсказка по словам запроса, а не прогноз трафика: страница под намерение не "
    "обещает позиций.":
        "  This is a hint from the words of the queries, not a traffic forecast: a page for the "
        "intent promises no rankings.",

    # pagetypes: findings
    "нет страницы типа «{a0}» ({a1}) — сайты профиля {a2} её обычно держат, а запрос о ней "
    "иначе приведёт на чужой сайт. Если она живёт на другом домене или её нет намеренно, "
    "прими находку через ignore":
        "no page of type “{a0}” ({a1}) — sites of the {a2} profile usually have one, and a "
        "query about it otherwise lands on someone else's site. If it lives on another domain "
        "or is absent on purpose, accept the finding through ignore",
    "цены на странице тарифов есть только текстом: нет Offer с price в JSON-LD и нет "
    "itemprop=\"price\" — машина не свяжет цену с тарифом и валютой":
        "the pricing page shows prices only as text: no Offer with a price in the JSON-LD and "
        "no itemprop=\"price\" — a machine cannot tie the price to a plan and a currency",
    "страница сравнения не называет «{a0}» ни в title, ни в H1 — запрос «X vs Y» или "
    "«альтернативы Y» называет имя, а сниппет его не показывает":
        "the comparison page names “{a0}” neither in the title nor in the H1 — a query "
        "“X vs Y” or “Y alternatives” names it, and the snippet does not show it",
    "карточка товара без разметки Product: без неё и без фида Merchant Center цена, наличие "
    "и рейтинг не попадут ни в сниппет, ни в бесплатные карточки товаров Google":
        "a product page without Product markup: without it, and without a Merchant Center "
        "feed, the price, availability and rating reach neither the snippet nor Google's free "
        "product listings",
    "в разметке Product не хватает: {a0} — цена и валюта нужны бесплатным карточкам товаров "
    "Google, наличие рекомендовано":
        "the Product markup lacks: {a0} — price and currency are required for Google's merchant "
        "listings, availability is recommended",
    "у статьи нет <meta name=\"robots\" content=\"max-image-preview:large\">: крупную "
    "картинку в Google Discover Google показывает, когда это разрешено этим правилом или "
    "страница — AMP":
        "the article has no <meta name=\"robots\" content=\"max-image-preview:large\">: Google "
        "Discover shows large images when this rule allows them or the page is AMP",
    "разметка LocalBusiness есть, но без name или address — у Google это обязательные "
    "свойства местной организации":
        "there is LocalBusiness markup, but without name or address — Google requires both for "
        "a local business",
    "ни на одной странице нет разметки LocalBusiness (или подтипа: Dentist, Plumber, "
    "Restaurant…) с названием и адресом{a0} — Google берёт из неё адрес, телефон и часы "
    "работы":
        "no page carries LocalBusiness markup (or a subtype: Dentist, Plumber, Restaurant…) "
        "with a name and an address{a0} — Google reads the address, phone and opening hours "
        "from it",
    ", и нет ссылки tel:": ", and there is no tel: link",
    "ни одна страница не ссылается на App Store или Google Play — человек с сайта не дойдёт "
    "до установки":
        "no page links to the App Store or Google Play — a visitor cannot get from the site to "
        "the install",
    "ссылка на App Store есть, а <meta name=\"apple-itunes-app\" content=\"app-id=…\"> (Smart "
    "App Banner) нет ни на одной странице — Safari на iPhone не предложит открыть или "
    "установить приложение":
        "the site links to the App Store, but no page has <meta name=\"apple-itunes-app\" "
        "content=\"app-id=…\"> (Smart App Banner) — Safari on iPhone will not offer to open or "
        "install the app",

    # report.CODE_HELP
    "Нет страницы типа, который сайты этого бизнеса обычно держат (цены, документация, "
    "доставка…).":
        "A page type that sites of this kind of business usually have is missing (pricing, "
        "docs, shipping…).",
    "Цены на странице тарифов только текстом: нет Offer с price в разметке.":
        "Prices on the pricing page are text only: no Offer with a price in the markup.",
    "Страница сравнения не называет конкурента из своего адреса ни в title, ни в H1.":
        "A comparison page does not name the rival from its address in the title or the H1.",
    "Карточка товара без Product/Offer или без цены, валюты, наличия в разметке.":
        "A product page without Product/Offer markup, or without price, currency or "
        "availability in it.",
    "Статья без max-image-preview:large: крупную картинку в Discover это правило и разрешает.":
        "An article without max-image-preview:large: this rule is what allows a large image "
        "in Discover.",
    "У местного бизнеса нет разметки LocalBusiness с названием и адресом.":
        "A local business has no LocalBusiness markup with a name and an address.",
    "Сайт приложения не ссылается ни на App Store, ни на Google Play.":
        "An app's website links neither to the App Store nor to Google Play.",
    "Есть ссылка на App Store, но нет Smart App Banner (apple-itunes-app).":
        "There is an App Store link but no Smart App Banner (apple-itunes-app).",

    # repair.FIX
    "Сделай страницу этого типа с отдельным адресом и ссылкой из меню или подвала: цены — с "
    "ценами текстом, сравнение — с именем конкурента в заголовке, документацию — открытой "
    "для индексации. Если тип бизнесу не нужен, прими находку через ignore.":
        "Make a page of this type with its own address and a link from the menu or the footer: "
        "pricing with the prices as text, a comparison with the rival's name in the heading, "
        "docs open for indexing. If the business does not need the type, accept the finding "
        "through ignore.",
    "Добавь на страницу цен JSON-LD: Product или SoftwareApplication с offers (Offer или "
    "AggregateOffer) — price, priceCurrency и название тарифа, — те же цифры, что в тексте.":
        "Add JSON-LD to the pricing page: Product or SoftwareApplication with offers (Offer or "
        "AggregateOffer) — price, priceCurrency and the plan name — the same numbers as the "
        "text.",
    "Назови конкурента в title и H1 так, как его ищут: «Lumenly vs Keystone», «Альтернативы "
    "Keystone».":
        "Name the rival in the title and the H1 the way people search for it: “Lumenly vs "
        "Keystone”, “Keystone alternatives”.",
    "Добавь в шаблон карточки JSON-LD Product: name, image и offers с price, priceCurrency и "
    "availability — из тех же данных, что видимый текст, — или передай товары фидом "
    "Merchant Center.":
        "Add JSON-LD Product to the product template: name, image and offers with price, "
        "priceCurrency and availability, from the same data as the visible text — or submit "
        "the products in a Merchant Center feed.",
    "Добавь в шаблон статьи <meta name=\"robots\" content=\"max-image-preview:large\"> и "
    "крупную картинку (от 1200 px по ширине).":
        "Add <meta name=\"robots\" content=\"max-image-preview:large\"> to the article template "
        "and a large image (at least 1200 px wide).",
    "Добавь JSON-LD LocalBusiness (или подтип: Dentist, Plumber, Restaurant…) с name, "
    "address, telephone и openingHoursSpecification — теми же, что на картах.":
        "Add JSON-LD LocalBusiness (or a subtype: Dentist, Plumber, Restaurant…) with name, "
        "address, telephone and openingHoursSpecification — the same as on the maps.",
    "Поставь на главную и в подвал ссылки на страницу приложения в App Store "
    "(apps.apple.com) и Google Play (play.google.com/store/apps).":
        "Link the app's App Store page (apps.apple.com) and Google Play page "
        "(play.google.com/store/apps) from the home page and the footer.",
    "Добавь в <head> страниц <meta name=\"apple-itunes-app\" content=\"app-id=ID_ПРИЛОЖЕНИЯ\">.":
        "Add <meta name=\"apple-itunes-app\" content=\"app-id=YOUR_APP_ID\"> to the <head> of "
        "the pages.",

    # cli
    "      типы страниц: {a0}": "      page types: {a0}",
    "; бизнес: saas, ecommerce, local, media, marketplace, app, devtools, ymyl — с проверкой "
    "типов страниц":
        "; business: saas, ecommerce, local, media, marketplace, app, devtools, ymyl — with a "
        "page-type check",

    # profiles
    "B2B SaaS": "B2B SaaS",
    "Продукт по подписке: возможности, цены, интеграции, сценарии и отрасли, сравнения с "
    "конкурентами, документация, история изменений, блог. Богаче профиля product: кроме "
    "порогов, проверяет, есть ли страницы, на которые приходит спрос.":
        "A subscription product: features, pricing, integrations, use cases and industries, "
        "comparisons with rivals, docs, a changelog, a blog. Richer than the product profile: "
        "besides the thresholds it checks that the pages demand arrives at exist.",
    "Спрос SaaS приходит на цены, сравнения («X vs Y», «альтернативы X»), интеграции и "
    "сценарии «X для Y» — у каждого запроса должна быть своя страница.":
        "SaaS demand arrives at pricing, comparisons (“X vs Y”, “X alternatives”), "
        "integrations and “X for Y” use cases — each query needs its own page.",
    "Отзывы на G2, Capterra и Trustpilot — вне сайта: `indexgap listings` и `indexgap entity`.":
        "Reviews on G2, Capterra and Trustpilot live off the site: `indexgap listings` and "
        "`indexgap entity`.",
    "Интернет-магазин": "Online shop",
    "Карточки товаров, категории, условия доставки и возврата. Главное — машиночитаемая цена "
    "и наличие на карточке: их читают сниппет и бесплатные карточки товаров Google.":
        "Product pages, categories, shipping and returns terms. What matters most is a "
        "machine-readable price and availability on the product page: the snippet and Google's "
        "free product listings read them.",
    "Карточка товара без Product и Offer (цена, валюта, наличие) — находка "
    "`product-markup-missing`; фид Merchant Center её заменяет для Shopping, но не для "
    "сниппета.":
        "A product page without Product and Offer (price, currency, availability) is the "
        "`product-markup-missing` finding; a Merchant Center feed replaces it for Shopping, not "
        "for the snippet.",
    "Карточки одной модели в разных цветах законно похожи: порог дублей выше, чем у каталога.":
        "Product pages of one model in different colours are legitimately alike: the duplicate "
        "threshold is higher than the catalogue's.",
    "Местные услуги": "Local services",
    "Мастерская, клиника, салон, юрист в своём городе. Спрос приходит с карт и по запросам "
    "«услуга + город»: нужны страницы услуг, адрес, телефон и разметка LocalBusiness.":
        "A workshop, clinic, salon or lawyer in their own city. Demand comes from maps and from "
        "“service + city” queries: service pages, an address, a phone and LocalBusiness markup "
        "are needed.",
    "Карточки на картах проверяет `indexgap maps`; здесь — сам сайт: LocalBusiness с "
    "названием и адресом (`localbusiness-missing`) и страницы услуг.":
        "Map listings are checked by `indexgap maps`; this is the site itself: LocalBusiness "
        "with a name and an address (`localbusiness-missing`) and service pages.",
    "Страницы «услуга в районе X», различающиеся только названием района, — те же городские "
    "клоны: их ловят проверки дублей.":
        "“Service in district X” pages that differ only by the district name are the same city "
        "clones: the duplicate checks catch them.",
    "Издание или блог": "Publisher or blog",
    "Статьи и новости. Трафик приходит из поиска, Google Discover и новостных блоков: нужны "
    "даты, авторы, страница о редакции и разрешение на крупные картинки.":
        "Articles and news. Traffic comes from search, Google Discover and news surfaces: dates, "
        "authors, a page about the newsroom and permission for large images are needed.",
    "Даты и авторы статей проверяют `no-date` и `no-author`; для Discover — "
    "`discover-image-preview` (max-image-preview:large).":
        "Article dates and authors are checked by `no-date` and `no-author`; for Discover — "
        "`discover-image-preview` (max-image-preview:large).",
    "Политика Google News просит у изданий понятные даты, подписи и сведения об авторах и "
    "издателе: страницы о редакции и авторов — не формальность.":
        "Google News policies ask publishers for clear dates, bylines and information about "
        "the authors and the publisher: newsroom and author pages are not a formality.",
    "Маркетплейс или доска объявлений": "Marketplace or classifieds",
    "Объявления и карточки продавцов, категории, правила площадки. Страниц много и они похожи "
    "по природе; спрос приходит на категории и на сами объявления.":
        "Listings and seller pages, categories, the platform's rules. Pages are many and alike "
        "by nature; demand arrives at the categories and at the listings themselves.",
    "Объявление-товар проверяется как карточка магазина: Product и Offer с ценой и валютой.":
        "A listing for goods is checked like a shop's product page: Product and Offer with a "
        "price and a currency.",
    "Закрытое или проданное объявление, оставшееся в индексе, — та же беда, что прошедшее "
    "событие: проверь его noindex или 410.":
        "A closed or sold listing left in the index is the same trouble as a past event: check "
        "its noindex or 410.",
    "Сайт мобильного приложения": "Mobile app website",
    "Сайт, который ведёт в App Store и Google Play. Главное — ссылки на магазины, Smart App "
    "Banner для Safari, поддержка и политика конфиденциальности, которую требуют магазины.":
        "A site that leads to the App Store and Google Play. What matters most: store links, a "
        "Smart App Banner for Safari, support, and the privacy policy the stores require.",
    "Поиск внутри App Store и Google Play (ASO) пакет не проверяет: это кабинеты магазинов. "
    "Здесь — то, что связывает сайт с приложением.":
        "Search inside the App Store and Google Play (ASO) is not checked: it is managed in the "
        "stores' consoles. This is what links the site to the app.",
    "Инструменты разработчика и API": "Developer tools and APIs",
    "API, SDK, библиотека или CLI. Спрос приходит в документацию и справочник API: «how to "
    "…», сообщения об ошибках, сравнения с аналогами.":
        "An API, SDK, library or CLI. Demand arrives at the docs and the API reference: “how "
        "to …”, error messages, comparisons with alternatives.",
    "Документация на поддомене (docs.…, developers.…) засчитывается по ссылке на неё: "
    "проверь тот поддомен отдельным прогоном.":
        "Docs on a subdomain (docs.…, developers.…) count through a link to them: check that "
        "subdomain in a separate run.",
    "Справочные страницы API короче статей и похожи друг на друга по природе: пороги ниже и "
    "мягче.":
        "API reference pages are shorter than articles and alike by nature: the thresholds are "
        "lower and softer.",
    "Финансы, здоровье, право (YMYL)": "Finance, health, law (YMYL)",
    "Темы, где ошибка стоит денег или здоровья. Нужны авторы с квалификацией, страница о "
    "редакции и о проверке материалов, контакты; даты и авторы — на каждой статье.":
        "Topics where a mistake costs money or health. Qualified authors, a page about the "
        "editors and the review process, and contacts are needed; dates and authors on every "
        "article.",
    "Если страницы порождаются датасетом (ставки, тарифы, дозировки), передай --dataset: "
    "сверка чисел здесь важнее, чем где-либо.":
        "If the pages are generated from a dataset (rates, fees, dosages), pass --dataset: "
        "checking the numbers matters here more than anywhere.",
    "Даты и авторы проверяют `no-date` и `no-author`; здесь их отсутствие весит больше, чем в "
    "любом другом профиле.":
        "Dates and authors are checked by `no-date` and `no-author`; here their absence weighs "
        "more than in any other profile.",

    # pagetypes: разметка, которой требует тип страницы (2.1)
    "jobLocation (или applicantLocationRequirements и jobLocationType TELECOMMUTE для "
    "удалённой работы)":
        "jobLocation (or applicantLocationRequirements and jobLocationType TELECOMMUTE for "
        "remote work)",
    "условий возврата (hasMerchantReturnPolicy) — у {a0}":
        "return conditions (hasMerchantReturnPolicy) on {a0}",
    "условий доставки (shippingDetails) — у {a0}":
        "shipping conditions (shippingDetails) on {a0}",
    " и ": " and ",
    "в разметке карточек товаров нет {a0} (например, {a1}), и общей политики организации "
    "(Organization.hasMerchantReturnPolicy, hasShippingService) нет ни на одной странице — "
    "Google рекомендует её для карточек товаров. Если возврат и доставка заданы в Merchant "
    "Center, прими находку через ignore":
        "the product page markup has no {a0} (for example, {a1}), and no page carries an "
        "organization-level policy (Organization.hasMerchantReturnPolicy, hasShippingService) "
        "— Google recommends it for merchant listings. If returns and shipping are set in "
        "Merchant Center, accept the finding through ignore",
    "страница вакансии без разметки JobPosting: без неё вакансия не попадёт в поиск работы "
    "Google (title, description, datePosted, hiringOrganization, jobLocation)":
        "a job page without JobPosting markup: without it the job does not reach Google's job "
        "search (title, description, datePosted, hiringOrganization, jobLocation)",
    "на странице {a0} разметок JobPosting: Google разрешает её только на странице одной "
    "вакансии — список вакансий её не несёт, каждая вакансия размечается на своей странице":
        "the page has {a0} JobPosting objects: Google allows the markup only on the page of a "
        "single job — a list of jobs carries none, each job is marked up on its own page",
    "в разметке JobPosting нет обязательных свойств: {a0} — без них Google не покажет "
    "вакансию в поиске работы":
        "the JobPosting markup lacks required properties: {a0} — without them Google does not "
        "show the job in job search",
    "вакансия закрыта по тексту страницы, а разметка JobPosting осталась без validThrough в "
    "прошлом — Google не разрешает просроченные вакансии: поставь validThrough прошедшей "
    "датой, убери разметку или отдай 404/410":
        "the page text says the job is closed, yet its JobPosting markup has no validThrough "
        "in the past — Google does not allow expired postings: set validThrough to a past "
        "date, remove the markup or answer 404/410",
    "на странице есть видеоплеер ({a0}), а разметки VideoObject нет — Google рекомендует её, "
    "чтобы видео попало в видеорезультаты: name, thumbnailUrl, uploadDate и contentUrl или "
    "embedUrl":
        "the page has a video player ({a0}) and no VideoObject markup — Google recommends it "
        "for video results: name, thumbnailUrl, uploadDate and contentUrl or embedUrl",
    "в разметке VideoObject нет обязательных свойств: {a0} — без них видео не годится для "
    "видеорезультатов Google":
        "the VideoObject markup lacks required properties: {a0} — without them the video is "
        "not eligible for Google's video results",
    "в разметке VideoObject нет ни contentUrl, ни embedUrl — Google рекомендует хотя бы "
    "одно: адрес файла видео или самого плеера, а не страницы":
        "the VideoObject markup has neither contentUrl nor embedUrl — Google recommends at "
        "least one: the address of the video file or of the player itself, not of the page",
    "{a0} <news:news> — больше {a1} на файл: раздели его на несколько":
        "{a0} <news:news> — more than {a1} per file: split it into several",
    "{a0} записей без обязательного <news:name>, <news:language>, <news:publication_date> "
    "или <news:title> (например, {a1})":
        "{a0} entries without a required <news:name>, <news:language>, "
        "<news:publication_date> or <news:title> (for example, {a1})",
    "язык не код ISO 639 из двух-трёх букв: {a0} (исключения — zh-cn и zh-tw)":
        "the language is not a two- or three-letter ISO 639 code: {a0} (the exceptions are "
        "zh-cn and zh-tw)",
    "<news:publication_date> не в формате W3C: {a0}":
        "<news:publication_date> not in W3C format: {a0}",
    "у {a0} <url> больше одного <news:news>": "{a0} <url> have more than one <news:news>",
    "новостной sitemap {a0} нарушает правила Google: {a1}":
        "the news sitemap {a0} breaks Google's rules: {a1}",
    "в новостном sitemap {a0}: {a1} статей старше {a2} дней — Google просит держать в нём "
    "только статьи последних двух дней; старые убери из файла или сними с них <news:news>":
        "the news sitemap {a0} has {a1} articles older than {a2} days — Google asks for "
        "articles of the last two days only; remove older ones from the file or drop their "
        "<news:news>",
    "в sitemap нет ни одной записи <news:news>, а на сайте {a0} новостных статей (например, "
    "{a1}) — Google рекомендует изданиям новостной sitemap со статьями последних двух дней. "
    "Если он есть отдельным файлом, передай его через --sitemap":
        "the sitemap has no <news:news> entry, while the site has {a0} news articles (for "
        "example, {a1}) — Google recommends a news sitemap with the articles of the last two "
        "days to publishers. If it is a separate file, pass it with --sitemap",

    # report.CODE_HELP и repair.FIX (2.1)
    "Страница вакансии без JobPosting, без его обязательных свойств или закрытая вакансия "
    "без validThrough в прошлом.":
        "A job page without JobPosting, without its required properties, or a closed job "
        "without a past validThrough.",
    "Видеоплеер на странице без VideoObject или VideoObject без name, thumbnailUrl, "
    "uploadDate.":
        "A video player on the page without VideoObject, or VideoObject without name, "
        "thumbnailUrl, uploadDate.",
    "Новостной sitemap нарушает правила Google или у издания его нет.":
        "The news sitemap breaks Google's rules, or a publisher has none.",
    "Карточки товаров без условий возврата и доставки ни в Offer, ни на уровне организации.":
        "Product pages without return and shipping conditions, neither in the Offer nor at "
        "the organization level.",
    "Размечай JSON-LD JobPosting каждую вакансию на её собственной странице: title, "
    "description, datePosted, hiringOrganization и jobLocation (для удалённой работы — "
    "applicantLocationRequirements и jobLocationType TELECOMMUTE). Закрытую вакансию сними "
    "(404/410), убери с неё разметку или поставь validThrough прошедшей датой.":
        "Mark up each job with JSON-LD JobPosting on its own page: title, description, "
        "datePosted, hiringOrganization and jobLocation (for remote work, "
        "applicantLocationRequirements and jobLocationType TELECOMMUTE). Take a closed job "
        "down (404/410), remove its markup or set validThrough to a past date.",
    "Добавь на страницу с плеером JSON-LD VideoObject: name, thumbnailUrl, uploadDate (ISO "
    "8601 с часовым поясом) и contentUrl (файл видео) или embedUrl (адрес плеера), а не "
    "адрес страницы.":
        "Add JSON-LD VideoObject to the page with the player: name, thumbnailUrl, uploadDate "
        "(ISO 8601 with a time zone) and contentUrl (the video file) or embedUrl (the player "
        "address), not the address of the page.",
    "Держи отдельный новостной sitemap: в каждом <url> один <news:news> с <news:publication> "
    "(name как в Google News, language — код ISO 639), <news:publication_date> в формате W3C "
    "и <news:title>; только статьи последних двух дней, не больше 1000 записей на файл. "
    "Объяви его в robots.txt и Search Console.":
        "Keep a separate news sitemap: one <news:news> in each <url> with <news:publication> "
        "(name as in Google News, language as an ISO 639 code), <news:publication_date> in W3C "
        "format and <news:title>; articles of the last two days only, at most 1,000 entries "
        "per file. Declare it in robots.txt and Search Console.",
    "Опиши общие условия на уровне организации: Organization (или OnlineStore) с "
    "hasMerchantReturnPolicy (MerchantReturnPolicy: applicableCountry и returnPolicyCategory "
    "или merchantReturnLink) и hasShippingService (ShippingService с shippingConditions) — "
    "или в Offer каждой карточки: hasMerchantReturnPolicy и shippingDetails. Либо задай их в "
    "Merchant Center.":
        "Describe the conditions once for the organization: Organization (or OnlineStore) with "
        "hasMerchantReturnPolicy (MerchantReturnPolicy: applicableCountry and "
        "returnPolicyCategory, or merchantReturnLink) and hasShippingService (ShippingService "
        "with shippingConditions) — or in the Offer of each product: hasMerchantReturnPolicy "
        "and shippingDetails. Or set them in Merchant Center.",
}
