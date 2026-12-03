# -*- coding: utf-8 -*-
"""
ИИ-краулеры по логам сервера: кто из них на самом деле приходил и за чем.

Выгрузка Search Console говорит, что знает Google. Про ChatGPT, Claude и
Perplexity такой панели нет, но их боты оставляют след в access-логе —
это единственные точные данные о том, видит ли ИИ-поиск страницы, и для них
не нужны ни ключи, ни деньги.

Главное различие — зачем бот пришёл. У одного оператора их несколько:

  * обучение (GPTBot, ClaudeBot, CCBot) — данные для будущих моделей; на то,
    процитируют ли страницу в ответе сегодня, не влияет;
  * поиск (OAI-SearchBot, Claude-SearchBot, PerplexityBot) — индекс, из
    которого ассистент берёт источники ответа;
  * по запросу человека (ChatGPT-User, Claude-User, Perplexity-User) —
    кто-то задал вопрос, и ассистент открыл страницу, чтобы ответить.
    Ближе к «нас цитируют» по логам не подобраться.

Закрывать robots.txt «ИИ-ботов» целиком, не различая этих трёх, — частая
ошибка: вместе с обучением уходит и поиск.

User-Agent пишет сам клиент, и подделать его можно. Проверка по обратному DNS
или опубликованным диапазонам адресов требует сети, поэтому здесь её нет —
и отчёт это говорит, а не молчит.
"""

from __future__ import annotations

import gzip
import http.client
import json
import os
import re
import urllib.request
import zlib
from collections import Counter
from urllib.parse import unquote, urlsplit

from .core import SourceError, url_key
from .i18n import N_, tr

TRAINING = "training"
AI_SEARCH = "ai-search"
AI_USER = "ai-user"
SEARCH = "search"

PURPOSE_TITLE = {
    TRAINING: N_("обучение моделей"),
    AI_SEARCH: N_("ИИ-поиск"),
    AI_USER: N_("ИИ по запросу человека"),
    SEARCH: N_("поисковик"),
}

# (подстрока User-Agent, имя бота, оператор, назначение). Порядок важен:
# более длинное имя проверяется раньше того, что в нём содержится.
BOTS = (
    ("oai-searchbot", "OAI-SearchBot", "OpenAI", AI_SEARCH),
    ("chatgpt-user", "ChatGPT-User", "OpenAI", AI_USER),
    ("gptbot", "GPTBot", "OpenAI", TRAINING),
    ("claude-searchbot", "Claude-SearchBot", "Anthropic", AI_SEARCH),
    # Агент Claude в настоящем браузере: страницу открывает задача человека.
    ("claude-agent", "Claude-Agent", "Anthropic", AI_USER),
    ("claude-user", "Claude-User", "Anthropic", AI_USER),
    ("claude-web", "Claude-Web", "Anthropic", AI_USER),
    ("claudebot", "ClaudeBot", "Anthropic", TRAINING),
    ("anthropic-ai", "anthropic-ai", "Anthropic", TRAINING),
    ("perplexity-user", "Perplexity-User", "Perplexity", AI_USER),
    ("perplexitybot", "PerplexityBot", "Perplexity", AI_SEARCH),
    ("mistralai-user", "MistralAI-User", "Mistral", AI_USER),
    ("mistralai-index", "MistralAI-Index", "Mistral", AI_SEARCH),
    ("mistralai-training", "MistralAI-Training", "Mistral", TRAINING),
    ("duckassistbot", "DuckAssistBot", "DuckDuckGo", AI_USER),
    ("meta-externalfetcher", "meta-externalfetcher", "Meta", AI_USER),
    ("meta-externalagent", "meta-externalagent", "Meta", TRAINING),
    ("youbot", "YouBot", "You.com", AI_SEARCH),
    # YandexAdditional по документации Яндекса «не совершает запросов для
    # индексирования»: это правило robots.txt для быстрых ответов YandexGPT
    # и ответов Поиска с Алисой, а страницы для них забирает YandexBot. Строка
    # User-Agent у него описана, поэтому в логах он узнаётся — но как имя
    # из robots.txt (`ROBOTS_ONLY`), а не как отдельный обходчик.
    ("yandexadditional", "YandexAdditional", "Yandex", AI_SEARCH),
    ("yandexrenderresourcesbot", "YandexRenderResourcesBot", "Yandex", SEARCH),
    ("yandexbot", "YandexBot", "Yandex", SEARCH),
    # Google: агенты по задаче человека (Project Mariner и др.), NotebookLM
    # (раньше Google-NotebookLM) и обход по заказу владельца для Vertex AI.
    ("google-agent", "Google-Agent", "Google", AI_USER),
    ("google-gemininotebook", "Google-GeminiNotebook", "Google", AI_USER),
    ("google-notebooklm", "Google-NotebookLM", "Google", AI_USER),
    ("google-cloudvertexbot", "Google-CloudVertexBot", "Google", AI_SEARCH),
    # Amazonbot — общий краулер Amazon (данные и для обучения моделей); поиск
    # и запросы людей у Amazon ходят как Amzn-SearchBot и Amzn-User.
    ("amzn-searchbot", "Amzn-SearchBot", "Amazon", AI_SEARCH),
    ("amzn-user", "Amzn-User", "Amazon", AI_USER),
    ("amazonbot", "Amazonbot", "Amazon", TRAINING),
    ("applebot", "Applebot", "Apple", SEARCH),
    ("bytespider", "Bytespider", "ByteDance", TRAINING),
    ("ccbot", "CCBot", "Common Crawl", TRAINING),
    ("cohere-ai", "cohere-ai", "Cohere", TRAINING),
    ("googlebot", "Googlebot", "Google", SEARCH),
    ("bingbot", "bingbot", "Microsoft", SEARCH),
)

