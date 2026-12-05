# -*- coding: utf-8 -*-
"""
Типы страниц и спрос, который им некуда прийти. / Page types and demand without a page.

Профиль бизнеса (`saas`, `ecommerce`, `local`, `media`, `marketplace`, `app`,
`devtools`, `ymyl`) ждёт от сайта определённых страниц: у SaaS — цен и
документации, у магазина — карточек товаров и условий доставки и возврата, у
издания — страницы о редакции. Человек ищет «lumenly pricing» или «lumenly vs
keystone», и если такой страницы нет, его ответ пишет чужой сайт.

Этот модуль:

  * раскладывает страницы сборки по типам — по адресу (слова разделов на
    одиннадцати языках), по заголовку и H1 там, где адреса мало, и по типам
    JSON-LD; словарь лежит в `indexgap/data/page_types.json`;
  * называет типы, которых профиль ждёт, а на сайте нет (`pagetype-missing`);
  * проверяет то, что дёшево и подтверждено документацией поисковика:
    цены страницы тарифов без разметки (`pricing-opaque`), сравнение, которое
    не называет конкурента (`comparison-unnamed`), карточку товара без
    Product/Offer (`product-markup-missing`), статью без
    `max-image-preview:large` для Discover (`discover-image-preview`),
    местный бизнес без LocalBusiness (`localbusiness-missing`), сайт
    приложения без ссылок на магазины и без Smart App Banner, вакансию без
    JobPosting (`job-markup-missing`), плеер без VideoObject
    (`video-markup-missing`), новостной sitemap (`news-sitemap`) и
    карточки товаров без условий возврата и доставки (`merchant-policy-missing`);
  * раскладывает запросы выгрузки Search Console по намерениям и называет
    намерения, которым на сайте не отвечает ни один тип страницы.

Ни одна находка не обещает позиций и показов: она говорит, какой страницы нет
или чего на странице не видит машина.
"""

from __future__ import annotations

import re
from collections import defaultdict
from urllib.parse import unquote, urlsplit

from . import refdata
from .i18n import tr

__all__ = ["types", "intents", "classify", "coverage", "run", "query_intent",
           "demand_without_page", "title", "intent_title"]

# Коды находок этого модуля: по ним `check --baseline` отличает выключенную
# проверку (прогон без профиля бизнеса) от исправленных находок.
CODES = frozenset({"pagetype-missing", "pricing-opaque", "comparison-unnamed",
                   "product-markup-missing", "discover-image-preview",
                   "localbusiness-missing", "app-store-link-missing", "app-banner-missing",
                   "job-markup-missing", "video-markup-missing", "news-sitemap",
                   "merchant-policy-missing"})

# Спрос меньше этого числа показов в «спрос без страницы» не идёт: один показ
# по случайному запросу — не спрос.
MIN_DEMAND = 20

_CJK = re.compile(r"[぀-ヿ㐀-鿿가-힯]")
_EXT = re.compile(r"\.(?:html?|php|aspx?)$")


def _data() -> dict:
    return refdata.load("page_types.json")


def types() -> dict:
    """Типы страниц: id → запись справочника (title, url, schema, hosts)."""
    return _data()["types"]


def intents() -> dict:
    """Классы намерений запросов в порядке проверки: id → запись (title, re, served_by)."""
    return {k: v for k, v in _data()["intents"].items() if not k.startswith("_")}


def title(type_id: str) -> str:
    """Название типа страницы на языке вывода."""
    return refdata.text((types().get(type_id) or {}).get("title")) or type_id


def intent_title(intent_id: str) -> str:
    """Название класса намерения на языке вывода."""
    return refdata.text((intents().get(intent_id) or {}).get("title")) or intent_id


# ── разбор адреса и разметки ─────────────────────────────────────────────────

def _segments(url: str) -> list:
    """Сегменты пути без языкового префикса, в нижнем регистре, без .html."""
    from .checks import _is_locale
    parts = [_EXT.sub("", unquote(s).lower()) for s in urlsplit(url or "").path.split("/") if s]
    while parts and _is_locale(parts[0]):
        parts = parts[1:]
    return [p for p in parts if p and p != "index"]


def _term_hits(term: str, segment: str, anywhere: bool) -> bool:
    """
    Слово раздела в сегменте: сегмент целиком, его начало или конец
    (`pricing-faq`, `acme-alternatives`). Внутри сегмента — только для
    сравнений (`lumenly-vs-acme`). Иероглифы и хангыль — подстрокой.
    """
    if segment == term:
        return True
    if _CJK.search(term):
        return term in segment
    seg = re.sub(r"[_+.\s]+", "-", segment)
    if seg.startswith(term + "-") or seg.endswith("-" + term):
        return True
    return anywhere and f"-{term}-" in f"-{seg}-"


_LD_CACHE = "_indexgap_ld_types"


def ld_items(page) -> list:
    """Объекты JSON-LD страницы, с развёрнутым @graph и mainEntity."""
    from .aeo import _ld_items, _load_ld
    out = []
    for raw in page.jsonld or ():
        try:
            data = _load_ld(raw)
        except (ValueError, RecursionError):
            continue
        # Только mainEntity: товары из ItemList категории — не товар этой страницы.
        out += _ld_items(data, ("mainentity",))
    return out


def ld_types(page) -> set:
    """Типы JSON-LD страницы строчными: `product`, `blogposting`, `localbusiness`…"""
    cached = page.__dict__.get(_LD_CACHE)
    if cached is not None:
        return cached
    from .aeo import _ld_types
    found = set()
    for item in ld_items(page):
        found |= _ld_types(item)
    # Микроданные: itemtype на элементе тоже объявляет тип.
    for name in re.findall(r"itemtype\s*=\s*[\"']?https?://schema\.org/([A-Za-z]+)",
                           page.raw or "", re.I):
        found.add(name.lower())
    page.__dict__[_LD_CACHE] = found
    return found


