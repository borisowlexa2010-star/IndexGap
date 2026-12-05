# -*- coding: utf-8 -*-
"""
Командная строка: разбор аргументов, `status`, группы парсера, `--out`.

Собрано из:
- test_125_cli.py — 1.25: командная строка и чтение входов.
- test_20_status.py — 2.0, «проще пользоваться»: `indexgap` без команды (и `indexgap status`),
- test_21_parser_groups.py — 2.1: `build_parser` собран из построителей по группам команд. Каждая группа
- test_report_out.py — `--out report.json` писал HTML-отчёт в файл с расширением .json, а данные —
"""

import argparse
import contextlib
import io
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

from indexgap import cli, core, crawlers, generate, entity
from indexgap.core import REPORT_MARK


# ============================================================================
# test_125_cli.py
#
# 1.25: командная строка и чтение входов.
#
# * строка вместо списка в `fact_units` / `vague_anchors` разбиралась по буквам
#   и молча выключала проверку;
# * одна мусорная строка в access-логе роняла `doctor --logs`;
# * ячейка датасета длиннее 131 072 символов роняла `check`;
# * `--site` с непарной «[» падал трассировкой, а с `?x=1` или пробелом
#   попадал в sitemap невалидным <loc>;
# * `--no-content` с `--dataset` молча выключал сверку фактов;
# * каталог-симлинк в сборке пропускался, а ссылки на него считались битыми;
# * страница в KOI8-R без объявления читалась как cp1251.
# ============================================================================


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = os.path.join(ROOT, "examples", "demo-site")
SITE = "https://demo.example"
WRONG = "the average commute to the centre is 41 minutes."
RIGHT = "the average commute to the centre is 34 minutes."


def run_cli125(*argv):
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", err):
        code = cli.main(list(argv))
    return code, out.getvalue() + err.getvalue()


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="indexgap-125-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.site = os.path.join(self.tmp, "site")
        shutil.copytree(DEMO, self.site)

    def plant_wrong_fact(self):
        path = os.path.join(self.site, "rent", "berlin", "index.html")
        with open(path, encoding="utf-8") as fh:
            html = fh.read()
        self.assertIn(RIGHT, html)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(html.replace(RIGHT, WRONG))

    def check(self, *extra):
        out = os.path.join(self.tmp, "r.json")
        code, text = run_cli125("check", self.site, "--site", SITE,
                         "--dataset", os.path.join(self.site, "cities.csv"),
                         "--keyword", "keyword", "--out", out, *extra)
        data = {}
        if os.path.exists(out):
            with open(out, encoding="utf-8") as fh:
                data = json.load(fh)
        return code, text, data


class ConfigLists(Case):
    def write_config(self, data):
        with open(os.path.join(self.site, "indexgap.json"), "w", encoding="utf-8") as fh:
            json.dump(data, fh)

    def test_a_list_of_units_still_catches_the_wrong_fact(self):
        self.plant_wrong_fact()
        self.write_config({"fact_units": ["minutes"]})
        code, _, data = self.check()
        self.assertEqual(code, 0)
        self.assertTrue(any(i["code"] == "unsupported-number" and "berlin" in i["url"]
                            for i in data["issues"]))

    def test_a_string_of_units_is_rejected_instead_of_split_into_letters(self):
        self.plant_wrong_fact()
        for key in ("fact_units", "extra_fact_units", "vague_anchors"):
            self.write_config({key: "minutes"})
            code, text, _ = self.check()
            self.assertEqual(code, 2, key)
            self.assertIn(f"`{key}`", text)
            self.assertIn("списком строк", text)


class Logs(Case):
    def test_a_garbage_request_target_is_skipped(self):
        ua = "Mozilla/5.0 (compatible; GPTBot/1.0)"
        lines = [
            f'1.2.3.4 - - [10/Nov/2026:10:00:00 +0000] "GET /rent/berlin/ HTTP/1.1" 200 512 "-" "{ua}"',
            f'5.6.7.8 - - [10/Nov/2026:10:01:00 +0000] "GET //[evil HTTP/1.1" 404 0 "-" "{ua}"',
            f'5.6.7.8 - - [10/Nov/2026:10:02:00 +0000] "GET http://[bad/ HTTP/1.1" 404 0 "-" "{ua}"',
        ]
        path = os.path.join(self.tmp, "access.log")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        result = crawlers.read_logs([path], SITE)
        self.assertEqual(result["lines"], 3)
        self.assertEqual(result["bot_hits"], 1)
        self.assertEqual([e[5] for e in result["events"]], ["/rent/berlin/"])


