#!/usr/bin/env bash
# IndexGap listing outreach, 2026-11-30.
# Run on a machine where `gh` is logged in as borisowlexa2010-star:
#   bash listings-2026-11-30.sh nudges      # step 1: three gentle pings
#   bash listings-2026-11-30.sh actions     # optional: sdras/awesome-actions PR (list is dormant since 2024-09)
#   bash listings-2026-11-30.sh <slug>      # one of the extra lists below
# Each step checks first and does nothing if it has already been done.
set -euo pipefail

ME=borisowlexa2010-star
REPO_URL=https://github.com/borisowlexa2010-star/IndexGap
WORK=${WORK:-$HOME/indexgap-outreach}
mkdir -p "$WORK"

NUDGE='Gentle ping: indexgap is at 1.30.0 now (Python 3.9–3.15, zero dependencies, CI on Linux, macOS and Windows). Happy to adjust the entry or the category if it fits better elsewhere. Thanks for maintaining the list!'

nudge() { # owner/repo number
  local repo=$1 n=$2 state since
  state=$(gh api "repos/$repo/pulls/$n" --jq .state)
  if [ "$state" != open ]; then echo "skip $repo#$n: state=$state"; return; fi
  since=$(gh api "repos/$repo/issues/$n/comments?per_page=100" \
    --jq "[.[] | select(.user.login==\"$ME\" and .created_at > \"2026-08-30T23:59:59Z\")] | length")
  if [ "$since" -gt 0 ]; then echo "skip $repo#$n: already commented after 30 Aug"; return; fi
  gh pr comment "$n" --repo "$repo" --body "$NUDGE"
}

# fork + branch + one-line insert after an anchor line + PR
add_entry() { # owner/repo file anchor_line new_line title body commit_msg
  local repo=$1 file=$2 anchor=$3 line=$4 title=$5 body=$6 msg=$7
  local dir="$WORK/${repo//\//__}" branch=add-indexgap
  if gh pr list --repo "$repo" --author "$ME" --state open --json title --jq '.[].title' | grep -qi indexgap; then
    echo "skip $repo: an open indexgap PR from $ME already exists"; return
  fi
  gh repo fork "$repo" --clone=false >/dev/null 2>&1 || true
  sleep 3
  rm -rf "$dir"
  gh repo clone "$ME/${repo#*/}" "$dir" -- --depth 50 -q
  cd "$dir"
  git remote add upstream "https://github.com/$repo.git" 2>/dev/null || true
  local base; base=$(gh api "repos/$repo" --jq .default_branch)
  git fetch -q --depth 50 upstream "$base"
  git checkout -q -B "$branch" "upstream/$base"
  python3 - "$file" "$anchor" "$line" <<'PY'
import sys
path, anchor, new = sys.argv[1:]
lines = open(path, encoding="utf-8").read().split("\n")
hits = [i for i, l in enumerate(lines) if l == anchor]
if len(hits) != 1:
    sys.exit(f"anchor found {len(hits)} times in {path}; not editing")
if any("borisowlexa2010-star/IndexGap" in l for l in lines):
    sys.exit("IndexGap already listed; not editing")
lines.insert(hits[0] + 1, new)
open(path, "w", encoding="utf-8").write("\n".join(lines))
PY
  git diff --stat
  git commit -q -am "$msg"
  git push -q -u origin "$branch"
  gh pr create --repo "$repo" --base "$base" --head "$ME:$branch" --title "$title" --body "$body"
  cd - >/dev/null
}

case "${1:-}" in
nudges)
  nudge best-of-ai/awesome-ai-seo 97
  nudge lukasmasuch/best-of-python 320
  nudge ml-tooling/best-of-web-python 280
  ;;
actions)
  # contributing.md: end of the relevant category, Title Casing, format [List Name](link),
  # one PR per suggestion, commit body must contain a link to the repository.
  add_entry sdras/awesome-actions README.md \
    '- [Run Golint to lint your Golang code](https://github.com/Jerome1337/golint-action)' \
    "- [Check Programmatic-SEO Sites for Invented Numbers, Template Breakage, Near-Duplicates and Broken Hreflang]($REPO_URL)" \
    'Add indexgap' \
    "Adds indexgap to Static Analysis > Linting.

It is a GitHub Action (\`uses: borisowlexa2010-star/IndexGap@v1.30.0\`) that checks a built programmatic-SEO site before publishing: numbers on a page that are not in the source data, template-wide breakage, near-duplicate pages and broken hreflang. Python standard library only, MIT licensed.

Repository: $REPO_URL" \
    "Add indexgap

$REPO_URL"
  ;;
# EXTRA_LISTS_PLACEHOLDER
*)
  sed -n '2,8p' "$0"; exit 1;;
esac
