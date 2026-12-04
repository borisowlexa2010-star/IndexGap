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
import json
import os
import re
import zlib
from collections import Counter
from urllib.parse import unquote, urlsplit

from . import refdata
from . import ai_browsers
from .core import SourceError, bare_host, url_key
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

# Реестр ботов — справочные данные (`indexgap/data/bots.json`): у каждого бота
# подстрока User-Agent, оператор, назначение, индекс, который он кормит
# (google, bing, yandex, openai…), страница поставщика (`source_url`) и дата
# сверки с ней (`verified_at`). Состав ботов меняется быстрее кода.
_REGISTRY = refdata.load("bots.json")
REGISTRY = tuple(dict(b) for b in _REGISTRY["bots"])

# (подстрока User-Agent, имя бота, оператор, назначение). Порядок важен:
# более длинное имя проверяется раньше того, что в нём содержится.
# YandexAdditional по документации Яндекса «не совершает запросов для
# индексирования»: это правило robots.txt, а страницы забирает YandexBot.
# Строка User-Agent у него описана, поэтому в логах он узнаётся — но как имя
# из robots.txt (`ROBOTS_ONLY`), а не как отдельный обходчик.
BOTS = tuple((b["token"], b["name"], b["operator"], b["purpose"])
             for b in REGISTRY if b.get("token"))

# Индекс, который кормит бот: по нему другие команды группируют ботов.
INDEX = {b["name"]: b["index"] for b in REGISTRY}


def index_of(name: str) -> str:
    """Индекс бота по имени (`google`, `bing`, `openai`…) или пустая строка."""
    return INDEX.get(name, "")


def registry() -> list:
    """Реестр ботов целиком — копия, чтобы правка снаружи не меняла данные."""
    return [dict(b) for b in REGISTRY]


# User-Agent Baiduspider, как его описывает сам Baidu
# (https://www.baidu.com/search/spider.html): ПК и мобильная версии.
BAIDU_USER_AGENTS = (
    "Mozilla/5.0 (compatible; Baiduspider/2.0; +http://www.baidu.com/search/spider.html)",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 9_1 like Mac OS X) AppleWebKit/601.1.46 "
    "(KHTML, like Gecko) Version/9.0 Mobile/13B143 Safari/601.1 (compatible; "
    "Baiduspider-render/2.0; +http://www.baidu.com/search/spider.html)",
)

AI_PURPOSES = (AI_SEARCH, AI_USER)

# Имена, которые бывают только в robots.txt: своего робота у них нет, страницы
# забирают Googlebot и Applebot, а запрет решает, можно ли брать их для ИИ.
# В логах их не увидеть, и представляться ими при проверке бессмысленно.
ROBOTS_ONLY = tuple(b["name"] for b in REGISTRY if b.get("robots_only"))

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
# Время и источник перехода. `EdgeStartTimestamp` Cloudflare Logpush пишет в
# формате задания: unixnano (по умолчанию в API), unix, rfc3339 (по умолчанию в
# панели), rfc3339ms, rfc3339ns.
_JSON_TIME = ("EdgeStartTimestamp", "timestamp", "@timestamp", "time")
_JSON_REFERER = ("ClientRequestReferer", "referer", "referrer", "http_referer",
                 "cs(Referer)")
_JSON_IP = ("clientIp", "ClientIP", "client_ip", "remote_addr", "remoteAddr", "remoteIp",
            "remote_ip", "ip",
            "c-ip", "realIp", "x_forwarded_for")
_JSON_REFERER = ("referer", "referrer", "http_referer", "http_referrer", "Referer", "Referrer",
                 "ClientRequestReferer", "cs(Referer)", "requestReferer", "refererUrl")
# Время запроса: `crawlers --import raw` раскладывает визиты по дням.
_JSON_TIME = ("time", "timestamp", "@timestamp", "EdgeStartTimestamp", "time_local",
              "time_iso8601", "date", "datetime", "ts")
