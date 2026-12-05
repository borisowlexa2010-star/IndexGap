# -*- coding: utf-8 -*-
"""
Карты: `indexgap maps`, переходы с карт и импорт выгрузок кабинетов карт и трекеров.

Собрано из:
- test_20_maps.py — 2.0, карты: `indexgap maps`, группа «Maps» в `indexgap analytics`, переходы с
- test_210_imports.py — 2.1, импорт данных: выгрузки кабинетов карт (`maps --stats`: Яндекс Бизнес,
"""

import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода
import nonetwork  # noqa: F401
from helpers import needs_repo_files

from indexgap import (
    aeo_facts, analytics, checks, cli, crawlers, entity, i18n, maps, refdata, repair, report,
    maps_import, trackers,
)
from indexgap.core import SourceError


# ============================================================================
# test_20_maps.py
#
# 2.0, карты: `indexgap maps`, группа «Maps» в `indexgap analytics`, переходы с
# карт в `doctor --logs`, находки `maps-listing-missing` и `maps-link-untagged`,
# выгрузка Business Profile Performance API (`maps --gbp-performance`).
#
# Сеть выключена: страницы карточек подменены.
# ============================================================================


SITE = "https://lumenly.example"
BROWSER = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
           "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
GPTBOT = ("Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; GPTBot/1.2; "
          "+https://openai.com/gptbot)")
FILL = " ".join(["Lumenly bakery and coffee shop on the corner, open every day with fresh "
                 "bread, pastries and a quiet room for working with a laptop."] * 8)


def run(*argv):
    out = io.StringIO()
    argv = list(argv)
    if "--lang" not in argv:
        argv += ["--lang", "ru"]
    with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", out):
        try:
            code = cli.main(argv)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue()


def no_network(url, *a, **kw):
    raise AssertionError(f"пошли в сеть без флага: {url}")


def combined(path, referer, ua, status=200):
    return (f'203.0.113.7 - - [04/Dec/2026:10:00:00 +0000] "GET {path} HTTP/1.1" {status} 512 '
            f'"{referer}" "{ua}"\n')


def perf_payload():
    return {"multiDailyMetricTimeSeries": [{"dailyMetricTimeSeries": [
        {"dailyMetric": "BUSINESS_IMPRESSIONS_MOBILE_MAPS", "timeSeries": {"datedValues": [
            {"date": {"year": 2026, "month": 11, "day": 1}, "value": "40"},
            {"date": {"year": 2026, "month": 11, "day": 2}, "value": "12"}]}},
        {"dailyMetric": "BUSINESS_IMPRESSIONS_DESKTOP_MAPS", "timeSeries": {"datedValues": [
            {"date": {"year": 2026, "month": 11, "day": 1}, "value": "8"}]}},
        {"dailyMetric": "BUSINESS_IMPRESSIONS_MOBILE_SEARCH", "timeSeries": {"datedValues": [
            {"date": {"year": 2026, "month": 11, "day": 1}, "value": "30"}]}},
        {"dailyMetric": "CALL_CLICKS", "timeSeries": {"datedValues": [
            {"date": {"year": 2026, "month": 11, "day": 1}, "value": "3"},
            # ноль API опускает: значения нет — это ноль, а не ошибка
            {"date": {"year": 2026, "month": 11, "day": 2}}]}},
        {"dailyMetric": "BUSINESS_DIRECTION_REQUESTS", "timeSeries": {"datedValues": [
            {"date": {"year": 2026, "month": 11, "day": 2}, "value": "5"}]}},
        {"dailyMetric": "WEBSITE_CLICKS", "timeSeries": {"datedValues": [
            {"date": {"year": 2026, "month": 11, "day": 30}, "value": "7"}]}},
    ]}]}


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-20maps-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def file(self, name, data):
        path = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(data if isinstance(data, str) else json.dumps(data))
        return path

    def brand(self, **extra):
        data = {"brand": "Lumenly", "domain": "lumenly.example",
                "facts": {"phone": "+7 495 123-45-67", "address": "ул. Примерная, 1, 101000"}}
        data.update(extra)
        return self.file("brand.json", data)


# ── справочник ──────────────────────────────────────────────────────────────

