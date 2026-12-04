# -*- coding: utf-8 -*-
"""
1.33: Claude через Messages API, Brave Search как поисковая выдача,
типы источников в нише, новые папки ручного сбора. Сеть подменена.
"""

import contextlib
import csv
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
import nonetwork  # noqa: F401

from indexgap import aeo_facts, aeo_hosts, aeo_import, aeo_score, brave, cite, cli, prompts

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixture", "131")
BRAND_PATH = os.path.join(FIX, "brand.json")
BRAND = prompts.load_brand(BRAND_PATH)
ENV = {"ANTHROPIC_API_KEY": "k", "DASHSCOPE_API_KEY": "k", "BRAVE_API_KEY": "b"}

# Ответ в форме из документации web search tool (platform.claude.com, 12.2026).
CLAUDE_REPLY = {
    "role": "assistant",
    "content": [
        {"type": "thinking", "thinking": "", "signature": "s"},
        {"type": "text", "text": "I'll search for invoicing tools."},
        {"type": "server_tool_use", "id": "srvtoolu_1", "name": "web_search",
         "input": {"query": "best invoicing software"}},
        {"type": "web_search_tool_result", "tool_use_id": "srvtoolu_1", "content": [
            {"type": "web_search_result", "url": "https://bestapps.example/invoicing",
             "title": "Best apps", "encrypted_content": "EqgfCioIARgB", "page_age": "2026"},
            {"type": "web_search_result", "url": "https://read-not-cited.example/a",
             "title": "Read only", "encrypted_content": "EqgfCioIARgC"}]},
        {"type": "text", "text": "Based on the search results, "},
        {"type": "text", "text": "Keystone and Lumenly are popular",
         "citations": [{"type": "web_search_result_location",
                        "url": "https://bestapps.example/invoicing", "title": "Best apps",
                        "encrypted_index": "Eo8BCioIAhgB", "cited_text": "Keystone…"},
                       {"type": "web_search_result_location",
                        "url": "https://www.lumenly.example/pricing", "title": "Lumenly",
                        "encrypted_index": "Eo8BCioIAhgC", "cited_text": "Lumenly…"}]}],
    "id": "msg_1",
    "usage": {"input_tokens": 6039, "output_tokens": 931,
              "server_tool_use": {"web_search_requests": 1}},
    "stop_reason": "end_turn",
}


def run_cli(argv, env=None):
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.dict(os.environ, env or {}, clear=False), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(argv + ["--lang", "ru"])
    return code, out.getvalue(), err.getvalue()


