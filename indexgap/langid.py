# -*- coding: utf-8 -*-
"""
Язык текста — по письму и частым служебным словам, без словарей и зависимостей.

Два шага.

  1. **Письмо.** Хангыль — это корейский, кана — японский, тайское письмо —
     тайский, грузинское — грузинский: там, где письмом пишется один язык из
     известных пакету, письмо и решает. Иероглифы без каны и хангыля —
     китайский (кантонский, если в тексте знаки письменного кантонского).
  2. **Служебные слова** — для письма, которое делят несколько языков:
     латиница, кириллица, арабица, деванагари, бенгальское, еврейское,
     эфиопское. Непереведённая страница многоязычного сайта — это как раз
     английский текст под `lang="de"` или индонезийский под `lang="ms"`:
     шаблон перевели, тело — нет.

Служебные слова («the», «und», «که», «کے», «bisa») составляют треть любого
текста и почти не пересекаются между языками; там, где пересекаются
(индонезийский и малайский), в списках стоят именно различающие слова.
Вердикт выносится только при запасе: лучший язык набирает заметно больше
второго, а слов в тексте достаточно. Иначе — «не знаю». Письмо, которое
пакет не умеет делить между языками (тибетское — тибетский и дзонг-кэ),
вердикта не даёт никогда.

Списки и таблицы письма — `indexgap/data/languages.json` (`source`, `date`).
"""

from __future__ import annotations

import re

from . import refdata

_DATA = refdata.load("languages.json")
LANGUAGES = _DATA["languages"]
ALIASES = dict(_DATA.get("aliases") or {})

# Слова пишутся в нижнем регистре; для арабицы — как есть.
STOPWORDS = {code: info["stopwords"] for code, info in LANGUAGES.items()
             if info.get("stopwords")}
WORDS = {lang: set(text.split()) for lang, text in STOPWORDS.items()}

# Языки по письму: основное и дополнительные (`sr` — кириллица и латиница).
BY_SCRIPT = {}
for _code, _info in LANGUAGES.items():
    for _script in [_info["script"]] + list(_info.get("also") or ()):
        BY_SCRIPT.setdefault(_script, set()).add(_code)
AMBIGUOUS = {script: set(codes) for script, codes in
             (_DATA.get("ambiguous_scripts") or {}).items()}
# Письмо одного языка: его и называет письмо. Иероглифы — отдельный разбор.
CJK = {"han", "kana", "hangul"}
UNIQUE = {script: next(iter(codes)) for script, codes in BY_SCRIPT.items()
          if len(codes) == 1 and script not in AMBIGUOUS and script not in CJK}
# Всё, что пакет умеет назвать.
KNOWN = frozenset(set(WORDS) | set(UNIQUE.values()) | {"zh", "yue", "ja", "ko"})

# Пары, которые отличаются в основном различающими словами: для них порог мягче.
CLOSE = {frozenset(p) for p in _DATA.get("close") or ()}
# Взаимопонятные письменные нормы: одна под `lang` другой — не непереведённая
# страница (хорватский текст под `bs`, кантонский — под `zh`).
SAME_WRITTEN = {}
for _group in _DATA.get("same_written") or ():
    for _code in _group:
        SAME_WRITTEN.setdefault(_code, set()).update(_group)

MIN_TOKENS = 40
# Письмо называет язык, только если оно — основная часть букв.
SCRIPT_SHARE = 0.6
# Китайский текст с каной от этой доли букв — японский (как `signals.cjk_swap`).
KANA_SHARE = 0.03

# Для близких пар служебных слов мало: индонезийский и малайский, датский и
# норвежский делят почти все. Различают их обиходные слова, и сайт на двух
# языках сам их показывает: paspor/pasport, tim/pasukan, hvad/hva, mig/meg.
DISTINCT = {lang: set(text.split()) for lang, text in (_DATA.get("distinct") or {}).items()}
DISTINCT_PAIRS = {frozenset(p) for p in _DATA.get("distinct_pairs") or ()}
for _pair in DISTINCT_PAIRS:
    _a, _b = sorted(_pair)
    _shared = DISTINCT[_a] & DISTINCT[_b]
    DISTINCT[_a] -= _shared
    DISTINCT[_b] -= _shared

# Слово → языки, в чьём списке оно есть: текст проходится один раз, а не
# по разу на каждый из сотни языков.
_INDEX = {}
for _lang, _vocab in WORDS.items():
    for _word in _vocab:
        _INDEX.setdefault(_word, []).append(_lang)

_ZH_SIMPLIFIED = frozenset(_DATA.get("zh_simplified") or "")
_ZH_TRADITIONAL = frozenset(_DATA.get("zh_traditional") or "")
_YUE = frozenset(_DATA.get("yue_marks") or "")


def canonical(code: str) -> str:
    """Код языка без региона и письма, с заменой синонимов: `no` → `nb`, `iw` → `he`."""
    code = primary(code)
    return ALIASES.get(code, code)


