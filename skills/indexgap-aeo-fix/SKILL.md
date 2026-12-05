---
name: indexgap-aeo-fix
description: >
  What keeps the brand out of AI answers, as a ranked list of gaps. Turns the
  loss labels in an `indexgap cite` result, `targets.csv` and `ai-fact-wrong`
  findings into gaps, each with the page, the evidence and the fix. Use after
  an `indexgap-cite` measurement, when someone asks "why doesn't AI recommend
  us", "what is missing", or "where do we start".
---

# What keeps the brand out of AI answers

No `indexgap` command: run it without installing as `uvx indexgap …` (needs uv),
or install it once with `pipx install indexgap`. From a checkout:
`PYTHONPATH=<path> python3 -m indexgap …`.

The input is an `indexgap cite` result with `recommended` and `loss` filled in
(step 5 of the `indexgap-cite` skill), plus `targets.csv` and any
`ai-fact-wrong` findings. Do not start without the labels: gaps without loss
reasons are guesswork.

## 1. From label to gap

| Label | The gap to look for |
|---|---|
| `open-ground` | no page on the site answers this exact question |
| `not-in-running` | the brand is absent from the pages the answer cites (`targets.csv`) |
| `cited-not-picked` | the cited page lacks what the answer needed: who it is for, price, limits, proof |
| `named-not-picked` | the reason the answer gives ("expensive", "missing feature") is not addressed anywhere |
| `wrong-facts` | a page states the wrong fact: the address from `ai-fact-wrong` |

Also look for blockers the package reports: an AI crawler blocked in robots.txt or
the CDN, prices only in an image or a script (`price-not-text`), text missing from
the source HTML.

## 2. Each gap is one row

| # | Gap: what is missing | Page | Evidence | Fix |
|---|---|---|---|---|

- **Page**: the URL on the site, or the third-party URL from `targets.csv`.
- **Evidence**: the report row that proves it — the answer's `engine/id`, a
  `targets.csv` row, a finding code — and how many prompts it affects.
- **Fix**: what to change, in one line ("state the price as text in the HTML",
  "allow OAI-SearchBot in the CDN", "correct the plan limit to the current one").
  Name the fix; do not write the copy.

Rank by the number of prompts the gap affects; `alternatives`, `vs` and `price`
prompts count double. Blockers that hide the whole site go first. Keep it to 5–15
rows. A row without a page and evidence is dropped: no "create quality content",
"build authority" or "improve E-E-A-T".

## 3. Limits

- Report gaps; do not write pages, page drafts, comparison pages or emails to
  third-party sites. The owner decides what to write and to whom.
- Every number comes from the collected answers, with its sample size. Do not
  promise a place in answers and do not quote other people's statistics.
- Do not generate `llms.txt`: the package deliberately does not.
- Say what to recheck in 2–4 weeks: the same prompts and collection method,
  otherwise `cite --baseline` refuses to compare.
