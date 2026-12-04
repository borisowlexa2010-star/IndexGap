# -*- coding: utf-8 -*-
"""
Хранение выходных данных (2.0.1): как пакет пишет и читает свои файлы.

  * отчёты, JSON, CSV, манифест и кэш пишутся атомарно и не насквозь через
    символическую ссылку, подложенную на место файла;
  * ячейка CSV из чужих данных (`=HYPERLINK(…)` в User-Agent) не становится
    формулой в таблице;
  * значение ключа не попадает ни в JSON на диске, ни в ответ сервера MCP;
  * испорченный файл (не UTF-8, обрезанный JSON) даёт понятную ошибку или
    пропускается, а не роняет команду трассировкой и не стирает данные;
  * сервер MCP читает и пишет только внутри каталога проекта.
"""

import csv
import datetime
import io
import json
import os
import shutil
import stat
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода
from indexgap import cite, cli, core, engines, history, indexnow, keys, mcp_server, publish
from indexgap.core import SourceError

SECRET = "sk-Lumenly-report-SECRET-0123456789"
POSIX = os.name != "nt" and hasattr(os, "symlink")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="indexgap-201-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def path(self, *parts):
        return os.path.join(self.tmp, *parts)

    def read(self, path):
        with open(path, encoding="utf-8") as fh:
            return fh.read()


class TestAtomicWrite(Base):
    def test_writes_text_and_bytes_and_leaves_no_temp_file(self):
        core.write_file(self.path("a.txt"), "привет")
        core.write_file(self.path("b.bin"), b"\x00\x01")
        self.assertEqual(self.read(self.path("a.txt")), "привет")
        self.assertEqual(sorted(os.listdir(self.tmp)), ["a.txt", "b.bin"])

    @unittest.skipUnless(POSIX, "символические ссылки и права POSIX")
    def test_a_planted_symlink_is_replaced_not_written_through(self):
        victim = self.path("victim.txt")
        with open(victim, "w", encoding="utf-8") as fh:
            fh.write("не трогать")
        os.symlink(victim, self.path("report.html"))
        core.write_file(self.path("report.html"), "<!-- indexgap-report -->")
        self.assertEqual(self.read(victim), "не трогать")
        self.assertFalse(os.path.islink(self.path("report.html")))

    @unittest.skipUnless(POSIX, "символические ссылки и права POSIX")
    def test_a_dangling_symlink_does_not_create_its_target(self):
        target = self.path("elsewhere", "planted.txt")
        os.makedirs(os.path.dirname(target))
        os.symlink(target, self.path("out.json"))
        core.write_file(self.path("out.json"), "{}")
        self.assertFalse(os.path.exists(target))

    @unittest.skipUnless(POSIX, "права POSIX")
    def test_mode_of_the_replaced_file_is_kept_and_private_is_0600(self):
        path = self.path("gsc.json")
        core.write_file(path, "{}")
        os.chmod(path, 0o600)
        core.write_file(path, "{\"a\": 1}")
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        core.write_file(self.path("new.json"), "{}", private=True)
        self.assertEqual(stat.S_IMODE(os.stat(self.path("new.json")).st_mode), 0o600)

    @unittest.skipUnless(POSIX, "символические ссылки и права POSIX")
    def test_html_report_goes_through_the_safe_writer(self):
        from indexgap import report
        victim = self.path("victim.txt")
        with open(victim, "w", encoding="utf-8") as fh:
            fh.write("не трогать")
        os.symlink(victim, self.path("indexgap-check.html"))
        report.build({"pages": [], "issues": []}, out_path=self.path("indexgap-check.html"),
                     site="https://lumenly.example")
        self.assertEqual(self.read(victim), "не трогать")


