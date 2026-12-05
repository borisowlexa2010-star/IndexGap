# -*- coding: utf-8 -*-
"""
Намерение запроса — одна реализация на весь пакет. / Query intent, one implementation.

До 2.4 намерение запроса определялось дважды: `generate.query_intent` (plan:
купить, выбрать, узнать) и `pagetypes.query_intent` (ctr-gap и типы страниц:
pricing, comparison, howto…). Правила расходились молча, и поправка в одном
месте не доходила до другого. Теперь движок один: упорядоченный список правил
«метка — признак — исключение», первое подошедшее правило и есть ответ.

Схем разметки две, и у каждой свои метки — так команды печатают ровно то же,
что печатали раньше:

  * `funnel` — воронка `plan`: transactional, commercial, informational;
  * `page` — классы справочника `page_types.json` (`intents`): navigational,
    alternatives, comparison, pricing… — для `ctr-gap` и типов страниц.

`generate.query_intent` и `pagetypes.query_intent` — тонкие обёртки над
`query_intent(…, scheme)`.
"""

from __future__ import annotations

import re

from .core import lazy_re

__all__ = ["query_intent", "rules", "SCHEMES"]

SCHEMES = ("funnel", "page")

# ── воронка plan ─────────────────────────────────────────────────────────────

# Признаки намерения. Только целые слова: «bestiary» — не «best», «toprak» — не «top».
# Русские слова — основами с перечнем окончаний: «цен» без него ловит «центр»
# и «ценные бумаги», а «ценой» почти всегда переносное — «любой ценой».
# «аренд» с любым хвостом — все падежи «аренды».
_BUY = (r"buy|buying|prices?(?!\s+of\b)|pricing|costs?(?!\s+of\b)|cheap|cheaper|cheapest|"
        r"discounts?|coupons?|deals|deal\s+(?:on|for|of\s+the\s+day)|hire|rent|rental|"
        r"(?:get|request|free|instant)\s+(?:a\s+)?quotes?|near\s+me|for\s+sale|"
        r"куп(?:ить|лю|им|ите)|покупк\w*|заказ(?:ать|а|у|ом|ы|ов)?|закаж(?:у|ем|ете|ите)|"
        r"цен(?:а|ы|е|у|ам|ами|ах)?|ценник\w*|расценк\w*|прайс\w*|стоимост\w*|"
        r"сколько\s+(?:\w+\s+){0,2}?сто(?:ит|ят|ить|ил|ила|ило|или)|поч[её]м|"
        r"недорог\w*|деш[её]в\w*|аренд\w*|посуточн\w*|доставк\w*|скидк\w*|промокод\w*")
# Слабые глаголы покупки: вопрос «как» сильнее их — «как оформить визу» читают,
# а не покупают. «Снять» — аренда только рядом с жильём, иначе это «снять порчу».
_BUY_WEAK = (r"book\s+(?:a|an|the|now|online|tickets?|flights?|hotels?|rooms?|tables?|"
             r"appointments?)|booking|order\s+(?:a|an)|order\s+(?:\w+\s+)?(?:online|now|today)|"
             r"(?:online|to)\s+order(?:ing)?|"
             r"сн(?:ять|иму|имем|имать|имаю)\s+(?:\w+\s+)?(?:квартир|комнат|дом(?:а|ик|ики)?(?!\w)|жиль|апартамент|"
             r"номер|офис|дач|коттедж|студи|помещени|гараж|койк|хостел|отел|гостиниц)\w*|"
             r"оформить|записаться")
# «или» сравнением не считается: «чай или кофе» — не выбор товара. «top» — только
# «top 10» и «top-rated», иначе это «tank top»; «vs code» — название редактора.
_CHOICE = (r"best|top(?=[\s-]*\d)|top[\s-](?:rated|ranked|picks?)|vs(?!\s+code\b)|versus|"
           r"alternatives?|compare|comparison|reviews?|ratings?|(?:price|cost)\s+of|"
           r"лучш\w*|топ(?![\s-]*менеджер)|сравнени\w*|сравнить|отзыв(?:ы|ов|а|у|ам|ами|ах|ом)?|"
           r"рейтинг\w*|аналог(?:и|ов|а|у|ом)?|альтернатив\w*")
_LEARN = (r"how|what|why|when|where|guide|tutorial|ideas|meaning|definition|"
          r"как|что|зачем|почему|когда|где|инструкция|своими\s+руками|что\s+такое|"
          r"руководство|пошагово")
# Вопрос о способе, перед которым слабый глагол покупки уступает.
_HOW = r"how|why|what|как|зачем|почему|что|guide|tutorial|инструкция|своими\s+руками|пошагово"


def _whole(words: str):
    return lazy_re(r"(?<![\w])(?:" + words + r")(?![\w])", re.I | re.UNICODE)


# Покупка сильнее выбора, выбор сильнее вопроса: «лучшая цена на визу» —
# покупка. Слабый глагол покупки уступает вопросу «как».
_FUNNEL = (
    ("transactional", _whole(_BUY), None),
    ("transactional", _whole(_BUY_WEAK), _whole(_HOW)),
    ("commercial", _whole(_CHOICE), None),
    ("informational", _whole(_LEARN), None),
)

# ── классы справочника page_types.json ───────────────────────────────────────

_PAGE_RE = {}


def _page_rules() -> list:
    """Правила классов справочника в его порядке; регулярки собираются по разу."""
    from .pagetypes import intents
    out = []
    for intent_id, entry in intents().items():
        pattern = _PAGE_RE.get(intent_id)
        if pattern is None:
            pattern = _PAGE_RE[intent_id] = re.compile(entry["re"], re.I | re.UNICODE)
        out.append((intent_id, pattern, None))
    return out


def rules(scheme: str = "page") -> list:
    """[(метка, признак, исключение или None)] схемы в порядке проверки."""
    if scheme == "funnel":
        return list(_FUNNEL)
    if scheme == "page":
        return _page_rules()
    raise ValueError(scheme)


def _prepare(query, scheme: str) -> str:
    # Справочник пишет правила под строчный текст с одиночными пробелами;
    # воронка — под текст как есть (re.I), так она работала всегда.
    if scheme == "page":
        return " ".join(str(query or "").lower().split())
    return query or ""


def query_intent(query, scheme: str = "page") -> str:
    """
    Намерение запроса в схеме `scheme` или пусто. Первое подошедшее правило:
    признак найден, а исключения (если оно есть) в запросе нет.
    Подсказка, а не приговор: правила консервативны и узнают явные слова.
    """
    text = _prepare(query, scheme)
    if not text:
        return ""
    for label, pattern, unless in rules(scheme):
        if pattern.search(text) and not (unless is not None and unless.search(text)):
            return label
    return ""
