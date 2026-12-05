# -*- coding: utf-8 -*-
"""
`plan`, `brief` и генераторы: намерение запроса, маршруты, sitemap и init.

Собрано из:
- test_127_generators.py — 1.27: команды, которые что-то порождают, — sitemap, init, plan.
- test_129_g21.py — 1.29 (g21): plan, brief и поверхность командной строки.
- test_query_intent.py — Намерение запроса в `plan`: какие страницы продают, а какие объясняют.
"""

import contextlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import language  # noqa: F401  — закрепляет русский язык вывода
from helpers import write

from indexgap import cli, core, generate, install, publish, repair


# ============================================================================
# test_127_generators.py
#
# 1.27: команды, которые что-то порождают, — sitemap, init, plan.
#
# * Манифест помнит, в какой каталог легли файлы: имя без каталога делало
#   «своим» любой sitemap.xml и удаляло чужие sitemap-1.xml в другом --out-dir.
# * Путь из самоссылающегося canonical кодируется, как путь из имени файла.
# * Шард режется и по размеру; слишком длинный адрес и закрытый robots.txt
#   раздел называются при сборке.
# * Истёкшая страница (expiryDate, unavailable_after) в sitemap не идёт.
# * plan: маршруты в разные стороны — разные строки; две строки с одним
#   собственным slug не выдают вторую за «файл уже есть».
# * init: путь сайта из canonical главной, колонка ключа — целым словом.
# ============================================================================


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = os.path.join(ROOT, "examples", "demo-site")
SITE = "https://demo.example"


def page_html(title, canonical="", robots="", body="Text about renting flats in a city."):
    head = f"<title>{title}</title>"
    if canonical:
        head += f'<link rel="canonical" href="{canonical}">'
    if robots:
        head += f'<meta name="robots" content="{robots}">'
    return (f"<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">{head}</head>"
            f"<body><main><h1>{title}</h1><p>{body}</p></main></body></html>")


def run(*argv):
    with mock.patch.object(sys, "stdout", io.StringIO()) as printed:
        code = cli.main(list(argv))
    return code, printed.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-127-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def path(self, *parts):
        return os.path.join(self.dir, *parts)


class OutputsPerDirectory(Base):
    """Свои файлы — это файлы в том каталоге, куда они записаны."""

    def setUp(self):
        super().setUp()
        self.site = self.path("site")
        shutil.copytree(DEMO, self.site)
        os.remove(os.path.join(self.site, "sitemap.xml"))
        self.manifest = self.path("manifest.json")

    def sitemap(self, out, *extra):
        return run("sitemap", self.site, "--site", SITE, "--out-dir", out,
                   "--manifest", self.manifest, *extra)

    def test_foreign_shards_in_another_out_dir_survive(self):
        a, b = self.path("pubA"), self.path("pubB")
        os.makedirs(b)
        for name in ("sitemap-1.xml", "sitemap-2.xml"):
            write(os.path.join(b, name), "foreign")
        saved = publish.MAX_URLS_PER_FILE
        publish.MAX_URLS_PER_FILE = 3
        self.addCleanup(setattr, publish, "MAX_URLS_PER_FILE", saved)
        self.sitemap(a)
        self.assertTrue(os.path.isfile(os.path.join(a, "sitemap-2.xml")))
        publish.MAX_URLS_PER_FILE = saved
        self.sitemap(b)
        for name in ("sitemap-1.xml", "sitemap-2.xml"):
            with open(os.path.join(b, name), encoding="utf-8") as fh:
                self.assertEqual(fh.read(), "foreign")

    def test_own_stale_shards_are_still_removed(self):
        a = self.path("pubA")
        saved = publish.MAX_URLS_PER_FILE
        publish.MAX_URLS_PER_FILE = 3
        self.addCleanup(setattr, publish, "MAX_URLS_PER_FILE", saved)
        self.sitemap(a)
        publish.MAX_URLS_PER_FILE = saved
        _, out = self.sitemap(a)
        self.assertFalse(os.path.exists(os.path.join(a, "sitemap-1.xml")))
        self.assertIn("sitemap-1.xml", out)

    def test_foreign_sitemap_stays_foreign_after_a_run_elsewhere(self):
        foreign = self.path("pub", "sitemap.xml")
        write(foreign, "<urlset>hand-made</urlset>")
        with mock.patch.object(sys, "stderr", io.StringIO()):
            self.assertNotEqual(self.sitemap(self.path("pub"))[0], 0)
            self.assertEqual(self.sitemap(self.path("other"))[0], 0)
            self.assertNotEqual(self.sitemap(self.path("pub"))[0], 0)
        with open(foreign, encoding="utf-8") as fh:
            self.assertIn("hand-made", fh.read())

    def test_rebuild_into_the_same_directory_is_allowed(self):
        out = self.path("pub")
        self.sitemap(out)
        code, _ = self.sitemap(out)
        self.assertEqual(code, 0)

    def test_manifest_records_directory_relative_to_manifest(self):
        self.sitemap(self.path("pub"))
        with open(self.manifest, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["_outputs"], {"pub": ["sitemap.xml"]})

    def test_legacy_manifest_without_outputs_still_counts_as_own(self):
        out = self.path("pub")
        write(os.path.join(out, "sitemap.xml"), "<urlset/>")
        self.assertEqual(publish.foreign_sitemap(out, {"_shards": ["sitemap.xml"]}), "")