def _title_h1(page) -> str:
    h1 = " ".join(text for level, text in (page.headings or ()) if level == 1)
    return f"{page.title or ''} {h1}"


def _article_section(segments: list) -> bool:
    """Первый раздел — блог или новости: страница внутри него — статья, а не «цены»."""
    return bool(segments) and segments[0] in set(types()["article"]["url"])


def classify(page) -> set:
    """
    Типы страницы. Страница бывает нескольких типов сразу: `/pricing-faq/` —
    и цены, и вопросы. Внутри блога (`/blog/…`) адрес говорит только «статья»:
    `/blog/our-api-story/` — не справочник API. Сравнение узнаётся и в блоге —
    по адресу и по заголовку: такая статья отвечает на запрос «X vs Y».
    """
    from .aeo import is_pricing_page
    found = set()
    segments = _segments(page.url)
    in_blog = _article_section(segments)
    for type_id, entry in types().items():
        if in_blog and type_id not in ("article", "comparison"):
            continue
        anywhere = type_id == "comparison"
        terms = entry.get("url") or ()
        for i, segment in enumerate(segments):
            if entry.get("section") and i == len(segments) - 1:
                # «/products/» — список, «/products/lamp/» — карточка.
                continue
            if any(_term_hits(t, segment, anywhere) for t in terms):
                found.add(type_id)
                break
        pattern = entry.get("title_re")
        if type_id not in found and pattern and re.search(pattern, _title_h1(page), re.I):
            found.add(type_id)
    schema = ld_types(page)
    for type_id, entry in types().items():
        if schema & set(entry.get("schema") or ()):
            found.add(type_id)
    if schema & _LOCAL_TYPES or any(_looks_local(t) for t in schema):
        found.add("location")
    if not in_blog and is_pricing_page(page):
        found.add("pricing")
    if "product" not in found and _sells(page):
        found.add("product")
    return found


# Кнопка «в корзину» и видимая цена: карточка товара без слов в адресе.
_CART = re.compile(
    r"add[\s-]to[\s-](?:cart|bag|basket)|в\s+корзину|in\s+den\s+warenkorb|ajouter\s+au\s+panier|"
    r"a[ñn]adir\s+al\s+carrito|adicionar\s+ao\s+carrinho|aggiungi\s+al\s+carrello|"
    r"sepete\s+ekle|カートに入れる|加入购物车|장바구니\s*담기", re.I)


def has_price(text: str) -> bool:
    """Цена в тексте — та же проверка, что у сверки фактов (`content.has_price`)."""
    from . import content
    return content.has_price(text)


def _sells(page) -> bool:
    if not _CART.search(page.raw or ""):
        return False
    return has_price(" ".join(p for p in (page.title, page.text) if p))


# LocalBusiness и его частые подтипы (schema.org). Полный список длиннее;
# остальные узнаются по окончанию имени (…Store, …Business, …Service).
_LOCAL_TYPES = frozenset(t.lower() for t in (
    "LocalBusiness", "AnimalShelter", "AutomotiveBusiness", "AutoRepair", "AutoDealer",
    "ChildCare", "Dentist", "DryCleaningOrLaundry", "EmergencyService", "EmploymentAgency",
    "EntertainmentBusiness", "FinancialService", "FoodEstablishment", "Bakery", "BarOrPub",
    "CafeOrCoffeeShop", "Restaurant", "FastFoodRestaurant", "HealthAndBeautyBusiness",
    "BeautySalon", "HairSalon", "DaySpa", "NailSalon", "HomeAndConstructionBusiness",
    "Electrician", "GeneralContractor", "HVACBusiness", "HousePainter", "Locksmith",
    "MovingCompany", "Plumber", "RoofingContractor", "LegalService", "Attorney", "Notary",
    "LodgingBusiness", "Hotel", "Hostel", "Motel", "BedAndBreakfast", "MedicalBusiness",
    "MedicalClinic", "Physician", "Optician", "Pharmacy", "ProfessionalService",
    "RealEstateAgent", "SelfStorage", "SportsActivityLocation", "ExerciseGym", "Store",
    "TravelAgency", "Florist", "Library", "AccountingService", "InsuranceAgency",
    "VeterinaryCare", "TouristInformationCenter", "ShoppingCenter"))


def _looks_local(type_name: str) -> bool:
    return type_name.endswith(("store", "business", "salon", "restaurant", "clinic"))


def _local_business(page) -> tuple:
    """(есть ли LocalBusiness, есть ли у него name и address)."""
    from .aeo import _filled, _ld_types
    has, complete = False, False
    for item in ld_items(page):
        kinds = _ld_types(item)
        if not (kinds & _LOCAL_TYPES or any(_looks_local(k) for k in kinds)):
            continue
        has = True
        values = {str(k).lower(): v for k, v in item.items()}
        if _filled(values.get("name")) and _filled(values.get("address")):
            complete = True
    return has, complete


# ── ссылки за пределы сборки ─────────────────────────────────────────────────

_HREF = re.compile(r"""href\s*=\s*["']?(https?://[^"'\s<>]+)""", re.I)
APP_STORE = re.compile(r"https?://(?:apps|itunes)\.apple\.com/", re.I)
PLAY_STORE = re.compile(r"https?://play\.google\.com/store/apps/", re.I)
_SMART_BANNER = re.compile(r"""<meta\b[^>]*name\s*=\s*["']?apple-itunes-app["'\s>/]""", re.I)


def _site_host(pages: list, site: str = "") -> str:
    host = urlsplit(site or "").hostname or ""
    if not host and pages:
        host = urlsplit(pages[0].url).hostname or ""
    return host[4:] if host.startswith("www.") else host


