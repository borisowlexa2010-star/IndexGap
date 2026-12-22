# -*- coding: utf-8 -*-
"""
Машинная читаемость (AEO): прямой ответ, вопросы, FAQ, JSON-LD, микроданные, скрытое, проза.

Собрано из:
- test_127_aeo.py — 1.27: машинная читаемость — что нашли независимые проверяющие.
- test_128_hidden.py — 1.28: скрытое не видно.
- test_128_microdata.py — 1.28: цена микроданных и RDFa сверяется с видимым текстом.
- test_129_g13.py — 1.29 (g13): прямой ответ, вопросные подзаголовки, структура и сверка JSON-LD.
- test_129_g14.py — 1.29 (g14): микроданные и RDFa, автор и дата, свежесть событий.
- test_aeo_rtl.py — RTL-вопросы: знак U+061F не должен превращать восемь вопросов в ноль.
- test_prose_blocks.py — Абзац — это проза: таблица, список определений и блок кода ею не являются.
"""

from __future__ import annotations

import datetime
from html import escape
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода

from indexgap import aeo, core, checks, report, repair, freshness, signals


# ============================================================================
# test_127_aeo.py
#
# 1.27: машинная читаемость — что нашли независимые проверяющие.
#
# * цена `"inf"` или `1e400` в JSON-LD роняла проверку всего сайта;
# * `NaN` и `Infinity` — не JSON, а блок с ними считался валидным;
# * «19» из даты и «99» из другой цены засчитывались за 19.99, «$1,600» — за 16;
# * FAQ сверялся по первым 40 символам, вложенный в WebPage — не сверялся вовсе;
# * `@context` без `@type` гасил находку о забытом типе;
# * «By law, …» и «Written permission …» выбрасывались как подпись автора;
# * `Disallow: /` с `Allow: /rent/` для OAI-SearchBot объявлялся полным запретом;
# * пустой автор, дата `null`, `<time>` в комментарии и часы работы считались
#   датой и автором, а микроданные на обычных элементах — нет;
# * «Who we are», «What we offer» считались вопросами.
# ============================================================================


SITE = "https://demo.example"
TEXT = ("Flats in Springfield rent for about the same as last year, and most leases run "
        "for twelve months with a deposit of three monthly rents. ") * 3


def html(body="", head="", jsonld=None, raw_ld=None):
    ld = ""
    if jsonld is not None:
        ld = f'<script type="application/ld+json">{json.dumps(jsonld)}</script>'
    if raw_ld is not None:
        ld = f'<script type="application/ld+json">{raw_ld}</script>'
    return (f"<!doctype html><html lang=\"en\"><head><title>Rent in Springfield</title>"
            f"{head}{ld}</head><body><main><h1>Rent in Springfield</h1>{body}"
            f"<p>{TEXT}</p></main></body></html>")


class Site(unittest.TestCase):
    def page(self, text):
        root = tempfile.mkdtemp(prefix="indexgap-127-")
        self.addCleanup(shutil.rmtree, root, True)
        with open(os.path.join(root, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(text)
        return core.load_pages(root, SITE)[0][0]

    def codes(self, text):
        page = self.page(text)
        return {i[2] for i in aeo.check_jsonld(page) + aeo.check_provenance(page)
                + aeo.check_answer(page) + aeo.check_extractable(page)}


def offer(price):
    return {"@context": "https://schema.org", "@type": "Product", "name": "Flat",
            "offers": {"@type": "Offer", "price": price, "priceCurrency": "USD"}}


class Numbers(Site):
    def test_infinite_price_does_not_crash(self):
        for token in ('"inf"', '"Infinity"', '"1e400"', "1e400"):
            with self.subTest(token=token):
                ld = json.dumps(offer("X")).replace('"X"', token)
                codes = self.codes(html("<p>Monthly rent: $1,600.</p>", raw_ld=ld))
                self.assertNotIn("jsonld-mismatch", codes)

    def test_nan_and_infinity_are_not_json(self):
        for const in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(const=const):
                ld = '{"@context":"https://schema.org","@type":"Product","offers":{"price":%s}}' % const
                self.assertIn("jsonld-broken", self.codes(html(raw_ld=ld)))

    def test_parts_of_a_price_far_apart_are_not_the_price(self):
        cases = [("19.99", "<p>Now $24.99 per night. Updated 19 March 2026.</p>"),
                 ("4.99", "<p>From $9.99 for 4 rooms.</p>"),
                 ("16", "<p>Monthly rent: $1,600.</p>")]
        for price, body in cases:
            with self.subTest(price=price):
                self.assertIn("jsonld-mismatch", self.codes(html(body, jsonld=offer(price))))

    def test_rating_parts_far_apart(self):
        ld = {"@context": "https://schema.org", "@type": "Product", "name": "Flat",
              "aggregateRating": {"@type": "AggregateRating", "ratingValue": "4.9",
                                  "reviewCount": "90"}}
        body = "<p>Rated 4.2 out of 5 from 90 reviews.</p>"
        self.assertIn("jsonld-mismatch", self.codes(html(body, jsonld=ld)))

    def test_split_prices_still_match(self):
        cases = [("16.99", "<p>Only $16<sup>99</sup> today</p>"),
                 ("16.99", "<p>Only <span>$16</span><span>.99</span> today</p>"),
                 ("16", "<p>Only $16<sup>00</sup> today</p>"),
                 ("1600", "<p>Monthly rent: $1,600.</p>")]
        for price, body in cases:
            with self.subTest(body=body):
                self.assertNotIn("jsonld-mismatch", self.codes(html(body, jsonld=offer(price))))


class Faq(Site):
    def faq(self, question, wrap=None):
        faq = {"@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": question,
             "acceptedAnswer": {"@type": "Answer", "text": "About $1,600."}}]}
        if wrap:
            faq = {"@context": "https://schema.org", "@type": "WebPage", "mainEntity": faq}
        else:
            faq["@context"] = "https://schema.org"
        return faq

    VISIBLE = "<h2>What is the average rent for a two-bedroom flat in Springfield?</h2>"

    def test_a_question_that_differs_in_the_tail(self):
        ld = self.faq("What is the average rent for a two-bedroom flat in Shelbyville?")
        self.assertIn("jsonld-faq-invisible", self.codes(html(self.VISIBLE, jsonld=ld)))

    def test_the_same_question_passes(self):
        for question in ("What is the average rent for a two-bedroom flat in Springfield?",
                         "What is the average rent for a two-bedroom flat in Springfield"):
            with self.subTest(question=question):
                ld = self.faq(question)
                self.assertNotIn("jsonld-faq-invisible",
                                 self.codes(html(self.VISIBLE, jsonld=ld)))

    def test_faq_nested_in_a_web_page(self):
        ld = self.faq("How do I get a residence permit elsewhere?", wrap=True)
        self.assertIn("jsonld-faq-invisible", self.codes(html(self.VISIBLE, jsonld=ld)))
        ld = self.faq("What is the average rent for a two-bedroom flat in Springfield?",
                      wrap=True)
        self.assertNotIn("jsonld-faq-invisible", self.codes(html(self.VISIBLE, jsonld=ld)))


class NoType(Site):
    def test_context_without_type(self):
        ld = {"@context": "https://schema.org", "name": "Flat", "offers": {"price": "1600"}}
        self.assertIn("jsonld-no-type", self.codes(html("<p>$1,600</p>", jsonld=ld)))

    def test_graph_wrapper_is_not_flagged(self):
        ld = {"@context": "https://schema.org",
              "@graph": [{"@type": "WebPage", "name": "Rent"}]}
        self.assertNotIn("jsonld-no-type", self.codes(html(jsonld=ld)))


class Datelines(unittest.TestCase):
    def test_sentence_openings_are_not_datelines(self):
        for text in ("By law, a deposit is capped at three net monthly rents for any flat.",
                     "By 2026, rents will rise in most cities.",
                     "Written permission from the landlord is required for subletting.",
                     "Updated: in this article we will explore everything about rent."):
            with self.subTest(text=text):
                self.assertFalse(aeo._is_dateline(text))

    def test_real_datelines(self):
        for text in ("Updated 19 March 2026", "By Jane Doe · 5 min read",
                     "Last updated: March 3, 2026", "Published on 12 March",
                     "Обновлено 12 марта 2026", "Автор: Иван Петров"):
            with self.subTest(text=text):
                self.assertTrue(aeo._is_dateline(text))


class Answers(Site):
    def test_by_law_is_the_answer(self):
        body = ("<p>By law, a deposit in Springfield is capped at three net monthly rents "
                "for any flat.</p><p>See the table of costs below.</p>")
        page = self.page(html(body))
        page.paragraphs = page.paragraphs[:2]
        self.assertEqual(aeo.check_answer(page), [])

    def test_labelled_preamble(self):
        body = "<p>Updated: in this article we will explore everything about renting here.</p>"
        page = self.page(html(body))
        self.assertIn("answer-preamble", {i[2] for i in aeo.check_answer(page)})


