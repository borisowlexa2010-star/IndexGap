# -*- coding: utf-8 -*-
"""
`indexgap ctr-gap`: где сниппет собирает меньше кликов, чем обычно на той же
позиции у этого же сайта.

Кривая CTR по позициям строится только из данных самого сайта: медиана CTR
строк в корзинах позиций 1, 2, 3, 4–5, 6–10. Чужих «средних по рынку» тут
нет — у навигационного бренда и у статьи-справочника кривые разные, и
сравнивать сайт можно только с ним самим.

Находки:
  * `ctr-below-curve` — показов не меньше порога, а CTR ниже медианы своей
    корзины. Недополученные клики — модель: показы × (медиана − CTR);
  * `aio-present` — у запроса в выдаче AI Overview (по выгрузке выдачи):
    низкий CTR там не обязательно вина сниппета, и такие строки в кривую
    не идут.

`--compare ДАТА` сравнивает два равных окна (по умолчанию 14 дней до и 14
дней с этой даты) и отказывается считать, если данных хватает не на оба
окна целиком: неравные окна сравнивают число дней, а не сниппет.

Пакет ничего не делает с самими кликами: только текст сниппета и его
соответствие запросу. Накрутка кликов — спам, и она не предлагается.
"""

from __future__ import annotations

import datetime
from urllib.parse import urljoin

from . import gsc
from .core import SourceError, url_key, write_dicts
from .i18n import N_, tr

# (подпись, нижняя граница включительно, верхняя не включительно).
# Позиция Search Console — средняя, дробная: 1,4 — это ещё первое место.
BUCKETS = (("1", 0.0, 1.5), ("2", 1.5, 2.5), ("3", 2.5, 3.5),
           ("4–5", 3.5, 5.5), ("6–10", 5.5, 10.5))
MIN_IMPRESSIONS = 100      # порог находки
MIN_ROWS = 5               # строк в корзине, чтобы медиана что-то значила
CURVE_MIN_IMPRESSIONS = 10  # строка с парой показов в кривую не идёт: её CTR — шум
WINDOW = 14
TOP = 20

LEVEL_TITLE = {
    gsc.PAIR: N_("запрос + страница"),
    gsc.QUERY: N_("запросы"),
    gsc.PAGE: N_("страницы"),
}


def bucket_of(position) -> str:
    if position is None:
        return ""
    for label, low, high in BUCKETS:
        if low <= position < high:
            return label
    return ""


# ── сведение строк ────────────────────────────────────────────────────────────

def _key(record: dict) -> tuple:
    level = record["level"]
    if level == gsc.PAIR:
        return (gsc.norm_query(record["query"]), url_key(record["page"]) or record["page"])
    if level == gsc.QUERY:
        return (gsc.norm_query(record["query"]),)
    if level == gsc.PAGE:
        return (url_key(record["page"]) or record["page"],)
    return ()


def aggregate(records: list, start=None, end=None) -> dict:
    """
    {уровень: {ключ: строка}}: строки одного запроса и страницы за разные дни
    складываются, позиция — средняя с весом показов, как её считает панель.
    """
    out = {}
    for r in records:
        if r["level"] == gsc.DATE:
            continue
        if start is not None and (r["date"] is None or not start <= r["date"] <= end):
            continue
        got = out.setdefault(r["level"], {}).setdefault(_key(r), {
            "level": r["level"], "query": r["query"], "page": r["page"],
            "clicks": 0, "impressions": 0, "weighted": 0.0, "aio": False})
        got["clicks"] += r["clicks"]
        got["impressions"] += r["impressions"]
        got["weighted"] += (r["position"] or 0) * r["impressions"]
        got["aio"] = got["aio"] or bool(r["aio"])
    for rows in out.values():
        for row in rows.values():
            imp = row["impressions"]
            row["position"] = round(row["weighted"] / imp, 1) if imp else None
            row["ctr"] = row["clicks"] / imp if imp else 0.0
            del row["weighted"]
    return out


def curve(rows: list, min_rows: int = MIN_ROWS) -> dict:
    """{корзина: {"median", "rows", "enough"}} — медиана CTR строк корзины."""
    import statistics
    by = {label: [] for label, _, _ in BUCKETS}
    for row in rows:
        label = bucket_of(row["position"])
        if label and row["impressions"] >= CURVE_MIN_IMPRESSIONS and not row["aio"]:
            by[label].append(row["ctr"])
    return {label: {"median": statistics.median(v) if v else None, "rows": len(v),
                    "enough": len(v) >= min_rows}
            for label, v in by.items()}


