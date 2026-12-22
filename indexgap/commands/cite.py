# -*- coding: utf-8 -*-
"""
`indexgap cite` как функция: замер цитируемости в ИИ-поиске.

Единственная команда пакета, которой нужны ключи и деньги. Поэтому она по
умолчанию ничего не отправляет: без `send=True` — пробный прогон, который
показывает, кого и о чём спросит и сколько это будет стоить вызовов.

`run()` возвращает то, что команда пишет в JSON (`out`): замер через API,
разбор готовых ответов (`import_answers`), Brave `site:` — или сравнение
(`against` с `baseline`), пробный прогон (`send: False`) и проверку
Common Crawl. Строки, которые печатает командная строка, уходят в
приёмник `indexgap.messages`.
"""

from __future__ import annotations

import os
import re
import sys
from collections import Counter
from urllib.parse import urlsplit

from ..core import SourceError, check_site_url, read_json_object, write_file
from ..i18n import tr
from ..messages import Sink, say, to
from ._common import (_default_brand, _project_config, _read_rows, _serialize_issues,
                      _write_json, apply_project_defaults, as_list, check_json_path, stamp)
from ._lazy import LazyModule
from ._result import Result, options

brave = LazyModule("brave", "brave", globals())
cite = LazyModule("cite", "cite", globals())
entity = LazyModule("entity", "entity", globals())
generate = LazyModule("generate", "generate", globals())
prompts_mod = LazyModule("prompts_mod", "prompts", globals())


def run(*, domain: str = "", site: str = "", brand: str = "", prompts: str = "",
        prompt=None, dataset: str = "", keyword: str = "keyword", limit: int = 10,
        provider=None, runs: int = 3, send: bool = False, out: str = "indexgap-cite.json",
        baseline: str = "", against: str = "", import_answers=None, facts: bool = False,
        root: str = "", targets: str = "", brave_site: str = "", common_crawl: str = None,
        fetch: bool = False, online: bool = False, on_message: Sink = None) -> Result:
    """
    Замер цитируемости — то же, что `indexgap cite`.

    Без `send` ничего не отправляется (пробный прогон: `send` — False в
    ответе). `prompt`, `provider` и `import_answers` — строка или список.
    `import_answers` — разбор готовых ответов (нужны `prompts` = prompts.csv
    и `brand`): пишет `out` и отчёт .md рядом, ключи не нужны. Сеть — только
    с `send`, `fetch` (`online=True` — то же, что `fetch`) или
    `common_crawl`. `exit_code` — 2, если нужного ключа нет.
    """
    if online:
        fetch = True
    prompt, provider = as_list(prompt), as_list(provider)
    import_answers = as_list(import_answers)
    with to(on_message):
        return _run(options(run, locals()))


