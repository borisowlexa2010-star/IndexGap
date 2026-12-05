# -*- coding: utf-8 -*-
"""
3.1, `indexgap.api.crawlers`: визиты ботов по индексам без командной строки.

Возвращает то же, что `crawlers --json-out` пишет в файл; JSON и общие
строки CSV — только по `json_out=` и `out=`; ошибка входа — `IndexgapError`.
"""

import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import language  # noqa: F401,E402  — закрепляет русский язык вывода
import nonetwork  # noqa: F401,E402  — запрещает тестам выход в сеть
from helpers import api_data, build_site, quiet, read_json, run_split, write  # noqa: E402

from indexgap import api  # noqa: E402

SITE = "https://lumenly.example"
UA = {
    "perplexity": "Mozilla/5.0 (compatible; PerplexityBot/1.0; +https://perplexity.ai/perplexitybot)",
    "google": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; Googlebot/2.1; "
              "+http://www.google.com/bot.html) Chrome/131.0.0.0 Safari/537.36",
}


def cf(when, uri, ua, status=200):
    return json.dumps({"EdgeStartTimestamp": when, "ClientRequestHost": "lumenly.example",
                       "ClientRequestURI": uri, "ClientRequestUserAgent": ua,
                       "EdgeResponseStatus": status, "ClientRequestMethod": "GET"})


class CrawlersApi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="indexgap-api-crawlers-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.log = os.path.join(self.tmp, "cf.json")
        write(self.log, "\n".join([
            cf("2026-11-30T08:00:00Z", "/pricing/", UA["perplexity"]),
            cf("2026-11-29T08:00:00Z", "/", UA["google"]),
            cf("2026-10-01T08:00:00Z", "/", UA["google"])]) + "\n")
        self.sitemap = os.path.join(self.tmp, "sitemap.xml")
        write(self.sitemap, '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/'
              'schemas/sitemap/0.9">' + "".join(
                  f"<url><loc>{SITE}/{p}</loc></url>" for p in ("", "pricing/", "about/"))
              + "</urlset>")

    def path(self, name):
        return os.path.join(self.tmp, name)

    def test_matches_the_cli_json_out(self):
        code, printed, _ = run_split("crawlers", "--import-format", "cloudflare", self.log,
                                     "--sitemap", self.sitemap, "--json-out", self.path("cli.json"),
                                     "--out", self.path("cli.csv"))
        got = quiet(self, api.crawlers, "cloudflare", self.log, sitemap=self.sitemap,
                    json_out=self.path("api.json"), out=self.path("api.csv"))
        self.assertEqual(got["exit_code"], code)
        self.assertEqual(api_data(got), read_json(self.path("cli.json")))
        self.assertEqual(read_json(self.path("api.json")), read_json(self.path("cli.json")))
        with open(self.path("cli.csv"), encoding="utf-8") as a, \
                open(self.path("api.csv"), encoding="utf-8") as b:
            self.assertEqual(a.read(), b.read())
        self.assertIn(SITE + "/about/", got["ai_never_crawled"])
        self.assertEqual(got["pages_from"], "sitemap")
        self.assertIn("ai-never-crawled", printed)

    def test_build_pages_and_no_files(self):
        site = build_site(self.path("public"))
        before = sorted(os.listdir(self.tmp))
        got = quiet(self, api.crawlers, "cloudflare", [self.log], root=site, site=SITE, days=7)
        self.assertEqual(sorted(os.listdir(self.tmp)), before)
        self.assertEqual(got["pages_from"], "build")
        self.assertEqual(got["days"], 7)

    def test_legacy_flags_agree_with_keywords(self):
        new = api.crawlers("cloudflare", self.log, sitemap=self.sitemap)
        old = api.crawlers("cloudflare", self.log, args=["--sitemap", self.sitemap])
        self.assertEqual(api_data(new), api_data(old))

    def test_input_errors_raise(self):
        with self.assertRaises(api.IndexgapError) as caught:
            quiet(self, api.crawlers, "cloudflare", self.log, days=0)
        self.assertEqual(caught.exception.code, 2)
        with self.assertRaises(api.IndexgapError):
            quiet(self, api.crawlers, "cloudflare", self.log, root=self.tmp)
        with self.assertRaises(api.IndexgapError):
            quiet(self, api.crawlers, "cloudflare", self.path("missing.json"))

    def test_listed_as_library_callable(self):
        listed = {c["name"]: c for c in api.commands()}
        self.assertEqual(listed["crawlers"]["function"], "crawlers")


if __name__ == "__main__":
    unittest.main()