# Не человек, хоть и не из списка ботов: сканеры, мониторинг, библиотеки.
_NOT_A_PERSON = re.compile(r"bot|crawl|spider|slurp|fetch|headless|python|curl|wget|"
                           r"httpclient|go-http|java/|okhttp|scrapy|monitor|preview", re.I)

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


_FRACTION = re.compile(r"(\.\d{1,6})\d*")


def log_time(value) -> str:
    """
    Время записи лога → `2026-02-17T23:52:01Z` (UTC) или пустая строка.

    Число — секунды, миллисекунды, микросекунды или наносекунды (по величине:
    Logpush `unix` и `unixnano`); строка — RFC 3339 с долями секунды любой
    длины (`rfc3339ms`, `rfc3339ns`) или время combined-лога
    `17/Feb/2026:23:52:01 +0000`.
    """
    from datetime import datetime, timezone
    if isinstance(value, bool) or value in (None, ""):
        return ""
    stamp = None
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = None
    try:
        if number is not None:
            # Секунды 2001–5138 года — меньше 1e11; дальше миллисекунды и т. д.
            for limit, divisor in ((1e17, 1e9), (1e14, 1e6), (1e11, 1e3)):
                if abs(number) >= limit:
                    number /= divisor
                    break
            stamp = datetime.fromtimestamp(number, tz=timezone.utc)
        else:
            text = str(value).strip()
            if "/" in text and ":" in text:
                stamp = datetime.strptime(text, "%d/%b/%Y:%H:%M:%S %z")
            else:
                text = _FRACTION.sub(r"\1", text.replace("Z", "+00:00").replace("z", "+00:00"))
                stamp = datetime.fromisoformat(text.replace(" ", "T", 1))
                if stamp.tzinfo is None:
                    stamp = stamp.replace(tzinfo=timezone.utc)
    except (ValueError, OverflowError, OSError):
        return ""
    stamp = stamp.astimezone(timezone.utc)
    if not 2000 <= stamp.year <= 2100:
        return ""
    return stamp.strftime("%Y-%m-%dT%H:%M:%SZ")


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
        referer = _first(record, _JSON_REFERER)
        if not referer and isinstance(headers, dict):
            referer = next((v for k, v in headers.items()
                            if str(k).lower() in ("referer", "referrer") and v), None)
        if isinstance(referer, list):
            referer = referer[0] if referer else ""
        if not target or not ua:
            return {}
        status = _status_of(record)
        ip = str(_first(record, _JSON_IP) or "").split(",")[0].strip()
        hit = {"target": str(target), "host": str(_first(record, _JSON_HOST) or ""),
               "status": status, "method": str(method or "GET").upper(),
               "ua": str(ua), "ip": ip, "time": log_time(_first(record, _JSON_TIME)),
               "referer": str(referer or "")}
        hit.update(_signature_headers(record))
        return hit
    match = _COMBINED.match(line)
    if not match or not match.group("ua"):
        return {}
    return {"target": match.group("target"), "host": match.group("vhost") or "",
            "status": int(match.group("status")),
            "method": match.group("method"), "ua": match.group("ua"), "ip": match.group("ip"),
            "time": log_time(match.group("time")),
            "referer": "" if match.group("referer") in (None, "-") else match.group("referer")}


# Заголовки Web Bot Auth. Целиком заголовки запроса пишут немногие: Caddy
# (`request.headers`), Cloudflare Logpush с пользовательскими полями
# (`RequestHeaders`), свой JSON-формат nginx (`$http_signature_agent`).
_JSON_HEADERS = ("headers", "RequestHeaders", "requestHeaders", "request_headers")
_SIG_FIELDS = {
    "sig_agent": ("signature-agent", "signature_agent", "http_signature_agent", "signatureagent"),
    "sig_input": ("signature-input", "signature_input", "http_signature_input", "signatureinput"),
}


