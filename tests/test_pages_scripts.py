# -*- coding: utf-8 -*-
"""
Письменности и контекст страницы (2.4).

* «ريال», «دينار», «درهم», «جنيه» без страны уточняет контекст: явный код или
  прилагательное на странице, регион lang, регион hreflang, рынок из
  indexgap.json; без уточнения такая цена сверяется только с валютами той же
  семьи и никогда не считается SAR молча;
* арабский ключ сравнения: ة→ه, ى→ي, персидские ی/ک — как ي/ك (дубли title и
  description, title против H1, почти-дубли, интент ключа), показ не меняется;
* даты по хиджре против григорианских дат датасета, табличный календарь, ±1 день;
* `bidi-control` — невидимые знаки направления письма в title, description и адресе;
* одна реализация намерения запроса: метки обеих обёрток прежние;
* slug: транслитерация и родное письмо — только по выбору, по умолчанию байт в байт прежний.
"""

import os
import shutil
import sys
import tempfile
import unittest
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401,E402  — закрепляет русский язык вывода
import nonetwork  # noqa: F401,E402  — запрещает тестам выход в сеть

from indexgap import (  # noqa: E402
    checks, content, core, facts, generate, hijri, intent, pagetypes, signals)

SITE = "https://site.example"


def html(lang, title, body, head="", description=""):
    meta = f'<meta name="description" content="{description}">' if description else ""
    return (f'<!doctype html><html lang="{lang}" dir="rtl"><head><meta charset="utf-8">'
            f"<title>{title}</title>{meta}{head}</head><body><main><h1>{title}</h1>"
            f"<p>{body}</p></main></body></html>")


class Site(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="indexgap-scripts-")
        self.addCleanup(shutil.rmtree, self.root, True)

    def write(self, rel, text):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def pages(self):
        return core.load_pages(self.root, SITE)[0]

    def facts_of(self, body, row, lang="ar", head="", cfg=None):
        self.write("a/index.html", html(lang, "رسوم التأشيرة", body, head))
        page = self.pages()[0]
        issues = content.check_facts([page], {page.url: row}, [row], cfg)
        return {code: message for _, _, code, message in issues}


# ── риал, динар, дирхам, фунт ────────────────────────────────────────────────


