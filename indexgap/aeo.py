# -*- coding: utf-8 -*-
"""
Машинная читаемость: то, что решает, сможет ли ИИ-поиск взять со страницы ответ.

Границу стоит провести сразу, потому что вокруг неё много продаваемого воздуха.

**Что проверяется здесь.** Не мешает ли страница сама себе: не закрыта ли
от сниппетов, не заблокированы ли краулеры ИИ-поисковиков в robots.txt,
есть ли на странице текст в исходном HTML, есть ли прямой ответ в первом
абзаце, размечены ли даты и автор, валиден ли JSON-LD. Это необходимые
условия, и они проверяются локально и детерминированно.

**Чего здесь нет и быть не может.** Обещания цитирований. По данным Ahrefs
на 75 000 брендов с видимостью в ИИ-поиске сильнее всего коррелируют
упоминания вне сайта (0,66–0,74), а количество страниц на сайте — 0,19.
76% цитат в AI Overviews — страницы из топ-10 обычной выдачи. То есть
попадание в ответ определяется работой за пределами файлов проекта.
Пакет делает первую половину и честно говорит, что вторая — не про код.

Отдельно про `llms.txt`: генератора нет намеренно. Google публично заявил,
что не поддерживает и не планирует, ни один движок не подтвердил
использование для ранжирования. Генерировать файл, который никто не читает,
значит продавать ученику ритуал.
"""

from __future__ import annotations

import json
import math
import os
import re
from collections import Counter, defaultdict

from .checks import is_shell
from .core import SENTENCE_SPLIT, tokenize
from .settings import display_width, text_volume
from .i18n import N_, tr
from .lazyre import lazy_re
from .subject import Said

CONFIG = {
    "answer_min": 40,           # символов в прямом ответе
    "answer_max": 320,
    "shell_words": 100,         # меньше слов при N скриптах — пустой JS-каркас
    "shell_scripts": 3,
    "long_paragraph": 900,      # символов без подзаголовка — плохо извлекается
    "template_answer_pages": 5,  # столько страниц с одним ответом — шаблон, а не совпадение
    "question_share": 0.3,      # доля вопросных подзаголовков, ниже которой стоит сказать
}

# Разгон вместо ответа. Первое предложение, начинающееся так, для ИИ-поиска
# пустое: цитировать нечего.
PREAMBLE = (
    "в этой статье", "в данной статье", "в этом материале", "мы рассмотрим",
    "давайте разберёмся", "давайте разберемся", "сегодня мы", "как известно",
    "ни для кого не секрет", "в современном мире",
    "in this article", "in this post", "in this blog post", "in this guide",
    "we will explore", "let's dive", "let's explore", "let us explore",
    "as we all know", "in today's", "welcome to",
    "in the ever-evolving", "in an ever-evolving", "in the ever-changing",
    # Тот же разгон на других языках: шаблонное вступление сгенерированной
    # статьи узнаётся по первым словам так же, как английское.
    "у цій статті", "в цій статті", "у сучасному світі",
    "in diesem artikel", "in diesem beitrag", "in diesem ratgeber", "in der heutigen",
    "dans cet article", "dans ce guide", "dans le monde d'aujourd'hui", "dans le monde actuel",
    "en este artículo", "en esta guía", "en el mundo actual", "en el mundo de hoy",
    "neste artigo", "neste guia", "no mundo atual", "no mundo de hoje",
    "in questo articolo", "in questa guida", "nel mondo di oggi",
    "w tym artykule", "w dzisiejszym świecie",
    "bu makalede", "bu yazıda", "bu rehberde", "günümüzün hızlı", "günümüz dünyasında",
    "في هذه المقالة", "في هذا المقال", "في عالم اليوم",
    "इस लेख में", "आज की तेज़", "आज के दौर में",
    "在本文中", "本文将", "在这篇文章中", "在當今", "在当今",
    "この記事では", "本記事では", "今日の目まぐるしい",
    "이 글에서는", "이번 글에서는", "이 기사에서는",
)
# Иероглифика пишется без пробелов: после «在本文中» сразу идёт следующее слово.
_NO_SPACES = lazy_re(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]$")


def _is_preamble(lowered: str) -> bool:
    """
    Начинается ли абзац с разгона. Фраза должна кончиться на границе слова:
    «in this post-pandemic market…» — не «in this post».
    """
    for phrase in PREAMBLE:
        if lowered.startswith(phrase):
            rest = lowered[len(phrase):len(phrase) + 1]
            if not rest or not (rest.isalnum() or rest == "-") or _NO_SPACES.search(phrase):
                return True
    # «Updated: in this article we will…» — подпись-ярлык перед тем же разгоном.
    label = re.match(r"[^\s:]{1,20}:\s+", lowered)
    return bool(label) and _is_preamble(lowered[label.end():])


# В ar/fa/ur используется U+061F: без него восемь вопросных заголовков
# выглядели как ноль. Это тот же вопросный знак, а не исключение из порога.
# Вопрос — это знак вопроса в конце или вопросительное слово. Где оно стоит,
# зависит от языка: в русском, английском, арабском, индонезийском — в начале
# («أين ستقيم», «Apa sebenarnya yang dilihat konsulat»), а в хинди, бенгали, фарси,
# китайском и японском — внутри фразы («दूतावास वास्तव में क्या देख रहा है»,
# «您将住在哪里»). Раньше слова знались только русские и английские, и на
# многоязычном сайте вопросы без «?» в половине языков не считались вопросами.
_Q_START = (
    "как|что|где|когда|почему|зачем|сколько|какой|какая|какие|какое|кто|можно ли|нужно ли|"
    "how|what|where|when|why|who|which|can|do|does|is|are|should|will|"
    "wie|was|wo|wann|warum|wer|welche|welcher|kann|muss|"
    "comment|quoi|où|quand|pourquoi|qui|quel|quelle|quels|est-ce|"
    "cómo|qué|dónde|cuándo|por qué|quién|cuál|cuánto|"
    "como|o que|onde|quando|por que|quem|qual|quanto|"
    "cosa|dove|perché|chi|quale|quanto|"
    "apa|apakah|bagaimana|mengapa|kenapa|kapan|bila|bilakah|di mana|siapa|berapa|adakah|"
    "nasıl|nerede|neden|hangi|ne kadar|nedir|kaç|"
    "скільки|як|що|де|коли|чому|навіщо|хто|який|яка|яке|які|чи|"
    "czy|ile|jak|co|gdzie|kiedy|dlaczego|kto|jaki|jaka|jakie|"
    "kolik|kde|kdy|proč|kdo|jaký|jaká|jaké|"
    "hoe|wat|waar|wanneer|waarom|welke|hoeveel|"
    "hur|vad|när|varför|vem|vilken|vilka|"
    "πόσο|πόση|πόσα|πώς|τι|πού|πότε|γιατί|ποιος|ποια|ποιο|"
    "combien|bao nhiêu|tại sao|làm sao|thế nào|ở đâu|khi nào|"
    "ما|ماذا|كيف|متى|أين|لماذا|كم|هل|"
    "کیا|چه|چگونه|چطور|کجا|چرا|آیا"
)
_INDIC = "\u0900-\u0dff\u0600-\u06ff"
_Q_INSIDE = (
    "क्या|कैसे|कब|कहाँ|कहां|क्यों|कौन|कितना|कितने|कितनी|"
    "কি|কী|কীভাবে|কিভাবে|কখন|কোথায়|কেন|কে|কত|"
    "کیسے|کب|کہاں|کیوں|کون|کتنا|کتنے|"
    "چه|چگونه|کجا|چرا|چند|"
    "bao nhiêu|như thế nào|tại sao|ở đâu|khi nào|là gì"
)
_Q_CJK = "什么|甚麼|哪里|哪裡|哪儿|哪个|怎么|怎样|如何|为什么|為什麼|多少|几|是否|吗|嗎|呢|何|どう|なぜ|いつ|どこ|だれ|誰|ですか|무엇|어떻게|언제|어디|왜|누구|얼마|나요"
# Тайский вопрос пишется без знака: вопросительное слово или частица внутри
# фразы, слова не разделены пробелами («ค่าวีซ่าเท่าไหร่»).
_Q_THAI = ("อะไร|เท่าไหร่|เท่าไร|ไหม|มั้ย|อย่างไร|ยังไง|แค่ไหน|ที่ไหน|เมื่อไหร่|เมื่อไร|"
           "ทำไม|ใคร|หรือไม่|หรือเปล่า")
QUESTION = lazy_re(
    # «How-to», «Что-то» — не вопрос: за словом не дефис.
    "^(?:" + _Q_START + ")(?![\\w" + _INDIC + "-])"
    "|(?<![\\w" + _INDIC + "])(?:" + _Q_INSIDE + ")(?![\\w" + _INDIC + "])"
    "|(?:" + _Q_CJK + "|" + _Q_THAI + ")"
    # Греческий вопросительный знак — `;` (U+037E при нормализации становится
    # им же); армянский `՞` стоит над словом, эфиопский — `፧`.
    "|[\u0370-\u03ff\u1f00-\u1fff]\\s?[;\u037e]\\s*$|\u055e|\u1367"
    # Турецкая частица в конце («iade edilir mi»), французская инверсия
    # («Le dépôt est-il remboursable»).
    "|(?<!\\w)(?:mı|mi|mu|mü)\\s*$|(?<=\\w)-(?:t-)?(?:il|elle|ils|elles|on)(?![\\w-])"
    "|[?？؟]\\s*$", re.I | re.U)

# Кто ходит за содержимым для ИИ-ответов и что теряется при блокировке.
AI_AGENTS = {
    "oai-searchbot": N_("ChatGPT не покажет страницу в ответах своего поиска"),
    "gptbot": N_("OpenAI не будет использовать страницу для обучения (на показ в поиске это не влияет)"),
    "chatgpt-user": N_("ChatGPT не сможет открыть страницу по прямой просьбе пользователя"),
    "perplexitybot": N_("Perplexity не проиндексирует страницу"),
    "claudebot": N_("Anthropic не будет использовать страницу"),
    "claude-searchbot": N_("Claude не покажет страницу в ответах с поиском"),
    # Google-Extended — не только обучение: тот же запрет закрывает страницу для
    # ответов приложений Gemini и для grounding (Gemini API, Vertex AI). Поиск
    # Google и AI Overviews он не трогает — их ведёт Googlebot.
    "google-extended": N_("Gemini не будет использовать страницу ни для обучения, ни для "
                          "ответов с опорой на источники (приложения Gemini, grounding в "
                          "Gemini API и Vertex AI); на Google Поиск и AI Overviews не влияет"),
    "yandexadditional": N_("Алиса AI (ассистент Яндекса) не будет брать материалы страницы "
                           "в свои ответы; на поиск Яндекса не влияет"),
    "mistralai-index": N_("Mistral не покажет страницу в ответах с поиском"),
    "mistralai-training": N_("Mistral не будет использовать страницу для обучения"),
    "applebot-extended": N_("Apple Intelligence не будет использовать страницу"),
    "bingbot": N_("Bing не проиндексирует страницу — а вместе с ним Copilot"),
    "claude-user": N_("Claude не сможет открыть страницу по прямой просьбе пользователя"),
    "perplexity-user": N_("Perplexity не сможет открыть страницу по прямой просьбе пользователя"),
    "ccbot": N_("Common Crawl не возьмёт страницу в свой набор (им пользуются многие модели)"),
    "bytespider": N_("ByteDance не будет использовать страницу"),
    "amazonbot": N_("Amazon не будет использовать страницу"),
    "meta-externalagent": N_("Meta не будет использовать страницу для обучения"),
}

