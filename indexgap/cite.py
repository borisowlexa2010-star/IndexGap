# -*- coding: utf-8 -*-
"""
Замер цитируемости в ИИ-поиске: ChatGPT, Gemini, Perplexity, Grok, Claude и другие.

Это единственная часть пакета, которой нужны ключи и деньги, и единственная,
которая ходит в чужие API. Поэтому она стоит отдельным модулем, выключена
по умолчанию и ничего не отправляет без явного `--send`.

**Что здесь меряется на самом деле — читать до того, как показывать цифру.**

Меряется API этих сервисов, а не их приложения. Это не придирка: документация
OpenAI прямо говорит, что в Responses API поиск включается инструментом и модель
сама решает, искать ли, тогда как в ChatGPT поиск ведёт себя иначе. У Gemini
grounding через API — не то же самое, что AI Overviews в выдаче Google.
Совпадение между API и продуктом есть, равенства нет. Поэтому в отчёте нигде
не написано «вас цитирует ChatGPT»; написано «столько-то прогонов из N через
API такого-то вернули ваш домен в источниках».

**Ответ недетерминирован.** Один и тот же вопрос дважды даёт разные источники.
Один прогон не значит ничего, поэтому каждый вопрос задаётся несколько раз,
а в отчёте стоит доля прогонов, а не «да/нет». Доля 1 из 5 и 5 из 5 — разные
вещи, и разница видна только так.

**И главное, что не изменится от этого модуля.** По данным Ahrefs на 75 000
брендов видимость в ИИ-поиске сильнее всего коррелирует с упоминаниями вне
сайта (0,66–0,74), а с количеством страниц — 0,19. 76% цитат в AI Overviews —
страницы из топ-10 обычной выдачи. Этот модуль показывает термометр; лечится
болезнь не им.
"""

from __future__ import annotations

import json
import os
import re
import time

from . import keys
from .core import SourceError
from .i18n import N_, tr

TIMEOUT = 90

