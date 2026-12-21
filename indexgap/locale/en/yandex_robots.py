# -*- coding: utf-8 -*-
"""yandex_robots — English. robots.txt глазами Яндекса, Clean-param, web_search Алисы AI."""

MESSAGES = {
    # ── aeo.py: YandexAdditionalBot, YandexComBot ───────────────────────────
    "robots.txt закрывает {a0}: Алиса AI не возьмёт материалы сайта в свои ответы; на поиск Яндекса не влияет":
        "robots.txt blocks {a0}: Alice AI will not use the site's material in its answers; "
        "Yandex Search is not affected",
    ". YandexComBot (робот Яндекса для нерусскоязычного сегмента) правил `User-agent: *` не соблюдает: чтобы закрыть сайт и от него, нужна своя группа `User-agent: YandexComBot`":
        ". YandexComBot (Yandex's robot for the non-Russian-language segment) does not obey "
        "`User-agent: *` rules: closing the site to it too takes a group of its own, "
        "`User-agent: YandexComBot`",

    # ── aeo.py: robots-yandex-unsupported ───────────────────────────────────
    "robots.txt весит {a0} КБ, больше предела Яндекса в 500 КБ: по справке Яндекса файл, который не соответствует требованиям, считается разрешающим всё":
        "robots.txt is {a0} KB, over Yandex's 500 KB limit: per Yandex's help, a file that "
        "does not meet the requirements is treated as allowing everything",
    "кириллица в robots.txt (строки {a0}): Яндекс запрещает её в файле — домены пишутся в Punycode, адреса в процентной кодировке (%D0%BA…)":
        "Cyrillic in robots.txt (lines {a0}): Yandex does not allow it in the file — domains "
        "go in Punycode, paths percent-encoded (%D0%BA…)",
    "директивы {a0}: Яндекс не называет их среди поддерживаемых (User-agent, Disallow, Allow, Sitemap, Clean-param)":
        "directives {a0}: Yandex does not list them as supported (User-agent, Disallow, Allow, "
        "Sitemap, Clean-param)",

    # ── aeo.py: Clean-param ─────────────────────────────────────────────────
    "нет ни одного параметра": "no parameter at all",
    "правило длиннее {a0} символов": "the rule is longer than {a0} characters",
    "после параметров и префикса пути есть лишнее: «{a0}»":
        "there is more after the parameters and the path prefix: “{a0}”",
    "пустой параметр между знаками `&`": "an empty parameter between `&` signs",
    "в префиксе пути «{a0}» есть символы кроме A-Za-z0-9.-/*_":
        "the path prefix “{a0}” has characters other than A-Za-z0-9.-/*_",
    "строка {a0}, Clean-param «{a1}»: {a2}": "line {a0}, Clean-param “{a1}”: {a2}",
    "Clean-param (строки {a0}) перечисляет только utm_*, ysclid или yrclid — такие метки Яндекс удаляет сам, правило ничего не добавляет":
        "Clean-param (lines {a0}) lists only utm_*, ysclid or yrclid — Yandex removes those "
        "tags itself, so the rule adds nothing",

    # ── findings.py ─────────────────────────────────────────────────────────
    "В robots.txt есть то, чего Яндекс не называет поддерживаемым: файл больше 500 КБ, кириллица в правилах или директивы вроде Host и Crawl-delay.":
        "robots.txt has something Yandex does not list as supported: a file over 500 KB, "
        "Cyrillic in the rules, or directives such as Host and Crawl-delay.",
    "Держи robots.txt меньше 500 КБ, кириллицу в адресах замени процентной кодировкой (`/%D0%BA…`), домены — Punycode (`xn--…`). Host и Crawl-delay Яндекс не перечисляет среди поддерживаемых директив: главное зеркало задаётся редиректом 301, скорость обхода — в Яндекс Вебмастере.":
        "Keep robots.txt under 500 KB, percent-encode Cyrillic paths (`/%D0%BA…`) and write "
        "domains in Punycode (`xn--…`). Yandex does not list Host and Crawl-delay among the "
        "supported directives: set the main mirror with a 301 redirect and the crawl rate "
        "in Yandex Webmaster.",
    "Строка Clean-param в robots.txt написана не по синтаксису Яндекса.":
        "A Clean-param line in robots.txt does not follow Yandex's syntax.",
    "Запиши правило как `Clean-param: p0[&p1&…] [префикс]`: параметры через `&`, префикс пути — только из `A-Za-z0-9.-/*_`, всё правило — не длиннее 500 символов.":
        "Write the rule as `Clean-param: p0[&p1&…] [prefix]`: parameters joined by `&`, a "
        "path prefix of `A-Za-z0-9.-/*_` only, and the whole rule no longer than 500 "
        "characters.",
    "Clean-param перечисляет только метки, которые Яндекс удаляет сам (utm_*, ysclid, yrclid).":
        "Clean-param lists only tags that Yandex removes itself (utm_*, ysclid, yrclid).",
    "Правило можно убрать: utm_*, ysclid и yrclid Яндекс отбрасывает без него. Clean-param нужен для своих параметров — сортировки, сессий, ref.":
        "The rule can go: Yandex drops utm_*, ysclid and yrclid without it. Clean-param is "
        "for the site's own parameters — sorting, sessions, ref.",

    # ── cite.py: web_search Алисы AI ────────────────────────────────────────
    "`cite.yandex.search_context_size` — одно из {a0}, а задано «{a1}»":
        "`cite.yandex.search_context_size` is one of {a0}, but it is “{a1}”",
    "`cite.yandex.allowed_domains` — список доменов":
        "`cite.yandex.allowed_domains` is a list of domains",
    "`cite.yandex.allowed_domains`: не больше {a0} доменов, а задано {a1}":
        "`cite.yandex.allowed_domains`: at most {a0} domains, but {a1} are set",
}
