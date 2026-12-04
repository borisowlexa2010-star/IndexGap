# -*- coding: utf-8 -*-
"""
Реестр находок не расходится с кодом.

Код находки вписывается руками в несколько таблиц: вес (`checks.CODE_WEIGHT`),
описание (`report.CODE_HELP`), починка (`repair.FIX`), текст «зачем» и
семейство на сайте документации (`tools/build_docs.py` WHY,
`indexgap.findings.FAMILIES`). Обзор перед 2.0 нашёл 44 кода без веса —
`robots-blocks-all` сортировался после мелочей — и девять кодов `diff` без
описания и починки. Этот тест собирает все коды, которые пакет может выдать,
прямо из исходников и требует от каждого полный набор записей, а от таблиц —
отсутствия мёртвых кодов.
"""

import ast
import importlib.util
import os
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import language  # noqa: F401,E402  — закрепляет русский язык вывода
import nonetwork  # noqa: F401,E402  — запрещает тестам выход в сеть

from indexgap import checks, cli, findings, portfolio, repair, report  # noqa: E402

CODE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)+$|^[a-z]+$")
LEVEL = re.compile(r"""["'](?:critical|warning|info)["']|\blevel\b""")

# Осознанные исключения: (таблица, код) → почему. Пусто — значит исключений нет;
# новое вписывается сюда только с комментарием, а не чтобы тест позеленел.
EXCEPTIONS = {}


def _docs():
    """tools/build_docs.py как модуль — так же его грузит test_regressions."""
    spec = importlib.util.spec_from_file_location("build_docs_registry",
                                                  ROOT / "tools" / "build_docs.py")
    module = importlib.util.module_from_spec(spec)
    saved = os.environ.get("INDEXGAP_LANG")
    try:
        spec.loader.exec_module(module)
    finally:
        # build_docs ставит английский по умолчанию — тесту он не нужен.
        if saved is None:
            os.environ.pop("INDEXGAP_LANG", None)
        else:
            os.environ["INDEXGAP_LANG"] = saved
    return module


def scan_sources() -> dict:
    """
    Коды из исходников пакета: кортеж находки — (уровень, адрес, "код", текст).

    Уровень бывает литералом, выражением (`"critical" if … else "warning"`)
    или переменной `level`; код — всегда литерал. Коды, которые собираются
    из переменной (`diff`: `page-closed`, `page-redirected`), перечислены
    в `LEVEL_OVERRIDES` сайта документации и добавляются оттуда.
    """
    found = {}
    for path in sorted((ROOT / "indexgap").rglob("*.py")):
        if "locale" in path.relative_to(ROOT / "indexgap").parts:
            continue
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Tuple) and len(node.elts) == 4):
                continue
            code = node.elts[2]
            if not (isinstance(code, ast.Constant) and isinstance(code.value, str)
                    and CODE.match(code.value)):
                continue
            if not LEVEL.search(ast.get_source_segment(source, node.elts[0]) or ""):
                continue
            found.setdefault(code.value, f"{path.relative_to(ROOT)}:{node.lineno}")
    return found


class TestRegistry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = _docs()
        cls.where = scan_sources()
        cls.emitted = set(cls.where) | set(cls.docs.LEVEL_OVERRIDES)
        cls.families = {c for f in findings.FAMILIES for c in f[3]}

    def tables(self) -> dict:
        return {
            "CODE_WEIGHT": set(checks.CODE_WEIGHT),
            "CODE_HELP": set(report.CODE_HELP),
            "FIX": set(repair.FIX),
            "WHY": set(self.docs.WHY),
            "FAMILIES": self.families,
        }

    def test_the_scan_finds_the_known_codes(self):
        # Регрессия сканера, а не пакета: если он ослепнет, остальное
        # проверяло бы пустое множество.
        for code in ("robots-blocks-all", "js-shell", "unsupported-number",
                     "ai-crawler-blocked", "noindex", "page-removed", "page-closed"):
            self.assertIn(code, self.emitted)
        self.assertGreater(len(self.emitted), 120)

    def test_every_emitted_code_is_registered_everywhere(self):
        for table, codes in self.tables().items():
            missing = sorted(c for c in self.emitted - codes
                             if (table, c) not in EXCEPTIONS)
            where = ", ".join(self.where.get(c, "LEVEL_OVERRIDES") for c in missing)
            self.assertEqual(missing, [], f"{table}: нет записи для кодов, которые "
                                          f"пакет выдаёт ({where})")

    def test_no_table_keeps_a_dead_code(self):
        tables = dict(self.tables())
        tables.update({
            "SITE_LEVEL": set(repair.SITE_LEVEL),
            "GROUPED": set(repair.GROUPED),
            "NOT_TEMPLATE_WIDE": set(checks.NOT_TEMPLATE_WIDE),
            "SHELL_DEPENDENT": set(checks.SHELL_DEPENDENT),
            "DIFF_HELP": set(report.DIFF_HELP),
            "LEVEL_OVERRIDES": set(self.docs.LEVEL_OVERRIDES),
            "cli._SUBJECT_CODES": set(cli._SUBJECT_CODES),
            "cli.FACT_CODES": set(cli.FACT_CODES),
            "cli.AEO_CODES": set(cli.AEO_CODES),
            "cli.FORMS_CODES": set(cli.FORMS_CODES),
            "cli.CONTENT_CODES": set(cli.CONTENT_CODES),
            "cli._DUP_CODES": set(cli._DUP_CODES),
            "cli._DIFF_SAID": set(cli._DIFF_SAID),
            "portfolio.THRESHOLD_CODES": set(portfolio.THRESHOLD_CODES),
        })
        for table, codes in tables.items():
            dead = sorted(c for c in codes - self.emitted if (table, c) not in EXCEPTIONS)
            self.assertEqual(dead, [], f"{table}: коды, которые пакет не выдаёт")

    def test_a_code_belongs_to_one_family(self):
        seen = {}
        for slug, _title, _intro, codes in findings.FAMILIES:
            for code in codes:
                self.assertNotIn(code, seen, f"{code}: и в {seen.get(code)}, и в {slug}")
                seen[code] = slug

    def test_every_weight_is_a_small_non_negative_int(self):
        for code, value in checks.CODE_WEIGHT.items():
            self.assertIsInstance(value, int, code)
            self.assertGreaterEqual(value, 0, code)
            self.assertLess(value, checks.DEFAULT_WEIGHT, code)

    def test_whole_site_access_outranks_cosmetics(self):
        # Главная поломка обзора: сайт, закрытый целиком, шёл после мелочей.
        weight = checks.weight
        for code in ("robots-blocks-all", "js-shell", "content-signal-blocks-search",
                     "ai-crawler-blocked"):
            self.assertLessEqual(weight(code), 3, code)
        self.assertLess(weight("robots-blocks-all"), weight("orphan"))
        self.assertLess(weight("robots-blocks-all"), weight("title-long"))
        self.assertEqual(weight("not-a-code-of-the-package"), checks.DEFAULT_WEIGHT)

    def test_docs_collect_sees_every_emitted_code(self):
        # Сайт документации строит страницу на каждый код: и тот, что он нашёл
        # регуляркой, и тот, что нашёл только этот тест.
        self.assertTrue(self.emitted <= set(self.docs.collect()))


if __name__ == "__main__":
    unittest.main()
