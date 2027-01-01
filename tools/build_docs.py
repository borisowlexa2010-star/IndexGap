#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Собирает docs/ — сайт документации для GitHub Pages.

Содержание страниц берётся из самого пакета: список проверок, их уровень,
текст находки и текст починки читаются из `indexgap.checks` и `indexgap.repair`
в момент сборки. Значит документация не может разойтись с кодом — а если
проверку переименуют, сборка упадёт на явном месте, а не тихо соврёт.

Руками написано только одно поле — WHY: зачем эту находку вообще чинить.
Его из кода не вывести, и именно оно делает страницу страницей, а не
карточкой в справочнике. Живёт оно в реестре находок пакета
(`indexgap.findings.TABLE`, поле `why`) рядом с весом, описанием и починкой.

Русская версия — docs/ru/: те же страницы проверок и команд с русскими
исходниками сообщений, починок и справки и русским «зачем» из
`indexgap.findings.WHY_RU`. Каждая пара страниц ссылается друг на друга
взаимными hreflang (ru, en, x-default = en), sitemap.xml перечисляет обе.

Запуск:  python3 tools/build_docs.py
"""

from __future__ import annotations

import html
import io
import json
import os
import re
import shutil
import sys
import ast
import contextlib
from pathlib import Path

os.environ.setdefault("INDEXGAP_LANG", "en")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from indexgap import checks, repair, cli, i18n, findings    # noqa: E402
from indexgap import __version__                  # noqa: E402

SITE = "https://borisowlexa2010-star.github.io/IndexGap"
AUTHOR = "Alexey Borisov"
PUBLISHED = "2026-08-29"


def _modified() -> str:
    """Дата выпуска текущей версии — из CHANGELOG.

    Замороженная константа врёт со следующего дня, а дата последнего коммита
    врёт иначе: документация сама входит в коммит, дату которого ей надо знать,
    и всегда отстаёт на один. CI пересобирает после коммита и видит другую
    дату на каждой странице. Запись в CHANGELOG пишется до коммита, не зависит
    от истории git и по смыслу ровно то, что нужно: страницы описывают версию,
    вышедшую в этот день.
    """
    try:
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        found = re.search(r"^## " + re.escape(__version__) + r" — (\d{4}-\d{2}-\d{2})",
                          text, re.M)
        if found:
            return found.group(1)
    except OSError:
        pass
    return PUBLISHED


MODIFIED = _modified()
REPO = "https://github.com/borisowlexa2010-star/IndexGap"
OUT = ROOT / "docs"


# ── что чинить и зачем ───────────────────────────────────────────────────────
# Единственный текст, которого нет в коде проверок. Одно-два предложения на
# находку: не пересказ сообщения, а причина, по которой за неё стоит браться.
# Живёт в реестре находок (`indexgap.findings.TABLE`, поле `why`) рядом с
# весом, описанием и починкой того же кода.

WHY = findings.WHY

# Семейства проверок живут в пакете (`indexgap.findings`): из них же реестр
# находок берёт семейство кода, и пакет с документацией не расходятся.
FAMILIES = findings.FAMILIES

COMMANDS = [
 ("init", "Read the project and record what makes it different",
  "Works out where the pages are, the site URL, the content type and the "
  "dataset, writes indexgap.json, installs the agent skills into .claude/skills/ "
  "and adds the working files to .gitignore. Run once per project."),
 ("status", "Where the project stands and what to run next",
  "What `indexgap` prints with no command. Reads indexgap.json, runs the check "
  "silently for a one-line summary, lists which steps already have data (the "
  "build's sitemap.xml, console exports next to the config, markets, connected "
  "keys) and names the next three commands. Never touches the network and writes "
  "no files, so it is safe to run at any time — the usual first step in a session."),
 ("plan", "Audit the dataset before a single page is generated",
  "Reads the keyword file, finds duplicates and near-synonyms that would become "
  "competing pages, checks that the path pattern resolves for every row, and "
  "writes the work list. The cheapest place to fix a pipeline is before it runs."),
 ("check", "The full audit of generated pages",
  "Every check in this reference, run against the built pages (or Markdown sources) on disk: "
  "invented numbers, indexing, duplicates, hreflang clusters, headings and "
  "structured data. Reports HTML and JSON. It also names the stack the site is "
  "built with (Next.js, Nuxt, Astro, a Vite SPA, Hugo, WordPress, Tilda and "
  "others, from package.json, config files or the generator marks in the HTML) "
  "and how many pages carry their text in the source HTML."),
 ("brief", "Turn findings into work orders",
  "Lays the findings out as markdown files in indexgap-briefs/, mirroring the page tree, "
  "with an imperative fix, the thresholds the result must meet, and the dataset "
  "row as the only permitted source of numbers. Writes no page text, "
  "deliberately."),
 ("sitemap", "Build a sitemap from what actually exists",
  "Generates the sitemap from the pages found, not from the dataset — so a page "
  "that failed to generate does not get announced to search engines as though "
  "it had."),
 ("portfolio", "One table across every project",
  "Runs the audit over several sites at once and reports them side by side, "
  "so that a portfolio of generated sites can be triaged in one pass instead of "
  "one project at a time. Each row carries the pages, critical findings, "
  "warnings and the profile, which makes the comparison meaningful rather than "
  "decorative: the site with three hundred warnings and no critical findings is "
  "in better shape than the one with two criticals, and the table says so at a "
  "glance. Each project names its own profile in projects.json, so a catalogue "
  "and a blog are not forced onto one standard just because they are reported "
  "together; findings that repeat across projects are listed as shared habits."),
 ("profiles", "Show the built-in content profiles",
  "Thresholds differ by content type: a reference page and a landing page are "
  "not thin at the same word count, and an events site has a notion of "
  "staleness that a product catalogue does not. Profiles are the named sets of "
  "thresholds that encode those differences — catalog, events, ugc — "
  "and choosing one changes both the numbers and which checks run at all. "
  "The business profiles — saas, ecommerce, local, media, marketplace, app, devtools, "
  "ymyl — also name the page types such a site is expected to have (pricing, docs, "
  "comparisons, product pages, shipping and returns, about the newsroom…); check --profile "
  "classifies the pages and reports the missing types. "
  "Every value in a profile can be overridden per project in indexgap.json, "
  "which is the intended way to disagree with a threshold: change the number "
  "that is being checked against, rather than padding pages until they clear a "
  "bar you did not choose. The command prints each profile with its actual "
  "values, so the disagreement can be an informed one."),
 ("doctor", "The crawl-to-index funnel",
  "Follows the pages from what was generated, through the sitemap, to what each "
  "search engine has actually indexed — and reports where they were lost, "
  "section by section: the URL section that loses noticeably more than the rest "
  "of the site is highlighted, because the cause there is usually one template, "
  "one set of links or one sitemap. Given "
  "a Bing Webmaster Tools AI Performance export, it adds the step after the "
  "index: which pages Microsoft Copilot actually cites, which of them you have "
  "closed from search, and which you left out of the sitemap. --logs reads the "
  "server's access log and shows which pages AI search bots and assistants "
  "acting on a person's request actually fetched — separately from training "
  "crawlers — and which sections they skip; --verify-bots drops spoofed bots by "
  "their published address ranges; --probe-bots opens the home page as a browser "
  "and as every bot with a documented User-Agent and compares the responses, to catch a "
  "CDN refusing them (bot-blocked-cdn) — a "
  "hint only, since CDNs recognise real bots by IP and the logs stay the evidence; "
  "--probe-robots reads the live robots.txt, says whether the site is behind Cloudflare "
  "(server: cloudflare, cf-ray), shows what differs from the build's robots.txt — the "
  "block Cloudflare's managed robots.txt puts in front of the file, Content-Signal lines — "
  "and checks those signals; when training is opted out behind Cloudflare it warns that "
  "Cloudflare's Training action also applies to mixed-purpose crawlers (search plus "
  "training) and says where to check. "
  "For Cloudflare, --logs reads Logpush JSON lines of the http_requests dataset: export "
  "ClientIP, ClientRequestHost, ClientRequestMethod, ClientRequestURI, "
  "ClientRequestUserAgent, ClientRequestReferer, EdgeResponseStatus and "
  "EdgeStartTimestamp (any timestamp format: unixnano, unix, rfc3339, rfc3339ms, "
  "rfc3339ns). Creating the job needs an API token scoped to the zone with Logs: Write — "
  "a user token (cfut_...) or an account token (cfat_...), not the Global API Key; "
  "Service Keys stopped working on 30 September 2026. IndexGap itself never calls the "
  "Cloudflare API and needs no token: it reads the files the job delivers; "
  "--cite adds a cite measurement; --baseline "
  "says what dropped out and which sections became gaps since the last run; "
  "--history keeps every run and draws the funnel over time. When the detected "
  "stack draws text with JavaScript, it prints which crawlers render JavaScript "
  "and which see only the source HTML. With \"markets\" in indexgap.json (\"RU\", \"KZ\", "
  "...) it adds a non-Google layer: which consoles those markets need and whether the run "
  "has their exports, with market-engine-missing for each missing one. It also lists the "
  "site's page languages and, for each, whether Google's AI Overviews and AI Mode are "
  "confirmed in that language (indexgap/data/google_ai.json, copied from Google's help "
  "pages with a date), with google-ai-language-unconfirmed as info where neither is. Logs recognise "
  "Baiduspider (verified by reverse DNS, *.baidu.com or *.baidu.jp) next to Googlebot, "
  "bingbot and YandexBot. On Vercel, a firewall rule for AI bots belongs in log mode, not "
  "deny: deny also turns away OAI-SearchBot, ChatGPT-User and Claude-SearchBot, which fetch "
  "the pages AI answers cite; and Vercel's bot protection does not work behind Cloudflare, "
  "where Cloudflare's own bot settings decide (it blocks AI bots by default). A bot that "
  "gets 403 in the logs is usually such a rule, not robots.txt. --market CN adds readiness checks for mainland "
  "China and Baidu, and --send with it pushes the Chinese pages to Baidu's link push API."),
 ("crawlers", "Bot visits from Cloudflare, Ahrefs or a log, by index",
  "--import-format cloudflare reads Cloudflare Logpush http_requests (JSON lines; the fields "
  "EdgeStartTimestamp in unixnano, unix or rfc3339, ClientRequestHost, ClientRequestURI or "
  "ClientRequestPath, ClientRequestUserAgent, EdgeResponseStatus, ClientRequestMethod — a field "
  "left out of the Logpush job arrives as null). --import-format ahrefs-bot reads the Ahrefs API v3 "
  "bot-analytics/crawled-pages-by-crawler response, JSON or output=csv, with bot_name, count, "
  "last_event_time and page: each row is a sum of requests over the requested period with the "
  "date of the last one and no status code, and rows Ahrefs marks (spoofed) are dropped; there "
  "is no official sample of the CSV export from the Ahrefs interface, so it is not supported. "
  "--import-format raw reads an access log (combined or JSON lines, as doctor --logs) or the common "
  "CSV this command writes. Everything becomes common rows — date, bot, url, status, plus the "
  "bot's index and the number of visits — which --out writes as CSV. The report counts visits "
  "per index (google, bing, yandex, baidu, naver, seznam, staan, openai, anthropic, "
  "perplexity\u2026, from indexgap/data/bots.json) over the last 30 days of the data "
  "(--days), names the search indexes with no visits, and with --sitemap or a build (--root "
  "with --site) lists the pages no AI-search bot or assistant ever received as "
  "ai-never-crawled. --json writes it all. No network, except a sitemap given as a URL."),
 ("markets", "Which search engines and consoles your markets need",
  "Prints, for the countries given with --market RU,KZ (or \"markets\" in indexgap.json), "
  "the search engines with their shares and the month they are from, the consoles that "
  "are required (an index with 10% of searches or more in at least one market: Yahoo and "
  "DuckDuckGo count toward Bing's index), and which AI surfaces take pages from which index: "
  "Bing for Copilot, Yahoo, DuckDuckGo, Ecosia and partly ChatGPT; Brave for Claude; "
  "Perplexity's own index; Yandex for Alice AI, which cites almost only the top ten; Google "
  "for Gemini, AI Overviews and AI Mode; Baidu for ERNIE. The data is "
  "indexgap/data/markets.json (StatCounter), a reference for where people search, not a "
  "traffic forecast. For Yandex markets it names where search volumes come from now: "
  "Wordstat in Yandex Cloud Search API, about 20 RUB per 1,000 requests, at most 100 an hour "
  "and 1,000 a day; the Wordstat methods of the Direct API answer 509 since 2026-10-18, and "
  "retrying does not help. --json prints the same as data. No network."),
 ("engines", "Which indexes are green, amber or red, and what to do today",
  "Optimises for the index, not the interface. For every index of the project (the global "
  "ones — Google, Bing, Brave, Perplexity, xAI, Apple, Meta — and the regional ones the "
  "markets in indexgap.json or --market give a share: Yandex, Naver, Seznam, Staan, "
  "Baidu) it checks four facts: a console export in the run (--indexed, or the markets block "
  "of a --doctor JSON), the index's main bot allowed by robots.txt, the bot in the logs "
  "(--logs, the ai_crawlers section of --doctor, or --visits: a JSON list of rows {date, bot, "
  "index, url, status}, or an object with them in rows, as indexgap crawlers --import-format writes "
  "it), and measured answers (--cite). Green when every applicable fact is there, red when "
  "none is or the bot is blocked in robots.txt or by the CDN (bot_probe and bot-blocked-cdn "
  "from the doctor JSON), amber in between; each index that is not green gets one action for "
  "today. Findings index-uncovered and no-measure. --portfolio prints the table for every "
  "project of a portfolio JSON, whose projects take the fields markets, indexed, doctor, "
  "cite, visits and logs; indexgap portfolio shows the same as an \"indexes green/total\" "
  "column. The interface → index registry is indexgap/data/engines_map.json. --json prints "
  "data, --strict fails on a red index. No network."),
 ("fetch", "Download a live site for check when there is no build",
  "Reads the sitemap (from --sitemap, robots.txt or /sitemap.xml), obeys "
  "robots.txt, never leaves the host, stops at --limit, and saves each page "
  "where check reads it back under the same URL. Status codes and redirects go "
  "to fetch.json, X-Robots-Tag headers to _headers, and robots.txt and the "
  "sitemap files alongside — then it prints the check command to run next. "
  "--crawl also follows links and names pages missing from the sitemap; "
  "--render saves what an installed Chromium draws, kept to the site's host."),
 ("diff", "What a deploy breaks: two builds compared",
  "Compares the build in production with the new one before it goes live: "
  "pages that disappear without a redirect, pages that close, titles changed "
  "across a whole URL template, text cut in half, and critical findings the "
  "old build did not have. --strict fails the deploy on anything critical; the "
  "GitHub Action runs it with old-root."),
 ("prompts", "Check a prompt set and build a paste pack",
  "lint checks prompts.csv (id, prompt, words, type, persona, country, branded) before any "
  "answer is collected: a discovery prompt that names the brand, a category word in a "
  "buyer-words prompt, too few buyer-words prompts, fewer than twenty discovery prompts, "
  "near-duplicate prompts. pack writes the instructions and prompts for collecting answers "
  "by hand in the apps — a temporary chat, the copy button so links survive, "
  "answers/<engine>/<id>.md, and three samples for the ten prompts closest to buying."),
 ("analytics", "Set up analytics for visits from AI assistants",
  "Prints, without touching the network, what you paste into your analytics: a regular "
  "expression for your own AI channel group in GA4 (valid RE2, dots escaped; put the channel "
  "above Referral, because GA4 assigns a session to the first channel that matches, and the "
  "built-in AI Assistant channel added on 2026-05-13 leaves out Perplexity), a Yandex Metrica "
  "segment condition on the referrer (Metrica has no AI source of its own and Alice sets no "
  "UTM tags; the same expression goes into the API filters parameter), and an optional "
  "\"How did you hear about us?\" form field with ChatGPT, Perplexity, Google AI, Alice, "
  "Claude and other — the only way to count clicks from the ChatGPT app, which arrive with no "
  "referrer and land in Direct or Unassigned. The assistant domains live in "
  "indexgap/data/ai_referrers.json with their date. check --forms finds lead forms without "
  "that field. For Google's own AI answers it prints the filters for googsrc=ai-uk, the "
  "parameter Google adds to organic links from AI Overviews and AI Mode for visitors in the UK "
  "only; elsewhere those clicks look like ordinary search, and google-ai reads the numbers from "
  "Search Console. doctor --logs counts people who came from an assistant, by referrer, "
  "utm_source or googsrc, next to the AI bots — a lower bound, since referrer-less clicks are invisible "
  "there too. --out writes the same text, or JSON for a .json name."),
 ("google-ai", "Which pages Google shows in AI Overviews and AI Mode, and which it does not",
  "Reads the generative AI performance report exported from Search Console (the zip, the xlsx or "
  "Pages.csv, in any console language) or a Search Analytics API response with scope "
  "generativeAi. No token and no network. It lists the pages shown in AI answers with their "
  "impressions, clicks and CTR, and the pages with at least --min-impressions AI impressions and "
  "no clicks. With --search-performance (the ordinary Performance export for the same period) or "
  "--indexed (a list of indexed pages) it also lists the pages that are in search but not in AI "
  "answers, with a breakdown by section. Google gives no queries and no positions in this report, "
  "so ctr-gap cannot use it, and passing the ordinary report by mistake is an error that says so. "
  "The console exports at most 1,000 rows: when the file has exactly that many, a missing page is "
  "reported as not in the export rather than not shown; export by section and pass all the files "
  "at once. Google writes undisclosed values as zeros, so zero clicks can mean no data. Totals "
  "come from the daily table, as in the console's chart. An empty report points to the Search "
  "Console setting that excludes a site from generative AI features. --out writes JSON or CSV."),
 ("listings", "A short checklist of directories worth a listing",
  "Reads brand.json and prints the directories and platforms worth a listing, grouped: SaaS "
  "directories (SaaSHub and PeerPush with dofollow links, AlternativeTo and Product Hunt "
  "nofollow or ugc and valuable as mentions), review sites (G2 and Capterra, link attribute not "
  "checked; G2 is among Perplexity's most cited sources), MCP catalogues (the official MCP "
  "Registry, Glama, MCP Market, and the Claude Connectors Directory, which takes only remote "
  "HTTPS servers with OAuth — local MCPB packages are deprecated) and article platforms "
  "(links inside Dev.to and Substack articles are dofollow; Hashnode, Medium and GitHub are "
  "nofollow). Smithery is not suggested: its proxy closed on 2026-10-31. The list, the "
  "attributes and the date they were checked live in indexgap/data/listings.json. More than "
  "10–20 directories per domain is not needed: Google's spam policies count links from "
  "low-quality directories as link spam. With --fetch the pages you list under \"listings\" "
  "in brand.json (your card, a category page) are downloaded the way cite --targets --fetch "
  "downloads cited pages, and searched for the brand name and domain; a page that could not "
  "be read is reported as unread, never as not listed. --out writes the checklist as CSV. "
  "The same rule applies to the pages in cite --targets targets.csv: paying for a link there — "
  "Respona (about $100–500 a link), Miralinks, GoGetLinks, Sape — is buying links, acceptable "
  "only with rel=\"sponsored\"; the package neither looks for nor recommends such offers. "
  "Whether the facts about the brand (founding year, phone, prices) agree across its "
  "profiles is a separate command: indexgap entity."),
 ("domain-check", "Check a domain's past before you buy it",
  "Reads the domain's homepage history from the Wayback Machine CDX API (output=json, "
  "fl, filter=statuscode:200, collapse=timestamp:6 for one snapshot a month, from/to, "
  "limit): first and last snapshot, snapshots per year and gaps longer than a year. It reads "
  "5-10 snapshots spread over the history in raw (id_) mode for the title, the language and "
  "a text sample, and matches the topic against the project's words from brand.json, "
  "indexgap.json or a build folder (--project): high, medium or low. It looks for doorway "
  "titles, a language change, parking pages, casino, pharma, adult and payday-loan words "
  "outside the project's niche, and PBN traces (a homepage linking to many unrelated sites). "
  "--links reads an export you made: Ahrefs API v3 field names (domain, anchor, first_seen, "
  "url_from, is_spam, links_to_target, refdomains) or a simple domain,anchor,first_seen CSV; "
  "no other format is guessed. The verdict is buy-and-build, redirect-only (a 301 to a "
  "related project) or skip, with reasons and a note on Google's expired domain abuse "
  "policy (developers.google.com/search/docs/essentials/spam-policies#expired-domains). "
  "Without --fetch the network is not touched and the command prints the requests it would "
  "make; --fetch waits two seconds between requests and sends the package's User-Agent; "
  "--save keeps the CDX response and the snapshots for --cdx-file and --snapshots. Public archive data only: "
  "nothing is bought or submitted."),
 ("entity", "Profiles of the brand off the site, checked against brand.json",
  "Prints a dated checklist of the places an AI answer learns who you are from "
  "(indexgap/data/entity.json): company databases (Crunchbase, LinkedIn, Wikidata), reviews "
  "(G2, Capterra, Trustpilot, Clutch), app stores (App Store, Google Play) and maps (Google "
  "Business Profile, Apple Business Connect, Bing Places, Yandex Business and 2GIS, the last "
  "two with the markets they matter in). brand.json gains two optional fields: \"facts\" "
  "(name, founded, address, phone, email, prices) and \"profiles\" (a site id or name mapped "
  "to the address of your profile; for Wikidata the QID). Without --fetch nothing touches the "
  "network. With --fetch only those addresses are downloaded, Wikidata through "
  "Special:EntityData, and every fact the profile shows is compared with brand.json: a "
  "different value is entity-fact-mismatch, a missing one is not. --out writes JSON, "
  "--strict exits 1 on a mismatch. G2 and Capterra are also in indexgap listings, which is "
  "about directories and link attributes; entity is about the facts being the same "
  "everywhere."),
 ("maps", "Which map listings the project's markets need, and the traffic they send",
  "For each market (--market RU,KR or \"markets\" in indexgap.json) prints the key maps "
  "and the other ones worth a listing, with the owner product behind each (Google Business "
  "Profile, Apple Business Connect, Bing Places, Yandex Business, 2GIS, Naver Smart Place, "
  "Kakao, Baidu Maps, Amap, Huawei Business Connect for Petal Maps, Firmy.cz for Mapy.cz, "
  "Waze, OpenStreetMap; TomTom and HERE through listing-management services). The reference "
  "is indexgap/data/maps.json: every fact names its page and says whether it was read on the "
  "vendor's site or seen only in a search snippet. --brand brand.json checks which listings "
  "are given under \"profiles\" (the same field and ids as indexgap entity) and whether the "
  "website links under \"website_links\" carry UTM parameters. --fetch downloads only those "
  "listing pages and compares the name, the postal code and the phone with brand.json facts. "
  "--gbp-performance reads the JSON response of the Business Profile Performance API "
  "(fetchMultiDailyMetricsTimeSeries; the value of a day is an int64 string, omitted when "
  "zero) and prints views on Maps and Search, calls, direction requests and website clicks. "
  "Exports of Yandex Business, Apple Business Connect and 2GIS are not read yet: their "
  "columns are not documented. indexgap analytics prints a Maps channel for GA4 and a "
  "Metrica segment; doctor --logs counts visitors referred by a web map, a lower bound. "
  "No network without --fetch."),
 ("cite", "Measure whether AI search cites and recommends you",
  "Asks Perplexity, the OpenAI Responses API, Gemini, Grok, Claude (Messages API web search), "
  "DeepSeek, Qwen, GLM, Doubao, Mistral, Alice AI (Yandex AI Studio) and Brave Answers "
  "(cited answers from the Brave Search index, BRAVE_ANSWERS_API_KEY) a set of real user "
  "questions and counts how often your domain comes back among the sources. The only command "
  "that needs API keys, and it sends nothing without an explicit flag. --provider brave records "
  "positions in the Brave Search top 20 (yours, the competitors' from brand.json, third-party "
  "pages, which --targets writes with source=brave); it is a search results page, not an AI "
  "answer, and is reported apart from citations. --brave-site shows how many pages Brave returns "
  "for site:. --import-answers reads answers collected elsewhere — a folder of pasted app answers "
  "(engine folders include gigachat, quark, reddit and the AI browser assistants comet, neon, "
  "dia, leo, genspark, fellou, aria, duckai and kagi), an open-geo run artifact or a canonry "
  "results export — and scores them against "
  "prompts.csv and brand.json: brands named, own citations, and the recommended and loss "
  "lists an agent fills in, kept on re-runs. API, app and browser answers are never merged. "
  "--facts checks prices and percentages in the answers against the site, --targets writes "
  "the third-party pages the answers cite. The report shows where AI takes its sources in your "
  "niche — video, forums, social, review sites, media, reference, government, competitors, your "
  "own site — counted only from the collected answers. --baseline compares with a previous measurement "
  "of the same prompt set and calls a change notable only when an exact Fisher test "
  "separates it from noise. --provider all asks every provider that has a key and names the "
  "skipped ones in one line; the result is one table across providers. Every answer and row "
  "in the cite JSON carries collected_via (api, app_paste or browser): pasted answers are "
  "app_paste unless the folder is named with browser (answers-browser/) or has a meta.json "
  "with collected_via; older JSON without the field is read as api for a measurement and "
  "app_paste for an import. --common-crawl checks the domain in the latest Common Crawl "
  "index (not-in-common-crawl)."),
 ("ctr-gap", "Snippets that get fewer clicks than the site's own curve",
  "Reads a performance export and builds the site's own CTR curve: the median CTR per position "
  "bucket 1, 2, 3, 4–5 and 6–10, with a note on every bucket that has too few rows. Accepted "
  "inputs: the Search Console export (the zip, the xlsx, or Queries.csv and Pages.csv, with "
  "headers in the console's language, Russian included), a CSV in the API's shape "
  "date,page,query,clicks,impressions,ctr,position, and the Ahrefs API reports gsc-pages, "
  "gsc-keywords and gsc-ctr-by-position as JSON or CSV with the field names from the API "
  "documentation (the last one is printed next to the curve as a mean and never used for "
  "findings). Rows at or above --min-impressions whose CTR is below their bucket's median "
  "become ctr-below-curve, with missed clicks labelled as a model; rows whose results page has "
  "an AI Overview (--serp, or a serp_features column) become aio-present instead. --serp also "
  "reads a DataForSEO SERP API response for Google Organic (live/advanced or task_get/advanced: "
  "tasks[].result[] with keyword and items[].type organic and ai_overview, as documented by "
  "DataForSEO); a DataForSEO file whose results it cannot find is an error that names the "
  "fields it saw. "
  "ctr_targets.csv lists URL, query, the current title and description read from the build "
  "(--dir and --site, or indexgap.json), position, bucket, gap and the modelled loss. "
  "--compare DATE prints two equal windows, --window days before the date and the same number "
  "from it (14 and 14 by default), with both date ranges; if the export does not cover both "
  "windows completely the command refuses instead of comparing unequal periods. Nothing "
  "touches the network, and the package never suggests click inflation or CTR-manipulation "
  "services. Rows are parsed by indexgap/gsc.py, which other commands can share. With the "
  "build, it also prints demand without a page: the queries sorted into intent classes "
  "(pricing, X vs Y, alternatives, best-of, integrations, how-to…) and the classes with "
  "impressions and no page type that serves them (see the traffic guide)."),
 ("integrations", "Which external services are connected, and do the keys work",
  "Lists every outside service the package can use — each cite provider (taken from the "
  "code, so a new provider shows up by itself), Brave Search, Claude, Baidu link push, the "
  "Yandex Webmaster API, the Bing Webmaster API, Cloudflare and IndexNow — with what it is for, the environment "
  "variable it reads, whether that variable is set, where to get a key and what stops working "
  "without it, then how many of them are connected. Key values are never printed, not even in "
  "part, and without a flag nothing touches the network. --send makes one free request per "
  "configured service, such as listing models or verifying a token, and reports OK, key "
  "rejected (401/403), no network or an unexpected answer with advice; where no free request "
  "exists it spends nothing and prints the one-question cite command that would check it. "
  "--json prints the same for scripts and scheduled runs, with where each key comes from "
  "(environment, project file or key store) and never its value. integrations setup asks for "
  "the keys step by step, grouped by goal (measure AI answers, index faster, logs and CDN, "
  "markets), with what each unlocks, free or paid, and where to get it; input is hidden, "
  "Enter skips, and with --send each entered key gets the same free check (without it "
  "nothing touches the network). "
  "integrations set NAME reads a key from stdin for scripts (--send checks it), unset NAME "
  "removes it, where lists the source of every key. A cite provider whose URL is changed "
  "in indexgap.json (another region or a workspace, such as Qwen on dashscope.aliyuncs.com) "
  "is checked on that host. The services, groups, prices, key pages "
  "and free endpoints live in indexgap/data/integrations.json. The list ends with a "
  "Connectors (MCP) block — which connector supplies data for which IndexGap step — and "
  "--connectors prints only the connector table (with --json, only its JSON): see below."),
 ("timeline", "Which content worked, against when it was published and edited",
  "Links each page's publish and edit history with its search results, for sites with "
  "thousands of pages and years of history. The publication date is the file's first git "
  "commit and the edits are the later ones, with lines added and removed (one git log -M "
  "--numstat over the folder, renames followed); without git the dates come from front "
  "matter, JSON-LD and sitemap lastmod. Results come from Performance → Pages exports of "
  "Search Console, Bing or Yandex Webmaster passed with --search-performance: either with a date column "
  "(the API-style export) or one file per period, with the period in the file name or in "
  "a label. For each page it prints the publication date, the number of edits, the last "
  "substantive edit (--min-lines), the clicks and impressions trend, and for each "
  "substantive edit a comparison of equal windows before and after it (--window, 28 days), "
  "labelled rose, fell, no clear change or too little data. The site summary has cohorts "
  "by publication month, pages without a single impression, decaying pages, edits followed "
  "by a drop and a breakdown by section. --cite and --history add AI citations and indexing "
  "state. When a confirmed Google core, spam or Discover update was rolling out inside the "
  "compared windows, the drop is printed with the update's name and dates "
  "(indexgap/data/google_updates.json, from the Google Search Status Dashboard); the verdict "
  "itself does not change. It is correlation, not cause: every comparison is set against the whole site over "
  "the same days. No network; --out writes JSON or CSV."),
 ("indexnow", "IndexNow for one project or the whole portfolio",
  "setup makes a key for each project, writes the key file (<key>.txt, containing the key) "
  "into the publish root — --key-dir, or public/ or static/ next to indexgap.json — and records "
  "key, key_dir and, with --sitemap, the sitemap under \"indexnow\" in indexgap.json. A project "
  "that is already set up is left alone; --rotate issues a new key; a missing key file is "
  "written again. With --portfolio portfolio.json it does the same for every project, each "
  "with its own key, since a key belongs to one domain. No network. push --changed sends what "
  "changed: by default the sitemap URLs whose lastmod is on or after the last accepted "
  "submission (or --since YYYY-MM-DD), or with --source git the pages whose files changed in "
  "git since --since <revision>; --urls takes a ready list. URLs without lastmod and URLs of "
  "another host are skipped and counted. The URLs go to api.indexnow.org (batches of up "
  "to 10,000, no redirects followed, accepted batches kept on a later failure). Without --send "
  "nothing leaves the machine; with --send every answer is appended "
  "to .indexgap-indexnow.jsonl next to indexgap.json, and the next run starts from it. The first "
  "--send without a log and without --since needs --first, so a missing log never resubmits a "
  "whole site by accident. A sitemap given as a URL is downloaded only with --fetch. "
  "push --source manifest (the old notify command is its alias; the pages directory goes right "
  "after push) submits only what changed since the last run, using the content manifest, "
  "so a thousand-page site does not resubmit itself daily. One request goes to the global "
  "endpoint api.indexnow.org, which shares it with every participant, in batches of up to "
  "10,000 URLs (the protocol's limit). The participants (Bing, Yandex, Naver, Seznam, Yep, "
  "Amazon and the Internet Archive) are read from the indexnow.org registry, with the list in "
  "indexgap/data/indexnow.json as the fallback when the registry cannot be reached. "
  "Google does not take part in IndexNow: for Google there is the sitemap and Search Console. "
  "Google's Indexing API is allowed only for pages with JobPosting or BroadcastEvent (in a "
  "VideoObject) markup, and spreading submissions over several accounts to get around its "
  "quota is against its terms, so indexgap does not send ordinary pages there. Baidu is not "
  "an IndexNow participant either. Paid \u201cindexers\u201d are not supported and not "
  "recommended. --yandex-recrawl, with --send, also puts the changed URLs into the Yandex "
  "Webmaster recrawl queue (OAuth token in YANDEX_WEBMASTER_TOKEN); the daily quota is read "
  "from the API each time, URLs over the quota are left to IndexNow, and the call is free. "
  "On Vercel, send the queue once the deploy is live, not during the build: run indexgap "
  "indexnow push --source manifest --send from a job that a successful deployment triggers (GitHub Actions on "
  "deployment_status, or a Vercel webhook for deployment.succeeded). A Deploy Hook only "
  "starts a build, so a site rebuilt by a Deploy Hook sends from that follow-up job too. A "
  "postbuild script should only write the key file (--write-key --key-dir public) and print "
  "the dry run: the new pages are not online yet at that point. Keep "
  ".indexgap-manifest.json committed so a clean build does not see every page as new."),
 ("bing", "Bing Webmaster API: export queries, pages and crawl errors; submit URLs",
  "pull downloads, for the site in --site or indexgap.json, the query statistics "
  "(GetQueryStats), the page statistics (GetPageStats) and the crawl issues (GetCrawlIssues) "
  "into bing-queries.csv, bing-pages.csv and bing-crawl-issues.csv in --out-dir. The site is "
  "first matched against the account's sites (GetUserSites), so an unverified or missing site "
  "is named instead of failing later. Dates in the WCF form /Date(ms)/ become YYYY-MM-DD; the "
  "numbers are written as the API returns them. Crawl issues are written with whatever columns "
  "the API sends, because their field names could not be confirmed in Microsoft's "
  "documentation. submit is the fallback to IndexNow: the URL Submission API (SubmitUrlBatch, "
  "batches of 500) within the daily quota read from GetUrlSubmissionQuota on every --send; "
  "URLs over the quota are reported and left to IndexNow. Without --send it only prints what "
  "would go. The key is BING_WEBMASTER_API_KEY, from the environment only, sent as the apikey "
  "parameter the API requires and masked in every message; indexgap integrations --send checks "
  "it for free with GetUserSites. Endpoints, fields and sources are in "
  "indexgap/data/bing.json. The Copilot / AI Performance report has no API method and no "
  "export sample yet, so it is not supported."),
 ("yandex", "Yandex Webmaster API: pages in search, exclusion reasons, queries, site problems",
  "pull reads, for the site in --site or indexgap.json, four sections of the Yandex Webmaster "
  "API v4 and writes three files into --out-dir. yandex-pages.csv holds the pages in search "
  "and the excluded ones, each with a status column that doctor reads as the engine's own "
  "verdict (Indexed, or Excluded with the reason code), the HTTP code and the target URL of a "
  "redirect or canonical. The list of pages in search wins over the event log, so a page "
  "removed and later restored counts as indexed. yandex-queries.csv holds up to 3,000 queries "
  "of the last week with clicks, impressions and average position. yandex-problems.csv holds "
  "the site diagnostics that are present now, the most severe first. For every exclusion "
  "reason the command prints how many pages it took and what to do. If the page list cannot be "
  "read to the end its file is not written: a partial list would make doctor report indexed "
  "pages as missing. The API returns at most 50,000 pages in search and the command says when "
  "the list is cut. The token is YANDEX_WEBMASTER_TOKEN; the calls are free and nothing is "
  "sent. Recrawl requests stay in indexnow push --yandex-recrawl."),
 ("skills", "Install the agent skills anywhere, without cloning the repository",
  "list prints every skill bundled with the package, its languages and its purpose. install "
  "copies them from the installed package itself, so uvx indexgap skills install --global "
  "works with nothing but uv: Claude Code reads ~/.claude/skills/ (or .claude/skills/ in a "
  "project); Codex and the generic target use the Agent Skills folders ~/.agents/skills/ and "
  ".agents/skills/ plus a block in AGENTS.md; Cursor gets .cursor/skills/ and a "
  ".cursor/rules/indexgap.mdc rule; Gemini CLI gets ~/.gemini/skills/ or .gemini/skills/ "
  "and a section in GEMINI.md. Only the part between the BEGIN/END indexgap markers is ever "
  "written into those files, a second run replaces it instead of adding a copy, and "
  "--dry-run prints what would be written. --only installs some skills, --lang picks "
  "Russian or English. pack --out DIR writes one ZIP per skill with the skill folder at the "
  "top, the layout claude.ai and Claude Desktop take under Customize, Skills; each release "
  "on GitHub carries the same ZIPs. No network."),
 ("mcp", "Serve the package as MCP tools over stdio",
  "A Model Context Protocol server in the standard library: JSON-RPC 2.0 over stdin and "
  "stdout, the initialize handshake (protocol revisions 2024-11-05 to 2025-11-25) and the "
  "stateless 2026-07-28 revision with server/discover. Tools wrap check, doctor, diff, cite "
  "--import-answers, markets, integrations, analytics, listings, sitemap, prompts lint, profiles and "
  "the skill list, run the command in-process and return its JSON report. Reports go to "
  "out_dir, or to a fresh temporary directory; nothing else is written. Paths in "
  "arguments and out_dir must lie inside the folder the server starts in or a folder "
  "listed in INDEXGAP_MCP_ROOTS; the key store and .env files are never read. Anything that "
  "touches the network (doctor --live and the probes, a sitemap URL, listings and cite "
  "fetch, integrations checks, the Baidu push) is refused unless the call passes send: true. "
  "stdout carries only the protocol: everything the commands print goes to the log in the "
  "result or to stderr."),
]


# Разделы страницы команды сверх описания: то, что не уложить в абзац.
COMMAND_NOTES = {
 "integrations": """
