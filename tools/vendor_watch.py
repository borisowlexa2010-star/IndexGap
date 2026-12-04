#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Следит за страницами поставщиков, от которых зависит пакет.

Списки краулеров, эндпоинты, цены, модели и правила robots.txt в `indexgap`
переписаны с чужих страниц, а эти страницы меняются без предупреждения.
Еженедельный прогон обслуживания должен узнавать об этом раньше пользователей.
Инструмент скачивает страницы из `tools/vendor_watch.json`, приводит их к
тексту, сравнивает с последним снимком в `tools/vendor_watch_state.json` и
печатает, что изменилось и какие файлы пакета это затрагивает (`affects`).

Чего он не делает — и это намеренно:

* Не правит пакет. Изменение хеша — повод прочитать официальную страницу,
  а не факт. Решение о новой цифре или новом боте принимает человек (или
  агент) после чтения страницы.
* Не считает недоступность изменением. 403 от прокси, таймаут, капча или
  «Just a moment…» от антибота — отдельный список «недоступно»; иначе каждая
  блокировка выглядела бы как переписанная документация.
* Не ходит в сеть без `--fetch`. Без флага печатает план и проверяет список.

Снимок на страницу: хеш нормализованного текста, время, отрывок до 4 КБ
(для диффа) и отпечатки строк — по ним видно, какие строки появились, даже
если изменение ниже отрывка. Для лент — последние записи (заголовок, дата,
ссылка); новые записи печатаются целиком.

Запуск:
    python3 tools/vendor_watch.py                    # план, без сети
    python3 tools/vendor_watch.py --fetch            # отчёт
    python3 tools/vendor_watch.py --fetch --update   # отчёт и новый снимок
    python3 tools/vendor_watch.py --fetch --json     # для машины
    python3 tools/vendor_watch.py --freshness        # даты в indexgap/data

Код выхода 0 всегда, кроме `--strict`: тогда 1, если что-то изменилось,
появилось или пропало (404/410). Недоступность код выхода не меняет.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime
import difflib
import hashlib
import json
import re
import socket
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WATCH = ROOT / "tools" / "vendor_watch.json"
STATE = ROOT / "tools" / "vendor_watch_state.json"

# Без адреса почты и имени: только название инструмента и репозиторий.
USER_AGENT = "indexgap-vendor-watch (+https://github.com/borisowlexa2010-star/IndexGap)"
KINDS = ("changelog", "docs", "bots", "api")
FORMATS = ("html", "markdown", "text", "feed", "json")
EXCERPT_BYTES = 4096
FEED_ITEMS = 20
MAX_LINE_PRINTS = 5000
MAX_BODY = 8 * 1024 * 1024
DIFF_LINES = 60


# ---------------------------------------------------------------- нормализация

# Содержимое этих тегов в текст не идёт: код, стили и обвязка сайта меняются
# на каждой выкладке и к смыслу страницы отношения не имеют.
_SKIP = {"script", "style", "noscript", "template", "svg", "nav", "header",
         "footer", "aside", "iframe", "button", "select", "form", "head"}
_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
         "meta", "param", "source", "track", "wbr"}
_BLOCK = {"p", "div", "section", "article", "main", "li", "ul", "ol", "tr",
          "td", "th", "table", "h1", "h2", "h3", "h4", "h5", "h6", "pre",
          "blockquote", "dt", "dd", "dl", "br", "hr", "title", "summary",
          "details", "figcaption", "caption"}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0
        self.title = ""
        self._in_title = False
        self.pre = 0

    def handle_starttag(self, tag, attrs):
        if tag in _VOID:
            if tag in _BLOCK:
                self.parts.append("\n")
            return
        if tag in _SKIP:
            self.skip += 1
        if tag == "title":
            self._in_title = True
        if tag == "pre":
            self.pre += 1
        if tag in _BLOCK:
            self.parts.append("\n")

    def handle_startendtag(self, tag, attrs):
        if tag in _BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in _VOID:
            return
        if tag in _SKIP and self.skip:
            self.skip -= 1
        if tag == "title":
            self._in_title = False
        if tag == "pre" and self.pre:
            self.pre -= 1
        if tag in _BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if not self.skip:
            # Перевод строки в исходнике HTML — тот же пробел; строки текста
            # задают только блочные теги и <pre>. Иначе перенос абзаца в
            # редакторе поставщика выглядел бы как изменение страницы.
            self.parts.append(data if self.pre else re.sub(r"\s+", " ", data))


