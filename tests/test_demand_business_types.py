# -*- coding: utf-8 -*-
"""
2.0, типы бизнеса: профили saas, ecommerce, local, media, marketplace, app,
devtools, ymyl; покрытие типов страниц (`check --profile`), находки
`pagetype-missing`, `pricing-opaque`, `comparison-unnamed`,
`product-markup-missing`, `discover-image-preview`, `localbusiness-missing`,
`app-store-link-missing`, `app-banner-missing`; намерения запросов и «спрос без
страницы» в `ctr-gap`; справочники page_types.json и surfaces.json.

Сайты вымышленные (Lumenly, Keystone, Gatehouse на .example). Сеть выключена.
"""

import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода
import nonetwork  # noqa: F401

from indexgap import cli, findings, i18n, pagetypes, profiles, refdata, repair, report
from indexgap.core import Page, SourceError

SITE = "https://lumenly.example"
FILL = " ".join(["Lumenly helps teams read their product data every day with clear "
                 "dashboards, alerts and short summaries for every role."] * 6)
NEW = ("saas", "ecommerce", "local", "media", "marketplace", "app", "devtools", "ymyl")


def run(*argv):
    out = io.StringIO()
    argv = list(argv)
    if "--lang" not in argv:
        argv += ["--lang", "ru"]
    with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", out):
        try:
            code = cli.main(argv)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue()


def html(title, h1, body="", head="", lang="en", ld=None, robots=""):
    blocks = "".join(f'<script type="application/ld+json">{json.dumps(item)}</script>'
                     for item in (ld or ()))
    meta = f'<meta name="robots" content="{robots}">' if robots else ""
    return (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title}</title><meta name="description" content="{title} — Lumenly">'
            f'{meta}{head}{blocks}</head><body><main><h1>{h1}</h1><p>{FILL}</p>{body}'
            f'<a href="/">Home</a></main></body></html>')


def page(url, title="Lumenly", h1="Lumenly", raw="", jsonld=(), text=FILL, robots=""):
    return Page(path="x.html", url=SITE + url, title=title, text=text, raw=raw,
                headings=[(1, h1)], jsonld=[json.dumps(x) for x in jsonld], robots=robots)


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-20biz-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.site = os.path.join(self.dir, "public")
        os.makedirs(self.site)

    def put(self, url, data):
        path = os.path.join(self.site, url.strip("/"), "index.html")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(data)

    def build(self, pages: dict):
        links = "".join(f'<a href="{u}">{u}</a>' for u in pages if u != "/")
        home = pages.get("/") or html("Lumenly", "Lumenly")
        self.put("/", home.replace("</main>", links + "</main>"))
        for url, data in pages.items():
            if url != "/":
                self.put(url, data)

    def check(self, profile, *extra):
        out_html = os.path.join(self.dir, "out.html")
        code, out = run("check", self.site, "--site", SITE, "--profile", profile,
                        "--out", out_html, *extra)
        self.assertIn(code, (0, 1), out)
        with open(os.path.join(self.dir, "out.json"), encoding="utf-8") as fh:
            return json.load(fh), out

    def codes(self, data, code):
        return [i for i in data["issues"] if i["code"] == code]


# ── справочники и профили ───────────────────────────────────────────────────

