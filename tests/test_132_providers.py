# -*- coding: utf-8 -*-
"""
1.32: адреса, модели и боты сверены с документацией провайдеров на декабрь
2026. Сеть подменена, ни один запрос не уходит.
"""

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401

from indexgap import aeo, cite, crawlers

ENV = {"PERPLEXITY_API_KEY": "k", "GEMINI_API_KEY": "k", "OPENAI_API_KEY": "k",
       "XAI_API_KEY": "k"}


def ask(name, reply):
    with mock.patch.object(cite, "_post", return_value=reply) as post:
        got = cite.ask(name, "best invoicing tool", None, ENV)
    url, payload, headers = post.call_args[0]
    return got, url, payload, headers


class TestProviders(unittest.TestCase):
    def test_perplexity_uses_the_sonar_endpoint(self):
        reply = {"choices": [{"message": {"content": "Keystone."}}],
                 "citations": ["https://bestapps.example/a"],
                 "search_results": [{"url": "https://bestapps.example/a", "title": "A"}]}
        got, url, payload, _ = ask("perplexity", reply)
        self.assertEqual(url, "https://api.perplexity.ai/v1/sonar")
        self.assertEqual(payload["model"], "sonar")
        self.assertEqual(got["urls"], ["https://bestapps.example/a"])

    def test_gemini_redirect_sources_count_as_their_domain(self):
        # Источник Gemini — адрес переадресации Vertex AI Search, домен — в title.
        reply = {"steps": [{"type": "model_output", "content": [{
            "type": "text", "text": "Lumenly fits.",
            "annotations": [
                {"type": "url_citation", "title": "reviews.example",
                 "uri": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AbC"},
                {"type": "url_citation", "title": "Not a domain",
                 "uri": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/XyZ"},
                {"type": "url_citation", "title": "Plain",
                 "url": "https://bestapps.example/top"}]}]}]}
        got, url, payload, headers = ask("gemini", reply)
        self.assertEqual(payload["model"], "gemini-3.8-flash")
        self.assertEqual(got["urls"], ["https://reviews.example/", "https://bestapps.example/top"])
        self.assertFalse(any("vertexaisearch" in u for u in got["urls"]))

    def test_default_models_follow_the_docs(self):
        self.assertEqual(cite.PROVIDERS["openai"]["model"], "gpt-6.2-sol")
        self.assertEqual(cite.PROVIDERS["xai"]["model"], "grok-4.7")
        self.assertEqual(cite.PROVIDERS["yandex"]["model"], "aliceai-llm/latest")

    def test_openai_does_not_store_brand_prompts(self):
        reply = {"output": [{"type": "message", "content": [{"type": "output_text", "text": "x"}]}]}
        _, _, payload, _ = ask("openai", reply)
        self.assertIs(payload["store"], False)
        self.assertEqual(payload["tools"], [{"type": "web_search"}])


class TestBots(unittest.TestCase):
    def test_documented_bots_are_known(self):
        for ua, name, purpose in (
                ("Mozilla/5.0 (compatible; YandexBot/3.0; +http://yandex.com/bots)",
                 "YandexBot", crawlers.SEARCH),
                ("Mozilla/5.0 (compatible; YandexRenderResourcesBot/1.0; +http://yandex.com/bots)",
                 "YandexRenderResourcesBot", crawlers.SEARCH),
                ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko; "
                 "compatible; Google-Agent; +https://developers.google.com/crawling/docs/"
                 "crawlers-fetchers/google-agent) Chrome/W.X.Y.Z Safari/537.36",
                 "Google-Agent", crawlers.AI_USER),
                ("Mozilla/5.0 (compatible; Google-GeminiNotebook)", "Google-GeminiNotebook",
                 crawlers.AI_USER),
                ("Google-CloudVertexBot", "Google-CloudVertexBot", crawlers.AI_SEARCH),
                ("Mozilla/5.0 (compatible; Claude-Agent/1.0) Chrome/154.0.0.0 Safari/537.36",
                 "Claude-Agent", crawlers.AI_USER),
                ("MistralAI-Index/1.0", "MistralAI-Index", crawlers.AI_SEARCH),
                ("MistralAI-Training/1.0", "MistralAI-Training", crawlers.TRAINING),
                ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, "
                 "like Gecko) Chrome/131.0.0.0 Safari/537.36; compatible; OAI-SearchBot/1.4; "
                 "+https://openai.com/searchbot", "OAI-SearchBot", crawlers.AI_SEARCH)):
            got = crawlers.identify(ua)
            self.assertEqual((got[0], got[2]), (name, purpose), ua)

    def test_yandex_additional_is_a_robots_rule_and_is_not_probed(self):
        self.assertIn("YandexAdditional", crawlers.ROBOTS_ONLY)
        self.assertNotIn("YandexAdditional", {n for n, _ in crawlers.PROBE_AGENTS})
        self.assertIn("yandexadditional", aeo.AI_AGENTS)

    def test_mistral_index_block_is_a_search_loss(self):
        self.assertIn("mistralai-index", aeo.AI_SEARCH_AGENTS)


if __name__ == "__main__":
    unittest.main()
