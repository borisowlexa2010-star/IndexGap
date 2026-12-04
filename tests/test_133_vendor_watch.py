# -*- coding: utf-8 -*-
"""
Слежение за страницами поставщиков (`tools/vendor_watch.py`) и возраст
справочных данных (`tools/data_freshness.py`). Сети нет: страницы подаются
функцией вместо `http_get`.

Главное, что здесь закреплено: недоступная страница (403 от прокси, капча,
таймаут) не выдаётся за изменённую и не стирает прошлый снимок.
"""

import contextlib
import datetime
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

import nonetwork  # noqa: F401  — сеть в тестах запрещена

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import vendor_watch as vw                               # noqa: E402
import data_freshness as df                             # noqa: E402

HTML = """<!doctype html><html><head><title>Bots</title>
<style>body{color:red}</style><script>var x = "tracking";</script></head>
<body><nav><a href="/">Home</a> <a href="/docs">Docs</a></nav>
<header>Site header</header>
<main><h1>Our   crawlers</h1>
<p>ExampleBot   respects
robots.txt.</p><ul><li>ExampleBot/1.0</li><li>Example-User</li></ul>
<!-- build 1234 --></main><footer>© 2026</footer></body></html>"""

RSS = """<?xml version="1.0"?><rss version="2.0"><channel><title>Blog</title>
<lastBuildDate>Thu, 03 Dec 2026 10:00:00 GMT</lastBuildDate>
<item><title>New crawler</title><link>https://vendor.example/new</link>
<pubDate>Wed, 02 Dec 2026 09:00:00 GMT</pubDate></item>
<item><title>Old post</title><link>https://vendor.example/old</link>
<pubDate>Mon, 02 Nov 2026 09:00:00 GMT</pubDate></item></channel></rss>"""

