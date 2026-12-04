# -*- coding: utf-8 -*-
"""
Тесты не видят настоящее хранилище ключей пользователя.

Хранилище лежит в ~/.config/indexgap (на Windows — в %APPDATA%\\indexgap).
Без подмены тест, ожидающий «подключено 1 из N», падал на машине, где
пользователь уже сохранил ключ, а на Windows тесты ключей писали туда же
и портили соседей. Здесь домашний каталог и каталоги настроек на время
прогона уводятся во временный пустой каталог.
"""

import atexit
import os
import shutil
import tempfile

_HOME = tempfile.mkdtemp(prefix="indexgap-tests-home-")
atexit.register(shutil.rmtree, _HOME, True)

os.environ.update({
    "HOME": _HOME,
    "USERPROFILE": _HOME,
    "XDG_CONFIG_HOME": os.path.join(_HOME, ".config"),
    "APPDATA": os.path.join(_HOME, "AppData", "Roaming"),
})
