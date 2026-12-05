# -*- coding: utf-8 -*-
"""
Сверка фактов: цены, валюты, единицы, числа в любом письме и прописью.

Собрано из:
- test_125_facts.py — 1.25: сверка фактов — что читалось не так, как написано на странице.
- test_127_facts.py — 1.27: сверка фактов — что проходило молча или поднималось зря.
- test_129_g01.py — 1.29 (g01): сверка цен и единиц.
- test_129_g04.py — 1.29 (g04): цифры на арабских, персидских, ивритских, индийских, тайских
- test_number_words.py — Числа прописью в сверке фактов.
- test_languages.py — Одни и те же проверки на разных языках, письменностях и записях чисел.
- test_review_content.py — Проверка чисел и машинной читаемости: находки ревью десяти агентов.
"""

import contextlib
import csv
import io
import json
import os
import pathlib
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

import language  # noqa: F401  — закрепляет русский язык вывода
from helpers import write

from indexgap import cli, content, generate, core, facts, settings, aeo
from indexgap.core import SourceError


# ============================================================================
# test_125_facts.py
#
# 1.25: сверка фактов — что читалось не так, как написано на странице.
#
# * два значения, поровну делящие колонку, оба становились «постоянными сайта»;
# * «34min», «145000円» в ячейке не давали строке её числа;
# * «a 55-minute commute», «44 min», «4 month» не читались как единица проекта;
# * «$ 2,900», «€ 1.900» с пробелом не читались вовсе;
# * второй край диапазона и числа перечисления перед единицей проекта;
# * «из строки» — квадраты одного числа и счёт, не сходящийся по единицам;
# * «$1.6k», «14万5000円»;
# * JSON-датасет читался как CSV и молча выключал сверку;
# * выдуманная цена в <title> и meta description.
# ============================================================================


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = os.path.join(ROOT, "examples", "demo-site")
SITE = "https://demo.example"
UNITS = ["minutes", "months"]


def strong(text, units=UNITS):
    return content._numbers_in(text, content.build_fact_pattern(units))


def run_check(folder, dataset):
    out = os.path.join(folder, "r.json")
    with mock.patch.object(sys, "stdout", io.StringIO()) as printed:
        cli.main(["check", folder, "--site", SITE, "--dataset", dataset, "--out", out])
    with open(out, encoding="utf-8") as fh:
        return json.load(fh)["issues"], printed.getvalue()


