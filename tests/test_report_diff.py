# -*- coding: utf-8 -*-
"""
`indexgap diff`: что сломает деплой и куда ведут редиректы удалённых страниц.

Собрано из:
- test_diff.py — `indexgap diff OLD NEW`: что сломает этот деплой.
- test_127_diff.py — 1.27: `indexgap diff` и правила редиректов, которые он понимал не так, как хостинг.
- test_129_g16.py — 1.29 (g16): `indexgap diff` — куда на самом деле ведут редиректы удалённых
"""

import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода

from indexgap import cli, diff


# ============================================================================
# test_diff.py
#
# `indexgap diff OLD NEW`: что сломает этот деплой.
#
# Каждая сборка по отдельности может выглядеть прилично: пропавшая страница
# не оставляет находки, а noindex на всём разделе — это одна строка в шаблоне.
# Видно это только в сравнении со сборкой, которая сейчас на проде.
# ============================================================================


SITE = "https://example.com"
CITIES = 8


def page(title, words=80, head="", h1=None, description="Аренда техники в городе, цены"):
    body = " ".join(f"слово{i}" for i in range(words))
    links = "".join(f'<a href="/city/c{i}/">Город {i}</a> ' for i in range(CITIES))
    return (f"<!doctype html><html lang=\"ru\"><head><title>{title}</title>"
            f"<meta name=\"description\" content=\"{description}\">{head}</head>"
            f"<body><main><h1>{h1 or title}</h1><p>{body}</p>"
            f"<a href=\"/\">Главная</a> {links}</main></body></html>")


