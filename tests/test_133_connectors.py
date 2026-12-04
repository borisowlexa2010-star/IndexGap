# -*- coding: utf-8 -*-
"""
2.0, коннекторы (MCP) как источники данных.

* `data/connectors.json`: у каждого сервиса статус MCP из списка, команда
  IndexGap, которая читает его выгрузку, и проверка «что сверено и как»;
  у неофициальных серверов — предупреждение о ключе и ревью кода.
* `integrations` показывает блок «Коннекторы (MCP)», `--json` кладёт его в
  JSON, `--connectors` печатает только его — без сети и без ключей.
* Ответ SERP API DataForSEO (Google Organic, items с type organic и
  ai_overview) читается `ctr-gap --serp`; непонятный JSON DataForSEO — ошибка
  с перечнем найденных полей, а не тихий ноль.
"""

import csv
import datetime
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода и запрещает сеть
from helpers import run
from indexgap import connectors, gsc, i18n, mcp_server
from indexgap.core import SourceError

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://lumenly.example"


def dfs_response(results, status=20000):
    """Ответ SERP API в форме из документации DataForSEO (live/advanced)."""
    return {"version": "0.1.20261201", "status_code": 20000, "status_message": "Ok.",
            "tasks_count": 1, "tasks_error": 0,
            "tasks": [{"id": "12040000-0000-0066-0000-000000000001", "status_code": status,
                       "status_message": "Ok." if status == 20000 else "Task Not Found.",
                       "path": ["v3", "serp", "google", "organic", "live", "advanced"],
                       "data": {"api": "serp", "function": "live", "se": "google",
                                "se_type": "organic"},
                       "result": results if status == 20000 else None}]}


def dfs_result(keyword, types, item_types=None):
    items = []
    for n, kind in enumerate(types, 1):
        item = {"type": kind, "rank_group": n, "rank_absolute": n, "page": 1,
                "position": "left", "xpath": "/html[1]/body[1]"}
        if kind == "organic":
            item.update(domain="lumenly.example", url=f"{SITE}/p{n}/", title="Lumenly")
        items.append(item)
    return {"keyword": keyword, "type": "organic", "se_domain": "google.com",
            "location_code": 2840, "language_code": "en", "check_url": "https://www.google.com/",
            "datetime": "2026-12-01 10:00:00 +00:00", "spell": None,
            "item_types": item_types if item_types is not None else list(dict.fromkeys(types)),
            "se_results_count": 100, "items_count": len(items), "items": items}


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-133conn-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def path(self, name):
        return os.path.join(self.dir, name)

    def write_json(self, name, data):
        path = self.path(name)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        return path


