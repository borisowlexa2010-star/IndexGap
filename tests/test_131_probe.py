# -*- coding: utf-8 -*-
"""
1.31, `doctor --probe-bots`: главная глазами браузера и ботов ИИ.

Сеть — только по флагу: без него запросов нет вовсе, а в тестах ответы
подменены. Отказ (403/429/503), заголовок `cf-mitigated` и страница «Just a
moment…» — это отказ боту, если браузер при этом прошёл. Оговорка про IP
стоит в консоли, JSON и HTML всегда: CDN узнаёт настоящих ботов по адресу, и
подставленный User-Agent ошибается в обе стороны.
"""

import email.message
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

import language  # noqa: F401  — закрепляет русский язык вывода
from indexgap import cli, crawlers

SITE = "https://lumenly.example"
PAGE = "<html><head><title>{0}</title></head><body>{0}</body></html>"


def fake(table):
    """fetch(url, agent) по таблице {имя бота: ответ}; ответ — (код, заголовки, title) или исключение."""
    names = {agent: name for name, agent in crawlers.PROBE_AGENTS}
    names[crawlers.PROBE_BROWSER] = "browser"
    calls = []

    def fetch(url, agent):
        name = names[agent]
        calls.append((url, name))
        answer = table.get(name, (200, {}, "Lumenly"))
        if isinstance(answer, Exception):
            raise answer
        status, headers, title = answer
        return status, headers, PAGE.format(title)
    fetch.calls = calls
    return fetch


class TestProbe(unittest.TestCase):
    def test_verdicts(self):
        fetch = fake({
            "OAI-SearchBot": (403, {"CF-Mitigated": "challenge"}, "Lumenly"),
            "ClaudeBot": (200, {}, "Just a moment..."),
            "PerplexityBot": (429, {}, "Too many requests"),
            "ChatGPT-User": (301, {}, "Moved"),
            "Claude-User": OSError("connection reset"),
        })
        result = crawlers.probe_bots(SITE, fetch=fetch)
        verdict = {b["name"]: b["verdict"] for b in result["bots"]}
        # 1.33: проверяются все боты с документированным User-Agent из bots.json;
        # кому таблица ничего не подставила, тот отвечает как браузер.
        self.assertEqual({k: verdict[k] for k in ("OAI-SearchBot", "ClaudeBot", "PerplexityBot",
                                                  "ChatGPT-User", "Claude-User", "bingbot")},
                         {"OAI-SearchBot": "blocked", "ClaudeBot": "blocked",
                          "PerplexityBot": "blocked", "ChatGPT-User": "differs",
                          "Claude-User": "no-answer", "bingbot": "same"})
        self.assertEqual({v for k, v in verdict.items()
                          if k not in ("OAI-SearchBot", "ClaudeBot", "PerplexityBot",
                                       "ChatGPT-User", "Claude-User")}, {"same"})
        rows = {b["name"]: b for b in result["bots"]}
        self.assertTrue(rows["OAI-SearchBot"]["challenge"])
        self.assertTrue(rows["ClaudeBot"]["challenge"])
        self.assertFalse(rows["PerplexityBot"]["challenge"])
        self.assertEqual(result["blocked"], ["OAI-SearchBot", "ClaudeBot", "PerplexityBot"])
        self.assertEqual(result["url"], SITE + "/")
        self.assertIn("по IP", result["caveat"])
        self.assertIn("--logs", result["caveat"])

    def test_robots_only_names_are_not_probed(self):
        fetch = fake({})
        crawlers.probe_bots(SITE, fetch=fetch)
        probed = {name for _, name in fetch.calls}
        self.assertTrue({"browser", "OAI-SearchBot", "ChatGPT-User", "PerplexityBot",
                         "ClaudeBot", "Claude-User", "bingbot"} <= probed)
        self.assertEqual(probed, {"browser"} | {name for name, _ in crawlers.PROBE_AGENTS})
        self.assertFalse(probed & set(crawlers.ROBOTS_ONLY))

    def test_browser_refused_too_is_inconclusive(self):
        everyone = {name: (503, {}, "Just a moment...") for name, _ in crawlers.PROBE_AGENTS}
        everyone["browser"] = (503, {}, "Just a moment...")
        result = crawlers.probe_bots(SITE, fetch=fake(everyone))
        self.assertEqual({b["verdict"] for b in result["bots"]}, {"inconclusive"})
        self.assertEqual(result["blocked"], [])

    def test_error_status_still_reads_the_challenge_page(self):
        message = email.message.Message()
        message["cf-mitigated"] = "challenge"
        error = urllib.error.HTTPError(SITE + "/", 403, "Forbidden", message,
                                       io.BytesIO(PAGE.format("Just a moment...").encode()))
        with mock.patch("urllib.request.urlopen", side_effect=error) as opened:
            status, headers, body = crawlers._fetch_as(SITE + "/", "ClaudeBot/1.0")
        self.assertEqual(status, 403)
        self.assertEqual(headers.get("cf-mitigated"), "challenge")
        self.assertIn("Just a moment", body)
        self.assertEqual(opened.call_args[0][0].get_header("User-agent"), "ClaudeBot/1.0")


