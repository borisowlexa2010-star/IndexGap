# -*- coding: utf-8 -*-
"""
1.32: на чём собран сайт и как его видят краулеры.

* `stacks.detect` узнаёт стек по package.json и конфигам проекта, а без них —
  по следам в HTML (meta generator, `__NEXT_DATA__`, `/_nuxt/`, tildacdn).
* Файлы проекта сильнее HTML; HTML уточняет роутер Next.js.
* Рендеринг считается тем же `is_shell`, что выдаёт `js-shell`.
* `check` печатает строку стека и кладёт `stack` в JSON; у `js-shell` рядом
  с общим советом — совет под стек, в консоли, в заметках и в нарядах.
* `doctor` печатает таблицу «кто что увидит», когда текст рисует JavaScript,
  и раздел о стеке в HTML-отчёте.

Проекты собираются в каталогах тестов: настоящих сайтов здесь нет.
"""

import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import language  # noqa: F401  — закрепляет русский язык вывода
from indexgap import cli, core, i18n, stacks

SITE = "https://lumenly.example"
WORDS = " ".join("слово%d" % i for i in range(200))


def page(title, body="", head="", text=WORDS):
    return ('<!doctype html><html lang="ru"><head><meta charset="utf-8">'
            '<title>%s — Lumenly, длинный заголовок</title>%s</head><body>'
            '<main><h1>%s</h1><p>%s</p></main>%s</body></html>'
            % (title, head, title, text, body))


def shell(mount='<div id="root"></div>', script='<script type="module" src="/assets/i.js"></script>'):
    return ('<!doctype html><html><head><meta charset="utf-8"><title>Lumenly</title></head>'
            '<body>%s%s</body></html>' % (mount, script))