def external_types(pages: list, site: str = "") -> dict:
    """
    Типы, которые живут на поддомене сайта: ссылка на `docs.lumenly.example`
    — документация есть, просто не в этой сборке. Ссылка на App Store или
    Google Play — страница приложения есть в магазине. Тип → первый адрес.
    """
    host = _site_host(pages, site)
    hosts = {}
    for type_id, entry in types().items():
        for label in entry.get("hosts") or ():
            hosts.setdefault(label, []).append(type_id)
    found = {}
    for page in pages:
        for href in _HREF.findall(page.raw or ""):
            target = (urlsplit(href).hostname or "").lower()
            if APP_STORE.match(href) or PLAY_STORE.match(href):
                found.setdefault("download", href)
                continue
            if not host or not target.endswith("." + host):
                continue
            label = target[:-len(host) - 1].split(".")[-1]
            for type_id in hosts.get(label, ()):
                found.setdefault(type_id, href)
    return found


# ── проверка сайта ───────────────────────────────────────────────────────────

def _live(pages: list) -> list:
    """Страницы, которые могут отвечать на запрос: открытые, не заглушки, не оболочки."""
    from .checks import is_shell, redirect_target
    return [p for p in pages if not p.noindex and not redirect_target(p) and not is_shell(p)]


def coverage(pages: list) -> dict:
    """Тип → адреса открытых страниц этого типа."""
    found = defaultdict(list)
    for page in _live(pages):
        for type_id in sorted(classify(page)):
            found[type_id].append(page.url)
    return dict(found)


def run(pages: list, profile: str, expects: dict, site: str = "", sitemap=None) -> dict:
    """
    Покрытие типов страниц для профиля бизнеса и проверки страниц этих типов.

    `expects` — тип → уровень (`warning` — без такой страницы бизнесу этого
    типа не ответить на главный запрос, `info` — обычно есть у таких сайтов).
    `sitemap` — результат `doctor.read_sitemaps` для проверки новостного
    sitemap; None — sitemap не читался.
    Возвращает {"issues", "found", "missing", "external"}.
    """
    live = _live(pages)
    found = coverage(pages)
    external = external_types(pages, site)
    issues = []
    missing = []
    for type_id, level in expects.items():
        if type_id in found or type_id in external:
            continue
        missing.append(type_id)
        issues.append((level, "", "pagetype-missing",
                       tr("нет страницы типа «{a0}» ({a1}) — сайты профиля {a2} её обычно "
                          "держат, а запрос о ней иначе приведёт на чужой сайт. Если она "
                          "живёт на другом домене или её нет намеренно, прими находку через "
                          "ignore", a0=title(type_id), a1=type_id, a2=profile)))
    by_url = {p.url: p for p in live}
    for url in found.get("pricing", ()):
        issues += _pricing_opaque(by_url[url])
    own = set(re.split(r"[.-]", _site_host(pages, site)))
    for url in found.get("comparison", ()):
        issues += _comparison_unnamed(by_url[url], own)
    if "product" in expects:
        for url in found.get("product", ()):
            issues += _product_markup(by_url[url])
    if "article" in expects:
        for url in found.get("article", ()):
            page = by_url[url]
            if _is_article(page):
                issues += _discover_preview(page)
    if profile == "local":
        issues += _local_markup(live)
    if profile == "app":
        issues += _app_links(pages, external)
    # Разметка, которой требует сама страница, — у любого профиля: вакансии
    # и видео бывают на сайте любого бизнеса.
    for page in live:
        issues += _job_posting(page)
        issues += _video_object(page)
    issues += _news_sitemap(live, sitemap, profile)
    if "product" in expects:
        issues += _merchant_policy(live, found.get("product", ()))
    return {"issues": issues, "found": {k: len(v) for k, v in found.items()},
            "missing": missing, "external": external}


def summary(result: dict, expects: dict) -> str:
    """Строка для консоли: какие ожидаемые типы есть и каких нет."""
    have = [f"{t} {result['found'].get(t, 0) or '↗'}" for t in expects
            if t not in result["missing"]]
    line = tr("Типы страниц: {a0}", a0=", ".join(have) or "—")
    if result["missing"]:
        line += tr("; нет: {a0}", a0=", ".join(result["missing"]))
    return line


def _pricing_opaque(page) -> list:
    """
    Цены на странице тарифов видны, а машиночитаемой цены нет: ни Offer с
    `price` в JSON-LD, ни `itemprop="price"`. Цен нет вовсе — это уже
    `price-not-text`, здесь не повторяется.
    """
    text = " ".join(p for p in (page.title, page.description, page.text) if p)
    if not has_price(text):
        return []
    for item in ld_items(page):
        values = {str(k).lower(): v for k, v in item.items()}
        if any(k in values for k in ("price", "lowprice", "pricespecification", "offers")):
            return []
    if any(field.lower() in ("price", "lowprice", "highprice") for field, _v in page.microdata or ()):
        return []
    return [("info", page.url, "pricing-opaque",
             tr("цены на странице тарифов есть только текстом: нет Offer с price в JSON-LD "
                "и нет itemprop=\"price\" — машина не свяжет цену с тарифом и валютой"))]


_VS = re.compile(r"^(.+?)-(?:vs|versus)-(.+)$")
_ALT = re.compile(r"^(?:alternatives?|alternativen|alternativas|alternatifler|аналоги|"
                  r"альтернативы)-(?:to-|zu-|a-|à-|para-|for-)?(.+)$|^(.+?)-(?:alternatives?|"
                  r"alternativen|alternativas|alternatifler|аналоги|альтернативы)$")
_STOP = {"the", "best", "top", "and", "or", "for", "to", "free", "open", "source", "app",
         "software", "tool", "tools", "2024", "2025", "2026", "2027"}


