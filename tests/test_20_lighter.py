# -*- coding: utf-8 -*-
"""
2.0, «легче и проще»: быстрый старт командной строки и общие помощники.

Импорт `indexgap.cli` больше не тянет полсотни модулей, офлайновые пути не
грузят urllib.request, тяжёлые регулярные выражения компилируются при первом
использовании, заголовок отчёта переводится в момент сборки, а не импорта.
Поведение не меняется — это и проверяется.
"""

import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода
import nonetwork  # noqa: F401

from indexgap import cli, core, i18n, report

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def loaded_after(code: str) -> set:
    """Модули, которые появились в чистом интерпретаторе после `code`."""
    probe = ("import sys\nbefore = set(sys.modules)\n" + code +
             "\nprint('\\n'.join(sorted(set(sys.modules) - before)))")
    env = dict(os.environ, PYTHONPATH=ROOT, INDEXGAP_LANG="ru")
    out = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True,
                         env=env, cwd=ROOT, check=True).stdout
    return set(out.split())


class StartupTest(unittest.TestCase):
    def test_import_cli_is_light(self):
        got = loaded_after("import indexgap.cli")
        for heavy in ("urllib.request", "http.client", "indexgap.aeo", "indexgap.checks",
                      "indexgap.content", "indexgap.doctor", "indexgap.report"):
            self.assertNotIn(heavy, got)

    def test_root_help_does_not_load_network_or_checks(self):
        got = loaded_after(
            "import contextlib, io, indexgap.cli as c\n"
            "with contextlib.redirect_stdout(io.StringIO()):\n"
            "    try:\n        c.main(['--help'])\n    except SystemExit:\n        pass")
        for heavy in ("urllib.request", "indexgap.aeo", "indexgap.checks", "indexgap.content"):
            self.assertNotIn(heavy, got)

    def test_offline_check_modules_do_not_load_urllib_request(self):
        got = loaded_after("import indexgap.checks, indexgap.hreflang, indexgap.publish")
        self.assertNotIn("urllib.request", got)

    def test_lazy_module_resolves_to_real_module(self):
        from indexgap import aeo
        self.assertIs(cli.aeo.read_robots, aeo.read_robots)
        cli.diffs.compare  # noqa: B018  — первое обращение подменяет заместителя
        from indexgap import diff
        self.assertIs(cli.diffs, diff)

    def test_lazy_module_sees_patches_of_real_module(self):
        from indexgap import keys
        with mock.patch.object(keys, "mask", lambda text, *a: "MASKED"):
            self.assertEqual(cli.keystore.mask("secret"), "MASKED")

    def test_build_parser_still_has_every_command(self):
        parser = cli.build_parser()
        for name in ("init", "check", "doctor", "cite", "engines", "markets", "maps",
                     "integrations", "fetch", "status"):
            self.assertIn(name, parser._subparsers_map)


class ReportTitleTest(unittest.TestCase):
    def test_default_title_follows_language_at_build_time(self):
        analysis = {"pages": [], "issues": [], "graph": {}, "duplicates": []}
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "r.html")
            try:
                i18n.set_lang("en")
                report.build(analysis, out_path=out)
                with open(out, encoding="utf-8") as fh:
                    english = fh.read()
            finally:
                i18n.set_lang("ru")
            report.build(analysis, out_path=out)
            with open(out, encoding="utf-8") as fh:
                russian = fh.read()
        self.assertIn("<h1>Pipeline report</h1>", english)
        self.assertIn("<h1>Отчёт конвейера</h1>", russian)

    def test_explicit_title_wins(self):
        analysis = {"pages": [], "issues": [], "graph": {}, "duplicates": []}
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "r.html")
            report.build(analysis, out_path=out, title="Lumenly")
            with open(out, encoding="utf-8") as fh:
                self.assertIn("<h1>Lumenly</h1>", fh.read())


