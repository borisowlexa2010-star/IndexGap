# -*- coding: utf-8 -*-
"""
Topvisor API v2: `indexgap topvisor projects|positions|answers`.

Топвизор — главный трекер позиций для русскоязычного рынка: позиции в
Яндексе и Google, частота запросов и (если в проекте включён сбор ответов
ИИ) тексты блока AI Overviews Google и быстрых ответов Алисы AI. Здесь
только чтение (оператор `get`):

  * `projects` — проекты аккаунта с поисковиками и регионами: индекс
    региона (`index`) нужен всем остальным запросам;
  * `positions` — история позиций (`get/positions_2/history`) в CSV тех же
    столбцов, что читают `plan --positions` и `ctr-gap --positions`;
  * `answers` — тексты ответов ИИ по ключам (`get/keywords_2/keywords`,
    поля `sf_ai_overview_*`) в JSON, который читает `cite --import-answers`.

Ключ — `TOPVISOR_API_KEY`, номер пользователя — `TOPVISOR_USER_ID`: из
окружения или хранилища ключей (`keys.get`). Заголовки, адрес, поля и
источники — в `indexgap/data/topvisor.json`. Без `--fetch` в сеть не ходит:
печатает, какие запросы ушли бы. Запросы к API бесплатны, но ключ выдаётся
только после пополнения баланса Топвизора.

Формы ответов сверены с живым API. Не подтверждено одно: приходит ли в полях
`sf_ai_overview_*` быстрый ответ Алисы AI для регионов Яндекса — пока сбор
ответов ИИ в проекте не включён, поля пусты.
"""

from __future__ import annotations

import datetime
import html
import json
import re

from . import keys, refdata
from .core import SourceError, json_request, write_dicts, write_file
from .i18n import tr

TIMEOUT = 60
POSITION_FIELDS = ("keyword", "position", "url", "volume", "date", "engine", "region",
                   "topvisor_region_index")


def _config() -> dict:
    return refdata.load("topvisor.json")


def key_env() -> str:
    return _config()["key_env"]


def user_env() -> str:
    return _config()["user_env"]


def key() -> str:
    return keys.get(key_env())


def user_id() -> str:
    return keys.get(user_env())


def method_url(name: str) -> str:
    """Адрес метода: https://api.topvisor.com/v2/json/<оператор>/<сервис>/<метод>."""
    return f"{_config()['api'].rstrip('/')}/{_config()['methods'][name]}"


def headers(key_value: str, user_value: str) -> dict:
    """Заголовки авторизации по документации: User-Id и Authorization: bearer <ключ>."""
    cfg = _config()
    return {cfg["user_header"]: str(user_value),
            "Authorization": f"{cfg['auth_scheme']} {key_value}"}


def shown_headers() -> dict:
    """Те же заголовки для пробного прогона — с именами переменных вместо значений."""
    return headers(f"<{key_env()}>", f"<{user_env()}>")


def _http(url: str, body: dict, key_value: str, user_value: str,
          timeout: int = TIMEOUT) -> tuple:
    """(код, JSON ответа): POST без следования редиректам, как у Яндекс Вебмастера."""
    from .publish import _open
    status, payload = json_request("POST", url, _open, headers=headers(key_value, user_value),
                                   body=body, timeout=timeout)
    return status, payload if isinstance(payload, dict) else {}


def _need_keys(key_value=None, user_value=None) -> tuple:
    k = key_value if key_value is not None else key()
    u = user_value if user_value is not None else user_id()
    missing = [name for name, value in ((key_env(), k), (user_env(), u)) if not value]
    if missing:
        raise SourceError(tr("Для Topvisor API нужны {a0}: ключ API и номер пользователя "
                             "(Настройки аккаунта Топвизора → API; ключ выдаётся после "
                             "пополнения баланса). Сохранить: indexgap integrations set {a1}",
                             a0=", ".join(missing), a1=missing[0]))
    return k, u


