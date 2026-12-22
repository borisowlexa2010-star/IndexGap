# -*- coding: utf-8 -*-
"""
Общая часть команд: проект, страницы, проверки, базовая линия, sitemap.

Раньше всё это жило в cli.py рядом с разбором аргументов. Функции получают
`args` — пространство имён с теми же полями, что флаги команды
(`args.site`, `args.no_aeo` …), — и ничего не печатают: строки хода работы
уходят через `say` в приёмник `indexgap.messages`.
"""

from __future__ import annotations

import json
import os
import re
from collections import Counter, defaultdict
from urllib.parse import urlsplit

from ..core import (SourceError, check_site_url, default_jobs, load_pages, write_file,
                    read_json_object, url_key)
from ..i18n import tr
from ..messages import say
from ._lazy import LazyModule

aeo = LazyModule("aeo", "aeo", globals())
analytics = LazyModule("analytics", "analytics", globals())
checks = LazyModule("checks", "checks", globals())
content = LazyModule("content", "content", globals())
doctor = LazyModule("doctor", "doctor", globals())
engines = LazyModule("engines", "engines", globals())
freshness = LazyModule("freshness", "freshness", globals())
generate = LazyModule("generate", "generate", globals())
indexnow = LazyModule("indexnow", "indexnow", globals())
install = LazyModule("install", "install", globals())
keystore = LazyModule("keystore", "keys", globals())
pagetypes = LazyModule("pagetypes", "pagetypes", globals())
portfolio = LazyModule("portfolio", "portfolio", globals())
profiles = LazyModule("profiles", "profiles", globals())
settings = LazyModule("settings", "settings", globals())
sources = LazyModule("sources", "sources", globals())
stacks = LazyModule("stacks", "stacks", globals())


def subject_of(*args, **kwargs):
    from ..subject import subject_of as real
    return real(*args, **kwargs)


MANIFEST = ".indexgap-manifest.json"


PROJECT_FILES = ("indexgap.json", ".indexgap.json")


def apply_project_defaults(args) -> str:
    """
    Подставляет то, что записал `indexgap init`, вместо обязательных аргументов.

    Смысл установки в проект именно в этом: после неё ежедневная команда —
    `indexgap check`, без путей и флагов. Явный аргумент всегда сильнее конфига.
    """
    path = ""
    # `--config` — явный выбор; затем текущий каталог, затем каталог страниц.
    # Раньше `site` из `--config` и из indexgap.json рядом со страницами
    # не читался вовсе, хотя `--help` обещал именно это.
    explicit = getattr(args, "config", None)
    if explicit and os.path.isfile(explicit):
        path = explicit
    places = [os.getcwd()]
    root = getattr(args, "root", None)
    if root and os.path.isdir(root) and not path:
        # Конфиг страниц (рядом, уровнем выше или глубокий с тем же `pages`)
        # сильнее конфига над рабочим каталогом: тот может быть чужим, а
        # глубокий indexgap.json иначе давал пороги, но терял site и dataset.
        here = [os.path.join(os.getcwd(), name) for name in PROJECT_FILES]
        if not any(os.path.isfile(p) for p in here):
            path = settings.find_config(root)
    places += [os.path.dirname(os.getcwd())]
    for directory in ([] if path else places):
        for name in PROJECT_FILES:
            candidate = os.path.join(directory, name)
            if os.path.isfile(candidate):
                path = candidate
                break
        if path:
            break
    if not path:
        return ""
    try:
        from ..core import read_text
        text, _ = read_text(path)
        data = json.loads(text)
    except (SourceError, json.JSONDecodeError) as exc:
        raise SourceError(
            tr("{a0} не читается: {a1}.\n    Это файл настроек проекта. Поправь его или удали и запусти `indexgap init` заново.", a0=path, a1=exc))
    if not isinstance(data, dict):
        return ""
    # Число вместо строки (`"site": 123`) роняло прогон трассировкой.
    # `content` здесь не проверяется: это раздел порогов (словарь), а строкой
    # он был только в старых конфигах, где так назывался каталог страниц.
    for key in ("site", "pages", "dataset", "profile", "home"):
        if key in data and data[key] is not None and not isinstance(data[key], str):
            raise SourceError(tr("{a0}: значение `{a1}` должно быть строкой, а там {a2}.",
                                 a0=path, a1=key, a2=json.dumps(data[key])[:40]))

    base = os.path.dirname(path)
    pages = data.get("pages")
    if not isinstance(pages, str):
        legacy = data.get("content")
        pages = legacy if isinstance(legacy, str) else ""
    if not getattr(args, "root", None) and pages:
        args.root = pages if os.path.isabs(pages) else os.path.join(base, pages)
    if not getattr(args, "site", None) and data.get("site"):
        args.site = data["site"]
    if hasattr(args, "dataset") and not args.dataset and data.get("dataset"):
        args.dataset = os.path.join(base, data["dataset"])
    if hasattr(args, "profile") and not args.profile and data.get("profile"):
        args.profile = data["profile"]
    # `home` проверялся как известный ключ, но не действовал: глубина и
    # недостижимость молча не считались.
    if hasattr(args, "home") and not args.home and data.get("home"):
        args.home = data["home"]
    _use_config_env_file(data, base)
    return path


def _use_config_env_file(data: dict, base: str) -> None:
    """
    `"env_file": ".env"` в indexgap.json — явное согласие читать ключи из
    файла проекта. Без этой строки (или `--env-file`) `.env` не читается.
    """
    env_file = data.get("env_file") if isinstance(data, dict) else None
    if isinstance(env_file, str) and env_file.strip():
        env_file = env_file.strip()
        keystore.use_project_file(env_file if os.path.isabs(env_file)
                                  else os.path.join(base, env_file))


def _activate_env_file(args) -> None:
    """Файл ключей проекта до запуска команды: флаг, иначе indexgap.json рядом."""
    keystore.reset()
    given = getattr(args, "env_file", "") or ""
    if given:
        if not os.path.isfile(given):
            raise SourceError(tr("--env-file {a0}: такого файла нет", a0=given))
        keystore.use_project_file(given, explicit=True)
        return
    explicit = getattr(args, "config", "") or ""
    candidates = [explicit] if explicit else [os.path.join(os.getcwd(), name)
                                              for name in PROJECT_FILES]
    for candidate in candidates:
        if not os.path.isfile(candidate):
            continue
        data = read_json_object(candidate)
        if data is None:
            return
        _use_config_env_file(data, os.path.dirname(os.path.abspath(candidate)))
        return


