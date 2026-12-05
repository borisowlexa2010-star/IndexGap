# -*- coding: utf-8 -*-
"""
Индексы, а не интерфейсы: один реестр и покрытие проекта по нему.

ChatGPT, Copilot, DuckDuckGo, Yahoo и Ecosia — разные интерфейсы, но
страницы для них лежат в одном индексе Bing; Gemini, AI Overviews и
Yahoo! JAPAN — в индексе Google. Оптимизировать имеет смысл индекс: попав в
него, страница доступна всем его интерфейсам сразу. Реестр «интерфейс →
индекс» — `indexgap/data/engines_map.json`; карта рынков (`markets`) берёт
названия индексов и таблицу поверхностей отсюда же.

`indexgap engines` по каждому индексу проекта ставит цвет по фактам прогона:

  * выгрузка консоли есть в прогоне (`--indexed`, блок рынков doctor);
  * бот индекса пускается robots.txt;
  * бот индекса заходил на сайт (логи, `doctor --logs`, JSON визитов);
  * ответы интерфейсов индекса замерены (`indexgap cite`).

Зелёный — все применимые факты есть; красный — ни одного, или бот закрыт в
robots.txt, или его не пускает CDN; жёлтый — между ними. Цвет говорит о
том, что известно о доступе к индексу, а не о позициях: зелёный индекс не
обещает ни показов, ни цитирований.
"""

from __future__ import annotations

import json
import os

from . import refdata
from .core import SourceError, read_text
from .i18n import N_, tr

DATA_FILE = "engines_map.json"

GREEN, AMBER, RED = "green", "amber", "red"

FACTS = ("console", "robots", "logs", "measure")
FACT_TITLE = {
    "console": N_("выгрузка консоли"),
    "robots": N_("бот пускается robots.txt"),
    "logs": N_("бот в логах"),
    "measure": N_("замер ответов"),
}
STATUS_TITLE = {GREEN: N_("зелёный"), AMBER: N_("жёлтый"), RED: N_("красный")}
# Удачный ответ боту в строке визитов: один такой запрос — уже факт.
VISIT_STATUSES_OK = range(200, 400)


def data() -> dict:
    return refdata.load(DATA_FILE)


def indexes() -> list:
    return list(data()["indexes"])


def index_info(index: str) -> dict:
    info = dict(data()["indexes"].get(index) or {})
    info["index"] = index
    info["title"] = refdata.text(info.get("title")) or index
    info["console"] = refdata.text(info.get("console"))
    info["bots_note"] = refdata.text(info.get("bots_note"))
    info["note"] = refdata.text(info.get("note"))
    # Консоль, выгрузку которой indexgap пока не читает (Sogou, 360, Petal…):
    # её адрес — справка, а не факт покрытия.
    webmaster = info.get("webmaster") or {}
    info["webmaster"] = ({"title": refdata.text(webmaster.get("title")),
                          "url": webmaster.get("url") or ""} if webmaster else {})
    info.setdefault("url", "")
    info.setdefault("export", "")
    info["lever"] = list(info.get("lever") or ())
    info["bots"] = bots_of(index)
    info["robots_only"] = list(info.get("robots_only") or ())
    info.setdefault("scope", "regional")
    return info


def interfaces() -> list:
    """Интерфейсы с индексом, рынками, рычагами, ботами и способом замера."""
    out = []
    for row in data().get("interfaces") or ():
        index = row.get("index") or ""
        lever = row.get("lever")
        if lever is None and index:
            lever = (data()["indexes"].get(index) or {}).get("lever") or []
        out.append({"interface": refdata.text(row.get("interface")), "index": index,
                    "partial": bool(row.get("partial")), "note": refdata.text(row.get("note")),
                    "markets": list(row.get("markets") or ()), "lever": list(lever or ()),
                    "bot_ua": list(row.get("bot_ua") or ()),
                    "measure": row.get("measure") or "none",
                    "cite": list(row.get("cite") or ())})
    return out


def _bots_entries():
    """
    (имя бота, индекс) из crawlers.BOTS, если у записи есть поле index.
    Запись бывает кортежем (5-й элемент — индекс) или словарём.
    """
    from . import crawlers
    for entry in getattr(crawlers, "BOTS", ()):
        if isinstance(entry, dict):
            name, index = entry.get("name"), entry.get("index")
        elif isinstance(entry, (tuple, list)) and len(entry) >= 5:
            name, index = entry[1], entry[4]
        else:
            continue
        if isinstance(name, str) and isinstance(index, str) and index:
            yield name, index


