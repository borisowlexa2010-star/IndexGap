# -*- coding: utf-8 -*-
"""
Общие помощники тестов: запуск командной строки и запись файлов.

Раньше одна и та же `run()` была переписана в одиннадцати файлах, `write()` —
в девяти. Поведение то же, что у тех копий: `run` возвращает (код, stdout),
выход через SystemExit (`--help`, ошибка argparse) — тоже код.
"""

import io
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from indexgap import cli  # noqa: E402

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Распакованный архив исходников (sdist) узнаётся по PKG-INFO в корне: в git
# его нет. Так пропуск ниже не срабатывает в рабочей копии — там пропавшая
# страница docs/ или action.yml остаётся падением, а не тихим пропуском.
IN_SDIST = os.path.isfile(os.path.join(REPO_ROOT, "PKG-INFO"))


def needs_repo_files(*rels):
    """
    Пропускает тест, которому нужны файлы только из репозитория: action.yml,
    docs/, .github/. В sdist их нет — там тесты пакета должны проходить или
    пропускаться, а не падать из-за отсутствия сайта документации.
    """
    missing = [rel for rel in rels if not os.path.exists(os.path.join(REPO_ROOT, rel))]
    return unittest.skipIf(IN_SDIST and bool(missing),
                           "нет в архиве исходников (только в репозитории): " + ", ".join(missing))


def run(*argv):
    """`indexgap <argv>`: (код возврата, напечатанное в stdout)."""
    with mock.patch.object(sys, "stdout", io.StringIO()) as printed:
        try:
            code = cli.main(list(argv))
        except SystemExit as exc:
            code = exc.code
    return code, printed.getvalue()


def run_both(argv):
    """`indexgap <argv>` со списком аргументов: (код, stdout и stderr вместе)."""
    out = io.StringIO()
    with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", out):
        code = cli.main(argv)
    return code, out.getvalue()


def write(path, text):
    """Файл в UTF-8; недостающие каталоги создаются."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def write_in(folder, rel, text):
    """`write` по пути внутри каталога."""
    write(os.path.join(folder, rel), text)


def write_index(folder, rel, html):
    """Страница `<folder>/<rel>/index.html`."""
    write(os.path.join(folder, rel, "index.html"), html)


def page(title, count=150):
    """Страница с заголовком и `count` словами текста и ссылкой на главную."""
    words = " ".join(f"{title} слово{j}" for j in range(count))
    return (f"<html><head><title>{title} — достаточно длинный заголовок</title></head>"
            f"<body><h1>{title}</h1><p>{words}</p><a href='/'>главная</a></body></html>")
