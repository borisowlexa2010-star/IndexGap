# -*- coding: utf-8 -*-
"""1.31: --targets — чужие страницы, которые цитируют ответы."""

import csv
import io
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401

from indexgap import aeo_facts, aeo_import, aeo_score, cli, prompts

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixture", "131")
BRAND = prompts.load_brand(os.path.join(FIX, "brand.json"))
PROMPTS = prompts.read_prompts(os.path.join(FIX, "prompts.csv"))
FILLER = " ".join(["word"] * 100)
PAGES = {
    "https://bestapps.example/invoicing": (200, f"<p>{FILLER} Keystone, Gatehouse and Lumenly.</p>"),
    "https://guides.example/late-payments": (200, f"<p>{FILLER} Keystone is great.</p>"),
    "https://guides.example/invoicing-basics": (403, ""),
    "https://bestapps.example/keystone-alternatives": (200, f"<p>{FILLER} Lumenly first.</p>"),
}


def fake(url, timeout=20):
    status, html = PAGES.get(url, (200, f"<p>{FILLER} Submit your tool. Lumenly.</p>"))
    return {"status": status, "html": html, "error": ""}


def result():
    raw = aeo_import.load(os.path.join(FIX, "answers"))["answers"]
    raw += aeo_import.load(os.path.join(FIX, "answers-s2"))["answers"]
    return aeo_score.score(raw, PROMPTS, BRAND)


class TestTargets(unittest.TestCase):
    def test_weights_without_own_or_competitor_pages(self):
        rows = aeo_facts.build_targets(result(), BRAND)
        by = {r["url"]: r for r in rows}
        self.assertEqual(by["https://bestapps.example/invoicing"]["weight"], 3)   # utm снят
        self.assertFalse([u for u in by if "lumenly.example" in u or "keystone.example" in u
                          or "gatehouse.example" in u])
        self.assertEqual({r["group"] for r in rows}, {"unchecked"})

    def test_groups_with_fetch(self):
        rows = aeo_facts.build_targets(result(), BRAND, fetch=fake)
        by = {r["url"]: r for r in rows}
        self.assertEqual(by["https://bestapps.example/invoicing"]["group"], "below-competitors")
        self.assertEqual(by["https://bestapps.example/invoicing"]["competitors_listed"],
                         "Keystone;Gatehouse")
        self.assertEqual(by["https://guides.example/late-payments"]["group"], "absent")
        self.assertEqual(by["https://guides.example/late-payments"]["we_listed"], "no")
        # 403 — не «нас там нет»
        self.assertEqual(by["https://guides.example/invoicing-basics"]["group"], "unreadable")
        self.assertEqual(by["https://guides.example/invoicing-basics"]["we_listed"], "?")

    def test_directory_and_js_shell(self):
        page = {"status": 200, "html": "<div id=root></div><script src=a.js></script>", "error": ""}
        rows = aeo_facts.build_targets(result(), BRAND, fetch=lambda url, timeout=20: page)
        self.assertEqual({r["group"] for r in rows}, {"unreadable"})
        rows = aeo_facts.build_targets(result(), BRAND, fetch=lambda url, timeout=20: {
            "status": 200, "html": f"<p>{FILLER} Add your product to the list.</p>", "error": ""})
        self.assertEqual({r["group"] for r in rows}, {"directory"})

    def test_cli_writes_the_csv_and_fetches_only_with_the_flag(self):
        folder = tempfile.mkdtemp(prefix="ig131-")
        try:
            path = os.path.join(folder, "targets.csv")
            argv = ["cite", "--import", os.path.join(FIX, "answers"), "--prompts",
                    os.path.join(FIX, "prompts.csv"), "--brand", os.path.join(FIX, "brand.json"),
                    "--out", os.path.join(folder, "cite.json"), "--targets", path, "--lang", "ru"]
            with mock.patch("indexgap.aeo_facts.fetch_page", side_effect=fake) as fetched:
                out = io.StringIO()
                with mock.patch.object(sys, "stdout", out):
                    self.assertEqual(cli.main(argv), 0)
                fetched.assert_not_called()
                with mock.patch.object(sys, "stdout", out):
                    self.assertEqual(cli.main(argv + ["--fetch"]), 0)
                self.assertTrue(fetched.called)
            rows = list(csv.DictReader(open(path, encoding="utf-8")))
            self.assertEqual(list(rows[0]), ["url", "host", "weight", "we_listed",
                                             "competitors_listed", "group", "source"])
            self.assertEqual(rows[0]["source"], "answers")     # 1.33: brave — отдельный source
            self.assertEqual(rows[0]["group"], "absent")
        finally:
            shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