def _rival_words(page, own: set = frozenset()) -> list:
    """
    Имена из адреса сравнения, кроме своего: `/lumenly-vs-keystone/` на
    lumenly.example → [["keystone"]]. Имя — список слов: «gate-house» — одно имя.
    """
    segments = _segments(page.url)
    if not segments:
        return []
    last = re.sub(r"[_+.\s]+", "-", segments[-1])
    names = []
    match = _VS.match(last)
    if match:
        names = [match.group(1), match.group(2)]
    else:
        match = _ALT.match(last)
        if match:
            names = [match.group(1) or match.group(2)]
        elif len(segments) >= 2 and segments[-2] in ("vs", "alternatives", "alternative",
                                                     "compare", "comparison", "сравнение",
                                                     "аналоги", "vergleich", "alternativen"):
            names = [last]
    out = []
    for name in names:
        words = [w for w in name.split("-") if len(w) > 2 and w not in _STOP]
        if words and not set(words) <= own:
            out.append(words)
    return out


def _comparison_unnamed(page, own: set = frozenset()) -> list:
    """
    Страница сравнения, в title и H1 которой нет имени из её адреса.

    Запрос «lumenly vs keystone» и «keystone alternatives» называет конкурента;
    сниппет без этого имени на такой запрос не похож. Имя берётся только из
    адреса: где адрес его не называет (`/compare/`), проверки нет.
    """
    from .core import fold
    head = fold(_title_h1(page).lower())
    unnamed = [" ".join(words) for words in _rival_words(page, own)
               if not any(fold(w) in head for w in words)]
    if not unnamed:
        return []
    return [("info", page.url, "comparison-unnamed",
             tr("страница сравнения не называет «{a0}» ни в title, ни в H1 — запрос "
                "«X vs Y» или «альтернативы Y» называет имя, а сниппет его не показывает",
                a0=", ".join(unnamed)))]


def _value(value) -> bool:
    """Заполненное значение цены: строка или число (`"price": 49`)."""
    from .aeo import _filled
    return _filled(value) or (isinstance(value, (int, float)) and not isinstance(value, bool))


def _offers(item: dict) -> list:
    values = {str(k).lower(): v for k, v in item.items()}
    offers = values.get("offers")
    if isinstance(offers, dict):
        return [offers]
    if isinstance(offers, list):
        return [o for o in offers if isinstance(o, dict)]
    return []


def _product_markup(page) -> list:
    """
    Карточка товара без Product, или Product без цены и валюты в Offer.

    Google: у сниппета товара обязателен `name` и одно из `review`,
    `aggregateRating`, `offers`; для бесплатных карточек товаров (merchant
    listings) — `offers` с `price` и `priceCurrency`. `availability`
    рекомендуется и называется отдельно.
    """
    from .aeo import _filled, _ld_types
    products = [i for i in ld_items(page)
                if _ld_types(i) & {"product", "productgroup", "individualproduct", "productmodel"}]
    micro = re.search(r"itemtype\s*=\s*[\"']?https?://schema\.org/Product\b", page.raw or "", re.I)
    if not products:
        if micro:
            return []
        return [("warning", page.url, "product-markup-missing",
                 tr("карточка товара без разметки Product: без неё и без фида Merchant Center "
                    "цена, наличие и рейтинг не попадут ни в сниппет, ни в бесплатные "
                    "карточки товаров Google"))]
    gaps = set()
    for product in products:
        offers = _offers(product)
        if not offers:
            values = {str(k).lower() for k in product}
            if not values & {"review", "aggregaterating"}:
                gaps.add("offers")
            else:
                gaps.add("offers.price")
            continue
        for offer in offers:
            values = {str(k).lower(): v for k, v in offer.items()}
            spec = values.get("pricespecification") if isinstance(
                values.get("pricespecification"), dict) else {}
            spec = {str(k).lower(): v for k, v in spec.items()}
            if not any(_value(v) for v in (values.get("price"), spec.get("price"),
                                            values.get("lowprice"))):
                gaps.add("offers.price")
            if not (_filled(values.get("pricecurrency")) or _filled(spec.get("pricecurrency"))):
                gaps.add("offers.priceCurrency")
            if not _filled(values.get("availability")):
                gaps.add("offers.availability")
    if not gaps:
        return []
    return [("info", page.url, "product-markup-missing",
             tr("в разметке Product не хватает: {a0} — цена и валюта нужны бесплатным "
                "карточкам товаров Google, наличие рекомендовано", a0=", ".join(sorted(gaps))))]


_ARTICLE_TYPES = {"article", "blogposting", "newsarticle", "reportage", "analysisnewsarticle",
                  "opinionnewsarticle", "reviewnewsarticle", "backgroundnewsarticle"}


def _is_article(page) -> bool:
    """Сама статья, а не лента раздела: разметка Article или адрес глубже раздела."""
    if ld_types(page) & _ARTICLE_TYPES:
        return True
    segments = _segments(page.url)
    return len(segments) >= 2 and _article_section(segments)


_PREVIEW = re.compile(r"max-image-preview\s*:\s*(\w+)", re.I)
_AMP = re.compile(r"<html[^>]*\s(?:amp|⚡)[\s=>]", re.I)


def _discover_preview(page) -> list:
    """
    Статья без `max-image-preview:large`. Google Discover показывает большие
    картинки, если это разрешено настройкой `max-image-preview:large` или
    страница — AMP. Без правила Google может показать превью обычного размера.
    """
    if _AMP.search(page.raw or ""):
        return []
    values = [v.lower() for v in _PREVIEW.findall(page.robots or "")]
    if "large" in values:
        return []
    return [("info", page.url, "discover-image-preview",
             tr("у статьи нет <meta name=\"robots\" content=\"max-image-preview:large\">: "
                "крупную картинку в Google Discover Google показывает, когда это разрешено "
                "этим правилом или страница — AMP"))]


_TEL = re.compile(r"""href\s*=\s*["']?tel:""", re.I)


