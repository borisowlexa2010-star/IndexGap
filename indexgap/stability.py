# -*- coding: utf-8 -*-
"""
Стабильность команд и старые имена. / Command stability and legacy aliases.

Правила — в STABILITY.md в корне репозитория. Коротко:

  * IndexGap не удаляет команды, флаги, профили, ключи JSON и коды находок;
    переименованное имя остаётся тихим синонимом нового навсегда;
  * `stable` — команда, её флаги, ключи JSON и коды находок не меняют смысла;
  * `experimental` — вывод и флаги могут измениться в минорном выпуске.

Здесь две группы таблиц:

  * синонимы (COMMAND_ALIASES, FLAG_ALIASES, PROFILE_ALIASES,
    MCP_ARG_ALIASES) — старое имя → новое. Старое работает ровно как в 2.4,
    молча и без пометки в справке;
  * механизм предупреждений (DEPRECATED_COMMANDS, DEPRECATIONS,
    RENAMED_FLAGS) — сейчас пуст и остаётся на всякий случай. Предупреждение
    идёт только в stderr, по одному разу за запуск; `INDEXGAP_NO_DEPRECATION=1`
    выключает все (переменная по-прежнему принимается).
"""

from __future__ import annotations

import os
import sys

from .i18n import N_, tr

STABLE, EXPERIMENTAL, DEPRECATED = "stable", "experimental", "deprecated"

# Версия, в которой будет удалено то, что устареет в 3.x.
REMOVAL = "4.0"

ENV = "INDEXGAP_NO_DEPRECATION"

# Экспериментальные команды: вывод и флаги могут поменяться в минорном выпуске.
EXPERIMENTAL_COMMANDS = ("analytics", "domain-check", "entity", "google-ai", "listings", "maps",
                         "timeline", "topvisor")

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

# --- Старые имена: тихие синонимы (3.0.1) ---------------------------------------
#
# IndexGap ничего не удаляет: переименованное имя остаётся рабочим синонимом
# нового навсегда (STABILITY.md). Синоним ведёт себя ровно как в 2.4, но
# молчит — ни строки в stderr (предупреждения 2.4 ломали скрипты, которые
# собирают stdout и stderr вместе) — и не показывается в справке и
# документации: там только новое имя. Таблицы ниже — старое имя → новое; по
# ним строится список синонимов в STABILITY.md, а тест сверяет, что у каждого
# синонима есть живая цель.

# Старая команда → то, что она делает под новым именем.
COMMAND_ALIASES = {"notify": "indexgap indexnow push --source manifest"}

# (команда, старый флаг) → новый флаг. Если новое имя — один флаг (`--market`),
# старое — второе имя того же действия argparse: тот же dest и тот же разбор.
# Остальные — особые случаи с тем же поведением, что в 2.4 (cli._add_aliases):
# `--gsc ФАЙЛ` дописывает `google=ФАЙЛ` к --indexed, `engines --map` печатает
# карту рынков, `integrations --no-check` (None — замены нет) ничего не делает.
FLAG_ALIASES = {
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

# Старый профиль → профиль, который советуется вместо него. `product` — не
# переадресация: его пороги 2.4 сохранены как есть (profiles.LEGACY_PROFILES),
# чтобы результаты не менялись.
PROFILE_ALIASES = {"product": "saas"}

# Старый аргумент инструмента MCP → новое имя (mcp_server.resolve_aliases).
MCP_ARG_ALIASES = {"countries": "market", "import": "import_answers"}


def same_flag(new) -> bool:
    """Новое имя — один флаг: старое становится вторым именем того же действия."""
    return bool(new) and new.startswith("--") and " " not in new


def aliases() -> list:
    """Все синонимы для документации: (вид, старое имя, новое имя или None)."""
    rows = [("command", old, new) for old, new in COMMAND_ALIASES.items()]
    rows += [("flag", f"{command} {old}", new) for (command, old), new in FLAG_ALIASES.items()]
    rows += [("profile", old, new) for old, new in PROFILE_ALIASES.items()]
    rows += [("mcp", old, new) for old, new in MCP_ARG_ALIASES.items()]
    return rows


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