def _run(args) -> Result:
    # Прогонов меньше одного не бывает: раньше `--runs -3` печаталось и
    # сохранялось как есть, хотя спрашивали по разу, а `--limit 0` всё равно
    # брал один вопрос.
    if args.runs < 1:
        raise SourceError(tr("--runs — число прогонов на вопрос, не меньше 1"))
    if args.limit < 1:
        raise SourceError(tr("--limit — сколько вопросов взять из семантики, не меньше 1"))
    project = apply_project_defaults(args)
    if args.import_answers:
        return _cite_import(args)
    if getattr(args, "against", "") and getattr(args, "baseline", "") and \
            _scored(args.against) + _scored(args.baseline):
        return _cite_against(args)
    if getattr(args, "brave_site", ""):
        return _cite_brave_site(args)
    if getattr(args, "common_crawl", None) is not None:
        return _cite_common_crawl(args)
    if getattr(args, "facts", False) or (getattr(args, "targets", "")
                                         and "brave" not in (args.provider or ())):
        raise SourceError(tr("--facts и --targets работают с ответами: добавь "
                             "--import-answers answers/ (или --import-answers cite.json)"))
    baseline = cite.load_result(args.baseline) if getattr(args, "baseline", "") else None
    if getattr(args, "against", ""):
        if baseline is None:
            raise SourceError(tr("--against сравнивает с прошлым замером: добавь --baseline old.json"))
        diff = cite.compare(cite.load_result(args.against), baseline)
        _print_cite_compare(diff)
        return Result(diff)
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
            say(tr("Вопросы взяты из семантики: {a0} шт.", a0=len(prompts)))
    else:
        prompts = []
    if not prompts:
        raise SourceError(
            tr("Не заданы вопросы. Цитируют в ответе на вопрос пользователя, "
               "а не на запрос о компании, поэтому вопросы нужны настоящие.\n"
               "    --prompts questions.txt, или --prompt \"…\" несколько раз,\n"
               "    или --dataset keywords.csv, чтобы взять их из семантики."))

    # Brave — поисковая выдача, а не ИИ: спрашивается только по имени
    # (`--provider brave`), а не «всеми, у кого есть ключ».
    serp = "brave" in (args.provider or ())
    every = "all" in (args.provider or ())
    if every:
        # `--provider all` — все ИИ-провайдеры, у кого есть ключ; остальные
        # пропускаются одной строкой, а не ошибкой. Brave сюда не входит: это
        # выдача, а не ответ ИИ, и спрашивается только по имени.
        chosen = sorted(cite.PROVIDERS)
    else:
        chosen = [p for p in (args.provider or cite.available()) if p != "brave"]
    unknown = [p for p in chosen if p not in cite.PROVIDERS]
    if unknown:
        raise SourceError(tr("Неизвестный провайдер: {a0}. Доступны: {a1}",
                             a0=", ".join(unknown),
                             a1=", ".join(sorted(cite.PROVIDERS))))
    ready = [p for p in chosen if p in cite.available()]
    if every and ready:
        note = cite.skipped_note(chosen)
        if note:
            say(note)
    if not ready and (chosen or not serp):
        say(tr("Ни одного ключа не найдено. Нужен хотя бы один:"), file=sys.stderr)
        for line in cite.missing_keys(chosen):
            say(f"  {line}", file=sys.stderr)
        say(tr("\n  Это единственная часть пакета, которой нужны ключи "
                 "и деньги. Всё остальное работает без них."), file=sys.stderr)
        say(tr("  Что подключено и где взять ключ: indexgap integrations"), file=sys.stderr)
        if not serp:
            return Result({}, exit_code=2)
    if serp and not brave.key():
        say(tr("Нет ключа Brave Search API: задай {a0}", a0=brave.ENV[0]), file=sys.stderr)
        return Result({}, exit_code=2)

    calls = len(prompts) * len(ready) * max(1, args.runs)
    say(tr("Домен: {a0}", a0=domain))
    if ready:
        say(tr("Спросим: {a0}", a0=", ".join(cite.PROVIDERS[p]["title"] for p in ready)))
        say(tr("Вопросов: {a0}   Прогонов на вопрос: {a1}   Всего вызовов: {a2}",
                 a0=len(prompts), a1=args.runs, a2=calls))
        for note in cite.notes_for(ready):
            say(f"  ! {note}")
    if serp:
        meta = brave.info()
        say(tr("Brave Search API: запросов {a0} (по одному на вопрос, топ-{a1}), около "
                 "${a2:.3f} — {a3} $ за 1000 запросов, {a4} $ бесплатных кредитов в месяц "
                 "(цена на {a5})", a0=len(prompts), a1=meta["max_count"],
                 a2=brave.cost(len(prompts)), a3=meta["price_usd_per_1000"],
                 a4=meta["monthly_credit_usd"], a5=meta["date"]))
        say(tr("  ! Brave — поисковая выдача, а не ответ ИИ: в отчёте «позиция в Brave», "
                 "отдельно от цитирований и рекомендаций."))

    # Путь проверяется до платных вызовов: раньше деньги тратились, а потом
    # результат выбрасывался, потому что файл «уже существует».
    if args.send:
        check_json_path(os.path.splitext(args.out)[0] + ".json")
    if not args.send:
        say(tr("\nЭто пробный прогон: ничего не отправлено. Чтобы спросить "
                 "по-настоящему — добавь --send. Вызовы платные, счёт придёт "
                 "на твои ключи."))
        for prompt in prompts[:10]:
            say(f"  · {prompt}")
        if len(prompts) > 10:
            say(tr("  … и ещё {a0}", a0=len(prompts) - 10))
        return Result({"domain": domain, "providers": ready, "brave": serp, "prompts": prompts,
                       "runs": args.runs, "calls": calls, "send": False})

    done = {"n": 0}
    total = calls + (len(prompts) if serp else 0)

    def step(prompt, provider):
        done["n"] += 1
        say(f"  {done['n']}/{total}  {provider}", end="\r", flush=True)

    brand_cfg = _cite_brand(args, domain)
    if ready:
        result = cite.measure(prompts, domain, brand_cfg["brand"] if args.brand else "",
                              ready, args.runs,
                              cfg=(_project_config(project) or {}).get("cite"),
                              on_step=step)
    else:
        result = {"results": [], "errors": [], "domain": brand_cfg["domain"],
                  "brand": args.brand, "providers": [], "runs": args.runs,
                  "collected_via": "api", "answers": [], "notes": []}
    serp_result = brave.measure(prompts, brand_cfg, on_step=step) if serp else None
    say(" " * 40, end="\r")

    if ready:
        _print_cite_measure(result)
        from .. import aeo_hosts
        result["host_types"] = aeo_hosts.breakdown(
            [[cite._host(u) for u in a.get("urls") or ()] for a in result["answers"]], brand_cfg)
        say("")
        for line in aeo_hosts.lines(result["host_types"], "api"):
            say(line)
    if serp_result is not None:
        result["brave"] = serp_result
        say("")
        for line in brave.report_lines(serp_result):
            say(line)
        if args.targets:
            from .. import aeo_facts
            rows = aeo_facts.build_targets({"answers": brave.target_answers(serp_result)},
                                           brand_cfg,
                                           fetch=aeo_facts.fetch_page if args.fetch else None)
            for row in rows:
                row["source"] = "brave"
            aeo_facts.write_targets(rows, args.targets)
            serp_result["targets"] = {"path": args.targets, "count": len(rows)}
            say(tr("Цели: {a0} страниц → {a1}", a0=len(rows), a1=args.targets))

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
    say(tr("\nДанные: {a0}", a0=path))
    return Result(stamp(result))


