# -*- coding: utf-8 -*-
"""
Сущность бренда: `indexgap entity --brand brand.json` и `cite --common-crawl`.

ИИ-ответ собирает «кто вы» из профилей вне сайта: Crunchbase, LinkedIn,
Wikidata, обзорные площадки, магазины приложений, карты. Если там другой год
основания, старый телефон или прошлогодние цены, ответ повторит их. Поэтому
`entity` — чек-лист профилей и сверка фактов, а не каталог для ссылок: каталоги
и их атрибуты ссылок — это `indexgap listings`, и G2 с Capterra там тоже есть.

Список площадок и дата его составления — данные (`data/entity.json`). Факты —
поле `facts` в brand.json (name, founded, address, phone, email, prices),
адреса профилей — поле `profiles` ({"crunchbase": "https://…", "wikidata": "Q…"}).
Угадывать адреса профилей пакет не берётся.

Сеть — только с `--fetch` и только по адресам из brand.json; Wikidata
читается через Special:EntityData по QID. Страница, которую прочитать не
удалось, никогда не считается расхождением: у неё статус «не прочитано».
Расхождение — только когда на странице найдено другое значение того же факта,
а не когда факта на странице нет.
"""

from __future__ import annotations

import json
import os
import re
from urllib.parse import quote

from .core import SourceError, read_text
from .i18n import N_, tr
from . import refdata
from . import prompts as P

GROUPS = (
    ("knowledge", N_("Справочники о компаниях")),
    ("reviews", N_("Отзывы и рейтинги")),
    ("apps", N_("Магазины приложений")),
    ("maps", N_("Карты и справочники организаций")),
    ("other", N_("Другие профили из brand.json")),
)
NOTES = {
    "login-wall": N_("страница часто закрыта входом — тогда статус «не прочитано»"),
    "wikidata-api": N_("с --fetch читается через API Wikidata по QID"),
}
FACTS = {
    "name": N_("название"),
    "founded": N_("год основания"),
    "address": N_("адрес"),
    "phone": N_("телефон"),
    "email": N_("почта"),
    "prices": N_("цены"),
    "website": N_("сайт"),
}
STATUS = {"ok": N_("совпадает"), "mismatch": N_("расходится"), "?": N_("не прочитано"),
          "": N_("не проверялось"), "absent": N_("адрес не указан")}


def load() -> dict:
    return refdata.load("entity.json", require={"profiles": list})


# ── brand.json ───────────────────────────────────────────────────────────────

def _list(value) -> list:
    if value is None or value == "":
        return []
    if isinstance(value, (str, int)):
        return [str(value).strip()]
    if isinstance(value, list) and all(isinstance(v, (str, int)) for v in value):
        return [str(v).strip() for v in value if str(v).strip()]
    raise ValueError


def brand_entity(value: str, data: dict) -> dict:
    """
    {"facts": {...}, "profiles": {id: [адреса]}} из brand.json.

    Ключ профиля — id из справочника (`crunchbase`, `google-business`) или имя
    площадки («Google Business Profile»); незнакомый ключ — свой профиль
    владельца, он тоже проверяется.
    """
    empty = {"facts": {}, "profiles": {}}
    if not value or not (value.lower().endswith(".json") and os.path.isfile(value)):
        return empty
    text, _ = read_text(value)
    try:
        raw = json.loads(text)
    except ValueError:
        return empty
    if not isinstance(raw, dict):
        return empty
    facts = raw.get("facts") or {}
    if not isinstance(facts, dict):
        raise SourceError(tr("{a0}: facts — объект с полями name, founded, address, phone, "
                             "email, prices", a0=value))
    clean = {}
    for key, item in facts.items():
        key = str(key).strip().lower()
        if key not in FACTS:
            continue
        try:
            clean[key] = _list(item)
        except ValueError:
            raise SourceError(tr("{a0}: facts.{a1} — строка, число или список строк",
                                 a0=value, a1=key))
    if raw.get("domain") and "website" not in clean:
        clean["website"] = [P.host(str(raw["domain"]))]
    names = {}
    for entry in data["profiles"]:
        names[entry["id"]] = entry["id"]
        names[entry["name"].lower()] = entry["id"]
    profiles = raw.get("profiles") or {}
    if not isinstance(profiles, dict):
        raise SourceError(tr("{a0}: profiles — объект, где у площадки адрес или список адресов",
                             a0=value))
    out = {}
    for key, urls in profiles.items():
        try:
            urls = _list(urls)
        except ValueError:
            raise SourceError(tr("{a0}: profiles — объект, где у площадки адрес или список адресов",
                                 a0=value))
        ident = names.get(str(key).strip().lower(), str(key).strip())
        out.setdefault(ident, []).extend(u for u in urls if u)
    return {"facts": clean, "profiles": out}


