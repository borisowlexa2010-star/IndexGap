# -*- coding: utf-8 -*-
"""
Внешние интеграции пакета: что подключено и работает ли.

Всё, ради чего пакет ходит в чужие API с ключом, собрано здесь в один список.
Провайдеры `cite` берутся из `cite.PROVIDERS` сами — новый провайдер появится
в списке, как только его добавят туда. Остальные сервисы и то, где взять ключ
и как его бесплатно проверить, лежат в `data/integrations.json`: адреса и
эндпоинты меняются чаще кода.

Два режима:

  * без флагов — сеть не трогается вовсе: читается только «задана ли
    переменная» и откуда она взялась (окружение, файл проекта, хранилище
    ключей — см. `keys.py`). Значение не печатается никогда,
    даже первые символы: вывод уходит в логи CI и в чаты агентов;
  * `--send` — по одному самому дешёвому запросу на каждую настроенную
    интеграцию. Только туда, где есть бесплатный эндпоинт (список моделей,
    проверка токена). Где бесплатного нет, ничего не отправляется: проверить
    такой ключ можно лишь платным запросом, и тратить деньги за человека
    самопроверка не вправе.

Ключ не попадает ни в вывод, ни в текст ошибки: всё, что печатается после
запроса, проходит через `mask()`.

Ключи ищутся резолвером `keys`: окружение, затем `.env` проекта, если его
подключили, затем `~/.config/indexgap/keys.env`. Новая интеграция вписывает
свою переменную в `data/integrations.json` (`env`, `group`, `cost`,
`docs_url`) — и `integrations setup`, `set`, `where` подхватывают её сами.
"""

from __future__ import annotations

import json
import os
import re
import socket
import urllib.parse

from . import cite, keys
from .i18n import N_, get_lang, tr

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "integrations.json")
TIMEOUT = 8
MASK = "***"

# Итог живой проверки. Порядок — от хорошего к плохому, для сводки.
STATUSES = ("ok", "rejected", "limited", "network", "unknown",
            "skipped_paid", "skipped_env", "not_set")

# Чего человек хочет добиться: так `integrations setup` группирует сервисы.
GROUPS = ("ai", "index", "cdn", "markets", "other")
GROUP_TITLES = {
    "ai": N_("измерить ответы ИИ"),
    "index": N_("ускорить индексацию"),
    "cdn": N_("логи и CDN"),
    "markets": N_("рынки"),
    "other": N_("прочее"),
}
COSTS = {
    "free": N_("бесплатно"),
    "free_tier": N_("есть бесплатный лимит, сверх него платно"),
    "paid": N_("платно: оплата за запросы"),
    "": N_("цена не указана — см. страницу сервиса"),
}
SOURCE_TITLES = {
    "env": N_("окружение"),
    "project": N_("файл проекта"),
    "store": N_("хранилище ключей"),
}

ADVICE = {
    "ok": N_("ключ принят"),
    "rejected": N_("ключ отклонён ({a0}): проверь, что он скопирован целиком, не отозван "
                   "и выдан для этого сервиса и региона"),
    "limited": N_("ключ принят, но сервис ответил 429 — исчерпан лимит запросов или "
                  "баланс; повтори позже или проверь оплату"),
    "network": N_("нет связи с {a0}: {a1}. Проверь сеть, прокси или файрвол — "
                  "о ключе это ничего не говорит"),
    "unknown": N_("неожиданный ответ ({a0}): ключ, возможно, рабочий, но проверить "
                  "не удалось — сверь адрес с документацией сервиса"),
    "skipped_paid": N_("бесплатной проверки нет — проверяется только платным запросом "
                       "или запросом из квоты, пропущено"),
    "skipped_env": N_("для проверки нужна ещё {a0} — не задана, пропущено"),
    "not_set": N_("не задана — проверять нечего"),
}

CITE_WHAT_FOR = N_("замер цитируемости в {a0}: indexgap cite --provider {a1}")
CITE_WITHOUT = N_("cite не спросит {a0}")
CITE_HINT = ('indexgap cite --provider {name} --domain example.com '
             '--prompt "..." --runs 1 --send')


def load_registry(path: str = None) -> dict:
    """Справочник из data/integrations.json. Сломанный файл — пустой справочник."""
    from . import refdata
    from .core import SourceError
    try:
        data = dict(refdata.load(path or "integrations.json"))
    except SourceError:
        return {"cite": {}, "integrations": []}
    data.setdefault("cite", {})
    data.setdefault("integrations", [])
    return data


