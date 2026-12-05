# -*- coding: utf-8 -*-
"""
1.33: карта рынков.

* `indexgap/data/markets.json` — доли с источником и датой, таблица
  «поверхность → индекс»; упаковка data/*.json в колесо.
* `indexgap markets --countries RU,KZ` — какие поисковики и консоли нужны.
* `doctor` с `"markets"` в indexgap.json — блок «Не-Google слой» и находка
  `market-engine-missing`.
"""

import json
import os
import re
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401
from helpers import needs_repo_files, run
import helpers

from indexgap import checks, i18n, markets, refdata, repair, report, settings

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://lumenly.example"


def page(title):
    return helpers.page(title, 200)


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-133mk-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.addCleanup(i18n.set_lang, "ru")

    def path(self, *parts):
        return os.path.join(self.dir, *parts)

    def write(self, rel, text):
        target = self.path(rel)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(text)
        return target

    def project(self, markets_value):
        for name in ("a", "b", "c"):
            self.write(f"site/{name}/index.html", page(name))
        self.write("site/index.html", page("главная"))
        config = {"site": SITE, "pages": "site"}
        if markets_value is not None:
            config["markets"] = markets_value
        self.write("indexgap.json", json.dumps(config))
        self.write("gsc.csv", f"URL,Clicks,Impressions\n{SITE}/a/,1,10\n")
        self.write("yandex.csv", f"Адрес страницы,Показы,Переходы\n{SITE}/a/,5,1\n")

    def doctor(self, *extra):
        cwd = os.getcwd()
        os.chdir(self.dir)
        try:
            code, out = run("doctor", "--out", self.path("d.html"), *extra)
        finally:
            os.chdir(cwd)
        data = {}
        if os.path.exists(self.path("d.json")):
            with open(self.path("d.json"), encoding="utf-8") as fh:
                data = json.load(fh)
        return code, out, data


class TestData(unittest.TestCase):
    def test_every_data_file_names_its_source_and_date(self):
        for name in sorted(os.listdir(refdata.DATA_DIR)):
            if name.endswith(".json") and name in ("markets.json", "indexnow.json", "yandex.json"):
                data = refdata.load(name)
                self.assertTrue(data.get("source"), name)
                self.assertRegex(str(data.get("date")), r"^\d{4}-\d{2}", name)

    def test_shares_from_the_task(self):
        ru = markets.country("RU")
        self.assertEqual([(e["engine"], e["share"]) for e in ru["engines"]],
                         [("yandex", 69.58), ("google", 29.04), ("bing", 0.85),
                          ("mailru", 0.26)])
        self.assertEqual(ru["date"], "2026-11")
        kz = {e["engine"]: e["share"] for e in markets.country("KZ")["engines"]}
        self.assertEqual(kz, {"google": 70.42, "yandex": 27.7, "bing": 1.35})
        self.assertEqual(markets.country("BY")["date"], "2026-09")
        self.assertEqual(markets.country("TR")["date"], "2026-07")
        world = {e["engine"]: e["share"] for e in markets.country("WW")["engines"]}
        self.assertEqual(world["google"], 91.27)

    def test_a_range_counts_by_its_lower_bound(self):
        baidu = markets.country("CN")["engines"][0]
        self.assertEqual((baidu["engine"], baidu["share"]), ("baidu", 47.0))
        self.assertIn("47", baidu["label"])
        self.assertIn("51", baidu["label"])

    def test_bing_cluster_is_one_index(self):
        us = {i["index"]: i for i in markets.country("US")["indexes"]}
        self.assertAlmostEqual(us["bing"]["share"], 14.8)
        self.assertEqual(set(us["bing"]["engines"]), {"Bing", "Yahoo", "DuckDuckGo"})

    def test_surfaces_map_to_their_index(self):
        table = {}
        for group in markets.surfaces():
            for s in group["surfaces"]:
                table[s["surface"]] = (group["index"], s["partial"])
        for name in ("Bing", "Microsoft Copilot", "Yahoo", "DuckDuckGo", "Ecosia"):
            self.assertEqual(table[name], ("bing", False), name)
        self.assertEqual(table["ChatGPT"], ("bing", True))
        self.assertEqual(table["Claude"][0], "brave")
        self.assertEqual(table["Perplexity"][0], "perplexity")
        self.assertEqual(table["Алиса AI"][0], "yandex")
        for name in ("Gemini", "Google AI Overviews", "Google AI Mode"):
            self.assertEqual(table[name][0], "google")
        self.assertEqual(table["ERNIE"][0], "baidu")

    def test_alice_note_mentions_top_ten(self):
        notes = [s["note"] for g in markets.surfaces() for s in g["surfaces"]
                 if s["surface"] == "Алиса AI"]
        self.assertIn("десятк", notes[0])

    def test_parse_accepts_lists_strings_and_aliases(self):
        self.assertEqual(markets.parse("ru, kz,RU"), (["RU", "KZ"], []))
        self.assertEqual(markets.parse(["KZ", "world"]), (["KZ", "WW"], []))
        self.assertEqual(markets.parse(["RU", "XX"]), (["RU"], ["XX"]))
        self.assertEqual(markets.parse(None), ([], []))

    def test_parse_rejects_a_number(self):
        from indexgap.core import SourceError
        with self.assertRaises(SourceError):
            markets.parse(42)
        with self.assertRaises(SourceError):
            markets.parse(["RU", 7])

    def test_markets_is_a_known_config_key(self):
        self.assertIn("markets", settings.KNOWN_KEYS)
        self.assertEqual(settings.unknown_keys({"_user_keys": ["markets"]}), [])

    def test_data_ships_in_the_wheel(self):
        with open(os.path.join(ROOT, "pyproject.toml"), encoding="utf-8") as fh:
            self.assertIn('"data/*.json"', fh.read())
        with open(os.path.join(ROOT, "MANIFEST.in"), encoding="utf-8") as fh:
            self.assertIn("recursive-include indexgap/data *.json", fh.read())


