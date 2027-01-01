# -*- coding: utf-8 -*-
"""
3.7, `indexgap google-ai`: отчёт Search Console по генеративному ИИ.

Формат выгрузки — по справке Google: таблицы страниц, стран, устройств и дат
с кликами, показами и CTR, без запросов и позиции; «~» и «-» в файле — нули;
предел 1000 строк. Ответ API — пример из блога Google (scope generativeAi).
"""

import csv
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import language  # noqa: F401,E402  — закрепляет русский язык вывода
import nonetwork  # noqa: F401,E402  — запрещает тестам выход в сеть
from helpers import run, run_split  # noqa: E402

from indexgap import google_ai  # noqa: E402

SITE = "https://lumenly.example"


def table(rows):
    return "\n".join(",".join(str(c) for c in row) for row in rows) + "\n"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="indexgap-google-ai-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        cwd = os.getcwd()
        os.chdir(self.tmp)
        self.addCleanup(os.chdir, cwd)

    def write(self, name, text):
        with open(name, "w", encoding="utf-8") as fh:
            fh.write(text)
        return os.path.join(self.tmp, name)

    def report(self, pages, days=(("2026-12-01", 5, 900), ("2026-12-02", 7, 800)),
               name="ai.zip", header=("Top pages", "Clicks", "Impressions", "CTR")):
        with zipfile.ZipFile(name, "w") as z:
            z.writestr("Pages.csv", table([header] + [(SITE + u, c, i, "1%") for u, c, i in pages]))
            z.writestr("Countries.csv", "Country,Clicks,Impressions,CTR\nFrance,1,10,10%\n")
            z.writestr("Devices.csv", "Device,Clicks,Impressions,CTR\nMobile,1,10,10%\n")
            z.writestr("Dates.csv", table([("Date", "Clicks", "Impressions", "CTR")]
                                          + [(d, c, i, "1%") for d, c, i in days]))
        return os.path.join(self.tmp, name)

    def performance(self, pages, name="gsc.zip", first="2026-12-01"):
        with zipfile.ZipFile(name, "w") as z:
            z.writestr("Queries.csv", "Top queries,Clicks,Impressions,CTR,Position\nlamp,1,9,1%,3\n")
            z.writestr("Pages.csv", table(
                [("Top pages", "Clicks", "Impressions", "CTR", "Position")]
                + [(SITE + u, c, i, "1%", 4.2) for u, c, i in pages]))
            z.writestr("Dates.csv", table([("Date", "Clicks", "Impressions", "CTR", "Position"),
                                           (first, 1, 50, "2%", 5), ("2026-12-02", 1, 50, "2%", 5)]))
        return os.path.join(self.tmp, name)


