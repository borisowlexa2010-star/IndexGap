# -*- coding: utf-8 -*-
"""
Чужие и грязные входные данные: кодировки, архивы, шаблоны путей, инварианты.

Собрано из:
- test_129_g22.py — 1.29 (g22): отчёт HTML и JSON сходятся с консолью; чтение файлов в чужих
- test_129_g25.py — 1.29 (g25): чужие входные данные и инварианты.
- test_fuzz_inputs.py — Грязный ввод из жизни: третий проход, на этот раз «на что сломается».
"""

import contextlib
import io
import json
import os
import shutil
import stat
import sys
import tempfile
import time
import unicodedata
import unittest
from unittest import mock
import zipfile

import language  # noqa: F401  — закрепляет русский язык вывода

from indexgap import (
    checks, cli, content, core, report, sources, aeo, doctor, generate, history, publish,
)
from indexgap.core import SourceError


# ============================================================================
# test_129_g22.py
#
# 1.29 (g22): отчёт HTML и JSON сходятся с консолью; чтение файлов в чужих
# кодировках.
#
# Отчёт молчал о находках, принятых через ignore, doctor отсылал к JSON без
# находок, «Начни с этого» считал находки вместо страниц, diff не показывал
# новые «внимание», таблица разделов обрезалась без слова. Имя каталога с
# байтом не в UTF-8 роняло прогон; карточка `/product/401/` пропадала как
# страница ошибки. Кракозябры cp1251 и заглавные умлауты в cp1252 не ловились,
# title не проверялся; UTF-8 с подвалом в cp1251 читался целиком как cp1251;
# противоречие объявленной кодировки и байтов не называлось; UTF-16 с лишним
# байтом выпадал как «кусок шаблона»; Metadata.csv в UTF-16 терял «не в индексе».
# ============================================================================


SITE = "https://shop.example"
WORDS = ("alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima "
         "mike november oscar papa quebec romeo sierra tango uniform victor whiskey "
         "xray yankee zulu ") * 12
RU = ("Квартира в центре города стоит дороже, чем на окраине, зато дорога до работы "
      "занимает меньше времени. Залог обычно равен месячной плате. ") * 10


def html(title, body, head='<meta charset="utf-8">', lang="en"):
    return (f'<!doctype html><html lang="{lang}"><head>{head}<title>{title}</title>'
            f'<meta name="viewport" content="width=device-width"></head>'
            f'<body><main><h1>{title}</h1><p>{body}</p></main></body></html>')


