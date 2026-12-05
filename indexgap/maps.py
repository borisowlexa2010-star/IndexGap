# -*- coding: utf-8 -*-
"""
Карты: `indexgap maps`, группа «Maps» в `indexgap analytics`, переходы с карт
в `doctor --logs`.

Человек ищет «кофейня рядом» не в поиске, а в карте: Google Maps, Яндекс
Картах, 2ГИС, Naver. Карточка организации там — отдельная от сайта витрина со
своими показами, звонками и маршрутами, и сайт получает из неё лишь часть
кликов. Пакет этого не видел.

Что умеет модуль:

* по рынкам проекта сказать, какие карты там ключевые и какие ещё стоит
  завести (справочник `data/maps.json`, у каждого факта — страница и пометка,
  прочитана ли она у вендора или видна только в выдаче поиска);
* по brand.json проверить, заведены ли карточки, — профили берутся из
  `indexgap/entity.py` и `data/entity.json` (группа maps), не дублируются;
* с `--fetch` сверить на карточках название, индекс и телефон с brand.json —
  тем же сравнением, что у `indexgap entity`;
* собрать регулярные выражения для своей группы каналов «Maps» в GA4 и для
  сегмента Метрики и узнать переход с карты в access-логе;
* прочитать выгрузку Business Profile Performance API (формат подтверждён на
  developers.google.com) и свести показы, звонки, маршруты и клики на сайт.

Реферер карты — нижняя граница: вендоры не документируют, что их приложения
его передают, а браузер по умолчанию отдаёт чужому сайту только origin, и
переход с google.com/maps выглядит как переход с google.com.
"""

from __future__ import annotations

import json
import re
from urllib.parse import parse_qsl, urlsplit

from . import refdata
from .core import SourceError, bare_host, read_text
from .i18n import N_, tr

DATA_FILE = "maps.json"

KIND = {"key": N_("ключевая"), "also": N_("ещё")}
STATE = {"listed": N_("карточка есть"), "missing": N_("карточки нет"),
         "unknown": N_("brand.json не задан")}

# Метрики Business Profile Performance API → столбцы таблицы `maps --gbp-performance`.
PERF_COLUMNS = (
    ("views_maps", N_("показы в Картах"), ("BUSINESS_IMPRESSIONS_DESKTOP_MAPS",
                                           "BUSINESS_IMPRESSIONS_MOBILE_MAPS")),
    ("views_search", N_("показы в Поиске"), ("BUSINESS_IMPRESSIONS_DESKTOP_SEARCH",
                                             "BUSINESS_IMPRESSIONS_MOBILE_SEARCH")),
    ("calls", N_("звонки"), ("CALL_CLICKS",)),
    ("directions", N_("маршруты"), ("BUSINESS_DIRECTION_REQUESTS",)),
    ("website", N_("клики на сайт"), ("WEBSITE_CLICKS",)),
)


def data() -> dict:
    found = refdata.load(DATA_FILE)
    if not isinstance(found.get("services"), list):
        raise SourceError(tr("Справочник {a0} не читается: {a1}. Переустанови пакет.",
                             a0=DATA_FILE, a1="no services"))
    return found


def services() -> list:
    return list(data()["services"])


def title(service: dict) -> str:
    return refdata.text(service.get("title")) or service["name"]


def _in(codes: list, code: str) -> bool:
    return "*" in codes or code in codes


def for_market(code: str) -> dict:
    """Ключевые карты рынка и те, что стоит завести, — по `key`, `also`, `except`."""
    key, also = [], []
    for service in services():
        if code in (service.get("except") or ()):
            continue
        if _in(service.get("key") or [], code):
            key.append(service)
        elif _in(service.get("also") or [], code):
            also.append(service)
    return {"code": code, "key": key, "also": also}


# ── brand.json ───────────────────────────────────────────────────────────────

def _aliases() -> dict:
    """Ключ из brand.json → id карты: id карты, её название, id профиля в entity.json."""
    out = {}
    for service in services():
        for name in (service["id"], service["name"], title(service), service.get("profile")):
            if name:
                out[str(name).strip().lower()] = service["id"]
    return out