# Закрытие этих ботов убирает страницу из поиска или из ответов с поиском —
# это потеря трафика, а не решение про обучение. Важность записана здесь, а не
# выводится из текста сообщения: раньше она искалась по русскому слову внутри
# уже переведённой строки, и в английском выводе все четыре были «инфо».
AI_SEARCH_AGENTS = {"oai-searchbot", "perplexitybot", "claude-searchbot", "bingbot",
                    "mistralai-index"}
# Эти запреты не трогают обычный поиск, но убирают сайт из ответов ассистента:
# Gemini (Google-Extended) и Алисы AI (YandexAdditional). Это уже не только
# решение про обучение, но и не потеря поиска — поэтому «внимание».
AI_ANSWER_AGENTS = {"google-extended", "yandexadditional"}


def _robots_aliases() -> dict:
    """
    {другое имя в robots.txt: основное}: из `aliases` в bots.json.

    Яндекс документирует и `YandexAdditional`, и `YandexAdditionalBot`; запрет
    для любого из них убирает материалы из ответов Алисы AI за 2–14 дней
    (https://yandex.ru/support/webmaster/ru/adding-site/indexing-prohibition).
    Раньше группа `User-agent: YandexAdditionalBot` не узнавалась вовсе.
    """
    from . import refdata
    found = {}
    for bot in refdata.load("bots.json").get("bots") or ():
        main = bot.get("token") or str(bot.get("name") or "").lower()
        for alias in bot.get("aliases") or ():
            found[str(alias).lower()] = main
    return found


# Другие имена тех же агентов в robots.txt. Ключи `rules` из `parse_robots`
# не переписываются: имя группы остаётся таким, каким его написал сайт.
ROBOTS_ALIASES = _robots_aliases()


def _agent_entries(rules: dict, agent: str) -> list:
    """Группы агента: своя и групп с его другими именами (`YandexAdditionalBot`)."""
    names = [agent] + sorted(a for a, main in ROBOTS_ALIASES.items() if main == agent)
    return [(name, rules[name]) for name in names if rules.get(name)]


# Опечатки, которые парсер Google принимает за настоящие директивы.
_FIELD_TYPOS = {"dissallow": "disallow", "dissalow": "disallow", "disalow": "disallow",
                "diasllow": "disallow", "disallaw": "disallow",
                "useragent": "user-agent", "user agent": "user-agent",
                "site-map": "sitemap"}


def read_robots(path: str) -> dict:
    """
    Разбирает robots.txt проекта: какие агенты что запрещают.
    Пакет не читал его вовсе, хотя `Disallow` — классическая причина
    «страниц нет в индексе», которую ищут неделями.
    """
    from .core import read_text, SourceError

    if not path:
        return {"found": False, "rules": {}, "sitemaps": []}
    if os.path.isdir(path) and os.path.isfile(path + ".body"):
        # Маршрут Next.js `robots.txt/` с ответом рядом — тот же поиск, что
        # без --robots (`portfolio.build_file`): явный путь не должен терять
        # все находки по robots.txt.
        path = path + ".body"
    if os.path.isdir(path):
        return {"found": False, "error": tr("{a0} — это каталог, а нужен файл", a0=path),
                "rules": {}, "sitemaps": []}
    if not os.path.exists(path):
        return {"found": False, "error": tr("файла {a0} нет", a0=path),
                "rules": {}, "sitemaps": []}
    try:
        text, _ = read_text(path)
    except SourceError as exc:
        return {"found": False, "error": str(exc), "rules": {}, "sitemaps": []}
    return parse_robots(text)


def parse_content_signal(value: str) -> dict:
    """
    `search=yes, ai-train=no, use=reference` → {"search": "yes", "ai-train": "no",
    "use": "reference"}. Ключи и значения — в нижнем регистре; незнакомые ключи
    сохраняются как есть: формат расширяется (`use` Cloudflare добавил в 2026).
    """
    found = {}
    for part in (value or "").split(","):
        key, sep, val = part.partition("=")
        key, val = key.strip().lower(), val.strip().lower()
        if sep and key and val:
            found[key] = val
    return found


def parse_robots(text: str) -> dict:
    """
    Текст robots.txt → {"found", "rules", "sitemaps", "signals"}.

    `signals` — строки `Content-Signal` (Content Signals Policy, Cloudflare,
    сентябрь 2025) по группам User-agent: {"*": {"search": "yes", "ai-train": "no"}}.
    Как Disallow, строка относится к группе, в которой стоит; до первого
    User-agent она не относится ни к кому.
    """
    rules, sitemaps, signals = {}, [], {}
    # Сведения для проверок Яндекса (`check_robots_yandex`). Ключи новые, смысл
    # прежних не меняется.
    clean_params, unsupported, cyrillic = [], [], []
    current = []
    previous_was_agent = False
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if line and _CYRILLIC.search(line):
            cyrillic.append(number)
        if not line:
            # RFC 9309 и парсер Google пропускают пустые строки и строки из
            # одного комментария: `User-agent: Googlebot`, пустая строка,
            # `User-agent: *` — одна группа, а не Googlebot без правил.
            continue
        has_colon = ":" in line
        if has_colon:
            field, _, value = line.partition(":")
        else:
            # `Disallow /` без двоеточия Google читает как `Disallow: /`,
            # если в строке ровно два слова.
            words = line.split()
            field, value = (words[0], words[1]) if len(words) == 2 else (line, "")
        field, value = field.strip().lower(), value.strip()
        field = _FIELD_TYPOS.get(field, field)
        if field == "user-agent":
            if not previous_was_agent:
                current = []
            # `Googlebot/2.1` — тот же Googlebot: важно имя, а не версия.
            current.append((value.lower().split("/")[0].split() or [""])[0])
            previous_was_agent = True
            for agent in current:
                rules.setdefault(agent, {"disallow": [], "allow": []})
        elif field in ("disallow", "allow"):
            previous_was_agent = False
            # Правило до первого User-agent не входит ни в одну группу —
            # RFC 9309 и Google его не применяют.
            for agent in current:
                rules.setdefault(agent, {"disallow": [], "allow": []})
                rules[agent][field].append(value)
        elif field == "sitemap":
            previous_was_agent = False
            # Пустой или относительный Sitemap ничего не объявляет: Google
            # принимает только полный адрес.
            if "://" in value:
                sitemaps.append(value)
        elif field == "content-signal":
            previous_was_agent = False
            parsed = parse_content_signal(value)
            for agent in current:
                if parsed:
                    signals.setdefault(agent, {}).update(parsed)
        else:
            # Crawl-delay, Host, Clean-param и любая другая директива тоже
            # закрывают перечисление агентов. Без этого `Crawl-delay` между
            # двумя `User-agent` склеивал группы, и запрет для одного бота
            # читался как «сайт закрыт целиком» — на типовом robots рунета.
            previous_was_agent = False
            if field == "clean-param":
                # Clean-param у Яндекса межсекционная: действует, где бы ни
                # стояла (https://yandex.ru/support/webmaster/ru/robot-workings/clean-param).
                clean_params.append({"line": number, "value": value})
            elif has_colon and field:
                unsupported.append({"line": number, "field": field})
    return {"found": True, "rules": rules, "sitemaps": sitemaps, "signals": signals,
            "clean_params": clean_params, "unsupported": unsupported,
            "cyrillic": cyrillic, "size": len(text.encode("utf-8"))}


# `/`, `/*` и `/$` запрещают весь сайт. Строгое сравнение с «/» пропускало
# полный запрет, записанный вторым способом.
# `/$` сюда не входит: это ровно главная страница, а не весь сайт. Раньше
# `Allow: /$` считалось разрешением всего и гасило находку о полном запрете.
_BLOCK_ALL = {"/", "/*", "/*$"}


def _blocks_everything(entry: dict) -> bool:
    disallow = {d.strip() for d in (entry.get("disallow") or [])}
    allow = {a.strip() for a in (entry.get("allow") or [])}
    # `Allow: *` равен по длине `Disallow: /` и побеждает: открыто всё.
    return bool(disallow & _BLOCK_ALL) and not (allow & (_BLOCK_ALL | {"*", "*$"}))


def _site_closed(robots: dict, agent: str = "googlebot", pages=None) -> bool:
    """
    Агенту закрыт весь сайт: `Disallow: /`, и ни одна открытая страница сборки,
    кроме главной, не пропущена каким-нибудь Allow. Robots.txt списком
    разрешённых разделов (`Disallow: /` и `Allow: /rent/`) — не полный запрет:
    по правилу самого длинного совпадения такие страницы открыты.
    """
    from urllib.parse import urlsplit
    from .publish import indexable
    if not _blocks_everything(_robots_group(robots, agent)):
        return False
    for page in pages or ():
        parts = urlsplit(page.url)
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        if path != "/" and indexable(page) and not blocking_rule(robots, path, agent):
            return False
    return True


def _search_bot_closed(entry: dict) -> bool:
    """
    Бот ИИ-поиска закрыт целиком: `Disallow: /` и ни одного Allow, которое
    открыло бы хоть что-то. `Disallow: /` с `Allow: /rent/` — частичный
    запрет: по правилу самого длинного совпадения такие страницы открыты,
    и считать их надо по сборке, а не объявлять бота закрытым.
    """
    return _blocks_everything(entry) and not any(
        a.strip() for a in (entry.get("allow") or []))


# Поисковики, у которых бывает своя группа правил в robots.txt.
# YandexComBot и YaComBot — роботы Яндекса для нерусскоязычного сегмента
# (https://yandex.ru/support/webmaster/ru/robot-workings/check-yandex-robots).
_SEARCH_ENGINES = ("googlebot", "bingbot", "yandex", "yandexbot", "duckduckbot",
                   "baiduspider", "slurp", "applebot", "yandexcombot", "yacombot")

_CYRILLIC = lazy_re(r"[\u0400-\u04ff\u0500-\u052f]")


_PCT = lazy_re(r"%[0-9a-fA-F]{2}")


