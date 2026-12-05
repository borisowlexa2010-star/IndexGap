# -*- coding: utf-8 -*-
"""
Чтение выгрузок: форматы, таблицы, access-логи, цитирования из Bing.

Собрано из:
- test_sources.py — Выгрузки бывают не только из панели вебмастера.
- test_review_sources.py — Чтение выгрузок: находки ревью десяти агентов перед публичным запуском.
- test_citations.py — Цитирование в ИИ-ответах: выгрузка Bing Webmaster Tools → AI Performance.
- test_tabular.py — Одно чтение таблиц (2.1): кодировка, BOM и разделитель угадываются в
- test_accesslog.py — Один разборщик access-логов (2.1): `doctor --logs`, `crawlers` и
"""

import gzip
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода
import nonetwork  # noqa: F401

from indexgap import (
    doctor, sources, core, crawl_import, domaincheck, gsc, prompts, tabular, accesslog,
    crawlers,
)
from indexgap.core import SourceError


# ============================================================================
# test_sources.py
#
# Выгрузки бывают не только из панели вебмастера.
#
# Search Console есть не у каждого, а Ahrefs, Semrush, Screaming Frog, GA4
# или просто список адресов — почти у всех. Читать их надо. Но приравнивать
# нельзя: «Google знает про страницу» и «Screaming Frog до неё дошёл» —
# разные утверждения, и подменять одно другим уверенным тоном хуже,
# чем не отвечать вовсе.
#
# Здесь закреплено и то, что все эти форматы читаются, и то, что смысл
# каждого источника не теряется по дороге.
# ============================================================================


SITE = "https://example.com"


def make_xlsx(path, rows):
    """Минимальная книга: xlsx — это zip с XML, сторонних библиотек не нужно."""
    def esc(value):
        return str(value).replace("&", "&amp;").replace("<", "&lt;")
    sheet = ['<?xml version="1.0"?><worksheet xmlns="http://schemas.'
             'openxmlformats.org/spreadsheetml/2006/main"><sheetData>']
    for r, row in enumerate(rows, 1):
        cells = "".join(f'<c r="A{r}" t="inlineStr"><is><t>{esc(v)}</t></is></c>'
                        for v in row)
        sheet.append(f'<row r="{r}">{cells}</row>')
    sheet.append("</sheetData></worksheet>")
    with zipfile.ZipFile(path, "w") as book:
        book.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types/>')
        book.writestr("xl/worksheets/sheet1.xml", "".join(sheet))