class AmbiguousCurrency(Site):
    def test_bare_words_are_families_not_saudi_riyal(self):
        for word, family in (("ريال", "RIYAL"), ("ريالات", "RIYAL"), ("riyals", "RIYAL"),
                             ("﷼", "RIYAL"), ("دينار", "DINAR"), ("درهم", "DIRHAM"),
                             ("dirhams", "DIRHAM"), ("جنيه", "JUNAYH")):
            with self.subTest(word=word):
                self.assertEqual(facts._kind(word), family)
        # Явные коды и знаки — по-прежнему своя валюта.
        for unit, code in (("ر.س", "SAR"), ("ر.ق", "QAR"), ("ر.ع", "OMR"), ("QAR", "QAR")):
            with self.subTest(unit=unit):
                self.assertEqual(facts._kind(unit), code)

    def test_same_currency(self):
        self.assertTrue(facts.same_currency("RIYAL", "QAR"))
        self.assertTrue(facts.same_currency("RIYAL", "SAR"))
        self.assertFalse(facts.same_currency("RIYAL", "USD"))
        self.assertFalse(facts.same_currency("SAR", "QAR"))
        self.assertFalse(facts.same_currency("RIYAL", "DINAR"))
        self.assertTrue(facts.same_currency("DINAR", "KWD"))
        self.assertTrue(facts.same_currency("JUNAYH", "EGP"))

    def test_context_order(self):
        self.write("a/index.html", html("ar-QA", "رسوم", "الرسوم 100 ريال"))
        self.write("b/index.html", html("ar", "رسوم", "الرسوم 100 ريال قطري"))
        self.write("c/index.html", html("ar", "رسوم", "الرسوم 100 ريال",
                                        head=f'<link rel="alternate" hreflang="ar-OM" href="{SITE}/c/">'))
        self.write("d/index.html", html("ar", "رسوم", "الرسوم 100 ريال"))
        self.write("e/index.html", html("ar-SA", "رسوم", "الرسوم 100 ريال أو 50 ر.ق"))
        self.write("f/index.html", html("ar", "رسوم", "الرسوم 100 ريال أو 50 ر.ق أو 60 ر.س"))
        pages = self.pages()
        got = {p.url[len(SITE):]: facts.currency_context(p).get("RIYAL") for p in pages}
        self.assertEqual(got["/a/"], "QAR")          # регион lang
        self.assertEqual(got["/b/"], "QAR")          # прилагательное рядом
        self.assertEqual(got["/c/"], "OMR")          # регион hreflang самой страницы
        self.assertIsNone(got["/d/"])                # не уточнено
        self.assertEqual(got["/e/"], "QAR")          # явный знак сильнее lang
        self.assertIsNone(got["/f/"])                # две валюты семьи — не уточнение
        page_d = [p for p in pages if p.url.endswith("/d/")][0]
        self.assertEqual(facts.currency_context(page_d, ["YE"]).get("RIYAL"), "YER")
        self.assertIsNone(facts.currency_context(page_d, ["SA", "QA"]).get("RIYAL"))

    def test_unresolved_riyal_is_compared_only_with_riyal_rows(self):
        for value in ("100 SAR", "QAR 100", "100 OMR"):
            with self.subTest(value=value):
                found = self.facts_of("الرسوم 100 ريال للبالغين.", {"k": "a", "fee": value})
                self.assertNotIn("unsupported-number", found)
        found = self.facts_of("الرسوم 100 ريال للبالغين.", {"k": "a", "fee": "100 USD"})
        self.assertIn("unsupported-number", found)

    def test_resolved_riyal_is_not_silently_saudi(self):
        # Катарская страница: «ريال» — QAR, и `SAR 100` в строке его не поддерживает.
        found = self.facts_of("الرسوم 100 ريال للبالغين.", {"k": "a", "fee": "100 SAR"}, lang="ar-QA")
        self.assertIn("unsupported-number", found)
        found = self.facts_of("الرسوم 100 ريال للبالغين.", {"k": "a", "fee": "100 QAR"}, lang="ar-QA")
        self.assertNotIn("unsupported-number", found)

    def test_market_from_config(self):
        found = self.facts_of("الرسوم 100 ريال للبالغين.", {"k": "a", "fee": "100 SAR"},
                              cfg={"markets": ["OM"]})
        self.assertIn("unsupported-number", found)
        found = self.facts_of("الرسوم 100 ريال للبالغين.", {"k": "a", "fee": "100 OMR"},
                              cfg={"markets": ["OM"]})
        self.assertNotIn("unsupported-number", found)

    def test_run_reads_markets_from_indexgap_json(self):
        self.write("indexgap.json", '{"markets": ["QA"]}')
        self.write("a/index.html", html("ar", "رسوم التأشيرة", "الرسوم 100 ريال للبالغين."))
        row = {"keyword": "a", "fee": "100 SAR"}
        result = content.run(self.pages(), [row], "keyword", self.root)
        self.assertIn("unsupported-number", [i[2] for i in result["issues"]])

    def test_explicit_codes_of_one_family_are_different_currencies(self):
        found = self.facts_of("الرسوم 100 ر.ق للبالغين.", {"k": "a", "fee": "100 SAR"})
        self.assertIn("unsupported-number", found)

    def test_dinar_dirham_and_pound_follow_the_same_rule(self):
        cases = (("الرسوم 30 دينار", "30 KWD", "ar-KW", "30 JOD"),
                 ("الرسوم 30 درهم", "30 MAD", "ar-MA", "30 AED"),
                 ("الرسوم 30 جنيه", "30 SDG", "ar-SD", "30 EGP"))
        for body, own, lang, other in cases:
            with self.subTest(body=body):
                self.assertNotIn("unsupported-number", self.facts_of(body, {"k": "a", "fee": own}))
                self.assertNotIn("unsupported-number", self.facts_of(body, {"k": "a", "fee": other}))
                self.assertNotIn("unsupported-number",
                                 self.facts_of(body, {"k": "a", "fee": own}, lang=lang))
                self.assertIn("unsupported-number",
                              self.facts_of(body, {"k": "a", "fee": other}, lang=lang))

    def test_translation_riyal_meets_the_one_riyal_of_the_original(self):
        def cluster(slug, en, ar, ar_lang="ar"):
            links = (f'<link rel="alternate" hreflang="en" href="{SITE}/en/{slug}/">'
                     f'<link rel="alternate" hreflang="{ar_lang}" href="{SITE}/ar/{slug}/">')
            self.write(f"en/{slug}/index.html", html("en", "Fees", en, links))
            self.write(f"ar/{slug}/index.html", html(ar_lang, "رسوم", ar, links))
        cluster("same", "The fee is SAR 100.", "الرسوم 100 ريال.")
        cluster("drift", "The fee is SAR 100.", "الرسوم 150 ريال.")
        cluster("qatar", "The fee is SAR 100.", "الرسوم 150 ريال.", ar_lang="ar-QA")
        got = sorted(i[1][len(SITE):] for i in facts.drift(self.pages()))
        # На катарской версии риал — QAR: другая валюта, сравнивать не с чем.
        self.assertEqual(got, ["/ar/drift/"])


