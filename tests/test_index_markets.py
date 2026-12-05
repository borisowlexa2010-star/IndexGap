# -*- coding: utf-8 -*-
"""
Рынки: карта рынков, Китай и Baidu, недостающие индексы и языки.

Собрано из:
- test_133_markets.py — 1.33: карта рынков.
- test_133_china.py — 1.33, `doctor --market CN`: готовность к Китаю и Baidu.
- test_230_markets_languages.py — 2.3.0: недостающие индексы и боты, рынки и языки — арабские в первую очередь.
"""

import io
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401
import helpers
from helpers import needs_repo_files, run, write

from indexgap import (
    checks, i18n, markets, refdata, repair, report, settings, china, cli, crawlers,
    ai_languages, content, core, engines_map, facts, hreflang, signals,
)
from indexgap.signals import _title_h1_apart


# ============================================================================
# test_133_markets.py
#
# 1.33: карта рынков.
#
# * `indexgap/data/markets.json` — доли с источником и датой, таблица
#   «поверхность → индекс»; упаковка data/*.json в колесо.
# * `indexgap markets --countries RU,KZ` — какие поисковики и консоли нужны.
# * `doctor` с `"markets"` в indexgap.json — блок «Не-Google слой» и находка
#   `market-engine-missing`.
# ============================================================================


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://lumenly.example"


def page(title):
    return helpers.page(title, 200)


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-133mk-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.addCleanup(i18n.set_lang, "ru")

    def path(self, *parts):
        return os.path.join(self.dir, *parts)

    def write(self, rel, text):
        target = self.path(rel)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(text)
        return target

    def project(self, markets_value):
        for name in ("a", "b", "c"):
            self.write(f"site/{name}/index.html", page(name))
        self.write("site/index.html", page("главная"))
        config = {"site": SITE, "pages": "site"}
        if markets_value is not None:
            config["markets"] = markets_value
        self.write("indexgap.json", json.dumps(config))
        self.write("gsc.csv", f"URL,Clicks,Impressions\n{SITE}/a/,1,10\n")
        self.write("yandex.csv", f"Адрес страницы,Показы,Переходы\n{SITE}/a/,5,1\n")

    def doctor(self, *extra):
        cwd = os.getcwd()
        os.chdir(self.dir)
        try:
            code, out = run("doctor", "--out", self.path("d.html"), *extra)
        finally:
            os.chdir(cwd)
        data = {}
        if os.path.exists(self.path("d.json")):
            with open(self.path("d.json"), encoding="utf-8") as fh:
                data = json.load(fh)
        return code, out, data


class TestData(unittest.TestCase):
    def test_every_data_file_names_its_source_and_date(self):
        for name in sorted(os.listdir(refdata.DATA_DIR)):
            if name.endswith(".json") and name in ("markets.json", "indexnow.json", "yandex.json"):
                data = refdata.load(name)
                self.assertTrue(data.get("source"), name)
                self.assertRegex(str(data.get("date")), r"^\d{4}-\d{2}", name)

    def test_shares_from_the_task(self):
        ru = markets.country("RU")
        self.assertEqual([(e["engine"], e["share"]) for e in ru["engines"]],
                         [("yandex", 69.58), ("google", 29.04), ("bing", 0.85),
                          ("mailru", 0.26)])
        self.assertEqual(ru["date"], "2026-11")
        kz = {e["engine"]: e["share"] for e in markets.country("KZ")["engines"]}
        self.assertEqual(kz, {"google": 70.42, "yandex": 27.7, "bing": 1.35})
        self.assertEqual(markets.country("BY")["date"], "2026-09")
        self.assertEqual(markets.country("TR")["date"], "2026-07")
        world = {e["engine"]: e["share"] for e in markets.country("WW")["engines"]}
        self.assertEqual(world["google"], 91.27)

    def test_a_range_counts_by_its_lower_bound(self):
        baidu = markets.country("CN")["engines"][0]
        self.assertEqual((baidu["engine"], baidu["share"]), ("baidu", 47.0))
        self.assertIn("47", baidu["label"])
        self.assertIn("51", baidu["label"])

    def test_bing_cluster_is_one_index(self):
        us = {i["index"]: i for i in markets.country("US")["indexes"]}
        self.assertAlmostEqual(us["bing"]["share"], 14.8)
        self.assertEqual(set(us["bing"]["engines"]), {"Bing", "Yahoo", "DuckDuckGo"})

    def test_surfaces_map_to_their_index(self):
        table = {}
        for group in markets.surfaces():
            for s in group["surfaces"]:
                table[s["surface"]] = (group["index"], s["partial"])
        for name in ("Bing", "Microsoft Copilot", "Yahoo", "DuckDuckGo", "Ecosia"):
            self.assertEqual(table[name], ("bing", False), name)
        self.assertEqual(table["ChatGPT"], ("bing", True))
        self.assertEqual(table["Claude"][0], "brave")
        self.assertEqual(table["Perplexity"][0], "perplexity")
        self.assertEqual(table["Алиса AI"][0], "yandex")
        for name in ("Gemini", "Google AI Overviews", "Google AI Mode"):
            self.assertEqual(table[name][0], "google")
        self.assertEqual(table["ERNIE"][0], "baidu")

    def test_alice_note_mentions_top_ten(self):
        notes = [s["note"] for g in markets.surfaces() for s in g["surfaces"]
                 if s["surface"] == "Алиса AI"]
        self.assertIn("десятк", notes[0])

    def test_parse_accepts_lists_strings_and_aliases(self):
        self.assertEqual(markets.parse("ru, kz,RU"), (["RU", "KZ"], []))
        self.assertEqual(markets.parse(["KZ", "world"]), (["KZ", "WW"], []))
        self.assertEqual(markets.parse(["RU", "XX"]), (["RU"], ["XX"]))
        self.assertEqual(markets.parse(None), ([], []))

    def test_parse_rejects_a_number(self):
        from indexgap.core import SourceError
        with self.assertRaises(SourceError):
            markets.parse(42)
        with self.assertRaises(SourceError):
            markets.parse(["RU", 7])

    def test_markets_is_a_known_config_key(self):
        self.assertIn("markets", settings.KNOWN_KEYS)
        self.assertEqual(settings.unknown_keys({"_user_keys": ["markets"]}), [])

    def test_data_ships_in_the_wheel(self):
        with open(os.path.join(ROOT, "pyproject.toml"), encoding="utf-8") as fh:
            self.assertIn('"data/*.json"', fh.read())
        with open(os.path.join(ROOT, "MANIFEST.in"), encoding="utf-8") as fh:
            self.assertIn("recursive-include indexgap/data *.json", fh.read())


