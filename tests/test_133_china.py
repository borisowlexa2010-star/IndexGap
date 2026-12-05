# -*- coding: utf-8 -*-
"""
1.33, `doctor --market CN`: готовность к Китаю и Baidu.

Только проверки готовности. Страничные находки — только на китайских страницах
(`zh-*`, язык — как у проверок hreflang: `<html lang>`, без него — префикс
адреса). Без `--market CN` (или `"markets": ["CN"]`) новых находок нет вовсе.
Заголовки хостинга — только из запроса `--probe-bots`; отправка в Baidu —
только с `--send`, без него пробный прогон. Сеть в тестах запрещена
(`nonetwork`), ответы Baidu и сайта подменены.
"""

import io
import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

import language  # noqa: F401  — закрепляет русский язык вывода
from helpers import needs_repo_files, write
from indexgap import checks, china, cli, crawlers, i18n, repair, report

SITE = "https://lumenly.example"
ROOT = pathlib.Path(__file__).resolve().parent.parent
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
        self.assertIn("subclass 600", out)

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
            self.assertTrue((ROOT / "docs" / "checks" / f"{code}.html").is_file(), code)
        doctor_page = (ROOT / "docs" / "commands" / "doctor.html").read_text(encoding="utf-8")
        self.assertIn("--market", doctor_page)
        self.assertIn("Baidu does not take part in IndexNow", doctor_page)
        self.assertIn("Check the demand first", doctor_page)
        self.assertIn("subclass 600", doctor_page)

    def test_data_is_packaged(self):
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('"data/*.json"', pyproject)
        manifest = (ROOT / "MANIFEST.in").read_text(encoding="utf-8")
        self.assertIn("recursive-include indexgap/data *.json", manifest)

    def test_no_position_promises(self):
        source = (ROOT / "indexgap" / "china.py").read_text(encoding="utf-8")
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


if __name__ == "__main__":
    unittest.main()