class Robots(unittest.TestCase):
    def robots(self, text):
        root = tempfile.mkdtemp(prefix="indexgap-127-robots-")
        self.addCleanup(shutil.rmtree, root, True)
        path = os.path.join(root, "robots.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return aeo.read_robots(path)

    def pages(self, *paths):
        from types import SimpleNamespace
        return [SimpleNamespace(url=SITE + p, robots="", raw="", canonical="", status=200,
                                noindex=False, meta={}) for p in paths]

    def crawler(self, robots, pages):
        return [i for i in aeo.check_robots(robots) + aeo.check_blocked_pages(pages, robots)
                if i[2] == "ai-crawler-blocked"]

    def test_allow_rules_that_open_every_page(self):
        robots = self.robots("User-agent: *\nAllow: /\n\nUser-agent: OAI-SearchBot\n"
                             "Disallow: /\nAllow: /rent/\nAllow: /about/\nAllow: /$\n")
        self.assertEqual(self.crawler(robots, self.pages("/", "/about/", "/rent/a/")), [])

    def test_full_block_is_still_critical(self):
        robots = self.robots("User-agent: *\nAllow: /\n\nUser-agent: OAI-SearchBot\nDisallow: /\n")
        found = self.crawler(robots, self.pages("/", "/rent/a/"))
        self.assertEqual([i[0] for i in found], ["critical"])

    def test_allow_for_one_section_leaves_the_rest_blocked(self):
        robots = self.robots("User-agent: *\nAllow: /\n\nUser-agent: OAI-SearchBot\n"
                             "Disallow: /\nAllow: /about/\n")
        found = self.crawler(robots, self.pages("/", "/rent/a/", "/rent/b/", "/about/"))
        self.assertEqual([i[0] for i in found], ["critical"])


class Provenance(Site):
    def provenance(self, text):
        return {i[2] for i in aeo.check_provenance(self.page(text))}

    def test_empty_values_are_not_provenance(self):
        ld = {"@context": "https://schema.org", "@type": "Article", "headline": "Rent",
              "author": "", "dateModified": "", "datePublished": None}
        self.assertEqual(self.provenance(html(jsonld=ld)), {"no-date", "no-author"})

    def test_opening_hours_and_commented_time_are_not_dates(self):
        for body in ('<p>Open from <time datetime="09:00">9 am</time></p>',
                     '<!-- <time datetime="2019-01-01">1 Jan</time> -->'):
            with self.subTest(body=body):
                self.assertIn("no-date", self.provenance(html(body)))

    def test_a_real_time_element_is_a_date(self):
        body = '<p>Updated <time datetime="2026-03-01">1 March</time></p>'
        self.assertNotIn("no-date", self.provenance(html(body)))

    def test_inline_microdata_and_rdfa(self):
        microdata = ('<div itemscope itemtype="https://schema.org/Article">'
                     '<span itemprop="author" itemscope itemtype="https://schema.org/Person">'
                     '<span itemprop="name">Jane Doe</span></span>'
                     '<time itemprop="datePublished" datetime="2026-03-01">1 March</time></div>')
        rdfa = ('<div vocab="https://schema.org/" typeof="Article">'
                '<span property="author">Jane Doe</span>'
                '<span property="datePublished" content="2026-03-01">1 March</span></div>')
        for body in (microdata, rdfa):
            with self.subTest(body=body[:30]):
                self.assertEqual(self.provenance(html(body)), set())

    def test_filled_values_count(self):
        ld = {"@context": "https://schema.org", "@type": "Article", "headline": "Rent",
              "author": {"@type": "Person", "name": "Jane Doe"},
              "datePublished": "2026-03-01"}
        self.assertEqual(self.provenance(html(jsonld=ld)), set())


class QuestionHeadings(unittest.TestCase):
    def test_declarative_wh_headings(self):
        for heading in ("Who we are", "What we offer", "Where we work", "How it works",
                        "Что мы делаем"):
            with self.subTest(heading=heading):
                self.assertFalse(aeo._is_question(heading))

    def test_real_questions(self):
        for heading in ("What is a deposit", "How to rent a flat", "Who we are?",
                        "Can you sublet?"):
            with self.subTest(heading=heading):
                self.assertTrue(aeo._is_question(heading))

    def test_about_page_gets_the_finding(self):
        from types import SimpleNamespace
        page = SimpleNamespace(url=SITE + "/", outline=None, paragraphs=[], word_count=50,
                               blocks={}, alts=[], lang="en",
                               headings=[(1, "About"), (2, "Who we are"), (2, "What we offer"),
                                         (2, "Where we work"), (2, "Contact")])
        self.assertIn("no-question-headings", {i[2] for i in aeo.check_extractable(page)})



class ReferencedPublisher(unittest.TestCase):
    """Издатель ссылкой на узел графа — заполненное поле (сверка на живой сборке)."""

    def test_an_id_reference_is_an_author(self):
        from indexgap import aeo
        self.assertTrue(aeo._filled({"@id": "https://demo.example/#organization"}))
        self.assertFalse(aeo._filled({"@id": ""}))
        self.assertFalse(aeo._filled({"@type": "Person"}))


# ============================================================================
# test_128_hidden.py
#
# 1.28: скрытое не видно.
#
# Вопрос FAQ в `<div hidden>` или `display:none` и цена в `<p hidden>` считались
# видимыми: разметка «совпадала» со страницей, которую читатель не видит.
# Скрытым считаются только `hidden` и `display:none` / `visibility:hidden` в
# style, и только вне `<details>`. Вкладки, раскрывашки, `hidden="until-found"`,
# `aria-hidden` и потоковый рендер React остаются видимыми: Google считает
# содержимое вкладок видимым.
# ============================================================================


QUESTION = "How large is the deposit in Springfield?"
BLOCK = f"<h2>{QUESTION}</h2><p>Up to three net monthly rents.</p>"


def html_hidden128(body="", jsonld=None):
    ld = ""
    if jsonld is not None:
        ld = f'<script type="application/ld+json">{json.dumps(jsonld)}</script>'
    return (f"<!doctype html><html lang=\"en\"><head><title>Rent in Springfield</title>"
            f"{ld}</head><body><main><h1>Rent in Springfield</h1>{body}"
            f"<p>{TEXT}</p></main></body></html>")


def faq(question=QUESTION):
    return {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": question,
         "acceptedAnswer": {"@type": "Answer", "text": "Up to three net monthly rents."}}]}


def product(price="1600", rating="4.9", count="312"):
    return {"@context": "https://schema.org", "@type": "Product", "name": "Flat",
            "offers": {"@type": "Offer", "price": price, "priceCurrency": "USD"},
            "aggregateRating": {"@type": "AggregateRating", "ratingValue": rating,
                                "reviewCount": count}}


