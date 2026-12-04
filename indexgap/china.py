# -*- coding: utf-8 -*-
"""
Готовность к Китаю и Baidu: `doctor --market CN`.

Только проверки готовности. Ни одна находка здесь не обещает позиций в Baidu:
она говорит, что мешает Baidu и читателю из материкового Китая дойти до
страницы, а не что страница займёт место в выдаче.

Что проверяется:

  * `cn-blocked-asset` — китайская страница (`zh-*`) тянет ресурсы с хостов,
    которые из материкового Китая не загружаются (Google Fonts, Tag Manager,
    Analytics, reCAPTCHA, YouTube…). Список хостов — данные
    (`data/cn_blocked_hosts.json`, с источником и датой), а не код;
  * `cn-host-risk` — по заголовкам ответа сайт стоит на Vercel. Заголовки
    берутся только из уже сделанного запроса `--probe-bots`: без флага сеть
    не трогается;
  * `baidu-not-verified` — нет ни meta `baidu-site-verification`, ни файла
    `baidu_verify_*.html`;
  * `zh-hreflang-missing` — китайская страница многоязычного сайта без
    hreflang (и без общей находки `hreflang-missing` на ней же);
  * `baiduspider-blocked` — robots.txt не пускает Baiduspider на китайские
    страницы (тот же разбор robots.txt, что у остальных проверок);
  * `js-shell` на `zh-CN` — уровень у находки и так высший, «критично»;
    при `--market CN` к ней добавляется, почему для Baidu это важнее.

Язык страницы определяется так же, как в проверках hreflang: `<html lang>`,
а без него — языковой префикс адреса (`/zh-cn/…`).

Отправка ссылок — Baidu link push (`--send`, ключ `BAIDU_PUSH_TOKEN`). Baidu
в IndexNow не участвует, поэтому `indexgap notify` до него не доходит.
"""

from __future__ import annotations

import json
import os
import re
from urllib.parse import quote, urlsplit

from .core import USER_AGENT, url_key
from .i18n import N_, tr

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
BLOCKED_HOSTS = os.path.join(DATA_DIR, "cn_blocked_hosts.json")

BAIDU_PUSH = "http://data.zz.baidu.com/urls"
# Baidu принимает до 2 000 адресов за запрос; суточную квоту сайта он
# возвращает в ответе (`remain`) — зашивать её нельзя, она у каждого своя.
BAIDU_BATCH = 2000
TOKEN_ENV = "BAIDU_PUSH_TOKEN"

# Код языка, под которым Baidu ищет: материковый Китай пишет упрощёнными
# иероглифами. `zh` без региона и `zh-Hans` считаются им же; `zh-TW`, `zh-HK`
# и `zh-Hant` — китайский, но не для материка.
MAINLAND = {"zh", "zh-cn", "zh-hans", "zh-hans-cn"}

# Хостинг, который выдаёт себя заголовками ответа: (заголовок, значение или
# пусто — «любое»). Сейчас — только Vercel, о нём есть публичный тред.
_VERCEL = (("x-vercel-id", ""), ("server", "vercel"))

MARKETS_SUPPORTED = ("CN",)

DEMAND_NOTE = N_(
    "Это проверки готовности, а не обещание позиций. Прежде чем вкладываться в "
    "китайскую версию, проверь спрос: граждане КНР въезжают без визы в Сингапур "
    "(30 дней с 09.02.2024) и в Таиланд, в ОАЭ — бесплатная виза по прилёту; "
    "платный спрос из КНР есть, например, у виз в Австралию (subclass 600) и во "
    "Вьетнам.")


def markets(args_markets, project_markets=None) -> set:
    """Рынки прогона: из `--market` (можно через запятую) и из indexgap.json."""
    found = set()
    given = [args_markets] if isinstance(args_markets, str) else list(args_markets or ())
    if isinstance(project_markets, str):
        given.append(project_markets)
    elif isinstance(project_markets, (list, tuple)):
        given += list(project_markets)
    for value in given:
        if not isinstance(value, str):
            continue
        for part in value.split(","):
            part = part.strip().upper()
            if part:
                found.add(part)
    return found