class TestRegistry(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(ROOT, "indexgap", "data", "connectors.json"), encoding="utf-8") as fh:
            self.raw = json.load(fh)
        self.items = {c["id"]: c for c in self.raw["connectors"]}

    def test_source_and_date(self):
        self.assertTrue(self.raw["source"])
        datetime.date.fromisoformat(self.raw["date"])

    def test_every_service_of_the_task_is_listed(self):
        for name in ("ahrefs", "dataforseo", "brave", "brightdata", "crunchbase", "cloudflare",
                     "topvisor", "bing-webmaster", "openai", "gemini", "xai", "perplexity",
                     "semrush", "similarweb", "serpstat", "seranking", "sistrix", "spyfu",
                     "keys-so"):
            self.assertIn(name, self.items)

    def test_fields_and_statuses(self):
        for c in self.raw["connectors"]:
            self.assertIn(c["mcp"], connectors.MCP_STATUSES, c["id"])
            for field in ("connect", "verified"):
                self.assertTrue(c[field]["ru"] and c[field]["en"], (c["id"], field))
            for feed in c["feeds"]:
                self.assertIn(feed["step"], connectors.STEPS, c["id"])
                self.assertTrue(feed["command"].startswith("indexgap "), c["id"])
                self.assertTrue(feed["format"]["ru"] and feed["format"]["en"])
            # Ни коннектора без пути в IndexGap и без объяснения, почему пути нет.
            self.assertTrue(c["feeds"] or c["pending"], c["id"])

    def test_unofficial_servers_carry_a_safety_note(self):
        for c in self.raw["connectors"]:
            if c["mcp"] == "unofficial":
                self.assertIn("IndexGap", c["safety"]["en"], c["id"])
                self.assertIn("code", c["safety"]["en"], c["id"])

    def test_known_facts(self):
        self.assertEqual(self.items["dataforseo"]["mcp_url"], "https://mcp.dataforseo.com/mcp")
        self.assertEqual(self.items["cloudflare"]["mcp_url"], "https://mcp.cloudflare.com/mcp")
        self.assertEqual(self.items["topvisor"]["mcp"], "unofficial")
        self.assertEqual(self.items["bing-webmaster"]["mcp"], "unofficial")
        self.assertIn("bing pull", self.items["bing-webmaster"]["connect"]["en"])
        for name in ("openai", "gemini", "xai"):
            self.assertEqual(self.items[name]["mcp"], "none")
        self.assertIn("indexgap ctr-gap --serp", [f["command"] for f in self.items["dataforseo"]["feeds"]])
        # Импорт позиций Topvisor не сделан, и это сказано.
        self.assertIn("positions", self.items["topvisor"]["pending"]["en"])

    def test_urls_are_https_vendor_addresses(self):
        for c in self.raw["connectors"]:
            if c["mcp_url"]:
                self.assertTrue(c["mcp_url"].startswith("https://"), c["id"])

    def test_entries_pick_the_language_and_steps(self):
        items = connectors.entries()
        self.assertTrue(all(isinstance(i["connect"], str) for i in items))
        steps = connectors.by_step(items)
        self.assertIn("DataForSEO", steps["serp"])
        self.assertIn("Crunchbase", steps["entity"])
        self.assertIn("Cloudflare", steps["crawlers"])

    def test_broken_registry_is_empty(self):
        missing = os.path.join(ROOT, "tests", "no-such-connectors.json")
        self.assertEqual(connectors.entries(connectors.load_registry(missing)), [])

    def test_unknown_status_becomes_unknown(self):
        items = connectors.entries({"connectors": [{"id": "x", "mcp": "maybe", "feeds": []}]})
        self.assertEqual(items[0]["mcp"], "unknown")


class TestCli(unittest.TestCase):
    def test_connectors_only(self):
        code, out = run("integrations", "--connectors")
        self.assertEqual(code, 0)
        self.assertIn("Коннекторы (MCP)", out)
        self.assertIn("https://mcp.dataforseo.com/mcp", out)
        self.assertIn("осторожно:", out)
        # Только таблица: строк про ключи нет.
        self.assertNotIn("Подключено:", out)

    def test_connectors_json(self):
        code, out = run("integrations", "--connectors", "--json")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertIn("connectors", data)
        self.assertIn("serp", data["steps"])
        self.assertNotIn("integrations", data)

    def test_list_has_the_block(self):
        code, out = run("integrations")
        self.assertEqual(code, 0)
        self.assertIn("Коннекторы (MCP) — данные для шагов IndexGap", out)
        self.assertIn("indexgap integrations --connectors", out)

    def test_json_has_the_block(self):
        code, out = run("integrations", "--json")
        data = json.loads(out)
        self.assertIn("integrations", data)
        self.assertIn("DataForSEO", data["connectors"]["steps"]["serp"])

    def test_english_has_no_cyrillic(self):
        try:
            code, out = run("--lang", "en", "integrations", "--connectors")
        finally:
            os.environ["INDEXGAP_LANG"] = "ru"
            i18n.set_lang("ru")
        self.assertEqual(code, 0)
        self.assertIn("Connectors (MCP)", out)
        self.assertIn("sign in with OAuth", out)
        self.assertIsNone(re.search(r"[А-Яа-яЁё]", out), out)

    def test_mcp_tool_takes_connectors(self):
        tool = next(t for t in mcp_server.tool_definitions() if t["name"] == "integrations")
        self.assertIn("connectors", tool["inputSchema"]["properties"])


