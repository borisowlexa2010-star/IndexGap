# -*- coding: utf-8 -*-
"""
Сверка фактов со строкой датасета: связь страницы со строкой, даты, постоянные, расчёты, дрейф.

Собрано из:
- test_129_g02.py — 1.29 (g02): даты, время и единицы в сверке фактов; связь страницы со строкой.
- test_129_g03.py — 1.29 (g03): постоянные сайта, единицы в названиях колонок, расчёты из строки
- test_130_facts.py — 1.30 (facts): годы и даты против колонок строки (#22), цены, перепутанные
- test_canonical_and_derived.py — 1.24: два случая, когда отчёт был зеленее, чем сайт.
- test_dataset_binding.py — Связь страниц со строками датасета — то, на чём держится главная проверка.
- test_facts_history.py — 1.22: цифры, разошедшиеся между языковыми версиями, и история прогонов.
"""

import contextlib
import copy
import csv
import datetime
from datetime import date
import io
import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import language  # noqa: F401  — закрепляет русский язык вывода

from indexgap import cli, content, core, settings, facts, freshness, checks, history
from indexgap.core import _parse_frontmatter
from indexgap.generate import slugify


# ============================================================================
# test_129_g02.py
#
# 1.29 (g02): даты, время и единицы в сверке фактов; связь страницы со строкой.
# ============================================================================


SITE = "https://demo.example"
FILLER = " ".join("Newcomers usually compare several listings before they sign anything." for _ in range(6))


class Site:
    def __init__(self, case):
        self.root = tempfile.mkdtemp(prefix="indexgap-129-g02-")
        case.addCleanup(shutil.rmtree, self.root, True)

    def page(self, path, title, body, head=""):
        folder = os.path.join(self.root, path.strip("/"))
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
                     f'<title>{title}</title>{head}</head><body><main><h1>{title}</h1>'
                     f'<p>{body}</p><p>{FILLER}</p></main></body></html>')

    def run(self, rows, keyword="keyword"):
        pages, _ = core.load_pages(self.root, SITE)
        return content.run(pages, rows, keyword, self.root, fact_units=["minutes", "months"])


def by_code(result, code):
    return {i[1].rstrip("/").rsplit("/", 1)[-1]: str(i[3]) for i in result["issues"] if i[2] == code}


ROWS = [
    {"keyword": "alpha", "rent": "$1,450", "deposit": "3 months", "commute": "34 minutes"},
    {"keyword": "beta", "rent": "$1,600", "deposit": "2 months", "commute": "29 minutes"},
    {"keyword": "gamma", "rent": "$1,300", "deposit": "2 months", "commute": "27 minutes"},
    {"keyword": "delta", "rent": "$1,350", "deposit": "3 months", "commute": "41 minutes"},
]


def rows_with(column, values):
    return [dict(r, **{column: v}) for r, v in zip(ROWS, values)]


class DatesInCells(unittest.TestCase):
    def check(self, column, values, bodies):
        site = Site(self)
        for row, body in zip(ROWS, bodies):
            site.page(f"/{row['keyword']}/", f"Guide to {row['keyword']}", body)
        return site.run(rows_with(column, values))

    def test_month_name_dates_are_not_row_numbers(self):
        result = self.check("checked", ["18 Nov 2026", "Nov 18, 2026", "18 November 2026", "November 18, 2026"], [
            "Rent is $1,450 a month, deposit 18 months, commute 34 minutes.",
            "Rent is $18 a month, deposit 2 months, commute 29 minutes.",
            "Rent is $1,300 a month, deposit 2 months, commute 18 minutes.",
            "Rent is $1,350 a month, deposit 3 months, commute 41 minutes, or $2026 per year."])
        crit = by_code(result, "unsupported-number")
        self.assertEqual(set(crit), {"alpha", "beta", "gamma", "delta"})
        self.assertIn("18", crit["alpha"])
        self.assertIn("2026", crit["delta"])

    def test_clock_times_and_short_dates_are_not_counts(self):
        result = self.check("opens", ["8:30", "9:15", "10:45", "9:00-18:00"], [
            "Rent is $1,450 a month, deposit 3 months, commute 30 minutes.",
            "Rent is $1,600 a month, deposit 15 months, commute 29 minutes.",
            "Rent is $1,300 a month, deposit 2 months, commute 45 minutes.",
            "Rent is $1,350 a month, deposit 9 months, commute 41 minutes."])
        self.assertEqual(set(by_code(result, "unsupported-number")), {"alpha", "beta", "gamma", "delta"})
        result = self.check("checked", ["11/2026", "18/11/26", "2026-11", "11/18/26"], [
            "Rent is $1,450 a month, deposit 11 months, commute 34 minutes.",
            "Rent is $1,600 a month, deposit 2 months, commute 18 minutes.",
            "Rent is $1,300 a month, deposit 11 months, commute 27 minutes.",
            "Rent is $1,350 a month, deposit 3 months, commute 26 minutes."])
        self.assertEqual(set(by_code(result, "unsupported-number")), {"alpha", "beta", "gamma", "delta"})

    def test_correct_page_with_times_and_dates_stays_clean(self):
        result = self.check("hours", ["9:00-18:00", "10:00-19:00", "8:30-17:30", "9:00-18:00"], [
            "Rent is $1,450 a month and the office is open from 9:00 am to 6:00 pm.",
            "Rent is $1,600 a month and the office is open from 10 am to 7 pm.",
            "Rent is $1,300 a month and the office is open from 8:30 am to 5:30 pm.",
            "Rent is $1,350 a month, deposit 3 months, commute 41 minutes."])
        self.assertEqual(by_code(result, "unsupported-number"), {})
        self.assertEqual(by_code(result, "check-by-eye"), {})

    def test_ordinal_and_kana_dates_match_the_row(self):
        result = self.check("deadline", ["2026-12-31", "2027-01-15", "2027-02-28", "2027-03-10"], [
            "Rent is $1,450 a month. Applications close on December 31st.",
            "Rent is $1,600 a month. Applications close on January 15th, 2027.",
            "Rent is $1,300 a month. The 3rd deadline is February 28th.",
            "締切は2027年3月10日です。"])
        self.assertEqual(by_code(result, "check-by-eye"), {})


class Measures(unittest.TestCase):
    def test_seconds_nights_decades_are_measures(self):
        site = Site(self)
        bodies = ["Rent is $1,450 a month, deposit 3 months, the commute is 34 seconds.",
                  "Rent is $1,600 a month, deposit 2 nights, commute 29 minutes.",
                  "Rent is $1,300 a month, deposit 2 months, commute 27 minutes.",
                  "Rent is $1,350 a month, deposit 3 decades, commute 41 sec."]
        for row, body in zip(ROWS, bodies):
            site.page(f"/{row['keyword']}/", f"Guide to {row['keyword']}", body)
        eye = by_code(site.run(ROWS), "check-by-eye")
        self.assertIn("34", eye.get("alpha", ""))
        self.assertIn("2", eye.get("beta", ""))
        self.assertIn("41", eye.get("delta", ""))
        self.assertIn("3", eye.get("delta", ""))

    def test_hours_and_minutes_compound(self):
        site = Site(self)
        rows = [dict(ROWS[0], commute="90 minutes")] + ROWS[1:]
        for row in rows:
            site.page(f"/{row['keyword']}/", f"Guide to {row['keyword']}",
                      f"Rent is {row['rent']} a month and the commute takes {row['commute']}.")
        site.page("/alpha/", "Guide to alpha", "Rent is $1,450 a month; the commute takes 1 hour 30 minutes.")
        result = site.run(rows)
        self.assertEqual(by_code(result, "unsupported-number"), {})
        site.page("/alpha/", "Guide to alpha", "Rent is $1,450 a month; the commute takes 1 hour 20 minutes.")
        self.assertIn("alpha", by_code(site.run(rows), "unsupported-number"))