class BigCell(Case):
    def test_a_cell_over_the_csv_limit_is_read(self):
        path = os.path.join(self.tmp, "big.csv")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write('keyword,city,notes\nberlin,Berlin,"' + "x" * 200000 + '"\n')
        data = generate.read_dataset(path)
        self.assertEqual(len(data["rows"]), 1)
        self.assertEqual(len(data["rows"][0]["notes"]), 200000)


class SiteUrl(unittest.TestCase):
    def test_an_unbalanced_bracket_is_a_clean_error(self):
        for bad in ("http://[::1", "https://[demo.example", "https://demo.example:port"):
            with self.assertRaises(core.SourceError, msg=bad):
                core.check_site_url(bad)

    def test_a_query_or_fragment_is_rejected(self):
        for bad in ("https://demo.example/?x=1", "https://demo.example/#top",
                    "https://demo.example/?"):
            with self.assertRaises(core.SourceError) as caught:
                core.check_site_url(bad)
            self.assertIn("https://demo.example/", str(caught.exception))

    def test_the_base_path_is_percent_encoded(self):
        self.assertEqual(core.check_site_url("https://demo.example/sub dir/"),
                         "https://demo.example/sub%20dir/")
        # Уже закодированный путь не кодируется второй раз.
        self.assertEqual(core.check_site_url("https://demo.example/sub%20dir"),
                         "https://demo.example/sub%20dir/")

    def test_ordinary_addresses_are_unchanged(self):
        for good, expected in (("https://demo.example", "https://demo.example/"),
                               ("https://demo.example/", "https://demo.example/"),
                               ("http://example.com:8080/docs/", "http://example.com:8080/docs/"),
                               ("http://[::1]:8000", "http://[::1]:8000/")):
            self.assertEqual(core.check_site_url(good), expected)

    def test_the_command_does_not_crash(self):
        code, text = run_cli125("check", DEMO, "--site", "http://[::1", "--out",
                         os.path.join(tempfile.mkdtemp(prefix="indexgap-125-"), "r.html"))
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", text)


class NoContent(Case):
    def test_no_content_with_a_dataset_says_facts_were_not_checked(self):
        self.plant_wrong_fact()
        code, text, data = self.check("--no-content", "--strict")
        self.assertIn("--no-content выключает сверку фактов", text)
        self.assertTrue(any("--no-content" in n for n in data.get("notes") or []))

    def test_no_note_without_a_dataset(self):
        out = os.path.join(self.tmp, "r.json")
        _, text = run_cli125("check", self.site, "--site", SITE, "--no-content", "--out", out)
        self.assertNotIn("--no-content выключает", text)


@unittest.skipUnless(hasattr(os, "symlink") and os.name != "nt", "нужны симлинки")
class SymlinkedDirectory(Case):
    def setUp(self):
        super().setUp()
        shared = os.path.join(self.tmp, "shared", "guide")
        os.makedirs(shared)
        with open(os.path.join(shared, "index.html"), "w", encoding="utf-8") as fh:
            fh.write("<!doctype html><html lang=\"en\"><head><title>Guide</title></head>"
                     "<body><h1>Guide</h1><p>How to rent a flat.</p>"
                     "<a href=\"/\">Home</a></body></html>")
        os.symlink(os.path.join("..", "shared", "guide"), os.path.join(self.site, "guide"))
        # Ссылка внутрь сборки и петля на каталог выше не обходятся.
        os.symlink(os.path.join("rent", "berlin"), os.path.join(self.site, "alias"))
        os.symlink("..", os.path.join(self.site, "rent", "up"))

    def test_pages_behind_a_symlinked_directory_are_loaded(self):
        pages, _ = core.load_pages(self.site, SITE + "/")
        urls = {p.url for p in pages}
        self.assertIn(SITE + "/guide/", urls)
        self.assertNotIn(SITE + "/alias/", urls)
        self.assertFalse(any("/rent/up/" in u for u in urls))
        plain = [u for u in urls if u not in (SITE + "/guide/",)]
        self.assertEqual(len(plain), len(set(plain)))


