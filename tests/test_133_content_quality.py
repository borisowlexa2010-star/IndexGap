# -*- coding: utf-8 -*-
"""
Проверки содержания на размеченном корпусе: пятнадцать языков, сотни случаев.

Язык, правила текста, сверка фактов и следы сгенерированного текста — ядро
пакета, и ошибаются в них и машины, и люди. Здесь каждая проверка получает
случаи, на которых обязана сработать (ответ модели, поле шаблона, кракозябры,
латинская «c» в русском слове, транспонированные цифры цены, чужая валюта,
не та дата), и случаи, на которых обязана промолчать: чистый текст, законные
повторы, цитаты, таблицы, числа в местных записях (`1 234,5`, `1.234,5`,
`١٢٣٤`, `१,२३४`, `１２３４`), даты в местном формате.

Корпус — `tests/content_corpus.py`. Страницы корпуса собираются в сайты и
проходят настоящий `indexgap check` (через `api.check`), а не отдельные
функции: так видно и то, что находку не съела сводка шаблона или фильтр.
Провал называет случай: код, язык, ожидание и почему.
"""

import csv
import html as htmlmod
import os
import shutil
import sys
import tempfile
import unittest
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import language  # noqa: F401,E402  — закрепляет русский язык вывода
import content_corpus as corpus  # noqa: E402

from indexgap import api, checks, findings, repair, report  # noqa: E402

SITE = "https://lumenly.example"
FACT_CODES = {"unsupported-number", "check-by-eye"}


def _page(case, alternates="") -> str:
    description = case.description or case.title
    return (f'<!doctype html><html lang="{case.html_lang}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width">'
            f'<title>{htmlmod.escape(case.title, quote=False)}</title>'
            f'<meta name="description" content="{htmlmod.escape(description)}">{alternates}</head>'
            f'<body><main><h1>{htmlmod.escape(case.h1, quote=False)}</h1>{case.body}'
            f'</main></body></html>')


def run_site(cases: list) -> dict:
    """Сайт из случаев, прогон `indexgap check`: {адрес: {коды}}."""
    root = tempfile.mkdtemp(prefix="indexgap-cq-")
    try:
        links = "".join(f'<li><a href="/{c.cid}/">{c.cid}</a></li>' for c in cases)
        with open(os.path.join(root, "index.html"), "w", encoding="utf-8") as fh:
            fh.write('<!doctype html><html lang="en"><head><meta charset="utf-8">'
                     '<title>Lumenly lamps catalogue</title></head><body><main>'
                     f'<h1>Lumenly lamps</h1><ul>{links}</ul></main></body></html>')
        # Страницы группы с кодом hreflang — языковые версии друг друга.
        alternates = "".join(f'<link rel="alternate" hreflang="{c.hreflang}" href="{SITE}/{c.cid}/">'
                             for c in cases if c.hreflang)
        for case in cases:
            os.makedirs(os.path.join(root, case.cid))
            with open(os.path.join(root, case.cid, "index.html"), "w", encoding="utf-8") as fh:
                fh.write(_page(case, alternates if case.hreflang else ""))
        args = []
        rows = [c for c in cases if c.row is not None]
        if rows:
            columns = sorted({k for c in rows for k in c.row})
            path = os.path.join(root, "..", os.path.basename(root) + "-rows.csv")
            with open(path, "w", encoding="utf-8", newline="") as fh:
                writer = csv.DictWriter(fh, ["keyword", "slug"] + columns)
                writer.writeheader()
                for c in rows:
                    writer.writerow({"keyword": c.cid, "slug": c.cid, **c.row})
            args = ["--dataset", path]
        try:
            result = api.check(root, site=SITE, args=args)
        finally:
            if rows:
                os.remove(path)
    finally:
        shutil.rmtree(root, True)
    found = defaultdict(set)
    for issue in result["issues"]:
        found[issue["url"]].add(issue["code"])
    return found


_RESULTS = {}


def results() -> tuple:
    """(случаи, {cid: {коды}}) — сайты собираются один раз на весь прогон."""
    if not _RESULTS:
        cases = corpus.all_cases()
        groups = defaultdict(list)
        for case in cases:
            key = case.group or ("facts" if case.row is not None else "single")
            groups[key].append(case)
        codes = {}
        for key, members in sorted(groups.items()):
            found = run_site(members)
            for case in members:
                codes[case.cid] = found.get(f"{SITE}/{case.cid}/", set())
        _RESULTS["cases"], _RESULTS["codes"] = cases, codes
    return _RESULTS["cases"], _RESULTS["codes"]