def _cite_brand(args, domain: str) -> dict:
    """
    Бренд для замера: brand.json (с конкурентами) или просто имя. Домен
    из --domain дополняет brand.json, где его нет.
    """
    value = (args.brand or "").strip()
    own = prompts_mod.host(re.sub(r"^[a-z][a-z0-9+.-]*://", "", domain or "", flags=re.I))
    if value and (value.lower().endswith(".json") or os.path.isfile(value)):
        brand_cfg = prompts_mod.load_brand(value)
    else:
        brand_cfg = prompts_mod.normalize_brand({"brand": value or own or "-"}, "--brand")
    if own and not brand_cfg.get("domain"):
        brand_cfg["domain"] = own
    return brand_cfg


def _print_cite_measure(result: dict) -> None:
    """Сводная таблица по провайдерам и вопросы, где не процитировали ни разу."""
    table = result.get("summary_table") or cite.summary_table(result)
    say(tr("\nДоля прогонов, где домен попал в источники:"))
    say(f"  {tr('провайдер'):<18} {tr('способ'):<10} {tr('вопросов'):>9} "
          f"{tr('цитируют'):>14} {tr('называют'):>14} {tr('ошибок'):>7}")
    for row in table:
        title = cite.PROVIDERS.get(row["provider"], {}).get("title", row["provider"])
        cited = f"{row['cited']}/{row['runs']} ({row['cited_share']:.0%})"
        named = f"{row['brand_mentions']}/{row['runs']} ({row['mention_share']:.0%})"
        say(f"  {title:<18} {row['collected_via']:<10} {row['prompts']:>9} {cited:>14} "
              f"{named:>14} {row['failed']:>7}")

    weak = [r for r in result["results"] if r["cited"] == 0]
    if weak:
        say(tr("\nВопросы, где не процитировали ни разу: {a0} из {a1}",
                 a0=len(weak), a1=len(result["results"])))
        for row in weak[:8]:
            rivals = ", ".join(h for h, _ in row["top_competitors"][:3])
            say(f"  · [{row['provider']}] {row['prompt'][:60]}")
            if rivals:
                say(tr("      вместо вас: {a0}", a0=rivals))
    for line in result["errors"][:5]:
        say(f"  ! {line}")