# ── арабский ключ сравнения ──────────────────────────────────────────────────


class ArabicKeys(Site):
    def test_fold_letters(self):
        self.assertEqual(core.fold_arabic("رحلة إلى مكة"), core.fold_arabic("رحله الى مكه"))
        self.assertEqual(core.fold_arabic("على"), core.fold_arabic("علي"))
        # Персидские и урду ی и ک — арабские ي и ك.
        self.assertEqual(core.fold_arabic("کتاب فارسی"), core.fold_arabic("كتاب فارسي"))
        self.assertEqual(core.fold_arabic("Straße"), "Straße")

    def test_duplicate_titles_and_descriptions(self):
        self.write("a/index.html", html("ar", "رحلة إلى مكة المكرمة", "نص أ " * 40,
                                        description="دليل رحلة إلى مكة المكرمة للمعتمرين"))
        self.write("b/index.html", html("ar", "رحله الى مكه المكرمه", "نص ب " * 40,
                                        description="دليل رحله الى مكه المكرمه للمعتمرين"))
        codes = [i[2] for i in checks.technical_issues(self.pages())]
        self.assertEqual(codes.count("duplicate-title"), 2)
        self.assertEqual(codes.count("duplicate-description"), 2)

    def test_persian_letters_in_duplicate_titles(self):
        self.write("a/index.html", html("fa", "کتاب فارسی برای کودکان", "متن الف " * 40))
        self.write("b/index.html", html("fa", "كتاب فارسي براي كودكان", "متن ب " * 40))
        codes = [i[2] for i in checks.technical_issues(self.pages())]
        self.assertEqual(codes.count("duplicate-title"), 2)

    def test_title_and_h1_words(self):
        self.assertEqual(signals._words("مدرسة على"), signals._words("مدرسه علي"))

    def test_near_duplicate_word_ids(self):
        self.assertEqual(checks._word_ids(["رحلة", "مكة"]), checks._word_ids(["رحله", "مكه"]))
        self.assertNotEqual(checks._word_ids(["رحلة"]), checks._word_ids(["رحلات"]))

    def test_intent_key(self):
        self.assertEqual(generate.intent_key("رحلة دبي"), generate.intent_key("رحله دبي"))
        self.assertEqual(generate.intent_key("فندق على البحر"), generate.intent_key("فندق علي البحر"))

    def test_displayed_title_is_untouched(self):
        self.write("a/index.html", html("ar", "رحلة إلى مكة", "نص " * 40))
        self.assertEqual(self.pages()[0].title, "رحلة إلى مكة")


# ── хиджра ───────────────────────────────────────────────────────────────────


