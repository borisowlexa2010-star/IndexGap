# -*- coding: utf-8 -*-
"""
Чужие сайты: прогоны по открытым проектам и размеченный корпус содержания.

Собрано из:
- test_corpus.py — Чужие сайты: то, что нашёл прогон по двенадцати открытым проектам.
- test_corpus_generators.py — Второй прогон по чужим сайтам: двенадцать сборок на генераторах, которых
- test_corpus_r4.py — Пятнадцать чужих сайтов, которых пакет раньше не видел: ложные тревоги.
- test_133_content_quality.py — Проверки содержания на размеченном корпусе: пятнадцать языков, сотни случаев.
"""

from collections import defaultdict
import csv
import html as htmlmod
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import language  # noqa: F401  — закрепляет русский язык вывода
import content_corpus as corpus  # noqa: E402

from indexgap import (
    checks, core, content, hreflang, publish, signals, api, findings, repair, report,
)


# ============================================================================
# test_corpus.py
#
# Чужие сайты: то, что нашёл прогон по двенадцати открытым проектам.
#
# До этого пакет видел три сайта своего автора и примеры, составленные под
# известные находки. Здесь — собранные сайты из веток `gh-pages`: mdBook и just
# (mdBook), MkDocs и httpx (MkDocs), Zola, Jekyll, Immer (Docusaurus), Gin
# (Astro Starlight), NetworkX (Sphinx), руководства по стилю Google (исходники
# Jekyll). Падений не было ни одного. Ложных видов находок — пять, и каждый
# повторялся бы на любом сайте того же генератора.
# ============================================================================


SITE = "https://example.com"
TEXT = "<p>" + "слово " * 150 + "</p>"


def html(title, body=TEXT, head="", lang="ru", links=()):
    anchors = "".join(f'<a href="{h}">ссылка</a>' for h in links)
    return (f'<!doctype html><html lang="{lang}"><head><title>{title} — страница сайта</title>'
            f"{head}</head><body><main><h1>{title}</h1>{body}{anchors}</main></body></html>")


class Fixture(unittest.TestCase):
    def site(self, files, home="/"):
        root = tempfile.mkdtemp(prefix="indexgap-corpus-")
        self.addCleanup(shutil.rmtree, root, True)
        for rel, text in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        pages, problems = core.load_pages(root, SITE)
        self.problems = problems
        return pages, checks.run_all(pages, SITE + home)

    def found(self, result, *codes):
        return sorted((i[1].replace(SITE, ""), i[2]) for i in result["issues"] if i[2] in codes)


class TestLanguageVersionsAreLinked(Fixture):
    """
    Gin (Astro Starlight): переключатель языков — `<select>`, ссылок `<a>` между
    версиями нет вовсе. Связаны они через hreflang. Пакет объявил недостижимыми
    1 122 страницы из 1 225 — все одиннадцать переводов целиком.
    """

    def cluster(self, path):
        return "".join(f'<link rel="alternate" hreflang="{l}" href="{SITE}/{l}/{path}">'
                       for l in ("en", "de", "ja"))

    def site_of(self, with_hreflang=True):
        files = {}
        for lang in ("en", "de", "ja"):
            for path, links in (("", [f"/{lang}/docs/"]), ("docs/", [f"/{lang}/"])):
                files[f"{lang}/{path}index.html"] = html(
                    f"Страница {lang} {path}", lang=lang, links=links,
                    head=self.cluster(path) if with_hreflang else "")
        return self.site(files, home="/en/")

    def test_versions_joined_by_hreflang_are_reachable(self):
        _, result = self.site_of()
        self.assertEqual(self.found(result, "unreachable", "orphan"), [])
        self.assertTrue(any("hreflang" in n and "4" in n for n in result["notes"]), result["notes"])

    def test_without_hreflang_they_really_are_cut_off(self):
        _, result = self.site_of(with_hreflang=False)
        self.assertEqual(len(self.found(result, "unreachable", "orphan")), 4)


class TestAShortPageIsNotAShell(Fixture):
    """
    just и NetworkX: страница-раздел из одного заголовка, страница галереи из
    картинок, заготовка «TO WRITE» в документации Jekyll. Текста мало, скриптов
    темы много — и пакет заявлял, что текст «рисует JavaScript». Это неправда:
    страницы статичны, они просто короткие.
    """

    SCRIPTS = "".join(f'<script src="/s{i}.js"></script>' for i in range(8))
    CHROME = "<nav>" + " ".join(f"раздел{i}" for i in range(40)) + "</nav>"

    def test_a_heading_only_page_is_thin_not_a_shell(self):
        _, result = self.site({
            "index.html": html("Главная", links=["/chapter/"]),
            "chapter/index.html": ('<!doctype html><html lang="ru"><head><title>Командная строка — '
                                   f"раздел</title>{self.SCRIPTS}</head><body>{self.CHROME}<main>"
                                   '<h2>Командная строка</h2></main><a href="/">домой</a></body></html>'),
        })
        self.assertEqual(self.found(result, "js-shell"), [])
        self.assertIn(("/chapter/", "thin"), self.found(result, "thin"))

    def test_a_real_shell_is_still_a_shell(self):
        _, result = self.site({
            "index.html": ('<!doctype html><html><head><title>App</title></head><body>'
                           f'<div id="root"></div>{self.SCRIPTS}</body></html>')})
        self.assertEqual(self.found(result, "js-shell"), [("/", "js-shell")])


