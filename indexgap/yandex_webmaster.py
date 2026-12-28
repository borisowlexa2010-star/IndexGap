# -*- coding: utf-8 -*-
"""
Яндекс Вебмастер: `indexgap yandex pull` — чтение, `--yandex-recrawl` — переобход.

`pull` забирает из API v4 то, что иначе выгружают руками: страницы в поиске,
исключённые страницы с причиной, запросы и проблемы сайта. Это явная команда
чтения: она и есть разрешение сходить в сеть. Запросы бесплатны.

Переобход: `indexnow push --source manifest --yandex-recrawl --send`.

Яндекс участвует в IndexNow, и обычно этого хватает. Очередь переобхода
Вебмастера — второй, прямой путь для страниц, которые изменились: у неё
суточная квота на сайт, и она своя у каждого сайта. Квота читается из API
(`recrawl/quota`), а не зашита: Яндекс меняет её сам, и зашитая цифра либо
тратила бы запросы впустую, либо оставляла квоту неиспользованной.

Ключ — OAuth-токен из `YANDEX_WEBMASTER_TOKEN`: из окружения или хранилища
ключей (`keys.get`). Без
`--send` пакет в сеть не ходит и печатает, что ушло бы. Отправка бесплатна:
API Вебмастера денег не берёт, расходуется только суточная квота.
"""

from __future__ import annotations

import os
from collections import Counter
from urllib.parse import quote, urlencode, urlsplit

from . import keys, refdata
from .core import SourceError, json_request, write_dicts
from .i18n import get_lang, tr


def _config() -> dict:
    return refdata.load("yandex.json")["webmaster"]


def token_env() -> str:
    return _config()["token_env"]


def token() -> str:
    return keys.get(token_env())


def _http(method: str, url: str, token_value: str, body=None, timeout: int = 30) -> tuple:
    """(код, JSON ответа) без следования редиректам — как у отправки IndexNow."""
    from .publish import _open
    auth = f"{_config().get('auth_header', 'OAuth')} {token_value}"
    status, payload = json_request(method, url, _open, headers={"Authorization": auth},
                                   body=body, timeout=timeout)
    return status, payload if isinstance(payload, dict) else {}


def _explain(status: int, payload: dict) -> str:
    code = str(payload.get("error_code") or "")
    message = str(payload.get("error_message") or "")
    if status in (401, 403):
        why = tr("токен не принят — проверь {a0} и права приложения на Вебмастер",
                 a0=token_env())
    elif status == 404:
        why = tr("сайт не найден или не подтверждён в Вебмастере этого аккаунта")
    elif status == 429:
        why = tr("суточная квота переобхода исчерпана — остальное уйдёт завтра")
    elif status == 400:
        why = tr("адрес не принят: он не с этого сайта или записан неверно")
    else:
        why = tr("неизвестная ошибка")
    detail = ": ".join(x for x in (code, message) if x)
    return f"{why} ({status}{', ' + detail if detail else ''})"


def _host_id(hosts: list, site: str) -> str:
    """host_id Вебмастера для --site: схема и хост должны совпасть."""
    want = urlsplit(site or "")
    for host in hosts or ():
        if not isinstance(host, dict):
            continue
        for key in ("ascii_host_url", "unicode_host_url"):
            got = urlsplit(str(host.get(key) or ""))
            if (got.scheme, got.netloc.lower()) == (want.scheme, want.netloc.lower()):
                return str(host.get("host_id") or "")
    return ""


def submit(urls: list, site: str, dry_run: bool = True, call=None,
           token_value: str = None) -> dict:
    """
    Ставит адреса в очередь переобхода в пределах остатка суточной квоты.

    `call(method, url, body)` → (код, JSON) подменяется в тестах. Возвращает
    {"sent", "left", "results", "quota", "stopped"}: `left` — адреса, которые
    не поместились в квоту или не ушли из-за ошибки.
    """
    urls = list(urls or [])
    if dry_run:
        return {"sent": [], "left": urls, "results": [], "quota": None, "stopped": "",
                "dry_run": True}
    value = token_value if token_value is not None else token()
    if not value:
        raise SourceError(tr("Для переобхода в Яндекс Вебмастере нужен OAuth-токен в "
                             "переменной окружения {a0}.", a0=token_env()))
    if call is None:
        def call(method, url, body=None):
            return _http(method, url, value, body)
    api = _config()["api"].rstrip("/")
    out = {"sent": [], "left": list(urls), "results": [], "quota": None, "stopped": "",
           "dry_run": False}
    try:
        status, user = call("GET", f"{api}/user")
        if status != 200 or not user.get("user_id"):
            out["stopped"] = _explain(status, user)
            return out
        base = f"{api}/user/{user['user_id']}/hosts"
        status, listing = call("GET", base)
        if status != 200:
            out["stopped"] = _explain(status, listing)
            return out
        host = _host_id(listing.get("hosts") or [], site)
        if not host:
            out["stopped"] = tr("сайта {a0} нет среди сайтов этого аккаунта Вебмастера — "
                                "добавь и подтверди его", a0=site)
            return out
        base = f"{base}/{quote(host, safe='')}/recrawl"
        status, quota = call("GET", f"{base}/quota")
        if status != 200:
            out["stopped"] = _explain(status, quota)
            return out
        out["quota"] = {"daily_quota": quota.get("daily_quota"),
                        "quota_remainder": quota.get("quota_remainder")}
        try:
            room = max(0, int(quota.get("quota_remainder") or 0))
        except (TypeError, ValueError):
            room = 0
        left = []
        for url in urls:
            if len(out["sent"]) >= room:
                left.append(url)
                continue
            if out["stopped"]:
                left.append(url)
                continue
            status, answer = call("POST", f"{base}/queue", {"url": url})
            if 200 <= status < 300:
                out["sent"].append(url)
                out["results"].append({"url": url, "status": status,
                                       "task_id": answer.get("task_id", "")})
                continue
            left.append(url)
            out["results"].append({"url": url, "status": status,
                                   "error": _explain(status, answer)})
            if status != 400:
                # Квота, токен, сайт: следующие запросы упрутся в то же самое.
                out["stopped"] = _explain(status, answer)
        out["left"] = left
    except Exception as exc:                   # noqa: BLE001
        # Сеть: таймаут, обрыв, DNS. Отправленное остаётся отправленным.
        reason = getattr(exc, "reason", exc)
        out["stopped"] = f"{type(exc).__name__}: {reason}"
        done = set(out["sent"])
        out["left"] = [u for u in urls if u not in done]
    return out


