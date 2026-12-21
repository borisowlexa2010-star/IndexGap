# -*- coding: utf-8 -*-
"""
Русская версия сайта документации: docs/ru/.

Сайт собирает `tools/build_docs.py`, и русская ветка — те же страницы
проверок и команд, что английская, под ru/. Здесь проверяется то, что легко
сломать незаметно: у каждого кода реестра есть русский текст «зачем», у каждой
проверки и команды — русская страница, страницы пары ссылаются друг на друга
взаимными hreflang с x-default на английскую, а у русских страниц `lang="ru"`
и canonical на себя.
"""

import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import language  # noqa: F401,E402  — закрепляет русский язык вывода
import nonetwork  # noqa: F401,E402  — запрещает тестам выход в сеть

from helpers import needs_repo_files  # noqa: E402
from indexgap import findings, findings_ru  # noqa: E402

DOCS = os.path.join(ROOT, "docs")
SITE = "https://borisowlexa2010-star.github.io/IndexGap"
CYRILLIC = re.compile(r"[а-яё]", re.I)
ALT = re.compile(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)">')
CANON = re.compile(r'<link rel="canonical" href="([^"]+)">')


def _read(rel: str) -> str:
    with open(os.path.join(DOCS, rel), encoding="utf-8") as fh:
        return fh.read()


def _html(folder: str) -> list:
    path = os.path.join(DOCS, folder)
    return sorted(name for name in os.listdir(path) if name.endswith(".html"))


class TestRussianWhy(unittest.TestCase):
    """Русский «зачем» — у каждого кода реестра, и только у них."""

    def test_every_finding_has_a_russian_why(self):
        missing = [code for code in findings.TABLE if not findings.WHY_RU.get(code, "").strip()]
        self.assertEqual(missing, [], "коды без русского WHY_RU: добавь их в "
                                      "indexgap/findings_ru.py")

    def test_no_russian_why_for_a_code_that_does_not_exist(self):
        self.assertEqual(sorted(set(findings_ru.WHY_RU) - set(findings.TABLE)), [])

    def test_russian_why_is_russian_and_not_the_english_text(self):
        for code, text in findings.WHY_RU.items():
            with self.subTest(code=code):
                self.assertRegex(text, CYRILLIC)
                self.assertNotEqual(text, findings.WHY[code])
                # Текст экранируется при сборке: HTML-сущности и теги разметки
                # в нём показались бы читателю буквально.
                self.assertNotRegex(re.sub(r"`[^`]*`", "", text), r"&[a-z]+;|</?(?:code|b|i|a)\b",
                                    "разметка — только `код`, без HTML")

    def test_finding_record_carries_the_russian_why(self):
        self.assertEqual(findings.get("noindex").why_ru, findings.WHY_RU["noindex"])

    def test_every_family_has_a_russian_title(self):
        slugs = [f[0] for f in findings.FAMILIES]
        self.assertEqual([f[0] for f in findings.FAMILIES_RU], slugs)
        for slug, title, intro, codes in findings.FAMILIES_RU:
            with self.subTest(slug=slug):
                self.assertRegex(title + intro, CYRILLIC)
                self.assertEqual(codes, dict((f[0], f[3]) for f in findings.FAMILIES)[slug])


@needs_repo_files("docs/ru/index.html")
class TestRussianTree(unittest.TestCase):
    """Собранный docs/: каждая английская страница проверки и команды — в паре."""

    def test_every_check_and_command_has_a_russian_page(self):
        for folder in ("checks", "commands"):
            with self.subTest(folder=folder):
                self.assertEqual(_html(os.path.join("ru", folder)), _html(folder))
        for code in findings.TABLE:
            self.assertTrue(os.path.exists(os.path.join(DOCS, "ru", "checks", f"{code}.html")),
                            code)

    def test_russian_pages_are_russian_with_a_self_canonical(self):
        pages = ["ru/index.html"] + [f"ru/{folder}/{name}" for folder in ("checks", "commands")
                                     for name in _html(os.path.join("ru", folder))]
        for rel in pages:
            with self.subTest(page=rel):
                text = _read(rel)
                self.assertIn('<html lang="ru">', text)
                self.assertEqual(CANON.findall(text), [f"{SITE}/{rel}"])
                title = re.search(r"<title>(.*?)</title>", text).group(1)
                desc = re.search(r'<meta name="description" content="([^"]*)"', text).group(1)
                self.assertRegex(title + desc, CYRILLIC)
                self.assertIn('class="lang"', text, "нет переключателя языка")

    def test_hreflang_pairs_are_reciprocal(self):
        pairs = [("index.html", "ru/index.html"), ("guide.html", "guide.ru.html")]
        for folder in ("checks", "commands"):
            pairs += [(f"{folder}/{n}", f"ru/{folder}/{n}") for n in _html(folder)]
        for en, ru in pairs:
            with self.subTest(pair=en):
                expected = {"en": f"{SITE}/{en}", "ru": f"{SITE}/{ru}",
                            "x-default": f"{SITE}/{en}"}
                for rel in (en, ru):
                    self.assertEqual(dict(ALT.findall(_read(rel))), expected, rel)

    def test_english_pages_link_to_russian(self):
        text = _read("checks/noindex.html")
        self.assertIn('href="../ru/checks/noindex.html" hreflang="ru"', text)
        self.assertIn('<html lang="en">', text)

    def test_sitemap_lists_russian_pages_with_alternates(self):
        sitemap = _read("sitemap.xml")
        self.assertIn('xmlns:xhtml="http://www.w3.org/1999/xhtml"', sitemap)
        self.assertIn(f"<loc>{SITE}/ru/checks/noindex.html</loc>", sitemap)
        self.assertIn(f"<loc>{SITE}/ru/index.html</loc>", sitemap)
        self.assertIn(f'hreflang="ru" href="{SITE}/ru/commands/check.html"', sitemap)

    def test_russian_why_is_on_the_russian_page(self):
        text = _read("ru/checks/robots-blocks-all.html")
        first = findings.WHY_RU["robots-blocks-all"].split(".")[0]
        self.assertIn(first, text)


if __name__ == "__main__":
    unittest.main()
