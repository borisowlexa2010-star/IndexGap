# -*- coding: utf-8 -*-
"""
Раскладка сборки: файлы и адреса, формы адресов, сборки генераторов и стеки.

Собрано из:
- test_127_frameworks.py — 1.27: сборки генераторов, на которых check ошибался.
- test_129_g24.py — 1.29 (g24): раскладка файлов и скорость на больших сайтах.
- test_130_urlid.py — 1.30 (urlid): два файла с одним ключом адреса.
- test_130_forms.py — 1.30 (forms): адрес в форме, которой хостинг не отдаёт.
- test_132_stacks.py — 1.32: на чём собран сайт и как его видят краулеры.
"""

import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unicodedata
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода
from helpers import write_in as write

from indexgap import cli, core, checks, content, i18n, stacks


# ============================================================================
# test_127_frameworks.py
#
# 1.27: сборки генераторов, на которых check ошибался.
#
# * Имя страницы ошибки (`404`, `500`) в глубине сборки — не всегда страница
#   ошибки: `status/404/` бывает статьёй, на которую сайт ссылается.
# * `200.html` Nuxt и SvelteKit, оболочка gatsby-plugin-offline и
#   `_global-error.html` Next.js — служебные файлы, а не страницы.
# * `/* /index.html 200` в `_redirects` — запасной вход SPA, а не редирект.
# * Заглушка-редирект в sitemap называется вслух, а не только в JSON.
# * Заглушка Next.js не считается пустым JS-каркасом.
# * x-default на корень-редиректор по языкам — не находка.
# ============================================================================


SITE = "https://demo.example"
WORDS = " ".join("слово%d" % i for i in range(200))


def doc(title, links=(), head="", lang="ru", text=WORDS):
    nav = " ".join('<a href="%s">ссылка %s</a>' % (l, l) for l in links)
    return ('<!doctype html><html lang="%s"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width">'
            '<title>%s</title><meta name="description" content="Описание страницы %s '
            'для проверки, достаточно длинное, чтобы не быть коротким.">%s</head>'
            '<body><nav>%s</nav><main><h1>%s</h1><p>%s</p></main></body></html>'
            % (lang, title, title, head, nav, title, text))


def write_frameworks127(folder, rel, html):
    path = os.path.join(folder, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html)


def run_check(folder, *extra):
    out = os.path.join(os.path.dirname(folder), "r.json")
    with mock.patch.object(sys, "stdout", io.StringIO()) as printed:
        cli.main(["check", folder, "--site", SITE, "--out", out, *extra])
    with open(out, encoding="utf-8") as fh:
        return json.load(fh), printed.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.join(tempfile.mkdtemp(prefix="indexgap-127-"), "site")
        os.makedirs(self.dir)
        self.addCleanup(shutil.rmtree, os.path.dirname(self.dir), True)

    def urls(self):
        pages, _ = core.load_pages(self.dir, SITE)
        return {p.url for p in pages}


class ErrorPageNames(Base):
    def test_linked_status_pages_in_depth_are_pages(self):
        codes = ["200", "404", "500", "503"]
        write_frameworks127(self.dir, "index.html", doc("Главная", ["/status/%s/" % c for c in codes]))
        for c in codes:
            write_frameworks127(self.dir, "status/%s/index.html" % c, doc("Код %s" % c, ["/"]))
        write_frameworks127(self.dir, "404.html", doc("Не найдено", ["/"]))
        urls = self.urls()
        for c in codes:
            self.assertIn(SITE + "/status/%s/" % c, urls)
        self.assertNotIn(SITE + "/404.html", urls)
        self.assertEqual(len(urls), 5)

    def test_unlinked_error_page_of_a_sub_build_is_skipped(self):
        write_frameworks127(self.dir, "index.html", doc("Главная", ["/blog/"]))
        write_frameworks127(self.dir, "blog/index.html", doc("Блог", ["/"]))
        write_frameworks127(self.dir, "blog/404.html", doc("Не найдено", ["/"]))
        write_frameworks127(self.dir, "en/404.html", doc("Not found", ["/"]))
        self.assertEqual(self.urls(), {SITE + "/", SITE + "/blog/"})

    def test_framework_fallbacks_are_not_pages(self):
        write_frameworks127(self.dir, "index.html", doc("Главная", ["/a/"]))
        write_frameworks127(self.dir, "a/index.html", doc("Раздел", ["/"]))
        shell = ('<!DOCTYPE html><html><head><meta charset="utf-8"><title>App</title>'
                 '</head><body><div id="app"></div><script src="/e.js"></script></body></html>')
        write_frameworks127(self.dir, "200.html", shell)
        write_frameworks127(self.dir, "offline-plugin-app-shell-fallback/index.html", shell)
        write_frameworks127(self.dir, "_global-error.html",
              '<!DOCTYPE html><html><head><title>500: Internal Server Error.</title>'
              '</head><body><div>500</div></body></html>')
        self.assertEqual(self.urls(), {SITE + "/", SITE + "/a/"})
        out = os.path.join(os.path.dirname(self.dir), "sm")
        with mock.patch.object(sys, "stdout", io.StringIO()):
            cli.main(["sitemap", self.dir, "--site", SITE, "--out-dir", out])
        with open(os.path.join(out, "sitemap.xml"), encoding="utf-8") as fh:
            self.assertNotIn("200.html", fh.read())


class SpaFallback(Base):
    def build(self, redirects):
        write_frameworks127(self.dir, "index.html", doc("Главная", ["/about/"]))
        write_frameworks127(self.dir, "about.html", doc("О нас", ["/", "/about/"]))
        if redirects:
            write_frameworks127(self.dir, "_redirects", redirects)
        data, _ = run_check(self.dir)
        return [i for i in data["issues"] if i["code"] == "wrong-link-form"]

    def test_spa_fallback_keeps_wrong_link_form(self):
        self.assertTrue(self.build(""))
        self.assertTrue(self.build("/*    /index.html   200\n"))

    def test_a_real_redirect_still_covers_the_form(self):
        self.assertFalse(self.build("/about/  /about  301\n"))
        self.assertFalse(self.build("/*  /index.html  301\n"))


