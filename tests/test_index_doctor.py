# -*- coding: utf-8 -*-
"""
`doctor`: выгрузки индекса, логи, воронка, разделы и страницы у первой страницы выдачи.

Собрано из:
- test_125_doctor.py — 1.25: doctor — входные данные, которые читались не так, как написаны.
- test_129_g18.py — 1.29 (g18): doctor — выгрузки индекса и логи серверов.
- test_doctor_battery.py — `doctor` под враждебной батареей: десять находок.
- test_review_doctor.py — `doctor`: находки ревью десяти агентов перед публичным запуском.
- test_funnel_gaps.py — Два пробела воронки, найденные прогоном по живому сайту сообщества с выгрузкой Search Console.
- test_near_page_one.py — Страницы у первой страницы выдачи — самый дешёвый рост.
- test_segments.py — Разрывы индексации по разделам — то, ради чего пакет называется IndexGap.
- test_live_verify.py — `doctor --live`: что из «поисковик знает, а на сайте нет» ещё требует действий.
"""

import contextlib
import gzip
import io
import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

import language  # noqa: F401  — закрепляет русский язык вывода
from helpers import page

from indexgap import cli, core, crawlers, doctor, aeo, report, sources, checks


# ============================================================================
# test_125_doctor.py
#
# 1.25: doctor — входные данные, которые читались не так, как написаны.
#
# * «Indexed: No», «Non-indexed», «De-indexed» засчитывались в индекс;
# * раздел вне «главного» пропадал из разбивки по разделам;
# * --baseline без --indexed объявлял, что всё вернулось в индекс;
# * при --site с префиксом путь из выгрузки и из лога удваивал префикс;
# * точка в имени раздела (`/rent/st.louis/`) считалась расширением файла;
# * хост из JSON-лога (staging) терялся, если задан --site;
# * столбец «Status: OK» побеждал «Coverage»;
# * архив «Indexed, though blocked by robots.txt» читался как не в индексе;
# * статус под `response.status` не читался, и об этом никто не говорил;
# * 301 и HEAD засчитывались как «бот открыл страницу»;
# * процитированный поддомен печатался ключом и назывался удалённой страницей;
# * сводка «Индексация — google: N» считала написания адреса, а не страницы.
# ============================================================================


SITE = "https://demo.example"
SEARCH_UA = ("Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; "
             "OAI-SearchBot/1.0; +https://openai.com/searchbot")


