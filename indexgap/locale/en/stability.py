# -*- coding: utf-8 -*-
"""stability — English. Command stability labels, deprecation warnings and removals."""

MESSAGES = {
    "[экспериментальная]": "[experimental]",
    "[устарела, будет удалена]": "[deprecated, will be removed]",
    "indexgap: предупреждение: {a0} (скрыть: {a1}=1)": "indexgap: warning: {a0} (hide: {a1}=1)",
    "флаг `{a1}` устарел и будет удалён в {a0}. Используй `{a2}` — то же самое под именем, "
    "которое значит одно и то же во всех командах.":
        "the `{a1}` flag is deprecated and will be removed in {a0}. Use `{a2}` — the same "
        "thing under a name that means one thing in every command.",
    "`{a0}` удалён в {a1}: используй `{a2}`": "`{a0}` was removed in {a1}: use `{a2}`",
    "`{a0}` удалён в {a1}: он ничего не делал — просто убери его":
        "`{a0}` was removed in {a1}: it had no effect — just drop it",
    "профиль `{a0}` удалён в {a1}: используй `{a2}` (те же пороги плюс проверка типов "
    "страниц; для сайта мобильного приложения — `app`)":
        "the `{a0}` profile was removed in {a1}: use `{a2}` (the same thresholds plus the "
        "page-type check; for a mobile app's site, `app`)",
    "Экспериментальная команда: вывод и флаги могут измениться в минорном выпуске. ":
        "Experimental command: output and flags may change in a minor release. ",
}