class TestConsoles(unittest.TestCase):
    def test_required_consoles_for_ru_kz(self):
        rows = {r["index"]: r for r in markets.consoles(["RU", "KZ"])}
        self.assertTrue(rows["yandex"]["required"])
        self.assertTrue(rows["google"]["required"])
        self.assertFalse(rows["bing"]["required"])
        # У Mail.ru своей консоли нет — и подключать нечего.
        self.assertNotIn("mailru", rows)

    def test_us_needs_bing_through_its_cluster(self):
        rows = {r["index"]: r for r in markets.consoles(["US"])}
        self.assertTrue(rows["bing"]["required"])

    def test_layer_finding_for_kz_without_yandex(self):
        result = markets.layer(["KZ"], by_engine={"google": {}})
        self.assertEqual([i[2] for i in result["issues"]], ["market-engine-missing"])
        level, where, code, message = result["issues"][0]
        self.assertEqual(level, "warning")
        self.assertIn("KZ", message)
        self.assertIn("27,7", message)
        self.assertIn("--indexed yandex=", message)

    def test_no_finding_when_the_export_is_there(self):
        result = markets.layer(["KZ"], by_engine={"google": {}, "yandex": {}})
        self.assertEqual(result["issues"], [])
        yandex = [r for r in result["consoles"] if r["index"] == "yandex"][0]
        self.assertTrue(yandex["connected"])

    def test_engine_under_ten_percent_is_not_a_finding(self):
        # Bing в Казахстане — 1,35%: консоль по желанию, находки нет.
        result = markets.layer(["KZ"], by_engine={"google": {}, "yandex": {}})
        self.assertFalse(any("Bing" in i[3] for i in result["issues"]))

    def test_copilot_export_counts_as_bing_console(self):
        result = markets.layer(["US"], by_engine={"google": {}}, cited={"copilot": {}})
        self.assertEqual(result["issues"], [])

    def test_missing_google_is_also_a_finding(self):
        result = markets.layer(["KZ"], by_engine={"yandex": {}})
        self.assertEqual(len(result["issues"]), 1)
        self.assertIn("Google", result["issues"][0][3])

    def test_finding_is_registered(self):
        for code in ("market-engine-missing",):
            self.assertIn(code, checks.CODE_WEIGHT)
            self.assertIn(code, report.CODE_HELP)
            self.assertIn(code, repair.FIX)
            self.assertIn(code, repair.SITE_LEVEL)

    def test_finding_text_promises_nothing(self):
        result = markets.layer(["RU"], by_engine={})
        for issue in result["issues"]:
            self.assertNotRegex(issue[3].lower(), r"позици[яюи] вырас|гарант|трафик вырас")


class TestCommand(Base):
    def test_markets_prints_required_consoles(self):
        code, out = run("markets", "--countries", "RU,KZ")
        self.assertEqual(code, 0)
        self.assertIn("RU — Россия (2026-11)", out)
        self.assertIn("69,58%", out)
        self.assertIn("Обязательные консоли", out)
        required = out.split("Обязательные консоли")[1].split("По желанию")[0]
        self.assertIn("Яндекс Вебмастер", required)
        self.assertIn("Google Search Console", required)
        self.assertNotIn("Bing Webmaster Tools", required)
        self.assertIn("По желанию: Bing Webmaster Tools", out)
        self.assertIn("--indexed yandex=", out)
        self.assertIn("Алиса AI", out)
        self.assertIn("Wordstat", out)

    def test_markets_without_yandex_has_no_wordstat_note(self):
        code, out = run("markets", "--countries", "US")
        self.assertEqual(code, 0)
        self.assertNotIn("Wordstat", out)

    def test_markets_json(self):
        code, out = run("markets", "--countries", "KZ", "--json")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["markets"][0]["code"], "KZ")
        self.assertIn("wordstat", data)
        self.assertEqual(data["threshold"], 10)

    def test_markets_from_config(self):
        self.project(["KZ"])
        cwd = os.getcwd()
        os.chdir(self.dir)
        try:
            code, out = run("markets")
        finally:
            os.chdir(cwd)
        self.assertEqual(code, 0)
        self.assertIn("Рынки из", out)
        self.assertIn("KZ — Казахстан", out)

    def test_no_markets_lists_known_ones(self):
        cwd = os.getcwd()
        os.chdir(self.dir)
        try:
            code, out = run("markets")
        finally:
            os.chdir(cwd)
        self.assertEqual(code, 0)
        self.assertIn("Рынки не заданы", out)
        self.assertIn("KZ", out)

    def test_unknown_country_only_is_an_error(self):
        code, out = run("markets", "--countries", "XX")
        self.assertEqual(code, 2)
        self.assertIn("XX", out)

    def test_markets_in_english(self):
        code, out = run("markets", "--countries", "RU,KZ", "--lang", "en")
        self.assertEqual(code, 0)
        self.assertIn("Yandex Webmaster", out)
        self.assertIn("69.58%", out)
        self.assertNotRegex(out, r"[А-Яа-яЁё]")


class TestDoctor(Base):
    def test_kz_without_yandex_gets_the_finding_and_the_block(self):
        self.project(["KZ"])
        code, out, data = self.doctor("--indexed", "google=gsc.csv")
        self.assertEqual(code, 0)
        self.assertIn("Не-Google слой (рынки KZ)", out)
        self.assertRegex(out, r"! Яндекс Вебмастер\s+выгрузки нет — консоль обязательна")
        found = [i for i in data["issues"] if i["code"] == "market-engine-missing"]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["level"], "warning")
        self.assertEqual(data["markets"]["markets"], ["KZ"])
        consoles = {c["index"]: c for c in data["markets"]["consoles"]}
        self.assertFalse(consoles["yandex"]["connected"])
        self.assertNotIn("issues", data["markets"])

    def test_yandex_export_connects_the_console(self):
        self.project(["KZ"])
        code, out, data = self.doctor("--indexed", "google=gsc.csv",
                                      "--indexed", "yandex=yandex.csv")
        self.assertEqual(code, 0)
        self.assertRegex(out, r"Яндекс Вебмастер\s+выгрузка есть")
        self.assertFalse([i for i in data["issues"] if i["code"] == "market-engine-missing"])

    def test_no_markets_no_block(self):
        self.project(None)
        code, out, data = self.doctor("--indexed", "google=gsc.csv")
        self.assertEqual(code, 0)
        self.assertNotIn("Не-Google слой", out)
        self.assertNotIn("markets", data)

    def test_unknown_market_is_a_note(self):
        self.project(["KZ", "ATLANTIS"])
        code, out, data = self.doctor("--indexed", "google=gsc.csv")
        self.assertEqual(code, 0)
        self.assertTrue(any("ATLANTIS" in n for n in data["notes"]))

    def test_html_report_lists_the_finding(self):
        self.project(["RU"])
        self.doctor("--indexed", "google=gsc.csv")
        with open(self.path("d.html"), encoding="utf-8") as fh:
            self.assertIn("market-engine-missing", fh.read())