class TestReference(unittest.TestCase):
    def test_page_types_data_is_dated_and_bilingual(self):
        data = refdata.load("page_types.json")
        self.assertTrue(data["source"] and data["date"])
        for type_id, entry in pagetypes.types().items():
            with self.subTest(type_id=type_id):
                self.assertEqual(set(entry["title"]), {"ru", "en"})
                self.assertTrue(entry["url"])
                self.assertEqual(len(entry["url"]), len(set(entry["url"])), type_id)
        for intent_id, entry in pagetypes.intents().items():
            with self.subTest(intent_id=intent_id):
                re.compile(entry["re"])
                for served in entry["served_by"]:
                    self.assertIn(served, pagetypes.types())

    def test_pricing_words_in_eleven_languages(self):
        words = set(pagetypes.types()["pricing"]["url"])
        for lang, word in (("en", "pricing"), ("ru", "цены"), ("de", "preise"),
                           ("fr", "tarifs"), ("es", "precios"), ("pt", "preços"),
                           ("it", "prezzi"), ("tr", "fiyatlar"), ("ja", "料金"),
                           ("zh", "价格"), ("ko", "가격")):
            with self.subTest(lang=lang):
                self.assertIn(word, words)

    def test_surfaces_reference_names_sources_and_status(self):
        data = refdata.load("surfaces.json")
        self.assertTrue(data["source"] and data["date"])
        ids = {s["id"] for s in data["surfaces"]}
        for want in ("discover", "news", "images", "shopping", "jobs", "video", "app-stores",
                     "marketplaces", "forums", "social-search", "reviews", "wikipedia",
                     "devtools", "newsletters", "affiliates", "product-hunt"):
            self.assertIn(want, ids)
        for surface in data["surfaces"]:
            with self.subTest(surface=surface["id"]):
                self.assertIn(surface["status"], ("covered", "added", "pending", "out-of-scope"))
                for source in surface["sources"]:
                    self.assertTrue(source["url"].startswith("https://"))
                    self.assertIn(source["seen"], ("read", "snippet"))
                if surface["status"] == "out-of-scope":
                    self.assertTrue(surface.get("out_of_scope") or surface.get("site"))
                for code in re.split(r",\s*", surface.get("finding", "")):
                    if code:
                        self.assertIn(code, findings.FINDINGS)

    def test_new_profiles_expect_known_page_types(self):
        for name in NEW:
            with self.subTest(profile=name):
                profile = profiles.get(name)
                self.assertTrue(profile["page_types"])
                self.assertIn("warning", profile["page_types"].values())
                for type_id, level in profile["page_types"].items():
                    self.assertIn(type_id, pagetypes.types())
                    self.assertIn(level, ("warning", "info"))
                applied = profiles.apply({}, name)
                self.assertEqual(applied["_page_types"], profile["page_types"])
                self.assertEqual(applied["_config_notes"], [])

    def test_old_profiles_unchanged_and_without_page_types(self):
        for name in ("catalog", "events", "ugc"):
            with self.subTest(profile=name):
                self.assertNotIn("page_types", profiles.get(name))
                self.assertEqual(profiles.apply({}, name)["_page_types"], {})
        self.assertEqual(profiles.get("catalog")["checks"]["thin_words"], 250)

    def test_saas_is_the_listed_successor_of_product(self):
        # `saas` — те же пороги, что у `product`, плюс типы страниц. `product`
        # работает как в 2.4 (тихий синоним), но в списке профилей его нет.
        saas = profiles.get("saas")
        product = profiles.get("product")
        self.assertEqual(saas["checks"]["thin_words"], 300)
        self.assertEqual(saas["aeo"], {"answer_min": 60, "answer_max": 280,
                                       "question_share": 0.35})
        self.assertEqual(saas["page_types"]["pricing"], "warning")
        for section in ("checks", "content", "aeo"):
            self.assertEqual(product[section], saas[section])
        self.assertNotIn("page_types", product)
        self.assertNotIn("product", profiles.PROFILES)
        with self.assertRaises(SourceError):
            profiles.get("no-such-profile")

    def test_every_new_code_is_registered(self):
        for code in pagetypes.CODES:
            with self.subTest(code=code):
                entry = findings.get(code)
                self.assertIsNotNone(entry)
                self.assertEqual(entry.family, "business")
                self.assertTrue(entry.help and entry.fix)
                self.assertIn(code, report.CODE_HELP)
        for code in ("pagetype-missing", "localbusiness-missing", "app-store-link-missing",
                     "app-banner-missing"):
            self.assertIn(code, repair.SITE_LEVEL)

    def test_profiles_command_lists_business_profiles(self):
        code, out = run("profiles")
        self.assertEqual(code, 0)
        for name in NEW:
            self.assertIn(f"  {name}  —", out)
        self.assertIn("типы страниц: pricing!", out)

    def test_profiles_command_in_english_has_no_cyrillic(self):
        code, out = run("profiles", "--lang", "en")
        self.assertEqual(code, 0)
        self.assertIn("page types: pricing!", out)
        self.assertNotRegex(out, "[А-Яа-яЁё]")

    def test_unknown_profile_lists_the_new_ones(self):
        code, out = run("check", ".", "--site", SITE, "--profile", "fintech")
        self.assertNotEqual(code, 0)
        self.assertIn("saas", out)


# ── классификация страниц ───────────────────────────────────────────────────