<h2>Where keys come from</h2>
<p>Every command that needs a key asks one resolver, in this order:</p>
<ol>
<li>the real environment (<code>export OPENAI_API_KEY=…</code>, CI secrets); an empty
variable counts as unset;</li>
<li>a project key file, only when you opt in: <code>"env_file": ".env"</code> in
indexgap.json or <code>--env-file .env</code> (before any command, or after cite, indexnow, doctor and integrations). A <code>.env</code> in the
directory is never read on its own. Add it to <code>.gitignore</code> before you use it;</li>
<li>the key store <code>~/.config/indexgap/keys.env</code>
(<code>$XDG_CONFIG_HOME/indexgap/keys.env</code>; <code>%APPDATA%\\indexgap\\keys.env</code>
on Windows).</li>
</ol>
<p>The store is written only by <code>integrations setup</code> and
<code>integrations set</code>, with mode 0600 in a 0700 directory. A store readable by the
group or by everyone gets a warning with the <code>chmod 600</code> to run. A store path inside
a git working tree (a dotfiles repository, say) is refused without <code>--force</code>.
Values are never printed: the list, <code>where</code>, the JSON and error messages show the
variable name and its source only, and known values are masked in any error text.</p>
<pre><code>indexgap integrations setup                 # step by step, hidden input
indexgap integrations setup --group index   # only the indexing keys
printf %s "$KEY" | indexgap integrations set OPENAI_API_KEY --send
indexgap integrations unset OPENAI_API_KEY
indexgap integrations where                 # env / project file / key store per key
</code></pre>
<p><code>indexnow push</code> takes the IndexNow key from <code>INDEXNOW_KEY</code> when
<code>--key</code> is not given.</p>
<h2>CI: secrets to the environment</h2>
<p>In CI nothing needs to be on disk. Put the keys in the repository's secrets and map them
to the step's environment:</p>
<pre><code>- name: Notify
  env:
    INDEXNOW_KEY: ${{ secrets.INDEXNOW_KEY }}
    YANDEX_WEBMASTER_TOKEN: ${{ secrets.YANDEX_WEBMASTER_TOKEN }}
  run: indexgap indexnow push --source manifest --send --yandex-recrawl
