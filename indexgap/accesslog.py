# -*- coding: utf-8 -*-
"""
Access-лог сервера: одно место, где читаются файлы логов и разбираются строки.

Логи читают `doctor --logs`, `crawlers`, `engines map` (через
`crawlers.read_logs`) и `crawlers --import-format` (`crawl_import`). Раньше файл
открывался в каждом модуле по-своему: один понимал BOM в начале, другой
переживал обрезанный .gz, третий — нет. Теперь открытие, сжатие, кодировка и
разбор строки (combined nginx/Apache и JSON-строки CDN и хостингов) — здесь.
"""

from __future__ import annotations

import gzip
import json
import os
import re
import zlib
from datetime import datetime, timezone

from .core import SourceError
from .i18n import tr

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
_JSON_REFERER = ("referer", "referrer", "http_referer", "http_referrer", "Referer", "Referrer",
                 "ClientRequestReferer", "cs(Referer)", "requestReferer", "refererUrl")
# Время запроса. `EdgeStartTimestamp` Cloudflare Logpush пишет в формате
# задания: unixnano (по умолчанию в API), unix, rfc3339 (по умолчанию в
# панели), rfc3339ms, rfc3339ns.
_JSON_TIME = ("time", "timestamp", "@timestamp", "EdgeStartTimestamp", "time_local",
              "time_iso8601", "date", "datetime", "ts")


# `"request": "GET /a/ HTTP/1.1"` — строка запроса целиком (nginx escape=json).
_REQUEST_LINE = re.compile(r"^(?P<method>[A-Z]+) (?P<target>\S+)")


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


def lines(fh, path: str, broken: list):
    """Строки лога; обрезанный или битый .gz отдаёт то, что успел, и помечается."""
    try:
        for raw in fh:
            yield raw
    except (EOFError, zlib.error, OSError) as exc:
        broken.append((path, str(exc)))


# ── файлы ───────────────────────────────────────────────────────────────────

_GZIP_MAGIC = b"\x1f\x8b"


def _gzipped(path: str) -> bool:
    """Сжатый файл узнаётся по расширению или по первым байтам (`access.log.1` без .gz)."""
    if path.endswith(".gz"):
        return True
    try:
        with open(path, "rb") as fh:
            return fh.read(2) == _GZIP_MAGIC
    except OSError:
        return False


def open_log(path: str, kind: str = "log"):
    """
    Текстовый поток лога или выгрузки: .gz распаковывается, BOM в начале
    срезается, UTF-16 узнаётся по BOM, битые байты заменяются. `kind` — "log" или "export": только
    для текста ошибки, если файла нет или это каталог.
    """
    if not os.path.exists(path):
        raise SourceError(tr("Лог {a0} не найден.", a0=path) if kind == "log"
                          else tr("Файл {a0} не найден.", a0=path))
    if os.path.isdir(path):
        raise SourceError(tr("{a0} — каталог; нужен файл лога (можно .gz).", a0=path)
                          if kind == "log" else
                          tr("{a0} — каталог; нужен файл выгрузки.", a0=path))
    opener = gzip.open if _gzipped(path) else open
    return opener(path, "rt", encoding=_encoding(opener, path), errors="replace", newline="")


def _encoding(opener, path: str) -> str:
    """
    UTF-16 с BOM («Юникод-текст» Excel, выгрузки Windows) или UTF-8 (BOM
    допустим). Обрезанный .gz тут не ошибка: его поймает чтение строк.
    """
    try:
        with opener(path, "rb") as fh:
            head = fh.read(2)
    except (EOFError, zlib.error, OSError):
        return "utf-8-sig"
    return "utf-16" if head in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