def _signature_headers(record: dict) -> dict:
    """`Signature-Agent` и `Signature-Input` из JSON-строки лога, если они там есть."""
    found = {}
    sources = [record] + [record[n] for n in _JSON_HEADERS if isinstance(record.get(n), dict)]
    for source in sources:
        for key, value in source.items():
            flat = str(key).lower()
            for field, names in _SIG_FIELDS.items():
                if flat in names and field not in found and value not in (None, "", "-", []):
                    if isinstance(value, (list, tuple)):
                        value = value[0] if value else ""
                    found[field] = str(value)
    return found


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


_bare_host = bare_host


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
    events, broken, referred, agents, mapped = [], [], [], [], []
    lines = matched = header_lines = 0
    first = last = ""
    for path in paths:
        if not os.path.exists(path):
            raise SourceError(tr("Лог {a0} не найден.", a0=path))
        if os.path.isdir(path):
            raise SourceError(tr("{a0} — каталог; нужен файл лога (можно .gz).", a0=path))
        with _open(path) as fh:
            for raw in _lines(fh, path, broken):
                lines += 1
                hit = parse_line(raw)
                stamp = hit.get("time") if hit else ""
                if stamp:
                    first = min(first or stamp, stamp)
                    last = max(last, stamp)
                if hit.get("sig_agent") or hit.get("sig_input"):
                    header_lines += 1
                if not hit or hit["method"] not in ("GET", "HEAD"):
                    continue
                who = identify(hit["ua"])
                agent = ai_browsers.identify(hit["ua"], hit.get("sig_agent", ""),
                                             hit.get("sig_input", ""))
                # Агент ИИ-браузера — отдельная группа: не краулер и не человек.
                # Краулер с подписью (`GPTBot` с Signature-Agent) остаётся краулером.
                if agent and (agent["how"] == "ua" or not who):
                    located = _locate(hit["target"], hit["host"], base, home)
                    if located:
                        path_only, url = located
                        key = url_key(url.split("?")[0]) if url and _is_page(path_only) else ""
                        agents.append((agent, path_only, key, hit["status"], hit["method"]))
                    continue
                if not who:
                    came = _from_assistant(hit)
                    if came:
                        referred.append(came)
                    else:
                        came = _from_map(hit)
                        if came:
                            mapped.append(came)
                    continue
                located = _locate(hit["target"], hit["host"], base, home)
                if not located:
                    continue
                matched += 1
                name, operator, purpose = who
                path_only, url = located
                events.append((name, operator, purpose, hit["status"], hit.get("ip", ""),
                               path_only, url, hit["method"], bool(agent)))
    if not matched and not referred and not mapped and not agents and broken:
        raise SourceError(tr("Лог {a0} повреждён или обрезан ({a1}) — прочитать из него "
                             "ничего не удалось.", a0=broken[0][0], a1=broken[0][1]))
    if not matched and not referred and not mapped and not agents:
        raise SourceError(tr(
            "В логах ({a0} строк) нет ни одного известного бота. Либо это не "
            "access-лог (нужен формат combined nginx/Apache или JSON-строки), "
            "либо User-Agent в нём не пишется.", a0=lines))
    return {"lines": lines, "bot_hits": matched, "bots": _aggregate(events),
            "events": events, "broken": broken, "ai_referrals": _referrals(referred),
            "map_referrals": _map_referrals(mapped),
            "agent_events": agents,
            "ai_agents": ai_browsers.summary(agents, header_lines),
            "period": {"first": first, "last": last} if first else None}


def _locate(target: str, host: str, base: str, home: str) -> tuple:
    """(путь, полный адрес) запроса из лога; пустой кортеж — адрес не разобрать."""
    try:
        # Лог пишет кто угодно: сканер шлёт `GET //[evil`, и
        # urlsplit бросал ValueError — весь doctor падал.
        parts = urlsplit(target)
    except ValueError:
        return ()
    if parts.scheme:
        return parts.path or "/", target.split("#")[0]
    path_only = unquote(target.split("?")[0].split("#")[0]) or "/"
    host = _public_host(host)
    # Хост из записи сильнее --site: запрос к staging.demo.example —
    # не обход боевого сайта. Свой хост (с www или без) — это --site.
    if host and (not home or _bare_host(host) != home):
        root = f"https://{host}"
    else:
        root = base
    url = (root or "") + (target.split("#")[0] if target.startswith("/") else "/" + target)
    return path_only, url


