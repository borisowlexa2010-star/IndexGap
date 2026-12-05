# -*- coding: utf-8 -*-
"""
Стабильность команд, устаревшее и удалённое. / Command stability, deprecations, removals.

Правила — в STABILITY.md в корне репозитория. Коротко:

  * `stable` — команда, её флаги, ключи JSON и коды находок не меняются и не
    исчезают в пределах 3.x;
  * `experimental` — может измениться в минорном выпуске;
  * `deprecated` — работает как раньше, но печатает предупреждение в stderr и
    будет удалена в следующем мажорном выпуске.

Здесь две таблицы:

  * устаревшее (DEPRECATED_COMMANDS, DEPRECATIONS, RENAMED_FLAGS) — пока
    работает и предупреждает. В 3.0 таблицы пусты, а механизм остаётся для
    будущих переименований;
  * удалённое в 3.0 (REMOVED_COMMANDS, REMOVED_FLAGS, REMOVED_PROFILES,
    REMOVED_MCP_ARGS) — старое имя не работает, но вместо «неизвестного
    аргумента» человек видит, чем его заменить (код возврата 2).

Предупреждение идёт только в stderr — stdout остаётся чистым, и `--json`
по-прежнему разбирается. Каждое печатается один раз за запуск;
`INDEXGAP_NO_DEPRECATION=1` выключает все.
"""

from __future__ import annotations

import os
import sys

from .i18n import N_, tr

STABLE, EXPERIMENTAL, DEPRECATED = "stable", "experimental", "deprecated"

# Версия, в которой будет удалено то, что устареет в 3.x.
REMOVAL = "4.0"

# Версия, в которой удалено устаревшее в 2.x.
REMOVED_IN = "3.0"

ENV = "INDEXGAP_NO_DEPRECATION"

# Экспериментальные команды: вывод и флаги могут поменяться в минорном выпуске.
EXPERIMENTAL_COMMANDS = ("analytics", "domain-check", "entity", "listings", "maps", "timeline")

# Устаревшие команды → чем заменить. Сейчас таких нет.
DEPRECATED_COMMANDS: dict = {}

LABELS = {
    EXPERIMENTAL: N_("[экспериментальная]"),
    DEPRECATED: N_("[устарела, будет удалена]"),
}

# Ключ → текст предупреждения ({a0} — REMOVAL). В каждом названа замена.
DEPRECATIONS: dict = {}

# Переименованный флаг: ключ → (старое имя, новое имя). Старое работает как
# раньше и предупреждает (cli._renamed). Сейчас таких нет.
RENAMED_FLAGS: dict = {}

RENAMED_TEXT = N_("флаг `{a1}` устарел и будет удалён в {a0}. Используй `{a2}` — то же "
                  "самое под именем, которое значит одно и то же во всех командах.")

for _key in RENAMED_FLAGS:
    DEPRECATIONS[_key] = RENAMED_TEXT

# --- Удалено в 3.0 ------------------------------------------------------------

# Удалённые команды → чем заменить.
REMOVED_COMMANDS = {"notify": "indexgap indexnow push --source manifest"}

# (команда, удалённый флаг) → замена. None — замены нет: флаг ничего не делал.
REMOVED_FLAGS = {
    ("check", "--gsc"): "--indexed google=FILE",
    ("doctor", "--gsc"): "--indexed google=FILE",
    ("integrations", "--no-check"): None,
    ("engines", "--map"): "indexgap markets",
    ("markets", "--countries"): "--market",
    ("engines", "--countries"): "--market",
    ("maps", "--countries"): "--market",
    ("maps", "--perf"): "--gbp-performance",
    ("timeline", "--perf"): "--search-performance",
    ("cite", "--import"): "--import-answers",
    ("crawlers", "--import"): "--import-format",
    ("crawlers", "--json"): "--json-out",
    ("plan", "--json"): "--json-out",
    ("domain-check", "--offline"): "--cdx-file",
    ("init", "--key"): "--new-key",
}

# Удалённые профили → замена.
REMOVED_PROFILES = {"product": "saas"}

# Удалённые аргументы инструментов MCP → новое имя аргумента.
REMOVED_MCP_ARGS = {"countries": "market", "import": "import_answers"}

REMOVED_TEXT = N_("`{a0}` удалён в {a1}: используй `{a2}`")
REMOVED_NO_REPLACEMENT = N_("`{a0}` удалён в {a1}: он ничего не делал — просто убери его")
REMOVED_PROFILE_TEXT = N_("профиль `{a0}` удалён в {a1}: используй `{a2}` (те же пороги плюс "
                          "проверка типов страниц; для сайта мобильного приложения — `app`)")

_warned = set()


def removed(old: str, new=None) -> str:
    """Сообщение об удалённом имени: что удалено, в какой версии и чем заменить."""
    if new is None:
        return tr(REMOVED_NO_REPLACEMENT, a0=old, a1=REMOVED_IN)
    return tr(REMOVED_TEXT, a0=old, a1=REMOVED_IN, a2=new)


def removed_profile(name: str) -> str:
    """Сообщение об удалённом профиле — или пусто, если такой профиль не удалялся."""
    key = (name or "").strip().lower()
    if key not in REMOVED_PROFILES:
        return ""
    return tr(REMOVED_PROFILE_TEXT, a0=key, a1=REMOVED_IN, a2=REMOVED_PROFILES[key])


def of(command: str) -> str:
    """Стабильность команды: stable, experimental или deprecated."""
    if command in DEPRECATED_COMMANDS:
        return DEPRECATED
    if command in EXPERIMENTAL_COMMANDS:
        return EXPERIMENTAL
    return STABLE


def label(command: str) -> str:
    """Пометка для справки: пустая у стабильной команды."""
    level = of(command)
    return tr(LABELS[level]) if level in LABELS else ""


def suppressed() -> bool:
    return (os.environ.get(ENV) or "").strip().lower() not in ("", "0", "false", "no")


def reset() -> None:
    """Новый запуск — предупреждения снова печатаются (по одному разу)."""
    _warned.clear()


def warn(key: str, stream=None) -> bool:
    """
    Предупреждение об устаревшем — в stderr, один раз за запуск.

    Возвращает True, если строка напечатана.
    """
    if key in _warned or suppressed():
        return False
    _warned.add(key)
    old, new = RENAMED_FLAGS.get(key, ("", ""))
    text = tr(DEPRECATIONS[key], a0=REMOVAL, a1=old, a2=new)
    print(tr("indexgap: предупреждение: {a0} (скрыть: {a1}=1)", a0=text, a1=ENV),
          file=stream or sys.stderr)
    return True
