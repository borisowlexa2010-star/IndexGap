# -*- coding: utf-8 -*-
"""
Многоязычные сайты: hreflang, кластеры языковых версий, x-default, региональные пары.

Собрано из:
- test_125_multilingual.py — 1.25: многоязычные случаи, где отчёт молчал или ошибался.
- test_127_hreflangdup.py — 1.27: hreflang и дубли.
- test_129_g05.py — 1.29 (g05): fact-drift между языковыми версиями и кластеры hreflang.
- test_129_g06.py — 1.29 (g06): hreflang рядом с canonical, noindex, редиректами и запаркованными
- test_multilingual.py — Многоязычность и гео.
- test_review_hreflang.py — Языки и hreflang: находки ревью десяти агентов перед публичным запуском.
"""

import io
import json
import os
import random
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода
from helpers import write_index as write

from indexgap import (
    aeo, core, facts, settings, signals, cli, hreflang, doctor, langid, checks, content,
)


# ============================================================================
# test_125_multilingual.py
#
# 1.25: многоязычные случаи, где отчёт молчал или ошибался.
#
# * `fact-drift`: процент и цена в явной валюте не «пересчитываются» — 85% →
#   42% и €35 → €70 больше не принимаются за смену валюты;
# * x-default на общую страницу выбора языка не склеивает все кластеры сайта;
# * `&rlm;` рядом с числом, турецкое «%85» и «35 TL» — тоже факты;
# * японский текст под lang="zh" и китайский под lang="ja"/"ko";
# * один `<code>` на странице прозы не выключает проверку языка текста;
# * ширина тайского заголовка — не ширина иероглифов;
# * греческий `;` и тайские вопросительные слова — вопросы.
# ============================================================================


SITE = "https://demo.example"
LANGS = ("en", "de", "fr")
FILLER = {
    "en": "Applicants prepare the passport, a recent photo and the hotel booking. "
          "The form is filled in online and the answer is sent by email.",
    "de": "Antragsteller bereiten den Reisepass, ein aktuelles Foto und die Buchung "
          "des Hotels vor. Das Formular wird online ausgefüllt.",
    "fr": "Les demandeurs préparent le passeport, une photo récente et la réservation "
          "de l'hôtel. Le formulaire est rempli en ligne.",
}
FACT = {
    "en": "The visa fee is {price} and about {pct} of applications are approved.",
    "de": "Die Visagebühr beträgt {price} und etwa {pct} der Anträge werden genehmigt.",
    "fr": "Les frais de visa sont de {price} et environ {pct} des demandes sont approuvées.",
}


class Site(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="indexgap-125-")
        self.addCleanup(shutil.rmtree, self.root, True)

    def write(self, rel, text):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def city(self, city, overrides=None, xdefault=None, langs=LANGS):
        overrides = overrides or {}
        for lang in langs:
            price, pct = overrides.get(lang, ("$35", "85%"))
            alts = "".join(f'<link rel="alternate" hreflang="{code}" '
                           f'href="{SITE}/{code}/visa/{city}/">' for code in langs)
            target = xdefault or f"{SITE}/en/visa/{city}/"
            alts += f'<link rel="alternate" hreflang="x-default" href="{target}">'
            body = FACT[lang].format(price=price, pct=pct) + " " + FILLER[lang]
            self.write(f"{lang}/visa/{city}/index.html",
                       f'<!doctype html><html lang="{lang}"><head><title>Visa {city} {lang}'
                       f'</title><link rel="canonical" href="{SITE}/{lang}/visa/{city}/">'
                       f"{alts}</head><body><main><h1>Visa {city}</h1><p>{body}</p>"
                       "</main></body></html>")

    def drift(self):
        pages, _ = core.load_pages(self.root, SITE)
        return sorted(i[1].replace(SITE, "") for i in facts.drift(pages))


class TestDriftNotConversion(Site):
    def test_percent_and_explicit_currency_are_never_conversions(self):
        self.city("paris", {"de": ("$35", "42%")})
        self.city("rome", {"de": ("$35", "8.5%")})
        self.city("lisbon", {"de": ("€70", "85%"), "en": ("€35", "85%"),
                             "fr": ("€35", "85%")})
        self.city("vienna", {"de": ("350 USD", "85%"), "en": ("35 USD", "85%"),
                             "fr": ("35 USD", "85%")})
        self.assertEqual(self.drift(), ["/de/visa/lisbon/", "/de/visa/paris/",
                                        "/de/visa/rome/", "/de/visa/vienna/"])

    def test_bare_dollar_conversion_is_still_localisation(self):
        # «$700» под тем же знаком — пересчёт в песо, а не расхождение.
        self.city("madrid", {"de": ("$700", "85%")})
        self.assertEqual(self.drift(), [])


class TestXDefaultSelector(Site):
    def test_shared_language_selector_does_not_merge_clusters(self):
        self.write("index.html", '<!doctype html><html lang="en"><head><title>Choose a '
                   'language</title></head><body><main><h1>Language</h1><p><a href="/en/">'
                   "English</a></p></main></body></html>")
        self.city("paris", {"de": ("$53", "85%")}, xdefault=SITE + "/")
        self.city("rome", {"fr": ("$35", "58%")}, xdefault=SITE + "/")
        self.city("madrid", xdefault=SITE + "/")
        self.assertEqual(self.drift(), ["/de/visa/paris/", "/fr/visa/rome/"])


class TestNumbersInEveryScript(unittest.TestCase):
    def facts(self, text):
        class Page:
            pass
        page = Page()
        page.text = text
        return facts.facts_of(page)

    def test_bidi_marks_next_to_numbers(self):
        self.assertEqual(self.facts("الإيجار ‏1,450‏ دولارا"),
                         {"USD": {"1450": "1450 دولارا"}})
        self.assertEqual(set(self.facts("الرسوم 35 ‏دولارا")), {"USD"})
        self.assertEqual(set(self.facts("53‏ דולר")), {"USD"})

    def test_turkish_percent_before_number_and_lira(self):
        self.assertEqual(self.facts("başvuruların yaklaşık %85'i onaylanır"),
                         {"%": {"85": "85 %"}})
        self.assertEqual(self.facts("ücret 35 TL"), {"TRY": {"35": "35 TL"}})

    def test_percent_encoded_urls_are_not_percents(self):
        self.assertEqual(self.facts("see example.com/a%20b and ?q=%20x"), {})


ZH = "这个页面介绍如何在项目中使用组件，以及常见问题的解决方法。我们会一步一步说明配置过程。" * 6
JA = "このページでは、プロジェクトでコンポーネントを使う方法と、よくある質問を説明します。" * 6
KO = "이 글에서는 프로젝트에서 컴포넌트를 사용하는 방법과 자주 묻는 질문을 설명합니다. " * 6
EN = ("This page explains how to apply for the visa, which documents are needed and "
      "how long the review takes for most travellers who apply online. ") * 4
DE = ("Diese Seite erklärt, wie man das Visum beantragt, welche Unterlagen man braucht "
      "und wie lange die Prüfung für die meisten Reisenden dauert. ") * 4


class TestLanguageOfText(Site):
    def found(self, lang, text, extra=""):
        self.write("index.html", f'<!doctype html><html lang="{lang}"><head><title>Page'
                   f"</title></head><body><main><h1>Title</h1><p>{text}</p>{extra}</main>"
                   "</body></html>")
        pages, _ = core.load_pages(self.root, SITE)
        return [i[2] for i in signals.lang_script(pages)]

    def test_cjk_swaps(self):
        self.assertEqual(self.found("zh", JA), ["lang-script-mismatch"])
        self.assertEqual(self.found("ja", ZH), ["lang-script-mismatch"])
        self.assertEqual(self.found("ko", ZH), ["lang-script-mismatch"])

    def test_correct_cjk_pages_are_silent(self):
        self.assertEqual(self.found("zh", ZH), [])
        self.assertEqual(self.found("ja", JA), [])
        self.assertEqual(self.found("ko", KO), [])

    def test_one_inline_code_does_not_hide_untranslated_body(self):
        code = "<p>Form <code>B14</code></p>"
        self.assertEqual(self.found("de", EN, code), ["lang-text-mismatch"])
        self.assertEqual(self.found("ru", EN, code), ["lang-script-mismatch"])
        self.assertEqual(self.found("de", DE, code), [])

    def test_docs_page_with_much_code_stays_silent(self):
        code = "<pre><code>" + "const value = await fetchComponentList(options);\n" * 40
        code += "</code></pre>"
        self.assertEqual(self.found("de", EN, code), [])
        self.assertEqual(self.found("ru", EN, code), [])


