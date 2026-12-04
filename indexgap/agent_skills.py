# -*- coding: utf-8 -*-
"""
Скиллы пакета для любого агента: `indexgap skills list | install | pack`.

`init` ставит скиллы в один проект и только для Claude Code. Здесь то же
знание об инструменте ставится туда, где его ищет выбранный агент, — из самого
установленного пакета, без клона репозитория: `uvx indexgap skills install`
работает там, где нет ничего, кроме uv.

**Реестр — это каталог.** Скилл — папка `indexgap/skills/<имя>/` с `SKILL.md`
(русский) и `SKILL.en.md`. Имя, назначение и языки читаются из фронтматтера,
поэтому новый скилл появляется в `list`, `install`, `pack`, плагине и MCP без
единой правки здесь. Агент — одна запись в AGENTS: куда класть скиллы и какой
файл с правилами дописать, с адресом документации, по которой это проверено.

Чужие файлы не перезаписываются: в `AGENTS.md`, `GEMINI.md` и правило Cursor
пишется только блок между маркерами BEGIN/END, повторный прогон заменяет его
и ничего не дописывает.
"""

from __future__ import annotations

import json
import os
import re
import zipfile

from .core import SourceError
from .i18n import N_, tr
from . import install

BLOCK_START = "<!-- BEGIN indexgap skills -->"
BLOCK_END = "<!-- END indexgap skills -->"

# Ограничения открытого формата Agent Skills (их же держат claude.ai и Claude
# Desktop при загрузке ZIP): имя — строчные латинские буквы, цифры и дефис,
# до 64 символов и совпадает с папкой; описание — до 1024 символов.
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
NAME_MAX = 64
DESCRIPTION_MAX = 1024

# Куда агент смотрит. `skills` — каталоги скиллов (формат SKILL.md),
# `rules` — файл, в который дописывается блок со списком скиллов: для агентов,
# которые скиллы видят не всегда, и для версий постарше. Пустое значение —
# в этой области агент файла не читает, и он не пишется.
# `native` — скилл копируется байт в байт, как это делает `init` (тогда
# `check` узнаёт устаревшую копию); иначе фронтматтер приводится к одной
# строке на поле — так его разбирают все парсеры, а не только YAML.
AGENTS = {
    "claude-code": {
        "title": "Claude Code",
        "skills": {"global": "~/.claude/skills", "project": ".claude/skills"},
        "rules": {},
        "native": True,
        "docs": "https://code.claude.com/docs/en/skills",
    },
    "codex": {
        "title": "OpenAI Codex",
        "skills": {"global": "~/.agents/skills", "project": ".agents/skills"},
        "rules": {"project": "AGENTS.md"},
        "docs": "https://developers.openai.com/codex/skills",
    },
    "cursor": {
        "title": "Cursor",
        "skills": {"global": "~/.agents/skills", "project": ".cursor/skills"},
        "rules": {"project": ".cursor/rules/indexgap.mdc"},
        "docs": "https://cursor.com/docs/skills",
        "note": N_("глобальный каталог Cursor по документации — ~/.agents/skills; "
                   "старые версии читали ~/.cursor/skills"),
    },
    "gemini": {
        "title": "Gemini CLI",
        "skills": {"global": "~/.gemini/skills", "project": ".gemini/skills"},
        "rules": {"project": "GEMINI.md"},
        "docs": "https://geminicli.com/docs/cli/skills/",
    },
    "generic": {
        "title": N_("любой агент с AGENTS.md"),
        "skills": {"global": "~/.agents/skills", "project": ".agents/skills"},
        "rules": {"project": "AGENTS.md"},
        "docs": "https://agents.md/",
    },
}


# ── чтение скиллов ───────────────────────────────────────────────────────────

def _split(text: str) -> tuple:
    """(строки фронтматтера, тело). Без фронтматтера — ([], текст)."""
    text = text.lstrip("﻿")
    if not text.startswith("---"):
        return [], text
    lines = text.split("\n")
    for i in range(1, len(lines)):
        if lines[i].rstrip("\r") == "---":
            return [line.rstrip("\r") for line in lines[1:i]], "\n".join(lines[i + 1:])
    return [], text