def explain(status: int, payload: dict) -> str:
    """Беда словами: ошибки API (`errors`: string, detail, code) или код HTTP."""
    parts = []
    for error in (payload or {}).get("errors") or ():
        if not isinstance(error, dict):
            continue
        text = str(error.get("string") or "").strip()
        detail = error.get("detail")
        if isinstance(detail, (dict, list)):
            detail = json.dumps(detail, ensure_ascii=False)
        detail = str(detail or "").strip()
        code = str(error.get("code") or "").strip()
        line = text or tr("ошибка API")
        if code:
            line += f" ({code})"
        if detail:
            line += f": {detail[:200]}"
        parts.append(line)
    if status in (401, 403):
        why = tr("ключ не принят — проверь {a0} и {a1}", a0=key_env(), a1=user_env())
    elif status == 429:
        why = tr("лимит API: не больше 5 одновременных запросов с IP и на User-Id — "
                 "повтори позже")
    elif status and status != 200:
        why = tr("неожиданный ответ (HTTP {a0})", a0=status)
    elif not status:
        why = tr("нет ответа")
    else:
        why = ""
    return "; ".join(x for x in [why] + parts if x) or tr("пустой ответ API")


def _failed(status: int, payload: dict) -> bool:
    return status != 200 or not isinstance(payload, dict) or payload.get("result") is None \
        or bool(payload.get("errors"))


# ── запросы ───────────────────────────────────────────────────────────────────

def projects_body(project_id=None) -> dict:
    """Проекты с ПС и регионами (`show_searchers_and_regions`: 1 — включённые)."""
    body = {"show_searchers_and_regions": 1, "fields": ["id", "name", "url"]}
    if project_id:
        body["filters"] = [{"name": "id", "operator": "EQUALS", "values": [str(project_id)]}]
    else:
        # С дополнительными параметрами limit не больше 1000 (журнал API, осень 2026).
        body["limit"] = 1000
    return body


def _volume_field(region: dict) -> str:
    """Составное поле частоты: volume:<region_key>:<searcher_key>:<тип>."""
    searcher = str(region.get("searcher_key", ""))
    kind = (_config().get("volume_type") or {}).get(searcher)
    if kind is None or region.get("region_key") in (None, ""):
        return ""
    return f"volume:{region['region_key']}:{searcher}:{kind}"


def history_body(project_id, regions: list, date_from: str, date_to: str) -> dict:
    """Тело get/positions_2/history: весь период (`type_range` 0), позиция и адрес."""
    fields = ["name"]
    for region in regions:
        field = _volume_field(region)
        if field and field not in fields:
            fields.append(field)
    return {"project_id": int(project_id),
            "regions_indexes": [int(r["index"]) for r in regions],
            "date1": date_from, "date2": date_to, "type_range": 0,
            "positions_fields": ["position", "relevant_url"],
            "fields": fields, "limit": _config()["page_limit"]}


def dates_body(project_id, regions: list, date_from: str, date_to: str) -> dict:
    """Даты проверок в окне: тот же метод с show_exists_dates и одной фразой."""
    return {"project_id": int(project_id),
            "regions_indexes": [int(r["index"]) for r in regions],
            "date1": date_from, "date2": date_to, "type_range": 0,
            "show_exists_dates": 1, "fields": ["name"], "limit": 1}


def answer_fields(project_id, regions: list, day: str) -> list:
    """Поля ответов ИИ: имя:дата:проект:индекс региона — определители по алфавиту."""
    names = _config()["answers"]["fields"]
    return [f"{name}:{day}:{project_id}:{r['index']}" for r in regions for name in names]


def keywords_body(project_id, regions: list, day: str) -> dict:
    return {"project_id": int(project_id), "fields": ["name"] + answer_fields(
        project_id, regions, day), "limit": _config()["page_limit"]}


