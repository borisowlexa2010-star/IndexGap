# -*- coding: utf-8 -*-
"""
Единый реестр поисковых индексов и ИИ-продуктов: один канонический id на продукт.

Один и тот же продукт пакет называл по-разному в разных файлах: Claude — это
`claude` у `cite` и в папках ответов, `anthropic` в integrations.json и в
bots.json; 360 Search — `so360` в engines_map.json и `haosou` в markets.json;
Алиса AI — `alice` в папках ответов и `yandex` у провайдера `cite`. Сравнение
id между файлами молча промахивалось. Реестр — `indexgap/data/products.json`:
у каждой записи канонический id, вендор, вид и `aliases` — id, под которыми
продукт записан в каждом файле (пространстве имён). Файлы и ключи вывода
модулей не меняются: модуль, который сравнивает id из разных файлов, сводит
их через `canonical`.

Опись: где пакет называет индекс или ИИ-продукт (на 2.4.0)
───────────────────────────────────────────────────────────
Данные (`indexgap/data/`):

  * engines_map.json — `indexes` (21 индекс: google, bing, yandex, so360…),
    `interfaces[].index` (ссылки на индексы) и `interfaces[].cite` (имена
    замера: openai, chatgpt, claude, brave, copilot, yandex…) — пространства
    `engines_map` и `engines_map_cite`;
  * markets.json — `engines` (интерфейсы с полем index: yahoo, duckduckgo,
    yahoo_jp, qwant, haosou…) — `markets`;
  * bots.json — `bots[].index`, `unverified[].index`, `no_bot[].index`
    (индексы и вендоры: openai, anthropic, mistral, amazon…) — `bots`;
  * indexnow.json — `participants` и `not_participating` — `indexnow`;
  * ai_referrers.json — `assistants[].name` (ChatGPT, Claude, Alice AI…) —
    `ai_referrers`, без учёта регистра;
  * ai_browsers.json — `browsers[].id` и `index` — `ai_browsers`;
  * browsers.json — обычные браузеры продуктами реестра не считаются, но их
    `ai_browser` указывает в ai_browsers.json, а `default_search[].index` —
    в индексы engines_map;
  * integrations.json — ключи `cite` (= cite.PROVIDERS) и
    `integrations[].name` (anthropic, brave, baidu, bing-webmaster…) —
    `cite` и `integrations`;
  * connectors.json — `connectors[].id` (openai, gemini, xai, perplexity,
    brave, bing-webmaster и SEO-сервисы) — `connectors`;
  * вне реестра: entity.json (профили google-business, bing-places…),
    maps.json (карты), listings.json, trackers.json, surfaces.json,
    google_ai.json — это карты, профили и площадки, а не индексы и ассистенты.

Код (`indexgap/*.py`):

  * cite.PROVIDERS — perplexity, openai, gemini, xai, deepseek, qwen, glm,
    doubao, mistral, claude, brave-answers, yandex; cite.read_result строит
    из них метки `cite-<провайдер>` — `cite`;
  * prompts.ENGINES, ENGINE_ALIASES, DEFAULT_ENGINES — папки answers/<engine>/
    (chatgpt, claude, aioverview, alice, leo, aria, duckai, kagi…) — `answers`;
  * sources.TOOLS — метки --indexed вида citation и index (cite-openai,
    copilot, google, bing, yandex, naver, seznam) — `sources`;
  * analytics.form_snippet — значения поля «Откуда вы о нас узнали?»
    (chatgpt, perplexity, google-ai, alice, claude) — `analytics_form`;
  * markets.CONSOLE_ALIASES ({"copilot": "bing"}) и markets.GOOGLE — консоль,
    из которой приходит выгрузка, а не тождество продуктов: остаются как есть;
  * engines.NON_PARTICIPANTS (google, baidu) — кто не принимает IndexNow;
  * aeo_import._open_geo — имена движков open-geo (google, chatgpt_search,
    claude_search, yandex_neuro) → папки answers;
  * engines_map.assess и _todo — сравнивали имена `cite` интерфейсов с
    именами замера как есть; теперь через `canonical`;
  * crawlers.INDEX — `index` из bots.json;
  * вне реестра: aeo._SEARCH_ENGINES и doctor._SEARCH_BOTS (токены
    User-Agent ботов), maps_import._short (метки карт), listings.NOTES
    (ключ заметки), agent_skills (Gemini CLI — агент для кода);
  * commands.status.EXPORT_HINTS (gsc/google, bing, yandex, webmaster; до 3.1 —
    cli._EXPORT_HINTS), который этот выпуск не трогает.

Где id расходились (и к чему сведены)
─────────────────────────────────────
  * Claude: claude (cite, answers, ai_referrers, engines_map_cite) и
    anthropic (integrations, bots) → `anthropic`;
  * ChatGPT: openai (cite, connectors, bots), cite-openai (sources), chatgpt
    (answers, форма, engines_map_cite) → `openai`;
  * Grok: xai (cite, engines_map, connectors, bots) и Grok (ai_referrers) →
    `xai`;
  * Алиса AI: alice (answers, форма), Alice AI (ai_referrers), yandex (cite,
    engines_map_cite) и yandex-browser (ai_browsers) → `alice`. Глобально
    `yandex` — это индекс Яндекса; провайдер `cite` с тем же именем
    различается только пространством: `canonical("yandex", "cite")`;
  * 360 Search: so360 (engines_map, bots) и haosou (markets) → `so360`;
  * Brave Search: brave (engines_map, connectors, integrations,
    engines_map_cite) и brave-answers (cite) → `brave`;
  * консоли: bing-webmaster и yandex-webmaster (integrations, connectors) →
    `bing` и `yandex`; Amazon: amazon (bots) и amazonbot (indexnow) →
    `amazon`;
  * ассистенты браузеров: duckduckgo-browser / duckai / Duck.ai → `duckai`,
    orion / kagi → `kagi`, opera-one / aria → `opera-aria`, brave-leo / leo →
    `brave-leo`, opera-neon / neon → `opera-neon`.

Ничего здесь не печатается человеку: модуль только сводит id.
"""