class Build:
    def __init__(self, root):
        self.root = root
        self.write("index.html", page("Аренда техники"))
        for i in range(CITIES):
            self.write(f"city/c{i}/index.html", page(f"Аренда в городе {i}"))

    def write(self, name, text):
        path = os.path.join(self.root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def remove(self, name):
        shutil.rmtree(os.path.join(self.root, name))


class Diff(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-diff-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.old = Build(os.path.join(self.dir, "old"))
        self.new = Build(os.path.join(self.dir, "new"))
        self.out = os.path.join(self.dir, "d.html")

    def run_diff(self, *extra):
        self.stdout, self.stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(self.stdout), contextlib.redirect_stderr(self.stderr):
            code = cli.main(["diff", self.old.root, self.new.root, "--site", SITE,
                             "--out", self.out, *extra])
        data = None
        if os.path.exists(os.path.join(self.dir, "d.json")):
            with open(os.path.join(self.dir, "d.json"), encoding="utf-8") as fh:
                data = json.load(fh)
        return code, data

    def codes(self, data, level=None):
        return [(i["code"], i["url"]) for i in data["items"]
                if level is None or i["level"] == level]

    def test_identical_builds_have_nothing_to_say(self):
        code, data = self.run_diff("--strict")
        self.assertEqual(code, 0)
        self.assertEqual(data["schema"], 2)
        self.assertIn("_indexgap", data)
        self.assertEqual(data["summary"], {"critical": 0, "warning": 0, "info": 0})
        self.assertTrue(os.path.exists(self.out))

    def test_a_removed_indexable_page_is_critical(self):
        self.new.remove("city/c3")
        code, data = self.run_diff("--strict")
        self.assertEqual(code, 1)
        self.assertIn(("page-removed", SITE + "/city/c3/"), self.codes(data, "critical"))
        self.assertIn("page-removed", self.stdout.getvalue())

    def test_without_strict_the_exit_code_is_zero(self):
        self.new.remove("city/c3")
        code, _ = self.run_diff()
        self.assertEqual(code, 0)

    def test_a_redirect_in_the_new_build_covers_the_removed_page(self):
        self.new.remove("city/c3")
        self.new.write("_redirects", "# moved\n/city/c3/  /city/c4/  301\n")
        code, data = self.run_diff("--strict")
        self.assertEqual(code, 0)
        self.assertIn(("page-redirected", SITE + "/city/c3/"), self.codes(data, "info"))
        # Путь печатается относительным, а на другом диске Windows — как есть.
        self.assertEqual([os.path.abspath(p) for p in data["redirects"]],
                         [os.path.abspath(os.path.join(self.new.root, "_redirects"))])

    def test_a_redirect_to_a_page_that_is_also_gone_is_a_warning(self):
        self.new.remove("city/c3")
        self.new.write("_redirects", "/city/c3 /city/nowhere/ 301\n")
        _, data = self.run_diff()
        self.assertIn(("page-redirected", SITE + "/city/c3/"), self.codes(data, "warning"))

    def test_splat_rules_in_netlify_toml_and_vercel_json(self):
        rules = diff._netlify_toml('[[redirects]]\nfrom = "/city/*"\nto = "/towns/:splat"\n'
                                   'status = 301\n\n[build]\ncommand = "x"\n', "netlify.toml")
        self.assertEqual(diff.redirect_for(rules, SITE + "/city/c3/"), "/towns/:splat")
        rules = diff._vercel(json.dumps({"redirects": [
            {"source": "/city/:slug", "destination": "/towns/:slug", "permanent": True}]}),
            "vercel.json")
        self.assertEqual(diff.redirect_for(rules, SITE + "/city/c3/"), "/towns/:slug")
        self.assertEqual(diff.redirect_for(rules, SITE + "/city/c3/deeper/"), "")
        # Правило 404 — не редирект: адрес отвечает ошибкой (и правила ниже не действуют).
        self.assertEqual(diff.redirect_for(diff._netlify_lines("/old /new 404\n", "_redirects"),
                                           SITE + "/old"), "")

    def test_a_page_that_gets_noindex_is_closed(self):
        self.new.write("city/c1/index.html",
                       page("Аренда в городе 1", head='<meta name="robots" content="noindex">'))
        code, data = self.run_diff("--strict")
        self.assertEqual(code, 1)
        self.assertIn(("page-closed", SITE + "/city/c1/"), self.codes(data, "critical"))
        closed = [i for i in data["items"] if i["code"] == "page-closed"][0]
        self.assertIn("noindex", closed["message"])
        # Та же беда не считается второй раз как новая находка `noindex`.
        self.assertFalse([i for i in data["items"] if i["code"] == "new-finding"
                          and i["url"] == SITE + "/city/c1/"])

    def test_a_canonical_that_starts_pointing_elsewhere_closes_the_page(self):
        self.new.write("city/c1/index.html", page(
            "Аренда в городе 1", head=f'<link rel="canonical" href="{SITE}/city/c2/">'))
        _, data = self.run_diff()
        closed = [i for i in data["items"] if i["code"] == "page-closed"]
        self.assertEqual([i["url"] for i in closed], [SITE + "/city/c1/"])
        self.assertIn("/city/c2/", closed[0]["message"])

    def test_a_template_wide_title_change_is_summarised_per_pattern(self):
        for i in range(CITIES):
            self.new.write(f"city/c{i}/index.html", page(f"Город {i} — аренда",
                                                         h1=f"Аренда в городе {i}"))
        _, data = self.run_diff()
        changes = [c for c in data["template_changes"] if c["template"]]
        self.assertEqual([(c["pattern"], c["field"]) for c in changes], [("/city/*/", "title")])
        self.assertEqual(changes[0]["changed"], CITIES)
        self.assertEqual(changes[0]["pages"], CITIES)
        self.assertIn(("template-change", "/city/*/"), self.codes(data, "warning"))
        self.assertIn("/city/*/", self.stdout.getvalue())

    def test_one_changed_title_is_not_a_template_change(self):
        self.new.write("city/c1/index.html", page("Новое имя", h1="Аренда в городе 1"))
        _, data = self.run_diff()
        self.assertFalse([c for c in data["template_changes"] if c["template"]])
        self.assertNotIn(("template-change", "/city/*/"), self.codes(data, "warning"))

    def test_text_that_halves_is_flagged(self):
        self.new.write("city/c2/index.html", page("Аренда в городе 2", words=20))
        _, data = self.run_diff()
        self.assertIn(("text-shrunk", SITE + "/city/c2/"), self.codes(data, "warning"))
        shrunk = data["shrunk"][0]
        self.assertGreater(shrunk["drop"], 0.5)

    def test_new_pages_are_counted_per_pattern(self):
        for i in range(CITIES, CITIES + 6):
            self.new.write(f"city/c{i}/index.html", page(f"Аренда в городе {i}"))
        self.new.write("about/index.html", page("О нас"))
        _, data = self.run_diff()
        self.assertEqual(data["added"]["total"], 7)
        by = {a["pattern"]: a["pages"] for a in data["added"]["by_pattern"]}
        self.assertEqual(by, {"/city/*/": 6, "other": 1})

    def test_a_new_critical_finding_is_reported(self):
        # Пропавший title — находка `check`, а не изменение страницы как таковой.
        self.new.write("city/c5/index.html",
                       page("", h1="Аренда в городе 5").replace("<title></title>", ""))
        code, data = self.run_diff("--strict")
        self.assertEqual(code, 1)
        new = [i for i in data["items"] if i["code"] == "new-finding"]
        self.assertIn(SITE + "/city/c5/", [i["url"] for i in new])
        self.assertIn("no-title", [i["code"] for i in data["findings"]["new"]])

    def test_no_checks_skips_the_findings_delta(self):
        code, data = self.run_diff("--no-checks")
        self.assertEqual(code, 0)
        self.assertIsNone(data["findings"])

    def test_bad_input_exits_2(self):
        self.stderr = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(self.stderr):
            code = cli.main(["diff", self.old.root, os.path.join(self.dir, "nope"),
                             "--site", SITE, "--out", self.out])
        self.assertEqual(code, 2)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(["diff", self.old.root, self.old.root,
                                       "--site", SITE, "--out", self.out]), 2)

    def test_site_is_required(self):
        err = io.StringIO()
        here = os.getcwd()
        os.chdir(self.dir)              # чтобы indexgap.json самого репозитория не нашёлся
        self.addCleanup(os.chdir, here)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = cli.main(["diff", self.old.root, self.new.root, "--out", self.out])
        self.assertEqual(code, 2)
        self.assertIn("--site", err.getvalue())

    def test_the_html_report_lists_the_changes(self):
        self.new.remove("city/c3")
        self.run_diff()
        with open(self.out, encoding="utf-8") as fh:
            html = fh.read()
        self.assertIn("<!-- indexgap-report -->", html)
        self.assertIn("page-removed", html)
        self.assertIn("/city/c3/", html)

    def test_the_report_does_not_overwrite_a_foreign_file(self):
        with open(self.out, "w", encoding="utf-8") as fh:
            fh.write("<html>чужой файл</html>")
        code, _ = self.run_diff()
        self.assertEqual(code, 2)


DEMO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "examples", "demo-site")


