# Contributing

Thanks for looking. Four rules keep this package what it is.

## 1. No dependencies

`indexgap` runs on the Python 3.9+ standard library and nothing else. Not as a
badge — as a working constraint. Its audience includes people who do not
program, on machines where `pip install` of a compiled wheel fails. XLSX is
read with `zipfile` for exactly this reason.

If a change needs a library, it needs a different design.

## 2. A finding without a test comes back

Every check in this package exists because something was found broken, and
every one of those has a test that reproduces the original defect. `tests/`
is organised by topic — the file prefix says what is tested (`test_pages_*`,
`test_facts_*`, `test_index_*`, `test_submit_*`, `test_ai_*`, `test_demand_*`,
`test_cli_*`, `test_storage_*`, `test_report_*`, `test_data_*`); the full list
is in [`tests/README.md`](tests/README.md). A few files are kept whole because
they pin a review wave rather than a topic:

| File | What is pinned there |
|---|---|
| `test_regressions.py` | first adversarial review wave |
| `test_wave2.py` | second wave — including regressions the first wave's repairs introduced |
| `test_mutation_gaps.py` | behaviour no test held until mutation testing found it |
| `test_pages_live.py` | defects found only by running against production sites |

A new test goes into the topic file of the module it tests, not into a file
named after the release.

Run them with:

```bash
python3 -m unittest discover -s tests
```

A pull request that changes behaviour and adds no test will be asked for one.
Write the test so it fails before your change.

## 3. Never answer confidently when you don't know

This is the rule the package was rebuilt around, and it is worth stating
plainly because it is easy to violate while writing correct code.

* A check that fires on every page is not a list of things to fix — it is a
  property of the template, and must be reported as one.
* Two exports that cannot be told apart get the answer "I don't know", not a
  guessed label. A wrong label merges two indexes into one and silently
  destroys the comparison the report exists for.
* A crawler export is not proof of indexation. If the number in a funnel step
  came from something that isn't an index, the step says so.
* A threshold is a policy, not a discovery. Where the underlying distribution
  is continuous, say that out loud instead of implying a natural boundary.

Silence is a finding too: when a check could not run, the report states why
rather than leaving an empty section that reads like a clean bill of health.

## 4. Calibrate on real sites, publish only what is general

Checks get better on live projects — that is where every false positive in
`CHANGELOG.md` was found. What lands in this repository is the general part:
the rule, the test and an anonymised example. A real site's name, domain, URL
paths, niche-specific terms and exact page counts stay out of code, tests,
docs, issues and release notes: write "a live multilingual catalogue", use
`example.com`, and move a fixture to another niche with the same structure.
`tests/test_no_private_names.py` fails if a known project name slips in; it
stores only SHA-256 hashes, so it does not publish the names itself.

## Maintenance: vendor watch

Crawler lists, endpoints, prices and robots.txt rules in this package are
copied from vendors' pages, and those pages change without notice. The weekly
maintenance run checks them:

```bash
python3 tools/vendor_watch.py --fetch            # what changed since the snapshot
python3 tools/data_freshness.py                  # indexgap/data older than 90 days
python3 tools/vendor_watch.py --fetch --update   # after the changes are handled
```

The watched pages and the files each one `affects` are in
`tools/vendor_watch.json`; the snapshot is `tools/vendor_watch_state.json`.
A changed hash is a reason to read the official page, not a fact: change a
crawler, a number or a `date` in `indexgap/data/` only after reading it, and
add the test the change needs. Pages listed as unreachable (403, timeout,
anti-bot page) were not checked — run again from a network that reaches them
instead of updating anything. Commit the refreshed snapshot together with the
library change it led to.

## Style

Russian docstrings and comments, matching the existing files — they explain
*why*, not *what*, and several encode a defect that would otherwise return.
Code identifiers and log-level plumbing stay in English. Keep
`from __future__ import annotations` at the top of every module.

Before opening a pull request:

```bash
python3 -m unittest discover -s tests
python3 -m indexgap --help
```

CI runs the same on Python 3.9, 3.11, 3.14 and 3.15 on Linux, and on 3.12 on
macOS and Windows.