class TestCsvFormulas(Base):
    def test_formula_cells_are_neutralised_numbers_are_not(self):
        path = self.path("rows.csv")
        core.write_dicts(path, ["bot", "url", "delta", "query"], [
            {"bot": "=HYPERLINK(\"http://evil.example\",\"x\")", "url": "/a",
             "delta": -3, "query": "+1"},
            {"bot": "@SUM(A1)", "url": "-cmd", "delta": "-2.5", "query": "\tTAB"},
        ])
        with open(path, encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        self.assertEqual(rows[0]["bot"], "'=HYPERLINK(\"http://evil.example\",\"x\")")
        self.assertEqual(rows[0]["delta"], "-3")
        self.assertEqual(rows[0]["query"], "+1")
        self.assertEqual(rows[1]["bot"], "'@SUM(A1)")
        self.assertEqual(rows[1]["url"], "'-cmd")
        self.assertEqual(rows[1]["delta"], "-2.5")
        self.assertEqual(rows[1]["query"], "'\tTAB")


class TestHistory(Base):
    def test_two_runs_in_one_second_get_two_files(self):
        now = datetime.datetime(2026, 12, 1, 10, 0, 0)
        run = {"funnel": {"steps": []}}
        first = history.save(self.tmp, run, now=now)
        second = history.save(self.tmp, run, now=now)
        self.assertNotEqual(first, second)
        self.assertTrue(second.endswith("-2.json"))

    @unittest.skipUnless(POSIX, "символические ссылки")
    def test_a_dangling_symlink_named_like_a_run_is_skipped(self):
        now = datetime.datetime(2026, 12, 1, 10, 0, 0)
        os.makedirs(self.path("runs"))
        target = self.path("planted.json")
        os.symlink(target, self.path("runs", "2026-12-01T10-00-00.json"))
        saved = history.save(self.tmp, {"funnel": {}}, now=now)
        self.assertFalse(os.path.exists(target))
        self.assertTrue(saved.endswith("-2.json"))


class TestCorruptFiles(Base):
    def test_engines_cache_that_is_not_utf8_is_ignored(self):
        with open(self.path(engines.REGISTRY_CACHE), "wb") as fh:
            fh.write(b"\xff\xfe\x00garbage")
        result = engines.fetch_participants(cache_path_dir=self.tmp, offline=True)
        self.assertTrue(result["participants"])

    def test_engines_cache_is_not_put_into_shared_tmp(self):
        with mock.patch("os.makedirs", side_effect=OSError("read-only")):
            self.assertEqual(engines.cache_dir(), "")
            result = engines.fetch_participants(offline=True)
        self.assertTrue(result["participants"])

    def test_indexnow_log_with_broken_bytes_is_read_around(self):
        log = self.path(indexnow.LOG_NAME)
        with open(log, "wb") as fh:
            fh.write(b"\xff\xfe garbage\n")
            fh.write(json.dumps({"host": "lumenly.example", "accepted": 3,
                                 "at": "2026-11-30T10:00:00+00:00"}).encode() + b"\n")
        self.assertEqual(indexnow.last_push(log, "https://lumenly.example"), "2026-11-30")

    def test_key_store_that_is_not_utf8_is_not_overwritten(self):
        store = self.path("cfg", "indexgap", keys.FILE_NAME)
        os.makedirs(os.path.dirname(store))
        with open(store, "wb") as fh:
            fh.write(b"\xff\xfeOPENAI_API_KEY=old")
        with self.assertRaises(keys.KeyStoreError):
            keys.write("OPENAI_API_KEY", SECRET, path=store)
        with open(store, "rb") as fh:
            self.assertEqual(fh.read(), b"\xff\xfeOPENAI_API_KEY=old")

    def test_init_with_a_non_utf8_config_does_not_crash(self):
        from indexgap import install
        with open(self.path("indexgap.json"), "wb") as fh:
            fh.write(b"\xff\xfe{")
        try:
            install.run(self.tmp)
        except SourceError:
            pass                      # понятная ошибка — тоже не трассировка


class TestKeysStayOutOfFiles(Base):
    def setUp(self):
        super().setUp()
        self.env = mock.patch.dict(os.environ, {"OPENAI_API_KEY": SECRET})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_json_written_by_a_command_has_no_key_value(self):
        path = self.path("indexgap-cite.json")
        cli._write_json(path, {"errors": [f"openai: 401 Incorrect API key {SECRET}"],
                               "site": "https://lumenly.example"})
        text = self.read(path)
        self.assertNotIn(SECRET, text)
        self.assertIn("***", text)
        self.assertIn("https://lumenly.example", text)

    def test_cite_errors_are_masked_at_the_source(self):
        def fail(*_a, **_k):
            raise SourceError(f"OpenAI ответил 401. bad key {SECRET}")
        with mock.patch.object(cite, "ask", side_effect=fail):
            result = cite.measure(["вопрос"], "lumenly.example", providers=["openai"],
                                  runs=1, env={"OPENAI_API_KEY": SECRET}, pause=0)
        self.assertTrue(result["errors"])
        self.assertNotIn(SECRET, json.dumps(result))

    def test_indexnow_key_is_public_and_not_masked_in_reports(self):
        key = "a1b2c3d4e5f6a7b8"
        with mock.patch.dict(os.environ, {"INDEXNOW_KEY": key}):
            self.assertIn(key, keys.mask_report(f"https://lumenly.example/{key}.txt"))

    def test_mcp_result_is_masked(self):
        result = mcp_server._result({"tool": "check", "log": f"error {SECRET}"}, True)
        self.assertNotIn(SECRET, json.dumps(result))


class TestIndexNowKeyFile(Base):
    def test_key_file_holds_only_the_key(self):
        key = "a1b2c3d4e5f6a7b8"
        path = publish.write_key_file(self.tmp, key)
        with open(path, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), key)
        self.assertEqual(os.path.basename(path), f"{key}.txt")

    @unittest.skipUnless(POSIX, "символические ссылки")
    def test_key_file_does_not_follow_a_planted_symlink(self):
        key = "a1b2c3d4e5f6a7b8"
        target = self.path("outside.txt")
        os.makedirs(self.path("public"))
        os.symlink(target, self.path("public", f"{key}.txt"))
        publish.write_key_file(self.path("public"), key)
        self.assertFalse(os.path.exists(target))


