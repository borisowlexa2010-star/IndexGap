# -*- coding: utf-8 -*-
"""
Атрибуция переходов из ИИ-ассистентов: `indexgap analytics`, `check --forms`,
сводка переходов людей в `doctor --logs`.

Генератор, а не интеграция: пакет не ходит ни в GA4, ни в Метрику. Он печатает
то, что человек вставляет туда сам:

* GA4 — регулярное выражение для своей группы каналов «AI». Встроенный канал
  AI Assistant (с 13.05.2026) не включает Perplexity, а переходы из приложения
  ChatGPT приходят без referrer и уходят в Direct или Unassigned. Своя группа
  должна стоять выше Referral: GA4 относит сеанс к первому подходящему каналу.
  Выражение — RE2 (без lookahead и обратных ссылок), точки экранированы:
  `chatgpt.com` без экранирования совпал бы и с `chatgptxcom`.
* Яндекс Метрика — условие сегмента по реферу. Отдельного источника для ИИ в
  Метрике нет, Алиса UTM-меток не ставит. Точка записана как `[.]`, а не `\\.`:
  выражение вставляется и в фильтр API внутри кавычек, где обратная косая
  черта — экранирование самой строки.
* Поле формы «Откуда вы о нас узнали?» — то, что ловит переходы без referrer.

Домены ассистентов — данные (`data/ai_referrers.json`, с источником и датой),
не код. Группа «Maps» для переходов с карт — из `data/maps.json` (`indexgap/maps.py`).
"""

from __future__ import annotations

import os
import re
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urlsplit

from . import refdata
from .core import SourceError, bare_host, read_text
from .i18n import tr

DATA_DIR = refdata.DATA_DIR
_HOST_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+$")


def load_data(name: str) -> dict:
    """JSON из `indexgap/data/` — то же, что `refdata.load` (старое имя)."""
    return refdata.load(name)


def referrers() -> dict:
    """Справочник доменов ИИ-ассистентов (`ai_referrers.json`)."""
    return refdata.load("ai_referrers.json")


_bare = bare_host


def hosts(data: dict = None) -> list:
    """Все домены ассистентов, без повторов, по алфавиту."""
    data = data or referrers()
    out = set()
    for entry in data.get("assistants") or ():
        for host in entry.get("hosts") or ():
            out.add(_bare(host))
    return sorted(out)


def _paths(data: dict = None) -> list:
    data = data or referrers()
    return sorted({p.strip().lower() for e in data.get("assistants") or ()
                   for p in e.get("paths") or ()})


def _params(data: dict = None) -> list:
    """Метки, которые поисковик сам ставит в адрес перехода из ответа ИИ."""
    data = data or referrers()
    return sorted({p for e in data.get("assistants") or () for p in e.get("params") or ()})


def _escaped(host: str, dot: str) -> str:
    if not _HOST_RE.match(host):
        raise SourceError(tr("ai_referrers.json: «{a0}» — не доменное имя", a0=host))
    return host.replace(".", dot)


def ga4_regex(data: dict = None) -> str:
    """
    Условие «Источник сеанса соответствует регулярному выражению» для канала «AI».

    Источник сеанса в GA4 — домен без пути, поэтому `yandex.ru/chat` сюда не
    входит: по домену это обычный поиск Яндекса. Его ловит сегмент Метрики.
    """
    alt = "|".join(_escaped(h, r"\.") for h in hosts(data))
    return r"^(.*\.)?(" + alt + r")$"


def metrika_regex(data: dict = None) -> str:
    """Условие сегмента Метрики по реферу: домены ассистентов и пути вроде yandex.ru/chat."""
    alt = "|".join(_escaped(h, "[.]") for h in hosts(data))
    parts = ["(" + alt + ")(:[0-9]+)?"]
    for path in _paths(data):
        host, _, rest = path.partition("/")
        parts.append(_escaped(host, "[.]") + "/" + re.sub(r"[^a-z0-9/_-]", "", rest))
    return r"^https?://([^/?#]*[.])?(" + "|".join(parts) + r")([/?#]|$)"