def _cite_brave_site(args) -> Result:
    """`cite --brave-site домен`: сколько страниц сайта Brave отдаёт по site:."""
    domain = prompts_mod.host(args.brave_site)
    if not domain:
        raise SourceError(tr("--brave-site: нужен домен, например example.com"))
    meta = brave.info()
    limit = int(meta["max_offset"]) + 1
    say(tr("Brave, site:{a0}: до {a1} запросов по {a2} результатов, не больше ${a3:.3f} "
             "({a4} $ за 1000 запросов, цена на {a5})", a0=domain, a1=limit,
             a2=meta["max_count"], a3=brave.cost(limit), a4=meta["price_usd_per_1000"],
             a5=meta["date"]))
    if not brave.key():
        say(tr("Нет ключа Brave Search API: задай {a0}", a0=brave.ENV[0]), file=sys.stderr)
        return Result({}, exit_code=2)
    path = os.path.splitext(args.out)[0] + ".json"
    if not args.send:
        say(tr("\nЭто пробный прогон: ничего не отправлено. Чтобы спросить "
                 "по-настоящему — добавь --send. Вызовы платные, счёт придёт "
                 "на твои ключи."))
        return Result({"domain": domain, "send": False})
    check_json_path(path)
    found = brave.site(domain)
    for line in brave.site_lines(found):
        say(line)
    data = {"results": [], "domain": domain, "brave_site": found}
    _write_json(path, data)
    say(tr("\nДанные: {a0}", a0=path))
    return Result(stamp(data))


def _cite_common_crawl(args) -> Result:
    """`cite --common-crawl`: есть ли домен в последнем индексе Common Crawl."""
    value = args.common_crawl or getattr(args, "domain", "") or getattr(args, "site", "") or ""
    domain = prompts_mod.host(value)
    if not domain:
        raise SourceError(tr("--common-crawl: нужен домен — --common-crawl example.com, "
                             "--domain или site в indexgap.json"))
    from ..aeo_facts import fetch_page
    data = entity.load()
    say(tr("Common Crawl: {a0} — бесплатные запросы к {a1} (список обходов и последний "
             "индекс), без ключа", a0=domain, a1=urlsplit(data["common_crawl"]["collinfo"]).netloc))
    found = entity.common_crawl(domain, fetch_page, data)
    if found["index"]:
        say(tr("  индекс: {a0}", a0=found["index"]))
    if found["status"] == "found":
        say(tr("  есть: {a0} снимков в выборке, например {a1}",
                 a0=len(found["captures"]), a1=found["captures"][0]["url"]))
    elif found["status"] == "?":
        say(tr("  не проверено: {a0} — это не «нет в индексе», повтори позже "
                 "(сервер индекса строго ограничивает частоту запросов)", a0=found["why"]))
    issues = entity.common_crawl_issues(found)
    for level, where, code, message in issues:
        say(f"  {level:<8} {code:<22} {where}  {message}")
    return Result({"domain": domain, "common_crawl": found,
                   "issues": _serialize_issues(issues)})


