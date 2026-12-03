# -*- coding: utf-8 -*-
"""
Что ИИ говорит о бренде неверно, и какие чужие страницы он цитирует.

**Факты.** Из ответов на вопросы с брендом и из предложений, где бренд
назван в остальных ответах, берутся цены и проценты — тем же разбором чисел,
что и в сверке страниц с данными (`facts.py`, `content.py`). Каждое такое
утверждение сравнивается с сайтом: каталогом сборки, живыми страницами (только
с `--fetch`) или датасетом. Цена, которой на сайте нет, когда цены этого
вида на сайте есть, — `ai-fact-wrong`. Рядом записывается источник, на
который ответ сослался у этого утверждения: чаще всего неверная цифра
приходит со страницы сравнения у конкурента, и чинить надо её, а не свой сайт.

**Цели.** Страницы, которые ИИ цитирует в ответах, кроме своего сайта
и сайтов конкурентов: списки, обзоры, каталоги. Вес — в скольких ответах
страница процитирована. С `--fetch` каждая страница скачивается и в ней
ищутся ваше имя и имена конкурентов. Страница, которую прочитать не удалось
(403, оболочка на JavaScript), никогда не считается страницей, где вас нет.
"""

from __future__ import annotations

import csv
import re
import urllib.error
import urllib.request
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .i18n import tr
from . import aeo_score as S
from . import prompts as P

TIMEOUT = 20
CAP = 3_000_000
MAX_FETCH = 100
# Меньше слов в видимом тексте — страница не прочитана: оболочка на JS,
# заглушка антибота или пустой ответ.
MIN_WORDS = 80
COMPARISON = re.compile(r"(?:^|[/\-_.])(?:vs|versus|alternatives?|compare|comparison|"
                        r"competitors?)(?:$|[/\-_.])", re.I)
DIRECTORY = re.compile(r"submit\s+(?:your|a)\s+(?:tool|product|app|site|startup|listing)|"
                       r"add\s+your\s+(?:tool|product|app|company|business|listing)|"
                       r"list\s+your\s+(?:tool|product|app|company|business)|"
                       r"suggest\s+a\s+(?:tool|product)|get\s+listed", re.I)
CARD = re.compile(r"class=[\"'][^\"']*\b(?:card|tile|listing-item)\b", re.I)
MIN_CARDS = 8


def fetch_page(url: str, timeout: int = TIMEOUT) -> dict:
    """GET со следованием редиректам: {"status", "html", "error"}. Только с --fetch."""
    from .core import request
    out = {"status": None, "html": "", "error": ""}
    try:
        with urllib.request.urlopen(request(url, headers={
                "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5"}),
                timeout=timeout) as response:
            out["status"] = response.status
            body = response.read(CAP + 1)[:CAP]
            charset = response.headers.get_content_charset() or "utf-8"
            out["html"] = body.decode(charset, "replace")
    except urllib.error.HTTPError as exc:
        out["status"] = exc.code
        exc.close()
    except (urllib.error.URLError, OSError, ValueError) as exc:
        out["error"] = str(getattr(exc, "reason", "") or exc)
    return out


# ── факты ────────────────────────────────────────────────────────────────────

def _facts(text: str) -> dict:
    from .facts import _facts_in
    out = {}
    _facts_in(text or "", out)
    return out


def _value(number) -> float:
    try:
        return float(number)
    except (TypeError, ValueError):
        return 0.0


def site_facts(pages: list) -> dict:
    """{вид: {число: (как написано, страница)}} — цены и проценты сайта."""
    out = {}
    for url, text in pages:
        for kind, numbers in _facts(text).items():
            for number, shown in numbers.items():
                out.setdefault(kind, {}).setdefault(number, (shown, url))
    return out


_CAPITAL = re.compile(r"\b[A-ZА-ЯЁ][\w\-]{2,}")


