# -*- coding: utf-8 -*-
"""
Сравнение прогонов: `check --baseline`, история и сравнение прогонов doctor.

Собрано из:
- test_125_baseline.py — 1.25: сравнение прогонов — где «ничего нового» и «исчезло» говорили неправду.
- test_129_g17.py — 1.29 (g17): `check --baseline` и воронка `doctor`.
- test_129_g19.py — 1.29 (g19): сравнение прогонов doctor, история и портфель.
- test_baseline.py — `check --baseline`: CI падает только на новых находках.
"""

import contextlib
import datetime
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import language  # noqa: F401  — закрепляет русский язык вывода
import test_pages_closed  # noqa: E402

from indexgap import cli, diff, doctor, history, portfolio, repair, settings
from indexgap.core import SourceError


# ============================================================================
# test_125_baseline.py
#
# 1.25: сравнение прогонов — где «ничего нового» и «исчезло» говорили неправду.
#
# * предмет находки читался из укороченного текста («/a, /b, /c и ещё 1»):
#   новая четвёртая битая ссылка не замечалась, исправленная первая выглядела
#   новой, а дубль из группы трёх после правки одной страницы — новым дублем;
# * второе выдуманное число на странице с уже известным не было новой находкой;
# * прогон без датасета и находки, принятые через ignore, считались «исчезло»;
# * doctor без выгрузки индекса объявлял все страницы «вернувшимися в индекс»;
# * trend.html раздваивал линии на разных языках, а прогоны одной секунды
#   читались не по порядку;
# * diff считал запасной вход SPA (`/* /index.html 200`) редиректом и не
#   проверял цели с `:splat`;
# * портфель не читал профиль и датасет из indexgap.json проекта;
# * наряды двух страниц с одинаковым slug писались в один файл;
# * «Начни с этого» в HTML не начинал с находки уровня сайта.
# ============================================================================


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = os.path.join(ROOT, "examples", "demo-site")
SITE = "https://demo.example"