def _local_markup(live: list) -> list:
    """Местный бизнес: LocalBusiness с name и address хотя бы на одной странице."""
    has = complete = False
    for page in live:
        a, b = _local_business(page)
        has, complete = has or a, complete or b
    if complete:
        return []
    if has:
        return [("info", "", "localbusiness-missing",
                 tr("разметка LocalBusiness есть, но без name или address — у Google это "
                    "обязательные свойства местной организации"))]
    phone = any(_TEL.search(p.raw or "") for p in live)
    return [("warning", "", "localbusiness-missing",
             tr("ни на одной странице нет разметки LocalBusiness (или подтипа: Dentist, "
                "Plumber, Restaurant…) с названием и адресом{a0} — Google берёт из неё "
                "адрес, телефон и часы работы", a0="" if phone else tr(", и нет ссылки tel:")))]


def _app_links(pages: list, external: dict) -> list:
    """Сайт приложения: ссылки на App Store или Google Play и Smart App Banner."""
    raw = [p.raw or "" for p in pages]
    apple = any(APP_STORE.search(r) for r in raw)
    google = any(PLAY_STORE.search(r) for r in raw)
    if not apple and not google:
        return [("warning", "", "app-store-link-missing",
                 tr("ни одна страница не ссылается на App Store или Google Play — человек "
                    "с сайта не дойдёт до установки"))]
    issues = []
    if apple and not any(_SMART_BANNER.search(r) for r in raw):
        issues.append(("info", "", "app-banner-missing",
                       tr("ссылка на App Store есть, а <meta name=\"apple-itunes-app\" "
                          "content=\"app-id=…\"> (Smart App Banner) нет ни на одной странице — "
                          "Safari на iPhone не предложит открыть или установить приложение")))
    return issues


# ── разметка, которой требует тип страницы ──────────────────────────────────
#
# Вакансия, видео, новость, предложение магазина: у каждого вида у Google своя
# документация со списком обязательных и рекомендованных свойств. Списки и
# адреса документации — в `indexgap/data/structured_data.json`, с датой
# чтения. Обязательное свойство пропущено — warning (страница не годится для
# расширенного результата), рекомендованное — info. Разметки нет вовсе — info:
# это возможность, а не ошибка, и проверка срабатывает только на явных
# признаках вида страницы (плеер на странице, кнопка отклика на вакансию),
# а не на слове «видео» в тексте.

def _sd() -> dict:
    return refdata.load("structured_data.json")


_WALK_CACHE = "_indexgap_ld_walk"


def _ld_walk(page) -> list:
    """
    Все объекты JSON-LD страницы на любой глубине: (объект, типы родителя).
    VideoObject живёт в `Article.video`, политика возврата — в
    `Organization.hasMerchantReturnPolicy`: плоского списка `ld_items` мало.
    """
    cached = page.__dict__.get(_WALK_CACHE)
    if cached is not None:
        return cached
    from .aeo import _ld_types, _load_ld
    out = []
    for raw in page.jsonld or ():
        try:
            data = _load_ld(raw)
        except (ValueError, RecursionError):
            continue
        stack = [(data, frozenset(), 0)]
        while stack:
            node, parent, depth = stack.pop()
            if depth > 12:
                continue
            if isinstance(node, list):
                stack.extend((v, parent, depth + 1) for v in node)
            elif isinstance(node, dict):
                out.append((node, parent))
                kinds = frozenset(_ld_types(node)) or parent
                stack.extend((v, kinds, depth + 1) for v in node.values()
                             if isinstance(v, (dict, list)))
    # Вакансия, видео и политика магазина читают одну и ту же разметку:
    # разбор — один раз на страницу, как у `ld_types`.
    page.__dict__[_WALK_CACHE] = out
    return out


def _lower(item: dict) -> dict:
    return {str(k).lower(): v for k, v in item.items()}


def _of_type(page, name: str) -> list:
    """Объекты JSON-LD страницы типа `name` (строчными) на любой глубине."""
    from .aeo import _ld_types
    return [node for node, _parent in _ld_walk(page) if name in _ld_types(node)]


def _microdata_type(page, name: str) -> bool:
    return bool(re.search(r"itemtype\s*=\s*[\"']?https?://schema\.org/" + name + r"\b",
                          page.raw or "", re.I))


def _past(value) -> bool:
    """Дата ISO 8601 (`2026-01-31`, `2026-01-31T18:00:00Z`) раньше сегодняшней."""
    from datetime import date
    match = re.match(r"\s*(\d{4})-(\d{2})-(\d{2})", str(value or ""))
    if not match:
        return False
    try:
        return date(*(int(n) for n in match.groups())) < date.today()
    except ValueError:
        return False


# Кнопка или ссылка отклика: страница одной вакансии, а не раздел «карьера».
_APPLY = re.compile(
    r"apply\s+(?:now|for\s+(?:this|the)\s+(?:job|position|role))|submit\s+(?:your\s+)?application|"
    r"откликнуться|отклик(?:нуться)?\s+на\s+ваканси|jetzt\s+bewerben|postuler|postula(?:r|te)\s+"
    r"(?:ahora|aqu[ií])|candidatar-se|candidatarsi|başvur|応募する|立即申请|지원하기|"
    r"https?://(?:[\w-]+\.)?(?:greenhouse\.io|lever\.co|workable\.com|ashbyhq\.com|"
    r"smartrecruiters\.com|recruitee\.com|personio\.(?:de|com)|hh\.ru)/", re.I)
# Вакансия закрыта: так пишут на странице, которую забыли снять.
_JOB_CLOSED = re.compile(
    r"(?:this\s+)?(?:position|job|role|vacancy)\s+(?:has\s+been|is)\s+(?:filled|closed)|"
    r"no\s+longer\s+(?:accepting\s+applications|available)|"
    r"ваканси[яи]\s+(?:закрыта|больше\s+не\s+актуальна|в\s+архиве)|"
    r"stelle\s+ist\s+(?:bereits\s+)?besetzt|offre\s+(?:est\s+)?(?:pourvue|expirée)|"
    r"(?:vacante|oferta)\s+(?:cerrada|cubierta)", re.I)