class StubsInSitemap(Base):
    def test_a_listed_redirect_stub_is_named(self):
        write_frameworks127(self.dir, "index.html", doc("Главная", ["/a/"]))
        write_frameworks127(self.dir, "a/index.html", doc("Раздел", ["/"]))
        write_frameworks127(self.dir, "old/index.html",
              '<!doctype html><title>Redirecting</title>'
              '<meta http-equiv="refresh" content="0;url=/a/">'
              '<meta name="robots" content="noindex"><body><a href="/a/">a</a></body>')
        write_frameworks127(self.dir, "sitemap.xml",
              '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
              + "".join("<url><loc>%s%s</loc></url>" % (SITE, u) for u in ("/", "/a/", "/old/"))
              + "</urlset>")
        data, printed = run_check(self.dir, "--sitemap", os.path.join(self.dir, "sitemap.xml"))
        self.assertTrue(any("заглушки-редиректы" in n and SITE + "/old/" in n
                            for n in data["notes"]))
        self.assertIn(SITE + "/old/", printed)

    def test_no_note_without_listed_stubs(self):
        write_frameworks127(self.dir, "index.html", doc("Главная", ["/a/"]))
        write_frameworks127(self.dir, "a/index.html", doc("Раздел", ["/"]))
        write_frameworks127(self.dir, "sitemap.xml",
              '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
              "<url><loc>%s/</loc></url></urlset>" % SITE)
        data, _ = run_check(self.dir, "--sitemap", os.path.join(self.dir, "sitemap.xml"))
        self.assertFalse(any("заглушки-редиректы" in n for n in data["notes"]))


class NextRedirectIsNotShell(Base):
    def test_stub_is_not_counted_as_js_shell(self):
        write_frameworks127(self.dir, "index.html", doc("Главная", ["/a", "/b"]))
        write_frameworks127(self.dir, "a.html", doc("А", ["/", "/b"]))
        write_frameworks127(self.dir, "b.html", doc("Б", ["/", "/a"]))
        write_frameworks127(self.dir, "old.html",
              '<!DOCTYPE html><html><head><meta charset="utf-8"/><title>Shop</title></head>'
              '<body><script>self.__next_f.push([1,"NEXT_REDIRECT;replace;/a;307;"])'
              '</script></body></html>')
        write_frameworks127(self.dir, "shell.html",
              '<!DOCTYPE html><html><head><meta charset="utf-8"/><title>Shop</title></head>'
              '<body><div id="root"></div><script src="/app.js"></script></body></html>')
        data, _ = run_check(self.dir)
        shells = [i["url"] for i in data["issues"] if i["code"] == "js-shell"]
        self.assertEqual(shells, [SITE + "/shell.html"])
        note = [n for n in data["notes"] if "JS-каркасов" in n]
        self.assertTrue(note and note[0].startswith("пустых JS-каркасов: 1 "))


class XDefaultRedirector(Base):
    def build(self, xdefault):
        write_frameworks127(self.dir, "index.html",
              '<!DOCTYPE html><html lang="en"><head><title>%s/en/</title>'
              '<link rel="canonical" href="%s/en/"><meta name="robots" content="noindex">'
              '<meta charset="utf-8"><meta http-equiv="refresh" content="0; url=%s/en/">'
              '</head></html>' % (SITE, SITE, SITE))
        write_frameworks127(self.dir, "closed/index.html",
              doc("Closed", ["/en/"], head='<meta name="robots" content="noindex">', lang="en"))
        for lang in ("en", "de"):
            alt = "".join('<link rel="alternate" hreflang="%s" href="%s/%s/">' % (l, SITE, l)
                          for l in ("en", "de"))
            alt += '<link rel="alternate" hreflang="x-default" href="%s%s">' % (SITE, xdefault)
            write_frameworks127(self.dir, "%s/index.html" % lang,
                  doc("Home " + lang, ["/en/", "/de/"], lang=lang,
                      head='<link rel="canonical" href="%s/%s/">' % (SITE, lang) + alt))
        data, _ = run_check(self.dir)
        return [i for i in data["issues"] if i["code"] == "hreflang-target-blocked"]

    def test_x_default_to_the_language_redirector_is_fine(self):
        self.assertEqual(self.build("/"), [])

    def test_x_default_to_a_closed_page_is_still_reported(self):
        self.assertTrue(self.build("/closed/"))


# ============================================================================
# test_129_g24.py
#
# 1.29 (g24): раскладка файлов и скорость на больших сайтах.
#
# * `index.html` и старый `index.htm` в одном каталоге: проверялась копия,
#   а не файл, который отдаёт хост.
# * `about.html` рядом с `about/index.html`: при ссылках только на `/about/`
#   проверяется `about/index.html`.
# * Битый симлинк и каталог с одним `index.xml` считались маршрутом и прятали
#   битую ссылку; каталог-симлинк и `venv/` в готовом сайте — наоборот, 404.
# * Каталог `c.html/`, NFD-имя файла, каталоги, различающиеся регистром.
# * match_rows, rows_without_page, misdirected, _column_scale — без квадрата.
# ============================================================================


FILL = " ".join(["Rent deposit and commute figures differ between districts, and the "
                 "guide explains how newcomers search for viewings and contracts."] * 3)


def html(title, links="", head=""):
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width">'
            f'<title>{title} guide page</title><meta name="description" '
            f'content="A guide about {title} with rent and deposit details for newcomers.">'
            f'{head}</head><body><main><h1>{title}</h1><p>{title}: {FILL}</p>{links}'
            f'</main></body></html>')


NOINDEX = '<meta name="robots" content="noindex">'


def a(*hrefs):
    return " ".join(f'<a href="{h}">{h}</a>' for h in hrefs)