class TestConsoles(unittest.TestCase):
    def test_required_consoles_for_ru_kz(self):
        rows = {r["index"]: r for r in markets.consoles(["RU", "KZ"])}
        self.assertTrue(rows["yandex"]["required"])
        self.assertTrue(rows["google"]["required"])
        self.assertFalse(rows["bing"]["required"])
        # У Mail.ru своей консоли нет — и подключать нечего.
        self.assertNotIn("mailru", rows)

    def test_us_needs_bing_through_its_cluster(self):
        rows = {r["index"]: r for r in markets.consoles(["US"])}
        self.assertTrue(rows["bing"]["required"])

    def test_layer_finding_for_kz_without_yandex(self):
        result = markets.layer(["KZ"], by_engine={"google": {}})
        self.assertEqual([i[2] for i in result["issues"]], ["market-engine-missing"])
        level, where, code, message = result["issues"][0]
        self.assertEqual(level, "warning")
        self.assertIn("KZ", message)
        self.assertIn("27,7", message)
        self.assertIn("--indexed yandex=", message)

    def test_no_finding_when_the_export_is_there(self):
        result = markets.layer(["KZ"], by_engine={"google": {}, "yandex": {}})
        self.assertEqual(result["issues"], [])
        yandex = [r for r in result["consoles"] if r["index"] == "yandex"][0]
        self.assertTrue(yandex["connected"])

    def test_engine_under_ten_percent_is_not_a_finding(self):
        # Bing в Казахстане — 1,35%: консоль по желанию, находки нет.
        result = markets.layer(["KZ"], by_engine={"google": {}, "yandex": {}})
        self.assertFalse(any("Bing" in i[3] for i in result["issues"]))

    def test_copilot_export_counts_as_bing_console(self):
        result = markets.layer(["US"], by_engine={"google": {}}, cited={"copilot": {}})
        self.assertEqual(result["issues"], [])

    def test_missing_google_is_also_a_finding(self):
        result = markets.layer(["KZ"], by_engine={"yandex": {}})
        self.assertEqual(len(result["issues"]), 1)
        self.assertIn("Google", result["issues"][0][3])

    def test_finding_is_registered(self):
        for code in ("market-engine-missing",):
            self.assertIn(code, checks.CODE_WEIGHT)
            self.assertIn(code, report.CODE_HELP)
            self.assertIn(code, repair.FIX)
            self.assertIn(code, repair.SITE_LEVEL)

    def test_finding_text_promises_nothing(self):
        result = markets.layer(["RU"], by_engine={})
        for issue in result["issues"]:
            self.assertNotRegex(issue[3].lower(), r"позици[яюи] вырас|гарант|трафик вырас")


