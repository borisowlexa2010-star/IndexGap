# -*- coding: utf-8 -*-
"""
1.33, Cloudflare 2025–2026.

* `Content-Signal` в robots.txt (Content Signals Policy, сентябрь 2025;
  поле `use` — с 2026): разбор по группам User-agent, находки
  `content-signal-blocks-ai-answers` (ai-input=no) и
  `content-signal-blocks-search` (search=no), ai-train=no и use= — заметки.
  Бот, которого Disallow уже закрыл, второй раз не называется.
* `doctor --probe-robots`: robots.txt хоста против сборки, Cloudflare по
  заголовкам, его управляемый блок, предупреждение о краулерах смешанного
  назначения. Сеть — только по флагу, в тестах ответ подменён.
* Logpush `http_requests`: поля и все форматы `EdgeStartTimestamp`.
"""

import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import language  # noqa: F401  — закрепляет русский язык вывода
from helpers import needs_repo_files
from indexgap import aeo, cli, crawlers, i18n, repair

SITE = "https://lumenly.example"

# Управляемый robots.txt в том виде, в каком его показывает документация
# Cloudflare (bots/additional-configurations/managed-robots-txt): блок Cloudflare
# стоит перед файлом сайта.
MANAGED_BLOCK = """\
# As a condition of accessing this website, you agree to abide by the
# following content signals:
# ai-train: training or fine-tuning AI models.

# BEGIN Cloudflare Managed content

User-Agent: *
Content-signal: search=yes, ai-train=no, use=reference
Allow: /

User-agent: Amazonbot
Disallow: /

User-agent: ClaudeBot
Disallow: /

User-agent: GPTBot
Disallow: /

# END Cloudflare Managed Content
"""
OWN = """\
User-agent: *
Disallow: /lp
Disallow: /feedback

Sitemap: https://lumenly.example/sitemap.xml
"""


def codes(issues):
    return [(level, code) for level, _where, code, _msg in issues]


def signal_issues(text):
    robots = aeo.parse_robots(text)
    return [i for i in aeo.check_robots(robots) if i[2].startswith("content-signal")]


class TestParse(unittest.TestCase):
    def test_managed_robots(self):
        robots = aeo.parse_robots(MANAGED_BLOCK + OWN)
        self.assertEqual(robots["signals"],
                         {"*": {"search": "yes", "ai-train": "no", "use": "reference"}})
        # Две группы `*` сливаются, как у Google: правила сайта никуда не делись.
        self.assertEqual(robots["rules"]["*"]["disallow"], ["/lp", "/feedback"])
        self.assertEqual(robots["sitemaps"], ["https://lumenly.example/sitemap.xml"])
        # search=yes, ai-train=no — настройка по умолчанию: находок нет.
        self.assertEqual(signal_issues(MANAGED_BLOCK + OWN), [])

    def test_value_syntax(self):
        self.assertEqual(aeo.parse_content_signal(" Search = YES ,ai-input=no,, junk "),
                         {"search": "yes", "ai-input": "no"})
        self.assertEqual(aeo.parse_content_signal(""), {})

    def test_signal_belongs_to_its_group(self):
        robots = aeo.parse_robots("User-agent: GPTBot\nUser-agent: CCBot\n"
                                  "Content-Signal: ai-train=no\nDisallow: /x\n\n"
                                  "User-agent: *\nAllow: /\n")
        self.assertEqual(robots["signals"], {"gptbot": {"ai-train": "no"},
                                             "ccbot": {"ai-train": "no"}})
        # Строка сигнала закрывает перечисление агентов, как любая директива.
        self.assertEqual(robots["rules"]["gptbot"]["disallow"], ["/x"])

    def test_signal_before_any_group_is_ignored(self):
        robots = aeo.parse_robots("Content-Signal: ai-input=no\nUser-agent: *\nAllow: /\n")
        self.assertEqual(robots["signals"], {})

    def test_read_robots_file(self):
        folder = tempfile.mkdtemp(prefix="indexgap-133cf-")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "robots.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(MANAGED_BLOCK)
        self.assertEqual(aeo.read_robots(path)["signals"]["*"]["use"], "reference")


