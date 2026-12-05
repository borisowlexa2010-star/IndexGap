# -*- coding: utf-8 -*-
"""
3.1, `indexgap.api.fetch`: живой сайт → каталог для check без командной строки.

Сайт поднимается на 127.0.0.1 (сервер из test_cli_fetch). Функция
возвращает манифест — тот же, что ложится в fetch.json, — строки прогресса
уходят в `output`, ошибка входа — `IndexgapError`.
"""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import language  # noqa: F401,E402  — закрепляет русский язык вывода
import nonetwork  # noqa: F401,E402  — запрещает выход в сеть дальше 127.0.0.1
import test_cli_fetch as served  # noqa: E402
from helpers import api_data, quiet, read_json, run_split, write  # noqa: E402

from indexgap import api  # noqa: E402


class FetchApi(unittest.TestCase):
    def setUp(self):
        self.server = served.Server()
        self.addCleanup(self.server.close)
        self.tmp = tempfile.mkdtemp(prefix="indexgap-api-fetch-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_returns_the_manifest_it_wrote(self):
        out = os.path.join(self.tmp, "live")
        got = quiet(self, api.fetch, self.server.base, out, delay=0)
        self.assertEqual(got["exit_code"], 0)
        self.assertEqual(api_data(got), read_json(os.path.join(out, "fetch.json")))
        self.assertTrue(any(r["file"] for r in got["pages"]))
        code, printed, _ = run_split("fetch", self.server.base, "--out-dir",
                                     os.path.join(self.tmp, "cli"), "--delay", "0")
        self.assertEqual(code, got["exit_code"])
        # Строки хода работы — начало того, что печатает командная строка;
        # сводку после них печатает только она.
        self.assertTrue(printed.startswith(got["output"]), printed[:300])
        self.assertIn("Записано:", printed)
        self.assertNotIn("Записано:", got["output"])

    def test_limit_and_legacy_flags(self):
        got = api.fetch(self.server.base, os.path.join(self.tmp, "a"), limit=2, delay=0)
        old = api.fetch(self.server.base, os.path.join(self.tmp, "b"),
                        args=["--limit", "2", "--delay", "0"])
        self.assertEqual(len(got["pages"]), len(old["pages"]))
        self.assertLessEqual(sum(1 for r in got["pages"] if r["file"]), 2)

    def test_input_errors_raise(self):
        with self.assertRaises(api.IndexgapError) as caught:
            quiet(self, api.fetch, "not-a-url", os.path.join(self.tmp, "x"))
        self.assertEqual(caught.exception.code, 2)
        busy = os.path.join(self.tmp, "busy")
        write(os.path.join(busy, "x.html"), "x")
        with self.assertRaises(api.IndexgapError):
            quiet(self, api.fetch, self.server.base, busy)

    def test_listed_as_library_callable(self):
        listed = {c["name"]: c for c in api.commands()}
        self.assertEqual(listed["fetch"]["function"], "fetch")


if __name__ == "__main__":
    unittest.main()