def _context(sentence: str, pages: list, m: S.Matcher) -> list:
    """
    Страницы, о которых говорит утверждение. «Аренда в Berlin — $1,650» надо
    сверять со страницей о Берлине, а не со всем сайтом: там, где у каждого
    города своя цена, цена другого города нашлась бы всегда. Берутся слова
    с заглавной буквы, которые встречаются меньше чем на половине страниц.
    """
    names = {n.lower() for n in m.canonical}
    words = {w for w in _CAPITAL.findall(sentence) if w.lower() not in names}
    picked = []
    for word in sorted(words):
        pattern = re.compile(r"(?<!\w)" + re.escape(word) + r"(?!\w)")
        hits = [page for page in pages if pattern.search(page[1])]
        if hits and len(hits) * 2 < len(pages):
            picked += [page for page in hits if page not in picked]
    return picked


def source_kind(url: str, m: S.Matcher) -> str:
    """Чей источник: own, competitor-comparison, competitor, comparison, other."""
    if not url:
        return ""
    owner = m.owner(P.host(url))
    path = urlsplit(url).path
    if owner == m.me:
        return "own"
    if owner:
        return "competitor-comparison" if COMPARISON.search(path) else "competitor"
    return "comparison" if COMPARISON.search(path) else "other"


def claims(answer: dict, m: S.Matcher) -> list:
    """Утверждения о бренде с числами: [{kind, number, shown, sentence, cited_url}]."""
    text = answer.get("text") or ""
    out = []
    for block in re.split(r"\n\s*\n", text):
        block_urls = [u.rstrip(".,;:!?") for u in S.URL_RE.findall(block)]
        prose, _ = S.prose_of(block)
        for start, sentence in S.sentences(prose):
            names = m.names_in(sentence)
            if any(n != m.me for n in names):
                continue           # чужая цена рядом с нашей: не понять, чья
            if m.me not in names and not answer.get("branded"):
                continue
            if any(t in sentence.lower() for t in m.confused):
                continue
            raw = block[start:start + len(sentence)]
            near = [u.rstrip(".,;:!?") for u in S.URL_RE.findall(raw)]
            cited = (near or block_urls or [""])[0]
            for kind, numbers in _facts(sentence).items():
                for number, shown in numbers.items():
                    out.append({"kind": kind, "number": number, "shown": shown,
                                "sentence": re.sub(r"\s+", " ", re.sub(r"[(\[]\s*[)\]]", " ", sentence)
                                                  ).strip()[:240],
                                "cited_url": cited})
    return out


def check_facts(result: dict, pages: list, brand: dict) -> dict:
    """Сверка утверждений ответов с сайтом. Возвращает блок `facts` и находки."""
    m = S.Matcher(brand)
    site = site_facts(pages)
    wrong, unverifiable, confirmed, issues = [], [], 0, []
    for r in result.get("answers") or ():
        where = f"{r['collected_via']}/{r['engine']}/{r['id']}#{r.get('sample') or 1}"
        for claim in claims(r, m):
            known = site.get(claim["kind"])
            narrow = _context(claim["sentence"], pages, m)
            if narrow:
                known = site_facts(narrow).get(claim["kind"]) or known
            if not known:
                unverifiable.append(dict(claim, answer=where))
                continue
            if claim["number"] in known:
                confirmed += 1
                continue
            closest = min(known, key=lambda n: abs(_value(n) - _value(claim["number"])))
            shown, page = known[closest]
            kind = source_kind(claim["cited_url"], m)
            entry = dict(claim, answer=where, claim=claim["shown"], site_value=shown,
                         site_page=page, source_kind=kind)
            wrong.append(entry)
            source = claim["cited_url"] or tr("без ссылки")
            if kind == "competitor-comparison":
                source = tr("{a0} — страница сравнения у конкурента", a0=source)
            elif kind == "comparison":
                source = tr("{a0} — страница сравнения", a0=source)
            issues.append(("critical", where, "ai-fact-wrong", tr(
                "ответ пишет {a0} («{a1}»), а на сайте {a2} — {a3}. Ответ ссылается здесь "
                "на {a4}", a0=claim["shown"], a1=claim["sentence"][:120], a2=shown,
                a3=page, a4=source)))
    return {"facts": {"wrong": wrong, "confirmed": confirmed,
                      "unverifiable": unverifiable[:50],
                      "site_values": sum(len(v) for v in site.values())},
            "issues": issues}


def pages_from_root(root: str, site: str) -> list:
    from .core import load_pages
    pages, _ = load_pages(root, site)
    return [(p.url, " ".join(x for x in (p.title, p.description, p.text) if x)) for p in pages]


