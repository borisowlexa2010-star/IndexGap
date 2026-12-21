# -*- coding: utf-8 -*-
"""
Набор вопросов для замера ИИ-ответов и описание бренда.

Набор вопросов решает всё, что идёт после него. Самая частая ошибка
самодельного замера — спрашивать ключами, по которым сайт и так ранжируется,
или вопросами с названием бренда, а потом показывать «видимость», которая
ничего не меряет. Поэтому у набора есть своя проверка (`indexgap prompts
lint`) и своя памятка для ручного сбора ответов (`indexgap prompts pack`).

Формат — CSV с колонками:

    id, prompt, words, type, persona, country, branded

  * words — `category` (словами самой категории) или `buyer` (словами
    покупателя, без продуктовых слов категории);
  * type — best, alternatives, vs, price, how, problem;
  * branded — 1 только у вопросов для сверки фактов: такие вопросы называют
    бренд и в счёт видимости не идут никогда.

brand.json:

    {"brand": "Lumenly", "aliases": ["Lumenly App"], "domain": "lumenly.example",
     "market": "UK", "category_words": ["invoicing", "billing software"],
     "not_confused_with": [{"name": "Lumen", "domain": "lumen.example",
                            "terms": ["fiber", "telecom"]}],
     "competitors": {"Keystone": "keystone.example",
                     "Gatehouse": {"domain": "gatehouse.example",
                                   "aliases": ["Gatehouse Billing"]}}}

Упоминание бренда в предложении с термином из `not_confused_with` не
считается: это другой продукт с похожим именем.
"""

from __future__ import annotations

import hashlib
import json
import os
import re

from .core import SourceError, bare_host
from .i18n import N_, tr

TYPES = ("best", "alternatives", "vs", "price", "how", "problem")
WORDS = ("category", "buyer")
# Чем ближе вопрос к покупке, тем раньше он в этом списке. Повторные замеры
# (answers-s2, answers-s3) делаются для первых десяти вопросов в этом порядке.
BUYING_ORDER = ("alternatives", "vs", "price", "best")
SAMPLED = 10
MIN_DISCOVERY = 20
# Вопросов словами покупателя должно быть не меньше трети: иначе разрыв
# category/buyer, ради которого всё затевается, считается по горстке ответов.
MIN_BUYER_SHARE = 1 / 3
# Почти одинаковые вопросы: совпадает смысловой состав или почти все пары слов.
DUP_SHINGLE = 0.8

DEFAULT_ENGINES = ("chatgpt", "gemini", "perplexity")

