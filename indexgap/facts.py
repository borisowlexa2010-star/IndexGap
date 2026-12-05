# -*- coding: utf-8 -*-
"""
Факты, которые разошлись между языковыми версиями одной страницы.

Перевод — место, где цифры портятся тихо: сбор $35 в оригинале становится
«$53» в арабской версии, срок «85%» — «58%» в индонезийской. Проверка фактов
против данных этого не видит, когда датасета нет или переводы делаются
отдельно от него, а читатель каждой версии видит только свой язык.

Сравниваются только сильные факты — цены и проценты, — и только в одной
валюте: арабская версия, которая сознательно показывает цены в дирхамах,
а английская в долларах, не расходится, а локализована. Переводы, закрытые
от индекса, не участвуют: их никто не увидит в выдаче.
"""

from __future__ import annotations

import re

from .core import url_key
from .i18n import tr

# Единица цены → валюта. Неизвестная единица сравнивается сама с собой.
_CURRENCY = {
    "$": "USD", "usd": "USD", "dollar": "USD", "dollars": "USD", "دولار": "USD",
    "دولارا": "USD", "دولارات": "USD", "долл": "USD", "доллар": "USD",
    "долларов": "USD", "доллара": "USD", "доллары": "USD", "dolar": "USD",
    "dólares": "USD", "dollari": "USD",
    "€": "EUR", "eur": "EUR", "euro": "EUR", "euros": "EUR", "евро": "EUR",
    "£": "GBP", "gbp": "GBP", "pound": "GBP", "pounds": "GBP",
    "₽": "RUB", "rub": "RUB", "руб": "RUB", "рубль": "RUB", "рублей": "RUB", "рубля": "RUB",
    "₹": "INR", "inr": "INR", "rupee": "INR", "rupees": "INR", "रुपये": "INR", "रुपया": "INR",
    "रुपए": "INR",
    "¥": "JPY", "jpy": "JPY", "円": "JPY", "yen": "JPY",
    "元": "CNY", "cny": "CNY", "yuan": "CNY",
    "₩": "KRW", "krw": "KRW", "원": "KRW", "won": "KRW",
    "₪": "ILS", "ils": "ILS", "שקל": "ILS", "שקלים": "ILS", 'ש"ח': "ILS",
    "฿": "THB", "thb": "THB", "baht": "THB", "บาท": "THB",
    "ريال": "SAR", "sar": "SAR", "درهم": "AED", "aed": "AED", "دراهم": "AED",
    "sgd": "SGD", "myr": "MYR", "idr": "IDR", "aud": "AUD", "cad": "CAD",
    "chf": "CHF", "try": "TRY", "tl": "TRY", "₺": "TRY", "lira": "TRY", "ليرة": "TRY",
    "kzt": "KZT", "тенге": "KZT", "uah": "UAH", "грн": "UAH", "₴": "UAH",
    "гривень": "UAH",
    # Коды, которые content.CURRENCY_CODES читает ценой: без них цена в SEK
    # находилась, но не сравнивалась.
    "sek": "SEK", "nok": "NOK", "dkk": "DKK", "nzd": "NZD", "qar": "QAR",
    # Доллар по-немецки, по-турецки, по-польски, по-чешски, по-вьетнамски,
    # по-японски и по-китайски.
    "us-dollar": "USD", "us-dollars": "USD", "doları": "USD", "dolarları": "USD",
    "dolarów": "USD", "dolary": "USD", "dolarů": "USD", "đô": "USD",
    "米ドル": "USD", "美金": "USD",
    # Доллары по-персидски, на урду, бенгали, хинди, тайском, иврите, украинском,
    # японском, китайском и корейском.
    "دلار": "USD", "ڈالر": "USD", "ডলার": "USD", "डॉलर": "USD", "डालर": "USD",
    "ดอลลาร์": "USD", "דולר": "USD", "דולרים": "USD", "долар": "USD", "доларів": "USD",
    "долара": "USD", "долари": "USD", "ドル": "USD", "美元": "USD", "달러": "USD",
    "us$": "USD",
    "یورو": "EUR", "يورو": "EUR", "यूरो": "EUR", "ยูโร": "EUR", "יורו": "EUR", "ユーロ": "EUR",
    "欧元": "EUR", "유로": "EUR",
    "엔": "JPY", "人民币": "CNY", "港元": "HKD", "hk$": "HKD", "hkd": "HKD",
    "新元": "SGD", "s$": "SGD", "a$": "AUD", "au$": "AUD", "c$": "CAD", "ca$": "CAD",
    "nz$": "NZD", "nt$": "TWD", "r$": "BRL", "brl": "BRL", "mx$": "MXN", "mxn": "MXN",
    "col$": "COP", "cl$": "CLP", "rm": "MYR", "ringgit": "MYR", "rp": "IDR",
    "rupiah": "IDR", "rs": "INR", "টাকা": "BDT", "৳": "BDT", "রুপি": "INR",
    "روپے": "PKR", "روپیہ": "PKR", "تومان": "IRR", "تومن": "IRR", "ریال": "IRR",
    "₱": "PHP", "php": "PHP", "pesos": "MXN", "peso": "MXN", "₫": "VND", "đồng": "VND",
    "dong": "VND", "vnd": "VND", "riyal": "SAR", "riyals": "SAR", "dirham": "AED",
    "dirhams": "AED", "shekel": "ILS", "shekels": "ILS", "₦": "NGN", "naira": "NGN",
    "rand": "ZAR", "zar": "ZAR", "₸": "KZT", "pln": "PLN", "zł": "PLN", "złotych": "PLN",
    # Слова и знаки, которые проверка по данным уже читает как цену.
    "reais": "BRL", "real": "BRL", "фунт": "GBP", "фунтов": "GBP", "фунта": "GBP",
    "pfund": "GBP", "francs": "CHF", "franc": "CHF", "fr": "CHF", "sfr": "CHF",
    "kronor": "SEK", "kroner": "NOK", "kr": "KR", "kč": "CZK", "lei": "RON", "лв": "BGN",
    "гривен": "UAH", "гривна": "UAH", "гривни": "UAH", "гривны": "UAH", "сум": "UZS",
    "сомов": "KGS", "лари": "GEL", "دينار": "DINAR", "جنيه": "EGP", "ريالات": "SAR",
    'ש"ח': "ILS", "nis": "ILS", "रुपए": "INR", "रु": "INR", "₵": "GHS", "₡": "CRC",
    "₲": "PYG", "₭": "LAK", "₮": "MNT", "﷼": "IRR", "dhs": "AED", "ksh": "KES",
    # Арабские страны: коды ISO, падежные формы и сокращения. «120 د.إ» на
    # странице и `AED 120` в данных — одна цена; раньше сокращение читалось
    # как слово «إ» и цена с ним не сравнивалась.
    "aed": "AED", "sar": "SAR", "egp": "EGP", "kwd": "KWD", "bhd": "BHD", "omr": "OMR",
    "jod": "JOD", "mad": "MAD", "iqd": "IQD", "dzd": "DZD", "tnd": "TND", "lbp": "LBP",
    "lyd": "LYD", "yer": "YER", "syp": "SYP",
    "ريالا": "SAR", "ريالاً": "SAR", "ريالًا": "SAR", "درهم": "AED", "دراهم": "AED",
    "درهما": "AED", "درهماً": "AED", "درهمًا": "AED", "دنانير": "DINAR", "دينارا": "DINAR",
    "ديناراً": "DINAR", "دينارًا": "DINAR", "جنيها": "EGP", "جنيهاً": "EGP", "جنيهًا": "EGP",
    "جنيهات": "EGP", "ليرات": "TRY",
}