# Провайдеры. Модели вынесены в настройки: имена у всех четырёх меняются
# несколько раз в год, и зашитое имя — гарантированная поломка через квартал.
PROVIDERS = {
    "perplexity": {
        "title": "Perplexity",
        "env": ("PERPLEXITY_API_KEY",),
        "url": "https://api.perplexity.ai/v1/sonar",
        "model": "sonar",
        "note": N_("Единственный из четырёх, кто по замыслу отвечает с источниками. "
                   "Ближе всех к тому, что видит человек в самом сервисе."),
    },
    "openai": {
        "title": "ChatGPT (API)",
        "env": ("OPENAI_API_KEY",),
        "url": "https://api.openai.com/v1/responses",
        "model": "gpt-6.2-sol",
        "note": N_("Поиск включается инструментом, и модель сама решает, искать ли. "
                   "В самом ChatGPT это работает иначе — цифры близки, но не равны."),
    },
    "gemini": {
        "title": "Gemini (API)",
        "env": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
        "url": "https://generativelanguage.googleapis.com/v1beta/interactions",
        "model": "gemini-3.8-flash",
        "note": N_("Grounding через API — не то же самое, что AI Overviews "
                   "в обычной выдаче Google. Считать одним нельзя."),
    },
    "xai": {
        "title": "Grok",
        "env": ("XAI_API_KEY",),
        "url": "https://api.x.ai/v1/responses",
        "model": "grok-4.7",
        "note": N_("Ищет и по вебу, и по X. Доля источников из X в ответах "
                   "заметна — это особенность сервиса, а не вашего сайта."),
    },
    # ── добавлены в 1.31: адреса, заголовки и форма запроса — по официальной
    # документации каждого сервиса. Адрес можно заменить в indexgap.json:
    # `"cite": {"qwen": {"url": "…", "model": "…"}}` — у Qwen и GLM свои
    # адреса для разных регионов.
    "deepseek": {
        "title": "DeepSeek (API)",
        "env": ("DEEPSEEK_API_KEY",),
        "url": "https://api.deepseek.com/chat/completions",
        "model": "deepseek-flash",
        "note": N_("Поиск — серверный инструмент deepseek_web_search, режим без "
                   "размышлений: так ищет и отвечает чат DeepSeek. Источники приходят "
                   "в annotations и server_tool_calls."),
    },
    "qwen": {
        "title": "Qwen (DashScope)",
        "env": ("DASHSCOPE_API_KEY",),
        "url": "https://dashscope-intl.aliyuncs.com/api/v1/services/aigc/"
               "text-generation/generation",
        "model": "qwen-plus",
        # Сверено с документацией Model Studio (Web search, 12.2026): родной
        # DashScope с enable_search и стратегией agent поддерживают qwen-plus,
        # qwen-flash и Qwen3.7 и ниже; Qwen4 и Qwen3.8 ищут только инструментом
        # web_search в Responses API — для них замер здесь отказывается.
        "no_enable_search": ("qwen4", "qwen3.8"),
        "note": N_("Поиск включён параметром enable_search в режиме agent, но модель сама "
                   "решает, искать ли. Так ищут qwen-plus, qwen-flash и Qwen3.7 и ниже; "
                   "Qwen4 и Qwen3.8 этот параметр не поддерживают. Адрес — общий домен "
                   "DashScope сингапурского региона; адрес своего рабочего пространства или "
                   "другого региона задаётся в indexgap.json."),
    },
    "glm": {
        "title": "GLM (Zhipu)",
        "env": ("ZHIPUAI_API_KEY",),
        "url": "https://open.bigmodel.cn/api/paas/v4/chat/completions",
        "model": "glm-5.3-flash",
        "search_engine": "search_pro",
        "note": N_("Поиск — инструмент web_search, источники приходят отдельным списком "
                   "web_search. Адрес — китайская платформа bigmodel.cn; для Z.ai адрес "
                   "и движок поиска задаются в indexgap.json."),
    },
    "doubao": {
        "title": "Doubao (Volcengine Ark)",
        "env": ("ARK_API_KEY",),
        "url": "https://ark.cn-beijing.volces.com/api/v3/responses",
        "model": "doubao-seed-2-1-pro-260915",
        "note": N_("Поиск — плагин web_search в Responses API Ark. Это не приложение "
                   "Doubao: у приложения свой поиск и своя выдача."),
    },
    "mistral": {
        "title": "Mistral (API)",
        "env": ("MISTRAL_API_KEY",),
        "url": "https://api.mistral.ai/v1/conversations",
        "model": "mistral-medium-latest",
        "note": N_("Поиск работает только в Conversations API, не в chat/completions. "
                   "Le Chat ищет иначе — цифры близки, но не равны."),
    },
    # ── добавлен в 1.33: Messages API Anthropic с серверным инструментом
    # web_search (docs: platform.claude.com, tool-use/web-search-tool, 12.2026).
    # Базовая версия инструмента работает на всех моделях, включая недорогую
    # Haiku; источники — `citations[].url` в текстовых блоках ответа.
    "claude": {
        "title": "Claude (API)",
        "env": ("ANTHROPIC_API_KEY",),
        "url": "https://api.anthropic.com/v1/messages",
        "model": "claude-haiku-5-5",
        "tool": "web_search_20250305",
        "api_version": "2026-10-21",
        "max_tokens": 4096,
        "max_uses": 5,
        "note": N_("Поиск — серверный инструмент web_search Messages API, модель сама решает, "
                   "искать ли. Источники — ссылки, которые ответ цитирует (citations), а не "
                   "все найденные страницы. В приложении Claude поиск устроен иначе — цифры "
                   "близки, но не равны. Модель задаётся в indexgap.json: `cite.claude.model`."),
    },
    # ── добавлен в 1.33: Brave Answers — ответы с цитатами из индекса Brave
    # Search (тот же индекс, что у Leo в браузере Brave, но это не сам Leo).
    # OpenAI-совместимый chat/completions; цитаты (`enable_citations`) приходят
    # только в потоке SSE, кадрами `<citation>{…"url"…}</citation>` внутри
    # текста. По документации Brave Search API и brave/brave-search-skills, 12.2026.
    # Свой ключ, а не BRAVE_API_KEY: Answers — отдельный тариф, и замер
    # «всеми, у кого есть ключ» не должен тратить его сам.
    "brave-answers": {
        "title": "Brave Answers (API)",
        "env": ("BRAVE_ANSWERS_API_KEY",),
        "url": "https://api.search.brave.com/res/v1/chat/completions",
        "model": "brave",
        "stream": True,
        "note": N_("Ответ Brave Search с цитатами — тот же индекс, из которого отвечает Leo в "
                   "браузере Brave, но это не сам Leo. Цена по документации Brave: 4 $ за 1000 "
                   "поисков и 5 $ за миллион токенов (вход и выход), тариф Answers. Страна и язык "
                   "поиска — `cite.brave-answers.country` и `.language` в indexgap.json."),
    },
    "yandex": {
        "title": "Alice AI (AI Studio)",
        "env": ("YANDEX_API_KEY",),
        "folder_env": ("YANDEX_FOLDER_ID",),
        "url": "https://ai.api.cloud.yandex.net/v1/responses",
        "model": "aliceai-llm/latest",
        "note": N_("Модель Алисы AI через Responses API AI Studio, поиск — инструмент "
                   "web_search (расходует квоту Search API). Это API, а не Алиса "
                   "в приложении: цифры близки, но не равны. YandexGPT и другие модели "
                   "каталога задаются в indexgap.json: `cite.yandex.model`; регион поиска, "
                   "объём контекста и до пяти доменов — `cite.yandex.region`, "
                   "`.search_context_size` и `.allowed_domains`."),
    },
}