class Demo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="indexgap-125-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.dir = os.path.join(self.tmp, "site")
        shutil.copytree(DEMO, self.dir)
        self.dataset = os.path.join(self.dir, "cities.csv")

    def path(self, *parts):
        return os.path.join(self.dir, *parts)

    def edit(self, rel, change):
        path = self.path(*rel.split("/"))
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        new = change(text)
        self.assertNotEqual(new, text, rel)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(new)

    def write(self, rel, text):
        path = self.path(*rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def run_cli(self, *argv):
        self.stdout = io.StringIO()
        with contextlib.redirect_stdout(self.stdout), \
                contextlib.redirect_stderr(io.StringIO()):
            return cli.main(list(argv))

    def check(self, name, *extra):
        out = os.path.join(self.tmp, name)
        code = self.run_cli("check", self.dir, "--site", SITE, "--out", out, *extra)
        with open(out, encoding="utf-8") as fh:
            return code, json.load(fh)


LINKS = '<p><a href="/">All city guides</a></p>'


class TestSubjectIsNotReadFromShortenedText(Demo):
    def links(self, *slugs):
        return " ".join(f'<a href="/rent/{s}/">{s}</a>' for s in slugs)

    def test_a_fourth_broken_link_is_new(self):
        self.edit("rent/berlin/index.html", lambda t: t.replace(
            LINKS, f"<p>{self.links('aachen', 'bonn', 'celle')}</p>" + LINKS))
        self.check("base.json")
        self.edit("rent/berlin/index.html", lambda t: t.replace(
            self.links("celle"), self.links("celle", "zwickau")))
        _, data = self.check("now.json", "--baseline", os.path.join(self.tmp, "base.json"))
        self.assertEqual([(i["code"], i["url"]) for i in data["baseline"]["new"]],
                         [("broken-link", SITE + "/rent/berlin/")])

    def test_fixing_one_of_four_broken_links_is_not_new(self):
        self.edit("rent/berlin/index.html", lambda t: t.replace(
            LINKS, f"<p>{self.links('aachen', 'bremen', 'kiel', 'mainz')}</p>" + LINKS))
        self.check("base.json")
        self.edit("rent/berlin/index.html", lambda t: t.replace(
            self.links("aachen") + " ", ""))
        _, data = self.check("now.json", "--baseline", os.path.join(self.tmp, "base.json"))
        self.assertEqual(data["baseline"]["new"], [])
        self.assertEqual(data["baseline"]["fixed"], [])
        broken = [i for i in data["issues"] if i["code"] == "broken-link"][0]
        self.assertEqual(len(broken["subject"]), 3)

    def test_a_second_invented_number_on_a_page_is_new(self):
        self.check("base.json", "--dataset", self.dataset)
        self.edit("rent/hamburg/index.html", lambda t: t.replace("is 31 minutes", "is 95 minutes"))
        code, data = self.check("now.json", "--dataset", self.dataset, "--strict",
                                "--baseline", os.path.join(self.tmp, "base.json"))
        self.assertEqual(code, 1)
        self.assertEqual([(i["code"], i["url"]) for i in data["baseline"]["new"]],
                         [("unsupported-number", SITE + "/rent/hamburg/")])

    def test_the_same_invented_number_is_not_new(self):
        self.check("base.json", "--dataset", self.dataset)
        code, data = self.check("now.json", "--dataset", self.dataset, "--strict",
                                "--baseline", os.path.join(self.tmp, "base.json"))
        self.assertEqual(code, 0)
        self.assertEqual(data["baseline"], dict(data["baseline"], new=[], fixed=[]))

    def test_a_baseline_without_subjects_is_read_from_text(self):
        # База 1.24: поля `subject` нет. Полный предмет новой стороны против
        # укороченного старого не должен давать «новых» находок.
        self.edit("rent/berlin/index.html", lambda t: t.replace(
            LINKS, f"<p>{self.links('aachen', 'bremen', 'kiel', 'mainz')}</p>" + LINKS))
        _, data = self.check("base.json", "--dataset", self.dataset)
        for item in data["issues"]:
            item.pop("subject", None)
        data.pop("coverage", None)
        with open(os.path.join(self.tmp, "base.json"), "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        _, now = self.check("now.json", "--dataset", self.dataset,
                            "--baseline", os.path.join(self.tmp, "base.json"))
        self.assertEqual(now["baseline"]["new"], [])
        self.assertEqual(now["baseline"]["fixed"], [])

    def test_rewriting_one_page_of_a_duplicate_group_is_not_a_new_duplicate(self):
        with open(self.path("rent", "frankfurt", "index.html"), encoding="utf-8") as fh:
            frankfurt = fh.read()
        for slug, city in (("munich", "Munich"), ("stuttgart", "Stuttgart")):
            self.write(f"rent/{slug}/index.html", frankfurt.replace("Frankfurt", city))
        self.check("base.json")
        with open(os.path.join(DEMO, "rent", "munich", "index.html"), encoding="utf-8") as fh:
            self.write("rent/munich/index.html", fh.read())
        code, data = self.check("now.json", "--strict",
                                "--baseline", os.path.join(self.tmp, "base.json"))
        self.assertEqual([i for i in data["baseline"]["new"] if i["code"] == "near-duplicate"], [])
        self.assertEqual(code, 0)
        gone = [i["url"] for i in data["baseline"]["fixed"] if i["code"] == "near-duplicate"]
        self.assertEqual(gone, [SITE + "/rent/munich/"])


class TestWhatIsNotGone(Demo):
    def test_accepted_findings_are_not_gone(self):
        self.check("base.json")
        self.write("indexgap.json", json.dumps({"ignore": {"noindex": ["/rent/*"],
                                                           "orphan": True}}))
        _, data = self.check("now.json", "--baseline", os.path.join(self.tmp, "base.json"))
        self.assertTrue(data["accepted"])
        self.assertEqual(data["baseline"]["fixed"], [])
        self.assertEqual(sorted(i["code"] for i in data["baseline"]["accepted"]),
                         sorted(i["code"] for i in data["accepted"]))

    def test_a_run_without_the_dataset_does_not_fix_fact_findings(self):
        _, base = self.check("base.json", "--dataset", self.dataset)
        self.assertTrue(base["coverage"]["facts"])
        self.edit("rent/berlin/index.html", lambda t: t.replace("is 34 minutes", "is 95 minutes"))
        _, data = self.check("now.json", "--baseline", os.path.join(self.tmp, "base.json"))
        self.assertFalse(data["coverage"]["facts"])
        self.assertEqual(data["baseline"]["fixed"], [])
        self.assertTrue(data["baseline"]["unchecked"])
        self.assertTrue(data["baseline"]["facts_off"])
        self.assertIn("сверкой фактов", self.stdout.getvalue())


class TestDoctorWithoutIndex(unittest.TestCase):
    def test_no_index_this_time_is_not_recovery(self):
        old = {"funnel": {"has_index": True, "has_sitemap": True,
                          "not_indexed": [SITE + "/a/", SITE + "/b/"],
                          "missing_from_sitemap": [], "steps": []},
               "segments": {"rows": [{"segment": "/rent/", "lost": 4}], "highlighted": []}}
        new = {"funnel": {"has_index": False, "has_sitemap": True, "not_indexed": [],
                          "missing_from_sitemap": [], "steps": []},
               "segments": {"rows": [{"segment": "/rent/", "lost": 2}], "highlighted": []}}
        trend = doctor.compare_runs(new, old)
        self.assertEqual(trend["recovered"], [])
        self.assertEqual(trend["newly_not_indexed"], [])
        self.assertEqual(trend["segments"]["rows"], [])
        self.assertEqual(trend["not_compared"], ["index"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli._print_trend(trend, "old.json")
        self.assertNotIn("вернулись в индекс", out.getvalue())
        self.assertIn("только в одном из прогонов", out.getvalue())

    def test_both_runs_with_an_index_still_compare(self):
        f = {"has_index": True, "has_sitemap": True, "missing_from_sitemap": [], "steps": []}
        trend = doctor.compare_runs({"funnel": dict(f, not_indexed=[])},
                                    {"funnel": dict(f, not_indexed=[SITE + "/a/"])})
        self.assertEqual(trend["recovered"], [SITE + "/a/"])
        self.assertEqual(trend["not_compared"], [])


class TestHistory(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="indexgap-125-history-")
        self.addCleanup(shutil.rmtree, self.root, True)
        os.makedirs(os.path.join(self.root, "runs"))

    def put(self, name, steps):
        with open(os.path.join(self.root, "runs", name), "w", encoding="utf-8") as fh:
            json.dump({"funnel": {"steps": steps}, "_saved": name[:19]}, fh)

    def test_runs_of_one_second_are_in_order(self):
        stamp = "2026-01-05T10-00-00"
        for name in (f"{stamp}.json", f"{stamp}-2.json", f"{stamp}-10.json",
                     f"{stamp}-3.json", "2026-01-05T10-00-01.json"):
            self.put(name, [])
        self.assertEqual([os.path.basename(p) for p in history.runs(self.root)],
                         [f"{stamp}.json", f"{stamp}-2.json", f"{stamp}-3.json",
                          f"{stamp}-10.json", "2026-01-05T10-00-01.json"])
        self.assertTrue(history.latest(self.root)["_path"].endswith("T10-00-01.json"))

    def test_save_twice_in_one_second_reads_back_the_last(self):
        import datetime
        now = datetime.datetime(2026, 1, 5, 10, 0, 0)
        for n in (1, 2, 3):
            history.save(self.root, {"funnel": {"steps": [], "n": n}}, now=now)
        self.assertEqual(history.latest(self.root)["funnel"]["n"], 3)

    def test_lines_are_keyed_by_step_id_not_by_translated_name(self):
        self.put("2026-01-05T10-00-00.json", [{"id": "generated", "name": "Generated", "count": 10},
                                              {"id": "indexed", "name": "In at least one index",
                                               "count": 4}])
        self.put("2026-01-06T10-00-00.json", [{"id": "generated", "name": "Сгенерировано",
                                               "count": 11},
                                              {"id": "indexed", "name": "Хотя бы в одном индексе",
                                               "count": 3}])
        lines = history.series(self.root)["lines"]
        self.assertEqual(sorted(lines), ["Сгенерировано", "Хотя бы в одном индексе"])
        self.assertEqual(lines["Сгенерировано"], [(0, 10), (1, 11)])
        page = open(history.render(self.root), encoding="utf-8").read()
        colours = re.findall(r'<li><span style="background:(#\w+)"', page)
        self.assertEqual(len(colours), 2)
        self.assertEqual(len(set(colours)), 2)


class TestDiffRedirects(Demo):
    def setUp(self):
        super().setUp()
        self.new = os.path.join(self.tmp, "new")
        shutil.copytree(self.dir, self.new)

    def diff(self, *extra):
        out = os.path.join(self.tmp, "d.json")
        code = self.run_cli("diff", self.dir, self.new, "--site", SITE, "--out", out,
                            "--no-checks", *extra)
        with open(out, encoding="utf-8") as fh:
            return code, json.load(fh)

    def test_an_spa_fallback_is_not_a_redirect(self):
        for slug in ("berlin", "munich"):
            shutil.rmtree(os.path.join(self.new, "rent", slug))
        with open(os.path.join(self.new, "_redirects"), "w", encoding="utf-8") as fh:
            fh.write("/*  /index.html  200\n")
        code, data = self.diff("--strict")
        self.assertEqual(code, 1)
        self.assertEqual(sorted(r["level"] for r in data["removed"]), ["critical", "critical"])

    def test_a_vercel_catch_all_rewrite_is_not_a_redirect(self):
        rules = diff._vercel(json.dumps({"rewrites": [
            {"source": "/(.*)", "destination": "/index.html"}]}), "vercel.json")
        self.assertEqual(rules, [])
        # Точечная перезапись и редирект 301 на всё подряд — по-прежнему правила.
        self.assertTrue(diff._netlify_lines("/old/* /new/:splat 200\n", "_redirects"))
        self.assertTrue(diff._netlify_lines("/* /index.html 301\n", "_redirects"))

    def test_a_splat_target_outside_the_new_build_is_a_warning(self):
        os.rename(os.path.join(self.new, "rent"), os.path.join(self.new, "flats"))
        with open(os.path.join(self.new, "_redirects"), "w", encoding="utf-8") as fh:
            fh.write("/rent/*  /flat/:splat  301\n")
        _, data = self.diff()
        berlin = [r for r in data["removed"] if r["url"] == SITE + "/rent/berlin/"][0]
        self.assertEqual(berlin["level"], "warning")
        self.assertEqual(berlin["redirect_missing"], SITE + "/flat/berlin")

    def test_a_splat_target_inside_the_new_build_is_info(self):
        os.rename(os.path.join(self.new, "rent"), os.path.join(self.new, "flats"))
        with open(os.path.join(self.new, "_redirects"), "w", encoding="utf-8") as fh:
            fh.write("/rent/*  /flats/:splat  301\n")
        _, data = self.diff()
        berlin = [r for r in data["removed"] if r["url"] == SITE + "/rent/berlin/"][0]
        self.assertEqual((berlin["level"], berlin["redirect_missing"]), ("info", None))

    def test_destination_fills_params_and_skips_other_hosts(self):
        rules = diff._vercel(json.dumps({"redirects": [
            {"source": "/city/:slug", "destination": "/towns/:slug"},
            {"source": "/shop/:path*", "destination": "https://other.example/:path*"}]}),
            "vercel.json")
        self.assertEqual(diff.destination(rules, SITE + "/city/c3/"), SITE + "/towns/c3")
        self.assertEqual(diff.destination(rules, SITE + "/shop/a/b/"), "")
        rules = diff._netlify_lines(f"/old/* {SITE}/new/:splat 301\n", "_redirects")
        self.assertEqual(diff.destination(rules, SITE + "/old/x/"), SITE + "/new/x")


class TestPortfolioReadsProjectConfig(Demo):
    def portfolio(self, config):
        self.write("indexgap.json", json.dumps(config))
        path = os.path.join(self.tmp, "projects.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"projects": [{"name": "demo", "root": "site", "site": SITE}]}, fh)
        with mock.patch.object(sys, "stdout", io.StringIO()):
            return portfolio.run_one(portfolio.read_portfolio(path)[0])

    def codes(self, result):
        return {(i[2] if isinstance(i, (list, tuple)) else i["code"]) for i in result["issues"]}

    def test_dataset_from_indexgap_json(self):
        result = self.portfolio({"site": SITE, "pages": ".", "dataset": "cities.csv"})
        self.assertIn("unsupported-number", self.codes(result))

    def test_profile_from_indexgap_json(self):
        result = self.portfolio({"site": SITE, "pages": ".", "profile": "events"})
        self.assertEqual(result["profile"], "events")


class TestBriefNames(Demo):
    def test_colliding_slugs_get_their_own_files(self):
        with open(self.path("rent", "berlin", "index.html"), encoding="utf-8") as fh:
            berlin = fh.read()
        self.write("rent/new-york/index.html", berlin.replace("Berlin", "New York"))
        self.write("rent/new.york/index.html",
                   re.sub(r'<meta name="description"[^>]*>', "",
                          berlin.replace("Berlin", "New Amsterdam")))
        out = os.path.join(self.tmp, "briefs")
        self.run_cli("brief", self.dir, "--site", SITE, "--dataset", self.dataset,
                     "--out-dir", out, "--write")
        files = [os.path.join(b, n) for b, _, names in os.walk(out) for n in names]
        urls = []
        for path in files:
            with open(path, encoding="utf-8") as fh:
                urls += re.findall(r"^url: (.+)$", fh.read(), re.M)
        self.assertIn(SITE + "/rent/new-york/", urls)
        self.assertIn(SITE + "/rent/new.york/", urls)
        self.assertEqual(len(urls), len(set(urls)))
        said = re.search(r"Записано в .*: (\d+) файл", self.stdout.getvalue())
        self.assertEqual(int(said.group(1)), len(files))

    def test_unique_names_is_stable(self):
        briefs = [{"name": "rent/a.md", "url": SITE + "/rent/a.b/"},
                  {"name": "rent/a.md", "url": SITE + "/rent/a-b/"},
                  {"name": "rent/a-2.md", "url": SITE + "/rent/a-2/"},
                  {"name": "Rent/A.md", "url": SITE + "/Rent/A/"}]
        names = {b["url"]: b["name"] for b in repair._unique_names(briefs)}
        self.assertEqual(names[SITE + "/Rent/A/"], "Rent/A.md")
        self.assertEqual(len({n.lower() for n in names.values()}), 4)


class TestStartHereLeadsWithTheSite(Demo):
    def test_robots_blocks_all_is_first_in_html(self):
        self.write("robots.txt", "User-agent: *\nDisallow: /\n")
        out = os.path.join(self.tmp, "c.json")
        self.run_cli("check", self.dir, "--site", SITE, "--dataset", self.dataset, "--out", out)
        with open(os.path.join(self.tmp, "c.html"), encoding="utf-8") as fh:
            page = fh.read()
        first = re.search(r'<div class="first">.*?</div>', page, re.S).group(0)
        codes = re.findall(r"<li><strong>([\w-]+)</strong>", first)
        self.assertEqual(codes[0], "robots-blocks-all")
        self.assertIn("весь сайт", first)


# ============================================================================
# test_129_g17.py
#
# 1.29 (g17): `check --baseline` и воронка `doctor`.
#
# * распавшаяся группа noindex делала оставшиеся закрытыми страницы новыми
#   критичными и «исчезнувшими» одновременно;
# * у unfilled-slot, wrong-link-form и hub-missing-links не было полного
#   предмета: четвёртое поле шаблона не было новым, а исправленное первое —
#   было;
# * находки выключенных --no-aeo / --no-content проверок считались «исчезло»;
# * совет «передай тот же --dataset» при переданном датасете;
# * испорченная база падала трассировкой с кодом 1;
# * doctor: удалённые и закрытые страницы «вернулись в индекс», смена
#   источника индекса и прогон без логов закрывали разрывы, robots.txt не
#   считался закрытием, строки «Citations: 0» были цитатами, а две выгрузки
#   цитирований затирали друг друга.
# ============================================================================


SHOP = "https://shop.example"


def run_cli(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        code = cli.main(list(argv))
    return code, out.getvalue()


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="indexgap-129-g17-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def p(self, *parts):
        return os.path.join(self.tmp, *parts)

    def demo(self, name):
        folder = self.p(name)
        shutil.copytree(DEMO, folder)
        return folder

    def edit(self, folder, rel, old, new):
        path = os.path.join(folder, *rel.split("/"))
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn(old, text)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text.replace(old, new, 1))

    def check(self, folder, name, *extra):
        out = self.p(name, "r.json")
        code, text = run_cli("check", folder, "--site", SITE, "--out", out, *extra)
        with open(out, encoding="utf-8") as fh:
            return code, json.load(fh), text


class GroupDissolved(Tmp):
    def test_reopening_part_of_a_group_is_not_new_critical(self):
        s1, s2 = self.p("s1"), self.p("s2")
        test_pages_closed.catalogue(s1, closed=3, per=7)
        test_pages_closed.catalogue(s2, closed=3, per=7)
        for q in ("q00", "q01"):
            self.edit(s2, f"visa/c02/{q}/index.html",
                      '<meta name="robots" content="noindex">', "")
        self.check(s1, "o1")
        code, data, _ = self.check(s2, "o2", "--strict",
                                   "--baseline", self.p("o1", "r.json"))
        base = data["baseline"]
        self.assertFalse([i for i in base["new"] if i["level"] == "critical"])
        gone_noindex = [i for i in base["fixed"] if i["code"] == "noindex"]
        self.assertEqual(len(gone_noindex), 2)
        self.assertEqual(code, 0)


SLOTS3 = "<p>Rent {{rent}}, deposit {{deposit}}, commute {{commute}}.</p>"
SLOTS4 = "<p>Rent {{rent}}, deposit {{deposit}}, commute {{commute}}, city {{city}}.</p>"
HEAD = "<h2>How the search works</h2>"


class FullSubjects(Tmp):
    def test_fourth_unfilled_slot_is_new_and_fixing_one_is_not(self):
        u1, u2 = self.demo("u1"), self.demo("u2")
        self.edit(u1, "rent/berlin/index.html", HEAD, SLOTS3 + HEAD)
        self.edit(u2, "rent/berlin/index.html", HEAD, SLOTS4 + HEAD)
        self.check(u1, "uo1", "--dataset", os.path.join(u1, "cities.csv"))
        code, data, _ = self.check(u2, "uo2", "--strict", "--dataset",
                                   os.path.join(u2, "cities.csv"),
                                   "--baseline", self.p("uo1", "r.json"))
        self.assertEqual([i["code"] for i in data["baseline"]["new"]], ["unfilled-slot"])
        self.assertEqual(code, 1)
        slot = [i for i in data["issues"] if i["code"] == "unfilled-slot"][0]
        self.assertIn("«{{city}}»", slot["subject"])
        self.edit(u2, "rent/berlin/index.html", "Rent {{rent}}, ", "Rent $1,450, ")
        code, data, _ = self.check(u2, "uo3", "--strict", "--dataset",
                                   os.path.join(u2, "cities.csv"),
                                   "--baseline", self.p("uo2", "r.json"))
        self.assertEqual(data["baseline"]["new"], [])
        self.assertEqual(code, 0)

    def test_fourth_wrong_case_link_is_new_and_fixing_one_is_not(self):
        links = '<p><a href="/">All city guides</a></p>'
        three = ('<p><a href="/">All city guides</a> <a href="/About/">a</a> '
                 '<a href="/rent/Munich/">m</a> <a href="/rent/Hamburg/">h</a></p>')
        four = three.replace("</p>", ' <a href="/rent/Stuttgart/">s</a></p>')
        w1, w2 = self.demo("w1"), self.demo("w2")
        self.edit(w1, "rent/berlin/index.html", links, three)
        self.edit(w2, "rent/berlin/index.html", links, four)
        self.check(w1, "wo1")
        _, data, _ = self.check(w2, "wo2", "--baseline", self.p("wo1", "r.json"))
        self.assertEqual([i["code"] for i in data["baseline"]["new"]], ["wrong-link-form"])
        self.edit(w2, "rent/berlin/index.html", '<a href="/About/">a</a> ', "")
        _, data, _ = self.check(w2, "wo3", "--baseline", self.p("wo2", "r.json"))
        self.assertEqual(data["baseline"]["new"], [])

    def test_old_baseline_without_slot_subject_is_compared_by_text(self):
        u1 = self.demo("u1")
        self.edit(u1, "rent/berlin/index.html", HEAD, SLOTS4 + HEAD)
        self.check(u1, "b")
        path = self.p("b", "r.json")
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        for item in data["issues"]:
            if item["code"] == "unfilled-slot":
                item.pop("subject")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        _, data, _ = self.check(u1, "c", "--baseline", path)
        self.assertEqual(data["baseline"]["new"], [])


class SwitchedOffChecks(Tmp):
    def test_no_aeo_and_no_content_findings_are_unchecked_not_gone(self):
        d = self.demo("d")
        self.edit(d, "rent/berlin/index.html", HEAD, SLOTS3 + HEAD)
        dataset = os.path.join(d, "cities.csv")
        self.check(d, "d1", "--dataset", dataset)
        base = self.p("d1", "r.json")
        _, data, text = self.check(d, "na", "--dataset", dataset, "--no-aeo",
                                   "--baseline", base)
        self.assertEqual(data["baseline"]["fixed"], [])
        self.assertTrue(data["baseline"]["unchecked"])
        self.assertFalse(data["coverage"]["aeo"])
        self.assertIn("в этом прогоне", text)
        _, data, text = self.check(d, "nc", "--dataset", dataset, "--no-content",
                                   "--baseline", base)
        self.assertEqual(data["baseline"]["fixed"], [])
        codes = {i["code"] for i in data["baseline"]["unchecked"]}
        self.assertIn("unfilled-slot", codes)
        self.assertIn("--no-content", text)
        self.assertNotIn("Передай тот же --dataset", text)

    def test_profile_without_facts_names_the_profile(self):
        d = self.demo("d")
        dataset = os.path.join(d, "cities.csv")
        self.check(d, "d1", "--dataset", dataset)
        _, data, text = self.check(d, "pu", "--dataset", dataset, "--profile", "ugc",
                                   "--baseline", self.p("d1", "r.json"))
        self.assertTrue(data["baseline"]["facts_off"])
        self.assertIn("«ugc»", text)
        self.assertNotIn("Передай тот же --dataset", text)


class BrokenBaseline(Tmp):
    def test_malformed_entries_are_an_input_error(self):
        d = self.demo("d")
        self.check(d, "d1")
        with open(self.p("d1", "r.json"), encoding="utf-8") as fh:
            good = json.load(fh)
        for bad in ({"level": "critical", "url": SITE + "/", "code": ["orphan"], "message": "x"},
                    {"level": "critical", "url": 5, "code": "orphan", "message": "x"},
                    {"level": "critical", "url": SITE + "/", "code": "near-duplicate",
                     "message": 5},
                    {"level": "critical", "url": SITE + "/", "code": "near-duplicate",
                     "message": "x", "subject": ["a", ["b"]]}):
            data = dict(good, issues=[bad])
            path = self.p("bad.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            code, _ = run_cli("check", d, "--site", SITE, "--out", self.p("x", "r.json"),
                              "--baseline", path)
            self.assertEqual(code, 2, bad)


def shop(folder, noindex=(), drop=(), robots=""):
    """/rent/item0-9 и /buy/item0-9; `drop` — каких страниц нет в сборке."""
    paths = [f"/{s}/item{i}/" for s in ("rent", "buy") for i in range(10)]

    def page(path, title, links, shut=False):
        d = os.path.join(folder, path.strip("/"))
        os.makedirs(d, exist_ok=True)
        body = " ".join(f"Word{i} about {title} with facts and detail." for i in range(60))
        meta = '<meta name="robots" content="noindex">' if shut else ""
        a = "".join(f'<a href="{x}">{x}</a> ' for x in links)
        with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(f'<!doctype html><html lang="en"><head><title>{title} page</title>'
                     f'<meta name="description" content="Description for {title}.">'
                     f'<link rel="canonical" href="{SHOP}{path}">{meta}</head><body>'
                     f'<h1>{title}</h1><p>{body}</p>{a}</body></html>')
    page("/", "Home", paths + ["/rent/", "/buy/"])
    for s in ("rent", "buy"):
        page(f"/{s}/", s, [p for p in paths if p.startswith(f"/{s}/")] + ["/"])
    for p in paths:
        if p not in drop:
            page(p, p.strip("/").replace("/", " "), ["/"], shut=p in noindex)
    if robots:
        with open(os.path.join(folder, "robots.txt"), "w", encoding="utf-8") as fh:
            fh.write(robots)
    return ["/", "/rent/", "/buy/"] + paths


class Funnel(Tmp):
    def files(self, all_paths):
        sm = self.p("sm.xml")
        with open(sm, "w", encoding="utf-8") as fh:
            fh.write('<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/'
                     'schemas/sitemap/0.9">' + "".join(
                         f"<url><loc>{SHOP}{p}</loc></url>" for p in all_paths) + "</urlset>")
        idx = self.p("idx.csv")
        with open(idx, "w", encoding="utf-8") as fh:
            fh.write("URL\n" + "".join(f"{SHOP}{p}\n" for p in all_paths
                                       if not p.startswith("/buy/item")))
        return sm, idx

    def doctor(self, folder, name, *extra):
        out = self.p(name + ".html")
        code, text = run_cli("doctor", folder, "--site", SHOP, "--out", out, *extra)
        with open(self.p(name + ".json"), encoding="utf-8") as fh:
            return json.load(fh), text

    def test_deleted_and_closed_pages_are_not_back_in_the_index(self):
        all_paths = shop(self.p("a"))
        sm, idx = self.files(all_paths)
        self.doctor(self.p("a"), "r1", "--sitemap", sm, "--indexed", "google=" + idx)
        gone = [f"/buy/item{i}/" for i in range(5)]
        shop(self.p("b"), drop=gone)
        shop(self.p("c"), noindex=gone)
        for folder in ("b", "c"):
            data, _ = self.doctor(self.p(folder), folder, "--sitemap", sm,
                                  "--indexed", "google=" + idx,
                                  "--baseline", self.p("r1.json"))
            self.assertEqual(data["baseline"]["recovered"], [], folder)

    def test_a_real_return_to_the_index_is_still_reported(self):
        all_paths = shop(self.p("a"))
        sm, idx = self.files(all_paths)
        self.doctor(self.p("a"), "r1", "--sitemap", sm, "--indexed", "google=" + idx)
        with open(idx, "a", encoding="utf-8") as fh:
            fh.write(f"{SHOP}/buy/item0/\n")
        data, _ = self.doctor(self.p("a"), "r2", "--sitemap", sm, "--indexed",
                              "google=" + idx, "--baseline", self.p("r1.json"))
        self.assertEqual(data["baseline"]["recovered"], [f"{SHOP}/buy/item0/"])

    def test_other_index_source_is_not_compared(self):
        all_paths = shop(self.p("a"))
        sm, idx = self.files(all_paths)
        self.doctor(self.p("a"), "r1", "--sitemap", sm, "--indexed", "google=" + idx)
        full = self.p("bing.csv")
        with open(full, "w", encoding="utf-8") as fh:
            fh.write("URL\n" + "".join(f"{SHOP}{p}\n" for p in all_paths))
        data, text = self.doctor(self.p("a"), "r2", "--sitemap", sm, "--indexed",
                                 "bing=" + full, "--baseline", self.p("r1.json"))
        trend = data["baseline"]
        self.assertEqual(trend["recovered"], [])
        self.assertEqual(trend["segments"]["closed_gaps"], [])
        self.assertFalse([s for s in trend["steps"] if s["id"] == "indexed"])
        self.assertTrue(trend["index_sources"])
        self.assertIn("разных источников", text)

    def test_ai_gaps_are_not_closed_by_a_run_without_logs(self):
        trend = doctor.compare_runs(
            {"funnel": {}, "ai_segments": None},
            {"funnel": {}, "ai_segments": {"rows": [], "highlighted": [{"segment": "/buy/"}]}})
        self.assertEqual(trend["ai_segments"]["closed_gaps"], [])

    def test_robots_disallow_is_not_indexable(self):
        all_paths = shop(self.p("a"), robots="User-agent: *\nDisallow: /buy/\n")
        sm, idx = self.files(all_paths)
        data, _ = self.doctor(self.p("a"), "r1", "--sitemap", sm, "--indexed", "google=" + idx)
        funnel = data["funnel"]
        self.assertFalse([u for u in funnel["not_indexed"] if "/buy/" in u])
        self.assertEqual(len(funnel["robots_blocked"]), 11)
        self.assertFalse([c for c in data["causes"] if c["id"] == "unexplained"])
        listed = [p for p in all_paths if not p.startswith("/buy/")]
        sm2 = self.p("sm2.xml")
        with open(sm2, "w", encoding="utf-8") as fh:
            fh.write('<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/'
                     'schemas/sitemap/0.9">' + "".join(
                         f"<url><loc>{SHOP}{p}</loc></url>" for p in listed) + "</urlset>")
        data, _ = self.doctor(self.p("a"), "r2", "--sitemap", sm2, "--indexed", "google=" + idx)
        self.assertEqual(data["funnel"]["missing_from_sitemap"], [])
        self.assertFalse(data["segments"]["highlighted"])

    def test_zero_citations_are_not_citations_and_exports_add_up(self):
        all_paths = shop(self.p("a"))
        sm, idx = self.files(all_paths)
        jan, feb = self.p("jan.csv"), self.p("feb.csv")
        with open(jan, "w", encoding="utf-8") as fh:
            fh.write('"Page","Citations"\r\n'
                     f'"{SHOP}/rent/item0/","5"\r\n"{SHOP}/rent/item1/","0"\r\n'
                     f'"{SHOP}/buy/item1/","0"\r\n')
        with open(feb, "w", encoding="utf-8") as fh:
            fh.write(f'"Page","Citations"\r\n"{SHOP}/rent/item0/","3"\r\n')
        data, text = self.doctor(self.p("a"), "r1", "--sitemap", sm, "--indexed",
                                 "google=" + idx, "--indexed", jan, "--indexed", feb)
        cited = [s for s in data["funnel"]["steps"] if s["id"] == "cited"]
        self.assertEqual([s["count"] for s in cited], [1])
        self.assertEqual(data["funnel"]["cited_top"], [[f"{SHOP}/rent/item0/", 8]])
        self.assertIn("сложены", text)


# ============================================================================
# test_129_g19.py
#
# 1.29 (g19): сравнение прогонов doctor, история и портфель.
#
# * страница, ушедшая из воронки раньше (noindex, удалена), — не «вернулась в индекс»;
# * другой набор источников индекса — не сравнивается;
# * логи только в одном прогоне — шаг ИИ-поиска не сравнивается;
# * битые файлы истории не роняют прогон; порядок — по времени с поясом;
# * легенда trend.html помечает значение не из последнего прогона;
# * портфель: колонка ключа, robots/sitemap с опечаткой, hreflang из sitemap,
#   чужой файл в `out`, совпадающие имена отчётов, уровень общего шаблона,
#   незнакомые поля проекта, огромный grace_days.
# ============================================================================


SITE_G19 = "https://example.com"


def funnel(**kw):
    f = {"steps": [], "has_index": True, "has_sitemap": True, "not_indexed": [],
         "missing_from_sitemap": [], "blocked": [], "kinds": {}, "engine_keys": {},
         "display": {}}
    f.update(kw)
    return {"funnel": f}


class TestCompareRuns(unittest.TestCase):
    def test_page_gone_earlier_in_the_funnel_is_not_recovered(self):
        old = funnel(not_indexed=[SITE_G19 + "/a/"], engine_keys={"idx": ["//example.com/b"]},
                     display={"//example.com/a": SITE_G19 + "/a/", "//example.com/b": SITE_G19 + "/b/"})
        new = funnel(not_indexed=[], engine_keys={"idx": ["//example.com/b"]},
                     display={"//example.com/a": SITE_G19 + "/a/", "//example.com/b": SITE_G19 + "/b/"},
                     blocked=[SITE_G19 + "/a/"])
        trend = doctor.compare_runs(new, old)
        self.assertEqual(trend["recovered"], [])

    def test_page_now_in_the_index_is_recovered(self):
        old = funnel(not_indexed=[SITE_G19 + "/a/"], engine_keys={"idx": []})
        new = funnel(not_indexed=[], engine_keys={"idx": ["//example.com/a"]})
        self.assertEqual(doctor.compare_runs(new, old)["recovered"], [SITE_G19 + "/a/"])

    def test_page_that_left_for_noindex_is_not_back_in_sitemap(self):
        disp = {"//example.com/a": SITE_G19 + "/a/"}
        old = funnel(missing_from_sitemap=[SITE_G19 + "/a/"], display=disp)
        new = funnel(missing_from_sitemap=[], display=disp, blocked=[SITE_G19 + "/a/"])
        self.assertEqual(doctor.compare_runs(new, old)["back_in_sitemap"], [])
        new = funnel(missing_from_sitemap=[], display=disp)
        self.assertEqual(doctor.compare_runs(new, old)["back_in_sitemap"], [SITE_G19 + "/a/"])

    def test_added_index_source_is_not_compared(self):
        steps_old = [{"id": "indexed", "name": "x", "count": 3}]
        steps_new = [{"id": "indexed", "name": "x", "count": 6}]
        old = funnel(steps=steps_old, kinds={"google": "index"}, not_indexed=[SITE_G19 + "/a/"],
                     engine_keys={"google": []})
        new = funnel(steps=steps_new, kinds={"google": "index", "bing": "index"},
                     engine_keys={"google": [], "bing": ["//example.com/a"]})
        trend = doctor.compare_runs(new, old)
        self.assertEqual(trend["sources_changed"], {"added": ["bing"], "removed": []})
        self.assertEqual(trend["recovered"], [])
        self.assertEqual(trend["steps"], [])

    def test_renamed_unlabelled_export_is_the_same_source(self):
        old = funnel(kinds={"gsc-week1": "list"})
        new = funnel(kinds={"gsc-week2": "list"})
        self.assertEqual(doctor.compare_runs(new, old)["sources_changed"], {})

    def test_logs_in_one_run_only_are_not_compared(self):
        old = dict(funnel(), ai_crawlers={"bots": [{"name": "OAI-SearchBot", "pages": 7}]})
        new = dict(funnel(), ai_crawlers=None)
        self.assertEqual(doctor.compare_runs(new, old)["not_compared"], ["logs"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli._print_trend(doctor.compare_runs(new, old), "old.json")
        self.assertNotIn("ничего не изменилось", out.getvalue())


class TestHistoryFiles(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="indexgap-129-g19-")
        self.addCleanup(shutil.rmtree, self.root, True)
        os.makedirs(os.path.join(self.root, "runs"))

    def put(self, name, data):
        with open(os.path.join(self.root, "runs", name), "w", encoding="utf-8") as fh:
            json.dump(data, fh)

    def test_damaged_runs_are_skipped(self):
        bodies = [[1, 2], {"funnel": {"steps": 5}}, {"funnel": {"steps": [1]}},
                  {"funnel": {"steps": [{"id": "generated", "count": "10"}]}},
                  {"funnel": {"steps": []}, "segments": {"rows": [{"segment": "/rent/"}]}},
                  {"funnel": {"steps": []}, "_saved": 5}]
        for n, body in enumerate(bodies):
            self.put(f"2026-01-0{n + 1}T00-00-00.json", body)
        self.assertIsNone(history.latest(self.root))
        self.assertEqual(history.series(self.root)["dates"], [])
        history.render(self.root, SITE_G19)

    def test_damaged_baseline_is_a_clean_error(self):
        path = os.path.join(self.root, "bad.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"funnel": {"steps": 5}}, fh)
        with self.assertRaises(SourceError):
            doctor.load_run(path)

    def test_order_follows_saved_time_with_offset(self):
        # Токио: имя «позже», а время — раньше прогона по UTC.
        self.put("2026-11-27T03-00-00.json",
                 {"funnel": {"steps": [], "n": 1}, "_saved": "2026-11-27T03:00:00+09:00"})
        self.put("2026-11-26T19-00-00.json",
                 {"funnel": {"steps": [], "n": 2}, "_saved": "2026-11-26T19:00:00+00:00"})
        self.assertEqual(history.latest(self.root)["funnel"]["n"], 2)

    def test_saved_time_carries_an_offset(self):
        path = history.save(self.root, {"funnel": {"steps": []}},
                            now=datetime.datetime(2026, 1, 5, 10, 0, 0))
        with open(path, encoding="utf-8") as fh:
            saved = json.load(fh)["_saved"]
        self.assertIsNotNone(datetime.datetime.fromisoformat(saved).tzinfo)

    def test_legend_marks_a_value_from_an_older_run(self):
        self.put("2026-01-01T00-00-00.json", {"funnel": {"steps": [
            {"id": "generated", "name": "Gen", "count": 10},
            {"id": "indexed", "name": "Idx", "count": 3}]}, "_saved": "2026-01-01T00:00:00"})
        self.put("2026-01-02T00-00-00.json", {"funnel": {"steps": [
            {"id": "generated", "name": "Gen", "count": 11}]}, "_saved": "2026-01-02T00:00:00"})
        with open(history.render(self.root, SITE_G19), encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("Idx: 3 (2026-01-01)", text)
        self.assertIn("Gen: 11</li>", text)


PAGE = ('<!doctype html><html lang="en"><head><title>{t}</title>'
        '<meta name="description" content="{t} description of this page for tests">'
        '<link rel="canonical" href="{u}"></head><body><h1>{t}</h1><p>{body}</p>'
        '<a href="/">home</a><a href="/one/">one</a></body></html>')


class TestPortfolio(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-129-g19-pf-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.root = os.path.join(self.dir, "site")
        for rel, title in (("", "Home"), ("one/", "One")):
            os.makedirs(os.path.join(self.root, rel), exist_ok=True)
            with open(os.path.join(self.root, rel, "index.html"), "w", encoding="utf-8") as fh:
                fh.write(PAGE.format(t=title, u=SITE_G19 + "/" + rel,
                                     body="Plain neutral words about a sample topic. " * 30))

    def spec(self, **kw):
        path = os.path.join(self.dir, "p.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"projects": [dict({"name": "x", "root": "site", "site": SITE_G19}, **kw)]}, fh)
        return portfolio.read_portfolio(path)[0]

    def test_typo_in_robots_or_sitemap_fails_the_project(self):
        for key in ("robots", "sitemap"):
            result = portfolio.run_one(self.spec(**{key: "missing.txt"}))
            self.assertIn("missing.txt", result["error"])

    def test_explicit_keyword_column_must_exist(self):
        with open(os.path.join(self.dir, "d.csv"), "w", encoding="utf-8") as fh:
            fh.write("Keyword,price\none,10\n")
        result = portfolio.run_one(self.spec(dataset="d.csv", keyword="nosuch"))
        self.assertIn("nosuch", result["error"])
        result = portfolio.run_one(self.spec(dataset="d.csv"))
        self.assertEqual(result["error"], "")
        self.assertTrue(any("Keyword" in n for n in result["notes"]))

    def test_out_does_not_overwrite_a_site_page(self):
        target = os.path.join(self.root, "one", "index.html")
        result = portfolio.run_one(self.spec(out="site/one/index.html"))
        self.assertTrue(result["error"])
        with open(target, encoding="utf-8") as fh:
            self.assertNotIn(cli.REPORT_MARK, fh.read())

    def test_unwritable_out_fails_only_that_project(self):
        os.makedirs(os.path.join(self.dir, "blocker"))
        with open(os.path.join(self.dir, "blocker", "f"), "w") as fh:
            fh.write("x")
        result = portfolio.run_one(self.spec(out="blocker/f/r.html"))
        self.assertTrue(result["error"])

    def test_unknown_project_field_is_noted(self):
        result = portfolio.run_one(self.spec(datset="d.csv"))
        self.assertTrue(any("datset" in n and "dataset" in n for n in result["notes"]))

    def test_sitemap_hreflang_is_applied(self):
        sm = os.path.join(self.dir, "sm.xml")
        with open(sm, "w", encoding="utf-8") as fh:
            fh.write('<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/'
                     'sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">'
                     f'<url><loc>{SITE_G19}/one/</loc><xhtml:link rel="alternate" hreflang="en-gb" '
                     f'href="{SITE_G19}/one/"/></url><url><loc>{SITE_G19}/</loc></url></urlset>')
        result = portfolio.run_one(self.spec(sitemap="sm.xml"))
        self.assertTrue(any("hreflang" in n for n in result["notes"]))

    def test_huge_grace_days_is_a_project_error(self):
        result = portfolio.run_one(self.spec(profile="events",
                                             freshness={"grace_days": 10 ** 10}))
        self.assertIn("grace_days", result["error"])
        with self.assertRaises(SourceError):
            settings.check_section("freshness", {"grace_days": float("inf")})

    def test_colliding_report_names_get_distinct_files(self):
        path = os.path.join(self.dir, "pf.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"projects": [{"name": "shop/a", "root": "site", "site": SITE_G19},
                                    {"name": "shop a", "root": "site", "site": SITE_G19}]}, fh)
        reports = os.path.join(self.dir, "r")
        parser = cli.build_parser()
        args = parser.parse_args(["portfolio", path, "--out", os.path.join(self.dir, "o.html"),
                                  "--reports", reports])
        with contextlib.redirect_stdout(io.StringIO()):
            args.func(args)
        self.assertEqual(sorted(os.listdir(reports)), ["shop-a-2.html", "shop-a.html"])


class TestPatterns(unittest.TestCase):
    def result(self, name, issues):
        return {"name": name, "error": "", "pages": 10, "issues": issues,
                "page_urls": [u for _, u, _, _ in issues]}

    def test_level_is_the_most_severe(self):
        out = portfolio.common_patterns([
            self.result("a", [("warning", SITE_G19 + "/a/", "canonical-elsewhere", "m")]),
            self.result("b", [("info", SITE_G19 + "/b/", "canonical-elsewhere", "m")])])
        self.assertEqual(out[0]["level"], "warning")


# ============================================================================
# test_baseline.py
#
# `check --baseline`: CI падает только на новых находках.
#
# Сайт, у которого уже есть сотня старых критичных находок, не может включить
# `--strict` в CI: сборка красная с первого дня, и её отключают. Базовая
# линия — данные прошлого прогона (`indexgap-check.json`). Находка, которая
# в ней уже была, считается долгом, а не поломкой; новая — поломкой.
# ============================================================================


SITE_BASELINE = "https://example.com"


def page(title, body="Текст страницы про аренду техники в городе."):
    head = f"<title>{title}</title>" if title else ""
    return (f"<!doctype html><html lang=\"ru\"><head>{head}"
            "<meta name=\"description\" content=\"Аренда техники\"></head>"
            f"<body><main><h1>Аренда</h1><p>{body}</p>"
            "<a href=\"/\">Главная</a> <a href=\"/a/\">Аренда А</a> "
            "<a href=\"/b/\">Аренда Б</a> <a href=\"/c/\">Аренда В</a></main></body></html>")


class Baseline(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-baseline-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.site = os.path.join(self.dir, "site")
        self.write("index.html", page("Аренда техники"))
        self.write("a/index.html", page(""))          # старый долг: нет title
        self.base = os.path.join(self.dir, "base.json")
        self.assertEqual(self.check("--out", self.base), 0)

    def write(self, name, text):
        path = os.path.join(self.site, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def check(self, *extra):
        self.stdout, self.stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(self.stdout), contextlib.redirect_stderr(self.stderr):
            return cli.main(["check", self.site, "--site", SITE_BASELINE, *extra])

    def data(self, path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)

    def test_old_debt_does_not_fail_the_build(self):
        out = os.path.join(self.dir, "now.json")
        self.assertEqual(self.check("--baseline", self.base, "--strict", "--out", out), 0)
        self.assertEqual(self.data(out)["baseline"]["new"], [])

    def test_without_baseline_strict_still_fails_on_debt(self):
        self.assertEqual(self.check("--strict", "--out", os.path.join(self.dir, "x.json")), 1)

    def test_a_new_critical_fails_and_is_named(self):
        self.write("b/index.html", page(""))
        out = os.path.join(self.dir, "now.json")
        self.assertEqual(self.check("--baseline", self.base, "--strict", "--out", out), 1)
        new = self.data(out)["baseline"]["new"]
        self.assertIn({"level": "critical", "url": SITE_BASELINE + "/b/", "code": "no-title"},
                      [{k: i[k] for k in ("level", "url", "code")} for i in new])
        self.assertNotIn(SITE_BASELINE + "/a/", [i["url"] for i in new])
        self.assertIn("/b/", self.stdout.getvalue())

    def test_a_new_warning_does_not_fail_strict(self):
        # --strict падает на критичных; база этого не меняет.
        self.write("b/index.html", page("Аренда Б", body="коротко"))
        out = os.path.join(self.dir, "now.json")
        code = self.check("--baseline", self.base, "--strict", "--out", out)
        new = self.data(out)["baseline"]["new"]
        self.assertFalse([i for i in new if i["level"] == "critical"])
        self.assertEqual(code, 0)

    def test_fixed_findings_are_listed(self):
        self.write("a/index.html", page("Аренда А"))
        out = os.path.join(self.dir, "now.json")
        self.assertEqual(self.check("--baseline", self.base, "--out", out), 0)
        fixed = self.data(out)["baseline"]["fixed"]
        self.assertIn(("no-title", SITE_BASELINE + "/a/"), [(i["code"], i["url"]) for i in fixed])

    def test_url_spelling_does_not_make_a_finding_new(self):
        # Базу могли снять с другим --site: со слэшем на конце, в другом регистре хоста.
        out = os.path.join(self.dir, "now.json")
        self.stdout = io.StringIO()
        with contextlib.redirect_stdout(self.stdout), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["check", self.site, "--site", "https://EXAMPLE.com/",
                             "--baseline", self.base, "--strict", "--out", out])
        self.assertEqual(code, 0)
        self.assertEqual(self.data(out)["baseline"]["new"], [])

    def test_baseline_can_be_the_file_being_written(self):
        # Обычный CI: один и тот же indexgap-check.json — и база, и результат.
        self.assertEqual(self.check("--baseline", self.base, "--strict", "--out", self.base), 0)
        self.assertEqual(self.data(self.base)["baseline"]["new"], [])

    def test_out_named_only_by_its_extension(self):
        for name in (".json", ".html"):
            html_path, json_path = cli.report_pair(os.path.join("r", name))
            self.assertEqual((html_path, json_path),
                             (os.path.join("r", "indexgap-report.html"),
                              os.path.join("r", "indexgap-report.json")))

    def test_a_baseline_saved_with_a_bom_is_read(self):
        with open(self.base, encoding="utf-8") as fh:
            text = fh.read()
        with open(self.base, "w", encoding="utf-8-sig") as fh:
            fh.write(text)
        out = os.path.join(self.dir, "now.json")
        self.assertEqual(self.check("--baseline", self.base, "--strict", "--out", out), 0)

    def test_a_swapped_subject_is_a_new_finding(self):
        old = [{"level": "critical", "url": "robots.txt", "code": "ai-crawler-blocked",
                "message": "PerplexityBot закрыт: ответы Perplexity"}]
        now = [("critical", "robots.txt", "ai-crawler-blocked", "OAI-SearchBot закрыт: ChatGPT")]
        diff = cli.compare_baseline(now, old)
        self.assertEqual(len(diff["new"]), 1)
        self.assertEqual(len(diff["fixed"]), 1)
        old = [{"level": "warning", "url": SITE_BASELINE + "/a/", "code": "broken-link",
                "message": "ссылок на страницы, которых нет в сборке: 1 — /old"}]
        same = [("warning", SITE_BASELINE + "/a/", "broken-link",
                 "links to pages missing from the build: 1 — /old")]
        self.assertEqual(cli.compare_baseline(same, old)["new"], [])
        moved = [("warning", SITE_BASELINE + "/a/", "broken-link",
                  "ссылок на страницы, которых нет в сборке: 1 — /new")]
        self.assertEqual(len(cli.compare_baseline(moved, old)["new"]), 1)

    def test_a_foreign_file_is_refused(self):
        foreign = os.path.join(self.dir, "package.json")
        with open(foreign, "w", encoding="utf-8") as fh:
            json.dump({"name": "site"}, fh)
        self.assertEqual(self.check("--baseline", foreign, "--out",
                                    os.path.join(self.dir, "x.json")), 2)
        self.assertIn("package.json", self.stderr.getvalue())

    def test_a_missing_baseline_says_how_to_make_one(self):
        missing = os.path.join(self.dir, "nope.json")
        self.assertEqual(self.check("--baseline", missing, "--out",
                                    os.path.join(self.dir, "x.json")), 2)
        self.assertIn("--out", self.stderr.getvalue())


if __name__ == "__main__":
    unittest.main()


class ExitCodes(Baseline):
    def test_a_missing_sitemap_file_is_an_error(self):
        self.assertEqual(self.check("--sitemap", os.path.join(self.dir, "nope.xml"),
                                    "--out", os.path.join(self.dir, "x.json")), 2)
        self.assertIn("nope.xml", self.stderr.getvalue())

    def test_an_unreadable_sitemap_is_an_error(self):
        bad = os.path.join(self.dir, "sitemap.xml")
        with open(bad, "w", encoding="utf-8") as fh:
            fh.write("<!doctype html><html><body>404</body></html>")
        self.assertEqual(self.check("--sitemap", bad, "--out", os.path.join(self.dir, "x.json")), 2)
        self.assertIn("sitemap", self.stderr.getvalue())

    def test_a_missing_robots_file_is_an_error(self):
        self.assertEqual(self.check("--robots", os.path.join(self.dir, "robots.txt"),
                                    "--out", os.path.join(self.dir, "x.json")), 2)


if __name__ == "__main__":
    unittest.main()
