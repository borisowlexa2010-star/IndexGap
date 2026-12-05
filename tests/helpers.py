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


# ── функции indexgap.api (tests/test_api_*.py) ───────────────────────────────

def quiet(test, fn, *args, **kwargs):
    """Вызов функции `indexgap.api`: stdout и stderr обязаны остаться пустыми."""
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", err):
        result = fn(*args, **kwargs)
    test.assertEqual(out.getvalue(), "", f"{fn.__name__} напечатал в stdout")
    test.assertEqual(err.getvalue(), "", f"{fn.__name__} напечатал в stderr")
    return result


def run_split(*argv):
    """`indexgap <argv>`: (код, stdout, stderr) — по отдельности."""
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", err):
        code = cli.main([str(a) for a in argv])
    return code, out.getvalue(), err.getvalue()


def api_data(result: dict) -> dict:
    """Данные функции `indexgap.api` без полей, которые добавляет только api."""
    return {k: v for k, v in result.items() if k not in ("exit_code", "output")}


def read_json(path):
    """JSON-файл, который записала команда."""
    import json
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def site_page(title, description="", body="", robots="", links=()):
    """Простая HTML-страница для сборок в тестах."""
    meta = f'<meta name="description" content="{description}">' if description else ""
    rob = f'<meta name="robots" content="{robots}">' if robots else ""
    refs = "".join(f'<a href="{u}">{u}</a> ' for u in links)
    return (f"<!doctype html><html lang=en><head><title>{title}</title>{meta}{rob}</head>"
            f"<body><h1>{title}</h1><p>{body}</p><nav>{refs}</nav></body></html>")


LOREM = ("Lumenly invoicing helps freelancers send invoices, chase late payments and "
         "reconcile accounts in minutes. ") * 12


def build_site(root, variant="old"):
    """Сборка из пяти страниц; `new` — она же после деплоя: одна ушла, одна закрыта."""
    links = ["/", "/pricing/", "/features/", "/blog/a/", "/blog/b/"]
    pages = {
        "index.html": site_page("Lumenly invoicing", "Invoicing for freelancers", LOREM,
                                links=links),
        "pricing/index.html": site_page("Pricing — Lumenly", "Plans from 9 GBP a month",
                                        LOREM + " Price 9 GBP, 19 GBP.", links=links),
        "features/index.html": site_page("Features — Lumenly", "What Lumenly does", LOREM,
                                         links=links),
        "blog/a/index.html": site_page("Late payments guide", "How to chase late payments",
                                       LOREM, links=links),
        "blog/b/index.html": site_page("Reconcile guide", "How to reconcile", LOREM,
                                       links=links),
    }
    if variant == "new":
        del pages["blog/b/index.html"]
        pages["features/index.html"] = site_page("Features — Lumenly", "What Lumenly does",
                                                 LOREM, robots="noindex", links=links)
        pages["pricing/index.html"] = site_page("Prices", "Plans", "Short.", links=links)
        pages["blog/c/index.html"] = site_page("New guide", "A new guide", LOREM, links=links)
    for rel, text in pages.items():
        write(os.path.join(root, rel), text)
    return root
