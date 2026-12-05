# -*- coding: utf-8 -*-
"""
1.33, `indexgap ctr-gap`: CTR ниже кривой самого сайта.

* Входы: экспорт Search Console (zip с Queries/Pages/Dates, русские заголовки
  с латинской «Kлики»), CSV в духе API (date,page,query,…), ответы Ahrefs API
  gsc-pages / gsc-keywords / gsc-ctr-by-position с полями из документации.
* Кривая — медиана CTR по корзинам 1, 2, 3, 4–5, 6–10 из своих данных; корзина,
  где мало строк, так и называется и находок не даёт.
* `ctr-below-curve` с порогом показов; недополученные клики — «модель».
* `aio-present` вместо неё, если выдача с AI Overview.
* `ctr_targets.csv` с текущими title и description из сборки.
* `--compare`: равные полные окна, обе даты в отчёте; неравные — отказ.
"""

import csv
import datetime
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода
from helpers import needs_repo_files, run
from indexgap import checks, ctr_gap, gsc, i18n, repair, report

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://lumenly.example"
CURVE = {1: 0.30, 2: 0.15, 3: 0.10, 4: 0.06, 5: 0.06}


def run_err(*argv):
    err = io.StringIO()
    with mock.patch.object(sys, "stderr", err):
        code, out = run(*argv)
    return code, out, err.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-133ctr-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.cwd = os.getcwd()
        os.chdir(self.dir)
        self.addCleanup(os.chdir, self.cwd)

    def path(self, name):
        return os.path.join(self.dir, name)

    def api_csv(self, days=40, start=datetime.date(2026, 10, 1), bad=3, after=None, gap=None):
        """30 пар запрос+страница по 20 показов в день; пара `bad` кликает слабо."""
        path = self.path("api.csv")
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["date", "page", "query", "clicks", "impressions", "ctr", "position"])
            for d in range(days):
                day = start + datetime.timedelta(days=d)
                if gap and day in gap:
                    continue
                for i in range(30):
                    pos = 1 + i % 10
                    ctr = CURVE.get(pos, 0.03)
                    if i == bad:
                        ctr = 0.0
                        if after and day >= after:
                            ctr = 0.10
                    w.writerow([day.isoformat(), f"{SITE}/p{i}/", f"lumenly query {i}",
                                round(20 * ctr), 20, f"{ctr * 100:.1f}%", pos])
        return path

    def build(self):
        site = self.path("public")
        for i in range(30):
            os.makedirs(os.path.join(site, f"p{i}"), exist_ok=True)
            with open(os.path.join(site, f"p{i}", "index.html"), "w", encoding="utf-8") as fh:
                fh.write(f"<!doctype html><html lang=en><head><title>Lumenly page {i}</title>"
                         f"<meta name=description content=\"About Lumenly topic {i}\">"
                         f"<link rel=canonical href=\"{SITE}/p{i}/\"></head><body>"
                         f"<h1>Lumenly page {i}</h1><p>{'Text about the topic. ' * 40}</p>"
                         "</body></html>")
        return site