def dry_run(action: str, project_id=None, regions=None, date_from: str = "",
            date_to: str = "") -> list:
    """Что ушло бы в сеть: [{"url", "headers", "body"}]; ключей не читает."""
    plan = [{"url": method_url("projects"), "headers": shown_headers(),
             "body": projects_body(project_id)}]
    if action == "projects":
        return plan
    stub = [{"index": i} for i in regions or ()] or [{"index": "<index>"}]

    def safe(body):
        # Индексы и частоты ещё неизвестны: их даст первый запрос.
        body = dict(body)
        body["project_id"] = project_id
        body["regions_indexes"] = [r["index"] for r in stub]
        return body
    if action == "positions":
        body = safe(history_body(0, [], date_from, date_to))
        body["fields"] = ["name", "volume:<region_key>:<searcher_key>:<type>"]
        plan.append({"url": method_url("history"), "headers": shown_headers(), "body": body})
    else:
        plan.append({"url": method_url("history"), "headers": shown_headers(),
                     "body": safe(dates_body(0, [], date_from, date_to))})
        names = _config()["answers"]["fields"]
        plan.append({"url": method_url("keywords"), "headers": shown_headers(),
                     "body": {"project_id": project_id,
                              "fields": ["name"] + [f"{n}:<date>:{project_id}:{r['index']}"
                                                    for r in stub for n in names],
                              "limit": _config()["page_limit"]}})
    return plan


def _caller(call, key_value, user_value):
    if call is not None:
        return call
    k, u = _need_keys(key_value, user_value)

    def call(url, body):
        return _http(url, body, k, u)
    return call


def _pages(call, url: str, body: dict, items_key: str = "") -> tuple:
    """
    Все страницы выборки по nextOffset → (элементы, верхний result последней
    страницы, текст беды). `items_key` — где список в result (history: keywords).
    """
    items, last, offset = [], None, 0
    for _ in range(int(_config().get("max_pages") or 200)):
        page = dict(body)
        if offset:
            page["offset"] = offset
        status, payload = call(url, page)
        if _failed(status, payload):
            return items, last, explain(status, payload)
        last = payload["result"]
        chunk = last.get(items_key) if items_key and isinstance(last, dict) else last
        items += [i for i in chunk or () if isinstance(i, dict)] \
            if isinstance(chunk, list) else []
        nxt = payload.get("nextOffset")
        if not nxt:
            return items, last, ""
        try:
            offset = int(nxt)
        except (TypeError, ValueError):
            return items, last, ""
    return items, last, tr("выборка длиннее {a0} страниц — остальное не прочитано",
                           a0=_config().get("max_pages"))


# ── проекты ───────────────────────────────────────────────────────────────────

def _first(item: dict, *names):
    for name in names:
        value = item.get(name)
        if value not in (None, ""):
            return value
    return None


def parse_projects(items: list) -> list:
    """
    Проекты → [{"id", "name", "url", "regions": [{"index", "searcher_key",
    "engine", "region_key", "name", "lang", "device"}]}]. Имена полей ПС и
    регионов в документации не перечислены — читаются по нескольким именам.
    """
    engines = _config()["searchers"]
    out = []
    for project in items or ():
        if not isinstance(project, dict):
            continue
        regions = []
        for searcher in project.get("searchers") or ():
            if not isinstance(searcher, dict):
                continue
            skey = _first(searcher, "key", "searcher_key", "searcher")
            for region in searcher.get("regions") or ():
                if not isinstance(region, dict) or _first(region, "index") is None:
                    continue
                rkey = _first(region, "key", "region_key")
                regions.append({
                    "index": int(region["index"]),
                    "searcher_key": "" if skey is None else str(skey),
                    "engine": engines.get(str(skey), str(_first(searcher, "name") or skey or "")),
                    "region_key": "" if rkey is None else str(rkey),
                    "name": str(_first(region, "name", "areaName", "region_name") or rkey or ""),
                    "lang": str(_first(region, "lang", "region_lang") or ""),
                    "device": str(_first(region, "device", "region_device") or "0"),
                })
        out.append({"id": project.get("id"), "name": str(project.get("name") or ""),
                    "url": str(project.get("url") or ""), "regions": regions})
    return out


