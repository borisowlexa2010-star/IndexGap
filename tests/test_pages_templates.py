# -*- coding: utf-8 -*-
"""
Шаблоны: скелет, слоты, хвост шаблона, риск и наряды по шаблону.

Собрано из:
- test_125_templates.py — 1.25: шаблоны и структура сайта — случаи, где отчёт молчал о настоящей беде.
- test_128_tail.py — 1.28: общий хвост шаблона — не подвал сайта.
- test_129_g11.py — 1.29 (g11): проверки шаблонности и граф ссылок.
- test_template_risk.py — Риск по шаблону.
- test_template_units.py — Шаблон как единица.
- test_template_blocks.py — Что прогон по живому сайту событий увидел вместе с таблицами и оставил на потом.
- test_slots.py — Незаполненные слоты шаблона: самая программная из ошибок программных страниц.
"""

import contextlib
import datetime
import io
import json
import os
import random
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода

from indexgap import checks, cli, content, core, signals, aeo, repair
from indexgap.core import SourceError


# ============================================================================
# test_125_templates.py
#
# 1.25: шаблоны и структура сайта — случаи, где отчёт молчал о настоящей беде.
#
# * заглушка-редирект на страницу, которой нет в сборке, не давала ни одной
#   находки, а битая ссылка на ней удалялась вместе с заглушкой;
# * шаблон раздела не находился, как только рядом появлялись два поста блога:
#   порог «90% страниц» считался только по языку;
# * после 400 страниц LSH терял треть клонов с подставленным городом;
# * `stale-year` под префиксом (`--site https://demo.example/blog`) видел один
#   раздел на весь сайт и молчал;
# * страницы за хабом с `meta robots nofollow` считались достижимыми;
# * скелет заголовков с городом в каждом H2 не считался повторяющимся;
# * «in 2023, explained» и «for 2023.» не считались годом;
# * страница, пропущенная из-за общего адреса, была только в консоли.
# ============================================================================


SITE = "https://demo.example"
THIS_YEAR = datetime.date.today().year
SYLLABLES = ["ka", "lo", "mi", "ne", "ru", "sa", "to", "vi", "be", "da", "fo", "gu",
             "ho", "ji", "pe", "qu", "ze", "wa", "xo", "ly"]


def prose(seed, n):
    rnd = random.Random(seed)
    return " ".join("".join(rnd.choice(SYLLABLES) for _ in range(rnd.randint(2, 4)))
                    for _ in range(n))


def html(title, body, head="", h1=None):
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<title>{title}</title>{head}</head><body>'
            f'<nav><a href="/">Home</a></nav><main><h1>{h1 or title}</h1>{body}</main>'
            f'</body></html>')