class TestDoctorFlag(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-131probe-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        os.makedirs(os.path.join(self.dir, "site"))
        with open(os.path.join(self.dir, "site", "index.html"), "w", encoding="utf-8") as fh:
            fh.write("<!doctype html><html lang=en><head><title>Lumenly</title></head>"
                     "<body><main><h1>Lumenly</h1><p>A tool for small teams.</p></main>"
                     "</body></html>")
        with open(os.path.join(self.dir, "sitemap.xml"), "w", encoding="utf-8") as fh:
            fh.write('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                     f"<url><loc>{SITE}/</loc></url></urlset>")
        self.out = os.path.join(self.dir, "out", "d.html")

    def run_doctor(self, *extra, fetch=None):
        argv = ["doctor", os.path.join(self.dir, "site"), *extra, "--out", self.out]
        with mock.patch.object(crawlers, "_fetch_as", fetch or fake({})) as patched, \
                mock.patch.object(sys, "stdout", io.StringIO()) as printed:
            try:
                code = cli.main(argv)
            except SystemExit as exc:
                code = exc.code
        return code, printed.getvalue(), patched

    def data(self):
        with open(self.out[:-5] + ".json", encoding="utf-8") as fh:
            return json.load(fh)

    def test_console_json_and_html(self):
        fetch = fake({"OAI-SearchBot": (403, {"cf-mitigated": "challenge"}, "Just a moment...")})
        code, out, _ = self.run_doctor("--site", SITE, "--probe-bots", fetch=fetch)
        self.assertEqual(code, 0)
        self.assertIn("Главная по User-Agent", out)
        self.assertRegex(out, r"! OAI-SearchBot\s+403 проверка браузера")
        self.assertIn("по IP", out)
        probe = self.data()["bot_probe"]
        self.assertEqual(probe["blocked"], ["OAI-SearchBot"])
        self.assertIn("по IP", probe["caveat"])
        with open(self.out, encoding="utf-8") as fh:
            page = fh.read()
        self.assertIn("Главная по User-Agent", page)
        self.assertIn("OAI-SearchBot", page)
        self.assertIn("по IP", page)

    def test_no_flag_no_network(self):
        code, out, patched = self.run_doctor("--site", SITE, "--sitemap",
                                             os.path.join(self.dir, "sitemap.xml"),
                                             fetch=mock.Mock(side_effect=AssertionError))
        self.assertEqual(code, 0)
        patched.assert_not_called()
        self.assertIsNone(self.data()["bot_probe"])
        self.assertNotIn("User-Agent", out)

    def test_needs_a_site(self):
        code, out, patched = self.run_doctor("--probe-bots",
                                             fetch=mock.Mock(side_effect=AssertionError))
        self.assertNotEqual(code, 0)
        patched.assert_not_called()


if __name__ == "__main__":
    unittest.main()
