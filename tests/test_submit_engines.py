# -*- coding: utf-8 -*-
"""
Отправка в поисковики: IndexNow, Bing Webmaster, Яндекс, Baidu, `notify`.

Собрано из:
- test_133_indexnow_bing.py — 1.33: IndexNow по портфелю и Bing Webmaster API.
- test_133_yandex.py — 1.33: Яндекс, Baidu, IndexNow.
- test_notify_order.py — `notify`: пробный прогон показывает, что уйдёт, ничего не трогая.
"""

import contextlib
import csv
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401
import nonetwork  # noqa: F401
from helpers import needs_repo_files

from indexgap import (
    bing_webmaster, checks, cli, indexnow, portfolio, publish, refdata, repair, report,
    settings, integrations as integ, aeo, crawlers, engines, sources, yandex_webmaster,
)
from indexgap.core import SourceError


# ============================================================================
# test_133_indexnow_bing.py
#
# 1.33: IndexNow по портфелю и Bing Webmaster API.
#
# * `indexgap indexnow setup` — ключ, файл ключа и раздел "indexnow" в
#   indexgap.json; для портфеля — свой ключ у каждого проекта.
# * `indexgap indexnow push --changed` — изменения по lastmod sitemap или git,
#   отправка тем же кодом, что у notify, журнал ответов.
# * `indexnow-missing` в doctor и portfolio.
# * `indexgap bing pull` / `bing submit` и BING_WEBMASTER_API_KEY в integrations.
#
# Сеть закрыта (`nonetwork`), ответы API подменены.
# ============================================================================


SITE = "https://lumenly.example"
PAGE = ("<!doctype html><html lang=\"ru\"><head><title>{t} — заголовок страницы</title></head>"
        "<body><main><h1>{t}</h1><p>Текст страницы {t}.</p></main></body></html>")
KEY = "0123456789abcdef0123456789abcdef"
SECRET = "bing+Secret/Key=0042"


def sitemap(rows):
    body = "".join(
        f"<url><loc>{loc}</loc>" + (f"<lastmod>{mod}</lastmod>" if mod else "") + "</url>"
        for loc, mod in rows)
    return ('<?xml version="1.0" encoding="UTF-8"?>'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + body + "</urlset>")


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main(list(argv))
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue() + err.getvalue()