AI_PURPOSES = (AI_SEARCH, AI_USER)

# Имена, которые бывают только в robots.txt: своего робота у них нет, страницы
# забирают Googlebot и Applebot, а запрет решает, можно ли брать их для ИИ.
# В логах их не увидеть, и представляться ими при проверке бессмысленно.
ROBOTS_ONLY = ("Google-Extended", "Applebot-Extended", "YandexAdditional")

# Обычный «combined» формат nginx и Apache; хвост с referer и UA бывает не всегда.
# Apache `vhost_combined` пишет перед адресом `хост:порт`.
_COMBINED = re.compile(
    r'^(?:(?P<vhost>[^\s:\[\]"]+):\d+ )?(?P<ip>\S+) \S+ \S+ \[(?P<time>[^\]]+)\] '
    r'"(?P<method>[A-Z]+) (?P<target>\S+)(?: [^"]*)?" (?P<status>\d{3}) \S+'
    r'(?: "(?P<referer>[^"]*)" "(?P<ua>[^"]*)")?')

# Поля, которыми JSON-логи разных CDN и хостингов называют одно и то же.
_JSON_TARGET = ("url", "uri", "path", "request_uri", "requestUri", "requestUrl", "requestPath",
                "ClientRequestURI", "ClientRequestPath", "request_path", "cs-uri-stem")
_JSON_HOST = ("host", "ClientRequestHost", "hostname", "requestHost")
_JSON_UA = ("user_agent", "userAgent", "http_user_agent", "ua",
            "ClientRequestUserAgent", "cs(User-Agent)", "agent")
_JSON_STATUS = ("status", "status_code", "statusCode", "EdgeResponseStatus",
                "OriginResponseStatus", "sc-status", "response_status")
_JSON_METHOD = ("method", "request_method", "requestMethod", "ClientRequestMethod", "cs-method")
_JSON_IP = ("clientIp", "ClientIP", "client_ip", "remote_addr", "remoteAddr", "remoteIp",
            "remote_ip", "ip",
            "c-ip", "realIp", "x_forwarded_for")

# Страница — то, у чего нет расширения или расширение страничное.
_PAGE_EXT = {"", "html", "htm", "php", "asp", "aspx", "jsp", "shtml", "xhtml"}
# Расширения файлов, которые точно не страницы. Всё прочее после точки
# (`/rent/st.louis`, `/docs/v1.2`) — часть адреса страницы.
_FILE_EXT = {"css", "js", "mjs", "map", "json", "xml", "txt", "csv", "rss", "atom",
             "png", "jpg", "jpeg", "gif", "svg", "webp", "avif", "ico", "bmp", "tif",
             "tiff", "woff", "woff2", "ttf", "otf", "eot", "pdf", "zip", "gz", "tar",
             "rar", "7z", "mp4", "webm", "mp3", "wav", "ogg", "mov", "avi", "wasm",
             "webmanifest", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "env", "bak",
             "sql", "log", "ini", "yml", "yaml", "md", "exe", "dmg", "apk"}