</code></pre>
<h2>For new integrations</h2>
<p>A new service registers its variable in <code>indexgap/data/integrations.json</code>
(<code>env</code>, <code>group</code>, <code>cost</code>, <code>docs_url</code>) and reads it
with <code>keys.get(NAME)</code>, or <code>keys.environ()</code> where code takes an
<code>env</code> mapping. setup, set, where and the list pick it up with no other change.</p>
<h2>Connectors (MCP)</h2>
<p>IndexGap never installs, starts or calls an MCP server. The agent pulls data through
the connector, saves it as a file, and an IndexGap command reads the file offline.
<code>indexgap integrations --connectors</code> prints, for each service, its MCP status
(official remote, official local, unofficial only, none needed, not confirmed), the address
or package, how to connect it, which command reads its output and in which format, what is
not supported yet and what was verified and how. The registry, with its source and date, is
<code>indexgap/data/connectors.json</code>.</p>
<ul>
<li>Ahrefs: <code>gsc-pages</code>/<code>gsc-keywords</code> → <code>ctr-gap</code>;
<code>site-explorer-organic-keywords</code> (<code>serp_features</code>) → <code>ctr-gap --serp</code>;
<code>site-explorer-top-pages</code> → <code>doctor --indexed ahrefs=…</code>;
<code>site-explorer-referring-domains</code>, <code>site-explorer-anchors</code> →
<code>domain-check --links</code>; <code>bot-analytics-crawled-pages-by-crawler</code> →
<code>crawlers --import-format ahrefs-bot</code>.</li>
<li>DataForSEO (<code>https://mcp.dataforseo.com/mcp</code>, custom connector with OAuth):
the Google Organic SERP API response → <code>ctr-gap --serp</code>.</li>
<li>Cloudflare (<code>https://mcp.cloudflare.com/mcp</code>): bot settings and AI Crawl
Control stay in Cloudflare; Logpush <code>http_requests</code> files →
<code>crawlers --import-format cloudflare</code>.</li>
<li>Crunchbase: profile facts next to <code>facts</code> in brand.json → <code>entity</code>.</li>
<li>Bing Webmaster: only unofficial MCP servers exist; use <code>indexgap bing pull</code>.</li>
<li>Topvisor: only an unofficial MCP; no positions import yet (the format was not checked
against the documentation).</li>
<li>Keyword and rank tools (Semrush, Serpstat, SE Ranking, SISTRIX, SpyFu, Keys.so,
Similarweb): keyword exports as a CSV with a <code>keyword</code> column → <code>plan</code>;
positions without impressions are not imported.</li>
<li>OpenAI, Gemini, xAI, Perplexity, Brave: keys for <code>cite</code>, no MCP needed.</li>
</ul>
<p>An unofficial server receives the user's API key: read its code before running it.</p>
""",
 "doctor": """
<h2>Mainland China and Baidu: --market CN</h2>
<p><code>indexgap doctor ./public --site https://example.com --market CN</code> runs
readiness checks for a Chinese version of the site. They tell you what keeps Baidu and a
reader in mainland China from reaching a page; they do not promise a position in Baidu, and
nothing in them predicts traffic.</p>
<ul>
<li><a href="../checks/cn-blocked-asset.html">cn-blocked-asset</a> — a zh-* page loads Google
Fonts, Tag Manager, Analytics, reCAPTCHA, a YouTube embed or another host from
<code>indexgap/data/cn_blocked_hosts.json</code> (with its source and date).</li>
<li><a href="../checks/cn-host-risk.html">cn-host-risk</a> — the response headers say Vercel.
Read only from the request <code>--probe-bots</code> makes; without that flag nothing goes
over the network.</li>
<li><a href="../checks/baidu-not-verified.html">baidu-not-verified</a>,
<a href="../checks/zh-hreflang-missing.html">zh-hreflang-missing</a>,
<a href="../checks/baiduspider-blocked.html">baiduspider-blocked</a> — verification in Baidu
Search Resource Platform, hreflang on Chinese pages, Baiduspider in robots.txt.</li>
<li><a href="../checks/js-shell.html">js-shell</a> on zh-CN pages is already critical; with
--market CN its message adds that Baiduspider renders JavaScript worse than Googlebot.</li>
</ul>
<p>The market can also come from indexgap.json: <code>"markets": ["CN"]</code>. A site with
no zh-* pages gets the site-level checks and a plain note that there are no Chinese pages to
check.</p>
<h2>Sending pages to Baidu</h2>
<p>Baidu does not take part in IndexNow, so <code>indexgap indexnow push</code> never reaches it.
<code>doctor --market CN</code> prints how many Chinese pages would go to Baidu's link push
API; <code>--send</code> sends them (plain text, one URL per line, up to 2,000 per request)
with the key from <code>BAIDU_PUSH_TOKEN</code>. The push is free; Baidu returns the site's
remaining daily quota, and the run stops when it reaches zero. Pages closed to Baiduspider in
robots.txt are not sent.</p>
<h2>Check the demand first</h2>
<p>--market CN starts with a question the package cannot answer for you: do people in China
actually look for what the site offers, in Chinese? A topic that is big in English can
have little Chinese demand, or demand that a local service already meets. Look at Baidu
Index, Baidu's own suggestions and your own query data before translating anything.</p>
""",
 "timeline": """
<h2>Inputs</h2>
<pre>indexgap timeline ./content --site https://lumenly.example \\
  --search-performance google=gsc-pages-daily.csv \\
  --search-performance bing@2026-01-01..2026-03-31=bing-pages.csv \\
  --cite cite-2026-05.json --history .indexgap-history \\
  --out timeline.json --out timeline.csv</pre>
<ul>
<li><strong>Content folder.</strong> Pages are mapped to URLs exactly as <code>check</code>
does. When the folder is in git, the publication date is the first commit of the file
(commit date, renames followed) and every later commit is an edit. Commits closer than seven
days merge into one edit; an edit smaller than <code>--min-lines</code> (10 lines added +
removed) is not substantive. A shallow clone is reported: its first commit is not the
publication. Without git, <code>date</code>/<code>published</code> and
<code>lastmod</code>/<code>updated</code> in front matter, <code>datePublished</code> and
<code>dateModified</code> in JSON-LD and <code>&lt;lastmod&gt;</code> from a local
<code>--sitemap</code> are used; a lastmod shared by most pages is a build date and is
ignored.</li>
<li><strong>--search-performance.</strong> A Performance → Pages export with clicks and impressions per
page. With a date column every row is one day; without one, the period comes from the file
name (<code>pages-2026-01-01_2026-01-28.csv</code>) or a label
(<code>google@2026-01-01..2026-01-28=pages.csv</code>) and its numbers are spread evenly over
its days. Two files of the same engine with overlapping periods are not added up. Several
engines are compared separately; the summary uses the one with the most impressions.</li>
<li><strong>--cite</strong> takes <code>indexgap cite</code> runs (AI citations per page and
date), <strong>--history</strong> a <code>doctor --history</code> folder (whether the page was
indexed in each run).</li>
</ul>
<h2>How an edit is judged</h2>
<p>The before window is the <code>--window</code> days before the edit, the after window the
same number of days after it; the edit day is in neither. Clicks are compared when both
windows together have at least 20, otherwise impressions when they have at least 100,
otherwise the label is <em>too little data</em> — as it is when the export does not cover
the windows or the before window reaches back past publication. The expected after value is
the before value times the change of the whole site over the same windows. The edit is
labelled <em>rose</em> or <em>fell</em> only when the page differs from that expectation by
more than 20% and by more than twice the counting noise; otherwise <em>no clear change</em>.
If another edit falls inside the after window, it is named.</p>
<p>This is correlation in time, not cause. Seasonality, search updates and site-wide shifts
move every page; the site-wide comparison makes them visible, it does not remove them.</p>
<h2>Site summary</h2>
<ul>
<li><strong>Cohorts</strong> by publication month: the share of pages with any clicks
(impressions when the export has no clicks) in their first 30, 90, 180 and 365 days, counted
only over pages whose first days the export covers.</li>
<li><strong>Never shown</strong>: no impression in <code>--never-days</code> (90) or more days
of data after publication.</li>
<li><strong>Decaying</strong>: a peak window of impressions, then the last two windows below
half and 70% of it, after adjusting for the whole site.</li>
<li><strong>Edits followed by a drop</strong>, worst first, and a <strong>section</strong>
table by the first path segment.</li>
</ul>
""",
 "indexnow": """
<h2>Send after the deploy: Vercel and CI</h2>
<p>Submit once the new pages are online, never during the build: participants fetch the URL
and the key file right away. A build step (or <code>postbuild</code>) may only run
<code>indexgap indexnow setup</code>, which writes the key file into <code>public/</code>, and
a dry run. On Vercel, send from a GitHub Actions job that a successful deployment triggers
(Vercel reports deployments to GitHub, so <code>deployment_status</code> fires for each one).
The checkout in CI is fresh, so there is no log from the previous run: give the window
explicitly, by git revision or by date.</p>
<pre><code>name: IndexNow
on: deployment_status
jobs:
  push:
    if: github.event.deployment_status.state == 'success' &amp;&amp; github.event.deployment.environment == 'Production'
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 2
      - run: pipx install indexgap
      # pages kept as files in the repository (Markdown, HTML):
      - run: indexgap indexnow push --changed --source git --since HEAD~1 --send
      # or from the live sitemap's lastmod:
      # - run: indexgap indexnow push --changed --sitemap https://example.com/sitemap.xml --fetch --since "$(date -u -d yesterday +%F)" --send</code></pre>
<p>For a portfolio, run the same job in each repository, or one scheduled job with
<code>indexgap indexnow push --changed --portfolio portfolio.json --since … --send</code>.
The key is not a secret (its file is public), so it lives in indexgap.json, not in CI
secrets.</p>
""",
 "skills": """
<h2>Examples</h2>
<pre><code>uvx indexgap skills list
uvx indexgap skills install --global                      # Claude Code, every project
uvx indexgap skills install --project . --agent codex,cursor --lang en
uvx indexgap skills install --global --agent gemini --dry-run
uvx indexgap skills pack --out skill-zips                 # ZIPs for claude.ai</code></pre>
<p>Where each agent looks, as its documentation says (checked December 2026):
<a href="https://code.claude.com/docs/en/skills">Claude Code</a>,
<a href="https://developers.openai.com/codex/skills">Codex</a>,
<a href="https://cursor.com/docs/skills">Cursor</a>,
<a href="https://geminicli.com/docs/cli/skills/">Gemini CLI</a>. Cursor's global folder is
~/.agents/skills/ in its current documentation; older versions read ~/.cursor/skills/. The
ZIP layout and the frontmatter limits (name: lowercase letters, digits and hyphens, at most
64 characters, the same as the folder; description: at most 1,024 characters) follow
<a href="https://claude.com/docs/skills/how-to">Create custom skills</a>.</p>
""",
 "mcp": """
<h2>Connecting it</h2>
<p>Claude Code:</p>
<pre><code>claude mcp add --scope user indexgap -- uvx indexgap mcp</code></pre>
<p>Claude Desktop, <code>claude_desktop_config.json</code>; Cursor, <code>.cursor/mcp.json</code>
or <code>~/.cursor/mcp.json</code>:</p>
<pre><code>{
  "mcpServers": {
    "indexgap": {"command": "uvx", "args": ["indexgap", "mcp"]}
  }
}</code></pre>
<p>VS Code, <code>.vscode/mcp.json</code>:</p>
<pre><code>{
  "servers": {
    "indexgap": {"type": "stdio", "command": "uvx", "args": ["indexgap", "mcp"]}
  }
}</code></pre>
<p>With the package installed by pipx, use <code>"command": "indexgap", "args": ["mcp"]</code>.
Pass absolute paths in tool arguments: the server resolves relative ones against the
directory the client starts it in. The server reads and writes only inside that directory;
list other folders (Search Console exports in Downloads, a report folder) in
<code>INDEXGAP_MCP_ROOTS</code>, separated like <code>PATH</code>, in the server's
<code>env</code>. A server started from the home directory or the filesystem root without
<code>INDEXGAP_MCP_ROOTS</code> warns about it once on stderr. The key store and
<code>.env</code> files are never read through the
server, and key values in results show as <code>***</code>. Keys for integrations and cite
come from the server's environment, as on the command line.</p>
<h2>A call</h2>
<pre><code>{"name": "check", "arguments": {"root": "/srv/lumenly/out",
  "site": "https://lumenly.example", "out_dir": "/tmp/lumenly-report"}}</code></pre>
<p>The result's <code>structuredContent</code> carries <code>exit_code</code>,
<code>log</code> (what the command printed), <code>files</code> written to
<code>out_dir</code> and <code>data</code>, the report itself. An argument that would use
the network without <code>send: true</code> comes back as a tool error that says so.</p>
""",
}


def _ai_browsers_section() -> str:
    """Раздел страницы doctor: ИИ-браузеры из `indexgap/data/ai_browsers.json`."""
    ref = json.loads((ROOT / "indexgap" / "data" / "ai_browsers.json").read_text("utf-8"))
    rows = []
    for e in ref["browsers"]:
        det = e.get("detection") or {}
        how = []
        if det.get("ua_tokens"):
            how.append("User-Agent token " + ", ".join(det["ua_tokens"]))
        if det.get("signature_agents"):
            how.append("Signature-Agent " + ", ".join(det["signature_agents"]))
        if det.get("referrers"):
            how.append("referrer " + ", ".join(det["referrers"]))
        api = e.get("api")
        status = "" if e.get("status") == "active" else f" ({e.get('status')})"
        index = e.get("index") or "not stated"
        if e.get("bots"):
            index += " (" + ", ".join(e["bots"]) + ")"
        if e.get("status") == "no-ai":
            plain = "no AI surface"
        elif e.get("kind") == "assistant":
            plain = "no visits of its own: answers about the open page or searches"
        else:
            plain = "indistinguishable from an ordinary browser"
        rows.append(
            f"<tr><td>{esc(e['name'])}{esc(status)}</td><td>{esc(e.get('vendor') or '')}</td>"
            f"<td>{esc(index)}</td>"
            f"<td>{esc(('cite --provider ' + api['provider']) if api else 'no')}</td>"
            f"<td>{esc('; '.join(how) or plain)}</td></tr>")
    return f"""
<h2>AI browsers: what can and can't be measured</h2>
<p>Agentic browsers that run on the person's own computer — Comet, Opera Neon, Dia, Edge with
Copilot, Chrome with Gemini, Brave with Leo, Genspark, Fellou, Sigma — send that browser's
ordinary User-Agent and do not sign their requests. In a log their visits look like a
person's, and <code>doctor --logs</code> says so rather than guessing. It reports a separate
<em>AI browser agents</em> group, apart from crawlers and from people, for what does identify
itself: the <code>Google-Agent</code> and <code>Claude-Agent</code> tokens of cloud browsers and
Web Bot Auth requests by their <code>Signature-Agent</code> header (an unknown signer is listed
under its host). That header is in the log only when request headers are logged — Caddy
<code>request.headers</code>, Cloudflare Logpush custom fields (<code>RequestHeaders</code>), an
nginx JSON format with <code>$http_signature_agent</code>. The signature is not verified; the
CDN does that. A crawler that signs (OAI-SearchBot with a signature) stays a crawler.</p>
<p>Mainstream browsers now ship an assistant too — Firefox (a sidebar chatbot that is the
provider's own site, Link Previews, Smart Window searching through Exa), Yandex Browser with
Alice AI (summaries and page questions; Alice AI answers come from Yandex's index, and a
<code>YandexAdditional</code> disallow keeps a page out of them), Safari with Apple
Intelligence (Reader summaries; Applebot and Applebot-Extended), Opera One and GX with Opera AI,
the DuckDuckGo browser with Duck.ai (DuckAssistBot, traditional links largely from Bing) and
Kagi Orion. They answer about the page already open or search for the person, so they add no
visits of their own to a log and are not listed as indistinguishable agents. Samsung Internet's
Browsing Assist answers through Perplexity's APIs; Samsung calls it agentic, and what it does runs in the person's browser with its ordinary User-Agent. Vivaldi
decided against an AI surface. Clicks from Duck.ai arrive with the <code>duck.ai</code> referrer
(analytics guides, not DuckDuckGo) and count as AI visits.</p>
<p>None of these browsers offers a public answer API. The index behind each one does: Sonar
for Perplexity (Comet, Samsung Browsing Assist), the Gemini API for Google, the Alice AI model
through Yandex AI Studio (<code>cite --provider yandex</code>), and the Brave Answers API
(<code>cite --provider brave-answers</code>, key <code>BRAVE_ANSWERS_API_KEY</code>) for Brave.
Those measure the index, not the browser assistant. The assistants' own answers are collected
by hand into the <code>comet</code>, <code>neon</code>, <code>dia</code>, <code>leo</code>,
<code>genspark</code>, <code>fellou</code>, <code>aria</code>, <code>duckai</code> and
<code>kagi</code> folders (Alice AI in Yandex Browser into <code>alice</code>). ChatGPT Atlas
closed on 2026-08-09 and is not supported. Data as of {esc(ref['date'])}, from <code>indexgap/data/ai_browsers.json</code>
(sources per entry; entries without a vendor document are marked unconfirmed there).</p>
<div class="scroll"><table><thead><tr><th>Browser</th><th>Vendor</th><th>Index (crawlers)</th>
<th>API</th><th>Detectable in logs</th></tr></thead><tbody>
{chr(10).join(rows)}
</tbody></table></div>
"""


# ── шаблон ───────────────────────────────────────────────────────────────────

CSS = """
:root{--paper:#f7f8f8;--card:#fff;--soft:#eceff0;--ink:#151c1e;--ink2:#42504f;
--ink3:#70807e;--rule:#d6dedd;--acc:#0d6b60;--accbg:#dbebe8;
--crit:#9c3a25;--critbg:#f5ded8;--warn:#8a5410;--warnbg:#f3e7d2;--info:#3a5f7a;--infobg:#dee8ef;
--mono:ui-monospace,SFMono-Regular,"SF Mono",Menlo,Consolas,monospace;
--sans:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;}
@media(prefers-color-scheme:dark){:root:not([data-theme=light]){
--paper:#0f1615;--card:#161e1d;--soft:#1c2625;--ink:#e2eae8;--ink2:#a6b4b1;
--ink3:#798683;--rule:#283432;--acc:#53c2ad;--accbg:#15322c;
--crit:#e28b72;--critbg:#37211b;--warn:#d9a463;--warnbg:#32271a;--info:#8fb6cf;--infobg:#1b2831;}}
:root[data-theme=dark]{
--paper:#0f1615;--card:#161e1d;--soft:#1c2625;--ink:#e2eae8;--ink2:#a6b4b1;
--ink3:#798683;--rule:#283432;--acc:#53c2ad;--accbg:#15322c;
--crit:#e28b72;--critbg:#37211b;--warn:#d9a463;--warnbg:#32271a;--info:#8fb6cf;--infobg:#1b2831;}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font-family:var(--sans);
font-size:17px;line-height:1.62;-webkit-font-smoothing:antialiased}
.wrap{max-width:52rem;margin:0 auto;padding:2rem 1.25rem 5rem}
a{color:var(--acc)}
a:focus-visible{outline:2px solid var(--acc);outline-offset:2px;border-radius:2px}
nav.top{display:flex;gap:1.1rem;flex-wrap:wrap;font-size:.86rem;padding-bottom:1.1rem;
margin-bottom:2rem;border-bottom:1px solid var(--rule)}
nav.top a{text-decoration:none;color:var(--ink2)}
nav.top a:hover{color:var(--acc)}
nav.top .brand{font-family:var(--mono);font-weight:600;color:var(--ink)}
h1{font-size:2.05rem;line-height:1.15;letter-spacing:-.02em;margin:.2rem 0 .6rem;text-wrap:balance}
h2{font-size:1.28rem;letter-spacing:-.01em;margin:2.4rem 0 .7rem}
h3{font-size:1.03rem;margin:1.7rem 0 .4rem}
p{margin:.75rem 0}
.lede{font-size:1.1rem;color:var(--ink2);margin-bottom:1.6rem}
code{font-family:var(--mono);font-size:.87em;background:var(--soft);padding:.12em .38em;border-radius:3px}
pre{background:var(--soft);padding:.9rem 1rem;border-radius:6px;overflow-x:auto;font-size:.86rem}
pre code{background:none;padding:0}
.tag{display:inline-block;font-family:var(--mono);font-size:.7rem;text-transform:uppercase;
letter-spacing:.07em;padding:.16rem .45rem;border-radius:3px;background:var(--soft);color:var(--ink3)}
.tag.critical{background:var(--critbg);color:var(--crit)}
.tag.warning{background:var(--warnbg);color:var(--warn)}
.tag.info{background:var(--infobg);color:var(--info)}
.tag.acc{background:var(--accbg);color:var(--acc)}
.meta{display:flex;gap:.4rem;flex-wrap:wrap;margin-bottom:1.3rem}
.card{background:var(--card);border:1px solid var(--rule);border-radius:7px;padding:1rem 1.15rem;margin:1rem 0}
.card h3{margin-top:0}
.fix{border-left:3px solid var(--acc);background:var(--accbg);padding:.85rem 1.05rem;border-radius:0 6px 6px 0;margin:1rem 0}
table{width:100%;border-collapse:collapse;font-size:.92rem;margin:1rem 0}
th,td{text-align:left;padding:.5rem .6rem;border-bottom:1px solid var(--rule);vertical-align:top}
th{font-family:var(--mono);font-size:.72rem;text-transform:uppercase;letter-spacing:.07em;color:var(--ink3)}
.scroll{overflow-x:auto}
ul.plain{list-style:none;padding:0;margin:1rem 0;display:grid;gap:.5rem}
ul.plain li{display:flex;gap:.7rem;align-items:baseline}
ul.plain a{font-family:var(--mono);font-size:.88rem;text-decoration:none;flex:none}
ul.plain span{color:var(--ink2);font-size:.9rem}
blockquote{margin:1rem 0;padding:.1rem 1rem;border-left:3px solid var(--rule);color:var(--ink2)}
hr{border:0;border-top:1px solid var(--rule);margin:2.4rem 0}
nav.toc{background:var(--card);border:1px solid var(--rule);border-radius:7px;padding:.4rem 1.15rem;margin:1.4rem 0}
nav.toc h2{margin:.6rem 0 .2rem;font-size:1rem}
nav.toc ul{margin:.3rem 0 .6rem;padding-left:1.2rem;font-size:.92rem}
footer{margin-top:4rem;padding-top:1.2rem;border-top:1px solid var(--rule);
font-size:.85rem;color:var(--ink3)}
"""


def esc(text: str) -> str:
    return html.escape(text or "", quote=False)


# Пары страниц на двух языках: путь → путь версии на другом языке. Заполняет
# page(); из неё же sitemap.xml берёт альтернативы xhtml:link.
ALTERNATES = {}

# Подписи шаблона страницы на каждом языке.
_CHROME = {
    "en": {"checks": "Checks", "commands": "Commands", "guide": "Guide",
           "home": "index.html", "checks_href": "checks/index.html",
           "commands_href": "commands/index.html", "guide_href": "guide.html",
           "switch": "Русский", "switch_lang": "ru",
           "by": "By {author}. Updated {date},\n  for indexgap {version}.",
           "tagline": "indexgap {version} — quality control for programmatic SEO pipelines.\n"
                      "  Python 3.9+, standard library only. MIT.\n"
                      '  <a href="{repo}">Source on GitHub</a>.',
           "generated": "This site is generated from the package's own check registry by\n"
                        "  <code>tools/build_docs.py</code>, so it cannot drift from the code it "
                        "documents.",
           "locale": "en_US"},
    "ru": {"checks": "Проверки", "commands": "Команды", "guide": "Руководство",
           "home": "ru/index.html", "checks_href": "ru/checks/index.html",
           "commands_href": "ru/commands/index.html", "guide_href": "guide.ru.html",
           "switch": "English", "switch_lang": "en",
           "by": "Автор — {author}. Обновлено {date},\n  для indexgap {version}.",
           "tagline": "indexgap {version} — контроль качества конвейеров программного SEO.\n"
                      "  Python 3.9+, только стандартная библиотека. MIT.\n"
                      '  <a href="{repo}">Исходники на GitHub</a>.',
           "generated": "Сайт собирается из реестра проверок самого пакета скриптом\n"
                        "  <code>tools/build_docs.py</code>, поэтому он не может разойтись с "
                        "кодом, который описывает.",
           "locale": "ru_RU"},
}


def _lang_of(path: str) -> str:
    """Язык страницы по её пути: всё под ru/ и guide.ru.html — русское."""
    return "ru" if path.startswith("ru/") or path.endswith(".ru.html") else "en"


def page(path: str, title: str, description: str, body: str,
         crumbs: str = "", lang: str = "en", alt: str = "") -> None:
    """Одна страница: свой title, свой description, canonical на себя.

    `alt` — путь той же страницы на другом языке. Тогда обе страницы пары
    получают взаимные hreflang (ru, en и x-default = en) с абсолютными адресами
    и переключатель языка в шапке.
    """
    depth = path.count("/")
    up = "../" * depth
    url = f"{SITE}/{path}"
    chrome = _CHROME[lang]
    hreflang = ""
    switch = ""
    if alt:
        ALTERNATES[path] = alt
        en_path, ru_path = (path, alt) if lang == "en" else (alt, path)
        hreflang = (f'\n<link rel="alternate" hreflang="en" href="{SITE}/{en_path}">'
                    f'\n<link rel="alternate" hreflang="ru" href="{SITE}/{ru_path}">'
                    f'\n<link rel="alternate" hreflang="x-default" href="{SITE}/{en_path}">')
        switch = (f'\n  <a class="lang" href="{up}{alt}" hreflang="{chrome["switch_lang"]}" '
                  f'lang="{chrome["switch_lang"]}">{chrome["switch"]}</a>')
    doc = f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{html.escape(description, quote=True)}">
<link rel="canonical" href="{url}">{hreflang}
<meta property="og:type" content="article">
<meta property="og:locale" content="{chrome["locale"]}">
<meta property="og:title" content="{html.escape(title, quote=True)}">
<meta property="og:description" content="{html.escape(description, quote=True)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE}/og.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="author" content="{AUTHOR}">
<script type="application/ld+json">{{
 "@context":"https://schema.org","@type":"TechArticle",
 "headline":{json.dumps(title, ensure_ascii=lang == "en")},"description":{json.dumps(description, ensure_ascii=lang == "en")},
 "url":{json.dumps(url)},"inLanguage":"{lang}",
 "datePublished":"{PUBLISHED}","dateModified":"{MODIFIED}",
 "author":{{"@type":"Person","name":"{AUTHOR}"}},
 "publisher":{{"@type":"Organization","name":"indexgap"}},
 "isPartOf":{{"@type":"WebSite","name":"indexgap","url":{json.dumps(SITE)}}}
}}</script>
<style>{CSS}</style>
</head>
<body>
<div class="wrap">
<nav class="top">
  <a class="brand" href="{up}{chrome["home"]}">indexgap</a>
  <a href="{up}{chrome["checks_href"]}">{chrome["checks"]}</a>
  <a href="{up}{chrome["commands_href"]}">{chrome["commands"]}</a>
  <a href="{up}{chrome["guide_href"]}">{chrome["guide"]}</a>
  <a href="{REPO}">GitHub</a>{switch}
</nav>
{crumbs}
{body}
<footer>
  <p>{chrome["by"].format(author=AUTHOR, date=f'<time datetime="{MODIFIED}">{MODIFIED}</time>', version=esc(__version__))}</p>
  <p>{chrome["tagline"].format(version=esc(__version__), repo=REPO)}</p>
  <p>{chrome["generated"]}</p>
</footer>
</div>
</body>
</html>
"""
    target = OUT / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(doc, encoding="utf-8")


_RANK = {"info": 0, "warning": 1, "critical": 2}
# Проверки, чей уровень или текст собирается из переменных: регулярка по
# исходникам их не находит. Список короткий и проверяется тестом на покрытие.
LEVEL_OVERRIDES = {
    "page-removed": {"levels": {"critical", "warning"},
                     "message": "the page was in the old build and is gone from the new one, "
                                "and no redirect covers it"},
    "page-closed": {"levels": {"critical"},
                    "message": "the page was open for indexing and is now closed: noindex, a "
                               "canonical to another page, a draft, or a forced 404 or "
                               "home-page rewrite that runs before the file"},
    "page-redirected": {"levels": {"info", "warning", "critical"},
                        "message": "the page is gone or shadowed by a forced redirect, and a "
                                   "redirect sends its address on"},
    "template-change": {"levels": {"warning", "info"},
                        "message": "titles, H1s, descriptions, canonicals or the URL form "
                                   "changed on most pages of one URL template at once"},
    "new-finding": {"levels": {"critical", "warning"},
                    "message": "a finding that the old build did not have"},
    "ai-crawler-blocked": {"levels": {"critical", "warning", "info"},
                           "message": "OAI-SearchBot is closed: … (critical for the "
                                      "AI-search crawlers, warning for Google-Extended and "
                                      "YandexAdditional, info for training crawlers)"},
    "content-signal-blocks-ai-answers": {
        "levels": {"critical", "warning"},
        "message": "Content-Signal for User-agent: * — ai-input=no: the site asks not to use "
                   "its content in AI answers (critical for * and AI-search crawlers, "
                   "warning for other AI agents)"},
    "content-signal-blocks-search": {
        "levels": {"critical", "warning"},
        "message": "Content-Signal for User-agent: * — search=no: the site asks not to build "
                   "a search index from it (critical for *, Googlebot and Bingbot, warning "
                   "for other search engines)"},
    "translations-parked": {"levels": {"critical"},
                            "message": "… language versions are closed with noindex and a "
                                       "canonical to the original — parked, not published"},
    "pagetype-missing": {"levels": {"warning", "info"},
                         "message": "no page of type “pricing” (pricing) — sites of the saas "
                                    "profile usually have one (warning or info, as the "
                                    "profile ranks the type)"},
    "source-note": {"levels": {"warning"},
                    "message": "what the parser has to say aloud: the file was read as "
                               "cp1251, the front matter was not recognised, a canonical "
                               "cannot be parsed"},
}


# Те же тексты находок для русской версии сайта: код → сообщение.
LEVEL_MESSAGES_RU = {
    "page-removed": "страница была в старой сборке и пропала из новой, и ни один редирект "
                    "её не покрывает",
    "page-closed": "страница была открыта для индексации и теперь закрыта: noindex, "
                   "canonical на другую страницу, черновик или принудительный 404 либо "
                   "подмена главной, срабатывающие раньше файла",
    "page-redirected": "страница пропала или её перекрывает принудительный редирект, и "
                       "редирект уводит её адрес дальше",
    "template-change": "title, H1, description, canonical или форма URL поменялись сразу на "
                       "большинстве страниц одного шаблона URL",
    "new-finding": "находка, которой у старой сборки не было",
    "ai-crawler-blocked": "OAI-SearchBot закрыт: … (critical для ИИ-поисковых краулеров, "
                          "warning для Google-Extended и YandexAdditional, info для "
                          "краулеров обучения)",
    "content-signal-blocks-ai-answers": "Content-Signal для User-agent: * — ai-input=no: "
                                        "сайт просит не использовать его содержимое в "
                                        "ответах ИИ (critical для * и ИИ-поисковых "
                                        "краулеров, warning для других ИИ-агентов)",
    "content-signal-blocks-search": "Content-Signal для User-agent: * — search=no: сайт "
                                    "просит не строить по нему поисковый индекс (critical "
                                    "для *, Googlebot и Bingbot, warning для других "
                                    "поисковиков)",
    "translations-parked": "… языковых версий закрыты noindex и canonical на оригинал — "
                           "припаркованы, а не опубликованы",
    "pagetype-missing": "нет страницы типа «цены» (pricing) — у сайтов профиля saas она "
                        "обычно есть (warning или info — как тип оценивает профиль)",
    "source-note": "то, что разборщику пришлось сказать вслух: файл прочитан как cp1251, "
                   "фронтматтер не распознан, canonical не разбирается",
}


def collect() -> dict:
    """Реестр проверок из пакета: уровень и текст находки — из исходников."""
    # Все модули пакета, включая подпакеты, кроме словарей перевода.
    src = "".join(p.read_text(encoding="utf-8")
                  for p in sorted((ROOT / "indexgap").rglob("*.py"))
                  if "locale" not in p.relative_to(ROOT / "indexgap").parts)
    # находка — это кортеж (уровень, что, код, tr(текст)); собирается он
    # и через issues.append, и через return [...], поэтому привязки к append нет
    # Текст находки — это все подряд идущие литералы внутри tr(...): длинное
    # сообщение разбито на строки. Раньше бралась только первая, и английский
    # сайт показывал обрывок русского исходника вместо перевода.
    literal = r'"(?:[^"\\]|\\.)*"'
    pat = re.compile(
        r'\(\s*"(critical|warning|info)"\s*,\s*[^,\n]+,\s*'
        r'"([a-z0-9-]+)"\s*,\s*\n?\s*(?:Said\(\s*)?tr\(\s*((?:' + literal + r'\s*)+)', re.S)
    seen, levels = {}, {}
    for level, code, literals in pat.findall(src):
        source = "".join(ast.literal_eval(x) for x in re.findall(literal, literals))
        seen.setdefault(code, (level, i18n.t(source)))
        levels.setdefault(code, set()).add(level)
    # Уровень бывает выражением: `"critical" if … else "warning"`, `level`.
    # Регулярка выше их не видит — раньше такие проверки выходили «info».
    loose = re.compile(r'\(\s*([^,()\n]{1,80}?)\s*,\s*[^,\n]+,\s*"([a-z0-9-]+)"\s*,')
    for expr, code in loose.findall(src):
        found = set(re.findall(r'"(critical|warning|info)"', expr))
        if found:
            levels.setdefault(code, set()).update(found)
    for code, extra in LEVEL_OVERRIDES.items():
        levels.setdefault(code, set()).update(extra["levels"])
        if extra.get("message") and code not in seen:
            message = (LEVEL_MESSAGES_RU.get(code) if i18n.get_lang() == "ru" else
                       None) or extra["message"]
            seen[code] = (max(extra["levels"], key=_RANK.get), message)

    # объединение: часть проверок эмитится, но не имеет записи в FIX
    # Пропуск в одной из таблиц ловит tests/test_registry.py.
    codes = set(repair.FIX) | set(seen) | set(checks.CODE_WEIGHT)
    out = {}
    for code in sorted(codes):
        _level, message = seen.get(code, ("", ""))
        found = levels.get(code, set())
        level = max(found, key=_RANK.get) if found else ""
        out[code] = {
            "level": level,
            "also": sorted(found - {level}, key=_RANK.get, reverse=True),
            "message": re.sub(r"\{a\d[^}]*\}", "…", message).strip(),
            "fix": repair._fix(code),
            "template_wide": code not in checks.NOT_TEMPLATE_WIDE,
            "grouped": code in repair.GROUPED,
            "site_level": code in repair.SITE_LEVEL,
            "shell_dependent": code in checks.SHELL_DEPENDENT,
        }
    return out


def humanise(code: str) -> str:
    return code.replace("-", " ")


def check_page(code: str, data: dict, family: tuple, siblings: list) -> None:
    level = data["level"] or "info"
    why = WHY.get(code, "")
    fam_slug, fam_title = family[0], family[1]

    behaviour = []
    measured = fam_slug == "measure"
    china = fam_slug == "china"
    if china:
        behaviour.append(
            "Reported by <code>indexgap doctor --market CN</code> (or with "
            "<code>\"markets\": [\"CN\"]</code> in indexgap.json), not by "
            "<code>indexgap check</code>. Page-level findings fire only on Chinese-language "
            "pages; a site with none gets an honest note instead.")
    if measured:
        behaviour.append(
            "Reported by <code>indexgap prompts lint</code> or <code>indexgap cite "
            "--import-answers</code>, not by <code>indexgap check</code>: it is about the prompt set "
            "or the collected AI answers, not about a page of the site.")
    elif data["site_level"] and code == "stale-year":
        # Наряд у неё общий с сайтом, но находка — одна на раздел.
        behaviour.append(
            "This is a <b>section-level</b> finding: it belongs to the title "
            "template of a section, not to any one page, and is reported once "
            "per section.")
    elif data["site_level"]:
        behaviour.append(
            "This is a <b>site-level</b> finding: it belongs to the site, not to "
            "any one page, and is reported once however many pages are audited.")
    if data["grouped"]:
        behaviour.append(
            "Fixed as a <b>group</b>. A single page out of a duplicate cluster "
            "cannot be fixed alone, so <code>indexgap brief</code> writes one "
            "work order per cluster rather than one per page.")
    if measured or china:
        pass
    elif data["template_wide"] and not data["site_level"]:
        behaviour.append(
            "Collapsed when it fires <b>template-wide</b>. If it appears on 90% "
            "or more of the pages — or of one language version — of a site with "
            "at least 20 pages, it is a property of the template and is reported "
            "once, with the count, instead of once per page.")
    else:
        if not data["site_level"] and not data["grouped"]:
            behaviour.append(
                "Reported <b>per page</b> even when it is common. Appearing on "
                "many pages is the nature of this finding rather than evidence "
                "of one template defect, so collapsing it would hide real work.")
    if data["shell_dependent"] and not measured and not china:
        behaviour.append(
            "Suppressed on JavaScript shells. A page with no text in its source "
            "HTML would trip this check for a reason that is already reported as "
            "<code>js-shell</code>, and repeating it four times is not four times "
            "as informative.")

    if data["fix"]:
        fix_block = ("<h2>How to fix it</h2>"
                     f'<div class="fix"><p>{esc(data["fix"])}</p></div>')
    else:
        fix_block = (
            "<h2>How to fix it</h2><p>The package does not yet ship an "
            "imperative fix for this finding, so <code>indexgap brief</code> "
            "reports it without one. The finding itself still tells you what "
            "was seen.</p>")

    others = "".join(
        f'<li><a href="{c}.html">{esc(c)}</a><span>{esc(humanise(c))}</span></li>'
        for c in siblings if c != code)

    if fam_slug == "markets":
        finding = ("<pre><code>indexgap markets --market RU,KZ\n"
                   "# indexgap.json: \"markets\": [\"RU\", \"KZ\"]\n"
                   "indexgap doctor --sitemap ./public/sitemap.xml "
                   "--indexed google=gsc.csv --indexed yandex=webmaster.csv</code></pre>"
                   '<p>See <a href="../commands/markets.html"><code>indexgap markets</code></a> '
                   'and <a href="../commands/doctor.html"><code>indexgap doctor</code></a>.</p>')
    elif fam_slug == "engines":
        finding = ("<pre><code>indexgap engines --doctor indexgap-doctor.json "
                   "--cite indexgap-cite.json\n"
                   "indexgap engines --portfolio portfolio.json</code></pre>"
                   '<p>See <a href="../commands/engines.html"><code>indexgap engines</code></a>.</p>')
    elif fam_slug == "indexnow":
        finding = ("<pre><code>indexgap indexnow setup                 # one project\n"
                   "indexgap indexnow setup --portfolio portfolio.json\n"
                   "indexgap doctor --sitemap ./public/sitemap.xml\n"
                   "indexgap portfolio portfolio.json</code></pre>"
                   '<p>See <a href="../commands/indexnow.html"><code>indexgap indexnow</code></a>.</p>')
    elif china:
        finding = ("<pre><code>indexgap doctor ./public --site https://example.com --market CN\n"
                   "indexgap doctor ./public --site https://example.com --market CN "
                   "--probe-bots</code></pre>"
                   '<p>See <a href="../commands/doctor.html"><code>indexgap doctor</code></a>.</p>')
    elif measured:
        finding = ("<pre><code>indexgap prompts lint prompts.csv --brand brand.json\n"
                   "indexgap cite --import-answers answers/ --prompts prompts.csv "
                   "--brand brand.json --out cite.json</code></pre>"
                   '<p>See <a href="../commands/prompts.html"><code>indexgap prompts</code></a> '
                   'and <a href="../commands/cite.html"><code>indexgap cite</code></a>.</p>')
    elif fam_slug == "attribution":
        finding = ("<pre><code>indexgap check --forms\nindexgap analytics --form</code></pre>"
                   '<p>See <a href="../commands/analytics.html"><code>indexgap analytics</code></a> '
                   "for the GA4 channel, the Metrica segment and the form field.</p>")
    else:
        finding = ("<pre><code>pipx install indexgap\ncd your-project\nindexgap init\n"
                   "indexgap check</code></pre>\n"
                   '<p>Then <a href="../commands/brief.html"><code>indexgap brief</code></a> turns\n'
                   "every finding on this page into a work order in <code>indexgap-briefs/</code>,\n"
                   "with the thresholds the result has to satisfy and the command to check it.</p>")
    body = f"""
<h1>{esc(humanise(code))}</h1>
<div class="meta">
  <span class="tag {level}">{esc(level)}</span>{''.join(f' <span class="tag {a}">{esc(a)}</span>' for a in data.get('also', []))}
  <span class="tag">{esc(code)}</span>
  <span class="tag acc">{esc(fam_title)}</span>
</div>
<p class="lede">{why}</p>

<h2>What indexgap reports</h2>
<p>The finding reads:</p>
<pre><code>{esc(level)}  {esc(code)}  {esc(data['message'] or '—')}</code></pre>

{fix_block}

<h2>How it behaves at scale</h2>
{''.join(f'<p>{b}</p>' for b in behaviour)}

<h2>Finding it</h2>
{finding}

<h2>Related checks in {esc(fam_title.lower())}</h2>
<ul class="plain">{others}</ul>
<p><a href="index.html">All checks</a> · <a href="index.html#{fam_slug}">{esc(fam_title)}</a></p>
"""
    desc = (f"{humanise(code)}: what indexgap reports, why it matters and how to "
            f"fix it. Reported as {level}.")
    page(f"checks/{code}.html", f"{humanise(code)} — indexgap check", desc, body,
         alt=f"ru/checks/{code}.html")


def _help(command: str, lang: str = "") -> str:
    """Текст `--help` — одинаковый на любой машине.

    argparse печатает по-разному в зависимости от версии Python и ширины
    терминала: до 3.10 раздел называется «optional arguments», после — просто
    «options», а перенос строк берётся из размера окна. Страницы, собранные на
    разных машинах, расходились бы каждый раз, и проверка в CI ловила бы не
    изменение кода, а чужой терминал.
    """
    import shutil
    was = os.environ.get("COLUMNS")
    os.environ["COLUMNS"] = "80"
    shutil.get_terminal_size.cache_clear() if hasattr(
        shutil.get_terminal_size, "cache_clear") else None
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            cli.main((["--lang", lang] if lang else []) + [command, "--help"])
    except SystemExit:
        pass
    finally:
        if was is None:
            os.environ.pop("COLUMNS", None)
        else:
            os.environ["COLUMNS"] = was

    text = buf.getvalue().strip()
    if lang:
        text = _reflow_usage(text)
    # 3.9 говорит «optional arguments», 3.10+ — «options». Оставляем новое.
    return text.replace("\noptional arguments:", "\noptions:")


def _reflow_usage(text: str, width: int = 80) -> str:
    """Строка `usage` русской справки, перенесённая одинаково на любом Python.

    С 3.13 argparse держит обязательный флаг вместе с его значением
    (`--import-format {cloudflare,…}`) и переносит строку иначе, чем 3.9–3.12:
    страница, собранная на другой версии, расходилась бы с той, что в
    репозитории. Поэтому usage разбирается на единицы и переносится здесь.
    """
    head, sep, rest = text.partition("\n\n")
    words = head.split()
    if len(words) < 3:
        return text
    units, i = [], 3 if words[1:2] == ["indexgap"] else 2
    prefix = " ".join(words[:i])
    while i < len(words):
        unit, depth = words[i], words[i].count("[") - words[i].count("]")
        i += 1
        while depth > 0 and i < len(words):
            unit += " " + words[i]
            depth += words[i].count("[") - words[i].count("]")
            i += 1
        # Обязательный флаг и его значение — одна единица, как в 3.13.
        if unit.startswith("-") and i < len(words) and not words[i].startswith(("-", "[")):
            unit += " " + words[i]
            i += 1
        units.append(unit)
    lines, line = [], prefix
    indent = " " * (len(prefix) + 1)
    for unit in units:
        if len(line) + 1 + len(unit) > width and line.strip() != prefix:
            lines.append(line)
            line = indent + unit
        else:
            line += " " + unit
    lines.append(line)
    return "\n".join(lines) + sep + rest


_STATUS = {"covered": "covered", "added": "added in 2.0", "pending": "pending",
           "out-of-scope": "out of scope"}


def _traffic_guide() -> None:
    """docs/guide-traffic-gaps.html из indexgap/data/surfaces.json и page_types.json."""
    data = json.loads((ROOT / "indexgap" / "data" / "surfaces.json").read_text(encoding="utf-8"))
    kinds = json.loads((ROOT / "indexgap" / "data" / "page_types.json").read_text(encoding="utf-8"))
    from indexgap import pagetypes, profiles

    def sources(item):
        out = []
        for src in item.get("sources") or ():
            mark = "" if src.get("seen") == "read" else " (search snippet only)"
            out.append(f'<a href="{esc(src["url"])}">{esc(src["url"].split("//", 1)[-1])}</a>'
                       f'{mark}: {esc(src.get("fact", ""))}')
        return "<br>".join(out) or "—"

    def cell(item):
        out = esc(item.get("site", ""))
        if item.get("finding"):
            out += f'<br><b>Finding:</b> <code>{esc(item["finding"])}</code>'
        if item.get("pending"):
            out += f'<br><b>Pending:</b> {esc(item["pending"])}'
        if item.get("out_of_scope"):
            out += f'<br><b>Out of scope:</b> {esc(item["out_of_scope"])}'
        return out

    rows = "".join(
        f'<tr><td>{esc(item["name"])}</td><td><span class="tag '
        f'{"info" if item["status"] in ("covered", "added") else "warning"}">'
        f'{esc(_STATUS[item["status"]])}</span></td>'
        f'<td>{esc("; ".join(item.get("commands") or ()) or "—")}</td>'
        f'<td>{cell(item)}</td><td>{sources(item)}</td></tr>'
        for item in data["surfaces"])

    def levels(name, want):
        types = profiles.PROFILES[name]["page_types"]
        return ", ".join(t for t, lvl in types.items() if (lvl == "warning") == want)

    profile_rows = "".join(
        f'<tr><td><code>{esc(name)}</code></td><td>{esc(i18n.t(profiles.PROFILES[name]["title"]))}</td>'
        f'<td>{esc(levels(name, True))}</td><td>{esc(levels(name, False))}</td></tr>'
        for name in profiles.PROFILES if profiles.PROFILES[name].get("page_types"))
    intent_rows = "".join(
        f'<tr><td><code>{esc(item["id"])}</code></td><td>{esc(item["example"])}</td>'
        f'<td>{esc(item["served_by"])}</td></tr>' for item in data["intents"])
    type_rows = "".join(
        f'<tr><td><code>{esc(tid)}</code></td><td>{esc(entry["title"]["en"])}</td>'
        f'<td>{esc(", ".join(entry["url"][:8]))}…</td>'
        f'<td>{esc(", ".join(entry.get("schema") or ()) or "—")}</td></tr>'
        for tid, entry in kinds["types"].items())
    body = f"""
<h1>Where traffic comes from, beyond web search</h1>
<p class="lede">Web search, AI answers and maps are not the only doors. This page lists the
other surfaces where demand for a business shows up, says which indexgap command covers
each, and what is pending or deliberately out of scope.</p>
<p>A vendor fact is linked to the page it was read on; a fact known only from the search
result snippet of that page is marked so. Reference dated {esc(data["date"])}; the table is
<code>indexgap/data/surfaces.json</code>.</p>
<h2>Surfaces</h2>
<div class="scroll"><table><thead><tr><th>Surface</th><th>Status</th><th>Command</th>
<th>What the site can do</th><th>Source</th></tr></thead><tbody>{rows}</tbody></table></div>
<h2>Business profiles and the page types they expect</h2>
<p><code>indexgap check --profile saas</code> (or ecommerce, local, media, marketplace, app,
devtools, ymyl) sorts the built pages into page types and reports each expected type that
has no page as <a href="checks/pagetype-missing.html"><code>pagetype-missing</code></a>:
warning for the first column, info for the second. The lists are editorial: what sites of
that kind usually have, not a ranking factor.</p>
<div class="scroll"><table><thead><tr><th>Profile</th><th>Business</th>
<th>Expected (warning)</th><th>Usual (info)</th></tr></thead><tbody>{profile_rows}</tbody>
</table></div>
<h2>How a page type is recognised</h2>
<p>By words in the URL path in English, Russian, German, French, Spanish, Portuguese,
Italian, Turkish, Japanese, Chinese and Korean, by schema.org types in the JSON-LD, by the
title and H1 for comparisons, and by links to a subdomain of the same site (docs., help.,
developers.) or to an app store. Inside a blog or news section a page is an article (and a
comparison, if it is one), never a pricing page. Closed, redirected and empty pages do not
count. The vocabulary is <code>indexgap/data/page_types.json</code>.</p>
<div class="scroll"><table><thead><tr><th>Type</th><th>Meaning</th><th>Some URL words</th>
<th>schema.org</th></tr></thead><tbody>{type_rows}</tbody></table></div>
<h2>Query intent and demand without a page</h2>
<p><code>indexgap ctr-gap gsc.csv --dir ./public</code> sorts the exported queries into the
intent classes below (by explicit words, in the same eleven languages) and prints the
classes that have at least {pagetypes.MIN_DEMAND} impressions and no page of a type that
serves them. It is a hint from the words of the queries, not a traffic forecast.</p>
<div class="scroll"><table><thead><tr><th>Intent</th><th>Example</th><th>Served by</th></tr>
</thead><tbody>{intent_rows}</tbody></table></div>
"""
    page("guide-traffic-gaps.html", "Where traffic comes from beyond web search",
         "Google Discover, News, Images, Shopping, Jobs, video, app stores, marketplaces, "
         "forums, review sites and more: what indexgap covers, what is pending and what is "
         "out of scope, with business profiles and query intents.", body)


# ── руководство: длинная версия README ──────────────────────────────────────
# Исходник — tools/guide/{en,ru}.md (docs/ пересобирается целиком). Разметка —
# то подмножество Markdown, что есть в README: заголовки, абзацы, списки,
# таблицы, цитаты, блоки кода, `код`, **жирный**, *курсив* и ссылки.

GUIDE = ROOT / "tools" / "guide"
_LINKS = {"README.md": "guide.html", "README.ru.md": "guide.ru.html"}


def _slug(text: str, seen: dict) -> str:
    """Якорь как у GitHub: строчные буквы, без знаков, пробелы — дефисы."""
    base = re.sub(r"[^\w\- ]", "", re.sub(r"<[^>]+>", "", text).lower()).replace(" ", "-")
    n = seen.get(base, 0)
    seen[base] = n + 1
    return base if not n else f"{base}-{n}"


def _href(url: str) -> str:
    if url in _LINKS:
        return _LINKS[url]
    if url.startswith("docs/"):
        return url[len("docs/"):]
    if not re.match(r"[a-z]+:|#", url):
        return f"{REPO}/blob/main/{url}"
    return url


def _inline(text: str) -> str:
    codes: list = []

    def keep(m):
        codes.append(f"<code>{esc(m.group(1))}</code>")
        return f"\0{len(codes) - 1}\0"

    text = re.sub(r"`([^`]+)`", keep, text)
    text = esc(text)
    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)",
                  lambda m: f'<a href="{html.escape(_href(m.group(2)), quote=True)}">'
                            f'{m.group(1)}</a>', text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", text)
    return re.sub(r"\0(\d+)\0", lambda m: codes[int(m.group(1))], text)


def markdown(source: str) -> tuple:
    """(title, html, [(id, h2)]) из Markdown руководства."""
    lines = source.splitlines()
    out, toc, seen, title = [], [], {}, ""
    i = 0
    item = re.compile(r"^(\s*)([*-]|\d+\.) (.*)$")
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        if line.startswith("```"):
            body = []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                body.append(lines[i])
                i += 1
            i += 1
            out.append(f"<pre><code>{esc(chr(10).join(body))}</code></pre>")
            continue
        heading = re.match(r"^(#{1,4}) (.*)$", line)
        if heading:
            level, text = len(heading.group(1)), _inline(heading.group(2))
            i += 1
            if level == 1:
                title = re.sub(r"<[^>]+>", "", text)
                out.append(f"<h1>{text}</h1>")
                continue
            anchor = _slug(heading.group(2).replace("`", ""), seen)
            if level == 2:
                toc.append((anchor, text))
            out.append(f'<h{level} id="{anchor}">{text}</h{level}>')
            continue
        if re.match(r"^-{3,}\s*$", line):
            out.append("<hr>")
            i += 1
            continue
        if line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.match(r"^:?-+:?$", c) for c in cells):
                    rows.append(cells)
                i += 1
            head = "".join(f"<th>{_inline(c)}</th>" for c in rows[0])
            body = "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>"
                           for r in rows[1:])
            out.append(f'<div class="scroll"><table><thead><tr>{head}</tr></thead>'
                       f"<tbody>{body}</tbody></table></div>")
            continue
        if line.startswith(">"):
            quote = []
            while i < len(lines) and lines[i].startswith(">"):
                quote.append(lines[i][1:].strip())
                i += 1
            out.append(f"<blockquote><p>{_inline(' '.join(quote))}</p></blockquote>")
            continue
        if item.match(line):
            ordered = item.match(line).group(2)[0].isdigit()
            items: list = []
            while i < len(lines) and lines[i].strip():
                m = item.match(lines[i])
                if m and len(m.group(1)) < 2:
                    items.append(m.group(3))
                else:
                    items[-1] += " " + lines[i].strip()
                i += 1
            tag = "ol" if ordered else "ul"
            out.append(f"<{tag}>" + "".join(f"<li>{_inline(t)}</li>" for t in items)
                       + f"</{tag}>")
            continue
        para = []
        while i < len(lines) and lines[i].strip() and not re.match(
                r"^(```|#{1,4} |\||>|-{3,}\s*$)", lines[i]) and not item.match(lines[i]):
            para.append(lines[i].strip())
            i += 1
        out.append(f"<p>{_inline(' '.join(para))}</p>")
    return title, "\n".join(out), toc


def guide_pages() -> None:
    for lang, path in (("en", "guide.html"), ("ru", "guide.ru.html")):
        title, body, toc = markdown((GUIDE / f"{lang}.md").read_text(encoding="utf-8"))
        contents = "".join(f'<li><a href="#{a}">{t}</a></li>' for a, t in toc)
        head, rest = body.split("\n", 1)
        label = "Contents" if lang == "en" else "Содержание"
        page(path, f"{title} — indexgap",
             "The long form of the indexgap README: commands in detail, CI, the funnel, "
             "the checks and what the package does not claim." if lang == "en" else
             "Полная версия README indexgap: команды подробно, CI, воронка, проверки и "
             "чего пакет не обещает.",
             f'{head}\n<nav class="toc"><h2>{label}</h2><ul>{contents}</ul></nav>\n{rest}',
             lang=lang, alt="guide.ru.html" if lang == "en" else "guide.html")


# ── русская версия: docs/ru/ ─────────────────────────────────────────────────
# Те же страницы проверок и команд, что и английские, с теми же адресами под
# ru/. Тексты находок, починок и справка команд — русские исходники пакета
# (`tr()` без перевода), «зачем» — `findings.WHY_RU`, семейства —
# `findings.FAMILIES_RU`. Каждая страница пары ссылается на другую через
# hreflang, и обе — на английскую как x-default.

WHY_RU = findings.WHY_RU
FAMILIES_RU = findings.FAMILIES_RU


def ru_text(text: str) -> str:
    """Русский «зачем» в HTML: экранирование и `код` в обратных кавычках."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", esc(text))


def _first_sentence(text: str) -> str:
    """Первое предложение русского описания находки — для description страницы."""
    text = re.sub(r"`([^`]*)`", r"\1", text or "").strip()
    found = re.match(r"(.+?[.!?])(\s|$)", text)
    return (found.group(1) if found else text).strip()


def _short_summary(text: str, limit: int = 55) -> str:
    """Начало справки команды для title: до двоеточия, точки с запятой или скобки."""
    short = re.split(r":|;| \(|\. ", text or "", maxsplit=1)[0].strip()
    while len(short) > limit and "," in short:
        short = short.rsplit(",", 1)[0].strip()
    # Без запятых — по словам, и без висящего предлога в конце.
    while len(short) > limit and " " in short:
        short = short.rsplit(" ", 1)[0].strip()
        while short.rsplit(" ", 1)[-1] in ("в", "во", "на", "по", "для", "и", "из", "с", "к"):
            short = short.rsplit(" ", 1)[0].strip()
    return short


# Абзац о команде по-русски там, где одной строки справки мало: без него
# страницы с короткой справкой почти совпадают друг с другом (near-duplicate
# в собственной проверке indexgap над docs/). Пересказ английского описания.
COMMAND_DETAIL_RU = {
 "status": (
  "То, что печатает `indexgap` без команды. Читает indexgap.json, молча прогоняет "
  "проверку ради однострочной сводки, перечисляет шаги, для которых уже есть данные "
  "(sitemap.xml сборки, выгрузки консолей рядом с конфигом, рынки, подключённые "
  "ключи), и называет три следующие команды. В сеть не ходит и файлов не пишет, так "
  "что запускать её можно когда угодно — обычно с неё начинается сессия."),
 "profiles": (
  "Пороги зависят от типа контента: справочная страница и посадочная не становятся "
  "тонкими при одном и том же числе слов, а у сайта событий есть понятие "
  "устаревания, которого нет у каталога товаров. Профили — именованные наборы "
  "порогов, в которых записаны эти различия (catalog, events, ugc); выбор профиля "
  "меняет и числа, и то, какие проверки вообще запускаются. Бизнес-профили — saas, "
  "ecommerce, local, media, marketplace, app, devtools, ymyl — называют ещё и типы "
  "страниц, которые ожидаются у такого сайта (цены, документация, сравнения, "
  "карточки товаров, доставка и возврат, о редакции…); `check --profile` "
  "раскладывает страницы по типам и сообщает о недостающих. Любое значение профиля "
  "можно переопределить для проекта в indexgap.json — это и есть задуманный способ "
  "не согласиться с порогом: поменять число, с которым идёт сравнение, а не "
  "набивать страницы, пока они не перепрыгнут планку, которую вы не выбирали. "
  "Команда печатает каждый профиль с его настоящими значениями, чтобы несогласие "
  "было осознанным."),
 "mcp": (
  "Сервер Model Context Protocol на стандартной библиотеке: JSON-RPC 2.0 через stdin "
  "и stdout, рукопожатие initialize (ревизии протокола с 2024-11-05 по 2025-11-25) и "
  "ревизия без состояния 2026-07-28 с server/discover. Инструменты оборачивают check, "
  "doctor, diff, cite --import-answers, markets, integrations, analytics, listings, "
  "sitemap, prompts lint, profiles и список скиллов: команда выполняется в том же "
  "процессе и возвращает свой JSON-отчёт. Отчёты пишутся в out_dir или в свежий "
  "временный каталог; больше ничего не пишется. Пути в аргументах и out_dir должны "
  "лежать внутри каталога, где запущен сервер, или каталога из INDEXGAP_MCP_ROOTS; "
  "хранилище ключей и файлы .env не читаются никогда. Всё, что ходит в сеть, "
  "отклоняется, если вызов не передал send: true. В stdout идёт только протокол: всё, "
  "что печатают команды, уходит в журнал результата или в stderr."),
}


# Короткое название команды для title, где начало справки длиннее строки выдачи.
COMMAND_TITLE_RU = {
    "crawlers": "визиты ботов по индексам",
    "fetch": "скачать живой сайт для check",
    "timeline": "публикации и правки рядом с кликами",
    "portfolio": "один прогон по всем проектам",
    "plan": "разбор семантики до генерации",
    "ctr-gap": "CTR ниже кривой самого сайта",
    "sitemap": "sitemap с честным lastmod",
    "profiles": "типы контента и их пороги",
}


def check_page_ru(code: str, data: dict, family: tuple, siblings: list) -> None:
    level = data["level"] or "info"
    fam_slug, fam_title = family[0], family[1]
    measured = fam_slug == "measure"
    china = fam_slug == "china"

    behaviour = []
    if china:
        behaviour.append(
            "Выдаётся <code>indexgap doctor --market CN</code> (или с "
            "<code>\"markets\": [\"CN\"]</code> в indexgap.json), а не "
            "<code>indexgap check</code>. Находки уровня страницы срабатывают только на "
            "китайских страницах; сайт без них получает честную заметку.")
    if measured:
        behaviour.append(
            "Выдаётся <code>indexgap prompts lint</code> или <code>indexgap cite "
            "--import-answers</code>, а не <code>indexgap check</code>: она о наборе "
            "вопросов или о собранных ответах ИИ, а не о странице сайта.")
    elif data["site_level"] and code == "stale-year":
        behaviour.append(
            "Это находка <b>уровня раздела</b>: она принадлежит шаблону title раздела, "
            "а не отдельной странице, и выдаётся один раз на раздел.")
    elif data["site_level"]:
        behaviour.append(
            "Это находка <b>уровня сайта</b>: она принадлежит сайту, а не отдельной "
            "странице, и выдаётся один раз, сколько бы страниц ни проверялось.")
    if data["grouped"]:
        behaviour.append(
            "Чинится <b>группой</b>. Одну страницу из кластера дублей отдельно не "
            "починить, поэтому <code>indexgap brief</code> пишет один наряд на кластер, "
            "а не на каждую страницу.")
    if measured or china:
        pass
    elif data["template_wide"] and not data["site_level"]:
        behaviour.append(
            "Сворачивается, когда срабатывает <b>по всему шаблону</b>. Если она есть на "
            "90% страниц и больше — или одной языковой версии — сайта хотя бы из 20 "
            "страниц, это свойство шаблона, и она выдаётся один раз, с числом страниц, "
            "а не на каждой странице.")
    elif not data["site_level"] and not data["grouped"]:
        behaviour.append(
            "Выдаётся <b>на каждой странице</b>, даже когда встречается часто. Для этой "
            "находки появляться на многих страницах естественно и не доказывает одного "
            "дефекта шаблона, так что свёртка спрятала бы настоящую работу.")
    if data["shell_dependent"] and not measured and not china:
        behaviour.append(
            "Подавляется на оболочках JavaScript. Страница без текста в исходном HTML "
            "сработала бы здесь по причине, о которой уже сказано как о "
            "<code>js-shell</code>, а повторить это четыре раза не значит сообщить в "
            "четыре раза больше.")

    if data["fix"]:
        fix_block = ("<h2>Как исправить</h2>"
                     f'<div class="fix"><p>{esc(data["fix"])}</p></div>')
    else:
        fix_block = (
            "<h2>Как исправить</h2><p>Готовой починки для этой находки в пакете пока "
            "нет, поэтому <code>indexgap brief</code> выдаёт её без неё. Сама находка "
            "всё равно говорит, что именно увидено.</p>")

    others = "".join(
        f'<li><a href="{c}.html">{esc(c)}</a><span>{esc(humanise(c))}</span></li>'
        for c in siblings if c != code)

    see = "Подробнее — "
    if fam_slug == "markets":
        finding = ("<pre><code>indexgap markets --market RU,KZ\n"
                   "# indexgap.json: \"markets\": [\"RU\", \"KZ\"]\n"
                   "indexgap doctor --sitemap ./public/sitemap.xml "
                   "--indexed google=gsc.csv --indexed yandex=webmaster.csv</code></pre>"
                   f'<p>{see}<a href="../commands/markets.html"><code>indexgap markets</code></a> '
                   'и <a href="../commands/doctor.html"><code>indexgap doctor</code></a>.</p>')
    elif fam_slug == "engines":
        finding = ("<pre><code>indexgap engines --doctor indexgap-doctor.json "
                   "--cite indexgap-cite.json\n"
                   "indexgap engines --portfolio portfolio.json</code></pre>"
                   f'<p>{see}<a href="../commands/engines.html"><code>indexgap engines</code></a>.</p>')
    elif fam_slug == "indexnow":
        finding = ("<pre><code>indexgap indexnow setup                 # один проект\n"
                   "indexgap indexnow setup --portfolio portfolio.json\n"
                   "indexgap doctor --sitemap ./public/sitemap.xml\n"
                   "indexgap portfolio portfolio.json</code></pre>"
                   f'<p>{see}<a href="../commands/indexnow.html"><code>indexgap indexnow</code></a>.</p>')
    elif china:
        finding = ("<pre><code>indexgap doctor ./public --site https://example.com --market CN\n"
                   "indexgap doctor ./public --site https://example.com --market CN "
                   "--probe-bots</code></pre>"
                   f'<p>{see}<a href="../commands/doctor.html"><code>indexgap doctor</code></a>.</p>')
    elif measured:
        finding = ("<pre><code>indexgap prompts lint prompts.csv --brand brand.json\n"
                   "indexgap cite --import-answers answers/ --prompts prompts.csv "
                   "--brand brand.json --out cite.json</code></pre>"
                   f'<p>{see}<a href="../commands/prompts.html"><code>indexgap prompts</code></a> '
                   'и <a href="../commands/cite.html"><code>indexgap cite</code></a>.</p>')
    elif fam_slug == "attribution":
        finding = ("<pre><code>indexgap check --forms\nindexgap analytics --form</code></pre>"
                   f'<p>{see}<a href="../commands/analytics.html"><code>indexgap analytics</code></a>: '
                   "группа каналов GA4, сегмент Метрики и поле формы.</p>")
    else:
        finding = ("<pre><code>pipx install indexgap\ncd your-project\nindexgap init\n"
                   "indexgap check</code></pre>\n"
                   '<p>Потом <a href="../commands/brief.html"><code>indexgap brief</code></a> '
                   "превращает каждую находку с этой страницы в наряд в\n"
                   "<code>indexgap-briefs/</code> — с порогами, которым должен "
                   "соответствовать результат, и командой, которой его проверить.</p>")
    help_ru = str(findings.TABLE[code]["help"]) if code in findings.TABLE else ""
    meaning = f"<p>Пояснение в отчёте: {ru_text(help_ru)}</p>" if help_ru else ""
    body = f"""
<h1>{esc(humanise(code))}</h1>
<div class="meta">
  <span class="tag {level}">{esc(level)}</span>{''.join(f' <span class="tag {a}">{esc(a)}</span>' for a in data.get('also', []))}
  <span class="tag">{esc(code)}</span>
  <span class="tag acc">{esc(fam_title)}</span>
</div>
<p class="lede">{ru_text(WHY_RU[code])}</p>

<h2>Что сообщает indexgap</h2>
<p>Находка выглядит так:</p>
<pre><code>{esc(level)}  {esc(code)}  {esc(data['message'] or '—')}</code></pre>
{meaning}
{fix_block}

<h2>Как она ведёт себя в масштабе</h2>
{''.join(f'<p>{b}</p>' for b in behaviour)}

<h2>Как её найти</h2>
{finding}

<h2>Другие проверки семейства «{esc(fam_title)}»</h2>
<ul class="plain">{others}</ul>
<p><a href="index.html">Все проверки</a> · <a href="index.html#{fam_slug}">{esc(fam_title)}</a></p>
"""
    # В description — первое предложение пояснения, если оно короткое и без
    # примеров разметки: `{{city}}` в мета-описании — это уже незаполненный слот.
    lead = _first_sentence(help_ru)
    desc = f"Проверка {code} ({level}): что сообщает indexgap, зачем это чинить и как."
    if lead and not re.search(r"[{}%$<>`]", lead) and len(lead) + len(desc) < 160:
        desc = f"{lead} {desc}"
    if len(desc) < 90:
        desc += " Пример находки, починка и поведение в масштабе."
    page(f"ru/checks/{code}.html", f"{humanise(code)} — проверка indexgap", desc, body,
         lang="ru", alt=f"checks/{code}.html")


def ru_pages(data: dict, helps: dict, summaries: dict) -> None:
    """docs/ru/: главная, каталог проверок, страницы проверок и команд."""
    no_why = [c for c in data if not WHY_RU.get(c)]
    if no_why:
        raise SystemExit(f"проверки без русского текста WHY_RU: {no_why}")

    for family in FAMILIES_RU:
        for code in family[3]:
            check_page_ru(code, data[code], family, family[3])

    counts = {"critical": 0, "warning": 0, "info": 0}
    for v in data.values():
        if v["level"]:
            counts[v["level"]] += 1
    sections = []
    for slug, title, intro, codes in FAMILIES_RU:
        rows = "".join(
            f'<tr><td><a href="{c}.html"><code>{esc(c)}</code></a></td>'
            f'<td><span class="tag {data[c]["level"] or "info"}">'
            f'{esc(data[c]["level"] or "info")}</span></td>'
            f'<td>{esc(data[c]["message"] or humanise(c))}</td></tr>'
            for c in codes)
        sections.append(
            f'<h2 id="{slug}">{esc(title)}</h2><p>{ru_text(intro)}</p>'
            f'<div class="scroll"><table><thead><tr><th>Проверка</th><th>Уровень</th>'
            f'<th>Что сообщает</th></tr></thead><tbody>{rows}</tbody></table></div>')
    page("ru/checks/index.html", "Все проверки indexgap",
         f"Справочник по всем {len(data)} проверкам indexgap: уровень, условие и починка — "
         "выдуманные числа, индексация, дубли, hreflang и готовность к ИИ-поиску.",
         f"""
<h1>Все проверки indexgap</h1>
<p class="lede">{len(data)} проверок в {len(FAMILIES_RU)} семействах —
{counts['critical']} critical, {counts['warning']} warning, {counts['info']} info.
У каждой своя страница: что её вызывает, зачем её чинить и какую починку пакет
отдаёт человеку или агенту.</p>
<p>Список собирается из реестра самого пакета в момент сборки, так что это тот же
набор проверок, который запускает установленная версия, а не их описание.</p>
{''.join(sections)}
""", lang="ru", alt="checks/index.html")

    names = [name for name, _, _ in COMMANDS]
    for i, name in enumerate(names):
        nav = []
        if i:
            nav.append(f'<a href="{names[i-1]}.html">← {names[i-1]}</a>')
        if i + 1 < len(names):
            nav.append(f'<a href="{names[i+1]}.html">{names[i+1]} →</a>')
        summary = summaries[name]
        body = f"""
<h1>indexgap {esc(name)}</h1>
<div class="meta"><span class="tag acc">команда</span></div>
<p class="lede">{esc(summary[:1].upper() + summary[1:])}.</p>
{f"<p>{ru_text(COMMAND_DETAIL_RU[name])}</p>" if name in COMMAND_DETAIL_RU else ""}
<p>Ниже — справка команды так, как её печатает <code>indexgap {esc(name)} --help</code>
по-русски. Подробное описание с примерами и ограничениями — в
<a href="../../guide.ru.html">руководстве</a> и на
<a href="../../commands/{esc(name)}.html" hreflang="en" lang="en">английской странице команды</a>.</p>
<h2>Запуск</h2>
<pre><code>{esc(helps[name])}</code></pre>
<h2>Остальной конвейер</h2>
<ul class="plain">{''.join(
   f'<li><a href="{n}.html">{esc(n)}</a><span>{esc(summaries[n])}</span></li>'
   for n in names if n != name)}</ul>
<p>{' · '.join(nav)}</p>
"""
        short = COMMAND_TITLE_RU.get(name) or _short_summary(summary)
        page(f"ru/commands/{name}.html", f"indexgap {name} — {short}",
             f"indexgap {name}: {short}. Флаги, запуск и место команды в конвейере "
             "indexgap.", body, lang="ru", alt=f"commands/{name}.html")

    rows = "".join(
        f'<tr><td><a href="{n}.html"><code>indexgap {esc(n)}</code></a></td>'
        f'<td>{esc(summaries[n])}</td></tr>' for n in names)
    page("ru/commands/index.html", f"Команды indexgap: {len(names)}",
         "Что делает каждая команда indexgap и где она стоит в конвейере — от проверки "
         "датасета до замера цитирования в ИИ-поиске.",
         f"""
<h1>Команды indexgap: {len(names)}</h1>
<p class="lede">Конвейер идёт в том же порядке, что и страницы: проверить датасет до
генерации, проверить страницы после, превратить находки в наряды, потом публиковать
и мерить.</p>
<p>Порядок важнее, чем кажется. Большая часть того, что ломается на сгенерированном
сайте, решается до того, как появится первая страница: два ключа с одним интентом
становятся двумя страницами, которые конкурируют друг с другом, и никакой аудит потом
не сделает их снова одной страницей. Для этого и нужен
<a href="plan.html"><code>plan</code></a> — самая дешёвая команда в наборе.</p>
<p>Всё, что после неё, рассчитано на уже существующие страницы.
<a href="check.html"><code>check</code></a> — полный аудит,
<a href="brief.html"><code>brief</code></a> превращает его находки в наряды, которые
может взять человек или агент, а
<a href="doctor.html"><code>doctor</code></a> прослеживает страницы через sitemap до того,
что поисковики на самом деле проиндексировали, — шаг, который отвечает, почему
правильные страницы всё равно ничего не приносят.</p>
<div class="scroll"><table><thead><tr><th>Команда</th><th>Что делает</th></tr>
</thead><tbody>{rows}</tbody></table></div>
""", lang="ru", alt="commands/index.html")

    fam_list = "".join(
        f'<li><a href="checks/index.html#{slug}">{esc(title)}</a>'
        f'<span>проверок: {len(codes)}</span></li>'
        for slug, title, _, codes in FAMILIES_RU)
    page("ru/index.html",
         "indexgap — контроль качества программного SEO",
         "Открытый CLI для аудита программного SEO: сверка чисел с датасетом, поломки "
         "шаблона, почти-дубли и hreflang. Python, без зависимостей.",
         f"""
<h1>Контроль качества конвейеров программного SEO</h1>
<p class="lede">Вы сгенерировали три тысячи страниц из датасета. Они лежат на диске,
они в sitemap, а трафика нет. indexgap говорит, где они потерялись, — и какие числа на
этих страницах ваш генератор выдумал.</p>

<pre><code>pipx install indexgap
cd your-project
indexgap init
indexgap check</code></pre>

<h2>Проверка, которой нет больше нигде</h2>
<p>Любой общий аудитор сайта скажет, что страница тонкая или title повторяется. Ни один
не скажет, что на странице про визу стоит срок оформления, которого нет в строке данных,
из которой она собрана. indexgap сравнивает числа на каждой странице с её строкой
датасета, и вокруг этой проверки построен весь остальной пакет.</p>
<p>Поэтому же <b>indexgap никогда не пишет текст страниц</b>. Если бы числа подставлял
сам пакет, проверка проверяла бы собственный вывод и навсегда оставалась бы зелёной.</p>

<h2>Что он ищет</h2>
<ul class="plain">{fam_list}</ul>
<p><a href="checks/index.html">Все проверки ({len(data)}) →</a></p>

<h2>Находка — ещё не задача</h2>
<p>На живом каталоге из 2 970 страниц аудит выдаёт 6 074 находки.
<a href="commands/brief.html"><code>indexgap brief</code></a> превращает их в 966
нарядов: находка, которая срабатывает почти на каждой странице, — это один дефект
шаблона, а кластер из 24 почти-дублей — одно решение, а не 24.</p>

<h2>Команды</h2>
<p>От проверки файла ключей до появления первой страницы, через сам аудит, до воронки
«обход — индекс» и замера того, цитирует ли вас ИИ-поиск.
<a href="commands/index.html">Все команды ({len(names)}) →</a></p>
<p><a href="../guide.ru.html">Руководство</a> — длинная версия README: каждая команда
подробно, CI, воронка и то, чего пакет не обещает.</p>

<h2>Сколько стоит запуск</h2>
<p>Python 3.9 и новее, только стандартная библиотека. Ни зависимостей, ни ключей API, ни
телеметрии, ни аккаунта. Без явного флага ничего не уходит с вашей машины. Единственной
команде, которая опрашивает ИИ-поисковики, нужны ваши ключи, и без <code>--send</code>
она ничего не отправляет. Лицензия MIT.</p>
""", lang="ru", alt="index.html")


def _ru_inputs() -> tuple:
    """(справка, краткие описания) команд по-русски — из самого CLI."""
    i18n.set_lang("ru")
    try:
        summaries = dict(cli.build_parser().command_help)
        helps = {name: _help(name, lang="ru") for name, _, _ in COMMANDS}
    finally:
        i18n.set_lang("en")
    missing = [name for name, _, _ in COMMANDS if not summaries.get(name)]
    if missing:
        raise SystemExit(f"команды без русской справки: {missing}")
    return helps, summaries


def build() -> None:
    ALTERNATES.clear()
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    # Карточка превью для og:image: исходник — tools/assets/og-card.svg.
    shutil.copyfile(ROOT / "tools" / "assets" / "og.png", OUT / "og.png")

    data = collect()
    known = {c for f in FAMILIES for c in f[3]}
    missing = set(data) - known
    if missing:
        raise SystemExit(f"проверки без семейства: {sorted(missing)}")
    unknown = known - set(data)
    if unknown:
        raise SystemExit(f"семейство ссылается на несуществующие коды: {sorted(unknown)}")
    no_why = [c for c in data if not WHY.get(c)]
    if no_why:
        raise SystemExit(f"проверки без текста WHY: {no_why}")

    # ── страницы проверок ────────────────────────────────────────────────
    for family in FAMILIES:
        for code in family[3]:
            check_page(code, data[code], family, family[3])

    # ── каталог проверок ─────────────────────────────────────────────────
    counts = {"critical": 0, "warning": 0, "info": 0}
    for v in data.values():
        if v["level"]:
            counts[v["level"]] += 1

    sections = []
    for slug, title, intro, codes in FAMILIES:
        rows = "".join(
            f'<tr><td><a href="{c}.html"><code>{esc(c)}</code></a></td>'
            f'<td><span class="tag {data[c]["level"] or "info"}">'
            f'{esc(data[c]["level"] or "info")}</span></td>'
            f'<td>{esc(data[c]["message"] or humanise(c))}</td></tr>'
            for c in codes)
        sections.append(
            f'<h2 id="{slug}">{esc(title)}</h2><p>{intro}</p>'
            f'<div class="scroll"><table><thead><tr><th>Check</th><th>Level</th>'
            f'<th>What it reports</th></tr></thead><tbody>{rows}</tbody></table></div>')

    body = f"""
<h1>Every check indexgap runs</h1>
<p class="lede">{len(data)} checks across {len(FAMILIES)} families —
{counts['critical']} critical, {counts['warning']} warning, {counts['info']} info.
Each has its own page: what triggers it, why it is worth fixing, and the
imperative fix the package hands to a person or an agent.</p>
<p>The list is generated from the package's own registry at build time, so it is
the same set of checks the installed version runs — not a description of them.</p>
{''.join(sections)}
"""
    page("checks/index.html", "Every check indexgap runs",
         f"Reference for all {len(data)} checks in indexgap: level, trigger and fix "
         "for invented numbers, indexing, duplicates, hreflang and AI-search readiness.",
         body, alt="ru/checks/index.html")

    # ── страницы команд ──────────────────────────────────────────────────
    helps = {name: _help(name) for name, _, _ in COMMANDS}

    for i, (name, summary, detail) in enumerate(COMMANDS):
        nav = []
        if i:
            nav.append(f'<a href="{COMMANDS[i-1][0]}.html">← {COMMANDS[i-1][0]}</a>')
        if i + 1 < len(COMMANDS):
            nav.append(f'<a href="{COMMANDS[i+1][0]}.html">{COMMANDS[i+1][0]} →</a>')
        body = f"""
<h1>indexgap {esc(name)}</h1>
<div class="meta"><span class="tag acc">command</span></div>
<p class="lede">{esc(summary)}.</p>
<p>{esc(detail)}</p>{COMMAND_NOTES.get(name, "")}{_ai_browsers_section() if name == "doctor" else ""}
<h2>Usage</h2>
<pre><code>{esc(helps[name])}</code></pre>
<h2>The rest of the pipeline</h2>
<ul class="plain">{''.join(
   f'<li><a href="{n}.html">{esc(n)}</a><span>{esc(s)}</span></li>'
   for n, s, _ in COMMANDS if n != name)}</ul>
<p>{' · '.join(nav)}</p>
"""
        page(f"commands/{name}.html", f"indexgap {name} — {summary.lower()}",
             f"{summary}. Usage, flags and where {name} sits in the indexgap pipeline.",
             body, alt=f"ru/commands/{name}.html")

    rows = "".join(
        f'<tr><td><a href="{n}.html"><code>indexgap {esc(n)}</code></a></td>'
        f'<td>{esc(s)}</td></tr>' for n, s, _ in COMMANDS)
    page("commands/index.html", f"The {len(COMMANDS)} indexgap commands",
         "What each indexgap command does and where it sits in the pipeline, from "
         "auditing the dataset to measuring citations in AI search.",
         f"""
<h1>The {len(COMMANDS)} commands</h1>
<p class="lede">The pipeline runs in the order the pages do: audit the dataset
before generating, audit the pages after, turn the findings into work orders,
then publish and measure.</p>
<p>The order matters more than it looks. Most of what goes wrong with a
generated site is decided before a single page exists — two keywords with the
same intent become two pages competing with each other, and no amount of
auditing afterwards makes them one page again. That is what
<a href="plan.html"><code>plan</code></a> is for, and it is the cheapest command
in the set to run.</p>
<p>Everything after it assumes pages already exist.
<a href="check.html"><code>check</code></a> is the full audit,
<a href="brief.html"><code>brief</code></a> turns its findings into work orders a
person or an agent can pick up, and
<a href="doctor.html"><code>doctor</code></a> follows the pages through the
sitemap to what search engines actually indexed — the step that answers why
correct pages still earn nothing.</p>
<div class="scroll"><table><thead><tr><th>Command</th><th>What it does</th></tr>
</thead><tbody>{rows}</tbody></table></div>
""", alt="ru/commands/index.html")

    # ── главная ──────────────────────────────────────────────────────────
    fam_list = "".join(
        f'<li><a href="checks/index.html#{slug}">{esc(title)}</a>'
        f'<span>{len(codes)} checks</span></li>'
        for slug, title, _, codes in FAMILIES)

    page("index.html",
         "indexgap — quality control for programmatic SEO",
         "Open-source CLI that audits programmatic SEO pipelines: invented numbers "
         "checked against the source dataset, template-wide breakage, near-duplicate "
         "clustering and hreflang validation. Python, no dependencies.",
         f"""
<h1>Quality control for programmatic SEO pipelines</h1>
<p class="lede">You generated three thousand pages from a dataset. They are on
disk, they are in the sitemap, and there is no traffic. indexgap tells you where
they were lost — and which of the numbers on those pages your generator
invented.</p>

<pre><code>pipx install indexgap
cd your-project
indexgap init
indexgap check</code></pre>

<h2>The check that has no equivalent elsewhere</h2>
<p>Every general site auditor will tell you a page is thin or a title is
duplicated. None of them can tell you that a visa page states a processing time
that appears nowhere in the row of data that produced it. indexgap compares the
numbers printed on each page against its own dataset row, and that is the check
the rest of the package is built around.</p>
<p>It is also why <b>indexgap never writes page text</b>. If the package supplied
those numbers itself, the check would be checking its own output and would be
green forever.</p>

<h2>What it looks for</h2>
<ul class="plain">{fam_list}</ul>
<p><a href="checks/index.html">All {len(data)} checks →</a></p>
<p><a href="guide-traffic-gaps.html">Where else traffic and demand come from, and what
indexgap covers →</a></p>

<h2>Findings are not tasks</h2>
<p>On a live 2,970-page catalogue the audit reports 6,074 findings.
<a href="commands/brief.html"><code>indexgap brief</code></a> turns them into 966
work orders — because a finding that fires on nearly every page is one template
defect, and a near-duplicate cluster of 24 pages is one decision, not 24.</p>

<h2>{len(COMMANDS)} commands</h2>
<p>From auditing the keyword file before a single page exists, through the audit
itself, to the crawl-to-index funnel and measuring whether AI search cites you.
<a href="commands/index.html">See all {len(COMMANDS)} →</a></p>
<p>The <a href="guide.html">guide</a> (<a href="guide.ru.html">по-русски</a>) is the
long form of the README: every command in detail, CI, the funnel and what the
package does not claim.</p>

<h2>What it costs to run</h2>
<p>Python 3.9 and up, standard library only. No dependencies, no API keys, no
telemetry, no account. Nothing leaves your machine without an explicit flag. The
one command that queries AI search engines needs your own keys and sends nothing
without <code>--send</code>. MIT licensed.</p>
<p>This documentation is also available <a href="ru/index.html" hreflang="ru">in Russian</a>.</p>
""", alt="ru/index.html")

    _traffic_guide()
    guide_pages()

    # ── русская версия ───────────────────────────────────────────────────
    ru_helps, ru_summaries = _ru_inputs()
    i18n.set_lang("ru")
    try:
        data_ru = collect()
    finally:
        i18n.set_lang("en")
    ru_pages(data_ru, ru_helps, ru_summaries)
    unpaired = sorted(p for p, alt in ALTERNATES.items() if ALTERNATES.get(alt) != p)
    if unpaired:
        raise SystemExit(f"страницы без взаимной языковой пары: {unpaired}")

    # ── robots.txt и sitemap.xml ─────────────────────────────────────────
    urls = sorted(str(p.relative_to(OUT)).replace(os.sep, "/")
                  for p in OUT.rglob("*.html"))

    def alternates(u: str) -> str:
        # Пара на двух языках: каждая запись перечисляет обе версии и x-default.
        if u not in ALTERNATES:
            return ""
        en, ru = (u, ALTERNATES[u]) if _lang_of(u) == "en" else (ALTERNATES[u], u)
        return "".join(
            f'\n    <xhtml:link rel="alternate" hreflang="{code}" href="{SITE}/{target}"/>'
            for code, target in (("en", en), ("ru", ru), ("x-default", en)))

    entries = "".join(
        f"  <url><loc>{SITE}/{u}</loc>{alternates(u)}</url>\n" for u in urls)
    (OUT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"\n'
        '        xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
        f"{entries}</urlset>\n", encoding="utf-8")
    (OUT / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n", encoding="utf-8")
    (OUT / ".nojekyll").write_text("", encoding="utf-8")

    print(f"страниц: {len(urls)}  проверок: {len(data)}  команд: {len(COMMANDS)}")


if __name__ == "__main__":
    build()
