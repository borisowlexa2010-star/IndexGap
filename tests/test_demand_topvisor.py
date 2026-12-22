# -*- coding: utf-8 -*-
"""
Topvisor API v2: `indexgap topvisor projects|positions|answers`.

* без `--fetch` в сеть не ходит и печатает запросы: адрес, заголовки User-Id
  и Authorization: bearer, тело;
* ответ positions_2/history (positionsData с ключом «дата:проект:индекс
  региона», позиция числом или «--») → CSV, который читают
  `plan --positions` и `ctr-gap --positions`;
* поля sf_ai_overview_* метода keywords_2/keywords → JSON для
  `cite --import-answers`: alice для Яндекса, aioverview для Google.

Ответы API — из `fixture/topvisor/`, собраны по форме из документации. Сеть
закрыта (`nonetwork`), HTTP подменён.
"""

import contextlib
import csv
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

from indexgap import aeo_import, aeo_score, cli, prompts, publish, refdata, topvisor, trackers
from indexgap.core import SourceError

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixture", "topvisor")
PROJECT = 5046129
API = "https://api.topvisor.com/v2/json/"


def fixture(name: str) -> dict:
    with open(os.path.join(FIX, name), encoding="utf-8") as fh:
        return json.load(fh)


class FakeApi:
    """Подмена `call(url, body)`: ответ по методу, история — по offset."""

    def __init__(self, history=None, error_on=""):
        self.seen = []
        self.history = history
        self.error_on = error_on

    def __call__(self, url, body):
        self.seen.append((url, json.loads(json.dumps(body))))
        method = url[len(API):]
        if self.error_on and method == self.error_on:
            return 200, fixture("error.json")
        if method == "get/projects_2/projects":
            return 200, fixture("projects.json")
        if method == "get/positions_2/history":
            if body.get("show_exists_dates"):
                return 200, fixture("history-dates.json")
            pages = self.history or ["history-page1.json", "history-page2.json"]
            return 200, fixture(pages[1] if body.get("offset") else pages[0])
        if method == "get/keywords_2/keywords":
            return 200, fixture("keywords.json")
        return 404, {}


