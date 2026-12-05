# -*- coding: utf-8 -*-
"""
`indexgap integrations` — что из внешних сервисов подключено и работает ли.

Три обещания, нарушение которых стоит человеку денег или ключа:

  * без `--send` сеть не трогается вовсе;
  * значение ключа не печатается никогда — ни в списке, ни в JSON, ни в тексте
    ошибки, даже если сервер или сеть вернули его обратно;
  * `--send` не тратит денег: где бесплатного запроса нет, проверка пропущена
    и сказано, какой командой проверить одним платным вопросом.

Сеть подменена: настоящих запросов тесты не делают (см. nonetwork.py).
"""

import io
import json
import os
import pathlib
import re
import socket
import sys
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода

from indexgap import cite, cli, i18n
from indexgap import integrations as integ

ROOT = pathlib.Path(__file__).resolve().parent.parent
SECRET = "sk-Lumenly+test/SECRET=value-0123456789"
FIVE = ("BRAVE_API_KEY", "ANTHROPIC_API_KEY", "BAIDU_PUSH_TOKEN",
        "YANDEX_WEBMASTER_TOKEN", "CLOUDFLARE_API_TOKEN")


def all_variables() -> list:
    names = set(FIVE) | {"YANDEX_FOLDER_ID"}
    for item in integ.entries(env={}):
        names.update(item["env"])
        names.update(item["extra_env"])
    return sorted(names)


def clean_env(**set_):
    env = {name: "" for name in all_variables()}
    env.update(set_)
    return env


class FakeResponse:
    def __init__(self, body, status=200):
        self.body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.status = status

    def read(self, *_):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class Opener:
    """Подмена urlopen: запоминает запросы и отвечает заданным."""

    def __init__(self, reply):
        self.reply = reply
        self.requests = []

    def __call__(self, request, timeout=None):
        self.requests.append((request, timeout))
        if isinstance(self.reply, BaseException):
            raise self.reply
        return FakeResponse(self.reply)


def item_named(name, env):
    return next(i for i in integ.entries(env=env) if i["name"] == name)


class TestRegistry(unittest.TestCase):
    def test_data_file_has_source_date_and_the_five_new_services(self):
        data = json.loads((ROOT / "indexgap" / "data" / "integrations.json")
                          .read_text(encoding="utf-8"))
        self.assertTrue(data["source"])
        self.assertRegex(data["date"], r"^\d{4}-\d{2}-\d{2}$")
        variables = {v for row in data["integrations"] for v in row["env"]}
        for name in FIVE:
            self.assertIn(name, variables)
        for row in data["integrations"]:
            for field in ("name", "env", "host", "docs_url", "what_for", "free_check", "date"):
                self.assertIn(field, row, row.get("name"))
            self.assertTrue(row["docs_url"].startswith("https://"), row["name"])

    def test_the_data_file_ships_with_the_package(self):
        self.assertIn('"data/*.json"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertIn("indexgap/data", (ROOT / "MANIFEST.in").read_text(encoding="utf-8"))

    def test_every_cite_provider_is_listed(self):
        names = {i["name"] for i in integ.entries(env={})}
        self.assertTrue(set(cite.PROVIDERS) <= names)

    def test_a_new_cite_provider_appears_by_itself(self):
        extra = {"lumenly": {"title": "Lumenly AI", "env": ("LUMENLY_API_KEY",),
                             "url": "https://api.lumenly.example/v1/ask", "model": "m"}}
        with mock.patch.dict(cite.PROVIDERS, extra):
            item = item_named("lumenly", {"LUMENLY_API_KEY": "k"})
        self.assertEqual(item["host"], "api.lumenly.example")
        self.assertTrue(item["configured"])
        self.assertIsNone(item["free_check"])

    def test_a_service_that_cite_also_reads_is_listed_once(self):
        """После слияния Brave станет провайдером cite: строка одна, а не две."""
        extra = {"brave": {"title": "Brave", "env": ("BRAVE_API_KEY",),
                           "url": "https://api.search.brave.com/res/v1/web/search"}}
        with mock.patch.dict(cite.PROVIDERS, extra):
            items = integ.entries(env={})
        rows = [i for i in items if "BRAVE_API_KEY" in i["env"]]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["kind"], "cite")
        self.assertIn("brave.com", rows[0]["docs_url"])

    def test_a_broken_data_file_is_an_empty_registry(self):
        self.assertEqual(integ.load_registry("/nonexistent/integrations.json"),
                         {"cite": {}, "integrations": []})


