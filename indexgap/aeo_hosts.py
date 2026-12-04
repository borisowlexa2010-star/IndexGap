# -*- coding: utf-8 -*-
"""
Где ИИ берёт источники в нише: типы доменов в собранных ответах.

Считается только то, что пришло в ответах этого замера: хосты из
`cited_hosts` раскладываются по типам из `indexgap/data/host_types.json`
(видео, форумы и сообщества, соцсети, обзорные площадки и каталоги, СМИ,
справочники, госсайты), а свой сайт и сайты конкурентов берутся из
brand.json. Чужая статистика («YouTube — четверть цитат») в отчёт не
переносится: у другой ниши другие источники, и цифра из исследования
выдавала бы себя за замер.
"""

from __future__ import annotations

import os

from . import refdata
from .i18n import N_, tr
from . import prompts as P

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "host_types.json")

TITLES = {
    "video": N_("видео"),
    "forum": N_("форумы и сообщества"),
    "social": N_("соцсети"),
    "review": N_("обзорные площадки и каталоги"),
    "media": N_("СМИ"),
    "reference": N_("справочники и вики"),
    "gov": N_("госсайты"),
    "competitor": N_("сайты конкурентов"),
    "own": N_("ваш сайт"),
    "other": N_("прочее"),
}

def load(path: str = DATA) -> dict:
    """Справочник типов: свой читается один раз, чужой файл — каждый раз."""
    return refdata.load("host_types.json" if path in (None, DATA) else path)


def _under(hostname: str, domain: str) -> bool:
    return hostname == domain or hostname.endswith("." + domain)


def _gov(hostname: str, rules: dict) -> bool:
    labels = hostname.split(".")
    if any(_under(hostname, d) for d in rules.get("domains") or ()):
        return True
    gov = set(rules.get("labels") or ())
    # `nalog.gov.ru`, `irs.gov`, `gob.mx`, `gouv.fr`: метка на последнем или
    # предпоследнем месте. `gov` внутри имени (`govtech.example`) — не госсайт.
    if labels[-1] in gov or (len(labels) >= 2 and labels[-2] in gov):
        return True
    # `go.jp`, `go.kr` — только перед двухбуквенной страной.
    cc = set(rules.get("cc_labels") or ())
    return len(labels) >= 2 and labels[-2] in cc and len(labels[-1]) == 2


def classify(hostname: str, brand: dict = None, data: dict = None) -> str:
    """Тип одного хоста: own, competitor, video, forum … other."""
    data = data or load()
    hostname = P.host(hostname)
    if not hostname:
        return "other"
    brand = brand or {}
    if brand.get("domain") and _under(hostname, brand["domain"]):
        return "own"
    for meta in (brand.get("competitors") or {}).values():
        if meta.get("domain") and _under(hostname, meta["domain"]):
            return "competitor"
    for kind, domains in (data.get("types") or {}).items():
        if any(_under(hostname, d) for d in domains):
            return kind
    for kind, prefixes in (data.get("host_prefixes") or {}).items():
        if hostname.startswith(tuple(prefixes)):
            return kind
    if _gov(hostname, data.get("gov") or {}):
        return "gov"
    return "other"


def breakdown(host_lists, brand: dict = None, data: dict = None) -> dict:
    """
    Доли типов по ответам. `host_lists` — список ответов, у каждого свой
    список хостов: в одном ответе хост считается один раз.

    {"answers": ответов с источниками, "total": цитирований,
     "types": {тип: {"count", "answers", "hosts": [[хост, n], …]}}}
    """
    data = data or load()
    order = list(data.get("order") or TITLES)
    types = {}
    total = with_sources = 0
    for hosts in host_lists:
        unique = []
        for h in hosts or ():
            h = P.host(h)
            if h and h not in unique:
                unique.append(h)
        if not unique:
            continue
        with_sources += 1
        seen_kinds = set()
        for h in unique:
            kind = classify(h, brand, data)
            slot = types.setdefault(kind, {"count": 0, "answers": 0, "hosts": {}})
            slot["count"] += 1
            slot["hosts"][h] = slot["hosts"].get(h, 0) + 1
            total += 1
            if kind not in seen_kinds:
                seen_kinds.add(kind)
                slot["answers"] += 1
    out = {}
    for kind in sorted(types, key=lambda k: (-types[k]["count"],
                                             order.index(k) if k in order else len(order))):
        slot = types[kind]
        out[kind] = {"count": slot["count"], "answers": slot["answers"],
                     "hosts": sorted(([h, n] for h, n in slot["hosts"].items()),
                                     key=lambda x: (-x[1], x[0]))[:5]}
    return {"answers": with_sources, "total": total, "types": out,
            "source": data.get("source", ""), "date": data.get("date", "")}


def title(kind: str) -> str:
    return tr(TITLES[kind]) if kind in TITLES else kind


def lines(block: dict, label: str = "") -> list:
    """Блок отчёта «Где ИИ берёт источники в вашей нише»."""
    head = tr("Где ИИ берёт источники в вашей нише") + (f" [{label}]" if label else "")
    if not block or not block.get("total"):
        return [head + ": " + tr("в собранных ответах источников нет")]
    out = [head + ": " + tr("{a0} ссылок в {a1} ответах с источниками; считаются только "
                            "собранные ответы", a0=block["total"], a1=block["answers"])]
    for kind, slot in block["types"].items():
        share = slot["count"] / block["total"]
        hosts = ", ".join(h for h, _ in slot["hosts"][:3])
        out.append(tr("  {a0:<30} {a1}/{a2} ({a3:.0%}), в {a4} ответах — {a5}",
                      a0=title(kind), a1=slot["count"], a2=block["total"], a3=share,
                      a4=slot["answers"], a5=hosts))
    return out
