# -*- coding: utf-8 -*-
"""
Разбор ответов ИИ: кто назван, кого рекомендуют, кого цитируют.

Три разные вещи, и их нельзя складывать в одну «видимость»:

  * упоминание — ответ называет бренд (это может быть и «лучше не берите»);
  * рекомендация — ответ предлагает бренд этому покупателю как хороший выбор;
  * цитирование — ответ ссылается на сайт бренда как на источник.

Имя находит скрипт; отличить рекомендацию от предупреждения он не может.
Поэтому список `recommended` (бренды, которые ответ рекомендует, по порядку)
и метку `loss` (почему вопрос проигран) заполняет агент или человек, прочитав
ответ, — и повторный разбор их сохраняет. Все цифры рекомендаций считаются
только по заполненным спискам и только по вопросам без бренда (`branded=0`).

Каждая доля хранится парой [сколько, из скольких]: доля без размера выборки
не значит ничего, а «1 из 3» и «10 из 30» — разные утверждения.
"""

from __future__ import annotations

import os
import re
from collections import Counter

from .core import SENTENCE_STOPS, WIDE_STOPS, SourceError
from .i18n import tr
from . import prompts as P

SCHEMA = "indexgap.aeo-answers/v1"
LOSS = ("open-ground", "not-in-running", "cited-not-picked", "named-not-picked", "wrong-facts")
URL_RE = re.compile(r"https?://[^\s)\]>\"'<`]+")
# Подпись источника в тексте: «(gatehouse.example)», «[docs.keystone.example/start]».
LABEL_RE = re.compile(r"[(\[]\s*((?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,})"
                      r"(?:/[^\s)\]]*)?\s*[)\]]", re.I)
# Конец предложения в любой письменности (`core.SENTENCE_STOPS`): ответ на
# хинди кончается «।», на урду — «۔», на амхарском — «።».
SENTENCE_END = re.compile(f"(?<=[{re.escape(SENTENCE_STOPS)}])\\s+|(?<=[{WIDE_STOPS}])|\\n")
# Сдвиг доли считается заметным при p ≤ этого — как и у замера через API.
NOTABLE_P = 0.1
MIN_UNTRACKED = 2


def _blank(match) -> str:
    return " " * len(match.group(0))


def prose_of(text: str) -> tuple:
    """(текст без адресов и подписей источников, подписи): имя в адресе — не упоминание."""
    prose = URL_RE.sub(_blank, text or "")
    labels = [m.group(1) for m in LABEL_RE.finditer(prose)]
    return LABEL_RE.sub(_blank, prose), labels


def sentence_at(text: str, pos: int) -> str:
    start = 0
    for m in SENTENCE_END.finditer(text):
        if m.end() <= pos:
            start = m.end()
        elif m.start() >= pos:
            return text[start:m.start()]
    return text[start:]


def sentences(text: str) -> list:
    """[(начало, предложение)] в порядке текста."""
    out, start = [], 0
    for m in SENTENCE_END.finditer(text):
        if m.start() > start:
            out.append((start, text[start:m.start()]))
        start = m.end()
    if start < len(text):
        out.append((start, text[start:]))
    return [(s, t) for s, t in out if t.strip()]


def _confusable(brand: dict) -> list:
    terms = []
    for entry in brand.get("not_confused_with") or ():
        terms += [entry.get("name") or "", entry.get("domain") or ""] + list(entry.get("terms") or ())
    return [t.strip().lower() for t in terms if t and t.strip()]