class Binding(unittest.TestCase):
    def build(self, keys, folder="rent", head=None):
        site = Site(self)
        for row in ROWS:
            if row["keyword"] in keys:
                site.page(f"/{folder}/{keys[row['keyword']]}/", f"Renting in {row['keyword'].title()}",
                          f"A flat costs about {row['rent']} a month.", head(row) if head else "")
        return site

    def test_stamped_meta_keyword_does_not_override_slug(self):
        site = Site(self)
        for row in ROWS:
            site.page(f"/rent/{row['keyword']}/", f"Renting in {row['keyword'].title()}",
                      "A flat costs about $1,450 a month.", '<meta name="keyword" content="alpha">')
        result = site.run(ROWS)
        self.assertEqual(set(by_code(result, "unsupported-number")), {"beta", "gamma", "delta"})

    def test_title_mention_does_not_bind_a_page_without_row(self):
        site = Site(self)
        for row in ROWS[1:]:
            site.page(f"/rent/{row['keyword']}/", f"Renting in {row['keyword'].title()}",
                      f"A flat costs about {row['rent']} a month.")
        site.page("/rent/omega/", "Renting in Omega near Alpha", "A flat costs about $990 a month.")
        result = site.run(ROWS)
        self.assertEqual(result["rows_without_page"], ["alpha"])
        self.assertIn(SITE + "/rent/omega/", result["unmatched"])
        self.assertEqual(by_code(result, "unsupported-number"), {})

    def test_same_slug_in_another_section_is_not_bound(self):
        site = Site(self)
        for row in ROWS:
            site.page(f"/rent/{row['keyword']}/", f"Renting in {row['keyword'].title()}",
                      f"A flat costs about {row['rent']} a month.")
        site.page("/buy/alpha/", "Buying in Alpha", "A flat costs about $410,000.")
        result = site.run(ROWS)
        self.assertIn(SITE + "/buy/alpha/", result["unmatched"])
        self.assertEqual(by_code(result, "unsupported-number"), {})

    def test_duplicate_url_column_is_ambiguous(self):
        site = Site(self)
        rows = [dict(r, url=f"/rent/{r['keyword']}/") for r in ROWS]
        rows.append(dict(ROWS[0], keyword="alpha centre", rent="$2,900", url="/rent/alpha/"))
        for row in ROWS:
            site.page(f"/rent/{row['keyword']}/", f"Flats {row['keyword']}",
                      f"A flat costs about {row['rent']} a month.")
        result = site.run(rows)
        self.assertEqual(result["ambiguous"], [SITE + "/rent/alpha/"])
        self.assertEqual(by_code(result, "unsupported-number"), {})

    def test_unicode_and_capital_folders_bind(self):
        site = Site(self)
        rows = [dict(ROWS[0], keyword="köln"), dict(ROWS[1], keyword="Berlin"),
                dict(ROWS[2], keyword="аренда берлин"), dict(ROWS[3], keyword="łódź")]
        for row, folder in zip(rows, ["köln", "Berlin", "аренда-берлин", "lodz"]):
            site.page(f"/rent/{folder}/", "Flat prices", "A flat costs about $7 a month.")
        result = site.run(rows)
        self.assertEqual(result["matched_rows"], 4)
        self.assertEqual(len(by_code(result, "unsupported-number")), 4)

    def test_url_column_percent_encoded(self):
        site = Site(self)
        rows = [dict(r, url=f"{SITE}/rent/{r['keyword']}/") for r in ROWS]
        rows[0] = dict(rows[0], keyword="koeln", url=SITE + "/rent/k%C3%B6ln/")
        site.page("/rent/köln/", "Flat prices", "A flat costs about $7 a month.")
        result = site.run(rows)
        self.assertEqual(result["matched_rows"], 1)

    def test_slugify_latin_letters(self):
        for word, slug in [("łódź", "lodz"), ("wrocław", "wroclaw"), ("tromsø", "tromso"),
                           ("straße", "strasse"), ("æble", "aeble")]:
            self.assertEqual(slugify(word), slug)

    def test_frontmatter_single_item_list(self):
        self.assertEqual(_parse_frontmatter("keyword: [munich]"), {"keyword": "munich"})
        self.assertEqual(_parse_frontmatter("keyword:\n  - leipzig"), {"keyword": "leipzig"})
        self.assertEqual(_parse_frontmatter("tags:\n  - a\n  - b"), {})

    def test_rows_without_keyword_are_numbered(self):
        site = Site(self)
        site.page("/rent/alpha/", "Renting in Alpha", "A flat costs about $1,450 a month.")
        result = site.run([ROWS[0], dict(ROWS[1], keyword="")])
        self.assertEqual(result["rows_without_page"], ["#2"])