def bots_of(index: str) -> list:
    """Боты индекса: реестр плюс crawlers.BOTS с полем index, без повторов."""
    names = list((data()["indexes"].get(index) or {}).get("bots") or ())
    seen = {n.lower() for n in names}
    for name, own in _bots_entries():
        if own == index and name.lower() not in seen:
            names.append(name)
            seen.add(name.lower())
    return names


def index_of_bot(name: str) -> str:
    """Индекс, на который работает бот, или пустая строка."""
    low = str(name or "").lower()
    for bot, index in _bots_entries():
        if bot.lower() == low:
            return index
    for index, info in data()["indexes"].items():
        if low in {b.lower() for b in info.get("bots") or ()}:
            return index
    # Бот, которого реестр индексов не называет (имя не сверено со страницей
    # поставщика), но `bots.json` знает, какой индекс он кормит: YisouSpider —
    # Shenma, Daumoa — Daum. Его визиты всё равно факт об этом индексе.
    from . import crawlers
    for bot in crawlers.REGISTRY:
        if str(bot.get("name") or "").lower() == low and bot.get("index") in data()["indexes"]:
            return bot["index"]
    return ""


# ── какие индексы касаются проекта ─────────────────────────────────────────────

def relevant(market_codes: list) -> list:
    """
    Индексы проекта: все глобальные плюс региональные, у которых есть доля
    хотя бы на одном рынке проекта. Для каждого — наибольшая доля и рынок:
    по ним решается, обязательна ли находка.
    """
    from . import markets
    shares = {}
    for code in market_codes or ():
        for slot in markets.country(code)["indexes"]:
            best = shares.get(slot["index"])
            if best is None or slot["share"] > best["share"]:
                shares[slot["index"]] = {"share": slot["share"], "label": slot["label"],
                                         "market": code}
    out = []
    for index in indexes():
        info = index_info(index)
        if info["scope"] == "global" or index in shares:
            out.append({"index": index, "scope": info["scope"],
                        "market": shares.get(index)})
    return out


# ── факты прогона ─────────────────────────────────────────────────────────────

def empty_evidence() -> dict:
    return {"connected": set(), "consoles_known": False,
            "robots": None, "visits": {}, "refused": {}, "visits_known": False,
            "measured": set(), "measure_known": False, "blocked_bots": set(),
            "sources": []}


def _load_json(path: str, what: str):
    if not os.path.isfile(path):
        raise SourceError(tr("{a0}: такого файла нет ({a1}).", a0=path, a1=what))
    try:
        return json.loads(read_text(path)[0])
    except ValueError as exc:
        raise SourceError(tr("{a0}: не разбирается как JSON ({a1}).", a0=path, a1=exc))


def add_indexed(ev: dict, specs: list, site: str = "") -> None:
    """Выгрузки консолей (`--indexed engine=файл`) — тот же разбор, что у doctor."""
    from . import doctor, markets
    if not specs:
        return
    result = doctor.read_sources(list(specs), site=site)
    ev["connected"] |= markets.connected(result.get("by_engine"), result.get("cited"))
    for name in (result.get("cited") or {}):
        ev["measured"].add(str(name).lower())
        ev["measure_known"] = True
    ev["consoles_known"] = True
    ev["sources"].append("indexed")


def add_doctor(ev: dict, path: str) -> None:
    """
    JSON `indexgap doctor`: блок рынков (какие консоли подключены), ИИ-боты по
    логам, `bot_probe` и находки `bot-blocked-cdn`, если они там есть.
    """
    from . import markets
    run = _load_json(path, "doctor JSON")
    if not isinstance(run, dict) or "funnel" not in run:
        raise SourceError(tr("{a0}: это не JSON `indexgap doctor` — нет поля funnel.", a0=path))
    layer = run.get("markets") or {}
    rows = list(layer.get("consoles") or ())
    if layer.get("google"):
        rows.append(layer["google"])
    for row in rows:
        if isinstance(row, dict) and row.get("connected"):
            ev["connected"].add(row.get("index"))
    if layer:
        ev["consoles_known"] = True
    # Цитирования Copilot попадают в шаг воронки «cited» — их источник «copilot».
    for name in ((run.get("funnel") or {}).get("cited") or {}):
        ev["connected"] |= markets.connected(None, {name: {}})
        ev["measured"].add(str(name).lower())
        ev["measure_known"] = True
    crawl = run.get("ai_crawlers")
    if isinstance(crawl, dict):
        ev["visits_known"] = True
        for bot in crawl.get("bots") or ():
            index = index_of_bot(bot.get("name"))
            if not index:
                continue
            if bot.get("pages"):
                ev["visits"][index] = ev["visits"].get(index, 0) + int(bot.get("pages") or 0)
            if bot.get("forbidden"):
                ev["refused"][index] = ev["refused"].get(index, 0) + int(bot["forbidden"])
    probe = run.get("bot_probe")
    if isinstance(probe, dict):
        ev["blocked_bots"] |= {str(b).lower() for b in probe.get("blocked") or ()}
    for issue in run.get("issues") or ():
        if isinstance(issue, dict) and issue.get("code") == "bot-blocked-cdn":
            text = " ".join(str(issue.get(k) or "") for k in ("url", "message", "bot"))
            for index in indexes():
                for bot in bots_of(index):
                    if bot.lower() in text.lower():
                        ev["blocked_bots"].add(bot.lower())
    ev["sources"].append("doctor")


