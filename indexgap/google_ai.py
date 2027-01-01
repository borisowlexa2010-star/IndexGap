# -*- coding: utf-8 -*-
"""
`indexgap google-ai`: отчёт Search Console по генеративному ИИ — какие страницы
Google показывает в AI Overviews и AI Mode, а какие нет.

Вход — обычная выгрузка отчёта (кнопка «Экспорт», zip, xlsx или CSV) или ответ
Search Analytics API со `scope: "generativeAi"`. Запросов и позиций Google в
этом отчёте не даёт, поэтому `ctr-gap` его не читает: считать кривую CTR не по
чему. Сеть не нужна, токен тоже.

Что получается:
  * `shown` — страницы с показами в ответах ИИ;
  * `no_clicks` — показов не меньше порога, а кликов нет;
  * `not_shown` — страница есть в поиске (выгрузка «Эффективность → Страницы»
    или список проиндексированных), а в отчёте по ИИ её нет.

Чего команда не утверждает. Отчёт в интерфейсе отдаёт не больше 1000 строк:
если выгрузка упёрлась в предел, отсутствие страницы в ней ничего не
доказывает, и список `not_shown` помечен. Значения «~» и «-» Google пишет в
файл нулями, так что ноль кликов может означать «данных нет». И ни показ, ни
его отсутствие не говорят, почему так вышло.
"""

from __future__ import annotations

from collections import defaultdict

from . import gsc
from .core import SourceError, url_key, write_dicts
from .i18n import tr

REPORT_URL = "https://search.google.com/search-console/performance/search-analytics/ai"
CONTROL_URL = "https://search.google.com/search-console/settings/search-gen-ai"

# Предел строк таблицы в интерфейсе Search Console и, значит, в его экспорте.
ROW_LIMIT = 1000
MIN_IMPRESSIONS = 100
TOP = 20

CSV_FIELDS = ("url", "state", "ai_impressions", "ai_clicks", "ai_ctr",
              "search_impressions", "search_clicks")


# ── чтение ────────────────────────────────────────────────────────────────────

def _first_address(value) -> str:
    """Адрес из ячейки. У ответа API с несколькими измерениями ключи склеены пробелом."""
    for part in str(value or "").split():
        if part.startswith(("http://", "https://", "/")):
            return part
    return ""


def _read(path: str) -> dict:
    """
    Одна выгрузка → {"pages": {ключ: строка}, "days": {дата: [клики, показы]},
    "rows", "clicks", "position", "query"}.

    Таблицы стран и устройств из архива молча пропускаются: в них нет адресов.
    """
    d = gsc._doctor()
    out = {"pages": {}, "days": {}, "rows": 0, "clicks": False, "position": False,
           "query": False, "headers": []}
    for _name, rows in gsc.read_tables(path):
        if not rows:
            continue
        out["headers"].append([str(c) for c in rows[0][:8]])
        col = gsc.columns(rows)
        out["position"] = out["position"] or col["position"] >= 0
        out["query"] = out["query"] or col["query"] >= 0
        if col["impressions"] < 0:
            continue

        def cell(row, key):
            i = col[key]
            return row[i] if 0 <= i < len(row) else ""

        def count(row, key):
            return max(0, int(d._number(cell(row, key), integer=True)))
        if col["page"] >= 0:
            out["clicks"] = out["clicks"] or col["clicks"] >= 0
            for row in rows[1:]:
                url = _first_address(cell(row, "page"))
                if not url:
                    continue
                out["rows"] += 1
                got = out["pages"].setdefault(url_key(url) or url,
                                              {"url": url, "clicks": 0, "impressions": 0})
                got["clicks"] += count(row, "clicks")
                got["impressions"] += count(row, "impressions")
        elif col["date"] >= 0 and col["query"] < 0:
            out["clicks"] = out["clicks"] or col["clicks"] >= 0
            for row in rows[1:]:
                day = gsc._date(cell(row, "date"))
                if day is not None:
                    got = out["days"].setdefault(day, [0, 0])
                    got[0] += count(row, "clicks")
                    got[1] += count(row, "impressions")
    return out


