# -*- coding: utf-8 -*-
"""
2.0 «Engines»: один реестр индексов и покрытие проекта по нему.

* `indexgap/data/engines_map.json` — индексы, интерфейсы, боты, рычаги, замер;
  `markets` берёт из него названия индексов и таблицу поверхностей.
* `indexgap engines` — зелёный/жёлтый/красный по фактам прогона, находки
  `index-uncovered` и `no-measure`; `--portfolio`; колонка в `portfolio`.
* Новые рынки JP, KR, CZ, FR, DE, VN.
* Скилл `indexgap-engines`.
"""

import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401
import nonetwork  # noqa: F401  — запрещает тестам выход в сеть
from helpers import needs_repo_files, run
import helpers

from indexgap import (checks, crawlers, engines_map, i18n, markets, portfolio, refdata,
                      repair, report)
from indexgap.core import SourceError

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://lumenly.example"
INDEXES = ("google", "bing", "brave", "perplexity", "xai", "apple", "meta", "yandex",
           "naver", "seznam", "staan", "baidu")


def page(title):
    return helpers.page(title, 200)


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-133en-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.addCleanup(i18n.set_lang, "ru")

    def path(self, *parts):
        return os.path.join(self.dir, *parts)

    def write(self, rel, text):
        target = self.path(rel)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(text if isinstance(text, str) else json.dumps(text))
        return target

    def doctor_json(self, **extra):
        data = {"site": SITE, "funnel": {"steps": []}, "issues": []}
        data.update(extra)
        return self.write("doctor.json", data)

    def cite_json(self, providers):
        return self.write("cite.json", {"domain": "lumenly.example", "providers": providers,
                                        "results": [{"provider": p, "urls": [SITE + "/"]}
                                                    for p in providers]})


def full_evidence(index="bing", bot="bingbot", provider="openai"):
    ev = engines_map.empty_evidence()
    ev["connected"].add(index)
    ev["robots"] = {"found": True, "rules": {}, "sitemaps": []}
    ev["visits_known"] = True
    ev["visits"][index] = 3
    ev["measured"].add(provider)
    return ev


class TestRegistry(unittest.TestCase):
    def test_source_date_and_every_index(self):
        data = refdata.load("engines_map.json")
        self.assertTrue(data["source"])
        self.assertRegex(data["date"], r"^\d{4}-\d{2}")
        for index in INDEXES:
            self.assertIn(index, data["indexes"], index)

    def test_interfaces_point_at_known_indexes(self):
        known = set(engines_map.indexes())
        for row in engines_map.interfaces():
            self.assertTrue(row["index"] in known or row["index"] == "", row)
            self.assertIn(row["measure"], ("api", "export", "logs", "none"))
            self.assertTrue(row["lever"] or not row["index"] or row["index"] in ("mailru",))

    def test_interface_fields_from_the_spec(self):
        chatgpt = [r for r in engines_map.interfaces() if r["interface"] == "ChatGPT"][0]
        self.assertEqual(chatgpt["index"], "bing")
        self.assertTrue(chatgpt["partial"])
        self.assertIn("OAI-SearchBot", chatgpt["bot_ua"])
        self.assertEqual(chatgpt["measure"], "api")
        self.assertIn("indexnow", chatgpt["lever"])
        self.assertIn("WW", chatgpt["markets"])

    def test_every_listed_bot_names_its_source(self):
        for index in engines_map.indexes():
            info = engines_map.index_info(index)
            if info["bots"]:
                self.assertTrue(info.get("source_url", "").startswith("https://"), index)
            if index in ("brave", "xai", "staan"):
                self.assertTrue(info["bots_note"], index)

    def test_bot_to_index(self):
        self.assertEqual(engines_map.index_of_bot("bingbot"), "bing")
        self.assertEqual(engines_map.index_of_bot("Yeti"), "naver")
        self.assertEqual(engines_map.index_of_bot("SeznamBot"), "seznam")
        self.assertEqual(engines_map.index_of_bot("PerplexityBot"), "perplexity")
        self.assertEqual(engines_map.index_of_bot("NoSuchBot"), "")

    def test_bots_index_field_wins(self):
        bots = crawlers.BOTS + (("grokbot", "GrokBot", "xAI", crawlers.AI_SEARCH, "xai"),
                                {"name": "Qwantbot", "index": "staan"})
        with mock.patch.object(crawlers, "BOTS", bots):
            self.assertEqual(engines_map.index_of_bot("GrokBot"), "xai")
            self.assertIn("GrokBot", engines_map.bots_of("xai"))
            self.assertIn("Qwantbot", engines_map.bots_of("staan"))

    def test_markets_reads_titles_and_surfaces_from_the_registry(self):
        self.assertEqual(markets.index_info("yandex")["console"], "Яндекс Вебмастер")
        groups = {g["index"]: [s["surface"] for s in g["surfaces"]] for g in markets.surfaces()}
        self.assertIn("Naver", groups["naver"])
        self.assertIn("Grok", groups["xai"])
        # Индекс Le Chat не опубликован — в таблице поверхностей его нет.
        self.assertFalse(any("Le Chat" in names for names in groups.values()))
        self.assertNotIn("indexes", markets.data())