def combined(path, status=200, method="GET", ua=SEARCH_UA):
    return (f'203.0.113.7 - - [02/Nov/2026:10:00:00 +0000] "{method} {path} HTTP/1.1" '
            f'{status} 512 "-" "{ua}"')


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-125-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def path(self, name):
        return os.path.join(self.dir, name)

    def write(self, name, text):
        with open(self.path(name), "w", encoding="utf-8") as fh:
            fh.write(text)
        return self.path(name)

    def site(self, slugs, base=SITE):
        root = self.path("site")
        for slug in slugs:
            d = os.path.join(root, *slug.strip("/").split("/"))
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as fh:
                fh.write(page(slug))
        with open(os.path.join(root, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(page("главная"))
        pages, _ = core.load_pages(root, base)
        return pages


class TestNegatedStatus(unittest.TestCase):
    def test_no_false_and_non_are_not_indexed(self):
        for status in ("Indexed: No", "Indexed? No", "Indexed (No)", "Indexed: false",
                       "Non-indexed", "De-indexed", "В поиске нет", "Нет в индексе"):
            self.assertFalse(doctor._is_indexed_status(status), status)

    def test_real_indexed_verdicts_stay_indexed(self):
        for status in ("Submitted and indexed", "Indexed, not submitted in sitemap",
                       "Indexed, though blocked by robots.txt", "Indexed: Yes",
                       "Indexed (no issues)", "URL is on Google", "Page indexed without content",
                       "Проиндексирована"):
            self.assertTrue(doctor._is_indexed_status(status), status)


class TestColumnsAndZips(Case):
    def test_coverage_column_wins_over_http_status(self):
        path = self.write("crawl.csv", "Address,Status Code,Status,Coverage\n"
                          f"{SITE}/a/,200,OK,Submitted and indexed\n"
                          f"{SITE}/b/,200,OK,Crawled - currently not indexed\n")
        got = doctor.read_indexed(path, SITE, index_status=True)
        self.assertEqual(got["urls"], [f"{SITE}/a/"])
        self.assertEqual(list(got["excluded"]), [f"{SITE}/b/"])

    def test_http_only_status_column_is_not_an_index_verdict(self):
        path = self.write("crawl.csv", f"Address,Status\n{SITE}/a/,OK\n{SITE}/b/,OK\n")
        got = doctor.read_indexed(path, SITE, index_status=True)
        self.assertEqual(got["urls"], [f"{SITE}/a/", f"{SITE}/b/"])

    def test_zip_of_indexed_issue_counts_as_indexed(self):
        path = self.path("demo.example-Coverage-Drilldown-2026-11-10.zip")
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("Table.csv", f"URL,Last crawled\n{SITE}/a/,2026-11-01\n"
                                          f"{SITE}/b/,2026-11-01\n")
            archive.writestr("Metadata.csv", "Property,Value\n"
                                             "Issue,\"Indexed, though blocked by robots.txt\"\n")
        got = doctor.read_sources([f"google={path}"], SITE)
        self.assertEqual(got["by_engine"]["google"], {f"{SITE}/a/", f"{SITE}/b/"})
        self.assertEqual(got["excluded"], {})

    def test_zip_of_not_indexed_issue_is_still_excluded(self):
        path = self.path("demo.example-Coverage-Drilldown-2026-11-10.zip")
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("Table.csv", f"URL,Last crawled\n{SITE}/a/,2026-11-01\n")
            archive.writestr("Metadata.csv", "Property,Value\n"
                                             "Issue,Crawled - currently not indexed\n")
        got = doctor.read_sources([f"google={path}"], SITE)
        self.assertNotIn("google", got["by_engine"])
        self.assertIn("google", got["excluded"])


class TestPathPrefix(Case):
    def test_root_relative_export_is_joined_to_the_host(self):
        path = self.write("ga4.csv", "Page path,Views\n/en/rent/berlin/,10\n/en/,4\n")
        got = doctor.read_indexed(path, SITE + "/en")
        self.assertEqual(got["urls"], [f"{SITE}/en/rent/berlin/", f"{SITE}/en/"])

    def test_root_relative_log_path_is_joined_to_the_host(self):
        path = self.write("access.log", combined("/en/rent/berlin/") + "\n")
        logs = crawlers.read_logs([path], SITE + "/en")
        self.assertEqual(logs["events"][0][6], f"{SITE}/en/rent/berlin/")


class TestLogs(Case):
    def test_dot_in_a_section_name_is_a_page(self):
        self.assertTrue(crawlers._is_page("/rent/st.louis/"))
        self.assertFalse(crawlers._is_page("/app.js"))
        pages = self.site(["rent/st.louis", "rent/berlin"])
        logs = crawlers.read_logs([self.write("a.log", combined("/rent/st.louis/") + "\n")], SITE)
        cov = crawlers.coverage(pages, logs)
        self.assertIn(f"{SITE}/rent/st.louis/", cov["fetched"][crawlers.AI_SEARCH])

    def test_json_host_of_another_site_is_not_production(self):
        pages = self.site(["rent/berlin"])
        line = json.dumps({"ClientRequestURI": "/rent/berlin/",
                           "ClientRequestHost": "staging.demo.example",
                           "ClientRequestUserAgent": SEARCH_UA, "EdgeResponseStatus": 200})
        logs = crawlers.read_logs([self.write("a.jsonl", line + "\n")], SITE)
        self.assertEqual(crawlers.coverage(pages, logs)["fetched"][crawlers.AI_SEARCH], [])

    def test_json_host_of_this_site_still_counts(self):
        pages = self.site(["rent/berlin"])
        lines = [json.dumps({"ClientRequestURI": "/rent/berlin/", "ClientRequestHost": host,
                             "ClientRequestUserAgent": SEARCH_UA, "EdgeResponseStatus": 200})
                 for host in ("www.demo.example", "localhost:3000")]
        logs = crawlers.read_logs([self.write("a.jsonl", "\n".join(lines) + "\n")], SITE)
        self.assertEqual(crawlers.coverage(pages, logs)["fetched"][crawlers.AI_SEARCH],
                         [f"{SITE}/rent/berlin/"])

    def test_status_under_response_is_read(self):
        hit = crawlers.parse_line(json.dumps({
            "request": {"path": "/rent/berlin/", "userAgent": SEARCH_UA},
            "response": {"status": 200}}))
        self.assertEqual((hit["target"], hit["status"]), ("/rent/berlin/", 200))

    def test_missing_status_is_said_out_loud(self):
        pages = self.site(["rent/berlin"])
        line = json.dumps({"path": "/rent/berlin/", "userAgent": SEARCH_UA,
                           "outcome": {"code": 200}})
        cov = crawlers.coverage(pages, crawlers.read_logs([self.write("a.jsonl", line + "\n")], SITE))
        self.assertEqual(cov["fetched"][crawlers.AI_SEARCH], [])
        self.assertTrue(any("не нашёлся код ответа" in n for n in cov["notes"]), cov["notes"])

    def test_redirect_and_head_are_not_an_opened_page(self):
        pages = self.site(["rent/berlin", "rent/munich", "rent/hamburg"])
        path = self.write("a.log", "\n".join([
            combined("/rent/munich/", 301),
            combined("/rent/hamburg/", 200, "HEAD"),
            # Слэш-вариант: редирект, а затем сама страница — открыта, не ошибка.
            combined("/rent/berlin", 301), combined("/rent/berlin/", 200)]) + "\n")
        cov = crawlers.coverage(pages, crawlers.read_logs([path], SITE))
        self.assertEqual(cov["fetched"][crawlers.AI_SEARCH], [f"{SITE}/rent/berlin/"])
        self.assertEqual([e["url"] for e in cov["errors"]], [f"{SITE}/rent/munich/"])
        self.assertEqual(cov["bots"][0]["errors"], 1)

    def test_not_modified_is_an_opened_page(self):
        pages = self.site(["rent/berlin"])
        path = self.write("a.log", combined("/rent/berlin/", 304) + "\n")
        cov = crawlers.coverage(pages, crawlers.read_logs([path], SITE))
        self.assertEqual(cov["fetched"][crawlers.AI_SEARCH], [f"{SITE}/rent/berlin/"])


class TestSections(unittest.TestCase):
    def test_small_section_beside_a_dominant_one_is_shown(self):
        urls = [f"{SITE}/rent/city{i:02d}/" for i in range(28)]
        urls += [f"{SITE}/buy/city{i:02d}/" for i in range(5)] + [f"{SITE}/"]
        publishable = {core.url_key(u): u for u in urls}
        lost = {core.url_key(u) for u in urls if "/buy/" in u}

        def stats(keys):
            return {"pages": len(keys), "reached": len(keys - lost)}

        got = doctor.section_gaps(publishable, stats)
        self.assertIn("/buy/", [r["segment"] for r in got["rows"]])
        self.assertEqual([h["segment"] for h in got["highlighted"]], ["/buy/"])
        # Каждая страница сайта — в одной из строк верхнего уровня.
        self.assertEqual(sum(r["pages"] for r in got["rows"] if r["depth"] <= 1), 34)

    def test_descent_into_a_real_subsection_still_happens(self):
        urls = [f"{SITE}/blog/{y}/post{i}/" for y in (2024, 2025) for i in range(10)]
        publishable = {core.url_key(u): u for u in urls}
        got = doctor.section_gaps(publishable, lambda keys: {"pages": len(keys),
                                                             "reached": len(keys)})
        self.assertEqual(got["base"], "/blog/")


class TestBaseline(unittest.TestCase):
    def run_of(self, has_index, not_indexed):
        return {"site": SITE, "funnel": {"has_index": has_index, "has_sitemap": True,
                                         "not_indexed": not_indexed,
                                         "missing_from_sitemap": [], "steps": []},
                "segments": {"rows": [{"segment": "/buy/", "lost": len(not_indexed)}],
                             "highlighted": [{"segment": "/buy/"}] if not_indexed else []}}

    def test_run_without_index_does_not_report_recovery(self):
        before = self.run_of(True, [f"{SITE}/buy/a/", f"{SITE}/buy/b/"])
        trend = doctor.compare_runs(self.run_of(False, []), before)
        self.assertEqual(trend["recovered"], [])
        self.assertEqual(trend["segments"]["closed_gaps"], [])
        self.assertEqual(trend["not_compared"], ["index"])

    def test_both_runs_with_index_still_compare(self):
        before = self.run_of(True, [f"{SITE}/buy/a/", f"{SITE}/buy/b/"])
        trend = doctor.compare_runs(self.run_of(True, [f"{SITE}/buy/a/"]), before)
        self.assertEqual(trend["recovered"], [f"{SITE}/buy/b/"])
        self.assertEqual(trend["not_compared"], [])


class TestCitedAndCounts(Case):
    def test_cited_subdomain_is_another_host_printed_as_cited(self):
        pages = self.site(["rent/berlin"])
        result = doctor.funnel(pages, cited={"cite": {f"{SITE}/rent/berlin/": 3,
                                                      "https://blog.demo.example/post/": 1,
                                                      f"{SITE}/rent/gone/": 1}})
        self.assertEqual(result["cited_other_hosts"], ["https://blog.demo.example/post/"])
        self.assertEqual(result["cited_unknown"], [f"{SITE}/rent/gone/"])
        self.assertIn(("https://blog.demo.example/post/", 1), result["cited_top"])

    def test_source_summary_counts_pages_not_spellings(self):
        self.assertEqual(doctor.count_pages([
            f"{SITE}/rent/berlin/", f"{SITE}/rent/berlin",
            "http://www.demo.example/rent/berlin/index.html",
            f"{SITE}/rent/berlin/?utm_source=x", f"{SITE}/rent/munich/",
            f"{SITE}/list/?page=2"]), 3)

    def test_console_summary_uses_page_count(self):
        path = self.write("idx.csv", "URL\n" + "\n".join([
            f"{SITE}/rent/berlin/", f"{SITE}/rent/berlin", f"{SITE}/rent/munich/"]) + "\n")
        args = mock.Mock(indexed=[f"google={path}"], gsc=None, site=SITE)
        out = io.StringIO()
        with mock.patch.object(sys, "stdout", out):
            cli._collect_indexed(args)
        self.assertIn("google: 2", out.getvalue())


# ============================================================================
# test_129_g18.py
#
# 1.29 (g18): doctor — выгрузки индекса и логи серверов.
#
# * xlsx «одной причины» из Search Console: лист Metadata с Issue не читался;
# * столбец статуса под `coverageState`, `coverage_state`, `Coverage Status`;
# * «Not yet indexed», «Never indexed», «Indexed — No», неразрывный пробел;
# * `sep=;` и строка-заголовок отчёта над таблицей ломали чтение CSV;
# * «200 OK» в столбце Status — ответ сервера, а не вердикт индекса;
# * безымянный архив причины GSC читался как простой список;
# * Issue на нидерландском, китайском, турецком, корейском;
# * немецкие вердикты «Gesendet und indexiert», «Indexiert, obwohl…»;
# * показы и позиция на чешском, финском, венгерском, греческом, румынском;
# * логи: `/rent/st.louis` без слэша, 403 после одного 200, битый .gz,
#   1e400 и глубокий JSON, форматы GCP / Caddy / nginx escape=json,
#   `"status": "info"`, robots.txt сайта против логов, 5xx на robots.txt,
#   Amazonbot, ошибки ботов в HTML-отчёте, Apache vhost_combined.
# ============================================================================


SEARCH_UA_G18 = "Mozilla/5.0 (compatible; OAI-SearchBot/1.3; +https://openai.com/searchbot)"
USER_UA = "Mozilla/5.0 (compatible; ChatGPT-User/1.0; +https://openai.com/bot)"
URLS = [f"{SITE}/", f"{SITE}/about/", f"{SITE}/rent/berlin/", f"{SITE}/rent/munich/"]


def combined_g18(path, status=200, ua=SEARCH_UA_G18, prefix=""):
    return (f'{prefix}203.0.113.7 - - [02/Nov/2026:10:00:00 +0000] "GET {path} HTTP/1.1" '
            f'{status} 512 "-" "{ua}"')


def xlsx(path, sheets):
    with zipfile.ZipFile(path, "w") as book:
        book.writestr("[Content_Types].xml", "<Types/>")
        book.writestr("xl/workbook.xml", "<workbook/>")
        for i, rows in enumerate(sheets, 1):
            xml = ['<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   '<sheetData>']
            for r, row in enumerate(rows, 1):
                xml.append(f'<row r="{r}">')
                for c, value in enumerate(row):
                    xml.append(f'<c r="{chr(65 + c)}{r}" t="inlineStr"><is><t>{value}</t></is></c>')
                xml.append("</row>")
            xml.append("</sheetData></worksheet>")
            book.writestr(f"xl/worksheets/sheet{i}.xml", "".join(xml))


class CaseG18(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-129-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def path(self, name):
        return os.path.join(self.dir, name)

    def write(self, name, text):
        with open(self.path(name), "w", encoding="utf-8") as fh:
            fh.write(text)
        return self.path(name)

    def drilldown(self, name, key, issue):
        path = self.path(name)
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("Table.csv", "URL,Last crawled\n"
                             + "".join(f"{u},2026-11-01\n" for u in URLS))
            archive.writestr("Metadata.csv", f"Property,Value\n{key},{issue}\n")
        return path

    def site(self, slugs):
        root = self.path("site")
        for slug in slugs:
            d = os.path.join(root, *slug.strip("/").split("/"))
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as fh:
                fh.write(page(slug))
        with open(os.path.join(root, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(page("главная"))
        pages, _ = core.load_pages(root, SITE)
        return pages

    def indexed(self, name, text):
        return doctor.read_indexed(self.write(name, text), SITE, index_status=True)["urls"]


class TestIndexExports(CaseG18):
    def test_xlsx_metadata_issue_excludes_the_pages(self):
        path = self.path("gsc.xlsx")
        xlsx(path, [[["URL", "Last crawled"]] + [[u, "2026-11-01"] for u in URLS],
                    [["Property", "Value"], ["Issue", "Crawled - currently not indexed"]]])
        got = doctor.read_sources([f"google={path}"], SITE)
        self.assertNotIn("google", got["by_engine"])
        self.assertEqual(len(got["excluded"]["google"]), 4)

    def test_xlsx_without_issue_stays_indexed(self):
        path = self.path("gsc.xlsx")
        xlsx(path, [[["URL", "Clicks"]] + [[u, "3"] for u in URLS]])
        self.assertEqual(len(doctor.read_sources([f"google={path}"], SITE)["by_engine"]["google"]), 4)

    def test_status_header_spellings(self):
        for header in ("coverageState", "coverage_state", "Coverage Status", "Abdeckung"):
            got = self.indexed("a.csv", f"URL,{header}\n{URLS[0]},Submitted and indexed\n"
                                        f"{URLS[1]},Crawled - currently not indexed\n")
            self.assertEqual(got, [URLS[0]], header)

    def test_api_json_coverage_state(self):
        rows = [{"url": URLS[0], "coverageState": "Submitted and indexed"},
                {"url": URLS[1], "coverageState": "URL is unknown to Google"}]
        self.assertEqual(self.indexed("api.json", json.dumps(rows)), [URLS[0]])

    def test_negated_phrasings_are_not_indexed(self):
        for status in ("Not yet indexed", "Never indexed", "No longer indexed",
                       "Indexed — No", "Indexed – no", "Indexed / No", "Not\xa0indexed",
                       "Crawled\xa0-\xa0currently\xa0not\xa0indexed"):
            self.assertFalse(doctor._is_indexed_status(status), status)
        for status in ("Indexed", "Indexed, no issues", "Indexed - not submitted in sitemap",
                       "Submitted and indexed", "Indexed: Yes"):
            self.assertTrue(doctor._is_indexed_status(status), status)

    def test_excel_sep_line(self):
        got = self.indexed("sep.csv", f"sep=;\nURL;Coverage\n{URLS[0]};Submitted and indexed\n"
                                      f"{URLS[1]};Crawled - currently not indexed\n")
        self.assertEqual(got, [URLS[0]])

    def test_title_line_above_the_table(self):
        got = self.indexed("pre.csv", f"Pages report\n\nURL,Coverage\n{URLS[0]},Submitted and indexed\n"
                                      f"{URLS[1]},Crawled - currently not indexed\n")
        self.assertEqual(got, [URLS[0]])

    def test_list_with_header_and_comma_in_url_is_still_a_list(self):
        rows = sources._rows_from_text(f"URL\n{SITE}/a/?x=1,2\n{SITE}/b/\n")
        self.assertEqual(rows, [["URL"], [f"{SITE}/a/?x=1,2"], [f"{SITE}/b/"]])

    def test_http_code_with_reason_is_not_an_index_verdict(self):
        got = self.indexed("s.csv", f"URL,Status\n{URLS[0]},200 OK\n{URLS[1]},301 Moved Permanently\n")
        self.assertEqual(got, URLS[:2])

    def test_unlabelled_drilldown_zip_is_google(self):
        path = self.drilldown("demo.example-Coverage-Drilldown-2026-11-10.zip",
                              "Issue", "Crawled - currently not indexed")
        got = doctor.read_sources([path], SITE)
        self.assertEqual(got["unlabeled"], [])
        self.assertEqual(got["by_source"], {})
        self.assertEqual(len(got["excluded"]["google"]), 4)

    def test_localized_issue_keys(self):
        for key, issue in (("Probleem", "Gecrawld - momenteel niet geïndexeerd"),
                           ("问题", "已抓取 - 尚未编入索引"),
                           ("Sorun", "Tarandı - şu anda dizine eklenmedi"),
                           ("문제", "크롤링됨 - 현재 색인이 생성되지 않음")):
            got = doctor.read_sources([f"google={self.drilldown('x.zip', key, issue)}"], SITE)
            self.assertNotIn("google", got["by_engine"], key)

    def test_localized_indexed_issue_stays_indexed(self):
        for key, issue in (("Problem", "Indexiert, obwohl durch robots.txt-Datei blockiert"),
                           ("Probleem", "Geïndexeerd, hoewel geblokkeerd door robots.txt"),
                           ("Sorun", "robots.txt tarafından engellenmiş olsa da dizine eklendi")):
            got = doctor.read_sources([f"google={self.drilldown('x.zip', key, issue)}"], SITE)
            self.assertEqual(len(got["by_engine"]["google"]), 4, key)

    def test_german_status_column(self):
        got = self.indexed("de.csv", f"URL,Status\n{URLS[0]},Gesendet und indexiert\n"
                                     f"{URLS[1]},Indexiert und nicht in Sitemap gesendet\n"
                                     f"{URLS[2]},Gecrawlt – zurzeit nicht indexiert\n")
        self.assertEqual(got, URLS[:2])

    def test_performance_headers_in_more_languages(self):
        pages = self.site(["rent/berlin"])
        for header in ("Nejčastější stránky,Kliknutí,Zobrazení,CTR,Pozice",
                       "Suosituimmat sivut,Klikkaukset,Näyttökerrat,CTR,Sijainti",
                       "Leggyakoribb oldalak,Kattintások,Megjelenések,CTR,Pozíció",
                       "Κορυφαίες σελίδες,Κλικ,Εμφανίσεις,CTR,Θέση",
                       "Populære sider,Klik,Visninger,CTR,Placering",
                       "Pagini principale,Clicuri,Afișări,CTR,Poziție"):
            path = self.write("perf.csv", header + f'\n{SITE}/rent/berlin/,3,500,"0,6%","12,3"\n')
            got = doctor.near_page_one([f"google={path}"], pages, SITE)
            self.assertEqual([r["position"] for r in got], [12.3], header)


class TestLogsG18(CaseG18):
    def logs(self, lines, name="a.log"):
        return crawlers.read_logs([self.write(name, "\n".join(lines) + "\n")], SITE)

    def test_dotted_slug_without_slash_is_a_page(self):
        self.assertTrue(crawlers._is_page("/rent/st.louis"))
        self.assertTrue(crawlers._is_page("/docs/v1.2"))
        self.assertFalse(crawlers._is_page("/static/app.css"))
        pages = self.site(["rent/st.louis"])
        cov = crawlers.coverage(pages, self.logs([combined_g18("/rent/st.louis", 200, USER_UA)]))
        self.assertEqual(cov["fetched"][crawlers.AI_USER], [f"{SITE}/rent/st.louis/"])

    def test_403s_after_one_200_are_listed(self):
        pages = self.site(["rent/berlin", "rent/munich"])
        cov = crawlers.coverage(pages, self.logs(
            [combined_g18("/rent/berlin/")] + [combined_g18("/rent/berlin/", 403)] * 5
            + [combined_g18("/rent/munich/", 403), combined_g18("/rent/munich/")]))
        self.assertEqual([e["url"] for e in cov["errors"]], [f"{SITE}/rent/berlin/"])
        self.assertEqual(cov["bots"][0]["errors"], 1)

    def test_truncated_gzip(self):
        good = self.path("good.log.gz")
        with gzip.open(good, "wt", encoding="utf-8") as fh:
            for i in range(400):
                fh.write(combined_g18(f"/rent/x{i}/") + "\n")
        with open(good, "rb") as fh:
            data = fh.read()
        trunc = self.path("trunc.log.gz")
        with open(trunc, "wb") as fh:
            fh.write(data[:len(data) // 2])
        logs = crawlers.read_logs([trunc], SITE)
        self.assertTrue(logs["broken"])
        cov = crawlers.coverage(self.site(["rent/x1"]), logs)
        self.assertTrue(any("обрезан" in n for n in cov["notes"]), cov["notes"])
        with open(trunc, "wb") as fh:
            fh.write(data[:30])
        with self.assertRaises(core.SourceError) as ctx:
            crawlers.read_logs([trunc], SITE)
        self.assertIn("trunc.log.gz", str(ctx.exception))
        plain = self.write("plain.log.gz", combined_g18("/a/") + "\n")
        with self.assertRaises(core.SourceError) as ctx:
            crawlers.read_logs([plain], SITE)
        self.assertIn("plain.log.gz", str(ctx.exception))

    def test_malformed_json_lines_are_skipped(self):
        self.assertEqual(crawlers.parse_line('{"path":"/a/","status":1e400,"ua":"x"}')["status"], 0)
        self.assertEqual(crawlers.parse_line("{" + '"a":' + "[" * 100000), {})

    def test_more_json_formats(self):
        gcp = {"httpRequest": {"requestMethod": "GET", "requestUrl": f"{SITE}/rent/berlin/",
                               "status": 403, "userAgent": SEARCH_UA_G18, "remoteIp": "203.0.113.7"}}
        caddy = {"level": "info", "request": {"remote_ip": "203.0.113.7", "method": "GET",
                                              "host": "demo.example", "uri": "/rent/berlin/",
                                              "headers": {"User-Agent": [SEARCH_UA_G18]}},
                 "status": 403}
        nginx = {"remote_addr": "203.0.113.7", "request": "GET /rent/berlin/ HTTP/1.1",
                 "status": "403", "http_user_agent": SEARCH_UA_G18}
        for record in (gcp, caddy, nginx):
            hit = crawlers.parse_line(json.dumps(record))
            self.assertEqual((hit["status"], hit["ua"], hit["ip"]), (403, SEARCH_UA_G18, "203.0.113.7"))
            self.assertTrue(hit["target"].endswith("/rent/berlin/"))

    def test_log_level_status_does_not_hide_http_status(self):
        hit = crawlers.parse_line(json.dumps({"status": "info", "http": {
            "url": "/rent/berlin/", "method": "GET", "status_code": 403, "user_agent": SEARCH_UA_G18}}))
        self.assertEqual(hit["status"], 403)

    def test_robots_closed_bot(self):
        pages = self.site(["rent/berlin"])
        robots = aeo.read_robots(self.write("robots.txt", "User-agent: *\nAllow: /\n\n"
                                                          "User-agent: OAI-SearchBot\nDisallow: /\n"))
        cov = crawlers.coverage(pages, self.logs([combined_g18("/rent/berlin/", 403)] * 6), robots=robots)
        self.assertFalse(any("хотя robots.txt" in n for n in cov["notes"]), cov["notes"])
        self.assertTrue(any("закрыты дважды" in n for n in cov["notes"]), cov["notes"])
        cov = crawlers.coverage(pages, self.logs([combined_g18("/rent/berlin/")]), robots=robots)
        self.assertTrue(any("подделан" in n for n in cov["notes"]), cov["notes"])
        open_robots = aeo.read_robots(self.write("robots.txt", "User-agent: *\nAllow: /\n"))
        cov = crawlers.coverage(pages, self.logs([combined_g18("/rent/berlin/", 403)] * 6),
                                robots=open_robots)
        self.assertTrue(any("хотя robots.txt" in n for n in cov["notes"]), cov["notes"])
        self.assertFalse(any("подделан" in n for n in cov["notes"]), cov["notes"])

    def test_robots_txt_5xx_is_reported(self):
        pages = self.site(["rent/berlin"])
        cov = crawlers.coverage(pages, self.logs([combined_g18("/robots.txt", 503)] * 3
                                                 + [combined_g18("/rent/berlin/")]))
        self.assertTrue(any("503" in n for n in cov["notes"]), cov["notes"])
        cov = crawlers.coverage(pages, self.logs([combined_g18("/robots.txt", 200)] * 3
                                                 + [combined_g18("/rent/berlin/")]))
        self.assertFalse(any("5xx" in n for n in cov["notes"]), cov["notes"])

    def test_amazonbot_is_not_ai_search(self):
        self.assertEqual(crawlers.identify("Mozilla/5.0 (compatible; Amazonbot/0.1)")[2],
                         crawlers.TRAINING)
        pages = self.site(["rent/berlin"])
        cov = crawlers.coverage(pages, self.logs(
            [combined_g18("/rent/berlin/", ua="Mozilla/5.0 (compatible; Amazonbot/0.1)")]))
        self.assertEqual(cov["ai_fetched_count"], 0)
        self.assertTrue(any("нет ни одного бота ИИ-поиска" in n for n in cov["notes"]))

    def test_html_report_lists_bot_errors(self):
        pages = self.site(["rent/berlin"])
        cov = crawlers.coverage(pages, self.logs([combined_g18("/rent/berlin/", 403, USER_UA)]))
        html = report._crawlers_html(cov)
        self.assertIn(f"{SITE}/rent/berlin/", html)
        self.assertIn("403", html)

    def test_vhost_combined(self):
        hit = crawlers.parse_line(combined_g18("/rent/berlin/", 403, prefix="staging.demo.example:443 "))
        self.assertEqual((hit["target"], hit["status"], hit["host"], hit["ip"]),
                         ("/rent/berlin/", 403, "staging.demo.example", "203.0.113.7"))
        self.assertEqual(crawlers.parse_line(combined_g18("/a/"))["host"], "")
        ipv6 = combined_g18("/a/").replace("203.0.113.7", "2001:db8::1")
        self.assertEqual(crawlers.parse_line(ipv6)["ip"], "2001:db8::1")


# ============================================================================
# test_doctor_battery.py
#
# `doctor` под враждебной батареей: десять находок.
#
# Выгрузка показов рядом с настоящими списками индекса читалась как индекс
# Google, и страницы без показов объявлялись «нет только в Google». Список
# «у первой страницы выдачи» не узнавал заголовков половины языков панели,
# брал «Среднюю позицию показа» за показы, читал `3,000` как три, советовал
# дорабатывать закрытые страницы, смешивал Bing с Google без подписи и не
# складывал строки одной страницы. В консоль попадали ключи вместо адресов,
# тонкие страницы всё ещё советовали убрать из индекса, а у причин и способа
# поиска дублей в JSON не было стабильных кодов.
# ============================================================================


SITE_DOCTORBATTERY = "https://example.com"


class Fixture(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-battery-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def write(self, name, text):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def site(self, names="abcde", closed=(), words=300):
        root = os.path.join(self.dir, "site")
        for name in names:
            os.makedirs(os.path.join(root, name), exist_ok=True)
            links = "".join(f'<a href="/{o}/">{o}</a>' for o in names if o != name)
            robots = '<meta name="robots" content="noindex">' if name in closed else ""
            with open(os.path.join(root, name, "index.html"), "w", encoding="utf-8") as fh:
                fh.write(f"<html><head><title>Страница {name} сайта</title>{robots}</head>"
                         f"<body><main><h1>{name}</h1><p>{'слово ' * words}</p>{links}"
                         "</main></body></html>")
        return root

    def pages(self, **kwargs):
        return core.load_pages(self.site(**kwargs), SITE_DOCTORBATTERY)[0]

    def near(self, csv_text, pages=None, label="google", notes=None):
        path = self.write(f"{label}-perf.csv", csv_text)
        return doctor.near_page_one([f"{label}={path}"], pages or self.pages(), SITE_DOCTORBATTERY,
                                    notes=notes)


PERFORMANCE = ("Top pages,Clicks,Impressions,CTR,Position\n"
               f"{SITE_DOCTORBATTERY}/a/,3,40,7.5%,8\n")


class TestPerformanceExportIsNeverAnIndexList(Fixture):
    """Показы рядом со списками Bing и Яндекса — всё ещё показы."""

    def sources(self):
        google = self.write("google.csv", PERFORMANCE)
        bing = self.write("bing.csv", f"URL\n{SITE_DOCTORBATTERY}/a/\n{SITE_DOCTORBATTERY}/b/\n{SITE_DOCTORBATTERY}/c/\n")
        yandex = self.write("yandex.csv", f"URL\n{SITE_DOCTORBATTERY}/a/\n{SITE_DOCTORBATTERY}/b/\n{SITE_DOCTORBATTERY}/c/\n")
        return doctor.read_sources([f"google={google}", f"bing={bing}", f"yandex={yandex}"])

    def test_it_is_marked_as_impressions_next_to_index_lists(self):
        self.assertEqual(self.sources()["impressions"], ["google"])

    def test_cross_engine_does_not_judge_google_by_impressions(self):
        got = self.sources()
        funnel = doctor.funnel(self.pages(names="abc"), by_engine=got["by_engine"],
                               impressions=got["impressions"])
        cross = doctor.cross_engine(funnel, self.pages(names="abc"))
        self.assertFalse([c for c in cross if c.get("engine") == "google"], cross)
        everywhere = next(c for c in cross if c["id"] == "everywhere")
        self.assertEqual(everywhere["count"], 3)
        self.assertNotIn("google", funnel["panel_keys"])

    def test_two_engines_one_of_them_impressions_are_not_compared(self):
        bing = [f"{SITE_DOCTORBATTERY}/a/", f"{SITE_DOCTORBATTERY}/b/"]
        funnel = doctor.funnel(self.pages(names="abc"),
                               by_engine={"google": [f"{SITE_DOCTORBATTERY}/a/"], "bing": bing},
                               impressions=["google"])
        self.assertEqual(doctor.cross_engine(funnel, self.pages(names="abc")), [])
        self.assertTrue(any("google" in n and "показ" in n for n in funnel["foreign"]),
                        funnel["foreign"])

    def test_the_per_source_step_is_about_impressions(self):
        funnel = doctor.funnel(self.pages(names="abc"),
                               by_engine={"google": [f"{SITE_DOCTORBATTERY}/a/"],
                                          "bing": [f"{SITE_DOCTORBATTERY}/a/", f"{SITE_DOCTORBATTERY}/b/"]},
                               impressions=["google"])
        step = next(s for s in funnel["steps"] if s.get("engine") == "google")
        self.assertEqual(step.get("measure"), "impressions")
        self.assertIn("показ", step["name"])
        self.assertIn("показов", step["why"])
        bing = next(s for s in funnel["steps"] if s.get("engine") == "bing")
        self.assertNotEqual(bing.get("measure"), "impressions")

    def test_doctor_json_has_no_google_quality_judgement(self):
        root = self.site(names="abc")
        google = self.write("google.csv", PERFORMANCE)
        bing = self.write("bing.csv", f"URL\n{SITE_DOCTORBATTERY}/a/\n{SITE_DOCTORBATTERY}/b/\n{SITE_DOCTORBATTERY}/c/\n")
        yandex = self.write("yandex.csv", f"URL\n{SITE_DOCTORBATTERY}/a/\n{SITE_DOCTORBATTERY}/b/\n{SITE_DOCTORBATTERY}/c/\n")
        out = os.path.join(self.dir, "doc.json")
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            cli.main(["doctor", root, "--site", SITE_DOCTORBATTERY, "--out", out,
                      "--indexed", f"google={google}", "--indexed", f"bing={bing}",
                      "--indexed", f"yandex={yandex}"])
        data = json.loads(pathlib.Path(out).read_text(encoding="utf-8"))
        self.assertFalse([c for c in data["cross_engine"] if c.get("engine") == "google"],
                         data["cross_engine"])


class TestPositionHeadersInMoreLanguages(Fixture):
    HEADERS = {
        "pt": "Páginas principais,Cliques,Impressões,CTR,Posição",
        "id": "Halaman teratas,Klik,Tayangan,CTR,Posisi",
        "tr": "En çok tıklanan sayfalar,Tıklamalar,Gösterimler,TO,Konum",
        "tr2": "En çok tıklanan sayfalar,Tıklamalar,Gösterimler,TO,Sıralama",
        "vi": "Trang hàng đầu,Lượt nhấp,Số lần hiển thị,CTR,Vị trí",
        "uk": "Найпопулярніші сторінки,Кліки,Покази,CTR,Позиція",
    }

    def test_every_language_gives_its_page(self):
        pages = self.pages(names="a")
        for lang, header in self.HEADERS.items():
            near = self.near(f"{header}\n{SITE_DOCTORBATTERY}/a/,4,900,0.4%,11.0\n", pages)
            self.assertEqual([(r["url"], r["impressions"], r["position"]) for r in near],
                             [(SITE_DOCTORBATTERY + "/a/", 900, 11.0)], lang)

    def test_they_are_read_as_impressions_exports(self):
        for lang in ("id", "vi"):
            path = self.write("p.csv", f"{self.HEADERS[lang]}\n{SITE_DOCTORBATTERY}/a/,4,900,0.4%,11\n")
            self.assertEqual(doctor.read_sources([f"google={path}"])["impressions"],
                             ["google"], lang)

    def test_no_position_column_is_said_out_loud(self):
        notes = []
        near = self.near(f"Top pages,Clicks,Impressions,Средний ранг\n{SITE_DOCTORBATTERY}/a/,4,900,11\n",
                         self.pages(names="a"), notes=notes)
        self.assertEqual(near, [])
        self.assertTrue(any("google-perf.csv" in n and "позици" in n for n in notes), notes)

    def test_an_index_list_is_still_silent(self):
        notes = []
        self.near(f"URL,Last crawled\n{SITE_DOCTORBATTERY}/a/,2026-10-01\n", self.pages(names="a"),
                  notes=notes)
        self.assertEqual(notes, [])


class TestColumnsAreMatchedWhole(Fixture):
    def test_average_impression_position_is_not_impressions(self):
        near = self.near("Страница,Средняя позиция показа,Показы,Клики\n"
                         f"{SITE_DOCTORBATTERY}/a/,9.4,3000,40\n", self.pages(names="a"))
        self.assertEqual([(r["impressions"], r["position"]) for r in near], [(3000, 9.4)])

    def test_bing_click_position_is_not_clicks(self):
        near = self.near("URL,Avg. Click Position,Clicks,Impressions\n"
                         f"{SITE_DOCTORBATTERY}/a/,12.0,7,900\n", self.pages(names="a"), label="bing")
        self.assertEqual([(r["clicks"], r["impressions"], r["position"]) for r in near],
                         [(7, 900, 12.0)])


class TestThousands(Fixture):
    def test_integer_counts_read_their_thousands(self):
        for raw in ("3,000", "3.000", "3 000", "3 000", "3 000", "3000"):
            self.assertEqual(doctor._number(raw, integer=True), 3000, raw)
        self.assertEqual(doctor._number("1.234.567", integer=True), 1234567)

    def test_a_position_keeps_its_decimal_comma(self):
        self.assertEqual(doctor._number("9,4"), 9.4)
        self.assertEqual(doctor._number("9.4"), 9.4)

    def test_quoted_thousands_in_an_export(self):
        near = self.near('Top pages,Clicks,Impressions,CTR,Position\n'
                         f'{SITE_DOCTORBATTERY}/a/,40,"3,000",1.3%,"9,4"\n'
                         f'{SITE_DOCTORBATTERY}/b/,4,"1.234",0.3%,12\n', self.pages(names="ab"))
        self.assertEqual([(r["url"], r["impressions"], r["position"]) for r in near],
                         [(SITE_DOCTORBATTERY + "/a/", 3000, 9.4), (SITE_DOCTORBATTERY + "/b/", 1234, 12.0)])


class TestClosedPagesAreNotCheapWins(Fixture):
    def test_noindex_page_is_not_listed(self):
        pages = self.pages(names="ab", closed="b")
        near = self.near("Top pages,Clicks,Impressions,CTR,Position\n"
                         f"{SITE_DOCTORBATTERY}/a/,4,900,0.4%,11\n{SITE_DOCTORBATTERY}/b/,4,5000,0.1%,10\n", pages)
        self.assertEqual([r["url"] for r in near], [SITE_DOCTORBATTERY + "/a/"])


class TestEnginesAreNamed(Fixture):
    def test_each_row_names_its_engine_and_the_other_position(self):
        pages = self.pages(names="a")
        google = self.write("g.csv", "Top pages,Clicks,Impressions,CTR,Position\n"
                                     f"{SITE_DOCTORBATTERY}/a/,0,700,0%,35\n")
        bing = self.write("b.csv", "URL,Clicks,Impressions,Avg. Click Position\n"
                                   f"{SITE_DOCTORBATTERY}/a/,3,400,10\n")
        near = doctor.near_page_one([f"google={google}", f"bing={bing}"], pages, SITE_DOCTORBATTERY)
        self.assertEqual(len(near), 1)
        self.assertEqual(near[0]["engine"], "bing")
        self.assertEqual(near[0]["elsewhere"], {"google": 35.0})

    def test_doctor_prints_the_engine(self):
        root = self.site(names="a")
        bing = self.write("b.csv", "URL,Clicks,Impressions,Avg. Click Position\n"
                                   f"{SITE_DOCTORBATTERY}/a/,3,400,10\n")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            cli.main(["doctor", root, "--site", SITE_DOCTORBATTERY, "--indexed", f"bing={bing}",
                      "--out", os.path.join(self.dir, "doc.json")])
        line = next(l for l in buf.getvalue().splitlines() if l.rstrip().endswith("/a/"))
        self.assertIn("bing", line)


class TestSplitRowsAreSummed(Fixture):
    def test_fragments_and_schemes_are_one_page(self):
        near = self.near("Top pages,Clicks,Impressions,CTR,Position\n"
                         f"{SITE_DOCTORBATTERY}/a/,10,30,0%,6\n"
                         f"{SITE_DOCTORBATTERY}/a/#prices,5,30,0%,12\n"
                         f"http://example.com/a/,1,40,0%,15\n", self.pages(names="a"))
        self.assertEqual(len(near), 1)
        self.assertEqual(near[0]["impressions"], 100)
        self.assertEqual(near[0]["clicks"], 16)
        # (6·30 + 12·30 + 15·40) / 100
        self.assertEqual(near[0]["position"], 11.4)

    def test_tracking_parameters_fold_into_the_clean_url(self):
        near = self.near("Top pages,Clicks,Impressions,CTR,Position\n"
                         f"{SITE_DOCTORBATTERY}/a/,1,30,0%,10\n"
                         f"{SITE_DOCTORBATTERY}/a/?utm_source=newsletter&utm_medium=email,1,30,0%,10\n",
                         self.pages(names="a"))
        self.assertEqual([(r["url"], r["impressions"]) for r in near], [(SITE_DOCTORBATTERY + "/a/", 60)])


class TestForeignAddressesAreUrls(Fixture):
    def test_foreign_lists_hold_exported_urls(self):
        funnel = doctor.funnel(self.pages(names="a"), by_engine={"google": [
            f"{SITE_DOCTORBATTERY}/a/", "https://www.example.com/rent/nowhere/",
            "https://stage.example.com/login"]})
        foreign = doctor.foreign_urls(funnel, SITE_DOCTORBATTERY)
        self.assertEqual(foreign["missing"], ["https://www.example.com/rent/nowhere/"])
        self.assertEqual(foreign["other_hosts"], ["https://stage.example.com/login"])

    def test_doctor_prints_and_stores_urls(self):
        root = self.site(names="a")
        index = self.write("google.csv", f"URL,Last crawled\n{SITE_DOCTORBATTERY}/a/,2026-10-01\n"
                                         f"{SITE_DOCTORBATTERY}/rent/nowhere/,2026-10-01\n")
        out = os.path.join(self.dir, "doc.json")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            cli.main(["doctor", root, "--site", SITE_DOCTORBATTERY, "--indexed", f"google={index}",
                      "--out", out])
        self.assertIn(f"{SITE_DOCTORBATTERY}/rent/nowhere/", buf.getvalue())
        self.assertNotIn(" //example.com/rent/nowhere", buf.getvalue())
        data = json.loads(pathlib.Path(out).read_text(encoding="utf-8"))
        self.assertEqual(data["foreign"]["missing"], [f"{SITE_DOCTORBATTERY}/rent/nowhere/"])


class TestCauses(Fixture):
    def analysis_and_funnel(self):
        pages = self.pages(names="abc", words=20)
        analysis = checks.run_all(pages, SITE_DOCTORBATTERY + "/a/")
        funnel = doctor.funnel(pages, by_engine={"google": [f"{SITE_DOCTORBATTERY}/a/"],
                                                 "bing": [f"{SITE_DOCTORBATTERY}/a/"]})
        return analysis, funnel

    def test_thin_pages_are_not_told_to_leave_the_index(self):
        causes = doctor.explain(*reversed(self.analysis_and_funnel()))
        thin = next(c for c in causes if c.get("id") == "thin")
        self.assertNotIn("из индекса", thin["fix"])
        self.assertNotIn("noindex", thin["fix"])
        self.assertIn("объедин", thin["fix"])

    def test_every_cause_has_a_stable_id(self):
        causes = doctor.explain(*reversed(self.analysis_and_funnel()))
        self.assertTrue(causes)
        for cause in causes:
            self.assertRegex(cause.get("id", ""), r"^[a-z]+(-[a-z]+)*$", cause)

    def test_every_kind_of_cause_has_its_own_id(self):
        known = {"orphans", "near-duplicates", "thin", "too-deep", "no-title",
                 "no-impressions", "unexplained"}
        analysis, funnel = self.analysis_and_funnel()
        ids = {c["id"] for c in doctor.explain(funnel, analysis)}
        self.assertTrue(ids <= known, ids)
        funnel["impressions_only"] = True
        analysis["pages"] = []
        ids = {c["id"] for c in doctor.explain(funnel, analysis)}
        self.assertIn("no-impressions", ids)


class TestDuplicateMethodIsACode(Fixture):
    def test_check_json_has_a_code_and_a_label(self):
        root = self.site(names="abc")
        out = os.path.join(self.dir, "check.json")
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            cli.main(["check", root, "--site", SITE_DOCTORBATTERY, "--out", out])
        data = json.loads(pathlib.Path(out).read_text(encoding="utf-8"))
        self.assertEqual(data["duplicate_method"], "pairwise")
        self.assertEqual(data["duplicate_method_label"], "попарное сравнение")

    def test_find_near_duplicates_gives_the_code(self):
        pages = self.pages(names="ab")
        self.assertEqual(checks.find_near_duplicates(pages)["method_id"], "pairwise")
        self.assertEqual(checks.find_near_duplicates(pages[:1])["method_id"], "none")


if __name__ == "__main__":
    unittest.main()


class ExportCap(Fixture):
    """Выгрузка из интерфейса Search Console обрезана на 1000 строк."""

    def test_exactly_a_thousand_rows_is_said_out_loud(self):
        rows = "".join(f"{SITE_DOCTORBATTERY}/p{i}/\n" for i in range(1000))
        path = self.write("g.csv", "URL\n" + rows)
        result = doctor.read_sources([f"google={path}"])
        self.assertTrue(any("1000" in n for n in result["notes"]), result["notes"])

    def test_a_shorter_list_is_silent(self):
        rows = "".join(f"{SITE_DOCTORBATTERY}/p{i}/\n" for i in range(999))
        path = self.write("g.csv", "URL\n" + rows)
        result = doctor.read_sources([f"google={path}"])
        self.assertFalse(any("1000" in n for n in result["notes"]), result["notes"])


# ============================================================================
# test_review_doctor.py
#
# `doctor`: находки ревью десяти агентов перед публичным запуском.
#
# `--live` спрашивал сайт не о том адресе, что стоял в выгрузке, а о его ключе
# для сравнения — без завершающего слэша, без `.html`, без `www`. Живая страница
# `/live-dir/` запрашивалась как `/live-dir`, сервер отвечал 301 на свой же
# адрес со слэшем, и страница попадала в «уже в порядке». Проверка, которая
# должна отделять сделанное от несделанного, подтверждала несделанное.
# ============================================================================


SITE_REVIEWDOCTOR = "https://www.example.com"


def probe(table, asked=None):
    def fake(url, timeout=10):
        if asked is not None:
            asked.append(url)
        return table.get(url, (None, {}))
    return fake


class TestLiveAsksTheExportedAddress(unittest.TestCase):
    def test_live_probes_the_exported_url_not_the_normalised_key(self):
        exported = [f"{SITE_REVIEWDOCTOR}/live-dir/", f"{SITE_REVIEWDOCTOR}/live.html", f"{SITE_REVIEWDOCTOR}/путь/"]
        funnel = doctor.funnel([], by_engine={"google": exported})
        foreign = doctor.foreign_urls(funnel, SITE_REVIEWDOCTOR)
        asked = []
        table = {f"{SITE_REVIEWDOCTOR}/live-dir/": (200, {}), f"{SITE_REVIEWDOCTOR}/live.html": (200, {}),
                 f"{SITE_REVIEWDOCTOR}/%D0%BF%D1%83%D1%82%D1%8C/": (200, {}),
                 # То, что спрашивалось раньше: ключ без слэша, расширения и www.
                 "https://example.com/live-dir": (301, {"Location": f"{SITE_REVIEWDOCTOR}/live-dir/"}),
                 "https://example.com/live": (404, {})}
        with mock.patch.object(doctor, "_probe", probe(table, asked)):
            result = doctor.verify_live(foreign)
        self.assertEqual(sorted(asked), sorted([
            f"{SITE_REVIEWDOCTOR}/live-dir/", f"{SITE_REVIEWDOCTOR}/live.html",
            f"{SITE_REVIEWDOCTOR}/%D0%BF%D1%83%D1%82%D1%8C/"]))
        self.assertEqual(result["done"], [])
        self.assertEqual(len(result["todo"]), 3)


class TestLiveReadsRobots(unittest.TestCase):
    def verify(self, answer, kind="other_hosts"):
        foreign = {"other_hosts": [], "missing": [], "files": []}
        foreign[kind] = ["//stage.example.com/"]
        with mock.patch.object(doctor, "_probe", probe({"https://stage.example.com/": answer})):
            return doctor.verify_live(foreign)

    def test_host_closed_by_meta_robots_or_second_header_is_done(self):
        for answer in ((200, {"X-Robots-Tag": "nofollow, noindex"}),
                       (200, {"X-Robots-Tag": "none"}),
                       (200, {"X-Robots-Tag": "googlebot: noindex"}),
                       (200, {"_body": '<html><head><meta name="robots" content="noindex,nofollow">'}),
                       (200, {"_body": "<meta content='none' name='robots'>"})):
            self.assertEqual(self.verify(answer)["done"], ["//stage.example.com/"], answer)

    def test_a_rule_for_another_bot_closes_nothing(self):
        result = self.verify((200, {"X-Robots-Tag": "otherbot: noindex"}))
        self.assertEqual([i["key"] for i in result["todo"]], ["//stage.example.com/"])

    def test_5xx_429_and_redirect_loops_are_unknown_not_done_or_open(self):
        for status in (500, 503, 429):
            for kind in ("other_hosts", "missing"):
                result = self.verify((status, {}), kind)
                self.assertEqual(result["unknown"], ["//stage.example.com/"], (status, kind))
        loop = {"https://stage.example.com/": (302, {"Location": "/a"}),
                "https://stage.example.com/a": (302, {"Location": "/"})}
        with mock.patch.object(doctor, "_probe", probe(loop)):
            result = doctor.verify_live({"other_hosts": ["//stage.example.com/"],
                                         "missing": [], "files": []})
        self.assertEqual(result["unknown"], ["//stage.example.com/"])
        self.assertEqual(self.verify((302, {}))["unknown"], ["//stage.example.com/"])


class Site(unittest.TestCase):
    def pages(self, names, closed=()):
        import os, shutil, tempfile
        from indexgap import core
        root = tempfile.mkdtemp(prefix="indexgap-doc-")
        self.addCleanup(shutil.rmtree, root, True)
        for name in names:
            os.makedirs(os.path.join(root, name))
            links = "".join(f'<a href="/{o}/">{o}</a>' for o in names if o != name)
            robots = '<meta name="robots" content="noindex">' if name in closed else ""
            with open(os.path.join(root, name, "index.html"), "w", encoding="utf-8") as fh:
                fh.write(f"<html><head><title>Страница {name} сайта</title>{robots}</head>"
                         f"<body><main><h1>{name}</h1><p>{'слово ' * 300}</p>{links}</main></body></html>")
        return core.load_pages(root, HOME)[0]


HOME = "https://example.com"


class TestSitemapSaysWhatIsWrong(Site):
    def test_sitemap_on_another_host_is_named_not_counted_as_lost_pages(self):
        """Sitemap собран с адресом dev-сервера: выпали не страницы, а хост."""
        result = doctor.funnel(self.pages(["a", "b", "c"]), sitemap_urls=[
            "http://localhost:3000/a/", "http://localhost:3000/b/", "http://localhost:3000/c/"])
        self.assertTrue(any("localhost:3000" in n for n in result["foreign"]), result["foreign"])

    def test_noindex_and_stale_sitemap_entries_are_listed(self):
        result = doctor.funnel(self.pages(["a", "b", "closed"], closed=["closed"]), sitemap_urls=[
            f"{HOME}/a/", f"{HOME}/closed/", f"{HOME}/gone-1/"])
        self.assertEqual(result["closed_in_sitemap"], [f"{HOME}/closed/"])
        self.assertEqual(result["stale_in_sitemap"], ["//example.com/gone-1"])
        self.assertEqual(result["missing_from_sitemap"], [f"{HOME}/b/"])


class TestParameterVariants(Site):
    def test_query_variant_of_an_existing_page_is_not_missing(self):
        """`/a/?utm_source=newsletter` в выгрузке — это страница `/a/`, а не
        «удалённая или переименованная», которой нужен 301."""
        result = doctor.funnel(self.pages(["a", "b"]), by_engine={"google": [
            f"{HOME}/a/?utm_source=newsletter", f"{HOME}/b/?page=2"]})
        self.assertEqual(result["indexed_unknown"], [])
        self.assertEqual(result["not_indexed"], [])


class TestCitationCounts(Site):
    def test_citations_sum_across_url_variants_and_ignore_other_engines(self):
        pages = self.pages(["a", "b", "c"])
        cited = {"copilot": {f"{HOME}/a/": 10, f"{HOME}/a": 5,
                             f"http://www.example.com/a/index.html": 7,
                             f"{HOME}/b/": 2, f"{HOME}/c/": 1}}
        alone = doctor.funnel(pages, cited=cited)
        self.assertEqual(dict(alone["cited_top"])[f"{HOME}/a/"], 22)
        step = lambda r: next(s["count"] for s in r["steps"] if s.get("engine") == "copilot")
        self.assertEqual(step(alone), 3)
        # Выгрузка показов Google, где есть только одна страница, не делает
        # процитированные страницы непроцитированными.
        with_google = doctor.funnel(pages, cited=cited, by_engine={"google": [f"{HOME}/a/"]},
                                    impressions=["google"])
        self.assertEqual(step(with_google), 3)


# ============================================================================
# test_funnel_gaps.py
#
# Два пробела воронки, найденные прогоном по живому сайту сообщества с выгрузкой Search Console.
#
# Первый. Воронка считала адреса, которые поисковик знает, а среди страниц сайта
# их нет, — и нигде их не показывала. На живом сайте сообщества таких было девять, и среди
# них тестовый стенд `stage1.` и внутренний `gitlab.`: самое важное, что говорила
# выгрузка, лежало в JSON и не доходило до человека.
#
# Второй. robots.txt объявлял три sitemap-файла, а `--sitemap` принимал один.
# Один `sitemap.xml` давал 13 адресов, все три вместе — 94. Шаг «в sitemap»
# занижался в семь раз без единого слова об этом.
# ============================================================================


SITE_FUNNELGAPS = "https://example.com"


class TestUnknownUrls(unittest.TestCase):
    """Разбор того, что поисковик знает, а сайт — нет."""

    def group(self, keys):
        return doctor.foreign_urls({"indexed_unknown": keys}, SITE_FUNNELGAPS)

    def test_other_hosts_are_told_apart_from_the_site(self):
        found = self.group(["//stage1.example.com/sign-in", "//gitlab.example.com/",
                            "//example.com/gone"])
        self.assertEqual(sorted(found["other_hosts"]),
                         ["https://gitlab.example.com/", "https://stage1.example.com/sign-in"])
        self.assertEqual(found["missing"], ["https://example.com/gone"])

    def test_files_are_not_mistaken_for_lost_pages(self):
        found = self.group(["//example.com/assets/hero.webp", "//example.com/doc.pdf"])
        self.assertEqual(sorted(found["files"]),
                         ["https://example.com/assets/hero.webp", "https://example.com/doc.pdf"])
        self.assertEqual(found["missing"], [])

    def test_hosts_are_grouped_for_the_report(self):
        found = self.group(["//dash.example.com/a", "//dash.example.com/b",
                            "//stage1.example.com/x"])
        self.assertEqual(found["by_host"], {"dash.example.com": 2, "stage1.example.com": 1})

    def test_www_is_the_same_site(self):
        found = self.group(["//www.example.com/old"])
        self.assertEqual(found["other_hosts"], [])
        self.assertEqual(found["missing"], ["https://www.example.com/old"])


class TestSeveralSitemaps(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-sm-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def sitemap(self, name, urls):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write('<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                     + "".join(f"<url><loc>{u}</loc></url>" for u in urls) + "</urlset>")
        return path

    def test_several_sitemaps_are_read_together(self):
        a = self.sitemap("a.xml", [SITE_FUNNELGAPS + "/1", SITE_FUNNELGAPS + "/2"])
        b = self.sitemap("b.xml", [SITE_FUNNELGAPS + "/2", SITE_FUNNELGAPS + "/3"])
        result = doctor.read_sitemaps([a, b])
        self.assertEqual(sorted(result["urls"]), [SITE_FUNNELGAPS + "/1", SITE_FUNNELGAPS + "/2", SITE_FUNNELGAPS + "/3"])
        self.assertEqual(result["errors"], [])

    def test_one_broken_sitemap_does_not_hide_the_others(self):
        a = self.sitemap("a.xml", [SITE_FUNNELGAPS + "/1"])
        result = doctor.read_sitemaps([a, os.path.join(self.dir, "missing.xml")])
        self.assertEqual(result["urls"], [SITE_FUNNELGAPS + "/1"])
        self.assertEqual(len(result["errors"]), 1)

    def test_sitemaps_robots_declares_but_nobody_passed_are_named(self):
        robots = os.path.join(self.dir, "robots.txt")
        with open(robots, "w", encoding="utf-8") as fh:
            fh.write("User-agent: *\nAllow: /\n"
                     f"Sitemap: {SITE_FUNNELGAPS}/sitemap.xml\n"
                     f"Sitemap: {SITE_FUNNELGAPS}/sitemap-blog.xml\n"
                     f"Sitemap: {SITE_FUNNELGAPS}/sitemap-landings.xml\n")
        missing = doctor.undeclared_sitemaps(robots, [f"{SITE_FUNNELGAPS}/sitemap.xml"])
        self.assertEqual(missing, [f"{SITE_FUNNELGAPS}/sitemap-blog.xml", f"{SITE_FUNNELGAPS}/sitemap-landings.xml"])

    def test_images_and_alternates_are_not_pages(self):
        """
        Sitemap каталога виз несёт `<image:loc>` при каждой странице. Чтение
        брало любой элемент с именем `loc`, и 831 картинка попала в шаг
        «в sitemap» — и в «есть в sitemap, а страницы нет».
        """
        path = os.path.join(self.dir, "img.xml")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write('<?xml version="1.0"?>'
                     '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
                     ' xmlns:image="http://www.google.com/schemas/sitemap-image/1.1"'
                     ' xmlns:xhtml="http://www.w3.org/1999/xhtml"><url>'
                     f'<loc>{SITE_FUNNELGAPS}/en</loc>'
                     f'<xhtml:link rel="alternate" hreflang="ar" href="{SITE_FUNNELGAPS}/ar"/>'
                     f'<image:image><image:loc>{SITE_FUNNELGAPS}/cover.webp</image:loc></image:image>'
                     '</url></urlset>')
        self.assertEqual(doctor.read_sitemap(path)["urls"], [f"{SITE_FUNNELGAPS}/en"])

    def test_a_local_copy_counts_as_passed(self):
        """Скачанный sitemap-landings.xml — тот же файл, что объявлен по адресу."""
        robots = os.path.join(self.dir, "robots.txt")
        with open(robots, "w", encoding="utf-8") as fh:
            fh.write(f"Sitemap: {SITE_FUNNELGAPS}/sitemap.xml\nSitemap: {SITE_FUNNELGAPS}/sitemap-landings.xml\n")
        local = self.sitemap("sitemap-landings.xml", [SITE_FUNNELGAPS + "/1"])
        missing = doctor.undeclared_sitemaps(robots, [f"{SITE_FUNNELGAPS}/sitemap.xml", local])
        self.assertEqual(missing, [])



class TestImpressionsAreNotIndex(unittest.TestCase):
    """
    Выгрузка «Эффективность» из Search Console — отчёт о показах, а не об индексе.

    На живом сайте событий (молодой сайт, средняя позиция 15,5) воронка печатала «в индексе
    12, потеряно 26 — причина не установлена». У 26 страниц просто не было
    показов за три месяца. Оговорка жила только в HTML-отчёте, а консоль
    уверенно называла непоказанное непроиндексированным.
    """

    PERFORMANCE = ("Top pages,Clicks,Impressions,CTR,Position\n"
                   "https://example.com/a,3,40,7.5%,8\n")
    COVERAGE = "URL,Last crawled\nhttps://example.com/a,2026-09-01\n"

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-impr-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def write(self, name, text):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def test_a_performance_export_is_marked_as_impressions(self):
        result = doctor.read_sources([f"google={self.write('p.csv', self.PERFORMANCE)}"])
        self.assertEqual(result["impressions"], ["google"])

    def test_an_indexing_export_is_not(self):
        result = doctor.read_sources([f"google={self.write('c.csv', self.COVERAGE)}"])
        self.assertEqual(result["impressions"], [])

    def pages(self):
        from indexgap import core
        root = os.path.join(self.dir, "site")
        for name in ("a", "b", "c"):
            os.makedirs(os.path.join(root, name))
            with open(os.path.join(root, name, "index.html"), "w", encoding="utf-8") as fh:
                # Связаны друг с другом: иначе «сироты» объясняют всё раньше,
                # чем дело доходит до остатка без причины.
                links = "".join(f'<a href="/{o}/">{o}</a>' for o in "abc" if o != name)
                fh.write(f"<html><head><title>{name}</title></head><body><main>"
                         f"<h1>{name}</h1><p>{'слово ' * 300}</p>{links}</main></body></html>")
        return core.load_pages(root, SITE_FUNNELGAPS)[0]

    def test_the_step_is_named_after_what_the_export_proves(self):
        result = doctor.funnel(self.pages(), by_engine={"google": [SITE_FUNNELGAPS + "/a/"]},
                               impressions=["google"])
        self.assertTrue(result["impressions_only"])
        names = [s["name"] for s in result["steps"]]
        self.assertIn("С показами в поиске", names)

    def test_a_real_index_export_next_to_it_keeps_the_index_step(self):
        result = doctor.funnel(self.pages(),
                               by_engine={"google": [SITE_FUNNELGAPS + "/a/"], "bing": [SITE_FUNNELGAPS + "/b/"]},
                               impressions=["google"])
        self.assertFalse(result["impressions_only"])

    def test_unexplained_losses_are_called_what_they_are(self):
        from indexgap import checks
        pages = self.pages()
        analysis = checks.run_all(pages, SITE_FUNNELGAPS + "/a/")
        funnel = doctor.funnel(pages, by_engine={"google": [SITE_FUNNELGAPS + "/a/"]},
                               impressions=["google"])
        causes = [c["cause"] for c in doctor.explain(funnel, analysis)]
        self.assertNotIn("причина не установлена локально", causes)
        self.assertTrue(any("показов" in c for c in causes), causes)


class TestFragments(unittest.TestCase):
    """Search Console отдаёт переходы к разделу строками вида `/#how-it-works`.
    На живом сайте событий таких было девять. Это та же страница, а не пропавшая."""

    def test_fragment_rows_fold_into_their_page(self):
        from indexgap import core
        root = tempfile.mkdtemp(prefix="indexgap-frag-")
        self.addCleanup(shutil.rmtree, root, True)
        with open(os.path.join(root, "index.html"), "w", encoding="utf-8") as fh:
            fh.write("<html><head><title>Home</title></head><body><main><h1>Home</h1>"
                     f"<p>{'слово ' * 300}</p></main></body></html>")
        pages = core.load_pages(root, SITE_FUNNELGAPS)[0]
        result = doctor.funnel(pages, by_engine={"google": [
            SITE_FUNNELGAPS + "/", SITE_FUNNELGAPS + "/#how-it-works", SITE_FUNNELGAPS + "/#solution"]})
        self.assertEqual(result["indexed_unknown"], [])
        self.assertEqual(doctor.foreign_urls(result, SITE_FUNNELGAPS)["missing"], [])


# ============================================================================
# test_near_page_one.py
#
# Страницы у первой страницы выдачи — самый дешёвый рост.
#
# Выгрузка «Эффективность → Страницы» из Search Console несёт средние позиции.
# Страница на 8–20-м месте с показами уже нравится поисковику; доработать её
# дешевле, чем написать новую. Пакет читал из этой выгрузки только адреса.
# ============================================================================


SITE_NEARPAGEONE = "https://example.com"
CSV = ("Top pages,Clicks,Impressions,CTR,Position\n"
       "https://example.com/a/,40,3000,1.3%,9.4\n"
       "https://example.com/b/,2,900,0.2%,14.0\n"
       "https://example.com/c/,300,5000,6%,3.1\n"
       "https://example.com/d/,0,4,0%,12.0\n"
       "https://example.com/e/,0,800,0%,35.0\n"
       "https://example.com/gone/,1,700,0.1%,11.0\n")


class NearPageOne(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-near-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        for name in "abcde":
            path = os.path.join(self.dir, "site", name, "index.html")
            os.makedirs(os.path.dirname(path))
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(f"<!doctype html><html><head><title>Page {name}</title></head><body>"
                         f"<main><h1>Page {name}</h1><p>text</p><a href=\"/\">home</a></main>"
                         "</body></html>")
        self.csv = os.path.join(self.dir, "gsc-pages.csv")
        with open(self.csv, "w", encoding="utf-8") as fh:
            fh.write(CSV)

    def test_positions_eight_to_twenty_with_impressions(self):
        pages = core.load_pages(os.path.join(self.dir, "site"), SITE_NEARPAGEONE)[0]
        near = doctor.near_page_one([f"google={self.csv}"], pages, SITE_NEARPAGEONE)
        self.assertEqual([(r["url"], r["position"]) for r in near],
                         [(SITE_NEARPAGEONE + "/a/", 9.4), (SITE_NEARPAGEONE + "/b/", 14.0)])
        self.assertEqual(near[0]["impressions"], 3000)

    def test_an_index_list_without_positions_gives_nothing(self):
        plain = os.path.join(self.dir, "list.csv")
        with open(plain, "w", encoding="utf-8") as fh:
            fh.write("URL,Last crawled\nhttps://example.com/a/,2026-10-01\n")
        pages = core.load_pages(os.path.join(self.dir, "site"), SITE_NEARPAGEONE)[0]
        self.assertEqual(doctor.near_page_one([f"google={plain}"], pages, SITE_NEARPAGEONE), [])

    def test_doctor_prints_and_writes_them(self):
        out = os.path.join(self.dir, "doc.json")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["doctor", os.path.join(self.dir, "site"), "--site", SITE_NEARPAGEONE,
                             "--indexed", f"google={self.csv}", "--out", out])
        self.assertEqual(code, 0)
        self.assertIn(SITE_NEARPAGEONE + "/a/", buf.getvalue())
        data = json.loads(pathlib.Path(out).read_text(encoding="utf-8"))
        self.assertEqual([r["url"] for r in data["near_page_one"]], [SITE_NEARPAGEONE + "/a/", SITE_NEARPAGEONE + "/b/"])


# ============================================================================
# test_segments.py
#
# Разрывы индексации по разделам — то, ради чего пакет называется IndexGap.
#
# Воронка говорит «40 страниц не в индексе». Чинить по этой цифре нечего:
# нужно знать, что 35 из них — раздел /rent/, где у шаблона сломана
# перелинковка, а остальной сайт в порядке. Раздел подсвечивается, только
# когда теряет заметно больше ОСТАЛЬНОГО сайта: большой раздел с обычными
# потерями — это размер, а не беда.
# ============================================================================


SITE_SEGMENTS = "https://example.com"


def page_segments(title, extra_head=""):
    words = " ".join(f"{title} слово{j}" for j in range(150))
    return (f"<html><head><title>{title} — достаточно длинный заголовок</title>"
            f"{extra_head}</head><body><h1>{title}</h1><p>{words}</p>"
            f"<a href='/'>главная</a></body></html>")


class SiteCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-seg-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def write(self, rel, html):
        path = os.path.join(self.dir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(html)

    def section(self, name, count, flat=False, head=""):
        urls = []
        for i in range(count):
            rel = f"{name}/p{i}.html" if flat else f"{name}/p{i}/index.html"
            self.write(rel, page_segments(f"{name} {i}", head))
            urls.append(f"{SITE_SEGMENTS}/{name}/p{i}" + (".html" if flat else "/"))
        return urls

    def load(self):
        self.write("index.html", page_segments("главная"))
        pages, _ = core.load_pages(self.dir, SITE_SEGMENTS)
        return pages

    def segments(self, pages, sitemap=None, indexed=None):
        result = doctor.funnel(pages, sitemap, indexed)
        return doctor.segments(result, pages)

    @staticmethod
    def flagged(result):
        return [(r["segment"], r["lost"], r["pages"]) for r in result["highlighted"]]


class TestHighlight(SiteCase):
    def test_the_section_that_loses_is_named(self):
        rent = self.section("rent", 20)
        buy = self.section("buy", 20)
        pages = self.load()
        everything = [SITE_SEGMENTS + "/"] + rent + buy
        indexed = [u for u in everything if u not in rent[:15] and u != buy[3]]
        got = self.segments(pages, everything, indexed)
        self.assertEqual(self.flagged(got), [("/rent/", 15, 20)])

    def test_a_section_that_drags_the_average_down_is_still_named(self):
        """
        Против среднего по сайту `/rent/` с 75% потерь не выделялся: он сам
        тянул среднее до 39%. Сравнивать надо с остальным сайтом.
        """
        rent = self.section("rent", 20)
        buy = self.section("buy", 20)
        pages = self.load()
        everything = [SITE_SEGMENTS + "/"] + rent + buy
        indexed = [u for u in everything if u not in rent[:15]]
        got = self.segments(pages, everything, indexed)
        self.assertIn("/rent/", [s for s, _, _ in self.flagged(got)])
        self.assertNotIn("/buy/", [s for s, _, _ in self.flagged(got)])

    def test_even_losses_highlight_nothing(self):
        """Везде теряется поровну — это свойство сайта, а не раздела."""
        rent = self.section("rent", 20)
        buy = self.section("buy", 20)
        pages = self.load()
        everything = [SITE_SEGMENTS + "/"] + rent + buy
        indexed = [u for u in everything if u not in rent[:8] + buy[:8]]
        got = self.segments(pages, everything, indexed)
        self.assertEqual(got["highlighted"], [])
        self.assertTrue(all(r["lost"] == 8 for r in got["rows"] if r["segment"] != "/"))

    def test_a_small_section_is_not_highlighted(self):
        """На трёх страницах любая доля — шум."""
        self.section("big", 30)
        tiny = self.section("tiny", 3)
        pages = self.load()
        everything = [SITE_SEGMENTS + "/"] + [p.url for p in pages]
        indexed = [u for u in everything if u not in tiny]
        got = self.segments(pages, everything, indexed)
        self.assertEqual(got["highlighted"], [])

    def test_a_sitemap_gap_is_a_gap_too(self):
        """Раздел, выпавший из sitemap, — самый частый разрыв на конвейере."""
        city = self.section("city", 10)
        self.section("guide", 10)
        pages = self.load()
        sitemap = [p.url for p in pages if p.url not in city[2:]]
        got = self.segments(pages, sitemap)
        self.assertEqual(self.flagged(got), [("/city/", 8, 10)])
        row = next(r for r in got["rows"] if r["segment"] == "/city/")
        self.assertEqual(row["missing_from_sitemap"], 8)
        self.assertIsNone(row["not_indexed"])        # индекса не давали — не выдумываем

    def test_closed_pages_are_not_counted_as_lost(self):
        """noindex — решение владельца, а не разрыв: такой раздел не подсвечивается."""
        self.section("drafts", 10, head='<meta name="robots" content="noindex">')
        live = self.section("live", 10)
        pages = self.load()
        got = self.segments(pages, [SITE_SEGMENTS + "/"] + live, [SITE_SEGMENTS + "/"] + live)
        self.assertEqual(got["highlighted"], [])
        self.assertNotIn("/drafts/", [r["segment"] for r in got["rows"]])


class TestWhereToLook(SiteCase):
    def test_one_big_section_is_split_one_level_down(self):
        """
        Блог, где всё лежит в /blog/, давал таблицу из одной строки — общую
        цифру ещё раз. Уровень разбивки опускается сам.
        """
        tags = self.section("blog/tags", 10, flat=True)
        self.section("blog/posts", 30, flat=True)
        pages = self.load()
        everything = [p.url for p in pages]
        indexed = [u for u in everything if u not in tags[:9]]
        got = self.segments(pages, everything, indexed)
        self.assertEqual(got["base"], "/blog/")
        self.assertEqual(self.flagged(got), [("/blog/tags/", 9, 10)])

    def test_flat_files_belong_to_their_folder(self):
        """`/rent/moscow.html` лежит в /rent/, а не в разделе из одной страницы."""
        self.section("rent", 6, flat=True)
        self.section("buy", 6, flat=True)
        pages = self.load()
        got = self.segments(pages, [p.url for p in pages])
        names = {r["segment"]: r["pages"] for r in got["rows"]}
        self.assertEqual(names.get("/rent/"), 6)
        self.assertEqual(names.get("/buy/"), 6)

    def test_a_subsection_that_holds_the_loss_replaces_its_parent(self):
        """Потери сосредоточены в /rent/moscow/ — виноват он, а не весь /rent/."""
        moscow = self.section("rent/moscow", 10)
        self.section("rent/spb", 10)
        self.section("buy", 20)
        pages = self.load()
        everything = [p.url for p in pages]
        indexed = [u for u in everything if u not in moscow]
        got = self.segments(pages, everything, indexed)
        self.assertEqual(self.flagged(got), [("/rent/moscow/", 10, 10)])

    def test_encoded_and_plain_addresses_are_one_section(self):
        """
        Пакет хранит кириллический адрес процент-кодированным, а выгрузка
        панели — обычной кириллицей. Это один раздел и одни страницы.
        """
        visa = self.section("виза", 10)
        self.section("guide", 10)
        pages = self.load()
        from urllib.parse import unquote
        everything = [p.url for p in pages]
        plain = [u for u in map(unquote, everything) if u not in visa[:7]]
        got = self.segments(pages, everything, plain)
        self.assertEqual(self.flagged(got), [("/виза/", 7, 10)])

    def test_nothing_to_compare_is_an_empty_answer(self):
        self.section("a", 10)
        pages = self.load()
        got = doctor.segments(doctor.funnel(pages), pages)
        self.assertEqual(got["rows"], [])
        self.assertEqual(doctor.segments({}, [])["rows"], [])

    def test_the_whole_site_is_never_its_own_gap(self):
        """Всё не в индексе — это беда сайта, она в воронке, а не в «разделе»."""
        a = self.section("a", 10)
        pages = self.load()
        got = self.segments(pages, [SITE_SEGMENTS + "/"] + a, [])
        self.assertEqual(got["highlighted"], [])


class TestShown(SiteCase):
    def run_doctor(self, *extra, lang=()):
        rent = self.section("rent", 20)
        buy = self.section("buy", 20)
        self.load()
        sm = os.path.join(self.dir, "..", os.path.basename(self.dir) + "-sitemap.xml")
        self.addCleanup(lambda: os.path.exists(sm) and os.remove(sm))
        listed = [SITE_SEGMENTS + "/"] + rent[:4] + buy
        with open(sm, "w", encoding="utf-8") as fh:
            fh.write('<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                     + "".join(f"<url><loc>{u}</loc></url>" for u in listed) + "</urlset>")
        out = io.StringIO()
        report = os.path.join(self.dir, "..", os.path.basename(self.dir) + "-report.html")
        for path in (report, report[:-5] + ".json"):
            self.addCleanup(lambda p=path: os.path.exists(p) and os.remove(p))
        with mock.patch.object(sys, "stdout", out):
            code = cli.main([*lang, "doctor", self.dir, "--site", SITE_SEGMENTS, "--sitemap", sm,
                             "--out", report, *extra])
        return code, out.getvalue(), report

    def test_doctor_points_at_the_section(self):
        code, out, report = self.run_doctor()
        self.assertEqual(code, 0, out)
        self.assertIn("Разрывы по разделам", out)
        line = next(l for l in out.splitlines() if "/rent/" in l and "←" in l)
        self.assertIn("16", line)
        with open(report[:-5] + ".json", encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual([h["segment"] for h in data["segments"]["highlighted"]], ["/rent/"])
        with open(report, encoding="utf-8") as fh:
            html = fh.read()
        self.assertIn('class="hl"', html)
        self.assertIn("Разрывы по разделам", html)

    def test_the_english_output_is_english(self):
        from indexgap import i18n
        self.addCleanup(i18n.set_lang, "ru")
        _, out, _ = self.run_doctor(lang=("--lang", "en"))
        self.assertIn("Gaps by section", out)
        self.assertIn("the gap is here", out)


# ============================================================================
# test_live_verify.py
#
# `doctor --live`: что из «поисковик знает, а на сайте нет» ещё требует действий.
#
# Выгрузка показывает прошлое. На живом сайте событий из пяти «пропавших» страниц четыре
# уже отдавали 301 на правильные адреса, а служебный хост был закрыт noindex. На
# a live community site из семи чужих хостов действия требовал один — GitLab. Совет
# «поставь 301» там, где 301 стоит, — шум, и в восьми случаях из десяти.
#
# Проверка ходит в сеть, поэтому только по явному флагу.
# ============================================================================


def probe_liveverify(table):
    """Подменяет сетевой запрос ответами из таблицы {адрес: (код, заголовки)}."""
    def fake(url, timeout=10):
        return table.get(url, (None, {}))
    return fake


class TestLiveVerify(unittest.TestCase):
    FOREIGN = {
        "other_hosts": ["//stage1.example.com/sign-in", "//gitlab.example.com/"],
        "missing": ["//example.com/moved", "//example.com/gone", "//example.com/alive"],
        "files": [],
    }
    TABLE = {
        "https://stage1.example.com/sign-in": (200, {"X-Robots-Tag": "noindex, nofollow"}),
        "https://gitlab.example.com/": (200, {}),
        "https://example.com/moved": (301, {"Location": "https://example.com/new"}),
        "https://example.com/gone": (410, {}),
        "https://example.com/alive": (200, {}),
    }

    def verify(self, table=None):
        with mock.patch.object(doctor, "_probe", probe_liveverify(self.TABLE if table is None else table)):
            return doctor.verify_live(self.FOREIGN)

    def test_a_closed_host_is_done(self):
        result = self.verify()
        self.assertIn("//stage1.example.com/sign-in", result["done"])

    def test_an_open_host_needs_action(self):
        todo = {i["key"]: i for i in self.verify()["todo"]}
        self.assertIn("//gitlab.example.com/", todo)

    def test_a_redirected_page_is_done_and_says_where(self):
        result = self.verify()
        self.assertIn("//example.com/moved", result["done"])
        self.assertEqual(result["details"]["//example.com/moved"]["location"],
                         "https://example.com/new")

    def test_a_gone_page_is_done(self):
        self.assertIn("//example.com/gone", self.verify()["done"])

    def test_a_live_page_missing_from_the_files_means_a_stale_build(self):
        todo = {i["key"]: i for i in self.verify()["todo"]}
        self.assertIn("//example.com/alive", todo)
        self.assertEqual(todo["//example.com/alive"]["status"], 200)

    def test_an_unreachable_address_is_not_called_done(self):
        result = self.verify({})
        self.assertEqual(result["done"], [])
        self.assertEqual(len(result["unknown"]), 5)

    def test_a_host_behind_a_login_is_done(self):
        table = dict(self.TABLE)
        table["https://gitlab.example.com/"] = (401, {})
        self.assertIn("//gitlab.example.com/", self.verify(table)["done"])


class TestHostRedirects(unittest.TestCase):
    """
    Корень GitLab отвечает 302 на /users/sign_in, а та — 200 без noindex. Первая
    версия засчитала хост закрытым по одному редиректу, и на живом сайте сообщества сказала
    «8 из 8 в порядке» ровно про единственную настоящую беду.
    """

    def verify(self, table):
        foreign = {"other_hosts": ["//gitlab.example.com/"], "missing": [], "files": []}
        with mock.patch.object(doctor, "_probe", probe_liveverify(table)):
            return doctor.verify_live(foreign)

    def test_a_redirect_within_the_host_is_followed_to_the_real_answer(self):
        result = self.verify({
            "https://gitlab.example.com/": (302, {"Location": "https://gitlab.example.com/users/sign_in"}),
            "https://gitlab.example.com/users/sign_in": (200, {}),
        })
        self.assertEqual([i["key"] for i in result["todo"]], ["//gitlab.example.com/"])

    def test_a_relative_redirect_is_followed_too(self):
        result = self.verify({
            "https://gitlab.example.com/": (302, {"Location": "/users/sign_in"}),
            "https://gitlab.example.com/users/sign_in": (200, {"X-Robots-Tag": "noindex"}),
        })
        self.assertEqual(result["done"], ["//gitlab.example.com/"])

    def test_a_host_redirected_elsewhere_is_retired(self):
        result = self.verify({
            "https://gitlab.example.com/": (301, {"Location": "https://example.com/"}),
        })
        self.assertEqual(result["done"], ["//gitlab.example.com/"])


class TestProbe(unittest.TestCase):
    def test_it_does_not_follow_redirects_and_introduces_itself(self):
        """Иначе 301 превращался бы в 200 конечной страницы и выглядел бы живым."""
        import urllib.error
        seen = {}

        class Opener:
            def open(self, request, timeout=None):
                seen["agent"] = request.get_header("User-agent")
                raise urllib.error.HTTPError(request.full_url, 301, "Moved",
                                             {"Location": "https://example.com/new"}, None)

        with mock.patch("urllib.request.build_opener", lambda *a: Opener()):
            code, headers = doctor._probe("https://example.com/old")
        self.assertEqual(code, 301)
        self.assertEqual(headers.get("Location"), "https://example.com/new")
        self.assertTrue(seen["agent"].startswith("indexgap/"))


if __name__ == "__main__":
    unittest.main()
