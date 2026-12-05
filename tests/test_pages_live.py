# -*- coding: utf-8 -*-
"""
Живые сайты: регрессии, найденные на настоящих проектах и при калибровке.

Собрано из:
- test_126_weak_spots.py — 1.26: три слабых места, которые показала сверка на живом многоязычном каталоге.
- test_129_merge.py — Регрессии, найденные при сведении веток 1.29 и калибровке на большой сборке.
- test_live.py — Регрессии, найденные на живых проектах, а не на фикстурах.
- test_calibration_multilingual.py — Что нашёл прогон по живому многоязычному сайту (a live multilingual catalogue,
- test_recall.py — Полнота: дефекты программных сайтов, которые пакет пропускал молча.
"""

import io
import json
import os
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода
from helpers import write_index as write, write as write_calibrationmultilingual

from indexgap import checks, cli, content, core, aeo, crawlers, doctor, langid, signals


# ============================================================================
# test_126_weak_spots.py
#
# 1.26: три слабых места, которые показала сверка на живом многоязычном каталоге.
#
# * Next.js App Router кладёт robots.txt и sitemap.xml маршрутами: файл
#   `robots.txt.body` рядом с папкой `robots.txt/`. Их не находили — и без
#   sitemap каждая сознательно закрытая страница была критичной.
# * Закрытые целиком ветки раздела (одиннадцать стран по десять вопросов) — одно
#   правило шаблона, а не сто критичных noindex.
# * Шаблон, страницы которого стоят в двух процентах от порога дубля, молчал:
#   риск был размазан по сотне сведений «похожа».
# ============================================================================


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = os.path.join(ROOT, "examples", "demo-site")
SITE = "https://demo.example"


def run_check(folder, *extra):
    out = os.path.join(folder, "r.json")
    with mock.patch.object(sys, "stdout", io.StringIO()) as printed:
        cli.main(["check", folder, "--site", SITE, "--out", out, *extra])
    with open(out, encoding="utf-8") as fh:
        return json.load(fh), printed.getvalue()


class NextBuildFiles(unittest.TestCase):
    """Сборка Next.js: robots.txt/ и sitemap.xml/ — папки, ответ — в .body."""

    def setUp(self):
        self.dir = os.path.join(tempfile.mkdtemp(prefix="indexgap-126-"), "site")
        self.addCleanup(shutil.rmtree, os.path.dirname(self.dir), True)
        shutil.copytree(DEMO, self.dir)
        for name in ("robots.txt", "sitemap.xml"):
            path = os.path.join(self.dir, name)
            with open(path, encoding="utf-8") as fh:
                body = fh.read()
            os.remove(path)
            os.makedirs(os.path.join(self.dir, name))
            with open(os.path.join(self.dir, name, "route.js"), "w") as fh:
                fh.write("module.exports = {}")
            with open(path + ".body", "w", encoding="utf-8") as fh:
                fh.write(body)

    def closed_pages(self):
        pages = []
        for slug in sorted(os.listdir(os.path.join(self.dir, "rent"))):
            path = os.path.join(self.dir, "rent", slug, "index.html")
            if os.path.isfile(path):
                with open(path, encoding="utf-8") as fh:
                    if "noindex" in fh.read():
                        pages.append(slug)
        return pages

    def test_robots_body_is_found(self):
        args = SimpleNamespace(root=self.dir)
        self.assertTrue(cli._guess_robots(args).endswith("robots.txt.body"))
        report, _ = run_check(self.dir)
        self.assertNotIn("no-robots", {i["code"] for i in report["issues"]})

    def test_noindex_off_the_build_sitemap_is_a_decision(self):
        closed = self.closed_pages()
        self.assertTrue(closed, "the demo has a noindex page")
        listed = os.path.join(self.dir, "sitemap.xml.body")
        with open(listed, encoding="utf-8") as fh:
            xml = fh.read()
        for slug in closed:
            xml = xml.replace(f"<url><loc>{SITE}/rent/{slug}/</loc></url>", "")
        with open(listed, "w", encoding="utf-8") as fh:
            fh.write(xml)
        report, printed = run_check(self.dir)
        levels = {i["level"] for i in report["issues"] if i["code"] == "noindex"}
        self.assertEqual(levels, {"info"})
        self.assertIn("sitemap.xml", printed + json.dumps(report["notes"], ensure_ascii=False))

    def test_a_listed_noindex_page_stays_critical(self):
        closed = self.closed_pages()
        listed = os.path.join(self.dir, "sitemap.xml.body")
        with open(listed, encoding="utf-8") as fh:
            xml = fh.read()
        extra = "".join(f"<url><loc>{SITE}/rent/{slug}/</loc></url>" for slug in closed
                        if f"/rent/{slug}/" not in xml)
        with open(listed, "w", encoding="utf-8") as fh:
            fh.write(xml.replace("</urlset>", extra + "</urlset>"))
        report, _ = run_check(self.dir)
        levels = {i["level"] for i in report["issues"] if i["code"] == "noindex"}
        self.assertEqual(levels, {"critical"})

    def test_a_sitemap_index_in_the_build_is_not_fetched(self):
        with open(os.path.join(self.dir, "sitemap.xml.body"), "w", encoding="utf-8") as fh:
            fh.write('<?xml version="1.0"?><sitemapindex><sitemap><loc>'
                     'https://demo.example/s1.xml</loc></sitemap></sitemapindex>')
        self.assertEqual(cli._build_sitemap_urls(SimpleNamespace(root=self.dir)), [])


def page(url):
    return SimpleNamespace(url=url)


class ClosedGroups(unittest.TestCase):
    INTENTS = ["fees", "documents", "status", "photo", "timing"]

    def catalogue(self, closed_countries, open_countries=12):
        pages, issues = [], []
        names = [f"c{n:02d}" for n in range(len(closed_countries) + open_countries)]
        closed = set(names[:len(closed_countries)])
        for name in names:
            for intent in self.INTENTS:
                url = f"{SITE}/en/visa/{name}/{intent}/"
                pages.append(page(url))
                if name in closed:
                    issues.append(("critical", url, "noindex", "closed"))
        return pages, issues

    def test_closed_branches_are_one_finding(self):
        pages, issues = self.catalogue(range(5))
        out = checks.collapse_closed_groups(issues, pages)
        group = [i for i in out if i[2] == "noindex-group"]
        self.assertEqual(len(group), 1)
        self.assertEqual(group[0][0], "critical")
        self.assertEqual(group[0][1], "/en/visa/")
        self.assertEqual(len(group[0][3].subject), 25)
        self.assertEqual({i[0] for i in out if i[2] == "noindex"}, {"info"})

    def test_too_few_branches_stay_as_they_were(self):
        pages, issues = self.catalogue(range(2))
        self.assertEqual(checks.collapse_closed_groups(issues, pages), issues)

    def test_a_mostly_closed_section_is_not_a_group(self):
        """Закрыта большая часть веток — это раздел, его ведёт _closed_sections."""
        pages, issues = self.catalogue(range(8), open_countries=4)
        out = checks.collapse_closed_groups(issues, pages)
        self.assertFalse([i for i in out if i[2] == "noindex-group"])

    def test_a_sitemap_without_them_lowers_the_group(self):
        pages, issues = self.catalogue(range(5))
        out = checks.collapse_closed_groups(issues, pages)
        listed = [p.url for p in pages if "/c00/" not in p.url and "/c01/" not in p.url
                  and "/c02/" not in p.url and "/c03/" not in p.url and "/c04/" not in p.url]
        lowered = checks.closed_off_map(out, listed)
        self.assertEqual([i[0] for i in lowered if i[2] == "noindex-group"], ["info"])
        # Одна закрытая ветка в sitemap — противоречие: находка остаётся критичной.
        kept = checks.closed_off_map(out, listed + [f"{SITE}/en/visa/c00/fees/"])
        self.assertEqual([i[0] for i in kept if i[2] == "noindex-group"], ["critical"])


