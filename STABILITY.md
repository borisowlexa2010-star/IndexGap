# Stability

IndexGap follows [semantic versioning](https://semver.org/): `MAJOR.MINOR.PATCH`.

## What each label promises

**Stable** — every command not listed below. Within 2.x a stable command, its flags,
the keys of its JSON output and its finding codes do not change meaning and do not
disappear. New flags, keys and codes may be added in a minor release.

**Experimental** — may change in a minor release: flags, output and JSON keys can be
renamed or removed. The label is shown in `indexgap --help`, in the command's own
`--help`, in `api.commands()` and in the MCP tool list (`_meta["indexgap/stability"]`).

**Deprecated** — keeps working as before until 3.0. Using it prints one warning per
run to stderr (never stdout, so `--json` output stays parseable) naming what to use
instead. Set `INDEXGAP_NO_DEPRECATION=1` to hide the warnings. Deprecated items are
removed in 3.0.

## Experimental

| Command | |
|---|---|
| `analytics` | analytics setup for visits from AI assistants |
| `domain-check` | a domain's history before you buy it |
| `entity` | the brand's profiles off the site |
| `listings` | directories and platforms for the product |
| `maps` | map listings and their statistics exports |
| `timeline` | publication and edit history next to impressions |

## Deprecated (removed in 3.0)

| Item | Use instead |
|---|---|
| `indexgap notify` | `indexgap indexnow push --source manifest` (same flags, same output) |
| `check --gsc FILE`, `doctor --gsc FILE` | `--indexed google=FILE` |
| `integrations --no-check` | nothing: it has no effect; without `--send` keys are not checked |
| the `product` profile | `saas` (same thresholds plus the page-type check), or `app` for a mobile app's site |
| `engines --map` | `indexgap markets` |