def fired(case, codes: dict) -> bool:
    got = codes[case.cid]
    if case.code == "fact":
        return bool(got & FACT_CODES)
    return case.code in got


def rates(cases: list, codes: dict) -> dict:
    """{код: (случаев +, ложных пропусков, случаев −, ложных тревог)}."""
    out = defaultdict(lambda: [0, 0, 0, 0])
    for case in cases:
        hit = fired(case, codes)
        row = out[case.code]
        if case.expect:
            row[0] += 1
            row[1] += not hit
        else:
            row[2] += 1
            row[3] += hit
    return {code: tuple(v) for code, v in out.items()}


class CorpusShape(unittest.TestCase):
    """Корпус такой, как обещано: сотни случаев, десять языков и больше, обе стороны."""

    def test_size_and_languages(self):
        cases = corpus.all_cases()
        self.assertGreaterEqual(len(cases), 400)
        self.assertGreaterEqual(len({c.lang for c in cases}), 10)
        by_code = defaultdict(lambda: [0, 0])
        for case in cases:
            by_code[case.code][case.expect] += 1
        for code, (negative, positive) in by_code.items():
            with self.subTest(code=code):
                self.assertGreater(positive, 0)
                self.assertGreater(negative, 0)

    def test_ids_are_unique_and_names_are_made_up(self):
        cases = corpus.all_cases()
        self.assertEqual(len({c.cid for c in cases}), len(cases))
        for case in cases:
            self.assertNotIn(".com", case.body + case.title)

    def test_codes_are_registered(self):
        for code in {c.code for c in corpus.all_cases()} - {"fact"}:
            with self.subTest(code=code):
                self.assertIn(code, checks.CODE_WEIGHT)
                self.assertIn(code, report.CODE_HELP)
                self.assertIn(code, repair.FIX)
                self.assertTrue(findings.family_of(code))


class ContentQuality(unittest.TestCase):
    """Каждый случай корпуса — свой subTest: провал называет код, язык и причину."""

    @classmethod
    def setUpClass(cls):
        cls.cases, cls.codes = results()

    def check(self, code):
        cases = [c for c in self.cases if c.code == code]
        self.assertTrue(cases, code)
        for case in cases:
            with self.subTest(case=case.label()):
                got = sorted(self.codes[case.cid])
                if case.expect:
                    self.assertTrue(fired(case, self.codes), f"не сработало; на странице: {got}")
                else:
                    self.assertFalse(fired(case, self.codes), f"ложная тревога; на странице: {got}")

    def test_llm_leftover(self):
        self.check("llm-leftover")

    def test_unfilled_slot(self):
        self.check("unfilled-slot")

    def test_mojibake(self):
        self.check("mojibake")

    def test_mixed_script_word(self):
        self.check("mixed-script-word")

    def test_markdown_leftover(self):
        self.check("markdown-leftover")

    def test_title_h1_mismatch(self):
        self.check("title-h1-mismatch")

    def test_lang_script_mismatch(self):
        self.check("lang-script-mismatch")

    def test_lang_text_mismatch(self):
        self.check("lang-text-mismatch")

    def test_answer_preamble(self):
        self.check("answer-preamble")

    def test_img_alt_filler(self):
        self.check("img-alt-filler")

    def test_broken_link(self):
        self.check("broken-link")

    def test_facts_against_the_dataset(self):
        self.check("fact")

    def test_same_opening(self):
        self.check("same-opening")

    def test_thin(self):
        self.check("thin")

    def test_template_skeleton(self):
        self.check("template-skeleton")

    def test_fact_drift_between_translations(self):
        self.check("fact-drift")

    def test_hreflang_lang_mismatch(self):
        self.check("hreflang-lang-mismatch")

    def test_no_check_has_false_alarms_or_misses(self):
        # Сводка по всем кодам сразу: ни одной ложной тревоги и ни одного пропуска.
        table = rates(self.cases, self.codes)
        bad = {code: r for code, r in table.items() if r[1] or r[3]}
        self.assertEqual(bad, {})


if __name__ == "__main__":
    unittest.main()
