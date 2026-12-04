# -*- coding: utf-8 -*-
"""domaincheck — English. Домен перед покупкой: `indexgap domain-check`."""

MESSAGES = {
    # Вердикты, уровни темы, категории.
    "покупать и развивать как продолжение темы": "buy and build it as a continuation of the topic",
    "только 301 на родственный проект": "a 301 to a related project only",
    "не покупать": "do not buy",
    "высокое": "high",
    "среднее": "medium",
    "низкое": "low",
    "не определено": "unknown",
    "казино и ставки": "casino and betting",
    "фарма": "pharma",
    "взрослый контент": "adult content",
    "микрозаймы": "payday loans",

    # Разбор и находки.
    "Не домен: {a0}. Нужно имя вида lumenly.example.":
        "Not a domain: {a0}. A name like lumenly.example is needed.",
    "{a0}: не JSON ответа CDX ({a1})": "{a0}: not a CDX JSON response ({a1})",
    "{a0}: ожидался ответ CDX с output=json — список строк, первая из них — имена полей":
        "{a0}: expected a CDX response with output=json — a list of rows, the first one "
        "holding the field names",
    "{a0}: в ответе CDX нет полей timestamp и original":
        "{a0}: the CDX response has no timestamp and original fields",
    "{a0}: нет поля pages — каталога со страницами проекта":
        "{a0}: no pages field — the folder with the project's pages",
    "--project {a0}: нет такого файла или каталога": "--project {a0}: no such file or folder",
    "слово «{a0}» в заголовке {a1} раз": "the word “{a0}” appears {a1} times in the title",
    "заголовок — перечень из {a0} ключей": "the title is a list of {a0} keywords",
    "слово «{a0}» — {a1}% текста": "the word “{a0}” is {a1}% of the text",
    "{a0}: не узнаю колонки. Нужны поля API Ahrefs (domain или anchor или url_from, плюс "
    "first_seen) или простой CSV domain,anchor,first_seen. Сейчас: {a1}":
        "{a0}: columns not recognised. Ahrefs API fields are needed (domain or anchor or "
        "url_from, plus first_seen), or a simple CSV domain,anchor,first_seen. Found: {a1}",
    "Снимки {a0} похожи на дорвей: {a1}.": "The snapshots of {a0} look like a doorway: {a1}.",
    "В истории домена тема не по нише проекта: {a0}.":
        "The domain's history has topics outside the project's niche: {a0}.",
    "Следы PBN: на снимке {a0} ссылки на {a1} сторонних сайтов, это {a2}% всех ссылок.":
        "PBN traces: the snapshot of {a0} links to {a1} unrelated sites, {a2}% of all its links.",
    "Язык сайта менялся: {a0}.": "The site's language changed: {a0}.",
    "Снимки {a0} — страница парковки или продажи домена («{a1}»).":
        "The snapshots of {a0} are a parking or domain-for-sale page (“{a1}”).",
    "Тема прошлого сайта почти не совпадает с темой проекта.":
        "The topic of the former site barely matches the project's topic.",
    "В архиве провал {a0} мес.: с {a1} по {a2} снимков главной нет — домен мог простаивать "
    "или менять владельца.":
        "A {a0}-month gap in the archive: no homepage snapshots from {a1} to {a2} — the domain "
        "may have lapsed or changed hands.",
    "Анкоры входящих ссылок не по нише проекта: {a0}.":
        "Anchors of inbound links are outside the project's niche: {a0}.",
    "Выгрузка помечает {a0} из {a1} строк как ссылки с известных спам-доменов (is_spam).":
        "The export marks {a0} of {a1} rows as links from known spam domains (is_spam).",
    "Всплеск ссылок: {a0} новых в {a1} при обычных {a2} в месяц.":
        "Link spike: {a0} new in {a1} against a usual {a2} a month.",

    # Вердикт.
    "В архиве нет снимков главной: истории, как и риска, нет. Ссылочного веса от прошлого "
    "тоже не ждите.":
        "The archive has no homepage snapshots: no history and no risk. Do not expect any "
        "link equity from the past either.",
    "Снимки не прочитаны — оценивать историю вслепую нельзя. Повтори с --fetch или сохрани "
    "снимки.":
        "No snapshot was read — the history cannot be judged blind. Run again with --fetch or "
        "save the snapshots.",
    "Тема прошлого сайта не совпадает с проектом: продолжения не будет, а новая тема на чужих "
    "ссылках — то, что Google называет злоупотреблением истёкшими доменами.":
        "The former site's topic does not match the project: there is nothing to continue, "
        "and a new topic on someone else's links is what Google calls expired domain abuse.",
    "Тема прошлого сайта совпадает с проектом: {a0}.":
        "The former site's topic matches the project: {a0}.",
    "Безопаснее не поднимать сайт заново, а поставить 301 на страницу родственного проекта с "
    "той же темой.":
        "It is safer not to relaunch the site but to 301 it to a page of a related project on "
        "the same topic.",
    "--offline: нет файла {a0}": "--offline: no file {a0}",
    "--offline с файлом — только для одного домена; для нескольких укажи каталог с файлами "
    "<домен>.json":
        "--offline with a file works for one domain only; for several, give a folder with "
        "<domain>.json files",

    # Краткие описания находок (report.CODE_HELP) и что делать (repair.FIX).
    "В истории домена страницы-дорвеи: заголовки из повторов и перечней ключей.":
        "The domain's history has doorway pages: titles made of repeats and keyword lists.",
    "В истории домена казино, фарма, взрослый контент или микрозаймы — вне ниши проекта.":
        "The domain's history has casino, pharma, adult or payday-loan content outside the "
        "project's niche.",
    "В истории домена главная со множеством ссылок на посторонние сайты — след PBN.":
        "In the domain's history the homepage links to many unrelated sites — a PBN trace.",
    "Язык сайта на домене менялся.": "The language of the site on the domain changed.",
    "Домен стоял на парковке или продавался.": "The domain was parked or for sale.",
    "В архиве долгий провал: домен мог простаивать или сменить владельца.":
        "A long gap in the archive: the domain may have lapsed or changed hands.",
    "Анкоры входящих ссылок — казино, фарма, взрослый контент вне ниши проекта.":
        "Anchors of inbound links are casino, pharma or adult terms outside the project's niche.",
    "Всплеск новых ссылок за месяц, в разы выше обычного.":
        "A spike of new links in one month, several times the usual.",
    "Не покупай: прошлый дорвей тянет за собой и ссылки, и историю, которые придётся отмывать "
    "дольше, чем растить новый домен.":
        "Do not buy: a former doorway brings links and a history that take longer to clean up "
        "than growing a new domain.",
    "Не покупай: новая тема на домене с историей казино или фармы — ровно пример "
    "злоупотребления истёкшими доменами из правил Google.":
        "Do not buy: a new topic on a domain with a casino or pharma history is exactly the "
        "expired domain abuse example in Google's policies.",
    "Открой снимки сам: ссылки на десятки посторонних сайтов с главной — обычно сеть сайтов "
    "для продажи ссылок. Если так — не покупай.":
        "Open the snapshots yourself: a homepage linking to dozens of unrelated sites is "
        "usually a network built to sell links. If so, do not buy.",
    "Проверь по снимкам, когда сменился владелец; ссылки и репутация до смены к твоей теме и "
    "языку не относятся.":
        "Use the snapshots to see when the owner changed; links and reputation from before the "
        "change do not belong to your topic and language.",
    "Парковка после истечения — обычное дело; смотри снимки до неё.":
        "Parking after expiry is common; look at the snapshots before it.",
    "Не рассчитывай на прошлое домена: тему не продолжить. Покупай, только если нравится имя, "
    "и строй сайт как новый.":
        "Do not count on the domain's past: the topic cannot be continued. Buy it only for the "
        "name, and build the site as a new one.",
    "Посмотри снимки до и после провала: другой сайт после него — другая история, прежние "
    "ссылки к нему не относятся.":
        "Look at the snapshots before and after the gap: a different site after it is a "
        "different history, and the old links do not belong to it.",
    "Не покупай или будь готов отклонить эти ссылки: анкоры не по нише — след прошлой "
    "ссылочной манипуляции.":
        "Do not buy, or be ready to disavow these links: off-niche anchors are a trace of past "
        "link manipulation.",
    "Открой ссылки этого месяца в выгрузке: всплеск — часто купленные или автоматические "
    "ссылки. Не покупай, пока не ясно, откуда они.":
        "Open that month's links in the export: a spike is often bought or automated links. Do "
        "not buy until you know where they came from.",

    # Команда.
    "домен перед покупкой: история в Wayback Machine, тема, следы спама, ссылки из выгрузки и "
    "вердикт. Сеть — только с --fetch":
        "a domain before you buy it: Wayback Machine history, topic, spam traces, links from an "
        "export and a verdict. Network only with --fetch",
    "домены для проверки": "domains to check",
    "тема проекта: indexgap.json, brand.json или каталог сборки":
        "the project's topic: indexgap.json, brand.json or a build folder",
    "добавить слова темы проекта": "add words to the project's topic",
    "выгрузка ссылок: поля API Ahrefs (referring-domains, anchors) или CSV "
    "domain,anchor,first_seen":
        "a links export: Ahrefs API fields (referring-domains, anchors) or a CSV "
        "domain,anchor,first_seen",
    "запросить CDX API и снимки архива. Без флага сеть не трогается":
        "query the CDX API and the archive snapshots. Without the flag the network is not "
        "touched",
    "сохранённый ответ CDX (output=json) или каталог с <домен>.json":
        "a saved CDX response (output=json) or a folder with <domain>.json",
    "каталог сохранённых снимков <timestamp>.html для --offline":
        "a folder of saved snapshots <timestamp>.html for --offline",
    "с --fetch: сохранить ответ CDX и снимки для --offline":
        "with --fetch: save the CDX response and snapshots for --offline",
    "сколько снимков читать, от 5 до 10 (по умолчанию 8)":
        "how many snapshots to read, 5 to 10 (default 8)",
    "с какой даты смотреть архив (from в CDX)": "start of the archive window (from in CDX)",
    "по какую дату смотреть архив (to в CDX)": "end of the archive window (to in CDX)",
    "пауза между запросами в секундах (по умолчанию 2)":
        "pause between requests in seconds (default 2)",
    "--samples: от {a0} до {a1}": "--samples: from {a0} to {a1}",
    "{a0}: дата цифрами, от ГГГГ до ГГГГММДДччммсс":
        "{a0}: a date in digits, from YYYY to YYYYMMDDhhmmss",
    "--delay: не меньше нуля": "--delay: zero or more",
    "--links для нескольких доменов пишется как ДОМЕН=файл.csv":
        "with several domains --links is written as DOMAIN=file.csv",
    "--links: домена {a0} нет среди проверяемых": "--links: {a0} is not among the domains checked",
    "Тема проекта пуста: в {a0} нет ни category_words, ни страниц с заголовками. Добавь "
    "--topic \"слова темы\".":
        "The project's topic is empty: {a0} has neither category_words nor pages with titles. "
        "Add --topic \"topic words\".",
    "Сеть не трогалась. С --fetch будут запрошены (пауза {a0} с между запросами, User-Agent "
    "пакета):":
        "The network was not touched. With --fetch these are requested ({a0} s between "
        "requests, the package's User-Agent):",
    "    и до {a0} снимков главной в сыром виде (id_)":
        "    and up to {a0} raw homepage snapshots (id_)",
    "Или --offline с сохранённым ответом CDX (output=json).":
        "Or --offline with a saved CDX response (output=json).",
    "CDX API для {a0} не ответил: {a1}": "The CDX API did not answer for {a0}: {a1}",
    "\nПолитика Google: «expired domain abuse» — покупка истёкшего домена, чтобы поднять в "
    "поиске малополезный контент на его прошлой репутации, — спам. Продолжать тему прошлого "
    "сайта для людей можно. {a0}":
        "\nGoogle's policy: expired domain abuse — buying an expired domain to rank content of "
        "little value on its past reputation — is spam. Continuing the former site's topic for "
        "people is fine. {a0}",
    "Только публичные данные архива: ничего не куплено и никуда не отправлено.":
        "Public archive data only: nothing was bought and nothing was sent anywhere.",
    "  Архив: {a0} снимков главной (не чаще одного в месяц), с {a1} по {a2}":
        "  Archive: {a0} homepage snapshots (at most one a month), {a1} to {a2}",
    "    провал {a0} мес.: {a1} → {a2}": "    {a0}-month gap: {a1} → {a2}",
    "  Архив: снимков главной нет": "  Archive: no homepage snapshots",
    "  {a0}  не прочитан  {a1}": "  {a0}  not read  {a1}",
    "  Совпадение темы с проектом: {a0} ({a1}% веса слов проекта)":
        "  Topic match with the project: {a0} ({a1}% of the project's word weight)",
    "  Ссылки: выгрузки нет (--links) — spam-anchors и link-spike не проверялись":
        "  Links: no export (--links) — spam-anchors and link-spike were not checked",
    "  Вердикт: {a0} — {a1}": "  Verdict: {a0} — {a1}",
}