class Site(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="indexgap-125-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.dir = os.path.join(self.root, "site")
        os.makedirs(self.dir)

    def write(self, rel, text):
        path = os.path.join(self.dir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def check(self, site=SITE, *extra):
        out = os.path.join(self.root, "r.html")
        with mock.patch.object(sys, "stdout", io.StringIO()) as console:
            cli.main(["check", self.dir, "--site", site, "--no-aeo", "--out", out, *extra])
        with open(os.path.join(self.root, "r.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        data["_console"] = console.getvalue()
        with open(out, encoding="utf-8") as fh:
            data["_html"] = fh.read()
        return data


def codes(data, code):
    return sorted(i["url"] for i in data["issues"] if i["code"] == code)


class TestRedirectStubIntoNowhere(Site):
    def build(self, target):
        links = "".join(f'<a href="/rent/{c}/">{c}</a> ' for c in ("alpha", "bravo", "old"))
        self.write("index.html", html("Home", f'<p>{prose(1, 80)}</p><a href="/rent/">Rent</a>'))
        self.write("rent/index.html", html("Rent", f"<p>{prose(2, 80)}</p>{links}"))
        for n, c in enumerate(("alpha", "bravo")):
            self.write(f"rent/{c}/index.html", html(f"Rent in {c}", f"<p>{prose(10 + n, 120)}</p>"))
        self.write("rent/old/index.html",
                   f'<!doctype html><html><head><title>Redirecting</title>'
                   f'<meta http-equiv="refresh" content="0; url={target}">'
                   f'<link rel="canonical" href="{target}"></head><body></body></html>')

    def test_stub_to_a_missing_page_is_a_broken_link(self):
        self.build("/rent/gone/")
        data = self.check()
        self.assertEqual(codes(data, "broken-link"), [f"{SITE}/rent/old/"])
        found = [i for i in data["issues"] if i["code"] == "broken-link"][0]
        self.assertIn("заглушка-редирект ведёт на страницу, которой нет в сборке: /rent/gone",
                      found["message"])

    def test_stub_to_a_real_page_stays_quiet(self):
        self.build("/rent/alpha/")
        self.assertEqual(codes(self.check(), "broken-link"), [])

    def test_stub_to_another_host_stays_quiet(self):
        self.build("https://other.example/rent/")
        self.assertEqual(codes(self.check(), "broken-link"), [])


class TestSectionTemplate(Site):
    def build(self, posts):
        block = f"<p>{prose(99, 300)}</p>"
        items = "".join(f'<a href="/items/i{n}/">i{n}</a> ' for n in range(20))
        blog = "".join(f'<a href="/blog/p{n}/">p{n}</a> ' for n in range(posts))
        self.write("index.html", html("Home", f"<p>{prose(1, 60)}</p>{items}{blog}"))
        for n in range(20):
            self.write(f"items/i{n}/index.html",
                       html(f"Item {n}", f"<p>{prose(100 + n, 40)}</p>{block}"))
        for n in range(posts):
            self.write(f"blog/p{n}/index.html", html(f"Post {n}", f"<p>{prose(500 + n, 400)}</p>"))

    def test_two_blog_posts_do_not_hide_the_template(self):
        for posts in (0, 2, 6):
            with self.subTest(posts=posts):
                shutil.rmtree(self.dir)
                os.makedirs(self.dir)
                self.build(posts)
                data = self.check()
                low = codes(data, "low-uniqueness")
                self.assertEqual(len(low), 20)
                self.assertTrue(all("/items/" in u for u in low))


class TestLshFindsSlotClones(unittest.TestCase):
    def test_slot_clones_survive_lsh(self):
        pages = []
        for k in range(30):
            base = prose(1000 + k, 300).split()
            for side, city in enumerate(("Round Rock", "Cedar Park")):
                words = []
                for i, w in enumerate(base):
                    words.append(w)
                    if i % 25 == 0:
                        words.append(city)
                pages.append(core.Page(path=f"/s/d/pair{k}-{side}.html",
                                       url=f"{SITE}/d/pair{k}-{side}/", text=" ".join(words)))
        for n in range(40):
            pages.append(core.Page(path=f"/s/u/{n}.html", url=f"{SITE}/u/{n}/",
                                   text=prose(5000 + n, 300)))
        pairwise = checks.find_near_duplicates(pages, {"exact_below": 1000})
        lsh = checks.find_near_duplicates(pages, {"exact_below": 10})
        self.assertEqual(lsh["method_id"], "lsh")

        def found(result):
            return sorted((a.url, b.url) for a, b, j in result["pairs"] if j >= 0.8)

        self.assertEqual(len(found(pairwise)), 30)
        self.assertEqual(found(lsh), found(pairwise))


class TestStaleYearUnderPrefix(Site):
    def build(self, prefix):
        rent = "".join(f'<a href="{prefix}/rent/c{n}/">c{n}</a> ' for n in range(20))
        guides = "".join(f'<a href="{prefix}/guides/g{n}/">g{n}</a> ' for n in range(20))
        self.write("index.html", html("Home", f"<p>{prose(1, 60)}</p>{rent}{guides}"))
        for n in range(20):
            year = THIS_YEAR - 3 if n < 8 else THIS_YEAR
            self.write(f"rent/c{n}/index.html",
                       html(f"Renting in Town {n} {year}: rent and deposit",
                            f"<p>{prose(200 + n, 150)}</p>"))
            self.write(f"guides/g{n}/index.html",
                       html(f"Guide {n}", f"<p>{prose(300 + n, 150)}</p>"))

    def test_section_is_counted_from_the_site_path(self):
        self.build("/blog")
        data = self.check(SITE + "/blog")
        self.assertEqual(codes(data, "stale-year"), ["/blog/rent/"])

    def test_sections_are_told_apart(self):
        pages = [core.Page(path="", url=f"{SITE}/blog/{s}/p{n}/", title=f"Top {n} in 2023")
                 for s in ("rent", "jobs") for n in range(6)]
        found = signals.stale_years(pages, datetime.date(2026, 1, 1), base_path="/blog")
        self.assertEqual(sorted(i[1] for i in found), ["/blog/jobs/", "/blog/rent/"])

    def test_ignore_takes_a_section_path_from_the_site(self):
        issue = ("warning", "/blog/rent/", "stale-year", "x")
        kept, accepted = checks.apply_ignore([issue], {"stale-year": ["/rent/"]},
                                             SITE + "/blog")
        self.assertEqual((kept, accepted), ([], [issue]))


class TestNofollowHub(Site):
    def build(self, robots):
        kids = "".join(f'<a href="/rent/c{n}/">c{n}</a> ' for n in range(6))
        self.write("index.html", html("Home", f'<p>{prose(1, 80)}</p><a href="/rent/">Rent</a>'))
        head = f'<meta name="robots" content="{robots}">' if robots else ""
        self.write("rent/index.html", html("Rent", f"<p>{prose(2, 80)}</p>{kids}", head=head))
        for n in range(6):
            self.write(f"rent/c{n}/index.html", html(f"City {n}", f"<p>{prose(40 + n, 150)}</p>"))

    def test_children_behind_a_nofollow_hub_are_unreachable(self):
        kids = [f"{SITE}/rent/c{n}/" for n in range(6)]
        for robots in ("nofollow", "noindex, nofollow", "none"):
            with self.subTest(robots=robots):
                self.build(robots)
                data = self.check()
                self.assertEqual(codes(data, "unreachable"), kids)
                found = [i for i in data["issues"] if i["code"] == "unreachable"][0]
                self.assertIn("meta robots nofollow", found["message"])

    def test_follow_and_noindex_follow_stay_reachable(self):
        for robots in ("", "noindex, follow", "index, follow"):
            with self.subTest(robots=robots):
                self.build(robots)
                self.assertEqual(codes(self.check(), "unreachable"), [])

    def test_page_property(self):
        self.assertTrue(core.Page(path="", url=SITE, robots="NONE").nofollow)
        self.assertTrue(core.Page(path="", url=SITE, robots="noindex,nofollow").nofollow)
        self.assertFalse(core.Page(path="", url=SITE, robots="noindex, follow").nofollow)


class TestSkeletonWithSlot(unittest.TestCase):
    CITIES = ["Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot", "Golf", "Hotel"]

    def pages(self, slotted):
        out = []
        for c in self.CITIES:
            tail = f" in {c}" if slotted else ""
            heads = [(1, f"Renting in {c}")] + [(2, h + tail) for h in
                                                ("What it costs", "Where to look", "What to bring")]
            out.append(core.Page(path="", url=f"{SITE}/rent/{c.lower()}/", headings=heads,
                                 text=prose(c, 60)))
        return out

    def test_city_in_every_heading_is_still_one_skeleton(self):
        for slotted in (False, True):
            with self.subTest(slotted=slotted):
                result = content.check_template_seams(self.pages(slotted))
                found = [i for i in result["issues"] if i[2] == "template-skeleton"]
                self.assertEqual(len(found), len(self.CITIES))
                self.assertEqual(len(result["repeated"]), 1)

    def test_heading_that_is_only_the_slot_does_not_match(self):
        pages = []
        for c in self.CITIES:
            pages.append(core.Page(path="", url=f"{SITE}/{c.lower()}/", text=prose(c, 60),
                                   headings=[(1, f"Guide to {c}"), (2, c), (2, f"{c} Hotel")]))
        self.assertEqual(content.check_template_seams(pages)["repeated"], [])

    def test_different_headings_stay_apart(self):
        pages = []
        for n, c in enumerate(self.CITIES):
            heads = [(1, f"Renting in {c}"), (2, f"{prose(n, 2)} in {c}"),
                     (2, f"{prose(n + 50, 2)} in {c}")]
            pages.append(core.Page(path="", url=f"{SITE}/rent/{c.lower()}/", headings=heads,
                                   text=prose(c, 60)))
        self.assertEqual(content.check_template_seams(pages)["repeated"], [])


class TestYearBeforePunctuation(unittest.TestCase):
    def test_comma_and_full_stop_end_a_phrase(self):
        p = signals._past_years
        self.assertEqual(p("Renting in Alpha in 2023, explained", 2026), {2023})
        self.assertEqual(p("The full guide for 2023.", 2026), {2023})
        self.assertEqual(p("Renting in Alpha 2023: rent", 2026), {2023})

    def test_numbers_are_still_not_years(self):
        p = signals._past_years
        self.assertEqual(p("version 2023.5 notes", 2026), set())
        self.assertEqual(p("2023,45 units sold", 2026), set())
        self.assertEqual(p("1.2023 rate", 2026), set())


class TestSkippedPageInTheReport(Site):
    def test_shared_url_is_in_json_and_html(self):
        self.write("index.html", html("Home", f'<p>{prose(1, 80)}</p><a href="/rent/">Rent</a>'))
        self.write("rent.html", html("Rent flat", f"<p>{prose(2, 80)}</p>"))
        self.write("rent/index.html", html("Rent", f"<p>{prose(3, 80)}</p>"))
        data = self.check()
        notes = [n for n in data["notes"] if "rent.html" in n]
        self.assertEqual(len(notes), 1, data["notes"])
        self.assertIn("rent.html", data["_html"])
        # В консоли — один раз, а не дважды.
        self.assertEqual(data["_console"].count(notes[0]), 1)


# ============================================================================
# test_128_tail.py
#
# 1.28: общий хвост шаблона — не подвал сайта.
#
# Когда один шаблон занимал 90% страниц без `<main>`, `trimmed_words` считал
# его неизменный текст подвалом и отрезал. Пятьдесят клонов с общим телом
# выходили «похожими» и «шаблон близок к дублю», а стоило положить рядом пять
# постов блога — «дублями». Теперь общее считается обвязкой, только если оно
# стоит и вне каталога шаблона, размечено `<header>`/`<footer>`/`<nav>`/`<aside>`
# или состоит из текстов ссылок. Подвал сайта по-прежнему отрезается.
# ============================================================================


def token(prefix, i):
    s, n = "", i
    for _ in range(4):
        s += "bcdfghjklmnprstvz"[n % 17] + "aeiou"[(n // 17) % 5]
        n //= 85
    return prefix + s


SHARED = [token("sa", i) for i in range(300)]
FOOTER_LINKS = ["About us", "Contact the team", "Privacy policy", "Terms of use",
                "Careers at the company", "Press and media", "Help centre",
                "Partner programme", "Accessibility statement", "Site map"]


class Builder:
    def __init__(self, case):
        self.root = tempfile.mkdtemp(prefix="indexgap-128-")
        case.addCleanup(shutil.rmtree, self.root, True)

    def page(self, path, title, words, before="", after=""):
        folder = os.path.join(self.root, path.strip("/"))
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
                     f'<title>{title}</title><link rel="canonical" href="{SITE}{path}">'
                     f'</head><body>{before}<h1>{title}</h1><p>{" ".join(words)}</p>'
                     f'{after}</body></html>')

    def run(self):
        pages, _ = core.load_pages(self.root, SITE)
        return pages, checks.run_all(pages, SITE + "/")


def codes_tail128(result):
    return {(i[0], i[2]) for i in result["issues"]}


def clones(b, count, unique=20, before="", after="", body=None):
    body = SHARED if body is None else body
    for c in range(count):
        own = [token(f"u{c}x", i) for i in range(unique)]
        b.page(f"/rent/city{c}/", f"Renting an apartment in city{c} today",
               body[:len(body) // 2] + own + body[len(body) // 2:], before, after)


def blog(b, count):
    r = random.Random(7)
    for f in range(count):
        b.page(f"/blog/post{f}/", f"Blog post number {f} about things",
               [token("f", r.randrange(10 ** 6)) for _ in range(320)])


def home(b, words=None, before="", after=""):
    b.page("/", "Home page of the example",
           words or [token("h", i) for i in range(300)], before, after)


def footer_div(extra=""):
    links = "".join(f'<a href="/{i}/">{t}</a> ' for i, t in enumerate(FOOTER_LINKS))
    return f'<div class="bottom">{links}{extra}</div>'


class TestTemplateTailIsText(unittest.TestCase):
    def verdict(self, extra_posts):
        b = Builder(self)
        clones(b, 50)
        blog(b, extra_posts)
        home(b)
        return codes_tail128(b.run()[1])

    def test_clones_are_duplicates_without_unrelated_pages(self):
        found = self.verdict(0)
        self.assertIn(("critical", "near-duplicate"), found)
        self.assertNotIn(("warning", "duplicate-risk"), found)

    def test_unrelated_pages_do_not_change_the_verdict(self):
        self.assertEqual({c for c in self.verdict(0) if c[1] in ("near-duplicate", "similar",
                                                                "duplicate-risk")},
                         {c for c in self.verdict(5) if c[1] in ("near-duplicate", "similar",
                                                                "duplicate-risk")})

    def test_ten_clones_and_one_extra_page(self):
        for extra in (0, 1):
            b = Builder(self)
            clones(b, 10)
            blog(b, extra)
            home(b)
            self.assertIn(("critical", "near-duplicate"), codes_tail128(b.run()[1]), extra)

    def test_body_tail_is_kept_in_trimmed_words(self):
        b = Builder(self)
        clones(b, 50)
        home(b)
        pages, _ = b.run()
        words = checks.trimmed_words(pages)
        page = next(p for p in pages if p.url.endswith("/rent/city1/"))
        self.assertEqual(len(words[page.url]), len(page.words))


class TestSiteChromeIsStillCut(unittest.TestCase):
    """Подвал сайта у шаблона из 90% страниц по-прежнему не сравнивается."""

    def distinct(self, b, count=50, before="", after=""):
        # Разные страницы одного каталога: свой текст у каждой, общий — только
        # обвязка. Дублем тут быть нечему.
        for c in range(count):
            own = [token(f"u{c}x", i) for i in range(60)]
            b.page(f"/rent/city{c}/", f"Renting an apartment in city{c} today",
                   own, before, after)

    def assert_quiet(self, result):
        found = codes_tail128(result)
        for code in ("near-duplicate", "duplicate-risk", "similar", "low-uniqueness"):
            self.assertFalse({c for c in found if c[1] == code}, (code, found))

    def long_footer(self):
        return " ".join(SHARED[:40])

    def test_footer_on_home_too_is_cut(self):
        b = Builder(self)
        after = f"<div>{self.long_footer()}</div>"
        self.distinct(b, after=after)
        home(b, after=after)
        pages, result = b.run()
        words = checks.trimmed_words(pages)
        page = next(p for p in pages if p.url.endswith("/rent/city1/"))
        self.assertNotIn(SHARED[0], words[page.url])
        self.assert_quiet(result)

    def test_footer_element_is_cut_when_home_has_its_own_layout(self):
        b = Builder(self)
        self.distinct(b, after=f"<footer>{self.long_footer()}</footer>")
        home(b)
        self.assert_quiet(b.run()[1])

    def test_role_contentinfo_is_cut(self):
        b = Builder(self)
        self.distinct(b, after=f'<div role="contentinfo">{self.long_footer()}</div>')
        home(b)
        self.assert_quiet(b.run()[1])

    def test_link_footer_in_plain_div_is_cut(self):
        b = Builder(self)
        self.distinct(b, after=footer_div() * 2)
        home(b)
        pages, result = b.run()
        words = checks.trimmed_words(pages)
        page = next(p for p in pages if p.url.endswith("/rent/city1/"))
        self.assertNotIn("privacy", words[page.url])
        self.assert_quiet(result)

    def test_header_without_nav_is_cut(self):
        b = Builder(self)
        menu = "<div>" + "".join(f'<a href="/{i}/">{t}</a> '
                                 for i, t in enumerate(FOOTER_LINKS * 2)) + "</div>"
        self.distinct(b, before=menu)
        home(b)
        self.assert_quiet(b.run()[1])

    def test_footer_on_a_page_with_main_counts(self):
        b = Builder(self)
        after = f"<div>{self.long_footer()}</div>"
        self.distinct(b, after=after)
        folder = os.path.join(b.root, "about")
        os.makedirs(folder)
        with open(os.path.join(folder, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(f'<!doctype html><html lang="en"><head><title>About the example</title>'
                     f'</head><body><main><h1>About</h1><p>{" ".join(token("a", i) for i in range(80))}'
                     f'</p></main>{after}</body></html>')
        home(b)
        self.assert_quiet(b.run()[1])

    def test_footer_after_template_tail_cuts_only_the_footer(self):
        # Общий хвост шаблона, а за ним подвал, который есть и на главной:
        # отрезается подвал, хвост шаблона остаётся текстом.
        b = Builder(self)
        foot = [token("ft", i) for i in range(40)]
        tail = [token("tt", i) for i in range(30)]
        for c in range(30):
            own = [token(f"u{c}x", i) for i in range(60)]
            b.page(f"/rent/city{c}/", f"Renting in city{c}", own + tail,
                   after=f"<div>{' '.join(foot)}</div>")
        home(b, after=f"<div>{' '.join(foot)}</div>")
        pages, _ = b.run()
        words = checks.trimmed_words(pages)
        page = next(p for p in pages if p.url.endswith("/rent/city1/"))
        self.assertEqual(words[page.url][-30:], tail)
        self.assertNotIn(foot[0], words[page.url])

    def test_no_page_outside_the_template_keeps_the_old_trim(self):
        b = Builder(self)
        clones(b, 30)
        pages, _ = b.run()
        words = checks.trimmed_words(pages)
        page = next(p for p in pages if p.url.endswith("/rent/city1/"))
        self.assertLess(len(words[page.url]), len(page.words))


class TestFramedText(unittest.TestCase):
    def load(self, body):
        root = tempfile.mkdtemp(prefix="indexgap-128-")
        self.addCleanup(shutil.rmtree, root, True)
        with open(os.path.join(root, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(f"<html><head><title>T</title></head><body>{body}</body></html>")
        return core.load_pages(root, SITE)[0][0]

    def test_header_footer_nav_aside_are_framed(self):
        page = self.load("<header>Top bar</header><nav>Menu</nav><p>Body text</p>"
                         "<aside>Side</aside><footer>Bottom line</footer>")
        self.assertEqual(page.framed, "Top bar Menu Side Bottom line")
        self.assertIn("Body text", page.text)

    def test_page_with_main_has_nothing_framed(self):
        page = self.load("<header>Top</header><main><p>Body text here</p></main>"
                         "<footer>Bottom</footer>")
        self.assertEqual(page.framed, "")


# ============================================================================
# test_129_g11.py
#
# 1.29 (g11): проверки шаблонности и граф ссылок.
#
# Два шаблона в одном каталоге, плоские адреса, крошки и подпись автора перед
# текстом, обвязка страницы без <main>, числовые и склоняемые подстановки;
# hreflang без ответа, JS-редирект с корня, счёт сирот, белый список robots.txt,
# `_index.md` Hugo, --home и --site с index.html, ссылки из тела заглушки.
# ============================================================================


WORDS = ("apple river stone bright garden window market silver forest quiet harbor "
         "thunder candle mirror lantern meadow copper violet bridge castle shadow "
         "orchard velvet canyon falcon glacier island jungle kettle ladder").split()


def prose_g11(seed, n):
    out, x = [], seed * 7919 + 13
    for _ in range(n):
        x = (x * 1103515245 + 12345) % (1 << 31)
        out.append(WORDS[x % len(WORDS)] + str(x % 997))
    return " ".join(out)


def html_g11(title, body, head="", main=True):
    inner = f"<main><h1>{title}</h1>{body}</main>" if main else body
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{title} '
            f'page of the demo site</title>{head}</head><body>{inner}</body></html>')


class SiteG11(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.join(tempfile.mkdtemp(prefix="indexgap-129-"), "site")
        self.addCleanup(shutil.rmtree, os.path.dirname(self.dir), True)
        os.makedirs(self.dir)

    def write(self, rel, text):
        path = os.path.join(self.dir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def page(self, rel, title, body, **kw):
        self.write(rel.strip("/") + "/index.html" if rel.strip("/") else "index.html",
                   html_g11(title, body, **kw))

    def run_all(self, home="/", robots=None):
        pages, _ = core.load_pages(self.dir, SITE + "/")
        blocked = aeo.blocked_urls(pages, robots) if robots else frozenset()
        return checks.run_all(pages, SITE + home, blocked=blocked)

    def seams(self, code):
        pages, _ = core.load_pages(self.dir, SITE + "/")
        found = content.check_template_seams(pages)["issues"]
        return sorted(i[1] for i in found if i[2] == code)

    def check(self, *extra):
        out = os.path.join(os.path.dirname(self.dir), "r.json")
        buf = io.StringIO()
        with mock.patch.object(sys, "stdout", buf):
            cli.main(["check", self.dir, "--site", SITE, "--no-content", "--no-aeo",
                      "--out", out, *extra])
        with open(out, encoding="utf-8") as fh:
            return json.load(fh), buf.getvalue()

    @staticmethod
    def urls(result, code):
        return sorted(i[1] for i in result["issues"] if i[2] == code)


# ── шаблоны ───────────────────────────────────────────────────────────────────

class TwoTemplatesInOneSection(SiteG11):
    def build(self, heads_b):
        heads_a = ["What it costs", "Where to look", "How long it takes", "Who to call"]
        links = []
        for n in range(12):
            for kind, heads in (("a", heads_a), ("b", heads_b)):
                body = "".join(f"<h2>{h}</h2><p>{prose_g11(n * 50 + i + ord(kind) * 999, 60)}</p>"
                               for i, h in enumerate(heads))
                self.page(f"rent/{kind}{n}", f"Item {kind} {n}", body)
                links.append(f'<a href="/rent/{kind}{n}/">x</a>')
        self.page("", "Home", f"<p>{prose_g11(1, 200)}</p>" + "".join(links))
        return self.seams("template-skeleton")

    def test_two_rigid_templates_in_one_directory_are_both_reported(self):
        result = self.build(["Service overview", "Pricing table", "Booking steps", "FAQ"])
        self.assertEqual(len(result), 24)

    def test_two_short_skeletons_do_not_add_up(self):
        # «Введение, Итоги» бывают у любых статей: двухзаголовочные скелеты
        # в сумму не идут.
        self.page("", "Home", f"<p>{prose_g11(1, 200)}</p>")
        for n in range(10):
            for kind, heads in (("a", ["Intro", "Summary"]), ("b", ["Overview", "Notes"])):
                body = "".join(f"<h2>{h}</h2><p>{prose_g11(n * 9 + i + ord(kind), 60)}</p>"
                               for i, h in enumerate(heads))
                self.page(f"blog/{kind}{n}", f"Post {kind} {n}", body)
        self.assertEqual(self.seams("template-skeleton"), [])


class SlotSkeletons(SiteG11):
    def build(self, h1, h2):
        for n in range(10):
            body = "".join(f"<h2>{h.format(h2(n))}</h2><p>{prose_g11(n * 10 + i, 60)}</p>"
                           for i, h in enumerate(["Prices in {}", "Callouts in {}",
                                                  "Reviews in {}", "Hours in {}"]))
            self.page(f"svc/p{n}", h1(n), body)
        self.page("", "Home", f"<p>{prose_g11(1, 200)}</p>")
        return self.seams("template-skeleton")

    def test_zip_code_slot_is_masked(self):
        found = self.build(lambda n: f"Plumbers in {90210 + n}", lambda n: str(90210 + n))
        self.assertEqual(len(found), 10)

    def test_district_number_slot_is_masked(self):
        found = self.build(lambda n: f"Plumbers in District {n}", lambda n: f"District {n}")
        self.assertEqual(len(found), 10)

    def test_inflected_russian_slot_is_masked(self):
        cities = [("Москва", "Москве"), ("Казань", "Казани"), ("Тверь", "Твери"),
                  ("Пермь", "Перми"), ("Самара", "Самаре"), ("Уфа", "Уфе"),
                  ("Тула", "Туле"), ("Омск", "Омске"), ("Томск", "Томске"),
                  ("Курск", "Курске")]
        for n, (nom, prep) in enumerate(cities):
            body = "".join(f"<h2>{h} в {prep}</h2><p>{prose_g11(n * 10 + i, 60)}</p>"
                           for i, h in enumerate(["Цены на аренду", "Где искать жильё",
                                                  "Какие документы нужны", "Сроки поиска"]))
            self.page(f"arenda/c{n}", f"{nom}: аренда квартир", body)
        self.page("", "Главная", f"<p>{prose_g11(1, 200)}</p>")
        self.assertEqual(len(self.seams("template-skeleton")), 10)


class OpeningAfterServiceBlocks(SiteG11):
    OPEN = ("Renting a flat here starts with the same short checklist that every "
            "tenant in the city reads before signing anything at all")

    def test_breadcrumb_repeating_h1_does_not_hide_same_opening(self):
        names = ["Alpha", "Bravo", "Delta", "Echo", "Golf", "Hotel", "India"]
        for n, name in enumerate(names):
            crumb = (f'<nav class="breadcrumb"><a href="/">Home</a> / '
                     f'<span>Renting in {name}</span></nav>')
            self.write(f"rent/{name.lower()}/index.html", html_g11(
                f"Renting in {name}", "", main=False).replace(
                "<body>", f"<body><main>{crumb}<h1>Renting in {name}</h1>"
                          f"<p>{self.OPEN} {prose_g11(n, 200)}</p></main>"))
        self.page("", "Home", f"<p>{prose_g11(1, 200)}</p>")
        self.assertEqual(len(self.seams("same-opening")), 7)

    def test_shared_byline_is_not_a_same_opening(self):
        byline = ('<p class="byline">By the Demo Editorial Team · 5 min read · '
                  'Reviewed by our senior editors every single month</p>')
        for n in range(8):
            self.page(f"blog/post{n}", f"Post {n}", f"{byline}<p>{prose_g11(n + 40, 300)}</p>")
        self.page("", "Home", f"<p>{prose_g11(1, 200)}</p>")
        self.assertEqual(self.seams("same-opening"), [])


class FlatSlugSection(SiteG11):
    def test_flat_clones_are_measured_as_their_own_section(self):
        fixed = prose_g11(999, 300)
        for n in range(12):
            self.page(f"rent-town-{n}", f"Town {n}", f"<p>{prose_g11(n, 30)}</p><p>{fixed}</p>")
        for n in range(40):
            self.page(f"post-{n}", f"Post {n}", f"<p>{prose_g11(n + 500, 300)}</p>")
        self.page("", "Home", f"<p>{prose_g11(1, 200)}</p>")
        result = self.run_all()
        low = self.urls(result, "low-uniqueness")
        self.assertEqual(len(low), 12)
        self.assertTrue(all("rent-town-" in u for u in low))


class FramedTextIsNotArticle(SiteG11):
    MENU = " ".join(f'<a href="/c{i}/">Category {w} {w}</a>' for i, w in enumerate(WORDS * 2))

    def build(self, body_of):
        foot = f"<footer><p>{prose_g11(4242, 150)}</p></footer>"
        for n in range(6):
            body = f"<header><nav>{self.MENU}</nav></header>{body_of(n)}{foot}"
            self.page(f"items/i{n}", f"Item {n}", body, main=False)
        self.page("", "Home", f"<p>{prose_g11(1, 300)}</p>")
        return self.run_all()

    def test_short_article_without_main_is_thin(self):
        result = self.build(lambda n: f"<div class='content'><h1>Item {n}</h1>"
                                      f"<p>{prose_g11(n, 60)}</p></div>")
        self.assertEqual(len(self.urls(result, "thin")), 6)

    def test_long_article_without_main_is_not_thin(self):
        result = self.build(lambda n: f"<div class='content'><h1>Item {n}</h1>"
                                      f"<p>{prose_g11(n, 400)}</p></div>")
        self.assertEqual(self.urls(result, "thin"), [])


# ── граф ссылок ───────────────────────────────────────────────────────────────

class HreflangEdges(SiteG11):
    def test_one_way_hreflang_does_not_save_an_orphan(self):
        alt = f'<link rel="alternate" hreflang="fr" href="{SITE}/fr-only/">'
        self.page("", "Home", f"<p>{prose_g11(1, 200)}</p>", head=alt)
        self.page("fr-only", "Seulement", f"<p>{prose_g11(2, 200)}</p>")
        self.assertIn(SITE + "/fr-only/", self.run_all()["graph"]["orphans"])

    def test_reciprocal_hreflang_still_links_versions(self):
        both = (f'<link rel="alternate" hreflang="en" href="{SITE}/en/x/">'
                f'<link rel="alternate" hreflang="de" href="{SITE}/de/x/">')
        self.page("", "Home", f'<p>{prose_g11(1, 200)}</p><a href="/en/x/">x</a>')
        self.page("en/x", "Page", f"<p>{prose_g11(2, 200)}</p>", head=both)
        self.page("de/x", "Seite", f"<p>{prose_g11(3, 200)}</p>", head=both)
        graph = self.run_all()["graph"]
        self.assertNotIn(SITE + "/de/x/", graph["orphans"])
        self.assertNotIn(SITE + "/de/x/", graph["unreachable"])


class JsRedirectRoot(SiteG11):
    def test_location_replace_root_is_a_stub(self):
        self.write("index.html", '<!doctype html><html><head><title>Go</title>'
                                 '<script>window.location.replace("/en/");</script>'
                                 '</head><body></body></html>')
        self.page("en", "English home", f'<p>{prose_g11(1, 200)}</p><a href="/en/a/">a</a>')
        self.page("en/a", "Page a", f'<p>{prose_g11(2, 200)}</p><a href="/en/">home</a>')
        result = self.run_all()
        self.assertEqual(result["graph"]["home"], SITE + "/en/")
        self.assertEqual(self.urls(result, "unreachable"), [])
        self.assertEqual(self.urls(result, "js-shell"), [])

    def test_deferred_js_redirect_is_not_a_stub(self):
        page = core.Page(path="x.html", url=SITE + "/x/", text="Thanks",
                         raw='<script>setTimeout(function(){location.href="/";}, 5000)</script>')
        self.assertEqual(checks.redirect_target(page), "")


class StubBodyLinks(SiteG11):
    def test_links_in_redirect_stub_body_are_not_followed(self):
        self.page("", "Home", f'<p>{prose_g11(1, 200)}</p><a href="/old/">old</a>'
                              '<a href="/new/">new</a>')
        self.write("old/index.html", '<!doctype html><html><head><title>Moved</title>'
                                     '<meta http-equiv="refresh" content="0; url=/new/">'
                                     '</head><body><nav><a href="/secret/">s</a></nav>'
                                     '</body></html>')
        self.page("new", "New", f'<p>{prose_g11(2, 200)}</p><a href="/">home</a>')
        self.page("secret", "Secret", f'<p>{prose_g11(3, 200)}</p>')
        self.assertIn(SITE + "/secret/", self.run_all()["graph"]["unreachable"])


class RobotsAllowList(SiteG11):
    def test_disallow_all_with_allow_sections_is_partial(self):
        robots = {"found": True, "sitemaps": [], "rules": {"*": {
            "disallow": ["/"], "allow": ["/$", "/a/", "/behind/"]}}}
        self.page("", "Home", f'<p>{prose_g11(1, 200)}</p><a href="/hub/">h</a><a href="/a/">a</a>')
        self.page("hub", "Hub", f'<p>{prose_g11(2, 200)}</p><a href="/behind/">b</a>')
        self.page("behind", "Behind", f'<p>{prose_g11(3, 200)}</p><a href="/">home</a>')
        self.page("a", "Aaa", f'<p>{prose_g11(4, 200)}</p><a href="/">home</a>')
        pages, _ = core.load_pages(self.dir, SITE + "/")
        self.assertFalse(aeo._site_closed(robots, "*", pages))
        result = self.run_all(robots=robots)
        self.assertEqual(self.urls(result, "unreachable"), [SITE + "/behind/"])

    def test_home_only_allow_is_still_a_full_block(self):
        self.assertTrue(aeo._blocks_everything({"disallow": ["/"], "allow": ["/$"]}))
        self.assertTrue(aeo._site_closed({"rules": {"*": {"disallow": ["/"], "allow": ["/$"]}}},
                                         "*", []))


class HugoIndex(SiteG11):
    def test_underscore_index_is_the_section_page(self):
        self.write("_index.md", f"---\ntitle: Home of the demo\n---\n# Home\n\n{prose_g11(1, 200)}"
                                "\n\n[Posts](/posts/)\n")
        self.write("posts/_index.md", f"---\ntitle: All posts\n---\n# Posts\n\n{prose_g11(2, 200)}"
                                      "\n\n[First](/posts/first/)\n")
        self.write("posts/first.md", f"---\ntitle: First post\n---\n# First\n\n{prose_g11(3, 200)}"
                                     "\n\n[Home](/)\n")
        pages, _ = core.load_pages(self.dir, SITE + "/")
        self.assertEqual(sorted(p.url for p in pages),
                         [SITE + "/", SITE + "/posts/", SITE + "/posts/first/"])
        graph = checks.run_all(pages, SITE + "/")["graph"]
        self.assertFalse(graph["home_missing"])
        self.assertEqual(graph["orphans"], [])


class OrphanCountsAgree(SiteG11):
    def test_accepted_orphan_is_not_in_the_json(self):
        self.page("", "Home", f'<p>{prose_g11(1, 200)}</p><a href="/a/">a</a>')
        self.page("a", "Aaa", f'<p>{prose_g11(2, 200)}</p><a href="/">home</a>')
        self.page("lonely", "Lonely", f'<p>{prose_g11(3, 200)}</p>')
        self.write("indexgap.json", json.dumps({"ignore": {"orphan": ["/lonely/"]}}))
        data, _ = self.check()
        self.assertEqual(data["graph"]["orphans"] if "graph" in data else data["orphans"], [])

    def test_canonical_copy_is_not_in_the_json(self):
        self.page("", "Home", f'<p>{prose_g11(1, 200)}</p><a href="/a/">a</a>')
        self.page("a", "Aaa", f'<p>{prose_g11(2, 200)}</p><a href="/">home</a>')
        self.page("a/print", "Aaa", f'<p>{prose_g11(2, 200)}</p>',
                  head=f'<link rel="canonical" href="{SITE}/a/">')
        data, _ = self.check()
        orphans = data["graph"]["orphans"] if "graph" in data else data["orphans"]
        self.assertEqual(orphans, [])


class HomeAndSiteArguments(SiteG11):
    def build(self):
        self.page("", "Home", f'<p>{prose_g11(1, 200)}</p><a href="/en/">en</a>')
        self.page("en", "English", f'<p>{prose_g11(2, 200)}</p><a href="/">home</a>')

    def test_relative_home_is_resolved_against_site(self):
        self.build()
        args = mock.Mock(home="/en/", site=SITE + "/")
        pages, _ = core.load_pages(self.dir, SITE + "/")
        self.assertEqual(cli._home_url(args, pages), SITE + "/en/")

    def test_missing_home_is_an_error(self):
        self.build()
        args = mock.Mock(home=SITE + "/nonexist/", site=SITE + "/")
        pages, _ = core.load_pages(self.dir, SITE + "/")
        with self.assertRaises(SourceError):
            cli._home_url(args, pages)

    def test_site_with_index_html_is_the_directory(self):
        self.assertEqual(core.check_site_url("http://demo.example/docs/index.html"),
                         "http://demo.example/docs/")


# ============================================================================
# test_template_risk.py
#
# Риск по шаблону.
#
# Двести находок на сайте ничего не говорят о том, какой шаблон чинить первым.
# Шаблон городов, где у каждой третьей страницы закрыт индекс, опаснее блога
# с длинными заголовками, даже если находок в блоге больше. Поэтому `check`
# считает по каждому шаблону адресов долю страниц с критичным и с вниманием,
# три самых частых кода и риск 0–100.
# ============================================================================


SITE_TEMPLATERISK = "https://example.com"


def fake(pattern, n):
    return [SimpleNamespace(url=f"{SITE_TEMPLATERISK}/{pattern}/p{i}/") for i in range(n)]


class Formula(unittest.TestCase):
    def test_every_page_with_the_most_severe_critical_scores_100(self):
        pages = fake("city", 10)
        issues = [("critical", p.url, "stale-event", "x") for p in pages]
        got = checks.template_risk(issues, pages)
        self.assertEqual(got[0]["risk"], 100)
        self.assertEqual(got[0]["critical_share"], 1.0)

    def test_share_and_weight_both_count(self):
        # orphan: вес 6 → тяжесть 1 − 6/40 = 0.85; задеты 4 из 10 → 34.
        pages = fake("city", 10)
        issues = [("critical", p.url, "orphan", "x") for p in pages[:4]]
        got = checks.template_risk(issues, pages)[0]
        self.assertEqual(got["risk"], 34)
        self.assertEqual(got["critical_share"], 0.4)
        self.assertEqual(got["warning_share"], 0.0)

    def test_warnings_weigh_less_than_criticals(self):
        # deep: вес 16 → 0.3 × (1 − 16/40) = 0.18 на каждой странице → 18.
        pages = fake("city", 10)
        issues = [("warning", p.url, "deep", "x") for p in pages]
        got = checks.template_risk(issues, pages)[0]
        self.assertEqual(got["risk"], 18)
        self.assertEqual(got["warning_share"], 1.0)

    def test_a_page_counts_once_by_its_worst_finding(self):
        pages = fake("city", 10)
        issues = ([("critical", p.url, "stale-event", "x") for p in pages]
                  + [("warning", p.url, "deep", "x") for p in pages])
        self.assertEqual(checks.template_risk(issues, pages)[0]["risk"], 100)

    def test_unknown_codes_are_treated_as_mild(self):
        pages = fake("city", 10)
        issues = [("critical", p.url, "never-heard-of-it", "x") for p in pages]
        self.assertEqual(checks.template_risk(issues, pages)[0]["risk"], 50)

    def test_info_does_not_add_risk(self):
        pages = fake("city", 10)
        issues = [("info", p.url, "similar", "x") for p in pages]
        got = checks.template_risk(issues, pages)[0]
        self.assertEqual(got["risk"], 0)
        self.assertEqual(got["top_codes"], [])


class Grouping(unittest.TestCase):
    def test_ordering_is_by_risk_then_size(self):
        pages = fake("city", 12) + fake("blog", 10) + fake("shop", 15)
        issues = ([("critical", p.url, "noindex", "x") for p in pages[:12]]
                  + [("warning", p.url, "deep", "x") for p in pages[12:22]])
        got = checks.template_risk(issues, pages)
        self.assertEqual([t["pattern"] for t in got], ["/city/*/", "/blog/*/", "/shop/*/"])
        self.assertGreater(got[0]["risk"], got[1]["risk"])
        self.assertEqual(got[2]["risk"], 0)

    def test_small_patterns_go_to_other(self):
        pages = (fake("city", 10) + fake("blog", 3) + fake("about", 1)
                 + [SimpleNamespace(url=SITE_TEMPLATERISK + "/")])
        got = {t["pattern"]: t for t in checks.template_risk([], pages)}
        self.assertEqual(set(got), {"/city/*/", "other"})
        self.assertEqual(got["other"]["pages"], 5)

    def test_no_pattern_of_ten_pages_means_no_templates(self):
        pages = fake("city", 9) + fake("blog", 9)
        issues = [("critical", p.url, "noindex", "x") for p in pages]
        self.assertEqual(checks.template_risk(issues, pages), [])

    def test_top_codes_are_three_by_count(self):
        pages = fake("city", 10)
        issues = ([("critical", p.url, "thin", "x") for p in pages]
                  + [("warning", p.url, "deep", "x") for p in pages[:6]]
                  + [("warning", p.url, "title-long", "x") for p in pages[:4]]
                  + [("warning", p.url, "vague-anchor", "x") for p in pages[:2]])
        got = checks.template_risk(issues, pages)[0]
        self.assertEqual(got["top_codes"], [{"code": "thin", "count": 10},
                                            {"code": "deep", "count": 6},
                                            {"code": "title-long", "count": 4}])

    def test_site_level_findings_belong_to_no_template(self):
        pages = fake("city", 10)
        issues = [("critical", "robots.txt", "robots-blocks-all", "x"),
                  ("critical", "", "ai-crawler-blocked", "x")]
        self.assertEqual(checks.template_risk(issues, pages)[0]["risk"], 0)


def page(title, body):
    return (f"<!doctype html><html lang=\"ru\"><head><title>{title}</title>"
            "<meta name=\"description\" content=\"Аренда техники в городе, цены и условия\">"
            f"</head><body><main><h1>{title}</h1><p>{body}</p>"
            "<a href=\"/\">Главная</a></main></body></html>")


class InCheck(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-risk-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.site = os.path.join(self.dir, "site")
        links = "".join(f'<a href="/city/c{i}/">Город {i}</a> ' for i in range(12))
        self.write("index.html", page("Аренда техники", "Каталог. " + links))

    def write(self, name, text):
        path = os.path.join(self.site, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def check(self):
        out = os.path.join(self.dir, "r.json")
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["check", self.site, "--site", SITE_TEMPLATERISK, "--out", out])
        with open(out, encoding="utf-8") as fh:
            return code, stdout.getvalue(), json.load(fh)

    def test_templates_reach_json_console_and_html(self):
        for i in range(12):
            robots = '<meta name="robots" content="noindex">' if i < 6 else ""
            self.write(f"city/c{i}/index.html",
                       page(f"Аренда в городе {i}", f"Город номер {i}. " * 40)
                       .replace("<head>", "<head>" + robots))
        code, out, data = self.check()
        self.assertEqual(code, 0)
        self.assertEqual(data["schema"], 2)
        templates = data["templates"]
        city = [t for t in templates if t["pattern"] == "/city/*/"][0]
        self.assertEqual(set(city), {"pattern", "pages", "critical_share",
                                     "warning_share", "top_codes", "risk"})
        self.assertEqual(city["pages"], 12)
        self.assertGreaterEqual(city["critical_share"], 0.5)
        self.assertIn("noindex", [c["code"] for c in city["top_codes"]])
        self.assertIn("Самые рискованные шаблоны", out)
        self.assertIn("/city/*/", out.split("Самые рискованные шаблоны")[1])
        with open(os.path.join(self.dir, "r.html"), encoding="utf-8") as fh:
            html = fh.read()
        self.assertIn("Риск по шаблонам", html)
        self.assertIn("/city/*/", html)

    def test_a_site_without_big_templates_prints_nothing_extra(self):
        for i in range(5):
            self.write(f"city/c{i}/index.html",
                       page(f"Аренда в городе {i}", f"Город номер {i}. " * 40))
        code, out, data = self.check()
        self.assertEqual(data["templates"], [])
        self.assertNotIn("Самые рискованные шаблоны", out)
        with open(os.path.join(self.dir, "r.html"), encoding="utf-8") as fh:
            self.assertNotIn("Риск по шаблонам", fh.read())


# ============================================================================
# test_template_units.py
#
# Шаблон как единица.
#
# Правило «чинить один раз в шаблоне» раньше требовало, чтобы находка стояла
# на 90% *всех* страниц. На программном сайте шаблонов несколько: 170 страниц
# `/plumbing/<город>/` живут рядом с 30 записями блога. Дефект городского
# шаблона покрывает 85% сайта и 100% своего шаблона — и сворачиваться должен
# по шаблону, а не по сайту. При этом запись блога с той же находкой — своя
# беда страницы и в наряд шаблона не уходит.
# ============================================================================


SITE_TEMPLATEUNITS = "https://example.com"
CITIES = [f"city{i}" for i in range(170)]
POSTS = [f"post{i}" for i in range(30)]


def fake_pages():
    return ([SimpleNamespace(url=f"{SITE_TEMPLATEUNITS}/plumbing/{c}/", lang="en") for c in CITIES]
            + [SimpleNamespace(url=f"{SITE_TEMPLATEUNITS}/blog/{p}/", lang="en") for p in POSTS])


class Clusters(unittest.TestCase):
    def test_a_defect_of_one_template_is_one_note(self):
        pages = fake_pages()
        issues = [("info", f"{SITE_TEMPLATEUNITS}/plumbing/{c}/", "no-question-headings", "x")
                  for c in CITIES]
        notes = checks.template_wide(issues, len(pages), pages=pages)
        self.assertEqual(len(notes), 1)
        self.assertIn("no-question-headings", notes[0])
        self.assertIn("/plumbing/*/", notes[0])
        self.assertEqual(len(notes[0].urls), 170)

    def test_scattered_findings_are_not_a_template(self):
        pages = fake_pages()
        issues = [("info", f"{SITE_TEMPLATEUNITS}/plumbing/{c}/", "no-question-headings", "x")
                  for c in CITIES[:100]]
        self.assertEqual(checks.template_wide(issues, len(pages), pages=pages), [])

    def test_a_small_group_is_not_a_template(self):
        pages = ([SimpleNamespace(url=f"{SITE_TEMPLATEUNITS}/tools/t{i}/", lang="") for i in range(10)]
                 + [SimpleNamespace(url=f"{SITE_TEMPLATEUNITS}/p{i}/", lang="") for i in range(30)])
        issues = [("info", f"{SITE_TEMPLATEUNITS}/tools/t{i}/", "no-faq", "x") for i in range(10)]
        self.assertEqual(checks.template_wide(issues, len(pages), pages=pages), [])

    def test_site_wide_is_said_once(self):
        pages = fake_pages()
        issues = [("info", p.url, "vague-anchor", "x") for p in pages]
        notes = checks.template_wide(issues, len(pages), pages=pages)
        self.assertEqual(len(notes), 1)
        self.assertNotIn("/*/", notes[0])


def html_templateunits(title):
    return (f'<!doctype html><html lang="en"><head><title>{title}</title>'
            '<meta name="description" content="a description long enough for the check">'
            f'</head><body><main><h1>{title}</h1><p>{"word " * 60}</p>'
            '<a href="/">Home</a></main></body></html>')


class Briefs(unittest.TestCase):
    def test_only_the_template_pages_are_collapsed(self):
        root = tempfile.mkdtemp(prefix="indexgap-units-")
        self.addCleanup(shutil.rmtree, root, True)
        files = {f"plumbing/{c}/index.html": html_templateunits(f"Plumbers {c}") for c in CITIES[:25]}
        files.update({f"blog/{p}/index.html": html_templateunits(f"Post {p}") for p in POSTS[:5]})
        for rel, text in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        pages, _ = core.load_pages(root, SITE_TEMPLATEUNITS)
        issues = [("info", p.url, "no-question-headings", "нет вопросов")
                  for p in pages if "/plumbing/" in p.url]
        blog = next(p.url for p in pages if "/blog/" in p.url)
        issues.append(("info", blog, "no-question-headings", "нет вопросов"))
        notes = checks.template_wide(issues, len(pages), pages=pages)
        self.assertEqual(len(notes), 1)
        briefs = repair.build(pages, {"issues": issues}, template_notes=notes)
        kinds = sorted(b["kind"] for b in briefs)
        self.assertEqual(kinds, ["page", "template"])
        page = next(b for b in briefs if b["kind"] == "page")
        self.assertIn("no-question-headings", page["body"])


# ============================================================================
# test_template_blocks.py
#
# Что прогон по живому сайту событий увидел вместе с таблицами и оставил на потом.
#
# * `no-question-headings` считал заголовки шаблона вместе с заголовками
#   статьи: колонки подвала («Platform», «Blog») стоят на 86 страницах из 87,
#   призыв к действию — на 83, «Keep reading» — на 82. У медианной страницы
#   40% подзаголовков приходили из шаблона, и доля вопросов занижалась везде.
# * `vague-anchor` мерил «ROI» и «FAQ» длиной: меньше четырёх знаков —
#   «неинформативно». Аббревиатура заглавными — обычная подпись пункта меню.
# * `<h5>`, `<h6>`, `<figcaption>`, `<blockquote>` и `<br><br>` не заканчивали
#   абзац: подпись к рисунку склеивалась с текстом вокруг.
# * В Markdown текст сразу под заголовком, без пустой строки, в абзацы не
#   попадал, а нумерованный список не считался списком.
# ============================================================================


SITE_TEMPLATEBLOCKS = "https://example.com"
PROSE = ("Смена экскаватора стоит 18000 рублей за восемь часов работы на объекте, "
         "включая доставку техники в пределах города и работу машиниста.")


def doc(main, after=""):
    return ("<!doctype html><html lang=\"en\"><head><title>Event reports</title></head>"
            f"<body><header><a href=\"/\">Acme Events</a></header>"
            f"<main><article><h1>Event reports</h1>{main}</article></main>{after}"
            "</body></html>")


class Fixture(unittest.TestCase):
    def page(self, text, name="index.html"):
        root = tempfile.mkdtemp(prefix="indexgap-template-")
        self.addCleanup(shutil.rmtree, root, True)
        with open(os.path.join(root, name), "w", encoding="utf-8") as fh:
            fh.write(text)
        return core.load_pages(root, SITE_TEMPLATEBLOCKS)[0][0]

    def codes(self, page):
        return [i[2] for i in aeo.check_extractable(page)]


class TemplateHeadings(Fixture):
    """Устройство страницы сайта событий: вставки в <aside>, колонки в <footer>."""

    ARTICLE = (f"<h2>Who reads event reports?</h2><p>{PROSE}</p>"
               f"<h2>How often should each report go out?</h2><p>{PROSE}</p>"
               f"<h2>Where Acme Events fits</h2><p>{PROSE}</p>"
               f"<h2>See the records behind a report</h2><p>{PROSE}</p>")
    TEMPLATE_IN_MAIN = ("<aside class=\"article-related\"><h2>Keep reading</h2>"
                        "<a href=\"/a\">Event budgets explained</a></aside>"
                        "<aside class=\"article-cta\"><h2>See events, spend, and deals "
                        "in one view</h2></aside>")
    FOOTER = ("<footer><h3 class=\"footer-heading\">Platform</h3>"
              "<h3 class=\"footer-heading\">Blog</h3>"
              "<h3 class=\"footer-heading\">Company</h3></footer>")

    def test_aside_and_footer_headings_are_not_the_article(self):
        page = self.page(doc(self.ARTICLE + self.TEMPLATE_IN_MAIN, self.FOOTER))
        # Две из четырёх — вопросы. С шаблоном было бы две из девяти.
        self.assertNotIn("no-question-headings", self.codes(page))

    def test_headings_of_the_page_are_all_still_collected(self):
        page = self.page(doc(self.ARTICLE + self.TEMPLATE_IN_MAIN, self.FOOTER))
        # `no-h1`, `many-h1` и повторяющийся скелет читают полный список.
        self.assertIn((3, "Platform"), page.headings)
        self.assertIn((2, "Keep reading"), page.headings)

    def test_an_article_without_questions_is_still_reported(self):
        article = "".join(f"<h2>Section {n}</h2><p>{PROSE}</p>" for n in range(4))
        page = self.page(doc(article + self.TEMPLATE_IN_MAIN, self.FOOTER))
        self.assertIn("no-question-headings", self.codes(page))

    def test_template_alone_does_not_make_the_page_judged(self):
        # Подзаголовков у статьи один, остальное — шаблон: судить не о чем.
        page = self.page(doc(f"<h2>Overview</h2><p>{PROSE}</p>" + self.TEMPLATE_IN_MAIN,
                             self.FOOTER))
        self.assertNotIn("no-question-headings", self.codes(page))

    def test_aside_written_in_the_article_body_is_still_template(self):
        # <aside> посреди статьи — врезка, а не раздел статьи.
        page = self.page(doc(self.ARTICLE[:120] + "<aside><h2>Related</h2></aside>"
                             + self.ARTICLE[120:]))
        self.assertNotIn((2, "Related"), page.outline)


class Abbreviations(unittest.TestCase):
    def vague(self, *anchors):
        page = core.Page(path="index.html", url=SITE_TEMPLATEBLOCKS + "/", anchors=list(anchors))
        issues = [i for i in content.check_brief([page]) if i[2] == "vague-anchor"]
        return issues[0][3] if issues else ""

    def test_capital_abbreviations_are_labels(self):
        self.assertEqual(self.vague("FAQ", "ROI", "API", "CRM", "ЖКХ"), "")

    def test_short_lowercase_words_still_count(self):
        self.assertIn("«тут»", self.vague("тут", "FAQ"))

    def test_one_capital_letter_is_not_an_abbreviation(self):
        self.assertIn("«A»", self.vague("A"))


class ParagraphEnds(Fixture):
    def paragraphs(self, body):
        return self.page(doc(body)).paragraphs

    def test_h5_and_h6_end_a_paragraph_and_are_headings(self):
        page = self.page(doc(f"<div>{PROSE}<h5>Small heading</h5>{PROSE}"
                             f"<h6>Smaller</h6>{PROSE}</div>"))
        self.assertEqual(page.paragraphs, [PROSE] * 3)
        self.assertIn((5, "Small heading"), page.headings)
        self.assertIn((6, "Smaller"), page.headings)

    def test_figcaption_is_its_own_block(self):
        got = self.paragraphs(f"<div>{PROSE}<figure><img src=\"a.png\" alt=\"a\">"
                              f"<figcaption>Рисунок 1. Экскаватор</figcaption></figure>"
                              f"{PROSE}</div>")
        self.assertEqual(got, [PROSE, "Рисунок 1. Экскаватор", PROSE])

    def test_blockquote_is_its_own_block(self):
        got = self.paragraphs(f"<div>{PROSE}<blockquote>Цитата клиента</blockquote>"
                              f"{PROSE}</div>")
        self.assertEqual(got, [PROSE, "Цитата клиента", PROSE])

    def test_double_br_ends_a_paragraph_single_does_not(self):
        got = self.paragraphs(f"<div>{PROSE}<br><br>{PROSE}<br>{PROSE}</div>")
        self.assertEqual(got, [PROSE, PROSE + " " + PROSE])

    def test_br_with_whitespace_between_still_ends_it(self):
        got = self.paragraphs(f"<div>{PROSE}<br>\n  <br/>{PROSE}</div>")
        self.assertEqual(got, [PROSE, PROSE])


class MarkdownBlocks(Fixture):
    def md(self, body):
        return self.page("---\ntitle: Аренда\n---\n" + body, name="page.md")

    def test_text_right_under_a_heading_is_a_paragraph(self):
        page = self.md(f"# Аренда\n\n## Цены\n{PROSE}\n")
        self.assertEqual(page.paragraphs, [PROSE])

    def test_numbered_list_is_a_list(self):
        words = " ".join(["слово"] * 420)
        page = self.md(f"{words}\n\n1. Первый шаг\n2. Второй шаг\n3. Третий шаг\n")
        self.assertEqual(page.blocks["li"], 3)
        self.assertNotIn("no-structure", self.codes(page))

    def test_table_inside_a_blockquote_is_not_a_paragraph(self):
        rows = "\n".join(f"> | Тариф {i} | {i * 1000} рублей за смену |" for i in range(40))
        page = self.md(f"{PROSE}\n\n> | Тариф | Цена |\n> |---|---|\n{rows}\n")
        self.assertEqual(page.paragraphs, [PROSE])
        self.assertEqual(page.blocks["table"], 1)


if __name__ == "__main__":
    unittest.main()


class WindowsLineEndings(Fixture):
    """
    Первый прогон на Windows: Markdown с CRLF делился на блоки неверно —
    `\\r\\n\\r\\n` не похоже на пустую строку, и весь файл был одним абзацем.
    """

    def test_crlf_markdown_has_the_same_blocks(self):
        body = f"# Аренда\n\n{PROSE}\n\n- первый пункт\n- второй пункт\n\n{PROSE}\n"
        root = tempfile.mkdtemp(prefix="indexgap-crlf-")
        self.addCleanup(shutil.rmtree, root, True)
        for name, newline in (("unix.md", "\n"), ("dos.md", "\r\n")):
            with open(os.path.join(root, name), "w", encoding="utf-8", newline=newline) as fh:
                fh.write("---\ntitle: Аренда\n---\n" + body)
        pages = {os.path.basename(p.path): p for p in core.load_pages(root, SITE_TEMPLATEBLOCKS)[0]}
        self.assertEqual(pages["dos.md"].paragraphs, pages["unix.md"].paragraphs)
        self.assertEqual(pages["dos.md"].blocks["li"], 2)


# ============================================================================
# test_slots.py
#
# Незаполненные слоты шаблона: самая программная из ошибок программных страниц.
#
# Три ревьюера из четырёх пришли к одному: `{{city}}`, `{city}`, `%CITY%`,
# `undefined`, `NaN`, `[object Object]`, «Plumbing in , TX», lorem ipsum и
# «As an AI language model» проходили молча. Описание пакета обещает «швы
# шаблона», а ловились только его собственные метки брифа.
#
# Ложные тревоги здесь легко устроить, и тесты на них — половина файла: код
# в `<pre>`/`<code>`, формулы TeX, слово «None» в обычной фразе, документация
# по JavaScript, где «undefined» — предмет текста, и исходники Markdown, в
# которых `{{ }}` — законный синтаксис Hugo и Jekyll.
# ============================================================================


SITE_SLOTS = "https://example.com"
TEXT = ("Plumbers in Austin fix leaks, unclog drains and install water heaters. "
        "Most visits take under two hours, and every job comes with a written quote.")


def html_slots(body, title="Plumbers in Austin, TX", description="Licensed plumbers in Austin",
         h1="Plumbers in Austin", jsonld=None):
    ld = (f'<script type="application/ld+json">{json.dumps(jsonld)}</script>'
          if jsonld else "")
    return (f"<!doctype html><html lang=\"en\"><head><title>{title}</title>"
            f"<meta name=\"description\" content=\"{description}\">{ld}</head>"
            f"<body><main><h1>{h1}</h1>{body}</main></body></html>")


class Slots(unittest.TestCase):
    def pages(self, files):
        root = tempfile.mkdtemp(prefix="indexgap-slots-")
        self.addCleanup(shutil.rmtree, root, True)
        for name, text in files.items():
            path = os.path.join(root, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        return core.load_pages(root, SITE_SLOTS)[0]

    def found(self, text, name="index.html", fields=()):
        issues = content.check_slots(self.pages({name: text}), fields=fields)
        return [(level, code, message) for level, _, code, message in issues]

    def codes(self, *args, **kw):
        return [(level, code) for level, code, _ in self.found(*args, **kw)]

    # -- ловится -----------------------------------------------------------

    def test_template_syntax_in_the_text(self):
        for slot in ("{{city}}", "{{ city.name }}", "{city}", "${city}", "%CITY%",
                     "{% if city %}"):
            with self.subTest(slot=slot):
                got = self.found(html_slots(f"<p>{TEXT} Call our {slot} team today.</p>"))
                self.assertEqual([(l, c) for l, c, _ in got], [("critical", "unfilled-slot")])
                self.assertIn(slot.strip(), got[0][2])

    def test_template_syntax_in_title_description_and_h1(self):
        self.assertIn(("critical", "unfilled-slot"),
                      self.codes(html_slots(f"<p>{TEXT}</p>", title="Plumbers in {{city}}")))
        self.assertIn(("critical", "unfilled-slot"),
                      self.codes(html_slots(f"<p>{TEXT}</p>", description="Best %SERVICE% near you")))
        self.assertIn(("critical", "unfilled-slot"),
                      self.codes(html_slots(f"<p>{TEXT}</p>", h1="Plumbers in {City}")))

    def test_values_the_code_failed_to_fill(self):
        for title in ("Plumbers in undefined", "NaN plumbers in Austin",
                      "Plumbers in Austin, null", "Plumbers in None"):
            with self.subTest(title=title):
                self.assertIn(("critical", "unfilled-slot"),
                              self.codes(html_slots(f"<p>{TEXT}</p>", title=title)))
        self.assertIn(("critical", "unfilled-slot"),
                      self.codes(html_slots(f"<p>{TEXT} Price from [object Object].</p>")))
        self.assertIn(("critical", "unfilled-slot"),
                      self.codes(html_slots(f"<p>{TEXT} Average cost: $NaN per hour.</p>")))

    def test_an_empty_slot_in_the_title(self):
        self.assertIn(("warning", "unfilled-slot"),
                      self.codes(html_slots(f"<p>{TEXT}</p>", title="Plumbers in , TX")))
        self.assertIn(("warning", "unfilled-slot"),
                      self.codes(html_slots(f"<p>{TEXT}</p>", title=" | Acme Plumbing")))

    def test_jsonld_values(self):
        ld = {"@context": "https://schema.org", "@type": "LocalBusiness",
              "name": "Acme {{city}}", "address": {"addressLocality": "undefined"}}
        self.assertIn(("critical", "unfilled-slot"),
                      self.codes(html_slots(f"<p>{TEXT}</p>", jsonld=ld)))

    def test_lorem_ipsum(self):
        self.assertIn(("warning", "unfilled-slot"), self.codes(html_slots(
            f"<p>{TEXT}</p><p>Lorem ipsum dolor sit amet, consectetur adipiscing.</p>")))

    def test_column_names_of_the_dataset_in_brackets(self):
        page = html_slots(f"<p>{TEXT} Serving [City] since 1999.</p>")
        self.assertEqual(self.codes(page), [])
        self.assertEqual(self.codes(page, fields=["city", "service"]),
                         [("critical", "unfilled-slot")])

    def test_llm_leftovers(self):
        for phrase in ("As an AI language model, I cannot verify prices.",
                       "Certainly! Here is a rewritten version of the page:",
                       "Конечно! Вот переписанный текст:"):
            with self.subTest(phrase=phrase):
                self.assertEqual(self.codes(html_slots(f"<p>{TEXT}</p><p>{phrase}</p>")),
                                 [("warning", "llm-leftover")])

    def test_mojibake(self):
        self.assertEqual(self.codes(html_slots(f"<p>{TEXT} Weâ€™re open daily. CafÃ© nearby.</p>")),
                         [("warning", "mojibake")])

    def test_one_finding_per_page_and_kind(self):
        got = self.found(html_slots(f"<p>{TEXT} {{{{city}}}} and {{{{state}}}} and %ZIP%.</p>",
                              title="Plumbers in {{city}}"))
        self.assertEqual(len(got), 1)

    # -- не ловится --------------------------------------------------------

    def test_code_blocks_are_not_text(self):
        body = (f"<p>{TEXT}</p><pre>{{{{ city }}}} ${{city}} undefined NaN</pre>"
                "<p>Use <code>{{city}}</code> or <code>%CITY%</code> in your template.</p>")
        self.assertEqual(self.codes(html_slots(body)), [])

    def test_scripts_and_templates_are_not_text(self):
        body = (f"<p>{TEXT}</p><script>var t = '{{{{city}}}}'; x = undefined;</script>"
                "<template><p>{{city}}</p></template><!-- {{city}} -->")
        self.assertEqual(self.codes(html_slots(body)), [])

    def test_tex_formulas_are_not_slots(self):
        body = f"<p>{TEXT} The ratio is $\\frac{{a}}{{b}}$ and $x^{{n}}$ for every n.</p>"
        self.assertEqual(self.codes(html_slots(body)), [])

    def test_ordinary_words(self):
        body = (f"<p>{TEXT} None of our plumbers charge for a call-out. "
                "In JavaScript a missing property is undefined, and 0/0 is NaN.</p>")
        self.assertEqual(self.codes(html_slots(body)), [])

    def test_a_preposition_ending_a_question_is_not_an_empty_slot(self):
        # a live events site: «Where do non-dues revenue numbers come from?»
        for value in ("Where do non-dues revenue numbers come from?",
                      "What is it made of.", "Pick-up lines to flirt in: a list"):
            with self.subTest(value=value):
                self.assertEqual(self.codes(html_slots(f"<p>{TEXT}</p>", h1=value,
                                                 description=value)), [])

    def test_percent_and_braces_in_prose(self):
        body = (f"<p>{TEXT} Save 20% on repairs, 10% on parts. A set {{1, 2, 3}} "
                "has three items. Ages {18+} only.</p>")
        self.assertEqual(self.codes(html_slots(body)), [])

    def test_markdown_sources_may_hold_template_syntax(self):
        md = ("---\ntitle: Plumbers\n---\n# Plumbers\n\n" + TEXT +
              " {{< figure src=\"a.png\" >}} and {{ site.title }} and {% include x.html %}\n")
        self.assertEqual(self.codes(md, name="plumbers.md"), [])

    def test_markdown_sources_still_get_lorem_and_llm(self):
        md = "---\ntitle: Plumbers\n---\n# Plumbers\n\n" + TEXT + " Lorem ipsum dolor sit amet.\n"
        self.assertEqual(self.codes(md, name="plumbers.md"), [("warning", "unfilled-slot")])

    def test_names_from_the_corpus_are_not_slots(self):
        # graphql-dotnet, dplyr, supplychain-attack-data, evan-moon.github.io
        for title in ("GraphQL for .NET", "Configuration in .editorconfig",
                      "Use pick() or across() in group_by()"):
            with self.subTest(title=title):
                self.assertEqual(self.codes(html_slots(f"<p>{TEXT}</p>", title=title, h1=title)), [])
        body = (f"<p>{TEXT} The payload is written to %LOCALAPPDATA% and %TEMP%. "
                "For sets {C} and {D} the union is {C, D}.</p>")
        self.assertEqual(self.codes(html_slots(body)), [])

    def test_documentation_topics_in_headings_are_not_slots(self):
        # Корпус: 44 страницы на пяти сайтах про JS, TS, SQL и Python.
        for title in ("null vs undefined in TypeScript", "Handling None values",
                      "Why NaN !== NaN", "IS NULL and IS NOT NULL"):
            with self.subTest(title=title):
                self.assertNotIn(("critical", "unfilled-slot"),
                                 self.codes(html_slots(f"<p>{TEXT}</p>", title=title, h1=title)))

    def test_placeholder_notation_on_a_documentation_page(self):
        # `{FOLDER_NAME}`, `${period}`, `{{ft^2}}`, `%C6H6%` — авторская нотация
        # на странице с примерами кода, а не шов генератора.
        for slot in ("{FOLDER_NAME}", "${period}", "%C6H6%"):
            with self.subTest(slot=slot):
                page = html_slots(f"<p>{TEXT} Replace {slot} with yours.</p><pre>cp a b</pre>")
                self.assertNotIn(("critical", "unfilled-slot"), self.codes(page))
        page = html_slots(f"<p>{TEXT} Units like {{{{ft^2}}}} render as superscript.</p>")
        self.assertEqual(self.codes(page), [])

    def test_the_dataset_decides_whose_variable_it_is(self):
        page = html_slots(f"<p>{TEXT} Replace {{FOLDER_NAME}} with yours.</p>")
        self.assertNotIn(("critical", "unfilled-slot"),
                         self.codes(page, fields=["city", "service"]))
        page = html_slots(f"<p>{TEXT} Call our {{{{city}}}} team.</p><pre>x</pre>")
        self.assertIn(("critical", "unfilled-slot"), self.codes(page, fields=["city"]))

    def test_a_clean_page(self):
        self.assertEqual(self.codes(html_slots(f"<p>{TEXT}</p>")), [])


if __name__ == "__main__":
    unittest.main()
