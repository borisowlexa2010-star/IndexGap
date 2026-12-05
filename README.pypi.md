# indexgap

**Lint your programmatic SEO pipeline — from keywords to indexed pages.**

You generated three thousand pages from a dataset. They're on disk, they're in
the sitemap, and there's no traffic. `indexgap` tells you where they were lost:
pages no link reaches, near-duplicates the search engine folds into one,
numbers the model invented that appear in no row of your data, a `lastmod`
that means nothing, two keywords that became two competing pages.

Pure Python 3.9+ standard library. No dependencies, no API keys, no paid
subscriptions. Nothing leaves your machine without an explicit flag.

## Install

```bash
pipx install indexgap        # or run it without installing: uvx indexgap
```

## Start here

```bash
cd ~/projects/my-site
indexgap init     # once: where the pages are, the site URL, the content type, the dataset
indexgap          # where the project stands and what to run next — no network, writes nothing
indexgap check    # the daily audit: text, structure, machine-readability, plus an HTML report
```

`indexgap --help` lists every command in groups — every day, indexing, AI
visibility, setup and one-off: `diff` before a deploy, `sitemap` and `indexnow`
for IndexNow, `doctor` and `engines` for the crawl-to-index funnel across
search engines, `cite` and `prompts` for whether AI search names, recommends
and cites you, `skills` and `mcp` for coding agents. Output is English by
default, Russian with `--lang ru`.

## Links

* [README on GitHub](https://github.com/borisowlexa2010-star/IndexGap#readme) ·
  [по-русски](https://github.com/borisowlexa2010-star/IndexGap/blob/main/README.ru.md)
* [The full guide](https://borisowlexa2010-star.github.io/IndexGap/guide.html)
* [Every command](https://borisowlexa2010-star.github.io/IndexGap/commands/index.html) ·
  [every check](https://borisowlexa2010-star.github.io/IndexGap/checks/index.html)
* [Changelog](https://github.com/borisowlexa2010-star/IndexGap/blob/main/CHANGELOG.md)

MIT.
