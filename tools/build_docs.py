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

from indexgap import checks, repair, cli, i18n    # noqa: E402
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
   "A model's reply pasted in place of the text — a refusal, an \"As an AI language model\" or a \"Certainly! Here is\" preamble. A warning, because an article can quote such a phrase; on a generated page it almost never does.",
 "mojibake":
   "UTF-8 read as Latin-1 somewhere in the pipeline: `CafÃ©`, `Weâ€™re`, `Ð¿Ñ€Ð¸`. A warning that names the sample, so the step that lost the encoding can be found.",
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
   "leads; otherwise the check stays silent.",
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
   "keep it quiet.",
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
   "page and counts as a correct result.",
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
 "price-not-text":
   "A pricing page (the last URL segment is pricing, prices, plans, цены, тарифы or "
   "стоимость) whose raw HTML has no price at all. The plan table is drawn by a "
   "script or shipped as an image, and the crawlers behind AI answers run no "
   "JavaScript and read no images — so when someone asks what the product costs, "
   "the answer is built from third-party pages, often old ones."
   " Prices are recognised the same way the fact check recognises them, in every script it knows: a currency sign, code or word before or after the number, or a billing period (\u201c29 / mo\u201d, \u201c490 в месяц\u201d). Only whole URL segments count, so a blog post about setting prices is not a pricing page, and pages under blog, docs or help sections are skipped; a segment of plans alone needs a title or H1 that talks about prices. A page that is an empty JavaScript shell is reported once, as js-shell, not again here.",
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
 "stale-closed":
   "The page describes something that has ended. Lower stakes than a stale "
   "event, and still a page whose usefulness expired."
   " Expired pages are worth keeping when they carry history, and worth removing when they only carry a promise that is no longer true. indexgap does not decide which — it reports the date it found and leaves the judgement to you, because the same expired page can be an archive on one site and a broken promise on another.",
}

FAMILIES = [
 ("invented-facts", "Invented facts",
  "The checks that compare what a page says against the data row that produced "
  "it. This is the part of the package that has no equivalent in a general site "
  "auditor, and the reason indexgap will not write page text for you: a "
  "generator that supplied the numbers could not then check them.",
  ["unsupported-number", "check-by-eye", "dataset-unbound", "source-note", "still-draft", "brief-left",
   "unfilled-slot", "llm-leftover", "mojibake"]),

 ("indexing", "Indexing and reachability",
  "Whether a page can be found, crawled and kept in the index at all. Nothing "
  "further down this list matters on a page that fails here.",
  ["noindex", "noindex-group", "nosnippet", "canonical-elsewhere", "orphan", "unreachable", "broken-link",
   "redirect-home", "wrong-link-form", "canonical-form", "hub-missing-links", "deep", "js-shell", "heavy-html"]),

 ("content", "Content quality at scale",
  "The failures that only appear when pages are compared with each other. A "
  "single generated page always looks fine; it is the set that gives the "
  "pipeline away.",
  ["thin", "low-uniqueness", "template-skeleton", "same-opening",
   "near-duplicate", "similar", "duplicate-risk", "long-paragraph"]),

 ("head", "Titles, descriptions and headings",
  "The fields a search engine reads first and a person sees before deciding to "
  "click. On a generated site each of these is written once, in a template, and "
  "is therefore either right everywhere or wrong everywhere.",
  ["no-title", "title-short", "title-long", "duplicate-title",
   "no-description", "description-length", "duplicate-description",
   "no-h1", "many-h1", "no-headings", "title-h1-mismatch", "no-structure", "img-no-alt",
   "img-alt-filler", "img-alt-language",
   "vague-anchor", "no-og", "no-viewport", "heavy-images", "broken-image"]),

 ("hreflang", "hreflang and language versions",
  "hreflang is mutual, self-inclusive and per-page — three properties a "
  "template gets wrong in three different ways. These checks validate the "
  "cluster as a whole rather than the tag in isolation.",
  ["translations-parked", "hreflang-missing", "hreflang-no-self", "hreflang-no-return", "hreflang-bad-code",
   "hreflang-unknown-target", "hreflang-lang-mismatch", "hreflang-conflict", "hreflang-relative", "lang-script-mismatch", "lang-text-mismatch", "fact-drift",
   "hreflang-canonical-conflict",
   "hreflang-target-blocked", "hreflang-static-cluster", "hreflang-in-body"]),

 ("aeo", "AI search and answer extraction",
  "AI search retrieves passages and quotes them. These checks ask whether a "
  "page contains anything that survives being lifted out of it.",
  ["no-question-headings", "no-answer", "answer-short", "answer-long",
   "answer-preamble", "jsonld-broken", "jsonld-no-type", "jsonld-faq-invisible",
   "jsonld-mismatch", "microdata-mismatch",
   "no-author", "no-date", "ai-crawler-blocked", "price-not-text"]),

 ("robots", "robots.txt and sitemap",
  "Site-level findings: one file, one fix, reported once rather than per page.",
  ["robots-blocks-all", "robots-blocks-page", "robots-no-sitemap", "robots-unreadable", "no-robots",
   "lastmod-fake"]),

 ("freshness", "Freshness",
  "Pages whose usefulness has an expiry date, still open for indexing after it "
  "passed.",
  ["stale-event", "stale-event-part", "stale-closed", "stale-year"]),
 ("deploy", "What a deploy breaks (indexgap diff)",
  "Found by comparing two builds of the same site, before the new one goes "
  "live: pages that disappear, pages that close, templates whose titles changed "
  "everywhere at once, text that was cut in half.",
  ['page-removed', 'page-closed', 'page-redirected', 'template-change', 'text-shrunk', 'nosnippet-added', 'page-opened', 'pages-added', 'new-finding']),
 ("measure", "Measuring AI answers (prompts and cite --import)",
  "Found by <code>indexgap prompts lint</code> in the prompt set and by "
  "<code>indexgap cite --import</code> in collected AI answers. Every number they rest on "
  "comes from the answers you collected, with its sample size.",
  ["prompt-branded-in-discovery", "prompt-category-leak", "prompt-words-imbalance",
   "prompt-few", "prompt-dup", "untracked-competitor", "up-for-grabs", "cited-not-named",
   "own-page-dependence", "ai-fact-wrong"]),
]

