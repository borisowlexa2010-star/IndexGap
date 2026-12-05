# -*- coding: utf-8 -*-
"""
`indexgap indexnow` как функция: setup — ключ и файл ключа, push — отправка.

`run()` возвращает, что сделано (`action`, адреса, ответы по батчам), а
`exit_code` — код возврата командной строки. В сеть ходит только с
`send=True` (отправка) или `fetch=True` / `online=True` (скачать sitemap по
адресу); без них — пробный прогон.
"""

from __future__ import annotations

import os
import sys

from ..core import SourceError, load_manifest, read_json_object, save_manifest, url_key
from ..i18n import tr
from ..messages import Sink, say, to
from ._common import (JSON_MARK, _config_key, _first_run_note, _load, _manifest_path,
                      _projects, _read_url_list, apply_project_defaults)
from ._lazy import LazyModule
from ._result import Result, options

engines = LazyModule("engines", "engines", globals())
indexnow = LazyModule("indexnow", "indexnow", globals())
keystore = LazyModule("keystore", "keys", globals())
publish = LazyModule("publish", "publish", globals())
yandex_webmaster = LazyModule("yandex_webmaster", "yandex_webmaster", globals())


def run(action: str, root: str = "", *, portfolio: str = "", config: str = "",
        site: str = "", key_dir: str = "", rotate: bool = False, key: str = "",
        changed: bool = False, urls: str = "", source: str = "sitemap",
        sitemap: str = "", since: str = "", first: bool = False, fetch: bool = False,
        online: bool = False, send: bool = False, manifest: str = None,
        key_location: str = None, out_dir: str = None, write_key: bool = False,
        offline: bool = False, yandex_recrawl: bool = False,
        on_message: Sink = None) -> Result:
    """
    IndexNow — то же, что `indexgap indexnow setup|push`.

    `action` — "setup" или "push". Отправляет только `send=True`; `online`
    включает чтения из сети команды (`fetch`). Возвращает `Result`: для setup
    — `projects` (ключ и файл ключа каждого), для push — адреса и ответы
    (`projects` или, с `source="manifest"`, `urls` и `outcome`).
    """
    if action not in ("setup", "push"):
        raise ValueError(f"action must be 'setup' or 'push', not {action!r}")
    if online:
        fetch = True
    root = os.fspath(root or "")
    with to(on_message):
        args = options(run, locals(), _data={"action": action})
        code = _run(args)
        return Result(args._data, exit_code=code, context={"options": args})


def _warn_open_criticals(urls: list) -> None:
    """
    Отправка при открытых критичных находках: поисковик придёт за сломанными
    страницами. Последний отчёт `check` лежит в текущем каталоге под своим
    именем по умолчанию — если он там есть, критичные находки называются.
    """
    path = "indexgap-check.json"
    if not urls or not os.path.isfile(path):
        return
    data = read_json_object(path)
    if data is None or JSON_MARK not in data:
        return
    sending = {url_key(u) for u in urls}
    bad = [i for i in data.get("issues") or [] if isinstance(i, dict)
           and i.get("level") == "critical" and url_key(i.get("url") or "") in sending]
    if bad:
        say(tr("  ! в последнем отчёте check ({a0}) у отправляемых страниц {a1} "
                 "критичных находок — сначала почини и пересобери, потом отправляй",
                 a0=path, a1=len(bad)))


def _print_batches(outcome: dict) -> None:
    """Строки ответа IndexNow по батчам — одни и те же у всех режимов push."""
    for row in outcome["results"]:
        line = tr("  батч {a0}: {a1}", a0=row.get("batch"), a1=row.get("status"))
        if row.get("error"):
            line += f" — {row['error']}"
        say(line)


def _print_sample(urls: list, limit: int, indent: str) -> None:
    """Первые адреса пробного прогона и счётчик остальных."""
    for url in urls[:limit]:
        say(f"{indent}{url}")
    if len(urls) > limit:
        say(tr("{a0}… и ещё {a1}", a0=indent, a1=len(urls) - limit))