class DiffDataset(unittest.TestCase):
    """
    Выдуманное число — находка check только при датасете. Без `--dataset`
    у diff новая выдумка в NEW проходила молча, если датасет не назван
    в indexgap.json.
    """

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-diff-ds-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.old = os.path.join(self.dir, "old")
        self.new = os.path.join(self.dir, "new")
        for root in (self.old, self.new):
            shutil.copytree(DEMO, root, ignore=shutil.ignore_patterns("cities.csv"))
        self.dataset = os.path.join(self.dir, "cities.csv")
        shutil.copy(os.path.join(DEMO, "cities.csv"), self.dataset)
        berlin = os.path.join(self.new, "rent", "berlin", "index.html")
        with open(berlin, encoding="utf-8") as fh:
            text = fh.read()
        with open(berlin, "w", encoding="utf-8") as fh:
            fh.write(text.replace("34 minutes.", "34 minutes, and the agency fee is $2,999."))
        self.out = os.path.join(self.dir, "d.html")

    def run_diff(self, *extra):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["diff", self.old, self.new, "--site", "https://demo.example",
                             "--out", self.out, *extra])
        with open(os.path.join(self.dir, "d.json"), encoding="utf-8") as fh:
            return code, json.load(fh)

    def invented(self, data):
        return [i["url"] for i in data["items"] if i["code"] == "new-finding"
                and i["message"].startswith("unsupported-number")]

    def test_without_a_dataset_the_invented_number_is_not_compared(self):
        _, data = self.run_diff()
        self.assertEqual(self.invented(data), [])

    def test_with_a_dataset_a_new_invented_number_is_a_new_finding(self):
        code, data = self.run_diff("--dataset", self.dataset, "--strict")
        self.assertEqual(code, 1)
        # Гамбург выдуман в обеих сборках — это не новое; Берлин — новое.
        self.assertEqual(self.invented(data), ["https://demo.example/rent/berlin/"])
        self.assertEqual(data["dataset"], self.dataset)

    def test_the_keyword_column_is_passed_along(self):
        with open(self.dataset, encoding="utf-8") as fh:
            text = fh.read()
        with open(self.dataset, "w", encoding="utf-8") as fh:
            fh.write(text.replace("keyword,", "slug,", 1))
        _, data = self.run_diff("--dataset", self.dataset, "--keyword", "slug")
        self.assertEqual(self.invented(data), ["https://demo.example/rent/berlin/"])

    def test_a_missing_dataset_exits_2(self):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["diff", self.old, self.new, "--site", "https://demo.example",
                             "--out", self.out, "--dataset", os.path.join(self.dir, "no.csv")])
        self.assertEqual(code, 2)


