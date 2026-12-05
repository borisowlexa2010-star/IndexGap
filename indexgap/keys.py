# -*- coding: utf-8 -*-
"""
Где лежат ключи: один резолвер на весь пакет.

Ключей у пакета набирается много: провайдеры `cite`, Brave, Baidu link push,
Яндекс Вебмастер, Cloudflare, ключ IndexNow, а дальше ещё. Экспортировать
каждый руками неудобно, а держать их в `~/.bashrc` небезопасно. Поэтому ключ
ищется в трёх местах, и первое найденное побеждает:

  1. **настоящее окружение** — `export OPENAI_API_KEY=…`, секреты CI.
     Пустая переменная считается незаданной;
  2. **файл проекта** — `.env` или другой, но только если его подключили явно:
     `"env_file": ".env"` в indexgap.json или флаг `--env-file`. Сам по себе
     `.env` из каталога не читается никогда;
  3. **хранилище пользователя** — `~/.config/indexgap/keys.env`
     (`$XDG_CONFIG_HOME/indexgap/keys.env`; в Windows
     `%APPDATA%\\indexgap\\keys.env`). Его пишут `indexgap integrations setup`
     и `indexgap integrations set NAME`, с правами 0600.

Значение ключа не печатается, не попадает в JSON и в текст ошибки: всё,
что показывается человеку, — имя переменной и откуда она взялась.

API для модулей пакета — и для новых интеграций тоже:

    from . import keys
    keys.get("OPENAI_API_KEY")                  # значение или ""
    keys.first(("GEMINI_API_KEY", "GOOGLE_API_KEY"))   # (имя, значение)
    keys.source("OPENAI_API_KEY")               # "env" | "project" | "store" | ""
    keys.environ()                              # слитое окружение — для кода с env=
    keys.mask(text)                             # убрать известные значения из текста

Новая интеграция вписывает свою переменную в `data/integrations.json`
(поля `env`, `group`, `cost`, `docs_url`) и читает её через `keys.get()`,
а не через `os.environ`: тогда `integrations setup`, `set`, `where` и список
подхватывают её без правок здесь. Код, который принимает `env=` для тестов,
пишет `env = keys.environ() if env is None else env` — явно переданный
словарь остаётся всем миром, файлы к нему не подмешиваются.
"""

from __future__ import annotations

import os
import re
import stat
import sys
import urllib.parse

from .core import SourceError
from .i18n import tr

FILE_NAME = "keys.env"
SOURCES = ("env", "project", "store")
NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_PLAIN = re.compile(r"^[A-Za-z0-9_\-+/=.:@~,%]+$")
# Значение короче не маскируется: в `.env` проекта лежат и `DEBUG=1`, и
# маскировать каждую единицу в тексте ошибки — испортить текст, не защитив ключ.
MASK_MIN = 8
MASK = "***"

_STATE = {"project": "", "explicit": False}
_WARNED = set()


class KeyStoreError(SourceError):
    """Ошибка хранилища ключей. Текст никогда не содержит значения."""


# ── где лежит ─────────────────────────────────────────────────────────────────

def store_path(environ=None, windows: bool = None) -> str:
    """Путь к хранилищу пользователя. Каталог может ещё не существовать."""
    environ = os.environ if environ is None else environ
    windows = (os.name == "nt") if windows is None else windows
    if windows:
        base = (environ.get("APPDATA") or "").strip() or os.path.join(
            os.path.expanduser("~"), "AppData", "Roaming")
        return os.path.join(base, "indexgap", FILE_NAME)
    base = (environ.get("XDG_CONFIG_HOME") or "").strip()
    # По спецификации XDG относительный путь недействителен и пропускается.
    if not base or not os.path.isabs(base):
        base = os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "indexgap", FILE_NAME)


def use_project_file(path: str, explicit: bool = False) -> None:
    """
    Подключить файл проекта (`.env`). Явный `--env-file` сильнее строки
    `env_file` из indexgap.json: конфиг не перекрывает флаг.
    """
    if _STATE["explicit"] and not explicit and path:
        return
    _STATE["project"] = os.path.abspath(path) if path else ""
    _STATE["explicit"] = bool(path) and explicit


def reset() -> None:
    """Забыть подключённый файл проекта: каждый вызов `cli.main` — с чистого листа."""
    _STATE["project"] = ""
    _STATE["explicit"] = False


def project_file() -> str:
    return _STATE["project"]


# ── чтение ────────────────────────────────────────────────────────────────────

def _unquote(raw: str) -> str:
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] == "'":
        return raw[1:-1]
    if len(raw) >= 2 and raw[0] == raw[-1] == '"':
        body, out, i = raw[1:-1], [], 0
        while i < len(body):
            ch = body[i]
            if ch == "\\" and i + 1 < len(body):
                nxt = body[i + 1]
                out.append({"n": "\n", "t": "\t", '"': '"', "\\": "\\"}.get(nxt, "\\" + nxt))
                i += 2
                continue
            out.append(ch)
            i += 1
        return "".join(out)
    # Комментарий в конце строки — только после пробела: `#` бывает в ключе.
    cut = re.search(r"\s#", raw)
    return (raw[:cut.start()] if cut else raw).strip()


