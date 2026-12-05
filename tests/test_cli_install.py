# -*- coding: utf-8 -*-
"""
Установка в проект: `init`, его догадки и первые десять минут.

Собрано из:
- test_install.py — Установка в проект.
- test_init_guesses.py — Догадки `init` на настоящих проектах.
- test_review_firstrun.py — Первые десять минут: находки ревью десяти агентов перед публичным запуском.
"""

import contextlib
import io
import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода

from indexgap import cli, install, core
from indexgap.core import SourceError


# ============================================================================
# test_install.py
#
# Установка в проект.
#
# Главное свойство, которое здесь проверяется: копируется только знание
# об инструменте, а всё проектное определяется из самого проекта. Ключ IndexNow
# между проектами не переносится ни при каких условиях — он привязан к домену,
# и чужой ключ гарантированно даёт 403.
# ============================================================================


class Fixture(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-init-")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def write(self, rel, text):
        path = os.path.join(self.dir, rel)
        os.makedirs(os.path.dirname(path) or self.dir, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def pages(self, folder="content", count=6, dated=False, short=False, html=False):
        ext = "html" if html else "md"
        for i in range(count):
            if html:
                body = ("<html lang=\"ru\"><head><title>Страница %d</title></head>"
                        "<body><main><p>%s</p></main></body></html>"
                        % (i, "текст страницы " * (3 if short else 60)))
            else:
                head = f"---\ntitle: Страница {i}\n"
                if dated:
                    head += "start_date: 2026-03-01\n"
                head += "---\n\n"
                body = head + "# Страница\n\n" + "текст страницы " * (3 if short else 60)
            self.write(f"{folder}/p{i}/index.{ext}", body)
        return folder


# ── что определяется из проекта ───────────────────────────────────────────────

class TestDetection(Fixture):
    def test_content_dir_is_found(self):
        self.pages("content")
        self.assertEqual(install.detect_content_dir(self.dir),
                         os.path.join(".", "content"))

    def test_unusual_content_dir_is_found_by_page_count(self):
        self.pages("veb-stranicy", count=8)
        self.assertIn("veb-stranicy", install.detect_content_dir(self.dir))

    def test_site_from_sitemap(self):
        self.write("public/sitemap.xml",
                   '<?xml version="1.0"?><urlset><url>'
                   '<loc>https://moysite.example/a/</loc></url></urlset>')
        self.assertEqual(install.detect_site(self.dir), "https://moysite.example/")

    def test_site_from_robots(self):
        self.write("public/robots.txt",
                   "User-agent: *\nSitemap: https://izrobots.example/sitemap.xml\n")
        self.assertEqual(install.detect_site(self.dir), "https://izrobots.example/")

    def test_site_from_package_json(self):
        self.write("package.json", '{"name":"x","homepage":"https://izpackage.example"}')
        self.assertEqual(install.detect_site(self.dir), "https://izpackage.example/")

    def test_site_from_cname(self):
        self.write("CNAME", "izcname.example\n")
        self.assertEqual(install.detect_site(self.dir), "https://izcname.example/")

    def test_schema_org_is_not_mistaken_for_the_site(self):
        self.write("package.json", '{"x":"https://schema.org/Thing"}')
        self.assertEqual(install.detect_site(self.dir), "")

    def test_dataset_is_found_by_the_keyword_column(self):
        self.write("prosto-tablica.csv", "a,b\n1,2\n")
        self.write("semantika.csv", "keyword,city\nремонт,Москва\n")
        self.assertIn("semantika.csv", install.detect_dataset(self.dir))

    def test_profile_events_from_dates(self):
        self.pages("content", count=6, dated=True)
        profile, why = install.detect_profile(self.dir, "content", "")
        self.assertEqual(profile, "events")
        self.assertIn("дата", why)

    def test_profile_ugc_without_dataset_and_short_pages(self):
        self.pages("content", count=8, short=True)
        profile, _ = install.detect_profile(self.dir, "content", "")
        self.assertEqual(profile, "ugc")

    def test_profile_saas_for_a_few_html_pages(self):
        # `product` устарел — init больше не предлагает его, а берёт `saas`.
        self.pages("site", count=5, html=True)
        profile, _ = install.detect_profile(self.dir, "site", "")
        self.assertEqual(profile, "saas")

    def test_profile_catalog_when_a_dataset_is_there(self):
        self.pages("content", count=8)
        profile, _ = install.detect_profile(self.dir, "content", "./keywords.csv")
        self.assertEqual(profile, "catalog")

    def test_every_guess_is_explained(self):
        self.pages("content")
        _, why = install.detect_profile(self.dir, "content", "")
        self.assertTrue(why.strip())


# ── что устанавливается ───────────────────────────────────────────────────────

class TestInstall(Fixture):
    def test_skills_land_where_the_agent_looks(self):
        self.pages()
        result = install.run(self.dir)
        for rel in result["skills"]:
            self.assertTrue(rel.startswith(os.path.join(".claude", "skills")), rel)
            self.assertTrue(os.path.isfile(os.path.join(self.dir, rel)))
        self.assertGreaterEqual(len(result["skills"]), 4)

    def test_installed_skill_keeps_its_frontmatter(self):
        self.pages()
        result = install.run(self.dir)
        text = pathlib.Path(self.dir, result["skills"][0]).read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---"))
        self.assertIn("name:", text)
        self.assertIn("description:", text)

    def test_skill_directory_name_matches_frontmatter_name(self):
        self.pages()
        result = install.run(self.dir)
        for rel in result["skills"]:
            folder = os.path.basename(os.path.dirname(rel))
            text = pathlib.Path(self.dir, rel).read_text(encoding="utf-8")
            declared = [l.split(":", 1)[1].strip()
                        for l in text.splitlines()[:8] if l.startswith("name:")]
            self.assertEqual(declared[0], folder)

    def test_config_records_what_was_detected(self):
        self.pages()
        self.write("package.json", '{"homepage":"https://p.example"}')
        self.write("keywords.csv", "keyword\nремонт\n")
        install.run(self.dir)
        config = json.loads(pathlib.Path(self.dir, "indexgap.json").read_text(encoding="utf-8"))
        self.assertEqual(config["site"], "https://p.example/")
        self.assertIn("content", config["pages"])
        self.assertIn("keywords.csv", config["dataset"])

    def test_path_key_does_not_collide_with_the_settings_section(self):
        """`content` — раздел настроек, путь пишется в `pages`. Столкновение роняло check."""
        self.pages()
        install.run(self.dir)
        config = json.loads(pathlib.Path(self.dir, "indexgap.json").read_text(encoding="utf-8"))
        self.assertIsInstance(config["content"], dict)
        self.assertIsInstance(config["pages"], str)

    def test_existing_config_is_not_clobbered(self):
        self.pages()
        self.write("indexgap.json", '{"profile": "ugc", "checks": {"thin_words": 42}}')
        result = install.run(self.dir)
        self.assertFalse(result["config_written"])
        config = json.loads(pathlib.Path(self.dir, "indexgap.json").read_text(encoding="utf-8"))
        self.assertEqual(config["checks"]["thin_words"], 42)

    def test_force_overwrites_the_config(self):
        self.pages()
        self.write("indexgap.json", '{"profile": "ugc"}')
        result = install.run(self.dir, force=True)
        self.assertTrue(result["config_written"])

    def test_gitignore_is_extended_once(self):
        self.pages()
        install.run(self.dir)
        first = pathlib.Path(self.dir, ".gitignore").read_text(encoding="utf-8")
        install.run(self.dir)
        second = pathlib.Path(self.dir, ".gitignore").read_text(encoding="utf-8")
        self.assertEqual(first, second)
        self.assertIn("indexgap-check.html", first)
        # Манифест от git не прячется: в нём история lastmod и отправок.
        self.assertNotIn(".indexgap-manifest.json", first)

    def test_agents_md_is_updated_not_duplicated(self):
        self.pages()
        self.write("AGENTS.md", "# Проект\n\nСайт на Astro.\n")
        install.run(self.dir)
        install.run(self.dir)
        text = pathlib.Path(self.dir, "AGENTS.md").read_text(encoding="utf-8")
        self.assertEqual(text.count(install.AGENTS_START), 1)
        self.assertIn("Сайт на Astro.", text)

    def test_agents_md_is_not_created_uninvited(self):
        self.pages()
        install.run(self.dir)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "AGENTS.md")))

    def test_repeated_install_refreshes_skills(self):
        self.pages()
        result = install.run(self.dir)
        target = os.path.join(self.dir, result["skills"][0])
        with open(target, "w", encoding="utf-8") as fh:
            fh.write("испорчено")
        install.run(self.dir)
        self.assertIn("name:", pathlib.Path(target).read_text(encoding="utf-8"))


