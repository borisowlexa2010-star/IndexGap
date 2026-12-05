# -*- coding: utf-8 -*-
"""stability — English. Command stability labels and deprecation warnings."""

MESSAGES = {
    "[экспериментальная]": "[experimental]",
    "[устарела, удаляется в 3.0]": "[deprecated, removed in 3.0]",
    "indexgap: предупреждение: {a0} (скрыть: {a1}=1)": "indexgap: warning: {a0} (hide: {a1}=1)",
    "команда `notify` устарела и будет удалена в {a0}. Используй "
    "`indexgap indexnow push --source manifest` (каталог страниц — "
    "сразу после push) — те же флаги и тот же вывод.":
        "the `notify` command is deprecated and will be removed in {a0}. Use "
        "`indexgap indexnow push --source manifest` (the pages directory goes right after "
        "push) — same flags, same output.",
    "флаг `--gsc ФАЙЛ` устарел и будет удалён в {a0}. Используй `--indexed google=ФАЙЛ`.":
        "the `--gsc FILE` flag is deprecated and will be removed in {a0}. Use "
        "`--indexed google=FILE`.",
    "флаг `integrations --no-check` устарел и будет удалён в {a0}. Он ничего не делает: "
    "без --send ключи и так не проверяются — просто убери его.":
        "the `integrations --no-check` flag is deprecated and will be removed in {a0}. It does "
        "nothing: without --send keys are not checked anyway — just drop it.",
    "профиль `product` устарел и будет удалён в {a0}. Используй `saas` — те же пороги плюс "
    "проверка типов страниц; для сайта мобильного приложения — `app`.":
        "the `product` profile is deprecated and will be removed in {a0}. Use `saas` — the same "
        "thresholds plus the page-type check; for a mobile app's site, `app`.",
    "флаг `engines --map` устарел и будет удалён в {a0}. Используй `indexgap markets` — та "
    "же карта рынков.":
        "the `engines --map` flag is deprecated and will be removed in {a0}. Use "
        "`indexgap markets` — the same market map.",
    "флаг `{a1}` устарел и будет удалён в {a0}. Используй `{a2}` — то же самое под именем, "
    "которое значит одно и то же во всех командах.":
        "the `{a1}` flag is deprecated and will be removed in {a0}. Use `{a2}` — the same "
        "thing under a name that means one thing in every command.",
    "      устарел: будет удалён в {a0}; вместо него — saas, для сайта мобильного "
    "приложения — app":
        "      deprecated: removed in {a0}; use saas instead, or app for a mobile app's site",
    "Экспериментальная команда: вывод и флаги могут измениться в минорном выпуске. ":
        "Experimental command: output and flags may change in a minor release. ",
}