class Hijri(Site):
    def test_kuwaiti_algorithm(self):
        # Сверено с календарём Умм аль-Кура: табличная дата отличается не больше чем на день.
        for (y, m, d), want in (((1447, 9, 1), date(2026, 2, 18)),
                                ((1445, 9, 1), date(2024, 3, 11)),
                                ((1447, 1, 1), date(2025, 6, 26)),
                                ((1446, 10, 1), date(2025, 3, 30))):
            with self.subTest(hijri=(y, m, d)):
                got = hijri.to_gregorian(y, m, d)
                self.assertLessEqual(abs((got - want).days), hijri.TOLERANCE_DAYS)
        self.assertIsNone(hijri.to_gregorian(1, 1, 1))          # вне уверенного диапазона
        self.assertIsNone(hijri.to_gregorian(1447, 2, 30))      # в табличном сафаре 29 дней

    def test_dates_in_text(self):
        found = hijri.dates_in("آخر موعد 15 رمضان 1447 هـ ثم 15/9/1447 هـ و 1447/09/15 هـ")
        self.assertEqual([d[3] for d in found], [date(2026, 3, 4)] * 3)
        # Двусмысленный месяц и дата числами без отметки хиджры — не пересчитываются.
        self.assertEqual(hijri.dates_in("في 3 ربيع 1447 هـ و 15/9/1447"), [])

    def test_hijri_date_against_the_row(self):
        row = {"keyword": "a", "deadline": "2026-03-05"}
        for text, wrong in (("آخر موعد للتقديم 15 رمضان 1447 هـ.", False),     # 04.03, ±1
                            ("آخر موعد للتقديم ١٦ رمضان ١٤٤٧ هـ.", False),     # 05.03
                            ("آخر موعد للتقديم 17 رمضان 1447 هـ.", False),     # 06.03, ±1
                            ("آخر موعد للتقديم 20 رمضان 1447 هـ.", True),
                            ("آخر موعد للتقديم 20 ربيع 1447 هـ.", False)):     # неуверенно
            with self.subTest(text=text):
                got = content._wrong_dates(text, row, {}, 2026)
                self.assertEqual(bool(got), wrong, got)
        got = content._wrong_dates("آخر موعد للتقديم 20 رمضان 1447 هـ.", row, {}, 2026)
        self.assertEqual(list(got.values()), ["2026-03-05"])
        self.assertIn("2026-03-09", list(got)[0])

    def test_unbound_hijri_date_is_not_reported(self):
        row = {"keyword": "a", "deadline": "2026-03-05"}
        self.assertEqual(content._wrong_dates("نشر في 20 رمضان 1447 هـ.", row, {}, 2026), {})

    def test_check_facts_lists_it_for_review(self):
        found = self.facts_of("آخر موعد للتقديم 20 رمضان 1447 هـ.",
                              {"keyword": "a", "deadline": "2026-03-05"})
        self.assertIn("2026-03-05", found.get("check-by-eye", ""))
        self.assertNotIn("unsupported-number", found)


# ── знаки направления письма ─────────────────────────────────────────────────


class Bidi(Site):
    def codes(self):
        return {i[1][len(SITE):]: i[3] for i in checks.technical_issues(self.pages())
                if i[2] == "bidi-control"}

    def test_title_description_and_slug(self):
        self.write("a/index.html", html("ar", "فنادق ‏دبي", "نص " * 40))
        self.write("b/index.html", html("ar", "فنادق مكة", "نص " * 40,
                                        description="دليل ‫الفنادق‬ في مكة"))
        self.write("c⁧x/index.html", html("ar", "فنادق المدينة", "نص " * 40))
        self.write("d/index.html", html("ar", "فنادق جدة", "نص " * 40))
        got = self.codes()
        self.assertIn("U+200F", got["/a/"])
        self.assertIn("title", got["/a/"])
        self.assertIn("meta description", got["/b/"])
        self.assertIn("U+202B", got["/b/"])
        self.assertTrue(any(k.startswith("/c") for k in got), got)
        self.assertNotIn("/d/", got)

    def test_entity_in_head_is_found(self):
        self.write("a/index.html", html("he", "מלונות &rlm;תל אביב", "טקסט " * 40))
        self.assertIn("U+200F", self.codes()["/a/"])

    def test_registered(self):
        from indexgap import findings
        found = findings.get("bidi-control")
        self.assertEqual(found.family, "head")
        self.assertTrue(found.help and found.fix)
        self.assertLess(checks.weight("bidi-control"), checks.DEFAULT_WEIGHT)