def load_blocked_hosts(path: str = None) -> dict:
    """Справочник хостов, недоступных из материкового Китая, с источником и датой."""
    from . import refdata
    data = refdata.load(path or "cn_blocked_hosts.json")
    hosts = []
    for entry in data.get("hosts") or ():
        host = str(entry.get("host") or "").strip().lower().lstrip(".")
        if host:
            hosts.append({"host": host, "path": str(entry.get("path") or ""),
                          "what": str(entry.get("what") or host)})
    return {"source": data.get("source", ""), "date": data.get("date", ""), "hosts": hosts}


def page_lang(page) -> str:
    """
    Язык страницы, как его видят проверки hreflang: `<html lang>`, а без
    него — языковой префикс адреса. Нижний регистр, `_` → `-`.
    """
    lang = (getattr(page, "lang", "") or "").strip().replace("_", "-").lower()
    if lang:
        return lang
    from .checks import _locale_split
    return _locale_split(page.url)[1].replace("_", "-").lower()


def is_zh(page) -> bool:
    return page_lang(page).split("-")[0] == "zh"


def is_mainland(page) -> bool:
    return page_lang(page) in MAINLAND


# ── ресурсы, которые из Китая не загружаются ─────────────────────────────────

# То, что браузер не загружает: ссылки, meta, JSON-LD (`sameAs` на YouTube —
# не встраивание), комментарии и подсказки соединения.
_NOT_LOADED = re.compile(
    r"<!--.*?-->"
    r"|<script\b[^>]*application/ld\+json[^>]*>.*?</script\s*>"
    r"|<a\b[^>]*>|<meta\b[^>]*>|\]\([^)]*\)"
    r"|<link\b[^>]*\brel\s*=\s*[\"']?(?:preconnect|dns-prefetch|alternate|canonical|"
    r"author|license|me|next|prev|manifest)\b[^>]*>",
    re.I | re.S)
_URL = re.compile(r"(?:https?:)?//([a-z0-9.-]+\.[a-z]{2,})(/[^\s\"'<>()\\]*)?", re.I)


def blocked_assets(page, hosts: list) -> list:
    """Что из справочника страница подключает: [(хост, что это)] без повторов."""
    raw = _NOT_LOADED.sub(" ", page.raw or "")
    found = {}
    for match in _URL.finditer(raw):
        host = match.group(1).lower().rstrip(".")
        path = match.group(2) or "/"
        for entry in hosts:
            name = entry["host"]
            if host != name and not host.endswith("." + name):
                continue
            if entry["path"] and not path.startswith(entry["path"]):
                continue
            found.setdefault(host, entry["what"])
            break
    return sorted(found.items())


# ── подтверждение в Baidu ────────────────────────────────────────────────────

_BAIDU_META = re.compile(r"<meta\b[^>]*baidu-site-verification", re.I)
_BAIDU_FILE = re.compile(r"^baidu_verify_[\w-]+\.html?$", re.I)
_STATIC_DIRS = ("public", "static", "out", "dist", "build")


def _verify_file(root: str, pages: list) -> str:
    for page in pages:
        if _BAIDU_FILE.match(os.path.basename(str(getattr(page, "path", "") or ""))):
            return page.path
    if not root:
        return ""
    folder = root if os.path.isdir(root) else os.path.dirname(root)
    parent = os.path.dirname(os.path.abspath(folder))
    for place in [folder] + [os.path.join(parent, d) for d in _STATIC_DIRS]:
        try:
            names = os.listdir(place)
        except OSError:
            continue
        for name in sorted(names):
            if _BAIDU_FILE.match(name):
                return os.path.join(place, name)
    return ""


def baidu_verified(pages: list, root: str = "") -> bool:
    return (any(_BAIDU_META.search(p.raw or "") for p in pages)
            or bool(_verify_file(root, pages)))


# ── хостинг по заголовкам ────────────────────────────────────────────────────

