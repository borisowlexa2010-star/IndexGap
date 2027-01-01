# -*- coding: utf-8 -*-
"""
2.3, «стабилизация»: пометки стабильности команд и справка команд без пустых
заголовков групп. 3.0.1: IndexGap ничего не удаляет.

Правила — STABILITY.md. Всё, что 3.0 удалил, вернулось тихим синонимом: старое
имя работает ровно как в 2.4 и даёт тот же результат, что новое, без строки в
stderr и без упоминания в справке. Механизм предупреждений об устаревшем
остаётся (устаревшего нет), и INDEXGAP_NO_DEPRECATION=1 по-прежнему принимается.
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
EXPERIMENTAL = ("analytics", "domain-check", "entity", "google-ai", "listings", "maps",
                "timeline", "topvisor")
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
        # Старые команды работают, но в списке команд их нет.
        self.assertFalse(set(stability.COMMAND_ALIASES) & known)
        self.assertNotIn("notify", known)
        self.assertEqual(set(cli.build_parser()._aliases_map), set(stability.COMMAND_ALIASES))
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
        # 3.1 добавил `function` — имя функции api, которая выполняет команду.
        self.assertEqual(listed["check"], {"name": "check", "stability": "stable",
                                           "replacement": None, "function": "check"})
        self.assertEqual(listed["ctr-gap"]["function"], "ctr_gap")
        self.assertIsNone(listed["init"]["function"])
        for entry in listed.values():
            if entry["function"]:
                self.assertTrue(callable(getattr(api, entry["function"])), entry)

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
                                    "## Aliases", stability.ENV):
            self.assertIn(item, text)
        self.assertNotIn("Removed in 3.0", text)
        # Каждый синоним из таблиц stability.py назван в STABILITY.md.
        section = text.split("## Aliases", 1)[1].split("\n## ", 1)[0]
        for _kind, old, new in stability.aliases():
            with self.subTest(old=old):
                self.assertIn(old.split()[-1], section)
                if new:
                    self.assertIn(new.split()[0], section)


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


# Пороги профиля `product` в 2.4.0 (indexgap/profiles.py, коммит 28333ca).
PRODUCT_2_4 = {
    "checks": {"thin_words": 300, "near_duplicate": 0.85, "similar": 0.70,
               "max_click_depth": 3, "boilerplate_min_pages": 12},
    "content": {"template_share": 0.90, "min_pages_for_seams": 10},
    "aeo": {"answer_min": 60, "answer_max": 280, "question_share": 0.35},
    "expects_dataset": False,
}


def strip_report(data):
    """JSON отчёта без полей, которые меняются от запуска к запуску."""
    return {k: v for k, v in data.items()
            if k not in ("generated", "generated_at", "_indexgap", "argv", "inputs")}


class TestAliases(Base):
    """
    3.0.1: всё, что 3.0 удалил, снова работает — как в 2.4, молча. Старое имя
    даёт тот же код, тот же stdout и тот же JSON, что новое; stderr пуст.
    """

    def same(self, old_argv, new_argv, files=()):
        """Запуск со старым и с новым именем: всё одинаково, stderr пуст."""
        results = []
        for argv in (old_argv, new_argv):
            for name in files:
                for ext in (".html", ".json"):
                    path = self.path(name + ext)
                    if os.path.exists(path):
                        os.remove(path)
            code, out, err = run_split(*argv)
            data = {}
            for name in files:
                with open(self.path(name + ".json"), encoding="utf-8") as fh:
                    data[name] = strip_report(json.load(fh))
            results.append((code, out, err, data))
        old, new = results
        self.assertEqual(old[2], "", old[2])
        self.assertNotIn(MARK, old[1] + old[2])
        self.assertEqual(old, new)
        return old

    def test_notify_is_indexnow_push_from_the_manifest(self):
        site = self.site()
        common = [site, "--site", SITE, "--key", KEY, "--offline", "--manifest",
                  self.path("m.json")]
        code, out, err, _ = self.same(
            ["notify", *common],
            ["indexnow", "push", site, "--source", "manifest", *common[1:]])
        self.assertEqual(code, 0, out + err)
        self.assertIn(SITE, out)

    def test_notify_takes_every_2_4_flag(self):
        site = self.site()
        argv = ["notify", site, "--site", SITE, "--key", KEY, "--offline", "--first",
                "--write-key", "--key-dir", self.path("pub"), "--out-dir", self.path("pub"),
                "--key-location", f"{SITE}/{KEY}.txt", "--manifest", self.path("m2.json"),
                "--config", "", "--profile", "catalog", "--home", SITE + "/"]
        code, out, err = run_split(*argv)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(err, "")
        self.assertTrue(os.path.exists(self.path("pub", f"{KEY}.txt")))

    def test_notify_late_directory_and_env_file(self):
        site = self.site()
        code, out, err = run_split("notify", "--site", SITE, "--key", KEY, "--offline",
                                   "--manifest", self.path("m3.json"), "--lang", "en", site)
        self.addCleanup(i18n.set_lang, "ru")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(err, "")

    def test_gsc_is_indexed_google(self):
        site = self.site()
        for command in ("check", "doctor"):
            with self.subTest(command=command):
                out = self.path(command)
                code, _, _, data = self.same(
                    [command, site, "--site", SITE, "--gsc", self.gsc(), "--out", out + ".html"],
                    [command, site, "--site", SITE, "--indexed", f"google={self.gsc()}",
                     "--out", out + ".html"], files=(command,))
                self.assertIn(code, (0, 1))
                self.assertTrue(data[command])

    def test_gsc_through_the_api_args(self):
        site = self.site()
        old = api.check(site, SITE, args=["--gsc", self.gsc()])
        new = api.check(site, SITE, indexed=[f"google={self.gsc()}"])
        for data in (old, new):
            data.pop("generated", None)
        self.assertEqual(old, new)

    def test_integrations_no_check_does_nothing(self):
        code, out, _, _ = self.same(["integrations", "--no-check", "--json"],
                                    ["integrations", "--json"])
        self.assertEqual(code, 0)
        json.loads(out)

    def test_engines_map_is_markets(self):
        for extra in ([], ["--json"]):
            with self.subTest(extra=extra):
                code, out, _, _ = self.same(["engines", "--map", "--market", "US,RU", *extra],
                                            ["markets", "--market", "US,RU", *extra])
                self.assertEqual(code, 0)

    def test_product_profile_runs_with_its_2_4_thresholds(self):
        site = self.site()
        code, out, err = run_split("check", site, "--site", SITE, "--profile", "product",
                                   "--out", self.path("p.html"))
        self.assertEqual(code, 0, out + err)
        self.assertEqual(err, "")
        self.assertTrue(os.path.exists(self.path("p.json")))

    def test_product_profile_equals_2_4(self):
        from indexgap import profiles
        product = profiles.get("product")
        for key, value in PRODUCT_2_4.items():
            with self.subTest(key=key):
                self.assertEqual(product[key], value)
        self.assertNotIn("page_types", product)
        self.assertEqual(profiles.apply({}, "Product")["_page_types"], {})
        merged = profiles.apply({}, "product")
        for section in ("checks", "content", "aeo"):
            self.assertEqual(merged[section], PRODUCT_2_4[section])

    def test_product_profile_from_the_config(self):
        self.site()
        write(self.path("indexgap.json"), json.dumps({"site": SITE, "pages": "site",
                                                       "profile": "product"}))
        code, out, err = run_split("check", "--config", self.path("indexgap.json"),
                                   "--out", self.path("c.html"))
        self.assertEqual(code, 0, out + err)
        self.assertEqual(err, "")

    def test_product_profile_stays_out_of_the_list(self):
        from indexgap import profiles
        self.assertNotIn("product", profiles.PROFILES)
        code, out = run("profiles")
        self.assertEqual(code, 0)
        self.assertNotIn("product", out.split())

    def test_env_var_is_accepted_and_changes_nothing(self):
        argv = ["markets", "--countries", "US", "--json"]
        plain = run_split(*argv)
        os.environ[stability.ENV] = "1"
        self.assertEqual(run_split(*argv), plain)

    def test_old_names_are_not_in_the_help(self):
        _, out = run("--help")
        self.assertNotIn("notify", out)
        for (command, old), _new in stability.FLAG_ALIASES.items():
            with self.subTest(command=command, old=old):
                _, out = run(command, "--help")
                words = out.replace(",", " ").replace("[", " ").replace("]", " ").split()
                self.assertNotIn(old, words)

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


class TestAliasTargets(unittest.TestCase):
    """Guard: у каждого синонима есть живая цель — команда, флаг, профиль, аргумент."""

    def test_command_aliases(self):
        parser = cli.build_parser()
        for old, new in stability.COMMAND_ALIASES.items():
            with self.subTest(old=old):
                words = new.split()
                self.assertEqual(words[0], "indexgap")
                self.assertIn(words[1], parser._subparsers_map)
                self.assertIn(old, parser._aliases_map)
                target = parser._subparsers_map[words[1]]
                options = {o for a in target._actions for o in a.option_strings}
                for word in words[2:]:
                    if word.startswith("--"):
                        self.assertIn(word, options)

    def test_flag_aliases(self):
        commands = cli.build_parser()._subparsers_map
        for (command, old), new in stability.FLAG_ALIASES.items():
            with self.subTest(command=command, old=old):
                self.assertIn(command, commands)
                options = {o: a for a in commands[command]._actions for o in a.option_strings}
                self.assertIn(old, options)
                if new is None:
                    continue                  # флаг ничего не делал: цели нет
                if new.startswith("indexgap "):
                    self.assertIn(new.split()[1], commands)
                    continue
                flag = new.split()[0]
                self.assertIn(flag, options)
                if stability.same_flag(new):
                    self.assertIs(options[old], options[flag])

    def test_profile_aliases(self):
        from indexgap import profiles
        for old, new in stability.PROFILE_ALIASES.items():
            with self.subTest(old=old):
                self.assertIn(new, profiles.PROFILES)
                self.assertIn(old, profiles.LEGACY_PROFILES)
                self.assertNotIn(old, profiles.PROFILES)

    def test_mcp_arg_aliases(self):
        params = {p["name"] for t in mcp_server.TOOLS for p in t["params"]}
        for old, new in stability.MCP_ARG_ALIASES.items():
            with self.subTest(old=old):
                self.assertIn(new, params)
                self.assertNotIn(old, params)

    def test_aliases_list_everything(self):
        rows = stability.aliases()
        self.assertEqual(len(rows), len(stability.COMMAND_ALIASES) + len(stability.FLAG_ALIASES)
                         + len(stability.PROFILE_ALIASES) + len(stability.MCP_ARG_ALIASES))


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
