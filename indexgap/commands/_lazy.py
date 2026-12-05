# -*- coding: utf-8 -*-
"""Модули пакета, которые загружаются при первом обращении."""

from __future__ import annotations

import importlib


class LazyModule:
    """
    Модуль пакета, который загружается при первом обращении.

    Импорт командной строки не должен платить за разбор HTML, регулярные
    выражения проверок и urllib, которые `indexgap --help` не нужны.
    Заместитель стоит под тем же именем (`aeo`, `checks`…): первое обращение к
    атрибуту загружает модуль и подменяет им себя в пространстве имён модуля,
    где заместитель объявлен (`namespace`), так что дальше код работает с
    настоящим модулем.
    """

    __slots__ = ("_alias", "_name", "_namespace")

    def __init__(self, alias: str, name: str, namespace: dict):
        object.__setattr__(self, "_alias", alias)
        object.__setattr__(self, "_name", name)
        object.__setattr__(self, "_namespace", namespace)

    def _load(self):
        module = importlib.import_module(f"indexgap.{self._name}")
        self._namespace[self._alias] = module
        return module

    def __getattr__(self, attr):
        return getattr(self._load(), attr)

    def __setattr__(self, attr, value):
        setattr(self._load(), attr, value)

    def __delattr__(self, attr):
        delattr(self._load(), attr)

    def __repr__(self):
        return f"<lazy module indexgap.{self._name}>"


def install(namespace: dict, names: dict) -> None:
    """Заместители `alias → имя модуля` в пространстве имён `namespace`."""
    for alias, name in names.items():
        namespace[alias] = LazyModule(alias, name, namespace)