# Приложения, ответы которых собираются руками: папка `answers/<engine>/`.
# Имя папки приводится к ключу: `tongyi/` — это qwen, `lechat/` — mistral.
ENGINES = {
    "chatgpt": ("ChatGPT", ""),
    "claude": ("Claude", ""),
    "gemini": ("Gemini", ""),
    "perplexity": ("Perplexity", ""),
    "copilot": ("Microsoft Copilot", ""),
    "aimode": ("Google AI Mode", ""),
    "aioverview": ("Google AI Overviews", N_("ответ над обычной выдачей Google: копируй "
                                             "блок целиком вместе со ссылками")),
    "mistral": ("Le Chat (Mistral)", ""),
    "deepseek": ("DeepSeek", N_("китайское приложение")),
    "qwen": ("Qwen / Tongyi (Alibaba)", N_("китайское приложение")),
    "kimi": ("Kimi (Moonshot)", N_("китайское приложение")),
    "doubao": ("Doubao (ByteDance)", N_("китайское приложение")),
    "yuanbao": ("Yuanbao (Tencent)", N_("китайское приложение")),
    "ernie": ("ERNIE / Wenxiaoyan (Baidu)", N_("китайское приложение")),
    "glm": ("ChatGLM / Zhipu Qingyan", N_("китайское приложение")),
    "alice": ("Alice AI (Yandex)", N_("для русскоязычных рынков")),
    # У GigaChat API нет встроенной функции веб-поиска: встроенные — только
    # text2image, get_file_content и text2model3d
    # (https://developers.sber.ru/docs/ru/gigachat/guides/functions/calling-builtin-functions).
    # Замер ссылок возможен только по ответам из приложения.
    "gigachat": ("GigaChat (Sber)", N_("для русскоязычных рынков; только приложение: у "
                                       "GigaChat API нет встроенной функции веб-поиска")),
    "quark": ("Quark (Alibaba)", N_("китайское приложение")),
    # Ссылки Reddit Answers ведут на ветки самого Reddit: свой сайт в них
    # почти не встречается, меряются упоминание бренда и ссылки в ветках.
    "reddit": ("Reddit Answers", N_("ссылки ведут на ветки Reddit: меряется упоминание "
                                    "бренда и ссылки внутри веток")),
    # Ассистенты ИИ-браузеров (data/ai_browsers.json): публичного API с
    # источниками у них нет, ответы собираются руками.
    "comet": ("Perplexity Comet", N_("ассистент ИИ-браузера; API Sonar — тот же индекс, "
                                     "но не сам Comet")),
    "neon": ("Opera Neon", N_("ассистент ИИ-браузера")),
    "dia": ("Dia (The Browser Company)", N_("ассистент ИИ-браузера")),
    "leo": ("Brave Leo", N_("ассистент ИИ-браузера; индекс Brave Search")),
    "genspark": ("Genspark", N_("ассистент ИИ-браузера")),
    "fellou": ("Fellou", N_("ассистент ИИ-браузера")),
    # Ассистенты обычных браузеров (там же, kind: assistant). Алиса AI в
    # Яндекс Браузере — папка `alice`, чат-бот Firefox — папка его провайдера.
    "aria": ("Opera AI (Aria)", N_("ассистент ИИ-браузера")),
    "duckai": ("Duck.ai (DuckDuckGo)", N_("ассистент браузера DuckDuckGo; модели OpenAI, "
                                         "Anthropic и других")),
    "kagi": ("Kagi Assistant", N_("ассистент браузера Orion; результаты поиска Kagi")),
}
ENGINE_ALIASES = {
    "tongyi": "qwen", "tongyiqianwen": "qwen", "qianwen": "qwen",
    "moonshot": "kimi", "wenxiaoyan": "ernie", "wenxin": "ernie", "yiyan": "ernie",
    "chatglm": "glm", "zhipu": "glm", "qingyan": "glm", "lechat": "mistral",
    "yandex": "alice", "alisa": "alice", "aliceai": "alice", "googleaimode": "aimode",
    "aio": "aioverview", "aioverviews": "aioverview", "googleaioverview": "aioverview",
    "bing": "copilot", "microsoftcopilot": "copilot",
    "giga": "gigachat", "gigachatsber": "gigachat", "sber": "gigachat", "sbergigachat": "gigachat",
    "kuake": "quark", "quarkai": "quark", "alibabaquark": "quark",
    "redditanswers": "reddit", "redditanswer": "reddit",
    "perplexitycomet": "comet", "operaneon": "neon", "diabrowser": "dia", "braveleo": "leo",
    "gensparkbrowser": "genspark", "gensparkai": "genspark",
    "edgecopilot": "copilot", "copilotmode": "copilot", "browsewithcopilot": "copilot",
    "geminiinchrome": "gemini", "chromegemini": "gemini",
    "operaai": "aria", "operaaria": "aria", "operaone": "aria", "operagx": "aria",
    "yandexbrowser": "alice", "yabrowser": "alice", "aliceinbrowser": "alice",
    "duckduckgoai": "duckai", "duckaichat": "duckai", "duckduckgobrowser": "duckai",
    "kagiassistant": "kagi", "orion": "kagi", "kagiorion": "kagi",
}


def engine_key(folder: str) -> str:
    """Имя папки → ключ движка: `Le-Chat` → mistral, `tongyi` → qwen. Чужое имя — как есть."""
    raw = (folder or "").strip().lower()
    flat = re.sub(r"[\s_\-.]+", "", raw)
    if flat in ENGINES:
        return flat
    return ENGINE_ALIASES.get(flat, raw)


# ── бренд ────────────────────────────────────────────────────────────────────

# Голый хост: `https://www.x.io/` и `X.io` — это `x.io` (см. core.bare_host).
host = bare_host


def owned(hostname: str, domain: str) -> bool:
    """Хост принадлежит домену: сам домен или его поддомен."""
    return bool(domain) and bool(hostname) and (
        hostname == domain or hostname.endswith("." + domain))