def _robots_norm(text: str) -> str:
    """
    Правило и адрес в одной записи: не-ASCII — в UTF-8 %XX, `%d0` — `%D0`.

    `Disallow: /каталог/` и `Disallow: /%d0%ba…` Google читает так же, как
    `/%D0%BA…`; без этого robots.txt нелатинского сайта не совпадал ни с одним
    адресом, и закрытый раздел выглядел открытым.
    """
    from urllib.parse import quote
    text = _PCT.sub(lambda m: m.group(0).upper(), text)
    if text.isascii():
        return text
    return "".join(ch if ch.isascii() else quote(ch, safe="") for ch in text)


def _robots_pattern(rule: str):
    """Правило robots.txt по правилам Google: `*` — что угодно, `$` — конец адреса."""
    rule = _robots_norm(rule)
    anchored = rule.endswith("$")
    body = rule[:-1] if anchored else rule
    from .core import _Glob
    return _Glob(body, anchored)


def _robots_group(robots: dict, agent: str = "googlebot") -> dict:
    """Своя группа агента сильнее общей `*`: Google читает только одну."""
    rules = robots.get("rules") or {}
    return rules.get(agent) or rules.get("*") or {}


def robots_allows(robots: dict, path: str, agent: str = "googlebot") -> bool:
    """Пускает ли robots.txt агента по адресу."""
    return not blocking_rule(robots, path, agent)


def blocking_rule(robots: dict, path: str, agent: str = "googlebot") -> str:
    """
    Правило Disallow, которое закрывает адрес, или пустая строка. Самое
    длинное совпавшее правило побеждает; при равной длине — Allow. Пустой
    `Disallow:` не запрещает ничего.
    """
    group = _robots_group(robots, agent)
    path = _robots_norm(path)
    best, verdict = -1, True
    for field, allowed in (("disallow", False), ("allow", True)):
        for rule in group.get(field) or ():
            rule = rule.strip()
            if not rule:
                continue
            if _robots_pattern(rule).match(path):
                # Длина считается в той же записи, в которой сравнивается:
                # `/каталог/` и `/%D0%BA…/` — одно правило одной длины.
                length = len(_robots_norm(rule))
                if length > best or (length == best and allowed):
                    best, verdict = length, ("" if allowed else rule)
    return "" if verdict is True else verdict


def blocked_urls(pages: list, robots: dict) -> set:
    """
    Страницы, которые robots.txt не пускает обходить: их ссылок поисковик не
    читает. Полный запрет сайта — отдельная находка, а не тысяча закрытых.
    """
    from urllib.parse import urlsplit
    if not robots.get("found") or _site_closed(robots, "googlebot", pages):
        return set()
    found = set()
    for page in pages:
        parts = urlsplit(page.url)
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        if blocking_rule(robots, path):
            found.add(page.url)
    return found


def check_blocked_pages(pages: list, robots: dict) -> list:
    """
    Страницы сборки, которые robots.txt не пускает обходить.

    `Disallow: /compare/` при шестидесяти таких страницах в sitemap пакет
    пропускал: правила он разбирал, но смотрел только на `Disallow: /`.
    Страница, закрытая обходом, в индекс не попадёт с текстом — поисковик его
    не прочитает, а noindex на ней не увидит. Закрытую noindex страницу и
    полный запрет сайта (о нём отдельная находка) здесь не повторяем.
    """
    from urllib.parse import urlsplit
    from .publish import indexable
    if not robots.get("found"):
        return []
    issues = _search_agents_partly_blocked(pages, robots)
    if _site_closed(robots, "googlebot", pages):
        return issues
    for page in sorted(pages, key=lambda p: p.url):
        if not indexable(page):
            continue
        parts = urlsplit(page.url)
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        verdict = blocking_rule(robots, path)
        if verdict:
            issues.append(("critical", page.url, "robots-blocks-page",
                           tr("robots.txt не пускает поисковик на страницу (правило "
                              "«Disallow: {a0}») — текст он не прочитает, ссылки и sitemap "
                              "ведут сюда зря", a0=verdict)))
    return issues


def _search_agents_partly_blocked(pages: list, robots: dict) -> list:
    """
    Своя группа ИИ-поиска или Bingbot с частичным запретом (`Disallow: /rent/`).

    Полный запрет такого бота — находка `check_robots`; частичный не замечался
    вовсе, хотя раздел каталога так же пропадает из ответов ChatGPT или Bing.
    Считаются открытые страницы сборки, которые Googlebot обходит, а этот бот
    — нет. Одна находка на бота: правило одно, а страниц может быть тысячи.
    Закрыта половина открытых страниц и больше — критично, меньше —
    предупреждение: служебный раздел часто закрывают намеренно.
    """
    from urllib.parse import urlsplit
    from .publish import indexable
    rules = robots.get("rules") or {}
    open_pages = [p for p in pages if indexable(p)]
    # Googlebot закрыт целиком — постраничных находок нет, и вычитать его
    # страницы нечего: иначе частичный запрет ChatGPT всплывал бы только
    # после того, как починят Googlebot.
    google_closed = _site_closed(robots, "googlebot", pages)
    issues = []
    for agent in sorted(AI_SEARCH_AGENTS):
        # Бот без своей группы следует `*`. Когда у Googlebot группа своя,
        # запрет под звёздочкой закрывает раздел только для этих ботов, и
        # больше о нём не скажет никто.
        entry = rules.get(agent) or (rules.get("*") if rules.get("googlebot") else None)
        if not entry or _search_bot_closed(entry):
            continue
        blocked = Counter()
        for page in open_pages:
            parts = urlsplit(page.url)
            path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
            rule = blocking_rule(robots, path, agent)
            if rule and (google_closed or not blocking_rule(robots, path)):
                blocked[rule] += 1
        n = sum(blocked.values())
        if not n:
            continue
        rule = blocked.most_common(1)[0][0]
        level = "critical" if 2 * n >= len(open_pages) else "warning"
        issues.append((level, "robots.txt", "ai-crawler-blocked",
                       tr("{a0} не пускают на {a1} из {a2} открытых страниц (правило "
                          "«Disallow: {a3}»): {a4}", a0=agent, a1=n, a2=len(open_pages),
                          a3=rule, a4=tr(AI_AGENTS[agent]))))
    return issues


def check_robots(robots: dict, pages=None) -> list:
    """Находки по robots.txt: кого закрыли и что из-за этого теряется."""
    issues = []
    if not robots.get("found"):
        if robots.get("error"):
            issues.append(("warning", "robots.txt", "robots-unreadable",
                           tr("robots.txt не прочитан: {a0}", a0=robots['error'])))
        else:
            issues.append(("info", "robots.txt", "no-robots",
                           tr("robots.txt не найден — это не ошибка, но и не контроль: передай путь через --robots, чтобы проверить")))
        return issues

    rules = robots.get("rules") or {}
    star_closed = "*" in rules and _site_closed(robots, "*", pages)
    if star_closed:
        # Своя группа сильнее общей: `Googlebot` с `Allow: /` сайт видит, что
        # бы ни стояло под звёздочкой.
        allowed = sorted(a for a in _SEARCH_ENGINES
                         if a in rules and not _blocks_everything(rules[a]))
        if allowed:
            # Открыт только Яндекс, а Googlebot следует `*` — Google сайт не
            # видит, и это критично, как и своя группа Googlebot с `Disallow: /`.
            level = "warning" if "googlebot" in allowed else "critical"
            issues.append((level, "robots.txt", "robots-blocks-all",
                           tr("Disallow: / для всех агентов, кроме {a0} — остальные поисковики "
                              "и ИИ-поиск сайт не видят", a0=", ".join(allowed))))
        else:
            issues.append(("critical", "robots.txt", "robots-blocks-all",
                           tr("Disallow: / для всех агентов — сайт закрыт от всех поисковиков целиком")))
        if (_yandex_in_scope(robots) and not rules.get("yandexcombot")
                and not {"yandex", "yandexbot"} & set(allowed)):
            # YandexComBot по справке Яндекса правил `User-agent: *` не
            # соблюдает: звёздочка его не закрывает. Фраза добавляется, только
            # когда robots.txt пишет о Яндексе, — прежний вывод не меняется.
            level, where, code, message = issues[-1]
            issues[-1] = (level, where, code, message + tr(
                ". YandexComBot (робот Яндекса для нерусскоязычного сегмента) правил "
                "`User-agent: *` не соблюдает: чтобы закрыть сайт и от него, нужна своя "
                "группа `User-agent: YandexComBot`"))
    elif "googlebot" in rules and _site_closed(robots, "googlebot", pages):
        # Своя группа Googlebot с `Disallow: /` закрывает сайт от Google, даже
        # если под звёздочкой всё открыто. Раньше об этом молчали все три
        # проверки: постраничные оставляли полный запрет этой, а эта смотрела
        # только на `*`.
        issues.append(("critical", "robots.txt", "robots-blocks-all",
                       tr("Disallow: / для Googlebot — Google не обходит сайт целиком")))
    # Своя группа Яндекса, Applebot и других поисковиков с `Disallow: /`:
    # Googlebot и Bingbot сказаны выше и ниже, остальные молчали.
    others = sorted(a for a in _SEARCH_ENGINES
                    if a not in ("googlebot", "bingbot") and rules.get(a)
                    and not star_closed and _site_closed(robots, a, pages))
    if others:
        issues.append(("warning", "robots.txt", "robots-blocks-all",
                       tr("Disallow: / для {a0} — сайт закрыт от этих поисковиков",
                          a0=", ".join(others))))
    for agent, why in sorted(AI_AGENTS.items()):
        entry = rules.get(agent)
        search = agent in AI_SEARCH_AGENTS
        if agent == "yandexadditional":
            # Своя находка, а не ещё одна `ai-crawler-blocked`: запрет
            # касается одного ассистента, у которого свой рынок, и чинится
            # одной строкой. Общая находка за этого бота не выдаётся —
            # одно правило не считается дважды. `YandexAdditionalBot` —
            # то же имя (ROBOTS_ALIASES).
            closed = [name for name, group in _agent_entries(rules, agent)
                      if _blocks_everything(group)]
            if agent in closed:
                issues.append(("warning", "robots.txt", "yandex-additional-blocked",
                               tr("robots.txt закрывает YandexAdditional: Алиса AI не возьмёт "
                                  "материалы сайта в свои ответы; на поиск Яндекса не влияет")))
            elif closed:
                issues.append(("warning", "robots.txt", "yandex-additional-blocked",
                               tr("robots.txt закрывает {a0}: Алиса AI не возьмёт материалы "
                                  "сайта в свои ответы; на поиск Яндекса не влияет",
                                  a0="YandexAdditionalBot")))
            continue
        if entry and (_search_bot_closed(entry) if search else _blocks_everything(entry)):
            level = ("critical" if search
                     else "warning" if agent in AI_ANSWER_AGENTS else "info")
            issues.append((level, "robots.txt", "ai-crawler-blocked",
                           tr("{a0} закрыт: {a1}", a0=agent, a1=tr(why))))
    issues += check_content_signals(robots, pages)
    issues += check_robots_yandex(robots)
    if not robots.get("sitemaps"):
        issues.append(("info", "robots.txt", "robots-no-sitemap",
                       tr("в robots.txt не указан Sitemap — строка `Sitemap: https://…/sitemap.xml` стоит копейки")))
    return issues


