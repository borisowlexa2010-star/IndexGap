# -*- coding: utf-8 -*-
"""
Реестр находок (`indexgap.findings`), публичный API (`indexgap.api`), единый
вес для сортировки и мелкие правки интеграций перед 2.0.
"""

import dataclasses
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

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import language  # noqa: F401,E402  — закрепляет русский язык вывода
import nonetwork  # noqa: F401,E402  — запрещает тестам выход в сеть
from helpers import needs_repo_files  # noqa: E402

from indexgap import api, checks, cli, findings, keys, repair, report  # noqa: E402
from indexgap import integrations as integ  # noqa: E402

FIXTURE = ROOT / "tests" / "fixture" / "131" / "site"
SECRET = "sk-Gatehouse-SECRET-0123456789"
BEIJING = "https://dashscope.aliyuncs.com/api/v1/services/aigc/text-generation/generation"


class TestWeight(unittest.TestCase):
    def test_one_weight_function_and_default(self):
        self.assertEqual(checks.weight("robots-blocks-all"), checks.CODE_WEIGHT["robots-blocks-all"])
        self.assertEqual(checks.weight("lumenly-unknown"), checks.DEFAULT_WEIGHT)

    def test_site_closed_sorts_before_minor_critical_findings(self):
        issues = [("critical", "https://lumenly.example/a/", "no-title", "x"),
                  ("critical", "https://lumenly.example/b/", "orphan", "x"),
                  ("critical", "robots.txt", "robots-blocks-all", "x"),
                  ("critical", "https://lumenly.example/c/", "lumenly-unknown", "x")]
        ordered = [i[2] for i in checks.sort_issues(issues)]
        self.assertEqual(ordered[0], "robots-blocks-all")
        self.assertEqual(ordered[-1], "lumenly-unknown")

    def test_report_first_things_put_site_access_first(self):
        # Раньше у всех трёх веса не было (99), и порядок решал случай.
        issues = [("critical", "", "ai-crawler-blocked", "x"),
                  ("critical", "", "content-signal-blocks-search", "x"),
                  ("critical", "", "robots-blocks-all", "x")]
        html = report._first_things(issues, {}, [])
        self.assertLess(html.index("robots-blocks-all"),
                        html.index("content-signal-blocks-search"))
        self.assertLess(html.index("content-signal-blocks-search"),
                        html.index("ai-crawler-blocked"))

    def test_template_risk_counts_a_shell_as_heavy(self):
        # js-shell не имел веса и считался «самым лёгким» (вес 50).
        self.assertGreater(checks._severity("critical", "js-shell"),
                           checks._severity("critical", "title-long"))


class TestFindings(unittest.TestCase):
    def test_registry_is_read_only_and_complete(self):
        self.assertIn("robots-blocks-all", findings.FINDINGS)
        self.assertEqual(len(findings.FINDINGS), len(list(findings.FINDINGS)))
        with self.assertRaises(TypeError):
            findings.FINDINGS["lumenly"] = None
        found = findings.get("robots-blocks-all")
        with self.assertRaises(dataclasses.FrozenInstanceError):
            found.weight = 99
        self.assertIsNone(findings.get("lumenly-unknown"))
        with self.assertRaises(KeyError):
            findings.FINDINGS["lumenly-unknown"]

    def test_fields_come_from_the_tables(self):
        found = findings.get("robots-blocks-all")
        self.assertEqual(found.code, "robots-blocks-all")
        self.assertEqual(found.family, "robots")
        self.assertEqual(found.weight, checks.weight("robots-blocks-all"))
        self.assertEqual(found.scope, "site")
        self.assertEqual(found.help, report.CODE_HELP["robots-blocks-all"])
        self.assertEqual(found.fix, repair.FIX["robots-blocks-all"])
        self.assertEqual(findings.get("orphan").scope, "page")

    def test_every_finding_is_filled(self):
        for code, found in findings.FINDINGS.items():
            self.assertTrue(found.family and found.help and found.fix, code)
            self.assertIn(found.scope, ("page", "site"), code)

    def test_families_in_docs_order(self):
        fams = findings.families()
        self.assertEqual(list(fams)[0], "invented-facts")
        self.assertIn("page-removed", fams["deploy"])
        self.assertEqual(findings.family_of("page-removed"), "deploy")

    def test_diff_codes_have_help_and_fix(self):
        for code in report.DIFF_HELP:
            self.assertIn(code, report.CODE_HELP)
            self.assertTrue(repair.FIX.get(code), code)