def collapse(text: str) -> str:
    """Пробелы внутри строки — в один, пустые строки — прочь."""
    lines = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = re.sub(r"[ \t\f\v ​]+", " ", line).strip()
        if line:
            lines.append(line)
    return "\n".join(lines)


def html_title(markup: str) -> str:
    parser = _Text()
    try:
        parser.feed(markup)
        parser.close()
    except Exception:                       # noqa: BLE001 — битая разметка
        pass
    return collapse(parser.title)


def normalise_html(markup: str) -> str:
    """HTML → текст без скриптов, стилей, навигации и шапки."""
    parser = _Text()
    parser.feed(markup)
    parser.close()
    return collapse("".join(parser.parts))


def normalise_text(text: str) -> str:
    return collapse(text)


def _drop_keys(value, keys):
    if isinstance(value, dict):
        return {k: _drop_keys(v, keys) for k, v in value.items() if k not in keys}
    if isinstance(value, list):
        return [_drop_keys(v, keys) for v in value]
    return value


def normalise_json(text: str, ignore_keys=()) -> str:
    """JSON → отсортированный вид без изменчивых ключей (`creationTime`)."""
    data = _drop_keys(json.loads(text), set(ignore_keys or ()))
    return json.dumps(data, ensure_ascii=False, sort_keys=True, indent=1)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _child_text(node, name: str) -> str:
    for child in node:
        if _local(child.tag) == name and child.text:
            return child.text.strip()
    return ""


def parse_feed(text: str) -> list[dict]:
    """RSS 2.0, RSS 1.0 и Atom → [{title, date, link}] в порядке ленты.

    Дата сборки ленты (`lastBuildDate`, `updated` у самой ленты) не берётся:
    она меняется на каждой выкладке и дала бы «изменение» без новых записей.
    """
    root = ET.fromstring(text.encode("utf-8") if isinstance(text, str) else text)
    items = []
    for node in root.iter():
        name = _local(node.tag)
        if name not in ("item", "entry"):
            continue
        title = collapse(_child_text(node, "title"))
        date = (_child_text(node, "pubDate") or _child_text(node, "published")
                or _child_text(node, "updated") or _child_text(node, "date"))
        link = ""
        for child in node:
            if _local(child.tag) != "link":
                continue
            href = child.get("href")
            rel = child.get("rel", "alternate")
            if href and rel == "alternate":
                link = href.strip()
                break
            if not href and child.text:
                link = child.text.strip()
                break
        if not link:
            link = _child_text(node, "guid") or _child_text(node, "id")
        items.append({"title": title, "date": collapse(date), "link": link})
    return items


def feed_text(items: list[dict]) -> str:
    return "\n".join(f"{i['date']} | {i['title']} | {i['link']}" for i in items)


def apply_hints(text: str, hints: dict | None) -> str:
    """`start`/`stop` вырезают нужную часть, `drop_lines` убирает шумные строки."""
    if not hints:
        return text
    start, stop = hints.get("start"), hints.get("stop")
    if start and start in text:
        text = text[text.index(start):]
    if stop and stop in text:
        text = text[:text.index(stop)]
    patterns = [re.compile(p) for p in hints.get("drop_lines", ())]
    if patterns:
        text = "\n".join(line for line in text.split("\n")
                         if not any(p.search(line) for p in patterns))
    return text.strip()


def detect_format(entry: dict, content_type: str, body: str) -> str:
    if entry.get("format") in FORMATS:
        return entry["format"]
    ctype = (content_type or "").lower()
    head = body.lstrip()[:300].lower()
    if "json" in ctype or head.startswith(("{", "[")):
        return "json"
    if any(t in ctype for t in ("rss", "atom")) or head.startswith("<?xml") and (
            "<rss" in head or "<feed" in head or "<rdf" in head):
        return "feed"
    if "markdown" in ctype:
        return "markdown"
    if "html" in ctype or head.startswith(("<!doctype html", "<html")):
        return "html"
    return "text"


