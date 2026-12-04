# -*- coding: utf-8 -*-
"""
2.0 (пункты 4 и 5 «Engines»): реестр ботов и импорт визитов.

* `indexgap/data/bots.json` — у каждого бота индекс, страница поставщика и
  дата сверки; непроверенное помечено, xAI не узнаётся, пока своей страницы нет.
* `doctor --probe-bots` — все боты с документированным User-Agent; отказ
  только боту — находка `bot-blocked-cdn`.
* `indexgap crawlers --import cloudflare|ahrefs-bot|raw` — общие строки
  date, bot, url, status; визиты по индексам за 30 дней; `ai-never-crawled`.

Сеть в тестах выключена (`nonetwork`), ответы сайта подменены.
"""

import csv
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — русский вывод и запрет сети
from helpers import run

from indexgap import checks, crawl_import, crawlers, i18n, refdata, repair, report

SITE = "https://lumenly.example"
PAGE = "<html><head><title>{0}</title></head><body>{0}</body></html>"
UA = {
    "perplexity": "Mozilla/5.0 (compatible; PerplexityBot/1.0; +https://perplexity.ai/perplexitybot)",
    "chatgpt": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; ChatGPT-User/1.0; "
               "+https://openai.com/bot",
    "gptbot": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; GPTBot/1.4; "
              "+https://openai.com/gptbot",
    "google": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; Googlebot/2.1; "
              "+http://www.google.com/bot.html) Chrome/131.0.0.0 Safari/537.36",
    "human": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Firefox/133.0",
}


# ── реестр ───────────────────────────────────────────────────────────────────