class TestClassify(unittest.TestCase):
    CASES = [
        ("/pricing/", {}, "pricing"),
        ("/de/preise/", {}, "pricing"),
        ("/ru/тарифы/", {}, "pricing"),
        ("/fr/tarifs/", {}, "pricing"),
        ("/es/precios/", {}, "pricing"),
        ("/pt/precos/", {}, "pricing"),
        ("/it/prezzi/", {}, "pricing"),
        ("/tr/fiyatlar/", {}, "pricing"),
        ("/ja/料金/", {}, "pricing"),
        ("/zh/价格/", {}, "pricing"),
        ("/ko/가격/", {}, "pricing"),
        ("/pricing-faq/", {}, "faq"),
        ("/lumenly-vs-keystone/", {}, "comparison"),
        ("/keystone-alternatives/", {}, "comparison"),
        ("/alternatives-to-keystone/", {}, "comparison"),
        ("/de/vergleich/", {}, "comparison"),
        ("/ru/сравнение/", {}, "comparison"),
        ("/blog/lumenly-vs-keystone/", {}, "comparison"),
        ("/page/", {"title": "Lumenly vs Keystone"}, "comparison"),
        ("/page/", {"h1": "Альтернативы Keystone"}, "comparison"),
        ("/integrations/slack/", {}, "integrations"),
        ("/fr/integrations/", {}, "integrations"),
        ("/use-cases/agencies/", {}, "usecase"),
        ("/es/soluciones/", {}, "usecase"),
        ("/docs/start/", {}, "docs"),
        ("/de/hilfe/", {}, "docs"),
        ("/api-reference/", {}, "api"),
        ("/changelog/", {}, "changelog"),
        ("/ja/リリースノート/", {}, "changelog"),
        ("/blog/", {}, "article"),
        ("/blog/how-we-build/", {}, "article"),
        ("/ko/블로그/글/", {}, "article"),
        ("/features/", {}, "feature"),
        ("/customers/", {}, "casestudy"),
        ("/security/", {}, "trust"),
        ("/about/", {}, "about"),
        ("/it/chi-siamo/", {}, "about"),
        ("/contact/", {}, "contact"),
        ("/pt/contato/", {}, "contact"),
        ("/careers/", {}, "careers"),
        ("/privacy-policy/", {}, "legal"),
        ("/de/impressum/", {}, "legal"),
        ("/products/lamp/", {}, "product"),
        ("/collections/lamps/", {}, "category"),
        ("/shipping/", {}, "policy"),
        ("/tr/iade/", {}, "policy"),
        ("/services/plumbing/", {}, "service"),
        ("/locations/", {}, "location"),
        ("/authors/anna/", {}, "author"),
        ("/editorial-policy/", {}, "editorial"),
        ("/faq/", {}, "faq"),
        ("/reviews/", {}, "reviews"),
        ("/download/", {}, "download"),
        ("/templates/", {}, "templates"),
        ("/x/", {"jsonld": [{"@type": "BlogPosting", "headline": "x"}]}, "article"),
        ("/x/", {"jsonld": [{"@type": "Product", "name": "Lamp"}]}, "product"),
        ("/x/", {"jsonld": [{"@graph": [{"@type": "FAQPage"}]}]}, "faq"),
        ("/x/", {"jsonld": [{"@type": "JobPosting", "title": "Engineer"}]}, "careers"),
        ("/x/", {"jsonld": [{"@type": "Plumber", "name": "Gatehouse"}]}, "location"),
        ("/x/", {"raw": '<button>Add to cart</button>', "text": FILL + " Price $29"}, "product"),
        ("/x/", {"raw": '<button>В корзину</button>', "text": FILL + " Цена 1 990 ₽"}, "product"),
    ]
    NOT = [
        ("/blog/pricing-strategy/", "pricing"),
        ("/blog/our-api-story/", "api"),
        ("/products/", "product"),
        ("/how-we-work/", "pricing"),
        ("/", "pricing"),
        ("/x/", "product"),
        ("/research/", "docs"),
        ("/de/", "legal"),
    ]

    def test_types_by_address_markup_and_heading(self):
        for url, extra, want in self.CASES:
            with self.subTest(url=url, want=want):
                kwargs = dict(extra)
                self.assertIn(want, pagetypes.classify(page(url, **kwargs)))

    def test_not_these_types(self):
        for url, unwanted in self.NOT:
            with self.subTest(url=url, unwanted=unwanted):
                self.assertNotIn(unwanted, pagetypes.classify(page(url)))

    def test_a_billing_period_without_a_number_is_not_a_price(self):
        for text, want in (("billed weekly", False), ("paid monthly", False),
                           ("$29", True), ("29 / mo", True), ("490 в месяц", True),
                           ("Цена 1 990 ₽", True), ("49,90 €", True)):
            with self.subTest(text=text):
                self.assertEqual(pagetypes.has_price(text), want)

    def test_cart_without_price_is_not_a_product(self):
        got = pagetypes.classify(page("/x/", raw="<button>Add to cart</button>"))
        self.assertNotIn("product", got)

    def test_subdomain_links_count_as_page_types(self):
        raw = ('<a href="https://docs.lumenly.example/start">Docs</a>'
               '<a href="https://blog.lumenly.example/">Blog</a>'
               '<a href="https://docs.keystone.example/">rival docs</a>'
               '<a href="https://apps.apple.com/app/id123">iOS</a>')
        got = pagetypes.external_types([page("/", raw=raw)], SITE)
        self.assertEqual(set(got), {"docs", "article", "download"})

    def test_rival_words_skip_the_own_brand(self):
        own = {"lumenly", "example"}
        for url, want in (("/lumenly-vs-keystone/", [["keystone"]]),
                          ("/keystone-alternatives/", [["keystone"]]),
                          ("/alternatives-to-gate-house/", [["gate", "house"]]),
                          ("/vs/keystone/", [["keystone"]]),
                          ("/compare/", [])):
            with self.subTest(url=url):
                self.assertEqual(pagetypes._rival_words(page(url), own), want)


# ── покрытие типов страниц: check --profile ─────────────────────────────────

