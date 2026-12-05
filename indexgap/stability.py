# -*- coding: utf-8 -*-
"""
Стабильность команд и устаревшие возможности. / Command stability and deprecations.

Правила — в STABILITY.md в корне репозитория. Коротко:

  * `stable` — команда, её флаги, ключи JSON и коды находок не меняются и не
    исчезают в пределах 2.x;
  * `experimental` — может измениться в минорном выпуске;
  * `deprecated` — работает как раньше, но печатает предупреждение в stderr и
    будет удалена в 3.0.

Предупреждение идёт только в stderr — stdout остаётся чистым, и `--json`
по-прежнему разбирается. Каждое печатается один раз за запуск;
`INDEXGAP_NO_DEPRECATION=1` выключает все.
"""

from __future__ import annotations

import os
import sys

from .i18n import N_, tr

STABLE, EXPERIMENTAL, DEPRECATED = "stable", "experimental", "deprecated"

# Версия, в которой устаревшее будет удалено.
REMOVAL = "3.0"

ENV = "INDEXGAP_NO_DEPRECATION"

# Экспериментальные команды: вывод и флаги могут поменяться в минорном выпуске.
EXPERIMENTAL_COMMANDS = ("analytics", "domain-check", "entity", "listings", "maps", "timeline")

# Устаревшие команды → чем заменить.
DEPRECATED_COMMANDS = {"notify": "indexnow push --source manifest"}

LABELS = {
    EXPERIMENTAL: N_("[экспериментальная]"),
    DEPRECATED: N_("[устарела, удаляется в 3.0]"),
}

# Ключ → текст предупреждения. В каждом названа замена.
DEPRECATIONS = {
    "notify": N_("команда `notify` устарела и будет удалена в {a0}. Используй "
                 "`indexgap indexnow push --source manifest` (каталог страниц — "
                 "сразу после push) — те же флаги и тот же вывод."),
    "gsc": N_("флаг `--gsc ФАЙЛ` устарел и будет удалён в {a0}. Используй "
              "`--indexed google=ФАЙЛ`."),
    "integrations-no-check": N_("флаг `integrations --no-check` устарел и будет удалён в {a0}. "
                                "Он ничего не делает: без --send ключи и так не проверяются — "
                                "просто убери его."),
    "profile-product": N_("профиль `product` устарел и будет удалён в {a0}. Используй `saas` — "
                          "те же пороги плюс проверка типов страниц; для сайта мобильного "
                          "приложения — `app`."),
    "engines-map": N_("флаг `engines --map` устарел и будет удалён в {a0}. Используй "
                      "`indexgap markets` — та же карта рынков."),
}

# 2.4, словарь флагов: одно имя — один смысл. Переименованный флаг: ключ →
# (старое имя, новое имя). Старое работает как раньше и предупреждает.
RENAMED_FLAGS = {
    "countries": ("--countries", "--market"),
    "maps-perf": ("maps --perf", "maps --gbp-performance"),
    "timeline-perf": ("timeline --perf", "timeline --search-performance"),
    "cite-import": ("cite --import", "cite --import-answers"),
    "crawlers-import": ("crawlers --import", "crawlers --import-format"),
    "crawlers-json": ("crawlers --json FILE", "crawlers --json-out FILE"),
    "plan-json": ("plan --json FILE", "plan --json-out FILE"),
    "domain-check-offline": ("domain-check --offline", "domain-check --cdx-file"),
    "init-key": ("init --key", "init --new-key"),
}

RENAMED_TEXT = N_("флаг `{a1}` устарел и будет удалён в {a0}. Используй `{a2}` — то же "
                  "самое под именем, которое значит одно и то же во всех командах.")

for _key in RENAMED_FLAGS:
    DEPRECATIONS[_key] = RENAMED_TEXT
del _key

_warned = set()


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