class DuplicateRisk(unittest.TestCase):
    def pairs(self, n, j, pattern="/en/visa/{}/fees/"):
        urls = [SITE + pattern.format(f"c{i}") for i in range(n)]
        return [(page(a), page(b), j) for a, b in zip(urls, urls[1:])]

    def test_a_template_at_the_threshold_is_one_warning(self):
        found = checks.duplicate_risk(self.pairs(6, 0.78), checks.CONFIG)
        self.assertEqual([(i[0], i[1], i[2]) for i in found],
                         [("warning", "/en/visa/*/fees/", "duplicate-risk")])
        self.assertEqual(len(found[0][3].subject), 6)
        self.assertIn("78%", found[0][3])

    def test_a_value_just_below_is_not_rounded_up(self):
        found = checks.duplicate_risk(self.pairs(6, 0.799), checks.CONFIG)
        self.assertIn("79%", found[0][3])
        self.assertNotIn("до 80%", found[0][3])

    def test_far_from_the_threshold_or_few_pages_is_quiet(self):
        self.assertEqual(checks.duplicate_risk(self.pairs(6, 0.70), checks.CONFIG), [])
        self.assertEqual(checks.duplicate_risk(self.pairs(4, 0.78), checks.CONFIG), [])

    def test_pages_of_different_templates_are_not_one_slot(self):
        self.assertEqual(checks._slot_pattern(SITE + "/en/a/fees/", SITE + "/en/b/fees/"),
                         "/en/*/fees/")
        self.assertEqual(checks._slot_pattern(SITE + "/en/a/fees/", SITE + "/en/b/status/"), "")
        self.assertEqual(checks._slot_pattern(SITE + "/en/a/", SITE + "/en/a/fees/"), "")

    def test_pages_already_over_the_threshold_are_counted_apart(self):
        pairs = self.pairs(6, 0.78) + [(page(SITE + "/en/visa/x/fees/"),
                                        page(SITE + "/en/visa/y/fees/"), 0.85)]
        found = checks.duplicate_risk(pairs, checks.CONFIG)
        self.assertIn("2 страниц(ы) этого шаблона порог уже перешли", found[0][3])
        self.assertEqual(len(found[0][3].subject), 6)


def doc(lang, head="", body="", words="text"):
    return (f'<!doctype html><html lang="{lang}"><head><title>{lang} page</title>{head}'
            f'</head><body><h1>{lang}</h1><p>{words}</p>{body}</body></html>')