class TestParse(Base):
    def test_api_style_csv(self):
        loaded = gsc.load([self.api_csv(days=2)])
        self.assertEqual(len(loaded["records"]), 60)
        r = loaded["records"][0]
        self.assertEqual(r["level"], gsc.PAIR)
        self.assertEqual(r["date"], datetime.date(2026, 10, 1))
        self.assertEqual(r["impressions"], 20)

    def test_russian_ui_export_with_latin_k(self):
        path = self.path("Запросы.csv")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("Популярные запросы,Kлики,Показы,CTR,Позиция\n"
                     "lumenly цены,12,400,\"3,00%\",\"4,2\"\n")
        rows = gsc.load([path])["records"]
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["level"], rows[0]["clicks"], rows[0]["position"]),
                         (gsc.QUERY, 12, 4.2))

    def test_gsc_zip_reads_queries_pages_and_dates_and_skips_countries(self):
        path = self.path("lumenly.example-Performance-on-Search-2026-11-30.zip")
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("Queries.csv", "Top queries,Clicks,Impressions,CTR,Position\n"
                                      "lumenly pricing,10,200,5%,3.1\n")
            z.writestr("Pages.csv", "Top pages,Clicks,Impressions,CTR,Position\n"
                                    f"{SITE}/pricing/,10,200,5%,3.1\n")
            z.writestr("Dates.csv", "Date,Clicks,Impressions,CTR,Position\n"
                                    "2026-11-01,10,200,5%,3.1\n")
            z.writestr("Countries.csv", "Country,Clicks,Impressions,CTR,Position\n"
                                        "Germany,10,200,5%,3.1\n")
        loaded = gsc.load([path])
        self.assertEqual(sorted(r["level"] for r in loaded["records"]),
                         [gsc.DATE, gsc.PAGE, gsc.QUERY])
        self.assertEqual(loaded["notes"], [])

    def test_ahrefs_api_json(self):
        pages = self.path("ahrefs-gsc-pages.json")
        with open(pages, "w") as fh:
            json.dump({"pages": [{"page": f"{SITE}/a/", "clicks": 5, "impressions": 300,
                                  "ctr": 1.7, "position": 4.1, "keywords_count": 9,
                                  "top_keyword": "lumenly a", "traffic_value": 0}]}, fh)
        keywords = self.path("ahrefs-gsc-keywords.json")
        with open(keywords, "w") as fh:
            json.dump({"keywords": [{"keyword": "lumenly a", "top_url": f"{SITE}/a/",
                                     "clicks": 5, "impressions": 300, "ctr": 1.7,
                                     "position": 4.1, "urls_count": 1}]}, fh)
        curve = self.path("ahrefs-ctr.json")
        with open(curve, "w") as fh:
            json.dump({"metrics": [{"position": 1, "average_ctr_percent": 28.5,
                                    "keyword_count": 40}]}, fh)
        loaded = gsc.load([pages, keywords, curve])
        levels = {r["level"]: r for r in loaded["records"]}
        self.assertEqual(levels[gsc.PAGE]["page"], f"{SITE}/a/")
        self.assertEqual(levels[gsc.PAGE]["query"], "")      # top_keyword — не разбивка
        self.assertEqual(levels[gsc.QUERY]["query"], "lumenly a")
        self.assertEqual(levels[gsc.QUERY]["page"], f"{SITE}/a/")
        self.assertEqual(loaded["curve_ref"][0]["ctr"], 0.285)

    def test_unknown_table_is_named_with_its_headers(self):
        path = self.path("odd.csv")
        with open(path, "w") as fh:
            fh.write("name,score\nfoo,1\n")
        self.assertIn("name, score", gsc.load([path])["notes"][0])

    def test_serp_file(self):
        path = self.path("serp.csv")
        with open(path, "w") as fh:
            fh.write("keyword,serp_features\nlumenly query 3,organic ai_overview\n"
                     "lumenly query 4,organic sitelink\n")
        serp = gsc.load([path])["serp"]
        self.assertTrue(serp["lumenly query 3"])
        self.assertFalse(serp["lumenly query 4"])


class TestCurve(Base):
    def test_buckets(self):
        self.assertEqual([ctr_gap.bucket_of(p) for p in (1.0, 1.4, 1.6, 3.4, 5.0, 10.4, 10.6)],
                         ["1", "1", "2", "3", "4–5", "6–10", ""])

    def test_median_and_too_few_rows(self):
        rows = [{"position": 1.0, "impressions": 100, "ctr": c, "aio": False}
                for c in (0.1, 0.2, 0.3)]
        shape = ctr_gap.curve(rows, min_rows=5)
        self.assertAlmostEqual(shape["1"]["median"], 0.2)
        self.assertFalse(shape["1"]["enough"])
        self.assertEqual(shape["2"]["rows"], 0)

    def test_noisy_and_aio_rows_stay_out_of_the_curve(self):
        rows = [{"position": 1.0, "impressions": 5, "ctr": 0.9, "aio": False},
                {"position": 1.0, "impressions": 50, "ctr": 0.9, "aio": True},
                {"position": 1.0, "impressions": 50, "ctr": 0.2, "aio": False}]
        self.assertEqual(ctr_gap.curve(rows)["1"]["rows"], 1)


