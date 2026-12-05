# -*- coding: utf-8 -*-
"""Результат команды: словарь данных плюс код возврата и то, что нужно отрисовке."""

from __future__ import annotations

import inspect
from types import SimpleNamespace


class Result(dict):
    """
    Данные команды — обычный dict (те же ключи, что в JSON команды).

    `exit_code` — код, с которым команда завершилась бы в командной строке.
    `context` — внутренние объекты для отрисовки отчёта (страницы, находки
    кортежами, разбор, итоговые параметры); в JSON и в `indexgap.api` они не
    попадают.
    """

    def __init__(self, data=(), *, exit_code: int = 0, context: dict = None):
        super().__init__(data)
        self.exit_code = exit_code
        self.context = context if context is not None else {}


def options(fn, values: dict, **extra) -> SimpleNamespace:
    """
    Пространство имён параметров команды: аргументы вызова `fn` (`values` —
    его locals()) плюс `extra`. Общие помощники читают и дописывают его поля
    (`opts.site` из indexgap.json и т. п.), как раньше поля argparse.
    """
    names = inspect.signature(fn).parameters
    data = {name: values[name] for name in names if name in values}
    data.update(extra)
    return SimpleNamespace(**data)