class HreflangExactAndHead(unittest.TestCase):
    """Ответная ссылка — точный адрес; hreflang в <body> не считается."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-126h-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def links(self, en, de):
        return (f'<link rel="alternate" hreflang="en" href="{en}">'
                f'<link rel="alternate" hreflang="de" href="{de}">')

    def run_site(self):
        report, _ = run_check(self.dir, "--no-content")
        return [i for i in report["issues"] if i["code"].startswith("hreflang")]

    def test_a_return_link_to_the_http_variant_is_one_way(self):
        good = self.links(SITE + "/en/a/", SITE + "/de/a/")
        for city in ("b", "c"):
            write(self.dir, f"en/{city}", doc("en", self.links(SITE + f"/en/{city}/", SITE + f"/de/{city}/")))
            write(self.dir, f"de/{city}", doc("de", self.links(SITE + f"/en/{city}/", SITE + f"/de/{city}/")))
        write(self.dir, "en/a", doc("en", good))
        write(self.dir, "de/a", doc("de", self.links("http://demo.example/en/a/", SITE + "/de/a/")))
        found = self.run_site()
        returns = [i for i in found if i["code"] == "hreflang-no-return"]
        self.assertEqual([i["url"] for i in returns], [SITE + "/en/a/"])
        self.assertIn("http://demo.example/en/a/", returns[0]["message"])

    def test_the_sites_own_host_is_the_reference_not_site_flag(self):
        """Сайт везде пишет www.: это его адрес, и находок нет."""
        www = "https://www.demo.example"
        for city in ("a", "b", "c"):
            write(self.dir, f"en/{city}", doc("en", self.links(www + f"/en/{city}/", www + f"/de/{city}/")))
            write(self.dir, f"de/{city}", doc("de", self.links(www + f"/en/{city}/", www + f"/de/{city}/")))
        self.assertFalse([i for i in self.run_site() if i["code"] == "hreflang-no-return"])

    def test_links_in_body_do_not_count(self):
        for city in ("a", "b"):
            write(self.dir, f"en/{city}", doc("en", self.links(SITE + f"/en/{city}/", SITE + f"/de/{city}/")))
            body = city == "a"
            links = self.links(SITE + f"/en/{city}/", SITE + f"/de/{city}/")
            write(self.dir, f"de/{city}", doc("de", "" if body else links, links if body else ""))
        found = self.run_site()
        self.assertEqual([i["url"] for i in found if i["code"] == "hreflang-in-body"], [SITE + "/de/a/"])
        self.assertIn(SITE + "/en/a/", [i["url"] for i in found if i["code"] == "hreflang-no-return"])
        self.assertNotIn(SITE + "/de/a/", [i["url"] for i in found if i["code"] == "hreflang-missing"])


class SeamsPerSection(unittest.TestCase):
    """Двадцать одинаковых страниц раздела не прячутся за блогом рядом."""

    def build(self, guides):
        folder = tempfile.mkdtemp(prefix="indexgap-126s-")
        self.addCleanup(shutil.rmtree, folder, True)
        heads = ["What it costs", "Where to look", "How long it takes", "Who to call", "What to bring"]
        opening = ("Renting a flat here starts with the same short checklist that every "
                   "tenant should read before signing anything at all.")
        for n in range(20):
            body = "".join(f"<h2>{h}</h2><p>Text {n} about {h.lower()} here.</p>" for h in heads)
            write(folder, f"rent/city{n}", doc("en", body=body, words=opening))
        for n in range(guides):
            body = (f"<h2>Guide {n} part one</h2><p>Own words {n} for the first part.</p>"
                    f"<h2>Guide {n} part two</h2><p>More own words {n} for this guide.</p>")
            write(folder, f"guides/g{n}", doc("en", body=body,
                                              words=f"Guide number {n} opens with its own sentence about topic {n} today."))
        return folder

    def codes(self, folder):
        report, _ = run_check(folder, "--no-aeo")
        return {i["code"] for i in report["issues"]}

    def test_a_blog_beside_the_template_does_not_hide_it(self):
        for guides in (0, 20, 70):
            with self.subTest(guides=guides):
                found = self.codes(self.build(guides))
                self.assertIn("template-skeleton", found)
                self.assertIn("same-opening", found)

    def test_a_few_pages_in_a_section_are_not_a_template(self):
        folder = tempfile.mkdtemp(prefix="indexgap-126s2-")
        self.addCleanup(shutil.rmtree, folder, True)
        for n in range(4):
            write(folder, f"team/p{n}", doc("en", body="<h2>About</h2><p>a</p><h2>Contact</h2><p>b</p>",
                                            words=f"Person {n}"))
        for n in range(30):
            write(folder, f"blog/b{n}", doc("en", body=f"<h2>Topic {n}</h2><p>x {n}</p><h2>Notes {n}</h2><p>y</p>",
                                            words=f"Post {n}"))
        self.assertNotIn("template-skeleton", self.codes(folder))


class ArgparseInRussian(unittest.TestCase):
    def output(self, lang, argv):
        from indexgap import i18n
        before = i18n.get_lang()
        i18n.set_lang(lang)
        self.addCleanup(i18n.set_lang, before)
        from indexgap import argparse_ru
        argparse_ru.install()
        err = io.StringIO()
        with mock.patch.object(sys, "stderr", err), mock.patch.object(sys, "stdout", io.StringIO()) as out:
            with self.assertRaises(SystemExit):
                cli.build_parser().parse_args(argv)
        return err.getvalue() + out.getvalue()

    def test_errors_and_help_are_russian(self):
        self.assertIn("ошибка", self.output("ru", ["nosuch"]))
        self.assertIn("показать эту справку", self.output("ru", ["check", "--help"]))

    def test_english_stays_english(self):
        text = self.output("en", ["nosuch"])
        self.assertIn("error", text)
        self.assertNotIn("ошибка", text)


# ============================================================================
# test_129_merge.py
#
# Регрессии, найденные при сведении веток 1.29 и калибровке на большой сборке.
# ============================================================================


SITE_MERGE129 = "https://demo.example/"


def page_html(country, topic):
    title = f"How does {topic} work for {country.title()} passport holders?"
    crumbs = "".join(f'<li><a href="{href}">{name}</a><span aria-hidden="true">›</span></li>'
                     for href, name in (("/", "Home"), ("/visa/", "Visa"),
                                        (f"/visa/{country}/", country.title())))
    crumbs = (f'<nav aria-label="Breadcrumb"><ol>{crumbs}'
              f'<li><span aria-current="page">{title}</span></li></ol></nav>')
    return (f'<!doctype html><html lang="en"><head><title>{title}</title></head>'
            f'<body><main>{crumbs}<article><h1>{title}</h1>'
            f'<p>Every {country.title()} visa question about {topic} starts with the passport '
            f'and the visa route that the traveller actually uses.</p></article></main>'
            f'</body></html>')


class OneWordCrumbs(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-129-merge-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def load(self, country, topic):
        path = os.path.join(self.dir, f"{country}-{topic}.html")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(page_html(country, topic))
        return core.load_page(path, self.dir, SITE_MERGE129)

    def test_one_word_crumb_is_not_cut_out_of_the_text(self):
        # «Visa ›» и «Kazakhstan ›» — крошки из одного слова. Раньше они
        # вырезались из всего начала текста, и у страниц разных тем
        # оставалось одинаковое «начало».
        opening = content._opening(self.load("kazakhstan", "fees"))
        self.assertIn("visa", opening[:12])
        self.assertIn("kazakhstan", opening[:12])

    def test_the_h1_crumb_keeps_the_marker(self):
        opening = content._opening(self.load("algeria", "transit"))
        start = opening.index("every")
        self.assertEqual(opening[start:start + 3], ["every", "algeria", "visa"])


class WideCount(unittest.TestCase):
    def test_cjk_description_names_its_real_length(self):
        from indexgap import checks
        self.assertEqual(checks._wide_note("plain text", 10), "")
        self.assertIn("4", checks._wide_note("短期赴新", 8))



class UnderscoreCode(unittest.TestCase):
    def test_an_underscore_code_is_the_same_language(self):
        from indexgap import hreflang
        self.assertTrue(hreflang._same_language("de_DE", "de"))
        self.assertTrue(hreflang._same_language("de-DE", "de"))
        self.assertFalse(hreflang._same_language("uk", "de"))
        self.assertFalse(hreflang._same_language("", "de"))



class OtherDrive(unittest.TestCase):
    def test_config_on_another_windows_drive_does_not_crash(self):
        import contextlib
        import io
        from unittest import mock
        from indexgap import cli

        def relpath(*_a, **_k):
            raise ValueError("path is on mount 'C:', start on mount 'D:'")
        buf = io.StringIO()
        with mock.patch.object(cli.os.path, "relpath", relpath), contextlib.redirect_stdout(buf):
            cli._describe_project({"_path": "/elsewhere/indexgap.json", "lang": "en"}, [])
        self.assertIn("indexgap.json", buf.getvalue())



class IsoDateTime(unittest.TestCase):
    def test_iso_datetime_is_not_a_quantity(self):
        self.assertEqual(content._generic_numbers_in("Doors open 2027-02-20T09:00 sharp."), {})
        self.assertEqual(content._generic_numbers_in("Starts 2027-02-20T09:00:00Z online"), {})
        self.assertEqual(content._generic_numbers_in("Deposit 3 months"), {"3": "months"})


# ============================================================================
# test_live.py
#
# Регрессии, найденные на живых проектах, а не на фикстурах.
#
# Прогон на шести настоящих сайтах (7 149 адресов из sitemap) дал одну находку,
# которую нельзя было получить на выдуманных данных: каталог недвижимости
# из 1 099 страниц целиком отдавался пустой JS-оболочкой. Пакет честно нашёл
# 1 099 `js-shell` — и вместе с ними 1 099 `low-uniqueness` и 1 098 `orphan`.
#
# Это не три беды, а одна. В HTML без текста нечего мерить и не по чему ходить,
# поэтому зависимые проверки на таких страницах не считаются, а вместо них
# пакет говорит вслух, сколько страниц оказались оболочками.
#
# Второй урок того же прогона: 1 099 страниц объявляли `canonical` на главную.
# Эта находка остаётся постраничной — она настоящая на каждой странице,
# и в сводке «чинить в этом порядке» и так схлопывается в одну строку.
# ============================================================================


SITE_LIVE = "https://example.com"


def shell_html(canonical=None, title="Каталог"):
    """Ровно то, чем оказался живой сайт: head есть, тела нет, скрипты есть."""
    link = f'<link rel="canonical" href="{canonical}">' if canonical else ""
    return (f'<!doctype html><html lang="en"><head><title>{title}</title>'
            f'<meta name="description" content="{"о" * 100}">{link}</head>'
            '<body><div id="root"></div>'
            '<script src="/a.js"></script><script src="/b.js"></script>'
            '<script src="/c.js"></script></body></html>')


def real_html(n, extra=""):
    body = " ".join(f"слово{n}{i}" for i in range(400))
    return (f'<!doctype html><html lang="ru"><head><title>Страница {n} про визы</title>'
            f'<meta name="description" content="{"описание страницы " * 5}">'
            f'</head><body><main><h1>Страница {n}</h1><p>{body}</p>{extra}</main>'
            '</body></html>')


class Fixture(unittest.TestCase):
    def pages(self, files):
        import shutil
        import tempfile
        root = tempfile.mkdtemp(prefix="indexgap-live-")
        self.addCleanup(shutil.rmtree, root, True)
        for rel, text in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        pages, _ = core.load_pages(root, SITE_LIVE)
        return pages

    def codes(self, result):
        return [i[2] for i in result["issues"]]


class TestShellCascade(Fixture):
    def test_shell_is_recognised(self):
        pages = self.pages({"a/index.html": shell_html()})
        self.assertTrue(checks.is_shell(pages[0]))

    def test_a_real_page_is_not_a_shell(self):
        pages = self.pages({"a/index.html": real_html(1)})
        self.assertFalse(checks.is_shell(pages[0]))

    def test_shell_is_reported_even_without_aeo(self):
        """Раньше `js-shell` жил только в aeo, и `check --no-aeo` о нём молчал."""
        pages = self.pages({f"p{i}/index.html": shell_html() for i in range(12)})
        result = checks.run_all(pages, home_url=SITE_LIVE + "/")
        self.assertEqual(self.codes(result).count("js-shell"), 12)

    def test_dependent_findings_are_not_repeated_on_shells(self):
        pages = self.pages({f"p{i}/index.html": shell_html() for i in range(12)})
        codes = self.codes(checks.run_all(pages, home_url=SITE_LIVE + "/"))
        for dependent in ("low-uniqueness", "orphan", "unreachable", "thin",
                          "near-duplicate", "similar", "no-h1", "deep"):
            self.assertNotIn(dependent, codes, dependent)

    def test_the_report_says_out_loud_how_many_shells_there_were(self):
        pages = self.pages({f"p{i}/index.html": shell_html() for i in range(12)})
        result = checks.run_all(pages, home_url=SITE_LIVE + "/")
        self.assertTrue(any("каркас" in n for n in result["notes"]), result["notes"])

    def test_real_pages_keep_their_findings_next_to_shells(self):
        files = {f"s{i}/index.html": shell_html() for i in range(6)}
        files["real/index.html"] = real_html(1)
        files["index.html"] = real_html(0, '<a href="/real/">дальше</a>')
        pages = self.pages(files)
        codes = self.codes(checks.run_all(pages, home_url=SITE_LIVE + "/"))
        self.assertIn("js-shell", codes)
        # Живая страница по-прежнему проверяется полностью.
        self.assertTrue(any(c not in ("js-shell", "source-note") for c in codes))

    def test_aeo_does_not_grade_an_empty_page(self):
        """Оболочку нельзя ругать за отсутствие прямого ответа: ответа нет нигде."""
        pages = self.pages({"a/index.html": shell_html()})
        codes = [i[2] for i in aeo.run(pages)["issues"]]
        self.assertNotIn("no-answer", codes)
        self.assertNotIn("preamble", codes)

    def test_amp_is_not_a_shell(self):
        page = self.pages({"a/index.html": shell_html().replace(
            '<html lang="en">', '<html amp lang="en">')})[0]
        self.assertFalse(checks.is_shell(page))


class TestCanonicalCollapse(Fixture):
    def test_canonical_to_the_home_page_is_reported_on_every_page(self):
        """
        1 098 страниц живого каталога указывали canonical на главную.
        Находка настоящая на каждой из них — схлопывать её нельзя,
        иначе исчезнет список того, что чинить.
        """
        files = {f"p{i}/index.html": real_html(i) for i in range(5)}
        files = {rel: text.replace("</head>",
                                   f'<link rel="canonical" href="{SITE_LIVE}/"></head>')
                 for rel, text in files.items()}
        pages = self.pages(files)
        codes = self.codes(checks.run_all(pages, home_url=SITE_LIVE + "/"))
        self.assertEqual(codes.count("canonical-elsewhere"), 5)


class TestDuplicateGroups(Fixture):
    """
    588 страниц с кодом `near-duplicate` на живом каталоге оказались 72 группами,
    в самой большой 24 страницы. «Переписать 588 страниц» — приговор,
    «развести 72 темы» — задача. Счёт групп должен звучать.
    """

    def test_clusters_join_pages_through_a_common_partner(self):
        groups = checks._clusters([("a", "b"), ("b", "c"), ("x", "y")])
        self.assertEqual([len(g) for g in groups], [3, 2])
        self.assertIn(["a", "b", "c"], groups)

    def test_group_count_is_said_out_loud(self):
        body = " ".join(f"общее{i}" for i in range(300))
        files = {}
        for i in range(6):
            files[f"p{i}/index.html"] = (
                f'<!doctype html><html lang="ru"><head><title>Виза в страну {i} — '
                f'полный разбор</title><meta name="description" content="'
                f'{"описание страницы про визу " * 4}"></head><body><main>'
                f'<h1>Виза {i}</h1><p>{body} страна{i}</p></main></body></html>')
        pages = self.pages(files)
        result = checks.run_all(pages, home_url=SITE_LIVE + "/")
        self.assertTrue(any("групп" in n for n in result["notes"]), result["notes"])


class TestAnchorsThatOnlyLookVague(Fixture):
    """
    На живом сайте виз `vague-anchor` сработал на 2 970 страницах из 2 970.
    Виноваты были переключатель языков («中文») и ссылка на соцсеть («VK»):
    короткие по знакам и совершенно информативные.
    """

    def test_cjk_anchor_is_not_vague(self):
        from indexgap import content
        page = self.pages({"a/index.html": real_html(
            1, '<a href="/zh/">中文</a>')})[0]
        codes = [i[2] for i in content.check_brief([page])]
        self.assertNotIn("vague-anchor", codes)

    def test_known_short_anchor_is_not_vague(self):
        from indexgap import content
        page = self.pages({"a/index.html": real_html(
            1, '<a href="/vk/">VK</a>')})[0]
        self.assertNotIn("vague-anchor", [i[2] for i in content.check_brief([page])])

    def test_a_really_vague_anchor_is_still_caught(self):
        from indexgap import content
        page = self.pages({"a/index.html": real_html(
            1, '<a href="/x/">тут</a>')})[0]
        self.assertIn("vague-anchor", [i[2] for i in content.check_brief([page])])


class TestTemplateWide(Fixture):
    def test_a_finding_on_every_page_is_named_a_template_property(self):
        issues = [("info", f"{SITE_LIVE}/p{i}/", "no-question-headings", "…")
                  for i in range(40)]
        notes = checks.template_wide(issues, 40)
        self.assertTrue(notes and "шаблон" in notes[0], notes)

    def test_duplicates_are_never_called_a_template_property(self):
        issues = [("critical", f"{SITE_LIVE}/p{i}/", "near-duplicate", "…")
                  for i in range(40)]
        self.assertEqual(checks.template_wide(issues, 40), [])

    def test_a_small_site_is_left_alone(self):
        issues = [("info", f"{SITE_LIVE}/p{i}/", "no-date", "…") for i in range(8)]
        self.assertEqual(checks.template_wide(issues, 8), [])


class TestLiveDistributions(unittest.TestCase):
    """
    Пороги профилей проверялись на шести живых сайтах. Здесь закреплено то,
    что из этого следует для значений по умолчанию, чтобы правка их не сдвинула
    молча.
    """

    def test_thin_threshold_is_below_what_real_catalogues_write(self):
        from indexgap.profiles import PROFILES
        # На живом каталоге виз пятый перцентиль длины основного текста — 464
        # слова. Порог 250 стоит ниже: он ловит настоящий провал, а не норму.
        self.assertLess(PROFILES["catalog"]["checks"]["thin_words"], 464)

    def test_duplicate_threshold_is_above_the_bulk_of_real_pairs(self):
        from indexgap.profiles import PROFILES
        # На том же каталоге 99-й перцентиль похожести пар — 0,42,
        # а максимум 0,92. Порог 0,80 отделяет хвост от нормы.
        self.assertGreater(PROFILES["catalog"]["checks"]["near_duplicate"], 0.42)
        self.assertLess(PROFILES["catalog"]["checks"]["near_duplicate"], 0.92)


# ============================================================================
# test_calibration_multilingual.py
#
# Что нашёл прогон по живому многоязычному сайту (a live multilingual catalogue,
# несколько тысяч страниц на десяти языках), и то, что сделано вслед за ним.
#
# Каждый тест — случай с того сайта или его прямое обобщение:
# вопросы без «?» на хинди, арабском и китайском; закрытые и убранные из
# sitemap страницы, которые числились критичными; адрес из sitemap, который
# отчёт показывал без `www`; журнал запросов Vercel, который разборщик логов
# не читал; языки одной письменности — индонезийский и малайский, арабский,
# фарси и урду.
# ============================================================================


SITE_CALIBRATIONMULTILINGUAL = "https://www.example.com"


class TestQuestionsInEveryLanguage(unittest.TestCase):
    QUESTIONS = [
        "Apa sebenarnya yang dilihat konsulat",           # ms, с сайта
        "दूतावास वास्तव में क्या देख रहा है",            # hi, слово в середине
        "أين ستقيم",                                 # ar, без ؟
        "您将住在哪里",                               # zh
        "领事馆实际在看什么",
        "কীভাবে আবেদন করবেন",                        # bn
        "Bagaimana cara mengisi formulir",           # id
        "Wie lange dauert das Visum",                # de
        "Cómo pedir la visa",                        # es
        "Сколько стоит виза",
        "ビザはどうやって申請しますか",
        "비자는 어떻게 신청하나요",
        "Tetapi bagaimana jika visa ditolak?",
    ]
    STATEMENTS = [
        "Jawaban singkat", "संक्षिप्त उत्तर", "تذكرة العودة أو المغادرة", "简短回答",
        "Submit within three days of arrival", "Tiket pulang atau tiket sambungan anda",
        "Come prepared", "من الهند إلى تايلاند", "Documents required", "Kemana saja",
    ]

    def test_questions_are_seen(self):
        for text in self.QUESTIONS:
            with self.subTest(text):
                self.assertTrue(aeo.QUESTION.search(text))

    def test_statements_are_not_questions(self):
        """«من» — и «кто», и «из»; «Come» — английский глагол, а не итальянское «как»."""
        for text in self.STATEMENTS:
            with self.subTest(text):
                self.assertFalse(aeo.QUESTION.search(text))


class TestLanguageId(unittest.TestCase):
    TEXTS = {
        "en": "The application is checked by the team and you will receive the result "
              "within three working days, so please keep your passport ready for the "
              "next step of the process and check the official notice.",
        "de": "Der Antrag wird vom Team geprüft und Sie erhalten das Ergebnis innerhalb "
              "von drei Werktagen, deshalb halten Sie bitte Ihren Reisepass für den "
              "nächsten Schritt bereit und prüfen Sie die Mitteilung.",
        "id": "Permohonan Anda akan diperiksa oleh tim kami dan Anda bisa periksa status "
              "di kantor karena formulir harus lengkap. Silakan siapkan paspor Anda "
              "setelah pembayaran selesai dan tunggu rincian dari tim.",
        "ms": "Permohonan anda akan disemak oleh pasukan kami dan anda boleh semak status "
              "di pejabat kerana borang perlu lengkap. Sila sediakan pasport anda selepas "
              "bayaran selesai dan tunggu butiran daripada pasukan.",
        "ar": "يجب على المسافر أن يتحقق من الشروط التي تحددها السلطات قبل السفر إلى "
              "تايلاند، كما يمكن أن يطلب منه تقديم ما يثبت الحجز في الفندق عند الوصول "
              "إلى نقطة التفتيش في المطار وهذا مهم.",
        "fa": "مسافر باید پیش از سفر به تایلند شرایط را بررسی کند و برای این کار "
              "می تواند از سایت رسمی استفاده کند. شما باید رزرو هتل و بلیط بازگشت را "
              "آماده داشته باشید تا در فرودگاه مشکلی نباشد.",
        "ur": "مسافر کو تایلند جانے سے پہلے شرائط کی جانچ کرنی چاہیے اور اس کے لیے "
              "سرکاری ویب سائٹ کا استعمال کیا جا سکتا ہے۔ آپ کو ہوٹل کی بکنگ اور واپسی "
              "کا ٹکٹ ساتھ رکھنا ہے تاکہ ایئرپورٹ پر کوئی مسئلہ نہ ہو۔",
        "hi": "यात्री को थाईलैंड जाने से पहले शर्तों की जांच करनी चाहिए और इसके लिए "
              "आप आधिकारिक वेबसाइट का उपयोग कर सकते हैं। आपको होटल की बुकिंग और वापसी "
              "का टिकट साथ में रखना है ताकि हवाई अड्डे पर कोई समस्या न हो।",
    }

    def test_each_language_is_named(self):
        for lang, text in self.TEXTS.items():
            with self.subTest(lang):
                self.assertEqual(langid.identify(text * 2)[0], lang)

    def test_indic_words_are_whole(self):
        """Знак гласной — отдельный символ: «रुपये» не должно резаться на «र», «प»."""
        self.assertIn("रुपये", langid.tokens("इस योजना की कीमत ३५०० रुपये है"))

    def test_too_little_text_is_no_verdict(self):
        self.assertEqual(langid.identify("Hello world")[0], "")

    def test_mismatch_only_for_known_languages(self):
        self.assertEqual(langid.mismatch("de-DE", self.TEXTS["en"] * 2), "en")
        self.assertEqual(langid.mismatch("de", self.TEXTS["de"] * 2), "")
        self.assertEqual(langid.mismatch("xx", self.TEXTS["en"] * 2), "")


class Pages(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-multi-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def page(self, rel, lang, body, head=""):
        write_calibrationmultilingual(os.path.join(self.dir, rel),
              f'<html lang="{lang}"><head><title>{rel} — достаточно длинный заголовок</title>'
              f'{head}</head><body><main>{body}</main></body></html>')

    def load(self):
        pages, _ = core.load_pages(self.dir, SITE_CALIBRATIONMULTILINGUAL)
        return pages


class TestUntranslatedBody(Pages):
    def test_same_script_other_language_is_named(self):
        text = TestLanguageId.TEXTS
        self.page("de/a/index.html", "de", f"<p>{text['en'] * 3}</p>")
        self.page("de/b/index.html", "de", f"<p>{text['de'] * 3}</p>")
        self.page("ms/a/index.html", "ms", f"<p>{text['id'] * 3}</p>")
        self.page("ms/b/index.html", "ms", f"<p>{text['ms'] * 3}</p>")
        self.page("fa/a/index.html", "fa", f"<p>{text['ar'] * 3}</p>")
        got = {p.url: [i[2] for i in signals.lang_script([p])] for p in self.load()}
        flagged = sorted(u for u, codes in got.items() if "lang-text-mismatch" in codes)
        self.assertEqual(flagged, [SITE_CALIBRATIONMULTILINGUAL + "/de/a/", SITE_CALIBRATIONMULTILINGUAL + "/fa/a/", SITE_CALIBRATIONMULTILINGUAL + "/ms/a/"])

    def test_latin_alts_in_another_language(self):
        alt = "Apartment in Berlin near the main station with a view of the river"
        self.page("de/a/index.html", "de",
                  f'<p>x</p><img src=a.jpg alt="{alt}"><img src=b.jpg alt="{alt}">')
        page = self.load()[0]
        self.assertIn("img-alt-language", [i[2] for i in aeo.check_alt_text(page)])


class TestClosedAndOffTheMap(unittest.TestCase):
    def test_closed_and_off_the_sitemap_is_a_decision(self):
        issues = [("critical", SITE_CALIBRATIONMULTILINGUAL + "/legal", "noindex", "закрыта"),
                  ("critical", SITE_CALIBRATIONMULTILINGUAL + "/kept", "noindex", "закрыта")]
        got = checks.closed_off_map(issues, [SITE_CALIBRATIONMULTILINGUAL + "/kept"])
        levels = {i[1]: i[0] for i in got}
        self.assertEqual(levels, {SITE_CALIBRATIONMULTILINGUAL + "/legal": "info", SITE_CALIBRATIONMULTILINGUAL + "/kept": "critical"})

    def test_without_a_sitemap_nothing_changes(self):
        issues = [("critical", SITE_CALIBRATIONMULTILINGUAL + "/legal", "noindex", "закрыта")]
        self.assertEqual(checks.closed_off_map(issues, None), issues)


class TestStaleSitemapShownAsWritten(Pages):
    def test_www_is_kept(self):
        self.page("en/a/index.html", "en", "<p>text</p>")
        pages = self.load()
        result = doctor.funnel(pages, [SITE_CALIBRATIONMULTILINGUAL + "/en/a/", SITE_CALIBRATIONMULTILINGUAL + "/en/start"])
        self.assertEqual(result["stale_in_sitemap_urls"], [SITE_CALIBRATIONMULTILINGUAL + "/en/start"])


class TestVercelLogs(unittest.TestCase):
    def test_log_drain_record(self):
        line = json.dumps({
            "id": "1", "source": "edge", "path": "/api/x", "statusCode": -1,
            "proxy": {"method": "GET", "host": "www.example.com", "path": "/en/guide/a",
                      "userAgent": ["Mozilla/5.0 (compatible; OAI-SearchBot/1.0)"],
                      "statusCode": 200, "clientIp": "20.171.207.1"}})
        hit = crawlers.parse_line(line)
        self.assertEqual((hit["target"], hit["status"], hit["ip"]),
                         ("/en/guide/a", 200, "20.171.207.1"))
        self.assertEqual(crawlers.identify(hit["ua"])[0], "OAI-SearchBot")


class TestVerifyBots(unittest.TestCase):
    def logs(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        path = os.path.join(root, "a.log")
        write_calibrationmultilingual(path, "\n".join([
            '20.171.207.1 - - [x] "GET /a/ HTTP/1.1" 200 1 "-" "Mozilla/5.0; compatible; GPTBot/1.2"',
            '6.6.6.6 - - [x] "GET /b/ HTTP/1.1" 200 1 "-" "Mozilla/5.0; compatible; GPTBot/1.2"',
            '66.249.66.1 - - [x] "GET /c/ HTTP/1.1" 200 1 "-" "Mozilla/5.0 (compatible; Googlebot/2.1)"',
            '1.2.3.4 - - [x] "GET /d/ HTTP/1.1" 200 1 "-" "Mozilla/5.0 (compatible; ClaudeBot/1.0)"',
        ]) + "\n")
        return crawlers.read_logs([path], "https://e.com")

    def test_ranges_dns_and_unverifiable(self):
        def fetch(url):
            if "gptbot" in url:
                return {"prefixes": [{"ipv4Prefix": "20.171.206.0/23"}]}
            raise OSError("offline")
        verdicts = crawlers.verify(self.logs(), fetch=fetch,
                                   rdns=lambda ip, domains: ip == "66.249.66.1")
        spoofed = verdicts.pop("_spoofed")
        self.assertEqual(spoofed, {("GPTBot", "6.6.6.6")})
        self.assertEqual(verdicts["Googlebot"]["method"], "dns")
        self.assertEqual(verdicts["Googlebot"]["genuine"], 1)
        self.assertEqual(verdicts["ClaudeBot"]["unknown"], 1)

    def test_spoofed_requests_are_dropped(self):
        logs = self.logs()
        clean = crawlers.without_spoofed(logs, {("GPTBot", "6.6.6.6")})
        self.assertEqual(sorted(clean["bots"]["GPTBot"]["pages"]), ["//e.com/a"])
        self.assertEqual(len(logs["bots"]["GPTBot"]["pages"]), 2)


class TestDoctorBaseline(Pages):
    def run_doctor(self, sitemap, out, *extra):
        sm = os.path.join(self.dir + "-sm.xml")
        self.addCleanup(lambda: os.path.exists(sm) and os.remove(sm))
        write_calibrationmultilingual(sm, '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
              + "".join(f"<url><loc>{u}</loc></url>" for u in sitemap) + "</urlset>")
        buf = io.StringIO()
        with mock.patch.object(sys, "stdout", buf):
            code = cli.main(["doctor", self.dir, "--site", SITE_CALIBRATIONMULTILINGUAL, "--sitemap", sm,
                             "--out", out, *extra])
        return code, buf.getvalue()

    def test_what_dropped_since_last_run(self):
        for section in ("rent", "buy"):
            for i in range(8):
                self.page(f"{section}/p{i}/index.html", "en", f"<p>{section} {i}</p>")
        self.page("index.html", "en", "<p>home</p>")
        everything = [p.url for p in self.load()]
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        first = os.path.join(root, "r1.html")
        code, _ = self.run_doctor(everything, first)
        self.assertEqual(code, 0)
        dropped = [u for u in everything if "/rent/" in u][:6]
        code, out = self.run_doctor([u for u in everything if u not in dropped],
                                    os.path.join(root, "r2.html"),
                                    "--baseline", os.path.join(root, "r1.json"))
        self.assertEqual(code, 0, out)
        self.assertIn("С прошлого прогона", out)
        self.assertIn("Выпали из sitemap (6)", out)
        self.assertIn("Новые разрывы по разделам: /rent/", out)
        with open(os.path.join(root, "r2.json"), encoding="utf-8") as fh:
            trend = json.load(fh)["baseline"]
        self.assertEqual(len(trend["newly_off_sitemap"]), 6)
        self.assertEqual(trend["segments"]["new_gaps"], ["/rent/"])

    def test_a_file_that_is_not_a_doctor_run(self):
        path = os.path.join(self.dir, "x.json")
        write_calibrationmultilingual(path, json.dumps({"issues": []}))
        with self.assertRaises(core.SourceError):
            doctor.load_run(path)

    def test_nothing_changed_is_said(self):
        current = {"site": SITE_CALIBRATIONMULTILINGUAL, "funnel": {"steps": [{"id": "generated", "count": 3}]}}
        trend = doctor.compare_runs(current, current)
        self.assertEqual(trend["steps"], [])
        self.assertEqual(trend["newly_not_indexed"], [])


class TestCountingWordsInOtherLanguages(unittest.TestCase):
    def test_counting_words_are_not_facts(self):
        from indexgap import content
        for text in ("Folgen Sie diesen 3 Schritte", "Siga estos 5 pasos", "Ikuti 4 langkah ini",
                     "Suivez ces 3 étapes", "Termin am 15 Januar"):
            with self.subTest(text):
                self.assertEqual(content._generic_numbers_in(text), {}, text)

    def test_real_facts_still_are(self):
        from indexgap import content
        self.assertIn("12", content._generic_numbers_in("Wir sind seit 12 Jahren am Markt"))


# ============================================================================
# test_recall.py
#
# Полнота: дефекты программных сайтов, которые пакет пропускал молча.
#
# Ревьюер собрал каталог на 757 страниц с посеянными дефектами. Ложных тревог
# на чистых страницах почти не было, а вот половина дефектов проходила:
#
# * `Disallow: /compare/` в robots.txt при шестидесяти таких страницах в
#   sitemap — пакет разбирал правила, но смотрел только на `Disallow: /`;
# * `X-Robots-Tag: noindex` из `_headers` закрывал 88 страниц глоссария, а
#   отчёт показывал их открытыми;
# * `answer-short` на 98% страниц: первым абзацем бралась строка
#   «Updated September 2026»;
# * `check-by-eye` на «rated 4.6 out of 5» — пятёрка шкалы не факт строки.
# ============================================================================


SITE_RECALL = "https://example.com"
BODY = ("Plumbers in Austin fix leaks, unclog drains and install water heaters. Most "
        "visits take under two hours, and every job comes with a written quote first.")


def html(title, body, head=""):
    return (f"<!doctype html><html lang=\"en\"><head><title>{title}</title>{head}</head>"
            f"<body><main><h1>{title}</h1>{body}</main></body></html>")


class FixtureRecall(unittest.TestCase):
    def build(self, files):
        root = tempfile.mkdtemp(prefix="indexgap-recall-")
        self.addCleanup(shutil.rmtree, root, True)
        for name, text in files.items():
            path = os.path.join(root, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        self.root = root
        pages, self.problems = core.load_pages(root, SITE_RECALL)[:2]
        return pages


class RobotsRules(unittest.TestCase):
    def robots(self, text):
        root = tempfile.mkdtemp(prefix="indexgap-robots-")
        self.addCleanup(shutil.rmtree, root, True)
        path = os.path.join(root, "robots.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return aeo.read_robots(path)

    def test_longest_match_wins(self):
        r = self.robots("User-agent: *\nDisallow: /compare/\nAllow: /compare/public/\n")
        self.assertFalse(aeo.robots_allows(r, "/compare/a-vs-b/"))
        self.assertTrue(aeo.robots_allows(r, "/compare/public/x/"))
        self.assertTrue(aeo.robots_allows(r, "/pros/"))

    def test_wildcards_and_end_anchor(self):
        r = self.robots("User-agent: *\nDisallow: /*?sort=\nDisallow: /*.pdf$\n")
        self.assertFalse(aeo.robots_allows(r, "/pros/?sort=price"))
        self.assertFalse(aeo.robots_allows(r, "/files/a.pdf"))
        self.assertTrue(aeo.robots_allows(r, "/files/a.pdf.html"))

    def test_googlebot_group_beats_the_star(self):
        r = self.robots("User-agent: *\nDisallow: /\n\nUser-agent: Googlebot\nDisallow: /tmp/\n")
        self.assertTrue(aeo.robots_allows(r, "/pros/"))
        self.assertFalse(aeo.robots_allows(r, "/tmp/x"))

    def test_non_latin_rules_match_in_any_spelling(self):
        for rule in ("/каталог/", "/%d0%ba%d0%b0%d1%82%d0%b0%d0%bb%d0%be%d0%b3/",
                     "/%D0%BA%D0%B0%D1%82%D0%B0%D0%BB%D0%BE%D0%B3/"):
            with self.subTest(rule=rule):
                r = self.robots(f"User-agent: *\nDisallow: {rule}\n")
                self.assertFalse(aeo.robots_allows(r, "/%D0%BA%D0%B0%D1%82%D0%B0%D0%BB%D0%BE%D0%B3/a/"))
                self.assertFalse(aeo.robots_allows(r, "/каталог/a/"))
                self.assertTrue(aeo.robots_allows(r, "/pros/"))

    def test_a_versioned_agent_name_is_the_same_crawler(self):
        r = self.robots("User-agent: *\nDisallow:\n\nUser-agent: Googlebot/2.1\nDisallow: /tmp/\n")
        self.assertFalse(aeo.robots_allows(r, "/tmp/x"))

    def test_empty_disallow_allows(self):
        self.assertTrue(aeo.robots_allows(self.robots("User-agent: *\nDisallow:\n"), "/a/"))


class BlockedPages(FixtureRecall):
    def test_a_blocked_page_in_the_build_is_critical(self):
        pages = self.build({
            "index.html": html("Plumbers directory", f"<p>{BODY}</p><a href='/compare/a-vs-b/'>c</a>"),
            "compare/a-vs-b/index.html": html("A versus B plumbing", f"<p>{BODY}</p>"),
            "robots.txt": "User-agent: *\nDisallow: /compare/\n",
        })
        result = aeo.run(pages, os.path.join(self.root, "robots.txt"))
        found = [i for i in result["issues"] if i[2] == "robots-blocks-page"]
        self.assertEqual([(i[0], i[1]) for i in found],
                         [("critical", SITE_RECALL + "/compare/a-vs-b/")])

    def test_a_closed_page_is_not_reported_twice(self):
        pages = self.build({
            "index.html": html("Plumbers directory", f"<p>{BODY}</p>"),
            "admin/index.html": html("Admin", f"<p>{BODY}</p>",
                                     head='<meta name="robots" content="noindex">'),
            "robots.txt": "User-agent: *\nDisallow: /admin/\n",
        })
        result = aeo.run(pages, os.path.join(self.root, "robots.txt"))
        self.assertEqual([i for i in result["issues"] if i[2] == "robots-blocks-page"], [])

    def test_a_whole_site_block_is_one_finding(self):
        pages = self.build({
            "index.html": html("Plumbers directory", f"<p>{BODY}</p>"),
            "a/index.html": html("Page A", f"<p>{BODY}</p>"),
            "robots.txt": "User-agent: *\nDisallow: /\n",
        })
        result = aeo.run(pages, os.path.join(self.root, "robots.txt"))
        self.assertEqual([i for i in result["issues"] if i[2] == "robots-blocks-page"], [])


class HeaderFiles(FixtureRecall):
    def site(self, extra):
        files = {"index.html": html("Plumbers directory", f"<p>{BODY}</p>"),
                 "glossary/drain/index.html": html("Drain glossary", f"<p>{BODY}</p>"),
                 "pros/a/index.html": html("Pro A", f"<p>{BODY}</p>")}
        files.update(extra)
        return {p.url: p for p in self.build(files)}

    def test_netlify_headers_file(self):
        pages = self.site({"_headers": "/glossary/*\n  X-Robots-Tag: noindex\n"
                                       "/pros/*\n  Cache-Control: max-age=60\n"})
        self.assertTrue(pages[SITE_RECALL + "/glossary/drain/"].noindex)
        self.assertFalse(pages[SITE_RECALL + "/pros/a/"].noindex)
        self.assertTrue(any("_headers" in p for p in self.problems), self.problems)

    def test_netlify_toml_one_level_up(self):
        files = {"index.html": html("Plumbers directory", f"<p>{BODY}</p>"),
                 "glossary/drain/index.html": html("Drain glossary", f"<p>{BODY}</p>")}
        root = tempfile.mkdtemp(prefix="indexgap-recall-")
        self.addCleanup(shutil.rmtree, root, True)
        for name, text in files.items():
            path = os.path.join(root, "public", name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        with open(os.path.join(root, "netlify.toml"), "w", encoding="utf-8") as fh:
            fh.write('[build]\npublish = "public"\n\n[[headers]]\n  for = "/glossary/*"\n'
                     '  [headers.values]\n    X-Robots-Tag = "noindex, nofollow"\n')
        pages = {p.url: p for p in core.load_pages(os.path.join(root, "public"), SITE_RECALL)[0]}
        self.assertTrue(pages[SITE_RECALL + "/glossary/drain/"].noindex)
        self.assertFalse(pages[SITE_RECALL + "/"].noindex)

    def test_vercel_json(self):
        pages = self.site({"vercel.json": json.dumps({"headers": [
            {"source": "/glossary/(.*)", "headers": [{"key": "X-Robots-Tag", "value": "noindex"}]}]})})
        self.assertTrue(pages[SITE_RECALL + "/glossary/drain/"].noindex)
        self.assertFalse(pages[SITE_RECALL + "/pros/a/"].noindex)

    def test_a_preview_host_rule_does_not_close_production(self):
        # Рецепт Cloudflare: превью *.pages.dev закрыты, свой домен открыт.
        for rule in ("https://:project.pages.dev/*", "https://preview.example.com/*"):
            with self.subTest(rule=rule):
                pages = self.site({"_headers": f"{rule}\n  X-Robots-Tag: noindex\n"})
                self.assertFalse(any(p.noindex for p in pages.values()))
        pages = self.site({"_headers": "https://example.com/glossary/*\n  X-Robots-Tag: noindex\n"})
        self.assertTrue(pages[SITE_RECALL + "/glossary/drain/"].noindex)

    def test_a_header_for_another_bot_does_not_close_for_google(self):
        for value in ("googlebot-news: noindex", "bingbot: noindex", "otherbot: none"):
            with self.subTest(value=value):
                pages = self.site({"_headers": f"/glossary/*\n  X-Robots-Tag: {value}\n"})
                self.assertFalse(pages[SITE_RECALL + "/glossary/drain/"].noindex)
        pages = self.site({"_headers": "/glossary/*\n  X-Robots-Tag: googlebot: noindex\n"})
        self.assertTrue(pages[SITE_RECALL + "/glossary/drain/"].noindex)

    def test_a_sitemap_of_nothing_is_refused(self):
        import contextlib, io
        from indexgap import cli
        self.site({"_headers": "/*\n  X-Robots-Tag: noindex\n"})
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            code = cli.main(["sitemap", self.root, "--site", SITE_RECALL])
        self.assertEqual(code, 2)
        self.assertIn("_headers", err.getvalue())
        self.assertFalse(os.path.exists(os.path.join(self.root, "sitemap.xml")))

    def test_a_removed_header_reopens_the_page(self):
        pages = self.site({"_headers": "/*\n  X-Robots-Tag: noindex\n"
                                       "/glossary/*\n  ! X-Robots-Tag\n"})
        self.assertFalse(pages[SITE_RECALL + "/glossary/drain/"].noindex)
        self.assertTrue(pages[SITE_RECALL + "/pros/a/"].noindex)

    def test_a_commented_out_toml_header_is_not_a_rule(self):
        pages = self.site({"netlify.toml": '[[headers]]\n  for = "/*"\n  [headers.values]\n'
                                           '    # X-Robots-Tag = "noindex"\n'
                                           '    Cache-Control = "max-age=60"\n'})
        self.assertFalse(any(p.noindex for p in pages.values()))

    def test_an_inline_toml_values_table_still_closes(self):
        pages = self.site({"netlify.toml": '[[headers]]\n'
                                           '  values = { "X-Robots-Tag" = "noindex" }\n'
                                           '  for = "/glossary/*"\n'})
        self.assertTrue(pages[SITE_RECALL + "/glossary/drain/"].noindex)
        self.assertFalse(pages[SITE_RECALL + "/pros/a/"].noindex)

    def test_a_conditional_vercel_rule_is_not_applied_to_every_request(self):
        rule = {"source": "/(.*)", "headers": [{"key": "X-Robots-Tag", "value": "noindex"}]}
        for cond in ({"has": [{"type": "host", "value": "preview.example.com"}]},
                     {"has": [{"type": "header", "key": "x-preview"}]},
                     {"missing": [{"type": "host", "value": "example.com"}]}):
            with self.subTest(cond=cond):
                pages = self.site({"vercel.json": json.dumps({"headers": [{**rule, **cond}]})})
                self.assertFalse(any(p.noindex for p in pages.values()))
        own = {**rule, "has": [{"type": "host", "value": "example.com"}]}
        pages = self.site({"vercel.json": json.dumps({"headers": [own]})})
        self.assertTrue(pages[SITE_RECALL + "/pros/a/"].noindex)


class FirstParagraph(FixtureRecall):
    def test_a_date_line_is_not_the_answer(self):
        pages = self.build({"index.html": html(
            "Plumbers in Austin",
            "<p class='updated'><time datetime='2026-09-01'>Updated September 2026</time></p>"
            f"<p>{BODY} {BODY}</p>")})
        codes = [i[2] for i in aeo.check_answer(pages[0])]
        self.assertNotIn("answer-short", codes)

    def test_a_byline_is_not_the_answer(self):
        pages = self.build({"index.html": html(
            "Plumbers in Austin", f"<p>Published 12 March 2026 · 5 min read</p><p>{BODY} {BODY}</p>")})
        self.assertNotIn("answer-short", [i[2] for i in aeo.check_answer(pages[0])])

    def test_a_preamble_after_the_date_is_still_found(self):
        pages = self.build({"index.html": html(
            "Plumbers in Austin", "<p><time datetime='2026-09-01'>Updated September 2026</time></p>"
            f"<p>In today's fast-paced world, plumbing matters more than ever. {BODY}</p>")})
        self.assertIn("answer-preamble", [i[2] for i in aeo.check_answer(pages[0])])


class RatingScales(unittest.TestCase):
    def test_the_top_of_a_scale_is_not_a_fact(self):
        for phrase in ("rated 4.6 out of 5 across 1,801 reviews", "4.6/5 from 1,801 reviews",
                       "4,6 von 5 Sternen bei 1.801 Bewertungen", "оценка 4,6 из 5 по 1801 отзыву"):
            with self.subTest(phrase=phrase):
                got = content._generic_numbers_in(phrase)
                self.assertNotIn("5", got, got)


if __name__ == "__main__":
    unittest.main()


class CrossEngine(unittest.TestCase):
    def test_three_engines_are_not_double_counted(self):
        from indexgap import doctor
        pages = [core.Page(path=f"{n}.html", url=f"{SITE_RECALL}/{n}/") for n in ("", "berlin", "munich")]
        key = lambda n: core.url_key(f"{SITE_RECALL}/{n}/")
        funnel = {"panel_keys": {"google": {key("")}, "bing": {key(""), key("berlin")},
                                 "yandex": {key("munich")}}}
        out = {row["id"] + ":" + row.get("engine", ""): row["count"]
               for row in doctor.cross_engine(funnel, pages)}
        # Только в одном — не «нет только в» двух других.
        self.assertNotIn("missing-only:google", out)
        self.assertNotIn("missing-only:bing", out)
        # Главная есть в Google и Bing — нет только в Яндексе.
        self.assertEqual(out.get("missing-only:yandex"), 1)
        # Берлин и Мюнхен — каждый в одном индексе из трёх.
        self.assertEqual(out.get("partly:"), 2)

    def test_missing_only_from_one_engine(self):
        from indexgap import doctor
        pages = [core.Page(path="a.html", url=f"{SITE_RECALL}/a/")]
        k = core.url_key(f"{SITE_RECALL}/a/")
        funnel = {"panel_keys": {"google": set(), "bing": {k}, "yandex": {k}}}
        rows = {r["id"] + ":" + r.get("engine", ""): r["count"]
                for r in doctor.cross_engine(funnel, pages)}
        self.assertEqual(rows.get("missing-only:google"), 1)


if __name__ == "__main__":
    unittest.main()