class CanonicalPathEncoded(Base):
    def test_raw_canonical_path_is_percent_encoded(self):
        site = self.path("site")
        write(os.path.join(site, "index.html"), page_html("Home"))
        write(os.path.join(site, "rent", "köln", "index.html"),
              page_html("Köln", canonical=f"{SITE}/rent/köln/"))
        write(os.path.join(site, "rent", "new york", "index.html"),
              page_html("New York", canonical="/rent/new york/"))
        write(os.path.join(site, "rent", "munich", "index.html"),
              page_html("Munich", canonical=f"{SITE}//rent//munich/"))
        pages = core.load_pages(site, SITE)[0]
        urls = sorted(p.url for p in pages)
        self.assertIn(f"{SITE}/rent/k%C3%B6ln/", urls)
        self.assertIn(f"{SITE}/rent/new%20york/", urls)
        self.assertIn(f"{SITE}/rent/munich/", urls)
        self.assertFalse(any(" " in u or "ö" in u or "//rent" in u for u in urls))

    def test_already_encoded_canonical_is_kept(self):
        site = self.path("site")
        write(os.path.join(site, "a.html"), page_html("A", canonical=f"{SITE}/a.html"))
        write(os.path.join(site, "k%C3%B6ln.html"),
              page_html("K", canonical=f"{SITE}/k%C3%B6ln.html"))
        urls = sorted(p.url for p in core.load_pages(site, SITE)[0])
        self.assertIn(f"{SITE}/a.html", urls)