class Tmp(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="indexgap-129g22-")
        self.addCleanup(shutil.rmtree, self.root, True)

    def write(self, rel, data):
        path = os.path.join(self.root, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(data if isinstance(data, bytes) else data.encode("utf-8"))
        return path

    def cli(self, *argv):
        with contextlib.redirect_stdout(io.StringIO()) as out, \
                contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(list(argv))
        return code, out.getvalue()


class Decoding(Tmp):
    def test_utf8_page_with_a_cp1251_footer_stays_utf8(self):
        page = html("Аренда квартиры в городе", RU, lang="ru")
        data = page.encode().replace(b"</main>", b"</main><footer>"
                                     + "© ООО Ромашка, все права".encode("cp1251")
                                     + b"</footer>")
        text, encoding = core.read_text(self.write("a/index.html", data))
        self.assertEqual(encoding, "utf-8")
        self.assertIn("<title>Аренда квартиры в городе</title>", text)

    def test_whole_cp1251_page_declaring_utf8_is_named(self):
        page = html("Аренда квартиры в городе", RU, lang="ru").encode("cp1251")
        path = self.write("a/index.html", page)
        self.assertEqual(core.read_text(path)[1], "cp1251")
        notes = core.load_page(path, self.root, SITE).notes
        self.assertTrue(any("объявлен UTF-8" in n for n in notes), notes)

    def test_correct_cp1251_declaration_keeps_the_plain_note(self):
        page = html("Аренда квартиры в городе", RU, lang="ru",
                    head='<meta charset="windows-1251">').encode("cp1251")
        notes = core.load_page(self.write("a/index.html", page), self.root, SITE).notes
        self.assertEqual(notes, ["файл прочитан как cp1251, а не UTF-8"])

    def test_stale_legacy_declaration_on_utf8_is_named(self):
        page = html("Аренда квартиры в городе", RU, lang="ru",
                    head='<meta charset="windows-1251">')
        notes = core.load_page(self.write("a/index.html", page), self.root, SITE).notes
        self.assertTrue(any("windows-1251" in n and "файл в UTF-8" in n for n in notes), notes)

    def test_ascii_page_with_latin1_declaration_is_quiet(self):
        page = html("Plain page title", WORDS, head='<meta charset="iso-8859-1">')
        self.assertEqual(core.load_page(self.write("a/index.html", page), self.root,
                                        SITE).notes, [])

    def test_utf16_with_a_trailing_odd_byte_is_still_a_page(self):
        page = html("Plain page title", WORDS).encode("utf-16") + b"\n"
        self.write("index.html", html("Home page title", WORDS + ' <a href="/a/">a</a>'))
        self.write("a/index.html", page)
        text, encoding = core.read_text(os.path.join(self.root, "a", "index.html"))
        self.assertEqual(encoding, "utf-16")
        self.assertIn("<title>Plain page title</title>", text)
        pages, problems = core.load_pages(self.root, SITE)
        self.assertEqual(sorted(p.url for p in pages), [SITE + "/", SITE + "/a/"])

    def test_non_utf8_byte_in_a_directory_name(self):
        if sys.platform in ("darwin", "win32"):
            self.skipTest("файловая система не хранит такие имена")
        folder = os.path.join(os.fsencode(self.root), b"caf\xe9")
        try:
            os.makedirs(folder)
        except OSError:
            self.skipTest("файловая система не хранит такие имена")
        with open(os.path.join(folder, b"index.html"), "w", encoding="utf-8") as fh:
            fh.write(html("Cafe page title here", WORDS))
        pages, _ = core.load_pages(self.root, SITE)
        self.assertEqual([p.url for p in pages], [SITE + "/caf%E9/"])


class Mojibake(unittest.TestCase):
    def kinds(self, text):
        return [k for k, _ in core.find_slots(text)]

    def test_utf8_read_as_cp1251(self):
        moj = "Аренда квартиры в Казани".encode("utf-8").decode("cp1251")
        self.assertIn("mojibake", self.kinds(moj))

    def test_ordinary_russian_is_clean(self):
        for text in (RU, "Агентство ТАСС» сообщило", "ВСЁ СРАЗУ", "СССР — страна",
                     "Р. С. Иванов", "ООО «РС»"):
            self.assertNotIn("mojibake", self.kinds(text), text)

    def test_capital_umlauts_and_ligatures_in_cp1252(self):
        for word in ("Ärzte", "Übersicht", "Öffnungszeiten", "Étudiants", "œuvre",
                     "ESPAÑA"):
            moj = ("Text about " + word).encode("utf-8").decode("cp1252")
            self.assertIn("mojibake", self.kinds(moj), moj)

    def test_portuguese_capitals_are_clean(self):
        for text in ("SÃO PAULO", "a palavra “AMANHÔ é curta", "MAÇÃ…", "IRMÃ’s"):
            self.assertNotIn("mojibake", self.kinds(text), text)

    def test_mojibake_in_the_title_only(self):
        page = core.Page(path="a.html", url=SITE + "/a/", title="CafÃ© ZÃ¼rich: hours",
                         description="", text="clean text", raw="<p>clean text</p>")
        found = [i[2] for i in content.check_slots([page])]
        self.assertEqual(found, ["mojibake"])


class Reports(Tmp):
    def test_first_things_counts_pages_not_findings(self):
        issues = [("critical", SITE + "/en/", "hreflang-no-return", f"to {x}")
                  for x in ("de", "fr", "es", "it")]
        block = report._first_things(issues, {}, [])
        self.assertIn("— 1 стр.", block)

    def test_accepted_findings_and_orphan_card(self):
        out = os.path.join(self.root, "r.html")
        analysis = {"pages": [], "issues": [], "graph": {"orphans": [SITE + "/a/"]},
                    "duplicates": [],
                    "accepted": [("critical", SITE + "/a/", "orphan", "сирота")]}
        report.build(analysis, out_path=out)
        with open(out, encoding="utf-8") as fh:
            doc = fh.read()
        self.assertIn("Принято намеренно (ignore в indexgap.json): 1", doc)
        self.assertIn('<div class="n bad">0</div><div class="l">сирот', doc)

    def test_segment_table_says_it_is_cut(self):
        rows = [{"segment": f"/s{i}/", "pages": 3, "lost": 1, "coverage": 0.6,
                 "missing_from_sitemap": 0, "not_indexed": 1} for i in range(41)]
        block = report._segments_html({"rows": rows, "highlighted": [],
                                       "site": {"coverage": 0.6}})
        self.assertIn("Показано разделов: 30 из 41", block)
        short = report._segments_html({"rows": rows[:5], "highlighted": [],
                                       "site": {"coverage": 0.6}})
        self.assertNotIn("Показано разделов", short)

    def test_doctor_json_holds_the_findings(self):
        self.write("index.html", html("Home page title", WORDS))
        self.write("lost/index.html", html("Lost page title", WORDS))
        idx = self.write("idx.txt", SITE + "/\n")
        out = os.path.join(self.root, "out", "r.html")
        self.cli("doctor", self.root, "--site", SITE, "--indexed", "google=" + idx,
                 "--out", out)
        with open(os.path.join(self.root, "out", "r.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertIn(("orphan", SITE + "/lost/"),
                      {(i["code"], i["url"]) for i in data["issues"]})

    def test_diff_counts_new_warnings(self):
        old, new = os.path.join(self.root, "old"), os.path.join(self.root, "new")
        for build in (old, new):
            body = WORDS + ' <a href="/b/">b</a>'
            for rel, title in (("index.html", "Home page title here"),
                               ("b/index.html", "Second page title here")):
                path = os.path.join(build, rel)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(html(title, body))
        with open(os.path.join(new, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(html("Home page title here", WORDS + ' <a href="/b/">b</a> '
                          '<a href="/gone/">gone</a>'))
        out = os.path.join(self.root, "d", "r.html")
        self.cli("diff", old, new, "--site", SITE, "--out", out)
        with open(os.path.join(self.root, "d", "r.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        warned = [i for i in data["items"] if i["level"] == "warning"
                  and i["code"] == "new-finding"]
        self.assertTrue(any("broken-link" in i["message"] for i in warned), data["items"])
        self.assertEqual(data["summary"]["warning"], len(warned))
        self.assertEqual(data["findings"]["new_warning"], len(warned))


class Discovery(Tmp):
    def test_numbered_catalogue_page_is_not_an_error_page(self):
        self.write("index.html", html("Home page title", WORDS))
        self.write("product/401/index.html", html("Product number one", WORDS))
        self.write("product/402/index.html", html("Product number two", WORDS))
        pages, _ = core.load_pages(self.root, SITE)
        self.assertIn(SITE + "/product/401/", {p.url for p in pages})
        result = checks.run_all(pages, SITE + "/")
        orphans = {i[1] for i in result["issues"] if i[2] == "orphan"}
        self.assertEqual(orphans, {SITE + "/product/401/", SITE + "/product/402/"})

    def test_unlinked_deep_error_page_is_still_dropped(self):
        self.write("index.html", html("Home page title", WORDS))
        self.write("errors/404/index.html", html("Not found", "nothing here"))
        self.write("errors/500/index.html", html("Server error", "nothing here"))
        pages, _ = core.load_pages(self.root, SITE)
        self.assertEqual([p.url for p in pages], [SITE + "/"])


class ZipIssue(Tmp):
    def test_metadata_in_utf16_and_cp1251(self):
        meta = 'Проблема,"Страница просканирована, но пока не проиндексирована"\n'
        for codec in ("utf-16", "cp1251"):
            path = os.path.join(self.root, f"gsc-{codec}.zip")
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("Таблица.csv", "URL,Обновлено\nhttps://shop.example/a/,2026-01-01\n")
                z.writestr("Метаданные.csv", meta.encode(codec))
            self.assertEqual(sources.zip_issue(path),
                             "Страница просканирована, но пока не проиндексирована", codec)


# ============================================================================
# test_129_g25.py
#
# 1.29 (g25): чужие входные данные и инварианты.
#
# Шаблоны robots.txt и `_headers` из `*` считаются за линейное время; индекс
# sitemap с диска не ходит в сеть; DOCTYPE после длинного комментария
# отклоняется; портфель, шарды sitemap и trend.html не затирают чужие файлы;
# испорченный прогон в истории не роняет doctor; zip с таблицами ограничен
# целиком; невидимые знаки и <wbr> не ломают сверку чисел; плоские адреса
# клонов образуют раздел шаблона.
# ============================================================================


SITE_G25 = "https://example.com"
DEMO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "examples", "demo-site")


def run(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            code = cli.main(argv)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue()


class Temp(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-g25-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def write(self, rel, text, mode="w"):
        path = os.path.join(self.dir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, mode, **({} if "b" in mode else {"encoding": "utf-8"})) as fh:
            fh.write(text)
        return path

    def page(self, rel, title="Главная страница", body=None):
        body = body or f"<p>{'слово ' * 80}</p>"
        return self.write(rel, f"<html><head><title>{title}</title></head><body><main>"
                               f"<h1>Заголовок</h1>{body}</main></body></html>")


class Wildcards(unittest.TestCase):
    """#399, #400: `*a*a*a…b` не подвешивает проверку."""

    EVIL = "/" + "*a" * 14 + "*b"

    def test_robots_rule_is_linear(self):
        robots = {"found": True, "rules": {"*": {"disallow": [self.EVIL], "allow": []}}}
        started = time.time()
        self.assertTrue(aeo.robots_allows(robots, "/" + "a" * 60 + "/"))
        self.assertLess(time.time() - started, 1.0)

    def test_robots_semantics_kept(self):
        cases = [("/private", "/private/x", True), ("/*.pdf$", "/a/b.pdf", True),
                 ("/*.pdf$", "/a/b.pdf?x", False), ("/a*b", "/axxb/c", True),
                 ("/a*b", "/ac", False), ("/x$", "/x", True), ("/x$", "/x/", False),
                 ("/*a*a", "/aa", True), ("/*ab$", "/abab", True)]
        for rule, path, blocked in cases:
            with self.subTest(rule=rule, path=path):
                self.assertEqual(bool(aeo._robots_pattern(rule).match(path)), blocked)

    def test_headers_route_is_linear(self):
        regex = core._route_regex(self.EVIL)
        started = time.time()
        self.assertFalse(regex.match("/" + "a" * 60 + "/"))
        self.assertLess(time.time() - started, 1.0)
        self.assertTrue(core._route_regex("/a*b").match("/axb"))
        self.assertFalse(core._route_regex("/a*b").match("/axbc"))
        self.assertFalse(core._route_regex("/a.b/x").match("/aXb/x"))


class LocalIndex(Temp):
    """#401: индекс с диска не посылает запросов в сеть."""

    def test_remote_child_of_a_local_index_is_not_fetched(self):
        path = self.write("sitemap.xml",
                          '<?xml version="1.0"?><sitemapindex '
                          'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><sitemap>'
                          '<loc>http://127.0.0.1:9/internal.xml</loc></sitemap></sitemapindex>')
        with mock.patch("urllib.request.urlopen") as net:
            result = doctor.read_sitemap(path)
        net.assert_not_called()
        self.assertEqual(result["urls"], [])
        self.assertIn("--sitemap", result["error"])

    def test_child_saved_next_to_the_index_is_still_read(self):
        self.write("en/sitemap.xml", '<?xml version="1.0"?><urlset '
                   'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                   '<url><loc>https://example.com/a/</loc></url></urlset>')
        path = self.write("sitemap.xml", '<?xml version="1.0"?><sitemapindex '
                          'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><sitemap>'
                          '<loc>https://example.com/en/sitemap.xml</loc></sitemap></sitemapindex>')
        self.assertEqual(doctor.read_sitemap(path)["urls"], ["https://example.com/a/"])


class Doctype(unittest.TestCase):
    """#404: DOCTYPE за длинным комментарием тоже отклоняется."""

    def test_doctype_after_a_long_comment(self):
        data = ('<?xml version="1.0"?><!--' + "x" * 70000 + '--><!DOCTYPE urlset '
                '[<!ENTITY h "https://example.com/">]><urlset><url><loc>&h;</loc></url></urlset>')
        with self.assertRaises(SourceError):
            core.parse_xml(data)

    def test_plain_xml_after_a_long_comment_is_read(self):
        data = '<?xml version="1.0"?><!--' + "x" * 70000 + '--><urlset><url/></urlset>'
        self.assertEqual(core.parse_xml(data).tag, "urlset")


class Portfolio(Temp):
    """#402: отчёт проекта не затирает чужой файл, имена в --reports не сталкиваются."""

    def setUp(self):
        super().setUp()
        self.page("site/index.html")

    def portfolio(self, projects):
        return self.write("cfg/pf.json", json.dumps({"projects": projects}))

    def test_foreign_out_is_refused(self):
        victim = self.write("victim.md", "заметки")
        cfg = self.portfolio([{"name": "alpha", "root": "../site", "site": SITE_G25,
                               "out": "../victim.md"}])
        code, _ = run(["portfolio", cfg, "--out", os.path.join(self.dir, "pf.html")])
        self.assertNotEqual(code, 0)
        with open(victim, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "заметки")

    def test_colliding_names_get_distinct_files(self):
        cfg = self.portfolio([{"name": "beta/x", "root": "../site", "site": SITE_G25},
                              {"name": "beta x", "root": "../site", "site": "https://shop.example"}])
        reports = os.path.join(self.dir, "reps")
        code, _ = run(["portfolio", cfg, "--reports", reports,
                       "--out", os.path.join(self.dir, "pf.html")])
        self.assertEqual(code, 0)
        self.assertEqual(sorted(f for f in os.listdir(reports) if f.endswith(".html")),
                         ["beta-x-2.html", "beta-x.html"])


class Brief(Temp):
    """#403: ни имя колонки, ни `--!>` не закрывают комментарий задания."""

    def test_column_name_and_bang_form(self):
        self.assertNotIn("--!>", generate._brief_value("a--!><img>"))
        self.assertNotIn("-->", generate._brief_value("a--><b>"))
        ds = self.write("ds.csv", 'keyword,"note--><script>x</script>",price\n'
                                  'rent berlin,"a--!><img src=x>",$1\n')
        out = os.path.join(self.dir, "content")
        code, _ = run(["plan", ds, "--out-dir", out, "--write"])
        self.assertEqual(code, 0)
        texts = []
        for folder, _dirs, files in os.walk(out):
            for name in files:
                with open(os.path.join(folder, name), encoding="utf-8") as fh:
                    texts.append(fh.read())
        self.assertTrue(texts)
        for text in texts:
            start = text.index("<!--")
            self.assertNotIn("-->", text[start + 4:text.rindex("-->")])
            self.assertNotIn("--!>", text)


class Shards(Temp):
    """#405: чужой sitemap-N.xml без --force не заменяется."""

    def test_foreign_shard_is_kept(self):
        for i in range(3):
            self.page(f"site/p{i}/index.html", title=f"Страница номер {i}")
        foreign = self.write("site/sitemap-1.xml", "ЧУЖОЙ")
        pages = core.load_pages(os.path.join(self.dir, "site"), SITE_G25)[0]
        with mock.patch.object(publish, "MAX_URLS_PER_FILE", 1):
            with self.assertRaises(SourceError):
                publish.build_sitemap(pages, os.path.join(self.dir, "site"), SITE_G25,
                                      manifest={}, force=False)
            with open(foreign, encoding="utf-8") as fh:
                self.assertEqual(fh.read(), "ЧУЖОЙ")
            self.assertFalse(os.path.exists(os.path.join(self.dir, "site", "sitemap.xml")))
            result = publish.build_sitemap(pages, os.path.join(self.dir, "site"), SITE_G25,
                                           manifest={}, force=True)
            self.assertIn(os.path.normpath(foreign), [os.path.normpath(f) for f in result["files"]])
            # Свои шарды следующего прогона заменяются без --force.
            publish.build_sitemap(pages, os.path.join(self.dir, "site"), SITE_G25,
                                  manifest=result["manifest"], force=False)


class History(Temp):
    """#406, #407: испорченный прогон и чужой trend.html."""

    def test_series_skips_damaged_runs(self):
        self.write("h/runs/2026-11-01T10-00-00.json", "[1, 2]")
        self.write("h/runs/2026-11-02T10-00-00.json",
                   json.dumps({"funnel": {"steps": [{"id": "generated", "count": "7"}, 5]}}))
        data = history.series(os.path.join(self.dir, "h"))
        # Оба прогона повреждены: в графике их нет, и он всё равно строится.
        self.assertEqual(list(data["lines"].values()), [])
        self.assertTrue(history.render(os.path.join(self.dir, "h")).endswith("trend.html"))

    def test_own_trend_is_recognised_and_foreign_is_not(self):
        root = os.path.join(self.dir, "h")
        os.makedirs(root)
        self.assertEqual(history.foreign_trend(root), "")
        history.render(root)
        self.assertEqual(history.foreign_trend(root), "")
        self.write("h/trend.html", "<html>свой график</html>")
        self.assertTrue(history.foreign_trend(root))

    def test_doctor_refuses_a_foreign_trend_and_survives_a_bad_baseline(self):
        self.page("site/index.html")
        sm = self.write("s.xml", '<?xml version="1.0"?><urlset '
                        'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                        '<url><loc>https://example.com/</loc></url></urlset>')
        trend = self.write("h/trend.html", "<html>свой график</html>")
        code, text = run(["doctor", os.path.join(self.dir, "site"), "--site", SITE_G25,
                          "--sitemap", sm, "--history", os.path.join(self.dir, "h"),
                          "--out", os.path.join(self.dir, "d.html")])
        self.assertNotEqual(code, 0)
        self.assertIn("trend.html", text)
        with open(trend, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "<html>свой график</html>")
        base = self.write("bl.json", json.dumps(
            {"funnel": {"steps": [{"id": "generated", "count": "7"}]}}))
        code, text = run(["doctor", os.path.join(self.dir, "site"), "--site", SITE_G25,
                          "--sitemap", sm, "--baseline", base, "--out", os.path.join(self.dir, "d2.html")])
        # Повреждённая база — понятная ошибка, а не трассировка.
        self.assertEqual(code, 2, text)
        self.assertNotIn("Traceback", text)
        self.assertIn("поврежден", text)


class ZipTotal(Temp):
    """#408: потолок — на все таблицы архива вместе."""

    def test_total_size_is_capped(self):
        path = os.path.join(self.dir, "export.zip")
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            for i in range(3):
                archive.writestr(f"Table{i}.csv", "https://example.com/a,1\n" * 100)
        with mock.patch.object(core, "MAX_INPUT_BYTES", 5000):
            with self.assertRaises(SourceError):
                sources._read_zip_tables(path)
        self.assertTrue(sources._read_zip_tables(path))


class Numbers(Temp):
    """#410, #413: невидимые знаки и <wbr> рядом с ценой."""

    def check(self, replacement):
        site = os.path.join(self.dir, "site")
        shutil.rmtree(site, True)
        shutil.copytree(DEMO, site)
        page = os.path.join(site, "rent", "hamburg", "index.html")
        with open(page, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("$1,900", text)
        with open(page, "w", encoding="utf-8") as fh:
            fh.write(text.replace("$1,900", replacement))
        out = os.path.join(self.dir, "out", "r.html")
        run(["check", site, "--site", "https://demo.example",
             "--dataset", os.path.join(site, "cities.csv"), "--out", out])
        with open(os.path.join(self.dir, "out", "r.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        return [i["message"] for i in data["issues"]
                if "hamburg" in i["url"] and i["code"] == "unsupported-number"]

    def test_zero_width_does_not_hide_a_wrong_price(self):
        for mark in ("&#8203;", "⁠", "﻿"):
            with self.subTest(mark=repr(mark)):
                self.assertTrue(self.check("$" + mark + "1,900"))

    def test_split_correct_price_is_not_invented(self):
        for form in ("$1,<wbr>600", "$1<wbr>,600", "$1,6&shy;00"):
            with self.subTest(form=form):
                self.assertEqual(self.check(form), [])

    def test_zero_width_in_title_is_still_a_duplicate(self):
        self.page("s/a/index.html", title="Аренда в Берлине: цены")
        self.page("s/b/index.html", title="Аренда в Берлине​: цены")
        pages = core.load_pages(os.path.join(self.dir, "s"), SITE_G25)[0]
        codes = [i[2] for i in checks.technical_issues(pages)]
        self.assertEqual(codes.count("duplicate-title"), 2)


class FlatClones(Temp):
    """#409: клоны `/rent-<город>/` — раздел шаблона, как `/rent/<город>/`."""

    TEMPLATE = ("Finding a flat here follows the same routine as in every large city. "
                "Bring a credit report, three payslips and a copy of your passport to "
                "every viewing. Group viewings are normal and the agent collects folders "
                "at the door. Deposits are paid into a separate account and returned "
                "with interest when you leave. Most leases are open ended. ") * 2
    CITIES = ["berlin", "munich", "hamburg", "cologne", "bremen", "essen", "bonn",
              "kiel", "mainz"]

    def shares(self, flat):
        site = os.path.join(self.dir, "flat" if flat else "nest")
        for c in self.CITIES:
            rel = f"rent-{c}" if flat else f"rent/{c}"
            self.write(os.path.join(site, rel, "index.html"),
                       f'<html lang="en"><head><title>Renting in {c}</title></head><body>'
                       f'<main><h1>Renting in {c}</h1><p>Renting in {c}.</p>'
                       f'<p>{self.TEMPLATE}</p></main></body></html>')
        for k, word in enumerate(["orange planet bridge", "silver forest candle",
                                  "thunder pebble falcon"]):
            self.write(os.path.join(site, f"about{k}", "index.html"),
                       f'<html lang="en"><head><title>About {k}</title></head><body><main>'
                       f'<h1>About {k}</h1><p>{(word + " velvet tulip anchor ") * 40} {k}</p>'
                       '</main></body></html>')
        pages = core.load_pages(site, SITE_G25)[0]
        shares = checks.boilerplate_profile(pages)["shares"]
        return [v for u, v in shares.items() if "rent" in u]

    def test_flat_and_nested_agree(self):
        flat, nested = self.shares(True), self.shares(False)
        self.assertEqual(len(flat), len(self.CITIES))
        self.assertLess(max(nested), 0.2)
        self.assertLess(max(flat), 0.2)


# ============================================================================
# test_fuzz_inputs.py
#
# Грязный ввод из жизни: третий проход, на этот раз «на что сломается».
#
# Каждый случай воспроизведён ревьюером на 3.9 и 3.15: падение с трассировкой,
# квадратичный разбор, страница, прочитанная в чужой кодировке или пропавшая
# без следа, черновик, ушедший в sitemap из-за комментария в YAML.
# ============================================================================


SITE_FUZZINPUTS = "https://example.com"


class Dir(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-fuzz-")
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        for current, dirs, _ in os.walk(self.dir):
            for d in dirs:
                try:
                    os.chmod(os.path.join(current, d), 0o755)
                except OSError:
                    pass
        shutil.rmtree(self.dir, True)

    def path(self, name):
        path = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def write(self, name, data):
        mode = "wb" if isinstance(data, bytes) else "w"
        kw = {} if isinstance(data, bytes) else {"encoding": "utf-8"}
        with open(self.path(name), mode, **kw) as fh:
            fh.write(data)
        return self.path(name)

    def page(self, name, data):
        return core.load_page(self.write(name, data), self.dir, SITE_FUZZINPUTS)

    def cli(self, *argv):
        self.stdout, self.stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(self.stdout), contextlib.redirect_stderr(self.stderr):
            return cli.main(list(argv))


PAGE = ("<!doctype html><html><head><title>Home</title></head><body><main>"
        "<p>Text of the page.</p></main></body></html>")


class Crashes(Dir):
    @unittest.skipIf(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                     "права на запись так не отнять")
    def test_read_only_output_is_one_line_not_a_traceback(self):
        self.write("site/index.html", PAGE)
        ro = self.path("ro/x")
        os.chmod(os.path.dirname(ro), stat.S_IRUSR | stat.S_IXUSR)
        code = self.cli("check", self.path("site"), "--site", SITE_FUZZINPUTS,
                        "--out", os.path.join(os.path.dirname(ro), "r.html"))
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", self.stderr.getvalue())
        self.assertIn("r.html", self.stderr.getvalue())

    def test_config_values_of_the_wrong_type(self):
        self.write("site/index.html", PAGE)
        for config in ({"pages": "site", "site": 123},
                       {"pages": "site", "site": SITE_FUZZINPUTS, "profile": 5},
                       {"pages": "site", "site": SITE_FUZZINPUTS, "dataset": 7}):
            with self.subTest(config=config):
                self.write("indexgap.json", json.dumps(config))
                code = self.cli("check", "--config", self.path("indexgap.json"),
                                "--out", self.path("o.html"))
                self.assertEqual(code, 2)
                self.assertNotIn("Traceback", self.stderr.getvalue())

    def test_deeply_nested_jsonld_does_not_kill_the_run(self):
        deep = "[" * 100000 + "]" * 100000
        self.write("site/index.html",
                   "<!doctype html><html><head><title>T</title>"
                   f"<script type=\"application/ld+json\">{deep}</script></head>"
                   "<body><main><p>Text of the page.</p></main></body></html>")
        self.assertEqual(self.cli("check", self.path("site"), "--site", SITE_FUZZINPUTS,
                                  "--out", self.path("o.html")), 0)

    def test_nul_byte_in_a_keyword_csv(self):
        path = self.write("nul.csv", b"keyword,volume\nvi\x00sa,1\nvisa thailand,2\n")
        code = self.cli("plan", path)
        self.assertIn(code, (0, 1))
        self.assertNotIn("Traceback", self.stderr.getvalue())


class Linear(Dir):
    BUDGET = 3.0

    def timed(self, text):
        path = self.write("p.html", text)
        start = time.perf_counter()
        core.load_page(path, self.dir, SITE_FUZZINPUTS)
        return time.perf_counter() - start

    def test_stray_closing_tags(self):
        text = ("<html><head><title>S</title></head><body><main>" + "<div>" * 20000
                + "<p>hi</p>" + "</span>" * 20000 + "</main></body></html>")
        self.assertLess(self.timed(text), self.BUDGET)

    def test_many_open_inline_tags(self):
        text = ("<html><head><title>S</title></head><body><main>" + "<span>" * 5000
                + "<p>x</p>" * 5000 + "</main></body></html>")
        self.assertLess(self.timed(text), self.BUDGET)


class Encodings(Dir):
    RU = "<title>Виза в Таиланд</title>"

    def doc(self, head="", body="<p>Подробное руководство</p>"):
        return (f"<!doctype html><html><head>{head}{self.RU}</head>"
                f"<body><main>{body}</main></body></html>")

    def test_one_stray_byte_keeps_utf8(self):
        data = self.doc('<meta charset="utf-8">').encode().replace(
            b"</main>", b"</main><footer>\xa9 2024</footer>")
        page = self.page("stray.html", data)
        self.assertEqual(page.title, "Виза в Таиланд")
        self.assertTrue(any("UTF-8" in n for n in page.notes))

    def test_charset_in_a_description_is_not_a_declaration(self):
        data = self.doc('<meta name="description" content="How to set charset=iso-8859-1">').encode()
        self.assertEqual(self.page("d.html", data).title, "Виза в Таиланд")

    def test_a_commented_out_meta_is_not_a_declaration(self):
        data = self.doc('<!-- <meta charset="koi8-r"> -->').encode()
        self.assertEqual(self.page("c.html", data).title, "Виза в Таиланд")

    def test_valid_utf8_beats_a_stale_cp1251_declaration(self):
        data = self.doc('<meta charset="windows-1251">').encode()
        self.assertEqual(self.page("s.html", data).title, "Виза в Таиланд")

    def test_cp1251_declared_and_undeclared_still_read(self):
        for head in ('<meta charset="windows-1251">', ""):
            with self.subTest(head=head):
                page = self.page("w.html", self.doc(head).encode("cp1251"))
                self.assertEqual(page.title, "Виза в Таиланд")

    def test_latin1_without_declaration_is_not_read_as_cyrillic(self):
        data = ("<!doctype html><html><head><title>Visa pour Singapour : guide "
                "détaillé</title></head><body><main><p>Préparez votre dossier, "
                "réservez l'hôtel et vérifiez la validité du passeport.</p></main>"
                "</body></html>").encode("cp1252")
        self.assertEqual(self.page("fr.html", data).title,
                         "Visa pour Singapour : guide détaillé")

    def test_iso_8859_1_label_means_windows_1252(self):
        data = ('<!doctype html><html><head><meta charset="iso-8859-1">'
                "<title>Don’t miss “Thailand”</title></head>"
                "<body><main><p>x</p></main></body></html>").encode("cp1252")
        self.assertEqual(self.page("q.html", data).title, "Don’t miss “Thailand”")

    def test_utf16_without_bom_is_a_page(self):
        data = PAGE.replace("Home", "Visa guide").encode("utf-16-le")
        self.write("site/u16.html", data)
        pages = core.load_pages(self.path("site"), SITE_FUZZINPUTS)[0]
        self.assertEqual([p.title for p in pages], ["Visa guide"])

    def test_meta_utf16_on_a_utf8_file_means_utf8(self):
        self.write("site/m16.html", PAGE.replace("<head>", '<head><meta charset="utf-16">'))
        pages = core.load_pages(self.path("site"), SITE_FUZZINPUTS)[0]
        self.assertEqual([p.title for p in pages], ["Home"])


class FrontMatter(Dir):
    def test_comment_after_a_value(self):
        page = self.page("d.md", "---\ntitle: \"Visa guide: Thailand\" # SEO title\n"
                                 "draft: true # flip before launch\n---\n\nbody text\n")
        self.assertEqual(page.title, "Visa guide: Thailand")
        self.assertTrue(publish.is_draft(page))

    def test_a_hash_inside_quotes_stays(self):
        page = self.page("h.md", "---\ntitle: \"C# for beginners\"\n---\n\nbody\n")
        self.assertEqual(page.title, "C# for beginners")

    def test_a_hash_without_a_space_stays(self):
        page = self.page("h2.md", "---\ntitle: Issue#42 fixed\n---\n\nbody\n")
        self.assertEqual(page.title, "Issue#42 fixed")

    def test_space_hash_is_a_comment_as_in_yaml(self):
        # Так прочитают и Hugo, и Jekyll: « #» начинает комментарий.
        page = self.page("h3.md", "---\ntitle: Issue #42 fixed\n---\n\nbody\n")
        self.assertEqual(page.title, "Issue")


class SearchConsoleStates(Dir):
    def test_indexed_states_are_indexed(self):
        path = self.write("s.csv", "URL,Coverage state\n"
                                   "https://example.com/,Submitted and indexed\n"
                                   "https://example.com/a/,\"Indexed, though blocked by robots.txt\"\n"
                                   "https://example.com/b/,URL is on Google\n"
                                   "https://example.com/c/,Blocked by robots.txt\n")
        got = doctor.read_indexed(path, SITE_FUZZINPUTS, index_status=True)
        keys = {core.url_key(u) for u in got["urls"]}
        self.assertEqual(keys, {core.url_key(SITE_FUZZINPUTS + p) for p in ("/", "/a/", "/b/")})


class FileNames(Dir):
    def test_nfd_file_name_and_nfc_link_are_one_page(self):
        self.write("site/index.html", '<!doctype html><html><head><title>Home</title></head>'
                                      '<body><main><a href="/café.html">c</a></main></body></html>')
        self.write("site/" + unicodedata.normalize("NFD", "café") + ".html", PAGE)
        pages = core.load_pages(self.path("site"), SITE_FUZZINPUTS)[0]
        from indexgap import checks
        graph = checks.link_graph(pages, SITE_FUZZINPUTS + "/")
        self.assertEqual(graph["orphans"], [])

    @unittest.skipIf(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                     "права на чтение так не отнять")
    def test_an_unreadable_directory_is_named(self):
        self.write("site/index.html", PAGE)
        self.write("site/locked/p1.html", PAGE)
        os.chmod(self.path("site/locked"), 0)
        pages, problems = core.load_pages(self.path("site"), SITE_FUZZINPUTS)[:2]
        self.assertTrue(any("locked" in p for p in problems), problems)


class UrlLists(Dir):
    def test_a_comma_inside_a_url_is_not_a_column(self):
        path = self.write("list.txt", "https://example.com/a/?x=1,2\nhttps://example.com/b/\n"
                                      "https://example.com/c,d/\n")
        urls = doctor.read_indexed(path, SITE_FUZZINPUTS)["urls"]
        self.assertIn("https://example.com/a/?x=1,2", urls)
        self.assertIn("https://example.com/c,d/", urls)


class FirstWins(Dir):
    def test_duplicated_attributes_and_tags_keep_the_first(self):
        page = self.page("dup.html", '<html lang="en" lang="ru"><head>'
                         '<meta name="description" name="robots" content="Visa guide">'
                         '<base href="/a/"><base href="/b/"><title>First</title></head>'
                         '<body><main><p>Text</p><title>Second</title></main></body></html>')
        self.assertEqual(page.lang, "en")
        self.assertFalse(page.noindex)
        self.assertEqual(page.title, "First")
        self.assertEqual(page.description, "Visa guide")

    def test_unclosed_svg_does_not_hide_the_page(self):
        page = self.page("sv.html", "<html><head><title>SV</title></head><body><main>"
                         "<svg><path d=\"M0\"/><p>" + "long text " * 50 + "</p></main></body></html>")
        self.assertGreater(page.word_count, 50)


if __name__ == "__main__":
    unittest.main()
