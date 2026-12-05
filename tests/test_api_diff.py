# -*- coding: utf-8 -*-
"""
3.1, `indexgap.api.diff`: две сборки до деплоя без командной строки.

Функция зовёт `indexgap.commands.diff.run` напрямую: ничего не печатает,
возвращает то же, что `diff` пишет в JSON рядом с отчётом, а ошибка входа —
`IndexgapError` с кодом 2.
"""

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

SITE = "https://lumenly.example"


class DiffApi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="indexgap-api-diff-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.old = build_site(os.path.join(self.tmp, "old"), "old")
        self.new = build_site(os.path.join(self.tmp, "new"), "new")
        write(os.path.join(self.new, "_redirects"), "/blog/b/ /blog/c/ 301\n")

    def cli_json(self, *extra):
        out = os.path.join(self.tmp, "cli.json")
        code, printed, _ = run_split("diff", self.old, self.new, "--site", SITE,
                                     "--out", out, *extra)
        return code, printed, read_json(out)

    def test_matches_the_cli_json(self):
        code, printed, on_disk = self.cli_json()
        got = quiet(self, api.diff, self.old, self.new, site=SITE)
        self.assertEqual(api_data(got), on_disk)
        self.assertEqual(got["exit_code"], code)
        # Строки хода работы — начало того, что печатает командная строка.
        self.assertTrue(printed.startswith(got["output"]), printed[:300])
        self.assertIn("Было — ", got["output"])
        self.assertTrue(got["summary"]["critical"])
        self.assertIn("removed", got)

    def test_strict_and_no_checks(self):
        code, _, on_disk = self.cli_json("--strict", "--no-checks")
        got = api.diff(self.old, self.new, site=SITE, strict=True, no_checks=True)
        self.assertEqual(api_data(got), on_disk)
        self.assertEqual(got["exit_code"], code)
        self.assertEqual(got["exit_code"], 1)
        self.assertIsNone(got["findings"])

    def test_legacy_flags_agree_with_keywords(self):
        new = api.diff(self.old, self.new, site=SITE, no_checks=True)
        old = api.diff(self.old, self.new, args=["--site", SITE, "--no-checks"])
        self.assertEqual(api_data(new), api_data(old))

    def test_files_only_on_request(self):
        before = set(os.listdir(self.tmp))
        got = api.diff(self.old, self.new, site=SITE)
        self.assertEqual(set(os.listdir(self.tmp)), before)
        out = os.path.join(self.tmp, "r.html")
        again = api.diff(self.old, self.new, site=SITE, out=out)
        self.assertTrue(os.path.isfile(out))
        self.assertEqual(read_json(os.path.join(self.tmp, "r.json")), api_data(again))
        self.assertEqual(api_data(got), api_data(again))

    def test_input_errors_raise(self):
        with self.assertRaises(api.IndexgapError) as caught:
            quiet(self, api.diff, self.old, self.old, site=SITE)
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("один и тот же каталог", caught.exception.output)
        with self.assertRaises(api.IndexgapError):
            quiet(self, api.diff, self.old, os.path.join(self.tmp, "nope"), site=SITE)

    def test_listed_as_library_callable(self):
        listed = {c["name"]: c for c in api.commands()}
        self.assertEqual(listed["diff"]["function"], "diff")
        self.assertIn("diff", api.__all__)
        self.assertTrue(api.diff.__doc__)


if __name__ == "__main__":
    unittest.main()