def _from_assistant(hit: dict) -> tuple:
    """
    Переход человека из ИИ-ассистента: (ассистент, путь) или пустой кортеж.

    Только запрос страницы браузером: картинки и скрипты несут реферер своей же
    страницы, а сканеры и библиотеки — не люди, даже если реферер подставлен.
    """
    from . import analytics
    if hit["method"] != "GET" or _NOT_A_PERSON.search(hit["ua"] or ""):
        return ()
    status = hit.get("status") or 0
    if status >= 400:
        return ()
    target = hit["target"]
    try:
        path = urlsplit(target).path or "/"
    except ValueError:
        return ()
    if not _is_page(path):
        return ()
    name = analytics.classify(hit.get("referer") or "", target)
    return (name, unquote(path)) if name else ()


def _from_map(hit: dict) -> tuple:
    """Переход человека с карты (data/maps.json): (карта, путь) или пустой кортеж."""
    from . import maps
    if hit["method"] != "GET" or _NOT_A_PERSON.search(hit["ua"] or ""):
        return ()
    if (hit.get("status") or 0) >= 400:
        return ()
    target = hit["target"]
    try:
        path = urlsplit(target).path or "/"
    except ValueError:
        return ()
    if not _is_page(path):
        return ()
    name = maps.classify(hit.get("referer") or "", target)
    return (name, unquote(path)) if name else ()


def _map_referrals(mapped: list) -> dict:
    """Сводка переходов людей с карт: по картам и по страницам входа."""
    by_map = Counter(name for name, _ in mapped)
    pages = Counter(path for _, path in mapped)
    return {"total": len(mapped),
            "maps": [{"name": n, "visits": c} for n, c in by_map.most_common()],
            "pages": [{"path": p, "visits": c} for p, c in pages.most_common(20)]}


def _referrals(referred: list) -> dict:
    """Сводка переходов людей из ИИ: по ассистентам и по страницам входа."""
    by_assistant = Counter(name for name, _ in referred)
    pages = Counter(path for _, path in referred)
    return {"total": len(referred),
            "assistants": [{"name": n, "visits": c} for n, c in by_assistant.most_common()],
            "pages": [{"path": p, "visits": c} for p, c in pages.most_common(20)]}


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
        if len(event) > 8 and event[8]:
            # Краулер прислал подпись Web Bot Auth (не проверенную здесь).
            bot["signed"] = bot.get("signed", 0) + 1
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
            "signed": bot.get("signed", 0),
            "statuses": {str(s): n for s, n in sorted(statuses.items())},
            "robots_errors": {str(s): n for s, n in
                              sorted((bot.get("robots_errors") or {}).items())},
        })
        for key, page in sorted(failed.items()):
            errors.append({"bot": name, "purpose": bot["purpose"], "url": display[key],
                           "statuses": {str(s): n for s, n in sorted(page["errors"].items())}})

    # Страницы, которые открыли агенты ИИ-браузеров, — тоже «ИИ открыл
    # страницу для человека», хоть в таблице краулеров их и нет.
    agent_seen = {key for _a, _p, key, status, method in logs.get("agent_events") or ()
                  if key and method == "GET" and 200 <= status < 300} & publishable
    ai_seen = by_purpose[AI_SEARCH] | by_purpose[AI_USER] | agent_seen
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
        # Массовый 403 ИИ-боту — почти всегда защита CDN, а не robots.txt. У
        # Cloudflare с июля 2026 года ИИ-трафик делится на Search, Agent и
        # Training, и каждое поведение блокируется отдельно (Security → Settings →
        # AI Crawler and Agent access policies; раньше — один переключатель
        # «Block AI bots»).
        if row["purpose"] in AI_PURPOSES and not closed and row["forbidden"] >= max(5, 0.5 * row["hits"]):
            notes.append(tr(
                "{a0}: {a1} из {a2} запросов получили 401/403. Похоже, его отсекает "
                "защита CDN или WAF, а не robots.txt (у Cloudflare — политики AI "
                "Crawler and Agent access и AI Crawl Control) — страницы для этого "
                "ИИ-поиска закрыты, хотя robots.txt их разрешает",
                a0=row["name"], a1=row["forbidden"], a2=row["hits"]))
    unread = sum(bot.get("no_status", 0) for bot in logs["bots"].values())
    if unread:
        notes.append(tr(
            "в {a0} запрос(ах) ботов к страницам не нашёлся код ответа — открыл ли "
            "бот эти страницы, по логу не понять, и в шаг «открыто» они не "
            "засчитаны. Проверь, в каком поле лог пишет статус", a0=unread))
    if not any(r["purpose"] in AI_PURPOSES for r in rows) and not logs.get("agent_events"):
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
        "agent_fetched": sorted(display[k] for k in agent_seen),
        "publishable": len(publishable),
        "lines": logs["lines"],
        "period": logs.get("period"),
        "notes": notes,
        "verified": verified,
    }