def _load(args):
    if args.root and not args.site and os.path.isdir(args.root):
        # Адрес сайта часто лежит рядом: canonical главной, sitemap.xml,
        # строка Sitemap: в robots.txt. Демо-сайт из README без --site
        # отвечал «не хватает данных», хотя адрес был в двух файлах рядом.
        from ..install import detect_site
        guessed = detect_site(args.root, ".")
        if guessed:
            args.site = guessed
            say(tr("Адрес сайта взят из файлов рядом со страницами: {a0} — если не так, "
                     "укажи --site", a0=guessed))
    if args.root and not args.site:
        raise SourceError(tr("Не указан адрес сайта: добавь --site https://… — или запиши "
                             "`site` в indexgap.json."))
    if not args.root or not args.site:
        raise SourceError(
            tr("Не хватает данных о проекте.\n    Либо укажи их явно: indexgap check ./content --site https://example.com\n    Либо один раз выполни `indexgap init` в корне проекта — тогда\n    ежедневная команда станет просто `indexgap check`."))
    site = check_site_url(args.site)
    args.site = site
    pages, problems = load_pages(args.root, site, jobs=default_jobs())
    for problem in problems:
        say(f"  ! {problem}")
    # Отчёт и JSON тоже должны их знать: пропущенная страница с собственным
    # адресом на живом сайте, а CI и --baseline читают только JSON.
    try:
        args._load_problems = list(problems)
    except AttributeError:
        pass
    if not pages:
        if not os.path.exists(args.root):
            raise SourceError(tr("Каталога {a0} нет. Проверь путь.", a0=args.root))
        if os.path.isfile(args.root):
            raise SourceError(tr("{a0} — это файл, а нужен каталог со страницами.", a0=args.root))
        raise SourceError(
            tr("В {a0} нет ни одной страницы (.html, .htm, .md, .markdown).\n    Если страницы лежат глубже — укажи нужный подкаталог.", a0=args.root))
    say(tr("Разобрано страниц: {a0}", a0=len(pages)))
    return pages


def _home_url(args, pages):
    """
    Главная — это адрес сайта, а не самый короткий URL из найденных.
    Прежний способ на каталоге раздела объявлял недостижимыми все страницы,
    кроме одной случайно выбранной.
    """
    keys = {p.key for p in pages}
    if getattr(args, "home", None):
        # `--home /en/` — путь от --site. Главная, которой нет среди страниц,
        # молча выключала глубину и недостижимость, а виноватым называлось --site.
        from urllib.parse import urljoin
        home = urljoin(args.site.rstrip("/") + "/", args.home) if args.site else args.home
        if pages and url_key(home) not in keys:
            raise SourceError(tr("--home {a0}: такой страницы нет среди разобранных файлов. "
                                 "Укажи адрес страницы сборки — полный или путь от --site.",
                                 a0=args.home))
        return home
    return args.site if url_key(args.site) in keys else None


def _serialize_issues(issues):
    out = []
    for l, u, c, m in issues:
        item = {"level": l, "url": u, "code": c, "message": m}
        if subject_of(m) is not None:
            # Полный предмет: в тексте он укорочен до трёх адресов.
            item["subject"] = list(subject_of(m))
            # У находки большой группы дублей предмет укорочен и в JSON:
            # рядом — сколько адресов в нём на самом деле.
            if getattr(m, "total", 0) > len(item["subject"]):
                item["subject_total"] = m.total
        out.append(item)
    return out


def resolve_keyword_field(args, fields: list, path: str) -> str:
    """
    Находит колонку с ключом, как бы её ни назвал экспорт.

    Датасет редко делают руками: он приезжает из Ahrefs («Keyword»),
    Semrush («Keyword»), Вордстата («Фраза»), Keys.so («Запрос»),
    Serpstat («Ключевая фраза»). Требовать колонку ровно `keyword` —
    значит отправлять человека переименовывать столбец перед каждой командой.
    Явный `--keyword` всегда сильнее догадки.
    """
    if args.keyword in fields:
        return args.keyword
    if args.keyword != "keyword":            # человек назвал колонку сам
        raise SourceError(
            tr("Колонки «{a0}» в {a1} нет.\n    Есть: {a2}\n    Укажи нужную: --keyword <имя колонки>", a0=args.keyword, a1=path, a2=', '.join(fields)))
    guess = sources.guess_column(fields, sources.KEYWORD_COLUMN_HINTS)
    if guess >= 0:
        found = fields[guess]
        say(tr("  ! колонка с ключом не названа `keyword` — взята «{a0}». Если это не она, укажи явно: --keyword <имя колонки>", a0=found))
        args.keyword = found
        return found
    raise SourceError(
        tr("Колонки с ключевым словом в {a0} не нашлось.\n    Есть: {a1}\n    Укажи нужную: --keyword <имя колонки>", a0=path, a1=', '.join(fields)))


def _collect_indexed(args, rejected: dict = None) -> tuple:
    """
    Собирает выгрузки из --indexed (можно несколько).

    Возвращает две части: панели вебмастера и всё остальное — Ahrefs, Semrush,
    краулеры, аналитику. Смешивать их в одну кучу нельзя: у них разный смысл,
    и отчёт обязан называть вещи своими именами.

    В `rejected` (если передан) складываются страницы, которые панель сама
    назвала не проиндексированными, — `{источник: {адрес: причина}}`.
    """
    specs = list(getattr(args, "indexed", None) or [])
    if not specs:
        return {}, {}, {}, []
    result = doctor.read_sources(specs, site=getattr(args, "site", "") or "")
    by_engine, by_source = result["by_engine"], result["by_source"]
    if rejected is not None:
        rejected.update(result.get("excluded") or {})
    cited = result.get("cited") or {}
    impressions = result.get("impressions") or []
    for note in result["notes"]:
        say(f"  ! {note}")
    if by_engine:
        summary = ", ".join(f"{n}: {doctor.count_pages(u)}" for n, u in sorted(by_engine.items()))
        say(tr("Индексация — {a0}", a0=summary))
    if by_source:
        summary = ", ".join(
            f"{n} ({tr(sources.KIND_TITLE[sources.kind_of(n)])}): {doctor.count_pages(u)}"
            for n, u in sorted(by_source.items()))
        say(tr("Прочие источники — {a0}", a0=summary))
    for name, counts in sorted(cited.items()):
        say(tr("Цитирование — {a0}: {a1} страниц(ы), {a2} цитирований",
                 a0=sources.title_of(name), a1=sum(1 for n in counts.values() if n > 0),
                 a2=sum(counts.values())))
    for line in sources.describe(list(by_engine) + list(by_source) + list(cited)):
        say(tr("  что это доказывает → {a0}", a0=line))
    for note in engines.describe_coverage(list(by_engine)):
        say(tr("  не покрыто → {a0}", a0=note))
    return by_engine, by_source, cited, impressions


def _describe_project(project: dict, rows: list) -> None:
    """Показывает, что пакет понял про проект. Молчаливая автонастройка опаснее явной."""
    parts = []
    language = project.get("language")
    parts.append(tr("язык: {a0}", a0=language or tr("не определён")))
    units = project.get("fact_units") or []
    if units:
        origin = tr("из датасета") if project.get("_derived_units") else tr("из конфига")
        parts.append(tr("единицы фактов ({a0}): {a1}", a0=origin, a1=', '.join(units[:8]))
                     + (" …" if len(units) > 8 else ""))
    elif rows:
        parts.append(tr("единиц измерения в датасете нет — сверка идёт по всем числам"))
    if project.get("_path"):
        # Одно имя не говорило, какой из indexgap.json взят: путь от рабочего каталога.
        try:
            shown = os.path.relpath(project['_path'])
        except ValueError:                 # другой диск Windows
            shown = os.path.abspath(project['_path'])
        if shown.startswith(".." + os.sep + ".." + os.sep):
            shown = os.path.abspath(project['_path'])
        parts.append(tr("конфиг: {a0}", a0=shown))
    say(tr("Проект — ") + "; ".join(parts))