# Риал, динар, дирхам и «جنيه» — валюты нескольких стран. До 2.4 «ريال» всегда
# читался саудовским риалом, «درهم» — дирхамом ОАЭ, «جنيه» — египетским фунтом,
# и катарская цена «١٠٠ ريال» при `QAR 100` в данных была чужой валютой, а при
# `SAR 100` — своей. Теперь такое слово — «валюта страны неизвестна», пока
# страницу не уточнит контекст (`currency_context`): явный код или знак на
# странице, регион `lang`, регион hreflang, рынок из indexgap.json. Без
# уточнения цена сверяется только со строками, где названа валюта той же
# семьи, — и никогда не превращается в SAR молча.
AMBIGUOUS = {
    "RIYAL": ("SAR", "QAR", "OMR", "YER", "IRR"),
    "DINAR": ("KWD", "BHD", "JOD", "IQD", "DZD", "TND", "LYD", "RSD"),
    "DIRHAM": ("AED", "MAD"),
    "JUNAYH": ("EGP", "SDG", "SSP", "GBP"),
}
for _code, _words in (
        ("RIYAL", ("ريال", "ريالا", "ريالاً", "ريالًا", "ريالات", "riyal", "riyals", "﷼")),
        ("DIRHAM", ("درهم", "دراهم", "درهما", "درهماً", "درهمًا", "dirham", "dirhams")),
        ("JUNAYH", ("جنيه", "جنيها", "جنيهاً", "جنيهًا", "جنيهات"))):
    for _word in _words:
        _CURRENCY[_word] = _code