class LazyPatternTest(unittest.TestCase):
    def test_behaves_like_compiled_pattern(self):
        lazy = core.lazy_re(r"(\d+)-(\w+)", re.I)
        real = re.compile(r"(\d+)-(\w+)", re.I)
        text = "10-Alpha, 20-beta"
        self.assertEqual(lazy.findall(text), real.findall(text))
        self.assertEqual(lazy.sub("x", text), real.sub("x", text))
        self.assertEqual(lazy.search(text).group(2), "Alpha")
        self.assertEqual(lazy.pattern, real.pattern)
        self.assertEqual(lazy.flags, real.flags)
        self.assertIs(lazy.compiled, core._compile(r"(\d+)-(\w+)", re.I))

    def test_not_compiled_before_first_use(self):
        pattern = r"lumenly-never-used-\d{7}"
        core.lazy_re(pattern)
        cached = core._compile.cache_info().currsize
        core.lazy_re(pattern)
        self.assertEqual(core._compile.cache_info().currsize, cached)

    def test_tokenize_and_dense_scripts_unchanged(self):
        from indexgap import settings
        self.assertEqual(core.tokenize("Привет, мир! 東京 กรุงเทพ"),
                         ["привет", "мир", "東", "京", "กรุงเทพ"])
        self.assertTrue(settings.DENSE_SCRIPT.search("東京"))
        self.assertFalse(settings.DENSE_SCRIPT.search("Keystone"))

    def test_doctor_verdicts_unchanged(self):
        from indexgap import doctor
        self.assertTrue(doctor._INDEXED.search("Submitted and indexed"))
        self.assertTrue(doctor._NOT_INDEXED.search("Crawled - currently not indexed"))
        self.assertTrue(doctor._SURELY_INDEXED.search("Indexed"))


class _Response(io.BytesIO):
    def __init__(self, body: bytes, status: int = 200):
        super().__init__(body)
        self.status = status


class HttpHelpersTest(unittest.TestCase):
    def test_no_redirect_handler_refuses_redirects(self):
        import urllib.request
        opener = core.no_redirect_opener()
        handlers = [h for h in opener.handlers
                    if isinstance(h, urllib.request.HTTPRedirectHandler)]
        self.assertEqual(len(handlers), 1)
        self.assertIsNone(handlers[0].redirect_request(None, None, 301, "", {}, "/x"))

    def test_json_request_reads_body_and_error_body(self):
        seen = {}

        def opener(req, timeout):
            seen.update(method=req.get_method(), ua=req.get_header("User-agent"),
                        auth=req.get_header("Authorization"), data=req.data)
            return _Response(b'{"ok": 1}')

        status, payload = core.json_request("POST", "https://api.lumenly.example/v1", opener,
                                            headers={"Authorization": "OAuth t"},
                                            body={"a": 1})
        self.assertEqual((status, payload), (200, {"ok": 1}))
        self.assertEqual(seen["method"], "POST")
        self.assertEqual(seen["auth"], "OAuth t")
        self.assertTrue(seen["ua"].startswith("indexgap/"))
        self.assertEqual(json.loads(seen["data"]), {"a": 1})

        def refuse(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {},
                                         io.BytesIO(b'{"error_code": "NO"}'))

        self.assertEqual(core.json_request("GET", "https://api.lumenly.example", refuse),
                         (403, {"error_code": "NO"}))
        self.assertEqual(core.json_request("GET", "https://api.lumenly.example",
                                           lambda r, t: _Response(b"<html>")), (200, None))

    def test_webmaster_wrappers_keep_their_shapes(self):
        from indexgap import bing_webmaster, publish, yandex_webmaster
        with mock.patch.object(publish, "_open", lambda req, timeout=30: _Response(b"[1]")):
            self.assertEqual(yandex_webmaster._http("GET", "https://y.example", "t"), (200, {}))
            self.assertEqual(bing_webmaster._http("GET", "https://b.example"), (200, [1]))


class RefdataTest(unittest.TestCase):
    def test_package_data_is_read_once(self):
        from indexgap import refdata
        self.assertIs(refdata.load("brave.json"), refdata.load("brave.json"))

    def test_old_loaders_return_the_same_reference(self):
        from indexgap import (ai_browsers, aeo_hosts, analytics, brave, domaincheck, entity,
                              listings, refdata)
        self.assertIs(analytics.load_data("entity.json"), refdata.load("entity.json"))
        self.assertIs(analytics.referrers(), refdata.load("ai_referrers.json"))
        self.assertIs(brave.info(), refdata.load("brave.json"))
        self.assertIs(ai_browsers.data(), refdata.load("ai_browsers.json"))
        self.assertIs(aeo_hosts.load(), refdata.load("host_types.json"))
        self.assertIsInstance(entity.load()["profiles"], list)
        self.assertIsInstance(listings.load()["listings"], list)
        self.assertIsInstance(domaincheck.load()["spam_terms"], dict)

    def test_required_field_missing_is_a_clear_error(self):
        from indexgap import refdata
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "entity.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"profiles": "none", "cdx": ""}, fh)
            with self.assertRaises(core.SourceError) as caught:
                refdata.load(path, require={"profiles": list})
            self.assertIn("entity.json", str(caught.exception))
            self.assertIn("no profiles", str(caught.exception))
            with self.assertRaises(core.SourceError):
                refdata.load(path, require={"cdx": str})

    def test_a_file_by_path_is_read_each_time(self):
        from indexgap import refdata
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "x.json")
            for value in (1, 2):
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump({"v": value}, fh)
                self.assertEqual(refdata.load(path)["v"], value)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("[1]")
            with self.assertRaises(core.SourceError):
                refdata.load(path)

    def test_registries_stay_empty_on_error(self):
        from indexgap import connectors, integrations
        missing = os.path.join(tempfile.gettempdir(), "lw-no-such-registry.json")
        self.assertEqual(integrations.load_registry(missing), {"cite": {}, "integrations": []})
        self.assertEqual(connectors.load_registry(missing)["connectors"], [])
        self.assertTrue(integrations.load_registry()["integrations"])