def _read_rows(args):
    if not getattr(args, "dataset", None):
        return []
    data = generate.read_dataset(args.dataset)
    for problem in data["problems"]:
        say(f"  ! {problem}")
    if not data["rows"]:
        # Пустой датасет — не «всё сходится»: сверка фактов просто не шла.
        say("  ! " + tr("в датасете {a0} нет ни одной строки — числа страниц не сверялись", a0=args.dataset))
    resolve_keyword_field(args, data["fields"], args.dataset)
    return data["rows"]


JSON_MARK = "_indexgap"


JSON_SCHEMA = 2


def stamp(payload: dict) -> dict:
    """
    Данные команды с меткой пакета и версией формата — как в JSON на диске.

    `schema` меняется, только когда меняется смысл полей: по нему CI узнаёт,
    что разбирать ответ надо иначе. Версия пакета — для людей.
    """
    from .. import __version__
    return {JSON_MARK: __version__, "schema": JSON_SCHEMA, **payload}


def as_list(value) -> list:
    """Флаг, который повторяется (`--sitemap`, `--indexed`): строка или список → список."""
    if value is None:
        return None
    if isinstance(value, (str, os.PathLike)):
        return [os.fspath(value)]
    return [os.fspath(v) if isinstance(v, os.PathLike) else v for v in value]


def load_baseline(path: str) -> list:
    """
    Находки прошлого прогона — базовая линия для `check --baseline`.

    Ею служат данные, которые пишет сам `check`: отдельного формата нет, и
    в CI один и тот же файл бывает и базой, и результатом.
    """
    if not os.path.isfile(path):
        raise SourceError(tr(
            "Базовой линии {a0} нет. Её делают обычным прогоном:\n"
            "    indexgap check --out {a0}\n    и коммитят вместе с проектом.", a0=path))
    # utf-8-sig: базу, пересохранённую в Блокноте, открывает с BOM.
    data = read_json_object(path)
    if (data is None or JSON_MARK not in data
            or not isinstance(data.get("issues"), list)):
        raise SourceError(tr(
            "{a0} — не данные прогона indexgap check. Базовой линией служит JSON, "
            "который пишет `indexgap check`.", a0=path))
    issues = [i for i in data["issues"] if isinstance(i, dict)]
    for item in issues:
        # Испорченная руками база падала трассировкой с кодом 1 — тем же,
        # что и «есть критичные находки». Это ошибка входа.
        subject = item.get("subject")
        if (not all(isinstance(item.get(f), str) for f in ("level", "code"))
                or not all(isinstance(item.get(f), (str, type(None)))
                           for f in ("url", "message"))
                or not (subject is None or (isinstance(subject, list) and all(
                    isinstance(s, str) for s in subject)))):
            raise SourceError(tr(
                "{a0}: находка базовой линии записана не так, как её пишет "
                "`indexgap check`: {a1}", a0=path,
                a1=json.dumps(item, ensure_ascii=False)[:200]))
    return issues


# Находки, у которых на одной странице бывает разный предмет: какой бот
# закрыт, куда ведёт битая ссылка, с какой страницей дубль. Без предмета
# «открыли OAI-SearchBot, закрыли PerplexityBot» выглядело как «ничего нового».
_SUBJECT_CODES = {"ai-crawler-blocked", "broken-link", "broken-image", "wrong-link-form", "hub-missing-links", "unfilled-slot",
                  "near-duplicate", "similar", "canonical-elsewhere", "duplicate-title",
                  "duplicate-description", "translations-parked", "heavy-images",
                  "pagetype-missing"}


# Предмет этих находок есть только в поле `subject`: из текста его не вынуть,
# и база без поля сравнивается, как раньше, без предмета.
_GIVEN_ONLY = {"translations-parked"}


_SUBJECT = re.compile(r"https?://[^\s,;«»\"']+|(?<![\w/])/[^\s,;«»\"'()]*|«[^»]*»")


def _subject(code: str, message: str, given=None) -> tuple:
    """
    Предмет находки без чисел и без языка: адреса, пути, «цитаты», имя бота.

    `given` — полный предмет, записанный рядом с сообщением (поле `subject`
    в JSON с 1.25). Он сильнее текста: в тексте показаны три адреса из N.
    """
    if given is not None:
        return tuple(given)
    if code not in _SUBJECT_CODES or code in _GIVEN_ONLY or not message:
        return ()
    if code == "ai-crawler-blocked":
        return (message.split()[0].lower(),)
    return tuple(sorted({m.group(0).rstrip(".:—") for m in _SUBJECT.finditer(message)}))


# Находки сверки с датасетом: без датасета их не бывает, и их пропажа в
# прогоне без --dataset — не исправление, а выключенная проверка.
FACT_CODES = frozenset({"unsupported-number", "check-by-eye", "dataset-unbound"})


# Находки проверок, которые выключаются флагом или профилем: `--no-aeo`
# (машинная читаемость и robots.txt) и `--no-content` или профиль без сверки
# (проверки текста). Их пропажа в таком прогоне — тоже не исправление.
AEO_CODES = frozenset({
    "ai-crawler-blocked", "answer-long", "answer-preamble", "answer-short",
    "img-alt-filler", "img-alt-language", "img-no-alt", "js-shell", "jsonld-broken",
    "jsonld-faq-invisible", "jsonld-mismatch", "jsonld-no-type", "long-paragraph",
    "microdata-mismatch", "no-answer", "no-author", "no-date", "no-question-headings",
    "no-robots", "no-structure", "robots-blocks-all", "robots-blocks-page",
    "price-not-text", "robots-no-sitemap", "robots-unreadable",
    "yandex-additional-blocked", "robots-yandex-unsupported", "robots-clean-param-invalid",
    "robots-clean-param-redundant", "template-answer",
    "content-signal-blocks-search", "content-signal-blocks-ai-answers"})


# `check --forms`: без флага формы не разбираются, и пропажа находки — не починка.
FORMS_CODES = frozenset({"no-source-field"})


# Профиль бизнеса (saas, ecommerce…): без него типы страниц не проверяются.
PAGETYPE_CODES = pagetypes.CODES


CONTENT_CODES = FACT_CODES | frozenset({
    "brief-left", "llm-leftover", "markdown-leftover", "mixed-script-word", "mojibake",
    "same-opening", "still-draft", "template-skeleton", "unfilled-slot", "vague-anchor"})