COMMANDS = [
 ("init", "Read the project and record what makes it different",
  "Works out where the pages are, the site URL, the content type and the "
  "dataset, writes indexgap.json, installs the agent skills into .claude/skills/ "
  "and adds the working files to .gitignore. Run once per project."),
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
  "thousand-page site does not resubmit itself daily."),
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
  "and as AI bots and compares the responses, to catch a CDN refusing them — a "
  "hint only, since CDNs recognise real bots by IP and the logs stay the evidence; "
  "--cite adds a cite measurement; --baseline "
  "says what dropped out and which sections became gaps since the last run; "
  "--history keeps every run and draws the funnel over time. When the detected "
  "stack draws text with JavaScript, it prints which crawlers render JavaScript "
  "and which see only the source HTML."),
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
 ("cite", "Measure whether AI search cites and recommends you",
  "Asks Perplexity, the OpenAI Responses API, Gemini, Grok, DeepSeek, Qwen, GLM, Doubao, "
  "Mistral and Alice AI (Yandex AI Studio) a set of real user questions and counts how often your domain "
  "comes back among the sources. The only command that needs API keys, and it sends nothing "
  "without an explicit flag. --import reads answers collected elsewhere — a folder of pasted app "
  "answers, an open-geo run artifact or a canonry results export — and scores them against "
  "prompts.csv and brand.json: brands named, own citations, and the recommended and loss "
  "lists an agent fills in, kept on re-runs. API, app and browser answers are never merged. "
  "--facts checks prices and percentages in the answers against the site, --targets writes "
  "the third-party pages the answers cite. --baseline compares with a previous measurement "
  "of the same prompt set and calls a change notable only when an exact Fisher test "
  "separates it from noise."),
]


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
footer{margin-top:4rem;padding-top:1.2rem;border-top:1px solid var(--rule);
font-size:.85rem;color:var(--ink3)}
"""


def esc(text: str) -> str:
    return html.escape(text or "", quote=False)


def page(path: str, title: str, description: str, body: str,
         crumbs: str = "") -> None:
    """Одна страница: свой title, свой description, canonical на себя."""
    depth = path.count("/")
    up = "../" * depth
    url = f"{SITE}/{path}"
    doc = f"""<!doctype html>
<html lang="en">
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
 "url":{json.dumps(url)},"inLanguage":"en",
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
    "translations-parked": {"levels": {"critical"},
                            "message": "… language versions are closed with noindex and a "
                                       "canonical to the original — parked, not published"},
    "source-note": {"levels": {"warning"},
                    "message": "what the parser has to say aloud: the file was read as "
                               "cp1251, the front matter was not recognised, a canonical "
                               "cannot be parsed"},
}


def collect() -> dict:
    """Реестр проверок из пакета: уровень и текст находки — из исходников."""
    src = "".join(p.read_text(encoding="utf-8")
                  for p in sorted((ROOT / "indexgap").glob("*.py")))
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
    codes = set(repair.FIX) | set(seen) | set(checks.CODE_WEIGHT)
    codes -= {"noindex-meta"}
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
    if measured:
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
    if data["shell_dependent"] and not measured:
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

    if measured:
        finding = ("<pre><code>indexgap prompts lint prompts.csv --brand brand.json\n"
                   "indexgap cite --import answers/ --prompts prompts.csv "
                   "--brand brand.json --out cite.json</code></pre>"
                   '<p>See <a href="../commands/prompts.html"><code>indexgap prompts</code></a> '
                   'and <a href="../commands/cite.html"><code>indexgap cite</code></a>.</p>')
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
<p>{esc(detail)}</p>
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
    page("commands/index.html", "The ten indexgap commands",
         "What each indexgap command does and where it sits in the pipeline, from "
         "auditing the dataset to measuring citations in AI search.",
         f"""
<h1>The ten commands</h1>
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

<h2>Findings are not tasks</h2>
<p>On a live 2,970-page catalogue the audit reports 6,074 findings.
<a href="commands/brief.html"><code>indexgap brief</code></a> turns them into 966
work orders — because a finding that fires on nearly every page is one template
defect, and a near-duplicate cluster of 24 pages is one decision, not 24.</p>

<h2>Ten commands</h2>
<p>From auditing the keyword file before a single page exists, through the audit
itself, to the crawl-to-index funnel and measuring whether AI search cites you.
<a href="commands/index.html">See all ten →</a></p>

<h2>What it costs to run</h2>
<p>Python 3.9 and up, standard library only. No dependencies, no API keys, no
telemetry, no account. Nothing leaves your machine without an explicit flag. The
one command that queries AI search engines needs your own keys and sends nothing
without <code>--send</code>. MIT licensed.</p>
""")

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