class TestCoverage(Base):
    def saas_site(self, **drop):
        pages = {
            "/pricing/": html("Lumenly pricing", "Pricing", "<p>Starter $29 per month.</p>",
                              ld=[{"@type": "Product", "name": "Lumenly",
                                   "offers": {"@type": "Offer", "price": "29",
                                              "priceCurrency": "USD"}}]),
            "/docs/": html("Lumenly docs", "Documentation"),
            "/features/": html("Lumenly features", "Features"),
            "/blog/hello/": html("Hello", "Hello", robots="max-image-preview:large"),
        }
        for url in drop.get("without", ()):
            pages.pop(url)
        pages.update(drop.get("extra", {}))
        self.build(pages)

    def test_complete_saas_has_no_warning_page_type(self):
        self.saas_site()
        data, out = self.check("saas")
        missing = self.codes(data, "pagetype-missing")
        self.assertFalse([i for i in missing if i["level"] == "warning"], missing)
        self.assertIn("Типы страниц: pricing 1, docs 1", out)
        self.assertTrue(data["coverage"]["pagetypes"])
        self.assertEqual(data["page_types"]["found"]["pricing"], 1)

    def test_missing_pricing_is_a_warning(self):
        self.saas_site(without=["/pricing/"])
        data, out = self.check("saas")
        warn = [i for i in self.codes(data, "pagetype-missing") if i["level"] == "warning"]
        self.assertEqual(len(warn), 1)
        self.assertIn("(pricing)", warn[0]["message"])
        self.assertEqual(warn[0]["url"], "")
        self.assertIn("нет: pricing", out)

    def test_info_types_are_info(self):
        self.saas_site()
        data, _ = self.check("saas")
        info = {re.search(r"\((\w+)\)", i["message"]).group(1)
                for i in self.codes(data, "pagetype-missing")}
        self.assertIn("integrations", info)
        self.assertIn("changelog", info)
        self.assertNotIn("feature", info)

    def test_closed_pricing_page_does_not_count(self):
        self.saas_site(extra={"/pricing/": html("Lumenly pricing", "Pricing",
                                                "<p>Starter $29.</p>", robots="noindex")})
        data, _ = self.check("saas")
        self.assertTrue(any("(pricing)" in i["message"] for i in self.codes(data, "pagetype-missing")))

    def test_docs_on_a_subdomain_count(self):
        self.saas_site(without=["/docs/"], extra={
            "/": html("Lumenly", "Lumenly", '<a href="https://docs.lumenly.example/">Docs</a>')})
        data, out = self.check("saas")
        self.assertFalse(any("(docs)" in i["message"] for i in self.codes(data, "pagetype-missing")))
        self.assertIn("docs ↗", out)

    def test_ignore_accepts_a_page_type(self):
        self.saas_site(without=["/pricing/"])
        with open(os.path.join(self.site, "indexgap.json"), "w", encoding="utf-8") as fh:
            json.dump({"site": SITE, "ignore": {"pagetype-missing": True}}, fh)
        data, _ = self.check("saas")
        self.assertFalse(self.codes(data, "pagetype-missing"))
        self.assertTrue(any(i["code"] == "pagetype-missing" for i in data["accepted"]))

    def test_catalog_profile_runs_no_page_type_check(self):
        self.saas_site(without=["/pricing/"])
        data, out = self.check("catalog")
        for code in pagetypes.CODES:
            self.assertFalse(self.codes(data, code), code)
        self.assertFalse(data["coverage"]["pagetypes"])
        self.assertNotIn("page_types", data)
        self.assertNotIn("Типы страниц", out)

    def test_baseline_with_profile_then_without_is_not_a_fix(self):
        self.saas_site(without=["/pricing/"])
        data, _ = self.check("saas")
        base = os.path.join(self.dir, "base.json")
        shutil.copyfile(os.path.join(self.dir, "out.json"), base)
        data, out = self.check("catalog", "--baseline", base)
        self.assertIn("pagetypes", data["baseline"]["checks_off"])
        self.assertFalse([i for i in data["baseline"]["fixed"] if i["code"] in pagetypes.CODES])

    def test_english_summary(self):
        self.saas_site(without=["/pricing/"])
        out_html = os.path.join(self.dir, "out.html")
        code, out = run("check", self.site, "--site", SITE, "--profile", "saas",
                        "--out", out_html, "--lang", "en")
        self.assertIn("Page types: docs 1", out)
        self.assertIn("missing: pricing", out)


