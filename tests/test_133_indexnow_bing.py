# -*- coding: utf-8 -*-
"""
1.33: IndexNow по портфелю и Bing Webmaster API.

* `indexgap indexnow setup` — ключ, файл ключа и раздел "indexnow" в
  indexgap.json; для портфеля — свой ключ у каждого проекта.
* `indexgap indexnow push --changed` — изменения по lastmod sitemap или git,
  отправка тем же кодом, что у notify, журнал ответов.
* `indexnow-missing` в doctor и portfolio.
* `indexgap bing pull` / `bing submit` и BING_WEBMASTER_API_KEY в integrations.

Сеть закрыта (`nonetwork`), ответы API подменены.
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
import urllib.parse
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401
import nonetwork  # noqa: F401
from helpers import needs_repo_files

from indexgap import (bing_webmaster, checks, cli, indexnow, portfolio, publish, refdata,
                      repair, report, settings)
from indexgap import integrations as integ
from indexgap.core import SourceError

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
            code, out = run("notify", "--offline")
        opened.assert_not_called()
        self.assertEqual(code, 0, out)
        self.assertIn("--send", out)

    def test_notify_without_any_key_explains(self):
        self.write_config({"site": SITE, "pages": "public"})
        code, out = run("notify", "--offline")
        self.assertEqual(code, 2)
        self.assertIn("indexgap indexnow setup", out)

    def test_notify_explicit_key_still_works(self):
        self.write_config({"site": SITE, "pages": "public"})
        code, out = run("notify", "--offline", "--key", KEY)
        self.assertEqual(code, 0, out)

    def test_notify_is_indexnow_push_from_the_manifest(self):
        """2.1: `notify` — псевдоним, вывод и код совпадают до символа."""
        self.assertIs(cli.build_parser().parse_args(["notify"]).func, cli.cmd_indexnow)
        with mock.patch.object(publish, "_open") as opened:
            old = run("notify", "--offline")
            new = run("indexnow", "push", "--source", "manifest", "--offline")
        opened.assert_not_called()
        self.assertEqual(old, new)
        self.assertEqual(old[0], 0, old[1])

    def test_manifest_source_is_one_project(self):
        code, out = run("indexnow", "push", "--source", "manifest", "--portfolio", "p.json")
        self.assertEqual(code, 2)
        self.assertIn("--source manifest", out)

    def test_notify_keeps_its_flags(self):
        _, out = run("notify", "--help")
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


if __name__ == "__main__":
    unittest.main()
