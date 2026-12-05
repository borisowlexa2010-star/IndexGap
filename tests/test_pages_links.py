# -*- coding: utf-8 -*-
"""
Граф ссылок: битые ссылки, формы адресов, хабы, заглушки-редиректы и robots.txt.

Собрано из:
- test_127_links.py — 1.27: граф ссылок.
- test_129_g08.py — 1.29 (g08): заглушки-редиректы в сборке и разбор robots.txt.
- test_129_g12.py — 1.29 (g12): битые ссылки, формы адресов и хабы.
- test_links_r4.py — Ссылки, хабы и разделы — то, что нашла четвёртая батарея сценариев.
- test_links_r5.py — Ссылки и хабы — то, что осталось после четвёртой батареи.
- test_broken_links.py — `broken-link`: внутренняя ссылка на страницу, которой в сборке нет.
- test_review_links.py — Ссылки и адреса: находки ревью десяти агентов перед публичным запуском.
"""

import io
import json
import os
import shutil
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest import mock
from urllib.parse import urlsplit

import language  # noqa: F401  — закрепляет русский язык вывода

from indexgap import checks, cli, aeo, core, diff, signals


# ============================================================================
# test_127_links.py
#
# 1.27: граф ссылок.
#
# * Блок «рядом» со всеми соседями на каждой странице раздела с шести детей
#   прятал хаб, который не ссылается ни на одного.
# * `X-Robots-Tag: nofollow` (и `none`) из `_headers` не останавливал обход.
# * `/b/index.md`, `/c.htm` при `c.html`, `/d/INDEX.HTML` молча сводились к
#   странице, а ссылка на `alpha/index.html` в виде `alpha.md` печаталась как
#   `alpha.html`.
# * meta refresh без кавычек (`content=0;url=/en/`) не узнавался.
# * Ссылки `rel="nofollow"` выбрасывались при разборе: битая не находилась, а
#   страница только с такими входящими называлась сиротой.
# * Ссылки в раздел, которого в сборке нет вовсе, молчали.
# * Заглушка-редирект посреди пути считалась кликом.
# ============================================================================


SITE = "https://demo.example"
FILL = " ".join(["Rent deposit and commute figures differ between districts, and the "
                 "guide explains how newcomers search for viewings and contracts."] * 3)


def html(title, links="", head="", body=""):
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width">'
            f'<title>{title} guide page</title><meta name="description" '
            f'content="A guide about {title} with rent and deposit details for newcomers.">'
            f'{head}</head><body><main><h1>{title}</h1><p>{title}: {FILL}</p>{body}{links}'
            f'</main></body></html>')