def pages_from_rows(rows: list) -> list:
    """Датасет как источник фактов: строка — «страница» с адресом из url или path."""
    out = []
    for i, row in enumerate(rows or (), start=1):
        where = row.get("url") or row.get("path") or row.get("slug") or tr("строка {a0}", a0=i)
        out.append((where, " ".join(str(v) for v in row.values() if v)))
    return out


def pages_from_live(result: dict, site: str, fetch=None) -> tuple:
    """Главная, /pricing и свои страницы, на которые ссылаются ответы: (страницы, ошибки)."""
    from .core import visible_text
    fetch = fetch or fetch_page
    base = site.rstrip("/")
    urls = [base + "/", base + "/pricing"]
    for r in result.get("answers") or ():
        for url in r.get("own_urls") or ():
            if url not in urls:
                urls.append(url)
    pages, errors = [], []
    for url in urls[:MAX_FETCH]:
        got = fetch(url)
        if got.get("status") == 200 and got.get("html"):
            pages.append((url, visible_text(got["html"])))
        else:
            errors.append(f"{url}: {got.get('status') or got.get('error')}")
    return pages, errors


# ── цели ─────────────────────────────────────────────────────────────────────

def clean_url(url: str) -> str:
    """Адрес без #якоря и utm-меток: одна страница — одна строка."""
    parts = urlsplit(url)
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query)
                       if not k.lower().startswith("utm_")])
    return urlunsplit((parts.scheme, parts.netloc, parts.path or "/", query, ""))


GROUP_ORDER = ("absent", "below-competitors", "directory", "unreadable", "listed", "unchecked")


def _read(html: str, m: S.Matcher) -> dict:
    from .core import visible_text
    text = re.sub(r"\s+", " ", visible_text(html or ""))
    words = len(text.split())
    firsts = {}
    for name, patterns in m.patterns.items():
        hits = [mm.start() for pat in patterns for mm in pat.finditer(text)]
        if hits:
            firsts[name] = min(hits)
    directory = bool(DIRECTORY.search(text)) or len(CARD.findall(html or "")) >= MIN_CARDS
    return {"words": words, "firsts": firsts, "directory": directory}


def build_targets(result: dict, brand: dict, fetch=None) -> list:
    """Строки targets.csv: url, host, weight, we_listed, competitors_listed, group."""
    m = S.Matcher(brand)
    weight, hosts = {}, {}
    for r in result.get("answers") or ():
        if r.get("branded"):
            continue
        seen = set()
        for url in r.get("cited_urls") or ():
            url = clean_url(url)
            hostname = P.host(url)
            if not hostname or m.owner(hostname) or url in seen:
                continue
            seen.add(url)
            weight[url] = weight.get(url, 0) + 1
            hosts[url] = hostname
    rows = []
    ordered = sorted(weight, key=lambda u: (-weight[u], u))
    for n, url in enumerate(ordered):
        row = {"url": url, "host": hosts[url], "weight": weight[url], "we_listed": "",
               "competitors_listed": "", "group": "unchecked"}
        if fetch is not None and n < MAX_FETCH:
            got = fetch(url)
            seen = _read(got.get("html") or "", m) if got.get("status") == 200 else None
            if not seen or seen["words"] < MIN_WORDS:
                row["group"] = "unreadable"
                row["we_listed"] = "?"
            else:
                others = sorted((x for x in seen["firsts"] if x != m.me),
                                key=seen["firsts"].get)
                row["we_listed"] = "yes" if m.me in seen["firsts"] else "no"
                row["competitors_listed"] = ";".join(others)
                if seen["directory"]:
                    row["group"] = "directory"
                elif m.me not in seen["firsts"]:
                    row["group"] = "absent"
                elif any(seen["firsts"][x] < seen["firsts"][m.me] for x in others):
                    row["group"] = "below-competitors"
                else:
                    row["group"] = "listed"
        rows.append(row)
    rows.sort(key=lambda r: (GROUP_ORDER.index(r["group"]), -r["weight"], r["url"]))
    return rows


def write_targets(rows: list, path: str) -> None:
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["url", "host", "weight", "we_listed",
                                                "competitors_listed", "group"])
        writer.writeheader()
        writer.writerows(rows)
