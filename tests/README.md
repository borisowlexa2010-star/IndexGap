# Tests

Files are grouped by topic: the prefix says what a file tests. A new test goes into
the topic file of the module it tests, not into a file named after the release that
adds it. Merged files keep a banner comment per source file (`# test_129_g07.py`)
with that file's original description, so the history of each block is still visible.

Run everything with:

```bash
python3 -m unittest discover -s tests
```

| Prefix | What goes there | Files |
|---|---|---|
| `test_pages_*` | page and content checks in `check`: closed pages and canonical, hreflang and multilingual sites, templates and clones, links, build layout, HTML parsing, AEO markup, page signals, structured data, runs on real and third-party sites | `closed`, `multilingual`, `templates`, `clones`, `layout`, `links`, `parsing`, `aeo`, `signals`, `structured_data`, `corpus`, `live` |
| `test_facts_*` | fact checking against the dataset: prices, currencies, units, numbers in every script, binding a page to its row, dates and derived values | `prices`, `dataset` |
| `test_index_*` | what the indexes see: `doctor`, index and log exports, engines, markets, crawlers and bots, ordinary browsers | `doctor`, `sources`, `engines`, `markets`, `crawlers`, `browsers` |
| `test_submit_*` | handing pages to search engines: sitemap, IndexNow, Bing Webmaster, Yandex, Baidu, `indexnow push` | `sitemap`, `engines` |
| `test_ai_*` | AI search: `cite` and providers, prompts, site checks for AI search, AI browsers and referrers, entity, listings, maps, language identification | `cite`, `prompts`, `sitechecks`, `browsers`, `attribution`, `entity`, `listings`, `maps`, `languages` |
| `test_demand_*` | demand without a page: `ctr-gap`, `plan` and generators, query intent, `domain-check`, business types, the Topvisor API | `ctr_gap`, `plan`, `domaincheck`, `business_types`, `topvisor` |
| `test_cli_*` | the command line and the package surface: arguments, stability labels, startup, config, `init`, public API, report JSON schemas, MCP, skills, plugin, GitHub Action, integrations, `fetch`, user agent, security, hostile inputs | `main`, `stability`, `startup`, `config`, `install`, `api`, `schema`, `mcp`, `skills`, `plugin`, `action`, `integrations`, `fetch`, `user_agent`, `security`, `inputs` |
| `test_api_*` | one file per `indexgap.api` command function added in 3.1: the function equals the command's JSON, prints nothing, writes files only on request, and raises `IndexgapError` on bad input | `diff`, `ctr_gap`, `cite`, `crawlers`, `portfolio`, `status`, `prompts`, `fetch` |
| `test_storage_*` | how the package writes and reads its own files, and the key store | `files`, `keys` |
| `test_report_*` | comparing and presenting runs: `--baseline` and history, `diff`, portfolio, repair briefs, CI summary, `timeline` | `baseline`, `diff`, `portfolio`, `repair`, `summary`, `timeline` |
| `test_data_*` | reference data and the tools that keep it current; the product registry that keeps ids across files in step | `vendor_watch`, `products` |

Kept under their own names:

| File | Why |
|---|---|
| `test_registry.py` | the findings registry; `indexgap/findings.py`, `indexgap/checks.py` and `tools/build_docs.py` point to it by name |
| `test_i18n.py` | English output; `indexgap/locale/__init__.py` and `tests/language.py` point to it by name |
| `test_regressions.py`, `test_wave2.py` | the first and second adversarial review waves, kept whole; the guide cites `test_wave2.py` |
| `test_mutation_gaps.py` | behaviour no test held until mutation testing found it |
| `test_no_private_names.py` | no owner project is named in any tracked file |

Helpers, not tests: `helpers.py`, `language.py` (fixes Russian output), `nonetwork.py`
(forbids network access), `nokeys.py` (hides the real key store), `lang_texts.py`,
`content_corpus.py`, and `fixture/`. They are imported as top-level modules, so `tests/`
stays flat.