def _push_manifest(args):
    """
    `indexnow push --source manifest`: изменившиеся страницы
    одного проекта по манифесту содержимого.
    """
    config_path = apply_project_defaults(args)
    pages = _load(args)
    given = args.key or _config_key(config_path) or keystore.get(publish.KEY_ENV)
    if not given:
        raise SourceError(tr("Нет ключа IndexNow: передай --key, запиши его в indexgap.json "
                             "(`indexgap indexnow setup`) или сохрани один раз — "
                             "`indexgap integrations set {a0}` (или переменная окружения "
                             "{a0}).", a0=publish.KEY_ENV))
    key = publish.check_key(given)
    manifest_path = _manifest_path(args, config_path)
    first_run = not os.path.isfile(manifest_path)
    if first_run and args.send and not args.first:
        raise SourceError(tr(
            "Манифеста {a0} нет, поэтому новыми считаются все страницы, и --send "
            "отправил бы сайт целиком.\n    Если это и есть первая отправка — добавь "
            "--first. Если манифест потерялся (чистая сборка в CI) — верни его: "
            "повторно слать весь сайт при каждом деплое нельзя.", a0=manifest_path))
    yandex = getattr(args, "yandex_recrawl", False)
    if yandex and args.send and not yandex_webmaster.token():
        # До IndexNow: иначе половина отправки ушла бы, а вторая упала на ключе.
        raise SourceError(tr("--yandex-recrawl --send: нужен OAuth-токен Яндекс Вебмастера "
                             "в переменной окружения {a0}.", a0=yandex_webmaster.token_env()))
    if first_run:
        _first_run_note(manifest_path)
    manifest = load_manifest(manifest_path)
    if manifest.pop("_broken", False):
        say(tr("  ! манифест повреждён и прочитан как пустой — очередь считается с нуля."))
        say(tr("    С --send это отправит ВЕСЬ сайт. Если это не то, что нужно, восстанови .indexgap-manifest.json из истории."))
    diff = publish.diff_changed(pages, manifest)

    urls = diff["new"] + diff["changed"]
    args._data.update(source="manifest", site=args.site, send=bool(args.send),
                      new=diff["new"], changed=diff["changed"],
                      unchanged=len(diff["unchanged"]), removed=diff["removed"],
                      urls=urls, outcome=None)
    say(tr("Новых: {a0}   Изменённых: {a1}   Без изменений: {a2}   Пропало: {a3}", a0=len(diff['new']), a1=len(diff['changed']), a2=len(diff['unchanged']), a3=len(diff['removed'])))
    _warn_open_criticals(urls)
    if not urls:
        say(tr("Отправлять нечего."))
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
    say(tr("Получат уведомление ({a0}): {a1}", a0=registry['source'], a1=names))
    for note in engines.describe_coverage(list(registry["participants"])):
        say(tr("  не получат → {a0}", a0=note))

    if args.write_key:
        target = args.key_dir or args.out_dir
        if not target:
            say(tr("  ! --write-key без --key-dir: файл ключа должен лежать в КОРНЕ САЙТА, а не рядом с исходниками."),
                  file=sys.stderr)
            say(tr("    Укажи каталог публикации: --key-dir ./public"), file=sys.stderr)
            return 1
        path = publish.write_key_file(target, key)
        say(tr("Файл ключа: {a0}", a0=path))
        say(tr("  он должен открываться как {a0}/{a1}.txt", a0=args.site.rstrip('/'), a1=key))

    outcome = publish.submit_indexnow(urls, args.site, key,
                                      key_location=args.key_location,
                                      dry_run=not args.send)
    args._data["outcome"] = outcome
    _print_batches(outcome)

    if not args.send:
        _print_sample(urls, 20, "  ")
        if yandex:
            say(tr("Яндекс Вебмастер, переобход: {a0} URL встали бы в очередь. Бесплатно; "
                     "сколько примет — решит суточная квота сайта, её прочитаю из API при "
                     "--send (токен — {a1}).", a0=len(urls), a1=yandex_webmaster.token_env()))
        say(tr("Это пробный прогон: {a0} URL готовы к отправке. Чтобы отправить — добавь --send.", a0=len(urls)))
        say(tr("  Порядок: сначала деплой — и проверь, что изменённая страница и файл "
                 "ключа уже открываются на сайте, — потом --send. Отправленное "
                 "отмечается, и после раннего --send поисковик обойдёт старую версию."))
        return 0

    accepted = outcome["accepted"]
    if accepted:
        save_manifest(manifest_path,
                      publish.mark_notified(manifest, pages, accepted))
    if yandex and not _yandex_recrawl(urls, args.site, args):
        return 1
    if len(accepted) == len(urls):
        say(tr("Принято, ключ ещё проверяется (202). Очередь очищена.")
              if outcome.get("pending") else tr("Отправлено, очередь очищена."))
        return 0
    say(tr("Принято {a0} из {a1}. Принятые отмечены и повторно не поедут; остальные останутся в очереди.", a0=len(accepted), a1=len(urls)))
    return 1


def _yandex_recrawl(urls: list, site: str, args) -> bool:
    """
    Очередь переобхода Яндекс Вебмастера после IndexNow. Возвращает False,
    если что-то не ушло из-за ошибки (не из-за квоты: остаток квоты — норма).
    """
    result = yandex_webmaster.submit(urls, site, dry_run=False)
    args._data["yandex"] = result
    quota = result.get("quota") or {}
    if quota:
        say(tr("Яндекс Вебмастер, переобход: суточная квота {a0}, осталось {a1}",
                 a0=quota.get("daily_quota"), a1=quota.get("quota_remainder")))
    for row in result["results"]:
        if row.get("error"):
            say(f"  ! {row['url']}: {row['error']}")
    say(tr("  в очередь переобхода: {a0} из {a1}", a0=len(result["sent"]), a1=len(urls)))
    if result.get("stopped"):
        say(tr("  ! остановился: {a0}", a0=result["stopped"]))
        return False
    if result["left"]:
        say(tr("  не поместились в квоту: {a0} — Яндекс узнает о них через IndexNow, "
                 "в очередь Вебмастера они не встанут повторно", a0=len(result["left"])))
    return True