def _scored_data(path: str):
    """Разбор `cite --import-answers` из файла — или None, если это замер через API."""
    from ..aeo_score import SCHEMA
    data = read_json_object(path)
    return data if data is not None and data.get("schema") == SCHEMA else None


def _scored(path: str) -> int:
    """1, если это разбор `cite --import-answers`, а не замер через API."""
    return int(_scored_data(path) is not None)


def _load_scored(path: str) -> dict:
    data = _scored_data(path)
    if data is None:
        raise SourceError(tr("{a0}: это не разбор `indexgap cite --import-answers`. Разбор ответов "
                             "сравнивается только с разбором, а замер через API — с замером.",
                             a0=path))
    return data


def _cite_against(args) -> Result:
    from .. import aeo_score
    diff = aeo_score.compare(_load_scored(args.against), _load_scored(args.baseline))
    _print_scored_compare(diff)
    return Result(diff)


def _print_scored_compare(diff: dict) -> None:
    names = {"recommended": tr("рекомендуют"), "mention": tr("называют"),
             "own_citation": tr("цитируют ваш сайт")}
    say(tr("\nС прошлого разбора (тот же prompts.csv, тот же способ сбора):"))
    if not diff["rows"]:
        say(tr("  сравнивать нечего: в одном из разборов нет заполненных цифр"))
    for row in diff["rows"]:
        (a, n1), (b, n2) = row["before"], row["after"]
        mark = (tr("заметно (p={a0:.2f})", a0=row["p"]) if row["notable"]
                else tr("в пределах шума"))
        say(tr("  [{a0}] {a1:<20} {a2}/{a3} → {a4}/{a5}  ({a6:+.0%})  {a7}",
                 a0=row["collected_via"], a1=names.get(row["metric"], row["metric"]),
                 a2=a, a3=n1, a4=b, a5=n2, a6=row["delta"], a7=mark))


