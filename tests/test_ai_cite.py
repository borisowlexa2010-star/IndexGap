# -*- coding: utf-8 -*-
"""
`cite`: замер цитируемости, провайдеры, импорт и разбор ответов, факты и цели.

Собрано из:
- test_cite.py — Замер цитируемости в ИИ-поиске.
- test_131_providers.py — 1.31: новые провайдеры cite. Ответы — в форме из примеров официальной
- test_131_import.py — 1.31: --import — ответы из папки, open-geo v1, canonry v1 и своего --send.
- test_131_scoring.py — 1.31: разбор ответов — названные бренды, рекомендации, находки, сравнение.
- test_131_facts.py — 1.31: --facts — цены и проценты из ответов против сайта.
- test_131_targets.py — 1.31: --targets — чужие страницы, которые цитируют ответы.
- test_132_providers.py — 1.32: адреса, модели и боты сверены с документацией провайдеров на декабрь
- test_133_cite.py — 1.33: Claude через Messages API, Brave Search как поисковая выдача,
"""

import contextlib
import copy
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

import language  # noqa: F401  — закрепляет русский язык вывода
import nonetwork  # noqa: F401
from helpers import run_both as run

from indexgap import (
    cite, cli, aeo_import, aeo_score, prompts, aeo_facts, aeo, crawlers, aeo_hosts, brave,
)
from indexgap.core import SourceError


# ============================================================================
# test_cite.py
#
# Замер цитируемости в ИИ-поиске.
#
# Это единственная часть пакета, которой нужны ключи и деньги, и первая, которая
# ходит в чужие платные API. Поэтому здесь проверяется не столько «считает ли»,
# сколько три обещания, нарушение которых стоит человеку денег или доверия:
#
#   * без `--send` не уходит ни один запрос;
#   * без ключей — понятное объяснение, а не трейсбек и не молчаливый ноль;
#   * в отчёте доля прогонов, а не «да/нет»: ответ недетерминирован, и один
#     прогон не отличает «нас цитируют» от «повезло».
#
# И отдельно — что нигде не написано «вас цитирует ChatGPT». Замерен API,
# а это не то же самое, что приложение.
# ============================================================================


NO_KEYS = {k: "" for k in ("OPENAI_API_KEY", "PERPLEXITY_API_KEY",
                           "GEMINI_API_KEY", "GOOGLE_API_KEY", "XAI_API_KEY")}


def answer(urls, text=""):
    """Ответ провайдера в общей форме: адреса лежат где угодно в JSON."""
    return {"output": [{"content": [{"text": text, "annotations": [
        {"type": "url_citation", "url": u} for u in urls]}]}]}


class TestNothingLeavesWithoutSend(unittest.TestCase):
    def run_cli(self, argv, env=None):
        out = io.StringIO()
        with mock.patch.dict(os.environ, {**NO_KEYS, **(env or {})}), \
                mock.patch.object(sys, "stdout", out), \
                mock.patch.object(sys, "stderr", out):
            code = cli.main(argv)
        return code, out.getvalue()

    def test_dry_run_makes_no_request_at_all(self):
        with mock.patch("urllib.request.urlopen") as opened:
            code, out = self.run_cli(
                ["cite", "--domain", "example.com", "--prompt", "вопрос",
                 "--lang", "ru"],
                env={"PERPLEXITY_API_KEY": "x"})
        self.assertEqual(code, 0)
        opened.assert_not_called()
        self.assertIn("пробный прогон", out)

    def test_it_says_how_many_calls_it_would_cost(self):
        _, out = self.run_cli(
            ["cite", "--domain", "example.com", "--prompt", "a", "--prompt", "b",
             "--runs", "4", "--lang", "ru"], env={"XAI_API_KEY": "x"})
        self.assertIn("8", out)          # 2 вопроса × 1 провайдер × 4 прогона

    def test_no_keys_is_explained_not_crashed(self):
        code, out = self.run_cli(
            ["cite", "--domain", "example.com", "--prompt", "вопрос",
             "--lang", "ru"])
        self.assertEqual(code, 2)
        self.assertIn("PERPLEXITY_API_KEY", out)
        self.assertIn("OPENAI_API_KEY", out)

    def test_no_questions_is_explained(self):
        """Без вопросов замерять нечего — и это объяснение, а не пустой отчёт."""
        code, _ = self.run_cli(["cite", "--domain", "example.com", "--lang", "ru"],
                               env={"XAI_API_KEY": "x"})
        self.assertEqual(code, 2)

    def test_a_missing_prompts_file_is_a_message_not_a_traceback(self):
        code, _ = self.run_cli(
            ["cite", "--domain", "example.com", "--prompts", "/nope.txt",
             "--lang", "ru"], env={"XAI_API_KEY": "x"})
        self.assertEqual(code, 2)

    def test_questions_from_the_keyword_set(self):
        """
        `cite --dataset` звал несуществующую `_dataset_rows` и падал
        трассировкой NameError — путь «вопросы из семантики» не работал вовсе.
        """
        import tempfile
        folder = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, folder, True)
        path = os.path.join(folder, "keys.csv")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("keyword,volume\nвиза в таиланд,900\nвиза в таиланд,500\n")
        with mock.patch("urllib.request.urlopen") as opened:
            code, out = self.run_cli(
                ["cite", "--domain", "example.com", "--dataset", path, "--lang", "ru"],
                env={"PERPLEXITY_API_KEY": "x"})
        self.assertEqual(code, 0, out)
        opened.assert_not_called()
        self.assertIn("виза в таиланд", out)