class SiteHidden128(unittest.TestCase):
    def page(self, text):
        root = tempfile.mkdtemp(prefix="indexgap-128-")
        self.addCleanup(shutil.rmtree, root, True)
        with open(os.path.join(root, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(text)
        return core.load_pages(root, SITE)[0][0]

    def codes(self, text):
        return {i[2] for i in aeo.check_jsonld(self.page(text))}


class HiddenFaq(SiteHidden128):
    def test_hidden_attribute(self):
        codes = self.codes(html_hidden128(f"<div hidden>{BLOCK}</div>", faq()))
        self.assertIn("jsonld-faq-invisible", codes)

    def test_inline_styles(self):
        for style in ("display:none", "display: none !important", "DISPLAY:NONE",
                      "color:red; visibility: hidden"):
            with self.subTest(style=style):
                codes = self.codes(html_hidden128(f'<div style="{style}">{BLOCK}</div>', faq()))
                self.assertIn("jsonld-faq-invisible", codes)

    def test_nested_inside_a_hidden_block(self):
        body = f"<section hidden><div><ul><li>{BLOCK}</li></ul></div></section>"
        self.assertIn("jsonld-faq-invisible", self.codes(html_hidden128(body, faq())))

    def test_hidden_text_stays_in_page_text(self):
        # Остальные проверки по-прежнему видят весь текст страницы.
        page = self.page(html_hidden128(f"<div hidden>{BLOCK}</div>", faq()))
        self.assertIn(QUESTION, page.text)
        self.assertNotIn(QUESTION, page.shown)


class Guards(SiteHidden128):
    """Корректные страницы молчат."""

    def assertQuiet(self, body, ld=None):
        codes = self.codes(html_hidden128(body, ld or faq()))
        self.assertNotIn("jsonld-faq-invisible", codes)
        self.assertNotIn("jsonld-mismatch", codes)

    def test_plain_visible_question(self):
        self.assertQuiet(BLOCK)
        self.assertIsNone(self.page(html_hidden128(BLOCK, faq())).shown)

    def test_closed_details_are_visible(self):
        self.assertQuiet(f"<details><summary>{QUESTION}</summary><p>Up to three.</p></details>")

    def test_hidden_inside_details_is_visible(self):
        self.assertQuiet(f"<details><summary>FAQ</summary><div hidden>{BLOCK}</div></details>")

    def test_hidden_until_found(self):
        self.assertQuiet(f'<div hidden="until-found">{BLOCK}</div>')

    def test_aria_hidden_is_still_visible(self):
        self.assertQuiet(f'<div aria-hidden="true">{BLOCK}</div>')

    def test_inactive_tab_panels(self):
        for attrs in ('role="tabpanel" hidden', 'aria-labelledby="tab-2" hidden',
                      'data-state="closed" hidden', 'role="tabpanel" style="display:none"'):
            with self.subTest(attrs=attrs):
                self.assertQuiet(f"<div {attrs}>{BLOCK}</div>")

    def test_panel_controlled_by_a_button(self):
        for trigger in ('<button aria-controls="faq-2" aria-expanded="false">More</button>',
                        '<a href="#faq-2">More</a>',
                        '<button data-bs-target="#faq-2">More</button>'):
            with self.subTest(trigger=trigger):
                self.assertQuiet(f'{trigger}<div id="faq-2" hidden>{BLOCK}</div>')
        # Кнопка после панели — тоже кнопка.
        self.assertQuiet(f'<div id="faq-3" style="display:none">{BLOCK}</div>'
                         '<button aria-controls="faq-1 faq-3">More</button>')

    def test_page_hidden_until_styles_load(self):
        text = html_hidden128(BLOCK, faq()).replace("<body>", '<body style="display:none">')
        self.assertNotIn("jsonld-faq-invisible", self.codes(text))
        text = html_hidden128(BLOCK, faq()).replace('<html lang="en">',
                                          '<html lang="en" style="visibility:hidden">')
        self.assertNotIn("jsonld-faq-invisible", self.codes(text))

    def test_react_streaming_placeholder(self):
        self.assertQuiet(f'<div hidden id="S:0">{BLOCK}</div>')

    def test_visible_copy_next_to_a_hidden_one(self):
        self.assertQuiet(f"{BLOCK}<div hidden>{BLOCK}</div>")

    def test_custom_property_is_not_display(self):
        self.assertQuiet(f'<div style="--md-display:none; --x-visibility:hidden">{BLOCK}</div>')

    def test_hidden_block_closes(self):
        self.assertQuiet(f"<div hidden><p>Old banner</p></div>{BLOCK}")
        self.assertQuiet(f"<div hidden><p>Old banner</div>{BLOCK}")

    def test_visible_price_with_hidden_duplicate(self):
        body = ("<p>Monthly rent: $1,600. Rated 4.9 from 312 reviews.</p>"
                "<p hidden>Monthly rent: $1,600.</p>")
        self.assertQuiet(body, product())


class HiddenNumbers(SiteHidden128):
    def test_price_and_rating_only_in_hidden_text(self):
        body = ("<p hidden>Monthly rent: $1,600. Rated 4.9 from 312 reviews.</p>"
                "<p>Monthly rent: $2,100.</p>")
        self.assertIn("jsonld-mismatch", self.codes(html_hidden128(body, product())))

    def test_price_only_in_display_none(self):
        body = ('<span style="display:none">$1,600</span>'
                "<p>Monthly rent: $2,100. Rated 4.9 from 312 reviews.</p>")
        self.assertIn("jsonld-mismatch", self.codes(html_hidden128(body, product())))

    def test_price_in_a_tab_stays_visible(self):
        body = ('<div role="tabpanel" hidden>Yearly plan: $1,600.</div>'
                "<p>Monthly rent: $2,100. Rated 4.9 from 312 reviews.</p>")
        self.assertNotIn("jsonld-mismatch", self.codes(html_hidden128(body, product())))


# ============================================================================
# test_128_microdata.py
#
# 1.28: цена микроданных и RDFa сверяется с видимым текстом.
#
# `<meta itemprop="price" content="999">` рядом с видимыми «$1,600» Google
# читает так же, как JSON-LD, но `jsonld-mismatch` смотрел только JSON-LD.
# Теперь такое расхождение — `microdata-mismatch`. Верные страницы молчат:
# цена текстом элемента, цена в другом написании, свойство вне сущности,
# в `<template>` и `<noscript>`, словари не schema.org, число из JSON-LD.
# ============================================================================


def html_microdata128(body="", head="", jsonld=None, pad=0):
    ld = ""
    if jsonld is not None:
        ld = f'<script type="application/ld+json">{json.dumps(jsonld)}</script>'
    filler = ("<p>" + TEXT + "</p>") * pad
    return (f"<!doctype html><html lang=\"en\"><head><title>Rent in Springfield</title>"
            f"{head}{ld}</head><body><main><h1>Rent in Springfield</h1>{body}"
            f"<p>{TEXT}</p>{filler}</main></body></html>")


def product_microdata128(inner):
    return ('<div itemscope itemtype="https://schema.org/Product"><span itemprop="name">Flat</span>'
            '<div itemprop="offers" itemscope itemtype="https://schema.org/Offer">'
            f'{inner}</div></div>')


class SiteMicrodata128(unittest.TestCase):
    def page(self, text):
        root = tempfile.mkdtemp(prefix="indexgap-128-")
        self.addCleanup(shutil.rmtree, root, True)
        with open(os.path.join(root, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(text)
        return core.load_pages(root, SITE)[0][0]

    def found(self, text):
        return [i for i in aeo.run([self.page(text)])["issues"] if i[2] == "microdata-mismatch"]


class Mismatch(SiteMicrodata128):
    def test_meta_price_differs_from_visible(self):
        issues = self.found(html_microdata128(product_microdata128(
            '<meta itemprop="price" content="999"><meta itemprop="priceCurrency" content="USD">'
            '<p>Monthly rent: $1,600.</p>')))
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0][0], "warning")
        self.assertIn("price 999", issues[0][3])

    def test_large_page_still_checked(self):
        # Исходник больших страниц не хранится целиком: цена должна прийти из разбора.
        text = html_microdata128(product_microdata128('<meta itemprop="price" content="999"><p>Monthly rent: $1,600.</p>'),
                    pad=40)
        self.assertGreater(len(text), 8000)
        self.assertEqual(len(self.found(text)), 1)

    def test_span_content_differs_from_its_text(self):
        issues = self.found(html_microdata128(product_microdata128(
            '<p>Monthly rent: <span itemprop="price" content="999">$1,600</span></p>')))
        self.assertEqual(len(issues), 1)

    def test_rdfa_schema_prefix(self):
        body = ('<div vocab="https://schema.org/" typeof="Offer">'
                '<span property="schema:price" content="49.99"></span>'
                '<p>Monthly fee: $59.99.</p></div>')
        self.assertEqual(len(self.found(html_microdata128(body))), 1)

    def test_rdfa_bare_property(self):
        body = ('<div vocab="https://schema.org/" typeof="Offer">'
                '<meta property="price" content="2500"><p>Monthly rent: $1,600.</p></div>')
        self.assertEqual(len(self.found(html_microdata128(body))), 1)

    def test_low_and_high_price(self):
        body = ('<div itemscope itemtype="https://schema.org/AggregateOffer">'
                '<meta itemprop="lowPrice" content="10"><meta itemprop="highPrice" content="90">'
                '<p>From $10 to $20.</p></div>')
        issues = self.found(html_microdata128(body))
        self.assertEqual(len(issues), 1)
        self.assertIn("highPrice 90", issues[0][3])
        self.assertNotIn("lowPrice", issues[0][3])

    def test_data_element_value(self):
        body = product_microdata128('<data itemprop="price" value="999">Monthly rent: $1,600</data>')
        self.assertEqual(len(self.found(html_microdata128(body))), 1)

    def test_english_message(self):
        from indexgap import i18n
        page = self.page(html_microdata128(product_microdata128('<meta itemprop="price" content="999"><p>Rent: $1,600.</p>')))
        old = i18n.get_lang()
        i18n.set_lang("en")
        try:
            issues = aeo.check_microdata(page)
        finally:
            i18n.set_lang(old)
        self.assertTrue(issues[0][3].startswith("the microdata says price 999"))


class StaysQuiet(SiteMicrodata128):
    def test_same_price_other_spelling(self):
        for content, shown in (("1600", "$1,600"), ("1600.00", "$1,600"), ("16.99", "16,99 €"),
                               ("1600", "1 600 €"), ("1600", "$1.6k")):
            with self.subTest(content=content, shown=shown):
                body = product_microdata128(f'<meta itemprop="price" content="{content}"><p>Rent: {shown}.</p>')
                self.assertEqual(self.found(html_microdata128(body)), [])

    def test_price_as_element_text(self):
        body = product_microdata128('<p>Monthly rent: $<span itemprop="price">1600</span></p>')
        self.assertEqual(self.found(html_microdata128(body)), [])

    def test_zero_and_empty_price(self):
        for content in ("0", "0.00", "", "  "):
            with self.subTest(content=content):
                body = product_microdata128(f'<meta itemprop="price" content="{content}"><p>Free entry.</p>')
                self.assertEqual(self.found(html_microdata128(body)), [])

    def test_outside_itemscope(self):
        body = '<meta itemprop="price" content="999"><p>Monthly rent: $1,600.</p>'
        self.assertEqual(self.found(html_microdata128(body)), [])

    def test_offers_itemprop_on_scope_is_not_a_price(self):
        body = ('<div itemscope itemtype="https://schema.org/Product">'
                '<div itemprop="price" itemscope content="999"></div><p>Rent: $1,600.</p></div>')
        self.assertEqual(self.found(html_microdata128(body)), [])

    def test_after_scope_closes(self):
        body = (product_microdata128('<meta itemprop="price" content="1600"><p>Rent: $1,600.</p>')
                + '<p>Other block</p><meta itemprop="price" content="999">')
        self.assertEqual(self.found(html_microdata128(body)), [])

    def test_inert_blocks(self):
        for wrap in ("<template>{}</template>", "<noscript>{}</noscript>",
                     "<!-- {} -->", "<script type=\"text/template\">{}</script>"):
            with self.subTest(wrap=wrap):
                inner = product_microdata128('<meta itemprop="price" content="999">')
                body = wrap.format(inner) + "<p>Monthly rent: $1,600.</p>"
                self.assertEqual(self.found(html_microdata128(body)), [])

    def test_open_graph_and_other_vocabularies(self):
        head = ('<meta property="og:price:amount" content="999">'
                '<meta property="product:price:amount" content="999">')
        body = ('<div typeof="gr:Offering"><span property="gr:price" content="999"></span>'
                '<span property="http://example.org/vocab/price" content="999"></span>'
                '<p>Monthly rent: $1,600.</p></div>')
        self.assertEqual(self.found(html_microdata128(body, head=head)), [])

    def test_number_in_json_ld_left_to_jsonld_check(self):
        ld = {"@context": "https://schema.org", "@type": "Product", "name": "Flat",
              "offers": {"@type": "Offer", "price": "999", "priceCurrency": "USD"}}
        page = self.page(html_microdata128(product_microdata128('<meta itemprop="price" content="999"><p>Rent: $1,600.</p>'),
                              jsonld=ld))
        codes = [i[2] for i in aeo.run([page])["issues"]]
        self.assertIn("jsonld-mismatch", codes)
        self.assertNotIn("microdata-mismatch", codes)

    def test_rating_text_not_judged(self):
        body = ('<div itemscope itemtype="https://schema.org/Product">'
                '<div itemprop="aggregateRating" itemscope>'
                '<meta itemprop="ratingValue" content="4.9"><meta itemprop="reviewCount" content="77">'
                '</div><p>Rated by our tenants.</p></div>')
        self.assertEqual(self.found(html_microdata128(body)), [])

    def test_page_without_microdata(self):
        page = self.page(html_microdata128("<p>Monthly rent: $1,600.</p>"))
        self.assertEqual(page.microdata, [])
        self.assertEqual(aeo.check_microdata(page), [])


class Registered(unittest.TestCase):
    def test_code_everywhere(self):
        self.assertIn("microdata-mismatch", checks.CODE_WEIGHT)
        self.assertIn("microdata-mismatch", report.CODE_HELP)
        self.assertIn("microdata-mismatch", repair.FIX)


# ============================================================================
# test_129_g13.py
#
# 1.29 (g13): прямой ответ, вопросные подзаголовки, структура и сверка JSON-LD.
# ============================================================================


def html_g13(body="", jsonld=None, raw=None, lang="en", tail=True):
    ld = ""
    if jsonld is not None:
        raw = json.dumps(jsonld)
    if raw is not None:
        ld = f'<script type="application/ld+json">{raw}</script>'
    return (f"<!doctype html><html lang=\"{lang}\"><head><title>Rent in Springfield</title>"
            f"{ld}</head><body><main><h1>Rent in Springfield</h1>{body}"
            f"{'<p>' + TEXT + '</p>' if tail else ''}</main></body></html>")






class Base(unittest.TestCase):
    def page(self, text):
        root = tempfile.mkdtemp(prefix="indexgap-129-g13-")
        self.addCleanup(shutil.rmtree, root, True)
        with open(os.path.join(root, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(text)
        return core.load_pages(root, SITE)[0][0]

    def ld(self, text):
        page = self.page(text)
        return [i[2] for i in aeo.check_jsonld(page) + aeo.check_microdata(page)]

    def answer(self, text):
        page = self.page(text)
        return [i[2] for i in aeo.check_answer(page) + aeo.check_extractable(page)]


class Answer(Base):
    def test_by_month_sentence_is_an_answer(self):
        body = ("<p>By September 2026, every landlord in Springfield must register "
                "the deposit with the city.</p>")
        self.assertNotIn("no-answer", self.answer(html_g13(body, tail=False)))
        self.assertFalse(aeo._is_dateline(
            "Updated 2026 rules cap the deposit at three monthly rents for every flat."))
        self.assertTrue(aeo._is_dateline("By John Smith · Updated 12 March 2026 · 5 min read"))
        self.assertTrue(aeo._is_dateline("Updated September 2026"))

    def test_preamble_after_aside(self):
        body = ("<aside><p>Related reading: how to choose a neighbourhood in Springfield</p>"
                "</aside><p>In this article we will explore everything you need to know "
                "about renting a flat in Springfield.</p>")
        self.assertIn("answer-preamble", self.answer(html_g13(body)))

    def test_preamble_in_curly_quotes_or_after_emoji(self):
        for lead, end in (("“", "”"), ("„", "“"), ("🏠 ", "")):
            body = (f"<p>{lead}In this guide we will explore everything you need to know "
                    f"about renting a flat in Springfield.{end}</p>")
            with self.subTest(lead=lead):
                self.assertIn("answer-preamble", self.answer(html_g13(body)))

    def test_short_chinese_answer_is_not_short(self):
        body = "<p>斯普林菲尔德的公寓月租约为一千二百美元，押金为三个月租金。</p>"
        self.assertNotIn("answer-short", self.answer(html_g13(body, lang="zh", tail=False)))
        long_zh = "<p>" + "斯普林菲尔德的公寓月租约为一千二百美元，押金为三个月租金。" * 9 + "</p>"
        self.assertIn("answer-long", self.answer(html_g13(long_zh, lang="zh", tail=False)))


class TestAnswerParagraph(Base):
    ANSWER = "Tenants in Springfield pay a deposit of two months and get it back in ten days."

    def first(self, body, **kw):
        return aeo.answer_paragraph(self.page(html_g13(body, tail=False, **kw)))

    def test_label_with_a_link_is_not_the_answer(self):
        link = "<p>General guide for every city: <a href='/g/'>how rent deposits work?</a></p>"
        self.assertEqual(self.first(link + f"<p>{self.ANSWER}</p>"), self.ANSWER)
        # Кроме указателя ничего нет — оценивать остаётся его.
        self.assertTrue(self.first(link).startswith("General guide"))

    def test_sentence_ending_with_a_link_is_an_answer(self):
        text = "Deposits are capped by law. Read <a href='/g/'>the full deposit guide</a>"
        self.assertTrue(self.first(f"<p>{text}</p><p>{self.ANSWER}</p>").startswith("Deposits"))

    def test_byline_in_any_language(self):
        for line in ("فريق التحرير · آخر تحديث 5 ديسمبر 2026 · 3 دقائق قراءة",
                     "Redakcja · Aktualizacja 5 grudnia 2026 · 3 min czytania"):
            with self.subTest(line=line):
                self.assertEqual(self.first(f"<p>{line}</p><p>{self.ANSWER}</p>"), self.ANSWER)
        kept = "Rent rose in 2026 · the deposit did not change. Tenants still pay two months."
        self.assertEqual(self.first(f"<p>{kept}</p>"), kept)


class TestTemplateAnswers(unittest.TestCase):
    CITIES = ("Springfield", "Riverton", "Lakewood", "Fairview", "Greenville", "Ashford")

    def codes(self, answer, **kw):
        return aeo.check_template_answers(self.pages(answer, **kw))

    def pages(self, answer, h1="Moving to {c}", lang="en", cities=CITIES):
        root = tempfile.mkdtemp(prefix="indexgap-template-answer-")
        self.addCleanup(shutil.rmtree, root, True)
        for i, city in enumerate(cities):
            os.makedirs(os.path.join(root, f"p{i}"))
            text = answer(city, i) if callable(answer) else answer.format(c=city)
            with open(os.path.join(root, f"p{i}", "index.html"), "w", encoding="utf-8") as fh:
                fh.write(f"<!doctype html><html lang='{lang}'><head><title>{city}</title></head>"
                         f"<body><main><h1>{h1.format(c=city)}</h1><p>{text}</p>"
                         f"<p>{TEXT}</p></main></body></html>")
        return core.load_pages(root, "https://moving.example")[0]

    SAME = "The cost of moving to {c} depends on the distance, the season and the volume of things."

    def test_only_the_name_changes(self):
        found = self.codes(self.SAME)
        self.assertEqual([i[2] for i in found], ["template-answer"] * 6)
        self.assertIn("«the cost of moving to … depends", found[0][3])
        self.assertEqual(found[0][3].total, 5)

    def test_russian_case_forms_are_the_same_name(self):
        found = self.codes(
            lambda c, i: f"Стоимость переезда в {c[:-1]}е зависит от расстояния, сезона и "
                         "объёма вещей, которые нужно перевезти.",
            h1="Переезд: {c}", lang="ru",
            cities=("Самара", "Калуга", "Вологда", "Тула", "Пенза"))
        self.assertEqual(len(found), 5)

    def test_own_fact_or_a_number_is_not_a_template(self):
        self.assertEqual(self.codes(lambda c, i: f"Moving to {c} costs {900 + i} euros on "
                                    "average for a two-room flat with packing included."), [])
        self.assertEqual(self.codes("Moving to {c} is free from 300 euros for every customer "
                                    "who books the packing service in advance."), [])
        why = ("by ferry", "through the tunnel", "over the pass", "by the coast road",
               "by night train", "along the canal")
        self.assertEqual(self.codes(lambda c, i: f"Movers reach {c} {why[i]}, so the price "
                                    "depends on the season and the volume of things."), [])

    def test_four_pages_or_one_h1_are_not_enough(self):
        self.assertEqual(self.codes(self.SAME, cities=self.CITIES[:4]), [])
        # Региональные версии одной страницы: H1 один.
        self.assertEqual(self.codes("The cost of moving depends on the distance, the season "
                                    "and the volume of things.", h1="Moving abroad"), [])

    def test_threshold_is_a_setting(self):
        pages = self.pages(self.SAME, cities=self.CITIES[:3])
        found = aeo.run(pages, cfg={"template_answer_pages": 3})["issues"]
        self.assertEqual(sum(1 for i in found if i[2] == "template-answer"), 3)


class Questions(unittest.TestCase):
    def test_wrapped_questions(self):
        for text in ("«Можно ли сдать квартиру в субаренду?»", "“Can I sublet?”",
                     "Deposit refundable?)", "1. How much is rent", "Q: How much is rent",
                     "📌 How much is rent", "— Сколько стоит аренда"):
            with self.subTest(text=text):
                self.assertTrue(aeo._is_question(text))

    def test_auxiliary_without_subject_is_not_a_question(self):
        for text in ("Do your research first", "Do not sign without reading",
                     "Can opener and kitchen kit", "Is", "Will Smith", "How-to: rent"):
            with self.subTest(text=text):
                self.assertFalse(aeo._is_question(text))
        for text in ("Can I sublet", "Is it worth renting", "Do I need a permit"):
            with self.subTest(text=text):
                self.assertTrue(aeo._is_question(text))

    def test_more_languages(self):
        for text in ("Скільки коштує оренда", "Чи можна здавати в суборенду",
                     "Ile kosztuje wynajem", "Kolik stojí nájem", "Hoeveel kost huren",
                     "Vad kostar hyran", "Πόσο κοστίζει το ενοίκιο", "Combien coûte le loyer",
                     "Le dépôt est-il remboursable", "Bao nhiêu tiền thuê",
                     "Depozito iade edilir mi"):
            with self.subTest(text=text):
                self.assertTrue(aeo._is_question(text))
        self.assertFalse(aeo._is_question("Что-то новое"))


class Structure(Base):
    PROSE = "".join(f"<p>{TEXT}</p>" for _ in range(7))

    def test_definition_list_is_structure(self):
        dl = "<dl>" + "".join(f"<dt>Term {i}</dt><dd>Meaning {i}</dd>" for i in range(6)) + "</dl>"
        self.assertNotIn("no-structure", self.answer(html_g13(self.PROSE + dl)))

    def test_share_button_and_layout_table_are_not_structure(self):
        share = "<ul class='share-buttons'><li><a href='#'>Share</a></li></ul>"
        self.assertIn("no-structure", self.answer(html_g13(self.PROSE + share)))
        layout = f"<table role='presentation'><tr><td>{self.PROSE}</td></tr></table>"
        self.assertIn("no-structure", self.answer(html_g13(layout)))

    def test_thai_volume(self):
        thai = "<p>" + "การเช่าคอนโดในเมืองนี้มีค่าใช้จ่ายรายเดือนและเงินมัดจำสามเดือน" * 40 + "</p>"
        self.assertIn("no-structure", self.answer(html_g13(thai * 2, lang="th", tail=False)))


class JsonLd(Base):
    def test_yoast_id_references_are_resolved(self):
        graph = {"@context": "https://schema.org", "@graph": [
            {"@type": ["WebPage", "FAQPage"], "@id": SITE + "/#page",
             "mainEntity": [{"@id": SITE + "/#faq-question-1"}]},
            {"@type": "Question", "@id": SITE + "/#faq-question-1",
             "name": "Is there a pet fee in Springfield?",
             "acceptedAnswer": {"@type": "Answer", "text": "No."}}]}
        self.assertIn("jsonld-faq-invisible", self.ld(html_g13(jsonld=graph)))
        shown = html_g13("<h2>Is there a pet fee in Springfield?</h2>", jsonld=graph)
        self.assertNotIn("jsonld-faq-invisible", self.ld(shown))

    def test_iri_types(self):
        for name in ("https://schema.org/FAQPage", "http://schema.org/FAQPage", "schema:FAQPage"):
            data = faq()
            data["@type"] = name
            with self.subTest(name=name):
                self.assertIn("jsonld-faq-invisible", self.ld(html_g13(jsonld=data)))
        data = product(price="2100", rating="4.9", count="312")
        data["aggregateRating"]["@type"] = "https://schema.org/AggregateRating"
        data = {"@context": "https://schema.org", "@graph": [data["aggregateRating"]]}
        self.assertIn("jsonld-mismatch", self.ld(html_g13("<p>Rated 4.2 from 87 reviews</p>", jsonld=data)))

    def test_cents_against_decimal_comma(self):
        self.assertIn("jsonld-mismatch", self.ld(html_g13("<p>Preis pro Nacht: 19,99 €</p>",
                                                      jsonld=product("1999", "4.9", "312")
                                                      | {"aggregateRating": None})))
        self.assertNotIn("jsonld-mismatch", self.ld(html_g13("<p>Price: $1,600</p>",
                                                         jsonld=product("1600") | {"aggregateRating": None})))

    def test_integer_rating_is_not_the_scale(self):
        body = "<p>Rated 4.2 out of 5 from 87 reviews</p>"
        self.assertIn("jsonld-mismatch", self.ld(html_g13(body, jsonld=product("1600", "5", "87")
                                                      | {"offers": None})))
        self.assertIn("jsonld-mismatch", self.ld(html_g13(body, jsonld=product("1600", "4.2", "2")
                                                      | {"offers": None})))
        self.assertNotIn("jsonld-mismatch", self.ld(html_g13("<p>Rated 5 out of 5 from 87 reviews</p>",
                                                         jsonld=product("1600", "5", "87")
                                                         | {"offers": None})))

    def test_deep_and_value_object_price(self):
        offer = {"@type": "Offer", "priceSpecification": {"@type": "UnitPriceSpecification",
                                                          "price": "1600"}}
        data = {"@context": "https://schema.org", "@graph": [{"@type": "CollectionPage",
                "mainEntity": {"@type": "ItemList", "itemListElement": [
                    {"@type": "ListItem", "item": {"@type": "Product", "offers": [offer]}}]}}]}
        self.assertIn("jsonld-mismatch", self.ld(html_g13("<p>Only $2,100</p>", jsonld=data)))
        value = {"@context": "https://schema.org", "@type": "Offer", "price": {"@value": "1600"}}
        self.assertIn("jsonld-mismatch", self.ld(html_g13("<p>Only $2,100</p>", jsonld=value)))

    def test_microdata_hidden_price(self):
        body = ('<div itemscope itemtype="https://schema.org/Offer">'
                '<meta itemprop="price" content="1600"></div>'
                '<p hidden>$1,600</p><p>Now $2,100</p>')
        self.assertIn("microdata-mismatch", self.ld(html_g13(body)))

    def test_linked_or_split_question_is_visible(self):
        question = "What is Springfield's average rent?"
        for body in ('<h2>What is <a href="/springfield/">Springfield</a>\'s average rent?</h2>',
                     "<h2>What is <span>Spring</span><span>field</span>'s average rent?</h2>"):
            with self.subTest(body=body):
                self.assertEqual(self.ld(html_g13(body, jsonld=faq(question))), [])

    def test_scalar_main_entity_does_not_crash(self):
        for value in (5, True):
            data = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": value}
            with self.subTest(value=value):
                self.assertEqual(self.ld(html_g13(jsonld=data)), [])

    def test_german_thousands_in_markup(self):
        data = product("1.600") | {"aggregateRating": None}
        self.assertIn("jsonld-mismatch", self.ld(html_g13("<p>Miete 1.600 €</p>", jsonld=data)))
        self.assertNotIn("jsonld-mismatch", self.ld(html_g13("<p>Miete 1,60 €</p>", jsonld=data)))

    def test_empty_type(self):
        for value in ("", [], None, "  "):
            data = {"@context": "https://schema.org", "@type": value, "name": "Flat"}
            with self.subTest(value=value):
                self.assertIn("jsonld-no-type", self.ld(html_g13(jsonld=data)))
        for raw in ("null", '"hello"', "42"):
            with self.subTest(raw=raw):
                self.assertIn("jsonld-no-type", self.ld(html_g13(raw=raw)))
        self.assertEqual(self.ld(html_g13(jsonld={"@context": "https://schema.org"})), [])

    def test_visible_child_of_visibility_hidden(self):
        body = (f'<div style="visibility:hidden"><h2 style="visibility:visible">{QUESTION}'
                "</h2></div>")
        self.assertEqual(self.ld(html_g13(body, jsonld=faq())), [])
        hidden = (f'<div style="visibility:hidden"><span style="visibility:visible">x</span>'
                  f"<h2>{QUESTION}</h2></div>")
        self.assertIn("jsonld-faq-invisible", self.ld(html_g13(hidden, jsonld=faq())))
        none = (f'<div style="display:none"><h2 style="visibility:visible">{QUESTION}</h2></div>')
        self.assertIn("jsonld-faq-invisible", self.ld(html_g13(none, jsonld=faq())))

    def test_duplicate_blocks_give_one_finding(self):
        raw = json.dumps(faq())
        text = html_g13().replace("</head>", f'<script type="application/ld+json">{raw}</script>'
                              f'<script type="application/ld+json">{raw}</script></head>')
        self.assertEqual(self.ld(text), ["jsonld-faq-invisible"])


# ============================================================================
# test_129_g14.py
#
# 1.29 (g14): микроданные и RDFa, автор и дата, свежесть событий.
#
# * автор и дата микроданных и RDFa пропадали на страницах больше 4 КБ;
# * `<time>` в комментарии снова считался датой на больших страницах;
# * скрытая копия цены гасила `microdata-mismatch`, цена текстом скрытого
#   элемента не сверялась, `price` под чужим `vocab` сверялся;
# * пустые, безгодовые и вне сущности микроданные, `"0000-00-00"`, `"N/A"`,
#   `true` и `{"@id": "#"}` считались автором и датой;
# * статья в `WebPage.mainEntity`, `dateCreated`, `uploadDate` и организатор
#   события не считались;
# * `endDate: 9999-12-31` и огромный `grace_days` роняли прогон;
# * у события считался только первый `<time>`, вложенное в `mainEntity` и
#   микроданные `<time itemprop="startDate">` не читались;
# * отзыв 2024 года прятал устаревший год в заголовках раздела.
# ============================================================================


TODAY = datetime.date(2026, 11, 1)


def html_g14(body="", head="", jsonld=None, pad=0):
    ld = ""
    if jsonld is not None:
        ld = f'<script type="application/ld+json">{json.dumps(jsonld)}</script>'
    filler = ("<p>" + TEXT + "</p>") * pad
    return (f"<!doctype html><html lang=\"en\"><head><title>Rent in Springfield</title>"
            f"{head}{ld}</head><body><main><h1>Rent in Springfield</h1>{body}"
            f"<p>{TEXT}</p>{filler}</main></body></html>")


def product_g14(inner):
    return ('<div itemscope itemtype="https://schema.org/Product"><span itemprop="name">Flat</span>'
            '<div itemprop="offers" itemscope itemtype="https://schema.org/Offer">'
            f'{inner}</div></div>')


ARTICLE = '<div itemscope itemtype="https://schema.org/Article">{}</div>'
AUTH = '<meta name="author" content="Jane"><meta property="article:published_time" content="2025-01-01">'


class SiteG14(unittest.TestCase):
    def page(self, text):
        root = tempfile.mkdtemp(prefix="indexgap-129-")
        self.addCleanup(shutil.rmtree, root, True)
        with open(os.path.join(root, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(text)
        return core.load_pages(root, SITE)[0][0]

    def provenance(self, text):
        return {i[2] for i in aeo.check_provenance(self.page(text))}

    def mismatch(self, text):
        return [i for i in aeo.run([self.page(text)])["issues"] if i[2] == "microdata-mismatch"]


class InlineProvenance(SiteG14):
    MICRODATA = ('<div itemscope itemtype="https://schema.org/Article">'
                 '<span itemprop="author" itemscope itemtype="https://schema.org/Person">'
                 '<span itemprop="name">Jane Doe</span></span>'
                 '<time itemprop="datePublished" datetime="2026-03-01">1 March</time></div>')
    RDFA = ('<div vocab="https://schema.org/" typeof="Article">'
            '<span property="author">Jane Doe</span>'
            '<span property="datePublished" content="2026-03-01">1 March</span></div>')

    def test_large_pages_keep_inline_author_and_date(self):
        for body in (self.MICRODATA, self.RDFA):
            for pad in (0, 12):
                with self.subTest(body=body[:30], pad=pad):
                    text = html_g14(body, pad=pad)
                    self.assertEqual(len(text) >= 4096, bool(pad))
                    self.assertEqual(self.provenance(text), set())

    def test_publisher_named_by_attribute(self):
        body = ('<div itemscope itemtype="https://schema.org/Article">'
                '<div itemprop="publisher" itemscope itemtype="https://schema.org/Organization">'
                '<meta itemprop="name" content="Demo Press"></div>'
                '<meta itemprop="datePublished" content="2026-03-01"></div>')
        self.assertEqual(self.provenance(html_g14(body, pad=12)), set())

    def test_empty_yearless_unscoped_and_inert_do_not_count(self):
        for body in (ARTICLE.format('<meta itemprop="author" content="">'
                                    '<meta itemprop="datePublished" content="">'),
                     ARTICLE.format('<span itemprop="author"></span>'
                                    '<span itemprop="datePublished"></span>'),
                     ARTICLE.format('<meta itemprop="datePublished" content="soon">'),
                     '<div data-itemprop="author" data-property="datePublished">x</div>',
                     '<span itemprop="author">Jane</span>',
                     '<template>' + ARTICLE.format('<span itemprop="author">Jane</span>') + '</template>',
                     '<script>var t=\'<span itemprop="author">Jane</span>\';</script>'):
            with self.subTest(body=body[:60]):
                self.assertEqual(self.provenance(html_g14(body)), {"no-author", "no-date"})

    def test_commented_and_template_time_on_large_pages(self):
        for body in ('<!-- <time datetime="2019-01-01">1 Jan</time> -->',
                     '<template><time datetime="2019-01-01">1 Jan</time></template>'):
            for pad in (0, 12):
                with self.subTest(body=body[:20], pad=pad):
                    self.assertIn("no-date", self.provenance(html_g14(body, pad=pad)))

    def test_live_time_on_large_page_is_a_date(self):
        body = '<p>Open <time datetime="09:00">9</time>, updated <time datetime="2026-03-01">1 March</time></p>'
        self.assertNotIn("no-date", self.provenance(html_g14(body, pad=12)))


class JsonLdProvenance(SiteG14):
    def ld(self, **fields):
        return {"@context": "https://schema.org", "@type": "Article", "headline": "Rent", **fields}

    def test_garbage_values_are_not_provenance(self):
        for fields in ({"datePublished": "0000-00-00", "author": "N/A"},
                       {"datePublished": True, "author": True},
                       {"datePublished": "null", "author": "null"},
                       {"datePublished": "2025-01-01", "publisher": {"@id": "#"}}):
            with self.subTest(fields=fields):
                found = self.provenance(html_g14(jsonld=self.ld(**fields)))
                self.assertIn("no-author", found)
                if fields["datePublished"] != "2025-01-01":
                    self.assertIn("no-date", found)

    def test_nested_article_and_other_date_keys(self):
        nested = {"@context": "https://schema.org", "@type": "WebPage",
                  "mainEntity": {"@type": "Article", "datePublished": "2026-10-01",
                                 "author": {"@type": "Person", "name": "Jane Doe"}}}
        part = {"@context": "https://schema.org", "@type": "WebPage",
                "hasPart": [{"@type": "Article", "datePublished": "2026-10-01",
                             "author": "Jane Doe"}]}
        for ld in (nested, part, self.ld(dateCreated="2026-10-01", author="Jane"),
                   {"@context": "https://schema.org", "@type": "VideoObject",
                    "uploadDate": "2026-10-01", "author": "Jane"}):
            with self.subTest(ld=str(ld)[:60]):
                self.assertEqual(self.provenance(html_g14(jsonld=ld)), set())

    def test_event_organizer_is_an_organisation(self):
        ld = {"@context": "https://schema.org", "@type": "MusicEvent", "name": "Concert",
              "startDate": "2026-12-20", "organizer": {"@type": "Organization", "name": "Demo Hall"}}
        self.assertNotIn("no-author", self.provenance(html_g14(jsonld=ld)))

    def test_id_reference_still_counts(self):
        self.assertTrue(aeo._filled({"@id": "https://demo.example/#organization"}))
        self.assertFalse(aeo._filled(True))


class MicrodataPrice(SiteG14):
    def test_hidden_copy_does_not_hide_a_mismatch(self):
        for copy in ('<span style="display:none">$999</span>', '<span hidden>$999</span>'):
            with self.subTest(copy=copy):
                body = product_g14(f'<meta itemprop="price" content="999">{copy}<p>Rent: $1,600.</p>')
                self.assertEqual(len(self.mismatch(html_g14(body, AUTH))), 1)

    def test_hidden_element_text_price(self):
        body = product_g14('<span itemprop="price" style="display:none">999</span><p>Rent: $1,600.</p>')
        self.assertEqual(len(self.mismatch(html_g14(body, AUTH))), 1)

    def test_visible_element_text_and_tabs_stay_quiet(self):
        for body in (product_g14('<span itemprop="price">1600</span><p>Rent: $1,600.</p>'),
                     product_g14('<button aria-controls="t2">More</button><div id="t2" hidden>'
                             '<span itemprop="price">999</span></div><p>Rent: $1,600.</p>')):
            with self.subTest(body=body[-80:]):
                self.assertEqual(self.mismatch(html_g14(body, AUTH)), [])

    def test_other_vocabulary_and_declared_prefix(self):
        other = ('<div vocab="http://purl.org/goodrelations/v1#" typeof="Offering">'
                 '<span property="price" content="999"></span><p>Rent: $1,600.</p></div>')
        self.assertEqual(self.mismatch(html_g14(other, AUTH)), [])
        prefixed = ('<div prefix="s: https://schema.org/" typeof="s:Offer">'
                    '<meta property="s:price" content="999"><p>Rent: $1,600.</p></div>')
        self.assertEqual(len(self.mismatch(html_g14(prefixed, AUTH))), 1)


class Freshness(SiteG14):
    def event(self, body="", jsonld=None):
        return self.page(html_g14(body, jsonld=jsonld))

    def stale(self, page, cfg=None):
        return [i[2] for i in freshness.check([page], cfg, today=TODAY)["issues"]]

    def test_far_future_end_date_does_not_crash(self):
        ld = {"@context": "https://schema.org", "@type": "ExhibitionEvent",
              "startDate": "2020-01-01", "endDate": "9999-12-31"}
        self.assertEqual(self.stale(self.event(jsonld=ld)), [])

    def test_huge_grace_days_do_not_crash(self):
        ld = {"@context": "https://schema.org", "@type": "Event", "startDate": "2025-01-10"}
        for grace in (3000000, 1e9, 99999999999):
            with self.subTest(grace=grace):
                self.assertEqual(self.stale(self.event(jsonld=ld), {"grace_days": grace}), [])

    def test_latest_time_counts(self):
        ld = {"@context": "https://schema.org", "@type": "MusicEvent", "name": "Concert"}
        body = ('<time datetime="2024-05-01">Announced</time> '
                '<time datetime="2026-12-20">Concert night</time>')
        self.assertEqual(self.stale(self.event(body, ld)), [])

    def test_event_in_main_entity(self):
        ld = {"@context": "https://schema.org", "@type": "WebPage",
              "mainEntity": {"@type": "Event", "startDate": "2025-03-10", "endDate": "2025-03-12"}}
        self.assertEqual(self.stale(self.event(jsonld=ld)), ["stale-event"])

    def test_item_list_archive_is_not_an_event(self):
        ld = {"@context": "https://schema.org", "@type": "ItemList", "itemListElement": [
            {"@type": "ListItem", "item": {"@type": "Event", "startDate": "2025-03-10"}}]}
        self.assertEqual(self.stale(self.event(jsonld=ld)), [])

    def test_microdata_time_event(self):
        body = ('<div itemscope itemtype="https://schema.org/Event"><span itemprop="name">Gig</span>'
                '<time itemprop="startDate" datetime="2025-02-14">14 Feb</time></div>')
        self.assertEqual(self.stale(self.event(body)), ["stale-event"])


class StaleYear(unittest.TestCase):
    def pages(self, review):
        out = []
        for i in range(8):
            ld = {"@context": "https://schema.org", "@type": "LocalBusiness",
                  "name": f"Plumber {i}", "datePublished": "2026-10-01"}
            if review:
                ld["review"] = {"@type": "Review", "datePublished": "2024-06-01",
                                "author": "Sam", "reviewBody": "Fine."}
            title = f"Best plumbers in Town{i} 2024"
            out.append(core.Page(path=f"/x/{i}.html", url=f"{SITE}/plumbing/t{i}/", title=title,
                                 headings=[(1, title)], jsonld=[json.dumps(ld)]))
        return out

    def test_nested_review_date_is_not_the_page_date(self):
        for review in (False, True):
            with self.subTest(review=review):
                found = signals.stale_years(self.pages(review), TODAY)
                self.assertEqual(len(found), 1)


# ============================================================================
# test_aeo_rtl.py
#
# RTL-вопросы: знак U+061F не должен превращать восемь вопросов в ноль.
#
# Фикстуры воспроизводят девять заголовков туристического гайда на ar/fa/ur:
# восемь вопросов и один пример. Вместе с обвязкой страницы было 23 H2/H3.
# Порог 30% остаётся прежним; один вопрос не освобождает всю страницу от проверки.
# ============================================================================


BODY_HEADINGS = {
    "ar": [
        "هل يمكن للمرأة السفر إلى تايلاند بمفردها؟",
        "هل تُرفض طلبات غير المتزوجات بمعدل أعلى؟",
        "هل يلزم زوج مرافق أو موافقة الوالدين أو شهادة زواج؟",
        "ما الذي ينبغي مراجعته قبل تقديم Form B14؟",
        "كيف يمكن شرح رحلة فردية بوضوح؟",
        "هل ينبغي كتابة خطاب توضيحي؟",
        "ما الذي ينبغي تجهيزه قبل الوصول؟",
        "من رفض: خدمة تقديم الطلب أم القنصلية أم شركة الطيران؟",
        "مثال: أول عطلة دون مرافق ودون خطاب من جهة العمل"
    ],
    "fa": [
        "آیا یک زن می‌تواند به‌تنهایی به تایلند سفر کند؟",
        "آیا درخواست زنان مجرد بیشتر رد می‌شود؟",
        "آیا همراهی همسر، رضایت والدین یا سند ازدواج لازم است؟",
        "پیش از ارسال Form B14 چه چیزهایی را بررسی کنید؟",
        "چگونه سفر تنهایی را روشن توضیح دهید؟",
        "آیا نامه توضیحی بنویسید؟",
        "برای زمان ورود چه چیزهایی آماده داشته باشید؟",
        "چه کسی نپذیرفته است: خدمات ارسال درخواست، کنسولگری یا شرکت هواپیمایی؟",
        "مثال: نخستین سفر تنهایی بدون نامه اشتغال"
    ],
    "ur": [
        "کیا خاتون اکیلے تایلند جا سکتی ہیں؟",
        "کیا غیر شادی شدہ خواتین کی درخواستیں زیادہ مسترد ہوتی ہیں؟",
        "کیا شوہر کی ہمراہی، والدین کی اجازت یا شادی کا سرٹیفکیٹ چاہیے؟",
        "Form B14 جمع کرانے سے پہلے کیا جانچیں؟",
        "اکیلے سفر کا منصوبہ واضح کیسے کریں؟",
        "کیا وضاحتی خط لکھنا چاہیے؟",
        "آمد کے لیے کیا تیار رکھیں؟",
        "انکار کس نے کیا: درخواست کی خدمت نے، قونصل خانے نے یا فضائی کمپنی نے؟",
        "مثال: پہلی بار اکیلے تعطیلات پر جانا، ملازمت کا خط نہ ہونا"
    ]
}


class TestRtlQuestionHeadings(unittest.TestCase):
    def page(self, headings, lang="en", chrome=0, entity=False):
        with tempfile.TemporaryDirectory(prefix="indexgap-rtl-headings-") as root:
            path = Path(root) / "index.html"
            h2 = "".join("<h2>" + escape(h) + "</h2><p>Answer text.</p>" for h in headings)
            if entity:
                h2 = h2.replace("؟", "&#x061F;")
            path.write_text(
                f'<html lang="{lang}"><head><title>Guide</title></head>'
                f'<body><main><h1>Guide</h1>{h2}</main><footer>'
                + "<h2>Navigation</h2>" * chrome + "</footer></body></html>",
                encoding="utf-8")
            return core.load_page(str(path), root, "https://example.com")

    def codes(self, page):
        return [issue[2] for issue in aeo.check_extractable(page)]

    def test_rendered_rtl_body_questions_clear_the_existing_share_threshold(self):
        for lang, headings in BODY_HEADINGS.items():
            with self.subTest(lang=lang):
                page = self.page(headings, lang, chrome=14)
                subheads = [text for level, text in page.headings if level >= 2]
                self.assertEqual(len(headings), 9)
                self.assertEqual(len(subheads), 23)
                self.assertEqual(sum(bool(aeo.QUESTION.search(h)) for h in subheads), 8)
                self.assertNotIn("no-question-headings", self.codes(page))

    def test_rtl_question_html_entity_is_decoded_before_the_check(self):
        page = self.page(BODY_HEADINGS["ur"], "ur", chrome=14, entity=True)
        self.assertNotIn("no-question-headings", self.codes(page))

    def test_ascii_and_fullwidth_question_marks_remain_supported(self):
        for lang, headings in {
            "en": ["Visa documents?", "Permitted route?", "Who decides entry?"],
            "zh": ["需要哪些文件？", "可以独自旅行吗？", "谁决定入境？"],
        }.items():
            with self.subTest(lang=lang):
                self.assertNotIn("no-question-headings", self.codes(self.page(headings, lang)))

    # Утверждения, а не вопросы без «؟». Раньше тут снимали «؟» с вопросов, но
    # «هل يمكن…», «آیا…», «کیا…» остаются вопросами и без знака: вопрос делает
    # слово в начале, и пакет теперь его видит.
    DECLARATIVE = {
        "ar": ["الوثائق المطلوبة للتأشيرة", "رسوم التأشيرة والدفع", "مدة معالجة الطلب",
               "تذكرة العودة أو المغادرة", "الحجز في الفندق", "إثبات التمويل",
               "خطاب التوضيح", "الوصول إلى تايلاند", "مثال: أول عطلة دون مرافق"],
        "fa": ["مدارک لازم برای ویزا", "هزینه ویزا و پرداخت", "زمان بررسی درخواست",
               "بلیط بازگشت یا ادامه سفر", "رزرو هتل", "مدرک تمکن مالی",
               "نامه توضیحی", "ورود به تایلند", "نمونه: نخستین سفر تنها"],
        "ur": ["ویزا کے لیے ضروری دستاویزات", "ویزا فیس اور ادائیگی", "درخواست کی کارروائی کا وقت",
               "واپسی یا آگے کا ٹکٹ", "ہوٹل کی بکنگ", "مالی ثبوت",
               "وضاحتی خط", "تایلند آمد", "مثال: پہلی تنہا چھٹی"],
    }

    def test_declarative_rtl_headings_still_report_a_low_question_share(self):
        for lang, headings in self.DECLARATIVE.items():
            with self.subTest(lang=lang):
                self.assertEqual(sum(bool(aeo.QUESTION.search(h)) for h in headings), 0)
                self.assertIn("no-question-headings", self.codes(self.page(headings, lang)))

    def test_one_rtl_question_does_not_disable_the_share_check(self):
        for lang, headings in BODY_HEADINGS.items():
            with self.subTest(lang=lang):
                page = self.page([headings[0]] + self.DECLARATIVE[lang][1:], lang)
                self.assertIn("no-question-headings", self.codes(page))

    def test_question_mark_inside_a_declarative_heading_is_not_enough(self):
        self.assertFalse(aeo.QUESTION.search("علامة ؟ داخل النص وليست في نهايته"))


# ============================================================================
# test_prose_blocks.py
#
# Абзац — это проза: таблица, список определений и блок кода ею не являются.
#
# Прогон по собранному сайту событий дал `long-paragraph` на 43 страницах из 87.
# Из 55 блоков длиннее 900 символов абзацем прозы был один. 53 — таблицы,
# склеенные в строку «подпись заголовки ячейка ячейка …», ещё один — `<dl>` на
# /ai-facts, все `<dt>` и `<dd>` подряд. На сайте документации самого пакета то
# же давали `<pre>` с выводом `--help`.
#
# Причина одна: абзац закрывался только на `</p>`, `</div>`, `</section>`,
# `</li>` и на открытии `<p>` и заголовка. Ячейка, строка таблицы, `<dt>` и
# `<pre>` буфер не закрывали, и всё между двумя такими границами становилось
# одним «абзацем». Совет «разбей подзаголовками» для таблицы вреден, а первым
# абзацем страницы, которая начинается с таблицы, оказывалась её подпись.
# ============================================================================


SITE_PROSEBLOCKS = "https://example.com"
# Около двухсот символов: обычный абзац, к длине которого вопросов нет.
PROSE = ("Смена экскаватора стоит 18000 рублей за восемь часов работы на объекте, "
         "включая доставку техники в пределах города и работу машиниста. Каждый "
         "следующий час оплачивается отдельно по тарифу.")
# Настоящий длинный абзац: больше тысячи символов прозы подряд.
LONG_PROSE = " ".join([PROSE] * 6)
CAPTION = "Сравнение тарифов на аренду строительной техники"


def table(rows=25, caption=CAPTION):
    body = "".join(
        f"<tr><td>Тариф номер {i}</td><td>{i * 1000} рублей за смену</td>"
        f"<td>Доставка включена в цену</td></tr>" for i in range(rows))
    return (f"<table><caption>{caption}</caption><thead><tr><th>Тариф</th><th>Цена</th>"
            f"<th>Условия</th></tr></thead><tbody>{body}</tbody></table>")


def doc(body):
    return ("<!doctype html><html lang=\"ru\"><head><title>Аренда техники</title></head>"
            f"<body><main><h1>Аренда техники</h1>{body}</main></body></html>")


class Fixture(unittest.TestCase):
    def page(self, text, name="index.html"):
        root = tempfile.mkdtemp(prefix="indexgap-prose-")
        self.addCleanup(shutil.rmtree, root, True)
        with open(os.path.join(root, name), "w", encoding="utf-8") as fh:
            fh.write(text)
        return core.load_pages(root, SITE_PROSEBLOCKS)[0][0]

    def codes(self, page):
        return [i[2] for i in aeo.check_answer(page) + aeo.check_extractable(page)]


class TestTable(Fixture):
    def test_fixture_is_what_the_names_say(self):
        """Таблица на полторы тысячи символов и абзацы по двести — как в задаче."""
        page = self.page(doc(table()))
        self.assertGreater(len(page.text), 1500)
        self.assertTrue(150 < len(PROSE) < 250, len(PROSE))
        self.assertTrue(1000 < len(LONG_PROSE) < 1200, len(LONG_PROSE))

    def test_table_is_not_a_long_paragraph(self):
        page = self.page(doc(f"<p>{PROSE}</p>{table()}<p>{PROSE}</p>"))
        self.assertEqual(page.paragraphs, [PROSE, PROSE])
        self.assertNotIn("long-paragraph", self.codes(page))

    def test_long_prose_is_still_reported(self):
        page = self.page(doc(f"<p>{PROSE}</p><p>{LONG_PROSE}</p>{table()}"))
        self.assertIn("long-paragraph", self.codes(page))

    def test_table_keeps_its_place_in_the_text_and_counters(self):
        """Текст, слова, хэш и счётчик таблиц считаются не из абзацев."""
        page = self.page(doc(f"<p>{PROSE}</p>{table()}"))
        self.assertIn(CAPTION, page.text)
        self.assertIn("Тариф номер 24 24000 рублей за смену", page.text)
        self.assertEqual(page.blocks["table"], 1)
        self.assertEqual(page.blocks["p"], 1)
        bare = self.page(doc(f"<p>{PROSE}</p>"))
        self.assertGreater(page.word_count, bare.word_count + 200)
        other = self.page(doc(f"<p>{PROSE}</p>{table().replace('24000', '25000')}"))
        self.assertNotEqual(page.content_hash, other.content_hash)

    def test_first_paragraph_is_not_the_caption(self):
        """Страница начинается с таблицы — прямой ответ всё равно ищется в прозе."""
        page = self.page(doc(f"{table()}<p>{PROSE}</p>"))
        self.assertEqual(page.paragraphs[0], PROSE)
        self.assertEqual(self.codes(page), [])

    def test_text_around_the_table_does_not_stick_to_it(self):
        """`<p>` без закрывающего тега и голый текст в обёртке — отдельные блоки."""
        page = self.page(doc(f"<p>{PROSE}{table()}<div>{PROSE}{table()}{PROSE}</div>"))
        self.assertEqual(page.paragraphs, [PROSE, PROSE, PROSE])

    def test_page_that_is_only_a_table_still_has_blocks(self):
        """
        Ноль абзацев дал бы предупреждение «цитировать нечего» — про страницу,
        на которой есть таблица. Когда прозы нет, блоками служат ячейки, каждая
        отдельно; подпись среди них не появляется никогда — это заголовок.
        """
        page = self.page(doc(table()))
        self.assertIn("Доставка включена в цену", page.paragraphs)
        self.assertNotIn(CAPTION, " ".join(page.paragraphs))
        self.assertLess(max(len(p) for p in page.paragraphs), 60)
        codes = self.codes(page)
        self.assertNotIn("no-answer", codes)
        self.assertNotIn("long-paragraph", codes)

    def test_paragraph_inside_a_layout_table_is_a_paragraph(self):
        """Вёрстка таблицами: текст лежит в `<td><p>`, и это обычные абзацы."""
        page = self.page(
            "<html><head><title>Аренда техники</title></head><body><table><tr>"
            f"<td>Меню сайта</td><td><h1>Аренда</h1><p>{PROSE}</p><p>{PROSE}</p></td>"
            "</tr></table><div>Все права защищены, 2003</div></body></html>")
        self.assertEqual(page.paragraphs[:2], [PROSE, PROSE])

    def test_nested_table_is_still_a_table(self):
        inner = "<table><tr><td>Вложенная ячейка с данными о цене</td></tr></table>"
        page = self.page(doc(f"<p>{PROSE}</p><table><tr><td><p>{PROSE}</p>{inner}</td></tr></table>"))
        self.assertEqual(page.paragraphs, [PROSE, PROSE])


class TestDefinitionList(Fixture):
    def pairs(self, count=20):
        return "".join(
            f"<dt>Показатель номер {i}</dt><dd>Значение показателя номер {i} за прошлый год "
            f"составило {i * 7} процентов.</dd>" for i in range(count))

    def test_each_term_with_its_definition_is_a_block(self):
        page = self.page(doc(f"<p>{PROSE}</p><dl>{self.pairs()}</dl><p>{PROSE}</p>"))
        self.assertEqual(len(page.paragraphs), 22)
        self.assertEqual(page.paragraphs[1],
                         "Показатель номер 0 Значение показателя номер 0 за прошлый год "
                         "составило 0 процентов.")
        self.assertNotIn("long-paragraph", self.codes(page))

    def test_pairs_wrapped_in_div_and_terms_sharing_a_definition(self):
        """`<dl><div>` разрешён в HTML5; два `<dt>` подряд — один блок с их `<dd>`."""
        page = self.page(doc(
            "<dl><div><dt>Категория продукта</dt><dd>Программа для учёта аренды.</dd></div>"
            "<div><dt>Основана</dt><dt>Запущена</dt><dd>В 2019 году в Казани.</dd>"
            "<dd>Публичный запуск — в 2020 году.</dd></div></dl>"))
        self.assertEqual(page.paragraphs, [
            "Категория продукта Программа для учёта аренды.",
            "Основана Запущена В 2019 году в Казани. Публичный запуск — в 2020 году."])

    def test_text_before_the_list_does_not_stick_to_the_first_term(self):
        page = self.page(doc(f"<div>{PROSE}<dl>{self.pairs(2)}</dl>{PROSE}</div>"))
        self.assertEqual(page.paragraphs[0], PROSE)
        self.assertEqual(page.paragraphs[-1], PROSE)
        self.assertEqual(len(page.paragraphs), 4)

    def test_long_definition_is_still_reported(self):
        """Определение на тысячу символов — такой же длинный блок, как абзац."""
        page = self.page(doc(f"<p>{PROSE}</p><dl><dt>Условия</dt><dd>{LONG_PROSE}</dd></dl>"))
        self.assertIn("long-paragraph", self.codes(page))


class TestPreformatted(Fixture):
    CODE = "\n".join(f"line_{i} = compute(value_{i}, other_{i})" for i in range(40))

    def test_code_block_is_not_a_paragraph(self):
        """В Markdown блоки кода из абзацев вырезались всегда; в HTML — нет."""
        page = self.page(doc(f"<p>{PROSE}</p><pre><code>{self.CODE}</code></pre><p>{PROSE}</p>"))
        self.assertEqual(page.paragraphs, [PROSE, PROSE])
        self.assertNotIn("long-paragraph", self.codes(page))
        self.assertIn("line_39 = compute(value_39, other_39)", page.text)

    def test_code_first_does_not_become_the_answer(self):
        page = self.page(doc(f"<pre>{self.CODE}</pre><p>{PROSE}</p>"))
        self.assertEqual(page.paragraphs[0], PROSE)


class TestMarkdown(Fixture):
    ROWS = "\n".join(f"| Тариф номер {i} | {i * 1000} рублей за смену | Доставка включена в цену |"
                     for i in range(25))
    TABLE = "| Тариф | Цена | Условия |\n|---|:---:|---|\n" + ROWS

    def md(self, body):
        return self.page(f"---\ntitle: Аренда техники\n---\n\n{body}\n", "index.md")

    def test_pipe_table_is_not_a_long_paragraph(self):
        page = self.md(f"{PROSE}\n\n{self.TABLE}\n\n{PROSE}")
        self.assertEqual(page.paragraphs, [PROSE, PROSE])
        self.assertNotIn("long-paragraph", self.codes(page))
        self.assertEqual(page.blocks["table"], 1)
        self.assertIn("Тариф номер 24", page.text)

    def test_table_without_outer_pipes_and_text_right_above_it(self):
        rows = "\n".join(f"Тариф номер {i} | {i * 1000} рублей за смену" for i in range(40))
        page = self.md(f"{PROSE}\nТариф | Цена\n--- | ---\n{rows}\n\n{PROSE}")
        self.assertEqual(page.paragraphs, [PROSE, PROSE])

    def test_table_first_does_not_become_the_answer(self):
        page = self.md(f"{self.TABLE}\n\n{PROSE}")
        self.assertEqual(page.paragraphs[0], PROSE)
        self.assertEqual(self.codes(page), [])

    def test_page_that_is_only_a_table_still_has_blocks(self):
        page = self.md(self.TABLE)
        self.assertIn("Доставка включена в цену", page.paragraphs)
        self.assertNotIn("no-answer", self.codes(page))
        self.assertNotIn("long-paragraph", self.codes(page))

    def test_table_written_in_tags_is_not_a_paragraph(self):
        """Так таблицы записаны в исходниках сайта событий: `<table>` внутри Markdown."""
        page = self.md(f"{PROSE}\n\n<div class=\"table-scroll\">\n{table()}\n</div>\n\n{PROSE}")
        self.assertEqual(page.paragraphs, [PROSE, PROSE])
        self.assertNotIn("long-paragraph", self.codes(page))
        self.assertIn("Тариф номер 24", page.text)
        only = self.md(table())
        self.assertTrue(only.paragraphs)
        self.assertNotIn("no-answer", self.codes(only))

    def test_dashes_in_prose_are_not_a_table(self):
        """Строка с чертой и тире — не разделитель таблицы."""
        text = "Цена — 18000 рублей | доставка включена\nв стоимость смены - без доплат."
        page = self.md(f"{text}\n\n{PROSE}")
        self.assertEqual(len(page.paragraphs), 2)
        self.assertIn("доставка включена", page.paragraphs[0])

    def test_list_items_are_separate_blocks(self):
        """В HTML каждый `<li>` — свой блок; список в Markdown был одним."""
        items = "\n".join(f"- Пункт списка номер {i}: доставка включена\n  в цену смены"
                          for i in range(25))
        page = self.md(f"{PROSE}\n{items}\n\n1. Первый шаг: оставить заявку\n2) Второй шаг\n\n{PROSE}")
        self.assertEqual(len(page.paragraphs), 29)
        self.assertEqual(page.paragraphs[0], PROSE)
        self.assertEqual(page.paragraphs[1], "Пункт списка номер 0: доставка включена в цену смены")
        self.assertEqual(page.paragraphs[26:28], ["Первый шаг: оставить заявку", "Второй шаг"])
        self.assertNotIn("long-paragraph", self.codes(page))

    def test_long_prose_is_still_reported(self):
        page = self.md(f"{PROSE}\n\n{LONG_PROSE}")
        self.assertIn("long-paragraph", self.codes(page))


if __name__ == "__main__":
    unittest.main()
