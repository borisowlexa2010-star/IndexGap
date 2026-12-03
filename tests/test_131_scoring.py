# -*- coding: utf-8 -*-
"""1.31: разбор ответов — названные бренды, рекомендации, находки, сравнение."""

import copy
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

from indexgap import aeo_score, cli, prompts
from indexgap.core import SourceError

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixture", "131")
BRAND = prompts.load_brand(os.path.join(FIX, "brand.json"))
PROMPTS = prompts.read_prompts(os.path.join(FIX, "prompts.csv"))


def answer(pid, text, engine="chatgpt", via="app_paste", sample=1, **extra):
    return dict({"engine": engine, "id": pid, "prompt": "", "sample": sample,
                 "collected_via": via, "text": text, "urls": [], "domains": [],
                 "source": "", "note": ""}, **extra)


def run(argv):
    out = io.StringIO()
    with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", out):
        code = cli.main(argv)
    return code, out.getvalue()


class TestNamed(unittest.TestCase):
    def score(self, text):
        return aeo_score.score([answer("p01", text)], PROMPTS, BRAND)["answers"][0]

    def test_first_mention_order_in_prose(self):
        row = self.score("Gatehouse is cheap. Keystone Billing and Lumenly are good too.")
        self.assertEqual(row["named"], ["Gatehouse", "Keystone", "Lumenly"])

    def test_urls_and_citation_labels_are_not_mentions(self):
        row = self.score("Use a spreadsheet (lumenly.example) or see https://keystone.example/x")
        self.assertEqual(row["named"], [])
        self.assertTrue(row["cited_own"])
        self.assertIn("keystone.example", row["cited_hosts"])
        self.assertTrue(row["searched"])

    def test_not_confused_with_sentence_is_skipped(self):
        row = self.score("Lumenly also sells a lamp. Keystone is fine.")
        self.assertEqual(row["named"], ["Keystone"])
        self.assertTrue(row["mentions_skipped"])

    def test_chinese_answer_with_a_chinese_alias(self):
        row = self.score("我推荐卢门利，其次是Keystone和Gatehouse。")
        self.assertEqual(row["named"], ["Lumenly", "Keystone", "Gatehouse"])

    def test_no_links_means_answered_from_memory(self):
        self.assertFalse(self.score("Keystone is popular.")["searched"])


class TestMetrics(unittest.TestCase):
    def setUp(self):
        self.raw = [
            answer("p01", "Lumenly and Keystone.", recommended=["lumenly", "Keystone"]),
            answer("p02", "Keystone https://lumenly.example/a", recommended=["Keystone"],
                   loss="cited-not-picked"),
            answer("p03", "Paperfox, Gatehouse.", recommended=["Paperfox", "Gatehouse"]),
            answer("p04", "It depends.", recommended=[]),
            answer("p05", "Paperfox", recommended=["Paperfox"], loss="bogus"),
            answer("b01", "Lumenly costs $12."),
            answer("p01", "Keystone.", via="api", engine="openai"),
        ]
        self.result = aeo_score.score(self.raw, PROMPTS, BRAND)

    def test_api_and_app_are_never_merged(self):
        summary = self.result["summary"]
        self.assertEqual(sorted(summary), ["api", "app_paste"])
        self.assertEqual(summary["app_paste"]["answers"], 5)       # b01 не считается
        self.assertEqual(summary["api"]["answers"], 1)

    def test_rates_carry_the_sample_size(self):
        app = self.result["summary"]["app_paste"]
        self.assertEqual(app["recommended"], [1, 5])
        self.assertEqual(app["first_place"], [1, 5])
        self.assertEqual(app["mention"], [1, 5])
        self.assertEqual(app["own_citation"], [1, 5])
        self.assertEqual(app["avg_position"], 1.0)
        self.assertEqual(app["share_of_voice"]["Keystone"], [2, 6])
        self.assertEqual(app["loss"], {"cited-not-picked": 1})
        self.assertEqual(self.result["bad_loss"], ["chatgpt/p05: bogus"])

    def test_gap_is_the_first_line(self):
        lines = aeo_score.report_lines(self.result)
        self.assertTrue(lines[0].startswith("Разрыв category/buyer [api]"))
        self.assertIn("1/2", lines[1])        # category: p01 рекомендует, p05 нет
        self.assertIn("0/3", lines[1])        # buyer: p02, p03, p04

    def test_split_by_engine_words_and_type(self):
        cells = self.result["summary"]["app_paste"]["cells"]
        self.assertIn({"engine": "chatgpt", "words": "buyer", "type": "vs", "answers": 1,
                       "filled": 1, "mention": [0, 1], "own_citation": [0, 1],
                       "recommended": [0, 1]}, cells)

    def test_findings(self):
        found = {(f["code"], f["url"]) for f in self.result["findings"]}
        self.assertIn(("untracked-competitor", "Paperfox"), found)
        self.assertIn(("up-for-grabs", "p04"), found)
        self.assertIn(("cited-not-named", "app_paste/chatgpt/p02#1"), found)
        dep = [f for f in self.result["findings"] if f["code"] == "own-page-dependence"]
        self.assertIn("0 из 1", dep[0]["message"])

    def test_loss_hint(self):
        rows = {r["id"]: r for r in self.result["answers"] if r["collected_via"] == "app_paste"}
        self.assertEqual(rows["p04"]["loss_hint"], "open-ground")
        self.assertEqual(rows["p02"]["loss_hint"], "cited-not-picked")
        self.assertEqual(rows["p03"]["loss_hint"], "not-in-running")
        self.assertIsNone(rows["p01"]["loss_hint"])