# ── извлечение фактов со страницы ────────────────────────────────────────────

_YEAR_NEAR = re.compile(r"(?:\bfounded\b|\bestablished\b|\bfounding date\b|\byear founded\b|"
                        r"основан\w*|год основания|дата основания)[^0-9\n]{0,30}"
                        r"((?:19|20)\d{2})\b", re.I)
_PHONE = re.compile(r"\+\d[\d\s().\-]{7,}\d")
_TEL = re.compile(r"""href=["']tel:([^"']+)["']""", re.I)
_POSTAL = re.compile(r"\b\d{5,6}\b")
_LD = re.compile(r"<script[^>]+application/ld\+json[^>]*>(.*?)</script>", re.I | re.S)


def _digits(value: str) -> str:
    return re.sub(r"\D", "", value or "")


def _same_phone(a: str, b: str) -> bool:
    a, b = _digits(a), _digits(b)
    return len(a) >= 7 and len(b) >= 7 and a[-9:] == b[-9:]


def _walk(node):
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from _walk(value)


def _jsonld(html: str) -> dict:
    """Факты организации из JSON-LD страницы: телефон, год, индекс, название."""
    out = {"phone": [], "founded": [], "postal": [], "name": []}
    for block in _LD.findall(html or ""):
        try:
            data = json.loads(block.strip())
        except ValueError:
            continue
        for node in _walk(data):
            if isinstance(node.get("telephone"), str):
                out["phone"].append(node["telephone"])
            if isinstance(node.get("foundingDate"), (str, int)):
                found = re.match(r"\s*((?:19|20)\d{2})", str(node["foundingDate"]))
                if found:
                    out["founded"].append(found.group(1))
            if isinstance(node.get("postalCode"), (str, int)):
                out["postal"].append(str(node["postalCode"]).strip())
    return out


def page_facts(html: str, text: str) -> dict:
    """Что страница говорит о годе основания, телефоне, индексе и ценах."""
    from .aeo_facts import _facts
    ld = _jsonld(html)
    years = list(dict.fromkeys(ld["founded"] + _YEAR_NEAR.findall(text)))
    phones = list(dict.fromkeys(ld["phone"] + [t.strip() for t in _TEL.findall(html or "")]
                                + _PHONE.findall(text)))
    phones = [p for p in phones if 7 <= len(_digits(p)) <= 15]
    prices = {k: v for k, v in _facts(text).items() if k != "%"}
    return {"founded": years, "phone": phones, "postal": ld["postal"], "prices": prices}


def compare(found: dict, facts: dict) -> list:
    """
    [(факт, статус, на странице, в brand.json)] — статус ok или mismatch.

    Факта нет на странице — строки нет: молчание профиля не расхождение.
    """
    from .aeo_facts import _facts
    out = []
    if facts.get("founded") and found["founded"]:
        mine = [y[:4] for y in facts["founded"]]
        ok = any(y in mine for y in found["founded"])
        out.append(("founded", "ok" if ok else "mismatch", ", ".join(found["founded"]),
                    ", ".join(mine)))
    if facts.get("phone") and found["phone"]:
        ok = any(_same_phone(a, b) for a in found["phone"] for b in facts["phone"])
        out.append(("phone", "ok" if ok else "mismatch", ", ".join(found["phone"][:3]),
                    ", ".join(facts["phone"])))
    if facts.get("address") and found["postal"]:
        mine = [c for a in facts["address"] for c in _POSTAL.findall(a)]
        if mine:
            ok = any(c in mine for c in found["postal"])
            out.append(("address", "ok" if ok else "mismatch", ", ".join(found["postal"]),
                        "; ".join(facts["address"])))
    if facts.get("prices") and found["prices"]:
        mine = {}
        for price in facts["prices"]:
            for kind, numbers in _facts(price).items():
                mine.setdefault(kind, {}).update(numbers)
        for kind, numbers in sorted(found["prices"].items()):
            if kind not in mine:
                continue
            ok = bool(set(numbers) & set(mine[kind]))
            out.append(("prices", "ok" if ok else "mismatch",
                        ", ".join(list(numbers.values())[:5]),
                        ", ".join(mine[kind].values())))
    return out


