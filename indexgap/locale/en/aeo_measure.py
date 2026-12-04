# -*- coding: utf-8 -*-
"""prompts, cite --import, --facts, --targets — замер ИИ-ответов, English."""

MESSAGES = {
    # ── prompts.py ────────────────────────────────────────────────────────────
    "{a0}: поле {a1} должно быть списком строк": "{a0}: the field {a1} must be a list of strings",
    "Не указан бренд: --brand Имя или --brand brand.json":
        "No brand given: --brand Name or --brand brand.json",
    "Файл бренда {a0} не найден.": "Brand file {a0} not found.",
    "{a0}: не JSON ({a1})": "{a0}: not JSON ({a1})",
    "{a0}: нужен объект с полем \"brand\" — названием бренда":
        "{a0}: an object with a \"brand\" field, the brand name, is required",
    "{a0}: not_confused_with — список имён или объектов с полями name, domain, terms":
        "{a0}: not_confused_with is a list of names or of objects with name, domain and terms",
    "{a0}: competitors — объект, где у каждого имени домен строкой или объект с полями domain и aliases":
        "{a0}: competitors is an object whose values are a domain string or an object with "
        "domain and aliases",
    "{a0}: нужны колонки id и prompt (и желательно words, type, persona, country, branded)":
        "{a0}: the columns id and prompt are required (and ideally words, type, persona, "
        "country, branded)",
    "строка {a0}: нет id или текста вопроса": "row {a0}: no id or no prompt text",
    "строка {a0}: id {a1} уже был": "row {a0}: id {a1} is already used",
    "строка {a0}: branded — 0 или 1, а стоит «{a1}»": "row {a0}: branded is 0 or 1, not “{a1}”",
    "{a0}: words — category или buyer, а стоит «{a1}»": "{a0}: words is category or buyer, not “{a1}”",
    "{a0}: type — одно из {a1}, а стоит «{a2}»": "{a0}: type is one of {a1}, not “{a2}”",
    "{a0}: у вопроса без бренда нужны words и type — иначе разбивка его не увидит":
        "{a0}: a discovery prompt needs words and type, or the splits cannot see it",
    "в вопросе без бренда названо «{a0}»: такой вопрос меряет только то, знает ли ИИ имя. Перепиши без бренда или поставь branded=1 — тогда он пойдёт только в сверку фактов":
        "the discovery prompt names “{a0}”: it only measures whether the model knows the name. "
        "Rewrite it without the brand, or set branded=1 so it goes to the facts check only",
    "в вопросе словами покупателя стоит слово категории «{a0}». Покупатель описывает задачу, а не категорию: без этого разрыв category/buyer не виден":
        "the buyer-words prompt contains the category word “{a0}”. A buyer describes the job, "
        "not the category; otherwise the category/buyer gap cannot be seen",
    "вопросов словами покупателя {a0} из {a1}: меньше трети. Разрыв category/buyer по ним не посчитать — допиши вопросы словами покупателя":
        "{a0} of {a1} prompts are in buyer words, fewer than a third. The category/buyer gap "
        "cannot be measured on them; add buyer-words prompts",
    "вопросов без бренда {a0}, нужно хотя бы {a1}: на меньшем наборе одна случайность двигает долю на десятки процентов":
        "{a0} discovery prompts, at least {a1} are needed: on a smaller set one random answer "
        "moves a rate by tens of points",
    "почти тот же вопрос, что {a0}: два почти одинаковых вопроса считают одно и то же дважды. Оставь один или поменяй тип, персону или страну":
        "nearly the same prompt as {a0}: two near-identical prompts count the same thing "
        "twice. Keep one, or change the type, persona or country",
    "# Вопросы для ручного замера ИИ-ответов": "# Prompts for a manual AI answer measurement",
    "Как собирать, чтобы ответы можно было сравнивать:":
        "How to collect the answers so that they can be compared:",
    "1. Спрашивай в приложении (ChatGPT, Gemini, Perplexity…), а не через API, и во временном чате: без истории и памяти аккаунта. API отвечает иначе, чем приложение.":
        "1. Ask in the app (ChatGPT, Gemini, Perplexity…), not through the API, and in a "
        "temporary chat: no history and no account memory. The API answers differently "
        "from the app.",
    "2. Копируй ответ кнопкой «Копировать» под ответом, а не выделением мышью: так сохраняются ссылки на источники.":
        "2. Copy the answer with the Copy button under it, not by selecting it with the "
        "mouse: that keeps the source links.",
    "3. Сохраняй каждый ответ в `answers/<engine>/<id>.md`, например `answers/{a0}/{a1}.md`. Один файл — один ответ.":
        "3. Save each answer as `answers/<engine>/<id>.md`, for example `answers/{a0}/{a1}.md`. "
        "One file, one answer.",
    "4. Для {a0} вопросов ближе всего к покупке (alternatives, vs, price, затем best) сделай ещё два замера в новых временных чатах: `answers-s2/<engine>/<id>.md` и `answers-s3/<engine>/<id>.md`. Ответ недетерминирован, и один замер на вопрос — это одна выборка, а не факт.":
        "4. For the {a0} prompts closest to buying (alternatives, vs, price, then best) take "
        "two more samples in new temporary chats: `answers-s2/<engine>/<id>.md` and "
        "`answers-s3/<engine>/<id>.md`. Answers are not deterministic, and one answer per "
        "prompt is one sample, not a fact.",
    "5. Затем: `indexgap cite --import answers/ --import answers-s2/ --import answers-s3/ --prompts prompts.csv --brand brand.json --out cite.json`.":
        "5. Then: `indexgap cite --import answers/ --import answers-s2/ --import answers-s3/ "
        "--prompts prompts.csv --brand brand.json --out cite.json`.",
    "Папки движков: {a0}.": "Engine folders: {a0}.",
    "## Три замера": "## Three samples",
    "Эти вопросы задаются трижды: {a0}.": "These prompts are asked three times: {a0}.",
    "## Вопросы": "## Prompts",
    "Сохранить: `answers/<engine>/{a0}.md`": "Save as: `answers/<engine>/{a0}.md`",
    "## Вопросы с брендом — только для сверки фактов": "## Branded prompts — facts check only",
    "В счёт видимости не идут. Нужны, чтобы увидеть, что ИИ говорит о бренде: цены, тарифы, возможности.":
        "They never count towards visibility. They show what AI says about the brand: prices, "
        "plans, features.",

    # ── aeo_import.py ─────────────────────────────────────────────────────────
    "{a0}: collected_via — одно из {a1}, а стоит «{a2}»": "{a0}: collected_via is one of {a1}, not “{a2}”",
    "{a0}: ответов не найдено. Нужна раскладка answers/<engine>/<id>.md — по папке на движок.":
        "{a0}: no answers found. The layout is answers/<engine>/<id>.md, one folder per engine.",
    "{a0}: нет ни такого файла, ни каталога.": "{a0}: no such file or folder.",
    "{a0}: замер cite до 1.31 — в нём нет текстов ответов, и разобрать их нельзя. Повтори замер с --send.":
        "{a0}: a cite measurement from before 1.31 has no answer texts and cannot be scored. "
        "Measure again with --send.",
    "{a0}: формат {a1} не поддерживается. Читаются {a2} и {a3}.":
        "{a0}: format {a1} is not supported. {a2} and {a3} are read.",
    "{a0}: не понять, что это. Нужен каталог answers/<engine>/<id>.md, артефакт {a1}, выгрузка {a2} или JSON indexgap cite.":
        "{a0}: unrecognised input. Expected an answers/<engine>/<id>.md folder, an {a1} "
        "artifact, a {a2} export or indexgap cite JSON.",

    # ── aeo_score.py ──────────────────────────────────────────────────────────
    "«{a0}» рекомендуют в {a1} ответах, а в brand.json его нет: добавь в competitors, иначе доля голоса и цели считаются без него":
        "“{a0}” is recommended in {a1} answers but is not in brand.json: add it to "
        "competitors, or the share of voice and the targets are counted without it",
    "«{a0}»: ни один из {a1} ответов не рекомендует никого. Вопрос пока ничей — самый ясный ответ на него может занять это место":
        "“{a0}”: none of {a1} answers recommends anyone. Nobody owns the question yet; the "
        "clearest answer to it can take the place",
    " Первое предложение {a0} называет бренд — ответ взял с неё что-то другое.":
        " The first sentence of {a0} names the brand; the answer took something else from it.",
    " Первое предложение {a0} бренд не называет: начни страницу с того, кто вы и для кого.":
        " The first sentence of {a0} does not name the brand: open the page with who you are "
        "and who it is for.",
    "ответ ссылается на ваш сайт ({a0}), но бренд не называет: страницу используют как источник, а выбирают других.{a1}":
        "the answer cites your site ({a0}) but does not name the brand: the page is used as a "
        "source while others are picked.{a1}",
    "в {a0} из {a1} ответов, которые вас рекомендуют, процитирована ваша же страница. Чем выше доля, тем сильнее рекомендации держатся на своём сайте, а не на сторонних источниках":
        "{a0} of the {a1} answers that recommend you also cite your own page. The higher the "
        "share, the more the recommendations rest on your own site rather than on third-party "
        "sources",
    "{a0} уже есть, но это не JSON. Исправь или убери его: в нём могут быть заполненные руками списки.":
        "{a0} exists but is not JSON. Fix or move it first: it may hold hand-filled lists.",
    "Замеры не сравнимы: набор вопросов разный (хеш prompts.csv {a0} → {a1}). Новый вопрос — не рост, убранный — не падение; сравнивать можно только один и тот же набор.":
        "The runs are not comparable: the prompt sets differ (prompts.csv hash {a0} → {a1}). "
        "A new prompt is not growth and a removed one is not a drop; only the same set can "
        "be compared.",
    "Замеры не сравнимы: собраны по-разному ({a0} → {a1}). Приложение и API отвечают по-разному, и разница способов выглядела бы как сдвиг.":
        "The runs are not comparable: they were collected differently ({a0} → {a1}). The app "
        "and the API answer differently, and the difference in method would look like a shift.",
    "один замер на вопрос": "one sample per prompt",
    "до {a0} замеров на вопрос": "up to {a0} samples per prompt",
    "рекомендуют": "recommended",
    "называют": "named",
    "Разрыв category/buyer [{a0}]: {a1} в {a2} вопросов словами категории против {a3} словами покупателя ({a4})":
        "Category/buyer gap [{a0}]: {a1} in {a2} of category-words prompts versus {a3} of "
        "buyer-words prompts ({a4})",
    " — списки recommended ещё не заполнены, это упоминания":
        " — the recommended lists are not filled yet, these are mentions",
    "Разрыв category/buyer: ответов на вопросы без бренда нет":
        "Category/buyer gap: there are no answers to discovery prompts",
    "ответов без бренда": "discovery answers",
    "цитируют ваш сайт": "cite your site",
    "первыми": "first place",
    "средняя позиция": "average position",
    "с источниками": "with sources",
    "метрика": "metric",
    "### {a0}: по движкам, словам и типам": "### {a0}: by engine, words and type",
    "ответов": "answers",
    "Доля голоса ({a0}): {a1}": "Share of voice ({a0}): {a1}",
    "Почему проиграно ({a0}): {a1}": "Why it was lost ({a0}): {a1}",
    "Без метки loss: {a0} ответов, где вас не рекомендуют":
        "No loss label: {a0} answers that do not recommend you",
    "названы": "named",
    "ответы ИИ": "AI answers",
    "## Находки": "## Findings",
    "## Неверные факты": "## Wrong facts",
    "## Ответы": "## Answers",

    # ── aeo_facts.py ──────────────────────────────────────────────────────────
    "строка {a0}": "row {a0}",
    "без ссылки": "no link",
    "{a0} — страница сравнения у конкурента": "{a0}, a competitor's comparison page",
    "{a0} — страница сравнения": "{a0}, a comparison page",
    "ответ пишет {a0} («{a1}»), а на сайте {a2} — {a3}. Ответ ссылается здесь на {a4}":
        "the answer says {a0} (“{a1}”), the site says {a2} on {a3}. Next to the claim the "
        "answer cites {a4}",

    # ── cli.py ────────────────────────────────────────────────────────────────
    "\nС прошлого разбора (тот же prompts.csv, тот же способ сбора):":
        "\nSince the previous scoring (same prompts.csv, same collection method):",
    "  сравнивать нечего: в одном из разборов нет заполненных цифр":
        "  nothing to compare: one of the scorings has no filled numbers",
    "  [{a0}] {a1:<20} {a2}/{a3} → {a4}/{a5}  ({a6:+.0%})  {a7}":
        "  [{a0}] {a1:<20} {a2}/{a3} → {a4}/{a5}  ({a6:+.0%})  {a7}",
    "{a0}: это не разбор `indexgap cite --import`. Разбор ответов сравнивается только с разбором, а замер через API — с замером.":
        "{a0}: this is not an `indexgap cite --import` scoring. A scoring is compared only "
        "with a scoring, and an API measurement only with an API measurement.",
    "--facts и --targets работают с ответами: добавь --import answers/ (или --import cite.json)":
        "--facts and --targets work on answers: add --import answers/ (or --import cite.json)",
    "Для разбора ответов нужен набор вопросов: --prompts prompts.csv (id, prompt, words, type, persona, country, branded). Без него не понять, какой ответ на какой вопрос.":
        "Scoring answers needs the prompt set: --prompts prompts.csv (id, prompt, words, type, "
        "persona, country, branded). Without it there is no telling which answer answers "
        "which prompt.",
    "Для разбора ответов нужен бренд: --brand brand.json (или имя).":
        "Scoring answers needs the brand: --brand brand.json (or a name).",
    "{a0}: {a1}, ответов {a2}": "{a0}: {a1}, {a2} answers",
    "  ! {a0} лежит вне папки движка и пропущен: нужен answers/<engine>/<id>.md":
        "  ! {a0} is outside an engine folder and was skipped: use answers/<engine>/<id>.md",
    "--facts с --root: нужен и --site https://…, чтобы у страниц были адреса":
        "--facts with --root also needs --site https://… so that the pages have addresses",
    "--facts сверяет ответы с сайтом: укажи --root каталог сборки и --site, или --dataset, или --fetch и --site для живого сайта.":
        "--facts checks the answers against the site: give --root with the build folder and "
        "--site, or --dataset, or --fetch with --site for the live site.",
    "\nНе привязаны к вопросам ({a0}): {a1}": "\nNot matched to a prompt ({a0}): {a1}",
    "  ! loss «{a0}» — не из списка {a1}": "  ! loss “{a0}” is not one of {a1}",
    "\nСписки recommended не заполнены у {a0} ответов: прочитай ответ и впиши бренды, которые он рекомендует, по порядку ([] — никого), и loss, если вас среди них нет. Повторный запуск их сохранит.":
        "\n{a0} answers still need their recommended list: read each answer and list the "
        "brands it recommends, in order ([] for none), and a loss label when you are not "
        "among them. A re-run keeps them.",
    "\nНаходки:": "\nFindings:",
    "\nФакты: неверных {a0}, совпало {a1}, нечем проверить {a2}":
        "\nFacts: {a0} wrong, {a1} confirmed, {a2} with nothing to check against",
    "Цели: {a0} страниц → {a1}": "Targets: {a0} pages → {a1}",
    "  страницы не скачивались: добавь --fetch, чтобы узнать, есть ли на них вы и конкуренты":
        "  the pages were not downloaded: add --fetch to see whether you and the competitors "
        "are on them",
    "Замеры не сравнимы: набор вопросов разный (хеш prompts.csv {a0} → {a1}). Данные записаны в {a2}, сравнения нет.":
        "The runs are not comparable: the prompt sets differ (prompts.csv hash {a0} → {a1}). "
        "The data is written to {a2}, without a comparison.",
    "\nДанные: {a0}\nОтчёт: {a1}": "\nData: {a0}\nReport: {a1}",
    "Памятка: {a0} — вопросов {a1}": "Paste pack: {a0}, {a1} prompts",
    "Вопросов: {a0}, без бренда {a1}, с брендом {a2}": "Prompts: {a0}, {a1} discovery, {a2} branded",
    "  ! без --brand не проверено, нет ли бренда в вопросах без бренда":
        "  ! without --brand, discovery prompts were not checked for the brand name",
    "  ! без --category-words не проверено, нет ли слов категории в вопросах словами покупателя":
        "  ! without --category-words, buyer-words prompts were not checked for category words",
    "разобрать готовые ответы: каталог answers/<engine>/<id>.md (папки движков — chatgpt, claude, gemini, perplexity, copilot, alice, gigachat, deepseek, qwen, quark, reddit, comet, neon, dia, leo и другие из `indexgap prompts pack`), артефакт open-geo v1, выгрузку canonry v1 или JSON indexgap cite; можно повторять. Нужны --prompts prompts.csv и --brand":
        "score answers collected elsewhere: an answers/<engine>/<id>.md folder (engine folders: "
        "chatgpt, claude, gemini, perplexity, copilot, alice, gigachat, deepseek, qwen, quark, "
        "reddit, comet, neon, dia, leo and the others listed by `indexgap prompts pack`), an open-geo v1 artifact, a "
        "canonry v1 export or indexgap cite JSON; repeatable. Needs --prompts prompts.csv and "
        "--brand",
    "сверить цены и проценты из ответов с сайтом: --root со сборкой, --dataset или --fetch с --site":
        "check prices and percentages in the answers against the site: --root with the build, "
        "--dataset, or --fetch with --site",
    "каталог сборки сайта для --facts": "the site's build folder for --facts",
    "записать страницы, которые цитируют ответы, без своего сайта и сайтов конкурентов; с --provider brave — сторонние страницы из топ-20 Brave (source=brave)":
        "write the pages the answers cite, without your own and the competitors' sites; with "
        "--provider brave, the third-party pages in the Brave top 20 (source=brave)",
    "скачать процитированные страницы: для --targets, --facts и находки cited-not-named. Без флага сеть не трогается":
        "download the cited pages: for --targets, --facts and the cited-not-named finding. "
        "Without it nothing touches the network",
    "набор вопросов для замера ИИ-ответов: проверка и памятка":
        "the prompt set for measuring AI answers: lint and paste pack",
    "lint — проверить набор, pack — собрать памятку для ручного сбора":
        "lint checks the set, pack builds the paste pack for collecting answers by hand",
    "prompts.csv: id, prompt, words, type, persona, country, branded":
        "prompts.csv: id, prompt, words, type, persona, country, branded",
    "название бренда или brand.json": "the brand name or brand.json",
    "слова категории через запятую: в вопросах словами покупателя их быть не должно":
        "category words, comma-separated: buyer-words prompts must not contain them",
    "куда записать памятку (pack)": "where to write the paste pack (pack)",
    "папки движков через запятую; по умолчанию {a0}":
        "engine folders, comma-separated; default {a0}",

    # ── report.py, repair.py ─────────────────────────────────────────────────
    "Вопрос без бренда называет бренд: он меряет только то, знает ли ИИ имя.":
        "A discovery prompt names the brand: it only measures whether AI knows the name.",
    "В вопросе словами покупателя стоит слово категории.":
        "A buyer-words prompt contains a category word.",
    "Вопросов словами покупателя меньше трети набора.":
        "Fewer than a third of the prompts are in buyer words.",
    "Вопросов без бренда меньше двадцати: доли слишком шумные.":
        "Fewer than twenty discovery prompts: the rates are too noisy.",
    "Два почти одинаковых вопроса в наборе.": "Two near-identical prompts in the set.",
    "Ответы рекомендуют бренд, которого нет в brand.json.":
        "The answers recommend a brand that is not in brand.json.",
    "На вопрос ни один ответ не рекомендует никого.":
        "No answer to the prompt recommends anyone.",
    "Ответ ссылается на ваш сайт, но бренд не называет.":
        "The answer cites your site but does not name the brand.",
    "Доля рекомендаций, в которых процитирована ваша же страница.":
        "The share of recommendations in which your own page is cited.",
    "ИИ называет о бренде цену или процент, которых нет на сайте.":
        "AI states a price or percentage about the brand that is not on the site.",
    "Перепиши вопрос без названия бренда или поставь ему branded=1: тогда он пойдёт только в сверку фактов.":
        "Rewrite the prompt without the brand name, or set branded=1 so that it goes to the "
        "facts check only.",
    "Перепиши вопрос словами покупателя: задача или боль вместо названия категории («клиенты платят с опозданием», а не «программа для счетов»).":
        "Rewrite the prompt in buyer words: the job or the pain instead of the category name "
        "(“clients pay late”, not “invoicing software”).",
    "Допиши вопросы словами покупателя, пока их не станет хотя бы треть: каждый вопрос категории — ещё раз словами покупателя.":
        "Add buyer-words prompts until they are at least a third: each category prompt once "
        "more in buyer words.",
    "Доведи набор до 20–30 вопросов без бренда, сохранив пропорции типов.":
        "Bring the set to 20–30 discovery prompts, keeping the proportions of the types.",
    "Оставь один из двух вопросов или поменяй во втором тип, персону или страну.":
        "Keep one of the two prompts, or change the type, persona or country of the second.",
    "Добавь бренд в competitors в brand.json (с доменом и псевдонимами) и повтори разбор.":
        "Add the brand to competitors in brand.json (with its domain and aliases) and score "
        "again.",
    "Опубликуй самый ясный ответ на этот вопрос: страница, озаглавленная точным вопросом покупателя, с прямым ответом в первом абзаце.":
        "Publish the clearest answer to this question: a page titled with the buyer's exact "
        "question, with a direct answer in the first paragraph.",
    "Открой процитированную страницу и начни её с того, кто вы, для кого и сколько стоите: страницу уже берут источником, но не находят в ней повода назвать вас.":
        "Open the cited page and start it with who you are, who it is for and what it costs: "
        "the page is already used as a source but gives no reason to name you.",
    "Если доля высокая, добивайся упоминаний на сторонних страницах, которые цитируют ответы (`--targets`): рекомендации, которые держатся только на своём сайте, легко теряются.":
        "If the share is high, work on mentions on the third-party pages the answers cite "
        "(`--targets`): recommendations that rest only on your own site are easily lost.",
    "Исправь источник, на который сослался ответ: свою устаревшую страницу поправь, у чужой страницы сравнения попроси исправить цифру. На своём сайте держи цену текстом на странице цен, а не картинкой.":
        "Fix the source the answer cited: correct your own outdated page, and ask the owner of "
        "a third-party comparison page to correct the figure. On your site, keep the price as "
        "text on the pricing page, not in an image.",

    # ── движки и провайдеры ───────────────────────────────────────────────────
    "Поиск — серверный инструмент deepseek_web_search, режим без размышлений: так ищет и отвечает чат DeepSeek. Источники приходят в annotations и server_tool_calls.":
        "Search is the deepseek_web_search server tool with thinking disabled, which is how "
        "DeepSeek Chat searches and answers. The sources come back in annotations and "
        "server_tool_calls.",
    "Поиск включён параметром enable_search в режиме agent, но модель сама решает, искать ли. Так ищут qwen-plus, qwen-flash и Qwen3.7 и ниже; Qwen4 и Qwen3.8 этот параметр не поддерживают. Адрес — общий домен DashScope сингапурского региона; адрес своего рабочего пространства или другого региона задаётся в indexgap.json.":
        "Search is enabled with enable_search in agent mode, but the model decides whether "
        "to search. qwen-plus, qwen-flash and Qwen3.7 and earlier search this way; Qwen4 and "
        "Qwen3.8 do not support the parameter. The endpoint is the shared DashScope domain of "
        "the Singapore region; set your workspace's endpoint or another region's in "
        "indexgap.json.",
    "Поиск — инструмент web_search, источники приходят отдельным списком web_search. Адрес — китайская платформа bigmodel.cn; для Z.ai адрес и движок поиска задаются в indexgap.json.":
        "Search is the web_search tool, and the sources come back as a separate web_search "
        "list. The endpoint is the Chinese bigmodel.cn platform; for Z.ai, set the endpoint "
        "and the search engine in indexgap.json.",
    "Поиск — плагин web_search в Responses API Ark. Это не приложение Doubao: у приложения свой поиск и своя выдача.":
        "Search is the web_search plugin of the Ark Responses API. This is not the Doubao app: "
        "the app has its own search and its own results.",
    "Поиск работает только в Conversations API, не в chat/completions. Le Chat ищет иначе — цифры близки, но не равны.":
        "Search works only in the Conversations API, not in chat/completions. Le Chat searches "
        "differently: the numbers are close, not equal.",
    "Модель Алисы AI через Responses API AI Studio, поиск — инструмент web_search (расходует квоту Search API). Это API, а не Алиса в приложении: цифры близки, но не равны. YandexGPT и другие модели каталога задаются в indexgap.json: `cite.yandex.model`.":
        "The Alice AI model through the AI Studio Responses API; search is the web_search "
        "tool (it uses Search API quota). This is the API, not Alice in the app: the numbers "
        "are close but not equal. YandexGPT and the folder's other models are set in "
        "indexgap.json: `cite.yandex.model`.",
    "для {a0} нужен ещё каталог облака: задай {a1} или `cite.yandex.folder` в indexgap.json":
        "{a0} also needs the cloud folder: set {a1} or `cite.yandex.folder` in indexgap.json",
    "ответ над обычной выдачей Google: копируй блок целиком вместе со ссылками":
        "the answer above Google's ordinary results: copy the whole block with its links",
    "китайское приложение": "Chinese app",
    "для русскоязычных рынков": "for Russian-language markets",
    "Имена папок, которые узнаёт разбор:": "Folder names the scoring recognises:",
    "Китайские приложения (DeepSeek, Qwen, Quark, Kimi, Doubao, Yuanbao, ERNIE, GLM) лучше всего отвечают на вопросы по-китайски — для китайского рынка пиши вопросы по-китайски. Для входа там может понадобиться китайский номер телефона.":
        "Chinese apps (DeepSeek, Qwen, Quark, Kimi, Doubao, Yuanbao, ERNIE, GLM) answer best when "
        "asked in Chinese; for the Chinese market, write the prompts in Chinese. Signing in "
        "may require a Chinese phone number.",
    "Alice AI (Яндекс) — для русскоязычных рынков: спрашивай по-русски.":
        "Alice AI (Yandex) is for Russian-language markets: ask in Russian.",

    # ── 1.33: ГигаЧат, Quark, Reddit Answers; Claude; Qwen; типы источников ──
    "для русскоязычных рынков; только приложение: API почти не ставит источники":
        "for Russian-speaking markets; app only: the API almost never cites sources",
    "ссылки ведут на ветки Reddit: меряется упоминание бренда и ссылки внутри веток":
        "links point to Reddit threads: it measures brand mentions and the links inside "
        "the threads",
    "ГигаЧат (Сбер) — тоже для русскоязычных рынков. Собирай ответы только в приложении: через API ГигаЧат почти не ставит ссылок на источники, и замер ссылок по нему ничего не покажет.":
        "GigaChat (Sber) is also for Russian-speaking markets. Collect its answers in the app "
        "only: through the API GigaChat almost never links its sources, so measuring links "
        "there shows nothing.",
    "Quark (Alibaba) — китайское приложение с ИИ-поиском: как и остальные китайские, спрашивай по-китайски.":
        "Quark (Alibaba) is a Chinese app with AI search: as with the other Chinese apps, ask "
        "in Chinese.",
    "Reddit Answers отвечает по веткам самого Reddit, и ссылки ведут на них, а не на сайты. По нему меряется, называют ли бренд в ответе, и ссылки на ветки, где о вас говорят: открой процитированные ветки и посмотри, есть ли там вы и конкуренты.":
        "Reddit Answers answers from Reddit's own threads, and its links point to them, not to "
        "websites. It measures whether the answer names the brand and links to the threads "
        "where you are discussed: open the cited threads and see whether you and the "
        "competitors are there.",
    "Поиск — серверный инструмент web_search Messages API, модель сама решает, искать ли. Источники — ссылки, которые ответ цитирует (citations), а не все найденные страницы. В приложении Claude поиск устроен иначе — цифры близки, но не равны. Модель задаётся в indexgap.json: `cite.claude.model`.":
        "Search is the server-side web_search tool of the Messages API, and the model decides "
        "whether to search. The sources are the links the answer cites (citations), not every "
        "page found. Search works differently in the Claude app: the numbers are close but not "
        "equal. Set the model in indexgap.json: `cite.claude.model`.",
    "{a0}: модель {a1} не ищет через enable_search — по документации Model Studio так ищут qwen-plus, qwen-flash и Qwen3.7 и ниже. Задай одну из них в `cite.qwen.model`.":
        "{a0}: the model {a1} does not search through enable_search; per the Model Studio "
        "documentation, qwen-plus, qwen-flash and Qwen3.7 and earlier do. Set one of them in "
        "`cite.qwen.model`.",
    "видео": "video",
    "форумы и сообщества": "forums and communities",
    "соцсети": "social networks",
    "обзорные площадки и каталоги": "review sites and directories",
    "СМИ": "media",
    "справочники и вики": "reference and wikis",
    "госсайты": "government sites",
    "сайты конкурентов": "competitor sites",
    "ваш сайт": "your site",
    "прочее": "other",
    "Где ИИ берёт источники в вашей нише": "Where AI takes its sources in your niche",
    "в собранных ответах источников нет": "the collected answers have no sources",
    "{a0} ссылок в {a1} ответах с источниками; считаются только собранные ответы":
        "{a0} links in {a1} answers with sources; only the collected answers are counted",
    "  {a0:<30} {a1}/{a2} ({a3:.0%}), в {a4} ответах — {a5}":
        "  {a0:<30} {a1}/{a2} ({a3:.0%}), in {a4} answers — {a5}",
}
