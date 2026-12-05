# -*- coding: utf-8 -*-
"""Письменности (2.4): знаки направления письма, валюты-риалы, даты по хиджре, slug."""

MESSAGES = {
    "адрес страницы": "page address",
    "невидимые знаки направления письма ({a0}) в: {a1} — в выдаче и при копировании они ломают сниппет и адрес":
        "invisible bidirectional control characters ({a0}) in: {a1} — they break the snippet "
        "in search results and the address when copied",
    "В title, description или адресе стоят невидимые знаки направления письма: они ломают сниппет и копирование адреса.":
        "The title, description or address contains invisible bidirectional control characters: "
        "they break the snippet and copying the address.",
    "Убери знаки U+200E/U+200F, U+202A–U+202E и U+2066–U+2069 из шаблона title, description и slug: направление письма задаёт dir на странице, а не знаки внутри строки.":
        "Remove U+200E/U+200F, U+202A–U+202E and U+2066–U+2069 from the title, description and "
        "slug templates: the writing direction is set by dir on the page, not by marks inside "
        "the string.",
}
