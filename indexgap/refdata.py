# -*- coding: utf-8 -*-
"""
Справочные данные пакета: доли поисковиков, эндпоинты, тарифы чужих API.

Цифры, которые устаревают быстрее кода, живут в `indexgap/data/*.json`, у
каждого файла есть `source` и `date`: читатель видит, откуда цифра и какого
она месяца, а обновление доли Яндекса в Казахстане — правка данных, а не
выпуск новой логики.

Текст для человека в данных записан парой `{"ru": …, "en": …}`: таблица
не проходит через словарь переводов, и английский вывод иначе остался бы
русским.
"""

from __future__ import annotations

import json
import os

from .core import SourceError
from .i18n import get_lang, tr

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

_cache = {}


def load(name: str, require: dict = None) -> dict:
    """
    Справочник: `indexgap/data/<name>` (читается один раз за процесс) или
    файл по полному пути (читается каждый раз — его подсовывают тесты и люди).

    `require` — {ключ: тип}: без такого поля справочник считается сломанным
    (строка ещё и не пустая). Пакет без данных — сломанная установка, а не
    ошибка человека: SourceError с советом переустановить пакет.

    Один загрузчик на пакет: раньше то же самое было написано в analytics,
    brave, aeo_hosts, ai_browsers, china, integrations и ещё трёх модулях.
    """
    own = os.sep not in name and "/" not in name
    if own and name in _cache:
        data = _cache[name]
    else:
        data = _read(os.path.join(DATA_DIR, name) if own else name, name)
        if own:
            _cache[name] = data
    for key, kind in (require or {}).items():
        value = data.get(key)
        if not isinstance(value, kind) or (kind is str and not value.strip()):
            raise SourceError(_broken(name, f"no {key}"))
    return data


def _broken(name: str, why) -> str:
    return tr("Справочник {a0} не читается: {a1}. Переустанови пакет.",
              a0=os.path.basename(name), a1=why)


def _read(path: str, name: str) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        raise SourceError(_broken(name, exc))
    if not isinstance(data, dict):
        raise SourceError(_broken(name, "not an object"))
    return data


def text(value) -> str:
    """Строка из данных на языке вывода: `{"ru": …, "en": …}` или просто строка."""
    if isinstance(value, dict):
        return str(value.get(get_lang()) or value.get("en") or value.get("ru") or "")
    return "" if value is None else str(value)