class TestFindings(unittest.TestCase):
    def test_ai_input_no_for_everyone(self):
        found = signal_issues("User-agent: *\nContent-Signal: search=yes, ai-input=no\n"
                              "Allow: /\n")
        self.assertEqual(codes(found), [("critical", "content-signal-blocks-ai-answers")])
        self.assertIn("ai-input=no", found[0][3])
        self.assertIn("User-agent: *", found[0][3])

    def test_ai_input_no_for_ai_search_bot_is_critical(self):
        found = signal_issues("User-agent: OAI-SearchBot\nContent-Signal: ai-input=no\n"
                              "Allow: /\n")
        self.assertEqual(codes(found), [("critical", "content-signal-blocks-ai-answers")])
        self.assertIn("oai-searchbot", found[0][3])

    def test_ai_input_no_for_assistant_is_warning(self):
        found = signal_issues("User-agent: ChatGPT-User\nContent-Signal: ai-input=no\n"
                              "Allow: /\n")
        self.assertEqual(codes(found), [("warning", "content-signal-blocks-ai-answers")])

    def test_not_doubled_with_ai_crawler_blocked(self):
        robots = aeo.parse_robots("User-agent: OAI-SearchBot\nContent-Signal: ai-input=no\n"
                                  "Disallow: /\n")
        got = codes(aeo.check_robots(robots))
        self.assertIn(("critical", "ai-crawler-blocked"), got)
        self.assertNotIn("content-signal-blocks-ai-answers", [c for _l, c in got])

    def test_not_doubled_with_site_closed(self):
        robots = aeo.parse_robots("User-agent: *\nContent-Signal: ai-input=no, search=no\n"
                                  "Disallow: /\n")
        got = [c for _l, c in codes(aeo.check_robots(robots))]
        self.assertIn("robots-blocks-all", got)
        self.assertFalse([c for c in got if c.startswith("content-signal")])

    def test_unknown_agent_is_not_reported(self):
        self.assertEqual(signal_issues("User-agent: SomeScraper\nContent-Signal: ai-input=no, "
                                       "search=no\nAllow: /\n"), [])

    def test_search_no(self):
        found = signal_issues("User-agent: *\nContent-Signal: search=no, ai-train=no\nAllow: /\n")
        self.assertEqual(codes(found), [("critical", "content-signal-blocks-search")])
        found = signal_issues("User-agent: Applebot\nContent-Signal: search=no\nAllow: /\n")
        self.assertEqual(codes(found), [("warning", "content-signal-blocks-search")])
        found = signal_issues("User-agent: Googlebot\nContent-Signal: search=no\nAllow: /\n")
        self.assertEqual(codes(found), [("critical", "content-signal-blocks-search")])

    def test_ai_train_no_is_a_note_not_a_finding(self):
        robots = aeo.parse_robots("User-agent: *\nContent-Signal: search=yes, ai-train=no\n"
                                  "Allow: /\n")
        self.assertEqual(signal_issues("User-agent: *\nContent-Signal: ai-train=no\n"), [])
        notes = aeo.content_signal_notes(robots)
        self.assertEqual(len(notes), 1)
        self.assertIn("ai-train=no", notes[0])

    def test_use_is_a_note(self):
        robots = aeo.parse_robots("User-agent: *\nContent-Signal: use=immediate\n")
        notes = aeo.content_signal_notes(robots)
        self.assertEqual(len(notes), 1)
        self.assertIn("*: use=immediate", notes[0])
        self.assertIn("испытывает", notes[0])
        self.assertEqual(aeo.content_signal_notes({"found": True, "rules": {}}), [])

    def test_fix_and_site_level(self):
        for code in ("content-signal-blocks-search", "content-signal-blocks-ai-answers"):
            self.assertIn(code, repair.FIX)
            self.assertIn(code, repair.SITE_LEVEL)
            self.assertIn(code, cli.AEO_CODES)

    @needs_repo_files("docs")
    def test_docs_pages(self):
        for code in ("content-signal-blocks-search", "content-signal-blocks-ai-answers"):
            self.assertTrue(os.path.isfile(os.path.join(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                "docs", "checks", code + ".html")))