def _merge(paths: list, site: str) -> dict:
    """Несколько выгрузок одного отчёта (разделы сайта, периоды) — в одну."""
    from urllib.parse import urljoin
    out = {"pages": {}, "days": {}, "rows": 0, "truncated": False, "clicks": False,
           "position": False, "query": False, "headers": []}
    for path in paths:
        got = _read(path)
        for row in got["pages"].values():
            url = urljoin(site, row["url"]) if site else row["url"]
            mine = out["pages"].setdefault(url_key(url) or url,
                                           {"url": url, "clicks": 0, "impressions": 0})
            mine["clicks"] += row["clicks"]
            mine["impressions"] += row["impressions"]
        for day, (clicks, shown) in got["days"].items():
            mine = out["days"].setdefault(day, [0, 0])
            mine[0] += clicks
            mine[1] += shown
        out["rows"] += got["rows"]
        # Ровно 1000 строк — предел интерфейса и rowLimit API по умолчанию.
        out["truncated"] = out["truncated"] or got["rows"] == ROW_LIMIT
        for key in ("clicks", "position", "query"):
            out[key] = out[key] or got[key]
        out["headers"] += got["headers"]
    return out


def load_report(paths: list, site: str = "") -> dict:
    """
    Выгрузка отчёта по генеративному ИИ. Обычный отчёт «Эффективность» вместо
    него — ошибка, а не странный результат: в нём есть запросы и позиция,
    которых в отчёте по ИИ не бывает.
    """
    got = _merge(paths, site)
    if got["position"] or got["query"]:
        raise SourceError(tr(
            "{a0}: это обычный отчёт «Эффективность» — в нём есть запросы или позиция, а в "
            "отчёте по генеративному ИИ Google их не даёт. Нужная выгрузка: {a1} → «Экспорт». "
            "Обычный отчёт передай через --search-performance.",
            a0=", ".join(str(p) for p in paths), a1=REPORT_URL))
    if not got["pages"] and not got["days"]:
        raise SourceError(tr(
            "{a0}: не нашёл ни страниц, ни дат с показами. Заголовки: {a1}\n    Нужна выгрузка "
            "отчёта по генеративному ИИ: {a2} → «Экспорт».",
            a0=", ".join(str(p) for p in paths),
            a1="; ".join(", ".join(h) for h in got["headers"][:3]) or "—", a2=REPORT_URL))
    return got


# ── анализ ────────────────────────────────────────────────────────────────────

def _period(days: dict) -> list:
    return [min(days).isoformat(), max(days).isoformat()] if days else []


def _ctr(clicks: int, shown: int):
    return round(clicks / shown, 4) if shown else None


