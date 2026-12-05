# -*- coding: utf-8 -*-
"""
Рынки проекта: какие поисковики там живут и какие консоли без них слепы.

Пакет по привычке смотрит на сайт глазами Google. Для сайта, который
работает на Россию, это меньше трети поиска, в Казахстане — без четверти
трети уходит Яндексу, в Китае Google нет вовсе. Карта рынков отвечает на два
вопроса до любых проверок: каких консолей у проекта не может не быть и какие
выгрузки должны лежать в прогоне doctor.

Доли — `indexgap/data/markets.json` (StatCounter, месяц у каждой страны).
Это справка о том, где ищут люди, а не обещание трафика: доля Яндекса в
стране ничего не говорит о позициях конкретного сайта.

Поисковики считаются по индексам: Yahoo и DuckDuckGo показывают выдачу из
индекса Bing, поэтому в США консоль Bing нужна не ради 9,6% Bing, а ради
суммы всех троих.
"""

from __future__ import annotations

from . import refdata
from .core import SourceError
from .i18n import get_lang, tr

DATA_FILE = "markets.json"

# Индекс, ради которого блок doctor и называется «Не-Google слой».
GOOGLE = "google"
# Выгрузка Bing AI Performance (цитирования Copilot) — из той же консоли.
CONSOLE_ALIASES = {"copilot": "bing"}


def data() -> dict:
    return refdata.load(DATA_FILE)


def threshold() -> float:
    return float(data().get("threshold") or 10)


def known() -> list:
    return sorted(data()["countries"])


def _aliases() -> dict:
    out = {}
    for code, country in data()["countries"].items():
        out[code] = code
        for alias in country.get("aliases") or ():
            out[str(alias).upper()] = code
    return out


def groups_map() -> dict:
    """Группы рынков из данных: `ARAB` — все арабоязычные страны карты, `GCC` — Залив."""
    countries = data()["countries"]
    return {str(name).upper(): [c for c in members if c in countries]
            for name, members in (data().get("groups") or {}).items()}


def parse(value) -> tuple:
    """
    Коды стран из `--countries RU,KZ` или из `"markets"` в indexgap.json.

    Возвращает (известные по порядку, без повторов; незнакомые как есть).
    Строка разбирается по запятым, список — поэлементно.
    """
    if value is None:
        return [], []
    if isinstance(value, str):
        items = value.split(",")
    elif isinstance(value, (list, tuple)):
        items = []
        for item in value:
            if not isinstance(item, str):
                raise SourceError(tr("markets в indexgap.json — список кодов стран "
                                     "(\"RU\", \"KZ\"), а там {a0}", a0=repr(item)[:40]))
            items.extend(item.split(","))
    else:
        raise SourceError(tr("markets в indexgap.json — список кодов стран "
                             "(\"RU\", \"KZ\"), а там {a0}", a0=repr(value)[:40]))
    aliases = _aliases()
    groups = groups_map()
    good, bad = [], []
    for item in items:
        code = item.strip().upper()
        if not code:
            continue
        if code in groups:
            # Группа рынков (`ARAB`, `GCC`) — все её страны по порядку.
            for member in groups[code]:
                if member not in good:
                    good.append(member)
            continue
        if code in aliases:
            if aliases[code] not in good:
                good.append(aliases[code])
        elif code not in bad:
            bad.append(code)
    return good, bad


def unknown_note(bad: list) -> str:
    return tr("рынков {a0} в карте нет — известны: {a1}",
              a0=", ".join(bad), a1=", ".join(known() + sorted(groups_map())))


def _share(value) -> tuple:
    """(доля для порога, подпись) — диапазон хранится нижней границей."""
    if isinstance(value, dict):
        share = float(value.get("share") or 0)
        label = str(value.get("range") or fmt(share))
        return share, label
    share = float(value or 0)
    return share, fmt(share)


def fmt(value: float) -> str:
    """69.58 → «69,58» по-русски и «69.58» по-английски, без лишних нулей."""
    text = f"{float(value):.2f}".rstrip("0").rstrip(".")
    return text.replace(".", ",") if get_lang() == "ru" else text


def _label(text: str) -> str:
    return text.replace(".", ",") if get_lang() == "ru" else text


def engine_title(engine: str) -> str:
    info = data()["engines"].get(engine) or {}
    return refdata.text(info.get("title")) or engine


def index_of(engine: str) -> str:
    return (data()["engines"].get(engine) or {}).get("index") or engine


def index_info(index: str) -> dict:
    """Название и консоль индекса — из единого реестра `engines_map.json`."""
    from . import engines_map
    return engines_map.index_info(index)