class Matcher:
    """Поиск отслеживаемых брендов в тексте ответа."""

    def __init__(self, brand: dict):
        self.brand = brand
        self.me = brand["brand"]
        self.tracked = P.tracked(brand)
        self.patterns = {name: [P.name_pattern(n) for n in [name] + meta["aliases"] if n]
                         for name, meta in self.tracked.items()}
        self.confused = _confusable(brand)
        self.canonical = P.canonical_names(brand)

    def named(self, prose: str) -> tuple:
        """(бренды в порядке первого упоминания, пропущенные предложения о тёзке)."""
        firsts, skipped = {}, []
        for name, patterns in self.patterns.items():
            hits = []
            for pattern in patterns:
                for m in pattern.finditer(prose):
                    if name == self.me and self.confused:
                        sentence = sentence_at(prose, m.start())
                        if any(t in sentence.lower() for t in self.confused):
                            note = sentence.strip()[:160]
                            if note not in skipped:
                                skipped.append(note)
                            continue
                    hits.append(m.start())
            if hits:
                firsts[name] = min(hits)
        return sorted(firsts, key=firsts.get), skipped

    def names_in(self, text: str) -> list:
        return [name for name, patterns in self.patterns.items()
                if any(p.search(text) for p in patterns)]

    def owner(self, hostname: str) -> str:
        for name, meta in self.tracked.items():
            if P.owned(hostname, meta["domain"]):
                return name
        return ""

    def match(self, value) -> str:
        return self.canonical.get(str(value).strip().lower(), "")


def _key(answer: dict) -> tuple:
    return (answer.get("collected_via"), answer.get("engine"), answer.get("id"),
            int(answer.get("sample") or 1))


def attach_prompts(raw: list, prompts: dict) -> tuple:
    """Привязывает ответы к вопросам набора: по id, иначе по тексту вопроса."""
    rows = prompts["rows"] if prompts else []
    by_id = {r["id"]: r for r in rows}
    by_text = {P.prompt_key(r["prompt"]): r for r in rows}
    out, unmatched = [], []
    for answer in raw:
        row = by_id.get(answer.get("id") or "") or by_text.get(P.prompt_key(answer.get("prompt")))
        if row is None:
            unmatched.append(answer)
            continue
        answer = dict(answer, id=row["id"], prompt=row["prompt"], words=row["words"],
                      type=row["type"], persona=row["persona"], country=row["country"],
                      branded=row["branded"])
        out.append(answer)
    return out, unmatched


def score_answer(answer: dict, m: Matcher) -> dict:
    """Один ответ: названные бренды, источники и то, что заполнено руками."""
    text = answer.get("text") or ""
    prose, labels = prose_of(text)
    named, skipped = m.named(prose)
    urls = []
    for url in list(answer.get("urls") or ()) + URL_RE.findall(text):
        url = url.rstrip(".,;:!?")
        if url not in urls:
            urls.append(url)
    hosts = []
    for value in [P.host(u) for u in urls] + [P.host(x) for x in labels] + \
            [P.host(d) for d in answer.get("domains") or ()]:
        if value and value not in hosts:
            hosts.append(value)
    own_domain = m.tracked[m.me]["domain"]
    own_urls = [u for u in urls if P.owned(P.host(u), own_domain)]
    cited_own = any(P.owned(h, own_domain) for h in hosts)
    row = {k: answer.get(k) for k in ("engine", "id", "sample", "collected_via", "prompt",
                                      "words", "type", "persona", "country", "branded",
                                      "source", "note")}
    row.update({
        "named": named, "mentions_skipped": skipped,
        "cited_own": cited_own, "own_urls": own_urls,
        "cited_hosts": hosts, "cited_urls": urls,
        # Ответ без поиска (DeepSeek через API) не «искал», даже если в тексте
        # есть адрес: это адрес из памяти модели.
        "searched": (not answer.get("search_off")) and bool(urls or labels or answer.get("domains")),
        "recommended": answer.get("recommended"),
        "loss": answer.get("loss"),
        "text": text,
    })
    rec = row["recommended"]
    if isinstance(rec, list):
        matched, unknown = [], []
        for name in rec:
            canon = m.match(name)
            if not canon:
                unknown.append(str(name))
                canon = str(name).strip()
            if canon and canon not in matched:
                matched.append(canon)
        row["recommended_matched"], row["unknown_recommended"] = matched, unknown
        row["position"] = matched.index(m.me) + 1 if m.me in matched else None
        row["label"] = ("recommended" if m.me in matched else
                        "mentioned" if m.me in named else "not_named")
    else:
        row["recommended_matched"] = row["unknown_recommended"] = None
        row["position"] = row["label"] = None
    row["loss_hint"] = _loss_hint(row, m.me)
    return row