class English(unittest.TestCase):
    """В английском режиме у diff не остаётся русского — ни в консоли, ни в отчёте."""

    def setUp(self):
        from indexgap import i18n
        self.i18n = i18n
        i18n.set_lang("en")
        self.dir = tempfile.mkdtemp(prefix="indexgap-diff-en-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def tearDown(self):
        self.i18n.set_lang("ru")

    def test_everything_is_english(self):
        for side in ("old", "new"):
            for i in range(8):
                if side == "new" and i == 3:
                    continue
                head = ('<meta name="robots" content="noindex">'
                        if side == "new" and i == 1 else "")
                title = f"City {i} rental" if side == "old" else f"Rental in city {i}"
                words = 20 if side == "new" and i == 2 else 80
                path = os.path.join(self.dir, side, "city", f"c{i}", "index.html")
                os.makedirs(os.path.dirname(path))
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(f"<html lang=\"en\"><head><title>{title}</title>{head}</head>"
                             f"<body><main><h1>City {i}</h1><p>"
                             + " ".join(f"word{n}" for n in range(words))
                             + "</p></main></body></html>")
        out = io.StringIO()
        report = os.path.join(self.dir, "d.html")
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            cli.main(["diff", os.path.join(self.dir, "old"), os.path.join(self.dir, "new"),
                      "--site", SITE, "--lang", "en", "--out", report])
        with open(report, encoding="utf-8") as fh:
            html = fh.read()
        for text in (out.getvalue(), html):
            self.assertEqual(re.findall(r"[А-Яа-яЁё]", text), [], text[:300])
        self.assertIn("page-removed", out.getvalue())
        self.assertIn("template change", out.getvalue())


# ============================================================================
# test_127_diff.py
#
# 1.27: `indexgap diff` и правила редиректов, которые он понимал не так, как хостинг.
#
# * `redirects` в vercel.json и `301!` у Netlify срабатывают раньше файлов:
#   раздел, уведённый на главную, оставался «без изменений».
# * `_redirects` читается только из каталога публикации.
# * Правило 404/410 — ответ, а не редирект; перезапись 200 на главную для одного
#   раздела — мягкий 404, как и запасной вход SPA.
# * Условные правила (has, Language=, параметр запроса) у обхода не срабатывают.
# * canonical на другой хост и смена формы адреса — правка шаблона.
# * Заглушка в пустоту — то же, что редирект в пустоту.
# * Раздел, уехавший редиректом, не приносит старые находки как новые.
# * `:slug(regex)`, `routes`, `redirects = [{…}]` — тоже правила.
# ============================================================================


SITE_DIFF127 = "https://demo.example"


def page_diff127(title, words=120, head="", prefix=""):
    body = " ".join(f"word{i} text" for i in range(words))
    links = "".join(f'<a href="{prefix}/rent/c{i}/">City {i}</a> ' for i in range(CITIES))
    return (f'<!doctype html><html lang="en"><head><title>{title}</title>'
            f'<meta name="description" content="Rent things in the city, prices and tips for '
            f'{title}">{head}</head><body><main><h1>{title}</h1><p>{body}</p>'
            f'<a href="{prefix}/">Home</a> {links}</main></body></html>')


class BuildDiff127:
    def __init__(self, root, prefix="", head=lambda url: ""):
        self.root = root
        base = prefix.strip("/") + "/" if prefix else ""
        self.write(base + "index.html", page_diff127("Rent home", head=head(prefix + "/"), prefix=prefix))
        for i in range(CITIES):
            url = f"{prefix}/rent/c{i}/"
            self.write(f"{base}rent/c{i}/index.html",
                       page_diff127(f"Rent in city {i}", head=head(url), prefix=prefix))

    def write(self, name, text):
        path = os.path.join(self.root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def remove(self, name):
        shutil.rmtree(os.path.join(self.root, name))


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-127-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.old = BuildDiff127(os.path.join(self.dir, "old"))
        self.new = BuildDiff127(os.path.join(self.dir, "new"))
        self.out = os.path.join(self.dir, "d.html")

    def run_diff(self, *extra, new=None):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["diff", self.old.root, new or self.new.root, "--site", SITE_DIFF127,
                             "--out", self.out, *extra])
        with open(os.path.join(self.dir, "d.json"), encoding="utf-8") as fh:
            return code, json.load(fh)

    def level(self, data, url, code=None):
        got = [i["level"] for i in data["items"]
               if i["url"] == url and (code is None or i["code"] == code)]
        return got[0] if got else None


class ForcedRedirects(Base):
    """#43: правило раньше файла уводит страницу, которая есть в сборке."""

    def test_vercel_redirect_of_a_built_section_to_home_is_critical(self):
        self.new.write("vercel.json", json.dumps({"redirects": [
            {"source": "/rent/:slug", "destination": "/", "permanent": True}]}))
        code, data = self.run_diff("--strict", "--no-checks")
        self.assertEqual(code, 1)
        self.assertEqual(self.level(data, SITE_DIFF127 + "/rent/c1/", "page-redirected"), "critical")

    def test_forced_netlify_rule_to_another_host_is_a_warning(self):
        self.new.write("_redirects", "/rent/*  https://shop.example/:splat  301!\n")
        _, data = self.run_diff("--no-checks")
        self.assertEqual(self.level(data, SITE_DIFF127 + "/rent/c1/", "page-redirected"), "warning")

    def test_unforced_rule_does_not_shadow_a_built_page(self):
        self.new.write("_redirects", "/rent/*  /  301\n")
        code, data = self.run_diff("--strict", "--no-checks")
        self.assertEqual((code, data["summary"]["critical"], data["summary"]["warning"]), (0, 0, 0))

    def test_trailing_slash_and_host_redirects_are_not_findings(self):
        self.new.write("vercel.json", json.dumps({"redirects": [
            {"source": "/:path*/", "destination": "/:path*", "permanent": True},
            {"source": "/:path*", "has": [{"type": "host", "value": "www.demo.example"}],
             "destination": "https://demo.example/:path*", "permanent": True}]}))
        code, data = self.run_diff("--strict", "--no-checks")
        self.assertEqual((code, data["summary"]["critical"], data["summary"]["warning"]), (0, 0, 0))

    def test_forced_404_closes_a_built_page(self):
        self.new.write("_redirects", "/rent/c2  /404.html  404!\n")
        _, data = self.run_diff("--no-checks")
        self.assertEqual(self.level(data, SITE_DIFF127 + "/rent/c2/", "page-closed"), "critical")


class RedirectFilePlaces(Base):
    """#44: `_redirects` — только в каталоге публикации."""

    def test_redirects_next_to_the_publish_dir_are_not_deployed(self):
        proj = os.path.join(self.dir, "proj")
        dist = BuildDiff127(os.path.join(proj, "dist"))
        dist.remove("rent/c1")
        with open(os.path.join(proj, "_redirects"), "w", encoding="utf-8") as fh:
            fh.write("/rent/c1/ /rent/c0/ 301\n")
        _, data = self.run_diff("--no-checks", new=dist.root)
        self.assertEqual(data["redirects"], [])
        self.assertEqual(self.level(data, SITE_DIFF127 + "/rent/c1/", "page-removed"), "critical")

    def test_netlify_toml_one_level_up_is_still_read(self):
        proj = os.path.join(self.dir, "proj")
        dist = BuildDiff127(os.path.join(proj, "dist"))
        dist.remove("rent/c1")
        with open(os.path.join(proj, "netlify.toml"), "w", encoding="utf-8") as fh:
            fh.write('[[redirects]]\nfrom = "/rent/c1/"\nto = "/rent/c0/"\nstatus = 301\n')
        _, data = self.run_diff("--no-checks", new=dist.root)
        self.assertEqual(self.level(data, SITE_DIFF127 + "/rent/c1/", "page-redirected"), "info")


class Answers(Base):
    """#45, #46: ошибка и мягкий 404 — не редирект."""

    def test_404_and_410_rules_stop_a_later_catch_all(self):
        for i in (1, 2, 3):
            self.new.remove(f"rent/c{i}")
        for i in range(4):
            self.new.write(f"flats/c{i}/index.html", page_diff127(f"Flat {i}"))
        self.new.write("_redirects", "/rent/c1 /404.html 404\n/rent/c2 /gone.html 410\n"
                                     "/rent/* /flats/:splat 301\n")
        _, data = self.run_diff("--no-checks")
        self.assertEqual(self.level(data, SITE_DIFF127 + "/rent/c1/", "page-removed"), "critical")
        self.assertEqual(self.level(data, SITE_DIFF127 + "/rent/c2/", "page-removed"), "critical")
        self.assertEqual(self.level(data, SITE_DIFF127 + "/rent/c3/", "page-redirected"), "info")
        c2 = [r for r in data["removed"] if r["url"] == SITE_DIFF127 + "/rent/c2/"][0]
        self.assertEqual((c2["redirect"], c2["answer"]), (None, "410"))

    def test_section_rewrite_to_home_is_a_soft_404(self):
        for i in (1, 2):
            self.new.remove(f"rent/c{i}")
        self.new.write("_redirects", "/rent/*    /index.html  200\n")
        code, data = self.run_diff("--strict", "--no-checks")
        self.assertEqual(code, 1)
        self.assertEqual(self.level(data, SITE_DIFF127 + "/rent/c1/", "page-removed"), "critical")

    def test_vercel_section_rewrite_to_home_is_a_soft_404(self):
        self.new.remove("rent/c1")
        self.new.write("vercel.json", json.dumps({"rewrites": [
            {"source": "/rent/(.*)", "destination": "/"}]}))
        _, data = self.run_diff("--no-checks")
        self.assertEqual(self.level(data, SITE_DIFF127 + "/rent/c1/", "page-removed"), "critical")

    def test_rewrite_to_another_page_is_still_covered(self):
        self.new.remove("rent/c1")
        self.new.write("_redirects", "/rent/c1  /rent/c0/  200\n")
        _, data = self.run_diff("--no-checks")
        self.assertEqual(self.level(data, SITE_DIFF127 + "/rent/c1/", "page-redirected"), "info")


class Conditions(Base):
    """#47: условное правило у обхода не срабатывает."""

    def setUp(self):
        super().setUp()
        self.new.remove("rent/c1")

    def removed_level(self):
        _, data = self.run_diff("--no-checks")
        return self.level(data, SITE_DIFF127 + "/rent/c1/")

    def test_vercel_has_another_host(self):
        self.new.write("vercel.json", json.dumps({"redirects": [
            {"source": "/rent/:slug", "has": [{"type": "host", "value": "legacy.example"}],
             "destination": "/rent/c0/", "permanent": True}]}))
        self.assertEqual(self.removed_level(), "critical")

    def test_vercel_has_the_site_host_applies(self):
        self.new.write("vercel.json", json.dumps({"redirects": [
            {"source": "/rent/c1", "has": [{"type": "host", "value": "demo.example"}],
             "destination": "/rent/c0/", "permanent": True}]}))
        self.assertEqual(self.removed_level(), "info")

    def test_netlify_language_condition(self):
        self.new.write("_redirects", "/rent/*  /rent/c0/  301  Language=de\n")
        self.assertEqual(self.removed_level(), "critical")

    def test_netlify_query_match(self):
        self.new.write("_redirects", "/rent/c1  id=:id  /rent/c0/?id=:id  301\n")
        self.assertEqual(self.removed_level(), "critical")

    def test_netlify_toml_conditions(self):
        self.new.write("netlify.toml", '[[redirects]]\nfrom = "/rent/c1"\nto = "/rent/c0/"\n'
                                       'status = 301\nconditions = {Country = ["de"]}\n')
        self.assertEqual(self.removed_level(), "critical")

    def test_host_scoped_source_of_another_host(self):
        self.new.write("_redirects", "https://legacy.example/rent/*  /rent/c0/  301!\n")
        self.assertEqual(self.removed_level(), "critical")


class TemplateFields(Base):
    """#48, #49: canonical на другой хост и смена формы адреса."""

    def test_canonical_switched_to_http_www(self):
        self.old = BuildDiff127(os.path.join(self.dir, "old2"),
                         head=lambda u: f'<link rel="canonical" href="https://demo.example{u}">')
        self.new = BuildDiff127(os.path.join(self.dir, "new2"),
                         head=lambda u: f'<link rel="canonical" href="http://www.demo.example{u}">')
        _, data = self.run_diff("--no-checks")
        changes = [c for c in data["template_changes"] if c["field"] == "canonical"]
        self.assertTrue(changes and changes[0]["template"])
        self.assertEqual(self.level(data, "/rent/*/", "template-change"), "warning")

    def test_a_new_self_canonical_is_not_a_change(self):
        self.new = BuildDiff127(os.path.join(self.dir, "new2"),
                         head=lambda u: f'<link rel="canonical" href="https://demo.example{u}">')
        _, data = self.run_diff("--no-checks")
        self.assertEqual([c for c in data["template_changes"] if c["field"] == "canonical"], [])

    def test_url_form_change_across_a_section(self):
        for i in range(CITIES):
            src = os.path.join(self.new.root, "rent", f"c{i}")
            os.rename(os.path.join(src, "index.html"),
                      os.path.join(self.new.root, "rent", f"c{i}.html"))
            os.rmdir(src)
        _, data = self.run_diff("--no-checks")
        changes = [c for c in data["template_changes"] if c["field"] == "url"]
        self.assertTrue(changes and changes[0]["template"])
        self.assertEqual(changes[0]["examples"][0]["old"], "/rent/c0/")

    def test_identical_builds_stay_quiet(self):
        code, data = self.run_diff("--strict", "--no-checks")
        self.assertEqual((code, data["summary"]), (0, {"critical": 0, "warning": 0, "info": 0}))


class Stubs(Base):
    """#50: заглушка в пустоту — как редирект в пустоту."""

    def test_stub_to_a_missing_page_is_a_warning(self):
        self.new.write("rent/c1/index.html",
                       '<!doctype html><html><head><meta http-equiv="refresh" '
                       'content="0; url=/flats/c1/"></head><body></body></html>')
        _, data = self.run_diff("--no-checks")
        self.assertEqual(self.level(data, SITE_DIFF127 + "/rent/c1/", "page-redirected"), "warning")

    def test_stub_to_a_built_page_is_info(self):
        self.new.write("rent/c1/index.html",
                       '<!doctype html><html><head><meta http-equiv="refresh" '
                       'content="0; url=/rent/c0/"></head><body></body></html>')
        _, data = self.run_diff("--no-checks")
        self.assertEqual(self.level(data, SITE_DIFF127 + "/rent/c1/", "page-redirected"), "info")


class MovedSection(Base):
    """#51: раздел под /en/ уносит старые находки с собой."""

    def test_old_findings_follow_the_redirect(self):
        proj = os.path.join(self.dir, "proj")
        moved = BuildDiff127(os.path.join(proj, "new"), prefix="/en")
        with open(os.path.join(proj, "netlify.toml"), "w", encoding="utf-8") as fh:
            fh.write('[[redirects]]\n  from = "/*"\n  to = "/en/:splat"\n  status = 301\n')
        _, data = self.run_diff(new=moved.root)
        self.assertEqual([i for i in data["items"] if i["code"] == "new-finding"], [])
        c1 = [r for r in data["removed"] if r["url"] == SITE_DIFF127 + "/rent/c1/"][0]
        self.assertEqual(c1["redirect_to"], SITE_DIFF127 + "/en/rent/c1/")
        self.assertEqual(c1["redirect"], "/en/:splat")


class RuleFormats(unittest.TestCase):
    """#52: правила, которые не читались."""

    def test_regex_constrained_param(self):
        rules = diff._vercel(json.dumps({"redirects": [
            {"source": "/rent/:slug(c[0-9]+)", "destination": "/rent/"}]}), "vercel.json")
        self.assertEqual(diff.redirect_for(rules, SITE_DIFF127 + "/rent/c3/"), "/rent/")
        self.assertEqual(diff.redirect_for(rules, SITE_DIFF127 + "/rent/x3/"), "")

    def test_netlify_parentheses_are_literal(self):
        rules = diff._netlify_lines("/a(b) /c 301\n", "_redirects")
        self.assertEqual(diff.redirect_for(rules, SITE_DIFF127 + "/a(b)"), "/c")
        self.assertEqual(diff.redirect_for(rules, SITE_DIFF127 + "/ab"), "")

    def test_vercel_routes(self):
        rules = diff._vercel(json.dumps({"routes": [
            {"handle": "filesystem"},
            {"src": "/rent/c1/?", "status": 301, "headers": {"Location": "/rent/c0/"}},
            {"src": "/rent/(?<slug>[^/]+)", "status": 308, "headers": {"Location": "/flats/$1"}}]}),
            "vercel.json")
        self.assertEqual(diff.redirect_for(rules, SITE_DIFF127 + "/rent/c1/"), "/rent/c0/")
        self.assertEqual(diff.destination(rules, SITE_DIFF127 + "/rent/c2"), SITE_DIFF127 + "/flats/c2")

    def test_netlify_toml_inline_array(self):
        rules = diff._netlify_toml(
            'redirects = [\n  { from = "/rent/c1/", to = "/rent/c0/", status = 301 },\n'
            '  { from = "/rent/c2/", to = "/rent/c0/", conditions = { Country = ["de"] } },\n'
            ']\n', "netlify.toml")
        self.assertEqual(diff.redirect_for(rules, SITE_DIFF127 + "/rent/c1/"), "/rent/c0/")
        self.assertEqual(diff.redirect_for(rules, SITE_DIFF127 + "/rent/c2/"), "")

    def test_redirects_headers_subtable_keeps_the_block(self):
        rules = diff._netlify_toml('[[redirects]]\nfrom = "/rent/c1/"\n[redirects.headers]\n'
                                   '  X-From = "a"\n\n[[redirects]]\nfrom = "/rent/c2/"\n'
                                   'to = "/rent/c0/"\n', "netlify.toml")
        # Блок без `to` (его ключи — в подтаблице) не правило; следующий — правило.
        self.assertEqual(diff.redirect_for(rules, SITE_DIFF127 + "/rent/c1/"), "")
        self.assertEqual(diff.redirect_for(rules, SITE_DIFF127 + "/rent/c2/"), "/rent/c0/")


# ============================================================================
# test_129_g16.py
#
# 1.29 (g16): `indexgap diff` — куда на самом деле ведут редиректы удалённых
# и закрытых страниц, и чьи находки уносит редирект.
# ============================================================================


SITE_G16 = "https://demo.example"


def page_g16(title, words=120, head="", section="rent"):
    body = " ".join(f"word{i} text" for i in range(words))
    links = "".join(f'<a href="/{section}/c{i}/">City {i}</a> ' for i in range(CITIES))
    return (f'<!doctype html><html lang="en"><head><title>{title}</title>'
            f'<meta name="description" content="Rent things in the city, prices and tips for '
            f'{title}">{head}</head><body><main><h1>{title}</h1><p>{body}</p>'
            f'<a href="/">Home</a> {links}</main></body></html>')


class BuildG16:
    def __init__(self, root):
        self.root = root
        self.write("index.html", page_g16("Rent home"))
        for i in range(CITIES):
            self.write(f"rent/c{i}/index.html", page_g16(f"Rent in city {i}"))

    def write(self, name, text):
        path = os.path.join(self.root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def remove(self, name):
        shutil.rmtree(os.path.join(self.root, name))


class BaseG16(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-129g16-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.old = BuildG16(os.path.join(self.dir, "old"))
        self.new = BuildG16(os.path.join(self.dir, "new"))
        self.out = os.path.join(self.dir, "d.html")

    def run_diff(self, *extra):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["diff", self.old.root, self.new.root, "--site", SITE_G16,
                             "--out", self.out, *extra])
        with open(os.path.join(self.dir, "d.json"), encoding="utf-8") as fh:
            return code, json.load(fh)

    def level(self, data, url, code=None):
        got = [i["level"] for i in data["items"]
               if i["url"] == url and (code is None or i["code"] == code)]
        return got[0] if got else None


class MergedIntoExisting(BaseG16):
    """#245, #254: удалённая страница, слитая в существующую, не прячет её новые находки."""

    def test_new_no_title_on_merge_target_is_reported(self):
        self.old.write("rent/c0/index.html", page_g16(""))
        self.new.remove("rent/c0")
        self.new.write("rent/c1/index.html", page_g16(""))
        self.new.write("_redirects", "/rent/c0/ /rent/c1/ 301\n")
        code, data = self.run_diff("--strict")
        self.assertEqual(code, 1)
        self.assertEqual(self.level(data, SITE_G16 + "/rent/c1/", "new-finding"), "critical")

    def test_section_move_still_carries_old_findings(self):
        old = [{"level": "critical", "url": SITE_G16 + "/rent/c0/", "code": "no-title",
                "message": "x"}]
        result = {"removed": [{"url": SITE_G16 + "/rent/c0/", "redirect_to": SITE_G16 + "/flat/c0/"}],
                  "added": {"urls": [SITE_G16 + "/flat/c0/"]}}

        class P:
            key = "//demo.example/flat/c0"
            url = SITE_G16 + "/flat/c0/"
        moved = diff.moved_findings(old, result, [P()])
        self.assertEqual(moved[0]["url"], SITE_G16 + "/flat/c0/")
        result["added"]["urls"] = []
        self.assertEqual(diff.moved_findings(old, result, [P()])[0]["url"], SITE_G16 + "/rent/c0/")


class DeadEndTargets(BaseG16):
    """#246, #252, #256: цель — закрытая страница, заглушка в пустоту, цепочка, петля."""

    def test_redirect_to_noindex_page_is_a_warning(self):
        self.new.remove("rent/c0")
        self.new.write("rent/c1/index.html",
                       page_g16("Rent in city 1", head='<meta name="robots" content="noindex">'))
        self.new.write("_redirects", "/rent/c0/ /rent/c1/ 301\n")
        _, data = self.run_diff("--no-checks")
        self.assertEqual(self.level(data, SITE_G16 + "/rent/c0/", "page-redirected"), "warning")

    def test_redirect_to_stub_leading_nowhere_is_a_warning(self):
        self.new.remove("rent/c0")
        self.new.write("stub/index.html", '<html><head><meta http-equiv="refresh" '
                       'content="0; url=/nowhere/"></head><body></body></html>')
        self.new.write("_redirects", "/rent/c0/ /stub/ 301\n")
        _, data = self.run_diff("--no-checks")
        self.assertEqual(self.level(data, SITE_G16 + "/rent/c0/", "page-redirected"), "warning")

    def test_resolvable_chain_is_info_and_loop_is_warning(self):
        self.new.remove("rent/c0")
        self.new.remove("rent/c1")
        self.new.write("_redirects", "/rent/c0/ /rent/c1/ 301\n/rent/c1/ /rent/c2/ 301\n")
        _, data = self.run_diff("--no-checks")
        self.assertEqual(self.level(data, SITE_G16 + "/rent/c0/", "page-redirected"), "info")
        self.new.write("_redirects", "/rent/c0/ /rent/c1/ 301\n/rent/c1/ /rent/c0/ 301\n")
        _, data = self.run_diff("--no-checks")
        self.assertEqual(self.level(data, SITE_G16 + "/rent/c0/", "page-redirected"), "warning")

    def test_redirect_to_open_page_stays_info(self):
        self.new.remove("rent/c0")
        self.new.write("_redirects", "/rent/c0/ /rent/c1/ 301\n")
        _, data = self.run_diff("--no-checks")
        self.assertEqual(self.level(data, SITE_G16 + "/rent/c0/", "page-redirected"), "info")


class HomeAndBrokenTargets(BaseG16):
    """#247, #248, #249."""

    def test_removed_section_to_home_is_critical(self):
        for i in range(CITIES):
            self.new.remove(f"rent/c{i}")
        self.new.write("_redirects", "/rent/* / 301\n")
        code, data = self.run_diff("--strict", "--no-checks")
        self.assertEqual(code, 1)
        self.assertEqual(self.level(data, SITE_G16 + "/rent/c3/", "page-redirected"), "critical")

    def test_unfillable_target_is_a_warning(self):
        for i in range(CITIES):
            self.new.remove(f"rent/c{i}")
        for rule in ("/rent/:city /flat/:slug 301\n", "/rent/* /flat/* 301\n"):
            self.new.write("_redirects", rule)
            _, data = self.run_diff("--no-checks")
            self.assertEqual(self.level(data, SITE_G16 + "/rent/c3/", "page-redirected"), "warning")

    def test_www_target_is_checked_against_the_build(self):
        self.new.remove("rent/c0")
        self.new.write("_redirects", "/rent/c0/ https://www.demo.example/gone/ 301\n")
        _, data = self.run_diff("--no-checks")
        self.assertEqual(self.level(data, SITE_G16 + "/rent/c0/", "page-redirected"), "warning")
        self.new.write("_redirects", "/rent/c0/ https://www.demo.example/rent/c1/ 301\n")
        _, data = self.run_diff("--no-checks")
        self.assertEqual(self.level(data, SITE_G16 + "/rent/c0/", "page-redirected"), "info")


class RuleFormatsG16(BaseG16):
    """#250, #251."""

    def test_vercel_routes_dest_is_a_rewrite_and_404_an_error(self):
        for i in range(CITIES):
            self.new.remove(f"rent/c{i}")
            self.new.write(f"flat/c{i}/index.html", page_g16(f"Rent in city {i}"))
        self.new.write("vercel.json", json.dumps({"routes": [
            {"src": "/rent/(.*)", "dest": "/flat/$1"}]}))
        _, data = self.run_diff("--no-checks")
        self.assertEqual(self.level(data, SITE_G16 + "/rent/c3/", "page-redirected"), "info")
        self.new.write("vercel.json", json.dumps({"routes": [
            {"src": "/rent/(.*)", "status": 404}]}))
        _, data = self.run_diff("--no-checks")
        removed = [r for r in data["removed"] if r["url"] == SITE_G16 + "/rent/c3/"][0]
        self.assertEqual(removed["answer"], "404")

    def test_cyrillic_rule_matches_percent_encoded_url(self):
        self.old.write("аренда/москва/index.html", page_g16("Rent in Moscow"))
        self.new.write("аренда/moskva/index.html", page_g16("Rent in Moscow"))
        self.new.write("_redirects", "/аренда/москва/ /аренда/moskva/ 301\n")
        _, data = self.run_diff("--no-checks")
        removed = [r for r in data["removed"] if "moskva" not in r["url"]]
        self.assertEqual([r["level"] for r in removed], ["info"])


class NosnippetLevel(BaseG16):
    """#253: новый nosnippet в diff — критичный, как в check."""

    def test_nosnippet_added_fails_strict(self):
        self.new.write("_headers", "/rent/*\n  X-Robots-Tag: nosnippet\n")
        for i in range(CITIES):
            self.new.write(f"rent/c{i}/index.html", page_g16(
                f"Rent in city {i}", head='<meta name="robots" content="nosnippet">'))
        code, data = self.run_diff("--strict")
        self.assertEqual(code, 1)
        self.assertEqual(self.level(data, SITE_G16 + "/rent/c3/", "nosnippet-added"), "critical")

    def test_without_checks_it_stays_a_warning(self):
        self.new.write("rent/c3/index.html", page_g16(
            "Rent in city 3", head='<meta name="robots" content="nosnippet">'))
        _, data = self.run_diff("--no-checks")
        self.assertEqual(self.level(data, SITE_G16 + "/rent/c3/", "nosnippet-added"), "warning")


class MovedSectionG16(BaseG16):
    """#255: раздел, уехавший редиректом, сравнивается парами."""

    def test_text_cut_on_moved_section_is_reported(self):
        for i in range(CITIES):
            self.new.remove(f"rent/c{i}")
            self.new.write(f"flats/c{i}/index.html",
                           page_g16(f"Rent in city {i}", words=10, section="flats"))
        self.new.write("_redirects", "/rent/*  /flats/:splat  301\n")
        _, data = self.run_diff("--no-checks")
        self.assertEqual(self.level(data, SITE_G16 + "/flats/c3/", "text-shrunk"), "warning")


if __name__ == "__main__":
    unittest.main()