# ── pull ─────────────────────────────────────────────────────────────────────

FILES = {"pages": "yandex-pages.csv", "queries": "yandex-queries.csv",
         "problems": "yandex-problems.csv"}

PAGE_FIELDS = ("url", "status", "reason", "http_status", "target_url", "last_access",
               "event_date", "title")
QUERY_FIELDS = ("query", "clicks", "impressions", "position", "click_position")
PROBLEM_FIELDS = ("problem", "severity", "last_update", "what")

# Порядок важности из документации `diagnostics`.
SEVERITIES = ("FATAL", "CRITICAL", "POSSIBLE_PROBLEM", "RECOMMENDATION")


class _Refused(Exception):
    """API ответил отказом: текст уже написан для человека."""


def _limit(name: str) -> int:
    return max(1, int(_config()["read_limits"][name]))


def _known(section: str, code: str) -> str:
    """Что значит код причины или проблемы; незнакомый код — пустая строка."""
    words = _config()[section].get(code) or {}
    return words.get(get_lang()) or words.get("ru") or ""


def reason_text(code: str) -> str:
    return _known("excluded_reasons", code)


def _get(call, url: str) -> dict:
    status, payload = call("GET", url)
    if status == 429:
        raise _Refused(tr("слишком много запросов к Вебмастеру — повтори позже"))
    if status != 200:
        raise _Refused(_explain(status, payload))
    return payload


def _paged(call, url: str, field: str, size: int, cap: int, params=()) -> tuple:
    """
    (строки, сколько их всего по словам API). Страницы читаются подряд до
    пустой, до `count` или до потолка метода.
    """
    rows, total = [], 0
    while len(rows) < cap:
        query = urlencode([*params, ("offset", len(rows)), ("limit", size)])
        answer = _get(call, f"{url}?{query}")
        part = [r for r in answer.get(field) or () if isinstance(r, dict)]
        try:
            total = max(total, int(answer.get("count") or 0))
        except (TypeError, ValueError):
            pass
        rows.extend(part)
        if not part or (total and len(rows) >= total) or (not total and len(part) < size):
            break
    return rows, max(total, len(rows))


def _day(value) -> str:
    return str(value or "")[:10]


def page_rows(in_search: list, events: list) -> list:
    """
    Одна таблица страниц: в поиске и исключённые, у каждой — `status`.

    `status` — слова, которые `doctor --indexed yandex=…` читает как вердикт
    поисковика: «Indexed» и «Excluded: КОД». Список «в поиске» главнее журнала
    событий: страницу могли исключить, а потом вернуть. Из событий по адресу
    берётся последнее.
    """
    rows, seen = [], set()
    for item in in_search:
        url = str(item.get("url") or "")
        if not url or url in seen:
            continue
        seen.add(url)
        rows.append({"url": url, "status": "Indexed", "title": item.get("title") or "",
                     "last_access": _day(item.get("last_access"))})
    latest = {}
    for item in events:
        url = str(item.get("url") or "")
        if not url or url in seen:
            continue
        # Даты ISO сравниваются строками; при равных остаётся первое событие:
        # порядок в журнале документация не обещает.
        if url not in latest or str(item.get("event_date") or "") > \
                str(latest[url].get("event_date") or ""):
            latest[url] = item
    for url, item in latest.items():
        if item.get("event") != "REMOVED_FROM_SEARCH":
            continue
        code = str(item.get("excluded_url_status") or "OTHER")
        rows.append({"url": url, "status": f"Excluded: {code}", "reason": code,
                     "http_status": item.get("bad_http_status") or "",
                     "target_url": item.get("target_url") or "",
                     "last_access": _day(item.get("last_access")),
                     "event_date": _day(item.get("event_date")),
                     "title": item.get("title") or ""})
    return rows