class FakeResponse:
    def __init__(self, status=200, body=b""):
        self.status = status
        self.body = body

    def read(self, *_):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class Project(unittest.TestCase):
    """Каталог проекта: indexgap.json, public/ со страницами и sitemap."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.cwd = os.getcwd()
        self.public = os.path.join(self.tmp, "public")
        os.makedirs(self.public)
        for name in ("a", "b"):
            os.makedirs(os.path.join(self.public, name))
            with open(os.path.join(self.public, name, "index.html"), "w", encoding="utf-8") as fh:
                fh.write(PAGE.format(t=name))
        self.config = os.path.join(self.tmp, "indexgap.json")
        self.write_config({"site": SITE, "pages": "public"})
        with open(os.path.join(self.public, "sitemap.xml"), "w", encoding="utf-8") as fh:
            fh.write(sitemap([(f"{SITE}/a/", "2026-12-01"), (f"{SITE}/b/", "2026-11-01"),
                              ("https://other.example/c/", "2026-12-02"), (f"{SITE}/d/", "")]))
        os.chdir(self.tmp)

    def tearDown(self):
        os.chdir(self.cwd)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write_config(self, data):
        with open(self.config, "w", encoding="utf-8") as fh:
            json.dump(data, fh)

    def read_config(self):
        with open(self.config, encoding="utf-8") as fh:
            return json.load(fh)


# ── setup ─────────────────────────────────────────────────────────────────────

class TestSetup(Project):
    def test_setup_creates_key_file_and_records_it(self):
        result = indexnow.setup(self.config, sitemap="public/sitemap.xml")
        self.assertEqual(result["status"], "created")
        key = result["key"]
        publish.check_key(key)
        with open(os.path.join(self.public, f"{key}.txt"), encoding="utf-8") as fh:
            self.assertEqual(fh.read(), key)
        own = self.read_config()["indexnow"]
        self.assertEqual(own, {"key": key, "key_dir": "public",
                               "sitemap": "public/sitemap.xml"})
        # Остальные поля конфига не тронуты.
        self.assertEqual(self.read_config()["site"], SITE)

    def test_second_setup_keeps_the_key(self):
        first = indexnow.setup(self.config)
        second = indexnow.setup(self.config)
        self.assertEqual(second["status"], "kept")
        self.assertEqual(first["key"], second["key"])

    def test_missing_key_file_is_written_again(self):
        first = indexnow.setup(self.config)
        os.remove(first["key_file"])
        again = indexnow.setup(self.config)
        self.assertEqual(again["status"], "repaired")
        self.assertTrue(os.path.isfile(again["key_file"]))
        self.assertEqual(again["key"], first["key"])

    def test_rotate_issues_a_new_key(self):
        first = indexnow.setup(self.config)
        second = indexnow.setup(self.config, rotate=True)
        self.assertEqual(second["status"], "rotated")
        self.assertNotEqual(first["key"], second["key"])
        self.assertEqual(self.read_config()["indexnow"]["key"], second["key"])

    def test_no_publish_dir_is_reported_not_guessed(self):
        shutil.rmtree(self.public)
        result = indexnow.setup(self.config)
        self.assertEqual(result["status"], "no_dir")
        self.assertNotIn("indexnow", self.read_config())

    def test_explicit_key_dir(self):
        target = os.path.join(self.tmp, "dist")
        result = indexnow.setup(self.config, key_dir=target)
        self.assertTrue(result["key_file"].startswith(target))
        self.assertEqual(self.read_config()["indexnow"]["key_dir"], "dist")

    def test_cli_setup_prints_key_and_next_step(self):
        code, out = run("indexnow", "setup")
        self.assertEqual(code, 0, out)
        key = self.read_config()["indexnow"]["key"]
        self.assertIn(key, out)
        self.assertIn(f"{SITE}/{key}.txt", out)
        self.assertIn("indexgap indexnow push --changed", out)

    def test_cli_setup_without_config_explains(self):
        os.remove(self.config)
        code, out = run("indexnow", "setup")
        self.assertEqual(code, 2)
        self.assertIn("indexgap init", out)

    def test_portfolio_setup_gives_each_project_its_own_key(self):
        other = os.path.join(self.tmp, "other")
        os.makedirs(os.path.join(other, "public"))
        with open(os.path.join(other, "public", "index.html"), "w", encoding="utf-8") as fh:
            fh.write(PAGE.format(t="x"))
        with open(os.path.join(other, "indexgap.json"), "w", encoding="utf-8") as fh:
            json.dump({"site": "https://keystone.example", "pages": "public"}, fh)
        bare = os.path.join(self.tmp, "bare")
        os.makedirs(bare)
        folio = os.path.join(self.tmp, "portfolio.json")
        with open(folio, "w", encoding="utf-8") as fh:
            json.dump({"projects": [
                {"name": "lumenly", "root": "public", "site": SITE},
                {"name": "keystone", "root": "other/public", "site": "https://keystone.example"},
                {"name": "gatehouse", "root": "bare", "site": "https://gatehouse.example"}]}, fh)
        code, out = run("indexnow", "setup", "--portfolio", folio)
        self.assertEqual(code, 1, out)          # у gatehouse нет indexgap.json
        self.assertIn("gatehouse", out)
        with open(os.path.join(other, "indexgap.json"), encoding="utf-8") as fh:
            theirs = json.load(fh)["indexnow"]["key"]
        ours = self.read_config()["indexnow"]["key"]
        self.assertNotEqual(theirs, ours)
        self.assertTrue(os.path.isfile(os.path.join(other, "public", f"{theirs}.txt")))

    def test_portfolio_setup_refuses_one_key_dir(self):
        folio = os.path.join(self.tmp, "portfolio.json")
        with open(folio, "w", encoding="utf-8") as fh:
            json.dump({"projects": [{"name": "a", "root": "public", "site": SITE}]}, fh)
        code, out = run("indexnow", "setup", "--portfolio", folio, "--key-dir", "x")
        self.assertEqual(code, 2)
        self.assertIn("--key-dir", out)

    def test_indexnow_is_a_known_config_key(self):
        self.assertIn("indexnow", settings.KNOWN_KEYS)


# ── находка ───────────────────────────────────────────────────────────────────

class TestFinding(Project):
    def test_no_key_no_file(self):
        issues = indexnow.finding(self.read_config(), self.config, self.public)
        self.assertEqual([(i[0], i[2]) for i in issues], [("warning", "indexnow-missing")])
        self.assertIn("indexgap indexnow setup", issues[0][3])

    def test_set_up_project_is_clean(self):
        indexnow.setup(self.config)
        self.assertEqual(indexnow.finding(self.read_config(), self.config, self.public), [])

    def test_recorded_key_without_file(self):
        result = indexnow.setup(self.config)
        os.remove(result["key_file"])
        issues = indexnow.finding(self.read_config(), self.config, self.public)
        self.assertEqual(len(issues), 1)
        self.assertIn("403", issues[0][3])
        self.assertIn(result["key"], issues[0][3])

    def test_key_file_without_config_entry_counts(self):
        publish.write_key_file(self.public, KEY)
        self.assertEqual(indexnow.finding(self.read_config(), self.config, self.public), [])

    def test_file_with_wrong_content_is_not_a_key(self):
        with open(os.path.join(self.public, f"{KEY}.txt"), "w", encoding="utf-8") as fh:
            fh.write("something else")
        self.assertEqual(indexnow.key_files(self.public), [])

    def test_registered_everywhere(self):
        self.assertIn("indexnow-missing", checks.CODE_WEIGHT)
        self.assertIn("indexnow-missing", repair.FIX)
        self.assertIn("indexnow-missing", repair.SITE_LEVEL)
        self.assertIn("indexnow-missing", report.CODE_HELP)

    @needs_repo_files("docs")
    def test_docs_pages(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.assertTrue(os.path.isfile(os.path.join(root, "docs", "checks",
                                                    "indexnow-missing.html")))
        for name in ("indexnow", "bing"):
            self.assertTrue(os.path.isfile(os.path.join(root, "docs", "commands",
                                                        f"{name}.html")))

    def test_doctor_reports_it_for_a_configured_project(self):
        out_html = os.path.join(self.tmp, "doctor.html")
        code, out = run("doctor", "--sitemap", os.path.join(self.public, "sitemap.xml"),
                        "--out", out_html)
        with open(os.path.join(self.tmp, "doctor.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        codes = [i["code"] for i in data["issues"]]
        self.assertIn("indexnow-missing", codes, out)
        indexnow.setup(self.config)
        run("doctor", "--sitemap", os.path.join(self.public, "sitemap.xml"), "--out", out_html)
        with open(os.path.join(self.tmp, "doctor.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertNotIn("indexnow-missing", [i["code"] for i in data["issues"]])

    def test_portfolio_reports_it_per_project(self):
        folio = os.path.join(self.tmp, "portfolio.json")
        with open(folio, "w", encoding="utf-8") as fh:
            json.dump({"projects": [{"name": "lumenly", "root": "public", "site": SITE}]}, fh)
        with contextlib.redirect_stdout(io.StringIO()):
            result = portfolio.run_one(portfolio.read_portfolio(folio)[0])
        self.assertIn("indexnow-missing", [i[2] for i in result["issues"]])
        indexnow.setup(self.config)
        with contextlib.redirect_stdout(io.StringIO()):
            result = portfolio.run_one(portfolio.read_portfolio(folio)[0])
        self.assertNotIn("indexnow-missing", [i[2] for i in result["issues"]])

    def test_neighbours_config_does_not_count(self):
        """indexgap.json уровнем выше с другим сайтом — не ключ этого проекта."""
        indexnow.setup(self.config)
        bare = os.path.join(self.tmp, "bare")
        os.makedirs(bare)
        with open(os.path.join(bare, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(PAGE.format(t="g"))
        self.assertEqual(indexnow.own_config(self.config, "https://gatehouse.example"), "")
        self.assertEqual(indexnow.own_config(self.config, SITE), self.config)
        self.assertEqual(indexnow.own_config(self.config, "https://gatehouse.example",
                                             explicit=True), self.config)
        folio = os.path.join(self.tmp, "portfolio.json")
        with open(folio, "w", encoding="utf-8") as fh:
            json.dump({"projects": [{"name": "gatehouse", "root": "bare",
                                     "site": "https://gatehouse.example"}]}, fh)
        with contextlib.redirect_stdout(io.StringIO()):
            result = portfolio.run_one(portfolio.read_portfolio(folio)[0])
        self.assertIn("indexnow-missing", [i[2] for i in result["issues"]])
        self.assertEqual(indexnow.projects_from_portfolio(folio)[0]["config"], "")


# ── что изменилось ────────────────────────────────────────────────────────────

class TestChanged(Project):
    def test_sitemap_since(self):
        found = indexnow.from_sitemap(os.path.join(self.public, "sitemap.xml"),
                                      "2026-11-15", SITE)
        self.assertEqual(found["urls"], [f"{SITE}/a/"])
        self.assertEqual(found["undated"], 1)
        self.assertEqual(found["foreign"], 1)

    def test_sitemap_without_since_takes_every_own_url(self):
        found = indexnow.from_sitemap(os.path.join(self.public, "sitemap.xml"), "", SITE)
        self.assertEqual(found["urls"], [f"{SITE}/a/", f"{SITE}/b/", f"{SITE}/d/"])

    def test_sitemap_url_needs_fetch(self):
        with self.assertRaises(SourceError) as caught:
            indexnow.from_sitemap(f"{SITE}/sitemap.xml", "", SITE)
        self.assertIn("--fetch", str(caught.exception))

    def test_git_source_maps_files_to_pages(self):
        if not shutil.which("git"):
            self.skipTest("git не установлен")
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@lumenly.example",
                   GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@lumenly.example")

        def git(*args):
            subprocess.run(["git", *args], cwd=self.tmp, check=True, env=env,
                           capture_output=True)
        git("init", "-q")
        git("add", ".")
        git("commit", "-qm", "one")
        with open(os.path.join(self.public, "b", "index.html"), "w", encoding="utf-8") as fh:
            fh.write(PAGE.format(t="b2"))
        os.makedirs(os.path.join(self.public, "c"))
        with open(os.path.join(self.public, "c", "index.html"), "w", encoding="utf-8") as fh:
            fh.write(PAGE.format(t="c"))
        found = indexnow.from_git(self.public, SITE, "HEAD")
        self.assertEqual(found["urls"], [f"{SITE}/b/", f"{SITE}/c/"])

    def test_git_source_needs_since(self):
        with self.assertRaises(SourceError):
            indexnow.from_git(self.public, SITE, "")


# ── push ──────────────────────────────────────────────────────────────────────

class TestPush(Project):
    def setUp(self):
        super().setUp()
        self.key = indexnow.setup(self.config, sitemap="public/sitemap.xml")["key"]
        self.project = {"name": "lumenly", "site": SITE, "root": self.public,
                        "config": self.config, "sitemap": ""}

    def test_dry_run_does_not_touch_the_network_or_the_log(self):
        with mock.patch.object(publish, "_open") as opened:
            result = indexnow.push(self.project, since="2026-11-15")
        opened.assert_not_called()
        self.assertEqual(result["outcome"]["results"][0]["status"], "dry-run")
        self.assertFalse(os.path.exists(result["log"]))

    def test_first_send_without_log_or_since_is_refused(self):
        with mock.patch.object(publish, "_open") as opened:
            with self.assertRaises(SourceError) as caught:
                indexnow.push(self.project, send=True)
        opened.assert_not_called()
        self.assertIn("--first", str(caught.exception))

    def test_send_logs_the_answer_and_the_next_run_starts_from_it(self):
        sent = []

        def fake_open(req, timeout=30):
            sent.append(json.loads(req.data.decode("utf-8")))
            return FakeResponse(200)
        with mock.patch.object(publish, "_open", side_effect=fake_open):
            result = indexnow.push(self.project, send=True, since="2026-11-15")
        self.assertEqual(sent[0]["urlList"], [f"{SITE}/a/"])
        self.assertEqual(sent[0]["key"], self.key)
        self.assertEqual(sent[0]["host"], "lumenly.example")
        self.assertEqual(sent[0]["keyLocation"], f"{SITE}/{self.key}.txt")
        with open(result["log"], encoding="utf-8") as fh:
            entry = json.loads(fh.readline())
        self.assertEqual((entry["urls"], entry["accepted"]), (1, 1))
        self.assertEqual(entry["results"][0]["status"], 200)
        today = entry["at"][:10]
        self.assertEqual(indexnow.last_push(result["log"], SITE), today)
        # Следующий прогон берёт дату из журнала и не требует --first.
        with mock.patch.object(publish, "_open") as opened:
            again = indexnow.push(self.project)
        opened.assert_not_called()
        self.assertEqual((again["since"], again["since_from"]), (today, "log"))

    def test_rejected_send_is_logged_without_acceptance(self):
        import urllib.error

        def refuse(req, timeout=30):
            raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, None)
        with mock.patch.object(publish, "_open", side_effect=refuse):
            result = indexnow.push(self.project, send=True, first=True)
        self.assertEqual(result["outcome"]["accepted"], [])
        self.assertEqual(indexnow.last_push(result["log"], SITE), "")

    def test_explicit_list(self):
        with mock.patch.object(publish, "_open") as opened:
            result = indexnow.push(self.project, urls=[f"{SITE}/x/", f"{SITE}/x/"])
        opened.assert_not_called()
        self.assertEqual(result["urls"], [f"{SITE}/x/"])

    def test_cli_push_needs_a_mode(self):
        code, out = run("indexnow", "push")
        self.assertEqual(code, 2)
        self.assertIn("--changed", out)

    def test_cli_push_dry_run(self):
        with mock.patch.object(publish, "_open") as opened:
            code, out = run("indexnow", "push", "--changed", "--since", "2026-11-15")
        opened.assert_not_called()
        self.assertEqual(code, 0, out)
        self.assertIn(f"{SITE}/a/", out)
        self.assertIn("--send", out)

    def test_cli_push_portfolio_continues_after_a_broken_project(self):
        folio = os.path.join(self.tmp, "portfolio.json")
        bare = os.path.join(self.tmp, "bare")
        os.makedirs(bare)
        with open(folio, "w", encoding="utf-8") as fh:
            json.dump({"projects": [
                {"name": "gatehouse", "root": "bare", "site": "https://gatehouse.example"},
                {"name": "lumenly", "root": "public", "site": SITE}]}, fh)
        with mock.patch.object(publish, "_open") as opened:
            code, out = run("indexnow", "push", "--changed", "--portfolio", folio,
                            "--since", "2026-11-15")
        opened.assert_not_called()
        self.assertEqual(code, 1)
        self.assertIn("gatehouse", out)
        self.assertIn(f"{SITE}/a/", out)

    def test_notify_takes_the_key_from_indexgap_json(self):
        with mock.patch.object(publish, "_open") as opened:
            code, out = run("indexnow", "push", "--source", "manifest", "--offline")
        opened.assert_not_called()
        self.assertEqual(code, 0, out)
        self.assertIn("--send", out)

    def test_notify_without_any_key_explains(self):
        self.write_config({"site": SITE, "pages": "public"})
        code, out = run("indexnow", "push", "--source", "manifest", "--offline")
        self.assertEqual(code, 2)
        self.assertIn("indexgap indexnow setup", out)

    def test_notify_explicit_key_still_works(self):
        self.write_config({"site": SITE, "pages": "public"})
        code, out = run("indexnow", "push", "--source", "manifest", "--offline", "--key", KEY)
        self.assertEqual(code, 0, out)

    def test_notify_is_indexnow_push_from_the_manifest(self):
        """2.1: `notify` — псевдоним; 2.3 — устарела; 3.0 — удалена; 3.0.1 — снова
        тихий синоним: тот же вывод, что у замены, без предупреждения."""
        with mock.patch.object(publish, "_open") as opened:
            old = run("notify", "--offline")
            new = run("indexnow", "push", "--source", "manifest", "--offline")
        opened.assert_not_called()
        self.assertEqual(new[0], 0, new[1])
        self.assertEqual(old, new)
        self.assertNotIn("предупреждение", old[1])

    def test_manifest_source_is_one_project(self):
        code, out = run("indexnow", "push", "--source", "manifest", "--portfolio", "p.json")
        self.assertEqual(code, 2)
        self.assertIn("--source manifest", out)

    def test_manifest_push_keeps_the_notify_flags(self):
        _, out = run("indexnow", "--help")
        for flag in ("--key", "--key-location", "--out-dir", "--key-dir", "--write-key",
                     "--send", "--first", "--manifest", "--offline", "--yandex-recrawl"):
            self.assertIn(flag, out)


# ── Bing Webmaster API ────────────────────────────────────────────────────────

class FakeBing:
    """Подмена call(method, url, body): отвечает по имени метода, запоминает запросы."""

    def __init__(self, replies):
        self.replies = replies
        self.calls = []

    def __call__(self, method, url, body=None):
        self.calls.append((method, url, body))
        name = urllib.parse.urlsplit(url).path.rsplit("/", 1)[-1]
        reply = self.replies.get(name, (404, None))
        if callable(reply):
            return reply(body)
        return reply


SITES = (200, {"d": [{"Url": SITE + "/", "IsVerified": True},
                     {"Url": "https://keystone.example/", "IsVerified": True}]})


class TestBing(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_data_file_has_source_date_and_unverified_points(self):
        data = refdata.load("bing.json")
        self.assertTrue(data["source"] and data["date"])
        self.assertEqual(data["key_env"], "BING_WEBMASTER_API_KEY")
        self.assertTrue(data["api"].startswith("https://ssl.bing.com/webmaster/api.svc/json"))
        self.assertTrue(data["not_verified"])
        self.assertIn("copilot_ai_performance", data["pending"])

    def test_method_url_puts_the_key_in_apikey(self):
        url = bing_webmaster.method_url("GetQueryStats", SECRET, siteUrl=SITE + "/")
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        self.assertEqual(query["apikey"], [SECRET])
        self.assertEqual(query["siteUrl"], [SITE + "/"])
        self.assertTrue(bing_webmaster.method_url("SubmitUrlBatch", "k").split("?")[0]
                        .endswith("/SubmitUrlbatch"))

    def test_wcf_dates(self):
        self.assertEqual(bing_webmaster.day("/Date(1700000000000)/"), "2023-11-14")
        self.assertEqual(bing_webmaster.day("/Date(1700000000000-0800)/"), "2023-11-14")
        self.assertEqual(bing_webmaster.day("2026-12-01"), "2026-12-01")

    def test_pull_writes_three_csv(self):
        stats = [{"__type": "QueryStats", "Query": "lumenly pricing",
                  "Date": "/Date(1700000000000)/", "Impressions": 40, "Clicks": 3,
                  "AvgClickPosition": 2, "AvgImpressionPosition": 4}]
        pages = [{"Query": SITE + "/a/", "Date": "/Date(1700000000000)/", "Impressions": 9,
                  "Clicks": 1, "AvgClickPosition": 1, "AvgImpressionPosition": 3}]
        crawl = [{"Url": SITE + "/gone/", "HttpCode": 404, "Issues": 2}]
        fake = FakeBing({"GetUserSites": SITES, "GetQueryStats": (200, {"d": stats}),
                         "GetPageStats": (200, {"d": pages}),
                         "GetCrawlIssues": (200, {"d": crawl})})
        result = bing_webmaster.pull(SITE, self.tmp, call=fake, key_value=SECRET)
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["site"], SITE + "/")
        self.assertEqual(result["rows"], {"queries": 1, "pages": 1, "crawl": 1})
        with open(result["files"]["queries"], encoding="utf-8") as fh:
            row = next(csv.DictReader(fh))
        self.assertEqual(row["query"], "lumenly pricing")
        self.assertEqual(row["date"], "2023-11-14")
        self.assertEqual(row["clicks"], "3")
        with open(result["files"]["pages"], encoding="utf-8") as fh:
            self.assertEqual(next(csv.DictReader(fh))["page"], SITE + "/a/")
        with open(result["files"]["crawl"], encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            self.assertEqual(reader.fieldnames, ["Url", "HttpCode", "Issues"])
        # Каждый запрос — GET с siteUrl из аккаунта.
        for method, url, _body in fake.calls[1:]:
            self.assertEqual(method, "GET")
            self.assertIn(urllib.parse.quote(SITE + "/", safe=""), url)

    def test_pull_site_not_in_account(self):
        fake = FakeBing({"GetUserSites": (200, {"d": [{"Url": "https://keystone.example/"}]})})
        result = bing_webmaster.pull(SITE, self.tmp, call=fake, key_value=SECRET)
        self.assertIn("нет среди сайтов", result["stopped"])
        self.assertEqual(result["files"], {})

    def test_pull_rejected_key_is_explained_and_masked(self):
        def boom(_body):
            raise OSError(f"failed for https://ssl.bing.com/x?apikey="
                          f"{urllib.parse.quote(SECRET, safe='')}")
        result = bing_webmaster.pull(SITE, self.tmp, call=FakeBing({"GetUserSites": (401, None)}),
                                     key_value=SECRET)
        self.assertIn("401", result["stopped"])
        self.assertIn("BING_WEBMASTER_API_KEY", result["stopped"])
        result = bing_webmaster.pull(SITE, self.tmp, call=FakeBing({"GetUserSites": boom}),
                                     key_value=SECRET)
        self.assertNotIn(SECRET, result["stopped"])
        self.assertNotIn(urllib.parse.quote(SECRET, safe=""), result["stopped"])
        self.assertIn("***", result["stopped"])

    def test_one_failed_method_does_not_stop_the_rest(self):
        fake = FakeBing({"GetUserSites": SITES, "GetQueryStats": (500, None),
                         "GetPageStats": (200, {"d": []}), "GetCrawlIssues": (200, {"d": []})})
        result = bing_webmaster.pull(SITE, self.tmp, call=fake, key_value=SECRET)
        self.assertEqual(len(result["errors"]), 1)
        self.assertIn("GetQueryStats", result["errors"][0])
        self.assertEqual(set(result["files"]), {"pages", "crawl"})

    def test_pull_without_key(self):
        with mock.patch.dict(os.environ, {"BING_WEBMASTER_API_KEY": ""}):
            with self.assertRaises(SourceError) as caught:
                bing_webmaster.pull(SITE, self.tmp)
        self.assertIn("BING_WEBMASTER_API_KEY", str(caught.exception))

    def test_submit_dry_run_needs_no_key_and_no_network(self):
        with mock.patch.dict(os.environ, {"BING_WEBMASTER_API_KEY": ""}):
            result = bing_webmaster.submit([f"{SITE}/{i}/" for i in range(501)], SITE)
        self.assertTrue(result["dry_run"])
        self.assertEqual(result["batches"], 2)

    def test_submit_within_quota_in_batches_of_500(self):
        urls = [f"{SITE}/{i}/" for i in range(700)]
        fake = FakeBing({"GetUserSites": SITES,
                         "GetUrlSubmissionQuota": (200, {"d": {"__type": "UrlSubmissionQuota",
                                                               "DailyQuota": 600,
                                                               "MonthlyQuota": 9000}}),
                         "SubmitUrlbatch": (200, {"d": None})})
        result = bing_webmaster.submit(urls, SITE, dry_run=False, call=fake, key_value=SECRET)
        posts = [c for c in fake.calls if c[0] == "POST"]
        self.assertEqual([len(c[2]["urlList"]) for c in posts], [500, 100])
        self.assertEqual(posts[0][2]["siteUrl"], SITE + "/")
        self.assertEqual(len(result["sent"]), 600)
        self.assertEqual(len(result["left"]), 100)
        self.assertEqual(result["quota"], {"daily": 600, "monthly": 9000})

    def test_submit_stops_on_a_refused_batch(self):
        urls = [f"{SITE}/{i}/" for i in range(1200)]
        answers = iter([(200, {"d": None}), (400, None)])
        fake = FakeBing({"GetUserSites": SITES,
                         "GetUrlSubmissionQuota": (200, {"d": {"DailyQuota": 10000,
                                                               "MonthlyQuota": 10000}}),
                         "SubmitUrlbatch": lambda body: next(answers)})
        result = bing_webmaster.submit(urls, SITE, dry_run=False, call=fake, key_value=SECRET)
        self.assertEqual(len(result["sent"]), 500)
        self.assertEqual(len(result["left"]), 700)
        self.assertIn("400", result["stopped"])
        self.assertEqual(len([c for c in fake.calls if c[0] == "POST"]), 2)

    def test_cli_submit_dry_run_skips_foreign_urls(self):
        path = os.path.join(self.tmp, "urls.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(f"# список\n{SITE}/a/\nhttps://keystone.example/b/\n")
        with mock.patch.object(bing_webmaster, "_http") as http:
            code, out = run("bing", "submit", "--site", SITE, "--urls", path)
        http.assert_not_called()
        self.assertEqual(code, 0, out)
        self.assertIn(f"{SITE}/a/", out)
        self.assertNotIn("keystone.example/b/", out.split("пропущено", 1)[-1])
        self.assertIn("--send", out)

    def test_cli_pull_prints_files(self):
        fake = FakeBing({"GetUserSites": SITES, "GetQueryStats": (200, {"d": []}),
                         "GetPageStats": (200, {"d": []}), "GetCrawlIssues": (200, {"d": []})})
        with mock.patch.dict(os.environ, {"BING_WEBMASTER_API_KEY": SECRET}), \
                mock.patch.object(bing_webmaster, "_http", side_effect=fake):
            code, out = run("bing", "pull", "--site", SITE, "--out-dir", self.tmp)
        self.assertEqual(code, 0, out)
        self.assertIn("bing-queries.csv", out)
        self.assertIn("Copilot", out)
        self.assertNotIn(SECRET, out)


class TestIntegration(unittest.TestCase):
    def test_bing_key_is_registered(self):
        items = {i["name"]: i for i in integ.entries(env={})}
        bing = items["bing-webmaster"]
        self.assertEqual(bing["env"], ["BING_WEBMASTER_API_KEY"])
        self.assertEqual(bing["free_check"]["auth"], "query")
        self.assertTrue(bing["free_check"]["url"].endswith("/GetUserSites"))

    def test_free_check_sends_apikey_and_masks_it(self):
        env = {"BING_WEBMASTER_API_KEY": SECRET}
        requests = []

        class Reply:
            status = 200

            def read(self, *_):
                return json.dumps({"d": []}).encode()

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        def opener(request, timeout=None):
            requests.append(request)
            return Reply()
        item = next(i for i in integ.entries(env=env) if i["name"] == "bing-webmaster")
        result = integ.probe(item, env, opener)
        self.assertEqual(result["status"], "ok")
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(requests[0].full_url).query)
        self.assertEqual(query["apikey"], [SECRET])
        self.assertIsNone(requests[0].get_header("Authorization"))
        full = integ.run(env=env, send=True, opener=opener,
                         registry=integ.load_registry())
        self.assertNotIn(SECRET, json.dumps(full))


# ============================================================================
# test_133_yandex.py
#
# 1.33: Яндекс, Baidu, IndexNow.
#
# * `yandex-additional-blocked` — своя находка за YandexAdditional, без второй
#   `ai-crawler-blocked` на ту же строку robots.txt.
# * `notify --yandex-recrawl` — очередь переобхода Вебмастера в пределах
#   квоты из API, токен из YANDEX_WEBMASTER_TOKEN, без --send сети нет.
# * Wordstat: справка в `sources` и понятные слова для 509 от API Директа.
# * Baiduspider в логах и его проверка по DNS.
# * IndexNow: эндпоинт, участники и лимит батча — данные, поведение прежнее.
#
# Сеть закрыта (`nonetwork`), запросы к API подменены.
# ============================================================================


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE_YANDEX133 = "https://keystone.example"
PAGE_YANDEX133 = ("<!doctype html><html lang=\"ru\"><head><title>{t}</title></head><body><main>"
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
              f"Sitemap: {SITE_YANDEX133}/sitemap.xml\n")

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
        issues = robots_issues(f"User-agent: *\nAllow: /\n\nSitemap: {SITE_YANDEX133}/sitemap.xml\n")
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
    URLS = [f"{SITE_YANDEX133}/a/", f"{SITE_YANDEX133}/b/", f"{SITE_YANDEX133}/c/"]

    def test_dry_run_touches_nothing(self):
        fake = FakeWebmaster()
        result = yandex_webmaster.submit(self.URLS, SITE_YANDEX133, dry_run=True, call=fake)
        self.assertEqual(fake.calls, [])
        self.assertEqual(result["left"], self.URLS)

    def test_quota_comes_from_the_api(self):
        fake = FakeWebmaster(remainder=2)
        result = yandex_webmaster.submit(self.URLS, SITE_YANDEX133, dry_run=False, call=fake,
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
        result = yandex_webmaster.submit(self.URLS, SITE_YANDEX133, dry_run=False, call=fake,
                                         token_value="t")
        self.assertEqual(result["sent"], [])
        self.assertIn("квота", result["stopped"])
        self.assertEqual(result["left"], self.URLS)
        self.assertEqual(len([c for c in fake.calls if c[0] == "POST"]), 2)

    def test_network_error_keeps_what_was_sent(self):
        fake = FakeWebmaster(remainder=10, queue_status={self.URLS[1]: "boom"})
        result = yandex_webmaster.submit(self.URLS, SITE_YANDEX133, dry_run=False, call=fake,
                                         token_value="t")
        self.assertEqual(result["sent"], self.URLS[:1])
        self.assertEqual(result["left"], self.URLS[1:])
        self.assertIn("TimeoutError", result["stopped"])

    def test_unknown_host_is_said(self):
        fake = FakeWebmaster(hosts=[{"host_id": "https:other.example:443",
                                     "ascii_host_url": "https://other.example/"}])
        result = yandex_webmaster.submit(self.URLS, SITE_YANDEX133, dry_run=False, call=fake,
                                         token_value="t")
        self.assertIn("keystone.example", result["stopped"])
        self.assertFalse([c for c in fake.calls if c[0] == "POST"])

    def test_token_only_from_environment(self):
        with mock.patch.dict(os.environ, {"YANDEX_WEBMASTER_TOKEN": ""}):
            with self.assertRaises(SourceError):
                yandex_webmaster.submit(self.URLS, SITE_YANDEX133, dry_run=False, call=FakeWebmaster())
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


class FakeReadApi:
    """Чтение Вебмастера в памяти: списки режутся по offset и limit, как в API."""

    def __init__(self, in_search=(), events=(), queries=(), problems=None, fail=None):
        self.lists = {"/in-search/samples": ("samples", list(in_search)),
                      "/events/samples": ("samples", list(events)),
                      "/search-queries/popular": ("queries", list(queries))}
        self.problems = problems or {}
        self.fail = fail or {}
        self.calls = []

    def __call__(self, method, url, body=None):
        from urllib.parse import parse_qs, urlsplit
        self.calls.append((method, url))
        parts = urlsplit(url)
        for tail, status in self.fail.items():
            if parts.path.endswith(tail):
                return status, {"error_code": "ERR"}
        if parts.path.endswith("/user"):
            return 200, {"user_id": 42}
        if parts.path.endswith("/hosts"):
            return 200, {"hosts": [{"host_id": "https:keystone.example:443",
                                    "ascii_host_url": "https://keystone.example/"}]}
        if parts.path.endswith("/diagnostics"):
            return 200, {"problems": self.problems}
        for tail, (field, rows) in self.lists.items():
            if parts.path.endswith(tail):
                query = parse_qs(parts.query)
                start, size = int(query["offset"][0]), int(query["limit"][0])
                return 200, {"count": len(rows), field: rows[start:start + size]}
        return 404, {}


class TestYandexPull(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-yapull-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    @staticmethod
    def page(path, **extra):
        return dict({"url": f"{SITE_YANDEX133}/{path}/", "title": path,
                     "last_access": "2026-12-01T00:00:00,000+0300"}, **extra)

    def removed(self, path, code, day="2026-12-02", **extra):
        return self.page(path, event="REMOVED_FROM_SEARCH", excluded_url_status=code,
                         event_date=f"{day}T00:00:00,000+0300", **extra)

    def pull(self, fake):
        return yandex_webmaster.pull(SITE_YANDEX133, self.dir, call=fake, token_value="t")

    def rows(self, name):
        import csv
        with open(os.path.join(self.dir, name), encoding="utf-8", newline="") as fh:
            return list(csv.DictReader(fh))

    def test_every_page_of_the_list_is_read(self):
        fake = FakeReadApi(in_search=[self.page(f"p{i}") for i in range(250)])
        result = self.pull(fake)
        self.assertEqual(result["in_search"], 250)
        self.assertEqual(len([u for _m, u in fake.calls if "/in-search/" in u]), 3)
        self.assertEqual(result["errors"], [])
        self.assertEqual({m for m, _u in fake.calls}, {"GET"})

    def test_in_search_beats_the_event_log_and_last_event_wins(self):
        fake = FakeReadApi(
            in_search=[self.page("back")],
            events=[self.removed("back", "DUPLICATE"),
                    self.removed("gone", "LOW_QUALITY", day="2026-12-05"),
                    self.removed("gone", "HTTP_ERROR", day="2026-11-05"),
                    self.removed("returned", "NO_INDEX", day="2026-11-01"),
                    self.page("returned", event="APPEARED_IN_SEARCH",
                              event_date="2026-12-01T00:00:00,000+0300")])
        result = self.pull(fake)
        self.assertEqual(result["excluded"], {"LOW_QUALITY": 1})
        self.assertEqual([(r["url"][len(SITE_YANDEX133):], r["status"])
                          for r in self.rows("yandex-pages.csv")],
                         [("/back/", "Indexed"), ("/gone/", "Excluded: LOW_QUALITY")])

    def test_doctor_reads_the_file_as_a_verdict(self):
        from indexgap import doctor
        self.pull(FakeReadApi(in_search=[self.page("a")],
                              events=[self.removed("b", "DUPLICATE")]))
        got = doctor.read_sources(["yandex=" + os.path.join(self.dir, "yandex-pages.csv")],
                                  SITE_YANDEX133)
        self.assertEqual(got["by_engine"], {"yandex": {f"{SITE_YANDEX133}/a/"}})
        self.assertEqual(got["excluded"],
                         {"yandex": {f"{SITE_YANDEX133}/b/": "Excluded: DUPLICATE"}})
        self.assertEqual(got["impressions"], [])

    def test_broken_page_list_is_not_written(self):
        result = self.pull(FakeReadApi(in_search=[self.page("a")],
                                       fail={"/events/samples": 429}))
        self.assertNotIn("pages", result["files"])
        self.assertFalse(os.path.exists(os.path.join(self.dir, "yandex-pages.csv")))
        self.assertEqual([e["part"] for e in result["errors"]], ["pages"])
        self.assertIn("queries", result["files"])

    def test_queries_and_present_problems(self):
        fake = FakeReadApi(
            queries=[{"query_text": "кредит", "indicators": {
                "TOTAL_SHOWS": 120.0, "TOTAL_CLICKS": 7.0, "AVG_SHOW_POSITION": 4.257}}],
            problems={"NO_REGIONS": {"severity": "RECOMMENDATION", "state": "PRESENT"},
                      "DNS_ERROR": {"severity": "FATAL", "state": "PRESENT"},
                      "THREATS": {"severity": "FATAL", "state": "ABSENT"}})
        result = self.pull(fake)
        self.assertEqual(self.rows("yandex-queries.csv"), [
            {"query": "кредит", "clicks": "7", "impressions": "120", "position": "4.26",
             "click_position": ""}])
        self.assertEqual([p["problem"] for p in result["problems"]], ["DNS_ERROR", "NO_REGIONS"])
        url = next(u for _m, u in fake.calls if "/popular" in u)
        self.assertEqual(url.count("query_indicator="), 4)

    def test_cut_list_is_said(self):
        fake = FakeReadApi(in_search=[self.page(f"p{i}") for i in range(300)])
        real = yandex_webmaster._limit
        with mock.patch.object(yandex_webmaster, "_limit",
                               side_effect=lambda n: 200 if n == "pages_max" else real(n)):
            result = self.pull(fake)
        self.assertEqual(result["in_search"], 200)
        self.assertIn("300", result["notes"][0])

    def test_refused_token_and_missing_token(self):
        self.assertIn("YANDEX_WEBMASTER_TOKEN",
                      self.pull(FakeReadApi(fail={"/user": 403}))["stopped"])
        with mock.patch.dict(os.environ, {"YANDEX_WEBMASTER_TOKEN": ""}):
            with self.assertRaises(SourceError):
                yandex_webmaster.pull(SITE_YANDEX133, self.dir, call=FakeReadApi())

    def test_every_documented_reason_has_advice_in_both_languages(self):
        config = yandex_webmaster._config()
        self.assertEqual(len(config["excluded_reasons"]), 14)
        for section in ("excluded_reasons", "site_problems"):
            for code, words in config[section].items():
                self.assertTrue(words["ru"] and words["en"], code)

    def test_command_prints_reasons_and_next_step(self):
        fake = FakeReadApi(in_search=[self.page("a")], events=[self.removed("b", "NO_INDEX")])
        out = io.StringIO()
        with mock.patch.object(yandex_webmaster, "_http",
                               side_effect=lambda m, u, t, b=None: fake(m, u, b)), \
                mock.patch.dict(os.environ, {"YANDEX_WEBMASTER_TOKEN": "secret-token"}), \
                contextlib.redirect_stdout(out):
            code = cli.main(["yandex", "pull", "--site", SITE_YANDEX133, "--out-dir", self.dir])
        self.assertEqual(code, 0, out.getvalue())
        self.assertIn("NO_INDEX: 1 — на странице стоит noindex", out.getvalue())
        self.assertIn("--indexed yandex=", out.getvalue())
        self.assertNotIn("secret-token", out.getvalue())

    def test_status_does_not_offer_files_without_pages(self):
        from indexgap.commands import status
        for name in ("yandex-pages.csv", "yandex-queries.csv", "yandex-problems.csv",
                     "bing-pages.csv", "bing-queries.csv", "bing-crawl-issues.csv"):
            open(os.path.join(self.dir, name), "w").close()
        self.assertEqual([(e, os.path.basename(p)) for e, p in status._console_exports(self.dir)],
                         [("bing", "bing-pages.csv"), ("yandex", "yandex-pages.csv")])


class TestNotifyRecrawl(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-133n-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.site = os.path.join(self.dir, "public")
        for name in ("index", "a", "b"):
            path = os.path.join(self.site, "" if name == "index" else name, "index.html")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(PAGE_YANDEX133.format(t=name))
        self.cache = tempfile.mkdtemp(prefix="indexgap-cache-")
        self.addCleanup(shutil.rmtree, self.cache, True)

    def run_notify(self, *extra, env=None):
        out = io.StringIO()
        with mock.patch.object(engines, "cache_dir", return_value=self.cache), \
                mock.patch.dict(os.environ, env or {}), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = cli.main(["indexnow", "push", self.site, "--source", "manifest", "--site", SITE_YANDEX133, "--key", "k" * 32,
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
        logs = crawlers.read_logs([path], site=SITE_YANDEX133)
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
        urls = [f"{SITE_YANDEX133}/p{i}/" for i in range(10001)]
        result = publish.submit_indexnow(urls, SITE_YANDEX133, "k" * 32, dry_run=True)
        self.assertEqual([r["batch"] for r in result["results"]], [10000, 1])

    def test_offline_list_is_the_data(self):
        cache = tempfile.mkdtemp(prefix="indexgap-cache-")
        self.addCleanup(shutil.rmtree, cache, True)
        got = engines.fetch_participants(cache_path_dir=cache, offline=True)
        self.assertEqual(got["participants"], refdata.load("indexnow.json")["participants"])

    @needs_repo_files("docs")
    def test_docs_say_google_is_not_in_indexnow(self):
        with open(os.path.join(ROOT, "docs", "commands", "indexnow.html"), encoding="utf-8") as fh:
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


# ============================================================================
# test_notify_order.py
#
# `notify`: пробный прогон показывает, что уйдёт, ничего не трогая.
#
# Ревьюер-агент: пробный прогон печатал только счётчики, хотя навык обещал
# показать адреса; ходил в сеть за реестром IndexNow (в тестовой обвязке без
# сети — падение); и отправка шла при открытых критичных находках `check`.
# ============================================================================


SITE_NOTIFYORDER = "https://example.com"
PAGE_NOTIFYORDER = ("<!doctype html><html lang=\"ru\"><head><title>{t}</title></head><body><main>"
        "<h1>{t}</h1><p>Текст страницы {t}.</p></main></body></html>")


class DryRun(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-notify-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.site = os.path.join(self.dir, "public")
        for name in ("index", "a", "b"):
            path = os.path.join(self.site, "" if name == "index" else name, "index.html")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(PAGE_NOTIFYORDER.format(t=name))
        self.cache = tempfile.mkdtemp(prefix="indexgap-cache-")
        self.addCleanup(shutil.rmtree, self.cache, True)

    def run_notify(self, *extra):
        out = io.StringIO()
        with mock.patch.object(engines, "cache_dir", return_value=self.cache), \
                mock.patch("urllib.request.urlopen",
                           side_effect=AssertionError("пробный прогон вышел в сеть")), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["indexnow", "push", self.site, "--source", "manifest", "--site", SITE_NOTIFYORDER, "--key", "k" * 32,
                             "--manifest", os.path.join(self.dir, "m.json"), *extra])
        return code, out.getvalue()

    def test_the_dry_run_does_not_touch_the_network(self):
        code, _ = self.run_notify()
        self.assertEqual(code, 0)

    def test_the_dry_run_lists_the_addresses(self):
        _, out = self.run_notify()
        self.assertIn(SITE_NOTIFYORDER + "/a/", out)
        self.assertIn(SITE_NOTIFYORDER + "/b/", out)

    def test_open_critical_findings_are_named_before_sending(self):
        report = os.path.join(self.dir, "indexgap-check.json")
        with open(report, "w", encoding="utf-8") as fh:
            json.dump({"_indexgap": "x", "issues": [
                {"level": "critical", "url": SITE_NOTIFYORDER + "/a/", "code": "no-title", "message": "нет"}]},
                fh)
        cwd = os.getcwd()
        os.chdir(self.dir)
        self.addCleanup(os.chdir, cwd)
        _, out = self.run_notify()
        self.assertIn("критичн", out)


if __name__ == "__main__":
    unittest.main()
