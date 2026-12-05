# -*- coding: utf-8 -*-
"""
Хранилище ключей и единый резолвер (`indexgap/keys.py`).

Обещания, нарушение которых стоит человеку ключа:

  * значение не печатается нигде — ни в списке, ни в `where`, ни в JSON,
    ни в тексте ошибки;
  * файл хранилища создаётся с правами 0600, а читаемый другими — повод
    для предупреждения;
  * хранилище не пишется внутрь рабочей копии git без --force;
  * `.env` проекта читается только по явному согласию;
  * настоящее окружение сильнее файла проекта, файл проекта сильнее хранилища.

HOME и XDG_CONFIG_HOME — временные каталоги; сеть подменена.
"""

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
import nonetwork  # noqa: F401  — запрещает тестам выход в сеть

from indexgap import brave, cite, cli, keys, yandex_webmaster
from indexgap import integrations as integ

SECRET = "sk-Lumenly-store-SECRET-0123456789"
OTHER = "sk-Keystone-project-SECRET-987654321"


class FakeResponse:
    def __init__(self, body, status=200):
        self.body = json.dumps(body).encode()
        self.status = status

    def read(self, *_):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class TTY(io.StringIO):
    def isatty(self):
        return True


class Pipe(io.StringIO):
    def isatty(self):
        return False


def key_names():
    names = set()
    for item in integ.entries(env={}):
        names.update(item["env"])
        names.update(item["extra_env"])
    return names


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.home = os.path.join(self.tmp, "home")
        self.xdg = os.path.join(self.tmp, "xdg")
        os.makedirs(self.home)
        env = {name: "" for name in key_names()}
        env.update({"HOME": self.home, "USERPROFILE": self.home, "XDG_CONFIG_HOME": self.xdg,
                    "APPDATA": ""})
        self.env = mock.patch.dict(os.environ, env)
        self.env.start()
        self.cwd = os.getcwd()
        self.work = os.path.join(self.tmp, "work")
        os.makedirs(self.work)
        os.chdir(self.work)
        keys.reset()
        keys._WARNED.clear()
        self.store = keys.store_path()

    def tearDown(self):
        os.chdir(self.cwd)
        keys.reset()
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cli(self, argv, stdin=None, getpass_answers=None, urlopen=None):
        out = io.StringIO()
        patches = [mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", out),
                   mock.patch.object(sys, "stdin", stdin if stdin is not None else Pipe("")),
                   mock.patch("urllib.request.urlopen",
                              side_effect=urlopen or AssertionError("сеть без --send"))]
        if getpass_answers is not None:
            patches.append(mock.patch("getpass.getpass", side_effect=list(getpass_answers)))
        for p in patches:
            p.start()
        try:
            code = cli.main(argv)
        finally:
            for p in reversed(patches):
                p.stop()
        return code, out.getvalue()


class TestPaths(Base):
    def test_xdg_home_and_windows(self):
        # На Windows XDG не действует: APPDATA пуст, остаётся профиль пользователя.
        expected = (os.path.join(self.home, "AppData", "Roaming", "indexgap", "keys.env")
                    if os.name == "nt" else os.path.join(self.xdg, "indexgap", "keys.env"))
        self.assertEqual(self.store, expected)
        self.assertEqual(keys.store_path({"XDG_CONFIG_HOME": "relative/dir"}, windows=False),
                         os.path.join(self.home, ".config", "indexgap", "keys.env"))
        self.assertEqual(keys.store_path({}, windows=False),
                         os.path.join(self.home, ".config", "indexgap", "keys.env"))
        self.assertEqual(keys.store_path({"APPDATA": r"C:\Users\x\AppData\Roaming"},
                                         windows=True),
                         os.path.join(r"C:\Users\x\AppData\Roaming", "indexgap", "keys.env"))


