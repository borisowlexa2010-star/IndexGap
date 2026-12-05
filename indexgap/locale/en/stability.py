# -*- coding: utf-8 -*-
"""stability — English. Command stability labels and deprecation warnings."""

MESSAGES = {
    "[экспериментальная]": "[experimental]",
    "[устарела, будет удалена]": "[deprecated, will be removed]",
    "indexgap: предупреждение: {a0} (скрыть: {a1}=1)": "indexgap: warning: {a0} (hide: {a1}=1)",
    "флаг `{a1}` устарел и будет удалён в {a0}. Используй `{a2}` — то же самое под именем, "
    "которое значит одно и то же во всех командах.":
        "the `{a1}` flag is deprecated and will be removed in {a0}. Use `{a2}` — the same "
        "thing under a name that means one thing in every command.",
    "Экспериментальная команда: вывод и флаги могут измениться в минорном выпуске. ":
        "Experimental command: output and flags may change in a minor release. ",
}