class TestCommand(Base):
    def test_markets_prints_required_consoles(self):
        code, out = run("markets", "--countries", "RU,KZ")
        self.assertEqual(code, 0)
        self.assertIn("RU — Россия (2026-11)", out)
        self.assertIn("69,58%", out)
        self.assertIn("Обязательные консоли", out)
        required = out.split("Обязательные консоли")[1].split("По желанию")[0]
        self.assertIn("Яндекс Вебмастер", required)
        self.assertIn("Google Search Console", required)
        self.assertNotIn("Bing Webmaster Tools", required)
        self.assertIn("По желанию: Bing Webmaster Tools", out)
        self.assertIn("--indexed yandex=", out)
        self.assertIn("Алиса AI", out)
        self.assertIn("Wordstat", out)

    def test_markets_without_yandex_has_no_wordstat_note(self):
        code, out = run("markets", "--countries", "US")
        self.assertEqual(code, 0)
        self.assertNotIn("Wordstat", out)

    def test_markets_json(self):
        code, out = run("markets", "--countries", "KZ", "--json")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["markets"][0]["code"], "KZ")
        self.assertIn("wordstat", data)
        self.assertEqual(data["threshold"], 10)

    def test_markets_from_config(self):
        self.project(["KZ"])
        cwd = os.getcwd()
        os.chdir(self.dir)
        try:
            code, out = run("markets")
        finally:
            os.chdir(cwd)
        self.assertEqual(code, 0)
        self.assertIn("Рынки из", out)
        self.assertIn("KZ — Казахстан", out)

    def test_no_markets_lists_known_ones(self):
        cwd = os.getcwd()
        os.chdir(self.dir)
        try:
            code, out = run("markets")
        finally:
            os.chdir(cwd)
        self.assertEqual(code, 0)
        self.assertIn("Рынки не заданы", out)
        self.assertIn("KZ", out)

    def test_unknown_country_only_is_an_error(self):
        code, out = run("markets", "--countries", "XX")
        self.assertEqual(code, 2)
        self.assertIn("XX", out)

    def test_markets_in_english(self):
        code, out = run("markets", "--countries", "RU,KZ", "--lang", "en")
        self.assertEqual(code, 0)
        self.assertIn("Yandex Webmaster", out)
        self.assertIn("69.58%", out)
        self.assertNotRegex(out, r"[А-Яа-яЁё]")


class TestDoctor(Base):
    def test_kz_without_yandex_gets_the_finding_and_the_block(self):
        self.project(["KZ"])
        code, out, data = self.doctor("--indexed", "google=gsc.csv")
        self.assertEqual(code, 0)
        self.assertIn("Не-Google слой (рынки KZ)", out)
        self.assertRegex(out, r"! Яндекс Вебмастер\s+выгрузки нет — консоль обязательна")
        found = [i for i in data["issues"] if i["code"] == "market-engine-missing"]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["level"], "warning")
        self.assertEqual(data["markets"]["markets"], ["KZ"])
        consoles = {c["index"]: c for c in data["markets"]["consoles"]}
        self.assertFalse(consoles["yandex"]["connected"])
        self.assertNotIn("issues", data["markets"])

    def test_yandex_export_connects_the_console(self):
        self.project(["KZ"])
        code, out, data = self.doctor("--indexed", "google=gsc.csv",
                                      "--indexed", "yandex=yandex.csv")
        self.assertEqual(code, 0)
        self.assertRegex(out, r"Яндекс Вебмастер\s+выгрузка есть")
        self.assertFalse([i for i in data["issues"] if i["code"] == "market-engine-missing"])

    def test_no_markets_no_block(self):
        self.project(None)
        code, out, data = self.doctor("--indexed", "google=gsc.csv")
        self.assertEqual(code, 0)
        self.assertNotIn("Не-Google слой", out)
        self.assertNotIn("markets", data)

    def test_unknown_market_is_a_note(self):
        self.project(["KZ", "ATLANTIS"])
        code, out, data = self.doctor("--indexed", "google=gsc.csv")
        self.assertEqual(code, 0)
        self.assertTrue(any("ATLANTIS" in n for n in data["notes"]))

    def test_html_report_lists_the_finding(self):
        self.project(["RU"])
        self.doctor("--indexed", "google=gsc.csv")
        with open(self.path("d.html"), encoding="utf-8") as fh:
            self.assertIn("market-engine-missing", fh.read())


class TestDocs(unittest.TestCase):
    @needs_repo_files("docs")
    def test_pages_exist(self):
        for rel in ("docs/checks/market-engine-missing.html",
                    "docs/commands/markets.html"):
            self.assertTrue(os.path.exists(os.path.join(ROOT, rel)), rel)
        with open(os.path.join(ROOT, "docs/commands/markets.html"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("--countries", text)
        self.assertTrue(re.search(r"509", text))


if __name__ == "__main__":
    unittest.main()
