# -*- coding: utf-8 -*-
"""
Таблицы из выгрузок: одна кодировка, один разделитель, одна обработка BOM.

CSV читают семантика (`generate`), выгрузки индекса (`sources`, `gsc`),
вопросы (`prompts`), ссылки (`domaincheck`) и визиты ботов (`crawl_import`).
Раньше каждый модуль угадывал сам: один понимал `;` из русского Excel, другой
делил только по запятой; таблица внутри архива в UTF-16 («Юникод-текст»
Excel) читалась как latin-1. Здесь правила общие:

  * кодировка — как у `core.read_text`: BOM (UTF-8, UTF-16, UTF-32), UTF-16
    без BOM, UTF-8, затем cp1251/cp1252;
  * BOM в начале текста срезается всегда;
  * разделитель — `csv.Sniffer` по началу текста из `,;\\t|`, а если он не
    справился — самый частый из них в первой строке, иначе запятая;
  * предел ячейки модуля csv поднят до `core.MAX_INPUT_BYTES`.

XLSX и архивы с таблицами разбирает `sources.read_table`: книга — не текст.
"""

from __future__ import annotations

import csv
import io

from . import core

DELIMITERS = ",;\t|"


def decode(raw: bytes, name: str = "") -> str:
    """Байты таблицы (например, из архива) → текст без BOM."""
    try:
        text, _ = core.decode_bytes(raw, name)
    except core.SourceError:
        # Байты, которых нет ни в одной кодировке: latin-1 читает всё, а
        # таблица с одним испорченным знаком полезнее, чем никакой.
        text = raw.decode("latin-1")
    return text.lstrip("﻿")


def read_text(path: str) -> tuple:
    """Файл таблицы → (текст без BOM, кодировка)."""
    text, encoding = core.read_text(path)
    return text.lstrip("﻿"), encoding


def sniff(text: str, delimiters: str = DELIMITERS):
    """Диалект CSV по началу текста; см. правила в описании модуля."""
    try:
        return csv.Sniffer().sniff(text[:8192], delimiters=delimiters)
    except csv.Error:
        pass
    first = text.split("\n", 1)[0]
    best = max(delimiters, key=first.count) if first else ","
    if not first.count(best):
        return csv.excel

    class _Counted(csv.excel):
        delimiter = best
    return _Counted


def _source(text: str):
    csv.field_size_limit(core.MAX_INPUT_BYTES)
    return io.StringIO(text, newline="")


def rows(text: str, dialect=None) -> list:
    """Текст таблицы → список строк-списков."""
    return list(csv.reader(_source(text), dialect or sniff(text)))


def dict_reader(text: str, dialect=None, **kwargs) -> csv.DictReader:
    """Текст таблицы → csv.DictReader с общим разделителем и пределом ячейки."""
    return csv.DictReader(_source(text), dialect=dialect or sniff(text), **kwargs)
