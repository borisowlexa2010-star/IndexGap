# -*- coding: utf-8 -*-
"""
Быстрый запуск: большие выражения и английский словарь грузятся по требованию.

Выражения `content.py` и `aeo.py` компилируются при первом вызове, а не при
импорте; английский словарь подгружается при первой английской строке, а
русский вывод его не трогает вовсе. Проверяется и то, что поведение прежнее:
отложенное выражение — то же самое выражение.
"""

import os
import re
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода
from indexgap import aeo, content
from indexgap.lazyre import LazyPattern, lazy_re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def lazy_patterns(module):
    found = [(name, value) for name, value in vars(module).items()
             if isinstance(value, LazyPattern)]
    for name, value in vars(module).items():
        if isinstance(value, list):
            found += [(f"{name}[{i}]", item[1]) for i, item in enumerate(value)
                      if isinstance(item, tuple) and len(item) == 2
                      and isinstance(item[1], LazyPattern)]
    return found


def python(code: str, **env) -> str:
    # Кодировку задаём явно: на Windows и в локали C вывод по-русски иначе не
    # декодируется, и stdout приходит пустым. Код — через stdin: в аргументах
    # командной строки кириллица в локали C не проходит.
    done = subprocess.run([sys.executable, "-"], input=code, cwd=ROOT, capture_output=True,
                          encoding="utf-8", errors="replace", timeout=60,
                          env=dict(os.environ, PYTHONPATH=ROOT, PYTHONIOENCODING="utf-8",
                                   **env))
    if done.returncode:
        raise AssertionError(done.stderr)
    return done.stdout.strip()


class TestLazyRegex(unittest.TestCase):
    def test_every_module_pattern_compiles_like_re_compile(self):
        for module in (content, aeo):
            patterns = lazy_patterns(module)
            self.assertGreater(len(patterns), 10, module.__name__)
            for name, lazy in patterns:
                with self.subTest(module=module.__name__, name=name):
                    eager = re.compile(lazy.pattern, lazy._flags)
                    self.assertEqual(lazy.compiled().pattern, eager.pattern)
                    self.assertEqual(lazy.flags, eager.flags)
                    self.assertEqual(lazy.groups, eager.groups)

    def test_proxy_methods_match_the_compiled_pattern(self):
        lazy = lazy_re(r"(\d+)\s*(?P<unit>km|мин)", re.I)
        eager = re.compile(lazy.pattern, re.I)
        text = "12 KM, 30 мин и 7"
        self.assertEqual(lazy.search(text).group(0), eager.search(text).group(0))
        self.assertEqual(lazy.findall(text), eager.findall(text))
        self.assertEqual([m.span() for m in lazy.finditer(text)],
                         [m.span() for m in eager.finditer(text)])
        self.assertEqual(lazy.sub("#", text), eager.sub("#", text))
        self.assertEqual(lazy.subn("#", text), eager.subn("#", text))
        self.assertEqual(lazy.split(text), eager.split(text))
        self.assertIsNone(lazy.match("x 12 km"))
        self.assertIsNotNone(lazy.fullmatch("12 km"))
        self.assertEqual(lazy.groupindex, eager.groupindex)
        self.assertIs(lazy.compiled(), lazy.compiled())

    def test_import_compiles_nothing(self):
        out = python(
            "import re\n"
            "seen = []\n"
            "orig = re.compile\n"
            "def spy(p, f=0):\n"
            "    import sys\n"
            "    seen.append(sys._getframe(1).f_globals.get('__name__'))\n"
            "    return orig(p, f)\n"
            "re.compile = spy\n"
            "import indexgap.content, indexgap.aeo\n"
            "print(sum(n in ('indexgap.content', 'indexgap.aeo') for n in seen))\n")
        self.assertEqual(out, "0")


class TestLazyLocale(unittest.TestCase):
    PROBE = ("import sys\n"
             "from indexgap import cli\n"
             "try:\n"
             "    cli.main(['--lang', %r, '--help'])\n"
             "except SystemExit:\n"
             "    pass\n"
             "sys.__stdout__.write('LOADED=%%s' %% ('indexgap.locale.en' in sys.modules))\n")

    def test_russian_output_never_loads_the_english_dictionary(self):
        out = python(self.PROBE % "ru", INDEXGAP_LANG="ru")
        self.assertIn("использование", out.lower())
        self.assertTrue(out.endswith("LOADED=False"), out[-200:])

    def test_english_loads_it_on_the_first_english_string(self):
        out = python(self.PROBE % "en", INDEXGAP_LANG="en")
        self.assertIn("usage", out)
        self.assertTrue(out.endswith("LOADED=True"), out[-200:])

    def test_choosing_english_alone_loads_nothing(self):
        out = python("import sys\n"
                     "from indexgap import i18n\n"
                     "i18n.set_lang('en')\n"
                     "before = 'indexgap.locale.en' in sys.modules\n"
                     "text = i18n.tr('{a0}: не создать временный файл рядом', a0='x')\n"
                     "print(before, 'indexgap.locale.en' in sys.modules, text)")
        self.assertEqual(out, "False True x: cannot create a temporary file next to it")


if __name__ == "__main__":
    unittest.main()