class TestWidthAndQuestions(unittest.TestCase):
    def test_thai_is_not_double_width(self):
        title = "ค่าธรรมเนียมวีซ่าสำหรับนักท่องเที่ยวในกรุงเทพ"
        self.assertEqual(settings.display_width(title), 35)
        self.assertEqual(settings.display_width("泰国 Form"), 9)
        self.assertEqual(settings.display_width("ビザ"), 4)

    def test_greek_and_thai_questions(self):
        for heading in ("Πόσο κοστίζει η βίζα;", "Ποια έγγραφα χρειάζονται;",
                        "ค่าวีซ่าเท่าไหร่", "ต้องใช้เอกสารอะไรบ้าง", "ใช้เวลาพิจารณานานแค่ไหน"):
            self.assertTrue(aeo.QUESTION.search(heading), heading)
        for heading in ("Τέλη βίζας", "ค่าธรรมเนียมวีซ่า", "Fees; overview"):
            self.assertFalse(aeo.QUESTION.search(heading), heading)


# ============================================================================
# test_127_hreflangdup.py
#
# 1.27: hreflang и дубли.
#
# * Явный порт по умолчанию (`:443`) и punycode того же хоста — точный адрес,
#   а не «другой».
# * Шаблон, который пишет http:// во всех альтернативах при https-canonical,
#   виден одной находкой.
# * hreflang после первого тега тела — в <body>, даже если самого <body> нет.
# * Региональные версии, связанные hreflang, не попадают в duplicate-risk.
# ============================================================================


def run_check(folder, *extra, site=SITE):
    out = os.path.join(folder, "r.json")
    with mock.patch.object(sys, "stdout", io.StringIO()):
        cli.main(["check", folder, "--site", site, "--out", out, *extra])
    with open(out, encoding="utf-8") as fh:
        return json.load(fh)


def doc(lang, head="", body="", words="text"):
    return (f'<!doctype html><html lang="{lang}"><head><title>{lang} page</title>{head}'
            f'</head><body><h1>{lang}</h1><p>{words}</p>{body}</body></html>')


def links(en, de):
    return (f'<link rel="alternate" hreflang="en" href="{en}">'
            f'<link rel="alternate" hreflang="de" href="{de}">')


