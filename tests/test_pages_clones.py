# -*- coding: utf-8 -*-
"""
Клоны и дубли: группы похожих страниц, полнота LSH, поведение на больших сайтах.

Собрано из:
- test_127_scale.py — 1.27: поведение на больших сайтах.
- test_129_g10.py — 1.29, g10: клоны шаблона, которые сходство по шинглам прятало.
- test_130_dups.py — 1.30, dups: большие группы клонов, полнота LSH и скелет шаблона.
- test_city_clones.py — Город поменяли, остальное — то же: главное обещание пакета.
- test_review_crosspage.py — Сравнение страниц между собой: находки ревью десяти агентов.
"""

from contextlib import redirect_stdout
import io
import json
import os
import random
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

import language  # noqa: F401  — закрепляет русский язык вывода

from indexgap import checks, cli, content, core


# ============================================================================
# test_127_scale.py
#
# 1.27: поведение на больших сайтах.
#
# * LSH: переполненная корзина сравнивалась только с первым по алфавиту адресом.
#   Близнец каждой страницы зависел от выборки — удалили одну страницу, и
#   --baseline называл новой каждую находку группы. Корзина, переполненная
#   общим словарём, теряла настоящие пары клонов и при этом печатала заметку
#   «группы оказались похожи» на сайте без единой похожей пары.
# * Шаблонность по разделу не работала для плоских адресов `/rent-alpha/`.
# * Проверка одинакового начала текста была квадратичной.
# ============================================================================


SITE = "https://demo.example"

VOCABULARY = ("river market station quarter harbour bridge tram museum park school "
              "hospital bakery office landlord deposit contract heating balcony "
              "kitchen garden street viewing folder payslip registration passport "
              "neighbour courtyard elevator garage bicycle library theatre square "
              "festival winter summer autumn spring rain wind snow sunshine cafe "
              "restaurant gallery").split()


def prose(seed, n):
    rnd = random.Random(seed)
    return [rnd.choice(VOCABULARY) for _ in range(n)]


def page(url, words):
    return core.Page(path=url, url=SITE + url, text=" ".join(words))


def run_check(folder, *extra):
    out = os.path.join(folder, "r.json")
    with mock.patch.object(sys, "stdout", io.StringIO()) as printed:
        try:
            cli.main(["check", folder, "--site", SITE, "--out", out, *extra])
        except SystemExit:
            pass
    with open(out, encoding="utf-8") as fh:
        return json.load(fh), printed.getvalue()


def write(root, path, html):
    target = os.path.join(root, path, "index.html") if path else os.path.join(root, "index.html")
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as fh:
        fh.write(html)


def doc(title, body):
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<title>{title} for the demo site</title>'
            f'<meta name="description" content="{title}: a page of the demo site '
            'written to test how templates are found on a larger site.">'
            f'</head><body><main><h1>{title}</h1>{body}</main></body></html>')


class SharedVocabulary(unittest.TestCase):
    """Все страницы написаны одним словарём: корзина полос по словам переполнена."""

    def pages(self, filler):
        out = []
        for k in range(12):
            base = prose(1000 + k, 300)
            for side, city in enumerate(("Alpha", "Beta")):
                words = []
                for i, w in enumerate(base):
                    words.append(w)
                    if i % 25 == 0:
                        words.append(city)
                out.append(page(f"/pair/{k:02d}-{side}/", words))
        for n in range(filler):
            out.append(page(f"/town/{n:04d}/", prose(5000 + n, 300)))
        return out

    def test_clone_pairs_are_not_lost(self):
        pages = self.pages(230)
        got = checks.find_near_duplicates(pages, {"exact_below": 50})
        self.assertEqual(got["method_id"], "lsh")
        dupes = {(a.url, b.url) for a, b, j in got["pairs"] if j >= 0.8}
        exact = checks.find_near_duplicates(pages, {"exact_below": 100000})
        self.assertEqual(dupes, {(a.url, b.url) for a, b, j in exact["pairs"] if j >= 0.8})
        self.assertEqual(len(dupes), 12)

    def test_no_alike_note_without_alike_pages(self):
        pages = [page(f"/town/{n:04d}/", prose(5000 + n, 300)) for n in range(260)]
        got = checks.find_near_duplicates(pages, {"exact_below": 50})
        self.assertEqual(got["method_id"], "lsh")
        self.assertEqual(got["pairs"], [])
        self.assertEqual(got["notes"], [])
        self.assertFalse(got["sampled_urls"])


class CloneGroupBaseline(unittest.TestCase):
    """Группа клонов больше корзины: удалили одну страницу — новых находок нет."""

    def build(self, root, skip=()):
        links = []
        for i in range(230):
            slug = f"city-{i:04d}"
            if slug in skip:
                continue
            body = (f"<p>A flat in Town{i} costs about {1000 + i} a month.</p>"
                    + "".join("<p>" + " ".join(prose(k, 60)) + ".</p>" for k in range(5))
                    + '<p><a href="/">Home</a></p>')
            write(root, f"rent/{slug}", doc(f"Renting in Town{i}", body))
            links.append(f'<a href="/rent/{slug}/">Town{i}</a>')
        write(root, "", doc("All cities", "<p>" + " ".join(prose(1, 200)) + "</p>" + " ".join(links)))
        with open(os.path.join(root, "indexgap.json"), "w") as fh:
            json.dump({"checks": {"exact_below": 50}}, fh)

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-127-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def test_removed_clone_gives_no_new_findings(self):
        old, new = os.path.join(self.dir, "old"), os.path.join(self.dir, "new")
        self.build(old)
        self.build(new, skip={"city-0000"})
        config = os.path.join(old, "indexgap.json")
        before, printed = run_check(old, "--no-aeo", "--config", config)
        self.assertEqual(before["duplicate_method"], "lsh")
        self.assertTrue(before["duplicates_sampled"])
        self.assertIn("выборка", printed)
        after, _ = run_check(new, "--no-aeo", "--config", config,
                             "--baseline", os.path.join(old, "r.json"))
        self.assertEqual(after["baseline"]["new"], [])
        gone = [i for i in after["baseline"]["fixed"] if i["code"] == "near-duplicate"]
        self.assertEqual([i["url"] for i in gone], [SITE + "/rent/city-0000/"])

    def test_pairwise_subject_still_compared(self):
        # Попарный режим не изменился: сменившийся близнец — новая находка.
        issue = ("critical", SITE + "/a/", "near-duplicate", "x")
        old = [{"level": "critical", "url": SITE + "/a/", "code": "near-duplicate",
                "message": "x", "subject": ["//demo.example/b"]}]
        from indexgap.subject import Said
        moved = (issue[0], issue[1], issue[2], Said("x", ["//demo.example/c"]))
        self.assertEqual(len(cli.compare_baseline([moved], old)["new"]), 1)