# Страница проверки «вы не робот» — не документация. Сравнивать её с прошлым
# снимком значит поднять ложную тревогу о «переписанной» странице.
_CHALLENGE = re.compile(
    r"(вы не робот|just a moment\.\.\.|attention required! \| cloudflare|"
    r"checking your browser|enable javascript and cookies to continue|"
    r"captcha-delivery|cf-chl-|/cdn-cgi/challenge-platform|smartcaptcha|"
    r"access denied</title>|are you a robot|请输入验证码|安全验证)", re.I)


def looks_like_challenge(body: str) -> bool:
    return bool(_CHALLENGE.search(body[:20000]))


def normalise(entry: dict, content_type: str, body: str) -> dict:
    """Тело ответа → {format, text, items}. Исключение — разобрать не вышло."""
    fmt = detect_format(entry, content_type, body)
    items = None
    if fmt == "json":
        text = normalise_json(body, entry.get("ignore_keys"))
    elif fmt == "feed":
        items = parse_feed(body)
        text = feed_text(items)
    elif fmt == "html":
        text = normalise_html(body)
    else:
        text = normalise_text(body)
    text = apply_hints(text, entry.get("hints"))
    return {"format": fmt, "text": text, "items": items}


# ---------------------------------------------------------------- снимки

def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def line_prints(text: str) -> str:
    """Отпечатки строк: восемь шестнадцатеричных знаков на строку, без
    повторов, по порядку. Одной строкой — чтобы дифф снимка в git был
    одной строкой, а не тысячей."""
    seen = sorted({hashlib.sha256(line.encode("utf-8")).hexdigest()[:8]
                   for line in text.split("\n") if line})
    return " ".join(seen[:MAX_LINE_PRINTS])


def excerpt(text: str, limit: int = EXCERPT_BYTES) -> str:
    """Начало текста не длиннее `limit` байт UTF-8, по границе строки."""
    data = text.encode("utf-8")
    if len(data) <= limit:
        return text
    cut = data[:limit].decode("utf-8", "ignore")
    if "\n" in cut:
        cut = cut[:cut.rindex("\n")]
    return cut


def snapshot(entry: dict, norm: dict, fetched_at: str) -> dict:
    snap = {"url": entry["url"], "format": norm["format"],
            "hash": text_hash(norm["text"]), "fetched_at": fetched_at,
            "excerpt": excerpt(norm["text"]), "lines": line_prints(norm["text"])}
    if norm.get("items") is not None:
        snap["items"] = norm["items"][:FEED_ITEMS]
    return snap


def compare(entry: dict, norm: dict, old: dict | None) -> dict:
    """Новый текст против старого снимка → {status, diff, added, removed, new_items}."""
    result = {"id": entry["id"], "vendor": entry["vendor"], "url": entry["url"],
              "kind": entry["kind"], "affects": entry.get("affects", [])}
    new_hash = text_hash(norm["text"])
    if not old:
        result["status"] = "new"
        return result
    if old.get("hash") == new_hash:
        result["status"] = "same"
        return result
    result["status"] = "changed"
    if old.get("url") and old["url"] != entry["url"]:
        result["url_changed_from"] = old["url"]
    old_prints = set((old.get("lines") or "").split())
    new_lines = [line for line in norm["text"].split("\n") if line]
    added = [line for line in new_lines
             if hashlib.sha256(line.encode("utf-8")).hexdigest()[:8] not in old_prints]
    result["added_lines"] = added[:200]
    new_prints = {hashlib.sha256(line.encode("utf-8")).hexdigest()[:8] for line in new_lines}
    result["removed_count"] = len(old_prints - new_prints) if old_prints else None
    old_ex = (old.get("excerpt") or "").split("\n")
    new_ex = excerpt(norm["text"]).split("\n")
    diff = list(difflib.unified_diff(old_ex, new_ex, "было", "стало", lineterm="", n=1))
    result["diff"] = diff[:DIFF_LINES]
    if norm.get("items") is not None:
        known = {(i.get("link"), i.get("title")) for i in old.get("items") or []}
        result["new_items"] = [i for i in norm["items"][:FEED_ITEMS]
                               if (i.get("link"), i.get("title")) not in known]
    return result