class TestSaasPages(Base):
    def test_pricing_opaque(self):
        cases = [
            ("text only", "<p>Starter $29 per month.</p>", None, True),
            ("offer markup", "<p>Starter $29 per month.</p>",
             [{"@type": "Product", "name": "Starter",
               "offers": {"@type": "Offer", "price": 29, "priceCurrency": "USD"}}], False),
            ("aggregate offer", "<p>From €19 per month.</p>",
             [{"@type": "SoftwareApplication", "name": "Lumenly",
               "offers": {"@type": "AggregateOffer", "lowPrice": "19", "priceCurrency": "EUR"}}],
             False),
            ("microdata", '<div itemscope itemtype="https://schema.org/Offer"><span '
                          'itemprop="price" content="29">$29</span> per month</div>', None, False),
            ("no price at all", "<p>Talk to sales.</p>", None, False),
        ]
        for name, body, ld, want in cases:
            with self.subTest(case=name):
                shutil.rmtree(self.site)
                os.makedirs(self.site)
                self.build({"/pricing/": html("Lumenly pricing", "Pricing", body, ld=ld)})
                data, _ = self.check("saas")
                self.assertEqual(bool(self.codes(data, "pricing-opaque")), want)

    def test_no_price_is_price_not_text_not_pricing_opaque(self):
        self.build({"/pricing/": html("Lumenly pricing", "Pricing", "<p>Talk to sales.</p>")})
        data, _ = self.check("saas")
        self.assertTrue(self.codes(data, "price-not-text"))
        self.assertFalse(self.codes(data, "pricing-opaque"))

    def test_german_pricing_page(self):
        self.build({"/de/preise/": html("Lumenly Preise", "Preise", "<p>Starter 29 € pro Monat.</p>",
                                        lang="de")})
        data, _ = self.check("saas")
        self.assertEqual([i["url"] for i in self.codes(data, "pricing-opaque")],
                         [SITE + "/de/preise/"])

    def test_comparison_unnamed(self):
        cases = [
            ("/lumenly-vs-keystone/", "Lumenly compared", "How we compare", True),
            ("/lumenly-vs-keystone/", "Lumenly vs Keystone", "Lumenly vs Keystone", False),
            ("/lumenly-vs-keystone/", "Comparison", "Lumenly or Keystone?", False),
            ("/keystone-alternatives/", "Best tools", "Best tools for teams", True),
            ("/keystone-alternatives/", "Keystone alternatives", "Alternatives", False),
            ("/ru/альтернативы-keystone/", "Аналоги", "Чем заменить", True),
            ("/ru/альтернативы-keystone/", "Аналоги Keystone", "Чем заменить", False),
            ("/compare/", "Compare tools", "Compare", False),
            ("/vs/gatehouse/", "Lumenly comparison", "How we compare", True),
        ]
        for url, title, h1, want in cases:
            with self.subTest(url=url, title=title):
                shutil.rmtree(self.site)
                os.makedirs(self.site)
                self.build({url: html(title, h1)})
                data, _ = self.check("saas")
                found = self.codes(data, "comparison-unnamed")
                self.assertEqual(bool(found), want, found)
                if want:
                    self.assertNotIn("lumenly", found[0]["message"].lower().split("«")[1])

    def test_russian_alternatives_slug_without_name_in_head(self):
        self.build({"/keystone-аналоги/": html("Чем заменить", "Чем заменить", lang="ru")})
        data, _ = self.check("saas")
        self.assertTrue(self.codes(data, "comparison-unnamed"))


class TestEcommerce(Base):
    PRODUCT = {"@type": "Product", "name": "Lumenly lamp", "image": "https://lumenly.example/l.jpg"}

    def product(self, offers=None, extra=None):
        item = dict(self.PRODUCT)
        if offers is not None:
            item["offers"] = offers
        item.update(extra or {})
        return item

    def test_product_markup_cases(self):
        full = {"@type": "Offer", "price": "49.00", "priceCurrency": "EUR",
                "availability": "https://schema.org/InStock"}
        cases = [
            ("no markup", None, "warning", None),
            ("product without offers", [self.product()], "info", "offers"),
            ("offers without currency",
             [self.product({"@type": "Offer", "price": "49", "availability": "InStock"})],
             "info", "priceCurrency"),
            ("offers without availability",
             [self.product({"@type": "Offer", "price": 49, "priceCurrency": "EUR"})],
             "info", "availability"),
            ("price in priceSpecification",
             [self.product({"@type": "Offer", "availability": "InStock", "priceSpecification":
                            {"price": 49, "priceCurrency": "EUR"}})], None, None),
            ("complete", [self.product(full)], None, None),
            ("complete in graph", [{"@graph": [self.product([full])]}], None, None),
            ("rating only", [self.product(extra={"aggregateRating": {"ratingValue": 4.5,
                                                                     "reviewCount": 9}})],
             "info", "offers.price"),
        ]
        for name, ld, level, word in cases:
            with self.subTest(case=name):
                shutil.rmtree(self.site)
                os.makedirs(self.site)
                self.build({"/products/lamp/": html("Lumenly lamp", "Lamp",
                                                    "<p>Price €49.</p>", ld=ld)})
                data, _ = self.check("ecommerce")
                found = self.codes(data, "product-markup-missing")
                if level is None:
                    self.assertFalse(found, found)
                else:
                    self.assertEqual([i["level"] for i in found], [level])
                    if word:
                        self.assertIn(word, found[0]["message"])

    def test_microdata_product_is_markup(self):
        body = ('<div itemscope itemtype="https://schema.org/Product"><span itemprop="name">'
                'Lamp</span></div>')
        self.build({"/products/lamp/": html("Lamp", "Lamp", body)})
        data, _ = self.check("ecommerce")
        self.assertFalse(self.codes(data, "product-markup-missing"))

    def test_cart_page_without_product_words_in_address(self):
        self.build({"/lamp-classic/": html("Lamp", "Lamp",
                                           "<p>Price: $49</p><button>Add to cart</button>")})
        data, _ = self.check("ecommerce")
        self.assertEqual([i["url"] for i in self.codes(data, "product-markup-missing")],
                         [SITE + "/lamp-classic/"])

    def test_spanish_and_russian_product_pages(self):
        for url, body, lang in (("/es/productos/lampara/", "<p>Precio: 49 €</p>", "es"),
                                ("/ru/товар/лампа/", "<p>Цена: 4 990 ₽</p>", "ru")):
            with self.subTest(url=url):
                shutil.rmtree(self.site)
                os.makedirs(self.site)
                self.build({url: html("Lamp", "Lamp", body, lang=lang)})
                data, _ = self.check("ecommerce")
                self.assertTrue(self.codes(data, "product-markup-missing"))

    def test_saas_profile_does_not_judge_product_markup(self):
        self.build({"/products/lamp/": html("Lamp", "Lamp", "<p>Price €49.</p>")})
        data, _ = self.check("saas")
        self.assertFalse(self.codes(data, "product-markup-missing"))

    def test_marketplace_checks_listings_too(self):
        self.build({"/item/bike-42/": html("Bike", "Bike", "<p>Price €120.</p>")})
        data, _ = self.check("marketplace")
        self.assertTrue(self.codes(data, "product-markup-missing"))

    def test_shop_without_shipping_terms(self):
        self.build({"/products/lamp/": html("Lamp", "Lamp", "<p>€49</p>"),
                    "/contact/": html("Contact", "Contact")})
        data, _ = self.check("ecommerce")
        warn = {re.search(r"\((\w+)\)", i["message"]).group(1)
                for i in self.codes(data, "pagetype-missing") if i["level"] == "warning"}
        self.assertEqual(warn, {"category", "policy"})


