# -*- coding: utf-8 -*-
"""
Сообщения команд без печати. / Command messages without printing.

Библиотечные функции команд (`indexgap.commands`) ничего не печатают: строки
хода работы («Разобрано страниц: 40», «! колонка с ключом взята …») они
отдают через `say()`. Куда уходят строки, решает тот, кто вызвал команду:

* командная строка (`cli.main`) направляет их в stdout и stderr — вывод тот
  же, что и раньше, байт в байт;
* `indexgap.api` собирает их в список и кладёт текстом в поле `output`;
* без приёмника (функция команды вызвана напрямую) строки отбрасываются.

Приёмник — функция `sink(text, err)`: `text` — строка целиком, с переводом
строки, как её напечатал бы print; `err` — True для строк, которые командная
строка пишет в stderr. Приёмник хранится в contextvars: вызовы из разных
потоков и задач не смешивают сообщения друг друга.
"""

from __future__ import annotations

import contextlib
import contextvars
import sys
from typing import Callable, Iterator, List, Optional, Tuple

Sink = Callable[[str, bool], None]

_SINK: "contextvars.ContextVar[Optional[Sink]]" = contextvars.ContextVar(
    "indexgap_messages", default=None)


def say(*parts, sep: str = " ", end: str = "\n", file=None, flush: bool = False) -> None:
    """
    То же, что print, но в приёмник сообщений, а не в stdout.

    `file=` — любой (обычно sys.stderr) — помечает строку как ошибку или
    предупреждение: командная строка пишет её в stderr.
    """
    sink = _SINK.get()
    if sink is None:
        return
    sink(sep.join(str(p) for p in parts) + end, file is not None)
    if flush and sink is stdout:
        # Строка прогресса (`end="\r"`) видна сразу, как у print(flush=True).
        sys.stdout.flush()


def active() -> bool:
    """Есть ли приёмник: команда идёт из командной строки или из `indexgap.api`."""
    return _SINK.get() is not None


@contextlib.contextmanager
def to(sink: Optional[Sink]) -> Iterator[None]:
    """Направить сообщения в `sink` на время блока; None — оставить текущий приёмник."""
    if sink is None:
        yield
        return
    token = _SINK.set(sink)
    try:
        yield
    finally:
        _SINK.reset(token)


def stdout(text: str, err: bool) -> None:
    """Приёмник командной строки: stdout, а строки-ошибки — в stderr."""
    stream = sys.stderr if err else sys.stdout
    stream.write(text)
    if err:
        stream.flush()


class Collector:
    """Приёмник, который копит строки: `text` — всё по порядку, как в консоли."""

    def __init__(self):
        self.lines: List[Tuple[str, bool]] = []

    def __call__(self, text: str, err: bool) -> None:
        self.lines.append((text, err))

    @property
    def text(self) -> str:
        return "".join(text for text, _ in self.lines)


class Stream:
    """Файлоподобный объект для кода, который пишет в поток (`stream.write`)."""

    def __init__(self, err: bool = True):
        self.err = err

    def write(self, text: str) -> int:
        sink = _SINK.get()
        if sink is not None and text:
            sink(text, self.err)
        return len(text)

    def flush(self) -> None:
        pass