class TestListing(unittest.TestCase):
    def run_cli(self, argv, env):
        out = io.StringIO()
        with mock.patch.dict(os.environ, env), \
                mock.patch.object(sys, "stdout", out), \
                mock.patch.object(sys, "stderr", out), \
                mock.patch("urllib.request.urlopen",
                           side_effect=AssertionError("сеть без --send")):
            code = cli.main(argv)
        return code, out.getvalue()

    def test_no_network_and_counts(self):
        code, out = self.run_cli(["integrations"], clean_env(OPENAI_API_KEY=SECRET))
        self.assertEqual(code, 0)
        total = sum(1 for i in integ.entries(env={}) if i["env"])
        self.assertIn(f"Подключено: 1 из {total}.", out)
        self.assertIn("задана: OPENAI_API_KEY", out)
        self.assertIn("не задана: BRAVE_API_KEY", out)
        self.assertIn("https://api-dashboard.search.brave.com/app/keys", out)
        self.assertIn("без неё:", out)
        self.assertNotIn(SECRET, out)

    def test_the_key_is_not_printed_even_partly(self):
        code, out = self.run_cli(["integrations"], clean_env(OPENAI_API_KEY=SECRET))
        for piece in (SECRET[:6], SECRET[-6:], "SECRET"):
            self.assertNotIn(piece, out)

    def test_json(self):
        code, out = self.run_cli(["integrations", "--json"],
                                 clean_env(CLOUDFLARE_API_TOKEN=SECRET))
        data = json.loads(out)
        self.assertFalse(data["checked"])
        self.assertEqual(data["configured"], 1)
        cf = next(i for i in data["integrations"] if i["name"] == "cloudflare")
        self.assertTrue(cf["configured"])
        self.assertEqual(cf["set"], "CLOUDFLARE_API_TOKEN")
        self.assertNotIn(SECRET, out)

    def test_yandex_without_folder_says_so(self):
        code, out = self.run_cli(["integrations"], clean_env(YANDEX_API_KEY=SECRET))
        self.assertIn("нужна ещё: YANDEX_FOLDER_ID", out)

    def test_english_output_has_no_russian(self):
        try:
            code, out = self.run_cli(["integrations", "--lang", "en"],
                                     clean_env(OPENAI_API_KEY=SECRET))
        finally:
            i18n.set_lang("ru")
        self.assertEqual(code, 0)
        self.assertFalse(re.search(r"[А-Яа-яЁё]", out), out[:400])
        self.assertIn("Connected: 1 of", out)


