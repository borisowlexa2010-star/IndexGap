# -*- coding: utf-8 -*-
"""
Поисковики. Их больше одного, и ведут они себя по-разному.

Две отдельные задачи, которые легко перепутать:

  * **сообщить об обновлении.** IndexNow транслирует один запрос всем
    участникам протокола — их состав меняется, поэтому список тянется
    из реестра, а не зашит в код. Google в протоколе НЕ участвует
    и никогда не участвовал: для него работают только sitemap и Search Console.

  * **проверить, попало ли в индекс.** У каждого поисковика свой индекс
    и свои критерии. Страница может быть в Bing и не быть в Google —
    и это ценный диагностический сигнал, а не мелочь: значит краулер
    её обошёл и принял, а спор идёт о качестве, не о технике.
"""

from __future__ import annotations

import json
import os
import time
from . import refdata
from .i18n import N_, tr

# Список участников, адрес реестра и лимит батча — справочные данные
# (`indexgap/data/indexnow.json`, с источником и датой), а не код.
_INDEXNOW = refdata.load("indexnow.json")
REGISTRY_URL = _INDEXNOW["registry"]
REGISTRY_CACHE = "engines.json"
CACHE_TTL = 7 * 24 * 3600


def cache_dir() -> str:
    """
    Кэш реестра живёт в домашнем каталоге пользователя, а не рядом со страницами.
    Служебный файл в каталоге контента уезжает в сборку статического сайта
    и попадает на прод — этого быть не должно.
    """
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(
        os.path.expanduser("~"), ".cache")
    path = os.path.join(base, "indexgap")
    try:
        os.makedirs(path, mode=0o700, exist_ok=True)
        return path
    except OSError:
        # Общий /tmp как запасной кэш не годится: файл с известным именем там
        # может заранее положить другой пользователь машины. Нет кэша — нет кэша.
        return ""

# Состав на момент проверки (`indexnow.json`). Используется, когда реестр
# недоступен — например, в CI без сети. Актуальный список берётся из реестра.
FALLBACK_PARTICIPANTS = dict(_INDEXNOW["participants"])

# Кто НЕ участвует и что с этим делать. Показывается человеку явно:
# молчаливое «отправлено» создаёт ложное ощущение, что покрыты все.
NON_PARTICIPANTS = {
    "google": N_("не поддерживает IndexNow. Остаются sitemap и Search Console — проверка индексации в отчёте, отправка через интерфейс."),
    "baidu": N_("своя система подачи, требует отдельной регистрации."),
}


def fetch_participants(cache_path_dir: str = None, timeout: int = 15,
                       offline: bool = False) -> dict:
    """
    Кто сегодня принимает IndexNow. Реестр кэшируется на неделю:
    он меняется редко, а в CI сети может не быть вовсе.
    """
    import urllib.request
    import http.client
    folder = cache_path_dir or cache_dir()
    cache_path = os.path.join(folder, REGISTRY_CACHE) if folder else ""
    if cache_path and os.path.exists(cache_path):
        try:
            age = time.time() - os.path.getmtime(cache_path)
            with open(cache_path, "r", encoding="utf-8") as fh:
                cached = json.load(fh)
            if age < CACHE_TTL and isinstance(cached, dict) and cached:
                return {"participants": cached, "source": tr("кэш")}
        except (OSError, ValueError, RecursionError):
            # Битый кэш (не UTF-8, обрезанный JSON) — просто нет кэша.
            pass

    if offline:
        return {"participants": dict(FALLBACK_PARTICIPANTS), "source": tr("встроенный список")}

    try:
        from .core import request
        with urllib.request.urlopen(request(REGISTRY_URL), timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if isinstance(data, dict) and data and cache_path:
            from .core import write_file
            try:
                write_file(cache_path, json.dumps(data, ensure_ascii=False, indent=2))
            except OSError:
                pass
            return {"participants": data, "source": tr("реестр indexnow.org")}
    except (OSError, json.JSONDecodeError, ValueError, TimeoutError,
            http.client.HTTPException):
        # Сбой сети любого вида — встроенный список, а не трассировка.
        pass

    return {"participants": dict(FALLBACK_PARTICIPANTS), "source": tr("встроенный список")}


def describe_coverage(engines_seen: list) -> list:
    """Что осталось непокрытым — говорим прямо, а не умалчиваем."""
    notes = []
    seen = {e.lower() for e in engines_seen if e}
    for engine, why in NON_PARTICIPANTS.items():
        if engine not in seen:
            notes.append(f"{engine}: {tr(why)}")
    return notes