# `"request": "GET /a/ HTTP/1.1"` — строка запроса целиком (nginx escape=json).
_REQUEST_LINE = re.compile(r"^(?P<method>[A-Z]+) (?P<target>\S+)")


def identify(user_agent: str) -> tuple:
    """(имя, оператор, назначение) или пустой кортеж, если это не известный бот."""
    lowered = (user_agent or "").lower()
    for token, name, operator, purpose in BOTS:
        if token in lowered:
            return name, operator, purpose
    return ()


def _first(record: dict, names: tuple):
    for name in names:
        if name in record and record[name] not in (None, ""):
            return record[name]
    return None


def _status_of(record: dict) -> int:
    """Первый код ответа, похожий на HTTP: `"status": "info"` — уровень журнала."""
    for name in _JSON_STATUS:
        try:
            code = int(record.get(name))
        except (TypeError, ValueError, OverflowError):
            continue
        if 100 <= code <= 599:
            return code
    return 0


def parse_line(line: str) -> dict:
    """
    Одна строка лога → {target, host, status, method, ua} или {}.
    Понимает combined-формат и JSON-строки (Cloudflare, Vercel, Fastly и т. п.).
    """
    line = line.strip()
    if not line:
        return {}
    if line.startswith("{"):
        try:
            record = json.loads(line)
        except (ValueError, RecursionError):
            return {}
        if not isinstance(record, dict):
            return {}
        # Вложенные «request»/«http» у некоторых хостингов; у Vercel (log
        # drain) запрос лежит в «proxy», а User-Agent там — список строк.
        for nest in ("proxy", "request", "http", "httpRequest"):
            inner = record.get(nest)
            if isinstance(inner, dict):
                record = {**record, **inner}
        # `response.status` — ответ лежит отдельно от запроса; его поля только
        # дополняют запись, адрес и User-Agent из запроса они не перебивают.
        inner = record.get("response")
        if isinstance(inner, dict):
            record = {**inner, **record}
        target = _first(record, _JSON_TARGET)
        method = _first(record, _JSON_METHOD)
        request = record.get("request")
        if not target and isinstance(request, str):
            found = _REQUEST_LINE.match(request.strip())
            if found:
                target, method = found.group("target"), method or found.group("method")
        ua = _first(record, _JSON_UA)
        headers = record.get("headers")
        if not ua and isinstance(headers, dict):
            # Caddy: `request.headers["User-Agent"]` — список строк.
            ua = next((v for k, v in headers.items()
                       if str(k).lower() == "user-agent" and v), None)
        if isinstance(ua, list):
            ua = " ".join(str(u) for u in ua)
        if not target or not ua:
            return {}
        status = _status_of(record)
        ip = str(_first(record, _JSON_IP) or "").split(",")[0].strip()
        return {"target": str(target), "host": str(_first(record, _JSON_HOST) or ""),
                "status": status, "method": str(method or "GET").upper(),
                "ua": str(ua), "ip": ip}
    match = _COMBINED.match(line)
    if not match or not match.group("ua"):
        return {}
    return {"target": match.group("target"), "host": match.group("vhost") or "",
            "status": int(match.group("status")),
            "method": match.group("method"), "ua": match.group("ua"), "ip": match.group("ip")}


def _open(path: str):
    if path.endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8", errors="replace")
    return open(path, "r", encoding="utf-8", errors="replace")


def _is_page(path: str) -> bool:
    # `/rent/st.louis/` — страница: точка в имени раздела не расширение файла.
    if path.endswith("/"):
        return True
    last = path.rsplit("/", 1)[-1]
    ext = last.rsplit(".", 1)[-1].lower() if "." in last else ""
    return ext in _PAGE_EXT or ext not in _FILE_EXT


def origin(site: str) -> str:
    """`https://demo.example/en/` → `https://demo.example`: корень хоста."""
    parts = urlsplit(site or "")
    if not parts.scheme or not parts.netloc:
        return (site or "").rstrip("/")
    return f"{parts.scheme}://{parts.netloc}"


