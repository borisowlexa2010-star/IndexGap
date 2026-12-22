# -*- coding: utf-8 -*-
"""trackers — English. Выгрузки трекеров позиций: plan --positions, ctr-gap --positions."""

MESSAGES = {
    # cli: plan, ctr-gap
    "CSV с семантикой; без него ключи берутся из --positions":
        "a keyword CSV; without it the keywords come from --positions",
    "выгрузка трекера позиций (Topvisor, Semrush, Ahrefs Rank Tracker, SE Ranking, Serpstat, "
    "SISTRIX, Keys.so): позиции, адрес и частота → разрыв по полосам позиций; трекер "
    "узнаётся по шапке, метка сильнее; можно несколько":
        "a rank-tracker export (Topvisor, Semrush, Ahrefs Rank Tracker, SE Ranking, Serpstat, "
        "SISTRIX, Keys.so): positions, URL and volume → the gap by position band; the tracker "
        "is recognised by the header, a label wins; may be repeated",
    "выгрузка трекера позиций: полосы позиций со спросом, ключи рядом с топом и без позиции, "
    "адреса трекера вне сборки и ключи топ-20 без показов в Search Console; в кривую CTR не "
    "идёт":
        "a rank-tracker export: position bands with demand, keywords close to the top and "
        "without a position, tracker URLs missing from the build and top-20 keywords without "
        "Search Console impressions; it does not enter the CTR curve",
    "Нужен датасет с семантикой (CSV или XLSX) или выгрузка трекера позиций: --positions "
    "topvisor.csv":
        "A keyword dataset (CSV or XLSX) or a rank-tracker export is needed: --positions "
        "topvisor.csv",
    "  Под {a0} ключей из плана трекер уже видит страницу в топ-20 — новая заготовка будет с "
    "ней конкурировать; сначала реши, усиливать ли старую:":
        "  For {a0} keywords in the plan the tracker already sees a page in the top 20 — a new "
        "stub would compete with it; decide first whether to strengthen the existing one:",

    # trackers.py
    "позиции 1–3": "positions 1–3",
    "позиции 4–10": "positions 4–10",
    "позиции 11–20 — рядом с топом": "positions 11–20 — close to the top",
    "позиции 21–100": "positions 21–100",
    "нет в выдаче или дальше 100": "not ranking or beyond 100",
    "--positions {a0}: трекер «{a1}» не знаком. Известны: {a2}":
        "--positions {a0}: unknown tracker \"{a1}\". Known: {a2}",
    "{a0}: это не выгрузка позиций — нужен столбец ключа (keyword, «Запрос», «Ключевая "
    "фраза») и позиции (position, «Позиция» или позиции по датам в столбцах). Заголовки: {a1}":
        "{a0}: not a positions export — it needs a keyword column (keyword, Query, Key "
        "phrase, Russian headers included) and a position (position, or positions by date in "
        "columns). Headers: {a1}",
    "{a0}: трекер не узнан ни по шапке, ни по имени файла. Назови его меткой: --positions "
    "topvisor={a0}. Известны: {a1}. Заголовки: {a2}":
        "{a0}: the tracker is not recognised from the header or the file name. Name it with "
        "a label: --positions topvisor={a0}. Known: {a1}. Headers: {a2}",
    "{a0}: формат выгрузки не сверен с документацией вендора — столбцы найдены по синонимам: "
    "ключ «{a1}», позиция «{a2}», адрес «{a3}», частота «{a4}». Проверь, что это они.":
        "{a0}: the export format is not checked against the vendor's documentation — the "
        "columns were found by aliases: keyword \"{a1}\", position \"{a2}\", URL \"{a3}\", "
        "volume \"{a4}\". Check that these are right.",
    "по датам, последняя {a0}": "by date, latest {a0}",
    "по датам": "by date",
    "{a0}: столбца частоты нет — спрос по полосам позиций не посчитать, только число ключей.":
        "{a0}: no volume column — demand by position band cannot be counted, only keywords.",
    "«{a0}»: позиция {a1}, частота {a2}{a3}": "\"{a0}\": position {a1}, volume {a2}{a3}",
    "\nПозиции трекера (без показов и кликов: в кривую CTR не идут):":
        "\nRank-tracker positions (no impressions or clicks: they do not enter the CTR curve):",
    "формат сверен": "format checked",
    "формат не сверен, по синонимам": "format not checked, read by aliases",
    "  Прочитано: {a0} — {a1}, ключей {a2}{a3}; {a4}":
        "  Read: {a0} — {a1}, {a2} keywords{a3}; {a4}",
    ", дата {a0}": ", date {a0}",
    "  {a0:<38} ключей {a1:>5}, частота {a2:>8}":
        "  {a0:<38} keywords {a1:>5}, volume {a2:>8}",
    "  {a0:<38} ключей {a1:>5}": "  {a0:<38} keywords {a1:>5}",
    "  Рядом с топом — страница есть, дотянуть сниппет, ссылки и текст (первые {a0} по "
    "частоте):":
        "  Close to the top — the page exists; improve the snippet, links and text (first {a0} "
        "by volume):",
    "  Спрос без позиции — страницы под запрос нет или она не ранжируется (первые {a0}):":
        "  Demand without a position — no page for the query, or it does not rank (first "
        "{a0}):",
    "  Адрес из трекера не найден в сборке ({a0}) — страница переехала или ранжируется не "
    "та:":
        "  Tracker URL not found in the build ({a0}) — the page moved or the wrong page ranks:",
    "  В топ-20 трекера, но в выгрузке Search Console запроса нет ({a0}): другой поисковик "
    "или регион трекера, либо спрос ниже порога панели:":
        "  In the tracker's top 20 but missing from the Search Console export ({a0}): the "
        "tracker checks another engine or region, or demand is below the console's threshold:",
    "  Частота — оценка трекера, а не показы: разрыв — подсказка, где спрос, а не прогноз "
    "трафика.":
        "  Volume is the tracker's estimate, not impressions: the gap shows where demand is, "
        "not a traffic forecast.",
    '{a0}: в файле несколько поисковиков и регионов ({a1}). Общий свод берёт по ключу лучшую позицию и наибольшую частоту из всех, и они могут быть из разных мест; решай по разрезу ниже.':
        '{a0}: the file holds several search engines and regions ({a1}). The overall summary takes the best position and the highest volume per keyword across all of them, and the two may come from different places; decide by the breakdown below.',
    '  {a0}: 1–3 — {a1}, 4–10 — {a2}, 11–20 — {a3}, 21–100 — {a4}, нет в выдаче — {a5}':
        '  {a0}: 1–3 — {a1}, 4–10 — {a2}, 11–20 — {a3}, 21–100 — {a4}, not ranking — {a5}',
    '    рядом с топом:':
        '    close to the top:',
    '    спрос без позиции:':
        '    demand without a position:',
    "    ! ниже позиции {a0} в файле ничего нет: возможно, трекер глубже не проверяет, и «нет в "
    "выдаче» здесь значит «глубже {a0}»":
        "    ! nothing in the file ranks below position {a0}: the tracker may not check any "
        "deeper, so \"not ranking\" here means \"deeper than {a0}\"",
    '  Назначенная страница ранжируется по всем проверенным позициям: {a0}':
        '  The assigned page ranks in every position checked: {a0}',
    '  Ранжируется не та страница, что назначена запросу: {a0} из {a1} позиций (первые {a2}). По каждой реши: усилить назначенную или закрепить запрос за той, что уже в выдаче:':
        '  A page other than the one assigned to the keyword ranks: {a0} of {a1} positions (first {a2}). Decide for each: strengthen the assigned page, or give the keyword to the one already ranking:',
    '      назначена: {a0}':
        '      assigned: {a0}',
}