# ── подлинность ботов ──────────────────────────────────────────────────────────

# Опубликованные операторами диапазоны адресов (формат {"prefixes": [{"ipv4Prefix"…}]})
# и обратный DNS с прямым подтверждением — там, где оператор описывает такую
# проверку. Всё из `bots.json`, с источником у каждого бота.
RANGES = {b["name"]: b["ip_ranges"] for b in REGISTRY if b.get("ip_ranges")}
RDNS = {b["name"]: tuple(b["rdns"]) for b in REGISTRY if b.get("rdns")}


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
    import urllib.request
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
    import http.client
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
# Боты, которыми представляется проверка: все, у кого в `bots.json` есть полная
# строка User-Agent. Google-Extended и Applebot-Extended — только имена в
# robots.txt (`ROBOTS_ONLY`): таким User-Agent никто не ходит.
PROBE_AGENTS = tuple((b["name"], b.get("user_agent") or b["probe_user_agent"])
                     for b in REGISTRY
                     if (b.get("user_agent") or b.get("probe_user_agent"))
                     and not b.get("robots_only"))
# Ответы, которыми CDN и защита от ботов отказывают: запрет, «слишком часто»,
# «сервис недоступен» (так Cloudflare отдаёт проверку браузера).
REFUSED = (401, 403, 429, 503)
# Заголовки ответа, которые проверка сохраняет: по ним видно хостинг.
PROBE_HEADERS = ("server", "x-vercel-id", "x-vercel-cache")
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
    import urllib.request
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
    import http.client
    row = {"name": name, "user_agent": agent, "status": None, "challenge": False,
           "title": "", "error": ""}
    if name in INDEX:
        row["index"] = INDEX[name]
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
    # Заголовки, по которым видно хостинг (`doctor --market CN`, `cn-host-risk`):
    # запрос уже сделан, второго ради них не нужно.
    kept = {k: lowered[k] for k in PROBE_HEADERS if k in lowered}
    if kept:
        row["headers"] = kept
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


# ── robots.txt на сайте и в сборке (`doctor --probe-robots`) ──────────────────

# Боты обучения: их Disallow — решение про обучение (его и пишет управляемый
# robots.txt Cloudflare).
_TRAINING_AGENTS = ("gptbot", "claudebot", "ccbot", "google-extended",
                    "applebot-extended", "bytespider", "amazonbot", "meta-externalagent",
                    "mistralai-training")
