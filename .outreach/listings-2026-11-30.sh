#!/usr/bin/env bash
# IndexGap listing outreach, 2026-11-30.
# Run on a machine where `gh` is logged in as borisowlexa2010-star:
#   bash listings-2026-11-30.sh nudges      # step 1: three gentle pings
#   bash listings-2026-11-30.sh actions     # optional: sdras/awesome-actions PR (list is dormant since 2024-09)
#   bash listings-2026-11-30.sh serpapi|zensink|teles|i18n|touhid   # one new listing PR
#   bash listings-2026-11-30.sh all         # nudges + the five new listing PRs (not 'actions')
# Each step checks first and skips anything already done.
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

# fork + branch + insert after anchor line(s) + PR
add_entry() { # owner/repo title body commit_msg  file anchor new_line  [file anchor new_line ...]
  local repo=$1 title=$2 body=$3 msg=$4; shift 4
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
  python3 - "$@" <<'PY'
import sys
args = sys.argv[1:]
for k in range(0, len(args), 3):
    path, anchor, new = args[k:k + 3]
    lines = open(path, encoding="utf-8").read().split("\n")
    hits = [i for i, l in enumerate(lines) if l == anchor]
    if len(hits) != 1:
        sys.exit(f"anchor found {len(hits)} times in {path}; not editing")
    if any("borisowlexa2010-star/IndexGap" in l for l in lines):
        sys.exit(f"IndexGap already listed in {path}; not editing")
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
  add_entry sdras/awesome-actions 'Add indexgap' \
    "Adds indexgap to Static Analysis > Linting.

It is a GitHub Action (\`uses: borisowlexa2010-star/IndexGap@v1.30.0\`) that checks a built programmatic-SEO site before publishing: numbers on a page that are not in the source data, template-wide breakage, near-duplicate pages and broken hreflang. Python standard library only, MIT licensed.

Repository: $REPO_URL" \
    "Add indexgap

$REPO_URL" \
    README.md \
    '- [Run Golint to lint your Golang code](https://github.com/Jerome1337/golint-action)' \
    "- [Check Programmatic-SEO Sites for Invented Numbers, Template Breakage, Near-Duplicates and Broken Hreflang]($REPO_URL)"
  ;;
serpapi)
  # README "Contributing": edit README.md only, add at the bottom of the relevant category.
  add_entry serpapi/awesome-seo-tools 'Add indexgap' \
    "Adds indexgap to Technical SEO.

indexgap is an open-source (MIT) CLI that checks a built programmatic-SEO site before publishing: numbers on a page that are not in the source data, template-wide breakage, near-duplicate pages and broken hreflang. Python standard library only; also ships a GitHub Action and a pre-commit hook.

Disclosure: I am the author." \
    'Add indexgap' \
    README.md \
    '- [squirrelscan](https://squirrelscan.com/) - Website QA tool for developers and coding agents. Crawls your site and runs 260+ rules across SEO, performance, security, accessibility, and agent experience, then hands your coding agent the exact fixes. Runs from the CLI, inside coding agents, in the cloud, or over MCP. Local audits are free.' \
    $'\n- [indexgap](https://github.com/borisowlexa2010-star/IndexGap) - Quality control for programmatic-SEO sites: invented numbers, template-wide breakage, near-duplicates and broken hreflang, checked before publishing.'
  ;;
zensink)
  # CONTRIBUTING.md: add to README.md AND README.zh.md, disclose self-promotion, do not add the Active badge.
  add_entry ZensInk/awesome-open-source-seo 'Add indexgap' \
    "Adds indexgap to Crawlers & Site Audit > CI & Performance Budgets, in both README.md and README.zh.md. No Active badge, as CONTRIBUTING.md asks.

- License: MIT
- Runs locally, Python standard library only, no API keys
- Gates a build before publishing: invented numbers, template-wide breakage, near-duplicates, broken hreflang
- GitHub Action and pre-commit hook included

Self-promotion disclosure: I am the author of indexgap." \
    'Add indexgap' \
    README.md \
    '- [lighthouse-ci](https://github.com/GoogleChrome/lighthouse-ci) ![CLI][CLI Icon] ![Active][Active Icon] — Runs Lighthouse on every commit and asserts budgets in CI. (7.1k★, Apache-2.0)' \
    '- [indexgap](https://github.com/borisowlexa2010-star/IndexGap) ![CLI][CLI Icon] — Quality control for programmatic-SEO sites: invented numbers, template-wide breakage, near-duplicates and broken hreflang, checked before publishing. Zero dependencies; ships a GitHub Action and a pre-commit hook. (3★, MIT)' \
    README.zh.md \
    '- [lighthouse-ci](https://github.com/GoogleChrome/lighthouse-ci) ![CLI][CLI Icon] ![Active][Active Icon] — 每次提交跑 Lighthouse 并在 CI 里断言预算。(7.1k★, Apache-2.0)' \
    '- [indexgap](https://github.com/borisowlexa2010-star/IndexGap) ![CLI][CLI Icon] — 程序化 SEO 站点发布前的质量检查：编造的数字、全站模板故障、近重复页面和失效的 hreflang。零依赖，附带 GitHub Action 和 pre-commit hook。(3★, MIT)'
  ;;
teles)
  # No written rules. Section is alphabetical (case-insensitive), entries end with a legend marker; 🔓 = open source.
  add_entry teles/awesome-seo 'Add indexgap' \
    "Adds indexgap to Analysis and Site Auditing, in alphabetical order.

Open-source (MIT), free CLI that checks a built programmatic-SEO site before publishing: invented numbers, template-wide breakage, near-duplicate pages and broken hreflang.

Disclosure: I am the author." \
    'Add indexgap' \
    README.md \
    '- [IMVASA SEO Audit](https://seoaudit.imvasa.dev/free-seo-audit) - Free 210-check SEO audit covering technical, on-page, Core Web Vitals and AI readiness. 🆓' \
    '- [indexgap](https://github.com/borisowlexa2010-star/IndexGap) - Open-source CLI checking programmatic-SEO builds for invented numbers, template breakage, near-duplicates and broken hreflang. 🔓'
  ;;
i18n)
  # README "How to contribute": free tools only, under 120 chars, no trailing period, lowercase, focus on what is unique.
  add_entry jpomykala/awesome-i18n 'Add indexgap' \
    "Adds indexgap to Utilities. It is a free, MIT-licensed Python CLI; the part relevant here is that it audits hreflang clusters in built HTML (missing return links, wrong language codes) before publishing.

Disclosure: I am the author." \
    'Add indexgap' \
    README.md \
    '- (Go) [go-propisyu](https://github.com/rekurt/go-propisyu) - russian number-to-words and currency formatting with grammatical declension' \
    '- (Python) [indexgap](https://github.com/borisowlexa2010-star/IndexGap) - checks hreflang clusters in built html before publishing'
  ;;
touhid)
  # README: add under the appropriate section with a short description and link.
  add_entry touhidshaikh/awesome-seo-tools-techniques 'Add indexgap' \
    "Adds indexgap to Technical SEO.

Open-source (MIT) CLI that checks a built programmatic-SEO site before publishing: invented numbers, template-wide breakage, near-duplicate pages and broken hreflang.

Disclosure: I am the author." \
    'Add indexgap' \
    README.md \
    "- [Siteliner](https://www.siteliner.com/) -  Siteliner is a free tool that helps identify duplicate content, broken links, and other issues that affect your site's quality and search engine rankings." \
    '- [indexgap](https://github.com/borisowlexa2010-star/IndexGap) - Quality control for programmatic-SEO sites: invented numbers, template-wide breakage, near-duplicates and broken hreflang, checked before publishing.'
  ;;
all)
  "$0" nudges; for s in serpapi zensink teles i18n touhid; do "$0" "$s"; done
  ;;
*)
  sed -n '2,8p' "$0"; exit 1;;
esac