def _cite_import(args) -> Result:
    """
    Разбор готовых ответов: ничего не отправляется, ключи не нужны.

    Сеть трогается только с --fetch: для --targets, --facts на живом сайте
    и для проверки первого предложения своей процитированной страницы.
    """
    from .. import aeo_import, aeo_score, aeo_facts
    if not args.prompts or not args.prompts.lower().endswith(".csv"):
        raise SourceError(tr("Для разбора ответов нужен набор вопросов: --prompts prompts.csv "
                             "(id, prompt, words, type, persona, country, branded). Без него "
                             "не понять, какой ответ на какой вопрос."))
    if not args.brand and not _default_brand(args, required=False):
        raise SourceError(tr("Для разбора ответов нужен бренд: --brand brand.json (или имя)."))
    brand = prompts_mod.load_brand(args.brand)
    # Бренд именем домена не несёт: без него «цитируют ваш сайт» — ложный ноль.
    if (args.domain or args.site) and not brand.get("domain"):
        brand["domain"] = prompts_mod.host(args.domain or args.site)
    if not brand.get("domain"):
        say(tr("  ! домен бренда не задан, цитирование вашего сайта не посчитать: добавь "
               "--site https://… или domain в brand.json"))
    prompt_set = prompts_mod.read_prompts(args.prompts)
    for problem in prompt_set["problems"]:
        say(f"  ! {problem}")
    raw = []
    for path in args.import_answers:
        loaded = aeo_import.load(path)
        vias = Counter(a.get("collected_via") for a in loaded["answers"])
        say(tr("{a0}: {a1}, ответов {a2}", a0=path, a1=loaded["format"],
                 a2=len(loaded["answers"]))
              + (tr("; способ сбора: {a0}", a0=", ".join(
                  f"{via} {n}" for via, n in sorted(vias.items()))) if vias else ""))
        for name in loaded["skipped"]:
            say(tr("  ! {a0} лежит вне папки движка и пропущен: нужен answers/<engine>/<id>.md",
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
                say(f"  ! {line}")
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
    write_file(md, aeo_score.markdown(result))

    lines = aeo_score.report_lines(result)
    say("")
    for line in lines:
        say(line)
    if result["unmatched"]:
        say(tr("\nНе привязаны к вопросам ({a0}): {a1}", a0=len(result["unmatched"]),
                 a1=", ".join(result["unmatched"][:8])))
    for line in result["bad_loss"]:
        say(tr("  ! loss «{a0}» — не из списка {a1}", a0=line,
                 a1=", ".join(aeo_score.LOSS)))
    unfilled = sum(1 for r in result["answers"]
                   if not r.get("branded") and r.get("recommended") is None)
    if unfilled:
        say(tr("\nСписки recommended не заполнены у {a0} ответов: прочитай ответ и впиши "
                 "бренды, которые он рекомендует, по порядку ([] — никого), и loss, если вас "
                 "среди них нет. Повторный запуск их сохранит.", a0=unfilled))
    if result["findings"]:
        say(tr("\nНаходки:"))
        for f in result["findings"][:20]:
            say(f"  {f['level']:<8} {f['code']:<22} {f['url']}  {f['message'][:160]}")
    if result.get("facts"):
        say(tr("\nФакты: неверных {a0}, совпало {a1}, нечем проверить {a2}",
                 a0=len(result["facts"]["wrong"]), a1=result["facts"]["confirmed"],
                 a2=len(result["facts"]["unverifiable"])))
    if result.get("targets"):
        say(tr("Цели: {a0} страниц → {a1}", a0=result["targets"]["count"], a1=args.targets))
        if not args.fetch:
            say(tr("  страницы не скачивались: добавь --fetch, чтобы узнать, есть ли на них вы "
                     "и конкуренты"))
    if result.get("baseline"):
        _print_scored_compare(result["baseline"])
    say(tr("\nДанные: {a0}\nОтчёт: {a1}", a0=out, a1=md))
    if refusal is not None:
        raise refusal
    return Result(stamp(result))


def _print_cite_compare(diff: dict, limit: int = 10) -> None:
    """Сравнение с прошлым замером: заметное — отдельно от шума."""
    say(tr("\nС прошлого замера:"))
    if diff.get("domain_changed"):
        say(tr("  ! домен в замерах разный — сравнение почти ничего не значит"))
    if not diff["providers"]:
        say(tr("  общих пар «вопрос × провайдер» нет — сравнивать нечего"))
    for row in diff["providers"]:
        (a, n1), (b, n2) = row["before"], row["after"]
        mark = (tr("заметно (p={a0:.2f})", a0=row["p"]) if row["notable"]
                else tr("в пределах шума"))
        title = cite.PROVIDERS.get(row["provider"], {}).get("title", row["provider"])
        say(tr("  {a0:<18} {a1}/{a2} → {a3}/{a4}  ({a5:+.0%})  {a6}",
                 a0=title, a1=a, a2=n1, a3=b, a4=n2, a5=row["delta"], a6=mark))
        if row["competitors_new"]:
            say(tr("      новые среди источников: {a0}", a0=", ".join(row["competitors_new"][:5])))
        if row["competitors_gone"]:
            say(tr("      пропали из источников: {a0}", a0=", ".join(row["competitors_gone"][:5])))
    notable = [r for r in diff["rows"] if r["notable"]]
    if notable:
        say(tr("  Вопросы с заметным сдвигом:"))
        for r in sorted(notable, key=lambda r: -abs(r["delta"]))[:limit]:
            say(f"    {r['delta']:+.0%}  [{r['provider']}] {r['prompt'][:60]}")
    elif diff["rows"]:
        say(tr("  Ни по одному вопросу сдвиг не выходит за шум: прогонов на вопрос мало. "
                 "Больше --runs — меньше шума."))
    if diff["only_now"] or diff["only_before"]:
        say(tr("  Не сравнивались — есть только в одном замере: новых {a0}, убранных {a1}",
                 a0=len(diff["only_now"]), a1=len(diff["only_before"])))