def frontmatter(text: str) -> list:
    """
    Поля фронтматтера по порядку: [(ключ, значение или None, исходные строки)].

    Разбирается только то, что встречается в скиллах: `ключ: значение` и
    сложенный блок `ключ: >` с отступом. Значение остальных форм — None, их
    строки переносятся как есть.
    """
    lines, _ = _split(text)
    fields = []
    i = 0
    while i < len(lines):
        found = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", lines[i])
        if not found:
            if fields:
                fields[-1][2].append(lines[i])
            i += 1
            continue
        key, rest = found.group(1), found.group(2).strip()
        raw = [lines[i]]
        i += 1
        block = []
        while i < len(lines) and (lines[i].startswith((" ", "\t")) or not lines[i].strip()):
            block.append(lines[i])
            i += 1
        raw += block
        if rest in (">", ">-", "|", "|-"):
            words = [b.strip() for b in block]
            if rest.startswith(">"):
                value = " ".join(w for w in words if w)
            else:
                value = "\n".join(words).strip()
        elif block:
            value = None
        elif rest[:1] in ("'", '"'):
            try:
                value = json.loads(rest) if rest[0] == '"' else rest[1:-1].replace("''", "'")
            except ValueError:
                value = None
        else:
            value = rest
        fields.append([key, value, raw])
    return fields


def meta(text: str) -> dict:
    return {key: value for key, value, _ in frontmatter(text) if value is not None}


def normalized(text: str) -> str:
    """
    SKILL.md с фронтматтером в одну строку на поле.

    `description: >` — правильный YAML, но Codex отвергает многострочные
    значения, а простые парсеры видят в них пустую строку. Значение пишется
    в двойных кавычках через JSON: такая строка — корректный YAML.
    """
    fields = frontmatter(text)
    _, body = _split(text)
    if not fields:
        return text
    out = ["---"]
    for key, value, raw in fields:
        if value is None:
            out += raw
        elif key in ("name",) and NAME_RE.match(value):
            out.append(f"{key}: {value}")
        else:
            out.append(f"{key}: {json.dumps(value, ensure_ascii=False)}")
    out.append("---")
    return "\n".join(out) + "\n" + body


def purpose(description: str) -> str:
    """Назначение одной строкой: описание до первой точки или двоеточия."""
    text = " ".join((description or "").split())
    found = re.search(r"[.:;](\s|$)", text)
    if found:
        text = text[:found.start()]
    return text if len(text) <= 110 else text[:107].rstrip() + "…"


def catalog() -> list:
    """
    Все скиллы пакета: [{name, langs, files, description по языкам}].

    Папка без `SKILL.md` пропускается: это не скилл, а заготовка.
    """
    source = install.skills_source()
    skills = []
    for name in sorted(os.listdir(source)):
        folder = os.path.join(source, name)
        base = os.path.join(folder, "SKILL.md")
        if not os.path.isdir(folder) or not os.path.isfile(base):
            continue
        files = {"ru": base}
        for entry in sorted(os.listdir(folder)):
            found = re.match(r"^SKILL\.([a-z]{2})\.md$", entry)
            if found:
                files[found.group(1)] = os.path.join(folder, entry)
        descriptions = {}
        for lang, path in files.items():
            with open(path, encoding="utf-8") as fh:
                descriptions[lang] = meta(fh.read()).get("description", "")
        skills.append({"name": name, "langs": sorted(files), "files": files,
                       "description": descriptions})
    if not skills:
        raise SourceError(tr("в пакете не оказалось ни одного скилла"))
    return skills


