# -*- coding: utf-8 -*-
"""
2.3, обычные браузеры как источник трафика: `data/browsers.json` и
`indexgap/browsers.py`.

* Справочник: источник и дата наверху; у записи группа, движок, статус из
  словаря, у выведенных из оборота — дата; индексы — из engines_map.json или
  в `pending_index`; боты поверхностей — из bots.json; ссылки на
  ai_browsers.json существуют.
* classify(): синтетический User-Agent на каждую запись с шаблоном; порядок —
  приложения раньше браузеров, Edge и Opera раньше Chrome, Safari последним.
* default_index(): страна → EEA → WW.
* doctor --logs: короткий блок «Браузеры посетителей» и ключ visitor_browsers;
  боты в сводку людей не попадают.
"""

import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from collections import Counter

import language  # noqa: F401  — закрепляет русский язык вывода
from indexgap import ai_browsers, browsers, cli, crawlers, engines_map, i18n, refdata

SITE = "https://lumenly.example"

# Синтетические строки: устройство и версии условные, важен только токен.
WIN = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko)"
AND = "Mozilla/5.0 (Linux; Android 14; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko)"
AND_WV = "Mozilla/5.0 (Linux; Android 14; Pixel 8; wv) AppleWebKit/537.36 (KHTML, like Gecko)"
IOS = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko)"
CHR = "Chrome/141.0.0.0"
CHR_M = "Chrome/141.0.0.0 Mobile Safari/537.36"