class TestClaude(unittest.TestCase):
    def ask(self, reply, cfg=None):
        with mock.patch.object(cite, "_post", return_value=reply) as post:
            got = cite.ask("claude", "best invoicing tool", cfg, ENV)
        return got, post.call_args[0]

    def test_request_follows_the_messages_api(self):
        _, (url, payload, headers) = self.ask(CLAUDE_REPLY)
        self.assertEqual(url, "https://api.anthropic.com/v1/messages")
        self.assertEqual(headers, {"x-api-key": "k", "anthropic-version": "2026-10-21"})
        self.assertEqual(payload["model"], "claude-haiku-5-5")
        self.assertEqual(payload["tools"], [{"type": "web_search_20250305", "name": "web_search",
                                             "max_uses": 5}])
        self.assertEqual(payload["messages"], [{"role": "user", "content": "best invoicing tool"}])
        self.assertTrue(payload["max_tokens"])

    def test_model_comes_from_config(self):
        _, (_, payload, _) = self.ask(CLAUDE_REPLY, {"claude": {"model": "claude-sonnet-5-5"}})
        self.assertEqual(payload["model"], "claude-sonnet-5-5")

    def test_sources_are_citations_not_every_search_result(self):
        got, _ = self.ask(CLAUDE_REPLY)
        self.assertEqual(got["urls"], ["https://bestapps.example/invoicing",
                                       "https://www.lumenly.example/pricing"])
        self.assertNotIn("https://read-not-cited.example/a", got["urls"])
        self.assertTrue(got["searched"])
        self.assertIn("Keystone and Lumenly are popular", got["text"])
        self.assertNotIn("Best apps", got["text"])

    def test_no_icons_or_encrypted_fields_among_sources(self):
        reply = json.loads(json.dumps(CLAUDE_REPLY))
        reply["content"][-1]["citations"][0]["favicon"] = "https://cdn.example/icon.png"
        got, _ = self.ask(reply)
        self.assertTrue(all(u.startswith("https://") for u in got["urls"]))
        self.assertFalse([u for u in got["urls"] if "cdn.example" in u])

    def test_answer_without_search_is_not_searched(self):
        reply = {"content": [{"type": "text", "text": "Lumenly https://lumenly.example"}],
                 "stop_reason": "end_turn"}
        got, _ = self.ask(reply)
        self.assertEqual(got["urls"], [])
        self.assertFalse(got["searched"])

    def test_search_error_object_is_not_a_search(self):
        reply = {"content": [{"type": "web_search_tool_result", "tool_use_id": "x",
                              "content": {"type": "web_search_tool_result_error",
                                          "error_code": "max_uses_exceeded"}},
                             {"type": "text", "text": "No luck."}]}
        got, _ = self.ask(reply)
        self.assertFalse(got["searched"])

    def test_measure_counts_own_citation(self):
        with mock.patch.object(cite, "_post", return_value=CLAUDE_REPLY), \
                mock.patch.object(cite.time, "sleep"):
            result = cite.measure(["best invoicing software"], "lumenly.example",
                                  providers=["claude"], runs=2, env=ENV)
        self.assertEqual(result["results"][0]["cited"], 2)
        self.assertEqual(result["answers"][0]["engine"], "claude")

    def test_dry_run_sends_nothing(self):
        with mock.patch("urllib.request.urlopen") as opened:
            code, out, _ = run_cli(["cite", "--domain", "lumenly.example", "--prompt", "q",
                                    "--provider", "claude"], {"ANTHROPIC_API_KEY": "k"})
        self.assertEqual(code, 0)
        opened.assert_not_called()
        self.assertIn("Claude (API)", out)
        self.assertIn("пробный прогон", out)


class TestQwen(unittest.TestCase):
    def test_default_model_keeps_enable_search(self):
        reply = {"output": {"choices": [{"message": {"content": "x"}}]}}
        with mock.patch.object(cite, "_post", return_value=reply) as post:
            cite.ask("qwen", "q", None, ENV)
        payload = post.call_args[0][1]
        self.assertEqual(payload["model"], "qwen-plus")
        self.assertTrue(payload["parameters"]["enable_search"])
        self.assertEqual(payload["parameters"]["search_options"]["search_strategy"], "agent")

    def test_models_without_enable_search_are_refused_before_sending(self):
        with mock.patch.object(cite, "_post") as post:
            with self.assertRaises(cite.SourceError) as caught:
                cite.ask("qwen", "q", {"qwen": {"model": "qwen4-max"}}, ENV)
        post.assert_not_called()
        self.assertIn("qwen-plus", str(caught.exception))


def brave_reply(urls, more=False):
    return {"type": "search", "query": {"original": "q", "more_results_available": more},
            "web": {"type": "search", "results": [
                {"title": f"T{n}", "url": u, "description": "d",
                 "profile": {"img": "https://imgs.search.brave.com/icon.png"}}
                for n, u in enumerate(urls)]}}


SERP = ["https://bestapps.example/invoicing", "https://keystone.example/",
        "https://guides.example/late", "https://www.lumenly.example/",
        "https://gatehouse.example/pricing", "https://www.youtube.com/watch?v=1"]


