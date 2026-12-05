# indexgap

[![tests](https://img.shields.io/github/actions/workflow/status/borisowlexa2010-star/IndexGap/tests.yml?branch=main&label=tests)](https://github.com/borisowlexa2010-star/IndexGap/actions/workflows/tests.yml)
[![pypi](https://img.shields.io/pypi/v/indexgap)](https://pypi.org/project/indexgap/)
[![python](https://img.shields.io/pypi/pyversions/indexgap)](https://pypi.org/project/indexgap/)
[![dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)](https://github.com/borisowlexa2010-star/IndexGap/blob/main/pyproject.toml)
[![license](https://img.shields.io/badge/license-MIT-green)](https://github.com/borisowlexa2010-star/IndexGap/blob/main/LICENSE)

> [English README](README.md) · [Полное руководство](https://borisowlexa2010-star.github.io/IndexGap/guide.ru.html) · [Команды](https://borisowlexa2010-star.github.io/IndexGap/commands/index.html) · [Проверки](https://borisowlexa2010-star.github.io/IndexGap/checks/index.html)

Контроль качества programmatic-конвейера: сотни однотипных страниц из данных,
которые должны попасть в индекс и привести трафик.

Отвечает на вопрос, ради которого всё и затевается: **конвейер отработал,
страницы лежат, а трафика нет — почему.**

Только стандартная библиотека Python 3.9+. Ни зависимостей, ни API-ключей,
ни платных подписок. Ничего не отправляется наружу без явного флага.

---

## Зачем

Инструментов, проверяющих одну страницу, много. Конвейер ломается иначе —
системно и незаметно:

* страница есть в sitemap, но на неё не ведёт ни одна внутренняя ссылка,
  и краулер до неё не доходит;
* триста страниц отличаются пятью словами, и поисковик оставляет в индексе одну;
* агент написал «12 лет на рынке» и «3500 заказов» — цифр нет ни в одной строке
  данных, но выглядит убедительно;
* `lastmod` у всех страниц равен дате сборки, поэтому ничего не значит;
* два ключа с одним смыслом дали две конкурирующие страницы;
* половина страниц глубже четырёх кликов от главной.

Глазами это не поймать: каждая страница по отдельности выглядит нормально.

## Установка

```bash
pipx install indexgap
```

`pipx` держит инструмент в отдельном окружении и всё равно кладёт `indexgap`
в PATH (если pipx нет: `python3 -m pip install --user pipx`). `uvx indexgap …`
запускает без установки. Ветка `main`: `git clone` репозитория и
`pipx install -e .` в нём. На Windows, если `python3` открывает магазин
приложений, используйте `py -3`.

## Посмотреть за минуту

В репозитории лежит демо из десяти страниц, в каждую подложена одна типичная
поломка:

```bash
git clone https://github.com/borisowlexa2010-star/IndexGap && cd IndexGap/examples/demo-site
indexgap check . --site https://demo.example \
  --dataset cities.csv --sitemap sitemap.xml --robots robots.txt
```

Он найдёт цену, которой нет в данных (`$1,900` при `$1,600` в строке), две
страницы, совпадающие на 89%, страницу, на которую не ведёт ни одна ссылка,
страницу под `noindex`, тонкую страницу, ИИ-краулер, закрытый в robots.txt, —
и воронку: 10 сгенерировано, 9 индексируемых, 7 в sitemap.

## С чего начать

Три команды, в таком порядке:

```bash
cd ~/projects/my-site
indexgap init     # один раз: где страницы, адрес сайта, тип контента, датасет
indexgap          # где проект сейчас и что запускать дальше — без сети, ничего не пишет
indexgap check    # ежедневная проверка, без путей и флагов
```

`init` читает проект и записывает в `indexgap.json` то, чем он отличается от
других. Он кладёт скиллы в `.claude/skills/`, чтобы агент подхватил их сам, и
дописывает рабочие файлы в `.gitignore`. Между проектами ничего не
переносится. **Особенно ключ IndexNow:** он привязан к домену файлом в корне
сайта, чужой даёт 403; новый выдаёт `indexgap init --key`.

`indexgap` без команды (то же, что `indexgap status`) показывает, что нашёл:
сводку `check` в одну строку, у каких шагов уже есть данные — `sitemap.xml`
сборки, выгрузки консолей рядом с конфигом, рынки, подключённые ключи — и до
трёх следующих команд. Идите по его подсказкам; остальное скажет `--help`
команды и её [страница в документации](https://borisowlexa2010-star.github.io/IndexGap/commands/index.html).

Значения по умолчанию берутся из проекта, так что флаги нужны редко:
`--sitemap` — это `sitemap.xml` сборки, `--brand` — `"brand"` из
`indexgap.json` или `brand.json` рядом с ним.

Сборки нет? `indexgap fetch https://example.com --out-dir ./live` скачает
страницы из sitemap, и `check ./live` прочитает их как сборку.

Вывод по умолчанию на английском, по-русски — с `--lang ru` (или
`INDEXGAP_LANG=ru`, или по локали системы): HTML-отчёт, каждая находка,
`--help` и скиллы.

**Не каталог?** Выбери тип бизнеса: `indexgap check --profile saas` (а также
`ecommerce`, `local`, `media`, `marketplace`, `app`, `devtools`, `ymyl`) раскладывает
страницы по типам и называет те, что такому бизнесу нужны, а их нет: цены, сравнения,
интеграции, документация и другие. Другие источники трафика (Discover, Shopping,
магазины приложений, форумы) — на странице
[откуда ещё приходит трафик](https://borisowlexa2010-star.github.io/IndexGap/guide-traffic-gaps.html).

## Команды

`indexgap --help` показывает их теми же группами. Имя ведёт на страницу команды.

**Каждый день**

| Команда | Что делает |
|---|---|
| [`status`](https://borisowlexa2010-star.github.io/IndexGap/commands/status.html) | где проект и что запускать дальше; то же, что просто `indexgap` |
| [`init`](https://borisowlexa2010-star.github.io/IndexGap/commands/init.html) | установка в проект: скиллы для агента и конфиг |
| [`check`](https://borisowlexa2010-star.github.io/IndexGap/commands/check.html) | все локальные проверки — текст, структура, машинная читаемость — и отчёт |
| [`diff`](https://borisowlexa2010-star.github.io/IndexGap/commands/diff.html) | две сборки перед деплоем: что сломает новая |
| [`brief`](https://borisowlexa2010-star.github.io/IndexGap/commands/brief.html) | находки как наряды на починку в `indexgap-briefs/` |
| [`sitemap`](https://borisowlexa2010-star.github.io/IndexGap/commands/sitemap.html) | sitemap с шардированием и честным `lastmod` |
| [`notify`](https://borisowlexa2010-star.github.io/IndexGap/commands/notify.html) | сообщить IndexNow, что действительно изменилось |
| [`indexnow`](https://borisowlexa2010-star.github.io/IndexGap/commands/indexnow.html) | ключи и отправка IndexNow для проекта или всего портфеля |

**Индексация**

| Команда | Что делает |
|---|---|
| [`doctor`](https://borisowlexa2010-star.github.io/IndexGap/commands/doctor.html) | воронка: сгенерировано → sitemap → индекс каждого поисковика, ИИ-боты в логах |
| [`engines`](https://borisowlexa2010-star.github.io/IndexGap/commands/engines.html) | какие индексы зелёные, жёлтые и красные и что сделать сегодня; `--map` — карта рынков |
| [`markets`](https://borisowlexa2010-star.github.io/IndexGap/commands/markets.html) | какие поисковики и консоли нужны странам проекта |
| [`bing`](https://borisowlexa2010-star.github.io/IndexGap/commands/bing.html) | Bing Webmaster API: запросы, страницы и ошибки обхода в CSV |
| [`crawlers`](https://borisowlexa2010-star.github.io/IndexGap/commands/crawlers.html) | визиты ботов по индексам из Cloudflare Logpush, Ahrefs или лога |
| [`ctr-gap`](https://borisowlexa2010-star.github.io/IndexGap/commands/ctr-gap.html) | сниппеты ниже собственной кривой CTR → `ctr_targets.csv`; `--positions` — выгрузка трекера позиций |
| [`timeline`](https://borisowlexa2010-star.github.io/IndexGap/commands/timeline.html) | какой контент сработал — рядом с датой публикации и правками |
| [`maps`](https://borisowlexa2010-star.github.io/IndexGap/commands/maps.html) | какие карточки на картах нужны рынкам, NAP, выгрузка Business Profile; `--stats` — выгрузки Яндекс Бизнеса, Apple Business Connect и 2ГИС |

**Видимость в ИИ**

| Команда | Что делает |
|---|---|
| [`cite`](https://borisowlexa2010-star.github.io/IndexGap/commands/cite.html) | называет ли ИИ вас, рекомендует ли и цитирует ли — по вставленным ответам или API с `--send` |
| [`prompts`](https://borisowlexa2010-star.github.io/IndexGap/commands/prompts.html) | проверка набора промптов покупателя и пакет для ручного сбора |
| [`analytics`](https://borisowlexa2010-star.github.io/IndexGap/commands/analytics.html) | канал GA4, сегмент Метрики и поле формы для визитов из ИИ |
| [`entity`](https://borisowlexa2010-star.github.io/IndexGap/commands/entity.html) | сходятся ли факты в Crunchbase, Wikidata, отзывах и картах; `--common-crawl` |
| [`listings`](https://borisowlexa2010-star.github.io/IndexGap/commands/listings.html) | короткий список каталогов, где стоит завести карточку |

**Настройка**

| Команда | Что делает |
|---|---|
| [`integrations`](https://borisowlexa2010-star.github.io/IndexGap/commands/integrations.html) | какие ключи заданы и где взять остальные; `setup` их сохраняет |
| [`skills`](https://borisowlexa2010-star.github.io/IndexGap/commands/skills.html) | скиллы для любого агента без клона репозитория |
| [`mcp`](https://borisowlexa2010-star.github.io/IndexGap/commands/mcp.html) | те же команды как инструменты MCP по stdio |
| [`profiles`](https://borisowlexa2010-star.github.io/IndexGap/commands/profiles.html) | что меняют профили типов контента |

**Разовые**

| Команда | Что делает |
|---|---|
| [`plan`](https://borisowlexa2010-star.github.io/IndexGap/commands/plan.html) | разобрать семантику до того, как сгенерирована хоть одна страница; `--positions` — выгрузка трекера позиций |
| [`fetch`](https://borisowlexa2010-star.github.io/IndexGap/commands/fetch.html) | сборки нет — скачать живой сайт для `check` |
| [`portfolio`](https://borisowlexa2010-star.github.io/IndexGap/commands/portfolio.html) | все свои сайты за один прогон |
| [`domain-check`](https://borisowlexa2010-star.github.io/IndexGap/commands/domain-check.html) | история домена в Wayback Machine перед покупкой |

## В CI

Базовая линия позволяет включить `--strict` на сайте со старыми находками:
сборка падает только на новых.

```bash
indexgap check --out indexgap-baseline.json      # один раз; закоммитить файл
indexgap check --baseline indexgap-baseline.json --strict
```

В GitHub это один шаг: сводка появляется на странице прогона, HTML-отчёт
сохраняется артефактом. С `old-root` тот же шаг запускает и `diff` против
предыдущей сборки.

```yaml
- run: npm run build
- uses: borisowlexa2010-star/IndexGap@v2.1.0
  with:
    root: out
    site: https://example.com
    baseline: indexgap-baseline.json   # необязательно
```

Как хук [pre-commit](https://pre-commit.com):

```yaml
- repo: https://github.com/borisowlexa2010-star/IndexGap
  rev: v2.1.0
  hooks:
    - id: indexgap-check
      args: [public, --site, https://example.com]
```

Коды выхода: `0` — прогон завершён; `1` — `--strict` и есть критичные
находки; `2` — неверный ввод; `130` — прервано. Принятые находки, шаг `diff`,
риск по шаблонам и схема JSON — в разделе
[«В CI»](https://borisowlexa2010-star.github.io/IndexGap/guide.ru.html#в-ci) руководства.

## Ключи и коннекторы

Почти всё работает без ключей. Исключения — `cite --send` к API ИИ, Brave
Search, API Яндекс Вебмастера и Bing Webmaster, Baidu link push, Cloudflare,
IndexNow — берут ключи из окружения.

```bash
indexgap integrations               # что задано (без значений) и где взять остальное
indexgap integrations setup         # ввести ключи один раз, скрыто, в ~/.config/indexgap/keys.env
indexgap integrations --connectors  # официальные MCP-серверы и какая команда читает их выгрузки
```

IndexGap не ставит и не вызывает MCP-серверы; он читает файлы, которые агент
выгрузил через них (Ahrefs `gsc-pages` → `ctr-gap`, Logpush → `crawlers`,
выгрузка ключей → `plan`). В CI ключи кладутся в секреты репозитория.
Подробно — в разделе
[«Про ИИ-поиск — честно»](https://borisowlexa2010-star.github.io/IndexGap/guide.ru.html#про-ии-поиск--честно).

## Скиллы, MCP и плагин

```bash
uvx indexgap skills install --global            # Claude Code: ~/.claude/skills/
uvx indexgap skills install --project . --agent codex,cursor,gemini
claude mcp add --scope user indexgap -- uvx indexgap mcp
```

`SKILL.md` в корне — обзор для агента (`SKILL.en.md` — по-английски);
в `indexgap/skills/` семь скиллов стадий, которые `indexgap init` копирует в
проект. Как плагин Claude Code:
`/plugin marketplace add borisowlexa2010-star/IndexGap`, затем
`/plugin install indexgap@indexgap`. Другие агенты, ZIP для claude.ai и
настройки MCP для Desktop, Cursor и VS Code — в разделе
[«Скиллы и MCP без клона»](https://borisowlexa2010-star.github.io/IndexGap/guide.ru.html#скиллы-и-mcp-без-клона).

## Чего он не обещает

Он не обещает цитирования в ИИ-поиске и говорит это в выводе. Машинная
читаемость — необходимое условие и работа этого инструмента; цитирование
решается работой за пределами ваших файлов. `cite` меряет долю прогонов, а не
«да/нет», и не пишет «ChatGPT вас цитирует», если мерил API. Ни генератора
`llms.txt`, ни переписывания текста, ни проверки позиций. И он не заменяет
Search Console, а ведёт туда. Если они расходятся — права Search Console.

## Дальше

[Руководство](https://borisowlexa2010-star.github.io/IndexGap/guide.ru.html) —
полная версия этого README, без сокращений:

* [проверки](https://borisowlexa2010-star.github.io/IndexGap/guide.ru.html#что-именно-проверяется) и [от находок к нарядам](https://borisowlexa2010-star.github.io/IndexGap/guide.ru.html#от-находок-к-нарядам);
* [воронка](https://borisowlexa2010-star.github.io/IndexGap/guide.ru.html#воронка), [поисковиков больше одного](https://borisowlexa2010-star.github.io/IndexGap/guide.ru.html#поисковиков-больше-одного), [рынки](https://borisowlexa2010-star.github.io/IndexGap/guide.ru.html#рынки-какие-консоли-обязательны);
* [портфель](https://borisowlexa2010-star.github.io/IndexGap/guide.ru.html#портфель-несколько-сайтов-за-один-прогон), [timeline](https://borisowlexa2010-star.github.io/IndexGap/guide.ru.html#timeline-что-сработало--рядом-с-публикацией-и-правками), [профили типов контента](https://borisowlexa2010-star.github.io/IndexGap/guide.ru.html#профили-типов-контента);
* [ИИ-поиск честно](https://borisowlexa2010-star.github.io/IndexGap/guide.ru.html#про-ии-поиск--честно) — cite, prompts, entity, карты, логи, Китай;
* [настройка под свою нишу](https://borisowlexa2010-star.github.io/IndexGap/guide.ru.html#настройка-под-свою-нишу), [служебные файлы](https://borisowlexa2010-star.github.io/IndexGap/guide.ru.html#служебные-файлы);
* [калибровка на живых сайтах](https://borisowlexa2010-star.github.io/IndexGap/guide.ru.html#откалибровано-на-живых-сайтах-а-не-на-фикстурах) и [тесты](https://borisowlexa2010-star.github.io/IndexGap/guide.ru.html#тесты).

У каждой находки своя страница в
[каталоге проверок](https://borisowlexa2010-star.github.io/IndexGap/checks/index.html),
а [CHANGELOG.md](CHANGELOG.md) перечисляет изменения каждого релиза.

```bash
python3 -m unittest discover -s tests     # набор тестов
```

---

MIT.