def _pct(value) -> str:
    return "—" if value is None else f"{value * 100:.1f}"


def _subject(row: dict) -> str:
    return row["page"] or f"«{row['query']}»"


def analyse(loaded: dict, min_impressions: int = MIN_IMPRESSIONS,
            min_rows: int = MIN_ROWS, pages: dict = None, site: str = "") -> dict:
    """
    Кривая и находки по каждому уровню, который есть в выгрузке.

    `pages` — {ключ адреса: страница сборки}: из неё берутся текущие title
    и description для ctr_targets.csv.
    """
    serp = loaded.get("serp") or {}
    levels = aggregate(loaded["records"])
    out = {"levels": [], "issues": [], "targets": [], "curve_ref": loaded.get("curve_ref") or [],
           "min_impressions": min_impressions, "min_rows": min_rows,
           "curve_min_impressions": CURVE_MIN_IMPRESSIONS}
    for level in (gsc.PAIR, gsc.QUERY, gsc.PAGE):
        rows = list((levels.get(level) or {}).values())
        if not rows:
            continue
        for row in rows:
            if row["query"] and serp.get(gsc.norm_query(row["query"])):
                row["aio"] = True
        shape = curve(rows, min_rows)
        found = 0
        for row in rows:
            label = bucket_of(row["position"])
            if not label or row["impressions"] < min_impressions:
                continue
            ref = shape[label]
            if not ref["enough"] or ref["median"] is None or row["ctr"] >= ref["median"]:
                continue
            lost = row["impressions"] * (ref["median"] - row["ctr"])
            page = None
            if row["page"] and pages:
                page = pages.get(url_key(urljoin(site or "", row["page"])))
            target = {
                "level": level, "url": row["page"], "query": row["query"],
                "title": getattr(page, "title", "") or "" if page else "",
                "description": getattr(page, "description", "") or "" if page else "",
                "in_build": bool(page) if row["page"] and pages else None,
                "position": row["position"], "bucket": label,
                "impressions": row["impressions"], "clicks": row["clicks"],
                "ctr": round(row["ctr"], 4), "bucket_median_ctr": round(ref["median"], 4),
                "gap_pp": round((ref["median"] - row["ctr"]) * 100, 1),
                "lost_clicks_model": round(lost), "aio_present": bool(row["aio"])}
            out["targets"].append(target)
            found += 1
            tail = tr(" по запросу «{a0}»", a0=row["query"]) if row["query"] else ""
            if row["aio"]:
                out["issues"].append(("info", _subject(row), "aio-present", tr(
                    "в выдаче{a0} есть AI Overview: CTR {a1}% на позиции {a2} ниже медианы "
                    "сайта для корзины {a3} ({a4}%), но ответ стоит над ссылками — низкий "
                    "CTR здесь не обязательно вина сниппета",
                    a0=tail, a1=_pct(row["ctr"]), a2=row["position"], a3=label,
                    a4=_pct(ref["median"]))))
            else:
                out["issues"].append(("warning", _subject(row), "ctr-below-curve", tr(
                    "CTR {a0}% на позиции {a1}{a2} ниже медианы сайта для корзины {a3} ({a4}%) "
                    "при {a5} показах; модель: около {a6} недополученных кликов за период",
                    a0=_pct(row["ctr"]), a1=row["position"], a2=tail, a3=label,
                    a4=_pct(ref["median"]), a5=row["impressions"], a6=round(lost))))
        out["levels"].append({"level": level, "rows": len(rows), "curve": shape,
                              "below": found})
    out["targets"].sort(key=lambda t: (-t["lost_clicks_model"], t["url"], t["query"]))
    order = {(_subject_t(t)): i for i, t in enumerate(out["targets"])}
    out["issues"].sort(key=lambda i: order.get(i[1], 0))
    return out


def _subject_t(target: dict) -> str:
    return target["url"] or f"«{target['query']}»"


# ── сравнение двух окон ───────────────────────────────────────────────────────

def _totals(rows) -> dict:
    clicks = sum(r["clicks"] for r in rows)
    imp = sum(r["impressions"] for r in rows)
    weighted = sum((r["position"] or 0) * r["impressions"] for r in rows if r["position"])
    with_pos = sum(r["impressions"] for r in rows if r["position"])
    return {"clicks": clicks, "impressions": imp, "ctr": clicks / imp if imp else None,
            "position": round(weighted / with_pos, 1) if with_pos else None}


