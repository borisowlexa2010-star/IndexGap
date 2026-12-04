---
name: indexgap-aeo-fix
description: >
  What to fix so AI search recommends the brand. Turns the loss labels in an
  `indexgap cite` result and `targets.csv` into a ranked list of specific
  actions, each tied to a row of the report. Use after an `indexgap-cite`
  measurement, when someone asks "what do we do so AI recommends us", "where
  do we start", "which pages should we write", or "which sites should we get onto".
---

# What to fix so AI recommends the brand

No `indexgap` command: run it without installing as `uvx indexgap …` (needs uv),
or install it once with `pipx install indexgap`. From a checkout:
`PYTHONPATH=<path> python3 -m indexgap …`.

The input is an `indexgap cite` result with `recommended` and `loss` filled in
(step 5 of the `indexgap-cite` skill), plus `targets.csv` and any
`ai-fact-wrong` findings if there are some. Do not start without the labels:
a plan without loss reasons is guesswork.

## 1. Counting actions

Each action answers one label and moves specific prompts.

| Label | Action |
|---|---|
| `open-ground` | a page with the clearest answer to exactly that question |
| `not-in-running` | get onto the pages the answer cites (`targets.csv`), or build a page of the type it cites |
| `cited-not-picked` | fix the cited page: who the product is for, pricing, a comparison, proof |
| `named-not-picked` | find the reason the answer gives ("expensive", "missing feature", "for enterprises") and answer it on the site and in third-party sources |
| `wrong-facts` | fix the source of the error: the address from `ai-fact-wrong` |

An action's rank is the number of prompts it can move. `alternatives`, `vs`
and `price` prompts weigh twice as much as the rest because they are closest
to buying. Start with the most frequent label. Keep it to 5–15 actions.

## 2. Every action is specific

Each action names a page, an address or a fact, and links to its row in the
report: the answer's `engine/id`, a `targets.csv` row, or a finding. Good:

- "Get onto [page from targets.csv]: 6 answers cite it, it lists Keystone and
  Gatehouse, not us."
- "Fix the price on [page cited next to the error]: 3 answers quote the old plan."
- "Build an 'Us vs Keystone' page: Keystone's comparison page is cited in
  4 answers, and we have none."
- "Allow OAI-SearchBot in the CDN settings: 40 of 40 requests got 403."

Not allowed: "create quality content", "build authority", "improve E-E-A-T",
or any action without an address and a prompt count.

## 3. Rules for the pages you suggest

These are recommendations about how pages are built, not a promise of results.

- **An answer page** is titled with the buyer's exact question, in their
  words, not the category's. The answer goes in the first paragraph.
- **A comparison page** gives facts for everyone, ourselves included: price,
  limits, certifications, integrations. A page with facts only for
  competitors works for the competitors.
- **A self-ranked "top" list with us first** is the weakest evidence for AI.
  If it stays, say plainly that we made the list, and give checkable facts
  for every row.
- **Prices and limits** go in the HTML as text, not as an image or only in a
  script (`price-not-text` in `indexgap check`).
- Do not generate `llms.txt`: the package deliberately does not.

## 4. Third-party pages

From `targets.csv`:

- **"Often cited, we are absent".** These are candidates for a mention: reviews, comparisons,
  discussions. Suggest what to offer the page's author, but send nothing
  yourself.
- **"Directory or ranking".** Submit, if the product fits the rules.
- **"We are listed below competitors".** Update our listing: facts, prices,
  reviews.
- **"Unreadable".** Open it by hand before deciding.

This is also the input for the link-building skill. No link exchanges, site
networks or paid placements.

## 5. The report to the person

1. One or two sentences with the main number from the measurement, with its
   sample size.
2. The label count: how many prompts were lost to each reason, with an example.
3. The actions in rank order, each linked to its report row.
4. What to recheck with a new run in 2–4 weeks: the same prompts and the same
   collection method, otherwise `cite --baseline` refuses to compare.

Do not promise a place in answers and do not quote other people's statistics:
every number comes from the collected answers. Site edits and emails are drafts
only; the person publishes and sends them.
