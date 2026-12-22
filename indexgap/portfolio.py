# -*- coding: utf-8 -*-
"""
Портфель: один прогон по нескольким проектам сразу и сводный разбор.

Зачем это отдельный режим, а не «запусти пять раз». Отдельные отчёты отвечают
на вопрос «что не так у этого сайта». Портфель отвечает на другой, который
в отдельных отчётах не виден вовсе: **что ломается одинаково везде.**

Одна и та же дыра в перелинковке на четырёх разных нишах — это уже не баг
конкретного проекта, а свойство того, как эти проекты собираются. Чинить нужно
не страницу, а привычку; и рассказывать об этом на курсе нужно как о типовых
граблях, а не как о частном случае одного справочника.

Формат описания портфеля — обычный JSON:

    {
      "projects": [
        {"name": "catalog", "root": "…/content", "site": "https://…",
         "profile": "catalog", "dataset": "keywords.csv"},
        {"name": "events", "root": "…/pages", "site": "https://…",
         "profile": "events"},
        {"name": "feed", "root": "…/posts", "site": "https://…",
         "profile": "ugc"}
      ]
    }

Пути внутри — относительно самого файла описания, чтобы портфель можно было
положить рядом с репозиториями и не переписывать при переезде.
"""

from __future__ import annotations

import json
import os
import re
from collections import Counter, defaultdict
from urllib.parse import urlsplit

from . import aeo, checks, content, doctor, freshness, indexnow, profiles, report, settings
from .core import SourceError, check_site_url, load_pages, read_text, url_key
from .i18n import tr

REQUIRED = ("name", "root", "site")
# Поля проекта, которые портфель читает. Опечатка (`datset`) молча
# отключала датасет — о ней теперь пишется заметка.
KNOWN = REQUIRED + ("profile", "dataset", "sitemap", "robots", "config", "out", "home",
                    "keyword", "indexed", "freshness", "markets", "doctor", "cite", "visits",
                    "logs")
# Факты для колонки «индексы зелёные/всего» (`indexgap engines`): строка или
# список путей, относительно файла портфеля.
EVIDENCE = ("doctor", "cite", "visits", "logs")

# Находки, которые целиком зависят от настраиваемого порога. Если такая
# срабатывает почти везде, вопрос к порогу, а не к страницам.
THRESHOLD_CODES = {"thin", "low-uniqueness", "title-short", "title-long",
                   "description-length", "answer-short", "answer-long",
                   "deep", "similar", "near-duplicate", "template-skeleton",
                   "template-answer"}


def read_portfolio(path: str) -> list:
    """Читает описание портфеля и превращает пути в абсолютные."""
    if not os.path.exists(path):
        raise SourceError(tr("Файл портфеля {a0} не найден.", a0=path))
    text, _ = read_text(path)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise SourceError(tr("{a0}: не разбирается как JSON ({a1}, строка {a2}).", a0=path, a1=exc.msg, a2=exc.lineno))

    specs = data.get("projects") if isinstance(data, dict) else data
    if not isinstance(specs, list) or not specs:
        raise SourceError(tr("{a0}: ожидался список проектов в поле `projects`.", a0=path))

    base = os.path.dirname(os.path.abspath(path)) or "."
    out = []
    seen = set()
    for i, spec in enumerate(specs, 1):
        if not isinstance(spec, dict):
            raise SourceError(tr("{a0}: проект №{a1} — не объект.", a0=path, a1=i))
        missing = [k for k in REQUIRED if not str(spec.get(k) or "").strip()]
        if missing:
            raise SourceError(
                tr("{a0}: у проекта №{a1} нет полей ", a0=path, a1=i) + ", ".join(missing)
                + tr(".\n    Обязательные: name (имя), root (каталог со страницами), site (адрес сайта со схемой)."))
        name = str(spec["name"]).strip()
        if name in seen:
            raise SourceError(tr("{a0}: имя проекта «{a1}» повторяется.", a0=path, a1=name))
        seen.add(name)

        # Число вместо строки или строка вместо списка роняли прогон
        # трассировкой, а строку в `indexed` обходили по буквам.
        for key in ("site", "root", "dataset", "sitemap", "robots", "config", "out",
                    "profile", "home", "keyword"):
            if spec.get(key) is not None and not isinstance(spec[key], str):
                raise SourceError(tr("{a0}: у проекта «{a1}» поле `{a2}` должно быть строкой.",
                                     a0=path, a1=name, a2=key))
        indexed = spec.get("indexed")
        if indexed is not None and (not isinstance(indexed, list)
                                    or not all(isinstance(x, str) for x in indexed)):
            raise SourceError(tr("{a0}: у проекта «{a1}» поле `indexed` должно быть списком "
                                 "строк.", a0=path, a1=name))
        for key in EVIDENCE:
            value = spec.get(key)
            if value is not None and not (isinstance(value, str) or (
                    isinstance(value, list) and all(isinstance(x, str) for x in value))):
                raise SourceError(tr("{a0}: у проекта «{a1}» поле `{a2}` должно быть строкой "
                                     "или списком строк.", a0=path, a1=name, a2=key))
        resolved = dict(spec)
        resolved["name"] = name
        for key in EVIDENCE:
            value = spec.get(key) or []
            resolved[key] = [os.path.normpath(os.path.join(base, v))
                             for v in ([value] if isinstance(value, str) else value) if v]
        resolved["_unknown"] = sorted(str(k) for k in spec if k not in KNOWN)
        resolved["site"] = check_site_url(str(spec["site"]))
        for key in ("root", "dataset", "sitemap", "robots", "config", "out"):
            value = spec.get(key)
            if value:
                resolved[key] = os.path.normpath(os.path.join(base, str(value)))
        resolved["indexed"] = [
            (s if "=" not in s else
             s.split("=", 1)[0] + "=" + os.path.normpath(os.path.join(base, s.split("=", 1)[1])))
            for s in (spec.get("indexed") or [])
        ]
        out.append(resolved)
    return out