class TestRegistry(unittest.TestCase):
    def test_every_bot_has_index_source_and_check_date(self):
        data = refdata.load("bots.json")
        self.assertTrue(data["source"])
        self.assertRegex(data["date"], r"^\d{4}-\d{2}-\d{2}$")
        names = set()
        for bot in data["bots"]:
            with self.subTest(bot=bot["name"]):
                self.assertNotIn(bot["name"], names)
                names.add(bot["name"])
                self.assertTrue(bot["index"])
                self.assertIn("source_url", bot)
                self.assertIn(bot["purpose"], crawlers.PURPOSE_TITLE)
                self.assertIn(bot["checked"], ("official-page", "official-page-search",
                                               "not-verified"))
                if bot["checked"] == "not-verified":
                    self.assertIsNone(bot["verified_at"])
                else:
                    self.assertRegex(bot["verified_at"], r"^\d{4}-\d{2}-\d{2}$")
                    self.assertTrue(bot["source_url"].startswith("https://"))
                if bot.get("token"):
                    self.assertEqual(bot["token"], bot["token"].lower())

    def test_spec_bots_are_present_with_their_index(self):
        expected = {
            "Applebot": "apple", "Applebot-Extended": "apple", "PerplexityBot": "perplexity",
            "Perplexity-User": "perplexity", "meta-externalagent": "meta",
            "meta-externalfetcher": "meta", "DuckDuckBot": "duckduckgo",
            "DuckAssistBot": "duckduckgo", "MojeekBot": "mojeek", "Qwantbot": "staan",
            "Yeti": "naver", "SeznamBot": "seznam", "Baiduspider": "baidu",
            "YandexBot": "yandex", "YandexAdditional": "yandex", "Googlebot": "google",
            "bingbot": "bing", "GPTBot": "openai", "ClaudeBot": "anthropic",
            "MistralAI-User": "mistral",
        }
        for name, index in expected.items():
            self.assertEqual(crawlers.index_of(name), index, name)
        self.assertEqual(crawlers.index_of("NoSuchBot"), "")

    def test_applebot_extended_is_robots_only(self):
        self.assertIn("Applebot-Extended", crawlers.ROBOTS_ONLY)
        self.assertNotIn("applebot-extended", {t for t, *_ in crawlers.BOTS})
        # Applebot-Extended в логе — это Applebot: подстрока ловит обоих.
        self.assertEqual(crawlers.identify("Applebot/0.1")[0], "Applebot")

    def test_xai_is_not_recognised_without_a_vendor_page(self):
        data = refdata.load("bots.json")
        self.assertEqual([u["index"] for u in data["unverified"]], ["xai"])
        self.assertNotIn("xai", set(crawlers.INDEX.values()))
        self.assertEqual(crawlers.identify("Mozilla/5.0 (compatible; GrokBot/1.0)"), ())
        self.assertEqual(data["no_bot"][0]["index"], "brave")

    def test_new_bots_are_identified_in_logs(self):
        cases = {
            "Mozilla/5.0 (compatible; DuckDuckBot-Https/1.1; https://duckduckgo.com/duckduckbot)":
                ("DuckDuckBot", "search"),
            "DuckAssistBot/1.2; (+http://duckduckgo.com/duckassistbot.html)":
                ("DuckAssistBot", "ai-user"),
            "Mozilla/5.0 (compatible; Qwantbot/1.0_123; +https://help.qwant.com/bot/)":
                ("Qwantbot", "search"),
            "Mozilla/5.0 (compatible; SeznamBot/4.0; +https://o-seznam.cz/)":
                ("SeznamBot", "search"),
            "Mozilla/5.0 (compatible; Yeti/1.1; +https://naver.me/spd)": ("Yeti", "search"),
            "Mozilla/5.0 (compatible; MojeekBot/0.11; +https://www.mojeek.com/bot.html)":
                ("MojeekBot", "search"),
            UA["perplexity"]: ("PerplexityBot", "ai-search"),
        }
        for ua, (name, purpose) in cases.items():
            found = crawlers.identify(ua)
            self.assertEqual((found[0], found[2]), (name, purpose), ua)
        # «yeti» без версии в чужом тексте — не Naver.
        self.assertEqual(crawlers.identify("Mozilla/5.0 YetiBrowser"), ())

    def test_ranges_come_from_vendor_pages(self):
        self.assertEqual(crawlers.RANGES["PerplexityBot"],
                         "https://www.perplexity.ai/perplexitybot.json")
        self.assertEqual(crawlers.RANGES["Googlebot"],
                         "https://developers.google.com/static/crawling/ipranges/common-crawlers.json")
        self.assertEqual(crawlers.RANGES["DuckDuckBot"], "https://duckduckgo.com/duckduckbot.json")
        self.assertEqual(crawlers.RANGES["Applebot"],
                         "https://search.developer.apple.com/applebot.json")
        self.assertEqual(crawlers.RDNS["Applebot"], ("applebot.apple.com",))
        self.assertEqual(crawlers.RDNS["YandexBot"], ("yandex.ru", "yandex.net", "yandex.com"))

    def test_verify_with_new_ranges(self):
        logs = {"bots": {"DuckDuckBot": {"ips": {"20.191.45.212": 3, "203.0.113.9": 2}}}}
        fetched = []

        def fetch(url):
            fetched.append(url)
            return {"prefixes": [{"ipv4Prefix": "20.191.45.0/24"}]}
        result = crawlers.verify(logs, fetch=fetch, rdns=lambda ip, d: False)
        self.assertEqual(fetched, ["https://duckduckgo.com/duckduckbot.json"])
        self.assertEqual((result["DuckDuckBot"]["genuine"], result["DuckDuckBot"]["spoofed"]),
                         (1, 1))

    def test_registry_is_a_copy(self):
        rows = crawlers.registry()
        rows[0]["index"] = "changed"
        self.assertNotEqual(crawlers.registry()[0]["index"], "changed")


# ── doctor --probe-bots ──────────────────────────────────────────────────────

def fake(table):
    names = {agent: name for name, agent in crawlers.PROBE_AGENTS}
    names[crawlers.PROBE_BROWSER] = "browser"

    def fetch(url, agent):
        answer = table.get(names[agent], (200, {}, "Lumenly"))
        status, headers, title = answer
        return status, headers, PAGE.format(title)
    return fetch