class HostTest(unittest.TestCase):
    def test_bare_host_edge_cases(self):
        cases = {
            "https://WWW.Lumenly.Example:8443/a?b#c": "lumenly.example",
            "user@lumenly.example": "lumenly.example",
            "lumenly.example.": "lumenly.example",
            "LUMENLY.EXAMPLE": "lumenly.example",
            "  www.lumenly.example  ": "lumenly.example",
            "//cdn.lumenly.example/x": "cdn.lumenly.example",
            "wise.example": "wise.example",
            "www.example": "example",
            "": "",
            None: "",
        }
        for given, expected in cases.items():
            self.assertEqual(core.bare_host(given), expected, given)

    def test_strip_www_does_not_eat_letters(self):
        self.assertEqual(core.strip_www("wise.example"), "wise.example")
        self.assertEqual(core.strip_www("www.wise.example"), "wise.example")
        self.assertEqual(core.strip_www("www2.example"), "www2.example")

    def test_old_names_are_the_shared_helper(self):
        from indexgap import analytics, cite, crawlers, maps, prompts, signals, stacks
        for fn in (analytics._bare, crawlers._bare_host, maps._bare, prompts.host):
            self.assertIs(fn, core.bare_host)
        self.assertEqual(cite._bare("User@WWW.Keystone.Example:443"), "keystone.example")
        self.assertIs(signals._is_html, core.is_html_file)
        self.assertIs(stacks._is_html, core.is_html_file)

    def test_is_html_file(self):
        class Page:
            path = "/site/Index.HTM"
        self.assertTrue(core.is_html_file(Page()))
        Page.path = "post.md"
        self.assertFalse(core.is_html_file(Page()))
        self.assertFalse(core.is_html_file(object()))


class FileHelpersTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp)

    def write(self, name, data, encoding="utf-8"):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding=encoding) as fh:
            fh.write(data)
        return path

    def test_read_json_object(self):
        self.assertEqual(core.read_json_object(self.write("a.json", '{"a": 1}', "utf-8-sig")),
                         {"a": 1})
        for name, text in (("list.json", "[1]"), ("bad.json", "{"), ("deep.json", "[" * 100000)):
            path = self.write(name, text)
            self.assertIsNone(core.read_json_object(path))
        self.assertIsNone(core.read_json_object(os.path.join(self.tmp, "missing.json")))
        with self.assertRaises(core.SourceError):
            core.read_json_object(self.write("l.json", "[]"), strict=True)
        with self.assertRaises(core.SourceError):
            core.read_json_object(os.path.join(self.tmp, "missing.json"), strict=True)

    def test_scored_reads_file_once_and_keeps_answers(self):
        from indexgap.aeo_score import SCHEMA
        good = self.write("s.json", json.dumps({"schema": SCHEMA, "x": 1}))
        other = self.write("m.json", json.dumps({"schema": "measure"}))
        self.assertEqual(cli._scored(good), 1)
        self.assertEqual(cli._scored(other), 0)
        self.assertEqual(cli._load_scored(good)["x"], 1)
        with self.assertRaises(core.SourceError):
            cli._load_scored(other)

    def test_write_dicts(self):
        path = os.path.join(self.tmp, "deep", "out.csv")
        core.write_dicts(path, ["a", "b"], [{"a": 1, "extra": 9}, {"b": "ж"}], make_dirs=True)
        with open(path, encoding="utf-8", newline="") as fh:
            self.assertEqual(fh.read(), "a,b\r\n1,\r\n,ж\r\n")

    def test_bing_mask_is_keys_mask(self):
        from urllib.parse import quote
        from indexgap import bing_webmaster
        key = "ab c/+d=e"
        text = f"x {key} {quote(key, safe='')} {quote(key, safe='').replace('%20', '+')} y"
        self.assertEqual(bing_webmaster.mask(text, key), "x *** *** *** y")
        self.assertEqual(bing_webmaster.mask("abc", ""), "abc")


if __name__ == "__main__":
    unittest.main()
