# -*- coding: utf-8 -*-
"""
Профили типов контента.

Пакет универсален, но «универсально» не значит «одинаково». Каталог городов,
афиша событий, лента пользовательских обсуждений и лендинг продукта ломаются
по-разному, и пороги, разумные для одного, абсурдны для другого:

  * 250 слов — норма для гайда и приговор для карточки события;
  * похожесть 0,80 между двумя страницами каталога — беда, а между двумя
    карточками одного мероприятия в разных городах — нормальная жизнь;
  * сверка фактов с датасетом бессмысленна там, где страницы пишут люди,
    а датасета нет вовсе;
  * для афиши главная проблема вообще не в дублях, а в том, что событие
    прошло, а страница осталась в индексе.

Профиль — это не «настройки по вкусу», а признание того, что проверки должны
отличаться. Он выбирается один раз на проект и записывается в `indexgap.json`
или в описание портфеля.

Значения ниже — отправная точка, а не истина. Пакет печатает, какой профиль
применён и что именно он поменял; спорить с ним нужно цифрами из своего проекта.

**Калибровка 28 августа 2026.** Пороги перестали быть догадкой: они сверены
с шестью живыми сайтами — 7 149 адресов из sitemap, 5 041 страница скачана
и разобрана. Что измерено (объём основного текста в словах, без меню и подвала):

    сайт                 страниц   p05    p10   медиана   p95
    визы (каталог)          2970    201    424      815   3124
    недвижимость UAE        1100      0      0        0      0   ← пустые JS-каркасы
    недвижимость Dubai       900      3      3        3      3   ← то же
    релокация (продукт)       45    397    432      811   1940
    SaaS-лендинг              17    793    928     1512   2010
    приложение (продукт)       9     65     71     1186   3476

Отсюда:

  * `thin_words: 250` для каталога стоит между p05 (201) и p10 (424) — то есть
    ловит нижние 6% и не трогает норму. Порог оставлен, но теперь он не на глаз.
  * `near_duplicate: 0.80` на живом каталоге даёт 588 страниц из 2970 (20%),
    и это правда: страновые гайды совпадают на 86–97%. Но распределение
    похожести непрерывное — «долины» между нормой и дублем нет (p10 партнёра
    0,62, медиана 0,76, p90 0,90). Значит любой порог здесь — политика,
    а не открытие; пакет говорит это вслух и считает группы, а не страницы.
  * `thin_words: 300` для продукта ниже p05 всех трёх живых лендингов, кроме
    юридических страниц приложения (65 слов) — их он и находит, справедливо.
  * Профили `events` и `ugc` живого материала в этом портфеле не получили:
    их пороги остаются обоснованными рассуждением, и это честно сказано здесь.
"""

from __future__ import annotations
from .i18n import N_, tr