def projects(project_id=None, call=None, key_value: str = None,
             user_value: str = None) -> dict:
    """{"projects": [...], "stopped": ""} — проекты аккаунта или один проект."""
    call = _caller(call, key_value, user_value)
    try:
        items, _last, stopped = _pages(call, method_url("projects"),
                                       projects_body(project_id))
    except Exception as exc:                   # noqa: BLE001 — сеть: таймаут, обрыв, DNS
        return {"projects": [], "stopped": f"{type(exc).__name__}: {getattr(exc, 'reason', exc)}"}
    return {"projects": parse_projects(items), "stopped": stopped}


def _project_regions(project_id, wanted, call) -> tuple:
    """(регионы проекта, отобранные по --regions, текст беды)."""
    got = projects(project_id, call=call)
    if got["stopped"]:
        return [], got["stopped"]
    found = [p for p in got["projects"] if str(p.get("id")) == str(project_id)]
    if not found:
        return [], tr("проекта {a0} нет среди проектов этого аккаунта", a0=project_id)
    regions = found[0]["regions"]
    if wanted:
        known = {r["index"] for r in regions}
        bad = [str(i) for i in wanted if i not in known]
        if bad:
            return [], tr("у проекта {a0} нет регионов с индексом {a1}; есть: {a2}",
                          a0=project_id, a1=", ".join(bad),
                          a2=", ".join(str(r["index"]) for r in regions) or "—")
        regions = [r for r in regions if r["index"] in set(wanted)]
    if not regions:
        return [], tr("у проекта {a0} нет включённых регионов", a0=project_id)
    return regions, ""


# ── позиции ───────────────────────────────────────────────────────────────────

def _position(value):
    """Позиция числом; «--» (сайта нет в выдаче) и пустое — None."""
    if isinstance(value, bool):
        return None
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _volume(value):
    try:
        number = int(float(str(value).strip()))
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def rows_from_history(keywords: list, project_id, regions: list) -> list:
    """
    Ответ positions_2/history → строки [{"keyword", "position", "url",
    "volume", "date", "engine", "region", "topvisor_region_index"}]: по строке
    на ключ, регион и дату проверки. Ключ positionsData — «дата:проект:индекс».
    """
    by_index = {str(r["index"]): r for r in regions}
    rows = []
    for item in keywords or ():
        name = " ".join(str(item.get("name") or "").split())
        data = item.get("positionsData")
        if not name or not isinstance(data, dict):
            continue
        for qualifier, cell in sorted(data.items()):
            parts = str(qualifier).split(":")
            if len(parts) != 3 or str(parts[1]) != str(project_id):
                continue
            day, _pid, index = parts
            region = by_index.get(index, {"index": index, "engine": "", "name": ""})
            cell = cell if isinstance(cell, dict) else {"position": cell}
            field = _volume_field(region) if region.get("searcher_key") is not None else ""
            rows.append({"keyword": name, "position": _position(cell.get("position")),
                         "url": str(cell.get("relevant_url") or ""),
                         "volume": _volume(item.get(field)) if field else None,
                         "date": day, "engine": region.get("engine", ""),
                         "region": region.get("name", ""),
                         "topvisor_region_index": index})
    return rows