_MANAGED = re.compile(r"#\s*BEGIN Cloudflare Managed content", re.I)
MIXED_PURPOSE_WARNING = N_(
    "Сайт за Cloudflare, и robots.txt на сайте запрещает обучение моделей. Действие, "
    "выбранное в Cloudflare для Training, применяется и к краулерам смешанного "
    "назначения — тем, что собирают и поиск, и обучение: если там стоит Block, а не "
    "Disallow, такие краулеры получают отказ на границе, а не только строку в "
    "robots.txt. Проверь Security → Settings → AI Crawler and Agent access policies "
    "и AI Crawl Control, а в --logs — нет ли 403 у Googlebot, bingbot и Applebot.")


def _fetch_robots(url: str, timeout: int = 15) -> tuple:
    """(код, заголовки, текст) robots.txt; ответ с ошибкой — тоже ответ."""
    import urllib.request
    import urllib.error
    from .core import request
    try:
        with urllib.request.urlopen(request(url), timeout=timeout) as resp:
            return resp.status, dict(resp.headers), resp.read(512 * 1024).decode(
                "utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers or {}), ""


def _robots_lines(text: str) -> list:
    """Строки-директивы без комментариев и пустых: сравнение по смыслу, а не по пробелам."""
    out = []
    for raw in (text or "").splitlines():
        line = raw.split("#", 1)[0].strip()
        if line:
            field, sep, value = line.partition(":")
            out.append(f"{field.strip().lower()}: {value.strip()}" if sep else line)
    return out


def _robots_diff(mine: list, theirs: list) -> tuple:
    """
    (добавлено на сайте, пропало на сайте) — строки по порядку, блоками.

    Блок, который Cloudflare ставит перед файлом сайта, выходит одним куском
    добавленных строк, а сам файл сайта — совпадением.
    """
    import difflib
    added, removed = [], []
    matcher = difflib.SequenceMatcher(a=mine, b=theirs, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag in ("delete", "replace"):
            removed += mine[i1:i2]
        if tag in ("insert", "replace"):
            added += theirs[j1:j2]
    return added, removed


def _robots_summary(result: dict) -> list:
    """Что сказать о robots.txt хоста — одни и те же строки в консоли, HTML и JSON."""
    if result["status"] is None:
        return [tr("нет ответа: {a0}", a0=result.get("error") or "—")]
    lines = []
    if result["cloudflare"]:
        lines.append(tr("Сайт отдаёт Cloudflare ({a0}).", a0=", ".join(result["cloudflare_by"])))
    if result["status"] != 200:
        lines.append(tr("robots.txt на сайте ответил {a0} — поисковики читают такой ответ "
                        "иначе, чем файл", a0=result["status"]))
    if result["managed"]:
        lines.append(tr("В robots.txt на сайте есть блок «BEGIN Cloudflare Managed content»: "
                        "Cloudflare ставит его перед файлом сайта (управляемый robots.txt, "
                        "Bot Preference Sync). В сборке этих строк нет — правятся они в "
                        "настройках Cloudflare, а не в проекте"))
    if result["same"] is False:
        lines.append(tr("robots.txt на сайте отличается от robots.txt сборки: строк добавлено "
                        "{a0}, пропало {a1}", a0=len(result["added"]),
                        a1=len(result["removed"])))
    elif result["same"]:
        lines.append(tr("robots.txt на сайте совпадает с robots.txt сборки"))
    return lines


def probe_robots(site: str, robots_path: str = "", fetch=None) -> dict:
    """
    robots.txt хоста по сети против robots.txt сборки. Ходит в сеть — только по
    флагу `doctor --probe-robots`.

    Cloudflare узнаётся по заголовкам `server: cloudflare` и `cf-ray`. Его
    управляемый robots.txt (Bot Preference Sync) ставит перед файлом сайта
    свой блок `# BEGIN Cloudflare Managed content` со строкой `Content-Signal`
    и Disallow для ботов обучения — в сборке этих строк нет, и проверка файла
    сборки о них не знает. Здесь видна разница и находки по `Content-Signal`
    живого файла.
    """
    import http.client
    from urllib.parse import urlsplit
    from . import aeo
    fetch = fetch or _fetch_robots
    parts = urlsplit(site or "")
    url = f"{parts.scheme or 'https'}://{parts.netloc}/robots.txt"
    result = {"url": url, "status": None, "error": "", "cloudflare": False,
              "cloudflare_by": [], "managed": False, "same": None,
              "added": [], "removed": [], "issues": [], "notes": [],
              "training_blocked": False, "warning": "", "summary": []}
    try:
        status, headers, body = fetch(url)
    except (OSError, ValueError, http.client.HTTPException) as exc:
        result["error"] = str(exc) or exc.__class__.__name__
        result["summary"] = _robots_summary(result)
        return result
    lowered = {str(k).lower(): str(v) for k, v in (headers or {}).items()}
    by = []
    if "cloudflare" in lowered.get("server", "").lower():
        by.append("server: cloudflare")
    if lowered.get("cf-ray"):
        by.append("cf-ray")
    body = body if status == 200 else ""
    result.update(status=status, cloudflare=bool(by), cloudflare_by=by,
                  managed=bool(_MANAGED.search(body)))
    if robots_path and os.path.isdir(robots_path) and os.path.isfile(robots_path + ".body"):
        robots_path += ".body"
    if robots_path and os.path.isfile(robots_path):
        from .core import read_text
        try:
            local_text, _ = read_text(robots_path)
        except SourceError:
            local_text = None
        if local_text is not None:
            mine, theirs = _robots_lines(local_text), _robots_lines(body)
            result["added"], result["removed"] = _robots_diff(mine, theirs)
            result["same"] = not result["added"] and not result["removed"]
    if status == 200:
        live = aeo.parse_robots(body)
        result["issues"] = [list(i) for i in aeo.check_content_signals(live)]
        result["notes"] = aeo.content_signal_notes(live)
        rules, signals = live.get("rules") or {}, live.get("signals") or {}
        result["training_blocked"] = (
            any(s.get("ai-train") == "no" for s in signals.values())
            or any(aeo._blocks_everything(rules[a]) for a in _TRAINING_AGENTS if a in rules))
    if result["cloudflare"] and result["training_blocked"]:
        result["warning"] = tr(MIXED_PURPOSE_WARNING)
    result["summary"] = _robots_summary(result)
    return result
def blocked_issues(probe: dict) -> list:
    """
    `bot-blocked-cdn`: браузер прошёл, а бот с тем же запросом получил 403/429/503
    или страницу проверки. Одна находка на бота, адрес — проверенная главная.
    Боты поиска и ИИ-поиска — warning: закрыт путь в индекс; боты обучения — info.
    """
    out = []
    purposes = {b["name"]: b["purpose"] for b in REGISTRY}
    for row in (probe or {}).get("bots") or ():
        if row.get("verdict") != "blocked":
            continue
        answer = str(row.get("status") or "")
        if row.get("challenge"):
            answer = (answer + " " + tr("проверка браузера")).strip()
        index = row.get("index") or index_of(row["name"]) or "—"
        if purposes.get(row["name"]) == TRAINING:
            out.append(("info", probe["url"], "bot-blocked-cdn", tr(
                "{a0} (индекс {a1}): браузер получил страницу, а этот бот — {a2}. Это бот "
                "обучения, на индекс и ответы сегодня он не влияет; если закрывать его не "
                "собирались — проверь правила CDN", a0=row["name"], a1=index, a2=answer)))
        else:
            out.append(("warning", probe["url"], "bot-blocked-cdn", tr(
                "{a0} (индекс {a1}): браузер получил страницу, а этот бот — {a2}. Похоже, "
                "его не пускает CDN или защита от ботов, хотя robots.txt тут ни при чём",
                a0=row["name"], a1=index, a2=answer)))
    return out