def _strings(value, field: str, path: str) -> list:
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise SourceError(tr("{a0}: поле {a1} должно быть списком строк", a0=path, a1=field))
    return [v.strip() for v in value if v.strip()]


def load_brand(value: str) -> dict:
    """
    Бренд из brand.json или просто имя. Возвращает описание в одной форме:
    домены уже приведены к голому хосту, конкуренты — к {домен, псевдонимы}.
    """
    value = (value or "").strip()
    if not value:
        raise SourceError(tr("Не указан бренд: --brand Имя или --brand brand.json"))
    looks_like_file = value.lower().endswith(".json") or os.path.sep in value
    if not looks_like_file and not os.path.isfile(value):
        return normalize_brand({"brand": value}, "--brand")
    if not os.path.isfile(value):
        raise SourceError(tr("Файл бренда {a0} не найден.", a0=value))
    from .core import read_text
    text, _ = read_text(value)
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise SourceError(tr("{a0}: не JSON ({a1})", a0=value, a1=exc))
    return normalize_brand(data, value)


def normalize_brand(data, path: str = "brand.json") -> dict:
    if not isinstance(data, dict) or not isinstance(data.get("brand"), str) \
            or not data["brand"].strip():
        raise SourceError(tr("{a0}: нужен объект с полем \"brand\" — названием бренда",
                             a0=path))
    confused = []
    for entry in data.get("not_confused_with") or []:
        if isinstance(entry, str):
            entry = {"name": entry}
        if not isinstance(entry, dict):
            raise SourceError(tr("{a0}: not_confused_with — список имён или объектов с полями "
                                 "name, domain, terms", a0=path))
        confused.append({"name": str(entry.get("name") or "").strip(),
                         "domain": host(str(entry.get("domain") or "")),
                         "terms": _strings(entry.get("terms"), "not_confused_with.terms", path)})
    competitors = {}
    raw = data.get("competitors") or {}
    if isinstance(raw, list):
        # Список имён — частая запись от руки: домены тогда неизвестны.
        raw = {str(name): "" for name in raw}
    if not isinstance(raw, dict):
        raise SourceError(tr("{a0}: competitors — объект, где у каждого имени домен строкой или "
                             "объект с полями domain и aliases", a0=path))
    for name, meta in raw.items():
        meta = meta if isinstance(meta, dict) else {"domain": meta or ""}
        competitors[str(name).strip()] = {
            "domain": host(str(meta.get("domain") or "")),
            "aliases": _strings(meta.get("aliases"), f"competitors.{name}.aliases", path)}
    return {
        "brand": data["brand"].strip(),
        "aliases": _strings(data.get("aliases"), "aliases", path),
        "domain": host(str(data.get("domain") or "")),
        "market": str(data.get("market") or ""),
        "category_words": _strings(data.get("category_words"), "category_words", path),
        "not_confused_with": confused,
        "competitors": competitors,
    }


# Китайский, японский и корейский пишутся без пробелов: границы слова там нет,
# и `\b` не находил ни «推荐Lumenly», ни китайское имя бренда внутри фразы.
_CJK = "\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\uf900-\ufaff\uff66-\uff9f"
_CJK_RE = re.compile("[" + _CJK + "]")
# Буква или цифра, но не иероглиф: граница имени латиницей или кириллицей.
_WORD_NOT_CJK = "[^\\W" + _CJK + "]"


def name_pattern(name: str):
    """
    Имя целым словом: `Lumenly` не находится в `Lumenlyx` и `my-lumenly`.
    Иероглиф рядом с именем границей не мешает: «推荐Lumenly和Keystone» — два
    бренда. Имя, написанное иероглифами, ищется без границ вовсе.
    """
    if _CJK_RE.search(name):
        return re.compile(re.escape(name), re.I)
    return re.compile(r"(?<![.\-])(?<!" + _WORD_NOT_CJK + ")" + re.escape(name)
                      + r"(?!-)(?!" + _WORD_NOT_CJK + ")", re.I)