class TestFragmentsAreNotPages(Fixture):
    """
    httpx, NetworkX, руководства Google: в собранный сайт попадают заготовки
    шаблонов — `overrides/partials/nav.html`, `_static/webpack-macros.html`,
    `_includes/head-custom.html`. У них нет ни <html>, ни <head>, ни <title>:
    это куски страниц. Каждая получала «сироту» и «нет title».
    """

    def test_a_template_partial_is_skipped_and_named(self):
        pages, result = self.site({
            "index.html": html("Главная"),
            "overrides/partials/nav.html": ('{% import "partials/nav-item.html" as item %}\n'
                                            '<nav class="md-nav">{{ item.render() }}</nav>'),
            "_static/webpack-macros.html": "<!-- AUTO-GENERATED -->\n{% macro head() %}"
                                           '<link href="x.css" rel="stylesheet">{% endmacro %}',
            "_includes/head-custom.html": '<link rel="shortcut icon" href="/favicon.ico">',
        })
        self.assertEqual([p.url.replace(SITE, "") for p in pages], ["/"])
        self.assertTrue(any("nav.html" in p for p in self.problems), self.problems)

    def test_a_page_that_omits_optional_tags_is_still_a_page(self):
        """HTML5 разрешает не писать <html>, <head> и <body>."""
        pages, _ = self.site({"index.html": "<!doctype html><title>Страница без лишних тегов</title>"
                                            f"<h1>Заголовок</h1>{TEXT}"})
        self.assertEqual(len(pages), 1)


class TestJekyllSource(Fixture):
    """
    Руководства по стилю Google — исходники для GitHub Pages: `_config.yml`,
    рядом `.html` и `.md` без шапки. GitHub Pages такие `.md` собирает в
    страницы, а `README.md` делает главной. Пакет выбросил 23 страницы как
    «сырые файлы», не нашёл главной и объявил сиротами то, на что она ссылается.
    """

    def test_markdown_without_front_matter_is_a_page_in_a_jekyll_source(self):
        pages, result = self.site({
            "_config.yml": "title: Style guides\n",
            "README.md": "# Руководства\n\n" + "слово " * 150 + "\n\n[C++](cppguide.html) и [R](Rguide.md)\n",
            "Rguide.md": "# Руководство по R\n\n" + "слово " * 150 + "\n\n[домой](README.md)\n",
            "cppguide.html": html("Руководство по C++", links=["README.md"]),
            "_includes/head-custom.html": '<link rel="icon" href="/favicon.ico">',
        })
        self.assertEqual(sorted(p.url.replace(SITE, "") for p in pages),
                         ["/", "/Rguide/", "/cppguide.html"])
        self.assertEqual(self.found(result, "orphan", "unreachable"), [])

    def test_without_a_jekyll_config_a_raw_markdown_file_stays_a_file(self):
        pages, _ = self.site({"index.html": html("Главная"),
                              "auth.md": "# Auth.md\n\nAgent authentication."})
        self.assertEqual([p.url.replace(SITE, "") for p in pages], ["/"])


class TestClosedPagesAreNotJudgedAsContent(Fixture):
    """
    mdBook кладёт в каждый сайт `print.html` и `toc.html` с noindex — служебные
    страницы. Обе получали «нет title», «тонкая», «нет description». Закрытая
    от индекса страница в выдаче не появится: её заголовок никто не увидит.
    """

    def test_a_noindex_page_keeps_only_the_noindex_finding(self):
        _, result = self.site({
            "index.html": html("Главная", links=["/toc.html"]),
            "toc.html": ('<!doctype html><html><head><meta name="robots" content="noindex">'
                         '</head><body><ol><li><a href="/">Глава</a></li></ol></body></html>'),
        })
        on_toc = [i[2] for i in checks.drop_closed_noise(result["issues"], result["pages"])
                  if "/toc" in i[1]]
        self.assertEqual(on_toc, ["noindex"])


class TestMarkdownLinks(Fixture):
    """
    README руководств Google ссылается на всё через сноски: `[C++ Style Guide][cpp]`
    и `[cpp]: cppguide.html` внизу. Такие ссылки не читались, и тринадцать
    страниц, перечисленных на главной, оказались сиротами.
    """

    def test_reference_autolink_and_html_links_count(self):
        body = "\n\n" + "слово " * 150 + "\n"
        _, result = self.site({
            "_config.yml": "title: x\n",
            "README.md": ("# Главная" + body +
                          "* [По сноске][cpp]\n* [Свёрнутая][]\n* [короткая]\n"
                          "* <https://example.com/auto/>\n"
                          '* <a href="inline.html">в HTML</a>\n'
                          "* [со скобками](wiki/Foo_(bar).md)\n\n"
                          "[cpp]: cppguide.md\n[Свёрнутая]: collapsed.md \"Заголовок\"\n"
                          "[короткая]: <short.md>\n"),
            "cppguide.md": "# C++" + body, "collapsed.md": "# Свёрнутая" + body,
            "short.md": "# Короткая" + body, "auto.md": "# Авто" + body,
            "inline.md": "# В HTML" + body, "wiki/Foo_(bar).md": "# Со скобками" + body,
        })
        self.assertEqual(self.found(result, "orphan", "unreachable"), [])

    def test_a_link_inside_inline_code_is_not_a_link(self):
        body = "\n\n" + "слово " * 150 + "\n"
        _, result = self.site({
            "_config.yml": "title: x\n",
            "README.md": "# Главная" + body + "Пишите так: `[текст](hidden.md)`\n",
            "hidden.md": "# Спрятанная" + body,
        })
        self.assertEqual(self.found(result, "orphan"), [("/hidden/", "orphan")])