class TestProbe(unittest.TestCase):
    def test_success(self):
        env = clean_env(OPENAI_API_KEY=SECRET)
        opener = Opener({"object": "list", "data": [{"id": "m"}]})
        result = integ.probe(item_named("openai", env), env, opener)
        self.assertEqual(result["status"], "ok")
        request, timeout = opener.requests[0]
        self.assertEqual(request.full_url, "https://api.openai.com/v1/models")
        self.assertEqual(request.get_method(), "GET")
        self.assertEqual(request.get_header("Authorization"), f"Bearer {SECRET}")
        self.assertLessEqual(timeout, 15)

    def test_auth_styles_follow_the_registry(self):
        env = clean_env(ANTHROPIC_API_KEY=SECRET, YANDEX_WEBMASTER_TOKEN=SECRET,
                        GEMINI_API_KEY=SECRET, YANDEX_API_KEY=SECRET,
                        YANDEX_FOLDER_ID="b1gfolder")
        opener = Opener({"data": [], "models": [], "user_id": 1})
        integ.probe(item_named("claude", env), env, opener)
        integ.probe(item_named("yandex-webmaster", env), env, opener)
        integ.probe(item_named("gemini", env), env, opener)
        integ.probe(item_named("yandex", env), env, opener)
        anthropic, webmaster, gemini, yandex = [r for r, _ in opener.requests]
        self.assertEqual(anthropic.get_header("X-api-key"), SECRET)
        self.assertEqual(anthropic.get_header("Anthropic-version"), "2026-10-21")
        self.assertEqual(webmaster.get_header("Authorization"), f"OAuth {SECRET}")
        self.assertEqual(gemini.get_header("X-goog-api-key"), SECRET)
        self.assertNotIn(SECRET, gemini.full_url)
        self.assertEqual(yandex.get_header("Authorization"), f"Api-Key {SECRET}")
        self.assertEqual(yandex.get_header("X-project"), "b1gfolder")

    def test_401_means_rejected(self):
        env = clean_env(MISTRAL_API_KEY=SECRET)
        error = urllib.error.HTTPError("https://api.mistral.ai/v1/models", 401,
                                       "Unauthorized", {}, io.BytesIO(b"{}"))
        result = integ.probe(item_named("mistral", env), env, Opener(error))
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(result["code"], 401)
        self.assertIn("ключ отклонён (401)", result["advice"])

    def test_timeout_means_network(self):
        env = clean_env(DEEPSEEK_API_KEY=SECRET)
        result = integ.probe(item_named("deepseek", env), env,
                             Opener(socket.timeout("timed out")), timeout=3)
        self.assertEqual(result["status"], "network")
        self.assertIn("api.deepseek.com", result["advice"])
        self.assertIn("таймаут 3 с", result["advice"])

    def test_unexpected_json_is_unknown(self):
        env = clean_env(XAI_API_KEY=SECRET)
        result = integ.probe(item_named("xai", env), env, Opener({"hello": "world"}))
        self.assertEqual(result["status"], "unknown")
        result = integ.probe(item_named("xai", env), env, Opener(b"<html>"))
        self.assertEqual(result["status"], "unknown")

    def test_500_is_unknown_and_429_is_limited(self):
        env = clean_env(OPENAI_API_KEY=SECRET)
        for code, status in ((500, "unknown"), (429, "limited")):
            error = urllib.error.HTTPError("u", code, "x", {}, io.BytesIO(b""))
            self.assertEqual(integ.probe(item_named("openai", env), env,
                                         Opener(error))["status"], status)

    def test_missing_key_sends_nothing(self):
        env = clean_env()
        opener = Opener({"data": []})
        result = integ.probe(item_named("openai", env), env, opener)
        self.assertEqual(result["status"], "not_set")
        self.assertEqual(opener.requests, [])

    def test_paid_only_is_skipped_with_a_hint(self):
        env = clean_env(ZHIPUAI_API_KEY=SECRET, BRAVE_API_KEY=SECRET)
        opener = Opener({"data": []})
        glm = integ.probe(item_named("glm", env), env, opener)
        brave = integ.probe(item_named("brave", env), env, opener)
        self.assertEqual(opener.requests, [])
        self.assertEqual(glm["status"], "skipped_paid")
        self.assertIn("cite --provider glm", glm["hint"])
        self.assertIn("--runs 1", glm["hint"])
        self.assertEqual(brave["status"], "skipped_paid")

    def test_yandex_without_folder_is_skipped(self):
        env = clean_env(YANDEX_API_KEY=SECRET)
        opener = Opener({"data": []})
        result = integ.probe(item_named("yandex", env), env, opener)
        self.assertEqual(result["status"], "skipped_env")
        self.assertIn("YANDEX_FOLDER_ID", result["advice"])
        self.assertEqual(opener.requests, [])


