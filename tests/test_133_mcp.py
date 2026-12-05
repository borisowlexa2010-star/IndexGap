# -*- coding: utf-8 -*-
"""
`indexgap mcp`: сервер запускается отдельным процессом, как его запустит
Claude Desktop или Cursor, и разговаривает по stdio.

Главное свойство — в stdout нет ничего, кроме JSON-RPC: каждая строка
разбирается как сообщение, хотя `check` по дороге печатает журнал. Второе —
сеть только с `send: true`: инструмент, которого об этом не попросили,
отвечает ошибкой с объяснением и никуда не ходит.
"""

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import language  # noqa: F401  — закрепляет русский язык вывода
from indexgap import cli, mcp_server

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = os.path.join(ROOT, "examples", "demo-site")
FIX = os.path.join(ROOT, "tests", "fixture", "131")
SITE = "https://demo.example"


class Session:
    """Сервер в отдельном процессе; по запросу на строку."""

    def __init__(self):
        env = dict(os.environ, PYTHONPATH=ROOT + os.pathsep + os.environ.get("PYTHONPATH", ""),
                   INDEXGAP_LANG="en", PYTHONIOENCODING="utf-8",
                   # Сервер читает и пишет только в разрешённых каталогах:
                   # репозиторий с примерами и временные каталоги тестов.
                   INDEXGAP_MCP_ROOTS=ROOT + os.pathsep + tempfile.gettempdir())
        # Сеть в дочернем процессе запрещена так же, как в тестах: модуль
        # nonetwork подгружается через sitecustomize из каталога tests.
        self.proc = subprocess.Popen(
            [sys.executable, "-c",
             "import sys; sys.path.insert(0, %r); import nonetwork; "
             "from indexgap.cli import main; sys.exit(main(['mcp']))"
             % os.path.join(ROOT, "tests")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        self.next_id = 0
        self.lines = []

    def send(self, payload):
        self.proc.stdin.write((json.dumps(payload) + "\n").encode("utf-8"))
        self.proc.stdin.flush()

    def raw(self, text):
        self.proc.stdin.write(text.encode("utf-8") + b"\n")
        self.proc.stdin.flush()
        return self.read()

    def read(self):
        line = self.proc.stdout.readline().decode("utf-8")
        self.lines.append(line)
        return json.loads(line)

    def request(self, method, params=None):
        self.next_id += 1
        message = {"jsonrpc": "2.0", "id": self.next_id, "method": method}
        if params is not None:
            message["params"] = params
        self.send(message)
        reply = self.read()
        assert reply["id"] == self.next_id, reply
        return reply

    def call(self, name, **arguments):
        return self.request("tools/call", {"name": name, "arguments": arguments})["result"]

    def close(self):
        self.proc.stdin.close()
        code = self.proc.wait(timeout=60)
        rest = self.proc.stdout.read().decode("utf-8")
        errors = self.proc.stderr.read().decode("utf-8", "replace")
        self.proc.stdout.close()
        self.proc.stderr.close()
        return code, rest, errors


class TestStdioServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = Session()
        cls.tmp = tempfile.mkdtemp(prefix="indexgap-133-mcp-")
        cls.init = cls.s.request("initialize", {
            "protocolVersion": "2025-11-25", "capabilities": {},
            "clientInfo": {"name": "test", "version": "0"}})
        cls.s.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    @classmethod
    def tearDownClass(cls):
        code, rest, errors = cls.s.close()
        shutil.rmtree(cls.tmp, True)
        # Конец ввода — штатный выход, и после него в stdout ничего не осталось.
        assert code == 0, errors
        assert rest == "", rest
        for line in cls.s.lines:
            message = json.loads(line)
            assert message["jsonrpc"] == "2.0", line

    def test_initialize_negotiates_the_version(self):
        result = self.init["result"]
        self.assertEqual(result["protocolVersion"], "2025-11-25")
        self.assertEqual(result["serverInfo"]["name"], "indexgap")
        self.assertIn("tools", result["capabilities"])

    def test_tools_list(self):
        tools = self.s.request("tools/list")["result"]["tools"]
        names = [t["name"] for t in tools]
        for name in ("check", "doctor", "cite_import", "markets", "integrations",
                     "analytics", "listings", "sitemap"):
            self.assertIn(name, names)
        for tool in tools:
            self.assertRegex(tool["name"], r"^[A-Za-z0-9_.-]{1,64}$")
            self.assertEqual(tool["inputSchema"]["type"], "object")
            self.assertTrue(tool["description"])
            self.assertNotRegex(tool["description"], "[А-Яа-я]")

    def test_check_on_the_demo_site(self):
        out = os.path.join(self.tmp, "check")
        result = self.s.call("check", root=DEMO, site=SITE, out_dir=out,
                             dataset=os.path.join(DEMO, "cities.csv"),
                             sitemap=[os.path.join(DEMO, "sitemap.xml")])
        self.assertFalse(result["isError"], result["content"][0]["text"][:500])
        data = result["structuredContent"]
        self.assertEqual(data["exit_code"], 0)
        codes = {issue["code"] for issue in data["data"]["issues"]}
        self.assertIn("unsupported-number", codes)
        self.assertIn("indexgap-check.json", data["files"])
        self.assertTrue(os.path.isfile(os.path.join(out, "indexgap-check.html")))
        self.assertEqual(json.loads(result["content"][0]["text"])["tool"], "check")

    def test_doctor_on_the_demo_site(self):
        result = self.s.call("doctor", root=DEMO, site=SITE,
                             sitemap=[os.path.join(DEMO, "sitemap.xml")],
                             out_dir=os.path.join(self.tmp, "doctor"))
        self.assertFalse(result["isError"])
        self.assertIn("funnel", result["structuredContent"]["data"])

    def test_network_arguments_need_send(self):
        for name, args in (("doctor", {"root": DEMO, "site": SITE, "live": True}),
                           ("check", {"root": DEMO, "site": SITE,
                                      "sitemap": ["https://demo.example/sitemap.xml"]}),
                           ("listings", {"brand": os.path.join(FIX, "brand.json"),
                                         "fetch": True})):
            with self.subTest(tool=name):
                result = self.s.call(name, **args)
                self.assertTrue(result["isError"])
                self.assertIn("send: true", result["structuredContent"]["error"])

    def test_cite_import_scores_collected_answers(self):
        result = self.s.call("cite_import", out_dir=os.path.join(self.tmp, "cite"),
                             prompts=os.path.join(FIX, "prompts.csv"),
                             brand=os.path.join(FIX, "brand.json"),
                             **{"import": [os.path.join(FIX, "answers")]})
        self.assertFalse(result["isError"], result["content"][0]["text"][:500])
        self.assertIn("indexgap-cite.json", result["structuredContent"]["files"])
        self.assertIsInstance(result["structuredContent"]["data"], dict)

    def test_markets_returns_json(self):
        data = self.s.call("markets", countries="RU,KZ")["structuredContent"]["data"]
        self.assertEqual([m["code"] for m in data["markets"]], ["RU", "KZ"])

    def test_analytics_and_listings(self):
        data = self.s.call("analytics", ga4=True)["structuredContent"]["data"]
        self.assertIn("ga4_regex", data)
        rows = self.s.call("listings", brand=os.path.join(FIX, "brand.json"))
        self.assertIsInstance(rows["structuredContent"]["data"], list)

    def test_sitemap_writes_only_into_out_dir(self):
        out = os.path.join(self.tmp, "sitemap")
        before = sorted(os.listdir(DEMO))
        result = self.s.call("sitemap", root=DEMO, site=SITE, out_dir=out)
        self.assertFalse(result["isError"], result["content"][0]["text"][:500])
        self.assertIn("sitemap.xml", os.listdir(out))
        self.assertIn(".indexgap-manifest.json", os.listdir(out))
        self.assertEqual(sorted(os.listdir(DEMO)), before)

    def test_a_missing_directory_is_a_tool_error_not_a_crash(self):
        result = self.s.call("check", root=os.path.join(self.tmp, "nope"), site=SITE)
        self.assertTrue(result["isError"])
        self.assertEqual(result["structuredContent"]["exit_code"], 2)

    def test_bad_arguments_are_tool_errors(self):
        self.assertTrue(self.s.call("check", bogus=1)["isError"])
        self.assertTrue(self.s.call("diff", old=DEMO)["isError"])
        self.assertTrue(self.s.call("check", no_aeo="yes")["isError"])

    def test_skills_tool(self):
        data = self.s.call("skills")["structuredContent"]["data"]
        self.assertIn("indexgap-review", [s["name"] for s in data["skills"]])

    def test_protocol_errors(self):
        self.assertEqual(self.s.request("tools/call", {"name": "nope"})["error"]["code"], -32602)
        self.assertEqual(self.s.request("resources/list")["error"]["code"], -32601)
        self.assertEqual(self.s.request("ping")["result"], {})
        self.assertEqual(self.s.raw("{not json")["error"]["code"], -32700)

    def test_stateless_revision(self):
        meta = {"_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}}
        found = self.s.request("server/discover", meta)["result"]
        self.assertIn("2026-07-28", found["supportedVersions"])
        self.assertIn("2025-11-25", found["supportedVersions"])
        listed = self.s.request("tools/list", meta)["result"]
        self.assertEqual(listed["resultType"], "complete")
        self.assertIn("io.modelcontextprotocol/serverInfo", listed["_meta"])
        bad = self.s.request("tools/list", {"_meta": {
            "io.modelcontextprotocol/protocolVersion": "1999-01-01"}})
        self.assertEqual(bad["error"]["code"], -32022)


class TestBroadRootWarning(unittest.TestCase):
    """Сервер, запущенный из ~ или из `/` без INDEXGAP_MCP_ROOTS, предупреждает — в stderr."""

    def warn(self, cwd, roots=None):
        env = {k: v for k, v in os.environ.items() if k != mcp_server.ROOTS_ENV}
        if roots is not None:
            env[mcp_server.ROOTS_ENV] = roots
        out = io.StringIO()
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(mcp_server, "_warned_broad_root", False), \
                mock.patch.object(mcp_server.os, "getcwd", return_value=cwd):
            first = mcp_server.warn_broad_root(out)
            second = mcp_server.warn_broad_root(out)
        return first, second, out.getvalue()

    def test_home_directory_warns_once(self):
        home = tempfile.mkdtemp(prefix="indexgap-home-")
        self.addCleanup(shutil.rmtree, home, True)
        with mock.patch.dict(os.environ, {"HOME": home, "USERPROFILE": home}):
            first, second, text = self.warn(home)
        self.assertEqual((first, second), (True, False))
        self.assertEqual(text.count(mcp_server.ROOTS_ENV), 1)
        self.assertIn(home, text)

    def test_filesystem_root_warns(self):
        root = os.path.abspath(os.sep)
        first, _, text = self.warn(root)
        self.assertTrue(first)
        self.assertIn(mcp_server.ROOTS_ENV, text)

    def test_project_folder_or_explicit_roots_stay_quiet(self):
        self.assertEqual(self.warn(ROOT), (False, False, ""))
        self.assertEqual(self.warn(os.path.abspath(os.sep), roots=ROOT), (False, False, ""))

    def test_the_warning_never_reaches_the_protocol_stream(self):
        """Конец к концу: сервер из корня файловой системы — stdout пуст, предупреждение в stderr."""
        # Корень, а не домашний каталог: nonetwork в дочернем процессе подменяет
        # HOME на временный, и «домом» оказался бы другой каталог.
        env = {k: v for k, v in os.environ.items() if k != mcp_server.ROOTS_ENV}
        env.update(INDEXGAP_LANG="en", PYTHONIOENCODING="utf-8",
                   PYTHONPATH=ROOT + os.pathsep + os.environ.get("PYTHONPATH", ""))
        code = ("import sys; sys.path.insert(0, %r); import nonetwork; "
                "from indexgap.cli import main; sys.exit(main(['mcp']))"
                % os.path.join(ROOT, "tests"))
        done = subprocess.run([sys.executable, "-c", code], input=b"",
                              cwd=os.path.abspath(os.sep), env=env,
                              capture_output=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout, b"")
        errors = done.stderr.decode("utf-8", "replace")
        self.assertEqual(errors.count(mcp_server.ROOTS_ENV), 1, errors)
        self.assertIn("filesystem root", errors)


class TestRegistry(unittest.TestCase):
    """Новая запись в TOOLS обязана ссылаться на настоящую команду и её флаги."""

    def test_every_tool_maps_to_real_cli_flags(self):
        parser = cli.build_parser()
        commands = parser._subparsers_map
        for spec in mcp_server.TOOLS:
            if spec["command"] is None:
                continue
            with self.subTest(tool=spec["name"]):
                sub = commands[spec["command"][0]]
                flags = {o for a in sub._actions for o in a.option_strings}
                wanted = [p["flag"] for p in spec["params"] if p["flag"].startswith("--")]
                wanted += [f for f in spec["command"][1:] if f.startswith("--")]
                if isinstance(spec["out"], tuple):
                    wanted.append(spec["out"][0])
                if spec["out"] == "dir":
                    wanted += ["--out-dir", "--manifest"]
                self.assertEqual([f for f in wanted if f not in flags], [])

    def test_stray_writes_to_stdout_end_up_on_stderr(self):
        code = ("import os, sys; sys.path.insert(0, %r); from indexgap import mcp_server; "
                "w = mcp_server._protocol_stream(); print('noise'); sys.stdout.flush(); "
                "os.write(1, b'raw noise\\n'); w.write(b'{}\\n'); w.flush()" % ROOT)
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, timeout=60)
        self.assertEqual(done.stdout, b"{}\n")
        self.assertIn(b"noise", done.stderr)
        self.assertIn(b"raw noise", done.stderr)

    def test_argv_puts_paths_after_a_double_dash(self):
        spec = next(t for t in mcp_server.TOOLS if t["name"] == "check")
        argv = mcp_server.build_argv(spec, {"root": "-weird", "site": SITE, "no_aeo": True},
                                     "/tmp/x")
        self.assertEqual(argv[-2:], ["--", "-weird"])
        self.assertIn("--no-aeo", argv)

    def test_in_process_handle_ignores_notifications(self):
        server = mcp_server.Server()
        self.assertIsNone(server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}))
        reply = server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                               "params": {"protocolVersion": "1900-01-01"}})
        self.assertEqual(reply["result"]["protocolVersion"], mcp_server.HANDSHAKE_VERSIONS[0])

    def test_network_tools_say_so_in_their_description(self):
        from indexgap import i18n
        i18n.set_lang("en")
        try:
            for tool in mcp_server.tool_definitions():
                if tool["annotations"]["openWorldHint"]:
                    with self.subTest(tool=tool["name"]):
                        self.assertTrue(re.search(r"send|network", tool["description"]))
        finally:
            i18n.set_lang("ru")


if __name__ == "__main__":
    unittest.main()