def parse(text: str) -> dict:
    """`NAME=value` построчно, как в .env: `export`, кавычки, комментарии."""
    out = {}
    for line in (text or "").splitlines():
        line = line.strip().lstrip("﻿")
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        name, sep, value = line.partition("=")
        name = name.strip()
        if not sep or not NAME_RE.match(name):
            continue
        out[name] = _unquote(value)
    return out


def _loose(path: str) -> bool:
    """Читается ли файл группой или всеми (только POSIX)."""
    if os.name == "nt":
        return False
    try:
        return bool(os.stat(path).st_mode & (stat.S_IRWXG | stat.S_IRWXO))
    except OSError:
        return False


def _warn_loose(path: str) -> None:
    if path in _WARNED or not _loose(path):
        return
    _WARNED.add(path)
    text = tr("! {a0} доступен группе или всем на этой машине. Ключи должны читаться "
              "только тобой: chmod 600 {a0}", a0=path)
    # Внутри команды (командная строка, indexgap.api) — в приёмник сообщений:
    # api не пишет в stderr. Прямой вызов модуля печатает, как раньше.
    from . import messages
    if messages.active():
        messages.say(text, file=sys.stderr)
    else:
        print(text, file=sys.stderr)


def read_file(path: str, warn: bool = False) -> dict:
    """Переменные из файла. Нет файла или нет прав — пустой словарь, без значений в тексте."""
    if not path or not os.path.isfile(path):
        return {}
    if warn:
        _warn_loose(path)
    try:
        with open(path, encoding="utf-8-sig") as fh:
            return parse(fh.read())
    except (OSError, UnicodeDecodeError):
        return {}


def layers(environ=None) -> list:
    """[(источник, словарь)] в порядке старшинства."""
    environ = os.environ if environ is None else environ
    return [("env", environ),
            ("project", read_file(project_file())),
            ("store", read_file(store_path(), warn=True))]


def lookup(name: str, environ=None) -> tuple:
    """(значение, источник) первого места, где переменная задана; ("", "") — нигде."""
    for source, values in layers(environ):
        value = (values.get(name) or "").strip()
        if value:
            return value, source
    return "", ""


def get(name: str) -> str:
    return lookup(name)[0]


def first(names) -> tuple:
    """(имя, значение) первой заданной переменной из списка."""
    found = layers()
    for name in names or ():
        for _, values in found:
            value = (values.get(name) or "").strip()
            if value:
                return name, value
    return "", ""


def source(name: str) -> str:
    return lookup(name)[1] if name else ""


def environ(base=None) -> dict:
    """
    Окружение, в котором файлы подложены под настоящие переменные: для кода,
    который читает `env.get(NAME)`. Пустая переменная окружения не перекрывает
    ключ из файла — она и раньше считалась незаданной.
    """
    base = os.environ if base is None else base
    merged = {}
    for _, values in reversed(layers(base)):
        for name, value in values.items():
            if (value or "").strip() or name not in merged:
                merged[name] = value
    return merged


def sources_map(names) -> dict:
    """{имя: источник} для заданных; значения сюда не попадают."""
    found = layers()
    out = {}
    for name in names:
        for where, values in found:
            if (values.get(name) or "").strip():
                out[name] = where
                break
    return out


# ── маскировка ────────────────────────────────────────────────────────────────

_SECRET_NAME = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD)$", re.I)
# Ключ IndexNow открыт по замыслу протокола: файл с ним лежит в корне сайта,
# и его имя законно стоит в отчётах `indexnow`.
PUBLIC_NAMES = frozenset({"INDEXNOW_KEY"})


def secret_values(names=(), strict: bool = False) -> list:
    """
    Значения, которые нельзя показать: всё из файлов и известные переменные
    окружения. Со `strict` — только переменные с именем ключа (`…_KEY`,
    `…_TOKEN`, `…_SECRET`, `…_PASSWORD`) из любого слоя: так маскируются
    отчёты, где `SITE_URL` из `.env` проекта должен остаться адресом.
    """
    out = []
    for where, values in layers():
        for name, value in values.items():
            if strict and name in PUBLIC_NAMES and name not in names:
                continue
            if name in names or _SECRET_NAME.search(name) or (where != "env" and not strict):
                out.append((value or "").strip())
    return [v for v in out if len(v) >= MASK_MIN]


def mask_report(text) -> str:
    """Маскировка того, что ложится на диск и уходит клиенту MCP: только ключи."""
    return mask(text, secret_values(strict=True))