class TestProbe(unittest.TestCase):
    def test_probe_covers_every_documented_user_agent(self):
        probed = {name for name, _ in crawlers.PROBE_AGENTS}
        documented = {b["name"] for b in crawlers.REGISTRY
                      if (b.get("user_agent") or b.get("probe_user_agent"))
                      and not b.get("robots_only")}
        self.assertEqual(probed, documented)
        for name, agent in crawlers.PROBE_AGENTS:
            self.assertEqual(crawlers.identify(agent)[0], name, agent)
        self.assertTrue({"GPTBot", "Googlebot", "Perplexity-User", "MistralAI-Index",
                         "meta-externalagent", "Baiduspider"} <= probed)
        self.assertFalse(probed & set(crawlers.ROBOTS_ONLY))

    def test_rows_carry_index(self):
        result = crawlers.probe_bots(SITE, fetch=fake({}))
        rows = {b["name"]: b for b in result["bots"]}
        self.assertEqual(rows["Googlebot"]["index"], "google")
        self.assertEqual(rows["PerplexityBot"]["index"], "perplexity")

    def test_blocked_issues(self):
        probe = crawlers.probe_bots(SITE, fetch=fake({
            "PerplexityBot": (403, {"cf-mitigated": "challenge"}, "Just a moment..."),
            "GPTBot": (403, {}, "Forbidden"),
            "Googlebot": (200, {}, "Lumenly"),
        }))
        issues = crawlers.blocked_issues(probe)
        by_text = {i[3].split(" ")[0]: i for i in issues}
        self.assertEqual(set(by_text), {"PerplexityBot", "GPTBot"})
        self.assertEqual(by_text["PerplexityBot"][:3], ("warning", SITE + "/", "bot-blocked-cdn"))
        self.assertIn("индекс perplexity", by_text["PerplexityBot"][3])
        self.assertIn("проверка браузера", by_text["PerplexityBot"][3])
        self.assertEqual(by_text["GPTBot"][0], "info")
        self.assertIn("обучения", by_text["GPTBot"][3])

    def test_browser_refused_no_finding(self):
        everyone = {name: (403, {}, "Forbidden") for name, _ in crawlers.PROBE_AGENTS}
        everyone["browser"] = (403, {}, "Forbidden")
        probe = crawlers.probe_bots(SITE, fetch=fake(everyone))
        self.assertEqual(crawlers.blocked_issues(probe), [])
        self.assertEqual(crawlers.blocked_issues(None), [])

    def test_finding_is_registered(self):
        for code in ("bot-blocked-cdn", "ai-never-crawled"):
            self.assertIn(code, repair.FIX)
            self.assertIn(code, checks.CODE_WEIGHT)
            self.assertIn(code, report.CODE_HELP)
        self.assertIn("bot-blocked-cdn", repair.SITE_LEVEL)

    def test_doctor_writes_the_finding(self):
        tmp = tempfile.mkdtemp(prefix="indexgap-133bots-")
        self.addCleanup(shutil.rmtree, tmp, True)
        os.makedirs(os.path.join(tmp, "site"))
        with open(os.path.join(tmp, "site", "index.html"), "w", encoding="utf-8") as fh:
            fh.write("<!doctype html><html lang=en><head><title>Lumenly</title></head>"
                     "<body><main><h1>Lumenly</h1><p>A tool for small teams.</p></main>"
                     "</body></html>")
        out = os.path.join(tmp, "out", "d.html")
        fetch = fake({"OAI-SearchBot": (403, {"cf-mitigated": "challenge"}, "Just a moment...")})
        with mock.patch.object(crawlers, "_fetch_as", fetch):
            code, printed = run("doctor", os.path.join(tmp, "site"), "--site", SITE,
                                "--probe-bots", "--out", out)
        self.assertEqual(code, 0)
        with open(out[:-5] + ".json", encoding="utf-8") as fh:
            data = json.load(fh)
        codes = [i for i in data["issues"] if i["code"] == "bot-blocked-cdn"]
        self.assertEqual(len(codes), 1)
        self.assertEqual(codes[0]["level"], "warning")
        self.assertIn("OAI-SearchBot", codes[0]["message"])


# ── импорт визитов ───────────────────────────────────────────────────────────

class TestDates(unittest.TestCase):
    def test_formats(self):
        self.assertEqual(crawl_import.to_date(1764806400000000000), "2025-12-04")  # unixnano
        self.assertEqual(crawl_import.to_date(1764806400), "2025-12-04")           # unix
        self.assertEqual(crawl_import.to_date("1764806400000"), "2025-12-04")      # мс
        self.assertEqual(crawl_import.to_date("2026-11-20T10:00:00Z"), "2026-11-20")
        self.assertEqual(crawl_import.to_date("20/Nov/2026:13:55:36 +0000"), "2026-11-20")
        for bad in ("", None, "вчера", "2026-13-40", True, "31/Feb/2026:00:00:00 +0000"):
            self.assertEqual(crawl_import.to_date(bad), "", bad)


class ImportCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-133import-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def write(self, name, text):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def sitemap(self, *paths):
        urls = "".join(f"<url><loc>{SITE}{p}</loc></url>" for p in paths)
        return self.write("sitemap.xml", '<urlset xmlns="http://www.sitemaps.org/schemas/'
                                         f'sitemap/0.9">{urls}</urlset>')


def cf(when, uri, ua, status=200, method="GET", host="lumenly.example"):
    return json.dumps({"EdgeStartTimestamp": when, "ClientRequestHost": host,
                       "ClientRequestURI": uri, "ClientRequestUserAgent": ua,
                       "EdgeResponseStatus": status, "ClientRequestMethod": method})


class TestCloudflare(ImportCase):
    def test_rows(self):
        path = self.write("cf.json", "\n".join([
            cf(1764806400000000000, "/pricing/?ref=x", UA["perplexity"]),
            cf("2025-12-03T08:00:00Z", "/", UA["google"], 304),
            cf(1764720000, "/", UA["human"]),
            cf(1764720000, "/form", UA["chatgpt"], method="POST"),
            "not json",
        ]) + "\n")
        data = crawl_import.read("cloudflare", [path])
        rows = data["rows"]
        self.assertEqual([(r["date"], r["bot"], r["url"], r["status"], r["index"]) for r in rows],
                         [("2025-12-04", "PerplexityBot", SITE + "/pricing/?ref=x", 200,
                           "perplexity"),
                          ("2025-12-03", "Googlebot", SITE + "/", 304, "google")])
        self.assertEqual(data["files"][0]["unread"], 1)
        self.assertEqual(data["files"][0]["skipped"], 1)

    def test_missing_fields_are_named(self):
        path = self.write("cf.json", json.dumps({"EdgeStartTimestamp": 1, "ClientIP": "x"}) + "\n")
        with self.assertRaises(crawl_import.SourceError) as caught:
            crawl_import.read("cloudflare", [path])
        self.assertIn("ClientRequestUserAgent", str(caught.exception))
        self.assertIn("field_names", str(caught.exception))

    def test_path_field_and_site_fallback(self):
        path = self.write("cf.json", json.dumps({
            "EdgeStartTimestamp": "2026-11-01T00:00:00Z", "ClientRequestPath": "/a/",
            "ClientRequestUserAgent": UA["gptbot"], "EdgeResponseStatus": 200}) + "\n")
        rows = crawl_import.read("cloudflare", [path], site=SITE + "/en/")["rows"]
        self.assertEqual(rows[0]["url"], SITE + "/a/")

    def test_no_bots_at_all(self):
        path = self.write("cf.json", cf(1764720000, "/", UA["human"]) + "\n")
        with self.assertRaises(crawl_import.SourceError):
            crawl_import.read("cloudflare", [path])


AHREFS = {"stats": [
    {"bot_name": "PerplexityBot", "bot_category": "AI search", "count": 7,
     "last_event_time": "2026-11-30T12:00:00Z", "page": SITE + "/pricing/"},
    {"bot_name": "GPTBot (spoofed)", "bot_category": "Spoofed Bot", "count": 5,
     "last_event_time": "2026-11-30T12:00:00Z", "page": SITE + "/"},
    {"bot_name": "Googlebot", "bot_category": "Search engine", "count": 3,
     "last_event_time": "2026-10-01T00:00:00Z", "page": SITE + "/"},
    {"bot_name": "SomeOtherBot", "bot_category": "SEO", "count": 2,
     "last_event_time": "2026-11-30T12:00:00Z", "page": SITE + "/"},
]}


class TestAhrefs(ImportCase):
    def test_json(self):
        path = self.write("ahrefs.json", json.dumps(AHREFS))
        data = crawl_import.read("ahrefs-bot", [path])
        self.assertEqual([(r["bot"], r["visits"], r["status"], r["date"]) for r in data["rows"]],
                         [("PerplexityBot", 7, "", "2026-11-30"), ("Googlebot", 3, "", "2026-10-01")])
        self.assertEqual(data["spoofed"], 5)
        self.assertEqual(data["files"][0]["unknown_bots"], {"SomeOtherBot": 2})

    def test_csv_output(self):
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=["bot_name", "bot_category", "count",
                                                 "last_event_time", "page"])
        writer.writeheader()
        writer.writerows(AHREFS["stats"])
        path = self.write("ahrefs.csv", buf.getvalue())
        rows = crawl_import.read("ahrefs-bot", [path])["rows"]
        self.assertEqual([r["bot"] for r in rows], ["PerplexityBot", "Googlebot"])

    def test_interface_export_is_not_guessed(self):
        path = self.write("ui.csv", "Crawler,URL,Hits\nGPTBot,/,3\n")
        with self.assertRaises(crawl_import.SourceError) as caught:
            crawl_import.read("ahrefs-bot", [path])
        self.assertIn("bot_name", str(caught.exception))
        path = self.write("bad.json", json.dumps({"data": []}))
        with self.assertRaises(crawl_import.SourceError):
            crawl_import.read("ahrefs-bot", [path])


