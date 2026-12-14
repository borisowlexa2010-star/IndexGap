# -*- coding: utf-8 -*-
"""
Запреты цитирования, которые не видны в `<meta name="robots">` как nosnippet.

* `data-nosnippet` на обёртке основного текста — `data-nosnippet-main`;
* `noarchive` без `nocache` — Bing не берёт страницу в ответы Copilot (`noarchive`).

Обе находки — предупреждения: `--strict` (критичные) от них не падает.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода

from indexgap import checks, cli, findings
from indexgap.core import load_pages

SITE = "https://plumbing.example"
BODY = ("<h1>Plumbers in Austin</h1>"
        "<p>Our plumbers in Austin fix leaks, water heaters and drains every day of the "
        "week with upfront pricing and licensed staff who arrive on time.</p>"
        "<p>Call us for a free estimate on any job in the Austin area, including "
        "emergency repairs at night and on weekends.</p>")


def html(head: str = "", main: str = BODY) -> str:
    return ("<!doctype html><html lang=en><head><title>Plumbers in Austin, Texas</title>"
            + head + "</head><body><nav><a href=\"/\">Home</a></nav><main>" + main
            + "</main><footer>Footer text of the site</footer></body></html>")


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-snip-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def codes(self, source: str) -> dict:
        with open(os.path.join(self.dir, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(source)
        pages, _ = load_pages(self.dir, SITE)
        return {code: (level, text) for level, _, code, text in checks.technical_issues(pages)}


class DataNosnippet(Base):
    def test_wrapper_of_the_article_is_found(self):
        found = self.codes(html(main="<div data-nosnippet>" + BODY + "</div>"))
        self.assertEqual(found["data-nosnippet-main"][0], "warning")
        self.assertIn("100%", found["data-nosnippet-main"][1])
        self.assertNotIn("nosnippet", found)

    def test_section_and_span_count_too(self):
        found = self.codes(html(main="<section data-nosnippet=\"\">" + BODY + "</section>"))
        self.assertIn("data-nosnippet-main", found)

    def test_a_small_aside_is_fine(self):
        found = self.codes(html(main=BODY + "<p><span data-nosnippet>Prices may vary.</span></p>"))
        self.assertNotIn("data-nosnippet-main", found)

    def test_other_elements_are_ignored_as_google_does(self):
        # Google читает data-nosnippet только на <span>, <div> и <section>.
        found = self.codes(html(main="<article data-nosnippet>" + BODY + "</article>"))
        self.assertNotIn("data-nosnippet-main", found)

    def test_chrome_outside_main_does_not_count(self):
        source = html().replace("<footer>", "<footer><div data-nosnippet>", 1).replace(
            "</footer>", "</div></footer>", 1)
        self.assertNotIn("data-nosnippet-main", self.codes(source))

    def test_element_closes_and_text_after_it_counts(self):
        main = "<div data-nosnippet><p>Short note.</p></div>" + BODY
        self.assertNotIn("data-nosnippet-main", self.codes(html(main=main)))

    def test_page_wide_nosnippet_keeps_its_own_finding(self):
        found = self.codes(html('<meta name="robots" content="nosnippet">',
                                "<div data-nosnippet>" + BODY + "</div>"))
        self.assertIn("nosnippet", found)
        self.assertNotIn("data-nosnippet-main", found)


class Noarchive(Base):
    def test_robots_noarchive(self):
        found = self.codes(html('<meta name="robots" content="index, follow, noarchive">'))
        self.assertEqual(found["noarchive"][0], "warning")
        self.assertIn("Copilot", found["noarchive"][1])

    def test_bingbot_noarchive(self):
        found = self.codes(html('<meta name="bingbot" content="noarchive">'))
        self.assertIn("noarchive", found)

    def test_nocache_keeps_url_title_and_snippet(self):
        for head in ('<meta name="robots" content="noarchive, nocache">',
                     '<meta name="robots" content="noarchive"><meta name="bingbot" content="nocache">'):
            self.assertNotIn("noarchive", self.codes(html(head)), head)

    def test_googlebot_only_is_not_for_bing(self):
        self.assertNotIn("noarchive", self.codes(html('<meta name="googlebot" content="noarchive">')))

    def test_property_robots_is_not_a_directive(self):
        self.assertNotIn("noarchive", self.codes(html('<meta property="robots" content="noarchive">')))

    def test_closed_page_gets_only_noindex(self):
        found = self.codes(html('<meta name="robots" content="noindex, noarchive">'))
        self.assertIn("noindex", found)
        self.assertNotIn("noarchive", found)

    def test_clean_page_has_neither(self):
        found = self.codes(html())
        self.assertNotIn("noarchive", found)
        self.assertNotIn("data-nosnippet-main", found)


class Registry(unittest.TestCase):
    def test_codes_are_stable_page_findings(self):
        for code in ("data-nosnippet-main", "noarchive"):
            record = findings.get(code)
            self.assertEqual((record.family, record.scope, record.stability),
                             ("indexing", "page", "stable"))


class StrictExit(Base):
    def run_check(self, name: str, source: str):
        site = os.path.join(self.dir, name)
        os.makedirs(site)
        with open(os.path.join(site, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(source)
        out = os.path.join(self.dir, name + ".json")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["check", site, "--site", SITE, "--out", out, "--strict"])
        with open(out, encoding="utf-8") as fh:
            return code, {i["code"] for i in json.load(fh)["issues"]}

    def test_new_warnings_do_not_change_the_strict_exit_code(self):
        clean, _ = self.run_check("clean", html())
        code, got = self.run_check("marked", html('<meta name="robots" content="noarchive">',
                                                  "<div data-nosnippet>" + BODY + "</div>"))
        self.assertTrue({"noarchive", "data-nosnippet-main"} <= got)
        self.assertEqual(code, clean)


if __name__ == "__main__":
    unittest.main()