del _code, _words, _word

# Страна → её валюта из неоднозначных семей: регион `lang`, hreflang и рынка.
_COUNTRY_CURRENCY = {
    "SA": "SAR", "QA": "QAR", "OM": "OMR", "YE": "YER", "IR": "IRR",
    "KW": "KWD", "BH": "BHD", "JO": "JOD", "IQ": "IQD", "DZ": "DZD", "TN": "TND",
    "LY": "LYD", "RS": "RSD", "AE": "AED", "MA": "MAD", "EG": "EGP", "SD": "SDG",
    "SS": "SSP", "GB": "GBP",
}
# Прилагательное страны рядом со словом валюты: «ريال قطري», «الدينار الكويتي»,
# «Omani rial». Сверяется по ключу fold_arabic: «قطرى» и «قطري» — одно слово.
_ADJECTIVES = {
    "سعودي": "SA", "قطري": "QA", "عماني": "OM", "يمني": "YE", "ايراني": "IR",
    "كويتي": "KW", "بحريني": "BH", "اردني": "JO", "عراقي": "IQ", "جزائري": "DZ",
    "تونسي": "TN", "ليبي": "LY", "اماراتي": "AE", "مغربي": "MA", "مصري": "EG",
    "سوداني": "SD", "استرليني": "GB",
    "saudi": "SA", "qatari": "QA", "omani": "OM", "yemeni": "YE", "iranian": "IR",
    "kuwaiti": "KW", "bahraini": "BH", "jordanian": "JO", "iraqi": "IQ",
    "algerian": "DZ", "tunisian": "TN", "libyan": "LY", "emirati": "AE", "uae": "AE",
    "moroccan": "MA", "egyptian": "EG", "sudanese": "SD",
}
_ADJECTIVE_AFTER = re.compile(
    r"(?:ريال|ريالات|دينار|دنانير|درهم|دراهم|جنيه|جنيهات)\w*\s+(?:ال)?([^\W\d_]+)", re.U)
_ADJECTIVE_BEFORE = re.compile(
    r"([A-Za-z]+)\s+(?:riyals?|rials?|dinars?|dirhams?|pounds?)\b", re.I)


def _region(code: str) -> str:
    """Регион языкового кода: `ar-QA` → QA, `ar` → пусто."""
    parts = re.split(r"[-_]", (code or "").strip())
    for part in parts[1:]:
        if len(part) == 2 and part.isalpha():
            return part.upper()
    return ""


def _pick(family: str, countries) -> str:
    """Код валюты семьи, если страны называют ровно одну её валюту, иначе пусто."""
    codes = {_COUNTRY_CURRENCY.get(c) for c in countries} & set(AMBIGUOUS[family])
    return codes.pop() if len(codes) == 1 else ""


def _named_on_page(text: str) -> set:
    """Валюты неоднозначных семей, названные на странице явно: код, знак, прилагательное."""
    from .content import _ALL_CODES
    from .core import fold_arabic
    named = set()
    for symbol, code in ARABIC_SYMBOLS.items():
        if symbol in text:
            named.add(code)
    for word in re.findall(r"(?<![A-Za-z])[A-Z]{3}(?![A-Za-z])", text):
        if word in _ALL_CODES:
            named.add(word)
    folded = fold_arabic(text)
    for match in _ADJECTIVE_AFTER.finditer(folded):
        word = match.group(1)
        country = _ADJECTIVES.get(word) or _ADJECTIVES.get(word[:-1] if word.endswith("ه") else "")
        if country:
            named.add(_COUNTRY_CURRENCY[country])
    for match in _ADJECTIVE_BEFORE.finditer(text):
        country = _ADJECTIVES.get(match.group(1).lower())
        if country:
            named.add(_COUNTRY_CURRENCY[country])
    return named