class Site(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="indexgap-129-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.dir = os.path.join(self.tmp, "site")
        os.makedirs(self.dir)

    def write(self, rel, text):
        path = os.path.join(self.dir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def check(self):
        out = os.path.join(self.tmp, "r.json")
        with mock.patch.object(sys, "stdout", io.StringIO()), \
                mock.patch.object(sys, "stderr", io.StringIO()):
            cli.main(["check", self.dir, "--site", SITE, "--no-content", "--no-aeo",
                      "--out", out])
        with open(out, encoding="utf-8") as fh:
            return json.load(fh)

    def issues(self, data, code):
        return [i for i in data["issues"] if i["code"] == code]

    def urls(self, data, code):
        return sorted(i["url"] for i in self.issues(data, code))

    def broken(self, data):
        return " ".join(i["message"] for i in self.issues(data, "broken-link"))


class ServedTwin(Site):
    def test_index_html_wins_over_a_stale_index_htm(self):
        self.write("index.html", html("Home", a("/a/")))
        self.write("a/index.html", html("Alpha", a("/"), head=NOINDEX))
        self.write("a/index.htm", html("Alpha old", a("/", "/zz/")))
        self.write("zz/index.html", html("Zeta", a("/")))
        data = self.check()
        self.assertIn(SITE + "/a/", self.urls(data, "noindex"))
        self.assertIn(SITE + "/zz/", data["orphans"])

    def test_the_folder_page_is_checked_when_links_use_the_folder_form(self):
        self.write("index.html", html("Home", a("/about/")))
        self.write("about.html", html("About flat", a("/", "/x/", "/y/")))
        self.write("about/index.html", html("About", a("/"), head=NOINDEX))
        self.write("x/index.html", html("Xray", a("/")))
        self.write("y/index.html", html("Yankee", a("/")))
        data = self.check()
        self.assertIn(SITE + "/about/", self.urls(data, "noindex"))

    def test_the_flat_page_is_checked_when_links_use_the_file_form(self):
        self.write("index.html", html("Home", a("/about.html")))
        self.write("about.html", html("About flat", a("/"), head=NOINDEX))
        self.write("about/index.html", html("About", a("/", "/x/")))
        self.write("x/index.html", html("Xray", a("/")))
        data = self.check()
        self.assertIn(SITE + "/about.html", self.urls(data, "noindex"))


class Routes(Site):
    def test_dangling_symlinks_are_not_routes(self):
        self.write("index.html", html("Home", a("/guide/", "/pricing/", "/faq/")))
        self.write("guide/index.html", html("Guide", a("/")))
        try:
            os.symlink(os.path.join(self.tmp, "nowhere", "pricing"),
                       os.path.join(self.dir, "pricing"))
            os.symlink("missing-faq.html", os.path.join(self.dir, "faq.html"))
        except (OSError, NotImplementedError):
            self.skipTest("no symlinks here")
        message = self.broken(self.check())
        self.assertIn("/pricing", message)
        self.assertIn("/faq", message)

    def test_a_folder_with_only_a_feed_or_an_asset_is_not_a_route(self):
        self.write("index.html", html("Home", a("/guide/", "/pricing/", "/news/")))
        self.write("guide/index.html", html("Guide", a("/")))
        self.write("pricing/index.xml", "<rss></rss>")
        self.write("news/page.png", "png")
        message = self.broken(self.check())
        self.assertIn("/pricing", message)
        self.assertIn("/news", message)

    def test_route_files_still_make_a_route(self):
        routes, _ = checks.build_routes(self._layout())
        self.assertIn("/start", routes)
        self.assertIn("/app", routes)
        self.assertNotIn("/feed", routes)

    def _layout(self):
        self.write("start/page.js", "export default 1")
        self.write("app/index.html", html("App"))
        self.write("feed/index.json", "{}")
        return self.dir

    def test_a_symlinked_folder_is_not_a_404(self):
        self.write("index.html", html("Home", a("/rent/berlin/", "/latest/")))
        self.write("rent/berlin/index.html", html("Berlin", a("/")))
        try:
            os.symlink(os.path.join("rent", "berlin"), os.path.join(self.dir, "latest"),
                       target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("no symlinks here")
        self.assertNotIn("/latest", self.broken(self.check()))

    def test_a_service_folder_in_a_built_site_is_named_and_not_a_404(self):
        self.write("index.html", html("Home", a("/venv/", "/.guides/a/")))
        self.write("venv/index.html", html("Venv", a("/")))
        self.write(".guides/a/index.html", html("Hidden", a("/")))
        data = self.check()
        self.assertNotIn("/venv", self.broken(data))
        note = [n for n in data["notes"] if "venv/" in n]
        self.assertEqual(len(note), 1, data["notes"])
        self.assertIn(".guides/", note[0])

    def test_a_source_repo_says_nothing_about_node_modules(self):
        self.write("package.json", "{}")
        self.write("index.html", html("Home"))
        self.write("node_modules/pkg/index.html", html("Pkg"))
        self.assertFalse([n for n in self.check()["notes"] if "node_modules" in n])


class Names(Site):
    def test_a_folder_named_like_a_file(self):
        self.write("index.html", html("Home", a("/c.html")))
        self.write("c.html/index.html", html("Charlie", a("/")))
        data = self.check()
        self.assertNotIn("/c", self.broken(data))
        self.assertEqual(data["orphans"], [])

    def test_an_nfd_file_name_linked_in_nfc(self):
        name = unicodedata.normalize("NFD", "café.html")
        self.write("index.html", html("Home", a("/caf%C3%A9.html")))
        self.write(name, html("Cafe", a("/")))
        data = self.check()
        self.assertEqual(self.issues(data, "wrong-link-form"), [])

    def test_folders_that_differ_only_in_case_get_a_note(self):
        self.write("index.html", html("Home", a("/Guide/", "/guide/")))
        self.write("Guide/index.html", html("Guide upper", a("/")))
        self.write("guide/index.html", html("Guide lower", a("/")))
        if len(os.listdir(self.dir)) < 3:
            self.skipTest("case-insensitive file system")
        notes = [n for n in self.check()["notes"] if "регистром" in n]
        self.assertEqual(len(notes), 1)
        self.assertIn("Guide/index.html", notes[0])


def page(url, title, words=None, canonical=None):
    return SimpleNamespace(url=url, title=title, headings=[], meta={}, path="/x" + url,
                           words=words or [], canonical=canonical)


class Scale(unittest.TestCase):
    def brute(self, pages, rows, min_score=0.8):
        """Прежний перебор: для каждой страницы — все ключи."""
        out, ambiguous = {}, []
        keys = sorted(r["keyword"].lower() for r in rows)
        for p in pages:
            hay = content._stems(p.title.lower())
            scored = sorted(((len(content._stems(k) & hay) / len(content._stems(k)),
                              len(content._stems(k)), k) for k in keys if content._stems(k)),
                            key=lambda t: (-t[0], -t[1], t[2]))
            if scored and scored[0][0] >= min_score:
                if len(scored) > 1 and scored[1][:2] == scored[0][:2]:
                    ambiguous.append(p.url)
                else:
                    out[p.url] = scored[0][2]
        return out, sorted(ambiguous)

    def test_title_matching_agrees_with_the_full_scan(self):
        rows = [{"keyword": k} for k in (
            "renting in alpha", "renting in beta", "renting", "deposit beta",
            "renting alpha cheap", "gamma", "delta flats", "flats in delta")]
        pages = [page(f"/p{i}/", t) for i, t in enumerate((
            "Renting in Alpha today", "Beta deposit guide", "Renting tips",
            "Gamma", "Delta flats", "Nothing here", "Renting alpha cheap rooms"))]
        got = content.match_rows(pages, rows, "keyword", "/x")
        want, ambiguous = self.brute(pages, rows)
        self.assertEqual({u: r["keyword"].lower() for u, r in got["matched"].items()}, want)
        self.assertEqual(got["ambiguous"], ambiguous)
        self.assertIn("/p4/", ambiguous)

    def test_column_scale_is_cached_and_unchanged(self):
        self.assertEqual(content._column_scale("price_k"), 1000)
        self.assertEqual(content._column_scale("price_k"), 1000)
        self.assertEqual(content._column_scale("keyword"), 1)
        self.assertGreater(content._column_scale.cache_info().hits, 0)

    def test_text_overlap_is_jaccard_for_each_target(self):
        k = checks.CONFIG["shingle_size"]
        one = page("/a/", "A", words="w1 w2 w3 w4 w5 w6 w7 w8".split())
        hub = page("/", "H", words="w1 w2 w3 w4 w5 w6 x1 x2".split())
        other = page("/b/", "B", words="w1 w2 w3 w4 w5 w6 w7 w8".split())
        for target in (hub, other, hub):
            sa = checks._shingles(one.words, k)
            sb = checks._shingles(target.words, k)
            self.assertAlmostEqual(checks._text_overlap(one, target),
                                   len(sa & sb) / len(sa | sb))


# ============================================================================
# test_130_urlid.py
#
# 1.30 (urlid): два файла с одним ключом адреса.
#
# * `about.html` и `about/index.html`: пропущенный файл уносил свои ссылки,
#   и страница, на которую ссылался только он, становилась ложной сиротой.
# * `glossary/index/index.html` — настоящий каталог `index/` — сворачивался
#   в `/glossary/` и пропадал как «дубль адреса».
# ============================================================================


NOFOLLOW = '<meta name="robots" content="nofollow">'






class SiteUrlid130(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="indexgap-130-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.dir = os.path.join(self.tmp, "site")
        os.makedirs(self.dir)

    def write(self, rel, text):
        path = os.path.join(self.dir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def check(self, *extra):
        out = os.path.join(self.tmp, "r.json")
        with mock.patch.object(sys, "stdout", io.StringIO()), \
                mock.patch.object(sys, "stderr", io.StringIO()):
            cli.main(["check", self.dir, "--site", SITE, "--no-content", "--no-aeo",
                      "--out", out, *extra])
        with open(out, encoding="utf-8") as fh:
            return json.load(fh)

    def urls(self, data, code):
        return sorted(i["url"] for i in data["issues"] if i["code"] == code)

    def broken(self, data):
        return " ".join(i["message"] for i in data["issues"] if i["code"] == "broken-link")


class TwinLinks(SiteUrlid130):
    def test_links_of_the_skipped_twin_still_reach_their_pages(self):
        self.write("index.html", html("Home", a("/about/", "/about.html", "/x/")))
        self.write("about.html", html("About flat", a("/", "/x/", "/y/")))
        self.write("about/index.html", html("About", a("/", "/team/")))
        for name in ("team", "x", "y"):
            self.write(name + "/index.html", html(name.title(), a("/")))
        data = self.check()
        self.assertNotIn(SITE + "/team/", data["orphans"])
        self.assertEqual(self.urls(data, "orphan"), [])
        self.assertEqual(self.urls(data, "unreachable"), [])
        # Сайт ссылается только на `/about/`: `about.html` по ссылкам не
        # открыть, и его ссылки сироту не прячут.
        self.write("index.html", html("Home", a("/about/", "/x/")))
        self.assertIn(SITE + "/y/", self.check()["orphans"])

    def test_links_of_a_nofollow_twin_are_inbound_but_not_followed(self):
        self.write("index.html", html("Home", a("/about/", "/about.html", "/x/")))
        self.write("about.html", html("About flat", a("/", "/x/", "/y/")))
        self.write("about/index.html", html("About", a("/", "/team/"), head=NOFOLLOW))
        for name in ("team", "x", "y"):
            self.write(name + "/index.html", html(name.title(), a("/")))
        pages, _ = core.load_pages(self.dir, SITE)
        graph = checks.link_graph(pages, SITE + "/")
        self.assertNotIn(SITE + "/team/", graph["orphans"])
        self.assertIn(SITE + "/team/", graph["behind_nofollow"])

    def test_a_redirecting_twin_leads_to_its_target(self):
        self.write("index.html", html("Home", a("/about/", "/about.html", "/x/")))
        self.write("about.html", html("About flat", a("/", "/x/", "/y/")))
        self.write("about/index.html",
                   '<!doctype html><html><head><meta http-equiv="refresh" '
                   'content="0; url=/team/"><title>Moved</title></head><body></body></html>')
        for name in ("team", "x", "y"):
            self.write(name + "/index.html", html(name.title(), a("/")))
        pages, _ = core.load_pages(self.dir, SITE)
        graph = checks.link_graph(pages, SITE + "/")
        self.assertNotIn(SITE + "/team/", graph["orphans"])
        self.assertIn(SITE + "/team/", graph["depth"])


class IndexFolder(SiteUrlid130):
    def test_a_folder_named_index_is_its_own_page(self):
        self.write("index.html", html("Home", a("/glossary/")))
        self.write("glossary/index.html", html("Glossary", a("/", "/glossary/index/",
                                                             "/glossary/bond/")))
        self.write("glossary/bond/index.html", html("Bond", a("/glossary/")))
        self.write("glossary/index/index.html", html("Index term", a("/glossary/"),
                                                     head=NOINDEX))
        data = self.check()
        self.assertIn(SITE + "/glossary/index/", self.urls(data, "noindex"))
        self.assertNotIn(SITE + "/glossary/index/", data["orphans"])
        self.assertNotIn(SITE + "/glossary/", self.urls(data, "noindex"))

    def test_the_bare_form_still_means_the_parent(self):
        self.write("index.html", html("Home", a("/terms/", "/terms/index")))
        self.write("terms/index.html", html("Terms", a("/", "/terms/index/")))
        self.write("terms/index/index.html", html("Index term", a("/terms/")))
        pages, problems = core.load_pages(self.dir, SITE)
        self.assertEqual(sorted(p.url for p in pages),
                         [SITE + "/", SITE + "/terms/", SITE + "/terms/index/"])
        self.assertFalse([p for p in problems if "terms" in p])
        by_key = {p.key: p.url for p in pages}
        self.assertEqual(by_key[core.url_key(SITE + "/terms/index")], SITE + "/terms/")
        self.assertEqual(by_key[core.url_key(SITE + "/terms/index/")], SITE + "/terms/index/")
        self.assertEqual(by_key[core.url_key(SITE + "/terms/index/index.html")],
                         SITE + "/terms/index/")

    def test_without_a_parent_page_the_bare_form_reaches_the_folder(self):
        self.write("index.html", html("Home", a("/words/index")))
        self.write("words/index/index.html", html("Index word", a("/")))
        data = self.check()
        self.assertNotIn("/words/index", self.broken(data))
        self.assertNotIn(SITE + "/words/index/", data["orphans"])
        # Ключ страницы — её собственный: `/words/` в сборке нет.
        pages, _ = core.load_pages(self.dir, SITE)
        word = [p for p in pages if p.url == SITE + "/words/index/"][0]
        self.assertEqual(word.key, core.url_key(SITE + "/words/index"))
        self.assertNotEqual(word.key, core.url_key(SITE + "/words/"))

    def test_parallel_parsing_sees_the_folder(self):
        self.write("index.html", html("Home", a("/notes/")))
        self.write("notes/index.html", html("Notes", a("/", "/notes/index/")))
        self.write("notes/index/index.html", html("Index note", a("/notes/")))
        with mock.patch.object(core, "PARALLEL_FROM", 1):
            pages, _ = core.load_pages(self.dir, SITE, jobs=2)
        graph = checks.link_graph(pages, SITE + "/")
        self.assertIn(SITE + "/notes/index/", graph["inbound"])
        self.assertEqual(graph["inbound"][SITE + "/notes/index/"], [SITE + "/notes/"])


# ============================================================================
# test_130_forms.py
#
# 1.30 (forms): адрес в форме, которой хостинг не отдаёт.
#
# * #82: hreflang на `/de/a` или `/de/a/index.html` при `de/a/index.html` с
#   canonical `/de/a/` проходил как точный адрес версии.
# * #175: страница, на которую ведут только ссылки в форме, отдающей 404
#   (`/x.html`, `/x/index.markdown`), не называлась ни сиротой, ни недостижимой.
# * #257: `indexgap diff` называл смену формы адреса `/x/` → `/x.html` без
#   редиректа лишь info.
# ============================================================================


def html_forms130(title, links="", head="", lang="en"):
    return (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width">'
            f'<title>{title} guide page</title><meta name="description" '
            f'content="A guide about {title} with rent and deposit details for newcomers.">'
            f'{head}</head><body><main><h1>{title}</h1><p>{title}: {FILL}</p>{links}'
            f'</main></body></html>')




class SiteForms130(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="indexgap-130-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.dir = os.path.join(self.tmp, "site")
        os.makedirs(self.dir)

    def write(self, rel, text, root=None):
        path = os.path.join(root or self.dir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def check(self):
        out = os.path.join(self.tmp, "r.json")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            cli.main(["check", self.dir, "--site", SITE, "--no-content", "--no-aeo",
                      "--out", out])
        with open(out, encoding="utf-8") as fh:
            return json.load(fh)

    def issues(self, data, code):
        return [i for i in data["issues"] if i["code"] == code]


class HreflangForm(SiteForms130):
    """#82."""

    def build(self, form, extra=None):
        S = SITE
        for c in "abc":
            for lg in ("en", "de"):
                head = f'<link rel="canonical" href="{S}/{lg}/{c}/">' + "".join(
                    f'<link rel="alternate" hreflang="{x}" href="{S}{form.format(x=x, c=c)}">'
                    for x in ("en", "de"))
                links = a("/", f"/{'de' if lg == 'en' else 'en'}/{c}/")
                self.write(f"{lg}/{c}/index.html", html_forms130(f"{lg} {c} page", links, head, lg))
        self.write("index.html", html_forms130("Home", a(*(f"/{x}/{c}/" for x in ("en", "de")
                                                for c in "abc"))))
        for name, text in (extra or {}).items():
            self.write(name, text)
        return self.check()

    def bad(self, data):
        return [i for i in self.issues(data, "hreflang-bad-code") if "/a" in i["message"]
                or "/b" in i["message"] or "/c" in i["message"]]

    def test_no_slash_form_is_a_redirect(self):
        found = self.bad(self.build("/{x}/{c}"))
        self.assertEqual(len(found), 6)
        self.assertEqual({i["level"] for i in found}, {"warning"})
        self.assertTrue(any("/de/a (редирект на /de/a/)" in i["message"] for i in found))

    def test_index_html_form_is_a_copy(self):
        found = self.bad(self.build("/{x}/{c}/index.html"))
        self.assertEqual(len(found), 6)
        self.assertTrue(any("/en/b/index.html" in i["message"] for i in found))

    # Каждая проверка «молчит» начинается с находки: на старой версии пакета
    # она падает, а не проходит даром.
    def test_exact_form_stays_quiet(self):
        self.assertTrue(self.bad(self.build("/{x}/{c}")))
        self.assertEqual(self.bad(self.build("/{x}/{c}/")), [])

    def test_vercel_trailing_slash_keeps_it_quiet(self):
        self.assertTrue(self.bad(self.build("/{x}/{c}")))
        data = self.build("/{x}/{c}", {"vercel.json": '{"trailingSlash": false}'})
        self.assertEqual(self.bad(data), [])

    def test_redirect_rule_keeps_it_quiet(self):
        self.assertTrue(self.bad(self.build("/{x}/{c}")))
        data = self.build("/{x}/{c}", {"_redirects": "/en/* /en/:splat/ 301\n"
                                                     "/de/* /de/:splat/ 301\n"})
        self.assertEqual(self.bad(data), [])


class OrphanByForm(SiteForms130):
    """#175."""

    def test_page_linked_only_through_404_forms(self):
        self.write("index.html", html_forms130("Home", a("/a/", "/lonely.html", "/other/index.markdown")))
        self.write("a/index.html", html_forms130("Alpha", a("/")))
        self.write("lonely/index.html", html_forms130("Lonely", a("/", "/behind/")))
        self.write("other/index.html", html_forms130("Other", a("/")))
        self.write("behind/index.html", html_forms130("Behind", a("/")))
        data = self.check()
        orphans = {i["url"]: i["level"] for i in self.issues(data, "orphan")}
        self.assertEqual(orphans, {SITE + "/lonely/": "warning", SITE + "/other/": "warning"})
        self.assertIn(SITE + "/lonely/", data["orphans"])
        far = {i["url"]: i["level"] for i in self.issues(data, "unreachable")}
        self.assertEqual(far, {SITE + "/behind/": "warning"})
        self.assertFalse([i for i in data["issues"] if i["level"] == "critical"
                          and i["code"] in ("orphan", "unreachable")])

    def lonely(self, link):
        self.write("index.html", html_forms130("Home", a(link)))
        self.write("lonely/index.html", html_forms130("Lonely", a("/")))
        self.assertEqual([i["level"] for i in self.issues(self.check(), "orphan")],
                         ["warning"])

    def test_a_good_form_anywhere_keeps_the_page_linked(self):
        self.lonely("/lonely.html")
        self.write("index.html", html_forms130("Home", a("/lonely.html", "/lonely/")))
        self.assertEqual(self.issues(self.check(), "orphan"), [])

    def test_host_rewrites_keep_current_behaviour(self):
        self.lonely("/lonely.html")
        self.write("vercel.json", '{"cleanUrls": true}')
        self.assertEqual(self.issues(self.check(), "orphan"), [])

    def test_source_tree_keeps_current_behaviour(self):
        self.lonely("/lonely.md")
        self.write("_config.yml", "title: demo\n")
        self.assertEqual(self.issues(self.check(), "orphan"), [])


class DiffShape(unittest.TestCase):
    """#257."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-130d-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.old = os.path.join(self.dir, "old")
        self.new = os.path.join(self.dir, "new")
        cities = ["berlin", "bonn", "kiel", "essen", "mainz", "trier", "ulm", "jena"]
        links = a("/", *(f"/rent/{c}/" for c in cities))
        new_links = a("/", "/rent/berlin.html", "/rent/bonn.html",
                      *(f"/rent/{c}/" for c in cities[2:]))
        for root, ls in ((self.old, links), (self.new, new_links)):
            self.write(root, "index.html", html_forms130("Home", ls))
        for c in cities:
            self.write(self.old, f"rent/{c}/index.html", html_forms130(f"Rent {c}", links))
            name = f"rent/{c}.html" if c in ("berlin", "bonn") else f"rent/{c}/index.html"
            self.write(self.new, name, html_forms130(f"Rent {c}", new_links))

    def write(self, root, rel, text):
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def run_diff(self):
        out = os.path.join(self.dir, "d.html")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            cli.main(["diff", self.old, self.new, "--site", SITE, "--out", out, "--no-checks"])
        with open(os.path.join(self.dir, "d.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        return [i for i in data["items"] if i["code"] == "template-change"
                and "URL" in i["message"]]

    def test_old_shape_without_redirect_is_a_warning(self):
        found = self.run_diff()
        self.assertEqual([i["level"] for i in found], ["warning"])
        self.assertIn("404", found[0]["message"])
        self.assertIn("/rent/berlin/", found[0]["message"])

    def test_redirect_rule_keeps_it_info(self):
        self.assertEqual([i["level"] for i in self.run_diff()], ["warning"])
        self.write(self.new, "_redirects", "/rent/berlin/ /rent/berlin.html 301\n"
                                           "/rent/bonn/ /rent/bonn.html 301\n")
        self.assertEqual([i["level"] for i in self.run_diff()], ["info"])

    def test_clean_urls_keep_it_info(self):
        self.assertEqual([i["level"] for i in self.run_diff()], ["warning"])
        self.write(self.new, "vercel.json", '{"cleanUrls": true}')
        self.assertEqual([i["level"] for i in self.run_diff()], ["info"])


# ============================================================================
# test_132_stacks.py
#
# 1.32: на чём собран сайт и как его видят краулеры.
#
# * `stacks.detect` узнаёт стек по package.json и конфигам проекта, а без них —
#   по следам в HTML (meta generator, `__NEXT_DATA__`, `/_nuxt/`, tildacdn).
# * Файлы проекта сильнее HTML; HTML уточняет роутер Next.js.
# * Рендеринг считается тем же `is_shell`, что выдаёт `js-shell`.
# * `check` печатает строку стека и кладёт `stack` в JSON; у `js-shell` рядом
#   с общим советом — совет под стек, в консоли, в заметках и в нарядах.
# * `doctor` печатает таблицу «кто что увидит», когда текст рисует JavaScript,
#   и раздел о стеке в HTML-отчёте.
#
# Проекты собираются в каталогах тестов: настоящих сайтов здесь нет.
# ============================================================================


SITE_STACKS132 = "https://lumenly.example"


def page_stacks132(title, body="", head="", text=WORDS):
    return ('<!doctype html><html lang="ru"><head><meta charset="utf-8">'
            '<title>%s — Lumenly, длинный заголовок</title>%s</head><body>'
            '<main><h1>%s</h1><p>%s</p></main>%s</body></html>'
            % (title, head, title, text, body))


def shell(mount='<div id="root"></div>', script='<script type="module" src="/assets/i.js"></script>'):
    return ('<!doctype html><html><head><meta charset="utf-8"><title>Lumenly</title></head>'
            '<body>%s%s</body></html>' % (mount, script))


class BaseStacks132(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="indexgap-132-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        # Корень репозитория: подъём за файлами проекта дальше не идёт, и
        # случайный package.json выше временного каталога тест не сломает.
        self.project = os.path.join(self.tmp, "lumenly")
        os.makedirs(os.path.join(self.project, ".git"))

    def package(self, deps=None, dev=None):
        data = {"name": "lumenly", "dependencies": deps or {}, "devDependencies": dev or {}}
        write(self.project, "package.json", json.dumps(data))

    def detect(self, root):
        pages, _ = core.load_pages(root, SITE_STACKS132)
        return stacks.detect(root, pages)

    def check(self, root, *extra):
        out = os.path.join(self.tmp, "r.html")
        with mock.patch.object(sys, "stdout", io.StringIO()) as printed:
            cli.main(["check", root, "--site", SITE_STACKS132, "--out", out, *extra])
        with open(os.path.join(self.tmp, "r.json"), encoding="utf-8") as fh:
            return json.load(fh), printed.getvalue()

    def doctor(self, root):
        write(self.tmp, "sitemap.xml",
              '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/'
              'sitemap/0.9"><url><loc>%s/</loc></url></urlset>' % SITE_STACKS132)
        out = os.path.join(self.tmp, "d.html")
        with mock.patch.object(sys, "stdout", io.StringIO()) as printed:
            cli.main(["doctor", root, "--site", SITE_STACKS132, "--out", out,
                      "--sitemap", os.path.join(self.tmp, "sitemap.xml")])
        with open(out, encoding="utf-8") as fh:
            html = fh.read()
        with open(os.path.join(self.tmp, "d.json"), encoding="utf-8") as fh:
            return json.load(fh), printed.getvalue(), html


class NextAppRouterExport(BaseStacks132):
    def setUp(self):
        super().setUp()
        self.package({"next": "^15.2.3", "react": "19.0.0"})
        write(self.project, "next.config.mjs", "export default { output: 'export' };")
        os.makedirs(os.path.join(self.project, "app"))
        self.out = os.path.join(self.project, "out")
        for name in ("index", "pricing", "about"):
            write(self.out, name + ".html", page_stacks132(
                name, head='<script src="/_next/static/chunks/main.js"></script>',
                body='<script>self.__next_f.push([1,"x"])</script>'))

    def test_detected_as_static_app_router(self):
        found = self.detect(self.out)
        self.assertEqual(found["name"], "nextjs")
        self.assertEqual(found["title"], "Next.js")
        self.assertEqual(found["version"], "15.2")
        self.assertEqual(found["variant"], "app-router")
        self.assertEqual(found["rendering"], "static")
        self.assertEqual(found["html_text_share"], 1.0)
        self.assertIn("package.json: next ^15.2.3", found["evidence"])
        self.assertTrue(any("export" in e for e in found["evidence"]))

    def test_check_prints_the_stack_line_and_writes_json(self):
        data, text = self.check(self.out)
        self.assertIn("Стек: Next.js 15.2 (App Router), страницы собраны статически; "
                      "текст в исходном HTML — у 3 из 3 страниц.", text)
        # Строка стека — рядом с описанием проекта, до находок.
        self.assertLess(text.index("Проект —"), text.index("Стек:"))
        self.assertLess(text.index("Стек:"), text.index("Критично:"))
        self.assertEqual(data["stack"]["name"], "nextjs")
        self.assertEqual(data["stack"]["rendering"], "static")
        self.assertEqual(data["schema"], 2)

    def test_static_site_has_no_bot_table_in_doctor_console(self):
        data, text, html = self.doctor(self.out)
        self.assertIn("Стек: Next.js 15.2 (App Router)", text)
        self.assertNotIn("Кто что увидит", text)
        self.assertEqual(data["stack"]["name"], "nextjs")
        # В HTML раздел есть всегда: таблица короткая, а вопрос задают.
        self.assertIn("Стек и как его видят боты", html)


class NextAppRouterShells(BaseStacks132):
    def setUp(self):
        super().setUp()
        self.package({"next": "15.1.0"})
        self.root = os.path.join(self.project, ".next", "server", "app")
        for name in ("index", "catalog", "item"):
            write(self.root, name + ".html", shell(
                '<div id="__next"></div>',
                '<script src="/_next/static/chunks/app.js"></script>'
                '<script>self.__next_f.push([1,""])</script>'))

    def test_client_rendering_and_stack_fix_in_check(self):
        data, text = self.check(self.root)
        self.assertEqual(data["stack"]["rendering"], "client")
        self.assertEqual(data["stack"]["variant"], "app-router")
        self.assertTrue(any(i["code"] == "js-shell" for i in data["issues"]))
        # Совет под стек — и в консоли у js-shell, и в заметках (HTML, JSON).
        block = text[text.index("js-shell"):]
        self.assertIn("Для Next.js 15.1 (App Router):", block)
        self.assertIn("generateStaticParams", block)
        self.assertTrue(any("generateStaticParams" in n for n in data["notes"]))

    def test_brief_carries_the_stack_fix(self):
        out_dir = os.path.join(self.tmp, "briefs")
        with mock.patch.object(sys, "stdout", io.StringIO()):
            cli.main(["brief", self.root, "--site", SITE_STACKS132, "--write", "--out-dir", out_dir])
        bodies = ""
        for folder, _dirs, files in os.walk(out_dir):
            for name in files:
                with open(os.path.join(folder, name), encoding="utf-8") as fh:
                    bodies += fh.read()
        self.assertIn("js-shell", bodies)
        self.assertIn("Для Next.js 15.1 (App Router):", bodies)


class NextPagesRouter(BaseStacks132):
    def test_pages_router_rendered_by_the_server(self):
        self.package({"next": "~14.2.5"})
        os.makedirs(os.path.join(self.project, "pages"))
        root = os.path.join(self.project, "prerendered")
        for name in ("index", "a", "b"):
            write(root, name + ".html", page_stacks132(
                name, body='<script id="__NEXT_DATA__" type="application/json">{}</script>'
                           '<script src="/_next/static/chunks/pages/_app.js"></script>'))
        found = self.detect(root)
        self.assertEqual(found["name"], "nextjs")
        self.assertEqual(found["version"], "14.2")
        self.assertEqual(found["variant"], "pages-router")
        self.assertEqual(found["rendering"], "server")
        self.assertIn("getStaticProps", stacks.fix(found))
        self.assertNotIn("generateStaticParams", stacks.fix(found))


class NuxtSsrOff(BaseStacks132):
    def setUp(self):
        super().setUp()
        self.package({"nuxt": "^3.12.4", "vue": "^3.4.0"})
        write(self.project, "nuxt.config.ts", "export default defineNuxtConfig({ ssr: false })")
        self.root = os.path.join(self.project, ".output", "public")
        for name in ("index", "guide", "faq"):
            write(self.root, name + ".html", shell(
                '<div id="__nuxt"></div>', '<script type="module" src="/_nuxt/entry.js"></script>'))

    def test_detected_as_client_spa(self):
        found = self.detect(self.root)
        self.assertEqual(found["name"], "nuxt")
        self.assertEqual(found["version"], "3.12")
        self.assertEqual(found["variant"], "spa")
        self.assertEqual(found["rendering"], "client")
        self.assertEqual(found["html_with_text"], 0)
        self.assertIn("nuxt.config: ssr: false", found["evidence"])

    def test_doctor_prints_who_sees_what(self):
        data, text, html = self.doctor(self.root)
        self.assertIn("Стек: Nuxt 3.12 (SPA), страницы рисует JavaScript в браузере", text)
        self.assertIn("Кто что увидит:", text)
        self.assertIn("Googlebot", text)
        self.assertIn("GPTBot, OAI-SearchBot, ChatGPT-User, ClaudeBot, Claude-SearchBot, "
                      "Claude-User, PerplexityBot, Perplexity-User, CCBot", text)
        self.assertIn("текст есть у 0 из 3 страниц", text)
        self.assertIn("--probe-bots", text)
        self.assertIn("nitro.prerender", text)
        self.assertIn("Стек и как его видят боты", html)
        self.assertIn("nitro.prerender", html)
        self.assertEqual(data["stack"]["rendering"], "client")


class ViteReactSpa(BaseStacks132):
    def test_vite_react_shells(self):
        self.package({"react": "^18.3.1", "react-dom": "^18.3.1"}, {"vite": "^5.4.0"})
        root = os.path.join(self.project, "dist")
        write(root, "index.html", shell())
        write(root, "about/index.html", shell())
        data, text = self.check(root)
        self.assertEqual(data["stack"]["name"], "vite-react")
        self.assertEqual(data["stack"]["rendering"], "client")
        self.assertIn("Стек: Vite + React 18.3 (SPA), страницы рисует JavaScript в браузере", text)
        self.assertIn("одностраничное приложение", text[text.index("Чинить в этом порядке"):])


class AstroStatic(BaseStacks132):
    def test_astro_build_is_static(self):
        self.package({"astro": "^4.15.0"})
        write(self.project, "astro.config.mjs", "export default defineConfig({})")
        root = os.path.join(self.project, "dist")
        for name in ("index", "blog"):
            write(root, name + ".html", page_stacks132(name, body='<div data-astro-cid-abc="">x</div>'))
        found = self.detect(root)
        self.assertEqual(found["name"], "astro")
        self.assertEqual(found["version"], "4.15")
        self.assertEqual(found["rendering"], "static")
        self.assertIn("astro.config.mjs", found["evidence"])
        self.assertIn("client:only", stacks.fix(found))


class HtmlOnly(BaseStacks132):
    """Исходников нет — только сборка или скачанный сайт."""

    def test_hugo_by_generator_meta(self):
        for name in ("index", "posts/one/index", "posts/two/index"):
            write(self.project, name + ".html",
                  page_stacks132(name, head='<meta name="generator" content="Hugo 0.128.0">'))
        found = self.detect(self.project)
        self.assertEqual(found["name"], "hugo")
        self.assertEqual(found["version"], "0.128")
        self.assertEqual(found["rendering"], "static")
        self.assertIn("meta generator: Hugo 0.128.0", found["evidence"])
        data, text = self.check(self.project)
        self.assertIn("Стек: Hugo 0.128, страницы собраны статически", text)

    def test_wordpress_html(self):
        for name in ("index", "contacts/index"):
            write(self.project, name + ".html", page_stacks132(
                name, head='<meta name="generator" content="WordPress 6.5.2">'
                           '<link rel="stylesheet" href="/wp-content/themes/lumen/style.css">'))
        found = self.detect(self.project)
        self.assertEqual(found["name"], "wordpress")
        self.assertEqual(found["title"], "WordPress")
        self.assertEqual(found["version"], "6.5")
        self.assertEqual(found["rendering"], "server")
        self.assertIn("CMS", stacks.fix(found))

    def test_tilda_html(self):
        for name in ("index", "promo"):
            write(self.project, name + ".html", page_stacks132(
                name, head='<link rel="stylesheet" href="https://static.tildacdn.com/css/'
                           'tilda-grid-3.0.min.css">'))
        found = self.detect(self.project)
        self.assertEqual(found["name"], "tilda")
        self.assertEqual(found["title"], "Tilda")
        self.assertTrue(any("tildacdn" in e for e in found["evidence"]))

    def test_unknown_is_empty_and_silent(self):
        for name in ("index", "a"):
            write(self.project, name + ".html", page_stacks132(name))
        self.assertEqual(self.detect(self.project), {})
        data, text = self.check(self.project)
        self.assertNotIn("Стек:", text)
        self.assertEqual(data["stack"], {})

    def test_one_stray_marker_is_not_a_stack(self):
        """Картинка с чужого WordPress на одной странице из десяти — не стек."""
        for i in range(10):
            extra = '<img src="https://blog.lumenly.example/wp-content/x.png">' if i == 0 else ""
            write(self.project, "p%d.html" % i, page_stacks132("p%d" % i, body=extra))
        self.assertEqual(self.detect(self.project), {})


class ProjectBeatsHtml(BaseStacks132):
    def test_disagreement_keeps_project_files_and_notes_the_hint(self):
        self.package({"astro": "4.0.0"})
        root = os.path.join(self.project, "dist")
        for name in ("index", "a"):
            write(root, name + ".html",
                  page_stacks132(name, head='<meta name="generator" content="Hugo 0.120.0">'))
        found = self.detect(root)
        self.assertEqual(found["name"], "astro")
        self.assertIn("html hint: Hugo", found["evidence"])


class Sampling(BaseStacks132):
    def test_html_signals_read_at_most_the_sample(self):
        """Стек один на сайт: тысячи файлов ради метки не читаются."""
        for i in range(450):
            write(self.project, "p%d.html" % i,
                  page_stacks132("p%d" % i, head='<meta name="generator" content="Hugo 0.128.0">'))
        pages, _ = core.load_pages(self.project, SITE_STACKS132)
        opened = []
        real = stacks._read

        def counting(path, limit=200_000):
            if path.endswith(".html"):
                opened.append(path)
            return real(path, limit)

        with mock.patch.object(stacks, "_read", counting):
            found = stacks.detect(self.project, pages)
        self.assertEqual(found["name"], "hugo")
        self.assertEqual(found["html_pages"], 450)
        self.assertLessEqual(len(opened), stacks.SAMPLE)


class English(BaseStacks132):
    def tearDown(self):
        i18n.set_lang("ru")

    def test_english_line_and_fix_have_no_cyrillic(self):
        i18n.set_lang("en")
        stack = {"name": "nuxt", "title": "Nuxt", "version": "3.12", "variant": "spa",
                 "rendering": "client", "html_pages": 3, "html_with_text": 0,
                 "html_text_share": 0.0}
        cyrillic = re.compile(r"[А-Яа-яЁё]")
        line = stacks.describe(stack)
        self.assertEqual(line, "Stack: Nuxt 3.12 (SPA), pages are drawn by JavaScript in the "
                               "browser; text in the source HTML on 0 of 3 pages.")
        for text in [stacks.fix_line(stack), stacks.bots_caveat()] + [
                cell for row in stacks.bots_view(stack) for cell in row]:
            self.assertFalse(cyrillic.search(text), text)


if __name__ == "__main__":
    unittest.main()