def available(env: dict = None) -> list:
    """Кого можно спросить: у кого нашёлся ключ."""
    env = keys.environ() if env is None else env
    out = []
    for name, meta in PROVIDERS.items():
        if any((env.get(key) or "").strip() for key in meta["env"]):
            out.append(name)
    return sorted(out)


def missing_keys(names=None) -> list:
    """Чего не хватает — списком переменных окружения, а не намёком."""
    out = []
    for name in sorted(names or PROVIDERS):
        meta = PROVIDERS.get(name)
        if meta:
            out.append(f"{meta['title']}: {tr(' или ').join(meta['env'])}")
    return out


def _key(name: str, env: dict = None) -> str:
    env = keys.environ() if env is None else env
    for variable in PROVIDERS[name]["env"]:
        value = (env.get(variable) or "").strip()
        if value:
            return value
    return ""


def _post(url: str, payload: dict, headers: dict) -> dict:
    from .core import api_text
    return json.loads(api_text(url, payload, headers, "POST", TIMEOUT))


def _post_stream(url: str, payload: dict, headers: dict) -> dict:
    """
    Запрос с ответом в потоке SSE (`data: {…}` построчно, конец — `data: [DONE]`):
    склеенный текст `choices[0].delta.content` всех кадров.
    """
    from .core import api_text
    text = api_text(url, payload, {"Accept": "text/event-stream", **headers}, "POST", TIMEOUT)
    return {"content": sse_content(text)}


def sse_content(stream: str) -> str:
    """Текст ответа из потока SSE OpenAI-совместимого API; битые кадры пропускаются."""
    parts = []
    for line in (stream or "").splitlines():
        line = line.strip()
        if not line.startswith("data:"):
            continue
        chunk = line[5:].strip()
        if chunk == "[DONE]":
            break
        try:
            frame = json.loads(chunk)
            piece = frame["choices"][0]["delta"].get("content")
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            continue
        if isinstance(piece, str):
            parts.append(piece)
    return "".join(parts)


_BRAVE_TAG = re.compile(r"<(citation|usage)>(.*?)</\1>", re.S)


def _brave_answer(data) -> dict:
    """
    Ответ Brave Answers: источники — `url` из кадров `<citation>` по порядку
    (кадр повторяется на каждое упоминание — дубли убираются), текст — без
    кадров `<citation>` и `<usage>`.
    """
    content = str((data or {}).get("content") or "")
    urls = []
    for tag, inner in _BRAVE_TAG.findall(content):
        if tag != "citation":
            continue
        try:
            frame = json.loads(inner)
        except ValueError:
            continue
        url = frame.get("url") if isinstance(frame, dict) else None
        if isinstance(url, str) and url.startswith(("http://", "https://")) and url not in urls:
            urls.append(url)
    return {"urls": urls, "text": _BRAVE_TAG.sub("", content).strip()}


# Gemini отдаёт источник адресом-переадресацией Vertex AI Search, а настоящий
# домен — в `title` рядом. Хост переадресации — не источник и не конкурент.
_REDIRECT_HOSTS = ("vertexaisearch.cloud.google.com",)
_DOMAIN_TITLE = re.compile(r"^(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)+$", re.I)

_NOT_SOURCES = frozenset(("icon", "site_icon", "favicon", "logo", "image", "image_url",
                          "images", "thumbnail", "cover_image_url", "video_url"))


def _urls_anywhere(data) -> list:
    """
    Все ссылки из ответа, где бы они ни лежали.

    Формат ответов у всех четырёх разный и меняется: у кого-то
    `annotations[].url`, у кого-то `citations`, у кого-то `search_results`.
    Проще и надёжнее собрать все строки, похожие на адрес, чем каждый квартал
    чинить четыре разных пути к одному и тому же.
    """
    found = []

    def walk(node):
        if isinstance(node, dict):
            link = next((node[k] for k in ("uri", "url") if isinstance(node.get(k), str)), "")
            if link and _host(link) in _REDIRECT_HOSTS:
                title = str(node.get("title") or node.get("domain") or "").strip()
                if _DOMAIN_TITLE.match(title) and ("https://" + title + "/") not in seen:
                    seen.add("https://" + title + "/")
                    found.append("https://" + title + "/")
                node = {k: v for k, v in node.items() if k not in ("uri", "url")}
            for key, value in node.items():
                # Значок сайта и картинки — адреса CDN, а не источники ответа:
                # иначе хост CDN поиска попадает в «конкуренты».
                if key not in _NOT_SOURCES:
                    walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)
        elif isinstance(node, str) and node.startswith(("http://", "https://")):
            if node not in seen:
                seen.add(node)
                found.append(node)

    seen = set()
    walk(data)
    return found


def _text_anywhere(data) -> str:
    parts = []

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key in ("text", "content", "output_text") and isinstance(value, str):
                    parts.append(value)
                else:
                    walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(data)
    return "\n".join(parts)


