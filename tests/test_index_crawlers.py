# -*- coding: utf-8 -*-
"""
Краулеры и боты: реестр, логи, проба главной, Cloudflare.

Собрано из:
- test_crawlers.py — ИИ-краулеры по логам сервера и цитирования в воронке.
- test_131_probe.py — 1.31, `doctor --probe-bots`: главная глазами браузера и ботов ИИ.
- test_133_bots.py — 2.0 (пункты 4 и 5 «Engines»): реестр ботов и импорт визитов.
- test_133_cloudflare.py — 1.33, Cloudflare 2025–2026.
"""

import csv
import email.message
import gzip
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода
from helpers import page, run, needs_repo_files

from indexgap import (
    cite, cli, core, crawlers, doctor, checks, crawl_import, i18n, refdata, repair, report,
    aeo,
)
from indexgap.core import SourceError


# ============================================================================
# test_crawlers.py
#
# ИИ-краулеры по логам сервера и цитирования в воронке.
#
# Логи — единственные точные данные о том, видит ли сайт ИИ-поиск: панели,
# как у Google, у ChatGPT и Perplexity нет. Ошибиться здесь легко в двух
# местах: смешать обучающих ботов с поисковыми (GPTBot не делает страницу
# источником ответа, OAI-SearchBot делает) и принять 403 от CDN за «бот не
# приходил».
# ============================================================================


SITE = "https://example.com"
UA = {
    "search": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; OAI-SearchBot/1.0; +https://openai.com/searchbot",
    "train": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; GPTBot/1.2; +https://openai.com/gptbot",
    "user": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; ChatGPT-User/1.0; +https://openai.com/bot",
    "pplx": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; PerplexityBot/1.0; +https://perplexity.ai/perplexitybot)",
    "claude": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; Claude-SearchBot/1.0; +Claude-SearchBot@anthropic.com)",
    "google": "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
    "human": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/605.1.15 Safari/605.1.15",
}