def _bare_host(host: str) -> str:
    host = (host or "").lower().split(":")[0].rstrip(".")
    return host[4:] if host.startswith("www.") else host


def _public_host(host: str) -> str:
    """Хост из записи лога, если это имя сайта, а не адрес бэкенда или localhost."""
    host = str(host or "").strip().lower()
    name = host.split(":")[0].rstrip(".")
    if "." not in name or name.endswith(".local") or name.replace(".", "").isdigit():
        return ""
    return host


def read_logs(paths: list, site: str = "") -> dict:
    """
    Читает логи и собирает, какой бот какие страницы запрашивал и с каким ответом.

    Ключ страницы — тот же `url_key`, что у воронки: `/виза/` из лога и
    `/%D0%B2…/` со страницы сборки — одна страница.
    """
    if not paths:
        return {}
    # Путь из лога отсчитывается от корня хоста, а не от --site: при
    # `--site https://demo.example/en` запрос `/en/rent/` — это
    # `https://demo.example/en/rent/`, а не `…/en/en/rent/`.
    base = origin(site)
    home = _bare_host(urlsplit(base).netloc) if base else ""
    events, broken = [], []
    lines = matched = 0
    for path in paths:
        if not os.path.exists(path):
            raise SourceError(tr("Лог {a0} не найден.", a0=path))
        if os.path.isdir(path):
            raise SourceError(tr("{a0} — каталог; нужен файл лога (можно .gz).", a0=path))
        with _open(path) as fh:
            for raw in _lines(fh, path, broken):
                lines += 1
                hit = parse_line(raw)
                if not hit or hit["method"] not in ("GET", "HEAD"):
                    continue
                who = identify(hit["ua"])
                if not who:
                    continue
                target = hit["target"]
                try:
                    # Лог пишет кто угодно: сканер шлёт `GET //[evil`, и
                    # urlsplit бросал ValueError — весь doctor падал.
                    parts = urlsplit(target)
                except ValueError:
                    continue
                matched += 1
                name, operator, purpose = who
                if parts.scheme:
                    url = target.split("#")[0]
                    path_only = parts.path or "/"
                else:
                    path_only = unquote(target.split("?")[0].split("#")[0]) or "/"
                    host = _public_host(hit["host"])
                    # Хост из записи сильнее --site: запрос к staging.demo.example —
                    # не обход боевого сайта. Свой хост (с www или без) — это --site.
                    if host and (not home or _bare_host(host) != home):
                        root = f"https://{host}"
                    else:
                        root = base
                    url = (root or "") + (target.split("#")[0] if target.startswith("/") else "/" + target)
                events.append((name, operator, purpose, hit["status"], hit.get("ip", ""),
                               path_only, url, hit["method"]))
    if not matched and broken:
        raise SourceError(tr("Лог {a0} повреждён или обрезан ({a1}) — прочитать из него "
                             "ничего не удалось.", a0=broken[0][0], a1=broken[0][1]))
    if not matched:
        raise SourceError(tr(
            "В логах ({a0} строк) нет ни одного известного бота. Либо это не "
            "access-лог (нужен формат combined nginx/Apache или JSON-строки), "
            "либо User-Agent в нём не пишется.", a0=lines))
    return {"lines": lines, "bot_hits": matched, "bots": _aggregate(events),
            "events": events, "broken": broken}


def _lines(fh, path: str, broken: list):
    """Строки лога; обрезанный или битый .gz отдаёт то, что успел, и помечается."""
    try:
        for raw in fh:
            yield raw
    except (EOFError, zlib.error, OSError) as exc:
        broken.append((path, str(exc)))


