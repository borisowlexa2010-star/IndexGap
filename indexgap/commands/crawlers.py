# -*- coding: utf-8 -*-
"""
`indexgap crawlers` как функция: визиты ботов из чужих выгрузок по индексам.

`run()` читает выгрузку (Cloudflare Logpush, Ahrefs Bot Analytics или
access-лог) и возвращает отчёт — те же ключи, что `crawlers --json-out`
пишет в файл (`format`, `files`, `spoofed`, `pages_from`, `indexes`,
`ai_never_crawled`, `issues` …). Файлов не пишет: JSON — `save()`, общие
строки CSV — `save_rows()`.
"""

from __future__ import annotations

import os

from ..core import SourceError, check_site_url, default_jobs, load_pages
from ..i18n import tr
from ..messages import Sink, say, to
from ._common import _serialize_issues, _write_json, as_list, stamp
from ._lazy import LazyModule
from ._result import Result, options

crawl_import = LazyModule("crawl_import", "crawl_import", globals())
doctor = LazyModule("doctor", "doctor", globals())


def run(import_format: str, files, *, root: str = "", site: str = "", sitemap=None,
        days: int = None, on_message: Sink = None) -> Result:
    """
    Визиты ботов по индексам — то же, что `indexgap crawlers`.

    `import_format` — "cloudflare", "ahrefs-bot" или "raw"; `files` — путь
    или список путей (можно .gz). Список страниц для `ai-never-crawled` —
    `sitemap` (путь, адрес или список) или каталог сборки `root` вместе с
    `site`. `days` — окно отчёта, по умолчанию 30. Сеть — только если
    sitemap передан адресом.
    """
    files, sitemap = as_list(files), as_list(sitemap)
    root = os.fspath(root or "")
    if days is None:
        days = crawl_import.DEFAULT_DAYS
    with to(on_message):
        return _run(options(run, locals()))


def _run(args) -> Result:
    from ..publish import indexable
    if args.days < 1:
        raise SourceError(tr("--days — число дней окна, от 1."))
    if args.root and not args.site:
        raise SourceError(tr("Каталог сборки задан, а адреса сайта нет: добавь --site "
                             "https://… — страницы сравниваются с выгрузкой по полным адресам."))
    data = crawl_import.read(args.import_format, args.files, site=args.site or "")
    pages, pages_from = None, ""
    if args.sitemap:
        sm = doctor.read_sitemaps(args.sitemap)
        if not sm["urls"] and sm["errors"]:
            raise SourceError(tr("sitemap не прочитан: {a0}", a0=sm["errors"][0]))
        pages, pages_from = sm["urls"], "sitemap"
    elif args.root:
        site = check_site_url(args.site)
        loaded, problems = load_pages(args.root, site, jobs=default_jobs())
        for problem in problems:
            say(f"  ! {problem}")
        if not loaded:
            raise SourceError(tr("В {a0} нет ни одной страницы (.html, .htm, .md, .markdown).",
                                 a0=args.root))
        pages, pages_from = [p.url for p in loaded if indexable(p)], "build"
    result = crawl_import.report(data["rows"], pages, days=args.days)
    payload = stamp({"format": data["format"], "files": data["files"],
               "spoofed": data["spoofed"], "pages_from": pages_from,
               **{k: v for k, v in result.items() if k != "issues"},
               "issues": _serialize_issues(result["issues"])})
    return Result(payload, context={"options": args, "data": data, "report": result,
                                    "pages_from": pages_from})


def save(result: Result, path: str) -> str:
    """Отчёт в JSON — то, что пишет `crawlers --json-out`. Чужой файл не затирается."""
    _write_json(path, dict(result))
    return path


def save_rows(result: Result, path: str) -> str:
    """Общие строки (date, bot, url, status, index, visits) в CSV — `crawlers --out`."""
    crawl_import.write_csv(result.context["data"]["rows"], path)
    return path