def positions(project_id, regions=None, date_from: str = "", date_to: str = "",
              call=None, key_value: str = None, user_value: str = None) -> dict:
    """{"rows", "regions", "dates", "stopped"} — история позиций проекта."""
    call = _caller(call, key_value, user_value)
    out = {"rows": [], "regions": [], "dates": [], "stopped": ""}
    try:
        chosen, stopped = _project_regions(project_id, regions, call)
        if stopped:
            out["stopped"] = stopped
            return out
        out["regions"] = chosen
        items, _last, stopped = _pages(call, method_url("history"),
                                       history_body(project_id, chosen, date_from, date_to),
                                       items_key="keywords")
        out["stopped"] = stopped
        out["rows"] = rows_from_history(items, project_id, chosen)
    except Exception as exc:                   # noqa: BLE001 — сеть
        out["stopped"] = f"{type(exc).__name__}: {getattr(exc, 'reason', exc)}"
    out["dates"] = sorted({r["date"] for r in out["rows"]})
    return out


def write_positions(path: str, rows: list) -> None:
    """CSV для `plan --positions` и `ctr-gap --positions`: «--» и пустое — пусто."""
    def cell(value):
        return "" if value is None else value
    write_dicts(path, POSITION_FIELDS, [{k: cell(r.get(k)) for k in POSITION_FIELDS}
                                        for r in rows], make_dirs=True)


# ── ответы ИИ ─────────────────────────────────────────────────────────────────

def _links(value) -> list:
    if isinstance(value, str):
        value = [value]
    out = []
    for link in value if isinstance(value, list) else ():
        url = link.get("url") if isinstance(link, dict) else link
        url = str(url or "").strip()
        if url.startswith(("http://", "https://")) and url not in out:
            out.append(url)
    return out


_BREAK = re.compile(r"<(?:br|/p|/li|/div|/h[1-6]|/tr)\b[^<>]*>", re.I)
_TAG = re.compile(r"</?[a-z][a-z0-9]*(?:\s[^<>]*)?/?>", re.I)


