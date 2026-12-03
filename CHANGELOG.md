# Changelog

## 1.32.0 — 2026-12-03

The package now says what a site is built with and how crawlers see it,
instead of handling framework quirks silently inside the checks.

### Added

* **Stack detection** (`indexgap/stacks.py`): Next.js (App Router or Pages
  Router, `output: 'export'`), Nuxt (`ssr: false`), Astro, Gatsby, SvelteKit,
  Remix, React Router in framework mode, Angular (with or without
  `@angular/ssr`), Qwik City, SolidStart, Docusaurus, VitePress, Eleventy, Hexo,
  Vite and Create React App single-page apps, Hugo, Jekyll, MkDocs, and hosted
  builders and CMSs — WordPress, Ghost, Tilda, Webflow, Wix, Joomla, Drupal.
  Project files (`package.json` dependencies and config files in the pages
  folder or up to three folders above it, stopping at the repository root) come
  first; without them the HTML of at most 200 sampled pages is read for
  `<meta name="generator">` and framework marks (`__NEXT_DATA__`,
  `self.__next_f`, `/_nuxt/`, `astro-island`, `ng-version`, `tildacdn` and
  others). When the two disagree the project files win and the HTML hint is
  kept in the evidence. A mark on one page in ten is an embed, not a stack.
* **Rendering**: the share of pages whose text is in the source HTML, counted
  with the same shell test that raises `js-shell`, gives `static`, `server`,
  `client` or `mixed`.
* `check` and `doctor` print one line after the project description, e.g.
  `Stack: Next.js 15.2 (App Router), pages are built statically; text in the
  source HTML on 1180 of 1200 pages.` Nothing is printed when no stack is
  recognised. The JSON of both carries a `stack` object (the schema stays 2:
  the key is new, no existing field changed).
* **Who sees what**: when the text is drawn by JavaScript (`client` or
  `mixed`), `doctor` prints which crawlers render JavaScript (Googlebot;
  Bingbot and YandexBot less reliably) and which see only the source HTML
  (GPTBot, OAI-SearchBot, ChatGPT-User, ClaudeBot, Claude-SearchBot,
  Claude-User, PerplexityBot, Perplexity-User, CCBot), worded as what the
  vendors document and logs commonly show, with `--logs` and `--probe-bots` as
  the way to confirm it. The doctor HTML report has a "The stack and how bots
  see it" section.
* **Stack-specific fixes for `js-shell`**: the generic advice stays, and next
  to it `check` (console, notes, HTML, JSON), `doctor` and `brief` work orders
  give the fix for the detected stack — a server component and
  `generateStaticParams` in the App Router, `getStaticProps` in the Pages
  Router, SSR or `nitro.prerender`/`routeRules` in Nuxt, prerendering for a Vite
  or CRA single-page app, `@angular/ssr`, `export const prerender = true` in
  SvelteKit, rendering outside a `client:only` island in Astro, build-time
  rendering of a client-side widget for static generators, and a JS-only block
  or lazy-load plugin on hosted builders and CMSs.
* **Crawlers documented since 1.31:** YandexBot and
  YandexRenderResourcesBot (search), Google-Agent, Google-GeminiNotebook and
  Google-NotebookLM (fetches on a user's request), Google-CloudVertexBot (Vertex
  AI Search for the site owner), Claude-Agent, MistralAI-Index (Le Chat's
  search index) and MistralAI-Training. `doctor` reads a robots.txt block of
  MistralAI-Index as a search loss and of MistralAI-Training as a training
  opt-out.

### Changed

* **Yandex in `cite`:** the default model is Alice AI (`aliceai-llm/latest`),
  the model behind Alice's answers; YandexGPT and the folder's other models are
  set with `cite.yandex.model`.
* **Perplexity:** requests go to `/v1/sonar`; the Sonar API has moved there
  from `/chat/completions`.
* Default models follow each provider's current list: `gpt-6.2-sol` for
  OpenAI, `gemini-3.8-flash` for Gemini, `grok-4.7` for xAI. Every one can be
  changed in `indexgap.json`.
* The OAI-SearchBot user agent used by `--probe-bots` is the current 1.4
  string.

### Fixed

* **Gemini sources:** grounding links are redirects through
  `vertexaisearch.cloud.google.com`, which made Google's redirect host look
  like the most cited site. A redirect now counts as the domain Gemini names
  for it, and is skipped when it names none.
* **YandexAdditional** was described as a crawler. Yandex documents it as a
  robots.txt rule only: it sends no requests, so it is no longer expected in
  logs or probed with `--probe-bots`; Alice AI takes pages from the YandexBot
  index.

## 1.31.1 — 2026-12-03

The API providers added in 1.31 were checked against each service's current
documentation. Three of them did not search as intended.

### Fixed

* **GLM:** the `web_search` tool was declared without `enable: true`, and the
  documentation gives `false` as the default, so answers came back without a
  search. The default model `glm-4.5` is no longer accepted by the API; the
  default is now `glm-5.3-flash`.
* **DeepSeek:** the API now has web search. `cite` asks with the
  `deepseek_web_search` server tool and thinking disabled, which is how
  DeepSeek Chat searches, so DeepSeek answers are scored as searched answers
  with sources instead of answers from memory.
* **Sources:** site icons and images in search results (`icon`, `site_icon`
  and similar CDN addresses) were counted as cited pages, so a search
  provider's icon CDN could show up among the competitors' hosts. They are now
  skipped, and a repeated address in one answer counts once.
* **YandexGPT:** the key is sent as `Authorization: Bearer` with the folder in
  the `x-project` header, as in the AI Studio examples for the
  OpenAI-compatible API.
* **Qwen:** search runs in the `agent` strategy, which the documentation
  recommends for answers with sources.

### Changed

* OpenAI, Doubao and Mistral requests set `store: false`, so the prompts about
  the brand are not kept on the provider's side.
* GitHub Actions moved to the current Node 24 majors (`checkout@v7`,
  `setup-python@v7`, `upload-artifact@v7`, `download-artifact@v8`), in the
  composite action as well. Python 3.15 is listed among the supported versions.

## 1.31.0 — 2026-12-03

AI answers are now measured the way buyers meet them: whether an answer
*names* the brand, *recommends* it and *cites* its site are three separate
numbers, with the reason for every lost prompt and a check of the facts AI
states. The method follows the open OpenAEO audit (MIT); the code is written
from scratch in this package's style, standard library only.

### Prompt sets: `indexgap prompts`

* `prompts lint prompts.csv` checks the prompt set before anything is collected:
  * `prompt-branded-in-discovery`: the brand named in a discovery prompt;
  * `prompt-category-leak`: category words in a buyer-words prompt;
  * `prompt-words-imbalance`: fewer than a third of prompts in buyer words;
  * `prompt-few`: fewer than 20 discovery prompts;
  * `prompt-dup`: near-duplicate prompts.
* `prompts pack` writes a paste pack for collecting answers in the apps by
  hand: temporary chats, the copy button, a fixed folder layout, and three
  samples for the prompts closest to buying.
* `brand.json` holds:
  * aliases, localised ones included;
  * the domain, the market and the category words;
  * competitors;
  * `not_confused_with`: a brand mention in a sentence about a namesake is not
    counted.

### Measuring answers: `indexgap cite`

* `--import` reads answers from a markdown folder (`answers/<engine>/<id>.md`),
  an open-geo run artifact v1 or a canonry results export v1. Every answer
  carries `collected_via` (api, app_paste or browser), and the report never
  adds them together.
* For each answer:
  * the brands it names, in order;
  * whether our site is cited, and every cited host;
  * whether the answer searched the web or came from memory.

  The agent fills in which brands it actually recommends and, for every lost
  prompt, one reason: open ground, not in the running, cited but not picked,
  named but not picked, or wrong facts. These are kept on re-runs.
* Rates are computed on prompts that do not name the brand, each with its
  sample size:
  * recommended, mentioned and own-site cited;
  * first place and position;
  * share of voice for every brand.

  They are split by engine, prompt type and words, and the report opens with
  the gap between category-words and buyer-words prompts.
* New findings:
  * `untracked-competitor`: a brand recommended in 2+ answers that is not tracked;
  * `up-for-grabs`: prompts where no answer recommends anyone;
  * `cited-not-named`: our site is cited but the brand is not named;
  * `own-page-dependence`: recommendations that rest only on our own pages.
* `--facts` compares prices and numbers that answers state about the brand
  with the site build, a dataset or the live site. `ai-fact-wrong` names the
  claim, the right value, the page that has it, and the URL the answer cited
  next to the claim. Competitors' comparison pages are flagged.
* `--targets targets.csv` lists the third-party pages the answers cite,
  weighted by answers. With `--fetch` they are grouped:
  * often cited, we are absent;
  * we are listed below competitors;
  * directory or ranking;
  * unreadable.

  An unreadable page is never counted as "absent".
* `--baseline` applies Fisher's exact test to the recommended, mention and
  citation rates, and refuses to compare runs with a different prompt set or
  collection method.
* More engines:
  * **API** (all need `--send` and your own keys): DeepSeek (its API has no
    web search, so answers come from memory and are marked so), Qwen, GLM,
    Doubao, Mistral and YandexGPT.
  * **App folders:** answers from DeepSeek, Qwen, Kimi, Doubao, Yuanbao,
    ERNIE, GLM, Alice AI and Le Chat are recognised.
  * **Matching:** brand names are matched in Chinese, Japanese and Korean
    answers too.

### Site checks for AI

* `ai-crawler-blocked` covers more of what each block does:
  * Google-Extended also removes the site from grounded answers in Gemini,
    while Google Search and AI Overviews are unaffected;
  * YandexAdditional is now known: blocking it keeps the site out of Alice AI
    answers.
* New `price-not-text` (warning): a pricing page whose HTML has no price, so
  AI quotes prices from third-party pages. An empty JavaScript shell is
  reported only as `js-shell`.
* New `lastmod-fake` (warning): 90% or more of a sitemap of 10+ addresses share
  one build timestamp. It replaces the doctor note and now also runs in `check`.
* New `doctor --probe-bots`: opens the home page as a browser and as AI bots
  and reports refusals and challenge pages. It always carries the caveat that
  CDNs verify real bots by IP; server logs stay the main source.

### Skills

* `indexgap-cite` follows the new order:
  1. logs and site checks;
  2. the prompt set;
  3. app answers, with a clean Claude run from an empty folder;
  4. API;
  5. scoring;
  6. facts;
  7. third-party pages.
* New `indexgap-aeo-fix` turns the loss reasons and `targets.csv` into a ranked
  list of specific actions, each tied to a row of the report, with rules for
  answer pages and comparison pages.

## 1.30.0 — 2026-11-27

This release covers the 17 findings 1.29 left open: 14 needed new design work
and 3 had been called working as designed. Each fix has regression tests. The
fixes were measured on the demo site, on a large real multilingual build and on
the adversarial test sites from every round.

### New findings

* `broken-image` (warning): a page refers to an image that is not in the build.
  It covers `<img src>`, `srcset`, `<picture><source>`, `<video poster>` and
  `<link rel=icon>`.
  * Addresses are resolved like links. For `/_next/image?url=…` and other
    image optimisers, the source file is checked.
  * Not checked: other hosts, `data:` and `blob:`, template placeholders, and
    endpoints without a file extension.
  * Builds that do not hold the site's images are skipped: `.next/server/app`,
    fetch mirrors and source repositories.
  * A build with no image files at all gets one note instead of a warning on
    every page.
* `stale-event-part` (warning): a page runs an ongoing event series and also
  marks up a past one-off event. The page is not reported as `stale-event`.

### Facts

* Years and dates on a page are compared with the row's year and date columns
  when a column name or a repeated template phrase ties them together.
  Mismatches are listed under `check-by-eye`, for example "1978 (row has 1987)".
  Copyright years, the current and next year, and years that are really prices
  or house numbers are not compared.
* `fact-drift` reports prices swapped between identically named plans or
  products in a translation: Basic $29 / Pro $49 shown as Basic $49 / Pro $29.
* An open-ended recurring event (`eventSchedule` without `endDate`) no longer
  hides every other date on the page.
* An ISO date-time such as `2027-02-20T09:00` is no longer listed as the
  quantity "20 T".

### Sitemap, IndexNow and doctor

* The content hash behind `lastmod` and the IndexNow queue notices changes to
  currency signs, minus signs and decimal separators: `$900` → `€900`,
  `-5` → `+5`, `1,500` → `1.500`.
* Upgrading keeps existing manifests valid. Old hashes are checked with the
  previous method and replaced quietly, so unchanged pages keep their `lastmod`
  and are not resubmitted.
* `doctor` keeps the index step when an export lists only pages the search
  engine declined to index.
  * Those pages show as lost, with the engine's reason, in the JSON and HTML.
  * Pages the export does not list are not counted as lost.
  * `--baseline` reports them as dropped out of the index.
* The `doctor` HTML report has a "Since the previous run" section with the
  `--baseline` / `--history` comparison. Before, it was only in the console
  and the JSON.

### Addresses and URL forms

* When a build has both `about.html` and `about/index.html`, the skipped file's
  links still count for reachability. Pages linked only from it are no longer
  false orphans.
* A page in a directory named `index` (`glossary/index/index.html`) is checked
  as its own page at `/glossary/index/`. VitePress-style `/section/index`
  links are unaffected.
* Some URL forms are reported only when the hosting does not serve them.
  `cleanUrls`, `trailingSlash` or a redirect rule keeps them quiet.
  * hreflang links in such a form give a `hreflang-bad-code` warning. Examples:
    `/de/a` for `de/a/index.html`, or `/de/a/` for `de/a.html`.
  * A page whose only inbound links use a form the host answers with 404 is an
    orphan at warning level.
  * `indexgap diff` warns when URLs change shape (`/x/` → `/x.html`) and the old
    form is neither served nor redirected.
* A link `/c.html` to a folder `c.html/` is no longer `wrong-link-form`.

### Duplicates and templates

* Large near-duplicate groups (30 or more pages) are checked in about linear
  time, with the same findings. A 10,000-page template site went from about
  15 minutes to about 1.5.
* The JSON lists large groups once in `duplicate_groups` instead of every pair.
  It caps each group finding's subject at 10 addresses, with `subject_total`.
  Report files shrink from hundreds of MB to tens.
* `--baseline` no longer reports a whole clone group as new when one page joins
  or leaves it. It still reads baselines from earlier versions.