def metrika_filter(data: dict = None) -> str:
    return "ym:s:referer=~'" + metrika_regex(data) + "'"


def classify(referer: str, target: str = "", data: dict = None) -> str:
    """
    Имя ассистента по реферу, иначе по `utm_source` адреса, иначе по метке
    самого поисковика (`googsrc=ai-uk`); пустая строка — не ИИ.

    Домен засчитывается целиком или поддоменом: `chat.openai.com` — ChatGPT,
    `notchatgpt.com` — нет.
    """
    data = data or referrers()
    found = _by_url(referer or "", data)
    if found:
        return found
    try:
        query = urlsplit(target or "").query
    except ValueError:
        return ""
    pairs = parse_qsl(query)
    for key, value in pairs:
        if key.lower() == "utm_source" and value:
            found = _by_url(value, data)
            if found:
                return found
    # Метка самого поисковика: googsrc=ai-uk Google ставит на ссылки из
    # AI Overviews и AI Mode, а реферер у них — обычный google.com.
    marks = {f"{key}={value}".lower() for key, value in pairs}
    for entry in data.get("assistants") or ():
        if marks & {p.lower() for p in entry.get("params") or ()}:
            return entry.get("name") or ""
    return ""


def _by_url(value: str, data: dict) -> str:
    value = value.strip()
    if not value or value == "-":
        return ""
    if "://" not in value:
        value = "//" + value
    try:
        parts = urlsplit(value.lower())
        host = _bare(parts.hostname or "")
    except ValueError:
        return ""
    if not host:
        return ""
    path = parts.path or "/"
    for entry in data.get("assistants") or ():
        for known in entry.get("hosts") or ():
            known = _bare(known)
            if host == known or host.endswith("." + known):
                return entry.get("name") or known
        for known in entry.get("paths") or ():
            known_host, _, rest = known.lower().partition("/")
            rest = "/" + rest
            if host == _bare(known_host) and (path == rest or path.startswith(rest + "/")):
                return entry.get("name") or known
    return ""


# ── поле формы ────────────────────────────────────────────────────────────────

FORM_TEXT = {
    "ru": {"question": "Откуда вы о нас узнали?", "choose": "Выберите",
           "google": "Google AI (обзоры, Gemini)", "alice": "Алиса", "other": "Другое",
           "other_hint": "Если другое — откуда"},
    "en": {"question": "How did you hear about us?", "choose": "Choose one",
           "google": "Google AI (Overviews, Gemini)", "alice": "Alice (Yandex)",
           "other": "Other", "other_hint": "If other, where"},
}


def form_snippet(lang: str = "ru") -> str:
    """HTML поля «Откуда вы о нас узнали?» — необязательного, чтобы не терять заявки."""
    words = FORM_TEXT.get(lang) or FORM_TEXT["ru"]
    options = [("", words["choose"]), ("chatgpt", "ChatGPT"), ("perplexity", "Perplexity"),
               ("google-ai", words["google"]), ("alice", words["alice"]),
               ("claude", "Claude"), ("other", words["other"])]
    lines = [f'<label for="lead-source">{words["question"]}</label>',
             '<select id="lead-source" name="lead_source">']
    lines += [f'  <option value="{value}">{text}</option>' for value, text in options]
    lines += ["</select>",
              f'<input type="text" name="lead_source_other" placeholder="{words["other_hint"]}" '
              f'aria-label="{words["other_hint"]}">']
    return "\n".join(lines)


# ── check --forms ─────────────────────────────────────────────────────────────

# Поля, которыми человек оставляет контакт.
_CONTACT_TOKENS = {"email", "e-mail", "mail", "phone", "tel", "telephone", "mobile", "whatsapp",
                   "telegram", "phone_number", "phonenumber"}
_CONTACT_RU = re.compile(r"телефон|почт|e-?mail|номер|whatsapp|telegram", re.I)
_SEARCH_NAMES = {"q", "s", "query", "search", "keyword", "keywords", "search_query", "term"}
_NOT_LEAD = re.compile(r"search|поиск|comment|коммент|login|log-in|signin|sign-in|вход|"
                       r"checkout|cart|basket|корзин", re.I)
