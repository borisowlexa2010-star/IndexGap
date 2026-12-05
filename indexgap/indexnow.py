# -*- coding: utf-8 -*-
"""
IndexNow по всему портфелю: `indexgap indexnow setup` и `indexgap indexnow push`.

`indexnow push --source manifest` (старое имя — `notify`) сообщает об изменениях
одного проекта по манифесту содержимого; этот режим живёт в cli.py, потому что
читает страницы. Здесь — то же для проектов, у которых манифеста нет или он не
нужен:

  * `setup` — новый ключ для каждого проекта, файл ключа в каталоге
    публикации и запись в `indexgap.json` (раздел `"indexnow"`). Ключ не
    секрет — файл лежит на сайте открыто, — но у каждого домена он свой:
    чужой даёт 403. Уже настроенный проект не трогается.
  * `push --changed` — изменившиеся адреса из `lastmod` sitemap (или из
    `git diff` каталога страниц) уходят на api.indexnow.org тем же кодом, что
    у `push --source manifest` (`publish.submit_indexnow`). Без `--send` сеть не трогается.
    Ответ каждой отправки дописывается в журнал рядом с indexgap.json, и
    следующий прогон берёт дату оттуда.

Находка `indexnow-missing` — у проекта нет ни ключа в indexgap.json, ни файла
ключа в сборке, или ключ записан, а файла нет.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from datetime import datetime, timezone
from urllib.parse import urlsplit

from . import install, publish
from .core import SourceError, read_json_object, write_file
from .i18n import tr

SECTION = "indexnow"
LOG_NAME = ".indexgap-indexnow.jsonl"
# Каталоги, которые генераторы публикуют как корень сайта: Next.js, Astro,
# Vite, Hugo и Jekyll-шаблоны кладут файлы для корня сюда.
PUBLISH_DIRS = ("public", "static")
_KEY_FILE = re.compile(r"^([A-Za-z0-9-]{8,128})\.txt$")


# ── настройки проекта ───────────────────────────────────────────────────────

def read_json(path: str) -> dict:
    return read_json_object(path, strict=True)


def section(config: dict) -> dict:
    """Раздел `"indexnow"` конфига; что угодно другое — пустой раздел."""
    value = (config or {}).get(SECTION)
    return dict(value) if isinstance(value, dict) else {}


def _resolve(base: str, value: str) -> str:
    if not value:
        return ""
    return value if os.path.isabs(value) else os.path.normpath(os.path.join(base, value))


def key_files(directory: str) -> list:
    """Файлы ключа IndexNow в каталоге: `<ключ>.txt`, внутри которого сам ключ."""
    found = []
    try:
        names = sorted(os.listdir(directory))
    except OSError:
        return found
    for name in names:
        match = _KEY_FILE.match(name)
        if not match:
            continue
        path = os.path.join(directory, name)
        try:
            with open(path, "r", encoding="utf-8-sig") as fh:
                body = fh.read(256).strip()
        except (OSError, UnicodeDecodeError):
            continue
        if body == match.group(1):
            found.append(match.group(1))
    return found


def guess_key_dir(base: str) -> str:
    """Каталог публикации рядом с indexgap.json — `public/` или `static/` — или пусто."""
    for name in PUBLISH_DIRS:
        path = os.path.join(base, name)
        if os.path.isdir(path):
            return path
    return ""


def state(config: dict, config_path: str, root: str = "") -> dict:
    """
    Что известно об IndexNow проекта без сети.

    {"key", "key_dir", "key_file", "found": [ключи из файлов], "ok"}.
    Ищется в каталоге ключа из конфига, затем в каталоге страниц и в
    `public/`/`static/` рядом с конфигом.
    """
    base = os.path.dirname(os.path.abspath(config_path)) if config_path else \
        os.path.abspath(root or ".")
    own = section(config)
    key = str(own.get("key") or "").strip()
    key_dir = _resolve(base, str(own.get("key_dir") or ""))
    places = [p for p in (key_dir, root, guess_key_dir(base)) if p]
    found = []
    for place in dict.fromkeys(places):
        for item in key_files(place):
            if item not in found:
                found.append(item)
    key_file = ""
    if key and key_dir and os.path.isfile(os.path.join(key_dir, f"{key}.txt")):
        key_file = os.path.join(key_dir, f"{key}.txt")
    elif key and key in found:
        key_file = key
    return {"key": key, "key_dir": key_dir, "key_file": key_file, "found": found,
            "ok": bool(key and key_file) or (not key and bool(found))}


def finding(config: dict, config_path: str, root: str = "") -> list:
    """Находка `indexnow-missing` — список из одной находки или пустой."""
    info = state(config, config_path, root)
    if info["ok"]:
        return []
    where = os.path.basename(config_path) if config_path else "indexgap.json"
    if info["key"]:
        return [("warning", where, "indexnow-missing",
                 tr("ключ IndexNow записан в {a0}, а файла {a1}.txt в каталоге публикации "
                    "нет — отправка получит 403. indexgap indexnow setup положит файл заново",
                    a0=where, a1=info["key"]))]
    return [("warning", where, "indexnow-missing",
             tr("IndexNow не настроен: ни ключа в indexgap.json, ни файла ключа в сборке. "
                "Bing, Яндекс, Seznam и Naver узнают об изменениях только при обходе — "
                "indexgap indexnow setup"))]


def write_section(config_path: str, values: dict) -> None:
    """Дописывает раздел `"indexnow"` в indexgap.json, остальное не трогая."""
    data = read_json(config_path)
    merged = section(data)
    merged.update({k: v for k, v in values.items() if v not in (None, "")})
    data[SECTION] = merged
    # Атомарно: оборванная запись не должна оставить indexgap.json полуфайлом.
    write_file(config_path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def _relative(path: str, base: str) -> str:
    try:
        rel = os.path.relpath(path, base)
    except ValueError:
        return path
    return rel.replace(os.sep, "/")


def setup(config_path: str, key_dir: str = "", rotate: bool = False,
          sitemap: str = "") -> dict:
    """
    Ключ, файл ключа и запись в indexgap.json для одного проекта.

    Возвращает {"status": "created"|"kept"|"repaired"|"rotated"|"no_dir", "key",
    "key_file", "config"}. Уже настроенный проект остаётся как был: новый ключ
    — только с `rotate`.
    """
    data = read_json(config_path)
    base = os.path.dirname(os.path.abspath(config_path))
    own = section(data)
    key = str(own.get("key") or "").strip()
    target = (os.path.abspath(key_dir) if key_dir else
              _resolve(base, str(own.get("key_dir") or "")) or guess_key_dir(base))
    out = {"config": config_path, "key": key, "key_file": "", "status": "", "key_dir": target}
    if not target:
        out["status"] = "no_dir"
        return out
    status = "kept"
    if rotate or not key:
        status = "rotated" if key else "created"
        key = install.new_indexnow_key()
    else:
        publish.check_key(key)
    path = os.path.join(target, f"{key}.txt")
    if not os.path.isfile(path):
        if status == "kept":
            status = "repaired"
        path = publish.write_key_file(target, key)
    values = {"key": key, "key_dir": _relative(target, base)}
    if sitemap:
        values["sitemap"] = sitemap
    if status != "kept" or own.get("key_dir") != values["key_dir"] or \
            (sitemap and own.get("sitemap") != sitemap):
        write_section(config_path, values)
    out.update({"key": key, "key_file": path, "status": status})
    return out


# ── что изменилось ──────────────────────────────────────────────────────────

def _host_of(url: str) -> str:
    return (urlsplit(url or "").hostname or "").lower()


def from_sitemap(source: str, since: str, site: str, fetch: bool = False) -> dict:
    """
    Адреса sitemap с `lastmod` не раньше `since` (YYYY-MM-DD).

    Адрес без lastmod изменившимся не считается: о нём ничего не известно.
    Без `since` — все адреса. Sitemap по URL читается только с `fetch`.
    """
    from . import doctor
    if source.startswith(("http://", "https://")) and not fetch:
        raise SourceError(tr("{a0} — это адрес в сети. Скачать sitemap — значит выйти в "
                             "сеть: добавь --fetch или назови файл из сборки.", a0=source))
    result = doctor.read_sitemap(source)
    if result.get("error") and not result.get("urls"):
        raise SourceError(tr("sitemap не прочитан: {a0}", a0=result["error"]))
    host = _host_of(site)
    stamps = result.get("stamps") or [""] * len(result["urls"])
    changed, undated, foreign = [], 0, 0
    for url, stamp in zip(result["urls"], stamps):
        if host and _host_of(url) != host:
            foreign += 1
            continue
        when = publish._day(stamp)
        if since and not when:
            undated += 1
            continue
        if since and when < since:
            continue
        changed.append(url)
    return {"urls": list(dict.fromkeys(changed)), "undated": undated, "foreign": foreign,
            "total": len(result["urls"])}


def _git(args: list, cwd: str) -> str:
    try:
        done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                              timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        raise SourceError(tr("git не запустился: {a0}", a0=exc))
    if done.returncode != 0:
        raise SourceError(tr("git {a0}: {a1}", a0=" ".join(args),
                             a1=(done.stderr or done.stdout).strip()[:300]))
    return done.stdout


def from_git(root: str, site: str, since: str) -> dict:
    """
    Страницы, чьи файлы изменились в git с ревизии `since` (коммит, тег, ветка
    или `HEAD~5`), плюс незакоммиченные правки. Удалённые файлы не в счёт:
    страницы больше нет.
    """
    from .core import load_pages
    if not since:
        raise SourceError(tr("--source git: нужен --since с ревизией, от которой считать "
                             "изменения (например --since HEAD~1 или тег прошлого релиза)."))
    top = _git(["rev-parse", "--show-toplevel"], root).strip()
    names = _git(["diff", "--name-only", "--diff-filter=ACMR", since, "--", "."], root)
    names += _git(["ls-files", "--others", "--exclude-standard", "--", "."], root)
    touched = set()
    for line in names.splitlines():
        line = line.strip()
        if not line:
            continue
        # diff печатает путь от корня репозитория, ls-files — от каталога.
        for candidate in (os.path.join(top, line), os.path.join(root, line)):
            if os.path.exists(candidate):
                touched.add(os.path.realpath(candidate))
    pages, _problems = load_pages(root, site)
    urls = sorted(p.url for p in pages
                  if os.path.realpath(p.path) in touched and publish.indexable(p))
    return {"urls": urls, "files": len(touched)}


# ── журнал ──────────────────────────────────────────────────────────────────

def log_path(config_path: str, root: str = "") -> str:
    base = os.path.dirname(os.path.abspath(config_path)) if config_path else \
        os.path.abspath(root or ".")
    return os.path.join(base, LOG_NAME)


def last_push(path: str, site: str) -> str:
    """Дата последней принятой отправки этого сайта из журнала — или пусто."""
    host = _host_of(site)
    last = ""
    try:
        # Испорченная строка журнала (не UTF-8) пропускается, как и не-JSON.
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(entry, dict) or entry.get("host") != host:
                    continue
                if entry.get("accepted"):
                    last = max(last, str(entry.get("at") or "")[:10])
    except OSError:
        return ""
    return last


def append_log(path: str, entry: dict) -> None:
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def push(project: dict, send: bool = False, source: str = "sitemap", since: str = "",
         first: bool = False, fetch: bool = False, urls: list = None) -> dict:
    """
    Один проект: изменившиеся адреса → api.indexnow.org.

    `project` — {"name", "site", "root", "config", "sitemap", "key"}. Возвращает
    {"name", "urls", "since", "since_from", "outcome", "log", "error", "note"}.
    """
    out = {"name": project.get("name") or project.get("site"), "urls": [], "since": since,
           "since_from": "flag" if since else "", "outcome": None, "log": "", "error": "",
           "notes": []}
    config_path = project.get("config") or ""
    config = read_json(config_path) if config_path and os.path.isfile(config_path) else {}
    own = section(config)
    key = str(project.get("key") or own.get("key") or "").strip()
    site = project.get("site") or config.get("site") or ""
    if not site:
        raise SourceError(tr("{a0}: не знаю адреса сайта — нужен site в indexgap.json или "
                             "--site.", a0=out["name"]))
    if not key:
        raise SourceError(tr("{a0}: ключа IndexNow нет — запусти indexgap indexnow setup "
                             "или передай --key.", a0=out["name"]))
    publish.check_key(key)
    log = log_path(config_path, project.get("root") or "")
    out["log"] = log
    base = os.path.dirname(os.path.abspath(config_path)) if config_path else ""
    if urls is not None:
        out["urls"] = list(dict.fromkeys(urls))
    else:
        if not since and source == "sitemap":
            since = last_push(log, site)
            out["since"] = since
            out["since_from"] = "log" if since else ""
        if source == "git":
            found = from_git(project.get("root") or base or ".", site, since)
            if found["files"] and not found["urls"]:
                out["notes"].append(tr("изменились {a0} файл(ов), но ни один не страница "
                                       "сайта, открытая для индексации", a0=found["files"]))
        else:
            sitemap = project.get("sitemap") or _resolve(base, str(own.get("sitemap") or ""))
            if not sitemap:
                raise SourceError(tr("{a0}: нужен sitemap — --sitemap, поле sitemap проекта "
                                     "в портфеле или \"indexnow\": {{\"sitemap\": …}} в "
                                     "indexgap.json.", a0=out["name"]))
            found = from_sitemap(sitemap, since, site, fetch=fetch)
            if found["undated"]:
                out["notes"].append(tr("{a0} адрес(ов) без lastmod пропущено: о них неизвестно, "
                                       "менялись ли они", a0=found["undated"]))
            if found["foreign"]:
                out["notes"].append(tr("{a0} адрес(ов) с чужого хоста пропущено: IndexNow "
                                       "отвечает 422 на адреса не с host", a0=found["foreign"]))
        out["urls"] = found["urls"]
    if send and not out["since"] and urls is None and source == "sitemap" and not first:
        raise SourceError(tr("{a0}: прошлых отправок в журнале нет и --since не задан, "
                             "поэтому изменившимся считается весь sitemap ({a1} URL). Если "
                             "это и есть первая отправка — добавь --first; иначе задай "
                             "--since YYYY-MM-DD.", a0=out["name"], a1=len(out["urls"])))
    if not out["urls"]:
        return out
    outcome = publish.submit_indexnow(out["urls"], site, key,
                                      key_location=own.get("key_location") or None,
                                      dry_run=not send)
    out["outcome"] = outcome
    if send:
        append_log(log, {
            "at": now(), "host": _host_of(site), "site": site, "source":
            "list" if urls is not None else source, "since": out["since"],
            "urls": len(out["urls"]), "accepted": len(outcome["accepted"]),
            "pending": bool(outcome.get("pending")),
            "results": [{k: v for k, v in r.items() if k != "sample"}
                        for r in outcome["results"]],
            "sample": out["urls"][:5]})
    return out


def own_config(path: str, site: str, explicit: bool = False) -> str:
    """
    Конфиг проекта — или пусто, если найденный indexgap.json описывает другой сайт.

    find_config смотрит и уровнем выше: проект без своего конфига подхватил
    бы indexgap.json соседа — и его ключ, который на этом домене даст 403.
    Явно названный конфиг принимается как есть.
    """
    if not path or explicit:
        return path or ""
    try:
        theirs = str(read_json(path).get("site") or "")
    except SourceError:
        return path
    if theirs and _host_of(theirs) != _host_of(site):
        return ""
    return path


def projects_from_portfolio(path: str) -> list:
    """Проекты портфеля с их indexgap.json: явным полем `config` или найденным рядом."""
    from . import portfolio, settings
    out = []
    for spec in portfolio.read_portfolio(path):
        config = own_config(spec.get("config") or settings.find_config(spec["root"]),
                            spec["site"], explicit=bool(spec.get("config")))
        out.append({"name": spec["name"], "site": spec["site"], "root": spec["root"],
                    "config": config or "", "sitemap": spec.get("sitemap") or ""})
    return out
