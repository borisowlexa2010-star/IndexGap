# -*- coding: utf-8 -*-
"""
2.1, импорт данных: выгрузки кабинетов карт (`maps --stats`: Яндекс Бизнес,
Apple Business Connect, 2ГИС) и выгрузки трекеров позиций (`plan --positions`,
`ctr-gap --positions`: Topvisor, Semrush, Ahrefs Rank Tracker, SE Ranking…).

Образцы в tests/fixture/210 — вымышленная пекарня на lumenly.example.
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

from indexgap import cli, i18n, maps, maps_import, refdata, trackers
from indexgap.core import SourceError

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixture", "210")
MAPS = os.path.join(FIX, "maps")
TRACK = os.path.join(FIX, "trackers")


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
        from test_20_maps import perf_payload
        gbp = self.file("gbp.json", json.dumps(perf_payload()))
        out_json = os.path.join(self.tmp, "maps.json")
        code, out = run("maps", "--perf", gbp,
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
                        "--json", report)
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
