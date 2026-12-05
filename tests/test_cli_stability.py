# -*- coding: utf-8 -*-
"""
2.3, «стабилизация»: пометки стабильности команд и справка команд без пустых
заголовков групп. 3.0: устаревшее в 2.x удалено.

Правила — STABILITY.md. Удалённое имя не работает, но и не «неизвестный
аргумент»: код 2 и ошибка в stderr, которая называет замену; stdout пуст.
Механизм предупреждений об устаревшем остаётся (в 3.0 устаревшего нет), и
INDEXGAP_NO_DEPRECATION=1 по-прежнему принимается.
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
        self.assertFalse(set(stability.REMOVED_COMMANDS) & known)
        self.assertNotIn("notify", known)
        for name in known - set(EXPERIMENTAL):
            self.assertEqual(stability.of(name), stability.STABLE, name)

    def test_root_help_marks_experimental_commands(self):
        code, out = run("--help")
        self.assertEqual(code, 0)
        lines = {line.split()[0]: line for line in out.splitlines()
                 if line.startswith("  ") and line.split()}
        for name in EXPERIMENTAL:
            self.assertIn("[экспериментальная]", lines[name], name)
        self.assertNotIn("notify", lines)
        self.assertNotIn("[устарела", out)
        for name in ("check", "doctor", "indexnow", "cite"):
            self.assertNotIn("[", lines[name], name)

    def test_command_help_carries_the_label(self):
        for name in EXPERIMENTAL:
            code, out = run(name, "--help")
            self.assertEqual(code, 0, name)
            self.assertIn("[экспериментальная]", out, name)
        _, out = run("check", "--help")
        self.assertNotIn("[экспериментальная]", out)

    def test_english_labels(self):
        self.addCleanup(i18n.set_lang, "ru")
        _, out = run("--lang", "en", "--help")
        self.assertIn("[experimental]", out)
        self.assertNotIn("[deprecated", out)
        _, out = run("--lang", "en", "maps", "--help")
        self.assertIn("[experimental]", out)

    def test_a_deprecated_command_would_be_labelled(self):
        # Механизм на будущее: команда из DEPRECATED_COMMANDS помечается.
        with mock.patch.dict(stability.DEPRECATED_COMMANDS, {"status": "check"}):
            self.assertEqual(stability.of("status"), stability.DEPRECATED)
            self.assertEqual(stability.label("status"), "[устарела, будет удалена]")

    def test_api_lists_commands_with_their_stability(self):
        listed = {c["name"]: c for c in api.commands()}
        self.assertEqual(set(listed), set(cli.build_parser()._subparsers_map))
        for name in EXPERIMENTAL:
            self.assertEqual(listed[name]["stability"], "experimental")
        self.assertNotIn("notify", listed)
        self.assertFalse([c for c in listed.values() if c["stability"] == "deprecated"])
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
                                    "Removed in 3.0", stability.ENV):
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


class TestRemoved(Base):
    """2.x-устаревшее удалено в 3.0: ошибка с заменой, код 2, stdout пуст."""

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
            "engines-map": ["engines", "--map", "--market", "US", "--json"],
        }

    WORDS = {"notify": "indexnow push --source manifest", "gsc-check": "--indexed google=",
             "gsc-doctor": "--indexed google=", "no-check": "--no-check",
             "product": "`saas`", "engines-map": "indexgap markets"}

    def test_each_removed_item_names_its_replacement(self):
        for case, argv in self.cases().items():
            with self.subTest(case=case):
                code, out, err = run_split(*argv)
                self.assertEqual(code, 2, out + err)
                if case != "product":
                    # Профиль проверяется после чтения страниц: «Разобрано страниц»
                    # успевает напечататься, отчёт — нет.
                    self.assertEqual(out.strip(), "")
                self.assertNotIn(MARK, err)
                self.assertNotIn("Traceback", err)
                self.assertIn("3.0", err)
                self.assertIn(self.WORDS[case], err)
        # Отчёты не написаны: команда остановилась до работы.
        self.assertFalse(os.path.exists(self.path("c.html")))
        self.assertFalse(os.path.exists(self.path("m.json")))

    def test_env_var_does_not_bring_them_back(self):
        os.environ[stability.ENV] = "1"
        for case, argv in self.cases().items():
            with self.subTest(case=case):
                code, out, err = run_split(*argv)
                self.assertEqual(code, 2, out + err)
                self.assertIn(self.WORDS[case], err)

    def test_the_replacements_work(self):
        self.assertEqual(run("engines", "--market", "RU,KZ", "--json")[0], 0)
        code, out = run("markets", "--market", "US", "--json")
        self.assertEqual(code, 0)
        json.loads(out)
        code, out = run("integrations", "--json")
        self.assertEqual(code, 0)
        json.loads(out)
        site = self.site()
        # Каталог — сразу после push: так argparse до 3.13 не теряет его за --source.
        code, out, err = run_split("indexnow", "push", site, "--source", "manifest",
                                   "--site", SITE, "--key", KEY, "--offline",
                                   "--manifest", self.path("b.json"))
        self.assertEqual(code, 0, out + err)
        code, _, _ = run_split("check", site, "--site", SITE, "--indexed",
                               f"google={self.gsc()}", "--out", self.path("g.html"))
        self.assertEqual(code, 0)
        with open(self.path("g.json"), encoding="utf-8") as fh:
            self.assertTrue(json.load(fh)["issues"] is not None)
        code, out, err = run_split("check", site, "--site", SITE, "--profile", "saas",
                                   "--out", self.path("s.html"))
        self.assertEqual(code, 0, out + err)

    def test_product_profile_from_the_config_is_a_clear_error(self):
        site = self.site()
        write(self.path("indexgap.json"), json.dumps({"site": SITE, "pages": "site",
                                                       "profile": "product"}))
        code, out, err = run_split("check", "--config", self.path("indexgap.json"),
                                   "--out", self.path("c.html"))
        self.assertEqual(code, 2, out + err)
        self.assertIn("`product`", err)
        self.assertIn("`saas`", err)
        self.assertIn("3.0", err)
        self.assertNotIn("Traceback", err)
        self.assertTrue(os.path.isdir(site))

    def test_product_profile_in_english(self):
        from indexgap import profiles
        from indexgap.core import SourceError
        self.addCleanup(i18n.set_lang, "ru")
        i18n.set_lang("en")
        with self.assertRaises(SourceError) as caught:
            profiles.get("Product")
        self.assertIn("the `product` profile was removed in 3.0: use `saas`",
                      str(caught.exception))
        self.assertNotIn("product", profiles.PROFILES)

    def test_warning_mechanism_stays_for_future_deprecations(self):
        stream = io.StringIO()
        with mock.patch.dict(stability.DEPRECATIONS, {"future": "старое {a0}"}):
            stability.reset()
            self.assertTrue(stability.warn("future", stream))
            self.assertFalse(stability.warn("future", stream))
            stability.reset()
            self.assertTrue(stability.warn("future", stream))
        self.assertEqual(stream.getvalue().count(MARK), 2)
        self.assertIn(stability.REMOVAL, stream.getvalue())

    def test_stable_commands_print_no_warning(self):
        code, out, err = run_split("markets", "--market", "US", "--json")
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