def own_raw(config_path: str) -> dict:
    """indexgap.json проекта как есть — или пустой, если его нет."""
    return indexnow.read_json(config_path) if config_path else {}


def report_name(name: str) -> str:
    """
    Имя файла отчёта из имени проекта. Имя приходит из чужого JSON, а файл
    пишется в каталог отчётов: `../../escaped` писал за его пределами.
    """
    safe = re.sub(r"[^\w.-]+", "-", str(name or ""), flags=re.UNICODE).strip(".-")
    return safe or "project"


def run_one(spec: dict, quiet: bool = False) -> dict:
    """
    Прогоняет один проект. Ошибка одного проекта не роняет портфель:
    она записывается в результат, и остальные считаются дальше.
    """
    from . import generate

    name = spec["name"]
    result = {"name": name, "profile": spec.get("profile") or profiles.DEFAULT_PROFILE,
              "site": spec["site"], "root": spec["root"], "error": "",
              "pages": 0, "issues": [], "notes": [], "counts": {}, "report": ""}
    try:
        pages, problems = load_pages(spec["root"], spec["site"])
        if not pages:
            raise SourceError(tr("в {a0} нет ни одной страницы", a0=spec['root']))
        result["pages"] = len(pages)
        import difflib
        for key in spec.get("_unknown") or ():
            close = difflib.get_close_matches(key, list(KNOWN), n=1, cutoff=0.7)
            result["notes"].append(
                tr("поле «{a0}» проекта мне не знакомо и не действует", a0=key)
                + (tr(" — возможно, имелось в виду «{a0}»", a0=close[0]) if close else ""))
        result["notes"] += problems
        # Названный файл обязан существовать, как в `check`: опечатка в пути
        # к robots.txt давала «robots.txt нет» вместо его настоящих правил.
        for key in ("sitemap", "robots"):
            value = spec.get(key)
            if value and "://" not in value and not os.path.isfile(value):
                raise SourceError(tr("{a0} {a1}: такого файла нет.", a0=key, a1=value))
        if spec.get("out"):
            from .cli import check_out_path
            check_out_path(spec["out"])

        # indexgap.json проекта действует и здесь, как в `check`: профиль и
        # датасет оттуда, если портфель их не назвал. Иначе один и тот же
        # проект получал в портфеле другой вердикт — без сверки фактов и
        # без проверки дат.
        own = settings.load_config(spec["root"], spec.get("config", ""))
        config_path = own.get("_path") or ""
        dataset = spec.get("dataset")
        if not dataset and isinstance(own.get("dataset"), str) and own["dataset"]:
            dataset = os.path.join(os.path.dirname(own.get("_path") or spec["root"]),
                                   own["dataset"])
        if not spec.get("profile") and isinstance(own.get("profile"), str) and own["profile"]:
            result["profile"] = own["profile"]

        rows = []
        keyword = spec.get("keyword") or "keyword"
        if dataset:
            data = generate.read_dataset(dataset)
            rows = data["rows"]
            result["notes"] += data["problems"]
            keyword = _keyword_field(keyword, bool(spec.get("keyword")),
                                     list(data.get("fields") or ()), dataset, result["notes"])

        project = settings.resolve(spec["root"], pages, rows,
                                   keyword,
                                   spec.get("config", ""))
        project = profiles.apply(project, result["profile"])
        result["notes"] += project.get("_config_notes") or []
        # Сроки годности: из портфеля, иначе из indexgap.json проекта — как
        # в `check`. Проверяются здесь, чтобы `"grace_days": "1"` стало
        # строкой отчёта об одном проекте, а не трассировкой всего прогона.
        fresh_cfg = spec.get("freshness")
        if fresh_cfg is None:
            fresh_cfg = project.get("freshness")
        else:
            result["notes"] += settings.check_section("freshness", fresh_cfg)
        result["profile_title"] = project["_profile_title"]
        result["profile_notes"] = project["_profile_notes"]

        if project["_expects_dataset"] and not rows:
            result["notes"].append(
                tr("профиль «{a0}» рассчитан на страницы из датасета, но датасет не указан — сверка фактов не выполнялась", a0=result['profile']))

        sm = doctor.read_sitemap(spec["sitemap"]) if spec.get("sitemap") else None
        if sm and not sm["error"]:
            # hreflang из sitemap — до проверок, как в `check`: иначе пара
            # региональных версий становилась критичным почти-дублем.
            given = doctor.apply_sitemap_alternates(pages, sm.get("alternates"))
            if given:
                result["notes"].append(tr("hreflang взят из sitemap для {a0} страниц(ы): в "
                                          "самих страницах его нет или он неполный", a0=given))
        own_home = own.get("home") if isinstance(own.get("home"), str) else ""
        home = spec.get("home") or own_home or (spec["site"]
                                                if url_key(spec["site"]) in {p.key for p in pages}
                                                else None)
        # Тот же robots.txt и то же правило, что в `check`: файл сборки сайта,
        # живущего под /repo/, поисковик не читает — судить по нему нельзя.
        base = urlsplit(spec["site"]).path.strip("/")
        robots = spec.get("robots") or _guess_robots(spec["root"])
        blocked = set()
        if base and robots and not spec.get("robots"):
            parts = urlsplit(spec["site"])
            result["notes"].append(tr(
                "robots.txt в сборке не действует: сайт живёт под /{a0}/, а поисковики "
                "читают только {a1}://{a2}/robots.txt. Правила из него не проверялись; "
                "настоящий файл хоста можно назвать полем `robots` проекта",
                a0=base, a1=parts.scheme or "https", a2=parts.netloc))
            robots = ""
        elif robots:
            blocked = aeo.blocked_urls(pages, aeo.read_robots(robots))
        indexes = engines_coverage(spec, robots=robots or "", own=own)
        result["indexes"] = {"green": indexes["green"], "total": indexes["total"],
                             "counts": indexes["counts"],
                             "red": [r["index"] for r in indexes["indexes"] if r["status"] == "red"]}
        analysis = checks.run_all(pages, home_url=home, cfg=project.get("checks"),
                                  language=project.get("language", ""), blocked=blocked)
        result["notes"] += analysis.get("notes") or []

        if not project["_skip_facts"]:
            cfg = dict(project.get("content") or {})
            cfg["vague_anchors"] = project.get("vague_anchors", [])
            text_result = content.run(pages, rows, keyword,
                                      spec["root"], cfg=cfg,
                                      fact_units=project.get("fact_units"))
            analysis["issues"] += text_result["issues"]
            result["notes"] += text_result.get("notes") or []
            result["matched_rows"] = text_result["matched_rows"]
        else:
            result["notes"].append(
                tr("сверка фактов и швов шаблона выключена профилем: страницы не порождаются датасетом, сверять не с чем"))

        aeo_issues = aeo.run(pages, robots, cfg=project.get("aeo"))["issues"]
        if base and not spec.get("robots"):
            aeo_issues = [i for i in aeo_issues if i[2] != "no-robots"]
        analysis["issues"] += aeo_issues
        # Находки покрытия — только когда проекту дали факты: без них каждый
        # проект получал бы одинаковые «индекс не покрыт» за отсутствие данных.
        if any(spec.get(k) for k in EVIDENCE + ("indexed",)):
            analysis["issues"] += indexes["issues"]

        if project["_checks_freshness"]:
            fresh = freshness.check(pages, fresh_cfg)
            analysis["issues"] += fresh["issues"]
            result["dated_pages"] = fresh["dated"]
            if fresh["note"]:
                result["notes"].append(fresh["note"])

        # Закрытые ветки и sitemap — тем же порядком, что в `check`: иначе
        # один проект получал в портфеле другой счёт критичных.
        analysis["issues"] = checks.collapse_closed_groups(analysis["issues"], pages)
        if sm is not None:
            if sm["error"]:
                result["notes"].append(tr("sitemap не прочитан: {a0}", a0=sm['error']))
            else:
                funnel = doctor.funnel(pages, sm["urls"], None)
                result["funnel"] = funnel["steps"]
                analysis["issues"] = checks.closed_against_sitemap(
                    analysis["issues"], result["notes"], pages, sm["urls"])
        else:
            own = build_sitemap_urls(spec["root"])
            if own:
                analysis["issues"] = checks.closed_against_sitemap(
                    analysis["issues"], result["notes"], pages, own, build=True)

        # IndexNow — свойство проекта, а не страницы: ключ в indexgap.json и
        # файл ключа в сборке. Портфель показывает, у кого их нет.
        mine = indexnow.own_config(config_path, spec["site"], explicit=bool(spec.get("config")))
        analysis["issues"] += indexnow.finding(own_raw(mine), mine, spec["root"])
        analysis["issues"] = checks.sort_issues(
            checks.drop_closed_noise(analysis["issues"], pages))
        # Принятое намеренно в indexgap.json проекта — так же, как в `check`.
        analysis["issues"], accepted = checks.apply_ignore(
            analysis["issues"], project.get("ignore"), spec["site"])
        result["accepted"] = len(accepted)
        result["issues"] = analysis["issues"]
        result["counts"] = dict(Counter(i[0] for i in analysis["issues"]))
        result["orphans"] = len(analysis["graph"]["orphans"])
        result["duplicates"] = len(analysis["duplicates"])
        result["page_urls"] = sorted(p.url for p in pages)

        if spec.get("out"):
            result["report"] = report.build(
                analysis, out_path=spec["out"], site=spec["site"],
                notes=result["notes"], title=tr("Проверка — {a0}", a0=name))
    except SourceError as exc:
        result["error"] = str(exc)
    except OSError as exc:
        # Отчёт одного проекта не записался — остальные проекты всё равно считаются.
        result["error"] = tr("{a0}: не удалось записать или прочитать ({a1}).",
                             a0=exc.filename or spec.get("out") or name, a1=exc.strerror or exc)
    return result