def _local(value) -> str:
    """Текст из справочника на языке вывода: {"ru": …, "en": …} или строка."""
    if isinstance(value, dict):
        return str(value.get(get_lang()) or value.get("en") or value.get("ru") or "")
    return str(value or "")


def _host(url: str) -> str:
    return urllib.parse.urlsplit(url or "").hostname or ""


def _set(env: dict, names) -> str:
    """Имя первой заданной переменной из списка — или пустая строка."""
    for name in names or ():
        if (env.get(name) or "").strip():
            return name
    return ""


def _rebase(spec, default_url: str, url: str):
    """
    Бесплатная проверка провайдера `cite` на хосте, который задан в indexgap.json.

    Адрес провайдера меняют ради региона: у DashScope ключ пекинского региона
    (`dashscope.aliyuncs.com`) не принимается сингапурским
    (`dashscope-intl.aliyuncs.com`), и проверка всегда на втором честно
    отвечала «ключ отклонён» на рабочий ключ. Переносится только проверка,
    которая шла на хост адреса по умолчанию: путь у регионов общий.
    """
    if not isinstance(spec, dict) or not spec.get("url") or not url:
        return spec
    check, default, own = (urllib.parse.urlsplit(spec["url"]),
                           urllib.parse.urlsplit(default_url), urllib.parse.urlsplit(url))
    if (not own.scheme or not own.netloc or own.netloc == default.netloc
            or check.netloc != default.netloc):
        return spec
    return dict(spec, url=urllib.parse.urlunsplit(check._replace(scheme=own.scheme,
                                                                netloc=own.netloc)))


def entries(env: dict = None, registry: dict = None, cite_cfg: dict = None) -> list:
    """
    Все интеграции с отметкой «задана ли переменная».

    Значений переменных здесь нет: только имена. Вывод и JSON строятся из
    этого списка, и ключ сюда не попадает по построению. `cite_cfg` — раздел
    `cite` из indexgap.json: свой адрес провайдера (регион, рабочее
    пространство) переносит туда и его бесплатную проверку.
    """
    resolved = env is None
    env = keys.environ() if resolved else env
    registry = load_registry() if registry is None else registry
    extra = registry.get("cite") or {}
    out = []
    by_env = {}
    for name, meta in cite.PROVIDERS.items():
        own = extra.get(name) if isinstance(extra.get(name), dict) else {}
        title = meta.get("title") or name
        url = (cite._options(name, cite_cfg)["url"] if isinstance(cite_cfg, dict)
               else meta.get("url", ""))
        item = {
            "name": name,
            "kind": "cite",
            "title": title,
            "env": list(meta.get("env") or ()),
            "extra_env": list(meta.get("folder_env") or ()),
            "host": _host(url or meta.get("url", "")),
            "docs_url": own.get("docs_url", ""),
            "what_for": tr(CITE_WHAT_FOR, a0=title, a1=name),
            "without": tr(CITE_WITHOUT, a0=title),
            "free_check": _rebase(own.get("free_check"), meta.get("url", ""), url),
            "paid_hint": CITE_HINT.format(name=name),
            "group": str(own.get("group") or "ai"),
            "cost": str(own.get("cost") or ""),
        }
        out.append(item)
        for variable in item["env"]:
            by_env[variable] = item

    for raw in registry.get("integrations") or ():
        if not isinstance(raw, dict) or not raw.get("name"):
            continue
        variables = [str(v) for v in raw.get("env") or ()]
        merged = next((by_env[v] for v in variables if v in by_env), None)
        if merged is not None:
            # Тот же ключ читает провайдер cite: одна строка, а не две.
            # Справочник дополняет её тем, чего не знает cite.PROVIDERS.
            merged["docs_url"] = merged["docs_url"] or raw.get("docs_url", "")
            if merged.get("free_check") is None:
                merged["free_check"] = raw.get("free_check")
            merged["cost"] = merged["cost"] or str(raw.get("cost") or "")
            continue
        out.append({
            "name": str(raw["name"]),
            "kind": "service" if variables else "keyless",
            "title": str(raw.get("title") or raw["name"]),
            "env": variables,
            "extra_env": [str(v) for v in raw.get("extra_env") or ()],
            "host": str(raw.get("host") or _host((raw.get("free_check") or {}).get("url", ""))),
            "docs_url": str(raw.get("docs_url") or ""),
            "what_for": _local(raw.get("what_for")),
            "without": _local(raw.get("without")),
            "free_check": raw.get("free_check"),
            "paid_hint": str(raw.get("paid_hint") or ""),
            "group": str(raw.get("group") or "other"),
            "cost": str(raw.get("cost") or ""),
            "local_check": raw.get("local_check"),
        })

    from . import products
    for item in out:
        # Новое в 2.4: id продукта в реестре (products.json) — `claude` у cite и
        # `anthropic` в справочнике сводятся к одному `anthropic`.
        item["canonical_id"] = products.canonical(
            item["name"], "cite" if item["kind"] == "cite" else "integrations")
        if item["group"] not in GROUPS:
            item["group"] = "other"
        item["set"] = _set(env, item["env"])
        # Откуда ключ: имя источника, не значение. Явно переданный словарь —
        # это и есть окружение.
        item["source"] = (keys.source(item["set"]) if resolved else "env") if item["set"] else ""
        item["configured"] = bool(item["set"]) if item["env"] else None
        item["missing_extra"] = [v for v in item["extra_env"] if not _set(env, [v])]
    return out