class TestMeasurement(unittest.TestCase):
    def setUp(self):
        self.env = {**NO_KEYS, "PERPLEXITY_API_KEY": "x"}

    def test_a_share_not_a_yes_or_no(self):
        """
        Два прогона из четырёх — это 50%, и разница с 4 из 4 видна только так.
        """
        replies = [answer(["https://example.com/a"]), answer(["https://rival.com/"]),
                   answer(["https://example.com/b"]), answer(["https://rival.com/"])]
        with mock.patch.object(cite, "ask", side_effect=[
                {"urls": [u["url"] for u in r["output"][0]["content"][0]["annotations"]],
                 "text": ""} for r in replies]):
            got = cite.measure(["вопрос"], "example.com", providers=["perplexity"],
                               runs=4, env=self.env, pause=0)
        row = got["results"][0]
        self.assertEqual(row["cited"], 2)
        self.assertEqual(row["runs"], 4)
        self.assertAlmostEqual(row["cited_share"], 0.5)

    def test_subdomains_count_as_ours(self):
        with mock.patch.object(cite, "ask", return_value={
                "urls": ["https://blog.example.com/post"], "text": ""}):
            got = cite.measure(["q"], "example.com", providers=["perplexity"],
                               runs=1, env=self.env, pause=0)
        self.assertEqual(got["results"][0]["cited"], 1)

    def test_a_similar_looking_domain_is_not_ours(self):
        """`notexample.com` не наш, хотя и заканчивается на наше имя."""
        with mock.patch.object(cite, "ask", return_value={
                "urls": ["https://notexample.com/"], "text": ""}):
            got = cite.measure(["q"], "example.com", providers=["perplexity"],
                               runs=1, env=self.env, pause=0)
        self.assertEqual(got["results"][0]["cited"], 0)

    def test_who_was_cited_instead(self):
        with mock.patch.object(cite, "ask", return_value={
                "urls": ["https://rival.com/a", "https://other.com/b"], "text": ""}):
            got = cite.measure(["q"], "example.com", providers=["perplexity"],
                               runs=2, env=self.env, pause=0)
        rivals = dict(got["results"][0]["top_competitors"])
        self.assertEqual(rivals["rival.com"], 2)

    def test_brand_mention_without_a_link_is_counted_separately(self):
        """Упомянули без ссылки — это не цитирование, но и не ничто."""
        with mock.patch.object(cite, "ask", return_value={
                "urls": ["https://rival.com/"], "text": "по данным Acme…"}):
            got = cite.measure(["q"], "example.com", brand="Acme",
                               providers=["perplexity"], runs=1, env=self.env,
                               pause=0)
        row = got["results"][0]
        self.assertEqual(row["cited"], 0)
        self.assertEqual(row["brand_mentions"], 1)

    def test_one_provider_failing_does_not_lose_the_rest(self):
        calls = {"n": 0}

        def flaky(name, prompt, cfg=None, env=None):
            calls["n"] += 1
            if calls["n"] == 1:
                raise SourceError("сервис прилёг")
            return {"urls": ["https://example.com/a"], "text": ""}

        with mock.patch.object(cite, "ask", side_effect=flaky):
            got = cite.measure(["q"], "example.com", providers=["perplexity"],
                               runs=3, env=self.env, pause=0)
        row = got["results"][0]
        self.assertEqual(row["failed"], 1)
        self.assertEqual(row["runs"], 2)
        self.assertTrue(got["errors"])

    def test_urls_are_found_wherever_the_provider_hides_them(self):
        """
        Форма ответа у четырёх сервисов разная и меняется. Собираем адреса
        отовсюду, а не по четырём путям, которые придётся чинить каждый квартал.
        """
        shapes = [
            {"citations": ["https://example.com/a"]},
            {"output": [{"content": [{"annotations": [
                {"url": "https://example.com/a"}]}]}]},
            {"steps": [{"content": [{"annotations": [
                {"type": "url_citation", "url": "https://example.com/a"}]}]}]},
            {"search_results": [{"url": "https://example.com/a", "title": "t"}]},
        ]
        for shape in shapes:
            self.assertIn("https://example.com/a", cite._urls_anywhere(shape), shape)

    def test_a_domain_is_required(self):
        with self.assertRaises(SourceError):
            cite.measure(["q"], "", providers=["perplexity"], env=self.env)

    def test_a_domain_starting_with_w_keeps_its_letters(self):
        """
        `lstrip("www.")` срезал любые `w` и точки: `wise.com` превращался
        в `ise.com`, и ссылка на чужой `ise.com` засчитывалась своей.
        """
        with mock.patch.object(cite, "ask", return_value={
                "urls": ["https://ise.com/", "https://www.wikipedia.org/wiki/x"],
                "text": ""}):
            got = cite.measure(["q"], "wise.com", providers=["perplexity"],
                               runs=1, env=self.env, pause=0)
        row = got["results"][0]
        self.assertEqual(got["domain"], "wise.com")
        self.assertEqual(row["cited"], 0)
        self.assertEqual(dict(row["top_competitors"]),
                         {"ise.com": 1, "wikipedia.org": 1})

    def test_the_domain_may_be_given_as_a_url(self):
        for given in ("https://www.example.com/", "HTTPS://Example.com/a?b=1",
                      "www.example.com", "example.com:443", "example.com."):
            with mock.patch.object(cite, "ask", return_value={
                    "urls": ["https://example.com/a"], "text": ""}):
                got = cite.measure(["q"], given, providers=["perplexity"],
                                   runs=1, env=self.env, pause=0)
            self.assertEqual(got["domain"], "example.com", given)
            self.assertEqual(got["results"][0]["cited"], 1, given)

    def test_hosts_are_compared_without_case_port_or_www(self):
        for url in ("https://WWW.Example.COM/", "https://example.com:8443/x",
                    "http://user@www.example.com/"):
            self.assertEqual(cite._host(url), "example.com", url)
        self.assertEqual(cite._host("https://web.dev/"), "web.dev")
        self.assertEqual(cite._host("ftp://example.com/"), "")


