# -*- coding: utf-8 -*-
"""
Ответы ИИ, собранные не этим пакетом: руками, браузером или чужим инструментом.

Форматы определяются по содержимому, а не по имени файла:

  * каталог `answers/<engine>/<id>.md` — ответы, скопированные из приложения
    руками (`collected_via: app_paste`); `answers-s2/` и `answers-s3/` —
    повторные замеры тех же вопросов;
  * JSON со `schema_version: open-geo.run-artifact.v1` — прогон open-geo,
    снятый браузером (`browser`);
  * JSON со `schemaVersion: canonry.results-export/v1` — выгрузка
    `cnry results export`: провайдеры `cdp:*` — браузер, остальные — API;
  * JSON самого пакета: результат `indexgap cite --send` (API) или прошлый
    `indexgap cite --import-answers` — с заполненными руками списками.

Способ сбора (`collected_via`) записывается в каждый ответ и дальше не
смешивается: приложение и API отвечают по-разному, и общая доля из них
не значит ничего.
"""

from __future__ import annotations

import json
import os
import re

from .core import SourceError
from .i18n import tr
from .prompts import engine_key

OPEN_GEO = "open-geo.run-artifact.v1"
CANONRY = "canonry.results-export/v1"
SCHEMA = "indexgap.aeo-answers/v1"
VIA = ("api", "app_paste", "browser")

URL_RE = re.compile(r"https?://[^\s)\]>\"'<`]+")
_SAMPLE_DIR = re.compile(r"-s(\d+)$")


def _urls(text: str) -> list:
    out = []
    for url in URL_RE.findall(text or ""):
        url = url.rstrip(".,;:!?")
        if url not in out:
            out.append(url)
    return out


def _front_matter(text: str) -> tuple:
    """(поля, текст без шапки): `collected_via` и `note` в шапке ответа."""
    match = re.match(r"\A---\s*\n(.*?)\n---\s*\n", text, re.S)
    if not match:
        return {}, text
    fields = {}
    for line in match.group(1).splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            fields[key.strip().lower()] = value.strip().strip("\"'")
    return fields, text[match.end():]


def folder_via(path: str) -> str:
    """
    Способ сбора по умолчанию для каталога ответов: `app_paste`, если каталог
    не говорит иного. Говорить он может двумя способами: словом `browser`
    в имени (`answers-browser/`, `answers_browser-s2/`) или файлом `meta.json`
    в корне каталога с полем `collected_via`. Шапка ответа сильнее обоих.
    """
    from .core import read_text
    meta = os.path.join(path, "meta.json")
    if os.path.isfile(meta):
        text, _ = read_text(meta)
        try:
            data = json.loads(text)
        except ValueError:
            data = None
        via = str((data or {}).get("collected_via") or "").lower() \
            if isinstance(data, dict) else ""
        if not isinstance(data, dict) or (via and via not in VIA):
            raise SourceError(tr("{a0}: collected_via — одно из {a1}, а стоит «{a2}»",
                                 a0=meta, a1=", ".join(VIA), a2=via or text.strip()[:40]))
        if via:
            return via
    name = _SAMPLE_DIR.sub("", os.path.basename(os.path.normpath(path)).lower())
    if "browser" in re.split(r"[-_.\s]+", name):
        return "browser"
    return "app_paste"


def _markdown(path: str) -> list:
    from .core import read_text
    name = os.path.basename(os.path.normpath(path))
    found = _SAMPLE_DIR.search(name)
    sample = int(found.group(1)) if found else 1
    default = folder_via(path)
    out, skipped = [], []
    for engine in sorted(os.listdir(path)):
        folder = os.path.join(path, engine)
        if not os.path.isdir(folder):
            if engine.lower().endswith((".md", ".txt")):
                skipped.append(engine)
            continue
        for fname in sorted(os.listdir(folder)):
            if not fname.lower().endswith((".md", ".txt")):
                continue
            text, _ = read_text(os.path.join(folder, fname))
            # Ответ, сохранённый в Windows, приходит с \r\n: текст ответа
            # и разбор шапки не должны зависеть от системы.
            text = text.replace("\r\n", "\n").replace("\r", "\n")
            fields, body = _front_matter(text)
            via = (fields.get("collected_via") or default).lower()
            if via not in VIA:
                raise SourceError(tr("{a0}: collected_via — одно из {a1}, а стоит «{a2}»",
                                     a0=os.path.join(folder, fname), a1=", ".join(VIA), a2=via))
            out.append({"engine": engine_key(engine), "id": os.path.splitext(fname)[0],
                        "prompt": "",
                        "sample": sample, "collected_via": via, "text": body,
                        "urls": _urls(body), "domains": [],
                        "note": fields.get("note", ""),
                        "source": os.path.join(name, engine, fname)})
    if not out:
        raise SourceError(tr("{a0}: ответов не найдено. Нужна раскладка "
                             "answers/<engine>/<id>.md — по папке на движок.", a0=path))
    return out, skipped