def _job_leaf(page) -> bool:
    """
    Страница одной вакансии без разметки: адрес глубже раздела вакансий,
    есть отклик, и страница не список — не ссылается на соседние вакансии
    своего раздела (`/careers/engineering/` со ссылками на `/careers/engineering/…`).
    """
    segments = _segments(page.url)
    terms = set(types()["careers"]["url"]) | set(_sd()["job_posting"].get("sections") or ())
    if len(segments) < 2 or not any(s in terms for s in segments[:-1]):
        return False
    if not _APPLY.search(page.raw or ""):
        return False
    base = urlsplit(page.url).path.rstrip("/") + "/"
    children = {urlsplit(link).path for link in page.links or ()
                if urlsplit(link).path.startswith(base) and urlsplit(link).path != base}
    return len(children) < 2


def _job_posting(page) -> list:
    """
    Вакансия и разметка JobPosting по документации Google.

    Обязательны title, description, datePosted, hiringOrganization и
    jobLocation; у полностью удалённой работы jobLocation заменяют
    applicantLocationRequirements вместе с jobLocationType TELECOMMUTE.
    JobPosting — только на странице одной вакансии. Закрытая вакансия
    со своей разметкой должна нести validThrough в прошлом — или потерять
    разметку, или отвечать 404/410.
    """
    from .aeo import _filled
    rules = _sd()["job_posting"]
    postings = _of_type(page, "jobposting")
    if not postings:
        if _microdata_type(page, "JobPosting") or not _job_leaf(page):
            return []
        return [("info", page.url, "job-markup-missing",
                 tr("страница вакансии без разметки JobPosting: без неё вакансия не попадёт "
                    "в поиск работы Google (title, description, datePosted, "
                    "hiringOrganization, jobLocation)"))]
    if len(postings) > 1:
        return [("warning", page.url, "job-markup-missing",
                 tr("на странице {a0} разметок JobPosting: Google разрешает её только на "
                    "странице одной вакансии — список вакансий её не несёт, каждая "
                    "вакансия размечается на своей странице", a0=len(postings)))]
    values = _lower(postings[0])
    gaps = [name for name in rules["required"] if not _filled(values.get(name))]
    if "joblocation" in gaps:
        kind = values.get("joblocationtype")
        kinds = kind if isinstance(kind, list) else [kind]
        remote = any(str(k).strip().lower() == rules["remote"]["location_type"] for k in kinds)
        if remote and _filled(values.get("applicantlocationrequirements")):
            gaps.remove("joblocation")
    issues = []
    if gaps:
        names = {"dateposted": "datePosted", "hiringorganization": "hiringOrganization",
                 "joblocation": tr("jobLocation (или applicantLocationRequirements и "
                                   "jobLocationType TELECOMMUTE для удалённой работы)")}
        issues.append(("warning", page.url, "job-markup-missing",
                       tr("в разметке JobPosting нет обязательных свойств: {a0} — без них "
                          "Google не покажет вакансию в поиске работы",
                          a0=", ".join(names.get(g, g) for g in gaps))))
    text = " ".join(p for p in (page.title, page.text) if p)
    if _JOB_CLOSED.search(text) and not _past(values.get("validthrough")):
        issues.append(("warning", page.url, "job-markup-missing",
                       tr("вакансия закрыта по тексту страницы, а разметка JobPosting "
                          "осталась без validThrough в прошлом — Google не разрешает "
                          "просроченные вакансии: поставь validThrough прошедшей датой, "
                          "убери разметку или отдай 404/410")))
    return issues


_VIDEO_TAG = re.compile(r"<video\b([^>]*)>", re.I)
_IFRAME = re.compile(r"<iframe\b[^>]*?\s(?:data-)?src\s*=\s*[\"']?([^\"'\s>]+)", re.I)


def _embedded_video(page) -> str:
    """
    Плеер на странице: `<video controls>` или `<iframe>` известного видеохостинга.
    Фоновое `<video autoplay muted loop>` без `controls` — оформление, а не
    видео, и не считается. Слово «видео» в тексте — тем более.
    """
    raw = page.raw or ""
    for attrs in _VIDEO_TAG.findall(raw):
        if re.search(r"(?:^|\s)controls\b", attrs, re.I):
            return "<video controls>"
    players = _sd()["video"]["players"]
    for src in _IFRAME.findall(raw):
        low = src.lower()
        for host in players:
            if host in low:
                return host
    return ""


def _video_object(page) -> list:
    """
    Видео на странице и разметка VideoObject по документации Google.

    Обязательны name, thumbnailUrl и uploadDate; contentUrl или embedUrl
    рекомендованы. Разметки нет, а плеер есть — info: Google находит видео
    и без неё, но хуже.
    """
    from .aeo import _filled
    rules = _sd()["video"]
    videos = _of_type(page, "videoobject")
    if not videos:
        player = _embedded_video(page)
        if not player or _microdata_type(page, "VideoObject"):
            return []
        return [("info", page.url, "video-markup-missing",
                 tr("на странице есть видеоплеер ({a0}), а разметки VideoObject нет — "
                    "Google рекомендует её, чтобы видео попало в видеорезультаты: name, "
                    "thumbnailUrl, uploadDate и contentUrl или embedUrl", a0=player))]
    gaps, either = set(), False
    for video in videos:
        values = _lower(video)
        gaps |= {name for name in rules["required"] if not _filled(values.get(name))}
        either = either or not any(_filled(values.get(n)) for n in rules["one_of"])
    if gaps:
        names = {"thumbnailurl": "thumbnailUrl", "uploaddate": "uploadDate"}
        return [("warning", page.url, "video-markup-missing",
                 tr("в разметке VideoObject нет обязательных свойств: {a0} — без них видео "
                    "не годится для видеорезультатов Google",
                    a0=", ".join(names.get(g, g) for g in sorted(gaps))))]
    if either:
        return [("info", page.url, "video-markup-missing",
                 tr("в разметке VideoObject нет ни contentUrl, ни embedUrl — Google "
                    "рекомендует хотя бы одно: адрес файла видео или самого плеера, "
                    "а не страницы"))]
    return []