def _aggregate(events: list) -> dict:
    """Сводка по ботам из отдельных запросов: страницы, ответы, robots.txt, адреса."""
    bots = {}
    for event in events:
        name, operator, purpose, status, ip, path_only, url = event[:7]
        method = event[7] if len(event) > 7 else "GET"
        bot = bots.setdefault(name, {
            "name": name, "operator": operator, "purpose": purpose,
            "hits": 0, "statuses": Counter(), "pages": {}, "robots_txt": 0, "ips": Counter(),
            "robots_errors": Counter()})
        bot["hits"] += 1
        bot["statuses"][status] += 1
        if ip:
            bot["ips"][ip] += 1
        if path_only.rstrip("/").endswith("robots.txt"):
            bot["robots_txt"] += 1
            if status >= 500:
                bot["robots_errors"][status] += 1
            continue
        if not _is_page(path_only):
            continue
        key = url_key(url.split("?")[0]) if url else path_only
        page = bot["pages"].setdefault(key, {"url": url.split("?")[0], "hits": 0,
                                             "ok": 0, "errors": Counter()})
        page["hits"] += 1
        if 300 <= status < 400 and status != 304:
            # Редирект — бот страницу не получил. Если он дошёл по нему до
            # той же страницы (`/rent/x` → `/rent/x/`), это засчитает следующий
            # запрос; если нет — страница не открыта, и это видно.
            page["errors"][status] += 1
        elif 200 <= status < 400:
            # HEAD проверяет, жив ли адрес, но тела страницы не получает.
            if method != "HEAD":
                page["ok"] += 1
        elif status:
            page["errors"][status] += 1
        else:
            bot["no_status"] = bot.get("no_status", 0) + 1
    return bots


def coverage(pages: list, logs: dict, verified: dict = None, robots: dict = None) -> dict:
    """
    Сводит логи со страницами сборки: какие страницы ИИ-поиск открыл, какие
    нет, и где бот получил ошибку на странице, которая существует.
    """
    from .publish import indexable
    from . import aeo

    if not logs:
        return {}
    display = {url_key(p.url): p.url for p in pages}
    publishable = {url_key(p.url) for p in pages if indexable(p)}
    by_purpose = {purpose: set() for purpose in PURPOSE_TITLE}
    rows, errors = [], []
    for name, bot in sorted(logs["bots"].items(), key=lambda kv: -kv[1]["hits"]):
        fetched = {k for k, v in bot["pages"].items() if v["ok"]} & publishable
        by_purpose[bot["purpose"]] |= fetched
        # Редирект на странице, которую бот потом всё же получил, — не ошибка.
        # Однажды получил — ошибка была временной, если ошибок не больше, чем
        # удачных ответов; одна удача и десяток 403 после — это новая защита.
        failed = {k: v for k, v in bot["pages"].items()
                  if k in display and v["errors"]
                  and not (v["ok"] and all(300 <= s < 400 for s in v["errors"]))
                  and not (v["ok"] and v["ok"] >= sum(v["errors"].values()))}
        statuses = bot["statuses"]
        rows.append({
            "name": name, "operator": bot["operator"], "purpose": bot["purpose"],
            "hits": bot["hits"], "pages": len(fetched), "of": len(publishable),
            "errors": sum(1 for _ in failed), "robots_txt": bot["robots_txt"],
            "forbidden": sum(n for s, n in statuses.items() if s in (401, 403)),
            "statuses": {str(s): n for s, n in sorted(statuses.items())},
            "robots_errors": {str(s): n for s, n in
                              sorted((bot.get("robots_errors") or {}).items())},
        })
        for key, page in sorted(failed.items()):
            errors.append({"bot": name, "purpose": bot["purpose"], "url": display[key],
                           "statuses": {str(s): n for s, n in sorted(page["errors"].items())}})

    ai_seen = by_purpose[AI_SEARCH] | by_purpose[AI_USER]
    notes = []
    for row in rows:
        # robots.txt самого сайта, если он прочитан: закрыт ли бот целиком.
        closed = bool(robots and robots.get("found") and aeo._search_bot_closed(
            aeo._robots_group(robots, row["name"].lower())))
        if row["purpose"] in AI_PURPOSES and closed and row["forbidden"] >= max(5, 0.5 * row["hits"]):
            notes.append(tr(
                "{a0}: {a1} из {a2} запросов получили 401/403, и robots.txt сайта "
                "тоже закрывает ему весь сайт — для этого ИИ-поиска страницы закрыты "
                "дважды", a0=row["name"], a1=row["forbidden"], a2=row["hits"]))
        elif row["purpose"] in AI_PURPOSES and closed and row["pages"]:
            notes.append(tr(
                "{a0}: robots.txt сайта закрывает ему весь сайт, а по логу он открыл "
                "{a1} стр. Настоящий бот robots.txt соблюдает — похоже, User-Agent "
                "подделан (проверит --verify-bots) или на сервере другой robots.txt",
                a0=row["name"], a1=row["pages"]))
        robots_5xx = sum(row["robots_errors"].values())
        if row["purpose"] in AI_PURPOSES and robots_5xx and robots_5xx * 2 >= row["robots_txt"]:
            notes.append(tr(
                "{a0}: robots.txt ответил ему {a1} ({a2} из {a3} запросов). Ответ 5xx "
                "на robots.txt краулеры читают как «сайт обходить нельзя»",
                a0=row["name"], a1=", ".join(row["robots_errors"]), a2=robots_5xx,
                a3=row["robots_txt"]))
        # Массовый 403 ИИ-боту — почти всегда защита CDN, а не robots.txt:
        # Cloudflare с 2025 года блокирует ИИ-краулеров по умолчанию.
        if row["purpose"] in AI_PURPOSES and not closed and row["forbidden"] >= max(5, 0.5 * row["hits"]):
            notes.append(tr(
                "{a0}: {a1} из {a2} запросов получили 401/403. Похоже, его отсекает "
                "защита CDN или WAF, а не robots.txt (Cloudflare блокирует ИИ-ботов "
                "по умолчанию) — страницы для этого ИИ-поиска закрыты, хотя robots.txt "
                "их разрешает", a0=row["name"], a1=row["forbidden"], a2=row["hits"]))
    unread = sum(bot.get("no_status", 0) for bot in logs["bots"].values())
    if unread:
        notes.append(tr(
            "в {a0} запрос(ах) ботов к страницам не нашёлся код ответа — открыл ли "
            "бот эти страницы, по логу не понять, и в шаг «открыто» они не "
            "засчитаны. Проверь, в каком поле лог пишет статус", a0=unread))
    if not any(r["purpose"] in AI_PURPOSES for r in rows):
        notes.append(tr(
            "в логах нет ни одного бота ИИ-поиска (OAI-SearchBot, Claude-SearchBot, "
            "PerplexityBot) и ни одного визита по запросу человека. Для ИИ-ответов "
            "сайт пока невидим — проверь robots.txt и защиту CDN"))
    for path, _reason in logs.get("broken") or ():
        notes.append(tr("лог {a0} обрезан или повреждён — прочитано только то, что "
                        "было до места поломки", a0=os.path.basename(path)))
    if verified is None:
        notes.append(tr(
            "Бот определён по User-Agent, а его может подделать кто угодно. Адреса "
            "не проверялись — это делает --verify-bots (ходит в сеть)"))
    return {
        "bots": rows,
        "errors": errors,
        "fetched": {purpose: sorted(display[k] for k in keys)
                    for purpose, keys in by_purpose.items()},
        "ai_not_fetched": sorted(display[k] for k in publishable - ai_seen),
        "ai_fetched_count": len(ai_seen),
        "publishable": len(publishable),
        "lines": logs["lines"],
        "notes": notes,
        "verified": verified,
    }