def _loss_hint(row: dict, me: str):
    """Подсказка для метки `loss`: по тому, что видно без чтения ответа."""
    rec = row.get("recommended_matched")
    if rec is not None and me in rec:
        return None
    if rec == []:
        return "open-ground"
    if row["cited_own"]:
        return "cited-not-picked"
    if me in row["named"]:
        return "named-not-picked"
    return "not-in-running"


def _rate(rows: list, test) -> list:
    return [sum(1 for r in rows if test(r)), len(rows)]


def aggregate(rows: list, me: str) -> dict:
    """Цифры по группе ответов. Доли — парой [сколько, из скольких]."""
    filled = [r for r in rows if isinstance(r.get("recommended_matched"), list)]
    positions = [r["position"] for r in filled if r.get("position")]
    counts = Counter(b for r in filled for b in r["recommended_matched"])
    total = sum(counts.values())
    loss = Counter(r["loss"] for r in rows if r.get("loss") in LOSS)
    return {
        "answers": len(rows),
        "filled": len(filled),
        "mention": _rate(rows, lambda r: me in r["named"]),
        "own_citation": _rate(rows, lambda r: r["cited_own"]),
        "searched": _rate(rows, lambda r: r["searched"]),
        "recommended": _rate(filled, lambda r: me in r["recommended_matched"]),
        "first_place": _rate(filled, lambda r: r["recommended_matched"][:1] == [me]),
        "avg_position": round(sum(positions) / len(positions), 2) if positions else None,
        "positions": [f"{r['position']}/{len(r['recommended_matched'])}"
                      for r in filled if r.get("position")],
        "share_of_voice": {b: [c, total] for b, c in counts.most_common()},
        "loss": dict(loss.most_common()),
        "loss_missing": sum(1 for r in filled if r.get("label") != "recommended"
                            and r.get("loss") not in LOSS),
        "samples": max([int(r.get("sample") or 1) for r in rows] or [0]),
    }


def _small(rows: list, me: str) -> dict:
    full = aggregate(rows, me)
    return {k: full[k] for k in ("answers", "filled", "mention", "own_citation", "recommended")}


def summarize(rows: list, me: str, brand: dict = None) -> dict:
    """Сводка по каждому способу сбора отдельно: API и приложение не складываются."""
    from . import aeo_hosts
    out = {}
    discovery = [r for r in rows if not r.get("branded")]
    for via in sorted({r["collected_via"] for r in discovery}):
        mine = [r for r in discovery if r["collected_via"] == via]
        block = aggregate(mine, me)
        for field in ("engine", "words", "type"):
            groups = {}
            for r in mine:
                groups.setdefault(r.get(field) or "-", []).append(r)
            block["by_" + field] = {k: _small(v, me) for k, v in sorted(groups.items())}
        cells = {}
        for r in mine:
            cells.setdefault((r["engine"], r.get("words") or "-", r.get("type") or "-"), []).append(r)
        block["cells"] = [dict(engine=e, words=w, type=t, **_small(v, me))
                          for (e, w, t), v in sorted(cells.items())]
        block["gap"] = gap(mine, me)
        # Где берут источники — только по собранным ответам на вопросы без бренда.
        block["host_types"] = aeo_hosts.breakdown([r.get("cited_hosts") for r in mine], brand)
        out[via] = block
    return out


def gap(rows: list, me: str) -> dict:
    """Разрыв category/buyer: по рекомендациям, а пока списки пусты — по упоминаниям."""
    filled = [r for r in rows if isinstance(r.get("recommended_matched"), list)]
    basis = "recommended" if filled else "mention"
    out = {"basis": basis}
    for words in ("category", "buyer"):
        group = [r for r in (filled if filled else rows) if r.get("words") == words]
        if basis == "recommended":
            out[words] = _rate(group, lambda r: me in r["recommended_matched"])
        else:
            out[words] = _rate(group, lambda r: me in r["named"])
    return out


