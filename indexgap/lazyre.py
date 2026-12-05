# -*- coding: utf-8 -*-
"""
Регулярные выражения, которые компилируются при первом использовании.

В `content.py` и `aeo.py` десятки больших выражений на уровне модуля: числа
на всех письменностях, валюты, даты, единицы. Скомпилированные сразу, они
стоили импорту `indexgap.content` около 40 мс — и платили их все команды,
которым числа на странице не нужны вовсе.

`lazy_re()` откладывает компиляцию до первого вызова и запоминает результат.
Вызовы в коде остаются прежними (`PERCENT.finditer(text)`), а исходный текст
выражения доступен сразу через `.pattern`: из него собирают другие выражения,
и ради этого компилировать незачем.
"""

from __future__ import annotations

import re


class LazyPattern:
    """Обёртка над `re.compile`, которая компилирует выражение один раз и по требованию."""

    __slots__ = ("pattern", "_flags", "_compiled")

    def __init__(self, pattern: str, flags: int = 0):
        self.pattern = pattern
        self._flags = flags
        self._compiled = None

    def compiled(self) -> "re.Pattern":
        found = self._compiled
        if found is None:
            # Гонка потоков безвредна: оба получат одинаковое выражение.
            found = self._compiled = re.compile(self.pattern, self._flags)
        return found

    # Явные методы, а не только __getattr__: они в горячих циклах разбора
    # чисел, и лишний промах поиска атрибута там заметен.
    def search(self, *args, **kwargs):
        return self.compiled().search(*args, **kwargs)

    def match(self, *args, **kwargs):
        return self.compiled().match(*args, **kwargs)

    def fullmatch(self, *args, **kwargs):
        return self.compiled().fullmatch(*args, **kwargs)

    def finditer(self, *args, **kwargs):
        return self.compiled().finditer(*args, **kwargs)

    def findall(self, *args, **kwargs):
        return self.compiled().findall(*args, **kwargs)

    def sub(self, *args, **kwargs):
        return self.compiled().sub(*args, **kwargs)

    def subn(self, *args, **kwargs):
        return self.compiled().subn(*args, **kwargs)

    def split(self, *args, **kwargs):
        return self.compiled().split(*args, **kwargs)

    def __getattr__(self, name):
        # Остальное (`flags`, `groups`, `groupindex`) — у настоящего выражения.
        return getattr(self.compiled(), name)

    def __repr__(self) -> str:
        return f"lazy_re({self.pattern!r})"


def lazy_re(pattern: str, flags: int = 0) -> LazyPattern:
    """То же, что `re.compile(pattern, flags)`, но компиляция — при первом вызове."""
    return LazyPattern(pattern, flags)
