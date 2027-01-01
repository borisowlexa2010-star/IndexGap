# Stability

IndexGap follows [semantic versioning](https://semver.org/): `MAJOR.MINOR.PATCH`.

## The policy: nothing is removed

IndexGap does not remove commands, flags, profiles, JSON keys or finding codes — not in a
minor release and not in a major one. A rename keeps the old name as a **silent alias**,
indefinitely: it behaves exactly as it did before the rename, prints nothing extra (no
warning on stderr, so scripts that capture stdout and stderr together keep working) and is
left out of `--help` and the docs, which show only the current name. The aliases in use
are listed [below](#aliases). 3.0.0 removed the names 2.x had deprecated; 3.0.1 brought
every one of them back as such an alias.

## What each label promises

**Stable** — every command not listed below. A stable command, its flags, the keys of
its JSON output and its finding codes do not change meaning and do not disappear. New
flags, keys and codes may be added in a minor release.

**Experimental** — may change in a minor release: flags, output and JSON keys can be
renamed (the old name stays as an alias). The label is shown in `indexgap --help`, in the command's own
`--help`, in `api.commands()` and in the MCP tool list (`_meta["indexgap/stability"]`).

**Deprecated** — not used. A renamed name becomes a silent alias instead (see above),
so nothing prints a deprecation warning. The warning mechanism stays in
`indexgap/stability.py`, and `INDEXGAP_NO_DEPRECATION=1` is still accepted; with nothing
deprecated it has no effect.

## Experimental

| Command | |
|---|---|
| `analytics` | analytics setup for visits from AI assistants |
| `domain-check` | a domain's history before you buy it |
| `entity` | the brand's profiles off the site |
| `google-ai` | the Search Console generative AI report: pages shown in AI answers and pages that are not |
| `listings` | directories and platforms for the product |
| `maps` | map listings and their statistics exports |
| `timeline` | publication and edit history next to impressions |
| `topvisor` | the Topvisor API: projects, positions and AI answers (not yet run against a live account) |

The finding codes of the experimental commands are experimental too:
`api.finding(code).stability` (or the `stability` field of `indexgap.findings.TABLE`)
says which. `not-in-common-crawl` is stable, because the stable `cite --common-crawl`
reports it as well.

## Aliases

Old names that keep working, silently, exactly as in 2.4. New scripts should use the
current name; old scripts need no change. The table is in `indexgap/stability.py`
(`COMMAND_ALIASES`, `FLAG_ALIASES`, `PROFILE_ALIASES`, `MCP_ARG_ALIASES`), and a test checks
that every alias points at something that exists.

| Old name | Current name |
|---|---|
| `indexgap notify` | `indexgap indexnow push --source manifest` (same flags, same output) |
| `check --gsc FILE`, `doctor --gsc FILE` | `--indexed google=FILE` |
| `integrations --no-check` | nothing: it never had an effect; without `--send` keys are not checked |
| the `product` profile | `saas` (same thresholds plus the page-type check), or `app` for a mobile app's site. `product` keeps its own 2.4 definition, so its results do not change |
| `engines --map` | `indexgap markets` |
| `--countries` (`markets`, `engines`, `maps`) | `--market` (same codes, comma lists and the ARAB/GCC groups) |
| `maps --perf FILE` | `maps --gbp-performance FILE` |
| `timeline --perf FILE` | `timeline --search-performance FILE` |
| `cite --import DIR` | `cite --import-answers DIR` |
| `crawlers --import FORMAT` | `crawlers --import-format FORMAT` |
| `crawlers --json FILE`, `plan --json FILE` | `--json-out FILE` (on these two commands `--json` takes a file, as it always did) |
| `domain-check --offline FILE` | `domain-check --cdx-file FILE` |
| `init --key` | `init --new-key` |
| MCP `markets` argument `countries` | `market` |
| MCP `cite_import` argument `import` | `import_answers` |

## Deprecated

Nothing is deprecated: renames become aliases.

## Python API

`indexgap.api` is the public Python interface. Everything in `api.__all__` is stable: `version`, `findings`, `finding`, `families`, `commands`, `schema`,
`Finding`, `IndexgapError` and the command functions `check`, `doctor`, `brief`,
`plan`, `sitemap`, `indexnow`, `markets` and `engines`, and since 3.1 `diff`, `ctr_gap`,
`cite`, `crawlers`, `portfolio`, `status`, `prompts` and `fetch`. Each entry of
`api.commands()` names the function that runs the command in `function` (None when
there is none). A function keeps its command's stability: an experimental command's
function, if one is added, stays experimental. Other modules of the package
(`indexgap.cli`, `indexgap.commands`, `indexgap.core`, …) are internal and change with
the commands.

* **They return dicts.** A command function returns the data the command writes as
  JSON (`check --out`, `doctor --out`, `markets --json`, `engines --json`,
  `plan --json-out`, …); `check` and `doctor` follow `api.schema("check")` and
  `api.schema("doctor")`, and each brief in `brief()["briefs"]` follows
  `api.schema("brief")`. Two keys are added: `exit_code` (the code the command line
  would exit with, for example 1 under `strict=True` with critical findings) and
  `output` (the progress lines the command line prints before its summary). `cite`
  prints its report as it goes, so its `output` is the command's whole text. `status`
  and `prompts`, which write no JSON, return the data their text is built from.
* **They do not print.** Nothing goes to stdout or stderr, warnings included: they land
  in `output`. No argv is read, no subprocess is started, `sys.exit` is not called. An
  input error raises `IndexgapError` with `code` 2 and the error text in `output`.
* **Flags are keyword arguments.** `--no-aeo` is `no_aeo=True`, `--indexed google=F` is
  `indexed=["google=F"]`, `--market RU,KZ` is `markets("RU,KZ")`. An unknown keyword is a
  `TypeError`. The 2.x form, `args=["--dataset", "rows.csv"]`, still works and is parsed
  by the command line's own parser (the command line is not run). `lang="en"` picks the
  message language, `env_file=` the keys file.
* **The network only on request.** A function reads the network only when a reading
  argument is passed (`live`, `probe_bots`, `probe_robots`, `verify_bots`, `cite`,
  `fetch`, or `online=True` for all of them), and writes to an outside service only with
  `send=True` — the same rules as the flags below. `fetch()` reads the live site: that
  is its only job.
* **Files only on request.** `check(out="report.html")` and `doctor(out=…)` write the
  HTML report and the JSON next to it, exactly as `--out` does; without `out` nothing is
  written. The same holds for `diff(out=…)` and `portfolio(out=…)`, for `ctr_gap`
  (`out=` for the JSON, `targets=` for `ctr_targets.csv`) and for `crawlers`
  (`json_out=` for the JSON, `out=` for the CSV rows). `brief(write=True)`,
  `plan(write=True)`, `sitemap()`, `prompts("pack", …)` and `fetch()` write what their
  commands write; `cite()` writes its `out` JSON (and the .md report for
  `import_answers`) when it sends or parses answers, as the command does.

The MCP server calls the same functions for its `check`, `doctor`, `markets` and
`sitemap` tools.

## Flag vocabulary

Since 2.4 one flag name means one thing in every command. The rules:

1. **Only `--send` writes to an outside service** (submits URLs, asks paid AI APIs, pushes
   to Baidu). Without it every such command is a dry run.
2. **Every network read is opt-in.** Either the fine-grained flag (`--fetch`, `--live`,
   `--probe-bots`, …) or the umbrella `--online`, which turns on all reads of that command
   (table below). `--online` never sends anything. The fine-grained flags keep working and
   are not deprecated.
3. **A flag that meant different things in different commands** got a distinct name per
   meaning in 2.4; the old names keep working as silent aliases (see the table above).
4. **The market is `--market`** wherever a market is chosen: country codes, comma lists
   (`RU,KZ`), aliases (`KSA`, `UAE`) and the groups `ARAB` and `GCC` from `markets.json`,
   repeatable. Without it the `"markets"` list in indexgap.json is the default.

### What `--online` turns on

| Command | `--online` enables |
|---|---|
| `doctor` | `--live`, `--probe-bots`, `--probe-robots`, `--verify-bots` |
| `indexnow` | `--fetch` (download the sitemap from a URL) |
| `bing` | `--fetch` (download the sitemap from a URL) |
| `topvisor` | `--fetch` (read the Topvisor API: projects, positions, AI answers) |
| `cite` | `--fetch` (download the cited pages) |
| `listings` | `--fetch` (download the listing pages) |
| `entity` | `--fetch` (download the profiles, Wikidata by QID) |
| `maps` | `--fetch` (download the map listings) |
| `domain-check` | `--fetch` (Wayback CDX API and archived snapshots) |
| `integrations` | `--send` (one free request per configured key; this `--send` only reads) |

Not covered by `--online`, because the value or the command itself is the opt-in:
`fetch`, `bing pull` and `yandex pull` (the command reads the network), a `--sitemap` given as an
`http(s)` URL, and `--common-crawl` (`cite`, `entity`: a separate lookup mode).

### Vocabulary

| Group | Flag | Commands | Meaning |
|---|---|---|---|
| Network read | `--online` | `doctor`, `indexnow`, `bing`, `cite`, `listings`, `entity`, `maps`, `domain-check`, `integrations` | all reads of the command (above) |
| Network read | `--fetch` | `indexnow`, `bing`, `cite`, `listings`, `entity`, `maps`, `domain-check` | allow downloading what the command names |
| Network read | `--live`, `--probe-bots`, `--probe-robots`, `--verify-bots` | `doctor` | one live check each |
| Network read | `--common-crawl [DOMAIN]` | `cite`, `entity` | Common Crawl index lookup mode |
| Network read | `--offline` | `indexnow` | the opposite: use the built-in IndexNow participant list instead of the registry |
| Network write | `--send` | `indexnow`, `bing submit`, `cite`, `doctor` (Baidu push with `--market CN`) | actually send; otherwise a dry run |
| Network write | `--yandex-recrawl` | `indexnow` | with `--send`: also queue Yandex recrawl |
| Input | `--indexed [ENGINE=]FILE`, `--logs`, `--sitemap`, `--robots`, `--dataset`, `--keyword`, `--positions`, `--baseline`, `--history` | `check`, `doctor`, `engines`, `brief`, `diff`, `plan`, `ctr-gap`, `cite`, `crawlers`, `google-ai`, `timeline`, `fetch` | files the command reads; same meaning everywhere |
| Input | `--cite FILE` | `doctor`, `engines`, `timeline` | an `indexgap cite` result JSON |
| Input | `--import-answers DIR` | `cite` | collected AI answers to score |
| Input | `--import-format FORMAT` | `crawlers` | format of the bot-visit export |
| Input | `--search-performance FILE` | `timeline`, `google-ai` | Search Console / Bing / Webmaster "Performance → Pages" export |
| Input | `--gbp-performance FILE` | `maps` | Business Profile Performance API response |
| Input | `--stats`, `--serp`, `--links`, `--visits`, `--doctor` | `maps`, `ctr-gap`, `domain-check`, `engines` | other exports, one meaning each |
| Input | `--cdx-file FILE`, `--snapshots DIR` | `domain-check` | a saved CDX response and snapshots |
| Input | `--config`, `--site`, `--home`, `--profile`, `--brand`, `--portfolio` | most commands | project settings; default from indexgap.json |
| Market | `--market` | `markets`, `engines`, `maps`, `doctor` | markets (see rule 4); in `doctor` it switches on the CN checks |
| Output | `--out FILE` | most commands (`timeline`, `google-ai`: repeatable; `skills pack`: a folder) | where the report or data goes |
| Output | `--out-dir DIR` | `plan`, `brief`, `sitemap`, `indexnow`, `bing`, `yandex`, `fetch` | where files go |
| Output | `--json` | `markets`, `engines`, `maps`, `integrations`, `skills`, `domain-check` | print JSON to stdout instead of text |
| Output | `--json-out FILE` | `plan`, `crawlers` | also write the data as a JSON file |
| Output | `--write`, `--dry-run`, `--strict` | `plan`, `brief`, `skills`, CI commands | create files / show only / non-zero exit on findings |

`tests/test_cli_flags.py` guards this: every 2.3 flag still parses to the same `dest` and
value with nothing on stderr, every old name parses exactly as its current name, `--online`
enables exactly the reads above, and no flag name has two shapes outside a short list of
explained exceptions.