* Sites over 400 pages no longer lose clones with many substituted words, and
  adding one page no longer changes the near-duplicate count.
* `template-skeleton` finds template pages with a shared URL ending
  (`/berlin-rent/`). With stricter conditions it also finds bare URLs
  (`/berlin/`).
* `heavy-images` also names pages whose inline `data:` images add up to more
  than 1 MB.

## 1.29.0 — 2026-11-27

A third round of 50 adversarial testers reported 413 weak spots. All were
reproduced against 1.28.0. 396 are fixed, each with a regression test. 3 are
working as designed. 14 need new design work and are deferred. The fixes were
measured on the demo site, on a large real multilingual build and on every
adversarial test site from the earlier rounds.

### New findings and notes

* `hreflang-relative` (warning): an alternate href without a scheme and host.
  Before, it showed up as a missing self-link or an unknown target.
* `hreflang-conflict` (warning): one code or x-default points at several
  addresses, or a page calls a sibling by a language the sibling does not claim.
* `redirect-home`: a stub that redirects to the home page. It is a warning when
  the stub still carries page text, and info for an empty alias.
* New notes:
  * sitemap protocol problems: over 50,000 URLs or 50 MB, relative `<loc>`,
    wrong namespace, invalid or future `<lastmod>`, one build timestamp on every
    URL, and `http://` or `www.` URLs when `--site` uses another form;
  * a declared charset that contradicts the bytes;
  * two pages that differ only in letter case;
  * hidden or service folders whose pages were skipped.

### Fact check against the dataset

* Prices with a scale letter are read at full value: `$2.54M`, `£2.6m`,
  `₹2.5 Cr`, `R$ 2,67 mi`. `$50 B&B` is not a billion.
* The same number in a clearly different currency (`$1,296` in the row,
  `€1,296` on the page) is critical.
* More price forms are read:
  * a dash for cents (`1.540,– €`, `18,000.- บาท`, `2,50,000/- रुपये`);
  * superscript cents;
  * many more currency signs and codes.
* Scale words multiply the number in Chinese, Japanese, Korean, Hindi, Bengali,
  Indonesian, Thai, Arabic and Persian (`1億2000万円`, `₹1.5 लाख`,
  `1.5 แสนบาท`, `٣ ملايين`). A price 100× or 1000× off is now critical.
* Arabic, Persian, Hebrew and Urdu pages are read correctly:
  * Arabic comma thousands and the Persian slash decimal;
  * the shekel with gershayim;
  * invisible joiners next to digits.
* Currency signs glued to CJK or Thai text are read.
* Units are read in more forms:
  * declensions and plurals (месяц/месяцев, Monat/Monate, ヶ月/か月);
  * seconds, nights and decades;
  * distance, area and weight, so a value swapped between those columns is
    caught;
  * units in column names (`rent_usd`, `deposit_months`).
* Dates, times and ordinals no longer pass as facts. Dates with month names,
  short dates, times of day, `15th` and `2026年11月18日` no longer excuse or
  produce numbers. A Buddhist-era year is a year.
* `1 hour 30 minutes` against a 90-minute row is correct.
* Site constants are stricter:
  * a value with many differing rows is not a constant;
  * a constant does not cover a row with its own value;
  * a constant is checked in its own unit;
  * phone numbers and addresses never count.
* Dataset binding:
  * a stamped keyword meta tag no longer overrides the page slug;
  * a page is not tied to a row just because its title mentions the key;
  * duplicate slugs make the page ambiguous;
  * capitalised, non-ASCII, percent-encoded and NFD folder names bind;
  * ł, ø, æ, ß are transliterated.
* The check report shows dataset coverage and the rows that have no page.
* Zero-width characters and soft hyphens inside a price no longer hide a wrong
  number.

### Languages and hreflang

* `fact-drift` changes:
  * it reads more currencies and spellings;
  * it compares `<title>` and the meta description;
  * it keeps a price that shares its number with a percentage;
  * a single price off by exactly 10× is reported as a typo.
* A translation parked after the baseline is a new finding, so `--strict` fails.
* The exact-address rule takes the site address only from links to the site's
  own pages. It handles mixed http/https clusters, and it flags return links
  missing the slash or ending in `/index.html`.
* Sitemap hreflang is merged with partial in-page markup.
* `hreflang-in-body` stays quiet when `<head>` or the sitemap already links the
  versions.
* Language detection ignores model names, place names and lists of foreign
  titles. It judges text by its own `lang` attribute, and code in comments or
  hidden blocks no longer hides an untranslated page.

### noindex, canonical, redirects and robots.txt

* X-Robots-Tag:
  * it is read after directives with a value;
  * `netlify.toml` header syntax is read in full;
  * a www-only header rule no longer closes the bare domain.
* `<meta property="robots">` is not noindex.
* Several canonicals on one page give a warning, and the page counts as having
  none. A canonical in `<body>` is ignored with a note.
* Template copies with their own title and H1 whose canonical points at one
  page are critical.
* Redirect stubs are recognised in more forms:
  * `content="0; /path/"` without `url=`;
  * one-line JavaScript redirects;
  * Next.js `NEXT_REDIRECT` pages with layout text.

  Loops between stubs and stubs into a missing section are reported.
* robots.txt parsing is closer to Google's:
  * blank lines between User-agent lines do not split a group;
  * accepted typos are read;
  * rules are compared in percent-encoded form;
  * an allowlist file is not "whole site closed".

  New warnings: a full block of other search engines, and a partial AI-search
  block shown alongside a Googlebot block.

### Sitemaps

* A local sitemap index never fetches a missing child over the network and
  never swaps it for an unrelated file.
* `indexgap sitemap` changes:
  * it refuses to overwrite a foreign `sitemap-N.xml` without `--force`;
  * it encodes `--public-prefix` and writes IDN hosts in punycode;
  * it warns about URLs that a host redirect rule catches, URLs taken from a
    canonical in a form the build does not serve, a large drop since the last
    run, and robots.txt naming another sitemap.

### Duplicates, templates and the link graph

* Doorway clones are found more reliably:
  * clones where the city appears every few words;
  * multi-word or hyphenated cities;
  * LSH mode on large sites (498 of 500 test clones, up from 428).
  On a site built from one template per city or country, pairs that 1.28 called
  `similar` can now be critical `near-duplicate`. On a large real multilingual
  build about a hundred pages moved, all of them clones that differ in the
  place name and one paragraph.
* `check --baseline` warns when the baseline used a different duplicate method.
* `template-skeleton`:
  * two templates in one directory are found;
  * numeric and inflected slots are masked.
* Flat URLs (`/rent-town-N/`) count as a section.
* `same-opening` skips breadcrumbs and bylines.
* `thin` ignores the site-wide header and footer on pages without `<main>`.
* One-way hreflang no longer saves a page from being an orphan. A JavaScript
  language-selector root is a redirect stub.
* Broken links found in more cases:
  * a wrong letter case in the section;
  * a slash after a file name (`/faq.html/`);
  * a dangling symlink;
  * a folder with only a feed or asset.

  A folder named like a file (`c.html/index.html`) matches `/c.html`.
* `wrong-link-form` checks every form a page uses and links with a query
  string.
* `hub-missing-links` is no longer hidden by rotating "nearby" blocks.

### AI-search and structured data

* More question headings are recognised:
  * quoted, numbered, "Q:" or emoji headings;
  * question words in more languages.

  Imperatives like "Do your research first" are not questions.
* `no-structure` measures text by script, so it works on Thai, Khmer and Lao.
  `answer-short` and `answer-long` thresholds are scaled for CJK.
* JSON-LD:
  * `@id` references, schema.org IRIs and the `schema:` prefix resolve;
  * `1999` against `19,99 €` is caught;
  * identical blocks repeated on a page give one finding;
  * blocks inside `<template>`, `<noscript>` or `<svg>` are not read.
* Microdata and RDFa:
  * author and date count on pages of any size;
  * placeholder values do not count;
  * a hidden copy of a price no longer silences `microdata-mismatch`.
* Freshness no longer crashes on `9999-12-31` or a huge `grace_days`.

### Titles, images and HTML parsing

* Duplicate titles are grouped by the language of the text, not by `/ca/` or
  `/de/` path prefixes.
* An invisible-only title counts as missing.
* Widths count fullwidth characters as double.
* Alt checks cover images after `</main>` and respect `role="presentation"`.
  `img-alt-filler` catches template variables and stock file names.
* `heavy-images` scans the whole build root.
* HTML parsing is closer to a browser:
  * self-closed `<script/>` behaves as it does in a browser;
  * declarative shadow DOM counts as content;
  * an inline `<svg>` ends `<head>`;
  * stray `<![CDATA[` and meta refresh in attributes are handled.
* Decoding handles more broken input:
  * more mojibake (UTF-8 read as cp1251 or cp1252);
  * a UTF-8 page with a short legacy footer;
  * UTF-16 with an odd byte;
  * non-UTF-8 directory names.

### Frameworks and layouts

* Hugo `_index.md` and front matter `permalink`, `url` and `slug` set page
  addresses. Jekyll `_` directories are not pages, and `_posts` follow
  `permalink`.
* Next.js `.next/server` builds:
  * unlinked pages get route addresses;
  * the default locale has no prefix;
  * fallback shells are skipped.
* `init` finds Nuxt, VitePress, Astro and React Router build folders.
* `index.html` beats an old `index.htm`. Links to symlinked folders resolve.

### diff, baseline, doctor and portfolio

* `diff` changes:
  * it follows redirect targets through stubs and rules;
  * a redirect into noindex, a missing page or a loop is a warning;
  * redirects to the home page are critical;
  * vercel.json `routes` are read;
  * a new nosnippet is critical;
  * new check warnings are shown.
* `check --baseline` changes:
  * findings of checks turned off with `--no-aeo`, `--no-content` or a profile
    are listed as unchecked, not as gone;
  * full subjects make the 4th new item visible;
  * a malformed baseline is an input error.
* `doctor`:
  * new xlsx and zip index exports are read, with more column names and more
    GSC languages;
  * more log formats are read, with robots.txt checked against the logs;
  * pages blocked in robots.txt are not counted as indexable;
  * Copilot rows with 0 citations no longer count.
* `doctor --baseline` and `--history` changes:
  * pages that were deleted or closed are not "back in the index";
  * a change of index source or of logs is reported as "not compared";
  * damaged runs are skipped;
  * runs are ordered by save time with a timezone.
* `portfolio`:
  * keyword and path handling match `check`;
  * a failure stays with its project;
  * reports never overwrite foreign files or each other.

### Configuration, init and CLI

* `indexgap.json` next to the pages is found when check runs from elsewhere.
* `home` in the config works like `--home`.
* An ignore rule for `/` no longer accepts site-wide findings.
* `init` changes:
  * it checks a root-level static site from `.`;
  * it reads an existing config instead of shadowing it;
  * it rejects bad flags;
  * it quotes paths with spaces.
* `plan` and `brief` fixes:
  * single-letter intents are kept;
  * slug collisions use the dataset's own column;
  * long Cyrillic file names are capped.
* Piping into `head` no longer hides a failing `--strict`. An abbreviated
  `--lang` takes effect.

### Safety and speed

* robots.txt and hosting rules with many `*` wildcards are matched in linear
  time.
* A sitemap index on disk never goes to the network.
* `plan` briefs cannot be broken out of their comment.
* The zip size cap covers all tables together.
* `--dataset` checks on large sites no longer slow down quadratically.

## 1.28.0 — 2026-11-25

This release covers the five findings 1.27 deferred because the fix needed new
machinery. Each fix was measured on the demo site and on a large real
multilingual build: neither report changed. On the adversarial test sites only
the intended cases changed.

* **Hidden text is not visible text.** An FAQ question, a price or a rating
  hidden by the `hidden` attribute or by an inline
  `display:none` / `visibility:hidden` no longer counts as shown. This feeds
  `jsonld-faq-invisible` and `jsonld-mismatch`. These still count as visible:
  * `<details>` content and `hidden="until-found"`;
  * tab and accordion panels, and `aria-hidden` content;
  * React streaming placeholders;
  * an anti-flicker `<html>`/`<body>` hide.

  The text used by every other check is unchanged.
* **New `microdata-mismatch` warning.** A price, `lowPrice` or `highPrice` set
  in a microdata or RDFa attribute (`<meta itemprop="price" content="999">`)
  is now compared with the visible text, the same way JSON-LD is.
* **A template's shared text is not the site footer.** When one template is
  90% or more of the pages without `<main>`, its common body tail is now kept
  in duplicate comparison. So clones are near-duplicates whether or not other
  pages sit beside them. A real header or footer is still cut when:
  * it also appears outside the template;
  * it is marked up as a header or footer, or with the matching ARIA role;
  * it is made of links.
* **New `canonical-form` warning.** It covers a self-canonical in a form the
  file does not have:
  * `about.html` with canonical `/about/`, a 404 on static hosts;
  * `a/index.html` with canonical `/a`, which is a redirect.

  Host settings that make the form correct keep it quiet: `cleanUrls`,
  `trailingSlash`, or matching redirect rules.
* **A canonical to the http:// or www. variant is no longer "self".** Such a
  page gets `canonical-elsewhere` and is left out of the sitemap. It is
  compared with the address most pages use in their own canonicals, not with
  `--site`. A site written entirely on another address gets one note that
  suggests the right `--site`.

## 1.27.0 — 2026-11-24

A second adversarial round: ten testers built sites to fool 1.26 and reported
92 reproduced cases. 87 are fixed here, each with a regression test. Four are
deferred and one is by design. On a large real multilingual build the critical
count stays at 5. 35 declarative headings no longer count as questions, so
`no-question-headings` rises by 35.

### Closed pages and sitemaps

* **A sitemap no longer lowers `noindex` when it cannot be trusted.** This
  covers a stale or partial `sitemap.xml`, and one written for another host
  such as `localhost:3000`. It applies to `noindex` and `noindex-group`. When
  the sitemap lists fewer than half of the open pages, closed pages stay
  critical and the run says so.
* **Large closed catalogue branches (20 or more pages each) get
  `noindex-group`.** Closed documentation versions (`/1.2/`, `/v3/`, `/next/`)
  still count as a decision.
* **`portfolio` now counts like `check`.** It reads Next.js `robots.txt.body`,
  groups closed branches and checks `noindex` against a sitemap.