def _setup_one(project: dict, args) -> int:
    name = project["name"]
    done = {"name": name, "site": project.get("site") or "", "status": "no_config"}
    args._data["projects"].append(done)
    if not project["config"]:
        say(tr("  - {a0}: indexgap.json не найден — запусти в проекте `indexgap init`, "
                 "потом setup", a0=name))
        return 1
    single = not args.portfolio
    result = indexnow.setup(project["config"], key_dir=args.key_dir if single else "",
                            rotate=args.rotate, sitemap=args.sitemap if single else "")
    done.update(result)
    if result["status"] == "no_dir":
        say(tr("  - {a0}: не знаю, где корень публикации (нет public/ или static/ рядом с "
                 "indexgap.json) — укажи --key-dir или \"indexnow\": {{\"key_dir\": …}}",
                 a0=name))
        return 1
    words = {
        "created": tr("ключ создан"),
        "kept": tr("уже настроен, не тронут"),
        "repaired": tr("файл ключа восстановлен"),
        "rotated": tr("выдан новый ключ"),
    }
    say(f"  + {name}: {words[result['status']]}")
    say(tr("      ключ: {a0}", a0=result["key"]))
    say(tr("      файл: {a0}", a0=result["key_file"]))
    if project.get("site"):
        say(tr("      после деплоя должен открываться: {a0}/{a1}.txt",
                 a0=project["site"].rstrip("/"), a1=result["key"]))
    return 0


def _print_push(result: dict, send: bool) -> int:
    since = result.get("since") or ""
    origin = {"log": tr("из журнала"), "flag": tr("из --since")}.get(result.get("since_from"), "")
    head = tr("{a0}: изменившихся адресов {a1}", a0=result["name"], a1=len(result["urls"]))
    if since:
        head += tr(" (с {a0}, {a1})", a0=since, a1=origin or "--since")
    say(head)
    for note in result.get("notes") or ():
        say(f"  · {note}")
    outcome = result.get("outcome")
    if not outcome:
        return 0
    _print_batches(outcome)
    if not send:
        _print_sample(result["urls"], 10, "    ")
        return 0
    accepted = len(outcome["accepted"])
    say(tr("  принято {a0} из {a1}; ответ записан в {a2}", a0=accepted,
             a1=len(result["urls"]), a2=result["log"]))
    return 0 if accepted == len(result["urls"]) else 1


def _run(args) -> int:
    """`indexnow setup|push`; `push --source manifest` — по манифесту содержимого."""
    if args.action == "push" and args.source == "manifest":
        if args.portfolio or args.urls:
            raise SourceError(tr("--source manifest — изменившиеся страницы одного проекта "
                                 "по манифесту; --portfolio и --urls с ним не сочетаются."))
        return _push_manifest(args)
    if args.action == "setup":
        if args.portfolio and args.key_dir:
            raise SourceError(tr("--key-dir у каждого проекта свой: с --portfolio он берётся из "
                                 "\"indexnow\".key_dir в indexgap.json проекта или из public/ "
                                 "и static/ рядом с ним."))
        projects = _projects(args)
        args._data["projects"] = []
        say(tr("IndexNow: ключ, файл ключа и запись в indexgap.json. Сеть не трогается."))
        failed = sum(_setup_one(p, args) for p in projects)
        say(tr("\nДальше: задеплой (файл ключа должен открываться на сайте), затем\n"
                 "  indexgap indexnow push --changed            — пробный прогон\n"
                 "  indexgap indexnow push --changed --send     — отправка"))
        return 1 if failed else 0

    if not args.changed and not args.urls:
        raise SourceError(tr("Что отправлять? --changed — изменившиеся адреса (по lastmod "
                             "sitemap или git diff), --urls файл — готовый список."))
    explicit = _read_url_list(args.urls) if args.urls else None
    projects = _projects(args)
    if explicit is not None and len(projects) > 1:
        raise SourceError(tr("--urls — список одного сайта; с --portfolio используй --changed."))
    code, total = 0, 0
    args._data.update(source=args.source, send=bool(args.send), projects=[])
    for project in projects:
        try:
            result = indexnow.push(project, send=args.send, source=args.source,
                                   since=args.since, first=args.first, fetch=args.fetch,
                                   urls=explicit)
        except SourceError as exc:
            if not args.portfolio:
                raise
            say(f"! {exc}")
            args._data["projects"].append({"name": project.get("name"), "error": str(exc)})
            code = 1
            continue
        total += len(result["urls"])
        args._data["projects"].append(result)
        code = max(code, _print_push(result, args.send))
    args._data["total"] = total
    if not args.send:
        say(tr("\nЭто пробный прогон: {a0} URL готовы к отправке на {a1}. Чтобы отправить — "
                 "добавь --send. Сначала деплой, потом --send.",
                 a0=total, a1=publish.INDEXNOW_ENDPOINT))
    return code
