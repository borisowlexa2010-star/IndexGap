# -*- coding: utf-8 -*-
"""
Английский словарь.

Разложен по файлам так же, как исходники: правя сообщение в `checks.py`,
переводчик открывает `locale/en/checks.py`, а не ищет строку среди семисот.
"""

from . import (aeo_measure, checks, cite, cli, content, core, diff, doctor, fetch, hreflang,
               repair, report, signals, stacks, summary)

MESSAGES = {}
for _part in (core, checks, report, doctor, content, cli, hreflang, cite, repair, summary, signals,
              diff, fetch, aeo_measure, stacks):
    MESSAGES.update(_part.MESSAGES)
del _part