SAMPLES = {
    "messenger": f"{IOS} Mobile/15E148 [FBAN/MessengerForiOS;FBAV/480.0.0.40.108;FBBV/1]",
    "instagram": f"{AND_WV} Version/4.0 {CHR_M} Instagram 360.0.0.52.192 Android (34/14; 480dpi)",
    "facebook": f"{AND_WV} Version/4.0 {CHR_M} [FB_IAB/FB4A;FBAV/490.0.0.50.109;]",
    "wechat": f"{AND_WV} Version/4.0 Chrome/111.0 MQQBrowser/6.2 TBS/047601 Mobile Safari/537.36 "
              "MMWEBID/1 MicroMessenger/8.0.50.2701(0x28003253) NetType/WIFI",
    "line": f"{IOS} Mobile/15E148 Safari Line/14.18.0",
    "kakaotalk": f"{IOS} Mobile/15E148 KAKAOTALK 10.9.0",
    "naver-app": f"{IOS} Mobile/15E148 NAVER(inapp; search; 2000; 12.10.1)",
    "tiktok": f"{AND_WV} Version/4.0 {CHR_M} trill_370104 BytedanceWebview/d8a21c6",
    "snapchat": f"{IOS} Mobile/15E148 Snapchat/13.20.0.43 (like Safari/8618.1.15)",
    "x-twitter": f"{IOS} Mobile/15E148 Twitter for iPhone/10.70",
    "linkedin": f"{IOS} Mobile/15E148 [LinkedInApp]/9.30.1",
    "pinterest": f"{IOS} Mobile/15E148 [Pinterest/iOS]",
    "vk-app": "VKAndroidApp/8.95-15840 (Android 14; SDK 34; arm64-v8a; Pixel 8; ru)",
    "google-app": f"{IOS} GSA/350.0.698229112 Mobile/15E148 Safari/604.1",
    "yandex-browser": f"{WIN} {CHR} YaBrowser/25.10.0.0 Safari/537.36",
    "samsung-internet": f"{AND} SamsungBrowser/28.0 {CHR_M}",
    "whale": f"{WIN} {CHR} Whale/4.33.325.17 Safari/537.36",
    "coccoc": f"{WIN} coc_coc_browser/140.0.0 {CHR} Safari/537.36",
    "seznam-browser": f"{WIN} {CHR} SznProhlizec/14.1.0 Safari/537.36",
    "atom": f"{WIN} Chrome/120.0.0.0 Safari/537.36 Atom/35.0.0.30",
    "uc-browser": f"{AND} Version/4.0 Chrome/100.0 UCBrowser/13.4.0.1306 Mobile Safari/537.36",
    "quark": f"{AND} Version/4.0 Chrome/100.0 Quark/7.4.0.700 Mobile Safari/537.36",
    "qq-browser": f"{AND} Version/4.0 Chrome/109.0 MQQBrowser/15.6 Mobile Safari/537.36",
    "360-browser": f"{WIN} Chrome/108.0.0.0 Safari/537.36 QIHU 360SE",
    "sogou-browser": f"{WIN} Chrome/108.0.0.0 Safari/537.36 SE 2.X MetaSr 1.0",
    "huawei-browser": f"{AND} Version/4.0 Chrome/114.0 HuaweiBrowser/15.0.4.312 Mobile Safari/537.36",
    "mi-browser": f"{AND} Version/4.0 Chrome/120.0 Mobile Safari/537.36 XiaoMi/MiuiBrowser/18.9.1",
    "vivo-browser": f"{AND} Version/4.0 Chrome/120.0 Mobile Safari/537.36 VivoBrowser/19.0.1.0",
    "oppo-browser": f"{AND} Version/4.0 Chrome/120.0 Mobile Safari/537.36 HeyTapBrowser/45.11.2",
    "puffin": f"{AND} {CHR} Mobile Safari/537.36 Puffin/10.0.0.50",
    "kaios": "Mozilla/5.0 (Mobile; LYF/F300B/LYF-F300B; rv:48.0) Gecko/48.0 Firefox/48.0 KAIOS/2.5",
    "silk": "Mozilla/5.0 (Linux; Android 11; KFTRWI) AppleWebKit/537.36 (KHTML, like Gecko) "
            "Silk/130.4.1 like Chrome/130.0 Safari/537.36",
    "opera-mini": "Opera/9.80 (J2ME/MIDP; Opera Mini/8.0.35626/191.380; U; en) Presto/2.12.423 Version/12.16",
    "opera-presto": "Opera/9.80 (Windows NT 6.1; WOW64) Presto/2.12.388 Version/12.18",
    "opera-gx": f"{AND} {CHR_M} OPX/2.8",
    "opera": f"{WIN} {CHR} Safari/537.36 OPR/124.0.0.0",
    "edge": f"{WIN} {CHR} Safari/537.36 Edg/141.0.0.0",
    "edge-legacy": f"{WIN} Chrome/70.0.3538.102 Safari/537.36 Edge/18.19045",
    "internet-explorer": "Mozilla/5.0 (Windows NT 10.0; WOW64; Trident/7.0; rv:11.0) like Gecko",
    "vivaldi": f"{WIN} Chrome/86.0.4240.198 Safari/537.36 Vivaldi/3.4.2066.106",
    "duckduckgo-browser": f"{AND} Version/4.0 {CHR_M} DuckDuckGo/5",
    "epiphany": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/605.1.15 (KHTML, like Gecko) "
                "Version/18.0 Safari/605.1.15",
    "konqueror": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
                 "Konqueror/24.08 KIO/6.8 QtWebEngine/6.8 Chrome/122.0 Safari/537.36",
    "falkon": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Falkon/24.08.0 QtWebEngine/6.8.0 Chrome/122.0 Safari/537.36",
    "qutebrowser": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
                   "qutebrowser/3.3.1 Chrome/122.0 Safari/537.36",
    "midori": "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0 Midori/11.5",
    "waterfox": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) Gecko/20100101 Firefox/128.0 Waterfox/6.5",
    "pale-moon": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:102.0) Gecko/20100101 Goanna/6.7 "
                 "Firefox/102.0 PaleMoon/33.4.0",
    "chromium": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
                "Ubuntu Chromium/120.0.0.0 Chrome/120.0.0.0 Safari/537.36",
    "android-webview": f"{AND_WV} Version/4.0 {CHR_M}",
    "ios-webview": f"{IOS} Mobile/15E148",
    "chrome": f"{WIN} {CHR} Safari/537.36",
    "firefox": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:146.0) Gecko/20100101 Firefox/146.0",
    "safari": f"{IOS} Version/18.1 Mobile/15E148 Safari/604.1",
}