PROFILES = {
    "catalog": {
        "title": N_("Каталог или справочник"),
        "about": N_("Страницы порождаются строками данных: города, страны, услуги, товары. Классический programmatic — то, ради чего пакет и писался."),
        "checks": {
            "thin_words": 250,
            "near_duplicate": 0.80,
            "similar": 0.55,
            "max_click_depth": 3,
        },
        "content": {
            "template_share": 0.70,
        },
        "aeo": {},
        "expects_dataset": True,
        "notes": [
            N_("Сверка фактов здесь главная: цифры на странице обязаны быть в строке датасета."),
            N_("Одинаковый скелет заголовков на всех страницах — первый признак того, что шаблон вытеснил содержание."),
        ],
    },
    "events": {
        "title": N_("События и даты"),
        "about": N_("Афиша, расписания, площадки. Страницы живут недолго: главная беда не дубли, а прошедшее событие, оставшееся в индексе."),
        "checks": {
            # Карточка события короче гайда по своей природе.
            "thin_words": 120,
            # Две карточки одного тура в разных городах законно похожи.
            "near_duplicate": 0.88,
            "similar": 0.70,
            "max_click_depth": 4,
        },
        "content": {
            "template_share": 0.85,
        },
        "aeo": {
            "answer_min": 30,
        },
        "expects_dataset": True,
        "checks_freshness": True,
        "notes": [
            N_("Прошедшее событие, открытое для индексации, — мусор в выдаче и удар по доверию. Проверка `stale-event` смотрит именно это."),
            N_("Даты обязаны быть машиночитаемыми: в JSON-LD `Event.startDate` или во фронтматтере. Иначе ни проверить, ни показать в выдаче."),
        ],
    },
    "ugc": {
        "title": N_("Пользовательский контент и лента"),
        "about": N_("Обсуждения, отзывы, публикации людей. Страницы не порождаются датасетом, поэтому половина проверок пакета здесь неприменима — и честнее их выключить, чем показывать пустой результат."),
        "checks": {
            "thin_words": 60,
            "near_duplicate": 0.92,
            "similar": 0.80,
            "max_click_depth": 5,
            # Лента по природе имеет общую обвязку на всех страницах.
            "unique_share_min": 0.12,
        },
        "content": {
            "template_share": 0.95,
        },
        "aeo": {},
        "expects_dataset": False,
        "skip_facts": True,
        "notes": [
            N_("Сверка фактов не делается: датасета нет, сверять не с чем. Если пакет промолчал — это не «всё хорошо», это «нечем проверять»."),
            N_("Главное здесь — тонкие страницы и глубина: обсуждение из двух реплик индексировать нечем, а лента прячет старое глубоко."),
            N_("Шаблонность почти не показательна: общая обвязка ленты одинакова по определению."),
        ],
    },
    # ── типы бизнеса ─────────────────────────────────────────────────────────
    # Профили ниже — не только пороги, но и `page_types`: какие страницы
    # сайт такого бизнеса обычно держит (`warning` — без неё не ответить на
    # главный запрос бизнеса, `info` — обычно есть). `check --profile saas`
    # раскладывает страницы по типам и называет недостающие (`pagetype-missing`).
    # Пороги — для десятков страниц (лендинги продукта) и от `catalog`
    # (магазин, площадка, издание — сотни и тысячи страниц).
    "saas": {
        "title": N_("B2B SaaS"),
        "about": N_("Продукт по подписке: возможности, цены, интеграции, сценарии и отрасли, сравнения с конкурентами, документация, история изменений, блог. Кроме порогов, проверяет, есть ли страницы, на которые приходит спрос."),
        "checks": {
            "thin_words": 300,
            "near_duplicate": 0.85,
            "similar": 0.70,
            "max_click_depth": 3,
            "boilerplate_min_pages": 12,
        },
        "content": {
            "template_share": 0.90,
            "min_pages_for_seams": 10,
        },
        "aeo": {
            "answer_min": 60,
            "answer_max": 280,
            "question_share": 0.35,
        },
        "expects_dataset": False,
        "page_types": {
            "pricing": "warning", "docs": "warning", "feature": "info",
            "integrations": "info", "usecase": "info", "comparison": "info",
            "casestudy": "info", "trust": "info", "changelog": "info",
            "article": "info", "about": "info", "contact": "info", "legal": "info",
        },
        "notes": [
            N_("Спрос SaaS приходит на цены, сравнения («X vs Y», «альтернативы X»), интеграции и сценарии «X для Y» — у каждого запроса должна быть своя страница."),
            N_("Отзывы на G2, Capterra и Trustpilot — вне сайта: `indexgap listings` и `indexgap entity`."),
        ],
    },
    "ecommerce": {
        "title": N_("Интернет-магазин"),
        "about": N_("Карточки товаров, категории, условия доставки и возврата. Главное — машиночитаемая цена и наличие на карточке: их читают сниппет и бесплатные карточки товаров Google."),
        "checks": {
            "thin_words": 120,
            "near_duplicate": 0.88,
            "similar": 0.70,
            "max_click_depth": 4,
        },
        "content": {
            "template_share": 0.90,
        },
        "aeo": {},
        "expects_dataset": False,
        "page_types": {
            "product": "warning", "category": "warning", "policy": "warning",
            "contact": "warning", "legal": "info", "about": "info", "faq": "info",
            "reviews": "info", "article": "info",
        },
        "notes": [
            N_("Карточка товара без Product и Offer (цена, валюта, наличие) — находка `product-markup-missing`; фид Merchant Center её заменяет для Shopping, но не для сниппета."),
            N_("Карточки одной модели в разных цветах законно похожи: порог дублей выше, чем у каталога."),
        ],
    },
    "local": {
        "title": N_("Местные услуги"),
        "about": N_("Мастерская, клиника, салон, юрист в своём городе. Спрос приходит с карт и по запросам «услуга + город»: нужны страницы услуг, адрес, телефон и разметка LocalBusiness."),
        "checks": {
            "thin_words": 200,
            "near_duplicate": 0.85,
            "similar": 0.70,
            "max_click_depth": 3,
            "boilerplate_min_pages": 12,
        },
        "content": {
            "template_share": 0.90,
            "min_pages_for_seams": 10,
        },
        "aeo": {},
        "expects_dataset": False,
        "page_types": {
            "service": "warning", "contact": "warning", "location": "info",
            "about": "info", "reviews": "info", "pricing": "info", "faq": "info",
            "legal": "info",
        },
        "notes": [
            N_("Карточки на картах проверяет `indexgap maps`; здесь — сам сайт: LocalBusiness с названием и адресом (`localbusiness-missing`) и страницы услуг."),
            N_("Страницы «услуга в районе X», различающиеся только названием района, — те же городские клоны: их ловят проверки дублей."),
        ],
    },
    "media": {
        "title": N_("Издание или блог"),
        "about": N_("Статьи и новости. Трафик приходит из поиска, Google Discover и новостных блоков: нужны даты, авторы, страница о редакции и разрешение на крупные картинки."),
        "checks": {
            "thin_words": 250,
            "near_duplicate": 0.85,
            "similar": 0.65,
            "max_click_depth": 4,
        },
        "content": {
            "template_share": 0.90,
        },
        "aeo": {},
        "expects_dataset": False,
        "page_types": {
            "article": "warning", "about": "warning", "contact": "info",
            "author": "info", "editorial": "info", "legal": "info",
        },
        "notes": [
            N_("Даты и авторы статей проверяют `no-date` и `no-author`; для Discover — `discover-image-preview` (max-image-preview:large)."),
            N_("Политика Google News просит у изданий понятные даты, подписи и сведения об авторах и издателе: страницы о редакции и авторов — не формальность."),
        ],
    },
    "marketplace": {
        "title": N_("Маркетплейс или доска объявлений"),
        "about": N_("Объявления и карточки продавцов, категории, правила площадки. Страниц много и они похожи по природе; спрос приходит на категории и на сами объявления."),
        "checks": {
            "thin_words": 100,
            "near_duplicate": 0.90,
            "similar": 0.75,
            "max_click_depth": 4,
            "unique_share_min": 0.12,
        },
        "content": {
            "template_share": 0.95,
        },
        "aeo": {},
        "expects_dataset": False,
        "page_types": {
            "category": "warning", "product": "warning", "legal": "warning",
            "docs": "info", "pricing": "info", "trust": "info", "about": "info",
            "contact": "info", "faq": "info",
        },
        "notes": [
            N_("Объявление-товар проверяется как карточка магазина: Product и Offer с ценой и валютой."),
            N_("Закрытое или проданное объявление, оставшееся в индексе, — та же беда, что прошедшее событие: проверь его noindex или 410."),
        ],
    },
    "app": {
        "title": N_("Сайт мобильного приложения"),
        "about": N_("Сайт, который ведёт в App Store и Google Play. Главное — ссылки на магазины, Smart App Banner для Safari, поддержка и политика конфиденциальности, которую требуют магазины."),
        "checks": {
            "thin_words": 150,
            "near_duplicate": 0.85,
            "similar": 0.70,
            "max_click_depth": 3,
            "boilerplate_min_pages": 12,
        },
        "content": {
            "template_share": 0.90,
            "min_pages_for_seams": 10,
        },
        "aeo": {},
        "expects_dataset": False,
        "page_types": {
            "download": "warning", "legal": "warning", "docs": "info", "feature": "info",
            "pricing": "info", "contact": "info", "changelog": "info", "article": "info",
        },
        "notes": [
            N_("Поиск внутри App Store и Google Play (ASO) пакет не проверяет: это кабинеты магазинов. Здесь — то, что связывает сайт с приложением."),
        ],
    },
    "devtools": {
        "title": N_("Инструменты разработчика и API"),
        "about": N_("API, SDK, библиотека или CLI. Спрос приходит в документацию и справочник API: «how to …», сообщения об ошибках, сравнения с аналогами."),
        "checks": {
            "thin_words": 150,
            "near_duplicate": 0.88,
            "similar": 0.72,
            "max_click_depth": 4,
        },
        "content": {
            "template_share": 0.90,
        },
        "aeo": {
            "answer_min": 40,
        },
        "expects_dataset": False,
        "page_types": {
            "docs": "warning", "api": "warning", "pricing": "info", "changelog": "info",
            "integrations": "info", "comparison": "info", "article": "info",
            "trust": "info", "legal": "info",
        },
        "notes": [
            N_("Документация на поддомене (docs.…, developers.…) засчитывается по ссылке на неё: проверь тот поддомен отдельным прогоном."),
            N_("Справочные страницы API короче статей и похожи друг на друга по природе: пороги ниже и мягче."),
        ],
    },
    "ymyl": {
        "title": N_("Финансы, здоровье, право (YMYL)"),
        "about": N_("Темы, где ошибка стоит денег или здоровья. Нужны авторы с квалификацией, страница о редакции и о проверке материалов, контакты; даты и авторы — на каждой статье."),
        "checks": {
            "thin_words": 300,
            "near_duplicate": 0.80,
            "similar": 0.60,
            "max_click_depth": 3,
        },
        "content": {
            "template_share": 0.85,
        },
        "aeo": {},
        "expects_dataset": False,
        "page_types": {
            "about": "warning", "author": "warning", "contact": "warning",
            "editorial": "info", "legal": "info", "article": "info",
        },
        "notes": [
            N_("Если страницы порождаются датасетом (ставки, тарифы, дозировки), передай --dataset: сверка чисел здесь важнее, чем где-либо."),
            N_("Даты и авторы проверяют `no-date` и `no-author`; здесь их отсутствие весит больше, чем в любом другом профиле."),
        ],
    },
}