class TestReference(unittest.TestCase):
    def test_every_service_names_sources_with_verified_flags(self):
        data = maps.data()
        self.assertTrue(data["source"] and data["date"])
        ids = [s["id"] for s in data["services"]]
        self.assertEqual(len(ids), len(set(ids)))
        for name in ("google-maps", "apple-maps", "bing-maps", "yandex-maps", "2gis",
                     "naver-map", "kakao-map", "baidu-maps", "amap", "petal-maps", "mapy-cz",
                     "waze", "openstreetmap", "tomtom", "here"):
            self.assertIn(name, ids)
        for service in data["services"]:
            for source in service["sources"]:
                self.assertIsInstance(source["verified"], bool, service["id"])
                self.assertIn(source["how"], ("read", "search-snippet"))
                self.assertTrue(source["url"].startswith("https://"))
                # прочитанным может быть только то, что открылось у вендора
                if source["verified"]:
                    self.assertEqual(source["how"], "read")

    def test_profiles_come_from_entity_not_a_copy(self):
        profiles = {e["id"]: e for e in entity.load()["profiles"]}
        for service in maps.services():
            if service["profile"]:
                self.assertIn(service["profile"], profiles, service["id"])
                self.assertEqual(profiles[service["profile"]]["group"], "maps")

    def test_text_for_people_has_both_languages(self):
        for service in maps.services():
            for field in ("why", "analytics"):
                value = service[field]
                self.assertEqual(set(value), {"ru", "en"}, (service["id"], field))

    def test_perf_import_only_where_columns_are_confirmed(self):
        for service in maps.services():
            perf = service["perf"]
            if perf["import"] and service["id"] == "google-maps":
                self.assertTrue(any(s["verified"] for s in service["sources"]))
            elif perf["import"]:
                # 2.1: выгрузки кабинетов читаются по синонимам — и это записано в данных.
                self.assertIs(perf["confirmed"], False, service["id"])
                self.assertEqual(set(perf["aliases"]),
                                 {"views", "directions", "calls", "website"}, service["id"])
                self.assertTrue(perf["source"].startswith("https://"), service["id"])
                self.assertRegex(perf["date"], r"^\d{4}-\d{2}-\d{2}$")
                self.assertTrue(perf["pending"], service["id"])
            else:
                self.assertTrue(perf["pending"], service["id"])

    def test_the_file_ships_with_the_package(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "pyproject.toml"), encoding="utf-8") as fh:
            self.assertIn("data/*.json", fh.read())


class TestMarkets(unittest.TestCase):
    def names(self, code, kind):
        return [s["id"] for s in maps.for_market(code)[kind]]

    def test_key_maps_per_market(self):
        self.assertEqual(self.names("RU", "key"), ["google-maps", "yandex-maps", "2gis"])
        self.assertEqual(self.names("KR", "key"), ["google-maps", "naver-map", "kakao-map"])
        self.assertEqual(self.names("CN", "key"), ["baidu-maps", "amap"])
        self.assertEqual(self.names("CZ", "key"), ["google-maps", "mapy-cz"])
        self.assertEqual(self.names("US", "key"), ["google-maps"])

    def test_china_has_no_google_or_apple(self):
        everything = self.names("CN", "key") + self.names("CN", "also")
        self.assertNotIn("google-maps", everything)
        self.assertNotIn("apple-maps", everything)

    def test_also_list(self):
        self.assertIn("apple-maps", self.names("US", "also"))
        self.assertIn("bing-maps", self.names("US", "also"))
        self.assertNotIn("yandex-maps", self.names("US", "also") + self.names("US", "key"))


# ── аналитика ───────────────────────────────────────────────────────────────

class TestAnalytics(unittest.TestCase):
    def test_ga4_regex_takes_hosts_and_utm_sources(self):
        regex = re.compile(maps.ga4_regex())
        for source in ("2gis.ru", "maps.apple.com", "m.map.naver.com", "google-maps",
                       "yandex-maps", "mapy.cz"):
            self.assertTrue(regex.match(source), source)
        for source in ("google.com", "chatgpt.com", "not2gis.ru", "2gis.ru.evil.example",
                       "google-maps-x"):
            self.assertFalse(regex.match(source), source)
        # RE2: без lookahead и обратных ссылок
        self.assertNotIn("(?", maps.ga4_regex())

    def test_ga4_regex_has_no_paths(self):
        self.assertNotIn("/", maps.ga4_regex())

    def test_metrika_regex_takes_paths(self):
        regex = re.compile(maps.metrika_regex())
        for ref in ("https://yandex.ru/maps/org/lumenly/123/", "https://2gis.kz/almaty",
                    "https://www.google.com/maps/place/x", "https://maps.apple.com/?q=x"):
            self.assertTrue(regex.match(ref), ref)
        for ref in ("https://yandex.ru/search/?text=x", "https://www.google.com/",
                    "https://yandex.ru/mapsx"):
            self.assertFalse(regex.match(ref), ref)
        self.assertNotIn("\\", maps.metrika_regex())
        self.assertEqual(maps.metrika_filter(), "ym:s:referer=~'" + maps.metrika_regex() + "'")

    def test_classify(self):
        self.assertEqual(maps.classify("https://2gis.ru/moscow/firm/1"), "2GIS")
        self.assertEqual(maps.classify("https://yandex.ru/maps/-/x"), "Yandex Maps")
        self.assertEqual(maps.classify("-", "/?utm_source=google-maps&utm_medium=maps"),
                         "Google Maps")
        self.assertEqual(maps.classify("https://www.google.com/"), "")
        self.assertEqual(maps.classify("https://chatgpt.com/"), "")

    def test_analytics_command_prints_the_maps_group(self):
        code, out = run("analytics")
        self.assertEqual(code, 0)
        self.assertIn("«Maps»", out)
        self.assertIn(maps.ga4_regex(), out)
        self.assertIn(maps.metrika_filter(), out)

    def test_one_part_only_keeps_the_other_out(self):
        _, out = run("analytics", "--ga4")
        self.assertIn(maps.ga4_regex(), out)
        self.assertNotIn(maps.metrika_regex(), out)
        _, out = run("analytics", "--form")
        self.assertNotIn("Maps", out)

    def test_analytics_json(self):
        target = os.path.join(tempfile.mkdtemp(prefix="indexgap-20maps-"), "a.json")
        self.addCleanup(shutil.rmtree, os.path.dirname(target), True)
        run("analytics", "--out", target)
        with open(target, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["maps_ga4_regex"], maps.ga4_regex())
        self.assertEqual(data["maps_metrika_regex"], maps.metrika_regex())
        self.assertEqual(data["maps_ga4_medium"], "maps")