def compare(records: list, when: datetime.date, window: int = WINDOW) -> dict:
    """
    До и после `when`: [when − window, when − 1] против [when, when + window − 1].

    Окна обязаны быть равными и покрытыми данными целиком. Иначе SourceError:
    сравнение 14 дней с 9 днями показывает разницу в числе дней.
    """
    if window < 1:
        raise SourceError(tr("--window должно быть не меньше 1 дня."))
    dated = [r for r in records if r["date"] is not None]
    if not dated:
        raise SourceError(tr("--compare: в выгрузке нет дат. Нужна выгрузка по дням: CSV "
                             "со столбцом date (date,page,query,clicks,impressions,ctr,position) "
                             "или Dates.csv из экспорта Search Console."))
    before = (when - datetime.timedelta(days=window), when - datetime.timedelta(days=1))
    after = (when, when + datetime.timedelta(days=window - 1))
    days = {r["date"] for r in dated}

    def covered(span):
        return sorted(d for d in days if span[0] <= d <= span[1])
    got_before, got_after = covered(before), covered(after)
    if len(got_before) != window or len(got_after) != window:
        raise SourceError(tr(
            "--compare {a0}: окна должны быть равными и полными — {a1} дней до "
            "({a2} … {a3}) и {a1} дней после ({a4} … {a5}). В выгрузке дней до: {a6}, "
            "после: {a7}; данные есть с {a8} по {a9}. Неравные окна сравнивают число "
            "дней, а не сниппет — выбери другую дату или --window, либо выгрузи "
            "недостающие дни.",
            a0=when.isoformat(), a1=window, a2=before[0].isoformat(), a3=before[1].isoformat(),
            a4=after[0].isoformat(), a5=after[1].isoformat(), a6=len(got_before),
            a7=len(got_after), a8=min(days).isoformat(), a9=max(days).isoformat()))

    site_rows = [r for r in dated if r["level"] == gsc.DATE]
    if site_rows:
        basis = gsc.DATE
    else:
        present = {r["level"] for r in dated}
        basis = next(lv for lv in (gsc.PAGE, gsc.QUERY, gsc.PAIR) if lv in present)
        site_rows = [r for r in dated if r["level"] == basis]

    def span_rows(span):
        return [r for r in site_rows if span[0] <= r["date"] <= span[1]]
    out = {"date": when.isoformat(), "window": window, "basis": basis,
           "before": dict(start=before[0].isoformat(), end=before[1].isoformat(),
                          **_totals(span_rows(before))),
           "after": dict(start=after[0].isoformat(), end=after[1].isoformat(),
                         **_totals(span_rows(after))),
           "changes": []}
    keyed = [r for r in dated if r["level"] != gsc.DATE]
    if keyed:
        b = aggregate(keyed, *before)
        a = aggregate(keyed, *after)
        level = next(lv for lv in (gsc.PAIR, gsc.PAGE, gsc.QUERY) if lv in b or lv in a)
        rows_b, rows_a = b.get(level) or {}, a.get(level) or {}
        for key in set(rows_b) | set(rows_a):
            x, y = rows_b.get(key), rows_a.get(key)
            ref = y or x
            out["changes"].append({
                "level": level, "url": ref["page"], "query": ref["query"],
                "before": {k: (x or {}).get(k) for k in ("clicks", "impressions", "ctr", "position")},
                "after": {k: (y or {}).get(k) for k in ("clicks", "impressions", "ctr", "position")},
                "clicks_delta": (y or {}).get("clicks", 0) - (x or {}).get("clicks", 0)})
        out["changes"].sort(key=lambda c: (-abs(c["clicks_delta"]), c["url"], c["query"]))
    return out


# ── вывод ─────────────────────────────────────────────────────────────────────

TARGET_FIELDS = ["url", "query", "title", "description", "position", "bucket", "impressions",
                 "clicks", "ctr", "bucket_median_ctr", "gap_pp", "lost_clicks_model",
                 "aio_present", "level"]


def write_targets(targets: list, path: str) -> None:
    write_dicts(path, TARGET_FIELDS,
                ({**t, "aio_present": "yes" if t["aio_present"] else ""} for t in targets))


