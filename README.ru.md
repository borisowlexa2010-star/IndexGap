# indexgap

IndexGap находит, что мешает страницам попасть в индексы поисковиков и ИИ, — и говорит, что именно исправить.

[![tests](https://img.shields.io/github/actions/workflow/status/borisowlexa2010-star/IndexGap/tests.yml?branch=main&label=tests)](https://github.com/borisowlexa2010-star/IndexGap/actions/workflows/tests.yml)
[![pypi](https://img.shields.io/pypi/v/indexgap)](https://pypi.org/project/indexgap/)
[![python](https://img.shields.io/pypi/pyversions/indexgap)](https://pypi.org/project/indexgap/)
[![dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)](https://github.com/borisowlexa2010-star/IndexGap/blob/main/pyproject.toml)
[![license](https://img.shields.io/badge/license-MIT-green)](https://github.com/borisowlexa2010-star/IndexGap/blob/main/LICENSE)

> [English README](README.md) · [Полное руководство](https://borisowlexa2010-star.github.io/IndexGap/guide.ru.html) · [Команды](https://borisowlexa2010-star.github.io/IndexGap/commands/index.html) · [Проверки](https://borisowlexa2010-star.github.io/IndexGap/checks/index.html)

IndexGap читает собранный сайт (или скачивает живой), выгрузки консолей и логи
сервера и находит разрывы: страницы, до которых не ведёт ни одна ссылка,
почти-дубли, числа, которых нет в данных, страницы, закрытые по ошибке,
индексы и ИИ-краулеры, которые вас не видят. К каждой находке — что сделать и
какой командой проверить результат. Тексты за вас он не пишет: он показывает,
где страницы слабые, чтобы вы сделали их сильнее.

## Установка

```bash
pipx install indexgap        # или без установки: uvx indexgap …
```

Python 3.9+, только стандартная библиотека, никаких зависимостей. Ветка
`main`: `git clone` репозитория и `pipx install -e .` в нём. На Windows, если
`python3` открывает магазин приложений, используйте `py -3`.

## Быстрый старт

```bash
cd ~/projects/my-site
indexgap init                     # один раз: страницы, адрес, тип контента, датасет → indexgap.json
npm run build                     # сборка сайта как обычно
indexgap check                    # все локальные проверки и HTML-отчёт
indexgap brief --write            # находки как наряды на починку в indexgap-briefs/
# … правите шаблон, данные или генератор, пересобираете …
indexgap diff ./prod-build ./out  # перед деплоем: что сломает новая сборка
indexgap sitemap --out-dir ./public          # sitemap с шардированием и честным lastmod
indexgap indexnow push --changed --send      # сообщить IndexNow, что действительно изменилось
indexgap doctor --indexed gsc.csv --indexed yandex.csv --logs access.log
                                  # воронка: сгенерировано → sitemap → каждый индекс → ИИ
```

`indexgap` без команды показывает, где проект сейчас и что запускать дальше.
Сборки нет? `indexgap fetch https://example.com --out-dir ./live` скачает
страницы из sitemap, и `check ./live` прочитает их как сборку. Вывод по
умолчанию английский, по-русски — с `--lang ru`.

Посмотреть, как это работает, можно на демо из десяти страниц, в каждую из
которых подложена одна типичная поломка:

```bash
git clone https://github.com/borisowlexa2010-star/IndexGap && cd IndexGap/examples/demo-site
indexgap check . --site https://demo.example \
  --dataset cities.csv --sitemap sitemap.xml --robots robots.txt
```

## Что он находит

**1. Разрывы в страницах и контенте — основа.** Числа на странице, которых нет
в строке данных, из которой она собрана; почти-дубли (группами, а не
поштучно); тонкие страницы и сироты; битые внутренние ссылки; глубина клика;
незаполненные места шаблона; `noindex` и чужой canonical, поставленные по
ошибке; JSON-LD, который расходится с видимым текстом; кластеры hreflang;
машинная читаемость для ИИ-поиска. `--profile saas` (а также `ecommerce`,
`local`, `media` и другие) называет типы страниц, которые такому бизнесу
нужны, а их нет. Находка на большинстве страниц одного шаблона становится
одним нарядом на этот шаблон.

**2. Покрытие индексами.** `doctor` строит воронку по выгрузкам, которые у вас
уже есть, — панели Google, Яндекса, Bing, Naver и Seznam или Ahrefs, Semrush,
Screaming Frog, GA4 и другие — и честно говорит, что доказывает каждый
источник. Каждая потеря раскладывается по разделам сайта, так что у разрыва
есть адрес. `engines` красит каждый индекс в зелёный, жёлтый или красный и
называет одно действие на сегодня.

**3. Отправка.** `sitemap` пишет sitemap с шардированием, где `lastmod`
меняется, только когда изменился текст. `indexnow` держит свой ключ у каждого
проекта и отправляет изменившиеся адреса; `bing submit` — через URL Submission
API Bing, а `doctor --market CN --send` отправляет китайские страницы в Baidu.
Без `--send` наружу не уходит ничего.

**4. Боты и логи.** `doctor --logs` и `crawlers` показывают, какие краулеры
на самом деле забирали какие страницы — поисковые, обучающие, ИИ-поиск и
агенты по запросу человека, — и какие разделы они обходят стороной. По тем же
логам видны браузеры посетителей и поисковики, в которых эти браузеры ищут по
умолчанию.

**5. Видимость в ИИ.** `cite` меряет, называют ли вас ответы ИИ, рекомендуют
ли и цитируют ли — по ответам, вставленным из приложений, или через API с
`--send`, — долей прогонов и с размером выборки. `prompts` проверяет набор
вопросов покупателя и собирает пакет для ручного сбора ответов.

**6. Спрос без страницы.** `ctr-gap` находит сниппеты ниже собственной кривой
CTR и намерения запросов (цена, «X vs Y», альтернативы), у которых есть показы,
но нет страницы. `plan` разбирает семантику до того, как сгенерирована хоть
одна страница; оба читают выгрузки трекеров позиций через `--positions`. Для
русскоязычного рынка `topvisor` читает Topvisor API напрямую
(`TOPVISOR_API_KEY`, `TOPVISOR_USER_ID`): `topvisor positions --project-id ID
--fetch` пишет CSV позиций в Яндексе и Google для `--positions`, а
`topvisor answers` — тексты ответов Алисы AI и AI Overviews для
`cite --import-answers`.

## Поисковики, ИИ и рынки

* **Индексы:** Google, Bing, Яндекс, Baidu, Naver, Seznam, Cốc Cốc, Petal,
  Sogou, 360 Search, Shenma, Daum, Brave и независимые Mojeek и Yep (в списке,
  но не обязательны). `markets --market` по долям StatCounter говорит, какие
  консоли нужны вашим странам.
* **ИИ-ассистенты и ИИ-браузеры:** краулеры и рефереры ChatGPT, Perplexity,
  Claude, Gemini, Copilot, DeepSeek, Алисы AI и других; облачные браузерные
  агенты, которые называют или подписывают себя; Comet, Dia, Opera Neon и
  другие ИИ-браузеры — с тем, что у каждого можно измерить, а что нельзя.
* **Обычные браузеры:** около шестидесяти, с поиском по умолчанию по регионам
  (Яндекс Браузер → Яндекс, Edge → Bing, Whale → Naver), и встроенные браузеры
  приложений, из-за которых визиты становятся «прямыми заходами».
* **Арабоязычные рынки:** SA, AE, EG, QA, KW, BH, OM, JO, MA, DZ, TN, IQ и LB,
  группами `--market ARAB` и `--market GCC`; страницы с письмом справа
  налево без `dir="rtl"` (`rtl-no-dir`); арабские даты и валюты на страницах;
  коды hreflang вроде `ar-KSA` и `ar-AR` — находки.

## В CI и для агентов

Базовая линия позволяет включить `--strict` на сайте со старыми находками:
сборка падает только на новых.

```bash
indexgap check --out indexgap-baseline.json      # один раз; закоммитить файл
indexgap check --baseline indexgap-baseline.json --strict
```

В GitHub это один шаг: сводка появляется на странице прогона, HTML-отчёт
сохраняется артефактом, а с `old-root` тот же шаг запускает и `diff` против
предыдущей сборки.

```yaml
- run: npm run build
- uses: borisowlexa2010-star/IndexGap@v3.7.0
  with:
    root: out
    site: https://example.com
    baseline: indexgap-baseline.json   # необязательно
```

Как хук [pre-commit](https://pre-commit.com):

```yaml
- repo: https://github.com/borisowlexa2010-star/IndexGap
  rev: v3.7.0
  hooks:
    - id: indexgap-check
      args: [public, --site, https://example.com]
```

Коды выхода: `0` — прогон завершён; `1` — `--strict` и есть критичные
находки; `2` — неверный ввод; `130` — прервано. Принятые находки и риск по
шаблонам — в разделе [«В CI»](https://borisowlexa2010-star.github.io/IndexGap/guide.ru.html#в-ci) руководства.

Скиллы для агентов и MCP-сервер, без клона репозитория:

```bash
uvx indexgap skills install --global            # Claude Code: ~/.claude/skills/
uvx indexgap skills install --project . --agent codex,cursor,gemini
claude mcp add --scope user indexgap -- uvx indexgap mcp
```

Как плагин Claude Code: `/plugin marketplace add borisowlexa2010-star/IndexGap`,
затем `/plugin install indexgap@indexgap`. Другие агенты, ZIP для claude.ai и
настройки MCP для Desktop, Cursor и VS Code — в разделе
[«Скиллы и MCP без клона»](https://borisowlexa2010-star.github.io/IndexGap/guide.ru.html#скиллы-и-mcp-без-клона).

Из Python `indexgap.api` запускает команды как функции: они ничего не печатают и
возвращают JSON команды словарём, плюс `exit_code` и `output`. Это `check`,
`doctor`, `brief`, `plan`, `sitemap`, `indexnow`, `markets`, `engines` и, с 3.1,
`diff`, `ctr_gap`, `cite`, `crawlers`, `portfolio`, `status`, `prompts`, `fetch`
(`api.diff("prod", "out", site="https://lumenly.example")`). Флаги — именованные
аргументы; подробнее — раздел [Python API](https://borisowlexa2010-star.github.io/IndexGap/guide.ru.html#python-api) руководства.

## Команды

`indexgap --help` показывает их все; имя ведёт на страницу команды.

| Команда | Что делает |
|---|---|
| [`status`](https://borisowlexa2010-star.github.io/IndexGap/commands/status.html) | где проект и что запускать дальше; то же, что просто `indexgap` |
| [`init`](https://borisowlexa2010-star.github.io/IndexGap/commands/init.html) | установка в проект: скиллы для агента и конфиг |
| [`check`](https://borisowlexa2010-star.github.io/IndexGap/commands/check.html) | все локальные проверки — текст, структура, машинная читаемость — и отчёт |
| [`brief`](https://borisowlexa2010-star.github.io/IndexGap/commands/brief.html) | находки как наряды на починку в `indexgap-briefs/` |
| [`diff`](https://borisowlexa2010-star.github.io/IndexGap/commands/diff.html) | две сборки перед деплоем: что сломает новая |
| [`sitemap`](https://borisowlexa2010-star.github.io/IndexGap/commands/sitemap.html) | sitemap с шардированием и честным `lastmod` |
| [`indexnow`](https://borisowlexa2010-star.github.io/IndexGap/commands/indexnow.html) | ключи и отправка IndexNow для проекта или всего портфеля |
| [`bing`](https://borisowlexa2010-star.github.io/IndexGap/commands/bing.html) | Bing Webmaster API: запросы, страницы и ошибки обхода; отправка адресов |
| [`yandex`](https://borisowlexa2010-star.github.io/IndexGap/commands/yandex.html) | Яндекс Вебмастер API: страницы в поиске, причины исключения, запросы, проблемы сайта |
| [`doctor`](https://borisowlexa2010-star.github.io/IndexGap/commands/doctor.html) | воронка по выгрузкам и логам: каждый индекс, ИИ-боты, браузеры посетителей |
| [`engines`](https://borisowlexa2010-star.github.io/IndexGap/commands/engines.html) | какие индексы зелёные, жёлтые и красные и что сделать сегодня |
| [`markets`](https://borisowlexa2010-star.github.io/IndexGap/commands/markets.html) | какие поисковики и консоли нужны странам проекта |
| [`crawlers`](https://borisowlexa2010-star.github.io/IndexGap/commands/crawlers.html) | визиты ботов по индексам из Cloudflare Logpush, Ahrefs или лога |
| [`cite`](https://borisowlexa2010-star.github.io/IndexGap/commands/cite.html) | называет ли ИИ вас, рекомендует ли и цитирует ли |
| [`prompts`](https://borisowlexa2010-star.github.io/IndexGap/commands/prompts.html) | проверка набора вопросов покупателя и пакет для ручного сбора |
| [`ctr-gap`](https://borisowlexa2010-star.github.io/IndexGap/commands/ctr-gap.html) | сниппеты ниже собственной кривой CTR; спрос без страницы |
| [`plan`](https://borisowlexa2010-star.github.io/IndexGap/commands/plan.html) | разобрать семантику до того, как сгенерирована хоть одна страница |
| [`fetch`](https://borisowlexa2010-star.github.io/IndexGap/commands/fetch.html) | сборки нет — скачать живой сайт для `check` |
| [`portfolio`](https://borisowlexa2010-star.github.io/IndexGap/commands/portfolio.html) | все свои сайты за один прогон |
| [`profiles`](https://borisowlexa2010-star.github.io/IndexGap/commands/profiles.html) | что меняют профили типов контента и бизнеса |
| [`integrations`](https://borisowlexa2010-star.github.io/IndexGap/commands/integrations.html) | какие ключи заданы и где взять остальные; `setup` их сохраняет |
| [`skills`](https://borisowlexa2010-star.github.io/IndexGap/commands/skills.html) | скиллы для любого агента без клона репозитория |
| [`mcp`](https://borisowlexa2010-star.github.io/IndexGap/commands/mcp.html) | те же команды как инструменты MCP по stdio |

**Экспериментальные** — вывод и флаги ещё могут измениться:

| Команда | Что делает |
|---|---|
| [`domain-check`](https://borisowlexa2010-star.github.io/IndexGap/commands/domain-check.html) | история домена в Wayback Machine перед покупкой |
| [`analytics`](https://borisowlexa2010-star.github.io/IndexGap/commands/analytics.html) | канал GA4, сегмент Метрики и поле формы для визитов из ИИ |
| [`google-ai`](https://borisowlexa2010-star.github.io/IndexGap/commands/google-ai.html) | отчёт Search Console по генеративному ИИ: какие страницы есть в AI Overviews и AI Mode, а каких нет |
| [`listings`](https://borisowlexa2010-star.github.io/IndexGap/commands/listings.html) | короткий список каталогов, где стоит завести карточку |
| [`entity`](https://borisowlexa2010-star.github.io/IndexGap/commands/entity.html) | сходятся ли факты в Crunchbase, Wikidata, отзывах и картах |
| [`maps`](https://borisowlexa2010-star.github.io/IndexGap/commands/maps.html) | какие карточки на картах нужны рынкам, NAP, статистика карточек |
| [`timeline`](https://borisowlexa2010-star.github.io/IndexGap/commands/timeline.html) | какой контент сработал — рядом с датой публикации и правками |

## Стабильность

IndexGap следует семантическому версионированию и ничего не удаляет: команды,
флаги, профили, ключи JSON в отчётах и коды находок остаются;
экспериментальные команды могут меняться между минорными релизами.
Переименованное имя продолжает работать как тихий синоним, поэтому имена 2.x
(`notify`, `--gsc`, `--countries` и другие старые имена флагов, профиль
`product`) работают ровно как раньше, а справка и документация показывают
текущие имена. Подробности — в [STABILITY.md](STABILITY.md).

## Чего он не делает

* **Не пишет контент.** `brief` формулирует задачу и останавливается. Главная
  проверка сверяет числа на странице с вашими данными; если бы числа подставлял
  сам пакет, он проверял бы самого себя.
* **Не обещает позиций и цитирований в ИИ.** Машинная читаемость — необходимое
  условие, а попадание в ответы решается работой за пределами ваших файлов.
  `cite` даёт долю прогонов, а не «да/нет». Ни проверки позиций, ни генератора
  `llms.txt`, и Search Console он не заменяет — он ведёт туда.
* **Работает без сети.** Ничего не уходит наружу без сетевого флага (`--send`,
  `--fetch`, `--live` и подобных).
* **Ключи остаются у вас.** Немногие команды, которым нужен ключ, берут его из
  окружения или из личного хранилища на вашей машине; значения не печатаются.

```bash
indexgap integrations               # что задано (без значений) и где взять остальное
indexgap integrations setup         # ввести ключи один раз, скрыто, в ~/.config/indexgap/keys.env
indexgap integrations --connectors  # официальные MCP-серверы и какая команда читает их выгрузки
```

IndexGap не ставит и не вызывает MCP-серверы; он читает файлы, которые агент
выгрузил через них. Подробно — в разделе
[«Ключи и коннекторы»](https://borisowlexa2010-star.github.io/IndexGap/guide.ru.html#ключи-и-коннекторы).

## Ссылки

* [Полное руководство](https://borisowlexa2010-star.github.io/IndexGap/guide.ru.html)
  (исходник — [tools/guide/ru.md](tools/guide/ru.md)): каждая команда подробно,
  CI, воронка, многоязычные сайты, видимость в ИИ, калибровка.
* [Справочник проверок](https://borisowlexa2010-star.github.io/IndexGap/checks/index.html)
  — по странице на каждый код находки.
* [CHANGELOG.md](CHANGELOG.md) — что изменилось в каждом релизе.
* [LICENSE](LICENSE) — MIT.