DEFAULT_PROFILE = "catalog"

# Старые профили — тихие синонимы (stability.PROFILE_ALIASES). Определение
# `product` — ровно как в 2.4: те же пороги, без проверки типов страниц,
# поэтому `--profile product` даёт тот же результат, что в 2.4. В списке
# `indexgap profiles`, в справке и в документации их нет — там советуется
# `saas` (те же пороги плюс типы страниц) или `app`.
LEGACY_PROFILES = {
    "product": {
        "title": N_("Лендинги продукта или SaaS"),
        "about": N_("Десятки страниц, а не тысячи. Дубли не проблема; проблема — машинная читаемость и попадание в ответы ИИ-поиска."),
        "checks": {
            "thin_words": 300,
            "near_duplicate": 0.85,
            "similar": 0.70,
            "max_click_depth": 3,
            "boilerplate_min_pages": 12,
        },
        "content": {
            "template_share": 0.90,
            "min_pages_for_seams": 10,
        },
        "aeo": {
            "answer_min": 60,
            "answer_max": 280,
            "question_share": 0.35,
        },
        "expects_dataset": False,
        "notes": [
            N_("На двух десятках страниц статистика дублей и шаблонности недостоверна — пакет это скажет сам, и спорить не надо."),
            N_("Здесь окупается AEO-часть: прямой ответ в первом абзаце, вопросные подзаголовки, валидная разметка, открытые ИИ-краулеры."),
        ],
    },
}