def findings(rows: list, m: Matcher, fetched: dict = None) -> list:
    """Находки по ответам: [(уровень, где, код, текст)]."""
    me = m.me
    issues = []
    discovery = [r for r in rows if not r.get("branded")]
    unknown = Counter()
    for r in discovery:
        for name in set(r.get("unknown_recommended") or ()):
            unknown[name] += 1
    for name, count in sorted(unknown.items(), key=lambda kv: (-kv[1], kv[0].lower())):
        if count >= MIN_UNTRACKED:
            issues.append(("warning", name, "untracked-competitor", tr(
                "«{a0}» рекомендуют в {a1} ответах, а в brand.json его нет: добавь в "
                "competitors, иначе доля голоса и цели считаются без него", a0=name, a1=count)))

    by_prompt = {}
    for r in discovery:
        by_prompt.setdefault(r["id"], []).append(r)
    for pid, group in sorted(by_prompt.items()):
        filled = [r for r in group if isinstance(r.get("recommended_matched"), list)]
        if filled and all(not r["recommended_matched"] for r in filled):
            prompt = group[0]["prompt"]
            issues.append(("warning", pid, "up-for-grabs", tr(
                "«{a0}»: ни один из {a1} ответов не рекомендует никого. Вопрос пока ничей — "
                "самый ясный ответ на него может занять это место", a0=prompt[:80],
                a1=len(filled))))

    for r in rows:
        if r["cited_own"] and me not in r["named"]:
            where = f"{r['collected_via']}/{r['engine']}/{r['id']}#{r.get('sample') or 1}"
            pages = ", ".join(r["own_urls"][:3]) or ", ".join(
                h for h in r["cited_hosts"] if P.owned(h, m.tracked[me]["domain"]))
            extra = ""
            for url in r["own_urls"]:
                state = (fetched or {}).get(url)
                if state == "named":
                    extra = tr(" Первое предложение {a0} называет бренд — ответ взял с "
                               "неё что-то другое.", a0=url)
                elif state == "not-named":
                    extra = tr(" Первое предложение {a0} бренд не называет: начни "
                               "страницу с того, кто вы и для кого.", a0=url)
                if extra:
                    break
            issues.append(("warning", where, "cited-not-named", tr(
                "ответ ссылается на ваш сайт ({a0}), но бренд не называет: страницу "
                "используют как источник, а выбирают других.{a1}", a0=pages, a1=extra)))

    mine = [r for r in discovery if r.get("label") == "recommended"]
    if mine:
        own = sum(1 for r in mine if r["cited_own"])
        issues.append(("info", "answers", "own-page-dependence", tr(
            "в {a0} из {a1} ответов, которые вас рекомендуют, процитирована ваша же "
            "страница. Чем выше доля, тем сильнее рекомендации держатся на своём сайте, "
            "а не на сторонних источниках", a0=own, a1=len(mine))))
    return issues


def issue_dicts(issues: list) -> list:
    return [{"level": lv, "url": where, "code": code, "message": msg}
            for lv, where, code, msg in issues]


def first_sentence_names(html: str, m: Matcher) -> bool:
    """Называет ли первое предложение страницы бренд."""
    from .core import visible_text
    text = re.sub(r"\s+", " ", visible_text(html or "")).strip()
    first = sentences(text)[:1]
    return bool(first) and m.me in m.names_in(first[0][1])


def score(raw: list, prompts: dict, brand: dict, kept: dict = None,
          fetched: dict = None) -> dict:
    """Весь разбор: ответы, сводка, находки."""
    m = Matcher(brand)
    attached, unmatched = attach_prompts(raw, prompts)
    rows, seen = [], set()
    for answer in attached:
        key = _key(answer)
        if key in seen:
            continue
        seen.add(key)
        old = (kept or {}).get(key)
        if old:
            for field in ("recommended", "loss"):
                if answer.get(field) is None and old.get(field) is not None:
                    answer[field] = old[field]
        rows.append(score_answer(answer, m))
    rows.sort(key=lambda r: (r["collected_via"], r["engine"], r["id"], r["sample"] or 1))
    bad_loss = [f"{r['engine']}/{r['id']}: {r['loss']}" for r in rows
                if r.get("loss") is not None and r["loss"] not in LOSS]
    return {
        "schema": SCHEMA,
        "brand": brand["brand"],
        "domain": brand.get("domain", ""),
        "brand_config": brand,
        "prompts": {"path": prompts.get("path", ""), "sha256": prompts.get("sha256", ""),
                    "count": len(prompts.get("rows") or ())},
        "collected_via": sorted({r["collected_via"] for r in rows}),
        "answers": rows,
        "summary": summarize(rows, m.me, brand),
        "findings": issue_dicts(findings(rows, m, fetched)),
        "unmatched": [f"{a.get('engine')}/{a.get('id') or a.get('prompt', '')[:60]}"
                      for a in unmatched],
        "bad_loss": bad_loss,
    }