def plain_text(value) -> str:
    """
    Ответ ИИ без разметки: API отдаёт его в HTML (`<b>`, `<br>`, `<u>`), а
    разбор брендов и цитат ждёт текст. «Цена <5» — не тег и остаётся.
    """
    text = _TAG.sub("", _BREAK.sub("\n", str(value or "")))
    text = html.unescape(text).replace("\u2060", "").replace("\u200b", "")
    lines = [" ".join(line.split()) for line in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def answers_by_region(result: dict) -> list:
    """[(регион, сколько ответов)] — ноль виден, а не прячется в общем числе."""
    counts = {}
    for item in result.get("answers") or ():
        index = str(item.get("source") or "").split(":")[2:3]
        counts[index[0] if index else ""] = counts.get(index[0] if index else "", 0) + 1
    return [(r, counts.get(str(r["index"]), 0)) for r in result.get("regions") or ()]


def answers_from_keywords(items: list, project_id, regions: list, day: str) -> list:
    """
    Ключи с полями sf_ai_overview_* → ответы в форме `cite --import-answers`
    (engine, prompt, sample, collected_via, text, urls, note, source).
    Регион без ответа ИИ пропускается: блока не было — это не «бренд не назван».
    """
    cfg = _config()["answers"]
    engines = cfg["engines"]
    out, counts = [], {}
    for item in items or ():
        name = " ".join(str(item.get("name") or "").split())
        if not name:
            continue
        for region in regions:
            engine = engines.get(str(region.get("searcher_key", "")))
            if not engine:
                continue
            tail = f"{day}:{project_id}:{region['index']}"
            title = plain_text(item.get(f"sf_ai_overview_title:{tail}"))
            body = plain_text(item.get(f"sf_ai_overview_body:{tail}"))
            urls = _links(item.get(f"sf_ai_overview_links:{tail}"))
            if not (title or body or urls):
                continue
            counts[(engine, name)] = counts.get((engine, name), 0) + 1
            text = "\n\n".join(x for x in (title, body) if x)
            out.append({"engine": engine, "id": "", "prompt": name,
                        "sample": counts[(engine, name)],
                        "collected_via": cfg.get("collected_via") or "browser",
                        "text": text, "urls": urls,
                        "note": f"topvisor {day} {region.get('engine', '')} "
                                f"{region.get('name', '')}".strip(),
                        "source": f"topvisor:{project_id}:{region['index']}:{day}"})
    return out


def answers(project_id, regions=None, date_from: str = "", date_to: str = "",
            call=None, key_value: str = None, user_value: str = None) -> dict:
    """
    {"answers", "date", "regions", "keywords", "stopped"} — ответы ИИ на
    последнюю дату проверки в окне. Тексты Топвизор хранит один месяц.
    """
    call = _caller(call, key_value, user_value)
    out = {"answers": [], "date": "", "regions": [], "keywords": 0, "stopped": ""}
    engines = _config()["answers"]["engines"]
    try:
        chosen, stopped = _project_regions(project_id, regions, call)
        if stopped:
            out["stopped"] = stopped
            return out
        chosen = [r for r in chosen if str(r.get("searcher_key", "")) in engines]
        if not chosen:
            out["stopped"] = tr("в проекте {a0} нет регионов Яндекса или Google — ответов "
                                "ИИ там нет", a0=project_id)
            return out
        out["regions"] = chosen
        status, payload = call(method_url("history"),
                               dates_body(project_id, chosen, date_from, date_to))
        if _failed(status, payload):
            out["stopped"] = explain(status, payload)
            return out
        result = payload["result"] if isinstance(payload["result"], dict) else {}
        days = sorted(str(d) for d in result.get("existsDates") or () if d)
        if not days:
            out["stopped"] = tr("в окне {a0} — {a1} проверок позиций не было",
                                a0=date_from, a1=date_to)
            return out
        out["date"] = days[-1]
        items, _last, stopped = _pages(call, method_url("keywords"),
                                       keywords_body(project_id, chosen, out["date"]))
        out["stopped"] = stopped
        out["keywords"] = len(items)
        out["answers"] = answers_from_keywords(items, project_id, chosen, out["date"])
    except Exception as exc:                   # noqa: BLE001 — сеть
        out["stopped"] = f"{type(exc).__name__}: {getattr(exc, 'reason', exc)}"
    return out


def write_answers(path: str, result: dict, project_id) -> None:
    """JSON, который читает `cite --import-answers` (формат indexgap: список answers)."""
    cfg = _config()["answers"]
    doc = {"source": "topvisor", "project_id": project_id, "date": result.get("date", ""),
           "collected_via": cfg.get("collected_via") or "browser",
           "answers": result.get("answers") or []}
    write_file(path, json.dumps(doc, ensure_ascii=False, indent=2) + "\n", make_dirs=True)


# ── даты и регионы из командной строки ───────────────────────────────────────

def window(date_from: str = "", date_to: str = "", today: datetime.date = None) -> tuple:
    """(с, по) в YYYY-MM-DD; по умолчанию — последние 30 дней."""
    today = today or datetime.date.today()
    out = []
    for flag, value, default in (("--from", date_from, today - datetime.timedelta(days=30)),
                                 ("--to", date_to, today)):
        if not value:
            out.append(default.isoformat())
            continue
        try:
            out.append(datetime.date.fromisoformat(str(value).strip()).isoformat())
        except ValueError:
            raise SourceError(tr("{a0}: дата в виде ГГГГ-ММ-ДД, а не «{a1}»", a0=flag,
                                 a1=value)) from None
    if out[0] > out[1]:
        raise SourceError(tr("--from {a0} позже --to {a1}", a0=out[0], a1=out[1]))
    return out[0], out[1]


def region_indexes(text: str) -> list:
    """`1,2` → [1, 2]; пусто — все включённые регионы проекта."""
    out = []
    for part in str(text or "").replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if not part.isdigit():
            raise SourceError(tr("--regions: индексы регионов числами через запятую "
                                 "(их печатает indexgap topvisor projects), а не «{a0}»",
                                 a0=part))
        if int(part) not in out:
            out.append(int(part))
    return out
