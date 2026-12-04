# -*- coding: utf-8 -*-
"""
2.0, «проще пользоваться»: `indexgap` без команды (и `indexgap status`),
справка по группам, скрытые устаревшие флаги, значения по умолчанию для
--brand и --sitemap, `engines --map` и `entity --common-crawl`.

Сеть выключена: Common Crawl подменён.
"""

import contextlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода
import nonetwork  # noqa: F401
from helpers import run, write

from indexgap import cli, entity

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = os.path.join(ROOT, "examples", "demo-site")
SITE = "https://lumenly.example"


@contextlib.contextmanager
def inside(path):
    old = os.getcwd()
    os.chdir(path)
    try:
        yield path
    finally:
        os.chdir(old)


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        # Свой каталог без indexgap.json выше: поиск конфига идёт и в родителя.
        self.project = os.path.join(self.dir, "lumenly")
        os.makedirs(self.project)
        self.addCleanup(shutil.rmtree, self.dir)

    def config(self, **data):
        write(os.path.join(self.project, "indexgap.json"), json.dumps(data))

    def build(self):
        shutil.copytree(DEMO, os.path.join(self.project, "site"))


class TestStatus(Base):
    def test_no_project_suggests_init_and_fetch(self):
        with inside(self.project):
            code, out = run()
        self.assertEqual(code, 0)
        self.assertIn("indexgap.json не найден", out)
        self.assertIn("indexgap init", out)
        self.assertIn("indexgap fetch https://example.com", out)

    def test_project_with_build_exports_and_markets(self):
        self.build()
        self.config(site=SITE, pages="site", markets=["US", "KZ"])
        write(os.path.join(self.project, "exports", "gsc-pages.csv"), "url,clicks\n")
        with inside(self.project):
            code, out = run()
        self.assertEqual(code, 0)
        self.assertRegex(out, r"check\s+страниц 10: критичных \d+, внимание \d+")
        self.assertIn("doctor        есть данные: site/sitemap.xml, exports/gsc-pages.csv", out)
        self.assertIn("engines       рынки: US, KZ", out)
        self.assertRegex(out, r"integrations  подключено \d+ из \d+")
        nexts = out.split("Дальше:")[1]
        self.assertIn("indexgap check", nexts)
        self.assertIn("indexgap doctor --indexed google=exports/gsc-pages.csv", nexts)
        self.assertIn("indexgap engines", nexts)
        # Сводка не пишет отчётов: status только смотрит.
        self.assertFalse(os.path.exists(os.path.join(self.project, "indexgap-report.html")))

    def test_status_is_the_same_as_no_command(self):
        self.config(site=SITE, pages="missing")
        with inside(self.project):
            bare, status = run(), run("status")
        self.assertEqual(bare, status)
        self.assertIn("check         не запустился: каталога страниц нет", bare[1])
        self.assertIn("doctor        нет данных", bare[1])
        self.assertIn("рынки не заданы", bare[1])

    def test_status_does_not_touch_the_network(self):
        self.build()
        self.config(site=SITE, pages="site")
        with inside(self.project), \
                mock.patch("urllib.request.urlopen", side_effect=AssertionError("сеть")):
            code, _ = run("status")
        self.assertEqual(code, 0)


class TestHelp(unittest.TestCase):
    def test_root_help_is_grouped_and_lists_every_command_once(self):
        code, out = run("--help")
        self.assertEqual(code, 0)
        order = [out.index(title) for title in ("Каждый день:", "Индексация:",
                                                "Видимость в ИИ:", "Настройка:", "Разовые:")]
        self.assertEqual(order, sorted(order))
        names = cli.build_parser()._subparsers_map
        for name in names:
            self.assertEqual(len([line for line in out.splitlines()
                                  if line.startswith(f"  {name} ")]), 1, name)
        self.assertNotIn("Другие:", out)
        self.assertEqual(out.count("--lang {en,ru}"), 2)        # usage и параметры
        self.assertIn("--env-file", out)

    def test_command_help_does_not_repeat_global_flags(self):
        _, out = run("check", "--help")
        self.assertNotIn("--lang", out)
        _, out = run("doctor", "--help")
        self.assertNotIn("--env-file", out)

    def test_global_flags_still_work_after_the_command(self):
        code, out = run("profiles", "--lang", "en")
        self.assertEqual(code, 0)
        self.assertNotRegex(out, "[а-яА-Я]")

    def test_deprecated_flags_are_hidden_but_accepted(self):
        for command in ("check", "doctor"):
            _, out = run(command, "--help")
            self.assertNotIn("--gsc", out)
            args = cli.build_parser().parse_args([command, "--gsc", "gsc.csv"])
            self.assertEqual(args.gsc, "gsc.csv")
        _, out = run("integrations", "--help")
        self.assertNotIn("--no-check", out)
        self.assertTrue(cli.build_parser().parse_args(["integrations", "--no-check"]).no_check)


