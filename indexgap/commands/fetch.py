# -*- coding: utf-8 -*-
"""
`indexgap fetch` как функция: живой сайт → каталог для `check`.

`run()` скачивает страницы по sitemap (и, с `crawl`, по ссылкам) в
`out_dir`, пишет туда манифест `fetch.json` и возвращает его — те же
ключи, что в файле. Ходит в сеть: это единственная задача команды.
"""

from __future__ import annotations

import os

from ..i18n import tr
from ..messages import Sink, say, to
from ._common import as_list
from ._lazy import LazyModule
from ._result import Result, options

fetch_mod = LazyModule("fetch_mod", "fetch", globals())


def run(site: str, out_dir: str, *, sitemap=None, limit: int = None, all: bool = False,
        delay: float = 0.5, jobs: int = 4, crawl: bool = False, render: bool = False,
        browser: str = None, browser_no_sandbox: bool = False,
        on_message: Sink = None) -> Result:
    """
    Скачать живой сайт — то же, что `indexgap fetch SITE --out-dir DIR`.

    `out_dir` — новый или пустой каталог. `sitemap` — адрес или список
    адресов sitemap (по умолчанию из robots.txt, иначе /sitemap.xml);
    `limit` — потолок страниц, `all=True` — без потолка; `crawl` — идти и
    по ссылкам; `render` — сохранять DOM из установленного Chrome.
    `exit_code` — 1, если не сохранено ни одной страницы.
    """
    sitemap = as_list(sitemap)
    out_dir = os.fspath(out_dir)
    with to(on_message):
        return _run(options(run, locals()))


def _run(args) -> Result:
    def progress(done, total):
        say(tr("  скачано {a0} из {a1}…", a0=done, a1=total), flush=True)

    manifest = fetch_mod.run(args.site, args.out_dir, sitemaps=args.sitemap, limit=args.limit,
                             all_pages=args.all, delay=args.delay, jobs=args.jobs,
                             progress=progress, follow=args.crawl, render_pages=args.render,
                             browser=args.browser, no_sandbox=args.browser_no_sandbox)
    saved = any(r["file"] for r in manifest["pages"])
    return Result(manifest, exit_code=0 if saved else 1, context={"options": args})
