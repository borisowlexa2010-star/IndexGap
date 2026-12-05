# -*- coding: utf-8 -*-
"""
Команды indexgap как библиотечные функции. / Commands as library functions.

Здесь живёт логика команд: функция `run(...)` каждого модуля принимает
обычные аргументы Python (имена — как у флагов командной строки:
`--no-aeo` → `no_aeo`) и ВОЗВРАЩАЕТ словарь — те же данные, что команда
пишет в JSON. Функции ничего не печатают, не вызывают sys.exit и не читают
sys.argv; строки хода работы уходят в приёмник `indexgap.messages` (по
умолчанию — никуда). В сеть они ходят только по явному аргументу — по тем же
правилам, что флаги (`live=True`, `probe_bots=True`, `online=True` …), а
пишет во внешний сервис только `send=True`.

    check     — indexgap check
    brief     — indexgap brief
    doctor    — indexgap doctor
    plan      — indexgap plan
    sitemap   — indexgap sitemap
    indexnow  — indexgap indexnow
    markets   — indexgap markets
    engines   — indexgap engines
    diff      — indexgap diff                      (с 3.1)
    ctr_gap   — indexgap ctr-gap
    cite      — indexgap cite
    crawlers  — indexgap crawlers
    portfolio — indexgap portfolio
    status    — indexgap status (и indexgap без команды)
    prompts   — indexgap prompts
    fetch     — indexgap fetch

Командная строка (`indexgap.cli`) — тонкий слой над ними: разбор
аргументов, вызов функции, отрисовка текста, HTML и JSON и код возврата.
Стабильный интерфейс для своего кода — `indexgap.api`; модули этого пакета
внутренние, их сигнатуры меняются вместе с командами.

Модули не импортируются здесь заранее: `import indexgap.commands` дёшев.
"""