def _open_geo(data: dict, path: str) -> list:
    run = data.get("run") or {}
    # open-geo зовёт движки по сценарию захвата: google — это AI Overviews.
    engine = str(run.get("engine") or "open-geo")
    engine = {"google": "aioverview", "chatgpt_search": "chatgpt", "claude_search": "claude",
              "yandex_neuro": "alice"}.get(engine, engine_key(engine))
    out, counts = [], {}
    for item in data.get("results") or []:
        if not isinstance(item, dict) or not item.get("overview_present"):
            # Ответа не было: AI-блок не показался. Это не «бренд не назван»,
            # а отсутствие ответа, и в знаменатель оно не идёт.
            continue
        query = str(item.get("query") or "")
        counts[query] = counts.get(query, 0) + 1
        links = [link for key in ("citations", "sources") for link in item.get(key) or ()
                 if isinstance(link, dict)]
        urls = []
        for link in links:
            url = str(link.get("url") or "")
            if url and url not in urls:
                urls.append(url)
        text = str(item.get("answer_text_md") or "")
        for url in _urls(text):
            if url not in urls:
                urls.append(url)
        out.append({"engine": engine, "id": "", "prompt": query, "sample": counts[query],
                    "collected_via": "browser", "text": text, "urls": urls,
                    "domains": [str(link.get("domain") or "") for link in links if link.get("domain")],
                    "lens": item.get("lens") or "",
                    "note": "prior_context" if item.get("prior_context") else "",
                    "source": os.path.basename(path)})
    return out


def _canonry(data: dict, path: str) -> list:
    out, counts = [], {}
    for item in data.get("records") or []:
        if not isinstance(item, dict):
            continue
        provider = str(item.get("provider") or "")
        text = item.get("answerText")
        urls = [u for u in (item.get("citedUrls") or []) if isinstance(u, str)]
        for source in item.get("groundingSources") or []:
            uri = source.get("uri") if isinstance(source, dict) else ""
            if uri and uri not in urls:
                urls.append(uri)
        if text is None and not urls:
            continue
        engine = engine_key(provider.split(":", 1)[1] if provider.startswith("cdp:") else provider)
        query = str(item.get("query") or "")
        counts[(engine, query)] = counts.get((engine, query), 0) + 1
        out.append({"engine": engine, "id": "", "prompt": query,
                    "sample": counts[(engine, query)],
                    "collected_via": "browser" if provider.startswith("cdp:") else "api",
                    "text": str(text or ""), "urls": urls,
                    "domains": [d for d in item.get("citedDomains") or [] if isinstance(d, str)],
                    "note": "", "source": os.path.basename(path)})
    return out


def default_via(data: dict) -> str:
    """
    Способ сбора для ответа без поля `collected_via` — JSON прежних версий.

    Замер `cite --send` знает только API. Разбор `cite --import-answers` хранит
    на верхнем уровне список способов: если способ один, он и есть ответ;
    если его нет вовсе, ответы туда попадали из приложения руками.
    """
    top = data.get("collected_via")
    if isinstance(top, str) and top in VIA:
        return top
    if isinstance(top, list):
        known = [v for v in top if v in VIA]
        if len(known) == 1:
            return known[0]
    if data.get("schema") == SCHEMA:
        return "app_paste"
    return "api"


def _own(data: dict, path: str) -> list:
    out = []
    fallback = default_via(data)
    for item in data.get("answers") or []:
        if not isinstance(item, dict):
            continue
        via = item.get("collected_via") or fallback
        if via not in VIA:
            raise SourceError(tr("{a0}: collected_via — одно из {a1}, а стоит «{a2}»",
                                 a0=path, a1=", ".join(VIA), a2=via))
        entry = {"engine": str(item.get("engine") or item.get("provider") or ""),
                 "id": str(item.get("id") or ""), "prompt": str(item.get("prompt") or ""),
                 "sample": int(item.get("sample") or 1), "collected_via": via,
                 "text": str(item.get("text") or ""),
                 "urls": [u for u in item.get("urls") or item.get("cited_urls") or []
                          if isinstance(u, str)],
                 "domains": [], "note": str(item.get("note") or ""),
                 "search_off": item.get("searched") is False,
                 "source": item.get("source") or os.path.basename(path)}
        # Заполненное руками переезжает вместе с ответом.
        for key in ("recommended", "loss"):
            if key in item:
                entry[key] = item[key]
        out.append(entry)
    return out


def detect(path: str) -> tuple:
    """(формат, данные): markdown, open-geo, canonry или indexgap."""
    if os.path.isdir(path):
        return "markdown", None
    if not os.path.isfile(path):
        raise SourceError(tr("{a0}: нет ни такого файла, ни каталога.", a0=path))
    from .core import read_text
    text, _ = read_text(path)
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if isinstance(data, dict):
        if data.get("schema_version") == OPEN_GEO:
            return "open-geo", data
        if data.get("schemaVersion") == CANONRY:
            return "canonry", data
        if data.get("schema") == SCHEMA or isinstance(data.get("answers"), list):
            return "indexgap", data
        if isinstance(data.get("results"), list):
            raise SourceError(tr("{a0}: замер cite до 1.31 — в нём нет текстов ответов, "
                                 "и разобрать их нельзя. Повтори замер с --send.", a0=path))
        version = data.get("schema_version") or data.get("schemaVersion")
        if version:
            raise SourceError(tr("{a0}: формат {a1} не поддерживается. Читаются {a2} и {a3}.",
                                 a0=path, a1=version, a2=OPEN_GEO, a3=CANONRY))
    raise SourceError(tr("{a0}: не понять, что это. Нужен каталог answers/<engine>/<id>.md, "
                         "артефакт {a1}, выгрузка {a2} или JSON indexgap cite.",
                         a0=path, a1=OPEN_GEO, a2=CANONRY))


def load(path: str) -> dict:
    """{"format", "answers", "skipped"} — ответы в общей форме, ещё без разбора."""
    kind, data = detect(path)
    skipped = []
    if kind == "markdown":
        answers, skipped = _markdown(path)
    elif kind == "open-geo":
        answers = _open_geo(data, path)
    elif kind == "canonry":
        answers = _canonry(data, path)
    else:
        answers = _own(data, path)
    return {"format": kind, "answers": answers, "skipped": skipped, "path": path}
