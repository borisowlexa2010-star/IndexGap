---
name: indexgap-engines
description: >
  Роутер по индексам: какие индексы на каком проекте красные и что сделать
  сегодня. Оптимизируем индекс, а не интерфейс: ChatGPT, Copilot, DuckDuckGo
  и Yahoo берут страницы из индекса Bing, Gemini и AI Overviews — из Google,
  Claude — из Brave. Используй, когда человек спрашивает, видят ли сайт
  поисковики и ИИ-ассистенты, с чего начать на неделе, почему нет в Bing,
  Naver, Seznam, Baidu или Яндексе. Триггеры: «какие поисковики нас не
  видят», «что делать сегодня по индексации», «покрытие индексов»,
  «индексы по портфелю»; which indexes are red, what to do today, index
  coverage across my sites.
---

# Индексы: что красное и что делать сегодня

Нет команды `indexgap`: запусти без установки — `uvx indexgap …` (нужен uv)
или поставь один раз — `pipx install indexgap`. Из исходников —
`PYTHONPATH=<путь> python3 -m indexgap …`.

```bash
indexgap engines                                    # проект из indexgap.json
indexgap engines --doctor indexgap-doctor.json --cite indexgap-cite.json
indexgap engines --portfolio portfolio.json         # таблица по каждому проекту
```

Сети команда не трогает: читает только файлы, которые ей дали.

## Принцип

Интерфейсов много, индексов мало. Реестр «интерфейс → индекс» —
`indexgap/data/engines_map.json`: у каждого индекса консоль, рычаги
(`webmaster`, `indexnow`, `robots`, `api`), боты и способ замера ответов.
Попав в индекс, страница доступна всем его интерфейсам сразу; поэтому
вопрос «как попасть в Copilot» — это вопрос про индекс Bing.

Какие интерфейсы на каком индексе, печатает `indexgap markets` (таблица
«поверхность → индекс»).

## Какие индексы считаются

Глобальные — всегда: Google, Bing, Brave, Perplexity, xAI, Apple, Meta.
Региональные — если у них есть доля на рынках проекта (`"markets"` в
indexgap.json или `--market`): Яндекс (RU, KZ, BY, UZ, TR), Naver (KR),
Seznam (CZ), Staan (FR, DE), Baidu, 360 Search и Sogou (CN), Daum (KR), Petal
Search (EG, IQ, JO). Индекс с долей меньше 10% — info. У китайских, корейского
и Petal есть консоль вебмастера, но её выгрузку indexgap пока не читает: она
названа ссылкой. Shenma доли в данных не имеет и только перечислен. Независимые индексы (Mojeek, Yep) перечислены и не требуются никогда;
Yep ходит ботом AhrefsBot, и запрет AhrefsBot убирает сайт и из Yep.

Арабские рынки (SA, AE, EG, QA, KW, BH, OM, JO, MA, DZ, TN, IQ, LB) задаются
по одному или группами: `--market ARAB` — все тринадцать, `--market GCC`
— страны Залива. На всех них Google — больше 90%, второй — Bing.

## Факты и цвет

| Факт | Откуда |
|---|---|
| выгрузка консоли | `--indexed движок=файл` или блок рынков в `--doctor` JSON |
| бот пускается robots.txt | robots.txt проекта или `--robots`; смотрится главный бот индекса |
| бот в логах | `--logs`, `--doctor` (раздел ai_crawlers) или `--visits` |
| замер ответов | `--cite` (результат `indexgap cite`), выгрузка Copilot |

`--visits` — JSON визитов краулеров: список строк
`{"date", "bot", "index", "url", "status"}` или объект с полем `rows`
(так пишет `indexgap crawlers --import-format`). `index` можно не указывать —
он берётся по имени бота из реестра.

* **зелёный** — все применимые факты есть;
* **красный** — ни одного, или главный бот закрыт в robots.txt, или CDN не
  пускает бота (`bot_probe` и находка `bot-blocked-cdn` из doctor JSON);
* **жёлтый** — между ними, или проверить нечем (у Staan нет опубликованного
  бота и консоли).

`?` в строке — данных нет. Это не «плохо», это «не знаем»: попроси принести.

## Находки

* `index-uncovered` — индекс красный. warning для глобальных индексов и для
  региональных с долей от 10% на рынке проекта, иначе info.
