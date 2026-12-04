# -*- coding: utf-8 -*-
"""
Языки сайта против языков ИИ-ответов Google.

AI Overviews и AI Mode отвечают не на всех языках: на каком-то языке ответа
ИИ в выдаче Google нет вовсе, и бороться за цитирование там не за что. Блок
`doctor` называет языки страниц сайта и для каждого — подтверждён ли он в
списках Google (`indexgap/data/google_ai.json`, с датой и источником).

Списки неполны, и это сказано в самих данных: Google называет «почти 100
языков» AI Mode и «больше 40» AI Overviews, а в файле — только языки, которые
он назвал в объявлениях. Поэтому находка одна, уровня info, и говорит «пакет
не может подтвердить», а не «Google этот язык не обслуживает». Позиций и
цитирований она не обещает.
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


def coverage(pages: list) -> dict:
    """
    Блок для doctor: языки страниц (по числу страниц) и для каждого — с какого
    месяца AI Overviews и AI Mode подтверждены на нём. Плюс находки
    `google-ai-language-unconfirmed` по языкам, где не подтверждено ни то, ни другое.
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
    d = data()
    issues = []
    for row in rows:
        if any(row[f] for f in FEATURES):
            continue
        issues.append(("info", "", "google-ai-language-unconfirmed", tr(
            "страниц на «{a0}»: {a1}. Пакет не может подтвердить, что AI Overviews или "
            "AI Mode отвечают на этом языке (данные от {a2}, списки Google в них неполные) — "
            "проверь справку Google, прежде чем вкладываться в ИИ-ответы на нём",
            a0=row["lang"], a1=row["pages"], a2=d["date"])))
    return {"date": d["date"], "verified": d.get("verified", ""),
            "source": d["source"], "languages": rows, "unknown_pages": unknown,
            "claimed": {f: refdata.text(d["features"][f]["claimed"]) for f in FEATURES},
            "issues": issues}


def print_block(result: dict) -> None:
    """Печать блока doctor. Без языков ничего не печатается."""
    if not result or not result.get("languages"):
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
    print("  " + refdata.text(data()["note"]))