def baseline_coverage(path: str, old: list) -> dict:
    """
    Какие проверки шли в прогоне базовой линии. Читается до работы, как и
    сама база. В базе до 1.25 поля `coverage` нет: сверка фактов тогда была,
    если среди находок есть её коды.
    """
    got = (read_json_object(path) or {}).get("coverage")
    got = dict(got) if isinstance(got, dict) else {}
    if not isinstance(got.get("facts"), bool):
        got["facts"] = any(i.get("code") in FACT_CODES for i in old)
    # База до 1.29 этих полей не хранит: проверка шла, если есть её коды.
    for name, codes in (("aeo", AEO_CODES), ("content", CONTENT_CODES),
                        ("pagetypes", PAGETYPE_CODES)):
        if not isinstance(got.get(name), bool):
            got[name] = any(i.get("code") in codes for i in old)
    return got


def compare_baseline(issues: list, old: list, accepted: list = None,
                     unchecked=()) -> dict:
    """
    Что появилось и что исчезло с прошлого прогона.

    Находка узнаётся по уровню, коду и странице, а не по тексту: в тексте
    бывают числа, и «37 из 40» вместо «36 из 40» новой находкой не делает.
    Адрес сравнивается по ключу — база могла быть снята с другим написанием
    `--site`. Одинаковых находок на странице бывает несколько: считаются штуки.

    У находок с предметом (бот, цель ссылки, страница-близнец) сравнивается
    и он: новая — та, у которой появился предмет, которого раньше не было.
    Битых ссылок стало меньше — не новая находка и не исчезнувшая; ссылка
    ведёт в другое место — новая. Полный предмет берётся из поля `subject`,
    а не из укороченного текста.

    Находка, которую с тех пор приняли через ignore (`accepted`), — не
    исчезнувшая: она на сайте, её только перестали считать. Находки проверок,
    которые в этот раз не шли (`unchecked` — их коды), тоже не исчезли:
    их не искали.
    """
    # Страница, чей noindex теперь представлен находкой `noindex-group`, не
    # «исчезла» критичной и не «появилась» сведением: она закрыта, как и была.
    grouped, accepted_group = set(), set()
    for level, url, code, message in list(issues) + list(accepted or []):
        if code == "noindex-group":
            grouped.update(subject_of(message) or ())
    # И наоборот: группа базы распалась (часть веток открыли) — оставшиеся
    # закрытыми страницы не «новые» критичные и не «исчезнувшие» сведения.
    for i in old:
        if i.get("code") == "noindex-group" and isinstance(i.get("subject"), list):
            grouped.update(s for s in i["subject"] if isinstance(s, str))
    for level, url, code, message in accepted or []:
        if code == "noindex-group":
            accepted_group.update(subject_of(message) or ())
    # ignore принимает группу по пути раздела, и ветка, закрытая после базы,
    # входила в неё молча. Страница, которой в базе не было среди закрытых,
    # — новая критичная, даже если принятая группа её поглотила.
    was_closed = {url_key(i.get("url") or "") for i in old if i.get("code") == "noindex"}

    def key(level, url, code):
        address = url_key(url or "")
        if code == "noindex" and address in grouped:
            level = "grouped"
        return level, code, address

    # База до 1.25 не хранит полный предмет: тогда обе стороны сравниваются
    # по тексту, иначе полный предмет новой стороны против укороченного
    # старого дал бы «новые» находки на ровном месте.
    # Решается по коду: в базе 1.25–1.28 полный предмет есть у битых ссылок,
    # но не у незаполненных мест шаблона и ссылок не в той форме.
    full = {i.get("code") for i in old if isinstance(i.get("subject"), list)}

    def subject(code, message, given):
        if code in full and given is not None:
            return _subject(code, message or "", given)
        return _subject(code, message or "")

    def subjects(items):
        out = defaultdict(set)
        for level, url, code, message, given in items:
            got = subject(code, message, given)
            if got or code in _SUBJECT_CODES:
                out[key(level, url, code)].update(got)
        return out

    old_items = [(i.get("level"), i.get("url"), i.get("code"), i.get("message"),
                  i.get("subject") if isinstance(i.get("subject"), list) else None)
                 for i in old]
    new_items = [(level, url, code, message, subject_of(message))
                 for level, url, code, message in issues]
    had, has = subjects(old_items), subjects(new_items)

    # Укороченный предмет (большая группа дублей: записаны первые адреса
    # группы) — окно, а не список: убрали первую страницу группы, и окно
    # сдвинулось у всех. Такая находка новая, только если окна не
    # пересекаются вовсе.
    partial = set()
    for i in old:
        total, given = i.get("subject_total"), i.get("subject")
        if (isinstance(total, int) and not isinstance(total, bool)
                and isinstance(given, list) and total > len(given)):
            partial.add(key(i.get("level"), i.get("url"), i.get("code")))
    for level, url, code, message in issues:
        if getattr(message, "total", 0) > len(subject_of(message) or ()):
            partial.add(key(level, url, code))

    def changed(item, other):
        level, url, code, message, given = item
        k = key(level, url, code)
        mine = set(subject(code, message, given))
        if k in partial:
            return k in other and bool(other[k]) and bool(mine) and not (mine & other[k])
        # Пустой предмет на той стороне — неизвестный, а не «никакой»: у дубля
        # из группы, сравненной с образцом, близнец — артефакт выборки.
        return k in other and bool(other[k]) and bool(mine - other[k])

    def moved(item, other):
        level, url, code, message, given = item
        k = key(level, url, code)
        mine = set(subject(code, message, given))
        return k in other and bool(mine) and bool(other[k]) and not (mine & other[k])

    before = Counter(key(l, u, c) for l, u, c, _, _ in old_items)
    now = Counter(key(l, u, c) for l, u, c, _, _ in new_items)
    new, seen = [], Counter()
    for item in new_items:
        level, url, code, message, _ = item
        k = key(level, url, code)
        seen[k] += 1
        if seen[k] > before[k] or changed(item, had):
            if (code == "noindex" and k[2] in accepted_group
                    and k[2] not in was_closed):
                level = "critical"
            new.append({"level": level, "url": url, "code": code, "message": message})
    kept_items = [(level, url, code, message, subject_of(message))
                  for level, url, code, message in accepted or []]
    kept = Counter(key(l, u, c) for l, u, c, _, _ in kept_items)
    has_kept = subjects(new_items + kept_items)
    fixed, still, skipped, gone = [], [], [], Counter()
    for item, raw in zip(old_items, old):
        k = key(*item[:3])
        gone[k] += 1
        # Исчезла — когда не осталось ни одного её предмета. Из трёх
        # битых ссылок починили одну, из группы трёх дублей переписали одну
        # страницу — находка на месте, а не «исчезла».
        if not (gone[k] > now[k] or moved(item, has)):
            continue
        if item[2] in unchecked:
            skipped.append(raw)
        elif kept[k] and not (gone[k] > now[k] + kept[k] or moved(item, has_kept)):
            still.append(raw)
        else:
            fixed.append(raw)
    return {"new": new, "fixed": fixed, "accepted": still, "unchecked": skipped}


def baseline_method(path: str) -> str:
    """Каким методом база искала дубли: попарно или LSH (с 1.10 в JSON)."""
    got = (read_json_object(path) or {}).get("duplicate_method")
    return got if isinstance(got, str) else ""


