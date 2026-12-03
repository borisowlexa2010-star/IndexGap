# -*- coding: utf-8 -*-
"""
Командная строка. Восемь команд, каждая делает ровно одну вещь.

    indexgap init                                    ← первое, что делает человек
    indexgap plan    keywords.csv --keyword keyword
    indexgap check   ./content --site https://example.com
    indexgap diff    ./prod ./out --site https://example.com
    indexgap sitemap ./content --site https://example.com --out-dir ./public
    indexgap notify  ./content --site https://example.com --key <свой-ключ>
    indexgap doctor  ./content --site https://example.com --sitemap ./public/sitemap.xml
    indexgap fetch   https://example.com --out-dir ./live   ← когда сборки нет

Ничего не отправляется наружу без явного флага --send.

Правила вывода, добытые аудитом: никаких трейсбеков там, где виновата опечатка
в пути; никаких молчаливых нулей; отчёты разных команд не затирают друг друга.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import sys
from collections import Counter, defaultdict
from urllib.parse import urlsplit

from . import (aeo, argparse_ru, checks, cite, content, crawlers, doctor, engines, fetch, freshness, generate,
               history,
               install, portfolio, profiles, publish, repair, report, settings,
               sources, stacks)
from . import diff as diffs
from . import i18n
from . import prompts as prompts_mod
from .i18n import tr
from .subject import subject_of
from .core import (SourceError, check_site_url, default_jobs, load_manifest, load_pages,
                   save_manifest, url_key)

MANIFEST = ".indexgap-manifest.json"


def _setup_output():
    """
    Русский вывод не должен ронять консоль Windows.

    cp866 — кодировка cmd.exe по умолчанию, cp1251 Python берёт, когда stdout
    уходит в пайп, то есть при запуске через агента. Раньше первая же строка
    с тире валила команду с UnicodeEncodeError, и отчёт не создавался вовсе.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
        except (AttributeError, ValueError, OSError):
            pass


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
        from .core import read_text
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
    return path


