# -*- coding: utf-8 -*-
"""
2.3, «стабилизация»: пометки стабильности команд, предупреждения об
устаревшем и справка команд без пустых заголовков групп.

Правила — STABILITY.md. Устаревшее работает как раньше, а предупреждение
идёт только в stderr: stdout (и JSON в нём) остаётся чистым. Каждое
предупреждение — один раз за запуск; INDEXGAP_NO_DEPRECATION=1 выключает все.
"""

import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода
import nonetwork  # noqa: F401
from helpers import REPO_ROOT, needs_repo_files, run, write

from indexgap import api, cli, i18n, mcp_server, stability

DEMO = os.path.join(REPO_ROOT, "examples", "demo-site")
SITE = "https://lumenly.example"
KEY = "abcdefgh12345678"
EXPERIMENTAL = ("analytics", "domain-check", "entity", "listings", "maps", "timeline")
GROUP_TITLES = [i18n.tr(title) for title, _ in cli.COMMAND_GROUPS]
ENGLISH_TITLES = ["Every day:", "Indexing:", "AI visibility:", "Setup:", "One-off:"]
MARK = "indexgap: предупреждение:"


def run_split(*argv):
    """`indexgap <argv>`: (код, stdout, stderr) — раздельно."""
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", err):
        try:
            code = cli.main(list(argv))
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop(stability.ENV, None)
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)

    def path(self, *parts):
        return os.path.join(self.dir, *parts)

    def site(self):
        target = self.path("site")
        if not os.path.isdir(target):
            shutil.copytree(DEMO, target)
        return target

    def gsc(self):
        target = self.path("gsc.csv")
        write(target, f"URL,Clicks\n{SITE}/,3\n")
        return target


class TestLabels(Base):
    def test_registry(self):
        known = set(cli.build_parser()._subparsers_map)
        self.assertLessEqual(set(stability.EXPERIMENTAL_COMMANDS), known)
        self.assertLessEqual(set(stability.DEPRECATED_COMMANDS), known)
        self.assertEqual(set(stability.EXPERIMENTAL_COMMANDS), set(EXPERIMENTAL))
        self.assertEqual(stability.of("notify"), stability.DEPRECATED)
        for name in known - set(EXPERIMENTAL) - {"notify"}:
            self.assertEqual(stability.of(name), stability.STABLE, name)

    def test_root_help_marks_experimental_and_deprecated_commands(self):
        code, out = run("--help")
        self.assertEqual(code, 0)
        lines = {line.split()[0]: line for line in out.splitlines()
                 if line.startswith("  ") and line.split()}
        for name in EXPERIMENTAL:
            self.assertIn("[экспериментальная]", lines[name], name)
        self.assertIn("[устарела, удаляется в 3.0]", lines["notify"])
        for name in ("check", "doctor", "indexnow", "cite"):
            self.assertNotIn("[", lines[name], name)

    def test_command_help_carries_the_label(self):
        for name in EXPERIMENTAL:
            code, out = run(name, "--help")
            self.assertEqual(code, 0, name)
            self.assertIn("[экспериментальная]", out, name)
        _, out = run("notify", "--help")
        self.assertIn("[устарела, удаляется в 3.0]", out)
        self.assertIn("indexnow push --source manifest", out)
        _, out = run("check", "--help")
        self.assertNotIn("[экспериментальная]", out)

    def test_english_labels(self):
        self.addCleanup(i18n.set_lang, "ru")
        _, out = run("--lang", "en", "--help")
        self.assertIn("[experimental]", out)
        self.assertIn("[deprecated, removed in 3.0]", out)
        _, out = run("--lang", "en", "maps", "--help")
        self.assertIn("[experimental]", out)

    def test_api_lists_commands_with_their_stability(self):
        listed = {c["name"]: c for c in api.commands()}
        self.assertEqual(set(listed), set(cli.build_parser()._subparsers_map))
        for name in EXPERIMENTAL:
            self.assertEqual(listed[name]["stability"], "experimental")
        self.assertEqual(listed["notify"]["stability"], "deprecated")
        self.assertEqual(listed["notify"]["replacement"], "indexnow push --source manifest")
        self.assertEqual(listed["check"], {"name": "check", "stability": "stable",
                                           "replacement": None})

    def test_mcp_tools_carry_the_stability(self):
        tools = {t["name"]: t for t in mcp_server.tool_definitions()}
        self.assertEqual(tools["analytics"]["_meta"]["indexgap/stability"], "experimental")
        self.assertIn("Экспериментальная", tools["listings"]["description"])
        self.assertEqual(tools["check"]["_meta"]["indexgap/stability"], "stable")
        self.assertNotIn("Экспериментальная", tools["check"]["description"])

    @needs_repo_files("STABILITY.md")
    def test_stability_md_lists_the_items(self):
        with open(os.path.join(REPO_ROOT, "STABILITY.md"), encoding="utf-8") as fh:
            text = fh.read()
        for item in EXPERIMENTAL + ("notify", "--gsc", "--no-check", "product", "--map",
                                    stability.ENV):
            self.assertIn(item, text)


class TestSubcommandHelp(Base):
    def test_no_empty_group_headers_in_any_command_help(self):
        for name in cli.build_parser()._subparsers_map:
            code, out = run(name, "--help")
            self.assertEqual(code, 0, name)
            for title in GROUP_TITLES:
                self.assertNotIn(f"\n{title}:", out, name)

    def test_no_empty_group_headers_in_english(self):
        self.addCleanup(i18n.set_lang, "ru")
        _, out = run("--lang", "en", "doctor", "--help")
        for title in ENGLISH_TITLES:
            self.assertNotIn(title, out)
        self.assertIn("--indexed", out)

    def test_root_help_keeps_the_groups(self):
        _, out = run("--help")
        for title in GROUP_TITLES:
            self.assertIn(f"\n{title}:", out)


