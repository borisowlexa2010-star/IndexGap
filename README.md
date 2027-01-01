# indexgap

IndexGap finds what keeps your pages out of search and AI indexes — and tells you exactly what to fix.

[![tests](https://img.shields.io/github/actions/workflow/status/borisowlexa2010-star/IndexGap/tests.yml?branch=main&label=tests)](https://github.com/borisowlexa2010-star/IndexGap/actions/workflows/tests.yml)
[![pypi](https://img.shields.io/pypi/v/indexgap)](https://pypi.org/project/indexgap/)
[![python](https://img.shields.io/pypi/pyversions/indexgap)](https://pypi.org/project/indexgap/)
[![dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)](https://github.com/borisowlexa2010-star/IndexGap/blob/main/pyproject.toml)
[![license](https://img.shields.io/badge/license-MIT-green)](https://github.com/borisowlexa2010-star/IndexGap/blob/main/LICENSE)

> [Русская версия](README.ru.md) · [The full guide](https://borisowlexa2010-star.github.io/IndexGap/guide.html) · [Commands](https://borisowlexa2010-star.github.io/IndexGap/commands/index.html) · [Checks](https://borisowlexa2010-star.github.io/IndexGap/checks/index.html)

IndexGap reads your built site (or downloads a live one), your console exports
and your server logs, and finds the gaps: pages no link reaches,
near-duplicates, numbers that are not in your data, pages closed by mistake,
indexes and AI crawlers that never see you. Each finding comes with the fix and
the command that confirms it. It never writes content for you — it shows where
your pages are weak so you can make them stronger.

## Install

```bash
pipx install indexgap        # or run it without installing: uvx indexgap …
```

Python 3.9+, standard library only, no dependencies. From the `main` branch:
`git clone` the repository and `pipx install -e .` in it.

## Quick start

```bash
cd ~/projects/my-site
indexgap init                     # once: pages, site URL, content type, dataset → indexgap.json
npm run build                     # build the site as usual
indexgap check                    # every local check, plus an HTML report
indexgap brief --write            # the findings as work orders in indexgap-briefs/
# … fix the template, the data or the generator, rebuild …
indexgap diff ./prod-build ./out  # before a deploy: what this deploy will break
indexgap sitemap --out-dir ./public          # sharded sitemap with an honest lastmod
indexgap indexnow push --changed --send      # tell IndexNow what actually changed
indexgap doctor --indexed gsc.csv --indexed bing.csv --logs access.log
                                  # the funnel: generated → sitemap → each index → AI
```

`indexgap` with no command says where the project stands and what to run next.
No build? `indexgap fetch https://example.com --out-dir ./live` downloads the
pages in the sitemap, and `check ./live` reads them as a build. Output is
English by default, Russian with `--lang ru`.

To see it work first, the repository has a ten-page demo with one of each
common failure planted in it:

```bash
git clone https://github.com/borisowlexa2010-star/IndexGap && cd IndexGap/examples/demo-site
indexgap check . --site https://demo.example \
  --dataset cities.csv --sitemap sitemap.xml --robots robots.txt
```

## What it finds

**1. Page and content gaps — the core.** Numbers on a page that are not in the
data row behind it, near-duplicates (as groups, not pages), thin and orphan
pages, broken internal links, click depth, unfilled template slots, `noindex`
and foreign canonicals set by mistake, JSON-LD that disagrees with the visible
text, hreflang clusters, machine readability for AI search. `--profile saas`
(also `ecommerce`, `local`, `media` and more) names the page types such a
business is expected to have and does not. A finding on most pages of one
template becomes one work order for that template.

**2. Index coverage.** `doctor` builds the funnel from the exports you already
have — Search Console, Bing, Yandex, Naver and Seznam panels, or Ahrefs,
Semrush, Screaming Frog, GA4 and others — and says what each source can prove.
It splits every loss by URL section, so the gap has an address. `engines`
colours each index green, amber or red and names one action for today.

**3. Submission.** `sitemap` writes a sharded sitemap whose `lastmod` changes
only when the text did. `indexnow` keeps a key per project and pushes the
changed URLs; `bing submit` uses Bing's URL Submission API, and
`doctor --market CN --send` pushes Chinese pages to Baidu. Nothing is sent
without `--send`.

**4. Bots and logs.** `doctor --logs` and `crawlers` show which crawlers
actually fetched which pages — search bots, AI training, AI search and
on-request agents — and which sections they skip. The same logs show your
visitors' browsers and the search engines those browsers use by default.

**5. AI visibility.** `cite` measures whether AI answers name, recommend and
cite you — from answers pasted from the apps, or from the APIs with `--send` —
as a share of runs with its sample size. `prompts` checks the buyer prompt set
and builds a pack for collecting answers by hand.

**6. Demand without a page.** `ctr-gap` finds snippets below your own CTR curve
and query intents (pricing, "X vs Y", alternatives) that have impressions and
no page to serve them. `plan` audits the keyword set before a single page is
generated; both read rank-tracker exports with `--positions`. For the Russian
market `topvisor` reads the Topvisor API directly (`TOPVISOR_API_KEY`,
`TOPVISOR_USER_ID`): `topvisor positions --project-id ID --fetch` writes a
Yandex and Google rankings CSV for `--positions`, and `topvisor answers` writes
the Alice AI and AI Overviews answer texts for `cite --import-answers`.

## Search engines, AI and markets covered

* **Indexes:** Google, Bing, Yandex, Baidu, Naver, Seznam, Cốc Cốc, Petal,
  Sogou, 360 Search, Shenma, Daum, Brave, and the independent Mojeek and Yep
  (listed, never required). `markets --market` says which consoles your
  countries need, from StatCounter shares.
* **AI assistants and AI browsers:** the crawlers and referrers of ChatGPT,
  Perplexity, Claude, Gemini, Copilot, DeepSeek, Alice AI and others; cloud
  browser agents that name or sign themselves; Comet, Dia, Opera Neon and the
  other AI browsers, with what can and cannot be measured for each.
* **Ordinary browsers:** about sixty, with their default search by region
  (Yandex Browser → Yandex, Edge → Bing, Whale → Naver), and the in-app
  browsers that turn visits into "direct" traffic.
* **Arabic-speaking markets:** SA, AE, EG, QA, KW, BH, OM, JO, MA, DZ, TN, IQ
  and LB, with `--market ARAB` and `--market GCC`; right-to-left pages
  without `dir="rtl"` (`rtl-no-dir`); Arabic dates and currencies read on pages;
  hreflang codes such as `ar-KSA` and `ar-AR` flagged.

## Use in CI and agents

A baseline lets a site with old findings turn on `--strict`: the build fails
only on findings that are new.

```bash
indexgap check --out indexgap-baseline.json      # once; commit the file
indexgap check --baseline indexgap-baseline.json --strict
```

On GitHub it is one step: the summary appears on the run page, the HTML report
is kept as an artifact, and `old-root` also runs `diff` against the previous
build.

```yaml
- run: npm run build
- uses: borisowlexa2010-star/IndexGap@v3.7.0
  with:
    root: out
    site: https://example.com
    baseline: indexgap-baseline.json   # optional
```

As a [pre-commit](https://pre-commit.com) hook:

```yaml
- repo: https://github.com/borisowlexa2010-star/IndexGap
  rev: v3.7.0
  hooks:
    - id: indexgap-check
      args: [public, --site, https://example.com]
```

Exit codes: `0` — the run finished; `1` — `--strict` and there are critical
findings; `2` — the input is wrong; `130` — interrupted. Accepted findings and
risk by template: the guide's [In CI](https://borisowlexa2010-star.github.io/IndexGap/guide.html#in-ci).

Skills for coding agents and an MCP server, no clone needed:

```bash
uvx indexgap skills install --global            # Claude Code: ~/.claude/skills/
uvx indexgap skills install --project . --agent codex,cursor,gemini
claude mcp add --scope user indexgap -- uvx indexgap mcp
```

As a Claude Code plugin: `/plugin marketplace add borisowlexa2010-star/IndexGap`,
then `/plugin install indexgap@indexgap`. Other agents, claude.ai ZIPs and MCP
configs for Desktop, Cursor and VS Code:
[Install as skills / MCP](https://borisowlexa2010-star.github.io/IndexGap/guide.html#install-as-skills--mcp).

From Python, `indexgap.api` runs the commands as functions that print nothing and
return the command's JSON as a dict, plus `exit_code` and `output`: `check`, `doctor`,
`brief`, `plan`, `sitemap`, `indexnow`, `markets`, `engines` and, since 3.1, `diff`,
`ctr_gap`, `cite`, `crawlers`, `portfolio`, `status`, `prompts`, `fetch`
(`api.diff("prod", "out", site="https://lumenly.example")`). Flags are keyword arguments;
see the guide's [Python API](https://borisowlexa2010-star.github.io/IndexGap/guide.html#python-api).

## Commands

`indexgap --help` lists them; each name links to its page.

| Command | What it does |
|---|---|
| [`status`](https://borisowlexa2010-star.github.io/IndexGap/commands/status.html) | where the project stands and what to run next; also `indexgap` alone |
| [`init`](https://borisowlexa2010-star.github.io/IndexGap/commands/init.html) | install into this project: agent skills and a config |
| [`check`](https://borisowlexa2010-star.github.io/IndexGap/commands/check.html) | every local check — text, structure, machine readability — plus the report |
| [`brief`](https://borisowlexa2010-star.github.io/IndexGap/commands/brief.html) | the findings as work orders in `indexgap-briefs/` |
| [`diff`](https://borisowlexa2010-star.github.io/IndexGap/commands/diff.html) | two builds before a deploy: what this deploy will break |
| [`sitemap`](https://borisowlexa2010-star.github.io/IndexGap/commands/sitemap.html) | a sharded sitemap with an honest `lastmod` |
| [`indexnow`](https://borisowlexa2010-star.github.io/IndexGap/commands/indexnow.html) | IndexNow keys and pushes for one project or a portfolio |
| [`bing`](https://borisowlexa2010-star.github.io/IndexGap/commands/bing.html) | Bing Webmaster API: queries, pages and crawl errors; URL submission |
| [`yandex`](https://borisowlexa2010-star.github.io/IndexGap/commands/yandex.html) | Yandex Webmaster API: pages in search, exclusion reasons, queries, site problems |
| [`doctor`](https://borisowlexa2010-star.github.io/IndexGap/commands/doctor.html) | the funnel from exports and logs: each index, AI bots, visitors' browsers |
| [`engines`](https://borisowlexa2010-star.github.io/IndexGap/commands/engines.html) | which indexes are green, amber or red, and what to do today |
| [`markets`](https://borisowlexa2010-star.github.io/IndexGap/commands/markets.html) | which search engines and consoles your countries need |
| [`crawlers`](https://borisowlexa2010-star.github.io/IndexGap/commands/crawlers.html) | bot visits by index from Cloudflare Logpush, Ahrefs or an access log |
| [`cite`](https://borisowlexa2010-star.github.io/IndexGap/commands/cite.html) | does AI name, recommend and cite you |
| [`prompts`](https://borisowlexa2010-star.github.io/IndexGap/commands/prompts.html) | lint a buyer prompt set and build a paste pack |
| [`ctr-gap`](https://borisowlexa2010-star.github.io/IndexGap/commands/ctr-gap.html) | snippets below your own CTR curve; demand without a page |
| [`plan`](https://borisowlexa2010-star.github.io/IndexGap/commands/plan.html) | audit the keyword set before a single page is generated |
| [`fetch`](https://borisowlexa2010-star.github.io/IndexGap/commands/fetch.html) | no build? download the live site for `check` |
| [`portfolio`](https://borisowlexa2010-star.github.io/IndexGap/commands/portfolio.html) | every site you own, in one run |
| [`profiles`](https://borisowlexa2010-star.github.io/IndexGap/commands/profiles.html) | what the content-type and business presets change |
| [`integrations`](https://borisowlexa2010-star.github.io/IndexGap/commands/integrations.html) | which keys are set, where to get the rest; `setup` stores them |
| [`skills`](https://borisowlexa2010-star.github.io/IndexGap/commands/skills.html) | the skills for any agent, no clone needed |
| [`mcp`](https://borisowlexa2010-star.github.io/IndexGap/commands/mcp.html) | the same commands as MCP tools over stdio |

**Experimental** — output and flags may still change:

| Command | What it does |
|---|---|
| [`domain-check`](https://borisowlexa2010-star.github.io/IndexGap/commands/domain-check.html) | a domain's Wayback history before you buy it |
| [`analytics`](https://borisowlexa2010-star.github.io/IndexGap/commands/analytics.html) | a GA4 channel, a Metrica segment and a form field for AI visits |
| [`google-ai`](https://borisowlexa2010-star.github.io/IndexGap/commands/google-ai.html) | the Search Console generative AI report: pages shown in AI Overviews and AI Mode, and pages that are not |
| [`listings`](https://borisowlexa2010-star.github.io/IndexGap/commands/listings.html) | a short checklist of directories worth a listing |
| [`entity`](https://borisowlexa2010-star.github.io/IndexGap/commands/entity.html) | do Crunchbase, Wikidata, reviews and maps say the same facts |
| [`maps`](https://borisowlexa2010-star.github.io/IndexGap/commands/maps.html) | which map listings your markets need, NAP, listing statistics |
| [`timeline`](https://borisowlexa2010-star.github.io/IndexGap/commands/timeline.html) | which content worked, against when it was published and edited |

## Stability

IndexGap follows semantic versioning and never removes anything: commands,
flags, profiles, the JSON keys of its reports and the finding codes stay;
experimental commands may change between minor releases. A renamed name keeps
working as a silent alias, so the 2.x names (`notify`, `--gsc`, `--countries`
and the other old flag names, the `product` profile) still work exactly as they
did, while help and docs show the current names. The details are in
[STABILITY.md](STABILITY.md).

## What it does not do

* **It does not write content.** `brief` states the task and stops. The central
  check compares the numbers on a page with your data; a tool that supplied
  those numbers itself would only be checking its own output.
* **It does not promise rankings or AI citations.** Machine readability is a
  necessary condition; getting cited is decided by work outside your files.
  `cite` reports a share of runs, never yes/no. No rank checks, no `llms.txt`
  generator, and it does not replace Search Console — it leads you there.
* **It works offline.** Nothing leaves your machine unless a network flag
  (`--send`, `--fetch`, `--live` and the like) is given.
* **Keys stay on your machine.** The few commands that need one read it from the
  environment or a private local store; values are never printed.

```bash
indexgap integrations               # what is set (never the value) and where to get the rest
indexgap integrations setup         # enter keys once, hidden, into ~/.config/indexgap/keys.env
indexgap integrations --connectors  # official MCP servers and which command reads their exports
```

IndexGap never installs or calls an MCP server; it reads the files an agent
exports through one. Details:
[keys and connectors](https://borisowlexa2010-star.github.io/IndexGap/guide.html#keys-and-connectors).

## Links

* [The full guide](https://borisowlexa2010-star.github.io/IndexGap/guide.html)
  (source: [tools/guide/en.md](tools/guide/en.md)) — every command in detail,
  CI, the funnel, multilingual sites, AI visibility, calibration.
* [Checks reference](https://borisowlexa2010-star.github.io/IndexGap/checks/index.html)
  — one page per finding code.
* [CHANGELOG.md](CHANGELOG.md) — what changed in each release.
* [LICENSE](LICENSE) — MIT.