def brand_maps(path: str, entity_data: dict) -> dict:
    """
    Карточки и ссылки на сайт из brand.json.

    Карточки — поле `profiles` (как у `indexgap entity`): ключ — id профиля
    (`google-business`), id карты (`google-maps`) или название. Ссылки на сайт,
    которые стоят в карточках, — поле `website_links` с теми же ключами.
    """
    from . import entity
    mine = entity.brand_entity(path, entity_data)
    aliases = _aliases()
    listed = {}
    for key, urls in mine["profiles"].items():
        ident = aliases.get(str(key).strip().lower())
        if ident:
            listed.setdefault(ident, []).extend(urls)
    links = {}
    raw = {}
    if path and path.lower().endswith(".json"):
        try:
            raw = json.loads(read_text(path)[0])
        except (SourceError, ValueError):
            raw = {}
    value = raw.get("website_links") if isinstance(raw, dict) else None
    if value is not None and not isinstance(value, dict):
        raise SourceError(tr("{a0}: website_links — объект, где у карты адрес сайта из "
                             "её карточки", a0=path))
    for key, url in (value or {}).items():
        ident = aliases.get(str(key).strip().lower(), str(key).strip())
        for item in url if isinstance(url, list) else [url]:
            if isinstance(item, str) and item.strip():
                links.setdefault(ident, []).append(item.strip())
    return {"facts": mine["facts"], "profiles": listed, "links": links}


def tagged(url: str) -> bool:
    """Есть ли в адресе метки UTM (utm_source хотя бы одна)."""
    try:
        query = urlsplit(url).query
    except ValueError:
        return False
    return any(k.lower().startswith("utm_") for k, _ in parse_qsl(query))


def suggest_tag(url: str, service_id: str) -> str:
    utm = data().get("utm") or {}
    tag = (f"utm_source={service_id}&utm_medium={utm.get('medium', 'maps')}"
           f"&utm_campaign={utm.get('campaign', 'listing')}")
    return url + ("&" if "?" in url else "?") + tag


def check(codes: list, mine: dict, where: str) -> dict:
    """
    Строки по рынкам и находки: `maps-listing-missing` (ключевой карты рынка
    нет в brand.json) и `maps-link-untagged` (ссылка на сайт из карточки без UTM).

    Без brand.json находок о картах нет: отсутствие файла — не отсутствие карточки.
    """
    known = {s["id"]: s for s in services()}
    rows, issues = [], []
    missing = {}
    for code in codes:
        found = for_market(code)
        row = {"code": code, "key": [], "also": []}
        for kind in ("key", "also"):
            for service in found[kind]:
                state = "unknown" if mine is None else (
                    "listed" if (mine["profiles"].get(service["id"])) else "missing")
                row[kind].append({"id": service["id"], "name": title(service),
                                  "product": refdata.text(service.get("product")),
                                  "manage_url": service.get("manage_url", ""),
                                  "why": refdata.text(service.get("why")),
                                  "reuse": [refdata.text(r) for r in service.get("reuse") or ()],
                                  "state": state,
                                  "profile_urls": (mine or {}).get("profiles", {}).get(
                                      service["id"], [])})
                if kind == "key" and state == "missing":
                    missing.setdefault(service["id"], []).append(code)
        rows.append(row)
    for ident, markets in missing.items():
        service = known[ident]
        issues.append(("warning", where, "maps-listing-missing",
                       tr("{a0}: на рынках {a1} это ключевая карта, а карточки {a2} в "
                          "brand.json нет (profiles)", a0=title(service), a1=", ".join(markets),
                          a2=refdata.text(service.get("product")))))
    for ident, urls in sorted(((mine or {}).get("links") or {}).items()):
        for url in urls:
            if tagged(url):
                continue
            name = title(known[ident]) if ident in known else ident
            issues.append(("info", url, "maps-link-untagged",
                           tr("{a0}: ссылка на сайт в карточке без UTM — переход с карты "
                              "в аналитике сольётся с поиском или прямыми заходами. "
                              "Например: {a1}", a0=name, a1=suggest_tag(url, ident))))
    return {"rows": rows, "issues": issues}


def nap_facts(facts: dict) -> dict:
    """Из фактов brand.json — только NAP: название, адрес (индекс), телефон."""
    return {k: v for k, v in (facts or {}).items() if k in ("name", "address", "phone")}


def fetch_profiles(brand: dict, entity_data: dict, mine: dict, fetch) -> dict:
    """
    Сверка карточек на картах с brand.json — проверкой `indexgap entity`
    (название на странице, телефон, индекс из адреса), только по группе maps.
    """
    from . import entity
    entries = []
    by_profile = {}
    for service in services():
        if service.get("profile"):
            by_profile[service["profile"]] = service["id"]
    for entry in entity_data["profiles"]:
        if entry.get("group") == "maps":
            entries.append(entry)
    profiles = {}
    for entry in entries:
        ident = by_profile.get(entry["id"])
        if ident and mine["profiles"].get(ident):
            profiles[entry["id"]] = mine["profiles"][ident]
    result = entity.run(brand, dict(entity_data, profiles=entries),
                        {"facts": nap_facts(mine["facts"]), "profiles": profiles}, fetch=fetch)
    result["rows"] = [r for r in result["rows"] if r["profile_urls"]]
    return result