class HtmlCoverage(unittest.TestCase):
    def test_html_report_shows_coverage_and_rows_without_page(self):
        site = Site(self)
        for row in ROWS[:3]:
            site.page(f"/rent/{row['keyword']}/", f"Renting in {row['keyword'].title()}",
                      f"A flat costs about {row['rent']} a month.")
        data = os.path.join(site.root, "data.csv")
        with open(data, "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(ROWS[0]))
            writer.writeheader()
            writer.writerows(ROWS)
        out = os.path.join(tempfile.mkdtemp(prefix="indexgap-129-out-"), "r.json")
        self.addCleanup(shutil.rmtree, os.path.dirname(out), True)
        with mock.patch.object(sys, "stdout", io.StringIO()):
            cli.main(["check", site.root, "--site", SITE, "--dataset", data, "--no-aeo", "--out", out])
        with open(out[:-5] + ".html", encoding="utf-8") as fh:
            html = fh.read()
        self.assertIn("Сверено с датасетом: 3 из 3", html)
        self.assertIn("delta", html)


# ============================================================================
# test_129_g03.py
#
# 1.29 (g03): постоянные сайта, единицы в названиях колонок, расчёты из строки
# и сверка фактов на китайских, японских и корейских страницах.
# ============================================================================


UNITS = ["minutes", "months"]


class P:
    def __init__(self, text, lang="en"):
        self.url, self.lang, self.title, self.description, self.text = (
            SITE + "/p/a/", lang, "", "", text)


def facts_g03(text, row, others=(), units=UNITS, lang="en"):
    page = P(text, lang)
    out = {}
    for level, _, code, said in content.check_facts([page], {page.url: row}, [row] + list(others),
                                                    fact_units=units):
        out.setdefault(level, {})[code] = set(said.subject)
    return out


def critical(out):
    return out.get("critical", {}).get("unsupported-number", set())


def by_eye(out):
    return out.get("info", {}).get("check-by-eye", set())


class TestSiteConstants(unittest.TestCase):
    def test_many_unique_exceptions_are_row_data(self):
        rows = [{"deposit": v} for v in ["3 months"] * 4 + ["1 month", "2 months", "4 months",
                                                            "5 months"]]
        self.assertEqual(content._site_constants(rows), set())

    def test_the_exception_row_is_not_forgiven_the_constant(self):
        rows = [{"keyword": f"k{i}", "rent": "$1,000", "fee": "$500"} for i in range(9)]
        odd = {"keyword": "odd", "rent": "$1,900", "fee": "$700"}
        self.assertEqual(critical(facts_g03("Rent $1,900 a month, agency fee $500.", odd, rows)), {"500"})
        self.assertEqual(facts_g03("Rent $1,900 a month, agency fee $700.", odd, rows), {})
        self.assertEqual(facts_g03("Rent $1,000 a month, agency fee $500.", rows[0], rows[1:] + [odd]), {})

    def test_a_constant_keeps_its_measure(self):
        rows = [{"keyword": f"k{i}", "rent": f"${1000 + i * 100:,}", "deposit": "3 months",
                 "commute": f"{20 + i} minutes", "fee": "$250"} for i in range(8)]
        row = rows[0]
        self.assertEqual(critical(facts_g03("Rent $1,000. The fee is $3.", row, rows[1:])), {"3"})
        self.assertEqual(critical(facts_g03("Rent $1,000. Deposit 250 months.", row, rows[1:])), {"250"})
        self.assertEqual(facts_g03("Rent $1,000, deposit 3 months, fee $250, commute 20 minutes.",
                               row, rows[1:]), {})

    def test_a_constant_also_counts_with_the_rows_own_measure(self):
        rows = [{"keyword": f"k{i}", "warranty": "12 months", "commute": f"{10 + i} minutes"}
                for i in range(6)]
        row = rows[2]  # commute 12 minutes
        self.assertEqual(facts_g03("12 months of warranty and a 12 minutes walk.", row, rows), {})

    def test_a_bare_constant_fits_any_measure(self):
        rows = [{"keyword": f"k{i}", "rent": f"${1000 + i * 100:,}", "fee": "250"} for i in range(6)]
        self.assertEqual(facts_g03("Rent $1,000 and a $250 fee.", rows[0], rows[1:]), {})


class TestIdentifiers(unittest.TestCase):
    def rows(self):
        return [{"keyword": f"k{i}", "rent": f"${1450 + i * 100:,}", "deposit": f"{2 + i % 3} months",
                 "phone": "+1 555 010 2000", "office": "12 Main Street, Suite 400"} for i in range(6)]

    def test_phone_and_address_do_not_forgive_invented_numbers(self):
        rows = self.rows()
        self.assertEqual(content._site_constants(rows), set())
        out = facts_g03("About $2,000 a month. A deposit of 400 months.", rows[0], rows[1:])
        self.assertEqual(critical(out), {"2000", "400"})

    def test_a_page_that_repeats_the_contact_is_clean(self):
        rows = self.rows()
        self.assertEqual(facts_g03("About $1,450 a month, deposit 2 months. Call +1 555 010 2000, "
                               "12 Main Street, Suite 400.", rows[0], rows[1:]), {})

    def test_shapes(self):
        self.assertTrue(content._is_identifier("phone", "555"))
        self.assertTrue(content._is_identifier("contact", "+1 555 010 2000"))
        self.assertFalse(content._is_identifier("hotel", "1 450 000"))
        self.assertFalse(content._is_identifier("checked", "2026-11-18"))
        self.assertFalse(content._is_identifier("term", "3-5 days"))

    def test_an_address_gives_no_fact_unit(self):
        rows = [{"keyword": f"k{i}", "office": "12 Main Street"} for i in range(3)]
        self.assertNotIn("main", settings.units_from_dataset(rows, "keyword"))


class TestColumnUnits(unittest.TestCase):
    def test_bare_cells_take_the_measure_of_their_column(self):
        row = {"keyword": "a", "rent_usd": "1450", "deposit_months": "3", "commute_minutes": "34"}
        out = facts_g03("About $34 a month, a deposit of 1,450 months, the commute is 3 minutes.", row)
        self.assertEqual(critical(out), {"34", "1450", "3"})
        self.assertEqual(facts_g03("About $1,450 a month, a deposit of 3 months, the commute is "
                               "34 minutes.", row), {})

    def test_a_price_per_period_column_is_not_a_term(self):
        for column in ("price_per_month", "rent_monthly", "rent"):
            self.assertEqual(content._column_unit(column), "")
            self.assertEqual(facts_g03("Rent is $1,450.", {"keyword": "a", column: "1450"}), {})
        self.assertEqual(content._column_unit("deposit_months"), "months")
        self.assertEqual(content._column_unit("rent_usd"), "$")

    def test_column_terms_become_fact_units(self):
        rows = [{"keyword": f"k{i}", "deposit_months": str(i + 1)} for i in range(3)]
        self.assertIn("months", settings.units_from_dataset(rows, "keyword"))

    def test_a_product_with_a_bare_price_is_a_hint(self):
        for column in ("rent_usd", "rent_monthly", "rent"):
            row = {"keyword": "a", column: "1450", "deposit_months": "3"}
            out = facts_g03("Rent is $1,450 a month and the deposit is 3 months, so you pay $4,350.", row)
            self.assertEqual(critical(out), set(), column)
            self.assertEqual(by_eye(out), {"4350"}, column)


class TestDerivations(unittest.TestCase):
    def test_a_cash_discount_is_not_a_percent(self):
        self.assertEqual(content._row_kinds({"price": "$1,450", "discount": "$15"}),
                         {"1450": "money", "15": "money"})
        self.assertEqual(content._row_kinds({"price": "$1,450", "discount": "15"})["15"], "%")
        out = facts_g03("With the $15 discount you pay $1,232.50.", {"keyword": "a", "price": "$1,450",
                                                                "discount": "$15"})
        self.assertEqual(critical(out), {"1232.5"})

    def test_price_times_price_is_not_a_total(self):
        out = facts_g03("Price $1,450 plus a $250 fee; total $362,500.",
                    {"keyword": "a", "price": "$1,450", "fee": "$250"})
        self.assertEqual(critical(out), {"362500"})

    def test_price_times_term_is_still_a_hint(self):
        out = facts_g03("Three months up front: $4,350.", {"keyword": "a", "rent": "$1,450",
                                                       "deposit": "3 months"})
        self.assertEqual(by_eye(out), {"4350"})


class TestCJK(unittest.TestCase):
    def numbers(self, text, units=None):
        return content._numbers_in(text, content.build_fact_pattern(units) if units else None)

    def test_a_prefix_currency_glued_to_cjk(self):
        self.assertEqual(self.numbers("价格为$450。"), {"450": "$"})
        self.assertEqual(self.numbers("料金は¥9,900。"), {"9900": "¥"})
        self.assertEqual(self.numbers("价格为USD 450。"), {"450": "USD"})
        self.assertEqual(self.numbers("价格为S$450。"), {"450": "S$"})
        self.assertEqual(self.numbers("ABC$450"), {})
        self.assertEqual(critical(facts_g03("价格为$450。", {"keyword": "k", "price": "350"}, lang="zh")),
                         {"450"})

    def test_oku_with_man_is_one_number(self):
        self.assertEqual(self.numbers("物件価格は1億2000万円です。"), {"120000000": "円"})
        self.assertEqual(self.numbers("物件価格は１億２０００万円です。"), {"120000000": "円"})
        self.assertEqual(self.numbers("아파트 가격은 3억 2천만원입니다."), {"320000000": "원"})
        row = {"keyword": "k", "price": "120000000"}
        self.assertEqual(facts_g03("物件価格は1億2000万円です。", row, lang="ja"), {})
        self.assertEqual(critical(facts_g03("物件価格は1億5000万円です。", row, lang="ja")), {"150000000"})

    def test_senman_is_ten_million(self):
        self.assertEqual(self.numbers("物件価格は8千万円です。"), {"80000000": "千万円"})
        row = {"keyword": "k", "price": "50000000"}
        self.assertEqual(facts_g03("物件価格は5千万円です。", row, lang="ja"), {})
        out = facts_g03("物件価格は8千万円です。", row, lang="ja")
        self.assertEqual(critical(out), {"80000000"})
        self.assertIn("8千万円", str(content.check_facts(
            [P("物件価格は8千万円です。", "ja")], {P("").url: row}, [row])[0][3]))

    def test_a_latin_unit_glued_to_cjk(self):
        self.assertEqual(self.numbers("駅から45kmです。", ["km"]), {"45": "km"})
        self.assertEqual(self.numbers("步行45min到达。", ["min"]), {"45": "min"})
        self.assertEqual(self.numbers("料金は99USDです。"), {"99": "USD"})
        self.assertEqual(self.numbers("45 kmh", ["km"]), {})
        self.assertEqual(critical(facts_g03("역에서 45km입니다.", {"keyword": "k", "d": "35 km"},
                                        units=["km"], lang="ko")), {"45"})

    def test_square_metre_sign(self):
        self.assertEqual(self.numbers("部屋の広さは45㎡です。", ["㎡"]), {"45": "m²"})
        row = {"keyword": "k", "area": "35㎡"}
        self.assertEqual(critical(facts_g03("部屋の広さは45㎡です。", row, units=["㎡"], lang="ja")),
                         {"45"})
        self.assertEqual(facts_g03("部屋の広さは35㎡です。", row, units=["㎡"], lang="ja"), {})

    def test_full_width_currency_signs(self):
        self.assertEqual(self.numbers("料金は￥9,900です。"), {"9900": "¥"})
        self.assertEqual(self.numbers("料金は＄99です。"), {"99": "$"})
        row = {"keyword": "k", "price": "3500"}
        self.assertEqual(facts_g03("料金は￥3,500です。", row, lang="ja"), {})
        self.assertEqual(critical(facts_g03("料金は￥9,900です。", row, lang="ja")), {"9900"})

    def test_cjk_dates_are_not_quantities(self):
        row = {"keyword": "k", "price": "3500"}
        for text, lang in (("2026年11月18日に更新。料金は3500円です。", "ja"),
                           ("2026년 11월 18일 업데이트. 가격은 3500원입니다.", "ko"),
                           ("2026年11月18日更新。价格为3500元。", "zh")):
            self.assertEqual(facts_g03(text, row, lang=lang), {}, text)
        self.assertEqual(content._generic_numbers_in("滞在は5日です"), {"5": "日です"})


class TestCheckEndToEnd(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)

    def test_a_glued_price_on_a_chinese_page(self):
        from indexgap.cli import main
        site = os.path.join(self.dir, "site", "a")
        os.makedirs(site)
        with open(os.path.join(site, "index.html"), "w", encoding="utf-8") as fh:
            fh.write('<html lang="zh"><head><title>page title long enough</title></head>'
                     '<body><h1>h</h1><p>价格为$450。</p></body></html>')
        data = os.path.join(self.dir, "data.csv")
        with open(data, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(["keyword", "slug", "price"])
            writer.writerow(["k", "a", "350"])
        out = os.path.join(self.dir, "r.json")
        import contextlib
        import io
        import json
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            try:
                main(["check", os.path.join(self.dir, "site"), "--site", "https://example.com",
                      "--dataset", data, "--out", out])
            except SystemExit:
                pass
        with open(out, encoding="utf-8") as fh:
            codes = [i["code"] for i in json.load(fh)["issues"]]
        self.assertIn("unsupported-number", codes)


# ============================================================================
# test_130_facts.py
#
# 1.30 (facts): годы и даты против колонок строки (#22), цены, перепутанные
# между позициями в переводе (#76), бессрочная серия рядом с прошедшим
# событием (#222).
# ============================================================================


FILLER_FACTS130 = " ".join("Newcomers usually compare several offices before they sign anything." for _ in range(6))
TODAY = date(2026, 11, 27)


class Tmp(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="indexgap-130-facts-")
        self.addCleanup(shutil.rmtree, self.root, True)

    def write(self, rel, html):
        folder = os.path.join(self.root, rel.strip("/"))
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(html)

    def pages(self):
        return core.load_pages(self.root, SITE)[0]


# ── #22: годы и даты ─────────────────────────────────────────────────────────

ROWS_FACTS130 = [
    {"keyword": "alpha", "city": "Alpha", "founded": "1998", "opened": "March 2015",
     "deadline": "2026-12-31", "checked": "2026-11-18"},
    {"keyword": "beta", "city": "Beta", "founded": "2004", "opened": "June 2019",
     "deadline": "2027-01-15", "checked": "2026-11-18"},
    {"keyword": "gamma", "city": "Gamma", "founded": "1987", "opened": "May 2010",
     "deadline": "2027-02-28", "checked": "2026-11-18"},
]


def sentence(row):
    return (f"{row['city']} was founded in {row['founded']} and the office opened in "
            f"{row['opened']}. Apply by {row['deadline']}. Data checked on {row['checked']}.")


class Dates(Tmp):
    def site(self, bodies):
        for row in ROWS_FACTS130:
            body = bodies.get(row["keyword"], sentence(row))
            self.write(row["keyword"], f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
                                       f'<title>Guide to {row["city"]}</title></head><body><main>'
                                       f'<h1>Guide to {row["city"]}</h1><p>{body}</p><p>{FILLER_FACTS130}</p>'
                                       '</main></body></html>')
        result = content.run(self.pages(), ROWS_FACTS130, "keyword", self.root)
        return {i[1].rstrip("/").rsplit("/", 1)[-1]: str(i[3]) for i in result["issues"]
                if i[2] in ("check-by-eye", "unsupported-number")}

    def test_wrong_year_and_dates_are_shown(self):
        found = self.site({"gamma": "Gamma was founded in 1978 and the office opened in May 2001. "
                                    "Apply by 2027-03-28. Data checked on 2026-11-18."})
        self.assertEqual(list(found), ["gamma"])
        for wrong in ("1978", "May 2001", "2027-03-28"):
            self.assertIn(wrong, found["gamma"])
        self.assertIn("1987", found["gamma"])

    def test_named_date_against_iso_column(self):
        # Верные даты другими словами на соседней странице — не находка.
        found = self.site({"gamma": "Gamma was founded in 1987 and the office opened in May 2010. "
                                    "The deadline is March 28th, 2027. Data checked on 2026-11-18.",
                           "beta": "Beta was founded in 2004. The office opened in June 2019. "
                                   "The deadline is January 15th, 2027."})
        self.assertEqual(list(found), ["gamma"])
        self.assertIn("March 28th, 2027", found["gamma"])

    def test_years_that_are_not_the_column_are_quiet(self):
        year = date.today().year
        body = ("Gamma was founded in 1978 and expanded in 1995, then moved in 2008. The office "
                "opened in May 2010 at 2000 Main Street. Applications open on 2026-12-01 and close "
                f"on 2027-02-28. Updated 2025. Applications for {year + 1} are open, since {year}. "
                "Copyright © 2024 Demo. The rules changed in 2019. Founded in 1987, the office "
                "served clients in 2023.")
        found = self.site({"gamma": body})
        self.assertEqual(list(found), ["gamma"])
        shown = found["gamma"].split(": ", 1)[1]
        self.assertTrue(shown.startswith("1978 "), shown)
        for quiet in ("1995", "2008", "2000", "2026-12-01", "2025", "2024", "2019", "2023"):
            self.assertNotIn(quiet, shown)

    def test_a_year_cell_in_a_money_column_is_not_a_year(self):
        self.assertEqual(content._dated_columns({"price": "2000", "founded": "1987",
                                                 "rent": "$1,999"}), {"founded": ("1987",)})


# ── #76: цены, перепутанные между позициями ──────────────────────────────────

def link(code, href):
    return f'<link rel="alternate" hreflang="{code}" href="{href}">'


class Swap(Tmp):
    def page(self, lang, body, slug="plans", langs=("en", "de")):
        alts = "".join(link(code, f"{SITE}/{code}/{slug}/") for code in langs)
        alts += link("x-default", f"{SITE}/en/{slug}/")
        self.write(f"{lang}/{slug}", f'<html lang="{lang}"><head><title>Plans {lang}</title>{alts}'
                                     f"</head><body><main><h1>Plans</h1>{body}</main></body></html>")

    def drift(self):
        return {i[1]: str(i[3]) for i in facts.drift(self.pages())}

    def test_swapped_prices_are_reported(self):
        self.page("en", "<p>Basic costs $29 and Pro costs $49.</p>")
        self.page("de", "<p>Basic kostet $49 und Pro kostet $29.</p>")
        # Перестановка фраз, метка после цены, пересчёт и повторенная метка — не находка.
        quiet = {"reorder": ("Pro kostet $49, und Basic kostet nur $29.", "de"),
                 "after": ("Für $29 bekommen Sie Basic und für $49 Pro.", "de"),
                 "convert": ("Basic cuesta $580 y Pro cuesta $980.", "es")}
        for slug, (body, lang) in quiet.items():
            self.page("en", "<p>Basic costs $29 and Pro costs $49.</p>", slug, ("en", lang))
            self.page(lang, f"<p>{body}</p>", slug, ("en", lang))
        self.page("en", "<p>Basic costs $29. Basic yearly costs $290. Pro costs $49.</p>", "twice")
        self.page("de", "<p>Basic kostet $49. Basic jährlich kostet $290. Pro kostet $29.</p>", "twice")
        found = self.drift()
        self.assertEqual(list(found), [f"{SITE}/de/plans/"])
        self.assertIn("Basic $49", found[f"{SITE}/de/plans/"])

    def test_swapped_prices_in_a_table(self):
        row = "<tr><td>{}</td><td>{}</td></tr>"
        self.page("en", "<table>" + row.format("Basic", "$29") + row.format("Pro", "$49") + "</table>")
        self.page("de", "<table>" + row.format("Basic", "$49") + row.format("Pro", "$29") + "</table>")
        self.assertEqual(list(self.drift()), [f"{SITE}/de/plans/"])


# ── #222: бессрочная серия и прошедшее событие ───────────────────────────────

def event_page(root, ld, meta=None):
    path = os.path.join(root, "e", "index.html")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(f'<html><head><title>Events</title><script type="application/ld+json">'
                 f'{json.dumps(ld)}</script></head><body><main><h1>Events</h1><p>Text.</p>'
                 '</main></body></html>')
    page = core.load_page(path, root, SITE)
    if meta:
        page.meta = dict(page.meta or {}, **meta)
    return page


WEEKLY = {"@type": "Event", "name": "Weekly jam", "startDate": "2026-01-05",
          "eventSchedule": {"@type": "Schedule", "repeatFrequency": "P1W"}}
FESTIVAL = {"@type": "Event", "name": "Summer festival", "startDate": "2025-07-01",
            "endDate": "2025-07-03"}


class Series(Tmp):
    def check(self, ld, meta=None):
        page = event_page(self.root, ld, meta)
        return page, [(i[0], i[2]) for i in freshness.check([page], today=TODAY)["issues"]]

    def test_past_one_off_next_to_a_series_is_a_warning(self):
        page, issues = self.check({"@context": "https://schema.org", "@graph": [WEEKLY, FESTIVAL]})
        self.assertEqual(freshness.page_dates(page)["jsonld:endDate"], date(2025, 7, 3))
        self.assertEqual(issues, [("warning", "stale-event-part")])
        # Одна серия или серия рядом с будущим событием — тишина.
        page, issues = self.check(WEEKLY)
        self.assertEqual((freshness.page_dates(page), issues), ({}, []))
        future = dict(FESTIVAL, startDate="2027-07-01", endDate="2027-07-03")
        self.assertEqual(self.check({"@graph": [WEEKLY, future]})[1], [])

    def test_own_end_date_closes_the_series(self):
        ld = dict(WEEKLY, startDate="2024-01-05", endDate="2024-06-01")
        page, issues = self.check(ld)
        self.assertEqual(freshness.page_dates(page)["jsonld:endDate"], date(2024, 6, 1))
        self.assertEqual(issues, [("critical", "stale-event")])

    def test_frontmatter_date_still_counts(self):
        page, issues = self.check(WEEKLY, {"date": "2025-01-01"})
        self.assertIn("frontmatter:date", freshness.page_dates(page))
        self.assertEqual(issues, [("warning", "stale-event-part")])


# ============================================================================
# test_canonical_and_derived.py
#
# 1.24: два случая, когда отчёт был зеленее, чем сайт.
#
# * canonical, собранный шаблоном из чужой переменной (`/rent/hamburg/` →
#   `/rent/berlin/`), считался «вариантом страницы» — справкой, — и вместе со
#   страницей из отчёта пропадали выдуманная цена, сирота и дубль;
# * число, которое страница честно посчитала из своей строки ($1,450 × 3 =
#   $4,350), было критичной находкой и роняло `--strict` на верной странице.
# ============================================================================


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = os.path.join(ROOT, "examples", "demo-site")


def run_check(folder, dataset):
    out = os.path.join(folder, "r.json")
    with mock.patch.object(sys, "stdout", io.StringIO()):
        cli.main(["check", folder, "--site", SITE, "--dataset", dataset, "--out", out])
    with open(out, encoding="utf-8") as fh:
        return json.load(fh)["issues"]


class Demo(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.join(tempfile.mkdtemp(prefix="indexgap-124-"), "site")
        self.addCleanup(shutil.rmtree, os.path.dirname(self.dir), True)
        shutil.copytree(DEMO, self.dir)
        self.dataset = os.path.join(self.dir, "cities.csv")

    def edit(self, slug, change):
        path = os.path.join(self.dir, "rent", slug, "index.html")
        with open(path, encoding="utf-8") as fh:
            html = fh.read()
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(change(html))

    def slugs(self):
        return sorted(os.listdir(os.path.join(self.dir, "rent")))


class TestCanonicalToASibling(Demo):
    def point_all_at_berlin(self):
        tag = f'<link rel="canonical" href="{SITE}/rent/berlin/">'
        for slug in self.slugs():
            if slug != "berlin" and os.path.isdir(os.path.join(self.dir, "rent", slug)):
                self.edit(slug, lambda h: h.replace("</head>", tag + "</head>", 1))

    def test_a_template_canonical_is_critical_not_a_note(self):
        self.point_all_at_berlin()
        found = [i for i in run_check(self.dir, self.dataset) if i["code"] == "canonical-elsewhere"]
        self.assertTrue(found)
        self.assertEqual({i["level"] for i in found}, {"critical"})
        self.assertIn("ещё", found[0]["message"])

    def test_the_other_findings_of_such_pages_stay(self):
        """Выдуманная цена на странице с ошибочным canonical не пропадает."""
        before = {i["code"] for i in run_check(self.dir, self.dataset)}
        self.point_all_at_berlin()
        after = {i["code"] for i in run_check(self.dir, self.dataset)}
        self.assertIn("unsupported-number", before)
        self.assertIn("unsupported-number", after)
        self.assertIn("orphan", after)

    def page_at(self, source, url, canonical):
        twin = copy.copy(source)
        twin.url, twin.canonical = url, canonical
        return twin

    def test_a_print_copy_is_still_a_variant(self):
        pages, _ = core.load_pages(self.dir, SITE)
        berlin = next(p for p in pages if p.url.endswith("/rent/berlin/"))
        hamburg = next(p for p in pages if p.url.endswith("/rent/hamburg/"))
        printed = self.page_at(hamburg, berlin.url + "print/", berlin.url)
        self.assertTrue(checks._a_variant_of(printed, berlin))
        self.assertEqual(checks.misdirected([berlin, printed]), {})

    def test_the_same_name_in_another_version_is_a_variant(self):
        pages, _ = core.load_pages(self.dir, SITE)
        berlin = next(p for p in pages if p.url.endswith("/rent/berlin/"))
        hamburg = next(p for p in pages if p.url.endswith("/rent/hamburg/"))
        old = self.page_at(hamburg, SITE + "/v1/rent/berlin/", berlin.url)
        self.assertTrue(checks._a_variant_of(old, berlin))

    def test_the_same_text_at_another_name_is_a_variant(self):
        pages, _ = core.load_pages(self.dir, SITE)
        berlin = next(p for p in pages if p.url.endswith("/rent/berlin/"))
        second = self.page_at(berlin, SITE + "/rent/berlin-old/", berlin.url)
        self.assertTrue(checks._a_variant_of(second, berlin))

    def test_one_unrelated_canonical_is_a_warning(self):
        tag = f'<link rel="canonical" href="{SITE}/rent/berlin/">'
        other = next(s for s in self.slugs() if s not in ("berlin", "cologne")
                     and os.path.isdir(os.path.join(self.dir, "rent", s)))
        self.edit(other, lambda h: h.replace("</head>", tag + "</head>", 1))
        found = [i for i in run_check(self.dir, self.dataset)
                 if i["code"] == "canonical-elsewhere" and i["url"].endswith(f"/{other}/")]
        self.assertEqual([i["level"] for i in found], ["warning"])


class TestComputedFromTheRow(Demo):
    def add(self, sentence):
        self.edit("berlin", lambda h: h.replace("34 minutes.", "34 minutes. " + sentence, 1))

    def berlin(self):
        return {i["code"]: i for i in run_check(self.dir, self.dataset)
                if i["url"].endswith("/rent/berlin/")}

    def test_a_product_of_two_row_numbers_is_for_the_eye(self):
        self.add("Three months of rent upfront comes to $4,350.")
        found = self.berlin()
        self.assertNotIn("unsupported-number", found)
        self.assertIn("$4350", found["check-by-eye"]["message"])
        self.assertIn("1450", found["check-by-eye"]["message"])

    def test_an_invented_number_next_to_it_stays_critical(self):
        self.add("Three months of rent upfront comes to $4,350. A made-up fee is $777.")
        found = self.berlin()
        self.assertIn("$777", found["unsupported-number"]["message"])
        self.assertNotIn("4350", found["unsupported-number"]["message"])

    def test_derivations(self):
        self.assertEqual(content._derivation("4350", {"1450", "3"}), "3 × 1450")
        self.assertEqual(content._derivation("1305", {"1450", "10"}), "1450 − 10%")
        self.assertEqual(content._derivation("145", {"1450", "10"}), "10% × 1450")

    def test_what_is_never_forgiven(self):
        self.assertEqual(content._derivation("12", {"3", "4"}), "", "too small to tell")
        self.assertEqual(content._derivation("1453", {"1450", "3"}), "", "sums are not read")
        many = {str(n) for n in range(101, 101 + content.DERIVED_MAX_INPUTS + 1)}
        self.assertEqual(content._derivation(str(101 * 102), many), "", "row too long")


# ============================================================================
# test_dataset_binding.py
#
# Связь страниц со строками датасета — то, на чём держится главная проверка.
#
# Ревьюер концепции превратил CSV демо в обычный для жизни: колонка `query`
# («cheap apartments for rent in Berlin») и колонка `slug` (`berlin`). Итог —
# «Сверено с датасетом: 0 из 10», выдуманная цена `$1,900` пропала из отчёта,
# и ни одного слова о том, что сверка не работала. Колонка `slug` не читалась.
# ============================================================================


DEMO_DATASETBINDING = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "examples", "demo-site")


class BindingDatasetBinding(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-bind-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.site = os.path.join(self.dir, "site")
        shutil.copytree(DEMO_DATASETBINDING, self.site)
        os.remove(os.path.join(self.site, "cities.csv"))

    def run_check(self, csv_text):
        path = os.path.join(self.dir, "rows.csv")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(csv_text)
        out = os.path.join(self.dir, "r.json")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["check", self.site, "--site", SITE, "--dataset", path,
                             "--no-aeo", "--out", out])
        self.assertEqual(code, 0, buf.getvalue()[-500:])
        self.console = buf.getvalue()
        return json.loads(pathlib.Path(out).read_text(encoding="utf-8"))

    def demo_rows(self, key_column, key, slug_column=None):
        import csv
        with open(os.path.join(DEMO_DATASETBINDING, "cities.csv"), encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        fields = [f for f in rows[0] if f != "keyword"]
        header = [key_column] + ([slug_column] if slug_column else []) + fields
        lines = [",".join(header)]
        for row in rows:
            city = row.get("city", "")
            cells = [key(row, city)] + ([city.lower()] if slug_column else []) + \
                    [f'"{row[f]}"' if "," in row[f] else row[f] for f in fields]
            lines.append(",".join(cells))
        return "\n".join(lines) + "\n"

    def test_a_slug_column_binds_rows_to_pages(self):
        data = self.run_check(self.demo_rows(
            "query", lambda row, city: f"cheap apartments for rent in {city}", "slug"))
        self.assertIn("unsupported-number", [i["code"] for i in data["issues"]])

    def test_a_dataset_that_binds_to_nothing_is_said_out_loud(self):
        data = self.run_check(self.demo_rows(
            "query", lambda row, city: f"cheap apartments for rent in {city}"))
        codes = [i["code"] for i in data["issues"]]
        self.assertIn("dataset-unbound", codes)
        self.assertIn("slug", " ".join(i["message"] for i in data["issues"]
                                       if i["code"] == "dataset-unbound"))

    def test_rows_without_a_page_are_listed(self):
        text = self.demo_rows("keyword", lambda row, city: row["keyword"]) \
            + "atlantis,Atlantis,\"$1,000\",3 months,20 minutes\n"
        data = self.run_check(text)
        self.assertIn("atlantis", data["rows_without_page"])


# ============================================================================
# test_facts_history.py
#
# 1.22: цифры, разошедшиеся между языковыми версиями, и история прогонов.
#
# Перевод — место, где факт портится тихо: читатель каждой версии видит
# только свою. А без истории пакет советовал, но не показывал, сработали ли
# правки.
# ============================================================================


SITE_FACTSHISTORY = "https://example.com"
LANGS = ("en", "ar", "id", "de")


def alternates(slug, langs=LANGS, default="en"):
    links = "".join(f'<link rel="alternate" hreflang="{l}" href="{SITE_FACTSHISTORY}/{l}/{slug}/">'
                    for l in langs)
    if default:
        links += f'<link rel="alternate" hreflang="x-default" href="{SITE_FACTSHISTORY}/{default}/{slug}/">'
    return links


class Cluster(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-facts-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def page(self, lang, slug, body, head="", langs=LANGS, default="en"):
        path = os.path.join(self.dir, lang, slug, "index.html")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(f'<html lang="{lang}"><head><title>{slug} {lang}</title>'
                     f'{alternates(slug, langs, default)}{head}</head>'
                     f"<body><main><p>{body}</p></main></body></html>")

    def drift(self):
        pages, _ = core.load_pages(self.dir, SITE_FACTSHISTORY)
        return {i[1]: i[3] for i in facts.drift(pages)}


class TestFactDrift(Cluster):
    def test_a_price_and_a_percent_that_changed_in_translation(self):
        self.page("en", "fee", "The visa fee is $35 and the approval rate is 85% this year.")
        self.page("ar", "fee", "رسوم التأشيرة ٥٣ دولار ونسبة الموافقة ٨٥٪ هذا العام.")
        self.page("id", "fee", "Biaya visa adalah 35 dolar dan tingkat persetujuan 58% tahun ini.")
        self.page("de", "fee", "Die Gebühr beträgt 35 $ und die Quote 85 % in diesem Jahr.")
        got = self.drift()
        self.assertEqual(sorted(got), [f"{SITE_FACTSHISTORY}/ar/fee/", f"{SITE_FACTSHISTORY}/id/fee/"])
        self.assertIn("53", got[f"{SITE_FACTSHISTORY}/ar/fee/"])
        self.assertIn("$35", got[f"{SITE_FACTSHISTORY}/ar/fee/"])
        self.assertIn("58", got[f"{SITE_FACTSHISTORY}/id/fee/"])

    def test_a_local_currency_is_localisation_not_drift(self):
        """Арабская версия в дирхамах, английская в долларах — сравнивать нечего."""
        self.page("en", "fee", "The visa fee is $35 for adults.")
        self.page("ar", "fee", "رسوم التأشيرة ١٣٠ درهم للبالغين.")
        self.assertEqual(self.drift(), {})

    def test_a_shortened_translation_is_not_drift(self):
        """Перевод опустил одну цифру — это сокращение, не расхождение."""
        self.page("en", "fee", "The fee is $35, the express fee is $60.")
        self.page("id", "fee", "Biaya visa adalah 35 dolar.")
        self.assertEqual(self.drift(), {})

    def test_closed_translations_are_left_out(self):
        self.page("en", "fee", "The visa fee is $35 for adults.")
        self.page("ar", "fee", "رسوم التأشيرة ٥٣ دولار للبالغين.",
                  head='<meta name="robots" content="noindex">')
        self.assertEqual(self.drift(), {})

    def test_without_x_default_english_is_the_reference(self):
        self.page("en", "fee", "The visa fee is $35 for adults.", default="")
        self.page("de", "fee", "Die Gebühr beträgt 53 $ für Erwachsene.", default="")
        self.assertEqual(sorted(self.drift()), [f"{SITE_FACTSHISTORY}/de/fee/"])

    def test_currency_words_after_the_number(self):
        from indexgap import content
        for text, number in (("Biaya visa adalah 35 dolar", "35"),
                             ("Сбор 35 долларов за визу", "35"),
                             ("Цена 1 200 евро", "1200")):
            with self.subTest(text):
                self.assertIn(number, content._numbers_in(text, None))

    def test_the_finding_reaches_check(self):
        self.page("en", "fee", "The visa fee is $35 and the approval rate is 85% this year.")
        self.page("ar", "fee", "رسوم التأشيرة ٥٣ دولار ونسبة الموافقة ٨٥٪ هذا العام.")
        out = os.path.join(self.dir + "-r.json")
        self.addCleanup(lambda: [os.path.exists(p) and os.remove(p)
                                 for p in (out, out[:-5] + ".html")])
        with mock.patch.object(sys, "stdout", io.StringIO()):
            cli.main(["check", self.dir, "--site", SITE_FACTSHISTORY, "--out", out])
        with open(out, encoding="utf-8") as fh:
            codes = {i["code"] for i in json.load(fh)["issues"]}
        self.assertIn("fact-drift", codes)


class TestPricesInEveryScript(unittest.TestCase):
    """1.23: цена и процент находятся в любой письменности и с местным знаком."""

    def kinds(self, text):
        from indexgap import content
        return {n: facts._kind(u) for n, u in content._numbers_in(text, None).items()}

    def test_currency_words_in_more_scripts(self):
        for text, kind in (("هزینه ۳۵ دلار", "USD"), ("費用は35ドルです", "USD"),
                           ("费用为35美元", "USD"), ("수수료는 35달러", "USD"),
                           ("ค่าธรรมเนียม 35 ดอลลาร์", "USD"), ("Збір 35 доларів", "USD"),
                           ("فیس 35 ڈالر", "USD"), ("ফি 35 টাকা", "BDT"),
                           ("Preis 35 ユーロ", "EUR"), ("35 ringgit", "MYR")):
            with self.subTest(text):
                self.assertEqual(self.kinds(text), {"35": kind})

    def test_local_dollar_signs_are_their_own_currency(self):
        for text, number, kind in (("S$35", "35", "SGD"), ("HK$200", "200", "HKD"),
                                   ("R$ 90", "90", "BRL"), ("US$ 35", "35", "USD"),
                                   ("RM 35", "35", "MYR"), ("Rp 350.000", "350000", "IDR"),
                                   ("Rs. 500", "500", "INR")):
            with self.subTest(text):
                self.assertEqual(self.kinds(text), {number: kind})
        self.assertEqual(self.kinds("$35 and S$47"), {"35": "USD", "47": "SGD"})

    def test_percent_written_as_a_word(self):
        for text in ("85 per cent", "85 процентов", "۸۵ درصد", "85 Prozent", "85 por ciento"):
            with self.subTest(text):
                self.assertEqual(self.kinds(text), {"85": "%"})

    def test_a_list_shares_the_unit_written_after_its_last_number(self):
        self.assertEqual(self.kinds("چهار خدمت ۲۹، ۴۹، ۱۴۹ و ۲۴۹ دلار آمریکا"),
                         {"29": "USD", "49": "USD", "149": "USD", "249": "USD"})
        self.assertEqual(self.kinds("plans at 29, 49 and 149 dollars"),
                         {"29": "USD", "49": "USD", "149": "USD"})
        self.assertEqual(self.kinds("1, 2 und 3 Prozent"), {"1": "%", "2": "%", "3": "%"})

    def test_a_year_or_a_lone_comma_is_not_a_list(self):
        self.assertEqual(self.kinds("Since 2019, 35 dollars"), {"35": "USD"})
        self.assertEqual(self.kinds("In 2026, 15% of visas"), {"15": "%"})
        self.assertEqual(self.kinds("between 2019 and 2026, 40%"), {"40": "%"})

    def test_ordinary_words_are_not_currencies(self):
        self.assertEqual(self.kinds("we won 3 awards"), {})
        self.assertEqual(self.kinds("Version 2.5 percentile"), {})

    def test_local_signs_are_shown_as_written(self):
        from indexgap import content
        self.assertEqual(content._shown("30", "S$"), "S$30")
        self.assertEqual(content._shown("35", "RM"), "RM 35")


class TestDriftInEveryScript(Cluster):
    def test_a_persian_price_that_changed(self):
        self.page("en", "fee", "The visa fee is $35 for adults.")
        self.page("ar", "fee", "هزینه ویزا ۵۳ دلار برای بزرگسالان.")
        self.assertEqual(sorted(self.drift()), [f"{SITE_FACTSHISTORY}/ar/fee/"])

    def test_a_percent_word_that_changed(self):
        self.page("en", "fee", "The approval rate is 85% this year.")
        self.page("de", "fee", "Die Quote liegt bei 58 Prozent in diesem Jahr.")
        self.assertEqual(sorted(self.drift()), [f"{SITE_FACTSHISTORY}/de/fee/"])

    def test_the_same_list_written_with_one_currency_word(self):
        self.page("en", "fee", "Plans cost $29, $49 and $149.")
        self.page("ar", "fee", "الخطط بسعر ۲۹، ۴۹ و ۱۴۹ دلار.")
        self.assertEqual(self.drift(), {})

    def test_prices_converted_under_the_same_sign_are_localisation(self):
        """«$700» в песо при «$35» в оригинале — пересчёт, а не расхождение."""
        self.page("en", "fee", "The fee is $35 and the express fee is $60.")
        self.page("de", "fee", "Die Gebühr beträgt $700, express $1200.")
        self.assertEqual(self.drift(), {})

    def test_a_local_dollar_is_another_currency(self):
        self.page("en", "fee", "The fee is $35 for adults.")
        self.page("id", "fee", "Biaya S$47 untuk dewasa.")
        self.assertEqual(self.drift(), {})

    def test_a_longer_translation_is_not_drift(self):
        """Пример расчёта, которого нет в оригинале, — другой текст, не другая цифра."""
        self.page("en", "fee", "The official fee is S$30.")
        self.page("id", "fee", "Hotel S$600, makan S$250, cadangan S$150, total S$1,000.")
        self.assertEqual(self.drift(), {})


class TestHistory(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-hist-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    @staticmethod
    def run_data(in_sitemap):
        return {"site": SITE_FACTSHISTORY, "funnel": {"steps": [
            {"id": "generated", "name": "Сгенерировано", "count": 10},
            {"id": "in-sitemap", "name": "В sitemap", "count": in_sitemap}]}}

    def test_saved_in_order_and_latest_is_the_last(self):
        root = os.path.join(self.dir, "reports")
        t = datetime.datetime(2026, 11, 1, 10, 0, 0)
        history.save(root, self.run_data(8), now=t)
        history.save(root, self.run_data(9), now=t + datetime.timedelta(days=1))
        self.assertEqual(len(history.runs(root)), 2)
        self.assertEqual(history.latest(root)["funnel"]["steps"][1]["count"], 9)

    def test_two_runs_in_one_second_do_not_overwrite(self):
        root = os.path.join(self.dir, "reports")
        t = datetime.datetime(2026, 11, 1, 10, 0, 0)
        history.save(root, self.run_data(8), now=t)
        history.save(root, self.run_data(9), now=t)
        self.assertEqual(len(history.runs(root)), 2)

    def test_trend_page_has_every_step_and_date(self):
        root = os.path.join(self.dir, "reports")
        for day, count in ((1, 7), (2, 8), (3, 10)):
            history.save(root, self.run_data(count), now=datetime.datetime(2026, 11, day))
        path = history.render(root, SITE_FACTSHISTORY)
        with open(path, encoding="utf-8") as fh:
            page = fh.read()
        self.assertIn("<svg", page)
        self.assertIn("В sitemap: 10", page)
        self.assertIn("2026-11-01", page)
        self.assertIn("2026-11-03", page)

    def test_an_empty_history_has_no_latest(self):
        self.assertIsNone(history.latest(os.path.join(self.dir, "none")))

    def test_doctor_compares_with_the_last_run_by_itself(self):
        site = os.path.join(self.dir, "site")
        for i in range(6):
            os.makedirs(os.path.join(site, "a", f"p{i}"))
            with open(os.path.join(site, "a", f"p{i}", "index.html"), "w", encoding="utf-8") as fh:
                fh.write(f"<html><head><title>page {i} title</title></head><body><p>x</p></body></html>")
        urls = [f"{SITE_FACTSHISTORY}/a/p{i}/" for i in range(6)]

        def sitemap(listed):
            path = os.path.join(self.dir, "sm.xml")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write('<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                         + "".join(f"<url><loc>{u}</loc></url>" for u in listed) + "</urlset>")
            return path

        reports = os.path.join(self.dir, "reports")
        out = io.StringIO()
        with mock.patch.object(sys, "stdout", out):
            cli.main(["doctor", site, "--site", SITE_FACTSHISTORY, "--sitemap", sitemap(urls),
                      "--history", reports, "--out", os.path.join(self.dir, "r1.html")])
        out = io.StringIO()
        with mock.patch.object(sys, "stdout", out):
            code = cli.main(["doctor", site, "--site", SITE_FACTSHISTORY, "--sitemap", sitemap(urls[:4]),
                             "--history", reports, "--out", os.path.join(self.dir, "r2.html")])
        self.assertEqual(code, 0, out.getvalue())
        self.assertIn("С прошлого прогона", out.getvalue())
        self.assertIn("Выпали из sitemap (2)", out.getvalue())
        self.assertEqual(len(history.runs(reports)), 2)
        self.assertTrue(os.path.exists(os.path.join(reports, "trend.html")))


if __name__ == "__main__":
    unittest.main()