def kept_lists(path: str) -> dict:
    """Списки recommended и loss из прошлого разбора — чтобы повтор их не стёр."""
    import json
    if not path or not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        raise SourceError(tr("{a0} уже есть, но это не JSON. Исправь или убери его: в нём "
                             "могут быть заполненные руками списки.", a0=path))
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        return {}
    from .aeo_import import default_via
    fallback = default_via(data)
    return {_key(dict(a, collected_via=a.get("collected_via") or fallback)): a
            for a in data.get("answers") or () if isinstance(a, dict)}


# ── сравнение с прошлым разбором ─────────────────────────────────────────────

METRICS = ("recommended", "mention", "own_citation")


def comparable(current: dict, previous: dict) -> None:
    """Сравнимы только замеры одного набора вопросов, собранные одним способом."""
    a = (previous.get("prompts") or {}).get("sha256")
    b = (current.get("prompts") or {}).get("sha256")
    if not a or not b or a != b:
        raise SourceError(tr(
            "Замеры не сравнимы: набор вопросов разный (хеш prompts.csv {a0} → {a1}). "
            "Новый вопрос — не рост, убранный — не падение; сравнивать можно только "
            "один и тот же набор.", a0=(a or "—")[:12], a1=(b or "—")[:12]))
    if sorted(previous.get("collected_via") or ()) != sorted(current.get("collected_via") or ()):
        raise SourceError(tr(
            "Замеры не сравнимы: собраны по-разному ({a0} → {a1}). Приложение и API "
            "отвечают по-разному, и разница способов выглядела бы как сдвиг.",
            a0=", ".join(previous.get("collected_via") or ()) or "—",
            a1=", ".join(current.get("collected_via") or ()) or "—"))


def compare(current: dict, previous: dict) -> dict:
    """Что сдвинулось — по точному тесту Фишера, отдельно по каждому способу сбора."""
    from .cite import fisher_p
    comparable(current, previous)
    out = []
    for via, now in sorted((current.get("summary") or {}).items()):
        was = (previous.get("summary") or {}).get(via)
        if not was:
            continue
        for metric in METRICS:
            (a, n1), (b, n2) = was[metric], now[metric]
            if not n1 or not n2:
                continue
            p = fisher_p(a, n1, b, n2)
            out.append({"collected_via": via, "metric": metric, "before": [a, n1],
                        "after": [b, n2], "delta": b / n2 - a / n1, "p": p,
                        "notable": p <= NOTABLE_P})
    return {"rows": out, "prompts_sha256": (current.get("prompts") or {}).get("sha256")}


# ── отчёт ────────────────────────────────────────────────────────────────────

def _pct(pair) -> str:
    k, n = pair
    return f"{k}/{n} ({k / n:.0%})" if n else "—"


def _samples_note(block: dict) -> str:
    n = block.get("samples") or 1
    return tr("один замер на вопрос") if n <= 1 else tr("до {a0} замеров на вопрос", a0=n)


def gap_lines(result: dict) -> list:
    """Разрыв category/buyer — первая строка отчёта, по способу сбора отдельно."""
    out = []
    for via, block in sorted((result.get("summary") or {}).items()):
        g = block["gap"]
        what = tr("рекомендуют") if g["basis"] == "recommended" else tr("называют")
        line = tr("Разрыв category/buyer [{a0}]: {a1} в {a2} вопросов словами категории "
                  "против {a3} словами покупателя ({a4})", a0=via, a1=what,
                  a2=_pct(g["category"]), a3=_pct(g["buyer"]), a4=_samples_note(block))
        if g["basis"] == "mention":
            line += tr(" — списки recommended ещё не заполнены, это упоминания")
        out.append(line)
    return out or [tr("Разрыв category/buyer: ответов на вопросы без бренда нет")]