def country(code: str) -> dict:
    """Рынок: название, дата, поисковики с долями, суммы по индексам."""
    raw = data()["countries"][code]
    engines = []
    for engine, value in raw["engines"].items():
        share, label = _share(value)
        engines.append({"engine": engine, "title": engine_title(engine),
                        "index": index_of(engine), "share": share,
                        "label": _label(label)})
    engines.sort(key=lambda e: -e["share"])
    indexes = {}
    for e in engines:
        slot = indexes.setdefault(e["index"], {"index": e["index"], "share": 0.0,
                                               "engines": []})
        slot["share"] = round(slot["share"] + e["share"], 2)
        slot["engines"].append(e["title"])
        # Один поисковик на индексе — его подпись («47–51»), иначе сумма.
        slot["label"] = (e["label"] if len(slot["engines"]) == 1
                         else _label(fmt(slot["share"])))
    return {"code": code, "name": refdata.text(raw.get("name")) or code,
            "date": raw.get("date") or data().get("date", ""),
            "approx": bool(raw.get("approx")), "note": refdata.text(raw.get("note")),
            "source": raw.get("source") or data().get("source", ""),
            "engines": engines,
            "indexes": sorted(indexes.values(), key=lambda i: -i["share"])}


def consoles(codes: list) -> list:
    """
    Консоли для набора рынков: обязательна ли (у индекса доля от порога хотя
    бы на одном рынке) и на каких рынках сколько весит. Индексы без своей
    консоли (Mail.ru) не перечисляются: подключать там нечего.
    """
    limit = threshold()
    out = {}
    for code in codes:
        for slot in country(code)["indexes"]:
            info = index_info(slot["index"])
            if not info.get("console"):
                continue
            row = out.setdefault(slot["index"], {
                "index": slot["index"], "title": info["title"], "console": info["console"],
                "url": info.get("url") or "", "export": info.get("export") or "",
                "required": False, "markets": []})
            row["markets"].append({"code": code, "share": slot["share"],
                                   "label": slot["label"], "engines": slot["engines"]})
            if slot["share"] >= limit:
                row["required"] = True
    order = {GOOGLE: 0}
    return sorted(out.values(), key=lambda r: (not r["required"],
                                                order.get(r["index"], 1),
                                                -max(m["share"] for m in r["markets"])))


def surfaces() -> list:
    """
    Таблица «поверхность → индекс», сгруппированная по индексу. Источник —
    интерфейсы из `engines_map.json`; интерфейс с неизвестным индексом
    (`"index": null`) сюда не попадает: сказать о нём нечего.
    """
    from . import engines_map
    groups = {}
    for row in engines_map.interfaces():
        if not row["index"]:
            continue
        groups.setdefault(row["index"], []).append(
            {"surface": row["interface"], "partial": row["partial"], "note": row["note"]})
    return [{"index": index, "title": index_info(index)["title"], "surfaces": items}
            for index, items in groups.items()]


def connected(by_engine=None, cited=None) -> set:
    """Индексы, по которым в прогоне есть выгрузка консоли."""
    names = {str(n).lower() for n in (by_engine or {})}
    names |= {str(n).lower() for n in (cited or {})}
    return {CONSOLE_ALIASES.get(n, n) for n in names}


def layer(codes: list, by_engine=None, cited=None) -> dict:
    """
    Блок «Не-Google слой» для doctor и находки `market-engine-missing`.

    Находка — на каждый рынок и индекс с долей от порога, по которому в
    прогоне нет выгрузки. Google в блок не входит (он и так в каждой воронке),
    но его отсутствие тоже находка: рынок без данных главного поисковика.
    """
    have = connected(by_engine, cited)
    rows = consoles(codes)
    for row in rows:
        row["connected"] = row["index"] in have
    issues = []
    for row in rows:
        if row["connected"]:
            continue
        for m in row["markets"]:
            if m["share"] < threshold():
                continue
            issues.append(("warning", "indexgap.json", "market-engine-missing",
                           tr("рынок {a0}: на индекс {a1} приходится {a2}% поиска, а выгрузки "
                              "консоли «{a3}» в прогоне нет — добавь --indexed {a4}=файл",
                              a0=m["code"], a1=row["title"], a2=m["label"],
                              a3=row["console"], a4=row["export"] or row["index"])))
    return {"markets": list(codes), "threshold": threshold(),
            "consoles": [r for r in rows if r["index"] != GOOGLE],
            "google": next((r for r in rows if r["index"] == GOOGLE), None),
            "issues": issues}


def print_layer(result: dict) -> None:
    """Печать блока doctor. Без рынков в indexgap.json ничего не печатается."""
    if not result or not result.get("markets"):
        return
    print(tr("\nНе-Google слой (рынки {a0}):", a0=", ".join(result["markets"])))
    if not result["consoles"]:
        print(tr("  на этих рынках других поисковиков с отдельной консолью нет"))
    for row in result["consoles"]:
        where = ", ".join(f"{m['code']} {m['label']}%" for m in row["markets"])
        if row["connected"]:
            state = tr("выгрузка есть")
        elif row["required"]:
            state = tr("выгрузки нет — консоль обязательна")
        else:
            state = tr("выгрузки нет, по желанию")
        mark = "!" if row["required"] and not row["connected"] else " "
        print(f"{mark} {row['console']:<32} {state} ({where})")
    google = result.get("google")
    if google and not google["connected"] and google["required"]:
        print(tr("! {a0}: выгрузки нет, а это главный поисковик рынков проекта",
                 a0=google["console"]))
    print(tr("  Подключено — значит, в прогоне есть выгрузка --indexed этой консоли. "
             "Какие консоли нужны рынкам, печатает `indexgap markets`."))
