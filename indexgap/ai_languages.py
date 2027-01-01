# -*- coding: utf-8 -*-
"""
Языки сайта против языков ИИ-ответов Google.

AI Overviews и AI Mode отвечают не на всех языках: на каком-то языке ответа
ИИ в выдаче Google нет вовсе, и бороться за цитирование там не за что. Блок
`doctor` называет языки страниц сайта и для каждого — подтверждён ли он в
списках Google (`indexgap/data/google_ai.json`, с датой и источником).

С 2.1 языки и страны переписаны со страниц справки Google целиком (раздел
«availability» у AI Overviews и у AI Mode, дата чтения — в данных). Google
меняет эти списки без объявлений, поэтому находка одна, уровня info, и
говорит «на дату данных языка в справке не было — пакет не может
подтвердить», а не «Google этот язык не обслуживает». Позиций и цитирований
она не обещает.

Страны (`markets` из indexgap.json) находкой не становятся: блок doctor
только называет рынки проекта, где ни AI Overviews, ни AI Mode в справке нет.
"""

from __future__ import annotations

from collections import Counter

from . import langid, refdata
from .i18n import tr

DATA_FILE = "google_ai.json"
FEATURES = ("ai_overviews", "ai_mode")


def data() -> dict:
    return refdata.load(DATA_FILE)


def page_language(page) -> str:
    """Язык страницы: объявленный `lang`, без него — по тексту; пусто, если не понять."""
    declared = langid.canonical(getattr(page, "lang", "") or "")
    if declared:
        return declared
    return langid.identify(" ".join(list(getattr(page, "paragraphs", None) or [])[:30]))[0]


def since(feature: str, lang: str) -> str:
    """С какого месяца язык подтверждён для функции (`2025-10`); пусто — не подтверждён."""
    table = data()["features"][feature]["languages"]
    lang = langid.canonical(lang)
    # Норвежский в списках Google — «Norwegian»; пакет зовёт его nb.
    for code in (lang, {"nb": "no", "nn": "no"}.get(lang, "")):
        if code and code in table:
            return str(table[code])
    return ""


def available_in(feature: str, country: str) -> bool:
    """Есть ли функция в стране по справке Google (код ISO 3166-1, `us` = `US`)."""
    table = data()["features"][feature].get("countries") or ()
    return str(country or "").strip().upper() in table


def coverage(pages: list, markets: list = None) -> dict:
    """
    Блок для doctor: языки страниц (по числу страниц) и для каждого — с какого
    месяца AI Overviews и AI Mode подтверждены на нём. Плюс находки
    `google-ai-language-unconfirmed` по языкам, где не подтверждено ни то, ни другое.

    `markets` — коды стран проекта (`markets` из indexgap.json): для каждой —
    есть ли там AI Overviews и AI Mode по справке Google.
    """
    counts = Counter(page_language(p) for p in pages)
    unknown = counts.pop("", 0)
    names = langid.names()
    rows = []
    for lang, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        row = {"lang": lang, "name": names.get(lang, lang), "pages": n}
        for feature in FEATURES:
            row[feature] = since(feature, lang) or None
        rows.append(row)
    market_rows = [{"market": code, **{f: available_in(f, code) for f in FEATURES}}
                   for code in (markets or ())]
    d = data()
    issues = []
    for row in rows:
        if any(row[f] for f in FEATURES):
            continue
        issues.append(("info", "", "google-ai-language-unconfirmed", tr(
            "страниц на «{a0}»: {a1}. Этого языка нет в списках AI Overviews и AI Mode "
            "в справке Google (данные от {a2}), и пакет не может подтвердить, что ИИ-ответы "
            "Google на нём есть — проверь справку, прежде чем вкладываться в ИИ-ответы на нём",
            a0=row["lang"], a1=row["pages"], a2=d["date"])))
    return {"date": d["date"], "verified": d.get("verified", ""),
            "source": d["source"], "languages": rows, "unknown_pages": unknown,
            "markets": market_rows,
            "claimed": {f: refdata.text(d["features"][f]["claimed"]) for f in FEATURES},
            "issues": issues}


def print_block(result: dict) -> None:
    """Печать блока doctor. Без языков и рынков ничего не печатается."""
    if not result or not (result.get("languages") or result.get("markets")):
        return
    print(tr("\nЯзыки сайта и ИИ-ответы Google (данные от {a0}):", a0=result["date"]))
    for row in result["languages"][:12]:
        marks = []
        for feature, title in (("ai_overviews", "AI Overviews"), ("ai_mode", "AI Mode")):
            when = row[feature]
            if when == "help":
                # Язык виден в справке Google, месяц запуска неизвестен.
                marks.append(tr("{a0}: есть в справке", a0=title))
            elif when:
                marks.append(tr("{a0}: с {a1}", a0=title, a1=when))
            else:
                marks.append(tr("{a0}: не подтверждено", a0=title))
        flag = " " if row["ai_overviews"] or row["ai_mode"] else "?"
        print(f"{flag} {row['lang']:<5} {row['pages']:>6}  " + "; ".join(marks))
    if len(result["languages"]) > 12:
        print(tr("  … и ещё языков: {a0}", a0=len(result["languages"]) - 12))
    if result.get("unknown_pages"):
        print(tr("  страниц, чей язык не понять (нет lang, текста мало): {a0}",
                 a0=result["unknown_pages"]))
    if any(row["ai_overviews"] or row["ai_mode"] for row in result["languages"]):
        # Исключение сайта из ответов ИИ хранится в Search Console: ни на
        # страницах, ни в robots.txt его не видно, и doctor может только напомнить.
        from .google_ai import CONTROL_URL
        print(tr("  показ сайта в этих ответах включается и выключается в Search Console, по "
                 "страницам этого не видно — проверь: {a0}\n"
                 "  запрет Google-Extended в robots.txt на AI Overviews и AI Mode не влияет",
                 a0=CONTROL_URL))
    missing = [row["market"] for row in result.get("markets") or ()
               if not any(row[f] for f in FEATURES)]
    if missing:
        # Рынок без ИИ-ответов Google — не ошибка сайта, а факт о рынке.
        print(tr("  рынки проекта, где нет ни AI Overviews, ни AI Mode по справке Google: {a0}",
                 a0=", ".join(missing)))
    print("  " + refdata.text(data()["note"]))
