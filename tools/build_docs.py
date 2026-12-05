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
карточкой в справочнике.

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
# Единственный текст, которого нет в коде. Одно-два предложения на находку:
# не пересказ сообщения, а причина, по которой за неё стоит браться.

WHY = {
 "domain-doorway":
   "An archived homepage whose title repeats one word three times or more, is a list of six "
   "keywords or more, or whose text is one word in eight was built for search engines, not "
   "readers. A doorway past comes with the links and the history it earned, and they belong "
   "to that spam, not to your project. Found by indexgap domain-check in 5-10 Wayback "
   "Machine snapshots read in raw (id_) mode.",
 "domain-spam-terms":
   "Casino, pharma, adult or payday-loan words in the domain's archived pages, in a niche "
   "where the project has none of them. Putting a new topic on such a domain is the very "
   "example Google gives for expired domain abuse (casino content on a former school site). "
   "The word lists live in indexgap/data/domain_check.json; a category counts only with two "
   "different words, and never when the project's own topic contains it.",
 "domain-pbn":
   "An archived homepage that links to twenty or more unrelated sites, with external links "
   "making up most of its links, is what a private blog network looks like: a site kept "
   "alive to pass links. Social networks, CDNs and similar hosts are not counted. Open the "
   "snapshot before deciding: a real directory or a blogroll can look the same.",
 "domain-lang-change":
   "The text language of the archived homepage changed over time, for example English for "
   "years and then Japanese. A language change usually means a new owner, and the links and "
   "reputation from before belong to a different site.",
 "domain-parked":
   "Some snapshots are a parking or domain-for-sale page. That is common after a domain "
   "expires and is not spam by itself; it marks the gap between owners. Judge the domain by "
   "the snapshots before the parking.",
 "domain-topic-low":
   "The project's main words (from brand.json, indexgap.json or the build) barely occur in "
   "the domain's history. There is nothing to continue: whatever the domain earned was for a "
   "different topic. Treat it as a new domain, and do not expect its past to help.",
 "domain-archive-gap":
   "The archive has no homepage snapshot for more than twelve months. The domain may have "
   "lapsed or changed hands; what came after the gap is a different history. Snapshots are "
   "taken at most one a month (collapse=timestamp:6), so the gap is measured in months.",
 "spam-anchors":
   "Anchors of the domain's inbound links, from an export you made yourself (Ahrefs API "
   "fields or a simple domain,anchor,first_seen CSV), carry casino, pharma or adult words "
   "outside the project's niche, or the export marks the rows as spam (is_spam). Such links "
   "are a trace of past link manipulation and are not an asset to buy.",
 "link-spike":
   "In one month the domain gained ten new links or more, at least five times the median "
   "month. Natural links come gradually; a spike is often a bought or automated batch. "
   "Open that month's rows in the export before buying.",
 "ctr-below-curve":
   "A query or page with enough impressions gets fewer clicks than the site's own median at the "
   "same position. The curve is built from your export alone: the median CTR of rows in the "
   "position buckets 1, 2, 3, 4–5 and 6–10 (average position rounded, so 1.4 is still first). "
   "No outside benchmark is used — a navigational brand and a reference article have different "
   "curves, and the only fair comparison is the site with itself."
   " A row counts towards the curve with 10 impressions or more and without an AI Overview; a "
   "bucket with fewer than --min-rows rows (5 by default) is printed as too little data and "
   "raises nothing. The finding needs --min-impressions (100 by default). Missed clicks are a "
   "model, impressions × (bucket median − CTR), not a forecast. The usual cause is a title or "
   "description that does not answer the query, or one the search engine rewrote; "
   "ctr_targets.csv lists each row with the current title and description from the build. "
   "The package never suggests click inflation, bots or CTR-manipulation services: they are "
   "spam under search engines' policies.",
 "aio-present":
   "The row is below the curve, but a SERP export says the results page for that query shows "
   "an AI Overview. The answer sits above the links, so low CTR there is not necessarily a "
   "snippet problem, and the row is kept out of the curve. Recognised from --serp or from a "
   "column in the export itself: serp_features with Ahrefs's values ai_overview, "
   "ai_overview_found or ai_overview_sitelink, or a yes/no ai_overview column.",
 "prompt-branded-in-discovery":
   "A discovery question that names the brand only measures whether the model knows the "
   "name. It always looks good and predicts nothing about whether a buyer who does not know "
   "you yet will hear of you. Branded questions belong in the facts check (branded=1), never "
   "in the visibility numbers.",
 "prompt-category-leak":
   "Buyers describe a job or a pain, not the category. A buyer-words prompt that carries the "
   "category's own product words is a second category prompt, and the category/buyer gap — "
   "often the most useful number in the whole measurement — disappears.",
 "prompt-words-imbalance":
   "The category/buyer gap is computed from both halves. With fewer than a third of the "
   "discovery prompts in buyer words, the buyer side rests on a handful of answers and one "
   "lucky answer moves it by tens of points.",
 "prompt-few":
   "AI answers are not deterministic. Below about twenty discovery prompts a single answer "
   "moves every rate by five points or more, and no change between two runs can be told "
   "apart from noise.",
 "prompt-dup":
   "Two near-identical prompts count the same question twice and quietly give it double "
   "weight in every rate. Keep one, or make the second differ in type, persona or country.",
 "untracked-competitor":
   "A brand the answers keep recommending but brand.json does not know is missing from the "
   "share of voice, from the targets and from the competitor checks. It is usually the "
   "competitor that matters most, precisely because nobody listed it.",
 "up-for-grabs":
   "When no answer recommends anyone, nobody owns the question yet. The clearest page that "
   "answers exactly that question has a real chance to become the answer; that is rarer and "
   "cheaper than displacing an established pick.",
 "entity-fact-mismatch":
   "An AI answer builds who a company is from profiles off its site: Crunchbase, LinkedIn, "
   "Wikidata, review sites, app stores, maps. When one of them gives another founding year, an "
   "old phone number or last year's prices, the answer repeats it. indexgap entity --fetch "
   "downloads only the profile pages listed under \"profiles\" in brand.json (Wikidata through "
   "Special:EntityData by QID) and compares the facts under \"facts\": the name, the founding "
   "year, the phone, the postal code of the address, prices, and on Wikidata also the official "
   "website and email. A fact the profile does not show is not a mismatch, and a page that "
   "could not be read (a login wall, a JavaScript shell, 403) is reported as unread, never as "
   "a mismatch. The fix may be on either side: sometimes brand.json is the stale one.",
 "not-in-common-crawl":
   "Common Crawl is the open web crawl that many language models are trained on and that "
   "several search and answer indexes start from. cite --common-crawl reads "
   "index.commoncrawl.org/collinfo.json, takes the newest crawl and asks its CDX endpoint for "
   "url=domain/*&amp;output=json&amp;limit=5 (then for the www. host). No capture at all, or "
   "captures without a single 200 response, gives this finding. A network error or a refusal "
   "from the rate-limited index server is reported as not checked, not as absent. It is a "
   "readiness check: being in the crawl promises no citation.",
 "maps-listing-missing":
   "Someone looking for a business nearby asks a map, not a search box: Google Maps, Yandex "
   "Maps, 2GIS, Naver Map, Baidu Maps. The listing there has its own views, calls and route "
   "requests, and the website gets only part of the clicks. indexgap maps reads the project's "
   "markets (--countries or \"markets\" in indexgap.json) and indexgap/data/maps.json, which "
   "names the key map of each market and the owner product behind it (Google Business "
   "Profile, Yandex Business, 2GIS for business, Naver Smart Place, Kakao Business, the Baidu "
   "and Amap merchant centres, Seznam Firmy.cz for Mapy.cz). When brand.json has no address "
   "under \"profiles\" for that map, this finding names the map and the markets. The market "
   "lists are editorial, not share data; a missing brand.json gives no finding.",
 "maps-link-untagged":
   "No map vendor documents the referrer its apps send, and browsers pass only the origin to "
   "another site by default, so a click from google.com/maps looks like google.com and a click "
   "from a map app usually looks like a direct visit. A website link in the listing with UTM "
   "parameters is the reliable way to see map traffic; it is common practice, not a vendor "
   "rule. The finding fires for a link under \"website_links\" in brand.json that carries no "
   "utm_ parameter and suggests utm_source=&lt;map&gt;&amp;utm_medium=maps&amp;"
   "utm_campaign=listing, which the Maps channel from indexgap analytics recognises.",
 "cited-not-named":
   "The answer used your page as a source and still recommended others. The page is being "
   "read; it is missing the thing that would make the model pick you — who it is for, the "
   "price, a comparison, proof. With --fetch the check also looks at the page's first "
   "sentence.",
 "own-page-dependence":
   "Informational: the share of the answers recommending you in which your own page is also "
   "cited. Recommendations that rest only on your site are easier to lose than ones supported "
   "by third-party lists and reviews.",
 "ai-fact-wrong":
   "An AI answer that states the wrong price or percentage about you is worse than no "
   "mention: the buyer leaves with a fact you never published. The finding names the claim, "
   "the value on your site, the page that has it, and the source the answer cited next to "
   "the claim — often a competitor's comparison page, which is where the fix belongs.",
 "page-removed":
   "A page that had impressions and is gone without a redirect becomes a 404 at "
   "an address the engine still sends people to. Its ranking does not move to a "
   "neighbour by itself; a 301 to the closest replacement carries most of it.",
 "page-closed":
   "A template change that adds noindex or a foreign canonical closes every page "
   "built from it at once. It is the most expensive deploy mistake and the easiest "
   "to miss, because the pages still render.",
 "page-redirected":
   "Informational: the page is gone but its address is redirected. It becomes a "
   "warning when the redirect points at a path the new build does not have, and "
   "critical when a redirect that runs before the files sends a page still in the "
   "build to the home page.",
 "template-change":
   "Titles and H1s changed on hundreds of pages at once are a template edit. That "
   "can be the intended rewrite or a broken variable; either way it resets how "
   "the engine reads those pages, so it should be a decision, not an accident. "
   "A URL shape change (`/x/` to `/x.html`) is a warning, whatever its share, "
   "when the new build does not serve the old form and no redirect covers it: "
   "the old addresses will answer 404. With cleanUrls, trailingSlash or a "
   "redirect rule it stays info.",
 "text-shrunk":
   "A page that lost more than half of its words between builds usually lost a "
   "data block or a template section, not editorial text.",
 "nosnippet-added":
   "nosnippet keeps a page in the index but out of snippets and AI answers. Added "
   "by a template, it silently removes a section from AI search.",
 "page-opened":
   "Informational: a page that was closed is open again. Worth a look when it was "
   "closed on purpose.",
 "pages-added":
   "Informational: new pages per URL template, so a generator that suddenly "
   "produced ten thousand pages is noticed before they reach the sitemap.",
 "new-finding":
   "A critical or warning finding of the ordinary check that the old build did not "
   "have: the deploy introduces it.",
 "unsupported-number":
   "A generated page that states a number absent from its own data row is not "
   "a traffic problem — it is a page that misinforms a reader who came looking "
   "for exactly that number. This is the check the rest of the package exists "
   "to support, and the reason indexgap never writes page text itself. A number "
   "the page computed from its own row — a product of two of its numbers, or a "
   "percentage of one, at least 100 — goes to `check-by-eye` with the arithmetic "
   "shown (`$4350 (= 3 × 1450 from the row?)`). The surest way is still a "
   "column with the computed value: then the generator and the check read the "
   "same cell.",
 "check-by-eye":
   "Some numbers in a page are ordinary language — “one of the first”, “two "
   "weeks or so” — and some are invented facts wearing the same clothes. The "
   "package refuses to guess between them and hands you the short list instead "
   "of silently picking.",
 "source-note":
   "Something the parser had to say aloud about the file itself: it was read as "
   "cp1251 rather than UTF-8, a few bytes were not UTF-8, the front matter was "
   "opened and never closed, a canonical could not be parsed as an address."
   " None of these is a ranking problem by itself, and each is a reason the other findings on the page may be wrong: a page read in the wrong encoding has the wrong words, the wrong title and the wrong duplicates. That is why it is a warning and why it comes first on the page's work order — fix the file, and the rest of the report becomes trustworthy.",
 "still-draft":
   "A draft that reached the sitemap is worse than a missing page: search "
   "engines index the unfinished version, and the finished one later competes "
   "with its own placeholder."
   " The mark is doing its job — it is the pipeline around it that ignored it. indexgap treats the draft flag as authoritative in both directions: a page carrying it is kept out of the sitemap and out of IndexNow, and is reported here so that the flag does not quietly hold a finished page back either.",
 "unfilled-slot":
   "The most programmatic of programmatic failures: a slot the generator did not fill. Unrendered template syntax (`{{city}}`, `{city}`, `${city}`, `%CITY%`, `{% %}`), values the code failed to produce (`undefined`, `NaN`, `null`, `None`, `[object Object]`) in the title, description, headings or JSON-LD, a bracketed dataset column name such as `[City]`, lorem ipsum — critical. An empty place in a title or heading (`Plumbers in , TX`, a title that opens with ` | Brand`) is a warning. Code blocks, scripts, TeX formulas and Markdown sources (where `{{ }}` is Hugo or Jekyll syntax) are not judged.",
 "llm-leftover":
   "A model's reply pasted in place of the text — a refusal, an \"As an AI language model\" or a \"Certainly! Here is\" preamble, a \"here is a revised version\", a reference to the model's knowledge cutoff, or a \"[Insert product name]\" placeholder. The phrases are recognised in English, Russian, Ukrainian, German, French, Spanish, Portuguese, Italian, Polish, Turkish, Arabic, Hindi, Chinese, Japanese and Korean. A warning, because an article can quote such a phrase; on a generated page it almost never does.",
 "mojibake":
   "UTF-8 read as Latin-1 somewhere in the pipeline: `CafÃ©`, `Weâ€™re`, `Ð¿Ñ€Ð¸`. A warning that names the sample, so the step that lost the encoding can be found.",
 "mixed-script-word":
   "A word typed with look-alike letters from another alphabet: a Latin `c` in a Russian word, a Cyrillic look-alike of `a` in an English word, a Latin `i` in a Ukrainian word. People do this by accident when they switch keyboard layouts; data imports do it when two sources are glued together. The page reads normally, but search does not match the word, a screen reader spells it out, and the page can look like spam to a filter. Only words whose foreign letters are all twins of the main alphabet are reported, so a hyphenated `USB-` or `Wi-Fi-` compound and a Latin brand name with a Cyrillic case ending are left alone.",
 "markdown-leftover":
   "Markdown that reached the HTML unrendered: `**bold**`, a `## Heading` at the start of a paragraph, a `[text](address)` link. It is the typical trace of a model's reply pasted into a CMS as is, and readers see the asterisks. Footnote stars, `C#`, hashtags and anything inside `<code>` or `<pre>` are not judged, and Markdown source files are not checked at all.",
 "brief-left":
   "A work order or TODO left in the published file is visible to every reader "
   "and to every crawler. It is also the clearest possible signal that the page "
   "was generated and never read."
   " The check exists because the failure is invisible to the person who caused it: a work order reads as ordinary text to whoever generated it and as unfinished work to everyone else. It fires on the markers indexgap itself writes, so a pipeline that runs brief and then publishes without clearing the briefs is caught by its own tooling rather than by a reader.",

 "noindex":
   "A page closed off from indexing earns nothing, no matter how good it is. "
   "When it happens across a template it is usually a staging flag that "
   "survived the move to production."
   " There is a second, worse version of this: the tag lands on a template and closes off every page that template produced, so the site loses a whole section without anything appearing broken. That is why indexgap reports it as critical and collapses it when it fires site-wide — a hundred identical findings would hide the single line that caused them.",
 "nosnippet":
   "Without the right to a snippet, a page can rank and still lose every click "
   "to a competitor whose result shows text. It also removes the page from AI "
   "answers, which quote snippets rather than crawl.",
 "canonical-elsewhere":
   "The page hands its accumulated weight to a different URL and drops out of "
   "the index itself. On a generated site this is nearly always one wrong line "
   "in the template, repeated across every page it produced. A copy — a print "
   "version under the page, the same name in an older version, the same text at "
   "another address — pointed at an open page of its language is only a note. A "
   "page with another name and almost no text in common is not a copy: one is a "
   "warning, several pointed at the same page are critical (the template took the "
   "address from the wrong variable), and the page keeps its other findings. "
   "A canonical naming the same page on another scheme or host (`http://`, "
   "`www.`) is a warning and leaves the page out of the sitemap; it is compared "
   "with the address most pages use in their own canonical, not with `--site`, "
   "so a site written wholly on another address gets one note instead.",
 "jsonld-mismatch":
   "Structured data that disagrees with the page: an Offer price, an aggregate rating or a review count in the JSON-LD that the visible text does not contain, in any spelling (`1,600`, `1 600`, `1600.00` are one number). Google's guidelines require markup to describe what the reader sees; on a generated site the two drift apart when the template takes the markup from one dataset column and the text from another. Ratings of individual reviews are not judged.",
 "microdata-mismatch":
   "The same check as `jsonld-mismatch`, for microdata and RDFa: an Offer `price`, `lowPrice` or `highPrice` whose value sits in an attribute — `<meta itemprop=\"price\" content=\"999\">`, `<span property=\"schema:price\" content=\"16.99\">` — and that the visible text does not contain in any spelling. Only search engines read the attribute, so it drifts from the price shown beside it when a theme takes the two from different fields. A price written as the element's own text is visible by definition and is not judged; neither is a property outside an `itemscope`, `typeof` or `vocab` element, or inside `<template>` or `<noscript>`. A number the page's JSON-LD also gives is left to `jsonld-mismatch`.",
 "hub-missing-links":
   "A section page — `/plumbing/` — that does not link to some of the pages under it. They are found only through the sitemap or a stray link, and the section passes them none of its weight. A link counts from the section page itself and from the listing pages it leads to, at any size: its pagination (`/plumbing/page/2/`, `/plumbing-2/`), the letters of an alphabetical index, and deeper pages whose links inside the section go mostly to its pages. A \"nearby\" block on the section's own pages does not count: it sits on every page of a programmatic site and would hide a section page that links two of twenty. One finding per section, naming the pages it misses.",
 "hreflang-in-body":
   "`<link rel=\"alternate\" hreflang>` placed in `<body>` — usually a language-switcher component that prints the alternates where it renders. Search engines read hreflang only from `<head>` (or the sitemap, or HTTP headers), so these links are not counted as alternates at all, and the reciprocity checks see the page as having none.",
 "noindex-group":
   "Several branches of one section closed with noindex as a whole: three or more of them (`/visa/alpha/`, `/visa/beta/`, …), each at least 90% closed and at least three pages, twenty or more pages in all, while most branches beside them stay open. That is one template rule — a catalogue closing the entries it has no reviewed text for — and it was a hundred critical `noindex` findings in a row. Now it is one critical finding at the section, and the pages' own `noindex` becomes info. A sitemap that leaves all of them out — `--sitemap`, or the build's own `sitemap.xml` — turns it into info: closed and unlisted is a decision.",
 "duplicate-risk":
   "A template whose pages are within five points of the near-duplicate threshold: five or more pages that differ in one path segment (`/rent/*/deposit/`) and match each other by 75–79%. Below the threshold each pair is only a `similar` note, so the risk is spread over dozens of notes; one edit to the shared text and the whole group becomes critical at once. One warning per template, listing its pages. The margin and the page count are `duplicate_risk_margin` and `duplicate_risk_pages` in the `checks` settings.",
 "stale-year":
   "The same past year in the headings of a whole section: \"Best plumbers in Austin 2024\", \"…in Boston 2024\", \"…in Dallas 2024\" in 2026 — the heading template nobody updated in January. One page with a year in its title says nothing on its own (\"2019 Honda Civic\", \"The Batman (2022) review\", \"Paris Olympics 2024\" are about that year), so the finding needs five or more pages and at least a third of the section sharing the year. Ranges that reach the current year (\"2025–2026\", \"2025/26\"), starting points (\"since 2015\") and pages dated in that same year are not counted. One finding per section.",
 "title-h1-mismatch":
   "The title and the H1 share no word once the brand segment and stop words are set aside. Search engines rewrite titles that do not match the page, and a generator that fills the two from different fields is the usual cause. Info: sometimes it is a deliberate choice.",
 "no-og":
   "No og:title or og:image on a built page. Search does not use them, but every share of the page in a messenger or a social network does, and a programmatic site is shared page by page. Info, collapsed when the template lacks them everywhere.",
 "no-viewport":
   "No `<meta name=\"viewport\">`: the page renders as a shrunken desktop on a phone. Google indexes the mobile version, so this is a warning, and on a generated site it is one line in the template.",
 "heavy-html":
   "An HTML file over 2 MB. Googlebot reads the first 2 MB of a supported file and indexes what it has read — Google's own documentation, updated 2026-02-03. Hydration payloads embedded in the page are the usual cause on modern frameworks.",
 "heavy-images":
   "Images over 1 MB anywhere in the build — one site-level finding with the heaviest named. They do not stop indexing, but they are most of the weight a phone downloads. Pages whose inline `data:` images (in `<img src>`, `srcset`, `<picture><source>` or a `style` background) add up to more than 1 MB after decoding are named in the same finding with their size: that weight comes with every page view and is never cached on its own. Small inline icons and SVG sprites stay quiet.",
 "dataset-unbound":
   "The dataset was given, but fewer than half of the pages were bound to its rows \u2014 so the numbers on the rest were never checked against anything, and a clean fact check means nothing. A page is bound by `keyword:` in its front matter, by `<meta name=\"keyword\">`, by a `slug`/`url`/`path` column in the dataset matching its address, by its folder name, or by its title. The run also lists the dataset rows that have no page at all: a generation failure or a filter.",
 "wrong-link-form":
   "A link that reaches a page of the build only because the checks forgive the difference: `/Blog/Tag/` for `blog/tag/`, `/about.html` for `about/index.html`, `/faq/` for `faq.html`. GitHub Pages, S3 and nginx on Linux are case-sensitive and map URL forms by fixed rules: a folder page is served at `/about/` and `/about`, a flat file at `/faq.html` (and at `/faq` on GitHub Pages, Netlify and Cloudflare), and every other form is a 404. A rule in `_redirects`, `netlify.toml` or `vercel.json` that catches the link, or `cleanUrls` / `trailingSlash` in vercel.json, silences it.",
 "canonical-form":
   "A canonical that names the page itself, but in a URL form its file does not have: `/about/` for `about.html`, `/a.html` or `/a` for `a/index.html`. The page keeps that address — it goes into the sitemap and hreflang, and links written the same way are not flagged — so the one place to see the mismatch is here. On GitHub Pages, S3 and nginx `/about/` for a flat file and `/a.html` for a folder page are a 404; `/a` for a folder page is a redirect to `/a/` on GitHub Pages, Netlify, Cloudflare Pages, S3 and nginx, so the canonical and every sitemap entry point at a redirect. Usually it is the generator's trailingSlash setting disagreeing with its output format. `cleanUrls` / `trailingSlash` in vercel.json, a redirect rule that catches the address, `cleanUrls` / `trailingSlash` in firebase.json, and builds served by an app server (`.next/server/app`) silence it; a vercel.json or staticwebapp.config.json silences the `/a` case, since those hosts serve a folder page without the slash.",
 "broken-link":
   "A link into a section of the build that points at a page the build does "
   "not have is a 404 on the live site. On a generated site it is usually a "
   "template linking to a data row that a filter kept out of generation — one "
   "line in the template, repeated on every page. Links to assets, feeds and "
   "sections not present in the checked directory are not judged.",
 "broken-image":
   "An image the page refers to — `<img src>`, a `srcset` candidate, `<picture><source srcset>`, "
   "a `<video poster>` or a `<link rel=icon>` — that is not in the build. The address is resolved "
   "the way links are: against `<base href>`, with percent-encoding decoded and the query string "
   "dropped. One warning per page, naming the first few. Images on other hosts, `data:` and "
   "`blob:` addresses, template placeholders and addresses without an image file extension "
   "(`/api/og?title=…`) are not judged; for `/_next/image?url=…` and similar optimizer endpoints "
   "the source in the parameter is checked. Builds that do not hold the site's images at all — "
   "`.next/server/app`, an `indexgap fetch` mirror, a source repository — are skipped, as are "
   "addresses outside the `--site` path and paths a redirect rule catches. A build that holds "
   "no image file at all, while none of the referenced images resolve, gets one load note "
   "instead of a warning per page: the HTML was most likely copied without its images.",
 "redirect-home":
   "A redirect stub (meta refresh, a one-line JavaScript redirect or a Next.js "
   "NEXT_REDIRECT page) whose target is the home page. Google treats a removed "
   "page redirected to the home page as a soft 404, so the old address keeps "
   "nothing. It is a warning when the stub still carries the text of a page — "
   "usually a template that put the redirect on every page of a section — and "
   "info for an empty alias.",
 "orphan":
   "A page nothing links to is discovered only through the sitemap, crawled "
   "rarely, and treated as unimportant — because in the site's own structure it "
   "demonstrably is. A page whose only inbound links use a form the build does "
   "not serve (`/a.html` for `a/index.html`, `/b/index.md`) is reported as a "
   "warning: on GitHub Pages, S3 and nginx those links are 404s, unless the host "
   "redirects them.",
 "unreachable":
   "Being in the sitemap is a request; being reachable by links is the answer. "
   "A page a crawler cannot walk to from the home page competes for budget it "
   "will not get. Links on pages that robots.txt closes do not count: the "
   "crawler never reads those pages, so it never sees their links. A page "
   "reached only through links in a form the build does not serve is a warning.",
 "deep":
   "Every click of depth costs crawl frequency. Pages buried far from the home "
   "page get revisited slowly, so their updates reach the index late.",
 "js-shell":
   "The HTML a crawler receives contains no text at all — the page is drawn "
   "later by JavaScript. Search engines may render it eventually; the crawlers "
   "behind AI answers largely do not, and they see an empty document. The fix "
   "depends on the stack, so the finding carries the one for the stack IndexGap "
   "detected — a server component in the Next.js App Router, SSR or prerendering "
   "in Nuxt, prerendering a Vite single-page app — next to the generic advice.",

 "thin":
   "A page with too little text has nothing to rank on and little reason to "
   "exist separately from its neighbours. The honest fixes are to fill it out "
   "or to merge it — padding it with filler makes the page worse and the "
   "problem invisible.",
 "low-uniqueness":
   "When most of a page repeats its template, the part that could rank is the "
   "small remainder. A set of such pages competes against itself for the same "
   "query while none of them says anything the others do not.",
 "template-skeleton":
   "The same headings in the same order across many pages tell a reader — and "
   "a ranking system — that the pages were stamped out. Structure that follows "
   "each row's own data is both better reading and better evidence of effort. "
   "The share is measured across the site and within the group's own section: "
   "twenty stamped `/rent/` pages are reported even when seventy blog posts with "
   "their own headings sit beside them. Flat addresses form a section by a shared "
   "start (`/rent-berlin/`) or a shared end (`/berlin-rent/`). Bare addresses "
   "(`/berlin/`) count as a section only for one exact skeleton of three or more "
   "headings shared by at least five pages that make up a clear majority of "
   "their level, not counting pages that form their own slug section such as "
   "`/post-1/` … `/post-20/`.",
 "same-opening":
   "The opening paragraph is what gets quoted, previewed and read first. When "
   "it is identical across pages, every one of them makes the same first "
   "impression, and none of them answers its own query. Like the heading "
   "skeleton, it is measured within the section as well as across the site.",
 "near-duplicate":
   "Near-duplicates are a group problem: a single page out of a cluster of "
   "twenty cannot be fixed alone. When the pages target different queries "
   "(one per city or model), the fix is each page's own data, not a canonical: "
   "a canonical would hide the pages the site was built for. When the query is "
   "the same, keep one page and redirect the rest to it. In a group of thirty "
   "or more near-duplicates a new page is compared with one page of the group "
   "rather than with every member, so large clone groups cost linear time. "
   "The finding then names the group: the JSON keeps its first ten addresses in "
   "`subject` and the full count in `subject_total`, and lists the group once in "
   "`duplicate_groups` (id, size, members) instead of every pair in `duplicates`.",
 "similar":
   "Weaker than a near-duplicate, but the same shape. Worth reading as a "
   "warning that two keywords with the same intent produced two competing "
   "pages.",
 "long-paragraph":
   "A block that runs long is hard to quote, and quoting is how AI search "
   "surfaces a source. Shorter paragraphs also survive the narrow column of a "
   "phone screen, which is where most of the traffic reads them."
   " The threshold is not a style rule, it is about extraction. A retrieval system takes a passage whole or cuts it, and when it cuts, the sentence that carried the answer can end up split from the sentence that qualified it. Paragraphs sized to be quotable are the cheapest insurance against being quoted wrongly.",

 "no-title":
   "The title is the strongest on-page signal there is, and the line a person "
   "actually clicks. A page without one is represented in search results by "
   "whatever the engine invents for it.",
 "title-short":
   "A very short title leaves the strongest field on the page mostly empty — "
   "room that could carry the query the page was built for.",
 "title-long":
   "A title past the display limit gets cut, and what gets cut is the end — "
   "often the part that distinguishes this page from its neighbours.",
 "duplicate-title":
   "Identical titles across pages make them indistinguishable in results and in "
   "the index. At scale this is a template that never learned to use the row it "
   "was given.",
 "no-description":
   "Without a description the engine writes its own from page text. Sometimes "
   "that is fine; on generated pages it usually surfaces boilerplate, because "
   "boilerplate is what the page has most of.",
 "description-length":
   "A description far outside the usual range is either truncated or too thin "
   "to earn the click. It does not affect ranking directly — it affects whether "
   "the ranking is worth anything.",
 "duplicate-description":
   "The same description on many pages wastes the one piece of copy written "
   "specifically to differentiate them in the result list.",
 "no-h1":
   "The H1 states what the page is about in the page's own words. Without it "
   "the engine falls back to guessing from structure that may not exist.",
 "many-h1":
   "More than one H1 leaves the page's subject ambiguous. Usually it means a "
   "template heading and a content heading were both promoted.",
 "no-headings":
   "A page with no headings is a wall of text: unscannable for a reader and "
   "structureless for anything trying to extract an answer from it.",
 "no-structure":
   "Lists and tables are what get lifted into rich results and AI answers, "
   "because they are the parts of a page whose meaning survives being taken out "
   "of it.",
 "img-no-alt":
   "Alt text is what a screen reader announces and what image search indexes. "
   "On a generated page it is also usually generated — which means it is either "
   "written once properly or missing on every page at once.",
 "fact-drift":
   "The same page in two languages quoting two different prices or percentages. "
   "A translation made from an older version of the page, or a number retyped by "
   "hand, and the reader of each version sees only their own. Compared only "
   "within one currency, so a version that deliberately shows local prices is "
   "not a drift: `S$`, `HK$`, `R$`, `RM` and `Rp` are their own currencies, and "
   "prices converted under the same `$` sign (all of them off by one factor) are "
   "read as localisation. Currency and percent words are read in Persian, Urdu, "
   "Bengali, Hindi, Thai, Hebrew, Ukrainian, Japanese, Chinese and Korean too, and "
   "a list such as \"29, 49 and 149 dollars\" gives every number its unit. A "
   "translation with clearly more prices than the original is a different text "
   "and is not compared; closed translations are left out.",
 "lang-text-mismatch":
   "The script is right and the language is not: English text under lang=\"de\", "
   "Indonesian under lang=\"ms\", Arabic under lang=\"fa\". It is how an untranslated "
   "page looks on a multilingual pipeline — the template was translated, the body "
   "was not. Detected by common function words, and only when one language clearly "
   "leads; otherwise the check stays silent."
   " Since 1.33 the package knows 145 languages (indexgap/data/languages.json): about 120 "
   "by function words in the Latin, Cyrillic, Arabic, Devanagari, Bengali, Hebrew and "
   "Ethiopic scripts, the rest by a script only one of them uses (Korean, Japanese, Thai, "
   "Georgian, Armenian, Greek, Khmer, Lao, Burmese, Sinhala and the South Indian scripts). "
   "Written standards that read as one (Croatian, Bosnian and Serbian; Chinese and "
   "Cantonese; Bokmål and Nynorsk) are never reported against each other. For Chinese "
   "it also compares the characters with the region: zh-TW, zh-HK or zh-Hant over "
   "Simplified characters, or zh-CN over Traditional ones, is a version nobody adapted.",
 "img-alt-filler":
   "An alt that says “image”, “фото”, “صورة” or IMG_2034.jpg is worse than it "
   "looks: it passes a presence check while telling a screen reader and image "
   "search nothing. On a generated site it is one template value repeated on "
   "every page, so one fix clears it everywhere.",
 "img-alt-language":
   "A Russian, Arabic or Japanese page whose image alts are in English is a "
   "template nobody translated. The page's lang tells assistive technology and "
   "search engines which language to expect; the alt contradicts it.",
 "vague-anchor":
   "“Read more” tells neither a reader nor a crawler what is on the other side. "
   "The anchor is one of the few places where you get to say what a page is "
   "about from outside the page.",

 "translations-parked":
   "A common way to ship translations before they are ready: close them with "
   "noindex and point their canonical at the original. It is a reasonable "
   "holding pattern and a dangerous resting place — the pages stay out of "
   "search in every market they were built for, and nothing on the site looks "
   "broken. On a live ten-language catalogue this one rule covered 1,408 pages "
   "in nine languages, two and a half months after it was introduced as "
   "temporary for two of them."
   " Reported page by page it produced 9,722 findings across seven checks — "
   "nine tenths of the report — and the one thing worth knowing drowned in its "
   "own consequences. So it is reported once, with a count per language, and "
   "the question it actually raises: which of these translations are ready to "
   "open? The pages that are not ready should also stop declaring hreflang, "
   "because a cluster that calls them equal versions while their canonical "
   "calls them duplicates leaves the choice to the search engine.",
 "hreflang-missing":
   "The site has versions in several languages and this page does not say so. "
   "Search engines then treat the versions as competitors rather than "
   "alternatives, and may show the wrong one to the wrong country.",
 "hreflang-no-self":
   "An hreflang cluster must include the page it sits on. Without the "
   "self-reference the cluster is invalid, and engines are entitled to ignore "
   "the whole set.",
 "hreflang-no-return":
   "hreflang has to be mutual: if A claims B, B must claim A. A one-sided "
   "declaration is discarded, so the work of adding it earns nothing. The return "
   "link has to name the exact address: one that points at the http:// or www. "
   "variant of the page, while the rest of the site's links use another scheme "
   "or host, names a redirect, not the version, and is reported too.",
 "hreflang-bad-code":
   "An alternate with an empty or malformed href is a broken link inside the "
   "signal that is supposed to hold the language versions together. So is an "
   "href in a form the build does not serve: `/de/a` for `de/a/index.html` is a "
   "redirect, `/de/a/` for `de/a.html` is a 404 on GitHub Pages, S3 and nginx, "
   "and `/de/a/index.html` next to a canonical `/de/a/` is a copy. Hosting "
   "settings that serve the form (cleanUrls, trailingSlash, redirect rules) "
   "keep it quiet."
   " The code itself is checked the way Google reads it: a language from ISO 639-1, an "
   "optional script from ISO 15924 (zh-Hans, sr-Latn) and an optional country from "
   "ISO 3166-1 alpha-2. Google says other codes are not supported, so es-419 (a UN region) "
   "is reported with the countries to list instead, en-UK and en-EU with what UK and EU "
   "are not, country codes in the language slot (jp, cn, dk, gr) with the language meant, "
   "withdrawn codes (iw, in) with their successors, and three-letter codes (fil, yue) "
   "with the ISO 639-1 code where one exists. When zh-Hans and zh-CN (or zh-Hant and "
   "zh-TW) lead to different pages, a note says they are the same readers.",
 "hreflang-unknown-target":
   "The cluster points at a URL that is not among the pages found. Either a "
   "version was removed and the template still declares it, or the addresses "
   "drifted apart.",
 "hreflang-conflict":
   "Every code in a cluster names one version, and every version has one code. "
   "Two addresses under the same code (or two x-default links), or a page that "
   "calls itself `en` while its siblings call it `fr`, is a contradiction, and "
   "search engines may ignore the annotations involved.",
 "hreflang-relative":
   "Search engines require fully qualified alternate URLs, with scheme and "
   "host. A root-relative href such as `/de/a/` may be ignored. The package "
   "names it, and checks the cluster as the browser would resolve it.",
 "hreflang-lang-mismatch":
   "The declared language does not match the language the page is actually "
   "written in. This is the failure that sends a Spanish reader to an English "
   "page and counts as a correct result."
   " Some valid language codes look like countries: kr is Kanuri, not Korea; si is "
   "Sinhala, not Slovenia; se is Northern Sami, not Sweden; uk is Ukrainian. When the "
   "page text is clearly in the country's language, the finding names the code to use "
   "(ko-KR, sl-SI, sv-SE, en-GB).",
 "rtl-no-dir":
   "The page is in a right-to-left language — its `<html lang>` is Arabic, Persian, Urdu, "
   "Pashto, Sindhi, Uyghur, Sorani Kurdish, Hebrew, Yiddish or Dhivehi, or it has no `lang` "
   "and at least 200 letters of its main text, eight in ten of them in Arabic, Hebrew, "
   "Thaana, Syriac or N'Ko script — and neither `<html>` nor `<body>`, `<main>`, "
   "`<article>`, `<section>` or a `<div>` carries `dir=\"rtl\"` (or `dir=\"auto\"`), no "
   "CSS sets `direction: rtl` and no script sets the direction on load. Without it the "
   "browser lays the text out left to right: the full stop and brackets land on the wrong "
   "side, a number, a price or a Latin brand name in the middle of a sentence reorders the "
   "words around it, and lists and tables hug the left edge. Search engines do not rank by "
   "`dir`; readers who bounce back to the results do. An explicit `dir=\"ltr\"` on "
   "`<html>` of such a page gets its own wording. Markdown sources are not judged: the "
   "direction belongs to the template.",
 "lang-script-mismatch":
   "The page declares one language in `<html lang>` and is written in a script that language does not use: Chinese text under `lang=\"en\"`, Korean under `en-US`. Search engines and screen readers trust `lang`, and so do hreflang checks and the per-language thresholds of this package. Only the main text counts — menus, footers and code samples do not — and the finding needs at least 200 letters, eight in ten of them in the other script, so a bilingual page stays silent. Languages written in two scripts (Serbian, Azerbaijani, Uzbek) are judged only with a script subtag such as `sr-Latn`. A whole site with the wrong `lang` is one template line and is reported once.",
 "hreflang-canonical-conflict":
   "The canonical points at another language while hreflang says the versions "
   "are equals. The two signals contradict each other, and the engine resolves "
   "the contradiction however it likes.",
 "hreflang-target-blocked":
   "The cluster points at a page that is closed from indexing. The link is "
   "there, the destination cannot be used, and the cluster is weaker for it.",
 "hreflang-static-cluster":
   "Many pages declaring one identical set of alternates means the block was "
   "hard-coded into the template instead of being built per page. It is right "
   "for the page it was copied from and wrong for every other.",

 "no-question-headings":
   "AI search retrieves passages, not pages, and a heading phrased as a "
   "question is the clearest boundary a passage can have. This is the cheapest "
   "structural change with a direct effect on being quoted.",
 "no-answer":
   "If the opening paragraph does not answer the page's own question, there is "
   "nothing on the page that can be lifted as an answer — regardless of how "
   "good the rest is.",
 "answer-short":
   "An answer too short to stand on its own gets quoted without its context and "
   "reads as incomplete wherever it lands.",
 "answer-long":
   "A long opening block does not get quoted whole; it gets cut, and you do not "
   "choose where.",
 "answer-preamble":
   "“In this article we will look at…” is a run-up, not an answer. AI search "
   "quotes the beginning, so the beginning has to be the substance.",
 "jsonld-no-type":
   "A JSON-LD block without @type parses but says nothing: a search engine has "
   "no way to know what the object is meant to describe, so the markup costs "
   "you bytes and returns nothing.",
 "jsonld-broken":
   "Structured data that does not parse does not exist as far as a search "
   "engine is concerned — with the added cost that you believe it is there.",
 "jsonld-faq-invisible":
   "Marking up questions that are not in the visible text is against every "
   "engine's guidelines and is the kind of thing that gets rich results "
   "withdrawn from a whole site.",
 "no-author":
   "An identified author or organisation is the part of E-E-A-T a page can "
   "actually carry. On generated pages it is usually absent for the whole "
   "template at once.",
 "no-date":
   "A machine-readable date is how freshness is judged. Without one the page is "
   "undated, and undated tends to be read as old.",
 "ai-crawler-blocked":
   "The crawlers behind AI answers are blocked in robots.txt. That may well be "
   "deliberate — the point is that it should be a decision, taken knowingly, "
   "rather than a line inherited from a template."
   " The level follows what the block costs. An AI-search crawler (OAI-SearchBot, PerplexityBot, Claude-SearchBot, Bingbot) is critical: the site drops out of that engine's answers. Google-Extended and YandexAdditional are warnings: they leave ordinary search alone (Google Search and AI Overviews, Yandex Search) but take the site out of an assistant's answers, Gemini's grounded answers for the first and Alice AI's for the second. Google-Extended is often blocked as a training opt-out, and that is only half of what it does. Training-only crawlers (GPTBot, ClaudeBot, CCBot, Meta-ExternalAgent, Applebot-Extended) are info.",
 "yandex-additional-blocked":
   "robots.txt has a YandexAdditional group with Disallow: /. YandexAdditional is not a "
   "crawler of its own: Yandex fetches pages with YandexBot, and this token decides whether "
   "they may be used in Alice AI's answers and in Yandex's quick answers. Yandex Search is not "
   "affected, so the loss is easy to miss: the site ranks as before and simply never appears "
   "in the assistant's answers."
   " It used to be one of the cases of ai-crawler-blocked; since 1.33 it is its own finding "
   "and ai-crawler-blocked is not raised again for the same line, so one rule is never counted "
   "twice. A deliberate block belongs in ignore, where it is still counted and written to the "
   "JSON.",
 "google-ai-language-unconfirmed":
   "Google's AI answers do not exist in every language. AI Overviews and AI Mode are "
   "listed per language on Google's help pages, and a site whose pages are in a language "
   "outside those lists is competing for an answer box that is never shown. doctor counts "
   "the site's page languages (the declared lang, or the text when lang is missing) and "
   "prints, for each, the month AI Overviews and AI Mode were confirmed for it in "
   "indexgap/data/google_ai.json."
   " Since 2.1 the lists in that file are copied in full from the availability sections of "
   "both help pages (98 language names, 248 countries and territories), with the date they "
   "were read. Google changes those lists without announcements, so the finding is info and "
   "only says the language was not on the help page on that date; check the help page before "
   "acting on it. With \"markets\" in indexgap.json, doctor also names the project's "
   "markets where neither feature is listed. It promises nothing about citations or rankings.",
 "market-engine-missing":
   "indexgap.json names the project's markets (\"markets\": [\"RU\", \"KZ\"]), and in one "
   "of them an index serves 10% of searches or more, yet the doctor run has no export from "
   "that index's console. In Kazakhstan Yandex is about 28% of search, in Russia about 70%; "
   "Yahoo and DuckDuckGo show Bing's index, so in the United States Bing's console covers "
   "about 15%. Without the export, everything the funnel says about indexing is about Google "
   "alone."
   " Shares come from indexgap/data/markets.json (StatCounter, with the month of each country) "
   "and are counted per index, not per brand. The finding says nothing about rankings or "
   "traffic: it only names the console whose data is missing. indexgap markets prints the "
   "consoles each market needs.",
 "content-signal-blocks-ai-answers":
   "A Content-Signal line in robots.txt says ai-input=no for every agent (User-agent: *) "
   "or for an AI crawler's own group. Content Signals (contentsignals.org, launched by "
   "Cloudflare in September 2025 and written into the robots.txt Cloudflare manages for a "
   "site) split permission three ways: search (a search index with links and short "
   "excerpts), ai-input (putting content into an AI model at answer time: retrieval, "
   "grounding, AI search answers) and ai-train (training or fine-tuning). ai-input=no asks "
   "crawlers that honour the signals not to use the site in AI answers, which for AI "
   "visibility is the same as blocking the AI-search bots."
   " It is critical for User-agent: * and for an AI-search crawler's group (OAI-SearchBot, "
   "Claude-SearchBot, PerplexityBot, Bingbot, MistralAI-Index), a warning for other AI "
   "agents. A crawler whose group already closes the whole site with Disallow is reported "
   "once, as ai-crawler-blocked or robots-blocks-all. ai-train=no on its own is a "
   "training decision, not a finding: it goes into the notes, and so does the experimental "
   "use= field (immediate, reference, full) that Cloudflare started testing in 2026. "
   "Signals are a preference, not a block; enforcement is a CDN or WAF rule. On a site "
   "behind Cloudflare the line is usually added by the managed robots.txt, so the build may "
   "not have it: doctor --probe-robots reads the live file.",
 "content-signal-blocks-search":
   "A Content-Signal line in robots.txt says search=no for every agent or for a search "
   "engine's own group. In the Content Signals Policy, search means building a search "
   "index and showing links and short excerpts in results, so search=no asks search "
   "engines that honour the signals to leave the site out altogether. It is almost always "
   "a mistake made while trying to opt out of AI: that is ai-train=no (training) or "
   "ai-input=no (AI answers), with search=yes."
   " It is critical for User-agent: *, Googlebot and Bingbot, a warning for other search "
   "engines and AI-search crawlers. A group that Disallow already closes is not reported "
   "twice.",
 "index-uncovered":
   "One of the project's indexes is red in indexgap engines: not one fact of access to it is "
   "confirmed by the run (a console export, the index's main bot allowed by robots.txt, the "
   "bot in the logs, measured answers), or its main bot is blocked in robots.txt, or the CDN "
   "refuses it. Indexes, not interfaces: ChatGPT, Copilot, DuckDuckGo and Yahoo take pages "
   "from Bing's index, Gemini and AI Overviews from Google's, so one red index hides every "
   "interface on top of it. Global indexes (Google, Bing, Brave, Perplexity, xAI, Apple, Meta) "
   "always count; regional ones (Yandex, Naver, Seznam, Staan, Baidu) when the project's "
   "markets give them a share."
   " It is a warning for global indexes and for regional ones with 10% of searches or more in "
   "a project market, info otherwise. The registry is indexgap/data/engines_map.json. The "
   "finding is about access to the index, not rankings or citations in it.",
 "no-measure":
   "The project's indexes have interfaces whose answers can be measured (ChatGPT, Gemini, "
   "Claude, Perplexity, Grok, Alice AI through indexgap cite, Copilot through Bing's AI "
   "Performance export), and the run has no such measurement for them. Without it nothing "
   "says whether those interfaces cite the site; the finding lists the indexes once per "
   "project.",
 "indexnow-missing":
   "The project has an indexgap.json, but IndexNow is not set up for it: there is no key under "
   "\"indexnow\" in indexgap.json and no key file (a file named <key>.txt that contains the key) "
   "in the publish directory, public/ or static/ next to the config, or the pages directory. "
   "A second form fires when the key is recorded but its file is missing: a submission would "
   "then be refused with 403, because the participants check the key at "
   "https://your-site/<key>.txt. Without IndexNow, Bing (and through it Copilot, DuckDuckGo "
   "and Yahoo), Yandex, Seznam and Naver learn about new and changed pages only when they next "
   "crawl. The finding is raised by indexgap doctor for a project with indexgap.json and by "
   "indexgap portfolio for every project, so a portfolio shows at once which sites have no key. "
   "It looks only at local files: nothing is fetched, and it says nothing about rankings. Each "
   "domain needs its own key; a key copied from another project gets 403.",
 "price-not-text":
   "A pricing page (the last URL segment is pricing, prices, plans, цены, тарифы or "
   "стоимость) whose raw HTML has no price at all. The plan table is drawn by a "
   "script or shipped as an image, and the crawlers behind AI answers run no "
   "JavaScript and read no images — so when someone asks what the product costs, "
   "the answer is built from third-party pages, often old ones."
   " Prices are recognised the same way the fact check recognises them, in every script it knows: a currency sign, code or word before or after the number, or a billing period (\u201c29 / mo\u201d, \u201c490 в месяц\u201d). Only whole URL segments count, so a blog post about setting prices is not a pricing page, and pages under blog, docs or help sections are skipped; a segment of plans alone needs a title or H1 that talks about prices. A page that is an empty JavaScript shell is reported once, as js-shell, not again here.",
 "no-source-field":
   "A click from an AI assistant often arrives with no referrer at all: links opened from the "
   "ChatGPT app land in Direct or Unassigned, and Alice sets no UTM tags. Analytics cannot "
   "tell those visits apart; the person filling in the form can, if the form asks."
   " Reported only by <code>indexgap check --forms</code>, once per page. A lead form is a <code>&lt;form&gt;</code> with a contact field (type email or tel, or a name, id, placeholder or autocomplete that says email, phone, телефон, WhatsApp or Telegram) and at least two fields to fill in, or a single phone field (a call-back form). Left alone: search forms (role=search, type=search, a lone q, s or query field), login forms (any password field), a single email field and two-field forms that say subscribe, newsletter or рассылка, and comment, cart and checkout forms. A field counts as the source question when its name, id, placeholder or label says source, referral, how did you hear, откуда вы узнали or источник, or when a select offers at least two AI assistants. Hidden fields such as utm_source do not count: they ask the browser, not the person. Forms inside template and noscript, and forms a script draws after load, are not seen. <code>indexgap analytics --form</code> prints a ready field.",
 "cn-blocked-asset":
   "A Chinese-language page (zh-*) loads something from a host that does not load from "
   "mainland China: Google Fonts, Google Tag Manager or Analytics, reCAPTCHA, a YouTube "
   "embed, and the other hosts in indexgap/data/cn_blocked_hosts.json, which carries its "
   "source and the date it was compiled. The page either waits for the host until the "
   "browser gives up or renders without it, and a form behind reCAPTCHA cannot be sent at "
   "all. Links to those hosts, JSON-LD sameAs and preconnect hints are not counted: only "
   "what the browser actually loads. Self-host the fonts and the analytics on your own "
   "domain. This is a readiness check: fixing it does not promise any position in Baidu.",
 "cn-host-risk":
   "Read only from the response headers that doctor --probe-bots already fetched (x-vercel-id "
   "or server: Vercel); without that flag nothing goes over the network. Vercel does not "
   "guarantee availability from mainland China, and in a public thread of 21.11.2026 the "
   "Baidu crawler got socket errors on a Vercel site while Google and Bing got through. "
   "Before putting money into Chinese content, run the crawl diagnosis (抓取诊断) in Baidu "
   "Search Resource Platform; if it fails, a static mirror in Hong Kong or Singapore on your "
   "own domain is the usual way out. It is a note, not a verdict: many Vercel sites are "
   "reachable.",
 "baidu-not-verified":
   "No page carries the baidu-site-verification meta tag and the build has no "
   "baidu_verify_*.html file. Without a verified site there is no crawl diagnosis, no index "
   "report and no link push. A site verified through a CNAME record leaves no trace in the "
   "build, so the note can be ignored in that case.",
 "zh-hreflang-missing":
   "A Chinese page on a multilingual site names no other language version in hreflang, and "
   "the general hreflang-missing check has not already said so for this page. Baidu does "
   "not document hreflang support and reads the language from the page itself; hreflang "
   "matters for Google and Bing, which serve Chinese-speaking readers outside the mainland "
   "and need it to keep zh-CN and zh-TW versions apart from each other and from the "
   "original. On a site with only Chinese pages the check stays silent.",
 "baiduspider-blocked":
   "robots.txt keeps Baiduspider out of the Chinese pages, through its own group or through "
   "the * group it falls back to. The rules are read by the same parser as every other "
   "robots.txt check, longest match first. Critical when no Chinese page is open to it, a "
   "warning when only some are. On a site without Chinese pages, doctor --market CN checks "
   "every open page instead.",
 "bot-blocked-cdn":
   "doctor --probe-bots opens the home page once as a plain browser and once as every bot whose "
   "full User-Agent its vendor documents (indexgap/data/bots.json: OpenAI, Anthropic, "
   "Perplexity, Mistral, Meta, Googlebot, bingbot, Baiduspider). The browser gets the page and "
   "the bot gets 401, 403, 429, 503 or a challenge page (cf-mitigated, \u201cJust a moment\u2026\u201d): "
   "something in front of the site, not robots.txt, turns the bot away, and the index it feeds "
   "never sees the pages. Since 2025 Cloudflare blocks AI crawlers by default, so this is "
   "common on sites that never chose it."
   " A warning for search, AI-search and assistant bots, info for training bots. The request "
   "comes from your own address with a substituted User-Agent, and CDNs recognise real bots by "
   "IP, so the result can be wrong both ways: confirm it in the CDN or firewall log, or with "
   "indexgap crawlers --import cloudflare. When the browser is refused too, nothing is "
   "reported: there is nothing to compare with.",
 "ai-never-crawled":
   "indexgap crawlers --import reads Cloudflare Logpush, an Ahrefs Bot Analytics API export or "
   "the server's access log and compares the visits with the site's pages (from --sitemap or "
   "the build with --site). A page that no AI-search bot (OAI-SearchBot, Claude-SearchBot, "
   "PerplexityBot, MistralAI-Index\u2026) and no assistant acting on a person's request "
   "(ChatGPT-User, Claude-User, Perplexity-User\u2026) ever received is not in the pool those "
   "answers draw from. Training crawlers do not count: they do not decide today's answers."
   " The finding covers only the period the export spans, and a page fetched with an error "
   "(4xx or 5xx) counts as not received. Ahrefs rows carry no status, so there every visit "
   "counts. It says nothing about rankings or citations, only that the page was never read.",
 "lastmod-fake":
   "At least 90% of the addresses in a sitemap of ten or more share one lastmod, "
   "and it is either a timestamp down to the second or the day the sitemap file "
   "itself was written (for a sitemap read over the network, the day it was read). "
   "Both mean the build stamps the date, not an edit — and an "
   "engine that sees every page \u201cupdated\u201d on every deploy stops reading "
   "lastmod at all, including on the pages that really changed."
   " The same bare date on every address on some other day can be honest (a site launched in one day), so it is left alone, as are sitemaps with fewer than ten addresses. `check` reads the sitemap from --sitemap, or the sitemap.xml of the build; `doctor` reads --sitemap. A sitemap built by `indexgap sitemap` takes lastmod from the content hash, so it can only trip this on a first run, before any history exists.",

 "robots-blocks-page":
   "A page in the build that robots.txt does not let Googlebot crawl. The rules are matched the way Google matches them: the agent's own group beats `*`, the longest matching rule wins, `Allow` wins a tie, `*` and `$` work. Such a page cannot be read, so its text, canonical and even its noindex are invisible \u2014 it can still be indexed as a bare URL from links. Pages already closed with noindex and a whole-site block (reported once as `robots-blocks-all`) are not repeated here.",
 "robots-blocks-all":
   "Disallow: / for every agent closes the entire site to every search engine. "
   "It is almost always a staging file that was deployed to production."
   " This is the single most expensive finding in the package, and the easiest to miss: the site keeps building, deploying and passing every other check while earning nothing at all. It is reported once, at site level, because there is exactly one file to fix and reporting it per page would bury it under everything else.",
 "robots-no-sitemap":
   "The Sitemap line in robots.txt is the one place every crawler looks without "
   "being asked. Leaving it out means relying on each engine being told "
   "separately."
   " Submitting a sitemap through each search engine's own panel works, and stops working the moment a new engine matters or an account changes hands. The line in robots.txt is the version that keeps working without anyone remembering it, and it is the only discovery route the crawlers behind AI answers reliably follow.",
 "robots-unreadable":
   "A robots.txt that cannot be read is not a permissive robots.txt — crawler "
   "behaviour in that situation is not something you get to choose."
   " An unreadable robots.txt is treated differently by different crawlers: some assume everything is allowed, others back off entirely. The problem is not which of those you get — it is that you do not get to choose, and the behaviour can differ between engines on the same day.",
 "no-robots":
   "No robots.txt is not an error, but it is an absence of control: crawl rate, "
   "sitemap discovery and AI-crawler policy all default to whatever each engine "
   "prefers."
   " Nothing breaks without robots.txt, which is exactly why it stays missing. What is lost is the ability to say anything at all: crawl rate, the sitemap location, and whether the crawlers behind AI answers are welcome are all decided for you, engine by engine, with no record of the decision anywhere in your repository.",

 "stale-event":
   "A dated event that has passed and is still open for indexing sends people "
   "to something that already happened. Search engines demote it; readers who "
   "arrive are worse off than if they had found nothing.",
 "stale-event-part":
   "A page that runs an open-ended series (an eventSchedule with no end date) "
   "also marks up a one-off event that has passed. The page itself is current, "
   "so it is not a stale event; the expired date still tells search engines and "
   "readers about something that is over."
   " The series keeps the page in the index; the past event is the part to remove or move to an archive.",
 "pagetype-missing":
   "Each kind of business draws demand to its own page types. People search a SaaS product's "
   "price, compare it (\"X vs Y\", \"alternatives to X\"), look for its integrations and its "
   "docs; a shop is judged on product pages and on its shipping and returns terms; a "
   "publisher on who stands behind it. When the page that answers such a query does not "
   "exist, the answer comes from someone else's site: a review portal, a competitor's "
   "comparison page, an old forum thread. indexgap check --profile classifies the built pages "
   "by URL words in eleven languages (pricing, preise, цены, 料金…), by the title and H1 for "
   "comparisons, and by schema.org types in the JSON-LD (Product, BlogPosting, FAQPage, "
   "JobPosting, LocalBusiness…). Closed, redirected and empty pages do not count; a link to a "
   "subdomain such as docs. or help. of the same site counts as that page type. The lists "
   "of expected types per profile are editorial, not a ranking factor: warning for the page "
   "the business cannot do without, info for the usual ones.",
 "pricing-opaque":
   "The pricing page shows prices only as text: no JSON-LD block carries an Offer with a "
   "price and no element is marked itemprop=\"price\". Text is enough for a person and for a "
   "language model reading the page; markup is what ties a number to a plan and a currency "
   "for a machine. Google's software app rich result requires offers.price "
   "(developers.google.com/search/docs/appearance/structured-data/software-app). A pricing "
   "page with no price at all is price-not-text and is not repeated here.",
 "comparison-unnamed":
   "A comparison page whose address names a rival (/lumenly-vs-keystone/, "
   "/keystone-alternatives/) but whose title and H1 do not. The query names the rival, so a "
   "snippet without the name does not look like an answer to it. The site's own name, taken "
   "from its host, is not required; where the address names nobody (/compare/), there is no "
   "check.",
 "product-markup-missing":
   "Google's product snippets need a Product with a name and one of review, aggregateRating "
   "or offers, and merchant listings need offers with price and priceCurrency; availability "
   "is recommended (developers.google.com/search/docs/appearance/structured-data/"
   "product-snippet and merchant-listing). A product page, recognised by its address "
   "(/products/…, /p/…, /товар/…), by an add-to-cart button next to a price, or by its own "
   "Product markup, gets a warning without any Product markup (JSON-LD or microdata) and an "
   "info that lists the missing offer fields otherwise. A Merchant Center feed covers the "
   "Shopping surfaces, not the snippet of the page itself.",
 "job-markup-missing":
   "Google's job search experience reads JobPosting markup, and Google lists title, "
   "description, datePosted, hiringOrganization and jobLocation as required; a fully remote "
   "job replaces jobLocation with applicantLocationRequirements and jobLocationType "
   "TELECOMMUTE (developers.google.com/search/docs/appearance/structured-data/job-posting). "
   "The markup belongs only on the page of a single job, and an expired posting must carry a "
   "past validThrough, lose its markup or answer 404/410. A warning names missing required "
   "properties, several JobPosting objects on one page, or a page whose text says the job is "
   "filled while validThrough is absent or in the future. A page without any markup gets an "
   "info only when it looks like one job and nothing else: its address sits below a careers "
   "or jobs section, it has an apply button or a link to an applicant tracking system, and it "
   "does not link to two or more pages below its own address. It runs for every business "
   "profile.",
 "video-markup-missing":
   "Google's video results read VideoObject markup with the required name, thumbnailUrl "
   "and uploadDate, and recommend contentUrl (the video file) or embedUrl (the player) "
   "(developers.google.com/search/docs/appearance/structured-data/video). The check only "
   "runs on a page with a player: a <video> element with controls, or an <iframe> from a "
   "known video host listed in indexgap/data/structured_data.json. A muted background video "
   "without controls, or the word \"video\" in the text, does not count. A missing "
   "required property is a warning; a player without markup, or markup with neither "
   "contentUrl nor embedUrl, is info. Microdata VideoObject counts as markup and is not "
   "checked property by property.",
 "news-sitemap":
   "Google's news sitemap needs one <news:news> per <url> with <news:publication> "
   "(<news:name>, <news:language> as a two- or three-letter ISO 639 code, or zh-cn/zh-tw), "
   "<news:publication_date> in W3C format and <news:title>; at most 1,000 <news:news> per "
   "file, and only articles created in the last two days "
   "(developers.google.com/search/docs/crawling-indexing/sitemaps/news-sitemap). With a "
   "business profile, check reads the sitemaps of --sitemap (or sitemap.xml of the build "
   "and any *news*.xml next to it) and reports broken rules as a warning per file and "
   "articles older than two days as info. A missing news sitemap is info, and only for the "
   "media profile when the site has NewsArticle markup or pages below /news/: a blog does "
   "not need one.",
 "merchant-policy-missing":
   "Google recommends return and shipping details for merchant listings, either in each "
   "Offer (hasMerchantReturnPolicy, shippingDetails) or, preferably, once for the business "
   "under Organization (hasMerchantReturnPolicy, hasShippingService) "
   "(developers.google.com/search/docs/appearance/structured-data/merchant-listing, "
   "return-policy and shipping-policy). Merchant Center settings take precedence over both. "
   "For the ecommerce and marketplace profiles, the check counts product pages whose "
   "Product and Offer markup has neither, when no page carries an organization-level "
   "policy, and reports it once for the site as info. Product pages without priced offers "
   "are left to product-markup-missing.",
 "discover-image-preview":
   "Google Discover shows large images when they are enabled by the max-image-preview:large "
   "setting or by AMP, and recommends images at least 1200 px wide "
   "(developers.google.com/search/docs/appearance/google-discover). Without the rule Google "
   "may show a default-size preview (robots meta tag documentation). The check runs on "
   "articles (Article, BlogPosting or NewsArticle markup, or a page below a blog or news "
   "section) of profiles that expect articles, and reads the robots meta tag of the page: a "
   "rule sent only in an X-Robots-Tag header is not seen, so accept the finding through "
   "ignore if that is how the site sends it. It says nothing about whether Discover will "
   "pick the article.",
 "localbusiness-missing":
   "Google's local business structured data requires name and address and recommends "
   "telephone, geo, openingHoursSpecification and url "
   "(developers.google.com/search/docs/appearance/structured-data/local-business). For the "
   "local profile the site is expected to carry a LocalBusiness, or a subtype such as "
   "Dentist, Plumber or Restaurant, with a name and an address on at least one page; a "
   "block without them is an info. The listings on the maps themselves are checked by "
   "indexgap maps.",
 "app-store-link-missing":
   "For the app profile the website's job is to get a person to the store. No page links to "
   "apps.apple.com, itunes.apple.com or play.google.com/store/apps: neither a visitor nor a "
   "crawler can follow the site to the app. Search inside the stores (ASO) is out of scope: "
   "it is managed in App Store Connect and the Play Console.",
 "app-banner-missing":
   "A Smart App Banner is a meta tag in the page head, name=\"apple-itunes-app\" with "
   "content=\"app-id=…\" (and optionally app-argument), that lets Safari on iPhone and iPad "
   "offer to open or install the app (developer.apple.com, Promoting Apps with Smart App "
   "Banners; the tag format was confirmed from the search snippet of that page). The finding "
   "fires when the site links to the App Store and no page carries the tag.",
 "stale-closed":
   "The page describes something that has ended. Lower stakes than a stale "
   "event, and still a page whose usefulness expired."
   " Expired pages are worth keeping when they carry history, and worth removing when they only carry a promise that is no longer true. indexgap does not decide which — it reports the date it found and leaves the judgement to you, because the same expired page can be an archive on one site and a broken promise on another.",
}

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
 ("notify", "Push new and changed URLs to IndexNow",
  "Submits only what changed since the last run, using the manifest, so a "
  "thousand-page site does not resubmit itself daily. One request goes to the global "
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
  "thresholds that encode those differences — catalog, events, ugc, product — "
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
  "--import cloudflare reads Cloudflare Logpush http_requests (JSON lines; the fields "
  "EdgeStartTimestamp in unixnano, unix or rfc3339, ClientRequestHost, ClientRequestURI or "
  "ClientRequestPath, ClientRequestUserAgent, EdgeResponseStatus, ClientRequestMethod — a field "
  "left out of the Logpush job arrives as null). --import ahrefs-bot reads the Ahrefs API v3 "
  "bot-analytics/crawled-pages-by-crawler response, JSON or output=csv, with bot_name, count, "
  "last_event_time and page: each row is a sum of requests over the requested period with the "
  "date of the last one and no status code, and rows Ahrefs marks (spoofed) are dropped; there "
  "is no official sample of the CSV export from the Ahrefs interface, so it is not supported. "
  "--import raw reads an access log (combined or JSON lines, as doctor --logs) or the common "
  "CSV this command writes. Everything becomes common rows — date, bot, url, status, plus the "
  "bot's index and the number of visits — which --out writes as CSV. The report counts visits "
  "per index (google, bing, yandex, baidu, naver, seznam, staan, openai, anthropic, "
  "perplexity\u2026, from indexgap/data/bots.json) over the last 30 days of the data "
  "(--days), names the search indexes with no visits, and with --sitemap or a build (--root "
  "with --site) lists the pages no AI-search bot or assistant ever received as "
  "ai-never-crawled. --json writes it all. No network, except a sitemap given as a URL."),
 ("markets", "Which search engines and consoles your markets need",
  "Prints, for the countries given with --countries RU,KZ (or \"markets\" in indexgap.json), "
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
  "markets in indexgap.json or --countries give a share: Yandex, Naver, Seznam, Staan, "
  "Baidu) it checks four facts: a console export in the run (--indexed, or the markets block "
  "of a --doctor JSON), the index's main bot allowed by robots.txt, the bot in the logs "
  "(--logs, the ai_crawlers section of --doctor, or --visits: a JSON list of rows {date, bot, "
  "index, url, status}, or an object with them in rows, as indexgap crawlers --import writes "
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
  "that field; doctor --logs counts people who came from an assistant, by referrer or "
  "utm_source, next to the AI bots — a lower bound, since referrer-less clicks are invisible "
  "there too. --out writes the same text, or JSON for a .json name."),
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
  "--save keeps the CDX response and the snapshots for --offline. Public archive data only: "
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
  "For each market (--countries RU,KR or \"markets\" in indexgap.json) prints the key maps "
  "and the other ones worth a listing, with the owner product behind each (Google Business "
  "Profile, Apple Business Connect, Bing Places, Yandex Business, 2GIS, Naver Smart Place, "
  "Kakao, Baidu Maps, Amap, Huawei Business Connect for Petal Maps, Firmy.cz for Mapy.cz, "
  "Waze, OpenStreetMap; TomTom and HERE through listing-management services). The reference "
  "is indexgap/data/maps.json: every fact names its page and says whether it was read on the "
  "vendor's site or seen only in a search snippet. --brand brand.json checks which listings "
  "are given under \"profiles\" (the same field and ids as indexgap entity) and whether the "
  "website links under \"website_links\" carry UTM parameters. --fetch downloads only those "
  "listing pages and compares the name, the postal code and the phone with brand.json facts. "
  "--perf reads the JSON response of the Business Profile Performance API "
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
  "for site:. --import reads answers collected elsewhere — a folder of pasted app answers "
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
  "nothing touches the network; --no-check is still accepted and does nothing). "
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
  "Search Console, Bing or Yandex Webmaster passed with --perf: either with a date column "
  "(the API-style export) or one file per period, with the period in the file name or in "
  "a label. For each page it prints the publication date, the number of edits, the last "
  "substantive edit (--min-lines), the clicks and impressions trend, and for each "
  "substantive edit a comparison of equal windows before and after it (--window, 28 days), "
  "labelled rose, fell, no clear change or too little data. The site summary has cohorts "
  "by publication month, pages without a single impression, decaying pages, edits followed "
  "by a drop and a breakdown by section. --cite and --history add AI citations and indexing "
  "state. It is correlation, not cause: every comparison is set against the whole site over "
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
  "another host are skipped and counted. The URLs go to api.indexnow.org with the same code as "
  "notify (batches of up to 10,000, no redirects followed, accepted batches kept on a later "
  "failure). Without --send nothing leaves the machine; with --send every answer is appended "
  "to .indexgap-indexnow.jsonl next to indexgap.json, and the next run starts from it. The first "
  "--send without a log and without --since needs --first, so a missing log never resubmits a "
  "whole site by accident. A sitemap given as a URL is downloaded only with --fetch. notify "
  "still works as before and now also reads the key from indexgap.json. Neither command "
  "reaches Google, which is not in IndexNow."),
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
  "--import, markets, integrations, analytics, listings, sitemap, prompts lint, profiles and "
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
indexgap.json or <code>--env-file .env</code> (before any command, or after cite, notify, doctor and integrations). A <code>.env</code> in the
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
<code>crawlers --import ahrefs-bot</code>.</li>
<li>DataForSEO (<code>https://mcp.dataforseo.com/mcp</code>, custom connector with OAuth):
the Google Organic SERP API response → <code>ctr-gap --serp</code>.</li>
<li>Cloudflare (<code>https://mcp.cloudflare.com/mcp</code>): bot settings and AI Crawl
Control stay in Cloudflare; Logpush <code>http_requests</code> files →
<code>crawlers --import cloudflare</code>.</li>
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
  --perf google=gsc-pages-daily.csv \\
  --perf bing@2026-01-01..2026-03-31=bing-pages.csv \\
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
<li><strong>--perf.</strong> A Performance → Pages export with clicks and impressions per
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


def page(path: str, title: str, description: str, body: str,
         crumbs: str = "", lang: str = "en") -> None:
    """Одна страница: свой title, свой description, canonical на себя."""
    depth = path.count("/")
    up = "../" * depth
    url = f"{SITE}/{path}"
    doc = f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{html.escape(description, quote=True)}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="article">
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
 "headline":{json.dumps(title)},"description":{json.dumps(description)},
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
  <a class="brand" href="{up}index.html">indexgap</a>
  <a href="{up}checks/index.html">Checks</a>
  <a href="{up}commands/index.html">Commands</a>
  <a href="{up}guide.html">Guide</a>
  <a href="{REPO}">GitHub</a>
</nav>
{crumbs}
{body}
<footer>
  <p>By {AUTHOR}. Updated <time datetime="{MODIFIED}">{MODIFIED}</time>,
  for indexgap {esc(__version__)}.</p>
  <p>indexgap {esc(__version__)} — quality control for programmatic SEO pipelines.
  Python 3.9+, standard library only. MIT.
  <a href="{REPO}">Source on GitHub</a>.</p>
  <p>This site is generated from the package's own check registry by
  <code>tools/build_docs.py</code>, so it cannot drift from the code it documents.</p>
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
            seen[code] = (max(extra["levels"], key=_RANK.get), extra["message"])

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
            "--import</code>, not by <code>indexgap check</code>: it is about the prompt set "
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
        finding = ("<pre><code>indexgap markets --countries RU,KZ\n"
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
                   "indexgap cite --import answers/ --prompts prompts.csv "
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
    page(f"checks/{code}.html", f"{humanise(code)} — indexgap check", desc, body)


def _help(command: str) -> str:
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
            cli.main([command, "--help"])
    except SystemExit:
        pass
    finally:
        if was is None:
            os.environ.pop("COLUMNS", None)
        else:
            os.environ["COLUMNS"] = was

    text = buf.getvalue().strip()
    # 3.9 говорит «optional arguments», 3.10+ — «options». Оставляем новое.
    return text.replace("\noptional arguments:", "\noptions:")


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
             lang=lang)


def build() -> None:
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
         body)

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
             body)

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
""")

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
""")

    _traffic_guide()
    guide_pages()

    # ── robots.txt и sitemap.xml ─────────────────────────────────────────
    urls = sorted(str(p.relative_to(OUT)).replace(os.sep, "/")
                  for p in OUT.rglob("*.html"))
    entries = "".join(
        f"  <url><loc>{SITE}/{u}</loc></url>\n" for u in urls)
    (OUT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{entries}</urlset>\n", encoding="utf-8")
    (OUT / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n", encoding="utf-8")
    (OUT / ".nojekyll").write_text("", encoding="utf-8")

    print(f"страниц: {len(urls)}  проверок: {len(data)}  команд: {len(COMMANDS)}")


if __name__ == "__main__":
    build()