def read_visits(path: str) -> list:
    """
    JSON визитов краулеров: список строк `{date, bot, index, url, status}` или
    объект с этим списком в поле `rows` (так пишет `indexgap crawlers --import-format`).
    `index` можно не указывать — тогда он берётся по имени бота из реестра.
    """
    raw = _load_json(path, tr("визиты краулеров"))
    rows = raw.get("rows") if isinstance(raw, dict) else raw
    if not isinstance(rows, list):
        raise SourceError(tr("{a0}: ожидался список строк {{date, bot, index, url, status}} "
                             "или объект с полем rows.", a0=path))
    out = []
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict) or not row.get("bot"):
            raise SourceError(tr("{a0}: строка №{a1} — не объект с полем bot.", a0=path, a1=i))
        try:
            status = int(row.get("status") or 0)
        except (TypeError, ValueError):
            raise SourceError(tr("{a0}: строка №{a1}: status — не число.", a0=path, a1=i))
        out.append({"date": str(row.get("date") or ""), "bot": str(row["bot"]),
                    "index": str(row.get("index") or "") or index_of_bot(row["bot"]),
                    "url": str(row.get("url") or ""), "status": status})
    return out


def add_visits(ev: dict, path: str) -> None:
    ev["visits_known"] = True
    for row in read_visits(path):
        if not row["index"]:
            continue
        if row["status"] in VISIT_STATUSES_OK:
            ev["visits"][row["index"]] = ev["visits"].get(row["index"], 0) + 1
        elif row["status"] in (401, 403):
            ev["refused"][row["index"]] = ev["refused"].get(row["index"], 0) + 1
    ev["sources"].append("visits")


def add_logs(ev: dict, paths: list, site: str = "") -> None:
    """Сырые access-логи — тот же разбор, что у `doctor --logs`."""
    from . import crawlers
    if not paths:
        return
    logs = crawlers.read_logs(list(paths), site=site)
    ev["visits_known"] = True
    for name, bot in (logs.get("bots") or {}).items():
        index = index_of_bot(name)
        if not index:
            continue
        ok = sum(1 for p in bot["pages"].values() if p["ok"])
        if ok:
            ev["visits"][index] = ev["visits"].get(index, 0) + ok
        forbidden = sum(n for s, n in bot["statuses"].items() if s in (401, 403))
        if forbidden:
            ev["refused"][index] = ev["refused"].get(index, 0) + forbidden
    ev["sources"].append("logs")


def add_cite(ev: dict, path: str) -> None:
    """Замер `indexgap cite`: какие провайдеры в нём есть, с цитатой или без."""
    from . import cite
    result = cite.read_result(path)
    names = {str(p).lower() for p in result.get("providers") or ()}
    names |= {k[5:] for k in result.get("cited") or {}}
    ev["measured"] |= names
    ev["measure_known"] = True
    ev["sources"].append("cite")


def add_robots(ev: dict, path: str) -> None:
    from . import aeo
    if path:
        ev["robots"] = aeo.read_robots(path)


def evidence(indexed=(), doctor=(), logs=(), visits=(), cite=(), robots: str = "",
             site: str = "") -> dict:
    """Все факты прогона одним вызовом — для `engines` и для портфеля."""
    ev = empty_evidence()
    add_robots(ev, robots)
    add_indexed(ev, list(indexed or ()), site=site)
    for path in doctor or ():
        add_doctor(ev, path)
    add_logs(ev, list(logs or ()), site=site)
    for path in visits or ():
        add_visits(ev, path)
    for path in cite or ():
        add_cite(ev, path)
    return ev


# ── цвет индекса ──────────────────────────────────────────────────────────────