class Temp(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-topvisor-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def path(self, name):
        return os.path.join(self.dir, name)

    def run_cli(self, argv, env=None):
        out = io.StringIO()
        with mock.patch.dict(os.environ, env or {}), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(out):
            code = cli.main(argv)
        return code, out.getvalue()


class TestData(unittest.TestCase):
    def test_data_file_names_its_sources_and_date(self):
        data = refdata.load("topvisor.json")
        self.assertIn("https://topvisor.com/ru/api/positions-2/get-history/", data["source"])
        self.assertIn("https://topvisor.com/ru/api/v2/intro/", data["source"])
        self.assertIn("https://topvisor.com/ru/api/keywords-2/keywords/get/", data["source"])
        self.assertRegex(data["date"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertEqual(data["key_env"], "TOPVISOR_API_KEY")
        self.assertEqual(data["user_env"], "TOPVISOR_USER_ID")
        self.assertEqual(data["searchers"]["0"], "yandex")
        self.assertEqual(data["searchers"]["1"], "google")

    def test_headers_and_urls_follow_the_docs(self):
        self.assertEqual(topvisor.headers("K", "42"),
                         {"User-Id": "42", "Authorization": "bearer K"})
        self.assertEqual(topvisor.method_url("history"),
                         "https://api.topvisor.com/v2/json/get/positions_2/history")
        self.assertEqual(topvisor.method_url("keywords"),
                         "https://api.topvisor.com/v2/json/get/keywords_2/keywords")
        self.assertEqual(topvisor.method_url("projects"),
                         "https://api.topvisor.com/v2/json/get/projects_2/projects")

    def test_answer_fields_use_qualifiers_in_alphabetical_order(self):
        # date, project_id, region_index — как serp_features_by_check:2026-06-01:123456:2.
        self.assertEqual(topvisor.answer_fields(123456, [{"index": 2}], "2026-06-01"),
                         ["sf_ai_overview_title:2026-06-01:123456:2",
                          "sf_ai_overview_body:2026-06-01:123456:2",
                          "sf_ai_overview_links:2026-06-01:123456:2"])

    def test_engines_exist_for_cite(self):
        self.assertEqual(prompts.engine_key("alice"), "alice")
        self.assertEqual(prompts.engine_key("aioverview"), "aioverview")


class TestHttp(unittest.TestCase):
    def test_post_carries_both_headers(self):
        seen = {}

        class Resp:
            status = 200

            def read(self):
                return b'{"result": []}'

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake_open(req, timeout=30):
            seen.update(method=req.get_method(), url=req.full_url,
                        auth=req.get_header("Authorization"), user=req.get_header("User-id"),
                        body=json.loads(req.data.decode("utf-8")))
            return Resp()

        with mock.patch.object(publish, "_open", side_effect=fake_open):
            status, payload = topvisor._http(topvisor.method_url("projects"), {"limit": 1},
                                             "tok", "42")
        self.assertEqual((status, payload), (200, {"result": []}))
        self.assertEqual(seen["method"], "POST")
        self.assertEqual(seen["auth"], "bearer tok")
        self.assertEqual(seen["user"], "42")
        self.assertEqual(seen["body"], {"limit": 1})

    def test_without_keys_stops_before_the_network(self):
        with mock.patch.object(topvisor, "_http", side_effect=AssertionError("сеть")), \
                mock.patch.object(topvisor, "key", return_value=""), \
                mock.patch.object(topvisor, "user_id", return_value=""):
            with self.assertRaises(SourceError) as caught:
                topvisor.projects()
        self.assertIn("TOPVISOR_API_KEY", str(caught.exception))
        self.assertIn("TOPVISOR_USER_ID", str(caught.exception))

    def test_errors_are_explained(self):
        got = topvisor.projects(call=FakeApi(error_on="get/projects_2/projects"))
        self.assertEqual(got["projects"], [])
        self.assertIn("Ошибка авторизации (1001)", got["stopped"])
        self.assertIn("TOPVISOR_API_KEY", topvisor.explain(401, {}))
        self.assertIn("5", topvisor.explain(429, {}))

    def test_network_error_is_reported_not_raised(self):
        def broken(url, body):
            raise OSError("timed out")
        got = topvisor.positions(PROJECT, call=broken)
        self.assertIn("timed out", got["stopped"])


class TestProjects(unittest.TestCase):
    def test_regions_carry_index_engine_and_key(self):
        got = topvisor.projects(call=FakeApi())
        self.assertEqual(got["stopped"], "")
        project = got["projects"][0]
        self.assertEqual((project["id"], project["name"]), (PROJECT, "Lumenly"))
        self.assertEqual([(r["index"], r["engine"], r["region_key"], r["name"])
                          for r in project["regions"]],
                         [(1, "yandex", "213", "Москва"), (2, "google", "213", "Москва")])

    def test_one_project_is_filtered_by_id(self):
        api = FakeApi()
        topvisor.projects(PROJECT, call=api)
        body = api.seen[0][1]
        self.assertEqual(body["show_searchers_and_regions"], 1)
        self.assertEqual(body["filters"], [{"name": "id", "operator": "EQUALS",
                                            "values": [str(PROJECT)]}])


class TestPositions(Temp):
    def fetch(self, regions=None):
        api = FakeApi()
        got = topvisor.positions(PROJECT, regions, "2026-12-01", "2026-12-20", call=api)
        return api, got

    def test_history_request_follows_the_docs(self):
        api, _got = self.fetch()
        history = [b for u, b in api.seen if u.endswith("positions_2/history")]
        self.assertEqual(len(history), 2)              # две страницы по nextOffset
        body = history[0]
        self.assertEqual(body["project_id"], PROJECT)
        self.assertEqual(body["regions_indexes"], [1, 2])
        self.assertEqual((body["date1"], body["date2"], body["type_range"]),
                         ("2026-12-01", "2026-12-20", 0))
        self.assertEqual(body["positions_fields"], ["position", "relevant_url"])
        self.assertEqual(body["fields"], ["name", "volume:213:0:1", "volume:213:1:3"])
        self.assertEqual(history[1]["offset"], 2)

    def test_rows_per_keyword_region_and_date(self):
        _api, got = self.fetch()
        self.assertEqual(got["stopped"], "")
        self.assertEqual(got["dates"], ["2026-12-10", "2026-12-14"])
        rows = {(r["keyword"], r["topvisor_region_index"], r["date"]): r for r in got["rows"]}
        self.assertEqual(len(rows), 6)
        first = rows[("программа для счетов", "1", "2026-12-14")]
        self.assertEqual((first["position"], first["url"], first["volume"], first["engine"],
                          first["region"]),
                         (4, "https://lumenly.example/invoices/", 1200, "yandex", "Москва"))
        google = rows[("программа для счетов", "2", "2026-12-14")]
        self.assertEqual((google["position"], google["volume"], google["engine"]),
                         (12, 800, "google"))
        # «--» — сайта нет в выдаче: позиции нет, а не позиция 0.
        self.assertIsNone(rows[("выставить счёт онлайн", "1", "2026-12-14")]["position"])

    def test_region_filter(self):
        api, got = self.fetch([2])
        self.assertEqual([r["index"] for r in got["regions"]], [2])
        self.assertEqual(api.seen[1][1]["regions_indexes"], [2])
        _api, bad = self.fetch([9])
        self.assertIn("9", bad["stopped"])
        self.assertEqual(bad["rows"], [])

    def test_csv_is_read_by_the_positions_importer(self):
        _api, got = self.fetch()
        path = self.path("positions.csv")
        topvisor.write_positions(path, got["rows"])
        with open(path, encoding="utf-8") as fh:
            header = next(csv.reader(fh))
        self.assertEqual(header, list(topvisor.POSITION_FIELDS))
        # Трекер узнаётся по шапке, без метки и без имени файла.
        read = trackers.read(path)
        self.assertEqual(read["tracker"], "topvisor")
        self.assertEqual(read["date"], "2026-12-14")
        rows = {r["keyword"]: r for r in read["rows"]}
        # Строки одного ключа сводятся: последняя дата, лучшая позиция по регионам.
        self.assertEqual((rows["программа для счетов"]["position"],
                          rows["программа для счетов"]["volume"]), (4, 1200))
        self.assertIsNone(rows["выставить счёт онлайн"]["position"])
        self.assertEqual(rows["шаблон счёта"]["position"], 2)
        result = trackers.gap(trackers.load([f"topvisor={path}"])["rows"])
        self.assertEqual(result["bands"]["1–3"]["keywords"], 1)
        self.assertEqual(result["bands"]["4–10"]["keywords"], 1)
        self.assertEqual(result["bands"]["absent"]["volume"], 300)


class TestAnswers(Temp):
    def fetch(self):
        api = FakeApi()
        return api, topvisor.answers(PROJECT, None, "2026-12-01", "2026-12-20", call=api)

    def test_latest_check_date_then_ai_fields(self):
        api, got = self.fetch()
        self.assertEqual(got["stopped"], "")
        self.assertEqual(got["date"], "2026-12-14")
        body = api.seen[-1][1]
        self.assertTrue(api.seen[-1][0].endswith("keywords_2/keywords"))
        self.assertEqual(body["project_id"], PROJECT)
        self.assertIn("sf_ai_overview_body:2026-12-14:5046129:1", body["fields"])
        self.assertIn("sf_ai_overview_links:2026-12-14:5046129:2", body["fields"])

    def test_answers_per_engine_without_empty_blocks(self):
        _api, got = self.fetch()
        self.assertEqual(got["keywords"], 2)
        by_engine = {a["engine"]: a for a in got["answers"]}
        self.assertEqual(sorted(by_engine), ["aioverview", "alice"])
        alice = by_engine["alice"]
        self.assertEqual(alice["prompt"], "программа для счетов")
        self.assertEqual(alice["collected_via"], "browser")
        self.assertTrue(alice["text"].startswith("Программы для выставления счетов\n\n"))
        self.assertEqual(alice["urls"], ["https://lumenly.example/invoices/",
                                         "https://keystone.example/"])
        self.assertEqual(by_engine["aioverview"]["text"],
                         "Популярные сервисы: Keystone и Gatehouse.")
        # У второго ключа блока ИИ не было — ответа нет, а не пустой ответ.
        self.assertNotIn("выставить счёт онлайн", [a["prompt"] for a in got["answers"]])

    def test_file_is_read_by_cite_import_answers(self):
        _api, got = self.fetch()
        path = self.path("answers.json")
        topvisor.write_answers(path, got, PROJECT)
        loaded = aeo_import.load(path)
        self.assertEqual(loaded["format"], "indexgap")
        self.assertEqual({a["engine"] for a in loaded["answers"]}, {"alice", "aioverview"})
        self.assertEqual({a["collected_via"] for a in loaded["answers"]}, {"browser"})
        scored = aeo_score.score(loaded["answers"],
                                 prompts.read_prompts(os.path.join(FIX, "prompts.csv")),
                                 prompts.load_brand(os.path.join(FIX, "brand.json")))
        self.assertEqual(scored["unmatched"], [])
        rows = {r["engine"]: r for r in scored["answers"]}
        self.assertEqual(rows["alice"]["id"], "t01")
        self.assertTrue(rows["alice"]["cited_own"])
        self.assertFalse(rows["aioverview"]["cited_own"])

    def test_no_check_dates_stops(self):
        def api(url, body):
            if url.endswith("projects_2/projects"):
                return 200, fixture("projects.json")
            return 200, {"result": {"keywords": [], "existsDates": []}}
        got = topvisor.answers(PROJECT, None, "2026-12-01", "2026-12-20", call=api)
        self.assertIn("2026-12-01", got["stopped"])
        self.assertEqual(got["answers"], [])


class TestCli(Temp):
    def test_dry_run_prints_requests_and_never_calls(self):
        with mock.patch.object(topvisor, "_http", side_effect=AssertionError("сеть")):
            code, out = self.run_cli(["topvisor", "positions", "--project-id", str(PROJECT),
                                      "--regions", "1,2", "--from", "2026-12-01",
                                      "--to", "2026-12-20"],
                                     env={"TOPVISOR_API_KEY": "", "TOPVISOR_USER_ID": ""})
        self.assertEqual(code, 0, out)
        self.assertIn("POST https://api.topvisor.com/v2/json/get/projects_2/projects", out)
        self.assertIn("POST https://api.topvisor.com/v2/json/get/positions_2/history", out)
        self.assertIn("User-Id: <TOPVISOR_USER_ID>", out)
        self.assertIn("Authorization: bearer <TOPVISOR_API_KEY>", out)
        self.assertIn('"regions_indexes": [1, 2]', out)
        self.assertIn("пробный прогон", out)

    def test_dry_run_answers_and_projects(self):
        with mock.patch.object(topvisor, "_http", side_effect=AssertionError("сеть")):
            code, out = self.run_cli(["topvisor", "answers", "--project-id", "7"])
            self.assertEqual(code, 0, out)
            self.assertIn("get/keywords_2/keywords", out)
            self.assertIn("sf_ai_overview_body:<date>:7:<index>", out)
            code, out = self.run_cli(["topvisor", "projects"])
            self.assertEqual(code, 0, out)
            self.assertIn('"show_searchers_and_regions": 1', out)

    def test_positions_and_answers_need_a_project(self):
        code, out = self.run_cli(["topvisor", "positions"])
        self.assertEqual(code, 2)
        self.assertIn("--project-id", out)
        code, out = self.run_cli(["topvisor", "answers", "--project-id", "abc"])
        self.assertEqual(code, 2)
        code, out = self.run_cli(["topvisor", "positions", "--project-id", "1",
                                  "--from", "01.12.2026"])
        self.assertEqual(code, 2)
        self.assertIn("ГГГГ-ММ-ДД", out)
        code, out = self.run_cli(["topvisor", "positions", "--project-id", "1",
                                  "--regions", "москва"])
        self.assertEqual(code, 2)

    def fetch_cli(self, *argv):
        api = FakeApi()
        with mock.patch.object(topvisor, "_http",
                               side_effect=lambda url, body, k, u: api(url, body)):
            return self.run_cli(["topvisor", *argv, "--fetch"],
                                env={"TOPVISOR_API_KEY": "tok-0123456789",
                                     "TOPVISOR_USER_ID": "42"})

    def test_fetch_positions_writes_the_csv(self):
        out_path = self.path("tv.csv")
        code, out = self.fetch_cli("positions", "--project-id", str(PROJECT),
                                   "--from", "2026-12-01", "--to", "2026-12-20",
                                   "--out", out_path)
        self.assertEqual(code, 0, out)
        self.assertIn("строк 6, ключей 3, дат 2", out)
        self.assertIn(f"--positions topvisor={out_path}", out)
        self.assertEqual(trackers.read(out_path)["tracker"], "topvisor")
        code, out = self.run_cli(["plan", "--positions", f"topvisor={out_path}"])
        self.assertEqual(code, 0, out)
        self.assertIn("Позиции трекера", out)

    def test_fetch_answers_writes_the_json(self):
        out_path = self.path("answers.json")
        code, out = self.fetch_cli("answers", "--project-id", str(PROJECT),
                                   "--from", "2026-12-01", "--to", "2026-12-20",
                                   "--out", out_path)
        self.assertEqual(code, 0, out)
        self.assertIn("на 2026-12-14: ключей 2, ответов 2", out)
        self.assertNotIn("tok-0123456789", out)
        with open(out_path, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["collected_via"], "browser")
        self.assertEqual(len(data["answers"]), 2)

    def test_fetch_projects_lists_regions(self):
        code, out = self.fetch_cli("projects")
        self.assertEqual(code, 0, out)
        self.assertIn("5046129  Lumenly", out)
        self.assertIn("регион 1: yandex, Москва (ключ 213", out)

    def test_online_turns_on_fetch(self):
        args = cli.build_parser().parse_args(["topvisor", "projects", "--online"])
        cli._apply_online(args)
        self.assertTrue(args.fetch)


class TestMarkets(Temp):
    """Поисковики и регионы не должны сливаться в одну обманчивую позицию."""

    HEAD = "keyword,position,url,volume,date,engine,region,topvisor_region_index\n"

    def write(self, body):
        path = self.path("topvisor-positions.csv")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(self.HEAD + body)
        return path

    def test_each_market_keeps_its_own_position_and_date(self):
        path = self.write(
            "лампа,,,900,2026-12-20,yandex,Москва,1\n"
            "лампа,11,https://lumenly.example/kz,50,2026-12-21,google,Алматы,7\n"
            "лампа,30,https://lumenly.example/kz,50,2026-12-20,google,Алматы,7\n")
        loaded = trackers.load([path])
        self.assertEqual(loaded["rows"][0]["position"], 11)
        google, yandex = trackers.gap_by_market(loaded["markets"])
        self.assertEqual((google["engine"], google["near"][0]["position"]), ("google", 11))
        self.assertEqual(google["near"][0]["volume"], 50)
        self.assertEqual((yandex["engine"], yandex["date"]), ("yandex", "2026-12-20"))
        self.assertEqual(yandex["absent"][0]["volume"], 900)
        out = "\n".join(trackers.render(loaded, trackers.gap(loaded["rows"])))
        self.assertIn("[google, Алматы (#7)]", out)
        self.assertIn("yandex, Москва (#1): 1–3 — 0", out)
        report = self.path("plan.json")
        code, printed = self.run_cli(["plan", "--positions", path, "--json", report])
        self.assertEqual(code, 0, printed)
        with open(report, encoding="utf-8") as fh:
            self.assertEqual(len(json.load(fh)["positions"]["markets"]), 2)

    def test_wrong_page_ranks_for_an_assigned_keyword(self):
        path = self.write(
            "лампа,5,https://www.lumenly.example/lamps/,900,2026-12-20,yandex,Москва,1\n"
            "лампа,8,https://lumenly.example/blog/lamps,900,2026-12-20,google,Москва,2\n"
            "торшер,3,https://lumenly.example/floor,50,2026-12-20,google,Москва,2\n"
            "бра,,,70,2026-12-20,google,Москва,2\n")
        dataset, report = self.path("keys.csv"), self.path("plan.json")
        with open(dataset, "w", encoding="utf-8") as fh:
            fh.write("keyword,Target URL,source_url\nЛампа,/lamps,https://a.example/x\n"
                     "бра,/wall,\nторшер,,https://a.example/y\n")
        code, out = self.run_cli(["plan", dataset, "--positions", path, "--json-out", report])
        self.assertEqual(code, 0, out)
        with open(report, encoding="utf-8") as fh:
            got = json.load(fh)["positions"]["wrong_page"]
        self.assertEqual(got["checked"], 2)
        self.assertEqual([(w["keyword"], w["expected"], w["market"]) for w in got["wrong"]],
                         [("лампа", "/lamps", "google, Москва (#2)")])
        self.assertIn("1 из 2 позиций", out)
        self.assertIn("назначена: /lamps", out)

    def test_no_page_column_no_comparison(self):
        path = self.write("лампа,5,https://lumenly.example/a,9,2026-12-20,google,Москва,2\n")
        self.assertIsNone(trackers.wrong_page(trackers.load([path]), trackers.assigned_pages(
            [{"keyword": "лампа", "source_url": "https://a.example/x"}], "keyword")))
        # Без датасета адреса взяты из самого трекера: сверка молчит.
        code, out = self.run_cli(["plan", "--positions", path])
        self.assertEqual(code, 0, out)
        self.assertNotIn("назначен", out)

    def test_all_assigned_pages_rank(self):
        self.assertEqual(len(trackers.render_wrong({"checked": 3, "wrong": []})), 1)
        self.assertEqual(trackers.render_wrong({"checked": 0, "wrong": []}), [])

    def test_same_city_twice_is_two_markets(self):
        path = self.write("лампа,5,,,2026-12-20,google,Москва,2\n"
                          "лампа,9,,,2026-12-20,google,Москва,30\n")
        got = trackers.gap_by_market(trackers.load([path])["markets"])
        self.assertEqual([m["region_index"] for m in got], ["2", "30"])

    def test_shallow_check_is_not_called_absent(self):
        path = self.write("лампа,9,,,2026-12-20,google,Москва,2\n"
                          "люстра,,,,2026-12-20,google,Москва,2\n"
                          "лампа,55,,,2026-12-20,yandex,Москва,1\n"
                          "люстра,,,,2026-12-20,yandex,Москва,1\n")
        loaded = trackers.load([path])
        google, yandex = trackers.gap_by_market(loaded["markets"])
        self.assertEqual((google["deepest"], google["shallow"]), (9, True))
        self.assertFalse(yandex["shallow"])
        out = "\n".join(trackers.render(loaded, trackers.gap(loaded["rows"])))
        self.assertEqual(out.count("глубже 9"), 1)

    def test_one_market_is_not_labelled(self):
        loaded = trackers.load([self.write("лампа,5,,10,2026-12-20,yandex,Москва,1\n")])
        self.assertEqual(loaded["markets"], [])
        self.assertNotIn("market", loaded["rows"][0])


class TestLiveShapes(Temp):
    def test_answer_html_becomes_text(self):
        self.assertEqual(
            topvisor.plain_text("Цена <5 и >3.<br><b>• Lumenly:</b> <u>лампы</u> &amp; "
                                "свет\u2060<br><br><br>Итог"),
            "Цена <5 и >3.\n• Lumenly: лампы & свет\n\nИтог")

    def test_regions_without_answers_are_counted(self):
        got = topvisor.answers_by_region({
            "regions": [{"index": 1}, {"index": 2}],
            "answers": [{"source": "topvisor:9:2:2026-12-20"}]})
        self.assertEqual([n for _r, n in got], [0, 1])

    def test_mcp_tools_need_send_for_the_network(self):
        from indexgap import mcp_server
        args = {"project_id": str(PROJECT), "regions": "1", "from": "2026-12-01",
                "to": "2026-12-20"}
        got = mcp_server.call_tool("topvisor_positions", dict(args, fetch=True))
        self.assertTrue(got["isError"])
        got = mcp_server.call_tool("topvisor_positions", args)["structuredContent"]
        self.assertEqual(got["exit_code"], 0)
        self.assertIn("get/positions_2/history", got["log"])
        api = FakeApi()
        with mock.patch.object(topvisor, "_http",
                               side_effect=lambda url, body, k, u: api(url, body)), \
                mock.patch.dict(os.environ, {"TOPVISOR_API_KEY": "tok-0123456789",
                                             "TOPVISOR_USER_ID": "42"}):
            got = mcp_server.call_tool("topvisor_positions",
                                       dict(args, fetch=True, send=True))["structuredContent"]
        self.assertEqual(got["exit_code"], 0, got)
        self.assertIn("topvisor-positions.csv", got["files"])
        self.assertTrue(got["data"])
        self.assertNotIn("tok-0123456789", json.dumps(got))


class TestWindow(unittest.TestCase):
    def test_defaults_and_validation(self):
        import datetime
        today = datetime.date(2026, 12, 21)
        self.assertEqual(topvisor.window(today=today), ("2026-11-21", "2026-12-21"))
        self.assertEqual(topvisor.window("2026-12-01", "2026-12-02"),
                         ("2026-12-01", "2026-12-02"))
        with self.assertRaises(SourceError):
            topvisor.window("2026-12-03", "2026-12-02")
        self.assertEqual(topvisor.region_indexes("1, 2,2"), [1, 2])
        self.assertEqual(topvisor.region_indexes(""), [])


if __name__ == "__main__":
    unittest.main()