class TestStore(Base):
    def test_write_is_private_and_keeps_other_lines(self):
        keys.write("OPENAI_API_KEY", SECRET)
        keys.write("BRAVE_API_KEY", "brave value with space")
        keys.write("OPENAI_API_KEY", SECRET + "x")
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(os.stat(self.store).st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(os.stat(os.path.dirname(self.store)).st_mode), 0o700)
        data = keys.read_file(self.store)
        self.assertEqual(data["OPENAI_API_KEY"], SECRET + "x")
        self.assertEqual(data["BRAVE_API_KEY"], "brave value with space")
        with open(self.store, encoding="utf-8") as fh:
            text = fh.read()
        self.assertEqual(text.count("OPENAI_API_KEY="), 1)
        self.assertTrue(text.startswith("# IndexGap key store"))
        self.assertTrue(keys.remove("OPENAI_API_KEY"))
        self.assertFalse(keys.remove("OPENAI_API_KEY"))
        self.assertNotIn("OPENAI_API_KEY", keys.read_file(self.store))

    def test_bad_values_are_refused_without_echo(self):
        for value in ("", "   ", "one\ntwo"):
            with self.assertRaises(keys.KeyStoreError) as ctx:
                keys.write("OPENAI_API_KEY", value)
            self.assertNotIn("two", str(ctx.exception))
        with self.assertRaises(keys.KeyStoreError):
            keys.write("1BAD-NAME", SECRET)

    @unittest.skipIf(os.name == "nt", "права POSIX")
    def test_loose_permissions_warn(self):
        keys.write("OPENAI_API_KEY", SECRET)
        os.chmod(self.store, 0o644)
        err = io.StringIO()
        with mock.patch.object(sys, "stderr", err):
            self.assertEqual(keys.get("OPENAI_API_KEY"), SECRET)
        self.assertIn("chmod 600", err.getvalue())
        self.assertNotIn(SECRET, err.getvalue())

    def test_refuses_a_git_worktree_unless_forced(self):
        repo = os.path.join(self.tmp, "dotfiles")
        os.makedirs(os.path.join(repo, ".git"))
        inside = os.path.join(repo, "indexgap", "keys.env")
        with self.assertRaises(keys.KeyStoreError) as ctx:
            keys.write("OPENAI_API_KEY", SECRET, path=inside)
        self.assertIn("git", str(ctx.exception))
        self.assertNotIn(SECRET, str(ctx.exception))
        self.assertFalse(os.path.exists(inside))
        keys.write("OPENAI_API_KEY", SECRET, force=True, path=inside)
        self.assertTrue(os.path.isfile(inside))

    def test_set_via_cli_refuses_git_worktree(self):
        repo = os.path.join(self.tmp, "cfg")
        os.makedirs(os.path.join(repo, ".git"))
        os.environ["XDG_CONFIG_HOME"] = repo
        os.environ["APPDATA"] = repo          # то же хранилище на Windows
        code, out = self.run_cli(["integrations", "set", "OPENAI_API_KEY"], stdin=Pipe(SECRET))
        self.assertEqual(code, 2)
        self.assertIn("--force", out)
        self.assertNotIn(SECRET, out)
        code, out = self.run_cli(["integrations", "set", "OPENAI_API_KEY", "--force"],
                                 stdin=Pipe(SECRET))
        self.assertEqual(code, 0)


class TestParse(Base):
    def test_dotenv_forms(self):
        data = keys.parse("# c\nexport A_KEY=plain\nB_KEY='single # kept'\n"
                          'C_KEY="dq \\"x\\" \\\\"\nD_KEY=val # comment\nE_KEY=a#b\n'
                          "not a line\n=nothing\n")
        self.assertEqual(data, {"A_KEY": "plain", "B_KEY": "single # kept",
                                "C_KEY": 'dq "x" \\', "D_KEY": "val", "E_KEY": "a#b"})

    def test_roundtrip_of_odd_values(self):
        for value in ('a"b\\c', "with space", "k=v+/x"):
            keys.write("ODD_KEY", value)
            self.assertEqual(keys.read_file(self.store)["ODD_KEY"], value)


class TestPrecedence(Base):
    def project(self, text):
        path = os.path.join(self.work, ".env")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def test_env_beats_project_beats_store(self):
        keys.write("OPENAI_API_KEY", SECRET)
        self.assertEqual(keys.lookup("OPENAI_API_KEY"), (SECRET, "store"))
        keys.use_project_file(self.project(f"OPENAI_API_KEY={OTHER}\n"))
        self.assertEqual(keys.lookup("OPENAI_API_KEY"), (OTHER, "project"))
        os.environ["OPENAI_API_KEY"] = "sk-from-env-000000"
        self.assertEqual(keys.lookup("OPENAI_API_KEY"), ("sk-from-env-000000", "env"))
        self.assertEqual(keys.environ()["OPENAI_API_KEY"], "sk-from-env-000000")

    def test_empty_env_does_not_hide_the_store(self):
        keys.write("OPENAI_API_KEY", SECRET)
        os.environ["OPENAI_API_KEY"] = ""
        self.assertEqual(keys.environ()["OPENAI_API_KEY"], SECRET)
        self.assertEqual(keys.source("OPENAI_API_KEY"), "store")

    def test_explicit_flag_beats_config(self):
        flag = self.project(f"OPENAI_API_KEY={OTHER}\n")
        keys.use_project_file(flag, explicit=True)
        keys.use_project_file(os.path.join(self.work, "other.env"))
        self.assertEqual(keys.project_file(), os.path.abspath(flag))

    def test_project_env_is_not_read_without_opt_in(self):
        self.project(f"OPENAI_API_KEY={OTHER}\n")
        code, out = self.run_cli(["integrations", "where"])
        self.assertEqual(code, 0)
        self.assertIn("не подключён", out)
        self.assertNotIn("OPENAI_API_KEY               файл проекта", out)

    def test_config_env_file_opts_in(self):
        self.project(f"OPENAI_API_KEY={OTHER}\n")
        with open(os.path.join(self.work, "indexgap.json"), "w", encoding="utf-8") as fh:
            json.dump({"env_file": ".env"}, fh)
        code, out = self.run_cli(["integrations", "where", "--json"])
        data = json.loads(out)
        row = next(r for r in data["keys"] if r["name"] == "OPENAI_API_KEY")
        self.assertEqual(row["source"], "project")
        self.assertEqual(row["integration"], "openai")
        self.assertNotIn(OTHER, out)

    def test_env_file_flag(self):
        path = self.project(f"BRAVE_API_KEY={OTHER}\n")
        code, out = self.run_cli(["integrations", "where", "--env-file", path])
        self.assertEqual(code, 0)
        self.assertRegex(out, r"BRAVE_API_KEY\s+файл проекта")
        self.assertNotIn(OTHER, out)
        code, out = self.run_cli(["integrations", "--env-file", "missing.env"])
        self.assertEqual(code, 2)
        self.assertIn("missing.env", out)