def tracked(brand: dict) -> dict:
    """{имя: {domain, aliases, own}} — наш бренд первым, затем конкуренты."""
    out = {brand["brand"]: {"domain": brand.get("domain", ""),
                            "aliases": list(brand.get("aliases") or ()), "own": True}}
    for name, meta in (brand.get("competitors") or {}).items():
        out.setdefault(name, {"domain": meta.get("domain", ""),
                              "aliases": list(meta.get("aliases") or ()), "own": False})
    return out


def canonical_names(brand: dict) -> dict:
    """Любое написание отслеживаемого бренда (имя, псевдоним, домен) → его имя."""
    out = {}
    for name, meta in tracked(brand).items():
        for key in [name] + meta["aliases"] + ([meta["domain"]] if meta["domain"] else []):
            out.setdefault(key.strip().lower(), name)
    return out


# ── вопросы ──────────────────────────────────────────────────────────────────

def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower()).strip(" ?!.,;:\"'«»")


def prompt_key(text: str) -> str:
    """Ключ сопоставления вопроса: без регистра, лишних пробелов и знаков по краям."""
    return _norm(text)


def read_prompts(path: str) -> dict:
    """
    prompts.csv → {"rows": [...], "sha256": ..., "problems": [...]}.

    Хеш считается по смыслу набора (id, вопрос, words, type, branded), а не по
    байтам файла: пересохранённый Excel'ем файл остаётся тем же набором,
    а изменённый вопрос — уже другим.
    """
    from . import tabular
    if not os.path.isfile(path):
        raise SourceError(tr("Файл с вопросами {a0} не найден.", a0=path))
    text, _ = tabular.read_text(path)
    reader = tabular.dict_reader(text)
    fields = [(f or "").strip().lower() for f in (reader.fieldnames or [])]
    if "id" not in fields or "prompt" not in fields:
        raise SourceError(tr("{a0}: нужны колонки id и prompt (и желательно words, type, "
                             "persona, country, branded)", a0=path))
    rows, problems, seen = [], [], set()
    for number, raw in enumerate(reader, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() if isinstance(v, str) else ""
               for k, v in raw.items()}
        pid, prompt = row.get("id", ""), row.get("prompt", "")
        if not pid and not prompt:
            continue
        if not pid or not prompt:
            problems.append(tr("строка {a0}: нет id или текста вопроса", a0=number))
            continue
        if pid in seen:
            problems.append(tr("строка {a0}: id {a1} уже был", a0=number, a1=pid))
            continue
        seen.add(pid)
        words = row.get("words", "").lower()
        kind = row.get("type", "").lower()
        branded_raw = row.get("branded", "0").strip().lower() or "0"
        if branded_raw not in ("0", "1", "true", "false", "yes", "no"):
            problems.append(tr("строка {a0}: branded — 0 или 1, а стоит «{a1}»",
                               a0=number, a1=branded_raw))
        branded = branded_raw in ("1", "true", "yes")
        if words and words not in WORDS:
            problems.append(tr("{a0}: words — category или buyer, а стоит «{a1}»",
                               a0=pid, a1=words))
        if kind and kind not in TYPES:
            problems.append(tr("{a0}: type — одно из {a1}, а стоит «{a2}»",
                               a0=pid, a1=", ".join(TYPES), a2=kind))
        if not branded and (not words or not kind):
            problems.append(tr("{a0}: у вопроса без бренда нужны words и type — иначе "
                               "разбивка его не увидит", a0=pid))
        rows.append({"id": pid, "prompt": prompt, "words": words, "type": kind,
                     "persona": row.get("persona", ""), "country": row.get("country", ""),
                     "branded": branded})
    if not rows:
        raise SourceError(tr("{a0}: ни одного вопроса.", a0=path))
    canon = [[r["id"], _norm(r["prompt"]), r["words"], r["type"], r["branded"]]
             for r in sorted(rows, key=lambda r: r["id"])]
    digest = hashlib.sha256(json.dumps(canon, ensure_ascii=False).encode("utf-8")).hexdigest()
    return {"rows": rows, "sha256": digest, "problems": problems, "path": path}


def _word_pattern(word: str):
    # Слово категории с окончанием: «api» ловит и «apis», «invoice» — «invoices».
    return re.compile(r"(?<!\w)" + re.escape(word.strip()) + r"\w{0,3}(?!\w)", re.I)


def _bigrams(text: str) -> set:
    tokens = re.findall(r"\w+", (text or "").lower())
    if len(tokens) < 2:
        return set(tokens)
    return set(zip(tokens, tokens[1:]))