def _yandex_in_scope(robots: dict) -> bool:
    """robots.txt пишет о Яндексе: группа какого-то его робота или Clean-param."""
    names = set(robots.get("rules") or {})
    return bool(robots.get("clean_params")) or any(
        n.startswith("yandex") or n == "yacombot" for n in names)


# Директивы, которые Яндекс перечисляет как поддерживаемые
# (https://yandex.ru/support/webmaster/ru/controlling-robot/robots-txt).
YANDEX_DIRECTIVES = ("user-agent", "disallow", "allow", "sitemap", "clean-param")
# Предел размера robots.txt у Яндекса: 500 КБ. Файл, который не соответствует
# требованиям, Яндекс считает разрешающим всё.
YANDEX_ROBOTS_LIMIT = 500 * 1024
# Clean-param: `p0[&p1&p2&..&pn] [path]`, в префиксе пути только
# `A-Za-z0-9.-/*_`, правило не длиннее 500 символов
# (https://yandex.ru/support/webmaster/ru/robot-workings/clean-param).
CLEAN_PARAM_LIMIT = 500
_CLEAN_PARAM_PATH = lazy_re(r"^[A-Za-z0-9./*_-]+$")
# Метки, которые Яндекс по той же справке удаляет сам: правило только из них
# ничего не добавляет.
_AUTO_DROPPED = frozenset({"ysclid", "yrclid"})


# Как директивы пишутся обычно: в находке имя узнаётся легче.
_DIRECTIVE_NAMES = {"host": "Host", "crawl-delay": "Crawl-delay", "request-rate": "Request-rate",
                    "visit-time": "Visit-time", "noindex": "Noindex"}


def _auto_dropped(param: str) -> bool:
    param = param.lower()
    return param in _AUTO_DROPPED or param.startswith("utm_")


def clean_param_problem(value: str) -> str:
    """Что не так со строкой Clean-param, или пустая строка."""
    parts = (value or "").split()
    if not parts:
        return tr("нет ни одного параметра")
    if len(value) > CLEAN_PARAM_LIMIT:
        return tr("правило длиннее {a0} символов", a0=CLEAN_PARAM_LIMIT)
    if len(parts) > 2:
        return tr("после параметров и префикса пути есть лишнее: «{a0}»", a0=" ".join(parts[2:]))
    if any(not p for p in parts[0].split("&")):
        return tr("пустой параметр между знаками `&`")
    if len(parts) == 2 and not _CLEAN_PARAM_PATH.match(parts[1]):
        return tr("в префиксе пути «{a0}» есть символы кроме A-Za-z0-9.-/*_", a0=parts[1])
    return ""