class Koi8(unittest.TestCase):
    TITLE = "Аренда квартиры в Берлине: цены и районы"
    BODY = ("Однокомнатная квартира в Берлине стоит около 1450 долларов в месяц. "
            "Залог обычно составляет три месячные платы.")

    def read(self, encoding, title=None):
        html = (f"<html><head><title>{title or self.TITLE}</title></head>"
                f"<body><p>{self.BODY}</p></body></html>")
        folder = tempfile.mkdtemp(prefix="indexgap-125-")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "index.html")
        with open(path, "wb") as fh:
            fh.write(html.encode(encoding))
        return core.read_text(path)

    def test_undeclared_koi8_r_is_detected(self):
        text, encoding = self.read("koi8_r")
        self.assertEqual(encoding, "koi8-r")
        self.assertIn(self.TITLE, text)

    def test_cp1251_stays_cp1251(self):
        text, encoding = self.read("cp1251")
        self.assertEqual(encoding, "cp1251")
        self.assertIn(self.TITLE, text)

    def test_cp1251_with_a_capitalised_heading_stays_cp1251(self):
        text, encoding = self.read("cp1251", title="АРЕНДА КВАРТИРЫ В БЕРЛИНЕ")
        self.assertEqual(encoding, "cp1251")
        self.assertIn("АРЕНДА КВАРТИРЫ", text)

    def test_mac_cyrillic_label_is_understood(self):
        html = ('<html><head><meta charset="x-mac-cyrillic"><title>'
                + self.TITLE + "</title></head><body></body></html>")
        folder = tempfile.mkdtemp(prefix="indexgap-125-")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "index.html")
        with open(path, "wb") as fh:
            fh.write(html.encode("mac_cyrillic"))
        text, _ = core.read_text(path)
        self.assertIn(self.TITLE, text)


# ============================================================================
# test_20_status.py
#
# 2.0, «проще пользоваться»: `indexgap` без команды (и `indexgap status`),
# справка по группам, скрытые устаревшие флаги, значения по умолчанию для
# --brand и --sitemap, `engines --map` и `entity --common-crawl`.
#
# Сеть выключена: Common Crawl подменён.
# ============================================================================


SITE_STATUS20 = "https://lumenly.example"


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
        self.config(site=SITE_STATUS20, pages="site", markets=["US", "KZ"])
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
        self.config(site=SITE_STATUS20, pages="missing")
        with inside(self.project):
            bare, status = run(), run("status")
        self.assertEqual(bare, status)
        self.assertIn("check         не запустился: каталога страниц нет", bare[1])
        self.assertIn("doctor        нет данных", bare[1])
        self.assertIn("рынки не заданы", bare[1])

    def test_status_does_not_touch_the_network(self):
        self.build()
        self.config(site=SITE_STATUS20, pages="site")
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

    def test_old_flags_are_hidden_but_work(self):
        # 3.0.1: старые имена — тихие синонимы: в справке их нет, разбор как в 2.4.
        for command in ("check", "doctor"):
            _, out = run(command, "--help")
            self.assertNotIn("--gsc", out)
            args = cli.build_parser().parse_args([command, "--gsc", "gsc.csv"])
            cli._apply_aliases(args)
            self.assertEqual(args.indexed, ["google=gsc.csv"])
        _, out = run("integrations", "--help")
        self.assertNotIn("--no-check", out)
        self.assertEqual(run("integrations", "--no-check", "--json")[0], 0)


class TestDefaults(Base):
    def brand_json(self, name="brand.json", **extra):
        data = {"brand": "Lumenly", "domain": "lumenly.example", **extra}
        write(os.path.join(self.project, name), json.dumps(data))

    def test_entity_and_listings_find_brand_json_next_to_the_config(self):
        self.config(site=SITE_STATUS20)
        self.brand_json()
        with inside(self.project):
            for command in ("entity", "listings"):
                code, out = run(command)
                self.assertEqual(code, 0, out)
                self.assertIn("brand.json — по умолчанию", out)
                self.assertIn("Lumenly", out)

    def test_brand_field_in_config_wins(self):
        self.config(site=SITE_STATUS20, brand="brands/keystone.json")
        self.brand_json()
        write(os.path.join(self.project, "brands", "keystone.json"),
              json.dumps({"brand": "Keystone", "domain": "keystone.example"}))
        with inside(self.project):
            code, out = run("entity")
        self.assertEqual(code, 0)
        self.assertIn("Keystone", out)
        self.assertNotIn("«Lumenly»", out)

    def test_brand_name_in_config(self):
        self.config(site=SITE_STATUS20, brand="Gatehouse")
        with inside(self.project):
            code, out = run("listings")
        self.assertEqual(code, 0)
        self.assertIn("Gatehouse", out)

    def test_explicit_brand_wins(self):
        self.config(site=SITE_STATUS20)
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
        self.config(site=SITE_STATUS20, markets=["US"])
        self.brand_json(profiles={"google_maps": "https://maps.google.com/?cid=1"})
        with inside(self.project):
            code, out = run("maps")
        self.assertEqual(code, 0)
        self.assertIn("brand.json — по умолчанию", out)

    def test_doctor_uses_the_build_sitemap(self):
        self.build()
        self.config(site=SITE_STATUS20, pages="site")
        with inside(self.project):
            code, out = run("doctor", "--out", os.path.join(self.dir, "d.html"))
        self.assertIn("sitemap.xml — из сборки", out)
        self.assertNotIn("Нужен хотя бы --sitemap", out)
        self.assertIn(code, (0, 1))

    def test_doctor_without_build_sitemap_still_asks_for_one(self):
        self.build()
        os.remove(os.path.join(self.project, "site", "sitemap.xml"))
        self.config(site=SITE_STATUS20, pages="site")
        with inside(self.project):
            code, out = run("doctor", "--out", os.path.join(self.dir, "d.html"))
        self.assertNotIn("из сборки", out)
        self.assertEqual(code, 2)