def _default_sitemap(args) -> None:
    """Без --sitemap — sitemap.xml сборки, если он там есть: сверять есть с чем."""
    if getattr(args, "sitemap", None) or not getattr(args, "root", ""):
        return
    found = os.path.join(args.root, "sitemap.xml")
    if os.path.isfile(found):
        args.sitemap = [found]
        say(tr("sitemap: {a0} — из сборки; другой задаётся --sitemap", a0=found))


def _project_file(args) -> str:
    """indexgap.json без побочных эффектов: --config, затем текущий каталог."""
    explicit = getattr(args, "config", "") or ""
    if explicit:
        return explicit if os.path.isfile(explicit) else ""
    for name in PROJECT_FILES:
        candidate = os.path.join(os.getcwd(), name)
        if os.path.isfile(candidate):
            return candidate
    return ""


def _default_brand(args, required: bool = True) -> str:
    """
    --brand по умолчанию: поле "brand" в indexgap.json (путь к brand.json или
    название), затем brand.json рядом с indexgap.json или в текущем каталоге.
    Найденное записывается в args.brand; не нашлось и `required` — ошибка словами.
    """
    if getattr(args, "brand", ""):
        return args.brand
    path = _project_file(args)
    base = os.path.dirname(os.path.abspath(path)) if path else os.getcwd()
    found = ""
    value = _config_data(path).get("brand") if path else None
    if isinstance(value, str) and value.strip():
        value = value.strip()
        candidate = value if os.path.isabs(value) else os.path.join(base, value)
        found = candidate if os.path.isfile(candidate) else value
    elif os.path.isfile(os.path.join(base, "brand.json")):
        found = os.path.join(base, "brand.json")
    if found:
        say(tr("Бренд: {a0} — по умолчанию; другой задаётся --brand", a0=found))
    elif required:
        raise SourceError(tr("Нужен бренд: --brand brand.json (или название). По умолчанию "
                             "берётся \"brand\" из indexgap.json или brand.json рядом с ним."))
    args.brand = found
    return found


def _sitemaps(args) -> dict:
    """Sitemap читается один раз за команду: по сети это запросы, а не файл."""
    cached = getattr(args, "_sitemaps", None)
    if cached is None:
        cached = doctor.read_sitemaps(args.sitemap)
        args._sitemaps = cached
    return cached


def _sitemap_notes(args, sm: dict) -> list:
    """
    Что сказать о прочитанном sitemap в отчёте и JSON, а не только в консоли:
    в CI остаются только они. Непрочитанный дочерний файл значит, что шаг
    «в sitemap» и список «нет в sitemap» неполные.
    """
    notes = [tr("sitemap прочитан не целиком: {a0}. Шаг «в sitemap» и список «нет в "
                "sitemap» неполные", a0=error) for error in sm.get("errors") or ()]
    notes += list(sm.get("warnings") or ())
    site = urlsplit(args.site or "")
    if site.scheme and site.netloc:
        other = [u for u in sm.get("urls") or ()
                 if u.lower().startswith(("http://", "https://"))
                 and doctor._host(u) == doctor._host(args.site)
                 and (urlsplit(u).scheme.lower() != site.scheme.lower()
                      or urlsplit(u).netloc.lower() != site.netloc.lower())]
        if other:
            notes.append(tr(
                "{a0} адрес(ов) в sitemap — не на {a1}, а на другой схеме или хосте ({a2}): "
                "каждый из них отвечает редиректом, и Search Console отметит их как "
                "«страница с переадресацией». В sitemap нужны адреса как в --site",
                a0=len(other), a1=f"{site.scheme}://{site.netloc}", a2=other[0]))
    return notes


def _lastmod_issues(args) -> list:
    """
    `lastmod-fake` по sitemap из --sitemap, а без флага — по sitemap.xml сборки:
    дату сборки на всех адресах ставит генератор сайта, и видно это до деплоя.
    """
    if getattr(args, "sitemap", None):
        return doctor.fake_lastmod(_sitemaps(args))
    path = _build_file(args.root, "sitemap.xml")
    return doctor.fake_lastmod(doctor.read_sitemaps([path])) if path else []


def _news_sitemaps(args):
    """
    Sitemap для проверки новостного sitemap (`news-sitemap`): из --sitemap, а
    без флага — sitemap.xml сборки и лежащие рядом файлы с «news» в имени
    (news-sitemap.xml, sitemap-news.xml): новостной sitemap часто отдельный.
    Ничего нет — None: об отсутствии сказать нечего.
    """
    given = list(getattr(args, "sitemap", None) or ())
    read = _sitemaps(args) if given else None
    root = getattr(args, "root", "") or ""
    paths = [] if given or not root else [p for p in [_build_file(root, "sitemap.xml")] if p]
    if root and os.path.isdir(root):
        known = {os.path.abspath(s) for s in given if "://" not in s}
        paths += sorted(path for path in (os.path.join(root, name) for name in os.listdir(root)
                                          if name.lower().endswith(".xml")
                                          and "news" in name.lower())
                        if os.path.abspath(path) not in known)
    if not paths:
        return read
    more = doctor.read_sitemaps(paths)
    if read is None:
        return more
    return {"urls": list(read.get("urls") or ()) + list(more.get("urls") or ()),
            "news": list(read.get("news") or ()) + list(more.get("news") or ())}


def _sitemap_hreflang(args, pages) -> None:
    """hreflang, объявленный в sitemap, отдаётся страницам до проверок."""
    if not getattr(args, "sitemap", None):
        return
    given = doctor.apply_sitemap_alternates(pages, _sitemaps(args).get("alternates"))
    if given:
        say(tr("hreflang взят из sitemap для {a0} страниц(ы): в самих страницах "
                 "его нет или он неполный", a0=given))


def _warn_stale_skills(config_path: str) -> None:
    """
    `pipx upgrade` обновляет пакет, но не скиллы, которые init положил в
    проект: агент там читает инструкции старой версии.
    """
    root = os.path.dirname(os.path.abspath(config_path)) if config_path else os.getcwd()
    try:
        stale = install.stale_skills(root)
    except OSError:
        return
    if stale:
        say(tr("  ! скиллы в .claude/skills/ от другой версии indexgap: {a0}. "
                 "Обнови их командой `indexgap init` в корне проекта — indexgap.json "
                 "она не трогает", a0=", ".join(stale)))