# ── doctor --logs ───────────────────────────────────────────────────────────

class TestLogs(Base):
    def test_people_from_maps_are_counted(self):
        path = self.file("access.log", "".join([
            combined("/", "https://2gis.ru/moscow/firm/1", BROWSER),
            combined("/menu/", "https://yandex.ru/maps/org/lumenly/1/", BROWSER),
            combined("/?utm_source=google-maps&utm_medium=maps", "-", BROWSER),
            combined("/", "https://chatgpt.com/", BROWSER),
            combined("/", "https://www.google.com/", BROWSER),
            combined("/app.js", "https://2gis.ru/", BROWSER),
            combined("/gone/", "https://2gis.ru/", BROWSER, status=404),
            combined("/", "https://2gis.ru/", "curl/8.4.0"),
        ]))
        logs = crawlers.read_logs([path], site=SITE)
        ref = logs["map_referrals"]
        self.assertEqual(ref["total"], 3)
        self.assertEqual({r["name"] for r in ref["maps"]}, {"2GIS", "Yandex Maps", "Google Maps"})
        self.assertIn({"path": "/", "visits": 2}, ref["pages"])
        # переход из ИИ остаётся переходом из ИИ
        self.assertEqual(logs["ai_referrals"]["total"], 1)

    def test_a_log_of_map_visitors_only_is_not_an_error(self):
        path = self.file("access.log", combined("/", "https://maps.apple.com/", BROWSER))
        logs = crawlers.read_logs([path], site=SITE)
        self.assertEqual(logs["map_referrals"]["total"], 1)

    def test_doctor_prints_and_saves_the_summary(self):
        root = os.path.join(self.dir, "site")
        self.file("site/index.html", "<!doctype html><html lang=\"en\"><head><meta charset="
                  "\"utf-8\"><title>Lumenly bakery</title></head><body><main><h1>Lumenly</h1>"
                  f"<p>{FILL}</p></main></body></html>")
        path = self.file("access.log", combined("/", "https://2gis.kz/almaty", BROWSER)
                         + combined("/", "-", GPTBOT))
        code, out = run("doctor", root, "--site", SITE, "--logs", path,
                        "--out", os.path.join(self.dir, "d.html"))
        self.assertEqual(code, 0, out)
        self.assertIn("Люди с карт", out)
        self.assertIn("2GIS", out)
        with open(os.path.join(self.dir, "d.json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["map_referrals"]["total"], 1)


# ── indexgap maps ───────────────────────────────────────────────────────────

class TestMapsCommand(Base):
    def test_markets_without_brand_touch_nothing(self):
        with mock.patch.object(aeo_facts, "fetch_page", no_network):
            code, out = run("maps", "--market", "RU,KR")
        self.assertEqual(code, 0, out)
        for name in ("Яндекс Карты", "2ГИС", "Naver Map", "Kakao Map", "Google Maps"):
            self.assertIn(name, out)
        self.assertIn("ключевая", out)
        self.assertIn("--brand brand.json", out)
        self.assertNotIn("maps-listing-missing", out)

    def test_markets_from_indexgap_json(self):
        self.file("indexgap.json", {"markets": ["CN"]})
        code, out = run("maps", "--config", os.path.join(self.dir, "indexgap.json"))
        self.assertEqual(code, 0, out)
        self.assertIn("Baidu Maps", out)
        self.assertIn("Рынки из", out)

    def test_no_markets_says_how_to_set_them(self):
        cwd = os.getcwd()
        os.chdir(self.dir)
        try:
            code, out = run("maps")
        finally:
            os.chdir(cwd)
        self.assertEqual(code, 0)
        self.assertIn("--market", out)

    def test_unknown_market_is_reported(self):
        _, out = run("maps", "--market", "XX,RU")
        self.assertIn("XX", out)

    def test_missing_key_listing_and_untagged_link(self):
        path = self.brand(profiles={"google-maps": "https://maps.example/lumenly",
                                    "Yandex Business": "https://ya.example/lumenly"},
                          website_links={"google-business": "https://lumenly.example/",
                                         "2gis": "https://lumenly.example/?utm_source=2gis"})
        with mock.patch.object(aeo_facts, "fetch_page", no_network):
            code, out = run("maps", "--market", "RU", "--brand", path, "--strict")
        self.assertEqual(code, 1, out)
        self.assertIn("[карточка есть] ключевая", out)
        self.assertIn("maps-listing-missing", out)
        self.assertIn("2ГИС: на рынках RU это ключевая карта", out)
        self.assertNotIn("Google Maps: на рынках", out)
        self.assertIn("maps-link-untagged", out)
        self.assertIn("utm_source=google-maps&utm_medium=maps&utm_campaign=listing", out)
        self.assertEqual(out.count("maps-link-untagged"), 1)
        self.assertIn("добавь --fetch", out)

    def test_issue_levels_and_where(self):
        mine = {"facts": {}, "profiles": {}, "links": {"waze": ["https://lumenly.example/"]}}
        result = maps.check(["RU", "KZ"], mine, "lumenly.example")
        levels = {(lv, code) for lv, _w, code, _m in result["issues"]}
        self.assertIn(("warning", "maps-listing-missing"), levels)
        self.assertIn(("info", "maps-link-untagged"), levels)
        missing = [m for _l, w, c, m in result["issues"] if c == "maps-listing-missing"]
        # один раз на карту, с перечнем рынков
        self.assertEqual(len([m for m in missing if m.startswith("2ГИС")]), 1)
        self.assertIn("RU, KZ", [m for m in missing if m.startswith("2ГИС")][0])

    def test_without_brand_no_findings(self):
        result = maps.check(["RU"], None, "brand.json")
        self.assertEqual(result["issues"], [])
        self.assertEqual(result["rows"][0]["key"][0]["state"], "unknown")

    def test_bad_website_links(self):
        path = self.brand(website_links=["https://lumenly.example/"])
        with self.assertRaises(SourceError):
            maps.brand_maps(path, entity.load())

    def test_fetch_compares_nap(self):
        pages = {
            "https://maps.example/lumenly": {"status": 200, "html": (
                '<script type="application/ld+json">{"@type": "LocalBusiness", "name": '
                '"Lumenly", "telephone": "+7 495 765-43-21", "address": {"postalCode": '
                f'"101000"}}}}</script><p>Lumenly. {FILL}</p>')},
            "https://ya.example/lumenly": {"status": 200, "html": (
                '<script type="application/ld+json">{"telephone": "+7 495 123-45-67", '
                f'"address": {{"postalCode": "101000"}}}}</script><p>Lumenly. {FILL}</p>')},
            "https://2gis.example/lumenly": {"status": 403, "html": ""},
        }
        path = self.brand(profiles={"google-maps": "https://maps.example/lumenly",
                                    "yandex-maps": "https://ya.example/lumenly",
                                    "2gis": "https://2gis.example/lumenly",
                                    "crunchbase": "https://cb.example/lumenly"})
        out_json = os.path.join(self.dir, "maps-out.json")
        seen = []

        def fake(url):
            seen.append(url)
            return pages[url]
        with mock.patch.object(aeo_facts, "fetch_page", fake):
            code, out = run("maps", "--market", "RU", "--brand", path, "--fetch",
                            "--out", out_json)
        self.assertEqual(code, 0, out)
        # только карты: профиль Crunchbase — дело indexgap entity
        self.assertNotIn("https://cb.example/lumenly", seen)
        self.assertIn("[расходится] Google Business Profile", out)
        self.assertIn("[совпадает] Yandex Business", out)
        self.assertIn("[не прочитано] 2GIS", out)
        self.assertIn("entity-fact-mismatch", out)
        with open(out_json, encoding="utf-8") as fh:
            data = json.load(fh)
        codes = [(f["code"], f["url"]) for f in data["findings"]]
        self.assertIn(("entity-fact-mismatch", "https://maps.example/lumenly"), codes)
        self.assertFalse(any("2gis.example" in u for _, u in codes))
        self.assertEqual(data["markets"], ["RU"])

    def test_nap_facts_only(self):
        self.assertEqual(maps.nap_facts({"name": ["x"], "phone": ["1"], "prices": ["$1"],
                                         "founded": ["2019"], "address": ["a"]}),
                         {"name": ["x"], "phone": ["1"], "address": ["a"]})

    def test_json_output(self):
        code, out = run("maps", "--market", "KR", "--json")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["markets"], ["KR"])
        self.assertEqual([i["id"] for i in data["rows"][0]["key"]],
                         ["google-maps", "naver-map", "kakao-map"])

    def test_english_output_has_no_russian(self):
        path = self.brand(website_links={"google-maps": "https://lumenly.example/"})
        perf = self.file("gbp.json", perf_payload())
        try:
            code, out = run("maps", "--market", "RU,KR,CN", "--brand", path, "--gbp-performance", perf,
                            "--lang", "en")
            _, out2 = run("analytics", "--lang", "en")
        finally:
            i18n.set_lang("ru")
        self.assertEqual(code, 0, out)
        self.assertFalse(re.search(r"[А-Яа-яЁё]", out), out)
        self.assertFalse(re.search(r"[А-Яа-яЁё]", out2), out2)
        self.assertIn("Yandex Maps", out)
        self.assertIn("website clicks", out)


# ── maps --gbp-performance ─────────────────────────────────────────────────────────────

class TestPerf(Base):
    def test_totals(self):
        row = maps.read_perf(self.file("gbp.json", perf_payload()))
        self.assertEqual(row["views_maps"], 60)
        self.assertEqual(row["views_search"], 30)
        self.assertEqual(row["calls"], 3)
        self.assertEqual(row["directions"], 5)
        self.assertEqual(row["website"], 7)
        self.assertEqual((row["first"], row["last"]), ("2026-11-01", "2026-11-30"))
        self.assertEqual(row["days"], 3)

    def test_missing_metric_is_a_dash_not_zero(self):
        payload = {"multiDailyMetricTimeSeries": [{"dailyMetricTimeSeries": [
            {"dailyMetric": "CALL_CLICKS", "timeSeries": {"datedValues": []}}]}]}
        row = maps.read_perf(self.file("gbp.json", payload))
        self.assertEqual(row["calls"], 0)
        self.assertIsNone(row["website"])

    def test_single_metric_response_with_named_metric(self):
        payload = {"dailyMetric": "WEBSITE_CLICKS", "timeSeries": {"datedValues": [
            {"date": {"year": 2026, "month": 10, "day": 3}, "value": "2"}]}}
        self.assertEqual(maps.read_perf(self.file("one.json", payload))["website"], 2)

    def test_not_an_api_response(self):
        with self.assertRaises(SourceError):
            maps.read_perf(self.file("x.json", {"rows": [{"views": 1}]}))
        with self.assertRaises(SourceError):
            maps.read_perf(self.file("y.json", "date,views\n2026-11-01,3\n"))

    def test_bad_value(self):
        payload = {"multiDailyMetricTimeSeries": [{"dailyMetricTimeSeries": [
            {"dailyMetric": "CALL_CLICKS", "timeSeries": {"datedValues": [
                {"date": {"year": 2026, "month": 11, "day": 1}, "value": "many"}]}}]}]}
        with self.assertRaises(SourceError):
            maps.read_perf(self.file("bad.json", payload))

    def test_command_table(self):
        perf = self.file("gbp.json", perf_payload())
        code, out = run("maps", "--gbp-performance", perf)
        self.assertEqual(code, 0, out)
        self.assertIn("клики на сайт", out)
        self.assertIn("2026-11-01…2026-11-30", out)
        self.assertNotIn("Рынки не заданы", out)


# ── реестр находок ──────────────────────────────────────────────────────────

class TestRegistry(unittest.TestCase):
    CODES = ("maps-listing-missing", "maps-link-untagged")

    def test_codes_are_registered(self):
        for code in self.CODES:
            self.assertIn(code, checks.CODE_WEIGHT)
            self.assertIn(code, repair.FIX)
            self.assertIn(code, repair.SITE_LEVEL)
            self.assertIn(code, report.CODE_HELP)

    @needs_repo_files("docs")
    def test_docs_pages_exist(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for code in self.CODES:
            self.assertTrue(os.path.isfile(os.path.join(root, "docs", "checks", code + ".html")))
        self.assertTrue(os.path.isfile(os.path.join(root, "docs", "commands", "maps.html")))

    def test_refdata_text(self):
        service = next(s for s in maps.services() if s["id"] == "yandex-maps")
        self.assertEqual(refdata.text(service["title"]), "Яндекс Карты")


# ============================================================================
# test_210_imports.py
#
# 2.1, импорт данных: выгрузки кабинетов карт (`maps --stats`: Яндекс Бизнес,
# Apple Business Connect, 2ГИС) и выгрузки трекеров позиций (`plan --positions`,
# `ctr-gap --positions`: Topvisor, Semrush, Ahrefs Rank Tracker, SE Ranking…).
#
# Образцы в tests/fixture/210 — вымышленная пекарня на lumenly.example.
# ============================================================================


FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixture", "210")
MAPS = os.path.join(FIX, "maps")
TRACK = os.path.join(FIX, "trackers")




class Temp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def file(self, name, text, encoding="utf-8"):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding=encoding, newline="") as fh:
            fh.write(text)
        return path


# ── данные ──────────────────────────────────────────────────────────────────

class TestData(unittest.TestCase):
    def test_trackers_file_names_source_and_date(self):
        data = refdata.load("trackers.json")
        self.assertTrue(data["source"])
        self.assertRegex(data["date"], r"^\d{4}-\d{2}-\d{2}$")
        ids = [t["id"] for t in data["trackers"]]
        for name in ("topvisor", "semrush", "ahrefs", "seranking", "serpstat", "sistrix",
                     "keys-so"):
            self.assertIn(name, ids)
        for item in data["trackers"]:
            self.assertTrue(item["source"].startswith("https://"), item["id"])
            self.assertRegex(item["date"], r"^\d{4}-\d{2}-\d{2}$")
            self.assertIn(item["how"], ("read", "search-snippet", "unreachable"), item["id"])
            self.assertEqual(set(item["format"]), {"ru", "en"}, item["id"])
            # «сверено» только там, где страницу прочитали
            if item["confirmed"]:
                self.assertEqual(item["how"], "read", item["id"])

    def test_only_ahrefs_is_confirmed(self):
        confirmed = [t["id"] for t in trackers.trackers() if t["confirmed"]]
        self.assertEqual(confirmed, ["ahrefs"])

    def test_map_exports_are_recorded_as_unconfirmed(self):
        ids = sorted(s["id"] for s in maps_import.providers())
        self.assertEqual(ids, ["2gis", "apple-maps", "yandex-maps"])
        for service in maps_import.providers():
            self.assertFalse(service["perf"]["confirmed"])
            self.assertTrue(service["perf"]["source"])
            self.assertTrue(service["perf"]["date"])

    def test_connectors_point_to_positions(self):
        raw = json.load(open(os.path.join(refdata.DATA_DIR, "connectors.json"),
                             encoding="utf-8"))
        items = {c["id"]: c for c in raw["connectors"]}
        for cid in ("topvisor", "semrush", "seranking", "serpstat", "sistrix", "keys-so",
                    "ahrefs"):
            commands = [f["command"] for f in items[cid]["feeds"]]
            self.assertIn(f"indexgap plan --positions {cid}=FILE", commands)
            self.assertTrue(trackers.by_id(cid), cid)


# ── карты ───────────────────────────────────────────────────────────────────

class TestMapsStats(Temp):
    def test_yandex_columns_by_date_skip_total_row(self):
        row = maps_import.read(os.path.join(MAPS, "yandex-business-actions.csv"))
        self.assertEqual(row["provider"], "yandex-maps")
        self.assertEqual((row["views_maps"], row["directions"], row["calls"], row["website"]),
                         (349, 42, 18, 28))
        self.assertEqual((row["first"], row["last"], row["days"]),
                         ("2026-11-01", "2026-11-03", 3))
        self.assertIsNone(row["views_search"])
        self.assertFalse(row["confirmed"])

    def test_apple_csv(self):
        row = maps_import.read(os.path.join(MAPS, "apple-insights.csv"))
        self.assertEqual(row["provider"], "apple-maps")
        self.assertEqual((row["views_maps"], row["website"], row["calls"], row["directions"]),
                         (395, 21, 8, 62))

    def test_2gis_metrics_in_rows_use_total_column(self):
        row = maps_import.read(os.path.join(MAPS, "2gis-stats.csv"))
        self.assertEqual(row["provider"], "2gis")
        self.assertEqual((row["views_maps"], row["directions"], row["calls"], row["website"]),
                         (130, 20, 6, 9))
        self.assertEqual(row["days"], 3)

    def test_rows_without_total_column_are_summed(self):
        path = self.file("stats.csv", "Metric,2026-11-01,2026-11-02\n"
                                      "Place card views,10,15\nWebsite,1,2\n")
        row = maps_import.read("apple=" + path)
        self.assertEqual((row["views_maps"], row["website"]), (25, 3))
        self.assertIsNone(row["calls"])

    def test_label_wins_and_unknown_label_is_an_error(self):
        path = self.file("export.csv", "Дата;Звонки;Переходы на сайт\n2026-11-01;2;3\n")
        row = maps_import.read("2gis=" + path)
        self.assertEqual((row["provider"], row["calls"], row["website"]), ("2gis", 2, 3))
        with self.assertRaises(SourceError) as err:
            maps_import.read("bing=" + path)
        self.assertIn("yandex", str(err.exception))

    def test_unrecognised_provider_is_a_clear_error(self):
        path = self.file("export.csv", "Дата;Звонки\n2026-11-01;2\n")
        with self.assertRaises(SourceError) as err:
            maps_import.read(path)
        self.assertIn("--stats yandex=", str(err.exception))

    def test_no_metrics_is_a_clear_error(self):
        path = self.file("yandex.csv", "Дата;Отзывы\n2026-11-01;2\n")
        with self.assertRaises(SourceError) as err:
            maps_import.read(path)
        self.assertIn("Отзывы", str(err.exception))

    def test_cp1251_semicolon_export(self):
        path = self.file("yandex-stat.csv", "Дата;Переходов в профиль компании;Переходов на "
                                            "сайт\n01.11.2026;5;1\n", encoding="cp1251")
        row = maps_import.read(path)
        self.assertEqual((row["views_maps"], row["website"]), (5, 1))

    def test_command_shows_google_next_to_the_others(self):
        gbp = self.file("gbp.json", json.dumps(perf_payload()))
        out_json = os.path.join(self.tmp, "maps.json")
        code, out = run("maps", "--gbp-performance", gbp,
                        "--stats", os.path.join(MAPS, "yandex-business-actions.csv"),
                        "--stats", "apple=" + os.path.join(MAPS, "apple-insights.csv"),
                        "--stats", os.path.join(MAPS, "2gis-stats.csv"), "--out", out_json)
        self.assertEqual(code, 0, out)
        for name in ("Google Business Profile", "Яндекс Карты", "Apple Maps", "2ГИС"):
            self.assertIn(name, out)
        self.assertIn("по синонимам", out)
        self.assertNotIn("Рынки не заданы", out)
        with open(out_json, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual([s["provider"] for s in data["stats"]],
                         ["yandex-maps", "apple-maps", "2gis"])
        self.assertEqual(data["stats"][0]["website"], 28)

    def test_english_output_has_no_russian(self):
        try:
            code, out = run("maps", "--stats", os.path.join(MAPS, "apple-insights.csv"),
                            "--stats", os.path.join(MAPS, "2gis-stats.csv"), "--lang", "en")
        finally:
            i18n.set_lang("ru")
        self.assertEqual(code, 0, out)
        self.assertFalse(re.search(r"[А-Яа-яЁё]", out), out)
        self.assertIn("2GIS", out)


# ── трекеры ─────────────────────────────────────────────────────────────────

class TestTrackers(Temp):
    def test_topvisor_wide_by_date(self):
        got = trackers.read(os.path.join(TRACK, "topvisor-positions.csv"))
        self.assertEqual(got["tracker"], "topvisor")
        self.assertFalse(got["confirmed"])
        self.assertEqual(got["date"], "2026-11-30")
        rows = {r["keyword"]: r for r in got["rows"]}
        self.assertEqual(rows["хлеб на закваске купить"]["position"], 4)
        self.assertEqual(rows["хлеб на закваске купить"]["volume"], 880)
        self.assertEqual(rows["хлеб на закваске купить"]["url"],
                         "https://lumenly.example/bread/sourdough/")
        self.assertIsNone(rows["кофе с собой рядом"]["position"])
        self.assertEqual(rows["торт на заказ"]["position"], 57)
        self.assertTrue(got["notes"])            # формат не сверен — сказано

    def test_semrush_landing_columns(self):
        got = trackers.read(os.path.join(TRACK, "semrush-position-tracking.csv"))
        self.assertEqual(got["tracker"], "semrush")
        rows = {r["keyword"]: r for r in got["rows"]}
        # последняя дата и адрес из её столбца _landing
        self.assertEqual(rows["croissant box"]["position"], 15)
        self.assertEqual(rows["croissant box"]["url"], "https://lumenly.example/pastry/box/")
        self.assertEqual(rows["sourdough bread delivery"]["volume"], 1900)
        self.assertIsNone(rows["gluten free cake"]["position"])

    def test_ahrefs_api_json_is_confirmed(self):
        got = trackers.read(os.path.join(TRACK, "ahrefs-rank-tracker.json"))
        self.assertEqual(got["tracker"], "ahrefs")
        self.assertTrue(got["confirmed"])
        self.assertEqual(got["notes"], [])
        rows = {r["keyword"]: r for r in got["rows"]}
        self.assertEqual(rows["sourdough starter guide"]["position"], 9)
        self.assertIsNone(rows["rye bread recipe"]["position"])
        self.assertEqual(rows["rye bread recipe"]["url"], "")
        self.assertEqual(got["date"], "2026-11-30")

    def test_ahrefs_api_csv_by_header(self):
        path = self.file("export.csv", "keyword,position,position_prev,url,volume\n"
                                       "rye bread,12,14,https://lumenly.example/rye/,700\n")
        got = trackers.read(path)
        self.assertEqual(got["tracker"], "ahrefs")
        self.assertEqual(got["rows"][0]["position"], 12)

    def test_seranking_by_file_name(self):
        got = trackers.read(os.path.join(TRACK, "seranking-export.csv"))
        self.assertEqual(got["tracker"], "seranking")
        rows = {r["keyword"]: r for r in got["rows"]}
        self.assertEqual((rows["bakery near me"]["position"], rows["bakery near me"]["volume"]),
                         (23, 4400))

    def test_unrecognised_tracker_is_a_clear_error(self):
        with self.assertRaises(SourceError) as err:
            trackers.read(os.path.join(TRACK, "positions.csv"))
        message = str(err.exception)
        self.assertIn("--positions topvisor=", message)
        self.assertIn("serpstat", message)

    def test_label_reads_an_unnamed_file(self):
        got = trackers.read("serpstat=" + os.path.join(TRACK, "positions.csv"))
        self.assertEqual(got["tracker"], "serpstat")
        self.assertEqual(got["rows"][0]["position"], 23)
        with self.assertRaises(SourceError):
            trackers.read("nosuch=" + os.path.join(TRACK, "positions.csv"))

    def test_not_a_positions_export(self):
        path = self.file("keys-so.csv", "Запрос,Частота\nхлеб,10\n")
        with self.assertRaises(SourceError) as err:
            trackers.read(path)
        self.assertIn("Запрос", str(err.exception))

    def test_russian_long_format_with_report_title_and_dates(self):
        path = self.file("keyso-positions.csv",
                         "Позиции сайта lumenly.example\n\n"
                         "Запрос;Позиция;URL;Частота;Дата\n"
                         "хлеб;8;lumenly.example/bread/;1 200;2026-11-20\n"
                         "хлеб;5;lumenly.example/bread/;1 200;2026-11-27\n"
                         "булочки;>100;;300;2026-11-27\n", encoding="cp1251")
        got = trackers.read(path)
        self.assertEqual(got["tracker"], "keys-so")
        rows = {r["keyword"]: r for r in got["rows"]}
        self.assertEqual(rows["хлеб"]["position"], 5)       # последняя дата
        self.assertEqual(rows["хлеб"]["volume"], 1200)
        self.assertEqual(rows["хлеб"]["url"], "https://lumenly.example/bread/")
        self.assertIsNone(rows["булочки"]["position"])

    def test_gap_bands_and_lists(self):
        loaded = trackers.load([os.path.join(TRACK, "topvisor-positions.csv")])
        result = trackers.gap(loaded["rows"])
        self.assertEqual(result["bands"]["4–10"], {"keywords": 1, "volume": 880})
        self.assertEqual(result["bands"][trackers.ABSENT]["volume"], 1300)
        self.assertEqual([r["keyword"] for r in result["near"]],
                         ["хлеб на закваске купить", "круассаны доставка"])
        self.assertIsNone(result["not_in_build"])
        self.assertIsNone(result["no_impressions"])

    def test_overlap_warns_about_ranked_keywords(self):
        loaded = trackers.load([os.path.join(TRACK, "topvisor-positions.csv")])
        ranked = trackers.overlap(loaded["rows"], ["Хлеб на закваске купить", "торт на заказ"])
        self.assertEqual([r["keyword"] for r in ranked], ["хлеб на закваске купить"])


class TestTrackerCommands(Temp):
    def test_plan_from_a_tracker_export_alone(self):
        report = os.path.join(self.tmp, "plan.json")
        code, out = run("plan", "--positions", os.path.join(TRACK, "topvisor-positions.csv"),
                        "--json-out", report)
        self.assertEqual(code, 0, out)
        self.assertIn("Позиции трекера", out)
        self.assertIn("рядом с топом", out)
        self.assertIn("кофе с собой рядом", out)
        with open(report, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["total"], 5)
        self.assertEqual(data["positions"]["files"][0]["tracker"], "topvisor")
        self.assertEqual(data["positions"]["gap"]["bands"]["1–3"]["keywords"], 1)

    def test_plan_with_dataset_flags_cannibalisation(self):
        dataset = self.file("keywords.csv", "keyword\nsourdough bread delivery\nrye loaf\n")
        code, out = run("plan", dataset, "--positions",
                        os.path.join(TRACK, "semrush-position-tracking.csv"))
        self.assertEqual(code, 0, out)
        self.assertIn("уже видит страницу в топ-20", out)
        self.assertIn("sourdough bread delivery", out)

    def test_plan_needs_dataset_or_positions(self):
        code, out = run("plan")
        self.assertNotEqual(code, 0)
        self.assertIn("--positions", out)

    def test_ctr_gap_with_positions(self):
        gsc = self.file("gsc.csv", "query,page,clicks,impressions,ctr,position\n"
                                   "sourdough bread delivery,https://lumenly.example/bread/"
                                   "sourdough/,10,500,2%,6\n"
                                   "lumenly bakery,https://lumenly.example/,200,400,50%,1\n")
        out_json = os.path.join(self.tmp, "ctr.json")
        code, out = run("ctr-gap", gsc, "--positions",
                        os.path.join(TRACK, "semrush-position-tracking.csv"),
                        "--targets", "", "--out", out_json)
        self.assertEqual(code, 0, out)
        self.assertIn("Позиции трекера", out)
        with open(out_json, encoding="utf-8") as fh:
            data = json.load(fh)
        # croissant box в топ-20 трекера, но в Search Console его нет
        self.assertEqual([r["keyword"] for r in data["positions"]["no_impressions"]],
                         ["croissant box"])
        self.assertEqual([r["keyword"] for r in data["positions"]["absent"]],
                         ["gluten free cake"])

    def test_ctr_gap_unrecognised_tracker_fails_cleanly(self):
        gsc = self.file("gsc.csv", "query,clicks,impressions,position\nx,1,100,3\n")
        code, out = run("ctr-gap", gsc, "--positions", os.path.join(TRACK, "positions.csv"),
                        "--targets", "")
        self.assertNotEqual(code, 0)
        self.assertIn("трекер не узнан", out)
        self.assertNotIn("Traceback", out)

    def test_english_output_has_no_russian(self):
        try:
            code, out = run("plan", "--positions",
                            os.path.join(TRACK, "semrush-position-tracking.csv"), "--lang", "en")
        finally:
            i18n.set_lang("ru")
        self.assertEqual(code, 0, out)
        self.assertFalse(re.search(r"[А-Яа-яЁё]", out), out)
        self.assertIn("close to the top", out)


if __name__ == "__main__":
    unittest.main()