class FlatSection(unittest.TestCase):
    """Плоские адреса `/rent-cityN/` рядом с блогом: раздел — общее начало адреса."""

    def build(self, root, layout, guides):
        heads = ["What it costs", "Where to look", "How long it takes",
                 "Who to call", "What to bring"]
        opening = ("Renting a flat here starts with the same short checklist that "
                   "every tenant should read before signing anything at all.")
        links = []
        for n in range(20):
            body = f"<p>{opening}</p>" + "".join(
                f"<h2>{h}</h2><p>Text {n} about {h.lower()} here. "
                + " ".join(f"u{n}x{h[:3]}{k}" for k in range(40)) + "</p>" for h in heads)
            path = f"rent-city{n}" if layout == "flat" else f"rent/city{n}"
            links.append(path)
            write(root, path, doc(f"Renting in city{n}", body + '<a href="/">Home</a>'))
        for n in range(guides):
            body = (f"<p>Guide number {n} opens with its own sentence about topic {n} today.</p>"
                    f"<h2>Guide {n} part one</h2><p>Own words {n} for the first part.</p>"
                    f"<h2>Guide {n} part two</h2><p>More own words {n} for this guide.</p>")
            write(root, f"blog/g{n}", doc(f"Guide {n}", body + '<a href="/">Home</a>'))
            links.append(f"blog/g{n}")
        write(root, "", doc("Home", "<p>Home page words for this small demo site.</p>"
                            + "".join(f'<a href="/{x}/">{x}</a> ' for x in links)))

    def codes(self, layout, guides):
        root = tempfile.mkdtemp(prefix="indexgap-127-")
        self.addCleanup(shutil.rmtree, root, True)
        self.build(root, layout, guides)
        pages, _ = core.load_pages(root, SITE)
        got = content.check_template_seams(pages)
        return {code for _, _, code, _ in got["issues"]}

    def test_flat_like_nested(self):
        for guides in (20, 70):
            with self.subTest(guides=guides):
                self.assertEqual(self.codes("nested", guides),
                                 {"template-skeleton", "same-opening"})
                self.assertEqual(self.codes("flat", guides),
                                 {"template-skeleton", "same-opening"})

    def test_flat_slug_section_size(self):
        pages = [core.Page(path=u, url=SITE + u) for u in
                 ("/rent-a/", "/rent-b/", "/rent-c/", "/buy-a/", "/buy-b/", "/rent/", "/blog/x/")]
        size, name = content._section_counter(pages)([SITE + "/rent-a/", SITE + "/rent-b/"])
        # Страница-хаб /rent/ входит в раздел, как /rent/ во вложенной раскладке.
        self.assertEqual((size, name), (4, "/rent-"))
        # Разные начала и концы у страниц верхнего уровня — раздела нет.
        size, _ = content._section_counter(pages)([SITE + "/rent-a/", SITE + "/buy-b/"])
        self.assertEqual(size, 0)
        # С 1.30 общий конец адреса — тоже раздел (`/alpha-rent/`).
        size, name = content._section_counter(pages)([SITE + "/rent-a/", SITE + "/buy-a/"])
        self.assertEqual((size, name), (2, "/*-a/"))


class OpeningsScale(unittest.TestCase):
    """Тысячи страниц с разным началом текста — без перебора всего сайта на каждую."""

    def test_unique_openings_are_cheap(self):
        pages = [core.Page(path=f"/rent/c{i}/", url=f"{SITE}/rent/c{i}/",
                           text=f"A flat in Town{i} costs about {i} a month and the "
                                "deposit is two months of rent paid upfront.",
                           paragraphs=[f"A flat in Town{i} costs about {i} a month and the "
                                       "deposit is two months of rent paid upfront."])
                 for i in range(6000)]
        start = time.time()
        got = content.check_template_seams(pages)
        self.assertLess(time.time() - start, 10)
        self.assertFalse([i for i in got["issues"] if i[2] == "same-opening"])


# ============================================================================
# test_129_g10.py
#
# 1.29, g10: клоны шаблона, которые сходство по шинглам прятало.
#
# * дорвей, где город стоит через каждые пять слов, — сходство 0,1, ниже
#   порога перепроверки, и ни одной находки;
# * подстановки разной длины («Austin» и «St. Louis», «Ростове-на-Дону» и
#   «Уфе») не выравнивались после маскировки;
# * список соседних городов простым текстом с одним городом из двух слов;
# * региональные версии, убранные из дублей, считались «похожими парами»;
# * в режиме LSH пары клонов с тридцатью подстановками терялись целиком;
# * база, снятая попарно, против прогона LSH: пропавшие дубли — не исправления.
# ============================================================================


SITE_G10 = "https://example.com"


def html(title, body, head="", lang="en"):
    return (f"<!doctype html><html lang=\"{lang}\"><head><meta charset=\"utf-8\">"
            f"<title>{title}</title>{head}</head><body><main><h1>{title}</h1>{body}"
            "</main></body></html>")


class Site(unittest.TestCase):
    def build(self, files):
        root = tempfile.mkdtemp(prefix="indexgap-g10-")
        self.addCleanup(shutil.rmtree, root, True)
        for path, text in files.items():
            full = os.path.join(root, path.strip("/"), "index.html")
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8") as fh:
                fh.write(text)
        return root

    def pairs(self, files):
        pages = core.load_pages(self.build(files), SITE_G10)[0]
        words = checks.trimmed_words(pages)
        return checks.find_near_duplicates(pages, checks.CONFIG, words)["pairs"]

    def near(self, pairs):
        return {(a.url, b.url) for a, b, j in pairs if j >= checks.CONFIG["near_duplicate"]}


