# -*- coding: utf-8 -*-
"""
1.33, `indexgap timeline`: история публикаций и правок рядом с результатами.

Репозитории — настоящие, создаются во временном каталоге (`git init`, даты
коммитов через GIT_AUTHOR_DATE / GIT_COMMITTER_DATE). Выгрузки показов —
синтетические CSV. Сеть закрыта (`nonetwork`), timeline её и не трогает.
"""

import csv
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода
from helpers import run
from indexgap import i18n, timeline
from indexgap.core import SourceError, load_pages

SITE = "https://lumenly.example"
D = datetime.date
HAS_GIT = shutil.which("git") is not None


def days(first, last):
    while first <= last:
        yield first
        first += datetime.timedelta(days=1)


class Repo:
    """Каталог контента в git с коммитами на заданные даты."""

    def __init__(self, root, git=True):
        self.root = root
        os.makedirs(root, exist_ok=True)
        if git:
            self.git("init", "-q")
            self.git("config", "user.email", "editor@lumenly.example")
            self.git("config", "user.name", "Lumenly Editor")
            self.git("config", "commit.gpgsign", "false")

    def git(self, *args, when=None):
        env = dict(os.environ)
        if when:
            env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = f"{when}T12:00:00+00:00"
        subprocess.run(["git"] + list(args), cwd=self.root, env=env, check=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def write(self, rel, lines, front=None):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        head = {"title": rel, **(front or {})}
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("---\n" + "".join(f"{k}: {v}\n" for k, v in head.items()) + "---\n\n")
            fh.write(f"# {rel}\n\n")
            fh.write("\n".join(f"Paragraph {i} about Lumenly lamps and how they work."
                               for i in range(lines)) + "\n")

    def commit(self, when, message="edit"):
        self.git("add", "-A")
        self.git("commit", "-qm", message, when=when)


def daily_csv(path, first, last, rows_for):
    """Выгрузка в стиле API Search Console: дата, страница, клики, показы."""
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["Date", "Page", "Clicks", "Impressions", "CTR", "Position"])
        for day in days(first, last):
            for url, clicks, shown in rows_for(day):
                writer.writerow([day.isoformat(), SITE + url, clicks, shown, "1%", "7.5"])
    return path


