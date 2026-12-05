# -*- coding: utf-8 -*-
"""
Наряды на починку: что в них сказано и где чинить.

Собрано из:
- test_repair.py — Наряды на починку.
- test_briefs_source.py — Наряд для проекта-генератора: чинят источник, а не собранный файл.
"""

import contextlib
import io
import os
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода

from indexgap import cli, core, repair
from indexgap.core import SourceError


# ============================================================================
# test_repair.py
#
# Наряды на починку.
#
# Отчёт отвечает на вопрос «что со мной не так». Наряд — на вопрос «что мне
# сделать». Между ними на живом каталоге из 2 970 страниц разница в две тысячи
# строк, и вся она — в трёх правилах раскладки, которые здесь и закрепляются:
#
#   * свойство шаблона — один наряд, а не три тысячи;
#   * дубли чинятся группой: наряд на одну страницу из группы бесполезен,
#     в одиночку её не починить;
#   * свойства сайта живут отдельно от страниц.
#
# И главное обещание, ради которого команда вообще написана так, а не иначе:
# **пакет не пишет текст**. Он формулирует задачу и перечисляет данные, из
# которых её решают. Если бы числа на страницу подставлял сам пакет, главная
# его проверка — сверка чисел со строкой датасета — проверяла бы себя саму
# и всегда была бы зелёной.
# ============================================================================


SITE = "https://example.com"


def html(title, body, description="описание страницы для проверки длины " * 3):
    return (f'<!doctype html><html lang="ru"><head><title>{title}</title>'
            f'<meta name="description" content="{description}">'
            f'</head><body><main><h1>{title}</h1><p>{body}</p>'
            f'<a href="/">Главная</a></main></body></html>')


class Fixture(unittest.TestCase):
    def pages(self, files):
        root = tempfile.mkdtemp(prefix="indexgap-repair-")
        self.addCleanup(shutil.rmtree, root, True)
        for rel, text in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        loaded, _ = core.load_pages(root, SITE)
        self.root = root
        return loaded

    def outdir(self):
        out = tempfile.mkdtemp(prefix="indexgap-briefs-")
        self.addCleanup(shutil.rmtree, out, True)
        return out

    def kinds(self, briefs):
        return sorted(b["kind"] for b in briefs)

    def named(self, briefs, name):
        for brief in briefs:
            if brief["name"] == name:
                return brief
        self.fail(f"нет наряда {name}: есть {[b['name'] for b in briefs]}")


# ── раскладка ─────────────────────────────────────────────────────────────────

