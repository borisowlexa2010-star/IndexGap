# -*- coding: utf-8 -*-
"""
ИИ-браузеры и браузерные агенты: что о них видно в логах сайта, а что нет.

Агентный браузер (Comet, Opera Neon, Dia, Edge с Copilot, Chrome с Gemini,
Brave с Leo, Genspark, Fellou, Samsung Internet…) работает на компьютере человека и шлёт
обычный User-Agent своего браузера. В логе его визит неотличим от визита
человека, и делать вид, что это не так, здесь не будут.

Узнаётся только тот агент, который сам себя называет:

  * токен в User-Agent — Google-Agent (агенты в облаке Google), Claude-Agent
    (браузеры Anthropic в облаке);
  * подпись Web Bot Auth (HTTP Message Signatures, RFC 9421): заголовки
    `Signature`, `Signature-Input` с `tag="web-bot-auth"` и `Signature-Agent` —
    адрес каталога ключей подписавшего (`"https://chatgpt.com"` у облачного
    браузера ChatGPT, `g="https://agent.bot.goog"` у части запросов Google-Agent).

Подпись здесь не проверяется: Ed25519 нет в стандартной библиотеке, а ключи
пришлось бы скачивать. Проверяет её CDN (Cloudflare, Vercel, Akamai, HUMAN);
отсюда видно лишь, что запрос назвался подписанным, и отчёт так и говорит.

Обычные браузеры со встроенным ИИ (Firefox, Safari, Яндекс Браузер с Алисой
AI, Opera AI, DuckDuckGo с Duck.ai, Kagi Orion) — записи `kind: assistant`:
ассистент отвечает по открытой странице или ищет, сам по сайтам не ходит,
и в списке «не отличить от человека» их нет. Vivaldi — `status: no-ai`.

Справочник — `data/ai_browsers.json`, у каждой записи источник и дата.
"""

from __future__ import annotations

import re
from collections import Counter

from .i18n import N_, tr


# Как ИИ-браузер узнан в логе.
HOW = {
    "ua": N_("по токену в User-Agent"),
    "signature": N_("по заголовку Signature-Agent (подпись не проверялась)"),
}

# `Signature-Agent` бывает строкой в кавычках (`"https://chatgpt.com"`, ранние
# черновики и Cloudflare) и словарём структурированных полей
# (`g="https://agent.bot.goog"`, поздние черновики). Берётся первый адрес.
_SIG_URL = re.compile(r'"?(https?://[^"\s,;]+)"?', re.I)
_SIG_BARE = re.compile(r'"([a-z0-9.-]+\.[a-z]{2,})"', re.I)


def data() -> dict:
    """Справочник ИИ-браузеров (`ai_browsers.json`)."""
    from . import refdata
    return refdata.load("ai_browsers.json")


def entries(include_closed: bool = False, ref: dict = None) -> list:
    """Записи справочника; закрытые (ChatGPT Atlas) — только по просьбе."""
    ref = ref or data()
    out = [e for e in ref.get("browsers") or () if isinstance(e, dict)]
    return out if include_closed else [e for e in out if e.get("status") != "closed"]


def _detection(entry: dict) -> dict:
    found = entry.get("detection")
    return found if isinstance(found, dict) else {}


def detectable(entry: dict) -> bool:
    """Узнаётся ли запрос этого браузера в логе (токен или подпись)."""
    det = _detection(entry)
    return bool(det.get("ua_tokens") or det.get("signature_agents"))


def _value(raw) -> str:
    if isinstance(raw, (list, tuple)):
        raw = raw[0] if raw else ""
    return str(raw or "").strip()


def signature_host(value) -> str:
    """
    Хост из `Signature-Agent`: `"https://chatgpt.com"` → `chatgpt.com`,
    `g="https://agent.bot.goog"` → `agent.bot.goog`. Пусто — заголовка нет
    или в нём не адрес.
    """
    text = _value(value)
    if not text or text == "-":
        return ""
    found = _SIG_URL.search(text)
    if found:
        host = re.sub(r"^https?://", "", found.group(1), flags=re.I)
    else:
        bare = _SIG_BARE.search(text)
        if not bare:
            return ""
        host = bare.group(1)
    host = host.split("/")[0].split("@")[-1].split(":")[0].rstrip(".").lower()
    return host if "." in host else ""


def is_web_bot_auth(signature_input) -> bool:
    """`Signature-Input` с `tag="web-bot-auth"` — запрос назвался подписанным агентом."""
    return 'tag="web-bot-auth"' in _value(signature_input).lower().replace("'", '"')


def identify(user_agent: str, signature_agent="", signature_input="", ref: dict = None) -> dict:
    """
    ИИ-браузер или агент по User-Agent и заголовкам подписи; `{}` — не узнан.

    Сначала токен в User-Agent (он у агента постоянный), потом
    `Signature-Agent`. Подпись с незнакомым каталогом ключей — тоже агент,
    названный по хосту: отчёт не выдумывает ему имя.
    """
    lowered = (user_agent or "").lower()
    sig_host = signature_host(signature_agent)
    signed = bool(sig_host) or is_web_bot_auth(signature_input)
    items = entries(ref=ref)
    for entry in items:
        for token in _detection(entry).get("ua_tokens") or ():
            if token and str(token).lower() in lowered:
                return _row(entry, "ua", signed)
    if sig_host:
        for entry in items:
            for known in _detection(entry).get("signature_agents") or ():
                known = str(known).lower()
                if sig_host == known or sig_host.endswith("." + known):
                    return _row(entry, "signature", True)
        return {"id": "signed:" + sig_host, "name": sig_host, "vendor": "", "how": "signature",
                "signed": True, "known": False}
    if signed:
        return {"id": "signed:unknown", "name": tr("подписанный агент без Signature-Agent"),
                "vendor": "", "how": "signature", "signed": True, "known": False}
    return {}