class TestMedia(Base):
    def test_discover_image_preview(self):
        article = [{"@type": "NewsArticle", "headline": "x", "datePublished": "2026-12-01",
                    "author": {"@type": "Person", "name": "Anna"}}]
        cases = [
            ("no rule", "/news/storm/", {}, True),
            ("large", "/news/storm/", {"robots": "max-image-preview:large"}, False),
            ("standard", "/news/storm/", {"robots": "index, max-image-preview:standard"}, True),
            ("amp", "/news/storm/", {"amp": True}, False),
            ("section page", "/news/", {}, False),
            ("markup only", "/storm-night/", {"ld": article}, True),
            ("german", "/de/nachrichten/sturm/", {"lang": "de"}, True),
        ]
        for name, url, opts, want in cases:
            with self.subTest(case=name):
                shutil.rmtree(self.site)
                os.makedirs(self.site)
                data = html("Storm", "Storm", ld=opts.get("ld"), robots=opts.get("robots", ""),
                            lang=opts.get("lang", "en"))
                if opts.get("amp"):
                    data = data.replace("<html ", "<html amp ")
                self.build({url: data})
                got, _ = self.check("media")
                self.assertEqual(bool(self.codes(got, "discover-image-preview")), want)

    def test_local_profile_does_not_check_discover(self):
        self.build({"/blog/storm/": html("Storm", "Storm")})
        data, _ = self.check("local")
        self.assertFalse(self.codes(data, "discover-image-preview"))

    def test_media_without_about_page(self):
        self.build({"/news/storm/": html("Storm", "Storm")})
        data, _ = self.check("media")
        warn = [i for i in self.codes(data, "pagetype-missing") if i["level"] == "warning"]
        self.assertEqual(len(warn), 1)
        self.assertIn("(about)", warn[0]["message"])

    def test_ymyl_expects_authors(self):
        self.build({"/about/": html("About", "About"), "/contact/": html("Contact", "Contact"),
                    "/fr/auteurs/marie/": html("Marie", "Marie", lang="fr")})
        data, _ = self.check("ymyl")
        self.assertFalse([i for i in self.codes(data, "pagetype-missing")
                          if i["level"] == "warning"])