class TestPlacement(Fixture):
    def test_a_template_wide_finding_becomes_one_brief_not_three_thousand(self):
        """
        На живом каталоге `no-question-headings` сработал на 2 919 страницах
        из 2 970. Наряд на каждую — это 2 919 заданий переписать один шаблон.
        """
        pages = self.pages({f"p{i}/index.html": html(f"Стр {i}", "текст " * 50)
                            for i in range(5)})
        issues = [("info", p.url, "no-question-headings", "нет вопросов")
                  for p in pages]
        notes = ["`no-question-headings` — на 5 страницах из 5 (100%)"]
        briefs = repair.build(pages, {"issues": issues}, template_notes=notes)

        self.assertEqual(self.kinds(briefs), ["template"])
        body = self.named(briefs, "_template.md")["body"]
        self.assertIn("no-question-headings", body)
        self.assertIn("подзаголовков как вопросы", body)

    def test_a_page_keeps_its_own_findings_when_the_template_is_also_broken(self):
        """Свой дефект страницы не должен исчезать вместе с дефектом шаблона."""
        pages = self.pages({f"p{i}/index.html": html(f"Стр {i}", "текст " * 50)
                            for i in range(3)})
        issues = ([("info", p.url, "no-question-headings", "нет вопросов")
                   for p in pages]
                  + [("critical", pages[0].url, "orphan", "нет входящих ссылок")])
        briefs = repair.build(pages, {"issues": issues},
                              template_notes=["`no-question-headings` — на 3 из 3"])
        page_briefs = [b for b in briefs if b["kind"] == "page"]
        self.assertEqual(len(page_briefs), 1)
        self.assertIn("orphan", page_briefs[0]["body"])
        # …но повтор находки шаблона в персональный наряд не просачивается.
        self.assertNotIn("no-question-headings", page_briefs[0]["body"])

    def test_duplicates_get_one_brief_per_group_not_per_page(self):
        """
        588 почти-дублей живого каталога — это 72 группы. Наряд выписывается
        на группу: одну страницу из группы починить нельзя в принципе.
        """
        pages = self.pages({f"p{i}/index.html": html("Виза", "текст " * 50)
                            for i in range(4)})
        by_url = {p.url: p for p in pages}
        near = [(by_url[pages[0].url], by_url[pages[1].url], 0.95),
                (by_url[pages[1].url], by_url[pages[2].url], 0.93)]
        issues = [("warning", pages[0].url, "near-duplicate", "почти дубль")]
        briefs = repair.build(pages, {"issues": issues, "duplicates": near})

        groups = [b for b in briefs if b["kind"] == "group"]
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["count"], 3)          # p0, p1, p2 — один кластер
        self.assertNotIn("page", self.kinds(briefs))

    def test_the_group_brief_keeps_ordinary_links(self):
        """
        Раньше наряд запрещал связывать дубли ссылками. В каталоге группа
        почти-дублей — это и есть соседние страницы раздела: убери ссылки —
        и получишь сирот. Ссылка не делает страницы разными, но и не вредит.
        """
        pages = self.pages({f"p{i}/index.html": html("Виза", "текст " * 50)
                            for i in range(2)})
        briefs = repair.build(pages, {"issues": [], "duplicates":
                                      [(pages[0], pages[1], 0.99)]})
        self.assertIn("Обычные ссылки на соседние страницы и хабы оставь",
                      briefs[0]["body"])

    def test_site_level_findings_do_not_land_on_pages(self):
        pages = self.pages({"p/index.html": html("Стр", "текст " * 50)})
        issues = [("critical", "", "robots-blocks-all", "сайт закрыт"),
                  ("warning", "", "ai-crawler-blocked", "GPTBot закрыт")]
        briefs = repair.build(pages, {"issues": issues})
        self.assertEqual(self.kinds(briefs), ["site"])
        self.assertEqual(self.named(briefs, "_site.md")["count"], 2)

    def test_a_stale_year_stays_in_the_site_brief(self):
        """
        У находки появился адрес раздела. Наряд на страницу по нему — наряд на
        страницу, которой может не быть, а если она есть — чинить надо не её.
        """
        pages = self.pages({"plumbing/index.html": html("Раздел", "текст " * 50)})
        issues = [("warning", "/plumbing/", "stale-year",
                   "у 6 из 6 страниц раздела /plumbing/ в заголовке прошлый год")]
        briefs = repair.build(pages, {"issues": issues})
        self.assertEqual(self.kinds(briefs), ["site"])
        self.assertEqual(self.named(briefs, "_site.md")["count"], 1)

    def test_a_weak_similarity_does_not_make_a_group(self):
        """Порог группы — тот же, по которому выписана находка."""
        pages = self.pages({f"p{i}/index.html": html("Виза", "текст " * 50)
                            for i in range(2)})
        briefs = repair.build(pages, {"issues": [], "duplicates":
                                      [(pages[0], pages[1], 0.5)]})
        self.assertEqual(briefs, [])


# ── содержание наряда ─────────────────────────────────────────────────────────