def _row(entry: dict, how: str, signed: bool) -> dict:
    return {"id": entry.get("id"), "name": _label(entry),
            "vendor": entry.get("vendor") or "", "how": how, "signed": signed, "known": True}


def summary(events: list, header_lines: int = 0) -> dict:
    """
    Сводка визитов ИИ-агентов из событий `read_logs`:
    (агент, путь, ключ страницы, статус, метод).
    """
    by_agent, pages = {}, Counter()
    for agent, path, key, status, method in events:
        row = by_agent.setdefault(agent["id"], {
            "id": agent["id"], "name": agent["name"], "vendor": agent["vendor"],
            "how": agent["how"], "known": agent.get("known", True), "hits": 0, "signed": 0,
            "forbidden": 0, "statuses": Counter(), "_pages": set()})
        row["hits"] += 1
        row["signed"] += 1 if agent.get("signed") else 0
        row["statuses"][status] += 1
        if status in (401, 403):
            row["forbidden"] += 1
        if key and method == "GET" and 200 <= status < 300:
            row["_pages"].add(key)
            pages[path] += 1
    rows = []
    for row in sorted(by_agent.values(), key=lambda r: -r["hits"]):
        row["pages"] = len(row.pop("_pages"))
        row["statuses"] = {str(s): n for s, n in sorted(row["statuses"].items())}
        rows.append(row)
    return {"total": sum(r["hits"] for r in rows), "agents": rows,
            "pages": [{"path": p, "visits": n} for p, n in pages.most_common(20)],
            "signature_header_lines": header_lines,
            "undetectable": [_label(e) for e in entries() if browses(e) and not detectable(e)]}


def browses(entry: dict) -> bool:
    """
    Ходит ли ИИ браузера по сайтам сам. `assistant` (Firefox, Safari, Яндекс
    Браузер…) отвечает по уже открытой странице или ищет — своих визитов в
    логе у него нет; `no-ai` (Vivaldi) ИИ не встраивает вовсе.
    """
    return entry.get("status") == "active" and entry.get("kind") != "assistant"


def _label(entry: dict) -> str:
    """Короткое имя для консоли: `surface`, иначе `name`."""
    return str(entry.get("surface") or entry.get("name") or entry.get("id"))


def lines(result: dict, limit: int = 8) -> list:
    """Блок «Агенты ИИ-браузеров» для консоли doctor --logs."""
    if result is None:
        return []
    out = [""]
    if result["total"]:
        out.append(tr("Агенты ИИ-браузеров (отдельно от краулеров и от людей): {a0} запрос(ов)",
                      a0=result["total"]))
        for row in result["agents"][:limit]:
            extra = tr(", 401/403: {a0}", a0=row["forbidden"]) if row["forbidden"] else ""
            out.append(f"  {row['name'][:44]:<44} {row['hits']:>6}  "
                       + tr("стр.: {a0}", a0=row["pages"]) + extra)
            out.append(f"      {tr(HOW[row['how']])}")
        if result["pages"]:
            out.append(tr("  Страницы, которые открывали агенты:"))
            for row in result["pages"][:limit]:
                out.append(f"  {row['visits']:>6}  {row['path']}")
        if any(r["signed"] for r in result["agents"]):
            out.append(tr("  Подпись Web Bot Auth здесь не проверяется — только читается "
                          "заголовок. Проверяет её CDN (Cloudflare, Vercel, Akamai, HUMAN)."))
    else:
        out.append(tr("Агентов ИИ-браузеров в логе не найдено."))
    if not result.get("signature_header_lines"):
        out.append(tr("  В логе нет заголовка Signature-Agent: подписанные агенты (облачный "
                      "браузер ChatGPT, часть запросов Google-Agent) видны только по нему. "
                      "Пиши его в лог: Cloudflare Logpush — RequestHeaders (custom fields), "
                      "nginx — $http_signature_agent в JSON-формате, Caddy — request.headers."))
    if result.get("undetectable"):
        out.append(tr("  Не отличить от человека: {a0} — они шлют обычный User-Agent "
                      "браузера и не подписывают запросы. Их визиты в этом логе посчитаны "
                      "как визиты людей.", a0=", ".join(result["undetectable"])))
    return out


def table(include_closed: bool = True) -> list:
    """Строки справочника для документации и `--json`: имя, API, как узнаётся, индекс."""
    from . import products
    rows = []
    for entry in entries(include_closed=include_closed):
        det = _detection(entry)
        rows.append({"id": entry.get("id"), "name": entry.get("name"),
                     "vendor": entry.get("vendor"), "kind": entry.get("kind"),
                     "status": entry.get("status"), "index": entry.get("index"),
                     "api": bool(entry.get("api")), "ua_tokens": list(det.get("ua_tokens") or ()),
                     "signature_agents": list(det.get("signature_agents") or ()),
                     "referrers": list(det.get("referrers") or ()),
                     "bots": list(entry.get("bots") or ()),
                     "detectable": detectable(entry),
                     # Новое в 2.4: id в реестре продуктов (products.json).
                     "canonical_id": products.canonical(entry.get("id"), "ai_browsers")})
    return rows
