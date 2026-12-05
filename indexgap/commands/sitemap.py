# -*- coding: utf-8 -*-
"""
`indexgap sitemap` как функция: sitemap с шардингом и честным lastmod.

`run()` пишет sitemap и манифест (это и есть работа команды) и возвращает,
что записано: `included`, `excluded`, `files`, `removed`, `drafts`,
`too_long`, `shards`, путь манифеста и предупреждения о самом sitemap.
"""

from __future__ import annotations

import os
from urllib.parse import urlsplit

from ..core import SourceError, load_manifest, save_manifest, url_key
from ..i18n import tr
from ..messages import Sink, say, to
from ._common import (_first_run_note, _guess_robots, _load, _manifest_path,
                      apply_project_defaults)
from ._lazy import LazyModule
from ._result import Result, options

aeo = LazyModule("aeo", "aeo", globals())
diffs = LazyModule("diffs", "diff", globals())
publish = LazyModule("publish", "publish", globals())


def run(root: str = "", site: str = "", *, home: str = None, config: str = "",
        profile: str = "", out_dir: str = None, force: bool = False,
        manifest: str = None, public_prefix: str = "",
        on_message: Sink = None) -> Result:
    """
    Собрать sitemap — то же, что `indexgap sitemap`.

    Пишет sitemap в `out_dir` (по умолчанию — к страницам) и манифест
    содержимого. Возвращает `Result` со сводкой; `warnings` — строки о
    адресах, которые поисковик не обойдёт или получит не страницей.
    """
    root = os.fspath(root or "")
    with to(on_message):
        return _run(options(run, locals()))


def _run(args) -> Result:
    config_path = apply_project_defaults(args)
    pages = _load(args)
    manifest_path = _manifest_path(args, config_path)
    first_run = not os.path.isfile(manifest_path)
    manifest = load_manifest(manifest_path)
    if manifest.pop("_broken", False):
        say(tr("  ! манифест был повреждён и прочитан как пустой — у всех страниц будет сегодняшний lastmod"))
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
    data = {k: v for k, v in result.items() if k != "manifest"}
    data.update(site=args.site, manifest=manifest_path, first_run=first_run,
                previous_included=before,
                warnings=_blocked_warnings(args, pages) + _shape_warnings(args, pages))
    return Result(data, context={"options": args})


def _blocked_warnings(args, pages) -> list:
    """
    Страницы в sitemap, которые robots.txt сборки не пускает обходить.

    Из sitemap они не убираются: что неверно — правило или список, решает
    человек. Но молча записать то, что `check` назовёт критичным, нельзя.
    Как и в `check`, robots.txt сборки под подпутём (/repo/) не действует.
    """
    if urlsplit(args.site or "").path.strip("/"):
        return []
    robots_path = _guess_robots(args)
    if not robots_path:
        return []
    blocked = aeo.blocked_urls(pages, aeo.read_robots(robots_path))
    listed = sorted(p.url for p in pages if p.url in blocked and publish.indexable(p))
    if not listed:
        return []
    return [tr("  ! {a0} адрес(ов) в sitemap закрыты в {a1} (Disallow) — поисковик их "
               "не обойдёт: {a2}. Открой раздел или закрой страницы noindex.",
               a0=len(listed), a1=robots_path, a2=", ".join(listed[:3])
               + (" …" if len(listed) > 3 else ""))]


def _short_list(urls: list) -> str:
    return ", ".join(urls[:3]) + (" …" if len(urls) > 3 else "")


def _shape_warnings(args, pages) -> list:
    """
    Адреса sitemap, по которым хостинг ответит не страницей, и sitemap, о
    котором robots.txt не знает. Из sitemap ничего не убирается: что неверно —
    правило, canonical или список, решает человек.
    """
    out = []
    listed = [p for p in pages if publish.indexable(p)]
    rules, _found = diffs.read_redirects(args.root, urlsplit(args.site or "").netloc)
    if rules:
        keys = {p.key: p for p in pages}
        shadowed = sorted(p.url for p in listed if diffs._shadowed(rules, p, keys))
        if shadowed:
            out.append(tr("  ! {a0} адрес(ов) в sitemap перехватывает правило хостинга "
                          "(redirects в vercel.json, `301!`/`404!` в _redirects) раньше файла — "
                          "поисковик получит редирект или ошибку, а не страницу: {a1}",
                          a0=len(shadowed), a1=_short_list(shadowed)))
    forms = sorted(p.url for p in listed if p.__dict__.get("_canonical_form"))
    if forms:
        out.append(tr("  ! {a0} адрес(ов) в sitemap взяты из canonical в форме, которой раскладка "
                      "файлов не отдаёт (check: canonical-form) — хостинг ответит редиректом "
                      "или 404: {a1}. Поправь canonical", a0=len(forms), a1=_short_list(forms)))
    robots_path = _guess_robots(args)
    declared = aeo.read_robots(robots_path).get("sitemaps") or [] if robots_path else []
    if declared:
        mine = publish._shard_loc(args.site or "", args.public_prefix, "sitemap.xml")
        if url_key(mine) not in {url_key(publish.ascii_url(u)) for u in declared} | {
                url_key(u) for u in declared}:
            out.append(tr("  ! {a0} объявляет другой sitemap ({a1}), а записан {a2} — поисковик "
                          "будет читать объявленный. Пропиши в robots.txt `Sitemap: {a2}`",
                          a0=robots_path, a1=_short_list(declared), a2=mine))
    return out