class TestRaw(ImportCase):
    def test_access_log_and_common_csv_round_trip(self):
        log = self.write("access.log", "\n".join([
            f'203.0.113.5 - - [20/Nov/2026:13:55:36 +0000] "GET /a/ HTTP/1.1" 200 512 "-" '
            f'"{UA["chatgpt"]}"',
            f'203.0.113.6 - - [21/Nov/2026:10:00:00 +0000] "GET /b/ HTTP/1.1" 403 12 "-" '
            f'"{UA["perplexity"]}"',
            f'203.0.113.7 - - [21/Nov/2026:10:00:00 +0000] "GET / HTTP/1.1" 200 12 "-" '
            f'"{UA["human"]}"',
        ]) + "\n")
        rows = crawl_import.read("raw", [log], site=SITE)["rows"]
        self.assertEqual([(r["date"], r["bot"], r["url"], r["status"]) for r in rows],
                         [("2026-11-20", "ChatGPT-User", SITE + "/a/", 200),
                          ("2026-11-21", "PerplexityBot", SITE + "/b/", 403)])
        out = os.path.join(self.dir, "rows", "common.csv")
        crawl_import.write_csv(rows, out)
        with open(out, encoding="utf-8") as fh:
            self.assertEqual(fh.readline().strip(), "date,bot,url,status,index,visits")
        again = crawl_import.read("raw", [out])["rows"]
        self.assertEqual(again, rows)

    def test_unknown_format(self):
        with self.assertRaises(crawl_import.SourceError):
            crawl_import.read("splunk", [])
        path = self.write("junk.txt", "hello\nworld\n")
        with self.assertRaises(crawl_import.SourceError):
            crawl_import.read("raw", [path])
        with self.assertRaises(crawl_import.SourceError):
            crawl_import.read("raw", [os.path.join(self.dir, "missing.log")])


def row(date, bot, path, status=200, visits=1):
    return {"date": date, "bot": bot, "url": SITE + path, "status": status,
            "index": crawlers.index_of(bot), "visits": visits}


class TestReport(unittest.TestCase):
    def test_window_by_index(self):
        rows = [row("2026-11-30", "Googlebot", "/", visits=4),
                row("2026-11-01", "Googlebot", "/a/"),
                row("2026-10-31", "Googlebot", "/old/"),          # за окном 30 дней
                row("2026-11-15", "PerplexityBot", "/a/", 403),
                row("", "bingbot", "/")]
        result = crawl_import.report(rows)
        self.assertEqual((result["start"], result["end"]), ("2026-11-01", "2026-11-30"))
        by = {r["index"]: r for r in result["indexes"]}
        self.assertEqual((by["google"]["visits"], by["google"]["pages"]), (5, 2))
        self.assertEqual(by["perplexity"]["errors"], 1)
        self.assertEqual(result["undated_visits"], 1)
        self.assertIn("bing", result["no_visits"])
        self.assertNotIn("google", result["no_visits"])
        self.assertIsNone(result["ai_never_crawled"])
        self.assertEqual(crawl_import.report(rows, days=1)["start"], "2026-11-30")

    def test_ai_never_crawled(self):
        rows = [row("2026-11-30", "Claude-SearchBot", "/a/"),
                row("2026-11-30", "PerplexityBot", "/b/", 403),     # ошибка — не получена
                row("2026-11-30", "GPTBot", "/c/"),                 # обучение не считается
                row("2026-11-30", "Googlebot", "/d/"),
                row("2026-11-30", "ChatGPT-User", "/e", 304)]       # 304 — получена
        pages = [SITE + p for p in ("/a/", "/b/", "/c/", "/d/", "/e/")]
        result = crawl_import.report(rows, pages)
        self.assertEqual(result["ai_never_crawled"], [SITE + "/b/", SITE + "/c/", SITE + "/d/"])
        self.assertEqual({i[2] for i in result["issues"]}, {"ai-never-crawled"})
        self.assertEqual({i[0] for i in result["issues"]}, {"info"})