# ── намерение запроса ────────────────────────────────────────────────────────

# Метки до объединения (2.3.0): запрос, generate.query_intent, pagetypes.query_intent.
BEFORE = [
    ('buy plumbing tools', 'transactional', 'transactional'),
    ('plumber price austin', 'transactional', 'pricing'),
    ('emergency plumber near me', 'transactional', ''),
    ('купить визу в таиланд', 'transactional', 'transactional'),
    ('best plumbers in austin', 'commercial', 'best'),
    ('pex vs copper pipes', 'commercial', 'comparison'),
    ('how to fix a leaking tap', 'informational', 'howto'),
    ('что такое виза по прибытии', 'informational', 'informational'),
    ('plumbing austin', '', ''),
    ('bestiary of austin', '', ''),
    ('как оформить визу', 'informational', 'transactional'),
    ('book a hotel in paris', 'transactional', ''),
    ('how to book a flight', 'informational', 'howto'),
    ('price of gold', 'commercial', 'pricing'),
    ('top 10 plumbers austin', 'commercial', 'best'),
    ('vs code', '', 'comparison'),
    ('vs code vs sublime', 'commercial', 'comparison'),
    ('снять квартиру в сочи', 'transactional', ''),
    ('lumenly pricing', 'transactional', 'pricing'),
    ('lumenly vs acme', 'commercial', 'comparison'),
    ('acme alternatives', 'commercial', 'alternatives'),
    ('lumenly login', '', 'navigational'),
    ('lumenly 设置', '', 'howto'),
    ('what is product analytics', 'informational', 'informational'),
    ('analytics for agencies', '', 'usecase'),
    ('lumenly integrations', '', 'integrations'),
    ('invoice template', '', 'templates'),
    ('best crm for startups', 'commercial', 'best'),
    ('how to set up alerts', 'informational', 'howto'),
    ('lumenly', '', ''),
    ('', '', ''),
    ('  ', '', ''),
    ('TOP 10 CRM', 'commercial', 'best'),
    ('İstanbul hotels price', 'transactional', 'pricing'),
    ('كيف أحجز فندق', '', ''),
    ('سعر التأشيرة', '', ''),
    ('أفضل فندق في دبي', '', ''),
    ('wie funktioniert lumenly', '', 'howto'),
    ('cómo exportar datos', '', 'howto'),
    ('lumenly とは', '', 'informational'),
    ('free trial crm', '', 'transactional'),
    ('crm reviews', 'commercial', ''),
    ('cheap flights', 'transactional', ''),
    ('дешёвые билеты в сочи', 'transactional', ''),
    ('аналоги фотошопа', 'commercial', 'alternatives'),
    ('что лучше', 'commercial', 'best'),
    ('get a quote for roofing', 'transactional', 'usecase'),
    ('order of operations', '', 'transactional'),
    ('tank top', '', ''),
    ('slack integration', '', 'integrations'),
]


class Intent(unittest.TestCase):
    def test_both_wrappers_keep_their_labels(self):
        for query, funnel, page in BEFORE:
            with self.subTest(query=query):
                self.assertEqual(generate.query_intent(query), funnel)
                self.assertEqual(pagetypes.query_intent(query), page)

    def test_one_engine(self):
        for query, funnel, page in BEFORE:
            self.assertEqual(intent.query_intent(query, "funnel"), funnel)
            self.assertEqual(intent.query_intent(query, "page"), page)
        with self.assertRaises(ValueError):
            intent.query_intent("x", "other")

    def test_no_second_copy_of_the_rules(self):
        for module in (generate, pagetypes):
            self.assertFalse(hasattr(module, "_BUY_RE") or hasattr(module, "_INTENT_RE"), module)


# ── slug ─────────────────────────────────────────────────────────────────────