class SitemapLimits(Base):
    def pages(self, n, segment="x"):
        site = self.path("site")
        for i in range(n):
            write(os.path.join(site, segment, f"p{i}", "index.html"), page_html(f"P{i}"))
        return core.load_pages(site, SITE)[0]

    def test_shard_by_size(self):
        pages = self.pages(6)
        saved = publish.MAX_BYTES_PER_FILE
        publish.MAX_BYTES_PER_FILE = 400
        self.addCleanup(setattr, publish, "MAX_BYTES_PER_FILE", saved)
        out = self.path("out")
        result = publish.build_sitemap(pages, out, SITE, today="2026-10-01")
        self.assertGreater(result["shards"], 1)
        for name in os.listdir(out):
            if name.startswith("sitemap-"):
                self.assertLessEqual(os.path.getsize(os.path.join(out, name)), 400)
        with open(os.path.join(out, "sitemap.xml"), encoding="utf-8") as fh:
            self.assertIn("<sitemapindex", fh.read())

    def test_small_site_stays_a_single_file(self):
        result = publish.build_sitemap(self.pages(3), self.path("out"), SITE)
        self.assertEqual(result["shards"], 0)
        self.assertEqual(result["too_long"], [])

    def test_too_long_address_is_named(self):
        site = self.path("site")
        # Длина набирается кодировкой, а не диском: путь macOS ограничен 1024
        # байтами, а «ж» в <loc> — это «%D0%B6», шесть символов на букву.
        deep = os.path.join(site, *(["ж" * 120] * 3))
        write(os.path.join(deep, "index.html"), page_html("Long"))
        write(os.path.join(site, "index.html"), page_html("Home"))
        manifest = self.path("m.json")
        _, out = run("sitemap", site, "--site", SITE, "--out-dir", self.path("out"),
                     "--manifest", manifest)
        self.assertIn("длиннее 2047 символов", out)


class RobotsBlockedWarning(Base):
    def test_sitemap_names_pages_closed_in_robots(self):
        site = self.path("site")
        write(os.path.join(site, "index.html"), page_html("Home"))
        write(os.path.join(site, "private", "x", "index.html"), page_html("X"))
        write(os.path.join(site, "robots.txt"), "User-agent: *\nDisallow: /private/\n")
        _, out = run("sitemap", site, "--site", SITE, "--out-dir", self.path("out"),
                     "--manifest", self.path("m.json"))
        self.assertIn("закрыты в", out)
        self.assertIn(f"{SITE}/private/x/", out)

    def test_no_warning_when_robots_allows(self):
        site = self.path("site")
        write(os.path.join(site, "index.html"), page_html("Home"))
        write(os.path.join(site, "robots.txt"), "User-agent: *\nDisallow:\n")
        _, out = run("sitemap", site, "--site", SITE, "--out-dir", self.path("out"),
                     "--manifest", self.path("m.json"))
        self.assertNotIn("закрыты в", out)


class ExpiredPages(Base):
    def test_hugo_expiry_and_unavailable_after(self):
        site, md = self.path("site"), self.path("md")
        write(os.path.join(md, "a.md"),
              "---\ntitle: \"Page a about renting\"\nexpiryDate: 2020-01-01\n---\n\nText.\n")
        write(os.path.join(md, "b.md"),
              "---\ntitle: \"Page b about renting\"\nexpiryDate: 2999-01-01\n---\n\nText.\n")
        write(os.path.join(site, "c", "index.html"),
              page_html("C", robots="unavailable_after: 2020-01-01"))
        write(os.path.join(site, "d", "index.html"),
              page_html("D", robots="unavailable_after: 25 Jun 2999 15:00:00 PST"))
        pages = {p.url.rstrip("/").rsplit("/", 1)[-1]: p
                 for folder in (site, md) for p in core.load_pages(folder, SITE)[0]}
        self.assertFalse(publish.indexable(pages["a"]))
        self.assertTrue(publish.indexable(pages["b"]))
        self.assertFalse(publish.indexable(pages["c"]))
        self.assertTrue(publish.indexable(pages["d"]))

    def test_today_is_not_expired(self):
        site = self.path("site")
        write(os.path.join(site, "a.md"),
              "---\ntitle: \"Page a\"\nexpiryDate: 2026-10-01\n---\n\nText.\n")
        page = core.load_pages(site, SITE)[0][0]
        self.assertFalse(publish.is_expired(page, today="2026-10-01"))
        self.assertTrue(publish.is_expired(page, today="2026-10-02"))


