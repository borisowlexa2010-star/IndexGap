# -*- coding: utf-8 -*-
"""engines_map — English. Покрытие индексов: indexgap engines, колонка портфеля."""

MESSAGES = {
    # ── engines_map.py ──────────────────────────────────────────────────────
    "выгрузка консоли": "console export",
    "бот пускается robots.txt": "bot allowed by robots.txt",
    "бот в логах": "bot in logs",
    "замер ответов": "answers measured",
    "зелёный": "green",
    "жёлтый": "amber",
    "красный": "red",
    "{a0}: такого файла нет ({a1}).": "{a0}: no such file ({a1}).",
    "{a0}: не разбирается как JSON ({a1}).": "{a0}: does not parse as JSON ({a1}).",
    "{a0}: это не JSON `indexgap doctor` — нет поля funnel.":
        "{a0}: this is not an `indexgap doctor` JSON — it has no funnel field.",
    "визиты краулеров": "crawler visits",
    "{a0}: ожидался список строк {{date, bot, index, url, status}} или объект с полем rows.":
        "{a0}: expected a list of rows {{date, bot, index, url, status}} or an object "
        "with a rows field.",
    "{a0}: строка №{a1} — не объект с полем bot.": "{a0}: row {a1} is not an object with a bot field.",
    "{a0}: строка №{a1}: status — не число.": "{a0}: row {a1}: status is not a number.",
    "пустить {a0} в защите CDN или WAF": "let {a0} through the CDN or WAF protection",
    "открыть {a0} в robots.txt": "open robots.txt to {a0}",
    "подключить {a0} и добавить --indexed {a1}=файл": "connect {a0} and add --indexed {a1}=file",
    "положить robots.txt рядом с проектом или назвать его --robots":
        "put robots.txt next to the project or name it with --robots",
    "принести логи (--logs или --visits) и проверить, ходит ли {a0}":
        "bring logs (--logs or --visits) and check whether {a0} visits",
    "замерить ответы: indexgap cite --provider {a0}": "measure answers: indexgap cite --provider {a0}",
    "бот не пускается: {a0}": "bot refused: {a0}",
    "фактов нет": "no facts",
    " (рынок {a0}: {a1}% поиска)": " (market {a0}: {a1}% of searches)",
    "индекс {a0}{a1} не покрыт: нет — {a2}. Сегодня: {a3}. Это доступ к индексу, а не позиции в нём":
        "index {a0}{a1} is not covered: missing — {a2}. Today: {a3}. This is about access "
        "to the index, not rankings in it",
    "ответы ИИ не замерены для индексов: {a0}. Без замера не видно, цитируют ли сайт их интерфейсы — indexgap cite --send или cite --import, затем engines --cite файл.json":
        "AI answers are not measured for these indexes: {a0}. Without a measurement you "
        "cannot see whether their interfaces cite the site — indexgap cite --send or cite "
        "--import, then engines --cite file.json",
    "Индексы проекта {a0}": "Project indexes {a0}",
    "Индексы проекта": "Project indexes",
    "не заданы — только глобальные индексы": "none set — global indexes only",
    "{a0} (рынки: {a1}): зелёных {a2} из {a3}": "{a0} (markets: {a1}): {a2} of {a3} green",
    "      CDN не пускает: {a0}": "      refused by the CDN: {a0}",
    "      401/403 ботам индекса в логах: {a0}": "      401/403 to the index's bots in logs: {a0}",
    "      → {a0}": "      → {a0}",
    "      консоль вебмастера: {a0} — {a1} (её выгрузку indexgap пока не читает)":
        "      webmaster console: {a0} — {a1} (indexgap does not read its export yet)",
    "  + есть, - нет, ? нет данных. Цвет — о доступе к индексу, а не о позициях и не о цитированиях.":
        "  + present, - missing, ? no data. The colour is about access to the index, not "
        "about rankings or citations.",

    # ── portfolio.py, report.py ─────────────────────────────────────────────
    "{a0}: у проекта «{a1}» поле `{a2}` должно быть строкой или списком строк.":
        "{a0}: project “{a1}”: the `{a2}` field must be a string or a list of strings.",
    "  индексы {a0}": "  indexes {a0}",
    "индексы зелёные/всего": "indexes green/total",

    # ── repair.py, report.py ────────────────────────────────────────────────
    "Закрой первый недостающий факт из строки индекса в `indexgap engines`: открой бота в robots.txt и в защите CDN, подключи консоль и передай выгрузку через --indexed, принеси логи (--logs или --visits). Один индекс покрывает все свои интерфейсы: какие — печатает `indexgap markets`.":
        "Close the first missing fact in the index's row of `indexgap engines`: open the "
        "bot in robots.txt and in the CDN protection, connect the console and pass its "
        "export with --indexed, bring logs (--logs or --visits). One index covers all of "
        "its interfaces: `indexgap markets` prints which.",
    "Замерь ответы интерфейсов этих индексов: `indexgap cite --send` с ключом провайдера или `indexgap cite --import` с ответами, собранными в приложениях, и передай результат в `indexgap engines --cite`.":
        "Measure the answers of these indexes' interfaces: `indexgap cite --send` with a "
        "provider key or `indexgap cite --import` with answers collected in the apps, and "
        "pass the result to `indexgap engines --cite`.",
    "Индекс проекта красный: нет ни одного подтверждённого факта доступа к нему, или его бот закрыт.":
        "A project index is red: not one confirmed fact of access to it, or its bot is blocked.",
    "Ответы ИИ-интерфейсов этих индексов не замерены: цитируют ли сайт, не видно.":
        "The AI interfaces of these indexes are not measured: whether they cite the site "
        "is not visible.",

    # ── cli.py: indexgap engines ────────────────────────────────────────────
    "покрытие индексов: какие индексы проекта зелёные, жёлтые и красные и что сделать сегодня":
        "index coverage: which of the project's indexes are green, amber and red, and "
        "what to do today",
    "JSON портфеля: таблица по каждому проекту": "portfolio JSON: a table for each project",
    "robots.txt сайта; по умолчанию ищется у страниц":
        "the site's robots.txt; by default looked up next to the pages",
    "движок=файл.csv": "engine=file.csv",
    "выгрузка консоли, как у doctor; несколько раз для разных консолей":
        "a console export, as for doctor; repeat for several consoles",
    "JSON doctor: подключённые консоли, ИИ-боты по логам, --probe-bots и bot-blocked-cdn":
        "doctor JSON: connected consoles, AI bots from logs, --probe-bots and bot-blocked-cdn",
    "access-лог сервера, как у doctor --logs": "server access log, as for doctor --logs",
    "JSON визитов краулеров: строки {date, bot, index, url, status}, например из indexgap crawlers --import":
        "crawler visits JSON: rows {date, bot, index, url, status}, for example from "
        "indexgap crawlers --import",
    "замер indexgap cite: какие интерфейсы замерены":
        "an indexgap cite measurement: which interfaces are measured",
    "вывести покрытие в JSON": "print the coverage as JSON",
    "ненулевой код возврата, если есть красные индексы — для CI":
        "non-zero exit code when any index is red — for CI",
    "Фактов в прогоне нет: добавь --indexed, --doctor, --logs, --visits или --cite. Без них цвет говорит только о том, чего не известно.":
        "The run has no facts: add --indexed, --doctor, --logs, --visits or --cite. "
        "Without them the colour only says what is unknown.",
}