def same_written(a: str, b: str) -> bool:
    """Одна письменная норма или взаимопонятные (`hr`/`bs`/`sr`, `zh`/`yue`)."""
    a, b = canonical(a), canonical(b)
    return a == b or b in SAME_WRITTEN.get(a, ())


def tokens(text: str) -> list:
    """
    Слова текста. Разбор — общий с остальным пакетом: в деванагари и
    бенгальском знак гласной — отдельный символ, и выражение по буквам
    резало «रुपये» на «र», «प», «य».
    """
    from .core import tokenize
    return [t for t in tokenize(text or "") if not t.isdigit()]


# Конец фразы: после него слово с заглавной — начало предложения, а не имя.
_PHRASE = re.compile(r"[.!?…:;\n؟۔।॥။።。！？]+")
_SENTENCE_END = re.compile(r"[.!?…؟۔।॥။።。！？]\W*$")
ALL_WORDS = set().union(*WORDS.values())


def _names(text: str) -> dict:
    """
    Служебные слова, написанные с заглавной посреди фразы: «Los Angeles»,
    «La Jolla», «Del Mar», «MacBook Pro». Это части имён, а не испанский
    и не чешский текст — список городов на английской странице объявлялся
    непереведённым.
    """
    from .core import _TOKEN
    out = {}
    for phrase in _PHRASE.split(text or ""):
        for word in _TOKEN.findall(phrase)[1:]:
            if word[:1].isupper() and word.lower() in ALL_WORDS:
                out[word.lower()] = out.get(word.lower(), 0) + 1
    return out


def _scripts(text: str) -> tuple:
    """(основное письмо, его доля букв, число букв, {письмо: букв}) по выборке текста."""
    from .signals import LANG_SCRIPT_SAMPLE, _LETTERS, _SCRIPT_RE, _count
    text = text or ""
    if len(text) > 2 * LANG_SCRIPT_SAMPLE:
        text = text[:LANG_SCRIPT_SAMPLE] + "\n" + text[-LANG_SCRIPT_SAMPLE:]
    letters = "".join(_LETTERS.findall(text))
    if not letters:
        return "", 0.0, 0, {}
    counts = {name: _count(rx, letters) for name, rx in _SCRIPT_RE.items()}
    # Иероглифы, кана и хангыль — одна семья: японская фраза — это кандзи
    # вперемешку с каной, и по отдельности ни то, ни другое не основное.
    family = sum(counts[s] for s in CJK)
    best = max(counts, key=counts.get)
    if family and family >= counts[best]:
        return "cjk", family / len(letters), len(letters), counts
    return best, counts[best] / len(letters), len(letters), counts


def _cjk(text: str, share: float, letters: int, counts: dict, min_letters: int) -> tuple:
    if share < SCRIPT_SHARE or letters < min_letters:
        return "", 0.0, 0.0
    family = sum(counts[s] for s in CJK)
    if counts["hangul"] >= family / 2:
        return "ko", counts["hangul"] / letters, float("inf")
    if counts["kana"] >= KANA_SHARE * letters:
        return "ja", family / letters, float("inf")
    if counts["han"] < family / 2:
        return "", 0.0, 0.0
    sample = text if len(text) <= 20000 else text[:20000]
    marks = sum(1 for ch in sample if ch in _YUE)
    if marks >= 3 and marks >= 0.01 * counts["han"]:
        return "yue", counts["han"] / letters, float("inf")
    return "zh", counts["han"] / letters, float("inf")


def zh_variant(text: str) -> str:
    """
    `Hans` или `Hant` — упрощённые или традиционные иероглифы; пусто, если не
    понять. Считаются частые знаки, которые пишутся только в одной из норм
    (们/們, 这/這, 国/國): нужно не меньше четырёх и перевес втрое.
    """
    sample = (text or "")[:20000]
    hans = sum(1 for ch in sample if ch in _ZH_SIMPLIFIED)
    hant = sum(1 for ch in sample if ch in _ZH_TRADITIONAL)
    if hans >= 4 and hans >= 3 * hant:
        return "Hans"
    if hant >= 4 and hant >= 3 * hans:
        return "Hant"
    return ""


def declared_zh_variant(lang: str) -> str:
    """Какие иероглифы обещает `lang`: письмо (`zh-Hant`) или регион (`zh-TW`)."""
    parts = [p.lower() for p in re.split(r"[-_]", (lang or "").strip())]
    if not parts or canonical(parts[0]) not in ("zh", "yue"):
        return ""
    for part in parts[1:]:
        if part in ("hans", "hant"):
            return part.capitalize()
    for part in parts[1:]:
        if part in ("cn", "sg", "my"):
            return "Hans"
        if part in ("tw", "hk", "mo"):
            return "Hant"
    return ""


