# Stability

IndexGap follows [semantic versioning](https://semver.org/): `MAJOR.MINOR.PATCH`.

## What each label promises

**Stable** — every command not listed below. Within 3.x a stable command, its flags,
the keys of its JSON output and its finding codes do not change meaning and do not
disappear. New flags, keys and codes may be added in a minor release.

**Experimental** — may change in a minor release: flags, output and JSON keys can be
renamed or removed. The label is shown in `indexgap --help`, in the command's own
`--help`, in `api.commands()` and in the MCP tool list (`_meta["indexgap/stability"]`).

**Deprecated** — keeps working as before until the next major release. Using it prints
one warning per run to stderr (never stdout, so `--json` output stays parseable) naming
what to use instead. Set `INDEXGAP_NO_DEPRECATION=1` to hide the warnings. Nothing is
deprecated in 3.0; the mechanism stays for future renames, and the variable is still
accepted.

**Removed** — a name that a major release took out. It does not work, but it is not an
"unrecognized argument" either: the command stops with exit code 2 and an error that names
the replacement, for example ``indexgap markets: error: `--countries` was removed in 3.0:
use `--market` ``. The table is in `indexgap/stability.py` (`REMOVED_COMMANDS`,
`REMOVED_FLAGS`, `REMOVED_PROFILES`, `REMOVED_MCP_ARGS`).

## Experimental

| Command | |
|---|---|
| `analytics` | analytics setup for visits from AI assistants |
| `domain-check` | a domain's history before you buy it |
| `entity` | the brand's profiles off the site |
| `listings` | directories and platforms for the product |
| `maps` | map listings and their statistics exports |
| `timeline` | publication and edit history next to impressions |

The finding codes of the experimental commands are experimental too:
`api.finding(code).stability` (or the `stability` field of `indexgap.findings.TABLE`)
says which. `not-in-common-crawl` is stable, because the stable `cite --common-crawl`
reports it as well.

## Removed in 3.0

Everything 2.3 and 2.4 deprecated. Each old name now gives the error above.

| Item | Use instead |
|---|---|
| `indexgap notify` | `indexgap indexnow push --source manifest` (same flags, same output) |
| `check --gsc FILE`, `doctor --gsc FILE` | `--indexed google=FILE` |
| `integrations --no-check` | nothing: it had no effect; without `--send` keys are not checked |
| the `product` profile | `saas` (same thresholds plus the page-type check), or `app` for a mobile app's site |
| `engines --map` | `indexgap markets` |
| `--countries` (`markets`, `engines`, `maps`) | `--market` (same codes, comma lists and the ARAB/GCC groups) |
| `maps --perf FILE` | `maps --gbp-performance FILE` |
| `timeline --perf FILE` | `timeline --search-performance FILE` |
| `cite --import DIR` | `cite --import-answers DIR` |
| `crawlers --import FORMAT` | `crawlers --import-format FORMAT` |
| `crawlers --json FILE`, `plan --json FILE` | `--json-out FILE` |
| `domain-check --offline FILE` | `domain-check --cdx-file FILE` |
| `init --key` | `init --new-key` |
| MCP `markets` argument `countries` | `market` |
| MCP `cite_import` argument `import` | `import_answers` |

## Deprecated

Nothing is deprecated in 3.0.

## Python API

`indexgap.api` is the public Python interface. Everything in `api.__all__` is stable
within 3.x: `version`, `findings`, `finding`, `families`, `commands`, `schema`,
`Finding`, `IndexgapError` and the command functions `check`, `doctor`, `brief`,
`plan`, `sitemap`, `indexnow`, `markets` and `engines`. Other modules of the package
(`indexgap.cli`, `indexgap.commands`, `indexgap.core`, …) are internal and change with
the commands.

* **They return dicts.** A command function returns the data the command writes as
  JSON (`check --out`, `doctor --out`, `markets --json`, `engines --json`,
  `plan --json-out`, …); `check` and `doctor` follow `api.schema("check")` and
  `api.schema("doctor")`, and each brief in `brief()["briefs"]` follows
  `api.schema("brief")`. Two keys are added: `exit_code` (the code the command line
  would exit with, for example 1 under `strict=True` with critical findings) and
  `output` (the progress lines the command line prints before its summary).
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
  `send=True` — the same rules as the flags below.
* **Files only on request.** `check(out="report.html")` and `doctor(out=…)` write the
  HTML report and the JSON next to it, exactly as `--out` does; without `out` nothing is
  written. `brief(write=True)`, `plan(write=True)` and `sitemap()` write what their
  commands write.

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
   meaning in 2.4; the old names were deprecated aliases and were removed in 3.0 (see the
   table above).
4. **The market is `--market`** wherever a market is chosen: country codes, comma lists
   (`RU,KZ`), aliases (`KSA`, `UAE`) and the groups `ARAB` and `GCC` from `markets.json`,
   repeatable. Without it the `"markets"` list in indexgap.json is the default.

### What `--online` turns on

| Command | `--online` enables |
|---|---|
| `doctor` | `--live`, `--probe-bots`, `--probe-robots`, `--verify-bots` |
| `indexnow` | `--fetch` (download the sitemap from a URL) |
| `bing` | `--fetch` (download the sitemap from a URL) |
| `cite` | `--fetch` (download the cited pages) |
| `listings` | `--fetch` (download the listing pages) |
| `entity` | `--fetch` (download the profiles, Wikidata by QID) |
| `maps` | `--fetch` (download the map listings) |
| `domain-check` | `--fetch` (Wayback CDX API and archived snapshots) |
| `integrations` | `--send` (one free request per configured key; this `--send` only reads) |

Not covered by `--online`, because the value or the command itself is the opt-in:
`fetch` and `bing pull` (the command reads the network), a `--sitemap` given as an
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
| Input | `--indexed [ENGINE=]FILE`, `--logs`, `--sitemap`, `--robots`, `--dataset`, `--keyword`, `--positions`, `--baseline`, `--history` | `check`, `doctor`, `engines`, `brief`, `diff`, `plan`, `ctr-gap`, `cite`, `crawlers`, `timeline`, `fetch` | files the command reads; same meaning everywhere |
| Input | `--cite FILE` | `doctor`, `engines`, `timeline` | an `indexgap cite` result JSON |
| Input | `--import-answers DIR` | `cite` | collected AI answers to score |
| Input | `--import-format FORMAT` | `crawlers` | format of the bot-visit export |
| Input | `--search-performance FILE` | `timeline` | Search Console / Bing / Webmaster "Performance → Pages" export |
| Input | `--gbp-performance FILE` | `maps` | Business Profile Performance API response |
| Input | `--stats`, `--serp`, `--links`, `--visits`, `--doctor` | `maps`, `ctr-gap`, `domain-check`, `engines` | other exports, one meaning each |
| Input | `--cdx-file FILE`, `--snapshots DIR` | `domain-check` | a saved CDX response and snapshots |
| Input | `--config`, `--site`, `--home`, `--profile`, `--brand`, `--portfolio` | most commands | project settings; default from indexgap.json |
| Market | `--market` | `markets`, `engines`, `maps`, `doctor` | markets (see rule 4); in `doctor` it switches on the CN checks |
| Output | `--out FILE` | most commands (`timeline`: repeatable; `skills pack`: a folder) | where the report or data goes |
| Output | `--out-dir DIR` | `plan`, `brief`, `sitemap`, `indexnow`, `bing`, `fetch` | where files go |
| Output | `--json` | `markets`, `engines`, `maps`, `integrations`, `skills`, `domain-check` | print JSON to stdout instead of text |
| Output | `--json-out FILE` | `plan`, `crawlers` | also write the data as a JSON file |
| Output | `--write`, `--dry-run`, `--strict` | `plan`, `brief`, `skills`, CI commands | create files / show only / non-zero exit on findings |

`tests/test_cli_flags.py` guards this: every 2.3 flag that 3.0 kept still parses to the
same `dest`, every removed name gives the error naming its replacement, `--online` enables
exactly the reads above, and no flag name has two shapes outside a short list of explained
exceptions.