class TestSend(unittest.TestCase):
    def run_cli(self, argv, env, opener):
        out = io.StringIO()
        with mock.patch.dict(os.environ, env), \
                mock.patch.object(sys, "stdout", out), \
                mock.patch.object(sys, "stderr", out), \
                mock.patch("urllib.request.urlopen", opener):
            code = cli.main(argv)
        return code, out.getvalue()

    def test_only_configured_and_free_ones_are_called(self):
        opener = Opener({"data": []})
        code, out = self.run_cli(["integrations", "--send"],
                                 clean_env(OPENAI_API_KEY=SECRET, ARK_API_KEY=SECRET), opener)
        self.assertEqual(code, 0)
        hosts = sorted(r.host for r, _ in opener.requests)
        # OpenAI и реестр IndexNow (без ключа); Doubao — только платно, пропущен.
        self.assertEqual(hosts, ["api.openai.com", "www.indexnow.org"])
        self.assertIn("OK ключ принят", out)
        self.assertIn("проверить одним платным вопросом: indexgap cite --provider doubao", out)

    def test_errors_do_not_break_the_command(self):
        code, out = self.run_cli(["integrations", "--send"],
                                 clean_env(OPENAI_API_KEY=SECRET),
                                 Opener(OSError("down")))
        self.assertEqual(code, 0)
        self.assertIn("нет связи с api.openai.com", out)
        code, out = self.run_cli(["integrations", "--send"],
                                 clean_env(OPENAI_API_KEY=SECRET), Opener(RuntimeError("boom")))
        self.assertEqual(code, 0)
        self.assertIn("неожиданный ответ (RuntimeError)", out)

    def test_the_key_does_not_leak_through_an_error(self):
        """Сервер или прокси вернул ключ в тексте ошибки — печатается ***."""
        for reply in (urllib.error.URLError(f"bad header Bearer {SECRET}"),
                      OSError(f"proxy said {SECRET} and %s" % SECRET.replace("+", "%2B")
                              .replace("/", "%2F").replace("=", "%3D"))):
            for argv in (["integrations", "--send"], ["integrations", "--send", "--json"]):
                code, out = self.run_cli(argv, clean_env(OPENAI_API_KEY=SECRET), Opener(reply))
                self.assertEqual(code, 0)
                self.assertNotIn(SECRET, out)
                self.assertNotIn("SECRET", out)
                self.assertIn(integ.MASK, out)

    def test_json_carries_the_check(self):
        code, out = self.run_cli(["integrations", "--send", "--json"],
                                 clean_env(OPENAI_API_KEY=SECRET), Opener({"data": []}))
        data = json.loads(out)
        self.assertTrue(data["checked"])
        openai = next(i for i in data["integrations"] if i["name"] == "openai")
        self.assertEqual(openai["check"]["status"], "ok")
        perplexity = next(i for i in data["integrations"] if i["name"] == "perplexity")
        self.assertEqual(perplexity["check"]["status"], "not_set")


class TestMask(unittest.TestCase):
    def test_mask_replaces_plain_and_url_encoded_forms(self):
        text = f"a {SECRET} b " + SECRET.replace("+", "%2B").replace("/", "%2F") \
            .replace("=", "%3D")
        self.assertNotIn("SECRET", integ.mask(text, [SECRET]))

    def test_empty_secret_masks_nothing(self):
        self.assertEqual(integ.mask("abc", ["", None]), "abc")


class TestHints(unittest.TestCase):
    def test_cite_without_keys_points_to_integrations(self):
        out = io.StringIO()
        with mock.patch.dict(os.environ, clean_env()), \
                mock.patch.object(sys, "stdout", out), \
                mock.patch.object(sys, "stderr", out):
            code = cli.main(["cite", "--domain", "example.com", "--prompt", "вопрос"])
        self.assertEqual(code, 2)
        self.assertIn("indexgap integrations", out.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=2)
