# -*- coding: utf-8 -*-
"""
Закрытые страницы: noindex, canonical (на себя, на другой хост, на хаб), редиректы и закрытые ветки.

Собрано из:
- test_125_closed.py — 1.25: закрытые страницы, которые отчёт считал закрытыми намеренно — или не
- test_127_closed.py — 1.27: закрытые страницы, sitemap и noindex-group.
- test_128_canonhost.py — 1.28: canonical на `http://` или `www.`-версию той же страницы.
- test_128_selfcanon.py — 1.28: canonical на саму страницу в форме, которой раскладка файлов не отдаёт.
- test_129_g07.py — 1.29 (g07): noindex и canonical.
- test_closed_pages.py — Две ошибки, найденные прогоном по живому многоязычному каталогу (4 573 страницы).
- test_duplicate_indexability.py — Дубли в индексе: noindex и canonical-алиасы не конкурируют с основной страницей.
"""

from __future__ import annotations

from collections import Counter
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import random
import shutil
import sys
import tempfile
import unicodedata
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода
from helpers import write_in as write

from indexgap import aeo, checks, cli, core, publish
from indexgap.core import load_pages


# ============================================================================
# test_125_closed.py
#
# 1.25: закрытые страницы, которые отчёт считал закрытыми намеренно — или не
# видел закрытыми вовсе.
#
# * canonical на главную или хаб раздела считался «печатной копией»;
# * `User-agent: Googlebot` + `Disallow: /` и частичный запрет ИИ-поиска
#   не давали ни одной находки;
# * закрытый раздел, который стоит в sitemap, понижался до сведений;
# * мета-переадресация в строке JavaScript превращала страницу в заглушку;
# * `X-Robots-Tag: nosnippet` из `_headers` не переносился на страницы;
# * недочитанный sitemap и `?utm_` в нём понижали критичный noindex;
# * `draft: true` и родня убирали страницу из отчёта без объяснения.
# ============================================================================


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = os.path.join(ROOT, "examples", "demo-site")
SITE = "https://demo.example"


def run_check(folder, *extra):
    out = os.path.join(folder, "r.json")
    with mock.patch.object(sys, "stdout", io.StringIO()):
        cli.main(["check", folder, "--site", SITE, "--out", out, *extra])
    with open(out, encoding="utf-8") as fh:
        return json.load(fh)["issues"]