def summary(items: list) -> dict:
    keyed = [i for i in items if i["env"]]
    return {"configured": sum(1 for i in keyed if i["configured"]), "total": len(keyed)}


# ── маскировка ────────────────────────────────────────────────────────────────

def secrets_of(env: dict, items: list) -> list:
    """Все значения, которые нельзя показать: ключи и сопутствующие переменные."""
    out = []
    for item in items:
        for name in list(item["env"]) + list(item["extra_env"]):
            value = (env.get(name) or "").strip()
            if value:
                out.append(value)
    return out


def mask(text, secrets) -> str:
    """
    Заменяет каждое значение ключа на ***. В том числе в виде из адреса
    (`%2B` вместо `+`): ключ мог попасть в URL ошибки.
    """
    return keys.mask(text, list(secrets))


# ── живая проверка ───────────────────────────────────────────────────────────

def _request(spec: dict, key: str, env: dict) -> urllib.request.Request:
    import urllib.request
    from .core import USER_AGENT
    auth = spec.get("auth") or "bearer"
    url = spec["url"]
    if auth == "query":
        # Ключ параметром адреса (Bing Webmaster API: `?apikey=`). Адрес в
        # текст ошибки не попадает, а всё напечатанное проходит через mask().
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(
            {spec.get("param") or "apikey": key})
    request = urllib.request.Request(url, method=spec.get("method") or "GET")
    request.add_header("User-Agent", USER_AGENT)
    request.add_header("Accept", "application/json")
    if auth == "bearer":
        request.add_header("Authorization", f"Bearer {key}")
    elif auth == "api-key":
        request.add_header("Authorization", f"Api-Key {key}")
    elif auth == "oauth":
        request.add_header("Authorization", f"OAuth {key}")
    elif auth == "header":
        request.add_header(spec.get("header") or "x-api-key", key)
    for header, value in (spec.get("headers") or {}).items():
        request.add_header(header, str(value))
    for header, names in (spec.get("env_headers") or {}).items():
        name = _set(env, names)
        if name:
            request.add_header(header, env[name].strip())
    return request


def _looks_right(data, expect) -> bool:
    if not isinstance(data, dict):
        return False
    return not expect or any(k in data for k in expect)