@unittest.skipUnless(HAS_GIT, "нужен git")
class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.repo = Repo(os.path.join(self.tmp, "content"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def build(self, perf=(), **kw):
        pages, _ = load_pages(self.repo.root, SITE)
        return timeline.build(pages, self.repo.root, SITE, perf_specs=list(perf), **kw)

    def page(self, result, url):
        return next(p for p in result["pages"] if p["url"] == SITE + url)


class TestGitHistory(Base):
    def test_publish_is_first_commit_and_small_edits_do_not_count(self):
        self.repo.write("blog/a.md", 30)
        self.repo.commit("2025-01-01", "publish")
        self.repo.write("blog/a.md", 31)              # +1 строка — не существенно
        self.repo.commit("2025-02-01")
        self.repo.write("blog/a.md", 60)              # +29 строк
        self.repo.commit("2025-03-15")
        row = self.page(self.build(), "/blog/a/")
        self.assertEqual(row["published"], D(2025, 1, 1))
        self.assertEqual(row["published_source"], "git")
        self.assertEqual(row["edits"], 2)
        self.assertEqual(row["substantive_edits"], 1)
        self.assertEqual(row["last_substantive_edit"], D(2025, 3, 15))
        self.assertEqual(row["last_edit"], D(2025, 3, 15))
        self.assertEqual(row["changes"][0]["lines"], 29)

    def test_min_lines_is_configurable(self):
        self.repo.write("blog/a.md", 30)
        self.repo.commit("2025-01-01")
        self.repo.write("blog/a.md", 33)
        self.repo.commit("2025-02-01")
        row = self.page(self.build(cfg={"min_lines": 3}), "/blog/a/")
        self.assertEqual(row["substantive_edits"], 1)

    def test_rename_keeps_the_original_publication_date(self):
        self.repo.write("blog/old-name.md", 30)
        self.repo.commit("2024-05-01")
        self.repo.git("mv", "blog/old-name.md", "blog/new-name.md")
        self.repo.commit("2025-01-10", "rename")
        row = self.page(self.build(), "/blog/new-name/")
        self.assertEqual(row["published"], D(2024, 5, 1))
        self.assertEqual(row["former_paths"], ["blog/old-name.md"])

    def test_close_edits_merge_into_one(self):
        self.repo.write("blog/a.md", 30)
        self.repo.commit("2025-01-01")
        self.repo.write("blog/a.md", 50)
        self.repo.commit("2025-03-10")
        self.repo.write("blog/a.md", 70)
        self.repo.commit("2025-03-12")
        row = self.page(self.build(), "/blog/a/")
        self.assertEqual(row["substantive_edits"], 1)
        self.assertEqual(row["changes"][0]["date"], "2025-03-10")
        self.assertEqual(row["changes"][0]["until"], "2025-03-12")
        self.assertEqual(row["changes"][0]["lines"], 40)
        self.assertEqual(len(row["changes"][0]["commits"]), 2)

    def test_untracked_file_falls_back_to_markup(self):
        self.repo.write("blog/a.md", 30)
        self.repo.commit("2025-01-01")
        self.repo.write("blog/draft.md", 30, {"date": "2025-02-02"})
        result = self.build()
        row = self.page(result, "/blog/draft/")
        self.assertEqual(row["published"], D(2025, 2, 2))
        self.assertEqual(row["published_source"], "frontmatter")
        self.assertTrue(any("нет в истории git" in n for n in result["notes"]))


class TestEdits(Base):
    def two_pages(self):
        for rel in ("blog/a.md", "blog/b.md", "guides/c.md"):
            self.repo.write(rel, 30)
        self.repo.commit("2025-01-01", "publish")
        self.repo.write("blog/a.md", 60)
        self.repo.write("blog/b.md", 60)
        self.repo.commit("2025-03-15", "rewrite")

    def test_rose_fell_and_honest_labels(self):
        self.two_pages()

        def rows(day):
            after = day > D(2025, 3, 15)
            return [("/blog/a/", 15 if after else 5, 300),
                    ("/blog/b/", 2 if after else 10, 300),
                    ("/elsewhere/", 50, 1000)]
        perf = daily_csv(os.path.join(self.tmp, "gsc.csv"), D(2025, 1, 1), D(2025, 6, 30), rows)
        result = self.build([perf])
        a, b = self.page(result, "/blog/a/"), self.page(result, "/blog/b/")
        self.assertEqual(a["changes"][0]["verdict"], "rose")
        self.assertEqual(a["changes"][0]["label"], "выросло после правки")
        self.assertEqual(b["changes"][0]["verdict"], "fell")
        got = b["changes"][0]["results"]["google"]
        self.assertEqual(got["metric"], "clicks")
        self.assertEqual(got["windows"], {"before": ["2025-02-15", "2025-03-14"],
                                          "after": ["2025-03-16", "2025-04-12"]})
        self.assertEqual(got["clicks_before"], 280)
        self.assertEqual(got["clicks_after"], 56)
        self.assertAlmostEqual(got["change"], -0.8)
        drops = result["summary"]["edits_with_drops"]
        self.assertEqual([d["url"] for d in drops], [SITE + "/blog/b/"])
        # Причинность не заявляется: оговорка есть в результате.
        self.assertIn("не доказательство причины", result["disclaimer"])
        self.assertEqual(result["engines"]["google"]["urls_not_in_build"], 1)

    def test_a_google_update_in_the_windows_is_named(self):
        """Окно 2025-02-15 … 2025-04-12 задевает мартовское обновление 2025 года."""
        self.two_pages()

        def rows(day):
            return [("/blog/b/", 2 if day > D(2025, 3, 15) else 10, 300),
                    ("/elsewhere/", 50, 1000)]
        perf = daily_csv(os.path.join(self.tmp, "gsc.csv"), D(2025, 1, 1), D(2025, 6, 30), rows)
        result = self.build([perf])
        update = {"name": "March 2025 core update", "type": "core",
                  "start": "2025-03-13", "end": "2025-03-27"}
        drop = result["summary"]["edits_with_drops"][0]
        self.assertEqual(drop["google_updates"], [update])
        # Вердикт обновление не меняет: оно только названо рядом.
        self.assertEqual(self.page(result, "/blog/b/")["changes"][0]["verdict"], "fell")
        code, out = run("timeline", self.repo.root, "--site", SITE,
                        "--search-performance", perf)
        self.assertEqual(code, 0, out)
        self.assertIn("March 2025 core update (2025-03-13 … 2025-03-27)", out)
        # У Яндекса обновлений Google не бывает.
        other = self.build(["yandex=" + perf])
        self.assertEqual(other["summary"]["edits_with_drops"][0]["google_updates"], [])

    def test_google_updates_reference(self):
        from indexgap import refdata
        data = refdata.load("google_updates.json")
        self.assertRegex(data["date"], r"^\d{4}-\d\d-\d\d$")
        for item in data["updates"]:
            self.assertLessEqual(item["start"], item["end"])
            self.assertLessEqual(item["end"], data["date"])
            self.assertIn(item["type"], ("core", "spam", "discover"))
        names = [u["name"] for u in timeline.google_updates(D(2026, 12, 9), D(2026, 12, 9))]
        self.assertEqual(names, ["December 2026 core update", "December 2026 spam update"])
        # 24 ноября обновление только объявили: раскатка началась 2 декабря.
        self.assertEqual(timeline.google_updates(D(2026, 11, 25), D(2026, 12, 1)), [])

    def test_site_wide_shift_is_not_credited_to_the_edit(self):
        """Весь сайт вырос вдвое в тот же день — правка тут ни при чём."""
        self.two_pages()

        def rows(day):
            k = 2 if day > D(2025, 3, 15) else 1
            return [("/blog/a/", 10 * k, 300 * k), ("/blog/b/", 10 * k, 300 * k),
                    ("/elsewhere/", 100 * k, 3000 * k)]
        perf = daily_csv(os.path.join(self.tmp, "gsc.csv"), D(2025, 1, 1), D(2025, 6, 30), rows)
        result = self.build([perf])
        got = self.page(result, "/blog/a/")["changes"][0]
        self.assertEqual(got["verdict"], "no_change")
        self.assertAlmostEqual(got["results"]["google"]["change"], 1.0)
        self.assertAlmostEqual(got["results"]["google"]["site_change"], 1.0)
        self.assertAlmostEqual(got["results"]["google"]["adjusted_change"], 0.0)

    def test_too_little_data(self):
        self.two_pages()

        def rows(day):
            return [("/blog/a/", 0, 1), ("/elsewhere/", 50, 1000)]
        perf = daily_csv(os.path.join(self.tmp, "gsc.csv"), D(2025, 1, 1), D(2025, 6, 30), rows)
        result = self.build([perf])
        row = self.page(result, "/blog/a/")
        self.assertEqual(row["changes"][0]["verdict"], "too_little_data")
        self.assertEqual(row["changes"][0]["label"], "слишком мало данных")

    def test_no_data_around_the_edit_is_too_little_data(self):
        self.two_pages()
        perf = daily_csv(os.path.join(self.tmp, "gsc.csv"), D(2025, 5, 1), D(2025, 6, 30),
                         lambda day: [("/blog/a/", 50, 900)])
        row = self.page(self.build([perf]), "/blog/a/")
        self.assertEqual(row["changes"][0]["verdict"], "too_little_data")
        self.assertEqual(row["changes"][0]["results"]["google"]["reason"], "no_data")

    def test_edit_soon_after_publication_has_no_fair_before_window(self):
        self.repo.write("blog/a.md", 30)
        self.repo.commit("2025-03-01")
        self.repo.write("blog/a.md", 60)
        self.repo.commit("2025-03-10")
        perf = daily_csv(os.path.join(self.tmp, "gsc.csv"), D(2025, 1, 1), D(2025, 6, 30),
                         lambda day: [("/blog/a/", 50, 900)])
        got = self.page(self.build([perf]), "/blog/a/")["changes"][0]
        self.assertEqual(got["verdict"], "too_little_data")
        self.assertEqual(got["results"]["google"]["reason"], "before_publish")

    def test_next_edit_inside_the_after_window_is_flagged(self):
        self.repo.write("blog/a.md", 30)
        self.repo.commit("2025-01-01")
        self.repo.write("blog/a.md", 60)
        self.repo.commit("2025-03-01")
        self.repo.write("blog/a.md", 90)
        self.repo.commit("2025-03-20")
        perf = daily_csv(os.path.join(self.tmp, "gsc.csv"), D(2025, 1, 1), D(2025, 6, 30),
                         lambda day: [("/blog/a/", 50, 900)])
        row = self.page(self.build([perf]), "/blog/a/")
        self.assertEqual(row["changes"][0]["results"]["google"]["next_edit_inside"],
                         "2025-03-20")


class TestCompare(unittest.TestCase):
    cfg = timeline.CONFIG

    def test_noise_is_not_a_change(self):
        got = timeline.compare((25, 500), (32, 520), (1000, 9000), (1000, 9000), self.cfg)
        self.assertEqual(got["verdict"], "no_change")

    def test_impressions_are_used_when_clicks_are_too_few(self):
        got = timeline.compare((2, 400), (3, 900), (100, 9000), (100, 9000), self.cfg)
        self.assertEqual(got["metric"], "impressions")
        self.assertEqual(got["verdict"], "rose")

    def test_growth_from_zero(self):
        got = timeline.compare((0, 0), (40, 900), (100, 9000), (100, 9000), self.cfg)
        self.assertEqual(got["verdict"], "rose")
        self.assertIsNone(got["change"])

    def test_without_clicks_column(self):
        got = timeline.compare((0, 400), (0, 100), (0, 9000), (0, 9000), self.cfg,
                               has_clicks=False)
        self.assertEqual((got["metric"], got["verdict"]), ("impressions", "fell"))


class TestSiteSummary(Base):
    def test_cohorts_never_impressions_decay_and_sections(self):
        for rel in ("blog/a.md", "blog/b.md", "guides/c.md", "guides/d.md"):
            self.repo.write(rel, 30)
        self.repo.commit("2025-01-01")

        def rows(day):
            out = [("/blog/a/", 5, 200), ("/elsewhere/", 100, 3000)]
            # d: пик в январе–феврале, потом стабильно в десять раз ниже.
            out.append(("/guides/d/", 3 if day < D(2025, 3, 1) else 0,
                        300 if day < D(2025, 3, 1) else 30))
            return out
        perf = daily_csv(os.path.join(self.tmp, "gsc.csv"), D(2025, 1, 1), D(2025, 6, 30), rows)
        result = self.build([perf])
        summary = result["summary"]

        cohort = summary["cohorts"][0]
        self.assertEqual((cohort["month"], cohort["pages"]), ("2025-01", 4))
        self.assertEqual(cohort["ages"]["30"], {"measured": 4, "with_results": 2,
                                                "share": 0.5})
        self.assertNotIn("365", cohort["ages"])     # данных на год вперёд нет
        self.assertEqual(summary["cohort_measure"], "clicks")

        self.assertEqual(sorted(summary["never_impressions"]),
                         [SITE + "/blog/b/", SITE + "/guides/c/"])
        self.assertEqual([d["url"] for d in summary["decaying"]], [SITE + "/guides/d/"])
        self.assertAlmostEqual(summary["decaying"][0]["kept"], 0.1)
        self.assertIsNone(self.page(result, "/blog/a/")["decay"])

        sections = {s["section"]: s for s in summary["sections"]}
        self.assertEqual(sections["/blog/"]["pages"], 2)
        self.assertEqual(sections["/blog/"]["with_results"], 1)
        self.assertEqual(sections["/guides/"]["never_impressions"], 1)
        self.assertEqual(sections["/guides/"]["decaying"], 1)

    def test_young_pages_are_not_called_never_shown(self):
        self.repo.write("blog/new.md", 30)
        self.repo.commit("2025-06-01")
        perf = daily_csv(os.path.join(self.tmp, "gsc.csv"), D(2025, 1, 1), D(2025, 6, 30),
                         lambda day: [("/elsewhere/", 1, 10)])
        result = self.build([perf])
        self.assertEqual(result["summary"]["never_impressions"], [])

    def test_without_results_the_history_still_comes_out(self):
        self.repo.write("blog/a.md", 30)
        self.repo.commit("2025-01-01")
        result = self.build()
        self.assertIsNone(result["engine"])
        self.assertEqual(result["summary"]["cohorts"][0]["pages"], 1)
        self.assertNotIn("trend", self.page(result, "/blog/a/"))


class TestPerformanceFiles(Base):
    def setUp(self):
        super().setUp()
        self.repo.write("blog/a.md", 30)
        self.repo.commit("2025-01-01")

    def period_csv(self, name, clicks, shown):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(["Top pages", "Clicks", "Impressions", "CTR", "Position"])
            writer.writerow([SITE + "/blog/a/", clicks, shown, "1%", "4.2"])
        return path

    def test_period_in_the_file_name_and_in_the_label(self):
        first = self.period_csv("pages-2025-02-01_2025-02-28.csv", 56, 2800)
        second = self.period_csv("march.csv", 31, 3100)
        result = self.build([first, "google@2025-03-01..2025-03-31=" + second])
        info = result["engines"]["google"]
        self.assertEqual((info["start"], info["end"]), ("2025-02-01", "2025-03-31"))
        self.assertEqual(info["days_with_data"], 59)
        row = self.page(result, "/blog/a/")
        self.assertEqual(row["clicks_total"], 87)
        # Последние 28 дней — внутри марта: 31 клик разложен по дням поровну.
        self.assertAlmostEqual(row["trend"]["clicks_last"], 28.0)

    def test_overlapping_exports_are_not_counted_twice(self):
        first = self.period_csv("pages-2025-02-01_2025-02-28.csv", 56, 2800)
        again = self.period_csv("copy-2025-02-10_2025-03-05.csv", 99, 9999)
        result = self.build([first, again])
        self.assertTrue(any("перекрывается" in n for n in result["notes"]))
        self.assertEqual(self.page(result, "/blog/a/")["clicks_total"], 56)

    def test_export_without_date_or_period_is_refused(self):
        bare = self.period_csv("pages.csv", 1, 10)
        with self.assertRaises(SourceError) as caught:
            self.build([bare])
        self.assertIn("нет колонки с датой", str(caught.exception))

    def test_bad_period_label(self):
        bare = self.period_csv("pages.csv", 1, 10)
        with self.assertRaises(SourceError):
            self.build(["google@last-month=" + bare])

    def test_localized_headers_and_engine_labels(self):
        path = os.path.join(self.tmp, "yandex.csv")
        with open(path, "w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh, delimiter=";")
            writer.writerow(["Дата", "Страница", "Переходы", "Показы"])
            for day in days(D(2025, 1, 1), D(2025, 3, 31)):
                writer.writerow([day.strftime("%d.%m.%Y"), "/blog/a/", 2, 40])
        result = self.build(["yandex=" + path])
        self.assertEqual(result["engine"], "yandex")
        self.assertEqual(self.page(result, "/blog/a/")["clicks_total"], 180)

    def test_several_engines_compare_each_edit_separately(self):
        self.repo.write("blog/a.md", 60)
        self.repo.commit("2025-03-15")
        g = daily_csv(os.path.join(self.tmp, "g.csv"), D(2025, 1, 1), D(2025, 6, 30),
                      lambda day: [("/blog/a/", 20, 900)])
        b = daily_csv(os.path.join(self.tmp, "b.csv"), D(2025, 1, 1), D(2025, 6, 30),
                      lambda day: [("/blog/a/", 1, 30)])
        result = self.build(["google=" + g, "bing=" + b])
        self.assertEqual(result["engine"], "google")
        change = self.page(result, "/blog/a/")["changes"][0]
        self.assertEqual(sorted(change["results"]), ["bing", "google"])
        self.assertTrue(any("google" in n for n in result["notes"]))


class TestWithoutGit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.repo = Repo(os.path.join(self.tmp, "content"), git=False)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_frontmatter_dates(self):
        self.repo.write("blog/a.md", 30, {"date": "2025-01-05", "lastmod": "2025-03-15"})
        pages, _ = load_pages(self.repo.root, SITE)
        # Отдельный каталог во временной папке: git его не видит.
        with mock.patch.object(timeline, "_git", return_value=None):
            result = timeline.build(pages, self.repo.root, SITE)
        row = result["pages"][0]
        self.assertEqual(row["published"], D(2025, 1, 5))
        self.assertEqual(row["published_source"], "frontmatter")
        self.assertIsNone(row["edits"])
        self.assertEqual(row["last_substantive_edit"], D(2025, 3, 15))
        self.assertIsNone(row["changes"][0]["lines"])
        self.assertTrue(any("не в git" in n for n in result["notes"]))

    def test_sitemap_lastmod_and_fake_lastmod(self):
        for name in ("a", "b", "c", "d", "e"):
            self.repo.write(f"blog/{name}.md", 30)
        pages, _ = load_pages(self.repo.root, SITE)
        real = [{"stamps": {SITE + "/blog/a/": "2025-04-01"}}]
        with mock.patch.object(timeline, "_git", return_value=None):
            result = timeline.build(pages, self.repo.root, SITE, sitemap_lastmods=real)
        row = next(p for p in result["pages"] if p["url"] == SITE + "/blog/a/")
        self.assertEqual((row["last_edit"], row["edit_source"]), (D(2025, 4, 1), "sitemap"))
        built = [{"stamps": {SITE + f"/blog/{n}/": "2025-06-30" for n in "abcde"}}]
        with mock.patch.object(timeline, "_git", return_value=None):
            result = timeline.build(pages, self.repo.root, SITE, sitemap_lastmods=built)
        self.assertTrue(all(p["last_edit"] is None for p in result["pages"]))
        self.assertTrue(any("дата сборки" in n for n in result["notes"]))

    def test_jsonld_dates(self):
        path = os.path.join(self.repo.root, "news", "item.html")
        os.makedirs(os.path.dirname(path))
        with open(path, "w", encoding="utf-8") as fh:
            fh.write('<html><head><title>Item</title><script type="application/ld+json">'
                     '{"@type":"Article","datePublished":"2024-11-02T09:00:00Z",'
                     '"dateModified":"2025-01-20"}</script></head><body><main><p>'
                     + "Lumenly lamp news. " * 40 + "</p></main></body></html>")
        pages, _ = load_pages(self.repo.root, SITE)
        with mock.patch.object(timeline, "_git", return_value=None):
            row = timeline.build(pages, self.repo.root, SITE)["pages"][0]
        self.assertEqual((row["published"], row["published_source"]),
                         (D(2024, 11, 2), "jsonld"))
        self.assertEqual(row["last_edit"], D(2025, 1, 20))


class TestCitationsAndHistory(Base):
    def test_cite_runs_and_doctor_history(self):
        self.repo.write("blog/a.md", 30)
        self.repo.write("blog/b.md", 30)
        self.repo.commit("2025-01-01")
        cite_path = os.path.join(self.tmp, "cite.json")
        with open(cite_path, "w", encoding="utf-8") as fh:
            json.dump({"date": "2025-05-01", "domain": "lumenly.example", "results": [
                {"prompt": "best lamp", "provider": "perplexity", "runs": 3,
                 "url_hits": {SITE + "/blog/a/": 2}}]}, fh)
        folder = os.path.join(self.tmp, "history", "runs")
        os.makedirs(folder)
        with open(os.path.join(folder, "2025-05-02T10-00-00.json"), "w") as fh:
            json.dump({"_saved": "2025-05-02T10:00:00+00:00",
                       "funnel": {"has_index": True, "steps": [],
                                  "not_indexed": [SITE + "/blog/b/"]}}, fh)
        result = self.build(cite_paths=[cite_path],
                            history_dir=os.path.join(self.tmp, "history"))
        a, b = self.page(result, "/blog/a/"), self.page(result, "/blog/b/")
        self.assertEqual(a["ai_citations"], [{"date": "2025-05-01", "hits": 2,
                                              "source": "cite.json"}])
        self.assertNotIn("ai_citations", b)
        self.assertEqual(a["index_history"], [{"date": "2025-05-02", "indexed": True}])
        self.assertEqual(b["index_history"], [{"date": "2025-05-02", "indexed": False}])
        rows = {r["url"]: r for r in timeline.csv_rows(result)}
        self.assertEqual((rows[SITE + "/blog/a/"]["ai_citations"],
                          rows[SITE + "/blog/b/"]["indexed"]), (2, "no"))


class TestCommand(Base):
    def setUp(self):
        super().setUp()
        for rel in ("blog/a.md", "guides/c.md"):
            self.repo.write(rel, 30)
        self.repo.commit("2025-01-01")
        self.repo.write("blog/a.md", 60)
        self.repo.commit("2025-03-15")
        self.perf = daily_csv(os.path.join(self.tmp, "gsc.csv"), D(2025, 1, 1),
                              D(2025, 6, 30),
                              lambda day: [("/blog/a/", 30 if day > D(2025, 3, 15) else 10,
                                            500), ("/elsewhere/", 40, 900)])

    def test_console_json_and_csv(self):
        out_json = os.path.join(self.tmp, "timeline.json")
        out_csv = os.path.join(self.tmp, "timeline.csv")
        code, printed = run("timeline", self.repo.root, "--site", SITE, "--search-performance", self.perf,
                            "--out", out_json, "--out", out_csv)
        self.assertEqual(code, 0, printed)
        self.assertIn("Когорты по месяцу публикации", printed)
        self.assertIn("выросло после правки — 1", printed)
        self.assertIn("Ни одного показа", printed)
        self.assertIn("/guides/", printed)
        self.assertIn("не доказательство причины", printed)
        with open(out_json, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["timeline"]["engine"], "google")
        self.assertEqual(len(data["timeline"]["pages"]), 2)
        with open(out_csv, encoding="utf-8") as fh:
            table = list(csv.DictReader(fh))
        self.assertEqual(tuple(table[0]), timeline.CSV_FIELDS)
        a = next(r for r in table if r["url"] == SITE + "/blog/a/")
        self.assertEqual((a["published"], a["last_edit_verdict"]), ("2025-01-01", "rose"))
        # Повторный запуск перезаписывает свою таблицу.
        code, _ = run("timeline", self.repo.root, "--site", SITE, "--out", out_csv)
        self.assertEqual(code, 0)

    def test_without_perf_it_says_what_to_add(self):
        code, printed = run("timeline", self.repo.root, "--site", SITE)
        self.assertEqual(code, 0)
        self.assertIn("добавь --search-performance", printed)

    def test_refuses_to_overwrite_a_foreign_csv(self):
        foreign = os.path.join(self.tmp, "keywords.csv")
        with open(foreign, "w") as fh:
            fh.write("keyword,volume\nlamp,10\n")
        code, _ = run("timeline", self.repo.root, "--site", SITE, "--out", foreign)
        self.assertEqual(code, 2)
        with open(foreign) as fh:
            self.assertIn("keyword", fh.read())

    def test_bad_inputs(self):
        for extra in (["--search-performance", os.path.join(self.tmp, "missing.csv")],
                      ["--sitemap", "https://lumenly.example/sitemap.xml"],
                      ["--out", os.path.join(self.tmp, "timeline.html")],
                      ["--window", "3"],
                      ["--history", self.perf]):
            code, _ = run("timeline", self.repo.root, "--site", SITE, *extra)
            self.assertEqual(code, 2, extra)

    def test_english_output_has_no_russian(self):
        try:
            code, printed = run("timeline", self.repo.root, "--site", SITE,
                                "--search-performance", self.perf, "--lang", "en")
        finally:
            i18n.set_lang("ru")
        self.assertEqual(code, 0)
        self.assertIn("correlation in time", printed)
        self.assertFalse(re.search(r"[А-Яа-яЁё]", printed), printed)


class TestParseDay(unittest.TestCase):
    def test_formats(self):
        for value in ("2025-03-04", "2025/03/04", "04.03.2025", "20250304",
                      "2025-03-04T10:00:00+03:00"):
            self.assertEqual(timeline.parse_day(value), D(2025, 3, 4), value)
        self.assertIsNone(timeline.parse_day("Lumenly"))
        self.assertIsNone(timeline.parse_day("2025-13-40"))


if __name__ == "__main__":
    unittest.main()