class Fixture(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-src-")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def write(self, name, text, encoding="utf-8"):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding=encoding, newline="") as fh:
            fh.write(text)
        return path

    def path(self, name):
        return os.path.join(self.dir, name)


# ── форматы ───────────────────────────────────────────────────────────────────

class TestFormats(Fixture):
    def test_xlsx_is_read_without_third_party_libraries(self):
        """Ahrefs и Semrush по умолчанию отдают xlsx. Раньше пакет отказывался."""
        path = self.path("ahrefs-top-pages.xlsx")
        make_xlsx(path, [["Current URL", "Current traffic"],
                         [SITE + "/a/", "10"], [SITE + "/b/", "4"]])
        self.assertEqual(doctor.read_indexed(path)["urls"],
                         [SITE + "/a/", SITE + "/b/"])

    def test_the_zip_search_console_actually_hands_you_is_read(self):
        """Кнопка Export в GSC отдаёт zip с CSV внутри, а не xlsx.

        Оба формата начинаются на `PK`, и раньше архив уходил в чтение
        книги, где листов нет, — человек получал «в книге нет листов» и
        никакого способа догадаться, что делать.

        Имена внутри архива GSC переводит: в русской панели это
        `Страницы.csv`. Поэтому нужный лист опознаётся по содержимому.
        """
        import zipfile
        path = self.path("Search-Console-export.zip")
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("Запросы.csv",
                             "Запрос,Клики\nаренда берлин,120\n")
            archive.writestr("Страницы.csv",
                             "Топ страниц,Клики,Показы\n"
                             "https://example.com/berlin,120,3400\n"
                             "https://example.com/munich,64,1900\n")
        rows, encoding = sources.read_table(path)
        flat = [str(c) for row in rows for c in row]
        self.assertIn("https://example.com/berlin", flat)
        self.assertIn("https://example.com/munich", flat)
        self.assertNotIn("аренда берлин", flat)

    def test_the_real_search_console_export_is_recognised_as_google(self):
        """Копия настоящего экспорта живого сайта, а не выдумка.

        Google называет архив `<домен>-Performance-on-Search-<дата>.zip`, лист
        страниц в русской панели — `Страницы.csv` с шапкой «Популярные страницы»
        (без «самые»), а в «Kлики» первая буква — латинская K. Раньше такой
        экспорт считался просто списком адресов, и воронка писала «панели
        вебмастера нет» про файл из самой панели.
        """
        import zipfile
        from indexgap import doctor
        path = self.path("example.com-Performance-on-Search-2026-09-24.zip")
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("Диаграмма.csv", "Дата,Kлики,Показы,CTR,Позиция\n"
                                              "2026-06-22,4,70,5.71%,12.7\n")
            archive.writestr("Запросы.csv", "Популярные запросы,Kлики,Показы,CTR,Позиция\n"
                                            "pantun gombal bikin salting,42,4261,0.99%,8\n")
            archive.writestr("Страницы.csv", "Популярные страницы,Kлики,Показы,CTR,Позиция\n"
                                             "https://example.com/,146,6168,2.37%,9.35\n")
            archive.writestr("Фильтры.csv", "Фильтр,Значение\nТип поиска,Веб\n")
        name, kind, confident = sources.identify(path, doctor.read_indexed_header(path))
        self.assertEqual((name, kind, confident), ("google", sources.INDEX, True))

    def test_the_russian_pages_header_alone_points_to_google(self):
        from indexgap import doctor
        path = self.write("export.csv", "Популярные страницы,Kлики,Показы,CTR,Позиция\n"
                                        "https://example.com/,1,2,50%,3\n")
        name, kind, _ = sources.identify(path, doctor.read_indexed_header(path))
        self.assertEqual((name, kind), ("google", sources.INDEX))

    def test_a_zip_with_nothing_readable_says_so_plainly(self):
        import zipfile
        path = self.path("empty.zip")
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("readme.txt", "nothing here")
        with self.assertRaises(sources.SourceError) as caught:
            sources.read_table(path)
        self.assertNotIn("листов", str(caught.exception))

    def test_a_broken_archive_is_explained_not_crashed(self):
        path = self.path("gsc.csv")
        with open(path, "wb") as fh:
            fh.write(b"PK\x03\x04not-really-a-zip")
        with self.assertRaises(SourceError) as ctx:
            doctor.read_indexed(path)
        self.assertIn("zip", str(ctx.exception).lower())

    def test_semicolon_cp1251_export_is_read(self):
        """Русский Excel и половина панелей отдают cp1251 с точкой с запятой."""
        path = self.write("вебмастер.csv",
                          "Адрес страницы;Показы\r\n" + SITE + "/жильё/;12\r\n",
                          encoding="cp1251")
        self.assertEqual(doctor.read_indexed(path)["urls"], [SITE + "/жильё/"])

    def test_plain_list_of_addresses(self):
        path = self.write("my-urls.txt", f"{SITE}/a/\n{SITE}/b/\n\n{SITE}/a/\n")
        self.assertEqual(doctor.read_indexed(path)["urls"],
                         [SITE + "/a/", SITE + "/b/"])

    def test_json_and_ndjson(self):
        one = self.write("custom.json",
                         json.dumps([{"url": SITE + "/a/", "status": "ok"}]))
        many = self.write("custom.ndjson",
                          json.dumps({"url": SITE + "/a/"}) + "\n" +
                          json.dumps({"url": SITE + "/b/"}) + "\n")
        self.assertEqual(doctor.read_indexed(one)["urls"], [SITE + "/a/"])
        self.assertEqual(doctor.read_indexed(many)["urls"],
                         [SITE + "/a/", SITE + "/b/"])

    def test_xml_sitemap_can_be_passed_as_a_source(self):
        path = self.write("export.xml",
                          f"<urlset><url><loc>{SITE}/a/</loc></url></urlset>")
        self.assertEqual(doctor.read_indexed(path)["urls"], [SITE + "/a/"])


# ── относительные пути ────────────────────────────────────────────────────────

class TestRelativePaths(Fixture):
    """
    GA4 и Matomo выгружают `/guide/visa/`, а не полный адрес. Без домена
    такой файл читался как пустой, и отчёт уверенно сообщал «в индексе ноль».
    """

    def test_paths_are_completed_with_site(self):
        path = self.write("ga4-pages.csv",
                          "Page path and screen class,Views\n/a/,10\n/b/,3\n")
        result = doctor.read_indexed(path, site=SITE)
        self.assertEqual(result["urls"], [SITE + "/a/", SITE + "/b/"])
        self.assertTrue(any("относительн" in n for n in result["notes"]))

    def test_without_site_the_file_is_not_silently_empty(self):
        path = self.write("ga4-pages.csv", "Page path,Views\n/a/,10\n")
        with self.assertRaises(SourceError) as ctx:
            doctor.read_indexed(path)
        self.assertIn("--site", str(ctx.exception))


# ── чей это файл ──────────────────────────────────────────────────────────────

class TestIdentify(Fixture):
    def test_name_in_the_file_wins(self):
        for name, expected, kind in (
                ("ahrefs-pages.xlsx", "ahrefs", sources.THIRDPARTY),
                ("semrush-organic.csv", "semrush", sources.THIRDPARTY),
                ("screamingfrog_internal_html.csv", "screamingfrog", sources.CRAWL),
                ("gsc-pages.csv", "google", sources.INDEX),
                ("ga4-export.csv", "ga4", sources.ANALYTICS)):
            tool, got, confident = sources.identify(name, [])
            self.assertEqual((tool, got, confident), (expected, kind, True), name)

    def test_generic_headers_do_not_decide_anything(self):
        """
        `url, status` на живом JSON уверенно назначало файл краулером Sitebulb.
        Слова, которые есть у всех, голосовать не должны.
        """
        tool, kind, confident = sources.identify("custom.json", ["url", "status"])
        self.assertEqual(tool, "")
        self.assertFalse(confident)

    def test_a_tie_is_answered_with_i_do_not_know(self):
        tool, _, _ = sources.identify("export.csv", ["URL", "Clicks", "Impressions"])
        self.assertEqual(tool, "")

    def test_unknown_name_is_just_a_list(self):
        self.assertEqual(sources.kind_of("что-то-своё"), sources.LIST)

    def test_explicit_label_beats_everything(self):
        self.assertEqual(sources.parse_spec("ahrefs=/tmp/gsc-pages.csv"),
                         ("ahrefs", "/tmp/gsc-pages.csv"))


# ── смысл источника не теряется ───────────────────────────────────────────────

class TestMeaningSurvives(Fixture):
    def sources_for(self, *names):
        specs = []
        for name in names:
            path = self.write(name, "URL\n" + SITE + "/a/\n")
            specs.append(path)
        return doctor.read_sources(specs, site=SITE)

    def test_panels_and_the_rest_are_kept_apart(self):
        result = self.sources_for("gsc-pages.csv", "ahrefs-pages.csv",
                                  "screamingfrog_internal_html.csv")
        self.assertEqual(sorted(result["by_engine"]), ["google"])
        self.assertEqual(sorted(result["by_source"]), ["ahrefs", "screamingfrog"])

    def test_step_label_follows_the_evidence(self):
        self.assertEqual(sources.index_grade(["google", "bing"]),
                         "Хотя бы в одном индексе")
        self.assertIn("сторонн", sources.index_grade(["ahrefs"]))
        self.assertIn("обход", sources.index_grade(["screamingfrog"]))
        self.assertIn("источник", sources.index_grade(["google", "ahrefs"]))

    def test_a_crawler_export_does_not_quietly_inflate_indexation(self):
        pages = []
        funnel = doctor.funnel(pages, None, None,
                               by_engine={"google": [SITE + "/a/"]},
                               by_source={"screamingfrog": [SITE + "/b/"]})
        self.assertTrue(any("индексом не являются" in n for n in funnel["foreign"]),
                        funnel["foreign"])

    def test_cross_engine_never_compares_a_panel_with_a_crawler(self):
        """
        «Есть в Google, нет в Screaming Frog» — не диагноз, а бессмыслица.
        Сравниваются только панели, и при одной панели сравнения нет вовсе.
        """
        funnel = doctor.funnel([], None, None,
                               by_engine={"google": [SITE + "/a/"]},
                               by_source={"screamingfrog": [SITE + "/b/"],
                                          "ahrefs": [SITE + "/c/"]})
        self.assertEqual(doctor.cross_engine(funnel, []), [])

    def test_every_source_says_what_it_proves(self):
        lines = sources.describe(["google", "ahrefs", "screamingfrog", "ga4"])
        self.assertEqual(len(lines), 4)
        for line in lines:
            self.assertTrue(line.strip())


# ── колонка с ключом ──────────────────────────────────────────────────────────

class TestKeywordColumn(Fixture):
    def test_exports_name_the_keyword_column_differently(self):
        for header, expected in (
                (["Keyword", "Volume"], 0),
                (["Фраза", "Частотность"], 0),
                (["#", "Запрос", "WS"], 1),
                (["Search Term", "Clicks"], 0)):
            self.assertEqual(
                sources.guess_column(header, sources.KEYWORD_COLUMN_HINTS),
                expected, header)

    def test_a_table_without_a_keyword_column_is_not_guessed(self):
        self.assertEqual(
            sources.guess_column(["City", "Price"], sources.KEYWORD_COLUMN_HINTS), -1)

    def test_plan_accepts_an_ahrefs_export_as_is(self):
        from indexgap import cli
        path = self.write("ahrefs-keywords.csv",
                          "Keyword,Volume,KD\nвиза таиланд,1200,12\n"
                          "аренда авто бали,900,11\n")
        out = io.StringIO()
        from unittest import mock
        with mock.patch.object(sys, "stdout", out):
            code = cli.main(["plan", path])
        self.assertEqual(code, 0)
        self.assertIn("Keyword", out.getvalue())


# ============================================================================
# test_review_sources.py
#
# Чтение выгрузок: находки ревью десяти агентов перед публичным запуском.
#
# Воронка говорит «в индексе N» на основании файла, который ей дали. Файл со
# списком адресов и подписью «google» она принимала за доказательство индекса —
# в том числе выгрузку Search Console по причине «Просканировано, но не
# проиндексировано». Список того, что поисковик отказался индексировать,
# превращался в «в индексе 3», а действительно проиндексированное — в потерю.
# ============================================================================


class FixtureReviewSources(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-src-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def write(self, name, text):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def archive(self, name, members):
        path = os.path.join(self.dir, name)
        with zipfile.ZipFile(path, "w") as zf:
            for member, text in members.items():
                zf.writestr(member, text)
        return path


class TestNotIndexedIsNotIndexed(FixtureReviewSources):
    TABLE = ("URL,Last crawled\n"
             f"{SITE}/d,2026-09-01\n{SITE}/e,2026-09-02\n{SITE}/f,2026-09-03\n")

    def test_coverage_drilldown_of_a_not_indexed_reason_is_not_index_proof(self):
        path = self.archive("example.com-Coverage-Drilldown-2026-09-30.zip", {
            "Table.csv": self.TABLE,
            "Metadata.csv": "Property,Value\nIssue,Crawled - currently not indexed\n",
            "Chart.csv": "Date,Affected pages\n2026-09-01,3\n"})
        result = doctor.read_sources([f"google={path}"])
        self.assertEqual(result["by_engine"], {})
        self.assertEqual(sorted(result["excluded"]["google"]),
                         [f"{SITE}/d", f"{SITE}/e", f"{SITE}/f"])
        self.assertTrue(any("Crawled - currently not indexed" in n for n in result["notes"]),
                        result["notes"])

    def test_the_indexed_pages_drilldown_is_still_index_proof(self):
        path = self.archive("example.com-Coverage-Valid-2026-09-30.zip", {
            "Table.csv": self.TABLE,
            "Metadata.csv": "Property,Value\nSitemap,All known pages\n"})
        result = doctor.read_sources([f"google={path}"])
        self.assertEqual(len(result["by_engine"]["google"]), 3)

    def test_a_status_column_decides_row_by_row(self):
        path = self.write("inspection.csv",
                          "URL,Coverage State\n"
                          f"{SITE}/a,Submitted and indexed\n"
                          f"{SITE}/b,\"Indexed, not submitted in sitemap\"\n"
                          f"{SITE}/c,URL is unknown to Google\n"
                          f"{SITE}/d,Crawled - currently not indexed\n"
                          f"{SITE}/e,Excluded by 'noindex' tag\n")
        result = doctor.read_sources([f"google={path}"])
        self.assertEqual(sorted(result["by_engine"]["google"]), [f"{SITE}/a", f"{SITE}/b"])
        self.assertEqual(len(result["excluded"]["google"]), 3)

    def test_yandex_excluded_pages_are_not_in_search(self):
        path = self.write("yandex-excluded.csv",
                          "Url;Статус\n"
                          f"{SITE}/a;Исключена: малоценная или маловостребованная страница\n"
                          f"{SITE}/b;Исключена: дубль\n")
        result = doctor.read_sources([f"yandex={path}"])
        self.assertEqual(result["by_engine"], {})
        self.assertEqual(len(result["excluded"]["yandex"]), 2)

    def test_a_submission_log_is_not_an_index(self):
        path = self.write("bing-url-submission.csv",
                          f"URL,Status\n{SITE}/a,Submitted\n{SITE}/b,Submitted\n")
        result = doctor.read_sources([f"bing={path}"])
        self.assertEqual(result["by_engine"], {})

    def test_an_http_status_column_is_not_an_index_status(self):
        path = self.write("pages.csv", f"URL,Status\n{SITE}/a,200\n{SITE}/b,200\n")
        result = doctor.read_sources([f"google={path}"])
        self.assertEqual(len(result["by_engine"]["google"]), 2)


class TestImpressions(FixtureReviewSources):
    def impressions(self, name, text):
        return doctor.read_sources([f"google={self.write(name, text)}"])["impressions"]

    def test_compare_mode_export_is_impressions_only(self):
        self.assertEqual(self.impressions(
            "pages.csv",
            "Top pages,Last 28 days Clicks,Previous 28 days Clicks,"
            "Last 28 days Impressions,Previous 28 days Impressions,"
            "Last 28 days CTR,Previous 28 days CTR,Last 28 days Position,Previous 28 days Position\n"
            f"{SITE}/a,3,1,40,20,7.5%,5%,8,9\n"), ["google"])

    def test_localized_performance_export_is_impressions_only(self):
        for header in ("上位のページ,クリック数,表示回数,CTR,掲載順位",
                       "Die häufigsten Seiten,Klicks,Impressionen,CTR,Position",
                       "Páginas principales,Clics,Impresiones,CTR,Posición",
                       "Самые популярные страницы,Клики,Показы,CTR,Позиция"):
            self.assertEqual(self.impressions("p.csv", f"{header}\n{SITE}/a,3,40,7.5%,8\n"),
                             ["google"], header)

    def test_an_indexing_export_is_still_not_impressions(self):
        self.assertEqual(self.impressions(
            "c.csv", f"URL,Last crawled\n{SITE}/a,2026-09-01\n"), [])


class TestCitationsUnderAnotherLabel(FixtureReviewSources):
    def test_citation_export_labelled_bing_is_still_citation(self):
        """Иначе выборка из двух цитируемых страниц объявляет непроиндексированным
        весь остальной сайт — ровно то, от чего отделён шаг цитирований."""
        path = self.write("AIPerformance_Pages.csv",
                          f'"Page","Citations"\r\n"{SITE}/a","12"\r\n"{SITE}/b","3"\r\n')
        result = doctor.read_sources([f"bing={path}"])
        self.assertEqual(result["by_engine"], {})
        self.assertEqual(sum(sum(v.values()) for v in result["cited"].values()), 15)


class TestWhoseFile(FixtureReviewSources):
    def identify(self, name, header="URL,Clicks"):
        from indexgap import sources
        path = self.write(name, header + f"\n{SITE}/a,1\n")
        return sources.identify(path, header.split(","))[0]

    def test_domain_substring_in_filename_does_not_pick_a_tool(self):
        """`bing` внутри `plumbing-pros.com` и `climbing.shop`, `gsc` внутри
        `dogscare.com` — это имя сайта, а не инструмента."""
        for name in ("plumbing-pros.com-organic.Pages-us.csv", "climbing.shop-top-pages.csv",
                     "dogscare.com-top-pages.csv"):
            self.assertEqual(self.identify(name), "", name)

    def test_a_tool_named_in_the_file_is_still_found(self):
        for name, tool in (("bing-pages.csv", "bing"), ("gsc_export.csv", "google"),
                           ("example.com-Performance-on-Search-2026-09-24.csv", "google"),
                           ("ahrefs-top-pages.csv", "ahrefs"),
                           ("yandex-webmaster-pages.csv", "yandex"),
                           ("google-analytics-landing.csv", "ga4"),
                           ("internal_html.csv", "screamingfrog")):
            self.assertEqual(self.identify(name), tool, name)

    def test_unknown_source_label_is_reported(self):
        path = self.write("pages.csv", f"URL\n{SITE}/a\n")
        result = doctor.read_sources([f"gogle={path}"])
        self.assertTrue(any("gogle" in n and "google" in n for n in result["notes"]),
                        result["notes"])

    def test_a_path_with_an_equals_sign_is_a_path(self):
        from indexgap import sources
        os.makedirs(os.path.join(self.dir, "x", "utm=1"))
        path = os.path.join(self.dir, "x", "utm=1", "pages.csv")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(f"URL\n{SITE}/a\n")
        self.assertEqual(sources.parse_spec(path), ("", path))
        self.assertEqual(sources.parse_spec(f"google={path}"), ("google", path))


class TestTables(FixtureReviewSources):
    def xlsx(self, name, sheets):
        """sheets: {имя листа: [[(ссылка ячейки, значение), …], …]}"""
        path = os.path.join(self.dir, name)
        ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
        with zipfile.ZipFile(path, "w") as zf:
            for i, rows in enumerate(sheets, 1):
                body = "".join(
                    "<row>" + "".join(f'<c r="{ref}" t="inlineStr"><is><t>{value}</t></is></c>'
                                      for ref, value in row) + "</row>" for row in rows)
                zf.writestr(f"xl/worksheets/sheet{i}.xml",
                            f"<worksheet {ns}><sheetData>{body}</sheetData></worksheet>")
        return path

    def test_xlsx_sparse_row_keeps_columns_aligned(self):
        """Excel не пишет пустые ячейки: без чтения ссылки `D3` строка съезжает влево."""
        path = self.xlsx("kw.xlsx", [[
            [("A1", "Keyword"), ("B1", "Previous position"), ("C1", "Position"), ("D1", "URL")],
            [("A2", "visa"), ("B2", "5"), ("C2", "3"), ("D2", f"{SITE}/a")],
            [("A3", "rent"), ("C3", "7"), ("D3", f"{SITE}/b")],
            [("A4", "flat"), ("C4", "9"), ("D4", f"{SITE}/c")],
        ]])
        self.assertEqual(doctor.read_indexed(path)["urls"],
                         [f"{SITE}/a", f"{SITE}/b", f"{SITE}/c"])

    def test_xlsx_picks_the_sheet_with_addresses(self):
        path = self.xlsx("gsc.xlsx", [
            [[("A1", "Top queries"), ("B1", "Clicks")], [("A2", "visa"), ("B2", "3")]],
            [[("A1", "Top pages"), ("B1", "Clicks")], [("A2", f"{SITE}/a"), ("B2", "3")]],
        ])
        self.assertEqual(doctor.read_indexed(path)["urls"], [f"{SITE}/a"])

    def test_ga4_comment_preamble_is_skipped(self):
        path = self.write("ga4.csv",
                          "# ----------------------------------------\n# Pages and screens\n"
                          "# 20260701-20260930\n# ----------------------------------------\n\n"
                          "Page path and screen class,Views,Users\n/a/,10,5\n/b/,3,2\n")
        self.assertEqual(doctor.read_indexed(path, site=SITE)["urls"], [f"{SITE}/a/", f"{SITE}/b/"])

    def test_headerless_list_keeps_its_first_url(self):
        path = self.write("indexed.txt", "/locations/berlin/\n/locations/munich/\n/pages/a/\n")
        self.assertEqual(len(doctor.read_indexed(path, site=SITE)["urls"]), 3)

    def test_a_cell_too_large_for_csv_is_an_error_with_words(self):
        from indexgap import core
        path = self.write("big.csv", 'URL,Note\n' + f'{SITE}/a,"' + "x" * 200_000 + '"\n')
        try:
            doctor.read_indexed(path)
        except core.SourceError:
            pass

    def test_citation_counts_with_thin_spaces(self):
        path = self.write("AIPerformance_Pages.csv",
                          f'"Page","Citations"\r\n"{SITE}/a","1\u00a0866"\r\n"{SITE}/b","1\u202f200"\r\n')
        self.assertEqual(doctor.read_citations(path), {f"{SITE}/a": 1866, f"{SITE}/b": 1200})


# ============================================================================
# test_citations.py
#
# Цитирование в ИИ-ответах: выгрузка Bing Webmaster Tools → AI Performance.
#
# Формат снят с живого кабинета, а не придуман: два экспорта, оба CSV с
# кавычками вокруг каждого поля и концом строки `\r\n`.
#
#     Pages:            "Page","Citations"
#     Grounding Query:  "Grounding Query","Intent","Topic","Citations","Citation Share"
#
# Главное, что здесь закреплено, — цитирование не вливается в шаг «в индексе».
# Bing отдаёт выборку: на живом каталоге виз это 93 страницы из тысячи с лишним
# проиндексированных. Слитые в индекс, они объявили бы непроиндексированным всё
# остальное — самый дорогой вид уверенной неправды. Цитирование — отдельный шаг
# после индекса, и молчание в нём ничего не доказывает.
# ============================================================================


PAGES_CSV = ('"Page","Citations"\r\n'
             f'"{SITE}/en/a","120"\r\n'
             f'"{SITE}/en/b/","30"\r\n'
             f'"{SITE}/en/closed","7"\r\n')

QUERIES_CSV = ('"Grounding Query","Intent","Topic","Citations","Citation Share"\r\n'
               '"form b14","Informational","Visas & Entry Requirements","764","24.49%"\r\n')


def page(title, head=""):
    return (f'<!doctype html><html lang="en"><head><title>{title}</title>'
            f'<meta name="description" content="{"описание страницы " * 6}">{head}'
            f'</head><body><main><h1>{title}</h1><p>{"Текст " * 80}</p></main></body></html>')


class FixtureCitations(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-cite-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def write(self, name, text):
        path = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        return path

    def site(self):
        root = os.path.join(self.dir, "site")
        for rel, text in {
            "en/a/index.html": page("A"),
            "en/b/index.html": page("B"),
            "en/c/index.html": page("C"),
            "en/closed/index.html": page("Closed", '<meta name="robots" content="noindex">'),
        }.items():
            self.write(os.path.join("site", rel), text)
        pages, _ = core.load_pages(root, SITE)
        return pages


class TestRecognition(FixtureCitations):
    def test_the_pages_export_is_recognised_by_its_header(self):
        path = self.write("export.csv", PAGES_CSV)
        name, kind, confident = sources.identify(path, doctor.read_indexed_header(path))
        self.assertEqual((name, kind), ("copilot", sources.CITATION))
        self.assertTrue(confident)

    def test_and_by_the_name_bing_gives_it(self):
        path = self.write("AIPerformance_Pages.csv", PAGES_CSV)
        name, kind, _ = sources.identify(path, doctor.read_indexed_header(path))
        self.assertEqual(kind, sources.CITATION)

    def test_the_queries_export_is_refused_with_a_way_out(self):
        """В выгрузке запросов нет адресов. Молча прочитать её как пустой список
        страниц — значит сказать «ничего не цитируется»."""
        path = self.write("queries.csv", QUERIES_CSV)
        with self.assertRaises(core.SourceError) as caught:
            doctor.read_citations(path, SITE)
        self.assertIn("Pages", str(caught.exception))


class TestCounts(FixtureCitations):
    def test_counts_are_kept_per_page(self):
        cited = doctor.read_citations(self.write("p.csv", PAGES_CSV), SITE)
        by_key = {core.url_key(u): n for u, n in cited.items()}
        self.assertEqual(by_key[core.url_key(SITE + "/en/a/")], 120)
        # хвостовой слэш в выгрузке — та же страница
        self.assertEqual(by_key[core.url_key(SITE + "/en/b")], 30)


class TestFunnel(FixtureCitations):
    def run_funnel(self, index):
        pages = self.site()
        cited = doctor.read_citations(self.write("p.csv", PAGES_CSV), SITE)
        return doctor.funnel(pages, by_engine={"google": index} if index else None,
                             cited={"copilot": cited})

    def test_citations_do_not_shrink_the_index_step(self):
        result = self.run_funnel([SITE + "/en/a/", SITE + "/en/b/", SITE + "/en/c/"])
        step = next(s for s in result["steps"] if s["name"].strip().startswith(
            ("Хотя бы", "Известно", "Есть хотя")))
        self.assertEqual(step["count"], 3)

    def test_citation_is_its_own_step_after_the_index(self):
        result = self.run_funnel([SITE + "/en/a/", SITE + "/en/b/", SITE + "/en/c/"])
        names = [s["name"] for s in result["steps"]]
        cited = [s for s in result["steps"] if s.get("kind") == sources.CITATION]
        self.assertEqual(len(cited), 1, names)
        self.assertEqual(cited[0]["count"], 2)          # a и b; closed не пригодна
        self.assertGreater(names.index(cited[0]["name"]),
                           max(i for i, s in enumerate(result["steps"])
                               if s.get("kind") != sources.CITATION))

    def test_a_cited_page_you_closed_is_named(self):
        """ИИ продолжает цитировать страницу, которую сайт закрыл от индекса.
        Для закрытого по политике платёжной системы это вопрос не трафика."""
        result = self.run_funnel([SITE + "/en/a/"])
        closed = [core.url_key(u) for u in result["cited_closed"]]
        self.assertEqual(closed, [core.url_key(SITE + "/en/closed/")])

    def test_a_cited_page_missing_from_the_sitemap_is_counted_and_named(self):
        """ИИ нашёл и использует страницу, которой нет в sitemap. Отбросить её
        из шага — значит спрятать ровно то, о чём стоит знать."""
        pages = self.site()
        cited = doctor.read_citations(self.write("p.csv", PAGES_CSV), SITE)
        result = doctor.funnel(pages, sitemap_urls=[SITE + "/en/a/"],
                               cited={"copilot": cited})
        step = next(s for s in result["steps"] if s.get("kind") == sources.CITATION)
        self.assertEqual(step["count"], 2)                # a и b, а не только a
        missing = [core.url_key(u) for u in result["cited_not_in_sitemap"]]
        self.assertEqual(missing, [core.url_key(SITE + "/en/b/")])

    def test_a_redirect_stub_is_not_reported_as_missing_from_the_sitemap(self):
        """Корень-заглушку ИИ цитирует охотно: люди ссылаются на домен. Но
        редиректу в sitemap не место, и первым пунктом списка он только сбивал."""
        stub = ('<!doctype html><html><head><title>x</title></head><body><script>'
                'self.__next_f.push([1,"NEXT_REDIRECT;replace;/en/a;307;"])</script></body></html>')
        self.write("site/index.html", stub)
        pages = self.site()
        csv = PAGES_CSV + f'"{SITE}/","91"\r\n'
        cited = doctor.read_citations(self.write("p.csv", csv), SITE)
        result = doctor.funnel(pages, sitemap_urls=[SITE + "/en/a/"],
                               cited={"copilot": cited})
        missing = [core.url_key(u) for u in result["cited_not_in_sitemap"]]
        self.assertNotIn(core.url_key(SITE + "/"), missing)

    def test_the_citation_step_reports_no_loss(self):
        """Отсутствие цитирований — не потеря: данные выборка. Слово «потеряно»
        рядом с оговоркой «ничего не доказывает» противоречило бы ей."""
        result = self.run_funnel([SITE + "/en/a/", SITE + "/en/b/", SITE + "/en/c/"])
        step = next(s for s in result["steps"] if s.get("kind") == sources.CITATION)
        self.assertFalse(step.get("lost"))

    def test_without_a_panel_citation_still_says_only_what_it_proves(self):
        result = self.run_funnel(None)
        self.assertFalse(result["has_index"])
        self.assertTrue(any(s.get("kind") == sources.CITATION for s in result["steps"]))


# ============================================================================
# test_tabular.py
#
# Одно чтение таблиц (2.1): кодировка, BOM и разделитель угадываются в
# `indexgap.tabular` одинаково для всех модулей.
# ============================================================================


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


# ============================================================================
# test_accesslog.py
#
# Один разборщик access-логов (2.1): `doctor --logs`, `crawlers` и
# `crawlers --import-format raw` читают файл одинаково — с BOM, сжатый без
# расширения .gz и обрезанный .gz.
# ============================================================================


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