def skill_text(skill: dict, lang: str) -> str:
    """Текст скилла на языке `lang`; перевода нет — русский оригинал."""
    path = skill["files"].get(lang) or skill["files"]["ru"]
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def select(skills: list, only: str) -> list:
    names = [n.strip() for n in (only or "").split(",") if n.strip()]
    if not names:
        return skills
    known = {s["name"]: s for s in skills}
    # `review` вместо `indexgap-review` — так скилл зовут люди.
    picked, unknown = [], []
    for name in names:
        skill = known.get(name) or known.get("indexgap-" + name)
        if skill is None:
            unknown.append(name)
        elif skill not in picked:
            picked.append(skill)
    if unknown:
        raise SourceError(tr("нет таких скиллов: {a0}. Есть: {a1}",
                             a0=", ".join(unknown), a1=", ".join(sorted(known))))
    return picked


def problems(text: str, folder: str) -> list:
    """Что во фронтматтере нарушает формат Agent Skills (и правила загрузки в claude.ai)."""
    data = meta(text)
    found = []
    name, description = data.get("name", ""), data.get("description", "")
    if not name:
        found.append(tr("нет поля name"))
    elif not NAME_RE.match(name) or len(name) > NAME_MAX:
        found.append(tr("name {a0}: только строчные латинские буквы, цифры и дефис, "
                        "не длиннее {a1} символов", a0=name, a1=NAME_MAX))
    elif name != folder:
        found.append(tr("name {a0} не совпадает с папкой {a1}", a0=name, a1=folder))
    if not description:
        found.append(tr("нет поля description"))
    elif len(description) > DESCRIPTION_MAX:
        found.append(tr("description длиной {a0} символов, а можно не больше {a1}",
                        a0=len(description), a1=DESCRIPTION_MAX))
    return found


# ── установка ────────────────────────────────────────────────────────────────

def _agent(name: str) -> dict:
    if name not in AGENTS:
        raise SourceError(tr("неизвестный агент {a0}. Есть: {a1}",
                             a0=name, a1=", ".join(AGENTS)))
    return AGENTS[name]


def _rules_block(skills: list, lang: str, skills_dir: str) -> str:
    """Блок для AGENTS.md / GEMINI.md / правила Cursor: где скиллы и как звать пакет."""
    lines = [BLOCK_START,
             tr("## IndexGap: скиллы для programmatic SEO"),
             "",
             tr("Перед работой со сгенерированными страницами, sitemap, IndexNow или "
                "ИИ-поиском открой подходящий скилл и следуй ему:"),
             ""]
    for skill in skills:
        description = skill["description"].get(lang) or skill["description"]["ru"]
        lines.append(f"- `{skills_dir}/{skill['name']}/SKILL.md` — {purpose(description)}")
    lines += ["",
              tr("Команды — `indexgap …`. Если её нет: `uvx indexgap …` (без установки) "
                 "или `pipx install indexgap`."),
              BLOCK_END]
    return "\n".join(lines)


def _in_lang(lang: str, make):
    """Текст на языке скиллов, а не на языке вывода команды."""
    from . import i18n
    was = i18n.get_lang()
    i18n.set_lang(lang if lang in i18n.LANGS else "en")
    try:
        return make()
    finally:
        i18n.set_lang(was)


_MDC_HEAD = ("---\n"
             "description: IndexGap skills for programmatic SEO: checks before publishing, "
             "sitemap, IndexNow, AI search\n"
             "alwaysApply: false\n"
             "---\n\n")


