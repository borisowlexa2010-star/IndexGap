# -*- coding: utf-8 -*-
"""
3.1, `indexgap.api.cite`: замер цитируемости без командной строки.

Без `send=True` ничего не отправляется; разбор готовых ответов
(`import_answers`) возвращает то же, что команда пишет в JSON; нет ключа —
`exit_code` 2 и текст в `output`; ошибка входа — `IndexgapError`.
"""

import os
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import language  # noqa: F401,E402  — закрепляет русский язык вывода
import nonetwork  # noqa: F401,E402  — запрещает тестам выход в сеть
from helpers import api_data, quiet, read_json, run_split  # noqa: E402

from indexgap import api  # noqa: E402
from indexgap import cite as cite_mod  # noqa: E402

FIXTURE = pathlib.Path(__file__).resolve().parent / "fixture" / "131"


class CiteApi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="indexgap-api-cite-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cwd = os.getcwd()
        os.chdir(self.tmp)
        self.addCleanup(os.chdir, self.cwd)

    def scored(self, answers, out, **extra):
        return quiet(self, api.cite, import_answers=str(FIXTURE / answers),
                     prompts=str(FIXTURE / "prompts.csv"), brand=str(FIXTURE / "brand.json"),
                     out=out, **extra)

    def test_import_matches_the_cli_json(self):
        code, printed, _ = run_split("cite", "--import-answers", FIXTURE / "answers",
                                     "--prompts", FIXTURE / "prompts.csv",
                                     "--brand", FIXTURE / "brand.json", "--out", "cli.json")
        got = self.scored("answers", "api.json")
        self.assertEqual(got["exit_code"], code)
        self.assertEqual(api_data(got), read_json("cli.json"))
        self.assertEqual(read_json("api.json"), read_json("cli.json"))
        self.assertTrue(os.path.isfile("api.md"))
        # Вывод командной строки целиком — в output (пути отчёта свои).
        self.assertEqual(got["output"].replace("api.", "cli."), printed)

    def test_against_compares_two_scored_runs(self):
        self.scored("answers", "old.json")
        self.scored("answers-s2", "new.json")
        code, printed, _ = run_split("cite", "--against", "new.json", "--baseline", "old.json")
        got = quiet(self, api.cite, against="new.json", baseline="old.json")
        self.assertEqual(got["exit_code"], code)
        self.assertEqual(got["output"], printed)
        self.assertIn("rows", got)

    def test_dry_run_sends_nothing(self):
        with mock.patch.object(cite_mod, "available", return_value=["claude"]), \
                mock.patch.object(cite_mod, "_post", side_effect=AssertionError("сеть")):
            got = quiet(self, api.cite, domain="lumenly.example",
                        prompt=["best invoicing software", "invoice reminders"], runs=2)
        self.assertEqual(got["exit_code"], 0)
        self.assertFalse(got["send"])
        self.assertEqual(got["calls"], 4)
        self.assertEqual(got["providers"], ["claude"])
        self.assertIn("пробный прогон", got["output"])
        self.assertEqual(os.listdir(self.tmp), [])

    def test_missing_key_is_exit_code_two_not_a_print(self):
        with mock.patch.object(cite_mod, "available", return_value=[]):
            got = quiet(self, api.cite, domain="lumenly.example", prompt="x")
        self.assertEqual(got["exit_code"], 2)
        self.assertIn("Ни одного ключа", got["output"])

    def test_input_errors_raise(self):
        with self.assertRaises(api.IndexgapError) as caught:
            quiet(self, api.cite, runs=0)
        self.assertEqual(caught.exception.code, 2)
        with self.assertRaises(api.IndexgapError):
            quiet(self, api.cite, domain="lumenly.example")
        with self.assertRaises(api.IndexgapError):
            quiet(self, api.cite, import_answers=str(FIXTURE / "answers"), brand="x")
        with self.assertRaises(TypeError):
            api.cite(no_such_flag=True)

    def test_legacy_flags_agree_with_keywords(self):
        new = self.scored("answers", "a.json")
        old = quiet(self, api.cite, args=[
            "--import-answers", str(FIXTURE / "answers"), "--prompts", str(FIXTURE / "prompts.csv"),
            "--brand", str(FIXTURE / "brand.json"), "--out", "b.json"])
        self.assertEqual(api_data(new), api_data(old))

    def test_listed_as_library_callable(self):
        listed = {c["name"]: c for c in api.commands()}
        self.assertEqual(listed["cite"]["function"], "cite")


if __name__ == "__main__":
    unittest.main()