class TestNewMarkets(unittest.TestCase):
    def shares(self, code):
        return {i["index"]: i["share"] for i in markets.country(code)["indexes"]}

    def test_japan_yahoo_counts_toward_google(self):
        jp = markets.country("JP")
        self.assertTrue(jp["approx"])
        self.assertEqual(jp["date"], "2026-10")
        self.assertAlmostEqual(self.shares("JP")["google"], 59.58 + 6.57)
        rows = {r["index"]: r for r in markets.consoles(["JP"])}
        self.assertTrue(rows["bing"]["required"])

    def test_korea_naver_czech_seznam(self):
        self.assertGreater(self.shares("KR")["naver"], 40)
        self.assertGreater(self.shares("CZ")["seznam"], 10)
        self.assertTrue({r["index"]: r for r in markets.consoles(["KR"])}["naver"]["required"])

    def test_france_germany_staan_vietnam_china(self):
        self.assertIn("staan", self.shares("FR"))
        self.assertIn("DE", markets.known())
        vn = self.shares("VN")
        self.assertGreater(vn["google"], 90)
        self.assertEqual(max(vn, key=vn.get), "google")
        self.assertEqual(max(self.shares("CN"), key=self.shares("CN").get), "baidu")

    def test_every_new_country_names_month_and_note(self):
        for code in ("JP", "KR", "CZ", "FR", "DE", "VN"):
            c = markets.country(code)
            self.assertRegex(c["date"], r"^\d{4}-\d{2}$", code)
            self.assertTrue(c["note"], code)


class TestAssess(unittest.TestCase):
    def test_green_when_every_fact_holds(self):
        row = engines_map.assess("bing", full_evidence())
        self.assertEqual(row["status"], "green")
        self.assertEqual(row["missing"], [])

    def test_red_without_facts(self):
        row = engines_map.assess("bing", engines_map.empty_evidence())
        self.assertEqual(row["status"], "red")
        self.assertIsNone(row["facts"]["robots"])

    def test_amber_in_between(self):
        ev = full_evidence()
        ev["connected"].clear()
        row = engines_map.assess("bing", ev)
        self.assertEqual(row["status"], "amber")
        self.assertEqual(row["missing"], ["console"])
        self.assertIn("--indexed bing=", engines_map._todo(row))

    def test_robots_closing_the_main_bot_is_red(self):
        ev = full_evidence()
        ev["robots"] = {"found": True, "sitemaps": [],
                        "rules": {"bingbot": {"disallow": ["/"], "allow": []}}}
        row = engines_map.assess("bing", ev)
        self.assertEqual(row["status"], "red")
        self.assertIn("bingbot", engines_map._todo(row))

    def test_cdn_block_is_red(self):
        ev = full_evidence()
        ev["blocked_bots"].add("bingbot")
        row = engines_map.assess("bing", ev)
        self.assertEqual(row["status"], "red")
        self.assertEqual(row["blocked_bots"], ["bingbot"])

    def test_index_with_nothing_to_check_is_amber(self):
        self.assertEqual(engines_map.assess("staan", engines_map.empty_evidence())["status"],
                         "amber")


class TestCoverage(unittest.TestCase):
    def test_relevant_indexes_follow_markets(self):
        names = [r["index"] for r in engines_map.relevant([])]
        self.assertIn("google", names)
        self.assertNotIn("yandex", names)
        names = [r["index"] for r in engines_map.relevant(["KR", "CZ"])]
        self.assertIn("naver", names)
        self.assertIn("seznam", names)

    def test_findings(self):
        result = engines_map.coverage(["CZ"], engines_map.empty_evidence())
        uncovered = [i for i in result["issues"] if i[2] == "index-uncovered"]
        levels = {i[3].split()[1]: i[0] for i in uncovered}
        self.assertEqual(levels["Google"], "warning")
        self.assertEqual(levels["Seznam"], "warning")      # 13,5% в Чехии
        measure = [i for i in result["issues"] if i[2] == "no-measure"]
        self.assertEqual(len(measure), 1)
        self.assertEqual(measure[0][0], "info")
        self.assertEqual(result["green"], 0)
        self.assertEqual(result["total"], len(result["indexes"]))

    def test_small_regional_index_is_info(self):
        ev = engines_map.empty_evidence()
        result = engines_map.coverage(["FR"], ev)
        self.assertFalse([i for i in result["issues"]
                          if i[2] == "index-uncovered" and "Staan" in i[3]])
        ev["robots"] = {"found": True, "sitemaps": [],
                        "rules": {"yandexbot": {"disallow": ["/"], "allow": []}}}
        result = engines_map.coverage(["TR"], ev)
        yandex = [i for i in result["issues"] if i[2] == "index-uncovered" and "Яндекс" in i[3]]
        self.assertEqual(yandex[0][0], "warning")

    def test_findings_promise_nothing(self):
        result = engines_map.coverage(["RU"], engines_map.empty_evidence())
        for issue in result["issues"]:
            self.assertNotRegex(issue[3].lower(), r"гарант|позици[яи] вырас|трафик вырас")

    def test_findings_are_registered(self):
        for code in ("index-uncovered", "no-measure"):
            self.assertIn(code, checks.CODE_WEIGHT)
            self.assertIn(code, report.CODE_HELP)
            self.assertIn(code, repair.FIX)
            self.assertIn(code, repair.SITE_LEVEL)