class TestHonesty(unittest.TestCase):
    def test_the_notes_never_claim_the_product(self):
        text = " ".join(cite.notes_for(sorted(cite.PROVIDERS)))
        self.assertIn("API, а не приложение", text)
        self.assertIn("недетерминирован", text)
        # Ни одна оговорка не должна обещать цитирование как результат правок.
        self.assertIn("0,19", text)

    def test_every_provider_is_labelled_as_api_where_it_matters(self):
        self.assertEqual(cite.PROVIDERS["openai"]["title"], "ChatGPT (API)")
        self.assertEqual(cite.PROVIDERS["gemini"]["title"], "Gemini (API)")

    def test_keys_are_read_from_the_environment_and_never_stored(self):
        """Ключ не должен попадать ни в конфиг, ни в отчёт."""
        with mock.patch.dict(os.environ, {**NO_KEYS, "XAI_API_KEY": "секрет"}):
            with mock.patch.object(cite, "ask", return_value={
                    "urls": [], "text": ""}):
                got = cite.measure(["q"], "example.com", providers=["xai"],
                                   runs=1, pause=0)
        self.assertNotIn("секрет", json.dumps(got, ensure_ascii=False))


class TestPromptsFromKeywords(unittest.TestCase):
    def test_questions_come_from_the_keyword_column(self):
        rows = [{"keyword": "виза в таиланд"}, {"keyword": "виза в таиланд"},
                {"keyword": "arrival card"}]
        self.assertEqual(cite.prompts_from_keywords(rows, "keyword"),
                         ["виза в таиланд", "arrival card"])

    def test_the_limit_is_respected(self):
        rows = [{"keyword": f"ключ {i}"} for i in range(50)]
        self.assertEqual(len(cite.prompts_from_keywords(rows, "keyword", 5)), 5)