# ── Wikidata ─────────────────────────────────────────────────────────────────

def qid(value: str) -> str:
    found = re.search(r"\b(Q\d+)\b", value or "")
    return found.group(1) if found else ""


def _claims(entity: dict, prop: str) -> list:
    out = []
    for claim in (entity.get("claims") or {}).get(prop) or ():
        snak = (claim or {}).get("mainsnak") or {}
        if snak.get("snaktype") != "value":
            continue
        value = (snak.get("datavalue") or {}).get("value")
        if isinstance(value, dict):
            value = value.get("time") or value.get("text") or ""
        if isinstance(value, str) and value:
            out.append(value)
    return out


def wikidata_facts(data: dict, ident: str, props: dict) -> dict:
    """Факты сущности из ответа Special:EntityData (первая сущность при редиректе)."""
    entities = (data or {}).get("entities") or {}
    entity = entities.get(ident) or next(iter(entities.values()), {})
    names = [v.get("value", "") for v in (entity.get("labels") or {}).values()
             if isinstance(v, dict)]
    for group in (entity.get("aliases") or {}).values():
        names += [v.get("value", "") for v in group or () if isinstance(v, dict)]
    names += _claims(entity, props["name"])
    years = []
    for value in _claims(entity, props["founded"]):
        found = re.match(r"[+-]?0*(\d{4})", value)
        if found:
            years.append(found.group(1))
    return {"name": [n for n in names if n],
            "founded": years,
            "website": [P.host(u) for u in _claims(entity, props["website"])],
            "phone": _claims(entity, props["phone"]),
            "email": [re.sub(r"^mailto:", "", e, flags=re.I).lower()
                      for e in _claims(entity, props["email"])],
            "address": _claims(entity, props["address"])}


def compare_wikidata(found: dict, facts: dict, brand: dict) -> list:
    out = []
    mine = [brand["brand"]] + list(brand.get("aliases") or ()) + list(facts.get("name") or ())
    if found["name"]:
        lower = {n.strip().lower() for n in mine}
        ok = any(n.strip().lower() in lower for n in found["name"])
        out.append(("name", "ok" if ok else "mismatch", ", ".join(found["name"][:3]),
                    ", ".join(mine)))
    if facts.get("founded") and found["founded"]:
        years = [y[:4] for y in facts["founded"]]
        out.append(("founded", "ok" if set(years) & set(found["founded"]) else "mismatch",
                    ", ".join(found["founded"]), ", ".join(years)))
    if facts.get("website") and found["website"]:
        ok = any(P.owned(h, d) for h in found["website"] for d in facts["website"] if h and d)
        out.append(("website", "ok" if ok else "mismatch", ", ".join(found["website"]),
                    ", ".join(facts["website"])))
    if facts.get("phone") and found["phone"]:
        ok = any(_same_phone(a, b) for a in found["phone"] for b in facts["phone"])
        out.append(("phone", "ok" if ok else "mismatch", ", ".join(found["phone"]),
                    ", ".join(facts["phone"])))
    if facts.get("email") and found["email"]:
        ok = bool({e.lower() for e in facts["email"]} & set(found["email"]))
        out.append(("email", "ok" if ok else "mismatch", ", ".join(found["email"]),
                    ", ".join(facts["email"])))
    if facts.get("address") and found["address"]:
        theirs = [c for a in found["address"] for c in _POSTAL.findall(a)]
        mine_codes = [c for a in facts["address"] for c in _POSTAL.findall(a)]
        if theirs and mine_codes:
            out.append(("address", "ok" if set(theirs) & set(mine_codes) else "mismatch",
                        "; ".join(found["address"]), "; ".join(facts["address"])))
    return out