def mask(text, secrets=None) -> str:
    """
    Каждое значение ключа — в `***`, в том числе в виде из адреса (`%2B`
    вместо `+`): ключ мог попасть в URL ошибки.
    """
    text = str(text)
    secrets = secret_values() if secrets is None else secrets
    for value in sorted(set(s for s in secrets if s), key=len, reverse=True):
        for form in {value, urllib.parse.quote(value, safe=""),
                     urllib.parse.quote_plus(value)}:
            text = text.replace(form, MASK)
    return text


# ── запись ────────────────────────────────────────────────────────────────────

def git_worktree(path: str) -> str:
    """Каталог рабочей копии git, внутри которой лежит путь, — или пустая строка."""
    directory = os.path.dirname(os.path.abspath(path))
    while True:
        if os.path.exists(os.path.join(directory, ".git")):
            return directory
        parent = os.path.dirname(directory)
        if parent == directory:
            return ""
        directory = parent


def check_name(name: str) -> str:
    name = (name or "").strip()
    if not NAME_RE.match(name):
        raise KeyStoreError(tr("{a0}: имя переменной — латиница, цифры и _, не с цифры "
                               "(например OPENAI_API_KEY)", a0=name or "''"))
    return name


def _quote(value: str) -> str:
    if _PLAIN.match(value):
        return value
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def guard(path: str, force: bool = False) -> None:
    """Не писать хранилище внутрь рабочей копии git без --force."""
    repo = git_worktree(path)
    if repo and not force:
        raise KeyStoreError(tr(
            "Хранилище ключей {a0} лежит внутри рабочей копии git ({a1}): один "
            "`git add .` — и ключи уедут в репозиторий.\n    Задай XDG_CONFIG_HOME вне "
            "репозитория или добавь --force, если файл точно в .gitignore.",
            a0=path, a1=repo))


def _write_private(path: str, text: str) -> None:
    """Атомарная запись с правами 0600: файл ни на миг не открыт другим."""
    directory = os.path.dirname(path)
    os.makedirs(directory, mode=0o700, exist_ok=True)
    tmp = os.path.join(directory, f".{FILE_NAME}.{os.getpid()}.tmp")
    try:
        os.unlink(tmp)
    except OSError:
        pass
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        if os.name != "nt":
            os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


_HEADER = ("# IndexGap key store: indexgap integrations set/unset/setup.\n"
           "# Private (0600). Never commit this file or copy it into a project.\n")


def _lines(path: str) -> list:
    if not os.path.isfile(path):
        return []
    try:
        with open(path, encoding="utf-8-sig") as fh:
            return fh.read().splitlines()
    except UnicodeDecodeError:
        # Перезаписать нечитаемое хранилище — значит молча потерять ключи.
        raise KeyStoreError(tr("{a0}: хранилище ключей не в UTF-8 — не трогаю его. Исправь "
                               "файл или перенеси его в сторону, затем повтори", a0=path))


def _line_name(line: str) -> str:
    text = line.strip()
    if text.startswith("export "):
        text = text[len("export "):].lstrip()
    return text.partition("=")[0].strip() if "=" in text else ""


def write(name: str, value: str, force: bool = False, path: str = None) -> str:
    """Записать ключ в хранилище. Возвращает путь. Значение не печатается."""
    name = check_name(name)
    value = (value or "").strip()
    if not value:
        raise KeyStoreError(tr("{a0}: пустое значение — нечего сохранять", a0=name))
    if any(ch in value for ch in "\r\n\0"):
        raise KeyStoreError(tr("{a0}: значение в несколько строк — ключ так не выглядит; "
                               "проверь, что скопирован один ключ", a0=name))
    path = path or store_path()
    guard(path, force)
    lines = _lines(path) or _HEADER.splitlines()
    entry = f"{name}={_quote(value)}"
    replaced = False
    out = []
    for line in lines:
        if _line_name(line) == name:
            if not replaced:
                out.append(entry)
                replaced = True
            continue
        out.append(line)
    if not replaced:
        out.append(entry)
    _write_private(path, "\n".join(out) + "\n")
    return path


def remove(name: str, path: str = None) -> bool:
    """Убрать ключ из хранилища. False — его там не было."""
    name = check_name(name)
    path = path or store_path()
    lines = _lines(path)
    kept = [line for line in lines if _line_name(line) != name]
    if len(kept) == len(lines):
        return False
    _write_private(path, "\n".join(kept) + "\n")
    return True


def status(path: str = None) -> dict:
    """Состояние хранилища и файла проекта — без значений."""
    path = path or store_path()
    project = project_file()
    return {"store": path, "store_exists": os.path.isfile(path),
            "store_private": not _loose(path) if os.path.isfile(path) else None,
            "store_in_git": git_worktree(path),
            "project_file": project,
            "project_exists": bool(project) and os.path.isfile(project)}