def lint(prompts: dict, brand: dict = None, category_words=()) -> list:
    """Находки по набору вопросов: [(уровень, где, код, текст)]."""
    from .generate import intent_key
    rows = prompts["rows"]
    issues = []
    names = []
    if brand:
        for name, meta in tracked(brand).items():
            if meta["own"]:
                names = [name] + meta["aliases"] + ([meta["domain"]] if meta["domain"] else [])
    patterns = [(n, name_pattern(n)) for n in names if n]
    words_list = [w for w in list(category_words or ()) + list((brand or {}).get("category_words") or ())
                  if w and w.strip()]
    category = [(w, _word_pattern(w)) for w in dict.fromkeys(w.strip().lower() for w in words_list)]

    discovery = [r for r in rows if not r["branded"]]
    for row in discovery:
        pid = row["id"]
        hit = next((n for n, p in patterns if p.search(row["prompt"])), "")
        if hit:
            issues.append(("critical", pid, "prompt-branded-in-discovery", tr(
                "в вопросе без бренда названо «{a0}»: такой вопрос меряет только то, знает ли "
                "ИИ имя. Перепиши без бренда или поставь branded=1 — тогда он пойдёт только "
                "в сверку фактов", a0=hit)))
        if row["words"] == "buyer":
            leak = next((w for w, p in category if p.search(row["prompt"])), "")
            if leak:
                issues.append(("warning", pid, "prompt-category-leak", tr(
                    "в вопросе словами покупателя стоит слово категории «{a0}». Покупатель "
                    "описывает задачу, а не категорию: без этого разрыв category/buyer "
                    "не виден", a0=leak)))
    buyer = sum(1 for r in discovery if r["words"] == "buyer")
    where = os.path.basename(prompts.get("path") or "prompts.csv")
    if discovery and buyer < len(discovery) * MIN_BUYER_SHARE:
        issues.append(("warning", where, "prompt-words-imbalance", tr(
            "вопросов словами покупателя {a0} из {a1}: меньше трети. Разрыв category/buyer "
            "по ним не посчитать — допиши вопросы словами покупателя", a0=buyer, a1=len(discovery))))
    if len(discovery) < MIN_DISCOVERY:
        issues.append(("warning", where, "prompt-few", tr(
            "вопросов без бренда {a0}, нужно хотя бы {a1}: на меньшем наборе одна случайность "
            "двигает долю на десятки процентов", a0=len(discovery), a1=MIN_DISCOVERY)))

    seen = []
    for row in rows:
        key, grams = intent_key(row["prompt"]), _bigrams(row["prompt"])
        for other, other_key, other_grams in seen:
            same = bool(key) and key == other_key
            if not same and grams and other_grams:
                same = len(grams & other_grams) / len(grams | other_grams) >= DUP_SHINGLE
            if same:
                issues.append(("warning", row["id"], "prompt-dup", tr(
                    "почти тот же вопрос, что {a0}: два почти одинаковых вопроса считают одно "
                    "и то же дважды. Оставь один или поменяй тип, персону или страну",
                    a0=other["id"])))
                break
        seen.append((row, key, grams))
    return issues


def sampled(rows: list, limit: int = SAMPLED) -> list:
    """Вопросы ближе всего к покупке: alternatives, vs, price, затем best."""
    out = []
    for kind in BUYING_ORDER:
        out += [r for r in rows if not r["branded"] and r["type"] == kind]
    return out[:limit]