def vercel_evidence(headers) -> str:
    """Заголовок, по которому видно Vercel, или пустая строка."""
    lowered = {str(k).lower(): str(v) for k, v in (headers or {}).items()}
    for name, value in _VERCEL:
        got = lowered.get(name)
        if got is None:
            continue
        if not value or value in got.lower():
            return f"{name}: {got}"
    return ""


def _probe_headers(probe) -> dict:
    """Заголовки ответа браузеру из `--probe-bots`: запрос уже сделан, второго нет."""
    if not probe:
        return {}
    return dict((probe.get("browser") or {}).get("headers") or {})


# ── сама проверка ────────────────────────────────────────────────────────────

def _path(url: str) -> str:
    parts = urlsplit(url)
    return (parts.path or "/") + (f"?{parts.query}" if parts.query else "")


def _robots_issues(scope: list, robots, zh: bool) -> list:
    """Baiduspider и robots.txt — тот же разбор, что у остальных проверок."""
    from .aeo import blocking_rule
    if not robots or not robots.get("found") or not scope:
        return []
    rules = {}
    for page in scope:
        rule = blocking_rule(robots, _path(page.url), "baiduspider")
        if rule:
            rules.setdefault(rule, []).append(page.url)
    n = sum(len(v) for v in rules.values())
    if not n:
        return []
    rule = max(rules.items(), key=lambda kv: (len(kv[1]), kv[0]))[0]
    if n == len(scope):
        if zh:
            return [("critical", "robots.txt", "baiduspider-blocked", tr(
                "robots.txt не пускает Baiduspider ни на одну китайскую страницу (их {a0}, "
                "правило «Disallow: {a1}») — Baidu их не обойдёт и не проиндексирует",
                a0=n, a1=rule))]
        return [("critical", "robots.txt", "baiduspider-blocked", tr(
            "robots.txt не пускает Baiduspider ни на одну открытую страницу (их {a0}, "
            "правило «Disallow: {a1}») — Baidu сайт не обойдёт", a0=n, a1=rule))]
    return [("warning", "robots.txt", "baiduspider-blocked", tr(
        "robots.txt не пускает Baiduspider на {a0} из {a1} страниц, которые "
        "проверялись для Китая (правило «Disallow: {a2}»)",
        a0=n, a1=len(scope), a2=rule))]


