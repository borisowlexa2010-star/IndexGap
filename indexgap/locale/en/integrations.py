# -*- coding: utf-8 -*-
"""integrations — внешние сервисы и ключи, English."""

MESSAGES = {
    # ── итог проверки ─────────────────────────────────────────────────────────
    "ключ принят": "key accepted",
    "сервис отвечает": "the service answers",
    "ключ отклонён ({a0}): проверь, что он скопирован целиком, не отозван и выдан для этого сервиса и региона":
        "key rejected ({a0}): check that it was copied in full, has not been revoked "
        "and was issued for this service and region",
    "ключ принят, но сервис ответил 429 — исчерпан лимит запросов или баланс; повтори позже или проверь оплату":
        "key accepted, but the service answered 429 — the rate limit or the balance "
        "is used up; try again later or check billing",
    "нет связи с {a0}: {a1}. Проверь сеть, прокси или файрвол — о ключе это ничего не говорит":
        "cannot reach {a0}: {a1}. Check the network, proxy or firewall — this says "
        "nothing about the key",
    "неожиданный ответ ({a0}): ключ, возможно, рабочий, но проверить не удалось — сверь адрес с документацией сервиса":
        "unexpected answer ({a0}): the key may well work, but it could not be "
        "checked — compare the address with the service's documentation",
    "бесплатной проверки нет — проверяется только платным запросом или запросом из квоты, пропущено":
        "no free check exists — only a paid or quota-spending request can check it, "
        "skipped",
    "для проверки нужна ещё {a0} — не задана, пропущено":
        "the check also needs {a0} — it is not set, skipped",
    "не задана — проверять нечего": "not set — nothing to check",
    "не тот JSON": "not the expected JSON",
    "таймаут {a0} с": "timed out after {a0} s",

    # ── строки провайдеров cite ───────────────────────────────────────────────
    "замер цитируемости в {a0}: indexgap cite --provider {a1}":
        "citation measurement in {a0}: indexgap cite --provider {a1}",
    "cite не спросит {a0}": "cite will not ask {a0}",

    # ── вывод команды ─────────────────────────────────────────────────────────
    "Внешние интеграции. Значения ключей не печатаются; без --send сеть не трогается.\n":
        "External integrations. Key values are never printed; without --send the "
        "network is not touched.\n",
    "не задана: {a0}": "not set: {a0}",
    "      для чего: {a0}": "      what for: {a0}",
    "      нужна ещё: {a0}": "      also needed: {a0}",
    "      без неё: {a0}": "      without it: {a0}",
    "      где взять ключ: {a0}": "      where to get a key: {a0}",
    "см. документацию сервиса": "see the service's documentation",
    "\nБез ключа в окружении:": "\nNo key in the environment:",
    "      документация: {a0}": "      documentation: {a0}",
    "\nПодключено: {a0} из {a1}.": "\nConnected: {a0} of {a1}.",
    "Проверить ключи живым запросом: indexgap integrations --send — только бесплатные запросы, платные пропускаются.":
        "To check the keys with a live request: indexgap integrations --send — free "
        "requests only, paid ones are skipped.",
    "        проверить одним платным вопросом: {a0}":
        "        check with one paid question: {a0}",
    "  Что подключено и где взять ключ: indexgap integrations":
        "  What is connected and where to get a key: indexgap integrations",

    # ── --help ────────────────────────────────────────────────────────────────
    "внешние сервисы и ключи: что подключено и где взять недостающее. С --send — проверка живым запросом":
        "external services and keys: what is connected and where to get what is "
        "missing. With --send, a live check",
    "напечатать результат в JSON — для скриптов и агентов":
        "print the result as JSON — for scripts and agents",
}