def analyse(report: dict, performance: dict = None, indexed: dict = None,
            min_impressions: int = MIN_IMPRESSIONS) -> dict:
    """
    `performance` — то же чтение обычной выгрузки «Страницы»; `indexed` —
    {ключ: адрес} проиндексированных. Хотя бы одно из двух нужно, чтобы
    говорить о страницах, которых в ответах ИИ нет.
    """
    notes = []
    ai = report["pages"]
    search = (performance or {}).get("pages") or {}
    indexed = indexed or {}

    shown = []
    for key, row in ai.items():
        base = search.get(key)
        shown.append({"url": row["url"], "ai_impressions": row["impressions"],
                      "ai_clicks": row["clicks"] if report["clicks"] else None,
                      "ai_ctr": (_ctr(row["clicks"], row["impressions"])
                                 if report["clicks"] else None),
                      "search_impressions": base["impressions"] if base else None,
                      "search_clicks": base["clicks"] if base else None})
    shown.sort(key=lambda r: (-r["ai_impressions"], r["url"]))

    no_clicks = None
    if report["clicks"]:
        no_clicks = [r for r in shown
                     if r["ai_impressions"] >= min_impressions and not r["ai_clicks"]]
    elif ai:
        notes.append(tr("в выгрузке нет кликов — Google показывает их в этом отчёте с "
                        "1 декабря 2026; выгрузи отчёт заново с включённым показателем «Клики»"))

    not_shown = None
    if (search or indexed) and ai:
        not_shown, below = [], 0
        for key in set(search) | set(indexed):
            if key in ai:
                continue
            row = search.get(key)
            # Без выгрузки показов порог не к чему применять: остаётся список
            # проиндексированных. С ней страница ниже порога — не находка.
            if search and (row is None or row["impressions"] < min_impressions):
                below += 1
                continue
            not_shown.append({"url": row["url"] if row else indexed[key],
                              "search_impressions": row["impressions"] if row else None,
                              "search_clicks": row["clicks"] if row else None,
                              "indexed": (key in indexed) if indexed else None})
        not_shown.sort(key=lambda r: (-(r["search_impressions"] or 0), r["url"]))
        if below:
            notes.append(tr("ещё {a0} страниц нет в ответах ИИ, но и в обычном поиске у них "
                            "меньше {a1} показов — начинать с них не стоит",
                            a0=below, a1=min_impressions))

    if report["truncated"]:
        notes.append(tr("в выгрузке ровно {a0} строк — это предел Search Console. Страницы, "
                        "которой в ней нет, может не быть только из-за предела: выгрузи отчёт "
                        "по разделам сайта (фильтр «Страница») и передай все файлы сразу",
                        a0=ROW_LIMIT))
    if performance and performance["truncated"]:
        notes.append(tr("в обычной выгрузке ровно {a0} строк — предел Search Console; "
                        "остальные страницы сайта здесь не проверены", a0=ROW_LIMIT))
    if not ai and report["days"]:
        notes.append(tr("в выгрузке нет таблицы страниц — выгрузи отчёт целиком (zip или "
                        "xlsx), а не один график"))
    mine, theirs = _period(report["days"]), _period((performance or {}).get("days") or {})
    if mine and theirs and mine != theirs:
        notes.append(tr("периоды выгрузок разные: ответы ИИ {a0} … {a1}, обычный поиск "
                        "{a2} … {a3} — для честного сравнения выгрузи один и тот же",
                        a0=mine[0], a1=mine[1], a2=theirs[0], a3=theirs[1]))

    # Итог — по дням, как на графике Search Console: в таблице страниц один
    # показ ответа с двумя ссылками на сайт посчитан дважды.
    days = list(report["days"].values())
    rows = days or [(r["clicks"], r["impressions"]) for r in ai.values()]
    clicks, impressions = sum(r[0] for r in rows), sum(r[1] for r in rows)
    return {
        "pages_shown": len(ai),
        "impressions": impressions,
        "clicks": clicks if report["clicks"] else None,
        "ctr": _ctr(clicks, impressions) if report["clicks"] else None,
        "totals_from": "dates" if days else "pages",
        "period": mine,
        "truncated": report["truncated"],
        "min_impressions": min_impressions,
        "compared_with": [name for name, given in (("search_performance", search),
                                                   ("indexed", indexed)) if given],
        "shown": shown,
        "no_clicks": no_clicks,
        "not_shown": not_shown,
        "sections": _sections(shown, not_shown),
        "control_url": CONTROL_URL,
        "notes": notes,
    }


def _sections(shown: list, not_shown) -> list:
    """Доля страниц раздела в ответах ИИ: при тысячах страниц виден раздел, а не адрес."""
    if not_shown is None:
        return []
    from .timeline import _section
    table = defaultdict(lambda: [0, 0])
    for index, rows in enumerate((shown, not_shown)):
        for row in rows:
            table[_section(row["url"])][index] += 1
    return [{"section": name, "shown": yes, "not_shown": no, "share": round(yes / (yes + no), 3)}
            for name, (yes, no) in sorted(table.items(), key=lambda kv: (-kv[1][1], kv[0]))]


# ── вывод ─────────────────────────────────────────────────────────────────────

def _pct(value) -> str:
    return "—" if value is None else f"{value * 100:.1f}%"