def _analyse(args, pages=None, show_stack=False):
    """
    Общая часть `check`, `brief` и `diff`: загрузить страницы, применить
    профиль, прогнать все локальные проверки.

    Наряды выписываются по тем же находкам, что попадают в отчёт. Считай
    `brief` их сам — он бы со временем разошёлся с `check`, и человек получил
    бы задание чинить то, чего в отчёте нет. `diff` приносит страницы уже
    загруженными: обе сборки он читает сам, для сравнения страниц.
    """
    config_path = apply_project_defaults(args)
    if pages is None:
        _warn_stale_skills(config_path)
        pages = _load(args)
    rows = _read_rows(args)
    # Тот же файл, из которого взяты site, pages и профиль: иначе пороги и
    # ignore читались из другого indexgap.json (или не читались вовсе).
    project = settings.resolve(args.root, pages, rows, args.keyword,
                               args.config or config_path)
    project = profiles.apply(project, args.profile or project.get("profile"))
    _describe_project(project, rows)
    # Стек считается всегда: наряды `brief` берут из него совет для js-shell.
    # Печатается только там, где о нём спросили, — у check.
    stack = stacks.detect(args.root, pages, project.get("checks"))
    if show_stack and stacks.describe(stack):
        say(stacks.describe(stack))
    say(tr("Профиль — {a0} ({a1})", a0=tr(project['_profile_title']),
             a1=project['_profile']))

    _sitemap_hreflang(args, pages)
    robots_path = ""
    blocked = set()
    base = urlsplit(args.site or "").path.strip("/")
    if not args.no_aeo:
        robots_path = args.robots or _guess_robots(args)
        if base and robots_path and not args.robots:
            # Поисковик читает только robots.txt в корне хоста. Файл сборки,
            # которая живёт под /repo/, не действует — судить по нему нельзя.
            robots_path = None
        else:
            blocked = aeo.blocked_urls(pages, aeo.read_robots(robots_path))
    analysis = checks.run_all(pages, home_url=_home_url(args, pages),
                              cfg=project.get("checks"),
                              language=project.get("language", ""), blocked=blocked)
    analysis["robots_blocked"] = sorted(blocked)
    notes = list(project.get("_config_notes") or []) + list(analysis.get("notes") or [])

    content_result = None
    if project["_skip_facts"]:
        notes.append(tr("сверка фактов и швов шаблона выключена профилем «{a0}»: страницы не порождаются датасетом, сверять не с чем. Молчание здесь — не «всё хорошо»", a0=project['_profile']))
    elif args.no_content:
        if rows:
            # Датасет прочитан, единицы из него выведены и напечатаны, а
            # сверки нет — без заметки это выглядело как «факты в порядке».
            notes.append(tr("--no-content выключает сверку фактов: датасет прочитан, но с ним ничего не сверялось. Молчание здесь — не «всё хорошо»"))
    else:
        cfg = dict(project.get("content") or {})
        cfg["vague_anchors"] = project.get("vague_anchors", [])
        content_result = content.run(pages, rows, args.keyword, args.root,
                                     cfg=cfg, fact_units=project.get("fact_units"))
        analysis["issues"] += content_result["issues"]
        notes += content_result.get("notes") or []
        if rows:
            say(tr("Сверено с датасетом: {a0} из {a1}", a0=content_result['matched_rows'], a1=len(pages)))
            if content_result["unmatched"]:
                say(tr("  не сопоставлено: {a0} (проверь keyword во фронтматтере или имена папок)", a0=len(content_result['unmatched'])))
            orphan_rows = content_result.get("rows_without_page") or []
            if orphan_rows:
                say(tr("  строк датасета без страницы: {a0} — например: {a1}",
                         a0=len(orphan_rows), a1=", ".join(orphan_rows[:3])))

    if project["_checks_freshness"]:
        fresh = freshness.check(pages, project.get("freshness"))
        analysis["issues"] += fresh["issues"]
        say(tr("Датировано страниц: {a0} из {a1}", a0=fresh['dated'], a1=len(pages))
              + (tr(", просрочено {a0}", a0=fresh['stale']) if fresh["stale"] else ""))
        if fresh["note"]:
            notes.append(fresh["note"])

    if project.get("_page_types"):
        # Профиль бизнеса: какие типы страниц есть и каких сайт такого типа обычно не лишён.
        found = pagetypes.run(pages, project["_profile"], project["_page_types"],
                              site=args.site or "", sitemap=_news_sitemaps(args))
        analysis["issues"] += found["issues"]
        analysis["page_types"] = {"found": found["found"], "missing": found["missing"],
                                  "external": found["external"]}
        say(pagetypes.summary(found, project["_page_types"]))

    aeo_result = None
    if not args.no_aeo:
        if robots_path is None:
            parts = urlsplit(args.site)
            notes.append(tr(
                "robots.txt в сборке не действует: сайт живёт под /{a0}/, а поисковики "
                "читают только {a1}://{a2}/robots.txt. Правила из него не проверялись; "
                "настоящий файл хоста можно передать через --robots",
                a0=base, a1=parts.scheme or "https", a2=parts.netloc))
            robots_path = ""
        aeo_result = aeo.run(pages, robots_path, cfg=project.get("aeo"))
        if base and not args.robots:
            aeo_result["issues"] = [i for i in aeo_result["issues"] if i[2] != "no-robots"]
        analysis["issues"] += aeo_result["issues"]
        notes += aeo.content_signal_notes(aeo_result["robots"])

    analysis["issues"] += _lastmod_issues(args)
    if getattr(args, "forms", False):
        analysis["issues"] += analytics.check_forms(pages)
    analysis["issues"] = checks.collapse_closed_groups(analysis["issues"], pages)
    _note_stack_fix(stack, analysis["issues"], notes)
    if not getattr(args, "sitemap", None):
        # sitemap сборки знает, какие закрытые страницы владелец убрал и из
        # списка: такой noindex — решение. Остальное без --sitemap не сверяется.
        own = _build_sitemap_urls(args)
        if own:
            analysis["issues"] = checks.closed_against_sitemap(
                analysis["issues"], notes, pages, own, build=True)
    analysis["issues"] = checks.sort_issues(
        checks.drop_closed_noise(analysis["issues"], pages))
    analysis["issues"], accepted = checks.apply_ignore(
        analysis["issues"], project.get("ignore"), args.site)
    analysis["accepted"] = accepted
    # Карточка отчёта и JSON считают сирот по графу, консоль — по находкам.
    # Закрытые копии и принятые намеренно убраны из находок — и из графа.
    graph = analysis.get("graph") or {}
    for field, code in (("orphans", "orphan"), ("unreachable", "unreachable")):
        if field in graph:
            kept = {i[1] for i in analysis["issues"] if i[2] == code}
            graph[field] = [u for u in graph[field] if u in kept]
    if accepted:
        _drop_accepted_lists(analysis, notes, accepted)
        say(tr("Принято намеренно (ignore в indexgap.json): {a0} — в счёт и в наряды не идут",
                 a0=len(accepted)))
    return {"pages": pages, "rows": rows, "project": project,
            "analysis": analysis, "notes": notes,
            "template_notes": checks.template_wide(analysis["issues"],
                                                   len(pages), pages=pages),
            "templates": checks.template_risk(analysis["issues"], pages),
            "content": content_result, "aeo": aeo_result, "stack": stack}


def _note_stack_fix(stack: dict, issues: list, notes: list) -> None:
    """
    Пустые оболочки есть — к общей заметке о них добавляется совет под стек:
    «нужен серверный рендеринг» в Next.js и в SPA на Vite чинится по-разному.
    """
    line = stacks.fix_line(stack)
    if line and any(i[2] == "js-shell" for i in issues):
        notes.append("js-shell — " + line)


_DUP_CODES = ("near-duplicate", "similar", "duplicate-risk")