# ── проверка ─────────────────────────────────────────────────────────────────

def check_page(url: str, brand: dict, facts: dict, fetch) -> dict:
    """Одна страница профиля: прочитана ли, назван ли бренд, какие факты расходятся."""
    from . import aeo_facts
    from . import aeo_score
    from .core import visible_text
    got = fetch(url)
    status = got.get("status")
    html = got.get("html") or ""
    if status != 200:
        why = got.get("error") or (f"HTTP {status}" if status else "")
        return {"url": url, "status": "?", "why": why, "facts": []}
    text = re.sub(r"\s+", " ", visible_text(html))
    if len(text.split()) < aeo_facts.MIN_WORDS:
        return {"url": url, "status": "?", "facts": [],
                "why": tr("текст страницы не прочитан: оболочка на JavaScript, заглушка или "
                          "защита от ботов")}
    extra = dict(brand, aliases=list(brand.get("aliases") or ()) + list(facts.get("name") or ()))
    matcher = aeo_score.Matcher(extra)
    named = any(p.search(text) for p in matcher.patterns.get(matcher.me, ()))
    rows = compare(page_facts(html, text), facts)
    if not named:
        title = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
        rows.insert(0, ("name", "mismatch",
                        re.sub(r"\s+", " ", title.group(1)).strip()[:80] if title else "",
                        brand["brand"]))
    bad = any(r[1] == "mismatch" for r in rows)
    return {"url": url, "status": "mismatch" if bad else "ok", "why": "", "facts": rows}


def check_wikidata(value: str, brand: dict, facts: dict, data: dict, fetch) -> dict:
    ident = qid(value)
    if not ident:
        return {"url": value, "status": "?", "facts": [],
                "why": tr("нет QID: в profiles.wikidata нужен Q-номер или адрес элемента")}
    meta = data.get("wikidata") or {}
    url = meta["entity_url"].format(qid=ident)
    got = fetch(url)
    if got.get("status") != 200:
        return {"url": url, "status": "?", "facts": [],
                "why": got.get("error") or f"HTTP {got.get('status')}"}
    try:
        payload = json.loads(got.get("html") or "")
    except ValueError:
        return {"url": url, "status": "?", "facts": [], "why": tr("ответ Wikidata — не JSON")}
    rows = compare_wikidata(wikidata_facts(payload, ident, meta["properties"]), facts, brand)
    bad = any(r[1] == "mismatch" for r in rows)
    return {"url": url, "status": "mismatch" if bad else "ok", "why": "", "facts": rows}


def run(brand: dict, data: dict, mine: dict, fetch=None) -> dict:
    """Строки чек-листа и находки entity-fact-mismatch."""
    rows, issues = [], []
    known = {e["id"] for e in data["profiles"]}
    entries = list(data["profiles"]) + [
        {"id": ident, "name": ident, "group": "other", "url": ""}
        for ident in sorted(mine["profiles"]) if ident not in known]
    for entry in entries:
        urls = mine["profiles"].get(entry["id"]) or []
        row = {"id": entry["id"], "name": entry["name"], "group": entry.get("group", "other"),
               "url": entry.get("url", ""), "note": entry.get("note", ""),
               "listings": entry.get("listings", ""), "markets": entry.get("markets") or [],
               "profile_urls": urls, "status": "" if urls else "absent", "pages": []}
        if fetch is not None and urls:
            for url in urls:
                if entry["id"] == "wikidata":
                    page = check_wikidata(url, brand, mine["facts"], data, fetch)
                else:
                    page = check_page(url, brand, mine["facts"], fetch)
                row["pages"].append(page)
                for fact, state, theirs, ours in page["facts"]:
                    if state != "mismatch":
                        continue
                    if fact == "name" and entry["id"] != "wikidata":
                        issues.append(("warning", page["url"], "entity-fact-mismatch",
                                       tr("{a0}: на странице профиля нет названия «{a1}» — "
                                          "профиль чужой, переименован или устарел",
                                          a0=entry["name"], a1=ours)))
                    else:
                        issues.append(("warning", page["url"], "entity-fact-mismatch",
                                       tr("{a0}, {a1}: в профиле «{a2}», а в brand.json «{a3}»",
                                          a0=entry["name"], a1=tr(FACTS[fact]), a2=theirs,
                                          a3=ours)))
            states = {p["status"] for p in row["pages"]}
            row["status"] = ("mismatch" if "mismatch" in states
                             else "?" if "?" in states else "ok")
        rows.append(row)
    return {"rows": rows, "issues": issues}


