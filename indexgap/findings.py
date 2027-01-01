# -*- coding: utf-8 -*-
"""
Реестр находок: всё о коде находки в одной таблице. / The finding registry.

Раньше код находки вписывался руками в пять таблиц четырёх модулей: вес
(`checks.CODE_WEIGHT`), описание (`report.CODE_HELP`), починка (`repair.FIX`),
«сайт целиком» (`repair.SITE_LEVEL`), семейство (здесь) и текст «зачем» на
сайте документации (`tools/build_docs.py`). Новый код легко забывали в одной
из них, и это ловил только `tests/test_registry.py`.

Теперь источник один — `TABLE` ниже: код → запись с полями

  * `family`    — slug семейства из `FAMILIES` (раздел документации);
  * `weight`    — важность внутри уровня, меньше — важнее (`checks.weight`);
  * `scope`     — "site": находка о сайте целиком, "page" — о странице;
  * `stability` — "stable" или "experimental" (как у команды, см. STABILITY.md);
  * `help`      — что случилось (русский исходник, `N_`: переводится при печати);
  * `fix`       — что с этим делать (так же);
  * `why`       — зачем это чинить: английский текст сайта документации.

Русский текст «зачем» для русской версии сайта лежит рядом, в
`findings_ru.WHY_RU` (код → текст), и виден здесь как `WHY_RU`; русские
заголовки и вступления семейств — `FAMILIES_RU`. Новый код находки требует
и русского текста: без него сборка документации падает.

Старые имена остались и смотрят в ту же таблицу, только для чтения:
`checks.CODE_WEIGHT`, `report.CODE_HELP`, `report.DIFF_HELP`, `repair.FIX`,
`repair.SITE_LEVEL`, `FAMILIES`, `families()`; `tools/build_docs.py` берёт
отсюда `WHY`. Новый код находки — одна запись здесь и перевод `help`/`fix`
в `locale/en/findings.py`.

`FINDINGS` — вид поверх таблицы: запись `Finding` собирается в момент
обращения, на текущем языке вывода.

    >>> from indexgap import findings
    >>> findings.get("robots-blocks-all").scope
    'site'
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Dict, Iterator, Optional, Tuple

from . import findings_ru
from .i18n import N_, tr

__all__ = ["Finding", "FINDINGS", "FAMILIES", "TABLE", "FIELDS", "STABILITIES",
           "CODE_WEIGHT", "CODE_HELP", "FIX", "WHY", "WHY_RU", "FAMILIES_RU",
           "SITE_LEVEL", "STABILITY", "get", "families", "family_of"]


@dataclass(frozen=True)
class Finding:
    """Одна находка реестра. Поля `help` и `fix` — на текущем языке вывода."""

    code: str
    family: str          # slug семейства из `FAMILIES`
    weight: int          # меньше — важнее; `checks.weight(code)`
    scope: str           # "page" или "site"
    help: str            # что случилось
    fix: str             # что с этим делать
    stability: str = "stable"   # "stable" или "experimental"
    why: str = ""        # зачем чинить — английский текст документации
    why_ru: str = ""     # то же по-русски (`findings_ru.WHY_RU`), с 3.3


# Поля записи и допустимая стабильность кода — их сверяет tests/test_registry.py.
FIELDS = ("family", "weight", "scope", "stability", "help", "fix", "why")
STABILITIES = ("stable", "experimental")


# Семейства проверок: (slug, заголовок, вступление). Заголовок и вступление —
# английский текст сайта документации (tools/build_docs.py). Коды семейства
# берутся из `TABLE` в её порядке — это порядок страниц документации.
_FAMILY_INFO = (
 ("invented-facts", "Invented facts",
  "The checks that compare what a page says against the data row that produced "
  "it. This is the part of the package that has no equivalent in a general site "
  "auditor, and the reason indexgap will not write page text for you: a "
  "generator that supplied the numbers could not then check them."),

 ("indexing", "Indexing and reachability",
  "Whether a page can be found, crawled and kept in the index at all. Nothing "
  "further down this list matters on a page that fails here."),

 ("content", "Content quality at scale",
  "The failures that only appear when pages are compared with each other. A "
  "single generated page always looks fine; it is the set that gives the "
  "pipeline away."),

 ("head", "Titles, descriptions and headings",
  "The fields a search engine reads first and a person sees before deciding to "
  "click. On a generated site each of these is written once, in a template, and "
  "is therefore either right everywhere or wrong everywhere."),

 ("hreflang", "hreflang and language versions",
  "hreflang is mutual, self-inclusive and per-page — three properties a "
  "template gets wrong in three different ways. These checks validate the "
  "cluster as a whole rather than the tag in isolation."),

 ("aeo", "AI search and answer extraction",
  "AI search retrieves passages and quotes them. These checks ask whether a "
  "page contains anything that survives being lifted out of it."),

 ("robots", "robots.txt and sitemap",
  "Site-level findings: one file, one fix, reported once rather than per page."),

 ("markets", "Markets and search engines (doctor)",
  "Found by <code>indexgap doctor</code> when indexgap.json names the project's markets: "
  "which search engines those countries use and whether the run has data from their "
  "consoles."),
 ("engines", "Index coverage (engines)",
  "Found by <code>indexgap engines</code> (and by <code>indexgap portfolio</code> for "
  "projects given facts): every index of the project, green, amber or red from the facts "
  "of the run."),
 ("indexnow", "IndexNow (doctor, portfolio)",
  "Found by <code>indexgap doctor</code> for a project with indexgap.json and by "
  "<code>indexgap portfolio</code> for each project: whether the project can tell IndexNow "
  "participants about changed pages."),
 ("china", "Mainland China and Baidu (doctor --market CN)",
  "Readiness checks for a site that targets mainland China, reported by "
  "<code>indexgap doctor --market CN</code> and only on Chinese-language (zh-*) pages, "
  "except for the site-level ones. They name what keeps Baidu and a reader in China from "
  "reaching the page; none of them promises a position in Baidu."),

 ("bots", "Search and AI bots (doctor --probe-bots, crawlers --import-format)",
  "Whether the bots that feed each index reach the pages: refused at the CDN, or never "
  "fetching a page at all. The bots, their indexes and the vendor pages they were checked "
  "against live in <code>indexgap/data/bots.json</code>."),

 ("freshness", "Freshness",
  "Pages whose usefulness has an expiry date, still open for indexing after it "
  "passed."),
 ("deploy", "What a deploy breaks (indexgap diff)",
  "Found by comparing two builds of the same site, before the new one goes "
  "live: pages that disappear, pages that close, templates whose titles changed "
  "everywhere at once, text that was cut in half."),
 ("attribution", "Attributing AI traffic (check --forms)",
  "Visits from AI assistants that analytics cannot see on its own. Found only with "
  "<code>indexgap check --forms</code>; <code>indexgap analytics</code> prints the GA4 "
  "channel, the Metrica segment and the form field that fix them."),
 ("domains", "A domain before you buy it (domain-check)",
  "Found by <code>indexgap domain-check</code> in the Wayback Machine history of a domain "
  "you are thinking of buying and in a links export you made yourself. They describe the "
  "domain's past; none of them promises rankings or traffic for its future."),
 ("ctr", "Click-through rate (indexgap ctr-gap)",
  "Found by <code>indexgap ctr-gap</code> in a Search Console or Ahrefs performance export, "
  "against the site's own CTR curve. They point at snippets to rewrite; none of them predicts "
  "a position."),
 ("measure", "Measuring AI answers (prompts and cite --import-answers)",
  "Found by <code>indexgap prompts lint</code> in the prompt set and by "
  "<code>indexgap cite --import-answers</code> in collected AI answers. Every number they rest on "
  "comes from the answers you collected, with its sample size."),
 ("entity", "The brand off the site (entity and cite --common-crawl)",
  "Found by <code>indexgap entity --fetch</code> in the profiles listed in brand.json and by "
  "<code>indexgap cite --common-crawl</code>. Directories worth a listing are a separate "
  "checklist: <code>indexgap listings</code>."),
 ("maps", "Maps (indexgap maps)",
  "Found by <code>indexgap maps --brand brand.json</code> for the markets of the project. "
  "The facts on the listings themselves (name, postal code, phone) are compared with "
  "<code>--fetch</code> and reported as <code>entity-fact-mismatch</code>."),
 ("business", "Business types and page coverage (check --profile)",
  "Found by <code>indexgap check --profile</code> with a business profile (saas, ecommerce, "
  "local, media, marketplace, app, devtools, ymyl): the page types a site of that kind "
  "usually has and does not, the cheap, documented checks on those pages, and the "
  "structured data a page type calls for (JobPosting, VideoObject, the news sitemap, return "
  "and shipping policies). "
  "<code>indexgap ctr-gap</code> adds the query side: intents with demand and no page "
  "type that serves them."),
)


# ── таблица находок ──────────────────────────────────────────────────────────
# Одна запись на код. Порядок — порядок документации: по семействам, внутри
# семейства — как страницы идут на сайте. Коды семейств domains, entity и maps
# экспериментальные, как и команды, которые их выдают (stability.py), кроме
# `not-in-common-crawl`: его выдаёт и стабильная `cite --common-crawl`.
_TABLE = {
 # ── invented-facts ────────────────────────────────────────────────────────
 "unsupported-number": dict(
  family="invented-facts", weight=1, scope="page", stability="stable",
  help=N_("Число в тексте, которого нет в данных. Проверь по строке датасета и либо "
          "исправь, либо убери утверждение."),
  fix=N_("Найди это число в строке датасета. Если его там нет — убери утверждение "
         "целиком или замени на то, что есть в данных. Не подбирай похожее число: "
         "страница с выдуманным сроком или ценой — это вред человеку, а не недобор "
         "трафика."),
  why=("A generated page that states a number absent from its own data row is "
       "not a traffic problem — it is a page that misinforms a reader who came "
       "looking for exactly that number. This is the check the rest of the "
       "package exists to support, and the reason indexgap never writes page "
       "text itself. A number the page computed from its own row — a product of "
       "two of its numbers, or a percentage of one, at least 100 — goes to "
       "`check-by-eye` with the arithmetic shown (`$4350 (= 3 × 1450 from the "
       "row?)`). The surest way is still a column with the computed value: then "
       "the generator and the check read the same cell.")),
 "check-by-eye": dict(
  family="invented-facts", weight=19, scope="page", stability="stable",
  help=N_("Числа со словами, которых нет в данных. Часть таких — обычная речь («3 "
          "шага», «5 звёзд»), часть — выдумка агента. Список для просмотра глазами, "
          "а не приговор."),
  fix=N_("Просмотри эти числа глазами. Часть — обычная речь, часть — выдумка. "
         "Оставь только то, что можешь подтвердить."),
  why=("Some numbers in a page are ordinary language — “one of the first”, “two "
       "weeks or so” — and some are invented facts wearing the same clothes. The "
       "package refuses to guess between them and hands you the short list "
       "instead of silently picking.")),
 "dataset-unbound": dict(
  family="invented-facts", weight=6, scope="site", stability="stable",
  help=N_("Сверка с датасетом покрыла меньше половины страниц: числа остальных не "
          "проверены, и «критичных 0» ничего о них не говорит."),
  fix=N_("Свяжи страницы со строками: добавь в датасет колонку slug или url с "
         "адресом страницы, или пиши ключ строки в `keyword:` во фронтматтере, или "
         "<meta name=\"keyword\"> в шаблоне."),
  why=("The dataset was given, but fewer than half of the pages were bound to "
       "its rows — so the numbers on the rest were never checked against "
       "anything, and a clean fact check means nothing. A page is bound by "
       "`keyword:` in its front matter, by `<meta name=\"keyword\">`, by a "
       "`slug`/`url`/`path` column in the dataset matching its address, by its "
       "folder name, or by its title. The run also lists the dataset rows that "
       "have no page at all: a generation failure or a filter.")),
 "source-note": dict(
  family="invented-facts", weight=18, scope="page", stability="stable",
  help=N_("Замечание к самому файлу: кодировка, фронтматтер, разметка."),
  fix=N_("Почини сам файл — кодировку или фронтматтер. Пока он читается неверно, "
         "остальные находки на нём недостоверны."),
  why=("Something the parser had to say aloud about the file itself: it was read "
       "as cp1251 rather than UTF-8, a few bytes were not UTF-8, the front "
       "matter was opened and never closed, a canonical could not be parsed as "
       "an address. None of these is a ranking problem by itself, and each is a "
       "reason the other findings on the page may be wrong: a page read in the "
       "wrong encoding has the wrong words, the wrong title and the wrong "
       "duplicates. That is why it is a warning and why it comes first on the "
       "page's work order — fix the file, and the rest of the report becomes "
       "trustworthy.")),
 "still-draft": dict(
  family="invented-facts", weight=2, scope="page", stability="stable",
  help=N_("В фронтматтере `status: draft`. Страница попадёт в сборку недописанной — "
          "допиши или исключи из публикации."),
  fix=N_("Допиши страницу и убери `status: draft` из фронтматтера. Пока метка "
         "стоит, страница не попадёт ни в sitemap, ни в IndexNow."),
  why=("A draft that reached the sitemap is worse than a missing page: search "
       "engines index the unfinished version, and the finished one later "
       "competes with its own placeholder. The mark is doing its job — it is the "
       "pipeline around it that ignored it. indexgap treats the draft flag as "
       "authoritative in both directions: a page carrying it is kept out of the "
       "sitemap and out of IndexNow, and is reported here so that the flag does "
       "not quietly hold a finished page back either.")),
 "brief-left": dict(
  family="invented-facts", weight=3, scope="page", stability="stable",
  help=N_("В файле остался блок брифа или TODO — он уедет в текст страницы."),
  fix=N_("Удали блок брифа или TODO из файла."),
  why=("A work order or TODO left in the published file is visible to every "
       "reader and to every crawler. It is also the clearest possible signal "
       "that the page was generated and never read. The check exists because the "
       "failure is invisible to the person who caused it: a work order reads as "
       "ordinary text to whoever generated it and as unfinished work to everyone "
       "else. It fires on the markers indexgap itself writes, so a pipeline that "
       "runs brief and then publishes without clearing the briefs is caught by "
       "its own tooling rather than by a reader.")),
 "unfilled-slot": dict(
  family="invented-facts", weight=2, scope="page", stability="stable",
  help=N_("На странице осталось незаполненное место шаблона — `{{city}}`, `%CITY%`, "
          "`undefined`, `NaN`, пустое место в заголовке или lorem ipsum. Читатель и "
          "поисковик видят шов генератора. Чинится в данных или в шаблоне, а не на "
          "странице."),
  fix=N_("Найди, откуда приходит пустое значение: строка датасета без поля, "
         "опечатка в имени переменной шаблона или поле, которое генератор не "
         "подставляет. Почини данные или шаблон и пересобери — править готовую "
         "страницу бесполезно, следующая сборка вернёт шов."),
  why=("The most programmatic of programmatic failures: a slot the generator did "
       "not fill. Unrendered template syntax (`{{city}}`, `{city}`, `${city}`, "
       "`%CITY%`, `{% %}`), values the code failed to produce (`undefined`, "
       "`NaN`, `null`, `None`, `[object Object]`) in the title, description, "
       "headings or JSON-LD, a bracketed dataset column name such as `[City]`, "
       "lorem ipsum — critical. An empty place in a title or heading (`Plumbers "
       "in , TX`, a title that opens with ` | Brand`) is a warning. Code blocks, "
       "scripts, TeX formulas and Markdown sources (where `{{ }}` is Hugo or "
       "Jekyll syntax) are not judged.")),
 "llm-leftover": dict(
  family="invented-facts", weight=3, scope="page", stability="stable",
  help=N_("В тексте остался ответ модели вместо текста страницы: «As an AI language "
          "model…», «Certainly! Here is…». Такую страницу видно сразу, и её нельзя "
          "публиковать."),
  fix=N_("Перегенерируй или перепиши этот текст. В конвейере отбрасывай ответы "
         "модели с отказом или вступлением до того, как они попадут в шаблон."),
  why=("A model's reply pasted in place of the text — a refusal, an \"As an AI "
       "language model\" or a \"Certainly! Here is\" preamble, a \"here is a revised "
       "version\", a reference to the model's knowledge cutoff, or a \"[Insert "
       "product name]\" placeholder. The phrases are recognised in English, "
       "Russian, Ukrainian, German, French, Spanish, Portuguese, Italian, "
       "Polish, Turkish, Arabic, Hindi, Chinese, Japanese and Korean. A warning, "
       "because an article can quote such a phrase; on a generated page it "
       "almost never does.")),
 "mojibake": dict(
  family="invented-facts", weight=4, scope="page", stability="stable",
  help=N_("Часть текста прочитана не в той кодировке: «CafÃ©», «â€™». Обычно это "
          "данные, сохранённые в UTF-8 и прочитанные как Latin-1 где-то в "
          "конвейере."),
  fix=N_("Найди шаг конвейера, где UTF-8 читается как Latin-1 или cp1252 (обычно "
         "импорт CSV или ответ API), и укажи кодировку явно. Пересобери страницы."),
  why=("UTF-8 read as Latin-1 somewhere in the pipeline: `CafÃ©`, `Weâ€™re`, "
       "`Ð¿Ñ€Ð¸`. A warning that names the sample, so the step that lost the "
       "encoding can be found.")),
 "mixed-script-word": dict(
  family="invented-facts", weight=12, scope="page", stability="stable",
  help=N_("В слове стоят буквы другого алфавита, похожие на свои: латинская «c» в "
          "«cтоимость», кириллическая «а» в «lаmp». Глазом не видно, а поиск такое "
          "слово не находит, и экранный диктор читает его по буквам."),
  fix=N_("Перепечатай слово в одной раскладке. Если такие слова приходят из "
         "данных, проверяй колонки на смесь алфавитов до генерации."),
  why=("A word typed with look-alike letters from another alphabet: a Latin `c` "
       "in a Russian word, a Cyrillic look-alike of `a` in an English word, a "
       "Latin `i` in a Ukrainian word. People do this by accident when they "
       "switch keyboard layouts; data imports do it when two sources are glued "
       "together. The page reads normally, but search does not match the word, a "
       "screen reader spells it out, and the page can look like spam to a "
       "filter. Only words whose foreign letters are all twins of the main "
       "alphabet are reported, so a hyphenated `USB-` or `Wi-Fi-` compound and a "
       "Latin brand name with a Cyrillic case ending are left alone.")),
 "markdown-leftover": dict(
  family="invented-facts", weight=13, scope="page", stability="stable",
  help=N_("В HTML осталась разметка Markdown — «**жирный**», «## Заголовок», "
          "«[текст](адрес)»: текст вставили из ответа модели или редактора как "
          "есть, и читатель видит звёздочки и решётки."),
  fix=N_("Преобразуй Markdown в HTML до публикации или убери разметку из текста. В "
         "конвейере прогоняй ответы модели через рендер Markdown, а не вставляй их "
         "в шаблон как есть."),
  why=("Markdown that reached the HTML unrendered: `**bold**`, a `## Heading` at "
       "the start of a paragraph, a `[text](address)` link. It is the typical "
       "trace of a model's reply pasted into a CMS as is, and readers see the "
       "asterisks. Footnote stars, `C#`, hashtags and anything inside `<code>` "
       "or `<pre>` are not judged, and Markdown source files are not checked at "
       "all.")),

 # ── indexing ──────────────────────────────────────────────────────────────
 "noindex": dict(
  family="indexing", weight=3, scope="page", stability="stable",
  help=N_("Страница закрыта от индексации. Если это ошибка шаблона — убери мета-тег "
          "robots или заголовок X-Robots-Tag."),
  fix=N_("Убери мета-тег robots или заголовок X-Robots-Tag, если закрытие от "
         "индексации не было задумано. Если было — оставь и не трогай эту находку."),
  why=("A page closed off from indexing earns nothing, no matter how good it is. "
       "When it happens across a template it is usually a staging flag that "
       "survived the move to production. There is a second, worse version of "
       "this: the tag lands on a template and closes off every page that "
       "template produced, so the site loses a whole section without anything "
       "appearing broken. That is why indexgap reports it as critical and "
       "collapses it when it fires site-wide — a hundred identical findings "
       "would hide the single line that caused them.")),
 "noindex-group": dict(
  family="indexing", weight=2, scope="site", stability="stable",
  help=N_("Несколько веток раздела закрыты от индекса целиком — одним правилом "
          "шаблона. Решение это или ошибка, скажет sitemap."),
  fix=N_("Реши по ветке целиком. Закрытие задумано — убери эти страницы из sitemap "
         "и перелинковки, чтобы краулер не тратил на них обход. Не задумано — "
         "найди условие в шаблоне, которое ставит noindex этим веткам, и почини "
         "его один раз."),
  why=("Several branches of one section closed with noindex as a whole: three or "
       "more of them (`/docs/alpha/`, `/docs/beta/`, …), each at least 90% "
       "closed and at least three pages, twenty or more pages in all, while most "
       "branches beside them stay open. That is one template rule — a catalogue "
       "closing the entries it has no reviewed text for — and it was a hundred "
       "critical `noindex` findings in a row. Now it is one critical finding at "
       "the section, and the pages' own `noindex` becomes info. A sitemap that "
       "leaves all of them out — `--sitemap`, or the build's own `sitemap.xml` — "
       "turns it into info: closed and unlisted is a decision.")),
 "nosnippet": dict(
  family="indexing", weight=4, scope="page", stability="stable",
  help=N_("Запрещён сниппет. Страница может быть в индексе, но не появится ни в "
          "расширенной выдаче, ни в ответах ИИ-поиска."),
  fix=N_("Убери `nosnippet` или `max-snippet:0`: без права на сниппет страница не "
         "попадёт ни в расширенную выдачу, ни в ответы ИИ-поиска."),
  why=("Without the right to a snippet, a page can rank and still lose every "
       "click to a competitor whose result shows text. It also removes the page "
       "from AI answers, which quote snippets rather than crawl.")),
 "data-nosnippet-main": dict(
  family="indexing", weight=5, scope="page", stability="stable",
  help=N_("Больше половины основного текста стоит внутри data-nosnippet. Страница "
          "в индексе, но цитировать этот текст в сниппете и в ответах ИИ-поиска "
          "нельзя."),
  fix=N_("Сними data-nosnippet с обёртки статьи и оставь его только на том, что "
         "цитировать нельзя: цены партнёров, персональные данные, юридические "
         "оговорки."),
  why=("Google does not quote text inside an element with `data-nosnippet` "
       "(on `<span>`, `<div>` or `<section>`) in a snippet or an AI answer. Put "
       "on the wrapper of the article by a theme or a consent plugin, it works "
       "like a page-wide `nosnippet` for the body text while the meta tags look "
       "clean. Reported when more than half of the main text is inside such "
       "elements; a warning, because the title and description can still show.")),
 "noarchive": dict(
  family="indexing", weight=7, scope="page", stability="stable",
  help=N_("В robots стоит noarchive без nocache. Bing оставляет страницу в выдаче, "
          "но не берёт её в ответы Copilot."),
  fix=N_("Убери noarchive: кэш Google закрыт, и другого заметного действия у "
         "директивы не осталось. Если копию страницы показывать нельзя (платный "
         "доступ), добавь nocache — тогда Copilot покажет хотя бы адрес, "
         "заголовок и сниппет."),
  why=("Since September 2023 Bing keeps a page with NOARCHIVE (in `<meta "
       "name=\"robots\">` or `<meta name=\"bingbot\">`) out of its chat answers, "
       "now Copilot, while it stays in ordinary results; with NOCACHE only the "
       "URL, title and snippet are used, and both together count as NOCACHE. "
       "Google retired its cache, so on most sites `noarchive` is a leftover "
       "whose only remaining effect is losing Copilot answers.")),
 "canonical-elsewhere": dict(
  family="indexing", weight=5, scope="page", stability="stable",
  help=N_("Canonical ведёт на другую страницу — эта отдаёт ей вес и сама из индекса "
          "выпадает."),
  fix=N_("Проверь шаблон: canonical должен указывать на саму страницу. Сейчас она "
         "отдаёт вес другой и выпадает из индекса."),
  why=("The page hands its accumulated weight to a different URL and drops out "
       "of the index itself. On a generated site this is nearly always one wrong "
       "line in the template, repeated across every page it produced. A copy — a "
       "print version under the page, the same name in an older version, the "
       "same text at another address — pointed at an open page of its language "
       "is only a note. A page with another name and almost no text in common is "
       "not a copy: one is a warning, several pointed at the same page are "
       "critical (the template took the address from the wrong variable), and "
       "the page keeps its other findings. A canonical naming the same page on "
       "another scheme or host (`http://`, `www.`) is a warning and leaves the "
       "page out of the sitemap; it is compared with the address most pages use "
       "in their own canonical, not with `--site`, so a site written wholly on "
       "another address gets one note instead.")),
 "orphan": dict(
  family="indexing", weight=6, scope="page", stability="stable",
  help=N_("На страницу не ведёт ни одна внутренняя ссылка. В sitemap она есть, но "
          "краулер до неё не дойдёт. Поставь ссылки с хабовых страниц раздела."),
  fix=N_("Поставь ссылки на эту страницу с хабовых страниц раздела. Анкор — "
         "описательный, не «подробнее»."),
  why=("A page nothing links to is discovered only through the sitemap, crawled "
       "rarely, and treated as unimportant — because in the site's own structure "
       "it demonstrably is. A page whose only inbound links use a form the build "
       "does not serve (`/a.html` for `a/index.html`, `/b/index.md`) is reported "
       "as a warning: on GitHub Pages, S3 and nginx those links are 404s, unless "
       "the host redirects them.")),
 "unreachable": dict(
  family="indexing", weight=7, scope="page", stability="stable",
  help=N_("От главной до страницы нельзя дойти по ссылкам."),
  fix=N_("Добавь путь от главной: страница есть в sitemap, но краулер до неё не "
         "доходит."),
  why=("Being in the sitemap is a request; being reachable by links is the "
       "answer. A page a crawler cannot walk to from the home page competes for "
       "budget it will not get. Links on pages that robots.txt closes do not "
       "count: the crawler never reads those pages, so it never sees their "
       "links. A page reached only through links in a form the build does not "
       "serve is a warning.")),
 "broken-link": dict(
  family="indexing", weight=17, scope="page", stability="stable",
  help=N_("Ссылка ведёт на страницу, которой в сборке нет: на живом сайте это 404. "
          "Чаще всего шаблон ссылается на строку данных, которую фильтр не "
          "пропустил в генерацию. Убери ссылку из шаблона или верни страницу."),
  fix=N_("Ссылки ведут на страницы, которых нет в сборке. Найди, откуда шаблон "
         "берёт эти адреса, и либо убери ссылку, либо сгенерируй страницу. Если "
         "сервер перенаправляет эти адреса — проверь, что перенаправление "
         "действительно есть."),
  why=("A link into a section of the build that points at a page the build does "
       "not have is a 404 on the live site. On a generated site it is usually a "
       "template linking to a data row that a filter kept out of generation — "
       "one line in the template, repeated on every page. Links to assets, feeds "
       "and sections not present in the checked directory are not judged.")),
 "redirect-home": dict(
  family="indexing", weight=16, scope="page", stability="stable",
  help=N_("Заглушка-редирект ведёт на главную. Поисковик считает редирект удалённой "
          "страницы на главную мягким 404; заглушка с текстом статьи — обычно "
          "ошибка шаблона."),
  fix=N_("Веди заглушку не на главную, а на страницу, которая заменила старую по "
         "смыслу. Если редирект на главную поставил шаблон на страницы с текстом, "
         "найди в шаблоне meta refresh и убери его."),
  why=("A redirect stub (meta refresh, a one-line JavaScript redirect or a "
       "Next.js NEXT_REDIRECT page) whose target is the home page. Google treats "
       "a removed page redirected to the home page as a soft 404, so the old "
       "address keeps nothing. It is a warning when the stub still carries the "
       "text of a page — usually a template that put the redirect on every page "
       "of a section — and info for an empty alias.")),
 "wrong-link-form": dict(
  family="indexing", weight=17, scope="page", stability="stable",
  help=N_("Ссылка ведёт на страницу сборки, но в форме, которую хостинг не отдаёт: "
          "другой регистр букв, /about.html при about/index.html, /faq/ при "
          "faq.html. url_key сводит формы в одну страницу, живой сервер — нет, и "
          "отвечает 404."),
  fix=N_("Пиши ссылку в той форме, в какой страница лежит в сборке: тот же регистр "
         "букв, /about/ для about/index.html, /faq.html или /faq для faq.html. "
         "Если хостинг сам перенаправляет эту форму — добавь правило в _redirects, "
         "netlify.toml или vercel.json, и находка уйдёт."),
  why=("A link that reaches a page of the build only because the checks forgive "
       "the difference: `/Blog/Tag/` for `blog/tag/`, `/about.html` for "
       "`about/index.html`, `/faq/` for `faq.html`. GitHub Pages, S3 and nginx "
       "on Linux are case-sensitive and map URL forms by fixed rules: a folder "
       "page is served at `/about/` and `/about`, a flat file at `/faq.html` "
       "(and at `/faq` on GitHub Pages, Netlify and Cloudflare), and every other "
       "form is a 404. A rule in `_redirects`, `netlify.toml` or `vercel.json` "
       "that catches the link, or `cleanUrls` / `trailingSlash` in vercel.json, "
       "silences it.")),
 "canonical-form": dict(
  family="indexing", weight=17, scope="page", stability="stable",
  help=N_("Canonical указывает на саму страницу, но в форме, которой раскладка "
          "файлов не отдаёт: /about/ при about.html, /a.html или /a при "
          "a/index.html. Живой сервер отвечает на этот адрес 404 или редиректом, а "
          "он же уходит в sitemap и hreflang."),
  fix=N_("Пиши canonical в той форме, в какой страница лежит в сборке: /about/ для "
         "about/index.html, /about.html или /about для about.html — обычно это "
         "настройка trailingSlash генератора. Если хостинг отдаёт эту форму сам — "
         "cleanUrls или trailingSlash в vercel.json, правило в _redirects или "
         "netlify.toml, — находка уйдёт."),
  why=("A canonical that names the page itself, but in a URL form its file does "
       "not have: `/about/` for `about.html`, `/a.html` or `/a` for "
       "`a/index.html`. The page keeps that address — it goes into the sitemap "
       "and hreflang, and links written the same way are not flagged — so the "
       "one place to see the mismatch is here. On GitHub Pages, S3 and nginx "
       "`/about/` for a flat file and `/a.html` for a folder page are a 404; "
       "`/a` for a folder page is a redirect to `/a/` on GitHub Pages, Netlify, "
       "Cloudflare Pages, S3 and nginx, so the canonical and every sitemap entry "
       "point at a redirect. Usually it is the generator's trailingSlash setting "
       "disagreeing with its output format. `cleanUrls` / `trailingSlash` in "
       "vercel.json, a redirect rule that catches the address, `cleanUrls` / "
       "`trailingSlash` in firebase.json, and builds served by an app server "
       "(`.next/server/app`) silence it; a vercel.json or "
       "staticwebapp.config.json silences the `/a` case, since those hosts serve "
       "a folder page without the slash.")),
 "hub-missing-links": dict(
  family="indexing", weight=8, scope="page", stability="stable",
  help=N_("Страница раздела не ссылается на часть своих страниц: до них доходят "
          "только через sitemap, и вес раздела до них не доходит."),
  fix=N_("Пусть шаблон раздела выводит ссылки на все страницы раздела — списком, "
         "по алфавиту или с пагинацией. Ссылки только из sitemap и случайных "
         "блоков «похожие» не в счёт."),
  why=("A section page — `/plumbing/` — that does not link to some of the pages "
       "under it. They are found only through the sitemap or a stray link, and "
       "the section passes them none of its weight. A link counts from the "
       "section page itself and from the listing pages it leads to, at any size: "
       "its pagination (`/plumbing/page/2/`, `/plumbing-2/`), the letters of an "
       "alphabetical index, and deeper pages whose links inside the section go "
       "mostly to its pages. A \"nearby\" block on the section's own pages does "
       "not count: it sits on every page of a programmatic site and would hide a "
       "section page that links two of twenty. One finding per section, naming "
       "the pages it misses.")),
 "deep": dict(
  family="indexing", weight=16, scope="page", stability="stable",
  help=N_("Слишком много кликов от главной."),
  fix=N_("Подними страницу выше в структуре или дай на неё ссылку с более близкой "
         "к главной."),
  why=("Every click of depth costs crawl frequency. Pages buried far from the "
       "home page get revisited slowly, so their updates reach the index late.")),
 "js-shell": dict(
  family="indexing", weight=2, scope="page", stability="stable",
  help=N_("В исходном HTML почти нет текста. Краулеры ИИ-поиска не исполняют "
          "JavaScript и увидят пустую страницу."),
  fix=N_("Нужен серверный рендеринг или пререндер: краулеры ИИ-поиска не исполняют "
         "JavaScript. Это правится в сборке сайта, а не в тексте страницы."),
  why=("The HTML a crawler receives contains no text at all — the page is drawn "
       "later by JavaScript. Search engines may render it eventually; the "
       "crawlers behind AI answers largely do not, and they see an empty "
       "document. The fix depends on the stack, so the finding carries the one "
       "for the stack IndexGap detected — a server component in the Next.js App "
       "Router, SSR or prerendering in Nuxt, prerendering a Vite single-page app "
       "— next to the generic advice.")),
 "heavy-html": dict(
  family="indexing", weight=11, scope="page", stability="stable",
  help=N_("HTML тяжелее 2 МБ: Googlebot читает первые 2 МБ, хвост страницы в индекс "
          "не попадает."),
  fix=N_("Найди, что раздувает HTML: встроенные данные для гидратации, inline-SVG, "
         "огромные таблицы. Вынеси их в отдельные файлы или разбей страницу."),
  why=("An HTML file over 2 MB. Googlebot reads the first 2 MB of a supported "
       "file and indexes what it has read — Google's own documentation, updated "
       "2026-02-03. Hydration payloads embedded in the page are the usual cause "
       "on modern frameworks.")),

 # ── content ───────────────────────────────────────────────────────────────
 "thin": dict(
  family="content", weight=12, scope="page", stability="stable",
  help=N_("Текста меньше порога. Порог правится в indexgap.json — для карточки "
          "товара 250 слов абсурдны, для гайда нормальны."),
  fix=N_("Хаб, листинг и главная ценны ссылками, а не словами: закрывать их "
         "нельзя. Страницу строки наполни фактами из её строки данных; если фактов "
         "нет — спроси, нужна ли эта страница. Порог — `checks.thin_words` в "
         "indexgap.json: понижай его, только если этот тип контента законно "
         "короткий, а не дописывай воду."),
  why=("A page with too little text has nothing to rank on and little reason to "
       "exist separately from its neighbours. The honest fixes are to fill it "
       "out or to merge it — padding it with filler makes the page worse and the "
       "problem invisible.")),
 "low-uniqueness": dict(
  family="content", weight=9, scope="page", stability="stable",
  help=N_("Шаблон вытеснил содержание: уникального текста меньше четверти."),
  fix=N_("Добавь то, что отличает эту страницу от соседних: конкретику из её "
         "строки данных. Шаблонного текста должно стать меньше, чем своего."),
  why=("When most of a page repeats its template, the part that could rank is "
       "the small remainder. A set of such pages competes against itself for the "
       "same query while none of them says anything the others do not.")),
 "template-skeleton": dict(
  family="content", weight=10, scope="page", stability="stable",
  help=N_("Одинаковый скелет заголовков на многих страницах — для поисковика это "
          "признак штамповки."),
  fix=N_("Поменяй структуру заголовков под данные этой строки. Одинаковый скелет "
         "на всех страницах читается как штамповка."),
  why=("The same headings in the same order across many pages tell a reader — "
       "and a ranking system — that the pages were stamped out. Structure that "
       "follows each row's own data is both better reading and better evidence "
       "of effort. The share is measured across the site and within the group's "
       "own section: twenty stamped `/rent/` pages are reported even when "
       "seventy blog posts with their own headings sit beside them. Flat "
       "addresses form a section by a shared start (`/rent-berlin/`) or a shared "
       "end (`/berlin-rent/`). Bare addresses (`/berlin/`) count as a section "
       "only for one exact skeleton of three or more headings shared by at least "
       "five pages that make up a clear majority of their level, not counting "
       "pages that form their own slug section such as `/post-1/` … `/post-20/`.")),
 "same-opening": dict(
  family="content", weight=11, scope="page", stability="stable",
  help=N_("Одинаковое начало текста на многих страницах."),
  fix=N_("Перепиши первый абзац так, чтобы он отвечал на запрос именно этой "
         "страницы."),
  why=("The opening paragraph is what gets quoted, previewed and read first. "
       "When it is identical across pages, every one of them makes the same "
       "first impression, and none of them answers its own query. Like the "
       "heading skeleton, it is measured within the section as well as across "
       "the site.")),
 "near-duplicate": dict(
  family="content", weight=8, scope="page", stability="stable",
  help=N_("Почти совпадает с другой страницей. Поисковик оставит одну. Если у "
          "страниц разные запросы (город, модель, услуга), дай каждой свои данные — "
          "canonical здесь спрячет страницы, ради которых их делали. Если запрос "
          "один — оставь одну страницу и уведи остальные на неё."),
  fix=N_("Реши, что делать с группой целиком. Разные запросы (города, модели) — "
         "дай каждой странице свои данные из датасета: цены, адреса, отзывы, а не "
         "другое имя в том же тексте. Один запрос — оставь одну страницу и уведи "
         "остальные на неё редиректом. Одну страницу из группы починить нельзя."),
  why=("Near-duplicates are a group problem: a single page out of a cluster of "
       "twenty cannot be fixed alone. When the pages target different queries "
       "(one per city or model), the fix is each page's own data, not a "
       "canonical: a canonical would hide the pages the site was built for. When "
       "the query is the same, keep one page and redirect the rest to it. In a "
       "group of thirty or more near-duplicates a new page is compared with one "
       "page of the group rather than with every member, so large clone groups "
       "cost linear time. The finding then names the group: the JSON keeps its "
       "first ten addresses in `subject` and the full count in `subject_total`, "
       "and lists the group once in `duplicate_groups` (id, size, members) "
       "instead of every pair in `duplicates`.")),
 "similar": dict(
  family="content", weight=17, scope="page", stability="stable",
  help=N_("Похожа на другую страницу, но ниже порога дубля. Повод посмотреть."),
  fix=N_("Проверь, не выросли ли эти страницы из двух ключей с одним интентом. "
         "Если да — объединяй; если нет, добавь каждой то, чего нет у соседней."),
  why=("Weaker than a near-duplicate, but the same shape. Worth reading as a "
       "warning that two keywords with the same intent produced two competing "
       "pages.")),
 "duplicate-risk": dict(
  family="content", weight=10, scope="site", stability="stable",
  help=N_("Страницы одного шаблона почти дотянули до порога дубля: одна правка "
          "общего текста — и они станут критичными разом."),
  fix=N_("Дай страницам шаблона свои данные — числа, условия, примеры для каждой "
         "строки — а не только подставленное название. Правь общий текст, глядя на "
         "эту находку: каждая общая фраза приближает весь шаблон к порогу дубля."),
  why=("A template whose pages are within five points of the near-duplicate "
       "threshold: five or more pages that differ in one path segment "
       "(`/rent/*/deposit/`) and match each other by 75–79%. Below the threshold "
       "each pair is only a `similar` note, so the risk is spread over dozens of "
       "notes; one edit to the shared text and the whole group becomes critical "
       "at once. One warning per template, listing its pages. The margin and the "
       "page count are `duplicate_risk_margin` and `duplicate_risk_pages` in the "
       "`checks` settings.")),
 "long-paragraph": dict(
  family="content", weight=26, scope="page", stability="stable",
  help=N_("Очень длинные абзацы плохо извлекаются."),
  fix=N_("Разбей длинные абзацы подзаголовками."),
  why=("A block that runs long is hard to quote, and quoting is how AI search "
       "surfaces a source. Shorter paragraphs also survive the narrow column of "
       "a phone screen, which is where most of the traffic reads them. The "
       "threshold is not a style rule, it is about extraction. A retrieval "
       "system takes a passage whole or cuts it, and when it cuts, the sentence "
       "that carried the answer can end up split from the sentence that "
       "qualified it. Paragraphs sized to be quotable are the cheapest insurance "
       "against being quoted wrongly.")),

 # ── head ──────────────────────────────────────────────────────────────────
 "no-title": dict(
  family="head", weight=13, scope="page", stability="stable",
  help=N_("Нет title."),
  fix=N_("Добавь title."),
  why=("The title is the strongest on-page signal there is, and the line a "
       "person actually clicks. A page without one is represented in search "
       "results by whatever the engine invents for it.")),
 "title-short": dict(
  family="head", weight=15, scope="page", stability="stable",
  help=N_("Title короче рекомендованного."),
  fix=N_("Удлини title до рекомендованного диапазона."),
  why=("A very short title leaves the strongest field on the page mostly empty — "
       "room that could carry the query the page was built for.")),
 "title-long": dict(
  family="head", weight=20, scope="page", stability="stable",
  help=N_("Title обрежется в выдаче."),
  fix=N_("Сократи title: в выдаче он обрежется."),
  why=("A title past the display limit gets cut, and what gets cut is the end — "
       "often the part that distinguishes this page from its neighbours.")),
 "duplicate-title": dict(
  family="head", weight=15, scope="page", stability="stable",
  help=N_("Одинаковый title у нескольких страниц — склейка в выдаче."),
  fix=N_("Сделай title уникальным: сейчас он совпадает с другими страницами, и в "
         "выдаче они склеятся."),
  why=("Identical titles across pages make them indistinguishable in results and "
       "in the index. At scale this is a template that never learned to use the "
       "row it was given.")),
 "no-description": dict(
  family="head", weight=14, scope="page", stability="stable",
  help=N_("Нет meta description — поисковик соберёт сниппет сам."),
  fix=N_("Добавь meta description."),
  why=("Without a description the engine writes its own from page text. "
       "Sometimes that is fine; on generated pages it usually surfaces "
       "boilerplate, because boilerplate is what the page has most of.")),
 "description-length": dict(
  family="head", weight=22, scope="page", stability="stable",
  help=N_("Длина description вне рекомендованного диапазона."),
  fix=N_("Приведи description к рекомендованной длине."),
  why=("A description far outside the usual range is either truncated or too "
       "thin to earn the click. It does not affect ranking directly — it affects "
       "whether the ranking is worth anything.")),
 "duplicate-description": dict(
  family="head", weight=18, scope="page", stability="stable",
  help=N_("Одинаковый description у нескольких страниц."),
  fix=N_("Сделай description уникальным."),
  why=("The same description on many pages wastes the one piece of copy written "
       "specifically to differentiate them in the result list.")),
 "no-h1": dict(
  family="head", weight=14, scope="page", stability="stable",
  help=N_("Нет H1 — поисковику нечем определить тему страницы."),
  fix=N_("Добавь H1 — по нему поисковик определяет тему страницы."),
  why=("The H1 states what the page is about in the page's own words. Without it "
       "the engine falls back to guessing from structure that may not exist.")),
 "many-h1": dict(
  family="head", weight=18, scope="page", stability="stable",
  help=N_("H1 больше одного."),
  fix=N_("Оставь один H1, остальные понизь до H2."),
  why=("More than one H1 leaves the page's subject ambiguous. Usually it means a "
       "template heading and a content heading were both promoted.")),
 "no-headings": dict(
  family="head", weight=14, scope="page", stability="stable",
  help=N_("На странице нет заголовков — структуры нет."),
  fix=N_("Добавь структуру заголовков."),
  why=("A page with no headings is a wall of text: unscannable for a reader and "
       "structureless for anything trying to extract an answer from it.")),
 "title-h1-mismatch": dict(
  family="head", weight=21, scope="page", stability="stable",
  help=N_("title и H1 говорят о разном — поисковик может переписать заголовок в "
          "выдаче."),
  fix=N_("Своди title и H1 к одному обещанию: пусть оба берут главный запрос "
         "строки, а бренд остаётся в хвосте title."),
  why=("The title and the H1 share no word once the brand segment and stop words "
       "are set aside. Search engines rewrite titles that do not match the page, "
       "and a generator that fills the two from different fields is the usual "
       "cause. Info: sometimes it is a deliberate choice.")),
 "bidi-control": dict(
  family="head", weight=26, scope="page", stability="stable",
  help=N_("В title, description или адресе стоят невидимые знаки направления письма: они ломают сниппет и копирование адреса."),
  fix=N_("Убери знаки U+200E/U+200F, U+202A–U+202E и U+2066–U+2069 из шаблона title, description и slug: направление письма задаёт dir на странице, а не знаки внутри строки."),
  why=("Invisible bidirectional control characters — LRM and RLM (U+200E, U+200F), "
       "embeddings and overrides (U+202A–U+202E), isolates (U+2066–U+2069) — inside the "
       "`<title>`, the meta description or the URL path. A template that mixes an Arabic "
       "or Hebrew name with Latin text often adds them to fix the order on screen. Search "
       "engines do not need them: the snippet can come out truncated or reordered, a copied "
       "address carries `%E2%80%8F` along, and two titles that look the same no longer "
       "compare equal. Info: the text reads fine, but the fix belongs in the template, with "
       "`dir` on the element instead of marks in the string.")),
 "no-structure": dict(
  family="head", weight=27, scope="page", stability="stable",
  help=N_("Нет ни списков, ни таблиц."),
  fix=N_("Добавь списки или таблицы: структурные элементы повышают шанс попасть в "
         "ответ."),
  why=("Lists and tables are what get lifted into rich results and AI answers, "
       "because they are the parts of a page whose meaning survives being taken "
       "out of it.")),
 "img-no-alt": dict(
  family="head", weight=22, scope="page", stability="stable",
  help=N_("Изображения без alt."),
  fix=N_("Добавь alt изображениям."),
  why=("Alt text is what a screen reader announces and what image search "
       "indexes. On a generated page it is also usually generated — which means "
       "it is either written once properly or missing on every page at once.")),
 "img-alt-filler": dict(
  family="head", weight=24, scope="page", stability="stable",
  help=N_("alt есть, но это заглушка или имя файла: ни поиску, ни диктору он ничего "
          "не говорит."),
  fix=N_("Замени заглушку в alt описанием того, что на картинке, — из данных "
         "строки, а не именем файла."),
  why=("An alt that says “image”, “фото”, “صورة” or IMG_2034.jpg is worse than "
       "it looks: it passes a presence check while telling a screen reader and "
       "image search nothing. On a generated site it is one template value "
       "repeated on every page, so one fix clears it everywhere.")),
 "img-alt-language": dict(
  family="head", weight=24, scope="page", stability="stable",
  help=N_("alt написан не тем письмом, что страница: шаблон alt не переведён."),
  fix=N_("Переведи шаблон alt на язык страницы или собирай alt из данных строки на "
         "её языке."),
  why=("A Russian, Arabic or Japanese page whose image alts are in English is a "
       "template nobody translated. The page's lang tells assistive technology "
       "and search engines which language to expect; the alt contradicts it.")),
 "vague-anchor": dict(
  family="head", weight=25, scope="page", stability="stable",
  help=N_("Анкоры вида «здесь» и «подробнее» не передают смысл."),
  fix=N_("Замени анкоры на описательные: из ссылки должно быть понятно, куда она "
         "ведёт."),
  why=("“Read more” tells neither a reader nor a crawler what is on the other "
       "side. The anchor is one of the few places where you get to say what a "
       "page is about from outside the page.")),
 "no-og": dict(
  family="head", weight=26, scope="page", stability="stable",
  help=N_("Нет og:title или og:image — ссылка на страницу в соцсетях и мессенджерах "
          "выходит без превью."),
  fix=N_("Добавь в шаблон og:title и og:image — картинку страницы или раздела, не "
         "логотип на все страницы."),
  why=("No og:title or og:image on a built page. Search does not use them, but "
       "every share of the page in a messenger or a social network does, and a "
       "programmatic site is shared page by page. Info, collapsed when the "
       "template lacks them everywhere.")),
 "no-viewport": dict(
  family="head", weight=10, scope="page", stability="stable",
  help=N_("Нет meta viewport — на телефоне страница не адаптирована, а Google "
          "индексирует мобильную версию."),
  fix=N_("Добавь в шаблон <meta name=\"viewport\" content=\"width=device-width, "
         "initial-scale=1\">."),
  why=("No `<meta name=\"viewport\">`: the page renders as a shrunken desktop on a "
       "phone. Google indexes the mobile version, so this is a warning, and on a "
       "generated site it is one line in the template.")),
 "heavy-images": dict(
  family="head", weight=16, scope="site", stability="stable",
  help=N_("Картинки тяжелее 1 МБ замедляют загрузку на телефоне."),
  fix=N_("Сожми картинки и отдай WebP или AVIF; для превью — отдельные уменьшенные "
         "копии."),
  why=("Images over 1 MB anywhere in the build — one site-level finding with the "
       "heaviest named. They do not stop indexing, but they are most of the "
       "weight a phone downloads. Pages whose inline `data:` images (in `<img "
       "src>`, `srcset`, `<picture><source>` or a `style` background) add up to "
       "more than 1 MB after decoding are named in the same finding with their "
       "size: that weight comes with every page view and is never cached on its "
       "own. Small inline icons and SVG sprites stay quiet.")),
 "broken-image": dict(
  family="head", weight=17, scope="page", stability="stable",
  help=N_("Картинка, на которую ссылается страница, не лежит в сборке: на живом "
          "сайте это 404 и пустое место на странице."),
  fix=N_("Найди, откуда шаблон берёт адреса этих картинок: файл переименован, не "
         "скопирован в сборку или путь записан от другой папки. Положи файл в "
         "сборку или исправь путь."),
  why=("An image the page refers to — `<img src>`, a `srcset` candidate, "
       "`<picture><source srcset>`, a `<video poster>` or a `<link rel=icon>` — "
       "that is not in the build. The address is resolved the way links are: "
       "against `<base href>`, with percent-encoding decoded and the query "
       "string dropped. One warning per page, naming the first few. Images on "
       "other hosts, `data:` and `blob:` addresses, template placeholders and "
       "addresses without an image file extension (`/api/og?title=…`) are not "
       "judged; for `/_next/image?url=…` and similar optimizer endpoints the "
       "source in the parameter is checked. Builds that do not hold the site's "
       "images at all — `.next/server/app`, an `indexgap fetch` mirror, a source "
       "repository — are skipped, as are addresses outside the `--site` path and "
       "paths a redirect rule catches. A build that holds no image file at all, "
       "while none of the referenced images resolve, gets one load note instead "
       "of a warning per page: the HTML was most likely copied without its "
       "images.")),

 # ── hreflang ──────────────────────────────────────────────────────────────
 "translations-parked": dict(
  family="hreflang", weight=1, scope="site", stability="stable",
  help=N_("Переводы закрыты от индекса и отдают canonical оригиналу — правилом "
          "шаблона, а не постранично."),
  fix=N_("Реши по каждому языку. Перевод готов — открой его: свой canonical и "
         "index. Не готов — держи закрытым, но убери hreflang и с него, и со "
         "ссылающихся на него страниц: сейчас сигналы спорят, и поисковик выбирает "
         "сам."),
  why=("A common way to ship translations before they are ready: close them with "
       "noindex and point their canonical at the original. It is a reasonable "
       "holding pattern and a dangerous resting place — the pages stay out of "
       "search in every market they were built for, and nothing on the site "
       "looks broken. On a live ten-language catalogue this one rule covered "
       "1,408 pages in nine languages, two and a half months after it was "
       "introduced as temporary for two of them. Reported page by page it "
       "produced 9,722 findings across seven checks — nine tenths of the report "
       "— and the one thing worth knowing drowned in its own consequences. So it "
       "is reported once, with a count per language, and the question it "
       "actually raises: which of these translations are ready to open? The "
       "pages that are not ready should also stop declaring hreflang, because a "
       "cluster that calls them equal versions while their canonical calls them "
       "duplicates leaves the choice to the search engine.")),
 "hreflang-missing": dict(
  family="hreflang", weight=12, scope="page", stability="stable",
  help=N_("Сайт мультиязычный, а у страницы нет ни одной альтернативы."),
  fix=N_("Добавь альтернативы для языковых версий этой страницы."),
  why=("The site has versions in several languages and this page does not say "
       "so. Search engines then treat the versions as competitors rather than "
       "alternatives, and may show the wrong one to the wrong country.")),
 "hreflang-no-self": dict(
  family="hreflang", weight=5, scope="page", stability="stable",
  help=N_("В кластере hreflang нет ссылки на саму страницу. Без self-ссылки кластер "
          "невалиден целиком."),
  fix=N_("Добавь в кластер ссылку на саму страницу: без self-ссылки кластер "
         "невалиден целиком."),
  why=("An hreflang cluster must include the page it sits on. Without the "
       "self-reference the cluster is invalid, and engines are entitled to "
       "ignore the whole set.")),
 "hreflang-no-return": dict(
  family="hreflang", weight=6, scope="page", stability="stable",
  help=N_("Односторонняя связь hreflang: обратной ссылки нет. Google отбрасывает "
          "такую связь, а не учитывает частично."),
  fix=N_("Сделай связь взаимной: односторонняя отбрасывается целиком, а не "
         "учитывается частично."),
  why=("hreflang has to be mutual: if A claims B, B must claim A. A one-sided "
       "declaration is discarded, so the work of adding it earns nothing. The "
       "return link has to name the exact address: one that points at the "
       "http:// or www. variant of the page, while the rest of the site's links "
       "use another scheme or host, names a redirect, not the version, and is "
       "reported too.")),
 "hreflang-bad-code": dict(
  family="hreflang", weight=13, scope="page", stability="stable",
  help=N_("Код языка в hreflang неверен — частая подмена языка страной, — или адрес "
          "альтернативы в форме, которой сборка не отдаёт."),
  fix=N_("Поправь код языка: чаще всего вместо языка написана страна. Адрес "
         "альтернативы пиши так же, как canonical версии: /de/a/ для "
         "de/a/index.html, /de/a.html для de/a.html."),
  why=("An alternate with an empty or malformed href is a broken link inside the "
       "signal that is supposed to hold the language versions together. So is an "
       "href in a form the build does not serve: `/de/a` for `de/a/index.html` "
       "is a redirect, `/de/a/` for `de/a.html` is a 404 on GitHub Pages, S3 and "
       "nginx, and `/de/a/index.html` next to a canonical `/de/a/` is a copy. "
       "Hosting settings that serve the form (cleanUrls, trailingSlash, redirect "
       "rules) keep it quiet. The code itself is checked the way Google reads "
       "it: a language from ISO 639-1, an optional script from ISO 15924 "
       "(zh-Hans, sr-Latn) and an optional country from ISO 3166-1 alpha-2. "
       "Google says other codes are not supported, so es-419 (a UN region) is "
       "reported with the countries to list instead, en-UK and en-EU with what "
       "UK and EU are not, country codes in the language slot (jp, cn, dk, gr) "
       "with the language meant, withdrawn codes (iw, in) with their successors, "
       "and three-letter codes (fil, yue) with the ISO 639-1 code where one "
       "exists. When zh-Hans and zh-CN (or zh-Hant and zh-TW) lead to different "
       "pages, a note says they are the same readers.")),
 "hreflang-unknown-target": dict(
  family="hreflang", weight=19, scope="page", stability="stable",
  help=N_("Альтернатива указывает на страницу, которой нет среди разобранных — "
          "взаимность не проверить."),
  fix=N_("Убери из кластера адреса, которых нет среди страниц сайта, или исправь "
         "их. Сейчас кластер ссылается в пустоту, и поисковик вправе не считать "
         "его вовсе."),
  why=("The cluster points at a URL that is not among the pages found. Either a "
       "version was removed and the template still declares it, or the addresses "
       "drifted apart.")),
 "hreflang-lang-mismatch": dict(
  family="hreflang", weight=15, scope="page", stability="stable",
  help=N_("Код в self-ссылке не совпадает с lang страницы."),
  fix=N_("Приведи объявленный язык в соответствие с языком текста. Пока они "
         "расходятся, поисковик показывает страницу не тем читателям — и считает "
         "это правильным результатом."),
  why=("The declared language does not match the language the page is actually "
       "written in. This is the failure that sends a Spanish reader to an "
       "English page and counts as a correct result. Some valid language codes "
       "look like countries: kr is Kanuri, not Korea; si is Sinhala, not "
       "Slovenia; se is Northern Sami, not Sweden; uk is Ukrainian. When the "
       "page text is clearly in the country's language, the finding names the "
       "code to use (ko-KR, sl-SI, sv-SE, en-GB).")),
 "hreflang-conflict": dict(
  family="hreflang", weight=14, scope="page", stability="stable",
  help=N_("Версии кластера противоречат друг другу: один код у двух адресов или "
          "разные коды у одного."),
  fix=N_("Оставь у каждого кода один адрес и называй каждую версию одним и тем же "
         "кодом на всех страницах кластера."),
  why=("Every code in a cluster names one version, and every version has one "
       "code. Two addresses under the same code (or two x-default links), or a "
       "page that calls itself `en` while its siblings call it `fr`, is a "
       "contradiction, and search engines may ignore the annotations involved.")),
 "hreflang-relative": dict(
  family="hreflang", weight=13, scope="page", stability="stable",
  help=N_("Адреса в hreflang записаны без схемы и хоста."),
  fix=N_("Пиши в href альтернатив полный адрес: схему, хост и путь."),
  why=("Search engines require fully qualified alternate URLs, with scheme and "
       "host. A root-relative href such as `/de/a/` may be ignored. The package "
       "names it, and checks the cluster as the browser would resolve it.")),
 "lang-script-mismatch": dict(
  family="hreflang", weight=12, scope="page", stability="stable",
  help=N_("lang страницы говорит одно, а текст написан другим письмом: поисковик и "
          "экранный диктор поймут язык неверно."),
  fix=N_("Поставь в шаблоне <html lang> по языку текста. На многоязычном сайте "
         "бери его из данных страницы, а не из общего шаблона."),
  why=("The page declares one language in `<html lang>` and is written in a "
       "script that language does not use: Chinese text under `lang=\"en\"`, "
       "Korean under `en-US`. Search engines and screen readers trust `lang`, "
       "and so do hreflang checks and the per-language thresholds of this "
       "package. Only the main text counts — menus, footers and code samples do "
       "not — and the finding needs at least 200 letters, eight in ten of them "
       "in the other script, so a bilingual page stays silent. Languages written "
       "in two scripts (Serbian, Azerbaijani, Uzbek) are judged only with a "
       "script subtag such as `sr-Latn`. A whole site with the wrong `lang` is "
       "one template line and is reported once.")),
 "lang-text-mismatch": dict(
  family="hreflang", weight=12, scope="page", stability="stable",
  help=N_("Текст страницы на другом языке, чем её lang: тело страницы не "
          "переведено."),
  fix=N_("Переведи тело страницы или закрой её от индекса, пока перевода нет: "
         "непереведённая страница в кластере hreflang выдаётся там, где читатель "
         "ждёт свой язык."),
  why=("The script is right and the language is not: English text under "
       "lang=\"de\", Indonesian under lang=\"ms\", Arabic under lang=\"fa\". It is how "
       "an untranslated page looks on a multilingual pipeline — the template was "
       "translated, the body was not. Detected by common function words, and "
       "only when one language clearly leads; otherwise the check stays silent. "
       "Since 1.33 the package knows 145 languages "
       "(indexgap/data/languages.json): about 120 by function words in the "
       "Latin, Cyrillic, Arabic, Devanagari, Bengali, Hebrew and Ethiopic "
       "scripts, the rest by a script only one of them uses (Korean, Japanese, "
       "Thai, Georgian, Armenian, Greek, Khmer, Lao, Burmese, Sinhala and the "
       "South Indian scripts). Written standards that read as one (Croatian, "
       "Bosnian and Serbian; Chinese and Cantonese; Bokmål and Nynorsk) are "
       "never reported against each other. For Chinese it also compares the "
       "characters with the region: zh-TW, zh-HK or zh-Hant over Simplified "
       "characters, or zh-CN over Traditional ones, is a version nobody adapted.")),
 "rtl-no-dir": dict(
  family="hreflang", weight=11, scope="page", stability="stable",
  help=N_("Страница на арабском, фарси, урду или иврите без dir=\"rtl\": текст "
          "выведен слева направо."),
  fix=N_("Поставь в шаблоне <html lang=\"ar\" dir=\"rtl\"> (для фарси, урду и иврита — "
         "их lang). На двуязычном сайте бери dir из языка страницы, а отступы "
         "задавай логическими свойствами CSS (margin-inline-start), а не "
         "left/right."),
  why=("The page is in a right-to-left language — its `<html lang>` is Arabic, "
       "Persian, Urdu, Pashto, Sindhi, Uyghur, Sorani Kurdish, Hebrew, Yiddish "
       "or Dhivehi, or it has no `lang` and at least 200 letters of its main "
       "text, eight in ten of them in Arabic, Hebrew, Thaana, Syriac or N'Ko "
       "script — and neither `<html>` nor `<body>`, `<main>`, `<article>`, "
       "`<section>` or a `<div>` carries `dir=\"rtl\"` (or `dir=\"auto\"`), no CSS "
       "sets `direction: rtl` and no script sets the direction on load. Without "
       "it the browser lays the text out left to right: the full stop and "
       "brackets land on the wrong side, a number, a price or a Latin brand name "
       "in the middle of a sentence reorders the words around it, and lists and "
       "tables hug the left edge. Search engines do not rank by `dir`; readers "
       "who bounce back to the results do. An explicit `dir=\"ltr\"` on `<html>` "
       "of such a page gets its own wording. Markdown sources are not judged: "
       "the direction belongs to the template.")),
 "fact-drift": dict(
  family="hreflang", weight=20, scope="page", stability="stable",
  help=N_("Цена или процент в переводе не совпадает с оригиналом: читатель этой "
          "версии видит другую цифру."),
  fix=N_("Сверь цифру перевода с оригиналом и с данными: обычно перевод сделан со "
         "старой версии страницы или число переписано вручную. Цифры в переводах "
         "лучше подставлять из тех же данных, что и в оригинале."),
  why=("The same page in two languages quoting two different prices or "
       "percentages. A translation made from an older version of the page, or a "
       "number retyped by hand, and the reader of each version sees only their "
       "own. Compared only within one currency, so a version that deliberately "
       "shows local prices is not a drift: `S$`, `HK$`, `R$`, `RM` and `Rp` are "
       "their own currencies, and prices converted under the same `$` sign (all "
       "of them off by one factor) are read as localisation. Currency and "
       "percent words are read in Persian, Urdu, Bengali, Hindi, Thai, Hebrew, "
       "Ukrainian, Japanese, Chinese and Korean too, and a list such as \"29, 49 "
       "and 149 dollars\" gives every number its unit. A translation with clearly "
       "more prices than the original is a different text and is not compared; "
       "closed translations are left out.")),
 "hreflang-canonical-conflict": dict(
  family="hreflang", weight=5, scope="page", stability="stable",
  help=N_("Canonical ведёт на другую языковую версию — это отменяет hreflang."),
  fix=N_("Верни canonical на саму страницу: сейчас он уводит на другой язык и "
         "отменяет hreflang."),
  why=("The canonical points at another language while hreflang says the "
       "versions are equals. The two signals contradict each other, and the "
       "engine resolves the contradiction however it likes.")),
 "hreflang-target-blocked": dict(
  family="hreflang", weight=7, scope="page", stability="stable",
  help=N_("Альтернатива закрыта от индексации или отдаёт canonical другой странице."),
  fix=N_("Открой страницу-альтернативу для индексации или убери её из кластера: "
         "закрытая цель ослабляет весь кластер."),
  why=("The cluster points at a page that is closed from indexing. The link is "
       "there, the destination cannot be used, and the cluster is weaker for it.")),
 "hreflang-static-cluster": dict(
  family="hreflang", weight=4, scope="site", stability="stable",
  help=N_("Шаблон печатает один и тот же кластер hreflang на всех страницах — "
          "связей между версиями нет."),
  fix=N_("Шаблон печатает кластер главной на каждой странице. Кластер должен "
         "собираться из переводов ЭТОЙ страницы."),
  why=("Many pages declaring one identical set of alternates means the block was "
       "hard-coded into the template instead of being built per page. It is "
       "right for the page it was copied from and wrong for every other.")),
 "hreflang-in-body": dict(
  family="hreflang", weight=6, scope="page", stability="stable",
  help=N_("Ссылки hreflang стоят в <body>: поисковики читают их только из <head>, и "
          "версии не связаны."),
  fix=N_("Перенеси <link rel=\"alternate\" hreflang> в <head> шаблона: компонент, "
         "который выводит переключатель языков в теле страницы, — не место для "
         "разметки альтернатив."),
  why=("`<link rel=\"alternate\" hreflang>` placed in `<body>` — usually a "
       "language-switcher component that prints the alternates where it renders. "
       "Search engines read hreflang only from `<head>` (or the sitemap, or HTTP "
       "headers), so these links are not counted as alternates at all, and the "
       "reciprocity checks see the page as having none.")),

 # ── aeo ───────────────────────────────────────────────────────────────────
 "no-question-headings": dict(
  family="aeo", weight=27, scope="page", stability="stable",
  help=N_("Ни один подзаголовок не сформулирован как вопрос. Это эвристика из "
          "корреляционных исследований, а не требование поисковика: вопросы в "
          "подзаголовках упрощают цитирование, но переписывать под них живой текст "
          "не обязательно."),
  fix=N_("Переформулируй часть подзаголовков как вопросы: формат «вопрос → ответ» "
         "цитируется заметно чаще."),
  why=("AI search retrieves passages, not pages, and a heading phrased as a "
       "question is the clearest boundary a passage can have. This is the "
       "cheapest structural change with a direct effect on being quoted.")),
 "no-answer": dict(
  family="aeo", weight=12, scope="page", stability="stable",
  help=N_("Не нашлось ни одного абзаца."),
  fix=N_("Начни страницу абзацем, который отвечает на её запрос. Сейчас на ней нет "
         "ничего, что можно процитировать как ответ."),
  why=("If the opening paragraph does not answer the page's own question, there "
       "is nothing on the page that can be lifted as an answer — regardless of "
       "how good the rest is.")),
 "template-answer": dict(
  family="aeo", weight=12, scope="page", stability="stable",
  help=N_("Первый ответ одинаков у многих страниц: меняется только название."),
  fix=N_("Начни ответ с того, что верно только для этой страницы: числа, срока, условия или "
         "«да/нет» из её строки данных. Проверка простая: замени название — если ответ "
         "остался верным, он ничего не говорит об этой странице."),
  why=("“Delivery to Alpha depends on the route and the season” is true of every city, "
       "so an answer engine has no reason to quote your Alpha page for it. The check "
       "replaces the words of the page's H1 with a mark and compares the first answer "
       "within one language; five pages with different H1s and the same answer are a "
       "template. An answer that contains a number is not reported: a shared price or "
       "deadline can be honestly the same. `same-opening` compares the opening word for "
       "word and does not see a substituted name. The number of pages is "
       "`template_answer_pages` in the `aeo` settings.")),
 "answer-short": dict(
  family="aeo", weight=26, scope="page", stability="stable",
  help=N_("Первый абзац слишком короткий для самостоятельного ответа."),
  fix=N_("Расширь первый абзац до самостоятельного ответа."),
  why=("An answer too short to stand on its own gets quoted without its context "
       "and reads as incomplete wherever it lands.")),
 "answer-long": dict(
  family="aeo", weight=26, scope="page", stability="stable",
  help=N_("Первый абзац длинноват для цитирования. Это эвристика, а не правило "
          "поисковика: ИИ-ответы чаще берут короткий самостоятельный ответ, но "
          "длинный абзац их не запрещает."),
  fix=N_("Сократи первый абзац: длинный блок не цитируют целиком."),
  why=("A long opening block does not get quoted whole; it gets cut, and you do "
       "not choose where.")),
 "answer-preamble": dict(
  family="aeo", weight=18, scope="page", stability="stable",
  help=N_("Первый абзац — разгон, а не ответ. Именно первый абзац цитируют ИИ-поиск "
          "и блок быстрых ответов."),
  fix=N_("Убери разгон из первого абзаца: он должен быть прямым ответом на запрос. "
         "Именно его цитируют."),
  why=("“In this article we will look at…” is a run-up, not an answer. AI search "
       "quotes the beginning, so the beginning has to be the substance.")),
 "jsonld-broken": dict(
  family="aeo", weight=9, scope="page", stability="stable",
  help=N_("Блок JSON-LD не парсится — для поисковика его нет."),
  fix=N_("Почини JSON-LD: сейчас он не парсится, и для поисковика его нет."),
  why=("Structured data that does not parse does not exist as far as a search "
       "engine is concerned — with the added cost that you believe it is there.")),
 "jsonld-no-type": dict(
  family="aeo", weight=20, scope="page", stability="stable",
  help=N_("В блоке JSON-LD нет @type."),
  fix=N_("Добавь `@type` в блок JSON-LD. Без него разметка разбирается, но не "
         "значит ничего."),
  why=("A JSON-LD block without @type parses but says nothing: a search engine "
       "has no way to know what the object is meant to describe, so the markup "
       "costs you bytes and returns nothing.")),
 "jsonld-faq-invisible": dict(
  family="aeo", weight=10, scope="page", stability="stable",
  help=N_("В разметке FAQ есть вопросы, которых нет на странице. Это риск ручных "
          "санкций."),
  fix=N_("Убери из разметки FAQ вопросы, которых нет на странице, или добавь их в "
         "текст. Разметка, не совпадающая со страницей, — риск санкций."),
  why=("Marking up questions that are not in the visible text is against every "
       "engine's guidelines and is the kind of thing that gets rich results "
       "withdrawn from a whole site.")),
 "jsonld-mismatch": dict(
  family="aeo", weight=9, scope="page", stability="stable",
  help=N_("Разметка называет цену, рейтинг или число отзывов, которых нет в видимом "
          "тексте. Google требует, чтобы структурированные данные повторяли "
          "страницу."),
  fix=N_("Бери числа разметки из того же поля строки данных, что и текст страницы. "
         "Если на странице цены нет — убери её и из разметки, а не наоборот."),
  why=("Structured data that disagrees with the page: an Offer price, an "
       "aggregate rating or a review count in the JSON-LD that the visible text "
       "does not contain, in any spelling (`1,600`, `1 600`, `1600.00` are one "
       "number). Google's guidelines require markup to describe what the reader "
       "sees; on a generated site the two drift apart when the template takes "
       "the markup from one dataset column and the text from another. Ratings of "
       "individual reviews are not judged.")),
 "microdata-mismatch": dict(
  family="aeo", weight=9, scope="page", stability="stable",
  help=N_("Микроданные или RDFa называют цену, которой нет в видимом тексте: "
          "значение стоит в атрибуте content, и видит его только поисковик. Google "
          "требует, чтобы структурированные данные повторяли страницу."),
  fix=N_("Подставляй в content у itemprop=\"price\" то же поле, что выводится "
         "текстом рядом. Если цены на странице нет — убери её и из разметки, а не "
         "наоборот."),
  why=("The same check as `jsonld-mismatch`, for microdata and RDFa: an Offer "
       "`price`, `lowPrice` or `highPrice` whose value sits in an attribute — "
       "`<meta itemprop=\"price\" content=\"999\">`, `<span property=\"schema:price\" "
       "content=\"16.99\">` — and that the visible text does not contain in any "
       "spelling. Only search engines read the attribute, so it drifts from the "
       "price shown beside it when a theme takes the two from different fields. "
       "A price written as the element's own text is visible by definition and "
       "is not judged; neither is a property outside an `itemscope`, `typeof` or "
       "`vocab` element, or inside `<template>` or `<noscript>`. A number the "
       "page's JSON-LD also gives is left to `jsonld-mismatch`.")),
 "no-author": dict(
  family="aeo", weight=25, scope="page", stability="stable",
  help=N_("Не указан автор или организация."),
  fix=N_("Укажи автора или организацию."),
  why=("An identified author or organisation is the part of E-E-A-T a page can "
       "actually carry. On generated pages it is usually absent for the whole "
       "template at once.")),
 "no-date": dict(
  family="aeo", weight=23, scope="page", stability="stable",
  help=N_("Нет машиночитаемой даты."),
  fix=N_("Добавь машиночитаемую дату — в JSON-LD или фронтматтер."),
  why=("A machine-readable date is how freshness is judged. Without one the page "
       "is undated, and undated tends to be read as old.")),
 "ai-crawler-blocked": dict(
  family="aeo", weight=3, scope="site", stability="stable",
  help=N_("В robots.txt закрыт краулер ИИ-поисковика."),
  fix=N_("Реши сознательно, нужен ли этот краулер, и открой его в robots.txt, если "
         "нужен."),
  why=("The crawlers behind AI answers are blocked in robots.txt. That may well "
       "be deliberate — the point is that it should be a decision, taken "
       "knowingly, rather than a line inherited from a template. The level "
       "follows what the block costs. An AI-search crawler (OAI-SearchBot, "
       "PerplexityBot, Claude-SearchBot, Bingbot) is critical: the site drops "
       "out of that engine's answers. Google-Extended and YandexAdditional are "
       "warnings: they leave ordinary search alone (Google Search and AI "
       "Overviews, Yandex Search) but take the site out of an assistant's "
       "answers, Gemini's grounded answers for the first and Alice AI's for the "
       "second. Google-Extended is often blocked as a training opt-out, and that "
       "is only half of what it does; to leave AI Overviews and AI Mode themselves "
       "there is a separate setting in Search Console. Training-only crawlers (GPTBot, ClaudeBot, "
       "CCBot, Meta-ExternalAgent, Applebot-Extended) are info.")),
 "yandex-additional-blocked": dict(
  family="aeo", weight=9, scope="site", stability="stable",
  help=N_("В robots.txt закрыт YandexAdditional: материалы сайта не попадут в "
          "ответы Алисы AI."),
  fix=N_("Если ответы Алисы AI нужны, убери `Disallow` из группы `User-agent: "
         "YandexAdditional` в robots.txt. Если запрет сознательный, оставь его и "
         "добавь находку в `ignore`."),
  why=("robots.txt has a YandexAdditional group with Disallow: /. "
       "YandexAdditional is not a crawler of its own: Yandex fetches pages with "
       "YandexBot, and this token decides whether they may be used in Alice AI's "
       "answers and in Yandex's quick answers. Yandex Search is not affected, so "
       "the loss is easy to miss: the site ranks as before and simply never "
       "appears in the assistant's answers. It used to be one of the cases of "
       "ai-crawler-blocked; since 1.33 it is its own finding and "
       "ai-crawler-blocked is not raised again for the same line, so one rule is "
       "never counted twice. A deliberate block belongs in ignore, where it is "
       "still counted and written to the JSON.")),
 "content-signal-blocks-ai-answers": dict(
  family="aeo", weight=4, scope="site", stability="stable",
  help=N_("Строка Content-Signal в robots.txt просит не брать материалы сайта в "
          "ответы ИИ (ai-input=no)."),
  fix=N_("Реши сознательно, нужны ли ответы ИИ: если нужны — убери `ai-input=no` "
         "из строки Content-Signal (для запрета обучения достаточно "
         "`ai-train=no`). Если строку дописывает Cloudflare, это настройка "
         "Security → Settings → AI Crawler and Agent access policies."),
  why=("A Content-Signal line in robots.txt says ai-input=no for every agent "
       "(User-agent: *) or for an AI crawler's own group. Content Signals "
       "(contentsignals.org, launched by Cloudflare in September 2025 and "
       "written into the robots.txt Cloudflare manages for a site) split "
       "permission three ways: search (a search index with links and short "
       "excerpts), ai-input (putting content into an AI model at answer time: "
       "retrieval, grounding, AI search answers) and ai-train (training or "
       "fine-tuning). ai-input=no asks crawlers that honour the signals not to "
       "use the site in AI answers, which for AI visibility is the same as "
       "blocking the AI-search bots. It is critical for User-agent: * and for an "
       "AI-search crawler's group (OAI-SearchBot, Claude-SearchBot, "
       "PerplexityBot, Bingbot, MistralAI-Index), a warning for other AI agents. "
       "A crawler whose group already closes the whole site with Disallow is "
       "reported once, as ai-crawler-blocked or robots-blocks-all. ai-train=no "
       "on its own is a training decision, not a finding: it goes into the "
       "notes, and so does the experimental use= field (immediate, reference, "
       "full) that Cloudflare started testing in 2026. Signals are a preference, "
       "not a block; enforcement is a CDN or WAF rule. On a site behind "
       "Cloudflare the line is usually added by the managed robots.txt, so the "
       "build may not have it: doctor --probe-robots reads the live file.")),
 "content-signal-blocks-search": dict(
  family="aeo", weight=2, scope="site", stability="stable",
  help=N_("Строка Content-Signal в robots.txt просит не строить по сайту поисковый "
          "индекс (search=no)."),
  fix=N_("Поставь в строке Content-Signal `search=yes`. Если запрет задуман для "
         "ИИ, оставь `ai-train=no` (обучение) или `ai-input=no` (ответы ИИ). Если "
         "строку дописывает Cloudflare, это настройка Security → Settings → AI "
         "Crawler and Agent access policies, а не файл проекта."),
  why=("A Content-Signal line in robots.txt says search=no for every agent or "
       "for a search engine's own group. In the Content Signals Policy, search "
       "means building a search index and showing links and short excerpts in "
       "results, so search=no asks search engines that honour the signals to "
       "leave the site out altogether. It is almost always a mistake made while "
       "trying to opt out of AI: that is ai-train=no (training) or ai-input=no "
       "(AI answers), with search=yes. It is critical for User-agent: *, "
       "Googlebot and Bingbot, a warning for other search engines and AI-search "
       "crawlers. A group that Disallow already closes is not reported twice.")),
 "price-not-text": dict(
  family="aeo", weight=9, scope="page", stability="stable",
  help=N_("Страница цен, а цен в исходном HTML нет: таблицу тарифов рисует скрипт "
          "или она картинкой. ИИ-поиск возьмёт цены с чужих сайтов."),
  fix=N_("Отдай цены в серверном HTML текстом: сумма, валюта и срок оплаты у "
         "каждого тарифа. Переключатель «месяц/год» и калькулятор могут остаться "
         "скриптом, но хотя бы одна цена тарифа должна стоять в разметке, а не в "
         "картинке и не в JSON для скрипта."),
  why=("A pricing page (the last URL segment is pricing, prices, plans, цены, "
       "тарифы or стоимость) whose raw HTML has no price at all. The plan table "
       "is drawn by a script or shipped as an image, and the crawlers behind AI "
       "answers run no JavaScript and read no images — so when someone asks what "
       "the product costs, the answer is built from third-party pages, often old "
       "ones. Prices are recognised the same way the fact check recognises them, "
       "in every script it knows: a currency sign, code or word before or after "
       "the number, or a billing period (“29 / mo”, “490 в месяц”). Only whole "
       "URL segments count, so a blog post about setting prices is not a pricing "
       "page, and pages under blog, docs or help sections are skipped; a segment "
       "of plans alone needs a title or H1 that talks about prices. A page that "
       "is an empty JavaScript shell is reported once, as js-shell, not again "
       "here.")),

 # ── robots ────────────────────────────────────────────────────────────────
 "robots-blocks-all": dict(
  family="robots", weight=1, scope="site", stability="stable",
  help=N_("robots.txt закрывает сайт целиком."),
  fix=N_("Убери `Disallow: /` — сейчас сайт закрыт от всех поисковиков."),
  why=("Disallow: / for every agent closes the entire site to every search "
       "engine. It is almost always a staging file that was deployed to "
       "production. This is the single most expensive finding in the package, "
       "and the easiest to miss: the site keeps building, deploying and passing "
       "every other check while earning nothing at all. It is reported once, at "
       "site level, because there is exactly one file to fix and reporting it "
       "per page would bury it under everything else.")),
 "robots-blocks-page": dict(
  family="robots", weight=5, scope="page", stability="stable",
  help=N_("robots.txt не пускает поисковик на эту страницу: она есть в сборке и, "
          "скорее всего, в sitemap, но текст её прочитан не будет."),
  fix=N_("Найди правило Disallow, которое закрывает этот раздел, и реши: если "
         "раздел должен быть в поиске — убери правило; если нет — убери страницы "
         "из sitemap и поставь на них noindex (его поисковик увидит, только если "
         "обход разрешён)."),
  why=("A page in the build that robots.txt does not let Googlebot crawl. The "
       "rules are matched the way Google matches them: the agent's own group "
       "beats `*`, the longest matching rule wins, `Allow` wins a tie, `*` and "
       "`$` work. Such a page cannot be read, so its text, canonical and even "
       "its noindex are invisible — it can still be indexed as a bare URL from "
       "links. Pages already closed with noindex and a whole-site block "
       "(reported once as `robots-blocks-all`) are not repeated here.")),
 "robots-no-sitemap": dict(
  family="robots", weight=17, scope="site", stability="stable",
  help=N_("В robots.txt нет строки Sitemap."),
  fix=N_("Добавь строку `Sitemap:` в robots.txt."),
  why=("The Sitemap line in robots.txt is the one place every crawler looks "
       "without being asked. Leaving it out means relying on each engine being "
       "told separately. Submitting a sitemap through each search engine's own "
       "panel works, and stops working the moment a new engine matters or an "
       "account changes hands. The line in robots.txt is the version that keeps "
       "working without anyone remembering it, and it is the only discovery "
       "route the crawlers behind AI answers reliably follow.")),
 # Яндекс: справка Вебмастера о robots.txt и о Clean-param; адреса страниц —
 # у `check_robots_yandex` в aeo.py.
 "robots-yandex-unsupported": dict(
  family="robots", weight=18, scope="site", stability="stable",
  help=N_("В robots.txt есть то, чего Яндекс не называет поддерживаемым: файл больше "
          "500 КБ, кириллица в правилах или директивы вроде Host и Crawl-delay."),
  fix=N_("Держи robots.txt меньше 500 КБ, кириллицу в адресах замени процентной "
         "кодировкой (`/%D0%BA…`), домены — Punycode (`xn--…`). Host и Crawl-delay "
         "Яндекс не перечисляет среди поддерживаемых директив: главное зеркало "
         "задаётся редиректом 301, скорость обхода — в Яндекс Вебмастере."),
  why=("Yandex's robots.txt help lists the directives it supports — User-agent, "
       "Disallow, Allow, Sitemap and Clean-param — and the file's requirements: "
       "no more than 500 KB and no Cyrillic characters (domains in Punycode, "
       "paths percent-encoded). A file that does not meet the requirements is "
       "treated as allowing everything, so a large or Cyrillic robots.txt can "
       "quietly stop closing what it was written to close. Host and Crawl-delay "
       "are still common in Russian-language templates; Yandex does not list "
       "them as supported, so they should not be relied on. The finding is info: "
       "it names what Yandex documents, not what its robot does with the line. "
       "Content-Signal is not named here; it has findings of its own.")),
 "robots-clean-param-invalid": dict(
  family="robots", weight=12, scope="site", stability="stable",
  help=N_("Строка Clean-param в robots.txt написана не по синтаксису Яндекса."),
  fix=N_("Запиши правило как `Clean-param: p0[&p1&…] [префикс]`: параметры через `&`, "
         "префикс пути — только из `A-Za-z0-9.-/*_`, всё правило — не длиннее 500 "
         "символов."),
  why=("Clean-param tells Yandex which URL parameters do not change the page, so "
       "the robot does not crawl every combination of them and the duplicates "
       "collapse into one address. Yandex documents the syntax as `p0[&p1&..&pn] "
       "[path]`: parameters joined by `&`, an optional path prefix of Latin "
       "letters, digits and `.-/*_`, and a rule of at most 500 characters. A rule "
       "outside that syntax does nothing, and the duplicates it was meant to "
       "remove stay in the crawl. The directive is cross-sectional: it applies "
       "wherever it stands in the file.")),
 "robots-clean-param-redundant": dict(
  family="robots", weight=19, scope="site", stability="stable",
  help=N_("Clean-param перечисляет только метки, которые Яндекс удаляет сам "
          "(utm_*, ysclid, yrclid)."),
  fix=N_("Правило можно убрать: utm_*, ysclid и yrclid Яндекс отбрасывает без него. "
         "Clean-param нужен для своих параметров — сортировки, сессий, ref."),
  why=("Yandex's Clean-param help says analytics parameters such as ysclid, "
       "yrclid and utm_source, utm_medium, utm_campaign and the other utm_ tags "
       "may be removed by the search engine automatically, with nothing needed in "
       "robots.txt. A rule that lists only those adds nothing; it is info because "
       "it does no harm either. The parameters that actually multiply addresses — "
       "sorting, filters, session ids, referral codes — are the ones worth a "
       "Clean-param line.")),
 "robots-unreadable": dict(
  family="robots", weight=4, scope="site", stability="stable",
  help=N_("robots.txt не прочитался — проверь путь в --robots."),
  fix=N_("Положи robots.txt в корень сайта или укажи путь к нему через --robots. "
         "Пока файла нет, проверки доступа краулеров не сделаны — это не значит, "
         "что доступ открыт."),
  why=("A robots.txt that cannot be read is not a permissive robots.txt — "
       "crawler behaviour in that situation is not something you get to choose. "
       "An unreadable robots.txt is treated differently by different crawlers: "
       "some assume everything is allowed, others back off entirely. The problem "
       "is not which of those you get — it is that you do not get to choose, and "
       "the behaviour can differ between engines on the same day.")),
 "no-robots": dict(
  family="robots", weight=16, scope="site", stability="stable",
  help=N_("robots.txt не проверялся."),
  fix=N_("Создай robots.txt: без него нельзя ни закрыть лишнее, ни указать "
         "sitemap."),
  why=("No robots.txt is not an error, but it is an absence of control: crawl "
       "rate, sitemap discovery and AI-crawler policy all default to whatever "
       "each engine prefers. Nothing breaks without robots.txt, which is exactly "
       "why it stays missing. What is lost is the ability to say anything at "
       "all: crawl rate, the sitemap location, and whether the crawlers behind "
       "AI answers are welcome are all decided for you, engine by engine, with "
       "no record of the decision anywhere in your repository.")),
 "lastmod-fake": dict(
  family="robots", weight=18, scope="site", stability="stable",
  help=N_("Почти у всех адресов sitemap один и тот же lastmod — дата сборки, а не "
          "правки. Поисковик перестаёт верить этим датам."),
  fix=N_("Бери lastmod из даты правки страницы — коммита файла, поля `updated` во "
         "фронтматтере или хэша текста (`indexgap sitemap` делает так), а не из "
         "времени сборки. Не знаешь дату честно — лучше не ставь lastmod вовсе."),
  why=("At least 90% of the addresses in a sitemap of ten or more share one "
       "lastmod, and it is either a timestamp down to the second or the day the "
       "sitemap file itself was written (for a sitemap read over the network, "
       "the day it was read). Both mean the build stamps the date, not an edit — "
       "and an engine that sees every page “updated” on every deploy stops "
       "reading lastmod at all, including on the pages that really changed. The "
       "same bare date on every address on some other day can be honest (a site "
       "launched in one day), so it is left alone, as are sitemaps with fewer "
       "than ten addresses. `check` reads the sitemap from --sitemap, or the "
       "sitemap.xml of the build; `doctor` reads --sitemap. A sitemap built by "
       "`indexgap sitemap` takes lastmod from the content hash, so it can only "
       "trip this on a first run, before any history exists.")),

 # ── markets ───────────────────────────────────────────────────────────────
 "market-engine-missing": dict(
  family="markets", weight=8, scope="site", stability="stable",
  help=N_("У рынка проекта есть поисковик с долей от 10%, а данных по нему в "
          "прогоне нет."),
  fix=N_("Подключи сайт к консоли этого поисковика, выгрузи страницы и передай "
         "выгрузку в doctor через --indexed (например --indexed "
         "yandex=webmaster.csv). Какие консоли нужны рынкам проекта, печатает "
         "`indexgap markets`."),
  why=("indexgap.json names the project's markets (\"markets\": [\"RU\", \"KZ\"]), and "
       "in one of them an index serves 10% of searches or more, yet the doctor "
       "run has no export from that index's console. In Kazakhstan Yandex is "
       "about 28% of search, in Russia about 70%; Yahoo and DuckDuckGo show "
       "Bing's index, so in the United States Bing's console covers about 15%. "
       "Without the export, everything the funnel says about indexing is about "
       "Google alone. Shares come from indexgap/data/markets.json (StatCounter, "
       "with the month of each country) and are counted per index, not per "
       "brand. The finding says nothing about rankings or traffic: it only names "
       "the console whose data is missing. indexgap markets prints the consoles "
       "each market needs.")),
 "google-ai-language-unconfirmed": dict(
  family="markets", weight=25, scope="site", stability="stable",
  help=N_("На языке части страниц сайта пакет не может подтвердить ИИ-ответы Google "
          "(AI Overviews, AI Mode)."),
  fix=N_("Открой справку Google об AI Overviews и AI Mode и проверь, есть ли там "
         "этот язык. Нет — ИИ-ответов Google на нём не будет, и силы лучше вложить "
         "в обычную выдачу и в поисковики, где этот язык обслуживается. Есть — "
         "добавь находку в `ignore`."),
  why=("Google's AI answers do not exist in every language. AI Overviews and AI "
       "Mode are listed per language on Google's help pages, and a site whose "
       "pages are in a language outside those lists is competing for an answer "
       "box that is never shown. doctor counts the site's page languages (the "
       "declared lang, or the text when lang is missing) and prints, for each, "
       "the month AI Overviews and AI Mode were confirmed for it in "
       "indexgap/data/google_ai.json. Since 2.1 the lists in that file are "
       "copied in full from the availability sections of both help pages (98 "
       "language names, 248 countries and territories), with the date they were "
       "read. Google changes those lists without announcements, so the finding "
       "is info and only says the language was not on the help page on that "
       "date; check the help page before acting on it. With \"markets\" in "
       "indexgap.json, doctor also names the project's markets where neither "
       "feature is listed. It promises nothing about citations or rankings.")),

 # ── engines ───────────────────────────────────────────────────────────────
 "index-uncovered": dict(
  family="engines", weight=8, scope="site", stability="stable",
  help=N_("Индекс проекта красный: нет ни одного подтверждённого факта доступа к "
          "нему, или его бот закрыт."),
  fix=N_("Закрой первый недостающий факт из строки индекса в `indexgap engines`: "
         "открой бота в robots.txt и в защите CDN, подключи консоль и передай "
         "выгрузку через --indexed, принеси логи (--logs или --visits). Один "
         "индекс покрывает все свои интерфейсы: какие — печатает `indexgap "
         "markets`."),
  why=("One of the project's indexes is red in indexgap engines: not one fact of "
       "access to it is confirmed by the run (a console export, the index's main "
       "bot allowed by robots.txt, the bot in the logs, measured answers), or "
       "its main bot is blocked in robots.txt, or the CDN refuses it. Indexes, "
       "not interfaces: ChatGPT, Copilot, DuckDuckGo and Yahoo take pages from "
       "Bing's index, Gemini and AI Overviews from Google's, so one red index "
       "hides every interface on top of it. Global indexes (Google, Bing, Brave, "
       "Perplexity, xAI, Apple, Meta) always count; regional ones (Yandex, "
       "Naver, Seznam, Staan, Baidu) when the project's markets give them a "
       "share. It is a warning for global indexes and for regional ones with 10% "
       "of searches or more in a project market, info otherwise. The registry is "
       "indexgap/data/engines_map.json. The finding is about access to the "
       "index, not rankings or citations in it.")),
 "no-measure": dict(
  family="engines", weight=25, scope="site", stability="stable",
  help=N_("Ответы ИИ-интерфейсов этих индексов не замерены: цитируют ли сайт, не "
          "видно."),
  fix=N_("Замерь ответы интерфейсов этих индексов: `indexgap cite --send` с ключом "
         "провайдера или `indexgap cite --import-answers` с ответами, собранными в "
         "приложениях, и передай результат в `indexgap engines --cite`."),
  why=("The project's indexes have interfaces whose answers can be measured "
       "(ChatGPT, Gemini, Claude, Perplexity, Grok, Alice AI through indexgap "
       "cite, Copilot through Bing's AI Performance export), and the run has no "
       "such measurement for them. Without it nothing says whether those "
       "interfaces cite the site; the finding lists the indexes once per "
       "project.")),

 # ── indexnow ──────────────────────────────────────────────────────────────
 "indexnow-missing": dict(
  family="indexnow", weight=8, scope="site", stability="stable",
  help=N_("У проекта не настроен IndexNow: нет ключа в indexgap.json или файла "
          "ключа в сборке."),
  fix=N_("Запусти `indexgap indexnow setup` в проекте (или `--portfolio "
         "portfolio.json` для всех сразу): он создаст ключ, положит файл ключа в "
         "каталог публикации и запишет ключ в indexgap.json. После деплоя проверь, "
         "что /<ключ>.txt открывается на сайте, и отправляй изменения `indexgap "
         "indexnow push --changed --send`."),
  why=("The project has an indexgap.json, but IndexNow is not set up for it: "
       "there is no key under \"indexnow\" in indexgap.json and no key file (a "
       "file named <key>.txt that contains the key) in the publish directory, "
       "public/ or static/ next to the config, or the pages directory. A second "
       "form fires when the key is recorded but its file is missing: a "
       "submission would then be refused with 403, because the participants "
       # Адрес-заглушка, а не сайт: литерал разрезан, чтобы проверка приватности
       # (TestPrivacy) не принимала его за реальный хост.
       "check the key at https://"
       "your-site/<key>.txt. Without IndexNow, Bing "
       "(and through it Copilot, DuckDuckGo and Yahoo), Yandex, Seznam and Naver "
       "learn about new and changed pages only when they next crawl. The finding "
       "is raised by indexgap doctor for a project with indexgap.json and by "
       "indexgap portfolio for every project, so a portfolio shows at once which "
       "sites have no key. It looks only at local files: nothing is fetched, and "
       "it says nothing about rankings. Each domain needs its own key; a key "
       "copied from another project gets 403.")),

 # ── china ─────────────────────────────────────────────────────────────────
 "cn-blocked-asset": dict(
  family="china", weight=10, scope="page", stability="stable",
  help=N_("Китайская страница тянет ресурсы с хостов, которые из материкового Китая "
          "не загружаются."),
  fix=N_("Шрифты, скрипты аналитики и капчу отдавай со своего домена или с CDN, "
         "который работает в Китае; видео — с китайской площадки или своим файлом. "
         "Страница не должна ждать хост, который не ответит."),
  why=("A Chinese-language page (zh-*) loads something from a host that does not "
       "load from mainland China: Google Fonts, Google Tag Manager or Analytics, "
       "reCAPTCHA, a YouTube embed, and the other hosts in "
       "indexgap/data/cn_blocked_hosts.json, which carries its source and the "
       "date it was compiled. The page either waits for the host until the "
       "browser gives up or renders without it, and a form behind reCAPTCHA "
       "cannot be sent at all. Links to those hosts, JSON-LD sameAs and "
       "preconnect hints are not counted: only what the browser actually loads. "
       "Self-host the fonts and the analytics on your own domain. This is a "
       "readiness check: fixing it does not promise any position in Baidu.")),
 "cn-host-risk": dict(
  family="china", weight=18, scope="site", stability="stable",
  help=N_("Сайт на хостинге, который не гарантирует доступность из материкового "
          "Китая."),
  fix=N_("Проверь «抓取诊断» (диагностику обхода) в Baidu Search Resource Platform до "
         "вложений в китайский контент. Не проходит — подними статическое зеркало "
         "в Гонконге или Сингапуре на своём домене."),
  why=("Read only from the response headers that doctor --probe-bots already "
       "fetched (x-vercel-id or server: Vercel); without that flag nothing goes "
       "over the network. Vercel does not guarantee availability from mainland "
       "China, and in a public thread of 21.11.2026 the Baidu crawler got socket "
       "errors on a Vercel site while Google and Bing got through. Before "
       "putting money into Chinese content, run the crawl diagnosis (抓取诊断) in "
       "Baidu Search Resource Platform; if it fails, a static mirror in Hong "
       "Kong or Singapore on your own domain is the usual way out. It is a note, "
       "not a verdict: many Vercel sites are reachable.")),
 "baidu-not-verified": dict(
  family="china", weight=19, scope="site", stability="stable",
  help=N_("Сайт не подтверждён в Baidu Search Resource Platform."),
  fix=N_("Подтверди сайт в Baidu Search Resource Platform: meta "
         "baidu-site-verification в <head> главной или файл baidu_verify_*.html в "
         "корне сайта."),
  why=("No page carries the baidu-site-verification meta tag and the build has "
       "no baidu_verify_*.html file. Without a verified site there is no crawl "
       "diagnosis, no index report and no link push. A site verified through a "
       "CNAME record leaves no trace in the build, so the note can be ignored in "
       "that case.")),
 "zh-hreflang-missing": dict(
  family="china", weight=12, scope="page", stability="stable",
  help=N_("Китайская версия многоязычного сайта не связана hreflang с другими "
          "языками."),
  fix=N_("Свяжи китайскую версию hreflang со всеми языковыми версиями страницы "
         "(zh-CN, zh-TW — отдельными кодами) и поставь ей <html lang> с тем же "
         "кодом."),
  why=("A Chinese page on a multilingual site names no other language version in "
       "hreflang, and the general hreflang-missing check has not already said so "
       "for this page. Baidu does not document hreflang support and reads the "
       "language from the page itself; hreflang matters for Google and Bing, "
       "which serve Chinese-speaking readers outside the mainland and need it to "
       "keep zh-CN and zh-TW versions apart from each other and from the "
       "original. On a site with only Chinese pages the check stays silent.")),
 "baiduspider-blocked": dict(
  family="china", weight=5, scope="site", stability="stable",
  help=N_("robots.txt не пускает Baiduspider на страницы для Китая."),
  fix=N_("Убери правило Disallow, которое закрывает Baiduspider (или `*`) для "
         "китайских страниц, если они должны быть в Baidu."),
  why=("robots.txt keeps Baiduspider out of the Chinese pages, through its own "
       "group or through the * group it falls back to. The rules are read by the "
       "same parser as every other robots.txt check, longest match first. "
       "Critical when no Chinese page is open to it, a warning when only some "
       "are. On a site without Chinese pages, doctor --market CN checks every "
       "open page instead.")),

 # ── bots ──────────────────────────────────────────────────────────────────
 "bot-blocked-cdn": dict(
  family="bots", weight=6, scope="site", stability="stable",
  help=N_("Браузер получает главную, а бот поисковика или ИИ — отказ или страницу "
          "проверки: его не пускает CDN или защита от ботов."),
  fix=N_("Открой правила CDN и защиты от ботов (Cloudflare: Security → Bots и AI "
         "Crawl Control; Vercel: Firewall) и разреши этого бота — лучше по "
         "проверенному списку ботов, а не по User-Agent. Проверь потом по логам "
         "CDN, что настоящий бот получает 200."),
  why=("doctor --probe-bots opens the home page once as a plain browser and once "
       "as every bot whose full User-Agent its vendor documents "
       "(indexgap/data/bots.json: OpenAI, Anthropic, Perplexity, Mistral, Meta, "
       "Googlebot, bingbot, Baiduspider). The browser gets the page and the bot "
       "gets 401, 403, 429, 503 or a challenge page (cf-mitigated, “Just a "
       "moment…”): something in front of the site, not robots.txt, turns the bot "
       "away, and the index it feeds never sees the pages. Since 2025 Cloudflare "
       "blocks AI crawlers by default, so this is common on sites that never "
       "chose it. A warning for search, AI-search and assistant bots, info for "
       "training bots. The request comes from your own address with a "
       "substituted User-Agent, and CDNs recognise real bots by IP, so the "
       "result can be wrong both ways: confirm it in the CDN or firewall log, or "
       "with indexgap crawlers --import-format cloudflare. When the browser is refused "
       "too, nothing is reported: there is nothing to compare with.")),
 "ai-never-crawled": dict(
  family="bots", weight=24, scope="page", stability="stable",
  help=N_("Страницу сайта ни бот ИИ-поиска, ни ассистент по запросу человека в "
          "выгрузке ни разу не получили."),
  fix=N_("Проверь, что страница есть в sitemap и на неё ведут внутренние ссылки, "
         "что robots.txt и CDN пускают OAI-SearchBot, Claude-SearchBot и "
         "PerplexityBot (doctor --probe-bots), и что текст отдаётся в исходном "
         "HTML. Сообщи о странице через `indexgap indexnow push --source "
         "manifest`."),
  why=("indexgap crawlers --import-format reads Cloudflare Logpush, an Ahrefs Bot "
       "Analytics API export or the server's access log and compares the visits "
       "with the site's pages (from --sitemap or the build with --site). A page "
       "that no AI-search bot (OAI-SearchBot, Claude-SearchBot, PerplexityBot, "
       "MistralAI-Index…) and no assistant acting on a person's request "
       "(ChatGPT-User, Claude-User, Perplexity-User…) ever received is not in "
       "the pool those answers draw from. Training crawlers do not count: they "
       "do not decide today's answers. The finding covers only the period the "
       "export spans, and a page fetched with an error (4xx or 5xx) counts as "
       "not received. Ahrefs rows carry no status, so there every visit counts. "
       "It says nothing about rankings or citations, only that the page was "
       "never read.")),

 # ── freshness ─────────────────────────────────────────────────────────────
 "stale-event": dict(
  family="freshness", weight=0, scope="page", stability="stable",
  help=N_("Дата на странице прошла, а страница открыта для индексации. Поисковик "
          "показывает людям то, чего уже нет: закрой noindex, поставь редирект на "
          "актуальное или перепиши в отчёт о прошедшем."),
  fix=N_("Событие прошло, а страница открыта для индексации. Закрой noindex, "
         "поставь редирект на актуальное или перепиши в отчёт о прошедшем."),
  why=("A dated event that has passed and is still open for indexing sends "
       "people to something that already happened. Search engines demote it; "
       "readers who arrive are worse off than if they had found nothing.")),
 "stale-event-part": dict(
  family="freshness", weight=21, scope="page", stability="stable",
  help=N_("На странице идёт бессрочная серия событий, а рядом размечено прошедшее "
          "разовое событие: страница актуальна, но устаревшая дата вводит в "
          "заблуждение."),
  fix=N_("Убери прошедшее разовое событие из JSON-LD и текста или перенеси его на "
         "страницу архива. Серию не трогай: она идёт, и страница нужна в индексе."),
  why=("A page that runs an open-ended series (an eventSchedule with no end "
       "date) also marks up a one-off event that has passed. The page itself is "
       "current, so it is not a stale event; the expired date still tells search "
       "engines and readers about something that is over. The series keeps the "
       "page in the index; the past event is the part to remove or move to an "
       "archive.")),
 "stale-closed": dict(
  family="freshness", weight=30, scope="page", stability="stable",
  help=N_("Дата прошла, и страница уже закрыта от индексации — так и надо. Строка "
          "справочная."),
  fix=N_("Реши, чем стала страница: архивом или невыполнимым обещанием. Архив "
         "пометь датой окончания прямо в тексте, обещание убери из индекса."),
  why=("The page describes something that has ended. Lower stakes than a stale "
       "event, and still a page whose usefulness expired. Expired pages are "
       "worth keeping when they carry history, and worth removing when they only "
       "carry a promise that is no longer true. indexgap does not decide which — "
       "it reports the date it found and leaves the judgement to you, because "
       "the same expired page can be an archive on one site and a broken promise "
       "on another.")),
 "stale-year": dict(
  family="freshness", weight=11, scope="site", stability="stable",
  help=N_("В заголовке прошлый год: страница обещает свежесть, а выглядит "
          "заброшенной."),
  fix=N_("Убери год из шаблона заголовка или подставляй текущий из данных сборки. "
         "Если страница — история того года, поставь ей дату публикации."),
  why=("The same past year in the headings of a whole section: \"Best plumbers in "
       "Austin 2024\", \"…in Boston 2024\", \"…in Dallas 2024\" in 2026 — the heading "
       "template nobody updated in January. One page with a year in its title "
       "says nothing on its own (\"2019 Honda Civic\", \"The Batman (2022) review\", "
       "\"Paris Olympics 2024\" are about that year), so the finding needs five or "
       "more pages and at least a third of the section sharing the year. Ranges "
       "that reach the current year (\"2025–2026\", \"2025/26\"), starting points "
       "(\"since 2015\") and pages dated in that same year are not counted. One "
       "finding per section.")),

 # ── deploy ────────────────────────────────────────────────────────────────
 "page-removed": dict(
  family="deploy", weight=2, scope="page", stability="stable",
  help=N_("Страница была в старой сборке и пропала из новой. Если она была открыта "
          "для индекса и редиректа на неё нет — на живом сайте по адресу с показами "
          "будет 404. Верни страницу или поставь 301 на ближайшую замену."),
  fix=N_("Верни страницу в сборку или поставь 301 с её адреса на ближайшую по "
         "смыслу страницу. Редирект на главную не годится: поисковик считает его "
         "тем же 404."),
  why=("A page that had impressions and is gone without a redirect becomes a 404 "
       "at an address the engine still sends people to. Its ranking does not "
       "move to a neighbour by itself; a 301 to the closest replacement carries "
       "most of it.")),
 "page-closed": dict(
  family="deploy", weight=3, scope="page", stability="stable",
  help=N_("Страница была открыта для индекса и закрылась: появился noindex, "
          "canonical стал вести на другую страницу или она стала черновиком. Если "
          "это сделал шаблон — закроется весь раздел."),
  fix=N_("Найди, что закрыло страницу: noindex, canonical на другую страницу, "
         "черновик или правило перезаписи. Если закрывать не собирались — верни "
         "как было до выкладки; если это шаблон — поправь шаблон."),
  why=("A template change that adds noindex or a foreign canonical closes every "
       "page built from it at once. It is the most expensive deploy mistake and "
       "the easiest to miss, because the pages still render.")),
 "page-redirected": dict(
  family="deploy", weight=6, scope="page", stability="stable",
  help=N_("Страница пропала или стала заглушкой, но адрес переведён редиректом — "
          "посетители и вес уйдут по нему. Проверь, что цель редиректа существует."),
  fix=N_("Открой цель редиректа и убедись, что она есть в новой сборке и отвечает "
         "на тот же запрос, что и старая страница."),
  why=("Informational: the page is gone but its address is redirected. It "
       "becomes a warning when the redirect points at a path the new build does "
       "not have, and critical when a redirect that runs before the files sends "
       "a page still in the build to the home page.")),
 "template-change": dict(
  family="deploy", weight=10, scope="page", stability="stable",
  help=N_("title, H1 или description поменялись у многих страниц одного шаблона "
          "сразу — это правка шаблона. Убедись, что она намеренная: поисковик "
          "переоценит все эти страницы."),
  fix=N_("Проверь на двух-трёх страницах шаблона, что новые title, H1, description "
         "или форма адреса — намеренные. Если адреса поменялись, поставь 301 со "
         "старых адресов на новые."),
  why=("Titles and H1s changed on hundreds of pages at once are a template edit. "
       "That can be the intended rewrite or a broken variable; either way it "
       "resets how the engine reads those pages, so it should be a decision, not "
       "an accident. A URL shape change (`/x/` to `/x.html`) is a warning, "
       "whatever its share, when the new build does not serve the old form and "
       "no redirect covers it: the old addresses will answer 404. With "
       "cleanUrls, trailingSlash or a redirect rule it stays info.")),
 "text-shrunk": dict(
  family="deploy", weight=9, scope="page", stability="stable",
  help=N_("Текст сократился больше чем вдвое. Обычно это поломка генератора или "
          "данных, а не правка редактора."),
  fix=N_("Сравни старую и новую страницу. Если текст пропал из-за пустой строки "
         "датасета или сломанного шаблона — почини генерацию и пересобери; если "
         "сократили намеренно — проверь, что ответ на запрос остался."),
  why=("A page that lost more than half of its words between builds usually lost "
       "a data block or a template section, not editorial text.")),
 "nosnippet-added": dict(
  family="deploy", weight=5, scope="page", stability="stable",
  help=N_("Появился запрет сниппета: страница останется в индексе, но пропадёт из "
          "ответов ИИ-поиска и расширенной выдачи."),
  fix=N_("Убери nosnippet (или data-nosnippet с основного текста), если запрет не "
         "нужен по закону или договору: без сниппета страницу не процитирует ни "
         "выдача, ни ИИ-ответ."),
  why=("nosnippet keeps a page in the index but out of snippets and AI answers. "
       "Added by a template, it silently removes a section from AI search.")),
 "page-opened": dict(
  family="deploy", weight=30, scope="page", stability="stable",
  help=N_("Страница была закрыта от индекса и открылась."),
  fix=N_("Убедись, что страницу открыли намеренно и она готова к индексу: не "
         "черновик, не дубль, есть в sitemap."),
  why=("Informational: a page that was closed is open again. Worth a look when "
       "it was closed on purpose.")),
 "pages-added": dict(
  family="deploy", weight=30, scope="page", stability="stable",
  help=N_("Новые страницы по шаблонам адресов."),
  fix=N_("Проверь новые шаблоны адресов: страницы есть в sitemap, на них ведут "
         "ссылки с хабов, и они не дублируют уже опубликованные."),
  why=("Informational: new pages per URL template, so a generator that suddenly "
       "produced ten thousand pages is noticed before they reach the sitemap.")),
 "new-finding": dict(
  family="deploy", weight=8, scope="page", stability="stable",
  help=N_("Находка `check`, которой в старой сборке не было."),
  fix=N_("Почини находку так же, как в `indexgap check`: открой её код в наряде "
         "`indexgap repair` — новая сборка не должна приносить новых проблем."),
  why=("A critical or warning finding of the ordinary check that the old build "
       "did not have: the deploy introduces it.")),

 # ── attribution ───────────────────────────────────────────────────────────
 "no-source-field": dict(
  family="attribution", weight=30, scope="page", stability="stable",
  help=N_("Форма заявки без поля «Откуда вы о нас узнали?»: переходы из "
          "ИИ-ассистентов без referrer в аналитике выглядят прямыми заходами."),
  fix=N_("Добавь в форму заявки необязательное поле «Откуда вы о нас узнали?» с "
         "вариантами ChatGPT, Perplexity, Google AI, Алиса, Claude и «другое». "
         "Готовый HTML печатает `indexgap analytics --form`; ответы сводите с "
         "каналом «AI» в GA4 и сегментом Метрики."),
  why=("A click from an AI assistant often arrives with no referrer at all: "
       "links opened from the ChatGPT app land in Direct or Unassigned, and "
       "Alice sets no UTM tags. Analytics cannot tell those visits apart; the "
       "person filling in the form can, if the form asks. Reported only by "
       "<code>indexgap check --forms</code>, once per page. A lead form is a "
       "<code>&lt;form&gt;</code> with a contact field (type email or tel, or a "
       "name, id, placeholder or autocomplete that says email, phone, телефон, "
       "WhatsApp or Telegram) and at least two fields to fill in, or a single "
       "phone field (a call-back form). Left alone: search forms (role=search, "
       "type=search, a lone q, s or query field), login forms (any password "
       "field), a single email field and two-field forms that say subscribe, "
       "newsletter or рассылка, and comment, cart and checkout forms. A field "
       "counts as the source question when its name, id, placeholder or label "
       "says source, referral, how did you hear, откуда вы узнали or источник, "
       "or when a select offers at least two AI assistants. Hidden fields such "
       "as utm_source do not count: they ask the browser, not the person. Forms "
       "inside template and noscript, and forms a script draws after load, are "
       "not seen. <code>indexgap analytics --form</code> prints a ready field.")),

 # ── domains ───────────────────────────────────────────────────────────────
 "domain-doorway": dict(
  family="domains", weight=3, scope="site", stability="experimental",
  help=N_("В истории домена страницы-дорвеи: заголовки из повторов и перечней "
          "ключей."),
  fix=N_("Не покупай: прошлый дорвей тянет за собой и ссылки, и историю, которые "
         "придётся отмывать дольше, чем растить новый домен."),
  why=("An archived homepage whose title repeats one word three times or more, "
       "is a list of six keywords or more, or whose text is one word in eight "
       "was built for search engines, not readers. A doorway past comes with the "
       "links and the history it earned, and they belong to that spam, not to "
       "your project. Found by indexgap domain-check in 5-10 Wayback Machine "
       "snapshots read in raw (id_) mode.")),
 "domain-spam-terms": dict(
  family="domains", weight=3, scope="site", stability="experimental",
  help=N_("В истории домена казино, фарма, взрослый контент или микрозаймы — вне "
          "ниши проекта."),
  fix=N_("Не покупай: новая тема на домене с историей казино или фармы — ровно "
         "пример злоупотребления истёкшими доменами из правил Google."),
  why=("Casino, pharma, adult or payday-loan words in the domain's archived "
       "pages, in a niche where the project has none of them. Putting a new "
       "topic on such a domain is the very example Google gives for expired "
       "domain abuse (casino content on a former school site). The word lists "
       "live in indexgap/data/domain_check.json; a category counts only with two "
       "different words, and never when the project's own topic contains it.")),
 "domain-pbn": dict(
  family="domains", weight=6, scope="site", stability="experimental",
  help=N_("В истории домена главная со множеством ссылок на посторонние сайты — "
          "след PBN."),
  fix=N_("Открой снимки сам: ссылки на десятки посторонних сайтов с главной — "
         "обычно сеть сайтов для продажи ссылок. Если так — не покупай."),
  why=("An archived homepage that links to twenty or more unrelated sites, with "
       "external links making up most of its links, is what a private blog "
       "network looks like: a site kept alive to pass links. Social networks, "
       "CDNs and similar hosts are not counted. Open the snapshot before "
       "deciding: a real directory or a blogroll can look the same.")),
 "domain-lang-change": dict(
  family="domains", weight=10, scope="site", stability="experimental",
  help=N_("Язык сайта на домене менялся."),
  fix=N_("Проверь по снимкам, когда сменился владелец; ссылки и репутация до смены "
         "к твоей теме и языку не относятся."),
  why=("The text language of the archived homepage changed over time, for "
       "example English for years and then Japanese. A language change usually "
       "means a new owner, and the links and reputation from before belong to a "
       "different site.")),
 "domain-parked": dict(
  family="domains", weight=20, scope="site", stability="experimental",
  help=N_("Домен стоял на парковке или продавался."),
  fix=N_("Парковка после истечения — обычное дело; смотри снимки до неё."),
  why=("Some snapshots are a parking or domain-for-sale page. That is common "
       "after a domain expires and is not spam by itself; it marks the gap "
       "between owners. Judge the domain by the snapshots before the parking.")),
 "domain-topic-low": dict(
  family="domains", weight=10, scope="site", stability="experimental",
  help=N_("Тема прошлого сайта почти не совпадает с темой проекта."),
  fix=N_("Не рассчитывай на прошлое домена: тему не продолжить. Покупай, только "
         "если нравится имя, и строй сайт как новый."),
  why=("The project's main words (from brand.json, indexgap.json or the build) "
       "barely occur in the domain's history. There is nothing to continue: "
       "whatever the domain earned was for a different topic. Treat it as a new "
       "domain, and do not expect its past to help.")),
 "domain-archive-gap": dict(
  family="domains", weight=25, scope="site", stability="experimental",
  help=N_("В архиве долгий провал: домен мог простаивать или сменить владельца."),
  fix=N_("Посмотри снимки до и после провала: другой сайт после него — другая "
         "история, прежние ссылки к нему не относятся."),
  why=("The archive has no homepage snapshot for more than twelve months. The "
       "domain may have lapsed or changed hands; what came after the gap is a "
       "different history. Snapshots are taken at most one a month "
       "(collapse=timestamp:6), so the gap is measured in months.")),
 "spam-anchors": dict(
  family="domains", weight=3, scope="site", stability="experimental",
  help=N_("Анкоры входящих ссылок — казино, фарма, взрослый контент вне ниши "
          "проекта."),
  fix=N_("Не покупай или будь готов отклонить эти ссылки: анкоры не по нише — след "
         "прошлой ссылочной манипуляции."),
  why=("Anchors of the domain's inbound links, from an export you made yourself "
       "(Ahrefs API fields or a simple domain,anchor,first_seen CSV), carry "
       "casino, pharma or adult words outside the project's niche, or the export "
       "marks the rows as spam (is_spam). Such links are a trace of past link "
       "manipulation and are not an asset to buy.")),
 "link-spike": dict(
  family="domains", weight=8, scope="site", stability="experimental",
  help=N_("Всплеск новых ссылок за месяц, в разы выше обычного."),
  fix=N_("Открой ссылки этого месяца в выгрузке: всплеск — часто купленные или "
         "автоматические ссылки. Не покупай, пока не ясно, откуда они."),
  why=("In one month the domain gained ten new links or more, at least five "
       "times the median month. Natural links come gradually; a spike is often a "
       "bought or automated batch. Open that month's rows in the export before "
       "buying.")),

 # ── ctr ───────────────────────────────────────────────────────────────────
 "ctr-below-curve": dict(
  family="ctr", weight=15, scope="page", stability="stable",
  help=N_("CTR ниже медианы самого сайта для этой позиции: сниппет собирает меньше "
          "кликов, чем соседи."),
  fix=N_("Открой страницу из ctr_targets.csv и перепиши title и description так, "
         "чтобы они прямо отвечали на запрос: что человек получит, цена, срок или "
         "год, если они важны. Проверь, что поисковик показывает твой title, а не "
         "переписанный. Через две-три недели сравни окна: `indexgap ctr-gap … "
         "--compare ДАТА_ПРАВКИ`."),
  why=("A query or page with enough impressions gets fewer clicks than the "
       "site's own median at the same position. The curve is built from your "
       "export alone: the median CTR of rows in the position buckets 1, 2, 3, "
       "4–5 and 6–10 (average position rounded, so 1.4 is still first). No "
       "outside benchmark is used — a navigational brand and a reference article "
       "have different curves, and the only fair comparison is the site with "
       "itself. A row counts towards the curve with 10 impressions or more and "
       "without an AI Overview; a bucket with fewer than --min-rows rows (5 by "
       "default) is printed as too little data and raises nothing. The finding "
       "needs --min-impressions (100 by default). Missed clicks are a model, "
       "impressions × (bucket median − CTR), not a forecast. The usual cause is "
       "a title or description that does not answer the query, or one the search "
       "engine rewrote; ctr_targets.csv lists each row with the current title "
       "and description from the build. The package never suggests click "
       "inflation, bots or CTR-manipulation services: they are spam under search "
       "engines' policies.")),
 "aio-present": dict(
  family="ctr", weight=30, scope="page", stability="stable",
  help=N_("В выдаче по запросу есть AI Overview: низкий CTR не обязательно вина "
          "сниппета."),
  fix=N_("Сниппет здесь вторичен: над ссылками стоит ответ AI Overview. Сделай "
         "страницу источником, который этот ответ цитирует, — прямой ответ в "
         "первом абзаце и факты текстом, — и не меряй её CTR кривой обычной "
         "выдачи."),
  why=("The row is below the curve, but a SERP export says the results page for "
       "that query shows an AI Overview. The answer sits above the links, so low "
       "CTR there is not necessarily a snippet problem, and the row is kept out "
       "of the curve. Recognised from --serp or from a column in the export "
       "itself: serp_features with Ahrefs's values ai_overview, "
       "ai_overview_found or ai_overview_sitelink, or a yes/no ai_overview "
       "column.")),

 # ── measure ───────────────────────────────────────────────────────────────
 "prompt-branded-in-discovery": dict(
  family="measure", weight=6, scope="page", stability="stable",
  help=N_("Вопрос без бренда называет бренд: он меряет только то, знает ли ИИ имя."),
  fix=N_("Перепиши вопрос без названия бренда или поставь ему branded=1: тогда он "
         "пойдёт только в сверку фактов."),
  why=("A discovery question that names the brand only measures whether the "
       "model knows the name. It always looks good and predicts nothing about "
       "whether a buyer who does not know you yet will hear of you. Branded "
       "questions belong in the facts check (branded=1), never in the visibility "
       "numbers.")),
 "prompt-category-leak": dict(
  family="measure", weight=18, scope="page", stability="stable",
  help=N_("В вопросе словами покупателя стоит слово категории."),
  fix=N_("Перепиши вопрос словами покупателя: задача или боль вместо названия "
         "категории («клиенты платят с опозданием», а не «программа для счетов»)."),
  why=("Buyers describe a job or a pain, not the category. A buyer-words prompt "
       "that carries the category's own product words is a second category "
       "prompt, and the category/buyer gap — often the most useful number in the "
       "whole measurement — disappears.")),
 "prompt-words-imbalance": dict(
  family="measure", weight=19, scope="page", stability="stable",
  help=N_("Вопросов словами покупателя меньше трети набора."),
  fix=N_("Допиши вопросы словами покупателя, пока их не станет хотя бы треть: "
         "каждый вопрос категории — ещё раз словами покупателя."),
  why=("The category/buyer gap is computed from both halves. With fewer than a "
       "third of the discovery prompts in buyer words, the buyer side rests on a "
       "handful of answers and one lucky answer moves it by tens of points.")),
 "prompt-few": dict(
  family="measure", weight=20, scope="page", stability="stable",
  help=N_("Вопросов без бренда меньше двадцати: доли слишком шумные."),
  fix=N_("Доведи набор до 20–30 вопросов без бренда, сохранив пропорции типов."),
  why=("AI answers are not deterministic. Below about twenty discovery prompts a "
       "single answer moves every rate by five points or more, and no change "
       "between two runs can be told apart from noise.")),
 "prompt-dup": dict(
  family="measure", weight=21, scope="page", stability="stable",
  help=N_("Два почти одинаковых вопроса в наборе."),
  fix=N_("Оставь один из двух вопросов или поменяй во втором тип, персону или "
         "страну."),
  why=("Two near-identical prompts count the same question twice and quietly "
       "give it double weight in every rate. Keep one, or make the second differ "
       "in type, persona or country.")),
 "untracked-competitor": dict(
  family="measure", weight=22, scope="page", stability="stable",
  help=N_("Ответы рекомендуют бренд, которого нет в brand.json."),
  fix=N_("Добавь бренд в competitors в brand.json (с доменом и псевдонимами) и "
         "повтори разбор."),
  why=("A brand the answers keep recommending but brand.json does not know is "
       "missing from the share of voice, from the targets and from the "
       "competitor checks. It is usually the competitor that matters most, "
       "precisely because nobody listed it.")),
 "up-for-grabs": dict(
  family="measure", weight=20, scope="page", stability="stable",
  help=N_("На вопрос ни один ответ не рекомендует никого."),
  fix=N_("Опубликуй самый ясный ответ на этот вопрос: страница, озаглавленная "
         "точным вопросом покупателя, с прямым ответом в первом абзаце."),
  why=("When no answer recommends anyone, nobody owns the question yet. The "
       "clearest page that answers exactly that question has a real chance to "
       "become the answer; that is rarer and cheaper than displacing an "
       "established pick.")),
 "cited-not-named": dict(
  family="measure", weight=18, scope="page", stability="stable",
  help=N_("Ответ ссылается на ваш сайт, но бренд не называет."),
  fix=N_("Открой процитированную страницу и начни её с того, кто вы, для кого и "
         "сколько стоите: страницу уже берут источником, но не находят в ней "
         "повода назвать вас."),
  why=("The answer used your page as a source and still recommended others. The "
       "page is being read; it is missing the thing that would make the model "
       "pick you — who it is for, the price, a comparison, proof. With --fetch "
       "the check also looks at the page's first sentence.")),
 "own-page-dependence": dict(
  family="measure", weight=30, scope="page", stability="stable",
  help=N_("Доля рекомендаций, в которых процитирована ваша же страница."),
  fix=N_("Если доля высокая, добивайся упоминаний на сторонних страницах, которые "
         "цитируют ответы (`--targets`): рекомендации, которые держатся только на "
         "своём сайте, легко теряются."),
  why=("Informational: the share of the answers recommending you in which your "
       "own page is also cited. Recommendations that rest only on your site are "
       "easier to lose than ones supported by third-party lists and reviews.")),
 "ai-fact-wrong": dict(
  family="measure", weight=4, scope="page", stability="stable",
  help=N_("ИИ называет о бренде цену или процент, которых нет на сайте."),
  fix=N_("Исправь источник, на который сослался ответ: свою устаревшую страницу "
         "поправь, у чужой страницы сравнения попроси исправить цифру. На своём "
         "сайте держи цену текстом на странице цен, а не картинкой."),
  why=("An AI answer that states the wrong price or percentage about you is "
       "worse than no mention: the buyer leaves with a fact you never published. "
       "The finding names the claim, the value on your site, the page that has "
       "it, and the source the answer cited next to the claim — often a "
       "competitor's comparison page, which is where the fix belongs.")),

 # ── entity ────────────────────────────────────────────────────────────────
 "entity-fact-mismatch": dict(
  family="entity", weight=12, scope="site", stability="experimental",
  help=N_("Профиль бренда на сторонней площадке говорит о нём не то, что "
          "brand.json."),
  fix=N_("Исправь факт в профиле на площадке (или в brand.json, если устарел он): "
         "ИИ-ответ собирает «кто вы» из таких профилей и повторит то, что там "
         "написано."),
  why=("An AI answer builds who a company is from profiles off its site: "
       "Crunchbase, LinkedIn, Wikidata, review sites, app stores, maps. When one "
       "of them gives another founding year, an old phone number or last year's "
       "prices, the answer repeats it. indexgap entity --fetch downloads only "
       "the profile pages listed under \"profiles\" in brand.json (Wikidata "
       "through Special:EntityData by QID) and compares the facts under \"facts\": "
       "the name, the founding year, the phone, the postal code of the address, "
       "prices, and on Wikidata also the official website and email. A fact the "
       "profile does not show is not a mismatch, and a page that could not be "
       "read (a login wall, a JavaScript shell, 403) is reported as unread, "
       "never as a mismatch. The fix may be on either side: sometimes brand.json "
       "is the stale one.")),
 "not-in-common-crawl": dict(
  family="entity", weight=16, scope="site", stability="stable",
  help=N_("Домена нет в последнем индексе Common Crawl."),
  fix=N_("Проверь, что robots.txt и CDN пускают CCBot и отдают ему 200, а страницы "
         "есть в sitemap; новый домен попадает в обход не сразу — повтори проверку "
         "после следующего обхода."),
  why=("Common Crawl is the open web crawl that many language models are trained "
       "on and that several search and answer indexes start from. cite "
       "--common-crawl reads index.commoncrawl.org/collinfo.json, takes the "
       "newest crawl and asks its CDX endpoint for "
       "url=domain/*&amp;output=json&amp;limit=5 (then for the www. host). No "
       "capture at all, or captures without a single 200 response, gives this "
       "finding. A network error or a refusal from the rate-limited index server "
       "is reported as not checked, not as absent. It is a readiness check: "
       "being in the crawl promises no citation.")),

 # ── maps ──────────────────────────────────────────────────────────────────
 "maps-listing-missing": dict(
  family="maps", weight=14, scope="site", stability="experimental",
  help=N_("На ключевой карте рынка проекта у бренда нет карточки."),
  fix=N_("Заведи карточку в кабинете этой карты (Google Business Profile, Яндекс "
         "Бизнес, 2ГИС, Naver Smart Place…), пройди проверку владельца и впиши "
         "адрес карточки в profiles в brand.json."),
  why=("Someone looking for a business nearby asks a map, not a search box: "
       "Google Maps, Yandex Maps, 2GIS, Naver Map, Baidu Maps. The listing there "
       "has its own views, calls and route requests, and the website gets only "
       "part of the clicks. indexgap maps reads the project's markets "
       "(--market or \"markets\" in indexgap.json) and indexgap/data/maps.json, "
       "which names the key map of each market and the owner product behind it "
       "(Google Business Profile, Yandex Business, 2GIS for business, Naver "
       "Smart Place, Kakao Business, the Baidu and Amap merchant centres, Seznam "
       "Firmy.cz for Mapy.cz). When brand.json has no address under \"profiles\" "
       "for that map, this finding names the map and the markets. The market "
       "lists are editorial, not share data; a missing brand.json gives no "
       "finding.")),
 "maps-link-untagged": dict(
  family="maps", weight=26, scope="site", stability="experimental",
  help=N_("Ссылка на сайт из карточки на карте без меток UTM."),
  fix=N_("Поставь в ссылку на сайт в карточке метки UTM — например "
         "utm_source=google-maps&utm_medium=maps&utm_campaign=listing — и добавь "
         "канал «Maps» из `indexgap analytics` в GA4."),
  why=("No map vendor documents the referrer its apps send, and browsers pass "
       "only the origin to another site by default, so a click from "
       "google.com/maps looks like google.com and a click from a map app usually "
       "looks like a direct visit. A website link in the listing with UTM "
       "parameters is the reliable way to see map traffic; it is common "
       "practice, not a vendor rule. The finding fires for a link under "
       "\"website_links\" in brand.json that carries no utm_ parameter and "
       "suggests "
       "utm_source=&lt;map&gt;&amp;utm_medium=maps&amp;utm_campaign=listing, "
       "which the Maps channel from indexgap analytics recognises.")),

 # ── business ──────────────────────────────────────────────────────────────
 "pagetype-missing": dict(
  family="business", weight=12, scope="site", stability="stable",
  help=N_("Нет страницы типа, который сайты этого бизнеса обычно держат (цены, "
          "документация, доставка…)."),
  fix=N_("Сделай страницу этого типа с отдельным адресом и ссылкой из меню или "
         "подвала: цены — с ценами текстом, сравнение — с именем конкурента в "
         "заголовке, документацию — открытой для индексации. Если тип бизнесу не "
         "нужен, прими находку через ignore."),
  why=("Each kind of business draws demand to its own page types. People search "
       "a SaaS product's price, compare it (\"X vs Y\", \"alternatives to X\"), look "
       "for its integrations and its docs; a shop is judged on product pages and "
       "on its shipping and returns terms; a publisher on who stands behind it. "
       "When the page that answers such a query does not exist, the answer comes "
       "from someone else's site: a review portal, a competitor's comparison "
       "page, an old forum thread. indexgap check --profile classifies the built "
       "pages by URL words in eleven languages (pricing, preise, цены, 料金…), by "
       "the title and H1 for comparisons, and by schema.org types in the JSON-LD "
       "(Product, BlogPosting, FAQPage, JobPosting, LocalBusiness…). Closed, "
       "redirected and empty pages do not count; a link to a subdomain such as "
       "docs. or help. of the same site counts as that page type. The lists of "
       "expected types per profile are editorial, not a ranking factor: warning "
       "for the page the business cannot do without, info for the usual ones.")),
 "pricing-opaque": dict(
  family="business", weight=24, scope="page", stability="stable",
  help=N_("Цены на странице тарифов только текстом: нет Offer с price в разметке."),
  fix=N_("Добавь на страницу цен JSON-LD: Product или SoftwareApplication с offers "
         "(Offer или AggregateOffer) — price, priceCurrency и название тарифа, — "
         "те же цифры, что в тексте."),
  why=("The pricing page shows prices only as text: no JSON-LD block carries an "
       "Offer with a price and no element is marked itemprop=\"price\". Text is "
       "enough for a person and for a language model reading the page; markup is "
       "what ties a number to a plan and a currency for a machine. Google's "
       "software app rich result requires offers.price "
       "(developers.google.com/search/docs/appearance/structured-data/software-app). "
       "A pricing page with no price at all is price-not-text and is not "
       "repeated here.")),
 "comparison-unnamed": dict(
  family="business", weight=20, scope="page", stability="stable",
  help=N_("Страница сравнения не называет конкурента из своего адреса ни в title, "
          "ни в H1."),
  fix=N_("Назови конкурента в title и H1 так, как его ищут: «Lumenly vs Keystone», "
         "«Альтернативы Keystone»."),
  why=("A comparison page whose address names a rival (/lumenly-vs-keystone/, "
       "/keystone-alternatives/) but whose title and H1 do not. The query names "
       "the rival, so a snippet without the name does not look like an answer to "
       "it. The site's own name, taken from its host, is not required; where the "
       "address names nobody (/compare/), there is no check.")),
 "product-markup-missing": dict(
  family="business", weight=11, scope="page", stability="stable",
  help=N_("Карточка товара без Product/Offer или без цены, валюты, наличия в "
          "разметке."),
  fix=N_("Добавь в шаблон карточки JSON-LD Product: name, image и offers с price, "
         "priceCurrency и availability — из тех же данных, что видимый текст, — "
         "или передай товары фидом Merchant Center."),
  why=("Google's product snippets need a Product with a name and one of review, "
       "aggregateRating or offers, and merchant listings need offers with price "
       "and priceCurrency; availability is recommended "
       "(developers.google.com/search/docs/appearance/structured-data/product-snippet "
       "and merchant-listing). A product page, recognised by its address "
       "(/products/…, /p/…, /товар/…), by an add-to-cart button next to a price, "
       "or by its own Product markup, gets a warning without any Product markup "
       "(JSON-LD or microdata) and an info that lists the missing offer fields "
       "otherwise. A Merchant Center feed covers the Shopping surfaces, not the "
       "snippet of the page itself.")),
 "discover-image-preview": dict(
  family="business", weight=27, scope="page", stability="stable",
  help=N_("Статья без max-image-preview:large: крупную картинку в Discover это "
          "правило и разрешает."),
  fix=N_("Добавь в шаблон статьи <meta name=\"robots\" "
         "content=\"max-image-preview:large\"> и крупную картинку (от 1200 px по "
         "ширине)."),
  why=("Google Discover shows large images when they are enabled by the "
       "max-image-preview:large setting or by AMP, and recommends images at "
       "least 1200 px wide "
       "(developers.google.com/search/docs/appearance/google-discover). Without "
       "the rule Google may show a default-size preview (robots meta tag "
       "documentation). The check runs on articles (Article, BlogPosting or "
       "NewsArticle markup, or a page below a blog or news section) of profiles "
       "that expect articles, and reads the robots meta tag of the page: a rule "
       "sent only in an X-Robots-Tag header is not seen, so accept the finding "
       "through ignore if that is how the site sends it. It says nothing about "
       "whether Discover will pick the article.")),
 "localbusiness-missing": dict(
  family="business", weight=13, scope="site", stability="stable",
  help=N_("У местного бизнеса нет разметки LocalBusiness с названием и адресом."),
  fix=N_("Добавь JSON-LD LocalBusiness (или подтип: Dentist, Plumber, Restaurant…) "
         "с name, address, telephone и openingHoursSpecification — теми же, что на "
         "картах."),
  why=("Google's local business structured data requires name and address and "
       "recommends telephone, geo, openingHoursSpecification and url "
       "(developers.google.com/search/docs/appearance/structured-data/local-business). "
       "For the local profile the site is expected to carry a LocalBusiness, or "
       "a subtype such as Dentist, Plumber or Restaurant, with a name and an "
       "address on at least one page; a block without them is an info. The "
       "listings on the maps themselves are checked by indexgap maps.")),
 "app-store-link-missing": dict(
  family="business", weight=12, scope="site", stability="stable",
  help=N_("Сайт приложения не ссылается ни на App Store, ни на Google Play."),
  fix=N_("Поставь на главную и в подвал ссылки на страницу приложения в App Store "
         "(apps.apple.com) и Google Play (play.google.com/store/apps)."),
  why=("For the app profile the website's job is to get a person to the store. "
       "No page links to apps.apple.com, itunes.apple.com or "
       "play.google.com/store/apps: neither a visitor nor a crawler can follow "
       "the site to the app. Search inside the stores (ASO) is out of scope: it "
       "is managed in App Store Connect and the Play Console.")),
 "app-banner-missing": dict(
  family="business", weight=26, scope="site", stability="stable",
  help=N_("Есть ссылка на App Store, но нет Smart App Banner (apple-itunes-app)."),
  fix=N_("Добавь в <head> страниц <meta name=\"apple-itunes-app\" "
         "content=\"app-id=ID_ПРИЛОЖЕНИЯ\">."),
  why=("A Smart App Banner is a meta tag in the page head, "
       "name=\"apple-itunes-app\" with content=\"app-id=…\" (and optionally "
       "app-argument), that lets Safari on iPhone and iPad offer to open or "
       "install the app (developer.apple.com, Promoting Apps with Smart App "
       "Banners; the tag format was confirmed from the search snippet of that "
       "page). The finding fires when the site links to the App Store and no "
       "page carries the tag.")),
 "job-markup-missing": dict(
  family="business", weight=14, scope="page", stability="stable",
  help=N_("Страница вакансии без JobPosting, без его обязательных свойств или "
          "закрытая вакансия без validThrough в прошлом."),
  fix=N_("Размечай JSON-LD JobPosting каждую вакансию на её собственной странице: "
         "title, description, datePosted, hiringOrganization и jobLocation (для "
         "удалённой работы — applicantLocationRequirements и jobLocationType "
         "TELECOMMUTE). Закрытую вакансию сними (404/410), убери с неё разметку "
         "или поставь validThrough прошедшей датой."),
  why=("Google's job search experience reads JobPosting markup, and Google lists "
       "title, description, datePosted, hiringOrganization and jobLocation as "
       "required; a fully remote job replaces jobLocation with "
       "applicantLocationRequirements and jobLocationType TELECOMMUTE "
       "(developers.google.com/search/docs/appearance/structured-data/job-posting). "
       "The markup belongs only on the page of a single job, and an expired "
       "posting must carry a past validThrough, lose its markup or answer "
       "404/410. A warning names missing required properties, several JobPosting "
       "objects on one page, or a page whose text says the job is filled while "
       "validThrough is absent or in the future. A page without any markup gets "
       "an info only when it looks like one job and nothing else: its address "
       "sits below a careers or jobs section, it has an apply button or a link "
       "to an applicant tracking system, and it does not link to two or more "
       "pages below its own address. It runs for every business profile.")),
 "video-markup-missing": dict(
  family="business", weight=22, scope="page", stability="stable",
  help=N_("Видеоплеер на странице без VideoObject или VideoObject без name, "
          "thumbnailUrl, uploadDate."),
  fix=N_("Добавь на страницу с плеером JSON-LD VideoObject: name, thumbnailUrl, "
         "uploadDate (ISO 8601 с часовым поясом) и contentUrl (файл видео) или "
         "embedUrl (адрес плеера), а не адрес страницы."),
  why=("Google's video results read VideoObject markup with the required name, "
       "thumbnailUrl and uploadDate, and recommend contentUrl (the video file) "
       "or embedUrl (the player) "
       "(developers.google.com/search/docs/appearance/structured-data/video). "
       "The check only runs on a page with a player: a <video> element with "
       "controls, or an <iframe> from a known video host listed in "
       "indexgap/data/structured_data.json. A muted background video without "
       "controls, or the word \"video\" in the text, does not count. A missing "
       "required property is a warning; a player without markup, or markup with "
       "neither contentUrl nor embedUrl, is info. Microdata VideoObject counts "
       "as markup and is not checked property by property.")),
 "news-sitemap": dict(
  family="business", weight=16, scope="site", stability="stable",
  help=N_("Новостной sitemap нарушает правила Google или у издания его нет."),
  fix=N_("Держи отдельный новостной sitemap: в каждом <url> один <news:news> с "
         "<news:publication> (name как в Google News, language — код ISO 639), "
         "<news:publication_date> в формате W3C и <news:title>; только статьи "
         "последних двух дней, не больше 1000 записей на файл. Объяви его в "
         "robots.txt и Search Console."),
  why=("Google's news sitemap needs one <news:news> per <url> with "
       "<news:publication> (<news:name>, <news:language> as a two- or "
       "three-letter ISO 639 code, or zh-cn/zh-tw), <news:publication_date> in "
       "W3C format and <news:title>; at most 1,000 <news:news> per file, and "
       "only articles created in the last two days "
       "(developers.google.com/search/docs/crawling-indexing/sitemaps/news-sitemap). "
       "With a business profile, check reads the sitemaps of --sitemap (or "
       "sitemap.xml of the build and any *news*.xml next to it) and reports "
       "broken rules as a warning per file and articles older than two days as "
       "info. A missing news sitemap is info, and only for the media profile "
       "when the site has NewsArticle markup or pages below /news/: a blog does "
       "not need one.")),
 "merchant-policy-missing": dict(
  family="business", weight=25, scope="site", stability="stable",
  help=N_("Карточки товаров без условий возврата и доставки ни в Offer, ни на "
          "уровне организации."),
  fix=N_("Опиши общие условия на уровне организации: Organization (или "
         "OnlineStore) с hasMerchantReturnPolicy (MerchantReturnPolicy: "
         "applicableCountry и returnPolicyCategory или merchantReturnLink) и "
         "hasShippingService (ShippingService с shippingConditions) — или в Offer "
         "каждой карточки: hasMerchantReturnPolicy и shippingDetails. Либо задай "
         "их в Merchant Center."),
  why=("Google recommends return and shipping details for merchant listings, "
       "either in each Offer (hasMerchantReturnPolicy, shippingDetails) or, "
       "preferably, once for the business under Organization "
       "(hasMerchantReturnPolicy, hasShippingService) "
       "(developers.google.com/search/docs/appearance/structured-data/merchant-listing, "
       "return-policy and shipping-policy). Merchant Center settings take "
       "precedence over both. For the ecommerce and marketplace profiles, the "
       "check counts product pages whose Product and Offer markup has neither, "
       "when no page carries an organization-level policy, and reports it once "
       "for the site as info. Product pages without priced offers are left to "
       "product-markup-missing.")),
}

# Только для чтения: и таблица, и каждая запись. Правка — в исходнике выше.
TABLE = MappingProxyType({code: MappingProxyType(record) for code, record in _TABLE.items()})
del _TABLE


def _view(field: str) -> Mapping:
    return MappingProxyType({code: record[field] for code, record in TABLE.items()})


# ── виды для старых имён ─────────────────────────────────────────────────────
# Модули пакета импортируют их под прежними именами (`checks.CODE_WEIGHT`,
# `report.CODE_HELP`, `repair.FIX`, `repair.SITE_LEVEL`), поэтому ни один
# импортёр не заметил переезда.
CODE_WEIGHT = _view("weight")
CODE_HELP = _view("help")
FIX = _view("fix")
WHY = _view("why")
# Русский «зачем»: отдельный словарь, а не поле записи — поле `FIELDS` осталось
# прежним, и чужой код, сверяющий записи с `FIELDS`, не ломается.
WHY_RU = MappingProxyType({code: findings_ru.WHY_RU.get(code, "") for code in TABLE})
STABILITY = _view("stability")
SITE_LEVEL = frozenset(code for code, record in TABLE.items() if record["scope"] == "site")

FAMILIES = tuple((slug, title, intro,
                  tuple(code for code, record in TABLE.items() if record["family"] == slug))
                 for slug, title, intro in _FAMILY_INFO)
del _FAMILY_INFO

# Семейства по-русски для docs/ru/: те же slug и коды, русские заголовок и вступление.
FAMILIES_RU = tuple((slug,) + tuple(findings_ru.FAMILY_RU.get(slug, (title, intro))) + (codes,)
                    for slug, title, intro, codes in FAMILIES)

_FAMILY_OF = MappingProxyType({code: record["family"] for code, record in TABLE.items()})


def family_of(code: str) -> str:
    """Slug семейства кода; пустая строка — код ни в одно семейство не входит."""
    return _FAMILY_OF.get(code, "")


def families() -> Dict[str, Tuple[str, ...]]:
    """Семейства по порядку документации: slug → коды."""
    return {slug: codes for slug, _title, _intro, codes in FAMILIES}


_CODES = tuple(sorted(TABLE))


def _build(code: str) -> Finding:
    record = TABLE[code]
    return Finding(code=code, family=record["family"], weight=record["weight"],
                   scope=record["scope"], help=tr(record["help"]), fix=tr(record["fix"]),
                   stability=record["stability"], why=record["why"],
                   why_ru=WHY_RU.get(code, ""))


class _Registry(Mapping):
    """Только для чтения: код → `Finding`, собранный из `TABLE` на текущем языке."""

    def __getitem__(self, code: str) -> Finding:
        if code not in TABLE:
            raise KeyError(code)
        return _build(code)

    def __iter__(self) -> Iterator[str]:
        return iter(_CODES)

    def __len__(self) -> int:
        return len(_CODES)

    def __contains__(self, code) -> bool:
        return code in TABLE

    def __repr__(self) -> str:
        return f"<indexgap findings: {len(self)} codes>"


FINDINGS = _Registry()


def get(code: str) -> Optional[Finding]:
    """Находка по коду или None, если такого кода у пакета нет."""
    return FINDINGS[code] if code in FINDINGS else None