* **`--baseline`: a branch closed inside an accepted (ignored) group is new
  critical.** Pages absorbed into a group are no longer reported as gone.

### Facts

* **Fewer numbers pass without a match:**
  * a scale suffix no longer lets a page number match any row number: `$3k`
    next to `3 months` is critical;
  * a number from a column with a different measure no longer supports the
    page;
  * date and URL cells no longer give a row stray numbers.
* **More unit spellings are read:**
  * short units match long forms (`min` ↔ `minutes`);
  * CJK units followed by kana or hangul (`44分です`) are read.
* **Ranges:**
  * a year-like upper end of a price range is checked;
  * a descending range keeps its first end;
  * `$1,450 – 1600 Oak Avenue` is no longer a range.
* **Site constants need a rare second value.** A 5:3 split is per-row data.
* **Units in column names count** for computed totals (`rent_usd`,
  `deposit_months`).

### Framework builds

* **Pages under `/status/404/` and similar paths are checked.** Error pages are
  skipped only at the root.
* **SPA fallbacks and app shells are not checked as pages.** This covers
  `200.html`, the Gatsby app-shell fallback and Next.js `_global-error.html`.
* **A catch-all `200` rewrite is a soft 404, not a redirect.**
* **Fewer false findings on framework output:**
  * Next.js redirect stubs are not "empty shells";
  * an `x-default` to the language-redirect root is fine;
  * `check --sitemap` names redirect stubs listed in the sitemap.

### Structured data and AI search

* **JSON-LD `Infinity` / `1e400` no longer crashes the run.** NaN and Infinity
  are `jsonld-broken`.
* **`jsonld-mismatch` is stricter:**
  * a price is no longer matched from unrelated whole and cents numbers;
  * `16` is no longer matched by `$1,600`.
* **`jsonld-faq-invisible` checks more:**
  * the full question text is compared;
  * a nested FAQPage is checked too.
* **Fewer false or missed signals:**
  * `jsonld-no-type` flags `@context` without `@type`;
  * `ai-crawler-blocked` respects `Allow` rules;
  * empty or null author and date values do not count, and microdata or RDFa
    ones do;
  * a publisher given by `@id` reference counts;
  * "Who we are" is not a question.

### diff

* **Redirects that shadow pages still in the build are checked.** This covers
  Vercel `redirects` and Netlify forced rules.
* **Rules that never answer a crawler no longer hide 404s:**
  * a `_redirects` outside the publish directory;
  * conditional rules;
  * 404/410 answers.
* **A section rewritten to the home page is a soft 404.**
* **Sitewide canonical and URL-form changes are template changes.**
* **A meta-refresh into nothing is a warning.**
* **Findings follow a moved section.**
* **More redirect formats are read.**

### Generation, scale and configuration

* **`sitemap`:**
  * it no longer deletes or overwrites another tool's files;
  * it encodes `<loc>` and splits by size;
  * it warns about robots-blocked and over-long addresses;
  * it skips expired pages.
* **`plan` and `init`:**
  * `plan` keeps opposite-direction routes and reports slug collisions;
  * `init` keeps the site path and picks the right dataset.
* **LSH duplicate search:**
  * it is stable across baselines;
  * it no longer loses clone pairs;
  * the seams check is no longer quadratic: 30,000 pages take about 8 s
    instead of 105 s.
* **Configuration:**
  * one `indexgap.json` per run, applied whole even when the pages are deep in
    the project;
  * `content`, `aeo` and `freshness` settings are validated;
  * typos get a note;
  * `ignore` accepts full URLs.
* **Links:**
  * `hub-missing-links` works beside "nearby" blocks;
  * header `nofollow` stops the crawl;
  * `.md` / `.htm` / `INDEX.HTML` links are `wrong-link-form`;
  * unquoted meta refresh is a redirect;
  * nofollow links are kept;
  * links into an empty section get a note.

## 1.26.0 — 2026-11-17

Weak spots that a calibration run on a large real multilingual build showed,
plus the three cases left over from 1.25. On that build the critical findings
went from 142 to 5. The 5 that remain are real: four template duplicates and
one rule for parked translations.

* **Next.js builds: robots.txt and sitemap.xml are found.** The App Router
  writes them as routes: `robots.txt/` is a folder with `route.js`, and the
  response sits next to it in `robots.txt.body`. Both are now read from the
  build. The build's own `sitemap.xml` (a page list, not an index) is used
  without `--sitemap` for one thing only: a `noindex` page that the sitemap
  also leaves out is a decision and drops to info.
* **`noindex-group`.** When a section closes whole branches with one template
  rule, the report shows one finding instead of a hundred. It fires when three
  or more branches (`/visa/alpha/`, `/visa/beta/` …) are each at least 90%
  closed, with twenty or more pages in all, while most branches beside them
  stay open. The finding is critical, and the pages' own `noindex` becomes
  info. A sitemap that leaves them all out turns the finding into info.
* **`duplicate-risk`.** A template whose pages sit within five points of the
  near-duplicate threshold gets one warning. Before, each pair at 75–79% was a
  separate `similar` note, so the risk was spread over dozens of notes. One
  edit to the shared text then made the whole group critical at once. The
  warning covers five or more pages that differ in one path segment, and it
  lists them.
* **hreflang:**
  * links in `<body>` are no longer counted as alternates, and the page gets
    `hreflang-in-body`;
  * a return link that points at the http:// or www. variant, while the rest
    of the site uses another scheme or host, is a `hreflang-no-return`. The
    reference is the address the site itself uses most, not `--site`.
* **`template-skeleton` and `same-opening` are measured per section too.**
  Twenty stamped `/rent/` pages are reported even with seventy blog posts
  beside them.
* **argparse speaks Russian.** In Russian, the help scaffolding and argument
  errors (`error: the following arguments are required`) are translated too,
  on Python 3.9 to 3.15.

## 1.25.0 — 2026-11-16

An adversarial release: eight independent testers built sites designed to fool
IndexGap 1.24 and reported 76 reproduced cases where the report was wrong.
73 are fixed here, each with a regression test (about 110 new tests). The
other 3 are minor and wait for a later release. Expect **more findings** after
the upgrade: most fixes are about problems the report used to miss. A run on a
large real multilingual site found 4 new critical template clones and dropped
31 false title and description warnings. Its total went from 1876 findings to
1870.

### Pages closed from the index

* A canonical to the **home page or a section hub** is no longer taken for a
  print copy. Such pages get `canonical-elsewhere` and keep their other
  findings. Only print, AMP, PDF, embed, preview, mobile and pagination copies
  still count as variants.
* **robots.txt** has two new findings:
  * a `User-agent: Googlebot` group with `Disallow: /` is critical
    `robots-blocks-all`;
  * a partial block of an AI-search crawler or Bingbot (`Disallow: /rent/` for
    OAI-SearchBot) is `ai-crawler-blocked`.
* **noindex findings stay critical** in more cases:
  * a closed section still listed in `sitemap.xml` is no longer lowered to info
    as "looks like a decision";
  * pages listed in the sitemap with `?utm_…` are no longer lowered either;
  * neither are pages in a sitemap index whose child file could not be read.
* A `meta refresh` inside a `<script>` string or a `<template>` no longer turns
  a page into a redirect stub.
* `X-Robots-Tag: nosnippet` and `max-snippet:0` from `_headers`,
  `netlify.toml` or `vercel.json` are applied.
* Every draft marker gets a `still-draft` finding. A future publish date is
  info.

### Fact check against the dataset

* **When two values split a column evenly** (a deposit of 2 or 3 months),
  neither is a site-wide constant any more, so swapped values are reported.
* **Dataset cells with a glued unit** support the page: `34min`, `1450EUR`,
  `45m²`, `145000円`, `34分`.
* **Number spellings now read correctly:**
  * hyphenated compounds: `a 55-minute commute`, `a six-month deposit`;
  * singular and short units: `4 month`, `44 min`, `hrs`;
  * a space after the currency sign: `$ 2,900`;
  * both ends of a range: `$1,600–2,400`, `4 to 6 months`;
  * every item of a list: `3, 4 or 5 months`;
  * the `k` suffix: `$1.6k`;
  * CJK compounds: `14万5000円`.
* **"Computed from the row"** no longer accepts squares or calculations whose
  units do not match.
* **`<title>` and meta description** are fact-checked too.
* **Datasets:**
  * JSON (an array of objects, `{"rows": [...]}`, JSON Lines) is read, not
    misread as CSV;
  * an empty dataset is reported;
  * `--no-content --dataset` says that fact-checking was off.

### Languages

* **`fact-drift`:**
  * a changed percentage or a price in an explicit currency (€35 → €70) is no
    longer excused as a currency conversion;
  * an `x-default` that points at a shared language selector no longer switches
    the check off for the whole site;
  * bidi marks (`&rlm;`) next to a number no longer hide it;
  * Turkish `%85` and `TL` are read.
* **`lang-script-mismatch`** tells Chinese, Japanese and Korean apart. One
  inline `<code>` no longer turns language checks off.
* Thai, Lao, Khmer and Burmese titles are measured at their real width.
* Greek and Thai question headings count as questions.

### Templates and structure

* **Detection is wider:**
  * near-duplicate detection on sites over 400 pages no longer loses
    slot-substituted clones;
  * `low-uniqueness` is also measured per section;
  * `template-skeleton` catches headings that repeat the page's subject.
* **Redirect stubs** that point at a page missing from the build are a
  `broken-link`.
* **Pages reachable only through a `nofollow` hub** are `unreachable`.
* **`stale-year`:**
  * works under a path prefix (`--site https://example.com/blog`);
  * reads `in 2023,` and `for 2023.`.
* **URL collisions**: pages skipped because two files give the same URL are
  listed in the report, not only on the console.

### Comparing runs

* **`diff`:**
  * an SPA fallback (`/* /index.html 200`) is not a redirect, so deleted pages
    stay critical;
  * `:splat` and `$1` redirect targets are checked against the new build.
* **`check --baseline` and `diff` compare findings by their full subject.** A
  new `subject` field in the JSON lists every broken link, duplicate partner
  and invented number:
  * a new broken link after the first three is reported;
  * a second invented number on a page that already had one is reported;
  * fixing one item of a group is no longer a false "new" finding.
* **What counts as gone is stricter:**
  * a run without the dataset no longer reports fact findings as gone;
  * findings accepted through `ignore` are listed as accepted, not gone.
* **`doctor --baseline`/`--history`:**
  * a run without an index export no longer reports pages as back in the index;
  * runs from the same second are ordered correctly;
  * trend lines no longer split by output language.
* **`portfolio`** honours the `profile` and `dataset` in `indexgap.json`.
* **`brief`** gives colliding slugs their own files.
* The **HTML "Start here"** lists site-level criticals first.

### doctor

* **Index statuses:**
  * "Indexed: No", "Non-indexed" and "De-indexed" are not counted as indexed;
  * the Coverage column wins over an HTTP "Status: OK" column;
  * "Indexed, though blocked by robots.txt" zips count as indexed;
  * the `Indexation` summary counts pages, not URL spellings.
* **Gaps by section**: small sections stay in the table beside a dominant one.
* **Paths and hosts:**
  * root-relative paths resolve correctly under a `--site` path prefix;
  * slugs with a dot count as pages.
* **Access logs:**
  * the host field of JSON/CDN logs is respected;
  * a nested response status is read;
  * redirects and HEAD requests do not count as pages opened by AI search.
* **Citations** on another host get their own list.

### Robustness

* **No more tracebacks:**
  * a malformed log line;
  * a dataset cell over 128 KB;
  * a malformed `--site`.
* **Wrong config types are refused:**
  * a string where `indexgap.json` expects a list (`fact_units`) is rejected
    instead of being split into letters;
  * `--site` with a query string is rejected.
* **Build contents:**
  * symlinked directories are checked;
  * undeclared KOI8-R pages are detected.

## 1.24.0 — 2026-11-15

Four reports from the community — two pull requests by kirvahe merged as they
were, two issues fixed here. Thank you.

