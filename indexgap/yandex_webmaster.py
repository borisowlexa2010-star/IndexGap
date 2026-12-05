# -*- coding: utf-8 -*-
"""
Переобход в Яндекс Вебмастере: `indexnow push --source manifest --yandex-recrawl --send`.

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

from urllib.parse import quote, urlsplit

from . import keys, refdata
from .core import SourceError, json_request
from .i18n import tr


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