# ── подлинность ботов ──────────────────────────────────────────────────────────

# Опубликованные операторами диапазоны адресов (формат {"prefixes": [{"ipv4Prefix"…}]}).
RANGES = {
    "GPTBot": "https://openai.com/gptbot.json",
    "OAI-SearchBot": "https://openai.com/searchbot.json",
    "ChatGPT-User": "https://openai.com/chatgpt-user.json",
    "PerplexityBot": "https://www.perplexity.com/perplexitybot.json",
    "Perplexity-User": "https://www.perplexity.com/perplexity-user.json",
    "Googlebot": "https://developers.google.com/static/search/apis/ipranges/googlebot.json",
    "bingbot": "https://www.bing.com/toolbox/bingbot.json",
}
# Обратный DNS с прямым подтверждением — там, где оператор описывает такую проверку.
RDNS = {
    "Googlebot": ("googlebot.com", "google.com"),
    "bingbot": ("search.msn.com",),
    "Applebot": ("applebot.apple.com",),
    "YandexAdditional": ("yandex.ru", "yandex.net", "yandex.com"),
    "YandexBot": ("yandex.ru", "yandex.net", "yandex.com"),
}


def _prefixes(data) -> list:
    import ipaddress
    out = []
    for item in (data or {}).get("prefixes") or ():
        for key in ("ipv4Prefix", "ipv6Prefix"):
            if isinstance(item, dict) and item.get(key):
                try:
                    out.append(ipaddress.ip_network(item[key], strict=False))
                except ValueError:
                    pass
    return out