* **`stale-year` has an address** (#29). The finding is addressed to its
  section — `/plumbing/`, or `/` for the root — instead of an empty URL, so a
  baseline tells two sections apart and `ignore` can accept one of them. It
  stays in the site brief. A baseline taken with 1.23 shows each `stale-year`
  once as new and once as gone on the first run.
* **Numbers written as words** (#30). `check-by-eye` lists a number written out
  before one of the project's units — `twelve months`, `двенадцать месяцев` —
  in English and Russian, 2 to 99, shown as written. It is `info`, so `--strict`
  is not affected; a page with no written-out numbers gets the same output.
* **A canonical to a sibling page is not a copy** (#31). A canonical that
  points at an open page with another name and almost no common text — what a
  template does when it takes the address from the wrong variable — was a note,
  and the page's other findings disappeared with it: one template mistake took
  a demo run from 6 critical findings to 2. Now one such page is a warning,
  several pointed at the same page are critical, and they keep their other
  findings. Print copies, older versions with the same name and the same text
  at another address are still notes.
* **A number computed from the row** (#32). A product of two numbers of the
  page's own row, or a percentage of one (`$4,350` with `$1,450` and
  `3 months`), at least 100 and on a row of at most 12 numbers, goes from
  `unsupported-number` to `check-by-eye` with the arithmetic shown. Sums are not
  read: on a long row they explain almost any number. A column with the computed
  value is still the surest way.
* Tests close the files they read; CONTRIBUTING and the README scenario count
  are up to date.

## 1.23.0 — 2026-11-05

* **Prices and percentages in every script.** Currency words are read in
  Persian (`۳۵ دلار`), Urdu, Bengali, Hindi, Thai, Hebrew, Ukrainian, Japanese
  (`35ドル`), Chinese (`35美元`) and Korean (`35달러`); local dollar signs and
  abbreviations — `S$`, `HK$`, `A$`, `C$`, `R$`, `US$`, `RM`, `Rp`, `Rs.` — are
  prices in their own currency; a percentage written as a word (`85 per cent`,
  `85 процентов`, `۸۵ درصد`, `85 Prozent`) is a percentage. Before, these pages
  had no prices at all for `fact-drift` and the content checks.
* **A list shares its unit.** In `29, 49 and 149 dollars` or
  `۲۹، ۴۹، ۱۴۹ و ۲۴۹ دلار` every number is a price, not only the last one.
  A year before a comma (`In 2026, 15%`) is not a list.
* **`fact-drift` tells localisation from drift.** Prices converted under the
  same `$` sign — every number off by one factor, such as pesos against dollars
  — are not flagged; nor is a translation that shows clearly more prices than
  the original (a worked example the original lacks is a different text).
  On the ten-language calibration catalogue the wider parsing found three
  candidates, all of them one of these two cases; with the guards the result is
  zero false findings, and `check` on the whole catalogue is unchanged.

## 1.22.0 — 2026-11-03

* **`fact-drift` — the same fact in every language.** Prices and percentages
  of a page are compared with its translations in the same hreflang cluster:
  a `$35` fee that became `53 دولار` in the Arabic version, an 85% that became
  58% in the Indonesian one. The reference is the `x-default` target, else the
  English version. Compared only within one currency (a version that shows
  local prices on purpose is localised, not drifted); a translation that only
  drops a number is not flagged; closed translations are left out. Calibrated
  on a live ten-language catalogue: 294 clusters, 72 compared pairs, no false
  findings.
* **`doctor --history reports/`** keeps every run in that folder, compares it
  with the previous one automatically (no `--baseline`) and draws
  `reports/trend.html` — the funnel steps and AI-search coverage run by run,
  as an inline SVG chart with no dependencies.
* **Currency words after the number** in more languages: `35 dolar`,
  `35 долларов`, `1 200 евро` are prices now.

## 1.21.1 — 2026-11-03

* **Calibration sites are no longer named.** Checks are tuned on live
  projects; the repository now keeps only the general part. Code comments,
  tests, examples, skills and this changelog describe those sites as "a live
  multilingual catalogue", "a live community site" and so on; fixtures moved
  to a neutral niche with the same structure (same word forms, same question
  shapes, same scripts). `tests/test_no_private_names.py` fails if a known
  project name comes back — it stores SHA-256 hashes only. CONTRIBUTING has
  the rule.
* **`release-notes` workflow** rewrites the notes of already published GitHub
  releases from `CHANGELOG.md` on `main` (`workflow_dispatch`, `tags: all` or a
  list). Code, tags and PyPI files are untouched.

## 1.21.0 — 2026-11-03

Calibrated on a live multilingual catalogue: several thousand pages in ten
languages, including Arabic, Urdu, Persian, Hindi, Bengali, Chinese, Indonesian
and Malay.

* **`doctor --baseline old-doctor.json`** — what changed since the last run:
  funnel steps, pages that dropped out of the index or the sitemap and pages
  that came back, sections that newly became gaps or closed, AI bots that
  appeared or vanished from the logs. In the terminal and in the JSON under
  `baseline`.
* **`lang-text-mismatch`** — the script is right, the language is not: English
  under `lang="de"`, Indonesian under `lang="ms"`, Arabic under `lang="fa"`.
  New zero-dependency language identification by function words for about
  twenty languages (`indexgap/langid.py`); Indonesian and Malay are told apart
  by the everyday words that differ. No verdict unless one language clearly
  leads. On 400 sampled live pages: 394 matched their declared language,
  3 were correctly found to be in English (parked untranslated pages), 3 got
  no verdict.
  `img-alt-language` now also catches Latin-script alts in another
  Latin-script language.
* **Question headings in every language.** Question words now count in
  German, French, Spanish, Portuguese, Italian, Indonesian, Malay, Turkish,
  Arabic, Persian and Urdu at the start of a heading, and in Hindi, Bengali,
  Urdu, Persian, Chinese, Japanese and Korean anywhere in it. On the live site
  this removed 150 of 1,024 `no-question-headings`.
* **A closed page that is also left out of the sitemap is a decision.** With
  `--sitemap`, `noindex` on such a page is info, not critical; a closed page
  that the sitemap lists stays critical. On the live site all 136 critical
  `noindex` were legal and service pages deliberately left out of the
  sitemap, and they pushed real problems out of "fix in this order".
* **`doctor --verify-bots`** checks bot addresses against the ranges OpenAI,
  Perplexity, Google and Bing publish, or DNS where documented, and drops
  spoofed requests. Network only on that flag; Anthropic bots stay "not
  checked" because no ranges are published.
* **Vercel log drains** are read: the request sits under `proxy` and the
  User-Agent is a list. Such a log used to read as "no bots".
* **Sitemap entries are shown as written.** "In the sitemap but not on the
  site" printed the comparison key, which drops `www` — a sitemap of `www` URLs
  appeared to list the same addresses without `www`.
* **Counting words in more languages** for "check by eye": `3 Schritte`,
  `5 pasos`, `4 langkah`, `15 janvier` are not facts; `12 Jahre` still is.
* `re.split` with a positional `maxsplit`, deprecated in Python 3.13, fixed.

## 1.20.0 — 2026-11-02

* **AI crawlers from the server logs.** `doctor --logs access.log` (combined
  format or CDN JSON lines, `.gz` too, repeatable) shows which bots fetched
  which pages, split by purpose: training (GPTBot, ClaudeBot, CCBot), AI
  search (OAI-SearchBot, Claude-SearchBot, PerplexityBot) and fetches on a
  person's request (ChatGPT-User, Claude-User, Perplexity-User). A new funnel
  step, "opened by AI search", counts only the last two; sections AI search
  skips are highlighted like any gap by section; an AI bot that gets 401/403
  on most requests is named as a CDN or WAF block rather than robots.txt;
  errors are grouped by bot and status. No keys, no network. The User-Agent
  caveat is stated in the report.
* **Citations in the funnel.** `doctor --cite result.json` adds an
  `indexgap cite` measurement to the funnel next to Copilot's: cited pages,
  cited pages missing from the sitemap or closed from the index, and a "cited"
  column in gaps by section. `cite` now records in how many runs each URL was
  cited (`url_hits`); older measurements still read.
* **Measurements compared.** `cite --baseline old.json` compares a fresh
  measurement with a previous one, `--against new.json` compares two files
  without sending anything. A shift is "notable" only when an exact Fisher
  test separates it from noise (p ≤ 0.1), per question and per provider;
  competitors that appeared and dropped out are listed.
* **Agent skill `indexgap-cite`** (Russian and English) walks the agent from
  the logs to a dry run, the person's consent to spend, the measurement, the
  comparison and the funnel, and says what not to promise. `init` installs it
  and mentions it in AGENTS.md.
* **Numbers in every notation.** The invented-number check now reads Indian
  grouping (`12,34,567`), the Swiss apostrophe (`1'234.50`), the Arabic `٫` `٬`
  `٪` and the full-width `％`, scale words and signs (`万`, `億`, `만`, `억`,
  `тыс`, `млн`, `млрд`, million, billion, lakh, crore, Mio, Mrd…) and currency
  after the number (`9.900 €`, `9,900 ₪`, `٩٩٠٠ دولار`, `5万元`). `₹12,34,567`
  was read as 12.34; an invented `٩٥٪`, `9.900 €` or `5万元` was only "check
  by eye". The finding shows the number as written (`5万元`, not `50000 万元`).
  A number with a scale word in the data counts both as written and scaled.
* **Image alts in every language.** `img-alt-filler`: an alt that is a
  placeholder or a file name ("image", "фото", "صورة", "画像1", `IMG_2034.jpg`).
  `img-alt-language`: alts in another script than the page's `lang` — an
  untranslated template. An empty `alt=""` is decoration as WCAG intends, not a
  missing alt; it is reported only when every image on the page is marked so.
* **A test battery across languages:** 31 number cases and 21 alt cases in
  Arabic, Persian, Hebrew, Hindi, Thai, Chinese, Japanese, Korean, Greek,
  Russian and Western European notations, each through a real `check` run.

## 1.19.0 — 2026-11-02

* **Gaps by section.** `doctor`, and `check` when given a sitemap or an index
  export, split the funnel's losses by URL section and highlight the section
  that loses noticeably more than the rest of the site:
  `/rent/  lost 16 of 20  ← the gap is here`. "40 pages are not indexed" did
  not say what to fix; a section that loses most of them usually has one
  cause — its template, its hub links, its sitemap. A section is compared with
  the rest of the site, not with the average, which one bad section drags
  down. Sections under five pages are not highlighted, closed pages are not
  counted as lost, and a site that keeps everything under one folder
  (`/blog/…`) is split one level down. A subsection that holds the loss
  (`/rent/moscow/`) is named instead of its parent. The table is in the
  terminal, in the HTML report and in the JSON under `segments`.
* **`cite --dataset` works.** Taking the questions from the keyword set called
  a function that did not exist and ended in a `NameError` traceback. CI now
  runs pyflakes over the package, which catches a name like that without
  running the code.
* **`cite` compares domains correctly.** Removing `www.` used
  `lstrip("www.")`, which strips any leading `w` and dot: for `wise.com`,
  links to someone else's `ise.com` counted as yours, and competitors came out
  as `ikipedia.org` or `eb.dev`. Port, letter case and a trailing dot no
  longer split one host in two, and `--domain https://example.com/` now means
  `example.com`, not `https:`.
* **The docs site builds the same on every machine.** The `js-shell` finding
  had a second, stale wording in unused code, and `tools/build_docs.py`
  picked whichever file the file system listed first. The `fetch --render`
  tests also pass when run as root.

## 1.18.1 — 2026-10-31

* **Project skills that went stale are named.** `indexgap init` copies the
  skills into the project's `.claude/skills/`; `pipx upgrade` updates only the
  package. Two real projects still carried 1.14's skills, so their agent read
  instructions without `diff`, `fetch` or the new checks. `check` and `brief`
  now say which skills come from another version and that `indexgap init`
  refreshes them without touching `indexgap.json`.

## 1.18.0 — 2026-10-30

Everything 1.17.0 listed as "not yet", closed.

* **`indexgap fetch --crawl`** follows links breadth first from the home page
  and the sitemap. Every page records how it was found (`found_by`,
  `linked_from`); the summary lists pages found only by links — missing from
  the sitemap — and sitemap URLs no fetched page links to, plus broken links
  with the page they came from. Output is the same whatever `--jobs` is.
* **`indexgap fetch --render`** saves the DOM an installed Chrome, Chromium or
  Edge draws, for pages JavaScript builds (`--browser PATH` if it is not found).
  The browser reaches only the site: all its traffic, loopback included, goes
  through a proxy the package runs, which connects only to the site's host and
  port at the address resolved once — no other host, no DNS switch mid-run, no
  neighbouring port on your own machine, no cloud metadata address; WebRTC
  does not go around it. The
  sandbox stays on — as root on Linux it refuses until `--browser-no-sandbox`
  accepts the risk. A browser that hangs is killed after 60 s and the raw HTML
  is kept. Without `--render`, pages that look like empty JS shells are counted
  and the summary says to rerun with it.
* **`indexgap diff --dataset`** (and `--keyword`): the dataset is applied to
  both builds, so a number that is not in the data and is new in NEW is a
  `new-finding`. Before, diff compared invented numbers only when
  `indexgap.json` named a dataset. The JSON records it under `dataset`.
* **The GitHub Action runs `diff`.** A new input `old-root` (the previous
  build) runs `indexgap diff` after `check` in the same step: report and data
  in the same artifact, outputs `diff-report` and `diff-data`, its own summary
  on the run page, and with `strict` the step fails if either run fails.
  `diff-args` passes anything else to `diff`. Without `root` the new build is
  the `root` in `indexgap.json`.
* **`python -m indexgap.summary` reads diff data**: counts by level and the
  critical items, instead of refusing it.
* **`portfolio` reads robots.txt for reachability**, as `check` and `doctor`
  do: links on a page robots.txt blocks no longer make other pages reachable.
  A build robots.txt of a site under a base path is not the host's and is not
  applied (a note says so) unless the project names one in `robots`.
* **Memory**: paragraphs are stored as spans of the page text, not a second
  copy. A 3,000-page build peaks 20% lower in one process and 32% lower in
  parallel, with the same wall time and byte-identical output.

1,194 tests on 3.9, 3.12 and 3.15.

## 1.17.0 — 2026-10-30

What 1.16.0 left open, closed — and three commands the package was missing.

**New**

* **`indexgap diff OLD NEW --site URL`** — what a deploy breaks, before it goes
  live. Two builds of the same site are compared: pages that disappear with no
  redirect (`_redirects`, `netlify.toml`, `vercel.json` are read), pages that
  close (noindex, a canonical elsewhere, a draft), titles, H1s and descriptions
  changed across most of one URL template, text cut by more than half, new
  pages per template, and critical findings the old build did not have. HTML and
  JSON like `check`; `--strict` fails on anything critical.
* **`indexgap fetch https://example.com --out-dir ./live`** — for a site you
  have no build of. URLs come from the sitemap (from `--sitemap`, robots.txt or
  `/sitemap.xml`); robots.txt is obeyed, other hosts are never requested, 500
  pages by default (`--all` to lift it). Pages are saved so that `check` reads
  them back under the same addresses, `X-Robots-Tag` headers go into `_headers`,
  statuses and redirects into `fetch.json`. It prints the next command to run.
* **Risk per template.** `check` groups pages by URL pattern and scores each
  template 0–100 by how many of its pages carry critical findings and warnings,
  weighted by severity. The five riskiest are printed, all are in the JSON
  under `templates` and in the report.
* **`lang-script-mismatch`** (warning): `<html lang="en">` over Chinese or
  Korean text. Search engines, screen readers and this package's own hreflang
  checks trust `lang`.
* **`wrong-link-form`** (warning): a link that reaches a page only because the
  checker forgives the difference — `/about.html` for `about/index.html`,
  `/faq/` for `faq.html`, another letter case. Static hosts answer 404. A
  redirect rule that covers the link silences it.

**Fixed**

* Hubs: letter pages of an A–Z index count as listings at any size, sibling
  pagination (`/plumbing-2/`) is pagination, and a rotating "nearby" block on
  the kids no longer hides a hub that links two of twenty.
* Links on pages closed in robots.txt no longer make other pages reachable —
  the crawler never reads them. `check` and `doctor` agree on it.
* `vercel.json` sources with regex groups (`:id(\d+)`, `((?!blog).*)`,
  `(.*)\.pdf`) match; a rule that cannot be read is named, not skipped
  silently.
* Dotted slugs (`/v1.2/`, `/asp.net`) and folders holding only a PDF are checked
  for broken links; only real file extensions are skipped.
* An inline `values = { "X-Robots-Tag" = "noindex" }` in `netlify.toml` closes
  pages again (a 1.16.0 regression).
* Pages over 4 KB got different verdicts than short ones: the `TODO` in a copy
  button and the "page with code" rule for `unfilled-slot` only worked on short
  pages.
* `fetch` prints remote text without control characters, so a crafted
  `Location` header cannot become a GitHub Actions command in a CI log.

**Memory**: word lists are shared instead of copied and link captions are
interned; a 3,000-page, 211 MB build peaks at 710 MB instead of 907 MB, with
byte-identical output.

1,142 tests on 3.9, 3.12 and 3.15.

## 1.16.0 — 2026-10-30

Four adversarial batteries against 1.13–1.15 — 86 scenarios on the page
signals, 59 on doctor, plan and CI, 74 on links, hubs and hosting rules — a
review of the concept, and fifteen built sites the package had never seen
(Japanese, Chinese, Korean, Russian and Persian docs; a 3,567-page Starlight
directory; a 6,238-page mdBook + rustdoc build). Roughly a third of the
scenarios failed. This release closes them.

**The concept**

* **A template is a unit, not only the whole site.** "Fix it once in the
  template" required a finding on 90% of *all* pages, so on a site where 170
  `/plumbing/<city>/` pages sit next to 30 blog posts it never fired. Pages are
  now also grouped by URL pattern; a finding on 90% of a 20+ page pattern is
  one template brief, and only those pages are collapsed into it — a blog post
  with the same finding keeps its own brief.
* **A dataset that joins nothing is loud.** When the dataset matched under half
  of the pages, the fact check silently checked nothing. Rows are now matched
  by a `slug`/`url`/`path` column first, a site-level `dataset-unbound` warning
  says how many pages found no row, and the rows that have no page are listed.
* **Accepted on purpose.** `"ignore": {"code": ["/path/*"]}` in `indexgap.json`
  keeps a finding out of the score, the briefs and `--strict`; the JSON keeps
  it under `accepted`. An unknown code is an error.
* **City-swap clones are near-duplicates again** when a facts box and a
  nearby-cities block differ: substituted slots are measured by token share in
  short runs, so they no longer hide a page that is otherwise identical.
* **`stale-year` judges a section's template**, not a page: one past year in
  five or more titles and a third of the section. "2019 Honda Civic" is about
  2019; "ES2017", "SQL Server 2019" are versions.
* **Advice that fits programmatic pages.** Near-duplicate help no longer says
  "point the canonical at one" for pages built for different cities — that
  hides the pages the site exists for; give each its own data, or merge pages
  for one query. Question headings and the short first paragraph are labelled
  heuristics, not search engine rules.
* **The 1,000-row Search Console export cap** is named when an export has
  exactly 1,000 URLs: whatever did not fit would otherwise count as "not
  indexed".

**False alarms closed**

* `unfilled-slot` was critical on 89 of 89 sampled documentation pages. With
  a dataset its columns decide whose variable `{{city}}` is; without one, a
  page with code examples gets a warning. `{{ft^2}}` is notation; `undefined`
  in "null vs undefined in TypeScript" is a topic, not a seam.
* Translations sharing a title or description are not duplicates.
* A `TODO` inside an attribute (Starlight's copy button) is not page text.
* Hosting rules: a `_headers` rule for another host — Cloudflare's own
  `https://:project.pages.dev/*` preview recipe — closed the whole production
  site; it no longer applies, and `! X-Robots-Tag` reopens. A commented-out
  `X-Robots-Tag` in `netlify.toml` is not a rule. `vercel.json` entries with
  `has`/`missing` apply only when their host condition matches the site.
  `bingbot: noindex` does not close a page for Google.
* Under `--site https://company.com/docs/`, links to `/pricing` or to other
  GitHub Pages projects are another part of the domain, not broken links; the
  build's own `robots.txt` there is not the host's and is not judged.
* Hubs: numeric slugs (`/products/1001/`) are pages, not pagination; a
  site-wide table of contents (mdBook's `toc.html`) links the section; a
  canonical twin is not a missing kid; Sphinx `_modules` is not a section.
* `noindex` on print, toc, search and 404 pages is info: generators close them
  on purpose.
* `plan` intent: Russian word forms (аренду, цену, стоимости, лучших, отзывов,
  недорогие) are labelled; "или", "how to book", "order of operations", "tank
  top", "vs code" are no longer commercial or transactional.

**doctor**

* A Performance export next to Bing or Yandex index lists was read as Google's
  index, and pages without impressions became "missing only from Google".
  Impressions are now detected per source and never judged as an index.
* near-page-one reads Portuguese, Indonesian, Turkish, Vietnamese and
  Ukrainian headers, never takes "Средняя позиция показа" for impressions,
  reads `3,000` as three thousand, leaves out closed pages, names the engine
  of every row, and sums rows split by fragments, http/https and `?utm_`.
* URLs are printed and stored as URLs, not internal keys; causes have stable
  `id`s; `duplicate_method` is a code.

**CI and data**

* Baseline: findings with a subject — which bot, which link target, which twin
  — are new when a new subject appears; unblocking OAI-SearchBot and blocking
  PerplexityBot used to read as "nothing new". A baseline saved with a BOM is
  read.
* `check` exits 2 when the `--sitemap` it was given cannot be read; `sitemap`
  refuses to write an empty file when every page is closed (`--force` to
  insist).
* The Action fails loudly on an unbalanced quote in `args` instead of dropping
  them, gives every run its own directory, and writes the step summary in
  UTF-8 on Windows. `indexgap.summary` refuses doctor, portfolio and plan JSON.
* `plan`'s rejected rows carry a stable `code`.
* `hub-missing-links` is one pass: 11 s → under 0.1 s on 40,000 pages.
* The root overview skill exists in English (`SKILL.en.md`); the stale
  `PUSH.md` is gone.

1,034 tests on 3.9, 3.12 and 3.15.

## 1.15.0 — 2026-10-29

Nine additions from a public list of 232 SEO tactics, sorted by one rule: what
a build-time, offline tool can check honestly for a programmatic site. Most of
the list is outreach, reviews and video — not this package's job. Twenty-odd
items were already covered; these were not.

* **`jsonld-mismatch`** (warning). The markup names an Offer price, an aggregate
  rating or a review count the visible text does not contain, in any spelling —
  `1,600`, `1 600` and `1600.00` are one number. Google's guidelines require
  markup to describe what the reader sees; generated markup drifts when the
  template takes it from one dataset column and the text from another.
* **`hub-missing-links`** (warning). A section page — `/plumbing/` — that does
  not link to some of its pages. One finding per section, naming them. Links
  from the section's pagination and from listing pages inside it (five or more
  links to the section's pages, as alphabetical indexes have) count. On dplyr's
  built site: 32 of 116 reference pages that the reference index does not list.
* **`stale-year`** (warning). "Best plumbers 2024" in 2026: a past year at the
  end of a title or H1, after "in"/"for", or next to best/top/prices/guide. A
  page with an earlier publication date, or with the year in its address, is
  history and is not reported; neither are "Windows 2000" or "since 2015".
* **`title-h1-mismatch`** (info): the title and the H1 share no word, with
  word forms (`plumber`/`plumbers`) and article prefixes (`أدلة`/`الأدلة`) taken
  into account.
* **`no-og`** (info): no og:title or og:image. **`no-viewport`** (warning): no
  meta viewport — Google indexes the mobile version.
* **`heavy-html`** (warning): HTML over 2 MB — Googlebot reads the first 2 MB of
  a file (Google's documentation, updated 2026-02-03). **`heavy-images`** (info,
  one per site): images over 1 MB in the build, the heaviest named.
* **`doctor`: near page one.** From a Search Console Performance → Pages export,
  pages at average positions 8–20 with at least 50 impressions, most impressions
  first — the cheapest pages to improve. Printed and written to the JSON as
  `near_page_one`.
* **`plan`: query intent.** Every kept keyword is labelled transactional (buy,
  price, near me, купить, цена), commercial (best, vs, reviews, лучшие, отзывы),
  informational (how, what, как, что) or left unlabelled; the counts are printed
  and the label is in the JSON, so the pages that bring customers can be
  generated first. Whole words only: "bestiary" is not "best".

Checked against ten built sites (APISIX, dplyr, hugo-theme-relearn, Zola,
MkDocs, a live events site, a live community site, a multilingual catalogue of several thousand pages, this package's own
docs): `no-viewport` and `jsonld-mismatch` stayed silent, as they should; two
false alarms the run found — a blog post about a past year, an Arabic article
prefix — were fixed before release. The demo site's titles lost their "in 2026"
so the demo does not age into `stale-year`, and gained a viewport. This
package's own docs had no og:image on any of 85 pages; they have a card now.

941 tests on 3.9, 3.12 and 3.15.

## 1.14.0 — 2026-10-19

**Big sites fit.** The scale reviewer generated programmatic sites of 5,000 to
100,000 pages. Time grew linearly, about 10 ms a page; memory did not fit: a
50,000-page `check` needed 18 GB, more than a 16 GB CI runner has, and 7 GB
ended at about 17,000 pages. Now:

| | 1.13.1 | 1.14.0 |
|---|---|---|
| `check`, 50,000 generated pages | 516 s CPU, 18.1 GB | 150 s, 5.1 GB |
| `check`, 100,000 | about 36 GB (not run) | 389 s, 9.8 GB |
| `sitemap`, 50,000 | 230 s | 39 s |
| Apache APISIX, 5,546 pages | 104 s, 1.14 GB | 31 s, 0.58 GB |
| hugo-theme-relearn, 2,298 pages | 25 s, 324 MB | 6.4 s, 180 MB |

* Pages are parsed in up to eight processes (`INDEXGAP_JOBS` sets the number;
  sites under 2,000 pages and library calls stay in one). The output is the same
  byte for byte, whatever the number of processes and whatever `PYTHONHASHSEED`.
* Near-duplicates: shingles hashed once per word, signatures streamed instead of
  every page's shingle sets held at once, no union set per candidate pair.
* Boilerplate is counted in bounded memory with identical results; words are
  interned; `url_key` and `normalize_url` are memoised — sidebars repeat the
  same thousand links on every page.
* Two inputs were quadratic: a site where every page has a twin URL (`x.html`
  beside `x/index.html`), and the directory walk order leaking into output; the
  walk is sorted now, so the lists in the console are the same on every machine.
* Near-duplicate group briefs are named after the group's first page instead of
  `group-NNN.md`: one new pair used to renumber hundreds of files.

On relearn the findings are identical to 1.13.1. On APISIX the near-duplicate
findings are identical; 52 of 275 `similar` pairs (info, 0.55–0.73) went and 40
came — that band is sampled by LSH, and the new hashing samples it differently.

913 tests on 3.9, 3.12 and 3.15.

## 1.13.1 — 2026-10-18

* **Markdown with Windows line endings.** A file saved with CRLF was one block:
  `\r\n\r\n` did not count as an empty line, so paragraphs, list items and
  pipe tables of 1.13.0 were wrong on every such file. Line endings are
  normalised before Markdown is read. Found by the Windows job of CI on the
  1.13.0 tag — the test of it now writes CRLF on every system.
* The wrong-root hint prints its path with forward slashes on Windows too.
* The GitHub Action takes an `artifact` name, and replaces the artifact if it
  exists: used twice in one job, the second upload failed with 409.

## 1.13.0 — 2026-10-18

The third audit. Eight reviewers at once, each from a side the previous two did
not cover: twelve more site generators, a seeded 757-page catalogue measuring
what is *missed* rather than what is wrongly reported, messy input, scale,
the truth of the documentation, an agent following the skills on a generator
project, mutation testing of the suite, and the tools indexgap competes with.
Tests: 573 → 911. Across eleven of the twelve new sites critical findings went
from 14,699 to 2,720; what remains was sampled by hand.

**What it now catches that it did not**

* **`unfilled-slot`** (critical). The most programmatic of programmatic
  failures had no check at all: `{{city}}`, `{city}`, `${city}`, `%CITY%`,
  `{% %}` in the visible text, title, description, headings or JSON-LD;
  `undefined`, `NaN`, `null`, `None`, `[object Object]`, `$NaN`; a bracketed
  dataset column such as `[City]`; lorem ipsum. An empty place in a title or a
  heading — `Plumbers in , TX`, a title opening with ` | Brand` — is a warning.
  Code blocks, scripts, comments, TeX formulas and Markdown sources (where
  `{{ }}` is Hugo's and Jekyll's own syntax) are not judged. On the seeded
  catalogue: 40 pages found, none of them false; on a live events site, a live community site and
  a multilingual catalogue: nothing, as it should be.
* **`llm-leftover`** (warning): "As an AI language model…", "Certainly! Here
  is…", "Конечно! Вот…" left in place of the text. **`mojibake`** (warning):
  `CafÃ©`, `Weâ€™re` — UTF-8 read as Latin-1 somewhere in the pipeline.
* **`broken-link`** (warning). `link_graph` had always collected links to pages
  the build does not have, and used them only to guess a wrong root. Now each
  page gets one finding naming the targets. A link counts only if it points
  into a section that is in the build (checking `/blog` does not make every link
  to `/pricing` broken), assets and feeds are not pages, and the build's own
  server routes are known: Next.js `[lang]/start/page.js`, route groups,
  `[...slug]`. A catalogue's hundreds of links to its dynamic `/en/start` were
  the false alarm that made this rule.
* **`robots-blocks-page`** (critical). robots.txt rules were parsed but only
  `Disallow: /` was read. Each indexable page is now matched the way Google
  matches: the agent's own group beats `*`, the longest rule wins, `Allow` wins
  a tie, `*` and `$` work.
* **X-Robots-Tag from hosting files.** `noindex` sent as a header from
  `_headers` (Netlify, Cloudflare Pages), `netlify.toml` or `vercel.json` — in
  the build or one level up — closes the pages it matches, and is named.

**False alarms on twelve more generators.** Hugo, Docusaurus with i18n,
VitePress, Hexo, Pelican, Gatsby, Nuxt, Eleventy, pkgdown, Docsify, Next.js;
about 15,000 findings, most of them critical, came from six causes:

* hreflang and content were judged on pages that will never be in the index —
  Hugo's print copies (`index.print.html`, canonical to the main page), old
  documentation versions. They are not any more; a translation whose canonical
  points at another language is still reported, because that is the conflict
  that kills the cluster.
* One decision to close a page gave two criticals (`noindex` and
  `canonical-elsewhere`); a closed section of 4,000 pages gave 8,000. Now: one
  finding per page, and a section where at least 90% of 20 or more pages are
  closed becomes one note, its pages lowered to info. A whole closed site is
  still the disaster it was. A copy canonicalised to an open page of the same
  language is info ("consolidated variant").
* `.md` files inside a built site — Hugo's `index.source.md` beside every page,
  Docsify's `_media/` — were pages.
* One malformed link (`https://x.org][1`) killed a 47,000-page run with
  `ValueError: Invalid IPv6 URL`.
* A flat `filter.html` without a canonical was reported, and written to the
  sitemap, as `/filter/` — a 404 on GitHub Pages, S3 and nginx. A flat page now
  gets the form the site's own links use (`filter.html`, or `/about` for a
  Next.js export), and `name.html` when nothing links to it.
* `same-opening` read a site banner and menu as the opening of the text on
  pages without `<main>` (21,756 warnings on pyvideo.org). The opening is now
  counted after the page's heading.

Also: the root-mismatch hint printed the wrong directory, and now says when the
real cause is links without the site's base path; robots.txt pointing at a
sitemap the build does not have is named instead of recommended.

**From the seeded catalogue.** `answer-short` stood on 98% of pages because the
"Updated September 2026" line was taken for the first paragraph; a dateline or
byline no longer is. "Rated 4.6 out of 5" made the 5 a fact to check by eye.
`doctor` with three engines counted a page found in one index as "missing only
from" both others; "missing only from X" now means present in all the rest, and
pages the engines disagree on have their own row.

**Messy input.** Encodings are read the way browsers read them: a page that is
valid UTF-8 is UTF-8 whatever its stale `<meta charset>` says; a stray byte in
an otherwise UTF-8 file is one replacement character and a note, not the whole
page read as cp1251; `charset=` inside a description or a commented-out tag is
not a declaration; `iso-8859-1` means windows-1252; UTF-16 without a BOM is
recognised; Latin-1 text without a declaration is no longer read as Cyrillic.
240 KB of stray closing tags took 77 seconds and now takes a fraction of one; a
run of 48,000 `[` in Markdown took 4 seconds and now takes 0.03. `draft: true #
comment` is a draft (it went to the sitemap and IndexNow). NFD file names from
macOS match NFC links. The first attribute, `<title>` and `<base>` win, as in a
browser. An unclosed `<svg>` no longer hides the rest of the page. A read-only
output directory, a non-string value in indexgap.json or projects.json, deeply
nested JSON-LD on Python 3.9 and a NUL byte in a CSV were tracebacks; they are
one-line errors. An unreadable directory is named instead of silently skipped.
"Indexed, though blocked by robots.txt" and "URL is on Google" count as indexed.

**For agents on a generator project.** Briefs used to point at the built file
(`plumbing/dallas/index.html`, a path that does not exist from the project root)
and say nothing about it being built. Now the path is from the project root, a
built page's brief says the fix goes into the template, the data or the
generator, followed by a rebuild, and every brief ends with the exact command
that produced it — `--dataset` included, so the fact check is not silently
dropped. A near-duplicate group built from different dataset rows is a template
problem and is never to be canonicalised; a group in different languages is a
missing translation. Ordinary sibling links stay. `thin` no longer advises
taking pages out of the index, and names `checks.thin_words`. `notify` does a
dry run without the network, lists what would be sent, explains that deploy
comes first, and names open critical findings from the last `check`. The four
skills were rewritten from an agent's actual run: where to make the fix, the
order of publishing, the committed manifest, the new checks.

**First run.** `init` takes a complete build over Markdown sources (Hugo pages
checked as sources were all orphans), reads the site from the build's canonical
or og:url, ignores `$schema` lines and code-hosting homepages
(`https://openapi.vercel.sh/` was every Vercel project's site), and calls a
project with a dataset a catalogue. Without `--site`, `check` takes the address
from the files beside the pages and says so — the README demo runs as plain
`indexgap check .`. `--config`, and an indexgap.json next to the pages, are read
for the site and pages, as `--help` always said. A typo in `--sitemap` or
`--robots` is exit code 2, not a warning and 0; a portfolio where no project
could be checked is 2. Exit codes are documented. The JSON carries
`"schema": 2`, and funnel steps and cross-engine rows have stable `id`s next to
their translated names. `indexgap profiles` prints the thresholds it describes.
The docs site showed three checks at the wrong level and now shows every level a
check can emit.

**The suite itself.** A mutation run (3,253 mutants over six modules) found that
the tests killed 57%: lastmod could keep the old date after a text change, the
IndexNow queue could drop changed pages, near every threshold could move
unnoticed. 160 new tests take it to 82%. The run also found real bugs, fixed
here: a page that disappeared and came back kept its `missing_since`, and on
disappearing again was dropped from the manifest at once; `HTTP-equiv` in mixed
case was not a redirect; a menu list before `<main>` counted as the article's
list; the duplicate-group note counted LSH bands, not groups; `doctor` measured
thin pages in words while `check` used text volume.

**`check --baseline`: CI fails only on what is new.** A site with a hundred
critical findings could not turn `--strict` on — the build was red from day
one. Now the data of one ordinary run serves as the baseline: findings already
in it are known debt, and `--strict` fails only on new critical ones. A finding
is matched by page, check and level, not by its wording; the page address by
its key, so a baseline taken with `--site https://EXAMPLE.com/` still matches.
The same file can be both the baseline and the output. What appeared and what
is gone is printed and written to the JSON under `baseline`.

**A GitHub Action.** `uses: borisowlexa2010-star/IndexGap@v1.13.0` with `root`,
`site`, optional `baseline` and `args`. It installs the package from the tag
itself, writes a summary to the run page (counts, new critical findings, the
most frequent checks — `python -m indexgap.summary` does the same anywhere),
keeps the HTML report as an artifact and fails on critical findings. The
repository's own CI runs it on the demo site both ways: failing without a
baseline, passing with one. Python 3.15 joined the test matrix.

**A paragraph is prose.** On the built a live events site `long-paragraph` stood on 43
of 87 pages. Of the 55 blocks over 900 characters one was a paragraph: 53 were
tables read as "caption headers cell cell …" and one was a `<dl>`. On this
package's own documentation the same finding sat on the `<pre>` blocks holding
`--help` output. The advice that goes with it — break the block up with
subheadings — is harmful for a table.

A paragraph used to end only at `</p>`, `</div>`, `</section>`, `</li>` and at
the start of a `<p>` or a heading. A cell, a row, a `<dt>` and a `<pre>` ended
nothing, so everything between two of those boundaries was one block.

* Text of a `<table>` and of a `<pre>` is data, not a paragraph. It stays in
  the page text, the word count, the content hash and the `table` counter —
  those never came from paragraphs.
* A page that opens with a table is judged by its first paragraph of prose,
  not by the caption. A caption is the table's heading and is never a
  paragraph.
* A page with no prose at all still has blocks — each cell separately — rather
  than "found no paragraph, nothing to quote".
* A `<p>` inside a cell is still a paragraph: sites laid out with tables keep
  theirs.
* In a `<dl>` each term with its definition is one block, like a list item. A
  definition a thousand characters long is still reported.
* Markdown is read the same way: a pipe table and a `<table>` written in tags
  are not paragraphs, and every list item is its own block instead of the whole
  list being one.

a live events site: 43 pages → 1, the real paragraph. The documentation: 8 → 1, also
real. On 4,201 built pages of five other projects: 491 such blocks → 33, with
the page text, word count, hash, counters and headings identical on every page
and the first paragraph unchanged on every one.

Seen on the same run, and fixed as well:

* **Headings of the site template are not the article's.** `no-question-headings`
  counted the footer columns ("Platform", "Blog"), the related-reading box
  ("Keep reading") and the call to action together with the article's own
  subheadings: 23% of the median a live events site page's subheadings came from the
  template. Headings inside `<aside>`, `<footer>` and `<nav>` (or the matching
  ARIA roles) no longer count for it. `no-h1`, `many-h1` and the
  repeated-skeleton check still read every heading on the page.
* **An abbreviation is a label.** `vague-anchor` called "FAQ", "ROI", "API" and
  "ЖКХ" uninformative because they are shorter than four characters. Two or
  more capital letters are now read as an abbreviation; "here" and "тут" are
  still reported.
* **More places end a paragraph:** `<h5>` and `<h6>` (which are now headings
  too), `<figcaption>`, `<blockquote>` and two `<br>` in a row. A single `<br>`
  is still a line break inside the paragraph.
* **Markdown:** text right under a heading, with no empty line between them, is
  a paragraph; a numbered list counts as a list, so `no-structure` no longer
  fires beside one; a table inside a blockquote is a table.
* **`--out report.json` writes the data to `report.json` and the report to
  `report.html`.** It used to write the HTML report into the `.json` file, and
  the next run refused to overwrite it as "not indexgap report data". `--out`
  has a help text now.

## 1.12.0 — 2026-10-02

Until now the package had seen three sites of its author and examples written
around known findings. This release comes from running it on the built sites
of twelve open projects — eight generators, about 4,000 pages: mdBook, `just`,
MkDocs, HTTPX, isort, Zola, Jekyll, Immer (Docusaurus), pre-commit, Gin (Astro
Starlight), NetworkX (Sphinx) and Google's style guides (GitHub Pages
sources). It did not crash on any of them. It was wrong in five ways, each of
which would repeat on every site built with the same tool.

* **Language versions joined by hreflang are reachable.** Astro Starlight's
  language switcher is a `<select>`: there is no `<a>` between versions at
  all. On gin-gonic.com that made 1,122 of 1,225 pages "unreachable" — every
  translation. hreflang is a declared link, and a search engine follows it;
  such pages are counted in a note instead.
* **A short page is not a JavaScript shell.** A chapter page holding only its
  heading, a gallery page of thumbnails, a "TO WRITE" stub were said to have
  their text "drawn by JavaScript". They are static and short: a page with a
  heading or a rendered menu is thin, not a shell. An empty mount node is
  still one.
* **Template fragments are not pages.** `overrides/partials/nav.html`,
  `_static/webpack-macros.html`, `_includes/head-custom.html` ship inside
  built sites; each was an orphan with no title. A file with no `<html>`,
  `<head>` or `<title>`, or with template tags and no title, is skipped and
  named.
* **A GitHub Pages source is read as GitHub Pages builds it.** With
  `_config.yml` present, Markdown without front matter is a page, `README.md`
  is the home page when the directory has no index, and the first heading is
  the title. Reference-style links (`[C++][cpp]` with `[cpp]: cppguide.html`
  below), autolinks and inline `<a href>` are followed; a link inside inline
  code is not.
* **A page closed to indexing is not judged as content.** mdBook puts a
  `noindex` `print.html` and `toc.html` into every site; both got "no title",
  "thin", "no description". Only the closure itself and hreflang findings are
  kept for such pages.

Also from the run:

* `TODO:` in the visible text is a warning, not a critical finding: a style
  guide that explains TODO comments was "unfinished". The package's own brief
  markers stay critical.
* Pages too short to compare (under 25 words) are left out of duplicate and
  uniqueness checks — they are already reported as thin.
* Briefs show file paths with forward slashes on every system: the one failure
  of the first Windows run of the suite. Windows and macOS are required CI
  jobs now.

Across the twelve sites critical findings went from 1,606 to 397. What remains
was checked by hand and stands: docs published twice under two versions,
release notes served under eleven language addresses without being
translated, a root page that declares an hreflang cluster it is not part of.

573 tests on 3.9, 3.12 and 3.14.

## 1.11.0 — 2026-10-01

The second wave of the ten-reviewer audit: the findings rated high. Where a
check was silently off, it is on; where the tool wrote without asking, it asks;
and a large site costs a quarter of the memory.

**Checks that were silently off**

* **A template is recognised by what it substitutes.** A page that differs
  from its neighbour only by a city name every twenty words scored 0.6 on
  five-word shingles and drew no finding at all — five thousand pages of one
  template ended "Critical: 0". In a candidate pair, the few words each page
  has alone are treated as slot values and the similarity is taken again.
* **`low-uniqueness` works on multilingual sites.** Phrases were counted over
  all pages at once, so with two languages no phrase ever reached "90% of
  pages". They are counted within a language now.
* **Words are words in every script.** Hindi, Bengali and vocalised Arabic were
  split at their combining marks; Chinese was one "word" per clause, so two
  identical Chinese pages were never compared. The content hash keeps the old
  tokenisation, so no `lastmod` moves on upgrade.
* **hreflang declared in the sitemap is read** (`xhtml:link`), and a site with
  `/en/`, `/de/`, `/fr/` and a hard-coded `lang="en"` is no longer taken for
  monolingual and skipped.
* **Shared header and footer are trimmed on sites without `<main>`**, by a 90%
  majority rather than unanimity.

**Wrong verdicts**

* Links with `?utm_source=`, an IDN host against its punycode, and `:443` all
  resolve to their page; redirect stubs pass their target on (Hugo aliases).
* Build-directory names (`vendor`, `coverage`, `build`, `public`) are skipped
  only at the root of a project with sources — inside a built site they are
  sections, and used to vanish silently.
* Hugo's TOML front matter is parsed. A raw Markdown twin no longer displaces
  its HTML page.
* `is_shell` was wrong both ways: a 30-word contact page and a Chinese article
  were "JavaScript shells", a Vite build with one module script was not.
* FAQ markup is compared after unescaping and typographic normalisation; a
  dataset row claimed by a slug is not lent to a hub or a blog post by title.
* A tool name in an export's file name must be a whole word: `bing` is no
  longer found in `plumbing-pros.com`. xlsx rows are placed by cell reference
  and the sheet with addresses is chosen; GA4's `#` preamble is skipped.
* `doctor` names the pages: missing from the sitemap, closed but listed in it,
  listed but gone — and says so when the sitemap was built for another host.
  Citation counts are summed across URL variants.

**Writing only where asked**

* `indexgap sitemap` refuses to replace a `sitemap.xml` it did not write
  (`--force` to insist).
* **The manifest moves next to `indexgap.json` and is meant to be committed.**
  It was git-ignored and lived beside the pages, so a clean CI checkout made
  every page new on every deploy. A missing manifest is said out loud, and
  `notify --send` without one needs `--first`. An existing manifest beside the
  pages keeps working where it is; entries are matched by address key.
* A flat `about.html` whose canonical says `/about.html` keeps that address in
  the sitemap instead of `/about/`.
* An IndexNow POST is not redirected; a 202 is called pending.
* `init` refuses to write through symbolic links, ignores a `CNAME` that is not
  a host name, finds a Next.js or static build when there are no sources,
  trusts an existing `indexgap.json`, and no longer invents `./content`.
* The JSON beside a report is guarded like the report: `--out package.html` no
  longer replaces `package.json`.

**Also**

* Peak memory on a 4,273-page build: 4.4 GB → 0.95 GB; the run: 60 s → 42 s.
  Only the handful of tags the checks read is kept from each page's source.
* Parsing is linear on hostile input (unclosed fences, 40 KB of `[`).
* Mistyped thresholds are named; impossible ones are errors with words.
* `examples/demo-site`: ten pages with one of each common failure, to run
  before your own site. `--version`. The first advice in the console is no
  longer cut at 80 characters.
* The version lives in the package alone; the sdist carries the whole suite;
  tests cannot open a network socket.

558 tests on 3.9, 3.12 and 3.14.

## 1.10.0 — 2026-10-01

Ten independent reviewers went through the package before its public launch,
each on its own area, each required to reproduce what it reported. 83 findings
came back, 14 of them a wrong verdict on an ordinary site. This release is the
first wave: every critical one, the two security findings that mattered, and
what was needed around them.

**Wrong verdicts on ordinary sites**

* **The parser keeps a stack of open elements.** It used to count start tags up
  and end tags down — but `<img>`, `<br>` and `<hr>` never close, `<p>` and
  `<li>` need not, and a self-closing `<path/>` inside a skipped `<svg>` closed
  what it never opened. The footer leaked into the page text and into its hash,
  so a new year in the footer changed `lastmod` across the site; a logo in the
  header left a page with no paragraphs; an icon in the text dropped
  everything after it from the page.
* **Relative links resolve from the file.** A link from `about.html` to
  `contact.html` was resolved against `/about/`. Flat sites — Sphinx, mdBook,
  MkDocs, hand-written — got an orphan for every sibling link and a "canonical
  elsewhere" for a canonical pointing at itself. Markdown sources follow both
  habits: `[b](b.md)` from the file, `[b](../b/)` from the rendered address.
* **An export is read for what it proves.** A Search Console drilldown of
  "Crawled - currently not indexed", a list of excluded pages, a submission log
  — each was a list of addresses under an engine's name, and each was counted
  as proof of indexing. The `Issue` row of `Metadata.csv` and a status column
  now decide; such rows go to `excluded`, with the engine's own reason.
* **An impressions report is recognised by its shape.** Compare mode ("Last 28
  days Impressions") and the Japanese panel were not, and pages without
  impressions were again called not indexed.
* **`--live` asks about the address the engine knows.** It probed the
  comparison key — no trailing slash, no `.html`, no `www` — so a live page
  answered 301 or 404 and was reported as already dealt with. It now also reads
  every `X-Robots-Tag` header, `none`, bot-scoped rules and `<meta robots>`, and
  calls 429, 5xx and redirect loops "unknown" rather than "fine".
* **A publish date is not an event date.** A `date:` in front matter selected
  the events profile, and a Hugo or Jekyll blog had every post older than two
  weeks reported as something that no longer exists.
* **Numbers are read whole.** `1,299.99 USD`, verbatim from the dataset, was
  reported as an invented `299.99 USD`; a `3-5 days` range gave the row no
  numbers; and `$95` against `$60` in the data was not seen at all, because the
  currency was only looked for after the number.
* **Severity does not depend on the output language.** A blocked AI search
  crawler was critical in Russian and info in English: the level was derived
  from a Russian word inside an already translated message.
* **hreflang.** A one-way link to a page with no hreflang at all — the
  commonest broken cluster — was skipped. Regional versions were recognised by
  `<html lang>`, which is `en` on both `/us/` and `/uk/`, so correctly annotated
  pages were called duplicates. Any two- or three-letter first path segment
  (`/app/`, `/faq/`, `/api/`) counted as a language. Parked translations are
  recognised when the default language lives at the root.
* **A redirect stub must actually redirect.** An article quoting
  `NEXT_REDIRECT` in `<code>`, a page with a `<noscript>` refresh, a page that
  reloads itself every five minutes were all taken for stubs — and a stub loses
  its findings.
* **Not pages:** `404.html`, `500.html`, Next's `_not-found`; and for the
  sitemap and IndexNow, redirect stubs, Hugo's `draft: true`, Jekyll's
  `published: false` and a future `publishDate`.
* **A sitemap index whose children share its file name** (multilingual Hugo)
  resolved to itself and returned no addresses and no error.

**Security**

* `indexgap sitemap` deleted whatever the manifest called a stale shard,
  including `../` and absolute paths. Only `sitemap-N.xml` is removed now, and
  manifest entries are validated before they reach the XML.
* A sitemap index fetched over the network could name a local path as its
  child, or an internal address, or hundreds of files. A remote index leads
  only to http(s) on its own host; a local one never leaves its directory;
  200 files per run at most.
* 100 MB ceiling on anything read whole — responses, gzip, zip and xlsx
  members. XML that declares a DOCTYPE is refused.

**Also**

* No Russian in English mode: six strings bypassed the catalogue.
* hreflang alternates are collected in the one parse a page already gets. The
  check used to re-parse every document; a 4,273-page build is about 12% faster
  end to end.

462 tests on 3.9, 3.12 and 3.14.

## 1.9.5 — 2026-09-25

* **Breadcrumbs, bylines and a table of contents are not the answer.**
  a live events site places all three inside `<main>`, ahead of the text, and
  "Home / Attendee Retention" became the first paragraph: 35 of 39 pages were
  told their answer was under 40 characters. With navigation, `breadcrumb`,
  `byline` and `toc` blocks skipped, 3 remain — and what was hidden underneath
  shows: on 30 pages the real first paragraph runs 320–600 characters. The
  page text itself is unchanged; only the choice of the first paragraph moved.
  a live multilingual catalogue: 629 → 448.
* **"hreflang missing" no longer claims a translation.** A page at the same
  path under another language is a candidate, not proof: on a live community site
  `/en/lines/holidays` is about Halloween and `/hi/lines/holidays` about
  Propose Day. The warning now says to link them if they are translations and
  to leave them if each market has its own text.

385 tests on 3.9, 3.12 and 3.14.

## 1.9.4 — 2026-09-25

Two findings from a live community site that described pages that are not there.

* **hreflang is asked for only where there is a translation.** A page without
  alternates is reported when the same path exists under another language
  prefix, and the warning names that version (`/en/lines/holidays` →
  `/hi/lines/holidays`). A page with no counterpart — `/about`, the policies,
  `/hi/lines/shayari/bengali` — has nothing to link, and is counted in one note
  instead: 68 warnings on a live community site became 15. Translations published under a
  different slug cannot be matched by path; the note says to link those by
  hand.
* **A `.md` file beside built HTML is a file, not a page.** a live community site ships
  `auth.md`, agent sign-in instructions served as `text/markdown`. It was read
  as a page `/auth/` and reported as an orphan with no title, thin and missing
  from the sitemap — while the live `/auth` answers 404. When the tree holds
  HTML, a `.md` without front matter is skipped and named once; Jekyll and
  Hugo do not turn such a file into a page either. Markdown sources without
  HTML beside them are read as before.

384 tests on 3.9, 3.12 and 3.14.

## 1.9.3 — 2026-09-25

* **Images in a sitemap are not pages.** The reader took every element named
  `loc`, and `<image:loc>` is one. On a live multilingual catalogue 831 cover images
  entered the "in sitemap" step and the list "in the sitemap, but no such
  page", which read 833 instead of 2. Only `<url>/<loc>` counts now; images,
  videos and hreflang alternates inside a `<url>` are ignored.

380 tests on 3.9, 3.12 and 3.14.

## 1.9.2 — 2026-09-25

* **A redirect stub is not judged as a page.** On a live multilingual catalogue the
  `/connect` page in nine languages is a Next.js `NEXT_REDIRECT` stub to
  `/en/connect`, and the live site answers 307. Each stub, and the root, was
  reported for a missing title, a missing description, an empty JavaScript
  shell and a canonical pointing elsewhere: 39 findings about pages nobody
  sees. Stubs are still followed for the link graph; they no longer collect
  page findings, and the report says how many there were.

379 tests on 3.9, 3.12 and 3.14.

## 1.9.1 — 2026-09-25

* **A closed page is no longer asked for hreflang.** The package advises
  removing hreflang from parked translations; a live multilingual catalogue did exactly
  that, and 1.9.0 answered with 1,566 "hreflang missing" warnings on the same
  noindex pages — more than every other finding on the site together. A page
  that is closed to indexing, or a redirect stub such as a locale-switching
  root, is not part of any language cluster and is no longer counted. An open
  page without hreflang on a multilingual site still is.

378 tests on 3.9, 3.12 and 3.14.

## 1.9.0 — 2026-09-25

a live events site, the third live site, was clean page by page. What it showed was
how the funnel talks about data it cannot fully see.

* **An impressions report is no longer called an index.** The Search Console
  "Performance" export lists pages that had impressions; an indexed page with
  none is simply absent. On a young site with an average position of 15.5 the
  funnel said "in the index 12, lost 26 — no cause could be established". The
  26 had no impressions in three months. The caveat lived only in the HTML
  report. Now, when every panel passed is an impressions export and nothing
  else speaks to indexing, the step is "With impressions in search", the loss
  is "no impressions in the period", the causes section is "Why pages have no
  impressions" — in the console and in the HTML — and it points to Search
  Console → Indexing → Pages for the actual index status. A real index export
  alongside restores the index step.
* **`doctor --live`.** The engine's addresses that are not on the site are an
  echo of the past: on a live events site four of five "missing" pages already answered
  301 to the right place, and on a live community site six of seven stray hosts were
  already closed. `--live` checks each over the network and lists only what is
  left. A page is fine on 3xx, 404 or 410; a live 200 means the local build is
  stale. A host is fine if it sends `noindex`, answers 401/403, is gone, or
  redirects to another host. It is the only part of `doctor` that uses the
  network, so it runs only on the flag.
* **Redirects within a host are followed.** The first version of `--live`
  counted a host closed on any redirect, and on a live community site reported "8 of 8
  already fine" about the one real problem: gitlab.<site> answers 302 to a
  public sign-in page that carries no `noindex`. It now follows the chain on
  the same host and judges the final answer. Caught by reading the details
  behind the green line rather than trusting it.

Also confirmed on a live events site and now pinned by a test: `#fragment` rows
Search Console reports as separate pages are folded into their page, and
downloadable CSV templates are not taken for pages.

376 tests on 3.9, 3.12 and 3.14.

## 1.8.1 — 2026-09-24

The real Search Console export, downloaded by hand from a live account, was not
recognised as Search Console.

* **Google names its own archive** `<domain>-Performance-on-Search-<date>.zip`,
  in every interface language. That name is now enough to identify it. Before,
  the export was counted as a plain list of addresses, and the funnel said
  "there is no webmaster panel among the exports" about a file taken from the
  panel itself.
* **The Russian pages header is «Популярные страницы»**, without the «самые»
  the tool was looking for. Older exports that do say «самые» still match.
  In «Kлики» the first letter is a Latin K — Google's own typo; nothing depends
  on it, but it is recorded in the test that mirrors the real archive.

The zip support added in 1.5.1 had been tested on an archive built by hand. It
read the real one correctly; only the label was wrong.

359 tests on 3.9, 3.12 and 3.14.

## 1.8.0 — 2026-09-24

Three things a live Search Console export of a live community site showed the tool
getting wrong or keeping to itself.

* **The engine's addresses that are not on the site are finally shown.** The
  funnel counted them and printed them nowhere — not in the console, not in the
  HTML. On a live community site there were nine, and among them a staging host and an
  internal GitLab: the most important thing in the export never reached the
  person reading it. They are now listed by meaning — other hosts, grouped (the
  ones to close with `X-Robots-Tag: noindex` or a login), pages that no longer
  exist (redirect those with traffic), and files.
* **Every network request introduces itself.** Without a header urllib sends
  `Python-urllib/3.x`, which many firewalls refuse by default: the community site's
  sitemap answered the tool 403 and answered curl 200, and the report blamed the
  site. Sitemaps, IndexNow, the engine registry and the AI APIs now send
  `indexgap/<version> (+repository URL)`. The tool does not pretend to be a
  browser — a site is entitled to know who is asking, and to say no.
* **More than one sitemap.** `--sitemap` can be repeated, and when robots.txt
  declares sitemap files that were not passed, the tool names them with the
  exact flags to add. One `sitemap.xml` held 13 URLs; the three files robots.txt
  declared held 94, and the "in sitemap" step had been low by a factor of seven
  without a word about it. A broken file no longer hides the others.

357 tests on 3.9, 3.12 and 3.14.

## 1.7.0 — 2026-09-22

AI citations, observed rather than measured: Bing Webmaster Tools publishes
which pages Microsoft Copilot cited, and `doctor` now reads it.

* **New evidence kind: citations in AI answers.** Bing Webmaster Tools → AI
  Performance → Pages exports `"Page","Citations"`. Pass it like any other
  export — `--indexed ai-performance-pages.csv` — and the funnel gains a last
  step after the index: which pages Copilot actually cites. The format was taken
  from a live account, not guessed: every field quoted, `\r\n` line endings.
* **It is not merged into the index step, on purpose.** The export is a sample:
  on a live catalogue, 93 cited pages against more than a thousand
  indexed. Merged into the index, it would have declared everything else
  unindexed — the most expensive kind of confident wrong answer. Citation is its
  own step, it reports no "lost", and the report says that silence in it proves
  nothing about indexing.
* **What it shows that nothing else does.** Pages the AI still cites although
  you closed them from search — for pages closed under a payment provider's
  policy, that is not a traffic question. Cited pages that are missing from the
  sitemap. Cited pages that are no longer on the site at all. And the most-cited
  pages, with counts. On the live catalogue: 93 pages, 12,482 citations, and a
  Chinese guide cited 809 times.
* **Recognised by its signature column.** `Citations` appears in no other
  tool's export, so the source is identified with confidence and ahead of the
  file name — `bing-*.csv` became ambiguous the day Bing started offering two
  exports. The queries export from the same screen (`Grounding Query`) holds no
  page addresses; read silently it would have said "nothing is cited", so it is
  refused with the name of the tab to export instead.
* `doctor` no longer refuses to run with nothing but a non-panel export: a
  citations file alone is enough to build a funnel.

344 tests on 3.9, 3.12 and 3.14.

## 1.6.0 — 2026-09-22

The first run against a live Next.js site reported 12,556 critical findings.
About 600 were real. This release is what it took to say so.

* **A redirect stub is no longer taken for the home page.** Next.js serves the
  site root as a stub whose only content is `NEXT_REDIRECT;replace;/en;307;`.
  Taken for the home page, it had no links out, so about three thousand pages
  were declared unreachable. `NEXT_REDIRECT` and `meta refresh` are now
  followed to the real home, the report says so, and the stub itself is not
  counted as an orphan.
* **New site-level check `translations-parked`.** The site had closed 1,408
  translations with `noindex` and pointed their canonical at the English
  original — a holding pattern its own history introduced as temporary for two
  languages, two and a half months earlier. Page by page, that one rule
  produced 9,722 findings across seven checks: nine tenths of the report, with
  the one thing worth knowing buried in its own consequences. It is now one
  finding with a count per language, and it says whether the parked pages still
  declare hreflang, which is the part that actually contradicts the canonical.
  Five or more such pages make a rule; fewer are reported one by one as before.
* **Reachability is not judged on pages closed from the index.** Links exist so
  that a page is found and indexed; a `noindex` page has declined that. It no
  longer collects `orphan`, `unreachable` and `deep` on top of `noindex`, which
  stays.
* **Site-level findings lead "Fix in this order".** The list ranked by count
  only, so a site-level finding — always a count of one — never made it. That
  included `robots-blocks-all`, the most expensive finding in the package: a
  robots.txt closing the site to every engine lost its place to fifty thin
  pages. Site-level findings now come first, labelled `site` instead of `1`.

On the live site: critical 12,556 → 750, warnings 1,260 → 216, orphans
1,393 → 0. What is left is real: 55 near-duplicate groups, 40 indexable pages
with no link path to them, and 116 closed English pages worth a second look.
333 tests on 3.9, 3.12 and 3.14.

## 1.5.1 — 2026-09-15

The export Google Search Console actually hands you now works.

* **The Export button in Search Console gives you a zip, not a CSV**, and that
  zip holds `Pages.csv`, `Queries.csv` and the rest. Both zip and xlsx begin
  with the same two bytes, so the archive was routed into the workbook reader
  and came back as "the workbook has no sheets" — an error with no path from it
  to a fix, on the single most common data source there is. A zip without an
  `xl/` directory is now read as an archive of tables.
* **The sheet is chosen by content, not by name.** Search Console translates
  the file names inside the archive — the Russian panel ships `Страницы.csv` —
  so the sheet with the most address-shaped cells wins, and the queries sheet
  loses because it holds no addresses at all.
* **An archive with nothing readable in it says so**, and says what to do
  instead, rather than talking about sheets that were never the point.

## 1.5.0 — 2026-08-29

The first release meant to be installed rather than cloned, and the bug that
had to be fixed before it could be.

* **Reading a one-column CSV no longer depends on the Python version.** The
  single-column path told `csv` that the delimiter was NUL — a way of saying
  "there is no delimiter here". CPython stores the delimiter as a code point
  and reserves 0 for "not set", so Python 3.9 refused it outright and the read
  died with a `TypeError`. On 3.11+ the same trick was accepted as a real
  delimiter, which was worse: a value containing a NUL was split in two and
  nothing said so. The delimiter is now a control character verified absent
  from the file's own text, and a single-column file reports no delimiter at
  all, the way the xlsx path already did. 302 tests.
* **Install instructions that match reality.** The README promised
  `pip install indexgap` for a package that is not on PyPI yet — the first
  thing a visitor would try, and it would fail. Both READMEs now mark that
  line and show the source install beside it.
* **Repository hygiene.** The repository archive is no longer tracked, and the
  package metadata points at the repository under its actual name.

## 1.4.0 — 2026-08-29

`indexgap brief` — the check's findings turned into work orders, without the
package writing a word of the text.

* **New `brief` command.** A report answers "what is wrong with me"; a brief
  answers "what do I do". Each finding now carries an imperative fix, and the
  findings are laid out as markdown files next to the pages they belong to,
  ready for a person or an agent to pick up.
* **It still writes no text, deliberately.** This is not caution. The package's
  central check compares the numbers on a page against the row of the dataset
  that produced it. If the package supplied those numbers itself, the check
  would be checking its own output and would always be green.
* **Three placement rules, or it would just be the report again.** On the live
  2,970-page catalogue the check reports 6,074 findings; `brief` writes 966
  work orders. A finding that fires on nearly every page (or nearly every page
  of one language) is a property of the template and gets one brief, not 2,919.
  Near-duplicates are fixed as a group — a single page out of a group of 17
  cannot be fixed alone — so 588 duplicate findings become 72 group briefs.
  robots.txt, markup and hreflang clusters belong to the site, not to a page.
* **Each brief carries what the fix has to satisfy**: the profile's thresholds,
  the dataset row as the only permitted source of numbers, and the command that
  verifies the result. Thresholds come from the project's own config, so a
  brief never asks for 250 words where the check demands 400.
* **Dry run by default**, like `notify` and `cite`: it says how many briefs it
  would write and where, and creates nothing without `--write`. `--limit`
  (50 by default) keeps the heaviest pages first — 892 briefs is not a task
  list, it is a second report. 20 new tests (301 total).

## 1.3.0 — 2026-08-29

`indexgap cite` — measuring whether AI search cites you, and one bug the work
uncovered.

* **New `cite` command.** Asks Perplexity, the OpenAI Responses API, the Gemini
  API and Grok a set of real user questions and counts how often your domain
  comes back in the sources. It is the only part of the package that needs API
  keys and costs money, so it is a separate module, off by default, and sends
  nothing without `--send` — a dry run first states how many calls it would
  make and on whose bill.
* **It reports a share, never yes/no.** These answers are not deterministic:
  the same question twice returns different sources. Each question is asked
  several times and the table shows how many runs cited you. It also records
  who was cited instead, and brand mentions without a link.
* **It never claims the product.** What is measured is the API. OpenAI's own
  documentation says search is triggered by a tool and the model decides
  whether to search, which is not how ChatGPT behaves; Gemini's API grounding
  is not AI Overviews. Nowhere does the output say "ChatGPT cites you"; it says
  how many runs out of N through a given API returned your domain. Every report
  repeats that being cited is driven off-site — 0.66–0.74 correlation with
  mentions elsewhere against 0.19 with page count.
* **Fixed: `tr()` at module level froze the language at import.** Tables of
  finding descriptions, profile titles and source labels were translated when
  the module loaded — before `--lang` was parsed. `indexgap profiles --lang ru`
  printed a Russian heading with English profile names. A half-translated report
  looks broken, which is worse than either language. Those tables now hold the
  key, marked with a no-op `N_()` so the catalogue still sees them, and are
  translated at print time. 20 new tests (281 total).

## 1.2.0 — 2026-08-29

Multilingual and multi-region sites. The previous versions did not support
them — they quietly damaged them, and running against a live 2,970-page
catalogue in ten languages showed exactly how much.

* **Script, not the declared language.** Text volume and title/description
  lengths are now measured by the script of each page, in display width.
  Before, one project language was detected by majority and overrode every
  page: on the live catalogue it was `en`, so all 289 Chinese pages were
  counted as English — 201 "words" instead of 654. **All 174 `thin` findings
  on that site were false, and all 174 were Chinese.** Width also handles what
  a per-language factor could not: mixed strings, and the live catalogue's
  Chinese titles are only 43% Han, the rest Latin brand names and "Form B14".
* **Anchor length is judged only where length means something** — Latin,
  Cyrillic, Greek. **All 914 `vague-anchor` findings on that site were false**:
  «यमन» (Yemen) and «হোম» (Home) are three characters and whole words. Not one
  English page had the finding. For scripts with no vague-word list the tool
  now says nothing, which is more honest than 295 findings out of 296.
* **New `hreflang` module.** Missing self-reference, one-way links (Google
  discards the whole cluster, it does not count them partly), alternates
  pointing at noindex or foreign-canonical pages, a canonical that leaves the
  language and cancels the cluster, missing `x-default`, and language codes
  where a country code was meant (`uk` is Ukrainian, not the United Kingdom).
  It stays silent on monolingual sites.
* **Geo: same language, different country is not a duplicate.** `en-us` and
  `en-gb` are legitimately near-identical, and the old advice — "keep one, set
  a canonical" — would have killed the regional version. Pairs inside one
  hreflang cluster are excluded from duplicates and reported as their own line.
* **A finding covering one language is named as such.** On the live site
  `description-length` hit 289 of 289 Chinese pages: 10% of the site and 100%
  of the language. The first number means nothing, the second means the Chinese
  template was written to Latin lengths.

* **A hardcoded cluster is one finding, not thousands.** Two of the six live
  sites print the home page's hreflang cluster on every page, self-reference
  missing. That produced 5,498 findings on 1,100 pages — three per page for one
  template bug. Now it is a single line naming the cause; on that site the
  hreflang findings went 5,498 → 4.

Measured on that site: findings 7,200 → 6,074, `thin` 174 → 0, `vague-anchor`
914 → 0, `title-long` 275 → 80. 19 new tests (261 total).

## 1.1.0 — 2026-08-29

English output. The package was written in Russian, and Russian stays the
source language of every message — the translation key *is* the Russian string,
so the Russian output costs nothing and cannot drift from the code.

* **`indexgap --lang en`**, `INDEXGAP_LANG`, or your system locale. With no
  signal at all the output is English: the package lives on GitHub, and someone
  whose locale is unset is more likely reading English. A locale from the
  post-Soviet region gets Russian, since no translation of its own exists yet.
* **478 strings** translated: the CLI, the HTML report, all 49 finding-code
  descriptions, `--help`, every error message, the content-type profiles.
  A missing key prints in Russian rather than crashing the command.
* **English skills.** `indexgap init` installs `SKILL.en.md` when the language
  is English, and falls back to the Russian skill where no translation exists.
* **Language data is not translated, and that is enforced by a test.** The
  codemod that marked the strings also wrapped Russian stopwords, word endings,
  counting words and export-header hints. Translating those would have silently
  broken the checks for Russian sites whenever the report was read in English —
  a failure invisible in the output. They were unwrapped, and `test_i18n` pins
  them.
* 25 new tests (242 total), including one that runs every command in English
  and fails on a single Cyrillic character anywhere in the output.

## 1.0.0 — 2026-08-29

First stable release. The eight commands, the finding codes and the shape of
`indexgap.json` are now a promise: they will not change without a major
version. What is still open — calibration of the `events` and `ugc` profiles
against live material, and messages in languages other than Russian — needs
no interface change, which is why 1.0 is honest rather than early.

This release also reads any tool's export, not just a webmaster panel — and
the report never pretends they mean the same thing.

* **New `sources` module.** Recognises exports from Ahrefs, Semrush, Serpstat,
  Moz, Screaming Frog, Sitebulb, JetOctopus, OnCrawl, Netpeak, GA4, Matomo,
  Plausible, Umami, Cloudflare and the five webmaster panels — by filename
  first, headers second. A tie answers "I don't know" rather than inventing a
  label, because two exports under one label silently merge into one index.
* **Formats read as they come**: CSV with any delimiter and encoding, **XLSX
  without re-saving** (stdlib `zipfile` + XML — still zero dependencies), JSON,
  NDJSON, an XML sitemap, or a plain list of URLs. Relative paths from GA4 and
  Matomo (`/guide/visa/`) are completed against `--site`; without `--site` the
  file is no longer read as silently empty.
* **Each source keeps its meaning.** A panel answers "does the engine know this
  page". Analytics proves indexation only for pages someone visited. A crawler
  proves reachability. Ahrefs is *its* index, not Google's. The funnel step is
  renamed to match the evidence, a crawler export next to a panel triggers an
  explicit "this number is higher than real indexation", and engine-vs-engine
  comparison runs over panels only.
* **The keyword column is found** whether an export calls it `Keyword`, `Фраза`,
  `Запрос`, `Search Term` or `Query`; `--dataset` accepts XLSX too.

21 new tests (217 total).

## 0.6.0 — 2026-08-28

Calibrated against six production sites: 7,149 sitemap URLs, 5,041 pages
fetched and parsed. The run changed the tool in three ways.

* **One cause, not four findings.** Two of the six sites served every page as
  an empty JavaScript shell, and the tool reported 1,099 `js-shell` *and*
  1,099 `low-uniqueness` *and* 1,098 `orphan` — one disease counted four times.
  `checks.is_shell()` now decides once, checks that need text or links are
  skipped on a shell, and the run states how many shells it found.
* **Duplicates are groups, not pages.** 588 near-duplicate pages turned out to
  be 72 connected groups, the largest holding 24. The group count is now
  reported alongside the per-page findings.
* **A finding on ≥90% of pages is a template property.** `vague-anchor` fired
  on 2,970 of 2,970 pages; the culprits were a language switcher (`中文`) and a
  social link (`VK`). Anchor length is now measured with a CJK-aware rule and a
  short allow-list, and `checks.template_wide()` labels any code that hits
  almost every page as something to fix once in the template.

Also: thresholds in `profiles.py` are documented against the measured
percentiles instead of being asserted; 19 new tests (196 total).

## 0.5.0

* `indexgap init` — install into a project: detects the content directory,
  site URL, content type and dataset, writes `indexgap.json`, copies the four
  agent skills into `.claude/skills/`, extends `.gitignore`, optionally writes
  a marked block into `AGENTS.md`. Nothing project-specific is ever copied
  between projects, and the IndexNow key least of all.
* Bare `indexgap check` picks up what `init` recorded.
* Renamed from `pseo-kit`.

## 0.4.0

* Content-type profiles: `catalog`, `events`, `ugc`, `product`.
* `indexgap portfolio` — one run across several projects, shared problems
  reported as a share of each project's pages.
* `freshness` — `stale-event` for a passed date on a still-indexable page.
* Second adversarial review wave: 44 reproduced defects, several of them
  regressions introduced by the first wave's repairs.

## 0.3.0 and earlier

First adversarial review wave; URL key normalisation, encoding detection,
MinHash + LSH near-duplicate detection, bigram uniqueness, two-tier fact
verification, content-hash `lastmod`, IndexNow, the indexing funnel.