# ── ключ IndexNow ─────────────────────────────────────────────────────────────

class TestKeyIsPerProject(Fixture):
    def test_install_never_writes_a_key_into_the_config(self):
        self.pages()
        install.run(self.dir)
        text = pathlib.Path(self.dir, "indexgap.json").read_text(encoding="utf-8")
        self.assertNotIn("key", json.loads(text))

    def test_generated_keys_differ_between_projects(self):
        keys = {install.new_indexnow_key() for _ in range(20)}
        self.assertEqual(len(keys), 20)

    def test_generated_key_is_accepted_by_the_protocol_check(self):
        from indexgap import publish
        for _ in range(5):
            key = install.new_indexnow_key()
            self.assertEqual(publish.check_key(key), key)

    def test_no_key_file_is_copied_into_the_project(self):
        self.pages()
        install.run(self.dir)
        stray = [f for f in os.listdir(self.dir) if f.endswith(".txt")]
        self.assertEqual(stray, [])


# ── ежедневная команда ────────────────────────────────────────────────────────

class TestProjectDefaults(Fixture):
    def _run_cli(self, argv, cwd):
        out = io.StringIO()
        old = os.getcwd()
        os.chdir(cwd)
        try:
            with mock.patch.object(sys, "stdout", out):
                code = cli.main(argv)
        finally:
            os.chdir(old)
        return code, out.getvalue()

    def test_check_without_arguments_works_after_init(self):
        self.pages()
        self.write("package.json", '{"homepage":"https://p.example"}')
        install.run(self.dir)
        code, out = self._run_cli(["check", "--no-aeo",
                                   "--out", os.path.join(self.dir, "r.html")], self.dir)
        self.assertEqual(code, 0)
        self.assertIn("Разобрано страниц", out)

    def test_explicit_argument_beats_the_config(self):
        self.pages("content")
        self.pages("drugoy")
        install.run(self.dir)
        code, out = self._run_cli(
            ["check", os.path.join(self.dir, "drugoy"), "--site", "https://x.example",
             "--no-aeo", "--out", os.path.join(self.dir, "r.html")], self.dir)
        self.assertEqual(code, 0)

    def test_missing_project_data_is_explained_not_crashed(self):
        code, out = self._run_cli(["check"], self.dir)
        self.assertEqual(code, 2)

    def test_broken_project_file_is_explained(self):
        self.pages()
        self.write("indexgap.json", "{битый json")
        code, _ = self._run_cli(["check", "--out", os.path.join(self.dir, "r.html")],
                                self.dir)
        self.assertEqual(code, 2)

    def test_path_in_the_settings_section_is_explained_not_crashed(self):
        self.pages()
        self.write("indexgap.json",
                   '{"site":"https://x.example","pages":"./content","content":"./content"}')
        code, _ = self._run_cli(["check", "--out", os.path.join(self.dir, "r.html")],
                                self.dir)
        self.assertEqual(code, 2)