# ---------------------------------------------------------------- сеть

class Unreachable(Exception):
    """Страницу не удалось получить: это не изменение страницы."""


class Gone(Exception):
    """404/410: адрес в списке устарел — его надо поправить руками."""


def http_get(url: str, timeout: float) -> tuple[str, str]:
    """GET → (content_type, текст). Сюда тесты подставляют свою функцию."""
    # text/markdown в Accept — не случайность: документация Google и сайты
    # на Mintlify отдают по нему Markdown без обвязки, и снимок не дёргается
    # от каждой правки меню.
    req = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml,"
                  "application/json,text/markdown,text/plain;q=0.9,*/*;q=0.5"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(MAX_BODY)
            ctype = resp.headers.get("Content-Type", "")
            charset = resp.headers.get_content_charset() or "utf-8"
    except urllib.error.HTTPError as exc:
        if exc.code in (404, 410):
            raise Gone(f"HTTP {exc.code}") from None
        raise Unreachable(f"HTTP {exc.code}") from None
    except urllib.error.URLError as exc:
        raise Unreachable(f"{type(exc.reason).__name__}: {exc.reason}"[:200]) from None
    except (socket.timeout, TimeoutError):
        raise Unreachable("timeout") from None
    except (OSError, ValueError) as exc:
        raise Unreachable(f"{type(exc).__name__}: {exc}"[:200]) from None
    try:
        text = body.decode(charset, "replace")
    except LookupError:
        text = body.decode("utf-8", "replace")
    return ctype, text


def fetch_entry(entry: dict, timeout: float, getter=None) -> dict:
    """→ {"norm": …} | {"unreachable": причина} | {"gone": причина}."""
    getter = getter or http_get
    try:
        ctype, body = getter(entry["url"], timeout)
    except Gone as exc:
        return {"gone": str(exc)}
    except Unreachable as exc:
        return {"unreachable": str(exc)}
    if looks_like_challenge(body):
        return {"unreachable": "anti-bot challenge page"}
    try:
        norm = normalise(entry, ctype, body)
    except (ValueError, ET.ParseError) as exc:
        return {"unreachable": f"unparseable {entry.get('format') or ctype}: {exc}"[:200]}
    if not norm["text"].strip():
        return {"unreachable": "empty page after normalisation"}
    return {"norm": norm}


# ---------------------------------------------------------------- список и снимок

def load_watch(path: Path = WATCH) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return data["sources"]


def validate_watch(sources: list[dict], root: Path = ROOT) -> list[str]:
    """Ошибки списка: повтор id, чужой kind, не https, `affects` на файл,
    которого нет."""
    errors, seen = [], set()
    for entry in sources:
        sid = entry.get("id", "?")
        for key in ("id", "vendor", "url", "kind", "affects"):
            if not entry.get(key):
                errors.append(f"{sid}: нет поля {key}")
        if sid in seen:
            errors.append(f"{sid}: id повторяется")
        seen.add(sid)
        if entry.get("kind") not in KINDS:
            errors.append(f"{sid}: kind {entry.get('kind')!r} не из {KINDS}")
        if entry.get("format") and entry["format"] not in FORMATS:
            errors.append(f"{sid}: format {entry['format']!r} не из {FORMATS}")
        if not str(entry.get("url", "")).startswith("https://"):
            errors.append(f"{sid}: адрес не https")
        for target in entry.get("affects") or []:
            if not (root / target).exists():
                errors.append(f"{sid}: affects {target} — такого файла нет")
    return errors


def load_state(path: Path = STATE) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data.setdefault("pages", {})
    data.setdefault("unreachable", {})
    return data


