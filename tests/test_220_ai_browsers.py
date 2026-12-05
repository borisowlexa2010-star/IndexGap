# -*- coding: utf-8 -*-
"""
2.2, обычные браузеры с ИИ в `data/ai_browsers.json`: Firefox, Яндекс Браузер
с Алисой AI, Safari с Apple Intelligence, Samsung Internet, Opera One/GX с
Opera AI, браузер DuckDuckGo с Duck.ai, Kagi Orion и Vivaldi без ИИ.

* У каждой записи источники, дата и те же поля, что у остальных; `checked`
  в словаре bots.json; `bots` ссылается на bots.json, а не копирует его.
* `assistant` и `no-ai` не попадают в список «не отличить от человека».
* Реферер duck.ai — переход из ИИ; рефереры поисковиков — нет.
* Папки ручного сбора: aria, duckai, kagi; Яндекс Браузер — alice.
"""

import os
import tempfile
import unittest

import language  # noqa: F401  — закрепляет русский язык вывода
from indexgap import ai_browsers, analytics, cite, crawlers, prompts, refdata

NEW = ("firefox", "yandex-browser", "safari", "samsung-internet", "opera-one",
       "duckduckgo-browser", "orion", "vivaldi")
# Поля, которые есть у каждой записи справочника.
REQUIRED = ("id", "name", "vendor", "kind", "status", "surface", "index", "api", "detection",
            "robots", "controls", "confirmed", "sources", "date")
CHECKED = ("official-page", "official-page-search", "not-verified")


def fixture_prompts():
    import pathlib
    csvs = sorted((pathlib.Path(__file__).parent / "fixture").rglob("prompts.csv"))
    return prompts.read_prompts(str(csvs[0]))


def by_id():
    return {e["id"]: e for e in ai_browsers.entries(include_closed=True)}


class TestEntries(unittest.TestCase):
    def test_new_browsers_are_present(self):
        rows = by_id()
        for name in NEW:
            self.assertIn(name, rows)
        self.assertIn("opera-neon", rows)            # Neon остаётся отдельной записью

    def test_every_entry_has_the_common_fields(self):
        for entry in ai_browsers.entries(include_closed=True):
            for field in REQUIRED:
                self.assertIn(field, entry, (entry["id"], field))
            self.assertTrue(entry["sources"], entry["id"])
            for url in entry["sources"]:
                self.assertTrue(url.startswith("https://"), (entry["id"], url))
            self.assertRegex(entry["date"], r"^\d{4}-\d{2}-\d{2}$")
            self.assertIn(entry["kind"], ("browser", "hosted-agent", "assistant"))
            self.assertIn(entry["status"], ("active", "sunsetting", "closed", "no-ai"))
            det = entry["detection"]
            for key in ("ua_tokens", "signature_agents", "referrers"):
                self.assertIsInstance(det[key], list, (entry["id"], key))
            for part in (det["how"], entry["robots"], entry["controls"]):
                self.assertTrue(part["ru"] and part["en"], entry["id"])
            for field in entry["confirmed"]:            # поле записи или detection
                self.assertTrue(field in entry or field in det, (entry["id"], field))

    def test_new_entries_say_how_they_were_checked(self):
        rows = by_id()
        for name in NEW:
            entry = rows[name]
            self.assertIn(entry.get("checked"), CHECKED, name)
            self.assertEqual(entry["date"], "2026-12-05", name)
            if entry["checked"] == "official-page-search":
                self.assertIn("search index", entry.get("notes", ""), name)
            self.assertIsInstance(entry.get("bots"), list, name)
        self.assertEqual(rows["yandex-browser"]["checked"], "official-page")
        self.assertEqual(ai_browsers.data()["date"], "2026-12-05")

    def test_bots_point_to_bots_json(self):
        known = {b["name"] for b in refdata.load("bots.json")["bots"]}
        for entry in ai_browsers.entries(include_closed=True):
            for name in entry.get("bots") or ():
                self.assertIn(name, known, entry["id"])
        rows = by_id()
        self.assertEqual(rows["yandex-browser"]["bots"], ["YandexBot", "YandexAdditional"])
        self.assertEqual(rows["safari"]["bots"], ["Applebot", "Applebot-Extended"])
        self.assertIn("DuckAssistBot", rows["duckduckgo-browser"]["bots"])

    def test_indexes_and_apis(self):
        rows = {r["id"]: r for r in ai_browsers.table()}
        self.assertEqual(rows["yandex-browser"]["index"], "yandex")
        self.assertEqual(rows["safari"]["index"], "apple")
        self.assertEqual(rows["samsung-internet"]["index"], "perplexity")
        self.assertEqual(rows["duckduckgo-browser"]["index"], "bing")
        for name in ("firefox", "opera-one", "orion", "vivaldi"):
            self.assertIsNone(rows[name]["index"], name)
        self.assertEqual(rows["yandex-browser"]["bots"], ["YandexBot", "YandexAdditional"])
        entries = by_id()
        self.assertEqual(entries["yandex-browser"]["api"]["provider"], "yandex")
        self.assertEqual(entries["samsung-internet"]["api"]["provider"], "perplexity")
        for name in NEW:
            api = entries[name]["api"]
            if api:
                self.assertIn(api["env"], cite.PROVIDERS[api["provider"]]["env"], name)

    def test_yandex_entry_rests_on_yandex_pages(self):
        entry = by_id()["yandex-browser"]
        self.assertTrue(all(u.startswith("https://yandex.ru/support/") for u in entry["sources"]))
        self.assertIn("YandexAdditional", entry["robots"]["ru"])
        self.assertIn("robots", entry["confirmed"])

    def test_vivaldi_has_no_ai(self):
        entry = by_id()["vivaldi"]
        self.assertEqual(entry["status"], "no-ai")
        self.assertIsNone(entry["api"])
        self.assertFalse(ai_browsers.browses(entry))