def get(name: str) -> dict:
    """Профиль по имени. Неизвестное имя — ошибка, а не молчаливый дефолт."""
    from .core import SourceError

    key = (name or DEFAULT_PROFILE).strip().lower()
    if key in LEGACY_PROFILES:
        # Старое имя (stability.PROFILE_ALIASES): работает молча, как в 2.4.
        return LEGACY_PROFILES[key]
    if key not in PROFILES:
        raise SourceError(
            tr("Профиль «{a0}» неизвестен. Доступны: ", a0=name)
            + ", ".join(sorted(PROFILES))
            + tr("\n    Что они значат — `indexgap profiles` и раздел «Профили типов контента» в "
               "руководстве (docs/guide.html)."))
    return PROFILES[key]


def apply(config: dict, name: str) -> dict:
    """
    Накладывает профиль на настройки проекта.

    Порядок важен: профиль ниже того, что человек написал руками.
    Явная настройка в `indexgap.json` всегда сильнее пресета.
    """
    from .core import SourceError

    profile = get(name)
    out = dict(config or {})
    for section in ("checks", "content", "aeo"):
        value = out.get(section)
        if value is not None and not isinstance(value, dict):
            raise SourceError(
                tr("В настройках проекта раздел `{a0}` должен быть объектом с порогами, а не {a1}.\n    Путь к страницам записывается полем `pages`, не `content` — поправь indexgap.json.", a0=section, a1=type(value).__name__))
        merged = dict(profile.get(section) or {})
        merged.update(value or {})
        out[section] = merged
    # Свой near_duplicate ниже профильного similar: «похожие» профиля
    # опускаются следом, в той же пропорции. Иначе явная настройка падала
    # с ошибкой о `similar`, которого человек не писал.
    user_checks = (config or {}).get("checks") or {}
    preset = profile.get("checks") or {}
    nd, sim, p_nd = (user_checks.get("near_duplicate"), preset.get("similar"),
                     preset.get("near_duplicate"))
    if ("similar" not in user_checks and sim and p_nd
            and isinstance(nd, (int, float)) and not isinstance(nd, bool)
            and 0 < nd <= 1 and sim > nd):
        out["checks"]["similar"] = round(nd * sim / p_nd, 2)
    from . import settings
    notes = settings.unknown_keys(out)
    for section in ("content", "aeo", "freshness"):
        notes += settings.check_section(section, out.get(section))
    if (out.get("freshness") and "freshness" in (out.get("_user_keys") or ())
            and not profile.get("checks_freshness", False)):
        # Настройка либо действует, либо названа: даты читает только «events».
        notes.append(tr("раздел freshness в indexgap.json не действует: сроки дат проверяет только профиль events, а выбран «{a0}»",
                        a0=(name or DEFAULT_PROFILE).strip().lower()))
    out["_config_notes"] = notes
    out["_profile"] = (name or DEFAULT_PROFILE).strip().lower()
    out["_profile_title"] = profile["title"]
    out["_profile_notes"] = profile["notes"]
    out["_expects_dataset"] = profile.get("expects_dataset", True)
    out["_skip_facts"] = profile.get("skip_facts", False)
    out["_checks_freshness"] = profile.get("checks_freshness", False)
    out["_page_types"] = dict(profile.get("page_types") or {})
    return out


def describe(name: str) -> str:
    profile = get(name)
    changed = []
    for section in ("checks", "content", "aeo"):
        for key, value in sorted((profile.get(section) or {}).items()):
            changed.append(f"{key}={value}")
    return f"{profile['title']}: " + ", ".join(changed) if changed else profile["title"]