class Demo(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.join(tempfile.mkdtemp(prefix="indexgap-125-"), "site")
        self.addCleanup(shutil.rmtree, os.path.dirname(self.dir), True)
        shutil.copytree(DEMO, self.dir)
        self.dataset = os.path.join(self.dir, "cities.csv")

    def edit(self, slug, change):
        path = os.path.join(self.dir, "rent", slug, "index.html")
        with open(path, encoding="utf-8") as fh:
            html = fh.read()
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(change(html))

    def slugs(self):
        return sorted(s for s in os.listdir(os.path.join(self.dir, "rent"))
                      if os.path.isdir(os.path.join(self.dir, "rent", s)))

    def write(self, name, text):
        with open(os.path.join(self.dir, name), "w", encoding="utf-8") as fh:
            fh.write(text)

    def pages(self):
        return core.load_pages(self.dir, SITE)[0]

    def page(self, slug):
        return next(p for p in self.pages() if p.url.endswith(f"/rent/{slug}/"))


class TestCanonicalToHomeOrHub(Demo):
    def test_canonical_to_the_home_page_is_not_a_print_copy(self):
        tag = f'<link rel="canonical" href="{SITE}/">'
        for slug in self.slugs():
            self.edit(slug, lambda h: h.replace("</head>", tag + "</head>", 1))
        issues = run_check(self.dir, "--dataset", self.dataset)
        found = [i for i in issues if i["code"] == "canonical-elsewhere"]
        self.assertTrue(found)
        self.assertEqual({i["level"] for i in found}, {"critical"})
        hamburg = {i["code"] for i in issues if i["url"].endswith("/rent/hamburg/")}
        self.assertIn("unsupported-number", hamburg)

    def twin(self, source, url, canonical):
        page = copy.copy(source)
        page.url, page.canonical = url, canonical
        return page

    def test_a_child_of_a_hub_is_not_its_variant(self):
        berlin, hamburg = self.page("berlin"), self.page("hamburg")
        hub = self.twin(berlin, SITE + "/rent/", SITE + "/rent/")
        child = self.twin(hamburg, SITE + "/rent/hamburg/", hub.url)
        self.assertFalse(checks._a_variant_of(child, hub))

    def test_print_amp_and_pagination_under_a_page_stay_variants(self):
        berlin, hamburg = self.page("berlin"), self.page("hamburg")
        for tail in ("print/", "index.print/", "amp/", "page/2/", "2/"):
            copy_ = self.twin(hamburg, berlin.url + tail, berlin.url)
            self.assertTrue(checks._a_variant_of(copy_, berlin), tail)


class TestGooglebotGroup(unittest.TestCase):
    def robots(self, text):
        folder = tempfile.mkdtemp(prefix="indexgap-125-")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "robots.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return aeo.read_robots(path)

    def test_googlebot_disallow_all_is_critical(self):
        robots = self.robots("User-agent: *\nAllow: /\n\nUser-agent: Googlebot\nDisallow: /\n")
        found = [i for i in aeo.check_robots(robots) if i[2] == "robots-blocks-all"]
        self.assertEqual([i[0] for i in found], ["critical"])

    def test_an_open_googlebot_group_says_nothing(self):
        robots = self.robots("User-agent: *\nAllow: /\n\nUser-agent: Googlebot\nDisallow: /tmp/\n")
        self.assertFalse([i for i in aeo.check_robots(robots) if i[2] == "robots-blocks-all"])


class TestPartialAiBlock(Demo):
    def found(self, robots):
        self.write("robots.txt", robots)
        robots = aeo.read_robots(os.path.join(self.dir, "robots.txt"))
        return [i for i in aeo.check_blocked_pages(self.pages(), robots)
                if i[2] == "ai-crawler-blocked"]

    def test_a_blocked_catalog_is_critical(self):
        for agent in ("OAI-SearchBot", "Bingbot"):
            found = self.found(f"User-agent: *\nAllow: /\n\nUser-agent: {agent}\nDisallow: /rent/\n")
            self.assertEqual([i[0] for i in found], ["critical"], agent)
            self.assertIn("/rent/", found[0][3])

    def test_a_small_blocked_corner_is_a_warning(self):
        found = self.found("User-agent: *\nAllow: /\n\nUser-agent: OAI-SearchBot\nDisallow: /about/\n")
        self.assertEqual([i[0] for i in found], ["warning"])

    def test_a_crawler_without_its_own_group_is_not_reported(self):
        self.assertEqual(self.found("User-agent: *\nDisallow: /about/\n"), [])


class TestSitemapAndClosedPages(unittest.TestCase):
    url = SITE + "/rent/cologne/"

    def test_a_closed_section_still_in_the_sitemap_is_critical(self):
        issues = [("info", self.url, "noindex", "x")]
        out = checks.closed_off_map(issues, [self.url])
        self.assertEqual(out[0][0], "critical")

    def test_a_print_page_in_the_sitemap_stays_info(self):
        url = SITE + "/rent/print/"
        out = checks.closed_off_map([("info", url, "noindex", "x")], [url])
        self.assertEqual(out[0][0], "info")

    def test_a_tracking_query_in_the_sitemap_still_lists_the_page(self):
        issues = [("critical", self.url, "noindex", "x")]
        out = checks.closed_off_map(issues, [self.url + "?utm_source=feed", SITE + "/"])
        self.assertEqual(out[0][0], "critical")

    def test_an_incomplete_sitemap_does_not_lower_noindex(self):
        issues = [("critical", self.url, "noindex", "x")]
        self.assertEqual(checks.closed_off_map(issues, [SITE + "/"], complete=False)[0][0],
                         "critical")
        self.assertEqual(checks.closed_off_map(issues, [SITE + "/"])[0][0], "info")

    def test_a_closed_template_section_in_the_sitemap_fails_strict(self):
        folder = tempfile.mkdtemp(prefix="indexgap-125-")
        self.addCleanup(shutil.rmtree, folder, True)
        body = "<p>" + " ".join(f"word{i}" for i in range(400)) + "</p>"
        urls = [SITE + "/"]
        pages = {"index.html": "<h1>Home</h1>" + body}
        for section, n, head in (("rent", 20, '<meta name="robots" content="noindex">'),
                                 ("buy", 21, "")):
            for i in range(n):
                pages[f"{section}/city{i}/index.html"] = (
                    f"<head><title>{section} in city {i} for families</title>{head}</head>"
                    f"<h1>{section} {i}</h1><p>{section} city{i} unique{i} text.</p>" + body)
                urls.append(f"{SITE}/{section}/city{i}/")
        for name, text in pages.items():
            path = os.path.join(folder, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(f"<!doctype html><html lang=\"en\">{text}</html>")
        sitemap = os.path.join(folder, "sitemap.xml")
        with open(sitemap, "w", encoding="utf-8") as fh:
            fh.write('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                     + "".join(f"<url><loc>{u}</loc></url>" for u in urls) + "</urlset>")
        issues = run_check(folder, "--sitemap", sitemap)
        levels = {i["level"] for i in issues if i["code"] == "noindex"}
        self.assertEqual(levels, {"critical"})


class TestRedirectStubs(Demo):
    def test_a_refresh_inside_a_script_string_is_not_a_stub(self):
        tag = "<script>var f = '<meta http-equiv=\"refresh\" content=\"0;url=/rent/\">';</script>"
        self.edit("hamburg", lambda h: h.replace("</body>", tag + "</body>", 1))
        self.assertEqual(checks.redirect_target(self.page("hamburg")), "")

    def test_a_refresh_inside_a_script_of_a_large_page_is_not_a_stub(self):
        """Исходник больше 4 КБ хранится выжимкой: тег из скрипта в неё не попадает."""
        tag = ("<script>var f = '<meta http-equiv=\"refresh\" content=\"0;url=/rent/\">';"
               + "/*" + "x" * 6000 + "*/</script>")
        self.edit("hamburg", lambda h: h.replace("</body>", tag + "</body>", 1))
        self.assertEqual(checks.redirect_target(self.page("hamburg")), "")

    def test_a_refresh_inside_a_template_is_not_a_stub(self):
        tag = '<template><meta http-equiv="refresh" content="0;url=/rent/"></template>'
        self.edit("hamburg", lambda h: h.replace("</body>", tag + "</body>", 1))
        self.assertEqual(checks.redirect_target(self.page("hamburg")), "")

    def test_a_refresh_to_itself_is_not_a_stub(self):
        tag = '<meta http-equiv="refresh" content="1;url=/rent/hamburg/">'
        self.edit("hamburg", lambda h: h.replace("</head>", tag + "</head>", 1))
        self.assertEqual(checks.redirect_target(self.page("hamburg")), "")

    def test_a_live_refresh_is_still_a_stub(self):
        tag = '<meta http-equiv="refresh" content="0;url=/rent/">'
        self.edit("hamburg", lambda h: h.replace("</head>", tag + "</head>", 1))
        self.assertEqual(checks.redirect_target(self.page("hamburg")), SITE + "/rent/")


class TestSnippetHeader(Demo):
    def test_headers_nosnippet_reaches_the_pages(self):
        self.write("_headers", "/rent/*\n  X-Robots-Tag: nosnippet\n")
        by_url = {p.url: p for p in self.pages()}
        self.assertTrue(by_url[SITE + "/rent/berlin/"].nosnippet)
        self.assertFalse(by_url[SITE + "/about/"].nosnippet)

    def test_vercel_max_snippet_zero_reaches_the_pages(self):
        self.write("vercel.json", json.dumps({"headers": [{
            "source": "/rent/(.*)",
            "headers": [{"key": "X-Robots-Tag", "value": "max-snippet:0"}]}]}))
        self.assertTrue(self.page("berlin").nosnippet)

    def test_a_snippet_rule_for_another_bot_does_not_apply(self):
        self.write("_headers", "/rent/*\n  X-Robots-Tag: bingbot: nosnippet\n")
        self.assertFalse(self.page("berlin").nosnippet)


class TestOtherDrafts(unittest.TestCase):
    def test_every_draft_marker_says_why(self):
        folder = tempfile.mkdtemp(prefix="indexgap-125-")
        self.addCleanup(shutil.rmtree, folder, True)
        marks = {"munich": "draft: true", "hamburg": "published: false",
                 "cologne": "status: wip", "frankfurt": "publishDate: 2099-01-01",
                 "dresden": ""}
        for slug, mark in marks.items():
            with open(os.path.join(folder, f"{slug}.md"), "w", encoding="utf-8") as fh:
                fh.write(f"---\ntitle: \"Renting in {slug}: rent and deposit\"\n{mark}\n---\n\n"
                         f"# Renting in {slug}\n\nA flat in {slug} costs a fair amount.\n")
        issues = run_check(folder)
        drafts = {i["url"].rstrip("/").rsplit("/", 1)[-1]: i["level"]
                  for i in issues if i["code"] == "still-draft"}
        self.assertEqual(drafts, {"munich": "critical", "hamburg": "critical",
                                  "cologne": "critical", "frankfurt": "info"})


# ============================================================================
# test_127_closed.py
#
# 1.27: закрытые страницы, sitemap и noindex-group.
#
# * sitemap сборки, который называет одну главную или адреса `localhost:3000`,
#   не доказывает, что закрытые страницы убраны намеренно.
# * Большие закрытые ветки каталога не уходят тихо в сведения мимо
#   `noindex-group`.
# * Портфель считает закрытые страницы так же, как `check`, и находит
#   `robots.txt.body` сборки Next.js.
# * Шаблоны закрытых веток несут риск группы; база не считает «исчезнувшими»
#   страницы, которые группа поглотила, а принятая группа не принимает молча
#   ветку, закрытую после базы.
# ============================================================================


WORDS = ("river harbor market tower garden bridge station north south east west copper "
         "silver amber violet maple cedar pine birch oak willow falcon heron otter").split()


def run(argv):
    with mock.patch.object(sys, "stdout", io.StringIO()) as printed:
        code = cli.main(argv)
    return code, printed.getvalue()


def run_check_closed127(folder, *extra):
    out = os.path.join(folder + "-out", "r.json")
    code, printed = run(["check", folder, "--site", SITE, "--out", out, *extra])
    with open(out, encoding="utf-8") as fh:
        return json.load(fh), printed, code


def counts(result):
    return Counter((i["level"], i["code"]) for i in result["issues"]
                   if i["code"] in ("noindex", "noindex-group"))


def sitemap(urls):
    return ('<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            + "".join(f"<url><loc>{u}</loc></url>" for u in urls) + "</urlset>")


def catalogue(folder, branches=13, per=5, closed=4, names=None, map_mode=None):
    """Каталог `/visa/<ветка>/qNN/`; первые `closed` веток закрыты noindex."""
    names = names or [f"c{n:02d}" for n in range(branches)]
    listed = ["/", "/visa/"]
    hub = []

    def write(path, title, body, shut=False):
        d = os.path.join(folder, path.strip("/"))
        os.makedirs(d, exist_ok=True)
        robots = '<meta name="robots" content="noindex">' if shut else ""
        with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
                     f'<title>{title}</title><meta name="description" content="{title} '
                     f'explained in detail for travellers and residents alike.">'
                     f'<link rel="canonical" href="{SITE}{path}">{robots}</head><body>'
                     f'<nav><a href="/">Home</a> <a href="/visa/">Visa</a></nav><main>'
                     f'<h1>{title}</h1><p>{body}</p></main></body></html>')

    for i, name in enumerate(names):
        for q in range(per):
            path = f"/visa/{name}/q{q:02d}/"
            r = random.Random(i * 1000 + q)
            write(path, f"Visa {name} question {q}",
                  " ".join(r.choice(WORDS) for _ in range(260)), i < closed)
            hub.append(path)
            if i >= closed or map_mode == "all":
                listed.append(path)
    links = "".join(f' <a href="{p}">{p}</a>' for p in hub)
    r = random.Random(7)
    write("/", "Home of the demo visa guide",
          " ".join(r.choice(WORDS) for _ in range(260)) + links)
    write("/visa/", "Visa hub", " ".join(r.choice(WORDS) for _ in range(260)) + links)
    if map_mode:
        with open(os.path.join(folder, "sitemap.xml"), "w", encoding="utf-8") as fh:
            fh.write(sitemap(SITE + u for u in listed))
    return folder


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="indexgap-127-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def path(self, name):
        return os.path.join(self.tmp, name)

    def demo(self):
        folder = self.path("site")
        shutil.copytree(DEMO, folder)
        return folder


class SitemapTrust(Base):
    """«Нет в sitemap» значит «убрана намеренно» только для полного списка."""

    def test_stale_build_sitemap_does_not_lower_noindex(self):
        folder = self.demo()
        with open(os.path.join(folder, "sitemap.xml"), "w", encoding="utf-8") as fh:
            fh.write(sitemap([SITE + "/"]))
        result, printed, _ = run_check_closed127(folder)
        self.assertEqual(counts(result)[("critical", "noindex")], 1)
        self.assertIn("noindex не сверен с sitemap", printed)
        self.assertNotIn("понижены до сведений", printed)

    def test_stale_build_sitemap_keeps_the_group_critical(self):
        folder = catalogue(self.path("g"))
        with open(os.path.join(folder, "sitemap.xml"), "w", encoding="utf-8") as fh:
            fh.write(sitemap([SITE + "/"]))
        result, _, _ = run_check_closed127(folder)
        self.assertEqual(counts(result)[("critical", "noindex-group")], 1)

    def test_sitemap_for_another_host_does_not_lower_noindex(self):
        folder = self.demo()
        path = os.path.join(folder, "sitemap.xml")
        with open(path, encoding="utf-8") as fh:
            body = fh.read()
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(body.replace(SITE, "http://localhost:3000"))
        for extra in ((), ("--sitemap", path)):
            result, _, _ = run_check_closed127(folder, *extra)
            self.assertEqual(counts(result)[("critical", "noindex")], 1, extra)

    def test_full_sitemap_still_lowers_unlisted_noindex(self):
        folder = catalogue(self.path("g"), map_mode="open")
        result, printed, _ = run_check_closed127(folder)
        got = counts(result)
        self.assertEqual(got[("info", "noindex-group")], 1)
        self.assertEqual(got[("critical", "noindex-group")], 0)
        group = [i for i in result["issues"] if i["code"] == "noindex-group"][0]
        self.assertIn("сведением. В sitemap их нет", group["message"])

    def test_listed_group_is_counted_once_and_no_negative_note(self):
        folder = catalogue(self.path("g"), map_mode="all")
        result, printed, _ = run_check_closed127(folder)
        got = counts(result)
        self.assertEqual(got[("critical", "noindex-group")], 1)
        self.assertEqual(got[("critical", "noindex")], 0)
        self.assertNotIn(": -", printed)
        self.assertNotIn("понижены до сведений", printed)


class LargeBranches(Base):
    """Двадцать вопросов на страну — та же авария, что и пять."""

    def test_large_closed_branches_form_a_group(self):
        small = run_check_closed127(catalogue(self.path("small"), per=5))[0]
        large = run_check_closed127(catalogue(self.path("large"), per=20))[0]
        self.assertEqual(counts(small)[("critical", "noindex-group")], 1)
        self.assertEqual(counts(large)[("critical", "noindex-group")], 1)
        self.assertEqual(counts(large)[("info", "noindex")], 80)

    def test_closed_documentation_versions_stay_a_decision(self):
        names = ["1.0", "1.1", "1.2", "1.3"] + [f"topic{n}" for n in range(9)]
        result = run_check_closed127(catalogue(self.path("docs"), per=20, names=names))[0]
        self.assertEqual(counts(result)[("critical", "noindex-group")], 0)
        self.assertEqual(counts(result)[("critical", "noindex")], 0)

    def test_section_note_dropped_when_sitemap_raises_it(self):
        folder = self.path("old")
        catalogue(folder, branches=3, per=10, closed=0)
        for n in range(20):
            d = os.path.join(folder, "old", f"p{n}")
            os.makedirs(d)
            with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as fh:
                fh.write(f'<html><head><title>Old page {n}</title>'
                         f'<meta name="robots" content="noindex"></head>'
                         f'<body><p>{" ".join(WORDS * 5)}</p></body></html>')
        urls = [SITE + "/", SITE + "/visa/"]
        urls += [f"{SITE}/visa/c{b:02d}/q{q:02d}/" for b in range(3) for q in range(10)]
        urls += [f"{SITE}/old/p{n}/" for n in range(20)]
        path = self.path("map.xml")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(sitemap(urls))
        result, printed, _ = run_check_closed127(folder, "--sitemap", path)
        self.assertEqual(counts(result)[("critical", "noindex")], 20)
        self.assertNotIn("раздел /old/", printed)


class Portfolio(Base):
    """Портфель и `check` дают один счёт."""

    def portfolio(self, spec):
        path = self.path("pf.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"projects": [spec]}, fh)
        out = self.path("pf-out/p.json")
        code, _ = run(["portfolio", path, "--out", out, "--strict"])
        with open(out, encoding="utf-8") as fh:
            return json.load(fh)["projects"][0], code

    def test_next_robots_body_is_read(self):
        folder = self.demo()
        for name in ("robots.txt", "sitemap.xml"):
            path = os.path.join(folder, name)
            with open(path, encoding="utf-8") as fh:
                body = fh.read()
            os.remove(path)
            os.makedirs(path)
            with open(path + ".body", "w", encoding="utf-8") as fh:
                fh.write(body)
        check = run_check_closed127(folder)[0]
        project, _ = self.portfolio({"name": "next", "root": folder, "site": SITE})
        crit = sum(1 for i in check["issues"] if i["level"] == "critical")
        self.assertEqual(project["counts"].get("critical", 0), crit)

    def test_group_collapsed_like_check(self):
        folder = catalogue(self.path("g"))
        project, _ = self.portfolio({"name": "g", "root": folder, "site": SITE})
        self.assertEqual(project["counts"].get("critical", 0), 1)

    def test_listed_closed_section_stays_critical(self):
        folder = self.path("old")
        catalogue(folder, branches=3, per=10, closed=0)
        for n in range(20):
            d = os.path.join(folder, "old", f"p{n}")
            os.makedirs(d)
            with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as fh:
                fh.write(f'<html><head><title>Old page {n}</title>'
                         f'<meta name="robots" content="noindex"></head>'
                         f'<body><p>{" ".join(WORDS * 5)}</p></body></html>')
        urls = [SITE + "/", SITE + "/visa/"]
        urls += [f"{SITE}/visa/c{b:02d}/q{q:02d}/" for b in range(3) for q in range(10)]
        urls += [f"{SITE}/old/p{n}/" for n in range(20)]
        path = self.path("map.xml")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(sitemap(urls))
        project, code = self.portfolio({"name": "old", "root": folder, "site": SITE,
                                        "sitemap": path})
        self.assertGreaterEqual(project["counts"].get("critical", 0), 20)
        self.assertEqual(code, 1)

    def test_profile_title_is_translated(self):
        from indexgap import i18n
        folder = catalogue(self.path("g"))
        self.addCleanup(i18n.set_lang, "ru")
        with mock.patch.dict(os.environ, {"INDEXGAP_LANG": "en"}):
            i18n.set_lang("en")
            project, _ = self.portfolio({"name": "g", "root": folder, "site": SITE})
        self.assertNotRegex(project["profile_title"], "[А-Яа-я]")


class TemplatesAndBaseline(Base):
    def test_closed_branch_templates_carry_group_risk(self):
        result = run_check_closed127(catalogue(self.path("g"), per=12))[0]
        risk = {t["pattern"]: t["risk"] for t in result["templates"]}
        self.assertGreater(risk["/visa/c00/*/"], 50)
        self.assertGreater(risk["/visa/c00/*/"], risk["/visa/c09/*/"])

    def test_pages_absorbed_into_a_group_are_not_gone(self):
        before = run_check_closed127(catalogue(self.path("a"), closed=2, per=12))[0]
        base = self.path("a-out/r.json")
        after = run_check_closed127(catalogue(self.path("b"), closed=3, per=12),
                          "--baseline", base)[0]
        fixed = Counter((i["level"], i["code"]) for i in after["baseline"]["fixed"])
        self.assertEqual(fixed[("critical", "noindex")], 0)
        self.assertEqual(counts(before)[("critical", "noindex")], 24)
        new = Counter((i["level"], i["code"]) for i in after["baseline"]["new"])
        self.assertEqual(new[("info", "noindex")], 12)
        self.assertEqual(new[("critical", "noindex-group")], 1)

    def test_accepted_group_does_not_accept_a_newly_closed_branch(self):
        ignore = {"ignore": {"noindex-group": ["/visa/"]}}
        first = catalogue(self.path("a"), closed=3, per=8)
        second = catalogue(self.path("b"), closed=4, per=8)
        for folder in (first, second):
            with open(os.path.join(folder, "indexgap.json"), "w", encoding="utf-8") as fh:
                json.dump(ignore, fh)
        _, _, code = run_check_closed127(first, "--strict")
        self.assertEqual(code, 0)
        base = self.path("a-out/r.json")
        result, _, code = run_check_closed127(second, "--strict", "--baseline", base)
        new = Counter((i["level"], i["code"]) for i in result["baseline"]["new"])
        self.assertEqual(new[("critical", "noindex")], 8)
        self.assertEqual(code, 1)
        # Те же ветки, что в базе, — принятый долг, сборку не валят.
        _, _, code = run_check_closed127(first, "--strict", "--baseline", base)
        self.assertEqual(code, 0)


class Helpers(unittest.TestCase):
    def test_group_message_ends_sentences(self):
        from indexgap.subject import Said
        issues = [("critical", "/visa/", "noindex-group",
                   Said("в /visa/ закрыты ветки — тогда находка станет сведением",
                        [SITE + "/visa/a/q/"]))]
        out = checks.closed_off_map(issues, [SITE + "/"])
        self.assertIn("сведением. В sitemap", out[0][3])


# ============================================================================
# test_128_canonhost.py
#
# 1.28: canonical на `http://` или `www.`-версию той же страницы.
#
# `url_key` снимает схему и `www.`, и такой canonical считался «на себя»:
# страница уезжала в sitemap без единой находки. Теперь адрес сверяется с тем,
# как называет себя сам сайт в canonical (большинство страниц), а не с --site:
#
# * страница, чей canonical пишет другую схему или хост, — canonical-elsewhere
#   (warning) и не идёт в sitemap;
# * весь сайт пишет один адрес, отличный от --site, — одна заметка о сайте,
#   а не находка на каждой странице;
# * сайты, где всё согласовано, молчат.
# ============================================================================


CITIES = ("berlin", "munich", "hamburg", "cologne", "dresden", "bremen")


def page(slug, canonical=None, description=True):
    head = ""
    if canonical is not None:
        head += f'<link rel="canonical" href="{canonical}">'
    if description:
        head += f'<meta name="description" content="Rooms and flats to rent in {slug}, prices and districts.">'
    words = " ".join(f"{slug} district{i} street{i} rent{i}" for i in range(80))
    return (f'<!doctype html><html lang="en"><head><title>Renting a flat in {slug} today</title>'
            f'{head}</head><body><h1>Rent in {slug}</h1><p>{words}</p>'
            + "".join(f'<a href="/rent/{c}/">{c}</a>' for c in CITIES)
            + '<a href="/">home</a></body></html>')


class CanonicalHost(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-128c-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def write(self, rel, html):
        path = os.path.join(self.dir, rel, "index.html") if rel else os.path.join(self.dir, "index.html")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(html)

    def build(self, origin=SITE, odd=None, relative=False):
        """Сайт: главная и шесть городов; `odd` — {город: canonical}."""
        odd = odd or {}
        self.write("", page("home", "/" if relative else origin + "/"))
        for city in CITIES:
            own = f"/rent/{city}/" if relative else f"{origin}/rent/{city}/"
            self.write(f"rent/{city}", page(city, odd.get(city, own)))

    def check(self, site=SITE):
        out = os.path.join(self.dir, "out", "r.json")
        with mock.patch.object(sys, "stdout", io.StringIO()):
            cli.main(["check", self.dir, "--site", site, "--out", out])
        with open(out, encoding="utf-8") as fh:
            return json.load(fh)

    def sitemap(self, site=SITE):
        out = os.path.join(self.dir, "out-sm")
        with mock.patch.object(sys, "stdout", io.StringIO()):
            cli.main(["sitemap", self.dir, "--site", site, "--out", out])
        with open(os.path.join(out, "sitemap.xml"), encoding="utf-8") as fh:
            return fh.read()

    @staticmethod
    def canon(data):
        return [i for i in data["issues"] if i["code"] == "canonical-elsewhere"]

    @staticmethod
    def site_notes(data):
        return [n for n in data["notes"] if "--site" in str(n) and "canonical" in str(n)]

    # ── находки ────────────────────────────────────────────────────────────
    def test_http_canonical_among_https_is_flagged(self):
        self.build(odd={"berlin": "http://demo.example/rent/berlin/"})
        found = self.canon(self.check())
        self.assertEqual([(i["level"], i["url"]) for i in found],
                         [("warning", SITE + "/rent/berlin/")])
        self.assertIn("http://demo.example/rent/berlin/", found[0]["message"])
        self.assertNotIn("/rent/berlin/", self.sitemap())

    def test_www_canonical_among_bare_host_is_flagged(self):
        self.build(odd={"munich": "https://www.demo.example/rent/munich/"})
        found = self.canon(self.check())
        self.assertEqual([i["url"] for i in found], [SITE + "/rent/munich/"])
        xml = self.sitemap()
        self.assertNotIn("/rent/munich/", xml)
        self.assertIn("/rent/berlin/", xml)

    def test_odd_page_against_dominant_origin_not_against_site(self):
        # Сайт целиком на www., --site без него: из ряда выбивается только
        # страница без www.
        www = "https://www.demo.example"
        self.build(origin=www, odd={"dresden": "https://demo.example/rent/dresden/"})
        data = self.check()
        self.assertEqual([i["url"] for i in self.canon(data)], [SITE + "/rent/dresden/"])
        self.assertEqual(len(self.site_notes(data)), 1)

    def test_no_majority_falls_back_to_site(self):
        # Канонических адресов два, и они разные: мерило — --site.
        self.write("", page("home"))
        for city in CITIES:
            self.write(f"rent/{city}", page(city))
        self.write("rent/berlin", page("berlin", "http://demo.example/rent/berlin/"))
        self.write("rent/munich", page("munich", "https://www.demo.example/rent/munich/"))
        found = self.canon(self.check())
        self.assertEqual(sorted(i["url"] for i in found),
                         [SITE + "/rent/berlin/", SITE + "/rent/munich/"])

    def test_odd_page_keeps_its_other_findings(self):
        # Ошибочный canonical — не намеренное закрытие: остальное о странице
        # остаётся в отчёте.
        self.build(odd={"berlin": "http://demo.example/rent/berlin/"})
        self.write("rent/berlin", page("berlin", "http://demo.example/rent/berlin/",
                                       description=False))
        codes = {i["code"] for i in self.check()["issues"]
                 if i["url"] == SITE + "/rent/berlin/"}
        self.assertIn("no-description", codes)

    def test_indexable_origin_switch(self):
        self.build(odd={"berlin": "http://demo.example/rent/berlin/"})
        pages, _ = load_pages(self.dir, SITE)
        closed = sorted(p.url for p in pages if not publish.indexable(p))
        self.assertEqual(closed, [SITE + "/rent/berlin/"])
        self.assertTrue(all(publish.indexable(p, origin=False) for p in pages))

    # ── сайты, где всё в порядке ───────────────────────────────────────────
    def test_consistent_site_is_quiet(self):
        self.build()
        data = self.check()
        self.assertEqual(self.canon(data), [])
        self.assertEqual(self.site_notes(data), [])
        xml = self.sitemap()
        for city in CITIES:
            self.assertIn(f"/rent/{city}/", xml)

    def test_relative_canonicals_are_quiet(self):
        self.build(relative=True)
        data = self.check()
        self.assertEqual(self.canon(data), [])
        self.assertEqual(self.site_notes(data), [])

    def test_whole_site_on_www_is_one_note_not_per_page(self):
        self.build(origin="https://www.demo.example")
        data = self.check()
        self.assertEqual(self.canon(data), [])
        notes = self.site_notes(data)
        self.assertEqual(len(notes), 1)
        self.assertIn("https://www.demo.example", notes[0])
        xml = self.sitemap()
        for city in CITIES:
            self.assertIn(f"/rent/{city}/", xml)

    def test_whole_site_on_http_is_one_note_not_per_page(self):
        self.build(origin="http://demo.example")
        data = self.check()
        self.assertEqual(self.canon(data), [])
        self.assertEqual(len(self.site_notes(data)), 1)

    def test_site_given_with_www_but_pages_without_is_one_note(self):
        self.build()
        data = self.check(site="https://www.demo.example")
        self.assertEqual(self.canon(data), [])
        self.assertEqual(len(self.site_notes(data)), 1)

    def test_default_port_and_case_are_the_same_address(self):
        self.build(odd={"berlin": "https://demo.example:443/rent/berlin/",
                        "munich": "https://DEMO.example/rent/munich/"})
        data = self.check()
        self.assertEqual(self.canon(data), [])
        self.assertEqual(self.site_notes(data), [])

    def test_mixed_relative_and_absolute_same_origin_is_quiet(self):
        self.build(relative=True, odd={"berlin": SITE + "/rent/berlin/",
                                       "munich": SITE + "/rent/munich/"})
        self.assertEqual(self.canon(self.check()), [])

    def test_pages_without_canonical_are_quiet(self):
        self.write("", page("home"))
        for city in CITIES:
            self.write(f"rent/{city}", page(city))
        data = self.check()
        self.assertEqual(self.canon(data), [])
        self.assertEqual(self.site_notes(data), [])


# ============================================================================
# test_128_selfcanon.py
#
# 1.28: canonical на саму страницу в форме, которой раскладка файлов не отдаёт.
#
# `about.html` с canonical `/about/` и `a/index.html` с canonical `/a.html` —
# это 404 на GitHub Pages, S3 и nginx, `a/index.html` с canonical `/a` —
# редирект на `/a/`. Свой адрес страница по-прежнему берёт из canonical (он
# уходит в sitemap, ссылки в той же форме не отмечаются), но теперь об этом
# говорит находка `canonical-form`. Хостинг, который форму сводит сам
# (vercel.json, правило перенаправления, firebase.json, сервер Next.js), её
# глушит.
# ============================================================================


WORDS_SELFCANON128 = " ".join("слово%d" % i for i in range(200))


def doc(title, links=(), canonical=None, head=""):
    nav = " ".join('<a href="%s">ссылка %s</a>' % (l, l) for l in links)
    if canonical is not None:
        head += '<link rel="canonical" href="%s">' % canonical
    return ('<!doctype html><html lang="ru"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width">'
            '<title>%s</title><meta name="description" content="Описание страницы %s '
            'для проверки, достаточно длинное, чтобы не быть коротким.">%s</head>'
            '<body><nav>%s</nav><main><h1>%s</h1><p>%s</p></main></body></html>'
            % (title, title, head, nav, title, WORDS_SELFCANON128))


class BaseSelfcanon128(unittest.TestCase):
    site = SITE

    def setUp(self):
        self.top = tempfile.mkdtemp(prefix="indexgap-128-")
        self.dir = os.path.join(self.top, "site")
        os.makedirs(self.dir)
        self.addCleanup(shutil.rmtree, self.top, True)

    def check(self, folder=None):
        folder = folder or self.dir
        out = os.path.join(self.top, "r.json")
        with mock.patch.object(sys, "stdout", io.StringIO()):
            cli.main(["check", folder, "--site", self.site, "--out", out])
        with open(out, encoding="utf-8") as fh:
            data = json.load(fh)
        return data["issues"]

    def found(self, folder=None):
        return sorted(i["url"] for i in self.check(folder) if i["code"] == "canonical-form")

    def codes(self, folder=None):
        return {i["code"] for i in self.check(folder)}

    def flat(self, form, folder=None):
        """about.html и pricing.html с canonical и ссылками в форме `form`."""
        folder = folder or self.dir
        links = ["/about" + form, "/pricing" + form]
        write(folder, "index.html", doc("Главная", links, SITE + "/"))
        for name in ("about", "pricing"):
            write(folder, name + ".html",
                  doc(name, ["/"] + links, SITE + "/" + name + form))

    def folder(self, form, folder=None):
        """a/index.html и b/index.html с canonical и ссылками в форме `form`."""
        folder = folder or self.dir
        links = ["/a" + form, "/b" + form]
        write(folder, "index.html", doc("Главная", links, SITE + "/"))
        for name in ("a", "b"):
            write(folder, name + "/index.html",
                  doc(name, ["/"] + links, SITE + "/" + name + form))


class Reported(BaseSelfcanon128):
    def test_flat_file_with_slash_canonical(self):
        self.flat("/")
        issues = self.check()
        found = [i for i in issues if i["code"] == "canonical-form"]
        self.assertEqual(sorted(i["url"] for i in found),
                         [SITE + "/about/", SITE + "/pricing/"])
        self.assertIn("/about.html", found[0]["message"] + found[1]["message"])
        self.assertIn("404", found[0]["message"])
        # Ссылки в той же форме, что и canonical, — одна находка, а не две.
        self.assertNotIn("wrong-link-form", {i["code"] for i in issues})

    def test_adoption_is_kept(self):
        # Адрес страницы — по-прежнему её canonical: sitemap и hreflang
        # с ним согласны.
        self.flat("/")
        pages, _ = core.load_pages(self.dir, SITE)
        self.assertIn(SITE + "/about/", {p.url for p in pages})

    def test_flat_file_with_index_canonical(self):
        write(self.dir, "index.html", doc("Главная", ["/about.html"], SITE + "/"))
        write(self.dir, "about.html", doc("about", ["/"], SITE + "/about/index.html"))
        self.assertEqual(self.found(), [SITE + "/about/index.html"])

    def test_folder_page_with_bare_canonical_is_a_redirect(self):
        self.folder("")
        issues = [i for i in self.check() if i["code"] == "canonical-form"]
        self.assertEqual(sorted(i["url"] for i in issues), [SITE + "/a", SITE + "/b"])
        self.assertIn("/a/", issues[0]["message"])
        self.assertIn("редирект", issues[0]["message"])

    def test_folder_page_with_file_canonical(self):
        write(self.dir, "index.html", doc("Главная", ["/a/"], SITE + "/"))
        write(self.dir, "a/index.html", doc("a", ["/"], SITE + "/a.html"))
        self.assertEqual(self.found(), [SITE + "/a.html"])

    def test_empty_vercel_json_keeps_the_flat_case(self):
        # Vercel без настроек отдаёт `a/index.html` и по /a, но `about.html`
        # по /about/ — нет.
        self.flat("/")
        write(self.dir, "vercel.json", "{}")
        self.assertEqual(len(self.found()), 2)


class Quiet(BaseSelfcanon128):
    def test_flat_file_in_its_own_forms(self):
        for form in (".html", ""):
            with self.subTest(form=form):
                shutil.rmtree(self.dir)
                self.flat(form)
                self.assertEqual(self.found(), [])

    def test_folder_page_with_slash_or_index_canonical(self):
        self.folder("/")
        self.assertEqual(self.found(), [])
        write(self.dir, "c/index.html", doc("c", ["/"], SITE + "/c/index.html"))
        self.assertEqual(self.found(), [])

    def test_home_page(self):
        write(self.dir, "index.html", doc("Главная", ["/about/"], SITE))
        write(self.dir, "about/index.html", doc("about", ["/"], SITE + "/about/"))
        self.assertEqual(self.found(), [])

    def test_vercel_rewrites_forms(self):
        for config in ('{"trailingSlash": true}', '{"cleanUrls": true}'):
            with self.subTest(config=config):
                shutil.rmtree(self.dir)
                self.flat("/")
                write(self.dir, "vercel.json", config)
                self.assertEqual(self.found(), [])

    def test_vercel_or_azure_serve_folder_without_slash(self):
        for name in ("vercel.json", "staticwebapp.config.json"):
            with self.subTest(name=name):
                shutil.rmtree(self.dir)
                self.folder("")
                write(self.dir, name, "{}")
                self.assertEqual(self.found(), [])

    def test_vercel_json_beside_the_build(self):
        self.folder("")
        write(self.top, "vercel.json", "{}")
        self.assertEqual(self.found(), [])

    def test_redirect_rule_catches_the_address(self):
        self.flat("/")
        write(self.dir, "_redirects", "/about/ /about.html 200\n/pricing/ /pricing.html 200\n")
        self.assertEqual(self.found(), [])

    def test_netlify_toml_rule(self):
        self.folder("")
        write(self.top, "netlify.toml",
              '[[redirects]]\nfrom = "/*"\nto = "/:splat/"\nstatus = 301\n')
        self.assertEqual(self.found(), [])

    def test_firebase_clean_urls(self):
        for hosting in ('{"hosting": {"public": "site", "trailingSlash": true}}',
                        '{"hosting": [{"site": "x", "cleanUrls": true}]}'):
            with self.subTest(hosting=hosting):
                shutil.rmtree(self.dir)
                self.flat("/")
                write(self.top, "firebase.json", hosting)
                self.assertEqual(self.found(), [])

    def test_app_server_build(self):
        # `.next/server/app` отдаёт сервер Next.js по своим маршрутам:
        # `about.html` выходит по /about/ при `trailingSlash: true`.
        app = os.path.join(self.top, "proj", ".next", "server", "app")
        self.flat("/", app)
        write(app, "about.rsc", "0:[]")
        self.assertEqual(self.found(app), [])

    def test_routes_manifest_marks_app_server(self):
        app = os.path.join(self.top, "build", "server", "app")
        self.flat("/", app)
        write(os.path.join(self.top, "build"), "routes-manifest.json", "{}")
        self.assertEqual(self.found(app), [])

    def test_source_folder(self):
        # Исходники Jekyll: `about.html` с `permalink: /about/` выйдет папкой.
        self.flat("/")
        write(self.dir, "_config.yml", "permalink: pretty\n")
        self.assertEqual(self.found(), [])

    def test_noindex_page(self):
        write(self.dir, "index.html", doc("Главная", ["/about/"], SITE + "/"))
        write(self.dir, "about.html", doc("about", ["/"], SITE + "/about/",
                                          '<meta name="robots" content="noindex">'))
        self.assertEqual(self.found(), [])

    def test_canonical_to_another_page_is_not_this_finding(self):
        write(self.dir, "index.html", doc("Главная", ["/about.html", "/team.html"], SITE + "/"))
        write(self.dir, "about.html", doc("about", ["/"], SITE + "/team/"))
        write(self.dir, "team.html", doc("team", ["/"], SITE + "/team.html"))
        self.assertEqual(self.found(), [])


class BasePath(BaseSelfcanon128):
    site = SITE + "/docs"

    def test_project_site_in_folder_form(self):
        root = SITE + "/docs"
        write(self.dir, "index.html", doc("Главная", ["/docs/a/"], root + "/"))
        write(self.dir, "a/index.html", doc("a", ["/docs/"], root + "/a/"))
        self.assertEqual(self.found(), [])

    def test_project_site_with_slash_on_flat_file(self):
        root = SITE + "/docs"
        write(self.dir, "index.html", doc("Главная", ["/docs/a/"], root + "/"))
        write(self.dir, "a.html", doc("a", ["/docs/"], root + "/a/"))
        self.assertEqual(self.found(), [root + "/a/"])


class English(BaseSelfcanon128):
    def test_messages_are_translated(self):
        from indexgap import i18n
        self.addCleanup(i18n.set_lang, "ru")
        self.flat("/")
        write(self.dir, "c/index.html", doc("c", ["/"], SITE + "/c"))
        with mock.patch.dict(os.environ, {"INDEXGAP_LANG": "en"}):
            i18n.set_lang("en")
            found = [i["message"] for i in self.check() if i["code"] == "canonical-form"]
        self.assertEqual(len(found), 3)
        for message in found:
            self.assertIn("the canonical declares", message)
            self.assertNotRegex(message, "[а-яА-Я]")


# ============================================================================
# test_129_g07.py
#
# 1.29 (g07): noindex и canonical.
#
# * X-Robots-Tag: директива после `max-image-preview:large` не теряется.
# * Правило заголовков для www-зеркала не закрывает голый домен.
# * netlify.toml: `[[ headers ]]`, `values.X-Robots-Tag`, литерал в '''…'''.
# * `<meta property="robots">` — не директива.
# * diff называет заголовок источником noindex.
# * `/город/*` в _headers совпадает с %-кодированным путём страницы.
# * Закрытые разделы: половина сайта и больше — не «решение»; ветки 101…108 — не
#   версии документации; половина закрытых веток — тоже noindex-group.
# * Несколько разных canonical, canonical в <body>.
# * `//www.host/a/` и относительные canonical в голосовании за адрес сайта.
# * Шаблонные копии под другой запрос с canonical на одну страницу.
# * canonical-form: 404/410 и условные правила, `.git`, `.htm` и `index.md`.
# * NFD-canonical не становится адресом страницы.
# ============================================================================


def html(title, head="", body="", h1=None, words=150):
    text = " ".join(f"{title.split()[0].lower()} word{i} text{i}" for i in range(words))
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<title>{title}</title>{head}</head><body><h1>{h1 or title}</h1>'
            f'<p>{text}</p>{body}<a href="/">home</a></body></html>')


class BaseG07(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-129g07-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.site = os.path.join(self.dir, "site")
        os.makedirs(self.site)

    def write(self, rel, text, root=None):
        path = os.path.join(root or self.site, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def page(self, url_path, title=None, head="", body="", h1=None):
        rel = url_path.strip("/")
        rel = (rel + "/index.html") if rel else "index.html"
        self.write(rel, html(title or ("Page " + (url_path.strip("/") or "home")).replace("/", " "),
                             head, body, h1))

    def check(self, *extra, site=None):
        out = os.path.join(self.dir, "out", "r.json")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["check", site or self.site, "--site", SITE, "--out", out, *extra])
        with open(out, encoding="utf-8") as fh:
            return code, json.load(fh)

    @staticmethod
    def found(data, code):
        return sorted((i["level"], i["url"]) for i in data["issues"] if i["code"] == code)


class HeaderDirectives(unittest.TestCase):
    def test_directive_after_valued_directive(self):
        self.assertTrue(core._closes("max-image-preview:large, noindex"))
        self.assertTrue(core._closes("max-snippet:-1, noindex"))
        self.assertTrue(core._closes("unavailable_after: 2030-01-01, noindex"))
        self.assertTrue(core._unfollows("max-snippet:-1, noindex, nofollow"))
        self.assertTrue(core._hides_snippet("max-image-preview:large, nosnippet"))
        self.assertTrue(core._hides_snippet("max-video-preview: -1, nosnippet"))

    def test_bot_prefix_still_scopes(self):
        self.assertFalse(core._closes("otherbot: max-image-preview:large, noindex"))
        self.assertTrue(core._closes("googlebot: max-image-preview:large, noindex"))
        self.assertFalse(core._closes("max-image-preview:large, max-snippet:-1"))
        self.assertTrue(core._hides_snippet("max-snippet:0"))

    def test_www_rule_is_another_host(self):
        self.assertFalse(core._same_host("www.demo.example", "demo.example"))
        self.assertTrue(core._same_host("DEMO.example", "demo.example"))


class HeaderRules(BaseG07):
    def build(self, files):
        self.page("/")
        for p in ("/a/one/", "/b/one/", "/c/one/"):
            self.page(p)
        for name, text in files.items():
            self.write(name, text)

    def test_headers_with_valued_directive_close(self):
        self.build({"_headers": "/a/*\n  X-Robots-Tag: max-image-preview:large, noindex\n"})
        _, data = self.check("--no-content", "--no-aeo")
        self.assertEqual(self.found(data, "noindex"), [("critical", SITE + "/a/one/")])

    def test_www_mirror_rule_leaves_apex_open(self):
        self.build({"_headers": "https://www.demo.example/*\n  X-Robots-Tag: noindex\n"})
        _, data = self.check("--no-content", "--no-aeo")
        self.assertEqual(self.found(data, "noindex"), [])

    def test_vercel_www_host_condition_leaves_apex_open(self):
        self.build({"vercel.json": json.dumps({"headers": [{
            "source": "/(.*)", "has": [{"type": "host", "value": "www.demo.example"}],
            "headers": [{"key": "X-Robots-Tag", "value": "noindex"}]}]})})
        _, data = self.check("--no-content", "--no-aeo")
        self.assertEqual(self.found(data, "noindex"), [])

    def test_netlify_toml_spelling_variants(self):
        self.build({"netlify.toml": (
            '[[ headers ]]\n  for = "/a/*"\n  [headers.values]\n    X-Robots-Tag = "noindex"\n\n'
            '[[headers]]\n  for = "/b/*"\n  values.X-Robots-Tag = "noindex"\n\n'
            "[[headers]]\n  for = \"/c/*\"\n  [headers.values]\n    X-Robots-Tag = '''noindex'''\n")})
        _, data = self.check("--no-content", "--no-aeo")
        self.assertEqual(self.found(data, "noindex"),
                         [("critical", SITE + p) for p in ("/a/one/", "/b/one/", "/c/one/")])

    def test_unicode_rule_matches_encoded_page_path(self):
        self.page("/")
        self.page("/город/один/", title="Город один")
        self.write("_headers", "/город/*\n  X-Robots-Tag: noindex\n")
        _, data = self.check("--no-content", "--no-aeo")
        urls = [u for _, u in self.found(data, "noindex")]
        self.assertEqual(len(urls), 1)
        self.assertIn("%D0%B3%D0%BE%D1%80%D0%BE%D0%B4", urls[0])

    def test_meta_property_robots_is_not_a_directive(self):
        self.page("/")
        self.page("/p/", head='<meta property="robots" content="noindex">')
        self.page("/i/", head='<meta itemprop="robots" content="noindex">')
        self.page("/n/", head='<meta name="robots" content="noindex">')
        _, data = self.check("--no-content", "--no-aeo")
        self.assertEqual(self.found(data, "noindex"), [("critical", SITE + "/n/")])


class DiffHeaderSource(BaseG07):
    def test_diff_names_the_header(self):
        new = os.path.join(self.dir, "new")
        for root in (self.site, new):
            self.write("index.html", html("Home page"), root)
            self.write("a/one/index.html", html("Alpha one"), root)
        self.write("_headers", "/a/*\n  X-Robots-Tag: noindex\n", new)
        out = os.path.join(self.dir, "d.html")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            cli.main(["diff", self.site, new, "--site", SITE, "--no-checks", "--out", out])
        with open(os.path.join(self.dir, "d.json"), encoding="utf-8") as fh:
            items = json.load(fh)["items"]
        closed = [i for i in items if i["code"] == "page-closed"]
        self.assertEqual(len(closed), 1)
        self.assertIn("X-Robots-Tag", closed[0]["message"])
        self.assertNotIn("meta robots", closed[0]["message"])
        self.assertIn("/a/*", closed[0]["message"])


class ClosedBranches(BaseG07):
    NAMES = ("alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta")

    def build(self, names, closed, per=20):
        self.write("index.html", "<!doctype html><html><head><title>Home</title></head>"
                                 "<body><h1>Home</h1></body></html>")
        for i, name in enumerate(names):
            head = '<meta name="robots" content="noindex">' if i < closed else ""
            for q in range(per):
                self.write(f"city/{name}/q{q}/index.html",
                           f"<!doctype html><html><head><title>{name} {q}</title>{head}</head>"
                           f"<body><h1>{name} {q}</h1></body></html>")

    def critical(self, closed, names=NAMES):
        self.build(names, closed)
        code, data = self.check("--strict", "--no-content", "--no-aeo")
        crit = [i for i in data["issues"] if i["level"] == "critical"
                and i["code"] in ("noindex", "noindex-group")]
        return code, crit

    def test_more_closed_branches_never_greener(self):
        for closed in (3, 4, 7):
            with self.subTest(closed=closed):
                shutil.rmtree(self.site)
                os.makedirs(self.site)
                code, crit = self.critical(closed)
                self.assertTrue(crit)
                self.assertEqual(code, 1)

    def test_numeric_branch_names_are_catalogue(self):
        code, crit = self.critical(3, names=tuple(str(n) for n in range(101, 109)))
        self.assertEqual([i["code"] for i in crit], ["noindex-group"])
        self.assertEqual(code, 1)

    def test_version_names_still_match(self):
        from indexgap.checks import _VERSION_BRANCH
        for name in ("v3", "1.2", "3", "2.x", "2019", "next"):
            self.assertTrue(_VERSION_BRANCH.match(name), name)
        for name in ("101", "1234", "alpha"):
            self.assertFalse(_VERSION_BRANCH.match(name), name)


class CanonicalPlacement(BaseG07):
    def test_conflicting_canonicals_are_reported_and_ignored(self):
        self.page("/")
        self.page("/b/")
        self.page("/a/", head=f'<link rel="canonical" href="{SITE}/b/">'
                              f'<link rel="canonical" href="{SITE}/a/">')
        _, data = self.check("--no-content", "--no-aeo")
        notes = [i for i in data["issues"] if i["url"] == SITE + "/a/"
                 and i["code"] == "source-note" and "canonical" in i["message"]]
        self.assertEqual(len(notes), 1)
        self.assertEqual(self.found(data, "canonical-elsewhere"), [])

    def test_same_canonical_twice_is_fine(self):
        self.page("/")
        self.page("/a/", head=f'<link rel="canonical" href="{SITE}/a/">'
                              '<link rel="canonical" href="/a/">')
        _, data = self.check("--no-content", "--no-aeo")
        self.assertFalse([i for i in data["issues"] if i["code"] == "source-note"
                          and "canonical" in i["message"]])

    def test_head_canonical_wins_over_body(self):
        self.page("/")
        self.page("/b/")
        self.page("/a/", head=f'<link rel="canonical" href="{SITE}/b/">',
                  body=f'<link rel="canonical" href="{SITE}/a/">')
        _, data = self.check("--no-content", "--no-aeo")
        self.assertIn(SITE + "/a/", [u for _, u in self.found(data, "canonical-elsewhere")])

    def test_body_only_canonical_is_ignored(self):
        self.page("/")
        self.page("/c/")
        self.page("/d/", body=f'<link rel="canonical" href="{SITE}/c/">')
        _, data = self.check("--no-content", "--no-aeo")
        self.assertEqual(self.found(data, "canonical-elsewhere"), [])
        notes = [i for i in data["issues"] if i["url"] == SITE + "/d/"
                 and i["code"] == "source-note" and "<body>" in i["message"]]
        self.assertEqual(len(notes), 1)

    def test_noscript_pixel_in_head_keeps_canonical(self):
        ex = core._Extractor()
        ex.feed('<html><head><noscript><img src="/p.gif"></noscript>'
                '<link rel="canonical" href="/a/"></head><body></body></html>')
        ex.close()
        self.assertEqual((ex.canonical, ex.canonicals_in_body), ("/a/", []))


class CanonicalOrigin(BaseG07):
    CITIES = ("a", "b", "c", "d", "e", "f", "g")

    def build(self, canon):
        self.page("/", head='<link rel="canonical" href="/">')
        for c in self.CITIES:
            self.page(f"/{c}/", head=f'<link rel="canonical" href="{canon.get(c, f"/{c}/")}">')

    def flagged(self):
        _, data = self.check("--no-content", "--no-aeo")
        return [u for _, u in self.found(data, "canonical-elsewhere")], data

    def test_protocol_relative_www(self):
        self.build({"a": "//www.demo.example/a/", "b": f"{SITE}/b/"})
        urls, _ = self.flagged()
        self.assertEqual(urls, [SITE + "/a/"])

    def test_protocol_relative_same_host_is_fine(self):
        self.build({"a": "//demo.example/a/"})
        urls, _ = self.flagged()
        self.assertEqual(urls, [])

    def test_relative_canonicals_vote_for_the_site(self):
        self.build({"a": "http://demo.example/a/", "b": "http://demo.example/b/",
                    "c": f"{SITE}/c/"})
        urls, data = self.flagged()
        self.assertEqual(urls, [SITE + "/a/", SITE + "/b/"])
        self.assertFalse([n for n in data["notes"] if "--site" in str(n)])

    def test_single_http_among_relative(self):
        self.build({"a": "http://demo.example/a/"})
        urls, _ = self.flagged()
        self.assertEqual(urls, [SITE + "/a/"])


class TemplateClones(BaseG07):
    CITIES = ("berlin", "hamburg", "munich", "cologne", "dresden")

    def test_clones_with_own_titles_are_not_variants(self):
        self.page("/")
        body = ("A flat costs about the usual price a month. Landlords ask for a deposit of "
                "three months of rent and a folder with payslips and a passport. ") * 8
        for c in self.CITIES:
            self.write(f"rent/{c}/index.html",
                       f'<!doctype html><html lang="en"><head><title>Renting in {c.title()}</title>'
                       f'<link rel="canonical" href="{SITE}/rent/berlin/"></head>'
                       f'<body><h1>Renting in {c.title()}</h1><p>{body}</p>'
                       '<a href="/">home</a></body></html>')
        _, data = self.check("--no-aeo")
        found = self.found(data, "canonical-elsewhere")
        self.assertEqual(len(found), 4)
        self.assertTrue(all(level == "critical" for level, _ in found))

    def test_same_title_copy_is_still_a_variant(self):
        self.page("/")
        body = ("A flat costs about the usual price a month. Landlords ask for a deposit of "
                "three months of rent and a folder with payslips and a passport. ") * 8
        for c in ("berlin", "berlin-old"):
            self.write(f"rent/{c}/index.html",
                       '<!doctype html><html lang="en"><head><title>Renting in Berlin</title>'
                       f'<link rel="canonical" href="{SITE}/rent/berlin/"></head>'
                       f'<body><h1>Renting in Berlin</h1><p>{body}</p>'
                       '<a href="/">home</a></body></html>')
        _, data = self.check("--no-aeo")
        self.assertEqual(self.found(data, "canonical-elsewhere"),
                         [("info", SITE + "/rent/berlin-old/")])


class CanonicalForms(BaseG07):
    def flat(self, name, canonical):
        self.write(name, html("Page " + name.split(".")[0].replace("/", " "),
                              head=f'<link rel="canonical" href="{canonical}">'))

    def forms(self, *extra):
        _, data = self.check("--no-content", "--no-aeo", *extra)
        return [u for _, u in self.found(data, "canonical-form")]

    def test_closing_and_conditional_redirects_do_not_serve(self):
        self.page("/", head='<link rel="canonical" href="/">')
        for n in ("team", "jobs", "news", "info"):
            self.flat(f"{n}.html", f"/{n}/")
        self.write("_redirects", "/team/ /404.html 404\n/jobs/ /gone.html 410\n"
                                 "/news/ /news.html 301 Country=de\n/info/ /info.html 301\n")
        self.assertEqual(self.forms(), [SITE + f"/{n}/" for n in ("jobs", "news", "team")])

    def test_git_folder_is_not_a_generator(self):
        self.page("/", head='<link rel="canonical" href="/">')
        self.flat("team.html", "/team/")
        os.makedirs(os.path.join(self.site, ".git"))
        self.assertEqual(self.forms(), [SITE + "/team/"])

    def test_other_extensions_are_not_served(self):
        self.page("/", head='<link rel="canonical" href="/">')
        self.flat("about.html", "/about.htm")
        self.flat("x/index.html", "/x/index.htm")
        self.flat("z/index.html", "/z/index.md")
        self.flat("ok.html", "/ok.html")
        self.flat("y/index.html", "/y/index.html")
        self.assertEqual(self.forms(),
                         [SITE + p for p in ("/about.htm", "/x/index.htm", "/z/index.md")])


class NfdCanonical(BaseG07):
    def test_nfd_canonical_keeps_file_address(self):
        self.page("/")
        folder = unicodedata.normalize("NFC", "köln")
        nfd = "ko%CC%88ln"
        self.write(f"rent/{folder}/index.html",
                   html("Rent koeln", head=f'<link rel="canonical" href="{SITE}/rent/{nfd}/">'))
        pages, _ = core.load_pages(self.site, SITE)
        urls = [p.url for p in pages if "rent" in p.url]
        self.assertEqual(urls, [SITE + "/rent/k%C3%B6ln/"])


# ============================================================================
# test_closed_pages.py
#
# Две ошибки, найденные прогоном по живому многоязычному каталогу (4 573 страницы).
#
# Первая: корень сайта на Next.js — не главная, а заглушка-редирект на `/en`.
# Инструмент брал её за главную, не находил из неё ни одной ссылки и объявлял
# недостижимыми около трёх тысяч страниц.
#
# Вторая: сайт сознательно закрыл переводы — `noindex` и canonical на английскую
# версию. Одно правило шаблона давало семь разных находок на каждую из 1 408
# страниц, 9 722 строки — девять десятых всего отчёта. Сигнал «переводы
# запаркованы» тонул в собственных следствиях.
#
# Тесты ниже закрепляют исправление обеих и, отдельно, то, что исправление
# не прячет настоящие беды: одинокий `noindex` и открытый перевод с чужим
# canonical должны сообщаться как раньше.
# ============================================================================


SITE_CLOSEDPAGES = "https://example.com"


def html_closedpages(title, body="", head="", links=()):
    anchors = "".join(f'<a href="{href}">ссылка {i}</a>' for i, href in enumerate(links))
    return (f'<!doctype html><html lang="en"><head><title>{title}</title>'
            f'<meta name="description" content="{"описание страницы " * 6}">'
            f'{head}</head><body><main><h1>{title}</h1>'
            f'<p>{body or "Текст страницы " * 60}</p>{anchors}</main></body></html>')


class Fixture(unittest.TestCase):
    def pages(self, files):
        root = tempfile.mkdtemp(prefix="indexgap-closed-")
        self.addCleanup(shutil.rmtree, root, True)
        for rel, text in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        loaded, _ = core.load_pages(root, SITE_CLOSEDPAGES)
        return loaded

    def key(self, url):
        return core.url_key(url)


# ── главная-заглушка ──────────────────────────────────────────────────────────

REDIRECT_SHELL = ('<!doctype html><html><head><title>x</title></head><body>'
                  '<script>self.__next_f.push([1,"NEXT_REDIRECT;replace;/en;307;"])'
                  '</script></body></html>')


class TestRedirectHome(Fixture):
    def site(self, root_html):
        return self.pages({
            "index.html": root_html,
            "en/index.html": html_closedpages("Home", links=["/en/a/", "/en/b/"]),
            "en/a/index.html": html_closedpages("A", links=["/en/"]),
            "en/b/index.html": html_closedpages("B", links=["/en/"]),
        })

    def test_next_redirect_shell_is_followed_to_the_real_home(self):
        graph = checks.link_graph(self.site(REDIRECT_SHELL), SITE_CLOSEDPAGES + "/")
        self.assertEqual(self.key(graph["home"]), self.key(SITE_CLOSEDPAGES + "/en/"))
        self.assertEqual(graph["unreachable"], [])
        self.assertEqual(self.key(graph["home_redirected_from"]), self.key(SITE_CLOSEDPAGES + "/"))

    def test_meta_refresh_is_followed_too(self):
        refresh = ('<!doctype html><html><head><title>x</title>'
                   '<meta http-equiv="refresh" content="0; url=/en/"></head>'
                   '<body></body></html>')
        graph = checks.link_graph(self.site(refresh), SITE_CLOSEDPAGES + "/")
        self.assertEqual(self.key(graph["home"]), self.key(SITE_CLOSEDPAGES + "/en/"))
        self.assertEqual(graph["unreachable"], [])

    def test_a_real_home_is_left_alone(self):
        pages = self.site(html_closedpages("Root", links=["/en/"]))
        graph = checks.link_graph(pages, SITE_CLOSEDPAGES + "/")
        self.assertEqual(self.key(graph["home"]), self.key(SITE_CLOSEDPAGES + "/"))
        self.assertFalse(graph.get("home_redirected_from"))

    def test_the_redirect_is_said_out_loud(self):
        result = checks.run_all(self.site(REDIRECT_SHELL), SITE_CLOSEDPAGES + "/")
        self.assertTrue(any("/en" in n and "редирект" in n for n in result["notes"]),
                        result["notes"])

    def test_a_redirect_stub_is_not_judged_as_a_page(self):
        """
        На многоязычном каталоге `/ar/connect` и ещё восемь языков — заглушки
        `NEXT_REDIRECT` на `/en/connect`, живой сайт отдаёт 307. Каждая
        получала «нет title», «нет description», «JS-оболочка» и «canonical
        на другую страницу»: 40 находок о страницах, которых никто не увидит.
        """
        stub = REDIRECT_SHELL.replace("/en;307", "/en/a/;307")
        pages = self.site(REDIRECT_SHELL)
        pages += self.pages({"ar/a/index.html": stub})
        result = checks.run_all(pages, SITE_CLOSEDPAGES + "/")
        on_stubs = [i for i in result["issues"]
                    if self.key(i[1]) in (self.key(SITE_CLOSEDPAGES + "/"), self.key(SITE_CLOSEDPAGES + "/ar/a/"))]
        self.assertEqual(on_stubs, [])
        self.assertTrue(any("2" in n and "редирект" in n for n in result["notes"]),
                        result["notes"])


# ── запаркованные переводы ────────────────────────────────────────────────────

LANGS = ["ar", "ru", "zh", "hi", "fa", "id"]


def cluster(path):
    """Все версии страницы объявляют друг друга — как делает шаблон."""
    head = f'<link rel="alternate" hreflang="en" href="{SITE_CLOSEDPAGES}/en/{path}/">'
    head += "".join(f'<link rel="alternate" hreflang="{l}" href="{SITE_CLOSEDPAGES}/{l}/{path}/">'
                    for l in LANGS)
    return head


class TestParkedTranslations(Fixture):
    def site(self, extra=None):
        files = {
            "en/index.html": html_closedpages("Home", links=["/en/apply/"]),
            "en/apply/index.html": html_closedpages(
                "Apply", head=cluster("apply") + f'<link rel="canonical" href="{SITE_CLOSEDPAGES}/en/apply/">',
                links=["/en/"]),
        }
        for lang in LANGS:
            files[f"{lang}/apply/index.html"] = html_closedpages(
                f"Apply {lang}",
                head=cluster("apply")
                + f'<link rel="canonical" href="{SITE_CLOSEDPAGES}/en/apply/">'
                + '<meta name="robots" content="noindex, follow">')
        files.update(extra or {})
        return self.pages(files)

    def findings(self, extra=None):
        result = checks.run_all(self.site(extra), SITE_CLOSEDPAGES + "/en/")
        return result, [(i[1], i[2]) for i in result["issues"]]

    def test_one_rule_is_reported_once(self):
        result, found = self.findings()
        parked = [f for f in found if f[1] == "translations-parked"]
        self.assertEqual(len(parked), 1, found)
        message = next(i[3] for i in result["issues"] if i[2] == "translations-parked")
        self.assertIn(str(len(LANGS)), message)

    def test_its_consequences_are_not_repeated_per_page(self):
        _, found = self.findings()
        echoes = {"noindex", "canonical-elsewhere", "orphan", "unreachable", "deep",
                  "hreflang-no-self", "hreflang-canonical-conflict",
                  "hreflang-no-return", "hreflang-target-blocked"}
        on_parked = [f for f in found
                     if any(f"/{l}/apply" in f[0] for l in LANGS) and f[1] in echoes]
        self.assertEqual(on_parked, [])

    def test_a_lone_noindex_is_still_reported(self):
        """Сворачивается правило, а не любая закрытая страница."""
        _, found = self.findings({
            "en/contact/index.html": html_closedpages(
                "Contact", head='<meta name="robots" content="noindex">', links=["/en/"]),
        })
        on_contact = {f[1] for f in found if "/en/contact" in f[0]}
        self.assertIn("noindex", on_contact, found)
        # Но не «сирота» и не «недостижима»: ссылки нужны странице, чтобы её
        # нашли и проиндексировали, а эта от индекса закрыта сознательно.
        self.assertFalse(on_contact & {"orphan", "unreachable", "deep"}, on_contact)

    def test_a_parked_page_without_hreflang_is_not_asked_for_it(self):
        """Пакет советует снять hreflang с запаркованных переводов. живой многоязычный каталог
        так и сделал — и 1.9.0 ответил 1 418 предупреждениями «нет hreflang».
        Закрытой странице hreflang не нужен: совет не должен спорить с собой."""
        # Каждой странице её язык, как на настоящем сайте: иначе сайт не
        # считается мультиязычным и проверка hreflang не включается вовсе.
        files = {f"{lang}/apply/index.html": html_closedpages(
            f"Apply {lang}",
            head=f'<link rel="canonical" href="{SITE_CLOSEDPAGES}/en/apply/">'
                 '<meta name="robots" content="noindex, follow">'
        ).replace('lang="en"', f'lang="{lang}"', 1) for lang in LANGS}
        _, found = self.findings(files)
        on_parked = [f for f in found if f[1] == "hreflang-missing"
                     and any(f"/{l}/apply" in f[0] for l in LANGS)]
        self.assertEqual(on_parked, [])

    def test_an_open_page_without_hreflang_on_a_multilingual_site_still_counts(self):
        _, found = self.findings({
            "ms/apply/index.html": html_closedpages("Apply ms", links=["/en/"]),
        })
        self.assertIn("hreflang-missing", {f[1] for f in found if "/ms/apply" in f[0]})

    def test_an_open_translation_with_a_foreign_canonical_still_counts(self):
        """Открытый перевод с canonical на английский — настоящая беда: он
        хочет ранжироваться и сам себя из индекса выводит. Прятать нельзя."""
        _, found = self.findings({
            "ms/apply/index.html": html_closedpages(
                "Apply ms",
                head=cluster("apply") + f'<link rel="canonical" href="{SITE_CLOSEDPAGES}/en/apply/">'),
        })
        on_ms = {f[1] for f in found if "/ms/apply" in f[0]}
        self.assertTrue(on_ms & {"canonical-elsewhere", "hreflang-canonical-conflict"},
                        on_ms)



# ── порядок починки ───────────────────────────────────────────────────────────

class TestFixOrder(unittest.TestCase):
    """«Чинить в этом порядке» считал только количество.

    Находка уровня сайта — одна правка с самым большим радиусом, но по числу
    она всегда равна единице. robots.txt, закрывший сайт целиком, уступал место
    пятидесяти тонким страницам и в список не попадал вовсе.
    """

    def first_lines(self, issues):
        import contextlib, io
        from indexgap import cli
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cli._print_first_things(issues)
        return [l for l in buf.getvalue().splitlines() if l.startswith("  ")]

    def test_a_site_level_finding_comes_first_however_small_its_count(self):
        issues = [("critical", f"{SITE_CLOSEDPAGES}/p{i}/", "thin", "x") for i in range(50)]
        issues += [("critical", f"{SITE_CLOSEDPAGES}/q{i}/", "no-title", "x") for i in range(30)]
        issues += [("critical", f"{SITE_CLOSEDPAGES}/r{i}/", "orphan", "x") for i in range(20)]
        issues.append(("critical", "robots.txt", "robots-blocks-all", "x"))
        lines = self.first_lines(issues)
        self.assertIn("robots-blocks-all", lines[0])

    def test_parked_translations_are_not_buried(self):
        issues = [("critical", f"{SITE_CLOSEDPAGES}/p{i}/", "near-duplicate", "x") for i in range(500)]
        issues.append(("critical", "hreflang", "translations-parked", "x"))
        self.assertIn("translations-parked", self.first_lines(issues)[0])

    def test_without_site_level_findings_the_order_is_by_count(self):
        issues = [("critical", f"{SITE_CLOSEDPAGES}/p{i}/", "thin", "x") for i in range(5)]
        issues += [("critical", f"{SITE_CLOSEDPAGES}/q{i}/", "no-title", "x") for i in range(9)]
        self.assertIn("no-title", self.first_lines(issues)[0])


# ============================================================================
# test_duplicate_indexability.py
#
# Дубли в индексе: noindex и canonical-алиасы не конкурируют с основной страницей.
#
# Технические находки остаются видимыми: фильтр сравнения не объявляет ошибочный
# canonical или случайный noindex правильными. Независимые страницы стран и
# похожие переводы без оговорённого регионального исключения проверяются как раньше.
# ============================================================================


SITE_DUPLICATEINDEXABILITY = "https://example.com"
BODY = " ".join(f"evidence{i}" for i in range(320))


class TestDuplicateIndexability(unittest.TestCase):
    def pages(self, specs):
        with tempfile.TemporaryDirectory(prefix="indexgap-duplicate-indexability-") as root:
            for path, lang, robots, canonical, alternates in specs:
                file = Path(root) / path.strip("/") / "index.html"
                file.parent.mkdir(parents=True, exist_ok=True)
                links = f'<link rel="canonical" href="{canonical}">' if canonical else ""
                links += "".join(f'<link rel="alternate" hreflang="{code}" href="{SITE_DUPLICATEINDEXABILITY}{url}">'
                                 for code, url in alternates)
                file.write_text(
                    f'<html lang="{lang}"><head><title>Thailand visa documents</title>'
                    '<meta name="description" content="The same checklist and official submission details.">'
                    f'<meta name="robots" content="{robots}">{links}</head>'
                    f'<body><main><h1>Thailand visa documents</h1><p>{BODY}</p></main></body></html>',
                    encoding="utf-8")
            return core.load_pages(root, SITE_DUPLICATEINDEXABILITY)[0]

    def codes(self, pages):
        return [issue[2] for issue in checks.run_all(pages, SITE_DUPLICATEINDEXABILITY + "/")["issues"]]

    def test_noindex_and_none_do_not_create_duplicate_findings(self):
        for robots in ("noindex, follow", "none"):
            with self.subTest(robots=robots):
                pages = self.pages([("/primary/", "en", "index, follow", "/primary/", []),
                                    ("/private/", "en", robots, "", [])])
                codes = self.codes(pages)
                self.assertIn("noindex", codes)
                for code in ("duplicate-title", "duplicate-description", "near-duplicate"):
                    self.assertNotIn(code, codes)
                self.assertEqual(checks.find_near_duplicates(pages)["pairs"], [])

    def test_canonical_alias_is_excluded_but_canonical_finding_remains(self):
        pages = self.pages([("/primary/", "en", "", "/primary/", []),
                            ("/alias/", "en", "", "/primary/", [])])
        result = checks.run_all(pages, SITE_DUPLICATEINDEXABILITY + "/")
        codes = [issue[2] for issue in result["issues"]]
        self.assertIn("canonical-elsewhere", codes)
        for code in ("duplicate-title", "duplicate-description", "near-duplicate"):
            self.assertNotIn(code, codes)
        self.assertEqual(result["duplicates"], [])
        self.assertTrue(any("1" in note and "noindex" in note and "canonical" in note
                            for note in result["notes"]))

    def test_indexable_country_pages_still_report_real_duplicates(self):
        pages = self.pages([("/en/visa/india/", "en", "", "/en/visa/india/", []),
                            ("/en/visa/pakistan/", "en", "", "/en/visa/pakistan/", []),
                            ("/private-copy/", "en", "noindex", "", [])])
        result = checks.run_all(pages, SITE_DUPLICATEINDEXABILITY + "/")
        for code in ("duplicate-title", "duplicate-description", "near-duplicate"):
            hits = [issue for issue in result["issues"] if issue[2] == code]
            self.assertEqual(len(hits), 2, code)
            self.assertTrue(all("/en/visa/" in hit[1] for hit in hits))
        self.assertEqual(len(result["duplicates"]), 1)
        self.assertEqual(result["duplicates"][0][2], 1.0)

    def test_relative_self_canonical_is_not_filtered(self):
        pages = self.pages([("/a/", "en", "", "/a/", []),
                            ("/b/", "en", "", "/b/", [])])
        self.assertTrue(all(publish.indexable(page) for page in pages))
        self.assertEqual(len(checks.find_near_duplicates(pages)["pairs"]), 1)
        self.assertEqual(self.codes(pages).count("duplicate-title"), 2)

    def test_existing_draft_indexability_policy_is_used(self):
        pages = self.pages([("/a/", "en", "", "", []),
                            ("/draft/", "en", "", "", [])])
        next(page for page in pages if page.url.endswith("/draft/")).meta["status"] = "draft"
        self.assertFalse(publish.indexable(pages[1]))
        self.assertEqual(checks.find_near_duplicates(pages)["pairs"], [])
        self.assertNotIn("duplicate-title", self.codes(pages))

    def test_language_alternates_do_not_silently_exempt_matching_content(self):
        alternates = [("id", "/id/"), ("ms", "/ms/")]
        pages = self.pages([("/id/", "id", "", "/id/", alternates),
                            ("/ms/", "ms", "", "/ms/", alternates)])
        codes = self.codes(pages)
        # Одинаковый текст двух языков ловит near-duplicate; общий title у
        # переводов сам по себе не соперничество — они в выдаче разных стран.
        self.assertEqual(codes.count("duplicate-title"), 0)
        self.assertEqual(codes.count("near-duplicate"), 2)

    def test_existing_regional_hreflang_exception_is_unchanged(self):
        alternates = [("en-US", "/en-us/"), ("en-GB", "/en-gb/")]
        pages = self.pages([("/en-us/", "en-US", "", "/en-us/", alternates),
                            ("/en-gb/", "en-GB", "", "/en-gb/", alternates)])
        self.assertNotIn("near-duplicate", self.codes(pages))


if __name__ == "__main__":
    unittest.main()