def run(*argv, robots_fetch=None):
    fetch = robots_fetch or mock.Mock(side_effect=AssertionError("сеть без флага"))
    with mock.patch.object(crawlers, "_fetch_robots", fetch) as patched, \
            mock.patch.object(sys, "stdout", io.StringIO()) as printed:
        try:
            code = cli.main(list(argv))
        except SystemExit as exc:
            code = exc.code
    return code, printed.getvalue(), patched


class Site(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-133cf-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.write("site/index.html",
                   "<!doctype html><html lang=en><head><title>Lumenly</title></head>"
                   "<body><main><h1>Lumenly</h1><p>A tool for small teams that keeps the "
                   "work of a team in one place.</p></main></body></html>")
        self.write("site/robots.txt", OWN)
        self.write("sitemap.xml", '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                                  f"<url><loc>{SITE}/</loc></url></urlset>")

    def path(self, *parts):
        return os.path.join(self.dir, *parts)

    def write(self, rel, text):
        target = self.path(*rel.split("/"))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(text)

    def load(self, rel):
        with open(self.path(*rel.split("/")), encoding="utf-8") as fh:
            return json.load(fh)


class TestCheck(Site):
    def test_check_reports_signals_and_notes(self):
        self.write("site/robots.txt", "User-agent: *\nContent-Signal: search=yes, ai-input=no, "
                                      "ai-train=no\nAllow: /\n\nSitemap: " + SITE + "/sitemap.xml\n")
        code, out, patched = run("check", self.path("site"), "--site", SITE,
                                 "--out", self.path("out", "r.html"))
        patched.assert_not_called()
        data = self.load("out/r.json")
        found = [(i["level"], i["code"]) for i in data["issues"]
                 if i["code"].startswith("content-signal")]
        self.assertEqual(found, [("critical", "content-signal-blocks-ai-answers")])
        self.assertEqual(data["robots"]["signals"]["*"]["ai-input"], "no")
        self.assertIn("ai-train=no", out)


def answer(body, headers=None, status=200):
    def fetch(url):
        fetch.urls.append(url)
        return status, headers or {}, body
    fetch.urls = []
    return fetch


CF = {"Server": "cloudflare", "CF-RAY": "8f00000000000000-AMS"}


class TestProbeRobots(Site):
    def doctor(self, *extra, fetch=None):
        return run("doctor", self.path("site"), "--site", SITE, *extra,
                   "--out", self.path("out", "d.html"), robots_fetch=fetch)

    def test_managed_block_behind_cloudflare(self):
        fetch = answer(MANAGED_BLOCK + OWN, CF)
        code, out, _ = self.doctor("--probe-robots", fetch=fetch)
        self.assertEqual(code, 0, out)
        self.assertEqual(fetch.urls, [SITE + "/robots.txt"])
        self.assertIn("robots.txt на сайте", out)
        self.assertIn("Сайт отдаёт Cloudflare (server: cloudflare, cf-ray)", out)
        self.assertIn("BEGIN Cloudflare Managed content", out)
        self.assertIn("+ content-signal: search=yes, ai-train=no, use=reference", out)
        self.assertIn("+ user-agent: GPTBot", out)
        self.assertIn("смешанного", out)
        self.assertIn("Googlebot", out)
        probe = self.load("out/d.json")["robots_probe"]
        self.assertTrue(probe["cloudflare"] and probe["managed"] and probe["training_blocked"])
        self.assertFalse(probe["same"])
        self.assertEqual(probe["removed"], [])
        self.assertEqual(probe["issues"], [])
        self.assertTrue(any("ai-train=no" in n for n in probe["notes"]))
        self.assertEqual(probe["added"][:3], ["user-agent: *", "content-signal: search=yes, "
                                              "ai-train=no, use=reference", "allow: /"])
        self.assertTrue(probe["summary"])
        # В заметки разбор не дублируется: у него свой раздел в консоли и в HTML.
        self.assertFalse(any("смешанного" in n for n in self.load("out/d.json")["notes"]))
        self.assertEqual(out.count("смешанного"), 1)
        with open(self.path("out", "d.html"), encoding="utf-8") as fh:
            page = fh.read()
        self.assertIn("robots.txt на сайте", page)
        self.assertIn("BEGIN Cloudflare Managed content", page)
        self.assertIn("+ content-signal: search=yes", page)
        self.assertIn("смешанного", page)

    def test_same_file_without_cloudflare(self):
        code, out, _ = self.doctor("--probe-robots", fetch=answer(OWN, {"Server": "nginx"}))
        self.assertEqual(code, 0, out)
        self.assertIn("совпадает с robots.txt сборки", out)
        self.assertNotIn("Cloudflare", out)
        probe = self.load("out/d.json")["robots_probe"]
        self.assertTrue(probe["same"])
        self.assertFalse(probe["cloudflare"])
        self.assertEqual(probe["warning"], "")

    def test_live_ai_input_no(self):
        live = "User-agent: *\nContent-Signal: search=yes, ai-input=no\nAllow: /\n"
        code, out, _ = self.doctor("--probe-robots", fetch=answer(live, CF))
        self.assertEqual(code, 0, out)
        self.assertIn("[content-signal-blocks-ai-answers]", out)
        probe = self.load("out/d.json")["robots_probe"]
        self.assertEqual([i[2] for i in probe["issues"]], ["content-signal-blocks-ai-answers"])
        # Обучение не запрещено — про смешанные краулеры молчим.
        self.assertEqual(probe["warning"], "")
        self.assertIn("disallow: /lp", probe["removed"])

    def test_training_disallow_without_signal_still_warns(self):
        live = "User-agent: CCBot\nDisallow: /\n\n" + OWN
        self.doctor("--probe-robots", fetch=answer(live, CF))
        probe = self.load("out/d.json")["robots_probe"]
        self.assertTrue(probe["training_blocked"])
        self.assertTrue(probe["warning"])

    def test_error_status_and_no_answer(self):
        code, out, _ = self.doctor("--probe-robots", fetch=answer("", CF, status=503))
        self.assertEqual(code, 0, out)
        self.assertIn("ответил 503", out)
        code, out, _ = self.doctor("--probe-robots",
                                   fetch=mock.Mock(side_effect=OSError("timed out")))
        self.assertEqual(code, 0, out)
        self.assertIn("нет ответа: timed out", out)

    def test_no_flag_no_network(self):
        code, out, patched = self.doctor("--sitemap", self.path("sitemap.xml"))
        self.assertEqual(code, 0, out)
        patched.assert_not_called()
        self.assertIsNone(self.load("out/d.json")["robots_probe"])

    def test_needs_a_site(self):
        # Без строки Sitemap адрес сайта не угадать — --site обязателен.
        self.write("site/robots.txt", "User-agent: *\nAllow: /\n")
        code, _out, patched = run("doctor", self.path("site"), "--probe-robots",
                                  "--out", self.path("out", "d.html"))
        self.assertNotEqual(code, 0)
        patched.assert_not_called()

    def test_english(self):
        os.environ["INDEXGAP_LANG"] = "en"
        i18n.set_lang("en")

        def russian():
            os.environ["INDEXGAP_LANG"] = "ru"
            i18n.set_lang("ru")
        self.addCleanup(russian)
        code, out, _ = self.doctor("--probe-robots", fetch=answer(MANAGED_BLOCK + OWN, CF))
        self.assertEqual(code, 0, out)
        self.assertIn("The site is served by Cloudflare", out)
        self.assertIn("mixed-purpose crawlers", out)

    def test_real_fetch_reads_error_answer(self):
        import urllib.error
        error = urllib.error.HTTPError(SITE + "/robots.txt", 404, "Not Found",
                                       {"Server": "cloudflare"}, io.BytesIO(b""))
        with mock.patch("urllib.request.urlopen", side_effect=error):
            status, headers, body = crawlers._fetch_robots(SITE + "/robots.txt")
        self.assertEqual((status, headers.get("Server"), body), (404, "cloudflare", ""))


# Запись Logpush `http_requests` с полями из документации Cloudflare.
LOGPUSH = {
    "ClientIP": "203.0.113.7", "ClientRequestHost": "lumenly.example",
    "ClientRequestMethod": "GET", "ClientRequestURI": "/pricing/?ref=x",
    "ClientRequestUserAgent": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; "
                              "compatible; OAI-SearchBot/1.0; +https://openai.com/searchbot)",
    "ClientRequestReferer": "https://chatgpt.com/", "EdgeResponseStatus": 200,
    "EdgeStartTimestamp": 1771372321123456789, "RayID": "8f00000000000000",
    "BotScore": 1,
}


class TestLogpush(unittest.TestCase):
    def test_fields(self):
        hit = crawlers.parse_line(json.dumps(LOGPUSH))
        self.assertEqual(hit["target"], "/pricing/?ref=x")
        self.assertEqual(hit["host"], "lumenly.example")
        self.assertEqual(hit["status"], 200)
        self.assertEqual(hit["method"], "GET")
        self.assertEqual(hit["ip"], "203.0.113.7")
        self.assertIn("OAI-SearchBot", hit["ua"])
        self.assertEqual(hit["referer"], "https://chatgpt.com/")
        self.assertEqual(hit["time"], "2026-02-17T23:52:01Z")

    def test_every_timestamp_format(self):
        # unixnano (API), unix, rfc3339 (панель), rfc3339ms, rfc3339ns; и строкой.
        for value in (1771372321123456789, 1771372321, "1771372321", 1771372321123,
                      "2026-02-17T23:52:01Z", "2026-02-17T23:52:01.123Z",
                      "2026-02-17T23:52:01.123456789Z", "2026-02-18T02:52:01+03:00"):
            record = dict(LOGPUSH, EdgeStartTimestamp=value)
            self.assertEqual(crawlers.parse_line(json.dumps(record))["time"],
                             "2026-02-17T23:52:01Z", value)
        for junk in ("yesterday", "", None, 0, True):
            self.assertEqual(crawlers.log_time(junk), "", junk)

    def test_combined_line_time_and_referer(self):
        line = ('203.0.113.7 - - [17/Feb/2026:23:52:01 +0000] "GET /a/ HTTP/1.1" 200 512 '
                '"https://chatgpt.com/" "Mozilla/5.0 (compatible; OAI-SearchBot/1.0)"')
        hit = crawlers.parse_line(line)
        self.assertEqual(hit["time"], "2026-02-17T23:52:01Z")
        self.assertEqual(hit["referer"], "https://chatgpt.com/")
        self.assertEqual(crawlers.parse_line(line.replace('"https://chatgpt.com/"', '"-"'))
                         ["referer"], "")

    def test_read_logs_period(self):
        folder = tempfile.mkdtemp(prefix="indexgap-133cf-")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "logpush.json")
        with open(path, "w", encoding="utf-8") as fh:
            for stamp in ("2026-02-18T08:00:00Z", "2026-02-17T23:52:01Z", "2026-02-18T01:00:00Z"):
                fh.write(json.dumps(dict(LOGPUSH, EdgeStartTimestamp=stamp)) + "\n")
        logs = crawlers.read_logs([path], site=SITE)
        self.assertEqual(logs["bot_hits"], 3)
        self.assertEqual(logs["period"], {"first": "2026-02-17T23:52:01Z",
                                          "last": "2026-02-18T08:00:00Z"})
        self.assertIn("OAI-SearchBot", logs["bots"])

    def test_doctor_prints_period(self):
        folder = tempfile.mkdtemp(prefix="indexgap-133cf-")
        self.addCleanup(shutil.rmtree, folder, True)
        os.makedirs(os.path.join(folder, "site"))
        with open(os.path.join(folder, "site", "index.html"), "w", encoding="utf-8") as fh:
            fh.write("<!doctype html><html lang=en><head><title>Lumenly</title></head>"
                     "<body><h1>Lumenly</h1></body></html>")
        log = os.path.join(folder, "logpush.json")
        with open(log, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(dict(LOGPUSH, ClientRequestURI="/")) + "\n")
        code, out, _ = run("doctor", os.path.join(folder, "site"), "--site", SITE,
                           "--logs", log, "--out", os.path.join(folder, "d.html"))
        self.assertEqual(code, 0, out)
        self.assertIn("период лога: 2026-02-17 23:52 — 2026-02-17 23:52 (UTC)", out)

    def test_403_note_names_the_cloudflare_setting(self):
        source = open(crawlers.__file__, encoding="utf-8").read()
        self.assertNotIn("блокирует ИИ-ботов по умолчанию", source)
        self.assertIn("AI Crawl Control", source)


if __name__ == "__main__":
    unittest.main()