# ============================================================================
# test_131_providers.py
#
# 1.31: новые провайдеры cite. Ответы — в форме из примеров официальной
# документации; сеть подменена, ни один запрос не уходит.
# ============================================================================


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


# ============================================================================
# test_131_import.py
#
# 1.31: --import — ответы из папки, open-geo v1, canonry v1 и своего --send.
# ============================================================================


FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixture", "131")
BRAND = prompts.load_brand(os.path.join(FIX, "brand.json"))
PROMPTS = prompts.read_prompts(os.path.join(FIX, "prompts.csv"))


def run_import131(argv, env=None):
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
        code, out = run_import131(["cite", "--import-answers", os.path.join(FIX, "answers"), "--lang", "ru"])
        self.assertEqual(code, 2)
        self.assertIn("prompts.csv", out)

    def test_api_send_records_collected_via_and_is_importable(self):
        reply = {"output": [{"content": [{"text": "Lumenly and Keystone.", "annotations": [
            {"type": "url_citation", "url": "https://lumenly.example/pricing"}]}]}]}
        out = os.path.join(self.dir, "api.json")
        with mock.patch.object(cite, "_post", return_value=reply), \
                mock.patch.object(cite.time, "sleep"):
            code, printed = run_import131(["cite", "--domain", "lumenly.example", "--prompts",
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


# ============================================================================
# test_131_scoring.py
#
# 1.31: разбор ответов — названные бренды, рекомендации, находки, сравнение.
# ============================================================================


def answer_scoring131(pid, text, engine="chatgpt", via="app_paste", sample=1, **extra):
    return dict({"engine": engine, "id": pid, "prompt": "", "sample": sample,
                 "collected_via": via, "text": text, "urls": [], "domains": [],
                 "source": "", "note": ""}, **extra)


class TestNamed(unittest.TestCase):
    def score(self, text):
        return aeo_score.score([answer_scoring131("p01", text)], PROMPTS, BRAND)["answers"][0]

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
            answer_scoring131("p01", "Lumenly and Keystone.", recommended=["lumenly", "Keystone"]),
            answer_scoring131("p02", "Keystone https://lumenly.example/a", recommended=["Keystone"],
                   loss="cited-not-picked"),
            answer_scoring131("p03", "Paperfox, Gatehouse.", recommended=["Paperfox", "Gatehouse"]),
            answer_scoring131("p04", "It depends.", recommended=[]),
            answer_scoring131("p05", "Paperfox", recommended=["Paperfox"], loss="bogus"),
            answer_scoring131("b01", "Lumenly costs $12."),
            answer_scoring131("p01", "Keystone.", via="api", engine="openai"),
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
        return run(["cite", "--import-answers", os.path.join(FIX, "answers"), "--prompts",
                    os.path.join(FIX, "prompts.csv"), "--brand", os.path.join(FIX, "brand.json"),
                    "--out", self.out, "--lang", "ru", *extra])

    def test_brand_by_name_takes_the_domain_from_site(self):
        base = ["cite", "--import-answers", os.path.join(FIX, "answers"), "--prompts",
                os.path.join(FIX, "prompts.csv"), "--out", self.out, "--lang", "ru"]
        with open(os.path.join(FIX, "brand.json"), encoding="utf-8") as fh:
            brand = json.load(fh)

        def cited(*extra):
            code, out = run(base + list(extra))
            self.assertEqual(code, 0, out)
            with open(self.out, encoding="utf-8") as fh:
                rows = json.load(fh)["answers"]
            os.remove(self.out)
            return sum(1 for r in rows if r["cited_own"]), out

        full, _ = cited("--brand", os.path.join(FIX, "brand.json"))
        self.assertGreater(full, 0)
        named, _ = cited("--brand", brand["brand"], "--site", brand["domain"])
        self.assertEqual(named, full)
        _, out = cited("--brand", brand["brand"])
        self.assertIn("домен бренда не задан", out)
        line = next(x for x in out.splitlines() if x.startswith("| цитируют ваш сайт"))
        self.assertNotIn("%", line)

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
        result = aeo_score.score([answer_scoring131(f"p0{i}", "x", recommended=[]) for i in range(1, 6)],
                                 PROMPTS, BRAND)
        later = copy.deepcopy(result)
        later["summary"]["app_paste"]["recommended"] = [5, 5]
        diff = aeo_score.compare(later, result)
        row = [r for r in diff["rows"] if r["metric"] == "recommended"][0]
        self.assertEqual((row["before"], row["after"]), ([0, 5], [5, 5]))
        self.assertTrue(row["notable"])
        self.assertLess(row["p"], 0.01)

    def test_different_prompt_sets_are_refused(self):
        result = aeo_score.score([answer_scoring131("p01", "x")], PROMPTS, BRAND)
        other = copy.deepcopy(result)
        other["prompts"]["sha256"] = "0" * 64
        with self.assertRaises(SourceError):
            aeo_score.compare(result, other)

    def test_different_collection_is_refused(self):
        app = aeo_score.score([answer_scoring131("p01", "x")], PROMPTS, BRAND)
        api = aeo_score.score([answer_scoring131("p01", "x", via="api")], PROMPTS, BRAND)
        with self.assertRaises(SourceError) as caught:
            aeo_score.compare(api, app)
        self.assertIn("собраны по-разному", str(caught.exception))

    def test_cli_baseline_refusal_still_writes_the_data(self):
        old = os.path.join(self.dir, "old.json")
        result = aeo_score.score([answer_scoring131("p01", "x", via="api")], PROMPTS, BRAND)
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
        raw = [answer_scoring131("p03", "Paperfox is best. https://lumenly.example/blog/keystone-alternatives")]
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


# ============================================================================
# test_131_facts.py
#
# 1.31: --facts — цены и проценты из ответов против сайта.
# ============================================================================


SITE = [("https://lumenly.example/pricing/", "Lumenly Solo costs $19 per month. Team costs $29 per month.")]


def scored(pid, text):
    raw = [{"engine": "chatgpt", "id": pid, "prompt": "", "sample": 1, "collected_via": "app_paste",
            "text": text, "urls": [], "domains": [], "source": "", "note": ""}]
    return aeo_score.score(raw, PROMPTS, BRAND)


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
            base = ["cite", "--import-answers", os.path.join(FIX, "answers"), "--prompts",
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


# ============================================================================
# test_131_targets.py
#
# 1.31: --targets — чужие страницы, которые цитируют ответы.
# ============================================================================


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
            argv = ["cite", "--import-answers", os.path.join(FIX, "answers"), "--prompts",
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


# ============================================================================
# test_132_providers.py
#
# 1.32: адреса, модели и боты сверены с документацией провайдеров на декабрь
# 2026. Сеть подменена, ни один запрос не уходит.
# ============================================================================


ENV_PROVIDERS132 = {"PERPLEXITY_API_KEY": "k", "GEMINI_API_KEY": "k", "OPENAI_API_KEY": "k",
       "XAI_API_KEY": "k"}


def ask_providers132(name, reply):
    with mock.patch.object(cite, "_post", return_value=reply) as post:
        got = cite.ask(name, "best invoicing tool", None, ENV_PROVIDERS132)
    url, payload, headers = post.call_args[0]
    return got, url, payload, headers


class TestProvidersProviders132(unittest.TestCase):
    def test_perplexity_uses_the_sonar_endpoint(self):
        reply = {"choices": [{"message": {"content": "Keystone."}}],
                 "citations": ["https://bestapps.example/a"],
                 "search_results": [{"url": "https://bestapps.example/a", "title": "A"}]}
        got, url, payload, _ = ask_providers132("perplexity", reply)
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
        got, url, payload, headers = ask_providers132("gemini", reply)
        self.assertEqual(payload["model"], "gemini-3.8-flash")
        self.assertEqual(got["urls"], ["https://reviews.example/", "https://bestapps.example/top"])
        self.assertFalse(any("vertexaisearch" in u for u in got["urls"]))

    def test_default_models_follow_the_docs(self):
        self.assertEqual(cite.PROVIDERS["openai"]["model"], "gpt-6.2-sol")
        self.assertEqual(cite.PROVIDERS["xai"]["model"], "grok-4.7")
        self.assertEqual(cite.PROVIDERS["yandex"]["model"], "aliceai-llm/latest")

    def test_openai_does_not_store_brand_prompts(self):
        reply = {"output": [{"type": "message", "content": [{"type": "output_text", "text": "x"}]}]}
        _, _, payload, _ = ask_providers132("openai", reply)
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


# ============================================================================
# test_133_cite.py
#
# 1.33: Claude через Messages API, Brave Search как поисковая выдача,
# типы источников в нише, новые папки ручного сбора. Сеть подменена.
# ============================================================================


BRAND_PATH = os.path.join(FIX, "brand.json")
BRAND_CITE133 = prompts.load_brand(BRAND_PATH)
ENV_CITE133 = {"ANTHROPIC_API_KEY": "k", "DASHSCOPE_API_KEY": "k", "BRAVE_API_KEY": "b"}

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
            got = cite.ask("claude", "best invoicing tool", cfg, ENV_CITE133)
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
                                  providers=["claude"], runs=2, env=ENV_CITE133)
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
            cite.ask("qwen", "q", None, ENV_CITE133)
        payload = post.call_args[0][1]
        self.assertEqual(payload["model"], "qwen-plus")
        self.assertTrue(payload["parameters"]["enable_search"])
        self.assertEqual(payload["parameters"]["search_options"]["search_strategy"], "agent")

    def test_models_without_enable_search_are_refused_before_sending(self):
        with mock.patch.object(cite, "_post") as post:
            with self.assertRaises(cite.SourceError) as caught:
                cite.ask("qwen", "q", {"qwen": {"model": "qwen4-max"}}, ENV_CITE133)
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
            got = brave.search("best invoicing", ENV_CITE133)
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
            brave.search("q", ENV_CITE133)
        self.assertEqual(seen.get("X-subscription-token"), "b")

    def test_positions_of_us_and_competitors(self):
        row = brave.rank([{"url": u, "title": ""} for u in SERP], BRAND_CITE133)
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
            found = brave.site("https://www.lumenly.example/", ENV_CITE133)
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
            self.assertEqual(aeo_hosts.classify(host, BRAND_CITE133), kind, host)

    def test_breakdown_counts_each_host_once_per_answer(self):
        block = aeo_hosts.breakdown([["youtube.com", "www.youtube.com", "reddit.com"],
                                     ["youtube.com"], []], BRAND_CITE133)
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
                                 BRAND_CITE133)
        block = result["summary"]["app_paste"]["host_types"]
        self.assertTrue(block["total"])
        text = "\n".join(aeo_score.report_lines(result))
        self.assertIn("Где ИИ берёт источники в вашей нише [app_paste]", text)
        self.assertIn("Где ИИ берёт источники", aeo_score.markdown(result))

    def test_import_targets_keep_answers_as_source(self):
        raw = aeo_import.load(os.path.join(FIX, "answers"))["answers"]
        result = aeo_score.score(raw, prompts.read_prompts(os.path.join(FIX, "prompts.csv")),
                                 BRAND_CITE133)
        rows = aeo_facts.build_targets(result, BRAND_CITE133)
        self.assertEqual({r["source"] for r in rows}, {"answers"})


class TestEnginesCite133(unittest.TestCase):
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
