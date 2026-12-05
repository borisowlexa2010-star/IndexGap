# -*- coding: utf-8 -*-
"""
Настройки проекта: indexgap.json, профили, `ignore`, свежесть.

Собрано из:
- test_127_config.py — 1.27: настройки проекта действуют целиком или названы.
- test_129_g20.py — 1.29 (g20): indexgap.json и профили, команда init.
- test_ignore.py — `ignore` в indexgap.json: находки, принятые намеренно.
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

import language  # noqa: F401  — закрепляет русский язык вывода
from helpers import write

from indexgap import checks, cli, freshness, i18n, portfolio, profiles, settings, install
from indexgap.core import SourceError


# ============================================================================
# test_127_config.py
#
# 1.27: настройки проекта действуют целиком или названы.
#
# * indexgap.json, записанный `init` для сборки Next.js (`.next/server/app`),
#   применялся наполовину: адрес и профиль — да, пороги и ignore — нет.
# * Два конфига (в текущем каталоге и рядом со страницами) смешивались.
# * Пороги разделов `content`, `aeo`, `freshness` не проверялись: доля 70
#   вместо 0.7 молча выключала находки, число строкой роняло прогон.
# * `"vague_anchors": null` ронял прогон; свой near_duplicate под профилем
#   падал на `similar`, которого никто не писал; правило ignore адресом целиком
#   ни с чем не совпадало; опечатка в имени поля молчала.
# * `--lang xx` при INDEXGAP_LANG=ru давал английскую ошибку.
# ============================================================================


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = os.path.join(ROOT, "examples", "demo-site")
SITE = "https://demo.example"


def write_json(path, data):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh)


def run(argv, cwd=None):
    """cli.main в каталоге `cwd`; возвращает код, JSON отчёта и вывод."""
    out = None
    for i, item in enumerate(argv):
        if item == "--out":
            out = argv[i + 1]
    old = os.getcwd()
    try:
        if cwd:
            os.chdir(cwd)
        with mock.patch.object(sys, "stdout", io.StringIO()) as printed, \
                mock.patch.object(sys, "stderr", io.StringIO()) as errors:
            code = cli.main(argv)
    finally:
        os.chdir(old)
    data = None
    if out and code != 2 and os.path.isfile(out.replace(".html", ".json")):
        with open(out.replace(".html", ".json"), encoding="utf-8") as fh:
            data = json.load(fh)
    return code, data, printed.getvalue() + errors.getvalue()


def kinds(data, code):
    return sum(1 for i in data["issues"] if i["code"] == code) if data else 0


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="indexgap-127-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def site(self, *parts):
        path = os.path.join(self.tmp, *parts)
        shutil.copytree(DEMO, path)
        return path


class DeepConfig(Base):
    """Конфиг тремя уровнями выше страниц — как его пишет `init` для Next.js."""

    def setUp(self):
        super().setUp()
        self.project = os.path.join(self.tmp, "project")
        self.pages = self.site("project", ".next", "server", "app")
        shutil.move(os.path.join(self.pages, "cities.csv"),
                    os.path.join(self.project, "cities.csv"))
        write_json(os.path.join(self.project, "indexgap.json"), {
            "site": SITE, "pages": "./.next/server/app", "dataset": "./cities.csv",
            "checks": {"thin_words": 2000}, "ignore": {"near-duplicate": True}})

    def test_plain_check_applies_the_whole_file(self):
        out = os.path.join(self.tmp, "o1", "r.html")
        code, plain, text = run(["check", "--out", out], cwd=self.project)
        self.assertNotEqual(code, 2, text)
        out = os.path.join(self.tmp, "o2", "r.html")
        _, explicit, _ = run(["check", "--config", "indexgap.json", "--out", out],
                             cwd=self.project)
        self.assertEqual(kinds(plain, "thin"), kinds(explicit, "thin"))
        self.assertGreater(kinds(plain, "thin"), 1)
        self.assertEqual(kinds(plain, "near-duplicate"), 0)
        self.assertTrue(plain["accepted"])
        self.assertIn("indexgap.json", text)

    def test_find_config_reaches_a_config_that_owns_the_pages(self):
        self.assertEqual(settings.find_config(self.pages),
                         os.path.join(self.project, "indexgap.json"))

    def test_a_foreign_config_far_above_is_not_taken(self):
        write_json(os.path.join(self.project, "indexgap.json"),
                   {"site": SITE, "pages": "./content"})
        self.assertEqual(settings.find_config(self.pages), "")

    def test_portfolio_finds_the_dataset_of_such_a_project(self):
        result = portfolio.run_one({"name": "nx", "root": self.pages, "site": SITE},
                                   quiet=True)
        self.assertEqual(result["error"], "")
        self.assertGreater(result.get("matched_rows", 0), 0)
        self.assertGreater(result["accepted"], 0)


class OneConfigOnly(Base):
    """Конфиг текущего каталога и конфиг рядом со страницами не смешиваются."""

    def test_settings_come_from_the_same_file_as_the_profile(self):
        proj = os.path.join(self.tmp, "projA")
        os.makedirs(proj)
        write_json(os.path.join(proj, "indexgap.json"),
                   {"profile": "ugc", "site": "https://other.example"})
        other = self.site("siteB")
        write_json(os.path.join(other, "indexgap.json"),
                   {"profile": "catalog", "ignore": {"near-duplicate": True}})
        out = os.path.join(self.tmp, "o", "r.html")
        code, data, text = run(["check", other, "--site", SITE, "--out", out], cwd=proj)
        self.assertNotEqual(code, 2, text)
        self.assertIn("(ugc)", text)
        # ignore из siteB не подмешан к профилю из projA.
        self.assertEqual(data["accepted"], [])


class SectionValidation(Base):
    """content, aeo и freshness проверяются так же, как checks."""

    def check_with(self, config):
        folder = self.site("s")
        write_json(os.path.join(folder, "indexgap.json"), config)
        out = os.path.join(self.tmp, "o", "r.html")
        return run(["check", folder, "--site", SITE, "--dataset",
                    os.path.join(folder, "cities.csv"), "--out", out])

    def test_share_on_the_wrong_scale_is_an_error(self):
        code, _, text = self.check_with({"content": {"template_share": 70}})
        self.assertEqual(code, 2)
        self.assertIn("content.template_share", text)

    def test_a_number_as_a_string_is_a_worded_error(self):
        for config in ({"aeo": {"answer_min": "40"}},
                       {"content": {"template_share": "0.7"}},
                       {"profile": "events", "freshness": {"grace_days": "1"}}):
            shutil.rmtree(os.path.join(self.tmp, "s"), True)
            code, _, text = self.check_with(config)
            self.assertEqual(code, 2, config)
            self.assertIn("должна быть числом", text)
            self.assertNotIn("Traceback", text)

    def test_unknown_keys_get_a_note(self):
        code, data, _ = self.check_with({"content": {"template_shar": 0.5},
                                         "aeo": {"answer_mn": 10},
                                         "chekcs": {"thin_words": 10}})
        self.assertNotEqual(code, 2)
        notes = " ".join(data["notes"])
        self.assertIn("content.template_shar", notes)
        self.assertIn("template_share", notes)
        self.assertIn("aeo.answer_mn", notes)
        self.assertIn("«chekcs»", notes)
        self.assertIn("«checks»", notes)

    def test_known_keys_get_no_note(self):
        self.assertEqual(settings.check_section("content", {"template_share": 0.6}), [])
        self.assertEqual(settings.unknown_keys(
            {"_user_keys": ["profile", "site", "pages", "checks", "_comment"]}), [])

    def test_null_vague_anchors_means_the_default(self):
        code, _, text = self.check_with({"vague_anchors": None})
        self.assertNotEqual(code, 2, text)
        self.assertNotIn("Traceback", text)
        folder = os.path.join(self.tmp, "s")
        self.assertEqual(settings.load_config(folder)["vague_anchors"],
                         settings.PROJECT_DEFAULTS["vague_anchors"])


class Freshness(Base):
    def test_check_reads_freshness_from_the_config(self):
        folder = self.site("s")
        write_json(os.path.join(folder, "indexgap.json"),
                   {"profile": "events", "freshness": {"grace_days": 1}})
        seen = []
        real = freshness.check

        def spy(pages, cfg=None, today=None):
            seen.append(cfg)
            return real(pages, cfg, today)

        out = os.path.join(self.tmp, "o", "r.html")
        with mock.patch.object(freshness, "check", spy):
            run(["check", folder, "--site", SITE, "--out", out])
        self.assertEqual(seen, [{"grace_days": 1}])

    def test_a_bad_portfolio_value_fails_one_project_only(self):
        folder = self.site("s")
        result = portfolio.run_one({"name": "ev", "root": folder, "site": SITE,
                                    "profile": "events",
                                    "freshness": {"grace_days": "1"}}, quiet=True)
        self.assertIn("grace_days", result["error"])


class ProfileSimilar(unittest.TestCase):
    def test_own_near_duplicate_lowers_the_profile_similar(self):
        for name, nd in (("ugc", 0.75), ("product", 0.6)):
            project = profiles.apply({"checks": {"near_duplicate": nd}}, name)
            checks.validate_config(project["checks"])
            self.assertLessEqual(project["checks"]["similar"], nd)
            self.assertEqual(project["checks"]["near_duplicate"], nd)

    def test_explicit_similar_is_still_checked(self):
        project = profiles.apply({"checks": {"near_duplicate": 0.6, "similar": 0.7}}, "ugc")
        with self.assertRaises(SourceError):
            checks.validate_config(project["checks"])

    def test_profile_alone_is_unchanged(self):
        project = profiles.apply({}, "ugc")
        self.assertEqual(project["checks"]["similar"],
                         profiles.PROFILES["ugc"]["checks"]["similar"])


class IgnorePatterns(unittest.TestCase):
    ISSUES = [("critical", SITE + "/rent/cologne/", "noindex", "x"),
              ("critical", SITE + "/rent/leipzig/", "orphan", "x"),
              ("critical", SITE + "/rent/bonn/", "orphan", "x")]

    def test_full_address_and_missing_slash_match(self):
        kept, accepted = checks.apply_ignore(
            list(self.ISSUES), {"noindex": [SITE + "/rent/cologne/"],
                                "orphan": ["rent/leipzig/"]}, SITE)
        self.assertEqual([i[1] for i in accepted],
                         [SITE + "/rent/cologne/", SITE + "/rent/leipzig/"])
        self.assertEqual([i[1] for i in kept], [SITE + "/rent/bonn/"])

    def test_wildcards_keep_working(self):
        kept, accepted = checks.apply_ignore(list(self.ISSUES), {"orphan": ["*/bonn/"]}, SITE)
        self.assertEqual([i[1] for i in accepted], [SITE + "/rent/bonn/"])


class LangPreset(unittest.TestCase):
    def tearDown(self):
        os.environ["INDEXGAP_LANG"] = "ru"
        i18n.set_lang("ru")

    def test_unknown_lang_keeps_the_environment_language(self):
        os.environ["INDEXGAP_LANG"] = "ru"
        self.assertEqual(cli.preset_language(["check", "--lang", "xx"]), "ru")
        self.assertEqual(cli.preset_language(["check", "--lang=xx"]), "ru")
        self.assertEqual(cli.preset_language(["check", "--lang", "en"]), "en")


# ============================================================================
# test_129_g20.py
#
# 1.29 (g20): indexgap.json и профили, команда init.
#
# * Глубокий конфиг и конфиг страниц сильнее конфига над рабочим каталогом;
#   `home` из конфига действует; путь к конфигу печатается целиком.
# * ignore: шаблон `/` не снимает находки о сайте целиком, `robots.txt`
#   снимается своим адресом; принятое уходит из сирот, пар и совета о группах.
# * freshness: бесконечность и миллиард дней — ошибка со словами; раздел под
#   чужим профилем назван.
# * init: корень с главной — сам сайт; docs/ не перевешивает сборку; выгрузка
#   Search Console — не датасет; .indexgap.json виден; флаги вписываются в
#   существующий конфиг и проверяются; профиль читается из конфига; адрес
#   сайта ищется дальше после пустого ответа; команда в кавычках; старый блок
#   .gitignore чинится.
# ============================================================================


def write_json_g20(path, data):
    write(path, json.dumps(data))


def run_g20(argv, cwd=None):
    out = None
    for i, item in enumerate(argv):
        if item == "--out":
            out = argv[i + 1]
    old = os.getcwd()
    try:
        if cwd:
            os.chdir(cwd)
        with mock.patch.object(sys, "stdout", io.StringIO()) as printed, \
                mock.patch.object(sys, "stderr", io.StringIO()) as errors:
            code = cli.main(argv)
        data = None
        if out and code != 2:
            path = out.replace(".html", ".json")
            if os.path.isfile(path):
                with open(path, encoding="utf-8") as fh:
                    data = json.load(fh)
    finally:
        os.chdir(old)
    return code, data, printed.getvalue() + errors.getvalue()


HOME = ('<!doctype html><html lang="en"><head><title>Home</title>'
        '<link rel="canonical" href="https://shop.example/"></head>'
        '<body><h1>Home</h1><p>Welcome.</p></body></html>')


class BaseG20(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="indexgap-129g20-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def demo(self, *parts):
        path = os.path.join(self.tmp, *parts)
        shutil.copytree(DEMO, path)
        return path


class ProjectConfig(BaseG20):
    def test_deep_config_gives_site_and_dataset(self):
        project = os.path.join(self.tmp, "deep", "project")
        self.demo("deep", "project", "build", "app")
        shutil.copy(os.path.join(DEMO, "cities.csv"), os.path.join(project, "cities.csv"))
        write_json_g20(os.path.join(project, "indexgap.json"),
                   {"site": SITE, "pages": "./build/app", "dataset": "./cities.csv"})
        os.makedirs(os.path.join(self.tmp, "o"))
        code, data, out = run_g20(["check", os.path.join("deep", "project", "build", "app"),
                               "--out", os.path.join("o", "r.html")], cwd=self.tmp)
        self.assertNotEqual(code, 2, out)
        self.assertIn("Сверено с датасетом", out)
        self.assertIn(os.path.join("deep", "project", "indexgap.json"), out)
        self.assertTrue(any(i["code"] == "unsupported-number" for i in data["issues"]))

    def test_pages_config_beats_parent_of_cwd(self):
        site = self.demo("ws", "site")
        write_json_g20(os.path.join(site, "indexgap.json"),
                   {"profile": "catalog", "dataset": "cities.csv", "site": SITE})
        write_json_g20(os.path.join(self.tmp, "ws", "tools", "indexgap.json"),
                   {"profile": "ugc", "site": "https://shop.example"})
        scripts = os.path.join(self.tmp, "ws", "tools", "scripts")
        os.makedirs(scripts)
        code, data, out = run_g20(["check", os.path.join("..", "..", "site"),
                               "--out", os.path.join(self.tmp, "r.html")], cwd=scripts)
        self.assertIn("(catalog)", out)
        self.assertEqual(data["site"], SITE + "/")

    def test_home_from_config(self):
        site = self.demo("hm")
        os.makedirs(os.path.join(site, "en"))
        shutil.move(os.path.join(site, "index.html"), os.path.join(site, "en", "index.html"))
        write_json_g20(os.path.join(site, "indexgap.json"),
                   {"site": SITE, "home": SITE + "/en/"})
        code, data, out = run_g20(["check", "hm", "--out", os.path.join(self.tmp, "r.html")],
                              cwd=self.tmp)
        self.assertNotIn("главной нет среди разобранных", out)
        self.assertNotIn(SITE + "/en/", data["orphans"])


class Ignore(unittest.TestCase):
    def test_home_rule_keeps_site_level_findings(self):
        issues = [("critical", "", "hreflang-no-return", "x"),
                  ("warning", SITE + "/", "no-viewport", "y")]
        kept, accepted = checks.apply_ignore(issues, {"*": ["/"]}, SITE)
        self.assertEqual([i[2] for i in kept], ["hreflang-no-return"])
        self.assertEqual([i[2] for i in accepted], ["no-viewport"])
        kept, accepted = checks.apply_ignore(issues, {"hreflang-no-return": True}, SITE)
        self.assertEqual(len(accepted), 1)

    def test_robots_finding_by_its_address(self):
        issue = ("critical", "robots.txt", "ai-crawler-blocked", "x")
        for rule in ("robots.txt", "/robots.txt", SITE + "/robots.txt"):
            kept, accepted = checks.apply_ignore([issue], {"ai-crawler-blocked": [rule]}, SITE)
            self.assertEqual(accepted, [issue], rule)

    def test_accepted_leave_orphans_pairs_and_group_note(self):
        tmp = tempfile.mkdtemp(prefix="indexgap-129g20-")
        self.addCleanup(shutil.rmtree, tmp, True)
        site = os.path.join(tmp, "s")
        shutil.copytree(DEMO, site)
        write_json_g20(os.path.join(site, "indexgap.json"),
                   {"ignore": {"near-duplicate": True, "orphan": True}})
        code, data, out = run_g20(["check", site, "--site", SITE, "--dataset",
                               os.path.join(site, "cities.csv"),
                               "--out", os.path.join(tmp, "r.html")])
        self.assertTrue(any(i["code"] == "orphan" for i in data["accepted"]))
        self.assertEqual(data["orphans"], [])
        accepted = {i["url"] for i in data["accepted"] if i["code"] == "near-duplicate"}
        for pair in data["duplicates"]:
            self.assertFalse({pair["a"], pair["b"]} <= accepted)
        self.assertNotIn("Чинится по группам", out)


class FreshnessG20(unittest.TestCase):
    def test_huge_grace_days_is_worded_error(self):
        for value in (1000000000, 1e20, float("inf"), float("nan")):
            with self.assertRaises(SourceError):
                settings.check_section("freshness", {"grace_days": value})
        self.assertEqual(settings.check_section("freshness", {"grace_days": 3}), [])

    def test_freshness_under_other_profile_is_named(self):
        config = dict(settings.PROJECT_DEFAULTS)
        config.update({"freshness": {"grace_days": 3}, "_user_keys": ["freshness"]})
        notes = profiles.apply(config, "catalog")["_config_notes"]
        self.assertTrue(any("freshness" in n for n in notes))
        notes = profiles.apply(config, "events")["_config_notes"]
        self.assertFalse(any("freshness" in n for n in notes))


class InitDetect(BaseG20):
    def test_root_with_home_is_the_site(self):
        site = self.demo("site")
        self.assertEqual(install.detect_content_dir(site), ".")
        root = os.path.join(self.tmp, "blogsite")
        write(os.path.join(root, "index.html"), HOME)
        for name in ("a", "b"):
            write(os.path.join(root, "blog", name, "index.html"),
                  HOME.replace("Home", name))
        self.assertEqual(install.detect_content_dir(root), ".")
        self.assertEqual(install.detect_site(root, "."), "https://shop.example/")

    def test_template_home_does_not_win(self):
        root = os.path.join(self.tmp, "jk")
        write(os.path.join(root, "index.html"), "---\nlayout: home\n---\n<p>x</p>\n")
        for name in ("a", "b", "c"):
            write(os.path.join(root, "content", name + ".md"), "# " + name + "\n")
        self.assertEqual(install.detect_content_dir(root), os.path.join(".", "content"))

    def test_docs_notes_do_not_beat_build(self):
        root = os.path.join(self.tmp, "app")
        write(os.path.join(root, "out", "index.html"), HOME)
        for n in range(4):
            write(os.path.join(root, "out", f"p{n}", "index.html"), HOME)
        for n in range(25):
            write(os.path.join(root, "docs", f"adr-{n}.md"), "# note\n")
        self.assertEqual(install.detect_content_dir(root), os.path.join(".", "out"))

    def test_search_console_export_is_not_a_dataset(self):
        root = os.path.join(self.tmp, "ds")
        write(os.path.join(root, "gsc.csv"), "query,clicks,impressions,ctr,position\na,1,2,3,4\n")
        write(os.path.join(root, "data", "cities.csv"), "keyword,price\nberlin,1\n")
        self.assertEqual(install.detect_dataset(root), os.path.join(".", "data", "cities.csv"))

    def test_site_search_goes_on_after_empty_answer(self):
        root = os.path.join(self.tmp, "cn")
        write(os.path.join(root, "robots.txt"), "User-agent: *\nSitemap: /sitemap.xml\n")
        write(os.path.join(root, "CNAME"), "shop.example\n")
        self.assertEqual(install.detect_site(root), "https://shop.example/")
        root = os.path.join(self.tmp, "lh")
        write(os.path.join(root, "public", "sitemap.xml"),
              "<urlset><url><loc>http://localhost:3000/</loc></url></urlset>")
        write(os.path.join(root, "CNAME"), "shop.example\n")
        self.assertEqual(install.detect_site(root), "https://shop.example/")

    def test_package_json_homepage_and_host_blocklist(self):
        root = os.path.join(self.tmp, "pk")
        write_json_g20(os.path.join(root, "package.json"),
                   {"author": "A (https://author-page.example.org)",
                    "homepage": "https://shop.example/"})
        self.assertEqual(install.detect_site(root), "https://shop.example/")
        root = os.path.join(self.tmp, "pk2")
        write_json_g20(os.path.join(root, "package.json"), {"homepage": "https://github.company.example/"})
        self.assertEqual(install.detect_site(root), "https://github.company.example/")
        root = os.path.join(self.tmp, "pk3")
        write_json_g20(os.path.join(root, "package.json"), {"homepage": "https://github.com/x/y"})
        self.assertEqual(install.detect_site(root), "")


class InitWrite(BaseG20):
    def project(self, name="p"):
        root = os.path.join(self.tmp, name)
        for n in range(3):
            write(os.path.join(root, "content", f"p{n}.md"), "# page\n\nshort\n")
        return root

    def init(self, root, *flags, cwd=None):
        return run_g20(["init", root] + list(flags), cwd=cwd)

    def config(self, root, name="indexgap.json"):
        with open(os.path.join(root, name), encoding="utf-8") as fh:
            return json.load(fh)

    def test_dot_config_is_read_not_shadowed(self):
        root = self.project()
        write_json_g20(os.path.join(root, ".indexgap.json"),
                   {"profile": "events", "site": "https://shop.example/", "pages": "./content"})
        code, _, out = self.init(root)
        self.assertEqual(code, 0, out)
        self.assertFalse(os.path.exists(os.path.join(root, "indexgap.json")))
        self.assertIn("events", out)

    def test_flags_are_written_into_existing_config(self):
        root = self.project()
        self.init(root)
        cfg = self.config(root)
        cfg["checks"] = {"thin_words": 5}
        write_json_g20(os.path.join(root, "indexgap.json"), cfg)
        code, _, out = self.init(root, "--site", "https://shop.example")
        cfg = self.config(root)
        self.assertEqual(cfg["site"], "https://shop.example")
        self.assertEqual(cfg["checks"], {"thin_words": 5})

    def test_profile_is_read_from_config(self):
        root = self.project()
        self.init(root, "--site", "https://shop.example", "--profile", "events")
        code, _, out = self.init(root, "--agents")
        with open(os.path.join(root, "AGENTS.md"), encoding="utf-8") as fh:
            self.assertIn("`events`", fh.read())

    def test_bad_flags_are_refused(self):
        root = self.project()
        for flags in (["--profile", "blog"], ["--site", "shop.example"],
                      ["--content", "./contnet"], ["--dataset", "./nokeys.csv"]):
            code, _, out = self.init(root, "--site", "https://shop.example", *flags)
            self.assertEqual(code, 2, (flags, out))
            self.assertFalse(os.path.exists(os.path.join(root, "indexgap.json")))

    def test_content_relative_to_cwd(self):
        root = self.project()
        code, _, out = self.init("p", "--content", os.path.join("p", "content"),
                                 "--site", "https://shop.example", cwd=self.tmp)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.config(root)["pages"], os.path.join(".", "content"))

    def test_command_with_space_is_quoted(self):
        root = os.path.join(self.tmp, "q")
        for n in range(3):
            write(os.path.join(root, "my pages", f"p{n}.md"), "# page\n")
        code, _, out = self.init(root, "--content", "./my pages",
                                 "--site", "https://shop.example", "--agents")
        self.assertIn("indexgap check './my pages'", out)
        with open(os.path.join(root, "AGENTS.md"), encoding="utf-8") as fh:
            self.assertIn("indexgap check './my pages'", fh.read())

    def test_old_gitignore_block_is_refreshed(self):
        root = self.project()
        write(os.path.join(root, ".gitignore"),
              "node_modules/\n\n# indexgap\n.indexgap-manifest.json\nindexgap-check.html\n"
              "\n# user\n.indexgap-manifest.json\n")
        self.assertTrue(install.update_gitignore(root))
        with open(os.path.join(root, ".gitignore"), encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        block = lines[lines.index("# indexgap") + 1:lines.index("# user")]
        self.assertNotIn(".indexgap-manifest.json", block)
        self.assertIn("indexgap-briefs/", block)
        self.assertIn(".indexgap-manifest.json", lines)  # чужая строка не тронута
        self.assertFalse(install.update_gitignore(root))


# ============================================================================
# test_ignore.py
#
# `ignore` в indexgap.json: находки, принятые намеренно.
#
# `--strict` нельзя было включить на сайте, где `/login/` закрыт от индекса
# сознательно, а OAI-SearchBot заблокирован по решению владельца: каждая
# сборка падала на них же. База (`--baseline`) решает это для старого долга,
# но не для решения, которое останется навсегда. Принятые находки не исчезают
# молча — они считаются и названы отдельно.
# ============================================================================


SITE_IGNORE = "https://example.com"


def page(title, robots=""):
    meta = f'<meta name="robots" content="{robots}">' if robots else ""
    return (f"<!doctype html><html lang=\"ru\"><head><title>{title} — страница сайта</title>"
            f"<meta name=\"viewport\" content=\"width=device-width\">{meta}"
            "<meta name=\"description\" content=\"Описание страницы сайта для проверки длины\">"
            f"</head><body><main><h1>{title}</h1><p>{' '.join(f'{title} слово{i} {title[::-1]}{i}' for i in range(80))}</p>"
            "<a href=\"/\">Главная</a> <a href=\"/login/\">Вход</a> <a href=\"/a/\">А</a>"
            "</main></body></html>")


class IgnoreIgnore(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-ignore-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        for name, text in {"index.html": page("Главная"), "a/index.html": page("Страница А"),
                           "login/index.html": page("Вход", robots="noindex")}.items():
            path = os.path.join(self.dir, "site", name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)

    def config(self, ignore):
        path = os.path.join(self.dir, "indexgap.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"pages": "site", "site": SITE_IGNORE, "ignore": ignore}, fh)
        return path

    def check(self, *extra):
        self.out = io.StringIO()
        self.err = io.StringIO()
        with contextlib.redirect_stdout(self.out), contextlib.redirect_stderr(self.err):
            return cli.main(["check", "--config", self.config_path, "--no-aeo",
                             "--out", os.path.join(self.dir, "r.json"), *extra])

    def data(self):
        return json.loads(pathlib.Path(self.dir, "r.json").read_text(encoding="utf-8"))

    def test_without_ignore_strict_fails_on_the_closed_login(self):
        self.config_path = self.config({})
        self.assertEqual(self.check("--strict"), 1)

    def test_an_accepted_finding_does_not_fail_strict_and_is_counted(self):
        self.config_path = self.config({"noindex": ["/login/"]})
        self.assertEqual(self.check("--strict"), 0)
        data = self.data()
        self.assertNotIn("noindex", [i["code"] for i in data["issues"]])
        self.assertEqual([(i["code"], i["url"]) for i in data["accepted"]],
                         [("noindex", SITE_IGNORE + "/login/")])
        self.assertIn("1", self.out.getvalue())
        self.assertIn("ignore", self.out.getvalue())

    def test_patterns_and_true(self):
        issues = [("critical", SITE_IGNORE + "/login/", "noindex", ""),
                  ("critical", SITE_IGNORE + "/search/q/", "noindex", ""),
                  ("critical", SITE_IGNORE + "/a/", "noindex", ""),
                  ("critical", "robots.txt", "ai-crawler-blocked", ""),
                  ("warning", SITE_IGNORE + "/drafts/x/", "thin", "")]
        kept, accepted = checks.apply_ignore(issues, {
            "noindex": ["/login/", "/search/*"], "ai-crawler-blocked": True,
            "*": ["/drafts/*"]}, SITE_IGNORE)
        self.assertEqual([(i[1], i[2]) for i in kept], [(SITE_IGNORE + "/a/", "noindex")])
        self.assertEqual(len(accepted), 4)

    def test_a_typo_in_a_code_is_named(self):
        with self.assertRaises(SourceError) as caught:
            checks.apply_ignore([], {"noindx": ["/login/"]}, SITE_IGNORE)
        self.assertIn("noindex", str(caught.exception))

    def test_a_value_of_the_wrong_kind(self):
        with self.assertRaises(SourceError):
            checks.apply_ignore([], {"noindex": "/login/"}, SITE_IGNORE)


if __name__ == "__main__":
    unittest.main()