class TestApi(unittest.TestCase):
    def test_version_and_registry(self):
        from indexgap import __version__
        self.assertEqual(api.version(), __version__)
        self.assertIs(api.findings(), findings.FINDINGS)
        self.assertEqual(api.finding("js-shell").family, "indexing")
        self.assertEqual(api.families(), findings.families())

    def test_public_names_are_documented(self):
        for name in api.__all__:
            self.assertTrue(getattr(api, name).__doc__, name)

    def test_check_returns_the_report_data(self):
        result = api.check(str(FIXTURE), site="https://lumenly.example")
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(result["schema"], cli.JSON_SCHEMA)
        self.assertTrue(result["issues"])
        self.assertTrue(all({"level", "code", "url"} <= set(i) for i in result["issues"]))

    def test_doctor_without_evidence_raises_with_the_output(self):
        with self.assertRaises(api.IndexgapError) as caught:
            api.doctor(str(FIXTURE), site="https://lumenly.example")
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("--sitemap", caught.exception.output)

    def test_doctor_with_a_sitemap(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        sitemap = os.path.join(tmp, "sitemap.xml")
        with open(sitemap, "w", encoding="utf-8") as fh:
            fh.write('<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/'
                     'sitemap/0.9"><url><loc>https://lumenly.example/</loc></url></urlset>')
        result = api.doctor(str(FIXTURE), site="https://lumenly.example",
                            args=["--sitemap", sitemap])
        self.assertIn("funnel", result)
        self.assertEqual(result["schema"], cli.JSON_SCHEMA)


class TestPackaging(unittest.TestCase):
    def test_py_typed_and_package_discovery(self):
        self.assertTrue((ROOT / "indexgap" / "py.typed").is_file())
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn("[tool.setuptools.packages.find]", text)
        self.assertIn('include = ["indexgap*"]', text)
        self.assertIn('"py.typed"', text)
        self.assertNotRegex(text, r'(?m)^packages = \[')

    @needs_repo_files(".github/workflows/tests.yml")
    def test_ci_help_loop_covers_every_command(self):
        text = (ROOT / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")
        self.assertIn("_subparsers_map", text)
        self.assertNotRegex(text, r"for cmd in init plan")

    def test_the_parser_knows_its_commands(self):
        self.assertGreater(len(cli.build_parser()._subparsers_map), 20)

    def test_docs_do_not_count_commands_by_hand(self):
        text = (ROOT / "tools" / "build_docs.py").read_text(encoding="utf-8")
        self.assertNotRegex(text, r"(?i)\b(ten|eleven|twelve) commands\b")


class TestIntegrations(unittest.TestCase):
    def qwen(self, cfg):
        return next(i for i in integ.entries(env={}, cite_cfg=cfg) if i["name"] == "qwen")

    def test_dashscope_check_follows_the_configured_region(self):
        default = self.qwen(None)
        self.assertEqual(default["free_check"]["url"],
                         "https://dashscope-intl.aliyuncs.com/api/v1/models")
        beijing = self.qwen({"qwen": {"url": BEIJING}})
        self.assertEqual(beijing["free_check"]["url"],
                         "https://dashscope.aliyuncs.com/api/v1/models")
        self.assertEqual(beijing["host"], "dashscope.aliyuncs.com")
        # Общий раздел без своего адреса ничего не меняет.
        self.assertEqual(self.qwen({"model": "qwen-flash"})["free_check"]["url"],
                         default["free_check"]["url"])

    def test_probe_goes_to_the_configured_host(self):
        calls = []

        class Response:
            status = 200

            def read(self, *_):
                return b'{"data": []}'

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        def opener(request, timeout=None):
            calls.append(request.full_url)
            return Response()

        result = integ.run(env={"DASHSCOPE_API_KEY": SECRET}, send=True, opener=opener,
                           cite_cfg={"qwen": {"url": BEIJING}})
        qwen = next(i for i in result["integrations"] if i["name"] == "qwen")
        self.assertEqual(qwen["check"]["status"], "ok")
        self.assertIn("https://dashscope.aliyuncs.com/api/v1/models", calls)
        self.assertNotIn("https://dashscope-intl.aliyuncs.com/api/v1/models", calls)

    def test_rebase_leaves_unrelated_hosts_alone(self):
        spec = {"url": "https://other.example/v1/models"}
        self.assertIs(integ._rebase(spec, "https://api.example/x", "https://eu.example/x"), spec)
        self.assertIsNone(integ._rebase(None, "https://a.example/", "https://b.example/"))


class TestSetupNeedsSend(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        names = set()
        for item in integ.entries(env={}):
            names.update(item["env"])
            names.update(item["extra_env"])
        env = {name: "" for name in names}
        env.update({"HOME": self.tmp, "USERPROFILE": self.tmp,
                    "XDG_CONFIG_HOME": os.path.join(self.tmp, "xdg"), "APPDATA": ""})
        self.env = mock.patch.dict(os.environ, env)
        self.env.start()
        self.cwd = os.getcwd()
        os.chdir(self.tmp)
        keys.reset()

    def tearDown(self):
        os.chdir(self.cwd)
        keys.reset()
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_setup(self, *flags):
        class TTY(io.StringIO):
            def isatty(self):
                return True

        calls = []

        def opener(request, timeout=None):
            calls.append(request.full_url)
            raise AssertionError("сеть без --send")

        out = io.StringIO()
        with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", out), \
                mock.patch.object(sys, "stdin", TTY("")), \
                mock.patch("urllib.request.urlopen", side_effect=opener), \
                mock.patch("getpass.getpass", side_effect=[SECRET, ""]):
            code = cli.main(["integrations", "setup", "--group", "index", *flags])
        return code, out.getvalue(), calls

    def test_no_network_without_send(self):
        code, out, calls = self.run_setup()
        self.assertEqual(code, 0, out)
        self.assertEqual(calls, [])
        self.assertIn("--send", out)
        self.assertIn("Сохранено ключей: 1", out)
        self.assertNotIn(SECRET, out)

    def test_no_check_was_removed(self):
        # 3.0: `--no-check` ничего не делал и удалён — ошибка называет это, сети нет.
        try:
            code, out, calls = self.run_setup("--no-check")
        except SystemExit as exc:
            code, calls = exc.code, []
        self.assertEqual(code, 2)
        self.assertEqual(calls, [])

    def test_send_checks_the_entered_key(self):
        code, out, calls = self.run_setup("--send")
        self.assertEqual(code, 0, out)
        self.assertEqual(calls, ["https://api.webmaster.yandex.net/v4/user"])


class TestPrivacy(unittest.TestCase):
    def test_new_files_use_example_domains(self):
        for name in ("indexgap/findings.py", "indexgap/api.py", "tests/test_registry.py"):
            text = (ROOT / name).read_text(encoding="utf-8")
            for host in re.findall(r"https?://([a-z0-9.-]+)", text):
                self.assertTrue(host.endswith(".example"), (name, host))


if __name__ == "__main__":
    unittest.main()