def check(pages: list, robots=None, root: str = "", probe=None,
          issues=(), hosts: dict = None) -> dict:
    """
    Проверки готовности к Китаю. `issues` — находки, уже найденные прогоном:
    по ним видно `hreflang-missing` и `js-shell`, чтобы не повторять сказанное.

    Возвращает {issues, notes, zh, mainland, verified, host, js_shell}; `issues`
    — новые находки, а `js_shell` — находки js-shell, которым добавлено, почему
    для Baidu это важнее (их нужно подставить вместо прежних).
    """
    from . import hreflang
    from .checks import redirect_target
    from .publish import indexable

    hosts = hosts if hosts is not None else load_blocked_hosts()
    zh_pages = [p for p in pages if is_zh(p)]
    mainland = [p for p in zh_pages if is_mainland(p)]
    open_zh = [p for p in zh_pages if indexable(p) and not redirect_target(p)]
    found = []

    for page in sorted(open_zh, key=lambda p: p.url):
        assets = blocked_assets(page, hosts["hosts"])
        if assets:
            shown = ", ".join(f"{host} ({what})" for host, what in assets[:4])
            more = tr(" и ещё {a0}", a0=len(assets) - 4) if len(assets) > 4 else ""
            found.append(("warning", page.url, "cn-blocked-asset", tr(
                "страница подключает ресурсы, которые из материкового Китая не "
                "загружаются: {a0}{a1}. Страница ждёт их или рисуется без них — "
                "шрифты и аналитику держи на своём домене", a0=shown, a1=more)))

    already = {i[1] for i in issues if i[2] == "hreflang-missing"}
    if open_zh and hreflang.is_multilingual(pages):
        for page in sorted(open_zh, key=lambda p: p.url):
            if page.url in already:
                continue
            own = [code for code, href in hreflang.read_alternates(page)
                   if href and code.lower() != "x-default"
                   and url_key(hreflang.absolute(page.url, href)) != page.key]
            if own:
                continue
            found.append(("warning", page.url, "zh-hreflang-missing", tr(
                "китайская версия ({a0}) на многоязычном сайте не связана hreflang с "
                "другими языками: Google и Bing не узнают, что это перевод, и могут "
                "показать китаеязычному читателю другую версию. Baidu hreflang не "
                "документирует — ему язык называет <html lang>", a0=page_lang(page))))

    scope = open_zh or [p for p in pages if indexable(p) and not redirect_target(p)]
    found += _robots_issues(scope, robots, bool(open_zh))

    verified = baidu_verified(pages, root)
    if not verified:
        found.append(("info", "", "baidu-not-verified", tr(
            "сайт не подтверждён в Baidu Search Resource Platform: нет ни meta "
            "baidu-site-verification, ни файла baidu_verify_*.html. Без подтверждения "
            "нет диагностики обхода и отправки ссылок. Подтверждён через CNAME — "
            "находку можно не считать")))

    evidence = vercel_evidence(_probe_headers(probe))
    if evidence:
        found.append(("info", "", "cn-host-risk", tr(
            "сайт отвечает с заголовком «{a0}» — он на Vercel. Vercel не гарантирует "
            "доступность из материкового Китая: в публичном треде от 21.11.2026 "
            "краулер Baidu получал socket-ошибки на сайте с Vercel, а Google и Bing "
            "проходили. До вложений в контент проверь «抓取诊断» (диагностику обхода) в "
            "Baidu Search Resource Platform; не проходит — статическое зеркало в "
            "Гонконге или Сингапуре на своём домене", a0=evidence)))

    keys = {p.url for p in mainland}
    js_shell = []
    for issue in issues:
        if issue[2] == "js-shell" and issue[1] in keys:
            js_shell.append((issue[0], issue[1], issue[2], str(issue[3]) + tr(
                ". Для Baidu это важнее: Baiduspider исполняет JavaScript хуже "
                "Googlebot, и китайская версия для него, скорее всего, пустая")))

    notes = []
    if not robots or not robots.get("found"):
        notes.append(tr("robots.txt не прочитан — запрет для Baiduspider не проверялся "
                        "(передай --robots)"))
    if not zh_pages:
        notes.append(tr(
            "китайских страниц (zh-*) нет — проверки страниц для Китая пропущены, "
            "проверены только robots.txt, подтверждение в Baidu и хостинг. Готовность "
            "к Baidu начинается с китайской версии и с вопроса, есть ли спрос."))
    return {"issues": found, "notes": notes, "zh": len(zh_pages),
            "mainland": len(mainland), "verified": verified,
            "host": evidence, "probed": bool(probe), "js_shell": js_shell,
            "hosts_source": hosts.get("source", ""), "hosts_date": hosts.get("date", "")}


def replace_js_shell(issues: list, upgraded: list) -> list:
    """Подставляет js-shell с пояснением для Baidu вместо прежних, на тех же местах."""
    better = {(i[1], i[2]): i for i in upgraded}
    return [better.get((i[1], i[2]), i) for i in issues]


# ── отправка ссылок в Baidu ──────────────────────────────────────────────────

def push_urls(pages: list, robots=None, site: str = "") -> list:
    """
    Что отправлять в Baidu: открытые китайские страницы своего хоста, которые
    robots.txt не закрывает от Baiduspider. Без китайских страниц — ничего:
    Baidu ищет по-китайски, а квота у сайта суточная.
    """
    from .aeo import blocking_rule
    from .checks import redirect_target
    from .publish import ascii_url, indexable
    host = urlsplit(site or "").netloc.lower()
    out = []
    for page in sorted(pages, key=lambda p: p.url):
        if not is_zh(page) or not indexable(page) or redirect_target(page):
            continue
        if host and urlsplit(page.url).netloc.lower() != host:
            continue
        if robots and robots.get("found") and blocking_rule(robots, _path(page.url),
                                                             "baiduspider"):
            continue
        out.append(ascii_url(page.url))
    return list(dict.fromkeys(out))