def _query_rows(items: list) -> list:
    rows = []
    for item in items:
        got = item.get("indicators") if isinstance(item.get("indicators"), dict) else {}

        def number(name, got=got):
            value = got.get(name)
            if not isinstance(value, (int, float)):
                return ""
            return int(value) if float(value).is_integer() else round(value, 2)

        rows.append({"query": item.get("query_text") or "", "clicks": number("TOTAL_CLICKS"),
                     "impressions": number("TOTAL_SHOWS"),
                     "position": number("AVG_SHOW_POSITION"),
                     "click_position": number("AVG_CLICK_POSITION")})
    return rows


def _problem_rows(problems) -> list:
    """Только то, что на сайте есть сейчас (`PRESENT`), важное — первым."""
    rows = []
    for code, item in (problems.items() if isinstance(problems, dict) else ()):
        if not isinstance(item, dict) or item.get("state") != "PRESENT":
            continue
        rows.append({"problem": code, "severity": str(item.get("severity") or ""),
                     "last_update": _day(item.get("last_state_update")),
                     "what": _known("site_problems", code)})
    order = {name: i for i, name in enumerate(SEVERITIES)}
    return sorted(rows, key=lambda r: (order.get(r["severity"], len(order)), r["problem"]))


def pull(site: str, out_dir: str = ".", call=None, token_value: str = None) -> dict:
    """
    Страницы, запросы и проблемы сайта из Вебмастера в три CSV в `out_dir`.

    `call(method, url, body)` → (код, JSON) подменяется в тестах. Сбой одного
    раздела не отменяет остальные, а его файл не пишется: неполный список
    страниц в `doctor` объявил бы остальные выпавшими из индекса.
    """
    value = token_value if token_value is not None else token()
    if not value:
        raise SourceError(tr("Для чтения Яндекс Вебмастера нужен OAuth-токен в переменной "
                             "окружения {a0}.", a0=token_env()))
    if call is None:
        def call(method, url, body=None):
            return _http(method, url, value, body)
    out = {"files": {}, "rows": {}, "errors": [], "notes": [], "stopped": "",
           "in_search": 0, "excluded": {}, "problems": []}
    api = _config()["api"].rstrip("/")
    try:
        user = _get(call, f"{api}/user")
        if not user.get("user_id"):
            raise _Refused(_explain(200, user))
        base = f"{api}/user/{user['user_id']}/hosts"
        host = _host_id(_get(call, base).get("hosts") or [], site)
        if not host:
            raise _Refused(tr("сайта {a0} нет среди сайтов этого аккаунта Вебмастера — "
                              "добавь и подтверди его", a0=site))
    except _Refused as exc:
        out["stopped"] = str(exc)
        return out
    except Exception as exc:                   # noqa: BLE001
        out["stopped"] = f"{type(exc).__name__}: {getattr(exc, 'reason', exc)}"
        return out
    base = f"{base}/{quote(host, safe='')}"

    def pages():
        size, cap = _limit("page_size"), _limit("pages_max")
        found, total = _paged(call, f"{base}/search-urls/in-search/samples", "samples", size, cap)
        events, _all = _paged(call, f"{base}/search-urls/events/samples", "samples", size, cap)
        rows = page_rows(found, events)
        out["in_search"] = sum(1 for r in rows if r["status"] == "Indexed")
        out["excluded"] = dict(Counter(r["reason"] for r in rows
                                       if r.get("reason")).most_common())
        if total > len(found) or len(found) >= cap:
            out["notes"].append(tr(
                "API отдал {a0} страниц в поиске из {a1}: остальные doctor посчитает «не в "
                "индексе», хотя они могут там быть", a0=len(found), a1=total))
        return PAGE_FIELDS, rows

    def queries():
        params = [("order_by", "TOTAL_SHOWS")]
        params += [("query_indicator", name) for name in
                   ("TOTAL_SHOWS", "TOTAL_CLICKS", "AVG_SHOW_POSITION", "AVG_CLICK_POSITION")]
        rows, _all = _paged(call, f"{base}/search-queries/popular", "queries",
                            _limit("queries_page_size"), _limit("queries_max"), params)
        return QUERY_FIELDS, _query_rows(rows)

    def problems():
        rows = _problem_rows(_get(call, f"{base}/diagnostics").get("problems"))
        out["problems"] = rows
        return PROBLEM_FIELDS, rows

    os.makedirs(out_dir or ".", exist_ok=True)
    for name, read in (("pages", pages), ("queries", queries), ("problems", problems)):
        try:
            fields, rows = read()
        except _Refused as exc:
            out["errors"].append({"part": name, "error": str(exc)})
            continue
        except Exception as exc:               # noqa: BLE001
            out["errors"].append({"part": name, "error":
                                  f"{type(exc).__name__}: {getattr(exc, 'reason', exc)}"})
            continue
        path = os.path.join(out_dir or ".", FILES[name])
        write_dicts(path, fields, rows)
        out["files"][name], out["rows"][name] = path, len(rows)
    return out