class TestWhatTheBriefSays(Fixture):
    def brief_for(self, code, message="что-то не так", **kw):
        pages = self.pages({"p/index.html": html("Стр", "текст " * 50)})
        briefs = repair.build(pages, {"issues": [("critical", pages[0].url,
                                                  code, message)]}, **kw)
        return self.named(briefs, "p.md")

    def test_every_finding_carries_an_imperative_what_to_do(self):
        """
        Описание кода объясняет, что случилось. Наряд обязан сказать,
        что с этим сделать, — иначе это тот же отчёт другими словами.
        """
        for code in sorted(repair.FIX):
            self.assertTrue(repair._fix(code).strip(), code)

    def test_the_dataset_row_is_quoted_as_the_only_source_of_numbers(self):
        """
        Ради этого абзаца команда и написана без генерации: числа берутся
        из строки данных, а не выдумываются тем, кто пишет текст.
        """
        pages = self.pages({"p/index.html": html("Стр", "текст " * 50)})
        rows = {pages[0].url: {"keyword": "виза в таиланд",
                               "срок": "30 дней", "пусто": "  "}}
        briefs = repair.build(pages, {"issues": [
            ("critical", pages[0].url, "unsupported-number", "числа 45 нет")]},
            rows_by_key=rows)
        body = self.named(briefs, "p.md")["body"]
        self.assertIn("срок: 30 дней", body)
        self.assertIn("единственный источник чисел", body)
        self.assertNotIn("пусто", body)           # пустые колонки — шум

    def test_without_a_dataset_it_does_not_demand_checking_numbers_against_it(self):
        """Непроверяемое требование хуже отсутствующего."""
        body = self.brief_for("thin")["body"]
        self.assertNotIn("нет в строке датасета", body)

    def test_the_thresholds_are_the_ones_the_finding_was_written_by(self):
        """
        «Почини до 250 слов» там, где проверка требует 400, — это наряд,
        который не закроется никогда.
        """
        body = self.brief_for("thin", cfg={"thin_words": 400})["body"]
        self.assertIn("400", body)
        self.assertNotIn("250", body)

    def test_the_file_path_is_relative_to_the_project(self):
        pages = self.pages({"deep/p/index.html": html("Стр", "текст " * 50)})
        briefs = repair.build(pages, {"issues": [
            ("critical", pages[0].url, "orphan", "нет ссылок")]}, root=self.root)
        self.assertIn("Файл: `deep/p/index.html`", briefs[0]["body"])
        self.assertNotIn(self.root, briefs[0]["body"])

    def test_an_unknown_code_still_gets_a_brief(self):
        """
        Новый код проверки не должен молча выпадать из нарядов: находка
        без «что делать» — всё ещё находка, которую надо увидеть.
        """
        brief = self.brief_for("совершенно-новый-код", "новая находка")
        self.assertIn("новая находка", brief["body"])


# ── раскладка по файлам ───────────────────────────────────────────────────────

class TestWriting(Fixture):
    def make(self, count):
        pages = self.pages({f"p{i}/index.html": html(f"Стр {i}", "текст " * 50)
                            for i in range(count)})
        levels = ["info", "warning", "critical"]
        issues = [(levels[i % 3], p.url, "no-h1", "нет H1")
                  for i, p in enumerate(pages)]
        return repair.build(pages, {"issues": issues})

    def test_the_limit_keeps_the_heaviest(self):
        """
        892 наряда — это не список задач, это второй отчёт. Предел режет
        по тяжести, а не по алфавиту, иначе первым чинят info.
        """
        briefs = self.make(9)
        out = self.outdir()
        result = repair.write(briefs, out, limit=3)
        self.assertEqual(len(result["written"]), 3)
        self.assertEqual(result["skipped"], 6)
        for name in result["written"]:
            with open(os.path.join(out, name), encoding="utf-8") as fh:
                self.assertIn("critical", fh.read())

    def test_shared_briefs_are_never_cut_by_the_limit(self):
        """Наряд на шаблон — самый ценный: он один заменяет тысячи."""
        pages = self.pages({f"p{i}/index.html": html(f"Стр {i}", "текст " * 50)
                            for i in range(3)})
        issues = [("critical", p.url, "no-h1", "нет H1") for p in pages]
        briefs = repair.build(pages, {"issues": issues},
                              template_notes=["`no-title` — на 3 из 3"])
        out = self.outdir()
        result = repair.write(briefs, out, limit=1)
        self.assertIn("_template.md", result["written"])
        self.assertEqual(len(result["written"]), 2)

    def test_a_brief_is_a_report_and_gets_overwritten(self):
        """
        Правки человека живут в страницах. Если бы наряды дописывались,
        второй прогон складывал бы устаревшие задания поверх новых.
        """
        out = self.outdir()
        repair.write(self.make(1), out, limit=0)
        path = os.path.join(out, "p0.md")
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("\nя тут поработал\n")
        repair.write(self.make(1), out, limit=0)
        with open(path, encoding="utf-8") as fh:
            self.assertNotIn("я тут поработал", fh.read())

    def test_the_file_says_it_is_generated(self):
        out = self.outdir()
        repair.write(self.make(1), out, limit=0)
        with open(os.path.join(out, "p0.md"), encoding="utf-8") as fh:
            self.assertTrue(fh.read().startswith(repair.HEADER))

    def test_no_directory_is_an_explained_error(self):
        with self.assertRaises(SourceError):
            repair.write(self.make(1), "", limit=0)


# ── команда ───────────────────────────────────────────────────────────────────

