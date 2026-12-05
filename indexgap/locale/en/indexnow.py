# -*- coding: utf-8 -*-
"""indexnow, bing — English. IndexNow по портфелю, Bing Webmaster API, indexnow-missing."""

MESSAGES = {
    # ── indexnow.py ─────────────────────────────────────────────────────────
    "IndexNow не настроен: ни ключа в indexgap.json, ни файла ключа в сборке. Bing, Яндекс, "
    "Seznam и Naver узнают об изменениях только при обходе — indexgap indexnow setup":
        "IndexNow is not set up: no key in indexgap.json and no key file in the build. Bing, "
        "Yandex, Seznam and Naver learn about changes only when they next crawl — "
        "indexgap indexnow setup",
    "ключ IndexNow записан в {a0}, а файла {a1}.txt в каталоге публикации нет — отправка "
    "получит 403. indexgap indexnow setup положит файл заново":
        "the IndexNow key is recorded in {a0}, but {a1}.txt is not in the publish directory — "
        "a submission would get 403. indexgap indexnow setup writes the file again",
    "{a0} — это адрес в сети. Скачать sitemap — значит выйти в сеть: добавь --fetch или назови "
    "файл из сборки.":
        "{a0} is a network address. Downloading the sitemap means going online: add --fetch "
        "or name the file from the build.",
    "git не запустился: {a0}": "git did not start: {a0}",
    "git {a0}: {a1}": "git {a0}: {a1}",
    "--source git: нужен --since с ревизией, от которой считать изменения (например --since "
    "HEAD~1 или тег прошлого релиза).":
        "--source git: needs --since with the revision to count changes from (for example "
        "--since HEAD~1 or the tag of the previous release).",
    "{a0}: не знаю адреса сайта — нужен site в indexgap.json или --site.":
        "{a0}: the site address is unknown — set site in indexgap.json or pass --site.",
    "{a0}: ключа IndexNow нет — запусти indexgap indexnow setup или передай --key.":
        "{a0}: there is no IndexNow key — run indexgap indexnow setup or pass --key.",
    "изменились {a0} файл(ов), но ни один не страница сайта, открытая для индексации":
        "{a0} file(s) changed, but none is a page of the site open to indexing",
    "{a0}: нужен sitemap — --sitemap, поле sitemap проекта в портфеле или \"indexnow\": "
    "{{\"sitemap\": …}} в indexgap.json.":
        "{a0}: a sitemap is needed — --sitemap, the project's sitemap field in the portfolio "
        "or \"indexnow\": {{\"sitemap\": …}} in indexgap.json.",
    "{a0} адрес(ов) без lastmod пропущено: о них неизвестно, менялись ли они":
        "{a0} URL(s) without lastmod skipped: nothing says whether they changed",
    "{a0} адрес(ов) с чужого хоста пропущено: IndexNow отвечает 422 на адреса не с host":
        "{a0} URL(s) from another host skipped: IndexNow answers 422 to URLs that are not on host",
    "{a0}: прошлых отправок в журнале нет и --since не задан, поэтому изменившимся считается "
    "весь sitemap ({a1} URL). Если это и есть первая отправка — добавь --first; иначе задай "
    "--since YYYY-MM-DD.":
        "{a0}: the log has no earlier submissions and --since is not set, so the whole "
        "sitemap ({a1} URLs) counts as changed. If this is the first submission, add --first; "
        "otherwise set --since YYYY-MM-DD.",

    # ── bing_webmaster.py ───────────────────────────────────────────────────
    "ключ не принят ({a0}) — проверь {a1}: ключ выдаётся в Bing Webmaster Tools, Settings → "
    "API access, один на пользователя":
        "the key was rejected ({a0}) — check {a1}: the key is issued in Bing Webmaster Tools, "
        "Settings → API access, one per user",
    "метод не найден (404) — сверь адрес с indexgap/data/bing.json":
        "method not found (404) — compare the address with indexgap/data/bing.json",
    "слишком много запросов (429) — повтори позже": "too many requests (429) — try again later",
    "запрос не принят (400): адрес не с этого сайта, сайт не подтверждён или квота исчерпана":
        "request refused (400): a URL is not from this site, the site is not verified or the "
        "quota is used up",
    "неожиданный ответ (HTTP {a0})": "unexpected answer (HTTP {a0})",
    "Нужен ключ Bing Webmaster API в переменной окружения {a0}.\n    Ключ выдаётся в Bing "
    "Webmaster Tools: Settings → API access. Проверить его бесплатно: indexgap integrations "
    "--send":
        "A Bing Webmaster API key is needed in the environment variable {a0}.\n    The key is "
        "issued in Bing Webmaster Tools: Settings → API access. Check it for free: indexgap "
        "integrations --send",
    "сайт {a0} есть в аккаунте, но не подтверждён":
        "the site {a0} is in the account but not verified",
    "сайта {a0} нет среди сайтов этого аккаунта Bing Webmaster Tools — добавь и подтверди его":
        "the site {a0} is not among the sites of this Bing Webmaster Tools account — add and "
        "verify it",

    # ── repair.py, report.py ────────────────────────────────────────────────
    "Запусти `indexgap indexnow setup` в проекте (или `--portfolio portfolio.json` для всех "
    "сразу): он создаст ключ, положит файл ключа в каталог публикации и запишет ключ в "
    "indexgap.json. После деплоя проверь, что /<ключ>.txt открывается на сайте, и отправляй "
    "изменения `indexgap indexnow push --changed --send`.":
        "Run `indexgap indexnow setup` in the project (or `--portfolio portfolio.json` for all "
        "of them): it makes a key, writes the key file to the publish directory and records "
        "the key in indexgap.json. After the deploy, check that /<key>.txt opens on the site, "
        "and send changes with `indexgap indexnow push --changed --send`.",
    "У проекта не настроен IndexNow: нет ключа в indexgap.json или файла ключа в сборке.":
        "The project has no IndexNow set up: no key in indexgap.json or no key file in the "
        "build.",

    # ── cli.py: indexnow ────────────────────────────────────────────────────
    "indexgap.json не найден. Запусти `indexgap init` в проекте или укажи --config "
    "путь/к/indexgap.json.":
        "indexgap.json not found. Run `indexgap init` in the project or pass --config "
        "path/to/indexgap.json.",
    "Файла {a0} нет.": "There is no file {a0}.",
    "  - {a0}: indexgap.json не найден — запусти в проекте `indexgap init`, потом setup":
        "  - {a0}: indexgap.json not found — run `indexgap init` in the project, then setup",
    "  - {a0}: не знаю, где корень публикации (нет public/ или static/ рядом с indexgap.json) "
    "— укажи --key-dir или \"indexnow\": {{\"key_dir\": …}}":
        "  - {a0}: the publish root is unknown (no public/ or static/ next to indexgap.json) — "
        "pass --key-dir or set \"indexnow\": {{\"key_dir\": …}}",
    "ключ создан": "key created",
    "уже настроен, не тронут": "already set up, left as is",
    "файл ключа восстановлен": "key file restored",
    "выдан новый ключ": "new key issued",
    "      ключ: {a0}": "      key: {a0}",
    "      файл: {a0}": "      file: {a0}",
    "      после деплоя должен открываться: {a0}/{a1}.txt":
        "      after the deploy it must open at: {a0}/{a1}.txt",
    "из журнала": "from the log",
    "из --since": "from --since",
    "{a0}: изменившихся адресов {a1}": "{a0}: {a1} changed URL(s)",
    " (с {a0}, {a1})": " (since {a0}, {a1})",
    "  принято {a0} из {a1}; ответ записан в {a2}":
        "  {a0} of {a1} accepted; the answer is logged in {a2}",
    "--key-dir у каждого проекта свой: с --portfolio он берётся из \"indexnow\".key_dir в "
    "indexgap.json проекта или из public/ и static/ рядом с ним.":
        "--key-dir differs per project: with --portfolio it comes from \"indexnow\".key_dir in "
        "the project's indexgap.json or from public/ and static/ next to it.",
    "IndexNow: ключ, файл ключа и запись в indexgap.json. Сеть не трогается.":
        "IndexNow: key, key file and the record in indexgap.json. No network.",
    "\nДальше: задеплой (файл ключа должен открываться на сайте), затем\n  indexgap indexnow "
    "push --changed            — пробный прогон\n  indexgap indexnow push --changed --send     "
    "— отправка":
        "\nNext: deploy (the key file must open on the site), then\n  indexgap indexnow push "
        "--changed            — dry run\n  indexgap indexnow push --changed --send     — send",
    "Что отправлять? --changed — изменившиеся адреса (по lastmod sitemap или git diff), --urls "
    "файл — готовый список.":
        "What to send? --changed — changed URLs (by sitemap lastmod or git diff), --urls file "
        "— a ready list.",
    "--urls — список одного сайта; с --portfolio используй --changed.":
        "--urls is a list for one site; with --portfolio use --changed.",
    "\nЭто пробный прогон: {a0} URL готовы к отправке на {a1}. Чтобы отправить — добавь "
    "--send. Сначала деплой, потом --send.":
        "\nThis is a dry run: {a0} URLs are ready to go to {a1}. To send, add --send. Deploy "
        "first, then --send.",

    # ── cli.py: bing ────────────────────────────────────────────────────────
    "--changed: нужен --sitemap или \"indexnow\": {\"sitemap\": …} в indexgap.json.":
        "--changed: needs --sitemap or \"indexnow\": {\"sitemap\": …} in indexgap.json.",
    "Нужен адрес сайта: --site https://example.com или site в indexgap.json.":
        "The site address is needed: --site https://example.com or site in indexgap.json.",
    "Bing Webmaster API: запросы, страницы и ошибки обхода для {a0}. Запросы бесплатны; "
    "ключ — {a1}.":
        "Bing Webmaster API: queries, pages and crawl errors for {a0}. The requests are free; "
        "the key is {a1}.",
    "запросы": "queries",
    "страницы": "pages",
    "ошибки обхода": "crawl errors",
    "  {a0}: {a1} строк → {a2}": "  {a0}: {a1} rows → {a2}",
    "  Отчёт Copilot / AI Performance через API не отдаётся и здесь не поддерживается: формат "
    "выгрузки ещё не подтверждён образцом.":
        "  The Copilot / AI Performance report is not served by the API and is not supported "
        "here: its export format is not yet confirmed by a sample.",
    "Что отправлять? --urls файл со списком или --changed — адреса с lastmod sitemap не "
    "раньше --since.":
        "What to send? --urls with a list file or --changed — URLs whose sitemap lastmod is "
        "not earlier than --since.",
    "  {a0} адрес(ов) не с {a1} пропущено": "  {a0} URL(s) not on {a1} skipped",
    "Bing URL Submission API: {a0} URL, батчей по {a1}: {a2}. Бесплатно; расходует суточную "
    "квоту сайта — её прочитаю из API при --send (ключ — {a3}). Обычно хватает IndexNow: этот "
    "путь — запасной.":
        "Bing URL Submission API: {a0} URLs, batches of {a1}: {a2}. Free; it spends the site's "
        "daily quota, which is read from the API with --send (key: {a3}). IndexNow is usually "
        "enough: this is the fallback.",
    "Bing: квота на сегодня {a0}, на месяц {a1}": "Bing: quota {a0} for today, {a1} for the month",
    "  отправлено {a0} из {a1}": "  {a0} of {a1} sent",
    "  не поместились в квоту: {a0} — Bing узнает о них через IndexNow":
        "  over the quota: {a0} — Bing will learn about them through IndexNow",

    # ── cli.py: справка ─────────────────────────────────────────────────────
    "IndexNow для проекта или всего портфеля: setup — ключ и файл ключа, push — изменившиеся "
    "адреса":
        "IndexNow for a project or the whole portfolio: setup — key and key file, push — "
        "changed URLs",
    "setup — ключ, файл ключа и запись в indexgap.json; push — отправить изменившиеся адреса":
        "setup — key, key file and the record in indexgap.json; push — send the changed URLs",
    "все проекты портфеля, у каждого свой ключ":
        "every project of the portfolio, each with its own key",
    "путь к indexgap.json; по умолчанию ищется в текущем каталоге и выше":
        "path to indexgap.json; by default looked up in the current directory and above",
    "setup: куда положить файл ключа — КОРЕНЬ публикации; по умолчанию public/ или static/ "
    "рядом с indexgap.json":
        "setup: where to put the key file — the publish ROOT; by default public/ or static/ "
        "next to indexgap.json",
    "setup: выдать новый ключ, даже если он уже есть":
        "setup: issue a new key even if there is one",
    "push: ключ, если его нет в indexgap.json": "push: the key, if indexgap.json has none",
    "push: изменившиеся адреса — по lastmod sitemap или по git diff":
        "push: changed URLs — by sitemap lastmod or by git diff",
    "push: готовый список адресов, по одному в строке": "push: a ready list of URLs, one per line",
    "push: откуда брать изменения — lastmod sitemap, git diff или манифест содержимого "
    "(как у notify); по умолчанию sitemap":
        "push: where changes come from — sitemap lastmod, git diff or the content manifest "
        "(as notify does); sitemap by default",
    "push --source manifest: каталог со страницами; по умолчанию из indexgap.json":
        "push --source manifest: the pages directory; from indexgap.json by default",
    "--source manifest — изменившиеся страницы одного проекта по манифесту; --portfolio и "
    "--urls с ним не сочетаются.":
        "--source manifest sends one project's changed pages from its manifest; it does not "
        "combine with --portfolio or --urls.",
    "sitemap.xml сборки; по умолчанию \"indexnow\".sitemap из indexgap.json или поле sitemap "
    "проекта в портфеле":
        "the build's sitemap.xml; by default \"indexnow\".sitemap from indexgap.json or the "
        "project's sitemap field in the portfolio",
    "sitemap: дата YYYY-MM-DD (по умолчанию — последняя принятая отправка из журнала); git: "
    "ревизия, например HEAD~1":
        "sitemap: a date YYYY-MM-DD (by default the last accepted submission in the log); git: "
        "a revision, for example HEAD~1",
    "первая отправка: журнала ещё нет, и уйти должен весь sitemap":
        "first submission: there is no log yet, and the whole sitemap should go",
    "разрешить скачать sitemap по адресу в сети": "allow downloading the sitemap from a URL",
    "Bing Webmaster API: pull — запросы, страницы и ошибки обхода в CSV; submit — URL "
    "Submission API":
        "Bing Webmaster API: pull — queries, pages and crawl errors to CSV; submit — URL "
        "Submission API",
    "pull — выгрузить данные консоли; submit — отправить адреса":
        "pull — export the console's data; submit — send URLs",
    "адрес сайта, как он записан в Bing Webmaster Tools; по умолчанию из indexgap.json":
        "the site address as registered in Bing Webmaster Tools; by default from indexgap.json",
    "pull: куда положить bing-queries.csv, bing-pages.csv и bing-crawl-issues.csv":
        "pull: where to put bing-queries.csv, bing-pages.csv and bing-crawl-issues.csv",
    "submit: список адресов, по одному в строке": "submit: a list of URLs, one per line",
    "submit: изменившиеся адреса, как у indexnow push --changed":
        "submit: changed URLs, as in indexnow push --changed",
    "submit --changed: откуда брать изменения; по умолчанию sitemap":
        "submit --changed: where changes come from; sitemap by default",
    "submit --changed: sitemap.xml сборки": "submit --changed: the build's sitemap.xml",
    "submit --changed: дата YYYY-MM-DD или ревизия git":
        "submit --changed: a date YYYY-MM-DD or a git revision",
    "submit: действительно отправить; без него — пробный прогон":
        "submit: really send; without it — a dry run",
}