class TestWhoIsIndistinguishable(unittest.TestCase):
    def test_assistants_are_not_agents(self):
        rows = by_id()
        for name in ("firefox", "yandex-browser", "safari", "opera-one",
                     "duckduckgo-browser", "orion"):
            self.assertEqual(rows[name]["kind"], "assistant", name)
            self.assertFalse(ai_browsers.browses(rows[name]), name)
        self.assertTrue(ai_browsers.browses(rows["comet"]))
        self.assertTrue(ai_browsers.browses(rows["samsung-internet"]))
        self.assertFalse(ai_browsers.browses(rows["chatgpt-atlas"]))

    def test_summary_lists_only_browsing_agents(self):
        hidden = ai_browsers.summary([])["undetectable"]
        self.assertIn("Perplexity Comet", hidden)
        self.assertIn("Samsung Browsing Assist", hidden)
        for label in ("Firefox Smart Window", "Alice AI in Yandex Browser", "Vivaldi",
                      "Apple Intelligence in Safari", "Duck.ai"):
            self.assertNotIn(label, hidden)

    def test_ordinary_browsers_are_people(self):
        firefox = "Mozilla/5.0 (X11; Linux x86_64; rv:146.0) Gecko/20100101 Firefox/146.0"
        yabrowser = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like "
                     "Gecko) Chrome/140.0.0.0 YaBrowser/25.10.0.0 Safari/537.36")
        for ua in (firefox, yabrowser):
            self.assertEqual(ai_browsers.identify(ua), {})


class TestReferrers(unittest.TestCase):
    def test_duck_ai(self):
        self.assertEqual(analytics.classify("https://duck.ai/chat?q=1"), "Duck.ai")
        self.assertEqual(analytics.classify("https://duckduckgo.com/?q=x"), "")
        self.assertEqual(analytics.classify("https://notduck.ai/"), "")
        self.assertIn(r"duck\.ai", analytics.ga4_regex())
        self.assertIn("duck[.]ai", analytics.metrika_regex())
        self.assertIn("duck.ai", by_id()["duckduckgo-browser"]["detection"]["referrers"])

    def test_alice_hosts_stay_alice(self):
        self.assertEqual(analytics.classify("https://alice.yandex.ru/"), "Alice AI")
        self.assertEqual(analytics.classify("https://ya.ru/search?text=x"), "")

    def test_every_browser_referrer_is_classified(self):
        for entry in ai_browsers.entries():
            for host in entry["detection"]["referrers"]:
                self.assertTrue(analytics.classify("https://" + host + "/"), host)

    def test_referrers_file_dated(self):
        self.assertEqual(analytics.referrers()["date"], "2026-12-05")


class TestFolders(unittest.TestCase):
    def test_new_folders(self):
        for folder, key in (("aria", "aria"), ("Opera-AI", "aria"), ("opera_gx", "aria"),
                            ("duck.ai", "duckai"), ("DuckDuckGo-AI", "duckai"),
                            ("kagi-assistant", "kagi"), ("Orion", "kagi"),
                            ("yandex-browser", "alice"), ("YaBrowser", "alice")):
            self.assertEqual(prompts.engine_key(folder), key, folder)

    def test_pack_mentions_them(self):
        text = prompts.pack(fixture_prompts())
        for key in ("aria", "duckai", "kagi"):
            self.assertIn(f"`{key}`", text)
        self.assertIn("Яндекс Браузере — в `alice`", text)


class TestOutput(unittest.TestCase):
    def test_english_strings(self):
        from indexgap import i18n
        os.environ["INDEXGAP_LANG"] = "en"
        i18n.set_lang("en")
        try:
            text = prompts.pack(fixture_prompts())
        finally:
            os.environ["INDEXGAP_LANG"] = "ru"
            i18n.set_lang("ru")
        self.assertIn("Alice AI in Yandex Browser into `alice`", text)
        self.assertIn("Kagi search results", text)
        self.assertNotIn("ассистент браузера", text)

    def test_logs_console_names_samsung_not_firefox(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "a.log")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write('198.51.100.7 - - [02/Dec/2026:10:00:00 +0000] "GET /a/ HTTP/1.1" 200 '
                         '512 "https://duck.ai/" "Mozilla/5.0 Firefox/146.0"\n')
            logs = crawlers.read_logs([path], "https://lumenly.example")
        self.assertEqual(logs["ai_referrals"]["assistants"], [{"name": "Duck.ai", "visits": 1}])
        text = "\n".join(ai_browsers.lines(logs["ai_agents"]))
        self.assertIn("Samsung Browsing Assist", text)
        self.assertNotIn("Firefox", text)


if __name__ == "__main__":
    unittest.main()