class TestCommand(Fixture):
    def run_cli(self, argv):
        out = io.StringIO()
        with mock.patch.object(sys, "stdout", out):
            code = cli.main(argv)
        return code, out.getvalue()

    def site(self):
        root = self.pages({f"p{i}/index.html": html(f"Стр {i}", "текст " * 50)
                           for i in range(3)}) and self.root
        return root

    def test_a_dry_run_writes_nothing(self):
        """
        Как и `notify`, и `cite`: команда, создающая файлы, по умолчанию
        показывает, что сделает, и не делает.
        """
        root, out = self.site(), self.outdir()
        code, printed = self.run_cli(["brief", root, "--site", SITE,
                                      "--out-dir", out, "--lang", "ru"])
        self.assertEqual(code, 0)
        self.assertEqual(os.listdir(out), [])
        self.assertIn("пробный прогон", printed)

    def test_write_lays_the_briefs_out(self):
        root, out = self.site(), self.outdir()
        code, printed = self.run_cli(["brief", root, "--site", SITE,
                                      "--out-dir", out, "--write", "--lang", "ru"])
        self.assertEqual(code, 0)
        self.assertTrue(os.listdir(out))
        self.assertIn("Записано", printed)

    def test_the_briefs_repeat_the_findings_of_check(self):
        """
        Наряды выписываются по тем же находкам, что попадают в отчёт.
        Считай их `brief` сам — он бы со временем разошёлся с `check`.
        """
        root, out = self.site(), self.outdir()
        self.run_cli(["brief", root, "--site", SITE, "--out-dir", out,
                      "--write", "--limit", "0", "--lang", "ru"])
        written = []
        for base, _dirs, files in os.walk(out):
            written += [os.path.join(base, f) for f in files]
        text = "".join(pathlib.Path(p).read_text(encoding="utf-8") for p in written)

        report_dir = self.outdir()
        self.run_cli(["check", root, "--site", SITE, "--lang", "ru",
                      "--out", os.path.join(report_dir, "r.html")])
        import json
        with open(os.path.join(report_dir, "r.json"), encoding="utf-8") as fh:
            issues = json.load(fh)["issues"]
        for issue in issues:
            self.assertIn(issue["code"], text, issue["code"])


# ============================================================================
# test_briefs_source.py
#
# Наряд для проекта-генератора: чинят источник, а не собранный файл.
#
# Ревьюер прошёл весь цикл агентом на проекте, где `generate.py` стирает и
# заново пишет `out/`. Наряды указывали `Файл: plumbing/dallas/index.html` —
# путь от каталога страниц, которого из корня проекта не существует, — и ни
# словом не говорили, что файл собранный: правка в нём живёт до следующей
# сборки. Команда проверки в конце наряда теряла `--dataset`, и выдуманные
# числа «исчезали». Групповой наряд советовал склеить canonical'ом
# двадцать четыре настоящие городские страницы из разных строк датасета.
# ============================================================================


def html_briefssource(title, body, lang="ru"):
    return (f'<!doctype html><html lang="{lang}"><head><title>{title}</title>'
            f'<meta name="description" content="Описание страницы {title} для проверки длины '
            f'описания в выдаче поисковика"></head><body><main><h1>{title}</h1><p>{body}</p>'
            f'<a href="/">Главная</a></main></body></html>')


