# -*- coding: utf-8 -*-
"""
3.1, `indexgap.api.prompts`: набор вопросов без командной строки.

lint возвращает находки — те же строки, что печатает команда; pack пишет ту
же памятку; ошибка входа — `IndexgapError`, неизвестное действие — `ValueError`.
"""

import os
import pathlib
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import language  # noqa: F401,E402  — закрепляет русский язык вывода
import nonetwork  # noqa: F401,E402  — запрещает тестам выход в сеть
from helpers import quiet, run_split  # noqa: E402

from indexgap import api  # noqa: E402

FIXTURE = pathlib.Path(__file__).resolve().parent / "fixture" / "131"
PROMPTS = str(FIXTURE / "prompts.csv")


class PromptsApi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="indexgap-api-prompts-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_lint_matches_the_cli_lines(self):
        code, printed, _ = run_split("prompts", "lint", PROMPTS, "--brand", FIXTURE / "brand.json")
        got = quiet(self, api.prompts, "lint", PROMPTS, brand=str(FIXTURE / "brand.json"))
        self.assertEqual(got["exit_code"], code)
        self.assertEqual(got["prompts"], got["discovery"] + got["branded"])
        self.assertIn(f"Вопросов: {got['prompts']}, без бренда {got['discovery']}", printed)
        self.assertTrue(got["issues"])
        for issue in got["issues"]:
            self.assertIn(f"{issue['code']:<28} {issue['url']}  {issue['message']}", printed)
        self.assertTrue(got["brand_checked"])

    def test_strict_and_category_words(self):
        got = api.prompts("lint", PROMPTS, brand="Lumenly",
                          category_words=["invoicing", "best"], strict=True)
        code, _, _ = run_split("prompts", "lint", PROMPTS, "--brand", "Lumenly",
                               "--category-words", "invoicing,best", "--strict")
        self.assertEqual(got["exit_code"], code)
        critical = any(i["level"] == "critical" for i in got["issues"])
        self.assertEqual(got["exit_code"], 1 if critical else 0)

    def test_pack_writes_the_same_file(self):
        cli_out = os.path.join(self.tmp, "cli.md")
        api_out = os.path.join(self.tmp, "api.md")
        run_split("prompts", "pack", PROMPTS, "--engines", "chatgpt,claude", "--out", cli_out)
        got = quiet(self, api.prompts, "pack", PROMPTS, engines=["chatgpt", "claude"],
                    out=api_out)
        self.assertEqual(got["out"], api_out)
        self.assertEqual(got["engines"], ["chatgpt", "claude"])
        with open(cli_out, encoding="utf-8") as a, open(api_out, encoding="utf-8") as b:
            self.assertEqual(a.read(), b.read())

    def test_errors(self):
        with self.assertRaises(api.IndexgapError) as caught:
            quiet(self, api.prompts, "lint", os.path.join(self.tmp, "nope.csv"))
        self.assertEqual(caught.exception.code, 2)
        with self.assertRaises(ValueError):
            api.prompts("explode", PROMPTS)

    def test_listed_as_library_callable(self):
        listed = {c["name"]: c for c in api.commands()}
        self.assertEqual(listed["prompts"]["function"], "prompts")


if __name__ == "__main__":
    unittest.main()