def _drop_accepted_lists(analysis: dict, notes: list, accepted: list) -> None:
    """
    Принятое намеренно уходит и из списков сирот и пар, и из совета чинить
    группы дублей: счётчики консоли его уже не считали, а JSON и заметка — да.
    """
    graph = analysis.get("graph") or {}
    for code, key in (("orphan", "orphans"), ("unreachable", "unreachable")):
        gone = {i[1] for i in accepted if i[2] == code}
        left = {i[1] for i in analysis["issues"] if i[2] == code}
        if gone and isinstance(graph.get(key), list):
            graph[key] = [u for u in graph[key] if u not in gone or u in left]
    gone = {i[1] for i in accepted if i[2] in _DUP_CODES}
    if not gone:
        return
    left = {i[1] for i in analysis["issues"] if i[2] in _DUP_CODES}
    analysis["duplicates"] = [
        (a, b, j) for a, b, j in analysis.get("duplicates") or []
        if not ((a.url in gone or b.url in gone) and a.url not in left and b.url not in left)]
    note = analysis.get("duplicate_group_note")
    if note and note in notes and not any(i[2] == "near-duplicate" for i in analysis["issues"]):
        notes.remove(note)


def _duplicates_json(analysis: dict) -> dict:
    """
    Пары похожих страниц для JSON. Большая группа почти-дублей пишется
    составом: двести клонов давали 19 900 строк пар и десятки мегабайт, а
    читать в них нечего — все страницы группы совпадают друг с другом.
    В `duplicates` остаются пары вне таких групп и пары между группой и
    остальными страницами; `duplicate_pairs` — сколько пар найдено всего.
    """
    pairs = analysis.get("duplicates") or []
    groups = checks.duplicate_groups(pairs, analysis.get("config"))
    member_of = {u: n for n, g in enumerate(groups) for u in g}
    inside = defaultdict(list)
    listed = []
    for a, b, j in pairs:
        n = member_of.get(a.url)
        if n is not None and n == member_of.get(b.url):
            inside[n].append(j)
            continue
        listed.append({"a": a.url, "b": b.url, "jaccard": j})
    return {
        "duplicates": listed,
        "duplicate_pairs": len(pairs),
        "duplicate_groups": [
            {"id": g[0], "size": len(g), "members": g,
             "jaccard_min": min(inside[n]) if inside[n] else None,
             "jaccard_max": max(inside[n]) if inside[n] else None}
            for n, g in enumerate(groups)],
    }


def _given_files_exist(args) -> None:
    """
    Путь, названный явно, обязан существовать. Опечатка в `--sitemap` или
    `--robots` раньше давала код 0 и одну строку предупреждения: CI проходил,
    а сверки с sitemap не было вовсе.
    """
    for flag, value in (("--sitemap", getattr(args, "sitemap", None)),
                        ("--robots", getattr(args, "robots", None)),
                        ("--logs", getattr(args, "logs", None)),
                        ("--cite", getattr(args, "cite", None))):
        for item in ([value] if isinstance(value, str) else value or []):
            if item and "://" not in item and not os.path.exists(item):
                raise SourceError(tr("{a0} {a1}: такого файла нет.", a0=flag, a1=item))


def _build_file(folder: str, name: str) -> str:
    return portfolio.build_file(folder, name)


def _guess_robots(args):
    for folder in (args.root, os.path.dirname(os.path.abspath(args.root))):
        found = _build_file(folder, "robots.txt")
        if found:
            return found
    return ""


def _build_sitemap_urls(args) -> list:
    return portfolio.build_sitemap_urls(args.root)


def _check_command(args) -> str:
    """
    Команда, которой проверяют починку, — та же, что нашла находки.

    В наряде стояло `indexgap check --site …`: без indexgap.json она падала,
    а дописанная очевидным образом — шла без `--dataset`, и выдуманные числа
    «исчезали» из отчёта вместе с проверкой.
    """
    import shlex

    def rel(path):
        if not path:
            return path
        try:
            out = os.path.relpath(path)
        except ValueError:
            return path
        return path if out.startswith("..") else out.replace(os.sep, "/")

    parts = ["indexgap", "check"]
    if getattr(args, "root", None):
        parts.append(rel(args.root))
    if getattr(args, "site", None):
        parts += ["--site", args.site]
    if getattr(args, "config", None):
        parts += ["--config", rel(args.config)]
    if getattr(args, "dataset", None):
        parts += ["--dataset", rel(args.dataset)]
        if getattr(args, "keyword", "keyword") != "keyword":
            parts += ["--keyword", args.keyword]
    if getattr(args, "profile", None):
        parts += ["--profile", args.profile]
    if getattr(args, "robots", None):
        parts += ["--robots", rel(args.robots)]
    return " ".join(shlex.quote(p) for p in parts)


def _manifest_path(args, config_path: str = "") -> str:
    """
    Где лежит манифест.

    Названный флагом — там, где назван. Уже существующий рядом со страницами —
    остаётся там: так было раньше, и состояние терять нельзя. Иначе — рядом с
    indexgap.json, в корне проекта: каталог со страницами генератор перед
    сборкой стирает, а вместе с ним стиралась и вся история.
    """
    if getattr(args, "manifest", None):
        return args.manifest
    legacy = os.path.join(args.root, MANIFEST)
    if os.path.isfile(legacy) or not config_path:
        return legacy
    return os.path.join(os.path.dirname(config_path), MANIFEST)


def _first_run_note(manifest_path: str) -> None:
    say(tr("  ! манифеста нет — первый прогон: всё считается новым, у всех страниц "
             "сегодняшний lastmod."))
    say(tr("    Он записан в {a0}. Закоммить его: без него в CI так будет при "
             "каждой сборке.", a0=manifest_path))


def _config_key(config_path: str) -> str:
    """Ключ IndexNow из раздела "indexnow" в indexgap.json — или пусто."""
    if not config_path:
        return ""
    try:
        return str(indexnow.section(indexnow.read_json(config_path)).get("key") or "")
    except SourceError:
        return ""


def _single_project(args) -> dict:
    """Проект из indexgap.json (--config, текущий каталог и выше) и флагов."""
    args.root = getattr(args, "root", "") or ""
    path = apply_project_defaults(args)
    if not path and not args.site:
        raise SourceError(tr("indexgap.json не найден. Запусти `indexgap init` в проекте или "
                             "укажи --config путь/к/indexgap.json."))
    name = os.path.basename(os.path.dirname(os.path.abspath(path))) if path else args.site
    return {"name": name, "site": args.site or "", "root": args.root or "",
            "config": path, "sitemap": getattr(args, "sitemap", "") or "",
            "key": getattr(args, "key", "") or ""}


def _projects(args) -> list:
    if args.portfolio:
        return indexnow.projects_from_portfolio(args.portfolio)
    return [_single_project(args)]


def _read_url_list(path: str) -> list:
    from ..core import read_text
    if not os.path.isfile(path):
        raise SourceError(tr("Файла {a0} нет.", a0=path))
    text, _ = read_text(path)
    return [line.strip() for line in text.splitlines()
            if line.strip() and not line.strip().startswith("#")]


