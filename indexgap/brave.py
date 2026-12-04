# -*- coding: utf-8 -*-
"""
Позиции в Brave Search: поисковая выдача, на которую опирается Claude.

Claude ищет через Brave, поэтому видимость в Brave — ближайший доступный
через API показатель для Claude. Но это **поисковая выдача, а не ответ ИИ**:
с 05.2026 у Anthropic второй поисковый субпроцессор, и Claude ищет не в
каждом ответе. Поэтому в отчёте написано «позиция в Brave», а не «цитирует
Claude», и цифры отсюда не смешиваются с долями цитирований и рекомендаций:
у них свой блок и свой ключ в JSON.

Brave Search API, эндпоинт web search: ключ — заголовок `X-Subscription-Token`
(переменная `BRAVE_API_KEY`), до 20 результатов на запрос, сдвиг страницы до 9.
Ответ — `web.results[]` с `url` и `title`. Цена и лимиты — в
`indexgap/data/brave.json` с датой: зашитые в код цифры устаревают молча.
"""

from __future__ import annotations

import json
import os
import time
from urllib.parse import urlencode

from . import keys, refdata
from .core import SourceError
from .i18n import tr
from . import prompts as P

ENV = ("BRAVE_API_KEY",)
TIMEOUT = 30
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "brave.json")


def info() -> dict:
    """Справочные данные Brave Search API: адрес, цена, лимиты, дата проверки."""
    return refdata.load("brave.json")


def key(env: dict = None) -> str:
    env = keys.environ() if env is None else env
    for variable in ENV:
        value = (env.get(variable) or "").strip()
        if value:
            return value
    return ""


def cost(requests: int) -> float:
    """Сколько стоят запросы по цене из brave.json, в долларах."""
    return requests * float(info()["price_usd_per_1000"]) / 1000


def _get(url: str, token: str) -> dict:
    from .core import api_text
    headers = {"Accept": "application/json", info()["auth_header"]: token}
    return json.loads(api_text(url, None, headers, "GET", TIMEOUT))


def search(query: str, env: dict = None, count: int = None, offset: int = 0) -> dict:
    """Один запрос web search. {"results": [{"url", "title"}], "more": bool}."""
    import urllib.error
    token = key(env)
    if not token:
        raise SourceError(tr("нет ключа Brave Search API: задай {a0}", a0=ENV[0]))
    meta = info()
    count = min(int(count or meta["max_count"]), int(meta["max_count"]))
    params = {"q": query, "count": count}
    if offset:
        params["offset"] = offset
    url = meta["endpoint"] + "?" + urlencode(params)
    try:
        data = _get(url, token)
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace")[:300]
        except Exception:                       # noqa: BLE001
            pass
        raise SourceError(tr("Brave Search API ответил {a0}. {a1}", a0=exc.code, a1=detail))
    except (urllib.error.URLError, TimeoutError) as exc:
        raise SourceError(tr("Brave Search API недоступен: {a0}", a0=exc))
    except json.JSONDecodeError:
        raise SourceError(tr("Brave Search API вернул не JSON"))
    web = (data or {}).get("web") or {}
    results = []
    for item in web.get("results") or ():
        if isinstance(item, dict) and isinstance(item.get("url"), str):
            results.append({"url": item["url"], "title": str(item.get("title") or "")})
    more = bool(((data or {}).get("query") or {}).get("more_results_available"))
    return {"results": results, "more": more}


def _owner(hostname: str, brand: dict) -> str:
    """Чей это хост: наш бренд, конкурент из brand.json или ничей."""
    for name, meta in P.tracked(brand).items():
        if P.owned(hostname, meta["domain"]):
            return name
    return ""


def rank(results: list, brand: dict) -> dict:
    """
    Позиции по одной выдаче: наша (первая страница нашего домена), лучшие
    позиции конкурентов и сторонние страницы — по порядку выдачи.
    """
    me = brand["brand"]
    own, rivals, third = None, {}, []
    for position, item in enumerate(results, start=1):
        hostname = P.host(item["url"])
        who = _owner(hostname, brand)
        if who == me:
            own = own or {"position": position, "url": item["url"]}
        elif who:
            rivals.setdefault(who, {"position": position, "url": item["url"]})
        elif hostname:
            third.append({"position": position, "url": item["url"], "host": hostname,
                          "title": item["title"]})
    return {"position": own["position"] if own else None, "url": own["url"] if own else "",
            "competitors": rivals, "third_party": third, "results": len(results)}


