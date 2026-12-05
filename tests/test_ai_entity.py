# -*- coding: utf-8 -*-
"""
2.0, пункты 6 и 7: `cite --provider all` с одной таблицей и `collected_via`,
`indexgap entity` (профили вне сайта и сверка фактов) и `cite --common-crawl`.

Сеть выключена: страницы, Wikidata и индекс Common Crawl подменены.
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

from indexgap import aeo_facts, aeo_import, aeo_score, cite, cli, entity, i18n, prompts
from indexgap.core import SourceError

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixture", "131")
FILL = " ".join(["Invoicing software for small agencies, compared by integrations, support "
                 "and how quickly a two person studio can send the first invoice."] * 8)
NO_KEYS = {var: "" for meta in cite.PROVIDERS.values() for var in meta["env"]}


def run(argv, env=None):
    out = io.StringIO()
    with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", out), \
            mock.patch.dict(os.environ, env or {}):
        try:
            code = cli.main(argv + ["--lang", "ru"] if "--lang" not in argv else argv)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue()


def no_network(url, *a, **kw):
    raise AssertionError(f"пошли в сеть без флага: {url}")


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-133ent-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def brand(self, **extra):
        path = os.path.join(self.dir, "brand.json")
        data = {"brand": "Lumenly", "domain": "lumenly.example",
                "facts": {"founded": 2019, "phone": "+44 20 7946 0123",
                          "address": "1 Mill Lane, Leeds 12345", "prices": ["£29/mo", "£99/mo"]}}
        data.update(extra)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        return path


# ── пункт 6: --provider all, таблица, collected_via ─────────────────────────

class TestProviderAll(Base):
    REPLY = {"output": [{"content": [{"text": "Lumenly and Keystone.", "annotations": [
        {"type": "url_citation", "url": "https://lumenly.example/pricing"}]}]}]}

    def send(self, *extra, env=None):
        out = os.path.join(self.dir, "cite.json")
        with mock.patch.object(cite, "_post", return_value=self.REPLY), \
                mock.patch.object(cite.time, "sleep"):
            code, printed = run(["cite", "--domain", "lumenly.example", "--brand", "Lumenly",
                                 "--prompt", "best invoicing tool", "--prompt", "invoice app",
                                 "--provider", "all", "--runs", "2", "--out", out, *extra],
                                env=dict(NO_KEYS, **(env or {})))
        return code, printed, out

    def test_dry_run_names_the_skipped_providers_in_one_line(self):
        code, printed, _ = self.send(env={"OPENAI_API_KEY": "x"})
        self.assertEqual(code, 0, printed)
        lines = [l for l in printed.splitlines() if l.startswith("Пропущены без ключа")]
        self.assertEqual(len(lines), 1, printed)
        self.assertIn("PERPLEXITY_API_KEY", lines[0])
        self.assertNotIn("ChatGPT", lines[0])
        self.assertIn("Спросим: ChatGPT (API)", printed)
        self.assertIn("пробный прогон", printed)

    def test_all_without_any_key_is_an_error(self):
        code, printed, _ = self.send()
        self.assertEqual(code, 2)
        self.assertIn("Ни одного ключа", printed)

    def test_brave_is_not_part_of_all(self):
        code, printed, _ = self.send(env={"OPENAI_API_KEY": "x", "BRAVE_API_KEY": "b"})
        self.assertEqual(code, 0)
        self.assertNotIn("Brave Search API", printed)

    def test_send_prints_one_table_and_stores_collected_via_everywhere(self):
        code, printed, path = self.send("--send",
                                        env={"OPENAI_API_KEY": "x", "XAI_API_KEY": "y"})
        self.assertEqual(code, 0, printed)
        self.assertIn("провайдер", printed)
        self.assertIn("способ", printed)
        self.assertRegex(printed, r"ChatGPT \(API\)\s+api\s+2\s+4/4 \(100%\)\s+4/4 \(100%\)\s+0")
        data = json.load(open(path, encoding="utf-8"))
        self.assertEqual(data["collected_via"], "api")
        self.assertTrue(all(a["collected_via"] == "api" for a in data["answers"]))
        self.assertTrue(all(r["collected_via"] == "api" for r in data["results"]))
        table = {r["provider"]: r for r in data["summary_table"]}
        self.assertEqual(set(table), {"openai", "xai"})
        self.assertEqual((table["openai"]["prompts"], table["openai"]["runs"],
                          table["openai"]["cited"]), (2, 4, 4))


class TestSummaryTable(unittest.TestCase):
    def test_old_json_without_collected_via_is_api(self):
        old = {"results": [{"provider": "openai", "prompt": "a", "runs": 3, "cited": 1,
                            "brand_mentions": 2, "failed": 0},
                           {"provider": "openai", "prompt": "b", "runs": 3, "cited": 2,
                            "brand_mentions": 0, "failed": 1}]}
        table = cite.summary_table(old)
        self.assertEqual(len(table), 1)
        row = table[0]
        self.assertEqual((row["collected_via"], row["prompts"], row["runs"], row["cited"],
                          row["failed"]), ("api", 2, 6, 3, 1))
        self.assertAlmostEqual(row["cited_share"], 0.5)

    def test_via_is_a_column_not_a_sum(self):
        rows = [{"provider": "openai", "collected_via": v, "runs": 1, "cited": 1}
                for v in ("api", "browser")]
        self.assertEqual([r["collected_via"] for r in cite.summary_table({"results": rows})],
                         ["api", "browser"])

    def test_old_measure_prints_without_summary_table(self):
        out = io.StringIO()
        with mock.patch.object(sys, "stdout", out):
            cli._print_cite_measure({"results": [
                {"provider": "openai", "prompt": "a", "runs": 2, "cited": 1, "failed": 0,
                 "top_competitors": []}], "errors": []})
        self.assertIn("api", out.getvalue())


class TestImportVia(Base):
    def folder(self, name, files):
        root = os.path.join(self.dir, name)
        for rel, text in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        return root

    def vias(self, root):
        return {a["id"]: a["collected_via"] for a in aeo_import.load(root)["answers"]}

    def test_default_is_app_paste(self):
        root = self.folder("answers", {"chatgpt/p01.md": "Lumenly."})
        self.assertEqual(self.vias(root), {"p01": "app_paste"})

    def test_browser_in_the_folder_name(self):
        for name in ("answers-browser", "answers_browser-s2"):
            root = self.folder(name, {"chatgpt/p01.md": "Lumenly."})
            self.assertEqual(self.vias(root), {"p01": "browser"}, name)
        loaded = aeo_import.load(os.path.join(self.dir, "answers_browser-s2"))
        self.assertEqual(loaded["answers"][0]["sample"], 2)

    def test_a_word_containing_browser_does_not_count(self):
        root = self.folder("answers-browsers", {"chatgpt/p01.md": "Lumenly."})
        self.assertEqual(self.vias(root), {"p01": "app_paste"})

    def test_meta_json_says_browser(self):
        root = self.folder("answers", {"chatgpt/p01.md": "Lumenly.",
                                       "meta.json": '{"collected_via": "browser"}'})
        self.assertEqual(self.vias(root), {"p01": "browser"})

    def test_front_matter_wins_over_the_folder(self):
        root = self.folder("answers-browser", {
            "chatgpt/p01.md": "---\ncollected_via: app_paste\n---\nLumenly.",
            "chatgpt/p02.md": "Keystone."})
        self.assertEqual(self.vias(root), {"p01": "app_paste", "p02": "browser"})

    def test_bad_meta_json_is_an_error(self):
        root = self.folder("answers", {"chatgpt/p01.md": "x", "meta.json": '{"collected_via": "fax"}'})
        with self.assertRaises(SourceError):
            aeo_import.load(root)

    def test_cli_shows_the_way_answers_were_collected(self):
        code, out = run(["cite", "--import-answers", os.path.join(FIX, "answers"), "--prompts",
                         os.path.join(FIX, "prompts.csv"), "--brand",
                         os.path.join(FIX, "brand.json"), "--out",
                         os.path.join(self.dir, "scored.json")])
        self.assertEqual(code, 0, out)
        self.assertIn("способ сбора: app_paste", out)


class TestOldJson(Base):
    def write(self, data):
        path = os.path.join(self.dir, "old.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        return path

    def test_old_send_without_the_field_is_api(self):
        path = self.write({"results": [], "answers": [{"engine": "openai", "prompt": "p",
                                                       "text": "Lumenly", "urls": []}]})
        self.assertEqual(aeo_import.load(path)["answers"][0]["collected_via"], "api")

    def test_old_import_takes_its_single_way_from_the_top(self):
        path = self.write({"schema": aeo_score.SCHEMA, "collected_via": ["browser"],
                           "answers": [{"engine": "chatgpt", "id": "p01", "text": "x"}]})
        self.assertEqual(aeo_import.load(path)["answers"][0]["collected_via"], "browser")

    def test_old_import_without_any_way_is_app_paste(self):
        path = self.write({"schema": aeo_score.SCHEMA,
                           "answers": [{"engine": "chatgpt", "id": "p01", "text": "x"}]})
        self.assertEqual(aeo_import.load(path)["answers"][0]["collected_via"], "app_paste")

    def test_kept_lists_survive_a_missing_field(self):
        path = self.write({"schema": aeo_score.SCHEMA, "collected_via": ["app_paste"],
                           "answers": [{"engine": "chatgpt", "id": "p01", "sample": 1,
                                        "recommended": ["Keystone"]}]})
        kept = aeo_score.kept_lists(path)
        self.assertIn(("app_paste", "chatgpt", "p01", 1), kept)

    def test_unknown_way_is_an_error(self):
        path = self.write({"results": [], "answers": [{"engine": "openai", "text": "x",
                                                       "collected_via": "fax"}]})
        with self.assertRaises(SourceError):
            aeo_import.load(path)


# ── пункт 7: indexgap entity ────────────────────────────────────────────────

class TestData(unittest.TestCase):
    def test_source_date_and_the_platforms(self):
        data = entity.load()
        self.assertTrue(data["source"])
        self.assertRegex(data["date"], r"^\d{4}-\d{2}-\d{2}$")
        names = {p["name"] for p in data["profiles"]}
        for name in ("Crunchbase", "LinkedIn", "Wikidata", "G2", "Capterra", "Trustpilot",
                     "Clutch", "App Store", "Google Play", "Google Business Profile",
                     "Apple Business Connect", "Bing Places", "Yandex Business", "2GIS"):
            self.assertIn(name, names)
        groups = {g for g, _ in entity.GROUPS}
        for row in data["profiles"]:
            self.assertIn(row["group"], groups)
            if row.get("note"):
                self.assertIn(row["note"], entity.NOTES)
        self.assertIn("{qid}", data["wikidata"]["entity_url"])
        self.assertTrue(data["common_crawl"]["collinfo"].startswith("https://index.commoncrawl.org/"))

    def test_listings_entries_are_cross_linked_not_duplicated(self):
        from indexgap import listings
        names = {r["name"] for r in listings.load()["listings"]}
        for row in entity.load()["profiles"]:
            if row.get("listings"):
                self.assertIn(row["listings"], names)


class TestBrandJson(Base):
    def test_ids_and_names_both_work_unknown_kept(self):
        path = self.brand(profiles={"Google Business Profile": "https://maps.example/l",
                                    "crunchbase": ["https://cb.example/l"],
                                    "Facebook": "https://fb.example/l"})
        mine = entity.brand_entity(path, entity.load())
        self.assertEqual(mine["profiles"]["google-business"], ["https://maps.example/l"])
        self.assertEqual(mine["profiles"]["crunchbase"], ["https://cb.example/l"])
        self.assertIn("Facebook", mine["profiles"])
        self.assertEqual(mine["facts"]["founded"], ["2019"])
        self.assertEqual(mine["facts"]["website"], ["lumenly.example"])

    def test_bad_shapes_are_errors(self):
        for extra in ({"profiles": ["x"]}, {"facts": ["x"]}, {"facts": {"phone": {"a": 1}}}):
            with self.assertRaises(SourceError, msg=extra):
                entity.brand_entity(self.brand(**extra), entity.load())

    def test_brand_name_only_gives_an_empty_entity(self):
        self.assertEqual(entity.brand_entity("Lumenly", entity.load()),
                         {"facts": {}, "profiles": {}})


class TestPage(unittest.TestCase):
    FACTS = {"founded": ["2019"], "phone": ["+44 20 7946 0123"],
             "address": ["1 Mill Lane, Leeds 12345"], "prices": ["£29/mo"]}

    def setUp(self):
        self.brand = prompts.normalize_brand({"brand": "Lumenly", "domain": "lumenly.example"})

    def check(self, got, facts=None):
        return entity.check_page("https://p.example/x", self.brand,
                                 self.FACTS if facts is None else facts, lambda url: got)

    def facts(self, got):
        return {f: s for f, s, _, _ in self.check(got)["facts"]}

    def test_all_facts_agree(self):
        html = (f"<p>Lumenly. Founded in 2019. Call +44 20 7946 0123. From £29/mo. {FILL}</p>")
        got = self.check({"status": 200, "html": html})
        self.assertEqual(got["status"], "ok")
        self.assertEqual({f: s for f, s, _, _ in got["facts"]},
                         {"founded": "ok", "phone": "ok", "prices": "ok"})

    def test_other_year_phone_and_price_are_mismatches(self):
        html = (f"<p>Lumenly. Founded: 2017. Phone +44 20 7000 1111. Plans £49/mo. {FILL}</p>")
        self.assertEqual(self.facts({"status": 200, "html": html}),
                         {"founded": "mismatch", "phone": "mismatch", "prices": "mismatch"})

    def test_a_fact_the_page_does_not_show_is_not_a_mismatch(self):
        got = self.check({"status": 200, "html": f"<p>Lumenly. {FILL}</p>"})
        self.assertEqual((got["status"], got["facts"]), ("ok", []))

    def test_other_currency_is_not_compared(self):
        html = f"<p>Lumenly. From $49 per month. {FILL}</p>"
        self.assertEqual(self.facts({"status": 200, "html": html}), {})

    def test_jsonld_of_the_profile(self):
        ld = json.dumps({"@type": "Organization", "name": "Lumenly", "foundingDate": "2018-03-01",
                         "telephone": "+44 20 7946 0123",
                         "address": {"@type": "PostalAddress", "postalCode": "99999"}})
        html = (f'<script type="application/ld+json">{ld}</script><p>Lumenly. {FILL}</p>')
        self.assertEqual(self.facts({"status": 200, "html": html}),
                         {"founded": "mismatch", "phone": "ok", "address": "mismatch"})

    def test_tel_link(self):
        html = f'<p>Lumenly. {FILL}</p><a href="tel:+442079460123">call</a>'
        self.assertEqual(self.facts({"status": 200, "html": html}), {"phone": "ok"})

    def test_page_without_the_name_is_a_name_mismatch(self):
        got = self.check({"status": 200, "html": f"<title>Keystone</title><p>{FILL}</p>"})
        self.assertEqual(got["status"], "mismatch")
        self.assertEqual(got["facts"][0][:3], ("name", "mismatch", "Keystone"))

    def test_legal_name_from_facts_counts_as_the_name(self):
        got = self.check({"status": 200, "html": f"<p>Lumenly Software Ltd. {FILL}</p>"},
                         facts={"name": ["Lumenly Software Ltd"]})
        self.assertEqual(got["status"], "ok")

    def test_unreadable_pages_are_never_mismatches(self):
        for got in ({"status": 403, "html": "denied"}, {"status": None, "error": "timeout"},
                    {"status": 200, "html": "<div id='root'></div>"}):
            self.assertEqual(self.check(got)["status"], "?", got)


WIKIDATA = {"entities": {"Q4242": {
    "labels": {"en": {"language": "en", "value": "Lumenly"}},
    "aliases": {"en": [{"language": "en", "value": "Lumenly Invoices"}]},
    "claims": {
        "P571": [{"mainsnak": {"snaktype": "value", "datavalue": {
            "value": {"time": "+2017-00-00T00:00:00Z", "precision": 9}, "type": "time"}}}],
        "P856": [{"mainsnak": {"snaktype": "value", "datavalue": {
            "value": "https://www.lumenly.example/", "type": "string"}}}],
        "P1329": [{"mainsnak": {"snaktype": "value", "datavalue": {
            "value": "+44 20 7946 0123", "type": "string"}}}],
        "P968": [{"mainsnak": {"snaktype": "somevalue"}}],
    }}}}


class TestWikidata(Base):
    def test_qid(self):
        self.assertEqual(entity.qid("https://www.wikidata.org/wiki/Q4242"), "Q4242")
        self.assertEqual(entity.qid("Q7"), "Q7")
        self.assertEqual(entity.qid("lumenly"), "")

    def test_entity_data_is_compared(self):
        asked = []

        def fetch(url):
            asked.append(url)
            return {"status": 200, "html": json.dumps(WIKIDATA)}
        page = entity.check_wikidata("https://www.wikidata.org/wiki/Q4242",
                                     prompts.normalize_brand({"brand": "Lumenly"}),
                                     {"founded": ["2019"], "website": ["lumenly.example"],
                                      "phone": ["020 7946 0123"]}, entity.load(), fetch)
        self.assertEqual(asked, ["https://www.wikidata.org/wiki/Special:EntityData/Q4242.json"])
        self.assertEqual({f: s for f, s, _, _ in page["facts"]},
                         {"name": "ok", "founded": "mismatch", "website": "ok", "phone": "ok"})
        self.assertEqual(page["status"], "mismatch")

    def test_no_qid_is_unread(self):
        page = entity.check_wikidata("lumenly", prompts.normalize_brand({"brand": "Lumenly"}),
                                     {}, entity.load(), no_network)
        self.assertEqual(page["status"], "?")


class TestEntityCommand(Base):
    def test_checklist_without_fetch_touches_nothing(self):
        path = self.brand(profiles={"crunchbase": "https://cb.example/lumenly"})
        with mock.patch.object(aeo_facts, "fetch_page", no_network):
            code, out = run(["entity", "--brand", path])
        self.assertEqual(code, 0, out)
        for name in ("Crunchbase", "Wikidata", "Trustpilot", "Google Play", "2GIS",
                     "Apple Business Connect"):
            self.assertIn(name, out)
        self.assertIn("добавь --fetch", out)
        self.assertIn("indexgap listings", out)
        self.assertIn("[адрес не указан] LinkedIn", out)

    def test_without_profiles_says_what_to_add(self):
        with mock.patch.object(aeo_facts, "fetch_page", no_network):
            code, out = run(["entity", "--brand", "Lumenly", "--fetch"])
        self.assertEqual(code, 0)
        self.assertIn("\"profiles\"", out)
        self.assertIn("нет facts", out)

    def test_fetch_finds_the_mismatch_and_writes_json(self):
        pages = {
            "https://cb.example/lumenly": {"status": 200,
                                           "html": f"<p>Lumenly. Founded 2017. {FILL}</p>"},
            "https://tp.example/lumenly": {"status": 200, "html": f"<p>Lumenly. {FILL}</p>"},
            "https://in.example/lumenly": {"status": 999, "html": ""},
            "https://www.wikidata.org/wiki/Special:EntityData/Q4242.json":
                {"status": 200, "html": json.dumps(WIKIDATA)},
        }
        path = self.brand(profiles={"crunchbase": "https://cb.example/lumenly",
                                    "Trustpilot": "https://tp.example/lumenly",
                                    "linkedin": "https://in.example/lumenly",
                                    "wikidata": "Q4242"})
        out_json = os.path.join(self.dir, "entity.json")
        with mock.patch.object(aeo_facts, "fetch_page", lambda url: pages[url]):
            code, out = run(["entity", "--brand", path, "--fetch", "--out", out_json,
                             "--strict"])
        self.assertEqual(code, 1, out)
        self.assertIn("[расходится] Crunchbase", out)
        self.assertIn("[совпадает] Trustpilot", out)
        self.assertIn("[не прочитано] LinkedIn", out)
        self.assertIn("entity-fact-mismatch", out)
        self.assertIn("Crunchbase, год основания: в профиле «2017», а в brand.json «2019»", out)
        data = json.load(open(out_json, encoding="utf-8"))
        codes = [(f["code"], f["url"]) for f in data["findings"]]
        self.assertIn(("entity-fact-mismatch", "https://cb.example/lumenly"), codes)
        self.assertIn(("entity-fact-mismatch",
                       "https://www.wikidata.org/wiki/Special:EntityData/Q4242.json"), codes)
        self.assertFalse(any("in.example" in u for _, u in codes))

    def test_english_output_has_no_russian(self):
        path = self.brand(profiles={"crunchbase": "https://cb.example/lumenly"})
        pages = {"https://cb.example/lumenly":
                 {"status": 200, "html": f"<p>Lumenly. Founded 2017. {FILL}</p>"}}
        try:
            with mock.patch.object(aeo_facts, "fetch_page", lambda url: pages[url]):
                _, out = run(["entity", "--brand", path, "--fetch", "--lang", "en"])
        finally:
            i18n.set_lang("ru")
        self.assertFalse(re.search(r"[А-Яа-яЁё]", out), out)
        self.assertIn("founding year", out)


# ── пункт 7: cite --common-crawl ────────────────────────────────────────────

COLLINFO = [
    {"id": "CC-MAIN-2026-40", "name": "September 2026 Index",
     "cdx-api": "https://index.commoncrawl.org/CC-MAIN-2026-40-index"},
    {"id": "CC-MAIN-2026-44", "name": "October 2026 Index",
     "cdx-api": "https://index.commoncrawl.org/CC-MAIN-2026-44-index"},
]


def capture(url, status="200"):
    return json.dumps({"urlkey": "example,lumenly)/", "timestamp": "20261012101010",
                       "url": url, "mime": "text/html", "status": status,
                       "digest": "ABC", "length": "1234", "offset": "5678",
                       "filename": "crawl-data/CC-MAIN-2026-44/x.warc.gz"})


class FakeIndex:
    def __init__(self, answers):
        self.answers, self.asked = answers, []

    def __call__(self, url):
        self.asked.append(url)
        if url.endswith("collinfo.json"):
            return {"status": 200, "html": json.dumps(COLLINFO)}
        for needle, got in self.answers.items():
            if needle in url:
                return got
        return {"status": 404, "html": '{"message": "No Captures found"}'}


class TestCommonCrawl(Base):
    def test_query_shape_and_latest_index(self):
        fake = FakeIndex({"url=lumenly.example/": {"status": 200, "html": "\n".join(
            [capture("https://lumenly.example/"), capture("https://lumenly.example/pricing")])}})
        found = entity.common_crawl("lumenly.example", fake)
        self.assertEqual(found["status"], "found")
        self.assertEqual(found["index"], "CC-MAIN-2026-44")
        self.assertEqual(fake.asked[1], "https://index.commoncrawl.org/CC-MAIN-2026-44-index"
                                        "?url=lumenly.example/*&output=json&limit=5")
        self.assertEqual(len(found["captures"]), 2)
        self.assertEqual(entity.common_crawl_issues(found), [])

    def test_absent_after_trying_www(self):
        fake = FakeIndex({})
        found = entity.common_crawl("lumenly.example", fake)
        self.assertEqual(found["status"], "absent")
        self.assertEqual(len(fake.asked), 3)
        self.assertIn("url=www.lumenly.example", fake.asked[2])
        issue = entity.common_crawl_issues(found)[0]
        self.assertEqual(issue[2], "not-in-common-crawl")
        self.assertIn("CC-MAIN-2026-44", issue[3])

    def test_www_host_found(self):
        fake = FakeIndex({"url=www.lumenly.example": {
            "status": 200, "html": capture("https://www.lumenly.example/")}})
        self.assertEqual(entity.common_crawl("lumenly.example", fake)["status"], "found")

    def test_captures_without_200(self):
        fake = FakeIndex({"url=lumenly.example/": {
            "status": 200, "html": capture("https://lumenly.example/", "403")}})
        found = entity.common_crawl("lumenly.example", fake)
        self.assertEqual(found["status"], "no-200")
        self.assertIn("403", entity.common_crawl_issues(found)[0][3])

    def test_server_trouble_is_not_absence(self):
        for got in ({"status": 503, "html": ""}, {"status": None, "error": "timeout"}):
            found = entity.common_crawl("lumenly.example",
                                        FakeIndex({"url=lumenly.example/": got}))
            self.assertEqual(found["status"], "?", got)
            self.assertEqual(entity.common_crawl_issues(found), [])
        found = entity.common_crawl("lumenly.example",
                                    lambda url: {"status": 429, "html": ""})
        self.assertEqual((found["status"], found["index"]), ("?", ""))

    def test_cli(self):
        fake = FakeIndex({})
        with mock.patch.object(aeo_facts, "fetch_page", fake):
            code, out = run(["cite", "--common-crawl", "--domain", "https://lumenly.example/"])
        self.assertEqual(code, 0, out)
        self.assertIn("not-in-common-crawl", out)
        self.assertIn("index.commoncrawl.org", out)

    def test_cli_domain_as_value(self):
        fake = FakeIndex({"url=lumenly.example/": {"status": 200,
                                                      "html": capture("https://lumenly.example/")}})
        with mock.patch.object(aeo_facts, "fetch_page", fake):
            code, out = run(["cite", "--common-crawl", "lumenly.example"])
        self.assertEqual(code, 0, out)
        self.assertNotIn("not-in-common-crawl", out)

    def test_cli_needs_a_domain(self):
        with mock.patch.object(aeo_facts, "fetch_page", no_network):
            code, _ = run(["cite", "--common-crawl"], env={"INDEXGAP_CONFIG": ""})
        self.assertEqual(code, 2)

    def test_other_cite_runs_do_not_query_common_crawl(self):
        with mock.patch.object(aeo_facts, "fetch_page", no_network):
            code, _ = run(["cite", "--domain", "lumenly.example", "--prompt", "x",
                           "--provider", "openai"], env=dict(NO_KEYS, OPENAI_API_KEY="k"))
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