_W3C = re.compile(r"^\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?"
                  r"(?:Z|[+-]\d{2}:\d{2}))?$")
_ISO639 = re.compile(r"^[a-z]{2,3}$")
_NEWS_TYPES = frozenset({"newsarticle", "reportage", "analysisnewsarticle",
                         "opinionnewsarticle", "reviewnewsarticle", "backgroundnewsarticle"})


def _news_label(source: str) -> str:
    return source if "://" in source else (source.replace("\\", "/").rsplit("/", 1)[-1] or source)


def _news_sitemap(live: list, sitemap, profile: str) -> list:
    """
    Новостной sitemap Google (`<news:news>`).

    Есть — проверяется по документации: название и язык издания, дата
    публикации и заголовок обязательны; язык — код ISO 639 (кроме zh-cn и
    zh-tw); не больше 1000 `<news:news>` на файл; только статьи последних
    двух дней. Нет — info только у издания (профиль media) со статьями
    NewsArticle или разделом новостей: блогу новостной sitemap не нужен.
    `sitemap` — результат `doctor.read_sitemaps`; None — sitemap не читался,
    и об отсутствии сказать нечего.
    """
    from datetime import date, timedelta
    if not sitemap:
        return []
    rules = _sd()["news_sitemap"]
    files = sitemap.get("news") or []
    issues = []
    oldest = date.today() - timedelta(days=rules["max_age_days"])
    for item in files:
        where = _news_label(item.get("source") or "")
        entries = item.get("entries") or []
        problems = []
        if len(entries) > rules["max_per_file"]:
            problems.append(tr("{a0} <news:news> — больше {a1} на файл: раздели его на "
                               "несколько", a0=len(entries), a1=rules["max_per_file"]))
        missing = [e["loc"] for e in entries
                   if not all(e.get(k) for k in ("name", "language", "date", "title"))]
        if missing:
            problems.append(tr("{a0} записей без обязательного <news:name>, <news:language>, "
                               "<news:publication_date> или <news:title> (например, {a1})",
                               a0=len(missing), a1=missing[0]))
        language = sorted({e["language"] for e in entries if e.get("language")
                           and not _ISO639.match(e["language"])
                           and e["language"].lower() not in rules["language_exceptions"]})
        if language:
            problems.append(tr("язык не код ISO 639 из двух-трёх букв: {a0} (исключения — "
                               "zh-cn и zh-tw)", a0=", ".join(language[:3])))
        dates = [e["date"] for e in entries if e.get("date") and not _W3C.match(e["date"])]
        if dates:
            problems.append(tr("<news:publication_date> не в формате W3C: {a0}",
                               a0=", ".join(sorted(set(dates))[:3])))
        doubled = [e["loc"] for e in entries if (e.get("blocks") or 1) > 1]
        if doubled:
            problems.append(tr("у {a0} <url> больше одного <news:news>", a0=len(doubled)))
        if problems:
            issues.append(("warning", where, "news-sitemap",
                           tr("новостной sitemap {a0} нарушает правила Google: {a1}",
                              a0=where, a1="; ".join(problems))))
        stale = 0
        for entry in entries:
            if _W3C.match(entry.get("date") or ""):
                try:
                    if date(*(int(n) for n in entry["date"][:10].split("-"))) < oldest:
                        stale += 1
                except ValueError:
                    continue
        if stale:
            issues.append(("info", where, "news-sitemap",
                           tr("в новостном sitemap {a0}: {a1} статей старше {a2} дней — Google "
                              "просит держать в нём только статьи последних двух дней; "
                              "старые убери из файла или сними с них <news:news>",
                              a0=where, a1=stale, a2=rules["max_age_days"])))
    if files or profile != "media" or not sitemap.get("urls"):
        return issues
    news = [p for p in live if ld_types(p) & _NEWS_TYPES
            or (_segments(p.url)[:1] in (["news"], ["новости"]) and len(_segments(p.url)) > 1)]
    if news:
        issues.append(("info", "", "news-sitemap",
                       tr("в sitemap нет ни одной записи <news:news>, а на сайте {a0} "
                          "новостных статей (например, {a1}) — Google рекомендует изданиям "
                          "новостной sitemap со статьями последних двух дней. Если он есть "
                          "отдельным файлом, передай его через --sitemap",
                          a0=len(news), a1=news[0].url)))
    return issues


def _given(value) -> bool:
    """
    Политика указана: заполненное значение, ссылка `@id` или узел своего
    типа. Полноту самой политики здесь не проверяем — только что она есть.
    """
    from .aeo import _filled
    if isinstance(value, list):
        return any(_given(v) for v in value)
    return _filled(value) or (isinstance(value, dict) and _filled(value.get("@type")))


_PRODUCT_TYPES = frozenset({"product", "productgroup", "individualproduct", "productmodel"})
_OFFER_TYPES = frozenset({"offer", "aggregateoffer"}) | _PRODUCT_TYPES