def measure(prompts: list, brand: dict, env: dict = None, pause: float = 0.3,
            on_step=None) -> dict:
    """Топ-20 Brave по каждому вопросу: позиции, конкуренты, сторонние страницы."""
    rows, errors = [], []
    for prompt in prompts:
        try:
            got = search(prompt, env)
        except SourceError as exc:
            errors.append(f"brave: {exc}")
            continue
        row = rank(got["results"], brand)
        row["prompt"] = prompt
        rows.append(row)
        if on_step:
            on_step(prompt, "brave")
        time.sleep(pause)
    found = [r for r in rows if r["position"]]
    return {"engine": "brave", "kind": "serp", "domain": brand.get("domain", ""),
            "brand": brand["brand"], "requests": len(prompts), "rows": rows, "errors": errors,
            "in_top20": [len(found), len(rows)],
            "in_top10": [sum(1 for r in found if r["position"] <= 10), len(rows)],
            "source": info()["source"], "date": info()["date"]}


def site(domain: str, env: dict = None, pages: int = None, pause: float = 0.3) -> dict:
    """
    `site:домен` в Brave: сколько страниц сайта видно в индексе Brave.

    Brave не сообщает общего числа результатов, поэтому страницы считаются по
    выдаче — до (max_offset + 1) × max_count адресов. Это нижняя граница.
    """
    domain = P.host(domain)
    if not domain:
        raise SourceError(tr("--brave-site: нужен домен, например example.com"))
    meta = info()
    pages = pages or int(meta["max_offset"]) + 1
    urls, requests, more = [], 0, False
    for offset in range(pages):
        got = search(f"site:{domain}", env, offset=offset)
        requests += 1
        for item in got["results"]:
            if P.owned(P.host(item["url"]), domain) and item["url"] not in urls:
                urls.append(item["url"])
        more = got["more"]
        if not more or not got["results"]:
            break
        time.sleep(pause)
    return {"domain": domain, "pages": len(urls), "urls": urls, "requests": requests,
            "capped": more, "limit": pages * int(meta["max_count"]),
            "source": meta["source"], "date": meta["date"]}


def target_answers(serp: dict) -> list:
    """Выдача в форме ответов для `aeo_facts.build_targets`: одна выдача — один «ответ»."""
    return [{"cited_urls": [t["url"] for t in row["third_party"]], "branded": False}
            for row in serp.get("rows") or ()]


def report_lines(serp: dict) -> list:
    """Отдельный блок отчёта: позиция в Brave — не ответ ИИ и не цитирование."""
    out = [tr("Brave Search — поисковая выдача, не ответ ИИ (топ-20 на вопрос):")]
    top20, top10 = serp["in_top20"], serp["in_top10"]
    out.append(tr("  ваш домен в топ-20 Brave: {a0} из {a1} вопросов, в топ-10: {a2}",
                  a0=top20[0], a1=top20[1], a2=top10[0]))
    for row in serp["rows"]:
        where = (tr("позиция в Brave: {a0}", a0=row["position"]) if row["position"]
                 else tr("в топ-20 Brave нет"))
        out.append(f"  · {row['prompt'][:60]} — {where}")
        if row["competitors"]:
            out.append(tr("      конкуренты: {a0}", a0=", ".join(
                f"{n} {c['position']}" for n, c in sorted(row["competitors"].items(),
                                                          key=lambda kv: kv[1]["position"]))))
        above = [t["host"] for t in row["third_party"]
                 if not row["position"] or t["position"] < row["position"]]
        if above:
            out.append(tr("      сторонние страницы выше вас: {a0}", a0=", ".join(above[:5])))
    out.append(tr("  ! Это позиция в Brave, а не «цитирует Claude»: Claude ищет не в каждом "
                  "ответе, и с 05.2026 у Anthropic второй поисковый субпроцессор."))
    for line in serp.get("errors") or ():
        out.append(f"  ! {line}")
    return out


def site_lines(found: dict) -> list:
    out = [tr("Brave, site:{a0}: видно страниц — {a1} (запросов: {a2})",
              a0=found["domain"], a1=found["pages"], a2=found["requests"])]
    if found["capped"]:
        out.append(tr("  Brave отдаёт не больше {a0} результатов на запрос site:, а показано "
                      "не всё: настоящее число страниц в индексе больше.", a0=found["limit"]))
    else:
        out.append(tr("  Brave не сообщает точного числа: это страницы, которые он отдал в выдаче."))
    for url in found["urls"][:10]:
        out.append(f"  · {url}")
    return out