def report_lines(result: dict) -> list:
    """Отчёт текстом: разрыв первым, затем колонки по способу сбора."""
    lines = gap_lines(result)
    summary = result.get("summary") or {}
    vias = sorted(summary)
    if vias:
        labels = [("answers", tr("ответов без бренда")),
                  ("recommended", tr("рекомендуют")), ("mention", tr("называют")),
                  ("own_citation", tr("цитируют ваш сайт")), ("first_place", tr("первыми")),
                  ("avg_position", tr("средняя позиция")), ("searched", tr("с источниками"))]
        lines += ["", "| " + tr("метрика") + " | " + " | ".join(vias) + " |",
                  "|---" * (len(vias) + 1) + "|"]
        for key, title in labels:
            cells = []
            for via in vias:
                value = summary[via].get(key)
                if key == "own_citation" and not result.get("domain"):
                    value = None               # домен неизвестен: это не ноль
                if isinstance(value, list):
                    cells.append(_pct(value))
                elif value is None:
                    cells.append("—")
                else:
                    cells.append(str(value))
            lines.append(f"| {title} | " + " | ".join(cells) + " |")
        for via in vias:
            block = summary[via]
            lines += ["", tr("### {a0}: по движкам, словам и типам", a0=via), "",
                      "| engine | words | type | " + tr("ответов") + " | " + tr("называют")
                      + " | " + tr("рекомендуют") + " |", "|---|---|---|---|---|---|"]
            for cell in block["cells"]:
                lines.append(f"| {cell['engine']} | {cell['words']} | {cell['type']} | "
                             f"{cell['answers']} | {_pct(cell['mention'])} | "
                             f"{_pct(cell['recommended'])} |")
            if block["share_of_voice"]:
                lines += ["", tr("Доля голоса ({a0}): {a1}", a0=via, a1=", ".join(
                    f"{b} {_pct(v)}" for b, v in list(block["share_of_voice"].items())[:8]))]
            if block["loss"]:
                lines.append(tr("Почему проиграно ({a0}): {a1}", a0=via, a1=", ".join(
                    f"{k} {v}" for k, v in block["loss"].items())))
            if block["loss_missing"]:
                lines.append(tr("Без метки loss: {a0} ответов, где вас не рекомендуют",
                                a0=block["loss_missing"]))
        from . import aeo_hosts
        for via in vias:
            if summary[via].get("host_types") is not None:
                lines += [""] + aeo_hosts.lines(summary[via]["host_types"], via)
    return lines


def answer_table(result: dict) -> list:
    """Строки ответов — на них ссылаются действия навыка indexgap-aeo-fix."""
    lines = ["| " + " | ".join(["#", "via", "engine", "id", "s", "type", "words",
                                 tr("названы"), "recommended", "loss"]) + " |",
             "|---" * 10 + "|"]
    for n, r in enumerate(result.get("answers") or (), start=1):
        rec = r.get("recommended_matched")
        lines.append("| " + " | ".join(str(x) for x in (
            f"a{n}", r["collected_via"], r["engine"], r["id"], r.get("sample") or 1,
            r.get("type") or "", r.get("words") or "",
            ", ".join(r["named"]) or "—",
            "—" if rec is None else (", ".join(rec) or "[]"),
            r.get("loss") or (f"({r['loss_hint']}?)" if r.get("loss_hint") else ""))) + " |")
    return lines


def markdown(result: dict) -> str:
    lines = [f"# {result.get('brand', '')}: " + tr("ответы ИИ"), ""]
    lines += report_lines(result)
    if result.get("findings"):
        lines += ["", tr("## Находки"), ""]
        lines += [f"- **{f['code']}** ({f['level']}) `{f['url']}` — {f['message']}"
                  for f in result["findings"]]
    facts = result.get("facts") or {}
    if facts.get("wrong"):
        lines += ["", tr("## Неверные факты"), ""]
        for f in facts["wrong"]:
            lines.append(f"- `{f['answer']}` — {f['claim']} → {f['site_value']} ({f['site_page']})")
    lines += ["", tr("## Ответы"), ""] + answer_table(result)
    return "\n".join(lines) + "\n"