def check_robots_yandex(robots: dict) -> list:
    """
    Что в robots.txt Яндекс читает не так, как ждёт автор.

    `robots-yandex-unsupported` (инфо) — файл больше 500 КБ, кириллица в
    правилах, директивы, которых Яндекс не называет поддерживаемыми (Host,
    Crawl-delay…); `robots-clean-param-invalid` — Clean-param не по синтаксису;
    `robots-clean-param-redundant` — Clean-param только из utm_*, ysclid и
    yrclid, которые Яндекс удаляет сам. Content-Signal здесь не называется:
    это пожелание для ИИ-краулеров, о нём свои находки.
    """
    if not robots.get("found"):
        return []
    issues = []
    size = robots.get("size") or 0
    if size > YANDEX_ROBOTS_LIMIT:
        issues.append(("info", "robots.txt", "robots-yandex-unsupported",
                       tr("robots.txt весит {a0} КБ, больше предела Яндекса в 500 КБ: по "
                          "справке Яндекса файл, который не соответствует требованиям, "
                          "считается разрешающим всё", a0=size // 1024)))
    lines = robots.get("cyrillic") or []
    if lines:
        issues.append(("info", "robots.txt", "robots-yandex-unsupported",
                       tr("кириллица в robots.txt (строки {a0}): Яндекс запрещает её в файле — "
                          "домены пишутся в Punycode, адреса в процентной кодировке (%D0%BA…)",
                          a0=", ".join(str(n) for n in lines[:10]))))
    fields = sorted({_DIRECTIVE_NAMES.get(u["field"], u["field"])
                     for u in robots.get("unsupported") or ()
                     if u.get("field") not in YANDEX_DIRECTIVES + ("content-signal",)})
    if fields:
        issues.append(("info", "robots.txt", "robots-yandex-unsupported",
                       tr("директивы {a0}: Яндекс не называет их среди поддерживаемых "
                          "(User-agent, Disallow, Allow, Sitemap, Clean-param)",
                          a0=", ".join(fields))))
    redundant = []
    for item in robots.get("clean_params") or ():
        problem = clean_param_problem(item["value"])
        if problem:
            issues.append(("warning", "robots.txt", "robots-clean-param-invalid",
                           tr("строка {a0}, Clean-param «{a1}»: {a2}",
                              a0=item["line"], a1=item["value"][:80], a2=problem)))
            continue
        params = item["value"].split()[0].split("&")
        if all(_auto_dropped(p) for p in params):
            redundant.append(str(item["line"]))
    if redundant:
        issues.append(("info", "robots.txt", "robots-clean-param-redundant",
                       tr("Clean-param (строки {a0}) перечисляет только utm_*, ysclid или "
                          "yrclid — такие метки Яндекс удаляет сам, правило ничего не "
                          "добавляет", a0=", ".join(redundant))))
    return issues


def _signal_agents(robots: dict, key: str, candidates, pages=None) -> list:
    """
    Группы, где `Content-Signal` ставит `key=no`: `*` и названные `candidates`.
    Агент, которому Disallow уже закрыл всё, пропускается — о нём сказали
    `robots-blocks-all` или `ai-crawler-blocked`, второй раз не нужно.
    """
    rules = robots.get("rules") or {}
    found = []
    for agent, signal in sorted((robots.get("signals") or {}).items()):
        if signal.get(key) != "no" or (agent != "*" and agent not in candidates):
            continue
        if agent == "*":
            if _site_closed(robots, "*", pages):
                continue
        elif _blocks_everything(rules.get(agent) or {}):
            continue
        found.append(agent)
    return found


def check_content_signals(robots: dict, pages=None) -> list:
    """
    Находки по строкам `Content-Signal` в robots.txt.

    `search=no` — просьба не строить поисковый индекс по сайту: это ошибка,
    если сайт хочет трафик. `ai-input=no` — просьба не брать материалы в ответы
    ИИ (RAG, grounding, ИИ-ответы поиска): для видимости в ИИ-поиске это то же,
    что закрыть его ботов. `ai-train=no` — решение про обучение, не находка
    (см. `content_signal_notes`). Сигналы — пожелание, а не запрет: соблюдают
    их краулеры, которые на это согласились.
    """
    if not robots.get("found") or not robots.get("signals"):
        return []
    issues = []
    search = _signal_agents(robots, "search",
                            set(_SEARCH_ENGINES) | AI_SEARCH_AGENTS, pages)
    if search:
        level = ("critical" if {"*", "googlebot", "bingbot"} & set(search)
                 else "warning")
        issues.append((level, "robots.txt", "content-signal-blocks-search",
                       tr("Content-Signal для User-agent: {a0} — search=no: сайт просит не "
                          "строить по нему поисковый индекс и не показывать его в "
                          "результатах поиска. Если запрет задуман только для ИИ, нужен "
                          "search=yes и ai-train=no или ai-input=no", a0=", ".join(search))))
    answers = _signal_agents(robots, "ai-input", set(AI_AGENTS) | set(ROBOTS_ALIASES), pages)
    if answers:
        level = ("critical" if "*" in answers or AI_SEARCH_AGENTS & set(answers)
                 else "warning")
        issues.append((level, "robots.txt", "content-signal-blocks-ai-answers",
                       tr("Content-Signal для User-agent: {a0} — ai-input=no: сайт просит не "
                          "брать его материалы в ответы ИИ (RAG, grounding, ИИ-ответы "
                          "поиска). Краулеры, которые соблюдают Content Signals, не возьмут "
                          "страницы в ответы — для ИИ-поиска это то же, что закрыть его "
                          "ботов", a0=", ".join(answers))))
    return issues


def content_signal_notes(robots: dict) -> list:
    """
    Заметки, а не находки: `ai-train=no` (запрет обучения на поиск и ответы
    не влияет) и `use=…` — расширение формата, которое Cloudflare испытывает
    с 2026 года.
    """
    signals = (robots or {}).get("signals") or {}
    notes = []
    train = sorted(a for a, s in signals.items() if s.get("ai-train") == "no")
    if train:
        notes.append(tr("Content-Signal для User-agent: {a0} — ai-train=no: сайт запрещает "
                        "обучать на нём модели. На поиск и ответы ИИ этот сигнал не "
                        "влияет", a0=", ".join(train)))
    uses = sorted((a, s["use"]) for a, s in signals.items() if s.get("use"))
    if uses:
        notes.append(tr("Content-Signal use ({a0}) — расширение формата, которое Cloudflare "
                        "пока испытывает: immediate — ничего не хранить, reference — "
                        "индекс, цитата и ссылка, full — пересказ и воспроизведение. "
                        "Соблюдают его не все краулеры",
                        a0=", ".join(f"{a}: use={u}" for a, u in uses)))
    return notes


def _first_sentence(text: str) -> str:
    # После «。» пробела нет: китайский абзац был одним предложением целиком.
    parts = SENTENCE_SPLIT.split((text or "").strip(), maxsplit=1)
    return parts[0] if parts else ""


# После слова должна идти дата, имя или «by/on»: «By law, a deposit…»,
# «Written permission is required…» и «Updated: in this article we will…» —
# обычные первые фразы, а не подпись. Раньше их выбрасывали как дату, и
# оценивался второй абзац.
_UPPER = "A-ZÀ-ÖØ-ÞА-ЯЁ"
_DATELINE = lazy_re(
    r"^\s*(?:(?i:(?:last\s+)?(?:updated|published|posted|modified|reviewed|written|"
    r"обновлено|опубликовано|дата|автор|aktualisiert|veröffentlicht|mis à jour|publié|"
    r"actualizado|publicado))(?:\s*:)?\s+(?:(?i:by|on|am|le|el|em|от)\b|\d|[" + _UPPER + r"])"
    r"|(?i:by)\s+[" + _UPPER + r"])")
_DATE_ONLY = lazy_re(
    r"^[\s\d.,/:\-–—·|]*(?:[A-Za-zА-Яа-яЁё]+[\s\d.,/:\-–—·|]*){0,4}$")


_BY_MONTH = lazy_re(r"\s*by\s+(?:january|february|march|april|may|june|july|august|"
                       r"september|october|november|december)\b", re.I)


def _is_dateline(text: str) -> bool:
    """Строка даты или подписи над статьёй: короткая и про время, а не про суть."""
    text = text.strip()
    if len(text) > 100:
        return False
    if _DATELINE.match(text):
        # «By September 2026, every landlord must register…» — фраза, а не
        # подпись: «by» перед месяцем — срок, а не автор, а в подписи почти
        # нет слов со строчной буквы.
        if _BY_MONTH.match(text):
            return False
        return sum(1 for w in re.findall(r"[^\W\d_]+", text) if w[0].islower()) < 8
    if re.search(r"\d{4}", text) and _DATE_ONLY.match(text) and len(text) < 40:
        return True
    # «فريق التحرير · آخر تحديث 5 ديسمبر 2026 · 3 دقائق قراءة» — та же подпись на языке,
    # которого нет в списке слов: части через точку-разделитель, одна из них с
    # годом, и ни одного законченного предложения.
    parts = [p for p in _BYLINE_SEP.split(text) if p.strip()]
    return (len(parts) >= 2 and not _SENTENCE_END.search(text)
            and any(re.search(r"(?<!\d)(?:19|20)\d\d(?!\d)", p) and len(p) <= 50 for p in parts))


_BYLINE_SEP = lazy_re(r"\s[·•|]\s")
_SENTENCE_END = lazy_re(r"[.!?…؟۔।](?=\s|$)|[。！？]")


def _is_pointer(text: str, anchors) -> bool:
    """
    Строка-указатель: «Общий гид: <ссылка>» — подпись и ссылка, без
    предложения. На живом каталоге она стояла над ответом, и первым абзацем
    считалась она, а не сам ответ.
    """
    if len(text) > 160:
        return False
    # Вопрос в самой ссылке («Гид: как заполнить форму?») — её название, а
    # точка в ней или до неё — уже предложение.
    return any(len(a) >= 8 and len(a) >= 0.3 * len(text) and text.endswith(a)
               and not _SENTENCE_END.search(text[:len(text) - len(a)])
               and not a.endswith((".", "。", "।", "۔"))
               for a in anchors)


def answer_paragraph(page) -> str:
    """
    Абзац, который читается как ответ страницы: первый не короче двадцати
    знаков, не подпись с датой и не строка-указатель. Если кроме указателей
    ничего нет, ответом считается первый из них. Нет абзацев — пустая строка.
    """
    found = [p for p in (page.paragraphs or []) if len(p) > 20 and not _is_dateline(p)]
    anchors = {a.strip() for a in getattr(page, "anchors", None) or ()}
    return next((p for p in found if not _is_pointer(p.strip(), anchors)),
                found[0] if found else "")


def check_answer(page, cfg: dict = None) -> list:
    """
    Прямой ответ в первом абзаце.

    Semrush на 304 805 цитируемых URL: ясность и суммаризация — сильнейший
    контентный фактор цитируемости (+32,8%). Практически это значит,
    что первый абзац должен отвечать на запрос, а не разгоняться.
    """
    cfg = {**CONFIG, **(cfg or {})}
    # Строка «Updated September 2026» или «Published 12 March · 5 min read»
    # перед первым абзацем — не ответ: на 98% страниц каталога первым
    # абзацем бралась она, и `answer-short` закрывал собой `answer-preamble`.
    first = answer_paragraph(page)
    if not first:
        return [("warning", page.url, "no-answer",
                 tr("не нашёл ни одного абзаца — цитировать нечего"))]
    issues = []
    # Типографский апостроф — тот же апостроф: «Let’s dive» не узнавалось.
    # Кавычки любого вида («“„‹) и эмодзи перед разгоном его не отменяют.
    lowered = re.sub(r"^[\W_]+", "", first.lower()).replace("’", "'").replace("‘", "'")
    # Иероглиф несёт столько же, сколько два-три латинских знака: пороги
    # меряются шириной, а в сообщении стоят в знаках этого абзаца.
    scale = min(1.0, len(first) / max(1, display_width(first)))
    answer_min = round(cfg["answer_min"] * scale)
    answer_max = round(cfg["answer_max"] * scale)
    if _is_preamble(lowered):
        issues.append(("warning", page.url, "answer-preamble",
                       tr("первый абзац начинается с разгона «{a0}…» — ИИ-поиск цитирует ответ, а не вступление", a0=first[:40])))
    elif len(first) < answer_min:
        issues.append(("info", page.url, "answer-short",
                       tr("первый абзац короче {a0} символов — на самостоятельный ответ не тянет", a0=answer_min)))
    elif len(first) > answer_max:
        issues.append(("info", page.url, "answer-long",
                       tr("первый абзац {a0} символов — для цитирования лучше уложить ответ в {a1}", a0=len(first), a1=answer_max)))
    return issues


_ANSWER_WORDS = 60      # дальше первых слов ответ не сравнивается
_ANSWER_KEPT = 8        # общих слов, с которых совпадение что-то значит


def check_template_answers(pages: list, cfg: dict = None) -> list:
    """
    Один ответ на многих страницах, где меняется только название из H1.

    `same-opening` сравнивает начало дословно, поэтому «Доставка в Alpha
    зависит от…» и «Доставка в Beta зависит от…» для неё разные. ИИ-поиску
    цитировать здесь нечего: замени название — и ответ останется верным.

    Ответ с числом не трогаем: «бесплатно от 30 евро» может быть одинаковым
    честно, а разные числа и так делают ответы разными. Нужны пять разных H1:
    региональные версии одной страницы — не шаблон.
    """
    from .content import SLOT_MARK, _inflected
    cfg = {**CONFIG, **(cfg or {})}
    by_lang = defaultdict(list)
    for page in pages:
        by_lang[(getattr(page, "lang", "") or "").lower()].append(page)
    issues = []
    for lang in sorted(by_lang):
        group = by_lang[lang]
        if len(group) < cfg["template_answer_pages"]:
            continue
        names, df = {}, Counter()
        for page in group:
            h1 = next((t for level, t in page.headings or [] if level == 1), "")
            names[page.url] = frozenset(w.lower() for w in tokenize(h1)
                                        if len(w) >= 2 or w.isdigit())
            df.update(names[page.url])
        answers = defaultdict(list)
        for page in group:
            slots = {w for w in names[page.url] if df[w] < len(group) / 2}
            if not slots:
                continue
            kept = []
            for word in tokenize(answer_paragraph(page))[:_ANSWER_WORDS]:
                word = word.lower()
                if word in slots or _inflected(word, slots):
                    if not kept or kept[-1] != SLOT_MARK:
                        kept.append(SLOT_MARK)
                    continue
                # «14a» и «b2b» — имена, а не числа.
                if word[0].isdigit() and not any(c.isalpha() for c in word):
                    kept = []
                    break
                kept.append(word)
            if SLOT_MARK in kept and len(kept) - kept.count(SLOT_MARK) >= _ANSWER_KEPT:
                answers[tuple(kept)].append(page.url)
        for kept, urls in sorted(answers.items()):
            if len({names[u] for u in urls}) < cfg["template_answer_pages"]:
                continue
            sample = " ".join("…" if w == SLOT_MARK else w for w in kept[:12])
            for url in sorted(urls):
                others = sorted(u for u in urls if u != url)
                issues.append(("warning", url, "template-answer", Said(
                    tr("ответ тот же ещё у {a0} страниц, меняется только название: «{a1}»",
                       a0=len(others), a1=sample), others[:10], total=len(others))))
    return issues


# «Who we are», «What we offer», «Как мы работаем» без «?» — подпись раздела,
# а не вопрос: за вопросительным словом сразу стоит подлежащее-местоимение.
_DECLARATIVE = lazy_re(
    r"^(?:how|what|where|who|why|when|which|как|что|где|кто|почему|зачем|"
    r"wie|was|wo|wer|warum)\s+(?:we|you|i|they|it|our|your|us|мы|вы|нас|вас|wir|sie|ihr)\b",
    re.I | re.U)


# Вспомогательный глагол в начале — вопрос, только если за ним подлежащее:
# «Do your research first», «Do not sign», «Can opener», «Will Smith» — нет.
_AUX = lazy_re(r"^(do|can|will|is|are|does|should)\b(?:\s+(\S+))?", re.I)
_SUBJECTS = {"i", "you", "we", "they", "he", "she", "it", "there", "the", "a", "an",
             "my", "our", "this", "these", "that", "those", "your", "their"}


def _is_question(heading: str) -> bool:
    text = heading.strip()
    # «“Can I sublet?”», «1. How much is rent», «Q: …», «📌 …», «— Сколько…»:
    # кавычки, номер, метка и значок вокруг вопроса его не отменяют.
    text = re.sub(r"[\s\"'“”„«»‚‘’‹›)\]）」』】]+$", "", text)
    text = re.sub(r"^(?:\d+[.)]|[^\w¿¡])+", "", text)
    text = re.sub(r"^(?:q|в|вопрос|question|frage)\s*[:.]\s*", "", text, flags=re.I)
    if not QUESTION.search(text):
        return False
    if re.search(r"[?？؟]\s*$", text):
        return True
    aux = _AUX.match(text)
    if aux:
        word = (aux.group(2) or "").lower()
        if not word or word in ("not", "n't"):
            return False
        verb = aux.group(1).lower()
        if verb in ("do", "can", "will") and word not in _SUBJECTS - (
                {"this", "these", "that", "those", "your", "their"} if verb == "do" else set()) \
                and not (aux.group(2)[0].isupper() and len(text.split()) >= 3):
            return False
    return not _DECLARATIVE.match(text)


def check_extractable(page, cfg: dict = None) -> list:
    """
    Извлекаемость: вопросные подзаголовки, списки и таблицы, длина абзаца.
    Q&A-формат +25,5%, структура секций +22,9%, элементы структуры +21,6%
    (тот же корпус Semrush).
    """
    cfg = {**CONFIG, **(cfg or {})}
    issues = []
    # Заголовки врезок, подвала и меню — шаблон, а не разделы статьи.
    outline = page.outline if getattr(page, "outline", None) is not None else page.headings
    subheads = [t for lvl, t in outline if lvl >= 2]
    if len(subheads) >= 3:
        questions = sum(1 for t in subheads if _is_question(t))
        # Считаем долю, а не «хотя бы один»: одно ложное срабатывание
        # регулярки гасило проверку целиком.
        if questions / len(subheads) < cfg["question_share"]:
            issues.append(("info", page.url, "no-question-headings",
                           tr("вопросов среди подзаголовков {a0} из {a1} — формат «вопрос → ответ» цитируется заметно чаще", a0=questions, a1=len(subheads))))
    long_paragraphs = [p for p in (page.paragraphs or []) if len(p) > cfg["long_paragraph"]]
    if long_paragraphs:
        issues.append(("info", page.url, "long-paragraph",
                       tr("{a0} абзац(ев) длиннее {a1} символов — такой блок трудно процитировать целиком", a0=len(long_paragraphs), a1=cfg['long_paragraph'])))
    blocks = page.blocks or {}
    # Объём — по письменности: тайский, кхмерский и лаосский текст без
    # пробелов — это не «17 слов». Один пункт списка (кнопка «Поделиться») —
    # не список.
    if (page.word_count > 400 or (getattr(page, "text", None) and text_volume(page) > 400)) \
            and blocks.get("li", 0) < 2 and not blocks.get("table") \
            and not blocks.get("dl"):
        issues.append(("info", page.url, "no-structure",
                       tr("в тексте нет ни списков, ни таблиц — структурные элементы повышают шанс попасть в ответ")))
    if blocks.get("img") and blocks.get("img_no_alt"):
        issues.append(("info", page.url, "img-no-alt",
                       tr("{a0} изображени(й) без alt", a0=blocks['img_no_alt'])))
    elif (blocks.get("img_empty_alt", 0) >= 3 and blocks["img_empty_alt"] == blocks.get("img")):
        # alt="" верен для украшений. Когда так помечены все картинки страницы,
        # это почти всегда шаблон, а не решение: товарное фото не декор.
        issues.append(("info", page.url, "img-no-alt", tr(
            "все {a0} изображени(й) с пустым alt=\"\" — так помечают украшения; "
            "если среди них есть фото по теме страницы, им нужен alt",
            a0=blocks["img_empty_alt"])))
    issues += check_alt_text(page)
    return issues


# Alt, который ничего не говорит: заглушка шаблона на любом языке. Сверяется
# всё значение целиком, а не вхождение: «фото квартиры в Москве» — хороший alt.
ALT_FILLERS = {
    "image", "img", "picture", "photo", "pic", "photograph", "icon", "logo", "banner",
    "thumbnail", "placeholder", "untitled", "alt", "alt text", "image description",
    "изображение", "картинка", "фото", "фотография", "иконка", "логотип", "баннер",
    "рисунок", "зображення", "картинка", "світлина",
    "bild", "foto", "abbildung", "imagen", "imagem", "immagine", "obrázek", "zdjęcie",
    "obraz", "kép", "resim", "görsel", "afbeelding", "billede", "bilde", "kuva",
    "صورة", "الصورة", "صوره", "تصویر", "عکس", "תמונה", "छवि", "तस्वीर", "फोटो",
    "รูปภาพ", "รูป", "ภาพ", "hình ảnh", "ảnh", "gambar", "foto produk",
    "图片", "图像", "照片", "圖片", "画像", "写真", "イメージ", "이미지", "사진",
    "εικόνα", "φωτογραφία",
    "placeholder image", "image placeholder", "default image", "product image",
    "featured image", "hero image", "banner image", "thumbnail image", "untitled design",
    # Невыведенная переменная шаблона.
    "undefined", "null", "none", "[object object]",
}
# Заготовка шаблона, стоковое или загрузочное имя файла, скриншот с датой.
_ALT_TEMPLATE = lazy_re(
    r"\{\{.*?\}\}|\{%.*?%\}|\$\{\w+\}|^\{\s*[\w.]+\s*\}$|^%\w+%$|"
    r"^(?:shutterstock|adobestock|gettyimages|istock(?:photo)?|depositphotos|dreamstime|"
    r"pexels[\s_\-]*photo|unsplash)[\s_\-]*\d{3,}|"
    r"^(?:screenshot|screen shot|снимок экрана)[\s_\-]+\d{4}-\d{2}-\d{2}|"
    r"^untitled(?: design)? \(\d+\)$|"
    r"^\S+(?: \(\d+\))?\.(?:jpe?g|png|gif|webp|avif|svg|bmp|tiff?|heic)\?\S*$|"
    r"^\S+ \(\d+\)\.(?:jpe?g|png|gif|webp|avif|svg|bmp|tiff?|heic)$", re.I)
# Имя файла вместо описания: `IMG_2034`, `DSC00123`, `PXL_20240101_1234`,
# `photo-1.webp`, хеш загрузчика. Не «iPhone 15 Pro 256GB»: число в alt —
# не признак файла.
_ALT_FILE = lazy_re(
    r"^(?:img|image|dsc|dscn|dscf|dcim|pxl|photo|screenshot|wp|gopr|mvimg)[\s_\-]*\d{2,}[\w\-]*$|"
    r"^[^\s]+\.(?:jpe?g|png|gif|webp|avif|svg|bmp|tiff?|heic)$|"
    r"^[a-f0-9][a-f0-9\-_]{15,}$", re.I)


def _alt_is_filler(alt: str) -> bool:
    text = re.sub(r"[\s\u3000]+", " ", alt.strip().strip(".:-—_").lower())
    if not text:
        return bool(alt.strip())           # «-», «...»: знак вместо описания
    if text in ALT_FILLERS or _ALT_TEMPLATE.search(text):
        return True
    # «image 3», «фото 12», «画像1» — заглушка с номером.
    bare = re.sub(r"[\s#№\-_]*\d+$", "", text)
    if bare != text and bare in ALT_FILLERS:
        return True
    return bool(_ALT_FILE.match(text))


def _alt_is_name(alt: str) -> bool:
    """Больше половины слов с заглавной или с цифрой — имя, а не описание."""
    words = [w for w in alt.split() if any(ch.isalpha() for ch in w)]
    named = sum(1 for w in words if w[0].isupper() or any(ch.isdigit() for ch in w)
                or (len(w) > 1 and w[1].isupper()))
    return bool(words) and named * 2 > len(words)


def check_alt_text(page) -> list:
    """
    Alt, который есть, но не работает: заглушка или имя файла — и alt не тем
    письмом, каким написана страница (английский alt на русской или арабской
    версии — шаблон, который забыли перевести).
    """
    from .signals import declared_scripts, text_script, SCRIPTS

    alts = [a for a, _ in (getattr(page, "alts", None) or [])]
    if not alts:
        return []
    issues = []
    fillers = [a for a in alts if _alt_is_filler(a)]
    if fillers:
        shown = ", ".join(f"«{a[:30]}»" for a in sorted(set(fillers))[:4])
        issues.append(("info", page.url, "img-alt-filler", tr(
            "у {a0} из {a1} изображений alt ничего не говорит: {a2} — это заглушка "
            "или имя файла, а не описание", a0=len(fillers), a1=len(alts), a2=shown)))
    expected = declared_scripts(page.lang)
    # Имя модели или места («Samsung Galaxy S24 Ultra», «Haus der Kulturen der
    # Welt») не переводят: язык сверяется по alt-описаниям, а не по именам.
    meaningful = [a for a in alts if a not in fillers and not _alt_is_name(a)]
    if expected and meaningful:
        script, share, letters = text_script(" ".join(meaningful), expected)
        from . import langid
        other = langid.identify(" ".join(meaningful), min_tokens=12)[0]
        same_script_other = (script in expected and letters >= 20
                             and other not in ("", langid.primary(page.lang))
                             and langid.primary(page.lang) in langid.WORDS)
        if same_script_other:
            issues.append(("info", page.url, "img-alt-language", tr(
                "страница на lang=«{a0}», а alt изображений написан на другом языке "
                "({a1}): похоже, шаблон alt не переведён", a0=page.lang.strip(), a1=other)))
        elif letters >= 20 and share >= 0.8 and script not in expected:
            issues.append(("info", page.url, "img-alt-language", tr(
                "страница на lang=«{a0}», а alt изображений написан другим письмом "
                "({a1}): похоже, шаблон alt не переведён", a0=page.lang.strip(),
                a1=tr(SCRIPTS[script][0]))))
    return issues


def check_shell(page, cfg: dict = None) -> list:
    """
    Пустой JS-каркас. GPTBot, OAI-SearchBot, ClaudeBot и PerplexityBot
    не исполняют JavaScript: страница, которую рисует скрипт, для них пустая.
    Googlebot исполняет — поэтому проблема видна не сразу.

    Саму находку теперь выдаёт `checks.run_all`: она нужна и без `--no-aeo`,
    и от неё зависит, какие проверки на странице вообще имеют смысл.
    Здесь остался только вердикт, чтобы `aeo` не оценивал пустую страницу
    по прямому ответу и извлекаемости — это было бы шумом поверх шума.
    """
    cfg = {**CONFIG, **(cfg or {})}
    if is_shell(page, cfg):
        return [("critical", page.url, "js-shell",
                 # тот же текст, что у checks.run_all: находка одна, и сайт
                 # документации не должен зависеть от порядка файлов
                 tr("в исходном HTML нет текста — его рисует JavaScript, а краулеры ИИ-поиска его не исполняют"))]
    return []


# Сегмент адреса, который называет страницу цен. Только сегмент целиком (или
# из одних таких слов: `plans-and-pricing`): статья блога
# `/blog/how-we-set-prices/` — не страница цен.
_PRICE_WORDS = {"pricing", "price", "prices", "цены", "цена", "тарифы", "стоимость",
                "preise", "tarifs", "prix", "precios", "prezzi", "precos", "preços"}
# «plans» бывает и планировками квартир, и планами поездки: такой адрес — страница
# цен, только если об этом говорят её title или H1.
_PLAN_WORDS = {"plans", "plan"}
_JOINERS = {"and", "и", "&", "y", "et", "und"}
# Разделы, где страница с таким именем — статья или справка о ценах, а не прайс.
_NOT_PRICING_SECTIONS = {"blog", "blogs", "news", "article", "articles", "post", "posts",
                         "tag", "tags", "category", "categories", "topic", "topics",
                         "docs", "doc", "documentation", "help", "support", "faq", "wiki",
                         "kb", "guide", "guides", "learn", "блог", "статьи", "новости",
                         "справка", "помощь"}
_LOOKS_PRICED = lazy_re(r"pric|тариф|цен[аыу]|стоимост|subscription|подписк|preis|tarif|prix|precio",
                           re.I)


def _segment_words(segment: str) -> list:
    from urllib.parse import unquote
    segment = unquote(segment).lower()
    segment = re.sub(r"\.(?:html?|php|aspx?)$", "", segment)
    return [w for w in re.split(r"[-_+.]+", segment) if w]


def is_pricing_page(page) -> bool:
    """
    Страница цен по адресу: последний сегмент — `pricing`, `prices`, `цены`,
    `тарифы`, `стоимость` (или `plans`, если title или H1 говорят о ценах), а
    раздел выше — не блог и не справка.
    """
    from urllib.parse import urlsplit
    segments = [s for s in urlsplit(page.url).path.split("/") if s]
    if not segments:
        return False
    words = _segment_words(segments[-1])
    meaningful = [w for w in words if w not in _JOINERS]
    if not meaningful or any(w not in _PRICE_WORDS | _PLAN_WORDS for w in meaningful):
        return False
    if any(_segment_words(s) and set(_segment_words(s)) & _NOT_PRICING_SECTIONS
           for s in segments[:-1]):
        return False
    if any(w in _PRICE_WORDS for w in meaningful):
        return True
    h1 = " ".join(text for level, text in (page.headings or ()) if level == 1)
    return bool(_LOOKS_PRICED.search(f"{page.title or ''} {h1}"))


def check_price_text(page) -> list:
    """
    Страница цен, в исходном HTML которой нет ни одной цены.

    Таблицу тарифов часто рисует скрипт или кладёт в картинку. Краулеры ИИ-поиска
    JavaScript не исполняют и картинок не читают: о ценах они узнают со сторонних
    сайтов — устаревших или чужих. Пустую оболочку целиком уже назвал `js-shell`,
    здесь о ней не повторяем.
    """
    from .checks import redirect_target
    from .content import has_price
    if not is_pricing_page(page) or redirect_target(page):
        return []
    text = " ".join(part for part in (page.title, page.description, page.text,
                                      getattr(page, "chrome", "")) if part)
    if has_price(text):
        return []
    return [("warning", page.url, "price-not-text",
             tr("страница цен, а в исходном HTML нет ни одной цены — краулеры ИИ-поиска "
                "не исполняют JavaScript и не читают картинки и возьмут цены со сторонних "
                "сайтов. Если цен на сайте нет намеренно (по запросу), прими находку через "
                "ignore"))]


def _no_constant(name):
    raise ValueError(tr("{a0} — не число JSON", a0=name))


def _load_ld(raw: str):
    """
    JSON-LD строго по RFC 8259. Python принимает `NaN` и `Infinity`, а
    строгий парсер поисковика выбрасывает такой блок целиком.
    """
    return json.loads(raw, parse_constant=_no_constant)


def _faq_pages(data, depth=0):
    """
    FAQPage в любом месте разметки: и вложенная в `WebPage.mainEntity` или
    `hasPart`. Раньше смотрелся только верхний уровень и `@graph`.
    """
    if depth > 8:
        return
    if isinstance(data, list):
        for value in data:
            yield from _faq_pages(value, depth + 1)
    elif isinstance(data, dict):
        if "faqpage" in _ld_types(data):
            yield data
        for value in data.values():
            if isinstance(value, (dict, list)):
                yield from _faq_pages(value, depth + 1)


_TAG = lazy_re(r"<[^<>]+>")


def _question_key(question: str) -> str:
    """Вопрос для поиска в тексте: без тегов и финального знака вопроса."""
    text = _plain(_TAG.sub(" ", question))
    return " ".join(text.split()).rstrip(" ?？؟.!:")


def check_jsonld(page) -> list:
    """
    Разметка проверяется на валидность и на соответствие тексту, а не на наличие.

    Ahrefs отследил 1 885 страниц, добавивших JSON-LD: цитирования
    не выросли. Поэтому «нет разметки» — не находка. А вот битый JSON
    или FAQ, которого нет на странице, — находка: это риск санкций
    без единого плюса.
    """
    issues = []
    for raw in page.jsonld or ():
        try:
            data = _load_ld(raw)
        except (ValueError, RecursionError) as exc:
            issues.append(("warning", page.url, "jsonld-broken",
                           tr("блок JSON-LD не парсится ({a0}) — для поисковика его просто нет",
                              a0=getattr(exc, "msg", None)
                              or (str(exc) if isinstance(exc, ValueError) else "")
                              or tr("слишком глубокая вложенность"))))
            continue
        mismatch = _ld_numbers_missing(data, page)
        if mismatch:
            issues.append(("warning", page.url, "jsonld-mismatch", tr(
                "в JSON-LD {a0}, а на странице таких чисел нет — разметка должна повторять "
                "видимое, иначе это риск ручных санкций", a0=", ".join(mismatch[:3]))))
        items = _ld_items(data)
        if not isinstance(data, (dict, list)):
            # `null`, `"hello"`, `42` — блок без единой сущности.
            issues.append(("info", page.url, "jsonld-no-type",
                           tr("в блоке JSON-LD нет @type")))
        nodes = {}
        for item in items:
            # Контейнер `@graph` сам по себе типа не имеет — это обёртка,
            # а не сущность. Раньше каждая страница с разметкой Yoast
            # получала за неё ложную находку. Но `@context` без `@type`
            # рядом с данными — как раз забытый тип, а не обёртка.
            # `"@type": ""` — переменная шаблона, отрисованная пустой.
            if not _filled(item.get("@type")) and "@graph" not in item \
                    and not set(item) <= {"@context", "@id"}:
                issues.append(("info", page.url, "jsonld-no-type",
                               tr("в блоке JSON-LD нет @type")))
            node_id = item.get("@id")
            if isinstance(node_id, str) and node_id and item.get("name"):
                nodes.setdefault(node_id, item)
        for item in _faq_pages(data):
            # Вопрос ищется во всём видимом тексте и после приведения обеих
            # сторон к одному виду: вёрстка ставит «’» вместо «'», тире
            # вместо дефиса, а в разметке лежит `&amp;`. Каждое такое
            # расхождение давало находку с угрозой ручных санкций.
            # Сверяется весь вопрос, а не первые 40 символов: в программном
            # FAQ отличается как раз хвост — город или товар.
            haystack = _plain(_shown_text(page))
            # `<a>Springfield</a>'s` и `<span>depo</span><span>sit</span>`
            # извлекатель разделяет пробелом, а браузер — нет.
            squeezed = haystack.replace(" ", "")
            missing = []
            entities = item.get("mainEntity") or []
            if not isinstance(entities, list):
                entities = [entities]
            for entity in entities:
                if not isinstance(entity, dict):
                    continue
                if "name" not in entity:
                    # Yoast: `mainEntity: [{"@id": "…#faq-question-1"}]`, сам
                    # вопрос — отдельный узел `@graph`.
                    entity = nodes.get(entity.get("@id")) if isinstance(
                        entity.get("@id"), str) else None
                    if entity is None:
                        continue
                question = str(entity.get("name") or "").strip()
                key = _question_key(question)
                if key and key not in haystack and key.replace(" ", "") not in squeezed:
                    missing.append(question)
            if missing:
                issues.append(("warning", page.url, "jsonld-faq-invisible",
                               tr("{a0} вопрос(ов) из FAQPage нет в видимом тексте — разметка, не совпадающая со страницей, это риск ручных санкций", a0=len(missing))))
    # Тема и плагин выводят один и тот же блок дважды — находка одна.
    return list(dict.fromkeys(issues))


# Числа разметки, которые читатель обязан видеть: цена предложения, рейтинг и
# число отзывов. Google требует, чтобы разметка повторяла страницу; сгенерированная
# разметка расходится с текстом, когда шаблон берёт поле из одной колонки
# датасета, а текст — из другой.
_LD_NUMBERS = {"price": "price", "lowprice": "lowPrice", "highprice": "highPrice",
               "ratingvalue": "ratingValue", "reviewcount": "reviewCount",
               "ratingcount": "ratingCount"}


def _ld_numbers(node, depth=0, inside_rating=False):
    """(поле, число) из разметки, вглубь, но только предложения и общий рейтинг."""
    # Список товаров категории кладёт цену на глубину 9:
    # @graph > CollectionPage > ItemList > ListItem > Product > offers > priceSpecification.
    if depth > 16:
        return
    if isinstance(node, list):
        for value in node:
            yield from _ld_numbers(value, depth + 1, inside_rating)
        return
    if not isinstance(node, dict):
        return
    types = _ld_types(node)
    for key, value in node.items():
        low = str(key).lower()
        if low in ("review", "reviews"):
            continue                       # оценки отдельных отзывов на странице не обязаны быть
        if low in _LD_NUMBERS and isinstance(value, dict) and "@value" in value \
                and not isinstance(value["@value"], (dict, list)):
            value = value["@value"]        # `{"@value": "1600"}` — то же число
        if low in _LD_NUMBERS and not isinstance(value, (dict, list)):
            rating_field = low in ("ratingvalue", "reviewcount", "ratingcount")
            if rating_field and not (inside_rating or "aggregaterating" in types):
                continue
            yield _LD_NUMBERS[low], value
        elif isinstance(value, (dict, list)):
            yield from _ld_numbers(value, depth + 1,
                                   inside_rating or low == "aggregaterating")


_LOOSE_GROUPS = lazy_re(r"\d(?:[\d,'’\u00a0\u202f ]*\d)?")
_THOUSANDS = lazy_re(r"(\d+(?:[.,]\d+)?)\s?(?:k|K|тыс\.?|к)(?![\w])")


def _visible_numbers(text: str) -> tuple:
    """
    Числа видимого текста в трёх видах: значения, цифры без разделителей и
    «тысячи». Цифры без разделителей ловят то, что значения не ловят:
    `$16<sup>99</sup>` (склеено в 1699), индийское `1,60,000`, швейцарское
    `1'600.00`. «1.2K reviews» и «$1.6k» — округлённые тысячи.
    """
    from .content import NUMBER, _norm_number
    values, digits, thousands = set(), set(), []
    for raw in re.findall(r"(?<![\d.,])(" + NUMBER + r")", text):
        try:
            values.add(round(float(_norm_number(raw)), 4))
        except (ValueError, OverflowError):
            pass
    for m in _LOOSE_GROUPS.finditer(text):
        raw = m.group(0)
        # «4.2» — дробная часть «2» не число; «19,99 €» — десятичная запятая,
        # а не разряды: склеенные «1999» засчитывали цену в центах.
        if re.search(r"\d[.,]$", text[max(0, m.start() - 2):m.start()]):
            continue
        tail = re.search(r"[,'’\u00a0\u202f ]+(\d+)$", raw)
        if tail and len(tail.group(1)) <= 2 and "," in tail.group(0):
            continue
        digits.add(re.sub(r"\D", "", raw).lstrip("0") or "0")
    for m in _THOUSANDS.finditer(text):
        try:
            thousands.append(float(m.group(1).replace(",", ".")) * 1000)
        except ValueError:
            pass
    return values, digits, thousands


def _shown(number: float, values: set, digits: set, thousands: list, text: str = "") -> bool:
    if number in values:
        return True
    whole = int(number)
    cents = int(round((number - whole) * 100))
    if cents:
        # $16<sup>99</sup> — «16 99»; <span>16</span><span>.99</span> — «16 .99».
        # Целая часть и центы должны стоять рядом: раньше «19» из даты и «99»
        # из другой цены в любом месте страницы засчитывались за 19.99.
        if re.search(r"(?<![\d.,])%d\s?[.,]?\s?%02d(?!\d)" % (whole, cents), text):
            return True
    elif str(whole) in digits:
        return True
    elif re.search(r"(?<![\d.,])%d\s?[.,]?\s?00(?!\d)" % whole, text):
        # $16<sup>00</sup> — «$1600» в тексте. Не «$1,600»: цена 16 при видимых
        # 1,600 — ошибка в сто раз, а не другое написание.
        return True
    return any(abs(t - number) <= number * 0.1 for t in thousands if number >= 1000)


def _ld_value(value):
    """Число из поля разметки: `1600`, `"1,600.00"`, а и `"$1,600"`, `"1600 USD"`."""
    from .content import NUMBER, _norm_number
    if isinstance(value, float) and not math.isfinite(value):
        return None
    text = str(value).strip()
    if re.fullmatch(r"[+-]?\d+\.\d+", text):
        # Число schema.org: точка — всегда десятичная. «1.600» — это 1.6,
        # как его и прочтёт Google, а не 1600 немецкой записи.
        return round(float(text), 4)
    try:
        number = float(_norm_number(text.replace(" ", "")))
    except OverflowError:
        # `"inf"`, `"Infinity"`, `"1e400"`: числа нет — сравнивать нечего.
        # Раньше одно такое поле роняло проверку всего сайта.
        return None
    except ValueError:
        found = re.search(NUMBER, text)
        if not found:
            return None
        try:
            number = float(_norm_number(found.group(0)))
        except (ValueError, OverflowError):
            return None
    return round(number, 4) if math.isfinite(number) else None


def _shown_text(page) -> str:
    """
    Текст, который видит читатель. Блоки с `hidden` и `display:none` в него
    не входят: вопрос FAQ или цена, спрятанные так, для Google не видны, а
    спрятать совпадающую копию — обычный способ разойтись с разметкой.
    """
    shown = getattr(page, "shown", None)
    if shown is not None:
        return shown
    return (page.text or "") + " " + (getattr(page, "chrome", "") or "")


# Шкала оценки — не оценка: «5» из «4.2 out of 5» не подтверждает ratingValue 5.
_RATING_SCALE = lazy_re(r"(?:\bout\s+of|\bиз|\bvon|\bsur|/)\s*(?:5|10|100)(?![\d.,])", re.I)


def _ld_numbers_missing(data, page) -> list:
    text = _shown_text(page)
    values, digits, thousands = _visible_numbers(text)
    scaled = None
    out = []
    for field, value in _ld_numbers(data):
        number = _ld_value(value)
        if number is None or number <= 0:
            continue
        if field == "ratingValue":
            if scaled is None:
                bare = _RATING_SCALE.sub(" ", text)
                scaled = (_visible_numbers(bare), bare)
            (r_values, r_digits, r_thousands), bare = scaled
            if _shown(number, r_values, r_digits, r_thousands, bare):
                continue
        elif _shown(number, values, digits, thousands, text):
            continue
        shown = f"{field} {value}"
        if shown not in out:
            out.append(shown)
    return out


def check_microdata(page) -> list:
    """
    Цена микроданных и RDFa против видимого текста — то же, что
    `jsonld-mismatch` делает для JSON-LD. `<meta itemprop="price" content="999">`
    рядом с видимыми «$1,600» Google читает так же, как JSON-LD, и так же
    считает расхождением со страницей.

    Сверяются значения из атрибутов (`content`, `value`) и текст скрытых
    элементов: цена текстом видимого элемента видна по определению. Сверка — с
    видимым текстом, как у JSON-LD: скрытая копия цены её не прячет. Число, которое уже есть в JSON-LD
    страницы, сверяет `jsonld-mismatch` — второй находки о нём не будет.
    """
    prices = getattr(page, "microdata", None) or ()
    if not prices:
        return []
    text = _shown_text(page)
    values, digits, thousands = _visible_numbers(text)
    in_ld = set()
    for raw in page.jsonld or ():
        try:
            data = _load_ld(raw)
        except (ValueError, RecursionError):
            continue
        for _, value in _ld_numbers(data):
            number = _ld_value(value)
            if number is not None:
                in_ld.add(number)
    out = []
    for field, value in prices:
        number = _ld_value(value)
        if number is None or number <= 0 or number in in_ld \
                or _shown(number, values, digits, thousands, text):
            continue
        shown = f"{field} {value}"
        if shown not in out:
            out.append(shown)
    if not out:
        return []
    return [("warning", page.url, "microdata-mismatch", tr(
        "в микроданных {a0}, а на странице таких чисел нет — разметка должна повторять "
        "видимое, иначе это риск ручных санкций", a0=", ".join(out[:3])))]


_TYPOGRAPHY = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "«": '"', "»": '"',
                             "–": "-", "—": "-", "‑": "-", "…": "...", "\u00a0": " "})


def _plain(text: str) -> str:
    """Текст для сравнения: без сущностей, типографики и лишних пробелов."""
    import html
    import unicodedata
    text = unicodedata.normalize("NFKC", html.unescape(html.unescape(text or "")))
    return " ".join(text.translate(_TYPOGRAPHY).split()).lower()


def _ld_items(data, follow=()) -> list:
    """
    Разворачивает разметку в плоский список объектов.

    Форму `@graph` отдают Yoast и RankMath, то есть половина сайтов. Раньше
    она не разворачивалась, и один и тот же блок давал сразу три ложные
    находки: «нет @type», «нет даты», «нет автора» — плюс не находился
    FAQ, которого нет на странице.

    `follow` — ключи вложенных сущностей, в которые спускаться тоже:
    `("mainentity",)` достаёт статью или событие из `WebPage.mainEntity`.
    """
    out = []
    stack = [data]
    while stack:
        node = stack.pop()
        if isinstance(node, list):
            stack.extend(node)
        elif isinstance(node, dict):
            out.append(node)
            graph = node.get("@graph")
            if isinstance(graph, (list, dict)):
                stack.append(graph)
            for key, value in node.items() if follow else ():
                if str(key).lower() in follow and isinstance(value, (list, dict)):
                    stack.append(value)
    return out


def _ld_types(item: dict) -> set:
    value = item.get("@type")
    values = value if isinstance(value, list) else [value]
    return {_type_name(v) for v in values if v}


def _type_name(value) -> str:
    """`https://schema.org/FAQPage` и `schema:FAQPage` — тот же тип, что `FAQPage`."""
    name = str(value).strip().lower()
    if "schema.org/" in name:
        return name.rsplit("/", 1)[-1]
    return name[7:] if name.startswith("schema:") else name


DATE_KEYS = ("datepublished", "datemodified", "date", "updated", "published",
             "datecreated", "uploaddate")
# Кто стоит за страницей: у события это организатор.
AUTHOR_KEYS = ("author", "publisher", "creator", "organizer", "provider",
               "sourceorganization")
# Заглушки вместо имени: `"author": "N/A"` — не автор.
_PLACEHOLDERS = {"n/a", "na", "null", "none", "undefined", "nan", "-", "—", "#"}


# В значении даты есть год: `<time datetime="09:00">` в часах работы — не дата.
_HAS_YEAR = lazy_re(r"(?<!\d)(?:19|20)\d{2}(?!\d)")


def _filled(value) -> bool:
    """Поле заполнено: `"author": ""` и `"datePublished": null` — не автор и не дата."""
    if isinstance(value, str):
        return value.strip().lower() not in _PLACEHOLDERS and bool(value.strip())
    if isinstance(value, (list, tuple)):
        return any(_filled(v) for v in value)
    if isinstance(value, dict):
        # `{"@id": "https://site/#organization"}` — ссылка на узел графа, где
        # издатель описан один раз на весь сайт. Это заполненное поле: так
        # пишет Yoast, Next.js-шаблоны и половина генераторов JSON-LD.
        if _filled(value.get("@id")):
            return True
        return any(_filled(v) for k, v in value.items() if not str(k).startswith("@"))
    # `"author": true` и `"datePublished": 0` — не имя и не дата.
    return False


def check_provenance(page) -> list:
    """Даты и автор в машиночитаемом виде — сигналы, которые ИИ-поиск читает."""
    issues = []
    meta = {str(k).lower(): v for k, v in (page.meta or {}).items()}
    has_date = any(_HAS_YEAR.search(str(meta.get(k) or "")) for k in DATE_KEYS)
    has_author = any(_filled(meta.get(k)) for k in ("author", "creator", "publisher"))
    for raw in page.jsonld or ():
        try:
            data = _load_ld(raw)
        except (ValueError, RecursionError):
            continue
        for item in _ld_items(data, ("mainentity", "haspart")):
            values = {str(k).lower(): v for k, v in item.items()}
            # Дата — строка с годом: `"0000-00-00"` и `true` датой не бывают.
            has_date = has_date or any(isinstance(values.get(k), str)
                                       and _HAS_YEAR.search(values[k]) for k in DATE_KEYS)
            # Издатель — тоже «кто за этим стоит»; находка так и называется:
            # «автор или организация».
            has_author = has_author or any(_filled(values.get(k)) for k in AUTHOR_KEYS)
    if not has_date:
        # Закомментированная, инертная и показанная кодом разметка — не
        # разметка. Микроданные и RDFa на элементах разбор уже положил в meta.
        from .core import INERT, NOT_LIVE, drop_spans
        raw = drop_spans(page.raw or "", NOT_LIVE + INERT)
        has_date = any(_HAS_YEAR.search(m) for m in re.findall(
            r"<time\b[^<>]{0,500}?datetime\s*=\s*[\"']?([^\"'<>]*)", raw, re.I))
    if not has_date:
        issues.append(("info", page.url, "no-date",
                       tr("нет машиночитаемой даты публикации или обновления")))
    if not has_author:
        issues.append(("info", page.url, "no-author",
                       tr("не указан автор или организация — сигнал E-E-A-T")))
    return issues


def run(pages: list, robots_path: str = "", cfg: dict = None) -> dict:
    """Все проверки машинной читаемости разом."""
    cfg = {**CONFIG, **(cfg or {})}
    robots = read_robots(robots_path)
    issues = check_robots(robots, pages) + check_blocked_pages(pages, robots)
    for page in sorted(pages, key=lambda p: p.url):
        # Пустую оболочку `checks` уже назвал по имени. Оценивать её прямой
        # ответ и извлекаемость бессмысленно: оценивать нечего.
        if is_shell(page, cfg):
            continue
        issues += check_answer(page, cfg)
        issues += check_extractable(page, cfg)
        issues += check_jsonld(page)
        issues += check_microdata(page)
        issues += check_provenance(page)
        issues += check_price_text(page)
    issues += check_template_answers([p for p in pages if not is_shell(p, cfg)], cfg)
    return {
        "issues": issues,
        "robots": robots,
        "note": tr("Проверено то, что не мешает машине взять ответ со страницы. Попадание в ответы ИИ-поиска определяется в основном вне сайта: упоминания и позиция в обычной выдаче. Пакет на это не влияет."),
    }