def render(result: dict, top: int = TOP) -> list:
    lines = [tr("Ответы ИИ в Google Поиске (AI Overviews и AI Mode): страниц с показами {a0}, "
                "показов {a1}, кликов {a2}, CTR {a3}",
                a0=result["pages_shown"], a1=result["impressions"],
                a2="—" if result["clicks"] is None else result["clicks"],
                a3=_pct(result["ctr"]))]
    if result["period"]:
        lines.append(tr("Период: {a0} … {a1}", a0=result["period"][0], a1=result["period"][1]))
    lines += [f"  ! {note}" for note in result["notes"]]

    def block(title, rows, text):
        lines.extend(["", title])
        lines.extend("  " + text(r) for r in rows[:top])
        if len(rows) > top:
            lines.append(tr("  … и ещё {a0}", a0=len(rows) - top))

    if not result["impressions"]:
        lines += ["", tr("Показов в ответах ИИ нет. Причин обычно две: их слишком мало или сайт "
                         "исключён из функций генеративного ИИ — проверь {a0}",
                         a0=CONTROL_URL)]
    if result["shown"]:
        block(tr("Чаще всего в ответах ИИ:"), result["shown"],
              lambda r: tr("{a0} — показов {a1}, кликов {a2}", a0=r["url"],
                           a1=r["ai_impressions"],
                           a2="—" if r["ai_clicks"] is None else r["ai_clicks"]))
    if result["no_clicks"]:
        block(tr("Показываются в ответах ИИ, но без кликов (показов от {a0}): {a1}",
                 a0=result["min_impressions"], a1=len(result["no_clicks"])),
              result["no_clicks"],
              lambda r: tr("{a0} — показов {a1}", a0=r["url"], a1=r["ai_impressions"]))
        lines.append(tr("  Ответ уже дан в выдаче. Дай на странице то, чего в нём нет: расчёт, "
                        "таблицу, форму, условия для своего случая. Ноль кликов в выгрузке "
                        "бывает и тогда, когда Google не раскрывает число."))
    if result["not_shown"]:
        title = (tr("Нет в выгрузке отчёта по ИИ (она обрезана, это ещё не отсутствие): {a0}",
                    a0=len(result["not_shown"])) if result["truncated"]
                 else tr("Есть в поиске, но не показываются в ответах ИИ: {a0}",
                         a0=len(result["not_shown"])))
        block(title, result["not_shown"],
              lambda r: r["url"] if r["search_impressions"] is None else
              tr("{a0} — показов в обычном поиске {a1}", a0=r["url"],
                 a1=r["search_impressions"]))
        lines.append(tr("  Проверь на них прямой ответ в начале и факты текстом "
                        "(`indexgap check`), а также nosnippet и max-snippet: они закрывают "
                        "текст страницы для ответов ИИ."))
        worst = [s for s in result["sections"] if s["not_shown"]]
        if len(result["sections"]) > 1 and worst:
            lines += ["", tr("По разделам (в ответах ИИ / нет):")]
            lines += [f"  {s['section']}  {s['shown']} / {s['not_shown']}" for s in worst[:top]]
    elif result["not_shown"] is None and result["shown"]:
        lines += ["", tr("Чтобы увидеть страницы, которых в ответах ИИ нет, добавь "
                         "--search-performance с обычной выгрузкой «Эффективность» за тот же "
                         "период или --indexed со списком проиндексированных страниц.")]
    lines += ["", tr("Запросов и позиций Google в этом отчёте не даёт; приложение Gemini в него "
                     "не входит.")]
    return lines


def write_csv(result: dict, path: str) -> None:
    """Все страницы с состоянием: shown, no_clicks, not_shown."""
    silent = {r["url"] for r in result["no_clicks"] or ()}
    rows = [{**r, "state": "no_clicks" if r["url"] in silent else "shown"}
            for r in result["shown"]]
    rows += [{"url": r["url"], "state": "not_in_export" if result["truncated"] else "not_shown",
              "ai_impressions": "", "ai_clicks": "", "ai_ctr": "",
              "search_impressions": r["search_impressions"],
              "search_clicks": r["search_clicks"]} for r in result["not_shown"] or ()]
    write_dicts(path, CSV_FIELDS, ({k: "" if r.get(k) is None else r[k] for k in CSV_FIELDS}
                                   for r in rows))


def run(exports: list, performance: list = None, indexed: list = None, site: str = "",
        min_impressions: int = MIN_IMPRESSIONS) -> dict:
    """Прочитать выгрузки и посчитать — всё, что делает команда до вывода."""
    from . import doctor, sources
    report = load_report(list(exports), site)
    base = None
    if performance:
        base = _merge(list(performance), site)
        if not base["pages"]:
            raise SourceError(tr(
                "--search-performance {a0}: не нашёл столбец страниц с показами. Нужна выгрузка "
                "«Эффективность → Страницы».", a0=", ".join(str(p) for p in performance)))
    known = {}
    for spec in indexed or ():
        path = sources.parse_spec(spec)[1]
        for url in doctor.read_indexed(path, site, index_status=True)["urls"]:
            known.setdefault(url_key(url) or url, url)
    return analyse(report, base, known, min_impressions)