class HreflangAddress(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-127h-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def build(self, host, variant=None, canonical=None):
        for city in ("a", "b", "c"):
            for lang in ("en", "de"):
                en = host + f"/en/{city}/"
                if lang == "de" and city == "a" and variant:
                    en = variant
                head = links(en, host + f"/de/{city}/")
                if canonical:
                    head += f'<link rel="canonical" href="{canonical}/{lang}/{city}/">'
                write(self.dir, f"{lang}/{city}", doc(lang, head))

    def found(self, site=SITE):
        report = run_check(self.dir, "--no-content", site=site)
        return [i for i in report["issues"] if i["code"].startswith("hreflang")]

    def test_default_port_is_the_same_address(self):
        self.build(SITE, variant="https://demo.example:443/en/a/")
        self.assertFalse([i for i in self.found() if i["code"] == "hreflang-no-return"])

    def test_punycode_is_the_same_host(self):
        self.build("https://пример.рф", variant="https://xn--e1afmkfd.xn--p1ai/en/a/")
        self.assertFalse([i for i in self.found("https://пример.рф")
                          if i["code"] == "hreflang-no-return"])

    def test_http_return_link_is_still_reported(self):
        self.build(SITE, variant="http://demo.example/en/a/")
        returns = [i for i in self.found() if i["code"] == "hreflang-no-return"]
        self.assertEqual([i["url"] for i in returns], [SITE + "/en/a/"])

    def test_http_in_every_alternate_against_https_canonical(self):
        self.build("http://demo.example", canonical=SITE)
        returns = [i for i in self.found() if i["code"] == "hreflang-no-return"]
        self.assertEqual([(i["level"], i["url"]) for i in returns], [("critical", "")])
        self.assertIn("http://demo.example", returns[0]["message"])
        self.assertIn(SITE, returns[0]["message"])

    def test_matching_canonical_is_quiet(self):
        self.build(SITE, canonical=SITE)
        self.assertFalse([i for i in self.found() if i["code"] == "hreflang-no-return"])

    def test_relative_canonical_says_nothing_about_the_site(self):
        """Относительный canonical достроен от --site: неверный --site не находка."""
        for city in ("a", "b", "c"):
            for lang in ("en", "de"):
                head = links(SITE + f"/en/{city}/", SITE + f"/de/{city}/")
                head += f'<link rel="canonical" href="/{lang}/{city}/">'
                write(self.dir, f"{lang}/{city}", doc(lang, head))
        self.assertFalse([i for i in self.found("http://demo.example")
                          if i["code"] == "hreflang-no-return"])

    def test_alternates_on_other_domains_are_not_a_wrong_template(self):
        """Ссылки на соседние сайты — не другое написание своего адреса."""
        for city in ("a", "b", "c"):
            head = "".join(f'<link rel="alternate" hreflang="{c}" href="https://demo.{c}/{city}/">'
                           for c in ("de", "fr", "it"))
            head += f'<link rel="alternate" hreflang="en" href="{SITE}/{city}/">'
            head += f'<link rel="canonical" href="{SITE}/{city}/">'
            write(self.dir, city, doc("en", head))
        self.assertFalse([i for i in self.found() if i["level"] == "critical"])


class HreflangWithoutBodyTag(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-127b-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def test_links_after_content_are_in_body(self):
        for city in ("a", "b"):
            alt = links(SITE + f"/en/{city}/", SITE + f"/de/{city}/")
            write(self.dir, f"en/{city}", doc("en", alt))
            if city == "a":
                html = (f'<!doctype html><html lang="de"><meta charset="utf-8">'
                        f'<title>de page</title><main><nav>{alt}</nav>'
                        f'<h1>de</h1><p>text</p></main></html>')
            else:
                html = doc("de", alt)
            write(self.dir, f"de/{city}", html)
        report = run_check(self.dir, "--no-content")
        found = [i for i in report["issues"] if i["code"].startswith("hreflang")]
        self.assertEqual([i["url"] for i in found if i["code"] == "hreflang-in-body"],
                         [SITE + "/de/a/"])
        self.assertIn(SITE + "/en/a/", [i["url"] for i in found if i["code"] == "hreflang-no-return"])

    def test_head_without_tags_still_counts(self):
        """Опущенные <head> и <body>: ссылки до первого тега тела — в head."""
        alt = links(SITE + "/en/a/", SITE + "/de/a/")
        html = f'<!doctype html><html><meta charset="utf-8"><title>t</title>{alt}<h1>x</h1></html>'
        self.assertEqual(len(hreflang.read_alternates(SimpleNamespace(raw=html))), 2)
        noscript = (f'<html><head><noscript><img src="x.gif"></noscript>{alt}</head>'
                    f'<body><h1>x</h1></body></html>')
        self.assertEqual(len(hreflang.read_alternates(SimpleNamespace(raw=noscript))), 2)
        late = f'<html><title>t</title><div>x</div>{alt}</html>'
        self.assertEqual(hreflang.read_alternates(SimpleNamespace(raw=late)), [])


class RegionalNotDuplicateRisk(unittest.TestCase):
    def test_regional_versions_are_not_a_risk(self):
        folder = tempfile.mkdtemp(prefix="indexgap-127r-")
        self.addCleanup(shutil.rmtree, folder, True)
        vocab = [f"w{i}" for i in range(5000)]
        r = random.Random(7)
        shared = " ".join(r.choice(vocab) for _ in range(400))
        regions = ["en-us", "en-gb", "en-au", "en-ca", "en-ie", "en-nz"]
        alts = "".join(f'<link rel="alternate" hreflang="{g}" href="{SITE}/{g}/rent/berlin/">'
                       for g in regions)
        meta = '<meta charset="utf-8"><meta name="viewport" content="width=device-width">'
        for i, g in enumerate(regions):
            pick = random.Random(i)
            own = " ".join(pick.choice(vocab) for _ in range(60))
            write(folder, f"{g}/rent/berlin",
                  f'<!doctype html><html lang="{g}"><head>{meta}'
                  f'<title>Renting in Berlin guide for {g}</title>'
                  f'<meta name="description" content="Renting a flat in Berlin: what it costs '
                  f'and how it works, for readers in {g}.">{alts}</head><body><main>'
                  f'<h1>Renting in Berlin</h1><p>{shared}</p><p>{own}</p>'
                  f'<a href="/">Home</a></main></body></html>')
        home = " ".join(r.choice(vocab) for _ in range(300))
        write(folder, "", f'<!doctype html><html lang="en"><head>{meta}<title>Home of the rent '
              'guide demo</title><meta name="description" content="Home of a demo rental guide '
              f'with links to every regional page in it."></head><body><main><h1>Home</h1><p>{home}</p>'
              + "".join(f'<a href="/{g}/rent/berlin/">{g}</a> ' for g in regions)
              + '</main></body></html>')
        report = run_check(folder)
        codes = [i["code"] for i in report["issues"]]
        # Пары есть, и они региональные: сказано заметкой, а в «похожие пары»
        # они не идут (1.29) — заметка называет их не дублями.
        self.assertTrue(any("не попали в дубли" in n for n in report["notes"]), report["notes"])
        self.assertEqual(report["duplicates"], [])
        self.assertNotIn("duplicate-risk", codes)
        self.assertNotIn("near-duplicate", codes)


# ============================================================================
# test_129_g05.py
#
# 1.29 (g05): fact-drift между языковыми версиями и кластеры hreflang.
# ============================================================================


SITE_G05 = "https://example.com"


class SiteG05(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-g05-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def write(self, rel, html):
        path = os.path.join(self.dir, rel, "index.html")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(html)

    def pages(self):
        return core.load_pages(self.dir, SITE_G05)[0]


def link(code, href):
    return f'<link rel="alternate" hreflang="{code}" href="{href}">'


class Drift(SiteG05):
    def page(self, lang, body, langs=("en", "de"), title="", description=""):
        alts = "".join(link(l, f"{SITE_G05}/{l}/fee/") for l in langs)
        alts += link("x-default", f"{SITE_G05}/en/fee/")
        meta = f'<meta name="description" content="{description}">' if description else ""
        self.write(f"{lang}/fee", f'<html lang="{lang}"><head><title>{title or "Fee " + lang}'
                                  f"</title>{meta}{alts}</head><body><main><p>{body}</p>"
                                  "</main></body></html>")

    def drift(self):
        return {i[1]: i[3] for i in facts.drift(self.pages())}


class TestFactDrift(Drift):
    def test_a_price_sharing_its_number_with_a_percent(self):
        self.page("en", "The fee is $20 and 20% of applicants get a refund.")
        self.page("de", "Die Gebühr beträgt $27 und 20% erhalten eine Erstattung.")
        self.assertEqual(list(self.drift()), [f"{SITE_G05}/de/fee/"])

    def test_two_currencies_with_the_same_number(self):
        self.page("en", "The fee is $35 or €35 at the counter.")
        self.page("de", "Die Gebühr beträgt $35 oder €53 am Schalter.")
        self.assertIn("€53", self.drift()[f"{SITE_G05}/de/fee/"])

    def test_the_same_price_and_percent_is_quiet(self):
        self.page("en", "The fee is $20 and 20% of applicants get a refund.")
        self.page("de", "Die Gebühr beträgt $20 und 20% erhalten eine Erstattung.")
        self.assertEqual(self.drift(), {})

    def test_more_spellings_of_dollar(self):
        for text in ("Die Gebühr beträgt 53 US-Dollar.", "Opłata wynosi 53 dolarów.",
                     "Ücret 53 ABD doları.", "料金は53米ドルです。", "费用为53美金"):
            with self.subTest(text):
                page = type("P", (), {"text": text})()
                got = facts.facts_of(page)
                self.assertEqual(list(got), ["USD"])
                self.assertEqual(list(got["USD"]), ["53"])

    def test_iso_codes_are_compared(self):
        self.page("en", "The visa fee is SEK 500 for adults.")
        self.page("de", "Die Visagebühr beträgt SEK 900 für Erwachsene.")
        self.assertEqual(list(self.drift()), [f"{SITE_G05}/de/fee/"])

    def test_a_price_in_the_title_and_description(self):
        self.page("en", "Read about the fee.", title="Visa fee $35 for adults",
                  description="The visa fee is $35 for adults")
        self.page("de", "Lies über die Gebühr.", title="Visumgebühr 53 $ für Erwachsene",
                  description="Die Visumgebühr beträgt 53 $")
        self.assertEqual(list(self.drift()), [f"{SITE_G05}/de/fee/"])

    def test_one_extra_zero_is_a_typo_not_a_conversion(self):
        self.page("en", "The fee is $35 for adults.")
        self.page("de", "Die Gebühr beträgt $350 für Erwachsene.")
        self.assertEqual(list(self.drift()), [f"{SITE_G05}/de/fee/"])

    def test_an_explicit_dollar_that_grew_is_not_a_conversion(self):
        self.page("en", "The fee is $35 for adults.")
        self.page("de", "Die Gebühr beträgt 350 USD für Erwachsene.")
        self.assertEqual(list(self.drift()), [f"{SITE_G05}/de/fee/"])

    def test_explicit_dollars_that_shrank_can_be_a_conversion(self):
        self.page("en", "La tarifa es $700 y la exprés $1200.")
        self.page("de", "Die Gebühr beträgt USD 35, express USD 60.")
        self.assertEqual(self.drift(), {})

    def test_a_conversion_that_dropped_one_price(self):
        self.page("en", "The fee is $35, express $60 and urgent $100.", langs=("en", "es"))
        self.page("es", "La tarifa es $700 y la exprés $1200.", langs=("en", "es"))
        self.assertEqual(self.drift(), {})


class Hreflang(SiteG05):
    TEXT = "Some unique text for the page about a city and its streets."

    def page(self, rel, lang, links, text=TEXT):
        self.write(rel, f'<html lang="{lang}"><head><title>{rel} title here</title>'
                        f'<link rel="canonical" href="{SITE_G05}/{rel}/">{links}</head>'
                        f"<body><h1>{rel}</h1><p>{text} {rel}</p></body></html>")

    def codes(self, pages=None):
        return [(i[2], i[1]) for i in hreflang.check(pages or self.pages())["issues"]
                if i[2].startswith("hreflang")]


class TestClusters(Hreflang):
    def test_one_code_for_two_addresses(self):
        for slug in ("a", "b"):
            both = "".join(link(l, f"{SITE_G05}/{l}/{s}/") for l in ("en", "de") for s in ("a", "b"))
            self.page(f"en/{slug}", "en", both)
            self.page(f"de/{slug}", "de", both)
        found = self.codes()
        self.assertIn(("hreflang-conflict", f"{SITE_G05}/en/a/"), found)

    def test_two_x_defaults(self):
        for slug in ("a", "b"):
            links = (link("en", f"{SITE_G05}/en/{slug}/") + link("de", f"{SITE_G05}/de/{slug}/")
                     + link("x-default", f"{SITE_G05}/en/{slug}/") + link("x-default", f"{SITE_G05}/de/{slug}/"))
            self.page(f"en/{slug}", "en", links)
            self.page(f"de/{slug}", "de", links)
        self.assertIn(("hreflang-conflict", f"{SITE_G05}/de/a/"), self.codes())

    def test_a_correct_cluster_is_quiet(self):
        for slug in ("a", "b"):
            links = (link("en", f"{SITE_G05}/en/{slug}/") + link("de", f"{SITE_G05}/de/{slug}/")
                     + link("x-default", f"{SITE_G05}/en/{slug}/"))
            self.page(f"en/{slug}", "en", links)
            self.page(f"de/{slug}", "de", links)
        self.assertEqual(self.codes(), [])

    def test_siblings_call_a_page_by_another_language(self):
        for slug in ("a", "b"):
            self.page(f"en/{slug}", "en", link("en", f"{SITE_G05}/en/{slug}/") + link("de", f"{SITE_G05}/de/{slug}/"))
            self.page(f"de/{slug}", "de", link("de", f"{SITE_G05}/de/{slug}/") + link("fr", f"{SITE_G05}/en/{slug}/"))
        self.assertIn(("hreflang-conflict", f"{SITE_G05}/de/a/"), self.codes())

    def test_a_cluster_of_self_links_only(self):
        for slug in ("a", "b"):
            for lang in ("en", "de"):
                self.page(f"{lang}/{slug}", lang, link(lang, f"{SITE_G05}/{lang}/{slug}/"))
        self.assertIn(("hreflang-missing", f"{SITE_G05}/en/a/"), self.codes())

    def test_relative_hrefs_are_named_not_called_missing(self):
        for slug in ("a", "b"):
            links = link("en", f"/en/{slug}/") + link("de", f"/de/{slug}/")
            self.page(f"en/{slug}", "en", links)
            self.page(f"de/{slug}", "de", links)
        found = {code for code, _ in self.codes()}
        self.assertEqual(found, {"hreflang-relative"})

    def test_uk_used_for_an_english_version(self):
        text = "This is the English text of the page for readers in Britain about the city."
        for slug in ("a", "b"):
            links = link("en-US", f"{SITE_G05}/us/{slug}/") + link("uk", f"{SITE_G05}/uk/{slug}/")
            self.page(f"us/{slug}", "en", links, text)
            self.page(f"uk/{slug}", "uk", links, text)
        found = self.codes()
        self.assertIn(("hreflang-lang-mismatch", f"{SITE_G05}/uk/a/"), found)
        self.assertNotIn(("hreflang-lang-mismatch", f"{SITE_G05}/us/a/"), found)

    def test_real_ukrainian_is_quiet(self):
        for slug in ("a", "b"):
            links = link("en", f"{SITE_G05}/en/{slug}/") + link("uk", f"{SITE_G05}/uk/{slug}/")
            self.page(f"en/{slug}", "en", links)
            self.page(f"uk/{slug}", "uk", links, "Це український текст сторінки про місто та його вулиці.")
        self.assertEqual(self.codes(), [])


class TestSitemapAlternates(Hreflang):
    NS = ('xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
          'xmlns:xhtml="http://www.w3.org/1999/xhtml"')

    def sitemap(self, name, entries):
        body = ""
        for loc, codes in entries:
            body += f"<url><loc>{loc}</loc>" + "".join(
                f'<xhtml:link rel="alternate" hreflang="{c}" href="{SITE_G05}/{c}/a/"/>'
                for c in codes) + "</url>"
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(f'<?xml version="1.0"?><urlset {self.NS}>{body}</urlset>')
        return path

    def test_in_page_x_default_does_not_hide_the_sitemap_cluster(self):
        for lang in ("en", "de"):
            self.page(f"{lang}/a", lang, link("x-default", f"{SITE_G05}/en/a/"))
        path = self.sitemap("sm.xml", [(f"{SITE_G05}/en/a/", ("en", "de")),
                                       (f"{SITE_G05}/de/a/", ("en", "de"))])
        pages = self.pages()
        self.assertEqual(doctor.apply_sitemap_alternates(
            pages, doctor.read_sitemaps([path])["alternates"]), 2)
        self.assertEqual(self.codes(pages), [])

    def test_the_same_loc_in_two_sitemaps_is_merged(self):
        for lang in ("en", "de"):
            self.page(f"{lang}/a", lang, "")
        first = self.sitemap("a.xml", [(f"{SITE_G05}/en/a/", ("en", "de")),
                                       (f"{SITE_G05}/de/a/", ("en", "de"))])
        second = self.sitemap("b.xml", [(f"{SITE_G05}/en/a/", ("en",))])
        for order in ([first, second], [second, first]):
            with self.subTest(order=order):
                pages = self.pages()
                doctor.apply_sitemap_alternates(pages, doctor.read_sitemaps(order)["alternates"])
                self.assertEqual(self.codes(pages), [])


# ============================================================================
# test_129_g06.py
#
# 1.29 (g06): hreflang рядом с canonical, noindex, редиректами и запаркованными
# переводами; определение языка текста.
# ============================================================================


def alt(pairs):
    return "".join('<link rel="alternate" hreflang="%s" href="%s">' % p for p in pairs)


def doc_g06(lang, head="", words=None, body=""):
    words = words or ("%s слова про город " % lang) * 40
    lang_attr = ' lang="%s"' % lang if lang else ""
    return ('<!doctype html><html%s><head><meta charset="utf-8"><title>Страница %s %s</title>'
            '<meta name="description" content="Описание %s">%s</head>'
            '<body><main><h1>Заголовок</h1><p>%s</p>%s</main></body></html>'
            % (lang_attr, lang, abs(hash(head)) % 9999, abs(hash(head)) % 99999, head, words, body))


class Base(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp(prefix="indexgap-129-g06-")
        self.addCleanup(shutil.rmtree, self.top, True)

    def site(self, name, pages):
        root = os.path.join(self.top, name)
        for rel, html in pages.items():
            path = os.path.join(root, rel, "index.html")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(html)
        return root

    def run_check(self, root, *extra):
        out = os.path.join(self.top, os.path.basename(root) + ".json")
        code = 0
        with mock.patch.object(sys, "stdout", io.StringIO()):
            try:
                code = cli.main(["check", root, "--site", SITE, "--out", out,
                                 "--no-content", "--no-aeo", *extra]) or 0
            except SystemExit as exc:
                code = exc.code or 0
        with open(out, encoding="utf-8") as fh:
            return json.load(fh), code

    def issues(self, root, *extra, prefix="hreflang"):
        data, _ = self.run_check(root, *extra)
        return [i for i in data["issues"] if i["code"].startswith(prefix)
                and i["code"] != "hreflang-unknown-target"]


class CanonicalConflict(Base):
    def pages(self, x_first=True, lang=True):
        pages = {}
        for c in "abc":
            en, de = "%s/en/%s/" % (SITE, c), "%s/de/%s/" % (SITE, c)
            pairs = [("en", en), ("de", de)]
            pairs = [("x-default", en)] + pairs if x_first else pairs + [("x-default", en)]
            head = alt(pairs) + '<link rel="canonical" href="%s">' % en
            pages["en/" + c] = doc_g06("en" if lang else "", head, ("english %s words " % c) * 80)
            pages["de/" + c] = doc_g06("de" if lang else "", head, ("deutsch %s wörter " % c) * 80)
        return pages

    def test_x_default_first_still_conflicts(self):
        found = self.issues(self.site("xfirst", self.pages(x_first=True)))
        self.assertEqual(3, sum(i["code"] == "hreflang-canonical-conflict" for i in found))

    def test_without_html_lang_uses_hreflang_codes(self):
        found = self.issues(self.site("nolang", self.pages(x_first=False, lang=False)))
        self.assertEqual(3, sum(i["code"] == "hreflang-canonical-conflict" for i in found))


class ExactAddress(Base):
    def test_sister_domain_does_not_become_site_address(self):
        pages = {}
        for c in "abc":
            us, gb = "%s/us/%s/" % (SITE, c), "%s/gb/%s/" % (SITE, c)
            head = alt([("en-US", us), ("en-GB", gb)] + [
                (l, "https://demo.eu/%s/%s/" % (l, c)) for l in ("de", "fr", "it")])
            pages["us/" + c] = doc_g06("en", head + '<link rel="canonical" href="%s">' % us,
                                   ("american %s dollars " % c) * 60)
            pages["gb/" + c] = doc_g06("en", head + '<link rel="canonical" href="%s">' % gb,
                                   ("british %s pounds " % c) * 60)
        found = self.issues(self.site("sister", pages))
        self.assertEqual([], [i for i in found if i["code"] == "hreflang-no-return"])

    def test_majority_http_without_canonical_does_not_flag_https(self):
        pages = {}
        for i, c in enumerate("abcde"):
            host = "http://demo.example" if i < 3 else SITE
            head = alt([("en", "%s/en/%s/" % (host, c)), ("de", "%s/de/%s/" % (host, c))])
            pages["en/" + c] = doc_g06("en", head, ("english %s words " % c) * 80)
            pages["de/" + c] = doc_g06("de", head, ("deutsch %s wörter " % c) * 80)
        found = self.issues(self.site("mixed", pages))
        flagged = [i for i in found if i["code"] == "hreflang-no-return"]
        self.assertFalse([i for i in flagged if "/d/" in i["url"] or "/e/" in i["url"]], flagged)

    def test_self_link_on_redirect_variant(self):
        pages = {}
        for c in "abcd":
            en, de = "%s/en/%s/" % (SITE, c), "%s/de/%s/" % (SITE, c)
            mine = {"a": "http://demo.example/en/a/", "b": "https://www.demo.example/en/b/"}.get(c, en)
            pages["en/" + c] = doc_g06("en", alt([("en", mine), ("de", de)])
                                   + '<link rel="canonical" href="%s">' % en, ("english %s " % c) * 80)
            pages["de/" + c] = doc_g06("de", alt([("en", en), ("de", de)])
                                   + '<link rel="canonical" href="%s">' % de, ("deutsch %s " % c) * 80)
        found = self.issues(self.site("selfvariant", pages))
        self.assertEqual(["%s/en/a/" % SITE, "%s/en/b/" % SITE],
                         sorted(i["url"] for i in found if i["code"] == "hreflang-no-self"))

    def test_slash_and_index_variants_in_return_link(self):
        variants = {"a": SITE + "/en/a", "b": SITE + "/en/b/index.html"}
        pages = {}
        for c in "abcd":
            en, de = "%s/en/%s/" % (SITE, c), "%s/de/%s/" % (SITE, c)
            pages["en/" + c] = doc_g06("en", alt([("en", en), ("de", de)])
                                   + '<link rel="canonical" href="%s">' % en, ("english %s " % c) * 80)
            pages["de/" + c] = doc_g06("de", alt([("en", variants.get(c, en)), ("de", de)])
                                   + '<link rel="canonical" href="%s">' % de, ("deutsch %s " % c) * 80)
        found = self.issues(self.site("slash", pages))
        self.assertEqual(["%s/en/a/" % SITE, "%s/en/b/" % SITE],
                         sorted(i["url"] for i in found if i["code"] == "hreflang-no-return"))

    def test_consistent_site_is_silent(self):
        pages = {}
        for c in "abc":
            en, de = "%s/en/%s/" % (SITE, c), "%s/de/%s/" % (SITE, c)
            head = alt([("en", en), ("de", de), ("x-default", en)])
            pages["en/" + c] = doc_g06("en", head + '<link rel="canonical" href="%s">' % en, ("english %s " % c) * 80)
            pages["de/" + c] = doc_g06("de", head + '<link rel="canonical" href="%s">' % de, ("deutsch %s " % c) * 80)
        self.assertEqual([], self.issues(self.site("ok", pages)))


class RelativeHrefs(Base):
    def pages(self, prefix):
        pages = {}
        for c in "abc":
            head = alt([("en", "%s/en/%s/" % (prefix, c)), ("de", "%s/de/%s/" % (prefix, c))])
            pages["en/" + c] = doc_g06("en", head + '<link rel="canonical" href="%s/en/%s/">' % (SITE, c),
                                   ("english %s " % c) * 80)
            pages["de/" + c] = doc_g06("de", head + '<link rel="canonical" href="%s/de/%s/">' % (SITE, c),
                                   ("deutsch %s " % c) * 80)
        return pages

    def test_relative_hrefs_named_not_misread(self):
        found = self.issues(self.site("relative", self.pages("")))
        self.assertEqual({"hreflang-relative"}, {i["code"] for i in found})
        self.assertEqual(6, len(found))

    def test_protocol_relative_named(self):
        found = self.issues(self.site("protocol", self.pages("//demo.example")))
        self.assertEqual(6, sum(i["code"] == "hreflang-relative" for i in found))

    def test_one_http_among_relative_is_not_template_wide(self):
        pages = self.pages("")
        pages["de/a"] = doc_g06("de", alt([("en", "http://demo.example/en/a/"), ("de", "/de/a/")])
                            + '<link rel="canonical" href="%s/de/a/">' % SITE, "deutsch a " * 80)
        found = self.issues(self.site("onehttp", pages))
        self.assertFalse([i for i in found if i["code"] == "hreflang-no-return" and not i["url"]])
        self.assertEqual(["%s/en/a/" % SITE],
                         [i["url"] for i in found if i["code"] == "hreflang-no-return"])


class InBodyWithSitemap(Base):
    def test_sitemap_cluster_silences_body_links(self):
        pages = {}
        sm = ['<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/'
              'schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
        for c in "abc":
            en, de = "%s/en/%s/" % (SITE, c), "%s/de/%s/" % (SITE, c)
            for l, u in (("en", en), ("de", de)):
                pages["%s/%s" % (l, c)] = doc_g06(l, '<link rel="canonical" href="%s">' % u,
                                              ("%s %s " % (l, c)) * 80,
                                              body=alt([("en", en), ("de", de)]))
                sm.append('<url><loc>%s</loc><xhtml:link rel="alternate" hreflang="en" href="%s"/>'
                          '<xhtml:link rel="alternate" hreflang="de" href="%s"/></url>' % (u, en, de))
        sm.append("</urlset>")
        root = self.site("sitemap", pages)
        path = os.path.join(self.top, "sitemap.xml")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(sm))
        self.assertEqual([], [i for i in self.issues(root, "--sitemap", path)
                              if i["code"] == "hreflang-in-body"])
        # Без sitemap связей нет — находка остаётся.
        self.assertTrue([i for i in self.issues(root) if i["code"] == "hreflang-in-body"])


class ParkedBaseline(Base):
    def pages(self, parked):
        pages = {}
        for c in "abcdef":
            urls = {l: "%s/%s/%s/" % (SITE, l, c) for l in ("en", "de", "fr")}
            head = alt(list(urls.items()))
            for l, u in urls.items():
                if l in parked:
                    extra = ('<meta name="robots" content="noindex">'
                             '<link rel="canonical" href="%s">' % urls["en"])
                else:
                    extra = '<link rel="canonical" href="%s">' % u
                pages["%s/%s" % (l, c)] = doc_g06(l, head + extra, ("%s %s слова " % (l, c)) * 60)
        return pages

    def test_new_parked_language_is_new(self):
        before = self.site("before", self.pages({"de"}))
        base = os.path.join(self.top, "base.json")
        with mock.patch.object(sys, "stdout", io.StringIO()):
            cli.main(["check", before, "--site", SITE, "--out", base, "--no-content", "--no-aeo"])
        data, _ = self.run_check(before, "--baseline", base, "--strict")
        self.assertEqual([], data["baseline"]["new"])
        after = self.site("after", self.pages({"de", "fr"}))
        data, code = self.run_check(after, "--baseline", base, "--strict")
        self.assertIn("translations-parked", [i["code"] for i in data["baseline"]["new"]])
        self.assertNotEqual(0, code)


def lang_issues(html):
    root = tempfile.mkdtemp(prefix="indexgap-129-lang-")
    try:
        with open(os.path.join(root, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(html)
        pages, _ = core.load_pages(root, "https://example.com")
        return [i[2] for i in signals.lang_script(pages)]
    finally:
        shutil.rmtree(root, True)


def page(lang, body, head=""):
    return ('<!doctype html><html lang="%s"><head><title>Page</title>%s</head>'
            '<body><main><h1>T</h1>%s</main></body></html>' % (lang, head, body))


EN_G06 = ("<p>This page explains how to apply for the visa, which documents are needed and "
      "how long the review takes for most travellers who apply online. </p>") * 4


class LanguageDetection(unittest.TestCase):
    def test_model_names_are_not_czech(self):
        items = ["Example Book Pro 14 M3 Pro Gray", "Sample Tab Pro 13 Silver",
                 "Demo Phone 15 Pro Max Titanium", "Model Book Pro 360",
                 "Neutral Slate Pro 11 Platinum"] * 4
        body = "<ul>" + "".join("<li>%s</li>" % i for i in items) + "</ul>"
        for lang in ("en", "de", "fr", "pl"):
            self.assertEqual([], lang_issues(page(lang, body)), lang)

    def test_place_names_are_not_spanish(self):
        cities = ("Los Angeles, East Los Angeles, Las Vegas, La Mesa, El Cajon, Del Mar, "
                  "La Jolla, San Diego, Santa Fe, El Paso, Los Gatos, Las Cruces, La Puente, "
                  "El Monte, Los Altos, La Habra, El Segundo, La Verne, Los Banos, Las Lomas")
        body = ("<p>Looking for a licensed plumber nearby? Our team handles leaks, water "
                "heaters and drain cleaning across the county, with same-day visits.</p>"
                "<p>%s.</p><p>Call us for a free estimate.</p>" % cities)
        self.assertEqual([], lang_issues(page("en", body)))

    def test_foreign_titles_in_translated_shop(self):
        titles = ["The Art of War", "The Lord of the Flies", "The Catcher in the Rye",
                  "Of Mice and Men", "The Grapes of Wrath", "The Picture of Dorian Gray",
                  "The Call of the Wild", "The Wind in the Willows", "The Name of the Wind",
                  "The Way of Kings", "The Fault in Our Stars", "The Power of Now"]
        items = "<ul>" + "".join("<li>%s — 12,90 €</li>" % t for t in titles) + "</ul>"
        fr = ("<p>Découvrez notre sélection de livres en anglais pour progresser dans la "
              "langue de Shakespeare. Livraison gratuite dès 30 euros.</p>")
        de = ("<p>Entdecken Sie unsere Auswahl englischer Bücher, um Ihre Sprachkenntnisse "
              "zu verbessern. Kostenloser Versand ab 30 Euro.</p>")
        self.assertEqual([], lang_issues(page("fr", fr + items)))
        self.assertEqual([], lang_issues(page("de", de + items)))

    def test_untranslated_body_still_found(self):
        self.assertEqual(["lang-text-mismatch"], lang_issues(page("de", EN_G06)))
        self.assertEqual("en", langid.mismatch("de", "\n".join([EN_G06.replace("<p>", "").replace("</p>", "")])))

    def test_unseen_code_does_not_silence(self):
        template = ('<script type="text/x-template" id="t"><pre><code>'
                    + "function renderWidget(options) { return template(options); }\n" * 10
                    + "</code></pre></script>")
        comment = "<!-- <pre>" + "debug output line for developers only\n" * 20 + "</pre> -->"
        hidden = "<div hidden><pre>" + "lorem ipsum dolor sit amet consectetur\n" * 20 + "</pre></div>"
        self.assertEqual(["lang-text-mismatch"], lang_issues(page("de", EN_G06 + template)))
        self.assertEqual(["lang-script-mismatch"], lang_issues(page("ru", EN_G06 + comment)))
        self.assertEqual(["lang-script-mismatch"], lang_issues(page("ru", EN_G06 + hidden)))

    def test_visible_code_still_counts(self):
        code = "<pre><code>" + "function renderWidget(options) { return template(options); }\n" * 10 + "</code></pre>"
        self.assertEqual([], lang_issues(page("de", EN_G06 + code)))

    def test_element_lang_is_respected(self):
        self.assertEqual([], lang_issues(
            '<!doctype html><html lang="en"><head><title>x</title></head><body>'
            '<main lang="de"><h1>T</h1><p>%s</p></main></body></html>' % DE))
        self.assertEqual([], lang_issues(
            '<!doctype html><html lang="de"><head><title>x</title></head><body><main>'
            '<p>Kurz.</p><div lang="en">%s</div></main></body></html>' % EN_G06))


# ============================================================================
# test_multilingual.py
#
# Многоязычность и гео.
#
# Прогон на живом каталоге виз — 2 970 страниц на десяти языках — показал, что
# мультиязычный сайт до этого не поддерживался, а тихо портился. Цифры оттуда:
#
#   * все 174 находки `thin` были ложными, и все 174 — китайскими: язык проекта
#     определялся как `en` по большинству и перебивал язык каждой страницы,
#     поэтому иероглифы считались словами (201 «слово» вместо 654);
#   * все 914 находок `vague-anchor` были ложными: «यमन» (Йемен) и «হোম» (Главная)
#     коротки в знаках и полны по смыслу. На английских страницах того же сайта
#     находок не было ни одной;
#   * hreflang не проверялся вовсе, хотя для сайта на десяти языках это
#     единственное, что связывает версии между собой.
#
# Здесь всё это закреплено, включая правило, ради которого писался модуль
# `hreflang`: две версии на одном языке для разных стран законно похожи
# почти дословно, и совет «поставь canonical» убил бы региональную версию.
# ============================================================================


SITE_MULTILINGUAL = "https://example.com"


def page_html(lang, title, body, alternates=(), canonical=None, anchors=()):
    links = "".join(
        f'<link rel="alternate" hrefLang="{code}" href="{href}">'
        for code, href in alternates)
    if canonical:
        links += f'<link rel="canonical" href="{canonical}">'
    body_links = "".join(f'<a href="/x{i}/">{a}</a>'
                         for i, a in enumerate(anchors))
    return (f'<!doctype html><html lang="{lang}"><head><title>{title}</title>'
            f'<meta name="description" content="{"описание страницы " * 5}">'
            f'{links}</head><body><main><h1>{title}</h1><p>{body}</p>'
            f'{body_links}</main></body></html>')


class Fixture(unittest.TestCase):
    def pages(self, files):
        root = tempfile.mkdtemp(prefix="indexgap-ml-")
        self.addCleanup(shutil.rmtree, root, True)
        for rel, text in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        loaded, _ = core.load_pages(root, SITE_MULTILINGUAL)
        return loaded

    def codes(self, result):
        return [i[2] for i in result["issues"]]


# ── письменность вместо объявленного языка ────────────────────────────────────

class TestScriptNotLanguage(Fixture):
    def test_chinese_page_is_not_thin_because_the_site_is_english(self):
        """174 ложных `thin` на живом сайте — ровно этот случай."""
        pages = self.pages({
            "zh/index.html": page_html("zh", "泰国签证", "泰国签证的申请指南。" * 60),
        })
        page = pages[0]
        self.assertGreater(settings.text_volume(page, "en"), 250)

    def test_mixed_script_counts_both_halves(self):
        """
        У живого китайского каталога в заголовках 43% иероглифов, остальное
        латиница. Делить такую строку пополам — вдвое занизить латиницу.
        """
        pages = self.pages({
            "zh/index.html": page_html("zh", "泰国签证 Form B14",
                                       "泰国签证 " * 50 + "Form B14 guide " * 50),
        })
        volume = settings.text_volume(pages[0], "")
        # 50 латинских слов ×3 + 150 иероглифов / 2 — порядок должен быть сотнями.
        self.assertGreater(volume, 200)

    def test_width_not_character_count_for_title(self):
        self.assertEqual(settings.display_width("abcd"), 4)
        self.assertEqual(settings.display_width("泰国"), 4)
        self.assertEqual(settings.display_width("泰国 Form"), 4 + 5)

    def test_latin_title_bounds_are_unchanged(self):
        bounds = checks._length_bounds(checks.CONFIG)
        self.assertEqual(bounds["title_max"], checks.CONFIG["title_max"])


class TestAnchorsInAnyScript(Fixture):
    def test_short_words_in_indic_scripts_are_not_vague(self):
        for anchor in ("यमन", "হোম", "العربية", "한국어", "ไทย"):
            page = self.pages({"a/index.html": page_html(
                "hi", "Заголовок страницы про визы", "текст " * 300,
                anchors=[anchor])})[0]
            self.assertNotIn("vague-anchor",
                             [i[2] for i in content.check_brief([page])], anchor)

    def test_latin_and_cyrillic_are_still_judged_by_length(self):
        """Короткое слово латиницей или кириллицей по-прежнему находка."""
        for anchor in ("тут", "тут", "see"):
            page = self.pages({"a/index.html": page_html(
                "ru", "Заголовок страницы про визы", "текст " * 300,
                anchors=[anchor])})[0]
            self.assertIn("vague-anchor",
                          [i[2] for i in content.check_brief([page])], anchor)

    def test_the_vague_word_list_still_works_in_any_length(self):
        """«подробнее» длинное, но бессмысленное — ловится списком, не длиной."""
        cfg = {"vague_anchors": settings.PROJECT_DEFAULTS["vague_anchors"]}
        page = self.pages({"a/index.html": page_html(
            "ru", "Заголовок страницы про визы", "текст " * 300,
            anchors=["подробнее"])})[0]
        self.assertIn("vague-anchor",
                      [i[2] for i in content.check_brief([page], cfg)])


# ── hreflang ──────────────────────────────────────────────────────────────────

class TestHreflang(Fixture):
    def cluster(self, langs, broken=None):
        files = {}
        for code in langs:
            alternates = [(other, f"{SITE_MULTILINGUAL}/{other}/") for other in langs
                          if not (broken and (code, other) == broken)]
            files[f"{code}/index.html"] = page_html(
                code, f"Title for {code} version", "текст " * 300,
                alternates=alternates)
        return self.pages(files)

    def test_a_correct_cluster_produces_nothing(self):
        pages = self.cluster(["en", "de", "fr"])
        result = hreflang.check(pages)
        self.assertTrue(result["checked"])
        self.assertEqual([i[2] for i in result["issues"]], [])

    def test_missing_self_reference_is_critical(self):
        pages = self.cluster(["en", "de", "fr"], broken=("en", "en"))
        codes = [i[2] for i in hreflang.check(pages)["issues"]]
        self.assertIn("hreflang-no-self", codes)

    def test_a_one_way_link_is_reported(self):
        """Google не «учитывает частично» — он отбрасывает связь целиком."""
        pages = self.cluster(["en", "de"], broken=("de", "en"))
        codes = [i[2] for i in hreflang.check(pages)["issues"]]
        self.assertIn("hreflang-no-return", codes)

    def test_a_country_code_where_a_language_belongs(self):
        self.assertIn("uk", hreflang.check_tag("uk-GB") or "uk")
        self.assertTrue(hreflang.check_tag("gb"))
        self.assertTrue(hreflang.check_tag("cn"))
        self.assertTrue(hreflang.check_tag("zzz"))

    def test_valid_codes_pass(self):
        for code in ("en", "pt-BR", "zh-Hant-TW", "x-default"):
            self.assertEqual(hreflang.check_tag(code), "", code)
        # С 1.33: Google пишет, что `es-419` и другие коды вне стандартов не
        # поддерживаются (документация о локализованных версиях).
        self.assertTrue(hreflang.check_tag("es-419"))

    def test_canonical_to_another_language_kills_the_cluster(self):
        files = {}
        for code in ("en", "de"):
            files[f"{code}/index.html"] = page_html(
                code, f"Title for {code}", "текст " * 300,
                alternates=[("en", f"{SITE_MULTILINGUAL}/en/"), ("de", f"{SITE_MULTILINGUAL}/de/")],
                canonical=f"{SITE_MULTILINGUAL}/en/" if code == "de" else None)
        codes = [i[2] for i in hreflang.check(self.pages(files))["issues"]]
        self.assertIn("hreflang-canonical-conflict", codes)

    def test_a_page_without_alternates_on_a_multilingual_site(self):
        files = {}
        for code in ("en", "de"):
            files[f"{code}/index.html"] = page_html(
                code, f"Title for {code}", "текст " * 300,
                alternates=[("en", f"{SITE_MULTILINGUAL}/en/"), ("de", f"{SITE_MULTILINGUAL}/de/")])
        files["fr/index.html"] = page_html("fr", "Titre", "текст " * 300)
        codes = [i[2] for i in hreflang.check(self.pages(files))["issues"]]
        self.assertIn("hreflang-missing", codes)

    def cluster_and(self, extra):
        files = {}
        for code in ("en", "de"):
            files[f"{code}/index.html"] = page_html(
                code, f"Title for {code}", "текст " * 300,
                alternates=[("en", f"{SITE_MULTILINGUAL}/en/"), ("de", f"{SITE_MULTILINGUAL}/de/")])
        files.update(extra)
        return hreflang.check(self.pages(files))

    def test_a_page_with_no_counterpart_is_not_asked_for_hreflang(self):
        """
        hreflang связывает переводы одной страницы. На живом сайте сообщества `/about`,
        политики и `/hi/lines/shayari/bengali` существуют на одном языке —
        пары у них нет, и связывать нечего. 1.9.0 требовал hreflang у каждой.
        """
        result = self.cluster_and({
            "about/index.html": page_html("en", "About", "текст " * 300),
            "hi/lines/shayari/index.html": page_html("hi", "Shayari", "текст " * 300),
        })
        self.assertEqual([i for i in result["issues"] if i[2] == "hreflang-missing"], [])
        self.assertTrue(any("2" in n and "hreflang" in n for n in result["notes"]),
                        result["notes"])

    def test_the_warning_names_the_other_version(self):
        result = self.cluster_and({
            "en/lines/holidays/index.html": page_html("en", "Holidays", "текст " * 300),
            "hi/lines/holidays/index.html": page_html("hi", "Holidays hi", "текст " * 300),
        })
        missing = {i[1]: i[3] for i in result["issues"] if i[2] == "hreflang-missing"}
        self.assertEqual(sorted(missing), [f"{SITE_MULTILINGUAL}/en/lines/holidays/",
                                           f"{SITE_MULTILINGUAL}/hi/lines/holidays/"])
        self.assertIn("/hi/lines/holidays", missing[f"{SITE_MULTILINGUAL}/en/lines/holidays/"])

    def test_a_monolingual_site_is_left_alone(self):
        """Иначе это была бы находка на каждой странице каждого обычного сайта."""
        pages = self.pages({f"p{i}/index.html": page_html(
            "ru", f"Заголовок страницы {i}", f"текст{i} " * 300) for i in range(5)})
        result = hreflang.check(pages)
        self.assertFalse(result["checked"])
        self.assertEqual(result["issues"], [])


class TestStaticCluster(Fixture):
    """
    Живой каталог недвижимости: все 1 099 страниц печатали один и тот же
    кластер, ведущий на главную. Пакет выдавал 5 498 находок — по три с лишним
    на страницу — вместо одной строки о шаблоне. После починки: 4.
    """

    def test_one_finding_instead_of_thousands(self):
        alternates = [("en", f"{SITE_MULTILINGUAL}/"), ("ru", f"{SITE_MULTILINGUAL}/?lang=ru")]
        files = {f"p{i}/index.html": page_html(
            "en" if i % 2 else "ru", f"Title of page {i}", f"текст{i} " * 300,
            alternates=alternates) for i in range(30)}
        result = hreflang.check(self.pages(files))
        codes = [i[2] for i in result["issues"]]
        self.assertIn("hreflang-static-cluster", codes)
        self.assertEqual(codes.count("hreflang-static-cluster"), 1)
        self.assertNotIn("hreflang-no-self", codes)
        self.assertNotIn("hreflang-no-return", codes)

    def test_a_correct_per_page_cluster_is_not_called_static(self):
        files = {}
        for i in range(30):
            code = "en" if i % 2 else "de"
            other = "de" if i % 2 else "en"
            files[f"{code}/p{i}/index.html"] = page_html(
                code, f"Title of page {i}", f"текст{i} " * 300,
                alternates=[(code, f"{SITE_MULTILINGUAL}/{code}/p{i}/"),
                            (other, f"{SITE_MULTILINGUAL}/{other}/p{i}/")])
        codes = [i[2] for i in hreflang.check(self.pages(files))["issues"]]
        self.assertNotIn("hreflang-static-cluster", codes)


class TestGeoDuplicatesAreNotDuplicates(Fixture):
    """
    `en-us` и `en-gb` совпадают почти дословно, и это норма. Совет «оставь одну
    с canonical» убил бы региональную версию — а именно его давала обычная
    проверка дублей.
    """

    def regional(self):
        body = " ".join(f"слово{i}" for i in range(400))
        files = {}
        for code in ("en-us", "en-gb"):
            files[f"{code}/index.html"] = page_html(
                code, f"Visa guide {code}", body,
                alternates=[("en-US", f"{SITE_MULTILINGUAL}/en-us/"),
                            ("en-GB", f"{SITE_MULTILINGUAL}/en-gb/")])
        return self.pages(files)

    def test_regional_pair_is_not_called_a_duplicate(self):
        result = checks.run_all(self.regional(), home_url=SITE_MULTILINGUAL + "/")
        self.assertNotIn("near-duplicate", self.codes(result))

    def test_and_it_is_said_out_loud(self):
        result = checks.run_all(self.regional(), home_url=SITE_MULTILINGUAL + "/")
        self.assertTrue(any("canonical" in n and "стран" in n
                            for n in result["notes"]), result["notes"])


class TestTemplateWidePerLanguage(Fixture):
    """
    Находка может покрывать сто процентов одного языка и быть каплей по сайту.
    На живом сайте так вёл себя `description-length`: 289 из 289 китайских
    страниц, 10% сайта.
    """

    def test_a_finding_covering_one_language_is_named(self):
        pages = []
        issues = []
        for code, count in (("en", 60), ("zh", 25)):
            for i in range(count):
                url = f"{SITE_MULTILINGUAL}/{code}/p{i}/"
                pages.append(type("P", (), {"url": url, "lang": code})())
                if code == "zh":
                    issues.append(("info", url, "description-length", "…"))
        notes = checks.template_wide(issues, len(pages), pages=pages)
        self.assertTrue(any("zh" in n for n in notes), notes)

    def test_a_scattered_finding_is_not_named(self):
        pages, issues = [], []
        for code, count in (("en", 60), ("zh", 25)):
            for i in range(count):
                url = f"{SITE_MULTILINGUAL}/{code}/p{i}/"
                pages.append(type("P", (), {"url": url, "lang": code})())
                if i < 3:
                    issues.append(("info", url, "no-date", "…"))
        self.assertEqual(checks.template_wide(issues, len(pages), pages=pages), [])


# ============================================================================
# test_review_hreflang.py
#
# Языки и hreflang: находки ревью десяти агентов перед публичным запуском.
#
# Самая частая поломка кластера — односторонняя ссылка на страницу, у которой
# hreflang нет вовсе, — как раз и не сообщалась: проверка возврата пропускала
# цель без единой альтернативы. Региональные версии узнавались по `<html lang>`,
# который у `/us/` и `/uk/` одинаков, и верно размеченные страницы объявлялись
# дублями. А языком считался любой первый сегмент пути из двух-трёх букв:
# `/app/`, `/faq/`, `/api/`.
# ============================================================================


TEXT = "текст " * 300


class TestOneWay(Fixture):
    def test_one_way_link_to_a_page_without_any_hreflang_is_critical(self):
        pages = self.pages({
            "en/pricing/index.html": page_html("en", "Pricing page", TEXT, alternates=[
                ("en", f"{SITE_MULTILINGUAL}/en/pricing/"), ("de", f"{SITE_MULTILINGUAL}/de/preise/")]),
            "de/preise/index.html": page_html("de", "Preise Seite", TEXT),
        })
        found = [(i[1].replace(SITE_MULTILINGUAL, ""), i[2]) for i in hreflang.check(pages)["issues"]]
        self.assertIn(("/en/pricing/", "hreflang-no-return"), found)

    def test_a_closed_target_is_reported_once_not_twice(self):
        pages = self.pages({
            "en/pricing/index.html": page_html("en", "Pricing page", TEXT, alternates=[
                ("en", f"{SITE_MULTILINGUAL}/en/pricing/"), ("de", f"{SITE_MULTILINGUAL}/de/preise/")]),
            "de/preise/index.html": page_html("de", "Preise Seite", TEXT).replace(
                "<head>", '<head><meta name="robots" content="noindex">'),
        })
        codes = [i[2] for i in hreflang.check(pages)["issues"] if "/en/pricing" in i[1]]
        self.assertEqual(codes, ["hreflang-target-blocked"])


class TestRegionalPairs(Fixture):
    def site(self, us_lang, uk_lang):
        files = {}
        for n in range(8):
            alternates = [("en-us", f"{SITE_MULTILINGUAL}/us/p{n}/"), ("en-gb", f"{SITE_MULTILINGUAL}/uk/p{n}/"),
                          ("x-default", f"{SITE_MULTILINGUAL}/us/p{n}/")]
            # Текст свой у каждого товара и один на оба региона.
            body = " ".join(f"word{n}x{i}" for i in range(300))
            files[f"us/p{n}/index.html"] = page_html(us_lang, f"Product {n} for the US", body,
                                                    alternates=alternates)
            files[f"uk/p{n}/index.html"] = page_html(uk_lang, f"Product {n} for the UK", body,
                                                    alternates=alternates)
        return self.pages(files)

    def test_regional_pair_with_identical_html_lang_is_not_a_duplicate(self):
        """`lang="en"` на каждой английской версии — норма; Google его не читает."""
        pages = self.site("en", "en")
        result = checks.run_all(pages, SITE_MULTILINGUAL + "/us/p0/")
        codes = [i[2] for i in result["issues"]]
        self.assertNotIn("near-duplicate", codes)
        self.assertFalse(any("групп" in n and "почти-дубли" in n for n in result["notes"]),
                         result["notes"])

    def test_regional_pair_with_regional_html_lang_still_works(self):
        result = checks.run_all(self.site("en-US", "en-GB"), SITE_MULTILINGUAL + "/us/p0/")
        self.assertNotIn("near-duplicate", [i[2] for i in result["issues"]])


class TestLocalePrefix(unittest.TestCase):
    def split(self, path):
        return checks._locale_split(SITE_MULTILINGUAL + path)[1]

    def test_short_non_language_segments_are_not_locales(self):
        for path in ("/app/pricing/", "/go/x/", "/faq/", "/api/v1/", "/img/a/",
                     "/dev/", "/new/g1/", "/old/g1/", "/css/a/"):
            self.assertEqual(self.split(path), "", path)

    def test_languages_and_regions_are(self):
        for path, lang in (("/de/preise/", "de"), ("/pt-br/a/", "pt-br"),
                           ("/zh-Hant-TW/a/", "zh-hant-tw"), ("/en-gb/a/", "en-gb"),
                           ("/us/a/", "us"), ("/uk/a/", "uk")):
            self.assertEqual(self.split(path), lang, path)


class TestParkedAtRoot(Fixture):
    def test_parked_translations_with_default_language_at_root(self):
        """Next.js, Astro, Hugo, Docusaurus: основной язык живёт в корне."""
        files = {}
        for n in range(6):
            files[f"p{n}/index.html"] = page_html("en", f"Page number {n}", f"page {n} " + TEXT)
            files[f"de/p{n}/index.html"] = page_html(
                "de", f"Seite Nummer {n}", f"seite {n} " + TEXT,
                canonical=f"{SITE_MULTILINGUAL}/p{n}/").replace(
                    "<head>", '<head><meta name="robots" content="none">')
        pages = self.pages(files)
        self.assertEqual(len(checks.parked_translations(pages)), 6)
        codes = [i[2] for i in checks.run_all(pages, SITE_MULTILINGUAL + "/p0/")["issues"]]
        self.assertEqual(codes.count("translations-parked"), 1)
        self.assertNotIn("canonical-elsewhere", codes)


class TestCodes(unittest.TestCase):
    def test_basque_is_a_language_and_en_uk_is_not_a_region(self):
        self.assertEqual(hreflang.check_tag("eu"), "")
        self.assertNotEqual(hreflang.check_tag("en-UK"), "")
        self.assertEqual(hreflang.check_tag("en-GB"), "")
        # Регион ООН — не страна: Google `es-419` не поддерживает (1.33).
        self.assertIn("es-MX", hreflang.check_tag("es-419"))


class TestDeclaredElsewhere(Fixture):
    def test_sitemap_hreflang_counts_as_declared(self):
        """Google считает sitemap равноправным способом объявить hreflang."""
        import os, tempfile
        from indexgap import doctor
        files = {}
        for lang in ("en", "de"):
            for path in ("", "pricing/", "about/"):
                files[f"{lang}/{path}index.html"] = page_html(lang, f"Page {lang} {path}", TEXT)
        pages = self.pages(files)
        ns = ('xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
              'xmlns:xhtml="http://www.w3.org/1999/xhtml"')
        body = ""
        for lang in ("en", "de"):
            for path in ("", "pricing/", "about/"):
                links = "".join(f'<xhtml:link rel="alternate" hreflang="{l}" '
                                f'href="{SITE_MULTILINGUAL}/{l}/{path}"/>' for l in ("en", "de"))
                body += f"<url><loc>{SITE_MULTILINGUAL}/{lang}/{path}</loc>{links}</url>"
        handle, sitemap = tempfile.mkstemp(suffix=".xml")
        self.addCleanup(os.remove, sitemap)
        with os.fdopen(handle, "w", encoding="utf-8") as fh:
            fh.write(f'<?xml version="1.0"?><urlset {ns}>{body}</urlset>')
        read = doctor.read_sitemaps([sitemap])
        self.assertEqual(len(read["alternates"]), 6)
        doctor.apply_sitemap_alternates(pages, read["alternates"])
        result = hreflang.check(pages)
        self.assertEqual([i[2] for i in result["issues"]], [])

    def test_markdown_sources_are_not_asked_for_hreflang(self):
        """В исходник на Markdown тег <link> не поставить: его добавит шаблон."""
        md = "---\ntitle: {0}\nlang: {1}\n---\n\n# {0}\n\n" + "текст " * 300
        pages = self.pages({"en/pricing.md": md.format("Pricing", "en"),
                            "de/pricing.md": md.format("Preise", "de")})
        self.assertEqual([i for i in hreflang.check(pages)["issues"]
                          if i[2] == "hreflang-missing"], [])


class TestIsMultilingual(Fixture):
    def test_locale_prefixes_without_lang_or_hreflang_are_multilingual(self):
        """Худший случай — сайт на трёх языках с `lang="en"` в шаблоне и без
        hreflang — раньше считался одноязычным и не проверялся вовсе."""
        files = {}
        for lang in ("en", "de", "fr"):
            for path in ("pricing", "about", "contact", "features"):
                files[f"{lang}/{path}/index.html"] = page_html("en", f"{path} {lang}", TEXT)
        result = hreflang.check(self.pages(files))
        self.assertTrue(result["checked"])
        self.assertEqual(len([i for i in result["issues"] if i[2] == "hreflang-missing"]), 12)

    def test_a_few_broken_clusters_on_a_large_site_are_still_checked(self):
        files = {f"p{n}/index.html": page_html("en", f"Page {n}", f"page{n} " + TEXT)
                 for n in range(60)}
        files["en/a/index.html"] = page_html("en", "A en", TEXT, alternates=[
            ("en", f"{SITE_MULTILINGUAL}/en/a/"), ("de", f"{SITE_MULTILINGUAL}/de/a/")])
        files["de/a/index.html"] = page_html("en", "A de", TEXT, alternates=[
            ("de", f"{SITE_MULTILINGUAL}/de/a/")])
        result = hreflang.check(self.pages(files))
        self.assertIn("hreflang-no-return", [i[2] for i in result["issues"]])


class TestParkedCollapseKeepsTheRest(Fixture):
    def site(self, with_open_links=True):
        files = {}
        for n in range(6):
            alternates = ([("en", f"{SITE_MULTILINGUAL}/en/p{n}/"), ("de", f"{SITE_MULTILINGUAL}/de/p{n}/")]
                          if with_open_links else [])
            files[f"en/p{n}/index.html"] = page_html("en", f"Page number {n}", f"page {n} " + TEXT,
                                                    alternates=alternates)
            files[f"de/p{n}/index.html"] = page_html(
                "de", f"Seite Nummer {n}", f"seite {n} " + TEXT,
                canonical=f"{SITE_MULTILINGUAL}/en/p{n}/").replace(
                    "<head>", '<head><meta name="robots" content="noindex">')
        return self.pages(files)

    def test_collapse_reports_open_pages_that_still_name_parked_translations(self):
        result = checks.run_all(self.site(), SITE_MULTILINGUAL + "/en/p0/")
        message = next(i[3] for i in result["issues"] if i[2] == "translations-parked")
        self.assertIn("6", message)
        self.assertIn("открыт", message)

    def test_a_language_switcher_is_not_hreflang(self):
        pages = self.site(with_open_links=False)
        for page in pages:
            if "/de/" in page.url:
                page.raw += '<a hreflang="en" href="/en/">English</a>'
        message = next(i[3] for i in checks.run_all(pages, SITE_MULTILINGUAL + "/en/p0/")["issues"]
                       if i[2] == "translations-parked")
        self.assertNotIn("всё ещё объявляют hreflang", message)


if __name__ == "__main__":
    unittest.main()
