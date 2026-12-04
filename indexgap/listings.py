# -*- coding: utf-8 -*-
"""
Листинги и каталоги: `indexgap listings --brand brand.json`.

Чек-лист площадок, где продукт стоит завести карточку: SaaS-каталоги,
обзорные площадки, каталоги MCP-серверов, платформы для статей. Список, атрибут
ссылки и дата проверки — данные (`data/listings.json`), не код: атрибуты меняются,
и устаревшая строка видна по дате.

С `--fetch` страницы из `listings` в brand.json (адрес своей карточки или
страницы каталога, где вас ждут) скачиваются тем же `fetch_page`, что у
`cite --targets --fetch`, и в них ищутся имя бренда и домен. Страница, которую
прочитать не удалось (403, оболочка на JavaScript, пустой ответ), никогда не
считается страницей, где вас нет: статус у неё «?», а не «нет».

Каталогов больше 10–20 на домен не нужно: массовую регистрацию в
низкокачественных каталогах Google относит к ссылочному спаму. Поэтому это
короткий список, а не «500 площадок для прогона».
"""

from __future__ import annotations

import json
import os
import re

from .core import SourceError, read_text, write_dicts
from .i18n import N_, tr
from . import refdata

GROUPS = (
    ("saas", N_("SaaS-каталоги")),
    ("reviews", N_("Обзорные площадки")),
    ("mcp", N_("Каталоги MCP-серверов")),
    ("platforms", N_("Платформы для статей")),
)
LINK = {
    "dofollow": N_("ссылка dofollow"),
    "nofollow": N_("ссылка nofollow"),
    "ugc": N_("ссылка nofollow/ugc"),
    "unverified": N_("атрибут ссылки не проверен"),
}
NOTES = {
    "mention": N_("ценен упоминанием, а не ссылкой"),
    "perplexity": N_("среди пяти самых цитируемых источников Perplexity"),
    "official-registry": N_("официальный реестр MCP"),
    "remote-oauth": N_("только удалённый сервер по HTTPS с OAuth; локальные пакеты MCPB "
                       "устарели"),
    "article-links": N_("dofollow у ссылок в тексте статей"),
    "smithery-closed": N_("прокси закрыт с 31.10.2026"),
}
STATUS = {"yes": N_("есть"), "no": N_("нет"), "?": N_("не прочитано"), "": N_("не проверялось")}


def load() -> dict:
    return refdata.load("listings.json", require={"listings": list})


def checklist(data: dict, only=()) -> tuple:
    """(что предложить, что не предлагается) — с учётом --only."""
    groups = {g for g, _ in GROUPS}
    unknown = [g for g in only if g not in groups]
    if unknown:
        raise SourceError(tr("--only: нет такой группы {a0}. Есть: {a1}",
                             a0=", ".join(unknown), a1=", ".join(g for g, _ in GROUPS)))
    rows = [e for e in data["listings"] if not only or e.get("group") in only]
    return ([e for e in rows if e.get("suggest", True)],
            [e for e in rows if not e.get("suggest", True)])


def brand_listings(value: str) -> dict:
    """
    `listings` из brand.json: {имя каталога: адрес или список адресов}.

    Это адреса, которые человек знает сам: своя карточка, страница категории,
    подборка. Угадывать их пакет не берётся — страница поиска каталога повторяет
    запрос и «нашла бы» бренд всегда.
    """
    if not value or not (value.lower().endswith(".json") and os.path.isfile(value)):
        return {}
    text, _ = read_text(value)
    try:
        data = json.loads(text)
    except ValueError:
        return {}
    raw = data.get("listings") if isinstance(data, dict) else None
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise SourceError(tr("{a0}: listings — объект, где у имени каталога адрес или список адресов",
                             a0=value))
    out = {}
    for name, urls in raw.items():
        urls = [urls] if isinstance(urls, str) else urls
        if not isinstance(urls, list) or not all(isinstance(u, str) for u in urls):
            raise SourceError(tr("{a0}: listings — объект, где у имени каталога адрес или список адресов",
                                 a0=value))
        out[str(name).strip().lower()] = [u.strip() for u in urls if u.strip()]
    return out


def check_page(url: str, brand: dict, fetch) -> dict:
    """
    Есть ли бренд на странице: `yes`, `no` или `?` (не прочитано).

    «Нет» — только у прочитанной страницы: ответ 200 и текст длиннее заглушки.
    """
    from . import aeo_facts
    from . import aeo_score
    from .core import visible_text
    got = fetch(url)
    status = got.get("status")
    html = got.get("html") or ""
    if status != 200:
        why = got.get("error") or (f"HTTP {status}" if status else "")
        return {"url": url, "status": "?", "why": why}
    body = html.lstrip()
    readable = False
    if body[:1] in ("{", "["):
        try:
            json.loads(body)
            text, readable = body, True
        except ValueError:
            text = body
    else:
        text = re.sub(r"\s+", " ", visible_text(html))
        readable = len(text.split()) >= aeo_facts.MIN_WORDS
    matcher = aeo_score.Matcher(brand)
    named = any(p.search(text) for p in matcher.patterns.get(matcher.me, ()))
    domain = brand.get("domain") or ""
    linked = bool(domain) and re.search(
        r"(?<![a-z0-9.-])(?:www\.)?" + re.escape(domain) + r"(?![a-z0-9-])", html, re.I)
    if named or linked:
        return {"url": url, "status": "yes",
                "why": "name" if named else "domain"}
    if readable:
        return {"url": url, "status": "no", "why": ""}
    return {"url": url, "status": "?", "why": tr("текст страницы не прочитан: оболочка на "
                                                  "JavaScript, заглушка или защита от ботов")}


def run(brand: dict, data: dict, rows: list, urls: dict, fetch=None) -> list:
    """Строки чек-листа; с fetch — со статусом по каждому известному адресу."""
    out = []
    for entry in rows:
        row = {"name": entry["name"], "group": entry.get("group", ""),
               "url": entry.get("url", ""), "link": entry.get("link", "unverified"),
               "checked": entry.get("checked", ""), "note": entry.get("note", ""),
               "status": "", "pages": []}
        known = urls.get(entry["name"].lower()) or []
        row["listing_urls"] = known
        if fetch is not None and known:
            row["pages"] = [check_page(u, brand, fetch) for u in known]
            states = {p["status"] for p in row["pages"]}
            row["status"] = "yes" if "yes" in states else ("?" if "?" in states else "no")
        out.append(row)
    return out


def write_csv(rows: list, path: str) -> None:
    fields = ["name", "group", "url", "link", "checked", "note", "status", "listing_urls"]
    write_dicts(path, fields, (
        {**row, "note": tr(NOTES[row["note"]]) if row.get("note") in NOTES else "",
         "listing_urls": " ".join(row.get("listing_urls") or ())} for row in rows))