# ── аналитика ────────────────────────────────────────────────────────────────

def hosts() -> list:
    return sorted({h.lower() for s in services() for h in s.get("hosts") or ()})


def paths() -> list:
    return sorted({p.lower() for s in services() for p in s.get("paths") or ()})


def utm_sources() -> list:
    return sorted(s["id"] for s in services())


def ga4_regex() -> str:
    """
    «Источник сеанса» соответствует выражению: домены веб-карт и значения
    utm_source, которые пакет предлагает ставить в ссылку из карточки.
    """
    from .analytics import _escaped
    alt = "|".join(_escaped(h, r"\.") for h in hosts())
    ids = "|".join(i for i in utm_sources() if re.fullmatch(r"[a-z0-9-]+", i))
    return r"^((.*\.)?(" + alt + r")|" + ids + r")$"


def metrika_regex() -> str:
    """Условие сегмента Метрики по реферу: домены веб-карт и пути вроде yandex.ru/maps."""
    from .analytics import _escaped
    parts = ["(" + "|".join(_escaped(h, "[.]") for h in hosts()) + ")(:[0-9]+)?"]
    for path in paths():
        host, _, rest = path.partition("/")
        parts.append(_escaped(host, "[.]") + "/" + re.sub(r"[^a-z0-9/_-]", "", rest))
    return r"^https?://([^/?#]*[.])?(" + "|".join(parts) + r")([/?#]|$)"


def metrika_filter() -> str:
    return "ym:s:referer=~'" + metrika_regex() + "'"


def build(parts: tuple = ("ga4", "metrika")) -> dict:
    """Группа «Maps» для `indexgap analytics`: только те части, что попросили."""
    utm = data().get("utm") or {}
    out = {"maps_hosts": hosts(), "maps_paths": paths(), "maps_date": data().get("date", "")}
    if "ga4" in parts:
        out["maps_ga4_regex"] = ga4_regex()
        out["maps_ga4_medium"] = utm.get("medium", "maps")
    if "metrika" in parts:
        out["maps_metrika_regex"] = metrika_regex()
        out["maps_metrika_filter"] = metrika_filter()
    return out


def render(result: dict) -> list:
    lines = [tr("## GA4 и Метрика: группа «Maps» — переходы с карт"), ""]
    if "maps_ga4_regex" in result:
        lines += [tr("GA4: в той же своей группе каналов добавь канал «Maps» с условием "
                     "«Источник сеанса» соответствует регулярному выражению:"), "",
                  "    " + result["maps_ga4_regex"], "",
                  tr("или «Канал сеанса» (medium) точно совпадает с {a0}. Поставь «Maps» выше "
                     "Organic Search и Referral.", a0=result["maps_ga4_medium"]),
                  tr("Без меток клик из карточки Google часто записывается как google / "
                     "organic, а из приложений карт — как прямой заход: размечай ссылку на "
                     "сайт в каждой карточке (indexgap maps --brand brand.json покажет, "
                     "какую)."), ""]
    if "maps_metrika_regex" in result:
        lines += [tr("Яндекс Метрика: сегмент «Переходы с карт», условие по полю «Реферер»:"), "",
                  "    " + result["maps_metrika_regex"], "",
                  tr("То же для API Метрики (параметр filters):"), "",
                  "    " + result["maps_metrika_filter"], "",
                  tr("Пути вроде yandex.ru/maps видны, только если карта передала полный адрес: "
                     "по умолчанию браузер отдаёт чужому сайту лишь домен. Действия в самой "
                     "карточке Яндекса — в отчёте «Целевые события на Яндексе»."), ""]
    lines += [tr("Домены карт: {a0} (indexgap/data/maps.json, {a1})",
                 a0=len(result["maps_hosts"]) + len(result["maps_paths"]),
                 a1=result["maps_date"]), ""]
    return lines