DOORWAY = ("<p>Need a plumber in {c}? Our {c} plumbers serve all of {c}, {st}. A typical "
           "call-out in {c} costs ${p} and an hourly rate in {st} is ${h}.</p>"
           "<p>Every {c} plumber we list is licensed in {st} and insured. Call a {c} plumber "
           "today for leaks, drains, water heaters and burst pipes in {c}.</p>"
           "<p>Emergency plumbing in {c} is available around the clock. Compare {c} quotes, "
           "read {c} reviews and book a {c} plumber online in minutes.</p>")
DOORWAY_CITIES = [("alpha", "Alphaville", "Northland", 120, 45),
                  ("beta", "Betatown", "Southland", 130, 50),
                  ("gamma", "Gammaburg", "Eastland", 140, 55),
                  ("delta", "Deltaport", "Westland", 150, 60)]


class DoorwayBelowFloor(Site):
    def test_slot_every_few_words_is_still_a_near_duplicate(self):
        files = {f"/city/{s}/": html(f"Plumbers in {c}", DOORWAY.format(c=c, st=st, p=p, h=h))
                 for s, c, st, p, h in DOORWAY_CITIES}
        self.assertEqual(len(self.near(self.pairs(files))), 6)

    def test_same_words_in_another_order_are_not(self):
        r = random.Random(7)
        base = ("copper pipes last for decades but cost more to install and need a skilled "
                "plumber with soldering tools while plastic ones are cheap").split() * 4
        files = {}
        for name in ("one", "two"):
            words = base[:]
            r.shuffle(words)
            files[f"/guide/{name}/"] = html("Pipes guide " + name, "<p>" + " ".join(words) + "</p>")
        self.assertEqual(self.near(self.pairs(files)), set())


TEMPLATE = ("<p>Looking for a reliable plumber in {c}, {st}? We list licensed and insured "
            "professionals in {c} who handle leaks, blocked drains, water heaters and burst "
            "pipes.</p><p>A typical call-out in {c} costs a fixed fee, and rates in {st} rise "
            "at night and on public holidays, so ask {c} plumbers for a written quote before "
            "the work starts.</p><p>Most plumbers in {c} answer within the hour. Before you "
            "call, find the main water valve and take a photo of the problem; it saves time on "
            "the first visit to your {c} home.</p><p>Every {c} company on this list holds a "
            "{st} licence. Read recent {c} reviews, compare at least three quotes and keep the "
            "receipt.</p>")


class SlotsOfDifferentLength(Site):
    def test_one_word_and_three_word_cities_align(self):
        cities = [("a", "Alphaville", "Northland"), ("b", "Port Beta Bay", "Southland"),
                  ("c", "Gamma", "Eastland"), ("d", "Mount Delta", "Westland")]
        files = {f"/city/{s}/": html(f"Plumbers in {c}", TEMPLATE.format(c=c, st=st))
                 for s, c, st in cities}
        pairs = self.pairs(files)
        self.assertEqual(len(self.near(pairs)), 6, [(a.url, b.url, j) for a, b, j in pairs])

    def test_shared_word_inside_a_slot_is_part_of_it(self):
        body = ("<p>Ищете сантехника в {c}? Мы собрали проверенных мастеров, которые устраняют "
                "протечки, прочищают засоры и меняют трубы в квартирах и офисах.</p><p>Вызов "
                "мастера в {c} стоит фиксированную сумму, а час работы оплачивается отдельно. "
                "Ночью цены выше, поэтому попросите письменную смету до начала работ.</p>"
                "<p>Большинство мастеров в {c} приезжают в течение часа. Перед звонком найдите "
                "главный кран и сфотографируйте проблему.</p>")
        files = {"/city/one/": html("Сантехники", body.format(c="Верхне-на-Озёрске"), lang="ru"),
                 "/city/two/": html("Сантехники", body.format(c="Лесном"), lang="ru")}
        pairs = self.pairs(files)
        self.assertEqual([j for _a, _b, j in pairs], [1.0])


class PlainTextNearbyList(Site):
    def test_multi_word_town_in_a_plain_list_is_a_slot(self):
        body = ("<p>Looking for a reliable plumber in {c}? We have collected licensed and insured "
                "professionals who handle leaks, blocked drains, water heaters and burst pipes "
                "for homes and small businesses.</p><p>A typical call-out costs about ${p}, and "
                "the usual hourly rate in {st} is ${h}. Prices rise at night and on public "
                "holidays, so ask for a written quote before the work starts and check that the "
                "quote includes parts.</p><p>Most {c} plumbers answer within the hour. Before "
                "you call, find the main water valve, take a photo of the problem and note the "
                "age of your water heater; it saves time and money on the first visit.</p>"
                "<p>Every company on this list holds a {st} licence. Read recent reviews, compare "
                "at least three quotes and keep the receipt for the warranty on parts and "
                "labour.</p><p>We also cover nearby towns: {near}.</p>")
        rows = [("a", "Alphaville", "Northland", 120, 45, "Red Hill, Cedar Vale, Oakford and Elmton"),
                ("b", "Betatown", "Southland", 130, 50, "Ashby, Birchley, Corton and Dunmore"),
                ("c", "Gammaburg", "Eastland", 140, 55, "Fenwick, Galton, Harley and Ivybridge")]
        files = {f"/city/{s}/": html(f"Plumbers in {c}",
                                     body.format(c=c, st=st, p=p, h=h, near=near))
                 for s, c, st, p, h, near in rows}
        pairs = self.pairs(files)
        self.assertEqual(len(self.near(pairs)), 3, [(a.url, b.url, j) for a, b, j in pairs])