def _robots_allows(robots: dict, bots: list):
    """
    True — главный бот индекса (первый в списке: тот, что строит индекс) не
    закрыт целиком; None — robots.txt неизвестен.
    """
    from . import aeo
    if robots is None or not bots:
        return None
    if not robots.get("found"):
        # Файла нет — запрещать нечему; ошибка чтения — не знаем.
        return None if robots.get("error") else True
    return not aeo._search_bot_closed(aeo._robots_group(robots, bots[0].lower()))


def _measurable(index: str) -> bool:
    return any(i["index"] == index and i["measure"] in ("api", "export") for i in interfaces())


def _providers(index: str) -> list:
    """Имена замера у интерфейсов индекса (`interfaces[].cite`), без повторов."""
    return sorted({p for i in interfaces() if i["index"] == index for p in i["cite"]})


def _measured(index: str, measured) -> bool:
    """
    Замерен ли хоть один интерфейс индекса. Имена сводятся через реестр
    продуктов: у интерфейса ChatGPT записано `chatgpt`, замер приходит как
    `openai` или меткой `cite-openai`, Brave Search — `brave` против
    `brave-answers`. Прямое совпадение строк засчитывается как раньше.
    """
    from . import products
    own = set(_providers(index))
    names = {str(m).lower() for m in measured or ()}
    if own & names:
        return True
    wanted = {products.canonical(p, "engines_map_cite") for p in own} - {None}
    got = {products.canonical(m, "cite") for m in names} - {None}
    return bool(wanted & got)


def _cite_provider(index: str) -> str:
    """
    Провайдер `indexgap cite --provider` для индекса. В engines_map у
    интерфейса бывает имя продукта (`chatgpt`, `claude`, `brave`), а cite знает
    провайдеров под своими именами (`openai`, `brave-answers`): подсказка с
    `--provider chatgpt` вела в «неизвестный провайдер».
    """
    from . import products
    from .cite import PROVIDERS
    names = _providers(index)
    for name in names:
        if name in PROVIDERS:
            return name
    for name in names:
        for alias in products.aliases(products.canonical(name, "engines_map_cite"), "cite"):
            if alias in PROVIDERS:
                return alias
    return names[0] if names else ""


def assess(index: str, ev: dict) -> dict:
    """Факты и цвет одного индекса."""
    info = index_info(index)
    facts = {}
    if info["console"]:
        facts["console"] = index in ev["connected"]
    if info["bots"]:
        facts["robots"] = _robots_allows(ev["robots"], info["bots"])
        facts["logs"] = bool(ev["visits"].get(index)) if ev["visits_known"] else None
    if _measurable(index):
        facts["measure"] = _measured(index, ev["measured"])
    blocked = sorted(b for b in info["bots"] if b.lower() in ev["blocked_bots"])
    known = {k: v for k, v in facts.items() if v is not None}
    have = sum(1 for v in known.values() if v)
    if blocked or facts.get("robots") is False:
        status = RED
    elif not facts:
        # Проверить нечем: ни консоли, ни известного бота, ни замера.
        status = AMBER
    elif have == len(facts):
        status = GREEN
    elif have == 0:
        status = RED
    else:
        status = AMBER
    missing = [k for k in FACTS if k in facts and not facts[k]]
    return {"index": index, "title": info["title"], "scope": info["scope"],
            "status": status, "facts": facts, "missing": missing,
            "blocked_bots": blocked, "bots": info["bots"], "bots_note": info["bots_note"],
            "refused": ev["refused"].get(index, 0), "visits": ev["visits"].get(index, 0),
            "lever": info["lever"], "console": info["console"], "url": info["url"],
            "export": info["export"], "webmaster": info["webmaster"],
            "interfaces": [i["interface"] for i in interfaces() if i["index"] == index],
            # Новое в 2.4: id индекса в реестре продуктов (products.json).
            "canonical_id": _canonical_index(index)}


def _canonical_index(index: str):
    from . import products
    return products.canonical(index, "engines_map")


def _todo(row: dict) -> str:
    """Что сделать с индексом сегодня — по первому недостающему факту."""
    if row["blocked_bots"]:
        return tr("пустить {a0} в защите CDN или WAF", a0=", ".join(row["blocked_bots"]))
    if row["facts"].get("robots") is False:
        return tr("открыть {a0} в robots.txt", a0=row["bots"][0])
    for fact in row["missing"]:
        if fact == "console":
            return tr("подключить {a0} и добавить --indexed {a1}=файл",
                      a0=row["console"], a1=row["export"] or row["index"])
        if fact == "robots":
            return tr("положить robots.txt рядом с проектом или назвать его --robots")
        if fact == "logs":
            return tr("принести логи (--logs или --visits) и проверить, ходит ли {a0}",
                      a0=", ".join(row["bots"]))
        if fact == "measure":
            return tr("замерить ответы: indexgap cite --provider {a0}",
                      a0=_cite_provider(row["index"]))
    if row["facts"].get("robots") is None and row["bots"]:
        return tr("положить robots.txt рядом с проектом или назвать его --robots")
    if row["facts"].get("logs") is None and row["bots"]:
        return tr("принести логи (--logs или --visits) и проверить, ходит ли {a0}",
                  a0=", ".join(row["bots"]))
    return ""