class TestLocal(Base):
    def test_localbusiness(self):
        cases = [
            ("no markup", None, "", "warning", "tel:"),
            ("no markup, phone link", None, '<a href="tel:+15550100">Call</a>', "warning", None),
            ("without address", [{"@type": "Plumber", "name": "Gatehouse"}], "", "info", None),
            ("complete subtype", [{"@type": "Plumber", "name": "Gatehouse", "address": {
                "@type": "PostalAddress", "streetAddress": "1 Main St"}}], "", None, None),
            ("complete store", [{"@type": "HardwareStore", "name": "Gatehouse",
                                 "address": "1 Main St"}], "", None, None),
            ("organization only", [{"@type": "Organization", "name": "Gatehouse",
                                    "address": "1 Main St"}], "", "warning", "tel:"),
        ]
        for name, ld, body, level, word in cases:
            with self.subTest(case=name):
                shutil.rmtree(self.site)
                os.makedirs(self.site)
                self.build({"/": html("Gatehouse plumbing", "Gatehouse", body, ld=ld),
                            "/services/": html("Services", "Services")})
                data, _ = self.check("local")
                found = self.codes(data, "localbusiness-missing")
                if level is None:
                    self.assertFalse(found)
                else:
                    self.assertEqual([i["level"] for i in found], [level])
                    if word:
                        self.assertIn(word, found[0]["message"])
                    elif level == "warning":
                        self.assertNotIn("tel:", found[0]["message"])

    def test_local_service_pages_in_several_languages(self):
        for url, lang in (("/услуги/", "ru"), ("/leistungen/", "de"), ("/servicios/", "es"),
                          ("/servizi/", "it"), ("/hizmetler/", "tr"), ("/サービス/", "ja")):
            with self.subTest(url=url):
                shutil.rmtree(self.site)
                os.makedirs(self.site)
                self.build({url: html("Services", "Services", lang=lang),
                            "/contact/": html("Contact", "Contact")})
                data, _ = self.check("local")
                self.assertFalse([i for i in self.codes(data, "pagetype-missing")
                                  if i["level"] == "warning"])


class TestApp(Base):
    APPLE = '<a href="https://apps.apple.com/app/lumenly/id1234567890">App Store</a>'
    PLAY = '<a href="https://play.google.com/store/apps/details?id=example.lumenly">Play</a>'
    BANNER = '<meta name="apple-itunes-app" content="app-id=1234567890">'

    def test_store_links_and_banner(self):
        cases = [
            ("nothing", "", "", {"app-store-link-missing"}),
            ("apple without banner", self.APPLE, "", {"app-banner-missing"}),
            ("apple with banner", self.APPLE, self.BANNER, set()),
            ("play only", self.PLAY, "", set()),
            ("both, banner", self.APPLE + self.PLAY, self.BANNER, set()),
        ]
        for name, body, head, want in cases:
            with self.subTest(case=name):
                shutil.rmtree(self.site)
                os.makedirs(self.site)
                self.build({"/": html("Lumenly app", "Lumenly", body, head=head),
                            "/privacy/": html("Privacy", "Privacy")})
                data, _ = self.check("app")
                got = {i["code"] for i in data["issues"]
                       if i["code"] in ("app-store-link-missing", "app-banner-missing")}
                self.assertEqual(got, want)

    def test_store_link_counts_as_download_page(self):
        self.build({"/": html("Lumenly app", "Lumenly", self.APPLE + self.PLAY, head=self.BANNER),
                    "/privacy/": html("Privacy", "Privacy")})
        data, _ = self.check("app")
        self.assertFalse([i for i in self.codes(data, "pagetype-missing")
                          if i["level"] == "warning"])

    def test_devtools_reference(self):
        self.build({"/docs/": html("Docs", "Docs"),
                    "/reference/": html("API reference", "API reference")})
        data, _ = self.check("devtools")
        self.assertFalse([i for i in self.codes(data, "pagetype-missing")
                          if i["level"] == "warning"])


# ── намерения запросов и спрос без страницы ─────────────────────────────────

class TestIntent(unittest.TestCase):
    CASES = [
        ("lumenly pricing", "pricing"), ("lumenly price", "pricing"),
        ("цена lumenly", "pricing"), ("сколько стоит lumenly", "pricing"),
        ("lumenly preise", "pricing"), ("lumenly prix", "pricing"),
        ("precio de lumenly", "pricing"), ("preço lumenly", "pricing"),
        ("lumenly prezzi", "pricing"), ("lumenly fiyat", "pricing"),
        ("lumenly 料金", "pricing"), ("lumenly 价格", "pricing"), ("lumenly 가격", "pricing"),
        ("lumenly vs keystone", "comparison"), ("lumenly versus keystone", "comparison"),
        ("сравнение lumenly и keystone", "comparison"), ("lumenly keystone vergleich", "comparison"),
        ("lumenly karşılaştırma", "comparison"), ("lumenly 比較", "comparison"),
        ("keystone alternatives", "alternatives"), ("alternatives to keystone", "alternatives"),
        ("аналоги keystone", "alternatives"), ("alternativas a keystone", "alternatives"),
        ("keystone alternativen", "alternatives"), ("keystone 대안", "alternatives"),
        ("lumenly slack integration", "integrations"), ("интеграция lumenly с crm", "integrations"),
        ("lumenly 連携", "integrations"),
        ("dashboard template", "templates"), ("шаблон отчёта", "templates"),
        ("plantilla de informe", "templates"),
        ("best analytics tool for startups", "best"), ("лучшие crm для агентств", "best"),
        ("meilleur outil analytics", "best"), ("en iyi analiz aracı", "best"),
        ("分析工具推荐", "best"),
        ("buy lumenly lamp", "transactional"), ("купить лампу lumenly", "transactional"),
        ("lampe kaufen", "transactional"), ("comprar lámpara", "transactional"),
        ("how to set up lumenly alerts", "howto"), ("как настроить уведомления", "howto"),
        ("wie funktioniert lumenly", "howto"), ("cómo exportar datos", "howto"),
        ("lumenly 设置", "howto"),
        ("what is product analytics", "informational"), ("что такое продуктовая аналитика", "informational"),
        ("was ist produktanalyse", "informational"), ("lumenly とは", "informational"),
        ("analytics for agencies", "usecase"), ("аналитика для агентств", "usecase"),
        ("lumenly login", "navigational"), ("lumenly вход", "navigational"),
        ("lumenly ログイン", "navigational"),
        ("lumenly", ""), ("", ""), ("keystone lamp", ""),
    ]

    def test_query_intent(self):
        for query, want in self.CASES:
            with self.subTest(query=query):
                self.assertEqual(pagetypes.query_intent(query), want)


