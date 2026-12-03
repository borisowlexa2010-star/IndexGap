# -*- coding: utf-8 -*-
"""
1.31: новые провайдеры cite. Ответы — в форме из примеров официальной
документации; сеть подменена, ни один запрос не уходит.
"""

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401

from indexgap import aeo_import, aeo_score, cite, cli, prompts
from indexgap.core import SourceError

ENV = {"DEEPSEEK_API_KEY": "k", "DASHSCOPE_API_KEY": "k", "ZHIPUAI_API_KEY": "k",
       "ARK_API_KEY": "k", "MISTRAL_API_KEY": "k", "YANDEX_API_KEY": "k",
       "YANDEX_FOLDER_ID": "b1gfolder"}


def ask(name, reply, env=ENV, cfg=None):
    with mock.patch.object(cite, "_post", return_value=reply) as post:
        got = cite.ask(name, "best invoicing tool", cfg, env)
    url, payload, headers = post.call_args[0]
    return got, url, payload, headers


class TestProviders(unittest.TestCase):
    def test_deepseek_searches_like_the_chat(self):
        # Форма ответа — из раздела «Web Tools / Chat Completions API»
        # документации DeepSeek: цитаты в annotations, выдача в server_tool_calls.
        reply = {"id": "x", "object": "chat.completion", "model": "deepseek-flash",
                 "choices": [{"index": 0, "finish_reason": "stop", "message": {
                     "role": "assistant", "content": "Lumenly fits freelancers.",
                     "annotations": [{"type": "url_citation", "url_citation": {
                         "url": "https://bestapps.example/top", "title": "Top",
                         "start_index": 0, "end_index": 7}}],
                     "server_tool_calls": [{"index": 0, "calls": [{
                         "index": 0, "id": "srvtoolu_s_00", "type": "deepseek_web_search",
                         "kind": "search", "action": {"type": "search", "queries": ["q"]},
                         "status": "completed", "sources": [
                             {"type": "url", "url": "https://bestapps.example/top",
                              "title": "Top", "snippet": "Keystone is popular",
                              "site_name": "Best", "site_icon": "https://cdn.search.example/i.png"},
                             {"type": "url", "url": "https://reviews.example/x", "title": "R",
                              "snippet": "", "site_icon": "https://cdn.search.example/j.png"}]}]}]}}],
                 "usage": {"total_tokens": 10}}
        got, url, payload, headers = ask("deepseek", reply)
        self.assertEqual(url, "https://api.deepseek.com/chat/completions")
        self.assertEqual(headers, {"Authorization": "Bearer k"})
        self.assertEqual(payload["messages"][0]["content"], "best invoicing tool")
        self.assertEqual(payload["tools"], [{"type": "deepseek_web_search"}])
        self.assertEqual(payload["thinking"], {"type": "disabled"})
        # значки сайтов — не источники, повтор адреса — один источник
        self.assertEqual(got["urls"], ["https://bestapps.example/top", "https://reviews.example/x"])
        self.assertNotIn("searched", got)
        self.assertEqual(got["text"], "Lumenly fits freelancers.")       # выдержка — не ответ

    def test_qwen_native_api_with_sources(self):
        reply = {"output": {"choices": [{"finish_reason": "stop", "message": {
                     "role": "assistant", "content": "Keystone is popular [1]."}}],
                     "search_info": {"search_results": [
                         {"index": 1, "title": "Best tools", "url": "https://bestapps.example/x",
                          "site_name": "bestapps"}]}},
                 "usage": {"input_tokens": 1}, "request_id": "r"}
        got, url, payload, headers = ask("qwen", reply)
        self.assertIn("dashscope-intl.aliyuncs.com/api/v1/services/aigc/text-generation", url)
        self.assertTrue(payload["parameters"]["enable_search"])
        self.assertTrue(payload["parameters"]["search_options"]["enable_source"])
        self.assertEqual(payload["parameters"]["search_options"]["search_strategy"], "agent")
        self.assertEqual(got["text"], "Keystone is popular [1].")
        self.assertEqual(got["urls"], ["https://bestapps.example/x"])

    def test_glm_web_search_list_is_not_answer_text(self):
        reply = {"id": "x", "created": 1, "model": "glm-4.5",
                 "choices": [{"index": 0, "finish_reason": "stop", "message": {
                     "role": "assistant", "content": "Try Gatehouse."}}],
                 "web_search": [{"title": "Lumenly review", "content": "Lumenly is great",
                                 "link": "https://reviews.example/lumenly", "media": "reviews",
                                 "icon": "https://cdn.search.example/r.png", "refer": "ref_1",
                                 "publish_date": "2026-11-01"}]}
        got, url, payload, headers = ask("glm", reply)
        self.assertEqual(url, "https://open.bigmodel.cn/api/paas/v4/chat/completions")
        self.assertEqual(payload["tools"][0]["type"], "web_search")
        self.assertTrue(payload["tools"][0]["web_search"]["search_result"])
        # по документации enable по умолчанию false: без него поиска нет
        self.assertIs(payload["tools"][0]["web_search"]["enable"], True)
        self.assertEqual(payload["model"], "glm-5.3-flash")
        self.assertEqual(got["text"], "Try Gatehouse.")       # выдержка поиска — не ответ
        self.assertEqual(got["urls"], ["https://reviews.example/lumenly"])

    def test_doubao_responses_api(self):
        reply = {"id": "resp", "object": "response", "output": [
            {"type": "web_search_call", "status": "completed"},
            {"type": "message", "role": "assistant", "content": [
                {"type": "output_text", "text": "Keystone and Lumenly.", "annotations": [
                    {"type": "url_citation", "title": "Top", "url": "https://bestapps.example/top"}]}]}]}
        got, url, payload, headers = ask("doubao", reply)
        self.assertEqual(url, "https://ark.cn-beijing.volces.com/api/v3/responses")
        self.assertEqual(payload["tools"], [{"type": "web_search"}])
        self.assertIs(payload["store"], False)
        self.assertEqual(got["urls"], ["https://bestapps.example/top"])
        self.assertIn("Keystone and Lumenly.", got["text"])

    def test_mistral_conversations(self):
        reply = {"object": "conversation.response", "conversation_id": "c", "outputs": [
            {"type": "tool.execution", "name": "web_search", "object": "entry"},
            {"type": "message.output", "role": "assistant", "object": "entry", "content": [
                {"type": "text", "text": "Gatehouse leads."},
                {"type": "tool_reference", "tool": "web_search", "title": "List",
                 "url": "https://bestapps.example/list"}]}]}
        got, url, payload, headers = ask("mistral", reply)
        self.assertEqual(url, "https://api.mistral.ai/v1/conversations")
        self.assertEqual(payload["inputs"], "best invoicing tool")
        self.assertIs(payload["stream"], False)
        self.assertIs(payload["store"], False)
        self.assertEqual(got["urls"], ["https://bestapps.example/list"])
        self.assertIn("Gatehouse leads.", got["text"])

    def test_yandex_needs_a_folder_and_sends_it_as_project(self):
        reply = {"id": "r", "output": [{"type": "message", "content": [
            {"type": "output_text", "text": "Lumenly.", "annotations": [
                {"type": "url_citation", "url": "https://bestapps.example/ru"}]}]}]}
        got, url, payload, headers = ask("yandex", reply)
        self.assertEqual(url, "https://ai.api.cloud.yandex.net/v1/responses")
        self.assertEqual(headers, {"Authorization": "Bearer k", "x-project": "b1gfolder"})
        self.assertEqual(payload["model"], "gpt://b1gfolder/aliceai-llm/latest")
        self.assertEqual(got["urls"], ["https://bestapps.example/ru"])
        env = dict(ENV, YANDEX_FOLDER_ID="")
        with self.assertRaises(SourceError):
            ask("yandex", reply, env=env)

    def test_per_provider_config_overrides_the_endpoint_and_model(self):
        reply = {"choices": [{"message": {"content": "x"}}]}
        _, url, payload, _ = ask("glm", reply, cfg={"glm": {"url": "https://api.z.ai/api/paas/v4/chat/completions",
                                                            "model": "glm-x", "search_engine": "search-prime"}})
        self.assertEqual(url, "https://api.z.ai/api/paas/v4/chat/completions")
        self.assertEqual(payload["model"], "glm-x")
        self.assertEqual(payload["tools"][0]["web_search"]["search_engine"], "search-prime")

    def test_every_provider_has_a_note_and_a_key(self):
        for name, meta in cite.PROVIDERS.items():
            self.assertTrue(meta.get("note"), name)
            self.assertTrue(meta.get("env"), name)
        self.assertNotIn("kimi", cite.PROVIDERS)

    def test_answers_without_search_score_as_not_searched(self):
        # Провайдер без поиска (`"search": False`) помечает ответы searched=false:
        # адрес в тексте — из памяти модели, а не источник.
        reply = {"choices": [{"message": {"content": "Lumenly https://lumenly.example"}}]}
        with mock.patch.object(cite, "_post", return_value=reply), \
                mock.patch.object(cite.time, "sleep"), \
                mock.patch.dict(cite.PROVIDERS["deepseek"], {"search": False}):
            result = cite.measure(["best invoicing software for freelancers"], "lumenly.example",
                                  providers=["deepseek"], runs=1, env=ENV)
        self.assertIs(result["answers"][0]["searched"], False)
        fix = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixture", "131")
        raw = aeo_import._own(result, "api.json")
        scored = aeo_score.score(raw, prompts.read_prompts(os.path.join(fix, "prompts.csv")),
                                 prompts.load_brand(os.path.join(fix, "brand.json")))
        self.assertFalse(scored["answers"][0]["searched"])

    def test_dry_run_lists_new_providers_without_sending(self):
        with mock.patch("urllib.request.urlopen") as opened, \
                mock.patch.dict(os.environ, {"DEEPSEEK_API_KEY": "k"}):
            code = cli.main(["cite", "--domain", "lumenly.example", "--prompt", "q",
                             "--provider", "deepseek", "--lang", "ru"])
        self.assertEqual(code, 0)
        opened.assert_not_called()


class TestEngines(unittest.TestCase):
    def test_folder_names_are_recognised(self):
        for folder, key in (("tongyi", "qwen"), ("Le-Chat", "mistral"), ("wenxiaoyan", "ernie"),
                            ("ChatGLM", "glm"), ("yuanbao", "yuanbao"), ("alice", "alice"),
                            ("ai-overview", "aioverview"), ("AI_Mode", "aimode"),
                            ("chatgpt", "chatgpt"), ("myengine", "myengine")):
            self.assertEqual(prompts.engine_key(folder), key, folder)

    def test_pack_lists_the_apps_with_country_notes(self):
        fix = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixture", "131")
        text = prompts.pack(prompts.read_prompts(os.path.join(fix, "prompts.csv")))
        for key in ("deepseek", "qwen", "kimi", "doubao", "yuanbao", "ernie", "glm", "alice",
                    "mistral", "copilot", "aimode", "aioverview", "claude"):
            self.assertIn(f"`{key}`", text)
        self.assertIn("китайский номер телефона", text)
        self.assertIn("русскоязычных рынков", text)


if __name__ == "__main__":
    unittest.main()