class TestTodoInProse(Fixture):
    """
    Руководство по стилю описывает, как писать комментарии `TODO:` — и получало
    критичную находку «страница не дописана». Слово в тексте — не метка
    заготовки. Критичной остаётся только заготовка самого пакета.
    """

    def levels(self, text):
        from indexgap import content
        pages, _ = self.site({"index.html": html("Главная", body=f"<p>{text}</p>{TEXT}")})
        return [i[0] for i in content.check_brief(pages) if i[2] == "brief-left"]

    def test_todo_in_text_is_a_warning(self):
        self.assertEqual(self.levels("Use TODO: comments for code that is temporary."), ["warning"])

    def test_the_package_brief_is_still_critical(self):
        self.assertEqual(self.levels("BRIEF FOR THE AGENT: write the page."), ["critical"])


class TestTinyPagesAreNotCompared(Fixture):
    """Страница из одного заголовка — тонкая. Сравнивать её с другой такой же
    и сообщать «100% дубль» и «0% уникального» — та же находка ещё дважды."""

    def test_heading_only_pages_get_thin_and_nothing_else(self):
        files = {"index.html": html("Главная", links=[f"/c{i}/" for i in range(10)])}
        for i in range(10):
            files[f"c{i}/index.html"] = ('<!doctype html><html lang="ru"><head><title>Раздел справки '
                                         f'номер {i}</title></head><body><main><h2>Раздел</h2></main>'
                                         '<a href="/">домой</a></body></html>')
        _, result = self.site(files)
        self.assertEqual(self.found(result, "near-duplicate", "low-uniqueness", "similar"), [])
        self.assertEqual(len(self.found(result, "thin")), 11)


class TestTemplateSyntax(Fixture):
    def test_a_jinja_macro_file_with_a_body_tag_is_still_a_fragment(self):
        pages, _ = self.site({
            "index.html": html("Главная"),
            "_static/webpack-macros.html": ("<!-- AUTO-GENERATED -->\n{% macro head() %}\n"
                                            '<link href="x.css" rel="stylesheet">\n{% endmacro %}\n'
                                            "{% macro body_post() %}\n<body class=\"x\">{% endmacro %}"),
        })
        self.assertEqual([p.url.replace(SITE, "") for p in pages], ["/"])


# ============================================================================
# test_corpus_generators.py
#
# Второй прогон по чужим сайтам: двенадцать сборок на генераторах, которых
# пакет ещё не видел — Hugo, Docusaurus с i18n, VitePress, Hexo, Pelican,
# Gatsby, Nuxt, Eleventy, pkgdown, Docsify, Next.js.
#
# Около пятнадцати тысяч находок, в основном критичных, давали шесть причин.
# Каждая повторилась бы на любом сайте того же генератора:
#
# * hreflang и содержимое оценивались на страницах, которых в индексе не будет:
#   печатные копии Hugo (`index.print.html`, canonical на основную), старые
#   версии документации Docusaurus (noindex);
# * одно решение закрыть страницу давало две критичные находки — noindex и
#   canonical-elsewhere, — а закрытый раздел из четырёх тысяч страниц давал
#   восемь тысяч;
# * `index.source.md` рядом с каждой страницей Hugo считался страницей;
# * одна кривая ссылка `https://x.org][1` роняла прогон на 47 тысяч страниц;
# * плоский `filter.html` без canonical попадал в отчёт и sitemap как
#   `/filter/` — на GitHub Pages это 404;
# * `same-opening` срабатывал на баннере и меню сайта без `<main>`.
# ============================================================================


SITE_CORPUSGENERATORS = "https://ex.com"
WORDS = ("Regional guides explain how the service works in each city, what it costs, "
         "which documents are needed, how long processing takes and where to apply.")


def text(n):
    return " ".join(f"{WORDS} Section {n} part {i}." for i in range(6))


