# -*- coding: utf-8 -*-
"""
Разбор HTML: дерево как у браузера, что считается страницей, параллельный разбор.

Собрано из:
- test_129_g23.py — 1.29: разбор HTML так, как его видит браузер, и адреса сборок генераторов.
- test_review_parser.py — Разбор HTML: находки ревью десяти агентов перед публичным запуском.
- test_parallel.py — Параллельный разбор даёт то же, что однопроцессный — на любой системе.
"""

import json
import os
import pickle
import shutil
import tempfile
import unittest
from unittest import mock

import language  # noqa: F401  — закрепляет русский язык вывода

from indexgap import checks, content, core, install, aeo


# ============================================================================
# test_129_g23.py
#
# 1.29: разбор HTML так, как его видит браузер, и адреса сборок генераторов.
#
# Мета-переадресация в `srcdoc`, canonical после тега, закрывшего <head>,
# `<script … />`, декларативный теневой корень, <svg> в <head>, `<![CDATA[`
# вне SVG, JSON-LD в <template>, <pre> в комментарии. И адреса: `_index.md`
# Hugo, `_posts` и служебные каталоги Jekyll, `permalink`/`url`/`slug`,
# маршруты `.next/server`, `[slug].html`, коды ответа в разделе.
# ============================================================================


SITE = "https://demo.example"
FILLER = " ".join(f"word{i} sentence about renting flats here." for i in range(120))