def probe(item: dict, env: dict = None, opener=None, timeout: float = TIMEOUT) -> dict:
    """
    Один бесплатный запрос к одной интеграции. Никогда не бросает исключений:
    любая беда — статус и совет словами.
    """
    import urllib.request
    import urllib.error
    import http.client
    env = keys.environ() if env is None else env
    opener = opener or urllib.request.urlopen
    out = {"name": item["name"], "status": "", "code": None, "advice": ""}
    spec = item.get("free_check")
    local = item.get("local_check")
    if item["env"] and not item["set"]:
        out["status"] = "not_set"
    elif isinstance(local, dict) and local.get("pattern"):
        # Ключ, который проверяется не запросом (IndexNow): формат — здесь,
        # остальное поисковик сверит с файлом ключа на сайте.
        value = env[item["set"]].strip() if item["set"] else ""
        if re.match(local["pattern"], value):
            out["status"] = "ok"
            out["advice"] = _local(local.get("ok"))
        else:
            out["status"] = "rejected"
            out["advice"] = _local(local.get("bad"))
    elif not isinstance(spec, dict) or not spec.get("url"):
        out["status"] = "skipped_paid"
        if item.get("paid_hint"):
            out["hint"] = item["paid_hint"]
    else:
        lacking = [names[0] for names in (spec.get("env_headers") or {}).values()
                   if names and not _set(env, names)]
        if lacking:
            out["status"] = "skipped_env"
            out["advice"] = tr(ADVICE["skipped_env"], a0=", ".join(lacking))
            return out
        key = env[item["set"]].strip() if item["set"] else ""
        try:
            with opener(_request(spec, key, env), timeout=timeout) as response:
                out["code"] = getattr(response, "status", None) or 200
                body = response.read(1 << 20)
            try:
                data = json.loads(body.decode("utf-8", "replace"))
            except ValueError:
                data = None
            if _looks_right(data, spec.get("expect") or []):
                out["status"] = "ok"
            else:
                out["status"] = "unknown"
                out["advice"] = tr(ADVICE["unknown"], a0=tr("не тот JSON"))
        except urllib.error.HTTPError as exc:
            out["code"] = exc.code
            try:
                exc.close()
            except Exception:                   # noqa: BLE001
                pass
            if exc.code in (401, 403):
                out["status"] = "rejected"
                out["advice"] = tr(ADVICE["rejected"], a0=exc.code)
            elif exc.code == 429:
                out["status"] = "limited"
            else:
                out["status"] = "unknown"
                out["advice"] = tr(ADVICE["unknown"], a0=f"HTTP {exc.code}")
        except (urllib.error.URLError, socket.timeout, TimeoutError, OSError,
                http.client.HTTPException, ValueError) as exc:
            # Текст исключения берётся только по типу и причине: в нём не должно
            # быть ни запроса, ни заголовков.
            reason = getattr(exc, "reason", None) or exc
            if isinstance(reason, (socket.timeout, TimeoutError)):
                reason = tr("таймаут {a0} с", a0=timeout)
            out["status"] = "network"
            out["advice"] = tr(ADVICE["network"], a0=_host(spec["url"]) or item["host"],
                               a1=str(reason)[:160] or type(exc).__name__)
        except Exception as exc:                # noqa: BLE001
            # Самопроверка не роняет команду ни при каком ответе.
            out["status"] = "unknown"
            out["advice"] = tr(ADVICE["unknown"], a0=type(exc).__name__)
    if not out["advice"]:
        if out["status"] == "ok" and not item["env"]:
            out["advice"] = tr("сервис отвечает")
        else:
            out["advice"] = tr(ADVICE[out["status"]])
    return out


def run(env: dict = None, send: bool = False, opener=None, registry: dict = None,
        timeout: float = TIMEOUT, cite_cfg: dict = None) -> dict:
    """Список интеграций и, с `send`, результат проверки каждой. Ключи замаскированы."""
    resolved = env is None
    env = keys.environ() if resolved else env
    items = entries(None if resolved else env, registry, cite_cfg)
    secrets = secrets_of(env, items)
    result = {"integrations": items, "checked": bool(send), **summary(items)}
    if resolved:
        state = keys.status()
        result["store"] = state["store"]
        result["project_file"] = state["project_file"]
    if send:
        for item in items:
            checked = probe(item, env, opener, timeout)
            item["check"] = json.loads(mask(json.dumps(checked, ensure_ascii=False), secrets))
    return json.loads(mask(json.dumps(result, ensure_ascii=False), secrets))


def find(name: str, items: list) -> dict:
    """Интеграция по своему имени или по имени переменной; None — не нашлась."""
    for item in items:
        if name == item["name"] or name in item["env"] or name in item["extra_env"]:
            return item
    lowered = name.lower()
    return next((i for i in items if i["name"].lower() == lowered), None)


def check_one(name: str, opener=None, timeout: float = TIMEOUT, cite_cfg: dict = None) -> dict:
    """
    Живая проверка одной интеграции — та же, что `--send` у списка, —
    после `set` или ввода в `setup`. Ключ замаскирован; None — нечего проверять.
    """
    env = keys.environ()
    items = entries(None, cite_cfg=cite_cfg)
    item = find(name, items)
    if item is None:
        return None
    checked = probe(item, env, opener, timeout)
    return json.loads(mask(json.dumps(checked, ensure_ascii=False), secrets_of(env, items)))