class TestConsumers(Base):
    """Все места, что читают ключи, видят хранилище; явный env= — нет."""

    def test_every_reader_uses_the_resolver(self):
        keys.write("OPENAI_API_KEY", SECRET)
        keys.write("BRAVE_API_KEY", SECRET)
        keys.write("YANDEX_WEBMASTER_TOKEN", SECRET)
        self.assertIn("openai", cite.available())
        self.assertEqual(cite._key("openai"), SECRET)
        self.assertEqual(brave.key(), SECRET)
        self.assertEqual(yandex_webmaster.token(), SECRET)
        self.assertEqual(keys.get("YANDEX_WEBMASTER_TOKEN"), SECRET)
        # Явный словарь — весь мир: тесты и вызывающий код не ловят чужой ключ.
        self.assertEqual(cite.available({}), [])
        self.assertEqual(brave.key({}), "")

    def test_env_still_wins_with_no_files(self):
        os.environ["OPENAI_API_KEY"] = "sk-env-only-0000000"
        self.assertEqual(cite._key("openai"), "sk-env-only-0000000")
        self.assertEqual(keys.source("OPENAI_API_KEY"), "env")

    def test_notify_takes_the_indexnow_key_from_the_store(self):
        pages = os.path.join(self.work, "content")
        os.makedirs(pages)
        with open(os.path.join(pages, "a.md"), "w", encoding="utf-8") as fh:
            fh.write("---\ntitle: A\n---\nText about Lumenly.\n")
        code, out = self.run_cli(["indexnow", "push", pages, "--source", "manifest", "--site", "https://lumenly.example"])
        self.assertEqual(code, 2)
        self.assertIn("INDEXNOW_KEY", out)
        keys.write("INDEXNOW_KEY", "lumenly-key-0123")
        code, out = self.run_cli(["indexnow", "push", pages, "--source", "manifest", "--site", "https://lumenly.example"])
        self.assertEqual(code, 0, out)