def _fetch_ranges(url: str, timeout: int = 15):
    from .core import request
    with urllib.request.urlopen(request(url), timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _rdns_ok(ip: str, domains: tuple) -> bool:
    """Имя по адресу из домена оператора, и это имя ведёт обратно на тот же адрес."""
    import socket
    try:
        host = socket.gethostbyaddr(ip)[0].rstrip(".").lower()
    except (OSError, UnicodeError):
        return False
    if not any(host == d or host.endswith("." + d) for d in domains):
        return False
    try:
        return ip in socket.gethostbyname_ex(host)[2]
    except (OSError, UnicodeError):
        return False


def verify(logs: dict, fetch=None, rdns=None) -> dict:
    """
    Подлинен ли каждый адрес, с которого пришёл бот: в опубликованных
    диапазонах оператора или подтверждён DNS. Ходит в сеть — только по флагу.

    Возвращает {бот: {"method", "genuine", "spoofed", "unknown", "spoofed_hits"}}
    и множество поддельных пар (бот, адрес) под ключом "_spoofed".
    """
    import ipaddress
    fetch = fetch or _fetch_ranges
    rdns = rdns or _rdns_ok
    out, spoofed = {}, set()
    for name, bot in sorted((logs or {}).get("bots", {}).items()):
        ips = bot.get("ips") or {}
        if not ips:
            continue
        nets, method = None, ""
        if name in RANGES:
            try:
                nets = _prefixes(fetch(RANGES[name]))
                method = "ranges" if nets else ""
            except (OSError, ValueError, TimeoutError, http.client.HTTPException):
                nets = None
        row = {"method": method, "genuine": 0, "spoofed": 0, "unknown": 0, "spoofed_hits": 0}
        for ip, hits in ips.items():
            try:
                addr = ipaddress.ip_address(ip)
            except ValueError:
                row["unknown"] += 1
                continue
            if nets:
                verdict = any(addr in net for net in nets)
            elif name in RDNS:
                row["method"] = "dns"
                verdict = rdns(ip, RDNS[name])
            else:
                row["unknown"] += 1
                continue
            if verdict:
                row["genuine"] += 1
            else:
                row["spoofed"] += 1
                row["spoofed_hits"] += hits
                spoofed.add((name, ip))
        out[name] = row
    out["_spoofed"] = spoofed
    return out


def without_spoofed(logs: dict, spoofed: set) -> dict:
    """Те же логи без запросов с поддельных адресов — цифры по ботам честнее."""
    if not spoofed:
        return logs
    events = [e for e in logs["events"] if (e[0], e[4]) not in spoofed]
    return {**logs, "events": events, "bots": _aggregate(events),
            "bot_hits": len(events)}


# ── проверка по User-Agent (`doctor --probe-bots`) ─────────────────────────────

# Обычный браузер — точка отсчёта: что сайт отдаёт человеку.
PROBE_BROWSER = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                 "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
# Боты, которыми представляется проверка. Google-Extended и Applebot-Extended —
# только имена в robots.txt (`ROBOTS_ONLY`): таким User-Agent никто не ходит.
PROBE_AGENTS = (
    ("OAI-SearchBot", "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36; compatible; "
                      "OAI-SearchBot/1.4; +https://openai.com/searchbot"),
    ("ChatGPT-User", "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; "
                     "ChatGPT-User/1.0; +https://openai.com/bot"),
    ("PerplexityBot", "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; "
                      "PerplexityBot/1.0; +https://perplexity.ai/perplexitybot)"),
    ("ClaudeBot", "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; "
                  "ClaudeBot/1.0; +claudebot@anthropic.com)"),
    ("Claude-User", "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; "
                    "Claude-User/1.0; +Claude-User@anthropic.com)"),
    ("bingbot", "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; "
                "bingbot/2.0; +http://www.bing.com/bingbot.htm) Chrome/131.0.0.0 Safari/537.36"),
)
# Ответы, которыми CDN и защита от ботов отказывают: запрет, «слишком часто»,
# «сервис недоступен» (так Cloudflare отдаёт проверку браузера).
REFUSED = (401, 403, 429, 503)
_CHALLENGE = re.compile(r"just a moment|attention required|checking your browser|"
                        r"verify you are human|are you a robot|ddos-guard|"
                        r"один момент|проверка браузера|вы не робот", re.I)
PROBE_VERDICT = {
    "same": N_("как у браузера"),
    "blocked": N_("браузер прошёл, а этот User-Agent — нет: похоже, CDN или защита от "
                  "ботов не пускают бота"),
    "differs": N_("ответ не такой, как у браузера"),
    "inconclusive": N_("браузеру тоже отказано — сравнивать не с чем"),
    "no-answer": N_("нет ответа"),
}
_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
PROBE_CAVEAT = N_(
    "Проверка шла с вашего адреса с подставленным User-Agent. CDN и защита от ботов "
    "(Cloudflare и другие) узнают настоящих ботов по IP, поэтому результат может ошибаться "
    "в обе стороны: поддельного бота блокируют, когда настоящий проходит, и пропускают, "
    "когда настоящего не пускают. Подтверждение — в логах CDN или файрвола; главный "
    "источник о ботах — --logs.")


def _fetch_as(url: str, agent: str, timeout: int = 15) -> tuple:
    """
    (код, заголовки, начало страницы) для одного User-Agent. Редиректы
    проходятся: проверка браузера бывает и после перехода на `/en/`. Код ответа
    с ошибкой — тоже ответ: у страницы проверки CDN есть заголовок и <title>.
    """
    import urllib.error
    headers = {"User-Agent": agent,
               "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8"}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers),
                                    timeout=timeout) as resp:
            return resp.status, dict(resp.headers), resp.read(65536).decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        try:
            body = error.read(65536).decode("utf-8", "replace")
        except Exception:
            body = ""
        return error.code, dict(error.headers or {}), body