def render(result: dict, loaded: dict, comparison: dict = None, limit: int = TOP) -> list:
    lines = []
    for table in loaded.get("tables") or ():
        what = ", ".join(tr(LEVEL_TITLE[lv]) if lv in LEVEL_TITLE else tr("итоги по дням")
                         for lv in table["levels"])
        extra = []
        if table["curve_ref"]:
            extra.append(tr("средний CTR Ahrefs по позициям"))
        if table["serp"]:
            extra.append(tr("признаки выдачи для {a0} запросов", a0=table["serp"]))
        if table["rows"] or extra:
            lines.append(tr("Прочитано: {a0} — {a1}", a0=table["name"],
                            a1="; ".join(([f"{what}: {table['rows']}"] if table["rows"] else [])
                                         + extra)))
    for note in loaded.get("notes") or ():
        lines.append(f"  ! {note}")

    if not result["levels"]:
        lines.append(tr("Строк с запросом или страницей, позицией и показами нет — кривую "
                        "строить не из чего."))
    for item in result["levels"]:
        lines.append("")
        lines.append(tr("Кривая CTR сайта — {a0}, строк: {a1} (медиана по корзине; в кривую "
                        "идут строки от {a2} показов, без строк с AI Overview)",
                        a0=tr(LEVEL_TITLE[item["level"]]), a1=item["rows"],
                        a2=result["curve_min_impressions"]))
        for label, _low, _high in BUCKETS:
            c = item["curve"][label]
            if not c["rows"]:
                lines.append(tr("  позиция {a0:<5} нет строк", a0=label))
            elif not c["enough"]:
                lines.append(tr("  позиция {a0:<5} медиана {a1}% — строк {a2}, меньше {a3}: "
                                "мало данных, находок в корзине нет",
                                a0=label, a1=_pct(c["median"]), a2=c["rows"],
                                a3=result["min_rows"]))
            else:
                lines.append(tr("  позиция {a0:<5} медиана {a1}%  (строк {a2})",
                                a0=label, a1=_pct(c["median"]), a2=c["rows"]))
    if result["curve_ref"]:
        ref = sorted(result["curve_ref"], key=lambda r: r["position"])[:10]
        lines.append(tr("\nДля сравнения — средний CTR из Ahrefs gsc-ctr-by-position (среднее, "
                        "а не медиана; в находках не используется): {a0}",
                        a0=", ".join(f"{int(r['position'])} — {_pct(r['ctr'])}%" for r in ref)))

    issues = result["issues"]
    lines.append("")
    if not issues:
        lines.append(tr("Строк ниже кривой при пороге {a0} показов нет.",
                        a0=result["min_impressions"]))
    else:
        lost = sum(t["lost_clicks_model"] for t in result["targets"] if not t["aio_present"])
        lines.append(tr("Ниже кривой своего сайта: {a0} (порог {a1} показов). Недополученные "
                        "клики — модель «показы × (медиана − CTR)», а не прогноз: около {a2}.",
                        a0=len(issues), a1=result["min_impressions"], a2=lost))
        for level, subject, code, message in issues[:limit]:
            lines.append(f"  [{code}] {subject}: {message}")
        if len(issues) > limit:
            lines.append(tr("  … и ещё {a0} — все в ctr_targets.csv", a0=len(issues) - limit))
        missing = [t for t in result["targets"] if t["in_build"] is False]
        if missing:
            lines.append(tr("  {a0} адресов из выгрузки нет в сборке — их title и description "
                            "в ctr_targets.csv пустые.", a0=len(missing)))
        lines.append(tr("  Чинится сниппет: title и description, которые отвечают на запрос. "
                        "Накрутка кликов — спам по правилам поисковиков; пакет её не предлагает."))

    if comparison:
        lines.append("")
        lines.append(tr("Сравнение до и после {a0}: два окна по {a1} дней",
                        a0=comparison["date"], a1=comparison["window"]))
        for name, title in (("before", tr("до")), ("after", tr("после"))):
            w = comparison[name]
            lines.append(tr("  {a0:<6} {a1} … {a2}: клики {a3}, показы {a4}, CTR {a5}%, позиция {a6}",
                            a0=title, a1=w["start"], a2=w["end"], a3=w["clicks"],
                            a4=w["impressions"], a5=_pct(w["ctr"]),
                            a6=w["position"] if w["position"] is not None else "—"))
        moved = [c for c in comparison["changes"] if c["clicks_delta"]]
        if moved:
            lines.append(tr("  Больше всего изменились клики:"))
            for c in moved[:10]:
                subject = c["url"] or f"«{c['query']}»"
                if c["url"] and c["query"]:
                    subject += f" «{c['query']}»"
                lines.append(tr("    {a0:+d}  {a1}: CTR {a2}% → {a3}%",
                                a0=c["clicks_delta"], a1=subject, a2=_pct(c["before"]["ctr"]),
                                a3=_pct(c["after"]["ctr"])))
        lines.append(tr("  Свежие два-три дня Search Console ещё досчитывает: окно после, "
                        "которое кончается вчера, занижено."))
    return lines