def currency_context(page=None, markets=None) -> dict:
    """
    {неоднозначная валюта: код ISO} для страницы — то, что уточняет «ريال»,
    «دينار», «درهم» и «جنيه». По порядку, первое однозначное:

      1. валюта семьи, названная на странице явно и одна: `QAR`, «ر.ق»,
         «ريال قطري» (две разные — страница сравнивает валюты, не уточняет);
      2. регион `lang` страницы: `ar-QA`;
      3. регион hreflang, которым страница называет саму себя;
      4. рынок проекта (`markets` из indexgap.json), если среди них ровно
         одна страна этой семьи.

    Неуточнённая валюта остаётся «страна неизвестна»: такую цену сверяют
    только с ценами в валюте той же семьи (`same_currency`).
    """
    out = {}
    text = ""
    lang_region = own_regions = None
    if page is not None:
        text = " ".join(part for part in (getattr(page, "title", ""), getattr(page, "description", ""),
                                          getattr(page, "text", "")) if part)
        lang_region = _region(getattr(page, "lang", "") or "")
    named = _named_on_page(text) if text else set()
    for family, codes in AMBIGUOUS.items():
        mine = named & set(codes)
        if len(mine) == 1:
            out[family] = mine.pop()
            continue
        if mine:
            continue
        code = _pick(family, [lang_region]) if lang_region else ""
        if not code and page is not None:
            if own_regions is None:
                own_regions = _own_hreflang_regions(page)
            code = _pick(family, own_regions)
        if not code and markets:
            code = _pick(family, markets)
        if code:
            out[family] = code
    return out


def _own_hreflang_regions(page) -> set:
    """Регионы hreflang, которыми страница называет саму себя (`ar-QA` → QA)."""
    from .hreflang import absolute, read_alternates
    out = set()
    try:
        alternates = read_alternates(page)
    except Exception:                       # noqa: BLE001 — разметка не повод падать
        return out
    for code, href in alternates or ():
        if url_key(absolute(page.url, href) if href else "") == page.key:
            region = _region(code or "")
            if region:
                out.add(region)
    return out


def same_currency(one: str, other: str) -> bool:
    """
    Одна ли валюта у двух подписей для сверки: равные коды или неуточнённая
    семья («RIYAL») и код из неё (`QAR`). Два разных явных кода семьи — `SAR`
    и `QAR` — разные валюты.
    """
    if one == other:
        return True
    if one in AMBIGUOUS:
        return other in AMBIGUOUS[one]
    if other in AMBIGUOUS:
        return one in AMBIGUOUS[other]
    return False


def resolve(kind: str, context: dict) -> str:
    """Вид цены с поправкой на контекст страницы: «RIYAL» → `QAR` на катарской странице."""
    return (context or {}).get(kind, kind)


# Сокращения арабских валют пишутся через точку — `_kind` делит подпись по
# точкам, поэтому они сверяются целиком до деления.
ARABIC_SYMBOLS = {
    "د.إ": "AED", "ر.س": "SAR", "ج.م": "EGP", "د.ك": "KWD", "د.ب": "BHD", "ر.ع": "OMR",
    "ر.ق": "QAR", "د.أ": "JOD", "د.ا": "JOD", "د.م": "MAD", "د.ج": "DZD", "د.ت": "TND",
    "ل.ل": "LBP", "د.ع": "IQD", "ل.د": "LYD",
}

# Знак `$` без буквы страны пишут и для песо, и для канадского, и для
# сингапурского доллара. Испанская версия с «$700» в песо при «$35» в
# оригинале — не расхождение, а пересчёт. Пересчёт виден по тому, что все
# числа перевода отличаются от оригинала в одно и то же число раз.
CONVERSION_MIN_RATIO = 2.0
_CONVERSION_SPREAD = 0.15

# Сколько разных цен одного вида на странице ещё сравнимо. Прайс-лист на сотню
# позиций — не «факт страницы», а таблица, и порядок строк в переводе другой.
MAX_FACTS = 25

# Сколько лишних цен одного вида перевод может показать и остаться сравнимым.
EXTRA_FACTS = 1