* `no-measure` — у индексов есть замеряемые интерфейсы, а замера нет.
* `bot-blocked-cdn` — находит doctor (`--probe-bots`); engines её читает.

## Что говорить человеку

**Начни со строки «→».** У каждого нецветного индекса она называет одно
действие на сегодня: пустить бота в CDN, открыть robots.txt, подключить
консоль, принести логи, замерить ответы. Делай по одному индексу за раз,
сначала красные с warning.

**Цвет — про доступ, а не про позиции.** Зелёный индекс не обещает ни
показов, ни цитирований: он говорит, что сайт для индекса открыт и это
подтверждено данными.

**Портфель.** `indexgap portfolio` пишет колонку «индексы зелёные/всего».
Факты для неё — поля проекта `indexed`, `doctor`, `cite`, `visits`, `logs`
(строка или список путей) и `markets`. Находки покрытия попадают в портфель
только у проектов, которым дали факты.

**Ничего не отправляй сам.** IndexNow (`indexgap indexnow push --source manifest --send`), переобход
Яндекса и Baidu push — только с ключом владельца и явным `--send`.

## Если есть коннекторы

IndexGap сам не ставит и не вызывает MCP-серверы: ты берёшь данные через
коннектор, сохраняешь файлом (CSV или JSON — поля как в ответе) и передаёшь
команде. Какой коннектор для какого шага и что сверено: `indexgap integrations
--connectors`. Ничего не скрейпь вместо выгрузки: нет выгрузки — так и скажи.
Неофициальный сервер получает ключ человека — без ревью его кода не предлагай.

* **Cloudflare** (официальный MCP `https://mcp.cloudflare.com/mcp`) — настройки
  ботов и AI Crawl Control смотри и меняй в Cloudflare; визиты ботов — файлы
  Logpush `http_requests` → `indexgap crawlers --import-format cloudflare`. Отдаёт ли
  коннектор отчёты AI Crawl Control, не проверено — не обещай.
* **Ahrefs** — `bot-analytics-crawled-pages-by-crawler` (JSON) →
  `indexgap crawlers --import-format ahrefs-bot`; `site-explorer-referring-domains` и
  `site-explorer-anchors` → `indexgap domain-check --links`.
* **Яндекс Вебмастер** — `indexgap yandex pull` (OAuth-токен `YANDEX_WEBMASTER_TOKEN`): страницы
  в поиске, причины исключения, запросы. `yandex-pages.csv` → `--indexed yandex=yandex-pages.csv`.
  Ручную выгрузку проси, только если токена нет.
* **Bing** — `indexgap bing pull`, а не неофициальный MCP.

## Входные файлы через коннекторы данных (DataForSEO, Tavily, Exa, Bright Data, Ahrefs)

`engines` читает факты, а не позиции, поэтому данные коннекторов в основном
попадают в него через файл другой команды. Перед платным вызовом спроси.

* **Ahrefs** — `bot-analytics-crawled-pages-by-crawler` → `crawlers
  --import-format ahrefs-bot` → `engines --visits`; `site-explorer-top-pages`
  → `doctor --indexed ahrefs=ФАЙЛ` (собственный индекс Ahrefs, а не Google).
* **DataForSEO `serp_organic_live_advanced`** — только `google`, `bing` и
  `yahoo`, и страница выдачи — не выгрузка индекса: индекс она зелёным не
  делает. Ответ по Google идёт в `ctr-gap --serp`.
* **DataForSEO `ai_opt_llm_ment_search`** (упоминания в LLM) — только
  `chat_gpt` и `google`, и это сводные метрики, а не ответы: замером для
  `--cite` они не являются. Ответы из `ai_optimization_llm_response` —
  являются; формат файла — в скилле `indexgap-cite`.
* **Bright Data `search_engine`** ищет только в `bing` или `google`.
* **Tavily и Exa** отдают адреса и фрагменты без поисковика и позиции: в
  `engines` их ничто не читает.

**Яндекс не покрывает ни один из них.** Для Яндекса — консоль и существующие
импорты: `indexgap yandex pull` или выгрузка Яндекс Вебмастера через `--indexed yandex=ФАЙЛ` (здесь или в
`doctor`), визиты YandexBot из логов (`--logs` или `crawlers`), ответы Алисы
AI через `indexgap cite --provider yandex` или вставленные в `answers/alice/`,
выгрузка Wordstat — файл ключей для `indexgap plan`.