def _probe_row(name: str, agent: str, url: str, fetch) -> dict:
    row = {"name": name, "user_agent": agent, "status": None, "challenge": False,
           "title": "", "error": ""}
    try:
        status, headers, body = fetch(url, agent)
    except (OSError, ValueError, http.client.HTTPException) as exc:
        row["error"] = str(exc) or exc.__class__.__name__
        return row
    lowered = {str(k).lower(): str(v) for k, v in (headers or {}).items()}
    found = _TITLE.search(body or "")
    title = " ".join(found.group(1).split())[:120] if found else ""
    row.update(status=status, title=title,
               # `cf-mitigated: challenge` Cloudflare ставит на страницу проверки.
               challenge=bool(lowered.get("cf-mitigated") or _CHALLENGE.search(title)))
    return row


def _passes(row: dict) -> bool:
    return bool(row.get("status")) and row["status"] < 400 and not row.get("challenge")


def probe_bots(site: str, fetch=None) -> dict:
    """
    Главная страница глазами браузера и глазами ботов ИИ: один запрос на каждый
    User-Agent. Ходит в сеть — только по флагу `doctor --probe-bots`.

    Вердикт по боту: `same` — ответ как у браузера; `blocked` — браузер прошёл,
    а бот получил отказ или страницу проверки; `differs` — оба прошли, но коды
    разные; `inconclusive` — браузеру и самому отказали, сравнивать не с чем;
    `no-answer` — запрос не дошёл.
    """
    from urllib.parse import urlsplit, urlunsplit
    fetch = fetch or _fetch_as
    parts = urlsplit(site or "")
    url = urlunsplit((parts.scheme, parts.netloc, parts.path or "/", "", ""))
    browser = _probe_row("browser", PROBE_BROWSER, url, fetch)
    bots = []
    for name, agent in PROBE_AGENTS:
        row = _probe_row(name, agent, url, fetch)
        if row["status"] is None:
            row["verdict"] = "no-answer"
        elif not _passes(browser):
            row["verdict"] = "differs" if _passes(row) else "inconclusive"
        elif not _passes(row):
            row["verdict"] = "blocked"
        elif row["status"] != browser["status"]:
            row["verdict"] = "differs"
        else:
            row["verdict"] = "same"
        bots.append(row)
    return {"url": url, "browser": browser, "bots": bots,
            "blocked": [b["name"] for b in bots if b["verdict"] == "blocked"],
            "caveat": tr(PROBE_CAVEAT)}
