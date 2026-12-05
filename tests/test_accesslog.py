# -*- coding: utf-8 -*-
"""
Один разборщик access-логов (2.1): `doctor --logs`, `crawlers` и
`crawlers --import raw` читают файл одинаково — с BOM, сжатый без
расширения .gz и обрезанный .gz.
"""

import gzip
import json
import os
import shutil
import tempfile
import unittest

import language  # noqa: F401  — закрепляет русский язык вывода
import nonetwork  # noqa: F401
from indexgap import accesslog, crawl_import, crawlers
from indexgap.core import SourceError

SITE = "https://example.com"
UA = "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; OAI-SearchBot/1.0"
LINE = ('203.0.113.7 - - [17/Feb/2026:23:52:01 +0000] "GET /a/ HTTP/1.1" 200 512 "-" '
        '"' + UA + '"\n')


class AccessLog(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-accesslog-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def write(self, name, data: bytes):
        path = os.path.join(self.dir, name)
        with open(path, "wb") as fh:
            fh.write(data)
        return path

    def test_one_parser_behind_every_reader(self):
        self.assertIs(crawlers.parse_line, accesslog.parse_line)
        self.assertIs(crawlers.log_time, accesslog.log_time)

    def test_bom_does_not_eat_the_first_line(self):
        record = json.dumps({"url": "/a/", "user_agent": UA, "status": 200,
                             "remote_addr": "203.0.113.7"}) + "\n"
        path = self.write("access.log", b"\xef\xbb\xbf" + (record * 2).encode())
        self.assertEqual(crawlers.read_logs([path], SITE)["bot_hits"], 2)
        self.assertEqual(len(crawl_import.read("raw", [path], site=SITE)["rows"]), 2)

    def test_bom_does_not_stick_to_the_address(self):
        path = self.write("access.log", b"\xef\xbb\xbf" + LINE.encode())
        logs = crawlers.read_logs([path], SITE)
        self.assertEqual([e[4] for e in logs["events"]], ["203.0.113.7"])

    def test_gzip_is_recognised_without_the_extension(self):
        path = self.write("access.log.1", gzip.compress(LINE.encode() * 3))
        self.assertEqual(crawlers.read_logs([path], SITE)["bot_hits"], 3)
        self.assertEqual(len(crawl_import.read("raw", [path], site=SITE)["rows"]), 3)

    def test_truncated_gzip_is_an_error_not_a_traceback_in_import(self):
        whole = gzip.compress(LINE.encode() * 2000)
        path = self.write("access.log.gz", whole[:40])
        with self.assertRaises(SourceError):
            crawl_import.read("raw", [path], site=SITE)
        with self.assertRaises(SourceError):
            crawl_import.read("cloudflare", [path], site=SITE)

    def test_missing_file_messages_keep_their_wording(self):
        with self.assertRaisesRegex(SourceError, "не найден"):
            accesslog.open_log(os.path.join(self.dir, "nope.log"))
        with self.assertRaisesRegex(SourceError, "выгрузки"):
            accesslog.open_log(self.dir, kind="export")


if __name__ == "__main__":
    unittest.main()