def by_id():
    return browsers.by_id()


class TestRegistry(unittest.TestCase):
    def test_header(self):
        ref = browsers.data()
        self.assertTrue(ref["source"].strip())
        self.assertRegex(ref["date"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertIs(ref, refdata.load("browsers.json"))

    def test_entry_shape(self):
        ids = [e["id"] for e in browsers.entries()]
        self.assertEqual(len(ids), len(set(ids)))
        for entry in browsers.entries():
            name = entry["id"]
            for field in ("name", "vendor", "engine", "group", "platforms", "regions", "status",
                          "default_search", "surfaces", "ua", "ai_browser", "sources", "checked"):
                self.assertIn(field, entry, (name, field))
            self.assertIn(entry["group"], browsers.GROUPS, name)
            self.assertIn(entry["engine"], browsers.ENGINES, name)
            self.assertIn(entry["status"], browsers.STATUSES, name)
            self.assertIn(entry["checked"], ("official-page", "official-page-search", "secondary"),
                          name)
            self.assertTrue(entry["sources"], name)
            for url in entry["sources"]:
                self.assertTrue(url.startswith("https://"), (name, url))
            self.assertTrue(entry["platforms"] and entry["regions"], name)

    def test_retired_entries_have_a_date(self):
        retired = [e for e in browsers.entries() if e["status"] == "retired"]
        self.assertTrue(retired)
        for entry in retired:
            self.assertRegex(str(entry.get("retired") or ""), r"^\d{4}(-\d{2}-\d{2})?$", entry["id"])
        rows = by_id()
        self.assertEqual(rows["internet-explorer"]["retired"], "2022-06-15")
        self.assertEqual(rows["edge-legacy"]["retired"], "2021-03-09")

    def test_indexes_exist_or_are_pending(self):
        known = set(engines_map.data()["indexes"])
        pending = set()
        for entry in browsers.entries():
            for row in entry["default_search"] + entry["surfaces"]:
                index, wait = row.get("index"), row.get("pending_index")
                self.assertTrue(index is None or index in known, (entry["id"], index))
                if wait:
                    self.assertNotIn(wait, known, (entry["id"], "pending is already known", wait))
                    pending.add(wait)
                if "engine" in row:
                    self.assertTrue(index or wait or row.get("note"), entry["id"])
                    self.assertTrue(row["regions"], entry["id"])
        # Petal, Sogou, 360, Shenma и Daum уже в engines_map — ссылки идут на них напрямую
        self.assertFalse(pending & {"petal", "sogou", "so360", "shenma", "daum"})
        used = {row.get("index") for entry in browsers.entries()
                for row in entry["default_search"] + entry["surfaces"]}
        self.assertTrue({"petal", "sogou", "so360", "shenma", "daum", "staan"} <= used)

    def test_surface_bots_are_in_bots_json(self):
        names = {b["name"] for b in crawlers.registry()}
        for entry in browsers.entries():
            for row in entry["surfaces"]:
                for bot in row["bots"]:
                    self.assertIn(bot, names, (entry["id"], bot))
        safari = {s["name"]: s["bots"] for s in by_id()["safari"]["surfaces"]}
        for surface in ("Safari Suggestions", "Siri Suggestions", "Spotlight"):
            self.assertEqual(safari[surface], ["Applebot"])

    def test_ai_browser_links_exist(self):
        ai_ids = {e["id"] for e in ai_browsers.entries(include_closed=True)}
        linked = [e for e in browsers.entries() if e["ai_browser"]]
        self.assertTrue(linked)
        for entry in linked:
            self.assertIn(entry["ai_browser"], ai_ids, entry["id"])

    def test_in_app_browsers_have_no_search(self):
        for entry in browsers.entries():
            if entry["group"] == "in-app" and entry["id"] not in ("google-app", "naver-app"):
                self.assertEqual(entry["default_search"], [], entry["id"])

    def test_required_coverage(self):
        rows = by_id()
        for name in ("chrome", "safari", "edge", "firefox", "samsung-internet", "opera",
                     "opera-mini", "opera-gx", "yandex-browser", "brave", "vivaldi",
                     "duckduckgo-browser", "arc", "internet-explorer", "edge-legacy",
                     "opera-presto", "chromium", "firefox-esr", "librewolf", "waterfox",
                     "pale-moon", "epiphany", "konqueror", "falkon", "midori", "qutebrowser",
                     "tor-browser", "mullvad-browser", "uc-browser", "qq-browser", "360-browser",
                     "sogou-browser", "quark", "huawei-browser", "mi-browser", "vivo-browser",
                     "oppo-browser", "whale", "coccoc", "seznam-browser", "atom",
                     "ecosia-browser", "puffin", "kaios", "silk", "telegram", "whatsapp",
                     "wechat", "facebook", "instagram", "messenger", "tiktok", "line",
                     "vk-app", "snapchat", "x-twitter", "linkedin", "pinterest", "google-app"):
            self.assertIn(name, rows)


class TestClassify(unittest.TestCase):
    def test_every_pattern_has_a_sample(self):
        with_pattern = {e["id"] for e in browsers.entries() if e["ua"]["pattern"]}
        self.assertEqual(with_pattern, set(SAMPLES))

    def test_samples(self):
        for expected, ua in SAMPLES.items():
            self.assertEqual(browsers.classify(ua), expected, ua)

    def test_hidden_browsers_have_no_pattern_but_say_so(self):
        for entry in browsers.entries():
            if not entry["ua"]["pattern"]:
                self.assertTrue(entry["ua"]["hides_as"], entry["id"])

    def test_unknown_and_empty(self):
        self.assertIsNone(browsers.classify(""))
        self.assertIsNone(browsers.classify("curl/8.5.0"))


class TestDefaults(unittest.TestCase):
    def test_by_country(self):
        self.assertEqual(browsers.default_index("edge"), "bing")
        self.assertEqual(browsers.default_index("edge", "CN"), "baidu")
        self.assertEqual(browsers.default_index("chrome", "DE"), "google")
        self.assertTrue(browsers.default_search("chrome", "DE").get("partial"))   # EEA
        self.assertEqual(browsers.default_index("yandex-browser", "TR"), "yandex")
        self.assertEqual(browsers.default_index("brave", "US"), "brave")
        self.assertEqual(browsers.default_index("brave", "JP"), "google")
        self.assertEqual(browsers.default_index("whale"), "naver")
        self.assertEqual(browsers.default_index("huawei-browser"), "petal")
        self.assertEqual(browsers.default_index("uc-browser", "CN"), "shenma")
        self.assertEqual(browsers.default_index("atom", "DE"), "mailru")
        self.assertEqual(browsers.default_index("tor-browser"), "bing")
        self.assertEqual(browsers.default_index("telegram"), "")
        self.assertEqual(browsers.default_index("no-such-browser"), "")

    def test_summary_and_lines(self):
        counts = Counter({"yandex-browser": 50, "chrome": 30, "instagram": 15, "": 5})
        result = browsers.summary(counts)
        self.assertEqual(result["total"], 100)
        self.assertEqual(result["unknown"], 5)
        self.assertEqual(result["in_app"]["visits"], 15)
        self.assertEqual(result["in_app"]["apps"], ["instagram"])
        shares = {r["index"]: r["share"] for r in result["default_indexes"]}
        self.assertEqual(shares["yandex"], 0.625)
        text = "\n".join(browsers.lines(result))
        self.assertIn("Браузеры посетителей", text)
        self.assertIn("Встроенные браузеры приложений: 15%", text)
        self.assertIn("Яндекс 62%", text)

    def test_google_only_mix_stays_quiet(self):
        text = "\n".join(browsers.lines(browsers.summary(Counter({"chrome": 10}))))
        self.assertNotIn("Поиск по умолчанию", text)
        self.assertEqual(browsers.lines(browsers.summary(Counter())), [])
        self.assertEqual(browsers.lines(None), [])

    def test_english(self):
        result = browsers.summary(Counter({"edge": 6, "chrome": 3, "telegram": 1}))
        os.environ["INDEXGAP_LANG"] = "en"
        i18n.set_lang("en")
        try:
            text = "\n".join(browsers.lines(result))
        finally:
            os.environ["INDEXGAP_LANG"] = "ru"
            i18n.set_lang("ru")
        self.assertIn("Visitors' browsers", text)
        self.assertIn("In-app browsers: 10%", text)
        self.assertIn("Bing 67%", text)


class TestLogs(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def log(self, uas):
        path = os.path.join(self.dir, "access.log")
        with open(path, "w", encoding="utf-8") as fh:
            for i, (target, ua) in enumerate(uas):
                fh.write(f'198.51.100.{i % 200} - - [02/Dec/2026:10:00:00 +0000] "GET {target} '
                         f'HTTP/1.1" 200 512 "-" "{ua}"\n')
        return path

    def lines_of(self):
        bot = "Mozilla/5.0 (compatible; YandexBot/3.0; +http://yandex.com/bots)"
        return ([("/a/", SAMPLES["yandex-browser"])] * 4 + [("/a/", SAMPLES["instagram"])]
                + [("/style.css", SAMPLES["chrome"])] * 3 + [("/b/", bot)] * 2)

    def test_read_logs_counts_people_pages_only(self):
        logs = crawlers.read_logs([self.log(self.lines_of())], SITE)
        self.assertEqual(logs["people_browsers"], {"yandex-browser": 4, "instagram": 1})

    def test_doctor_console_and_json(self):
        root = os.path.join(self.dir, "site")
        for name in ("", "a", "b"):
            os.makedirs(os.path.join(root, name), exist_ok=True)
            with open(os.path.join(root, name, "index.html"), "w", encoding="utf-8") as fh:
                fh.write(f"<html lang=en><head><title>Lumenly {name} page</title></head>"
                         f"<body><h1>Lumenly {name}</h1><p>{'text ' * 120}</p></body></html>")
        out = os.path.join(self.dir, "report.html")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main(["doctor", root, "--logs", self.log(self.lines_of()),
                             "--site", SITE, "--out", out])
        with open(os.path.splitext(out)[0] + ".json", encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(code, 0)
        text = buf.getvalue()
        self.assertIn("Браузеры посетителей (люди, запросы страниц): 5", text)
        self.assertIn("Яндекс 100%", text)
        visitors = data["visitor_browsers"]
        self.assertEqual(visitors["total"], 5)
        self.assertEqual(visitors["in_app"]["apps"], ["instagram"])

    def test_doctor_without_logs_has_no_block(self):
        root = os.path.join(self.dir, "site")
        os.makedirs(root)
        with open(os.path.join(root, "index.html"), "w", encoding="utf-8") as fh:
            fh.write("<html lang=en><head><title>Lumenly</title></head><body><h1>x</h1></body></html>")
        with open(os.path.join(self.dir, "sitemap.xml"), "w", encoding="utf-8") as fh:
            fh.write('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                     f"<url><loc>{SITE}/</loc></url></urlset>")
        out = os.path.join(self.dir, "report.html")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cli.main(["doctor", root, "--sitemap", os.path.join(self.dir, "sitemap.xml"),
                      "--site", SITE, "--out", out])
        self.assertNotIn("Браузеры посетителей", buf.getvalue())
        with open(os.path.splitext(out)[0] + ".json", encoding="utf-8") as fh:
            self.assertIsNone(json.load(fh)["visitor_browsers"])


if __name__ == "__main__":
    unittest.main()