def _options(name: str, cfg: dict = None) -> dict:
    """Настройки провайдера: свой раздел `cite.<имя>` сильнее общего `cite`."""
    cfg = cfg or {}
    own = cfg.get(name) if isinstance(cfg.get(name), dict) else {}
    meta = PROVIDERS[name]
    return {"model": own.get("model") or cfg.get("model") or meta["model"],
            "url": own.get("url") or meta["url"],
            "folder": own.get("folder") or "",
            "search_engine": own.get("search_engine") or meta.get("search_engine", "")}


def ask(name: str, prompt: str, cfg: dict = None, env: dict = None) -> dict:
    """Один вопрос одному провайдеру. Возвращает ссылки и текст ответа."""
    import urllib.error
    meta = PROVIDERS[name]
    opts = _options(name, cfg)
    model, url = opts["model"], opts["url"]
    key = _key(name, env)
    if not key:
        raise SourceError(tr("нет ключа для {a0}: задай {a1}",
                             a0=meta["title"], a1=tr(" или ").join(meta["env"])))
    messages = [{"role": "user", "content": prompt}]
    bearer = {"Authorization": f"Bearer {key}"}

    if name == "perplexity":
        headers, payload = bearer, {"model": model, "messages": messages}
    elif name == "deepseek":
        # Поиск без размышлений — как в чате DeepSeek: модель сама решает,
        # искать ли, и отвечает со ссылками. С размышлениями тот же инструмент
        # включает «глубокий поиск» — это другой замер.
        headers = bearer
        payload = {"model": model, "messages": messages,
                   "thinking": {"type": "disabled"},
                   "tools": [{"type": "deepseek_web_search"}]}
    elif name in ("openai", "xai"):
        headers = bearer
        payload = {"model": model, "input": prompt,
                   "tools": [{"type": "web_search"}]}
        if name == "openai":
            payload["store"] = False      # вопросы о бренде не хранятся у провайдера
    elif name == "gemini":
        # Ключ идёт заголовком, а не в адресе: адрес попадает в логи прокси и
        # в текст ошибок.
        headers = {"x-goog-api-key": key}
        payload = {"model": model, "input": prompt,
                   "tools": [{"type": "google_search"}]}
    elif name == "claude":
        headers = {"x-api-key": key, "anthropic-version": meta["api_version"]}
        payload = {"model": model, "max_tokens": meta["max_tokens"], "messages": messages,
                   "tools": [{"type": meta["tool"], "name": "web_search",
                              "max_uses": meta["max_uses"]}]}
    elif name == "qwen":
        if model.lower().startswith(meta["no_enable_search"]):
            raise SourceError(tr("{a0}: модель {a1} не ищет через enable_search — по "
                                 "документации Model Studio так ищут qwen-plus, qwen-flash и "
                                 "Qwen3.7 и ниже. Задай одну из них в `cite.qwen.model`.",
                                 a0=meta["title"], a1=model))
        # Родной API DashScope: в OpenAI-совместимом режиме источники поиска
        # не возвращаются, а без них замер цитируемости бессмыслен.
        headers = bearer
        payload = {"model": model, "input": {"messages": messages},
                   "parameters": {"result_format": "message", "enable_search": True,
                                  "search_options": {"search_strategy": "agent",
                                                     "enable_source": True}}}
    elif name == "glm":
        headers = bearer
        # Без enable=true инструмент объявлен, но поиск выключен: по умолчанию false.
        search = {"enable": True, "search_result": True}
        if opts["search_engine"]:
            search["search_engine"] = opts["search_engine"]
        payload = {"model": model, "messages": messages,
                   "tools": [{"type": "web_search", "web_search": search}]}
    elif name == "doubao":
        headers = bearer
        payload = {"model": model, "input": prompt, "tools": [{"type": "web_search"}],
                   "store": False}
    elif name == "mistral":
        headers = bearer
        payload = {"model": model, "inputs": prompt, "stream": False, "store": False,
                   "tools": [{"type": "web_search"}]}
    elif name == "brave-answers":
        own = (cfg or {}).get(name) if isinstance((cfg or {}).get(name), dict) else {}
        headers = {"X-Subscription-Token": key}
        payload = {"model": model, "messages": messages, "stream": True,
                   "enable_citations": True}
        for option in ("country", "language"):
            if own.get(option):
                payload[option] = str(own[option])
    elif name == "yandex":
        env_map = keys.environ() if env is None else env
        folder = opts["folder"] or next((env_map.get(v, "").strip() for v in meta["folder_env"]
                                         if env_map.get(v, "").strip()), "")
        if not folder:
            raise SourceError(tr("для {a0} нужен ещё каталог облака: задай {a1} или "
                                 "`cite.yandex.folder` в indexgap.json",
                                 a0=meta["title"], a1=meta["folder_env"][0]))
        # Как в примерах AI Studio для OpenAI-совместимого API: ключ — Bearer,
        # каталог — заголовком x-project и в адресе модели.
        headers = {"Authorization": f"Bearer {key}", "x-project": folder}
        target = model if model.startswith("gpt://") else f"gpt://{folder}/{model}"
        payload = {"model": target, "input": prompt,
                   "tools": [_yandex_search_tool((cfg or {}).get(name))]}
    else:
        raise SourceError(tr("неизвестный провайдер: {a0}", a0=name))

    try:
        data = (_post_stream if meta.get("stream") else _post)(url, payload, headers)
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace")[:300]
        except Exception:                       # noqa: BLE001
            pass
        raise SourceError(tr("{a0} ответил {a1}. {a2}\n    Чаще всего это чужое "
                             "имя модели или ключ без доступа к поиску. Имя "
                             "модели задаётся в indexgap.json, раздел `cite`.",
                             a0=meta["title"], a1=exc.code, a2=detail))
    except (urllib.error.URLError, TimeoutError) as exc:
        raise SourceError(tr("{a0} недоступен: {a1}", a0=meta["title"], a1=exc))
    except json.JSONDecodeError:
        raise SourceError(tr("{a0} вернул не JSON", a0=meta["title"]))

    if name == "claude":
        return _claude_answer(data)
    if name == "brave-answers":
        return _brave_answer(data)
    text = _message_text(name, data)
    if meta.get("search") is False:
        # Без поиска ссылок-источников нет: адрес в тексте — из памяти модели.
        return {"urls": [], "text": text, "searched": False}
    return {"urls": _urls_anywhere(data), "text": text}