class Demo(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.join(tempfile.mkdtemp(prefix="indexgap-125-"), "site")
        self.addCleanup(shutil.rmtree, os.path.dirname(self.dir), True)
        shutil.copytree(DEMO, self.dir)
        self.dataset = os.path.join(self.dir, "cities.csv")

    def edit(self, slug, change):
        path = os.path.join(self.dir, "rent", slug, "index.html")
        with open(path, encoding="utf-8") as fh:
            html = fh.read()
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(change(html))

    def add(self, slug, sentence):
        self.edit(slug, lambda h: h.replace(" minutes.", " minutes. " + sentence, 1))

    def found(self, slug, dataset=None):
        issues, _ = run_check(self.dir, dataset or self.dataset)
        return {i["code"]: i for i in issues if i["url"].endswith(f"/rent/{slug}/")}


class TestSiteConstants(unittest.TestCase):
    def test_an_even_split_is_not_a_constant(self):
        rows = [{"deposit": "2 months"}] * 4 + [{"deposit": "3 months"}] * 4
        self.assertEqual(content._site_constants(rows), set())

    def test_a_shared_range_stays_constant(self):
        self.assertEqual(content._site_constants([{"term": "3-5 days"}] * 4), {"3", "5"})

    def test_a_clear_majority_stays_constant(self):
        # 1.27: a runner-up in a quarter of the top or more is row data, not
        # an exception (6:4 is now per-row); a rare exception keeps the constant.
        rows = [{"fee": "500"}] * 9 + [{"fee": "700"}] * 1
        self.assertEqual(content._site_constants(rows), {"500"})


class TestSwappedDeposit(Demo):
    def test_another_citys_deposit_is_reported(self):
        # В демо колонка deposit поровну делится между 2 и 3 месяцами.
        self.edit("munich", lambda h: h.replace("deposit of 3 months", "deposit of 2 months", 1))
        self.assertIn("2 months", self.found("munich")["unsupported-number"]["message"])


class TestGluedUnitsInTheRow(unittest.TestCase):
    def test_numbers_with_a_glued_unit(self):
        for cell, number in (("34min", "34"), ("1450EUR", "1450"), ("45m²", "45"),
                             ("145000円", "145000"), ("34分", "34")):
            with self.subTest(cell=cell):
                self.assertIn(number, content._row_numbers({"x": cell}))

    def test_an_article_number_is_still_not_data(self):
        for cell in ("A90", "90A-15", "A-90-15", "v2beta"):
            with self.subTest(cell=cell):
                self.assertEqual(content._row_numbers({"x": cell}), set())

    def test_a_correct_page_is_quiet(self):
        rows = [{"keyword": "nagoya", "rent": "87000円", "commute": "31分"}]
        page = type("P", (), {"url": SITE + "/rent/nagoya/", "text": "家賃は月87,000円、駅まで31分です。",
                              "title": "", "description": "", "lang": "ja"})()
        out = content.check_facts([page], {page.url: rows[0]}, rows, fact_units=["円", "分"])
        self.assertEqual([i for i in out if i[0] == "critical"], [])


class TestUnitSpellings(unittest.TestCase):
    def test_hyphenated_compounds(self):
        self.assertEqual(strong("Expect a 55-minute commute"), {"55": "minute"})
        self.assertEqual(strong("a 6-month deposit"), {"6": "month"})

    def test_singular_and_short_forms(self):
        self.assertIn("44", strong("the commute is 44 min"))
        self.assertIn("44", strong("the commute is 44 mins"))
        self.assertIn("4", strong("a deposit of 4 month"))

    def test_a_reading_time_is_not_a_fact(self):
        self.assertEqual(strong("5 min read"), {})

    def test_spelled_compound(self):
        patterns = content.build_spelled_patterns(UNITS)
        self.assertEqual(content._spelled_numbers_in("a six-month deposit", patterns, "en"),
                         {"6": ("month", "six-month")})

    def test_a_wrong_hyphenated_fact_is_critical(self):
        rows = [{"keyword": "berlin", "deposit": "3 months", "commute": "34 minutes"}]
        page = type("P", (), {"url": SITE + "/rent/berlin/", "lang": "en", "title": "",
                              "description": "",
                              "text": "Landlords ask for a 4-month deposit; a 44-minute ride."})()
        out = content.check_facts([page], {page.url: rows[0]}, rows, fact_units=UNITS)
        self.assertEqual([i[0] for i in out], ["critical"])
        self.assertIn("44", out[0][3])
        self.assertIn("4 month", out[0][3])


class TestPrices(unittest.TestCase):
    def test_space_after_the_sign(self):
        for text, number in (("ask $ 2,900 for", "2900"), ("€ 1.900 pro Monat", "1900"),
                             ("£ 1,900", "1900"), ("₹ 1,900", "1900")):
            with self.subTest(text=text):
                self.assertIn(number, content._numbers_in(text, None))

    def test_a_sign_after_a_number_is_not_the_next_price(self):
        self.assertEqual(content._numbers_in("1.900 € 12 Monate", None), {"1900": "€"})

    def test_k_suffix(self):
        self.assertEqual(content._numbers_in("$1.6k per unit", None), {"1600": "$ k"})
        self.assertEqual(content._numbers_in("$1.45K a month", None), {"1450": "$ K"})
        self.assertEqual(content._shown("1900", "$ k"), "$1.9k")
        self.assertFalse(content._supported("5000", "kg", {"5"}), "k in kg is not a thousand")
        self.assertEqual(content._numbers_in("18945 kgbp", None), {}, "k glued to a word")

    def test_cjk_compound(self):
        self.assertEqual(content._numbers_in("月14万5000円です", None), {"145000": "円"})
        self.assertEqual(content._numbers_in("9万8千円", None), {"98000": "円"})
        self.assertEqual(content._numbers_in("3万円", None), {"30000": "万円"})


class TestRangesAndLists(unittest.TestCase):
    def test_both_ends_of_a_range(self):
        self.assertEqual(set(strong("takes 12–27 minutes")), {"12", "27"})
        self.assertEqual(set(strong("4 to 6 months")), {"4", "6"})
        self.assertEqual(set(strong("10–15%")), {"10", "15"})
        self.assertEqual(set(strong("$1,600–2,400 per month")), {"1600", "2400"})
        self.assertEqual(set(strong("$950 to 1,900")), {"950", "1900"})
        self.assertEqual(set(strong("$1.5–2 million")), {"1500000", "2000000"})

    def test_lists_before_a_project_unit(self):
        self.assertEqual(set(strong("50 or 70 minutes")), {"50", "70"})
        self.assertEqual(set(strong("3, 4 or 5 months")), {"3", "4", "5"})

    def test_what_is_not_a_range(self):
        self.assertEqual(strong("From $1,450 - 2 bedrooms"), {"1450": "$"})
        self.assertEqual(strong("Route 66-5 minutes"), {"5": "minutes"})
        self.assertEqual(strong("COVID-19 5 minutes"), {"5": "minutes"})
        self.assertEqual(strong("$1,500 – 2026 prices"), {"1500": "$"})


class TestComputedFromTheRow(unittest.TestCase):
    ROW = {"rent": "$2,100", "deposit": "3 months", "commute": "34 minutes"}

    def how(self, number, unit):
        return content._derivation(number, content._row_numbers(self.ROW),
                                   content._row_kinds(self.ROW), content._kind(unit))

    def test_a_real_computation_is_still_for_the_eye(self):
        self.assertEqual(self.how("6300", "$"), "3 × 2100")

    def test_what_does_not_add_up(self):
        self.assertEqual(content._derivation("961", {"31", "1450"}), "", "a square")
        self.assertEqual(self.how("2037", "$"), "", "3 months are not a percent")
        self.assertEqual(self.how("102", "minutes"), "", "minutes × months")
        self.assertEqual(self.how("1156", "$"), "", "34 × 34")

    def test_a_real_percent(self):
        row = {"rent": "$1,450", "discount": "10%"}
        self.assertEqual(content._derivation("1305", content._row_numbers(row),
                                             content._row_kinds(row), "money"), "1450 − 10%")


class TestHead(Demo):
    def test_a_wrong_price_in_the_title(self):
        self.edit("berlin", lambda h: h.replace("<title>", "<title>From $1,900: ", 1))
        self.assertIn("$1900", self.found("berlin")["unsupported-number"]["message"])

    def test_a_wrong_price_in_the_description(self):
        tag = '<meta name="description" content="A flat costs $1,900 here.">'
        self.edit("berlin", lambda h: h.replace("</head>", tag + "</head>", 1))
        self.assertIn("$1900", self.found("berlin")["unsupported-number"]["message"])

    def test_correct_head_is_quiet(self):
        self.edit("berlin", lambda h: h.replace("<title>", "<title>From $1,450: ", 1))
        self.assertNotIn("unsupported-number", self.found("berlin"))


class TestDatasetFormats(Demo):
    def json_dataset(self, body, name="cities.json"):
        path = os.path.join(os.path.dirname(self.dir), name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(body)
        return path

    def test_json_rows_are_read(self):
        data = generate.read_dataset(self.dataset)
        path = self.json_dataset(json.dumps(data["rows"]))
        self.assertEqual(generate.read_dataset(path)["rows"], data["rows"])
        found = self.found("hamburg", path)
        self.assertIn("$1900", found["unsupported-number"]["message"])

    def test_json_lines_and_a_wrapped_array(self):
        rows = [{"keyword": "a", "price": 5}, {"keyword": "b", "price": None}]
        lines = self.json_dataset("\n".join(json.dumps(r) for r in rows), "x.jsonl")
        self.assertEqual(generate.read_dataset(lines)["rows"],
                         [{"keyword": "a", "price": "5"}, {"keyword": "b", "price": ""}])
        wrapped = self.json_dataset(json.dumps({"rows": rows}), "y.json")
        self.assertEqual(len(generate.read_dataset(wrapped)["rows"]), 2)

    def test_other_json_is_refused(self):
        with self.assertRaises(SourceError):
            generate.read_dataset(self.json_dataset('{"a": 1}', "z.json"))

    def test_an_empty_dataset_is_said_out_loud(self):
        path = self.json_dataset("keyword,rent\n", "empty.csv")
        _, printed = run_check(self.dir, path)
        self.assertIn("нет ни одной строки", printed)


# ============================================================================
# test_127_facts.py
#
# 1.27: сверка фактов — что проходило молча или поднималось зря.
#
# * множитель со страницы («$3k», «$34 million») снимался с любого числа строки;
# * «44分です» — за единицей CJK сразу идёт кана, и выдумка уходила в мелочи;
# * «34 min» и «3 mo» в данных не давали «minutes» и «months» в тексте;
# * «$1450-2000 a month» — верхний край, похожий на год, пропадал;
# * дата и адрес в ячейке давали строке числа месяца и дня;
# * число из чужой колонки поддерживало перестановку полей шаблона;
# * постоянная сайта по простому большинству прощала чужой залог;
# * обратный диапазон «50 to 34 minutes» терял первый край;
# * «$1,450 – 1600 Oak Avenue» читалось как диапазон цен;
# * единица в названии колонки (`rent_usd`) не участвовала в счёте «из строки».
# ============================================================================


ROW = {"keyword": "alpha", "rent": "$1,450", "deposit": "3 months", "commute": "34 minutes"}
OTHERS = [{"keyword": "beta", "rent": "$2,100", "deposit": "2 months", "commute": "29 minutes"},
          {"keyword": "gamma", "rent": "$1,600", "deposit": "4 months", "commute": "31 minutes"}]


def page(text, lang="en"):
    return type("P", (), {"url": SITE + "/p/alpha/", "lang": lang, "title": "",
                          "description": "", "text": text})()


def facts_facts127(text, row=ROW, others=OTHERS, units=UNITS, lang="en"):
    """{уровень: множество чисел} по странице строки `row`."""
    rows = [row] + list(others)
    p = page(text, lang)
    out = {}
    for level, _, _, said in content.check_facts([p], {p.url: row}, rows, fact_units=units):
        out.setdefault(level, set()).update(said.subject if hasattr(said, "subject") else said)
    return out


def critical(text, **kw):
    return facts_facts127(text, **kw).get("critical", set())


class TestScaleSuffix(unittest.TestCase):
    def test_a_scale_does_not_turn_a_row_number_into_a_price(self):
        found = critical("Rent is $1,450, deposit 3 months, commute 34 minutes. "
                         "A bond of $3k, parking $34k a year.")
        self.assertEqual(found, {"3000", "34000"})
        self.assertEqual(critical("Rent is $1,450. Buying costs $1,450k."), {"1450000"})
        self.assertEqual(critical("Rent is $1,450. A building sells for $34 million."),
                         {"34000000"})

    def test_a_bare_number_or_a_scaled_column_still_supports(self):
        row = {"keyword": "alpha", "price": "12.5"}
        self.assertEqual(critical("It costs $12.5 million.", row=row, others=[]), set())
        row = {"keyword": "alpha", "price_k": "1.6"}
        self.assertEqual(critical("It costs $1.6k or $1,600.", row=row, others=[]), set())
        self.assertEqual(content._column_scale("k"), 1, "a column named k is a key")


class TestCjkUnitBoundary(unittest.TestCase):
    ROW = {"keyword": "alpha", "rent": "145000円", "deposit": "3ヶ月", "commute": "34分"}
    UNITS = ["ヶ月", "円", "分"]

    def test_kana_after_the_unit(self):
        for text, number in (("通勤は44分です。", "44"), ("敷金は5ヶ月分が必要。", "5")):
            with self.subTest(text=text):
                self.assertIn(number, critical(text, row=self.ROW, others=[],
                                               units=self.UNITS, lang="ja"))

    def test_the_right_numbers_still_pass(self):
        self.assertEqual(critical("家賃は145000円です。敷金は3ヶ月分、通勤は34分です。",
                                  row=self.ROW, others=[], units=self.UNITS, lang="ja"), set())


class TestShortUnitsInData(unittest.TestCase):
    def test_short_forms_give_long_ones(self):
        forms = content._unit_forms(["min", "mo"])
        for word in ("minutes", "minute", "months", "month"):
            self.assertIn(word, forms)
        row = {"keyword": "alpha", "rent": "$1450", "deposit": "3 mo", "commute": "34min"}
        self.assertEqual(critical("Deposit 5 months, commute 44 minutes.", row=row,
                                  others=[], units=["min", "mo"]), {"5", "44"})
        self.assertEqual(critical("Deposit 3 months, commute 34 minutes.", row=row,
                                  others=[], units=["min", "mo"]), set())


class TestYearLikeRangeEnd(unittest.TestCase):
    def test_a_price_range_with_a_period(self):
        self.assertIn("2000", critical("Rent is $1450-2000 a month."))
        self.assertIn("2000", critical("Rent is $1,450–2000 per month."))

    def test_a_year_after_a_price_is_still_a_year(self):
        self.assertEqual(critical("Rent from $1,450 – 2026 guide."), set())
        self.assertEqual(critical("Rent in Alpha from $1,450 – 2026"), set())

    def test_a_year_like_number_inside_a_list(self):
        self.assertIn("1950", critical("Flats cost $1,450, 1950 or 2100 dollars."))
        text = "In 2026, 15 or 20 minutes"
        self.assertEqual(content._listed_before(text, text.index("20 min")), ["15"])


class TestDatesAndUrlsInTheRow(unittest.TestCase):
    def test_a_date_column_does_not_support_facts(self):
        for value in ("2026-11-18", "18.11.2026", "2026-11-18T10:30:00Z",
                      "https://data.example/2026/11/18/alpha"):
            with self.subTest(value=value):
                row = dict(ROW, checked=value)
                others = [dict(o, checked=value) for o in OTHERS]
                self.assertEqual(critical("Rent is $1,450, deposit 11 months, commute "
                                          "18 minutes.", row=row, others=others),
                                 {"11", "18"})

    def test_a_date_on_the_page_is_still_fine(self):
        row = {"keyword": "alpha", "rent": "145000円", "checked": "2026-11-18"}
        self.assertEqual(critical("11月18日に確認。家賃は145000円。", row=row, others=[],
                                  units=["円", "日", "月"], lang="ja"), set())

    def test_other_numbers_with_hyphens_still_count(self):
        row = {"keyword": "alpha", "processing": "3-5 days"}
        self.assertEqual(critical("Processing takes 3 to 5 days.", row=row, others=[],
                                  units=["days"]), set())


class TestSwappedSlots(unittest.TestCase):
    def test_a_number_from_another_measure(self):
        self.assertEqual(critical("Rent is $1,450, deposit 34 months, commute 3 minutes."),
                         {"34", "3"})
        self.assertEqual(critical("Rent is $34 a month, deposit 1450 months."),
                         {"34", "1450"})

    def test_a_bare_or_unknown_measure_supports_anything(self):
        row = {"keyword": "alpha", "rent_usd": "1450", "deposit": "3", "commute": "34 min by car"}
        self.assertEqual(critical("Rent is $1,450, deposit 3 months, commute 34 minutes.",
                                  row=row, others=[]), set())

    def test_same_measure_in_another_language_form(self):
        row = {"keyword": "alpha", "deposit": "3 месяца", "commute": "34 мин"}
        self.assertEqual(critical("Залог 3 месяцев, дорога 34 минуты.", row=row, others=[],
                                  units=["месяца", "мин", "минуты", "месяцев"], lang="ru"),
                         set())
        self.assertEqual(content._measure("mins"), content._measure("minutes"))
        self.assertEqual(content._measure("$ k"), "money")


class TestSiteConstantsNeedNearUnanimity(unittest.TestCase):
    def test_a_frequent_runner_up_is_row_data(self):
        rows = [{"deposit": "3 months"}] * 5 + [{"deposit": "2 months"}] * 3
        self.assertEqual(content._site_constants(rows), set())

    def test_a_rare_exception_keeps_the_constant(self):
        rows = [{"fee": "500"}] * 9 + [{"fee": "700"}]
        self.assertEqual(content._site_constants(rows), {"500"})

    def test_a_swapped_deposit_on_a_minority_row(self):
        row = {"keyword": "alpha", "deposit": "2 months"}
        others = [{"keyword": f"c{i}", "deposit": "3 months"} for i in range(5)] \
            + [{"keyword": f"d{i}", "deposit": "2 months"} for i in range(2)]
        self.assertEqual(critical("A deposit of 3 months.", row=row, others=others), {"3"})


class TestDescendingRange(unittest.TestCase):
    def test_the_first_end_goes_to_the_eye(self):
        found = facts_facts127("Rent is $1,450, deposit 3 months. The commute takes 50 to 34 "
                      "minutes depending on traffic.")
        self.assertEqual(found.get("critical", set()), set())
        self.assertIn("50", found.get("info", set()))


class TestHouseNumberAfterAPrice(unittest.TestCase):
    def test_a_street_number_is_not_a_range_end(self):
        self.assertEqual(critical("Rent is $1,450 – 1600 Oak Avenue, a deposit of 3 months "
                                  "and a commute of 34 minutes."), set())
        self.assertEqual(set(content._numbers_in("$1,450 – 1600 Oak Avenue", None)), {"1450"})

    def test_a_currency_word_keeps_the_range(self):
        self.assertEqual(set(content._numbers_in("€1.450 – 2.000 Euro", None)), {"1450", "2000"})
        self.assertIn("2200", critical("Rent is $1,450 – 2200 a month."))


class TestUnitInTheColumnName(unittest.TestCase):
    def test_a_total_from_bare_cells_goes_to_the_eye(self):
        row = {"keyword": "alpha", "rent_usd": "1450", "deposit_months": "3",
               "commute_minutes": "34"}
        found = facts_facts127("Rent is $1,450 a month and the deposit is 3 months, so you pay "
                      "$4,350 before moving in.", row=row, others=[])
        self.assertEqual(found.get("critical", set()), set())
        self.assertIn("4350", found.get("info", set()))


class TestDemoStillClean(unittest.TestCase):
    def test_demo_site_findings_do_not_grow(self):
        from indexgap import cli
        import io
        import json
        import sys
        from unittest import mock
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        folder = os.path.join(tempfile.mkdtemp(prefix="indexgap-127-"), "site")
        self.addCleanup(shutil.rmtree, os.path.dirname(folder), True)
        shutil.copytree(os.path.join(root, "examples", "demo-site"), folder)
        out = os.path.join(folder, "r.json")
        with mock.patch.object(sys, "stdout", io.StringIO()):
            cli.main(["check", folder, "--site", SITE, "--dataset",
                      os.path.join(folder, "cities.csv"), "--out", out])
        with open(out, encoding="utf-8") as fh:
            issues = json.load(fh)["issues"]
        wrong = sorted(i["url"] for i in issues if i["code"] == "unsupported-number")
        # Единственная выдумка демо — цена в Гамбурге.
        self.assertEqual(wrong, [SITE + "/rent/hamburg/"])


# ============================================================================
# test_129_g01.py
#
# 1.29 (g01): сверка цен и единиц.
#
# * множители цены «$2.54M», «£2.6m», «₹2.5 Cr», «₹25.2 L», «R$ 2,67 mi»;
# * голое число строки не прощает «$4.5M» и «$3k», если в строке есть цена;
# * то же число в другой валюте — «€1,296» при `$1,296`;
# * «1.540,– €» и другие цены с прочерком вместо копеек;
# * знаки и коды валют, которых не было: ฿, ₦, ₵, ﷼, kr, Dhs, KSh, CZK, HUF…;
# * `fact-drift` по SEK, NOK, лей, кронам, реалам, фунтам словом;
# * центы верхним индексом «$19<sup>99</sup>»;
# * `Free` в строке — это $0;
# * CJK-ячейки «押金3个月», «徒歩5分»;
# * перестановка км, м² и кг;
# * формы единицы: месяца/месяцев/месяц, Monate/Monat, meses/mes, ヶ月/か月;
# * «of 10 weeks» больше не пропадает из «просмотри глазами»;
# * «9-day», «5-bed», «wks», «kgs», «sqm», «kilometres»;
# * единица в названии колонки `deposit_months`;
# * порядковые «4th» — не единица.
# ============================================================================


def found(text, row, others=(), units=None, lang="en"):
    """{уровень: множество чисел} по странице строки `row`."""
    rows = [row] + list(others)
    if units is None:
        units = settings.units_from_dataset(rows, "keyword")
    p = page(text, lang)
    out = {}
    for level, _, _, said in content.check_facts([p], {p.url: row}, rows, fact_units=units):
        out.setdefault(level, set()).update(said.subject if hasattr(said, "subject") else said)
    return out


def critical_g01(text, row, **kw):
    return found(text, row, **kw).get("critical", set())


def by_eye(text, row, **kw):
    return found(text, row, **kw).get("info", set())


class TestPriceScales(unittest.TestCase):
    def test_scale_letters_after_a_currency(self):
        for text, price in (("Homes from $2.54M.", "2540000"), ("Homes from $2.55MM.", "2550000"),
                            ("Homes from $2.56 mn.", "2560000"), ("Homes from $2.57m.", "2570000"),
                            ("Valued at $2.58B.", "2580000000"), ("Homes from £2.6m.", "2600000"),
                            ("Flats from ₹2.5 Cr.", "25000000"), ("Flats from ₹25.2 L.", "2520000"),
                            ("Casas desde R$ 2,67 mi.", "2670000"),
                            ("Homes from 2.68M USD.", "2680000"), ("Homes from USD 2.69M.", "2690000")):
            with self.subTest(text=text):
                row = {"keyword": "alpha", "price": price}
                self.assertEqual(found(text, row, units=[]), {})
                self.assertTrue(critical_g01(text, {"keyword": "alpha", "price": "1"}, units=[]))

    def test_the_row_side_reads_them_too(self):
        row = {"keyword": "alpha", "price": "$2.54M"}
        self.assertEqual(found("Homes sell for $2,540,000.", row, units=[]), {})
        row = {"keyword": "alpha", "price": "₹2.5 Cr"}
        self.assertEqual(found("Homes sell for ₹2,50,00,000.", row, units=[]), {})

    def test_a_scale_letter_without_a_currency_is_not_a_million(self):
        self.assertEqual(content._numbers_in("Rooms from $50 B&B a night.", None), {"50": "$"})
        self.assertEqual(content._numbers_in("Flat 4 B €950 per month.", None), {"950": "€"})
        self.assertEqual(content._column_scale("area_m"), 1)

    def test_the_message_shows_the_price_as_written(self):
        self.assertEqual(content._shown("3540000", "$ M"), "$3.54M")
        self.assertEqual(content._shown("2690000", "USD M"), "USD 2.69M")


class TestBareNumberDoesNotForgivePrices(unittest.TestCase):
    def test_rating_and_bed_count(self):
        row = {"keyword": "alpha", "price": "$1,200,000", "rating": "4.5", "beds": "3"}
        for text, number in (("Homes sell for $4.5M.", "4500000"), ("Homes sell for $3M.", "3000000"),
                             ("Homes sell for $3k.", "3000")):
            with self.subTest(text=text):
                self.assertEqual(critical_g01(text, row, units=[]), {number})
        self.assertEqual(found("Homes sell for $1.2M.", row, units=[]), {})

    def test_a_bare_price_column_still_supports(self):
        row = {"keyword": "alpha", "price": "12.5"}
        self.assertEqual(found("It costs $12.5 million.", row, units=[]), {})


class TestCurrencyMismatch(unittest.TestCase):
    OTHERS = [{"keyword": "beta", "rent": "$2,100", "commute": "29 minutes"},
              {"keyword": "gamma", "rent": "$1,600", "commute": "31 minutes"}]

    def test_another_currency_is_critical(self):
        row = {"keyword": "alpha", "rent": "$1,296", "commute": "28 minutes"}
        self.assertEqual(critical_g01("Rent costs €1,296 a month.", row, others=self.OTHERS), {"1296"})
        self.assertEqual(critical_g01("Rent costs 1,296 ₽ a month.", row, others=self.OTHERS), {"1296"})

    def test_the_same_family_passes(self):
        row = {"keyword": "alpha", "rent": "$1,296", "commute": "28 minutes"}
        for text in ("Rent costs $1,296.", "Rent costs USD 1,296.", "Rent costs S$1,296.",
                     "Rent costs 1,296 dollars.", "Rent costs 1,296 pesos."):
            with self.subTest(text=text):
                self.assertEqual(found(text, row, others=self.OTHERS), {})
        row = {"keyword": "alpha", "rent": "1296 kr", "commute": "28 minutes"}
        self.assertEqual(found("Hyra 1296 SEK.", row, others=self.OTHERS), {})
        row = {"keyword": "alpha", "rent": "1296", "commute": "28 minutes"}
        self.assertEqual(found("Rent costs €1,296.", row, others=self.OTHERS), {})


class TestPriceNotations(unittest.TestCase):
    ROW = {"keyword": "alpha", "rent": "1450"}

    def test_dash_instead_of_cents(self):
        for text in ("Miete 1.540,- € im Monat.", "Miete 1.540,– € im Monat.",
                     "Miete 1540,-- € pro Monat.", "Miete 1540.-€ pro Monat.",
                     "Miete 1.540.– CHF pro Monat."):
            with self.subTest(text=text):
                self.assertEqual(critical_g01(text, self.ROW, units=[]), {"1540"})
        self.assertEqual(found("Miete 1.450,– € im Monat.", self.ROW, units=[]), {})

    def test_more_signs_and_codes(self):
        for text in ("Rent from ฿1,540.", "Rent from ₵1,540.", "Rent from ﷼1,540.",
                     "Rent ₦1,540 per month.", "Rent kr 1540 per month.", "Rent 1540 kr. per month.",
                     "Rent Dhs 1,540 per month.", "Rent KSh 1,540 per month.",
                     "Rent EGP 1540 per month.", "Rent 1540 CZK per month.",
                     "Rent 1540 HUF per month.", "Rent 1540 RON per month.",
                     "Rent 1540 NIS per month.", "Rent 1540 лв. per month.",
                     "Rent 1540 ر.س per month.", "Miete SFr. 1540 pro Monat."):
            with self.subTest(text=text):
                self.assertEqual(critical_g01(text, self.ROW, units=[]), {"1540"})

    def test_words_that_look_like_codes(self):
        self.assertEqual(content._numbers_in("Mix 2 ron con cola.", None), {})
        self.assertEqual(content._measure("hours"), "hour")
        self.assertEqual(content._measure("rms"), "")

    def test_free_supports_zero(self):
        row = {"keyword": "alpha", "price": "Free"}
        self.assertEqual(found("Entry is $0.", row, units=[]), {})
        self.assertEqual(critical_g01("Entry costs $25.", row, units=[]), {"25"})


class TestSuperscriptCents(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def text(self, body):
        path = os.path.join(self.root, "index.html")
        with open(path, "w", encoding="utf-8") as f:
            f.write("<!doctype html><html lang='en'><head><title>T</title></head>"
                    "<body><main><p>" + body + "</p></main></body></html>")
        return core.load_page(path, self.root, SITE).text

    def test_two_digits_are_cents(self):
        self.assertIn("$19.99", self.text("Only $19<sup>99</sup> a month."))
        self.assertIn("$1,407.00", self.text("Rent $1,407<sup>00</sup> a month."))

    def test_other_superscripts_are_kept(self):
        self.assertIn("45 m2", self.text("45 m<sup>2</sup>"))
        self.assertIn("1st", self.text("the 1<sup>st</sup> floor"))


class TestFactDriftCurrencies(unittest.TestCase):
    def test_kinds(self):
        for unit, kind in (("SEK", "SEK"), ("NOK", "NOK"), ("QAR", "QAR"), ("NZD", "NZD"),
                           ("reais", "BRL"), ("фунтов", "GBP"), ("lei", "RON"), ("Kč", "CZK"),
                           ('ש"ח', "ILS"), ("сум", "UZS"), ("₵", "GHS"), ("CZK", "CZK")):
            with self.subTest(unit=unit):
                self.assertEqual(facts._kind(unit), kind)


class TestCjkCells(unittest.TestCase):
    ROWS = [{"keyword": "alpha", "deposit": "押金3个月", "commute": "步行5分钟", "rent": "月租4500元"},
            {"keyword": "beta", "deposit": "押金2个月", "commute": "步行8分钟", "rent": "月租3800元"},
            {"keyword": "gamma", "deposit": "押金1个月", "commute": "步行12分钟", "rent": "月租5200元"}]

    def test_a_word_before_the_number(self):
        row = self.ROWS[0]
        self.assertEqual(found("押金3个月，步行5分钟，月租4500元。", row, others=self.ROWS[1:],
                               lang="zh"), {})
        self.assertEqual(critical_g01("押金6个月，步行5分钟，月租4900元。", row, others=self.ROWS[1:],
                                  lang="zh"), {"6", "4900"})

    def test_a_latin_article_code_is_still_dropped(self):
        self.assertEqual(content._numbers_of("A90"), [])
        self.assertEqual(content._numbers_of("徒歩5分"), ["5"])


class TestMeasures(unittest.TestCase):
    ROWS = [{"keyword": "alpha", "distance": "12 km", "area": "45 m²", "weight": "20 kg",
             "commute": "34 minutes"},
            {"keyword": "beta", "distance": "8 km", "area": "60 m²", "weight": "25 kg",
             "commute": "22 minutes"},
            {"keyword": "gamma", "distance": "15 km", "area": "52 m²", "weight": "30 kg",
             "commute": "27 minutes"}]

    def test_swapped_columns(self):
        self.assertEqual(critical_g01("It is 34 km away, 12 m², limit 45 kg, commute 20 minutes.",
                                  self.ROWS[0], others=self.ROWS[1:]), {"34", "12", "45", "20"})
        self.assertEqual(found("It is 12 km away, 45 m², limit 20 kg, commute 34 minutes.",
                               self.ROWS[0], others=self.ROWS[1:]), {})

    def test_long_and_short_spellings(self):
        rows = [dict(r, commute=r["commute"].replace("minutes", "min")) for r in self.ROWS]
        self.assertEqual(found("It is 12 kilometres away, 45 square metres, a 20-kg limit, "
                               "commute 34 minutes.", rows[0], others=rows[1:]), {})
        self.assertEqual(critical_g01("It is 19 kilometres away, 61 m2, limit 26 kgs, 53 sqm.",
                                  rows[0], others=rows[1:]), {"19", "61", "26", "53"})


class TestUnitForms(unittest.TestCase):
    def check(self, rows, text, lang, expected):
        self.assertEqual(critical_g01(text, rows[0], others=rows[1:], lang=lang), expected)

    def test_russian(self):
        rows = [{"keyword": "alpha", "deposit": "3 месяца", "commute": "34 минуты"},
                {"keyword": "beta", "deposit": "2 месяца", "commute": "22 минуты"},
                {"keyword": "gamma", "deposit": "4 месяца", "commute": "23 минуты"}]
        self.check(rows, "Залог 5 месяцев, дорога 25 минут.", "ru", {"5", "25"})
        self.check(rows, "Залог 1 месяц, дорога 21 минуту.", "ru", {"1", "21"})
        self.check(rows, "Залог 3 месяца, дорога 34 минуты.", "ru", set())

    def test_german_and_spanish(self):
        rows = [{"keyword": "alpha", "deposit": "3 Monate", "commute": "34 Minuten"},
                {"keyword": "beta", "deposit": "2 Monate", "commute": "22 Minuten"}]
        self.check(rows, "Kaution 1 Monat, Fahrt 1 Minute.", "de", {"1"})
        rows = [{"keyword": "alpha", "deposit": "3 meses", "commute": "34 minutos"},
                {"keyword": "beta", "deposit": "2 meses", "commute": "22 minutos"}]
        self.check(rows, "Depósito de 1 mes.", "es", {"1"})

    def test_japanese_month_spellings(self):
        rows = [{"keyword": "alpha", "deposit": "3ヶ月", "commute": "34分"},
                {"keyword": "beta", "deposit": "2ヶ月", "commute": "22分"}]
        self.check(rows, "敷金は5か月分、通勤は34分です。", "ja", {"5"})
        self.check(rows, "敷金は6カ月です。", "ja", {"6"})
        self.assertIn("ヶ月", content._unit_forms(["ヶ月分"]))

    def test_short_plurals_and_hyphens(self):
        rows = [{"keyword": "alpha", "wait": "3 days", "size": "2 beds"},
                {"keyword": "beta", "wait": "4 days", "size": "3 beds"}]
        self.check(rows, "Expect a 9-day wait in a 5-bed house.", "en", {"9", "5"})
        rows = [{"keyword": "alpha", "wait": "3 weeks"}, {"keyword": "beta", "wait": "4 weeks"}]
        self.check(rows, "Expect 9 wks or a 7-wk wait.", "en", {"9", "7"})

    def test_russian_spelled_numbers_in_another_case(self):
        rows = [{"keyword": "alpha", "warranty": "6 месяцев"},
                {"keyword": "beta", "warranty": "9 месяцев"}]
        self.assertEqual(by_eye("Гарантия — два месяца.", rows[0], others=rows[1:], lang="ru"),
                         {"2"})


class TestScaleTop(unittest.TestCase):
    ROWS = [{"keyword": "alpha", "commute": "34 minutes", "rent": "$1450"},
            {"keyword": "beta", "commute": "22 minutes", "rent": "$1600"}]

    def test_of_without_a_rating_keeps_the_number(self):
        self.assertEqual(by_eye("Rent $1450, commute 34 minutes, a deposit of 10 weeks.",
                                self.ROWS[0], others=self.ROWS[1:]), {"10"})

    def test_a_rating_top_is_still_dropped(self):
        for text in ("Rated 4.6 out of 5 by guests.", "Rated 4.6/5 by guests.",
                     "Rated 4,6 из 5 by guests."):
            with self.subTest(text=text):
                self.assertEqual(found(text, self.ROWS[0], others=self.ROWS[1:]), {})


class TestColumnUnits(unittest.TestCase):
    ROWS = [{"keyword": "alpha", "rent_usd": "1450", "deposit_months": "3", "commute_minutes": "34"},
            {"keyword": "beta", "rent_usd": "2100", "deposit_months": "2", "commute_minutes": "29"},
            {"keyword": "gamma", "rent_usd": "1600", "deposit_months": "4", "commute_minutes": "31"}]

    def test_units_from_column_names(self):
        self.assertEqual(set(settings.units_from_dataset(self.ROWS, "keyword")),
                         {"months", "minutes"})
        self.assertEqual(content.column_unit("price_per_month"), "")
        self.assertEqual(content.column_unit("deposit_months"), "months")

    def test_invented_and_swapped_terms(self):
        row, others = self.ROWS[0], self.ROWS[1:]
        self.assertEqual(critical_g01("Deposit 5 months, commute 44 minutes.", row, others=others),
                         {"5", "44"})
        self.assertEqual(critical_g01("Rent $1450, deposit 34 months, commute 3 minutes.", row,
                                  others=others), {"34", "3"})
        self.assertEqual(found("Rent $1450, deposit 3 months, commute 34 minutes.", row,
                               others=others), {})


class TestOrdinals(unittest.TestCase):
    def test_ordinals_are_not_units(self):
        rows = [{"keyword": "alpha", "floor": "4th", "rent": "$1450"},
                {"keyword": "beta", "floor": "5th", "rent": "$1600"},
                {"keyword": "gamma", "floor": "6th", "rent": "$900"}]
        self.assertNotIn("th", settings.units_from_dataset(rows, "keyword"))
        self.assertEqual(found("The 4th floor of a 19th-century building, viewings until the "
                               "20th. Rent $1450.", rows[0], others=rows[1:]), {})


# ============================================================================
# test_129_g04.py
#
# 1.29 (g04): цифры на арабских, персидских, ивритских, индийских, тайских
# и индонезийских страницах.
#
# * «يورو», «في المئة», «ש״ח», «฿18,000», «18,000.- บาท» — тоже цены и проценты;
# * множители «ألف», «هزار», «लाख», «juta», «ล้าน» умножают число;
# * арабская запятая разрядов, персидская дробь через косую черту, ZWNJ у цифры;
# * перечисление со слитным «و١٤٩» и «ו-149»;
# * знаки гласных не обрезают единицу: «মাস» и «মিনিট» — разные меры;
# * год буддийской эры с подписью — год, а не выдумка;
# * `fact-drift`: валюта вне словаря сравнивается сама с собой, `Rp` — явная.
# ============================================================================


class Page:
    def __init__(self, text, lang="en"):
        self.url = SITE + "/p/a/"
        self.lang = lang
        self.title = ""
        self.description = ""
        self.text = text


def levels(text, row, units=(), lang="en"):
    page = Page(text, lang)
    return {level for level, _, code, _ in content.check_facts(
        [page], {page.url: row}, [row], fact_units=list(units))
        if code in ("unsupported-number", "check-by-eye")}


def nums(text, units=None):
    return content._numbers_in(text, content.build_fact_pattern(units) if units else None)


def facts_of(text):
    return facts.facts_of(Page(text))


class TestRtlPrices(unittest.TestCase):
    def test_arabic_euro_and_percent(self):
        self.assertEqual(nums("رسوم ٩٩ يورو"), {"99": "يورو"})
        self.assertEqual(nums("٨٠ في المئة"), {"80": "%"})
        self.assertEqual(facts_of("٤٠٠ يورو"), {"EUR": {"400": "400 يورو"}})

    def test_gershayim_shekel(self):
        self.assertEqual(nums("כ-9,900 ש״ח לחודש"), {"9900": 'ש"ח'})
        self.assertEqual(set(facts_of("350 ש״ח")), {"ILS"})
        self.assertEqual(facts_of("ILS 530"), {"ILS": {"530": "ILS 530"}})

    def test_attached_conjunction_lists(self):
        self.assertEqual(set(nums("بين ٩٢، ٤٥ و١٬٣٠٠ دولار")), {"92", "45", "1300"})
        self.assertEqual(set(nums("92, 49 ו-149 דולר")), {"92", "49", "149"})

    def test_rtl_scale_words(self):
        self.assertEqual(nums("٣ ملايين دولار"), {"3000000": "ملايين دولار"})
        self.assertEqual(set(nums("۹۹ هزار تومان")), {"99000"})
        self.assertEqual(levels("۳۰ هزار تومان", {"keyword": "a", "rent": "30000 تومان"}),
                         set())
        self.assertEqual(levels("٩ آلاف دولار", {"keyword": "a", "rent": "$2,100"}),
                         {"critical"})

    def test_arabic_comma_thousands(self):
        self.assertEqual(nums("حوالي ١،٦٠٠ دولار"), {"1600": "دولار"})
        self.assertEqual(levels("حوالي ١،٦٠٠ دولار شهريًا", {"keyword": "a", "rent": "$1,600"}),
                         set())
        # Год без пробела после запятой — не разряды.
        self.assertNotIn("2026150", nums("٢٠٢٦،١٥٠ دولار"))

    def test_persian_slash_decimal(self):
        self.assertEqual(nums("نرخ ۳/۵ درصد"), {"3.5": "%"})
        self.assertEqual(levels("نرخ ۳/۵ درصد", {"keyword": "a", "rate": "3.5%"}), set())
        # Дата — не дробь.
        self.assertNotIn("1403.05", content._same_signs("۱۴۰۳/۰۵/۱۲"))

    def test_invisible_marks_at_digits(self):
        self.assertEqual(nums("۹۹‌٪"), {"99": "%"})
        self.assertEqual(nums("٣٥⁠دولار"), {"35": "دولار"})
        self.assertEqual(nums("١​٤٥٠ دولار"), {"1450": "دولار"})
        # ZWNJ внутри персидского слова остаётся.
        self.assertIn("‌", content._same_signs("می‌شود"))


class TestIndicThaiIndonesian(unittest.TestCase):
    def test_scale_words(self):
        self.assertEqual(set(nums("₹15 लाख")), {"1500000"})
        self.assertEqual(set(nums("Rp 8,5 juta")), {"8500000"})
        self.assertEqual(set(nums("15 ล้านบาทต่อเดือน")), {"15000000"})
        self.assertEqual(set(nums("๑.๒ หมื่นบาท")), {"12000"})
        self.assertEqual(levels("किराया ₹15 करोड़", {"keyword": "a", "rent": "₹15 लाख"}, lang="hi"),
                         {"critical"})
        self.assertEqual(levels("Sewa Rp 15 miliar", {"keyword": "a", "rent": "Rp 15 juta"},
                                lang="id"), {"critical"})
        self.assertEqual(levels("ราคา 15 ล้านบาท", {"keyword": "a", "price": "15 พันบาท"},
                                lang="th"), {"critical"})

    def test_correct_scaled_prices_are_quiet(self):
        self.assertEqual(levels("Sewa Rp 8,5 juta", {"keyword": "a", "rent": "Rp 8.500.000"},
                                units=["juta"], lang="id"), set())
        self.assertEqual(levels("किराया ₹1.5 लाख", {"keyword": "a", "rent": "₹1,50,000"},
                                units=["लाख"], lang="hi"), set())
        self.assertEqual(levels("ค่าเช่า 1.5 แสนบาทต่อปี", {"keyword": "a", "rent": "150,000 บาท"},
                                lang="th"), set())

    def test_baht_sign_before_the_number(self):
        self.assertEqual(nums("Rent ฿18,000 per month"), {"18000": "฿"})
        self.assertEqual(levels("A condo costs ฿95,000 a month", {"keyword": "a", "rent": "฿15,000"}),
                         {"critical"})

    def test_dash_after_the_price(self):
        self.assertEqual(nums("ค่าเช่า 18,000.- บาท"), {"18000": "บาท"})
        self.assertEqual(nums("शुल्क 2,50,000/- रुपये"), {"250000": "रुपये"})

    def test_units_keep_vowel_signs(self):
        rows = [{"keyword": k, "deposit": d, "commute": c}
                for k, d, c in (("a", "৩ মাস", "৩৪ মিনিট"), ("b", "২ মাস", "২৯ মিনিট"))]
        self.assertEqual(sorted(settings.units_from_dataset(rows, "keyword")), ["মাস", "মিনিট"])
        units = settings.units_from_dataset(rows, "keyword")
        self.assertEqual(levels("জামানত ৩৪ মাস, যাতায়াত ৩ মিনিট।", rows[0], units, "bn"),
                         {"critical"})
        self.assertEqual(levels("জামানত ৩ মাস, যাতায়াত ৩৪ মিনিট।", rows[0], units, "bn"), set())

    def test_counting_words_are_not_facts(self):
        self.assertEqual(levels("किराया ₹15000 है। आवेदन 3 चरण में और 2 बार में होता है। 5 तरीके हैं।",
                                {"keyword": "a", "rent": "₹15000"}, lang="hi"), set())
        self.assertEqual(levels("ভাড়া ১৫০০০ টাকা। আবেদন ৩ ধাপ এবং ২ বার। ৪ উপায়",
                                {"keyword": "a", "rent": "15000 টাকা"}, lang="bn"), set())

    def test_buddhist_era_year(self):
        row = {"keyword": "a", "commute": "15-20 นาที"}
        self.assertEqual(levels("ในปี 2569, 15 หรือ 20 นาที โดยรถไฟ", row, ["นาที"], "th"), set())
        self.assertEqual(levels("ค่าธรรมเนียม 1,450 บาท ข้อมูลปี 2569 ล่าสุด",
                                {"keyword": "a", "fee": "1,450 บาท"}, lang="th"), set())
        self.assertEqual(levels("ค่าธรรมเนียม ฿1,450 ปี ๒๕๖๙", {"keyword": "a", "fee": "฿1,450"},
                                lang="th"), set())
        # Без подписи эры 2569 — не год.
        self.assertEqual(levels("ใน 2569, 15 หรือ 20 นาที", row, ["นาที"], "th"), {"critical"})


class TestDriftCurrencies(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="indexgap-129g04-")
        self.addCleanup(shutil.rmtree, self.root, True)

    def cluster(self, slug, texts):
        for lang, body in texts.items():
            alts = "".join(f'<link rel="alternate" hreflang="{other}" href="{SITE}/{other}/{slug}/">'
                           for other in texts)
            folder = os.path.join(self.root, lang, slug)
            os.makedirs(folder, exist_ok=True)
            with open(os.path.join(folder, "index.html"), "w", encoding="utf-8") as fh:
                fh.write(f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
                         f'<title>Fees {slug}</title><link rel="canonical" href="{SITE}/{lang}/{slug}/">'
                         f'{alts}</head><body><main><h1>Fees</h1><p>{body}</p></main></body></html>')

    def drift(self):
        pages, _ = core.load_pages(self.root, SITE)
        return sorted(i[1].replace(SITE, "") for i in facts.drift(pages))

    def test_unknown_currency_is_compared_with_itself(self):
        self.cluster("a", {"ar": "رسوم ٥٠٠ جنيه وضريبة ٢٠ ﷼", "fa": "هزینه ۸۰۰ جنيه و ۲۰ ﷼"})
        self.cluster("b", {"ar": "رسوم ٥٠٠ جنيه", "fa": "هزینه ۵۰۰ جنيه"})
        # Оригинал без x-default и английского — самая богатая фактами версия.
        self.assertEqual([p.split("/")[2] for p in self.drift()], ["a"])

    def test_scale_words_and_rupee_forms(self):
        self.cluster("lakh", {"en": "The fee is ₹15 lakh.", "hi": "शुल्क ₹15 लाख है।"})
        self.cluster("tax", {"en": "The tax is ₹1,500 per year.", "hi": "कर 1,800 रुपए प्रति वर्ष है।"})
        self.assertEqual(self.drift(), ["/hi/tax/"])

    def test_rupiah_is_not_a_conversion(self):
        self.cluster("visa", {"en": "The visa fee is Rp 150,000.", "id": "Biaya visa Rp 500.000."})
        self.cluster("ok", {"en": "The visa fee is Rp 150,000.", "id": "Biaya visa Rp 150.000."})
        self.assertEqual(self.drift(), ["/id/visa/"])

    def test_arabic_euro_and_shekel(self):
        self.cluster("eu", {"en": "The fee is €40.", "ar": "الرسوم ٤٠٠ يورو."})
        self.cluster("il", {"en": "The fee is ILS 530.", "he": "האגרה 350 ש״ח."})
        self.cluster("same", {"en": "The fee is €40 or ILS 530.", "he": "האגרה 40 יורו או 530 ש״ח."})
        self.assertEqual(self.drift(), ["/ar/eu/", "/he/il/"])


# ============================================================================
# test_number_words.py
#
# Числа прописью в сверке фактов.
#
# На тестовом каталоге услуг по городам страница обещала «гарантия на работу —
# двенадцать месяцев» при `6 месяцев` в строке датасета, и сверка прошла молча:
# числа читались только цифрами. Та же страница с «12 месяцев» давала критичную
# находку. Сроки и количества модель пишет словами охотнее, чем цены, — то есть
# мимо проверки шла ровно та выдумка, ради которой она существует.
#
# Читается только однозначное: числительное от 2 до 99 сразу перед единицей
# проекта, по-русски и по-английски. Всё остальное — речь, и проверка молчит.
#
# Уровень — «просмотри глазами»: прописью пишут и общие слова о предмете. На
# демо-сайте «usually within three to six months» стоит в обычном абзаце при
# `3 months` в строке, и критичная находка там была бы ложной.
# ============================================================================


SITE_NUMBERWORDS = "https://example.com"


def page_numberwords(text, lang="ru"):
    return SimpleNamespace(url=SITE_NUMBERWORDS + "/a/", text=text, lang=lang)


def checked(text, row, units, lang="ru"):
    """Находки о числах одной страницы: (критичные, «просмотри глазами»)."""
    p = page_numberwords(text, lang)
    issues = content.check_facts([p], {p.url: row}, [row], fact_units=units)
    return ([i[3] for i in issues if i[2] == "unsupported-number"],
            [i[3] for i in issues if i[2] == "check-by-eye"])


def by_eye_numberwords(text, row, units, lang="ru"):
    return checked(text, row, units, lang)[1]


class Russian(unittest.TestCase):
    ROW = {"keyword": "ремонт", "warranty": "6 месяцев", "arrival": "40 минут"}
    UNITS = ["месяцев", "минут"]

    def found(self, text, row=None):
        return by_eye_numberwords(text, row or self.ROW, self.UNITS)

    def test_a_number_written_out_is_shown_to_the_reader(self):
        critical, found = checked("Гарантия на работу — двенадцать месяцев.",
                                  self.ROW, self.UNITS)
        self.assertEqual(len(found), 1)
        # Находка показывает число так, как оно стоит на странице.
        self.assertIn("двенадцать месяцев", found[0])
        # Список для просмотра, а не приговор: `--strict` на нём не падает.
        self.assertEqual(critical, [])

    def test_a_number_from_the_row_is_not_a_finding(self):
        self.assertEqual(self.found("Гарантия на работу — шесть месяцев."), [])
        self.assertEqual(self.found("Мастер приедет через сорок минут."), [])

    def test_the_genitive_is_read(self):
        self.assertEqual(len(self.found("Бесплатный ремонт в течение двенадцати месяцев.")), 1)
        self.assertEqual(self.found("Бесплатный ремонт в течение шести месяцев."), [])

    def test_tens_and_ones_are_one_number(self):
        found = self.found("Мастер приедет через двадцать пять минут.")
        self.assertEqual(len(found), 1)
        self.assertIn("двадцать пять минут", found[0])
        row = dict(self.ROW, arrival="25 минут")
        self.assertEqual(self.found("Мастер приедет через двадцать пять минут.", row), [])
        # Не 20 и не 5 по отдельности: строка с 20 не оправдывает «двадцать пять».
        row = dict(self.ROW, arrival="20 минут")
        self.assertEqual(len(self.found("Мастер приедет через двадцать пять минут.", row)), 1)

    def test_the_tail_of_a_bigger_number_is_not_read(self):
        # Сотни не разбираются; «сто двадцать» как 20 — неверное чтение,
        # а неверно прочитанное число хуже непрочитанного.
        row = dict(self.ROW, arrival="120 минут")
        self.assertEqual(self.found("Работа займёт сто двадцать минут.", row), [])
        self.assertEqual(self.found("Работа займёт сто двадцать минут."), [])

    def test_a_word_that_is_not_a_project_unit_is_speech(self):
        self.assertEqual(self.found("Объясним в два слова, почему три причины важны."), [])

    def test_a_unit_of_one_letter_or_a_function_word_is_not_a_unit(self):
        # «220 В» в датасете делает единицей предлог: «три в ряд» — не вольты.
        row = {"keyword": "ремонт", "power": "220 В", "term": "3 дня"}
        self.assertEqual(by_eye_numberwords("Починим три в ряд.", row, ["в", "В"]), [])
        self.assertEqual(content.build_spelled_patterns(["в", "a", "in", "₽"]), {})

    def test_one_is_a_figure_of_speech(self):
        row = {"keyword": "ремонт", "term": "3 дня"}
        self.assertEqual(by_eye_numberwords("Починим за один день.", row, ["день", "дня"]), [])
        # А «два дня» при трёх в строке — уже расхождение.
        self.assertEqual(len(by_eye_numberwords("Починим за два дня.", row, ["день", "дня"])), 1)

    def test_the_digit_is_reported_once(self):
        critical, found = checked("Гарантия 12 месяцев. Да, целых двенадцать месяцев.",
                                  self.ROW, self.UNITS)
        self.assertEqual(len(critical), 1)
        self.assertIn("12", critical[0])
        self.assertEqual(found, [])

    def test_capitals_and_collective_numerals_are_read(self):
        self.assertEqual(len(self.found("ГАРАНТИЯ — ДВЕНАДЦАТЬ МЕСЯЦЕВ.")), 1)
        row = {"keyword": "ремонт", "term": "2 суток"}
        found = by_eye_numberwords("Починим за трое суток.", row, ["суток"])
        self.assertEqual(len(found), 1)
        self.assertIn("трое суток", found[0])
        self.assertEqual(by_eye_numberwords("Починим за двое суток.", row, ["суток"]), [])

    def test_a_typographic_dash_joins_tens_and_ones(self):
        # С одним ASCII-дефисом «двадцать–пять минут» читалось как «пять минут».
        row = dict(self.ROW, arrival="5 минут")
        for dash in ("-", "\u2010", "\u2011", "\u2013", "\u2014"):
            with self.subTest(dash=repr(dash)):
                found = self.found(f"Мастер приедет через двадцать{dash}пять минут.", row)
                self.assertEqual(len(found), 1)
                self.assertIn("двадцать", found[0])
        row = dict(self.ROW, arrival="25 минут")
        self.assertEqual(self.found("Мастер приедет через двадцать\u2013пять минут.", row), [])

    def test_a_dash_between_spaces_is_not_a_joiner(self):
        # Тире в пробелах разделяет части фразы: это «пять минут», а не 25.
        row = dict(self.ROW, arrival="5 минут")
        self.assertEqual(self.found("Мастеров двадцать \u2013 пять минут до вас.", row), [])

    def test_the_project_unit_is_not_hidden_behind_another_word(self):
        # То же число при случайном слове не должно прятать фразу с единицей
        # проекта — и наоборот: показываются оба написания.
        found = self.found("Нас выбрали 12 клиентов. Гарантия — двенадцать месяцев.")
        self.assertEqual(len(found), 1)
        self.assertIn("двенадцать месяцев", found[0])
        self.assertIn("12 клиентов", found[0])
        # И за «и ещё N» ей не место: в списке она первая.
        noise = " ".join(f"{1000 + i} клиентов." for i in range(9))
        found = self.found(noise + " Гарантия — двенадцать месяцев.")
        self.assertIn("двенадцать месяцев", found[0])

    def test_without_project_units_nothing_is_read(self):
        self.assertEqual(by_eye_numberwords("Гарантия — двенадцать месяцев.", self.ROW, None), [])
        self.assertEqual(content.build_spelled_patterns([]), {})


class English(unittest.TestCase):
    ROW = {"keyword": "berlin", "deposit": "3 months", "commute": "34 minutes"}
    UNITS = ["months", "minutes"]

    def found(self, text, lang="en"):
        return by_eye_numberwords(text, self.ROW, self.UNITS, lang)

    def test_a_number_written_out_is_shown_to_the_reader(self):
        found = self.found("Landlords ask for a deposit of twelve months of rent.")
        self.assertEqual(len(found), 1)
        self.assertIn("twelve months", found[0])
        self.assertEqual(self.found("Landlords ask for a deposit of three months."), [])

    def test_general_prose_is_a_list_to_look_through_not_a_verdict(self):
        # Абзац демо-сайта: общие слова о предмете при `3 months` в строке.
        critical, found = checked("The deposit comes back with interest, usually within "
                                  "three to six months of moving out.",
                                  self.ROW, self.UNITS, "en")
        self.assertEqual(critical, [])
        self.assertEqual(len(found), 1)
        self.assertIn("six months", found[0])

    def test_tens_and_ones_with_and_without_a_hyphen(self):
        for text in ("The commute is forty-five minutes.", "The commute is forty five minutes."):
            with self.subTest(text=text):
                self.assertEqual(len(self.found(text)), 1)
        self.assertEqual(self.found("The commute is thirty-four minutes."), [])

    def test_the_tail_of_a_bigger_number_is_not_read(self):
        self.assertEqual(self.found("The lease runs one hundred and twenty months."), [])
        self.assertEqual(self.found("It took two thousand five minutes."), [])
        # И через знак: запятая или дефис числа не начинают.
        self.assertEqual(self.found("It took one thousand, twenty minutes."), [])
        self.assertEqual(self.found("The lease runs one hundred-twenty months."), [])

    def test_one_and_plain_speech_are_not_read(self):
        row = {"keyword": "berlin", "notice": "3 month"}
        self.assertEqual(by_eye_numberwords("Cancel within one month.", row, ["month"], "en"), [])
        self.assertEqual(self.found("Three reasons and two ways to save."), [])

    def test_the_numeral_and_the_unit_are_whole_words(self):
        # «often months» — не «ten months», а единица `month` — не начало «months».
        self.assertEqual(self.found("Deposits are often months late."), [])
        row = {"keyword": "berlin", "notice": "3 month"}
        self.assertEqual(by_eye_numberwords("A stay of six months.", row, ["month"], "en"), [])
        self.assertEqual(len(self.found("Twelve Months of rent.")), 1)

    def test_a_typographic_dash_joins_tens_and_ones(self):
        # «twenty‑six months» при 6 в строке: выдуманные 26 сходили за данные.
        row = dict(self.ROW, deposit="6 months")
        for dash in ("\u2010", "\u2011", "\u2013", "\u2014"):
            with self.subTest(dash=repr(dash)):
                found = by_eye_numberwords(f"A deposit of twenty{dash}six months.", row, self.UNITS, "en")
                self.assertEqual(len(found), 1)
                self.assertIn("twenty", found[0])
        # Мягкий перенос стоит внутри слова и на странице не виден.
        found = by_eye_numberwords("A deposit of twen\u00adty-six months.", row, self.UNITS, "en")
        self.assertEqual(len(found), 1)
        self.assertIn("twenty-six months", found[0])

    def test_a_dash_between_spaces_is_not_a_joiner(self):
        row = dict(self.ROW, commute="5 minutes")
        self.assertEqual(by_eye_numberwords("The crew numbers twenty \u2014 five minutes after your call "
                                "they are on the road.", row, self.UNITS, "en"), [])

    def test_a_numeral_glued_to_another_word_is_not_read(self):
        # «top-six months» — не «six months»; «fourty-six» при 6 в строке не
        # должно сойти за данные, а раз слово не прочитано — проверка молчит.
        self.assertEqual(self.found("A top-six months ranking and a sub-ten minutes run."), [])
        self.assertEqual(self.found("A deposit of fourty-six months."), [])

    def test_neighbouring_blocks_are_not_one_number(self):
        # Пункты списка в тексте страницы разделены пробелом.
        row = dict(self.ROW, commute="5 minutes")
        self.assertEqual(by_eye_numberwords("A crew of twenty Five minutes from the centre",
                                row, self.UNITS, "en"), [])
        self.assertEqual(len(by_eye_numberwords("Twenty Five Minutes From The Centre",
                                    row, self.UNITS, "en")), 1)

    def test_a_digit_with_another_word_is_still_shown(self):
        # Раньше список называл «6 awards»; фраза прописью его не вытесняет.
        found = self.found("We won 6 awards. The deposit comes back within three to six months.")
        self.assertEqual(len(found), 1)
        self.assertIn("six months", found[0])
        self.assertIn("6 awards", found[0])

    def test_a_function_word_is_not_a_unit(self):
        row = {"keyword": "berlin", "fuse": "16 A", "width": "30 in"}
        self.assertEqual(by_eye_numberwords("Take two a day or twelve a week, two in a row.",
                                row, ["a", "in"], "en"), [])

    def test_a_letter_outside_the_dictionary_is_not_read(self):
        # Без учёта регистра `i` совпадает с турецкими `İ` и `ı`, `s` — с `ſ`.
        # Поиск по словарю падал с KeyError и останавливал весь прогон.
        for text in ("WARRANTY: SİX MONTHS.", "sıx months", "ſix months",
                     "THİRTY minutes", "thırty-five minutes", "twenty-sıx minutes"):
            with self.subTest(text=text):
                self.assertEqual(self.found(text), [])

    def test_the_dictionary_is_used_only_for_its_own_language(self):
        text = "Kaution: twelve months."
        self.assertEqual(self.found(text, lang="de"), [])
        # Без `lang` язык неизвестен — читаются оба словаря.
        self.assertEqual(len(self.found(text, lang="")), 1)
        self.assertEqual(len(self.found(text, lang="en-GB")), 1)
        self.assertEqual(len(self.found(text, lang="EN")), 1)
        self.assertEqual(self.found(text, lang="DE"), [])


class ThroughTheCommandLine(unittest.TestCase):
    """Тест защищает ровно ту строку, которая в нём записана: путь через `check`."""

    def test_check_lists_the_written_out_number(self):
        root = tempfile.mkdtemp(prefix="indexgap-words-")
        self.addCleanup(shutil.rmtree, root, True)
        site = os.path.join(root, "site")
        rows = [("kazan", "6 месяцев", "двенадцать месяцев"),
                ("samara", "9 месяцев", "девять месяцев")]
        for slug, _, written in rows:
            os.makedirs(os.path.join(site, "remont", slug))
            with open(os.path.join(site, "remont", slug, "index.html"), "w",
                      encoding="utf-8") as fh:
                fh.write('<!doctype html><html lang="ru"><head><title>Ремонт стиральных '
                         f'машин: {slug}</title></head><body><main><h1>Ремонт: {slug}</h1>'
                         f"<p>Гарантия на работу — {written}.</p></main></body></html>")
        dataset = os.path.join(root, "rows.csv")
        with open(dataset, "w", encoding="utf-8") as fh:
            fh.write("keyword,warranty\n" + "".join(f"{s},{w}\n" for s, w, _ in rows))
        out = os.path.join(root, "r.json")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["check", site, "--site", SITE_NUMBERWORDS, "--dataset", dataset,
                             "--no-aeo", "--out", out])
        self.assertEqual(code, 0)
        data = json.loads(pathlib.Path(out).read_text(encoding="utf-8"))
        found = {i["url"]: i for i in data["issues"] if i["code"] == "check-by-eye"}
        self.assertEqual(list(found), [SITE_NUMBERWORDS + "/remont/kazan/"])
        self.assertIn("двенадцать месяцев", found[SITE_NUMBERWORDS + "/remont/kazan/"]["message"])
        self.assertEqual(found[SITE_NUMBERWORDS + "/remont/kazan/"]["level"], "info")
        self.assertNotIn("unsupported-number", [i["code"] for i in data["issues"]])


# ============================================================================
# test_languages.py
#
# Одни и те же проверки на разных языках, письменностях и записях чисел.
#
# Конвейер генерирует страницы на десятках языков, и проверка, выверенная на
# русском и английском, ломается на остальных тихо: `₹12,34,567` читалось как
# 12,34, `٩٥٪` не считалось процентом, `9.900 €` и `5万元` уходили «на проверку
# глазами» вместо критичной находки. Каждый случай здесь — страница и строка
# данных через настоящий `check`, как у пользователя.
# ============================================================================


# (название, lang, dir, текст страницы, значение в данных, должна ли быть
# критичная находка unsupported-number)
NUMBERS = [
    ("en 1,234.50", "en", "ltr", "The price is $1,234.50 per month for this plan.", "1234.50", False),
    ("de 1.234,50", "de", "ltr", "Der Preis beträgt 1.234,50 € pro Monat für diesen Tarif.", "1234.5", False),
    ("fr nbsp", "fr", "ltr", "Le prix est de 1 234,50 € par mois pour cette offre.", "1234.5", False),
    ("fr narrow nbsp", "fr", "ltr", "Le prix est de 1 234,50 € par mois pour cette offre.", "1234.5", False),
    ("ch apostrophe", "de", "ltr", "Der Preis beträgt CHF 1'234.50 pro Monat für diesen Tarif.", "1234.5", False),
    ("ch typographic apostrophe", "de", "ltr", "Der Preis beträgt CHF 1’234.50 pro Monat.", "1234.5", False),
    ("in lakh", "en", "ltr", "The price is ₹12,34,567 for this apartment in Pune.", "1234567", False),
    ("in lakh invented", "en", "ltr", "The price is ₹12,34,567 for this apartment in Pune.", "999000", True),
    ("in lakh word", "en", "ltr", "The flat costs ₹12 lakh in this part of Pune.", "1200000", False),
    ("ar digits", "ar", "rtl", "السعر هو ٣٥٠٠ دولار شهريا لهذه الخطة.", "3500", False),
    ("ar separators", "ar", "rtl", "السعر هو ١٬٢٣٤٫٥٠ دولار شهريا لهذه الخطة.", "1234.5", False),
    ("ar invented", "ar", "rtl", "السعر هو ٩٩٠٠ دولار شهريا لهذه الخطة.", "3500", True),
    ("ar percent", "ar", "rtl", "نسبة الموافقة على التأشيرة ٨٥٪ هذا العام.", "85", False),
    ("ar percent invented", "ar", "rtl", "نسبة الموافقة على التأشيرة ٩٥٪ هذا العام.", "85", True),
    ("fa digits", "fa", "rtl", "قیمت ۳۵۰۰ دلار در ماه برای این طرح است.", "3500", False),
    ("he invented", "he", "rtl", "המחיר הוא 9,900 ₪ לחודש עבור תוכנית זו.", "3500", True),
    ("hi digits", "hi", "ltr", "इस योजना की कीमत ३५०० रुपये प्रति माह है।", "3500", False),
    ("th digits", "th", "ltr", "ราคาของแผนนี้คือ ๓๕๐๐ บาทต่อเดือน", "3500", False),
    ("ja fullwidth", "ja", "ltr", "このプランの料金は月額３５００円です。", "3500", False),
    ("ja fullwidth percent", "ja", "ltr", "ビザの承認率は８５％です。", "85", False),
    ("ja fullwidth percent invented", "ja", "ltr", "ビザの承認率は９５％です。", "85", True),
    ("ja man", "ja", "ltr", "このプランの料金は月額3万円です。", "30000", False),
    ("zh man invented", "zh", "ltr", "这个套餐的价格是每月5万元。", "30000", True),
    ("zh oku", "zh", "ltr", "该公司去年的收入为2億元人民币。", "200000000", False),
    ("ko man", "ko", "ltr", "이 요금제의 가격은 월 3만원입니다.", "30000", False),
    ("ru 1 500 руб", "ru", "ltr", "Стоимость оформления составляет 1 500 руб. за месяц.", "1500", False),
    ("ru млн", "ru", "ltr", "Квартира стоит 12,5 млн руб. в этом районе.", "12500000", False),
    ("ru млн in data as is", "ru", "ltr", "Квартира стоит 12,5 млн руб. в этом районе.", "12.5", False),
    ("ru млн invented", "ru", "ltr", "Квартира стоит 19 млн руб. в этом районе.", "12500000", True),
    ("es invented", "es", "ltr", "El precio es de 9.900 € al mes para este plan.", "3500", True),
    ("en million", "en", "ltr", "The fund raised $2.5 million last year.", "2500000", False),
]

# (lang, alt, ожидаемые коды)
ALTS = [
    ("ru", "фото квартиры в Москве у метро", []),
    ("ru", "image", ["img-alt-filler"]),
    ("ru", "Фото", ["img-alt-filler"]),
    ("ar", "صورة", ["img-alt-filler"]),
    ("ja", "画像1", ["img-alt-filler"]),
    ("ko", "이미지", ["img-alt-filler"]),
    ("he", "תמונה", ["img-alt-filler"]),
    ("de", "Bild 3", ["img-alt-filler"]),
    ("en", "IMG_2034.jpg", ["img-alt-filler"]),
    ("en", "DSC00123", ["img-alt-filler"]),
    ("en", "photo-1.webp", ["img-alt-filler"]),
    ("en", "Apartment in Berlin near the station", []),
    ("en", "2024 Toyota Camry hybrid front view", []),
    ("en", "iPhone 15 Pro 256GB", []),
    ("de", "Wohnung in Berlin am Bahnhof", []),
    ("zh", "北京地铁站附近的公寓", []),
    ("hi", "मुंबई में मेट्रो स्टेशन के पास अपार्टमेंट", []),
    ("ru", "Apartment in Moscow near the metro station", ["img-alt-language"]),
    ("ar", "Apartment in Dubai near the metro station", ["img-alt-language"]),
    ("ja", "Apartment in Tokyo near the station", ["img-alt-language"]),
    ("el", "Apartment in Athens near the metro station", ["img-alt-language"]),
]


class TestNumbersEverywhere(unittest.TestCase):
    def findings(self, lang, direction, text, value):
        root = tempfile.mkdtemp(prefix="indexgap-lang-")
        self.addCleanup(shutil.rmtree, root, True)
        site = os.path.join(root, "site")
        write(os.path.join(site, "a", "index.html"),
              f'<html lang="{lang}" dir="{direction}"><head><title>page title long enough</title>'
              f'<meta name="keyword" content="k"></head><body><h1>h</h1><p>{text}</p></body></html>')
        dataset = os.path.join(root, "data.csv")
        with open(dataset, "w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(["keyword", "slug", "price"])
            writer.writerow(["k", "a", value])
        out = os.path.join(root, "r.json")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            cli.main(["check", site, "--site", "https://e.com", "--dataset", dataset, "--out", out])
        with open(out, encoding="utf-8") as fh:
            return [i for i in json.load(fh)["issues"] if i["code"] == "unsupported-number"]

    def test_every_case(self):
        for name, lang, direction, text, value, invented in NUMBERS:
            with self.subTest(name):
                found = self.findings(lang, direction, text, value)
                self.assertEqual(bool(found), invented, f"{name}: {found}")

    def test_the_finding_shows_the_number_as_written(self):
        """«5万元», а не «50000 万元», которое читается как пятьсот миллионов."""
        found = self.findings("zh", "ltr", "这个套餐的价格是每月5万元。", "30000")
        self.assertIn("5万元", found[0]["message"])
        self.assertNotIn("50000", found[0]["message"])


class TestNumberParts(unittest.TestCase):
    def test_grouping_styles(self):
        cases = {"12,34,567": "1234567", "1'234.50": "1234.5", "1,234.50": "1234.5",
                 "1.234,50": "1234.5", "1,5": "1.5", "1,500": "1500",
                 "١٬٢٣٤٫٥٠": "1234.5", "٣٥٠٠": "3500", "３５００": "3500"}
        for raw, expected in cases.items():
            with self.subTest(raw):
                self.assertEqual(content._norm_number(raw), expected)

    def test_scale_words_need_a_word_boundary(self):
        """`mil` в «mile» и `млн` внутри слова — не множитель."""
        self.assertEqual(content._scale_at("5 miles", 1), (1, 0))
        self.assertEqual(content._scale_at("5 mil euros", 1)[0], 1000)
        self.assertEqual(content._scale_at("3万円", 1)[0], 10**4)

    def test_data_with_a_scale_word_supports_both_forms(self):
        numbers = content._row_numbers({"price": "3万円"})
        self.assertTrue({"3", "30000"} <= numbers, numbers)


class TestImagesEverywhere(unittest.TestCase):
    def page(self, lang, body):
        root = tempfile.mkdtemp(prefix="indexgap-alt-")
        self.addCleanup(shutil.rmtree, root, True)
        write(os.path.join(root, "a", "index.html"),
              f'<html lang="{lang}"><body><main><p>текст</p>{body}</main></body></html>')
        pages, _ = core.load_pages(root, "https://e.com")
        return pages[0]

    def test_every_alt(self):
        for lang, alt, expected in ALTS:
            with self.subTest(f"{lang}: {alt}"):
                page = self.page(lang, f'<img src=a.jpg alt="{alt}"><img src=b.jpg alt="{alt}">')
                self.assertEqual(sorted({i[2] for i in aeo.check_alt_text(page)}), expected)

    def test_an_empty_alt_is_decoration_not_a_missing_alt(self):
        page = self.page("en", '<img src=a.jpg alt=""><img src=b.jpg>')
        self.assertEqual((page.blocks["img_no_alt"], page.blocks["img_empty_alt"]), (1, 1))
        codes = [i[2] for i in aeo.check_extractable(page)]
        self.assertEqual(codes.count("img-no-alt"), 1)

    def test_every_image_marked_decorative_is_suspicious(self):
        page = self.page("en", "".join(f'<img src={i}.jpg alt="">' for i in range(4)))
        messages = [i[3] for i in aeo.check_extractable(page) if i[2] == "img-no-alt"]
        self.assertEqual(len(messages), 1)
        self.assertIn('alt=""', messages[0])

    def test_markdown_alts_are_read(self):
        root = tempfile.mkdtemp(prefix="indexgap-md-")
        self.addCleanup(shutil.rmtree, root, True)
        write(os.path.join(root, "a.md"), "---\ntitle: T\nlang: ru\n---\n\nТекст.\n\n"
              "![IMG_2034.jpg](a.jpg)\n\n![](b.png)\n")
        pages, _ = core.load_pages(root, "https://e.com")
        self.assertEqual(pages[0].alts, [("IMG_2034.jpg", "a.jpg")])
        self.assertEqual(pages[0].blocks["img_empty_alt"], 1)
        self.assertEqual([i[2] for i in aeo.check_alt_text(pages[0])], ["img-alt-filler"])


# ============================================================================
# test_review_content.py
#
# Проверка чисел и машинной читаемости: находки ревью десяти агентов.
#
# Проверка выдуманных чисел — то, ради чего пакет не пишет текст сам. Она
# ошибалась в обе стороны. Цена `1,299.99 USD`, дословно стоящая в данных,
# резалась пополам и объявлялась выдумкой «299.99 USD». Диапазон `3-5 days`
# из той же строки не давал ни одного числа. А цена `$95` при `$60` в данных
# не замечалась вовсе: валюту искали только после числа.
# ============================================================================


SITE_REVIEWCONTENT = "https://example.com"


class PageReviewContent:
    def __init__(self, text, url=SITE_REVIEWCONTENT + "/a/"):
        self.url, self.text, self.meta, self.path = url, text, {}, "a.html"


def findings(text, row, units=("USD", "EUR", "AED", "days", "руб")):
    page = PageReviewContent(text)
    issues = content.check_facts([page], {page.url: row}, [row], fact_units=list(units))
    return {code: message for _, _, code, message in issues}


class TestNumbersAreReadWhole(unittest.TestCase):
    def test_grouped_number_with_decimals_matches_row(self):
        for value in ("1,299.99 USD", "1,250,000 AED", "1.299,99 EUR", "12 500 руб"):
            found = findings(f"The package costs {value} in total.", {"k": "a", "price": value})
            self.assertNotIn("unsupported-number", found, (value, found))

    def test_a_wrong_grouped_number_is_still_reported_whole(self):
        found = findings("The package costs 1,399.99 USD.", {"k": "a", "price": "1,299.99 USD"})
        self.assertIn("1399.99", found.get("unsupported-number", ""), found)

    def test_range_in_row_supports_both_ends(self):
        for text in ("Processing takes 3-5 days.", "Processing takes 3–5 days.",
                     "Processing takes 3 to 5 days."):
            found = findings(text, {"k": "a", "processing": "3-5 days"})
            self.assertNotIn("unsupported-number", found, (text, found))

    def test_a_date_in_the_row_does_not_support_other_facts(self):
        # 1.27: the day of a date is not a number of days.
        found = findings("Open for 15 days.", {"k": "a", "opens": "2026-03-15"})
        self.assertIn("unsupported-number", found, found)

    def test_sku_still_does_not_pardon_a_fake_number(self):
        found = findings("Lasts 90 days.", {"k": "a", "sku": "A-90-15"})
        self.assertIn("unsupported-number", found, found)


class TestPrefixCurrency(unittest.TestCase):
    def test_prefix_currency_invention_is_reported(self):
        for text in ("The application fee is $95.", "It costs €1,950 today.",
                     "The fee is USD 95.", "Rent is $1,900 per month."):
            found = findings(text, {"k": "a", "fee": "$60"}, units=())
            self.assertIn("unsupported-number", found, (text, found))

    def test_prefix_currency_from_the_row_is_supported(self):
        for text, fee in (("The application fee is $60.", "$60"),
                          ("Rent is $1,900 per month.", "$1,900"),
                          ("The fee is USD 60.", "60 USD")):
            found = findings(text, {"k": "a", "fee": fee}, units=())
            self.assertNotIn("unsupported-number", found, (text, found))

    def test_a_bare_year_is_still_not_a_fact(self):
        found = findings("Updated in 2026 for travellers.", {"k": "a", "fee": "$60"}, units=())
        self.assertEqual(found, {})


class TestAiCrawlerLevel(unittest.TestCase):
    """Важность находки — свойство бота, а не языка, на котором её печатают."""

    ROBOTS = {"found": True, "sitemaps": ["x"], "rules": {
        "*": {"disallow": [], "allow": ["/"]},
        "oai-searchbot": {"disallow": ["/"], "allow": []},
        "gptbot": {"disallow": ["/"], "allow": []}}}

    def levels(self):
        return sorted((i[0], i[3].split()[0].rstrip(":")) for i in aeo.check_robots(self.ROBOTS)
                      if i[2] == "ai-crawler-blocked")

    def test_ai_crawler_level_same_in_en_and_ru(self):
        from indexgap import i18n
        russian = self.levels()
        i18n.set_lang("en")
        try:
            english = self.levels()
        finally:
            i18n.set_lang("ru")
        self.assertEqual([lvl for lvl, _ in russian], [lvl for lvl, _ in english])
        self.assertIn("critical", [lvl for lvl, _ in english])
        self.assertIn("info", [lvl for lvl, _ in english])


class TestEventsProfileAndDates(unittest.TestCase):
    """Дата публикации — не дата события."""

    def page(self, **kw):
        import json
        from datetime import date
        page = PageReviewContent("текст")
        page.meta = kw.get("meta", {})
        page.jsonld = [json.dumps(j) for j in kw.get("jsonld", [])]
        page.raw = kw.get("raw", "")
        page.robots, page.canonical = "", ""
        from indexgap import freshness
        return freshness.page_dates(page)

    def test_time_tag_on_non_event_not_stale(self):
        raw = 'Last reviewed <time datetime="2026-03-02">2 March</time>'
        self.assertEqual(self.page(raw=raw), {})
        self.assertEqual(self.page(raw=raw, jsonld=[
            {"@type": "NewsArticle", "datePublished": "2026-03-02"}]), {})

    def test_time_tag_on_an_event_still_counts(self):
        found = self.page(raw='<time datetime="2026-03-02">', jsonld=[
            {"@type": "MusicEvent", "name": "Концерт"}])
        self.assertEqual(sorted(found), ["time"])

    def test_recurring_event_not_stale(self):
        from datetime import date
        found = self.page(jsonld=[{"@type": "Event", "startDate": "2026-01-05",
                                   "eventSchedule": {"@type": "Schedule", "repeatFrequency": "P1W",
                                                     "endDate": "2027-12-27"}}])
        self.assertEqual(max(found.values()), date(2027, 12, 27))
        open_ended = self.page(jsonld=[{"@type": "Event", "startDate": "2026-01-05",
                                        "eventSchedule": {"@type": "Schedule",
                                                          "repeatFrequency": "P1W"}}])
        self.assertEqual(open_ended, {})

    def test_a_blog_with_publish_dates_is_not_an_events_site(self):
        import os, shutil, tempfile
        from indexgap import install
        root = tempfile.mkdtemp(prefix="indexgap-blog-")
        self.addCleanup(shutil.rmtree, root, True)
        os.makedirs(os.path.join(root, "content", "posts"))
        for i in range(6):
            with open(os.path.join(root, "content", "posts", f"p{i}.md"), "w", encoding="utf-8") as fh:
                fh.write(f"---\ntitle: Пост {i}\ndate: 2026-0{i + 1}-10\n---\n\n" + "слово " * 200)
        profile, _ = install.detect_profile(root, "content", "")
        self.assertNotEqual(profile, "events")

    def test_event_fields_still_select_the_events_profile(self):
        import os, shutil, tempfile
        from indexgap import install
        root = tempfile.mkdtemp(prefix="indexgap-ev-")
        self.addCleanup(shutil.rmtree, root, True)
        os.makedirs(os.path.join(root, "content"))
        for i in range(6):
            with open(os.path.join(root, "content", f"e{i}.md"), "w", encoding="utf-8") as fh:
                fh.write(f"---\ntitle: Концерт {i}\nstart_date: 2026-0{i + 1}-10\n---\n\n" + "слово " * 200)
        self.assertEqual(install.detect_profile(root, "content", "")[0], "events")


class Loaded(unittest.TestCase):
    def load(self, html, name="index.html"):
        import os, shutil, tempfile
        from indexgap import core
        root = tempfile.mkdtemp(prefix="indexgap-content-")
        self.addCleanup(shutil.rmtree, root, True)
        with open(os.path.join(root, name), "w", encoding="utf-8") as fh:
            fh.write(html)
        return core.load_pages(root, SITE_REVIEWCONTENT)[0][0]


SCRIPTS = '<script src="/ga.js"></script><script src="/gtm.js"></script><script src="/app.js"></script>'


class TestShell(Loaded):
    def shell(self, html):
        from indexgap import checks
        return checks.is_shell(self.load(html))

    def test_short_static_page_without_p_is_not_shell(self):
        """Страница контактов: адрес и список, тридцать слов, ни одного <p>,
        три скрипта аналитики. Текст в исходнике есть — это не оболочка."""
        self.assertFalse(self.shell(
            f"<html><head><title>Contact us</title>{SCRIPTS}</head><body><h1>Contact</h1>"
            "<address>Example GmbH, Hauptstrasse 12, 10115 Berlin, Germany</address>"
            "<ul><li>Phone: 030 123 456 78</li><li>Email: hello at example dot com</li>"
            "<li>Open Monday to Friday from nine to five</li></ul>"
            "<div>We answer every message within one working day</div></body></html>"))

    def test_vite_single_script_shell_detected(self):
        self.assertTrue(self.shell(
            '<!doctype html><html><head><title>App</title></head><body><div id="root"></div>'
            '<script type="module" src="/assets/index-abc123.js"></script></body></html>'))

    def test_cjk_page_not_shell(self):
        self.assertFalse(self.shell(
            f"<html><head><title>签证</title>{SCRIPTS}</head><body><main><p>"
            + "泰国签证申请需要护照照片和填写完整的表格" * 12 + "</p></main></body></html>"))

    def test_an_empty_page_without_scripts_is_not_a_shell(self):
        self.assertFalse(self.shell("<html><head><title>Empty</title></head><body></body></html>"))


class TestFaqMarkup(Loaded):
    def faq(self, visible, in_markup, outside_article=False):
        import json
        block = json.dumps({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": in_markup,
             "acceptedAnswer": {"@type": "Answer", "text": "About 1,450."}}]})
        body = f"<section><h2>{visible}</h2><p>About 1,450.</p></section>"
        main = (f"<article><h1>Rent</h1><p>{'word ' * 60}</p></article>{body}" if outside_article
                else f"<main><h1>Rent</h1><p>{'word ' * 60}</p>{body}</main>")
        page = self.load(f'<html><head><title>Rent guide</title><script type="application/ld+json">'
                         f"{block}</script></head><body>{main}</body></html>")
        return [i[2] for i in aeo.check_jsonld(page)]

    def test_faq_visible_despite_typographic_quotes(self):
        for visible, markup in (("What’s the average rent in Berlin?", "What's the average rent in Berlin?"),
                                ("What is “cold rent” – and why?", 'What is "cold rent" - and why?'),
                                ("What  is the deposit?", "What is the deposit?"),
                                ("Rent &amp; deposit: what to expect?", "Rent &amp; deposit: what to expect?")):
            self.assertEqual(self.faq(visible, markup), [], (visible, markup))

    def test_faq_section_outside_article_is_still_visible(self):
        self.assertEqual(self.faq("What is the deposit?", "What is the deposit?",
                                  outside_article=True), [])

    def test_an_invisible_question_is_still_reported(self):
        self.assertEqual(self.faq("What is the deposit?", "How do I get a visa?"),
                         ["jsonld-faq-invisible"])


class TestRowMatching(unittest.TestCase):
    def test_row_claimed_by_slug_not_fuzzy_matched_to_hub(self):
        """Строка «austin villa» принадлежит странице `/austin-villa/`. Хаб
        `/austin/` и статья блога с теми же словами в заголовке — другие
        страницы, и сверять их числа с этой строкой нельзя."""
        rows = [{"keyword": "austin villa", "price": "500000 AED"}]

        def page(path, title):
            p = PageReviewContent("text", url=SITE_REVIEWCONTENT + path)
            p.title, p.headings, p.path = title, [], path.strip("/") + "/index.html"
            return p
        pages = [page("/austin-villa/", "Austin villa for sale"),
                 page("/austin/", "Austin: villa and apartment listings"),
                 page("/blog/why-austin-villa-prices-rose/", "Why Austin villa prices rose")]
        matched = content.match_rows(pages, rows, "keyword", "")["matched"]
        self.assertEqual(sorted(matched), [SITE_REVIEWCONTENT + "/austin-villa/"])


class TestPreamble(unittest.TestCase):
    def codes(self, first):
        page = PageReviewContent("text")
        page.paragraphs = [first + " and then the paragraph goes on long enough to count."]
        return [i[2] for i in aeo.check_answer(page)]

    def test_english_wind_ups_are_caught(self):
        for first in ("Let’s dive into renting in Berlin", "In today’s market rents are high",
                      "Welcome to our guide to renting", "In this guide we explain renting"):
            self.assertEqual(self.codes(first), ["answer-preamble"], first)

    def test_a_real_opening_is_left_alone(self):
        for first in ("In this post-pandemic market a one-bedroom flat costs about 1,450",
                      "Прежде чем подавать документы, проверьте срок действия паспорта",
                      "In 2026, a one-bedroom flat in Berlin costs about 1,450 a month"):
            self.assertEqual(self.codes(first), [], first)


class TestRobotsAll(unittest.TestCase):
    def codes(self, rules):
        return [(i[0], i[2]) for i in aeo.check_robots(
            {"found": True, "sitemaps": ["x"], "rules": rules}) if i[2] == "robots-blocks-all"]

    def test_a_site_open_to_google_is_not_closed_to_everyone(self):
        found = self.codes({"*": {"disallow": ["/"], "allow": []},
                            "googlebot": {"disallow": [], "allow": ["/"]}})
        self.assertEqual([level for level, _ in found], ["warning"])

    def test_allow_of_the_home_page_only_does_not_open_the_site(self):
        self.assertEqual(self.codes({"*": {"disallow": ["/"], "allow": ["/$"]}}),
                         [("critical", "robots-blocks-all")])


class TestProvenance(Loaded):
    def test_a_publisher_is_an_organisation(self):
        import json
        block = json.dumps({"@type": "WebPage", "dateModified": "2026-09-01",
                            "publisher": {"@type": "Organization", "name": "Example"}})
        page = self.load('<html><head><title>T</title><script type="application/ld+json">'
                         f"{block}</script></head><body><main><p>text</p></main></body></html>")
        self.assertEqual(aeo.check_provenance(page), [])


if __name__ == "__main__":
    unittest.main()