def engines_coverage(spec: dict, robots: str = None, own: dict = None) -> dict:
    """
    Покрытие индексов проекта портфеля (`indexgap engines`): рынки — из поля
    `markets` проекта или его indexgap.json, факты — из `indexed`, `doctor`,
    `cite`, `visits`, `logs` и robots.txt.
    """
    from . import engines_map, markets
    if own is None:
        own = settings.load_config(spec["root"], spec.get("config", ""))
    if robots is None:
        robots = spec.get("robots") or ""
        if not robots and not urlsplit(spec["site"]).path.strip("/"):
            robots = _guess_robots(spec["root"])
    codes, _bad = markets.parse(spec.get("markets") if spec.get("markets") is not None
                                else own.get("markets"))
    ev = engines_map.evidence(indexed=spec.get("indexed") or (),
                              doctor=spec.get("doctor") or (), logs=spec.get("logs") or (),
                              visits=spec.get("visits") or (), cite=spec.get("cite") or (),
                              robots=robots, site=spec["site"])
    return engines_map.coverage(codes, ev)


def _keyword_field(field: str, explicit: bool, fields: list, path: str, notes: list) -> str:
    """Колонка с ключом — так же, как в `check`: догадка по Ahrefs-«Keyword», явное имя строго."""
    from . import sources
    if field in fields or not fields:
        return field
    if explicit:
        raise SourceError(tr("Колонки «{a0}» в {a1} нет.\n    Есть: {a2}\n    Укажи нужную: "
                             "поле `keyword` проекта", a0=field, a1=path, a2=", ".join(fields)))
    guess = sources.guess_column(fields, sources.KEYWORD_COLUMN_HINTS)
    if guess >= 0:
        notes.append(tr("колонка с ключом не названа `keyword` — взята «{a0}». Если это не "
                        "она, укажи поле `keyword` проекта", a0=fields[guess]))
        return fields[guess]
    raise SourceError(tr("Колонки с ключевым словом в {a0} не нашлось.\n    Есть: {a1}\n    "
                         "Укажи нужную: поле `keyword` проекта", a0=path, a1=", ".join(fields)))