def identify(text: str, candidates=None, min_tokens: int = MIN_TOKENS) -> tuple:
    """
    (язык, доля служебных слов или букв письма, запас над вторым) или
    ("", 0, 0), если вердикта нет: слов мало, служебных почти нет, два языка
    идут вровень или письмо пакет между языками не делит.
    """
    script, share, letters, counts = _scripts(text)
    if not letters:
        return "", 0.0, 0.0
    allowed = None if candidates is None else {canonical(c) for c in candidates}
    if script == "cjk":
        found = _cjk(text, share, letters, counts, min_tokens)
        if found[0] and (allowed is None or found[0] in allowed):
            return found
        return "", 0.0, 0.0
    if share >= SCRIPT_SHARE and script in AMBIGUOUS:
        return "", 0.0, 0.0
    if share >= SCRIPT_SHARE and script in UNIQUE:
        lang = UNIQUE[script]
        if letters >= 2 * min_tokens and (allowed is None or lang in allowed):
            return lang, share, float("inf")
        return "", 0.0, 0.0
    # Служебные слова. Чужое письмо в тексте (бренд латиницей на русской
    # странице) — не слова этого языка: считаются слова основного письма.
    from .signals import _SCRIPT_RE
    words = tokens(text)
    if share >= SCRIPT_SHARE and script in BY_SCRIPT:
        rx = _SCRIPT_RE[script]
        words = [w for w in words if rx.match(w)]
        pool = BY_SCRIPT[script]
    else:
        pool = WORDS
    if len(words) < min_tokens:
        return "", 0.0, 0.0
    langs = [l for l in pool if l in WORDS and (allowed is None or l in allowed)]
    if not langs:
        return "", 0.0, 0.0
    names = _names(text)
    wanted = set(langs)
    hits = dict.fromkeys(langs, 0)
    seen = {lang: set() for lang in langs}
    for w in words:
        for lang in _INDEX.get(w, ()):
            if lang in wanted:
                hits[lang] += 1
                seen[lang].add(w)
    scores, distinct = {}, {}
    for lang in langs:
        vocab = WORDS[lang]
        got = hits[lang] - sum(n for w, n in names.items() if w in vocab)
        scores[lang] = max(got, 0) / len(words)
        distinct[lang] = len(seen[lang] - set(names))
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    if not ranked or ranked[0][1] < 0.08:
        return "", 0.0, 0.0
    # Одно-два слова, повторённые много раз, — не язык: «Pro» в каждой
    # строке каталога ноутбуков давало чешский (в чешском «pro» — «для»).
    if distinct[ranked[0][0]] < 3:
        return "", 0.0, 0.0
    best, share = ranked[0]
    if len(ranked) > 1 and frozenset((best, ranked[1][0])) in DISTINCT_PAIRS:
        # Близкая пара — решают различающие слова, а не служебные.
        a, b = best, ranked[1][0]
        hits = {l: sum(1 for w in words if w in DISTINCT[l]) for l in (a, b)}
        top = max(hits, key=hits.get)
        other = b if top == a else a
        if hits[top] >= 3 and hits[top] >= 2 * hits[other]:
            return top, scores[top], (hits[top] / hits[other]) if hits[other] else float("inf")
        return "", share, 1.0
    second = ranked[1][1] if len(ranked) > 1 else 0.0
    margin = share / second if second else float("inf")
    needed = 1.15 if len(ranked) > 1 and frozenset((best, ranked[1][0])) in CLOSE else 1.5
    if margin < needed:
        return "", share, margin
    return best, share, margin


def primary(lang: str) -> str:
    """`pt-BR` → `pt`, `zh_Hans` → `zh`; пусто, если не код языка."""
    match = re.match(r"\s*([A-Za-z]{2,3})(?:[-_]|$)", lang or "")
    return match.group(1).lower() if match else ""


def mismatch(declared: str, text: str) -> str:
    """
    Язык текста, если он уверенно другой, чем объявленный — и пакет оба
    языка знает. Иначе пусто: неизвестный язык не повод для находки.

    Для китайского ответ бывает `zh-Hans` или `zh-Hant`: `lang="zh-TW"` над
    упрощёнными иероглифами — тоже непереведённая (неадаптированная) страница.
    """
    want = canonical(declared)
    if want not in KNOWN:
        return ""
    got, _, _ = identify(text)
    if not got:
        return ""
    if got == want or same_written(got, want):
        promised = declared_zh_variant(declared)
        if promised and got in ("zh", "yue"):
            found = zh_variant(text)
            if found and found != promised:
                return "zh-" + found
        return ""
    if want not in WORDS or got not in WORDS:
        return got
    # Перевод со списком иностранных названий (книги, фильмы, модели): сами
    # фразы — на объявленном языке, а чужие слова стоят в строках без точки.
    # Если в предложениях объявленного языка больше, тело переведено.
    sentences = tokens("\n".join(line for line in (text or "").splitlines()
                                  if _SENTENCE_END.search(line.strip())))
    if len(sentences) >= 12:
        mine = sum(1 for w in sentences if w in WORDS[want])
        theirs = sum(1 for w in sentences if w in WORDS[got])
        if mine > theirs:
            return ""
    return got


def names() -> dict:
    """{код: английское название} всех языков, которые пакет умеет назвать."""
    return {code: info["name"] for code, info in LANGUAGES.items() if code in KNOWN}
