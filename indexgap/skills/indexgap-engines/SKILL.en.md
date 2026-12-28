---
name: indexgap-engines
description: >
  Index router: which indexes are red on which project and what to do
  today. Optimise for the index, not the interface: ChatGPT, Copilot,
  DuckDuckGo and Yahoo take pages from Bing's index, Gemini and AI
  Overviews from Google's, Claude from Brave's. Use it when someone asks
  whether search engines and AI assistants can see the site, where to start
  this week, or why the site is missing from Bing, Naver, Seznam, Baidu or
  Yandex. Triggers: which indexes are red, what to do today, index coverage,
  index coverage across my sites.
---

# Indexes: what is red and what to do today

No `indexgap` command: run it without installing as `uvx indexgap …` (needs uv),
or install it once with `pipx install indexgap`. From a checkout:
`PYTHONPATH=<path> python3 -m indexgap …`.

```bash
indexgap engines                                    # the project from indexgap.json
indexgap engines --doctor indexgap-doctor.json --cite indexgap-cite.json
indexgap engines --portfolio portfolio.json         # one table per project
```

The command never touches the network: it reads only the files it is given.

## The principle

There are many interfaces and few indexes. The interface → index registry is
`indexgap/data/engines_map.json`: every index has a console, levers
(`webmaster`, `indexnow`, `robots`, `api`), bots and a way to measure
answers. A page in an index is available to all of its interfaces at once, so
"how do we get into Copilot" is a question about Bing's index.

`indexgap markets` prints which interfaces sit on which index (the
surface → index table).

## Which indexes count

Global ones always: Google, Bing, Brave, Perplexity, xAI, Apple, Meta.
Regional ones when they have a share in the project's markets (`"markets"` in
indexgap.json or `--market`): Yandex (RU, KZ, BY, UZ, TR), Naver (KR),
Seznam (CZ), Staan (FR, DE), Baidu, 360 Search and Sogou (CN), Daum (KR), Petal
Search (EG, IQ, JO). An index with less than 10% is info. The Chinese, Korean and
Petal indexes have webmaster consoles whose exports indexgap does not read yet:
they are named with a link. Shenma has no share in the data and is only listed.
Independent indexes (Mojeek, Yep) are listed
and never required; Yep crawls with AhrefsBot, so blocking AhrefsBot also removes
the site from Yep.

Arabic-speaking markets (SA, AE, EG, QA, KW, BH, OM, JO, MA, DZ, TN, IQ, LB) can
be given one by one or as groups: `--market ARAB` for all thirteen,
`--market GCC` for the Gulf states. Google holds over 90% in all of them, and
Bing is second.

## Facts and colour

| Fact | Where it comes from |
|---|---|
| console export | `--indexed engine=file` or the markets block of a `--doctor` JSON |
| bot allowed by robots.txt | the project's robots.txt or `--robots`; the index's main bot is checked |
| bot in logs | `--logs`, `--doctor` (the ai_crawlers section) or `--visits` |
| answers measured | `--cite` (an `indexgap cite` result), a Copilot export |

`--visits` is a crawler visits JSON: a list of rows
`{"date", "bot", "index", "url", "status"}` or an object with a `rows` field
(as `indexgap crawlers --import-format` writes it). `index` may be left out — it is
taken from the bot's name in the registry.

* **green** — every applicable fact is there;
* **red** — none is, or the main bot is blocked in robots.txt, or the CDN
  refuses the bot (`bot_probe` and the `bot-blocked-cdn` finding from a doctor JSON);
* **amber** — in between, or there is nothing to check (Staan has no published
  bot and no console).

A `?` in a row means no data. That is not "bad", it is "unknown": ask for it.

## Findings

* `index-uncovered` — the index is red. A warning for global indexes and for
  regional ones with 10% of searches or more in a project market, info otherwise.
* `no-measure` — the indexes have measurable interfaces and nothing is measured.
* `bot-blocked-cdn` — found by doctor (`--probe-bots`); engines reads it.

## What to tell the person

**Start with the "→" line.** For every index that is not green it names one
action for today: let the bot through the CDN, open robots.txt, connect the
console, bring logs, measure answers. One index at a time, red warnings first.

**The colour is about access, not rankings.** A green index promises neither
impressions nor citations: it says the site is open to the index and the data
confirms it.

**Portfolio.** `indexgap portfolio` writes an "indexes green/total" column.
Its facts are the project fields `indexed`, `doctor`, `cite`, `visits`, `logs`
(a string or a list of paths) and `markets`. Coverage findings enter the
portfolio only for projects that were given facts.

**Send nothing on your own.** IndexNow (`indexgap indexnow push --source manifest --send`), Yandex
recrawl and Baidu push run only with the owner's key and an explicit `--send`.

## If you have connectors

IndexGap never installs or calls MCP servers itself: you pull the data through
the connector, save it as a file (CSV or JSON, fields as returned) and pass it
to the command. Which connector fits which step, and what was verified:
`indexgap integrations --connectors`. Never scrape instead of exporting: no
export means say so. An unofficial server receives the user's key — do not
suggest one without a review of its code.

* **Cloudflare** (official MCP `https://mcp.cloudflare.com/mcp`) — read and
  change bot settings and AI Crawl Control in Cloudflare; bot visits are Logpush
  `http_requests` files → `indexgap crawlers --import-format cloudflare`. Whether the
  connector returns AI Crawl Control reports is not verified — do not promise it.
* **Ahrefs** — `bot-analytics-crawled-pages-by-crawler` (JSON) →
  `indexgap crawlers --import-format ahrefs-bot`; `site-explorer-referring-domains` and
  `site-explorer-anchors` → `indexgap domain-check --links`.
* **Yandex Webmaster** — `indexgap yandex pull` (OAuth token `YANDEX_WEBMASTER_TOKEN`): pages in
  search, exclusion reasons, queries. `yandex-pages.csv` → `--indexed yandex=yandex-pages.csv`.
  Ask for a manual export only when there is no token.
* **Bing** — `indexgap bing pull`, not an unofficial MCP.

## Input files from data connectors (DataForSEO, Tavily, Exa, Bright Data, Ahrefs)

`engines` reads facts, not rankings, so most connector data feeds it through
another command's file. Ask before any paid call.

* **Ahrefs** — `bot-analytics-crawled-pages-by-crawler` → `crawlers
  --import-format ahrefs-bot` → `engines --visits`; `site-explorer-top-pages`
  → `doctor --indexed ahrefs=FILE` (Ahrefs' own index, not Google's).
* **DataForSEO `serp_organic_live_advanced`** covers `google`, `bing` and
  `yahoo` only, and a results page is not an index export: it does not turn an
  index green. A Google response goes to `ctr-gap --serp`.
* **DataForSEO `ai_opt_llm_ment_search`** (LLM mentions) covers `chat_gpt` and
  `google` only and gives aggregated metrics, not answers: it is not a
  `--cite` measurement. Answers from `ai_optimization_llm_response` are — see
  the `indexgap-cite` skill for the file format.
* **Bright Data `search_engine`** searches `bing` or `google` only.
* **Tavily and Exa** return URLs and snippets with no engine or position:
  nothing in `engines` reads them.

**Yandex is not covered by any of them.** For Yandex use the console and the
existing imports: `indexgap yandex pull` or a Yandex Webmaster export through `--indexed yandex=FILE`
(here or in `doctor`), YandexBot visits from the logs (`--logs` or `crawlers`),
Alice AI answers through `indexgap cite --provider yandex` or pasted into
`answers/alice/`, and a Wordstat export as the keyword file of `indexgap plan`.