def build_file(folder: str, name: str) -> str:
    """
    Файл сборки по имени. Next.js App Router кладёт `robots.txt` и
    `sitemap.xml` маршрутами: `robots.txt/` — папка с route.js, а ответ лежит
    рядом в `robots.txt.body`. Без этого живой сайт на Next получал «robots.txt
    не найден» и сверку noindex без sitemap.
    """
    for path in (os.path.join(folder, name), os.path.join(folder, name + ".body")):
        if os.path.isfile(path):
            return path
    return ""


def build_sitemap_urls(root: str) -> list:
    """
    Адреса из sitemap.xml самой сборки — только если это список страниц, а не
    индекс: дочерние файлы индекса пришлось бы качать из сети.
    """
    path = build_file(root, "sitemap.xml")
    if not path:
        return []
    try:
        with open(path, "rb") as fh:
            head = fh.read(4096).decode("utf-8", "replace")
    except OSError:
        return []
    if "<urlset" not in head or "<sitemapindex" in head:
        return []
    sm = doctor.read_sitemaps([path])
    return [] if sm["errors"] else list(sm["urls"] or ())


def _guess_robots(root: str) -> str:
    # Тот же поиск, что в `check`: и `robots.txt.body` маршрута Next.js.
    for folder in (root, os.path.dirname(os.path.abspath(root))):
        found = build_file(folder, "robots.txt")
        if found:
            return found
    return ""