class Report(Base):
    AI = [("/a/", 12, 1000), ("/b/", 0, 400), ("/c/", 0, 20)]

    def test_shown_no_clicks_and_not_shown(self):
        got = google_ai.run([self.report(self.AI)],
                            [self.performance([("/a/", 50, 5000), ("/guide/x/", 30, 3000),
                                               ("/guide/y/", 1, 7)])])
        self.assertEqual(got["pages_shown"], 3)
        # Итог — по дням, а не сумма страниц: так его показывает Search Console.
        self.assertEqual((got["clicks"], got["impressions"]), (12, 1700))
        self.assertEqual(got["period"], ["2026-12-01", "2026-12-02"])
        self.assertEqual([r["url"] for r in got["no_clicks"]], [SITE + "/b/"])
        self.assertEqual([r["url"] for r in got["not_shown"]], [SITE + "/guide/x/"])
        self.assertEqual(got["shown"][0]["search_impressions"], 5000)
        self.assertTrue(any("ещё 1 страниц" in n for n in got["notes"]), got["notes"])
        self.assertEqual({s["section"]: s["not_shown"] for s in got["sections"]}["/guide/"], 1)

    def test_a_masked_zero_is_still_a_shown_page(self):
        """«~» в отчёте становится нулём: страница в отчёте есть, значит показана."""
        got = google_ai.run([self.report([("/a/", 0, 0), ("/b/", 1, 300)])],
                            [self.performance([("/a/", 5, 900), ("/b/", 5, 900)])])
        self.assertEqual(got["not_shown"], [])

    def test_indexed_list(self):
        listed = self.write("indexed.csv", f"URL\n{SITE}/a/\n{SITE}/new/\n")
        got = google_ai.run([self.report(self.AI)], indexed=["google=" + listed])
        self.assertEqual([r["url"] for r in got["not_shown"]], [SITE + "/new/"])
        self.assertTrue(got["not_shown"][0]["indexed"])

    def test_without_a_base_nothing_is_called_missing(self):
        got = google_ai.run([self.report(self.AI)])
        self.assertIsNone(got["not_shown"])
        self.assertIn("--search-performance", "\n".join(google_ai.render(got)))

    def test_localized_headers(self):
        path = self.report(self.AI, header=("Страницы", "Клики", "Показы", "CTR"))
        self.assertEqual(google_ai.run([path])["pages_shown"], 3)

    def test_api_response(self):
        path = self.write("api.json", json.dumps({
            "rows": [{"keys": [SITE + "/guide"], "clicks": 420, "impressions": 12500,
                      "ctr": 0.0336}], "responseAggregationType": "byPage"}))
        got = google_ai.run([path])
        self.assertEqual((got["clicks"], got["impressions"], got["ctr"]), (420, 12500, 0.0336))

    def test_api_response_by_page_and_country_is_summed(self):
        path = self.write("api.json", json.dumps({"rows": [
            {"keys": [SITE + "/guide", "fra"], "clicks": 1, "impressions": 100},
            {"keys": [SITE + "/guide", "deu"], "clicks": 2, "impressions": 200}]}))
        got = google_ai.run([path])
        self.assertEqual([(r["url"], r["ai_impressions"]) for r in got["shown"]],
                         [(SITE + "/guide", 300)])

    def test_the_row_limit_is_not_proof_of_absence(self):
        full = [(f"/p{i}/", 1, 200) for i in range(google_ai.ROW_LIMIT)]
        got = google_ai.run([self.report(full)], [self.performance([("/x/", 5, 900)])])
        self.assertTrue(got["truncated"])
        text = "\n".join(google_ai.render(got))
        self.assertIn("обрезана", text)
        self.assertNotIn("не показываются в ответах ИИ:", text)
        google_ai.write_csv(got, "out.csv")
        with open("out.csv", encoding="utf-8") as fh:
            states = {r["url"]: r["state"] for r in csv.DictReader(fh)}
        self.assertEqual(states[SITE + "/x/"], "not_in_export")

    def test_sections_exported_apart_are_one_report(self):
        got = google_ai.run([self.report([("/a/", 1, 200)], name="1.zip"),
                             self.report([("/b/", 1, 300)], name="2.zip")])
        self.assertEqual(got["pages_shown"], 2)

    def test_different_periods_are_said_aloud(self):
        got = google_ai.run([self.report(self.AI)],
                            [self.performance([("/a/", 1, 900)], first="2026-11-01")])
        self.assertTrue(any("периоды" in n for n in got["notes"]))

    def test_without_clicks(self):
        path = self.write("p.csv", f"Top pages,Impressions\n{SITE}/a/,500\n")
        got = google_ai.run([path])
        self.assertIsNone(got["no_clicks"])
        self.assertIsNone(got["clicks"])
        self.assertTrue(any("1 декабря 2026" in n for n in got["notes"]))

    def test_an_empty_report_names_the_control(self):
        got = google_ai.run([self.report([], days=[("2026-12-01", 0, 0)])])
        self.assertIn(google_ai.CONTROL_URL, "\n".join(google_ai.render(got)))


class Command(Base):
    def test_console_json_and_csv(self):
        ai = self.report([("/a/", 12, 1000), ("/b/", 0, 400)])
        perf = self.performance([("/a/", 50, 5000), ("/c/", 30, 3000)])
        for _ in range(2):              # свою таблицу можно обновить
            code, out = run("google-ai", ai, "--search-performance", perf,
                            "--out", "r.json", "--out", "r.csv")
            self.assertEqual(code, 0, out)
        self.assertIn(SITE + "/c/", out)
        with open("r.json", encoding="utf-8") as fh:
            self.assertEqual(len(json.load(fh)["google_ai"]["not_shown"]), 1)
        with open("r.csv", encoding="utf-8") as fh:
            self.assertEqual([r["state"] for r in csv.DictReader(fh)],
                             ["shown", "no_clicks", "not_shown"])

    def test_the_ordinary_report_is_refused(self):
        code, _, err = run_split("google-ai", self.performance([("/a/", 1, 900)]))
        self.assertNotEqual(code, 0)
        self.assertIn("--search-performance", err)

    def test_a_foreign_file_is_not_overwritten(self):
        self.write("r.csv", "my,notes\n")
        code, _, err = run_split("google-ai", self.report([("/a/", 1, 200)]), "--out", "r.csv")
        self.assertNotEqual(code, 0)
        with open("r.csv", encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "my,notes\n")

    def test_a_file_of_something_else(self):
        code, _, err = run_split("google-ai", self.write("x.csv", "a,b\n1,2\n"))
        self.assertNotEqual(code, 0)
        self.assertIn("a, b", err)

    def test_english_output_has_no_russian(self):
        code, out = run("google-ai", self.report([("/a/", 0, 1000)]), "--search-performance",
                        self.performance([("/c/", 30, 3000), ("/d/", 1, 3)], first="2026-11-01"),
                        "--lang", "en")
        self.assertEqual(code, 0, out)
        self.assertNotRegex(out, "[а-яё]")


if __name__ == "__main__":
    unittest.main()