ATOM = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>Changes</title>
<updated>2026-12-04T00:00:00Z</updated>
<entry><title>API v2</title><link rel="alternate" href="https://vendor.example/v2"/>
<link rel="self" href="https://vendor.example/self"/>
<updated>2026-12-01T00:00:00Z</updated><id>tag:v2</id></entry></feed>"""

ENTRY = {"id": "vendor-bots", "vendor": "Vendor", "kind": "bots",
         "url": "https://vendor.example/bots", "affects": ["indexgap/crawlers.py"]}


def getter_for(pages):
    """pages: url → (content_type, body) | исключение."""
    def get(url, timeout):
        value = pages[url]
        if isinstance(value, Exception):
            raise value
        return value
    return get


class NormaliseTest(unittest.TestCase):
    def test_html_drops_scripts_styles_nav_and_collapses(self):
        text = vw.normalise_html(HTML)
        self.assertNotIn("tracking", text)
        self.assertNotIn("color:red", text)
        self.assertNotIn("Home", text)
        self.assertNotIn("Site header", text)
        self.assertNotIn("©", text)
        self.assertNotIn("build 1234", text)
        self.assertIn("Our crawlers", text)
        self.assertIn("ExampleBot respects robots.txt.", text)
        self.assertEqual(text.split("\n")[-2:], ["ExampleBot/1.0", "Example-User"])

    def test_whitespace_only_change_is_not_a_change(self):
        a = vw.normalise_html("<p>Hello   world</p>")
        b = vw.normalise_html("<p>Hello\n\t world</p>\n\n")
        self.assertEqual(vw.text_hash(a), vw.text_hash(b))

    def test_json_ignore_keys_and_order(self):
        one = vw.normalise_json('{"creationTime": "2026-12-01", "prefixes": [{"ipv4Prefix": "192.0.2.0/24"}]}',
                                ["creationTime"])
        two = vw.normalise_json('{"prefixes": [{"ipv4Prefix": "192.0.2.0/24"}], "creationTime": "2026-12-04"}',
                                ["creationTime"])
        self.assertEqual(one, two)
        self.assertNotIn("creationTime", one)

    def test_hints_cut_and_drop(self):
        text = "menu\nStart here\nkeep me\nUpdated 5 minutes ago\nEnd\nfooter"
        out = vw.apply_hints(text, {"start": "Start here", "stop": "End",
                                    "drop_lines": [r"^Updated \d+"]})
        self.assertEqual(out, "Start here\nkeep me")
        self.assertEqual(vw.apply_hints(text, {"start": "absent"}), text)

    def test_detect_format(self):
        self.assertEqual(vw.detect_format({}, "application/json", "{}"), "json")
        self.assertEqual(vw.detect_format({}, "application/rss+xml", RSS), "feed")
        self.assertEqual(vw.detect_format({}, "text/xml", RSS), "feed")
        self.assertEqual(vw.detect_format({}, "text/html", HTML), "html")
        self.assertEqual(vw.detect_format({}, "text/markdown", "# T"), "markdown")
        self.assertEqual(vw.detect_format({"format": "feed"}, "text/plain", ATOM), "feed")

    def test_excerpt_limit_is_bytes_and_line_aligned(self):
        text = "\n".join("строка номер %d с кириллицей" % i for i in range(1000))
        cut = vw.excerpt(text)
        self.assertLessEqual(len(cut.encode("utf-8")), vw.EXCERPT_BYTES)
        self.assertTrue(text.startswith(cut))
        self.assertTrue(text[len(cut)] == "\n")

    def test_challenge_page_detected(self):
        self.assertTrue(vw.looks_like_challenge("<title>Вы не робот?</title>"))
        self.assertTrue(vw.looks_like_challenge("<title>Just a moment...</title>"))
        self.assertFalse(vw.looks_like_challenge(HTML))


class FeedTest(unittest.TestCase):
    def test_rss_items(self):
        items = vw.parse_feed(RSS)
        self.assertEqual([i["title"] for i in items], ["New crawler", "Old post"])
        self.assertEqual(items[0]["link"], "https://vendor.example/new")
        self.assertIn("02 Dec 2026", items[0]["date"])

    def test_atom_items_prefer_alternate_link(self):
        items = vw.parse_feed(ATOM)
        self.assertEqual(items, [{"title": "API v2", "date": "2026-12-01T00:00:00Z",
                                  "link": "https://vendor.example/v2"}])

    def test_feed_build_date_is_not_a_change(self):
        later = RSS.replace("03 Dec 2026 10:00", "04 Dec 2026 11:00")
        a = vw.feed_text(vw.parse_feed(RSS))
        b = vw.feed_text(vw.parse_feed(later))
        self.assertEqual(a, b)


class CompareTest(unittest.TestCase):
    def norm(self, text, items=None):
        return {"format": "text", "text": text, "items": items}

    def test_new_same_changed(self):
        base = self.norm("A\nB\nC")
        self.assertEqual(vw.compare(ENTRY, base, None)["status"], "new")
        snap = vw.snapshot(ENTRY, base, "2026-12-01T00:00:00+00:00")
        self.assertEqual(vw.compare(ENTRY, base, snap)["status"], "same")
        res = vw.compare(ENTRY, self.norm("A\nB2\nC\nD"), snap)
        self.assertEqual(res["status"], "changed")
        self.assertEqual(res["added_lines"], ["B2", "D"])
        self.assertEqual(res["removed_count"], 1)
        self.assertIn("+B2", res["diff"])
        self.assertIn("-B", res["diff"])
        self.assertEqual(res["affects"], ["indexgap/crawlers.py"])

    def test_added_lines_found_beyond_excerpt(self):
        long = "\n".join(f"line {i:05d} " + "x" * 60 for i in range(400))
        snap = vw.snapshot(ENTRY, self.norm(long), "t")
        self.assertLess(len(snap["excerpt"]), len(long))
        res = vw.compare(ENTRY, self.norm(long + "\nNewBot/1.0 added"), snap)
        self.assertEqual(res["added_lines"], ["NewBot/1.0 added"])
        self.assertEqual(res["diff"], [])

    def test_new_feed_items_listed(self):
        old_items = vw.parse_feed(RSS)[1:]
        snap = vw.snapshot(ENTRY, {"format": "feed", "text": vw.feed_text(old_items),
                                   "items": old_items}, "t")
        items = vw.parse_feed(RSS)
        res = vw.compare(ENTRY, {"format": "feed", "text": vw.feed_text(items), "items": items}, snap)
        self.assertEqual([i["title"] for i in res["new_items"]], ["New crawler"])


class RunTest(unittest.TestCase):
    def sources(self):
        return [dict(ENTRY),
                {"id": "vendor-feed", "vendor": "Vendor", "kind": "changelog", "format": "feed",
                 "url": "https://vendor.example/feed", "affects": ["indexgap/aeo.py"]},
                {"id": "vendor-blocked", "vendor": "Vendor", "kind": "api",
                 "url": "https://vendor.example/blocked", "affects": ["indexgap/brave.py"]},
                {"id": "vendor-captcha", "vendor": "Vendor", "kind": "docs",
                 "url": "https://vendor.example/captcha", "affects": ["indexgap/aeo.py"]},
                {"id": "vendor-moved", "vendor": "Vendor", "kind": "docs",
                 "url": "https://vendor.example/moved", "affects": ["indexgap/aeo.py"]}]

    def pages(self, html=HTML):
        return {"https://vendor.example/bots": ("text/html", html),
                "https://vendor.example/feed": ("application/rss+xml", RSS),
                "https://vendor.example/blocked": vw.Unreachable("HTTP 403"),
                "https://vendor.example/captcha": ("text/html", "<title>Just a moment...</title>"),
                "https://vendor.example/moved": vw.Gone("HTTP 404")}

    def test_unreachable_is_not_change_and_keeps_old_snapshot(self):
        state = {"pages": {"vendor-blocked": {"hash": "old", "fetched_at": "2026-11-01",
                                              "excerpt": "x", "lines": ""}},
                 "unreachable": {}}
        report, new_state = vw.run(self.sources(), state, getter=getter_for(self.pages()),
                                   workers=1, fetched_at="2026-12-04T00:00:00+00:00")
        self.assertEqual(sorted(r["id"] for r in report["new"]), ["vendor-bots", "vendor-feed"])
        self.assertEqual(report["changed"], [])
        self.assertEqual(sorted(r["id"] for r in report["unreachable"]),
                         ["vendor-blocked", "vendor-captcha"])
        self.assertEqual([r["id"] for r in report["gone"]], ["vendor-moved"])
        self.assertEqual(new_state["pages"]["vendor-blocked"]["hash"], "old")
        self.assertNotIn("vendor-captcha", new_state["pages"])
        self.assertEqual(new_state["unreachable"]["vendor-captcha"]["reason"], "anti-bot challenge page")

    def test_second_run_reports_change_with_affects(self):
        report, state = vw.run(self.sources()[:2], {"pages": {}}, getter=getter_for(self.pages()),
                               workers=1, fetched_at="t1")
        changed_html = HTML.replace("<li>Example-User</li>", "<li>Example-User</li><li>Example-Agent</li>")
        report, _ = vw.run(self.sources()[:2], state, getter=getter_for(self.pages(changed_html)),
                           workers=1, fetched_at="t2")
        self.assertEqual(report["same"], ["vendor-feed"])
        self.assertEqual([r["id"] for r in report["changed"]], ["vendor-bots"])
        text = vw.format_report(report)
        self.assertIn("ИЗМЕНИЛОСЬ  vendor-bots", text)
        self.assertIn("+ Example-Agent", text)
        self.assertIn("indexgap/crawlers.py", text)

    def test_main_update_json_strict(self):
        with tempfile.TemporaryDirectory() as tmp:
            watch = Path(tmp, "watch.json")
            state = Path(tmp, "state.json")
            watch.write_text(json.dumps({"sources": self.sources()}), encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = vw.main(["--fetch", "--update", "--json", "--watch", str(watch),
                                "--state", str(state)], getter=getter_for(self.pages()))
            self.assertEqual(code, 0)
            report = json.loads(out.getvalue())
            self.assertEqual(len(report["new"]), 2)
            saved = json.loads(state.read_text(encoding="utf-8"))
            self.assertEqual(sorted(saved["pages"]), ["vendor-bots", "vendor-feed"])
            self.assertIn("vendor-blocked", saved["unreachable"])
            for snap in saved["pages"].values():
                self.assertLessEqual(len(snap["excerpt"].encode("utf-8")), vw.EXCERPT_BYTES)
            # Повтор без изменений: --strict всё равно 1 — адрес vendor-moved пропал.
            with contextlib.redirect_stdout(io.StringIO()):
                code = vw.main(["--fetch", "--strict", "--watch", str(watch), "--state", str(state)],
                               getter=getter_for(self.pages()))
            self.assertEqual(code, 1)
            # Без недоступного-навсегда адреса и без изменений strict даёт 0.
            ok_sources = self.sources()[:4]
            watch.write_text(json.dumps({"sources": ok_sources}), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                code = vw.main(["--fetch", "--strict", "--watch", str(watch), "--state", str(state)],
                               getter=getter_for(self.pages()))
            self.assertEqual(code, 0)

    def test_partial_update_keeps_other_snapshots(self):
        with tempfile.TemporaryDirectory() as tmp:
            watch = Path(tmp, "watch.json")
            state = Path(tmp, "state.json")
            watch.write_text(json.dumps({"sources": self.sources()[:2]}), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                vw.main(["--fetch", "--update", "--watch", str(watch), "--state", str(state)],
                        getter=getter_for(self.pages()))
                vw.main(["--fetch", "--update", "--only", "vendor-feed", "--watch", str(watch),
                         "--state", str(state)], getter=getter_for(self.pages()))
            saved = json.loads(state.read_text(encoding="utf-8"))
            self.assertEqual(sorted(saved["pages"]), ["vendor-bots", "vendor-feed"])

    def test_without_fetch_no_network_plan(self):
        def boom(url, timeout):
            raise AssertionError("сеть без --fetch")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = vw.main([], getter=boom)
        self.assertEqual(code, 0)
        self.assertIn("--fetch", out.getvalue())


class WatchListTest(unittest.TestCase):
    def test_watch_list_is_valid(self):
        sources = vw.load_watch()
        self.assertEqual(vw.validate_watch(sources), [])
        self.assertTrue(40 <= len(sources) <= 80, len(sources))
        vendors = {s["vendor"] for s in sources}
        for needed in ("Google", "Yandex", "Microsoft Bing", "OpenAI", "Perplexity", "Anthropic",
                       "Brave", "xAI", "Mistral", "DeepSeek", "Baidu", "Cloudflare", "Vercel",
                       "IndexNow", "Common Crawl", "schema.org", "llms.txt", "Content Signals"):
            self.assertIn(needed, vendors)

    def test_validation_catches_mistakes(self):
        bad = [{"id": "a", "vendor": "V", "kind": "blog", "url": "http://x.example",
                "affects": ["indexgap/nope.py"]},
               {"id": "a", "vendor": "V", "kind": "docs", "url": "https://x.example",
                "affects": ["indexgap/aeo.py"]}]
        errors = "\n".join(vw.validate_watch(bad))
        self.assertIn("kind", errors)
        self.assertIn("https", errors)
        self.assertIn("indexgap/nope.py", errors)
        self.assertIn("повторяется", errors)

    def test_committed_state_matches_watch_list(self):
        state = vw.load_state()
        ids = {s["id"] for s in vw.load_watch()}
        self.assertTrue(set(state["pages"]) <= ids)
        self.assertTrue(set(state["unreachable"]) <= ids)
        for sid, snap in state["pages"].items():
            self.assertLessEqual(len(snap["excerpt"].encode("utf-8")), vw.EXCERPT_BYTES, sid)
            self.assertEqual(len(snap["hash"]), 64)


class FreshnessTest(unittest.TestCase):
    def test_parse_date_forms(self):
        self.assertEqual(df.parse_date("2026-12-04"), datetime.date(2026, 12, 4))
        self.assertEqual(df.parse_date("2026-09"), datetime.date(2026, 9, 30))
        self.assertEqual(df.parse_date("2026-02"), datetime.date(2026, 2, 28))
        self.assertEqual(df.parse_date("2026-06…2026-09"), datetime.date(2026, 6, 30))
        self.assertIsNone(df.parse_date("недавно"))
        self.assertIsNone(df.parse_date(None))

    def test_scan_flags_stale_files_and_items(self):
        watch = [{"id": "w-share", "affects": ["indexgap/data/shares.json"]},
                 {"id": "w-code", "affects": ["indexgap/markets.py"]}]
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "shares.json").write_text(json.dumps({
                "source": "Lumenly stats", "date": "2026-11",
                "countries": {"AA": {"name": "A", "date": "2026-11"},
                              "BB": {"name": "B", "date": "2026-05"}},
                "list": [{"host": "keystone.example", "checked": "2026-01-10"},
                         {"host": "gatehouse.example", "checked": "soon"}],
                "events": {"since": "2020-01-01"}}), encoding="utf-8")
            Path(tmp, "old.json").write_text(json.dumps({"date": "2026-01-01"}), encoding="utf-8")
            results = df.scan(Path(tmp), today=datetime.date(2026, 12, 4), max_age=90,
                              watch_sources=watch)
        by = {r["file"]: r for r in results}
        shares = by["indexgap/data/shares.json"]
        self.assertFalse(shares["stale"])
        self.assertEqual(shares["age_days"], 4)
        paths = {(i["path"], i["stale"]) for i in shares["items"]}
        self.assertEqual(paths, {("countries.BB", True), ("list[keystone.example]", True),
                                 ("list[gatehouse.example]", False)})
        self.assertEqual(shares["watch"], ["w-share"])
        old = by["indexgap/data/old.json"]
        self.assertTrue(old["stale"])
        self.assertIn("нет поля source", old["problems"])
        self.assertTrue(any("ни одна страница" in p for p in old["problems"]))
        text = df.format_text(results, 90)
        self.assertIn("УСТАРЕЛО", text)
        self.assertIn("обновить по: w-share", text)

    def test_current_month_is_age_zero(self):
        self.assertEqual(df.age(datetime.date(2026, 12, 4), df.parse_date("2026-12")), 0)

    def test_real_data_files_all_dated(self):
        results = df.scan(today=datetime.date(2026, 12, 4), watch_sources=vw.load_watch())
        self.assertTrue(results)
        for res in results:
            self.assertIsNotNone(res["age_days"], res["file"])

    def test_main_strict_and_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "x.json").write_text(json.dumps({"source": "s", "date": "2025-01-01"}),
                                           encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = df.main(["--data", tmp, "--today", "2026-12-04", "--json", "--strict",
                                "--watch", os.path.join(tmp, "missing.json")])
            self.assertEqual(code, 1)
            self.assertTrue(json.loads(out.getvalue())["files"][0]["stale"])
            with contextlib.redirect_stdout(io.StringIO()):
                code = df.main(["--data", tmp, "--today", "2025-01-05", "--strict"])
            self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