def save_state(state: dict, path: Path = STATE) -> None:
    Path(path).write_text(json.dumps(state, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                          encoding="utf-8")


def now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()


def run(sources: list[dict], state: dict, *, timeout: float = 20.0, workers: int = 8,
        getter=None, fetched_at: str | None = None) -> tuple[dict, dict]:
    """Скачивает и сравнивает. → (отчёт, новый снимок). Старый снимок не
    меняется; у недоступной страницы в новом снимке остаётся прежний."""
    fetched_at = fetched_at or now_iso()
    pages = state.get("pages", {})
    report = {"checked_at": fetched_at, "changed": [], "new": [], "same": [],
              "unreachable": [], "gone": []}
    new_state = {"_comment": state.get("_comment") or (
        "Snapshot for tools/vendor_watch.py: rewritten by --fetch --update. "
        "Pages missing from `pages` have never been reachable from the "
        "environment that ran the update; see `unreachable`."),
        "pages": {}, "unreachable": {}}

    def one(entry):
        return entry, fetch_entry(entry, timeout, getter)

    with concurrent.futures.ThreadPoolExecutor(max(1, workers)) as pool:
        results = list(pool.map(one, sources))

    for entry, got in results:
        sid = entry["id"]
        old = pages.get(sid)
        if "norm" in got:
            res = compare(entry, got["norm"], old)
            report[res["status"]].append(res if res["status"] != "same" else sid)
            new_state["pages"][sid] = snapshot(entry, got["norm"], fetched_at)
            continue
        key = "gone" if "gone" in got else "unreachable"
        reason = got[key]
        report[key].append({"id": sid, "vendor": entry["vendor"], "url": entry["url"],
                            "reason": reason, "affects": entry.get("affects", []),
                            "last_snapshot": (old or {}).get("fetched_at")})
        if old:
            new_state["pages"][sid] = old
        new_state["unreachable"][sid] = {"reason": reason, "at": fetched_at}
    return report, new_state


# ---------------------------------------------------------------- вывод

def format_report(report: dict) -> str:
    out = [f"Проверка страниц поставщиков: {report['checked_at']}"]
    counts = {k: len(report[k]) for k in ("changed", "new", "same", "unreachable", "gone")}
    out.append("изменилось {changed}, новых {new}, без изменений {same}, "
               "недоступно {unreachable}, адрес не найден {gone}".format(**counts))

    for res in report["changed"]:
        out.append("")
        out.append(f"ИЗМЕНИЛОСЬ  {res['id']}  ({res['vendor']}, {res['kind']})")
        out.append(f"  {res['url']}")
        out.append(f"  затрагивает: {', '.join(res['affects'])}")
        for item in res.get("new_items") or []:
            out.append(f"  + запись: {item['date']} | {item['title']} | {item['link']}")
        if res.get("added_lines") and not res.get("new_items"):
            out.append(f"  новых строк: {len(res['added_lines'])}"
                       + (f", исчезло строк: {res['removed_count']}"
                          if res.get("removed_count") is not None else ""))
            for line in res["added_lines"][:15]:
                out.append(f"  + {line[:240]}")
        if res.get("diff"):
            out.append("  дифф отрывка:")
            out.extend("    " + line[:240] for line in res["diff"])
        elif not res.get("added_lines") and not res.get("new_items"):
            out.append("  строки только исчезли или переставлены; отрывок не изменился")
    for res in report["new"]:
        out.append("")
        out.append(f"НОВАЯ  {res['id']}  ({res['vendor']}): снимка ещё не было — {res['url']}")
        out.append(f"  затрагивает: {', '.join(res['affects'])}")
    if report["gone"]:
        out.append("")
        out.append("АДРЕС НЕ НАЙДЕН (поправьте tools/vendor_watch.json):")
        for res in report["gone"]:
            out.append(f"  {res['id']}: {res['reason']} — {res['url']}")
    if report["unreachable"]:
        out.append("")
        out.append("НЕДОСТУПНО (это не изменение; проверьте из другой сети):")
        for res in report["unreachable"]:
            last = res.get("last_snapshot") or "снимка нет"
            out.append(f"  {res['id']}: {res['reason']} — {res['url']} (последний снимок: {last})")
    if report["changed"] or report["new"]:
        out.append("")
        out.append("Изменение хеша — повод прочитать официальную страницу, а не "
                   "готовая правка: факты в пакете меняются только после чтения.")
    return "\n".join(out)


def format_plan(sources: list[dict], state: dict) -> str:
    out = [f"Страниц в списке: {len(sources)}; со снимком: "
           f"{sum(1 for s in sources if s['id'] in state['pages'])}. "
           "Сеть не использовалась — добавьте --fetch."]
    vendor = None
    for entry in sources:
        if entry["vendor"] != vendor:
            vendor = entry["vendor"]
            out.append(f"\n{vendor}")
        mark = "снимок" if entry["id"] in state["pages"] else "нет снимка"
        out.append(f"  {entry['id']:40} {entry['kind']:9} {mark:10} {entry['url']}")
    return "\n".join(out)


def main(argv=None, getter=None) -> int:
    ap = argparse.ArgumentParser(description="Следит за страницами поставщиков, "
                                 "от которых зависит indexgap.")
    ap.add_argument("--fetch", action="store_true", help="скачать страницы (без флага — только план)")
    ap.add_argument("--update", action="store_true", help="переписать снимок после проверки")
    ap.add_argument("--json", action="store_true", help="отчёт в JSON")
    ap.add_argument("--strict", action="store_true",
                    help="код 1, если что-то изменилось, появилось или адрес не найден")
    ap.add_argument("--only", help="id через запятую")
    ap.add_argument("--vendor", help="только этот поставщик (как в списке)")
    ap.add_argument("--timeout", type=float, default=20.0)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--watch", default=str(WATCH))
    ap.add_argument("--state", default=str(STATE))
    ap.add_argument("--freshness", action="store_true",
                    help="вместо страниц — даты в indexgap/data (tools/data_freshness.py)")
    ap.add_argument("--max-age", type=int, default=90, help="для --freshness: порог в днях")
    args = ap.parse_args(argv)

    if args.freshness:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import data_freshness
        fwd = ["--max-age", str(args.max_age), "--watch", args.watch]
        if args.json:
            fwd.append("--json")
        if args.strict:
            fwd.append("--strict")
        return data_freshness.main(fwd)

    sources = load_watch(Path(args.watch))
    errors = validate_watch(sources)
    if errors:
        print("Ошибки в списке страниц:\n  " + "\n  ".join(errors), file=sys.stderr)
        return 2
    if args.only:
        wanted = {x.strip() for x in args.only.split(",") if x.strip()}
        unknown = wanted - {s["id"] for s in sources}
        if unknown:
            print(f"Нет таких id: {', '.join(sorted(unknown))}", file=sys.stderr)
            return 2
        sources = [s for s in sources if s["id"] in wanted]
    if args.vendor:
        sources = [s for s in sources if s["vendor"].lower() == args.vendor.lower()]

    state = load_state(Path(args.state))
    if not args.fetch:
        if args.json:
            print(json.dumps({"sources": sources, "snapshots": sorted(state["pages"])},
                             ensure_ascii=False, indent=1))
        else:
            print(format_plan(sources, state))
        return 0

    report, new_state = run(sources, state, timeout=args.timeout, workers=args.workers,
                            getter=getter)
    if args.update:
        # Частичный прогон (--only/--vendor) не стирает снимки остальных страниц.
        merged = {"_comment": new_state["_comment"],
                  "pages": dict(state["pages"]), "unreachable": dict(state["unreachable"])}
        all_ids = {s["id"] for s in load_watch(Path(args.watch))}
        for sid in [s["id"] for s in sources]:
            merged["unreachable"].pop(sid, None)
        merged["pages"].update(new_state["pages"])
        merged["unreachable"].update(new_state["unreachable"])
        merged["pages"] = {k: v for k, v in merged["pages"].items() if k in all_ids}
        merged["unreachable"] = {k: v for k, v in merged["unreachable"].items() if k in all_ids}
        save_state(merged, Path(args.state))
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=1))
    else:
        print(format_report(report))
        if args.update:
            print(f"\nСнимок записан: {args.state}")
    if args.strict and (report["changed"] or report["new"] or report["gone"]):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