# Настройки инструмента web_search AI Studio — как страна и язык у Brave
# Answers: регион поиска (`user_location.region`), объём контекста поиска
# (`search_context_size`: low, medium, high) и до пяти доменов
# (`filters.allowed_domains`). По документации AI Studio:
# https://yandex.cloud/ru/docs/ai-studio/concepts/agents/tools/websearch
YANDEX_CONTEXT_SIZES = ("low", "medium", "high")
YANDEX_MAX_DOMAINS = 5


def _yandex_search_tool(own) -> dict:
    """
    Инструмент web_search для `cite.yandex`. Без настроек — ровно
    `{"type": "web_search"}`, как и раньше; заданное, но неверное значение —
    ошибка, а не молча другой замер.
    """
    own = own if isinstance(own, dict) else {}
    # Ключи можно писать и плоско (`region`, `allowed_domains`), и так, как
    # их называет API (`user_location.region`, `filters.allowed_domains`).
    location = own.get("user_location") if isinstance(own.get("user_location"), dict) else {}
    filters = own.get("filters") if isinstance(own.get("filters"), dict) else {}
    tool = {"type": "web_search"}
    region = own.get("region", location.get("region"))
    if region not in (None, ""):
        tool["user_location"] = {"region": str(region).strip()}
    size = own.get("search_context_size")
    if size not in (None, ""):
        size = str(size).strip().lower()
        if size not in YANDEX_CONTEXT_SIZES:
            raise SourceError(tr("`cite.yandex.search_context_size` — одно из {a0}, а задано "
                                 "«{a1}»", a0=", ".join(YANDEX_CONTEXT_SIZES), a1=size))
        tool["search_context_size"] = size
    domains = own.get("allowed_domains", filters.get("allowed_domains"))
    if domains not in (None, "", []):
        if isinstance(domains, str):
            domains = [domains]
        if not isinstance(domains, (list, tuple)):
            raise SourceError(tr("`cite.yandex.allowed_domains` — список доменов"))
        domains = [str(d).strip() for d in domains if str(d).strip()]
        if len(domains) > YANDEX_MAX_DOMAINS:
            raise SourceError(tr("`cite.yandex.allowed_domains`: не больше {a0} доменов, а "
                                 "задано {a1}", a0=YANDEX_MAX_DOMAINS, a1=len(domains)))
        if domains:
            tool["filters"] = {"allowed_domains": domains}
    return tool


def _claude_answer(data) -> dict:
    """
    Ответ Messages API: текст — только блоки `text` (без размышлений и
    результатов поиска), источники — `citations[].url` этих блоков по порядку.

    Все найденные страницы (`web_search_tool_result`) источниками не считаются:
    модель могла прочитать их и не опереться ни на одну. `searched` — был ли
    поиск с результатами; ошибка поиска приходит объектом, а не списком.
    """
    parts, urls, searched = [], [], False
    for block in (data or {}).get("content") or ():
        if not isinstance(block, dict):
            continue
        kind = block.get("type")
        if kind == "text":
            parts.append(str(block.get("text") or ""))
            for cite in block.get("citations") or ():
                url = cite.get("url") if isinstance(cite, dict) else None
                if isinstance(url, str) and url.startswith(("http://", "https://")) \
                        and url not in urls:
                    urls.append(url)
        elif kind == "web_search_tool_result" and isinstance(block.get("content"), list):
            searched = True
    return {"urls": urls, "text": "".join(parts), "searched": searched}


