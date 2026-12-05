# -*- coding: utf-8 -*-
"""
Реестр находок: что пакет умеет найти, одним взглядом. / The finding registry.

Код находки описан в нескольких таблицах, и каждая отвечает на свой вопрос:

  * `checks.CODE_WEIGHT` — насколько важно (меньше — важнее), см. `checks.weight`;
  * `report.CODE_HELP` — что случилось, для человека;
  * `repair.FIX` — что с этим делать;
  * `repair.SITE_LEVEL` — находка о сайте целиком, а не о странице;
  * `FAMILIES` ниже — к какой группе проверок относится (разделы документации).

Этот модуль таблиц не дублирует: `FINDINGS` — read-only вид поверх них,
и запись `Finding` собирается в момент обращения, на текущем языке вывода.
Что ни один код не выпал ни из одной таблицы и ни одна таблица не держит
мёртвых кодов, проверяет `tests/test_registry.py`.

    >>> from indexgap import findings
    >>> findings.get("robots-blocks-all").scope
    'site'
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Dict, Iterator, Optional, Tuple

from .i18n import tr

__all__ = ["Finding", "FINDINGS", "FAMILIES", "get", "families", "family_of"]


@dataclass(frozen=True)
class Finding:
    """Одна находка реестра. Поля `help` и `fix` — на текущем языке вывода."""

    code: str
    family: str          # slug семейства из `FAMILIES`
    weight: int          # меньше — важнее; `checks.weight(code)`
    scope: str           # "page" или "site"
    help: str            # что случилось
    fix: str             # что с этим делать


# Семейства проверок: (slug, заголовок, вступление, коды). Заголовок и
# вступление — английский текст сайта документации (tools/build_docs.py).
_FAMILIES = (
 ("invented-facts", "Invented facts",
  "The checks that compare what a page says against the data row that produced "
  "it. This is the part of the package that has no equivalent in a general site "
  "auditor, and the reason indexgap will not write page text for you: a "
  "generator that supplied the numbers could not then check them.",
  ["unsupported-number", "check-by-eye", "dataset-unbound", "source-note", "still-draft", "brief-left",
   "unfilled-slot", "llm-leftover", "mojibake", "mixed-script-word", "markdown-leftover"]),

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
   "hreflang-unknown-target", "hreflang-lang-mismatch", "hreflang-conflict", "hreflang-relative", "lang-script-mismatch", "lang-text-mismatch", "rtl-no-dir", "fact-drift",
   "hreflang-canonical-conflict",
   "hreflang-target-blocked", "hreflang-static-cluster", "hreflang-in-body"]),

 ("aeo", "AI search and answer extraction",
  "AI search retrieves passages and quotes them. These checks ask whether a "
  "page contains anything that survives being lifted out of it.",
  ["no-question-headings", "no-answer", "answer-short", "answer-long",
   "answer-preamble", "jsonld-broken", "jsonld-no-type", "jsonld-faq-invisible",
   "jsonld-mismatch", "microdata-mismatch",
   "no-author", "no-date", "ai-crawler-blocked", "yandex-additional-blocked",
   "content-signal-blocks-ai-answers", "content-signal-blocks-search", "price-not-text"]),

 ("robots", "robots.txt and sitemap",
  "Site-level findings: one file, one fix, reported once rather than per page.",
  ["robots-blocks-all", "robots-blocks-page", "robots-no-sitemap", "robots-unreadable", "no-robots",
   "lastmod-fake"]),

 ("markets", "Markets and search engines (doctor)",
  "Found by <code>indexgap doctor</code> when indexgap.json names the project's markets: "
  "which search engines those countries use and whether the run has data from their "
  "consoles.",
  ["market-engine-missing", "google-ai-language-unconfirmed"]),
 ("engines", "Index coverage (engines)",
  "Found by <code>indexgap engines</code> (and by <code>indexgap portfolio</code> for "
  "projects given facts): every index of the project, green, amber or red from the facts "
  "of the run.",
  ["index-uncovered", "no-measure"]),
 ("indexnow", "IndexNow (doctor, portfolio)",
  "Found by <code>indexgap doctor</code> for a project with indexgap.json and by "
  "<code>indexgap portfolio</code> for each project: whether the project can tell IndexNow "
  "participants about changed pages.",
  ["indexnow-missing"]),
 ("china", "Mainland China and Baidu (doctor --market CN)",
  "Readiness checks for a site that targets mainland China, reported by "
  "<code>indexgap doctor --market CN</code> and only on Chinese-language (zh-*) pages, "
  "except for the site-level ones. They name what keeps Baidu and a reader in China from "
  "reaching the page; none of them promises a position in Baidu.",
  ["cn-blocked-asset", "cn-host-risk", "baidu-not-verified", "zh-hreflang-missing",
   "baiduspider-blocked"]),

 ("bots", "Search and AI bots (doctor --probe-bots, crawlers --import)",
  "Whether the bots that feed each index reach the pages: refused at the CDN, or never "
  "fetching a page at all. The bots, their indexes and the vendor pages they were checked "
  "against live in <code>indexgap/data/bots.json</code>.",
  ["bot-blocked-cdn", "ai-never-crawled"]),

 ("freshness", "Freshness",
  "Pages whose usefulness has an expiry date, still open for indexing after it "
  "passed.",
  ["stale-event", "stale-event-part", "stale-closed", "stale-year"]),
 ("deploy", "What a deploy breaks (indexgap diff)",
  "Found by comparing two builds of the same site, before the new one goes "
  "live: pages that disappear, pages that close, templates whose titles changed "
  "everywhere at once, text that was cut in half.",
  ['page-removed', 'page-closed', 'page-redirected', 'template-change', 'text-shrunk', 'nosnippet-added', 'page-opened', 'pages-added', 'new-finding']),
 ("attribution", "Attributing AI traffic (check --forms)",
  "Visits from AI assistants that analytics cannot see on its own. Found only with "
  "<code>indexgap check --forms</code>; <code>indexgap analytics</code> prints the GA4 "
  "channel, the Metrica segment and the form field that fix them.",
  ["no-source-field"]),
 ("domains", "A domain before you buy it (domain-check)",
  "Found by <code>indexgap domain-check</code> in the Wayback Machine history of a domain "
  "you are thinking of buying and in a links export you made yourself. They describe the "
  "domain's past; none of them promises rankings or traffic for its future.",
  ["domain-doorway", "domain-spam-terms", "domain-pbn", "domain-lang-change", "domain-parked",
   "domain-topic-low", "domain-archive-gap", "spam-anchors", "link-spike"]),
 ("ctr", "Click-through rate (indexgap ctr-gap)",
  "Found by <code>indexgap ctr-gap</code> in a Search Console or Ahrefs performance export, "
  "against the site's own CTR curve. They point at snippets to rewrite; none of them predicts "
  "a position.",
  ["ctr-below-curve", "aio-present"]),
 ("measure", "Measuring AI answers (prompts and cite --import)",
  "Found by <code>indexgap prompts lint</code> in the prompt set and by "
  "<code>indexgap cite --import</code> in collected AI answers. Every number they rest on "
  "comes from the answers you collected, with its sample size.",
  ["prompt-branded-in-discovery", "prompt-category-leak", "prompt-words-imbalance",
   "prompt-few", "prompt-dup", "untracked-competitor", "up-for-grabs", "cited-not-named",
   "own-page-dependence", "ai-fact-wrong"]),
 ("entity", "The brand off the site (entity and cite --common-crawl)",
  "Found by <code>indexgap entity --fetch</code> in the profiles listed in brand.json and by "
  "<code>indexgap cite --common-crawl</code>. Directories worth a listing are a separate "
  "checklist: <code>indexgap listings</code>.",
  ["entity-fact-mismatch", "not-in-common-crawl"]),
 ("maps", "Maps (indexgap maps)",
  "Found by <code>indexgap maps --brand brand.json</code> for the markets of the project. "
  "The facts on the listings themselves (name, postal code, phone) are compared with "
  "<code>--fetch</code> and reported as <code>entity-fact-mismatch</code>.",
  ["maps-listing-missing", "maps-link-untagged"]),
 ("business", "Business types and page coverage (check --profile)",
  "Found by <code>indexgap check --profile</code> with a business profile (saas, ecommerce, "
  "local, media, marketplace, app, devtools, ymyl): the page types a site of that kind "
  "usually has and does not, the cheap, documented checks on those pages, and the "
  "structured data a page type calls for (JobPosting, VideoObject, the news sitemap, return "
  "and shipping policies). "
  "<code>indexgap ctr-gap</code> adds the query side: intents with demand and no page "
  "type that serves them.",
  ["pagetype-missing", "pricing-opaque", "comparison-unnamed", "product-markup-missing",
   "discover-image-preview", "localbusiness-missing", "app-store-link-missing",
   "app-banner-missing", "job-markup-missing", "video-markup-missing", "news-sitemap",
   "merchant-policy-missing"]),
)

FAMILIES = tuple((slug, title, intro, tuple(codes))
                 for slug, title, intro, codes in _FAMILIES)
del _FAMILIES

_FAMILY_OF = {code: slug for slug, _title, _intro, codes in FAMILIES for code in codes}


def family_of(code: str) -> str:
    """Slug семейства кода; пустая строка — код ни в одно семейство не входит."""
    return _FAMILY_OF.get(code, "")


def families() -> Dict[str, Tuple[str, ...]]:
    """Семейства по порядку документации: slug → коды."""
    return {slug: codes for slug, _title, _intro, codes in FAMILIES}


def _codes() -> list:
    from .checks import CODE_WEIGHT
    from .repair import FIX
    from .report import CODE_HELP
    return sorted(set(CODE_WEIGHT) | set(CODE_HELP) | set(FIX) | set(_FAMILY_OF))


def _build(code: str) -> Finding:
    from .checks import weight
    from .repair import FIX, SITE_LEVEL
    from .report import CODE_HELP
    help_text, fix_text = CODE_HELP.get(code), FIX.get(code)
    return Finding(code=code, family=family_of(code), weight=weight(code),
                   scope="site" if code in SITE_LEVEL else "page",
                   help=tr(help_text) if help_text else "",
                   fix=tr(fix_text) if fix_text else "")


class _Registry(Mapping):
    """Только для чтения: код → `Finding`. Таблицы пакета — единственный источник."""

    def __getitem__(self, code: str) -> Finding:
        if code not in _codes():
            raise KeyError(code)
        return _build(code)

    def __iter__(self) -> Iterator[str]:
        return iter(_codes())

    def __len__(self) -> int:
        return len(_codes())

    def __contains__(self, code) -> bool:
        return code in _codes()

    def __repr__(self) -> str:
        return f"<indexgap findings: {len(self)} codes>"


FINDINGS = _Registry()


def get(code: str) -> Optional[Finding]:
    """Находка по коду или None, если такого кода у пакета нет."""
    return FINDINGS[code] if code in FINDINGS else None