class RegionalPairsAreNotSimilarPairs(Site):
    def test_regional_versions_stay_out_of_duplicates(self):
        regions = [("us", "en-US", "$120"), ("gb", "en-GB", "£95"), ("au", "en-AU", "A$180")]
        alts = "".join(f'<link rel="alternate" hreflang="{code}" href="{SITE_G10}/{r}/drains/">'
                       for r, code, _ in regions)
        text = ("<p>Our drain cleaning service sends a licensed plumber to your home within the "
                "hour. A standard call-out costs {p}. Prices rise at night and on public "
                "holidays, so ask for a written quote before the work starts.</p>") * 4
        files = {f"/{r}/drains/": html("Drain cleaning", text.format(p=p), alts, lang=code)
                 for r, code, p in regions}
        files["/"] = html("Home", "<p>" + " ".join(
            f'<a href="/{r}/drains/">{r}</a>' for r, _, _ in regions) + "</p>")
        pages = core.load_pages(self.build(files), SITE_G10)[0]
        result = checks.run_all(pages, SITE_G10 + "/")
        self.assertEqual(result["duplicates"], [])
        self.assertFalse([i for i in result["issues"] if i[2] in ("near-duplicate", "similar")])


class LshRecall(unittest.TestCase):
    def test_slot_clone_pairs_are_found_like_pairwise(self):
        vocab = [f"w{i}" for i in range(5000)]
        pages = []
        for g in range(150):
            r = random.Random(100 + g)
            base = [r.choice(vocab) for _ in range(300)]
            for m in range(2):
                words = []
                for i, w in enumerate(base):
                    words.append(w)
                    if i % 10 == 0:
                        words.append(f"g{g}v{m}n{i}")
                pages.append(core.Page(path=f"/t{g:03d}/p{m}/", url=f"{SITE_G10}/t{g:03d}/p{m}/",
                                       text=" ".join(words)))
        got = checks.find_near_duplicates(pages, {"exact_below": 10})
        self.assertEqual(got["method_id"], "lsh")
        near = [j for _a, _b, j in got["pairs"] if j >= checks.CONFIG["near_duplicate"]]
        # Попарно находятся все 150; полосы — вероятность, но не три четверти.
        self.assertGreaterEqual(len(near), 145)


class BaselineMethodChange(Site):
    def test_method_change_is_said_out_loud(self):
        root = self.build({"/": html("Home", "<p>" + "Plain words about the site. " * 40 + "</p>")})
        out = tempfile.mkdtemp(prefix="indexgap-g10-out-")
        self.addCleanup(shutil.rmtree, out, True)
        base = os.path.join(out, "base.json")
        with redirect_stdout(io.StringIO()):
            cli.main(["check", root, "--site", SITE_G10, "--no-aeo", "--out", base])
        with open(base, encoding="utf-8") as fh:
            data = json.load(fh)
        data["duplicate_method"] = "lsh"
        data["issues"].append({"level": "critical", "url": SITE_G10 + "/gone/",
                               "code": "near-duplicate", "message": "x"})
        with open(base, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        buf = io.StringIO()
        with redirect_stdout(buf):
            cli.main(["check", root, "--site", SITE_G10, "--no-aeo",
                      "--out", os.path.join(out, "now.json"), "--baseline", base])
        self.assertIn("база искала дубли методом «lsh»", buf.getvalue())
        self.assertIn("из исчезнувших 1", buf.getvalue())
        with open(os.path.join(out, "now.json"), encoding="utf-8") as fh:
            now = json.load(fh)
        self.assertEqual(now["baseline"]["duplicate_method_changed"][0], "lsh")


# ============================================================================
# test_130_dups.py
#
# 1.30, dups: большие группы клонов, полнота LSH и скелет шаблона.
#
# * группа клонов до 200 страниц перебиралась попарно: 4 000 страниц — 99 с
#   и 79 МБ JSON, 10 000 — почти 10 минут и 269 МБ, из них 202 МБ — пары;
# * в JSON каждая пара группы писалась строкой, а предмет каждой находки —
#   сотнями адресов;
# * одна страница сверх 400 включала LSH и теряла пары клонов с тридцатью
#   заменами из трёхсот слов;
# * скелет шаблона пропадал, стоило адресам стать `/<город>-rent/` или
#   `/<город>/` вместо `/rent-<город>/`.
# ============================================================================


VOCAB = ("river market station quarter harbour bridge tram museum park school hospital "
         "bakery office landlord deposit contract heating balcony kitchen garden street "
         "viewing folder payslip registration passport neighbour courtyard elevator garage "
         "bicycle library theatre square festival winter summer autumn spring").split()


def prose_dups130(seed, n, vocab=VOCAB):
    rnd = random.Random(seed)
    return [rnd.choice(vocab) for _ in range(n)]




def clone(base, city, seed):
    """Текст шаблона: город через каждые двадцать слов и своё число."""
    rnd = random.Random(seed)
    out = []
    for i, w in enumerate(base):
        out.append(w)
        if i % 20 == 0:
            out.append(city)
        if i % 50 == 25:
            out.append(str(rnd.randint(100, 99999)))
    return out


def doc_dups130(title, body):
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{title} for the demo site</title>'
            f'<meta name="description" content="{title}: a page of the demo site '
            'written to test how templates are found on a larger site.">'
            f'</head><body><main><h1>{title}</h1>{body}</main></body></html>')


def write_dups130(root, path, html):
    target = os.path.join(root, path.strip("/"), "index.html") if path.strip("/") \
        else os.path.join(root, "index.html")
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as fh:
        fh.write(html)


def run_check_dups130(folder, *extra):
    out = os.path.join(folder, "r.json")
    with mock.patch.object(sys, "stdout", io.StringIO()) as printed:
        try:
            cli.main(["check", folder, "--site", SITE, "--out", out, "--no-aeo", *extra])
        except SystemExit:
            pass
    with open(out, encoding="utf-8") as fh:
        return json.load(fh), printed.getvalue()