def _message_text(name: str, data) -> str:
    """
    Текст ответа. У GLM и Qwen рядом с ответом лежат выдержки из найденных
    страниц (`web_search[].content`, `search_info`): сбор всех полей `content`
    подряд засчитал бы бренд, названный в чужой выдержке, упоминанием в ответе.
    """
    try:
        if name in ("perplexity", "deepseek", "glm"):
            return str(data["choices"][0]["message"]["content"] or "")
        if name == "qwen":
            output = data["output"]
            if output.get("choices"):
                return str(output["choices"][0]["message"]["content"] or "")
            return str(output.get("text") or "")
    except (KeyError, IndexError, TypeError, AttributeError):
        pass
    return _text_anywhere(data)


def _bare(host: str) -> str:
    """
    Хост без порта и без ведущего `www.`. Не `lstrip("www.")`: тот срезает
    любые `w` и точки, и `wise.com` становился `ise.com` — чужой сайт
    засчитывался своим, а `wikipedia.org` выходил в отчёт как `ikipedia.org`.
    """
    from .core import bare_host
    return bare_host(host)


def _host(url: str) -> str:
    match = re.match(r"https?://([^/?#]+)", url or "", re.I)
    return _bare(match.group(1)) if match else ""


def measure(prompts: list, domain: str, brand: str = "", providers: list = None,
            runs: int = 3, cfg: dict = None, env: dict = None,
            pause: float = 0.5, on_step=None) -> dict:
    """
    Задаёт каждый вопрос `runs` раз каждому провайдеру и считает доли.

    Доля, а не «да/нет»: ответ недетерминирован, и один прогон не отличает
    «нас цитируют» от «повезло».
    """
    # --domain принимает и адрес целиком: `https://example.com/` — тоже домен
    domain = re.sub(r"^[a-z][a-z0-9+.-]*://", "", (domain or "").strip(), flags=re.I)
    domain = _bare(domain.split("/")[0])
    if not domain:
        raise SourceError(tr("не указан домен: --domain example.com"))
    providers = providers or available(env)
    if not providers:
        raise SourceError(
            tr("ни одного ключа не найдено. Замер цитируемости — единственная "
               "часть пакета, которой нужны ключи и деньги; всё остальное "
               "работает без них.\n    Нужен хотя бы один:\n      {a0}",
               a0="\n      ".join(missing_keys())))

    brand_re = re.compile(re.escape(brand), re.I) if brand else None
    results, errors, answers = [], [], []
    for prompt in prompts:
        for name in providers:
            hits, mentions, cited, competitors, failed = 0, 0, [], {}, 0
            url_hits = {}
            for sample in range(1, max(1, runs) + 1):
                try:
                    answer = ask(name, prompt, cfg, env)
                except SourceError as exc:
                    failed += 1
                    # Тело ответа провайдера в ошибке бывает с ключом внутри;
                    # ошибки уходят в JSON замера и на экран — без него.
                    errors.append(keys.mask(f"{name}: {exc}", [_key(name, env)]
                                            + keys.secret_values(PROVIDERS[name]["env"])))
                    continue
                # Сам ответ тоже сохраняется: по нему `cite --import-answers` считает
                # упоминания и рекомендации так же, как по ответам из приложения.
                answers.append({"engine": name, "prompt": prompt, "sample": sample,
                                "collected_via": "api", "text": answer.get("text") or "",
                                "urls": list(answer.get("urls") or ()),
                                "searched": answer.get("searched", True)})
                hosts = [_host(u) for u in answer["urls"]]
                own = [u for u, h in zip(answer["urls"], hosts)
                       if h == domain or h.endswith("." + domain)]
                if own:
                    hits += 1
                    cited += own
                    for url in set(own):
                        url_hits[url] = url_hits.get(url, 0) + 1
                for other in hosts:
                    if other and other != domain and not other.endswith("." + domain):
                        competitors[other] = competitors.get(other, 0) + 1
                if brand_re and brand_re.search(answer["text"] or ""):
                    mentions += 1
                if on_step:
                    on_step(prompt, name)
                time.sleep(pause)
            done = max(1, runs) - failed
            results.append({
                "prompt": prompt,
                "provider": name,
                "collected_via": "api",
                "runs": done,
                "failed": failed,
                "cited": hits,
                "cited_share": (hits / done) if done else 0.0,
                "brand_mentions": mentions,
                "urls": sorted(set(cited)),
                # в скольких прогонах адрес был среди источников
                "url_hits": dict(sorted(url_hits.items())),
                "top_competitors": sorted(competitors.items(),
                                          key=lambda kv: -kv[1])[:8],
            })
    out = {"results": results, "errors": errors, "domain": domain,
           "brand": brand, "providers": providers, "runs": runs,
           "collected_via": "api", "answers": answers,
           "notes": notes_for(providers)}
    out["summary_table"] = summary_table(out)
    return out