class TestDemand(Base):
    def setUp(self):
        super().setUp()
        self.cwd = os.getcwd()
        os.chdir(self.dir)
        self.addCleanup(os.chdir, self.cwd)

    def queries(self, rows):
        path = os.path.join(self.dir, "Queries.csv")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("Top queries,Clicks,Impressions,CTR,Position\n")
            for query, shown in rows:
                fh.write(f"{query},1,{shown},1%,5.0\n")
        return path

    ROWS = [("lumenly pricing", 300), ("lumenly price", 40), ("lumenly vs keystone", 120),
            ("lumenly login", 900), ("how to set up lumenly alerts", 80),
            ("lumenly template", 5)]

    def test_demand_without_page_in_ctr_gap(self):
        self.build({"/docs/start/": html("Start", "Start")})
        code, out = run("ctr-gap", self.queries(self.ROWS), "--dir", self.site, "--site", SITE,
                        "--targets", os.path.join(self.dir, "t.csv"),
                        "--out", os.path.join(self.dir, "c.json"))
        self.assertEqual(code, 0, out)
        self.assertIn("Спрос без страницы", out)
        self.assertIn("цена и тарифы: 2 запросов, 340 показов", out)
        self.assertIn("«lumenly pricing»", out)
        self.assertIn("сравнения (X vs Y): 1 запросов, 120 показов", out)
        self.assertNotIn("навигационные", out)          # вход не «спрос без страницы»
        self.assertNotIn("как сделать", out)            # документация есть
        self.assertNotIn("шаблоны и примеры", out)      # 5 показов — меньше порога
        with open(os.path.join(self.dir, "c.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        rows = {r["intent"]: r for r in data["demand_without_page"]["rows"]}
        self.assertEqual(set(rows), {"pricing", "comparison"})
        self.assertEqual(rows["pricing"]["impressions"], 340)
        self.assertEqual(data["demand_without_page"]["intents"]["navigational"]["queries"], 1)

    def test_every_intent_served(self):
        self.build({"/pricing/": html("Pricing", "Pricing", "<p>$29</p>"),
                    "/lumenly-vs-keystone/": html("Lumenly vs Keystone", "Lumenly vs Keystone"),
                    "/docs/": html("Docs", "Docs")})
        code, out = run("ctr-gap", self.queries(self.ROWS), "--dir", self.site, "--site", SITE,
                        "--targets", os.path.join(self.dir, "t.csv"))
        self.assertEqual(code, 0, out)
        self.assertIn("у каждого намерения со спросом есть страница", out)

    def test_without_build_there_is_no_demand_section(self):
        code, out = run("ctr-gap", self.queries(self.ROWS),
                        "--targets", os.path.join(self.dir, "t.csv"))
        self.assertEqual(code, 0, out)
        self.assertNotIn("Спрос без страницы", out)

    def test_english_demand_section(self):
        self.build({"/docs/": html("Docs", "Docs")})
        code, out = run("ctr-gap", self.queries(self.ROWS), "--dir", self.site, "--site", SITE,
                        "--targets", os.path.join(self.dir, "t.csv"), "--lang", "en")
        self.assertEqual(code, 0, out)
        self.assertIn("Demand without a page", out)
        self.assertIn("pricing: 2 queries, 340 impressions — no page of type «pricing»", out)

    def test_query_rows_win_over_pairs(self):
        from indexgap.gsc import PAIR, QUERY
        records = [{"level": QUERY, "query": "lumenly pricing", "impressions": 100},
                   {"level": PAIR, "query": "lumenly pricing", "impressions": 60},
                   {"level": PAIR, "query": "lumenly pricing", "impressions": 70}]
        self.assertEqual(pagetypes._query_demand(records), {"lumenly pricing": 100})
        self.assertEqual(pagetypes._query_demand(records[1:]), {"lumenly pricing": 130})


class TestTexts(unittest.TestCase):
    def test_no_finding_promises_rankings(self):
        texts = []
        for code in pagetypes.CODES:
            texts += [i18n.tr(report.CODE_HELP[code]), i18n.tr(repair.FIX[code])]
        joined = " ".join(texts).lower()
        self.assertNotRegex(joined, r"гарантир|позици[юи] \d|топ-?\d|попад[её]т в топ")


if __name__ == "__main__":
    unittest.main(verbosity=2)
