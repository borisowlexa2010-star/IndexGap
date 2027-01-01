# Changelog

## 3.7.0 — 2027-01-01

Google's autumn and December 2026 changes.

### Added

* **`indexgap google-ai`:** reads the generative AI performance report exported from Search
  Console and lists the pages shown in AI Overviews and AI Mode, the pages shown without clicks
  and, with `--search-performance` or `--indexed`, the pages that are in search but not in AI
  answers, by section. No token and no network; an API response with `scope: "generativeAi"` is
  read too. Google gives no queries or positions in this report. An export of exactly 1,000
  rows is treated as cut, and its missing pages are not called "not shown". Written from
  Google's documentation and its sample response, not yet run on a real export.
* **`timeline` names Google updates.** When a confirmed core, spam or Discover update was
  rolling out in the compared days, it is printed next to the drop, with dates
  (`google_updates` in the JSON). The dates come from the Google Search Status Dashboard and
  live in `indexgap/data/google_updates.json`. Verdicts do not change.
* **`googsrc=ai-uk`:** the parameter Google adds to links from AI Overviews and AI Mode for
  visitors in the UK. `analytics` prints the GA4 and Metrica filters for it, and `doctor --logs`
  and `crawlers` count these visits as "Google AI (UK)".
* **`doctor` reminds you of the Search generative AI setting** in Search Console, which can take
  a site out of AI Overviews and AI Mode and cannot be seen from the pages, and says that
  `Google-Extended` does not affect them.

## 3.6.0 — 2026-12-28

### Added

* **`indexgap yandex pull`:** reads the Yandex Webmaster API, so no manual export is needed.
  It writes the pages in search and the excluded pages with Yandex's own reason
  (`yandex-pages.csv`), up to 3,000 queries of the last week (`yandex-queries.csv`) and the
  current site diagnostics (`yandex-problems.csv`), and says what to do about each exclusion
  reason. `doctor --indexed yandex=yandex-pages.csv` puts the reasons into the funnel. The
  OAuth token is `YANDEX_WEBMASTER_TOKEN`. Written from the API documentation and tested on
  its sample answers, not yet on a live account.

### Fixed

* `status` offered `bing-queries.csv` and `bing-crawl-issues.csv` from `bing pull` as lists of
  indexed pages. Files without such a list are no longer suggested.

## 3.5.0 — 2026-12-22

### Added