def plan(agent: str = "claude-code", scope: str = "project", project: str = ".",
         lang: str = "ru", only: str = "", home: str = None) -> dict:
    """
    Что и куда будет записано: {root, files: [{path, text, kind, status}], notes}.

    Ничего не пишет — это делает `write`. Так `--dry-run` показывает ровно то,
    что сделал бы настоящий прогон.
    """
    info = _agent(agent)
    if scope not in ("global", "project"):
        raise SourceError(tr("область установки — global или project, а не {a0}", a0=scope))
    home = os.path.expanduser("~") if home is None else home
    root = os.path.abspath(home if scope == "global" else (project or "."))
    if scope == "project" and not os.path.isdir(root):
        raise SourceError(tr("Каталога {a0} нет.", a0=root))
    skills = select(catalog(), only)
    rel_dir = info["skills"][scope]
    base = (os.path.join(home, *rel_dir[2:].split("/")) if rel_dir.startswith("~/")
            else os.path.join(root, *rel_dir.split("/")))
    files = []
    for skill in skills:
        text = skill_text(skill, lang)
        if not info.get("native"):
            text = normalized(text)
        files.append({"path": os.path.join(base, skill["name"], "SKILL.md"), "text": text,
                      "kind": "skill", "name": skill["name"]})
    rules = info["rules"].get(scope)
    if rules:
        path = os.path.join(root, *rules.split("/"))
        # В блоке — все скиллы indexgap в каталоге, а не только поставленные
        # сейчас: `--only plan` после полной установки не должен прятать от
        # агента остальные.
        listed = [s for s in catalog() if s in skills or os.path.isfile(
            os.path.join(base, s["name"], "SKILL.md"))]
        block = _in_lang(lang, lambda: _rules_block(listed, lang, rel_dir))
        existing = install._existing_text(path)
        if path.endswith(".mdc") and not existing:
            existing = _MDC_HEAD
        files.append({"path": path, "kind": "rules", "block": block,
                      "text": install.merged_block(existing, block, BLOCK_START, BLOCK_END)})
    for item in files:
        current = None
        if os.path.isfile(item["path"]):
            with open(item["path"], encoding="utf-8", newline="") as fh:
                current = fh.read()
        item["status"] = ("created" if current is None
                          else "unchanged" if current == item["text"] else "updated")
    notes = [info["note"]] if info.get("note") else []
    return {"agent": agent, "title": info["title"], "scope": scope, "root": root,
            "skills_dir": base, "files": files, "notes": notes, "docs": info["docs"]}


def write(result: dict) -> dict:
    """Записывает то, что насчитал `plan`. В проекте — только внутрь проекта."""
    root = result["root"]
    for item in result["files"]:
        if item["status"] == "unchanged":
            continue
        path = item["path"]
        if result["scope"] == "project":
            install._inside(root, os.path.dirname(path) if item["kind"] == "skill" else path)
            install._inside(root, path)
        elif os.path.islink(path):
            # В домашнем каталоге ссылкой бывает сам ~/.claude (менеджеры
            # dotfiles), и это нормально; но ссылку на месте файла скилла
            # перезаписывать нельзя — запись ушла бы неизвестно куда.
            raise SourceError(tr("{a0} — символическая ссылка; писать по ней не стал.",
                                 a0=path))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(item["text"])
    return result


# ── ZIP для claude.ai и Claude Desktop ───────────────────────────────────────

_EPOCH = (1980, 1, 1, 0, 0, 0)


def pack(out_dir: str, lang: str = "en", only: str = "") -> list:
    """
    По ZIP на скилл: внутри папка `<имя>/SKILL.md` — так их принимает загрузка
    своего скилла в claude.ai и Claude Desktop. Английские — `<имя>.zip`,
    остальные языки — `<имя>.<язык>.zip`, чтобы в одном каталоге лежали все.

    Архив воспроизводимый: одна дата у всех записей, поэтому одинаковые
    скиллы дают одинаковые байты.
    """
    skills = select(catalog(), only)
    os.makedirs(out_dir, exist_ok=True)
    made = []
    for skill in skills:
        text = normalized(skill_text(skill, lang))
        found = problems(text, skill["name"])
        if found:
            raise SourceError(tr("{a0}: фронтматтер не подходит для загрузки: {a1}",
                                 a0=skill["name"], a1="; ".join(found)))
        suffix = "" if lang == "en" else f".{lang}"
        path = os.path.join(out_dir, f"{skill['name']}{suffix}.zip")
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            folder = zipfile.ZipInfo(f"{skill['name']}/", _EPOCH)
            folder.external_attr = (0o40755 << 16) | 0x10
            archive.writestr(folder, b"")
            entry = zipfile.ZipInfo(f"{skill['name']}/SKILL.md", _EPOCH)
            entry.external_attr = 0o644 << 16
            entry.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(entry, text.encode("utf-8"))
        made.append(path)
    return made