class TestEvidence(Base):
    def test_visits_list_and_rows_object(self):
        rows = [{"date": "2026-11-02", "bot": "bingbot", "url": SITE + "/", "status": 200},
                {"date": "2026-11-02", "bot": "Yeti", "index": "naver", "url": "/", "status": 403}]
        for payload in (rows, {"rows": rows}):
            ev = engines_map.empty_evidence()
            engines_map.add_visits(ev, self.write("v.json", payload))
            self.assertEqual(ev["visits"], {"bing": 1})
            self.assertEqual(ev["refused"], {"naver": 1})

    def test_bad_visits_are_an_error(self):
        for payload in ({"x": 1}, [{"url": "/"}], [{"bot": "bingbot", "status": "ok"}]):
            with self.assertRaises(SourceError):
                engines_map.read_visits(self.write("bad.json", payload))
        with self.assertRaises(SourceError):
            engines_map.read_visits(self.path("missing.json"))

    def test_doctor_json(self):
        path = self.doctor_json(
            markets={"markets": ["KZ"], "consoles": [{"index": "yandex", "connected": True}],
                     "google": {"index": "google", "connected": False}},
            ai_crawlers={"bots": [{"name": "PerplexityBot", "pages": 4, "forbidden": 0},
                                  {"name": "bingbot", "pages": 0, "forbidden": 9}]},
            bot_probe={"blocked": ["ClaudeBot"]},
            issues=[{"level": "warning", "url": "/", "code": "bot-blocked-cdn",
                     "message": "CDN отказывает bingbot"}])
        ev = engines_map.empty_evidence()
        engines_map.add_doctor(ev, path)
        self.assertEqual(ev["connected"], {"yandex"})
        self.assertEqual(ev["visits"], {"perplexity": 4})
        self.assertEqual(ev["refused"], {"bing": 9})
        self.assertIn("bingbot", ev["blocked_bots"])
        self.assertIn("claudebot", ev["blocked_bots"])

    def test_not_a_doctor_json(self):
        with self.assertRaises(SourceError):
            engines_map.add_doctor(engines_map.empty_evidence(), self.write("x.json", {"a": 1}))

    def test_cite_json(self):
        ev = engines_map.empty_evidence()
        engines_map.add_cite(ev, self.cite_json(["perplexity"]))
        self.assertIn("perplexity", ev["measured"])
        self.assertTrue(engines_map.assess("perplexity", ev)["facts"]["measure"])

    def test_raw_logs(self):
        log = self.write("access.log",
                         '66.249.66.1 - - [02/Nov/2026:10:00:00 +0000] "GET /a/ HTTP/1.1" 200 '
                         '512 "-" "Mozilla/5.0 (compatible; bingbot/2.0; '
                         '+http://www.bing.com/bingbot.htm)"\n')
        ev = engines_map.empty_evidence()
        engines_map.add_logs(ev, [log], site=SITE)
        self.assertTrue(ev["visits_known"])
        self.assertEqual(ev["visits"], {"bing": 1})


