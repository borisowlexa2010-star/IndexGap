# -*- coding: utf-8 -*-
"""
Скиллы: `indexgap skills` и устаревание скиллов проекта.

Собрано из:
- test_133_skills.py — `indexgap skills`: скиллы ставятся любому агенту из самого пакета.
- test_stale_skills.py — Скиллы проекта стареют вместе с пакетом.
"""

import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock
import zipfile

import language  # noqa: F401  — закрепляет русский язык вывода

from indexgap import agent_skills, cli, i18n, install
from indexgap.core import SourceError


# ============================================================================
# test_133_skills.py
#
# `indexgap skills`: скиллы ставятся любому агенту из самого пакета.
#
# Здесь проверяется то, за что человек не простит: чужой текст в AGENTS.md
# не трогается, второй прогон не плодит копии блока, `--dry-run` ничего не
# пишет, а ZIP для claude.ai устроен так, как его принимает загрузка, —
# папка `<имя>/SKILL.md` и фронтматтер по правилам Agent Skills.
# ============================================================================


def run(*argv):
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = cli.main(list(argv))
    finally:
        i18n.set_lang("ru")          # --lang en не должен утечь в соседние тесты
    return code, out.getvalue()


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class Base(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="indexgap-133-skills-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.home = os.path.join(self.root, "home")
        self.project = os.path.join(self.root, "project")
        os.makedirs(self.home)
        os.makedirs(self.project)
        env = mock.patch.dict(os.environ, {"HOME": self.home, "USERPROFILE": self.home})
        env.start()
        self.addCleanup(env.stop)


class TestCatalogue(unittest.TestCase):
    def test_every_skill_folder_is_listed_with_both_languages(self):
        source = install.skills_source()
        folders = sorted(d for d in os.listdir(source)
                         if os.path.isfile(os.path.join(source, d, "SKILL.md")))
        skills = agent_skills.catalog()
        self.assertEqual([s["name"] for s in skills], folders)
        self.assertGreaterEqual(len(skills), 6)
        for skill in skills:
            self.assertIn("ru", skill["langs"])
            self.assertIn("en", skill["langs"])

    def test_frontmatter_is_valid_agent_skills_in_both_languages(self):
        for skill in agent_skills.catalog():
            for lang in skill["langs"]:
                with self.subTest(skill=skill["name"], lang=lang):
                    text = agent_skills.normalized(agent_skills.skill_text(skill, lang))
                    self.assertEqual(agent_skills.problems(text, skill["name"]), [])
                    data = agent_skills.meta(text)
                    self.assertLessEqual(len(data["description"]), 1024)
                    self.assertLessEqual(len(data["name"]), 64)

    def test_normalized_frontmatter_is_one_line_per_field_and_keeps_the_body(self):
        skill = agent_skills.select(agent_skills.catalog(), "review")[0]
        original = agent_skills.skill_text(skill, "en")
        text = agent_skills.normalized(original)
        head = text.split("---")[1].strip().splitlines()
        self.assertEqual([line.split(":")[0] for line in head], ["name", "description"])
        self.assertEqual(agent_skills.meta(text)["description"],
                         agent_skills.meta(original)["description"])
        self.assertTrue(text.endswith(original.split("\n---\n", 1)[1]))
        # Значение в двойных кавычках — это JSON-строка, а она корректный YAML.
        value = head[1].split(":", 1)[1].strip()
        self.assertEqual(json.loads(value), agent_skills.meta(original)["description"])

    def test_every_skill_says_how_to_run_without_installing(self):
        for skill in agent_skills.catalog():
            for lang in skill["langs"]:
                with self.subTest(skill=skill["name"], lang=lang):
                    text = agent_skills.skill_text(skill, lang)
                    self.assertIn("uvx indexgap", text)
                    self.assertIn("pipx install indexgap", text)
                    self.assertLess(text.index("uvx indexgap"),
                                    text.index("pipx install indexgap"))

    def test_problems_catches_a_bad_name_and_a_long_description(self):
        self.assertTrue(agent_skills.problems("---\nname: Bad_Name\ndescription: x\n---\n", "x"))
        self.assertTrue(agent_skills.problems("---\nname: a\ndescription: x\n---\n", "b"))
        long = "---\nname: a\ndescription: " + "x" * 1100 + "\n---\n"
        self.assertTrue(agent_skills.problems(long, "a"))

    def test_purpose_is_the_first_clause(self):
        self.assertEqual(agent_skills.purpose("Audit a CSV: more text. Even more."),
                         "Audit a CSV")

    def test_unknown_skill_is_named(self):
        with self.assertRaises(SourceError) as ctx:
            agent_skills.select(agent_skills.catalog(), "review,nope")
        self.assertIn("nope", str(ctx.exception))

    def test_list_json(self):
        code, out = run("skills", "list", "--json", "--lang", "en")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertIn("indexgap-review", [d["name"] for d in data])
        self.assertTrue(all(d["purpose"] for d in data))


class TestInstall(Base):
    def test_claude_code_global_goes_to_home_and_is_byte_identical(self):
        code, out = run("skills", "install", "--global")
        self.assertEqual(code, 0, out)
        for skill in agent_skills.catalog():
            path = os.path.join(self.home, ".claude", "skills", skill["name"], "SKILL.md")
            self.assertEqual(read(path), agent_skills.skill_text(skill, "ru"))

    def test_claude_code_project_copy_is_not_stale_for_check(self):
        code, _ = run("skills", "install", "--project", self.project, "--lang", "en")
        self.assertEqual(code, 0)
        self.assertEqual(install.stale_skills(self.project), [])
        self.assertTrue(os.path.isfile(os.path.join(
            self.project, ".claude", "skills", "indexgap-plan", "SKILL.md")))

    def test_codex_merges_a_block_into_agents_md_once(self):
        agents = os.path.join(self.project, "AGENTS.md")
        with open(agents, "w", encoding="utf-8") as fh:
            fh.write("# Team rules\n\nNever push on Fridays.\n")
        for _ in range(2):
            code, out = run("skills", "install", "--project", self.project,
                            "--agent", "codex", "--lang", "en")
            self.assertEqual(code, 0, out)
        text = read(agents)
        self.assertTrue(text.startswith("# Team rules\n\nNever push on Fridays.\n"))
        self.assertEqual(text.count(agent_skills.BLOCK_START), 1)
        self.assertEqual(text.count(agent_skills.BLOCK_END), 1)
        self.assertIn(".agents/skills/indexgap-review/SKILL.md", text)
        self.assertTrue(os.path.isfile(os.path.join(
            self.project, ".agents", "skills", "indexgap-review", "SKILL.md")))
        self.assertIn("[unchanged]", out)

    def test_text_after_the_block_survives_an_update(self):
        agents = os.path.join(self.project, "AGENTS.md")
        run("skills", "install", "--project", self.project, "--agent", "generic",
            "--only", "plan")
        with open(agents, "a", encoding="utf-8") as fh:
            fh.write("\n## Mine\nkeep me\n")
        run("skills", "install", "--project", self.project, "--agent", "generic")
        text = read(agents)
        self.assertIn("## Mine\nkeep me", text)
        self.assertIn("indexgap-cite", text)
        self.assertEqual(text.count(agent_skills.BLOCK_START), 1)

    def test_init_block_and_skills_block_coexist(self):
        install.update_agents_md(self.project, {"profile": "catalog", "content": "./out",
                                                "site": "https://lumenly.example/",
                                                "dataset": ""}, create=True)
        run("skills", "install", "--project", self.project, "--agent", "codex")
        text = read(os.path.join(self.project, "AGENTS.md"))
        self.assertEqual(text.count(install.AGENTS_START), 1)
        self.assertEqual(text.count(agent_skills.BLOCK_START), 1)

    def test_cursor_gets_skills_and_a_rule_file(self):
        code, out = run("skills", "install", "--project", self.project, "--agent", "cursor",
                        "--lang", "en")
        self.assertEqual(code, 0, out)
        rule = read(os.path.join(self.project, ".cursor", "rules", "indexgap.mdc"))
        self.assertTrue(rule.startswith("---\ndescription: "))
        self.assertIn("alwaysApply: false", rule)
        self.assertIn(".cursor/skills/indexgap-cite/SKILL.md", rule)
        skill = read(os.path.join(self.project, ".cursor", "skills", "indexgap-cite", "SKILL.md"))
        self.assertEqual(agent_skills.problems(skill, "indexgap-cite"), [])

    def test_gemini_gets_skills_and_a_gemini_md_section(self):
        code, _ = run("skills", "install", "--project", self.project, "--agent", "gemini")
        self.assertEqual(code, 0)
        text = read(os.path.join(self.project, "GEMINI.md"))
        self.assertIn(".gemini/skills/indexgap-plan/SKILL.md", text)
        self.assertIn("uvx indexgap", text)

    def test_global_install_for_other_agents_writes_no_rules_file(self):
        result = agent_skills.plan("gemini", "global", lang="en", home=self.home)
        self.assertEqual({f["kind"] for f in result["files"]}, {"skill"})
        self.assertTrue(all(f["path"].startswith(os.path.join(self.home, ".gemini", "skills"))
                            for f in result["files"]))
        codex = agent_skills.plan("codex", "global", lang="en", home=self.home)
        self.assertTrue(codex["files"][0]["path"].startswith(
            os.path.join(self.home, ".agents", "skills")))

    def test_dry_run_writes_nothing(self):
        code, out = run("skills", "install", "--project", self.project, "--agent", "codex",
                        "--dry-run")
        self.assertEqual(code, 0)
        self.assertEqual(os.listdir(self.project), [])
        self.assertIn("AGENTS.md", out)
        self.assertIn(agent_skills.BLOCK_START, out)

    def test_only_installs_the_named_skills(self):
        run("skills", "install", "--project", self.project, "--only", "review,indexgap-plan")
        names = sorted(os.listdir(os.path.join(self.project, ".claude", "skills")))
        self.assertEqual(names, ["indexgap-plan", "indexgap-review"])

    def test_global_and_project_together_is_an_error(self):
        code, out = run("skills", "install", "--global", "--project", self.project)
        self.assertEqual(code, 2)
        self.assertIn("--global", out)

    def test_unknown_agent_is_an_argument_error(self):
        code, out = run("skills", "install", "--project", self.project, "--agent", "vim")
        self.assertEqual(code, 2)
        self.assertIn("vim", out)

    @unittest.skipIf(os.name == "nt", "символические ссылки")
    def test_a_symlinked_rules_file_is_not_followed(self):
        outside = os.path.join(self.root, "outside.md")
        with open(outside, "w", encoding="utf-8") as fh:
            fh.write("secret\n")
        os.symlink(outside, os.path.join(self.project, "AGENTS.md"))
        code, _ = run("skills", "install", "--project", self.project, "--agent", "codex")
        self.assertEqual(code, 2)
        self.assertEqual(read(outside), "secret\n")


class TestPack(Base):
    def test_one_zip_per_skill_with_the_folder_at_the_top(self):
        out = os.path.join(self.root, "zips")
        code, text = run("skills", "pack", "--out", out)
        self.assertEqual(code, 0, text)
        names = sorted(os.listdir(out))
        self.assertEqual(names, sorted(s["name"] + ".zip" for s in agent_skills.catalog()))
        for name in names:
            skill = name[:-4]
            with zipfile.ZipFile(os.path.join(out, name)) as archive:
                entries = archive.namelist()
                self.assertTrue(all(e.startswith(skill + "/") for e in entries), entries)
                body = archive.read(skill + "/SKILL.md").decode("utf-8")
            self.assertEqual(agent_skills.problems(body, skill), [])
            self.assertNotRegex(body.split("---")[1], "[А-Яа-я]")

    def test_zips_are_reproducible_and_languages_do_not_collide(self):
        one = agent_skills.pack(os.path.join(self.root, "a"), only="plan")
        two = agent_skills.pack(os.path.join(self.root, "b"), only="plan")
        with open(one[0], "rb") as a, open(two[0], "rb") as b:
            self.assertEqual(a.read(), b.read())
        ru = agent_skills.pack(os.path.join(self.root, "a"), lang="ru", only="plan")
        self.assertTrue(ru[0].endswith("indexgap-plan.ru.zip"))
        with zipfile.ZipFile(ru[0]) as archive:
            self.assertEqual(archive.namelist(), ["indexgap-plan/", "indexgap-plan/SKILL.md"])

    def test_pack_needs_an_out_dir(self):
        code, _ = run("skills", "pack")
        self.assertEqual(code, 2)


class TestBlockMerge(unittest.TestCase):
    def test_merge_is_idempotent_and_keeps_both_sides(self):
        block = "<!-- B -->\nx\n<!-- E -->"
        once = install.merged_block("head\n", block, "<!-- B -->", "<!-- E -->")
        self.assertEqual(once, "head\n\n" + block + "\n")
        twice = install.merged_block(once + "tail\n", block.replace("x", "y"),
                                     "<!-- B -->", "<!-- E -->")
        self.assertEqual(twice, "head\n\n<!-- B -->\ny\n<!-- E -->\ntail\n")
        self.assertEqual(install.merged_block("", block, "<!-- B -->", "<!-- E -->"),
                         block + "\n")


# ============================================================================
# test_stale_skills.py
#
# Скиллы проекта стареют вместе с пакетом.
#
# `indexgap init` кладёт скиллы в `.claude/skills/` проекта, а `pipx upgrade`
# обновляет только пакет: агент в проекте продолжал читать инструкции версии
# 1.14 — без `diff`, `fetch` и новых кодов. `check` теперь говорит об этом
# и называет команду, которая обновит скиллы, не трогая `indexgap.json`.
# ============================================================================


SITE = "https://example.com"


class StaleSkills(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="indexgap-skills-")
        self.addCleanup(shutil.rmtree, self.root, True)
        os.makedirs(os.path.join(self.root, "site"))
        with open(os.path.join(self.root, "site", "index.html"), "w", encoding="utf-8") as fh:
            fh.write("<!doctype html><html lang='ru'><head><title>Главная страница сайта"
                     "</title></head><body><h1>Главная</h1><p>текст</p></body></html>")
        install.install_skills(self.root)

    def test_fresh_skills_are_not_stale(self):
        self.assertEqual(install.stale_skills(self.root), [])

    def test_an_old_copy_is_named(self):
        path = os.path.join(self.root, ".claude", "skills", "indexgap-review", "SKILL.md")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("---\nname: indexgap-review\n---\nстарая версия\n")
        self.assertEqual(install.stale_skills(self.root), ["indexgap-review"])

    def test_the_english_copy_counts_as_current(self):
        source = install.skills_source()
        shutil.copyfile(os.path.join(source, "indexgap-plan", "SKILL.en.md"),
                        os.path.join(self.root, ".claude", "skills", "indexgap-plan", "SKILL.md"))
        self.assertEqual(install.stale_skills(self.root), [])

    def test_a_project_without_skills_says_nothing(self):
        shutil.rmtree(os.path.join(self.root, ".claude"))
        self.assertEqual(install.stale_skills(self.root), [])

    def test_check_says_how_to_update(self):
        path = os.path.join(self.root, ".claude", "skills", "indexgap-review", "SKILL.md")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("старая версия\n")
        out = io.StringIO()
        cwd = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, cwd)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            cli.main(["check", "site", "--site", SITE, "--out", "r.html"])
        self.assertIn("indexgap-review", out.getvalue())
        self.assertIn("indexgap init", out.getvalue())


if __name__ == "__main__":
    unittest.main()