_SUBSCRIBE = re.compile(r"subscri|newsletter|рассылк|подпис|digest|дайджест|waitlist|"
                        r"wait-list|early.access|лист ожидания", re.I)
# Поле источника: имя, подпись или вопрос рядом.
_SOURCE = re.compile(
    r"(?:^|[^a-z])(?:lead_?source|source|referr?al|referrer|hdyhau)(?:$|[^a-z])|"
    r"hear(?:d)?[ _-]?(?:about|from)|how[ _-]?did[ _-]?you[ _-]?(?:hear|find|learn)|"
    r"where[ _-]?did[ _-]?you[ _-]?(?:hear|find)|found[ _-]?us|how[ _-]?heard|"
    r"откуда[^?]{0,40}узнал|как[^?]{0,40}узнал|узнали о нас|источник", re.I)
_AI_OPTION = re.compile(r"chatgpt|perplexity|алис|alice|claude|gemini", re.I)
_NOT_FILLABLE = {"hidden", "submit", "button", "reset", "image", "checkbox", "radio", "file"}


class _Forms(HTMLParser):
    """Формы страницы: поля, подписи, текст внутри. Только живая разметка."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.forms = []
        self._form = None
        self._skip = 0          # внутри <template>, <noscript>, <script>, <style>
        self._option = False

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag in ("template", "noscript", "script", "style"):
            self._skip += 1
            return
        if self._skip:
            return
        if tag == "form":
            self._form = {"attrs": " ".join(f"{k}={v}" for k, v in a.items()),
                          "role": a.get("role", "").lower(),
                          "action": a.get("action", ""), "fields": [], "text": [],
                          "options": []}
            self.forms.append(self._form)
            return
        form = self._form
        if form is None:
            return
        if tag in ("input", "select", "textarea"):
            kind = (a.get("type") or ("text" if tag == "input" else tag)).lower()
            label = " ".join(a.get(k, "") for k in ("name", "id", "placeholder", "aria-label",
                                                     "title", "autocomplete"))
            form["fields"].append({"tag": tag, "type": kind, "name": a.get("name", "").lower(),
                                   "autocomplete": a.get("autocomplete", "").lower(),
                                   "label": label})
            if kind in ("submit", "button"):
                form["text"].append(a.get("value", ""))
        elif tag == "option":
            self._option = True
        elif tag == "button":
            form["text"].append(" ".join(a.get(k, "") for k in ("name", "value", "aria-label")))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag in ("template", "noscript", "script", "style"):
            self._skip -= 1

    def handle_endtag(self, tag):
        if tag in ("template", "noscript", "script", "style"):
            self._skip = max(0, self._skip - 1)
        elif tag == "form" and not self._skip:
            self._form = None
        elif tag == "option":
            self._option = False

    def handle_data(self, data):
        if self._skip or self._form is None:
            return
        if self._option:
            self._form["options"].append(data)
        else:
            self._form["text"].append(data)


def _tokens(text: str) -> set:
    return {t for t in re.split(r"[^a-z0-9_-]+", (text or "").lower()) if t} | \
        {t for t in re.split(r"[^a-z0-9]+", (text or "").lower()) if t}


def _is_contact(field: dict) -> bool:
    if field["type"] in ("email", "tel"):
        return True
    if field["type"] in _NOT_FILLABLE:
        return False
    if field["autocomplete"].split(" ")[-1] in ("email", "tel", "tel-national"):
        return True
    return bool(_tokens(field["label"]) & _CONTACT_TOKENS) or bool(_CONTACT_RU.search(field["label"]))


def _is_phone(field: dict) -> bool:
    """Телефон, а не почта: форма из одного телефона — «перезвоните мне», заявка."""
    if field["type"] == "tel" or field["autocomplete"].split(" ")[-1] in ("tel", "tel-national"):
        return True
    if field["type"] == "email":
        return False
    tokens = _tokens(field["label"])
    return bool(tokens & {"phone", "tel", "telephone", "mobile", "whatsapp", "phone_number",
                          "phonenumber"}) or bool(re.search(r"телефон|номер", field["label"], re.I))


def form_kind(form: dict) -> str:
    """
    `lead` — форма заявки, иначе почему нет: `search`, `login`, `subscribe`,
    `other` (служебная: комментарий, корзина) или `no-contact`.
    """
    fields = form["fields"]
    fillable = [f for f in fields if f["type"] not in _NOT_FILLABLE]
    if form["role"] == "search" or any(f["type"] == "search" for f in fields):
        return "search"
    if any(f["type"] == "password" for f in fields):
        return "login"
    contact = [f for f in fillable if _is_contact(f)]
    if not contact:
        if any(f["name"] in _SEARCH_NAMES for f in fillable):
            return "search"
        return "no-contact"
    if _NOT_LEAD.search(form["attrs"]):
        return "other"
    if len(fillable) <= 1:
        # Одна почта — подписка; один телефон — «перезвоните мне», это заявка.
        return "lead" if _is_phone(contact[0]) else "subscribe"
    words = form["attrs"] + " " + " ".join(form["text"])
    if (len(fillable) == 2 and not any(f["tag"] == "textarea" for f in fillable)
            and _SUBSCRIBE.search(words)):
        return "subscribe"
    return "lead"


def has_source_field(form: dict) -> bool:
    """Есть ли в форме вопрос об источнике: поле, подпись или варианты с ИИ-ассистентами."""
    for field in form["fields"]:
        if field["type"] == "hidden":
            continue
        if _SOURCE.search(field["label"]):
            return True
    if _SOURCE.search(" ".join(form["text"])):
        return True
    return len([o for o in form["options"] if _AI_OPTION.search(o)]) >= 2


def forms_in(html: str) -> list:
    if "<form" not in (html or "").lower():
        return []
    parser = _Forms()
    try:
        parser.feed(html)
        parser.close()
    except Exception:                            # noqa: BLE001 — битая разметка не роняет check
        pass
    return parser.forms


def lead_forms_without_source(html: str) -> int:
    """Сколько форм заявки на странице без вопроса «Откуда вы о нас узнали?»."""
    return sum(1 for form in forms_in(html)
               if form_kind(form) == "lead" and not has_source_field(form))


def check_forms(pages: list) -> list:
    """
    `no-source-field` (заметка): на странице форма заявки, а вопроса об источнике нет.

    Читает файл страницы с диска заново: исходник целиком в памяти не держится,
    а разбор форм нужен только с `--forms`.
    """
    issues = []
    for page in pages:
        path = getattr(page, "path", "")
        if not path or not os.path.isfile(path):
            continue
        try:
            text, _ = read_text(path)
        except SourceError:
            continue
        if not lead_forms_without_source(text):
            continue
        issues.append(("info", page.url, "no-source-field",
                       tr("форма заявки без поля «Откуда вы о нас узнали?»: переход из "
                          "приложения ИИ-ассистента часто приходит без referrer и в "
                          "аналитике выглядит прямым заходом, а ответ человека в форме "
                          "его сохранит. Готовое поле печатает `indexgap analytics --form`")))
    return issues


# ── indexgap analytics ────────────────────────────────────────────────────────

def build(parts: tuple = ("ga4", "metrika", "form"), form_lang: str = "ru") -> dict:
    data = referrers()
    out = {"source": data.get("source", ""), "date": data.get("date", ""),
           "hosts": hosts(data), "paths": _paths(data)}
    if "ga4" in parts or "metrika" in parts:
        out["url_params"] = _params(data)
    if "metrika" in parts and out["url_params"]:
        out["metrika_params_filter"] = " OR ".join(
            f"ym:s:startURL=@'{p}'" for p in out["url_params"])
    if "ga4" in parts:
        out["ga4_regex"] = ga4_regex(data)
    if "metrika" in parts:
        out["metrika_regex"] = metrika_regex(data)
        out["metrika_filter"] = metrika_filter(data)
    if "form" in parts:
        out["form_html"] = form_snippet(form_lang)
    if "ga4" in parts or "metrika" in parts:
        # Группа «Maps»: переходы с карт (data/maps.json) — рядом с группой «AI».
        from . import maps
        out.update(maps.build(parts))
    return out


def render(result: dict) -> list:
    """Текст для консоли и для `--out` (Markdown)."""
    data = referrers()
    lines = []
    if "ga4_regex" in result:
        lines += [tr("## GA4: своя группа каналов «AI»"), "",
                  tr("Администратор → Отображение данных → Группы каналов → создай группу "
                     "(копию стандартной) и добавь канал «AI» с условием «Источник сеанса» "
                     "соответствует регулярному выражению:"), "",
                  "    " + result["ga4_regex"], "",
                  tr("Поставь канал «AI» выше Referral: GA4 относит сеанс к первому "
                     "подходящему каналу сверху, и под Referral переходы из ИИ заберёт он."),
                  tr("Встроенный канал AI Assistant (с {a0}) не включает Perplexity, а "
                     "переходы из приложения ChatGPT часто приходят без referrer и попадают "
                     "в Direct или Unassigned — их ловит поле формы ниже.",
                     a0=data.get("ga4_ai_channel_since", "")), ""]
        if result.get("paths"):
            lines += [tr("Не вошло: {a0} — в GA4 источник сеанса это домен без пути, и по "
                         "домену это обычный поиск. Такие переходы видит сегмент Метрики.",
                         a0=", ".join(result["paths"])), ""]
    if "metrika_regex" in result:
        lines += [tr("## Яндекс Метрика: сегмент «Переходы из ИИ»"), "",
                  tr("Сегмент → условие по полю «Реферер» → «соответствует регулярному "
                     "выражению»:"), "",
                  "    " + result["metrika_regex"], "",
                  tr("То же для API Метрики (параметр filters):"), "",
                  "    " + result["metrika_filter"], "",
                  tr("Отдельного источника для ИИ в Метрике нет, а Алиса не ставит UTM-меток: "
                     "переход виден только по реферу. Точка записана как [.] — так выражение "
                     "одинаково работает и в интерфейсе, и внутри кавычек фильтра API."), ""]
    if result.get("url_params"):
        lines += [tr("## Google: переходы из AI Overviews и AI Mode"), "",
                  tr("Реферер у них тот же, что у обычного поиска, поэтому ни канал «AI», ни "
                     "сегмент по реферу их не видят. Исключение — посетители из "
                     "Великобритании: для них Google добавляет в адрес страницы {a0}.",
                     a0=", ".join(result["url_params"])), ""]
        if "ga4_regex" in result:
            lines.append(tr("GA4: в отчёте или исследовании фильтр «Целевая страница + строка "
                            "запроса» содержит {a0}.", a0=result["url_params"][0]))
        if "metrika_params_filter" in result:
            lines.append(tr("Метрика: сегмент «Страница входа» содержит {a0}; для API "
                            "(параметр filters): {a1}", a0=result["url_params"][0],
                            a1=result["metrika_params_filter"]))
        lines += [tr("Это только Великобритания, а не весь трафик из ответов Google. Редиректы "
                     "сайта должны сохранять параметры адреса, иначе метка теряется."),
                  tr("По всем странам клики и показы из ответов Google даёт отчёт по "
                     "генеративному ИИ в Search Console: выгрузи его и запусти "
                     "indexgap google-ai."), ""]
    if "form_html" in result:
        lines += [tr("## Поле формы «Откуда вы о нас узнали?»"), "",
                  tr("Переход без referrer (приложение ChatGPT, ответ Алисы, совет из чата) "
                     "аналитика не опознает, а человек ответит сам. Поле лучше оставить "
                     "необязательным: обязательное отнимает заявки."), "", "```html",
                  result["form_html"], "```", "",
                  tr("Найти формы заявки без такого поля: indexgap check --forms"), ""]
    if "maps_ga4_regex" in result or "maps_metrika_regex" in result:
        from . import maps
        lines += maps.render(result)
    lines.append(tr("Домены ассистентов: {a0} (indexgap/data/ai_referrers.json, {a1})",
                    a0=len(result["hosts"]) + len(result.get("paths") or ()),
                    a1=result.get("date", "")))
    return lines
