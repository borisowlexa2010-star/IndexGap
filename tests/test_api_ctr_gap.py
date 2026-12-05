# -*- coding: utf-8 -*-
"""
3.1, `indexgap.api.ctr_gap`: CTR ниже кривой сайта без командной строки.

Возвращает то же, что `ctr-gap --out` пишет в JSON; `ctr_targets.csv` и JSON
пишутся только по `targets=` и `out=`; ошибка входа — `IndexgapError`.
"""

import csv
import datetime
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import language  # noqa: F401,E402  — закрепляет русский язык вывода
import nonetwork  # noqa: F401,E402  — запрещает тестам выход в сеть
from helpers import api_data, build_site, quiet, read_json, run_split  # noqa: E402

from indexgap import api  # noqa: E402

SITE = "https://lumenly.example"
CURVE = {1: 0.30, 2: 0.15, 3: 0.10, 4: 0.06, 5: 0.06}
SLUGS = ["", "pricing/", "features/", "blog/a/", "blog/b/"]


def gsc_csv(path, days=40, start=datetime.date(2026, 10, 1), bad=3):
    """30 пар запрос+страница по 20 показов в день; пара `bad` не кликает."""
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["date", "page", "query", "clicks", "impressions", "ctr", "position"])
        for d in range(days):
            day = start + datetime.timedelta(days=d)
            for i in range(30):
                pos = 1 + i % 10
                ctr = 0.0 if i == bad else CURVE.get(pos, 0.03)
                w.writerow([day.isoformat(), f"{SITE}/{SLUGS[i % 5]}", f"lumenly query {i}",
                            round(20 * ctr), 20, f"{ctr * 100:.1f}%", pos])
    return path


class CtrGapApi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="indexgap-api-ctr-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cwd = os.getcwd()
        os.chdir(self.tmp)
        self.addCleanup(os.chdir, self.cwd)
        self.exports = gsc_csv(os.path.join(self.tmp, "api.csv"))
        self.public = build_site(os.path.join(self.tmp, "public"))

    def test_matches_the_cli_json_and_targets(self):
        code, printed, _ = run_split("ctr-gap", self.exports, "--dir", self.public, "--site", SITE,
                                     "--out", "cli.json", "--targets", "cli.csv")
        got = quiet(self, api.ctr_gap, self.exports, dir=self.public, site=SITE,
                    out="api.json", targets="api.csv.out")
        self.assertEqual(got["exit_code"], code)
        self.assertEqual(api_data(got), read_json("cli.json"))
        self.assertEqual(read_json("api.json"), read_json("cli.json"))
        with open("cli.csv", encoding="utf-8") as a, open("api.csv.out", encoding="utf-8") as b:
            self.assertEqual(a.read(), b.read())
        self.assertTrue(printed.startswith(got["output"]))
        self.assertIn("ctr-below-curve", {i["code"] for i in got["issues"]})

    def test_no_files_without_out_and_targets(self):
        before = sorted(os.listdir(self.tmp))
        got = quiet(self, api.ctr_gap, [self.exports])
        self.assertEqual(sorted(os.listdir(self.tmp)), before)
        self.assertTrue(got["curve"])
        self.assertIsNone(got["demand_without_page"])

    def test_legacy_flags_agree_with_keywords(self):
        new = api.ctr_gap(self.exports, min_impressions=10, min_rows=2)
        old = api.ctr_gap(self.exports, args=["--min-impressions", "10", "--min-rows", "2"])
        self.assertEqual(api_data(new), api_data(old))
        self.assertEqual(new["min_impressions"], 10)

    def test_input_errors_raise(self):
        with self.assertRaises(api.IndexgapError) as caught:
            quiet(self, api.ctr_gap, self.exports, compare="not-a-date")
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("--compare", str(caught.exception))
        with self.assertRaises(api.IndexgapError):
            quiet(self, api.ctr_gap, self.exports, dir=os.path.join(self.tmp, "nope"), site=SITE)

    def test_listed_as_library_callable(self):
        listed = {c["name"]: c for c in api.commands()}
        self.assertEqual(listed["ctr-gap"]["function"], "ctr_gap")
        self.assertIn("ctr_gap", api.__all__)


if __name__ == "__main__":
    unittest.main()