* **`template-answer`:** five or more pages in one language open with the same answer and
  only the name from the H1 changes ("Delivery to Alpha depends on the route and the
  season"). There is nothing in such an answer for an AI search engine to quote.
  `same-opening` compares word for word and never saw it. Answers with a number are not
  reported; the threshold is `template_answer_pages` in the `aeo` settings.
* **`plan --positions` shows where the wrong page ranks.** When the dataset has a page
  column (`url`, `page`, `target_url`, `landing_page`, …), the assigned page is compared with
  the one in the tracker export, per search engine and region (`positions.wrong_page` in the
  JSON).

### Changed

* The answer checks (`answer-short`, `answer-long`, `answer-preamble`) now judge the real first
  answer. A label with a link ("General guide: how deposits work") and a byline with a date in
  any language no longer count as the first paragraph. On sites with such lines
  `answer-short` drops, and `answer-long` may rise because the real answer is measured now.

## 3.4.1 — 2026-12-22

### Fixed

* The skills never mentioned `indexgap topvisor` or its MCP tools, so an agent asked the
  user for a manual export. `indexgap-plan`, `indexgap-cite` and `indexgap-publish` now
  say when to use them, to decide by each engine and region rather than by the merged
  summary, and that zero Yandex answers means "not collected".
* `plan` and `ctr-gap` called a keyword "not ranking" even where the tracker checks only
  the first page or so of results. When a region has no position deeper than 30, the
  breakdown now says that the check may stop there (`deepest` and
  `shallow` in the JSON).
* `check` on a folder downloaded by `indexgap fetch` reported `broken-link` for every link
  to a page outside the sitemap (a sign-in or order page in the header made it every page
  of the site), although `fetch` had simply not downloaded it. There only addresses that
  answered `fetch` with an error are broken; the rest are listed in one note.
* `cite --import-answers --brand NAME --site URL` ignored `--site` and reported 0% citations
  of your own site even when answers linked to it. The domain now comes from `--site` (the
  `cite_import` MCP tool too); with no domain at all the table shows "—" and a note, not 0%.

## 3.4.0 — 2026-12-22

### Added

* **Three Topvisor MCP tools:** `topvisor_projects`, `topvisor_positions` and
  `topvisor_answers` run the same reads as `indexgap topvisor`. They touch the network
  only with `fetch: true` and `send: true`; without them they show the requests.
* **Tracker positions broken down by search engine and region.** When a `--positions` file
  has `engine` and `region` columns with several values (what `indexgap topvisor positions`
  writes), `plan` and `ctr-gap` add the position bands, the keywords close to the top and
  the demand without a position for each one, and `markets` in the JSON. The overall
  summary is unchanged, but it takes the best position across all of them, so a keyword
  ranking only in Google in one country looked close to the top in Yandex too: its lines
  now name the engine and region the position comes from.
* `topvisor answers` prints the number of answers per region, says when a Yandex region
  returned none, and warns when several regions would enter `cite` as repeats of a prompt.

### Fixed

* `topvisor answers` wrote the answers' HTML (`<b>`, `<br>`, `<u>`) into the text that
  `cite --import-answers` reads; it is now plain text with line breaks.
* `indexgap/data/topvisor.json`: response shapes checked against the live API. Still not
  confirmed: Alice AI answers for Yandex regions.

## 3.3.0 — 2026-12-21

### Added

* **A Russian documentation site, `docs/ru/`.** `tools/build_docs.py` now also builds
  `docs/ru/index.html`, `docs/ru/checks/<code>.html` for every check (162 pages and the catalogue) and
  `docs/ru/commands/<name>.html` for every command, with `<html lang="ru">` and Russian
  titles and descriptions. Finding messages, fixes and command help come from the
  package's Russian source strings, so the Russian pages cannot drift from the code
  either. Each English page and its Russian twin (and `guide.html` with
  `guide.ru.html`) link to each other with reciprocal `hreflang` (`en`, `ru`,
  `x-default` = English, absolute URLs), keep a self-referencing canonical and carry a
  language switcher; `docs/sitemap.xml` lists the Russian pages with `xhtml:link`
  alternates. The build fails if a pair is not mutual. `indexgap check docs` over the
  built site reports no hreflang finding and no critical finding on the new pages.
* **A Russian `why` for every finding.** `indexgap.findings.WHY_RU` (from the new
  module `indexgap/findings_ru.py`) holds the Russian text of why each finding is worth
  fixing, `indexgap.findings.FAMILIES_RU` the Russian family titles and introductions,
  and `Finding.why_ru` carries the text on each record. `FIELDS` and the English `why`
  are unchanged. As with the English text, the docs build fails when a code has no
  Russian `why`, and `tests/test_docs_ru.py` names the missing codes.
* **Connector-aware skills.** `indexgap-cite`, `indexgap-engines` and `indexgap-review`
  (English and Russian) gained a section on producing IndexGap input files with the
  data connectors an agent may have — DataForSEO, Tavily, Exa, Bright Data and Ahrefs —
  with the exact formats the commands already read: DataForSEO `llm_response` answers
  as an `indexgap.aeo-answers/v1` file for `cite --import-answers` (collected via the
  API, never mixed with app answers), a Google SERP response for `ctr-gap --serp`,
  Ahrefs exports for `ctr-gap`, `crawlers --import-format ahrefs-bot` and `plan`. The
  limits are stated as the connectors' own schemas give them: DataForSEO SERP covers
  Google, Bing and Yahoo only, LLM mentions cover `chat_gpt` and `google` only and give
  no answer texts, Bright Data searches Bing or Google only, Tavily and Exa return no
  engine or position; none of them covers Yandex or Alice, for which the skills point to
  the Yandex Webmaster, Wordstat and Metrica routes and `cite --provider yandex`. The
  package itself stays offline and standard-library only.
* **robots.txt as Yandex reads it.** Three new `robots` findings, from Yandex's own
  help pages. `robots-yandex-unsupported` (info) — a robots.txt over 500 KB (a file
  that does not meet Yandex's requirements is treated as allowing everything),
  Cyrillic characters in the file (Yandex wants Punycode domains and percent-encoded
  paths) and directives Yandex does not list as supported, such as Host and
  Crawl-delay (supported: User-agent, Disallow, Allow, Sitemap, Clean-param;
  Content-Signal is left to its own findings).
  `robots-clean-param-invalid` (warning) — a Clean-param line outside the documented
  `p0[&p1…] [path]` syntax: no parameter, an empty one, extra words, a path prefix
  with characters other than `A-Za-z0-9.-/*_`, or over 500 characters.
  `robots-clean-param-redundant` (info) — a rule listing only utm_*, ysclid or
  yrclid, which Yandex removes itself. `aeo.parse_robots` gains the keys
  `clean_params`, `unsupported`, `cyrillic` and `size`; the existing keys are
  unchanged. Sources: https://yandex.ru/support/webmaster/ru/controlling-robot/robots-txt
  and https://yandex.ru/support/webmaster/ru/robot-workings/clean-param.
* **YandexComBot and YaComBot** in `data/bots.json` — Yandex's search robots for the
  non-Russian-language segment, with the YandexBot reverse-DNS domains. YandexComBot
  does not obey `User-agent: *` rules: when robots.txt closes the site under `*` and
  talks about Yandex (a Yandex group or Clean-param) without a YandexComBot group,
  the `robots-blocks-all` message gains one sentence saying so; the plain
  `User-agent: *` / `Disallow: /` message is unchanged. Yandex entries carry `asn`
  (AS13238, AS208722, AS212066), and `follows_star` records whether a bot obeys `*`.
  Source: https://yandex.ru/support/webmaster/ru/robot-workings/check-yandex-robots.
* **`cite --provider yandex`: search region, context size and domains.**
  `cite.yandex.region`, `.search_context_size` (low, medium, high) and
  `.allowed_domains` (at most five) in indexgap.json are passed to the web_search tool
  as `user_location.region`, `search_context_size` and `filters.allowed_domains`
  (the API-shaped `user_location` and `filters` objects are read too). Unset, the
  request is exactly what it was. Source:
  https://yandex.cloud/ru/docs/ai-studio/concepts/agents/tools/websearch.
* **GigaChat in `bots.json`** as an `unverified` entry, like xAI: Sber publishes no
  crawler name, User-Agent or address ranges, so nothing is recognised.

### Fixed

* **`User-agent: YandexAdditionalBot` now raises `yandex-additional-blocked`.** Yandex
  documents both `YandexAdditional` and `YandexAdditionalBot`, and a disallow for either
  keeps the content out of Alice AI answers (within 2–14 days); only the first was
  matched. The name is an `aliases` entry of YandexAdditional in `bots.json`
  (`aeo.ROBOTS_ALIASES`), and Content-Signal `ai-input=no` for it is counted too. Source:
  https://yandex.ru/support/webmaster/ru/adding-site/indexing-prohibition.
* **The GigaChat note in the answer-collection pack** no longer says the API "almost
  never cites sources": the GigaChat API has no web-search built-in function — its
  built-ins are text2image, get_file_content and text2model3d
  (https://developers.sber.ru/docs/ru/gigachat/guides/functions/calling-builtin-functions).
  The engine key and folder names are unchanged.

### Added — Topvisor API

* **`indexgap topvisor projects|positions|answers`** (experimental): reads the Topvisor
  API v2 directly (`TOPVISOR_API_KEY` and `TOPVISOR_USER_ID`; POST to
  `https://api.topvisor.com/v2/json/<operator>/<service>/<method>` with the `User-Id` and
  `Authorization: bearer <key>` headers). Only reads, and only with `--fetch` (or
  `--online`); without it the command prints the requests it would send.
* `topvisor projects` lists projects with their search engines and region indexes
  (`get/projects_2/projects`, `show_searchers_and_regions`).
* `topvisor positions --project-id ID [--regions 1,2] [--from] [--to]` turns
  `get/positions_2/history` (`positionsData` keyed `date:project:region index`, position
  a number or `--`) into `topvisor-positions.csv` with keyword, position, url, volume,
  date, engine, region — the file `plan --positions` and `ctr-gap --positions` read.
* `topvisor answers --project-id ID` reads the Alice AI quick answers and Google AI
  Overviews texts (`sf_ai_overview_title`, `sf_ai_overview_body`, `sf_ai_overview_links`
  of `get/keywords_2/keywords` on the last check date) into `topvisor-answers.json` for
  `cite --import-answers` (engines `alice` and `aioverview`, collected via `browser`).
* `indexgap/data/topvisor.json` records the documentation pages read and what is not yet
  checked against a live response; the Topvisor entry of `integrations --connectors` and
  `integrations` lists the direct API.

## 3.2.0 — 2026-12-14

### Added

* **`data-nosnippet-main`** (warning, indexing): more than half of a page's main text
  sits inside `data-nosnippet` (on `<span>`, `<div>` or `<section>`, the elements Google
  reads it on). The meta tags look clean, but Google can quote none of that text in a
  snippet or an AI answer: a theme or consent plugin that puts the attribute on the
  article wrapper works like a page-wide `nosnippet` for the body. A small
  `data-nosnippet` aside, text outside `<main>` and the attribute on other elements are
  not counted. A page with `nosnippet` keeps only its `nosnippet` finding.
* **`noarchive`** (warning, indexing): `noarchive` without `nocache` in
  `<meta name="robots">` or `<meta name="bingbot">`. Since September 2023 Bing keeps
  such a page out of its chat answers (now Copilot) while it stays in ordinary results;
  with `nocache` it still uses the URL, title and snippet. Google's cache is gone, so on
  most sites the directive is a leftover whose only effect is losing Copilot answers.
  `<meta name="googlebot">` is not read for it, and a `noindex` page gets only `noindex`.

Both are warnings, so `--strict` (which fails on critical findings) exits as before, and
the existing findings and their text are unchanged.

### Fixed

* **The guide's own table no longer trips `unfilled-slot` and `llm-leftover`.** The
  examples `lorem ipsum` and `Certainly! Here is…` (`Конечно! Вот…` in the Russian guide)
  are now set as code, as the other examples in that row are; `indexgap check docs`
  reported the English and Russian guide pages as unfilled templates and model leftovers.

## 3.1.0 — 2026-12-05

### Added

* **The content-gap commands are library functions too.** As `check`, `doctor` and the
  other 3.0 commands, they live in `indexgap/commands/<name>.py` with a `run(...)` that
  returns a dict, and `indexgap.api` exposes them. They print nothing (progress goes to
  `output`), return the command's JSON plus `exit_code` and `output`, and raise
  `IndexgapError` on an input error:
  * `api.diff(old, new, site=…)` — the data `diff` writes next to its report;
    `out=` writes the HTML report and JSON pair;
  * `api.ctr_gap(exports, dir=…, site=…)` — the `ctr-gap --out` JSON; `out=` writes it,
    `targets=` writes `ctr_targets.csv`;
  * `api.cite(...)` — dry run without `send=True`; `import_answers=` parses collected
    answers into the same JSON (and .md) as the command; `against=` with `baseline=`
    compares two runs;
  * `api.crawlers(import_format, files, sitemap=… | root=…, site=…)` — the
    `crawlers --json-out` JSON; `json_out=` and `out=` (CSV rows) write the files;
  * `api.portfolio(portfolio_json, reports=…, strict=…)` — the portfolio JSON; `out=`
    writes the summary report;
  * `api.status()` — the project state `indexgap status` prints: config, check summary,
    exports, markets, integrations and the next commands;
  * `api.prompts("lint" | "pack", prompts_csv, …)` — prompt-set findings, or the paste
    pack written to `out`;
  * `api.fetch(site, out_dir, …)` — downloads the live site and returns its `fetch.json`
    manifest.
* **`api.commands()` names the function behind each command** in a new `function` key
  (`"ctr_gap"` for `ctr-gap`, None when a command has no function).

The command line is unchanged: the same output byte for byte, the same exit codes and
the same files; the old `cli.*` helper names still work.

## 3.0.1 — 2026-12-05

### Fixed

* **Every name 3.0.0 removed works again, as a silent alias.** Each behaves exactly as in
  2.4.0 — same parsing, same output, same exit code — but prints no warning (the 2.4
  warnings on stderr broke scripts that capture stdout and stderr together) and is hidden
  from `--help` and the docs, which keep showing the current names. Restored:
  * `indexgap notify` — `indexgap indexnow push --source manifest`, with the 2.4 flags
    (`--key`, `--key-location`, `--key-dir`, `--out-dir`, `--write-key`, `--send`,
    `--first`, `--manifest`, `--offline`, `--yandex-recrawl`, `--site`, `--home`,
    `--config`, `--profile`) and the same output;
  * `check --gsc FILE`, `doctor --gsc FILE` — `--indexed google=FILE` (also through
    `api.check(args=[...])` and `api.doctor(args=[...])`);
  * `integrations --no-check` — accepted, no effect, as before;
  * the `product` profile — its own 2.4 definition (thresholds, AEO bounds, no page-type
    check), so `--profile product` and `"profile": "product"` give the 2.4 results; it is
    not a mapping to `saas` and is left out of `indexgap profiles`;
  * `engines --map` — prints the market map, as `indexgap markets`;
  * `--countries` (`markets`, `engines`, `maps`) — `--market`;
  * `maps --perf` — `--gbp-performance`; `timeline --perf` — `--search-performance`;
  * `cite --import` — `--import-answers`; `crawlers --import` — `--import-format`;
  * `plan --json FILE`, `crawlers --json FILE` — `--json-out FILE` (on these two commands
    `--json` takes a file path, as in 2.4);
  * `domain-check --offline FILE` — `--cdx-file FILE`; `init --key` — `--new-key`;
  * MCP arguments `countries` (`markets` tool) — `market`, and `import` (`cite_import`
    tool) — `import_answers`; they stay out of the tool schemas.
* **Policy: IndexGap does not remove commands, flags, profiles, JSON keys or finding codes.**
  A rename keeps the old name as a silent alias indefinitely. STABILITY.md states the policy
  and lists the aliases; `indexgap/stability.py` keeps them as a table of old name → new
  name (`COMMAND_ALIASES`, `FLAG_ALIASES`, `PROFILE_ALIASES`, `MCP_ARG_ALIASES`, replacing
  the `REMOVED_*` tables), and the "was removed in 3.0" error is gone.
  `INDEXGAP_NO_DEPRECATION` is still accepted.

## 3.0.0 — 2026-12-05

The planned breaking release: everything 2.3 and 2.4 deprecated "for removal in 3.0" is gone,
and the Python API no longer goes through the command line. A removed name is not silently ignored: it stops with exit code 2 and
an error that names its replacement, for example
``indexgap markets: error: `--countries` was removed in 3.0: use `--market` ``.
The table of removed names lives in `indexgap/stability.py` (`REMOVED_COMMANDS`,
`REMOVED_FLAGS`, `REMOVED_PROFILES`, `REMOVED_MCP_ARGS`), next to the deprecation mechanism,
which stays for future renames. `INDEXGAP_NO_DEPRECATION` is still accepted; with nothing
deprecated it has no effect.

### Removed

* **`indexgap notify`** → `indexgap indexnow push --source manifest` (same flags, same output;
  the pages directory goes right after `push`). Its docs page `commands/notify.html` is gone.
* **`check --gsc FILE`, `doctor --gsc FILE`** → `--indexed google=FILE`.
* **`integrations --no-check`** → nothing: it had no effect (without `--send` keys are not
  checked). Drop it.
* **The `product` profile** → `saas` (the same thresholds plus the page-type check), or `app`
  for a mobile app's site. `--profile product` or `"profile": "product"` in indexgap.json or a
  portfolio now fails with an error naming `saas`.
* **`engines --map`** → `indexgap markets`.
* **`--countries`** (`markets`, `engines`, `maps`) → `--market`.
* **`maps --perf FILE`** → `maps --gbp-performance FILE`.
* **`timeline --perf FILE`** → `timeline --search-performance FILE`.
* **`cite --import DIR`** → `cite --import-answers DIR`.
* **`crawlers --import FORMAT`** → `crawlers --import-format FORMAT`.
* **`crawlers --json FILE`, `plan --json FILE`** → `--json-out FILE`. (An exact old name is
  matched before argparse's prefix matching, so `plan --json FILE` errors instead of quietly
  becoming `--json-out`.)
* **`domain-check --offline FILE`** → `domain-check --cdx-file FILE`.
* **`init --key`** → `init --new-key`.
* **MCP arguments**: `countries` of the `markets` tool → `market`; `import` of the
  `cite_import` tool → `import_answers`. The old name returns a tool error naming the new one.
* `api.commands()` no longer lists `notify`; no command is `deprecated` in 3.0.

### Changed

* **The Python API no longer runs the command line.** The logic of `check`, `doctor`,
  `brief`, `plan`, `sitemap`, `indexnow`, `markets` and `engines` moved out of `cli.py`
  into library functions in `indexgap/commands/` that take Python arguments, return a
  dict and never print, call `sys.exit` or read `sys.argv`. `indexgap.cli` parses the
  flags, calls them and renders the same text, HTML and JSON as before (text output is
  byte-for-byte unchanged); `indexgap.api` calls them directly, with no argv, subprocess
  or stdout capture; the MCP tools `check`, `doctor`, `markets` and `sitemap` call `api`.
  The other commands still run through the command line; their behaviour is unchanged.
  * New `api` functions: `brief`, `plan`, `sitemap`, `indexnow`, `markets`, `engines`.
  * `api.check` and `api.doctor` keep their 2.4 signature and take flags as keyword
    arguments (`dataset="rows.csv"`, `no_aeo=True`, `indexed=["google=gsc.csv"]`,
    `lang=`, `env_file=`); `args=[...]` still works. An unknown keyword is a `TypeError`.
    `out="report.html"` writes the HTML report and its JSON as `--out` does; without it
    nothing is written (2.4 wrote them to a temporary directory and deleted them).
  * `output` now holds only the progress lines printed before the command's summary
    (parsed pages, warnings, notes), not the whole console text: the summary is rendered
    from the returned data. Every other key, `exit_code` included, is the same.
  * An input error (missing directory, foreign report file, bad flag in `args`) raises
    `IndexgapError` with `code` 2 and the error text at the end of `output`; the message
    is that error text instead of `indexgap check failed (exit code 2)`. A bad flag no
    longer prints argparse usage to stderr.
  * MCP `check`, `doctor`, `markets` and `sitemap`: `log` holds those progress lines
    only, and the error text on failure; `data`, `files` and `exit_code` are unchanged.
  * See STABILITY.md, "Python API".
* **Vendor pages re-read directly.** Entries that had been checked only through search
  snippets or third-party sources were re-read on the vendor's own page on 2026-12-05 and
  now carry `checked: "official-page"`:
  * `bots.json` (10): DuckDuckBot and DuckAssistBot (with the User-Agent each page quotes),
    Applebot and Applebot-Extended, YandexBot, YandexRenderResourcesBot and YandexAdditional
    (source moved to the reachable yandex.ru page; YandexBot and YandexRenderResourcesBot
    now carry the quoted User-Agent), Google-CloudVertexBot (Google's common-crawlers page:
    common-crawlers IP list and googlebot.com rDNS), 360Spider (the full User-Agent from
    so.com's spider page; 360 says its spider cannot be checked by reverse DNS, so no rDNS is
    set) and MojeekBot (rDNS `mojeek.com` and the `mojeekbot.json` IP list, both from
    Mojeek's bot page).
  * `browsers.json` (8): Huawei Browser, Tor Browser, Brave, Vivaldi, DuckDuckGo, Safari,
    Edge and Opera, with what each page does not say recorded in `checked_note`.
  * `ai_browsers.json` (3): Safari, DuckDuckGo browser, Vivaldi.
* **Corrections from those pages.**
  * Vivaldi's UA note said desktop Vivaldi has sent Chrome's UA "since 2020" and that only
    old versions keep the `Vivaldi/` token. Vivaldi's own post (2019-12-10) says the change
    came with the next release and that the full UA is still sent to Vivaldi's sites and to
    DuckDuckGo, Ecosia, Qwant and Startpage.
  * Tor Browser's source moved to the page the old `tbb-24` address now redirects to.
  * Safari's Japan choice screen is now sourced to Apple's developer page instead of the
    press; it is a search-engine choice on Safari's Start Page from iOS 26.2.
  * Opera's Google default now cites Opera's help page; the Yandex default in Russia,
    Belarus and Kazakhstan still rests only on forum moderators.
  * Apple's AI controls in `ai_browsers.json` add the `nosnippet` meta tag, which About
    Applebot names as the way to keep content out of AI answers in Siri and Apple's search.
* `tools/vendor_watch.json` watches the Applebot, DuckDuckBot, DuckAssistBot, MojeekBot and
  360 spider pages, and the Google common-crawlers and Yandex robots pages now list
  `bots.json`.

### Upgrading from 2.x

1. Run your scripts with 2.4 first: every item above printed a warning naming its
   replacement on stderr (unless `INDEXGAP_NO_DEPRECATION=1` hid it).
2. Replace `indexgap notify DIR …` with `indexgap indexnow push DIR --source manifest …`.
3. Rename the flags: `--countries` → `--market`, `--gsc F` → `--indexed google=F`,
   `maps --perf` → `--gbp-performance`, `timeline --perf` → `--search-performance`,
   `cite --import` → `--import-answers`, `crawlers --import` → `--import-format`,
   `plan`/`crawlers --json FILE` → `--json-out FILE`, `domain-check --offline` →
   `--cdx-file`, `init --key` → `--new-key`; drop `integrations --no-check`; use
   `indexgap markets` instead of `engines --map`.
4. Change `"profile": "product"` to `"saas"` (or `"app"`) in indexgap.json and portfolio
   files.
5. MCP clients: pass `market` and `import_answers` instead of `countries` and `import`.


## 2.4.0 — 2026-12-05

One flag vocabulary across the commands. Nothing is removed: every 2.3 flag still works.
The rules and the full table are in STABILITY.md, "Flag vocabulary".

### Added

* **One registry of search indexes and AI products.** New `indexgap/data/products.json`
  (source and date at the top, 70 entries): one canonical id per product — `google`, `bing`,
  `yandex`, `baidu`, `so360`, `brave`, `openai`, `anthropic`, `perplexity`, `gemini`,
  `copilot`, `xai`, `deepseek`, `alice`… — with vendor, kind (`search-index`,
  `ai-assistant`, `ai-browser`, `interface`), the engines-map index its pages come from, and
  `aliases`: the id every existing file and code table uses for it (engines_map, markets,
  bots, IndexNow, ai_referrers, ai_browsers, integrations, connectors, `cite` providers,
  answer folders, `--indexed` labels, the analytics form). Claude is `claude` to `cite` and
  `anthropic` to integrations and bots; 360 Search is `so360` in engines_map and `haosou` in
  markets; Alice AI is `alice` in answer folders and `yandex` to `cite` — all now resolve to
  one id. Ids a file holds on purpose but that name no product (SEO suites, the CDN, the
  Internet Archive) are listed under `not_products` with a reason.
* **`indexgap/products.py`**: `canonical(any_id, namespace=None)`, `get()`, `aliases()`,
  `entries()`, `same()`. A namespace settles words two files use for different products
  (`yandex` is the index; `canonical("yandex", "cite")` is Alice AI); a `cite-<provider>`
  label resolves to its provider.
* **`canonical_id` in JSON output** (new field; every existing key is unchanged): rows of
  `engines --json`, the `integrations` and connectors lists and the AI-browser table.
* **`tests/test_data_products.py`** guards against drift: every index or AI-product id in
  every registry file and code table must resolve through `products.canonical`, no alias may
  lead to two products, and the registry may hold no alias that the files no longer use.

* **JSON Schema for the report data.** `indexgap/schema/check.schema.json`,
  `doctor.schema.json` and `brief.schema.json` (draft 2020-12, shipped in the wheel and the
  sdist) describe the JSON that `check` and `doctor` write next to their HTML reports and the
  repair briefs that `brief --write` lays out as Markdown files. Keys that are always written
  are `required`; keys that appear only with a flag (`baseline`, `page_types`, `markets`,
  `china`) or are null without their input (`ai_crawlers` without `--logs`, `bot_probe`
  without `--probe-bots`, …) are marked so. Objects stay open: a minor release may add keys.
* **`indexgap.api.schema(name)`** returns the schema for `"check"`, `"doctor"` or `"brief"` as
  a fresh dict.
* **Every finding code has a stability.** `stable`, or `experimental` for the codes of the
  experimental commands (`domain-check`, `entity`, `maps`; `not-in-common-crawl` stays stable,
  since the stable `cite --common-crawl` reports it too); `Finding.stability`. `Finding.why`
  carries the documentation's "why fix it" text.
* Tests: `tests/test_cli_schema.py` runs `check`, `doctor` and `brief` on the fixture sites
  (with a dataset, sitemap, index export, baseline, `--market CN`, access logs and markets)
  and validates the output with a small stdlib-only validator.

* **`bidi-control`** (info, family "Titles, descriptions and headings"): invisible
  bidirectional control characters — LRM/RLM (U+200E, U+200F), embeddings and overrides
  (U+202A–U+202E), isolates (U+2066–U+2069) — in `<title>`, the meta description or the URL
  path. They break the snippet and copy-paste of the address; the finding names the
  characters and where they are.
* **Hijri dates against the dataset.** A Hijri date on a page (`15 رمضان 1447 هـ`, or
  `15/9/1447 هـ`) is converted with the tabular Islamic calendar (Kuwaiti algorithm, new
  stdlib-only `indexgap/hijri.py`) and compared with the full Gregorian date of the row's
  column, with a tolerance of ±1 day (`hijri.TOLERANCE_DAYS`): the start of a month
  depends on moon sighting and the country's calendar. A mismatch beyond the tolerance goes
  to `check-by-eye` with the Gregorian equivalent. An uncertain conversion — an ambiguous
  month (`ربيع` without الأول/الآخر), a day the tabular month does not have, a year outside
  1300–1600 AH, numeric dates without `هـ` — is never reported. Arabic words for deadline,
  founded, opened and expires now bind a date to its column.
* **Opt-in slugs for non-Latin keys.** `"slug": {"transliterate": true}` in indexgap.json
  (or `slugify(..., transliterate=True)`) transliterates Greek, Georgian and Armenian
  (Cyrillic always was); `"slug": {"native": true}` (or `native=True`) keeps Arabic,
  Chinese, Japanese, Korean and Thai letters as they are — percent-encoded in the URL —
  instead of `p-<hash>`. `plan` reads the setting itself; the fact check matches pages built
  with such slugs. **The default slug is byte-identical to 2.3.0.** `slug` is a known
  indexgap.json key.
* **`indexgap/intent.py`**: one query-intent engine (ordered rules: label, pattern,
  exception) with two label schemes — `funnel` for `plan` (transactional, commercial,
  informational) and `page` for `ctr-gap` and page types (the `page_types.json` intents).
* **`--online`** on every command that has a network read: it turns on all of that
  command's reads at once and never sends anything. `doctor`: `--live`, `--probe-bots`,
  `--probe-robots`, `--verify-bots`; `indexnow`, `bing`, `cite`, `listings`, `entity`,
  `maps`, `domain-check`: `--fetch`; `integrations`: the key check (`--send`, which there
  only reads). The fine-grained flags keep working as before. `--send` stays the only flag
  that writes to an outside service.
* **`--market`** in `markets`, `engines` and `maps` (it already existed in `doctor`): country
  codes, comma lists, aliases (`KSA`, `UAE`) and the `ARAB` and `GCC` groups, repeatable;
  `"markets"` in indexgap.json stays the default. `doctor --market` now expands the groups
  and aliases the same way.
* New names where one flag name meant two things: `maps --gbp-performance` (Business
  Profile Performance API) and `timeline --search-performance` (Performance → Pages
  exports) for `--perf`; `cite --import-answers` (answers to score) and
  `crawlers --import-format` (export format) for `--import`; `plan --json-out` and
  `crawlers --json-out` (a JSON file) for `--json`, which elsewhere prints JSON to stdout;
  `domain-check --cdx-file` (a saved CDX response) for `--offline`, which elsewhere means
  "use the built-in participant list"; `init --new-key` for `init --key`, which elsewhere
  takes a key value.
* MCP: `online` on `doctor`, `cite_import` and `listings` (needs `send: true`, like the
  other network arguments); `market` on `markets` (`countries` is still accepted). The
  tools pass the new flag names.
* `tests/test_cli_flags.py`: every 2.3 flag still parses to the same destination, `--online`
  enables exactly the documented reads, deprecated names warn on stderr only, and a guard
  that no flag name has two shapes outside a short list of explained exceptions.

### Changed

* **One findings table.** Everything about a finding code — family, weight, scope
  (page or site), stability, help, fix and the documentation's "why" — is one record in
  `indexgap.findings.TABLE`. It used to be spread over `checks.CODE_WEIGHT`,
  `report.CODE_HELP`, `repair.FIX`, `repair.SITE_LEVEL`, `findings.FAMILIES` and the `WHY`
  table of `tools/build_docs.py`. The old names stay as read-only views of the table, so
  every importer works unchanged; `report.DIFF_HELP` is the view of the `deploy` family. The
  English text of `help` and `fix` moved to `indexgap/locale/en/findings.py`. The
  documentation site is byte-identical.

### Fixed

* `engines`: a measurement now counts for an index when its name and the interface's name
  differ only by file — `--indexed cite-openai=…` or a `cite` run with `brave-answers`
  marked nothing measured, because the interfaces list `openai`, `chatgpt` and `brave`.
* `engines`: the "measure answers" hint named providers `cite` does not know
  (`indexgap cite --provider chatgpt` for Bing, `--provider brave` for Brave); it now names
  a real `cite` provider (`openai`, `claude`).
* **Riyal, dinar, dirham and جنيه are no longer silently one country's currency.** `ريال`
  (and its case forms, `riyal`, `﷼`) was always SAR, `درهم` always AED, `جنيه` always EGP.
  Now the page context decides, in this order: one explicit currency of the family on the
  page (`QAR`, `ر.ق`, `ريال قطري`, "Omani rial"), the region of `lang` (`ar-QA`), the region
  of the page's own hreflang, the project's `markets` in indexgap.json (read by the fact
  check itself). Still ambiguous, the price is "riyal, country unknown" and is compared only
  with data rows that name a currency of that family; explicit `SAR` and `QAR` are different
  currencies. The same rule applies to دينار (KWD/BHD/JOD/IQD/DZD/TND/LYD), درهم (AED/MAD)
  and جنيه (EGP/SDG/SSP/GBP), and in `fact-drift` an unresolved riyal of a translation meets
  the single riyal currency of the original.
* **Arabic comparison keys fold ة→ه and ى→ي, and Persian/Urdu ی and ک to ي and ك**, on top
  of the alef forms, harakat and tatweel: duplicate titles and descriptions, title vs H1,
  near-duplicates and the intent key of `plan`. Displayed text is never changed.
* **One query-intent implementation.** `generate.query_intent` and
  `pagetypes.query_intent` were two implementations with their own rules; both are now thin
  wrappers over `intent.query_intent`, and every command prints the same labels as before
  (pinned by a fixed list of queries in `tests/test_pages_scripts.py`).

### Deprecated (removed in 3.0)

* `--countries` in `markets`, `engines`, `maps` → `--market`.
* `maps --perf` → `--gbp-performance`; `timeline --perf` → `--search-performance`.
* `cite --import` → `--import-answers`; `crawlers --import` → `--import-format`.
* `plan --json FILE`, `crawlers --json FILE` → `--json-out FILE`.
* `domain-check --offline FILE` → `--cdx-file FILE`.
* `init --key` → `init --new-key`.

Each old name works exactly as before and prints one warning per run to stderr (stdout and
`--json` output stay clean); `INDEXGAP_NO_DEPRECATION=1` hides it. Help shows only the new
names.


## 2.3.0 — 2026-12-05

### Added

* **Ordinary browsers as a traffic source.** New registry `indexgap/data/browsers.json`
  (source and date at the top, 63 entries): major browsers (Chrome, Safari, Edge, Firefox,
  Samsung Internet, Opera, Opera Mini, Opera GX, Brave, Vivaldi, the DuckDuckGo browser,
  Arc/Dia), legacy ones (Internet Explorer 11, retired 2022-06-15, with IE mode in Edge
  supported through at least 2029 — an IE visitor searches through Edge and Bing; Edge
  Legacy; Opera Presto), Linux and open-source ones (Chromium distribution builds, Firefox
  ESR, LibreWolf, Waterfox, Pale Moon, GNOME Web, Konqueror, Falkon, Midori, qutebrowser,
  Tor Browser, Mullvad Browser), regional ones (Yandex Browser, UC, QQ, 360, Sogou, Quark,
  Huawei, Xiaomi, vivo, OPPO, Naver Whale, Cốc Cốc, Seznam, Atom, Ecosia, Puffin, KaiOS,
  Amazon Silk) and in-app browsers (Facebook, Instagram, Messenger, WeChat, TikTok, LINE,
  KakaoTalk, NAVER app, Snapchat, X, LinkedIn, Pinterest, VK, the Google app, Telegram,
  WhatsApp, generic Android and iOS WebViews). Each entry has engine, platforms, regions,
  status, default search by region as engines-map index ids (including the new Petal,
  Sogou, 360, Shenma and Daum indexes; Ecosia splits between Staan in FR/DE and Bing),
  native search surfaces with the crawlers that feed them (Safari Suggestions, Siri
  Suggestions and Spotlight → Applebot), a User-Agent pattern or the browser it hides as, a
  link to `ai_browsers.json`, sources and `checked` (official-page, official-page-search,
  secondary).
* **`indexgap/browsers.py`**: `classify(user_agent)` (in-app browsers first, Safari last),
  `default_search()` / `default_index()` by country (country → EEA → worldwide), and the
  visitors' summary.
* **`doctor --logs`: visitors' browsers.** A short block with the top browsers of people's
  page requests, the share of in-app browsers (no search, often no referrer, so "direct" in
  analytics) and, when it is not all Google, the indexes those browsers search by default.
  With exactly one market in `indexgap.json` its country picks the regional default. JSON
  key `visitor_browsers`; `read_logs` returns the raw counts as `people_browsers`.

* **Arabic-speaking markets.** `markets.json` gains SA, AE, EG, QA, KW, BH, OM, JO, MA, DZ,
  TN, IQ and LB (StatCounter, 2026-06…2026-09, approximate), each with a note that Persian
  and Urdu share the script, and the aliases `KSA` and `UAE`. New market groups:
  `--countries ARAB` expands to all thirteen, `--countries GCC` to the Gulf states. Also new:
  TW (Bing ≈19% with Yahoo! 奇摩, so Bing is required), HK, IN, UA and NG. CN is rewritten
  with ranges and 360 Search (Haosou) and Sogou; StatCounter's Yandex share in CN is left out
  as a measurement artefact, and the note says why. KR gains Daum.
* **Regional and independent indexes.** `engines_map.json` adds `petal` (Petal Search),
  `sogou`, `so360` (360 Search), `shenma` (Shenma / Quark) and `daum`, with their
  interfaces (WeChat search, UC Browser, Quark, Huawei Browser). Each has a `webmaster`
  field naming its console; the table prints it on rows that are not green, because
  IndexGap cannot read that console's export yet. New scope `independent` for `mojeek` and
  `yep`: they are listed and never required. Ecosia is split between Bing (worldwide) and
  Staan (FR, DE); Startpage and Yahoo! 奇摩 are mapped to their indexes.
* **Crawlers.** `bots.json` adds PetalBot, Sogou web spider, 360Spider, YisouSpider and
  Daumoa (`checked: not-verified`, no IP lists or rDNS), and AhrefsBot and YepBot
  (`official-page-search`, 2026-12-05; AhrefsBot also crawls for Yep). `index_of_bot` falls
  back to the registry's `index` field for bots whose index lists none.
* **`rtl-no-dir`.** An Arabic, Persian, Urdu, Hebrew or other right-to-left page (by its
  `lang`, or by its text when there is no `lang`) without `dir="rtl"` on `<html>` or the
  text's container, or with `dir="ltr"` on `<html>`, is a warning.
* **hreflang.** Alpha-3 regions (`ar-KSA`, `en-UAE`, `ar-EGY`) get the alpha-2 fix; a
  language repeated as a region (`ar-AR` targets Argentina, `bn-BN` Brunei) is flagged as a
  Facebook locale; `no` and `nb` (or `zh-Hant-TW` and `zh-TW`) pointing at different URLs
  get a note that they address the same readers.
* **Arabic currencies.** KWD, BHD, OMR, JOD, IQD, DZD, TND, LBP, LYD, YER and SYP are read
  as prices, as are the Arabic words (ريال, درهم, دينار, جنيه and their case forms) and
  abbreviations (د.إ, ر.س, ج.م, د.ك …); `120 د.إ` on a page and `AED 120` in data are one
  fact. `MAD` counts only in capitals.
* **Dates.** Arabic month names (Gulf/Egyptian, Levantine, Maghreb sets) with Western or
  Arabic-Indic digits, Dutch and Czech months are read as dates on pages; Hijri months and
  `هـ` are not read as facts.

* **Stability labels.** Every command is stable, experimental or deprecated, as described
  in the new `STABILITY.md`: stable commands, flags, JSON keys and finding codes do not
  change or disappear within 2.x; experimental ones may change in a minor release.
  Experimental: `analytics`, `domain-check`, `entity`, `listings`, `maps`, `timeline`. The
  label is shown in `indexgap --help`, in the command's own `--help`, in the new
  `api.commands()` (`name`, `stability`, `replacement`) and in the MCP tool list
  (`_meta["indexgap/stability"]`, plus a note in the description of experimental tools).

### Changed

* **README rewritten around a new positioning.** "IndexGap finds what keeps your pages out
  of search and AI indexes — and tells you exactly what to fix" replaces "lint your
  programmatic SEO pipeline". `README.md` and `README.ru.md` are now short and share one
  structure: install, a quick start along the main workflow (`check` → `brief` → fix →
  `diff` → `sitemap` / `indexnow` → `doctor`), six things it finds, the search engines, AI
  surfaces and markets covered (including the Arabic-speaking markets), CI and agents, the
  commands with an experimental group (`domain-check`, `analytics`, `listings`, `entity`,
  `maps`, `timeline`) and `notify` marked deprecated, stability, what it does not do, and
  links. Detail that no longer fits moved to the guides.
* **Guides reorganised.** In `tools/guide/en.md` the "What it does not claim" section held
  most of the AI-visibility material; it now lives in "AI search, honestly" (cite and
  prompts, the brand off the site, crawlers, AI browsers and visitors in the logs, AI
  visits in analytics), keys move to "Keys and connectors", rank-tracker exports to "Demand
  without a page", `domain-check` to its own section, and China, run history and
  `doctor --baseline` to the funnel. "What it does not claim" is short again. The Russian
  guide gets the same split and the same section order; the install sections gain the demo,
  `init`, `status` and project defaults from the old READMEs.
* The `indexgap-aeo-fix` skill is shorter and produces a ranked list of gaps — what is
  missing, on which page, the evidence from the report and the fix — instead of telling
  the agent to write answer pages, comparison pages or messages to third-party sites.
* `init --key` and the `ai-never-crawled` fix suggest `indexgap indexnow push --source
  manifest` instead of `notify`. `indexgap profiles` marks `product` as deprecated.
* `init` picks `saas` instead of the deprecated `product` for a small all-HTML site, so the
  page-type check now runs there. The agent skills and the docs site say `indexnow push`
  instead of `notify`.
* The China demand note of `doctor --market CN` and the keyword-grouping examples are
  niche-neutral.
* Tests reorganised by topic (`tests/README.md`): 175 files, most named after the release
  that added them, are now 65 topic files (`test_pages_*`, `test_facts_*`, `test_index_*`,
  `test_submit_*`, `test_ai_*`, `test_demand_*`, `test_cli_*`, `test_storage_*`,
  `test_report_*`, `test_data_*`). No test logic changed; the suite runs the same 3 625 tests.

### Deprecated

Each keeps working until 3.0 and prints one warning per run to stderr (never stdout, so
JSON stays parseable) naming the replacement; `INDEXGAP_NO_DEPRECATION=1` hides them.

* `indexgap notify` → `indexgap indexnow push --source manifest` (same flags and output).
* `check --gsc FILE` and `doctor --gsc FILE` → `--indexed google=FILE`.
* `integrations --no-check` → drop it; it has no effect.
* The `product` profile → `saas` (same thresholds plus the page-type check), or `app` for
  a mobile app's site. Applies to `--profile`, `"profile"` in `indexgap.json` and
  portfolio projects.
* `engines --map` → `indexgap markets`.

### Fixed

* `indexgap <command> --help` printed the empty group headers of the top-level help
  ("Every day:", "Indexing:", "AI visibility:", "Setup:", "One-off:"). Command help is
  plain argparse help again, with positional arguments in their own section.
* Before Python 3.13 a directory written after the flags
  (`indexgap indexnow push --source manifest ./public`) was rejected as an unrecognised
  argument. Late optional positionals are now filled on every Python version.
* A date written with a month name (`15 марта 2026`, `2026年3月15日`) in a data cell was read
  as a number, and the page's date was compared with it as a figure.
* Titles and descriptions that differ only in harakat, hamza on alef or tatweel were not
  reported as duplicates, and the same H1 with diacritics counted as different from the
  title.
* The Arabic currency abbreviations split on their dot, so a price with `د.إ` was never
  compared.


## 2.2.0 — 2026-12-05

### Added

* **Mainstream browsers with AI in the AI-browser registry.** `indexgap/data/ai_browsers.json`
  gains eight entries, each with sources, the date the pages were read (2026-12-05) and how
  they were checked: Firefox (sidebar chatbot that is the provider's own site, Link
  Previews, Smart Window searching through Exa, Perplexity as a search option), Yandex
  Browser with Alice AI (summaries and page questions; Yandex index, `YandexAdditional` in
  robots.txt, `cite --provider yandex`; read from Yandex's own help pages), Safari with
  Apple Intelligence (Reader summaries; Applebot and Applebot-Extended), Samsung Internet
  with Browsing Assist (Perplexity APIs), Opera One / GX with Opera AI (formerly Aria; Opera
  Neon stays separate), the DuckDuckGo browser with Duck.ai (DuckAssistBot, Bing links),
  Kagi Orion, and Vivaldi, recorded with status `no-ai` because it decided against an AI
  surface. Pages that could only be read through a search index are marked
  `checked: official-page-search` with a note naming the hosts. New fields: `kind:
  assistant` for a browser whose AI answers about the open page or searches and does not
  browse on its own (such browsers are left out of the "indistinguishable from a person"
  line of `doctor --logs`), and `bots`, the crawlers in `bots.json` behind an entry's
  answers. The doctor documentation table shows them next to the index.
* **`duck.ai` referrer.** Clicks from Duck.ai count as AI visits in logs, the GA4 regex and
  the Yandex Metrica segment (from analytics guides; DuckDuckGo does not document it).
* **Answer folders `aria`, `duckai` and `kagi`** for Opera AI, Duck.ai and Kagi Assistant;
  `yandex-browser` and `yabrowser` fold into `alice`.
* **Vendor watch:** Yandex Browser summaries, Yandex Webmaster's Alice AI opt-out, Firefox AI
  chatbot and Duck.ai help pages.

## 2.1.0 — 2026-12-05

Map and rank-tracker imports, new structured-data checks (jobs, video, news sitemap,
returns and shipping), the full Google AI Overviews and AI Mode language and country
lists, and less duplicated code inside: one log reader, one table reader, `notify`
folded into `indexnow push`, a faster start. Commands and output stay the same.

### Added

* **`maps --stats`: Yandex Business, Apple Business Connect and 2GIS exports.** The
  statistics export of each console (Yandex Business: a chart's Excel download; Apple
  Business Connect: the Insights CSV; 2GIS: the personal-cabinet statistics) is read
  next to the Google Business Profile `--perf` response and printed in one table per
  map: views on Maps, calls, directions, website clicks, period. None of the three
  vendors documents the file's columns, so the metrics are found by RU/EN aliases
  (metrics in columns or in rows; a "Total"/"Итого" row is not counted twice); the
  aliases, the vendor page and the date of the check are in `perf` of each map in
  `indexgap/data/maps.json` with `"confirmed": false`, and the output says so. The map
  is recognised by words in the file or its name; a label (`yandex=`, `apple=`,
  `2gis=`) wins. `maps --json`/`--out` carry the rows under `stats`.
* **`plan --positions` and `ctr-gap --positions`: rank-tracker exports.** Position,
  ranking URL and volume from Topvisor, Semrush Position Tracking, Ahrefs Rank Tracker,
  SE Ranking, Serpstat, SISTRIX or Keys.so become a gap view: keywords and volume per
  position band (1–3, 4–10, 11–20, 21–100, not ranking), keywords close to the top and
  demand without a position. `plan` can take the tracker export instead of a dataset
  and warns when a page already ranks in the top 20 for a planned keyword; `ctr-gap`
  adds tracker URLs missing from the build and top-20 keywords without Search Console
  impressions. Tracker rows never enter the CTR curve. The tracker is recognised by its
  header or file name, a label (`--positions semrush=file.csv`) wins, and an
  unrecognised file is a clear error listing the known labels. Positions by date in
  columns (Topvisor, Semrush `_YYYYMMDD` / `_landing`) are reduced to the latest date.
  New reference file `indexgap/data/trackers.json`: only the Ahrefs Rank Tracker format
  (API v3 `rank-tracker/overview`) is confirmed; the others are read by aliases and
  marked unconfirmed, with the page and date used. `integrations --connectors` lists the
  new `plan --positions` feed for these trackers.
* **Structured data a page type calls for** (`check --profile …`, family *Business types*).
  Rules and the Google Search Central pages they come from are in the new
  `indexgap/data/structured_data.json`, with the date they were read.
  * `job-markup-missing`: a JobPosting without a required property (title, description,
    datePosted, hiringOrganization, jobLocation — or applicantLocationRequirements with
    jobLocationType TELECOMMUTE for a remote job), several JobPosting objects on one page,
    or a job the page text calls filled whose validThrough is absent or in the future
    (warnings); a single-job page below a careers or jobs section with an apply button or an
    applicant-tracking link and no markup (info). Runs for every business profile.
  * `video-markup-missing`: a page with a real player (`<video controls>` or an `<iframe>` of
    a known video host) and no VideoObject (info), VideoObject without name, thumbnailUrl or
    uploadDate (warning), or with neither contentUrl nor embedUrl (info). The word "video",
    a link to YouTube or a muted background video does not count.
  * `news-sitemap`: a news sitemap that breaks Google's rules — missing
    `<news:name>`/`<news:language>`/`<news:publication_date>`/`<news:title>`, a language
    that is not ISO 639 (zh-cn and zh-tw allowed), a non-W3C date, more than one
    `<news:news>` per `<url>` or more than 1,000 per file (warning); articles older than two
    days (info); no news sitemap at all for the media profile when the site has NewsArticle
    markup or a news section (info). `check` reads `--sitemap`, or the build's sitemap.xml
    and any `*news*.xml` next to it; `doctor.read_sitemaps` now returns the `<news:news>`
    entries per file under `news`.
  * `merchant-policy-missing`: for the ecommerce and marketplace profiles, product pages
    whose Offer has neither hasMerchantReturnPolicy nor shippingDetails while no page carries
    an organization-level policy (Organization.hasMerchantReturnPolicy,
    hasShippingService); one site-level info finding, acceptable through ignore when the
    policies live in Merchant Center.
* **Google AI features by country.** `indexgap/data/google_ai.json` lists the countries and
  territories of AI Overviews and AI Mode; `ai_languages.available_in(feature, country)`
  answers for one ISO 3166-1 code, and the doctor block names the project's `"markets"`
  where neither feature is listed (no finding: it is a fact about the market).

### Changed

* **`notify` is now `indexnow push --source manifest`.** Both run one implementation;
  `indexgap notify` stays as an alias with the same flags, output and exit codes, so
  existing scripts keep working. `indexnow push` gained `--source manifest` and the
  manifest flags (`root`, `--manifest`, `--key-location`, `--out-dir`, `--write-key`,
  `--offline`, `--yandex-recrawl`).
* **One access-log reader.** Opening, decompressing and parsing server logs (combined
  nginx/Apache and JSON lines) moved to the new `indexgap.accesslog` module; `doctor
  --logs`, `crawlers`, `engines map` and `crawlers --import` all go through it.
  `crawlers.parse_line` and `crawlers.log_time` still work.
* **`build_parser` is split** into one builder per command group (setup, build,
  submit, visibility, indexing). Flags, help text and command order are unchanged.
* **One table reader.** Encoding, BOM and delimiter detection for CSV exports moved to
  the new `indexgap.tabular` module, used by datasets, index exports (including tables
  inside a Search Console ZIP), `prompts.csv`, link exports for `domain-check` and the
  common CSV of `crawlers --import raw`. Bytes are decoded by the same rules as pages
  (`core.decode_bytes`, split out of `core.read_text`).
* **Faster start.** The large regular expressions in `indexgap.content` and `indexgap.aeo`
  (numbers in every script, currencies, dates, units) are compiled on first use instead
  of at import, through a small cached helper (`indexgap.lazyre`). Importing
  `indexgap.content` takes about 40 ms instead of about 78 ms; commands that never read
  numbers off a page no longer pay for them. Matching is unchanged.
* **The English dictionary loads on demand.** `indexgap.locale.en` is imported at the
  first string actually printed in English, not when the language is chosen. Russian
  output never loads it.
* **AI Overviews and AI Mode languages are the full official lists.** `google_ai.json` now
  copies the availability sections of Google's help pages (answer 14901683 for AI
  Overviews, 16011537 for AI Mode) read on 2026-12-05: 98 language names (96 codes) for
  each feature, up from 24 languages for AI Overviews and 49 for AI Mode taken from
  announcements, and 248 countries and territories for each. `verified` is
  `official-list` instead of `partial`; launch months from Google's announcements are kept,
  other languages are marked `help`. The text of `google-ai-language-unconfirmed` now says
  the language was not on the help pages on the data date.

### Fixed

* **Access logs with a BOM:** the first JSON line was dropped, and in a combined log the
  BOM stuck to the first client address, in `doctor --logs`, `crawlers` and `engines map`
  (only `crawlers --import` stripped it).
* **Gzip-compressed logs without the `.gz` extension** (`access.log.1` from some
  rotations) are recognised by their first bytes instead of being read as garbage.
* **A truncated `.gz` export in `crawlers --import`** gave a traceback; it now gives the
  same "damaged or truncated" message as `doctor --logs`.
* **`crawlers --import raw` rejected its own common CSV** (`date,bot,url,status`) when
  Excel saved it with `;` or as UTF-16 ("Unicode text"); both are read now, as are
  UTF-16 access logs with a BOM.
* **A UTF-16 table inside a ZIP export** (Search Console export re-saved by Excel) was
  decoded as cp1251 with a garbled header row in `doctor --indexed` and the Search
  Console reader; zip members now go through the same decoder as files, which also
  tells cp1252 from cp1251 instead of always guessing cp1251.
* **`prompts.csv` and `domain-check` link exports** picked the delimiter by counting it
  in the header only and did not know `|`; they now detect it like datasets and index
  exports do.
* **Tests run from the unpacked sdist.** The tests that read repository-only files
  (`action.yml`, `docs/`, `.github/workflows/`) are skipped with a reason when run from
  the source archive, instead of failing. In a git checkout they still run, and a missing
  page still fails. Registry assertions that sat in the same tests as a docs check were
  split out, so they keep running from the sdist too.
* **`indexgap mcp` warns when started from the home directory or the filesystem root**
  without `INDEXGAP_MCP_ROOTS`: then every file under that folder is "inside the
  project". The warning is printed once, to stderr; stdout stays the JSON-RPC channel.


## 2.0.0 — 2026-12-04

2.0 is the first release that treats IndexGap as a full library rather than a set of
commands: one registry of indexes behind every AI and search interface, the bot registry
and reference data as dated JSON, a key store, skills and an MCP server that install
without the repository, and a stable Python API. Most 1.x commands work unchanged; the
behaviour changes are listed under *Upgrading from 1.x*.

### Security

* **MCP server reads and writes only inside the project.** Path arguments (`root`,
  `dataset`, `indexed`, `logs`, `import`, `prompts`, `brand` given as a file, …) and
  `out_dir` must lie inside the folder the server starts in, or in a folder listed in the
  new `INDEXGAP_MCP_ROOTS` variable (separated like `PATH`). Symbolic links and `..` are
  resolved first. Before, a model fed a hostile page could ask `cite_import` or
  `prompts_lint` to read any file and got its text back. The key store and `.env` files
  are refused even inside the project. *Upgrading:* a client that passes exports from
  another folder (Downloads, a shared drive) sets `INDEXGAP_MCP_ROOTS` in the server's
  `env`.
* **Key values stay out of files and MCP results.** JSON written by any command and every
  MCP result pass through the key mask (`***`), and `cite --send` masks provider errors
  before they reach `errors`: a provider that echoed the key in a 401 body put it in the
  saved measurement. Only variables named like keys (`…_KEY`, `…_TOKEN`, `…_SECRET`,
  `…_PASSWORD`) are masked there, so a `SITE_URL` from `.env` stays readable; the public
  `INDEXNOW_KEY` is not masked.
* **Reports are written atomically and never through a symbolic link.** HTML and JSON
  reports, CSV exports, sitemap shards, the publish manifest, the IndexNow key file,
  `indexgap.json` rewrites, `domain-check --save` and the trend page go to a temporary
  file beside the target and are renamed over it. A link planted under a report's name
  (`indexgap-check.html → ~/.bashrc`, or a dangling one) is replaced instead of written
  through. A rewritten file keeps its permissions. *Upgrading:* if you deliberately kept
  a report as a symlink into another folder, the link is now replaced by the file.
* **CSV formula injection.** Every CSV the package writes (`crawlers --out`,
  `ctr-gap --targets`, `timeline`, `listings`, `bing pull`, facts targets) prefixes a
  text cell that starts with `=`, `+`, `-`, `@`, tab or CR with `'`, so a User-Agent or a
  Search Console query like `=HYPERLINK(…)` is not run as a formula when the file is
  opened in Excel, LibreOffice or Google Sheets. Numbers such as `-3` are unchanged.
* The IndexNow registry cache no longer falls back to the shared temporary folder when
  `~/.cache/indexgap` cannot be created (another user could plant the file there); the
  registry is simply not cached. The cache folder is created 0700.
* `ctr-gap --out` refuses to overwrite a file that is not IndexGap data, like every other
  `--out`, and checks it before reading the exports. Its JSON now carries the `_indexgap`
  and `schema` keys of the other reports.

### Upgrading from 1.x

* `Google-Agent` and `Claude-Agent` and requests signed with `Signature-Agent` are no
  longer counted as crawlers in `doctor --logs`; they are a separate group,
  `ai_browser_agents` in the JSON.
* `es-419` and other UN M.49 region codes are now `hreflang-bad-code` (Google does not
  support them). Fix the codes or add the finding to `ignore`.
* `slugify` transliterates Cyrillic letters Russian does not have (Ukrainian,
  Belarusian, Serbian, Kazakh…): generated addresses for those languages change.
* Keys are read through one resolver: environment first, then the project's env file,
  then `~/.config/indexgap/keys.env`. A key set in the environment still wins.
* `notify --key` is optional: the key comes from `"indexnow"` in `indexgap.json`, then
  from `INDEXNOW_KEY` in the environment or the key store.
* `indexgap integrations setup` checks the entered keys over the network only with
  `--send` (the package rule: network only with an explicit flag). `--no-check` is
  still accepted and does nothing.
* Findings are sorted by one `weight()`; 44 codes that had no weight (among them
  `robots-blocks-all`, `js-shell`, `ai-crawler-blocked`) now sort by importance
  instead of last, so template risk and report order change for them.
* The bot registry lives in `indexgap/data/bots.json`. `crawlers.BOTS` is still there,
  built from it; `crawlers.registry()` returns the full entries (index, source_url,
  verified_at).
* `indexgap` with no command prints the project status (the same as `indexgap status`)
  and exits 0 instead of an argparse error. Scripts that relied on the error should
  call `indexgap --help`.
* `--lang` and `--env-file` are listed once, in `indexgap --help`; they still work
  after any command. The deprecated `check --gsc`, `doctor --gsc` and
  `integrations --no-check` are hidden from `--help` and still accepted.
* `entity`, `listings`, `maps` and `cite --import` take `--brand` from `"brand"` in
  `indexgap.json` or a `brand.json` next to it, and say so; `doctor` takes the build's
  `sitemap.xml` when `--sitemap` is not given. Pass the flag to use another one.
* A broken reference file passed by path (`china.load_blocked_hosts(path)`,
  `aeo_hosts.load(path)`) raises `SourceError` with the file named, like every other
  reference loader; the integrations and connectors registries still come back empty.
* Removed unused internals: `engines.guess_engine`, `engines.parse_source`,
  `engines.EXPORT_SIGNATURES`, `engines.KNOWN_ENGINES`, `hreflang.urlsplit_safe`,
  `core.open_text`, `markets.wordstat_note`. Nothing in the package or the public API
  used them.
* The PyPI page is a short `README.pypi.md`; the long README moved to the guide
  (`docs/guide.html`, `docs/guide.ru.html`). The sdist no longer carries
  `tools/vendor_watch_state.json` and `tools/assets/og.png`.

### Added

#### Indexes, not interfaces

* **`indexgap/data/engines_map.json`**: one registry of indexes (google, bing,
  brave, perplexity, xai, apple, meta, yandex, naver, seznam, staan, baidu, plus
  mailru and Cốc Cốc) and of the interfaces that answer from them, each with
  its index, markets, levers (webmaster / indexnow / robots / api), bot
  User-Agents and how its answers are measured (api / export / logs / none).
  Every index names the vendor page its bots come from (`source_url`); where
  no crawler was verified (Brave, xAI, Staan) the list is empty and says so.
  A `crawlers.BOTS` entry with an `index` field overrides the registry's bot
  list. `markets` takes index titles, consoles and the surface → index table
  from it.
* **`indexgap engines`**: index coverage per project. For every index of the
  project — the global ones, and the regional ones the markets give a share —
  four facts from the run: a console export (`--indexed`, or the markets block
  of a `--doctor` JSON), the index's main bot allowed by robots.txt, the bot in
  the logs (`--logs`, the `ai_crawlers` section of `--doctor`, or `--visits`: a
  JSON list of rows `{date, bot, index, url, status}`, or an object with them
  under `rows`), and measured answers (`--cite`). Green when every applicable
  fact holds, red when none does or the bot is blocked in robots.txt or by the
  CDN (`bot_probe` and `bot-blocked-cdn` from the doctor JSON), amber in
  between, with one action for today per index. `--portfolio`, `--json`,
  `--strict`. No network.
* **`index-uncovered`** (warning for global indexes and for regional ones with
  10% or more in a project market, info otherwise; site level) and
  **`no-measure`** (info, site level).
* **`portfolio`**: an "indexes green/total" column in the console, the HTML
  cards and the JSON (`indexes`). Projects take the new fields `markets`,
  `doctor`, `cite`, `visits` and `logs`, and `indexed` is now used; coverage
  findings enter a project only when it was given facts.
* **Skill `indexgap-engines`**: which indexes are red on which project and what
  to do today.
* **Markets** JP (Google with Yahoo! JAPAN on Google's index, Bing), KR (Naver),
  CZ (Seznam), FR and DE (Qwant on Staan, Ecosia), VN (Google, Cốc Cốc). Their
  shares were read from StatCounter's figures as quoted by a web search,
  because gs.statcounter.com could not be opened directly; they are marked
  `approx` and each says in its note what was inferred.
* **`indexgap markets --countries RU,KZ`**: the search engines of each country
  with their shares and month (StatCounter, `indexgap/data/markets.json`: RU,
  KZ, BY, UZ, TR, CN, US and worldwide), the consoles the markets require (an
  index with 10% of searches or more in at least one market; Yahoo and
  DuckDuckGo count toward Bing's index) and the surface → index table: Bing for
  Copilot, Yahoo, DuckDuckGo, Ecosia and partly ChatGPT, Brave for Claude,
  Perplexity's own index, Yandex for Alice AI (almost only the top ten),
  Google for Gemini, AI Overviews and AI Mode, Baidu for ERNIE. `--json` prints
  the same as data. Without `--countries` the command reads `markets` from
  `indexgap.json`. No network.
* **`"markets"` in `indexgap.json`** (`["RU", "KZ"]`): `doctor` adds a
  "non-Google layer" block — which consoles have an `--indexed` export in the
  run (a Copilot AI Performance export counts as Bing's console) and which are
  missing — and the JSON carries it under `markets`.
* **`market-engine-missing`** (warning, site level): a market of the project
  has an index with 10% of searches or more and the run has no export from its
  console — Kazakhstan without Yandex, say.
* **`yandex-additional-blocked`** (warning, site level): robots.txt blocks
  YandexAdditional, so the site's material stays out of Alice AI's answers.
  It replaces `ai-crawler-blocked` for that line instead of adding to it.
* **`notify --yandex-recrawl`**: with `--send`, the changed URLs also go to the
  Yandex Webmaster recrawl queue (`host-recrawl`), within the site's daily
  quota read from the API (`recrawl/quota`) on every run. The OAuth token comes
  from `YANDEX_WEBMASTER_TOKEN` only; a missing token stops the run before
  IndexNow. The dry run says how many URLs would be queued and that it is
  free.
* **Wordstat reference** in `sources`: Wordstat in Yandex Cloud Search API,
  about 20 RUB per 1,000 requests, 100 an hour and 1,000 a day
  (`indexgap/data/yandex.json`, dated), printed by `markets` for Yandex
  markets, and a plain-words explanation for the 509 the Direct API's Wordstat
  methods return since 2026-10-18.
* **Baiduspider** in `crawlers.BOTS` (search), with its documented User-Agent
  strings and reverse-DNS verification against `*.baidu.com` and `*.baidu.jp`
  for `doctor --verify-bots`.

#### Getting pages in: IndexNow and Bing Webmaster

* **`indexgap indexnow setup`**: a new IndexNow key for a project, the key file
  (`<key>.txt`) in `public/` or `static/` next to `indexgap.json` (or
  `--key-dir`), and `"indexnow": {"key", "key_dir", "sitemap"}` written into
  `indexgap.json`. `--portfolio portfolio.json` does it for every project, each
  with its own key; a project already set up is left alone, a missing key file
  is written again, `--rotate` issues a new key. No network.
* **`indexgap indexnow push --changed`**: the changed URLs of one project or of
  every project in `--portfolio` go to api.indexnow.org through the same code
  as `notify`. Changes come from the sitemap's `lastmod` (on or after the last
  accepted submission in `.indexgap-indexnow.jsonl`, or `--since YYYY-MM-DD`) or,
  with `--source git --since <revision>`, from the pages whose files changed;
  `--urls` takes a ready list. URLs without `lastmod` or from another host are
  skipped and counted. Dry run without `--send`; with it every answer is
  appended to the log. The first `--send` with no log and no `--since` needs
  `--first`; a sitemap URL is downloaded only with `--fetch`. README and the
  command page carry a GitHub Actions recipe that sends after a successful
  Vercel deployment.
* **`indexnow-missing`** (warning, site level): the project has no IndexNow key
  in `indexgap.json` and no key file in the build, or the key is recorded and
  its file is missing (a submission would get 403). Raised by `doctor` for a
  project with `indexgap.json` and by `portfolio` for every project. Local
  files only.
* **`indexgap bing pull`**: query stats, page stats and crawl issues from the
  Bing Webmaster API into `bing-queries.csv`, `bing-pages.csv` and
  `bing-crawl-issues.csv`, after matching the site against the account's sites
  (`GetUserSites`). Crawl issues keep the columns the API returns, since their
  field names could not be confirmed in the documentation. The Copilot / AI
  Performance report has no API method and no export sample, so it stays
  pending.
* **`indexgap bing submit`**: the URL Submission API (`SubmitUrlBatch`, 500 URLs
  a batch) as a fallback to IndexNow, within the daily quota read from
  `GetUrlSubmissionQuota` on every `--send`. Dry run without `--send`.
* **`BING_WEBMASTER_API_KEY`** in `indexgap integrations`, checked for free with
  `GetUserSites` (the key goes in the `apikey` query parameter and is masked in
  every message). Endpoints, fields, sources and what could not be verified are
  in `indexgap/data/bing.json`.

#### Bots, CDN and logs

* **OAI-AdsBot** in the bot registry (OpenAI's checker of landing pages submitted as
  ChatGPT ads), with its full User-Agent and `adsbot.json` address ranges from
  OpenAI's bots page.
* **`indexgap/data/bots.json`**: the bot registry moves out of the code. Every
  bot carries the `index` it feeds (google, bing, yandex, baidu, naver, seznam,
  staan, apple, meta, duckduckgo, mojeek, openai, anthropic, perplexity,
  mistral…) so other commands can group bots by index, plus `source_url` (the
  vendor's crawler page), `verified_at` and how it was checked
  (`official-page`, `official-page-search`, `not-verified`). New in logs:
  DuckDuckBot, Qwantbot (index staan), SeznamBot, MojeekBot and Yeti (Naver);
  Applebot-Extended is listed as a robots.txt-only name. xAI's bots are not
  recognised: xAI publishes no crawler page, User-Agent or address ranges, and
  the file says so under `unverified`. Brave's crawler sends no User-Agent of
  its own (`no_bot`).
* **`bot-blocked-cdn`** (warning for search, AI-search and assistant bots, info
  for training bots; site level): `doctor --probe-bots` saw the browser get the
  home page while a bot got 401/403/429/503 or a challenge page.
* **`indexgap crawlers --import cloudflare|ahrefs-bot|raw`**: bot visits from
  Cloudflare Logpush `http_requests` (JSON lines, documented field names), the
  Ahrefs API v3 `bot-analytics/crawled-pages-by-crawler` response (JSON or
  `output=csv`; the Ahrefs interface export is not supported, there is no
  official sample of it) or an access log / the common CSV, turned into common
  rows `date, bot, url, status` (plus `index`, `visits`; `--out` writes them).
  The report counts visits per index over the last 30 days of the data
  (`--days`), names the search indexes with no visits and, with `--sitemap` or
  a build (`--root` with `--site`), lists the pages no AI-search bot or
  assistant ever received as **`ai-never-crawled`** (info). `--json` writes the
  report. No network.
* **AI browser agents in `doctor --logs`**: a separate group, apart from
  crawlers and from people who came from an assistant. It recognises only
  agents that identify themselves: the `Google-Agent` and `Claude-Agent`
  User-Agent tokens of vendor-hosted browsers, and Web Bot Auth requests by
  their `Signature-Agent` header (`"https://chatgpt.com"` for ChatGPT's cloud
  browser, `g="https://agent.bot.goog"` for signed Google-Agent requests; a
  `Signature-Input` with `tag="web-bot-auth"` and no agent, or an unknown
  signer, is listed under its host). The header is read from JSON logs that
  carry request headers — Caddy `request.headers`, Cloudflare Logpush
  `RequestHeaders` custom fields, nginx `$http_signature_agent` — and the run
  says when the log has none. The signature is not verified (no Ed25519 in the
  standard library; the CDN verifies it). A signed crawler stays a crawler and
  gets a `signed` count. Pages the agents opened count toward "opened by AI".
  The console names the browsers it cannot tell apart from a person (Comet,
  Opera Neon, Dia, Edge with Copilot, Chrome with Gemini, Brave Leo, Genspark,
  Fellou, Sigma, Claude in Chrome); the JSON has `ai_browser_agents`, and the
  crawler table no longer lists Google-Agent and Claude-Agent.
* **`indexgap/data/ai_browsers.json`**: AI browsers and browser agents with
  vendor, kind (own machine or vendor-hosted), status (ChatGPT Atlas closed on
  2026-08-09 and is skipped), the index behind each in the names of
  `markets.json` (`surface`/`index`/`partial`/`note` in the shape of its
  `surfaces`), the nearest API, detection (User-Agent tokens, Signature-Agent
  hosts, referrers), robots.txt behaviour, controls, which fields a vendor
  document confirms, sources and date.
* Referrers `edgeservices.bing.com` (Copilot in the Edge sidebar) and
  `genspark.ai` (Genspark) in `indexgap/data/ai_referrers.json`, so `analytics`
  and `doctor --logs` count them as AI visits.
* **`doctor --logs`** counts people who came from an AI assistant: browser
  page visits whose referrer, or `utm_source`, is an assistant domain, by
  assistant and landing page, in the console and as `ai_referrals` in the JSON.
  The referrer is now read from combined logs and from JSON lines (`referer`,
  `ClientRequestReferer`, request headers). A log with such visits and no bots
  is no longer rejected.
* **Cloudflare Logpush in `doctor --logs`:** `EdgeStartTimestamp` is read in
  every Logpush timestamp format (`unixnano`, `unix`, `rfc3339`, and
  `rfc3339ms`/`rfc3339ns`, added in March 2026), as is the time of a combined
  log line; `doctor` prints the period the logs cover. `ClientRequestReferer`
  (and the referer of a combined line) is parsed into the log record. The
  `doctor` documentation has the Logpush recipe: the `http_requests` fields to
  export and the token the job needs — an API token with Logs: Write on the
  zone, user (`cfut_…`) or account (`cfat_…`); account tokens can be created
  by members with the API Token Provisioning role since October 2026.
  IndexGap itself does not call the Cloudflare API and needs no token.
* **`doctor --probe-robots`** reads the live robots.txt (network, only with the
  flag), says whether the site is behind Cloudflare (`server: cloudflare`,
  `cf-ray`), shows what differs from the build's robots.txt — the
  `BEGIN Cloudflare Managed content` block that managed robots.txt puts in
  front of the file — and checks the live Content-Signal lines. When the live
  file opts out of training behind Cloudflare, it warns that Cloudflare applies
  the Training action to mixed-purpose crawlers (search plus training) as well
  (Cloudflare's AI traffic options, July 2026) and says where to check: the AI
  Crawler and Agent access policies, AI Crawl Control, and 403s for Googlebot,
  bingbot and Applebot in `--logs`. Console, HTML report and the
  `robots_probe` key of the JSON.
* **Content Signals in robots.txt.** `Content-Signal` lines (the Content
  Signals Policy Cloudflare published in September 2025 and writes into the
  robots.txt it manages for a site) are read per `User-agent` group, including
  the `use=` field (`immediate`, `reference`, `full`) Cloudflare started
  testing in 2026. Two new findings: `content-signal-blocks-ai-answers` —
  `ai-input=no` for `*` or for an AI crawler asks not to use the site in AI
  answers, which for AI search is the same as blocking its bots (critical for
  `*` and AI-search crawlers, warning for other AI agents); and
  `content-signal-blocks-search` — `search=no` asks search engines to leave the
  site out (critical for `*`, Googlebot and Bingbot). A group that `Disallow`
  already closes is reported once, as `ai-crawler-blocked` or
  `robots-blocks-all`. `ai-train=no` and `use=` are notes, not findings. The
  `robots` object in the `check` JSON carries `signals`.

#### Measuring AI answers (`cite`)

* **`cite --provider all`**: every AI provider that has a key; the ones without
  a key are named in one line instead of stopping the run. Brave stays opt-in
  by name.
* **One summary table across providers** in `cite --send` (provider, collected
  via, prompts, cited, named, errors), stored as `summary_table` in the JSON.
* **`cite --provider brave-answers`**: the Brave Answers API
  (`api.search.brave.com/res/v1/chat/completions`, `X-Subscription-Token`,
  model `brave`), streamed because citations come only with `stream=true`; the
  sources are the `url` of the `<citation>` frames, deduplicated, and the
  answer text has the frames and `<usage>` removed. Its own key,
  `BRAVE_ANSWERS_API_KEY`, so a `BRAVE_API_KEY` for search positions never
  starts paid answer calls. `cite.brave-answers.country` and `.language` set
  the search market. It measures Brave's index, the one Leo answers from — not
  Leo. Listed by `indexgap integrations` (no free check).
* **Answer folders for AI browser assistants**: `comet`, `neon`, `dia`, `leo`,
  `genspark`, `fellou`; `edge-copilot` goes to `copilot` and
  `gemini-in-chrome` to `gemini`. `prompts pack` says to ask them in an empty
  tab, since with a page open they answer from that page.
* Documentation: "AI browsers: what can and can't be measured" on the `doctor`
  page (a table built from `ai_browsers.json`) and in both READMEs.
* **`cite --provider claude`**: the Anthropic Messages API with the server-side
  web search tool (`web_search_20250305`, the basic version that every model
  accepts), key `ANTHROPIC_API_KEY`, headers `x-api-key` and
  `anthropic-version: 2026-10-21`, default model `claude-haiku-5-5` (the
  current low-cost model; `cite.claude.model` in `indexgap.json` changes it).
  Checked against the web search tool documentation (12.2026). The sources are
  the `citations[].url` of the answer's text blocks, not every page in
  `web_search_tool_result`: a page the model read but did not rely on is not a
  citation. `searched` is false when no search returned results (a search
  error arrives as an object, not a list). Thinking blocks and search results
  are not part of the answer text. Nothing is sent without `--send`.
* **`cite --provider brave`**: positions in Brave Search (web search endpoint,
  `X-Subscription-Token`, key `BRAVE_API_KEY`), top 20 per prompt: your
  position, the competitors' positions from brand.json and the third-party
  pages in order. The dry run prints the number of requests and the cost
  ($5 per 1,000 requests, $5 of free credits a month). It is a search results
  page, not an AI answer: the report says "position in Brave", never "Claude
  cites you" (since 05.2026 Anthropic has a second search subprocessor and
  Claude does not search in every answer), and the numbers live in their own
  `brave` block of the JSON, apart from citation and recommendation rates.
  Brave is only asked when named, never as part of "every provider with a
  key". With `--targets`, the third-party pages from the top 20 go to
  targets.csv with `source=brave` (`--fetch` sorts them into groups as for
  answers).
* **`cite --brave-site example.com`**: how many of the site's pages Brave
  returns for `site:` (up to 10 requests of 20 results; Brave reports no total,
  so the number is a lower bound and the report says when it was capped).
* **"Where AI takes its sources in your niche"** in the `cite --import` report
  (text, Markdown and JSON `summary.<via>.host_types`) and in `cite --send`:
  the cited hosts of the collected discovery answers split by type — video,
  forums and communities, social networks, review sites and directories,
  media, reference and wikis, government sites, competitor sites (brand.json),
  your site, other — with counts, the number of answers and the top hosts.
  Only the collected answers are counted; no third-party statistics are added.
  The host lists are in `indexgap/data/host_types.json` with source and date.
* **Manual collection folders** `gigachat` (GigaChat, Sber — for
  Russian-speaking markets; app only, since its API almost never cites
  sources), `quark` (Quark, Alibaba) and `reddit` (Reddit Answers — its links
  point to Reddit threads, so it measures brand mentions and the links in
  those threads), with folder aliases, notes in `prompts pack` and in the
  `cite --import` help.
* **`cite --common-crawl [domain]`**: reads `index.commoncrawl.org/collinfo.json`,
  takes the newest crawl and asks its CDX endpoint for
  `url=domain/*&output=json&limit=5` (then the `www.` host). Free, no key, and
  only with the flag.
* **`not-in-common-crawl`** (warning): no capture of the domain in the latest
  Common Crawl index, or captures without a single 200. A network error or a
  rate-limit refusal is "not checked", not absence.

#### The brand off the site

* **`indexgap entity --brand brand.json`**: a dated checklist of the profiles
  an AI answer learns who you are from (`indexgap/data/entity.json`):
  Crunchbase, LinkedIn, Wikidata, G2, Capterra, Trustpilot, Clutch, App Store,
  Google Play, Google Business Profile, Apple Business Connect, Bing Places,
  Yandex Business and 2GIS. brand.json gains `facts` (name, founded, address,
  phone, email, prices) and `profiles` (site id or name → your profile's
  address; the QID for Wikidata). With `--fetch` only those addresses are
  downloaded — Wikidata through `Special:EntityData` — and every fact a profile
  shows is compared with brand.json; a fact the profile does not show is not a
  mismatch, and an unreadable page is "unread". `--out` writes JSON, `--strict`
  exits 1 on a mismatch. G2 and Capterra point to `indexgap listings`, which
  stays the directory checklist; `listings` points back.
* **`entity-fact-mismatch`** (warning): a profile gives another founding year,
  phone, postal code, price or name than brand.json (on Wikidata also another
  official website or email).
* **`indexgap listings --brand brand.json`**: a checklist of directories and
  platforms from `indexgap/data/listings.json`, with the link attribute and the
  date it was checked — SaaS directories, review sites, MCP catalogues and
  article platforms; Smithery is not suggested. It warns that more than 10–20
  directories per domain is not needed. `--fetch` downloads the pages listed
  under `"listings"` in brand.json and looks for the brand name and domain; an
  unreadable page is reported as unread, never as not listed. `--only` picks
  groups, `--out` writes CSV.
* The `cite --targets` documentation says what a paid placement on those
  pages is: Respona (about $100–500 a link), Miralinks, GoGetLinks and Sape
  sell links, acceptable only with `rel="sponsored"`.

#### Content history and CTR

* **`indexgap timeline`**: which content worked, against when it was published
  and edited. The publication date is the file's first git commit and the edits
  are the later ones with lines added and removed (one `git log -M --numstat`
  over the content folder, renames followed); without git, front matter,
  JSON-LD and `--sitemap` lastmod (a lastmod shared by most pages is a build
  date and is ignored). Results come from Performance → Pages exports passed
  with `--perf`: with a date column (API style) or one file per period (period
  in the file name or `google@2026-01-01..2026-01-28=pages.csv`); overlapping
  files of one engine are not added up. Per page: published, edits, last
  substantive edit (`--min-lines`, 10), clicks and impressions trend, and each
  substantive edit compared over equal windows before and after
  (`--window`, 28 days) against the whole site over the same days — *rose*,
  *fell*, *no clear change* or *too little data*, stated as correlation, not
  cause. Site summary: cohorts by publication month, pages without a single
  impression after `--never-days` (90), decaying pages, edits followed by a
  drop, sections. `--cite` adds AI citations from `cite` runs, `--history`
  the indexing state from `doctor --history`. `--out` writes JSON or CSV. No
  network.
* **`indexgap ctr-gap gsc.csv`**: the site's own CTR curve (median CTR per
  position bucket 1, 2, 3, 4–5, 6–10, with a note on every bucket that has too
  few rows; no outside benchmarks) and the rows below it. Reads the Search
  Console export (zip, xlsx or Queries/Pages/Dates CSV, localized headers
  including Russian), the API-shaped CSV
  `date,page,query,clicks,impressions,ctr,position`, and the Ahrefs API reports
  `gsc-pages`, `gsc-keywords` and `gsc-ctr-by-position` with their documented
  field names (the last one only printed for comparison). Writes
  `ctr_targets.csv` with URL, query, the current title and description from
  the build (`--dir`/`--site` or `indexgap.json`), position, bucket, gap and
  the modelled click loss. `--compare DATE` prints two equal windows
  (`--window`, 14 and 14 days by default) with both date ranges and refuses
  when the export does not cover both completely. No network.
* **`ctr-below-curve`** (warning): impressions at or above `--min-impressions`
  (100) and CTR below the bucket median; missed clicks are labelled as a model,
  impressions × (median − CTR).
* **`aio-present`** (info): the same row, but a SERP export (`--serp`, or a
  `serp_features` / `ai_overview` column) shows an AI Overview — low CTR there
  is not necessarily a snippet problem, and the row stays out of the curve.
* **`indexgap/gsc.py`**: one reader for performance exports row by row (query,
  page, date, clicks, impressions, position) that other commands can share.

#### Languages

* **145 languages in language identification** (`indexgap/data/languages.json`,
  with `source` and `date`; it was 23). About 120 are named by function words in
  the Latin, Cyrillic, Arabic, Devanagari, Bengali, Hebrew and Ethiopic scripts
  (among them Turkish, Azerbaijani, Uzbek, Kazakh, Kyrgyz, Tajik, Mongolian,
  Serbian, Croatian, Slovenian, Slovak, Hungarian, Finnish, Estonian, Latvian,
  Lithuanian, Albanian, Macedonian, Bulgarian, Belarusian, Catalan, Galician,
  Basque, Welsh, Irish, Icelandic, Norwegian, Afrikaans, Swahili, Zulu, Xhosa,
  Yoruba, Igbo, Hausa, Somali, Tagalog, Javanese, Sundanese, Cebuano, Maltese,
  Luxembourgish, Kurdish, Pashto, Sindhi, Nepali and Marathi); 22 by a script
  only one of them uses (Korean, Japanese, Thai, Lao, Khmer, Burmese, Georgian,
  Armenian, Greek, Sinhala, Tamil, Telugu, Kannada, Malayalam, Gujarati, Punjabi,
  Odia, Dhivehi and others); Chinese and Cantonese by their characters. Scripts
  the package cannot split between languages (Tibetan: Tibetan or Dzongkha) never
  give a verdict. The honesty rule is unchanged: no verdict without a clear lead.
* **`lang-text-mismatch` for Chinese characters**: `zh-TW`, `zh-HK` or `zh-Hant`
  over Simplified characters, or `zh-CN` over Traditional ones, is reported as a
  version nobody adapted (counted by frequent characters that exist in one
  standard only).
* **hreflang codes checked against ISO 639-1, ISO 15924 and ISO 3166-1**
  (`indexgap/data/hreflang.json`), as Google's localized-versions documentation
  describes: unknown scripts and countries, country codes in the language slot
  (`jp`, `cn`, `dk`, `gr`, `cz`, `vn`…), withdrawn codes (`iw`, `in`, `ji`) and
  three-letter codes (`fil` → `tl`, `yue` → `zh-HK`, `haw` without an ISO 639-1
  code) are named in `hreflang-bad-code`. Valid language codes that look like
  countries (`kr` Kanuri, `si` Sinhala, `se` Northern Sami, `ee` Ewe, `sa`
  Sanskrit, `am` Amharic, `be` Belarusian, `ch` Chamorro) give
  `hreflang-lang-mismatch` when the page text is clearly in that country's
  language, with the code to use (`ko-KR`, `sl-SI`). A note says when `zh-Hans`
  and `zh-CN` (or `zh-Hant` and `zh-TW`) lead to different pages.
* **Google's AI answers by language in `doctor`**: the languages of the site's
  pages (declared `lang`, or the text when it is missing) and, for each, the month
  AI Overviews and AI Mode were confirmed in it (`indexgap/data/google_ai.json`).
  The JSON carries it under `google_ai_languages`. The lists there are partial and
  say so (Google speaks of just under 100 languages for AI Mode and more than 40
  for AI Overviews; the file holds the ones named in announcements).
* **`google-ai-language-unconfirmed`** (info, site level): pages in a language for
  which the package can confirm neither AI Overviews nor AI Mode. It says "cannot
  confirm" and points to Google's help pages; it promises nothing.
* Scripts known to the `lang` checks: Gurmukhi, Odia, Tibetan, Thaana, Syriac,
  N'Ko, Cherokee, Canadian syllabics, Ol Chiki, Tifinagh and traditional
  Mongolian, with their ISO 15924 subtags (`pa-Guru`, `mn-Mong`); Latin now
  includes the African letters ɛ ɔ ɗ ŋ.

#### Markets: China

* **`doctor --market CN`**: readiness checks for mainland China and Baidu —
  checks only, no promise of positions. The market can also come from
  `"markets": ["CN"]` in indexgap.json, and `--market CN` alone is enough input
  for a run. Page-level findings fire only on Chinese pages (`zh-*`, the
  language taken as the hreflang checks take it: `<html lang>`, else the URL
  prefix); a site without them gets the site-level checks and a plain note
  that there are no Chinese pages. Without the market nothing new is reported;
  a run that finds `zh-*` pages prints a one-line hint.
  * `cn-blocked-asset` (warning): a Chinese page loads Google Fonts, Google Tag
    Manager, Google Analytics, reCAPTCHA, a YouTube embed or another host from
    the new `indexgap/data/cn_blocked_hosts.json` (with `source` and `date`).
    Links, JSON-LD `sameAs`, meta tags, comments and preconnect hints do not
    count — only what the browser loads.
  * `cn-host-risk` (info): the response headers of the `--probe-bots` request
    (`x-vercel-id`, `server: Vercel`) say the site is on Vercel, which does not
    guarantee availability from mainland China. No extra request is made, and
    without `--probe-bots` the run says hosting was not checked.
    `--probe-bots` now keeps the `server`, `x-vercel-id` and `x-vercel-cache`
    headers of each response in its JSON.
  * `baidu-not-verified` (info): no `baidu-site-verification` meta tag and no
    `baidu_verify_*.html` file.
  * `zh-hreflang-missing` (warning): a Chinese page of a multilingual site
    names no other language in hreflang, and `hreflang-missing` has not
    already said so for that page.
  * `baiduspider-blocked` (critical when every Chinese page is closed, warning
    when some are): robots.txt closes them to Baiduspider, read by the same
    parser as the other robots.txt checks.
  * `js-shell` on `zh-CN` (and `zh`, `zh-Hans`) pages keeps its level —
    critical is already the highest — and with `--market CN` its message adds
    that Baiduspider renders JavaScript worse than Googlebot.
* **`doctor --market CN --send`** pushes the open Chinese pages to Baidu's link
  push API (`http://data.zz.baidu.com/urls`, plain text, one URL per line, up to
  2,000 per request) with the key from `BAIDU_PUSH_TOKEN`; pages closed to
  Baiduspider are skipped, and the run stops when Baidu reports the daily quota
  used up. Without `--send` it prints how many URLs would go. The key never
  appears in the output or the JSON. Baidu does not take part in IndexNow.
* The `doctor` docs page explains `--market CN` and opens with checking the
  demand first.

#### Analytics

* **`indexgap analytics`** prints, without touching the network, what to paste
  into analytics to count visits from AI assistants: a regular expression for
  your own "AI" channel group in GA4 (valid RE2, no lookahead, dots escaped; put
  the channel above Referral — the built-in AI Assistant channel added on
  2026-05-13 leaves out Perplexity, and clicks from the ChatGPT app land in
  Direct or Unassigned), a Yandex Metrica segment condition on the referrer
  (also as an API `filters` value; Metrica has no AI source and Alice sets no
  UTM tags) and an optional "How did you hear about us?" form field. `--ga4`,
  `--metrika` and `--form` pick parts; `--out` writes text, or JSON for a
  `.json` name. The assistant domains live in `indexgap/data/ai_referrers.json`
  with a source and a date.
* **`check --forms`** and the `no-source-field` finding (info): a lead form — a
  contact field (email, phone, WhatsApp, Telegram) and at least two fields, or
  a single phone field — with no source question. Search, newsletter, login,
  comment and checkout forms, forms in `<template>` and `<noscript>`, and
  hidden `utm_source` fields do not count. A run without `--forms` against a
  baseline with it does not report the finding as fixed.

#### Maps

* **`indexgap/data/maps.json`**: map services and the owner products behind
  them — Google Maps (Google Business Profile), Apple Maps (Apple Business
  Connect), Bing Maps (Bing Places), Yandex Maps (Yandex Business), 2GIS,
  Naver Map (Smart Place), Kakao Map, Baidu Maps, Amap, Petal Maps (Huawei
  Business Connect), Mapy.cz (Firmy.cz), Waze, OpenStreetMap, TomTom and HERE —
  with the key markets of each, the hosts of their web maps and, per fact, the
  page it comes from and whether it was read there (`verified`) or seen only in
  a search snippet. The market lists are editorial, not share data.
  `entity.json` gains the map profiles it lacked (Naver Smart Place, Kakao Map,
  Baidu Maps, Amap, Firmy.cz, Huawei Business Connect, OpenStreetMap, Waze);
  `maps.json` points at them instead of repeating them.
* **`indexgap maps`**: for `--countries` or `"markets"` from indexgap.json, the
  key maps of each market and the others worth a listing, and why. `--brand
  brand.json` checks which listings are given under `"profiles"` (the same ids
  as `indexgap entity`, or the map id) and the website links under
  `"website_links"`; `--fetch` downloads only those listing pages and compares
  the name, postal code and phone with brand.json facts through the entity
  check (`entity-fact-mismatch`). `--perf` reads the JSON response of the
  Business Profile Performance API (`fetchMultiDailyMetricsTimeSeries`, or
  `getDailyMetricsTimeSeries` with `dailyMetric` added) and prints views on
  Maps and Search, calls, direction requests and website clicks. `--json`,
  `--out`, `--strict`. No network without `--fetch`.
* **`maps-listing-missing`** (warning, site level): a key map of a project
  market has no listing in brand.json. **`maps-link-untagged`** (info, site
  level): a website link from a listing carries no UTM tags; the finding
  suggests `utm_source=<map>&utm_medium=maps&utm_campaign=listing`.
* **`indexgap analytics`** also prints a "Maps" channel for GA4 (web map hosts
  and the suggested `utm_source` values, or medium `maps`) and a Metrica
  segment on the referrer that also takes paths such as `yandex.ru/maps`.
  `--out` JSON carries `maps_ga4_regex` and `maps_metrika_regex`.
* **`doctor --logs`** counts people referred by a web map or arriving with a
  map `utm_source` (`map_referrals` in the JSON). It is a lower bound: no map
  vendor documents its referrer, apps usually send none, and the default
  referrer policy turns `google.com/maps` into `google.com`.
* Pending: the exports of Yandex Business (Excel), Apple Business Connect
  insights (CSV), 2GIS statistics and the Business Profile Manager "Download
  report" CSV are not read — their columns were not confirmed on vendor pages.

#### Business types and page coverage

* **Eight business profiles**: `saas` (B2B SaaS — the richer successor of
  `product`, same thresholds), `ecommerce`, `local`, `media`, `marketplace`, `app`,
  `devtools` and `ymyl`, each with thresholds, notes and `page_types`: the page
  types a site of that kind is expected to have (warning) or usually has (info).
  The four existing profiles are unchanged; `indexgap profiles` prints the page
  types (`!` marks the expected ones).
* **Page-type coverage in `check --profile <business>`**: pages are sorted into 26
  page types (pricing, comparison/alternatives, integrations, use case/industry,
  docs/help, API reference, changelog, article, product/feature, product page,
  category, case study, security/trust, about, contact, careers, legal, shipping
  and returns, services, locations, authors, editorial policy, reviews, FAQ, app
  download, templates) by URL words in en, ru, de, fr, es, pt, it, tr, ja, zh and
  ko, by the title and H1 for comparisons, and by schema.org types in the JSON-LD
  (`indexgap/data/page_types.json`). Inside a blog section a page is an article,
  never a pricing page; closed, redirected and empty pages do not count; a link
  to a subdomain of the site (docs., help., developers., blog.) or to an app store
  counts as that type. The console prints a "Page types: …; missing: …" line, the
  JSON a `page_types` block, and `coverage.pagetypes` tells a later `--baseline`
  run without the profile that these findings were not checked rather than fixed.
* New findings (family "Business types and page coverage"):
  `pagetype-missing` (warning or info by the profile, site level, one per type),
  `pricing-opaque` (info: prices on the pricing page as text only, no Offer with a
  price), `comparison-unnamed` (info: a comparison page whose title and H1 do not
  name the rival from its address; the site's own name is skipped),
  `product-markup-missing` (ecommerce and marketplace: warning without Product
  markup, info listing missing offer price, priceCurrency or availability, per
  Google's product snippet and merchant listing docs), `discover-image-preview`
  (info: an article without `max-image-preview:large`, per Google's Discover
  docs), `localbusiness-missing` (local: no LocalBusiness or subtype with name and
  address), `app-store-link-missing` (app: no App Store or Google Play link) and
  `app-banner-missing` (info: an App Store link and no `apple-itunes-app` Smart
  App Banner). Dates and authors stay with the existing `no-date` and `no-author`.
* **Demand without a page in `ctr-gap`**: with `--dir`, the exported queries are
  sorted into intent classes (navigational, alternatives, comparison, pricing,
  integrations, templates, best-of, transactional, how-to, informational, use
  case; multilingual, explicit words only) and the classes with at least 20
  impressions and no page of a type that serves them are printed with examples;
  `--out` writes them as `demand_without_page`.
* **`docs/guide-traffic-gaps.html`** from `indexgap/data/surfaces.json`: Discover,
  News, Images, Shopping, Jobs, video, app stores, marketplaces, forums, social
  search, review sites, Wikidata, developer platforms, newsletters, affiliates and
  Product Hunt — covered, added, pending or out of scope, with the vendor page each
  fact was read on (or marked as seen in a search snippet only).

#### Domains before you buy them

* **`indexgap domain-check DOMAIN… --project <indexgap.json | brand.json | build>`**:
  a domain's past before you buy it. The homepage history comes from the
  Wayback Machine CDX API (`output=json`, `fl`, `filter=statuscode:200`,
  `collapse=timestamp:6`, `from`/`to`, `limit`): first and last snapshot,
  snapshots per year and gaps over twelve months. 5–10 snapshots spread over
  the history are read in raw `id_` mode for title, language and a text
  sample, and their topic is matched against the project's words (high,
  medium, low). `--links` reads an export you made — Ahrefs API v3 field
  names or a simple `domain,anchor,first_seen` CSV; nothing else is guessed.
  The verdict is buy-and-build, redirect-only (a 301 to a related project) or
  skip, with reasons and a note on Google's expired domain abuse policy.
  Network only with `--fetch` (two seconds between requests, the package's
  User-Agent, one retry on 429/503); without it the command prints the
  requests. `--save` keeps the CDX response and snapshots, `--offline` reruns
  from them. Thresholds and word lists live in
  `indexgap/data/domain_check.json`. Public data only; nothing is bought.
* **Domain findings** (`domain-check`): `domain-doorway` and
  `domain-spam-terms` (critical: doorway titles, casino/pharma/adult/payday-loan
  words outside the project's niche), `spam-anchors` (critical for off-niche
  anchors, warning for rows marked `is_spam`), `domain-pbn`,
  `domain-lang-change`, `domain-topic-low`, `link-spike` (warning) and
  `domain-parked`, `domain-archive-gap` (info).

#### Keys and integrations

* **Key store and one key resolver** (`indexgap/keys.py`). Every key is looked
  up in the real environment first, then in a project key file only when you
  opt in (`"env_file": ".env"` in `indexgap.json`, or `--env-file .env` before
  any command or after `cite`, `notify`, `doctor`, `integrations`), then in the
  user key store `~/.config/indexgap/keys.env`
  (`$XDG_CONFIG_HOME` aware; `%APPDATA%\indexgap\keys.env` on Windows). The
  store is created with mode 0600 in a 0700 directory, a store readable by the
  group or everyone gets a `chmod 600` warning, and a store path inside a git
  working tree is refused without `--force`. API for modules and new
  integrations: `keys.get()`, `keys.first()`, `keys.source()`,
  `keys.environ()`, `keys.mask()`.
* **`indexgap integrations setup`**: asks for keys step by step, grouped by
  goal — measure AI answers, index faster, logs and CDN, markets
  (`--group`) — with what each key unlocks, whether it is free, has a free
  tier or is paid, and where to get it. Input is hidden, Enter skips, and each
  entered key gets the same free check as `--send` (`--no-check` skips it).
* **`indexgap integrations set NAME`** reads a key from stdin for scripts and
  CI (`NAME` is a variable or an integration name such as `openai`; `--send`
  checks it), **`unset NAME`** removes it, **`where`** shows whether each key
  comes from the environment, the project file or the key store (`--json`
  too). Values are never printed.
* `group` and `cost` for every service in `indexgap/data/integrations.json`,
  and an `indexnow-key` entry (`INDEXNOW_KEY`) checked locally by format.
* README: a GitHub Actions recipe that maps repository secrets to the
  environment, so nothing is stored on disk in CI, and a `.gitignore` reminder
  for a project `.env`.
* **`indexgap integrations`**: one list of every outside service the package
  can use — each `cite` provider (read from `cite.PROVIDERS`, so a new provider
  shows up by itself), Brave Search (`BRAVE_API_KEY`), Claude
  (`ANTHROPIC_API_KEY`), Baidu link push (`BAIDU_PUSH_TOKEN`), the Yandex
  Webmaster API (`YANDEX_WEBMASTER_TOKEN`), Cloudflare (`CLOUDFLARE_API_TOKEN`)
  and IndexNow (no environment key: the key is passed to `notify --key`). Each
  row says what the service is for, the variable it reads, whether it is set,
  where to get a key and what stops working without it; the summary says how
  many of them are connected. Without flags nothing touches the network, and a
  key value is never printed, not even in part. `--json` prints the same for
  scripts and scheduled runs.
* **`indexgap integrations --send`**: one free request per configured service —
  the model list for OpenAI, Mistral, DeepSeek, Perplexity, Gemini, Grok,
  DashScope, Yandex AI Studio and Anthropic, `GET /v4/user` for Yandex
  Webmaster, token verification for Cloudflare, the IndexNow registry — with an
  8-second timeout. The result is OK, key rejected (401/403), rate limited
  (429), no network or an unexpected answer, each with advice; no error stops
  the command. Where only a paid or quota-spending call can check a key (GLM,
  Doubao, Brave, Baidu), nothing is sent and the one-question `cite` command is
  printed instead. Key values are masked as `***` in the output, the JSON and
  error texts, including their URL-encoded form.
* `indexgap/data/integrations.json`: the services, key pages and free check
  endpoints, with `source` and `date`. `indexgap/data/*.json` now ships in the
  wheel and the source archive.

#### Connectors

* **`indexgap/data/connectors.json`** (with `source` and `date`): the MCP
  connectors people use next to IndexGap as data sources — Ahrefs (including
  Rank Tracker and Keywords Explorer), DataForSEO, Brave Search, Bright Data,
  Crunchbase, Cloudflare, Topvisor, Bing Webmaster, OpenAI, Gemini, xAI,
  Perplexity, and the keyword, rank and traffic tools Semrush, Similarweb,
  Serpstat, SE Ranking, SISTRIX, SpyFu and Keys.so. Each entry has its MCP
  status (official remote, official local, unofficial, none, unknown), the
  official address or package, how to connect it, the env variable only where
  documented, which IndexGap command reads its output and in which format, what
  is pending and why, and what was verified and how. Unofficial servers carry a
  safety note: they receive the user's API key, so their code needs a review,
  and IndexGap never installs, starts or calls any MCP server.
* **`indexgap integrations`** ends with a "Connectors (MCP)" block (which
  connector feeds which step), `--json` carries it under `connectors`, and
  **`--connectors`** prints only the connector table. The MCP tool
  `integrations` takes `connectors: true`.
* **`ctr-gap --serp`** reads a DataForSEO SERP API response for Google Organic
  (live/advanced or task_get/advanced: `tasks[].result[]` with `keyword` and
  `items[].type` `organic` / `ai_overview`) as AI Overview presence. Offline; a
  failed task or a DataForSEO file without results is an error naming the
  fields it found.
* Pending, not guessed: Topvisor positions (the `positions_2` response was not
  checked against the documentation), rank-tracker positions from Semrush,
  Serpstat, SE Ranking, SISTRIX, SpyFu and Keys.so (no documented export
  checked, and `ctr-gap` needs impressions), DataForSEO volumes and backlinks,
  Similarweb traffic estimates (context for `portfolio` and `domain-check`
  only), Cloudflare AI Crawl Control reports.
* Skills `indexgap-publish`, `indexgap-cite`, `indexgap-engines` and
  `indexgap-plan` (both languages) gained an "If you have connectors" section:
  pull the data through the connector into CSV or JSON and pass it to the
  command, Bing through `indexgap bing pull`, keyword exports from whichever
  tracker into `plan`, never scrape instead of exporting.

#### Skills, MCP and packaging

* **Python API** `indexgap.api` (`check`, `doctor`, `findings`, `finding`,
  `families`, `version`) and `py.typed`; **finding registry** `indexgap.findings`
  (one read-only `Finding` per code: family, weight, scope, help, fix).
* **Drift test** (`tests/test_registry.py`): every code the package can emit has a
  weight, help, fix, a docs page and one family, and no table keeps a code nothing
  emits.
* Packages are found by `packages.find`, so new subpackages ship; CI runs `--help`
  for every command taken from the parser.
* The free key check of a cite provider goes to the host set in `indexgap.json`
  (for example the Beijing endpoint of Qwen) instead of always the international one.
* **`indexgap skills list | install | pack`**: the skills install from the
  package itself, with no clone — `uvx indexgap skills install --global` is
  enough. `--agent claude-code` (default: `~/.claude/skills/` or
  `<project>/.claude/skills/`), `codex` (`~/.agents/skills/`,
  `.agents/skills/` and a block in `AGENTS.md`), `cursor` (`.cursor/skills/`,
  `~/.agents/skills/`, and `.cursor/rules/indexgap.mdc`), `gemini`
  (`~/.gemini/skills/`, `.gemini/skills/` and a section in `GEMINI.md`) and
  `generic` (`.agents/skills/` and `AGENTS.md`); `--global` or `--project DIR`,
  `--lang ru|en`, `--only review,cite`, `--dry-run`. Into `AGENTS.md`,
  `GEMINI.md` and the Cursor rule only the block between
  `<!-- BEGIN indexgap skills -->` and `<!-- END indexgap skills -->` is
  written; a second run replaces it. For agents other than Claude Code the
  frontmatter is written one line per field. `pack --out DIR` writes one ZIP
  per skill with `<name>/SKILL.md` inside, the layout claude.ai and Claude
  Desktop take for custom skills; the frontmatter is checked against the Agent
  Skills limits (name up to 64 lowercase letters, digits and hyphens matching
  the folder, description up to 1,024 characters). New skills plug in by
  adding their folder: names, languages and purposes are read from the
  frontmatter.
* **`indexgap mcp`**: a stdio MCP server in the standard library. JSON-RPC 2.0,
  the `initialize` handshake (2024-11-05 to 2025-11-25) and the stateless
  2026-07-28 revision (`server/discover`, protocol version in `_meta`). Tools:
  `check`, `doctor`, `diff`, `cite_import`, `markets`, `integrations`,
  `analytics`, `listings`, `sitemap`, `prompts_lint`, `profiles`, `skills`;
  each runs the command in-process and returns its JSON report with the log
  and the files written. Reports go to `out_dir` or a fresh temporary
  directory; arguments that touch the network are refused without
  `send: true`. stdout carries only the protocol — fd 1 is moved to stderr, so
  nothing a command or a child process prints can corrupt it. A tool is one
  entry in `mcp_server.TOOLS`. Config snippets for Claude Code, Claude
  Desktop, Cursor and VS Code are in the README and on the `mcp` docs page.
* The publish workflow attaches the skill ZIPs (`<name>.zip` in English,
  `<name>.ru.zip` in Russian) to each GitHub release.
* Docs pages for `skills` and `mcp`; README sections "Install as skills / MCP"
  and «Скиллы и MCP без клона».
* **`indexgap/data/`** ships in the wheel and the sdist (`data/*.json` in
  package data); every file there has `source` and `date`.
* **Maintainer tooling: vendor watch** (`tools/`, not part of the package).
  `tools/vendor_watch.json` lists 70 official pages the package depends on —
  crawler lists and IP-range JSON, robots.txt specs, API changelogs and
  release notes, web-search tool docs, IndexNow, Cloudflare docs (raw GitHub
  sources), Vercel, Common Crawl, schema.org, llms.txt, Content Signals — each
  with the indexgap files it `affects`. `tools/vendor_watch.py --fetch`
  normalises every page (HTML without scripts, styles and navigation; feeds
  as title, date and link; JSON sorted, volatile keys such as `creationTime`
  dropped), compares it with `tools/vendor_watch_state.json` and prints the
  changed and new pages with the added lines, a diff of the excerpt and the
  affected files; `--update` rewrites the snapshot, `--json` is for machines,
  `--strict` exits 1 on a change. A 403, a timeout or an anti-bot page is
  listed as unreachable, never as a change, and keeps the previous snapshot.
  `tools/data_freshness.py` (also `vendor_watch.py --freshness`) prints the
  age of every `indexgap/data/*.json` and of each dated entry in it, flags
  what is older than 90 days (`--max-age`) and names the watched pages that
  would refresh it. No network without `--fetch`.

#### Content quality

* **`mixed-script-word`** (warning): a word typed with look-alike letters of
  another alphabet — a Latin `c` or `a` in a Russian word, a Latin `i` in a
  Ukrainian one, a Cyrillic or Greek twin in a Latin word. Only words whose
  foreign letters are all twins of the main alphabet are reported, so
  hyphenated `USB-`/`Wi-Fi-` compounds and a Latin brand with a Cyrillic case
  ending stay quiet. Checked in the visible text, the title and the description.
* **`markdown-leftover`** (warning): Markdown that reached the HTML unrendered —
  `**bold**`, a `## Heading` at the start of a text block, a `[text](address)`
  link — the usual trace of a model's reply pasted into a CMS. Footnote stars,
  `C#`, hashtags, `<code>`/`<pre>`, pages with code samples and Markdown sources
  are not judged.
* `llm-leftover` recognises the model's reply in fifteen languages (English,
  Russian, Ukrainian, German, French, Spanish, Portuguese, Italian, Polish,
  Turkish, Arabic, Hindi, Chinese, Japanese, Korean), plus a reference to the
  model's knowledge cutoff, a "here is a revised version of the text" and a
  `[Insert product name]` / `[Your Company]` placeholder.
* `answer-preamble` recognises the boilerplate opening ("In this article…",
  "In today's fast-paced world…") in the same languages; in Chinese and Japanese
  the phrase is matched without a following space.
* `tests/test_133_content_quality.py` with the labelled corpus
  `tests/content_corpus.py`: 791 made-up pages in 15 languages (en, ru, uk, de,
  fr, es, pt, it, pl, tr, ar, hi, zh-Hans, zh-Hant, ja, ko) run through
  `indexgap check`, each with the finding it must or must not produce — 17
  checks, from facts against the dataset (local number formats, Arabic-Indic,
  Devanagari and full-width digits, scale words, local dates) to template
  slots, mojibake, language mismatch and translation drift.
#### Lighter and simpler

* **`indexgap status`**, and `indexgap` with no command: where the project
  stands, without the network and without writing a file — whether
  `indexgap.json` was found, a one-line `check` summary, which steps already
  have data (the build's `sitemap.xml`, console exports next to the config,
  markets, connected keys) and up to three next commands. Without a project it
  suggests `init` or `fetch`. It is the first step in `SKILL.md` and the README.
* **`indexgap --help` in groups**: Every day, Indexing, AI visibility, Setup,
  One-off, each command once; the global `--lang` and `--env-file` are shown
  only there.
* **Defaults from the project**: `--brand` for `entity`, `listings`, `maps` and
  `cite --import` comes from `"brand"` in `indexgap.json` (a name or a path) or
  a `brand.json` beside it; `doctor --sitemap` defaults to `sitemap.xml` in the
  pages directory. `"brand"` is a known `indexgap.json` key.
* **`engines --map`** prints the market table (the same as `indexgap markets`),
  and **`entity --common-crawl [DOMAIN]`** checks the brand's domain in the
  latest Common Crawl index (`cite --common-crawl` stays).
* **The guide**: the long README is now `docs/guide.html` (and
  `guide.ru.html`), generated by `tools/build_docs.py` from `tools/guide/`;
  `README.md` and `README.ru.md` keep install, a 60-second demo, "start here"
  and a grouped command table that links each command's page.
* `docs/commands/status.html`.

### Changed

* Every skill now says how to run without the command installed:
  `uvx indexgap …` first, then `pipx install indexgap`; no version is pinned.
* `install.merged_block` is the one place that writes a marked block into a
  file; `init --agents` uses it too.
* The Russian Search Console header «Kлики» (with a Latin K, as the console
  writes it) is recognised as the clicks column in `doctor` too.
* `doctor --probe-bots` now probes every bot whose full User-Agent its vendor
  documents (OpenAI, Anthropic, Perplexity, Mistral, Meta, Googlebot, bingbot,
  Baiduspider), not six AI bots, and each row carries the bot's index.
* `doctor --verify-bots` uses the address ranges and reverse-DNS domains from
  `bots.json`: Googlebot's list moved to Google's `common-crawlers.json`,
  PerplexityBot and Perplexity-User to `perplexity.ai`, and Anthropic (ClaudeBot,
  Claude-User, Claude-SearchBot), Mistral, DuckDuckGo, Applebot and Google-Agent
  ranges are new.
* Every key read goes through the resolver: `cite` providers, Brave, Baidu
  link push, Yandex Webmaster, `integrations`. With the variable set in the
  environment the behaviour is unchanged; code that passes its own `env`
  mapping sees only that mapping.
* `indexgap integrations` shows where each configured key comes from, and its
  JSON carries `source`, `group`, `cost`, the store path and the project file —
  never a value.
* `notify --key` is optional: without it the key comes from `"indexnow"` in
  `indexgap.json` (written by `indexgap indexnow setup`), then from `INDEXNOW_KEY`
  in the environment or the key store.
* Error messages are masked: a known key value in any error text is printed as
  `***`.
* **`collected_via` on every row of a cite measurement** (answers already had
  it) and in the `cite --import` console summary. Pasted answers default to
  `app_paste` unless the folder name says `browser` (`answers-browser/`) or a
  `meta.json` in the folder sets `collected_via`; a front matter line still
  wins. Cite JSON from earlier versions without the field is read as `api` for
  a measurement and as `app_paste` (or its single recorded way) for an import,
  and re-runs keep hand-filled lists from such files.
* `es-419` and other UN M.49 regions are now `hreflang-bad-code`: Google says
  codes outside ISO 3166-1, such as `es-419`, are not supported. The message
  suggests listing the countries (`es-MX`, `es-AR`) or dropping the region.
* `core.tokenize` folds the dotted capital İ: "İstanbul" is the token
  `istanbul`, not `i̇stanbul` with a combining dot. `core.fold(text, lang)` reads
  Turkish and Azerbaijani I as ı, and duplicate titles and descriptions are
  compared with it.
* Tibetan text counts toward page volume like Thai and Khmer (no spaces between
  words), so a Tibetan page with an English menu is no longer `thin`.
* `slugify` transliterates the Cyrillic letters Russian does not have (Ukrainian
  ї є ґ і, Belarusian ў, Serbian ђ ћ ј љ њ џ, Macedonian ѓ ќ ѕ, Kazakh, Tajik,
  Bashkir and Chuvash letters). They used to drop out (`київ` gave `ki-v`, now
  `kiyiv`), so generated slugs for those languages change.
* The IndexNow endpoint, the batch limit (10,000 URLs) and the fallback list of
  participants now live in `indexgap/data/indexnow.json` instead of
  `engines.py` and `publish.py`. Behaviour is unchanged.
* Documentation: `notify` says that Google is not in IndexNow, that Google's
  Indexing API is only for JobPosting and BroadcastEvent pages and may not be
  stretched over several accounts, that paid indexers are not supported, and
  how to send the queue on Vercel (after the deployment, not in `postbuild`).
  `doctor --logs` says to keep Vercel's firewall rule for AI bots in `log`
  mode rather than `deny`, and that Vercel's bot protection does not work
  behind Cloudflare.
* `cite` without any key now points to `indexgap integrations` for what is
  connected and where to get a key.
* targets.csv has a `source` column: `answers` for pages cited by AI answers,
  `brave` for pages from the Brave top 20.
* Qwen: checked against the Model Studio web search documentation (12.2026).
  The native DashScope API with `enable_search` and the `agent` strategy is
  still documented for the default `qwen-plus` (and `qwen-flash`, Qwen3.7 and
  earlier), so the provider stays as it is. Qwen4 and Qwen3.8 search only with
  the Responses API `web_search` tool: such a model in `cite.qwen.model` is now
  refused before anything is sent, with the models that work named.
* The note about AI bots getting 401/403 no longer says Cloudflare blocks AI
  bots by default. Since July 2026 Cloudflare handles AI traffic as Search,
  Agent and Training, each with its own action; the note points to those
  policies and AI Crawl Control.
* **Faster start.** `import indexgap.cli` takes about 32 ms instead of 139 ms
  and `indexgap --help` about 82 ms instead of 181 ms: command modules load on
  first use (`cli.aeo` and the other attributes still resolve to the modules),
  `urllib.request`, `http.client`, `zipfile`, `statistics` and
  `concurrent.futures` are imported only by the functions that use the network
  or those formats, and heavy regular expressions in `core`, `settings`,
  `generate` and `doctor` compile on first use (`core.lazy_re`).
* `report.build` translates its default title when it builds the report, not
  when the module is imported, so `--lang` after import is respected.
* One helper each instead of copies: `refdata.load(name, require=...)` for
  reference data; `core.bare_host`, `core.strip_www` and `core.is_html_file`
  for hosts and pages (`prompts.host` and the module-level names stay as
  aliases); `core.read_json_object` for JSON objects from files;
  `core.write_dicts` for CSV output; `core.no_redirect_opener`,
  `core.json_request` and `core.api_text` for HTTP (the Bing and Yandex
  webmaster clients, `cite`, `brave` and `publish` keep their wrappers);
  `keys.mask` for key masking (`bing_webmaster.mask` is it).
* Tests share `tests/helpers.py` (`run`, `run_both`, `write`, `write_in`,
  `write_index`, `page`) instead of 26 copies.

### Fixed

* `has_price` no longer takes a bare billing period ("billed monthly", "short weekly")
  for a price: the period alternative in the price-per-period pattern was not grouped,
  so `price-not-text` stayed silent on pricing pages without any number.
* Sentence ends in other scripts: the first sentence of a Chinese or Japanese
  paragraph (no space after 。) was the whole paragraph; Hindi and Bengali (।),
  Urdu (۔), Arabic (؟), Burmese (။), Amharic (።), Armenian (։) and Khmer (។) ends
  are now recognised in answer checks, answer scoring, date context and price
  labels.
* `langid` no longer counts brand names in another script as words of the page:
  only words in the text's main script are compared.
* `unfilled-slot` missed a template field with a non-Latin name (`{город}`,
  `{şehir}`, `{城市}`, `{{ город }}`) and a field glued to Chinese or Japanese
  text (`送到{city}`).
* `mojibake` missed UTF-8 read as cp1252 in Chinese, Japanese, Korean, Hindi,
  Arabic, Polish and Turkish text (`è¿™æ¬¾`, `à¤²à¥ˆ`, `Ø§Ù„`, `Å‚`, `ÄŸ`).
* The fact check did not read a wrong date written the local way: `16.03.2026`
  and `16 марта 2026`, `16. März 2026`, `16 mars 2026`, `16 de marzo de 2026`
  (and Portuguese, Italian, Turkish, Polish, Ukrainian month names) now count as
  dates. `15 de marzo de 2026` no longer puts the day on the check-by-eye list.
* `title-h1-mismatch` fired on a short word in another case: «Купить лампу» and
  «Лампа для чтения», «lampę» and «lampa» now share a word.
* A key store that is not UTF-8 text made `integrations set` and `unset` fail with a
  traceback; it is now a clear error and the file is left as it was.
* A non-UTF-8 IndexNow registry cache, a broken line in `.indexgap-indexnow.jsonl` and a
  non-UTF-8 `indexgap.json` during `init` no longer stop the command with a traceback.
* `doctor --history`: two runs in the same second could both write the same run file;
  the file name is now taken with exclusive creation.

## 1.32.0 — 2026-12-03

The package now says what a site is built with and how crawlers see it,
instead of handling framework quirks silently inside the checks.

### Added

* **Stack detection** (`indexgap/stacks.py`): Next.js (App Router or Pages
  Router, `output: 'export'`), Nuxt (`ssr: false`), Astro, Gatsby, SvelteKit,
  Remix, React Router in framework mode, Angular (with or without
  `@angular/ssr`), Qwik City, SolidStart, Docusaurus, VitePress, Eleventy, Hexo,
  Vite and Create React App single-page apps, Hugo, Jekyll, MkDocs, and hosted
  builders and CMSs — WordPress, Ghost, Tilda, Webflow, Wix, Joomla, Drupal.
  Project files (`package.json` dependencies and config files in the pages
  folder or up to three folders above it, stopping at the repository root) come
  first; without them the HTML of at most 200 sampled pages is read for
  `<meta name="generator">` and framework marks (`__NEXT_DATA__`,
  `self.__next_f`, `/_nuxt/`, `astro-island`, `ng-version`, `tildacdn` and
  others). When the two disagree the project files win and the HTML hint is
  kept in the evidence. A mark on one page in ten is an embed, not a stack.
* **Rendering**: the share of pages whose text is in the source HTML, counted
  with the same shell test that raises `js-shell`, gives `static`, `server`,
  `client` or `mixed`.
* `check` and `doctor` print one line after the project description, e.g.
  `Stack: Next.js 15.2 (App Router), pages are built statically; text in the
  source HTML on 1180 of 1200 pages.` Nothing is printed when no stack is
  recognised. The JSON of both carries a `stack` object (the schema stays 2:
  the key is new, no existing field changed).
* **Who sees what**: when the text is drawn by JavaScript (`client` or
  `mixed`), `doctor` prints which crawlers render JavaScript (Googlebot;
  Bingbot and YandexBot less reliably) and which see only the source HTML
  (GPTBot, OAI-SearchBot, ChatGPT-User, ClaudeBot, Claude-SearchBot,
  Claude-User, PerplexityBot, Perplexity-User, CCBot), worded as what the
  vendors document and logs commonly show, with `--logs` and `--probe-bots` as
  the way to confirm it. The doctor HTML report has a "The stack and how bots
  see it" section.
* **Stack-specific fixes for `js-shell`**: the generic advice stays, and next
  to it `check` (console, notes, HTML, JSON), `doctor` and `brief` work orders
  give the fix for the detected stack — a server component and
  `generateStaticParams` in the App Router, `getStaticProps` in the Pages
  Router, SSR or `nitro.prerender`/`routeRules` in Nuxt, prerendering for a Vite
  or CRA single-page app, `@angular/ssr`, `export const prerender = true` in
  SvelteKit, rendering outside a `client:only` island in Astro, build-time
  rendering of a client-side widget for static generators, and a JS-only block
  or lazy-load plugin on hosted builders and CMSs.
* **Crawlers documented since 1.31:** YandexBot and
  YandexRenderResourcesBot (search), Google-Agent, Google-GeminiNotebook and
  Google-NotebookLM (fetches on a user's request), Google-CloudVertexBot (Vertex
  AI Search for the site owner), Claude-Agent, MistralAI-Index (Le Chat's
  search index) and MistralAI-Training. `doctor` reads a robots.txt block of
  MistralAI-Index as a search loss and of MistralAI-Training as a training
  opt-out.

### Changed

* **Yandex in `cite`:** the default model is Alice AI (`aliceai-llm/latest`),
  the model behind Alice's answers; YandexGPT and the folder's other models are
  set with `cite.yandex.model`.
* **Perplexity:** requests go to `/v1/sonar`; the Sonar API has moved there
  from `/chat/completions`.
* Default models follow each provider's current list: `gpt-6.2-sol` for
  OpenAI, `gemini-3.8-flash` for Gemini, `grok-4.7` for xAI. Every one can be
  changed in `indexgap.json`.
* The OAI-SearchBot user agent used by `--probe-bots` is the current 1.4
  string.

### Fixed

* **Gemini sources:** grounding links are redirects through
  `vertexaisearch.cloud.google.com`, which made Google's redirect host look
  like the most cited site. A redirect now counts as the domain Gemini names
  for it, and is skipped when it names none.
* **YandexAdditional** was described as a crawler. Yandex documents it as a
  robots.txt rule only: it sends no requests, so it is no longer expected in
  logs or probed with `--probe-bots`; Alice AI takes pages from the YandexBot
  index.

## 1.31.1 — 2026-12-03

The API providers added in 1.31 were checked against each service's current
documentation. Three of them did not search as intended.

### Fixed

* **GLM:** the `web_search` tool was declared without `enable: true`, and the
  documentation gives `false` as the default, so answers came back without a
  search. The default model `glm-4.5` is no longer accepted by the API; the
  default is now `glm-5.3-flash`.
* **DeepSeek:** the API now has web search. `cite` asks with the
  `deepseek_web_search` server tool and thinking disabled, which is how
  DeepSeek Chat searches, so DeepSeek answers are scored as searched answers
  with sources instead of answers from memory.
* **Sources:** site icons and images in search results (`icon`, `site_icon`
  and similar CDN addresses) were counted as cited pages, so a search
  provider's icon CDN could show up among the competitors' hosts. They are now
  skipped, and a repeated address in one answer counts once.
* **YandexGPT:** the key is sent as `Authorization: Bearer` with the folder in
  the `x-project` header, as in the AI Studio examples for the
  OpenAI-compatible API.
* **Qwen:** search runs in the `agent` strategy, which the documentation
  recommends for answers with sources.

### Changed

* OpenAI, Doubao and Mistral requests set `store: false`, so the prompts about
  the brand are not kept on the provider's side.
* GitHub Actions moved to the current Node 24 majors (`checkout@v7`,
  `setup-python@v7`, `upload-artifact@v7`, `download-artifact@v8`), in the
  composite action as well. Python 3.15 is listed among the supported versions.

## 1.31.0 — 2026-12-03

AI answers are now measured the way buyers meet them: whether an answer
*names* the brand, *recommends* it and *cites* its site are three separate
numbers, with the reason for every lost prompt and a check of the facts AI
states. The method follows the open OpenAEO audit (MIT); the code is written
from scratch in this package's style, standard library only.

### Prompt sets: `indexgap prompts`

* `prompts lint prompts.csv` checks the prompt set before anything is collected:
  * `prompt-branded-in-discovery`: the brand named in a discovery prompt;
  * `prompt-category-leak`: category words in a buyer-words prompt;
  * `prompt-words-imbalance`: fewer than a third of prompts in buyer words;
  * `prompt-few`: fewer than 20 discovery prompts;
  * `prompt-dup`: near-duplicate prompts.
* `prompts pack` writes a paste pack for collecting answers in the apps by
  hand: temporary chats, the copy button, a fixed folder layout, and three
  samples for the prompts closest to buying.
* `brand.json` holds:
  * aliases, localised ones included;
  * the domain, the market and the category words;
  * competitors;
  * `not_confused_with`: a brand mention in a sentence about a namesake is not
    counted.

### Measuring answers: `indexgap cite`

* `--import` reads answers from a markdown folder (`answers/<engine>/<id>.md`),
  an open-geo run artifact v1 or a canonry results export v1. Every answer
  carries `collected_via` (api, app_paste or browser), and the report never
  adds them together.
* For each answer:
  * the brands it names, in order;
  * whether our site is cited, and every cited host;
  * whether the answer searched the web or came from memory.

  The agent fills in which brands it actually recommends and, for every lost
  prompt, one reason: open ground, not in the running, cited but not picked,
  named but not picked, or wrong facts. These are kept on re-runs.
* Rates are computed on prompts that do not name the brand, each with its
  sample size:
  * recommended, mentioned and own-site cited;
  * first place and position;
  * share of voice for every brand.

  They are split by engine, prompt type and words, and the report opens with
  the gap between category-words and buyer-words prompts.
* New findings:
  * `untracked-competitor`: a brand recommended in 2+ answers that is not tracked;
  * `up-for-grabs`: prompts where no answer recommends anyone;
  * `cited-not-named`: our site is cited but the brand is not named;
  * `own-page-dependence`: recommendations that rest only on our own pages.
* `--facts` compares prices and numbers that answers state about the brand
  with the site build, a dataset or the live site. `ai-fact-wrong` names the
  claim, the right value, the page that has it, and the URL the answer cited
  next to the claim. Competitors' comparison pages are flagged.
* `--targets targets.csv` lists the third-party pages the answers cite,
  weighted by answers. With `--fetch` they are grouped:
  * often cited, we are absent;
  * we are listed below competitors;
  * directory or ranking;
  * unreadable.

  An unreadable page is never counted as "absent".
* `--baseline` applies Fisher's exact test to the recommended, mention and
  citation rates, and refuses to compare runs with a different prompt set or
  collection method.
* More engines:
  * **API** (all need `--send` and your own keys): DeepSeek (its API has no
    web search, so answers come from memory and are marked so), Qwen, GLM,
    Doubao, Mistral and YandexGPT.
  * **App folders:** answers from DeepSeek, Qwen, Kimi, Doubao, Yuanbao,
    ERNIE, GLM, Alice AI and Le Chat are recognised.
  * **Matching:** brand names are matched in Chinese, Japanese and Korean
    answers too.

### Site checks for AI

* `ai-crawler-blocked` covers more of what each block does:
  * Google-Extended also removes the site from grounded answers in Gemini,
    while Google Search and AI Overviews are unaffected;
  * YandexAdditional is now known: blocking it keeps the site out of Alice AI
    answers.
* New `price-not-text` (warning): a pricing page whose HTML has no price, so
  AI quotes prices from third-party pages. An empty JavaScript shell is
  reported only as `js-shell`.
* New `lastmod-fake` (warning): 90% or more of a sitemap of 10+ addresses share
  one build timestamp. It replaces the doctor note and now also runs in `check`.
* New `doctor --probe-bots`: opens the home page as a browser and as AI bots
  and reports refusals and challenge pages. It always carries the caveat that
  CDNs verify real bots by IP; server logs stay the main source.

### Skills

* `indexgap-cite` follows the new order:
  1. logs and site checks;
  2. the prompt set;
  3. app answers, with a clean Claude run from an empty folder;
  4. API;
  5. scoring;
  6. facts;
  7. third-party pages.
* New `indexgap-aeo-fix` turns the loss reasons and `targets.csv` into a ranked
  list of specific actions, each tied to a row of the report, with rules for
  answer pages and comparison pages.

## 1.30.0 — 2026-11-27

This release covers the 17 findings 1.29 left open: 14 needed new design work
and 3 had been called working as designed. Each fix has regression tests. The
fixes were measured on the demo site, on a large real multilingual build and on
the adversarial test sites from every round.

### New findings

* `broken-image` (warning): a page refers to an image that is not in the build.
  It covers `<img src>`, `srcset`, `<picture><source>`, `<video poster>` and
  `<link rel=icon>`.
  * Addresses are resolved like links. For `/_next/image?url=…` and other
    image optimisers, the source file is checked.
  * Not checked: other hosts, `data:` and `blob:`, template placeholders, and
    endpoints without a file extension.
  * Builds that do not hold the site's images are skipped: `.next/server/app`,
    fetch mirrors and source repositories.
  * A build with no image files at all gets one note instead of a warning on
    every page.
* `stale-event-part` (warning): a page runs an ongoing event series and also
  marks up a past one-off event. The page is not reported as `stale-event`.

### Facts

* Years and dates on a page are compared with the row's year and date columns
  when a column name or a repeated template phrase ties them together.
  Mismatches are listed under `check-by-eye`, for example "1978 (row has 1987)".
  Copyright years, the current and next year, and years that are really prices
  or house numbers are not compared.
* `fact-drift` reports prices swapped between identically named plans or
  products in a translation: Basic $29 / Pro $49 shown as Basic $49 / Pro $29.
* An open-ended recurring event (`eventSchedule` without `endDate`) no longer
  hides every other date on the page.
* An ISO date-time such as `2027-02-20T09:00` is no longer listed as the
  quantity "20 T".

### Sitemap, IndexNow and doctor

* The content hash behind `lastmod` and the IndexNow queue notices changes to
  currency signs, minus signs and decimal separators: `$900` → `€900`,
  `-5` → `+5`, `1,500` → `1.500`.
* Upgrading keeps existing manifests valid. Old hashes are checked with the
  previous method and replaced quietly, so unchanged pages keep their `lastmod`
  and are not resubmitted.
* `doctor` keeps the index step when an export lists only pages the search
  engine declined to index.
  * Those pages show as lost, with the engine's reason, in the JSON and HTML.
  * Pages the export does not list are not counted as lost.
  * `--baseline` reports them as dropped out of the index.
* The `doctor` HTML report has a "Since the previous run" section with the
  `--baseline` / `--history` comparison. Before, it was only in the console
  and the JSON.

### Addresses and URL forms

* When a build has both `about.html` and `about/index.html`, the skipped file's
  links still count for reachability. Pages linked only from it are no longer
  false orphans.
* A page in a directory named `index` (`glossary/index/index.html`) is checked
  as its own page at `/glossary/index/`. VitePress-style `/section/index`
  links are unaffected.
* Some URL forms are reported only when the hosting does not serve them.
  `cleanUrls`, `trailingSlash` or a redirect rule keeps them quiet.
  * hreflang links in such a form give a `hreflang-bad-code` warning. Examples:
    `/de/a` for `de/a/index.html`, or `/de/a/` for `de/a.html`.
  * A page whose only inbound links use a form the host answers with 404 is an
    orphan at warning level.
  * `indexgap diff` warns when URLs change shape (`/x/` → `/x.html`) and the old
    form is neither served nor redirected.
* A link `/c.html` to a folder `c.html/` is no longer `wrong-link-form`.

### Duplicates and templates

* Large near-duplicate groups (30 or more pages) are checked in about linear
  time, with the same findings. A 10,000-page template site went from about
  15 minutes to about 1.5.
* The JSON lists large groups once in `duplicate_groups` instead of every pair.
  It caps each group finding's subject at 10 addresses, with `subject_total`.
  Report files shrink from hundreds of MB to tens.
* `--baseline` no longer reports a whole clone group as new when one page joins
  or leaves it. It still reads baselines from earlier versions.
* Sites over 400 pages no longer lose clones with many substituted words, and
  adding one page no longer changes the near-duplicate count.
* `template-skeleton` finds template pages with a shared URL ending
  (`/berlin-rent/`). With stricter conditions it also finds bare URLs
  (`/berlin/`).
* `heavy-images` also names pages whose inline `data:` images add up to more
  than 1 MB.

## 1.29.0 — 2026-11-27

A third round of 50 adversarial testers reported 413 weak spots. All were
reproduced against 1.28.0. 396 are fixed, each with a regression test. 3 are
working as designed. 14 need new design work and are deferred. The fixes were
measured on the demo site, on a large real multilingual build and on every
adversarial test site from the earlier rounds.

### New findings and notes

* `hreflang-relative` (warning): an alternate href without a scheme and host.
  Before, it showed up as a missing self-link or an unknown target.
* `hreflang-conflict` (warning): one code or x-default points at several
  addresses, or a page calls a sibling by a language the sibling does not claim.
* `redirect-home`: a stub that redirects to the home page. It is a warning when
  the stub still carries page text, and info for an empty alias.
* New notes:
  * sitemap protocol problems: over 50,000 URLs or 50 MB, relative `<loc>`,
    wrong namespace, invalid or future `<lastmod>`, one build timestamp on every
    URL, and `http://` or `www.` URLs when `--site` uses another form;
  * a declared charset that contradicts the bytes;
  * two pages that differ only in letter case;
  * hidden or service folders whose pages were skipped.

### Fact check against the dataset

* Prices with a scale letter are read at full value: `$2.54M`, `£2.6m`,
  `₹2.5 Cr`, `R$ 2,67 mi`. `$50 B&B` is not a billion.
* The same number in a clearly different currency (`$1,296` in the row,
  `€1,296` on the page) is critical.
* More price forms are read:
  * a dash for cents (`1.540,– €`, `18,000.- บาท`, `2,50,000/- रुपये`);
  * superscript cents;
  * many more currency signs and codes.
* Scale words multiply the number in Chinese, Japanese, Korean, Hindi, Bengali,
  Indonesian, Thai, Arabic and Persian (`1億2000万円`, `₹1.5 लाख`,
  `1.5 แสนบาท`, `٣ ملايين`). A price 100× or 1000× off is now critical.
* Arabic, Persian, Hebrew and Urdu pages are read correctly:
  * Arabic comma thousands and the Persian slash decimal;
  * the shekel with gershayim;
  * invisible joiners next to digits.
* Currency signs glued to CJK or Thai text are read.
* Units are read in more forms:
  * declensions and plurals (месяц/месяцев, Monat/Monate, ヶ月/か月);
  * seconds, nights and decades;
  * distance, area and weight, so a value swapped between those columns is
    caught;
  * units in column names (`rent_usd`, `deposit_months`).
* Dates, times and ordinals no longer pass as facts. Dates with month names,
  short dates, times of day, `15th` and `2026年11月18日` no longer excuse or
  produce numbers. A Buddhist-era year is a year.
* `1 hour 30 minutes` against a 90-minute row is correct.
* Site constants are stricter:
  * a value with many differing rows is not a constant;
  * a constant does not cover a row with its own value;
  * a constant is checked in its own unit;
  * phone numbers and addresses never count.
* Dataset binding:
  * a stamped keyword meta tag no longer overrides the page slug;
  * a page is not tied to a row just because its title mentions the key;
  * duplicate slugs make the page ambiguous;
  * capitalised, non-ASCII, percent-encoded and NFD folder names bind;
  * ł, ø, æ, ß are transliterated.
* The check report shows dataset coverage and the rows that have no page.
* Zero-width characters and soft hyphens inside a price no longer hide a wrong
  number.

### Languages and hreflang

* `fact-drift` changes:
  * it reads more currencies and spellings;
  * it compares `<title>` and the meta description;
  * it keeps a price that shares its number with a percentage;
  * a single price off by exactly 10× is reported as a typo.
* A translation parked after the baseline is a new finding, so `--strict` fails.
* The exact-address rule takes the site address only from links to the site's
  own pages. It handles mixed http/https clusters, and it flags return links
  missing the slash or ending in `/index.html`.
* Sitemap hreflang is merged with partial in-page markup.
* `hreflang-in-body` stays quiet when `<head>` or the sitemap already links the
  versions.
* Language detection ignores model names, place names and lists of foreign
  titles. It judges text by its own `lang` attribute, and code in comments or
  hidden blocks no longer hides an untranslated page.

### noindex, canonical, redirects and robots.txt

* X-Robots-Tag:
  * it is read after directives with a value;
  * `netlify.toml` header syntax is read in full;
  * a www-only header rule no longer closes the bare domain.
* `<meta property="robots">` is not noindex.
* Several canonicals on one page give a warning, and the page counts as having
  none. A canonical in `<body>` is ignored with a note.
* Template copies with their own title and H1 whose canonical points at one
  page are critical.
* Redirect stubs are recognised in more forms:
  * `content="0; /path/"` without `url=`;
  * one-line JavaScript redirects;
  * Next.js `NEXT_REDIRECT` pages with layout text.

  Loops between stubs and stubs into a missing section are reported.
* robots.txt parsing is closer to Google's:
  * blank lines between User-agent lines do not split a group;
  * accepted typos are read;
  * rules are compared in percent-encoded form;
  * an allowlist file is not "whole site closed".

  New warnings: a full block of other search engines, and a partial AI-search
  block shown alongside a Googlebot block.

### Sitemaps

* A local sitemap index never fetches a missing child over the network and
  never swaps it for an unrelated file.
* `indexgap sitemap` changes:
  * it refuses to overwrite a foreign `sitemap-N.xml` without `--force`;
  * it encodes `--public-prefix` and writes IDN hosts in punycode;
  * it warns about URLs that a host redirect rule catches, URLs taken from a
    canonical in a form the build does not serve, a large drop since the last
    run, and robots.txt naming another sitemap.

### Duplicates, templates and the link graph

* Doorway clones are found more reliably:
  * clones where the city appears every few words;
  * multi-word or hyphenated cities;
  * LSH mode on large sites (498 of 500 test clones, up from 428).
  On a site built from one template per city or country, pairs that 1.28 called
  `similar` can now be critical `near-duplicate`. On a large real multilingual
  build about a hundred pages moved, all of them clones that differ in the
  place name and one paragraph.
* `check --baseline` warns when the baseline used a different duplicate method.
* `template-skeleton`:
  * two templates in one directory are found;
  * numeric and inflected slots are masked.
* Flat URLs (`/rent-town-N/`) count as a section.
* `same-opening` skips breadcrumbs and bylines.
* `thin` ignores the site-wide header and footer on pages without `<main>`.
* One-way hreflang no longer saves a page from being an orphan. A JavaScript
  language-selector root is a redirect stub.
* Broken links found in more cases:
  * a wrong letter case in the section;
  * a slash after a file name (`/faq.html/`);
  * a dangling symlink;
  * a folder with only a feed or asset.

  A folder named like a file (`c.html/index.html`) matches `/c.html`.
* `wrong-link-form` checks every form a page uses and links with a query
  string.
* `hub-missing-links` is no longer hidden by rotating "nearby" blocks.

### AI-search and structured data

* More question headings are recognised:
  * quoted, numbered, "Q:" or emoji headings;
  * question words in more languages.

  Imperatives like "Do your research first" are not questions.
* `no-structure` measures text by script, so it works on Thai, Khmer and Lao.
  `answer-short` and `answer-long` thresholds are scaled for CJK.
* JSON-LD:
  * `@id` references, schema.org IRIs and the `schema:` prefix resolve;
  * `1999` against `19,99 €` is caught;
  * identical blocks repeated on a page give one finding;
  * blocks inside `<template>`, `<noscript>` or `<svg>` are not read.
* Microdata and RDFa:
  * author and date count on pages of any size;
  * placeholder values do not count;
  * a hidden copy of a price no longer silences `microdata-mismatch`.
* Freshness no longer crashes on `9999-12-31` or a huge `grace_days`.

### Titles, images and HTML parsing

* Duplicate titles are grouped by the language of the text, not by `/ca/` or
  `/de/` path prefixes.
* An invisible-only title counts as missing.
* Widths count fullwidth characters as double.
* Alt checks cover images after `</main>` and respect `role="presentation"`.
  `img-alt-filler` catches template variables and stock file names.
* `heavy-images` scans the whole build root.
* HTML parsing is closer to a browser:
  * self-closed `<script/>` behaves as it does in a browser;
  * declarative shadow DOM counts as content;
  * an inline `<svg>` ends `<head>`;
  * stray `<![CDATA[` and meta refresh in attributes are handled.
* Decoding handles more broken input:
  * more mojibake (UTF-8 read as cp1251 or cp1252);
  * a UTF-8 page with a short legacy footer;
  * UTF-16 with an odd byte;
  * non-UTF-8 directory names.

### Frameworks and layouts

* Hugo `_index.md` and front matter `permalink`, `url` and `slug` set page
  addresses. Jekyll `_` directories are not pages, and `_posts` follow
  `permalink`.
* Next.js `.next/server` builds:
  * unlinked pages get route addresses;
  * the default locale has no prefix;
  * fallback shells are skipped.
* `init` finds Nuxt, VitePress, Astro and React Router build folders.
* `index.html` beats an old `index.htm`. Links to symlinked folders resolve.

### diff, baseline, doctor and portfolio

* `diff` changes:
  * it follows redirect targets through stubs and rules;
  * a redirect into noindex, a missing page or a loop is a warning;
  * redirects to the home page are critical;
  * vercel.json `routes` are read;
  * a new nosnippet is critical;
  * new check warnings are shown.
* `check --baseline` changes:
  * findings of checks turned off with `--no-aeo`, `--no-content` or a profile
    are listed as unchecked, not as gone;
  * full subjects make the 4th new item visible;
  * a malformed baseline is an input error.
* `doctor`:
  * new xlsx and zip index exports are read, with more column names and more
    GSC languages;
  * more log formats are read, with robots.txt checked against the logs;
  * pages blocked in robots.txt are not counted as indexable;
  * Copilot rows with 0 citations no longer count.
* `doctor --baseline` and `--history` changes:
  * pages that were deleted or closed are not "back in the index";
  * a change of index source or of logs is reported as "not compared";
  * damaged runs are skipped;
  * runs are ordered by save time with a timezone.
* `portfolio`:
  * keyword and path handling match `check`;
  * a failure stays with its project;
  * reports never overwrite foreign files or each other.

### Configuration, init and CLI

* `indexgap.json` next to the pages is found when check runs from elsewhere.
* `home` in the config works like `--home`.
* An ignore rule for `/` no longer accepts site-wide findings.
* `init` changes:
  * it checks a root-level static site from `.`;
  * it reads an existing config instead of shadowing it;
  * it rejects bad flags;
  * it quotes paths with spaces.
* `plan` and `brief` fixes:
  * single-letter intents are kept;
  * slug collisions use the dataset's own column;
  * long Cyrillic file names are capped.
* Piping into `head` no longer hides a failing `--strict`. An abbreviated
  `--lang` takes effect.

### Safety and speed

* robots.txt and hosting rules with many `*` wildcards are matched in linear
  time.
* A sitemap index on disk never goes to the network.
* `plan` briefs cannot be broken out of their comment.
* The zip size cap covers all tables together.
* `--dataset` checks on large sites no longer slow down quadratically.

## 1.28.0 — 2026-11-25

This release covers the five findings 1.27 deferred because the fix needed new
machinery. Each fix was measured on the demo site and on a large real
multilingual build: neither report changed. On the adversarial test sites only
the intended cases changed.

* **Hidden text is not visible text.** An FAQ question, a price or a rating
  hidden by the `hidden` attribute or by an inline
  `display:none` / `visibility:hidden` no longer counts as shown. This feeds
  `jsonld-faq-invisible` and `jsonld-mismatch`. These still count as visible:
  * `<details>` content and `hidden="until-found"`;
  * tab and accordion panels, and `aria-hidden` content;
  * React streaming placeholders;
  * an anti-flicker `<html>`/`<body>` hide.

  The text used by every other check is unchanged.
* **New `microdata-mismatch` warning.** A price, `lowPrice` or `highPrice` set
  in a microdata or RDFa attribute (`<meta itemprop="price" content="999">`)
  is now compared with the visible text, the same way JSON-LD is.
* **A template's shared text is not the site footer.** When one template is
  90% or more of the pages without `<main>`, its common body tail is now kept
  in duplicate comparison. So clones are near-duplicates whether or not other
  pages sit beside them. A real header or footer is still cut when:
  * it also appears outside the template;
  * it is marked up as a header or footer, or with the matching ARIA role;
  * it is made of links.
* **New `canonical-form` warning.** It covers a self-canonical in a form the
  file does not have:
  * `about.html` with canonical `/about/`, a 404 on static hosts;
  * `a/index.html` with canonical `/a`, which is a redirect.

  Host settings that make the form correct keep it quiet: `cleanUrls`,
  `trailingSlash`, or matching redirect rules.
* **A canonical to the http:// or www. variant is no longer "self".** Such a
  page gets `canonical-elsewhere` and is left out of the sitemap. It is
  compared with the address most pages use in their own canonicals, not with
  `--site`. A site written entirely on another address gets one note that
  suggests the right `--site`.

## 1.27.0 — 2026-11-24

A second adversarial round: ten testers built sites to fool 1.26 and reported
92 reproduced cases. 87 are fixed here, each with a regression test. Four are
deferred and one is by design. On a large real multilingual build the critical
count stays at 5. 35 declarative headings no longer count as questions, so
`no-question-headings` rises by 35.

### Closed pages and sitemaps

* **A sitemap no longer lowers `noindex` when it cannot be trusted.** This
  covers a stale or partial `sitemap.xml`, and one written for another host
  such as `localhost:3000`. It applies to `noindex` and `noindex-group`. When
  the sitemap lists fewer than half of the open pages, closed pages stay
  critical and the run says so.
* **Large closed catalogue branches (20 or more pages each) get
  `noindex-group`.** Closed documentation versions (`/1.2/`, `/v3/`, `/next/`)
  still count as a decision.
* **`portfolio` now counts like `check`.** It reads Next.js `robots.txt.body`,
  groups closed branches and checks `noindex` against a sitemap.
* **`--baseline`: a branch closed inside an accepted (ignored) group is new
  critical.** Pages absorbed into a group are no longer reported as gone.

### Facts

* **Fewer numbers pass without a match:**
  * a scale suffix no longer lets a page number match any row number: `$3k`
    next to `3 months` is critical;
  * a number from a column with a different measure no longer supports the
    page;
  * date and URL cells no longer give a row stray numbers.
* **More unit spellings are read:**
  * short units match long forms (`min` ↔ `minutes`);
  * CJK units followed by kana or hangul (`44分です`) are read.
* **Ranges:**
  * a year-like upper end of a price range is checked;
  * a descending range keeps its first end;
  * `$1,450 – 1600 Oak Avenue` is no longer a range.
* **Site constants need a rare second value.** A 5:3 split is per-row data.
* **Units in column names count** for computed totals (`rent_usd`,
  `deposit_months`).

### Framework builds

* **Pages under `/status/404/` and similar paths are checked.** Error pages are
  skipped only at the root.
* **SPA fallbacks and app shells are not checked as pages.** This covers
  `200.html`, the Gatsby app-shell fallback and Next.js `_global-error.html`.
* **A catch-all `200` rewrite is a soft 404, not a redirect.**
* **Fewer false findings on framework output:**
  * Next.js redirect stubs are not "empty shells";
  * an `x-default` to the language-redirect root is fine;
  * `check --sitemap` names redirect stubs listed in the sitemap.

### Structured data and AI search

* **JSON-LD `Infinity` / `1e400` no longer crashes the run.** NaN and Infinity
  are `jsonld-broken`.
* **`jsonld-mismatch` is stricter:**
  * a price is no longer matched from unrelated whole and cents numbers;
  * `16` is no longer matched by `$1,600`.
* **`jsonld-faq-invisible` checks more:**
  * the full question text is compared;
  * a nested FAQPage is checked too.
* **Fewer false or missed signals:**
  * `jsonld-no-type` flags `@context` without `@type`;
  * `ai-crawler-blocked` respects `Allow` rules;
  * empty or null author and date values do not count, and microdata or RDFa
    ones do;
  * a publisher given by `@id` reference counts;
  * "Who we are" is not a question.

### diff

* **Redirects that shadow pages still in the build are checked.** This covers
  Vercel `redirects` and Netlify forced rules.
* **Rules that never answer a crawler no longer hide 404s:**
  * a `_redirects` outside the publish directory;
  * conditional rules;
  * 404/410 answers.
* **A section rewritten to the home page is a soft 404.**
* **Sitewide canonical and URL-form changes are template changes.**
* **A meta-refresh into nothing is a warning.**
* **Findings follow a moved section.**
* **More redirect formats are read.**

### Generation, scale and configuration

* **`sitemap`:**
  * it no longer deletes or overwrites another tool's files;
  * it encodes `<loc>` and splits by size;
  * it warns about robots-blocked and over-long addresses;
  * it skips expired pages.
* **`plan` and `init`:**
  * `plan` keeps opposite-direction routes and reports slug collisions;
  * `init` keeps the site path and picks the right dataset.
* **LSH duplicate search:**
  * it is stable across baselines;
  * it no longer loses clone pairs;
  * the seams check is no longer quadratic: 30,000 pages take about 8 s
    instead of 105 s.
* **Configuration:**
  * one `indexgap.json` per run, applied whole even when the pages are deep in
    the project;
  * `content`, `aeo` and `freshness` settings are validated;
  * typos get a note;
  * `ignore` accepts full URLs.
* **Links:**
  * `hub-missing-links` works beside "nearby" blocks;
  * header `nofollow` stops the crawl;
  * `.md` / `.htm` / `INDEX.HTML` links are `wrong-link-form`;
  * unquoted meta refresh is a redirect;
  * nofollow links are kept;
  * links into an empty section get a note.

## 1.26.0 — 2026-11-17

Weak spots that a calibration run on a large real multilingual build showed,
plus the three cases left over from 1.25. On that build the critical findings
went from 142 to 5. The 5 that remain are real: four template duplicates and
one rule for parked translations.

* **Next.js builds: robots.txt and sitemap.xml are found.** The App Router
  writes them as routes: `robots.txt/` is a folder with `route.js`, and the
  response sits next to it in `robots.txt.body`. Both are now read from the
  build. The build's own `sitemap.xml` (a page list, not an index) is used
  without `--sitemap` for one thing only: a `noindex` page that the sitemap
  also leaves out is a decision and drops to info.
* **`noindex-group`.** When a section closes whole branches with one template
  rule, the report shows one finding instead of a hundred. It fires when three
  or more branches (`/visa/alpha/`, `/visa/beta/` …) are each at least 90%
  closed, with twenty or more pages in all, while most branches beside them
  stay open. The finding is critical, and the pages' own `noindex` becomes
  info. A sitemap that leaves them all out turns the finding into info.
* **`duplicate-risk`.** A template whose pages sit within five points of the
  near-duplicate threshold gets one warning. Before, each pair at 75–79% was a
  separate `similar` note, so the risk was spread over dozens of notes. One
  edit to the shared text then made the whole group critical at once. The
  warning covers five or more pages that differ in one path segment, and it
  lists them.
* **hreflang:**
  * links in `<body>` are no longer counted as alternates, and the page gets
    `hreflang-in-body`;
  * a return link that points at the http:// or www. variant, while the rest
    of the site uses another scheme or host, is a `hreflang-no-return`. The
    reference is the address the site itself uses most, not `--site`.
* **`template-skeleton` and `same-opening` are measured per section too.**
  Twenty stamped `/rent/` pages are reported even with seventy blog posts
  beside them.
* **argparse speaks Russian.** In Russian, the help scaffolding and argument
  errors (`error: the following arguments are required`) are translated too,
  on Python 3.9 to 3.15.

## 1.25.0 — 2026-11-16

An adversarial release: eight independent testers built sites designed to fool
IndexGap 1.24 and reported 76 reproduced cases where the report was wrong.
73 are fixed here, each with a regression test (about 110 new tests). The
other 3 are minor and wait for a later release. Expect **more findings** after
the upgrade: most fixes are about problems the report used to miss. A run on a
large real multilingual site found 4 new critical template clones and dropped
31 false title and description warnings. Its total went from 1876 findings to
1870.

### Pages closed from the index

* A canonical to the **home page or a section hub** is no longer taken for a
  print copy. Such pages get `canonical-elsewhere` and keep their other
  findings. Only print, AMP, PDF, embed, preview, mobile and pagination copies
  still count as variants.
* **robots.txt** has two new findings:
  * a `User-agent: Googlebot` group with `Disallow: /` is critical
    `robots-blocks-all`;
  * a partial block of an AI-search crawler or Bingbot (`Disallow: /rent/` for
    OAI-SearchBot) is `ai-crawler-blocked`.
* **noindex findings stay critical** in more cases:
  * a closed section still listed in `sitemap.xml` is no longer lowered to info
    as "looks like a decision";
  * pages listed in the sitemap with `?utm_…` are no longer lowered either;
  * neither are pages in a sitemap index whose child file could not be read.
* A `meta refresh` inside a `<script>` string or a `<template>` no longer turns
  a page into a redirect stub.
* `X-Robots-Tag: nosnippet` and `max-snippet:0` from `_headers`,
  `netlify.toml` or `vercel.json` are applied.
* Every draft marker gets a `still-draft` finding. A future publish date is
  info.

### Fact check against the dataset

* **When two values split a column evenly** (a deposit of 2 or 3 months),
  neither is a site-wide constant any more, so swapped values are reported.
* **Dataset cells with a glued unit** support the page: `34min`, `1450EUR`,
  `45m²`, `145000円`, `34分`.
* **Number spellings now read correctly:**
  * hyphenated compounds: `a 55-minute commute`, `a six-month deposit`;
  * singular and short units: `4 month`, `44 min`, `hrs`;
  * a space after the currency sign: `$ 2,900`;
  * both ends of a range: `$1,600–2,400`, `4 to 6 months`;
  * every item of a list: `3, 4 or 5 months`;
  * the `k` suffix: `$1.6k`;
  * CJK compounds: `14万5000円`.
* **"Computed from the row"** no longer accepts squares or calculations whose
  units do not match.
* **`<title>` and meta description** are fact-checked too.
* **Datasets:**
  * JSON (an array of objects, `{"rows": [...]}`, JSON Lines) is read, not
    misread as CSV;
  * an empty dataset is reported;
  * `--no-content --dataset` says that fact-checking was off.

### Languages

* **`fact-drift`:**
  * a changed percentage or a price in an explicit currency (€35 → €70) is no
    longer excused as a currency conversion;
  * an `x-default` that points at a shared language selector no longer switches
    the check off for the whole site;
  * bidi marks (`&rlm;`) next to a number no longer hide it;
  * Turkish `%85` and `TL` are read.
* **`lang-script-mismatch`** tells Chinese, Japanese and Korean apart. One
  inline `<code>` no longer turns language checks off.
* Thai, Lao, Khmer and Burmese titles are measured at their real width.
* Greek and Thai question headings count as questions.

### Templates and structure

* **Detection is wider:**
  * near-duplicate detection on sites over 400 pages no longer loses
    slot-substituted clones;
  * `low-uniqueness` is also measured per section;
  * `template-skeleton` catches headings that repeat the page's subject.
* **Redirect stubs** that point at a page missing from the build are a
  `broken-link`.
* **Pages reachable only through a `nofollow` hub** are `unreachable`.
* **`stale-year`:**
  * works under a path prefix (`--site https://example.com/blog`);
  * reads `in 2023,` and `for 2023.`.
* **URL collisions**: pages skipped because two files give the same URL are
  listed in the report, not only on the console.

### Comparing runs

* **`diff`:**
  * an SPA fallback (`/* /index.html 200`) is not a redirect, so deleted pages
    stay critical;
  * `:splat` and `$1` redirect targets are checked against the new build.
* **`check --baseline` and `diff` compare findings by their full subject.** A
  new `subject` field in the JSON lists every broken link, duplicate partner
  and invented number:
  * a new broken link after the first three is reported;
  * a second invented number on a page that already had one is reported;
  * fixing one item of a group is no longer a false "new" finding.
* **What counts as gone is stricter:**
  * a run without the dataset no longer reports fact findings as gone;
  * findings accepted through `ignore` are listed as accepted, not gone.
* **`doctor --baseline`/`--history`:**
  * a run without an index export no longer reports pages as back in the index;
  * runs from the same second are ordered correctly;
  * trend lines no longer split by output language.
* **`portfolio`** honours the `profile` and `dataset` in `indexgap.json`.
* **`brief`** gives colliding slugs their own files.
* The **HTML "Start here"** lists site-level criticals first.

### doctor

* **Index statuses:**
  * "Indexed: No", "Non-indexed" and "De-indexed" are not counted as indexed;
  * the Coverage column wins over an HTTP "Status: OK" column;
  * "Indexed, though blocked by robots.txt" zips count as indexed;
  * the `Indexation` summary counts pages, not URL spellings.
* **Gaps by section**: small sections stay in the table beside a dominant one.
* **Paths and hosts:**
  * root-relative paths resolve correctly under a `--site` path prefix;
  * slugs with a dot count as pages.
* **Access logs:**
  * the host field of JSON/CDN logs is respected;
  * a nested response status is read;
  * redirects and HEAD requests do not count as pages opened by AI search.
* **Citations** on another host get their own list.

### Robustness

* **No more tracebacks:**
  * a malformed log line;
  * a dataset cell over 128 KB;
  * a malformed `--site`.
* **Wrong config types are refused:**
  * a string where `indexgap.json` expects a list (`fact_units`) is rejected
    instead of being split into letters;
  * `--site` with a query string is rejected.
* **Build contents:**
  * symlinked directories are checked;
  * undeclared KOI8-R pages are detected.

## 1.24.0 — 2026-11-15

Four reports from the community — two pull requests by kirvahe merged as they
were, two issues fixed here. Thank you.

* **`stale-year` has an address** (#29). The finding is addressed to its
  section — `/plumbing/`, or `/` for the root — instead of an empty URL, so a
  baseline tells two sections apart and `ignore` can accept one of them. It
  stays in the site brief. A baseline taken with 1.23 shows each `stale-year`
  once as new and once as gone on the first run.
* **Numbers written as words** (#30). `check-by-eye` lists a number written out
  before one of the project's units — `twelve months`, `двенадцать месяцев` —
  in English and Russian, 2 to 99, shown as written. It is `info`, so `--strict`
  is not affected; a page with no written-out numbers gets the same output.
* **A canonical to a sibling page is not a copy** (#31). A canonical that
  points at an open page with another name and almost no common text — what a
  template does when it takes the address from the wrong variable — was a note,
  and the page's other findings disappeared with it: one template mistake took
  a demo run from 6 critical findings to 2. Now one such page is a warning,
  several pointed at the same page are critical, and they keep their other
  findings. Print copies, older versions with the same name and the same text
  at another address are still notes.
* **A number computed from the row** (#32). A product of two numbers of the
  page's own row, or a percentage of one (`$4,350` with `$1,450` and
  `3 months`), at least 100 and on a row of at most 12 numbers, goes from
  `unsupported-number` to `check-by-eye` with the arithmetic shown. Sums are not
  read: on a long row they explain almost any number. A column with the computed
  value is still the surest way.
* Tests close the files they read; CONTRIBUTING and the README scenario count
  are up to date.

## 1.23.0 — 2026-11-05

* **Prices and percentages in every script.** Currency words are read in
  Persian (`۳۵ دلار`), Urdu, Bengali, Hindi, Thai, Hebrew, Ukrainian, Japanese
  (`35ドル`), Chinese (`35美元`) and Korean (`35달러`); local dollar signs and
  abbreviations — `S$`, `HK$`, `A$`, `C$`, `R$`, `US$`, `RM`, `Rp`, `Rs.` — are
  prices in their own currency; a percentage written as a word (`85 per cent`,
  `85 процентов`, `۸۵ درصد`, `85 Prozent`) is a percentage. Before, these pages
  had no prices at all for `fact-drift` and the content checks.
* **A list shares its unit.** In `29, 49 and 149 dollars` or
  `۲۹، ۴۹، ۱۴۹ و ۲۴۹ دلار` every number is a price, not only the last one.
  A year before a comma (`In 2026, 15%`) is not a list.
* **`fact-drift` tells localisation from drift.** Prices converted under the
  same `$` sign — every number off by one factor, such as pesos against dollars
  — are not flagged; nor is a translation that shows clearly more prices than
  the original (a worked example the original lacks is a different text).
  On the ten-language calibration catalogue the wider parsing found three
  candidates, all of them one of these two cases; with the guards the result is
  zero false findings, and `check` on the whole catalogue is unchanged.

## 1.22.0 — 2026-11-03

* **`fact-drift` — the same fact in every language.** Prices and percentages
  of a page are compared with its translations in the same hreflang cluster:
  a `$35` fee that became `53 دولار` in the Arabic version, an 85% that became
  58% in the Indonesian one. The reference is the `x-default` target, else the
  English version. Compared only within one currency (a version that shows
  local prices on purpose is localised, not drifted); a translation that only
  drops a number is not flagged; closed translations are left out. Calibrated
  on a live ten-language catalogue: 294 clusters, 72 compared pairs, no false
  findings.
* **`doctor --history reports/`** keeps every run in that folder, compares it
  with the previous one automatically (no `--baseline`) and draws
  `reports/trend.html` — the funnel steps and AI-search coverage run by run,
  as an inline SVG chart with no dependencies.
* **Currency words after the number** in more languages: `35 dolar`,
  `35 долларов`, `1 200 евро` are prices now.

## 1.21.1 — 2026-11-03

* **Calibration sites are no longer named.** Checks are tuned on live
  projects; the repository now keeps only the general part. Code comments,
  tests, examples, skills and this changelog describe those sites as "a live
  multilingual catalogue", "a live community site" and so on; fixtures moved
  to a neutral niche with the same structure (same word forms, same question
  shapes, same scripts). `tests/test_no_private_names.py` fails if a known
  project name comes back — it stores SHA-256 hashes only. CONTRIBUTING has
  the rule.
* **`release-notes` workflow** rewrites the notes of already published GitHub
  releases from `CHANGELOG.md` on `main` (`workflow_dispatch`, `tags: all` or a
  list). Code, tags and PyPI files are untouched.

## 1.21.0 — 2026-11-03

Calibrated on a live multilingual catalogue: several thousand pages in ten
languages, including Arabic, Urdu, Persian, Hindi, Bengali, Chinese, Indonesian
and Malay.

* **`doctor --baseline old-doctor.json`** — what changed since the last run:
  funnel steps, pages that dropped out of the index or the sitemap and pages
  that came back, sections that newly became gaps or closed, AI bots that
  appeared or vanished from the logs. In the terminal and in the JSON under
  `baseline`.
* **`lang-text-mismatch`** — the script is right, the language is not: English
  under `lang="de"`, Indonesian under `lang="ms"`, Arabic under `lang="fa"`.
  New zero-dependency language identification by function words for about
  twenty languages (`indexgap/langid.py`); Indonesian and Malay are told apart
  by the everyday words that differ. No verdict unless one language clearly
  leads. On 400 sampled live pages: 394 matched their declared language,
  3 were correctly found to be in English (parked untranslated pages), 3 got
  no verdict.
  `img-alt-language` now also catches Latin-script alts in another
  Latin-script language.
* **Question headings in every language.** Question words now count in
  German, French, Spanish, Portuguese, Italian, Indonesian, Malay, Turkish,
  Arabic, Persian and Urdu at the start of a heading, and in Hindi, Bengali,
  Urdu, Persian, Chinese, Japanese and Korean anywhere in it. On the live site
  this removed 150 of 1,024 `no-question-headings`.
* **A closed page that is also left out of the sitemap is a decision.** With
  `--sitemap`, `noindex` on such a page is info, not critical; a closed page
  that the sitemap lists stays critical. On the live site all 136 critical
  `noindex` were legal and service pages deliberately left out of the
  sitemap, and they pushed real problems out of "fix in this order".
* **`doctor --verify-bots`** checks bot addresses against the ranges OpenAI,
  Perplexity, Google and Bing publish, or DNS where documented, and drops
  spoofed requests. Network only on that flag; Anthropic bots stay "not
  checked" because no ranges are published.
* **Vercel log drains** are read: the request sits under `proxy` and the
  User-Agent is a list. Such a log used to read as "no bots".
* **Sitemap entries are shown as written.** "In the sitemap but not on the
  site" printed the comparison key, which drops `www` — a sitemap of `www` URLs
  appeared to list the same addresses without `www`.
* **Counting words in more languages** for "check by eye": `3 Schritte`,
  `5 pasos`, `4 langkah`, `15 janvier` are not facts; `12 Jahre` still is.
* `re.split` with a positional `maxsplit`, deprecated in Python 3.13, fixed.

## 1.20.0 — 2026-11-02

* **AI crawlers from the server logs.** `doctor --logs access.log` (combined
  format or CDN JSON lines, `.gz` too, repeatable) shows which bots fetched
  which pages, split by purpose: training (GPTBot, ClaudeBot, CCBot), AI
  search (OAI-SearchBot, Claude-SearchBot, PerplexityBot) and fetches on a
  person's request (ChatGPT-User, Claude-User, Perplexity-User). A new funnel
  step, "opened by AI search", counts only the last two; sections AI search
  skips are highlighted like any gap by section; an AI bot that gets 401/403
  on most requests is named as a CDN or WAF block rather than robots.txt;
  errors are grouped by bot and status. No keys, no network. The User-Agent
  caveat is stated in the report.
* **Citations in the funnel.** `doctor --cite result.json` adds an
  `indexgap cite` measurement to the funnel next to Copilot's: cited pages,
  cited pages missing from the sitemap or closed from the index, and a "cited"
  column in gaps by section. `cite` now records in how many runs each URL was
  cited (`url_hits`); older measurements still read.
* **Measurements compared.** `cite --baseline old.json` compares a fresh
  measurement with a previous one, `--against new.json` compares two files
  without sending anything. A shift is "notable" only when an exact Fisher
  test separates it from noise (p ≤ 0.1), per question and per provider;
  competitors that appeared and dropped out are listed.
* **Agent skill `indexgap-cite`** (Russian and English) walks the agent from
  the logs to a dry run, the person's consent to spend, the measurement, the
  comparison and the funnel, and says what not to promise. `init` installs it
  and mentions it in AGENTS.md.
* **Numbers in every notation.** The invented-number check now reads Indian
  grouping (`12,34,567`), the Swiss apostrophe (`1'234.50`), the Arabic `٫` `٬`
  `٪` and the full-width `％`, scale words and signs (`万`, `億`, `만`, `억`,
  `тыс`, `млн`, `млрд`, million, billion, lakh, crore, Mio, Mrd…) and currency
  after the number (`9.900 €`, `9,900 ₪`, `٩٩٠٠ دولار`, `5万元`). `₹12,34,567`
  was read as 12.34; an invented `٩٥٪`, `9.900 €` or `5万元` was only "check
  by eye". The finding shows the number as written (`5万元`, not `50000 万元`).
  A number with a scale word in the data counts both as written and scaled.
* **Image alts in every language.** `img-alt-filler`: an alt that is a
  placeholder or a file name ("image", "фото", "صورة", "画像1", `IMG_2034.jpg`).
  `img-alt-language`: alts in another script than the page's `lang` — an
  untranslated template. An empty `alt=""` is decoration as WCAG intends, not a
  missing alt; it is reported only when every image on the page is marked so.
* **A test battery across languages:** 31 number cases and 21 alt cases in
  Arabic, Persian, Hebrew, Hindi, Thai, Chinese, Japanese, Korean, Greek,
  Russian and Western European notations, each through a real `check` run.

## 1.19.0 — 2026-11-02

* **Gaps by section.** `doctor`, and `check` when given a sitemap or an index
  export, split the funnel's losses by URL section and highlight the section
  that loses noticeably more than the rest of the site:
  `/rent/  lost 16 of 20  ← the gap is here`. "40 pages are not indexed" did
  not say what to fix; a section that loses most of them usually has one
  cause — its template, its hub links, its sitemap. A section is compared with
  the rest of the site, not with the average, which one bad section drags
  down. Sections under five pages are not highlighted, closed pages are not
  counted as lost, and a site that keeps everything under one folder
  (`/blog/…`) is split one level down. A subsection that holds the loss
  (`/rent/moscow/`) is named instead of its parent. The table is in the
  terminal, in the HTML report and in the JSON under `segments`.
* **`cite --dataset` works.** Taking the questions from the keyword set called
  a function that did not exist and ended in a `NameError` traceback. CI now
  runs pyflakes over the package, which catches a name like that without
  running the code.
* **`cite` compares domains correctly.** Removing `www.` used
  `lstrip("www.")`, which strips any leading `w` and dot: for `wise.com`,
  links to someone else's `ise.com` counted as yours, and competitors came out
  as `ikipedia.org` or `eb.dev`. Port, letter case and a trailing dot no
  longer split one host in two, and `--domain https://example.com/` now means
  `example.com`, not `https:`.
* **The docs site builds the same on every machine.** The `js-shell` finding
  had a second, stale wording in unused code, and `tools/build_docs.py`
  picked whichever file the file system listed first. The `fetch --render`
  tests also pass when run as root.

## 1.18.1 — 2026-10-31

* **Project skills that went stale are named.** `indexgap init` copies the
  skills into the project's `.claude/skills/`; `pipx upgrade` updates only the
  package. Two real projects still carried 1.14's skills, so their agent read
  instructions without `diff`, `fetch` or the new checks. `check` and `brief`
  now say which skills come from another version and that `indexgap init`
  refreshes them without touching `indexgap.json`.

## 1.18.0 — 2026-10-30

Everything 1.17.0 listed as "not yet", closed.

* **`indexgap fetch --crawl`** follows links breadth first from the home page
  and the sitemap. Every page records how it was found (`found_by`,
  `linked_from`); the summary lists pages found only by links — missing from
  the sitemap — and sitemap URLs no fetched page links to, plus broken links
  with the page they came from. Output is the same whatever `--jobs` is.
* **`indexgap fetch --render`** saves the DOM an installed Chrome, Chromium or
  Edge draws, for pages JavaScript builds (`--browser PATH` if it is not found).
  The browser reaches only the site: all its traffic, loopback included, goes
  through a proxy the package runs, which connects only to the site's host and
  port at the address resolved once — no other host, no DNS switch mid-run, no
  neighbouring port on your own machine, no cloud metadata address; WebRTC
  does not go around it. The
  sandbox stays on — as root on Linux it refuses until `--browser-no-sandbox`
  accepts the risk. A browser that hangs is killed after 60 s and the raw HTML
  is kept. Without `--render`, pages that look like empty JS shells are counted
  and the summary says to rerun with it.
* **`indexgap diff --dataset`** (and `--keyword`): the dataset is applied to
  both builds, so a number that is not in the data and is new in NEW is a
  `new-finding`. Before, diff compared invented numbers only when
  `indexgap.json` named a dataset. The JSON records it under `dataset`.
* **The GitHub Action runs `diff`.** A new input `old-root` (the previous
  build) runs `indexgap diff` after `check` in the same step: report and data
  in the same artifact, outputs `diff-report` and `diff-data`, its own summary
  on the run page, and with `strict` the step fails if either run fails.
  `diff-args` passes anything else to `diff`. Without `root` the new build is
  the `root` in `indexgap.json`.
* **`python -m indexgap.summary` reads diff data**: counts by level and the
  critical items, instead of refusing it.
* **`portfolio` reads robots.txt for reachability**, as `check` and `doctor`
  do: links on a page robots.txt blocks no longer make other pages reachable.
  A build robots.txt of a site under a base path is not the host's and is not
  applied (a note says so) unless the project names one in `robots`.
* **Memory**: paragraphs are stored as spans of the page text, not a second
  copy. A 3,000-page build peaks 20% lower in one process and 32% lower in
  parallel, with the same wall time and byte-identical output.

1,194 tests on 3.9, 3.12 and 3.15.

## 1.17.0 — 2026-10-30

What 1.16.0 left open, closed — and three commands the package was missing.

**New**

* **`indexgap diff OLD NEW --site URL`** — what a deploy breaks, before it goes
  live. Two builds of the same site are compared: pages that disappear with no
  redirect (`_redirects`, `netlify.toml`, `vercel.json` are read), pages that
  close (noindex, a canonical elsewhere, a draft), titles, H1s and descriptions
  changed across most of one URL template, text cut by more than half, new
  pages per template, and critical findings the old build did not have. HTML and
  JSON like `check`; `--strict` fails on anything critical.
* **`indexgap fetch https://example.com --out-dir ./live`** — for a site you
  have no build of. URLs come from the sitemap (from `--sitemap`, robots.txt or
  `/sitemap.xml`); robots.txt is obeyed, other hosts are never requested, 500
  pages by default (`--all` to lift it). Pages are saved so that `check` reads
  them back under the same addresses, `X-Robots-Tag` headers go into `_headers`,
  statuses and redirects into `fetch.json`. It prints the next command to run.
* **Risk per template.** `check` groups pages by URL pattern and scores each
  template 0–100 by how many of its pages carry critical findings and warnings,
  weighted by severity. The five riskiest are printed, all are in the JSON
  under `templates` and in the report.
* **`lang-script-mismatch`** (warning): `<html lang="en">` over Chinese or
  Korean text. Search engines, screen readers and this package's own hreflang
  checks trust `lang`.
* **`wrong-link-form`** (warning): a link that reaches a page only because the
  checker forgives the difference — `/about.html` for `about/index.html`,
  `/faq/` for `faq.html`, another letter case. Static hosts answer 404. A
  redirect rule that covers the link silences it.

**Fixed**

* Hubs: letter pages of an A–Z index count as listings at any size, sibling
  pagination (`/plumbing-2/`) is pagination, and a rotating "nearby" block on
  the kids no longer hides a hub that links two of twenty.
* Links on pages closed in robots.txt no longer make other pages reachable —
  the crawler never reads them. `check` and `doctor` agree on it.
* `vercel.json` sources with regex groups (`:id(\d+)`, `((?!blog).*)`,
  `(.*)\.pdf`) match; a rule that cannot be read is named, not skipped
  silently.
* Dotted slugs (`/v1.2/`, `/asp.net`) and folders holding only a PDF are checked
  for broken links; only real file extensions are skipped.
* An inline `values = { "X-Robots-Tag" = "noindex" }` in `netlify.toml` closes
  pages again (a 1.16.0 regression).
* Pages over 4 KB got different verdicts than short ones: the `TODO` in a copy
  button and the "page with code" rule for `unfilled-slot` only worked on short
  pages.
* `fetch` prints remote text without control characters, so a crafted
  `Location` header cannot become a GitHub Actions command in a CI log.

**Memory**: word lists are shared instead of copied and link captions are
interned; a 3,000-page, 211 MB build peaks at 710 MB instead of 907 MB, with
byte-identical output.

1,142 tests on 3.9, 3.12 and 3.15.

## 1.16.0 — 2026-10-30

Four adversarial batteries against 1.13–1.15 — 86 scenarios on the page
signals, 59 on doctor, plan and CI, 74 on links, hubs and hosting rules — a
review of the concept, and fifteen built sites the package had never seen
(Japanese, Chinese, Korean, Russian and Persian docs; a 3,567-page Starlight
directory; a 6,238-page mdBook + rustdoc build). Roughly a third of the
scenarios failed. This release closes them.

**The concept**

* **A template is a unit, not only the whole site.** "Fix it once in the
  template" required a finding on 90% of *all* pages, so on a site where 170
  `/plumbing/<city>/` pages sit next to 30 blog posts it never fired. Pages are
  now also grouped by URL pattern; a finding on 90% of a 20+ page pattern is
  one template brief, and only those pages are collapsed into it — a blog post
  with the same finding keeps its own brief.
* **A dataset that joins nothing is loud.** When the dataset matched under half
  of the pages, the fact check silently checked nothing. Rows are now matched
  by a `slug`/`url`/`path` column first, a site-level `dataset-unbound` warning
  says how many pages found no row, and the rows that have no page are listed.
* **Accepted on purpose.** `"ignore": {"code": ["/path/*"]}` in `indexgap.json`
  keeps a finding out of the score, the briefs and `--strict`; the JSON keeps
  it under `accepted`. An unknown code is an error.
* **City-swap clones are near-duplicates again** when a facts box and a
  nearby-cities block differ: substituted slots are measured by token share in
  short runs, so they no longer hide a page that is otherwise identical.
* **`stale-year` judges a section's template**, not a page: one past year in
  five or more titles and a third of the section. "2019 Honda Civic" is about
  2019; "ES2017", "SQL Server 2019" are versions.
* **Advice that fits programmatic pages.** Near-duplicate help no longer says
  "point the canonical at one" for pages built for different cities — that
  hides the pages the site exists for; give each its own data, or merge pages
  for one query. Question headings and the short first paragraph are labelled
  heuristics, not search engine rules.
* **The 1,000-row Search Console export cap** is named when an export has
  exactly 1,000 URLs: whatever did not fit would otherwise count as "not
  indexed".

**False alarms closed**

* `unfilled-slot` was critical on 89 of 89 sampled documentation pages. With
  a dataset its columns decide whose variable `{{city}}` is; without one, a
  page with code examples gets a warning. `{{ft^2}}` is notation; `undefined`
  in "null vs undefined in TypeScript" is a topic, not a seam.
* Translations sharing a title or description are not duplicates.
* A `TODO` inside an attribute (Starlight's copy button) is not page text.
* Hosting rules: a `_headers` rule for another host — Cloudflare's own
  `https://:project.pages.dev/*` preview recipe — closed the whole production
  site; it no longer applies, and `! X-Robots-Tag` reopens. A commented-out
  `X-Robots-Tag` in `netlify.toml` is not a rule. `vercel.json` entries with
  `has`/`missing` apply only when their host condition matches the site.
  `bingbot: noindex` does not close a page for Google.
* Under `--site https://company.com/docs/`, links to `/pricing` or to other
  GitHub Pages projects are another part of the domain, not broken links; the
  build's own `robots.txt` there is not the host's and is not judged.
* Hubs: numeric slugs (`/products/1001/`) are pages, not pagination; a
  site-wide table of contents (mdBook's `toc.html`) links the section; a
  canonical twin is not a missing kid; Sphinx `_modules` is not a section.
* `noindex` on print, toc, search and 404 pages is info: generators close them
  on purpose.
* `plan` intent: Russian word forms (аренду, цену, стоимости, лучших, отзывов,
  недорогие) are labelled; "или", "how to book", "order of operations", "tank
  top", "vs code" are no longer commercial or transactional.

**doctor**

* A Performance export next to Bing or Yandex index lists was read as Google's
  index, and pages without impressions became "missing only from Google".
  Impressions are now detected per source and never judged as an index.
* near-page-one reads Portuguese, Indonesian, Turkish, Vietnamese and
  Ukrainian headers, never takes "Средняя позиция показа" for impressions,
  reads `3,000` as three thousand, leaves out closed pages, names the engine
  of every row, and sums rows split by fragments, http/https and `?utm_`.
* URLs are printed and stored as URLs, not internal keys; causes have stable
  `id`s; `duplicate_method` is a code.

**CI and data**

* Baseline: findings with a subject — which bot, which link target, which twin
  — are new when a new subject appears; unblocking OAI-SearchBot and blocking
  PerplexityBot used to read as "nothing new". A baseline saved with a BOM is
  read.
* `check` exits 2 when the `--sitemap` it was given cannot be read; `sitemap`
  refuses to write an empty file when every page is closed (`--force` to
  insist).
* The Action fails loudly on an unbalanced quote in `args` instead of dropping
  them, gives every run its own directory, and writes the step summary in
  UTF-8 on Windows. `indexgap.summary` refuses doctor, portfolio and plan JSON.
* `plan`'s rejected rows carry a stable `code`.
* `hub-missing-links` is one pass: 11 s → under 0.1 s on 40,000 pages.
* The root overview skill exists in English (`SKILL.en.md`); the stale
  `PUSH.md` is gone.

1,034 tests on 3.9, 3.12 and 3.15.

## 1.15.0 — 2026-10-29

Nine additions from a public list of 232 SEO tactics, sorted by one rule: what
a build-time, offline tool can check honestly for a programmatic site. Most of
the list is outreach, reviews and video — not this package's job. Twenty-odd
items were already covered; these were not.

* **`jsonld-mismatch`** (warning). The markup names an Offer price, an aggregate
  rating or a review count the visible text does not contain, in any spelling —
  `1,600`, `1 600` and `1600.00` are one number. Google's guidelines require
  markup to describe what the reader sees; generated markup drifts when the
  template takes it from one dataset column and the text from another.
* **`hub-missing-links`** (warning). A section page — `/plumbing/` — that does
  not link to some of its pages. One finding per section, naming them. Links
  from the section's pagination and from listing pages inside it (five or more
  links to the section's pages, as alphabetical indexes have) count. On dplyr's
  built site: 32 of 116 reference pages that the reference index does not list.
* **`stale-year`** (warning). "Best plumbers 2024" in 2026: a past year at the
  end of a title or H1, after "in"/"for", or next to best/top/prices/guide. A
  page with an earlier publication date, or with the year in its address, is
  history and is not reported; neither are "Windows 2000" or "since 2015".
* **`title-h1-mismatch`** (info): the title and the H1 share no word, with
  word forms (`plumber`/`plumbers`) and article prefixes (`أدلة`/`الأدلة`) taken
  into account.
* **`no-og`** (info): no og:title or og:image. **`no-viewport`** (warning): no
  meta viewport — Google indexes the mobile version.
* **`heavy-html`** (warning): HTML over 2 MB — Googlebot reads the first 2 MB of
  a file (Google's documentation, updated 2026-02-03). **`heavy-images`** (info,
  one per site): images over 1 MB in the build, the heaviest named.
* **`doctor`: near page one.** From a Search Console Performance → Pages export,
  pages at average positions 8–20 with at least 50 impressions, most impressions
  first — the cheapest pages to improve. Printed and written to the JSON as
  `near_page_one`.
* **`plan`: query intent.** Every kept keyword is labelled transactional (buy,
  price, near me, купить, цена), commercial (best, vs, reviews, лучшие, отзывы),
  informational (how, what, как, что) or left unlabelled; the counts are printed
  and the label is in the JSON, so the pages that bring customers can be
  generated first. Whole words only: "bestiary" is not "best".

Checked against ten built sites (APISIX, dplyr, hugo-theme-relearn, Zola,
MkDocs, a live events site, a live community site, a multilingual catalogue of several thousand pages, this package's own
docs): `no-viewport` and `jsonld-mismatch` stayed silent, as they should; two
false alarms the run found — a blog post about a past year, an Arabic article
prefix — were fixed before release. The demo site's titles lost their "in 2026"
so the demo does not age into `stale-year`, and gained a viewport. This
package's own docs had no og:image on any of 85 pages; they have a card now.

941 tests on 3.9, 3.12 and 3.15.

## 1.14.0 — 2026-10-19

**Big sites fit.** The scale reviewer generated programmatic sites of 5,000 to
100,000 pages. Time grew linearly, about 10 ms a page; memory did not fit: a
50,000-page `check` needed 18 GB, more than a 16 GB CI runner has, and 7 GB
ended at about 17,000 pages. Now:

| | 1.13.1 | 1.14.0 |
|---|---|---|
| `check`, 50,000 generated pages | 516 s CPU, 18.1 GB | 150 s, 5.1 GB |
| `check`, 100,000 | about 36 GB (not run) | 389 s, 9.8 GB |
| `sitemap`, 50,000 | 230 s | 39 s |
| Apache APISIX, 5,546 pages | 104 s, 1.14 GB | 31 s, 0.58 GB |
| hugo-theme-relearn, 2,298 pages | 25 s, 324 MB | 6.4 s, 180 MB |

* Pages are parsed in up to eight processes (`INDEXGAP_JOBS` sets the number;
  sites under 2,000 pages and library calls stay in one). The output is the same
  byte for byte, whatever the number of processes and whatever `PYTHONHASHSEED`.
* Near-duplicates: shingles hashed once per word, signatures streamed instead of
  every page's shingle sets held at once, no union set per candidate pair.
* Boilerplate is counted in bounded memory with identical results; words are
  interned; `url_key` and `normalize_url` are memoised — sidebars repeat the
  same thousand links on every page.
* Two inputs were quadratic: a site where every page has a twin URL (`x.html`
  beside `x/index.html`), and the directory walk order leaking into output; the
  walk is sorted now, so the lists in the console are the same on every machine.
* Near-duplicate group briefs are named after the group's first page instead of
  `group-NNN.md`: one new pair used to renumber hundreds of files.

On relearn the findings are identical to 1.13.1. On APISIX the near-duplicate
findings are identical; 52 of 275 `similar` pairs (info, 0.55–0.73) went and 40
came — that band is sampled by LSH, and the new hashing samples it differently.

913 tests on 3.9, 3.12 and 3.15.

## 1.13.1 — 2026-10-18

* **Markdown with Windows line endings.** A file saved with CRLF was one block:
  `\r\n\r\n` did not count as an empty line, so paragraphs, list items and
  pipe tables of 1.13.0 were wrong on every such file. Line endings are
  normalised before Markdown is read. Found by the Windows job of CI on the
  1.13.0 tag — the test of it now writes CRLF on every system.
* The wrong-root hint prints its path with forward slashes on Windows too.
* The GitHub Action takes an `artifact` name, and replaces the artifact if it
  exists: used twice in one job, the second upload failed with 409.

## 1.13.0 — 2026-10-18

The third audit. Eight reviewers at once, each from a side the previous two did
not cover: twelve more site generators, a seeded 757-page catalogue measuring
what is *missed* rather than what is wrongly reported, messy input, scale,
the truth of the documentation, an agent following the skills on a generator
project, mutation testing of the suite, and the tools indexgap competes with.
Tests: 573 → 911. Across eleven of the twelve new sites critical findings went
from 14,699 to 2,720; what remains was sampled by hand.

**What it now catches that it did not**

* **`unfilled-slot`** (critical). The most programmatic of programmatic
  failures had no check at all: `{{city}}`, `{city}`, `${city}`, `%CITY%`,
  `{% %}` in the visible text, title, description, headings or JSON-LD;
  `undefined`, `NaN`, `null`, `None`, `[object Object]`, `$NaN`; a bracketed
  dataset column such as `[City]`; lorem ipsum. An empty place in a title or a
  heading — `Plumbers in , TX`, a title opening with ` | Brand` — is a warning.
  Code blocks, scripts, comments, TeX formulas and Markdown sources (where
  `{{ }}` is Hugo's and Jekyll's own syntax) are not judged. On the seeded
  catalogue: 40 pages found, none of them false; on a live events site, a live community site and
  a multilingual catalogue: nothing, as it should be.
* **`llm-leftover`** (warning): "As an AI language model…", "Certainly! Here
  is…", "Конечно! Вот…" left in place of the text. **`mojibake`** (warning):
  `CafÃ©`, `Weâ€™re` — UTF-8 read as Latin-1 somewhere in the pipeline.
* **`broken-link`** (warning). `link_graph` had always collected links to pages
  the build does not have, and used them only to guess a wrong root. Now each
  page gets one finding naming the targets. A link counts only if it points
  into a section that is in the build (checking `/blog` does not make every link
  to `/pricing` broken), assets and feeds are not pages, and the build's own
  server routes are known: Next.js `[lang]/start/page.js`, route groups,
  `[...slug]`. A catalogue's hundreds of links to its dynamic `/en/start` were
  the false alarm that made this rule.
* **`robots-blocks-page`** (critical). robots.txt rules were parsed but only
  `Disallow: /` was read. Each indexable page is now matched the way Google
  matches: the agent's own group beats `*`, the longest rule wins, `Allow` wins
  a tie, `*` and `$` work.
* **X-Robots-Tag from hosting files.** `noindex` sent as a header from
  `_headers` (Netlify, Cloudflare Pages), `netlify.toml` or `vercel.json` — in
  the build or one level up — closes the pages it matches, and is named.

**False alarms on twelve more generators.** Hugo, Docusaurus with i18n,
VitePress, Hexo, Pelican, Gatsby, Nuxt, Eleventy, pkgdown, Docsify, Next.js;
about 15,000 findings, most of them critical, came from six causes:

* hreflang and content were judged on pages that will never be in the index —
  Hugo's print copies (`index.print.html`, canonical to the main page), old
  documentation versions. They are not any more; a translation whose canonical
  points at another language is still reported, because that is the conflict
  that kills the cluster.
* One decision to close a page gave two criticals (`noindex` and
  `canonical-elsewhere`); a closed section of 4,000 pages gave 8,000. Now: one
  finding per page, and a section where at least 90% of 20 or more pages are
  closed becomes one note, its pages lowered to info. A whole closed site is
  still the disaster it was. A copy canonicalised to an open page of the same
  language is info ("consolidated variant").
* `.md` files inside a built site — Hugo's `index.source.md` beside every page,
  Docsify's `_media/` — were pages.
* One malformed link (`https://x.org][1`) killed a 47,000-page run with
  `ValueError: Invalid IPv6 URL`.
* A flat `filter.html` without a canonical was reported, and written to the
  sitemap, as `/filter/` — a 404 on GitHub Pages, S3 and nginx. A flat page now
  gets the form the site's own links use (`filter.html`, or `/about` for a
  Next.js export), and `name.html` when nothing links to it.
* `same-opening` read a site banner and menu as the opening of the text on
  pages without `<main>` (21,756 warnings on pyvideo.org). The opening is now
  counted after the page's heading.

Also: the root-mismatch hint printed the wrong directory, and now says when the
real cause is links without the site's base path; robots.txt pointing at a
sitemap the build does not have is named instead of recommended.

**From the seeded catalogue.** `answer-short` stood on 98% of pages because the
"Updated September 2026" line was taken for the first paragraph; a dateline or
byline no longer is. "Rated 4.6 out of 5" made the 5 a fact to check by eye.
`doctor` with three engines counted a page found in one index as "missing only
from" both others; "missing only from X" now means present in all the rest, and
pages the engines disagree on have their own row.

**Messy input.** Encodings are read the way browsers read them: a page that is
valid UTF-8 is UTF-8 whatever its stale `<meta charset>` says; a stray byte in
an otherwise UTF-8 file is one replacement character and a note, not the whole
page read as cp1251; `charset=` inside a description or a commented-out tag is
not a declaration; `iso-8859-1` means windows-1252; UTF-16 without a BOM is
recognised; Latin-1 text without a declaration is no longer read as Cyrillic.
240 KB of stray closing tags took 77 seconds and now takes a fraction of one; a
run of 48,000 `[` in Markdown took 4 seconds and now takes 0.03. `draft: true #
comment` is a draft (it went to the sitemap and IndexNow). NFD file names from
macOS match NFC links. The first attribute, `<title>` and `<base>` win, as in a
browser. An unclosed `<svg>` no longer hides the rest of the page. A read-only
output directory, a non-string value in indexgap.json or projects.json, deeply
nested JSON-LD on Python 3.9 and a NUL byte in a CSV were tracebacks; they are
one-line errors. An unreadable directory is named instead of silently skipped.
"Indexed, though blocked by robots.txt" and "URL is on Google" count as indexed.

**For agents on a generator project.** Briefs used to point at the built file
(`plumbing/dallas/index.html`, a path that does not exist from the project root)
and say nothing about it being built. Now the path is from the project root, a
built page's brief says the fix goes into the template, the data or the
generator, followed by a rebuild, and every brief ends with the exact command
that produced it — `--dataset` included, so the fact check is not silently
dropped. A near-duplicate group built from different dataset rows is a template
problem and is never to be canonicalised; a group in different languages is a
missing translation. Ordinary sibling links stay. `thin` no longer advises
taking pages out of the index, and names `checks.thin_words`. `notify` does a
dry run without the network, lists what would be sent, explains that deploy
comes first, and names open critical findings from the last `check`. The four
skills were rewritten from an agent's actual run: where to make the fix, the
order of publishing, the committed manifest, the new checks.

**First run.** `init` takes a complete build over Markdown sources (Hugo pages
checked as sources were all orphans), reads the site from the build's canonical
or og:url, ignores `$schema` lines and code-hosting homepages
(`https://openapi.vercel.sh/` was every Vercel project's site), and calls a
project with a dataset a catalogue. Without `--site`, `check` takes the address
from the files beside the pages and says so — the README demo runs as plain
`indexgap check .`. `--config`, and an indexgap.json next to the pages, are read
for the site and pages, as `--help` always said. A typo in `--sitemap` or
`--robots` is exit code 2, not a warning and 0; a portfolio where no project
could be checked is 2. Exit codes are documented. The JSON carries
`"schema": 2`, and funnel steps and cross-engine rows have stable `id`s next to
their translated names. `indexgap profiles` prints the thresholds it describes.
The docs site showed three checks at the wrong level and now shows every level a
check can emit.

**The suite itself.** A mutation run (3,253 mutants over six modules) found that
the tests killed 57%: lastmod could keep the old date after a text change, the
IndexNow queue could drop changed pages, near every threshold could move
unnoticed. 160 new tests take it to 82%. The run also found real bugs, fixed
here: a page that disappeared and came back kept its `missing_since`, and on
disappearing again was dropped from the manifest at once; `HTTP-equiv` in mixed
case was not a redirect; a menu list before `<main>` counted as the article's
list; the duplicate-group note counted LSH bands, not groups; `doctor` measured
thin pages in words while `check` used text volume.

**`check --baseline`: CI fails only on what is new.** A site with a hundred
critical findings could not turn `--strict` on — the build was red from day
one. Now the data of one ordinary run serves as the baseline: findings already
in it are known debt, and `--strict` fails only on new critical ones. A finding
is matched by page, check and level, not by its wording; the page address by
its key, so a baseline taken with `--site https://EXAMPLE.com/` still matches.
The same file can be both the baseline and the output. What appeared and what
is gone is printed and written to the JSON under `baseline`.

**A GitHub Action.** `uses: borisowlexa2010-star/IndexGap@v1.13.0` with `root`,
`site`, optional `baseline` and `args`. It installs the package from the tag
itself, writes a summary to the run page (counts, new critical findings, the
most frequent checks — `python -m indexgap.summary` does the same anywhere),
keeps the HTML report as an artifact and fails on critical findings. The
repository's own CI runs it on the demo site both ways: failing without a
baseline, passing with one. Python 3.15 joined the test matrix.

**A paragraph is prose.** On the built a live events site `long-paragraph` stood on 43
of 87 pages. Of the 55 blocks over 900 characters one was a paragraph: 53 were
tables read as "caption headers cell cell …" and one was a `<dl>`. On this
package's own documentation the same finding sat on the `<pre>` blocks holding
`--help` output. The advice that goes with it — break the block up with
subheadings — is harmful for a table.

A paragraph used to end only at `</p>`, `</div>`, `</section>`, `</li>` and at
the start of a `<p>` or a heading. A cell, a row, a `<dt>` and a `<pre>` ended
nothing, so everything between two of those boundaries was one block.

* Text of a `<table>` and of a `<pre>` is data, not a paragraph. It stays in
  the page text, the word count, the content hash and the `table` counter —
  those never came from paragraphs.
* A page that opens with a table is judged by its first paragraph of prose,
  not by the caption. A caption is the table's heading and is never a
  paragraph.
* A page with no prose at all still has blocks — each cell separately — rather
  than "found no paragraph, nothing to quote".
* A `<p>` inside a cell is still a paragraph: sites laid out with tables keep
  theirs.
* In a `<dl>` each term with its definition is one block, like a list item. A
  definition a thousand characters long is still reported.
* Markdown is read the same way: a pipe table and a `<table>` written in tags
  are not paragraphs, and every list item is its own block instead of the whole
  list being one.

a live events site: 43 pages → 1, the real paragraph. The documentation: 8 → 1, also
real. On 4,201 built pages of five other projects: 491 such blocks → 33, with
the page text, word count, hash, counters and headings identical on every page
and the first paragraph unchanged on every one.

Seen on the same run, and fixed as well:

* **Headings of the site template are not the article's.** `no-question-headings`
  counted the footer columns ("Platform", "Blog"), the related-reading box
  ("Keep reading") and the call to action together with the article's own
  subheadings: 23% of the median a live events site page's subheadings came from the
  template. Headings inside `<aside>`, `<footer>` and `<nav>` (or the matching
  ARIA roles) no longer count for it. `no-h1`, `many-h1` and the
  repeated-skeleton check still read every heading on the page.
* **An abbreviation is a label.** `vague-anchor` called "FAQ", "ROI", "API" and
  "ЖКХ" uninformative because they are shorter than four characters. Two or
  more capital letters are now read as an abbreviation; "here" and "тут" are
  still reported.
* **More places end a paragraph:** `<h5>` and `<h6>` (which are now headings
  too), `<figcaption>`, `<blockquote>` and two `<br>` in a row. A single `<br>`
  is still a line break inside the paragraph.
* **Markdown:** text right under a heading, with no empty line between them, is
  a paragraph; a numbered list counts as a list, so `no-structure` no longer
  fires beside one; a table inside a blockquote is a table.
* **`--out report.json` writes the data to `report.json` and the report to
  `report.html`.** It used to write the HTML report into the `.json` file, and
  the next run refused to overwrite it as "not indexgap report data". `--out`
  has a help text now.

## 1.12.0 — 2026-10-02

Until now the package had seen three sites of its author and examples written
around known findings. This release comes from running it on the built sites
of twelve open projects — eight generators, about 4,000 pages: mdBook, `just`,
MkDocs, HTTPX, isort, Zola, Jekyll, Immer (Docusaurus), pre-commit, Gin (Astro
Starlight), NetworkX (Sphinx) and Google's style guides (GitHub Pages
sources). It did not crash on any of them. It was wrong in five ways, each of
which would repeat on every site built with the same tool.

* **Language versions joined by hreflang are reachable.** Astro Starlight's
  language switcher is a `<select>`: there is no `<a>` between versions at
  all. On gin-gonic.com that made 1,122 of 1,225 pages "unreachable" — every
  translation. hreflang is a declared link, and a search engine follows it;
  such pages are counted in a note instead.
* **A short page is not a JavaScript shell.** A chapter page holding only its
  heading, a gallery page of thumbnails, a "TO WRITE" stub were said to have
  their text "drawn by JavaScript". They are static and short: a page with a
  heading or a rendered menu is thin, not a shell. An empty mount node is
  still one.
* **Template fragments are not pages.** `overrides/partials/nav.html`,
  `_static/webpack-macros.html`, `_includes/head-custom.html` ship inside
  built sites; each was an orphan with no title. A file with no `<html>`,
  `<head>` or `<title>`, or with template tags and no title, is skipped and
  named.
* **A GitHub Pages source is read as GitHub Pages builds it.** With
  `_config.yml` present, Markdown without front matter is a page, `README.md`
  is the home page when the directory has no index, and the first heading is
  the title. Reference-style links (`[C++][cpp]` with `[cpp]: cppguide.html`
  below), autolinks and inline `<a href>` are followed; a link inside inline
  code is not.
* **A page closed to indexing is not judged as content.** mdBook puts a
  `noindex` `print.html` and `toc.html` into every site; both got "no title",
  "thin", "no description". Only the closure itself and hreflang findings are
  kept for such pages.

Also from the run:

* `TODO:` in the visible text is a warning, not a critical finding: a style
  guide that explains TODO comments was "unfinished". The package's own brief
  markers stay critical.
* Pages too short to compare (under 25 words) are left out of duplicate and
  uniqueness checks — they are already reported as thin.
* Briefs show file paths with forward slashes on every system: the one failure
  of the first Windows run of the suite. Windows and macOS are required CI
  jobs now.

Across the twelve sites critical findings went from 1,606 to 397. What remains
was checked by hand and stands: docs published twice under two versions,
release notes served under eleven language addresses without being
translated, a root page that declares an hreflang cluster it is not part of.

573 tests on 3.9, 3.12 and 3.14.

## 1.11.0 — 2026-10-01

The second wave of the ten-reviewer audit: the findings rated high. Where a
check was silently off, it is on; where the tool wrote without asking, it asks;
and a large site costs a quarter of the memory.

**Checks that were silently off**

* **A template is recognised by what it substitutes.** A page that differs
  from its neighbour only by a city name every twenty words scored 0.6 on
  five-word shingles and drew no finding at all — five thousand pages of one
  template ended "Critical: 0". In a candidate pair, the few words each page
  has alone are treated as slot values and the similarity is taken again.
* **`low-uniqueness` works on multilingual sites.** Phrases were counted over
  all pages at once, so with two languages no phrase ever reached "90% of
  pages". They are counted within a language now.
* **Words are words in every script.** Hindi, Bengali and vocalised Arabic were
  split at their combining marks; Chinese was one "word" per clause, so two
  identical Chinese pages were never compared. The content hash keeps the old
  tokenisation, so no `lastmod` moves on upgrade.
* **hreflang declared in the sitemap is read** (`xhtml:link`), and a site with
  `/en/`, `/de/`, `/fr/` and a hard-coded `lang="en"` is no longer taken for
  monolingual and skipped.
* **Shared header and footer are trimmed on sites without `<main>`**, by a 90%
  majority rather than unanimity.

**Wrong verdicts**

* Links with `?utm_source=`, an IDN host against its punycode, and `:443` all
  resolve to their page; redirect stubs pass their target on (Hugo aliases).
* Build-directory names (`vendor`, `coverage`, `build`, `public`) are skipped
  only at the root of a project with sources — inside a built site they are
  sections, and used to vanish silently.
* Hugo's TOML front matter is parsed. A raw Markdown twin no longer displaces
  its HTML page.
* `is_shell` was wrong both ways: a 30-word contact page and a Chinese article
  were "JavaScript shells", a Vite build with one module script was not.
* FAQ markup is compared after unescaping and typographic normalisation; a
  dataset row claimed by a slug is not lent to a hub or a blog post by title.
* A tool name in an export's file name must be a whole word: `bing` is no
  longer found in `plumbing-pros.com`. xlsx rows are placed by cell reference
  and the sheet with addresses is chosen; GA4's `#` preamble is skipped.
* `doctor` names the pages: missing from the sitemap, closed but listed in it,
  listed but gone — and says so when the sitemap was built for another host.
  Citation counts are summed across URL variants.

**Writing only where asked**

* `indexgap sitemap` refuses to replace a `sitemap.xml` it did not write
  (`--force` to insist).
* **The manifest moves next to `indexgap.json` and is meant to be committed.**
  It was git-ignored and lived beside the pages, so a clean CI checkout made
  every page new on every deploy. A missing manifest is said out loud, and
  `notify --send` without one needs `--first`. An existing manifest beside the
  pages keeps working where it is; entries are matched by address key.
* A flat `about.html` whose canonical says `/about.html` keeps that address in
  the sitemap instead of `/about/`.
* An IndexNow POST is not redirected; a 202 is called pending.
* `init` refuses to write through symbolic links, ignores a `CNAME` that is not
  a host name, finds a Next.js or static build when there are no sources,
  trusts an existing `indexgap.json`, and no longer invents `./content`.
* The JSON beside a report is guarded like the report: `--out package.html` no
  longer replaces `package.json`.

**Also**

* Peak memory on a 4,273-page build: 4.4 GB → 0.95 GB; the run: 60 s → 42 s.
  Only the handful of tags the checks read is kept from each page's source.
* Parsing is linear on hostile input (unclosed fences, 40 KB of `[`).
* Mistyped thresholds are named; impossible ones are errors with words.
* `examples/demo-site`: ten pages with one of each common failure, to run
  before your own site. `--version`. The first advice in the console is no
  longer cut at 80 characters.
* The version lives in the package alone; the sdist carries the whole suite;
  tests cannot open a network socket.

558 tests on 3.9, 3.12 and 3.14.

## 1.10.0 — 2026-10-01

Ten independent reviewers went through the package before its public launch,
each on its own area, each required to reproduce what it reported. 83 findings
came back, 14 of them a wrong verdict on an ordinary site. This release is the
first wave: every critical one, the two security findings that mattered, and
what was needed around them.

**Wrong verdicts on ordinary sites**

* **The parser keeps a stack of open elements.** It used to count start tags up
  and end tags down — but `<img>`, `<br>` and `<hr>` never close, `<p>` and
  `<li>` need not, and a self-closing `<path/>` inside a skipped `<svg>` closed
  what it never opened. The footer leaked into the page text and into its hash,
  so a new year in the footer changed `lastmod` across the site; a logo in the
  header left a page with no paragraphs; an icon in the text dropped
  everything after it from the page.
* **Relative links resolve from the file.** A link from `about.html` to
  `contact.html` was resolved against `/about/`. Flat sites — Sphinx, mdBook,
  MkDocs, hand-written — got an orphan for every sibling link and a "canonical
  elsewhere" for a canonical pointing at itself. Markdown sources follow both
  habits: `[b](b.md)` from the file, `[b](../b/)` from the rendered address.
* **An export is read for what it proves.** A Search Console drilldown of
  "Crawled - currently not indexed", a list of excluded pages, a submission log
  — each was a list of addresses under an engine's name, and each was counted
  as proof of indexing. The `Issue` row of `Metadata.csv` and a status column
  now decide; such rows go to `excluded`, with the engine's own reason.
* **An impressions report is recognised by its shape.** Compare mode ("Last 28
  days Impressions") and the Japanese panel were not, and pages without
  impressions were again called not indexed.
* **`--live` asks about the address the engine knows.** It probed the
  comparison key — no trailing slash, no `.html`, no `www` — so a live page
  answered 301 or 404 and was reported as already dealt with. It now also reads
  every `X-Robots-Tag` header, `none`, bot-scoped rules and `<meta robots>`, and
  calls 429, 5xx and redirect loops "unknown" rather than "fine".
* **A publish date is not an event date.** A `date:` in front matter selected
  the events profile, and a Hugo or Jekyll blog had every post older than two
  weeks reported as something that no longer exists.
* **Numbers are read whole.** `1,299.99 USD`, verbatim from the dataset, was
  reported as an invented `299.99 USD`; a `3-5 days` range gave the row no
  numbers; and `$95` against `$60` in the data was not seen at all, because the
  currency was only looked for after the number.
* **Severity does not depend on the output language.** A blocked AI search
  crawler was critical in Russian and info in English: the level was derived
  from a Russian word inside an already translated message.
* **hreflang.** A one-way link to a page with no hreflang at all — the
  commonest broken cluster — was skipped. Regional versions were recognised by
  `<html lang>`, which is `en` on both `/us/` and `/uk/`, so correctly annotated
  pages were called duplicates. Any two- or three-letter first path segment
  (`/app/`, `/faq/`, `/api/`) counted as a language. Parked translations are
  recognised when the default language lives at the root.
* **A redirect stub must actually redirect.** An article quoting
  `NEXT_REDIRECT` in `<code>`, a page with a `<noscript>` refresh, a page that
  reloads itself every five minutes were all taken for stubs — and a stub loses
  its findings.
* **Not pages:** `404.html`, `500.html`, Next's `_not-found`; and for the
  sitemap and IndexNow, redirect stubs, Hugo's `draft: true`, Jekyll's
  `published: false` and a future `publishDate`.
* **A sitemap index whose children share its file name** (multilingual Hugo)
  resolved to itself and returned no addresses and no error.

**Security**

* `indexgap sitemap` deleted whatever the manifest called a stale shard,
  including `../` and absolute paths. Only `sitemap-N.xml` is removed now, and
  manifest entries are validated before they reach the XML.
* A sitemap index fetched over the network could name a local path as its
  child, or an internal address, or hundreds of files. A remote index leads
  only to http(s) on its own host; a local one never leaves its directory;
  200 files per run at most.
* 100 MB ceiling on anything read whole — responses, gzip, zip and xlsx
  members. XML that declares a DOCTYPE is refused.

**Also**

* No Russian in English mode: six strings bypassed the catalogue.
* hreflang alternates are collected in the one parse a page already gets. The
  check used to re-parse every document; a 4,273-page build is about 12% faster
  end to end.

462 tests on 3.9, 3.12 and 3.14.

## 1.9.5 — 2026-09-25

* **Breadcrumbs, bylines and a table of contents are not the answer.**
  a live events site places all three inside `<main>`, ahead of the text, and
  "Home / Attendee Retention" became the first paragraph: 35 of 39 pages were
  told their answer was under 40 characters. With navigation, `breadcrumb`,
  `byline` and `toc` blocks skipped, 3 remain — and what was hidden underneath
  shows: on 30 pages the real first paragraph runs 320–600 characters. The
  page text itself is unchanged; only the choice of the first paragraph moved.
  a live multilingual catalogue: 629 → 448.
* **"hreflang missing" no longer claims a translation.** A page at the same
  path under another language is a candidate, not proof: on a live community site
  `/en/lines/holidays` is about Halloween and `/hi/lines/holidays` about
  Propose Day. The warning now says to link them if they are translations and
  to leave them if each market has its own text.

385 tests on 3.9, 3.12 and 3.14.

## 1.9.4 — 2026-09-25

Two findings from a live community site that described pages that are not there.

* **hreflang is asked for only where there is a translation.** A page without
  alternates is reported when the same path exists under another language
  prefix, and the warning names that version (`/en/lines/holidays` →
  `/hi/lines/holidays`). A page with no counterpart — `/about`, the policies,
  `/hi/lines/shayari/bengali` — has nothing to link, and is counted in one note
  instead: 68 warnings on a live community site became 15. Translations published under a
  different slug cannot be matched by path; the note says to link those by
  hand.
* **A `.md` file beside built HTML is a file, not a page.** a live community site ships
  `auth.md`, agent sign-in instructions served as `text/markdown`. It was read
  as a page `/auth/` and reported as an orphan with no title, thin and missing
  from the sitemap — while the live `/auth` answers 404. When the tree holds
  HTML, a `.md` without front matter is skipped and named once; Jekyll and
  Hugo do not turn such a file into a page either. Markdown sources without
  HTML beside them are read as before.

384 tests on 3.9, 3.12 and 3.14.

## 1.9.3 — 2026-09-25

* **Images in a sitemap are not pages.** The reader took every element named
  `loc`, and `<image:loc>` is one. On a live multilingual catalogue 831 cover images
  entered the "in sitemap" step and the list "in the sitemap, but no such
  page", which read 833 instead of 2. Only `<url>/<loc>` counts now; images,
  videos and hreflang alternates inside a `<url>` are ignored.

380 tests on 3.9, 3.12 and 3.14.

## 1.9.2 — 2026-09-25

* **A redirect stub is not judged as a page.** On a live multilingual catalogue the
  `/connect` page in nine languages is a Next.js `NEXT_REDIRECT` stub to
  `/en/connect`, and the live site answers 307. Each stub, and the root, was
  reported for a missing title, a missing description, an empty JavaScript
  shell and a canonical pointing elsewhere: 39 findings about pages nobody
  sees. Stubs are still followed for the link graph; they no longer collect
  page findings, and the report says how many there were.

379 tests on 3.9, 3.12 and 3.14.

## 1.9.1 — 2026-09-25

* **A closed page is no longer asked for hreflang.** The package advises
  removing hreflang from parked translations; a live multilingual catalogue did exactly
  that, and 1.9.0 answered with 1,566 "hreflang missing" warnings on the same
  noindex pages — more than every other finding on the site together. A page
  that is closed to indexing, or a redirect stub such as a locale-switching
  root, is not part of any language cluster and is no longer counted. An open
  page without hreflang on a multilingual site still is.

378 tests on 3.9, 3.12 and 3.14.

## 1.9.0 — 2026-09-25

a live events site, the third live site, was clean page by page. What it showed was
how the funnel talks about data it cannot fully see.

* **An impressions report is no longer called an index.** The Search Console
  "Performance" export lists pages that had impressions; an indexed page with
  none is simply absent. On a young site with an average position of 15.5 the
  funnel said "in the index 12, lost 26 — no cause could be established". The
  26 had no impressions in three months. The caveat lived only in the HTML
  report. Now, when every panel passed is an impressions export and nothing
  else speaks to indexing, the step is "With impressions in search", the loss
  is "no impressions in the period", the causes section is "Why pages have no
  impressions" — in the console and in the HTML — and it points to Search
  Console → Indexing → Pages for the actual index status. A real index export
  alongside restores the index step.
* **`doctor --live`.** The engine's addresses that are not on the site are an
  echo of the past: on a live events site four of five "missing" pages already answered
  301 to the right place, and on a live community site six of seven stray hosts were
  already closed. `--live` checks each over the network and lists only what is
  left. A page is fine on 3xx, 404 or 410; a live 200 means the local build is
  stale. A host is fine if it sends `noindex`, answers 401/403, is gone, or
  redirects to another host. It is the only part of `doctor` that uses the
  network, so it runs only on the flag.
* **Redirects within a host are followed.** The first version of `--live`
  counted a host closed on any redirect, and on a live community site reported "8 of 8
  already fine" about the one real problem: gitlab.<site> answers 302 to a
  public sign-in page that carries no `noindex`. It now follows the chain on
  the same host and judges the final answer. Caught by reading the details
  behind the green line rather than trusting it.

Also confirmed on a live events site and now pinned by a test: `#fragment` rows
Search Console reports as separate pages are folded into their page, and
downloadable CSV templates are not taken for pages.

376 tests on 3.9, 3.12 and 3.14.

## 1.8.1 — 2026-09-24

The real Search Console export, downloaded by hand from a live account, was not
recognised as Search Console.

* **Google names its own archive** `<domain>-Performance-on-Search-<date>.zip`,
  in every interface language. That name is now enough to identify it. Before,
  the export was counted as a plain list of addresses, and the funnel said
  "there is no webmaster panel among the exports" about a file taken from the
  panel itself.
* **The Russian pages header is «Популярные страницы»**, without the «самые»
  the tool was looking for. Older exports that do say «самые» still match.
  In «Kлики» the first letter is a Latin K — Google's own typo; nothing depends
  on it, but it is recorded in the test that mirrors the real archive.

The zip support added in 1.5.1 had been tested on an archive built by hand. It
read the real one correctly; only the label was wrong.

359 tests on 3.9, 3.12 and 3.14.

## 1.8.0 — 2026-09-24

Three things a live Search Console export of a live community site showed the tool
getting wrong or keeping to itself.

* **The engine's addresses that are not on the site are finally shown.** The
  funnel counted them and printed them nowhere — not in the console, not in the
  HTML. On a live community site there were nine, and among them a staging host and an
  internal GitLab: the most important thing in the export never reached the
  person reading it. They are now listed by meaning — other hosts, grouped (the
  ones to close with `X-Robots-Tag: noindex` or a login), pages that no longer
  exist (redirect those with traffic), and files.
* **Every network request introduces itself.** Without a header urllib sends
  `Python-urllib/3.x`, which many firewalls refuse by default: the community site's
  sitemap answered the tool 403 and answered curl 200, and the report blamed the
  site. Sitemaps, IndexNow, the engine registry and the AI APIs now send
  `indexgap/<version> (+repository URL)`. The tool does not pretend to be a
  browser — a site is entitled to know who is asking, and to say no.
* **More than one sitemap.** `--sitemap` can be repeated, and when robots.txt
  declares sitemap files that were not passed, the tool names them with the
  exact flags to add. One `sitemap.xml` held 13 URLs; the three files robots.txt
  declared held 94, and the "in sitemap" step had been low by a factor of seven
  without a word about it. A broken file no longer hides the others.

357 tests on 3.9, 3.12 and 3.14.

## 1.7.0 — 2026-09-22

AI citations, observed rather than measured: Bing Webmaster Tools publishes
which pages Microsoft Copilot cited, and `doctor` now reads it.

* **New evidence kind: citations in AI answers.** Bing Webmaster Tools → AI
  Performance → Pages exports `"Page","Citations"`. Pass it like any other
  export — `--indexed ai-performance-pages.csv` — and the funnel gains a last
  step after the index: which pages Copilot actually cites. The format was taken
  from a live account, not guessed: every field quoted, `\r\n` line endings.
* **It is not merged into the index step, on purpose.** The export is a sample:
  on a live catalogue, 93 cited pages against more than a thousand
  indexed. Merged into the index, it would have declared everything else
  unindexed — the most expensive kind of confident wrong answer. Citation is its
  own step, it reports no "lost", and the report says that silence in it proves
  nothing about indexing.
* **What it shows that nothing else does.** Pages the AI still cites although
  you closed them from search — for pages closed under a payment provider's
  policy, that is not a traffic question. Cited pages that are missing from the
  sitemap. Cited pages that are no longer on the site at all. And the most-cited
  pages, with counts. On the live catalogue: 93 pages, 12,482 citations, and a
  Chinese guide cited 809 times.
* **Recognised by its signature column.** `Citations` appears in no other
  tool's export, so the source is identified with confidence and ahead of the
  file name — `bing-*.csv` became ambiguous the day Bing started offering two
  exports. The queries export from the same screen (`Grounding Query`) holds no
  page addresses; read silently it would have said "nothing is cited", so it is
  refused with the name of the tab to export instead.
* `doctor` no longer refuses to run with nothing but a non-panel export: a
  citations file alone is enough to build a funnel.

344 tests on 3.9, 3.12 and 3.14.

## 1.6.0 — 2026-09-22

The first run against a live Next.js site reported 12,556 critical findings.
About 600 were real. This release is what it took to say so.

* **A redirect stub is no longer taken for the home page.** Next.js serves the
  site root as a stub whose only content is `NEXT_REDIRECT;replace;/en;307;`.
  Taken for the home page, it had no links out, so about three thousand pages
  were declared unreachable. `NEXT_REDIRECT` and `meta refresh` are now
  followed to the real home, the report says so, and the stub itself is not
  counted as an orphan.
* **New site-level check `translations-parked`.** The site had closed 1,408
  translations with `noindex` and pointed their canonical at the English
  original — a holding pattern its own history introduced as temporary for two
  languages, two and a half months earlier. Page by page, that one rule
  produced 9,722 findings across seven checks: nine tenths of the report, with
  the one thing worth knowing buried in its own consequences. It is now one
  finding with a count per language, and it says whether the parked pages still
  declare hreflang, which is the part that actually contradicts the canonical.
  Five or more such pages make a rule; fewer are reported one by one as before.
* **Reachability is not judged on pages closed from the index.** Links exist so
  that a page is found and indexed; a `noindex` page has declined that. It no
  longer collects `orphan`, `unreachable` and `deep` on top of `noindex`, which
  stays.
* **Site-level findings lead "Fix in this order".** The list ranked by count
  only, so a site-level finding — always a count of one — never made it. That
  included `robots-blocks-all`, the most expensive finding in the package: a
  robots.txt closing the site to every engine lost its place to fifty thin
  pages. Site-level findings now come first, labelled `site` instead of `1`.

On the live site: critical 12,556 → 750, warnings 1,260 → 216, orphans
1,393 → 0. What is left is real: 55 near-duplicate groups, 40 indexable pages
with no link path to them, and 116 closed English pages worth a second look.
333 tests on 3.9, 3.12 and 3.14.

## 1.5.1 — 2026-09-15

The export Google Search Console actually hands you now works.

* **The Export button in Search Console gives you a zip, not a CSV**, and that
  zip holds `Pages.csv`, `Queries.csv` and the rest. Both zip and xlsx begin
  with the same two bytes, so the archive was routed into the workbook reader
  and came back as "the workbook has no sheets" — an error with no path from it
  to a fix, on the single most common data source there is. A zip without an
  `xl/` directory is now read as an archive of tables.
* **The sheet is chosen by content, not by name.** Search Console translates
  the file names inside the archive — the Russian panel ships `Страницы.csv` —
  so the sheet with the most address-shaped cells wins, and the queries sheet
  loses because it holds no addresses at all.
* **An archive with nothing readable in it says so**, and says what to do
  instead, rather than talking about sheets that were never the point.

## 1.5.0 — 2026-08-29

The first release meant to be installed rather than cloned, and the bug that
had to be fixed before it could be.

* **Reading a one-column CSV no longer depends on the Python version.** The
  single-column path told `csv` that the delimiter was NUL — a way of saying
  "there is no delimiter here". CPython stores the delimiter as a code point
  and reserves 0 for "not set", so Python 3.9 refused it outright and the read
  died with a `TypeError`. On 3.11+ the same trick was accepted as a real
  delimiter, which was worse: a value containing a NUL was split in two and
  nothing said so. The delimiter is now a control character verified absent
  from the file's own text, and a single-column file reports no delimiter at
  all, the way the xlsx path already did. 302 tests.
* **Install instructions that match reality.** The README promised
  `pip install indexgap` for a package that is not on PyPI yet — the first
  thing a visitor would try, and it would fail. Both READMEs now mark that
  line and show the source install beside it.
* **Repository hygiene.** The repository archive is no longer tracked, and the
  package metadata points at the repository under its actual name.

## 1.4.0 — 2026-08-29

`indexgap brief` — the check's findings turned into work orders, without the
package writing a word of the text.

* **New `brief` command.** A report answers "what is wrong with me"; a brief
  answers "what do I do". Each finding now carries an imperative fix, and the
  findings are laid out as markdown files next to the pages they belong to,
  ready for a person or an agent to pick up.
* **It still writes no text, deliberately.** This is not caution. The package's
  central check compares the numbers on a page against the row of the dataset
  that produced it. If the package supplied those numbers itself, the check
  would be checking its own output and would always be green.
* **Three placement rules, or it would just be the report again.** On the live
  2,970-page catalogue the check reports 6,074 findings; `brief` writes 966
  work orders. A finding that fires on nearly every page (or nearly every page
  of one language) is a property of the template and gets one brief, not 2,919.
  Near-duplicates are fixed as a group — a single page out of a group of 17
  cannot be fixed alone — so 588 duplicate findings become 72 group briefs.
  robots.txt, markup and hreflang clusters belong to the site, not to a page.
* **Each brief carries what the fix has to satisfy**: the profile's thresholds,
  the dataset row as the only permitted source of numbers, and the command that
  verifies the result. Thresholds come from the project's own config, so a
  brief never asks for 250 words where the check demands 400.
* **Dry run by default**, like `notify` and `cite`: it says how many briefs it
  would write and where, and creates nothing without `--write`. `--limit`
  (50 by default) keeps the heaviest pages first — 892 briefs is not a task
  list, it is a second report. 20 new tests (301 total).

## 1.3.0 — 2026-08-29

`indexgap cite` — measuring whether AI search cites you, and one bug the work
uncovered.

* **New `cite` command.** Asks Perplexity, the OpenAI Responses API, the Gemini
  API and Grok a set of real user questions and counts how often your domain
  comes back in the sources. It is the only part of the package that needs API
  keys and costs money, so it is a separate module, off by default, and sends
  nothing without `--send` — a dry run first states how many calls it would
  make and on whose bill.
* **It reports a share, never yes/no.** These answers are not deterministic:
  the same question twice returns different sources. Each question is asked
  several times and the table shows how many runs cited you. It also records
  who was cited instead, and brand mentions without a link.
* **It never claims the product.** What is measured is the API. OpenAI's own
  documentation says search is triggered by a tool and the model decides
  whether to search, which is not how ChatGPT behaves; Gemini's API grounding
  is not AI Overviews. Nowhere does the output say "ChatGPT cites you"; it says
  how many runs out of N through a given API returned your domain. Every report
  repeats that being cited is driven off-site — 0.66–0.74 correlation with
  mentions elsewhere against 0.19 with page count.
* **Fixed: `tr()` at module level froze the language at import.** Tables of
  finding descriptions, profile titles and source labels were translated when
  the module loaded — before `--lang` was parsed. `indexgap profiles --lang ru`
  printed a Russian heading with English profile names. A half-translated report
  looks broken, which is worse than either language. Those tables now hold the
  key, marked with a no-op `N_()` so the catalogue still sees them, and are
  translated at print time. 20 new tests (281 total).

## 1.2.0 — 2026-08-29

Multilingual and multi-region sites. The previous versions did not support
them — they quietly damaged them, and running against a live 2,970-page
catalogue in ten languages showed exactly how much.

* **Script, not the declared language.** Text volume and title/description
  lengths are now measured by the script of each page, in display width.
  Before, one project language was detected by majority and overrode every
  page: on the live catalogue it was `en`, so all 289 Chinese pages were
  counted as English — 201 "words" instead of 654. **All 174 `thin` findings
  on that site were false, and all 174 were Chinese.** Width also handles what
  a per-language factor could not: mixed strings, and the live catalogue's
  Chinese titles are only 43% Han, the rest Latin brand names and "Form B14".
* **Anchor length is judged only where length means something** — Latin,
  Cyrillic, Greek. **All 914 `vague-anchor` findings on that site were false**:
  «यमन» (Yemen) and «হোম» (Home) are three characters and whole words. Not one
  English page had the finding. For scripts with no vague-word list the tool
  now says nothing, which is more honest than 295 findings out of 296.
* **New `hreflang` module.** Missing self-reference, one-way links (Google
  discards the whole cluster, it does not count them partly), alternates
  pointing at noindex or foreign-canonical pages, a canonical that leaves the
  language and cancels the cluster, missing `x-default`, and language codes
  where a country code was meant (`uk` is Ukrainian, not the United Kingdom).
  It stays silent on monolingual sites.
* **Geo: same language, different country is not a duplicate.** `en-us` and
  `en-gb` are legitimately near-identical, and the old advice — "keep one, set
  a canonical" — would have killed the regional version. Pairs inside one
  hreflang cluster are excluded from duplicates and reported as their own line.
* **A finding covering one language is named as such.** On the live site
  `description-length` hit 289 of 289 Chinese pages: 10% of the site and 100%
  of the language. The first number means nothing, the second means the Chinese
  template was written to Latin lengths.

* **A hardcoded cluster is one finding, not thousands.** Two of the six live
  sites print the home page's hreflang cluster on every page, self-reference
  missing. That produced 5,498 findings on 1,100 pages — three per page for one
  template bug. Now it is a single line naming the cause; on that site the
  hreflang findings went 5,498 → 4.

Measured on that site: findings 7,200 → 6,074, `thin` 174 → 0, `vague-anchor`
914 → 0, `title-long` 275 → 80. 19 new tests (261 total).

## 1.1.0 — 2026-08-29

English output. The package was written in Russian, and Russian stays the
source language of every message — the translation key *is* the Russian string,
so the Russian output costs nothing and cannot drift from the code.

* **`indexgap --lang en`**, `INDEXGAP_LANG`, or your system locale. With no
  signal at all the output is English: the package lives on GitHub, and someone
  whose locale is unset is more likely reading English. A locale from the
  post-Soviet region gets Russian, since no translation of its own exists yet.
* **478 strings** translated: the CLI, the HTML report, all 49 finding-code
  descriptions, `--help`, every error message, the content-type profiles.
  A missing key prints in Russian rather than crashing the command.
* **English skills.** `indexgap init` installs `SKILL.en.md` when the language
  is English, and falls back to the Russian skill where no translation exists.
* **Language data is not translated, and that is enforced by a test.** The
  codemod that marked the strings also wrapped Russian stopwords, word endings,
  counting words and export-header hints. Translating those would have silently
  broken the checks for Russian sites whenever the report was read in English —
  a failure invisible in the output. They were unwrapped, and `test_i18n` pins
  them.
* 25 new tests (242 total), including one that runs every command in English
  and fails on a single Cyrillic character anywhere in the output.

## 1.0.0 — 2026-08-29

First stable release. The eight commands, the finding codes and the shape of
`indexgap.json` are now a promise: they will not change without a major
version. What is still open — calibration of the `events` and `ugc` profiles
against live material, and messages in languages other than Russian — needs
no interface change, which is why 1.0 is honest rather than early.

This release also reads any tool's export, not just a webmaster panel — and
the report never pretends they mean the same thing.

* **New `sources` module.** Recognises exports from Ahrefs, Semrush, Serpstat,
  Moz, Screaming Frog, Sitebulb, JetOctopus, OnCrawl, Netpeak, GA4, Matomo,
  Plausible, Umami, Cloudflare and the five webmaster panels — by filename
  first, headers second. A tie answers "I don't know" rather than inventing a
  label, because two exports under one label silently merge into one index.
* **Formats read as they come**: CSV with any delimiter and encoding, **XLSX
  without re-saving** (stdlib `zipfile` + XML — still zero dependencies), JSON,
  NDJSON, an XML sitemap, or a plain list of URLs. Relative paths from GA4 and
  Matomo (`/guide/visa/`) are completed against `--site`; without `--site` the
  file is no longer read as silently empty.
* **Each source keeps its meaning.** A panel answers "does the engine know this
  page". Analytics proves indexation only for pages someone visited. A crawler
  proves reachability. Ahrefs is *its* index, not Google's. The funnel step is
  renamed to match the evidence, a crawler export next to a panel triggers an
  explicit "this number is higher than real indexation", and engine-vs-engine
  comparison runs over panels only.
* **The keyword column is found** whether an export calls it `Keyword`, `Фраза`,
  `Запрос`, `Search Term` or `Query`; `--dataset` accepts XLSX too.

21 new tests (217 total).

## 0.6.0 — 2026-08-28

Calibrated against six production sites: 7,149 sitemap URLs, 5,041 pages
fetched and parsed. The run changed the tool in three ways.

* **One cause, not four findings.** Two of the six sites served every page as
  an empty JavaScript shell, and the tool reported 1,099 `js-shell` *and*
  1,099 `low-uniqueness` *and* 1,098 `orphan` — one disease counted four times.
  `checks.is_shell()` now decides once, checks that need text or links are
  skipped on a shell, and the run states how many shells it found.
* **Duplicates are groups, not pages.** 588 near-duplicate pages turned out to
  be 72 connected groups, the largest holding 24. The group count is now
  reported alongside the per-page findings.
* **A finding on ≥90% of pages is a template property.** `vague-anchor` fired
  on 2,970 of 2,970 pages; the culprits were a language switcher (`中文`) and a
  social link (`VK`). Anchor length is now measured with a CJK-aware rule and a
  short allow-list, and `checks.template_wide()` labels any code that hits
  almost every page as something to fix once in the template.

Also: thresholds in `profiles.py` are documented against the measured
percentiles instead of being asserted; 19 new tests (196 total).

## 0.5.0

* `indexgap init` — install into a project: detects the content directory,
  site URL, content type and dataset, writes `indexgap.json`, copies the four
  agent skills into `.claude/skills/`, extends `.gitignore`, optionally writes
  a marked block into `AGENTS.md`. Nothing project-specific is ever copied
  between projects, and the IndexNow key least of all.
* Bare `indexgap check` picks up what `init` recorded.
* Renamed from `pseo-kit`.

## 0.4.0

* Content-type profiles: `catalog`, `events`, `ugc`, `product`.
* `indexgap portfolio` — one run across several projects, shared problems
  reported as a share of each project's pages.
* `freshness` — `stale-event` for a passed date on a still-indexable page.
* Second adversarial review wave: 44 reproduced defects, several of them
  regressions introduced by the first wave's repairs.

## 0.3.0 and earlier

First adversarial review wave; URL key normalisation, encoding detection,
MinHash + LSH near-duplicate detection, bigram uniqueness, two-tier fact
verification, content-hash `lastmod`, IndexNow, the indexing funnel.