def _kind(unit: str) -> str:
    """Вид факта: `%` или валюта цены; пусто — не сравнивается."""
    text = (unit or "").strip().lower()
    if text == "%":
        return "%"
    from .content import CURRENCY_CODES, _CASED_CODES, _GLUED_SCALES
    for symbol, code in ARABIC_SYMBOLS.items():
        if symbol in text:
            return code
    for word in text.replace(".", " ").split():
        # Тайский множитель пишется вплотную к валюте: «แสนบาท» — это баты.
        for scale in _GLUED_SCALES:
            if word.startswith(scale) and len(word) > len(scale):
                word = word[len(scale):]
                break
        if word in _CURRENCY:
            return _CURRENCY[word]
        # Тайский — без пробелов: «บาทต่อปี» — баты в год.
        for name in ("บาท", "ดอลลาร์", "ยูโร"):
            if word.startswith(name):
                return _CURRENCY[name]
        # Любой код ISO, который читает проверка по данным: `SEK`, `NOK`, `QAR`.
        if word.upper() in (CURRENCY_CODES + "|" + _CASED_CODES).split("|"):
            return "ILS" if word.upper() == "NIS" else word.upper()
    for ch in text:
        if ch in _CURRENCY:
            return _CURRENCY[ch]
    # Цена в валюте, которой нет в словаре («٥٠٠ جنيه», «٢٠ ﷼»), — своя
    # единица без множителя: «ألف جنيه» и «جنيه» — одна валюта.
    from .content import SCALES
    words = [w for w in text.replace(".", " ").split() if w not in SCALES]
    return words[-1] if words else ""


def _facts_in(text: str, out: dict) -> None:
    """Добавляет в out цены и проценты текста."""
    from .content import _numbers_in, _shown
    for number, unit in _numbers_in(text, None).items():
        kind = _kind(unit)
        if kind:
            out.setdefault(kind, {}).setdefault(number, _shown(number, unit))
    # _numbers_in хранит одну единицу на число: «$20 и 20%» или «$35 или €35»
    # теряли цену, и её расхождение не сравнивалось. Каждая валюта читается
    # ещё раз отдельно — остальные цены и проценты стёрты из текста.
    from . import content
    prepared = content._cjk_compounds(content._same_signs(text))
    spans = [(m.start(), m.end(), _kind(m.group(1))) for m in content.PREFIX_PRICE.finditer(prepared)]
    spans += [(m.start(), m.end(), _kind(m.group(0)[len(m.group(1)):]))
              for m in content.SUFFIX_PRICE.finditer(prepared)]
    for pattern in (content.PERCENT, content.PERCENT_WORD, content.PERCENT_BEFORE):
        spans += [(m.start(), m.end(), "%") for m in pattern.finditer(prepared)]
    kinds = {kind for _, _, kind in spans if kind}
    if len(kinds) < 2:
        return
    for kind in sorted(kinds - {"%"}):
        chars = list(prepared)
        for start, end, other in spans:
            if other != kind:
                chars[start:end] = " " * (end - start)
        for number, unit in _numbers_in("".join(chars), None).items():
            if _kind(unit) == kind:
                out.setdefault(kind, {}).setdefault(number, _shown(number, unit))


def facts_of(page) -> dict:
    """{вид: {число: как написано}} — цены и проценты страницы, её title и description."""
    out = {}
    # title и description видны в выдаче раньше текста: цена, разошедшаяся
    # только в них, — тоже расхождение.
    for text in (page.text, getattr(page, "title", ""), getattr(page, "description", "")):
        if text:
            _facts_in(text, out)
    # «ريال» на странице `ar-QA` — катарский риал: сравнивается с `QAR` оригинала.
    context = currency_context(page) if set(out) & set(AMBIGUOUS) else {}
    for family, code in context.items():
        if family in out:
            merged = out.pop(family)
            for number, shown in merged.items():
                out.setdefault(code, {}).setdefault(number, shown)
    return out


def _paired(theirs: dict, mine: dict) -> tuple:
    """
    Неуточнённая валюта одной версии («RIYAL») против единственной валюты той
    же семьи в другой (`SAR`): сравнивается с ней. Если валют семьи у другой
    версии несколько или ни одной, пара не сравнивается.
    """
    theirs, mine = dict(theirs), dict(mine)
    for one, other in ((theirs, mine), (mine, theirs)):
        for family, codes in AMBIGUOUS.items():
            if family not in one or family in other:
                continue
            present = [c for c in codes if c in other]
            if len(present) == 1 and present[0] not in one:
                one[present[0]] = one.pop(family)
    return theirs, mine