class Site(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.join(tempfile.mkdtemp(prefix="indexgap-127-"), "site")
        self.addCleanup(shutil.rmtree, os.path.dirname(self.dir), True)
        os.makedirs(self.dir)

    def write(self, rel, text):
        path = os.path.join(self.dir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def check(self):
        out = os.path.join(os.path.dirname(self.dir), "r.json")
        with mock.patch.object(sys, "stdout", io.StringIO()):
            cli.main(["check", self.dir, "--site", SITE, "--no-content", "--no-aeo",
                      "--out", out])
        with open(out, encoding="utf-8") as fh:
            return json.load(fh)

    def issues(self, data, code):
        return [i for i in data["issues"] if i["code"] == code]

    def urls(self, data, code):
        return sorted(i["url"] for i in self.issues(data, code))


class NearbyBlockAndHub(Site):
    def build(self, n, toc=False):
        cities = [f"city{i}" for i in range(n)]
        near = "".join(f'<a href="/rent/{c}/">{c}</a> ' for c in cities)
        self.write("index.html", html("Home", '<a href="/rent/">rent</a> '
                                              '<a href="/rent/city0/">featured</a>'))
        hub_links = '<a href="/rent/contents/">contents</a>' if toc else ""
        self.write("rent/index.html", html("Rent hub", hub_links))
        for c in cities:
            self.write(f"rent/{c}/index.html",
                       html("City " + c, '<a href="/rent/">hub</a> ' + ("" if toc else near)))
        if toc:
            self.write("rent/contents/index.html", html("Contents", near))

    def test_a_nearby_block_on_every_kid_does_not_hide_the_hub(self):
        for n in (5, 6, 20):
            with self.subTest(n=n):
                shutil.rmtree(self.dir)
                os.makedirs(self.dir)
                self.build(n)
                found = self.issues(self.check(), "hub-missing-links")
                self.assertEqual([i["url"] for i in found], [SITE + "/rent/"])
                self.assertIn(f"{n} из {n}", found[0]["message"])

    def test_a_single_contents_page_in_the_section_still_counts(self):
        self.build(6, toc=True)
        self.assertEqual(self.issues(self.check(), "hub-missing-links"), [])


class HeaderNofollow(Site):
    def build(self, header):
        self.write("index.html", html("Home", '<a href="/rent/">rent</a>'))
        self.write("rent/index.html", html("Rent hub", '<a href="/rent/alpha/">a</a> '
                                                       '<a href="/rent/beta/">b</a>'))
        self.write("rent/alpha/index.html", html("Alpha city", '<a href="/">home</a>'))
        self.write("rent/beta/index.html", html("Beta city", '<a href="/">home</a>'))
        self.write("_headers", f"/rent/\n  X-Robots-Tag: {header}\n")

    def test_a_nofollow_header_stops_the_crawl(self):
        for header in ("nofollow", "none", "googlebot: nofollow"):
            with self.subTest(header=header):
                self.build(header)
                self.assertEqual(self.urls(self.check(), "unreachable"),
                                 [SITE + "/rent/alpha/", SITE + "/rent/beta/"])

    def test_another_bot_or_a_noindex_header_keeps_the_links(self):
        for header in ("bingbot: nofollow", "noindex"):
            with self.subTest(header=header):
                self.build(header)
                self.assertEqual(self.urls(self.check(), "unreachable"), [])


class ExactFileNames(Site):
    def test_forms_the_host_does_not_serve_are_flagged_as_written(self):
        self.write("index.html", html("Home", (
            '<a href="/rent/alpha.md">a</a> <a href="/rent/beta/index.md">b</a> '
            '<a href="/rent/gamma.htm">c</a> <a href="/rent/delta/INDEX.HTML">d</a> '
            '<a href="/rent/zeta/index.html">z</a> <a href="/rent/eta.html">e</a>')))
        self.write("rent/alpha/index.html", html("Alpha city", '<a href="/">home</a>'))
        self.write("rent/beta/index.html", html("Beta city", '<a href="/">home</a>'))
        self.write("rent/gamma.html", html("Gamma city", '<a href="/">home</a>'))
        self.write("rent/delta/index.html", html("Delta city", '<a href="/">home</a>'))
        self.write("rent/zeta/index.html", html("Zeta city", '<a href="/">home</a>'))
        self.write("rent/eta.html", html("Eta city", '<a href="/">home</a>'))
        found = self.issues(self.check(), "wrong-link-form")
        self.assertEqual(len(found), 1)
        message = found[0]["message"]
        for written in ("/rent/alpha.md вместо", "/rent/beta/index.md вместо",
                        "/rent/delta/INDEX.HTML вместо"):
            self.assertIn(written, message)
        self.assertIn("и ещё 1", message)          # gamma.htm — четвёртая
        self.assertNotIn("alpha.html", message)
        self.assertNotIn("zeta", message)
        self.assertNotIn("eta.html вместо", message)

    def test_wrong_forms_are_listed_for_the_page(self):
        self.write("index.html", html("Home", '<a href="/rent/gamma.htm">c</a>'))
        self.write("rent/gamma.html", html("Gamma city", '<a href="/">home</a>'))
        found = self.issues(self.check(), "wrong-link-form")
        self.assertEqual(len(found), 1)
        self.assertIn("/rent/gamma.htm вместо /rent/gamma.html", found[0]["message"])


class UnquotedRefresh(Site):
    def test_a_minified_refresh_is_a_redirect(self):
        for tag in ('<meta http-equiv=refresh content=0;url=/en/>',
                    '<meta content=0;url=/en/ http-equiv=refresh>'):
            with self.subTest(tag=tag):
                stub = SimpleNamespace(url=SITE + "/", path="index.html",
                                       raw=f"<html><head>{tag}</head></html>", text="")
                self.assertEqual(checks.redirect_target(stub), SITE + "/en/")

    def test_another_attribute_named_like_content_is_not_read(self):
        stub = SimpleNamespace(url=SITE + "/", path="index.html", text="",
                               raw='<meta http-equiv=refresh data-content=0;url=/en/>')
        self.assertEqual(checks.redirect_target(stub), "")

    def test_the_site_behind_a_minified_home_stub_is_reachable(self):
        self.write("index.html", '<!doctype html><html><head><meta http-equiv=refresh '
                                 'content=0;url=/en/><title>Choose</title></head><body></body></html>')
        self.write("en/index.html", html("English home", '<a href="/en/rent/a/">a</a> '
                                                         '<a href="/en/rent/b/">b</a>'))
        self.write("en/rent/a/index.html", html("Alpha city", '<a href="/en/">home</a>'))
        self.write("en/rent/b/index.html", html("Beta city", '<a href="/en/">home</a>'))
        data = self.check()
        self.assertEqual(self.issues(data, "unreachable"), [])
        self.assertTrue(any("заглушка-редирект" in n for n in data["notes"]))


class RelNofollow(Site):
    def build(self):
        self.write("index.html", html("Home", (
            '<a href="/rent/a/">a</a> <a href="/rent/b/">b</a> '
            '<a rel="NoFollow" href="/rent/d/">d</a> <a rel="nofollow" href="/login/">in</a>')))
        self.write("rent/a/index.html", html("Alpha", '<a href="/">h</a>'))
        self.write("rent/b/index.html", html(
            "Beta", '<a href="/">h</a> <a rel="nofollow" href="/rent/missing/">x</a>'))
        self.write("rent/d/index.html", html("Delta", '<a href="/">h</a>'))

    def test_a_broken_nofollow_link_in_a_section_is_reported(self):
        self.build()
        found = self.issues(self.check(), "broken-link")
        self.assertEqual([i["url"] for i in found], [SITE + "/rent/b/"])
        self.assertIn("/rent/missing", found[0]["message"])

    def test_a_page_linked_only_with_nofollow_is_unreachable_not_an_orphan(self):
        self.build()
        data = self.check()
        self.assertNotIn(SITE + "/rent/d/", self.urls(data, "orphan"))
        found = [i for i in self.issues(data, "unreachable") if i["url"] == SITE + "/rent/d/"]
        self.assertEqual(len(found), 1)
        self.assertIn('rel="nofollow"', found[0]["message"])


class MissingSection(Site):
    def build(self, n):
        links = "".join(f'<a href="/rent/city{i}/">c{i}</a> ' for i in range(n))
        self.write("index.html", html("Home", links + '<a href="/about/">about</a>'))
        self.write("about/index.html", html("About", '<a href="/">home</a>'))

    def test_many_links_into_a_missing_section_get_a_note(self):
        self.build(12)
        data = self.check()
        notes = [n for n in data["notes"] if "/rent/" in n]
        self.assertEqual(len(notes), 1)
        self.assertIn("12", notes[0])
        self.assertEqual(self.issues(data, "broken-link"), [])

    def test_a_few_links_elsewhere_stay_quiet(self):
        self.build(3)
        self.assertFalse([n for n in self.check()["notes"] if "/rent/" in n])


class StubMidPath(Site):
    def test_a_redirect_stub_is_not_a_click(self):
        self.write("index.html", html("Home", '<a href="/go/">go</a>'))
        self.write("go/index.html", '<!doctype html><html><head><meta http-equiv="refresh" '
                                    'content="0; url=/rent/"><title>Moved</title></head>'
                                    '<body></body></html>')
        self.write("rent/index.html", html("Rent hub", '<a href="/rent/a/">a</a>'))
        self.write("rent/a/index.html", html("Alpha city", '<a href="/rent/a/b/">b</a>'))
        self.write("rent/a/b/index.html", html("Beta district", '<a href="/">home</a>'))
        self.write("rent/a/b/c/index.html", html("Gamma corner", '<a href="/">home</a>'))
        self.write("rent/a/b/index.html", html("Beta district", '<a href="/rent/a/b/c/">c</a>'))
        data = self.check()
        # /go/ → /rent/ бесплатно: /rent/a/b/ — три клика, /rent/a/b/c/ — четыре.
        self.assertEqual(self.urls(data, "deep"), [SITE + "/rent/a/b/c/"])


# ============================================================================
# test_129_g08.py
#
# 1.29 (g08): заглушки-редиректы в сборке и разбор robots.txt.
#
# Заглушки: meta refresh без `url=`, редирект одним скриптом, NEXT_REDIRECT с
# шапкой вокруг пустого <main>, цель с параметрами, цель в разделе, которого
# нет, петли заглушек, заглушки на главную — в `check` и в `diff`.
#
# robots.txt: пустая строка и комментарий между User-agent, правила до первой
# группы, опечатки Google, `Allow` разделов при `Disallow: /`, наследование `*`
# ботами ИИ-поиска, Яндекс и Applebot, длина правила в %-записи, пустой и
# относительный Sitemap, маршрут Next.js `robots.txt/` при явном --robots.
# ============================================================================


BODY = " ".join(f"word{i} sentence about renting flats in the city" for i in range(20))


class SiteG08:
    def __init__(self, case):
        self.root = tempfile.mkdtemp(prefix="indexgap-129-")
        case.addCleanup(shutil.rmtree, self.root, True)

    def write(self, path, html):
        folder = os.path.join(self.root, path.strip("/"))
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(html)

    def page(self, path, title, links=(), head=""):
        anchors = "".join(f'<a href="{u}">{u}</a> ' for u in links)
        self.write(path, f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
                         f'<title>{title} guide page</title>{head}</head><body><h1>{title}</h1>'
                         f'<p>{BODY}</p><nav>{anchors}</nav></body></html>')

    def stub(self, path, head="", body=""):
        self.write(path, f'<!doctype html><html><head><meta charset="utf-8"><title>Moved</title>'
                         f'{head}</head><body>{body}</body></html>')

    def file(self, name, text):
        path = os.path.join(self.root, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def pages(self):
        return core.load_pages(self.root, SITE)[0]

    def run(self):
        return checks.run_all(self.pages(), SITE + "/")


def found(result, code):
    return {(i[0], i[1].replace(SITE, "")) for i in result["issues"] if i[2] == code}


def refresh(url, delay="0", keyword="url="):
    return f'<meta http-equiv="refresh" content="{delay}; {keyword}{url}">'


class RedirectStubs(unittest.TestCase):
    def base(self, links):
        site = SiteG08(self)
        site.page("/", "Home", links=list(links) + ["/rent/a/", "/rent/b/"])
        site.page("/rent/a/", "Alpha", links=["/"])
        site.page("/rent/b/", "Beta", links=["/"])
        return site

    def test_refresh_without_url_keyword_is_a_stub(self):
        site = self.base(["/v1/"])
        site.stub("/v1/", head=refresh("/rent/missing/", keyword=""))
        self.assertEqual(checks.redirect_target([p for p in site.pages()
                                                 if p.url.endswith("/v1/")][0]),
                         SITE + "/rent/missing/")
        self.assertIn(("warning", "/v1/"), found(site.run(), "broken-link"))

    def test_one_line_script_redirect_is_a_stub_not_a_js_shell(self):
        site = self.base(["/v2/"])
        site.stub("/v2/", head='<script>window.location.replace("/rent/missing/")</script>')
        result = site.run()
        self.assertIn(("warning", "/v2/"), found(result, "broken-link"))
        self.assertFalse(found(result, "js-shell"))

    def test_conditional_script_redirect_is_not_a_stub(self):
        site = self.base([])
        site.stub("/app/", body='<div id="root"></div><script>if (!window.user) '
                                'location.href = "/login/";</script>')
        page = [p for p in site.pages() if p.url.endswith("/app/")][0]
        self.assertEqual(checks.redirect_target(page), "")

    def test_next_redirect_digest_with_layout_text_is_a_stub(self):
        site = self.base(["/connect/"])
        nav = " ".join(f"menu{i}" for i in range(40))
        site.write("/connect/", '<!doctype html><html><head><meta charset="utf-8"></head><body>'
                   f'<header><p>{nav}</p></header><main></main><script>'
                   'self.__next_f.push([1,"0:{\\"digest\\":\\"NEXT_REDIRECT;replace;'
                   '/rent/missing;307;\\"}"])</script></body></html>')
        self.assertIn(("warning", "/connect/"), found(site.run(), "broken-link"))

    def test_next_redirect_mentioned_in_a_long_page_is_not_a_stub(self):
        site = self.base([])
        site.page("/blog/", "Blog", head='<script>var x = "NEXT_REDIRECT;replace;/a;307;";</script>')
        page = [p for p in site.pages() if p.url.endswith("/blog/")][0]
        self.assertEqual(checks.redirect_target(page), "")

    def test_target_with_query_string_is_still_a_link(self):
        site = self.base(["/old/"])
        site.page("/rent/c/", "Gamma", links=["/"])
        site.stub("/old/", head=refresh("/rent/c/?from=old"))
        self.assertNotIn(("critical", "/rent/c/"), found(site.run(), "orphan"))

    def test_target_in_a_section_missing_from_the_build_is_broken(self):
        site = self.base(["/rent/old/"])
        site.stub("/rent/old/", head=refresh("/guides/alpha/"))
        self.assertIn(("warning", "/rent/old/"), found(site.run(), "broken-link"))

    def test_a_link_into_a_missing_section_stays_lenient(self):
        site = self.base(["/guides/alpha/"])
        self.assertFalse(found(site.run(), "broken-link"))

    def test_loop_of_stubs_is_reported(self):
        site = self.base(["/go/a/", "/go/b/"])
        site.stub("/go/a/", head=refresh("/go/b/"))
        site.stub("/go/b/", head=refresh("/go/a/"))
        bad = found(site.run(), "broken-link")
        self.assertIn(("warning", "/go/a/"), bad)
        self.assertIn(("warning", "/go/b/"), bad)

    def test_chain_without_loop_is_not_a_loop(self):
        site = self.base(["/go/a/"])
        site.stub("/go/a/", head=refresh("/go/b/"))
        site.stub("/go/b/", head=refresh("/rent/a/"))
        self.assertFalse(found(site.run(), "broken-link"))

    def test_content_page_redirected_home_is_a_warning(self):
        site = self.base([])
        site.page("/rent/c/", "Gamma", head=refresh("/"))
        site.stub("/old/", head=refresh("/"))
        home = found(site.run(), "redirect-home")
        self.assertIn(("warning", "/rent/c/"), home)
        self.assertIn(("info", "/old/"), home)

    def test_stub_to_another_page_is_quiet(self):
        site = self.base(["/old/"])
        site.stub("/old/", head=refresh("/rent/a/"))
        result = site.run()
        self.assertFalse(found(result, "redirect-home"))
        self.assertFalse(found(result, "broken-link"))


class DiffStubs(unittest.TestCase):
    def build(self, stubs=None):
        site = SiteG08(self)
        site.page("/", "Home", links=["/rent/a/", "/rent/b/", "/rent/c/"])
        for name in ("a", "b", "c"):
            path = f"/rent/{name}/"
            if stubs and path in stubs:
                site.stub(path, head=refresh(stubs[path]))
            else:
                site.page(path, name.upper(), links=["/"])
        return site.pages()

    def closed(self, stubs):
        result = diff.compare(self.build(), self.build(stubs))
        return {c["url"].replace(SITE, ""): c["level"] for c in result["closed"]}

    def test_stub_to_home_is_critical(self):
        self.assertEqual(self.closed({"/rent/a/": "/"}), {"/rent/a/": "critical"})

    def test_loop_is_critical(self):
        self.assertEqual(self.closed({"/rent/a/": "/rent/b/", "/rent/b/": "/rent/a/"}),
                         {"/rent/a/": "critical", "/rent/b/": "critical"})

    def test_stub_to_a_live_page_stays_info(self):
        self.assertEqual(self.closed({"/rent/a/": "/rent/b/"}), {"/rent/a/": "info"})


class Robots(unittest.TestCase):
    def setUp(self):
        self.site = SiteG08(self)
        self.site.page("/", "Home", links=["/rent/a/", "/rent/b/", "/about/"])
        for path in ("/rent/a/", "/rent/b/", "/about/"):
            self.site.page(path, path.strip("/"), links=["/"])

    def read(self, text):
        return aeo.read_robots(self.site.file("robots.txt", text))

    def findings(self, text):
        robots = self.read(text)
        pages = self.site.pages()
        out = aeo.check_robots(robots, pages) + aeo.check_blocked_pages(pages, robots)
        return {(i[0], i[1].replace(SITE, ""), i[2]) for i in out}

    def test_blank_or_comment_line_between_agents_keeps_one_group(self):
        for gap in ("\n", "# note\n"):
            robots = self.read(f"User-agent: Googlebot\n{gap}User-agent: *\nDisallow: /rent/\n")
            self.assertEqual(aeo.blocking_rule(robots, "/rent/a/"), "/rent/", gap)

    def test_rules_before_any_agent_are_ignored(self):
        robots = self.read("Disallow: /\n\nUser-agent: *\nDisallow: /tmp/\n")
        self.assertEqual(aeo.blocking_rule(robots, "/rent/a/"), "")

    def test_typos_and_missing_colon_are_read_as_google_does(self):
        for line in ("Disalow: /", "Disallow /"):
            robots = self.read(f"User-agent: *\n{line}\n")
            self.assertEqual(aeo.blocking_rule(robots, "/rent/a/"), "/", line)

    def test_allowlist_robots_is_not_a_full_block(self):
        got = self.findings("User-agent: *\nDisallow: /\nAllow: /rent/\nAllow: /about/\n"
                            "Allow: /$\nSitemap: https://demo.example/sitemap.xml\n")
        self.assertFalse({f for f in got if f[2].startswith("robots-blocks")})
        got = self.findings("User-agent: *\nDisallow: /\nAllow: *\n"
                            "Sitemap: https://demo.example/sitemap.xml\n")
        self.assertFalse({f for f in got if f[2].startswith("robots-blocks")})

    def test_home_only_allow_is_still_a_full_block(self):
        got = self.findings("User-agent: *\nDisallow: /\nAllow: /$\n"
                            "Sitemap: https://demo.example/sitemap.xml\n")
        self.assertIn(("critical", "robots.txt", "robots-blocks-all"), got)
        self.assertFalse({f for f in got if f[2] == "robots-blocks-page"})

    def test_star_partial_block_reaches_ai_search_bots(self):
        got = self.findings("User-agent: Googlebot\nAllow: /\n\nUser-agent: *\n"
                            "Disallow: /rent/\nSitemap: https://demo.example/sitemap.xml\n")
        self.assertIn(("critical", "robots.txt", "ai-crawler-blocked"), got)

    def test_star_partial_for_everyone_is_one_page_level_finding(self):
        got = self.findings("User-agent: *\nDisallow: /rent/\n"
                            "Sitemap: https://demo.example/sitemap.xml\n")
        self.assertFalse({f for f in got if f[2] == "ai-crawler-blocked"})
        self.assertIn(("critical", "/rent/a/", "robots-blocks-page"), got)

    def test_only_yandex_open_is_critical(self):
        got = self.findings("User-agent: *\nDisallow: /\n\nUser-agent: Yandex\nAllow: /\n"
                            "Sitemap: https://demo.example/sitemap.xml\n")
        self.assertIn(("critical", "robots.txt", "robots-blocks-all"), got)
        got = self.findings("User-agent: *\nDisallow: /\n\nUser-agent: Googlebot\nAllow: /\n"
                            "Sitemap: https://demo.example/sitemap.xml\n")
        self.assertIn(("warning", "robots.txt", "robots-blocks-all"), got)

    def test_partial_ai_block_shown_while_googlebot_is_closed(self):
        got = self.findings("User-agent: Googlebot\nDisallow: /\n\nUser-agent: OAI-SearchBot\n"
                            "Disallow: /rent/\n\nUser-agent: *\nAllow: /\n"
                            "Sitemap: https://demo.example/sitemap.xml\n")
        self.assertIn(("critical", "robots.txt", "robots-blocks-all"), got)
        self.assertTrue({f for f in got if f[2] == "ai-crawler-blocked"})

    def test_other_search_engines_closed_is_a_warning(self):
        got = self.findings("User-agent: *\nAllow: /\n\nUser-agent: Yandex\nDisallow: /\n\n"
                            "User-agent: Applebot\nDisallow: /\n"
                            "Sitemap: https://demo.example/sitemap.xml\n")
        self.assertEqual({f for f in got if f[2] == "robots-blocks-all"},
                         {("warning", "robots.txt", "robots-blocks-all")})

    def test_rule_length_is_counted_in_percent_form(self):
        robots = self.read("User-agent: *\nDisallow: /%D0%BA%D0%B0%D1%82/\n"
                           "Allow: /кат/berlin/\n")
        self.assertEqual(aeo.blocking_rule(robots, "/кат/berlin/"), "")
        self.assertEqual(aeo.blocking_rule(robots, "/кат/other/"), "/%D0%BA%D0%B0%D1%82/")

    def test_empty_or_relative_sitemap_is_not_declared(self):
        for line in ("Sitemap:", "Sitemap: /sitemap.xml"):
            got = self.findings(f"User-agent: *\nAllow: /\n{line}\n")
            self.assertIn(("info", "robots.txt", "robots-no-sitemap"), got, line)

    def test_next_route_folder_reads_its_body(self):
        folder = os.path.join(self.site.root, "robots.txt")
        os.makedirs(folder)
        self.site.file(os.path.join("robots.txt", "route.js"), "export const GET = 1;\n")
        self.site.file("robots.txt.body", "User-agent: *\nDisallow: /rent/\n")
        robots = aeo.read_robots(folder)
        self.assertTrue(robots["found"])
        self.assertEqual(aeo.blocking_rule(robots, "/rent/a/"), "/rent/")


# ============================================================================
# test_129_g12.py
#
# 1.29 (g12): битые ссылки, формы адресов и хабы.
#
# * Вторая запись ссылки на ту же страницу (`/about/` в меню, `/about.html` в
#   тексте) не проверялась на форму.
# * `oslo.json` рядом с пропавшей страницей делал /rent/oslo маршрутом.
# * `root_mismatch` срабатывал при верном корне и глушил все битые ссылки.
# * `/faq/?x=1` при `faq.html` не отмечался.
# * `/Rent/nowhere/` (раздел в другом регистре) молчал.
# * У `wrong-link-form` и `hub-missing-links` не было полного предмета.
# * `/faq.html/` молчал.
# * Слаги-числа и слаги-буквы со своим блоком «похожие» становились листами.
# * Подстраница с крошкой и блоком «рядом» становилась списком.
# * Два полных вида раздела (`/all-cities/`, `/map/`) не засчитывались.
# * Вращающийся блок на страницах соседнего раздела прятал хаб.
# ============================================================================


def html_g12(title, *links):
    a = "".join(f'<a href="{h}">{h}</a> ' for h in links)
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width">'
            f'<title>{title} guide page</title><meta name="description" '
            f'content="A guide about {title} with rent and deposit details for newcomers.">'
            f'</head><body><main><h1>{title}</h1><p>{title}: {FILL}</p>{a}'
            f'</main></body></html>')


class SiteG12(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.join(tempfile.mkdtemp(prefix="indexgap-129-"), "site")
        self.addCleanup(shutil.rmtree, os.path.dirname(self.dir), True)
        os.makedirs(self.dir)

    def write(self, rel, text):
        path = os.path.join(self.dir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def check(self):
        out = os.path.join(os.path.dirname(self.dir), "r.json")
        with mock.patch.object(sys, "stdout", io.StringIO()):
            cli.main(["check", self.dir, "--site", SITE, "--no-content", "--no-aeo",
                      "--out", out])
        with open(out, encoding="utf-8") as fh:
            return json.load(fh)

    def issues(self, data, code, url=None):
        return [i for i in data["issues"] if i["code"] == code
                and (url is None or i["url"] == SITE + url)]

    def text(self, data, code, url=None):
        return " ".join(i["message"] for i in self.issues(data, code, url))


class LinkForms(SiteG12):
    def test_second_form_of_the_same_link_is_checked(self):
        self.write("index.html", html_g12("Home", "/rent/", "/about/", "/faq.html"))
        self.write("rent/index.html", html_g12("Rent", "/", "/about/", "/about.html",
                                           "/faq.html", "/faq/"))
        self.write("about/index.html", html_g12("About", "/", "/faq.html"))
        self.write("faq.html", html_g12("Faq", "/", "/about/"))
        data = self.check()
        text = self.text(data, "wrong-link-form", "/rent/")
        self.assertIn("/about.html", text)
        self.assertIn("/faq/", text)
        self.assertEqual(self.issues(data, "wrong-link-form", "/"), [])
        self.assertTrue(any(i["url"] == SITE + "/faq.html" for i in data["issues"]))

    def test_query_string_does_not_hide_the_form(self):
        self.write("index.html", html_g12("Home", "/rent/", "/faq.html"))
        self.write("rent/index.html", html_g12("Rent", "/", "/faq/?x=1"))
        self.write("faq.html", html_g12("Faq", "/", "/rent/index.html?ref=1"))
        data = self.check()
        self.assertIn("/faq/", self.text(data, "wrong-link-form", "/rent/"))
        self.assertEqual(self.issues(data, "wrong-link-form", "/faq.html"), [])

    def test_wrong_form_carries_the_full_subject(self):
        cities = ["alpha", "beta", "gamma", "delta", "omega"]
        self.write("index.html", html_g12("Home", "/rent/", *(f"/rent/{c}/" for c in cities)))
        self.write("rent/index.html", html_g12("Rent", "/", *(f"/rent/{c}.html" for c in cities)))
        for c in cities:
            self.write(f"rent/{c}/index.html", html_g12(c, "/rent/"))
        data = self.check()
        found = self.issues(data, "wrong-link-form", "/rent/")
        self.assertEqual(len(found), 1)
        self.assertEqual(len(found[0]["subject"]), 5)


class BrokenLinks(SiteG12):
    def test_data_file_does_not_make_a_route(self):
        self.write("index.html", html_g12("Home", "/rent/", "/rent/berlin/", "/rent/oslo/",
                                      "/rent/berlin/photo/"))
        self.write("rent/index.html", html_g12("Rent", "/", "/rent/berlin/"))
        self.write("rent/berlin/index.html", html_g12("Berlin", "/rent/"))
        self.write("rent/oslo.json", "{}")
        self.write("rent/berlin/photo.jpg", "x")
        data = self.check()
        text = self.text(data, "broken-link", "/")
        self.assertIn("/rent/oslo", text)
        self.assertIn("/rent/berlin/photo", text)

    def test_page_route_files_still_count(self):
        self.write("index.html", html_g12("Home", "/rent/", "/rent/live/"))
        self.write("rent/index.html", html_g12("Rent", "/"))
        self.write("rent/live/page.js", "export default 1")
        self.write("rent/feed.js", "export default 1")
        self.write("rent/other.html", html_g12("Other", "/rent/feed/"))
        data = self.check()
        self.assertEqual(self.issues(data, "broken-link"), [])

    def test_wrong_case_section(self):
        self.write("index.html", html_g12("Home", "/rent/", "/rent/berlin/", "/Rent/nowhere/",
                                      "/Rent/berlin/"))
        self.write("rent/index.html", html_g12("Rent", "/", "/rent/berlin/"))
        self.write("rent/berlin/index.html", html_g12("Berlin", "/rent/"))
        data = self.check()
        self.assertIn("/Rent/nowhere", self.text(data, "broken-link", "/"))
        self.assertNotIn("/Rent/berlin", self.text(data, "broken-link", "/"))

    def test_slash_after_file_name(self):
        self.write("index.html", html_g12("Home", "/rent/", "/faq.html/",
                                      "/rent/berlin/index.html/"))
        self.write("rent/index.html", html_g12("Rent", "/", "/rent/berlin/", "/faq.html"))
        self.write("rent/berlin/index.html", html_g12("Berlin", "/rent/"))
        self.write("faq.html", html_g12("Faq", "/"))
        data = self.check()
        text = self.text(data, "broken-link", "/")
        self.assertIn("/faq.html", text)
        self.assertIn("/rent/berlin/index.html", text)
        self.assertEqual(self.issues(data, "broken-link", "/rent/"), [])

    def test_correct_root_with_one_section_missing_its_prefix(self):
        cities = ["alpha", "beta", "gamma", "delta", "omega", "sigma", "kappa", "theta"]
        self.write("index.html", html_g12("Home", "/en/", "/de/", "/en/rent/ghost/"))
        self.write("en/index.html", html_g12("En", "/", "/en/rent/alpha/", "/en/rent/alpha.html"))
        self.write("en/rent/alpha/index.html", html_g12("En alpha", "/en/"))
        self.write("de/index.html", html_g12("De", "/", *(f"/rent/{c}/" for c in cities)))
        for c in cities:
            self.write(f"de/rent/{c}/index.html", html_g12("De " + c, "/de/"))
        data = self.check()
        self.assertIn("/en/rent/ghost", self.text(data, "broken-link", "/"))
        self.assertIn("/en/rent/alpha.html", self.text(data, "wrong-link-form", "/en/"))

    def test_shifted_root_is_still_named(self):
        for n in range(6):
            self.write(f"content/p{n}/index.html", html_g12(f"P{n}", "/", *(f"/p{m}/" for m in range(6))))
        self.write("content/index.html", html_g12("Home", *(f"/p{m}/" for m in range(6))))
        # Корневая страница со сдвинутыми ссылками: сдвиг по-прежнему назван.
        self.write("index.html", html_g12("Root", *(f"/p{m}/" for m in range(6))))
        pages, _ = core.load_pages(self.dir, SITE)
        graph = checks.link_graph(pages, SITE + "/")
        self.assertTrue(checks.root_mismatch(pages, graph))


class Hubs(SiteG12):
    def hub(self, data, url):
        return self.issues(data, "hub-missing-links", url)

    def test_numeric_slugs_with_related_block(self):
        ids = [str(100 + i) for i in range(20)]
        self.write("index.html", html_g12("Home", "/products/"))
        self.write("products/index.html", html_g12("Products", "/", "/products/100/"))
        for n, i in enumerate(ids):
            near = [ids[(n + 1) % 20], ids[(n + 2) % 20]]
            self.write(f"products/{i}/index.html",
                       html_g12("Item " + i, "/products/", *(f"/products/{x}/" for x in near)))
        found = self.hub(self.check(), "/products/")
        self.assertEqual(len(found), 1)
        self.assertEqual(len(found[0]["subject"]), 19)

    def test_numeric_pager_still_counts(self):
        posts = [f"post-{c}" for c in "abcdefghijkl"]
        self.write("index.html", html_g12("Home", "/blog/"))
        self.write("blog/index.html", html_g12("Blog", "/", "/blog/2/", *(f"/blog/{p}/" for p in posts[:6])))
        self.write("blog/2/index.html", html_g12("Blog page 2", "/blog/", *(f"/blog/{p}/" for p in posts[6:])))
        for p in posts:
            self.write(f"blog/{p}/index.html", html_g12(p, "/blog/"))
        self.assertEqual(self.hub(self.check(), "/blog/"), [])

    def test_letter_slugs_with_see_also(self):
        kids = ["a", "b", "c", "d", "e", "k", "b12", "folate", "biotin", "niacin"]
        self.write("index.html", html_g12("Home", "/vitamins/"))
        self.write("vitamins/index.html", html_g12("Vitamins", "/", "/vitamins/a/"))
        for n, k in enumerate(kids):
            near = [kids[(n + 1) % 10], kids[(n + 2) % 10]]
            self.write(f"vitamins/{k}/index.html",
                       html_g12("Vitamin " + k, "/vitamins/", *(f"/vitamins/{x}/" for x in near)))
        found = self.hub(self.check(), "/vitamins/")
        self.assertEqual(len(found), 1)
        self.assertEqual(len(found[0]["subject"]), 9)

    def test_deeper_pages_with_crumb_and_nearby(self):
        names = [f"city{i}" for i in range(20)]
        self.write("index.html", html_g12("Home", "/plumbing/"))
        self.write("plumbing/index.html", html_g12("Plumbing", "/", "/plumbing/city0/",
                                               "/plumbing/city0/emergency/"))
        for n, k in enumerate(names):
            nb = [names[(n + 1) % 20], names[(n + 2) % 20]]
            self.write(f"plumbing/{k}/index.html",
                       html_g12("Plumbers " + k, "/plumbing/", f"/plumbing/{k}/emergency/"))
            self.write(f"plumbing/{k}/emergency/index.html",
                       html_g12("Emergency " + k, "/plumbing/", f"/plumbing/{k}/",
                            *(f"/plumbing/{x}/" for x in nb),
                            *(f"/plumbing/{x}/emergency/" for x in nb)))
        found = self.hub(self.check(), "/plumbing/")
        self.assertEqual(len(found), 1)
        self.assertEqual(len(found[0]["subject"]), 19)

    def test_deeper_listing_still_counts(self):
        cities = [f"city{i}" for i in range(8)]
        self.write("index.html", html_g12("Home", "/plumbing/"))
        self.write("plumbing/index.html", html_g12("Plumbing", "/", "/plumbing/states/",
                                               "/plumbing/states/north/"))
        self.write("plumbing/states/index.html", html_g12("States", "/plumbing/"))
        self.write("plumbing/states/north/index.html",
                   html_g12("North", "/plumbing/states/", *(f"/plumbing/{c}/" for c in cities)))
        for c in cities:
            self.write(f"plumbing/{c}/index.html", html_g12("Plumbers " + c, "/plumbing/"))
        self.assertEqual(self.hub(self.check(), "/plumbing/"), [])

    def test_two_full_views_of_the_section(self):
        names = [f"city{i}" for i in range(12)]
        self.write("index.html", html_g12("Home", "/plumbing/"))
        self.write("plumbing/index.html", html_g12("Plumbing", "/", "/plumbing/all-cities/",
                                               "/plumbing/map/"))
        for k in names:
            self.write(f"plumbing/{k}/index.html", html_g12("Plumbers " + k, "/plumbing/"))
        for v in ("all-cities", "map"):
            self.write(f"plumbing/{v}/index.html",
                       html_g12("View " + v, "/plumbing/", *(f"/plumbing/{k}/" for k in names)))
        self.assertEqual(self.hub(self.check(), "/plumbing/"), [])

    def test_nearby_on_every_kid_still_reported(self):
        names = [f"city{i}" for i in range(8)]
        self.write("index.html", html_g12("Home", "/plumbing/"))
        self.write("plumbing/index.html", html_g12("Plumbing", "/"))
        for k in names:
            self.write(f"plumbing/{k}/index.html",
                       html_g12("Plumbers " + k, "/plumbing/", *(f"/plumbing/{x}/" for x in names)))
        self.assertEqual(len(self.hub(self.check(), "/plumbing/")), 1)

    def test_rotating_block_on_cousin_section(self):
        names = [f"city{i}" for i in range(10)]
        self.write("index.html", html_g12("Home", "/plumbing/", "/electricians/"))
        self.write("plumbing/index.html", html_g12("Plumbing", "/", "/plumbing/city0/"))
        self.write("electricians/index.html",
                   html_g12("Electricians", "/", *(f"/electricians/{k}/" for k in names)))
        for n, k in enumerate(names):
            near = [names[(n + j) % 10] for j in range(8)]
            self.write(f"plumbing/{k}/index.html", html_g12("Plumbers " + k, "/plumbing/"))
            self.write(f"electricians/{k}/index.html",
                       html_g12("Electricians " + k, "/electricians/",
                            *(f"/plumbing/{x}/" for x in near)))
        found = self.hub(self.check(), "/plumbing/")
        self.assertEqual(len(found), 1)
        self.assertEqual(len(found[0]["subject"]), 9)

    def test_site_toc_page_still_counts(self):
        names = [f"city{i}" for i in range(10)]
        self.write("index.html", html_g12("Home", "/plumbing/", "/toc.html"))
        self.write("toc.html", html_g12("Contents", "/", *(f"/plumbing/{k}/" for k in names)))
        self.write("plumbing/index.html", html_g12("Plumbing", "/"))
        for k in names:
            self.write(f"plumbing/{k}/index.html", html_g12("Plumbers " + k, "/plumbing/"))
        self.assertEqual(self.hub(self.check(), "/plumbing/"), [])


# ============================================================================
# test_links_r4.py
#
# Ссылки, хабы и разделы — то, что нашла четвёртая батарея сценариев.
#
# * сайт под префиксом (`--site https://company.com/docs/`): ссылки в
#   /pricing и /blog — другая часть домена, а не битые ссылки;
# * числовой адрес (`/products/1001/`, `/archive/2019/`) — страница, а не
#   пагинация;
# * страница-список засчитывается хабу, только если ссылается на заметную долю
#   детей, а не на пять соседей из блока «рядом»;
# * хабы считаются за один проход, а не раздел × все страницы.
# ============================================================================


TEXT = ("Plumbers fix leaks, unclog drains and install water heaters. Most visits take "
        "under two hours, and every job comes with a written quote first. ") * 3


def html_linksr4(title, body=""):
    return (f'<!doctype html><html lang="en"><head><title>{title}</title>'
            '<meta name="description" content="A page of the test site for the checks">'
            f'</head><body><main><h1>{title}</h1><p>{TEXT}</p>{body}</main></body></html>')


class SiteLinksR4(unittest.TestCase):
    def build(self, files, site):
        root = tempfile.mkdtemp(prefix="indexgap-r4-")
        self.addCleanup(shutil.rmtree, root, True)
        for name, text in files.items():
            path = os.path.join(root, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        return core.load_pages(root, site)[0]

    def issues(self, files, site="https://example.com"):
        pages = self.build(files, site)
        return checks.run_all(pages, site.rstrip("/") + "/")["issues"]


class SubPath(SiteLinksR4):
    SITE = "https://company.com/docs/"
    NAV = '<a href="/pricing">Pricing</a><a href="/blog/">Blog</a><a href="/other-repo/">x</a>'

    def files(self, extra=""):
        nav = self.NAV + '<a href="/docs/">Docs</a><a href="/docs/a/">A</a><a href="/docs/b/">B</a>'
        return {"index.html": html_linksr4("Docs home", nav + extra),
                "a/index.html": html_linksr4("Install guide", nav),
                "b/index.html": html_linksr4("Config guide", nav),
                "blog/index.html": html_linksr4("Docs blog", nav)}

    def test_links_outside_the_base_are_another_part_of_the_site(self):
        broken = [i for i in self.issues(self.files(), self.SITE) if i[2] == "broken-link"]
        self.assertEqual(broken, [])

    def test_a_missing_page_inside_the_base_is_broken(self):
        broken = [i for i in self.issues(self.files('<a href="/docs/c/">gone</a>'), self.SITE)
                  if i[2] == "broken-link"]
        self.assertEqual(len(broken), 1)


class HubsLinksR4(SiteLinksR4):
    def hub(self, kids, linked, kid_body=""):
        files = {"index.html": html_linksr4("Home", '<a href="/products/">all</a>'),
                 "products/index.html": html_linksr4("All products", "".join(
                     f'<a href="/products/{k}/">{k}</a>' for k in linked))}
        for k in kids:
            files[f"products/{k}/index.html"] = html_linksr4(f"Product {k}",
                                                    '<a href="/products/">up</a>' + kid_body)
        return files

    def missing(self, files):
        return [i for i in self.issues(files) if i[2] == "hub-missing-links"]

    def test_numeric_slugs_are_pages_not_pagination(self):
        kids = ["1001", "1002", "1003", "1004"]
        found = self.missing(self.hub(kids, kids[:2]))
        self.assertEqual(len(found), 1)
        self.assertIn("1003", found[0][3])

    def test_a_nearby_block_does_not_stand_in_for_the_hub(self):
        kids = [f"item{i}" for i in range(20)]
        nearby = "".join(f'<a href="/products/item{i}/">n{i}</a>' for i in range(5))
        found = self.missing(self.hub(kids, kids[:2], kid_body=nearby))
        self.assertEqual(len(found), 1)

    def test_a_canonical_twin_is_not_a_missing_kid(self):
        kids = ["alpha", "beta", "gamma"]
        files = self.hub(kids, kids)
        files["products/alpha-print/index.html"] = html_linksr4(
            "Product alpha print", '<a href="/products/">up</a>').replace(
            "</title>", '</title><link rel="canonical" href="https://example.com/products/alpha/">')
        self.assertEqual(self.missing(files), [])

    def test_a_site_wide_table_of_contents_links_the_section(self):
        # mdBook 0.5: навигация — в toc.html (noindex) и toc.js, хаб без ссылок.
        kids = [f"ch{i}" for i in range(6)]
        files = self.hub(kids, [])
        files["toc.html"] = ('<!doctype html><html><head><title>TOC</title>'
                             '<meta name="robots" content="noindex"></head><body>' + "".join(
                                 f'<a href="/products/{k}/">{k}</a>' for k in kids)
                             + "</body></html>")
        self.assertEqual(self.missing(files), [])

    def test_sphinx_module_listings_are_not_sections(self):
        files = {"index.html": html_linksr4("Home", '<a href="/_modules/pkg/">m</a>'),
                 "_modules/pkg/index.html": html_linksr4("Module pkg", "")}
        for k in ("a", "b", "c"):
            files[f"_modules/pkg/{k}/index.html"] = html_linksr4(f"Module {k}", "")
        self.assertEqual(self.missing(files), [])

    def test_real_pagination_still_counts(self):
        kids = ["alpha", "beta", "gamma"]
        files = self.hub(kids, kids[:2])
        files["products/page/2/index.html"] = html_linksr4("Products page 2",
                                                   '<a href="/products/gamma/">gamma</a>')
        self.assertEqual(self.missing(files), [])

    def test_hubs_scale_linearly(self):
        class P:
            def __init__(self, key):
                self.key, self.url = key, "https:" + key + "/"
        pages = [P("//s.com/h%d" % h) for h in range(400)]
        pages += [P("//s.com/h%d/k%d" % (h, k)) for h in range(400) for k in range(20)]
        graph = {"inbound": {p.url: [] for p in pages}, "outbound": {}}
        started = time.perf_counter()
        found = signals.hub_links(pages, graph)
        self.assertEqual(len(found), 400)
        self.assertLess(time.perf_counter() - started, 1.0)


class SubPathRobots(SiteLinksR4):
    def test_a_build_robots_under_a_sub_path_is_not_the_hosts(self):
        import contextlib
        import io
        import json
        from indexgap import cli
        root = tempfile.mkdtemp(prefix="indexgap-r4-")
        self.addCleanup(shutil.rmtree, root, True)
        os.makedirs(os.path.join(root, "a"), exist_ok=True)
        for name, text in {"index.html": html_linksr4("Docs home", '<a href="/repo/a/">a</a>'),
                           "a/index.html": html_linksr4("Install guide", '<a href="/repo/">home</a>'),
                           "robots.txt": "User-agent: *\nDisallow: /\n"}.items():
            with open(os.path.join(root, name), "w", encoding="utf-8") as fh:
                fh.write(text)
        out = os.path.join(root, "..", os.path.basename(root) + "-out.html")
        self.addCleanup(lambda: [os.remove(p) for p in (out, out[:-5] + ".json")
                                 if os.path.exists(p)])
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(io.StringIO()):
            cli.main(["check", root, "--site", "https://user.github.io/repo/", "--out", out])
        with open(out[:-5] + ".json", encoding="utf-8") as fh:
            codes = {i["code"] for i in json.load(fh)["issues"]}
        self.assertNotIn("robots-blocks-all", codes)
        self.assertNotIn("no-robots", codes)
        self.assertIn("user.github.io/robots.txt", stdout.getvalue())


# ============================================================================
# test_links_r5.py
#
# Ссылки и хабы — то, что осталось после четвёртой батареи.
#
# * страница-список раздела находится обходом от хаба: буква указателя с двумя
#   детьми, последний лист пагинации, `/plumbing-2/` рядом с `/plumbing/`;
#   а блок «рядом» на странице-ребёнке хаб не заменяет;
# * ссылка в форме, которую хостинг не отдаёт: `/about.html` при
#   `about/index.html`, `/faq/` при `faq.html`;
# * ссылка, совпавшая со страницей только без учёта регистра;
# * слаг с точкой (`/v1.2/`) — страница, а не файл;
# * ссылки со страниц, закрытых в robots.txt, поисковик не читает.
# ============================================================================


def html_linksr5(title, body="", head=""):
    return (f'<!doctype html><html lang="en"><head><title>{title}</title>'
            '<meta name="description" content="A page of the test site for the checks">'
            f'{head}</head><body><main><h1>{title}</h1><p>{TEXT}</p>{body}</main></body></html>')


def links(*urls):
    return "".join(f'<a href="{u}">link {n}</a> ' for n, u in enumerate(urls))


class SiteLinksR5(unittest.TestCase):
    def write(self, files, parent=None):
        top = tempfile.mkdtemp(prefix="indexgap-r5-")
        self.addCleanup(shutil.rmtree, top, True)
        root = os.path.join(top, "site")
        os.makedirs(root)
        for name, text in files.items():
            path = os.path.join(root, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        for name, text in (parent or {}).items():
            with open(os.path.join(top, name), "w", encoding="utf-8") as fh:
                fh.write(text)
        return root

    def run_checks(self, files, site="https://example.com", parent=None, **kw):
        root = self.write(files, parent)
        pages = core.load_pages(root, site)[0]
        return pages, checks.run_all(pages, site.rstrip("/") + "/", **kw)

    def issues(self, files, site="https://example.com", **kw):
        return self.run_checks(files, site, **kw)[1]["issues"]

    def of(self, files, code, **kw):
        return [i for i in self.issues(files, **kw) if i[2] == code]


class Listings(SiteLinksR5):
    def missing(self, files):
        return self.of(files, "hub-missing-links")

    def kids(self, files, names, hub="plumbing"):
        for k in names:
            files[f"{hub}/{k}/index.html"] = html_linksr5(f"Plumbers in {k}", links(f"/{hub}/"))
        return files

    def test_sparse_letters_of_an_index_are_listings(self):
        letters = {"a": ["albany", "austin"], "b": ["boston", "boise", "buffalo"],
                   "x": ["xenia"], "z": ["zion", "zanesville"]}
        for form in ("letter-{0}", "{0}"):
            with self.subTest(form=form):
                files = {"index.html": html_linksr5("Home", links("/plumbing/")),
                         "plumbing/index.html": html_linksr5("Plumbing", links(*(
                             f"/plumbing/{form.format(l)}/" for l in letters)))}
                for l, names in letters.items():
                    files[f"plumbing/{form.format(l)}/index.html"] = html_linksr5(
                        f"Letter {l}", links("/plumbing/", *(f"/plumbing/{n}/" for n in names)))
                    self.kids(files, names)
                self.assertEqual(self.missing(files), [])

    def test_letters_one_level_deeper_are_listings(self):
        letters = {"a": ["albany", "austin"], "b": ["boston"], "z": ["zion", "zanesville"]}
        files = {"index.html": html_linksr5("Home", links("/plumbing/")),
                 "plumbing/index.html": html_linksr5("Plumbing", links(*(
                     f"/plumbing/az/{l}/" for l in letters)))}
        for l, names in letters.items():
            # Навигация по буквам — на каждой букве: это не делает её ссылки чужими.
            files[f"plumbing/az/{l}/index.html"] = html_linksr5(f"Letter {l}", links(
                *(f"/plumbing/az/{x}/" for x in letters), *(f"/plumbing/{n}/" for n in names)))
            self.kids(files, names)
        self.assertEqual(self.missing(files), [])

    def states(self, extra_links=()):
        states = {"texas": ["austin", "dallas"], "ohio": ["dayton"], "utah": ["provo", "ogden"]}
        files = {"index.html": html_linksr5("Home", links("/plumbing/")),
                 "plumbing/index.html": html_linksr5("Plumbing", links(*(
                     f"/plumbing/by-state/{s}/" for s in states)))}
        for s, names in states.items():
            files[f"plumbing/by-state/{s}/index.html"] = html_linksr5(f"Plumbing in {s}", links(
                *(f"/plumbing/by-state/{x}/" for x in states), *extra_links,
                *(f"/plumbing/{n}/" for n in names)))
            self.kids(files, names)
        return files

    def test_a_deeper_list_page_counts_whatever_its_size(self):
        self.assertEqual(self.missing(self.states()), [])

    def test_a_deeper_page_that_mostly_links_elsewhere_is_not_a_list(self):
        files = self.states(extra_links=[f"/plumbing/austin/{x}/" for x in "abcdefg"])
        for x in "abcdefg":
            files[f"plumbing/austin/{x}/index.html"] = html_linksr5(f"Austin {x}", links("/plumbing/"))
        self.assertEqual(len(self.missing(files)), 1)

    def pages_of(self, pager, per=10, total=53):
        names = [f"city{i}" for i in range(total)]
        files = {"index.html": html_linksr5("Home", links("/plumbing/")),
                 "plumbing/index.html": html_linksr5("Plumbing", links(
                     *(f"/plumbing/{k}/" for k in names[:per]), pager(2)))}
        count = (total + per - 1) // per
        for n in range(2, count + 1):
            nxt = [pager(n + 1)] if n < count else []
            files[pager(n).strip("/") + "/index.html"] = html_linksr5(f"Plumbing, page {n}", links(
                *(f"/plumbing/{k}/" for k in names[(n - 1) * per:n * per]), *nxt))
        return self.kids(files, names)

    def test_pagination_pages_at_any_size(self):
        for pager in (lambda n: f"/plumbing/page-{n}/", lambda n: f"/plumbing/strona/{n}/",
                      lambda n: f"/plumbing/p{n}/", lambda n: f"/plumbing/page/{n}/",
                      lambda n: f"/plumbing/{n}/"):
            with self.subTest(pager=pager(2)):
                self.assertEqual(self.missing(self.pages_of(pager)), [])

    def test_sibling_pagination_belongs_to_the_hub(self):
        files = self.pages_of(lambda n: f"/plumbing-{n}/")
        self.assertEqual(self.missing(files), [])

    def test_sibling_pagination_is_not_a_missing_page_of_the_parent(self):
        files = {"index.html": html_linksr5("Home", links("/services/")),
                 "services/index.html": html_linksr5("Services", links("/services/plumbing/",
                                                                "/services/roofing/")),
                 "services/roofing/index.html": html_linksr5("Roofing", links("/services/")),
                 "services/plumbing/index.html": html_linksr5("Plumbing", links(
                     "/services/plumbing/a/", "/services/plumbing-2/")),
                 "services/plumbing-2/index.html": html_linksr5("Plumbing, page 2", links(
                     "/services/plumbing/b/")),
                 "services/plumbing/a/index.html": html_linksr5("Plumbing a", links("/services/")),
                 "services/plumbing/b/index.html": html_linksr5("Plumbing b", links("/services/"))}
        self.assertEqual(self.missing(files), [])

    def test_a_rotating_nearby_block_does_not_hide_the_gap(self):
        names = [f"city{i}" for i in range(20)]
        files = {"index.html": html_linksr5("Home", links("/plumbing/")),
                 "plumbing/index.html": html_linksr5("Plumbing", links("/plumbing/city0/",
                                                               "/plumbing/city1/"))}
        for i, k in enumerate(names):
            nearby = [f"/plumbing/{names[(i + j) % 20]}/" for j in range(1, 6)]
            files[f"plumbing/{k}/index.html"] = html_linksr5(f"Plumbers in {k}",
                                                     links("/plumbing/", *nearby))
        found = self.missing(files)
        self.assertEqual(len(found), 1)
        self.assertIn("18", found[0][3])

    def test_a_post_slug_like_p7_is_a_page_not_pagination(self):
        posts = [f"p{i}" for i in range(8)]
        files = {"index.html": html_linksr5("Home", links("/posts/")),
                 "posts/index.html": html_linksr5("Posts", links(*(f"/posts/{p}/" for p in posts[:3])))}
        self.kids(files, posts, hub="posts")
        found = self.missing(files)
        self.assertEqual(len(found), 1)
        self.assertIn("5", found[0][3])


class Broken(SiteLinksR5):
    def site(self, *extra, **files):
        base = {"index.html": html_linksr5("Home", links("/plumbing/", "/plumbing/boston/", *extra)),
                "plumbing/index.html": html_linksr5("Plumbing", links("/plumbing/boston/")),
                "plumbing/boston/index.html": html_linksr5("Boston", links("/plumbing/")),
                "guides/index.html": html_linksr5("Guides", links("/"))}
        base.update({k.replace("__", "/"): v for k, v in files.items()})
        return base

    def broken(self, files):
        return " ".join(i[3] for i in self.of(files, "broken-link"))

    def test_a_dotted_slug_is_a_page_not_a_file(self):
        for slug in ("/plumbing/v1.2/", "/guides/gost-12.4.011/", "/guides/node.js/",
                     "/guides/asp.net"):
            with self.subTest(slug=slug):
                self.assertIn(slug.rstrip("/"), self.broken(self.site(slug)))

    def test_files_are_still_not_pages(self):
        found = self.broken(self.site("/files/price.pdf", "/img/a.webp", "/guides/app.js",
                                      "/fonts/a.woff2", "/feed.atom", "/data.csv"))
        self.assertEqual(found, "")

    def test_a_file_of_the_build_is_not_broken_whatever_its_extension(self):
        found = self.broken(self.site("/download/setup.exe", "/guides/v1.2.tar.xz",
                                      **{"download__setup.exe": "MZ",
                                         "guides__v1.2.tar.xz": "x"}))
        self.assertEqual(found, "")

    def test_a_folder_with_only_files_is_not_a_page(self):
        found = self.broken(self.site("/downloads/", **{"downloads__x.pdf": "%PDF"}))
        self.assertIn("/downloads", found)

    def test_a_folder_with_a_server_route_is_a_page(self):
        found = self.broken(self.site("/start", **{"start__page.js": "module.exports = {}"}))
        self.assertEqual(found, "")

    def test_a_link_in_the_wrong_case(self):
        files = self.site("/Plumbing/Boston/")
        self.assertEqual(self.of(files, "broken-link"), [])
        found = self.of(files, "wrong-link-form")
        self.assertEqual(len(found), 1)
        self.assertIn("/Plumbing/Boston", found[0][3])
        self.assertIn("/plumbing/boston", found[0][3])

    def test_case_of_the_host_and_of_percent_codes_does_not_matter(self):
        files = self.site("https://EXAMPLE.com/plumbing/boston/", "/%d0%b1%d0%bb%d0%be%d0%b3/",
                          **{"блог/index.html": html_linksr5("Блог", links("/"))})
        self.assertEqual(self.broken(files), "")
        self.assertEqual(self.of(files, "wrong-link-form"), [])


class HostForms(SiteLinksR5):
    def site(self, *hrefs, site="https://example.com", parent=None, **files):
        prefix = urlsplit(site).path.rstrip("/")
        base = {"index.html": html_linksr5("Home", links(*(prefix + h for h in hrefs))),
                "about/index.html": html_linksr5("About us", links(prefix + "/")),
                "faq.html": html_linksr5("Questions", links(prefix + "/"))}
        base.update({k.replace("__", "/"): v for k, v in files.items()})
        return self.run_checks(base, site, parent=parent)

    def found(self, *hrefs, **kw):
        pages, result = self.site(*hrefs, **kw)
        self.assertEqual([i for i in result["issues"] if i[2] == "broken-link"], [])
        return [i[3] for i in result["issues"] if i[2] == "wrong-link-form"]

    def test_html_link_to_a_folder_page(self):
        found = self.found("/about.html")
        self.assertEqual(len(found), 1)
        self.assertIn("/about.html", found[0])
        self.assertIn("/about/", found[0])

    def test_slash_link_to_a_flat_page(self):
        found = self.found("/faq/")
        self.assertEqual(len(found), 1)
        self.assertIn("/faq/", found[0])
        self.assertIn("/faq.html", found[0])

    def test_the_slash_form_never_becomes_the_address_of_a_flat_page(self):
        pages, _ = self.site("/faq/", "/faq/")
        urls = sorted(p.url for p in pages)
        self.assertIn("https://example.com/faq.html", urls)
        self.assertNotIn("https://example.com/faq/", urls)

    def test_forms_every_static_host_serves(self):
        self.assertEqual(self.found("/about/", "/about", "/about/index.html",
                                    "/faq.html", "/faq"), [])

    def test_a_flat_file_next_to_a_folder_of_the_same_name(self):
        # Какую из двух форм отдаст хостинг, не понять — и судить не о чем.
        pages, result = self.site("/faq/", "/faq.html", **{"faq__index.html": html_linksr5("FAQ index")})
        self.assertNotIn("broken-link", [i[2] for i in result["issues"]])
        self.assertNotIn("wrong-link-form", [i[2] for i in result["issues"]])

    def test_a_sub_path_site(self):
        found = self.found("/faq/", site="https://user.github.io/repo/")
        self.assertEqual(len(found), 1)

    def test_a_redirect_rule_covers_the_link(self):
        cases = [{"_redirects": "/faq/  /faq  301\n/about.html /about/ 301\n"}]
        for files in cases:
            with self.subTest(files=files):
                self.assertEqual(self.found("/faq/", "/about.html", **files), [])
        # Запасной вход SPA отдаёт главную с кодом 200 — это мягкий 404, а не
        # перенаправление (1.27).
        self.assertEqual(len(self.found("/faq/", "/about.html",
                                        _redirects="/*  /index.html  200\n")), 1)
        toml = ('[[redirects]]\n  from = "/faq/"\n  to = "/faq"\n'
                '[[redirects]]\n  from = "/about.html"\n  to = "/about/"\n')
        self.assertEqual(self.found("/faq/", "/about.html", parent={"netlify.toml": toml}), [])
        vercel = '{"redirects": [{"source": "/faq/", "destination": "/faq"}]}'
        self.assertEqual(len(self.found("/faq/", "/about.html",
                                        parent={"vercel.json": vercel})), 1)
        self.assertEqual(self.found("/faq/", "/about.html",
                                    parent={"vercel.json": '{"cleanUrls": true}'}), [])


class VercelSources(SiteLinksR5):
    """`source` в vercel.json — синтаксис path-to-regexp, с группами-выражениями."""

    def matches(self, pattern, path):
        regex = core._route_regex(pattern)
        return bool(regex and regex.match(path))

    def test_groups_with_expressions(self):
        cases = [("/blog/:slug((?!draft).*)", "/blog/hello/", True),
                 ("/blog/:slug((?!draft).*)", "/blog/draft-1/", False),
                 ("/(.*)\\.pdf", "/files/a.pdf", True),
                 ("/(.*)\\.pdf", "/files/a/", False),
                 ("/((?!blog).*)", "/docs/b/", True),
                 ("/((?!blog).*)", "/blog/a/", False),
                 ("/:id(\\d+)", "/123", True),
                 ("/:id(\\d+)", "/abc", False),
                 ("/docs{/:page}?", "/docs", True),
                 ("/docs{/:page}?", "/docs/a", True),
                 ("/glossary/(.*)", "/glossary/c/", True),
                 ("/glossary/*", "/glossary/c/", True),
                 ("/blog/:path*", "/blog/a/", True),
                 ("/a.b/:x", "/aXb/1", False)]
        for pattern, path, expected in cases:
            with self.subTest(pattern=pattern, path=path):
                self.assertEqual(self.matches(pattern, path), expected)

    def test_a_pattern_it_cannot_read_is_skipped(self):
        for pattern in ("/(unclosed", "/:x([z-a])", "/(a))"):
            with self.subTest(pattern=pattern):
                self.assertIsNone(core._route_regex(pattern))

    def test_a_negative_lookahead_rule_closes_the_rest(self):
        vercel = ('{"headers": [{"source": "/((?!blog).*)", "headers": '
                  '[{"key": "X-Robots-Tag", "value": "noindex"}]}]}')
        files = {"index.html": html_linksr5("Home", links("/blog/a/", "/docs/b/")),
                 "blog/a/index.html": html_linksr5("Blog a", links("/")),
                 "docs/b/index.html": html_linksr5("Docs b", links("/"))}
        root = self.write(files, {"vercel.json": vercel})
        pages = core.load_pages(root, "https://example.com")[0]
        closed = sorted(p.url for p in pages if p.noindex)
        self.assertEqual(closed, ["https://example.com/", "https://example.com/docs/b/"])

    def test_an_unreadable_rule_closes_nothing_and_says_so(self):
        vercel = ('{"headers": [{"source": "/(unclosed", "headers": '
                  '[{"key": "X-Robots-Tag", "value": "noindex"}]}]}')
        root = self.write({"index.html": html_linksr5("Home")}, {"vercel.json": vercel})
        pages, problems = core.load_pages(root, "https://example.com")
        self.assertEqual([p.url for p in pages if p.noindex], [])
        self.assertTrue(any("/(unclosed" in p for p in problems), problems)


class BehindRobots(SiteLinksR5):
    """Страница, закрытая в robots.txt, не читается: её ссылки поисковик не видит."""

    FILES = {"index.html": html_linksr5("Home", links("/plumbing/", "/private/")),
             "plumbing/index.html": html_linksr5("Plumbing", links("/")),
             "private/index.html": html_linksr5("Private", links("/plumbing/denver/")),
             "plumbing/denver/index.html": html_linksr5("Denver", links("/plumbing/"))}

    def test_links_from_a_blocked_page_do_not_reach(self):
        _, result = self.run_checks(self.FILES, blocked={"https://example.com/private/"})
        found = [i for i in result["issues"] if i[2] == "unreachable"]
        self.assertEqual([i[1] for i in found], ["https://example.com/plumbing/denver/"])
        self.assertIn("robots.txt", found[0][3])
        # Сама закрытая страница — не «недостижимая»: о ней скажет robots-blocks-page.
        self.assertNotIn("https://example.com/private/", [i[1] for i in found])

    def test_without_robots_nothing_changes(self):
        _, result = self.run_checks(self.FILES)
        self.assertEqual([i for i in result["issues"] if i[2] == "unreachable"], [])

    def test_the_cli_reads_robots_of_the_build(self):
        import contextlib
        import io
        import json
        from indexgap import cli
        files = dict(self.FILES, **{"robots.txt": "User-agent: *\nDisallow: /private/\n"})
        root = self.write(files)
        out = os.path.join(os.path.dirname(root), "report.html")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            cli.main(["check", root, "--site", "https://example.com/", "--out", out])
        with open(out[:-5] + ".json", encoding="utf-8") as fh:
            issues = json.load(fh)["issues"]
        unreachable = [i["url"] for i in issues if i["code"] == "unreachable"]
        self.assertEqual(unreachable, ["https://example.com/plumbing/denver/"])

    def test_a_site_closed_whole_is_not_a_flood(self):
        from indexgap import aeo
        root = self.write(dict(self.FILES, **{"robots.txt": "User-agent: *\nDisallow: /\n"}))
        pages = core.load_pages(root, "https://example.com")[0]
        robots = aeo.read_robots(os.path.join(root, "robots.txt"))
        self.assertEqual(aeo.blocked_urls(pages, robots), set())


# ============================================================================
# test_broken_links.py
#
# `broken-link`: внутренняя ссылка на страницу, которой в сборке нет.
#
# `link_graph` такие ссылки собирал всегда — и пользовался ими только для
# догадки о неверном корне каталога. Находки не было: шаблон, ссылающийся на
# строки, которые фильтр выкинул из сборки, давал тысячи ссылок в 404, и пакет
# молчал. Ложные тревоги здесь легко устроить, поэтому правила осторожные:
# ассеты (`.pdf`, `.png`, `.xml`) не страницы; ссылка в раздел, которого в
# сборке нет вовсе (проверяли только /blog, а ссылка в /pricing), — не
# поломка, а другая часть сайта.
# ============================================================================


SITE_BROKENLINKS = "https://example.com"
TEXT_BROKENLINKS = " ".join(["Аренда спецтехники в городе с доставкой и машинистом."] * 8)


def html_brokenlinks(title, links=()):
    anchors = " ".join(f'<a href="{href}">ссылка {n}</a>' for n, href in enumerate(links))
    return (f"<!doctype html><html lang=\"ru\"><head><title>{title}</title></head>"
            f"<body><main><h1>{title}</h1><p>{TEXT_BROKENLINKS} {title}</p>{anchors}</main></body></html>")


class BrokenLinksBrokenLinks(unittest.TestCase):
    def build(self, files):
        root = tempfile.mkdtemp(prefix="indexgap-broken-")
        self.addCleanup(shutil.rmtree, root, True)
        for name, text in files.items():
            path = os.path.join(root, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        pages = core.load_pages(root, SITE_BROKENLINKS)[0]
        return checks.run_all(pages, SITE_BROKENLINKS + "/")["issues"]

    def broken(self, issues):
        return {u: m for level, u, c, m in issues if c == "broken-link"}

    def site(self, extra_links=(), **files):
        base = {
            "index.html": html_brokenlinks("Главная", ["/cities/", "/cities/omsk/", "/cities/tomsk/",
                                            *extra_links]),
            "cities/index.html": html_brokenlinks("Города", ["/", "/cities/omsk/", "/cities/tomsk/"]),
            "cities/omsk/index.html": html_brokenlinks("Омск", ["/cities/", "/cities/tomsk/"]),
            "cities/tomsk/index.html": html_brokenlinks("Томск", ["/cities/", "/cities/omsk/"]),
        }
        base.update({k.replace("__", "/"): v for k, v in files.items()})
        return self.build(base)

    def test_a_link_to_a_missing_row_page_is_reported(self):
        issues = self.site(extra_links=["/cities/kursk/"])
        found = self.broken(issues)
        self.assertEqual(list(found), [SITE_BROKENLINKS + "/"])
        self.assertIn("/cities/kursk", found[SITE_BROKENLINKS + "/"])
        level = [i[0] for i in issues if i[2] == "broken-link"][0]
        self.assertEqual(level, "warning")

    def test_a_missing_root_level_page_is_reported_when_the_home_is_built(self):
        self.assertIn(SITE_BROKENLINKS + "/", self.broken(self.site(extra_links=["/pricing"])))

    def test_assets_and_feeds_are_not_pages(self):
        issues = self.site(extra_links=["/files/price.pdf", "/img/a.png", "/feed.xml",
                                        "/sitemap.xml", "/robots.txt"])
        self.assertEqual(self.broken(issues), {})

    def test_query_and_fragment_of_an_existing_page_are_fine(self):
        issues = self.site(extra_links=["/cities/omsk/?utm_source=nav", "/cities/#list",
                                        "/cities/omsk/index.html"])
        self.assertEqual(self.broken(issues), {})

    def test_a_section_outside_the_checked_part_is_not_broken(self):
        # Проверяли только /blog: ссылки в /pricing и /docs/… — другая часть сайта.
        issues = self.build({
            "blog/a/index.html": html_brokenlinks("A", ["/blog/b/", "/pricing", "/docs/start/"]),
            "blog/b/index.html": html_brokenlinks("B", ["/blog/a/", "/blog/missing/"]),
        })
        found = self.broken(issues)
        self.assertEqual(list(found), [SITE_BROKENLINKS + "/blog/b/"])
        self.assertIn("/blog/missing", found[SITE_BROKENLINKS + "/blog/b/"])
        self.assertNotIn("pricing", " ".join(found.values()))

    def test_one_finding_per_page_naming_the_targets(self):
        issues = self.site(extra_links=["/cities/kursk/", "/cities/orel/", "/cities/kursk/"])
        found = self.broken(issues)
        self.assertEqual(len([i for i in issues if i[2] == "broken-link"]), 1)
        self.assertIn("2", found[SITE_BROKENLINKS + "/"])

    def test_server_routes_of_the_build_are_not_broken(self):
        # Next.js: динамический маршрут без HTML — `[lang]/start/page.js`.
        # На живом многоязычном каталоге 527 страниц ссылались на /en/start и /ru/start.
        issues = self.build({
            "index.html": html_brokenlinks("Главная", ["/en/", "/en/a/", "/en/start", "/pricing",
                                            "/blog/hello-world", "/en/missing/"]),
            "en/index.html": html_brokenlinks("EN", ["/", "/en/a/"]),
            "en/a/index.html": html_brokenlinks("A", ["/en/"]),
            "[lang]/start/page.js": "module.exports = {}",
            "(marketing)/pricing/page.js": "module.exports = {}",
            "blog/[...slug]/page.js": "module.exports = {}",
        })
        found = self.broken(issues)
        self.assertEqual(list(found), [SITE_BROKENLINKS + "/"])
        self.assertIn("/en/missing", found[SITE_BROKENLINKS + "/"])
        for route in ("start", "pricing", "hello-world"):
            self.assertNotIn(route, found[SITE_BROKENLINKS + "/"])

    def test_external_links_are_not_judged(self):
        self.assertEqual(self.broken(self.site(extra_links=["https://other.org/x/"])), {})


if __name__ == "__main__":
    unittest.main()


class BareIndex(unittest.TestCase):
    def test_a_bare_index_link_is_the_page(self):
        # VitePress cleanUrls: href="/en-US/resource/index".
        self.assertEqual(core.url_key(SITE_BROKENLINKS + "/en-US/resource/index"),
                         core.url_key(SITE_BROKENLINKS + "/en-US/resource/"))
        self.assertEqual(core.url_key(SITE_BROKENLINKS + "/en-US/resource/index/"),
                         core.url_key(SITE_BROKENLINKS + "/en-US/resource/"))
        self.assertEqual(core.url_key(SITE_BROKENLINKS + "/index"), core.url_key(SITE_BROKENLINKS + "/"))
        self.assertNotEqual(core.url_key(SITE_BROKENLINKS + "/reindex"), core.url_key(SITE_BROKENLINKS + "/"))


# ============================================================================
# test_review_links.py
#
# Ссылки и адреса: находки ревью десяти агентов перед публичным запуском.
#
# Страница `about.html` получает адрес `/about/` — так её удобно сравнивать. Но
# ссылки с неё разрешались от этого же красивого адреса, а не от места, где файл
# лежит: `contact.html` превращался в `/about/contact.html`, которого нет. Сайт
# из плоских файлов — Sphinx, mdBook, MkDocs, рукописный — получал сирот на
# каждой странице, на которую вели только относительные ссылки, и «canonical на
# другую страницу» там, где canonical указывал на себя.
# ============================================================================


SITE_REVIEWLINKS = "https://example.com"
TEXT_REVIEWLINKS = "<p>" + "слово " * 150 + "</p>"


def html_reviewlinks(title, links=(), head=""):
    anchors = "".join(f'<a href="{href}">ссылка {i}</a>' for i, href in enumerate(links))
    return (f"<html><head><title>{title} — страница сайта</title>{head}</head>"
            f"<body><main><h1>{title}</h1>{TEXT_REVIEWLINKS}{anchors}</main></body></html>")


class Fixture(unittest.TestCase):
    def site(self, files):
        root = tempfile.mkdtemp(prefix="indexgap-links-")
        self.addCleanup(shutil.rmtree, root, True)
        for rel, text in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        pages = core.load_pages(root, SITE_REVIEWLINKS)[0]
        return pages, checks.run_all(pages, SITE_REVIEWLINKS + "/")

    def codes(self, result, *wanted):
        return sorted((i[1].replace(SITE_REVIEWLINKS, ""), i[2]) for i in result["issues"] if i[2] in wanted)


class TestRelativeLinks(Fixture):
    def test_relative_link_from_flat_file_resolves_against_its_directory(self):
        _, result = self.site({
            "index.html": html_reviewlinks("Главная", ["about.html", "docs/a.html"]),
            "about.html": html_reviewlinks("О нас", ["contact.html", "./team.html"]),
            "contact.html": html_reviewlinks("Контакты", ["index.html"]),
            "team.html": html_reviewlinks("Команда", ["index.html"]),
            "docs/a.html": html_reviewlinks("Документ А", ["../index.html", "b.html"]),
            "docs/b.html": html_reviewlinks("Документ Б", ["a.html"]),
        })
        self.assertEqual(self.codes(result, "orphan", "unreachable"), [])

    def test_relative_canonical_from_flat_file_is_its_own(self):
        _, result = self.site({
            "index.html": html_reviewlinks("Главная", ["guide/intro.html"]),
            "guide/intro.html": html_reviewlinks("Введение", ["../index.html"],
                                     head='<link rel="canonical" href="intro.html">'),
        })
        self.assertEqual(self.codes(result, "canonical-elsewhere"), [])

    def test_directory_pages_are_unchanged(self):
        pages, result = self.site({
            "index.html": html_reviewlinks("Главная", ["guide/"]),
            "guide/index.html": html_reviewlinks("Гид", ["setup/", "../"]),
            "guide/setup/index.html": html_reviewlinks("Установка", ["../"]),
        })
        self.assertEqual(self.codes(result, "orphan", "unreachable"), [])

    def test_markdown_sibling_links_resolve_from_the_file(self):
        """MkDocs, Docusaurus и GitHub пишут ссылку на соседний файл: `[b](b.md)`."""
        md = "---\ntitle: {0}\n---\n\n# {0}\n\n" + "слово " * 150 + "\n\n{1}\n"
        _, result = self.site({
            "index.md": md.format("Главная", "[a](docs/a.md)"),
            "docs/a.md": md.format("Документ А", "[b](b.md) и [домой](../index.md)"),
            "docs/b.md": md.format("Документ Б", "[a](a.md)"),
        })
        self.assertEqual(self.codes(result, "orphan", "unreachable"), [])

    def test_markdown_pretty_links_resolve_from_the_rendered_address(self):
        """Hugo и Jekyll: ссылка написана от адреса, по которому страница выйдет."""
        md = "---\ntitle: {0}\n---\n\n# {0}\n\n" + "слово " * 150 + "\n\n{1}\n"
        _, result = self.site({
            "index.md": md.format("Главная", "[a](posts/a/)"),
            "posts/a.md": md.format("Пост А", "[b](../b/)"),
            "posts/b.md": md.format("Пост Б", "[a](../a/)"),
        })
        self.assertEqual(self.codes(result, "orphan", "unreachable"), [])


class TestRedirectStubs(Fixture):
    """
    Заглушка-редирект не проверяется как страница — значит, признать заглушкой
    настоящую страницу нельзя: все её находки молча пропадут.
    """

    def stub_urls(self, files):
        pages, _ = self.site(files)
        return sorted(p.url.replace(SITE_REVIEWLINKS, "") for p in pages if checks.redirect_target(p))

    def test_noscript_or_delayed_refresh_and_quoted_digest_are_not_stubs(self):
        noscript = '<noscript><meta http-equiv="refresh" content="0; url=/nojs/"></noscript>'
        self.assertEqual(self.stub_urls({
            "index.html": html_reviewlinks("Главная", ["a/", "b/", "c/", "d/"], head=noscript),
            "a/index.html": html_reviewlinks("Автообновление", ["../"],
                                 head='<meta http-equiv="refresh" content="300; url=/a/">'),
            "b/index.html": html_reviewlinks("Про Next.js", ["../"]).replace(
                "</main>", "<code>NEXT_REDIRECT;replace;/login;307;</code></main>"),
            "c/index.html": html_reviewlinks("Закомментировано", ["../"],
                                 head='<!-- <meta http-equiv="refresh" content="0; url=/old/"> -->'),
            "d/index.html": html_reviewlinks("Пример в тексте", ["../"]).replace(
                "</main>", '<pre>&lt;meta http-equiv="refresh" content="0; url=/x/"&gt;</pre></main>'),
        }), [])

    def test_a_markdown_page_showing_a_redirect_is_not_a_stub(self):
        md = ("---\ntitle: Как сделать редирект\n---\n\n# Редирект\n\n" + "слово " * 150
              + '\n\n```html\n<meta http-equiv="refresh" content="0; url=/new/">\n```\n')
        self.assertEqual(self.stub_urls({"index.md": md}), [])

    def test_real_stubs_are_still_stubs(self):
        next_stub = ('<!doctype html><html><head><title>x</title></head><body>'
                     '<script>self.__next_f.push([1,"NEXT_REDIRECT;replace;/en;307;"])</script>'
                     "</body></html>")
        alias = ('<!doctype html><html><head><title>/new/</title>'
                 '<link rel="canonical" href="/new/">'
                 '<meta http-equiv="refresh" content="0; url=/new/"></head></html>')
        self.assertEqual(self.stub_urls({
            "index.html": next_stub,
            "old/index.html": alias,
            "en/index.html": html_reviewlinks("Главная", ["/new/"]),
            "new/index.html": html_reviewlinks("Новая", ["/en/"]),
        }), ["/", "/old/"])


class TestUrlIdentity(Fixture):
    def test_query_idn_and_default_port_links_resolve(self):
        """`/a/?utm_source=nav` — ссылка на `/a/`: метка в адресе страницу не меняет."""
        _, result = self.site({
            "index.html": html_reviewlinks("Главная", ["/a/?utm_source=nav", "/b/?ref=home#top",
                                           "https://example.com:443/c/"]),
            "a/index.html": html_reviewlinks("А", ["/"]),
            "b/index.html": html_reviewlinks("Б", ["/"]),
            "c/index.html": html_reviewlinks("В", ["/"]),
        })
        self.assertEqual(self.codes(result, "orphan", "unreachable"), [])

    def test_idn_host_and_its_punycode_are_one_site(self):
        root = tempfile.mkdtemp(prefix="indexgap-idn-")
        self.addCleanup(shutil.rmtree, root, True)
        for rel, text in {
                "index.html": html_reviewlinks("Главная", ["https://xn--e1afmkfd.xn--p1ai/a/"]),
                "a/index.html": html_reviewlinks("А", ["https://пример.рф/"])}.items():
            os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
            with open(os.path.join(root, rel), "w", encoding="utf-8") as fh:
                fh.write(text)
        pages = core.load_pages(root, "https://пример.рф")[0]
        result = checks.run_all(pages, "https://пример.рф/")
        self.assertEqual([i[2] for i in result["issues"] if i[2] in ("orphan", "unreachable")], [])

    def test_links_through_redirect_stub_reach_target(self):
        """Алиасы Hugo: страница-заглушка без единой <a>, но с переадресацией."""
        def alias(to):
            return (f'<html><head><title>{to}</title><meta http-equiv="refresh" '
                    f'content="0; url={to}"></head></html>')
        _, result = self.site({
            "index.html": html_reviewlinks("Главная", ["/old-docs/"]),
            "old-docs/index.html": alias("/docs/"),
            "docs/index.html": alias("/docs/intro/"),
            "docs/intro/index.html": html_reviewlinks("Введение", ["/docs/more/"]),
            "docs/more/index.html": html_reviewlinks("Дальше", ["/"]),
        })
        self.assertEqual(self.codes(result, "orphan", "unreachable"), [])


class TestOneOrphanList(Fixture):
    def test_orphan_count_is_the_same_everywhere(self):
        closed = html_reviewlinks("Закрытая").replace("<head>", '<head><meta name="robots" content="none">')
        stub = ('<html><head><title>x</title><meta http-equiv="refresh" '
                'content="0; url=/a/"></head></html>')
        _, result = self.site({
            "index.html": html_reviewlinks("Главная", ["/a/"]),
            "a/index.html": html_reviewlinks("А", ["/"]),
            "closed/index.html": closed,
            "old/index.html": stub,
            "lost/index.html": html_reviewlinks("Потерянная", ["/"]),
        })
        found = [i[1].replace(SITE_REVIEWLINKS, "") for i in result["issues"] if i[2] == "orphan"]
        self.assertEqual(found, ["/lost/"])
        self.assertEqual([u.replace(SITE_REVIEWLINKS, "") for u in result["graph"]["orphans"]], found)


if __name__ == "__main__":
    unittest.main()