from __future__ import annotations

import copy

from . import refdata

DATA_FILE = "products.json"

# Метки замера `cite` в doctor и timeline: `cite-<провайдер>` (cite.read_result).
CITE_PREFIX = "cite-"

_maps = None


def data() -> dict:
    return refdata.load(DATA_FILE, require={"products": list})


def _norm(value) -> str:
    return str(value or "").strip().lower()


def _build() -> dict:
    """Указатели реестра: id → запись, (пространство, id) → продукт, id → продукты."""
    by_id, by_ns, anywhere = {}, {}, {}
    for entry in data()["products"]:
        pid = _norm(entry.get("id"))
        if not pid:
            continue
        by_id[pid] = entry
        for space, names in (entry.get("aliases") or {}).items():
            for name in names or ():
                key = _norm(name)
                by_ns.setdefault(space, {})[key] = pid
                anywhere.setdefault(key, set()).add(pid)
    # Без пространства имя сводится, только если оно однозначно; канонический
    # id сильнее чужого псевдонима (`yandex` — индекс, а не провайдер cite).
    unique = {key: next(iter(pids)) for key, pids in anywhere.items() if len(pids) == 1}
    return {"by_id": by_id, "by_ns": by_ns, "unique": unique, "anywhere": anywhere}


def _index() -> dict:
    global _maps
    if _maps is None:
        _maps = _build()
    return _maps


def reset() -> None:
    """Забыть указатели (тесты подменяют реестр)."""
    global _maps
    _maps = None


def canonical(any_id, namespace: str = None):
    """
    Канонический id продукта по любому его имени или None.

    `namespace` — чьё это имя (`cite`, `answers`, `bots`… — см. `namespaces()`):
    одно и то же слово в разных файлах бывает разными продуктами (`yandex` у
    cite — Алиса AI, в engines_map — индекс). Без пространства: сначала сам
    канонический id, затем однозначный псевдоним. Метка `cite-<провайдер>`
    сводится к провайдеру. Регистр и пробелы по краям не важны.
    """
    key = _norm(any_id)
    if not key:
        return None
    maps = _index()
    if namespace:
        if namespace == "answers":
            from .prompts import engine_key
            key = engine_key(key)
        hit = maps["by_ns"].get(namespace, {}).get(key)
        if hit:
            return hit
    if key in maps["by_id"]:
        return key
    hit = maps["unique"].get(key)
    if hit:
        return hit
    if key.startswith(CITE_PREFIX) and len(key) > len(CITE_PREFIX):
        return canonical(key[len(CITE_PREFIX):], "cite")
    return None


def get(any_id, namespace: str = None):
    """Запись реестра (копия) по любому имени продукта или None."""
    pid = canonical(any_id, namespace)
    if pid is None:
        return None
    return copy.deepcopy(_index()["by_id"][pid])


def aliases(any_id, namespace: str = None) -> list:
    """
    Имена продукта в файлах пакета, без повторов и по алфавиту. С `namespace` —
    только имена этого пространства (`aliases("anthropic", "cite")` → ["claude"]).
    """
    entry = get(any_id)
    if entry is None:
        return []
    spaces = entry.get("aliases") or {}
    if namespace:
        return sorted(set(spaces.get(namespace) or ()))
    return sorted({name for names in spaces.values() for name in names or ()})


def entries(kind: str = None) -> list:
    """Все записи реестра (копии); `kind` — только этого вида."""
    return [copy.deepcopy(e) for e in data()["products"]
            if kind is None or e.get("kind") == kind]


def namespaces() -> list:
    return list(data().get("namespaces") or ())


def not_products(namespace: str) -> dict:
    """{id: почему не продукт} — то, что файл держит намеренно (SEO-сервисы, CDN…)."""
    return dict((data().get("not_products") or {}).get(namespace) or {})


def same(a, b, namespace_a: str = None, namespace_b: str = None) -> bool:
    """Одно ли это продукт: оба имени сводятся к одному каноническому id."""
    ca, cb = canonical(a, namespace_a), canonical(b, namespace_b)
    return ca is not None and ca == cb