class PlanRoutesAndSlugs(Base):
    def audit(self, text):
        path = self.path("d.csv")
        write(path, text)
        data = generate.read_dataset(path)
        return generate.audit_dataset(data["rows"], data["fields"], "keyword")

    def test_opposite_routes_are_different_rows(self):
        audit = self.audit(
            "keyword,price\n"
            "flights london to paris,$89\nflights paris to london,$95\n"
            "билеты из москвы в казань,3500\nбилеты из казани в москву,3700\n")
        self.assertEqual(len(audit["keep"]), 4)
        self.assertEqual(audit["rejected"], [])

    def test_same_route_reworded_is_still_one_intent(self):
        audit = self.audit("keyword\nflights london to paris\nlondon to paris flights\n"
                           "виза в таиланд\nтаиланд виза\n")
        self.assertEqual(len(audit["keep"]), 2)
        self.assertEqual({r["code"] for r in audit["rejected"]}, {"same-intent"})

    def test_own_slug_collision_is_a_failure_not_a_skip(self):
        text = ("keyword,slug,city\nrent in berlin,berlin,Berlin\n"
                "cheap flats berlin,berlin,Berlin\nrent in munich,munich,Munich\n")
        # С 1.29 повтор собственного slug виден уже в разборе.
        audit = self.audit(text)
        self.assertEqual([(r["code"], r["keyword"]) for r in audit["rejected"]],
                         [("slug-collision", "cheap flats berlin")])
        # Если разбор его пропустил (шаблон с другой колонкой), запись — отказ.
        path = self.path("d.csv")
        data = generate.read_dataset(path)
        audit = generate.audit_dataset(data["rows"], data["fields"], "keyword",
                                       {"own_slug_is_path": False})
        self.assertEqual([s for _i, _k, s, _r in audit["keep"]],
                         ["berlin", "berlin", "munich"])
        out = self.path("out")
        result = generate.write_tasks(audit, out, "keyword")
        self.assertEqual(len(result["written"]), 2)
        self.assertEqual(result["skipped"], [])
        self.assertEqual([f["keyword"] for f in result["failed"]], ["cheap flats berlin"])

    def test_existing_file_is_still_skipped(self):
        audit = self.audit("keyword\nrent in berlin\n")
        out = self.path("out")
        write(os.path.join(out, "rent-in-berlin", "index.md"), "mine")
        result = generate.write_tasks(audit, out, "keyword")
        self.assertEqual(len(result["skipped"]), 1)
        self.assertEqual(result["failed"], [])


class InitDetection(Base):
    def test_site_keeps_the_path_the_home_page_declares(self):
        public = self.path("public")
        write(os.path.join(public, "index.html"), page_html("Docs", canonical=f"{SITE}/docs/"))
        self.assertEqual(install._declared_site(public), f"{SITE}/docs/")

    def test_root_and_locale_canonicals_stay_at_the_origin(self):
        for declared in (f"{SITE}/", f"{SITE}/index.html", f"{SITE}/en/", f"{SITE}/pt-br/"):
            with self.subTest(declared=declared):
                public = self.path("p" + str(abs(hash(declared))))
                write(os.path.join(public, "index.html"), page_html("Home", canonical=declared))
                self.assertEqual(install._declared_site(public), f"{SITE}/")

    def test_keyword_column_is_matched_as_a_word(self):
        write(self.path("x", "invoices.csv"), "invoice,customer,payment_terms,total\n1,a,30,5\n")
        write(self.path("data", "seo", "keywords.csv"), "keyword,city\nrent in berlin,Berlin\n")
        self.assertEqual(install.detect_dataset(self.dir),
                         os.path.join(".", "data", "seo", "keywords.csv"))

    def test_keyword_word_inside_a_column_name_still_counts(self):
        write(self.path("a", "q.csv"), "search_query,volume\nrent,10\n")
        self.assertEqual(install.detect_dataset(self.dir), os.path.join(".", "a", "q.csv"))