# ── Common Crawl ─────────────────────────────────────────────────────────────

def _cdx_lines(body: str) -> list:
    out = []
    for line in (body or "").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict) and item.get("url"):
            out.append(item)
    return out


def common_crawl(domain: str, fetch, data: dict = None) -> dict:
    """
    Есть ли домен в последнем индексе Common Crawl.

    collinfo.json перечисляет обходы; берётся самый свежий по id (CC-MAIN-ГГГГ-НН),
    его `cdx-api` спрашивается с url=домен/*&output=json&limit=N. Ответ — по JSON
    на строку. 404 — снимков нет. Если нет и для голого домена, спрашивается
    ещё www.домен. Ошибка сети или 5xx — «не проверено», а не «нет в индексе».
    """
    meta = (data or load()).get("common_crawl") or {}
    out = {"domain": domain, "index": "", "queries": [], "status": "?", "captures": [],
           "why": ""}
    got = fetch(meta["collinfo"])
    try:
        crawls = json.loads(got.get("html") or "") if got.get("status") == 200 else None
    except ValueError:
        crawls = None
    crawls = [c for c in crawls or () if isinstance(c, dict) and c.get("cdx-api") and c.get("id")]
    if not crawls:
        out["why"] = got.get("error") or (f"HTTP {got.get('status')}" if got.get("status")
                                          else tr("collinfo.json не прочитан"))
        return out
    latest = max(crawls, key=lambda c: str(c["id"]))
    out["index"] = latest["id"]
    hosts = [domain] + ([] if domain.startswith("www.") else ["www." + domain])
    for host in hosts:
        query = (f"{latest['cdx-api']}?url={quote(host, safe='')}/*&output=json"
                 f"&limit={int(meta.get('limit') or 5)}")
        out["queries"].append(query)
        got = fetch(query)
        status = got.get("status")
        if status == 404:
            out["status"] = "absent"
            continue
        if status != 200:
            out["status"] = "?"
            out["why"] = got.get("error") or (f"HTTP {status}" if status else "")
            return out
        captures = _cdx_lines(got.get("html") or "")
        if not captures:
            out["status"] = "absent"
            continue
        out["captures"] = [{k: c.get(k) for k in ("url", "timestamp", "status", "mime")}
                           for c in captures]
        ok = any(str(c.get("status")) == "200" for c in captures)
        out["status"] = "found" if ok else "no-200"
        return out
    return out


def common_crawl_issues(found: dict) -> list:
    if found["status"] == "absent":
        return [("warning", found["domain"], "not-in-common-crawl",
                 tr("Домена {a0} нет в последнем индексе Common Crawl ({a1}): на этих обходах "
                    "учат модели и строят часть поисковых индексов", a0=found["domain"],
                    a1=found["index"]))]
    if found["status"] == "no-200":
        codes = sorted({str(c.get("status")) for c in found["captures"]})
        return [("warning", found["domain"], "not-in-common-crawl",
                 tr("Домен {a0} есть в индексе Common Crawl ({a1}), но ни одного ответа 200: "
                    "CCBot получил {a2}", a0=found["domain"], a1=found["index"],
                    a2=", ".join(codes)))]
    return []