def push_site(site: str) -> str:
    """`site` для Baidu — схема и хост, как сайт заведён в Search Resource Platform."""
    parts = urlsplit(site or "")
    return f"{parts.scheme}://{parts.netloc}" if parts.scheme and parts.netloc else ""


_BAIDU_ERRORS = {
    "site init fail": N_("сайт не заведён или не подтверждён в Baidu Search Resource "
                         "Platform — значение site должно совпадать с ним"),
    "empty content": N_("пустой запрос — адресов нет"),
    "only 2000 urls are allowed once": N_("больше 2 000 адресов за раз"),
    "over quota": N_("суточная квота сайта исчерпана — остальное завтра"),
    "token is not valid": N_("ключ BAIDU_PUSH_TOKEN не подходит к этому сайту"),
    "not found": N_("адрес отправки не найден — проверь, что сайт заведён в Baidu"),
    "internal error": N_("ошибка на стороне Baidu — повтори позже"),
}


def _explain_baidu(code, message: str) -> str:
    known = _BAIDU_ERRORS.get((message or "").strip().lower())
    if known:
        return tr(known)
    return tr("Baidu ответил {a0}: {a1}", a0=code, a1=message or "—")


def submit_baidu(urls: list, site: str, token: str, dry_run: bool = True,
                 timeout: int = 30) -> dict:
    """
    Baidu link push: адреса по одному в строке, text/plain. По умолчанию —
    пробный прогон, как у IndexNow (`publish.submit_indexnow`). Ключ в выводе
    не появляется: в ошибку попадает только ответ Baidu.

    Возвращает батчи, принятые адреса и остаток суточной квоты (`remain`).
    """
    import urllib.request
    import urllib.error
    from .publish import _open
    results, accepted, remain = [], [], None
    for i in range(0, len(urls), BAIDU_BATCH):
        batch = urls[i:i + BAIDU_BATCH]
        if dry_run:
            results.append({"batch": len(batch), "status": "dry-run", "sample": batch[:3]})
            continue
        endpoint = f"{BAIDU_PUSH}?site={quote(site, safe=':/')}&token={quote(token, safe='')}"
        req = urllib.request.Request(
            endpoint, data="\n".join(batch).encode("utf-8"),
            headers={"Content-Type": "text/plain", "User-Agent": USER_AGENT},
            method="POST")
        try:
            with _open(req, timeout) as resp:
                body = json.loads(resp.read().decode("utf-8", "replace") or "{}")
        except urllib.error.HTTPError as error:
            try:
                body = json.loads(error.read().decode("utf-8", "replace") or "{}")
            except (ValueError, OSError):
                body = {}
            results.append({"batch": len(batch), "status": error.code,
                            "error": _explain_baidu(body.get("error", error.code),
                                                    str(body.get("message", "")))})
            break
        except Exception as error:                   # noqa: BLE001
            reason = getattr(error, "reason", error)
            results.append({"batch": len(batch), "status": "network",
                            "error": f"{type(error).__name__}: {reason}"})
            break
        if not isinstance(body, dict):
            body = {}
        rejected = set(body.get("not_same_site") or ()) | set(body.get("not_valid") or ())
        taken = [u for u in batch if u not in rejected][:int(body.get("success") or 0)]
        accepted.extend(taken)
        remain = body.get("remain", remain)
        result = {"batch": len(batch), "status": 200, "success": len(taken),
                  "remain": remain}
        if rejected:
            result["rejected"] = sorted(rejected)[:5]
        results.append(result)
        if remain is not None and int(remain) <= 0:
            if i + BAIDU_BATCH < len(urls):
                results.append({"batch": 0, "status": "stopped",
                                "error": tr("суточная квота сайта исчерпана — остальное завтра")})
            break
    return {"results": results, "accepted": accepted, "remain": remain}