def _load(args):
    if args.root and not args.site and os.path.isdir(args.root):
        # Адрес сайта часто лежит рядом: canonical главной, sitemap.xml,
        # строка Sitemap: в robots.txt. Демо-сайт из README без --site
        # отвечал «не хватает данных», хотя адрес был в двух файлах рядом.
        from .install import detect_site
        guessed = detect_site(args.root, ".")
        if guessed:
            args.site = guessed
            print(tr("Адрес сайта взят из файлов рядом со страницами: {a0} — если не так, "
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
        print(f"  ! {problem}")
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
    print(tr("Разобрано страниц: {a0}", a0=len(pages)))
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
        print(tr("  ! колонка с ключом не названа `keyword` — взята «{a0}». Если это не она, укажи явно: --keyword <имя колонки>", a0=found))
        args.keyword = found
        return found
    raise SourceError(
        tr("Колонки с ключевым словом в {a0} не нашлось.\n    Есть: {a1}\n    Укажи нужную: --keyword <имя колонки>", a0=path, a1=', '.join(fields)))


def _collect_indexed(args, rejected: dict = None) -> tuple:
    """
    Собирает выгрузки из --indexed (можно несколько) и --gsc.

    Возвращает две части: панели вебмастера и всё остальное — Ahrefs, Semrush,
    краулеры, аналитику. Смешивать их в одну кучу нельзя: у них разный смысл,
    и отчёт обязан называть вещи своими именами.

    В `rejected` (если передан) складываются страницы, которые панель сама
    назвала не проиндексированными, — `{источник: {адрес: причина}}`.
    """
    specs = list(getattr(args, "indexed", None) or [])
    if getattr(args, "gsc", None):
        specs.append(f"google={args.gsc}")
    if not specs:
        return {}, {}, {}, []
    result = doctor.read_sources(specs, site=getattr(args, "site", "") or "")
    by_engine, by_source = result["by_engine"], result["by_source"]
    if rejected is not None:
        rejected.update(result.get("excluded") or {})
    cited = result.get("cited") or {}
    impressions = result.get("impressions") or []
    for note in result["notes"]:
        print(f"  ! {note}")
    if by_engine:
        summary = ", ".join(f"{n}: {doctor.count_pages(u)}" for n, u in sorted(by_engine.items()))
        print(tr("Индексация — {a0}", a0=summary))
    if by_source:
        summary = ", ".join(
            f"{n} ({tr(sources.KIND_TITLE[sources.kind_of(n)])}): {doctor.count_pages(u)}"
            for n, u in sorted(by_source.items()))
        print(tr("Прочие источники — {a0}", a0=summary))
    for name, counts in sorted(cited.items()):
        print(tr("Цитирование — {a0}: {a1} страниц(ы), {a2} цитирований",
                 a0=sources.title_of(name), a1=sum(1 for n in counts.values() if n > 0),
                 a2=sum(counts.values())))
    for line in sources.describe(list(by_engine) + list(by_source) + list(cited)):
        print(tr("  что это доказывает → {a0}", a0=line))
    for note in engines.describe_coverage(list(by_engine)):
        print(tr("  не покрыто → {a0}", a0=note))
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
    print(tr("Проект — ") + "; ".join(parts))


def _read_rows(args):
    if not getattr(args, "dataset", None):
        return []
    data = generate.read_dataset(args.dataset)
    for problem in data["problems"]:
        print(f"  ! {problem}")
    if not data["rows"]:
        # Пустой датасет — не «всё сходится»: сверка фактов просто не шла.
        print("  ! " + tr("в датасете {a0} нет ни одной строки — числа страниц не сверялись", a0=args.dataset))
    resolve_keyword_field(args, data["fields"], args.dataset)
    return data["rows"]


JSON_MARK = "_indexgap"
JSON_SCHEMA = 2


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
    from . import __version__
    if isinstance(payload, dict):
        # `schema` меняется, только когда меняется смысл полей: по нему CI
        # узнаёт, что разбирать ответ надо иначе. Версия пакета — для людей.
        payload = {JSON_MARK: __version__, "schema": JSON_SCHEMA, **payload}
    with open(check_json_path(path), "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2, default=str)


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
    try:
        # utf-8-sig: базу, пересохранённую в Блокноте, открывает с BOM.
        with open(path, "r", encoding="utf-8-sig") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        data = None
    if (not isinstance(data, dict) or JSON_MARK not in data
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
                  "duplicate-description", "translations-parked", "heavy-images"}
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
    "price-not-text", "robots-no-sitemap", "robots-unreadable"})
CONTENT_CODES = FACT_CODES | frozenset({
    "brief-left", "llm-leftover", "mojibake", "same-opening", "still-draft",
    "template-skeleton", "unfilled-slot", "vague-anchor"})


def baseline_coverage(path: str, old: list) -> dict:
    """
    Какие проверки шли в прогоне базовой линии. Читается до работы, как и
    сама база. В базе до 1.25 поля `coverage` нет: сверка фактов тогда была,
    если среди находок есть её коды.
    """
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:
            got = json.load(fh).get("coverage")
    except (OSError, ValueError, AttributeError):
        got = None
    got = dict(got) if isinstance(got, dict) else {}
    if not isinstance(got.get("facts"), bool):
        got["facts"] = any(i.get("code") in FACT_CODES for i in old)
    # База до 1.29 этих полей не хранит: проверка шла, если есть её коды.
    for name, codes in (("aeo", AEO_CODES), ("content", CONTENT_CODES)):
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
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:
            got = json.load(fh).get("duplicate_method")
    except (OSError, ValueError, AttributeError):
        got = None
    return got if isinstance(got, str) else ""


def _print_baseline(path: str, diff: dict) -> None:
    new = diff["new"]
    crit = [i for i in new if i["level"] == "critical"]
    print(tr("Против базовой линии {a0}: новых находок {a1}, из них критичных {a2}; "
             "исчезло {a3}.", a0=path, a1=len(new), a2=len(crit), a3=len(diff["fixed"])))
    for item in (crit or new)[:5]:
        print(f"  + {item['level']:<8} {item['code']:<22} {item['url']}")
    if len(crit or new) > 5:
        print(tr("  … и ещё {a0}", a0=len(crit or new) - 5))
    if diff.get("accepted"):
        print(tr("  находок базы, принятых с тех пор через ignore: {a0} — они на "
                 "сайте и в «исчезло» не входят", a0=len(diff["accepted"])))
    unchecked = diff.get("unchecked") or []
    facts = sum(1 for i in unchecked if i.get("code") in FACT_CODES)
    off = diff.get("facts_off")
    if off == "--no-content":
        print(tr("  ! база снята со сверкой фактов по датасету, а в этом прогоне её "
                 "выключил --no-content: {a0} находок сверки не проверены и в "
                 "«исчезло» не входят, а новые числа не сверялись. Запусти без "
                 "--no-content", a0=facts))
    elif off and off is not True:
        print(tr("  ! база снята со сверкой фактов по датасету, а профиль «{a1}» "
                 "фактов не сверяет: {a0} находок сверки не проверены и в «исчезло» "
                 "не входят", a0=facts, a1=off))
    elif off:
        print(tr("  ! база снята со сверкой фактов по датасету, этот прогон — без "
                 "неё: {a0} находок сверки не проверены и в «исчезло» не входят, "
                 "а новые числа не сверялись. Передай тот же --dataset",
                 a0=facts))
    if diff.get("checks_off"):
        print(tr("  ! база снята с проверками, выключенными в этом прогоне ({a0}): "
                 "{a1} находок базы не проверены и в «исчезло» не входят",
                 a0=", ".join(diff["checks_off"]), a1=len(unchecked) - facts))
    elif len(unchecked) > facts:
        print(tr("  находок базы из проверок, выключенных в этом прогоне: {a0} — их "
                 "не искали, и в «исчезло» они не входят", a0=len(unchecked) - facts))
    if diff.get("duplicate_method_changed"):
        # Сайт перешёл порог exact_below: LSH находит пары с вероятностью, и
        # пропавший дубль может оказаться пропущенным, а не исправленным.
        gone = sum(1 for i in diff["fixed"] if i.get("code") in ("near-duplicate", "similar"))
        print(tr("  ! база искала дубли методом «{a0}», этот прогон — «{a1}» (порог "
                 "exact_below): из исчезнувших {a2} — находки о дублях, их сравнение "
                 "приблизительно. Для точной сверки задай тот же метод через "
                 "checks.exact_below", a0=diff["duplicate_method_changed"][0],
                 a1=diff["duplicate_method_changed"][1], a2=gone))


# ── команды ───────────────────────────────────────────────────────────────────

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


def _sitemap_hreflang(args, pages) -> None:
    """hreflang, объявленный в sitemap, отдаётся страницам до проверок."""
    if not getattr(args, "sitemap", None):
        return
    given = doctor.apply_sitemap_alternates(pages, _sitemaps(args).get("alternates"))
    if given:
        print(tr("hreflang взят из sitemap для {a0} страниц(ы): в самих страницах "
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
        print(tr("  ! скиллы в .claude/skills/ от другой версии indexgap: {a0}. "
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
        print(stacks.describe(stack))
    print(tr("Профиль — {a0} ({a1})", a0=tr(project['_profile_title']),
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
            print(tr("Сверено с датасетом: {a0} из {a1}", a0=content_result['matched_rows'], a1=len(pages)))
            if content_result["unmatched"]:
                print(tr("  не сопоставлено: {a0} (проверь keyword во фронтматтере или имена папок)", a0=len(content_result['unmatched'])))
            orphan_rows = content_result.get("rows_without_page") or []
            if orphan_rows:
                print(tr("  строк датасета без страницы: {a0} — например: {a1}",
                         a0=len(orphan_rows), a1=", ".join(orphan_rows[:3])))

    if project["_checks_freshness"]:
        fresh = freshness.check(pages, project.get("freshness"))
        analysis["issues"] += fresh["issues"]
        print(tr("Датировано страниц: {a0} из {a1}", a0=fresh['dated'], a1=len(pages))
              + (tr(", просрочено {a0}", a0=fresh['stale']) if fresh["stale"] else ""))
        if fresh["note"]:
            notes.append(fresh["note"])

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

    analysis["issues"] += _lastmod_issues(args)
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
        print(tr("Принято намеренно (ignore в indexgap.json): {a0} — в счёт и в наряды не идут",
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


def cmd_check(args):
    _given_files_exist(args)
    _check_report_pair(args.out)
    # База читается до работы: тот же файл может быть и базой, и результатом.
    baseline = load_baseline(args.baseline) if args.baseline else None
    coverage_before = (baseline_coverage(args.baseline, baseline)
                       if baseline is not None else {})
    got = _analyse(args, show_stack=True)
    pages, analysis = got["pages"], got["analysis"]
    notes, content_result, aeo_result = got["notes"], got["content"], got["aeo"]
    # Замечания загрузки уже напечатаны, но в отчёт и JSON идут тоже.
    loaded = list(getattr(args, "_load_problems", None) or [])
    notes[:0] = loaded

    funnel_result = causes = cross = segments = None
    sitemap_urls = None
    rejected = {}
    by_engine, by_source, cited, impressions = _collect_indexed(args, rejected)
    if args.sitemap:
        sm = _sitemaps(args)
        if not sm["urls"] and sm["errors"]:
            # Как у doctor: sitemap просили сверить, а он не читается — это
            # ошибка входа, а не зелёная проверка с примечанием.
            raise SourceError(tr("sitemap не прочитан: {a0}", a0=sm["errors"][0]))
        notes += _sitemap_notes(args, sm)
        if sm["urls"]:
            sitemap_urls = sm["urls"]
            analysis["issues"] = checks.sort_issues(
                checks.closed_against_sitemap(analysis["issues"], notes, pages, sitemap_urls,
                                              complete=not sm["errors"]))
            got["template_notes"] = checks.template_wide(analysis["issues"], len(pages),
                                                         pages=pages)
            got["templates"] = checks.template_risk(analysis["issues"], pages)
        else:
            print(tr("    Сверка с sitemap пропущена — это не значит, что страниц в нём нет."))
        _warn_undeclared(args.robots or _guess_robots(args), args.sitemap, args.root, args.site)
    if sitemap_urls is not None or by_engine or by_source or cited or rejected:
        funnel_result = doctor.funnel(pages, sitemap_urls, None,
                                      by_engine=by_engine, by_source=by_source,
                                      cited=cited, impressions=impressions,
                                      robots_blocked=analysis.get("robots_blocked"),
                                      rejected=rejected)
        causes = doctor.explain(funnel_result, analysis)
        cross = doctor.cross_engine(funnel_result, pages)
        segments = doctor.segments(funnel_result, pages)

    notes += got["template_notes"]
    listed_stubs = checks.stubs_in_sitemap(pages, sitemap_urls)
    if listed_stubs:
        notes.append(tr(
            "в sitemap стоят заглушки-редиректы ({a0}): {a1}. Поисковик отметит их как "
            "страницы с переадресацией — в sitemap нужен адрес, куда они ведут.",
            a0=len(listed_stubs), a1=", ".join(listed_stubs[:5])
            + (tr(" и ещё {a0}", a0=len(listed_stubs) - 5) if len(listed_stubs) > 5 else "")))

    # Покрытие сверки — и в HTML: человек читает отчёт, а не консоль.
    coverage_notes = []
    if content_result and (content_result["matched"] or content_result["unmatched"]):
        coverage_notes.append(tr("Сверено с датасетом: {a0} из {a1}",
                                 a0=content_result['matched_rows'], a1=len(pages)))
        orphan_rows = content_result.get("rows_without_page") or []
        if orphan_rows:
            coverage_notes.append(tr("  строк датасета без страницы: {a0} — например: {a1}",
                                     a0=len(orphan_rows), a1=", ".join(orphan_rows[:10])).strip())
    html_path = report.build(analysis, funnel_result, causes,
                             out_path=check_out_path(report_pair(args.out)[0]), site=args.site,
                             cross=cross, notes=coverage_notes + notes,
                             title=tr("Проверка перед публикацией"),
                             templates=got["templates"], segments=segments)
    json_path = report_pair(args.out)[1]
    coverage = {"facts": bool(content_result and content_result.get("facts_checked")),
                "aeo": aeo_result is not None, "content": content_result is not None}
    diff = None
    if baseline is not None:
        facts_off = bool(coverage_before.get("facts") and not coverage["facts"])
        unchecked, off = set(FACT_CODES if facts_off else ()), []
        # Проверка выключена в этом прогоне, а в базе шла (или база старая и
        # не записала, что шло): её находки не проверены, а не исправлены.
        for name, codes in (("aeo", AEO_CODES), ("content", CONTENT_CODES)):
            if coverage_before.get(name, True) and not coverage[name]:
                unchecked |= codes
                off.append(name)
        diff = compare_baseline(analysis["issues"], baseline,
                                accepted=analysis.get("accepted"), unchecked=unchecked)
        if facts_off and got["project"].get("_skip_facts"):
            # Датасет передан, сверку выключил профиль или флаг: «передай тот
            # же --dataset» тут — неверный совет.
            facts_off = got["project"].get("_profile") or True
        elif facts_off and args.no_content:
            facts_off = "--no-content"
        diff["facts_off"] = facts_off
        diff["checks_off"] = off
        method_before, method_now = baseline_method(args.baseline), analysis.get("duplicate_method")
        diff["duplicate_method_changed"] = ([method_before, method_now]
                                            if method_before and method_now
                                            and method_before != method_now else None)
    _write_json(json_path, {
        "site": args.site,
        "pages": len(pages),
        "notes": notes,
        "issues": _serialize_issues(analysis["issues"]),
        "accepted": _serialize_issues(analysis.get("accepted") or []),
        # Какие проверки шли: следующий --baseline отличит выключенную
        # проверку от исправленных находок.
        "coverage": coverage,
        "orphans": analysis["graph"]["orphans"],
        "unreachable": analysis["graph"]["unreachable"],
        **_duplicates_json(analysis),
        "duplicate_method": analysis.get("duplicate_method"),
        "duplicate_method_label": analysis.get("duplicate_method_label"),
        "duplicates_sampled": bool(analysis.get("duplicates_sampled")),
        "unique_share": analysis["unique_share"],
        "funnel": funnel_result,
        "causes": causes,
        "cross_engine": cross,
        "segments": segments,
        "repeated_skeletons": (content_result or {}).get("repeated_skeletons"),
        "unmatched": (content_result or {}).get("unmatched"),
        "rows_without_page": (content_result or {}).get("rows_without_page"),
        "robots": (aeo_result or {}).get("robots"),
        "templates": got["templates"],
        "stack": got["stack"],
        **({"baseline": dict(path=args.baseline, **diff)} if baseline is not None else {}),
    })

    for note in notes[len(loaded):]:
        print(f"  ! {note}")

    crit = sum(1 for i in analysis["issues"] if i[0] == "critical")
    warn = sum(1 for i in analysis["issues"] if i[0] == "warning")
    # Сироты и похожие пары считаются по тексту и ссылкам. У пустой оболочки
    # ни того, ни другого нет, поэтому показывать её в этих счётчиках —
    # значит четыре раза сообщить об одной беде.
    reported = sum(1 for i in analysis["issues"] if i[2] == "orphan")
    if analysis.get("duplicates_sampled"):
        # Пары групп-клонов показаны выборкой: число не сравнить с попарным
        # прогоном, где 399 клонов дают 79 401 пару.
        print(tr("Критично: {a0}   Внимание: {a1}   Сирот: {a2}   Похожих пар: {a3} (выборка: группы клонов сравнивались с образцом)", a0=crit, a1=warn, a2=reported, a3=len(analysis['duplicates'])))
    else:
        print(tr("Критично: {a0}   Внимание: {a1}   Сирот: {a2}   Похожих пар: {a3}", a0=crit, a1=warn, a2=reported, a3=len(analysis['duplicates'])))
    _print_first_things(analysis["issues"], got["stack"])
    _print_templates(got["templates"])
    print(tr("Отчёт: {a0}\nДанные: {a1}", a0=html_path, a1=json_path))
    if diff is not None:
        _print_baseline(args.baseline, diff)
        # С базой сборку валят только новые критичные находки: старые — долг.
        crit = sum(1 for i in diff["new"] if i["level"] == "critical")
    return 1 if (crit and args.strict) else 0


def _print_first_things(issues, stack=None):
    """
    Три пункта, с которых начинают. Скилл обещает их — теперь они есть.

    Раньше порядок решало только количество. Находка уровня сайта — одна
    правка с самым большим радиусом, но по числу она всегда единица: robots.txt,
    закрывший сайт от всех поисковиков, уступал пятидесяти тонким страницам и
    в список не попадал вовсе. Поэтому находки уровня сайта идут первыми, а
    вместо числа у них написано «сайт».
    """
    from collections import Counter
    from .repair import SITE_LEVEL
    counts = Counter(code for level, _, code, _ in issues if level == "critical")
    warned = Counter(code for level, _, code, _ in issues if level == "warning")
    if warned:
        # Число предупреждений без названий ничего не говорит.
        print(tr("Внимание по видам: {a0}", a0=", ".join(
            f"{code} {n}" for code, n in warned.most_common(4))
            + (tr(" и ещё {a0}", a0=len(warned) - 4) if len(warned) > 4 else "")))
    if not counts:
        return
    site = sorted((c for c in counts if c in SITE_LEVEL),
                  key=lambda c: checks.CODE_WEIGHT.get(c, 99))
    rest = [c for c, _ in counts.most_common() if c not in SITE_LEVEL]
    import textwrap
    print(tr("Чинить в этом порядке:"))
    for code in (site + rest)[:3]:
        label = tr("сайт") if code in SITE_LEVEL else str(counts[code])
        print(f"  {label:>5}  {code}")
        # Совет печатается целиком и по ширине терминала: обрезанный на
        # восьмидесятом символе, он кончался ровно перед тем, что делать.
        for line in textwrap.wrap(report._help(code), width=68):
            print(f"         {line}")
        if code == "js-shell" and stacks.fix_line(stack):
            # Общий совет верен для всех стеков и потому мало кому помогает.
            for line in textwrap.wrap(stacks.fix_line(stack), width=68):
                print(f"         {line}")


def _print_templates(templates: list, limit: int = 5) -> None:
    """Пять самых рискованных шаблонов. Шаблон без риска не печатается."""
    risky = [t for t in templates if t["risk"] > 0][:limit]
    if not risky:
        return
    print(tr("Самые рискованные шаблоны (риск 0–100):"))
    for t in risky:
        top = ", ".join(c["code"] for c in t["top_codes"])
        print(tr("  {a0:>3}  {a1}  — {a2} стр., критично на {a3:.0%}, внимание на {a4:.0%}; {a5}",
                 a0=t["risk"], a1=t["pattern"], a2=t["pages"], a3=t["critical_share"],
                 a4=t["warning_share"], a5=top))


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


def cmd_brief(args):
    """
    Наряды на починку: те же находки, но в виде заданий рядом со страницами.

    Отчёт отвечает на вопрос «что со мной не так», наряд — «что мне сделать».
    Между ними на живом каталоге разница в две тысячи строк: находки схлопнуты
    в свойства шаблона, дубли собраны в группы, страницы отсортированы
    по тяжести. Текст по-прежнему пишет человек или агент — пакет только
    формулирует задачу.
    """
    if args.limit < 0:
        raise SourceError(tr("--limit не может быть отрицательным"))
    got = _analyse(args)
    pages, project, analysis = got["pages"], got["project"], got["analysis"]

    briefs = repair.build(
        pages, analysis, cfg=project.get("checks"),
        template_notes=got["template_notes"],
        rows_by_key=(got["content"] or {}).get("matched"),
        profile_title=project.get("_profile_title", ""), site=args.site,
        root=args.root, verify=_check_command(args), stack=got["stack"])

    by_kind = Counter(b["kind"] for b in briefs)
    page_briefs = by_kind.get("page", 0)
    if not briefs:
        print(tr("\nЧинить нечего: ни одной находки, на которую выписывается наряд."))
        return 0

    print(tr("\nНарядов: {a0}", a0=len(briefs)))
    if by_kind.get("template"):
        print(tr("  шаблон — 1 наряд вместо находок почти на всех страницах"))
    if by_kind.get("site"):
        print(tr("  сайт целиком — 1 наряд: robots.txt, разметка, языковые версии"))
    if by_kind.get("group"):
        print(tr("  групп почти-дублей — {a0}: чинятся группой, поштучно нельзя",
                 a0=by_kind['group']))
    if page_briefs:
        shown = min(page_briefs, args.limit) if args.limit else page_briefs
        print(tr("  страниц — {a0}", a0=page_briefs)
              + (tr(" (запишем {a0} самых тяжёлых)", a0=shown)
                 if shown < page_briefs else ""))

    if not args.write:
        print(tr("\nЭто пробный прогон: ни одного файла не создано. "
                 "Чтобы разложить наряды — добавь --write."))
        return 0

    result = repair.write(briefs, args.out_dir, args.limit)
    print(tr("\nЗаписано в {a0}: {a1} файл(ов)",
             a0=result['dir'], a1=len(result['written'])))
    if result["skipped"]:
        print(tr("  не выписано на {a0} страниц(ы): предел --limit. "
                 "Почини эти и прогони ещё раз — часть остальных уйдёт вместе "
                 "с шаблоном.", a0=result['skipped']))
    print(tr("Наряды перезаписываются при каждом прогоне: это отчёт, "
             "а не исходник. Свои правки держи в страницах, а не в них."))
    return 0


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
    print(tr("  ! манифеста нет — первый прогон: всё считается новым, у всех страниц "
             "сегодняшний lastmod."))
    print(tr("    Он записан в {a0}. Закоммить его: без него в CI так будет при "
             "каждой сборке.", a0=manifest_path))


def _warn_sitemap_blocked(args, pages) -> None:
    """
    Страницы в sitemap, которые robots.txt сборки не пускает обходить.

    Из sitemap они не убираются: что неверно — правило или список, решает
    человек. Но молча записать то, что `check` назовёт критичным, нельзя.
    Как и в `check`, robots.txt сборки под подпутём (/repo/) не действует.
    """
    if urlsplit(args.site or "").path.strip("/"):
        return
    robots_path = _guess_robots(args)
    if not robots_path:
        return
    blocked = aeo.blocked_urls(pages, aeo.read_robots(robots_path))
    listed = sorted(p.url for p in pages if p.url in blocked and publish.indexable(p))
    if listed:
        print(tr("  ! {a0} адрес(ов) в sitemap закрыты в {a1} (Disallow) — поисковик их "
                 "не обойдёт: {a2}. Открой раздел или закрой страницы noindex.",
                 a0=len(listed), a1=robots_path, a2=", ".join(listed[:3])
                 + (" …" if len(listed) > 3 else "")))


def _short_list(urls: list) -> str:
    return ", ".join(urls[:3]) + (" …" if len(urls) > 3 else "")


def _warn_sitemap_shape(args, pages) -> None:
    """
    Адреса sitemap, по которым хостинг ответит не страницей, и sitemap, о
    котором robots.txt не знает. Из sitemap ничего не убирается: что неверно —
    правило, canonical или список, решает человек.
    """
    listed = [p for p in pages if publish.indexable(p)]
    rules, _found = diffs.read_redirects(args.root, urlsplit(args.site or "").netloc)
    if rules:
        keys = {p.key: p for p in pages}
        shadowed = sorted(p.url for p in listed if diffs._shadowed(rules, p, keys))
        if shadowed:
            print(tr("  ! {a0} адрес(ов) в sitemap перехватывает правило хостинга "
                     "(redirects в vercel.json, `301!`/`404!` в _redirects) раньше файла — "
                     "поисковик получит редирект или ошибку, а не страницу: {a1}",
                     a0=len(shadowed), a1=_short_list(shadowed)))
    forms = sorted(p.url for p in listed if p.__dict__.get("_canonical_form"))
    if forms:
        print(tr("  ! {a0} адрес(ов) в sitemap взяты из canonical в форме, которой раскладка "
                 "файлов не отдаёт (check: canonical-form) — хостинг ответит редиректом "
                 "или 404: {a1}. Поправь canonical", a0=len(forms), a1=_short_list(forms)))
    robots_path = _guess_robots(args)
    declared = aeo.read_robots(robots_path).get("sitemaps") or [] if robots_path else []
    if declared:
        mine = publish._shard_loc(args.site or "", args.public_prefix, "sitemap.xml")
        if url_key(mine) not in {url_key(publish.ascii_url(u)) for u in declared} | {
                url_key(u) for u in declared}:
            print(tr("  ! {a0} объявляет другой sitemap ({a1}), а записан {a2} — поисковик "
                     "будет читать объявленный. Пропиши в robots.txt `Sitemap: {a2}`",
                     a0=robots_path, a1=_short_list(declared), a2=mine))


def cmd_sitemap(args):
    config_path = apply_project_defaults(args)
    pages = _load(args)
    manifest_path = _manifest_path(args, config_path)
    first_run = not os.path.isfile(manifest_path)
    manifest = load_manifest(manifest_path)
    if manifest.pop("_broken", False):
        print(tr("  ! манифест был повреждён и прочитан как пустой — у всех страниц будет сегодняшний lastmod"))
    manifest_base = os.path.dirname(os.path.abspath(manifest_path))
    foreign = publish.foreign_sitemap(args.out_dir or args.root, manifest, manifest_base)
    if foreign and not args.force:
        raise SourceError(tr(
            "{a0} уже существует, и написал его не indexgap. Заменять без спроса не "
            "стал.\n    Если заменить нужно — добавь --force; если нет — укажи другой "
            "каталог через --out-dir.", a0=foreign))
    # Манифест проверяется до sitemap: иначе sitemap записан, манифест — нет,
    # и следующий запуск отказывается от «чужого» sitemap.
    manifest_dir = os.path.dirname(os.path.abspath(manifest_path))
    if not os.access(manifest_dir, os.W_OK) or (
            os.path.exists(manifest_path) and not os.access(manifest_path, os.W_OK)):
        raise SourceError(tr("{a0}: сюда нельзя записать манифест — sitemap не строился. "
                             "Укажи другое место через --manifest.", a0=manifest_path))
    if pages and not args.force and not any(publish.indexable(p) for p in pages):
        # Пустой sitemap, уехавший на прод, говорит поисковику «здесь ничего
        # нет». Чаще всего так выглядит правило хостинга, закрывшее всё.
        raise SourceError(tr(
            "Все {a0} страниц закрыты от индекса (noindex, canonical, черновики) — пустой "
            "sitemap не записан.\n    Проверь noindex в шаблоне и X-Robots-Tag в _headers, "
            "netlify.toml, vercel.json. Если так и задумано — добавь --force.", a0=len(pages)))
    if "://" in (args.public_prefix or ""):
        raise SourceError(tr(
            "--public-prefix — путь на сайте ({a0}), а не адрес: шарды лежат на том же "
            "хосте, что и --site. Например: --public-prefix sitemaps", a0=args.public_prefix))
    if first_run:
        _first_run_note(manifest_path)
    before = manifest.get("_included")
    result = publish.build_sitemap(pages, args.out_dir or args.root, args.site,
                                   manifest=manifest,
                                   public_prefix=args.public_prefix,
                                   base_dir=manifest_base, force=args.force)
    save_manifest(manifest_path, result["manifest"])
    print(tr("Включено: {a0}   Исключено (noindex, canonical, черновики): {a1}", a0=result['included'], a1=result['excluded']))
    if result["drafts"]:
        print(tr("  черновиков не опубликовано: {a0} (status: draft во фронтматтере)", a0=len(result['drafts'])))
    for path in result["files"]:
        print(f"  {path}")
    for path in result["removed"]:
        print(tr("  удалён устаревший шард: {a0}", a0=path))
    _warn_sitemap_blocked(args, pages)
    _warn_sitemap_shape(args, pages)
    if (isinstance(before, int) and not isinstance(before, bool) and before >= 5
            and result["included"] * 2 < before):
        # Шаблон раздела получил noindex, а главная осталась открытой: запрет
        # «всё закрыто» тут не срабатывает, а sitemap молча худеет вдвое.
        print(tr("  ! в sitemap {a0} адрес(ов), в прошлый раз было {a1}: больше половины "
                 "выпало разом. Проверь noindex и canonical в шаблонах и X-Robots-Tag "
                 "хостинга — чаще всего так выглядит правило, закрывшее целый раздел",
                 a0=result["included"], a1=before))
    if result["too_long"]:
        print(tr("  ! {a0} адрес(ов) длиннее {a1} символов — поисковик такой адрес из sitemap "
                 "не примет, укороти slug: {a2}", a0=len(result["too_long"]),
                 a1=publish.MAX_LOC_LENGTH - 1, a2=result["too_long"][0][:120] + "…"))
    if args.out_dir and not args.public_prefix and result["shards"]:
        print(tr("  ! шардов больше одного: если ./public не корень сайта, укажи --public-prefix, иначе индекс будет ссылаться не туда"))
    return 0


def _warn_open_criticals(urls: list) -> None:
    """
    Отправка при открытых критичных находках: поисковик придёт за сломанными
    страницами. Последний отчёт `check` лежит в текущем каталоге под своим
    именем по умолчанию — если он там есть, критичные находки называются.
    """
    path = "indexgap-check.json"
    if not urls or not os.path.isfile(path):
        return
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError, RecursionError):
        return
    if not isinstance(data, dict) or JSON_MARK not in data:
        return
    sending = {url_key(u) for u in urls}
    bad = [i for i in data.get("issues") or [] if isinstance(i, dict)
           and i.get("level") == "critical" and url_key(i.get("url") or "") in sending]
    if bad:
        print(tr("  ! в последнем отчёте check ({a0}) у отправляемых страниц {a1} "
                 "критичных находок — сначала почини и пересобери, потом отправляй",
                 a0=path, a1=len(bad)))


def cmd_notify(args):
    config_path = apply_project_defaults(args)
    pages = _load(args)
    key = publish.check_key(args.key)
    manifest_path = _manifest_path(args, config_path)
    first_run = not os.path.isfile(manifest_path)
    if first_run and args.send and not args.first:
        raise SourceError(tr(
            "Манифеста {a0} нет, поэтому новыми считаются все страницы, и --send "
            "отправил бы сайт целиком.\n    Если это и есть первая отправка — добавь "
            "--first. Если манифест потерялся (чистая сборка в CI) — верни его: "
            "повторно слать весь сайт при каждом деплое нельзя.", a0=manifest_path))
    if first_run:
        _first_run_note(manifest_path)
    manifest = load_manifest(manifest_path)
    if manifest.pop("_broken", False):
        print(tr("  ! манифест повреждён и прочитан как пустой — очередь считается с нуля."))
        print(tr("    С --send это отправит ВЕСЬ сайт. Если это не то, что нужно, восстанови .indexgap-manifest.json из истории."))
    diff = publish.diff_changed(pages, manifest)

    urls = diff["new"] + diff["changed"]
    print(tr("Новых: {a0}   Изменённых: {a1}   Без изменений: {a2}   Пропало: {a3}", a0=len(diff['new']), a1=len(diff['changed']), a2=len(diff['unchanged']), a3=len(diff['removed'])))
    _warn_open_criticals(urls)
    if not urls:
        print(tr("Отправлять нечего."))
        if args.send:
            # Записи пакета до 1.30 переходят на новый хэш здесь же: иначе
            # сайт без команды sitemap сверялся бы по старому правилу вечно.
            upgraded, count = publish.upgrade_hashes(manifest, pages)
            if count:
                save_manifest(manifest_path, upgraded)
        return 0

    # Пробный прогон в сеть не ходит: реестр участников нужен, только когда
    # действительно отправляем. В CI без сети пробный прогон падал.
    registry = engines.fetch_participants(offline=args.offline or not args.send)
    names = ", ".join(sorted(registry["participants"]))
    print(tr("Получат уведомление ({a0}): {a1}", a0=registry['source'], a1=names))
    for note in engines.describe_coverage(list(registry["participants"])):
        print(tr("  не получат → {a0}", a0=note))

    if args.write_key:
        target = args.key_dir or args.out_dir
        if not target:
            print(tr("  ! --write-key без --key-dir: файл ключа должен лежать в КОРНЕ САЙТА, а не рядом с исходниками."),
                  file=sys.stderr)
            print(tr("    Укажи каталог публикации: --key-dir ./public"), file=sys.stderr)
            return 1
        path = publish.write_key_file(target, key)
        print(tr("Файл ключа: {a0}", a0=path))
        print(tr("  он должен открываться как {a0}/{a1}.txt", a0=args.site.rstrip('/'), a1=key))

    outcome = publish.submit_indexnow(urls, args.site, key,
                                      key_location=args.key_location,
                                      dry_run=not args.send)
    for r in outcome["results"]:
        status = r.get("status")
        line = tr("  батч {a0}: {a1}", a0=r.get('batch'), a1=status)
        if r.get("error"):
            line += f" — {r['error']}"
        print(line)

    if not args.send:
        for url in urls[:20]:
            print(f"  {url}")
        if len(urls) > 20:
            print(tr("  … и ещё {a0}", a0=len(urls) - 20))
        print(tr("Это пробный прогон: {a0} URL готовы к отправке. Чтобы отправить — добавь --send.", a0=len(urls)))
        print(tr("  Порядок: сначала деплой — и проверь, что изменённая страница и файл "
                 "ключа уже открываются на сайте, — потом --send. Отправленное "
                 "отмечается, и после раннего --send поисковик обойдёт старую версию."))
        return 0

    accepted = outcome["accepted"]
    if accepted:
        save_manifest(manifest_path,
                      publish.mark_notified(manifest, pages, accepted))
    if len(accepted) == len(urls):
        print(tr("Принято, ключ ещё проверяется (202). Очередь очищена.")
              if outcome.get("pending") else tr("Отправлено, очередь очищена."))
        return 0
    print(tr("Принято {a0} из {a1}. Принятые отмечены и повторно не поедут; остальные останутся в очереди.", a0=len(accepted), a1=len(urls)))
    return 1


def cmd_doctor(args):
    _given_files_exist(args)
    _check_report_pair(args.out)
    # База читается до работы: тот же файл может быть и базой, и результатом.
    previous = doctor.load_run(args.baseline) if getattr(args, "baseline", "") else None
    history_dir = getattr(args, "history", "") or ""
    # Файл вместо папки истории раньше обнаруживался после записи отчёта:
    # код 2 при готовых файлах на диске.
    if history_dir and os.path.exists(history_dir) and not os.path.isdir(history_dir):
        raise SourceError(tr("--history {a0} — это файл, а нужна папка истории.",
                             a0=history_dir))
    if history_dir and history.foreign_trend(history_dir):
        raise SourceError(tr("{a0} уже существует и это не график пакета.\n    Перезаписывать "
                             "чужой файл я не буду — укажи другую папку --history.",
                             a0=history.foreign_trend(history_dir)))
    baseline_label = args.baseline if getattr(args, "baseline", "") else ""
    if previous is None and history_dir:
        previous = history.latest(history_dir)
        baseline_label = (previous or {}).get("_path", "")
    config_path = apply_project_defaults(args)
    pages = _load(args)
    _sitemap_hreflang(args, pages)
    project = settings.resolve(args.root, pages, explicit=args.config or config_path)
    stack = stacks.detect(args.root, pages, project.get("checks"))
    _print_stack(stack)
    # Та же достижимость, что у check: ссылки закрытых в robots.txt страниц
    # поисковик не читает.
    robots_path = getattr(args, "robots", None) or _guess_robots(args)
    blocked, robots = set(), None
    if robots_path and not (urlsplit(args.site or "").path.strip("/")
                            and not getattr(args, "robots", None)):
        robots = aeo.read_robots(robots_path)
        blocked = aeo.blocked_urls(pages, robots)
    analysis = checks.run_all(pages, home_url=_home_url(args, pages),
                              cfg=project.get("checks"),
                              language=project.get("language", ""), blocked=blocked)
    analysis["robots_blocked"] = sorted(blocked)
    notes = list(analysis.get("notes") or [])
    _note_stack_fix(stack, analysis["issues"], notes)

    sitemap_urls = None
    if args.sitemap:
        sm = _sitemaps(args)
        if not sm["urls"] and sm["errors"]:
            raise SourceError(
                tr("sitemap не прочитан: {a0}\n    Пока он не читается, сверять не с чем — «потеряно всё» в такой ситуации было бы враньём.", a0=sm['errors'][0]))
        notes += _sitemap_notes(args, sm)
        sitemap_urls = sm["urls"]
        _warn_undeclared(_guess_robots(args), args.sitemap, args.root, args.site)
        # Бывшая заметка «у всех адресов один lastmod» — теперь находка: в JSON
        # и HTML она идёт с остальными, а в консоли печатается, как печаталась.
        faked = doctor.fake_lastmod(sm)
        analysis["issues"] = checks.sort_issues(analysis["issues"] + faked)
    rejected = {}
    by_engine, by_source, cited, impressions = _collect_indexed(args, rejected)
    cited = dict(cited or {})
    for path in getattr(args, "cite", None) or ():
        measured = cite.read_result(path)
        for name, counts in measured["cited"].items():
            merged = cited.setdefault(name, {})
            for url, n in counts.items():
                merged[url] = merged.get(url, 0) + n
            print(tr("Цитирование — {a0}: {a1} страниц(ы), {a2} прогонов с цитатой",
                     a0=sources.title_of(name), a1=sum(1 for n in counts.values() if n > 0),
                     a2=sum(counts.values())))
    logs = crawlers.read_logs(getattr(args, "logs", None) or [], site=args.site or "")
    verdicts = None
    if logs and getattr(args, "verify_bots", False):
        verdicts = crawlers.verify(logs)
        logs = crawlers.without_spoofed(logs, verdicts.pop("_spoofed"))
    probe_bots = getattr(args, "probe_bots", False)
    if probe_bots and not urlsplit(args.site or "").netloc:
        raise SourceError(tr("--probe-bots открывает главную сайта — нужен --site с "
                             "полным адресом, например --site https://example.com"))
    if (sitemap_urls is None and not by_engine and not by_source and not cited
            and not logs and not rejected and not probe_bots):
        raise SourceError(
            tr("Нужен хотя бы --sitemap, --indexed, --logs или --probe-bots, иначе сверять не с чем.\n    --sitemap ./public/sitemap.xml\n    --indexed google=gsc.csv --indexed bing=bing.csv\n    --logs /var/log/nginx/access.log"))

    funnel_result = doctor.funnel(pages, sitemap_urls, None,
                                  by_engine=by_engine, by_source=by_source,
                                  cited=cited, impressions=impressions,
                                  robots_blocked=analysis.get("robots_blocked"),
                                  rejected=rejected)
    causes = doctor.explain(funnel_result, analysis)
    cross = doctor.cross_engine(funnel_result, pages)
    segments = doctor.segments(funnel_result, pages)
    crawl = crawlers.coverage(pages, logs, verified=verdicts, robots=robots) if logs else {}
    if crawl:
        funnel_result["steps"].append({
            "id": "ai-fetched", "name": tr("Открыто ИИ-поиском (по логам)"),
            "count": crawl["ai_fetched_count"],
            "lost": crawl["publishable"] - crawl["ai_fetched_count"],
            "why": tr("ни бот ИИ-поиска, ни визит по запросу человека страницу не открывали"),
            "base": "indexable"})
    ai_seg = doctor.ai_segments(pages, crawl) if crawl else None

    print()
    for step in funnel_result["steps"]:
        lost = tr("  (потеряно {a0}: {a1})", a0=step['lost'], a1=step['why']) if step.get("lost") else ""
        print(f"  {step['name']:<28} {step['count']:>6}{lost}")

    _print_sitemap_detail(funnel_result)
    _print_segments(segments)
    _print_crawlers(crawl, ai_seg)
    probe = crawlers.probe_bots(args.site) if probe_bots else None
    _print_probe(probe)

    if cross:
        print(tr("\nСравнение поисковиков:"))
        for c in cross:
            if c["count"]:
                print(f"  {c['count']:>5}  {c['kind']}")
                print(f"         {c['note']}")

    for note in funnel_result.get("foreign") or ():
        print(f"\n  ! {note}")

    _print_citations(funnel_result)
    foreign = doctor.foreign_urls(funnel_result, args.site)
    _print_foreign(foreign)
    live = None
    if foreign.get("other_hosts") or foreign.get("missing"):
        if getattr(args, "live", False):
            live = doctor.verify_live(foreign)
            _print_live(live)
        else:
            print(tr("         Выгрузка показывает прошлое. Что из этого уже исправлено, "
                     "покажет --live (проверит каждый адрес по сети)."))

    specs = list(getattr(args, "indexed", None) or [])
    if getattr(args, "gsc", None):
        specs.append(f"google={args.gsc}")
    near = doctor.near_page_one(specs, pages, args.site, notes=notes)
    if near:
        print(tr("\nУ первой страницы выдачи — {a0} страниц(ы): позиция 8–20 и показы есть. "
                 "Доработать их дешевле, чем писать новые:", a0=len(near)))
        for row in near[:10]:
            # Позиция у каждого поисковика своя: строка называет свой, а рядом —
            # где та же страница стоит у остальных.
            elsewhere = ", ".join(f"{n}: {p}" for n, p in (row.get("elsewhere") or {}).items())
            print(f"  {row['position']:>5}  {row['impressions']:>7}  {row['engine']:<8} {row['url']}"
                  + (f"  ({elsewhere})" if elsewhere else ""))

    if causes:
        print(tr("\nПочему у страниц нет показов:") if funnel_result.get("impressions_only")
              else tr("\nПочему страницы не в индексе:"))
        for c in causes:
            print(f"  {c['count']:>5}  {c['cause']}\n         → {c['fix']}")

    for note in notes:
        print(f"  ! {note}")
    for issue in analysis["issues"]:
        if issue[2] == "lastmod-fake":
            print(f"  ! {issue[3]}")

    run = {"site": args.site, "funnel": funnel_result, "segments": segments,
           "ai_crawlers": crawl or None, "ai_segments": ai_seg}
    # Сравнение считается до отчёта: HTML — то, чем делятся, и выпавшие
    # страницы должны быть в нём, а не только в консоли и JSON.
    try:
        trend = doctor.compare_runs(run, previous) if previous is not None else None
    except (TypeError, KeyError, AttributeError, ValueError):
        # Прогон, поправленный руками, ронял doctor трассировкой после всей работы.
        print(tr("  ! прошлый прогон {a0} повреждён — сравнение с ним пропущено",
                 a0=baseline_label))
        trend = None
    if trend is not None:
        _print_trend(trend, baseline_label)
    path = report.build(analysis, funnel_result, causes,
                        out_path=check_out_path(report_pair(args.out)[0]),
                        site=args.site, cross=cross, notes=notes,
                        title=tr("Разбор потерь"), segments=segments,
                        crawl=crawl, ai_segments=ai_seg,
                        trend=trend, baseline=baseline_label, probe=probe, stack=stack)
    json_path = report_pair(args.out)[1]
    _write_json(json_path, {"site": args.site, "funnel": funnel_result,
                            "stack": stack,
                            "causes": causes, "cross_engine": cross,
                            "segments": segments,
                            **({"baseline": dict(path=baseline_label, **trend)} if trend else {}),
                            "ai_crawlers": crawl or None, "ai_segments": ai_seg,
                            "foreign": foreign, "live": live, "near_page_one": near,
                            "bot_probe": probe,
                            "notes": notes,
                            # HTML отсылает «полный список — в JSON»: он здесь.
                            "issues": _serialize_issues(analysis.get("issues") or [])})
    print(tr("\nОтчёт: {a0}\nДанные: {a1}", a0=path, a1=json_path))
    if history_dir:
        saved = history.save(history_dir, run)
        print(tr("История: {a0} — график {a1}", a0=saved, a1=history.render(history_dir, args.site or "")))
    print(tr("Проверки текста здесь не запускались — это делает `indexgap check`."))
    return 0


def _print_stack(stack: dict) -> None:
    """
    Стек и — если часть текста рисует JavaScript — кто из ботов его увидит.
    Таблица нужна именно тогда: при готовом HTML все боты видят одно и то же.
    """
    line = stacks.describe(stack)
    if not line:
        return
    print(line)
    if not stacks.shows_bots(stack):
        return
    print(tr("Кто что увидит:"))
    for who, how, sees in stacks.bots_view(stack):
        print(f"  {who}")
        print(f"      {how} → {sees}")
    import textwrap
    for line in textwrap.wrap(stacks.bots_caveat(), width=74, break_on_hyphens=False):
        print(f"  {line}")


def _print_probe(probe) -> None:
    """Главная глазами браузера и ботов ИИ — с оговоркой, без которой её читать нельзя."""
    if not probe:
        return
    print(tr("\nГлавная по User-Agent ({a0}):", a0=probe["url"]))

    def status(row):
        if row.get("status") is None:
            return row.get("error") or "—"
        return f"{row['status']}" + (tr(" проверка браузера") if row.get("challenge") else "")

    print(f"  {tr('браузер'):<16} {status(probe['browser'])}")
    for row in probe["bots"]:
        mark = "!" if row["verdict"] in ("blocked", "differs") else " "
        print(f"{mark} {row['name']:<16} {status(row):<24} {tr(crawlers.PROBE_VERDICT[row['verdict']])}")
    print(f"  ! {probe['caveat']}")


def cmd_fetch(args):
    """Живой сайт → каталог для `check`, когда сборки нет."""
    def progress(done, total):
        print(tr("  скачано {a0} из {a1}…", a0=done, a1=total), flush=True)

    manifest = fetch.run(args.site, args.out_dir, sitemaps=args.sitemap, limit=args.limit,
                         all_pages=args.all, delay=args.delay, jobs=args.jobs,
                         progress=progress, follow=args.crawl, render_pages=args.render,
                         browser=args.browser, no_sandbox=args.browser_no_sandbox)
    return fetch.print_summary(args.out_dir, manifest)


def _print_segments(result: dict, limit: int = 8) -> None:
    """Где разрыв по разделам: подсвеченные — первыми и с пометкой."""
    rows = (result or {}).get("rows") or []
    highlighted = (result or {}).get("highlighted") or []
    if not rows or not any(r["lost"] for r in rows):
        return
    site = result["site"]
    print(tr("\nРазрывы по разделам (дошло до конца воронки по сайту: {a0:.0%}):",
             a0=site["coverage"]))
    marked = {h["segment"] for h in highlighted}
    shown = highlighted + [r for r in rows if r["segment"] not in marked]
    for row in shown[:limit]:
        flag = tr("  ← разрыв здесь") if row["segment"] in marked else ""
        if row.get("cited"):
            flag = tr("  процитировано {a0}", a0=row["cited"]) + flag
        print(tr("  {a3:<24} потеряно {a0:>4} из {a1:<5} дошло {a2:>4.0%}{a4}",
                 a0=row["lost"], a1=row["pages"], a2=row["coverage"],
                 a3=row["segment"], a4=flag))
    if len(shown) > limit:
        print(tr("  … ещё разделов: {a0} — все в JSON", a0=len(shown) - limit))
    if highlighted:
        print(tr("         Подсвеченный раздел теряет заметно больше остального сайта: "
                 "причина обычно общая для раздела — шаблон, перелинковка или "
                 "sitemap этого раздела, а не каждая страница по отдельности."))


def _print_trend(trend: dict, path: str, limit: int = 8) -> None:
    """С прошлого прогона: сначала то, что ухудшилось, — это и есть новые разрывы."""
    print(tr("\nС прошлого прогона ({a0}):", a0=path))
    if trend.get("site_changed"):
        print(tr("  ! прогоны для разных сайтов — сравнение почти ничего не значит"))
    quiet = True
    names = {"index": tr("индекс"), "sitemap": "sitemap",
             "logs": tr("Открыто ИИ-поиском (по логам)")}
    for step in trend.get("not_compared") or ():
        quiet = False
        print(tr("  ! данные для шага «{a0}» есть только в одном из прогонов — "
                 "этот шаг и разделы не сравниваются", a0=names.get(step, step)))
    swapped = trend.get("index_sources")
    changed = trend.get("sources_changed") or {}
    if swapped:
        quiet = False
        print(tr("  ! индекс в прогонах взят из разных источников ({a0} → {a1}) — шаг "
                 "индекса и разделы не сравниваются",
                 a0=", ".join(swapped["before"]), a1=", ".join(swapped["after"])))
    elif changed:
        quiet = False
        print(tr("  ! источники индекса другие (добавлены: {a0}; убраны: {a1}) — "
                 "шаг индекса и разделы не сравниваются",
                 a0=", ".join(changed.get("added") or ()) or "—",
                 a1=", ".join(changed.get("removed") or ()) or "—"))
    for step in trend["steps"]:
        quiet = False
        print(tr("  {a0:<30} {a1:>6} → {a2:<6} ({a3:+d})",
                 a0=step["name"].strip(), a1=step["before"], a2=step["after"], a3=step["delta"]))
    for key, title in (("segments", tr("Новые разрывы по разделам: {a0}")),
                       ("ai_segments", tr("Новые разрывы ИИ-поиска по разделам: {a0}"))):
        part = trend.get(key) or {}
        if part.get("new_gaps"):
            quiet = False
            print("  ! " + title.format(a0=", ".join(part["new_gaps"])))
        for row in (part.get("rows") or [])[:limit]:
            if row["delta"] > 0:
                quiet = False
                print(tr("  {a0:<24} потеряно было {a1}, стало {a2} ({a3:+d})",
                         a0=row["segment"], a1=row["before"], a2=row["after"], a3=row["delta"]))
        if part.get("closed_gaps"):
            quiet = False
            if key == "ai_segments":
                print(tr("  ✓ разрыв ИИ-поиска закрыт: {a0}", a0=", ".join(part["closed_gaps"])))
            else:
                print(tr("  ✓ разрыв закрыт: {a0}", a0=", ".join(part["closed_gaps"])))
    for field, title in (("newly_not_indexed", tr("Выпали из индекса ({a0}):")),
                         ("newly_off_sitemap", tr("Выпали из sitemap ({a0}):"))):
        urls = trend.get(field) or []
        if urls:
            quiet = False
            print("  " + title.format(a0=len(urls)))
            for url in urls[:limit]:
                print(f"         {url}")
            if len(urls) > limit:
                print(tr("         … и ещё {a0}", a0=len(urls) - limit))
    back = len(trend.get("recovered") or ()) + len(trend.get("back_in_sitemap") or ())
    if back:
        quiet = False
        print(tr("  ✓ вернулись в индекс: {a0}, в sitemap: {a1}",
                 a0=len(trend.get("recovered") or ()), a1=len(trend.get("back_in_sitemap") or ())))
    bots = trend.get("bots") or {}
    if bots.get("gone"):
        quiet = False
        print(tr("  ! боты пропали из логов: {a0} — проверь robots.txt и защиту CDN",
                 a0=", ".join(bots["gone"])))
    if bots.get("appeared"):
        quiet = False
        print(tr("  боты появились в логах: {a0}", a0=", ".join(bots["appeared"])))
    if quiet:
        print(tr("  ничего не изменилось"))


def _print_crawlers(crawl: dict, ai_seg: dict = None, limit: int = 12) -> None:
    """Кто из ботов приходил, сколько страниц сайта открыл и где получил ошибку."""
    if not crawl:
        return
    print(tr("\nБоты по логам ({a0} строк):", a0=crawl["lines"]))
    for row in crawl["bots"][:limit]:
        print(tr("  {a0:<20} {a1:<24} запросов {a2:>6}  страниц {a3:>5} из {a4}{a5}",
                 a0=row["name"], a1=tr(crawlers.PURPOSE_TITLE[row["purpose"]]),
                 a2=row["hits"], a3=row["pages"], a4=row["of"],
                 a5=tr("  ошибок на {a0} стр.", a0=row["errors"]) if row["errors"] else ""))
    errors = crawl.get("errors") or []
    ai_errors = [e for e in errors if e["purpose"] in crawlers.AI_PURPOSES]
    if ai_errors:
        print(tr("\nБоты ИИ-поиска получили ошибку на страницах, которые есть в сборке ({a0}):",
                 a0=len(ai_errors)))
        # Одна причина на много страниц — одна строка: 403 на всех двадцати
        # не нужно перечислять двадцать раз.
        grouped = {}
        for e in ai_errors:
            for status in e["statuses"]:
                grouped.setdefault((e["bot"], status), []).append(e["url"])
        for (bot, status), urls in sorted(grouped.items(), key=lambda kv: -len(kv[1])):
            print(tr("  {a0:<18} {a1}  на {a2} стр., например {a3}",
                     a0=bot, a1=status, a2=len(urls), a3=urls[0]))
    missing = crawl.get("ai_not_fetched") or []
    if missing:
        print(tr("\nИИ-поиск не открывал {a0} из {a1} страниц, пригодных к индексации.",
                 a0=len(missing), a1=crawl["publishable"]))
    if ai_seg and ai_seg.get("rows") and any(r["lost"] for r in ai_seg["rows"]):
        marked = {h["segment"] for h in ai_seg.get("highlighted") or []}
        shown = list(ai_seg.get("highlighted") or []) + [
            r for r in ai_seg["rows"] if r["segment"] not in marked]
        print(tr("  По разделам (открыто ИИ-поиском по сайту: {a0:.0%}):",
                 a0=ai_seg["site"]["coverage"]))
        for row in shown[:8]:
            flag = tr("  ← разрыв здесь") if row["segment"] in marked else ""
            print(tr("  {a3:<24} не открыто {a0:>4} из {a1:<5} открыто {a2:>4.0%}{a4}",
                     a0=row["lost"], a1=row["pages"], a2=row["coverage"],
                     a3=row["segment"], a4=flag))
    for note in crawl.get("notes") or ():
        print(f"  ! {note}")
    for name, row in sorted((crawl.get("verified") or {}).items()):
        if row["spoofed"]:
            print(tr("  ! {a0}: {a1} адрес(ов) не принадлежат оператору — {a2} запрос(ов) "
                     "исключены как подделка", a0=name, a1=row["spoofed"], a2=row["spoofed_hits"]))
        elif row["genuine"] and not row["unknown"]:
            print(tr("  ✓ {a0}: все {a1} адрес(ов) подтверждены", a0=name, a1=row["genuine"]))
        elif row["unknown"]:
            print(tr("  {a0}: не проверено {a1} адрес(ов) — оператор не публикует диапазоны",
                     a0=name, a1=row["unknown"]))


def _print_sitemap_detail(funnel_result: dict, limit: int = 10) -> None:
    """
    Какие именно страницы расходятся с sitemap.

    «Потеряно 1» без адреса — не задание. Эти списки считались всегда, но
    жили только в JSON: в консоли стояло число, и искать страницу приходилось
    самому.
    """
    groups = (
        (funnel_result.get("missing_from_sitemap"),
         "missing"),
        (funnel_result.get("closed_in_sitemap"),
         "closed"),
        (funnel_result.get("stale_in_sitemap_urls")
         or ["https:" + k if k.startswith("//") else k
             for k in funnel_result.get("stale_in_sitemap") or ()],
         "stale"),
    )
    for urls, kind in groups:
        if not urls:
            continue
        if kind == "missing":
            title = tr("Открыты для индексации, а в sitemap их нет ({a0}):", a0=len(urls))
        elif kind == "closed":
            title = tr("Закрыты от индексации, а в sitemap стоят ({a0}) — sitemap просит "
                       "обойти то, что запрещено индексировать:", a0=len(urls))
        else:
            title = tr("В sitemap есть, а среди страниц сайта нет ({a0}):", a0=len(urls))
        print("\n" + title)
        for url in urls[:limit]:
            print(f"         {url}")
        if len(urls) > limit:
            print(tr("         … и ещё {a0}", a0=len(urls) - limit))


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
        print(tr("  ! robots.txt указывает на sitemap, которого нет в сборке: {a0} — "
                 "на живом сайте это скорее всего 404. Исправь строку Sitemap: или "
                 "собери этот файл", a0=url))
    if not missing:
        return
    print(tr("  ! robots.txt объявляет ещё {a0} sitemap-файл(а), которых нет в "
             "сверке, — шаг «в sitemap» будет занижен. Добавь:", a0=len(missing)))
    for url in missing:
        print(f"      --sitemap {url}")


def _print_foreign(foreign: dict, limit: int = 10) -> None:
    """Что поисковик знает, а среди страниц сайта нет — по смыслу, а не списком."""
    other, missing, files = (foreign.get("other_hosts") or [],
                             foreign.get("missing") or [], foreign.get("files") or [])
    if other:
        # Самое важное: чужой хост в индексе — это чаще всего стенд, админка
        # или служебный сервис, которые не должны попадать в поиск вовсе.
        print(tr("\nПоисковик знает адреса на других хостах ({a0}):", a0=len(other)))
        for host, n in foreign.get("by_host", {}).items():
            print(f"  {n:>5}  {host}")
        print(tr("         → стенды, админки и служебные сервисы в поиске не нужны: "
                 "отдай на этих хостах X-Robots-Tag: noindex или закрой их входом. "
                 "Проверь каждый — выгрузка показывает прошлое, не текущее."))
    if missing:
        print(tr("\nПоисковик знает страницы, которых нет среди файлов сайта ({a0}):",
                 a0=len(missing)))
        for url in missing[:limit]:
            print(f"         {url}")
        print(tr("         → удалены или переименованы. Если у страницы был трафик — "
                 "перенаправь её 301 на ближайшую живую; если нет — 410 достаточно."))
    if files:
        print(tr("\nВ веб-выдаче есть файлы, а не страницы ({a0}) — обычно это "
                 "не беда, но стоит знать.", a0=len(files)))


def _print_live(live: dict) -> None:
    """Живой ответ: что уже в порядке, а что ещё ждёт руки."""
    done, todo, unknown = live["done"], live["todo"], live["unknown"]
    print(tr("\nПроверено вживую: {a0} из {a1} уже в порядке — перенаправлены, "
             "удалены или закрыты от индекса.", a0=len(done), a1=live["checked"]))
    if todo:
        print(tr("Требует действий:"))
        for item in todo:
            if item["kind"] == "host":
                why = tr("открыт для индексации: отвечает 200 без noindex. Страница входа тоже страница — закрой хост заголовком X-Robots-Tag: noindex")
            else:
                why = tr("отвечает {a0}, а среди файлов сайта её нет — локальная "
                         "сборка устарела или страница собирается не отсюда",
                         a0=item["status"])
            print(f"  {item['status']:>5}  {item.get('url') or item['key']}")
            print(f"         → {why}")
    if unknown:
        print(tr("Не удалось проверить ({a0}): нет ответа, сервер занят (429, 5xx) или редиректы не закончились.",
                 a0=len(unknown)))
    if live["total"] > live["checked"]:
        print(tr("Проверены первые {a0} из {a1}.", a0=live["checked"], a1=live["total"]))


def _print_citations(funnel_result: dict, limit: int = 10) -> None:
    """Что ИИ-ассистент берёт в ответы — и что берёт, хотя не должен бы."""
    top = funnel_result.get("cited_top") or []
    if not top:
        return
    counts = dict(top)
    closed = funnel_result.get("cited_closed") or []
    unknown = funnel_result.get("cited_unknown") or []
    if closed:
        # Важнее всего остального: страница закрыта от индекса, а ИИ продолжает
        # отдавать её как источник. Если закрыто по политике — это не про трафик.
        print(tr("\nЦитируется в ИИ-ответах, хотя закрыто от индекса ({a0}):",
                 a0=len(closed)))
        for url in sorted(closed, key=lambda u: -counts.get(u, 0))[:limit]:
            print(f"  {counts.get(url, 0):>6}  {url}")
        print(tr("         → страница убрана из поиска, но продолжает быть "
                 "источником ответов. Если закрыта сознательно — проверь, "
                 "устраивает ли это тебя; ассистент обновит выборку не сразу."))
    if unknown:
        print(tr("\nЦитируется, но такой страницы среди файлов сайта нет ({a0}):",
                 a0=len(unknown)))
        for key in unknown[:limit]:
            print(f"         {key}")
        print(tr("         → удалена, переименована или не попала в сборку. "
                 "Ответы ИИ ведут людей на неё до сих пор."))
    other = funnel_result.get("cited_other_hosts") or []
    if other:
        print(tr("\nЦитируется страница другого хоста ({a0}) — к этой сборке она не "
                 "относится:", a0=len(other)))
        for url in sorted(other, key=lambda u: -counts.get(u, 0))[:limit]:
            print(f"  {counts.get(url, 0):>6}  {url}")
    off_map = funnel_result.get("cited_not_in_sitemap") or []
    if off_map:
        print(tr("\nЦитируется, но в sitemap нет ({a0}):", a0=len(off_map)))
        for url in sorted(off_map, key=lambda u: -counts.get(u, 0))[:limit]:
            print(f"  {counts.get(url, 0):>6}  {url}")
        print(tr("         → ИИ нашёл и использует страницу, которую ты в sitemap "
                 "не отдаёшь. Если убрал сознательно — ничего делать не нужно."))
    print(tr("\nЧаще всего цитируется:"))
    for url, n in top[:limit]:
        print(f"  {n:>6}  {url}")


def cmd_plan(args):
    # Доля — от 0 до 1: `--min-filled 5` молча отбраковывал все строки,
    # даже заполненные целиком.
    if not 0 <= args.min_filled <= 1:
        raise SourceError(tr("--min-filled — доля заполненных колонок, от 0 до 1 "
                             "(например 0.5), а не {a0}", a0=args.min_filled))
    if args.min_words < 0:
        raise SourceError(tr("--min-words не может быть отрицательным"))
    data = generate.read_dataset(args.dataset)
    rows, fields = data["rows"], data["fields"]
    for problem in data["problems"]:
        print(f"  ! {problem}")
    if data["encoding"] not in ("utf-8", "utf-8-sig"):
        print(tr("  ! файл прочитан как {a0}; для надёжности пересохрани его в UTF-8", a0=data['encoding']))
    if not rows:
        raise SourceError(tr("{a0}: ни одной строки с данными.", a0=args.dataset))
    resolve_keyword_field(args, fields, args.dataset)

    generate.check_pattern(args.pattern, fields)

    cfg = {"min_fields_filled": args.min_filled} if args.min_filled else {}
    # Собственный slug — адрес целиком, только если шаблон пути не берёт
    # других колонок: `{city}/{slug}` разводит одинаковые slug по каталогам.
    names = {name.split(".")[0].split("[")[0] for _l, name, _s, _c
             in __import__("string").Formatter().parse(args.pattern) if name}
    cfg["own_slug_is_path"] = names <= {"slug"}
    lines = data.get("lines")
    audit = generate.audit_dataset(rows, fields, args.keyword, cfg, lines=lines)
    print(tr("Строк в датасете: {a0}", a0=audit['total']))
    print(tr("К генерации:      {a0}", a0=len(audit['keep'])))
    print(tr("Отбраковано:      {a0}", a0=len(audit['rejected'])))
    reasons = {}
    for r in audit["rejected"]:
        reasons[r["reason"]] = reasons.get(r["reason"], 0) + 1
    for reason, n in sorted(reasons.items(), key=lambda kv: -kv[1]):
        print(f"    {n:>5}  {reason}")
    for warning in audit["warnings"]:
        print(f"  ! {warning}")
    intents = Counter(generate.query_intent(k) for _i, k, _s, _r in audit["keep"])
    if audit["keep"]:
        # Подсказка, с чего начинать: страницы под покупку приводят клиентов.
        print(tr("Намерение запросов: покупка {a0}, выбор {a1}, информация {a2}, неясно {a3}",
                 a0=intents["transactional"], a1=intents["commercial"],
                 a2=intents["informational"], a3=intents[""]))
    if audit["near_synonyms"]:
        print(tr("\nОдин интент, разные формулировки (показаны первые 10 из {a0}):", a0=len(audit['near_synonyms'])))
        for a, b, _ in audit["near_synonyms"][:10]:
            print(f"    «{a}»  ↔  «{b}»")
        print(tr("    Оставлена первая. Если это разные страницы — поправь ключи."))

    if args.json:
        _write_json(args.json, {
            "total": audit["total"],
            "keep": [{"row": lines[i] if lines else i + 2, "keyword": k, "slug": s, "intent": generate.query_intent(k)}
                     for i, k, s, _ in audit["keep"]],
            "rejected": audit["rejected"],
            "near_synonyms": [{"kept": a, "dropped": b} for a, b, _ in audit["near_synonyms"]],
            "warnings": audit["warnings"],
        })
        print(tr("Разбор целиком: {a0}", a0=args.json))

    if args.write:
        brief = tr(generate.DEFAULT_BRIEF)
        if args.brief:
            from .core import read_text
            brief, _ = read_text(args.brief)
        result = generate.write_tasks(audit, args.out_dir, args.keyword,
                                      path_pattern=args.pattern,
                                      brief=brief,
                                      min_words=args.min_words)
        print(tr("\nСоздано заготовок: {a0} в {a1}", a0=len(result['written']), a1=args.out_dir))
        if result["skipped"]:
            print(tr("Пропущено (файл уже есть): {a0}", a0=len(result['skipped'])))
        for failure in result["failed"][:10]:
            print(f"  ! «{failure['keyword']}»: {failure['reason']}")
        if result["failed"]:
            print(tr("  Не записано строк: {a0}", a0=len(result['failed'])))
        if result["written"]:
            print(tr("Дальше: попроси агента заполнить их по брифу внутри каждого файла."))
        # Незаписанная строка — не успех: CI и агент читают код возврата.
        return 1 if result["failed"] else 0
    else:
        print(tr("\nЭто разбор без записи. Чтобы создать заготовки — добавь --write."))
    return 0


def _posix(path: str) -> str:
    """Путь для печатной команды: с `/` вместо `\\` в Windows."""
    return path.replace(os.sep, "/") if os.sep != "/" else path


def cmd_init(args):
    """Установка в проект: скиллы для агента и конфиг с тем, что отличает проект."""
    result = install.run(args.dir, site=args.site, content=args.content,
                         profile=args.profile, dataset=args.dataset,
                         force=args.force, agents=args.agents)
    d = result["detected"]

    print(tr("Проект: {a0}\n", a0=result['root']))
    print(tr("Что понято про проект:"))
    print(tr("  страницы   {a0}", a0=d['content'] or tr('НЕ НАЙДЕНЫ'))
          + (tr("   (угадано — проверь)") if d["content"] and d["content_guessed"] else ""))
    print(tr("  сайт       {a0}", a0=d['site'] or tr('НЕ НАЙДЕН — впиши в indexgap.json'))
          + (tr("   (угадано — проверь)") if d["site"] and d["site_guessed"] else ""))
    print(tr("  тип        {a0}   ({a1})", a0=d['profile'], a1=d['profile_why']))
    if d["dataset"]:
        print(tr("  датасет    {a0}", a0=d['dataset']))
    else:
        print(tr("  датасет    не найден — сверка фактов работать не будет"))

    print(tr("\nЧто установлено:"))
    for path in result["skills"]:
        print(f"  {path}")
    written = result["config_written"]
    print(f"  {os.path.basename(result['config'])}"
          + (tr("   (уже был, вписано из флагов: {a0})", a0=", ".join(written))
             if isinstance(written, list) else "" if written else tr("   (уже был, не тронут)")))
    if result["gitignore"]:
        print(tr("  .gitignore — дописаны служебные файлы"))
    if result["agents"]:
        print(tr("  {a0} — блок для Codex", a0=os.path.basename(result['agents'])))

    print(tr("\nСкиллы подхватит агент в этом проекте: Claude Code читает .claude/skills сам."))
    if not result["agents"]:
        print(tr("Если работаешь в Codex — добавь блок в AGENTS.md: `indexgap init --agents`"))

    if not d["site"] or not d["content"]:
        # Тупик закрывается готовой командой, а не советом «впиши куда-нибудь».
        if not d["content"]:
            print(tr("\n! Каталог со страницами найти не удалось."))
        if not d["site"]:
            print(tr("\n! Адрес сайта определить не удалось."))
        print(tr("  Назови их сам:"))
        print("  indexgap init --site " + (shlex.quote(d["site"].rstrip("/")) or "https://example.com")
              + " --content " + (shlex.quote(d["content"]) if d["content"]
                                 else tr("<каталог со страницами>")) + " --force")
        return 1

    print(tr("\nСледующая команда:"))
    # Каталог с пробелом (`./my pages`) без кавычек давал «unrecognized arguments».
    # Путь в команде — с прямыми слэшами: так его понимают и POSIX-оболочки,
    # и PowerShell, а `.\\my pages` в одинарных кавычках — только Windows.
    dataset = f" --dataset {shlex.quote(_posix(d['dataset']))}" if d["dataset"] else ""
    print(f"  indexgap check {shlex.quote(_posix(d['content']))} --site {shlex.quote(d['site'].rstrip('/'))}{dataset}")
    if args.key:
        key = install.new_indexnow_key()
        print(tr("\nНовый ключ IndexNow для ЭТОГО проекта: {a0}", a0=key))
        print(tr("  Он привязан к домену файлом в корне сайта. Ключ от другого проекта здесь не сработает — протокол ответит 403."))
        print(tr("  indexgap notify {a0} --site {a1} --key {a2} --write-key --key-dir <каталог публикации>", a0=shlex.quote(_posix(d['content'])), a1=shlex.quote(d['site'].rstrip('/')), a2=key))
    return 0


def cmd_portfolio(args):
    _check_report_pair(args.out)
    specs = portfolio.read_portfolio(args.portfolio)
    print(tr("Проектов в портфеле: {a0}", a0=len(specs)))
    results = []
    # Файлы отчётов проектов проверяются до работы, как --out у `check`: путь
    # из JSON портфеля затирал чужой файл, а «beta/x» и «beta x» давали одно
    # имя в --reports, и второй отчёт молча заменял первый.
    taken = {}
    key_of = lambda out: os.path.normcase(os.path.abspath(report_pair(out)[0]))
    for spec in specs:
        if not spec.get("out") and args.reports:
            stem, n = portfolio.report_name(spec["name"]), 1
            path = os.path.join(args.reports, stem + ".html")
            while key_of(path).lower() in {k.lower() for k in taken}:
                n += 1
                path = os.path.join(args.reports, f"{stem}-{n}.html")
            spec["out"] = path
        if spec.get("out"):
            key = key_of(spec["out"])
            if key in taken:
                raise SourceError(tr("{a0}: один файл отчёта у двух проектов — «{a1}» и «{a2}»",
                                     a0=spec["out"], a1=taken[key], a2=spec["name"]))
            taken[key] = spec["name"]
            _check_report_pair(spec["out"])
    for spec in specs:
        result = portfolio.run_one(spec)
        results.append(result)
        if result["error"]:
            print(f"  ✗ {spec['name']}: {result['error'].splitlines()[0]}")
            continue
        counts = result["counts"]
        print(tr("  · {a0:<20} {a1:>6} стр.  критично {a2:>4}  внимание {a3:>4}  [{a4}]", a0=spec['name'], a1=result['pages'], a2=counts.get('critical', 0), a3=counts.get('warning', 0), a4=result['profile']))

    patterns = portfolio.common_patterns(results)
    uniques = portfolio.unique_findings(results)

    page_patterns = [p for p in patterns if p.get("scope", "page") == "page"]
    site_patterns = [p for p in patterns if p.get("scope") == "site"]
    if page_patterns:
        print(tr("\nОбщие грабли на страницах (доля страниц проекта):"))
        # Критичное — в первую очередь: десяток сведений не должен вытеснять его.
        shown = sorted(page_patterns, key=lambda p: p["level"] != "critical")[:10]
        for p in shown:
            shares = ", ".join(f"{n} {p['detail'][n]['share']:.0%}" for n in p["projects"])
            mark = tr("  ← похоже на непонастроенный порог") if p.get("threshold_suspect") else ""
            print(tr("  {a0:<24} {a1} проекта: {a2}{a3}", a0=p['code'], a1=p['project_count'], a2=shares, a3=mark))
        if len(page_patterns) > len(shown):
            print(tr("         … и ещё {a0}", a0=len(page_patterns) - len(shown)))
        if any(p.get("threshold_suspect") for p in page_patterns):
            print(tr("    Порог, срабатывающий почти на всех страницах всех проектов, —\n    это вопрос к порогу, а не к страницам. Правится в indexgap.json\n    или профилем: `indexgap profiles`."))
    else:
        print(tr("\nНи одна страничная находка не повторилась в двух проектах."))
    if site_patterns:
        print(tr("\nОбщее в настройке сайтов:"))
        for p in site_patterns[:6]:
            print(f"  {p['code']:<24} {', '.join(p['projects'])}")

    path = report.build_portfolio(results, patterns, uniques,
                                  out_path=report_pair(args.out)[0])
    json_path = report_pair(args.out)[1]
    _write_json(json_path, {
        # Название профиля хранится русским ключом словаря, как и в HTML.
        "projects": [{k: (tr(v) if k == "profile_title" and v else v)
                      for k, v in r.items() if k != "issues"} for r in results],
        "patterns": patterns,
        "unique": uniques,
    })
    print(tr("\nСводный отчёт: {a0}\nДанные: {a1}", a0=path, a1=json_path))
    failed = [r for r in results if r["error"]]
    if failed:
        print(tr("Не проверено проектов: {a0}", a0=len(failed)))
    total_critical = sum((r.get("counts") or {}).get("critical", 0) for r in results)
    # Ни один проект не проверен — это ошибка, а не «всё хорошо», и без --strict.
    if results and len(failed) == len(results):
        return 2
    return 1 if (args.strict and (failed or total_critical)) else 0


def cmd_cite(args):
    """
    Замер цитируемости в ИИ-поиске.

    Единственная команда пакета, которой нужны ключи и деньги. Поэтому она
    по умолчанию ничего не отправляет: сначала показывает, кого и о чём
    спросит и сколько это будет стоить вызовов.
    """
    # Прогонов меньше одного не бывает: раньше `--runs -3` печаталось и
    # сохранялось как есть, хотя спрашивали по разу, а `--limit 0` всё равно
    # брал один вопрос.
    if args.runs < 1:
        raise SourceError(tr("--runs — число прогонов на вопрос, не меньше 1"))
    if args.limit < 1:
        raise SourceError(tr("--limit — сколько вопросов взять из семантики, не меньше 1"))
    project = apply_project_defaults(args)
    if getattr(args, "import_", None):
        return _cite_import(args)
    if getattr(args, "against", "") and getattr(args, "baseline", "") and \
            _scored(args.against) + _scored(args.baseline):
        return _cite_against(args)
    if getattr(args, "facts", False) or getattr(args, "targets", ""):
        raise SourceError(tr("--facts и --targets работают с ответами: добавь --import answers/ "
                             "(или --import cite.json)"))
    baseline = cite.load_result(args.baseline) if getattr(args, "baseline", "") else None
    if getattr(args, "against", ""):
        if baseline is None:
            raise SourceError(tr("--against сравнивает с прошлым замером: добавь --baseline old.json"))
        _print_cite_compare(cite.compare(cite.load_result(args.against), baseline))
        return 0
    domain = args.domain or ""
    if not domain and getattr(args, "site", ""):
        domain = re.sub(r"^https?://", "", args.site).split("/")[0]
    if not domain:
        raise SourceError(
            tr("Не указан домен, по которому считать цитируемость.\n"
               "    --domain example.com, либо `site` в indexgap.json."))

    if args.prompts:
        prompts = cite.read_prompts(args.prompts)
    elif args.prompt:
        prompts = list(args.prompt)
    elif getattr(args, "dataset", ""):
        rows = _read_rows(args)
        prompts = cite.prompts_from_keywords(rows, args.keyword, args.limit)
        if prompts:
            print(tr("Вопросы взяты из семантики: {a0} шт.", a0=len(prompts)))
    else:
        prompts = []
    if not prompts:
        raise SourceError(
            tr("Не заданы вопросы. Цитируют в ответе на вопрос пользователя, "
               "а не на запрос о компании, поэтому вопросы нужны настоящие.\n"
               "    --prompts questions.txt, или --prompt \"…\" несколько раз,\n"
               "    или --dataset keywords.csv, чтобы взять их из семантики."))

    chosen = args.provider or cite.available()
    unknown = [p for p in chosen if p not in cite.PROVIDERS]
    if unknown:
        raise SourceError(tr("Неизвестный провайдер: {a0}. Доступны: {a1}",
                             a0=", ".join(unknown),
                             a1=", ".join(sorted(cite.PROVIDERS))))
    ready = [p for p in chosen if p in cite.available()]
    if not ready:
        print(tr("Ни одного ключа не найдено. Нужен хотя бы один:"), file=sys.stderr)
        for line in cite.missing_keys(chosen):
            print(f"  {line}", file=sys.stderr)
        print(tr("\n  Это единственная часть пакета, которой нужны ключи "
                 "и деньги. Всё остальное работает без них."), file=sys.stderr)
        return 2

    calls = len(prompts) * len(ready) * max(1, args.runs)
    print(tr("Домен: {a0}", a0=domain))
    print(tr("Спросим: {a0}", a0=", ".join(cite.PROVIDERS[p]["title"] for p in ready)))
    print(tr("Вопросов: {a0}   Прогонов на вопрос: {a1}   Всего вызовов: {a2}",
             a0=len(prompts), a1=args.runs, a2=calls))
    for note in cite.notes_for(ready):
        print(f"  ! {note}")

    # Путь проверяется до платных вызовов: раньше деньги тратились, а потом
    # результат выбрасывался, потому что файл «уже существует».
    if args.send:
        check_json_path(os.path.splitext(args.out)[0] + ".json")
    if not args.send:
        print(tr("\nЭто пробный прогон: ничего не отправлено. Чтобы спросить "
                 "по-настоящему — добавь --send. Вызовы платные, счёт придёт "
                 "на твои ключи."))
        for prompt in prompts[:10]:
            print(f"  · {prompt}")
        if len(prompts) > 10:
            print(tr("  … и ещё {a0}", a0=len(prompts) - 10))
        return 0

    done = {"n": 0}

    def step(prompt, provider):
        done["n"] += 1
        print(f"  {done['n']}/{calls}  {provider}", end="\r", flush=True)

    result = cite.measure(prompts, domain, args.brand, ready, args.runs,
                          cfg=(_project_config(project) or {}).get("cite"),
                          on_step=step)
    print(" " * 40, end="\r")

    by_provider = {}
    for row in result["results"]:
        bucket = by_provider.setdefault(row["provider"], [0, 0])
        bucket[0] += row["cited"]
        bucket[1] += row["runs"]
    print(tr("\nДоля прогонов, где домен попал в источники:"))
    for name in sorted(by_provider):
        hit, total = by_provider[name]
        share = hit / total if total else 0
        print(f"  {cite.PROVIDERS[name]['title']:<18} {hit}/{total}  ({share:.0%})")

    weak = [r for r in result["results"] if r["cited"] == 0]
    if weak:
        print(tr("\nВопросы, где не процитировали ни разу: {a0} из {a1}",
                 a0=len(weak), a1=len(result["results"])))
        for row in weak[:8]:
            rivals = ", ".join(h for h, _ in row["top_competitors"][:3])
            print(f"  · [{row['provider']}] {row['prompt'][:60]}")
            if rivals:
                print(tr("      вместо вас: {a0}", a0=rivals))
    for line in result["errors"][:5]:
        print(f"  ! {line}")

    if args.prompts and args.prompts.lower().endswith(".csv"):
        result["prompts_sha256"] = prompts_mod.read_prompts(args.prompts)["sha256"]
    if baseline is not None:
        before = baseline.get("prompts_sha256")
        if before and result.get("prompts_sha256") and before != result["prompts_sha256"]:
            path = os.path.splitext(args.out)[0] + ".json"
            _write_json(path, result)
            raise SourceError(tr("Замеры не сравнимы: набор вопросов разный (хеш prompts.csv "
                                 "{a0} → {a1}). Данные записаны в {a2}, сравнения нет.",
                                 a0=before[:12], a1=result["prompts_sha256"][:12], a2=path))
        result["baseline"] = dict(path=args.baseline, **cite.compare(result, baseline))
        _print_cite_compare(result["baseline"])
    path = os.path.splitext(args.out)[0] + ".json"
    _write_json(path, result)
    print(tr("\nДанные: {a0}", a0=path))
    return 0


def _scored(path: str) -> int:
    """1, если это разбор `cite --import`, а не замер через API."""
    from .aeo_score import SCHEMA
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return 0
    return int(isinstance(data, dict) and data.get("schema") == SCHEMA)


def _load_scored(path: str) -> dict:
    if not _scored(path):
        raise SourceError(tr("{a0}: это не разбор `indexgap cite --import`. Разбор ответов "
                             "сравнивается только с разбором, а замер через API — с замером.",
                             a0=path))
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _cite_against(args) -> int:
    from . import aeo_score
    diff = aeo_score.compare(_load_scored(args.against), _load_scored(args.baseline))
    _print_scored_compare(diff)
    return 0


def _print_scored_compare(diff: dict) -> None:
    names = {"recommended": tr("рекомендуют"), "mention": tr("называют"),
             "own_citation": tr("цитируют ваш сайт")}
    print(tr("\nС прошлого разбора (тот же prompts.csv, тот же способ сбора):"))
    if not diff["rows"]:
        print(tr("  сравнивать нечего: в одном из разборов нет заполненных цифр"))
    for row in diff["rows"]:
        (a, n1), (b, n2) = row["before"], row["after"]
        mark = (tr("заметно (p={a0:.2f})", a0=row["p"]) if row["notable"]
                else tr("в пределах шума"))
        print(tr("  [{a0}] {a1:<20} {a2}/{a3} → {a4}/{a5}  ({a6:+.0%})  {a7}",
                 a0=row["collected_via"], a1=names.get(row["metric"], row["metric"]),
                 a2=a, a3=n1, a4=b, a5=n2, a6=row["delta"], a7=mark))


def _cite_import(args) -> int:
    """
    Разбор готовых ответов: ничего не отправляется, ключи не нужны.

    Сеть трогается только с --fetch: для --targets, --facts на живом сайте
    и для проверки первого предложения своей процитированной страницы.
    """
    from . import aeo_import, aeo_score, aeo_facts
    if not args.prompts or not args.prompts.lower().endswith(".csv"):
        raise SourceError(tr("Для разбора ответов нужен набор вопросов: --prompts prompts.csv "
                             "(id, prompt, words, type, persona, country, branded). Без него "
                             "не понять, какой ответ на какой вопрос."))
    if not args.brand:
        raise SourceError(tr("Для разбора ответов нужен бренд: --brand brand.json (или имя)."))
    brand = prompts_mod.load_brand(args.brand)
    if args.domain and not brand.get("domain"):
        brand["domain"] = prompts_mod.host(args.domain)
    prompt_set = prompts_mod.read_prompts(args.prompts)
    for problem in prompt_set["problems"]:
        print(f"  ! {problem}")
    raw = []
    for path in args.import_:
        loaded = aeo_import.load(path)
        print(tr("{a0}: {a1}, ответов {a2}", a0=path, a1=loaded["format"],
                 a2=len(loaded["answers"])))
        for name in loaded["skipped"]:
            print(tr("  ! {a0} лежит вне папки движка и пропущен: нужен answers/<engine>/<id>.md",
                     a0=name))
        raw += loaded["answers"]
    out = os.path.splitext(args.out)[0] + ".json"
    kept = aeo_score.kept_lists(out)
    result = aeo_score.score(raw, prompt_set, brand, kept)

    if args.fetch:
        m = aeo_score.Matcher(brand)
        fetched = {}
        for r in result["answers"]:
            if r["cited_own"] and m.me not in r["named"]:
                for url in r["own_urls"][:3]:
                    if url not in fetched:
                        got = aeo_facts.fetch_page(url)
                        if got.get("status") == 200:
                            fetched[url] = ("named" if aeo_score.first_sentence_names(got["html"], m)
                                            else "not-named")
        if fetched:
            result["findings"] = aeo_score.issue_dicts(
                aeo_score.findings(result["answers"], m, fetched))

    if args.facts:
        if args.root:
            if not args.site:
                raise SourceError(tr("--facts с --root: нужен и --site https://…, чтобы у страниц "
                                     "были адреса"))
            pages = aeo_facts.pages_from_root(args.root, check_site_url(args.site))
        elif args.dataset:
            pages = aeo_facts.pages_from_rows(generate.read_dataset(args.dataset)["rows"])
        elif args.fetch and args.site:
            pages, errors = aeo_facts.pages_from_live(result, check_site_url(args.site))
            for line in errors[:5]:
                print(f"  ! {line}")
        else:
            raise SourceError(tr("--facts сверяет ответы с сайтом: укажи --root каталог сборки "
                                 "и --site, или --dataset, или --fetch и --site для живого сайта."))
        checked = aeo_facts.check_facts(result, pages, brand)
        result["facts"] = checked["facts"]
        result["findings"] += aeo_score.issue_dicts(checked["issues"])

    if args.targets:
        rows = aeo_facts.build_targets(result, brand,
                                       fetch=aeo_facts.fetch_page if args.fetch else None)
        aeo_facts.write_targets(rows, args.targets)
        result["targets"] = {"path": args.targets, "count": len(rows),
                             "groups": dict(Counter(r["group"] for r in rows))}

    refusal = None
    if args.baseline:
        try:
            result["baseline"] = dict(path=args.baseline,
                                      **aeo_score.compare(result, _load_scored(args.baseline)))
        except SourceError as exc:
            refusal = exc

    _write_json(out, result)
    md = os.path.splitext(out)[0] + ".md"
    with open(md, "w", encoding="utf-8") as fh:
        fh.write(aeo_score.markdown(result))

    lines = aeo_score.report_lines(result)
    print("")
    for line in lines:
        print(line)
    if result["unmatched"]:
        print(tr("\nНе привязаны к вопросам ({a0}): {a1}", a0=len(result["unmatched"]),
                 a1=", ".join(result["unmatched"][:8])))
    for line in result["bad_loss"]:
        print(tr("  ! loss «{a0}» — не из списка {a1}", a0=line,
                 a1=", ".join(aeo_score.LOSS)))
    unfilled = sum(1 for r in result["answers"]
                   if not r.get("branded") and r.get("recommended") is None)
    if unfilled:
        print(tr("\nСписки recommended не заполнены у {a0} ответов: прочитай ответ и впиши "
                 "бренды, которые он рекомендует, по порядку ([] — никого), и loss, если вас "
                 "среди них нет. Повторный запуск их сохранит.", a0=unfilled))
    if result["findings"]:
        print(tr("\nНаходки:"))
        for f in result["findings"][:20]:
            print(f"  {f['level']:<8} {f['code']:<22} {f['url']}  {f['message'][:160]}")
    if result.get("facts"):
        print(tr("\nФакты: неверных {a0}, совпало {a1}, нечем проверить {a2}",
                 a0=len(result["facts"]["wrong"]), a1=result["facts"]["confirmed"],
                 a2=len(result["facts"]["unverifiable"])))
    if result.get("targets"):
        print(tr("Цели: {a0} страниц → {a1}", a0=result["targets"]["count"], a1=args.targets))
        if not args.fetch:
            print(tr("  страницы не скачивались: добавь --fetch, чтобы узнать, есть ли на них вы "
                     "и конкуренты"))
    if result.get("baseline"):
        _print_scored_compare(result["baseline"])
    print(tr("\nДанные: {a0}\nОтчёт: {a1}", a0=out, a1=md))
    if refusal is not None:
        raise refusal
    return 0


def cmd_prompts(args) -> int:
    """Проверка набора вопросов и памятка для ручного сбора ответов."""
    prompt_set = prompts_mod.read_prompts(args.csv)
    for problem in prompt_set["problems"]:
        print(f"  ! {problem}")
    if args.action == "pack":
        engines = [e.strip() for e in args.engines.split(",") if e.strip()] \
            or list(prompts_mod.DEFAULT_ENGINES)
        text = prompts_mod.pack(prompt_set, engines)
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text)
        print(tr("Памятка: {a0} — вопросов {a1}", a0=args.out, a1=len(prompt_set["rows"])))
        return 0
    brand = prompts_mod.load_brand(args.brand) if args.brand else None
    words = [w.strip() for w in args.category_words.split(",") if w.strip()]
    issues = prompts_mod.lint(prompt_set, brand, words)
    discovery = sum(1 for r in prompt_set["rows"] if not r["branded"])
    print(tr("Вопросов: {a0}, без бренда {a1}, с брендом {a2}",
             a0=len(prompt_set["rows"]), a1=discovery, a2=len(prompt_set["rows"]) - discovery))
    if not brand:
        print(tr("  ! без --brand не проверено, нет ли бренда в вопросах без бренда"))
    if not words and not (brand or {}).get("category_words"):
        print(tr("  ! без --category-words не проверено, нет ли слов категории в вопросах "
                 "словами покупателя"))
    for level, where, code, message in issues:
        print(f"  {level:<8} {code:<28} {where}  {message}")
    if not issues:
        print(tr("Находок нет."))
    critical = sum(1 for i in issues if i[0] == "critical")
    return 1 if (args.strict and critical) else 0


def _print_cite_compare(diff: dict, limit: int = 10) -> None:
    """Сравнение с прошлым замером: заметное — отдельно от шума."""
    print(tr("\nС прошлого замера:"))
    if diff.get("domain_changed"):
        print(tr("  ! домен в замерах разный — сравнение почти ничего не значит"))
    if not diff["providers"]:
        print(tr("  общих пар «вопрос × провайдер» нет — сравнивать нечего"))
    for row in diff["providers"]:
        (a, n1), (b, n2) = row["before"], row["after"]
        mark = (tr("заметно (p={a0:.2f})", a0=row["p"]) if row["notable"]
                else tr("в пределах шума"))
        title = cite.PROVIDERS.get(row["provider"], {}).get("title", row["provider"])
        print(tr("  {a0:<18} {a1}/{a2} → {a3}/{a4}  ({a5:+.0%})  {a6}",
                 a0=title, a1=a, a2=n1, a3=b, a4=n2, a5=row["delta"], a6=mark))
        if row["competitors_new"]:
            print(tr("      новые среди источников: {a0}", a0=", ".join(row["competitors_new"][:5])))
        if row["competitors_gone"]:
            print(tr("      пропали из источников: {a0}", a0=", ".join(row["competitors_gone"][:5])))
    notable = [r for r in diff["rows"] if r["notable"]]
    if notable:
        print(tr("  Вопросы с заметным сдвигом:"))
        for r in sorted(notable, key=lambda r: -abs(r["delta"]))[:limit]:
            print(f"    {r['delta']:+.0%}  [{r['provider']}] {r['prompt'][:60]}")
    elif diff["rows"]:
        print(tr("  Ни по одному вопросу сдвиг не выходит за шум: прогонов на вопрос мало. "
                 "Больше --runs — меньше шума."))
    if diff["only_now"] or diff["only_before"]:
        print(tr("  Не сравнивались — есть только в одном замере: новых {a0}, убранных {a1}",
                 a0=len(diff["only_now"]), a1=len(diff["only_before"])))


def _project_config(path):
    if not path:
        return {}
    try:
        from .core import read_text
        text, _ = read_text(path)
        data = json.loads(text)
        return data if isinstance(data, dict) else {}
    except Exception:                            # noqa: BLE001
        return {}


def cmd_profiles(args):
    print(tr("Профили типов контента:\n"))
    for name in sorted(profiles.PROFILES):
        profile = profiles.PROFILES[name]
        print(f"  {name}  —  {tr(profile['title'])}")
        print(f"      {tr(profile['about'])}")
        for note in profile["notes"]:
            print(f"      · {tr(note)}")
        # Сами пороги: менять их в indexgap.json — осознанно, видя исходные.
        values = []
        for section in ("checks", "content", "aeo"):
            for key, value in sorted((profile.get(section) or {}).items()):
                values.append(f"{section}.{key} = {value}")
        if values:
            print("      " + ", ".join(values))
        print()
    return 0


# Находки, которые `diff` уже назвал своими словами: noindex на странице,
# которая закрылась, — это `page-closed`, а не ещё и новая находка `noindex`.
_DIFF_SAID = {"noindex", "canonical-elsewhere", "still-draft", "nosnippet"}


def _build_findings(root: str, pages: list, site: str, args, config: str) -> list:
    """
    Находки `check` по одной сборке — тем же `_analyse`, что и у `check`,
    иначе «новая находка» в diff значила бы не то же, что в базовой линии.
    Вывод анализа глушится: обе сборки рассказали бы о себе по разу,
    а нужна одна разница.
    """
    ns = argparse.Namespace(root=root, site=site, home=args.home, config=config,
                            profile=args.profile, dataset=args.dataset or None,
                            keyword=args.keyword,
                            no_content=False, no_aeo=False, robots=None, sitemap=None)
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        got = _analyse(ns, pages=pages)
    return got["analysis"]["issues"]


def cmd_diff(args):
    """
    Две сборки одного сайта до деплоя: что этот деплой сломает.

    Исчезнувшие страницы, закрывшиеся от индекса, правки шаблона на многих
    страницах сразу, срезанный текст, новые страницы и — если не `--no-checks`
    — новые находки `check` в NEW против OLD.
    """
    _check_report_pair(args.out)
    for root in (args.old, args.new):
        if not os.path.isdir(root):
            raise SourceError(tr("Каталога {a0} нет. Проверь путь.", a0=root)
                              if not os.path.exists(root) else
                              tr("{a0} — это файл, а нужен каталог со страницами.", a0=root))
    if os.path.realpath(args.old) == os.path.realpath(args.new):
        raise SourceError(tr("OLD и NEW — один и тот же каталог {a0}: сравнивать нечего. "
                             "Нужны две сборки — та, что на проде, и новая.", a0=args.old))
    probe = argparse.Namespace(root=args.new, site=args.site, config=args.config,
                               profile=args.profile, dataset=args.dataset)
    config = apply_project_defaults(probe)
    if not probe.site:
        # Как у check: адрес часто лежит в файлах новой сборки.
        from .install import detect_site
        guessed = detect_site(args.new, ".")
        if guessed:
            probe.site = guessed
            print(tr("Адрес сайта взят из файлов рядом со страницами: {a0} — если не так, "
                     "укажи --site", a0=guessed))
    if not probe.site:
        raise SourceError(tr("Не указан адрес сайта: добавь --site https://… — или запиши "
                             "`site` в indexgap.json."))
    site = check_site_url(probe.site)
    args.site = site
    profile = args.profile or probe.profile
    # Один датасет на обе сборки: так выдуманное число в NEW — новая находка.
    # Читается здесь, вне заглушённого анализа: ошибка в пути и догадка
    # о колонке с ключом должны быть видны.
    args.dataset = probe.dataset or ""
    if args.dataset and not args.no_checks:
        rows = _read_rows(args)
        print(tr("Датасет — {a0}: строк {a1}, сверяется с обеими сборками",
                 a0=args.dataset, a1=len(rows)))

    print(tr("Было — {a0}", a0=args.old))
    old_pages = _load(argparse.Namespace(root=args.old, site=site))
    print(tr("Стало — {a0}", a0=args.new))
    new_pages = _load(argparse.Namespace(root=args.new, site=site))

    rules, redirect_files = diffs.read_redirects(args.new, urlsplit(site).netloc)
    if redirect_files:
        print(tr("Редиректы новой сборки: {a0} — правил {a1}",
                 a0=", ".join(redirect_files), a1=len(rules)))
    else:
        print(tr("Файлов редиректов (_redirects, netlify.toml, vercel.json) рядом с новой "
                 "сборкой нет: исчезнувшая страница считается 404"))
    result = diffs.compare(old_pages, new_pages, rules)
    items = diffs.items(result)

    findings = None
    if not args.no_checks:
        args.profile = profile
        before = _build_findings(args.old, old_pages, site, args, config)
        after = _build_findings(args.new, new_pages, site, args, config)
        # Страница, уехавшая редиректом в новую сборку, уносит с собой и свои
        # находки: в NEW они не новые.
        delta = compare_baseline(after, diffs.moved_findings(
            _serialize_issues(before), result, new_pages))
        said = {i[1] for i in items if i[2] in ("page-closed", "nosnippet-added")}
        shown = shown_warnings = 0
        raised = set()
        for item in delta["new"]:
            if item["level"] not in ("critical", "warning"):
                continue
            if item["code"] in _DIFF_SAID and item["url"] in said:
                # Строка diff уже названа, но уровень берётся у check: новый
                # запрет сниппета там критичен, и --strict должен его видеть.
                if item["code"] == "nosnippet":
                    raised.add(item["url"])
                continue
            # Новые «внимание» тоже строки отчёта: битая ссылка на удалённую
            # страницу — warning, и карточка «внимание» показывала ноль.
            items.append((item["level"], item["url"], "new-finding",
                          f"{item['code']} — {item['message']}"))
            shown += item["level"] == "critical"
            shown_warnings += item["level"] == "warning"
        items = [("critical",) + tuple(i[1:]) if i[2] == "nosnippet-added" and i[1] in raised
                 else i for i in items]
        findings = {
            "new": delta["new"], "fixed": delta["fixed"],
            # Без тех, что уже названы как закрывшиеся страницы: счёт сходится
            # с числом строк `new-finding` в отчёте.
            "new_critical": shown,
            "new_warning": shown_warnings,
            "fixed_critical": sum(1 for i in delta["fixed"] if i.get("level") == "critical"),
        }
    items = checks.sort_issues(items)
    counts = Counter(i[0] for i in items)
    summary = {level: counts.get(level, 0) for level in ("critical", "warning", "info")}

    html_path = report.build_diff(result, items, findings,
                                  out_path=check_out_path(report_pair(args.out)[0]),
                                  site=site, old_root=args.old, new_root=args.new,
                                  redirect_files=redirect_files)
    json_path = report_pair(args.out)[1]
    _write_json(json_path, {
        "site": site,
        "old": {"root": args.old, "pages": result["old_pages"]},
        "new": {"root": args.new, "pages": result["new_pages"]},
        "redirects": redirect_files,
        "dataset": (args.dataset or None) if findings is not None else None,
        "summary": summary,
        "items": _serialize_issues(items),
        **{k: result[k] for k in ("removed", "closed", "opened", "nosnippet", "shrunk",
                                  "template_changes", "added")},
        "findings": findings,
    })

    print(tr("Страниц было {a0}, стало {a1}: исчезло {a2}, новых {a3}",
             a0=result["old_pages"], a1=result["new_pages"], a2=len(result["removed"]),
             a3=result["added"]["total"]))
    if result["added"]["by_pattern"]:
        print(tr("  новые по шаблонам: {a0}", a0=", ".join(
            f"{a['pattern']} {a['pages']}" for a in result["added"]["by_pattern"][:5])))
    for change in result["template_changes"]:
        if change["template"]:
            example = change["examples"][0]
            print(tr("  правка шаблона {a0}: {a1} изменился на {a2} из {a3} — «{a4}» → «{a5}»",
                     a0=change["pattern"], a1=diffs.FIELD_LABEL[change["field"]],
                     a2=change["changed"], a3=change["pages"], a4=example["old"][:60],
                     a5=example["new"][:60]))
    if findings is not None:
        print(tr("Находки check: новых критичных {a0}, новых «внимание» {a1}; "
                 "исчезло критичных {a2}", a0=findings["new_critical"],
                 a1=findings["new_warning"], a2=findings["fixed_critical"]))
    print(tr("Критично: {a0}   Внимание: {a1}   К сведению: {a2}",
             a0=summary["critical"], a1=summary["warning"], a2=summary["info"]))
    grouped = defaultdict(list)
    for level, url, code, _ in items:
        if level != "info":
            grouped[(level, code)].append(url)
    for (level, code), urls in grouped.items():
        more = tr(" и ещё {a0}", a0=len(urls) - 3) if len(urls) > 3 else ""
        label = tr(report.LEVEL_LABEL.get(level, ("", level))[1])
        print(f"  {label:<8} {code:<18} {len(urls):>5}  {', '.join(urls[:3])}{more}")
    print(tr("Отчёт: {a0}\nДанные: {a1}", a0=html_path, a1=json_path))
    return 1 if (summary["critical"] and args.strict) else 0


# ── разбор аргументов ─────────────────────────────────────────────────────────

def preset_language(argv=None):
    """
    Язык надо знать ДО того, как построен разборщик аргументов.

    Тексты `--help` вычисляются в момент сборки парсера, то есть раньше, чем
    argparse доберётся до `--lang`. Поэтому флаг вычитывается из argv руками:
    иначе `indexgap --lang en check --help` печатал бы русскую справку.
    """
    argv = list(sys.argv[1:] if argv is None else argv)
    lang = ""
    for i, item in enumerate(argv):
        # argparse принимает и сокращение (`--la en`): его надо узнать и здесь.
        name, eq, value = item.partition("=")
        if len(name) < 3 or not "--lang".startswith(name):
            continue
        if eq:
            lang = value
        elif i + 1 < len(argv):
            lang = argv[i + 1]
    # Неизвестное значение (`--lang xx`) argparse всё равно отвергнет, но
    # ошибка должна прийти на языке из INDEXGAP_LANG, а не на запасном
    # английском.
    if lang.strip().lower() not in i18n.LANGS:
        lang = ""
    return i18n.set_lang(lang)


def build_parser():
    ap = argparse.ArgumentParser(
        prog="indexgap", description=tr("Контроль качества programmatic-конвейера"))
    from . import __version__
    ap.add_argument("--version", action="version", version=f"indexgap {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("root", nargs="?", default="",
                       help=tr("каталог со страницами; по умолчанию из indexgap.json"))
        p.add_argument("--site", default="",
                       help=tr("адрес сайта целиком; по умолчанию из indexgap.json"))
        p.add_argument("--home", help=tr("URL главной; по умолчанию — сам --site"))
        p.add_argument("--config", default="",
                       help=tr("путь к indexgap.json; по умолчанию ищется рядом со страницами"))
        p.add_argument("--profile", default="",
                       help=tr("тип контента: catalog, events, ugc, product. Меняет пороги и набор проверок — см. `indexgap profiles`"))

    p = sub.add_parser("init",
                       help=tr("установить в проект: скиллы для агента и конфиг"))
    p.add_argument("dir", nargs="?", default=".", help=tr("каталог проекта"))
    p.add_argument("--site", default="", help=tr("адрес сайта, если определить не удалось"))
    p.add_argument("--content", default="", help=tr("каталог со страницами"))
    p.add_argument("--profile", default="",
                   help=tr("тип контента: catalog, events, ugc, product"))
    p.add_argument("--dataset", default="", help=tr("CSV с семантикой"))
    p.add_argument("--key", action="store_true",
                   help=tr("сгенерировать новый ключ IndexNow для этого проекта"))
    p.add_argument("--agents", action="store_true",
                   help=tr("создать AGENTS.md для Codex, если его нет"))
    p.add_argument("--force", action="store_true",
                   help=tr("перезаписать существующий indexgap.json"))
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("plan", help=tr("разобрать семантику и разложить заготовки под генерацию"))
    p.add_argument("dataset", help=tr("CSV с семантикой"))
    p.add_argument("--keyword", default="keyword", help=tr("колонка с ключом"))
    p.add_argument("--out-dir", default="content", help=tr("куда класть заготовки"))
    p.add_argument("--pattern", default="{slug}/index.md", help=tr("шаблон пути"))
    p.add_argument("--min-words", type=int, default=350,
                   help=tr("сколько слов требовать в брифе каждой заготовки"))
    p.add_argument("--min-filled", type=float, default=0.0,
                   help=tr("доля заполненных колонок, ниже которой строка отбраковывается (по умолчанию 0 — не отбраковывать)"))
    p.add_argument("--brief", help=tr("файл со своим шаблоном брифа вместо стандартного"))
    p.add_argument("--json", help=tr("куда записать разбор целиком"))
    p.add_argument("--write", action="store_true", help=tr("действительно создать файлы"))
    p.set_defaults(func=cmd_plan)

    p = sub.add_parser("check", help=tr("все локальные проверки и отчёт"))
    common(p)
    p.add_argument("--sitemap", action="append",
                   help=tr("путь или URL sitemap.xml для сверки"))
    p.add_argument("--indexed", action="append", metavar=tr("[источник=]файл"),
                   help=tr("выгрузка со списком страниц: панель вебмастера, Ahrefs, Semrush, Screaming Frog, GA4, цитирования Copilot из Bing AI Performance и другие. CSV, XLSX, JSON или список адресов. Можно указывать несколько раз: --indexed google=gsc.csv --indexed ahrefs=pages.xlsx. Источник определяется сам; метка нужна, когда имя файла ни о чём не говорит"))
    p.add_argument("--gsc", help=tr("то же, что --indexed google=... (для совместимости)"))
    p.add_argument("--out", default="indexgap-check.html",
                   help=tr("куда положить HTML-отчёт; данные для машин ложатся рядом, с расширением .json. Имя с .json — это имя данных, отчёт тогда рядом, .html"))
    p.add_argument("--dataset", help=tr("семантика (CSV или XLSX) — включает сверку фактов с данными строк"))
    p.add_argument("--keyword", default="keyword", help=tr("колонка с ключом в датасете"))
    p.add_argument("--robots", help=tr("путь к robots.txt проекта"))
    p.add_argument("--no-content", action="store_true", help=tr("пропустить проверки текста"))
    p.add_argument("--no-aeo", action="store_true",
                   help=tr("пропустить проверки машинной читаемости"))
    p.add_argument("--strict", action="store_true",
                   help=tr("ненулевой код возврата при критичных находках — для CI"))
    p.add_argument("--baseline", metavar="JSON",
                   help=tr("данные прошлого прогона: находки, которые в них уже были, "
                           "считаются долгом, и --strict валит сборку только на новых"))
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("diff", help=tr("две сборки до деплоя: что этот деплой сломает"))
    p.add_argument("old", help=tr("каталог сборки, которая сейчас на проде"))
    p.add_argument("new", help=tr("каталог новой сборки"))
    p.add_argument("--site", default="",
                   help=tr("адрес сайта целиком; по умолчанию из indexgap.json"))
    p.add_argument("--home", help=tr("URL главной; по умолчанию — сам --site"))
    p.add_argument("--config", default="",
                   help=tr("путь к indexgap.json; по умолчанию ищется рядом с новой сборкой"))
    p.add_argument("--profile", default="",
                   help=tr("тип контента: catalog, events, ugc, product. Меняет пороги и набор проверок — см. `indexgap profiles`"))
    p.add_argument("--out", default="indexgap-diff.html",
                   help=tr("куда положить HTML-отчёт; данные для машин ложатся рядом, с расширением .json. Имя с .json — это имя данных, отчёт тогда рядом, .html"))
    p.add_argument("--no-checks", action="store_true",
                   help=tr("не прогонять проверки check по обеим сборкам — только сравнение страниц"))
    p.add_argument("--dataset", default="",
                   help=tr("семантика (CSV или XLSX) для обеих сборок — тогда сравниваются и числа, которых нет в данных"))
    p.add_argument("--keyword", default="keyword", help=tr("колонка с ключом в датасете"))
    p.add_argument("--strict", action="store_true",
                   help=tr("ненулевой код возврата при критичных находках — для CI"))
    p.set_defaults(func=cmd_diff)

    p = sub.add_parser("brief",
                       help=tr("наряды на починку: находки проверки — заданиями рядом со страницами"))
    common(p)
    p.add_argument("--out-dir", default="indexgap-briefs",
                   help=tr("куда класть наряды"))
    p.add_argument("--limit", type=int, default=50,
                   help=tr("сколько нарядов на страницы выписать: сначала самые тяжёлые. 0 — все"))
    p.add_argument("--dataset", help=tr("семантика (CSV или XLSX): её строки попадают в наряд как единственный источник чисел"))
    p.add_argument("--keyword", default="keyword", help=tr("колонка с ключом в датасете"))
    p.add_argument("--robots", help=tr("путь к robots.txt проекта"))
    p.add_argument("--no-content", action="store_true", help=tr("пропустить проверки текста"))
    p.add_argument("--no-aeo", action="store_true",
                   help=tr("пропустить проверки машинной читаемости"))
    p.add_argument("--write", action="store_true",
                   help=tr("действительно создать файлы; без него — пробный прогон"))
    p.set_defaults(func=cmd_brief)

    p = sub.add_parser("sitemap", help=tr("собрать sitemap с шардингом и честным lastmod"))
    common(p)
    p.add_argument("--out-dir", help=tr("куда писать; по умолчанию рядом со страницами"))
    p.add_argument("--force", action="store_true",
                   help=tr("заменить sitemap.xml, даже если его написал не indexgap, и записать его, даже если все страницы закрыты"))
    p.add_argument("--manifest", help=tr("путь к манифесту; по умолчанию рядом с indexgap.json"))
    p.add_argument("--public-prefix", default="",
                   help=tr("путь, по которому файлы будут доступны на сайте, если --out-dir не корень публикации"))
    p.set_defaults(func=cmd_sitemap)

    p = sub.add_parser("notify", help=tr("сообщить об изменившихся страницах через IndexNow"))
    common(p)
    p.add_argument("--key", required=True,
                   help=tr("ключ IndexNow: 8–128 символов латиницы и цифр, который ты придумываешь сам"))
    p.add_argument("--key-location", help=tr("URL файла ключа, если он не в корне"))
    p.add_argument("--out-dir", help=tr("каталог публикации"))
    p.add_argument("--key-dir", help=tr("куда положить файл ключа — это КОРЕНЬ САЙТА"))
    p.add_argument("--write-key", action="store_true", help=tr("создать файл ключа"))
    p.add_argument("--send", action="store_true",
                   help=tr("действительно отправить; без него — пробный прогон"))
    p.add_argument("--first", action="store_true",
                   help=tr("первая отправка: манифеста ещё нет, и уйти должен весь сайт"))
    p.add_argument("--manifest", help=tr("путь к манифесту; по умолчанию рядом с indexgap.json"))
    p.add_argument("--offline", action="store_true",
                   help=tr("не ходить за реестром участников, взять встроенный список"))
    p.set_defaults(func=cmd_notify)

    p = sub.add_parser("portfolio",
                       help=tr("один прогон по нескольким проектам и сводный разбор"))
    p.add_argument("portfolio", help=tr("JSON с описанием проектов"))
    p.add_argument("--out", default="indexgap-portfolio.html",
                   help=tr("куда положить HTML-отчёт; данные для машин ложатся рядом, с расширением .json. Имя с .json — это имя данных, отчёт тогда рядом, .html"))
    p.add_argument("--reports", default="",
                   help=tr("каталог для отдельных отчётов по каждому проекту"))
    p.add_argument("--strict", action="store_true",
                   help=tr("ненулевой код возврата при критичных находках — для CI"))
    p.set_defaults(func=cmd_portfolio)

    p = sub.add_parser("cite",
                       help=tr("замер цитируемости в ИИ-поиске (нужны свои ключи)"))
    p.add_argument("--domain", default="", help=tr("домен, который ищем в источниках"))
    p.add_argument("--site", default="", help=tr("адрес сайта целиком; по умолчанию из indexgap.json"))
    p.add_argument("--brand", default="", help=tr("название бренда — ищется в тексте ответа"))
    p.add_argument("--prompts", default="", help=tr("файл с вопросами, по одному в строке"))
    p.add_argument("--prompt", action="append", help=tr("вопрос; можно повторять"))
    p.add_argument("--dataset", default="", help=tr("взять вопросы из семантики"))
    p.add_argument("--keyword", default="keyword", help=tr("колонка с ключом в датасете"))
    p.add_argument("--limit", type=int, default=10, help=tr("сколько вопросов взять из семантики"))
    p.add_argument("--provider", action="append", choices=sorted(cite.PROVIDERS),
                   help=tr("кого спрашивать; по умолчанию всех, чей ключ найден"))
    p.add_argument("--runs", type=int, default=3,
                   help=tr("прогонов на вопрос: ответ недетерминирован, одного мало"))
    p.add_argument("--send", action="store_true",
                   help=tr("действительно спросить; без него — пробный прогон"))
    p.add_argument("--out", default="indexgap-cite.json")
    p.add_argument("--baseline", default="", metavar="old-cite.json",
                   help=tr("прошлый замер: показать, что изменилось, и что из этого не шум"))
    p.add_argument("--against", default="", metavar="new-cite.json",
                   help=tr("сравнить --baseline с готовым замером, ничего не отправляя"))
    p.add_argument("--import", dest="import_", action="append", metavar="answers/",
                   help=tr("разобрать готовые ответы: каталог answers/<engine>/<id>.md, "
                           "артефакт open-geo v1, выгрузку canonry v1 или JSON indexgap cite; "
                           "можно повторять. Нужны --prompts prompts.csv и --brand"))
    p.add_argument("--facts", action="store_true",
                   help=tr("сверить цены и проценты из ответов с сайтом: --root со сборкой, "
                           "--dataset или --fetch с --site"))
    p.add_argument("--root", default="", help=tr("каталог сборки сайта для --facts"))
    p.add_argument("--targets", default="", metavar="targets.csv",
                   help=tr("записать страницы, которые цитируют ответы, без своего сайта "
                           "и сайтов конкурентов"))
    p.add_argument("--fetch", action="store_true",
                   help=tr("скачать процитированные страницы: для --targets, --facts и "
                           "находки cited-not-named. Без флага сеть не трогается"))
    p.set_defaults(func=cmd_cite)

    p = sub.add_parser("prompts",
                       help=tr("набор вопросов для замера ИИ-ответов: проверка и памятка"))
    p.add_argument("action", choices=("lint", "pack"),
                   help=tr("lint — проверить набор, pack — собрать памятку для ручного сбора"))
    p.add_argument("csv", help=tr("prompts.csv: id, prompt, words, type, persona, country, branded"))
    p.add_argument("--brand", default="", help=tr("название бренда или brand.json"))
    p.add_argument("--category-words", default="",
                   help=tr("слова категории через запятую: в вопросах словами покупателя "
                           "их быть не должно"))
    p.add_argument("--out", default="paste-pack.md", help=tr("куда записать памятку (pack)"))
    p.add_argument("--engines", default="",
                   help=tr("папки движков через запятую; по умолчанию {a0}",
                           a0=", ".join(prompts_mod.DEFAULT_ENGINES)))
    p.add_argument("--strict", action="store_true",
                   help=tr("ненулевой код возврата при критичных находках — для CI"))
    p.set_defaults(func=cmd_prompts)

    p = sub.add_parser("profiles", help=tr("какие бывают типы контента и чем отличаются"))
    p.set_defaults(func=cmd_profiles)

    p = sub.add_parser("doctor", help=tr("воронка: сгенерировано → sitemap → индексы поисковиков"))
    common(p)
    p.add_argument("--sitemap", action="append", help=tr("путь или URL sitemap.xml"))
    p.add_argument("--live", action="store_true",
                   help=tr("проверить вживую адреса, которые поисковик знает, а на "
                           "сайте их нет: стоит ли редирект, закрыт ли хост. Ходит в сеть"))
    p.add_argument("--indexed", action="append", metavar=tr("[движок=]файл.csv"),
                   help=tr("выгрузка индексации или цитирований Copilot из Bing AI Performance; несколько раз для разных источников"))
    p.add_argument("--gsc", help=tr("то же, что --indexed google=... (для совместимости)"))
    p.add_argument("--logs", action="append", metavar=tr("access.log"),
                   help=tr("access-лог сервера (combined или JSON-строки, можно .gz): какие страницы забирали боты ИИ-поиска; несколько раз для нескольких файлов"))
    p.add_argument("--baseline", default="", metavar="old-doctor.json",
                   help=tr("прошлый JSON doctor: что выпало и что вернулось с того прогона, какие разделы стали разрывом"))
    p.add_argument("--history", default="", metavar="reports/",
                   help=tr("папка истории: прогон сохраняется туда, сравнивается с прошлым из неё, а рядом рисуется trend.html"))
    p.add_argument("--probe-bots", action="store_true",
                   help=tr("открыть главную как браузер и как боты ИИ (OAI-SearchBot, "
                           "ChatGPT-User, PerplexityBot, ClaudeBot, Claude-User, bingbot) и "
                           "сравнить ответы: не отказывает ли CDN ботам. Ходит в сеть"))
    p.add_argument("--verify-bots", action="store_true",
                   help=tr("проверить адреса ботов из --logs по опубликованным диапазонам и DNS и исключить поддельных. Ходит в сеть"))
    p.add_argument("--cite", action="append", metavar="indexgap-cite.json",
                   help=tr("результат `indexgap cite --send`: процитированные страницы идут в воронку и в разбивку по разделам"))
    p.add_argument("--out", default="indexgap-doctor.html",
                   help=tr("куда положить HTML-отчёт; данные для машин ложатся рядом, с расширением .json. Имя с .json — это имя данных, отчёт тогда рядом, .html"))
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("fetch",
                       help=tr("скачать живой сайт по sitemap в каталог для check — "
                               "когда сборки нет. Ходит в сеть"))
    p.add_argument("site", help=tr("адрес сайта целиком, со схемой"))
    p.add_argument("--out-dir", required=True,
                   help=tr("куда сложить страницы; каталог должен быть новым или пустым"))
    p.add_argument("--sitemap", action="append",
                   help=tr("URL sitemap; по умолчанию — из robots.txt, иначе /sitemap.xml"))
    p.add_argument("--limit", type=int, default=None,
                   help=tr("сколько страниц скачать, по умолчанию {a0}; 0 — все, "
                           "только вместе с --all", a0=fetch.DEFAULT_LIMIT))
    p.add_argument("--all", action="store_true",
                   help=tr("скачать все страницы из sitemap, без потолка"))
    p.add_argument("--delay", type=float, default=0.5,
                   help=tr("пауза между запросами одного потока, в секундах"))
    p.add_argument("--jobs", type=int, default=4,
                   help=tr("сколько запросов идёт одновременно, от 1 до {a0}",
                           a0=fetch.MAX_JOBS))
    p.add_argument("--crawl", action="store_true",
                   help=tr("идти и по ссылкам: от главной и адресов sitemap, в ширину; "
                           "покажет страницы, которых нет в sitemap, и адреса sitemap, "
                           "на которые не ведёт ни одна ссылка"))
    p.add_argument("--render", action="store_true",
                   help=tr("сохранять DOM, который нарисовал установленный Chrome или "
                           "Chromium, а не исходный HTML — для страниц, которые рисует JavaScript"))
    p.add_argument("--browser", metavar="PATH",
                   help=tr("путь к браузеру для --render, если он не нашёлся сам"))
    p.add_argument("--browser-no-sandbox", action="store_true",
                   help=tr("запускать браузер без песочницы — только в одноразовом "
                           "контейнере под root"))
    p.set_defaults(func=cmd_fetch)
    ap._subparsers_map = dict(sub.choices)
    return ap


def main(argv=None):
    _setup_output()
    preset_language(argv)
    argparse_ru.install()
    parser = build_parser()
    # `--lang` принимается и до команды, и после неё: человек пишет
    # `indexgap --lang en check` и `indexgap check --lang en` примерно поровну.
    lang_help = tr("язык вывода: en или ru. По умолчанию — из INDEXGAP_LANG "
                   "или системной локали, иначе английский")
    parser.add_argument("--lang", choices=i18n.LANGS, help=lang_help)
    for subparser in getattr(parser, "_subparsers_map", {}).values():
        subparser.add_argument("--lang", choices=i18n.LANGS, help=lang_help)
    args = parser.parse_args(argv)
    if getattr(args, "lang", None):
        # Разобранный флаг — последнее слово: сокращение, которое preset не
        # узнал, иначе молча не действовало.
        i18n.set_lang(args.lang)
    out = sys.stdout
    sys.stdout = _PipeGuard(out)
    try:
        return args.func(args)
    except SourceError as exc:
        print(f"\n{exc}", file=sys.stderr)
        return 2
    except BrokenPipeError:
        # `indexgap check … | head` — обычная идиома. Отчёт на диск уже записан,
        # и ненулевой код агент прочитает как «команда упала».
        try:
            sys.stdout.close()
        except Exception:                      # noqa: BLE001
            pass
        return 0
    except KeyboardInterrupt:
        print(tr("\nПрервано."), file=sys.stderr)
        return 130
    except OSError as exc:
        # Каталог только для чтения, диск полон, нет прав: одна строка с путём
        # вместо трассировки. BrokenPipeError — тоже OSError, он выше.
        where = exc.filename or ""
        print(tr("\n{a0}: не удалось записать или прочитать ({a1}).", a0=where,
                 a1=exc.strerror or exc), file=sys.stderr)
        return 2
    finally:
        if sys.stdout is not out and isinstance(sys.stdout, _PipeGuard):
            sys.stdout = out


class _PipeGuard:
    """
    stdout, который переживает закрытый пайп.

    `indexgap check --strict | head -1`: пайп рвётся на второй строке, ещё
    до анализа. Раньше это обрывало команду с кодом 0 — отчёта нет, а
    провалившийся --strict выглядел пройденным. Теперь вывод после разрыва
    уходит в никуда, а команда доделывает работу и возвращает свой код.
    """

    def __init__(self, stream):
        self._stream = stream
        self._broken = False

    def _silence(self):
        self._broken = True
        try:
            devnull = os.open(os.devnull, os.O_WRONLY)
            os.dup2(devnull, self._stream.fileno())
            os.close(devnull)
        except (OSError, ValueError, AttributeError):
            pass

    def write(self, text):
        if self._broken:
            return len(text)
        try:
            return self._stream.write(text)
        except BrokenPipeError:
            self._silence()
            return len(text)

    def flush(self):
        if self._broken:
            return
        try:
            self._stream.flush()
        except BrokenPipeError:
            self._silence()

    def __getattr__(self, name):
        return getattr(self._stream, name)


if __name__ == "__main__":
    sys.exit(main())