class TestCommand(ImportCase):
    def test_cloudflare_with_sitemap_out_and_json(self):
        path = self.write("cf.json", "\n".join([
            cf("2026-11-30T08:00:00Z", "/pricing/", UA["perplexity"]),
            cf("2026-11-29T08:00:00Z", "/", UA["google"]),
        ]) + "\n")
        sitemap = self.sitemap("/", "/pricing/", "/about/")
        out = os.path.join(self.dir, "rows.csv")
        report_json = os.path.join(self.dir, "crawlers.json")
        code, printed = run("crawlers", "--import", "cloudflare", path, "--sitemap", sitemap,
                            "--out", out, "--json", report_json)
        self.assertEqual(code, 0, printed)
        self.assertIn("Визиты по индексам за 30 дн.: 2026-11-01 — 2026-11-30", printed)
        self.assertRegex(printed, r"perplexity\s+1 визит")
        self.assertIn("ai-never-crawled  " + SITE + "/about/", printed)
        self.assertIn("Нет визитов:", printed)
        with open(report_json, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["format"], "cloudflare")
        self.assertEqual(data["pages_from"], "sitemap")
        self.assertEqual(data["ai_never_crawled"], [SITE + "/", SITE + "/about/"])
        self.assertEqual({i["code"] for i in data["issues"]}, {"ai-never-crawled"})
        with open(out, encoding="utf-8") as fh:
            self.assertEqual(len(list(csv.DictReader(fh))), 2)

    def test_build_root_needs_site(self):
        path = self.write("cf.json", cf("2026-11-30T08:00:00Z", "/", UA["google"]) + "\n")
        code, _ = run("crawlers", "--import", "cloudflare", path, "--root", self.dir)
        self.assertNotEqual(code, 0)

    def test_build_root_pages(self):
        site = os.path.join(self.dir, "site")
        os.makedirs(os.path.join(site, "a"))
        for rel in ("index.html", os.path.join("a", "index.html")):
            with open(os.path.join(site, rel), "w", encoding="utf-8") as fh:
                fh.write("<!doctype html><html lang=en><head><title>Lumenly</title></head>"
                         "<body><h1>Lumenly</h1><p>Text.</p></body></html>")
        path = self.write("cf.json", cf("2026-11-30T08:00:00Z", "/a/", UA["chatgpt"]) + "\n")
        code, printed = run("crawlers", "--import", "cloudflare", path, "--root", site,
                            "--site", SITE)
        self.assertEqual(code, 0, printed)
        self.assertIn("1 из 2 страниц (сборка)", printed)
        self.assertIn("ai-never-crawled  " + SITE + "/", printed)

    def test_ahrefs_note_and_no_pages(self):
        path = self.write("ahrefs.json", json.dumps(AHREFS))
        code, printed = run("crawlers", "--import", "ahrefs-bot", path)
        self.assertEqual(code, 0)
        self.assertIn("spoofed", printed)
        self.assertIn("кода ответа в ней нет", printed)
        self.assertIn("Список страниц не задан", printed)

    def test_bad_days(self):
        path = self.write("cf.json", cf("2026-11-30T08:00:00Z", "/", UA["google"]) + "\n")
        code, _ = run("crawlers", "--import", "cloudflare", path, "--days", "0")
        self.assertNotEqual(code, 0)

    def test_english_output_has_no_cyrillic(self):
        path = self.write("cf.json", cf("2026-11-30T08:00:00Z", "/", UA["perplexity"]) + "\n")
        sitemap = self.sitemap("/", "/about/")
        try:
            code, printed = run("--lang", "en", "crawlers", "--import", "cloudflare", path,
                                "--sitemap", sitemap)
        finally:
            os.environ["INDEXGAP_LANG"] = "ru"
            i18n.set_lang("ru")
        self.assertEqual(code, 0)
        self.assertIn("Visits by index", printed)
        self.assertIsNone(re.search(r"[А-Яа-яЁё]", printed), printed)


if __name__ == "__main__":
    unittest.main()
