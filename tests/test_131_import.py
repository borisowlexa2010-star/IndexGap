# -*- coding: utf-8 -*-
"""1.31: --import — ответы из папки, open-geo v1, canonry v1 и своего --send."""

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

from indexgap import aeo_import, aeo_score, cite, cli, prompts
from indexgap.core import SourceError

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixture", "131")
BRAND = prompts.load_brand(os.path.join(FIX, "brand.json"))
PROMPTS = prompts.read_prompts(os.path.join(FIX, "prompts.csv"))


def run(argv, env=None):
    out = io.StringIO()
    with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", out), \
            mock.patch.dict(os.environ, env or {}):
        code = cli.main(argv)
    return code, out.getvalue()


class TestFormats(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="ig131-")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_markdown_folder(self):
        loaded = aeo_import.load(os.path.join(FIX, "answers"))
        self.assertEqual(loaded["format"], "markdown")
        self.assertEqual({a["collected_via"] for a in loaded["answers"]}, {"app_paste"})
        self.assertEqual({a["engine"] for a in loaded["answers"]}, {"chatgpt", "perplexity"})
        again = aeo_import.load(os.path.join(FIX, "answers-s2"))
        self.assertEqual(again["answers"][0]["sample"], 2)

    def test_front_matter_sets_the_collection_method(self):
        os.makedirs(os.path.join(self.dir, "claude"))
        with open(os.path.join(self.dir, "claude", "p01.md"), "w", encoding="utf-8") as fh:
            fh.write("---\ncollected_via: browser\nnote: clean profile\n---\nKeystone.\n")
        got = aeo_import.load(self.dir)["answers"][0]
        self.assertEqual((got["collected_via"], got["note"], got["text"]),
                         ("browser", "clean profile", "Keystone.\n"))

    def test_windows_line_endings_are_normalised(self):
        os.makedirs(os.path.join(self.dir, "claude"))
        with open(os.path.join(self.dir, "claude", "p01.md"), "wb") as fh:
            fh.write(b"---\r\ncollected_via: browser\r\n---\r\nKeystone.\r\n")
        got = aeo_import.load(self.dir)["answers"][0]
        self.assertEqual((got["collected_via"], got["text"]), ("browser", "Keystone.\n"))

    def test_open_geo_artifact(self):
        loaded = aeo_import.load(os.path.join(FIX, "open-geo-run.json"))
        self.assertEqual(loaded["format"], "open-geo")
        self.assertEqual(len(loaded["answers"]), 2)          # без AI-блока — не ответ
        result = aeo_score.score(loaded["answers"], PROMPTS, BRAND)
        rows = {r["id"]: r for r in result["answers"]}
        self.assertEqual(set(rows), {"p01", "p03"})        # привязка по тексту вопроса
        self.assertEqual(rows["p01"]["collected_via"], "browser")
        self.assertEqual(rows["p01"]["engine"], "aioverview")
        self.assertTrue(rows["p01"]["cited_own"])
        self.assertEqual(rows["p03"]["named"], ["Lumenly", "Gatehouse", "Keystone"])
        self.assertIn("cited-not-named", {f["code"] for f in result["findings"]})

    def test_canonry_export(self):
        loaded = aeo_import.load(os.path.join(FIX, "canonry-export.json"))
        self.assertEqual(loaded["format"], "canonry")
        self.assertEqual(len(loaded["answers"]), 2)          # пустой failed-снимок пропущен
        by = {a["engine"]: a for a in loaded["answers"]}
        self.assertEqual(by["openai"]["collected_via"], "api")
        self.assertEqual(by["chatgpt"]["collected_via"], "browser")
        result = aeo_score.score(loaded["answers"], PROMPTS, BRAND)
        self.assertEqual(result["collected_via"], ["api", "browser"])
        self.assertEqual(sorted(result["summary"]), ["api", "browser"])

    def test_unknown_json_is_explained(self):
        path = os.path.join(self.dir, "x.json")
        json.dump({"schemaVersion": "other/v9"}, open(path, "w"))
        with self.assertRaises(SourceError):
            aeo_import.load(path)
        json.dump({"results": [], "domain": "x"}, open(path, "w"))
        with self.assertRaises(SourceError) as caught:
            aeo_import.load(path)
        self.assertIn("до 1.31", str(caught.exception))

    def test_cli_needs_prompts_and_brand(self):
        code, out = run(["cite", "--import", os.path.join(FIX, "answers"), "--lang", "ru"])
        self.assertEqual(code, 2)
        self.assertIn("prompts.csv", out)

    def test_api_send_records_collected_via_and_is_importable(self):
        reply = {"output": [{"content": [{"text": "Lumenly and Keystone.", "annotations": [
            {"type": "url_citation", "url": "https://lumenly.example/pricing"}]}]}]}
        out = os.path.join(self.dir, "api.json")
        with mock.patch.object(cite, "_post", return_value=reply), \
                mock.patch.object(cite.time, "sleep"):
            code, printed = run(["cite", "--domain", "lumenly.example", "--prompts",
                                 os.path.join(FIX, "prompts.csv"), "--provider", "openai",
                                 "--runs", "1", "--send", "--out", out, "--lang", "ru"],
                                env={"OPENAI_API_KEY": "x"})
        self.assertEqual(code, 0, printed)
        data = json.load(open(out, encoding="utf-8"))
        self.assertEqual(data["collected_via"], "api")
        self.assertEqual(data["prompts_sha256"], PROMPTS["sha256"])
        self.assertEqual(len(data["answers"]), len(PROMPTS["rows"]))
        loaded = aeo_import.load(out)
        result = aeo_score.score(loaded["answers"], PROMPTS, BRAND)
        self.assertEqual(result["collected_via"], ["api"])
        self.assertEqual(result["summary"]["api"]["mention"], [5, 5])


if __name__ == "__main__":
    unittest.main()
