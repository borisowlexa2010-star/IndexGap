# -*- coding: utf-8 -*-
"""
Одно чтение таблиц (2.1): кодировка, BOM и разделитель угадываются в
`indexgap.tabular` одинаково для всех модулей.
"""

import io
import os
import shutil
import tempfile
import unittest
import zipfile

import language  # noqa: F401
import nonetwork  # noqa: F401
from indexgap import crawl_import, domaincheck, gsc, prompts, sources, tabular

SITE = "https://example.com"


class Tabular(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-tabular-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def write(self, name, data: bytes):
        path = os.path.join(self.dir, name)
        with open(path, "wb") as fh:
            fh.write(data)
        return path

    # ── сам помощник ──

    def test_delimiters(self):
        for sep in ",;\t|":
            text = sep.join(["url", "clicks"]) + "\n" + sep.join([SITE + "/a/", "3"]) + "\n"
            self.assertEqual(tabular.rows(text), [["url", "clicks"], [SITE + "/a/", "3"]], sep)

    def test_header_decides_when_the_sniffer_gives_up(self):
        self.assertEqual(tabular.sniff("a;b;c\n").delimiter, ";")
        self.assertEqual(tabular.sniff("plain\n").delimiter, ",")

    def test_decode_handles_boms_and_cp1251(self):
        for raw in ("url;клики\n".encode("utf-16"), "url;клики\n".encode("utf-8-sig"),
                    "url;клики\n".encode("cp1251")):
            self.assertEqual(tabular.decode(raw), "url;клики\n")

    # ── модули, которые раньше угадывали сами ──

    def zip_with(self, name, text, encoding):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr(name, text.encode(encoding))
        return self.write("export.zip", buffer.getvalue())

    def test_utf16_table_inside_a_zip(self):
        table = "Страница\tКлики\n" + "".join(f"{SITE}/p{i}/\t{i}\n" for i in range(5))
        path = self.zip_with("Страницы.csv", table, "utf-16")
        rows, kind = sources.read_table(path)
        self.assertEqual(kind, "zip")
        self.assertEqual(rows[1], [SITE + "/p0/", "0"])
        name, rows = gsc.read_tables(path)[0]
        self.assertEqual(rows[0], ["Страница", "Клики"])

    def test_semicolon_common_csv_in_crawler_import(self):
        path = self.write("visits.csv", "date;bot;url;status\n2026-11-01;GPTBot;/a/;200\n"
                          .encode("utf-8-sig"))
        rows = crawl_import.read("raw", [path], site=SITE)["rows"]
        self.assertEqual([(r["bot"], r["url"]) for r in rows], [("GPTBot", "/a/")])

    def test_utf16_common_csv_in_crawler_import(self):
        path = self.write("visits.csv", "date,bot,url,status\n2026-11-01,GPTBot,/a/,200\n"
                          .encode("utf-16"))
        self.assertEqual(len(crawl_import.read("raw", [path], site=SITE)["rows"]), 1)

    def test_prompts_and_links_share_the_delimiter_rules(self):
        path = self.write("prompts.csv", "id|prompt\nq1|Где снять квартиру, если?\n"
                          .encode("utf-8"))
        rows = prompts.read_prompts(path)["rows"]
        self.assertEqual(rows[0]["prompt"], "Где снять квартиру, если?")
        path = self.write("links.csv", "domain;anchor;first_seen\nref.example;ссылка;2026-01\n"
                          .encode("cp1251"))
        self.assertEqual(domaincheck.read_links(path)[0]["domain"], "ref.example")


if __name__ == "__main__":
    unittest.main()