class TestAliases(Base):
    def test_engines_map_is_markets(self):
        code, out = run("markets", "--market", "RU,KZ")
        self.assertEqual(code, 0)
        self.assertIn("KZ", out)
        self.assertEqual(run("engines", "--map", "--market", "RU,KZ"), (code, out))

    def test_entity_common_crawl(self):
        found = {"domain": "lumenly.example", "index": "CC-MAIN-2026-49", "queries": [],
                 "status": "found", "captures": [{"url": "https://lumenly.example/"}],
                 "why": ""}
        seen = []

        def fake(domain, fetch, data=None):
            seen.append(domain)
            return dict(found, domain=domain)

        self.config(site=SITE_STATUS20)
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


# ============================================================================
# test_21_parser_groups.py
#
# 2.1: `build_parser` собран из построителей по группам команд. Каждая группа
# добавляет свои команды, ни одна не теряется и не повторяется, а порядок
# объявления (его видит `tools/build_docs.py`) — порядок групп.
# ============================================================================


BUILDERS = (cli._add_setup_parsers, cli._add_build_parsers, cli._add_submit_parsers,
            cli._add_visibility_parsers, cli._add_index_parsers)


class ParserGroups(unittest.TestCase):
    def names_of(self, builder):
        sub = argparse.ArgumentParser().add_subparsers()
        builder(sub)
        return list(sub.choices)

    def test_groups_are_disjoint_and_cover_every_command(self):
        seen = []
        for builder in BUILDERS:
            names = self.names_of(builder)
            self.assertTrue(names, builder.__name__)
            seen += names
        self.assertEqual(len(seen), len(set(seen)))
        self.assertEqual(seen, list(cli.build_parser()._subparsers_map))

    def test_every_grouped_command_in_root_help_is_known(self):
        known = set(cli.build_parser()._subparsers_map)
        for _, names in cli.COMMAND_GROUPS:
            self.assertLessEqual(set(names), known)


# ============================================================================
# test_report_out.py
#
# `--out report.json` писал HTML-отчёт в файл с расширением .json, а данные —
# туда же, и второй запуск отказывался: «report.json уже существует и это не
# данные отчёта». Имя с .json — это имя данных; отчёт ложится рядом, .html.
# ============================================================================


SITE_REPORTOUT = "https://example.com"
PAGE = ("<!doctype html><html lang=\"ru\"><head><title>Аренда техники в Омске</title>"
        "<meta name=\"description\" content=\"Аренда экскаватора в Омске\"></head>"
        "<body><main><h1>Аренда техники</h1><p>Текст страницы про аренду.</p></main>"
        "</body></html>")


class OutNamedJson(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-out-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.site = os.path.join(self.dir, "site")
        os.makedirs(self.site)
        with open(os.path.join(self.site, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(PAGE)

    def run_check(self, out):
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            return cli.main(["check", self.site, "--site", SITE_REPORTOUT, "--out", out])

    def test_json_name_gets_data_and_the_report_goes_beside_it(self):
        out = os.path.join(self.dir, "report.json")
        self.assertEqual(self.run_check(out), 0)
        with open(out, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["pages"], 1)
        with open(os.path.join(self.dir, "report.html"), encoding="utf-8") as fh:
            self.assertIn(REPORT_MARK, fh.read())

    def test_second_run_overwrites_its_own_files(self):
        out = os.path.join(self.dir, "report.json")
        self.assertEqual(self.run_check(out), 0)
        self.assertEqual(self.run_check(out), 0)

    def test_html_name_still_works_as_before(self):
        out = os.path.join(self.dir, "r.html")
        self.assertEqual(self.run_check(out), 0)
        self.assertTrue(os.path.exists(os.path.join(self.dir, "r.json")))


if __name__ == "__main__":
    unittest.main()