class TestDefaults(Base):
    def brand_json(self, name="brand.json", **extra):
        data = {"brand": "Lumenly", "domain": "lumenly.example", **extra}
        write(os.path.join(self.project, name), json.dumps(data))

    def test_entity_and_listings_find_brand_json_next_to_the_config(self):
        self.config(site=SITE)
        self.brand_json()
        with inside(self.project):
            for command in ("entity", "listings"):
                code, out = run(command)
                self.assertEqual(code, 0, out)
                self.assertIn("brand.json — по умолчанию", out)
                self.assertIn("Lumenly", out)

    def test_brand_field_in_config_wins(self):
        self.config(site=SITE, brand="brands/keystone.json")
        self.brand_json()
        write(os.path.join(self.project, "brands", "keystone.json"),
              json.dumps({"brand": "Keystone", "domain": "keystone.example"}))
        with inside(self.project):
            code, out = run("entity")
        self.assertEqual(code, 0)
        self.assertIn("Keystone", out)
        self.assertNotIn("«Lumenly»", out)

    def test_brand_name_in_config(self):
        self.config(site=SITE, brand="Gatehouse")
        with inside(self.project):
            code, out = run("listings")
        self.assertEqual(code, 0)
        self.assertIn("Gatehouse", out)

    def test_explicit_brand_wins(self):
        self.config(site=SITE)
        self.brand_json()
        with inside(self.project):
            code, out = run("entity", "--brand", "Gatehouse")
        self.assertEqual(code, 0)
        self.assertNotIn("по умолчанию", out)
        self.assertIn("Gatehouse", out)

    def test_no_brand_anywhere_is_a_clear_error(self):
        with inside(self.project):
            code, _ = run("entity")
        self.assertEqual(code, 2)

    def test_maps_uses_default_brand(self):
        self.config(site=SITE, markets=["US"])
        self.brand_json(profiles={"google_maps": "https://maps.google.com/?cid=1"})
        with inside(self.project):
            code, out = run("maps")
        self.assertEqual(code, 0)
        self.assertIn("brand.json — по умолчанию", out)

    def test_doctor_uses_the_build_sitemap(self):
        self.build()
        self.config(site=SITE, pages="site")
        with inside(self.project):
            code, out = run("doctor", "--out", os.path.join(self.dir, "d.html"))
        self.assertIn("sitemap.xml — из сборки", out)
        self.assertNotIn("Нужен хотя бы --sitemap", out)
        self.assertIn(code, (0, 1))

    def test_doctor_without_build_sitemap_still_asks_for_one(self):
        self.build()
        os.remove(os.path.join(self.project, "site", "sitemap.xml"))
        self.config(site=SITE, pages="site")
        with inside(self.project):
            code, out = run("doctor", "--out", os.path.join(self.dir, "d.html"))
        self.assertNotIn("из сборки", out)
        self.assertEqual(code, 2)


class TestAliases(Base):
    def test_engines_map_prints_the_markets_table(self):
        self.assertEqual(run("engines", "--map", "--countries", "RU,KZ"),
                         run("markets", "--countries", "RU,KZ"))
        self.assertEqual(run("engines", "--map", "--countries", "US", "--json"),
                         run("markets", "--countries", "US", "--json"))

    def test_entity_common_crawl(self):
        found = {"domain": "lumenly.example", "index": "CC-MAIN-2026-49", "queries": [],
                 "status": "found", "captures": [{"url": "https://lumenly.example/"}],
                 "why": ""}
        seen = []

        def fake(domain, fetch, data=None):
            seen.append(domain)
            return dict(found, domain=domain)

        self.config(site=SITE)
        write(os.path.join(self.project, "brand.json"),
              json.dumps({"brand": "Lumenly", "domain": "https://www.lumenly.example/"}))
        with mock.patch.object(entity, "common_crawl", side_effect=fake), \
                inside(self.project):
            code, out = run("entity", "--common-crawl")
            code2, _ = run("entity", "--common-crawl", "keystone.example")
            code3, _ = run("cite", "--common-crawl", "gatehouse.example")
        self.assertEqual((code, code2, code3), (0, 0, 0))
        self.assertEqual(seen, ["lumenly.example", "keystone.example", "gatehouse.example"])
        self.assertIn("CC-MAIN-2026-49", out)


if __name__ == "__main__":
    unittest.main()