class TestDeprecations(Base):
    def cases(self):
        site = self.site()
        return {
            "notify": ["notify", site, "--site", SITE, "--key", KEY, "--offline",
                       "--manifest", self.path("m.json")],
            "gsc-check": ["check", site, "--site", SITE, "--gsc", self.gsc(),
                          "--out", self.path("c.html")],
            "gsc-doctor": ["doctor", site, "--site", SITE, "--gsc", self.gsc(),
                           "--out", self.path("d.html")],
            "no-check": ["integrations", "--no-check", "--json"],
            "product": ["check", site, "--site", SITE, "--profile", "product",
                        "--out", self.path("p.html")],
            "engines-map": ["engines", "--map", "--countries", "US", "--json"],
        }

    WORDS = {"notify": "indexnow push --source manifest", "gsc-check": "--indexed google=",
             "gsc-doctor": "--indexed google=", "no-check": "--no-check",
             "product": "`saas`", "engines-map": "indexgap markets"}

    def test_each_warning_goes_to_stderr_once_and_names_the_replacement(self):
        for case, argv in self.cases().items():
            with self.subTest(case=case):
                code, out, err = run_split(*argv)
                self.assertEqual(code, 0, out + err)
                self.assertNotIn(MARK, out)
                self.assertEqual(err.count(MARK), 1, err)
                self.assertIn("3.0", err)
                self.assertIn(self.WORDS[case], err)
                self.assertIn(stability.ENV, err)

    def test_json_output_stays_parseable(self):
        for argv in (["integrations", "--no-check", "--json"],
                     ["engines", "--map", "--countries", "US", "--json"]):
            code, out, err = run_split(*argv)
            self.assertEqual(code, 0)
            json.loads(out)
            self.assertIn(MARK, err)

    def test_env_var_silences_every_warning(self):
        os.environ[stability.ENV] = "1"
        for case, argv in self.cases().items():
            with self.subTest(case=case):
                code, out, err = run_split(*argv)
                self.assertEqual(code, 0, out + err)
                self.assertNotIn(MARK, out + err)

    def test_deprecated_items_still_work_like_their_replacements(self):
        os.environ[stability.ENV] = "1"
        self.assertEqual(run("engines", "--map", "--countries", "RU,KZ"),
                         run("markets", "--countries", "RU,KZ"))
        self.assertEqual(run("integrations", "--no-check", "--json"),
                         run("integrations", "--json"))
        site = self.site()
        old = run_split("notify", site, "--site", SITE, "--key", KEY, "--offline",
                        "--manifest", self.path("a.json"))
        # Каталог — сразу после push: так argparse до 3.13 не теряет его за --source.
        new = run_split("indexnow", "push", site, "--source", "manifest", "--site", SITE,
                        "--key", KEY, "--offline", "--manifest", self.path("b.json"))
        self.assertEqual(old[0], 0)
        self.assertEqual(old[0], new[0], new[1] + new[2])
        self.assertEqual(old[1].replace("a.json", "b.json"), new[1])
        args = cli.build_parser().parse_args(["check", "--gsc", "gsc.csv"])
        self.assertEqual(args.gsc, "gsc.csv")
        code, _, _ = run_split("check", site, "--site", SITE, "--gsc", self.gsc(),
                               "--out", self.path("g.html"))
        self.assertEqual(code, 0)
        with open(self.path("g.json"), encoding="utf-8") as fh:
            self.assertTrue(json.load(fh)["issues"] is not None)

    def test_product_profile_from_the_config_warns_too(self):
        site = self.site()
        write(self.path("indexgap.json"), json.dumps({"site": SITE, "pages": "site",
                                                       "profile": "product"}))
        code, out, err = run_split("check", "--config", self.path("indexgap.json"),
                                   "--out", self.path("c.html"))
        self.assertEqual(code, 0, out + err)
        self.assertEqual(err.count(MARK), 1, err)
        self.assertIn("`saas`", err)
        self.assertTrue(os.path.isdir(site))

    def test_each_warning_once_per_run_and_again_next_run(self):
        stream = io.StringIO()
        stability.reset()
        self.assertTrue(stability.warn("gsc", stream))
        self.assertFalse(stability.warn("gsc", stream))
        stability.reset()
        self.assertTrue(stability.warn("gsc", stream))
        self.assertEqual(stream.getvalue().count(MARK), 2)

    def test_stable_commands_print_no_warning(self):
        code, out, err = run_split("markets", "--countries", "US", "--json")
        self.assertEqual(code, 0)
        self.assertNotIn(MARK, out + err)


if __name__ == "__main__":
    unittest.main()


class TestLatePositional(unittest.TestCase):
    """Каталог после флагов: `indexnow push --source manifest DIR` на любом Python."""

    def test_root_after_flags(self):
        from indexgap import cli
        parser = cli.build_parser()
        args, extra = parser.parse_known_args(
            ["indexnow", "push", "--source", "manifest", "public"])
        rest = cli._fill_late_positionals(parser, args, extra)
        self.assertEqual(rest, [])
        self.assertEqual(args.root, "public")
        self.assertEqual(args.action, "push")

    def test_extra_still_rejected(self):
        from indexgap import cli
        parser = cli.build_parser()
        args, extra = parser.parse_known_args(
            ["indexnow", "push", "--source", "manifest", "public", "more"])
        self.assertEqual(cli._fill_late_positionals(parser, args, extra), ["more"])
