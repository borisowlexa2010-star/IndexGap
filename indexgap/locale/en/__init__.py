# -*- coding: utf-8 -*-
"""
Английский словарь.

Разложен по файлам так же, как исходники: правя сообщение в `checks.py`,
переводчик открывает `locale/en/checks.py`, а не ищет строку среди семисот.

Файлы находятся сами: новый модуль перевода достаточно положить рядом, в
этот список его вписывать не нужно (раньше здесь сходились правки всех
параллельных веток). Порядок важен только при совпадении ключей — тогда
побеждает файл, загруженный позже: сначала FIRST в этом порядке, потом
остальные по алфавиту.
"""

import importlib
import pkgutil

FIRST = ("core", "checks", "report", "doctor", "content", "cli", "hreflang", "cite", "repair",
         "summary", "signals", "diff", "fetch", "aeo_measure", "stacks")


def _parts() -> list:
    found = sorted(name for _, name, is_pkg in pkgutil.iter_modules(__path__) if not is_pkg)
    return [n for n in FIRST if n in found] + [n for n in found if n not in FIRST]


MESSAGES = {}
for _name in _parts():
    MESSAGES.update(importlib.import_module(f"{__name__}.{_name}").MESSAGES)
del _name
