# -*- coding: utf-8 -*-
"""
Даты по хиджре против григорианских дат датасета. / Hijri dates against the dataset.

Арабская страница пишет «آخر موعد 15 رمضان 1447 هـ», а строка датасета —
`deadline: 2026-03-05`. До 2.4 такая дата не сверялась вовсе: числа хиджры
выпадали из фактов (это дата, а не «15 рамаданов»), и неверный день проходил.

Пересчёт — табличный исламский календарь по «кувейтскому алгоритму»
(гражданская эпоха 16 июля 622 г. по юлианскому календарю, високосные годы
2, 5, 7, 10, 13, 16, 18, 21, 24, 26 и 29 в тридцатилетнем цикле) — только
стандартная библиотека. Реальное начало месяца зависит от наблюдения луны и
календаря страны (Умм аль-Кура, Египет, Турция), поэтому дата хиджры совпадает
с григорианской с допуском `TOLERANCE_DAYS` = ±1 день. Расхождение больше
допуска — находка. Если пересчёт неуверенный — месяц назван неоднозначно
(«ربيع» без «الأول/الآخر»), день не существует в табличном месяце, год вне
1300–1600 хиджры, — дата не сверяется вовсе: лучше промолчать, чем выдумать
расхождение.
"""

from __future__ import annotations

import re
from datetime import date

from .core import _ARABIC_ALEF

__all__ = ["to_gregorian", "dates_in", "TOLERANCE_DAYS"]

# Допуск на наблюдение луны: начало месяца в стране может отличаться от
# табличного на день в любую сторону.
TOLERANCE_DAYS = 1

# Годы хиджры, которые пересчитываются уверенно: 1300 — 1882 г., 1600 — 2174 г.
_YEARS = (1300, 1600)

# Месяцы по ключу сравнения (алиф без хамзы, ة→ه, ى→ي). «ذو/ذي» и
# «ربيع/جمادى» без уточнения — неоднозначны и в словарь не входят.
_MONTHS = {
    "محرم": 1, "صفر": 2,
    "ربيع الاول": 3, "ربيع اول": 3,
    "ربيع الاخر": 4, "ربيع الثاني": 4, "ربيع ثاني": 4, "ربيع اخر": 4,
    "جمادي الاولي": 5, "جمادي الاول": 5, "جمادي اولي": 5,
    "جمادي الاخره": 6, "جمادي الثانيه": 6, "جمادي الاخر": 6, "جمادي الثاني": 6,
    "جمادي اخره": 6,
    "رجب": 7, "شعبان": 8, "رمضان": 9, "شوال": 10,
    "ذو القعده": 11, "ذي القعده": 11, "ذو الحجه": 12, "ذي الحجه": 12,
}
_MONTH_NAME = "|".join(m.replace(" ", r"\s+") for m in sorted(_MONTHS, key=len, reverse=True))
# Отметка хиджры после года: «هـ», «ه», «هجري», «هجرية», «AH».
_MARK = r"(?:\s*(?:هـ|ه(?![^\W\d_])|هجري(?:ه)?|AH\b))"
# «15 رمضان 1447 هـ», «١٥ رمضان ١٤٤٧»: день, месяц словом, год; отметка не обязательна.
_NAMED = re.compile(r"(?<![\d.,/])(\d{1,2})\s+(?:من\s+)?(" + _MONTH_NAME + r")\s+(?:عام\s+|سنه\s+)?(\d{4})"
                    + _MARK + "?", re.U)
# «15/9/1447 هـ», «1447/09/15 هـ», «15-9-1447هـ»: только с отметкой хиджры.
_NUMERIC = re.compile(r"(?<![\d.,/\-])(\d{1,4})([/\-.])(\d{1,2})\2(\d{1,4})" + _MARK, re.U)


_ARABIC = re.compile("[؀-ۿ]")


def _leap(year: int) -> bool:
    return (14 + 11 * year) % 30 < 11


def month_length(year: int, month: int) -> int:
    """Дней в табличном месяце: нечётные — 30, чётные — 29, зу-ль-хиджа високосного — 30."""
    if month == 12 and _leap(year):
        return 30
    return 30 if month % 2 else 29


def to_gregorian(year: int, month: int, day: int):
    """
    Григорианская дата по табличному календарю (кувейтский алгоритм) или None,
    если дата вне уверенного диапазона или такого дня в табличном месяце нет.
    """
    if not (_YEARS[0] <= year <= _YEARS[1] and 1 <= month <= 12
            and 1 <= day <= month_length(year, month)):
        return None
    # Юлианский день: эпоха 1 мухаррама 1 г. х. = JDN 1948440.
    jdn = (day + (295 * (month - 1) + 9) // 10 + (year - 1) * 354
           + (3 + 11 * year) // 30 + 1948439)
    # Порядковый номер proleptic-григорианского дня: 1 января 1 г. = JDN 1721426.
    return date.fromordinal(jdn - 1721425)


def dates_in(text: str) -> list:
    """
    [(начало, конец, как написано, date)] — уверенно пересчитанные даты хиджры
    в тексте. `text` — с западными цифрами (`content._same_signs`).
    """
    if not _ARABIC.search(text or "") and "AH" not in (text or ""):
        return []
    # Буквы складываются один к одному (ة→ه, أ→ا): позиции те же, что в text.
    source = (text or "").translate(_ARABIC_ALEF)
    out = []
    taken = []
    for m in _NAMED.finditer(source):
        when = to_gregorian(int(m.group(3)), _MONTHS[" ".join(m.group(2).split())], int(m.group(1)))
        if when:
            out.append((m.start(), m.end(), text[m.start():m.end()].strip(), when))
            taken.append((m.start(), m.end()))
    for m in _NUMERIC.finditer(source):
        if any(s < m.end() and m.start() < e for s, e in taken):
            continue
        first, month, last = int(m.group(1)), int(m.group(3)), int(m.group(4))
        if len(m.group(1)) == 4 and len(m.group(4)) <= 2:
            year, day = first, last
        elif len(m.group(4)) == 4 and len(m.group(1)) <= 2:
            year, day = last, first
        else:
            continue
        when = to_gregorian(year, month, day)
        if when:
            out.append((m.start(), m.end(), text[m.start():m.end()].strip(), when))
    return sorted(out)