class TestMcpConfinement(Base):
    def setUp(self):
        super().setUp()
        self.project = self.path("project")
        os.makedirs(self.project)
        self.env = mock.patch.dict(os.environ, {mcp_server.ROOTS_ENV: self.project})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.check = next(t for t in mcp_server.TOOLS if t["name"] == "check")

    def test_paths_inside_the_project_pass(self):
        argv = mcp_server.build_argv(self.check, {"root": self.project,
                                                  "indexed": [f"bing={self.project}/x.csv"]},
                                     self.project)
        self.assertIn(self.project, argv)

    def test_paths_outside_the_project_are_refused(self):
        for args in ({"root": self.tmp},
                     {"root": self.project, "dataset": os.path.join(self.tmp, "x.csv")},
                     {"root": self.project, "indexed": [f"google={self.tmp}/x.csv"]},
                     {"root": os.path.join(self.project, "..", "..")}):
            with self.subTest(args=args):
                with self.assertRaises(mcp_server.ToolError):
                    mcp_server.build_argv(self.check, args, self.project)

    @unittest.skipUnless(POSIX, "символические ссылки")
    def test_a_symlink_out_of_the_project_is_refused(self):
        os.symlink(self.tmp, os.path.join(self.project, "escape"))
        with self.assertRaises(mcp_server.ToolError):
            mcp_server.build_argv(self.check, {"root": os.path.join(self.project, "escape")},
                                  self.project)

    def test_key_files_are_refused_even_inside_the_project(self):
        with open(os.path.join(self.project, ".env"), "w", encoding="utf-8") as fh:
            fh.write(f"OPENAI_API_KEY={SECRET}\n")
        spec = next(t for t in mcp_server.TOOLS if t["name"] == "prompts_lint")
        with self.assertRaises(mcp_server.ToolError):
            mcp_server.build_argv(spec, {"csv": os.path.join(self.project, ".env")},
                                  self.project)

    def test_out_dir_outside_the_project_is_a_tool_error(self):
        result = mcp_server.call_tool("check", {"root": self.project,
                                                "out_dir": self.path("elsewhere")})
        self.assertTrue(result["isError"])
        self.assertFalse(os.path.exists(self.path("elsewhere")))

    def test_brand_name_is_not_a_path(self):
        spec = next(t for t in mcp_server.TOOLS if t["name"] == "listings")
        argv = mcp_server.build_argv(spec, {"brand": "Lumenly"}, self.project)
        self.assertIn("Lumenly", argv)


class TestCtrGapOut(Base):
    def test_ctr_gap_out_refuses_a_foreign_file_before_reading_exports(self):
        foreign = self.path("notes.json")
        with open(foreign, "w", encoding="utf-8") as fh:
            fh.write("{\"mine\": true}")
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", err):
            code = cli.main(["ctr-gap", self.path("missing.csv"), "--out", foreign])
        self.assertEqual(code, 2)
        self.assertEqual(self.read(foreign), "{\"mine\": true}")


if __name__ == "__main__":
    unittest.main()
