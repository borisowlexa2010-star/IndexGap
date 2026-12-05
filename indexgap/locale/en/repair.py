# -*- coding: utf-8 -*-
"""repair — наряды на починку, English.

Императив здесь важнее гладкости: это задание, которое человек или агент
берёт в работу. «Consider revising» — не задание.
"""

MESSAGES = {
    # Описание и починка каждого кода — в locale/en/findings.py (реестр находок).

    # ── наряд: собранный файл, проверка, группы ───────────────────────────────
    "Это собранный файл: правка в нём пропадёт при следующей сборке. Чини источник — шаблон, строку данных или генератор — и пересобери. Путь показывает, какой шаблон и какая строка дали эту страницу.":
        "This is a built file: an edit in it is lost on the next build. Fix the source — the template, the data row or the generator — and rebuild. The path shows which template and which row produced this page.",
    "Проверить результат (после пересборки, если страницы собираются):":
        "Check the result (after rebuilding, if the pages are built):",
    "страница не сопоставлена со строкой датасета — её числа НЕ проверялись. Если это страница строки, назови строку: `keyword:` во фронтматтере или <meta name=\"keyword\"> в шаблоне":
        "the page is not matched to a dataset row — its numbers were NOT checked. If it is a row's page, name the row: `keyword:` in the front matter or <meta name=\"keyword\"> in the template",
    "Что делать: страницы на разных языках совпадают текстом — перевод не сделан. Переведи каждую версию. Canonical на одну из них выбросит языковую версию из поиска.":
        "What to do: pages in different languages share their text — the translation was not done. Translate each version. A canonical to one of them would drop a language version from search.",
    "Что делать: страницы собраны из разных строк датасета — дублирует их шаблон, а не интент. Чини шаблон: больше данных своей строки, разделы, которые зависят от данных. Склеивать их canonical'ом нельзя — пропадут настоящие страницы.":
        "What to do: the pages are built from different dataset rows — the template duplicates them, not the intent. Fix the template: more of each row's own data, sections that depend on the data. Never merge them with a canonical — real pages would disappear.",
    "Что делать: выбери одну страницу как основную и разведи остальные по разным интентам — у каждой должен быть свой вопрос, на который она отвечает. Если развести нечем — это один интент: убери лишнюю строку из датасета (её покажет `indexgap plan`) или поставь с остальных страниц canonical на основную.":
        "What to do: choose one page as the main one and move the rest to different intents — each needs its own question to answer. If there is nothing to separate them with, it is one intent: remove the extra row from the dataset (`indexgap plan` shows it) or point the others' canonical at the main page.",
    "Обычные ссылки на соседние страницы и хабы оставь: ссылка не делает страницы разными, но и не вредит им.":
        "Keep the ordinary links to neighbouring pages and hubs: a link does not make pages different, but it does not hurt them either.",
    "Страницы группы (наибольшее совпадение с другой страницей группы):":
        "Pages of the group (the highest similarity to another page of the group):",

    # ── тело наряда ───────────────────────────────────────────────────────────
    "Починка шаблона": "Fixing the template",
    "Починка на уровне сайта": "Fixing the site as a whole",
    "Группа почти-дублей №{a0}": "Near-duplicate group no. {a0}",
    "Починка страницы": "Fixing one page",
    "Что делать:": "What to do:",
    "Эти находки срабатывают почти на всех страницах. Это свойство шаблона, а не список страниц: правится один раз в шаблоне и исчезает везде.":
        "These findings fire on nearly every page. That is a property of the "
        "template, not a list of pages: fix it once in the template and it "
        "disappears everywhere.",
    "Свойства сайта, а не отдельных страниц: robots.txt, разметка, связи языковых версий.":
        "Properties of the site rather than of any one page: robots.txt, markup, "
        "the links between language versions.",
    "{a0} страниц почти совпадают друг с другом. Поисковик оставит в индексе одну.":
        "{a0} pages nearly coincide with one another. A search engine will keep "
        "one of them in the index.",
    "Файл: `{a0}`": "File: `{a0}`",
    "Адрес: {a0}": "Address: {a0}",
    "Что не так:": "What is wrong:",
    "Данные строки датасета — единственный источник чисел для этой страницы:":
        "The dataset row — the only source of numbers for this page:",
    "Чему страница должна удовлетворять после починки:":
        "What the page has to satisfy once fixed:",
    "профиль: {a0}": "profile: {a0}",
    "объём основного текста: не меньше {a0} слов":
        "body text: at least {a0} words",
    "title {a0}–{a1} знаков ширины, description {a2}–{a3}":
        "title {a0}–{a1} display columns, description {a2}–{a3}",
    "похожесть с соседними страницами ниже {a0:.2f}":
        "similarity to neighbouring pages below {a0:.2f}",
    "ни одного числа, которого нет в строке датасета":
        "not a single number that is absent from the dataset row",
    "Ничего не выдумывать. Если данных нет, раздел не пишем.":
        "Invent nothing. If the data is not there, the section is not written.",
    "не указан каталог для нарядов": "no directory given for the briefs",

    # ── вывод команды ─────────────────────────────────────────────────────────
    "наряды на починку: находки проверки — заданиями рядом со страницами":
        "repair briefs: the check's findings as work orders beside the pages",
    "куда класть наряды": "where to put the briefs",
    "сколько нарядов на страницы выписать: сначала самые тяжёлые. 0 — все":
        "how many page briefs to write: the heaviest first. 0 means all of them",
    "семантика (CSV или XLSX): её строки попадают в наряд как единственный источник чисел":
        "the keyword set (CSV or XLSX): its rows go into the brief as the only "
        "source of numbers",
    "действительно создать файлы; без него — пробный прогон":
        "actually create the files; without it this is a dry run",
    "\nНарядов: {a0}": "\nBriefs: {a0}",
    "  шаблон — 1 наряд вместо находок почти на всех страницах":
        "  the template — 1 brief instead of findings on nearly every page",
    "  сайт целиком — 1 наряд: robots.txt, разметка, языковые версии":
        "  the site as a whole — 1 brief: robots.txt, markup, language versions",
    "  групп почти-дублей — {a0}: чинятся группой, поштучно нельзя":
        "  near-duplicate groups — {a0}: fixed as a group, never one at a time",
    "  страниц — {a0}": "  pages — {a0}",
    " (запишем {a0} самых тяжёлых)": " (writing the {a0} heaviest)",
    "\nЧинить нечего: ни одной находки, на которую выписывается наряд.":
        "\nNothing to fix: not one finding that a brief is written for.",
    "\nЭто пробный прогон: ни одного файла не создано. Чтобы разложить наряды — добавь --write.":
        "\nThis was a dry run: not one file was created. To lay the briefs out, "
        "add --write.",
    "\nЗаписано в {a0}: {a1} файл(ов)": "\nWritten to {a0}: {a1} file(s)",
    "  не выписано на {a0} страниц(ы): предел --limit. Почини эти и прогони ещё раз — часть остальных уйдёт вместе с шаблоном.":
        "  {a0} page(s) got no brief: the --limit cap. Fix these, run again, and "
        "some of the rest will go away with the template.",
    "Наряды перезаписываются при каждом прогоне: это отчёт, а не исходник. Свои правки держи в страницах, а не в них.":
        "The briefs are overwritten on every run: they are a report, not a source "
        "file. Keep your own edits in the pages, not in them.",

    # ── главная-заглушка и запаркованные переводы ─────────────────────
    'Что делать: сначала реши, один ли это интент. Если страницы отвечают на разные запросы (город, модель, услуга) — дублирует их шаблон: дай каждой больше данных своей строки и разделы, которые от них зависят; canonical здесь спрятал бы настоящие страницы. Если интент один — оставь одну страницу основной, а с остальных поставь canonical на неё или убери лишнюю строку из датасета (её покажет `indexgap plan`).':
        "What to do: first decide whether this is one intent. If the pages target different queries (city, model, service), the template duplicates them: give each more of its own row's data and sections that depend on it; a canonical here would hide real pages. If it is one intent, keep one page as the main one and point the others' canonical at it, or remove the extra row from the dataset (`indexgap plan` shows it).",
}