class LargeCloneGroups(unittest.TestCase):
    """#161, #396: группа клонов стоит линейно, а дубли — те же."""

    def site(self, n, extra=0):
        base = prose_dups130(1, 400)
        pages = [page(f"/rent/c{i:04d}/", clone(base, f"Town{i}", i)) for i in range(n)]
        # Свои страницы рядом: ни с кем не похожи, их сравнения никто не пропускает.
        pages += [page(f"/blog/p{i:03d}/", prose_dups130(1000 + i, 300)) for i in range(extra)]
        return pages

    def test_pairwise_group_is_compared_against_a_sample(self):
        pages = self.site(120, extra=10)
        got = checks.find_near_duplicates(pages)
        self.assertEqual(got["method_id"], "pairwise")
        near = {u for a, b, j in got["pairs"] if j >= 0.8 for u in (a.url, b.url)}
        # Каждая страница группы — дубль, как и при полном переборе.
        self.assertEqual(near, {p.url for p in pages if "/rent/" in p.url})
        # А пар не 7 140, а линейно от размера группы.
        self.assertLess(len(got["pairs"]), 30 * 29 // 2 + 120 + 1)
        self.assertIn("сравнивались с образцом", " ".join(got["notes"]))

    def test_lsh_group_of_two_hundred_is_linear_and_finds_the_same_pages(self):
        pages = self.site(200, extra=40)
        got = checks.find_near_duplicates(pages, {"exact_below": 50})
        exact = checks.find_near_duplicates(pages, {"exact_below": 10 ** 6})
        self.assertEqual(got["method_id"], "lsh")
        flagged = lambda r: {u for a, b, j in r["pairs"] if j >= 0.8 for u in (a.url, b.url)}
        self.assertEqual(flagged(got), flagged(exact))
        self.assertEqual(len(flagged(got)), 200)
        self.assertLess(len(got["pairs"]), 1000)        # было 19 900

    def test_findings_per_page_match_a_full_comparison(self):
        # Два шаблона и цепочка «похожих»: находки и их уровни — как у
        # полного перебора, меняются только пары внутри группы.
        base_a, base_b = prose_dups130(2, 400), prose_dups130(3, 400)
        pages = [page(f"/rent/a{i:03d}/", clone(base_a, f"Alpha{i}", i)) for i in range(45)]
        pages += [page(f"/buy/b{i:03d}/", clone(base_b, f"Beta{i}", 500 + i)) for i in range(8)]
        pages += [page(f"/blog/p{i:02d}/", prose_dups130(900 + i, 300)) for i in range(6)]
        result = checks.run_all(pages, SITE + "/")
        codes = {(i[1], i[2]) for i in result["issues"] if i[2] in ("near-duplicate", "similar")}
        expected = {(p.url, "near-duplicate") for p in pages if "/blog/" not in p.url}
        self.assertEqual(codes, expected)
        # Группа из 45 — составом, группа из 8 — попарно, как раньше.
        groups = checks.duplicate_groups(result["duplicates"])
        self.assertEqual([len(g) for g in groups], [45])
        small = [(a.url, b.url) for a, b, j in result["duplicates"] if "/buy/" in a.url]
        self.assertEqual(len(small), 8 * 7 // 2)
        self.assertLess(len(result["duplicates"]), 45 * 44 // 2)


class GroupsInJson(unittest.TestCase):
    """#161, #396: JSON держит группу составом, предмет укорочен с числом."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-130-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def build(self, root, slugs):
        base = prose_dups130(5, 300)
        links = []
        for n, slug in enumerate(slugs):
            words = clone(base, f"Town{slug}", n)
            body = "<p>" + " ".join(words) + '</p><p><a href="/">Home</a></p>'
            write_dups130(root, f"rent/{slug}", doc_dups130(f"Renting in Town{slug}", body))
            links.append(f'<a href="/rent/{slug}/">Town{slug}</a>')
        write_dups130(root, "", doc_dups130("All cities", "<p>" + " ".join(prose_dups130(9, 200)) + "</p>"
                            + " ".join(links)))
        return root

    def test_group_is_written_by_members_and_subject_is_capped(self):
        slugs = [f"c{i:03d}" for i in range(60)]
        data, printed = run_check_dups130(self.build(os.path.join(self.dir, "a"), slugs))
        groups = data["duplicate_groups"]
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["size"], 60)
        self.assertEqual(groups[0]["id"], SITE + "/rent/c000/")
        self.assertEqual(len(groups[0]["members"]), 60)
        # Пары внутри группы строками не пишутся.
        inside = set(groups[0]["members"])
        self.assertFalse([d for d in data["duplicates"]
                          if d["a"] in inside and d["b"] in inside])
        self.assertGreaterEqual(data["duplicate_pairs"], 59)
        near = [i for i in data["issues"] if i["code"] == "near-duplicate"]
        self.assertEqual(len(near), 60)
        for item in near:
            self.assertEqual(len(item["subject"]), checks.SUBJECT_CAP)
            self.assertEqual(item["subject_total"], 59)
            self.assertIn("ещё 58", item["message"])

    def test_added_clone_is_the_only_new_finding(self):
        old = self.build(os.path.join(self.dir, "old"), [f"c{i:03d}" for i in range(60)])
        before, _ = run_check_dups130(old)
        # Новый клон сортируется первым: окно предмета сдвигается у всех.
        new = self.build(os.path.join(self.dir, "new"), ["a000"] + [f"c{i:03d}" for i in range(60)])
        after, _ = run_check_dups130(new, "--baseline", os.path.join(old, "r.json"))
        fresh = {i["url"] for i in after["baseline"]["new"]}
        self.assertEqual(fresh, {SITE + "/rent/a000/"})
        self.assertEqual(after["baseline"]["fixed"], [])
        # База старого формата — предмет полным списком близнецов — тоже
        # сравнима: новых находок нет.
        legacy = json.loads(json.dumps(before))
        members = sorted(core.url_key(u) for u in before["duplicate_groups"][0]["members"])
        for item in legacy["issues"]:
            if item["code"] == "near-duplicate":
                item["subject"] = [m for m in members if m != core.url_key(item["url"])]
                item.pop("subject_total", None)
        path = os.path.join(self.dir, "legacy.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(legacy, fh)
        again, _ = run_check_dups130(old, "--baseline", path)
        self.assertEqual(again["baseline"]["new"], [])


class SlotClonesAbove400(unittest.TestCase):
    """#411: одна страница сверх 400 не должна терять пары клонов."""

    def pages(self, total, pairs=190, swapped=28):
        r = random.Random(42)
        vocab = ["".join(r.choice("abcdefghijklmnoprstuvw") for _ in range(r.randint(4, 9)))
                 for _ in range(5000)]
        out = []
        for i in range(pairs):
            a = [r.choice(vocab) for _ in range(300)]
            b = list(a)
            for pos in r.sample(range(300), r.randint(swapped, swapped + 6)):
                b[pos] = r.choice(vocab)
            out += [page(f"/g/p{i:04d}a/", a), page(f"/g/p{i:04d}b/", b)]
        while len(out) < total:
            out.append(page(f"/g/u{len(out):04d}/", [r.choice(vocab) for _ in range(300)]))
        return out

    def test_one_more_page_keeps_every_near_duplicate(self):
        near = lambda r: sum(1 for _a, _b, j in r["pairs"] if j >= 0.8)
        exact = checks.find_near_duplicates(self.pages(400))
        lsh = checks.find_near_duplicates(self.pages(401))
        self.assertEqual((exact["method_id"], lsh["method_id"]), ("pairwise", "lsh"))
        self.assertEqual(near(lsh), near(exact))


class SkeletonBySlugShape(unittest.TestCase):
    """#412: скелет шаблона не зависит от того, где в адресе стоит город."""

    CITIES = ["berlin", "munich", "hamburg", "cologne", "frankfurt", "stuttgart"]

    def pages(self, slug, blog=20, blog_slug=lambda i: f"/post-{i}/"):
        out = []
        for i, c in enumerate(self.CITIES):
            p = page(slug(c), prose_dups130(100 + i, 300))
            p.headings = [(1, f"Renting in {c}"), (2, "How the search works"),
                          (2, "What to bring to a viewing"), (2, "When to search")]
            out.append(p)
        for i in range(blog):
            p = page(blog_slug(i), prose_dups130(500 + i, 300))
            one, two = prose_dups130(700 + i, 2), prose_dups130(800 + i, 2)
            p.headings = [(1, f"Post {i}"), (2, " and ".join(one)), (2, " or ".join(two))]
            out.append(p)
        return out

    def stamped(self, pages):
        got = content.check_template_seams(pages)["issues"]
        return sorted(url for _l, url, code, _m in got if code == "template-skeleton")

    def test_shared_suffix_is_a_section(self):
        pages = self.pages(lambda c: f"/{c}-rent/")
        self.assertEqual(self.stamped(pages), sorted(SITE + f"/{c}-rent/" for c in self.CITIES))

    def test_bare_slugs_need_a_clear_majority_of_their_level(self):
        pages = self.pages(lambda c: f"/{c}/")
        self.assertEqual(self.stamped(pages), sorted(SITE + f"/{c}/" for c in self.CITIES))
        # Обычный блог на голых адресах: шесть страниц с одним скелетом среди
        # двадцати статей со своими адресами — не раздел.
        words = "cook travel garden money health code music photo film book".split()
        blog = self.pages(lambda c: f"/{c}/",
                          blog_slug=lambda i: f"/{words[i % 10]}-{words[(i * 3 + 1) % 10]}-{i}/")
        self.assertEqual(self.stamped(blog), [])

    def test_bare_slugs_with_two_headings_are_not_a_section(self):
        # «Введение, Итоги» бывает у любых статей: голым адресам нужен
        # скелет от трёх заголовков, а не два общих.
        pages = self.pages(lambda c: f"/{c}/")
        for p in pages[:6]:
            p.headings = p.headings[:3]
        self.assertEqual(self.stamped(pages), [])
        pages = self.pages(lambda c: f"/{c}/")
        self.assertEqual(len(self.stamped(pages)), 6)


# ============================================================================
# test_city_clones.py
#
# Город поменяли, остальное — то же: главное обещание пакета.
#
# Ревьюер полноты собрал каталог, где у каждой страницы одинаковый текст в
# 340 слов, город и штат, блок фактов из пяти чисел и блок «соседние города».
# Шестнадцать таких страниц выходили `similar` (сведения), а не
# `near-duplicate`: подставленные значения узнавались по числу разных слов —
# не больше шести или 4% словаря, — а факты и соседи давали двенадцать-пятнадцать.
# Доля вхождений честнее: у клона разные слова занимают несколько процентов
# текста, у действительно разных страниц — десятки.
# ============================================================================


SITE_CITYCLONES = "https://example.com"
BODY = ("Finding a reliable plumber in {city} does not have to be hard. Our directory lists "
        "licensed and insured professionals who serve every neighbourhood of {city}, {state}. "
        "Each listing shows verified reviews, typical response times and the services offered, "
        "from emergency leak repair to water heater installation and drain cleaning. Before you "
        "hire anyone in {city}, compare at least three quotes, ask about warranties on parts and "
        "labour, and check that the plumber holds a current state licence. Most jobs in {city} "
        "are priced either by the hour or as a flat fee; flat fees are common for routine work "
        "such as unclogging a sink, while larger projects are quoted after an inspection. ")
FACTS = ("<ul><li>Average price: ${price}</li><li>Plumbers listed: {pros}</li>"
         "<li>Rating: {rating} out of 5</li><li>Response time: {minutes} minutes</li>"
         "<li>Reviews: {reviews}</li></ul>")
NEAR = "<p>Nearby: <a href='/{a}/'>{A}</a>, <a href='/{b}/'>{B}</a>, <a href='/{c}/'>{C}</a></p>"
CITIES = [("Austin", "TX", 320, 58, 4.6, 25, 1801, ("Round Rock", "Cedar Park", "Pflugerville")),
          ("Boise", "ID", 290, 31, 4.4, 40, 712, ("Meridian", "Nampa", "Eagle")),
          ("Tulsa", "OK", 260, 44, 4.7, 30, 1240, ("Broken Arrow", "Owasso", "Jenks")),
          ("Omaha", "NE", 275, 39, 4.5, 35, 966, ("Bellevue", "Papillion", "La Vista"))]


def page_cityclones(city, state, price, pros, rating, minutes, reviews, near):
    slug = lambda s: s.lower().replace(" ", "-")
    body = (BODY * 2).format(city=city, state=state)
    facts = FACTS.format(price=price, pros=pros, rating=rating, minutes=minutes, reviews=reviews)
    links = NEAR.format(a=slug(near[0]), b=slug(near[1]), c=slug(near[2]),
                        A=near[0], B=near[1], C=near[2])
    return (f"<!doctype html><html lang=\"en\"><head><title>Plumbers in {city}, {state}</title>"
            f"</head><body><main><h1>Plumbers in {city}</h1><p>{body}</p>{facts}{links}"
            "</main></body></html>")


class CityClones(unittest.TestCase):
    def build(self, cities, extra=None):
        root = tempfile.mkdtemp(prefix="indexgap-clones-")
        self.addCleanup(shutil.rmtree, root, True)
        for row in cities:
            path = os.path.join(root, row[0].lower(), "index.html")
            os.makedirs(os.path.dirname(path))
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(page_cityclones(*row))
        for name, text in (extra or {}).items():
            path = os.path.join(root, name, "index.html")
            os.makedirs(os.path.dirname(path))
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        return core.load_pages(root, SITE_CITYCLONES)[0]

    def test_city_swapped_pages_are_near_duplicates(self):
        pages = self.build(CITIES)
        dupes = checks.find_near_duplicates(pages, checks.CONFIG)["pairs"]
        near = [(a.url, b.url) for a, b, j in dupes if j >= checks.CONFIG["near_duplicate"]]
        self.assertEqual(len(near), 6, [(a.url, b.url, round(j, 2)) for a, b, j in dupes])

    def test_different_articles_that_share_a_template_are_not(self):
        texts = {
            "guide-a": "Copper pipes last for decades but cost more to install and need a "
                       "skilled plumber with soldering tools. ",
            "guide-b": "Tankless water heaters save space and energy, yet they demand a gas "
                       "line upgrade and yearly descaling in hard water areas. ",
        }
        extra = {}
        for name, text in texts.items():
            words = text * 3 + " ".join(f"{name}-detail-{i}" for i in range(120))
            extra[name] = ("<!doctype html><html lang=\"en\"><head><title>" + name + "</title>"
                           "</head><body><main><h1>" + name + "</h1><p>"
                           + (BODY.format(city="your town", state="your state") * 0) + words
                           + "</p></main></body></html>")
        pages = self.build([], extra)
        dupes = checks.find_near_duplicates(pages, checks.CONFIG)["pairs"]
        self.assertEqual([j for _a, _b, j in dupes if j >= checks.CONFIG["near_duplicate"]], [])


# ============================================================================
# test_review_crosspage.py
#
# Сравнение страниц между собой: находки ревью десяти агентов.
#
# Проверки, которые видны только на множестве страниц, — то, ради чего пакет
# существует. Ревью показало, что каждая из них молча выключалась на обычном
# сайте. Доля шаблона считалась по всем страницам сразу, и на сайте с двумя
# языками или двумя шаблонами порог «в 90% страниц» не достигался никогда.
# Слова на хинди и бенгали разбивались по диакритике, китайский текст был одним
# «словом» на фразу. А страница, отличающаяся от соседней только названием
# города, проходила все проверки: одно подставленное слово портило пять
# соседних пятисловных шинглов.
# ============================================================================


SITE_REVIEWCROSSPAGE = "https://example.com"

TEMPLATE_REVIEWCROSSPAGE = (
    "Аренда квартиры в городе {city} начинается с поиска на больших площадках. "
    "Утром вы смотрите новые объявления и пишете агенту до полудня. "
    "В городе {city} приглашение на просмотр приходит на одно письмо из десяти. "
    "На просмотр берут папку с документами: справку о доходах, копию паспорта и письмо "
    "от прежнего арендодателя. Владелец выбирает жильца за несколько дней и причин не "
    "объясняет. После подписания договора в городе {city} нужно зарегистрироваться по "
    "адресу в течение двух недель. Электричество оформляют сами, потому что тариф по "
    "умолчанию самый дорогой. Коммунальные платежи считают раз в год, и доплата приходит, "
    "когда о зиме уже забыли. Большинство жильцов покупают страховку ответственности, и "
    "владельцы всё чаще просят показать её до передачи ключей в городе {city}. Залог "
    "лежит на отдельном счёте и возвращается с процентами через несколько месяцев после "
    "выезда. Соседи в городе {city} ждут тишины после десяти вечера и по воскресеньям. ")


MENU = " ".join(f"раздел{i} меню" for i in range(60))
FOOT = " ".join(f"ссылка{i} подвала" for i in range(60))


def html_reviewcrosspage(title, body, lang="ru", main=True):
    inner = f"<h1>{title}</h1><p>{body}</p>"
    wrapped = f"<main>{inner}</main>" if main else f'<div id="content">{inner}</div>'
    return (f'<html lang="{lang}"><head><title>{title} — страница сайта</title></head><body>'
            f"<header>{MENU}</header>{wrapped}<footer>{FOOT}</footer></body></html>")


class Fixture(unittest.TestCase):
    def site(self, files):
        root = tempfile.mkdtemp(prefix="indexgap-cross-")
        self.addCleanup(shutil.rmtree, root, True)
        for rel, text in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        pages = core.load_pages(root, SITE_REVIEWCROSSPAGE)[0]
        return pages, checks.run_all(pages, SITE_REVIEWCROSSPAGE + "/")

    def codes(self, result, code):
        return [i[1].replace(SITE_REVIEWCROSSPAGE, "") for i in result["issues"] if i[2] == code]


CITIES_REVIEWCROSSPAGE = ["Берлин", "Мюнхен", "Гамбург", "Кёльн", "Лейпциг", "Дрезден", "Бремен", "Бонн",
          "Эссен", "Ганновер", "Нюрнберг", "Дортмунд"]


class TestSlotVariables(Fixture):
    def test_city_swap_pages_are_near_duplicates(self):
        _, result = self.site({f"rent/{i}/index.html": html_reviewcrosspage(f"Аренда в городе {city}",
                                                            TEMPLATE_REVIEWCROSSPAGE.format(city=city))
                               for i, city in enumerate(CITIES_REVIEWCROSSPAGE)})
        self.assertEqual(len(self.codes(result, "near-duplicate")), len(CITIES_REVIEWCROSSPAGE))

    def test_different_pages_sharing_some_text_are_not(self):
        unique = ["уникальный текст страницы номер {n} про район {n} и его улицы дома "
                  "парки школы магазины и транспорт " * 12]
        _, result = self.site({f"p{n}/index.html": html_reviewcrosspage(
            f"Страница {n}", " ".join(f"слово{n}x{i}" for i in range(220)) + TEMPLATE_REVIEWCROSSPAGE[:200])
            for n in range(12)})
        self.assertEqual(self.codes(result, "near-duplicate"), [])


class TestCohorts(Fixture):
    def doorway(self, lang, city, n):
        body = TEMPLATE_REVIEWCROSSPAGE.format(city=city) + f" Особенность района {n}."
        return html_reviewcrosspage(f"Аренда {city} {lang}", body, lang=lang)

    def test_low_uniqueness_survives_a_second_language(self):
        """Два языка — два шаблона. По всем страницам сразу ни одна фраза не
        набирала 90%, и проверка молчала именно там, где шаблонов больше."""
        files = {}
        for i, city in enumerate(CITIES_REVIEWCROSSPAGE * 2):
            files[f"ru/c{i}/index.html"] = self.doorway("ru", city, i)
        english = TEMPLATE_REVIEWCROSSPAGE.translate({ord(a): b for a, b in zip(
            "абвгдеёжзийклмнопрстуфхцчшщъыьэюя", "abvgdeezzijklmnoprstufhccss_y_eua")})
        for i, city in enumerate(CITIES_REVIEWCROSSPAGE * 2):
            files[f"en/c{i}/index.html"] = html_reviewcrosspage(
                f"Rent {city}", english.format(city=f"city{i}") + f" area {i}.", lang="en")
        _, result = self.site(files)
        self.assertEqual(len(self.codes(result, "low-uniqueness")), len(files))


class TestTokens(unittest.TestCase):
    def words(self, text):
        return core.Page(path="a.html", url=SITE_REVIEWCROSSPAGE + "/a/", text=text).words

    def test_words_keep_combining_marks(self):
        self.assertEqual(self.words("थाईलैंड का वीज़ा"), ["थाईलैंड", "का", "वीज़ा"])
        self.assertEqual(self.words("থাইল্যান্ড ভিসা"), ["থাইল্যান্ড", "ভিসা"])
        self.assertEqual(self.words("تَأْشِيرَة تايلاند"), ["تَأْشِيرَة", "تايلاند"])

    def test_cjk_is_counted_by_character(self):
        self.assertEqual(self.words("泰国签证 Form B14"), ["泰", "国", "签", "证", "form", "b14"])

    def test_latin_and_cyrillic_are_unchanged(self):
        self.assertEqual(self.words("Виза в Таиланд: 30 days, e-Visa"),
                         ["виза", "в", "таиланд", "30", "days", "e", "visa"])

    def test_content_hash_does_not_move_with_the_tokenizer(self):
        """Иначе обновление пакета поменяло бы `lastmod` у каждой страницы на
        хинди и китайском и отправило бы их в IndexNow заново."""
        import hashlib, re
        for text in ("थाईलैंड का वीज़ा", "泰国签证 Form B14", "Виза в Таиланд"):
            page = core.Page(path="a.html", url=SITE_REVIEWCROSSPAGE + "/a/", text=text, title="T")
            old = "\x00".join(["T", "", " ".join(re.findall(r"\w+", text.lower(), flags=re.UNICODE))])
            # 1.30: хэш версии 2 считает и знаки; версия 1 осталась для сверки
            # старых манифестов и не должна сдвинуться ни на бит.
            self.assertEqual(page.legacy_content_hash,
                             hashlib.sha256(old.encode("utf-8")).hexdigest()[:16], text)
            new = "\x00".join(["T", "", " ".join(re.findall(r"\w+|[^\w\s]", text.lower()))])
            self.assertEqual(page.content_hash,
                             "v2:" + hashlib.sha256(new.encode("utf-8")).hexdigest()[:16], text)


class TestCjkTwins(Fixture):
    def test_cjk_twins_are_near_duplicates(self):
        base = "泰国签证申请需要护照照片和填写完整的表格申请人应当提前准备好所有材料并在网上提交" * 12
        files = {f"zh/{i}/index.html": html_reviewcrosspage(f"签证指南 {i}", base + f"第{i}页", lang="zh")
                 for i in range(4)}
        _, result = self.site(files)
        self.assertEqual(len(self.codes(result, "near-duplicate")), 4)


class TestSharedChrome(Fixture):
    def test_shared_chrome_is_not_a_duplicate_without_main(self):
        """Сайт без <main>: шапка и подвал сравнивались как текст страницы."""
        files = {f"p{n}/index.html": html_reviewcrosspage(
            f"Страница{n}", " ".join(f"слово{n}x{i}" for i in range(60)), main=False)
            for n in range(40)}
        # Одна страница свёрстана иначе: раньше она обнуляла общий префикс.
        files["odd/index.html"] = ("<html><head><title>Другая страница сайта</title></head>"
                                   "<body><p>" + " ".join(f"иное{i}" for i in range(80))
                                   + "</p></body></html>")
        _, result = self.site(files)
        self.assertEqual(self.codes(result, "near-duplicate"), [])
        self.assertEqual(self.codes(result, "low-uniqueness"), [])


class TestSpeed(unittest.TestCase):
    def test_words_are_computed_once(self):
        page = core.Page(path="a.html", url=SITE_REVIEWCROSSPAGE + "/a/", text="раз два три")
        self.assertIs(page.words, page.words)
        page.text = "четыре пять"
        self.assertEqual(page.words, ["четыре", "пять"])

    def test_minhash_estimates_jaccard(self):
        a = set(range(0, 4000))
        b = set(range(1000, 5000))
        sa, sb = checks._minhash(a, 64), checks._minhash(b, 64)
        estimate = sum(1 for x, y in zip(sa, sb) if x == y) / 64
        self.assertAlmostEqual(estimate, 3000 / 5000, delta=0.2)
        self.assertEqual(checks._minhash(a, 64), checks._minhash(set(a), 64))


if __name__ == "__main__":
    unittest.main()