def _print_stack(stack: dict) -> None:
    """
    Стек и — если часть текста рисует JavaScript — кто из ботов его увидит.
    Таблица нужна именно тогда: при готовом HTML все боты видят одно и то же.
    """
    line = stacks.describe(stack)
    if not line:
        return
    say(line)
    if not stacks.shows_bots(stack):
        return
    say(tr("Кто что увидит:"))
    for who, how, sees in stacks.bots_view(stack):
        say(f"  {who}")
        say(f"      {how} → {sees}")
    import textwrap
    for line in textwrap.wrap(stacks.bots_caveat(), width=74, break_on_hyphens=False):
        say(f"  {line}")


def _not_in_build(url: str, root: str, site: str) -> bool:
    """Файл по этому адресу сайта в сборке отсутствует (адрес на хосте --site)."""
    from urllib.parse import unquote, urlsplit
    if not root or not site:
        return False
    if url_key(url).split("/")[2:3] != url_key(site).split("/")[2:3]:
        return False
    base = urlsplit(site).path.rstrip("/")
    path = unquote(urlsplit(url).path)
    if base and path.startswith(base + "/"):
        path = path[len(base):]
    return not os.path.isfile(os.path.join(root, path.lstrip("/")))


def _warn_undeclared(robots_path: str, given, root: str = None, site: str = None) -> None:
    """robots.txt объявляет sitemap-файлы, которых сверке не передали."""
    missing = doctor.undeclared_sitemaps(robots_path, given)
    absent = [u for u in missing if _not_in_build(u, root, site)]
    missing = [u for u in missing if u not in absent]
    for url in absent:
        # evan-moon.github.io: robots.txt называет sitemap-index.xml, а в сборке
        # его нет — живой сайт отвечает 404. Советовать «добавь --sitemap» нельзя.
        say(tr("  ! robots.txt указывает на sitemap, которого нет в сборке: {a0} — "
                 "на живом сайте это скорее всего 404. Исправь строку Sitemap: или "
                 "собери этот файл", a0=url))
    if not missing:
        return
    say(tr("  ! robots.txt объявляет ещё {a0} sitemap-файл(а), которых нет в "
             "сверке, — шаг «в sitemap» будет занижен. Добавь:", a0=len(missing)))
    for url in missing:
        say(f"      --sitemap {url}")


def _config_data(path: str) -> dict:
    """
    indexgap.json как словарь; нет, не читается или не объект — пустой.
    Кодировку определяет read_text: конфиг бывает и в UTF-16 из Блокнота.
    """
    if not path:
        return {}
    try:
        from ..core import read_text
        data = json.loads(read_text(path)[0])
    except (SourceError, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


_project_config = _config_data


def _cwd_cite_config() -> dict:
    """Раздел `cite` из indexgap.json текущего каталога: адрес и регион провайдеров."""
    for name in PROJECT_FILES:
        data = _project_config(os.path.join(os.getcwd(), name))
        if data:
            cite_cfg = data.get("cite")
            return cite_cfg if isinstance(cite_cfg, dict) else {}
    return {}


def _config_markets(args):
    """`markets` из indexgap.json: --config, затем текущий каталог и выше."""
    path = apply_project_defaults(args)
    if not path:
        return None, ""
    return _config_data(path).get("markets"), path


REPORT_MARK = "<!-- indexgap-report -->"


def check_out_path(path: str) -> str:
    """
    Отчёт не должен затирать чужой файл.

    `--out ./content/p1/index.html` молча заменял страницу сайта отчётом
    и бодро сообщал «Отчёт записан». Просьба «положи отчёт рядом со страницами»
    — ровно то, что человек говорит агенту.
    """
    if os.path.isdir(path):
        raise SourceError(tr("--out {a0} — это каталог. Укажи имя файла, например {a1}", a0=path, a1=os.path.join(path, 'indexgap-check.html')))
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as fh:
                head = fh.read(4096)
        except OSError:
            head = ""
        if REPORT_MARK not in head:
            raise SourceError(
                tr("--out {a0} уже существует и это не отчёт пакета.\n    Перезаписывать чужой файл я не буду — укажи другое имя.", a0=path))
    return path


def check_json_path(path: str) -> str:
    """
    Данные отчёта не должны затирать чужой файл — как и сам отчёт.

    `--out package.html` писал рядом `package.json` и заменял им настоящий,
    а портфель с `--out pf.html` перезаписывал собственный входной `pf.json`.
    Своим файл считается по метке внутри; отчёты прежних версий, где метки
    ещё не было, узнаются по имени `indexgap-…` или по соседнему HTML-отчёту.
    """
    if not os.path.exists(path):
        return path
    if os.path.isdir(path):
        raise SourceError(tr("{a0} — это каталог, а нужен файл.", a0=path))
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            head = fh.read(4096)
    except OSError:
        head = ""
    if f'"{JSON_MARK}"' in head or os.path.basename(path).startswith("indexgap-"):
        return path
    # Отчёт рядом может зваться и без расширения: `--out report`.
    stem = os.path.splitext(path)[0]
    for sibling in (stem + ".html", stem + ".htm", stem):
        try:
            with open(sibling, "r", encoding="utf-8", errors="ignore") as fh:
                if REPORT_MARK in fh.read(4096):
                    return path
        except OSError:
            continue
    raise SourceError(tr(
        "{a0} уже существует и это не данные отчёта indexgap.\n    Перезаписывать "
        "чужой файл я не буду — укажи другое имя через --out.", a0=path))


def _write_json(path, payload):
    from .. import __version__
    if isinstance(payload, dict):
        # `schema` меняется, только когда меняется смысл полей: по нему CI
        # узнаёт, что разбирать ответ надо иначе. Версия пакета — для людей.
        payload = {JSON_MARK: __version__, "schema": JSON_SCHEMA, **payload}
    text = json.dumps(payload, ensure_ascii=False, indent=2, default=str)
    # Текст ошибки провайдера в результате мог унести ключ: на диск — без него.
    write_file(check_json_path(path), keystore.mask_report(text))


def report_pair(out: str) -> tuple:
    """
    Пути отчёта и его данных из `--out`. Имя с `.json` — это имя данных:
    раньше в него писался HTML, данные шли туда же, и второй запуск
    отказывался перезаписывать «чужой» файл.
    """
    stem, ext = os.path.splitext(out)
    if os.path.basename(out).lower() in (".json", ".html"):
        # `--out .json`: splitext видит скрытый файл без расширения, и данные
        # уходили в `.json.json`.
        stem, ext = os.path.join(os.path.dirname(out), "indexgap-report"), os.path.basename(out)
        out = stem + ext.lower()
    if ext.lower() == ".json":
        return stem + ".html", out
    return out, stem + ".json"


def _check_report_pair(out: str) -> None:
    """Оба файла отчёта проверяются до работы, а не после неё."""
    if not (out or "").strip():
        raise SourceError(tr("--out пустой: укажи имя файла отчёта, например indexgap-check.html"))
    html_path, json_path = report_pair(out)
    check_out_path(html_path)
    check_json_path(json_path)