def classify(referer: str, target: str = "") -> str:
    """
    Название карты по реферу или по utm_source адреса; пустая строка — не карта.

    Название — постоянное (`name` из maps.json), а не перевод: оно уходит в JSON doctor.
    """
    found = _by_url(referer or "")
    if found:
        return found
    try:
        query = urlsplit(target or "").query
    except ValueError:
        return ""
    ids = {s["id"]: s["name"] for s in services()}
    for key, value in parse_qsl(query):
        if key.lower() == "utm_source" and value:
            value = value.strip().lower()
            if value in ids:
                return ids[value]
            found = _by_url(value)
            if found:
                return found
    return ""


_bare = bare_host


def _by_url(value: str) -> str:
    value = value.strip()
    if not value or value == "-":
        return ""
    if "://" not in value:
        value = "//" + value
    try:
        parts = urlsplit(value.lower())
        host = _bare(parts.hostname or "")
    except ValueError:
        return ""
    if not host:
        return ""
    path = parts.path or "/"
    for service in services():
        for known in service.get("hosts") or ():
            known = _bare(known)
            if host == known or host.endswith("." + known):
                return service["name"]
        for known in service.get("paths") or ():
            known_host, _, rest = known.lower().partition("/")
            rest = "/" + rest
            if host == _bare(known_host) and (path == rest or path.startswith(rest + "/")):
                return service["name"]
    return ""


# ── maps --gbp-performance: выгрузка Business Profile Performance API ──────────────────

def _series(payload) -> list:
    """[(метрика, TimeSeries)] из ответа fetchMulti… или getDailyMetricsTimeSeries."""
    out = []
    if isinstance(payload, list):
        for item in payload:
            out += _series(item)
        return out
    if not isinstance(payload, dict):
        return out
    for multi in payload.get("multiDailyMetricTimeSeries") or ():
        for pair in (multi or {}).get("dailyMetricTimeSeries") or ():
            if isinstance(pair, dict) and pair.get("dailyMetric"):
                out.append((pair["dailyMetric"], pair.get("timeSeries") or {}))
    if "dailyMetric" in payload and "timeSeries" in payload:
        out.append((payload["dailyMetric"], payload.get("timeSeries") or {}))
    elif "timeSeries" in payload and payload.get("metric"):
        out.append((payload["metric"], payload.get("timeSeries") or {}))
    return out


def _date(value) -> str:
    if not isinstance(value, dict):
        return ""
    try:
        year, month = int(value.get("year") or 0), int(value.get("month") or 0)
        day = int(value.get("day") or 0)
    except (TypeError, ValueError):
        return ""
    if not year or not month:
        return ""
    return f"{year:04d}-{month:02d}" + (f"-{day:02d}" if day else "")


def read_perf(path: str) -> dict:
    """
    Сумма по метрикам из JSON-ответа Business Profile Performance API.

    `value` — строка int64 и опускается, когда ноль (так в справке API);
    отсутствие значения поэтому — ноль, а не пропуск. Ответ
    getDailyMetricsTimeSeries метрику не называет: такой файл принимается,
    если рядом с `timeSeries` записано `"dailyMetric"` (или `"metric"`).
    """
    text, _ = read_text(path)
    try:
        payload = json.loads(text)
    except ValueError as exc:
        raise SourceError(tr("{a0}: не JSON ({a1})", a0=path, a1=exc))
    pairs = _series(payload)
    if not pairs:
        raise SourceError(tr("{a0}: это не ответ Business Profile Performance API — нет "
                             "multiDailyMetricTimeSeries[].dailyMetricTimeSeries[]. Выгрузки "
                             "Яндекс Бизнеса, Apple Business Connect и 2ГИС читает --stats.",
                             a0=path))
    totals, dates = {}, set()
    for metric, series in pairs:
        for point in (series or {}).get("datedValues") or ():
            if not isinstance(point, dict):
                continue
            stamp = _date(point.get("date"))
            if stamp:
                dates.add(stamp)
            raw = point.get("value")
            try:
                value = int(raw) if raw not in (None, "") else 0
            except (TypeError, ValueError):
                raise SourceError(tr("{a0}: значение {a1} у {a2} — не число",
                                     a0=path, a1=repr(raw)[:20], a2=metric))
            totals[metric] = totals.get(metric, 0) + value
        totals.setdefault(metric, totals.get(metric, 0))
    row = {"file": path, "first": min(dates) if dates else "", "last": max(dates) if dates else "",
           "days": len(dates), "metrics": totals}
    for key, _label, names in PERF_COLUMNS:
        present = [n for n in names if n in totals]
        row[key] = sum(totals[n] for n in present) if present else None
    return row