class TestDataForSEO(Base):
    def test_full_response(self):
        path = self.write_json("serp.json", dfs_response([
            dfs_result("lumenly query 3", ["ai_overview", "organic", "organic"]),
            dfs_result("lumenly query 4", ["organic", "organic"])]))
        serp = gsc.load([path])["serp"]
        self.assertTrue(serp["lumenly query 3"])
        self.assertFalse(serp["lumenly query 4"])

    def test_tasks_list_and_bare_results(self):
        tasks = dfs_response([dfs_result("Lumenly  Query 5", ["organic", "ai_overview"])])["tasks"]
        self.assertTrue(gsc.load([self.write_json("t.json", tasks)])["serp"]["lumenly query 5"])
        bare = [dfs_result("lumenly query 6", ["organic"])]
        self.assertFalse(gsc.load([self.write_json("r.json", bare)])["serp"]["lumenly query 6"])

    def test_item_types_when_items_are_empty(self):
        result = dfs_result("lumenly query 7", [], item_types=["ai_overview"])
        serp = gsc.load([self.write_json("s.json", dfs_response([result]))])["serp"]
        self.assertTrue(serp["lumenly query 7"])

    def test_failed_task_is_a_clear_error(self):
        path = self.write_json("bad.json", dfs_response([], status=40400))
        with self.assertRaises(SourceError) as caught:
            gsc.load([path])
        self.assertIn("40400", str(caught.exception))

    def test_unknown_fields_are_named(self):
        data = dfs_response([{"keyword": "", "se_domain": "google.com", "rankings": []}])
        with self.assertRaises(SourceError) as caught:
            gsc.load([self.write_json("odd.json", data)])
        self.assertIn("rankings", str(caught.exception))
        self.assertIn("items[].type", str(caught.exception))

    def test_other_json_is_not_taken_for_dataforseo(self):
        self.assertFalse(connectors.looks_like_dataforseo({"keywords": [{"keyword": "x"}]}))
        self.assertFalse(connectors.looks_like_dataforseo([{"keyword": "x", "items": []}]))

    def test_ctr_gap_marks_aio_from_dataforseo(self):
        api = self.path("api.csv")
        curve = {1: 0.30, 2: 0.15, 3: 0.10, 4: 0.06, 5: 0.06}
        with open(api, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["date", "page", "query", "clicks", "impressions", "ctr", "position"])
            for d in range(10):
                day = datetime.date(2026, 10, 1) + datetime.timedelta(days=d)
                for i in range(30):
                    pos = 1 + i % 10
                    ctr = 0.0 if i == 3 else curve.get(pos, 0.03)
                    w.writerow([day.isoformat(), f"{SITE}/p{i}/", f"lumenly query {i}",
                                round(20 * ctr), 20, f"{ctr * 100:.1f}%", pos])
        serp = self.write_json("serp.json", dfs_response([
            dfs_result("lumenly query 3", ["organic", "ai_overview"])]))
        cwd = os.getcwd()
        os.chdir(self.dir)
        self.addCleanup(os.chdir, cwd)
        code, out = run("ctr-gap", api, "--serp", serp, "--targets", "")
        self.assertEqual(code, 0, out)
        self.assertIn("[aio-present]", out)
        self.assertNotIn("[ctr-below-curve]", out)


class TestSkillsAndDocs(unittest.TestCase):
    def test_skills_have_the_section_in_both_languages(self):
        for name in ("indexgap-publish", "indexgap-cite", "indexgap-engines", "indexgap-plan"):
            base = os.path.join(ROOT, "indexgap", "skills", name)
            with open(os.path.join(base, "SKILL.md"), encoding="utf-8") as fh:
                self.assertIn("## Если есть коннекторы", fh.read(), name)
            with open(os.path.join(base, "SKILL.en.md"), encoding="utf-8") as fh:
                text = fh.read()
            self.assertIn("## If you have connectors", text, name)
            self.assertIn("never scrape", text.lower(), name)

    def test_readmes_mention_connectors(self):
        for name in ("README.md", "README.ru.md"):
            with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
                self.assertIn("integrations --connectors", fh.read(), name)


if __name__ == "__main__":
    unittest.main()