def summary_table(result: dict) -> list:
    """
    Одна таблица по всем провайдерам: строка на пару «провайдер × способ сбора».

    Способ сбора — отдельная колонка, а не сумма: API и приложение отвечают
    по-разному. Замер старше 2.0 без поля `collected_via` — это API: других
    способов `cite --send` не знал.
    """
    default = result.get("collected_via") if isinstance(result.get("collected_via"), str) else "api"
    rows = {}
    for row in result.get("results") or ():
        key = (row.get("provider") or "", row.get("collected_via") or default)
        cell = rows.setdefault(key, {"provider": key[0], "collected_via": key[1], "prompts": 0,
                                     "runs": 0, "cited": 0, "brand_mentions": 0, "failed": 0})
        cell["prompts"] += 1
        for field in ("runs", "cited", "brand_mentions", "failed"):
            cell[field] += int(row.get(field) or 0)
    out = []
    for key in sorted(rows):
        cell = rows[key]
        cell["cited_share"] = cell["cited"] / cell["runs"] if cell["runs"] else 0.0
        cell["mention_share"] = cell["brand_mentions"] / cell["runs"] if cell["runs"] else 0.0
        out.append(cell)
    return out


def skipped_note(chosen: list, env: dict = None) -> str:
    """`--provider all`: одна строка о тех, у кого нет ключа, — без отказа от замера."""
    ready = set(available(env))
    missing = [n for n in sorted(chosen) if n not in ready and n in PROVIDERS]
    if not missing:
        return ""
    return tr("Пропущены без ключа ({a0}): {a1}", a0=len(missing),
              a1=", ".join(f"{PROVIDERS[n]['title']} — {PROVIDERS[n]['env'][0]}"
                           for n in missing))


def notes_for(providers: list) -> list:
    """Оговорки, без которых цифру нельзя показывать."""
    out = [
        tr("Замерен API, а не приложение. Совпадение с тем, что видит человек "
           "в ChatGPT или Gemini, есть, равенства нет — и в первую очередь "
           "потому, что в приложении поиск включается иначе."),
        tr("Ответ недетерминирован: тот же вопрос дважды даёт разные источники. "
           "Поэтому в таблице доля прогонов, а не «да/нет». Одного прогона "
           "не хватает ни на какой вывод."),
        tr("Цитируемость почти не зависит от того, что можно поправить в файлах "
           "проекта. По данным Ahrefs на 75 000 брендов она сильнее всего "
           "связана с упоминаниями вне сайта (0,66–0,74), а с числом страниц — "
           "0,19. Этот замер — термометр, а не лечение."),
    ]
    for name in providers or ():
        meta = PROVIDERS.get(name)
        if meta and meta.get("note"):
            out.append(f"{meta['title']} — {tr(meta['note'])}")
    return out


def read_prompts(path: str) -> list:
    """
    Вопросы: по одному в строке. Пустые строки и `#` пропускаются.
    prompts.csv с колонками id и prompt читается как набор `indexgap prompts`.
    """
    from .core import read_text

    if not os.path.exists(path):
        raise SourceError(tr("Файл с вопросами {a0} не найден.", a0=path))
    if path.lower().endswith(".csv"):
        from .prompts import read_prompts as read_set
        return [row["prompt"] for row in read_set(path)["rows"]]
    text, _ = read_text(path)
    out = [line.strip() for line in text.splitlines()
           if line.strip() and not line.strip().startswith("#")]
    if not out:
        raise SourceError(tr("{a0}: ни одного вопроса.", a0=path))
    return out


def prompts_from_keywords(rows: list, field: str, limit: int = 10) -> list:
    """
    Вопросы из семантики: берутся самые частотные ключи как есть.

    Спрашивать надо тем языком, которым спрашивает человек, а не «расскажи
    про наш бренд»: цитируют в ответе на вопрос пользователя, а не на запрос
    о компании.
    """
    seen, out = set(), []
    for row in rows or ():
        value = (row.get(field) or "").strip()
        key = value.lower()
        if value and key not in seen:
            seen.add(key)
            out.append(value)
        if len(out) >= limit:
            break
    return out


def read_result(path: str) -> dict:
    """
    JSON замера `indexgap cite` → {"cite-<провайдер>": {адрес: прогонов}} —
    в той же форме, в какой doctor держит цитирования Copilot.
    """
    data = load_result(path)
    rows = data["results"]
    out = {}
    for row in rows:
        if not isinstance(row, dict) or not row.get("provider"):
            continue
        bucket = out.setdefault("cite-" + str(row["provider"]), {})
        hits = row.get("url_hits")
        if not isinstance(hits, dict):          # замер до 1.20: только список
            hits = {u: 1 for u in row.get("urls") or ()}
        for url, n in hits.items():
            bucket[url] = bucket.get(url, 0) + int(n or 0)
    return {"cited": out, "domain": data.get("domain", ""),
            "runs": data.get("runs"), "providers": data.get("providers") or []}