# Slug 2.3.0 по умолчанию: должен остаться байт в байт.
SLUGS_BEFORE = [
    ("Москва отели", "moskva-oteli"),
    ("Αθήνα ξενοδοχεία", "p-605797d727"),
    ("თბილისი", "p-07afd6fc09"),
    ("Երևան", "p-ae4824fabd"),
    ("فنادق دبي", "p-b10b923491"),
    ("東京 ホテル", "p-e915fa93a7"),
    ("โรงแรม กรุงเทพ", "p-d42da2ef9c"),
    ("서울 호텔", "p-f159cec326"),
    ("Berlin Hotels", "berlin-hotels"),
    ("", ""),
    ("Ünïcödé Straße", "unicode-strasse"),
    ("Київ готелі", "kiyiv-goteli"),
    ("Łódź tromsø", "lodz-tromso"),
    ("c++ course", "c-course"),
    ("Dubai دبي hotels", "dubai-hotels"),
    ("x" * 200, "x" * 73 + "-28d0d9"),
    ("Ђак қала", "djak-qala"),
    ("  spaced  out  ", "spaced-out"),
    ("İstanbul otel", "istanbul-otel"),
]


class Slugs(Site):
    def test_default_is_byte_identical(self):
        for value, want in SLUGS_BEFORE:
            with self.subTest(value=value):
                self.assertEqual(generate.slugify(value).encode("utf-8"), want.encode("utf-8"))
                self.assertEqual(generate.slugify(value, transliterate=False, native=False), want)

    def test_transliterate(self):
        for value, want in (("Αθήνα ξενοδοχεία", "athina-xenodocheia"), ("თბილისი", "tbilisi"),
                            ("Երևան", "erevan"), ("Москва отели", "moskva-oteli"),
                            ("ΘΕΣΣΑΛΟΝΊΚΗ", "thessaloniki")):
            with self.subTest(value=value):
                self.assertEqual(generate.slugify(value, transliterate=True), want)
        self.assertTrue(generate.slugify("東京", transliterate=True).startswith("p-"))

    def test_native(self):
        from urllib.parse import quote
        self.assertEqual(generate.slugify("فنادق دبي ٢٠٢٦", native=True), "فنادق-دبي-2026")
        self.assertEqual(generate.slugify("東京 ホテル", native=True), "東京-ホテル")
        self.assertEqual(generate.slugify("โรงแรม กรุงเทพ", native=True), "โรงแรม-กรุงเทพ")
        self.assertEqual(generate.slugify("فُنْدُق", native=True), "فندق")
        self.assertEqual(generate.slugify("Dubai دبي", native=True), "dubai-دبي")
        self.assertEqual(quote(generate.slugify("دبي", native=True)), "%D8%AF%D8%A8%D9%8A")
        self.assertTrue(generate.slugify("Αθήνα", native=True).startswith("p-"))

    def test_options_from_indexgap_json(self):
        cwd = os.getcwd()
        self.addCleanup(os.chdir, cwd)
        os.chdir(self.root)
        self.assertEqual(generate.slug_options(), {})
        self.write("indexgap.json", '{"slug": {"transliterate": true, "native": "yes"}}')
        self.assertEqual(generate.slug_options(), {"transliterate": True})
        rows = [{"keyword": "Αθήνα"}, {"keyword": "東京"}]
        audit = generate.audit_dataset(rows, ["keyword"], "keyword")
        self.assertEqual([s for _i, _k, s, _r in audit["keep"]], ["athina", generate.slugify("東京")])
        audit = generate.audit_dataset(rows, ["keyword"], "keyword", {"slug": {"native": True}})
        self.assertEqual([s for _i, _k, s, _r in audit["keep"]], [generate.slugify("Αθήνα"), "東京"])
        self.assertEqual(generate.slug_options({"slug": None}), {})

    def test_slug_is_a_known_config_key(self):
        from indexgap import settings
        self.assertEqual(settings.unknown_keys({"_user_keys": ["slug"]}), [])

    def test_native_slug_matches_its_row(self):
        self.write("فنادق-دبي/index.html", html("ar", "فنادق", "الرسوم 100 دولار."))
        rows = [{"keyword": "فنادق دبي", "fee": "100 USD"}]
        found = content.match_rows(self.pages(), rows, "keyword", self.root, {"slug": {"native": True}})
        self.assertEqual(len(found["matched"]), 1)


if __name__ == "__main__":
    unittest.main()