def _merchant_policy(live: list, product_urls) -> list:
    """
    Условия возврата и доставки для карточек товаров Google (merchant listings).

    Google рекомендует `hasMerchantReturnPolicy` и `shippingDetails` в Offer
    или — лучше — общую политику на уровне организации:
    `Organization.hasMerchantReturnPolicy` и `Organization.hasShippingService`.
    Настройки в Merchant Center их тоже заменяют, поэтому находка одна на
    сайт и уровня info. Карточки без Product с ценой здесь не считаются:
    о них говорит `product-markup-missing`.
    """
    from .aeo import _ld_types
    rules = _sd()["merchant_policy"]
    org_return = org_shipping = False
    for page in live:
        for node, parent in _ld_walk(page):
            kinds = frozenset(_ld_types(node))
            values = _lower(node)
            if kinds & _OFFER_TYPES or "offershippingdetails" in kinds:
                continue
            if _given(values.get(rules["organization"]["return"])):
                org_return = True
            if _given(values.get(rules["organization"]["shipping"])):
                org_shipping = True
            if "merchantreturnpolicy" in kinds and not parent & _OFFER_TYPES:
                org_return = True
    if org_return and org_shipping:
        return []
    wanted = set(product_urls or ())
    no_return, no_shipping = [], []
    for page in live:
        if page.url not in wanted:
            continue
        products = [i for i in ld_items(page) if _ld_types(i) & _PRODUCT_TYPES]
        offers = [o for p in products for o in _offers(p)]
        if not offers:
            continue
        nodes = [_lower(n) for n in products + offers]
        if not org_return and not any(_given(n.get("hasmerchantreturnpolicy")) for n in nodes):
            no_return.append(page.url)
        if not org_shipping and not any(_given(n.get("shippingdetails")) for n in nodes):
            no_shipping.append(page.url)
    gaps = []
    if no_return:
        gaps.append(tr("условий возврата (hasMerchantReturnPolicy) — у {a0}", a0=len(no_return)))
    if no_shipping:
        gaps.append(tr("условий доставки (shippingDetails) — у {a0}", a0=len(no_shipping)))
    if not gaps:
        return []
    return [("info", "", "merchant-policy-missing",
             tr("в разметке карточек товаров нет {a0} (например, {a1}), и общей политики "
                "организации (Organization.hasMerchantReturnPolicy, hasShippingService) нет "
                "ни на одной странице — Google рекомендует её для карточек товаров. Если "
                "возврат и доставка заданы в Merchant Center, прими находку через ignore",
                a0=tr(" и ").join(gaps), a1=(no_return or no_shipping)[0]))]


# ── запросы ─────────────────────────────────────────────────────────────────

_INTENT_RE = {}


def query_intent(query: str) -> str:
    """
    Класс намерения запроса: navigational, alternatives, comparison, pricing,
    integrations, templates, best, transactional, howto, informational,
    usecase — или пусто. Первый подошедший класс в порядке справочника.
    Подсказка, а не приговор: правила консервативны и узнают явные слова.
    """
    text = " ".join(str(query or "").lower().split())
    if not text:
        return ""
    for intent_id, entry in intents().items():
        pattern = _INTENT_RE.get(intent_id)
        if pattern is None:
            pattern = _INTENT_RE[intent_id] = re.compile(entry["re"], re.I | re.UNICODE)
        if pattern.search(text):
            return intent_id
    return ""


def _query_demand(records: list) -> dict:
    """
    Запрос → показы. Строки уровня «запрос» точнее пар «запрос × страница»
    (одна и та же сессия показа не делится по страницам), поэтому пары
    берутся, только если строк запросов нет.
    """
    from .gsc import PAIR, QUERY, norm_query
    query_rows = [r for r in records if r.get("level") == QUERY and r.get("query")]
    rows = query_rows or [r for r in records if r.get("level") == PAIR and r.get("query")]
    demand = defaultdict(int)
    for row in rows:
        demand[norm_query(row["query"])] += int(row.get("impressions") or 0)
    return dict(demand)


def demand_without_page(records: list, pages: list, site: str = "",
                        min_impressions: int = MIN_DEMAND) -> dict:
    """
    Намерения со спросом в выгрузке и без страницы, которая им отвечает.

    Возвращает {"intents": {класс: {"queries", "impressions"}}, "rows": [...]},
    где `rows` — только классы без страницы, с примерами запросов.
    """
    demand = _query_demand(records)
    found = coverage(pages)
    present = set(found) | set(external_types(pages, site))
    by_intent = defaultdict(lambda: {"queries": [], "impressions": 0})
    for query, shown in demand.items():
        intent = query_intent(query)
        if intent:
            by_intent[intent]["queries"].append((query, shown))
            by_intent[intent]["impressions"] += shown
    rows = []
    for intent_id, entry in intents().items():
        got = by_intent.get(intent_id)
        served = entry.get("served_by") or []
        if not got or not served or present & set(served):
            continue
        if got["impressions"] < min_impressions:
            continue
        top = sorted(got["queries"], key=lambda q: (-q[1], q[0]))
        rows.append({"intent": intent_id, "queries": len(top),
                     "impressions": got["impressions"], "served_by": served,
                     "examples": [q for q, _n in top[:5]]})
    rows.sort(key=lambda r: -r["impressions"])
    return {"intents": {k: {"queries": len(v["queries"]), "impressions": v["impressions"]}
                        for k, v in by_intent.items()},
            "rows": rows}


def render_demand(result: dict) -> list:
    """Раздел «спрос без страницы» для консоли."""
    lines = []
    if not result["intents"]:
        return lines
    lines.append(tr("\nСпрос без страницы (намерения запросов выгрузки и типы страниц сборки):"))
    if not result["rows"]:
        lines.append(tr("  у каждого намерения со спросом есть страница подходящего типа"))
        return lines
    for row in result["rows"]:
        lines.append(tr("  {a0}: {a1} запросов, {a2} показов — нет страницы типа {a3}. "
                        "Например: {a4}", a0=intent_title(row["intent"]), a1=row["queries"],
                        a2=row["impressions"],
                        a3=tr(" или ").join(f"«{title(t)}»" for t in row["served_by"]),
                        a4=", ".join(f"«{q}»" for q in row["examples"][:3])))
    lines.append(tr("  Это подсказка по словам запроса, а не прогноз трафика: страница под "
                    "намерение не обещает позиций."))
    return lines
