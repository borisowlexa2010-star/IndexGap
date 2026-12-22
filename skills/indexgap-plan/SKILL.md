---
name: indexgap-plan
description: >
  Audit a keyword CSV before generating programmatic pages: drop exact
  duplicates, same-intent keywords and slug collisions before they become
  competing pages (cannibalisation); optionally lay out stubs carrying a
  brief. Use when someone brings a list of keywords, cities or products to
  turn into many similar pages. Triggers: plan pages from a CSV, dedupe or
  cluster keywords by intent, clean up the keyword list, keyword
  cannibalisation before launch.
---

# Planning the pipeline

```bash
indexgap plan keywords.csv --keyword keyword
```

No `indexgap` command: run it without installing as `uvx indexgap …` (needs uv),
or install it once with `pipx install indexgap`. From a checkout:
`PYTHONPATH=<path> python3 -m indexgap …`.

It shows how many rows will reach generation and what was rejected: exact
duplicates, slug collisions, identical intents. Row numbers in the report match
the file, header included.

**Intent is the point.** Two keywords meaning the same thing produce two nearly
identical pages, and the engine keeps one of them. Not creating the second is
cheaper than fixing canonicals later.

Two keywords share an intent when their meaningful words match after
normalising word forms: "hotel in lisbon" = "lisbon hotel" = "lisbon
hotels". "hotel in lisbon for families" is a different intent — it carries a word
the first one does not. The first row of a group is kept.

Show the person the rejected list and ask whether they agree. Do not decide
alone: sometimes a word-identical keyword is a separate intent they can see and
the algorithm cannot. Full breakdown with row numbers: `--json plan.json`.

Once agreed:

```bash
indexgap plan keywords.csv --keyword keyword --out-dir content --write
```

Each file gets frontmatter and a brief carrying the row data. Existing files are
never overwritten — the command is safe to re-run, and it reports how many it
skipped.

**Do not remove `keyword` from the frontmatter when writing the page.** Facts
are later verified through it: without it the check looks the row up by slug and
title, and when that is ambiguous it honestly refuses to verify. If your own
generator builds HTML pages, the template needs the same key:
`<meta name="keyword" content="…">`.

The stub's brief asks for at least 350 words (`--min-words`). The `thin`
threshold is 250 for the `catalog` profile and 120 for `events`: pass
`--min-words` to match the project's profile or `checks.thin_words` in
`indexgap.json`, so the brief and the check do not ask for different things.

**Remove `status: draft` once the page is finished.** The stub is marked a draft
on purpose: while the mark stays, the page reaches neither the sitemap nor the
IndexNow queue, and `check` reports it as unfinished. Removing the mark is the
last step of writing, not a cosmetic detail.

## What the rejections mean

| Reason | What it means |
|---|---|
| exact duplicate keyword | the row repeats verbatim |
| same intent as another row | see above; the first one was kept |
| slug collides with “…” | different keywords produce the same address |
| empty keyword | the keyword column is blank |
| the keyword contains no letter or digit | junk like `---` or `%%%` |

By default rows with partly empty columns are **not** rejected — the command
only warns about a column that is empty in most rows (more than half). A column
empty in fewer rows is not named: look at the data yourself. If incomplete rows
are useless for this project, switch the threshold on explicitly:
`--min-filled 0.7`.

## A brief for your niche

The default brief deliberately does not dictate the page structure — every
business has its own. If the structure for this project is known and repeatable
(a product card, say), write your own template and pass it in:

```bash
indexgap plan keywords.csv --keyword keyword --out-dir content \
    --brief my-brief.md --write
```

The template can use `{keyword}`, `{keyword_yaml}` (the same, quoted, for
frontmatter), `{variables}`, `{min_words}`, `{min_links}`, `{title_min}`,
`{title_max}`, `{desc_min}`, `{desc_max}`. Any other brace is an error; if you
need literal braces (a JSON-LD example, for instance), double them: `{{` and
`}}`.

## Page addresses

For non-latin scripts a slug becomes a short hash. If you need readable URLs,
add a column of ready-made slugs to the dataset and pass
`--pattern "{your_column}/index.md"` — the value goes in with no second
transliteration. The column can simply be called `slug`: a value the dataset
provides beats a computed one.

A slash inside a value becomes a hyphen: `plumbing/austin` gives
`plumbing-austin/index.md`. Nested addresses are built from separate columns:
`--pattern "{service}/{city}/index.md"`.

An empty column value in the template is a write error, not "put it at the
root": such rows are skipped with an explanation. The template cannot escape
`--out-dir`.

## If you have connectors

IndexGap never installs or calls MCP servers itself: you pull the data through
the connector, save it as a file (CSV or JSON, fields as returned) and pass it
to the command. Which connector fits which step, and what was verified:
`indexgap integrations --connectors`. Never scrape instead of exporting: no
export means say so. An unofficial server receives the user's key — do not
suggest one without a review of its code.

* Whichever tracker or keyword tool the user has (Ahrefs Keywords Explorer,
  Semrush, Serpstat, SE Ranking, SISTRIX, SpyFu, Keys.so, Topvisor), export the
  keywords to a CSV with a `keyword` column and pass it in: `indexgap plan
  keys.csv --keyword keyword`. `plan` does not need positions or traffic
  estimates.
* Have a rank-tracker export (Topvisor, Semrush Position Tracking, Ahrefs Rank
  Tracker, SE Ranking, Serpstat, SISTRIX, Keys.so)? Pass it as is:
  `indexgap plan --positions topvisor.csv` (or together with a dataset). `plan`
  shows demand by position band, keywords close to the top and without a
  position, and warns when a page already ranks for a planned keyword. The
  tracker is recognised by its header; if not, label it:
  `--positions semrush=file.csv`. Only the Ahrefs format is confirmed: for the
  others check in the output which columns were taken.
* The dataset already says which page is meant for each keyword (a `url`, `page` or
  `target_url` column)? Pass it together with `--positions`: `plan` lists the
  keywords for which **another page ranks**, per engine and region. For each, decide
  before writing anything new: strengthen the assigned page and link to it with that
  query, or give the keyword to the page that already ranks. Do not create a third.
* **Topvisor (Yandex and Google)** needs no manual export when the keys
  `TOPVISOR_API_KEY` and `TOPVISOR_USER_ID` are set: `indexgap topvisor projects
  --fetch` returns the project ID and region indexes, `indexgap topvisor positions
  --project-id ID --fetch` writes the CSV for `plan --positions`. With the IndexGap
  MCP server connected, `topvisor_projects` and `topvisor_positions` do the same
  with `fetch: true` and `send: true`.
* When the file holds several search engines or regions, decide by each one's
  breakdown, not by the overall summary, which takes the best position of all. If
  the output says the tracker may not check any deeper, "not ranking" is no reason
  to create a new page.
