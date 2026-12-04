# -*- coding: utf-8 -*-
"""
Bing Webmaster API: `indexgap bing pull` и `indexgap bing submit`.

Bing — это не только поиск Bing: его индекс читают Copilot, DuckDuckGo,
Yahoo, Ecosia и отчасти ChatGPT. Консоль Bing поэтому стоит выгружать так
же регулярно, как Search Console.

  * `pull` — запросы, страницы и ошибки обхода в CSV. Это явная команда
    чтения: она и есть разрешение сходить в сеть. Запросы бесплатны.
  * `submit` — URL Submission API как запасной путь к IndexNow. Без
    `--send` сеть не трогается вовсе; с `--send` сначала читается остаток
    суточной квоты (`GetUrlSubmissionQuota`), и больше остатка не уходит.

Ключ — `BING_WEBMASTER_API_KEY`, только из окружения, передаётся параметром
`apikey` в адресе, как требует документация. В вывод и в тексты ошибок он не
попадает: всё, что печатается после запроса, проходит через маску.

Эндпоинты, поля и источник — в `indexgap/data/bing.json`. Что по
документации подтвердить не удалось (имена полей ошибок обхода, форма тела
ошибки), в код не зашито: ошибки обхода пишутся теми столбцами, что пришли.
Отчёт Copilot / AI Performance не поддерживается: ни метода API, ни образца
выгрузки нет.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from urllib.parse import urlencode, urlsplit

from . import refdata
from .core import SourceError, json_request, write_dicts
from .i18n import tr

TIMEOUT = 30


def _config() -> dict:
    return refdata.load("bing.json")


def key_env() -> str:
    return _config()["key_env"]


def key() -> str:
    return (os.environ.get(key_env()) or "").strip()


def batch_limit() -> int:
    return max(1, int(_config().get("batch_limit") or 500))


def _path(method: str) -> str:
    meta = (_config().get("methods") or {}).get(method) or {}
    return meta.get("path") or method


def method_url(method: str, key_value: str, **params) -> str:
    """Адрес метода JSON-эндпоинта: параметры и `apikey` — в строке запроса."""
    query = dict(params)
    query["apikey"] = key_value
    return f"{_config()['api'].rstrip('/')}/{_path(method)}?{urlencode(query)}"


def mask(text, key_value: str) -> str:
    """Ключ — и как есть, и в виде из адреса — заменяется на *** (`keys.mask`)."""
    from .keys import mask as mask_secrets
    return mask_secrets(text, [key_value] if key_value else [])


def _http(method: str, url: str, body=None, timeout: int = TIMEOUT) -> tuple:
    """(код, JSON ответа) без следования редиректам — как у отправки IndexNow."""
    from .publish import _open
    return json_request(method, url, _open, headers={"Accept": "application/json"},
                        body=body, timeout=timeout)


def unwrap(payload):
    """Ответ WCF лежит в поле `d`; без обёртки — как есть."""
    wrapper = _config().get("response_wrapper") or "d"
    if isinstance(payload, dict) and wrapper in payload:
        return payload[wrapper]
    return payload


_WCF_DATE = re.compile(r"^/Date\((-?\d+)(?:[+-]\d{4})?\)/$")


def day(value) -> str:
    """`/Date(1700000000000)/` → `2023-11-14`; другая форма остаётся как пришла."""
    text = "" if value is None else str(value).strip()
    found = _WCF_DATE.match(text)
    if not found:
        return text
    try:
        moment = datetime.fromtimestamp(int(found.group(1)) / 1000, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return text
    return moment.date().isoformat()


def _explain(status: int) -> str:
    if status in (401, 403):
        return tr("ключ не принят ({a0}) — проверь {a1}: ключ выдаётся в Bing Webmaster "
                  "Tools, Settings → API access, один на пользователя", a0=status, a1=key_env())
    if status == 404:
        return tr("метод не найден (404) — сверь адрес с indexgap/data/bing.json")
    if status == 429:
        return tr("слишком много запросов (429) — повтори позже")
    if status == 400:
        return tr("запрос не принят (400): адрес не с этого сайта, сайт не подтверждён или "
                  "квота исчерпана")
    if not status:
        return tr("нет ответа")
    return tr("неожиданный ответ (HTTP {a0})", a0=status)


def _same_site(registered: str, site: str) -> bool:
    a, b = urlsplit(registered or ""), urlsplit(site or "")
    return ((a.scheme or "https").lower(), (a.hostname or "").lower(),
            (a.path or "/").rstrip("/")) == \
        ((b.scheme or "https").lower(), (b.hostname or "").lower(), (b.path or "/").rstrip("/"))


def _need_key(key_value) -> str:
    value = key_value if key_value is not None else key()
    if not value:
        raise SourceError(tr("Нужен ключ Bing Webmaster API в переменной окружения {a0}.\n"
                             "    Ключ выдаётся в Bing Webmaster Tools: Settings → API access. "
                             "Проверить его бесплатно: indexgap integrations --send",
                             a0=key_env()))
    return value


def site_url(site: str, call, key_value: str) -> tuple:
    """
    Адрес сайта так, как он записан в аккаунте (`GetUserSites`), — или ошибка.
    Возвращает (адрес, текст беды).
    """
    status, payload = call("GET", method_url("GetUserSites", key_value))
    if status != 200:
        return "", _explain(status)
    sites = unwrap(payload)
    for entry in sites if isinstance(sites, list) else ():
        url = str((entry or {}).get("Url") or "") if isinstance(entry, dict) else ""
        if url and _same_site(url, site):
            if isinstance(entry, dict) and entry.get("IsVerified") is False:
                return "", tr("сайт {a0} есть в аккаунте, но не подтверждён", a0=url)
            return url, ""
    return "", tr("сайта {a0} нет среди сайтов этого аккаунта Bing Webmaster Tools — "
                  "добавь и подтверди его", a0=site)


# ── pull ─────────────────────────────────────────────────────────────────────

STATS_COLUMNS = (("Date", "date"), ("Impressions", "impressions"), ("Clicks", "clicks"),
                 ("AvgImpressionPosition", "avg_impression_position"),
                 ("AvgClickPosition", "avg_click_position"))

FILES = {"queries": "bing-queries.csv", "pages": "bing-pages.csv",
         "crawl": "bing-crawl-issues.csv"}


def _stats_rows(items, first: str) -> list:
    rows = []
    for item in items if isinstance(items, list) else ():
        if not isinstance(item, dict):
            continue
        row = {first: item.get("Query", "")}
        for field, column in STATS_COLUMNS:
            value = item.get(field, "")
            row[column] = day(value) if field == "Date" else value
        rows.append(row)
    return rows


def _crawl_rows(items) -> tuple:
    """Столбцы — те, что прислал API: имена полей по документации не подтверждены."""
    columns, rows = [], []
    for item in items if isinstance(items, list) else ():
        if not isinstance(item, dict):
            continue
        row = {}
        for name, value in item.items():
            if str(name).startswith("__"):
                continue
            if name not in columns:
                columns.append(name)
            if isinstance(value, (dict, list)):
                value = json.dumps(value, ensure_ascii=False)
            row[name] = day(value) if isinstance(value, str) else value
        rows.append(row)
    return columns, rows


def _write(path: str, columns: list, rows: list) -> None:
    write_dicts(path, columns, rows)


def pull(site: str, out_dir: str, call=None, key_value: str = None) -> dict:
    """
    Запросы, страницы и ошибки обхода сайта в три CSV в `out_dir`.

    `call(method, url, body)` → (код, JSON) подменяется в тестах. Сбой одного
    метода не отменяет остальные: он записывается в `errors`.
    """
    value = _need_key(key_value)
    call = call or _http
    out = {"site": "", "files": {}, "rows": {}, "errors": [], "stopped": ""}
    try:
        registered, problem = site_url(site, call, value)
        if problem:
            out["stopped"] = problem
            return out
        out["site"] = registered
        os.makedirs(out_dir or ".", exist_ok=True)
        plan = (("queries", "GetQueryStats"), ("pages", "GetPageStats"),
                ("crawl", "GetCrawlIssues"))
        for name, method in plan:
            status, payload = call("GET", method_url(method, value, siteUrl=registered))
            if status != 200:
                out["errors"].append(f"{method}: {_explain(status)}")
                continue
            items = unwrap(payload)
            if name == "crawl":
                columns, rows = _crawl_rows(items)
                columns = columns or ["Url"]
            else:
                first = "query" if name == "queries" else "page"
                rows = _stats_rows(items, first)
                columns = [first] + [c for _f, c in STATS_COLUMNS]
            path = os.path.join(out_dir or ".", FILES[name])
            _write(path, columns, rows)
            out["files"][name] = path
            out["rows"][name] = len(rows)
    except Exception as exc:                   # noqa: BLE001
        reason = getattr(exc, "reason", exc)
        out["stopped"] = mask(f"{type(exc).__name__}: {reason}", value)
    out["errors"] = [mask(e, value) for e in out["errors"]]
    out["stopped"] = mask(out["stopped"], value)
    return out


# ── submit ───────────────────────────────────────────────────────────────────

def _int(value) -> int:
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


def submit(urls: list, site: str, dry_run: bool = True, call=None,
           key_value: str = None) -> dict:
    """
    URL Submission API: батчи по 500 в пределах суточной квоты из API.

    Возвращает {"sent", "left", "results", "quota", "stopped", "dry_run"}.
    Пробный прогон в сеть не ходит и ключа не требует.
    """
    urls = list(dict.fromkeys(urls or []))
    if dry_run:
        return {"sent": [], "left": urls, "results": [], "quota": None, "stopped": "",
                "dry_run": True, "batches": -(-len(urls) // batch_limit()) if urls else 0}
    value = _need_key(key_value)
    call = call or _http
    out = {"sent": [], "left": list(urls), "results": [], "quota": None, "stopped": "",
           "dry_run": False}
    try:
        registered, problem = site_url(site, call, value)
        if problem:
            out["stopped"] = problem
            return out
        status, payload = call("GET", method_url("GetUrlSubmissionQuota", value,
                                                 siteUrl=registered))
        if status != 200:
            out["stopped"] = _explain(status)
            return out
        quota = unwrap(payload) if isinstance(unwrap(payload), dict) else {}
        out["quota"] = {"daily": quota.get("DailyQuota"), "monthly": quota.get("MonthlyQuota")}
        room = min(_int(quota.get("DailyQuota")), _int(quota.get("MonthlyQuota"))) \
            if quota.get("MonthlyQuota") is not None else _int(quota.get("DailyQuota"))
        queue = urls[:room]
        left = urls[room:]
        size = batch_limit()
        for i in range(0, len(queue), size):
            batch = queue[i:i + size]
            if out["stopped"]:
                left = left + batch
                continue
            status, _answer = call("POST", method_url("SubmitUrlBatch", value),
                                   {"siteUrl": registered, "urlList": batch})
            if status == 200:
                out["sent"].extend(batch)
                out["results"].append({"batch": len(batch), "status": status})
            else:
                left = left + batch
                out["results"].append({"batch": len(batch), "status": status,
                                       "error": _explain(status)})
                out["stopped"] = _explain(status)
        out["left"] = left
    except Exception as exc:                   # noqa: BLE001
        reason = getattr(exc, "reason", exc)
        out["stopped"] = mask(f"{type(exc).__name__}: {reason}", value)
        done = set(out["sent"])
        out["left"] = [u for u in urls if u not in done]
    out["stopped"] = mask(out["stopped"], value)
    return out