def write(folder, rel, text):
    path = os.path.join(folder, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


class Base(unittest.TestCase):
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
        pages, _ = core.load_pages(root, SITE)
        return stacks.detect(root, pages)

    def check(self, root, *extra):
        out = os.path.join(self.tmp, "r.html")
        with mock.patch.object(sys, "stdout", io.StringIO()) as printed:
            cli.main(["check", root, "--site", SITE, "--out", out, *extra])
        with open(os.path.join(self.tmp, "r.json"), encoding="utf-8") as fh:
            return json.load(fh), printed.getvalue()

    def doctor(self, root):
        write(self.tmp, "sitemap.xml",
              '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/'
              'sitemap/0.9"><url><loc>%s/</loc></url></urlset>' % SITE)
        out = os.path.join(self.tmp, "d.html")
        with mock.patch.object(sys, "stdout", io.StringIO()) as printed:
            cli.main(["doctor", root, "--site", SITE, "--out", out,
                      "--sitemap", os.path.join(self.tmp, "sitemap.xml")])
        with open(out, encoding="utf-8") as fh:
            html = fh.read()
        with open(os.path.join(self.tmp, "d.json"), encoding="utf-8") as fh:
            return json.load(fh), printed.getvalue(), html


class NextAppRouterExport(Base):
    def setUp(self):
        super().setUp()
        self.package({"next": "^15.2.3", "react": "19.0.0"})
        write(self.project, "next.config.mjs", "export default { output: 'export' };")
        os.makedirs(os.path.join(self.project, "app"))
        self.out = os.path.join(self.project, "out")
        for name in ("index", "pricing", "about"):
            write(self.out, name + ".html", page(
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


class NextAppRouterShells(Base):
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
            cli.main(["brief", self.root, "--site", SITE, "--write", "--out-dir", out_dir])
        bodies = ""
        for folder, _dirs, files in os.walk(out_dir):
            for name in files:
                with open(os.path.join(folder, name), encoding="utf-8") as fh:
                    bodies += fh.read()
        self.assertIn("js-shell", bodies)
        self.assertIn("Для Next.js 15.1 (App Router):", bodies)


class NextPagesRouter(Base):
    def test_pages_router_rendered_by_the_server(self):
        self.package({"next": "~14.2.5"})
        os.makedirs(os.path.join(self.project, "pages"))
        root = os.path.join(self.project, "prerendered")
        for name in ("index", "a", "b"):
            write(root, name + ".html", page(
                name, body='<script id="__NEXT_DATA__" type="application/json">{}</script>'
                           '<script src="/_next/static/chunks/pages/_app.js"></script>'))
        found = self.detect(root)
        self.assertEqual(found["name"], "nextjs")
        self.assertEqual(found["version"], "14.2")
        self.assertEqual(found["variant"], "pages-router")
        self.assertEqual(found["rendering"], "server")
        self.assertIn("getStaticProps", stacks.fix(found))
        self.assertNotIn("generateStaticParams", stacks.fix(found))


class NuxtSsrOff(Base):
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


class ViteReactSpa(Base):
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


class AstroStatic(Base):
    def test_astro_build_is_static(self):
        self.package({"astro": "^4.15.0"})
        write(self.project, "astro.config.mjs", "export default defineConfig({})")
        root = os.path.join(self.project, "dist")
        for name in ("index", "blog"):
            write(root, name + ".html", page(name, body='<div data-astro-cid-abc="">x</div>'))
        found = self.detect(root)
        self.assertEqual(found["name"], "astro")
        self.assertEqual(found["version"], "4.15")
        self.assertEqual(found["rendering"], "static")
        self.assertIn("astro.config.mjs", found["evidence"])
        self.assertIn("client:only", stacks.fix(found))


class HtmlOnly(Base):
    """Исходников нет — только сборка или скачанный сайт."""

    def test_hugo_by_generator_meta(self):
        for name in ("index", "posts/one/index", "posts/two/index"):
            write(self.project, name + ".html",
                  page(name, head='<meta name="generator" content="Hugo 0.128.0">'))
        found = self.detect(self.project)
        self.assertEqual(found["name"], "hugo")
        self.assertEqual(found["version"], "0.128")
        self.assertEqual(found["rendering"], "static")
        self.assertIn("meta generator: Hugo 0.128.0", found["evidence"])
        data, text = self.check(self.project)
        self.assertIn("Стек: Hugo 0.128, страницы собраны статически", text)

    def test_wordpress_html(self):
        for name in ("index", "contacts/index"):
            write(self.project, name + ".html", page(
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
            write(self.project, name + ".html", page(
                name, head='<link rel="stylesheet" href="https://static.tildacdn.com/css/'
                           'tilda-grid-3.0.min.css">'))
        found = self.detect(self.project)
        self.assertEqual(found["name"], "tilda")
        self.assertEqual(found["title"], "Tilda")
        self.assertTrue(any("tildacdn" in e for e in found["evidence"]))

    def test_unknown_is_empty_and_silent(self):
        for name in ("index", "a"):
            write(self.project, name + ".html", page(name))
        self.assertEqual(self.detect(self.project), {})
        data, text = self.check(self.project)
        self.assertNotIn("Стек:", text)
        self.assertEqual(data["stack"], {})

    def test_one_stray_marker_is_not_a_stack(self):
        """Картинка с чужого WordPress на одной странице из десяти — не стек."""
        for i in range(10):
            extra = '<img src="https://blog.lumenly.example/wp-content/x.png">' if i == 0 else ""
            write(self.project, "p%d.html" % i, page("p%d" % i, body=extra))
        self.assertEqual(self.detect(self.project), {})


class ProjectBeatsHtml(Base):
    def test_disagreement_keeps_project_files_and_notes_the_hint(self):
        self.package({"astro": "4.0.0"})
        root = os.path.join(self.project, "dist")
        for name in ("index", "a"):
            write(root, name + ".html",
                  page(name, head='<meta name="generator" content="Hugo 0.120.0">'))
        found = self.detect(root)
        self.assertEqual(found["name"], "astro")
        self.assertIn("html hint: Hugo", found["evidence"])


class Sampling(Base):
    def test_html_signals_read_at_most_the_sample(self):
        """Стек один на сайт: тысячи файлов ради метки не читаются."""
        for i in range(450):
            write(self.project, "p%d.html" % i,
                  page("p%d" % i, head='<meta name="generator" content="Hugo 0.128.0">'))
        pages, _ = core.load_pages(self.project, SITE)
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


class English(Base):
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
