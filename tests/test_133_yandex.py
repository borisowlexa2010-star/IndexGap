# -*- coding: utf-8 -*-
"""
1.33: Яндекс, Baidu, IndexNow.

* `yandex-additional-blocked` — своя находка за YandexAdditional, без второй
  `ai-crawler-blocked` на ту же строку robots.txt.
* `notify --yandex-recrawl` — очередь переобхода Вебмастера в пределах
  квоты из API, токен из YANDEX_WEBMASTER_TOKEN, без --send сети нет.
* Wordstat: справка в `sources` и понятные слова для 509 от API Директа.
* Baiduspider в логах и его проверка по DNS.
* IndexNow: эндпоинт, участники и лимит батча — данные, поведение прежнее.

Сеть закрыта (`nonetwork`), запросы к API подменены.
"""

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401
from helpers import needs_repo_files

from indexgap import (aeo, checks, cli, crawlers, engines, publish, refdata, repair, report,
                      sources, yandex_webmaster)
from indexgap.core import SourceError

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://keystone.example"
PAGE = ("<!doctype html><html lang=\"ru\"><head><title>{t}</title></head><body><main>"
        "<h1>{t}</h1><p>Текст страницы {t}.</p></main></body></html>")


def robots_issues(text):
    d = tempfile.mkdtemp(prefix="indexgap-133y-")
    try:
        path = os.path.join(d, "robots.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return aeo.check_robots(aeo.read_robots(path))
    finally:
        shutil.rmtree(d, True)


class TestYandexAdditional(unittest.TestCase):
    ROBOTS = ("User-agent: *\nAllow: /\n\nUser-agent: YandexAdditional\nDisallow: /\n\n"
              f"Sitemap: {SITE}/sitemap.xml\n")

    def test_own_finding_and_no_double(self):
        issues = robots_issues(self.ROBOTS)
        codes = [i[2] for i in issues]
        self.assertEqual(codes.count("yandex-additional-blocked"), 1)
        self.assertNotIn("ai-crawler-blocked", codes)
        level, where, _, message = [i for i in issues
                                    if i[2] == "yandex-additional-blocked"][0]
        self.assertEqual((level, where), ("warning", "robots.txt"))
        self.assertIn("Алиса AI", message)

    def test_other_ai_blocks_stay_ai_crawler_blocked(self):
        issues = robots_issues(self.ROBOTS + "\nUser-agent: GPTBot\nDisallow: /\n")
        self.assertEqual(sorted(i[2] for i in issues if "blocked" in i[2]),
                         ["ai-crawler-blocked", "yandex-additional-blocked"])
        self.assertTrue(any(i[2] == "ai-crawler-blocked" and i[3].startswith("gptbot")
                            for i in issues))
        self.assertFalse(any(i[2] == "ai-crawler-blocked" and "yandexadditional" in i[3]
                             for i in issues))

    def test_open_robots_gives_nothing(self):
        issues = robots_issues(f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n")
        self.assertFalse([i for i in issues if i[2] == "yandex-additional-blocked"])

    def test_registered(self):
        code = "yandex-additional-blocked"
        self.assertIn(code, checks.CODE_WEIGHT)
        self.assertIn(code, report.CODE_HELP)
        self.assertIn(code, repair.FIX)
        self.assertIn(code, repair.SITE_LEVEL)
        # Выключается вместе с остальными проверками robots.txt (--no-aeo).
        self.assertIn(code, cli.AEO_CODES)

    @needs_repo_files("docs")
    def test_docs_page(self):
        code = "yandex-additional-blocked"
        self.assertTrue(os.path.exists(os.path.join(ROOT, "docs", "checks", code + ".html")))

    def test_ignore_accepts_the_new_code(self):
        issues = robots_issues(self.ROBOTS)
        kept, accepted = checks.apply_ignore(issues, {"yandex-additional-blocked": True})
        self.assertEqual([i[2] for i in accepted], ["yandex-additional-blocked"])


class FakeWebmaster:
    """API Вебмастера в памяти: user, hosts, quota, queue."""

    def __init__(self, remainder=2, queue_status=None, hosts=None):
        self.remainder = remainder
        self.queue_status = queue_status or {}
        self.hosts = hosts if hosts is not None else [
            {"host_id": "https:keystone.example:443",
             "ascii_host_url": "https://keystone.example/"}]
        self.calls = []

    def __call__(self, method, url, body=None):
        self.calls.append((method, url, body))
        if url.endswith("/user"):
            return 200, {"user_id": 42}
        if url.endswith("/hosts"):
            return 200, {"hosts": self.hosts}
        if url.endswith("/recrawl/quota"):
            return 200, {"daily_quota": 30, "quota_remainder": self.remainder}
        if url.endswith("/recrawl/queue"):
            status = self.queue_status.get(body["url"], 202)
            if status == "boom":
                raise TimeoutError("read timed out")
            if 200 <= status < 300:
                return status, {"task_id": "t-" + body["url"][-2:]}
            return status, {"error_code": "ERR", "error_message": "nope"}
        return 404, {}


class TestRecrawl(unittest.TestCase):
    URLS = [f"{SITE}/a/", f"{SITE}/b/", f"{SITE}/c/"]

    def test_dry_run_touches_nothing(self):
        fake = FakeWebmaster()
        result = yandex_webmaster.submit(self.URLS, SITE, dry_run=True, call=fake)
        self.assertEqual(fake.calls, [])
        self.assertEqual(result["left"], self.URLS)

    def test_quota_comes_from_the_api(self):
        fake = FakeWebmaster(remainder=2)
        result = yandex_webmaster.submit(self.URLS, SITE, dry_run=False, call=fake,
                                         token_value="t")
        self.assertEqual(result["sent"], self.URLS[:2])
        self.assertEqual(result["left"], self.URLS[2:])
        self.assertEqual(result["quota"], {"daily_quota": 30, "quota_remainder": 2})
        posts = [c for c in fake.calls if c[0] == "POST"]
        self.assertEqual(len(posts), 2)
        self.assertTrue(posts[0][1].endswith(
            "/v4/user/42/hosts/https%3Akeystone.example%3A443/recrawl/queue"))
        self.assertEqual(posts[0][2], {"url": self.URLS[0]})
        self.assertEqual(result["stopped"], "")

    def test_bad_url_is_skipped_other_errors_stop(self):
        fake = FakeWebmaster(remainder=10, queue_status={self.URLS[0]: 400,
                                                          self.URLS[1]: 429})
        result = yandex_webmaster.submit(self.URLS, SITE, dry_run=False, call=fake,
                                         token_value="t")
        self.assertEqual(result["sent"], [])
        self.assertIn("квота", result["stopped"])
        self.assertEqual(result["left"], self.URLS)
        self.assertEqual(len([c for c in fake.calls if c[0] == "POST"]), 2)

    def test_network_error_keeps_what_was_sent(self):
        fake = FakeWebmaster(remainder=10, queue_status={self.URLS[1]: "boom"})
        result = yandex_webmaster.submit(self.URLS, SITE, dry_run=False, call=fake,
                                         token_value="t")
        self.assertEqual(result["sent"], self.URLS[:1])
        self.assertEqual(result["left"], self.URLS[1:])
        self.assertIn("TimeoutError", result["stopped"])

    def test_unknown_host_is_said(self):
        fake = FakeWebmaster(hosts=[{"host_id": "https:other.example:443",
                                     "ascii_host_url": "https://other.example/"}])
        result = yandex_webmaster.submit(self.URLS, SITE, dry_run=False, call=fake,
                                         token_value="t")
        self.assertIn("keystone.example", result["stopped"])
        self.assertFalse([c for c in fake.calls if c[0] == "POST"])

    def test_token_only_from_environment(self):
        with mock.patch.dict(os.environ, {"YANDEX_WEBMASTER_TOKEN": ""}):
            with self.assertRaises(SourceError):
                yandex_webmaster.submit(self.URLS, SITE, dry_run=False, call=FakeWebmaster())
        self.assertEqual(yandex_webmaster.token_env(), "YANDEX_WEBMASTER_TOKEN")

    def test_http_sends_oauth_header(self):
        seen = {}

        class Resp:
            status = 200

            def read(self):
                return b'{"user_id": 7}'

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake_open(req, timeout=30):
            seen["auth"] = req.get_header("Authorization")
            seen["url"] = req.full_url
            return Resp()

        with mock.patch.object(publish, "_open", side_effect=fake_open):
            status, payload = yandex_webmaster._http("GET", "https://api.webmaster.yandex.net/v4/user", "tok")
        self.assertEqual((status, payload), (200, {"user_id": 7}))
        self.assertEqual(seen["auth"], "OAuth tok")


class TestNotifyRecrawl(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-133n-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.site = os.path.join(self.dir, "public")
        for name in ("index", "a", "b"):
            path = os.path.join(self.site, "" if name == "index" else name, "index.html")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(PAGE.format(t=name))
        self.cache = tempfile.mkdtemp(prefix="indexgap-cache-")
        self.addCleanup(shutil.rmtree, self.cache, True)

    def run_notify(self, *extra, env=None):
        out = io.StringIO()
        with mock.patch.object(engines, "cache_dir", return_value=self.cache), \
                mock.patch.dict(os.environ, env or {}), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = cli.main(["notify", self.site, "--site", SITE, "--key", "k" * 32,
                             "--offline",
                             "--manifest", os.path.join(self.dir, "m.json"), *extra])
        return code, out.getvalue()

    def test_dry_run_says_what_would_be_queued(self):
        with mock.patch.object(yandex_webmaster, "_http",
                               side_effect=AssertionError("пробный прогон вышел в сеть")):
            code, out = self.run_notify("--yandex-recrawl")
        self.assertEqual(code, 0)
        self.assertIn("Яндекс Вебмастер, переобход: 3 URL встали бы в очередь", out)
        self.assertIn("Бесплатно", out)

    def test_send_without_token_stops_before_indexnow(self):
        with mock.patch.object(publish, "submit_indexnow",
                               side_effect=AssertionError("IndexNow ушёл без токена")):
            code, out = self.run_notify("--yandex-recrawl", "--send", "--first",
                                        env={"YANDEX_WEBMASTER_TOKEN": ""})
        self.assertEqual(code, 2)
        self.assertIn("YANDEX_WEBMASTER_TOKEN", out)

    def test_send_queues_within_quota(self):
        fake = FakeWebmaster(remainder=2)

        def accepted(urls, *a, **k):
            return {"results": [{"batch": len(urls), "status": 200}], "accepted": list(urls),
                    "pending": False}

        with mock.patch.object(publish, "submit_indexnow", side_effect=accepted), \
                mock.patch.object(yandex_webmaster, "_http",
                                  side_effect=lambda m, u, t, b=None: fake(m, u, b)):
            code, out = self.run_notify("--yandex-recrawl", "--send", "--first",
                                        env={"YANDEX_WEBMASTER_TOKEN": "tok"})
        self.assertEqual(code, 0, out)
        self.assertIn("суточная квота 30, осталось 2", out)
        self.assertIn("в очередь переобхода: 2 из 3", out)
        self.assertIn("не поместились в квоту: 1", out)

    def test_without_flag_yandex_is_not_called(self):
        def accepted(urls, *a, **k):
            return {"results": [], "accepted": list(urls), "pending": False}

        with mock.patch.object(publish, "submit_indexnow", side_effect=accepted), \
                mock.patch.object(yandex_webmaster, "_http",
                                  side_effect=AssertionError("Яндекс без флага")):
            code, out = self.run_notify("--send", "--first")
        self.assertEqual(code, 0)
        self.assertNotIn("Вебмастер", out)


class TestWordstat(unittest.TestCase):
    def test_reference_has_price_limits_and_date(self):
        info = sources.wordstat()
        self.assertEqual(info["price_rub_per_1000"], 20)
        self.assertEqual(info["limits"], {"per_hour": 100, "per_day": 1000})
        self.assertTrue(info["date"])
        note = sources.wordstat_note()
        self.assertIn("20 ₽", note)
        self.assertIn("100", note)
        self.assertIn("Yandex Cloud Search API", note)

    def test_509_from_direct_is_explained(self):
        text = sources.direct_api_error(509)
        self.assertIn("509", text)
        self.assertIn("18.10.2026", text)
        self.assertIn("Повтор не поможет", text)
        self.assertEqual(sources.direct_api_error(500), "")
        self.assertEqual(sources.direct_api_error("x"), "")


class TestBaidu(unittest.TestCase):
    def test_documented_user_agents_are_baiduspider(self):
        for ua in crawlers.BAIDU_USER_AGENTS:
            name, operator, purpose = crawlers.identify(ua)[:3]
            self.assertEqual((name, operator, purpose),
                             ("Baiduspider", "Baidu", crawlers.SEARCH), ua)

    def test_rdns_domains(self):
        self.assertEqual(crawlers.RDNS["Baiduspider"], ("baidu.com", "baidu.jp"))

    def test_verify_by_dns(self):
        logs = {"bots": {"Baiduspider": {"ips": {"180.76.15.1": 3, "203.0.113.9": 1}}}}

        def rdns(ip, domains):
            self.assertEqual(domains, ("baidu.com", "baidu.jp"))
            return ip.startswith("180.76.")

        result = crawlers.verify(logs, fetch=lambda url: {}, rdns=rdns)
        self.assertIn(("Baiduspider", "203.0.113.9"), result["_spoofed"])
        self.assertNotIn(("Baiduspider", "180.76.15.1"), result["_spoofed"])

    def test_baiduspider_in_a_log(self):
        d = tempfile.mkdtemp(prefix="indexgap-133b-")
        self.addCleanup(shutil.rmtree, d, True)
        path = os.path.join(d, "access.log")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(f'180.76.15.1 - - [02/Nov/2026:10:00:00 +0000] "GET /a/ HTTP/1.1" 200 512 '
                     f'"-" "{crawlers.BAIDU_USER_AGENTS[0]}"\n')
        logs = crawlers.read_logs([path], site=SITE)
        self.assertIn("Baiduspider", logs["bots"])


class TestIndexNowData(unittest.TestCase):
    def test_endpoints_come_from_data(self):
        data = refdata.load("indexnow.json")
        self.assertEqual(publish.INDEXNOW_ENDPOINT, "https://api.indexnow.org/indexnow")
        self.assertEqual(publish.INDEXNOW_ENDPOINT, data["endpoint"])
        self.assertEqual(engines.FALLBACK_PARTICIPANTS, data["participants"])
        self.assertEqual(engines.REGISTRY_URL, data["registry"])

    def test_participants_from_the_faq(self):
        hosts = set(engines.FALLBACK_PARTICIPANTS)
        for name in ("bing", "yandex", "naver", "seznam", "yep", "amazonbot"):
            self.assertIn(name, hosts)
        self.assertEqual(engines.FALLBACK_PARTICIPANTS["amazonbot"],
                         "https://indexnow.amazonbot.amazon/indexnow")
        self.assertNotIn("google", hosts)
        self.assertNotIn("baidu", hosts)

    def test_batch_is_ten_thousand(self):
        self.assertEqual(publish.INDEXNOW_BATCH, 10000)
        urls = [f"{SITE}/p{i}/" for i in range(10001)]
        result = publish.submit_indexnow(urls, SITE, "k" * 32, dry_run=True)
        self.assertEqual([r["batch"] for r in result["results"]], [10000, 1])

    def test_offline_list_is_the_data(self):
        cache = tempfile.mkdtemp(prefix="indexgap-cache-")
        self.addCleanup(shutil.rmtree, cache, True)
        got = engines.fetch_participants(cache_path_dir=cache, offline=True)
        self.assertEqual(got["participants"], refdata.load("indexnow.json")["participants"])

    @needs_repo_files("docs")
    def test_docs_say_google_is_not_in_indexnow(self):
        with open(os.path.join(ROOT, "docs", "commands", "notify.html"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("Google does not take part in IndexNow", text)
        self.assertIn("JobPosting", text)
        self.assertIn("BroadcastEvent", text)
        self.assertIn("several accounts", text)
        self.assertIn("Deploy Hook", text)
        self.assertIn("postbuild", text)

    @needs_repo_files("docs")
    def test_docs_on_vercel_log_mode(self):
        with open(os.path.join(ROOT, "docs", "commands", "doctor.html"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("log mode, not", text)
        self.assertIn("Cloudflare", text)
        self.assertIn("Baiduspider", text)


class TestJsonData(unittest.TestCase):
    def test_data_is_valid_json_with_source_and_date(self):
        for name in ("indexnow.json", "yandex.json"):
            with open(os.path.join(refdata.DATA_DIR, name), encoding="utf-8") as fh:
                data = json.load(fh)
            self.assertTrue(data["source"])
            self.assertTrue(data["date"])


if __name__ == "__main__":
    unittest.main()