class TestDocs(unittest.TestCase):
    @needs_repo_files("docs")
    def test_pages_exist(self):
        for rel in ("docs/checks/market-engine-missing.html",
                    "docs/commands/markets.html"):
            self.assertTrue(os.path.exists(os.path.join(ROOT, rel)), rel)
        with open(os.path.join(ROOT, "docs/commands/markets.html"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("--market", text)
        self.assertTrue(re.search(r"509", text))


# ============================================================================
# test_133_china.py
#
# 1.33, `doctor --market CN`: готовность к Китаю и Baidu.
#
# Только проверки готовности. Страничные находки — только на китайских страницах
# (`zh-*`, язык — как у проверок hreflang: `<html lang>`, без него — префикс
# адреса). Без `--market CN` (или `"markets": ["CN"]`) новых находок нет вовсе.
# Заголовки хостинга — только из запроса `--probe-bots`; отправка в Baidu —
# только с `--send`, без него пробный прогон. Сеть в тестах запрещена
# (`nonetwork`), ответы Baidu и сайта подменены.
# ============================================================================


ROOT_CHINA133 = pathlib.Path(__file__).resolve().parent.parent
CODES = ("cn-blocked-asset", "cn-host-risk", "baidu-not-verified", "zh-hreflang-missing",
         "baiduspider-blocked")

FONTS = '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto">'
GTAG = '<script async src="https://www.googletagmanager.com/gtag/js?id=G-1"></script>'
ZH_TEXT = ("Lumenly 是一款为小团队设计的任务管理工具，帮助团队规划工作、跟踪进度并按时交付项目。"
           "我们提供一个月的免费试用，无需信用卡，随时可以取消订阅。")
EN_TEXT = ("Lumenly is a task tool for small teams that plan work, track progress and ship "
           "on time. Try it free for a month, no card needed, cancel at any time.")


def html(lang, title, text, head="", body="", hreflang=None):
    links = "".join(f'<link rel="alternate" hreflang="{code}" href="{SITE}{path}">'
                    for code, path in (hreflang or ()))
    return (f'<!doctype html><html lang="{lang}"><head><title>{title}</title>{links}{head}'
            f'</head><body><main><h1>{title}</h1><p>{text}</p>{body}</main></body></html>')


class FakePage:
    def __init__(self, url, lang="", raw="", path=""):
        self.url, self.lang, self.raw, self.path = url, lang, raw, path


class Site(unittest.TestCase):
    """Сборка во временном каталоге и прогон doctor без сети."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-133cn-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.site = os.path.join(self.dir, "site")
        self.out = os.path.join(self.dir, "out", "d.html")

    def page(self, rel, text):
        write(os.path.join(self.site, rel), text)

    def doctor(self, *extra, fetch=None, env=None):
        argv = ["doctor", self.site, "--site", SITE, *extra, "--out", self.out]
        err = io.StringIO()
        with mock.patch.object(crawlers, "_fetch_as",
                               fetch or mock.Mock(side_effect=AssertionError("сеть"))) as net, \
                mock.patch.dict(os.environ, env or {}, clear=False), \
                mock.patch.object(sys, "stdout", io.StringIO()) as printed, \
                mock.patch.object(sys, "stderr", err):
            try:
                code = cli.main(argv)
            except SystemExit as exc:
                code = exc.code
        self.err = err.getvalue()
        return code, printed.getvalue(), net

    def data(self):
        with open(self.out[:-5] + ".json", encoding="utf-8") as fh:
            return json.load(fh)

    def found(self, code=None):
        issues = self.data()["issues"]
        return [i for i in issues if code is None or i["code"] == code]

    def bilingual(self, zh_head="", en_head="", robots=None):
        self.page("zh-cn/index.html", html("zh-CN", "Lumenly 工具", ZH_TEXT, head=zh_head,
                                           body='<a href="/en/">English</a>'))
        self.page("en/index.html", html("en", "Lumenly", EN_TEXT, head=en_head,
                                        body='<a href="/zh-cn/">中文</a>'))
        if robots is not None:
            self.page("robots.txt", robots)


# ── язык страницы ────────────────────────────────────────────────────────────

class TestLanguage(unittest.TestCase):
    def test_lang_attribute_wins(self):
        page = FakePage(f"{SITE}/en/a/", lang="zh-CN")
        self.assertEqual(china.page_lang(page), "zh-cn")
        self.assertTrue(china.is_zh(page))
        self.assertTrue(china.is_mainland(page))

    def test_url_prefix_without_lang(self):
        page = FakePage(f"{SITE}/zh-cn/pricing/")
        self.assertEqual(china.page_lang(page), "zh-cn")
        self.assertTrue(china.is_mainland(page))

    def test_traditional_chinese_is_not_mainland(self):
        for lang in ("zh-TW", "zh-HK", "zh-Hant"):
            page = FakePage(f"{SITE}/a/", lang=lang)
            self.assertTrue(china.is_zh(page), lang)
            self.assertFalse(china.is_mainland(page), lang)

    def test_simplified_and_bare_zh_are_mainland(self):
        for lang in ("zh", "zh-Hans", "zh_CN"):
            self.assertTrue(china.is_mainland(FakePage(f"{SITE}/a/", lang=lang)), lang)

    def test_other_languages(self):
        self.assertFalse(china.is_zh(FakePage(f"{SITE}/a/", lang="en")))
        self.assertFalse(china.is_zh(FakePage(f"{SITE}/a/")))

    def test_markets_parsing(self):
        self.assertEqual(china.markets(["cn,kz", " RU "]), {"CN", "KZ", "RU"})
        self.assertEqual(china.markets(None, ["CN"]), {"CN"})
        self.assertEqual(china.markets(None, "cn"), {"CN"})
        self.assertEqual(china.markets(None, 7), set())


# ── недоступные из Китая ресурсы ─────────────────────────────────────────────

class TestBlockedAssets(unittest.TestCase):
    def setUp(self):
        self.hosts = china.load_blocked_hosts()["hosts"]

    def hosts_of(self, raw):
        return [h for h, _ in china.blocked_assets(FakePage(SITE + "/", raw=raw), self.hosts)]

    def test_data_file_has_source_and_date(self):
        data = china.load_blocked_hosts()
        self.assertTrue(data["source"])
        self.assertRegex(data["date"], r"^\d{4}-\d{2}-\d{2}$")
        names = {h["host"] for h in data["hosts"]}
        for host in ("fonts.googleapis.com", "googletagmanager.com", "google-analytics.com",
                     "youtube.com"):
            self.assertIn(host, names)

    def test_fonts_and_tag_manager(self):
        self.assertEqual(self.hosts_of(FONTS + GTAG),
                         ["fonts.googleapis.com", "www.googletagmanager.com"])

    def test_inline_snippet_counts(self):
        raw = ("<script>(function(w,d){var j=d.createElement('script');"
               "j.src='https://www.googletagmanager.com/gtm.js?id=GTM-1';})(window,document)"
               "</script>")
        self.assertEqual(self.hosts_of(raw), ["www.googletagmanager.com"])

    def test_youtube_embed_but_not_a_link(self):
        self.assertEqual(self.hosts_of('<iframe src="https://www.youtube.com/embed/x"></iframe>'),
                         ["www.youtube.com"])
        self.assertEqual(self.hosts_of('<a href="https://www.youtube.com/@lumenly">YouTube</a>'),
                         [])
        self.assertEqual(self.hosts_of("[видео](https://www.youtube.com/watch?v=1)"), [])

    def test_jsonld_meta_and_hints_are_not_loads(self):
        raw = ('<script type="application/ld+json">{"sameAs": ["https://youtube.com/@l"]}'
               '</script><meta property="og:video" content="https://youtube.com/v/1">'
               '<link rel="preconnect" href="https://fonts.gstatic.com">'
               '<link href="https://fonts.googleapis.com" rel="dns-prefetch">'
               "<!-- <script src=\"https://www.google-analytics.com/a.js\"></script> -->")
        self.assertEqual(self.hosts_of(raw), [])

    def test_recaptcha_by_path_only(self):
        self.assertEqual(self.hosts_of('<script src="https://www.google.com/recaptcha/api.js">'
                                       "</script>"), ["www.google.com"])
        self.assertEqual(self.hosts_of('<img src="https://www.google.com/images/x.png">'), [])

    def test_lookalike_host_is_not_matched(self):
        self.assertEqual(self.hosts_of('<script src="https://notyoutube.com/a.js"></script>'), [])
        self.assertEqual(self.hosts_of('<script src="https://ax.com/a.js"></script>'), [])


# ── doctor: без рынка CN ничего нового ───────────────────────────────────────

class TestWithoutMarket(Site):
    def test_no_findings_and_a_hint_when_zh_pages_exist(self):
        self.bilingual(zh_head=FONTS, robots="User-agent: Baiduspider\nDisallow: /\n")
        code, out, net = self.doctor("--sitemap", self.sitemap())
        self.assertEqual(code, 0)
        net.assert_not_called()
        self.assertFalse([i for i in self.found() if i["code"] in CODES])
        self.assertNotIn("china", self.data())
        self.assertIn("doctor --market CN", out)
        self.assertNotIn("Китай и Baidu", out)

    def test_no_hint_without_zh_pages(self):
        self.page("index.html", html("en", "Lumenly", EN_TEXT, head=FONTS))
        code, out, _ = self.doctor("--sitemap", self.sitemap())
        self.assertEqual(code, 0)
        self.assertNotIn("--market CN", out)
        self.assertFalse([i for i in self.found() if i["code"] in CODES])

    def test_js_shell_message_is_unchanged(self):
        self.page("zh-cn/index.html", '<html lang="zh-CN"><body><div id="root"></div>'
                                      '<script type="module" src="/a.js"></script></body></html>')
        code, _, _ = self.doctor("--sitemap", self.sitemap())
        self.assertEqual(code, 0)
        shell = self.found("js-shell")
        self.assertEqual(len(shell), 1)
        self.assertNotIn("Baidu", shell[0]["message"])

    def sitemap(self):
        path = os.path.join(self.dir, "sitemap.xml")
        write(path, '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                    f"<url><loc>{SITE}/</loc></url></urlset>")
        return path


# ── doctor --market CN ───────────────────────────────────────────────────────

class TestMarketCN(Site):
    def test_market_alone_is_enough_input(self):
        self.bilingual()
        code, out, net = self.doctor("--market", "CN")
        self.assertEqual(code, 0, self.err)
        net.assert_not_called()
        self.assertIn("Китай и Baidu (--market CN): китайских страниц 1", out)
        self.assertIn("проверь спрос", out)
        self.assertIn("Baidu Index", out)

    def test_blocked_assets_only_on_zh_pages(self):
        self.bilingual(zh_head=FONTS + GTAG, en_head=FONTS)
        self.doctor("--market", "cn")
        found = self.found("cn-blocked-asset")
        self.assertEqual([i["url"] for i in found], [f"{SITE}/zh-cn/"])
        self.assertEqual(found[0]["level"], "warning")
        self.assertIn("fonts.googleapis.com (Google Fonts)", found[0]["message"])
        self.assertIn("на своём домене", found[0]["message"])

    def test_no_zh_pages_honest_note(self):
        self.page("index.html", html("en", "Lumenly", EN_TEXT, head=FONTS))
        code, out, _ = self.doctor("--market", "CN")
        self.assertEqual(code, 0)
        self.assertIn("китайских страниц (zh-*) нет", out)
        self.assertFalse(self.found("cn-blocked-asset"))
        self.assertFalse(self.found("zh-hreflang-missing"))
        self.assertTrue(any("китайских страниц (zh-*) нет" in n for n in self.data()["notes"]))
        self.assertEqual(self.data()["china"]["zh"], 0)

    def test_baiduspider_blocked_on_zh_pages(self):
        self.bilingual(robots="User-agent: Baiduspider\nDisallow: /zh-cn/\n\n"
                              "User-agent: *\nAllow: /\n")
        self.doctor("--market", "CN")
        found = self.found("baiduspider-blocked")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["level"], "critical")
        self.assertIn("Disallow: /zh-cn/", found[0]["message"])

    def test_baiduspider_follows_star_group(self):
        self.bilingual(robots="User-agent: Googlebot\nAllow: /\n\n"
                              "User-agent: *\nDisallow: /zh-cn/\n")
        self.doctor("--market", "CN")
        self.assertEqual([i["level"] for i in self.found("baiduspider-blocked")], ["critical"])

    def test_partial_block_is_a_warning(self):
        self.bilingual(robots="User-agent: Baiduspider\nDisallow: /zh-cn/a/\n")
        self.page("zh-cn/a/index.html", html("zh-CN", "页面 A", ZH_TEXT))
        self.doctor("--market", "CN")
        self.assertEqual([i["level"] for i in self.found("baiduspider-blocked")], ["warning"])

    def test_open_robots_gives_nothing(self):
        self.bilingual(robots="User-agent: *\nAllow: /\n")
        self.doctor("--market", "CN")
        self.assertFalse(self.found("baiduspider-blocked"))

    def test_without_robots_it_says_so(self):
        self.bilingual()
        self.doctor("--market", "CN")
        self.assertTrue(any("Baiduspider не проверялся" in n for n in self.data()["notes"]))

    def test_baidu_not_verified_and_verified(self):
        self.bilingual()
        self.doctor("--market", "CN")
        found = self.found("baidu-not-verified")
        self.assertEqual([(i["level"], i["url"]) for i in found], [("info", "")])
        # meta на главной
        self.page("zh-cn/index.html", html(
            "zh-CN", "Lumenly 工具", ZH_TEXT,
            head='<meta name="baidu-site-verification" content="codeva-abc123">'))
        self.doctor("--market", "CN")
        self.assertFalse(self.found("baidu-not-verified"))

    def test_verification_file(self):
        self.bilingual()
        write(os.path.join(self.site, "baidu_verify_codeva-abc123.html"), "abc123")
        self.doctor("--market", "CN")
        self.assertFalse(self.found("baidu-not-verified"))

    def test_zh_hreflang_missing_once(self):
        # Перевод по тому же пути: общая hreflang-missing уже сказала — своей нет.
        self.bilingual()
        self.doctor("--market", "CN")
        self.assertTrue([i for i in self.found("hreflang-missing")
                         if i["url"] == f"{SITE}/zh-cn/"])
        self.assertFalse(self.found("zh-hreflang-missing"))

    def test_zh_hreflang_missing_on_its_own_path(self):
        # Китайская версия под своим путём: общая проверка пары не видит.
        self.page("index.html", html("en", "Lumenly", EN_TEXT,
                                     hreflang=[("en", "/"), ("fr", "/fr/")],
                                     body='<a href="/zh/gongju/">中文</a><a href="/fr/">FR</a>'))
        self.page("fr/index.html", html("fr", "Lumenly", "Lumenly est un outil pour les "
                                        "petites équipes qui planifient leur travail.",
                                        hreflang=[("en", "/"), ("fr", "/fr/")]))
        self.page("zh/gongju/index.html", html("zh-CN", "Lumenly 工具", ZH_TEXT))
        self.doctor("--market", "CN")
        found = self.found("zh-hreflang-missing")
        self.assertEqual([(i["url"], i["level"]) for i in found],
                         [(f"{SITE}/zh/gongju/", "warning")])
        self.assertIn("zh-cn", found[0]["message"])

    def test_zh_only_site_needs_no_hreflang(self):
        self.page("index.html", html("zh-CN", "Lumenly 工具", ZH_TEXT))
        self.page("a/index.html", html("zh-CN", "页面 A", ZH_TEXT + "第二页。"))
        self.doctor("--market", "CN")
        self.assertFalse(self.found("zh-hreflang-missing"))

    def test_js_shell_on_zh_cn_explains_baidu(self):
        shell = ('<html lang="{0}"><body><div id="root"></div>'
                 '<script type="module" src="/a.js"></script></body></html>')
        self.page("zh-cn/index.html", shell.format("zh-CN"))
        self.page("zh-tw/index.html", shell.format("zh-TW"))
        code, out, _ = self.doctor("--market", "CN")
        self.assertEqual(code, 0)
        found = {i["url"]: i for i in self.found("js-shell")}
        self.assertEqual(found[f"{SITE}/zh-cn/"]["level"], "critical")
        self.assertIn("Baiduspider исполняет JavaScript хуже", found[f"{SITE}/zh-cn/"]["message"])
        self.assertNotIn("Baidu", found[f"{SITE}/zh-tw/"]["message"])
        self.assertEqual(sum(1 for i in self.found("js-shell")), 2)
        self.assertIn("js-shell на страницах для материка: 1", out)

    def test_market_from_config(self):
        self.bilingual(zh_head=FONTS)
        write(os.path.join(self.site, "indexgap.json"), json.dumps({"markets": ["CN"]}))
        code, out, _ = self.doctor("--config", os.path.join(self.site, "indexgap.json"))
        self.assertEqual(code, 0, self.err)
        self.assertTrue(self.found("cn-blocked-asset"))
        self.assertIn("Китай и Baidu", out)

    def test_other_market_flag_is_named(self):
        self.bilingual()
        code, out, _ = self.doctor("--market", "CN,KZ")
        self.assertEqual(code, 0)
        self.assertIn("--market KZ", out)


# ── хостинг по заголовкам --probe-bots ───────────────────────────────────────

def fake_fetch(headers):
    def fetch(url, agent):
        return 200, dict(headers) if agent == crawlers.PROBE_BROWSER else {}, "<title>L</title>"
    return fetch


class TestHostRisk(Site):
    def test_vercel_by_header(self):
        self.bilingual()
        code, out, net = self.doctor("--market", "CN", "--probe-bots",
                                     fetch=fake_fetch({"X-Vercel-Id": "fra1::abc"}))
        self.assertEqual(code, 0)
        found = self.found("cn-host-risk")
        self.assertEqual([(i["level"], i["url"]) for i in found], [("info", "")])
        self.assertIn("x-vercel-id: fra1::abc", found[0]["message"])
        self.assertIn("21.11.2026", found[0]["message"])
        self.assertIn("抓取诊断", found[0]["message"])
        self.assertNotIn("Хостинг не проверялся", out)

    def test_server_header(self):
        self.assertEqual(china.vercel_evidence({"Server": "Vercel"}), "server: Vercel")
        self.assertEqual(china.vercel_evidence({"Server": "nginx"}), "")
        self.assertEqual(china.vercel_evidence({}), "")

    def test_other_host_gives_nothing(self):
        self.bilingual()
        self.doctor("--market", "CN", "--probe-bots", fetch=fake_fetch({"Server": "nginx"}))
        self.assertFalse(self.found("cn-host-risk"))

    def test_no_network_without_the_flag(self):
        self.bilingual()
        code, out, net = self.doctor("--market", "CN")
        self.assertEqual(code, 0)
        net.assert_not_called()
        self.assertFalse(self.found("cn-host-risk"))
        self.assertIn("Хостинг не проверялся", out)

    def test_probe_keeps_hosting_headers_only(self):
        result = crawlers.probe_bots(SITE, fetch=fake_fetch(
            {"Server": "Vercel", "X-Vercel-Id": "x", "Set-Cookie": "secret=1"}))
        self.assertEqual(result["browser"]["headers"], {"server": "Vercel", "x-vercel-id": "x"})


# ── отправка в Baidu ─────────────────────────────────────────────────────────

class FakeResponse(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class TestBaiduPush(Site):
    TOKEN = "s3cr3t-token-123"

    def setUp(self):
        super().setUp()
        self.bilingual(robots="User-agent: *\nAllow: /\n")
        self.page("zh-cn/a/index.html", html("zh-CN", "页面 A", ZH_TEXT,
                                             body='<a href="/zh-cn/">首页</a>'))

    def test_dry_run_counts_and_sends_nothing(self):
        with mock.patch("indexgap.publish._open", side_effect=AssertionError) as opened:
            code, out, _ = self.doctor("--market", "CN")
        self.assertEqual(code, 0)
        opened.assert_not_called()
        self.assertIn("пробный прогон: 2 URL ушли бы в Baidu", out)
        self.assertIn(f"{SITE}/zh-cn/a/", out)
        self.assertNotIn(f"{SITE}/en/", out.split("Baidu push")[1])
        self.assertEqual(self.data()["china"]["push"], {"urls": 2, "sent": False})

    def test_send_needs_market(self):
        code, _, _ = self.doctor("--send", env={china.TOKEN_ENV: self.TOKEN})
        self.assertEqual(code, 2)
        self.assertIn("--market CN", self.err)

    def test_send_needs_token(self):
        with mock.patch.dict(os.environ, {china.TOKEN_ENV: ""}):
            code, _, _ = self.doctor("--market", "CN", "--send")
        self.assertEqual(code, 2)
        self.assertIn("BAIDU_PUSH_TOKEN", self.err)
        self.assertFalse(os.path.exists(self.out[:-5] + ".json"))

    def test_send(self):
        answer = {"remain": 98, "success": 2}
        with mock.patch("indexgap.publish._open",
                        return_value=FakeResponse(json.dumps(answer).encode())) as opened:
            code, out, _ = self.doctor("--market", "CN", "--send",
                                       env={china.TOKEN_ENV: self.TOKEN})
        self.assertEqual(code, 0, self.err)
        req = opened.call_args[0][0]
        self.assertTrue(req.full_url.startswith("http://data.zz.baidu.com/urls?site="))
        self.assertIn("site=https://lumenly.example", req.full_url)
        self.assertIn(f"token={self.TOKEN}", req.full_url)
        self.assertEqual(req.get_header("Content-type"), "text/plain")
        self.assertEqual(req.data.decode().splitlines(), [f"{SITE}/zh-cn/", f"{SITE}/zh-cn/a/"])
        self.assertIn("Baidu принял 2 из 2; осталось квоты на сегодня: 98", out)
        self.assertNotIn(self.TOKEN, out)
        self.assertNotIn(self.TOKEN, json.dumps(self.data()))
        push = self.data()["china"]["push"]
        self.assertEqual((push["sent"], push["accepted"], push["remain"]), (True, 2, 98))

    def test_robots_closed_pages_are_not_sent(self):
        self.page("robots.txt", "User-agent: Baiduspider\nDisallow: /zh-cn/a/\n")
        urls = []

        def opened(req, timeout=30):
            urls.extend(req.data.decode().splitlines())
            return FakeResponse(b'{"remain": 5, "success": 1}')
        with mock.patch("indexgap.publish._open", side_effect=opened):
            self.doctor("--market", "CN", "--send", env={china.TOKEN_ENV: self.TOKEN})
        self.assertEqual(urls, [f"{SITE}/zh-cn/"])

    def test_bad_token_is_explained_and_not_printed(self):
        error = urllib.error.HTTPError(
            "http://data.zz.baidu.com/urls", 401, "Unauthorized", {},
            io.BytesIO(b'{"error":401,"message":"token is not valid"}'))
        with mock.patch("indexgap.publish._open", side_effect=error):
            code, out, _ = self.doctor("--market", "CN", "--send",
                                       env={china.TOKEN_ENV: self.TOKEN})
        self.assertEqual(code, 1)
        self.assertIn("ключ BAIDU_PUSH_TOKEN не подходит к этому сайту", out)
        self.assertNotIn(self.TOKEN, out)

    def test_quota_stops_batches(self):
        urls = [f"{SITE}/zh-cn/{i}/" for i in range(china.BAIDU_BATCH + 5)]
        calls = []

        def opened(req, timeout=30):
            calls.append(req)
            return FakeResponse(b'{"remain": 0, "success": 2000}')
        with mock.patch("indexgap.publish._open", side_effect=opened):
            result = china.submit_baidu(urls, SITE, self.TOKEN, dry_run=False)
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(result["accepted"]), china.BAIDU_BATCH)
        self.assertEqual(result["results"][-1]["status"], "stopped")

    def test_rejected_urls_are_not_accepted(self):
        answer = {"remain": 9, "success": 1, "not_valid": [f"{SITE}/zh-cn/b/"]}
        with mock.patch("indexgap.publish._open",
                        return_value=FakeResponse(json.dumps(answer).encode())):
            result = china.submit_baidu([f"{SITE}/zh-cn/a/", f"{SITE}/zh-cn/b/"], SITE,
                                        self.TOKEN, dry_run=False)
        self.assertEqual(result["accepted"], [f"{SITE}/zh-cn/a/"])
        self.assertEqual(result["remain"], 9)

    def test_dry_run_function(self):
        with mock.patch("indexgap.publish._open", side_effect=AssertionError):
            result = china.submit_baidu([f"{SITE}/zh-cn/"], SITE, self.TOKEN)
        self.assertEqual(result["results"][0]["status"], "dry-run")
        self.assertEqual(result["accepted"], [])


# ── регистрация, документация, английский ────────────────────────────────────

class TestRegistration(unittest.TestCase):
    def test_codes_are_registered(self):
        for code in CODES:
            self.assertIn(code, checks.CODE_WEIGHT)
            self.assertIn(code, report.CODE_HELP)
            self.assertIn(code, repair.FIX)
        for code in ("cn-host-risk", "baidu-not-verified", "baiduspider-blocked"):
            self.assertIn(code, repair.SITE_LEVEL)

    @needs_repo_files("docs")
    def test_docs_pages(self):
        for code in CODES:
            self.assertTrue((ROOT_CHINA133 / "docs" / "checks" / f"{code}.html").is_file(), code)
        doctor_page = (ROOT_CHINA133 / "docs" / "commands" / "doctor.html").read_text(encoding="utf-8")
        self.assertIn("--market", doctor_page)
        self.assertIn("Baidu does not take part in IndexNow", doctor_page)
        self.assertIn("Check the demand first", doctor_page)
        self.assertIn("Baidu's own suggestions", doctor_page)

    def test_data_is_packaged(self):
        pyproject = (ROOT_CHINA133 / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('"data/*.json"', pyproject)
        manifest = (ROOT_CHINA133 / "MANIFEST.in").read_text(encoding="utf-8")
        self.assertIn("recursive-include indexgap/data *.json", manifest)

    def test_no_position_promises(self):
        source = (ROOT_CHINA133 / "indexgap" / "china.py").read_text(encoding="utf-8")
        self.assertNotIn("гарантир", source.replace("не гарантирует", ""))


class TestEnglish(Site):
    def tearDown(self):
        os.environ["INDEXGAP_LANG"] = "ru"
        i18n.set_lang("ru")

    def test_cn_block_is_english_only(self):
        import re
        self.bilingual(zh_head=FONTS, robots="User-agent: Baiduspider\nDisallow: /\n")
        os.environ["INDEXGAP_LANG"] = "en"
        code, out, _ = self.doctor("--market", "CN", "--lang", "en")
        self.assertEqual(code, 0, self.err)
        self.assertIn("China and Baidu (--market CN)", out)
        self.assertIn("check the demand", out)
        self.assertEqual(re.findall(r"[А-Яа-яЁё]", out), [], out)


# ============================================================================
# test_230_markets_languages.py
#
# 2.3.0: недостающие индексы и боты, рынки и языки — арабские в первую очередь.
#
# * региональные индексы Китая и Кореи, Petal, Mojeek и Yep — с ботами и
#   честным уровнем проверки;
# * рынки: арабские страны и группы `ARAB` и `GCC`, Тайвань с Bing за 10%,
#   Китай с 360 Search;
# * даты на арабском (оба набора месяцев, восточные цифры), нидерландском,
#   чешском и китайском — в ячейках данных и на странице; хиджра — не факт;
# * арабские валюты: коды ISO, слова и сокращения через точку;
# * hreflang: `ar-KSA`, `ar-AR`, `no` и `nb` на разных страницах;
# * огласовки, хамза и татвиль не делают заголовки разными;
# * rtl-no-dir: арабская страница без `dir="rtl"`.
# ============================================================================


SITE_MARKETSLANGUAGES230 = "https://demo.example"
AR = ("تقدم هذه الصفحة شرحا مفصلا لخطوات التقديم على التأشيرة والمستندات المطلوبة "
      "والرسوم ومدة المعالجة لكل نوع من أنواع الطلبات. ") * 4
HE = "בעמוד הזה מוסבר איך להגיש בקשה, אילו מסמכים צריך ומה משך הטיפול בכל סוג של בקשה. " * 4
EN = "This page explains how to apply, which documents are needed and how long it takes. " * 4


def html_marketslanguages230(text, lang="ar", html_attr="", body_attr="", head=""):
    attr = f' lang="{lang}"' if lang is not None else ""
    return (f"<!doctype html><html{attr}{html_attr}><head><meta charset='utf-8'>"
            f"<title>صفحة</title>{head}</head><body{body_attr}><main><h1>عنوان</h1>"
            f"<p>{text}</p></main></body></html>")


class SiteMarketsLanguages230(unittest.TestCase):
    def pages(self, files):
        root = tempfile.mkdtemp(prefix="indexgap-230-")
        self.addCleanup(shutil.rmtree, root, True)
        for name, text in files.items():
            path = os.path.join(root, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        return core.load_pages(root, SITE_MARKETSLANGUAGES230)[0]


class NewIndexes(unittest.TestCase):
    IDS = ("petal", "sogou", "so360", "shenma", "daum", "mojeek", "yep")

    def test_indexes_exist_with_scope(self):
        for index in self.IDS:
            with self.subTest(index=index):
                info = engines_map.index_info(index)
                self.assertTrue(info.get("title"))
        for index in ("petal", "sogou", "so360", "shenma", "daum"):
            self.assertEqual(engines_map.index_info(index)["scope"], "regional")
        for index in ("mojeek", "yep"):
            self.assertEqual(engines_map.index_info(index)["scope"], "independent")

    def test_webmaster_consoles_are_named_but_not_read(self):
        for index in ("petal", "sogou", "so360", "shenma", "daum"):
            with self.subTest(index=index):
                info = engines_map.index_info(index)
                self.assertTrue(info["webmaster"]["url"].startswith("https://"))
                self.assertFalse(info.get("console"))

    def test_independent_indexes_are_never_required(self):
        for codes in (["WW"], ["US"], ["DE"]):
            rows = {r["index"] for r in engines_map.relevant(codes)}
            self.assertNotIn("mojeek", rows)
            self.assertNotIn("yep", rows)

    def test_bot_user_agents_identify(self):
        agents = {
            "Mozilla/5.0 (compatible; PetalBot;+https://webmaster.petalsearch.com/site/petalbot)":
                ("PetalBot", "petal"),
            "Sogou web spider/4.0(+http://www.sogou.com/docs/help/webmasters.htm#07)":
                ("Sogou web spider", "sogou"),
            "Mozilla/5.0 (compatible; 360Spider)": ("360Spider", "so360"),
            "Mozilla/5.0 YisouSpider": ("YisouSpider", "shenma"),
            "Mozilla/5.0 (compatible; Daumoa/4.0)": ("Daumoa", "daum"),
            "Mozilla/5.0 (compatible; AhrefsBot/7.0; +http://ahrefs.com/robot/)":
                ("AhrefsBot", "yep"),
            "Mozilla/5.0 (compatible; YepBot/1.0; +http://yep.com/yepbot/)": ("YepBot", "yep"),
        }
        for agent, (name, index) in agents.items():
            with self.subTest(agent=agent):
                self.assertEqual(crawlers.identify(agent)[0], name)
                self.assertEqual(engines_map.index_of_bot(name), index)

    def test_unread_bots_are_marked_not_verified(self):
        by_name = {b["name"]: b for b in crawlers.REGISTRY}
        for name in ("PetalBot", "Sogou web spider", "YisouSpider", "Daumoa"):
            with self.subTest(bot=name):
                bot = by_name[name]
                self.assertEqual(bot["checked"], "not-verified")
                # Список адресов и rDNS без прочитанной страницы не выдумываются.
                self.assertFalse(bot.get("ip_ranges"))
                self.assertFalse(bot.get("rdns"))
        # 360 пишет, что его паук не проверяется nslookup: rDNS у него нет.
        self.assertEqual(by_name["360Spider"]["checked"], "official-page")
        self.assertFalse(by_name["360Spider"].get("rdns"))
        for name in ("AhrefsBot", "YepBot"):
            self.assertEqual(by_name[name]["checked"], "official-page-search")
            self.assertEqual(by_name[name]["verified_at"], "2026-12-05")

    def test_shenma_and_daum_list_no_bots_without_a_source(self):
        for index in ("shenma", "daum"):
            self.assertEqual(engines_map.bots_of(index), [])
            self.assertTrue(engines_map.index_info(index).get("bots_note"))


class Markets(unittest.TestCase):
    ARAB = ["SA", "AE", "EG", "QA", "KW", "BH", "OM", "JO", "MA", "DZ", "TN", "IQ", "LB"]

    def test_arab_group(self):
        self.assertEqual(markets.parse("ARAB"), (self.ARAB, []))
        self.assertEqual(markets.parse("gcc"), (["SA", "AE", "QA", "KW", "BH", "OM"], []))

    def test_group_and_alias_do_not_repeat(self):
        good, bad = markets.parse("KSA,GCC,EG")
        self.assertEqual(good, ["SA", "AE", "QA", "KW", "BH", "OM", "EG"])
        self.assertEqual(bad, [])

    def test_unknown_note_lists_groups(self):
        self.assertIn("ARAB", markets.unknown_note(["XX"]))

    def test_every_arab_market_has_a_dated_source_and_a_script_note(self):
        for code in self.ARAB:
            with self.subTest(code=code):
                country = markets.country(code)
                self.assertTrue(country["date"].startswith("2026"))
                self.assertTrue(country["source"])
                self.assertIn("урду", country["note"])
                self.assertEqual(country["indexes"][0]["index"], "google")

    def test_taiwan_needs_bing(self):
        rows = {r["index"]: r for r in engines_map.relevant(["TW"])}
        self.assertGreaterEqual(rows["bing"]["market"]["share"], 10)

    def test_china_has_360_and_sogou(self):
        rows = {r["index"] for r in engines_map.relevant(["CN"])}
        self.assertTrue({"baidu", "so360", "sogou"} <= rows)
        self.assertNotIn("yandex", {i["index"] for i in markets.country("CN")["indexes"]})

    def test_korea_has_daum(self):
        self.assertIn("daum", {i["index"] for i in markets.country("KR")["indexes"]})

    def test_google_ai_answers_in_arabic_markets(self):
        for feature in ("ai_overviews", "ai_mode"):
            self.assertTrue(ai_languages.since(feature, "ar"))
            for code in self.ARAB:
                self.assertTrue(ai_languages.available_in(feature, code), (feature, code))


class Dates(unittest.TestCase):
    def test_dates_in_data_cells(self):
        cases = {
            "15 марта 2026": ("2026", "3", "15"),
            "15. März 2026": ("2026", "3", "15"),
            "15 maart 2026": ("2026", "3", "15"),
            "15. března 2026": ("2026", "3", "15"),
            "2026年3月15日": ("2026", "3", "15"),
            "١٥ مارس ٢٠٢٦": ("2026", "3", "15"),
            "15 كانون الثاني 2026": ("2026", "1", "15"),
            "15 جانفي 2026": ("2026", "1", "15"),
            "15 غشت 2026": ("2026", "8", "15"),
        }
        for text, parts in cases.items():
            with self.subTest(text=text):
                self.assertEqual([d[2] for d in content._dates_in(text)], [parts])
                self.assertEqual([d[2] for d in content._date_spans(text)], [parts])

    def test_levantine_month_with_any_spacing(self):
        self.assertEqual(content._local_month("كانون   الثاني"), "1")
        self.assertEqual(content._local_month("آذار"), "3")

    def test_hijri_date_is_not_a_fact(self):
        found = content._numbers_in("صدر القرار في 15 رمضان 1447 هـ ويستغرق 3 أشهر", None)
        self.assertNotIn("15", found)
        self.assertNotIn("1447", found)


class Currencies(unittest.TestCase):
    def test_arabic_symbols(self):
        for symbol, code in (("د.إ", "AED"), ("ر.س", "SAR"), ("ج.م", "EGP"), ("د.ك", "KWD"),
                             ("د.ب", "BHD"), ("ر.ع", "OMR"), ("ر.ق", "QAR"), ("د.أ", "JOD"),
                             ("د.م", "MAD"), ("د.ج", "DZD"), ("د.ت", "TND"), ("ل.ل", "LBP"),
                             ("د.ع", "IQD")):
            with self.subTest(symbol=symbol):
                self.assertEqual(facts._kind(symbol), code)

    def test_codes_and_words(self):
        for unit, code in (("KWD", "KWD"), ("BHD", "BHD"), ("OMR", "OMR"), ("JOD", "JOD"),
                           # Слово без страны — семья, а не валюта (2.4): её уточняет
                           # контекст страницы, см. test_pages_scripts.py.
                           ("درهم", "DIRHAM"), ("جنيه", "JUNAYH"), ("جنيهات", "JUNAYH")):
            with self.subTest(unit=unit):
                self.assertEqual(facts._kind(unit), code)

    def test_symbol_price_and_iso_price_are_one_fact(self):
        page, data = {}, {}
        facts._facts_in("الاشتراك 250 د.إ شهريا", page)
        facts._facts_in("Subscription AED 250 per month", data)
        self.assertIn("250", page.get("AED", {}))
        self.assertIn("250", data.get("AED", {}))

    def test_mad_is_case_sensitive(self):
        found = content._numbers_in("They went mad 20 times", None)
        self.assertNotEqual(facts._kind(found.get("20", "")), "MAD")
        found = content._numbers_in("Le prix est 200 MAD", None)
        self.assertEqual(facts._kind(found.get("200", "")), "MAD")


class Hreflang(unittest.TestCase):
    def test_alpha3_region(self):
        self.assertIn("`ar-SA`", hreflang.check_tag("ar-KSA"))
        self.assertIn("`en-AE`", hreflang.check_tag("en-UAE"))
        self.assertIn("`ar-EG`", hreflang.check_tag("ar-EGY"))

    def test_language_doubled_as_region(self):
        message = hreflang.check_tag("ar-AR")
        self.assertIn("Argentina", message)
        self.assertIn("`ar`", message)
        self.assertIn("`bn`", hreflang.check_tag("bn-BN"))

    def test_real_arabic_regions_pass(self):
        for code in ("ar", "ar-SA", "ar-AE", "ar-EG", "ar-MA", "x-default", "es-ES", "de-DE"):
            with self.subTest(code=code):
                self.assertEqual(hreflang.check_tag(code), "")

    def test_same_readers(self):
        self.assertEqual(hreflang.same_readers(["no", "nb", "ar"]), [("no", "nb")])
        self.assertEqual(hreflang.same_readers(["ar", "ar-SA"]), [])


class ArabicFolding(unittest.TestCase):
    def test_fold(self):
        # Ключ сравнения, не текст для показа: с 2.4 ещё и ة→ه, ى→ي.
        self.assertEqual(core.fold_arabic("إِسْتِشَارَة مـــجانية"), "استشاره مجانيه")
        self.assertEqual(core.fold_arabic("Café"), "Café")

    def test_title_and_h1_with_harakat_are_close(self):
        self.assertFalse(_title_h1_apart("استشارة مجانية للتأشيرة",
                                         "اِسْتِشَارَة مَجَّانِيَّة للتأشيرة"))

    def test_duplicate_titles_ignore_harakat_and_tatweel(self):
        root = tempfile.mkdtemp(prefix="indexgap-230-")
        self.addCleanup(shutil.rmtree, root, True)
        for rel, title in (("a/index.html", "خدمات التأشيرة في دبي"),
                           ("b/index.html", "خَدَمَات التأشـــيرة في دُبَي")):
            os.makedirs(os.path.join(root, os.path.dirname(rel)), exist_ok=True)
            with open(os.path.join(root, rel), "w", encoding="utf-8") as fh:
                fh.write(f"<!doctype html><html lang='ar' dir='rtl'><head><title>{title}"
                         f"</title></head><body><p>{AR}{rel}</p></body></html>")
        pages = core.load_pages(root, SITE_MARKETSLANGUAGES230)[0]
        issues = checks.technical_issues(pages)
        self.assertEqual(len([i for i in issues if i[2] == "duplicate-title"]), 2)


class RtlDirection(SiteMarketsLanguages230):
    def found(self, files):
        return [i for i in signals.rtl_direction(self.pages(files)) if i[2] == "rtl-no-dir"]

    def test_arabic_without_dir(self):
        found = self.found({"index.html": html_marketslanguages230(AR)})
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0][:2], ("warning", SITE_MARKETSLANGUAGES230 + "/"))
        self.assertIn("(ar)", found[0][3])

    def test_explicit_ltr(self):
        found = self.found({"index.html": html_marketslanguages230(AR, html_attr=' dir="ltr"')})
        self.assertEqual(len(found), 1)
        self.assertIn('объявляет dir="ltr"', found[0][3])

    def test_rtl_on_html_or_body_or_css(self):
        for kw in ({"html_attr": ' dir="rtl"'}, {"body_attr": " dir='rtl'"},
                   {"head": "<style>body{direction: rtl}</style>"},
                   {"html_attr": ' dir="auto"'}):
            with self.subTest(**kw):
                self.assertEqual(self.found({"index.html": html_marketslanguages230(AR, **kw)}), [])

    def test_no_lang_judged_by_text(self):
        found = self.found({"index.html": html_marketslanguages230(AR, lang=None)})
        self.assertEqual(len(found), 1)
        self.assertIn("по тексту", found[0][3])

    def test_hebrew_and_persian(self):
        self.assertEqual(len(self.found({"index.html": html_marketslanguages230(HE, lang="he")})), 1)
        self.assertEqual(len(self.found({"index.html": html_marketslanguages230(AR, lang="fa-IR")})), 1)

    def test_ltr_languages_and_latin_script_are_skipped(self):
        self.assertEqual(self.found({"index.html": html_marketslanguages230(EN, lang="en")}), [])
        self.assertEqual(self.found({"index.html": html_marketslanguages230(EN, lang="az-Latn")}), [])
        self.assertEqual(self.found({"index.html": html_marketslanguages230(EN, lang=None)}), [])

    def test_wired_into_run_all(self):
        pages = self.pages({"index.html": html_marketslanguages230(AR)})
        issues = checks.run_all(pages, SITE_MARKETSLANGUAGES230 + "/")["issues"]
        self.assertIn("rtl-no-dir", {i[2] for i in issues})

    def test_code_is_registered(self):
        from indexgap import findings, repair, report
        self.assertIn("rtl-no-dir", checks.CODE_WEIGHT)
        self.assertIn("rtl-no-dir", report.CODE_HELP)
        self.assertIn("rtl-no-dir", repair.FIX)
        self.assertIn("rtl-no-dir", str(findings.FAMILIES))


if __name__ == "__main__":
    unittest.main()