def common_patterns(results: list, min_projects: int = 2) -> list:
    """
    Что ломается одинаково в разных проектах.

    Смысл именно в доле страниц, а не в абсолютном числе: сто находок
    на проекте из трёх тысяч страниц и десять на проекте из двадцати —
    это одна и та же болезнь разной громкости. Сортировка идёт по числу
    затронутых проектов, потом по средней доле.
    """
    per_code = defaultdict(dict)
    site_level = set()
    for r in results:
        if r["error"] or not r["pages"]:
            continue
        page_urls = set(r.get("page_urls") or ())
        touched = defaultdict(set)
        levels = {}
        for level, url, code, _ in r["issues"]:
            touched[code].add(url)
            levels.setdefault(code, level)
            # Находка вроде «в robots.txt закрыт краулер» относится к сайту,
            # а не к странице. Считать её «долей затронутых страниц» —
            # бессмыслица: получится 1/16 вместо «есть».
            if url not in page_urls:
                site_level.add(code)
        for code, urls in touched.items():
            per_code[code][r["name"]] = {
                "pages": len(urls),
                "share": round(len(urls) / r["pages"], 3),
                "level": levels[code],
            }

    out = []
    for code, by_project in per_code.items():
        if len(by_project) < min_projects:
            continue
        shares = [v["share"] for v in by_project.values()]
        # Код, сработавший почти на всех страницах всех проектов, — это почти
        # всегда не общая беда, а порог, не настроенный под ваш контент.
        # Молчать об этом нельзя: человек пойдёт «чинить» тысячи страниц.
        near_total = (len(by_project) >= 2
                      and min(shares) >= 0.9
                      and code in THRESHOLD_CODES)
        out.append({
            "code": code,
            "level": min((v["level"] for v in by_project.values()),
                         key=lambda lv: {"critical": 0, "warning": 1, "info": 2}.get(lv, 3)),
            "scope": "site" if code in site_level else "page",
            "threshold_suspect": near_total,
            "projects": sorted(by_project),
            "project_count": len(by_project),
            "avg_share": round(sum(shares) / len(shares), 3),
            "max_share": round(max(shares), 3),
            "detail": by_project,
        })
    order = {"critical": 0, "warning": 1, "info": 2}
    out.sort(key=lambda p: (p["scope"] != "page", -p["project_count"],
                            order.get(p["level"], 3), -p["avg_share"], p["code"]))
    return out


def unique_findings(results: list) -> list:
    """Обратная сторона: что встречается ровно в одном проекте — его личное."""
    seen = defaultdict(set)
    for r in results:
        if r["error"]:
            continue
        for _, _, code, _ in r["issues"]:
            seen[code].add(r["name"])
    out = []
    for r in results:
        if r["error"]:
            continue
        own = sorted({code for _, _, code, _ in r["issues"] if len(seen[code]) == 1})
        if own:
            out.append({"name": r["name"], "codes": own})
    return out