def combined(path, ua, status=200, method="GET"):
    return (f'203.0.113.7 - - [02/Nov/2026:10:00:00 +0000] "{method} {path} HTTP/1.1" '
            f'{status} 512 "-" "{ua}"')


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-ai-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def path(self, name):
        return os.path.join(self.dir, name)

    def log(self, lines, name="access.log"):
        with open(self.path(name), "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        return self.path(name)

    def site(self, sections):
        root = self.path("site")
        for name, count in sections.items():
            for i in range(count):
                d = os.path.join(root, name, f"p{i}")
                os.makedirs(d, exist_ok=True)
                with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as fh:
                    fh.write(page(f"{name} {i}"))
        with open(os.path.join(root, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(page("главная"))
        pages, _ = core.load_pages(root, SITE)
        return root, pages


class TestWhoIsWho(unittest.TestCase):
    def test_each_bot_has_its_purpose(self):
        self.assertEqual(crawlers.identify(UA["search"])[2], crawlers.AI_SEARCH)
        self.assertEqual(crawlers.identify(UA["train"])[2], crawlers.TRAINING)
        self.assertEqual(crawlers.identify(UA["user"])[2], crawlers.AI_USER)
        self.assertEqual(crawlers.identify(UA["claude"])[2], crawlers.AI_SEARCH)
        self.assertEqual(crawlers.identify(UA["google"])[2], crawlers.SEARCH)
        self.assertEqual(crawlers.identify(UA["human"]), ())

    def test_a_longer_name_is_not_taken_for_a_shorter_one(self):
        """`Claude-SearchBot` содержит `claude`, но это не ClaudeBot для обучения."""
        self.assertEqual(crawlers.identify(UA["claude"])[0], "Claude-SearchBot")
        self.assertEqual(crawlers.identify("Mozilla/5.0 (compatible; ClaudeBot/1.0)")[0],
                         "ClaudeBot")

    def test_combined_and_json_lines_are_read(self):
        hit = crawlers.parse_line(combined("/a/?x=1", UA["search"], 304))
        self.assertEqual((hit["target"], hit["status"], hit["method"]), ("/a/?x=1", 304, "GET"))
        cf = crawlers.parse_line(json.dumps({
            "ClientRequestURI": "/b/", "ClientRequestHost": "example.com",
            "ClientRequestUserAgent": UA["user"], "EdgeResponseStatus": 200,
            "ClientRequestMethod": "GET"}))
        self.assertEqual((cf["target"], cf["host"], cf["status"]), ("/b/", "example.com", 200))
        nested = crawlers.parse_line(json.dumps({
            "request": {"path": "/c/", "userAgent": UA["pplx"]}, "status": 403}))
        self.assertEqual((nested["target"], nested["status"]), ("/c/", 403))

    def test_garbage_lines_are_skipped_not_crashed(self):
        for line in ("", "nonsense", "{not json", "[]", '{"url": "/a/"}', "1.2.3.4 - - [x] bad"):
            self.assertEqual(crawlers.parse_line(line), {}, line)


class TestReadLogs(Case):
    def test_pages_assets_and_robots_are_told_apart(self):
        path = self.log([combined("/a/", UA["search"]), combined("/app.js", UA["search"]),
                         combined("/img/x.webp", UA["search"]), combined("/robots.txt", UA["search"]),
                         combined("/b.html", UA["search"]), combined("/c/", UA["search"], method="POST")])
        bot = crawlers.read_logs([path], SITE)["bots"]["OAI-SearchBot"]
        self.assertEqual(bot["robots_txt"], 1)
        self.assertEqual(sorted(p["url"] for p in bot["pages"].values()),
                         [SITE + "/a/", SITE + "/b.html"])

    def test_gzip_is_read(self):
        path = self.path("access.log.gz")
        with gzip.open(path, "wt", encoding="utf-8") as fh:
            fh.write(combined("/a/", UA["user"]) + "\n")
        self.assertIn("ChatGPT-User", crawlers.read_logs([path], SITE)["bots"])

    def test_a_log_without_bots_is_explained(self):
        path = self.log([combined("/a/", UA["human"])])
        with self.assertRaises(SourceError) as caught:
            crawlers.read_logs([path], SITE)
        self.assertIn("ни одного известного бота", str(caught.exception))

    def test_a_missing_log_is_a_message(self):
        with self.assertRaises(SourceError):
            crawlers.read_logs([self.path("nope.log")], SITE)

    def test_encoded_and_plain_cyrillic_paths_are_one_page(self):
        path = self.log([combined("/%D0%B2%D0%B8%D0%B7%D0%B0/", UA["search"]),
                         combined("/виза/", UA["user"])])
        bots = crawlers.read_logs([path], SITE)["bots"]
        keys = set(bots["OAI-SearchBot"]["pages"]) | set(bots["ChatGPT-User"]["pages"])
        self.assertEqual(len(keys), 1)


class TestCoverage(Case):
    def test_training_bots_do_not_count_as_ai_search(self):
        _, pages = self.site({"a": 3})
        path = self.log([combined(f"/a/p{i}/", UA["train"]) for i in range(3)]
                        + [combined("/a/p0/", UA["search"])])
        got = crawlers.coverage(pages, crawlers.read_logs([path], SITE))
        self.assertEqual(got["ai_fetched_count"], 1)
        self.assertEqual(len(got["ai_not_fetched"]), 3)       # главная и две страницы

    def test_mass_403_is_named_as_a_cdn_block(self):
        """Cloudflare режет ИИ-ботов по умолчанию — это не «бот не приходил»."""
        _, pages = self.site({"a": 6})
        path = self.log([combined(f"/a/p{i}/", UA["pplx"], 403) for i in range(6)])
        got = crawlers.coverage(pages, crawlers.read_logs([path], SITE))
        self.assertTrue(any("PerplexityBot" in n and "CDN" in n for n in got["notes"]))
        self.assertEqual(len([e for e in got["errors"] if e["bot"] == "PerplexityBot"]), 6)

    def test_an_error_once_and_success_later_is_not_an_error(self):
        _, pages = self.site({"a": 2})
        path = self.log([combined("/a/p0/", UA["search"], 503), combined("/a/p0/", UA["search"])])
        got = crawlers.coverage(pages, crawlers.read_logs([path], SITE))
        self.assertEqual(got["errors"], [])

    def test_no_ai_search_at_all_is_said_aloud(self):
        _, pages = self.site({"a": 2})
        path = self.log([combined("/a/p0/", UA["google"])])
        got = crawlers.coverage(pages, crawlers.read_logs([path], SITE))
        self.assertTrue(any("невидим" in n for n in got["notes"]))

    def test_the_spoofing_caveat_is_always_there(self):
        _, pages = self.site({"a": 2})
        path = self.log([combined("/a/p0/", UA["search"])])
        got = crawlers.coverage(pages, crawlers.read_logs([path], SITE))
        self.assertTrue(any("User-Agent" in n for n in got["notes"]))

    def test_the_section_ai_search_skips_is_highlighted(self):
        _, pages = self.site({"rent": 20, "buy": 20})
        lines = [combined(f"/buy/p{i}/", UA["search"]) for i in range(20)]
        lines += [combined(f"/rent/p{i}/", UA["train"]) for i in range(20)]
        lines += [combined("/rent/p0/", UA["user"]), combined("/", UA["search"])]
        crawl = crawlers.coverage(pages, crawlers.read_logs([self.log(lines)], SITE))
        seg = doctor.ai_segments(pages, crawl)
        self.assertEqual([(h["segment"], h["lost"]) for h in seg["highlighted"]], [("/rent/", 19)])
        rent = next(r for r in seg["rows"] if r["segment"] == "/rent/")
        self.assertEqual(rent["ai_user"], 1)


class TestDoctor(Case):
    def run_cli(self, *argv):
        out = io.StringIO()
        with mock.patch.object(sys, "stdout", out):
            code = cli.main(list(argv))
        return code, out.getvalue()

    def test_logs_alone_are_enough_for_doctor(self):
        root, _ = self.site({"rent": 10, "buy": 10})
        lines = [combined(f"/buy/p{i}/", UA["search"]) for i in range(10)]
        lines += [combined(f"/rent/p{i}/", UA["pplx"], 403) for i in range(10)]
        report = self.path("r.html")
        code, out = self.run_cli("doctor", root, "--site", SITE, "--logs", self.log(lines),
                                 "--out", report)
        self.assertEqual(code, 0, out)
        self.assertIn("Открыто ИИ-поиском (по логам)", out)
        self.assertIn("PerplexityBot      403  на 10 стр.", out)
        with open(self.path("r.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["ai_segments"]["highlighted"][0]["segment"], "/rent/")
        with open(report, encoding="utf-8") as fh:
            self.assertIn("Боты по логам сервера", fh.read())

    def test_a_missing_log_flag_is_an_error_not_a_green_run(self):
        root, _ = self.site({"a": 2})
        code, _ = self.run_cli("doctor", root, "--site", SITE, "--logs", self.path("nope.log"),
                               "--out", self.path("r.html"))
        self.assertEqual(code, 2)

    def test_a_cite_measurement_joins_the_funnel(self):
        root, pages = self.site({"rent": 6, "buy": 6})
        sm = self.path("sitemap.xml")
        listed = [p.url for p in pages if "/rent/p5/" not in p.url]
        with open(sm, "w", encoding="utf-8") as fh:
            fh.write('<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                     + "".join(f"<url><loc>{u}</loc></url>" for u in listed) + "</urlset>")
        measured = self.path("cite.json")
        with open(measured, "w", encoding="utf-8") as fh:
            json.dump({"domain": "example.com", "runs": 3, "providers": ["perplexity"],
                       "results": [{"prompt": "q", "provider": "perplexity", "runs": 3,
                                    "cited": 2, "urls": [SITE + "/buy/p1/"],
                                    "url_hits": {SITE + "/buy/p1/": 2, SITE + "/rent/p5/": 1}}]},
                      fh)
        code, out = self.run_cli("doctor", root, "--site", SITE, "--sitemap", sm,
                                 "--cite", measured, "--out", self.path("r.html"))
        self.assertEqual(code, 0, out)
        self.assertIn("Цитируется: Perplexity (замер indexgap cite)", out)
        self.assertIn("Цитируется, но в sitemap нет (1)", out)
        with open(self.path("r.json"), encoding="utf-8") as fh:
            rows = json.load(fh)["segments"]["rows"]
        self.assertEqual({r["segment"]: r.get("cited") for r in rows}["/buy/"], 1)

    def test_an_old_measurement_without_url_hits_still_reads(self):
        path = self.path("old.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"results": [{"provider": "openai", "urls": [SITE + "/a/"]}]}, fh)
        self.assertEqual(cite.read_result(path)["cited"], {"cite-openai": {SITE + "/a/": 1}})

    def test_a_file_that_is_not_a_measurement_is_named(self):
        path = self.path("x.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"pages": 3}, fh)
        with self.assertRaises(SourceError):
            cite.read_result(path)


class TestCompare(Case):
    @staticmethod
    def measure(hits, competitors=(), runs=10, domain="example.com"):
        return {"domain": domain, "runs": runs, "providers": ["perplexity"], "results": [
            {"prompt": f"q{i}", "provider": "perplexity", "runs": runs, "cited": h,
             "urls": [f"{SITE}/a{i}/"] if h else [], "top_competitors": list(competitors)}
            for i, h in enumerate(hits)]}

    def test_fisher_matches_known_values(self):
        self.assertAlmostEqual(cite.fisher_p(0, 3, 3, 3), 0.1, places=6)
        self.assertAlmostEqual(cite.fisher_p(0, 3, 2, 3), 0.4, places=6)
        self.assertEqual(cite.fisher_p(5, 10, 5, 10), 1.0)
        self.assertEqual(cite.fisher_p(0, 0, 1, 3), 1.0)
        self.assertLess(cite.fisher_p(0, 30, 12, 30), 0.001)

    def test_a_small_wobble_is_noise(self):
        """1 из 3 → 2 из 3 — это не рост, и отчёт не должен называть его ростом."""
        diff = cite.compare(self.measure([2], runs=3), self.measure([1], runs=3))
        self.assertFalse(diff["rows"][0]["notable"])
        self.assertFalse(diff["providers"][0]["notable"])

    def test_a_real_shift_is_notable(self):
        diff = cite.compare(self.measure([6, 7, 1, 2]), self.measure([0, 1, 0, 2]))
        self.assertTrue(diff["providers"][0]["notable"])
        self.assertEqual(sorted(r["prompt"] for r in diff["rows"] if r["notable"]), ["q0", "q1"])

    def test_new_and_removed_questions_are_not_compared(self):
        now = self.measure([1, 1])
        before = self.measure([1])
        before["results"][0]["prompt"] = "old"
        diff = cite.compare(now, before)
        self.assertEqual(diff["rows"], [])
        self.assertEqual(len(diff["only_now"]), 2)
        self.assertEqual(diff["only_before"], ["[perplexity] old"])

    def test_competitors_that_came_and_went(self):
        diff = cite.compare(self.measure([1], [("rival.com", 5), ("new.com", 2)]),
                            self.measure([1], [("rival.com", 5), ("old.com", 2)]))
        row = diff["providers"][0]
        self.assertEqual((row["competitors_new"], row["competitors_gone"]), (["new.com"], ["old.com"]))

    def test_different_domains_are_flagged(self):
        diff = cite.compare(self.measure([1]), self.measure([1], domain="other.com"))
        self.assertTrue(diff["domain_changed"])

    def test_compare_two_files_sends_nothing(self):
        old, new = self.path("old.json"), self.path("new.json")
        for path, data in ((old, self.measure([0, 1, 0, 2])), (new, self.measure([6, 7, 1, 2]))):
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh)
        out = io.StringIO()
        with mock.patch("urllib.request.urlopen") as opened, mock.patch.object(sys, "stdout", out):
            code = cli.main(["cite", "--baseline", old, "--against", new])
        self.assertEqual(code, 0, out.getvalue())
        opened.assert_not_called()
        self.assertIn("заметно", out.getvalue())

    def test_against_without_baseline_is_explained(self):
        new = self.path("new.json")
        with open(new, "w", encoding="utf-8") as fh:
            json.dump(self.measure([1]), fh)
        out = io.StringIO()
        with mock.patch.object(sys, "stdout", out):
            code = cli.main(["cite", "--against", new])
        self.assertEqual(code, 2)

    def test_a_fresh_measurement_records_how_often_each_url_was_cited(self):
        replies = [{"urls": [SITE + "/a/", SITE + "/a/"], "text": ""},
                   {"urls": [SITE + "/a/", SITE + "/b/"], "text": ""}]
        env = {"PERPLEXITY_API_KEY": "x"}
        with mock.patch.object(cite, "ask", side_effect=replies):
            got = cite.measure(["q"], "example.com", providers=["perplexity"], runs=2,
                               env=env, pause=0)
        self.assertEqual(got["results"][0]["url_hits"], {SITE + "/a/": 2, SITE + "/b/": 1})


# ============================================================================
# test_131_probe.py
#
# 1.31, `doctor --probe-bots`: главная глазами браузера и ботов ИИ.
#
# Сеть — только по флагу: без него запросов нет вовсе, а в тестах ответы
# подменены. Отказ (403/429/503), заголовок `cf-mitigated` и страница «Just a
# moment…» — это отказ боту, если браузер при этом прошёл. Оговорка про IP
# стоит в консоли, JSON и HTML всегда: CDN узнаёт настоящих ботов по адресу, и
# подставленный User-Agent ошибается в обе стороны.
# ============================================================================


SITE_PROBE131 = "https://lumenly.example"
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
        result = crawlers.probe_bots(SITE_PROBE131, fetch=fetch)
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
        self.assertEqual(result["url"], SITE_PROBE131 + "/")
        self.assertIn("по IP", result["caveat"])
        self.assertIn("--logs", result["caveat"])

    def test_robots_only_names_are_not_probed(self):
        fetch = fake({})
        crawlers.probe_bots(SITE_PROBE131, fetch=fetch)
        probed = {name for _, name in fetch.calls}
        self.assertTrue({"browser", "OAI-SearchBot", "ChatGPT-User", "PerplexityBot",
                         "ClaudeBot", "Claude-User", "bingbot"} <= probed)
        self.assertEqual(probed, {"browser"} | {name for name, _ in crawlers.PROBE_AGENTS})
        self.assertFalse(probed & set(crawlers.ROBOTS_ONLY))

    def test_browser_refused_too_is_inconclusive(self):
        everyone = {name: (503, {}, "Just a moment...") for name, _ in crawlers.PROBE_AGENTS}
        everyone["browser"] = (503, {}, "Just a moment...")
        result = crawlers.probe_bots(SITE_PROBE131, fetch=fake(everyone))
        self.assertEqual({b["verdict"] for b in result["bots"]}, {"inconclusive"})
        self.assertEqual(result["blocked"], [])

    def test_error_status_still_reads_the_challenge_page(self):
        message = email.message.Message()
        message["cf-mitigated"] = "challenge"
        error = urllib.error.HTTPError(SITE_PROBE131 + "/", 403, "Forbidden", message,
                                       io.BytesIO(PAGE.format("Just a moment...").encode()))
        with mock.patch("urllib.request.urlopen", side_effect=error) as opened:
            status, headers, body = crawlers._fetch_as(SITE_PROBE131 + "/", "ClaudeBot/1.0")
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
                     f"<url><loc>{SITE_PROBE131}/</loc></url></urlset>")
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
        code, out, _ = self.run_doctor("--site", SITE_PROBE131, "--probe-bots", fetch=fetch)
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
        code, out, patched = self.run_doctor("--site", SITE_PROBE131, "--sitemap",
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


# ============================================================================
# test_133_bots.py
#
# 2.0 (пункты 4 и 5 «Engines»): реестр ботов и импорт визитов.
#
# * `indexgap/data/bots.json` — у каждого бота индекс, страница поставщика и
#   дата сверки; непроверенное помечено, xAI не узнаётся, пока своей страницы нет.
# * `doctor --probe-bots` — все боты с документированным User-Agent; отказ
#   только боту — находка `bot-blocked-cdn`.
# * `indexgap crawlers --import-format cloudflare|ahrefs-bot|raw` — общие строки
#   date, bot, url, status; визиты по индексам за 30 дней; `ai-never-crawled`.
#
# Сеть в тестах выключена (`nonetwork`), ответы сайта подменены.
# ============================================================================


SITE_BOTS133 = "https://lumenly.example"
UA_BOTS133 = {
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
        # 3.3: GigaChat — тоже без страницы краулера у Сбера.
        self.assertEqual([u["index"] for u in data["unverified"]], ["xai", "gigachat"])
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
            UA_BOTS133["perplexity"]: ("PerplexityBot", "ai-search"),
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

def fake_bots133(table):
    names = {agent: name for name, agent in crawlers.PROBE_AGENTS}
    names[crawlers.PROBE_BROWSER] = "browser"

    def fetch(url, agent):
        answer = table.get(names[agent], (200, {}, "Lumenly"))
        status, headers, title = answer
        return status, headers, PAGE.format(title)
    return fetch


class TestProbeBots133(unittest.TestCase):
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
        result = crawlers.probe_bots(SITE_BOTS133, fetch=fake_bots133({}))
        rows = {b["name"]: b for b in result["bots"]}
        self.assertEqual(rows["Googlebot"]["index"], "google")
        self.assertEqual(rows["PerplexityBot"]["index"], "perplexity")

    def test_blocked_issues(self):
        probe = crawlers.probe_bots(SITE_BOTS133, fetch=fake_bots133({
            "PerplexityBot": (403, {"cf-mitigated": "challenge"}, "Just a moment..."),
            "GPTBot": (403, {}, "Forbidden"),
            "Googlebot": (200, {}, "Lumenly"),
        }))
        issues = crawlers.blocked_issues(probe)
        by_text = {i[3].split(" ")[0]: i for i in issues}
        self.assertEqual(set(by_text), {"PerplexityBot", "GPTBot"})
        self.assertEqual(by_text["PerplexityBot"][:3], ("warning", SITE_BOTS133 + "/", "bot-blocked-cdn"))
        self.assertIn("индекс perplexity", by_text["PerplexityBot"][3])
        self.assertIn("проверка браузера", by_text["PerplexityBot"][3])
        self.assertEqual(by_text["GPTBot"][0], "info")
        self.assertIn("обучения", by_text["GPTBot"][3])

    def test_browser_refused_no_finding(self):
        everyone = {name: (403, {}, "Forbidden") for name, _ in crawlers.PROBE_AGENTS}
        everyone["browser"] = (403, {}, "Forbidden")
        probe = crawlers.probe_bots(SITE_BOTS133, fetch=fake_bots133(everyone))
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
        fetch = fake_bots133({"OAI-SearchBot": (403, {"cf-mitigated": "challenge"}, "Just a moment...")})
        with mock.patch.object(crawlers, "_fetch_as", fetch):
            code, printed = run("doctor", os.path.join(tmp, "site"), "--site", SITE_BOTS133,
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
        urls = "".join(f"<url><loc>{SITE_BOTS133}{p}</loc></url>" for p in paths)
        return self.write("sitemap.xml", '<urlset xmlns="http://www.sitemaps.org/schemas/'
                                         f'sitemap/0.9">{urls}</urlset>')


def cf(when, uri, ua, status=200, method="GET", host="lumenly.example"):
    return json.dumps({"EdgeStartTimestamp": when, "ClientRequestHost": host,
                       "ClientRequestURI": uri, "ClientRequestUserAgent": ua,
                       "EdgeResponseStatus": status, "ClientRequestMethod": method})


class TestCloudflare(ImportCase):
    def test_rows(self):
        path = self.write("cf.json", "\n".join([
            cf(1764806400000000000, "/pricing/?ref=x", UA_BOTS133["perplexity"]),
            cf("2025-12-03T08:00:00Z", "/", UA_BOTS133["google"], 304),
            cf(1764720000, "/", UA_BOTS133["human"]),
            cf(1764720000, "/form", UA_BOTS133["chatgpt"], method="POST"),
            "not json",
        ]) + "\n")
        data = crawl_import.read("cloudflare", [path])
        rows = data["rows"]
        self.assertEqual([(r["date"], r["bot"], r["url"], r["status"], r["index"]) for r in rows],
                         [("2025-12-04", "PerplexityBot", SITE_BOTS133 + "/pricing/?ref=x", 200,
                           "perplexity"),
                          ("2025-12-03", "Googlebot", SITE_BOTS133 + "/", 304, "google")])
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
            "ClientRequestUserAgent": UA_BOTS133["gptbot"], "EdgeResponseStatus": 200}) + "\n")
        rows = crawl_import.read("cloudflare", [path], site=SITE_BOTS133 + "/en/")["rows"]
        self.assertEqual(rows[0]["url"], SITE_BOTS133 + "/a/")

    def test_no_bots_at_all(self):
        path = self.write("cf.json", cf(1764720000, "/", UA_BOTS133["human"]) + "\n")
        with self.assertRaises(crawl_import.SourceError):
            crawl_import.read("cloudflare", [path])


AHREFS = {"stats": [
    {"bot_name": "PerplexityBot", "bot_category": "AI search", "count": 7,
     "last_event_time": "2026-11-30T12:00:00Z", "page": SITE_BOTS133 + "/pricing/"},
    {"bot_name": "GPTBot (spoofed)", "bot_category": "Spoofed Bot", "count": 5,
     "last_event_time": "2026-11-30T12:00:00Z", "page": SITE_BOTS133 + "/"},
    {"bot_name": "Googlebot", "bot_category": "Search engine", "count": 3,
     "last_event_time": "2026-10-01T00:00:00Z", "page": SITE_BOTS133 + "/"},
    {"bot_name": "SomeOtherBot", "bot_category": "SEO", "count": 2,
     "last_event_time": "2026-11-30T12:00:00Z", "page": SITE_BOTS133 + "/"},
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
            f'"{UA_BOTS133["chatgpt"]}"',
            f'203.0.113.6 - - [21/Nov/2026:10:00:00 +0000] "GET /b/ HTTP/1.1" 403 12 "-" '
            f'"{UA_BOTS133["perplexity"]}"',
            f'203.0.113.7 - - [21/Nov/2026:10:00:00 +0000] "GET / HTTP/1.1" 200 12 "-" '
            f'"{UA_BOTS133["human"]}"',
        ]) + "\n")
        rows = crawl_import.read("raw", [log], site=SITE_BOTS133)["rows"]
        self.assertEqual([(r["date"], r["bot"], r["url"], r["status"]) for r in rows],
                         [("2026-11-20", "ChatGPT-User", SITE_BOTS133 + "/a/", 200),
                          ("2026-11-21", "PerplexityBot", SITE_BOTS133 + "/b/", 403)])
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
    return {"date": date, "bot": bot, "url": SITE_BOTS133 + path, "status": status,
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
        pages = [SITE_BOTS133 + p for p in ("/a/", "/b/", "/c/", "/d/", "/e/")]
        result = crawl_import.report(rows, pages)
        self.assertEqual(result["ai_never_crawled"], [SITE_BOTS133 + "/b/", SITE_BOTS133 + "/c/", SITE_BOTS133 + "/d/"])
        self.assertEqual({i[2] for i in result["issues"]}, {"ai-never-crawled"})
        self.assertEqual({i[0] for i in result["issues"]}, {"info"})


class TestCommand(ImportCase):
    def test_cloudflare_with_sitemap_out_and_json(self):
        path = self.write("cf.json", "\n".join([
            cf("2026-11-30T08:00:00Z", "/pricing/", UA_BOTS133["perplexity"]),
            cf("2026-11-29T08:00:00Z", "/", UA_BOTS133["google"]),
        ]) + "\n")
        sitemap = self.sitemap("/", "/pricing/", "/about/")
        out = os.path.join(self.dir, "rows.csv")
        report_json = os.path.join(self.dir, "crawlers.json")
        code, printed = run("crawlers", "--import-format", "cloudflare", path, "--sitemap", sitemap,
                            "--out", out, "--json-out", report_json)
        self.assertEqual(code, 0, printed)
        self.assertIn("Визиты по индексам за 30 дн.: 2026-11-01 — 2026-11-30", printed)
        self.assertRegex(printed, r"perplexity\s+1 визит")
        self.assertIn("ai-never-crawled  " + SITE_BOTS133 + "/about/", printed)
        self.assertIn("Нет визитов:", printed)
        with open(report_json, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["format"], "cloudflare")
        self.assertEqual(data["pages_from"], "sitemap")
        self.assertEqual(data["ai_never_crawled"], [SITE_BOTS133 + "/", SITE_BOTS133 + "/about/"])
        self.assertEqual({i["code"] for i in data["issues"]}, {"ai-never-crawled"})
        with open(out, encoding="utf-8") as fh:
            self.assertEqual(len(list(csv.DictReader(fh))), 2)

    def test_build_root_needs_site(self):
        path = self.write("cf.json", cf("2026-11-30T08:00:00Z", "/", UA_BOTS133["google"]) + "\n")
        code, _ = run("crawlers", "--import-format", "cloudflare", path, "--root", self.dir)
        self.assertNotEqual(code, 0)

    def test_build_root_pages(self):
        site = os.path.join(self.dir, "site")
        os.makedirs(os.path.join(site, "a"))
        for rel in ("index.html", os.path.join("a", "index.html")):
            with open(os.path.join(site, rel), "w", encoding="utf-8") as fh:
                fh.write("<!doctype html><html lang=en><head><title>Lumenly</title></head>"
                         "<body><h1>Lumenly</h1><p>Text.</p></body></html>")
        path = self.write("cf.json", cf("2026-11-30T08:00:00Z", "/a/", UA_BOTS133["chatgpt"]) + "\n")
        code, printed = run("crawlers", "--import-format", "cloudflare", path, "--root", site,
                            "--site", SITE_BOTS133)
        self.assertEqual(code, 0, printed)
        self.assertIn("1 из 2 страниц (сборка)", printed)
        self.assertIn("ai-never-crawled  " + SITE_BOTS133 + "/", printed)

    def test_ahrefs_note_and_no_pages(self):
        path = self.write("ahrefs.json", json.dumps(AHREFS))
        code, printed = run("crawlers", "--import-format", "ahrefs-bot", path)
        self.assertEqual(code, 0)
        self.assertIn("spoofed", printed)
        self.assertIn("кода ответа в ней нет", printed)
        self.assertIn("Список страниц не задан", printed)

    def test_bad_days(self):
        path = self.write("cf.json", cf("2026-11-30T08:00:00Z", "/", UA_BOTS133["google"]) + "\n")
        code, _ = run("crawlers", "--import-format", "cloudflare", path, "--days", "0")
        self.assertNotEqual(code, 0)

    def test_english_output_has_no_cyrillic(self):
        path = self.write("cf.json", cf("2026-11-30T08:00:00Z", "/", UA_BOTS133["perplexity"]) + "\n")
        sitemap = self.sitemap("/", "/about/")
        try:
            code, printed = run("--lang", "en", "crawlers", "--import-format", "cloudflare", path,
                                "--sitemap", sitemap)
        finally:
            os.environ["INDEXGAP_LANG"] = "ru"
            i18n.set_lang("ru")
        self.assertEqual(code, 0)
        self.assertIn("Visits by index", printed)
        self.assertIsNone(re.search(r"[А-Яа-яЁё]", printed), printed)


# ============================================================================
# test_133_cloudflare.py
#
# 1.33, Cloudflare 2025–2026.
#
# * `Content-Signal` в robots.txt (Content Signals Policy, сентябрь 2025;
#   поле `use` — с 2026): разбор по группам User-agent, находки
#   `content-signal-blocks-ai-answers` (ai-input=no) и
#   `content-signal-blocks-search` (search=no), ai-train=no и use= — заметки.
#   Бот, которого Disallow уже закрыл, второй раз не называется.
# * `doctor --probe-robots`: robots.txt хоста против сборки, Cloudflare по
#   заголовкам, его управляемый блок, предупреждение о краулерах смешанного
#   назначения. Сеть — только по флагу, в тестах ответ подменён.
# * Logpush `http_requests`: поля и все форматы `EdgeStartTimestamp`.
# ============================================================================


SITE_CLOUDFLARE133 = "https://lumenly.example"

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


def run_cloudflare133(*argv, robots_fetch=None):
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
                                  f"<url><loc>{SITE_CLOUDFLARE133}/</loc></url></urlset>")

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
                                      "ai-train=no\nAllow: /\n\nSitemap: " + SITE_CLOUDFLARE133 + "/sitemap.xml\n")
        code, out, patched = run_cloudflare133("check", self.path("site"), "--site", SITE_CLOUDFLARE133,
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
        return run_cloudflare133("doctor", self.path("site"), "--site", SITE_CLOUDFLARE133, *extra,
                   "--out", self.path("out", "d.html"), robots_fetch=fetch)

    def test_managed_block_behind_cloudflare(self):
        fetch = answer(MANAGED_BLOCK + OWN, CF)
        code, out, _ = self.doctor("--probe-robots", fetch=fetch)
        self.assertEqual(code, 0, out)
        self.assertEqual(fetch.urls, [SITE_CLOUDFLARE133 + "/robots.txt"])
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
        code, _out, patched = run_cloudflare133("doctor", self.path("site"), "--probe-robots",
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
        error = urllib.error.HTTPError(SITE_CLOUDFLARE133 + "/robots.txt", 404, "Not Found",
                                       {"Server": "cloudflare"}, io.BytesIO(b""))
        with mock.patch("urllib.request.urlopen", side_effect=error):
            status, headers, body = crawlers._fetch_robots(SITE_CLOUDFLARE133 + "/robots.txt")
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
        logs = crawlers.read_logs([path], site=SITE_CLOUDFLARE133)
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
        code, out, _ = run_cloudflare133("doctor", os.path.join(folder, "site"), "--site", SITE_CLOUDFLARE133,
                           "--logs", log, "--out", os.path.join(folder, "d.html"))
        self.assertEqual(code, 0, out)
        self.assertIn("период лога: 2026-02-17 23:52 — 2026-02-17 23:52 (UTC)", out)

    def test_403_note_names_the_cloudflare_setting(self):
        source = open(crawlers.__file__, encoding="utf-8").read()
        self.assertNotIn("блокирует ИИ-ботов по умолчанию", source)
        self.assertIn("AI Crawl Control", source)


if __name__ == "__main__":
    unittest.main()