class TestFindings(Base):
    def test_below_curve_with_model_loss(self):
        result = ctr_gap.analyse(gsc.load([self.api_csv(days=10)]))
        found = [i for i in result["issues"] if i[2] == "ctr-below-curve"]
        self.assertEqual([i[1] for i in found], [f"{SITE}/p3/"])
        self.assertIn("модель", found[0][3])
        target = result["targets"][0]
        # 20 показов × 6% округляются до 1 клика в день: медиана 5%;
        # 200 показов × (5% − 0) = 10
        self.assertEqual(target["lost_clicks_model"], 10)
        self.assertEqual(target["bucket"], "4–5")

    def test_threshold_is_configurable(self):
        loaded = gsc.load([self.api_csv(days=10)])
        self.assertEqual(ctr_gap.analyse(loaded, min_impressions=201)["issues"], [])

    def test_small_bucket_raises_nothing(self):
        loaded = gsc.load([self.api_csv(days=10, bad=0)])     # p0 — позиция 1, 3 строки
        self.assertEqual(ctr_gap.analyse(loaded)["issues"], [])
        code, out = run("ctr-gap", self.path("api.csv"), "--targets", "")
        self.assertIn("мало данных", out)

    def test_aio_replaces_the_snippet_finding(self):
        api = self.api_csv(days=10)
        serp = self.path("serp.csv")
        with open(serp, "w") as fh:
            fh.write("keyword,serp_features\nlumenly query 3,ai_overview_found organic\n")
        code, out = run("ctr-gap", api, "--serp", serp, "--targets", "t.csv")
        self.assertEqual(code, 0)
        self.assertIn("[aio-present]", out)
        self.assertNotIn("[ctr-below-curve]", out)
        with open(self.path("t.csv"), encoding="utf-8") as fh:
            self.assertEqual(list(csv.DictReader(fh))[0]["aio_present"], "yes")

    def test_targets_carry_title_and_description_from_the_build(self):
        site = self.build()
        code, out = run("ctr-gap", self.api_csv(days=10), "--dir", site, "--site", SITE,
                        "--out", "c.json")
        self.assertEqual(code, 0, out)
        with open(self.path("ctr_targets.csv"), encoding="utf-8") as fh:
            row = list(csv.DictReader(fh))[0]
        self.assertEqual(row["url"], f"{SITE}/p3/")
        self.assertEqual(row["query"], "lumenly query 3")
        self.assertEqual(row["title"], "Lumenly page 3")
        self.assertEqual(row["description"], "About Lumenly topic 3")
        with open(self.path("c.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["issues"][0]["code"], "ctr-below-curve")
        self.assertIn("model", data["lost_clicks_note"])

    def test_without_build_titles_are_empty_and_it_says_so(self):
        code, out = run("ctr-gap", self.api_csv(days=10))
        self.assertEqual(code, 0)
        self.assertIn("Сборка не передана", out)

    def test_never_suggests_click_manipulation(self):
        code, out = run("ctr-gap", self.api_csv(days=10), "--targets", "")
        lowered = out.lower()
        self.assertIn("накрутка кликов — спам", lowered)
        for word in ("купи", "сервис накрутки", "popunder"):
            self.assertNotIn(word, lowered)
        texts = " ".join(i18n.tr(repair.FIX[c]) for c in ("ctr-below-curve", "aio-present"))
        self.assertNotRegex(texts.lower(), r"накрут|бот|позици[яю] \d")


class TestCompare(Base):
    def test_equal_windows_both_dates_printed(self):
        api = self.api_csv(days=40, after=datetime.date(2026, 10, 20))
        code, out = run("ctr-gap", api, "--compare", "2026-10-20", "--targets", "")
        self.assertEqual(code, 0)
        self.assertIn("2026-10-06 … 2026-10-19", out)
        self.assertIn("2026-10-20 … 2026-11-02", out)
        self.assertIn("два окна по 14 дней", out)
        self.assertRegex(out, r"\+\d+\s+https://lumenly\.example/p3/")

    def test_window_flag(self):
        result = ctr_gap.compare(gsc.load([self.api_csv(days=40)])["records"],
                                 datetime.date(2026, 10, 20), window=7)
        self.assertEqual((result["before"]["start"], result["after"]["end"]),
                         ("2026-10-13", "2026-10-26"))
        self.assertEqual(result["before"]["impressions"], result["after"]["impressions"])

    def test_refuses_when_after_window_is_short(self):
        code, out, err = run_err("ctr-gap", self.api_csv(days=40), "--compare", "2026-11-01")
        self.assertEqual(code, 2)
        self.assertIn("равными и полными", err)
        self.assertIn("после: 9", err)

    def test_refuses_on_gap_inside_window(self):
        api = self.api_csv(days=40, gap={datetime.date(2026, 10, 10)})
        code, out, err = run_err("ctr-gap", api, "--compare", "2026-10-20")
        self.assertEqual(code, 2)
        self.assertIn("до: 13", err)

    def test_refuses_without_dates(self):
        path = self.path("q.csv")
        with open(path, "w") as fh:
            fh.write("Top queries,Clicks,Impressions,CTR,Position\nlumenly,1,100,1%,2\n")
        code, out, err = run_err("ctr-gap", path, "--compare", "2026-10-20")
        self.assertEqual(code, 2)
        self.assertIn("нет дат", err)

    def test_bad_date(self):
        code, out, err = run_err("ctr-gap", self.api_csv(days=3), "--compare", "20.10.2026")
        self.assertEqual(code, 2)


class TestRegistered(unittest.TestCase):
    def test_findings_are_registered(self):
        for code in ("ctr-below-curve", "aio-present"):
            self.assertIn(code, checks.CODE_WEIGHT)
            self.assertIn(code, report.CODE_HELP)
            self.assertIn(code, repair.FIX)

    @needs_repo_files("docs")
    def test_docs_exist(self):
        for rel in ("docs/checks/ctr-below-curve.html", "docs/checks/aio-present.html",
                    "docs/commands/ctr-gap.html"):
            self.assertTrue(os.path.exists(os.path.join(ROOT, rel)), rel)
        with open(os.path.join(ROOT, "docs/commands/ctr-gap.html"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("--compare", text)
        self.assertTrue(re.search(r"gsc-ctr-by-position", text))

    def test_english_output_has_no_russian(self):
        tmp = tempfile.mkdtemp(prefix="indexgap-133ctr-en-")
        self.addCleanup(shutil.rmtree, tmp, True)
        path = os.path.join(tmp, "api.csv")
        with open(path, "w") as fh:
            fh.write("date,page,query,clicks,impressions,ctr,position\n")
            for i in range(12):
                fh.write(f"2026-10-01,{SITE}/p{i}/,q {i},{0 if i == 0 else 10},200,1%,4\n")
        try:
            code, out = run("ctr-gap", path, "--targets", "", "--lang", "en")
        finally:
            i18n.set_lang("ru")
        self.assertEqual(code, 0)
        self.assertIn("[ctr-below-curve]", out)
        self.assertFalse(re.search(r"[А-Яа-яЁё]", out), out)


if __name__ == "__main__":
    unittest.main()
