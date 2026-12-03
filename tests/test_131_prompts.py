# -*- coding: utf-8 -*-
"""1.31: набор вопросов (`indexgap prompts lint|pack`) и brand.json."""

import io
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401

from indexgap import cli, prompts
from indexgap.core import SourceError

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixture", "131")
HEADER = "id,prompt,words,type,persona,country,branded\n"


def write(text, name="prompts.csv"):
    folder = tempfile.mkdtemp(prefix="ig131-")
    path = os.path.join(folder, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def run(argv):
    out = io.StringIO()
    with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", out):
        code = cli.main(argv)
    return code, out.getvalue()


def codes(issues):
    return [(i[1], i[2]) for i in issues]


class TestBrand(unittest.TestCase):
    def test_brand_json_is_normalised(self):
        brand = prompts.load_brand(os.path.join(FIX, "brand.json"))
        self.assertEqual(brand["domain"], "lumenly.example")
        self.assertEqual(brand["competitors"]["Keystone"]["domain"], "keystone.example")
        self.assertEqual(brand["competitors"]["Gatehouse"], {"domain": "gatehouse.example", "aliases": []})
        self.assertIn("lamp", brand["not_confused_with"][0]["terms"])

    def test_a_plain_name_is_a_brand_too(self):
        self.assertEqual(prompts.load_brand("Lumenly")["brand"], "Lumenly")

    def test_a_broken_brand_file_is_explained(self):
        path = write('{"aliases": ["x"]}', "brand.json")
        with self.assertRaises(SourceError):
            prompts.load_brand(path)

    def test_cjk_names_match_without_word_boundaries(self):
        latin = prompts.name_pattern("Lumenly")
        self.assertTrue(latin.search("我推荐Lumenly和Keystone"))
        self.assertTrue(latin.search("LumenlyとKeystoneがおすすめです"))
        self.assertFalse(latin.search("Lumenlyx"))
        self.assertTrue(prompts.name_pattern("卢门利").search("我推荐卢门利软件"))
        self.assertTrue(prompts.name_pattern("루멘리").search("루멘리를 추천합니다"))


class TestLint(unittest.TestCase):
    def setUp(self):
        self.brand = prompts.load_brand(os.path.join(FIX, "brand.json"))

    def lint(self, rows, words=()):
        return prompts.lint(prompts.read_prompts(write(HEADER + rows)), self.brand, words)

    def test_brand_in_a_discovery_prompt_is_critical(self):
        issues = self.lint("p01,is lumenly good for agencies,buyer,best,,,0\n"
                           "b01,is Lumenly good,,,,,1\n")
        self.assertIn(("p01", "prompt-branded-in-discovery"), codes(issues))
        self.assertNotIn(("b01", "prompt-branded-in-discovery"), codes(issues))
        self.assertEqual([i[0] for i in issues if i[2] == "prompt-branded-in-discovery"], ["critical"])

    def test_alias_and_domain_count_as_the_brand(self):
        issues = self.lint("p01,is lumenly.example legit,buyer,best,,,0\n"
                           "p02,lumenly invoices pricing,buyer,price,,,0\n")
        self.assertEqual(len([i for i in issues if i[2] == "prompt-branded-in-discovery"]), 2)

    def test_category_word_in_a_buyer_prompt(self):
        issues = self.lint("p01,best invoicing apps for designers,buyer,best,,,0\n"
                           "p02,best invoicing apps for designers 2,category,best,,,0\n",
                           words=["app"])
        self.assertIn(("p01", "prompt-category-leak"), codes(issues))
        self.assertNotIn(("p02", "prompt-category-leak"), codes(issues))

    def test_too_few_buyer_prompts_and_too_few_prompts(self):
        rows = "".join(f"p{i:02},best invoicing tool number {i},category,best,,,0\n" for i in range(5))
        found = {i[2] for i in self.lint(rows)}
        self.assertIn("prompt-words-imbalance", found)
        self.assertIn("prompt-few", found)

    def test_a_balanced_set_of_twenty_is_quiet(self):
        rows = "".join(f"p{i:02},what helps team {i} with job {i * 7},"
                       f"{'buyer' if i % 2 else 'category'},how,,,0\n" for i in range(20))
        self.assertEqual(self.lint(rows), [])

    def test_near_duplicate_prompts(self):
        issues = self.lint("p01,alternatives to Keystone,buyer,alternatives,,,0\n"
                           "p02,Keystone alternatives?,buyer,alternatives,,,0\n")
        self.assertIn(("p02", "prompt-dup"), codes(issues))

    def test_hash_ignores_formatting_but_not_meaning(self):
        a = prompts.read_prompts(write(HEADER + "p01,Best tool,category,best,,,0\n"))
        b = prompts.read_prompts(write(HEADER.replace(",", ";")
                                       + "p01;best tool ;category;best;;;0\n"))
        c = prompts.read_prompts(write(HEADER + "p01,Best tool for me,category,best,,,0\n"))
        self.assertEqual(a["sha256"], b["sha256"])
        self.assertNotEqual(a["sha256"], c["sha256"])

    def test_bad_rows_are_reported(self):
        data = prompts.read_prompts(write(HEADER + "p01,x,words,kind,,,0\np01,y,buyer,best,,,0\n"))
        self.assertEqual(len(data["rows"]), 1)
        self.assertGreaterEqual(len(data["problems"]), 3)

    def test_missing_columns_are_an_error(self):
        with self.assertRaises(SourceError):
            prompts.read_prompts(write("question\nbest tool\n"))


class TestPack(unittest.TestCase):
    def test_pack_has_the_instructions_and_the_samples(self):
        data = prompts.read_prompts(os.path.join(FIX, "prompts.csv"))
        text = prompts.pack(data, ["chatgpt", "perplexity"])
        head = text[:1500]
        self.assertIn("временном чате", head)
        self.assertIn("«Копировать»", head)
        self.assertIn("answers/<engine>/<id>.md", head)
        self.assertIn("answers-s2/", head)
        self.assertIn("answers-s3/", head)
        # alternatives, vs, price, затем best
        self.assertIn("p03, p04, p05, p01", text)
        self.assertIn("только для сверки фактов", text)
        self.assertLess(text.index("p05"), text.index("b01"))

    def test_cli_pack_and_lint(self):
        out = write("", "paste-pack.md")
        code, printed = run(["prompts", "pack", os.path.join(FIX, "prompts.csv"), "--out", out,
                             "--lang", "ru"])
        self.assertEqual(code, 0)
        self.assertTrue(os.path.getsize(out) > 500)
        code, printed = run(["prompts", "lint", os.path.join(FIX, "prompts.csv"), "--brand",
                             os.path.join(FIX, "brand.json"), "--category-words", "tool",
                             "--lang", "ru"])
        self.assertEqual(code, 0)
        self.assertIn("prompt-few", printed)

    def test_strict_fails_on_a_branded_discovery_prompt(self):
        path = write(HEADER + "p01,lumenly review,buyer,best,,,0\n")
        code, printed = run(["prompts", "lint", path, "--brand", "Lumenly", "--strict", "--lang", "ru"])
        self.assertEqual(code, 1)
        self.assertIn("prompt-branded-in-discovery", printed)


if __name__ == "__main__":
    unittest.main()