class TestBrave(unittest.TestCase):
    def test_request_uses_subscription_token_and_top20(self):
        with mock.patch.object(brave, "_get", return_value=brave_reply(SERP)) as get:
            got = brave.search("best invoicing", ENV)
        url, token = get.call_args[0]
        self.assertTrue(url.startswith("https://api.search.brave.com/res/v1/web/search?"))
        self.assertIn("count=20", url)
        self.assertIn("q=best+invoicing", url)
        self.assertEqual(token, "b")
        self.assertEqual([r["url"] for r in got["results"]], SERP)

    def test_header_name_is_x_subscription_token(self):
        seen = {}

        class Fake:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return json.dumps(brave_reply([])).encode()

        def opener(request, timeout=0):
            seen.update(request.header_items())
            return Fake()

        with mock.patch("urllib.request.urlopen", opener):
            brave.search("q", ENV)
        self.assertEqual(seen.get("X-subscription-token"), "b")

    def test_positions_of_us_and_competitors(self):
        row = brave.rank([{"url": u, "title": ""} for u in SERP], BRAND)
        self.assertEqual(row["position"], 4)
        self.assertEqual(row["competitors"]["Keystone"]["position"], 2)
        self.assertEqual(row["competitors"]["Gatehouse"]["position"], 5)
        self.assertEqual([t["host"] for t in row["third_party"]],
                         ["bestapps.example", "guides.example", "youtube.com"])

    def test_brave_is_never_asked_by_default(self):
        self.assertNotIn("brave", cite.PROVIDERS)
        with mock.patch("urllib.request.urlopen") as opened:
            code, _, _ = run_cli(["cite", "--domain", "lumenly.example", "--prompt", "q"],
                                 {"BRAVE_API_KEY": "b"})
        self.assertEqual(code, 2)
        opened.assert_not_called()

    def test_dry_run_prints_requests_and_cost(self):
        with mock.patch("urllib.request.urlopen") as opened:
            code, out, _ = run_cli(["cite", "--domain", "lumenly.example", "--prompt", "a",
                                    "--prompt", "b", "--provider", "brave"],
                                   {"BRAVE_API_KEY": "b"})
        self.assertEqual(code, 0)
        opened.assert_not_called()
        self.assertIn("запросов 2", out)
        self.assertIn("$0.010", out)
        self.assertIn("5 $ за 1000", out)

    def test_missing_key_is_reported(self):
        env = {k: v for k, v in os.environ.items() if k != "BRAVE_API_KEY"}
        with mock.patch.dict(os.environ, env, clear=True):
            code, _, err = run_cli(["cite", "--domain", "lumenly.example", "--prompt", "a",
                                    "--provider", "brave"])
        self.assertEqual(code, 2)
        self.assertIn("BRAVE_API_KEY", err)

    def test_send_writes_a_separate_block_and_targets(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        out_json = os.path.join(tmp, "cite.json")
        targets = os.path.join(tmp, "targets.csv")
        with mock.patch.object(brave, "_get", return_value=brave_reply(SERP)), \
                mock.patch.object(brave.time, "sleep"):
            code, out, _ = run_cli(["cite", "--domain", "lumenly.example", "--prompt", "a",
                                    "--provider", "brave", "--brand", BRAND_PATH,
                                    "--targets", targets, "--out", out_json, "--send"],
                                   {"BRAVE_API_KEY": "b"})
        self.assertEqual(code, 0)
        self.assertIn("позиция в Brave: 4", out)
        self.assertIn("Keystone 2", out)
        self.assertNotIn("цитирует Claude", out.replace("«цитирует Claude»", ""))
        with open(out_json, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["results"], [])            # не смешано с цитированиями
        self.assertEqual(data["brave"]["kind"], "serp")
        self.assertEqual(data["brave"]["in_top20"], [1, 1])
        with open(targets, encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        self.assertEqual({r["source"] for r in rows}, {"brave"})
        self.assertEqual({r["host"] for r in rows},
                         {"bestapps.example", "guides.example", "youtube.com"})

    def test_site_counts_pages_across_offsets(self):
        pages = [brave_reply([f"https://lumenly.example/p{i}" for i in range(20)], more=True),
                 brave_reply(["https://lumenly.example/last", "https://other.example/x"])]
        with mock.patch.object(brave, "_get", side_effect=pages) as get, \
                mock.patch.object(brave.time, "sleep"):
            found = brave.site("https://www.lumenly.example/", ENV)
        self.assertEqual(found["pages"], 21)
        self.assertEqual(found["requests"], 2)
        self.assertFalse(found["capped"])
        self.assertIn("q=site%3Alumenly.example", get.call_args_list[0][0][0])
        self.assertIn("offset=1", get.call_args_list[1][0][0])

    def test_site_dry_run_and_send(self):
        with mock.patch("urllib.request.urlopen") as opened:
            code, out, _ = run_cli(["cite", "--brave-site", "lumenly.example"],
                                   {"BRAVE_API_KEY": "b"})
        self.assertEqual(code, 0)
        opened.assert_not_called()
        self.assertIn("до 10 запросов", out)
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        with mock.patch.object(brave, "_get", return_value=brave_reply(SERP)), \
                mock.patch.object(brave.time, "sleep"):
            code, out, _ = run_cli(["cite", "--brave-site", "lumenly.example", "--send",
                                    "--out", os.path.join(tmp, "s.json")],
                                   {"BRAVE_API_KEY": "b"})
        self.assertEqual(code, 0)
        self.assertIn("видно страниц — 1", out)

    def test_reference_data_has_source_and_date(self):
        meta = brave.info()
        self.assertTrue(meta["source"] and meta["date"])
        self.assertEqual(meta["price_usd_per_1000"], 5)
        self.assertEqual(meta["max_count"], 20)


class TestHostTypes(unittest.TestCase):
    def test_classify(self):
        for host, kind in (("www.youtube.com", "video"), ("old.reddit.com", "forum"),
                           ("forum.example", "forum"), ("linkedin.com", "social"),
                           ("www.g2.com", "review"), ("en.wikipedia.org", "reference"),
                           ("www.gov.uk", "gov"), ("nalog.gov.ru", "gov"), ("irs.gov", "gov"),
                           ("www.mofa.go.jp", "gov"), ("govtech.example", "other"),
                           ("techcrunch.com", "media"), ("docs.lumenly.example", "own"),
                           ("keystone.example", "competitor"), ("blog.unknown.example", "other")):
            self.assertEqual(aeo_hosts.classify(host, BRAND), kind, host)

    def test_breakdown_counts_each_host_once_per_answer(self):
        block = aeo_hosts.breakdown([["youtube.com", "www.youtube.com", "reddit.com"],
                                     ["youtube.com"], []], BRAND)
        self.assertEqual(block["answers"], 2)
        self.assertEqual(block["total"], 3)
        self.assertEqual(block["types"]["video"]["count"], 2)
        self.assertEqual(list(block["types"])[0], "video")

    def test_data_has_source_and_date(self):
        data = aeo_hosts.load()
        self.assertTrue(data["source"] and data["date"])
        self.assertEqual(set(data["order"]), set(aeo_hosts.TITLES))

    def test_import_report_has_the_block(self):
        raw = aeo_import.load(os.path.join(FIX, "answers"))["answers"]
        result = aeo_score.score(raw, prompts.read_prompts(os.path.join(FIX, "prompts.csv")),
                                 BRAND)
        block = result["summary"]["app_paste"]["host_types"]
        self.assertTrue(block["total"])
        text = "\n".join(aeo_score.report_lines(result))
        self.assertIn("Где ИИ берёт источники в вашей нише [app_paste]", text)
        self.assertIn("Где ИИ берёт источники", aeo_score.markdown(result))

    def test_import_targets_keep_answers_as_source(self):
        raw = aeo_import.load(os.path.join(FIX, "answers"))["answers"]
        result = aeo_score.score(raw, prompts.read_prompts(os.path.join(FIX, "prompts.csv")),
                                 BRAND)
        rows = aeo_facts.build_targets(result, BRAND)
        self.assertEqual({r["source"] for r in rows}, {"answers"})


class TestEngines(unittest.TestCase):
    def test_new_folders(self):
        for folder, key in (("gigachat", "gigachat"), ("GigaChat", "gigachat"),
                            ("giga", "gigachat"), ("quark", "quark"), ("Quark-AI", "quark"),
                            ("reddit", "reddit"), ("reddit-answers", "reddit")):
            self.assertEqual(prompts.engine_key(folder), key, folder)

    def test_pack_explains_the_new_apps(self):
        text = prompts.pack(prompts.read_prompts(os.path.join(FIX, "prompts.csv")))
        for key in ("gigachat", "quark", "reddit"):
            self.assertIn(f"`{key}`", text)
        self.assertIn("только в приложении", text)
        self.assertIn("ветки", text)

    def test_import_help_lists_the_folders(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), self.assertRaises(SystemExit):
            cli.main(["cite", "--help", "--lang", "ru"])
        out = buf.getvalue()
        for key in ("gigachat", "quark", "reddit", "--brave-site"):
            self.assertIn(key, out)


if __name__ == "__main__":
    unittest.main()
