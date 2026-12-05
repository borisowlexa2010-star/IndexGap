# indexgap

[![tests](https://img.shields.io/github/actions/workflow/status/borisowlexa2010-star/IndexGap/tests.yml?branch=main&label=tests)](https://github.com/borisowlexa2010-star/IndexGap/actions/workflows/tests.yml)
[![pypi](https://img.shields.io/pypi/v/indexgap)](https://pypi.org/project/indexgap/)
[![python](https://img.shields.io/pypi/pyversions/indexgap)](https://pypi.org/project/indexgap/)
[![dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)](https://github.com/borisowlexa2010-star/IndexGap/blob/main/pyproject.toml)
[![license](https://img.shields.io/badge/license-MIT-green)](https://github.com/borisowlexa2010-star/IndexGap/blob/main/LICENSE)

**Lint your programmatic SEO pipeline — from keywords to indexed pages.**

> [Русская версия](README.ru.md) · [The full guide](https://borisowlexa2010-star.github.io/IndexGap/guide.html) · [Commands](https://borisowlexa2010-star.github.io/IndexGap/commands/index.html) · [Checks](https://borisowlexa2010-star.github.io/IndexGap/checks/index.html)

You generated three thousand pages from a dataset. They're on disk, they're in
the sitemap, and there's no traffic. `indexgap` tells you where they were lost.

Pure Python 3.9+ standard library. No dependencies, no API keys, no paid
subscriptions. Nothing leaves your machine without an explicit flag.

---

## Why this exists

Plenty of tools audit *a page*. A generated pipeline breaks differently —
systematically and quietly:

* a page is in the sitemap, but no internal link points to it, so the crawler
  never arrives;
* three hundred pages differ by five words, and the search engine keeps one;
* the model wrote "12 years in business" and "3,500 orders" — neither number
  exists in any row of your data, but it reads convincingly;
* `lastmod` equals the build date on every page, so it means nothing;
* two keywords with the same intent produced two competing pages.

None of this is visible page by page. Each one looks fine on its own.

## Install

```bash
pipx install indexgap
```

`pipx` keeps the tool in its own environment and still puts `indexgap` on your
PATH (`python3 -m pip install --user pipx` if you do not have it). `uvx indexgap …`
runs it without installing anything. From the `main` branch: `git clone` the
repository and `pipx install -e .` in it.

## See it work in 60 seconds

The repository carries a ten-page demo with one of each common failure planted
in it:

```bash
git clone https://github.com/borisowlexa2010-star/IndexGap && cd IndexGap/examples/demo-site
indexgap check . --site https://demo.example \
  --dataset cities.csv --sitemap sitemap.xml --robots robots.txt
```

It reports a price that is not in the data (`$1,900` where the row says
`$1,600`), two pages that are 89% the same text, a page no link leads to, a
page closed with `noindex`, a thin page, an AI search crawler blocked in
robots.txt — and a funnel of 10 generated, 9 indexable, 7 in the sitemap.

## Start here

Three commands, in this order:

```bash
cd ~/projects/my-site
indexgap init     # once: where the pages are, the site URL, the content type, the dataset
indexgap          # where the project stands and what to run next — no network, writes nothing
indexgap check    # the daily audit, with no paths or flags
```

`init` reads the project and records what makes it different in
`indexgap.json`. It installs skills into `.claude/skills/` so your coding agent
picks them up on its own, and adds the working files to `.gitignore`. Nothing
project-specific is ever copied between projects. **The IndexNow key in
particular is never carried over:** it is bound to one domain by a file at that
site's root; `indexgap init --key` mints a new one.

`indexgap` with no command (the same as `indexgap status`) prints what it
found: a one-line `check` summary, which steps already have data — the build's
`sitemap.xml`, console exports next to the config, markets, connected keys —
and up to three next commands to run. Follow its suggestions; each command's
`--help` (and its [docs page](https://borisowlexa2010-star.github.io/IndexGap/commands/index.html))
says the rest.

Defaults come from the project, so flags are rarely needed: `--sitemap` is the
build's `sitemap.xml`, and `--brand` is `"brand"` in `indexgap.json` or a
`brand.json` next to it.

No build? `indexgap fetch https://example.com --out-dir ./live` downloads the
pages in the sitemap, and `check ./live` reads them as if they were the build.

Output is English by default, Russian with `--lang ru` (or `INDEXGAP_LANG`, or
your system locale) — the HTML report, every finding, `--help` and the skills.

**Not a catalogue?** Pick the business type: `indexgap check --profile saas` (also
`ecommerce`, `local`, `media`, `marketplace`, `app`, `devtools`, `ymyl`) sorts the pages
into page types and names the ones such a business is expected to have and does not —
pricing, comparisons, integrations, docs and more. Other traffic surfaces (Discover,
Shopping, app stores, forums) are covered in
[where traffic comes from](https://borisowlexa2010-star.github.io/IndexGap/guide-traffic-gaps.html).

## Commands

`indexgap --help` lists them in the same groups. Each name links to its page.

**Every day**

| Command | What it does |
|---|---|
| [`status`](https://borisowlexa2010-star.github.io/IndexGap/commands/status.html) | where the project stands and what to run next; also `indexgap` alone |
| [`init`](https://borisowlexa2010-star.github.io/IndexGap/commands/init.html) | install into this project: the agent skills and a config |
| [`check`](https://borisowlexa2010-star.github.io/IndexGap/commands/check.html) | every local check — text, structure, machine-readability — plus the report |
| [`diff`](https://borisowlexa2010-star.github.io/IndexGap/commands/diff.html) | two builds before a deploy: what this deploy will break |
| [`brief`](https://borisowlexa2010-star.github.io/IndexGap/commands/brief.html) | the findings as work orders in `indexgap-briefs/` |
| [`sitemap`](https://borisowlexa2010-star.github.io/IndexGap/commands/sitemap.html) | a sitemap with sharding and an honest `lastmod` |
| [`notify`](https://borisowlexa2010-star.github.io/IndexGap/commands/notify.html) | tell IndexNow what actually changed |
| [`indexnow`](https://borisowlexa2010-star.github.io/IndexGap/commands/indexnow.html) | IndexNow keys and pushes for one project or a portfolio |

**Indexing**

| Command | What it does |
|---|---|
| [`doctor`](https://borisowlexa2010-star.github.io/IndexGap/commands/doctor.html) | the funnel: generated → sitemap → each engine's index, and AI bots in your logs |
| [`engines`](https://borisowlexa2010-star.github.io/IndexGap/commands/engines.html) | which indexes are green, amber or red, and what to do today; `--map` prints the markets table |
| [`markets`](https://borisowlexa2010-star.github.io/IndexGap/commands/markets.html) | which search engines and consoles your countries need |
| [`bing`](https://borisowlexa2010-star.github.io/IndexGap/commands/bing.html) | Bing Webmaster API: queries, pages and crawl errors to CSV |
| [`crawlers`](https://borisowlexa2010-star.github.io/IndexGap/commands/crawlers.html) | bot visits by index from Cloudflare Logpush, Ahrefs or an access log |
| [`ctr-gap`](https://borisowlexa2010-star.github.io/IndexGap/commands/ctr-gap.html) | snippets below your own CTR curve → `ctr_targets.csv`; `--positions` adds a rank-tracker export |
| [`timeline`](https://borisowlexa2010-star.github.io/IndexGap/commands/timeline.html) | which content worked, against when it was published and edited |
| [`maps`](https://borisowlexa2010-star.github.io/IndexGap/commands/maps.html) | which map listings your markets need, NAP, Business Profile performance; `--stats` reads Yandex Business, Apple Business Connect and 2GIS exports |

**AI visibility**

| Command | What it does |
|---|---|
| [`cite`](https://borisowlexa2010-star.github.io/IndexGap/commands/cite.html) | does AI name, recommend and cite you — from pasted answers or APIs with `--send` |
| [`prompts`](https://borisowlexa2010-star.github.io/IndexGap/commands/prompts.html) | lint a buyer prompt set and build a paste pack |
| [`analytics`](https://borisowlexa2010-star.github.io/IndexGap/commands/analytics.html) | a GA4 channel, a Metrica segment and a form field for AI visits |
| [`entity`](https://borisowlexa2010-star.github.io/IndexGap/commands/entity.html) | do Crunchbase, Wikidata, reviews and maps say the same facts; `--common-crawl` |
| [`listings`](https://borisowlexa2010-star.github.io/IndexGap/commands/listings.html) | a short checklist of directories worth a listing |

**Setup**

| Command | What it does |
|---|---|
| [`integrations`](https://borisowlexa2010-star.github.io/IndexGap/commands/integrations.html) | which keys are set, where to get the rest; `setup` stores them |
| [`skills`](https://borisowlexa2010-star.github.io/IndexGap/commands/skills.html) | the skills for any agent, no clone needed |
| [`mcp`](https://borisowlexa2010-star.github.io/IndexGap/commands/mcp.html) | the same commands as MCP tools over stdio |
| [`profiles`](https://borisowlexa2010-star.github.io/IndexGap/commands/profiles.html) | what the content-type presets change |

**One-off**

| Command | What it does |
|---|---|
| [`plan`](https://borisowlexa2010-star.github.io/IndexGap/commands/plan.html) | audit the keyword set before a single page is generated; `--positions` reads a rank-tracker export |
| [`fetch`](https://borisowlexa2010-star.github.io/IndexGap/commands/fetch.html) | no build? download the live site for `check` |
| [`portfolio`](https://borisowlexa2010-star.github.io/IndexGap/commands/portfolio.html) | every site you own, in one run |
| [`domain-check`](https://borisowlexa2010-star.github.io/IndexGap/commands/domain-check.html) | a domain's Wayback history before you buy it |

## In CI

A baseline lets a site with old findings turn on `--strict`: the build fails
only on findings that are new.

```bash
indexgap check --out indexgap-baseline.json      # once; commit the file
indexgap check --baseline indexgap-baseline.json --strict
```

On GitHub it is one step; the summary appears on the run page and the HTML
report is kept as an artifact. `old-root` also runs `diff` against the
previous build.

```yaml
- run: npm run build
- uses: borisowlexa2010-star/IndexGap@v2.1.0
  with:
    root: out
    site: https://example.com
    baseline: indexgap-baseline.json   # optional
```

As a [pre-commit](https://pre-commit.com) hook:

```yaml
- repo: https://github.com/borisowlexa2010-star/IndexGap
  rev: v2.1.0
  hooks:
    - id: indexgap-check
      args: [public, --site, https://example.com]
```

Exit codes: `0` — the run finished; `1` — `--strict` and there are critical
findings; `2` — the input is wrong; `130` — interrupted. Accepted findings,
the `diff` step, risk by template and the JSON schema are in the guide's
[In CI](https://borisowlexa2010-star.github.io/IndexGap/guide.html#in-ci) section.

## Keys and connectors

Almost everything runs without keys. The exceptions — `cite --send` to AI
APIs, Brave Search, the Yandex and Bing Webmaster APIs, Baidu link push,
Cloudflare, IndexNow — read their keys from the environment.

```bash
indexgap integrations               # what is set (never the value) and where to get the rest
indexgap integrations setup         # enter keys once, hidden, into ~/.config/indexgap/keys.env
indexgap integrations --connectors  # official MCP servers and which command reads their exports
```

IndexGap never installs or calls an MCP server; it reads the files an agent
exports through one (Ahrefs `gsc-pages` → `ctr-gap`, Logpush → `crawlers`, a
keyword export → `plan`). In CI, put keys in the repository's secrets. The
details: [keys and connectors](https://borisowlexa2010-star.github.io/IndexGap/guide.html#what-it-does-not-claim).

## Skills, MCP and the plugin

```bash
uvx indexgap skills install --global            # Claude Code: ~/.claude/skills/
uvx indexgap skills install --project . --agent codex,cursor,gemini
claude mcp add --scope user indexgap -- uvx indexgap mcp
```

`SKILL.en.md` at the root is the overview for agents (`SKILL.md` in Russian);
`indexgap/skills/` holds seven stage skills that `indexgap init` copies into
the project. As a Claude Code plugin:
`/plugin marketplace add borisowlexa2010-star/IndexGap`, then
`/plugin install indexgap@indexgap`. Other agents, claude.ai ZIPs and MCP
configs for Desktop, Cursor and VS Code:
[Install as skills / MCP](https://borisowlexa2010-star.github.io/IndexGap/guide.html#install-as-skills--mcp).

## What it does *not* claim

It does not promise citations in AI search, and it says so in the output.
Machine readability is a necessary condition and this tool's job; getting
cited is decided by work outside your files. `cite` measures a share of runs,
never yes/no, and never says "ChatGPT cites you" when it measured an API. No
`llms.txt` generator, no rewriting content, no rank checks. And it does not
replace Search Console — it leads you there. If the two disagree, Search
Console is right.

## Read more

The [guide](https://borisowlexa2010-star.github.io/IndexGap/guide.html) is the
long form of this README, nothing left out:

* [fetching a live site](https://borisowlexa2010-star.github.io/IndexGap/guide.html#no-build-fetch-the-live-site) — `--crawl`, `--render`, robots.txt;
* [CI](https://borisowlexa2010-star.github.io/IndexGap/guide.html#in-ci) — baseline, accepted findings, `diff`, risk by template;
* [what it checks](https://borisowlexa2010-star.github.io/IndexGap/guide.html#what-it-checks) and [from findings to work orders](https://borisowlexa2010-star.github.io/IndexGap/guide.html#from-findings-to-work-orders);
* [the funnel](https://borisowlexa2010-star.github.io/IndexGap/guide.html#the-funnel) — consoles, engines, IndexNow;
* [multilingual and multi-region](https://borisowlexa2010-star.github.io/IndexGap/guide.html#multilingual-and-multi-region), [content-type profiles](https://borisowlexa2010-star.github.io/IndexGap/guide.html#content-type-profiles), [portfolio](https://borisowlexa2010-star.github.io/IndexGap/guide.html#portfolio), [timeline](https://borisowlexa2010-star.github.io/IndexGap/guide.html#timeline-what-worked-against-publishing-and-edits);
* [AI search, honestly](https://borisowlexa2010-star.github.io/IndexGap/guide.html#what-it-does-not-claim) — cite, prompts, entity, maps, logs, China;
* [calibrated on live sites](https://borisowlexa2010-star.github.io/IndexGap/guide.html#calibrated-on-live-sites-not-fixtures) and [tests](https://borisowlexa2010-star.github.io/IndexGap/guide.html#tests).

Every finding has its own page under
[Checks](https://borisowlexa2010-star.github.io/IndexGap/checks/index.html), and
[CHANGELOG.md](CHANGELOG.md) lists what changed in each release.

```bash
python3 -m unittest discover -s tests     # the test suite
```

---

MIT.