def _clusters(pages: list) -> list:
    """Связные группы страниц по hreflang языков (в любую сторону), без x-default."""
    from .hreflang import read_alternates
    by_key = {p.key: p for p in pages}
    parent = {k: k for k in by_key}

    def find(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    for page in pages:
        for code, href in read_alternates(page):
            # x-default часто ведёт на общую страницу выбора языка: через неё
            # все кластеры сайта слились бы в один с оригиналом без фактов.
            if (code or "").lower() == "x-default":
                continue
            other = url_key(href) if href else ""
            if other in by_key and other != page.key:
                parent[find(page.key)] = find(other)
    groups = {}
    for key in by_key:
        groups.setdefault(find(key), []).append(by_key[key])
    return [g for g in groups.values() if len(g) > 1]


def _reference(group: list):
    """Оригинал кластера: цель x-default, иначе английская версия, иначе самая богатая фактами."""
    from .hreflang import read_alternates
    keys = {p.key: p for p in group}
    for page in group:
        for code, href in read_alternates(page):
            if (code or "").lower() == "x-default" and url_key(href) in keys:
                return keys[url_key(href)]
    english = [p for p in group if (p.lang or "").lower().split("-")[0] == "en"]
    if english:
        return sorted(english, key=lambda p: p.url)[0]
    return max(group, key=lambda p: (sum(len(v) for v in facts_of(p).values()), p.url))


def _value(number: str) -> float:
    try:
        return float(number)
    except ValueError:
        return 0.0


# Единицы, у которых одна валюта: код ISO (`USD`, `EUR`), доллар с буквой
# страны (`US$`, `S$`) и знаки и слова одной валюты (`€`, `₹`, «евро»).
# Пересчёт «под тем же знаком» возможен только у `$`, `¥`, «долларов» и
# «песо»; у процента и у явной валюты 85% → 42% или €35 → €70 — расхождение.
_EXPLICIT_SIGNS = set("€£₽₹₩₪฿₺₴₸₱₫₦৳円元")
_EXPLICIT_WORDS = {"euro", "euros", "евро", "یورو", "यूरो", "ยูโร", "יורו", "ユーロ",
                   "欧元", "유로", "us$", "s$", "a$", "au$", "c$", "ca$", "hk$", "nz$",
                   "nt$", "r$", "mx$", "col$", "cl$",
                   # Арабское «евро», шекель и рупия с ринггитом: у `Rp` и `RM`
                   # одна валюта, пересчёта под тем же знаком не бывает.
                   "يورو", 'ש"ח', "rp", "rm"}


def _explicit(shown: str) -> bool:
    """Цена записана так, что валюту нельзя прочесть иначе."""
    from .content import CURRENCY_CODES
    codes = {c.lower() for c in CURRENCY_CODES.split("|")}
    tokens = re.sub(r"[\d.,'\s\u202f\u00a0]+", " ", shown or "").lower().split()
    for token in tokens:
        if token in codes or token in _EXPLICIT_WORDS or any(ch in _EXPLICIT_SIGNS for ch in token):
            return True
    return False


def _may_convert(kind: str, added: list, missing: list) -> bool:
    """Может ли разница быть пересчётом: не процент и не явная валюта с обеих сторон."""
    if kind == "%":
        return False
    return not all(_explicit(shown) for shown in added + missing)


def _converted(added: list, missing: list) -> bool:
    """
    Перевод показывает те же цены в другой валюте под тем же знаком:
    все пары «новое/старое» отличаются в одно и то же число раз, и это
    число далеко от единицы. Опечатка (`35` → `53`) или старая цена так
    не выглядят: они меняют одно число и ненамного.
    """
    if not added or len(added) > len(missing):
        return False
    if len(added) < len(missing):
        # Пересчёт, из которого перевод выбросил одну-две цены: остальные
        # всё равно отличаются в одно и то же число раз.
        if len(added) < 2 or len(missing) - len(added) > 2:
            return False
        from itertools import combinations
        return any(_converted(added, list(part)) for part in combinations(missing, len(added)))
    new = sorted(_value(n) for n in added)
    old = sorted(_value(n) for n in missing)
    if not all(new) or not all(old):
        return False
    ratios = [a / b for a, b in zip(new, old)]
    low, high = min(ratios), max(ratios)
    # Одна цена, выросшая или упавшая ровно в десять раз, — лишний или
    # потерянный ноль (`$35` → `$350`), а не курс валюты.
    if len(ratios) == 1 and (abs(low - 10) < 1e-9 or abs(low * 10 - 1) < 1e-9):
        return False
    far = low >= CONVERSION_MIN_RATIO or high <= 1 / CONVERSION_MIN_RATIO
    return far and high / low <= 1 + _CONVERSION_SPREAD


def _dearer_dollar(kind: str, added_shown: list, added: list, missing: list) -> bool:
    """
    Перевод пишет доллары явно (`350 USD`), и сумма выросла. Пересчётом это
    быть не может: доллара под знаком `$` дороже американского не бывает.
    """
    return (kind == "USD" and all(_explicit(shown) for shown in added_shown)
            and sum(_value(n) for n in added) > sum(_value(n) for n in missing))


# Метка цены — непереведённое слово с заглавной буквой (Basic, Pro, iPhone),
# которое стоит перед ценой не дальше трёх слов в той же части фразы.
# Запятая, точка и скобка обрывают поиск: «für $49 Pro, für $29 Basic» —
# метка после цены, и прошлое слово чужое.
_LABEL_WORD = re.compile(r"[^\W\d_][\w\-’']*")
_LABEL_STOP = re.compile(r"[.,;!?()\[\]\n،、。，；！？|\u061b\u061f\u06d4\u0964\u104a\u104b\u1362\u1363]")
_LABEL_REACH = 60
_LABEL_WORDS = 4


def _price_spans(text: str) -> tuple:
    """(подготовленный текст, [(начало, конец, вид, число)]) — цены в порядке появления."""
    from . import content
    prepared = content._cjk_compounds(content._same_signs(text))
    spans = []
    for m in content.PREFIX_PRICE.finditer(prepared):
        factor, _ = content._price_scale_at(prepared, m.end())
        spans.append((m.start(), m.end(), _kind(m.group(1)), content._scaled(m.group(2), factor)))
    for m in content.SUFFIX_PRICE.finditer(prepared):
        factor, _ = content._price_scale_at(prepared, m.end(1))
        spans.append((m.start(), m.end(), _kind(m.group(0)[len(m.group(1)):]),
                      content._scaled(m.group(1), factor)))
    spans.sort()
    # Цена, вложенная в другую («$29» внутри «$29 USD»), — та же цена.
    out = []
    for span in spans:
        if out and span[0] < out[-1][1]:
            continue
        out.append(span)
    return prepared, out


def _labelled(text: str, shared: set, candidates: dict) -> dict:
    """{(вид, метка): {числа}} — цены, перед которыми стоит общая обеим версиям метка (ближайшая)."""
    prepared, spans = _price_spans(text)
    out = {}
    previous = 0
    for start, end, kind, number in spans:
        window = prepared[max(previous, start - _LABEL_REACH):start]
        previous = end
        stops = list(_LABEL_STOP.finditer(window))
        if stops:
            window = window[stops[-1].end():]
        # Метка — ближайшее слово с заглавной буквой. Если оно не общее (имя
        # повторяется или переведено), дальше не ищем: иначе меткой становился
        # заголовок над абзацем.
        words = [w for w in _LABEL_WORD.findall(window)[-_LABEL_WORDS:] if w in candidates]
        if kind and kind != "%" and number and words and words[-1] in shared:
            out.setdefault((kind, words[-1]), set()).add(number)
    return out


def _label_words(text: str) -> dict:
    """{слово: сколько раз} для слов с заглавной буквой, которые не валюта."""
    from .content import _ALL_CODES
    counts = {}
    for word in _LABEL_WORD.findall(text or ""):
        if len(word) < 2 or word == word.lower() or word.lower() in _CURRENCY \
                or word.upper() in _ALL_CODES:
            continue
        counts[word] = counts.get(word, 0) + 1
    return counts


def _swapped(ref, page) -> list:
    """
    Цены, перепутанные между позициями: «Basic $29, Pro $49» в оригинале и
    «Basic $49, Pro $29» в переводе. Набор цен тот же, и сравнение множеств
    этого не видит. Сравниваются только метки, которые одинаково написаны в
    обеих версиях и встречаются в каждой ровно один раз: тогда пара
    «метка → цена» однозначна, а перестановка фраз перевода ей не мешает.
    Перевод должен приписать метке цену, которую оригинал даёт другой метке, —
    иначе это не перестановка, а другое расхождение (или пересчёт).
    """
    ref_text, text = ref.text or "", page.text or ""
    ref_words, words = _label_words(ref_text), _label_words(text)
    shared = {w for w, n in ref_words.items() if n == 1 and words.get(w) == 1}
    if len(shared) < 2:
        return []
    theirs, ours = _labelled(ref_text, shared, ref_words), _labelled(text, shared, words)
    out = []
    for kind in sorted({k for k, _ in theirs} & {k for k, _ in ours}):
        mine = {label: ns for (k, label), ns in ours.items() if k == kind}
        orig = {label: ns for (k, label), ns in theirs.items() if k == kind}
        # Сравнима только чистая перестановка: те же метки, у каждой одна цена,
        # и набор цен тот же. Если перевод поставил метку после цены («für $49
        # Pro»), набор меток расходится, и пары не сравниваются.
        if len(mine) < 2 or set(mine) != set(orig) \
                or any(len(ns) != 1 for ns in list(mine.values()) + list(orig.values())):
            continue
        mine = {label: next(iter(ns)) for label, ns in mine.items()}
        orig = {label: next(iter(ns)) for label, ns in orig.items()}
        if sorted(mine.values()) != sorted(orig.values()):
            continue
        out += [(kind, label, mine[label], orig[label]) for label in sorted(mine)
                if mine[label] != orig[label]]
    return out


def _pair(facts: dict, kind: str, label: str, number: str) -> str:
    """«Basic $49» — метка и цена так, как цена написана на странице."""
    return "{} {}".format(label, (facts.get(kind) or {}).get(number, number))


def drift(pages: list) -> list:
    """
    `fact-drift`: перевод показывает цену или процент, которых нет в оригинале,
    а оригинальных того же вида у него нет. Пропуск одного числа — не находка
    (перевод мог сократить абзац); расхождение — когда вместо одного стоит другое.
    """
    from .publish import indexable
    live = [p for p in pages if indexable(p)]
    issues = []
    for group in _clusters(live):
        ref = _reference(group)
        ref_facts = facts_of(ref)
        if not ref_facts:
            continue
        for page in sorted(group, key=lambda p: p.url):
            if page is ref:
                continue
            ref_pair, mine = _paired(ref_facts, facts_of(page))
            reported = set()
            for kind, theirs in sorted(ref_pair.items()):
                ours = mine.get(kind) or {}
                if not ours or len(theirs) > MAX_FACTS or len(ours) > MAX_FACTS:
                    continue
                # Перевод с заметно большим числом цен — другой текст (пример
                # расчёта, лишний абзац), а не те же цифры: сравнивать нечего.
                if len(ours) > len(theirs) + EXTRA_FACTS:
                    continue
                added = sorted(set(ours) - set(theirs))
                missing = sorted(set(theirs) - set(ours))
                if added and missing and not (
                        _may_convert(kind, [ours[n] for n in added], [theirs[n] for n in missing])
                        and _converted(added, missing)
                        and not _dearer_dollar(kind, [ours[n] for n in added], added, missing)):
                    issues.append(("warning", page.url, "fact-drift", tr(
                        "в переводе {a0}, а в оригинале ({a1}) {a2} — цифра разошлась при "
                        "переводе или осталась старой",
                        a0=", ".join(ours[n] for n in added[:4]), a1=ref.url,
                        a2=", ".join(theirs[n] for n in missing[:4]))))
                    reported.add(kind)
            swaps = [s for s in _swapped(ref, page) if s[0] not in reported]
            if swaps:
                issues.append(("warning", page.url, "fact-drift", tr(
                    "в переводе цены перепутаны между позициями: {a0}, а в оригинале ({a1}) "
                    "{a2}", a0=", ".join(_pair(mine, kind, label, ours) for kind, label, ours, _ in swaps[:4]),
                    a1=ref.url,
                    a2=", ".join(_pair(ref_facts, kind, label, theirs) for kind, label, _, theirs in swaps[:4]))))
    return issues