# ── сравнение с прошлым замером ───────────────────────────────────────────────

# Изменение доли считается заметным при p ≤ этого. 0,1, а не 0,05: прогонов
# мало, и строгий порог не увидел бы почти ничего; ложная тревога здесь дешевле
# пропущенного сдвига — человек перепроверит замером.
NOTABLE_P = 0.1


def fisher_p(a: int, n1: int, b: int, n2: int) -> float:
    """
    Двусторонний точный тест Фишера для «a из n1» против «b из n2».

    Точный, а не z-тест: на трёх прогонах нормальное приближение врёт, и
    «0 из 3 → 2 из 3» выглядело бы ростом, хотя это шум.
    """
    from math import comb
    hits = a + b
    total = n1 + n2
    if not n1 or not n2 or hits in (0, total):
        return 1.0
    denom = comb(total, hits)

    def prob(k):
        return comb(n1, k) * comb(n2, hits - k) / denom

    observed = prob(a)
    lo, hi = max(0, hits - n2), min(n1, hits)
    return min(1.0, sum(p for p in (prob(k) for k in range(lo, hi + 1))
                        if p <= observed * (1 + 1e-9)))


def _host_counts(rows: list) -> dict:
    out = {}
    for row in rows:
        for host, n in row.get("top_competitors") or ():
            out[host] = out.get(host, 0) + n
    return out


def compare(current: dict, previous: dict) -> dict:
    """
    Что изменилось с прошлого замера — и что из этого не шум.

    Сравниваются только пары «вопрос × провайдер», которые были в обоих
    замерах: новый вопрос — не рост, убранный — не падение.
    """
    def index(result):
        return {(r.get("prompt"), r.get("provider")): r
                for r in (result or {}).get("results") or () if isinstance(r, dict)}

    cur, old = index(current), index(previous)
    rows = []
    for key in sorted(set(cur) & set(old)):
        c, o = cur[key], old[key]
        n2, n1 = int(c.get("runs") or 0), int(o.get("runs") or 0)
        b, a = int(c.get("cited") or 0), int(o.get("cited") or 0)
        if not n1 or not n2:
            continue
        p = fisher_p(a, n1, b, n2)
        rows.append({"prompt": key[0], "provider": key[1],
                     "before": [a, n1], "after": [b, n2],
                     "delta": b / n2 - a / n1, "p": p, "notable": p <= NOTABLE_P,
                     "new_urls": sorted(set(c.get("urls") or ()) - set(o.get("urls") or ())),
                     "lost_urls": sorted(set(o.get("urls") or ()) - set(c.get("urls") or ()))})

    providers = []
    for name in sorted({k[1] for k in set(cur) & set(old)}):
        mine = [r for r in rows if r["provider"] == name]
        a = sum(r["before"][0] for r in mine)
        n1 = sum(r["before"][1] for r in mine)
        b = sum(r["after"][0] for r in mine)
        n2 = sum(r["after"][1] for r in mine)
        if not n1 or not n2:
            continue
        p = fisher_p(a, n1, b, n2)
        was = _host_counts([old[k] for k in old if k[1] == name and k in cur])
        now = _host_counts([cur[k] for k in cur if k[1] == name and k in old])
        top_now = {h for h, _ in sorted(now.items(), key=lambda kv: -kv[1])[:10]}
        top_was = {h for h, _ in sorted(was.items(), key=lambda kv: -kv[1])[:10]}
        providers.append({"provider": name, "before": [a, n1], "after": [b, n2],
                          "delta": b / n2 - a / n1, "p": p, "notable": p <= NOTABLE_P,
                          "competitors_new": sorted(top_now - set(was)),
                          "competitors_gone": sorted(top_was - set(now))})
    return {
        "rows": rows,
        "providers": providers,
        "only_now": sorted(f"[{k[1]}] {k[0]}" for k in set(cur) - set(old)),
        "only_before": sorted(f"[{k[1]}] {k[0]}" for k in set(old) - set(cur)),
        "domain_changed": (current or {}).get("domain") != (previous or {}).get("domain"),
    }


def load_result(path: str) -> dict:
    """Полный JSON замера — для сравнения нужен он, а не только адреса."""
    if not os.path.exists(path):
        raise SourceError(tr("Файл замера {a0} не найден.", a0=path))
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        raise SourceError(tr("{a0}: не JSON замера cite ({a1})", a0=path, a1=exc))
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise SourceError(tr("{a0}: это не результат `indexgap cite --send` — нет "
                             "поля results", a0=path))
    return data
