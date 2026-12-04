# -*- coding: utf-8 -*-
"""
Проверка домена перед покупкой: `indexgap domain-check DOMAIN… --project …`.

Что было на домене раньше, видно по Wayback Machine. CDX API архива отдаёт
список снимков главной (`output=json`, `fl`, `filter=statuscode:200`,
`collapse=timestamp:6` — один снимок в месяц, `from`/`to`, `limit`), по нему
считаются первая и последняя дата и провалы. Из истории берётся 5–10 снимков,
равномерно по времени, и каждый читается в сыром виде (`id_` — без панели
архива и без переписанных ссылок): заголовок, язык, кусок текста, внешние
ссылки.

По снимкам:

* совпадение темы с проектом — доля главных слов проекта (из brand.json,
  indexgap.json или сборки), которые встречаются в истории домена: high,
  medium или low. Слова — общим разбором пакета, для любого письма;
* следы прошлого спама: дорвей (заголовок из повторов и перечня ключей),
  смена языка, страница парковки, казино/фарма/взрослое/микрозаймы вне ниши
  проекта, следы PBN (много внешних ссылок на разные сайты).

Ссылки — только из выгрузки, которую человек сделал сам (`--links`): поля API
Ahrefs v3 (`domain`, `anchor`, `first_seen`, …) или простой CSV
`domain,anchor,first_seen`. Другие форматы не угадываются.

Вердикт — buy-and-build, redirect-only или skip, с причинами и заметкой о
политике Google против злоупотребления истёкшими доменами. Ничего не
покупается и не отправляется; сеть — только с `--fetch`, только публичные
страницы архива, с паузой между запросами и честным User-Agent пакета.
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import statistics
import time
from collections import Counter
from urllib.parse import urlencode, urlsplit

from .core import SourceError, read_text, strip_www
from .i18n import N_, tr
from . import refdata

VERDICTS = {
    "buy-and-build": N_("покупать и развивать как продолжение темы"),
    "redirect-only": N_("только 301 на родственный проект"),
    "skip": N_("не покупать"),
}
TOPIC = {"high": N_("высокое"), "medium": N_("среднее"), "low": N_("низкое"),
         "unknown": N_("не определено")}
CATEGORIES = {"casino": N_("казино и ставки"), "pharma": N_("фарма"),
              "adult": N_("взрослый контент"), "loans": N_("микрозаймы")}

def load() -> dict:
    return refdata.load("domain_check.json",
                        require={"spam_terms": dict, "cdx_endpoint": str})


# ── домен ────────────────────────────────────────────────────────────────────

_DOMAIN = re.compile(r"^(?=.{1,253}$)(?!-)[a-z0-9-]{1,63}(?:\.[a-z0-9-]{1,63})+$")


def normalize_domain(value: str) -> str:
    from .prompts import host
    name = host(value)
    try:
        name = name.encode("idna").decode("ascii")
    except UnicodeError:
        pass
    if not _DOMAIN.match(name):
        raise SourceError(tr("Не домен: {a0}. Нужно имя вида lumenly.example.", a0=value))
    return name


# ── CDX ──────────────────────────────────────────────────────────────────────

def cdx_url(domain: str, since: str = "", until: str = "", data=None) -> str:
    """Запрос к CDX: снимки главной с ответом 200, HTML, не больше одного в месяц."""
    data = data or load()
    params = [("url", domain), ("output", "json"), ("fl", ",".join(data["cdx_fields"])),
              ("filter", "statuscode:200"), ("filter", "mimetype:text/html"),
              ("collapse", "timestamp:6"), ("limit", str(data["cdx_limit"]))]
    if since:
        params.append(("from", since))
    if until:
        params.append(("to", until))
    return data["cdx_endpoint"] + "?" + urlencode(params)


def snapshot_url(row: dict, data=None) -> str:
    data = data or load()
    return data["snapshot_url"].format(timestamp=row["timestamp"], original=row["original"])


def parse_cdx(text: str, source: str = "CDX") -> list:
    """
    Строки ответа CDX в `output=json`: первая строка — имена полей. Пустой
    ответ — пустой список (снимков нет), а не ошибка.
    """
    text = (text or "").strip()
    if not text:
        return []
    try:
        rows = json.loads(text)
    except ValueError as exc:
        raise SourceError(tr("{a0}: не JSON ответа CDX ({a1})", a0=source, a1=exc))
    if not isinstance(rows, list) or (rows and not isinstance(rows[0], list)):
        raise SourceError(tr("{a0}: ожидался ответ CDX с output=json — список строк, первая "
                             "из них — имена полей", a0=source))
    if not rows:
        return []
    head = [str(h) for h in rows[0]]
    if "timestamp" not in head or "original" not in head:
        raise SourceError(tr("{a0}: в ответе CDX нет полей timestamp и original", a0=source))
    out = []
    for row in rows[1:]:
        if not isinstance(row, list) or len(row) != len(head):
            continue
        item = dict(zip(head, (str(v) for v in row)))
        if not re.fullmatch(r"\d{8,14}", item["timestamp"]):
            continue
        if item.get("statuscode") not in (None, "", "200"):
            continue
        out.append(item)
    out.sort(key=lambda r: r["timestamp"])
    return out


def _month(ts: str) -> int:
    return int(ts[:4]) * 12 + int(ts[4:6]) - 1


def _date(ts: str) -> str:
    return f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}"


def history(rows: list, gap_months: int) -> dict:
    """Первая и последняя дата, снимков по годам, провалы длиннее gap_months."""
    if not rows:
        return {"first": "", "last": "", "count": 0, "years": {}, "gaps": []}
    years = Counter(r["timestamp"][:4] for r in rows)
    gaps = []
    for a, b in zip(rows, rows[1:]):
        months = _month(b["timestamp"]) - _month(a["timestamp"])
        if months > gap_months:
            gaps.append({"from": _date(a["timestamp"]), "to": _date(b["timestamp"]),
                         "months": months})
    return {"first": _date(rows[0]["timestamp"]), "last": _date(rows[-1]["timestamp"]),
            "count": len(rows), "years": dict(sorted(years.items())), "gaps": gaps}


def sample(rows: list, n: int) -> list:
    """n снимков равномерно по истории, первый и последний — всегда."""
    if len(rows) <= n:
        return list(rows)
    if n <= 1:
        return [rows[-1]]
    step = (len(rows) - 1) / (n - 1)
    picked = sorted({round(i * step) for i in range(n)})
    return [rows[i] for i in picked]


# ── слова и тема ─────────────────────────────────────────────────────────────

def _stopwords() -> set:
    from .generate import STOPWORDS
    from .langid import ALL_WORDS
    return set(STOPWORDS) | ALL_WORDS


def terms(text: str) -> list:
    """
    Значимые слова текста, приведённые к основе. Иероглифика режется по
    знаку, поэтому для неё берутся пары соседних знаков.
    """
    from .core import is_dense, tokenize
    from .generate import _stem
    words = tokenize(text or "")
    if is_dense(words):
        cjk = [w for w in words if len(w) == 1 and "぀" <= w <= "﫿"]
        return [a + b for a, b in zip(cjk, cjk[1:])]
    stop = _stopwords()
    return [_stem(w) for w in words
            if len(w) >= 3 and not w.isdigit() and w not in stop]


def project_topic(path: str, extra: str = "", limit: int = 40) -> dict:
    """
    Главные слова проекта: {основа: вес}. Источник — brand.json (category_words,
    topic, description), indexgap.json (страницы из его `pages`) или каталог
    сборки (заголовки, H1, описания страниц). `--topic` добавляет слова.
    """
    docs = []
    if path:
        if os.path.isdir(path):
            docs = _pages_docs(path, "")
        elif os.path.isfile(path):
            text, _ = read_text(path)
            try:
                raw = json.loads(text)
            except ValueError as exc:
                raise SourceError(tr("{a0}: не JSON ({a1})", a0=path, a1=exc))
            if not isinstance(raw, dict):
                raise SourceError(tr("{a0}: ожидался объект верхнего уровня.", a0=path))
            if "brand" in raw:
                docs = _brand_docs(raw)
            else:
                docs = _config_docs(path)
        else:
            raise SourceError(tr("--project {a0}: нет такого файла или каталога", a0=path))
    if extra:
        docs.append(extra)
    weight = Counter()
    for doc in docs:
        weight.update(set(terms(doc)))
    return dict(weight.most_common(limit))


def _brand_docs(raw: dict) -> list:
    docs = []
    for key in ("category_words", "topic", "topics", "description", "keywords"):
        value = raw.get(key)
        if isinstance(value, str):
            docs.append(value)
        elif isinstance(value, list):
            docs.extend(str(v) for v in value if isinstance(v, str))
    return docs


def _config_docs(path: str) -> list:
    from .settings import load_config
    config = load_config(explicit=path)
    pages = config.get("pages") or ""
    if not pages:
        raise SourceError(tr("{a0}: нет поля pages — каталога со страницами проекта", a0=path))
    root = os.path.join(os.path.dirname(os.path.abspath(path)), pages)
    return _pages_docs(root, str(config.get("site") or ""))


def _pages_docs(root: str, site: str) -> list:
    from .core import load_pages
    pages, _ = load_pages(root, site or "https://site.example")
    docs = []
    for page in pages:
        heads = " ".join(text for level, text in (page.headings or []) if level <= 2)
        docs.append(" ".join((page.title or "", page.description or "", heads)))
    return docs


def topic_match(project: dict, snapshots: list, data=None) -> tuple:
    """(уровень, доля): какая доля веса слов проекта встречается в истории домена."""
    data = data or load()
    read = [s for s in snapshots if s.get("status") == "ok"]
    if not project or not read:
        return "unknown", 0.0
    seen = set()
    for snap in read:
        seen.update(snap["terms"])
    total = sum(project.values())
    share = sum(w for t, w in project.items() if t in seen) / total if total else 0.0
    if share >= data["topic"]["high"]:
        return "high", share
    if share >= data["topic"]["medium"]:
        return "medium", share
    return "low", share


# ── снимок ───────────────────────────────────────────────────────────────────

_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
_HTML_LANG = re.compile(r"<html\b[^>]*?\blang\s*=\s*[\"']?([A-Za-z]{2,3}(?:[-_][A-Za-z0-9]+)*)", re.I)
_HREF = re.compile(r"<a\b[^>]*?\bhref\s*=\s*[\"']?([^\"'\s>]+)", re.I)


def decode(body: bytes) -> str:
    from .core import _declared_charset
    for name in (_declared_charset(body), "utf-8"):
        if not name:
            continue
        try:
            return body.decode(name)
        except (LookupError, UnicodeDecodeError):
            continue
    return body.decode("utf-8", "replace")


def _registrable(hostname: str) -> str:
    parts = hostname.split(".")
    if len(parts) >= 3 and len(parts[-1]) == 2 and parts[-2] in ("co", "com", "net", "org", "ac", "gov"):
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def _has(text: str, term: str) -> bool:
    if " " in term or "." in term:
        return term in text
    return re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text) is not None


def spam_hits(text: str, data=None) -> dict:
    """{категория: найденные слова} — только категории, где слов не меньше порога."""
    data = data or load()
    low = (text or "").lower()
    out = {}
    for cat, words in data["spam_terms"].items():
        found = sorted({w for w in words if _has(low, w.lower())})
        if len(found) >= data.get("spam_min_terms", 2):
            out[cat] = found
    return out


def read_snapshot(html: str, domain: str, data=None) -> dict:
    """Заголовок, язык, кусок текста, внешние ссылки и признаки спама одного снимка."""
    from .core import html_unescape, visible_text
    from .langid import identify, primary
    data = data or load()
    found = _TITLE.search(html or "")
    title = re.sub(r"\s+", " ", html_unescape(found.group(1))).strip() if found else ""
    declared = _HTML_LANG.search(html or "")
    text = re.sub(r"\s+", " ", visible_text(html or "")).strip()
    lang, _, _ = identify(text)
    links = _HREF.findall(html or "")
    external, total = Counter(), 0
    ignore = set(data.get("outbound_ignore") or ())
    for href in links:
        href = html_unescape(href)
        if href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        total += 1
        hostname = (urlsplit(href).hostname or "").lower() if "//" in href else ""
        if not hostname:
            continue
        hostname = strip_www(hostname)
        reg = _registrable(hostname)
        if reg == _registrable(domain) or reg in ignore:
            continue
        external[reg] += 1
    low = (title + " " + text).lower()
    parked = [m for m in data["parking"] if m.lower() in low or m.lower() in (html or "").lower()[:20000]]
    return {
        "status": "ok", "title": title,
        "lang": primary(declared.group(1)) if declared else "",
        "text_lang": lang,
        "text": text[:300],
        "terms": sorted(set(terms(title + " " + text))),
        "words": len(text.split()),
        "external_domains": len(external), "links": total,
        "external_links": sum(external.values()),
        "parked": parked[:3],
        "spam": spam_hits(title + " " + text, data),
        "doorway": doorway(title, text, data),
    }


def doorway(title: str, text: str, data=None) -> str:
    """Причина считать снимок дорвеем или пусто: повторы и перечни ключей."""
    data = data or load()
    rule = data["doorway"]
    words = terms(title)
    if words:
        word, count = Counter(words).most_common(1)[0]
        if count >= rule["title_repeat"]:
            return tr("слово «{a0}» в заголовке {a1} раз", a0=word, a1=count)
    segments = [s for s in re.split(r"[|,;/•·–—]+", title or "") if s.strip()]
    if len(segments) >= rule["title_segments"]:
        return tr("заголовок — перечень из {a0} ключей", a0=len(segments))
    body = terms(text)
    if len(body) >= rule["text_min_words"]:
        word, count = Counter(body).most_common(1)[0]
        if count / len(body) >= rule["text_top_share"]:
            return tr("слово «{a0}» — {a1}% текста", a0=word, a1=round(100 * count / len(body)))
    return ""


# ── ссылки из выгрузки ───────────────────────────────────────────────────────

# Поля API Ahrefs v3 (site-explorer referring-domains, anchors, all-backlinks)
# и простой формат domain,anchor,first_seen. Ничего другого не угадывается.
LINK_COLUMNS = {
    "domain": ("domain", "root_domain_name"),
    "anchor": ("anchor",),
    "first_seen": ("first_seen",),
    "url_from": ("url_from",),
    "is_spam": ("is_spam",),
    "count": ("links_to_target", "refdomains"),
}


def read_links(path: str) -> list:
    """Строки выгрузки ссылок: domain, anchor, first_seen (ГГГГ-ММ), is_spam, count."""
    text, _ = read_text(path)
    text = text.lstrip("﻿")
    first = text.split("\n", 1)[0]
    delimiter = max(",\t;", key=first.count) if first else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    head = {(h or "").strip().lower(): h for h in (reader.fieldnames or [])}
    columns = {}
    for name, options in LINK_COLUMNS.items():
        for option in options:
            if option in head:
                columns[name] = head[option]
                break
    if "first_seen" not in columns or not ({"domain", "anchor", "url_from"} & set(columns)):
        raise SourceError(tr(
            "{a0}: не узнаю колонки. Нужны поля API Ahrefs (domain или anchor или url_from, "
            "плюс first_seen) или простой CSV domain,anchor,first_seen. Сейчас: {a1}",
            a0=path, a1=", ".join(reader.fieldnames or []) or "—"))
    out = []
    for row in reader:
        def get(name):
            return (row.get(columns[name]) or "").strip() if name in columns else ""
        domain = get("domain")
        if not domain and get("url_from"):
            domain = urlsplit(get("url_from")).hostname or ""
        seen = re.match(r"(\d{4})-(\d{2})", get("first_seen"))
        try:
            count = int(float(get("count"))) if get("count") else 1
        except ValueError:
            count = 1
        out.append({"domain": domain.lower(), "anchor": get("anchor"),
                    "first_seen": f"{seen.group(1)}-{seen.group(2)}" if seen else "",
                    "is_spam": get("is_spam").lower() in ("true", "1", "yes"),
                    "count": max(count, 1)})
    return out


def link_spikes(rows: list, data=None) -> list:
    """Месяцы, когда новых ссылок в разы больше обычного: [(ГГГГ-ММ, число, медиана)]."""
    data = data or load()
    rule = data["link_spike"]
    months = Counter()
    for row in rows:
        if row["first_seen"]:
            months[row["first_seen"]] += 1
    if len(months) < 2:
        return []
    first, last = min(months), max(months)
    y, m = int(first[:4]), int(first[5:])
    series = []
    while f"{y:04d}-{m:02d}" <= last:
        series.append(months.get(f"{y:04d}-{m:02d}", 0))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    median = statistics.median(series)
    base = max(median, 1)
    return [(month, n, median) for month, n in sorted(months.items())
            if n >= rule["min_links"] and n >= rule["factor"] * base]


def spam_anchors(rows: list, off_niche: set, data=None) -> dict:
    """{категория: [анкоры]} для анкоров с терминами вне ниши проекта."""
    data = data or load()
    out = {}
    for row in rows:
        low = row["anchor"].lower()
        if not low:
            continue
        for cat in off_niche:
            if any(_has(low, w.lower()) for w in data["spam_terms"][cat]):
                out.setdefault(cat, [])
                if row["anchor"] not in out[cat]:
                    out[cat].append(row["anchor"])
    return out


# ── сеть ─────────────────────────────────────────────────────────────────────

class Fetcher:
    """Вежливый клиент архива: пауза между запросами, свой User-Agent, один повтор на 429/503."""

    def __init__(self, delay: float, timeout: float, sleep=None, opener=None):
        self.delay, self.timeout, self.sleep = delay, timeout, sleep or time.sleep
        self.opener = opener
        self.calls = 0

    def get(self, url: str) -> tuple:
        """(код, тело в байтах или b"", ошибка)."""
        import urllib.error
        import urllib.request
        from .core import request
        for attempt in (0, 1):
            if self.calls:
                self.sleep(self.delay if not attempt else max(self.delay * 5, 10))
            self.calls += 1
            try:
                opener = self.opener or urllib.request.urlopen
                with opener(request(url), timeout=self.timeout) as resp:
                    return getattr(resp, "status", 200), resp.read(4_000_000), ""
            except urllib.error.HTTPError as exc:
                if getattr(exc, "fp", None) is not None:
                    exc.close()      # иначе Python 3.14 пишет ResourceWarning в stderr
                if exc.code in (429, 503) and not attempt:
                    continue
                return exc.code, b"", f"HTTP {exc.code}"
            except (urllib.error.URLError, OSError, ValueError) as exc:
                return 0, b"", str(getattr(exc, "reason", exc))
        return 0, b"", "retry"


# ── сборка ───────────────────────────────────────────────────────────────────

def check(domain: str, project: dict, cdx_rows: list, snapshots: dict, links=None,
          samples: int = 8, data=None) -> dict:
    """
    Итог по домену. `snapshots` — {timestamp: html или None}; None — снимок не
    прочитан. `links` — строки `read_links` или None, если выгрузки нет.
    """
    data = data or load()
    hist = history(cdx_rows, data["gap_months"])
    picked = sample(cdx_rows, samples)
    snaps = []
    for row in picked:
        html = snapshots.get(row["timestamp"])
        if html is None:
            snaps.append({"status": "?", "timestamp": row["timestamp"], "date": _date(row["timestamp"]),
                          "url": snapshot_url(row, data), "terms": []})
            continue
        snap = read_snapshot(html, domain, data)
        snap.update(timestamp=row["timestamp"], date=_date(row["timestamp"]),
                    url=snapshot_url(row, data))
        snaps.append(snap)
    level, share = topic_match(project, snaps, data)
    niche = set(project)
    off_niche = {cat for cat, words in data["spam_terms"].items()
                 if not niche & set(terms(" ".join(words)))}
    findings = _findings(domain, hist, snaps, level, off_niche, links, data)
    verdict, reasons = _verdict(hist, snaps, level, findings)
    return {"domain": domain, "history": hist, "snapshots": snaps,
            "topic": {"level": level, "share": round(share, 2)},
            "links": None if links is None else {"rows": len(links)},
            "findings": [{"level": f[0], "code": f[2], "message": f[3]} for f in findings],
            "verdict": verdict, "reasons": reasons,
            "policy_url": data["policy_url"], "cdx": cdx_url(domain, data=data)}


def _findings(domain, hist, snaps, level, off_niche, links, data) -> list:
    found = []
    read = [s for s in snaps if s["status"] == "ok"]
    doors = [s for s in read if s["doorway"]]
    if doors:
        found.append(("critical", domain, "domain-doorway", tr(
            "Снимки {a0} похожи на дорвей: {a1}.",
            a0=", ".join(s["date"] for s in doors[:3]), a1=doors[0]["doorway"])))
    spam = {}
    for snap in read:
        for cat, words in snap["spam"].items():
            if cat in off_niche:
                spam.setdefault(cat, (snap["date"], words))
    if spam:
        found.append(("critical", domain, "domain-spam-terms", tr(
            "В истории домена тема не по нише проекта: {a0}.",
            a0="; ".join(f"{tr(CATEGORIES.get(c, c))} ({d}: {', '.join(w[:4])})"
                         for c, (d, w) in sorted(spam.items())))))
    pbn = [s for s in read
           if s["external_domains"] >= data["pbn"]["external_domains"]
           and s["links"] and s["external_links"] / s["links"] >= data["pbn"]["external_share"]]
    if pbn:
        found.append(("warning", domain, "domain-pbn", tr(
            "Следы PBN: на снимке {a0} ссылки на {a1} сторонних сайтов, это {a2}% всех ссылок.",
            a0=pbn[0]["date"], a1=pbn[0]["external_domains"],
            a2=round(100 * pbn[0]["external_links"] / pbn[0]["links"]))))
    langs = [(s["date"], s["text_lang"] or s["lang"]) for s in read if s["text_lang"] or s["lang"]]
    distinct = []
    for _, lang in langs:
        if lang not in distinct:
            distinct.append(lang)
    if len(distinct) > 1:
        found.append(("warning", domain, "domain-lang-change", tr(
            "Язык сайта менялся: {a0}.",
            a0=" → ".join(f"{lang} ({date})" for date, lang in _changes(langs)))))
    parked = [s for s in read if s["parked"]]
    if parked:
        found.append(("info", domain, "domain-parked", tr(
            "Снимки {a0} — страница парковки или продажи домена («{a1}»).",
            a0=", ".join(s["date"] for s in parked[:3]), a1=parked[0]["parked"][0])))
    if level == "low":
        found.append(("warning", domain, "domain-topic-low", tr(
            "Тема прошлого сайта почти не совпадает с темой проекта.")))
    for gap in sorted(hist["gaps"], key=lambda g: -g["months"])[:1]:
        found.append(("info", domain, "domain-archive-gap", tr(
            "В архиве провал {a0} мес.: с {a1} по {a2} снимков главной нет — домен мог "
            "простаивать или менять владельца.", a0=gap["months"], a1=gap["from"], a2=gap["to"])))
    if links:
        anchors = spam_anchors(links, off_niche, data)
        flagged = sum(1 for r in links if r["is_spam"])
        if anchors:
            found.append(("critical", domain, "spam-anchors", tr(
                "Анкоры входящих ссылок не по нише проекта: {a0}.",
                a0="; ".join(f"{tr(CATEGORIES.get(c, c))}: «{'», «'.join(a[:3])}»"
                             for c, a in sorted(anchors.items())))))
        elif flagged:
            found.append(("warning", domain, "spam-anchors", tr(
                "Выгрузка помечает {a0} из {a1} строк как ссылки с известных спам-доменов (is_spam).",
                a0=flagged, a1=len(links))))
        spikes = link_spikes(links, data)
        if spikes:
            month, n, median = spikes[0]
            found.append(("warning", domain, "link-spike", tr(
                "Всплеск ссылок: {a0} новых в {a1} при обычных {a2} в месяц.",
                a0=n, a1=month, a2=median)))
    return found


def _changes(langs: list) -> list:
    out = []
    for date, lang in langs:
        if not out or out[-1][1] != lang:
            out.append((date, lang))
    return out


def _verdict(hist, snaps, level, findings) -> tuple:
    codes = {f[2]: f[0] for f in findings}
    reasons = []
    if not hist["count"]:
        return "buy-and-build", [tr("В архиве нет снимков главной: истории, как и риска, нет. "
                                    "Ссылочного веса от прошлого тоже не ждите.")]
    critical = [f for f in findings if f[0] == "critical"]
    if critical:
        reasons += [f"{f[2]}: {f[3]}" for f in critical]
        return "skip", reasons
    if level == "unknown":
        return "skip", [tr("Снимки не прочитаны — оценивать историю вслепую нельзя. "
                           "Повтори с --fetch или сохрани снимки.")]
    if level == "low":
        reasons.append(tr("Тема прошлого сайта не совпадает с проектом: продолжения не будет, "
                          "а новая тема на чужих ссылках — то, что Google называет "
                          "злоупотреблением истёкшими доменами."))
        return "skip", reasons
    order = ["skip", "redirect-only", "buy-and-build"]
    verdict = "buy-and-build" if level == "high" else "redirect-only"
    reasons.append(tr("Тема прошлого сайта совпадает с проектом: {a0}.", a0=tr(TOPIC[level])))
    for code in ("domain-lang-change", "domain-pbn", "link-spike"):
        if code in codes:
            verdict = order[max(order.index(verdict) - 1, 0)]
            reasons.append(next(f"{f[2]}: {f[3]}" for f in findings if f[2] == code))
    if verdict == "redirect-only":
        reasons.append(tr("Безопаснее не поднимать сайт заново, а поставить 301 на "
                          "страницу родственного проекта с той же темой."))
    return verdict, reasons


def offline_rows(path: str, domain: str, many: bool) -> list:
    """Сохранённый ответ CDX: файл (один домен) или каталог с <домен>.json."""
    if os.path.isdir(path):
        path = os.path.join(path, f"{domain}.json")
        if not os.path.isfile(path):
            raise SourceError(tr("--offline: нет файла {a0}", a0=path))
    elif many:
        raise SourceError(tr("--offline с файлом — только для одного домена; для нескольких "
                             "укажи каталог с файлами <домен>.json"))
    text, _ = read_text(path)
    return parse_cdx(text, path)


def offline_snapshots(directory: str, domain: str, rows: list) -> dict:
    """Сохранённые снимки: <каталог>/<домен>/<timestamp>.html или <каталог>/<timestamp>.html."""
    out = {}
    for row in rows:
        for path in (os.path.join(directory, domain, row["timestamp"] + ".html"),
                     os.path.join(directory, row["timestamp"] + ".html")):
            if directory and os.path.isfile(path):
                with open(path, "rb") as fh:
                    out[row["timestamp"]] = decode(fh.read())
                break
    return out