# ============================================================================
# test_129_g21.py
#
# 1.29 (g21): plan, brief и поверхность командной строки.
#
# Однобуквенные и «c++»-ключи, -ино/-ово у названий мест, собственный slug в
# проверке совпадений, номера строк файла, кириллические имена нарядов,
# принятые через ignore почти-дубли, нейтральный совет без датасета,
# отрицательные пределы, разорванный пайп, базовая линия при выключенных
# проверках, портфель и чужие файлы, сокращённый --lang, diff без --site.
# ============================================================================


HERE = os.path.dirname(os.path.abspath(__file__))
DEMO_G21 = os.path.join(os.path.dirname(HERE), "examples", "demo-site")
SITE_G21 = "https://demo.example/"


def run_g21(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class Temp(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.cwd = os.getcwd()
        os.chdir(self.dir)
        self.addCleanup(os.chdir, self.cwd)

    def write(self, name, text):
        path = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def demo(self, name="demo"):
        target = os.path.join(self.dir, name)
        shutil.copytree(DEMO_G21, target)
        return target


class IntentTest(unittest.TestCase):
    def test_single_letters_and_symbols_are_part_of_the_intent(self):
        key = generate.intent_key
        self.assertNotEqual(key("vitamin c benefits"), key("vitamin d benefits"))
        self.assertNotEqual(key("class b license"), key("class c license"))
        self.assertNotEqual(key("c++ course"), key("c course"))
        self.assertNotEqual(key("c# course"), key("c++ course"))
        self.assertNotEqual(key("iphone x"), key("iphone"))
        # Служебные слова по-прежнему не меняют интент.
        self.assertEqual(key("виза в таиланд"), key("таиланд виза"))

    def test_place_names_in_ino_ovo_keep_their_ending(self):
        key = generate.intent_key
        self.assertNotEqual(key("аренда квартир пушкино"), key("аренда квартир пушкин"))
        self.assertNotEqual(key("иваново квартиры"), key("иванов квартиры"))
        # Словоформы по-прежнему сводятся.
        self.assertEqual(key("квартиры москва"), key("квартира москва"))


class PlanTest(Temp):
    def test_own_slugs_decide_the_collision(self):
        path = self.write("s.csv", "keyword,slug,price\nc++ course,cpp-course,10\n"
                                   "c# course,csharp-course,12\nc course,c-course,9\n")
        data = generate.read_dataset(path)
        audit = generate.audit_dataset(data["rows"], data["fields"], "keyword")
        self.assertEqual(len(audit["keep"]), 3, audit["rejected"])

        path = self.write("d.csv", "keyword,slug,price\nrent in berlin,berlin,1\n"
                                   "berlin apartments for rent,berlin,2\n"
                                   "rent munich,Munich,3\nmunich flats,munich,4\n")
        data = generate.read_dataset(path)
        audit = generate.audit_dataset(data["rows"], data["fields"], "keyword")
        self.assertEqual(sorted(r["code"] for r in audit["rejected"]),
                         ["slug-collision", "slug-collision"])
        # Шаблон с другой колонкой разводит одинаковые slug по каталогам.
        audit = generate.audit_dataset(data["rows"], data["fields"], "keyword",
                                       {"own_slug_is_path": False})
        self.assertEqual(len(audit["keep"]), 4)

    def test_write_failures_give_a_nonzero_code(self):
        path = self.write("d.csv", "keyword,slug,city\nrent a,same,x\nrent b,same,x\n")
        code, out, _ = run_g21("plan", path, "--pattern", "{city}/{slug}.md",
                           "--write", "--out-dir", os.path.join(self.dir, "out"))
        self.assertEqual(code, 1, out)

    def test_row_numbers_are_file_lines(self):
        path = self.write("s.csv", 'keyword,price\nberlin rent,10\n,,\n\n"munich\nrent",12\n'
                                   "hamburg rent,1\nhamburg rent,2\n,5\n")
        data = generate.read_dataset(path)
        audit = generate.audit_dataset(data["rows"], data["fields"], "keyword",
                                       lines=data["lines"])
        rows = {r["code"]: r["row"] for r in audit["rejected"]}
        self.assertEqual(rows, {"exact-duplicate": 8, "empty-keyword": 9})

    def test_min_filled_is_a_share(self):
        path = self.write("s.csv", "keyword,price\nberlin rent,10\n")
        code, _, err = run_g21("plan", path, "--min-filled", "5")
        self.assertEqual(code, 2)
        self.assertIn("--min-filled", err)


class BriefNamesTest(unittest.TestCase):
    def test_cyrillic_url_gives_a_readable_short_name(self):
        url = ("https://demo.example/%D0%B0%D1%80%D0%B5%D0%BD%D0%B4%D0%B0-"
               "%D0%BC%D0%BE%D1%81%D0%BA%D0%B2%D0%B0/")
        self.assertEqual(repair._slug(url), "аренда-москва")
        long_url = "https://demo.example/" + "квартира-" * 40 + "/"
        name = repair._slug(long_url)
        self.assertLessEqual(len(name.encode("utf-8")), 200)
        self.assertNotEqual(name, repair._slug(long_url.replace("квартира", "комната")))


class BriefTest(Temp):
    def test_accepted_near_duplicates_get_no_group_brief(self):
        root = self.demo()
        self.write("demo/indexgap.json", json.dumps({
            "site": "https://demo.example",
            "ignore": {"near-duplicate": ["/rent/frankfurt/", "/rent/stuttgart/"]}}))
        out = os.path.join(self.dir, "b")
        code, text, _ = run_g21("brief", root, "--config", os.path.join(root, "indexgap.json"),
                            "--dataset", os.path.join(root, "cities.csv"),
                            "--write", "--out-dir", out)
        self.assertEqual(code, 0, text)
        self.assertFalse(os.path.isdir(os.path.join(out, "_duplicates")))

    def test_without_dataset_the_group_advice_is_neutral(self):
        root = self.demo()
        out = os.path.join(self.dir, "b")
        code, text, _ = run_g21("brief", root, "--site", SITE_G21, "--write", "--out-dir", out)
        self.assertEqual(code, 0, text)
        folder = os.path.join(out, "_duplicates")
        body = "".join(open(os.path.join(folder, n), encoding="utf-8").read()
                       for n in os.listdir(folder))
        self.assertIn("сначала реши, один ли это интент", body)

    def test_negative_limit_is_refused(self):
        root = self.demo()
        code, _, err = run_g21("brief", root, "--site", SITE_G21, "--limit", "-3")
        self.assertEqual(code, 2)
        self.assertIn("--limit", err)


class CliTest(Temp):
    def test_broken_pipe_keeps_the_strict_code_and_the_report(self):
        root = self.demo()
        env = dict(os.environ, PYTHONPATH=os.path.dirname(HERE))
        script = ("import sys\nfrom indexgap import cli\n"
                  "sys.exit(cli.main(sys.argv[1:]))\n")
        proc = subprocess.Popen(
            [sys.executable, "-c", script, "check", root, "--strict", "--out", "bp.html"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=self.dir, env=env)
        proc.stdout.readline()
        proc.stdout.close()
        self.assertEqual(proc.wait(timeout=120), 1)
        self.assertTrue(os.path.isfile(os.path.join(self.dir, "bp.html")))
        self.assertTrue(os.path.isfile(os.path.join(self.dir, "bp.json")))

    def test_switched_off_checks_are_not_gone(self):
        root = self.demo()
        dataset = os.path.join(root, "cities.csv")
        run_g21("check", root, "--dataset", dataset, "--out", "base.html")
        code, out, _ = run_g21("check", root, "--dataset", dataset, "--baseline", "base.json",
                           "--no-aeo", "--out", "x.html")
        with open("x.json", encoding="utf-8") as fh:
            diff = json.load(fh)["baseline"]
        self.assertEqual(diff["fixed"], [])
        self.assertTrue(diff["unchecked"])
        self.assertEqual(diff["checks_off"], ["aeo"])

    def test_portfolio_does_not_overwrite_foreign_files(self):
        self.demo()
        self.write("reps/demo.html", "<html>notes</html>")
        self.write("p.json", json.dumps({"projects": [
            {"name": "demo", "root": "demo", "site": SITE_G21}]}))
        code, _, err = run_g21("portfolio", "p.json", "--reports", "reps", "--out", "pf.html")
        self.assertEqual(code, 2)
        with open("reps/demo.html", encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "<html>notes</html>")

    def test_abbreviated_lang_is_honoured(self):
        code, out, _ = run_g21("profiles", "--la", "en")
        try:
            self.assertEqual(code, 0)
            self.assertNotRegex(out.splitlines()[0], "[а-яА-Я]")
        finally:
            cli.preset_language(["--lang", "ru"])

    def test_cite_needs_at_least_one_run_and_question(self):
        code, _, err = run_g21("cite", "--domain", "demo.example", "--prompt", "q", "--runs", "0")
        self.assertEqual(code, 2)
        self.assertIn("--runs", err)
        code, _, err = run_g21("cite", "--domain", "demo.example", "--prompt", "q", "--limit", "0")
        self.assertEqual(code, 2)

    def test_doctor_history_file_is_refused_before_work(self):
        root = self.demo()
        self.write("h.json", "{}")
        code, _, err = run_g21("doctor", root, "--site", SITE_G21, "--history", "h.json",
                           "--out", "dz.html")
        self.assertEqual(code, 2)
        self.assertFalse(os.path.exists("dz.html"))

    def test_notify_write_key_error_goes_to_stderr(self):
        root = self.demo()
        code, out, err = run_g21("indexnow", "push", root, "--source", "manifest", "--site", SITE_G21, "--key", "abcdefgh1234",
                             "--offline", "--write-key")
        self.assertEqual(code, 1)
        self.assertIn("--write-key", err)
        self.assertNotIn("--write-key", out)

    def test_empty_out_is_refused_up_front(self):
        root = self.demo()
        code, out, err = run_g21("check", root, "--site", SITE_G21, "--out", "")
        self.assertEqual(code, 2)
        self.assertIn("--out", err)
        self.assertNotIn("Разобрано страниц", out)

    def test_diff_detects_the_site_and_localises_levels(self):
        old = self.demo("old")
        new = self.demo("new")
        shutil.rmtree(os.path.join(new, "rent", "hamburg"))
        code, out, err = run_g21("diff", old, new, "--out", "d.html")
        self.assertEqual(code, 0, err)
        self.assertIn("критично page-removed", out)


# ============================================================================
# test_query_intent.py
#
# Намерение запроса в `plan`: какие страницы продают, а какие объясняют.
#
# Из списка в 232 приёма — «найди запросы с намерением купить и начни с них».
# `plan` и так разбирает ключи до генерации; теперь он ещё и помечает, какие из
# них коммерческие, чтобы первыми генерировать страницы, которые приводят
# клиентов. Правила простые и названы прямо: это подсказка, а не вердикт.
# ============================================================================


class Intent(unittest.TestCase):
    def test_labels(self):
        cases = {
            "buy plumbing tools": "transactional",
            "plumber price austin": "transactional",
            "emergency plumber near me": "transactional",
            "купить визу в таиланд": "transactional",
            "аренда экскаватора цена": "transactional",
            "best plumbers in austin": "commercial",
            "pex vs copper pipes": "commercial",
            "лучшие сантехники москвы": "commercial",
            "отзывы о сервисе виз": "commercial",
            "how to fix a leaking tap": "informational",
            "что такое виза по прибытии": "informational",
            "plumbing austin": "",
        }
        for keyword, expected in cases.items():
            with self.subTest(keyword=keyword):
                self.assertEqual(generate.query_intent(keyword), expected)

    def test_words_inside_other_words_do_not_count(self):
        self.assertEqual(generate.query_intent("bestiary of austin"), "")
        self.assertEqual(generate.query_intent("toprak analysis"), "")

    def test_russian_word_forms(self):
        """Ключ в косвенном падеже — тот же ключ: «аренду», «цену», «лучших»."""
        cases = {
            "аренду экскаватора": "transactional",
            "узнать цену на окна": "transactional",
            "низких цен на визы": "transactional",
            "стоимости доставки": "transactional",
            "сколько стоят окна пвх": "transactional",
            "сколько будет стоить виза": "transactional",
            "дешёвые билеты в сочи": "transactional",
            "дешевые билеты в сочи": "transactional",
            "недорогие отели сочи": "transactional",
            "скидку на визу": "transactional",
            "торт на заказ": "transactional",
            "квартиры посуточно": "transactional",
            "лучших сантехников москвы": "commercial",
            "отзывов о сервисе виз": "commercial",
            "что лучше": "commercial",
            "аналоги фотошопа": "commercial",
        }
        for keyword, expected in cases.items():
            with self.subTest(keyword=keyword):
                self.assertEqual(generate.query_intent(keyword), expected)

    def test_russian_stems_do_not_overmatch(self):
        for keyword in ("сцена театра", "центр города", "ценные бумаги", "ценность бренда",
                        "стоянка у вокзала", "заказник в карелии", "заказчик проекта",
                        "аналоговый синтезатор", "отзывчивый персонал", "топ-менеджер вакансии",
                        "лучи солнца", "любой ценой"):
            with self.subTest(keyword=keyword):
                self.assertEqual(generate.query_intent(keyword), "")

    def test_wrong_labels_from_ambiguous_words(self):
        cases = {
            # «или» само по себе не сравнение.
            "чай или кофе": "",
            # «снять» — аренда только рядом с жильём; вопрос «как» сильнее слабого глагола.
            "как снять порчу": "informational",
            "снять порчу": "",
            "снять домашнее видео": "",
            "снять квартиру в сочи": "transactional",
            "как снять квартиру": "informational",
            "как оформить визу": "informational",
            # Английские слова, которые бывают не про покупку.
            "best book on python": "commercial",
            "book a hotel in paris": "transactional",
            "how to book a flight": "informational",
            "order of operations": "",
            "order pizza online": "transactional",
            "einstein quote": "",
            "get a quote for roofing": "transactional",
            "big deal": "",
            "deals on laptops": "transactional",
            "price of gold": "commercial",
            "plumber price austin": "transactional",
            "tank top": "",
            "top up phone balance": "",
            "top 10 plumbers austin": "commercial",
            "top-rated plumbers": "commercial",
            "vs code": "",
            "vs code extensions": "",
            "vs code vs sublime": "commercial",
        }
        for keyword, expected in cases.items():
            with self.subTest(keyword=keyword):
                self.assertEqual(generate.query_intent(keyword), expected)

    def test_plan_counts_and_writes_them(self):
        root = tempfile.mkdtemp(prefix="indexgap-intent-")
        self.addCleanup(shutil.rmtree, root, True)
        path = os.path.join(root, "k.csv")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("keyword,city\nbuy pipes austin,Austin\nbest plumbers dallas,Dallas\n"
                     "how to fix a tap boston,Boston\nplumbing denver,Denver\n")
        out = os.path.join(root, "plan.json")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(["plan", path, "--json-out", out]), 0)
        self.assertIn("покупка 1", buf.getvalue())
        data = json.loads(pathlib.Path(out).read_text(encoding="utf-8"))
        self.assertEqual({k["keyword"]: k["intent"] for k in data["keep"]},
                         {"buy pipes austin": "transactional", "best plumbers dallas": "commercial",
                          "how to fix a tap boston": "informational", "plumbing denver": ""})


if __name__ == "__main__":
    unittest.main()
