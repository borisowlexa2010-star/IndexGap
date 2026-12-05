# -*- coding: utf-8 -*-
"""
3.1, `indexgap.api.status`: состояние проекта без командной строки.

У `status` нет JSON: функция возвращает то, из чего команда складывает свой
текст, — и текст строится из тех же чисел. Без сети, без записи файлов.
"""

import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import language  # noqa: F401,E402  — закрепляет русский язык вывода
import nonetwork  # noqa: F401,E402  — запрещает тестам выход в сеть
from helpers import build_site, quiet, run_split, write  # noqa: E402

from indexgap import api  # noqa: E402

SITE = "https://lumenly.example"


class StatusApi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="indexgap-api-status-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cwd = os.getcwd()
        os.chdir(self.tmp)
        self.addCleanup(os.chdir, self.cwd)

    def test_not_configured(self):
        got = quiet(self, api.status)
        self.assertIsNone(got["config"])
        self.assertEqual(got["exit_code"], 0)
        code, printed, _ = run_split("status")
        self.assertEqual(code, 0)
        self.assertIn("indexgap.json не найден", printed)

    def test_project_matches_the_cli_text(self):
        build_site("public")
        write(os.path.join(self.tmp, "public", "sitemap.xml"),
              '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
              f"<url><loc>{SITE}/</loc></url></urlset>")
        write(os.path.join(self.tmp, "gsc.csv"), "date,page,query,clicks,impressions\n")
        write(os.path.join(self.tmp, "indexgap.json"),
              json.dumps({"site": SITE, "pages": "public", "markets": ["US"]}))
        got = quiet(self, api.status)
        code, printed, _ = run_split("status")
        self.assertEqual(got["exit_code"], code)
        self.assertTrue(got["config"].endswith("indexgap.json"))
        self.assertEqual(got["site"], SITE)
        self.assertEqual(got["markets"], ["US"])
        self.assertEqual(got["exports"][0]["engine"], "google")
        check = got["check"]
        self.assertEqual(check["pages"], 5)
        self.assertIn(f"страниц {check['pages']}: критичных {check['critical']}, "
                      f"внимание {check['warning']}", printed)
        self.assertTrue(1 <= len(got["next"]) <= 3)
        for step in got["next"]:
            self.assertIn(f"{step['command']}", printed)
            self.assertIn(f"— {step['why']}", printed)
        self.assertIn("--indexed google=gsc.csv", got["next"][1]["command"])
        self.assertEqual(sorted(os.listdir(self.tmp)),
                         ["gsc.csv", "indexgap.json", "public"])

    def test_missing_pages_and_explicit_config(self):
        write(os.path.join(self.tmp, "conf", "indexgap.json"),
              json.dumps({"site": SITE, "pages": "nope"}))
        got = quiet(self, api.status, config=os.path.join("conf", "indexgap.json"))
        self.assertIsNone(got["check"])
        self.assertTrue(got["check_error"])
        legacy = quiet(self, api.status, args=["--config", os.path.join("conf", "indexgap.json")])
        self.assertEqual(legacy["check_error"], got["check_error"])

    def test_listed_as_library_callable(self):
        listed = {c["name"]: c for c in api.commands()}
        self.assertEqual(listed["status"]["function"], "status")


if __name__ == "__main__":
    unittest.main()