class TestRerunAndBaseline(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="ig131-")
        self.out = os.path.join(self.dir, "cite.json")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def cite(self, *extra):
        return run(["cite", "--import", os.path.join(FIX, "answers"), "--prompts",
                    os.path.join(FIX, "prompts.csv"), "--brand", os.path.join(FIX, "brand.json"),
                    "--out", self.out, "--lang", "ru", *extra])

    def test_hand_filled_lists_survive_a_rerun(self):
        code, out = self.cite()
        self.assertEqual(code, 0, out)
        self.assertTrue(out.lstrip().splitlines()[2].startswith("Разрыв category/buyer"))
        data = json.load(open(self.out, encoding="utf-8"))
        for row in data["answers"]:
            if row["engine"] == "chatgpt" and row["id"] == "p01":
                row["recommended"] = ["Keystone", "Lumenly"]
                row["loss"] = None
        json.dump(data, open(self.out, "w", encoding="utf-8"))
        self.cite()
        data = json.load(open(self.out, encoding="utf-8"))
        row = [r for r in data["answers"] if r["engine"] == "chatgpt" and r["id"] == "p01"][0]
        self.assertEqual(row["recommended"], ["Keystone", "Lumenly"])
        self.assertEqual(row["position"], 2)
        self.assertTrue(os.path.exists(os.path.join(self.dir, "cite.md")))

    def test_fisher_on_the_recommended_rate(self):
        result = aeo_score.score([answer(f"p0{i}", "x", recommended=[]) for i in range(1, 6)],
                                 PROMPTS, BRAND)
        later = copy.deepcopy(result)
        later["summary"]["app_paste"]["recommended"] = [5, 5]
        diff = aeo_score.compare(later, result)
        row = [r for r in diff["rows"] if r["metric"] == "recommended"][0]
        self.assertEqual((row["before"], row["after"]), ([0, 5], [5, 5]))
        self.assertTrue(row["notable"])
        self.assertLess(row["p"], 0.01)

    def test_different_prompt_sets_are_refused(self):
        result = aeo_score.score([answer("p01", "x")], PROMPTS, BRAND)
        other = copy.deepcopy(result)
        other["prompts"]["sha256"] = "0" * 64
        with self.assertRaises(SourceError):
            aeo_score.compare(result, other)

    def test_different_collection_is_refused(self):
        app = aeo_score.score([answer("p01", "x")], PROMPTS, BRAND)
        api = aeo_score.score([answer("p01", "x", via="api")], PROMPTS, BRAND)
        with self.assertRaises(SourceError) as caught:
            aeo_score.compare(api, app)
        self.assertIn("собраны по-разному", str(caught.exception))

    def test_cli_baseline_refusal_still_writes_the_data(self):
        old = os.path.join(self.dir, "old.json")
        result = aeo_score.score([answer("p01", "x", via="api")], PROMPTS, BRAND)
        json.dump(result, open(old, "w", encoding="utf-8"))
        code, out = self.cite("--baseline", old)
        self.assertEqual(code, 2)
        self.assertIn("не сравнимы", out)
        self.assertTrue(os.path.exists(self.out))

    def test_cli_against_compares_two_scorings(self):
        self.cite()
        code, out = run(["cite", "--baseline", self.out, "--against", self.out, "--lang", "ru"])
        self.assertEqual(code, 0, out)
        self.assertIn("в пределах шума", out)

    def test_cited_not_named_reads_the_first_sentence_with_fetch(self):
        pages = {"https://lumenly.example/blog/keystone-alternatives":
                 "<html><body><p>Ten alternatives to Keystone. We compared them.</p></body></html>"}

        def fake(url, timeout=20):
            return {"status": 200, "html": pages.get(url, ""), "error": ""}
        raw = [answer("p03", "Paperfox is best. https://lumenly.example/blog/keystone-alternatives")]
        result = aeo_score.score(raw, PROMPTS, BRAND)
        m = aeo_score.Matcher(BRAND)
        url = "https://lumenly.example/blog/keystone-alternatives"
        state = "named" if aeo_score.first_sentence_names(fake(url)["html"], m) else "not-named"
        issues = aeo_score.findings(result["answers"], m, {url: state})
        text = [i[3] for i in issues if i[2] == "cited-not-named"][0]
        self.assertIn("бренд не называет: начни", text)
        with mock.patch("indexgap.aeo_facts.fetch_page", side_effect=fake) as fetched:
            code, out = self.cite("--fetch")
        self.assertEqual(code, 0, out)
        self.assertTrue(fetched.called)


if __name__ == "__main__":
    unittest.main()
