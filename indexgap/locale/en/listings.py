# -*- coding: utf-8 -*-
"""listings — English. Чек-лист каталогов и площадок: `indexgap listings`."""

MESSAGES = {
    "чек-лист каталогов и площадок для продукта; с --fetch — есть ли вы на их страницах":
        "a checklist of directories and platforms for the product; with --fetch, whether you "
        "are on their pages",
    "brand.json (brand, domain, listings) или название бренда; по умолчанию \"brand\" из "
    "indexgap.json или brand.json рядом с ним":
        "brand.json (brand, domain, listings) or the brand name; by default \"brand\" from "
        "indexgap.json or brand.json next to it",
    "группы через запятую: {a0}": "groups, comma-separated: {a0}",
    "скачать страницы из listings в brand.json и поискать на них бренд и домен. Без флага сеть "
    "не трогается":
        "download the pages under listings in brand.json and look for the brand and domain on "
        "them. Without the flag the network is not touched",
    "записать чек-лист в CSV": "write the checklist to CSV",

    "SaaS-каталоги": "SaaS directories",
    "Обзорные площадки": "Review sites",
    "Каталоги MCP-серверов": "MCP server catalogues",
    "Платформы для статей": "Article platforms",
    "ссылка dofollow": "dofollow link",
    "ссылка nofollow": "nofollow link",
    "ссылка nofollow/ugc": "nofollow/ugc link",
    "атрибут ссылки не проверен": "link attribute not checked",
    "ценен упоминанием, а не ссылкой": "valuable as a mention, not as a link",
    "среди пяти самых цитируемых источников Perplexity":
        "among Perplexity's five most cited sources",
    "официальный реестр MCP": "the official MCP registry",
    "только удалённый сервер по HTTPS с OAuth; локальные пакеты MCPB устарели":
        "remote HTTPS servers with OAuth only; local MCPB packages are deprecated",
    "dofollow у ссылок в тексте статей": "links inside articles are dofollow",
    "прокси закрыт с 31.10.2026": "its proxy closed on 2026-10-31",
    "есть": "listed",
    "нет": "not listed",
    "не прочитано": "unread",
    "не проверялось": "not checked",

    "--only: нет такой группы {a0}. Есть: {a1}": "--only: no such group {a0}. There are: {a1}",
    "{a0}: listings — объект, где у имени каталога адрес или список адресов":
        "{a0}: listings must be an object mapping a directory name to an address or a list of "
        "addresses",
    "текст страницы не прочитан: оболочка на JavaScript, заглушка или защита от ботов":
        "the page text could not be read: a JavaScript shell, a placeholder or bot protection",
    "Каталоги и площадки для «{a0}» (справочник от {a1})":
        "Directories and platforms for “{a0}” (reference list of {a1})",
    "  ! Больше {a0}–{a1} каталогов на домен не нужно: массовую регистрацию в "
    "низкокачественных каталогах Google относит к ссылочному спаму. Выбирай те, где тебя ищут "
    "покупатели.":
        "  ! More than {a0}–{a1} directories per domain are not needed: Google counts mass "
        "submissions to low-quality directories as link spam. Pick the ones where buyers look "
        "for you.",
    " (проверено {a0})": " (checked {a0})",
    "\nНе предлагаются:": "\nNot suggested:",
    "\nПроверять нечего: в brand.json нет listings — адресов карточек или страниц каталогов, "
    "например \"listings\": {\"SaaSHub\": \"https://…\"}.":
        "\nNothing to check: brand.json has no listings — addresses of your cards or directory "
        "pages, for example \"listings\": {\"SaaSHub\": \"https://…\"}.",
    "\nАдреса из listings не скачивались: добавь --fetch, чтобы проверить, есть ли на них бренд.":
        "\nThe listings addresses were not downloaded: add --fetch to check whether the brand "
        "is on them.",
    "  Не прочитано страниц: {a0} — это не «нет»: откройте их сами.":
        "  Pages not read: {a0} — that is not “not listed”: open them yourself.",
    "Чек-лист: {a0}": "Checklist: {a0}",
}