class TestCommands(Base):
    def test_set_from_stdin_and_list_shows_source_not_value(self):
        code, out = self.run_cli(["integrations", "set", "openai"], stdin=Pipe(SECRET + "\n"))
        self.assertEqual(code, 0, out)
        self.assertIn("OPENAI_API_KEY", out)
        self.assertNotIn(SECRET, out)
        self.assertEqual(keys.read_file(self.store)["OPENAI_API_KEY"], SECRET)
        code, out = self.run_cli(["integrations"])
        self.assertIn("задана: OPENAI_API_KEY (хранилище ключей)", out)
        self.assertNotIn(SECRET, out)
        code, out = self.run_cli(["integrations", "--json"])
        data = json.loads(out)
        item = next(i for i in data["integrations"] if i["name"] == "openai")
        self.assertEqual(item["source"], "store")
        self.assertEqual(data["store"], self.store)
        self.assertNotIn(SECRET, out)
        for piece in (SECRET[:8], SECRET[-8:]):
            self.assertNotIn(piece, out)

    def test_set_rejects_empty_and_multiline(self):
        code, out = self.run_cli(["integrations", "set", "OPENAI_API_KEY"], stdin=Pipe(""))
        self.assertEqual(code, 2)
        code, out = self.run_cli(["integrations", "set", "OPENAI_API_KEY"],
                                 stdin=Pipe("line-one-secret\nline-two-secret"))
        self.assertEqual(code, 2)
        self.assertNotIn("line-two-secret", out)
        self.assertFalse(os.path.exists(self.store))

    def test_set_send_checks_one_key_and_masks(self):
        calls = []

        def opener(request, timeout=None):
            calls.append(request.full_url)
            raise OSError(f"boom {SECRET}")

        code, out = self.run_cli(["integrations", "set", "OPENAI_API_KEY", "--send"],
                                 stdin=Pipe(SECRET), urlopen=opener)
        self.assertEqual(code, 0)
        self.assertEqual(calls, ["https://api.openai.com/v1/models"])
        self.assertNotIn(SECRET, out)
        self.assertIn("***", out)

    def test_unset_and_where(self):
        keys.write("CLOUDFLARE_API_TOKEN", SECRET)
        keys.write("LUMENLY_CUSTOM_TOKEN", SECRET)
        code, out = self.run_cli(["integrations", "where"])
        self.assertRegex(out, r"CLOUDFLARE_API_TOKEN\s+хранилище ключей")
        self.assertRegex(out, r"LUMENLY_CUSTOM_TOKEN\s+хранилище ключей")
        self.assertRegex(out, r"OPENAI_API_KEY\s+не задана")
        self.assertNotIn(SECRET, out)
        code, out = self.run_cli(["integrations", "unset", "cloudflare"])
        self.assertEqual(code, 0)
        self.assertIn("Убрано", out)
        self.assertNotIn("CLOUDFLARE_API_TOKEN", keys.read_file(self.store))
        code, out = self.run_cli(["integrations", "unset", "CLOUDFLARE_API_TOKEN"])
        self.assertIn("не было", out)

    def test_setup_needs_a_terminal(self):
        code, out = self.run_cli(["integrations", "setup"], stdin=Pipe(""))
        self.assertEqual(code, 2)
        self.assertIn("integrations set", out)

    def test_setup_walks_a_group_saves_checks_and_never_prints(self):
        replies = []

        def opener(request, timeout=None):
            replies.append(request.full_url)
            return FakeResponse({"user_id": 1})

        # Проверка введённого ключа — только с --send: сеть по явному флагу.
        code, out = self.run_cli(["integrations", "setup", "--group", "index", "--send"],
                                 stdin=TTY(""), getpass_answers=[SECRET, ""],
                                 urlopen=opener)
        self.assertEqual(code, 0, out)
        self.assertIn("ускорить индексацию", out)
        self.assertIn("бесплатно", out)
        self.assertIn("https://yandex.ru/dev/webmaster/doc/en/", out)
        self.assertEqual(replies, ["https://api.webmaster.yandex.net/v4/user"])
        self.assertIn("OK ключ принят", out)
        self.assertIn("Сохранено ключей: 1", out)
        self.assertNotIn(SECRET, out)
        stored = keys.read_file(self.store)
        self.assertEqual(stored, {"YANDEX_WEBMASTER_TOKEN": SECRET})

    def test_setup_no_check_and_interrupt(self):
        code, out = self.run_cli(["integrations", "setup", "--group", "cdn"],
                                 stdin=TTY(""), getpass_answers=[SECRET])
        self.assertEqual(code, 0, out)
        self.assertEqual(keys.read_file(self.store)["CLOUDFLARE_API_TOKEN"], SECRET)
        code, out = self.run_cli(["integrations", "setup", "--group", "ai"],
                                 stdin=TTY(""), getpass_answers=[KeyboardInterrupt()])
        self.assertEqual(code, 0)
        self.assertIn("Остановлено", out)

    def test_errors_are_masked(self):
        keys.write("OPENAI_API_KEY", SECRET)
        with mock.patch.object(cli, "cmd_profiles",
                               side_effect=cli.SourceError(f"server said {SECRET}")):
            code, out = self.run_cli(["profiles"])
        self.assertEqual(code, 2)
        self.assertIn("server said ***", out)
        self.assertNotIn(SECRET, out)


class TestRegistry(Base):
    def test_every_entry_has_a_group_and_a_cost(self):
        for item in integ.entries(env={}):
            self.assertIn(item["group"], integ.GROUPS, item["name"])
            if item["env"]:
                self.assertIn(item["cost"], integ.COSTS, item["name"])
        groups = {i["group"] for i in integ.entries(env={}) if i["env"]}
        self.assertTrue({"ai", "index", "cdn", "markets"} <= groups)

    def test_indexnow_key_is_checked_locally(self):
        item = next(i for i in integ.entries(env={"INDEXNOW_KEY": "lumenly-key-0123"})
                    if i["name"] == "indexnow-key")
        self.assertEqual(integ.probe(item, {"INDEXNOW_KEY": "lumenly-key-0123"},
                                     opener=AssertionError)["status"], "ok")
        item = next(i for i in integ.entries(env={"INDEXNOW_KEY": "../bad"})
                    if i["name"] == "indexnow-key")
        self.assertEqual(integ.probe(item, {"INDEXNOW_KEY": "../bad"},
                                     opener=AssertionError)["status"], "rejected")


if __name__ == "__main__":
    unittest.main()
