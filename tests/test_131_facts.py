# -*- coding: utf-8 -*-
"""1.31: --facts — цены и проценты из ответов против сайта."""

import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401

from indexgap import aeo_facts, aeo_score, cli, prompts

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixture", "131")
BRAND = prompts.load_brand(os.path.join(FIX, "brand.json"))
PROMPTS = prompts.read_prompts(os.path.join(FIX, "prompts.csv"))
SITE = [("https://lumenly.example/pricing/", "Lumenly Solo costs $19 per month. Team costs $29 per month.")]


def scored(pid, text):
    raw = [{"engine": "chatgpt", "id": pid, "prompt": "", "sample": 1, "collected_via": "app_paste",
            "text": text, "urls": [], "domains": [], "source": "", "note": ""}]
    return aeo_score.score(raw, PROMPTS, BRAND)


def run(argv):
    out = io.StringIO()
    with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", out):
        code = cli.main(argv)
    return code, out.getvalue()


class TestFacts(unittest.TestCase):
    def test_wrong_price_with_the_competitor_source(self):
        result = scored("b01", "Lumenly costs $12 a month, says "
                               "https://keystone.example/compare/lumenly-alternatives.")
        checked = aeo_facts.check_facts(result, SITE, BRAND)
        wrong = checked["facts"]["wrong"]
        self.assertEqual(len(wrong), 1)
        self.assertEqual((wrong[0]["claim"], wrong[0]["site_value"], wrong[0]["site_page"]),
                         ("$12", "$19", "https://lumenly.example/pricing/"))
        self.assertEqual(wrong[0]["source_kind"], "competitor-comparison")
        self.assertEqual(wrong[0]["cited_url"], "https://keystone.example/compare/lumenly-alternatives")
        level, _, code, message = checked["issues"][0]
        self.assertEqual((level, code), ("critical", "ai-fact-wrong"))
        self.assertIn("страница сравнения у конкурента", message)

    def test_right_price_is_confirmed(self):
        checked = aeo_facts.check_facts(scored("b01", "Lumenly Team is $29 per month."), SITE, BRAND)
        self.assertEqual((checked["facts"]["confirmed"], checked["facts"]["wrong"]), (1, []))

    def test_competitor_prices_are_not_ours(self):
        result = scored("p03", "Keystone costs $12. Lumenly and Keystone cost $5 and $7.")
        self.assertEqual(aeo_facts.check_facts(result, SITE, BRAND)["facts"]["wrong"], [])

    def test_discovery_answer_needs_the_brand_in_the_sentence(self):
        result = scored("p01", "Plans start at $5. Lumenly starts at $9 per month.")
        wrong = aeo_facts.check_facts(result, SITE, BRAND)["facts"]["wrong"]
        self.assertEqual([w["claim"] for w in wrong], ["$9"])

    def test_claim_is_checked_against_the_page_it_is_about(self):
        pages = [("https://lumenly.example/berlin/", "Lumenly: rent in Berlin is $1,450."),
                 ("https://lumenly.example/munich/", "Lumenly: rent in Munich is $2,100."),
                 ("https://lumenly.example/hamburg/", "Lumenly: rent in Hamburg is $1,650."),
                 ("https://lumenly.example/", "Lumenly city guides.")]
        result = scored("b01", "Lumenly says rent in Berlin is $1,650 (https://x.example/a).")
        wrong = aeo_facts.check_facts(result, pages, BRAND)["facts"]["wrong"]
        self.assertEqual(wrong[0]["site_page"], "https://lumenly.example/berlin/")
        self.assertNotIn("( )", wrong[0]["sentence"])

    def test_nothing_to_check_against(self):
        checked = aeo_facts.check_facts(scored("b01", "Lumenly saves 30% of time."), SITE, BRAND)
        self.assertEqual(len(checked["facts"]["unverifiable"]), 1)
        self.assertEqual(checked["facts"]["wrong"], [])

    def test_cli_with_a_site_folder_and_a_dataset(self):
        folder = tempfile.mkdtemp(prefix="ig131-")
        try:
            out = os.path.join(folder, "cite.json")
            base = ["cite", "--import", os.path.join(FIX, "answers"), "--prompts",
                    os.path.join(FIX, "prompts.csv"), "--brand", os.path.join(FIX, "brand.json"),
                    "--out", out, "--facts", "--lang", "ru"]
            code, printed = run(base + ["--root", os.path.join(FIX, "site"), "--site",
                                        "https://lumenly.example"])
            self.assertEqual(code, 0, printed)
            data = json.load(open(out, encoding="utf-8"))
            self.assertEqual([w["claim"] for w in data["facts"]["wrong"]], ["$12"])
            self.assertIn("ai-fact-wrong", {f["code"] for f in data["findings"]})
            dataset = os.path.join(folder, "plans.csv")
            with open(dataset, "w", encoding="utf-8") as fh:
                fh.write("url,plan,price\n/pricing/,Solo,$19\n/pricing/,Team,$29\n")
            code, printed = run(base + ["--dataset", dataset])
            self.assertEqual(code, 0, printed)
            self.assertEqual(json.load(open(out, encoding="utf-8"))["facts"]["wrong"][0]["site_page"],
                             "/pricing/")
            code, printed = run(base)
            self.assertEqual(code, 2)
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def test_live_site_only_with_fetch(self):
        result = scored("b01", "Lumenly costs $12. https://lumenly.example/plans")
        calls = []

        def fake(url, timeout=20):
            calls.append(url)
            return {"status": 200, "html": "<p>Lumenly Solo is $19.</p>", "error": ""}
        pages, errors = aeo_facts.pages_from_live(result, "https://lumenly.example", fetch=fake)
        self.assertIn("https://lumenly.example/plans", calls)
        self.assertEqual(len(pages), 3)
        self.assertEqual(aeo_facts.check_facts(result, pages, BRAND)["facts"]["wrong"][0]["claim"], "$12")


if __name__ == "__main__":
    unittest.main()
