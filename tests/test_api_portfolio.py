# -*- coding: utf-8 -*-
"""
3.1, `indexgap.api.portfolio`: несколько проектов за один прогон без
командной строки. Возвращает то же, что `portfolio` пишет в JSON; сводный
отчёт — только по `out=`; ошибка входа — `IndexgapError`.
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
from helpers import api_data, build_site, quiet, read_json, run_split, write  # noqa: E402

from indexgap import api  # noqa: E402


class PortfolioApi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="indexgap-api-portfolio-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        build_site(os.path.join(self.tmp, "a"), "old")
        build_site(os.path.join(self.tmp, "b"), "new")

    def portfolio(self, projects):
        path = os.path.join(self.tmp, "portfolio.json")
        write(path, json.dumps({"projects": projects}))
        return path

    def test_matches_the_cli_json(self):
        path = self.portfolio([
            {"name": "alpha", "root": "a", "site": "https://alpha.example"},
            {"name": "beta", "root": "b", "site": "https://beta.example", "profile": "catalog"},
            {"name": "gamma", "root": "missing", "site": "https://gamma.example"}])
        out = os.path.join(self.tmp, "cli.html")
        code, printed, _ = run_split("portfolio", path, "--out", out)
        got = quiet(self, api.portfolio, path)
        self.assertEqual(got["exit_code"], code)
        self.assertEqual(api_data(got), read_json(os.path.join(self.tmp, "cli.json")))
        self.assertTrue(printed.startswith(got["output"]))
        self.assertEqual([p["name"] for p in got["projects"]], ["alpha", "beta", "gamma"])
        self.assertTrue(got["projects"][2]["error"])

    def test_strict_out_and_reports(self):
        path = self.portfolio([{"name": "alpha", "root": "a", "site": "https://alpha.example"}])
        out = os.path.join(self.tmp, "sum.html")
        got = quiet(self, api.portfolio, path, strict=True, out=out,
                    reports=os.path.join(self.tmp, "rep"))
        self.assertEqual(got["exit_code"], 1)
        self.assertTrue(os.path.isfile(out))
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "rep", "alpha.html")))
        self.assertEqual(read_json(os.path.join(self.tmp, "sum.json")), api_data(got))

    def test_nothing_checked_is_exit_code_two(self):
        path = self.portfolio([{"name": "z", "root": "nope", "site": "https://z.example"}])
        got = quiet(self, api.portfolio, path)
        self.assertEqual(got["exit_code"], 2)

    def test_input_errors_raise(self):
        with self.assertRaises(api.IndexgapError) as caught:
            quiet(self, api.portfolio, os.path.join(self.tmp, "none.json"))
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("none.json", caught.exception.output)

    def test_listed_as_library_callable(self):
        listed = {c["name"]: c for c in api.commands()}
        self.assertEqual(listed["portfolio"]["function"], "portfolio")


if __name__ == "__main__":
    unittest.main()