# ============================================================================
# test_init_guesses.py
#
# Догадки `init` на настоящих проектах.
#
# Ревьюер прошёл первый запуск на заготовках Next.js, Astro и Hugo:
#
# * при готовой сборке `init` всё равно брал исходники Markdown — на Hugo
#   каждая страница становилась сиротой, `no-h1` стоял на 12 из 12;
# * адрес сайта брался из строки `"$schema": "https://openapi.vercel.sh/…"`
#   любого vercel.json и из `homepage` на gitlab.com;
# * демо-сайт из README с датасетом рядом получал профиль «лендинги».
# ============================================================================


def page(title, canonical=""):
    link = f'<link rel="canonical" href="{canonical}">' if canonical else ""
    return (f"<!doctype html><html lang=\"en\"><head><title>{title}</title>{link}</head>"
            f"<body><main><h1>{title}</h1><p>{'text of the page ' * 60}</p></main></body></html>")


class Guesses(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-init-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def write(self, rel, text):
        path = os.path.join(self.dir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def hugo(self, built=True):
        self.write("hugo.toml", 'title = "Docs"\n')
        for i in range(6):
            self.write(f"content/p{i}.md", f"---\ntitle: P{i}\n---\n\n" + "text " * 80)
        if built:
            self.write("public/index.html", page("Home"))
            for i in range(6):
                self.write(f"public/p{i}/index.html", page(f"P{i}"))

    def test_a_complete_build_beats_the_sources(self):
        self.hugo()
        self.assertEqual(install.detect_content_dir(self.dir), os.path.join(".", "public"))

    def test_sources_without_a_build_are_still_found(self):
        self.hugo(built=False)
        self.assertEqual(install.detect_content_dir(self.dir), os.path.join(".", "content"))

    def test_a_partial_build_does_not_beat_the_sources(self):
        self.hugo(built=False)
        self.write("public/index.html", page("Home"))
        self.assertEqual(install.detect_content_dir(self.dir), os.path.join(".", "content"))

    def test_vercel_schema_is_not_the_site(self):
        self.write("vercel.json", json.dumps({"$schema": "https://openapi.vercel.sh/vercel.json",
                                              "cleanUrls": True}))
        self.assertEqual(install.detect_site(self.dir), "")

    def test_a_git_host_homepage_is_not_the_site(self):
        self.write("package.json", json.dumps({"name": "site",
                                               "homepage": "https://gitlab.com/acme/site"}))
        self.assertEqual(install.detect_site(self.dir), "")

    def test_the_canonical_of_built_pages_names_the_site(self):
        self.write("out/index.html", page("Home", "https://fixright.example/"))
        self.write("vercel.json", json.dumps({"$schema": "https://openapi.vercel.sh/vercel.json"}))
        self.assertEqual(install.detect_site(self.dir, "./out"), "https://fixright.example/")

    def test_a_dataset_beside_built_pages_is_a_catalogue(self):
        for i in range(10):
            self.write(f"site/p{i}/index.html", page(f"City {i}"))
        self.write("data/cities.csv", "keyword,city\nplumber austin,Austin\n")
        profile, _why = install.detect_profile(self.dir, "site", "./data/cities.csv")
        self.assertEqual(profile, "catalog")


# ============================================================================
# test_review_firstrun.py
#
# Первые десять минут: находки ревью десяти агентов перед публичным запуском.
#
# Ревьюер прошёл путь новичка по README. Падений не было ни одного, но в трёх
# местах пакет заводил в тупик: на сборке Next.js `init` называл страницами
# каталог `./content`, которого нет, и записывал его в конфиг; собственные
# наряды и отчёты он на следующем прогоне принимал за страницы сайта; а главный
# совет в консоли обрезался на восьмидесятом символе — ровно перед тем, что
# нужно сделать.
# ============================================================================


SITE = "https://example.com"


def html(title, links=("/",)):
    anchors = "".join(f'<a href="{h}">ссылка</a>' for h in links)
    return (f"<html><head><title>{title} — страница сайта</title></head><body><main>"
            f"<h1>{title}</h1><p>{'слово ' * 150}</p>{anchors}</main></body></html>")


class FixtureReviewFirstrun(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-first-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def write(self, rel, text):
        path = os.path.join(self.dir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def run_cli(self, argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                code = cli.main(argv)
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue()


class TestInit(FixtureReviewFirstrun):
    def test_init_finds_a_next_build(self):
        self.write("package.json", '{"name": "shop", "homepage": "https://example.com"}')
        for name in ("index", "a", "b", "c"):
            self.write(f".next/server/app/{name}.html", html(name))
        result = install.run(self.dir)
        self.assertEqual(result["detected"]["content"],
                         os.path.join(".", ".next", "server", "app"))

    def test_a_static_export_is_found_too(self):
        self.write("package.json", "{}")
        for name in ("index", "a", "b"):
            self.write(f"out/{name}.html", html(name))
        self.assertEqual(install.run(self.dir)["detected"]["content"], os.path.join(".", "out"))

    def test_sources_win_over_their_own_build(self):
        self.write("hugo.toml", 'baseURL = "https://example.com/"')
        for name in ("a", "b", "c"):
            self.write(f"content/{name}.md", f"---\ntitle: {name}\n---\n\nтекст")
            self.write(f"public/{name}/index.html", html(name))
        self.assertEqual(install.run(self.dir)["detected"]["content"],
                         os.path.join(".", "content"))

    def test_no_pages_means_no_invented_path(self):
        self.write("package.json", "{}")
        code, out = self.run_cli(["init", self.dir])
        self.assertNotIn("./content", out)
        self.assertEqual(code, 1)
        self.assertIn("indexgap init", out)
        import json
        config = json.loads(pathlib.Path(self.dir, "indexgap.json").read_text(encoding="utf-8"))
        self.assertEqual(config["pages"], "")

    def test_init_trusts_an_existing_config(self):
        """После `brief --write` повторный `init` называл страницами каталог нарядов."""
        self.write("indexgap.json", '{"site": "https://example.com", "pages": "."}')
        self.write("index.html", html("Главная"))
        for i in range(6):
            self.write(f"indexgap-briefs/p{i}.md", f"# Наряд {i}\n\nтекст")
        detected = install.run(self.dir)["detected"]
        self.assertEqual(detected["content"], ".")
        self.assertEqual(detected["site"], "https://example.com")


class TestOwnOutput(FixtureReviewFirstrun):
    def test_briefs_and_reports_are_not_pages(self):
        self.write("index.html", html("Главная", ["/a/"]))
        self.write("a/index.html", html("А"))
        self.write("indexgap-briefs/a.md", "---\ntitle: Наряд\n---\n\n# Наряд\n\nтекст")
        self.write("reports/my.html", "<!doctype html><!-- indexgap-report --><html><head>"
                                      "<title>Отчёт</title></head><body><p>отчёт</p></body></html>")
        pages, problems = core.load_pages(self.dir, SITE)
        self.assertEqual(sorted(p.url.replace(SITE, "") for p in pages), ["/", "/a/"])
        self.assertEqual(problems, [])


class TestConsole(FixtureReviewFirstrun):
    def test_version_flag(self):
        from indexgap import __version__
        code, out = self.run_cli(["--version"])
        self.assertEqual(code, 0)
        self.assertIn(__version__, out)

    def test_the_advice_is_not_cut_and_warnings_are_named(self):
        self.write("index.html", html("Главная", ["/a/"]))
        self.write("a/index.html", html("А"))
        self.write("lost/index.html", html("Потерянная"))
        self.write("thin/index.html", "<html><head><title>Тонкая страница сайта</title></head>"
                                      '<body><main><h1>Тонкая</h1><p>мало</p><a href="/">д</a>'
                                      "</main></body></html>")
        self.write("index.html", html("Главная", ["/a/", "/thin/"]))
        _, out = self.run_cli(["check", self.dir, "--site", SITE,
                               "--out", os.path.join(self.dir, "r.html")])
        from indexgap import report
        advice = report._help("orphan")
        self.assertGreater(len(advice), 80)
        self.assertIn(" ".join(advice.split()[-3:]), " ".join(out.split()))
        self.assertIn("thin", out)


class TestDemoSite(FixtureReviewFirstrun):
    """
    Пример в `examples/demo-site` — первое, что запускает новый человек. Он
    обязан давать ровно то, что обещает README: по одной находке каждого
    вида, без шума. Тест держит пример честным при каждой правке проверок.
    """

    DEMO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "examples", "demo-site")

    def test_the_demo_shows_one_of_each(self):
        import json
        out = os.path.join(self.dir, "demo.html")
        code, _ = self.run_cli(["check", self.DEMO, "--site", "https://demo.example",
                                "--dataset", os.path.join(self.DEMO, "cities.csv"),
                                "--sitemap", os.path.join(self.DEMO, "sitemap.xml"),
                                "--robots", os.path.join(self.DEMO, "robots.txt"),
                                "--out", out])
        self.assertEqual(code, 0)
        data = json.loads(pathlib.Path(out[:-5] + ".json").read_text(encoding="utf-8"))
        found = sorted((i["code"], i["url"].replace("https://demo.example", ""))
                       for i in data["issues"] if i["level"] != "info")
        self.assertEqual(found, [
            ("ai-crawler-blocked", "robots.txt"),
            ("near-duplicate", "/rent/frankfurt/"),
            ("near-duplicate", "/rent/stuttgart/"),
            ("noindex", "/rent/cologne/"),
            ("orphan", "/rent/leipzig/"),
            ("thin", "/rent/dresden/"),
            ("unsupported-number", "/rent/hamburg/"),
        ])
        steps = [(s["count"]) for s in data["funnel"]["steps"]]
        self.assertEqual(steps, [10, 9, 7])


if __name__ == "__main__":
    unittest.main()