class Tree:
    def __init__(self, case, prefix="indexgap-129-"):
        self.root = tempfile.mkdtemp(prefix=prefix)
        case.addCleanup(shutil.rmtree, self.root, True)

    def write(self, rel, text):
        path = os.path.join(self.root, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path


def html(head="", body="", title="Renting flats in the demo city"):
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<title>{title}</title>{head}</head><body>{body}</body></html>')


MAIN = f"<main><h1>Renting flats</h1><p>{FILLER}</p><a href=\"/other/\">Other</a></main>"


class Parsing(unittest.TestCase):
    def load(self, text, rel="page/index.html"):
        tree = Tree(self)
        path = tree.write(rel, text)
        return core.load_page(path, tree.root, SITE)

    def test_meta_refresh_inside_srcdoc_is_not_a_redirect(self):
        frame = ("<iframe title=\"preview\" srcdoc=\"<meta http-equiv='refresh' "
                 "content='0;url=/about/'><p>demo</p>\"></iframe>")
        for pad in ("", FILLER * 3):
            page = self.load(html(body=MAIN + frame + pad))
            self.assertEqual(checks.redirect_target(page), "")
        live = self.load(html(head='<meta http-equiv="refresh" content="0;url=/about/">'))
        self.assertEqual(checks.redirect_target(live), SITE + "/about/")

    def test_canonical_after_head_end_is_ignored_and_named(self):
        page = self.load(html(head='<img src="/p.gif" alt="">'
                                   f'<link rel="canonical" href="{SITE}/other/">', body=MAIN))
        self.assertEqual(page.canonical, "")
        self.assertTrue(any("canonical" in n and "<body>" in n for n in page.notes))
        page = self.load(html(head=f'<link rel="canonical" href="{SITE}/other/">', body=MAIN))
        self.assertEqual(page.canonical, SITE + "/other/")
        self.assertEqual(page.notes, [])

    def test_self_closed_raw_text_elements_swallow_the_page(self):
        for head, body in (('<script src="/app.js" />', MAIN),
                           ("", '<iframe src="https://demo.example/map" />' + MAIN)):
            page = self.load(html(head=head, body=body))
            self.assertEqual(page.text.strip(), "", head + body)
            self.assertEqual(page.links, [])
        # Закрывающий тег дальше по странице возвращает разметку.
        page = self.load(html(head='<script src="/app.js" /><script>x()</script>', body=MAIN))
        self.assertIn("word5", page.text)
        page = self.load(html(head='<script src="/app.js"></script>', body=MAIN))
        self.assertIn("word5", page.text)
        # Внутри SVG слеш закрывает элемент, как и положено.
        page = self.load(html(body='<svg><script href="/x.js"/></svg>' + MAIN))
        self.assertIn("word5", page.text)

    def test_declarative_shadow_root_is_content(self):
        page = self.load(html(body='<city-guide><template shadowrootmode="open">'
                                   + MAIN + "</template></city-guide>"))
        self.assertIn("word5", page.text)
        self.assertIn((1, "Renting flats"), page.headings)
        self.assertTrue(any(link.endswith("/other/") for link in page.links))
        page = self.load(html(body='<template id="t">' + MAIN + "</template><p>Short.</p>"))
        self.assertNotIn("word5", page.text)
        self.assertEqual(page.headings, [])

    def test_svg_in_head_ends_head(self):
        head = ('<svg style="display:none"><symbol id="i"><path d="M0"/></symbol></svg>'
                f'<link rel="alternate" hreflang="de" href="{SITE}/de/">')
        page = self.load(html(head=head, body=MAIN))
        self.assertEqual(page.alternates_in_body, 1)
        page = self.load(html(head=f'<link rel="alternate" hreflang="de" href="{SITE}/de/">',
                              body=MAIN))
        self.assertEqual(page.alternates_in_body, 0)

    def test_cdata_outside_svg_does_not_hide_robots(self):
        page = self.load(html(head='<![CDATA[ build 42 > <meta name="robots" '
                                   'content="noindex"> ]]>', body=MAIN))
        self.assertIn("noindex", page.robots)

    def test_jsonld_in_inert_blocks_is_not_read(self):
        ld = ('<script type="application/ld+json">{"@context":"https://schema.org",'
              '"@type":"Place","name":"{{city}}"}</script>')
        for wrap in ('<template id="card">{}</template>', "<noscript>{}</noscript>"):
            page = self.load(html(body=MAIN + wrap.format(ld)))
            self.assertEqual(page.jsonld, [], wrap)
            self.assertIn("word5", page.text)
        page = self.load(html(head=ld, body=MAIN))
        self.assertEqual(len(page.jsonld), 1)

    def test_code_only_in_comment_or_script_is_not_a_docs_page(self):
        for extra in ('<!-- old layout: <pre class="debug"></pre> -->',
                      "<script>e.innerHTML='<code>'+e.textContent+'</code>'</script>"):
            for pad in ("", FILLER * 3):
                page = self.load(html(body=MAIN + extra + pad))
                self.assertFalse(content._docs_page(page), extra)
        page = self.load(html(body=MAIN + "<pre>ls -la</pre>" + FILLER * 3))
        self.assertTrue(content._docs_page(page))


class SourceUrls(unittest.TestCase):
    def urls(self, root, site=SITE):
        pages, _ = core.load_pages(root, site)
        return {os.path.relpath(p.path, root).replace(os.sep, "/"): p.url for p in pages}

    def test_hugo_index_is_the_section_page(self):
        tree = Tree(self)
        tree.write("_index.md", "---\ntitle: Home of the demo\n---\n# Home\n\n[Posts](/posts/)\n")
        tree.write("posts/_index.md", "---\ntitle: Posts\n---\n# Posts\n\n[A](/posts/a/)\n")
        tree.write("posts/a.md", "---\ntitle: A post\n---\n# A\n\nText.\n")
        urls = self.urls(tree.root)
        self.assertEqual(urls["_index.md"], SITE + "/")
        self.assertEqual(urls["posts/_index.md"], SITE + "/posts/")
        self.assertEqual(urls["posts/a.md"], SITE + "/posts/a/")

    def test_front_matter_url_slug_and_permalink(self):
        tree = Tree(self)
        tree.write("index.md", "---\ntitle: Home\n---\n# Home\n")
        tree.write("posts/special.md", "---\ntitle: Special\nurl: /special/\n---\n# S\n")
        tree.write("posts/gamma.md", "---\ntitle: Gamma\nslug: gamma-renamed\n---\n# G\n")
        tree.write("posts/link.md", "---\ntitle: Link\nurl: https://other.example/x\n---\n# L\n")
        tree.write("about.md", "---\ntitle: About\npermalink: /company/\n---\n# A\n")
        urls = self.urls(tree.root)
        self.assertEqual(urls["posts/special.md"], SITE + "/special/")
        self.assertEqual(urls["posts/gamma.md"], SITE + "/posts/gamma-renamed/")
        self.assertEqual(urls["posts/link.md"], SITE + "/posts/link/")
        self.assertEqual(urls["about.md"], SITE + "/company/")
        self.assertEqual(urls["index.md"], SITE + "/")

    def test_jekyll_private_dirs_and_posts(self):
        tree = Tree(self)
        tree.write("_config.yml", "title: x\n")
        tree.write("index.md", "---\ntitle: Home\n---\n# Home\n")
        tree.write("_layouts/default.html",
                   "<!DOCTYPE html><html><head><title>{{ page.title }}</title></head>"
                   "<body>{{ content }}</body></html>")
        tree.write("_drafts/secret.md", "---\ntitle: Draft\n---\n# Draft\n")
        tree.write("_posts/2024-01-05-hello.md", "---\ntitle: Hello\n---\n# Hello\n")
        tree.write("_posts/2024-02-01-cats.md",
                   "---\ntitle: Cats\ncategories:\n  - Pets\n  - news\n---\n# Cats\n")
        tree.write("_posts/2024-03-01-slugged.md",
                   "---\ntitle: S\nslug: renamed\n---\n# S\n")
        tree.write("_posts/2024-04-01-fixed.md",
                   "---\ntitle: F\npermalink: /fixed/\n---\n# F\n")
        urls = self.urls(tree.root)
        self.assertEqual(sorted(urls), ["_posts/2024-01-05-hello.md", "_posts/2024-02-01-cats.md",
                                        "_posts/2024-03-01-slugged.md",
                                        "_posts/2024-04-01-fixed.md", "index.md"])
        self.assertEqual(urls["_posts/2024-01-05-hello.md"], SITE + "/2024/01/05/hello.html")
        self.assertEqual(urls["_posts/2024-02-01-cats.md"],
                         SITE + "/pets/news/2024/02/01/cats.html")
        self.assertEqual(urls["_posts/2024-03-01-slugged.md"], SITE + "/2024/03/01/renamed.html")
        self.assertEqual(urls["_posts/2024-04-01-fixed.md"], SITE + "/fixed/")
        tree.write("_config.yml", "title: x\npermalink: pretty\ncollections:\n  recipes:\n"
                                  "    output: true\n")
        tree.write("_recipes/soup.md", "---\ntitle: Soup\n---\n# Soup\n")
        urls = self.urls(tree.root)
        self.assertEqual(urls["_posts/2024-01-05-hello.md"], SITE + "/2024/01/05/hello/")
        self.assertIn("_recipes/soup.md", urls)

    def test_readme_is_home_without_config(self):
        tree = Tree(self)
        tree.write("README.md", "# Docs\n\nRead the [guide](guide/install.md).\n")
        tree.write("guide/install.md", "# Install\n\nBack [home](../README.md).\n")
        self.assertEqual(self.urls(tree.root)["README.md"], SITE + "/")
        tree.write("package.json", "{}")
        self.assertNotEqual(self.urls(tree.root)["README.md"], SITE + "/")


class Builds(unittest.TestCase):
    def urls(self, root):
        pages, _ = core.load_pages(root, SITE)
        return {os.path.relpath(p.path, root).replace(os.sep, "/"): p.url for p in pages}

    def test_next_server_unlinked_pages_are_routes(self):
        tree = Tree(self)
        app = os.path.join(tree.root, ".next", "server", "app")
        for rel, body in (("index.html", '<a href="/about">About</a>' + MAIN),
                          ("about.html", MAIN), ("pricing.html", MAIN),
                          ("legal/terms.html", MAIN)):
            tree.write(".next/server/app/" + rel, html(body=body))
        urls = self.urls(app)
        self.assertEqual(urls["pricing.html"], SITE + "/pricing")
        self.assertEqual(urls["legal/terms.html"], SITE + "/legal/terms")
        self.assertEqual(urls["about.html"], SITE + "/about")

    def test_flat_static_unlinked_page_keeps_file_form(self):
        tree = Tree(self)
        tree.write("index.html", html(body=MAIN))
        tree.write("pricing.html", html(body=MAIN))
        self.assertEqual(self.urls(tree.root)["pricing.html"], SITE + "/pricing.html")

    def test_dynamic_route_shell_is_not_a_page(self):
        tree = Tree(self)
        tree.write("index.html", html(body=MAIN))
        tree.write("blog/[slug].html", html(body='<div id="__next"></div>'))
        tree.write("docs/[...path].html", html(body='<div id="__next"></div>'))
        self.assertEqual(sorted(self.urls(tree.root)), ["index.html"])

    def test_next_default_locale_has_no_prefix(self):
        tree = Tree(self)
        tree.write(".next/routes-manifest.json",
                   json.dumps({"i18n": {"locales": ["en", "fr"], "defaultLocale": "en"}}))
        for rel in ("en.html", "en/about.html", "fr.html", "fr/about.html"):
            tree.write(".next/server/pages/" + rel, html(body=MAIN))
        urls = self.urls(os.path.join(tree.root, ".next", "server", "pages"))
        self.assertEqual(urls["en.html"], SITE + "/")
        self.assertEqual(urls["en/about.html"], SITE + "/about")
        self.assertEqual(urls["fr.html"], SITE + "/fr")
        self.assertEqual(urls["fr/about.html"], SITE + "/fr/about")

    def test_status_pages_in_short_section_follow_links(self):
        tree = Tree(self)
        tree.write("index.html", html(body='<a href="/api/404/">404</a>' + MAIN))
        tree.write("api/404/index.html", html(body=MAIN))
        tree.write("api/500/index.html", html(body=MAIN))
        tree.write("404.html", html(body=MAIN))
        tree.write("en/404.html", html(body=MAIN))
        self.assertEqual(sorted(self.urls(tree.root)), ["api/404/index.html", "index.html"])

    def test_git_alone_does_not_hide_canonical_form(self):
        tree = Tree(self)
        os.makedirs(os.path.join(tree.root, ".git"))
        self.assertEqual(core._host_serves_any_form(tree.root)[0], False)
        tree.write("package.json", "{}")
        self.assertEqual(core._host_serves_any_form(tree.root)[0], True)

    def test_detects_nuxt_vitepress_and_astro_server_builds(self):
        for build, sources in ((".output/public", None), ("docs/.vitepress/dist", "docs"),
                               ("dist/client", None)):
            tree = Tree(self)
            if sources:
                for name in ("index.md", "a.md", "b.md"):
                    tree.write(f"{sources}/{name}", "# Page\n")
            for name in ("index.html", "a/index.html", "b/index.html"):
                tree.write(f"{build}/{name}", html(body=MAIN))
            if build == "dist/client":
                tree.write("dist/server/entry.mjs", "export {}")
            self.assertEqual(install.detect_content_dir(tree.root),
                             os.path.join(".", *build.split("/")))


# ============================================================================
# test_review_parser.py
#
# Разбор HTML: находки ревью десяти агентов перед публичным запуском.
#
# Счётчик вложенности считал открывающие теги и закрывающие, не глядя на то,
# какие из них пары. HTML так не устроен: `<img>`, `<br>` и `<hr>` не закрываются
# вовсе, `<p>` и `<li>` закрывать не обязательно, а самозакрывающийся `<path/>`
# внутри пропускаемого `<svg>` закрывал то, что не открывал. Каждый такой тег
# сдвигал глубину на единицу, и основной блок кончался не там, где кончался.
#
# Цена была не в одной проверке. Подвал попадал в текст страницы и в её хэш —
# смена года в подвале меняла `lastmod` всего сайта. Логотип в шапке оставлял
# страницу без абзацев. Иконка посреди текста обрезала его до первых слов.
# ============================================================================


SITE_REVIEWPARSER = "https://example.com"
BODY = "Смена экскаватора стоит 18000 рублей за восемь часов работы на объекте."
FOOTER = "<footer><p>Подвал сайта, год и реквизиты компании.</p></footer>"


class Fixture(unittest.TestCase):
    def page(self, html, name="index.html"):
        root = tempfile.mkdtemp(prefix="indexgap-parser-")
        self.addCleanup(shutil.rmtree, root, True)
        with open(os.path.join(root, name), "w", encoding="utf-8") as fh:
            fh.write(html)
        return core.load_pages(root, SITE_REVIEWPARSER)[0][0]


class TestDepth(Fixture):
    def test_void_tag_in_main_does_not_leak_footer(self):
        for tag in ('<img src="a.png" alt="a">', "<br>", "<hr>", '<input type="text">'):
            page = self.page(f"<html><body><main><h1>Заголовок</h1><p>{BODY}</p>{tag}</main>"
                             f"{FOOTER}</body></html>")
            self.assertNotIn("Подвал", page.text, tag)
            self.assertEqual(page.paragraphs, [BODY], tag)

    def test_void_tag_in_main_does_not_leak_footer_into_hash(self):
        """Иначе смена года в подвале меняет хэш и `lastmod` каждой страницы."""
        def digest(year):
            return self.page(
                f"<html><body><main><h1>Заголовок</h1><p>Первая<br>вторая строка.</p></main>"
                f"<footer><p>© {year} Компания</p></footer></body></html>").content_hash
        self.assertEqual(digest(2026), digest(2027))

    def test_logo_in_the_header_does_not_cost_the_page_its_paragraphs(self):
        page = self.page('<html><body><nav><a href="/"><img src="l.png" alt=""></a></nav>'
                         f"<main><h1>Заголовок</h1><p>{BODY}</p></main></body></html>")
        self.assertEqual(page.paragraphs, [BODY])
        self.assertEqual(aeo.check_answer(page), [])

    def test_unclosed_paragraphs_and_list_items_are_valid_html(self):
        """Минификаторы с `removeOptionalTags` выдают именно такое."""
        page = self.page(f"<html><body><main><h1>Заголовок</h1><p>{BODY}<p>Второй абзац "
                         "тоже достаточно длинный, чтобы считаться абзацем.<ul><li>первый пункт"
                         f"<li>второй пункт</ul></main>{FOOTER}</body></html>")
        self.assertNotIn("Подвал", page.text)
        self.assertEqual(page.paragraphs[0], BODY)

    def test_self_closing_tag_inside_svg_does_not_close_main(self):
        page = self.page(f'<html><body><main><h1>Заголовок</h1><p>{BODY}</p>'
                         '<svg viewBox="0 0 1 1"><path d="M0"/><use href="#i"/></svg>'
                         "<p>Второй абзац стоит после иконки и обязан остаться в тексте "
                         f"страницы.</p></main>{FOOTER}</body></html>")
        self.assertIn("после иконки", page.text)
        self.assertEqual(len(page.paragraphs), 2)
        self.assertNotIn("Подвал", page.text)

    def test_noscript_with_an_image_inside_a_heading(self):
        page = self.page('<html><body><main><h1>Заголовок<noscript><img src="p.gif"/></noscript>'
                         f"</h1><p>{BODY}</p></main>{FOOTER}</body></html>")
        self.assertEqual(page.paragraphs, [BODY])
        self.assertNotIn("Подвал", page.text)

    def test_a_stray_closing_tag_is_ignored(self):
        page = self.page(f"<html><body><main><h1>Заголовок</h1></span><p>{BODY}</p>"
                         f"<p>Второй абзац после лишнего закрывающего тега остаётся в тексте.</p>"
                         f"</main>{FOOTER}</body></html>")
        self.assertEqual(len(page.paragraphs), 2)
        self.assertNotIn("Подвал", page.text)


class TestAsideBlocks(Fixture):
    """Служебный блок узнаётся по целому классу, а не по куску имени."""

    def test_a_wrapper_that_merely_mentions_toc_keeps_its_text(self):
        for attrs in ('body class="page has-toc"', 'article class="post with-breadcrumbs"',
                      'div class="toc-content article-body"', 'div class="byline-free"',
                      'div class="layout_toc_right"'):
            tag = attrs.split()[0]
            inner = f"<{attrs}><h1>Заголовок</h1><p>{BODY}</p></{tag}>"
            html = (f"<html>{inner}</html>" if tag == "body"
                    else f"<html><body><main>{inner}</main></body></html>")
            page = self.page(html)
            self.assertEqual(page.paragraphs, [BODY], attrs)

    def test_real_service_blocks_are_still_skipped(self):
        page = self.page('<html><body><main><nav class="breadcrumbs"><a href="/">Home</a> / Раздел</nav>'
                         '<p class="article-byline">Автор Иван Петров · 18 сентября 2026</p>'
                         '<div class="toc"><p>На этой странице есть несколько разделов</p></div>'
                         f"<h1>Заголовок</h1><p>{BODY}</p></main></body></html>")
        self.assertEqual(page.paragraphs, [BODY])

    def test_if_skipping_leaves_nothing_the_paragraphs_come_back(self):
        """Некоторые фреймворки оборачивают в <nav> весь контент. Ноль абзацев
        на полной странице — ложная тревога хуже, чем крошки первым абзацем."""
        page = self.page(f"<html><body><main><nav><h1>Заголовок</h1><p>{BODY}</p></nav></main></body></html>")
        self.assertEqual(page.paragraphs, [BODY])


class Site(unittest.TestCase):
    def site(self, files, raw=()):
        root = tempfile.mkdtemp(prefix="indexgap-site-")
        self.addCleanup(shutil.rmtree, root, True)
        for rel, text in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            mode = "wb" if isinstance(text, bytes) else "w"
            with open(path, mode, **({} if mode == "wb" else {"encoding": "utf-8"})) as fh:
                fh.write(text)
        self.root = root
        return core.load_pages(root, SITE_REVIEWPARSER)


def doc(title):
    return (f"<html><head><title>{title} — страница</title></head><body><main>"
            f"<h1>{title}</h1><p>{BODY}</p></main></body></html>")


class TestWhatCountsAsAPage(Site):
    def test_nested_vendor_coverage_build_dirs_are_pages(self):
        """Имена сборочных каталогов — обычные слова: `/vendor/acme/` в каталоге
        поставщиков, `/coverage/` на сайте страховой, `/public/` в документации.
        Внутри готового сайта они пропускались молча, и разделы исчезали."""
        pages, _ = self.site({
            "index.html": doc("Главная"),
            "vendor/acme/index.html": doc("Поставщик"),
            "coverage/index.html": doc("Покрытие"),
            "docs/build/index.html": doc("Сборка"),
            "public/index.html": doc("Публичное"),
            "node_modules/pkg/index.html": doc("Пакет"),
        })
        self.assertEqual(sorted(p.url.replace(SITE_REVIEWPARSER, "") for p in pages),
                         ["/", "/coverage/", "/docs/build/", "/public/", "/vendor/acme/"])

    def test_build_dirs_of_a_source_repo_are_skipped_and_named(self):
        pages, problems = self.site({
            "package.json": "{}",
            "index.html": doc("Главная"),
            "dist/index.html": doc("Сборка"),
            "src/about.html": doc("О нас"),
        })
        self.assertEqual(sorted(p.url.replace(SITE_REVIEWPARSER, "") for p in pages), ["/", "/src/about.html"])
        self.assertTrue(any("dist" in p for p in problems), problems)

    def test_markdown_twin_never_displaces_its_html_page(self):
        pages, problems = self.site({
            "index.html": doc("Главная"),
            "guide.html": doc("Гид"),
            "guide.md": "# Гид\n\n[a](/a/) [b](/b/) [c](/c/) " + "слово " * 300,
        })
        self.assertEqual(sorted(p.url.replace(SITE_REVIEWPARSER, "") for p in pages), ["/", "/guide.html"])
        self.assertFalse(any("один URL" in p for p in problems), problems)


class TestFrontMatter(Site):
    def test_toml_front_matter_is_parsed(self):
        """`+++` — формат архетипа Hugo по умолчанию."""
        pages, _ = self.site({"posts/a.md": (
            '+++\ntitle = "Заголовок из TOML"\ndescription = \'Описание страницы\'\n'
            "draft = false\ntags = [\"a\", \"b\"]\n+++\n\n# Раздел\n\nТекст страницы целиком.\n")})
        page = pages[0]
        self.assertEqual(page.title, "Заголовок из TOML")
        self.assertEqual(page.description, "Описание страницы")
        self.assertNotIn("title", page.text)
        self.assertNotIn("+++", page.text)

    def test_empty_front_matter_does_not_eat_body(self):
        pages, _ = self.site({"a.md": "---\n---\n# Раздел\n\nТекст до черты.\n\n---\n\nТекст после черты.\n"})
        self.assertIn("Текст до черты", pages[0].text)
        self.assertIn("Текст после черты", pages[0].text)
        self.assertEqual(pages[0].notes, [])


class TestEncoding(Site):
    def test_an_unusable_declared_charset_is_not_a_crash(self):
        pages, _ = self.site({"index.html": doc("Главная").replace(
            "<head>", '<head><meta charset="undefined">').encode("utf-8")})
        self.assertEqual(pages[0].title, "Главная — страница")


class TestSourceIsNotKept(Site):
    """
    Исходник страницы держался в памяти целиком: на каталоге из 4 273 страниц
    по 400 КБ это 3,4 ГБ из 4,4. Проверкам от него нужны считаные теги —
    их и стоит хранить.
    """

    FILLER = "<div class=\"card\"><span>ячейка таблицы</span></div>" * 4000

    def one(self, html):
        return self.site({"index.html": html})[0][0]

    def test_a_large_page_keeps_a_small_source(self):
        page = self.one(f"<html lang=\"ru\"><head><title>Большая страница</title></head><body>"
                        f"<main><p>{BODY}</p>{self.FILLER}</main></body></html>")
        self.assertGreater(len(self.FILLER), 200_000)
        self.assertLess(len(page.raw), 2_000)
        self.assertIn("ячейка", page.text)

    def test_what_the_checks_read_from_the_source_survives(self):
        from indexgap import aeo, checks, content, freshness
        stub = self.one('<html><head><title>x</title><meta http-equiv="refresh" '
                        f'content="0; url=/new/"></head><body>{self.FILLER}</body></html>')
        self.assertEqual(checks.redirect_target(stub), SITE_REVIEWPARSER + "/new/")

        next_stub = self.one('<html><head><title>x</title></head><body><script>self.__next_f.push('
                             '[1,"NEXT_REDIRECT;replace;/en;307;"])</script></body></html>')
        self.assertEqual(checks.redirect_target(next_stub), SITE_REVIEWPARSER + "/en")

        hidden = self.one('<html><head><title>Страница</title><noscript><meta http-equiv="refresh" '
                          f'content="0; url=/nojs/"></noscript></head><body><main><p>{BODY}</p>'
                          f"{self.FILLER}</main></body></html>")
        self.assertEqual(checks.redirect_target(hidden), "")

        amp = self.one(f"<html amp lang=\"ru\"><head><title>AMP</title>{'<script></script>' * 3}"
                       "</head><body><p>коротко</p></body></html>")
        self.assertFalse(checks.is_shell(amp))

        shell = self.one('<html><head><title>App</title></head><body><div id="root"></div>'
                         '<script type="module" src="/a.js"></script></body></html>')
        self.assertTrue(checks.is_shell(shell))

        dated = self.one(f'<html><head><title>Дата</title></head><body><main><p>{BODY}</p>'
                         f'<time datetime="2026-03-02">2 марта</time>{self.FILLER}</main></body></html>')
        self.assertEqual([i[2] for i in aeo.check_provenance(dated)], ["no-author"])

        todo = self.one(f"<html><head><title>Черновик</title></head><body><main><p>{BODY}</p>"
                        f"<p>TODO: дописать раздел</p>{self.FILLER}</main></body></html>")
        self.assertEqual([i[2] for i in content.check_brief([todo]) if i[2] == "brief-left"],
                         ["brief-left"])
        code = self.one(f"<html><head><title>Код</title></head><body><main><p>{BODY}</p>"
                        f"<pre>// TODO: refactor</pre>{self.FILLER}</main></body></html>")
        self.assertEqual([i[2] for i in content.check_brief([code]) if i[2] == "brief-left"], [])

    def test_a_large_page_reads_the_same_as_a_small_one(self):
        # Выжимка делается только у страниц длиннее 4 КБ: короткая страница
        # проверялась по исходнику, длинная — по выжимке, и вердикты расходились.
        from indexgap import content

        def both(body):
            short = self.one(f"<html><head><title>Справка</title></head><body><main>"
                             f"<p>{BODY}</p>{body}</main></body></html>")
            long = self.one(f"<html><head><title>Справка</title></head><body><main>"
                            f"<p>{BODY}</p>{body}{self.FILLER}</main></body></html>")
            self.assertLess(len(long.raw), 2_000)
            return short, long

        # `TODO:` в атрибуте кнопки «копировать» — не текст страницы.
        for page in both('<button data-code="// TODO: handle errors">Copy</button>'):
            self.assertEqual([i for i in content.check_brief([page]) if i[2] == "brief-left"], [])
        # Страница с примерами кода: `{FOLDER_NAME}` на ней — нотация автора.
        short, long = both("<p>Положи файл в {FOLDER_NAME}.</p><pre>cp a b</pre>")
        self.assertTrue(content._docs_page(short))
        self.assertTrue(content._docs_page(long))
        self.assertEqual([i[0] for i in content.check_slots([long])],
                         [i[0] for i in content.check_slots([short])])


class TestRepeatsAreShared(Site):
    """
    Сайдбар mdBook и rustdoc — сотни одинаковых ссылок на каждой странице.
    Их тексты и списки слов хранятся один раз, а не по копии на страницу.
    """

    def test_anchor_texts_of_a_shared_menu_are_one_object(self):
        menu = "<nav>" + "".join(f'<a href="/p{i}/">Глава {i}</a>' for i in range(5)) + "</nav>"
        files = {f"p{i}/index.html": f"<html><head><title>Глава {i}</title></head><body>"
                                     f"{menu}<main><p>{BODY}</p></main></body></html>"
                 for i in range(3)}
        pages = self.site(files)[0]
        first, second = pages[0].anchors, pages[1].anchors
        self.assertEqual(first, second)
        self.assertTrue(all(a is b for a, b in zip(first, second)))

    def test_trimmed_words_do_not_copy_untrimmed_pages(self):
        from indexgap import checks
        files = {f"p{i}/index.html": f"<html><head><title>Глава {i}</title></head><body>"
                                     f"<nav><a href=\"/\">Главная</a></nav>"
                                     f"<main><p>{BODY} {i}</p></main></body></html>"
                 for i in range(3)}
        pages = self.site(files)[0]
        words = checks.trimmed_words(pages)
        for page in pages:
            self.assertIs(words[page.url], page.words)


# ============================================================================
# test_parallel.py
#
# Параллельный разбор даёт то же, что однопроцессный — на любой системе.
#
# Он включается с 2 000 страниц, и до этого теста ни один тест его не
# проходил: Windows и macOS запускают процессы через spawn, и ошибка там
# видна только на настоящем большом сайте.
# ============================================================================


SITE_PARALLEL = "https://example.com"


class Parallel(unittest.TestCase):
    def test_parallel_and_sequential_parse_alike(self):
        root = tempfile.mkdtemp(prefix="indexgap-par-")
        self.addCleanup(shutil.rmtree, root, True)
        for n in range(40):
            path = os.path.join(root, f"p{n}", "index.html")
            os.makedirs(os.path.dirname(path))
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(f"<!doctype html><html lang=\"ru\"><head><title>Страница {n}</title>"
                         f"</head><body><main><h1>Страница {n}</h1><p>{'текст ' * (20 + n)}"
                         f"</p><p>Смена <a href=\"/p{n}/\">экскаватора</a>, цена <b>{n}</b>.</p>"
                         f"<a href=\"/p{(n + 1) % 40}/\">дальше</a></main></body></html>")
        # Markdown рядом со сборкой HTML — не страница, поэтому отдельный сайт.
        md_root = tempfile.mkdtemp(prefix="indexgap-par-md-")
        self.addCleanup(shutil.rmtree, md_root, True)
        for n in range(40):
            with open(os.path.join(md_root, f"p{n}.md"), "w", encoding="utf-8") as fh:
                fh.write(f"# Заметка {n}\n\nСмена [экскаватора](p{(n + 1) % 40}.md), "
                         f"цена **{n}**.\n\n- пункт {n}\n")

        def snapshot(pages):
            return [(p.url, p.title, p.text, tuple(p.links), p.paragraphs, p.blocks)
                    for p in pages]

        for site, glued in ((root, "Смена экскаватора , цена 3 ."),
                            (md_root, "Смена экскаватора, цена 3.")):
            one = snapshot(core.load_pages(site, SITE_PARALLEL, jobs=1)[0])
            with mock.patch.object(core, "PARALLEL_FROM", 0):
                many = snapshot(core.load_pages(site, SITE_PARALLEL, jobs=2)[0])
            self.assertEqual(len(one), 40)
            self.assertTrue(any(glued in page[4] for page in one))
            self.assertEqual(one, many)


class PackedParagraphs(unittest.TestCase):
    """Абзацы хранятся кусками основного текста — и читаются как раньше."""

    HTML = ("<!doctype html><html><head><title>t</title></head><body><nav>меню</nav>"
            "<main><h1>Аренда</h1><p>Смена <a href=\"/a/\">экскаватора</a>, цена "
            "<b>12 000</b>.</p><p>Доставка включена в цену.</p></main></body></html>")
    WANT = ["Смена экскаватора , цена 12 000 .", "Доставка включена в цену."]

    def page(self, name="index.html", body=None):
        root = tempfile.mkdtemp(prefix="indexgap-para-")
        self.addCleanup(shutil.rmtree, root, True)
        path = os.path.join(root, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(body or self.HTML)
        return core.load_page(path, root, SITE_PARALLEL)

    def test_glued_markup_reads_as_before(self):
        page = self.page()
        self.assertEqual(page.paragraphs, self.WANT)
        self.assertNotIn(self.WANT[0], page.text)
        # Ни один абзац не лежит строкой: все собираются из кусков текста.
        self.assertEqual(page.__dict__["_para"][2], [])

    def test_pickle_keeps_one_text(self):
        page = pickle.loads(pickle.dumps(self.page()))
        self.assertEqual(page.paragraphs, self.WANT)
        self.assertIs(page.__dict__["_para"][0], page.text)

    def test_text_replaced_after_paragraphs(self):
        page = self.page()
        page.text = "совсем другой текст"
        self.assertEqual(page.paragraphs, self.WANT)

    def test_paragraph_missing_from_text_is_kept(self):
        page = core.Page(path="a", url=SITE_PARALLEL + "/", text="один два")
        page.paragraphs = ["три четыре", "один два", ""]
        self.assertEqual(page.paragraphs, ["три четыре", "один два", ""])
        page.paragraphs = []
        self.assertEqual(page.paragraphs, [])
        self.assertEqual(core.Page(path="b", url=SITE_PARALLEL + "/b").paragraphs, [])

    def test_markdown(self):
        page = self.page("notes.md", "---\ntitle: t\n---\n\nСмена [экскаватора](a/), "
                                     "цена **12**.\n\n- пункт списка\n")
        self.assertEqual(page.paragraphs, ["Смена экскаватора, цена 12.", "пункт списка"])
        self.assertEqual(page.__dict__["_para"][2], [])


if __name__ == "__main__":
    unittest.main()