def pack(prompts: dict, engines=DEFAULT_ENGINES) -> str:
    """Памятка для ручного сбора: инструкции сверху, вопросы по одному."""
    rows = prompts["rows"]
    engines = [e for e in engines if e] or list(DEFAULT_ENGINES)
    first = engines[0]
    repeat = sampled(rows)
    lines = [
        tr("# Вопросы для ручного замера ИИ-ответов"), "",
        tr("Как собирать, чтобы ответы можно было сравнивать:"), "",
        tr("1. Спрашивай в приложении (ChatGPT, Gemini, Perplexity…), а не через API, и во "
           "временном чате: без истории и памяти аккаунта. API отвечает иначе, чем приложение."),
        tr("2. Копируй ответ кнопкой «Копировать» под ответом, а не выделением мышью: так "
           "сохраняются ссылки на источники."),
        tr("3. Сохраняй каждый ответ в `answers/<engine>/<id>.md`, например `answers/{a0}/{a1}.md`. "
           "Один файл — один ответ.", a0=first, a1=rows[0]["id"]),
        tr("4. Для {a0} вопросов ближе всего к покупке (alternatives, vs, price, затем best) "
           "сделай ещё два замера в новых временных чатах: `answers-s2/<engine>/<id>.md` и "
           "`answers-s3/<engine>/<id>.md`. Ответ недетерминирован, и один замер на вопрос — "
           "это одна выборка, а не факт.", a0=len(repeat)),
        tr("5. Затем: `indexgap cite --import-answers answers/ --import-answers answers-s2/ --import-answers answers-s3/ "
           "--prompts prompts.csv --brand brand.json --out cite.json`."),
        "",
        tr("Папки движков: {a0}.", a0=", ".join(f"`{e}`" for e in engines)), "",
        tr("Имена папок, которые узнаёт разбор:"), "",
    ]
    for key, (title, note) in ENGINES.items():
        lines.append(f"- `{key}` — {title}" + (f" ({tr(note)})" if note else ""))
    lines += [
        "",
        tr("Китайские приложения (DeepSeek, Qwen, Quark, Kimi, Doubao, Yuanbao, ERNIE, GLM) лучше "
           "всего отвечают на вопросы по-китайски — для китайского рынка пиши вопросы "
           "по-китайски. Для входа там может понадобиться китайский номер телефона."),
        tr("Alice AI (Яндекс) — для русскоязычных рынков: спрашивай по-русски."),
        tr("ГигаЧат (Сбер) — тоже для русскоязычных рынков. Собирай ответы только в приложении: "
           "у GigaChat API нет встроенной функции веб-поиска (встроенные функции — text2image, "
           "get_file_content и text2model3d), поэтому ответы через API не опираются на поиск, "
           "и замер ссылок по ним ничего не покажет."),
        tr("Quark (Alibaba) — китайское приложение с ИИ-поиском: как и остальные китайские, "
           "спрашивай по-китайски."),
        tr("Reddit Answers отвечает по веткам самого Reddit, и ссылки ведут на них, а не на "
           "сайты. По нему меряется, называют ли бренд в ответе, и ссылки на ветки, где о вас "
           "говорят: открой процитированные ветки и посмотри, есть ли там вы и конкуренты."),
        tr("Ассистенты ИИ-браузеров (Comet, Neon, Dia, Leo, Genspark, Fellou, Opera AI, Duck.ai, "
           "Kagi Assistant) спрашивай в новой пустой вкладке: с открытой страницей ассистент "
           "отвечает по ней, а не ищет. Copilot в Edge клади в `copilot`, Gemini в Chrome — в "
           "`gemini`, Алису AI в Яндекс Браузере — в `alice`, чат-бот Firefox — в папку его "
           "провайдера (`claude`, `chatgpt`…)."),
        "",
    ]
    if repeat:
        lines += [tr("## Три замера"), "",
                  tr("Эти вопросы задаются трижды: {a0}.",
                     a0=", ".join(r["id"] for r in repeat)), ""]
    lines += [tr("## Вопросы"), ""]
    for row in rows:
        if row["branded"]:
            continue
        tags = " · ".join(t for t in (row["type"], row["words"], row["persona"], row["country"]) if t)
        lines += [f"### {row['id']}" + (f" · {tags}" if tags else ""), "", "```", row["prompt"], "```",
                  "", tr("Сохранить: `answers/<engine>/{a0}.md`", a0=row["id"]), ""]
    branded = [r for r in rows if r["branded"]]
    if branded:
        lines += [tr("## Вопросы с брендом — только для сверки фактов"), "",
                  tr("В счёт видимости не идут. Нужны, чтобы увидеть, что ИИ говорит о бренде: "
                     "цены, тарифы, возможности."), ""]
        for row in branded:
            lines += [f"### {row['id']}", "", "```", row["prompt"], "```", "",
                      tr("Сохранить: `answers/<engine>/{a0}.md`", a0=row["id"]), ""]
    return "\n".join(lines).rstrip() + "\n"