class TestCommand(Base):
    def project(self):
        for name in ("a", "b"):
            self.write(f"site/{name}/index.html", page(name))
        self.write("site/index.html", page("главная"))
        self.write("site/robots.txt", "User-agent: *\nAllow: /\n")
        self.write("indexgap.json", {"site": SITE, "pages": "site", "markets": ["KR"]})

    def in_dir(self, *argv):
        cwd = os.getcwd()
        os.chdir(self.dir)
        try:
            return run(*argv)
        finally:
            os.chdir(cwd)

    def test_engines_from_config(self):
        self.project()
        code, out = self.in_dir("engines", "--visits", self.write("v.json", [
            {"date": "2026-11-02", "bot": "Yeti", "url": "/", "status": 200}]))
        self.assertEqual(code, 0)
        self.assertIn("рынки: KR", out)
        self.assertIn("Naver", out)
        self.assertRegex(out, r"Naver\s+жёлтый\s+-выгрузка консоли; \+бот пускается robots.txt; "
                              r"\+бот в логах")
        self.assertIn("index-uncovered", out)
        self.assertIn("→ подключить Naver Search Advisor", out)

    def test_strict_fails_on_red(self):
        self.project()
        code, _ = self.in_dir("engines", "--strict")
        self.assertEqual(code, 1)

    def test_no_facts_note(self):
        code, out = run("engines", "--countries", "US", "--config", self.path("none.json"))
        self.assertEqual(code, 0)
        self.assertIn("Фактов в прогоне нет", out)

    def test_json(self):
        self.project()
        code, out = self.in_dir("engines", "--json", "--cite", self.cite_json(["openai"]))
        self.assertEqual(code, 0)
        data = json.loads(out)
        project = data["projects"][0]
        bing = [r for r in project["indexes"] if r["index"] == "bing"][0]
        self.assertTrue(bing["facts"]["measure"])
        self.assertIn("ChatGPT", bing["interfaces"])
        self.assertIn(project["issues"][0]["code"], ("index-uncovered", "no-measure"))
        self.assertEqual(data["date"], refdata.load("engines_map.json")["date"])

    def test_english(self):
        self.project()
        code, out = self.in_dir("engines", "--lang", "en")
        self.assertEqual(code, 0)
        self.assertIn("Project indexes", out)
        self.assertNotRegex(out, r"[А-Яа-яЁё]")

    def test_markets_prints_country_note(self):
        code, out = run("markets", "--countries", "JP")
        self.assertEqual(code, 0)
        self.assertIn("~ Yahoo! JAPAN", out)


class TestPortfolio(Base):
    def portfolio(self, **extra):
        for name in ("a", "b"):
            self.write(f"one/{name}/index.html", page(name))
        self.write("one/index.html", page("главная"))
        self.write("one/robots.txt", "User-agent: *\nAllow: /\n")
        spec = {"name": "one", "root": "one", "site": SITE}
        spec.update(extra)
        return self.write("portfolio.json", {"projects": [spec]})

    def test_column_and_findings_with_facts(self):
        path = self.portfolio(cite="cite.json", markets=["CZ"])
        self.cite_json(["perplexity"])
        spec = portfolio.read_portfolio(path)[0]
        self.assertEqual(spec["cite"], [self.path("cite.json")])
        result = portfolio.run_one(spec)
        self.assertEqual(result["error"], "")
        self.assertEqual(result["indexes"]["total"], 8)
        codes = {i[2] for i in result["issues"]}
        self.assertIn("index-uncovered", codes)
        code, out = run("portfolio", path, "--out", self.path("p.html"))
        self.assertEqual(code, 0)
        self.assertRegex(out, r"индексы \d+/8")
        with open(self.path("p.html"), encoding="utf-8") as fh:
            self.assertIn("индексы зелёные/всего", fh.read())
        with open(self.path("p.json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["projects"][0]["indexes"]["total"], 8)

    def test_no_findings_without_facts(self):
        result = portfolio.run_one(portfolio.read_portfolio(self.portfolio())[0])
        self.assertIn("indexes", result)
        self.assertFalse({"index-uncovered", "no-measure"} & {i[2] for i in result["issues"]})

    def test_bad_evidence_field(self):
        with self.assertRaises(SourceError):
            portfolio.read_portfolio(self.portfolio(doctor=5))

    def test_engines_portfolio(self):
        path = self.portfolio(markets=["KR"])
        code, out = run("engines", "--portfolio", path)
        self.assertEqual(code, 0)
        self.assertIn("Индексы проекта one", out)
        self.assertIn("Naver", out)

    def test_engines_portfolio_reports_a_broken_project(self):
        path = self.portfolio(doctor="missing.json")
        code, out = run("engines", "--portfolio", path)
        self.assertEqual(code, 0)
        self.assertIn("✗ one", out)


class TestSkillAndDocs(unittest.TestCase):
    def test_skill_in_both_places(self):
        for rel in ("indexgap/skills/indexgap-engines/SKILL.md",
                    "indexgap/skills/indexgap-engines/SKILL.en.md",
                    "skills/indexgap-engines/SKILL.md"):
            with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
                self.assertIn("name: indexgap-engines", fh.read(), rel)

    @needs_repo_files("docs")
    def test_pages_exist(self):
        for rel in ("docs/checks/index-uncovered.html", "docs/checks/no-measure.html",
                    "docs/commands/engines.html"):
            self.assertTrue(os.path.exists(os.path.join(ROOT, rel)), rel)
        with open(os.path.join(ROOT, "docs/commands/engines.html"), encoding="utf-8") as fh:
            self.assertIn("--visits", fh.read())


if __name__ == "__main__":
    unittest.main()
