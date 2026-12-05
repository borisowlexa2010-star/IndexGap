# -*- coding: utf-8 -*-
"""Хранение файлов: атомарная запись, хранилище ключей, каталоги MCP — English."""

MESSAGES = {
    "{a0}: не создать временный файл рядом": "{a0}: cannot create a temporary file next to it",
    "{a0}: хранилище ключей не в UTF-8 — не трогаю его. Исправь файл или перенеси его в "
    "сторону, затем повтори":
        "{a0}: the key store is not UTF-8 text, so it is left untouched. Fix the file or move "
        "it aside, then try again",
    "{a0}: {a1} — файл ключей; сервер MCP его не читает":
        "{a0}: {a1} is a key file; the MCP server does not read it",
    "{a0}: {a1} — вне каталога проекта ({a2}). Сервер MCP читает и пишет только там; другие "
    "каталоги перечисли в {a3}":
        "{a0}: {a1} is outside the project folder ({a2}). The MCP server reads and writes "
        "only there; list other folders in {a3}",
    "сервер запущен в {a0} — домашнем каталоге или корне файловой системы, и "
    "инструменты могут читать и писать всё внутри него. Перечисли каталоги проектов "
    "в {a1} (через «{a2}») в настройках env клиента MCP":
        "the server was started in {a0}, a home directory or filesystem root, so its tools "
        "can read and write everything under it. List your project folders in {a1} "
        "(separated by \"{a2}\") in the MCP client's env settings",
}