class Site(unittest.TestCase):
    def build(self, files):
        root = tempfile.mkdtemp(prefix="indexgap-gen-")
        self.addCleanup(shutil.rmtree, root, True)
        for name, body in files.items():
            path = os.path.join(root, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(body)
        self.root = root
        pages, self.problems = core.load_pages(root, SITE_CORPUSGENERATORS)[:2]
        return pages

    def issues(self, pages):
        return checks.run_all(pages, SITE_CORPUSGENERATORS + "/")["issues"]

    def on(self, issues, url, code=None):
        return [i for i in issues if i[1] == SITE_CORPUSGENERATORS + url and (code is None or i[2] == code)]


def page(title, body, head="", lang="en", main=True):
    inner = f"<main>{body}</main>" if main else body
    return (f"<!doctype html><html lang=\"{lang}\"><head><title>{title}</title>"
            f"<meta name=\"description\" content=\"{title} — a regional guide\">{head}</head>"
            f"<body>{inner}</body></html>")


def alternates(path):
    return "".join(f'<link rel="alternate" hreflang="{code}" href="{SITE_CORPUSGENERATORS}/{code}/{path}">'
                   for code in ("en", "fr"))


class PrintCopies(Site):
    """Hugo: печатная копия с canonical на основную страницу и тем же hreflang."""

    def site(self):
        files = {"index.html": page("Home of the guides", f"<h1>Home</h1><p>{text(0)}</p>"
                                    '<a href="/en/a/">en</a> <a href="/fr/a/">fr</a>')}
        for code in ("en", "fr"):
            files[f"{code}/a/index.html"] = page(
                f"Guide A in {code} for every city", f"<h1>A</h1><p>{text(code)}</p>"
                f'<a href="/{code}/a/index.print.html">print</a> <a href="/">home</a>',
                head=f'<link rel="canonical" href="{SITE_CORPUSGENERATORS}/{code}/a/">' + alternates("a/"),
                lang=code)
            files[f"{code}/a/index.print.html"] = page(
                f"Guide A print {code}", "<h1>A</h1><p>short</p>",
                head=f'<link rel="canonical" href="{SITE_CORPUSGENERATORS}/{code}/a/">' + alternates("a/"),
                lang=code)
        return self.build(files)

    def test_no_hreflang_findings_on_a_canonicalised_copy(self):
        issues = self.issues(self.site())
        for code in ("en", "fr"):
            found = [i[2] for i in self.on(issues, f"/{code}/a/index.print/")
                     if i[2].startswith("hreflang-")]
            self.assertEqual(found, [], code)

    def test_no_content_findings_on_a_canonicalised_copy(self):
        issues = checks.drop_closed_noise(self.issues(self.site()), self.site())
        codes = {i[2] for i in self.on(issues, "/en/a/index.print/")}
        self.assertFalse(codes & {"thin", "no-answer", "title-short", "deep"}, codes)

    def test_the_copy_is_consolidation_not_an_alarm(self):
        found = self.on(self.issues(self.site()), "/en/a/index.print/", "canonical-elsewhere")
        self.assertEqual([i[0] for i in found], ["info"])

    def test_a_translation_canonicalised_to_another_language_stays_critical(self):
        # apisix: /zh/comparisons/ → /comparisons/. Перевод выпадает из индекса.
        pages = self.build({
            "index.html": page("Home of the guides", f"<h1>Home</h1><p>{text(0)}</p>"
                               '<a href="/zh/c/">zh</a> <a href="/c/">en</a>'),
            "c/index.html": page("Comparison of the gateways", f"<h1>C</h1><p>{text(1)}</p>"),
            "zh/c/index.html": page("网关对比", f"<h1>C</h1><p>{text(2)}</p>", lang="zh",
                                    head=f'<link rel="canonical" href="{SITE_CORPUSGENERATORS}/c/">'),
        })
        found = self.on(self.issues(pages), "/zh/c/", "canonical-elsewhere")
        self.assertEqual([i[0] for i in found], ["critical"])


class ClosedSections(Site):
    def site(self, closed=25, open_=10):
        files = {"index.html": page("Home of the docs", f"<h1>Home</h1><p>{text(0)}</p>"
                                    + "".join(f'<a href="/docs/v1/p{n}/">v1 {n}</a> '
                                              f'<a href="/docs/p{n}/">p{n}</a> '
                                              for n in range(max(closed, open_))))}
        for n in range(closed):
            files[f"docs/v1/p{n}/index.html"] = page(
                f"Old version page {n} of the docs", f"<h1>P{n}</h1><p>{text(n)}</p>",
                head='<meta name="robots" content="noindex">'
                     f'<link rel="canonical" href="{SITE_CORPUSGENERATORS}/docs/p{n}/">')
        for n in range(max(closed, open_)):
            files[f"docs/p{n}/index.html"] = page(f"Current page {n} of the docs",
                                                  f"<h1>P{n}</h1><p>{text(n + 100)}</p>")
        return self.build(files)

    def test_one_decision_is_one_finding(self):
        issues = self.issues(self.site())
        codes = [i[2] for i in self.on(issues, "/docs/v1/p3/")]
        self.assertIn("noindex", codes)
        self.assertNotIn("canonical-elsewhere", codes)

    def test_a_closed_section_is_a_note_not_hundreds_of_criticals(self):
        result = checks.run_all(self.site(), SITE_CORPUSGENERATORS + "/")
        levels = {i[0] for i in result["issues"] if i[2] == "noindex"}
        self.assertEqual(levels, {"info"})
        self.assertTrue(any("/docs/v1/" in n for n in result["notes"]), result["notes"])

    def test_a_single_closed_page_is_still_critical(self):
        issues = self.issues(self.site(closed=1))
        self.assertEqual([i[0] for i in issues if i[2] == "noindex"], ["critical"])


class BuiltMarkdown(Site):
    def test_hugo_source_copies_are_not_pages(self):
        pages = self.build({
            "index.html": page("Home of the notes", f"<h1>Home</h1><p>{text(0)}</p>"
                               '<a href="/notes/">notes</a>'),
            "notes/index.html": page("Notes of the project", f"<h1>Notes</h1><p>{text(1)}</p>"),
            "notes/index.source.md": '+++\ntitle = "Notes"\n+++\nShort raw source.\n',
        })
        self.assertEqual(sorted(p.url for p in pages), [SITE_CORPUSGENERATORS + "/", SITE_CORPUSGENERATORS + "/notes/"])
        self.assertTrue(any("index.source.md" in p for p in self.problems), self.problems)

    def test_markdown_in_an_underscore_asset_directory(self):
        pages = self.build({
            "index.html": page("Home of the docs", f"<h1>Home</h1><p>{text(0)}</p>"),
            "_media/example-with-yaml.md": "---\nauthor: x\n---\nOne sentence.\n",
        })
        self.assertEqual([p.url for p in pages], [SITE_CORPUSGENERATORS + "/"])

    def test_markdown_sources_without_html_are_still_pages(self):
        pages = self.build({
            "index.md": "---\ntitle: Home\n---\n# Home\n\n" + text(0),
            "guide.md": "---\ntitle: Guide\n---\n# Guide\n\n" + text(1),
        })
        self.assertEqual(len(pages), 2)


class BadHref(Site):
    def test_a_broken_link_does_not_kill_the_run(self):
        pages = self.build({
            "index.html": page("Home page title for the test",
                               f"<h1>Home</h1><p>{text(0)}</p>"
                               '<a href="https://example.org][1">x</a> <a href="/a/">a</a>'
                               '<a href="http://[::1">y</a>',
                               head='<link rel="canonical" href="http://[bad">'),
            "a/index.html": page("Page A of the test site", f"<h1>A</h1><p>{text(1)}</p>"
                                 '<a href="/">home</a>'),
        })
        self.assertEqual(len(pages), 2)
        self.issues(pages)
        # 3.9 такой адрес не отвергает, 3.12+ бросает ValueError — падать нельзя нигде.
        core.url_key("https://example.org][1")


class FlatFiles(Site):
    def test_a_flat_file_linked_as_html_keeps_its_html_address(self):
        pages = self.build({
            "index.html": page("Reference index", f"<h1>Ref</h1><p>{text(0)}</p>"
                               '<a href="reference/filter.html">filter</a>'),
            "reference/filter.html": page("Filter rows of a table", f"<h1>filter</h1><p>{text(1)}</p>"
                                          '<a href="../index.html">home</a>'),
        })
        urls = sorted(p.url for p in pages)
        self.assertIn(SITE_CORPUSGENERATORS + "/reference/filter.html", urls)

    def test_a_flat_file_linked_without_extension_keeps_that_form(self):
        # Next.js export: out/about.html, ссылки /about.
        pages = self.build({
            "index.html": page("Home of the site", f"<h1>Home</h1><p>{text(0)}</p>"
                               '<a href="/about">about</a>'),
            "about.html": page("About the company", f"<h1>About</h1><p>{text(1)}</p>"
                               '<a href="/">home</a>'),
        })
        self.assertIn(SITE_CORPUSGENERATORS + "/about", [p.url for p in pages])

    def test_an_unlinked_flat_file_gets_the_form_that_works_everywhere(self):
        pages = self.build({
            "index.html": page("Home of the site", f"<h1>Home</h1><p>{text(0)}</p>"),
            "chapter_1.html": page("Chapter one of the book", f"<h1>One</h1><p>{text(1)}</p>"),
        })
        self.assertIn(SITE_CORPUSGENERATORS + "/chapter_1.html", [p.url for p in pages])

    def test_a_self_canonical_still_decides(self):
        pages = self.build({
            "index.html": page("Home of the site", f"<h1>Home</h1><p>{text(0)}</p>"
                               '<a href="/about.html">about</a>'),
            "about.html": page("About the company", f"<h1>About</h1><p>{text(1)}</p>",
                               head=f'<link rel="canonical" href="{SITE_CORPUSGENERATORS}/about/">'),
        })
        self.assertIn(SITE_CORPUSGENERATORS + "/about/", [p.url for p in pages])

    def test_directory_pages_are_unchanged(self):
        pages = self.build({
            "index.html": page("Home of the site", f"<h1>Home</h1><p>{text(0)}</p>"
                               '<a href="/guide/">guide</a>'),
            "guide/index.html": page("Guide to the city", f"<h1>Guide</h1><p>{text(1)}</p>"),
        })
        self.assertIn(SITE_CORPUSGENERATORS + "/guide/", [p.url for p in pages])


class Hints(Site):
    def test_links_without_the_base_path_are_named_as_such(self):
        # Eleventy без pathPrefix: сайт под /data/, ссылки от корня домена.
        files = {"index.html": page("Home of the data", f"<h1>Home</h1><p>{text(0)}</p>"
                                    '<a href="/oss/">oss</a> <a href="/attack/x/">x</a>')}
        files["oss/index.html"] = page("Open source list", f"<h1>OSS</h1><p>{text(1)}</p>"
                                       '<a href="/attack/x/">x</a>')
        for n, name in enumerate(("x", "y", "z", "w")):
            files[f"attack/{name}/index.html"] = page(
                f"Attack {name} described", f"<h1>{name}</h1><p>{text(n + 2)}</p>"
                '<a href="/oss/">oss</a> <a href="/attack/x/">x</a> <a href="/attack/y/">y</a>')
        root = tempfile.mkdtemp(prefix="indexgap-gen-")
        self.addCleanup(shutil.rmtree, root, True)
        for name, body in files.items():
            path = os.path.join(root, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(body)
        pages = core.load_pages(root, SITE_CORPUSGENERATORS + "/data/")[0]
        notes = checks.run_all(pages, SITE_CORPUSGENERATORS + "/data/")["notes"]
        self.assertTrue(any("/data" in n and "404" in n for n in notes), notes)


class SameOpening(Site):
    def test_banner_and_menu_without_main_are_not_the_opening(self):
        banner = ('<div class="notice">A thank you to everyone who makes this possible: '
                  '<a href="/thanks.html">Read More</a></div><header><nav>'
                  '<a href="/">Start</a> <a href="/p1.html">Events</a> '
                  '<a href="/p2.html">Tags</a> <a href="/p3.html">Speakers</a></nav></header>')
        files = {f"p{n}.html": page(f"Talk number {n} at the conference",
                                    banner + f"<h1>Talk {n}</h1><p>Speaker {n} talks about "
                                    f"topic {n * 7} with examples {n * 3}. {text(n)}</p>",
                                    main=False)
                 for n in range(10)}
        pages = self.build(files)
        issues = content.check_template_seams(pages)["issues"]
        self.assertEqual([i for i in issues if i[2] == "same-opening"], [])


# ============================================================================
# test_corpus_r4.py
#
# Пятнадцать чужих сайтов, которых пакет раньше не видел: ложные тревоги.
#
# * перевод с тем же title — не дубль: `/de/` и `/fr/` не соперничают;
# * `TODO:` в атрибуте `data-code` кнопки «копировать» — не текст страницы;
# * `opt_*()` и `if ()` в заголовках справочника — не пустое место шаблона.
# ============================================================================


TEXT_CORPUSR4 = ("Plumbers fix leaks, unclog drains and install water heaters. Most visits take "
        "under two hours, and every job comes with a written quote first. ") * 3


def html_corpusr4(title, body="", lang="en", h2=""):
    return (f'<!doctype html><html lang="{lang}"><head><title>{title}</title>'
            '<meta name="description" content="Same description in every language here">'
            f'</head><body><main><h1>{title}</h1>{h2}<p>{TEXT_CORPUSR4}</p>{body}</main></body></html>')


class Corpus(unittest.TestCase):
    def build(self, files):
        root = tempfile.mkdtemp(prefix="indexgap-corpus4-")
        self.addCleanup(shutil.rmtree, root, True)
        for name, text in files.items():
            path = os.path.join(root, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        return core.load_pages(root, SITE)[0]

    def test_translations_share_a_title_without_competing(self):
        pages = self.build({"de/index.html": html_corpusr4("Congo", lang="de"),
                            "fr/index.html": html_corpusr4("Congo", lang="fr"),
                            "en/a/index.html": html_corpusr4("Same title", lang="en"),
                            "en/b/index.html": html_corpusr4("Same title", lang="en")})
        found = {(i[1], i[2]) for i in checks.technical_issues(pages)}
        self.assertNotIn((SITE + "/de/", "duplicate-title"), found)
        self.assertIn((SITE + "/en/a/", "duplicate-title"), found)
        self.assertNotIn((SITE + "/de/", "duplicate-description"), found)

    def test_a_todo_inside_an_attribute_is_not_text(self):
        body = ('<div class="copy"><button data-code="// TODO: handle errors\\nfetch()">'
                'Copy</button></div>')
        pages = self.build({"index.html": html_corpusr4("Fetch guide", body)})
        self.assertEqual([i for i in content.check_brief(pages) if i[2] == "brief-left"], [])
        pages = self.build({"index.html": html_corpusr4("Fetch guide", "<p>TODO: write this</p>")})
        self.assertTrue([i for i in content.check_brief(pages) if i[2] == "brief-left"])

    def test_reference_headings_are_not_empty_slots(self):
        for h2 in ("<h2>opt_*()</h2>", "<h2>if ()</h2>", "<h2>| - bitwise OR</h2>"):
            with self.subTest(h2=h2):
                pages = self.build({"index.html": html_corpusr4("Reference", "<pre>x | y</pre>", h2=h2)})
                self.assertEqual(content.check_slots(pages), [])

    def test_links_to_the_site_under_another_host_are_named(self):
        # ryan-han.com: CNAME, а все ссылки — на integerous.github.io.
        files = {"index.html": html_corpusr4("Home", "".join(
            f'<a href="http://old.github.io/p{i}/">p{i}</a>' for i in range(8)))}
        for i in range(8):
            files[f"p{i}/index.html"] = html_corpusr4(f"Post number {i}",
                                             '<a href="http://old.github.io/">home</a>')
        pages = self.build(files)
        notes = checks.run_all(pages, SITE + "/")["notes"]
        self.assertTrue(any("old.github.io" in n for n in notes), notes)

    def test_pages_closed_by_the_generator_are_not_an_alarm(self):
        closed = ('<!doctype html><html><head><title>{0}</title>'
                  '<meta name="robots" content="noindex"></head><body><p>x</p></body></html>')
        pages = self.build({"print.html": closed.format("Print"),
                            "search/index.html": closed.format("Search"),
                            "guide/index.html": closed.format("Guide")})
        levels = {i[1]: i[0] for i in checks.technical_issues(pages) if i[2] == "noindex"}
        self.assertEqual(levels[SITE + "/guide/"], "critical")
        self.assertEqual(levels[SITE + "/search/"], "info")
        self.assertEqual({lvl for url, lvl in levels.items() if "print" in url}, {"info"})


class Years(unittest.TestCase):
    def test_a_version_in_a_product_name_is_not_a_date(self):
        for title in ("ES2017 async functions", "SQL Server 2019 setup",
                      "Office 2016 shortcuts", "ECMAScript 2015 modules"):
            with self.subTest(title=title):
                self.assertEqual(signals._past_years(title, 2026), set())
        self.assertEqual(signals._past_years("Best plumbers 2019", 2026), {2019})


# ============================================================================
# test_133_content_quality.py
#
# Проверки содержания на размеченном корпусе: пятнадцать языков, сотни случаев.
#
# Язык, правила текста, сверка фактов и следы сгенерированного текста — ядро
# пакета, и ошибаются в них и машины, и люди. Здесь каждая проверка получает
# случаи, на которых обязана сработать (ответ модели, поле шаблона, кракозябры,
# латинская «c» в русском слове, транспонированные цифры цены, чужая валюта,
# не та дата), и случаи, на которых обязана промолчать: чистый текст, законные
# повторы, цитаты, таблицы, числа в местных записях (`1 234,5`, `1.234,5`,
# `١٢٣٤`, `१,२३४`, `１２３４`), даты в местном формате.
#
# Корпус — `tests/content_corpus.py`. Страницы корпуса собираются в сайты и
# проходят настоящий `indexgap check` (через `api.check`), а не отдельные
# функции: так видно и то, что находку не съела сводка шаблона или фильтр.
# Провал называет случай: код, язык, ожидание и почему.
# ============================================================================


SITE_CONTENTQUALITY133 = "https://lumenly.example"
FACT_CODES = {"unsupported-number", "check-by-eye"}


def _page(case, alternates="") -> str:
    description = case.description or case.title
    return (f'<!doctype html><html lang="{case.html_lang}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width">'
            f'<title>{htmlmod.escape(case.title, quote=False)}</title>'
            f'<meta name="description" content="{htmlmod.escape(description)}">{alternates}</head>'
            f'<body><main><h1>{htmlmod.escape(case.h1, quote=False)}</h1>{case.body}'
            f'</main></body></html>')


def run_site(cases: list) -> dict:
    """Сайт из случаев, прогон `indexgap check`: {адрес: {коды}}."""
    root = tempfile.mkdtemp(prefix="indexgap-cq-")
    try:
        links = "".join(f'<li><a href="/{c.cid}/">{c.cid}</a></li>' for c in cases)
        with open(os.path.join(root, "index.html"), "w", encoding="utf-8") as fh:
            fh.write('<!doctype html><html lang="en"><head><meta charset="utf-8">'
                     '<title>Lumenly lamps catalogue</title></head><body><main>'
                     f'<h1>Lumenly lamps</h1><ul>{links}</ul></main></body></html>')
        # Страницы группы с кодом hreflang — языковые версии друг друга.
        alternates = "".join(f'<link rel="alternate" hreflang="{c.hreflang}" href="{SITE_CONTENTQUALITY133}/{c.cid}/">'
                             for c in cases if c.hreflang)
        for case in cases:
            os.makedirs(os.path.join(root, case.cid))
            with open(os.path.join(root, case.cid, "index.html"), "w", encoding="utf-8") as fh:
                fh.write(_page(case, alternates if case.hreflang else ""))
        args = []
        rows = [c for c in cases if c.row is not None]
        if rows:
            columns = sorted({k for c in rows for k in c.row})
            path = os.path.join(root, "..", os.path.basename(root) + "-rows.csv")
            with open(path, "w", encoding="utf-8", newline="") as fh:
                writer = csv.DictWriter(fh, ["keyword", "slug"] + columns)
                writer.writeheader()
                for c in rows:
                    writer.writerow({"keyword": c.cid, "slug": c.cid, **c.row})
            args = ["--dataset", path]
        try:
            result = api.check(root, site=SITE_CONTENTQUALITY133, args=args)
        finally:
            if rows:
                os.remove(path)
    finally:
        shutil.rmtree(root, True)
    found = defaultdict(set)
    for issue in result["issues"]:
        found[issue["url"]].add(issue["code"])
    return found


_RESULTS = {}


def results() -> tuple:
    """(случаи, {cid: {коды}}) — сайты собираются один раз на весь прогон."""
    if not _RESULTS:
        cases = corpus.all_cases()
        groups = defaultdict(list)
        for case in cases:
            key = case.group or ("facts" if case.row is not None else "single")
            groups[key].append(case)
        codes = {}
        for key, members in sorted(groups.items()):
            found = run_site(members)
            for case in members:
                codes[case.cid] = found.get(f"{SITE_CONTENTQUALITY133}/{case.cid}/", set())
        _RESULTS["cases"], _RESULTS["codes"] = cases, codes
    return _RESULTS["cases"], _RESULTS["codes"]


def fired(case, codes: dict) -> bool:
    got = codes[case.cid]
    if case.code == "fact":
        return bool(got & FACT_CODES)
    return case.code in got


def rates(cases: list, codes: dict) -> dict:
    """{код: (случаев +, ложных пропусков, случаев −, ложных тревог)}."""
    out = defaultdict(lambda: [0, 0, 0, 0])
    for case in cases:
        hit = fired(case, codes)
        row = out[case.code]
        if case.expect:
            row[0] += 1
            row[1] += not hit
        else:
            row[2] += 1
            row[3] += hit
    return {code: tuple(v) for code, v in out.items()}


class CorpusShape(unittest.TestCase):
    """Корпус такой, как обещано: сотни случаев, десять языков и больше, обе стороны."""

    def test_size_and_languages(self):
        cases = corpus.all_cases()
        self.assertGreaterEqual(len(cases), 400)
        self.assertGreaterEqual(len({c.lang for c in cases}), 10)
        by_code = defaultdict(lambda: [0, 0])
        for case in cases:
            by_code[case.code][case.expect] += 1
        for code, (negative, positive) in by_code.items():
            with self.subTest(code=code):
                self.assertGreater(positive, 0)
                self.assertGreater(negative, 0)

    def test_ids_are_unique_and_names_are_made_up(self):
        cases = corpus.all_cases()
        self.assertEqual(len({c.cid for c in cases}), len(cases))
        for case in cases:
            self.assertNotIn(".com", case.body + case.title)

    def test_codes_are_registered(self):
        for code in {c.code for c in corpus.all_cases()} - {"fact"}:
            with self.subTest(code=code):
                self.assertIn(code, checks.CODE_WEIGHT)
                self.assertIn(code, report.CODE_HELP)
                self.assertIn(code, repair.FIX)
                self.assertTrue(findings.family_of(code))


class ContentQuality(unittest.TestCase):
    """Каждый случай корпуса — свой subTest: провал называет код, язык и причину."""

    @classmethod
    def setUpClass(cls):
        cls.cases, cls.codes = results()

    def check(self, code):
        cases = [c for c in self.cases if c.code == code]
        self.assertTrue(cases, code)
        for case in cases:
            with self.subTest(case=case.label()):
                got = sorted(self.codes[case.cid])
                if case.expect:
                    self.assertTrue(fired(case, self.codes), f"не сработало; на странице: {got}")
                else:
                    self.assertFalse(fired(case, self.codes), f"ложная тревога; на странице: {got}")

    def test_llm_leftover(self):
        self.check("llm-leftover")

    def test_unfilled_slot(self):
        self.check("unfilled-slot")

    def test_mojibake(self):
        self.check("mojibake")

    def test_mixed_script_word(self):
        self.check("mixed-script-word")

    def test_markdown_leftover(self):
        self.check("markdown-leftover")

    def test_title_h1_mismatch(self):
        self.check("title-h1-mismatch")

    def test_lang_script_mismatch(self):
        self.check("lang-script-mismatch")

    def test_lang_text_mismatch(self):
        self.check("lang-text-mismatch")

    def test_answer_preamble(self):
        self.check("answer-preamble")

    def test_img_alt_filler(self):
        self.check("img-alt-filler")

    def test_broken_link(self):
        self.check("broken-link")

    def test_facts_against_the_dataset(self):
        self.check("fact")

    def test_same_opening(self):
        self.check("same-opening")

    def test_thin(self):
        self.check("thin")

    def test_template_skeleton(self):
        self.check("template-skeleton")

    def test_fact_drift_between_translations(self):
        self.check("fact-drift")

    def test_hreflang_lang_mismatch(self):
        self.check("hreflang-lang-mismatch")

    def test_no_check_has_false_alarms_or_misses(self):
        # Сводка по всем кодам сразу: ни одной ложной тревоги и ни одного пропуска.
        table = rates(self.cases, self.codes)
        bad = {code: r for code, r in table.items() if r[1] or r[3]}
        self.assertEqual(bad, {})


if __name__ == "__main__":
    unittest.main()