class FixtureBriefsSource(unittest.TestCase):
    def setUp(self):
        self.project = tempfile.mkdtemp(prefix="indexgap-gen-project-")
        self.addCleanup(shutil.rmtree, self.project, True)
        self.cwd = os.getcwd()
        os.chdir(self.project)
        self.addCleanup(os.chdir, self.cwd)

    def write(self, rel, text):
        path = os.path.join(self.project, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def pages(self):
        return core.load_pages(os.path.join(self.project, "out"), SITE)[0]


class PageBriefs(FixtureBriefsSource):
    def brief(self, **kw):
        self.write("out/index.html", html_briefssource("Главная", "текст " * 300))
        self.write("out/plumbing/dallas/index.html", html_briefssource("Сантехник в Далласе", "коротко"))
        pages = self.pages()
        issues = [("warning", SITE + "/plumbing/dallas/", "thin", "мало текста")]
        briefs = repair.build(pages, {"issues": issues, "duplicates": []},
                              root=os.path.join(self.project, "out"), **kw)
        return next(b for b in briefs if b["kind"] == "page")["body"]

    def test_the_file_path_is_from_the_project_root(self):
        self.assertIn("`out/plumbing/dallas/index.html`", self.brief())

    def test_a_built_file_says_to_fix_the_source(self):
        body = self.brief()
        self.assertIn("собранный файл", body)
        self.assertIn("пересобери", body)

    def test_the_verify_command_is_the_one_that_found_it(self):
        body = self.brief(verify="indexgap check out --site https://example.com "
                                 "--dataset data/pages.csv")
        self.assertIn("--dataset data/pages.csv", body)

    def test_thin_never_advises_closing_the_page(self):
        body = self.brief()
        self.assertNotIn("убери из индекса", body)
        self.assertIn("checks.thin_words", body)

    def test_an_unmatched_page_is_told_its_numbers_were_not_checked(self):
        body = self.brief(rows_by_key={SITE + "/other/": {"keyword": "x"}})
        self.assertIn("не сопоставлена", body)
        self.assertNotIn("ни одного числа, которого нет в строке датасета", body)


class GroupBriefs(FixtureBriefsSource):
    def group(self, rows=None, langs=("ru", "ru")):
        self.write("out/index.html", html_briefssource("Главная", "текст " * 300))
        for name, lang in zip(("austin", "dallas"), langs):
            self.write(f"out/plumbing/{name}/index.html",
                       html_briefssource(f"Сантехник {name}", "одинаковый текст шаблона " * 60, lang))
        pages = {p.url: p for p in self.pages()}
        a, b = pages[SITE + "/plumbing/austin/"], pages[SITE + "/plumbing/dallas/"]
        briefs = repair.build(list(pages.values()), {"issues": [], "duplicates": [(a, b, 0.96)]},
                              rows_by_key=rows, root=os.path.join(self.project, "out"))
        return next(x for x in briefs if x["kind"] == "group")["body"]

    def test_pages_from_different_rows_are_never_canonicalised_together(self):
        body = self.group(rows={SITE + "/plumbing/austin/": {"city": "Austin"},
                                SITE + "/plumbing/dallas/": {"city": "Dallas"}})
        self.assertIn("разных строк", body)
        self.assertNotIn("поставь canonical", body)

    def test_the_group_shows_how_alike_each_page_is(self):
        self.assertIn("96%", self.group())

    def test_sibling_links_are_kept(self):
        body = self.group()
        self.assertNotIn("Связывать их ссылками между собой нельзя", body)

    def test_language_versions_are_a_missing_translation(self):
        body = self.group(langs=("ru", "de"))
        self.assertIn("перевод", body)
        self.assertNotIn("поставь canonical", body)


class Cli(FixtureBriefsSource):
    def test_brief_writes_the_full_check_command(self):
        self.write("out/index.html", html_briefssource("Главная", "текст " * 300))
        self.write("out/a/index.html", html_briefssource("Страница А", "коротко"))
        self.write("data/pages.csv", "keyword,price\nстраница а,100\n")
        with contextlib.redirect_stdout(io.StringIO()):
            code = cli.main(["brief", "out", "--site", SITE, "--dataset", "data/pages.csv",
                             "--write", "--out-dir", "briefs"])
        self.assertEqual(code, 0)
        text = pathlib.Path(self.project, "briefs", "a.md").read_text(encoding="utf-8")
        self.assertIn("indexgap check out --site https://example.com/ --dataset data/pages.csv",
                      text)


if __name__ == "__main__":
    unittest.main()


class StableGroupNames(FixtureBriefsSource):
    def test_a_group_keeps_its_file_name_when_another_group_appears(self):
        self.write("out/index.html", html_briefssource("Главная", "текст " * 300))
        for name in ("a", "b", "x", "y"):
            self.write(f"out/{name}/index.html", html_briefssource(f"Страница {name}", "текст шаблона " * 60))
        pages = {p.url: p for p in self.pages()}
        p = lambda n: pages[f"{SITE}/{n}/"]
        root = os.path.join(self.project, "out")

        def names(pairs):
            briefs = repair.build(list(pages.values()), {"issues": [], "duplicates": pairs},
                                  root=root)
            return sorted(b["name"] for b in briefs if b["kind"] == "group")

        before = names([(p("x"), p("y"), 0.95)])
        after = names([(p("a"), p("b"), 0.95), (p("x"), p("y"), 0.95)])
        # Новая группа a+b раньше сдвигала нумерацию: x+y из group-001 в group-002.
        self.assertTrue(set(before) <= set(after), (before, after))


if __name__ == "__main__":
    unittest.main()
