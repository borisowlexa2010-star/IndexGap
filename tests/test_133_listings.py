# -*- coding: utf-8 -*-
"""
1.33, `indexgap listings`: чек-лист каталогов из `data/listings.json`.

* Группы: SaaS-каталоги, обзорные площадки, MCP, платформы для статей; у каждой
  строки — атрибут ссылки и дата проверки. Smithery не предлагается.
* Предупреждение: больше 10–20 каталогов на домен не нужно.
* `--fetch` скачивает только адреса из `listings` в brand.json и ищет на них
  бренд и домен. Нечитаемая страница — «не прочитано», а не «нет».
"""

import csv
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода
from helpers import run
from indexgap import aeo_facts, i18n, listings
from indexgap import prompts as P

FILL = " ".join(["Tools for documentation teams compared by price, integrations, "
                 "support quality and how fast a small team can publish."] * 8)


def no_network(url, *a, **kw):
    raise AssertionError(f"listings пошёл в сеть без --fetch: {url}")


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-133list-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def brand(self, **extra):
        path = os.path.join(self.dir, "brand.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"brand": "Lumenly", "domain": "lumenly.example",
                       "competitors": {"Keystone": "keystone.example"}, **extra}, fh)
        return path


class TestData(unittest.TestCase):
    def setUp(self):
        self.data = listings.load()

    def test_source_and_date(self):
        self.assertTrue(self.data["source"])
        self.assertRegex(self.data["date"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertEqual(self.data["enough"], [10, 20])

    def test_every_row_is_well_formed(self):
        groups = {g for g, _ in listings.GROUPS}
        for row in self.data["listings"]:
            self.assertIn(row["group"], groups, row)
            self.assertIn(row["link"], listings.LINK, row)
            if row.get("note"):
                self.assertIn(row["note"], listings.NOTES, row)
            if row.get("checked"):
                self.assertRegex(row["checked"], r"^\d{4}-\d{2}$")

    def test_link_attributes_from_the_task(self):
        link = {r["name"]: r["link"] for r in self.data["listings"]}
        self.assertEqual(link["SaaSHub"], "dofollow")
        self.assertEqual(link["PeerPush"], "dofollow")
        self.assertIn(link["AlternativeTo"], ("nofollow", "ugc"))
        self.assertIn(link["Product Hunt"], ("nofollow", "ugc"))
        self.assertEqual(link["G2"], "unverified")
        self.assertEqual(link["Capterra"], "unverified")
        for name in ("Hashnode", "Medium", "GitHub"):
            self.assertEqual(link[name], "nofollow")
        for name in ("Dev.to", "Substack"):
            self.assertEqual(link[name], "dofollow")

    def test_smithery_is_not_suggested(self):
        rows, skipped = listings.checklist(self.data)
        self.assertNotIn("Smithery", [r["name"] for r in rows])
        self.assertEqual([r["name"] for r in skipped], ["Smithery"])

    def test_no_paid_link_marketplaces_in_the_list(self):
        names = " ".join(r["name"].lower() for r in self.data["listings"])
        for paid in ("respona", "miralinks", "gogetlinks", "sape"):
            self.assertNotIn(paid, names)


class TestCommand(Base):
    def test_prints_the_checklist_and_the_warning(self):
        with mock.patch.object(aeo_facts, "fetch_page", no_network):
            code, out = run("listings", "--brand", self.brand())
        self.assertEqual(code, 0)
        self.assertIn("Больше 10–20 каталогов", out)
        self.assertIn("ссылочному спаму", out)
        for name in ("SaaSHub", "G2", "MCP Registry", "Claude Connectors Directory", "Dev.to"):
            self.assertIn(name, out)
        self.assertIn("Не предлагаются", out)
        self.assertIn("Smithery — прокси закрыт с 31.10.2026", out)

    def test_only_one_group(self):
        code, out = run("listings", "--brand", "Lumenly", "--only", "mcp")
        self.assertEqual(code, 0)
        self.assertIn("Glama", out)
        self.assertNotIn("SaaSHub", out)

    def test_unknown_group_is_an_error(self):
        code, _ = run("listings", "--brand", "Lumenly", "--only", "forums")
        self.assertEqual(code, 2)

    def test_csv_checklist(self):
        target = os.path.join(self.dir, "listings.csv")
        run("listings", "--brand", self.brand(listings={"G2": "https://g2.example/p/lumenly"}),
            "--out", target)
        with open(target, encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        by_name = {r["name"]: r for r in rows}
        self.assertEqual(by_name["SaaSHub"]["link"], "dofollow")
        self.assertEqual(by_name["G2"]["listing_urls"], "https://g2.example/p/lumenly")
        self.assertEqual(by_name["G2"]["status"], "")
        self.assertNotIn("Smithery", by_name)

    def test_without_fetch_nothing_is_downloaded(self):
        with mock.patch.object(aeo_facts, "fetch_page", no_network):
            code, out = run("listings", "--brand",
                            self.brand(listings={"SaaSHub": "https://saashub.example/lumenly"}))
        self.assertEqual(code, 0)
        self.assertIn("добавь --fetch", out)

    def test_fetch_without_listings_says_there_is_nothing_to_check(self):
        with mock.patch.object(aeo_facts, "fetch_page", no_network):
            code, out = run("listings", "--brand", self.brand(), "--fetch")
        self.assertEqual(code, 0)
        self.assertIn("Проверять нечего", out)

    def test_fetch_checks_the_listed_pages(self):
        pages = {
            "https://saashub.example/lumenly": {"status": 200, "html": f"<p>Lumenly. {FILL}</p>"},
            "https://alternativeto.example/x": {"status": 200, "html": f"<p>Keystone. {FILL}</p>"},
            "https://g2.example/p": {"status": 403, "html": "Forbidden"},
        }
        brand = self.brand(listings={"SaaSHub": "https://saashub.example/lumenly",
                                     "alternativeto": ["https://alternativeto.example/x"],
                                     "G2": "https://g2.example/p"})
        with mock.patch.object(aeo_facts, "fetch_page", lambda url: pages[url]):
            code, out = run("listings", "--brand", brand, "--fetch")
        self.assertEqual(code, 0)
        self.assertIn("[есть] SaaSHub", out)
        self.assertIn("[нет] AlternativeTo", out)
        self.assertIn("[не прочитано] G2", out)
        self.assertIn("HTTP 403", out)
        self.assertIn("это не «нет»", out)
        self.assertIn("[не проверялось] Capterra", out)

    def test_bad_listings_in_brand_json(self):
        code, _ = run("listings", "--brand", self.brand(listings=["https://x.example"]))
        self.assertEqual(code, 2)

    def test_english_output_has_no_russian(self):
        import re
        try:
            _, out = run("listings", "--brand", self.brand(), "--lang", "en")
        finally:
            i18n.set_lang("ru")
        self.assertFalse(re.search(r"[А-Яа-яЁё]", out), out)
        self.assertIn("link spam", out)


class TestCheckPage(unittest.TestCase):
    def setUp(self):
        self.brand = P.normalize_brand({"brand": "Lumenly", "domain": "lumenly.example"})

    def check(self, got):
        return listings.check_page("https://dir.example/p", self.brand, lambda url: got)

    def test_name_on_a_readable_page(self):
        self.assertEqual(self.check({"status": 200, "html": f"<p>{FILL} Lumenly</p>"})["status"],
                         "yes")

    def test_domain_link_counts(self):
        got = self.check({"status": 200,
                          "html": f'<p>{FILL}</p><a href="https://www.lumenly.example/">visit</a>'})
        self.assertEqual((got["status"], got["why"]), ("yes", "domain"))

    def test_a_lookalike_domain_does_not_count(self):
        got = self.check({"status": 200,
                          "html": f'<p>{FILL}</p><a href="https://notlumenly.example/">x</a>'})
        self.assertEqual(got["status"], "no")

    def test_readable_page_without_the_brand_is_no(self):
        self.assertEqual(self.check({"status": 200, "html": f"<p>{FILL}</p>"})["status"], "no")

    def test_unreadable_pages_are_never_no(self):
        for got in ({"status": 403, "html": "denied"}, {"status": None, "error": "timeout"},
                    {"status": 200, "html": "<div id='root'></div><script>x</script>"},
                    {"status": 200, "html": "<p>Just a moment...</p>"},
                    {"status": 404, "html": ""}):
            self.assertEqual(self.check(got)["status"], "?", got)

    def test_a_json_answer_is_read_as_is(self):
        got = self.check({"status": 200, "html": json.dumps({"servers": []})})
        self.assertEqual(got["status"], "no")
        got = self.check({"status": 200, "html": json.dumps({"servers": [{"name": "lumenly"}]})})
        self.assertEqual(got["status"], "yes")


if __name__ == "__main__":
    unittest.main()