def coverage(market_codes: list, ev: dict) -> dict:
    """
    Покрытие проекта: строка на каждый индекс проекта, итог «зелёных из всех»
    и находки `index-uncovered` и `no-measure`.
    """
    from . import markets
    rows = []
    for item in relevant(market_codes):
        row = assess(item["index"], ev)
        row["market"] = item["market"]
        row["todo"] = _todo(row)
        rows.append(row)
    issues = []
    limit = markets.threshold()
    for row in rows:
        if row["status"] != RED:
            continue
        weighty = row["scope"] == "global" or (row["market"] and row["market"]["share"] >= limit)
        why = (tr("бот не пускается: {a0}", a0=", ".join(row["blocked_bots"]))
               if row["blocked_bots"] else
               ", ".join(tr(FACT_TITLE[f]) for f in row["missing"]) or tr("фактов нет"))
        where = (tr(" (рынок {a0}: {a1}% поиска)", a0=row["market"]["market"],
                    a1=row["market"]["label"]) if row["market"] else "")
        issues.append(("warning" if weighty else "info", "indexgap.json", "index-uncovered",
                       tr("индекс {a0}{a1} не покрыт: нет — {a2}. Сегодня: {a3}. Это "
                          "доступ к индексу, а не позиции в нём",
                          a0=row["title"], a1=where, a2=why, a3=row["todo"] or "—")))
    unmeasured = [r for r in rows if r["facts"].get("measure") is False]
    if unmeasured:
        issues.append(("info", "indexgap.json", "no-measure",
                       tr("ответы ИИ не замерены для индексов: {a0}. Без замера не видно, "
                          "цитируют ли сайт их интерфейсы — indexgap cite --send или "
                          "cite --import-answers, затем engines --cite файл.json",
                          a0=", ".join(r["title"] for r in unmeasured))))
    green = sum(1 for r in rows if r["status"] == GREEN)
    return {"markets": list(market_codes or ()), "indexes": rows,
            "green": green, "total": len(rows),
            "counts": {s: sum(1 for r in rows if r["status"] == s) for s in (GREEN, AMBER, RED)},
            "sources": list(ev["sources"]), "issues": issues}


def summary_cell(result: dict) -> str:
    """«3/7» для колонки портфеля."""
    if not result:
        return "—"
    return f"{result['green']}/{result['total']}"


MARK = {GREEN: "●", AMBER: "◐", RED: "○"}


def print_table(result: dict, name: str = "") -> None:
    head = tr("Индексы проекта {a0}", a0=name) if name else tr("Индексы проекта")
    markets_text = ", ".join(result["markets"]) or tr("не заданы — только глобальные индексы")
    print(tr("{a0} (рынки: {a1}): зелёных {a2} из {a3}",
             a0=head, a1=markets_text, a2=result["green"], a3=result["total"]))
    for row in result["indexes"]:
        cells = []
        for fact in FACTS:
            if fact not in row["facts"]:
                continue
            value = row["facts"][fact]
            mark = "+" if value else ("?" if value is None else "-")
            cells.append(f"{mark}{tr(FACT_TITLE[fact])}")
        status = tr(STATUS_TITLE[row["status"]])
        print(f"  {MARK[row['status']]} {row['title'][:34]:<34} {status:<9} {'; '.join(cells)}")
        if row["blocked_bots"]:
            print(tr("      CDN не пускает: {a0}", a0=", ".join(row["blocked_bots"])))
        if row["refused"]:
            print(tr("      401/403 ботам индекса в логах: {a0}", a0=row["refused"]))
        if not row["bots"] and row["bots_note"]:
            print(f"      {row['bots_note']}")
        if row["todo"] and row["status"] != GREEN:
            print(tr("      → {a0}", a0=row["todo"]))
        if row.get("webmaster") and row["status"] != GREEN:
            print(tr("      консоль вебмастера: {a0} — {a1} (её выгрузку indexgap пока не читает)",
                     a0=row["webmaster"]["title"], a1=row["webmaster"]["url"]))
    print(tr("  + есть, - нет, ? нет данных. Цвет — о доступе к индексу, а не о позициях "
             "и не о цитированиях."))
