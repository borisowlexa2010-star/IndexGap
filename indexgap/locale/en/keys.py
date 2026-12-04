# -*- coding: utf-8 -*-
"""keys — хранилище ключей и команды integrations setup/set/unset/where, English."""

MESSAGES = {
    # ── keys.py ───────────────────────────────────────────────────────────────
    "! {a0} доступен группе или всем на этой машине. Ключи должны читаться только тобой: chmod 600 {a0}":
        "! {a0} is readable by the group or by everyone on this machine. Keys must be "
        "readable by you alone: chmod 600 {a0}",
    "{a0}: имя переменной — латиница, цифры и _, не с цифры (например OPENAI_API_KEY)":
        "{a0}: a variable name is Latin letters, digits and _, not starting with a digit "
        "(OPENAI_API_KEY, say)",
    "{a0}: пустое значение — нечего сохранять": "{a0}: the value is empty — nothing to save",
    "{a0}: значение в несколько строк — ключ так не выглядит; проверь, что скопирован один ключ":
        "{a0}: the value spans several lines — a key does not look like that; check that "
        "you copied one key",
    "Хранилище ключей {a0} лежит внутри рабочей копии git ({a1}): один `git add .` — и ключи уедут в репозиторий.\n    Задай XDG_CONFIG_HOME вне репозитория или добавь --force, если файл точно в .gitignore.":
        "The key store {a0} lies inside a git working tree ({a1}): one `git add .` and the "
        "keys end up in the repository.\n    Point XDG_CONFIG_HOME outside the repository, "
        "or add --force if the file is surely in .gitignore.",

    # ── integrations: группы, цена, источники ────────────────────────────────
    "измерить ответы ИИ": "measure AI answers",
    "ускорить индексацию": "index faster",
    "логи и CDN": "logs and CDN",
    "рынки": "markets",
    "бесплатно": "free",
    "есть бесплатный лимит, сверх него платно": "free tier, paid above it",
    "платно: оплата за запросы": "paid: billed per request",
    "цена не указана — см. страницу сервиса": "price not listed — see the service's page",
    "окружение": "environment",
    "файл проекта": "project file",
    "хранилище ключей": "key store",
    "не задана": "not set",
    "задана: {a0} ({a1})": "set: {a0} ({a1})",

    # ── cli: integrations list/set/unset/where/setup ──────────────────────────
    "Хранилище ключей: {a0}. Ввести ключи по шагам: indexgap integrations setup; откуда какой ключ: indexgap integrations where.":
        "Key store: {a0}. Enter keys step by step: indexgap integrations setup; where each "
        "key comes from: indexgap integrations where.",
    "{a0} (ввод скрыт): ": "{a0} (input hidden): ",
    "Какой ключ сохранить? indexgap integrations set OPENAI_API_KEY < файл_с_ключом":
        "Which key to save? indexgap integrations set OPENAI_API_KEY < file_with_the_key",
    "{a0}: на вход ничего не пришло. Ключ читается из stdin: printf %s \"$KEY\" | indexgap integrations set {a0}":
        "{a0}: nothing came in. The key is read from stdin: printf %s \"$KEY\" | indexgap "
        "integrations set {a0}",
    "Сохранено: {a0} → {a1} (значение не печатается).":
        "Saved: {a0} → {a1} (the value is not printed).",
    "  Учти: {a0} задана и в {a1} — она сильнее хранилища.":
        "  Note: {a0} is also set in the {a1}, and that wins over the store.",
    "  {a0} пакету пока не известна: её не читает ни одна интеграция.":
        "  {a0} is not known to the package yet: no integration reads it.",
    "{a0}: этой интеграции ключ не нужен": "{a0}: this integration needs no key",
    "Какой ключ убрать? indexgap integrations unset OPENAI_API_KEY":
        "Which key to remove? indexgap integrations unset OPENAI_API_KEY",
    "Убрано из хранилища: {a0} ({a1}).": "Removed from the store: {a0} ({a1}).",
    "В хранилище {a0} не было: {a1}.": "{a0} was not in the store: {a1}.",
    "  {a0} всё ещё задана в {a1}.": "  {a0} is still set in the {a1}.",
    "Откуда берутся ключи: окружение → файл проекта → хранилище ключей. Значения не печатаются.\n":
        "Where keys come from: environment → project file → key store. Values are never "
        "printed.\n",
    "  хранилище ключей: {a0}": "  key store: {a0}",
    " (ещё не создано)": " (not created yet)",
    "    ! читается не только тобой: chmod 600 {a0}":
        "    ! readable by others, not only you: chmod 600 {a0}",
    "  файл проекта: {a0}": "  project file: {a0}",
    " (файла нет)": " (the file does not exist)",
    "  файл проекта: не подключён (\"env_file\" в indexgap.json или --env-file)":
        "  project file: not enabled (\"env_file\" in indexgap.json or --env-file)",
    "setup спрашивает ключи в терминале. Для скриптов и CI: indexgap integrations set NAME < файл, либо переменные окружения из секретов CI.":
        "setup asks for keys in a terminal. For scripts and CI: indexgap integrations set "
        "NAME < file, or environment variables from CI secrets.",
    "Настройка ключей. Сохраняются в {a0} (права 600, только для тебя). Ввод скрыт; Enter — пропустить.":
        "Key setup. Keys are saved to {a0} (mode 600, for you alone). Input is hidden; "
        "Enter skips.",
    "После ввода ключ проверяется одним бесплатным запросом, где такой есть.":
        "After you enter a key it is checked with one free request where one exists.",
    "Ключи не проверяются: сеть — только с --send (indexgap integrations setup --send).":
        "Keys are not checked: the network is used only with --send "
        "(indexgap integrations setup --send).",
    "    цена: {a0}": "    price: {a0}",
    "    где взять ключ: {a0}": "    where to get a key: {a0}",
    "    {a0} уже задана ({a1}); Enter — оставить как есть":
        "    {a0} is already set ({a1}); Enter keeps it",
    "    сохранено (значение не печатается)": "    saved (the value is not printed)",
    "    учти: {a0} из {a1} сильнее хранилища":
        "    note: {a0} from the {a1} wins over the store",
    "\nОстановлено. Уже сохранённые ключи остаются.":
        "\nStopped. Keys already saved stay saved.",
    "\nСохранено ключей: {a0}. Проверить все: indexgap integrations --send; откуда какой: indexgap integrations where.":
        "\nKeys saved: {a0}. Check them all: indexgap integrations --send; where each comes "
        "from: indexgap integrations where.",
    "--env-file {a0}: такого файла нет": "--env-file {a0}: no such file",
    "Нет ключа IndexNow: передай --key, запиши его в indexgap.json (`indexgap indexnow setup`) или сохрани один раз — `indexgap integrations set {a0}` (или переменная окружения {a0}).":
        "No IndexNow key: pass --key, record it in indexgap.json (`indexgap indexnow setup`) "
        "or save it once — `indexgap integrations set {a0}` (or the {a0} environment variable).",

    # ── cli: справка флагов ───────────────────────────────────────────────────
    "подключить файл ключей проекта (.env): ключи из него берутся, если в окружении их нет. Без флага — только \"env_file\" из indexgap.json":
        "load the project key file (.env): its keys are used when the environment does not "
        "set them. Without the flag only \"env_file\" from indexgap.json does this",
    "list — список (по умолчанию); setup — ввести ключи по шагам; set NAME — сохранить ключ из stdin; unset NAME — убрать; where — откуда берётся каждый ключ":
        "list — the list (default); setup — enter keys step by step; set NAME — save a key "
        "from stdin; unset NAME — remove it; where — where each key comes from",
    "для set и unset: переменная (OPENAI_API_KEY) или интеграция (openai)":
        "for set and unset: a variable (OPENAI_API_KEY) or an integration (openai)",
    "проверить каждый заданный ключ одним бесплатным запросом; где бесплатного нет — пропустить. Ходит в сеть. С set и setup — проверить сохранённый ключ":
        "check each configured key with one free request; skip where there is no free one. "
        "Uses the network. With set and setup, checks the saved key",
    "для setup: только одна группа — ai (ответы ИИ), index (индексация), cdn (логи и CDN), markets (рынки)":
        "for setup: one group only — ai (AI answers), index (indexing), cdn (logs and CDN), "
        "markets",
    "писать хранилище ключей, даже если его путь внутри рабочей копии git":
        "write the key store even if its path is inside a git working tree",
}
