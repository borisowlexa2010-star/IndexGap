# -*- coding: utf-8 -*-
"""china — doctor --market CN, English."""

MESSAGES = {
    # Находки.
    "страница подключает ресурсы, которые из материкового Китая не загружаются: {a0}{a1}. Страница ждёт их или рисуется без них — шрифты и аналитику держи на своём домене":
        "the page loads resources that do not load from mainland China: {a0}{a1}. The "
        "page waits for them or renders without them — keep fonts and analytics on your "
        "own domain",
    "китайская версия ({a0}) на многоязычном сайте не связана hreflang с другими языками: Google и Bing не узнают, что это перевод, и могут показать китаеязычному читателю другую версию. Baidu hreflang не документирует — ему язык называет <html lang>":
        "the Chinese version ({a0}) of a multilingual site is not linked to the other "
        "languages with hreflang: Google and Bing do not learn that it is a translation and "
        "may show a Chinese-speaking reader another version. Baidu does not document "
        "hreflang — for Baidu the language is named by <html lang>",
    "robots.txt не пускает Baiduspider ни на одну китайскую страницу (их {a0}, правило «Disallow: {a1}») — Baidu их не обойдёт и не проиндексирует":
        "robots.txt keeps Baiduspider out of every Chinese page ({a0} of them, rule "
        "“Disallow: {a1}”) — Baidu will neither crawl nor index them",
    "robots.txt не пускает Baiduspider ни на одну открытую страницу (их {a0}, правило «Disallow: {a1}») — Baidu сайт не обойдёт":
        "robots.txt keeps Baiduspider out of every open page ({a0} of them, rule "
        "“Disallow: {a1}”) — Baidu will not crawl the site",
    "robots.txt не пускает Baiduspider на {a0} из {a1} страниц, которые проверялись для Китая (правило «Disallow: {a2}»)":
        "robots.txt keeps Baiduspider out of {a0} of the {a1} pages checked for China "
        "(rule “Disallow: {a2}”)",
    "сайт не подтверждён в Baidu Search Resource Platform: нет ни meta baidu-site-verification, ни файла baidu_verify_*.html. Без подтверждения нет диагностики обхода и отправки ссылок. Подтверждён через CNAME — находку можно не считать":
        "the site is not verified in Baidu Search Resource Platform: there is neither a "
        "baidu-site-verification meta tag nor a baidu_verify_*.html file. Without "
        "verification there is no crawl diagnosis and no link push. Verified through a "
        "CNAME record — the note can be ignored",
    "сайт отвечает с заголовком «{a0}» — он на Vercel. Vercel не гарантирует доступность из материкового Китая: в публичном треде от 21.11.2026 краулер Baidu получал socket-ошибки на сайте с Vercel, а Google и Bing проходили. До вложений в контент проверь «抓取诊断» (диагностику обхода) в Baidu Search Resource Platform; не проходит — статическое зеркало в Гонконге или Сингапуре на своём домене":
        "the site answers with the header “{a0}” — it is on Vercel. Vercel does not "
        "guarantee availability from mainland China: in a public thread of 21.11.2026 the "
        "Baidu crawler got socket errors on a Vercel site while Google and Bing got "
        "through. Before investing in content, run “抓取诊断” (crawl diagnosis) in Baidu "
        "Search Resource Platform; if it fails — a static mirror in Hong Kong or Singapore "
        "on your own domain",
    ". Для Baidu это важнее: Baiduspider исполняет JavaScript хуже Googlebot, и китайская версия для него, скорее всего, пустая":
        ". For Baidu this matters more: Baiduspider renders JavaScript worse than "
        "Googlebot, and to it the Chinese version is most likely empty",
    # Заметки.
    "robots.txt не прочитан — запрет для Baiduspider не проверялся (передай --robots)":
        "robots.txt was not read — a block for Baiduspider was not checked (pass --robots)",
    "китайских страниц (zh-*) нет — проверки страниц для Китая пропущены, проверены только robots.txt, подтверждение в Baidu и хостинг. Готовность к Baidu начинается с китайской версии и с вопроса, есть ли спрос.":
        "there are no Chinese pages (zh-*) — the page checks for China were skipped; only "
        "robots.txt, verification in Baidu and hosting were checked. Readiness for Baidu "
        "starts with a Chinese version and with the question of whether there is demand.",
    "Это проверки готовности, а не обещание позиций. Прежде чем вкладываться в китайскую версию, проверь спрос: граждане КНР въезжают без визы в Сингапур (30 дней с 09.02.2024) и в Таиланд, в ОАЭ — бесплатная виза по прилёту; платный спрос из КНР есть, например, у виз в Австралию (subclass 600) и во Вьетнам.":
        "These are readiness checks, not a promise of positions. Before investing in a "
        "Chinese version, check the demand: PRC citizens enter Singapore visa-free (30 days "
        "since 09.02.2024) and Thailand, and the UAE gives them a free visa on arrival; paid "
        "demand from the PRC exists, for example, for visas to Australia (subclass 600) and "
        "Vietnam.",
    # Ошибки Baidu link push.
    "сайт не заведён или не подтверждён в Baidu Search Resource Platform — значение site должно совпадать с ним":
        "the site is not added or not verified in Baidu Search Resource Platform — the "
        "site value must match it",
    "пустой запрос — адресов нет": "empty request — there are no addresses",
    "больше 2 000 адресов за раз": "more than 2,000 addresses at once",
    "суточная квота сайта исчерпана — остальное завтра":
        "the site's daily quota is used up — the rest tomorrow",
    "ключ BAIDU_PUSH_TOKEN не подходит к этому сайту":
        "the BAIDU_PUSH_TOKEN key does not match this site",
    "адрес отправки не найден — проверь, что сайт заведён в Baidu":
        "the push address was not found — check that the site is added in Baidu",
    "ошибка на стороне Baidu — повтори позже": "an error on Baidu's side — try again later",
    "Baidu ответил {a0}: {a1}": "Baidu answered {a0}: {a1}",
    # Справочник находок (report, repair).
    "Китайская страница тянет ресурсы с хостов, которые из материкового Китая не загружаются.":
        "A Chinese page pulls resources from hosts that do not load from mainland China.",
    "Сайт на хостинге, который не гарантирует доступность из материкового Китая.":
        "The site is on hosting that does not guarantee availability from mainland China.",
    "Сайт не подтверждён в Baidu Search Resource Platform.":
        "The site is not verified in Baidu Search Resource Platform.",
    "Китайская версия многоязычного сайта не связана hreflang с другими языками.":
        "The Chinese version of a multilingual site is not linked to the other languages "
        "with hreflang.",
    "robots.txt не пускает Baiduspider на страницы для Китая.":
        "robots.txt keeps Baiduspider out of the pages for China.",
    "Шрифты, скрипты аналитики и капчу отдавай со своего домена или с CDN, который работает в Китае; видео — с китайской площадки или своим файлом. Страница не должна ждать хост, который не ответит.":
        "Serve fonts, analytics scripts and the captcha from your own domain or from a CDN "
        "that works in China; video from a Chinese platform or as your own file. The page "
        "must not wait for a host that will not answer.",
    "Проверь «抓取诊断» (диагностику обхода) в Baidu Search Resource Platform до вложений в китайский контент. Не проходит — подними статическое зеркало в Гонконге или Сингапуре на своём домене.":
        "Run “抓取诊断” (crawl diagnosis) in Baidu Search Resource Platform before investing "
        "in Chinese content. If it fails — set up a static mirror in Hong Kong or Singapore "
        "on your own domain.",
    "Подтверди сайт в Baidu Search Resource Platform: meta baidu-site-verification в <head> главной или файл baidu_verify_*.html в корне сайта.":
        "Verify the site in Baidu Search Resource Platform: a baidu-site-verification meta "
        "tag in the <head> of the home page or a baidu_verify_*.html file at the site root.",
    "Свяжи китайскую версию hreflang со всеми языковыми версиями страницы (zh-CN, zh-TW — отдельными кодами) и поставь ей <html lang> с тем же кодом.":
        "Link the Chinese version with hreflang to every language version of the page "
        "(zh-CN and zh-TW as separate codes) and give it an <html lang> with the same code.",
    "Убери правило Disallow, которое закрывает Baiduspider (или `*`) для китайских страниц, если они должны быть в Baidu.":
        "Remove the Disallow rule that closes the Chinese pages to Baiduspider (or to `*`) "
        "if they are meant to be in Baidu.",
    # doctor: консоль и справка.
    "\nКитай и Baidu (--market CN): китайских страниц {a0}, из них для материка (zh-CN, zh-Hans, zh) — {a1}":
        "\nChina and Baidu (--market CN): Chinese pages {a0}, of them for the mainland "
        "(zh-CN, zh-Hans, zh) — {a1}",
    "\nКитайских страниц (zh-*): {a0}. Проверки готовности к Baidu — doctor --market CN":
        "\nChinese pages (zh-*): {a0}. Readiness checks for Baidu — doctor --market CN",
    "  ! js-shell на страницах для материка: {a0} — для Baidu это важнее, Baiduspider исполняет JavaScript хуже Googlebot":
        "  ! js-shell on pages for the mainland: {a0} — for Baidu this matters more, "
        "Baiduspider renders JavaScript worse than Googlebot",
    "  Препятствий для Baidu не найдено.": "  No obstacles for Baidu found.",
    "  Хостинг не проверялся: заголовки ответа читаются только вместе с --probe-bots (он ходит в сеть).":
        "  Hosting was not checked: response headers are read only with --probe-bots "
        "(it goes over the network).",
    "  Baidu push: отправлять нечего — открытых для Baiduspider китайских страниц нет.":
        "  Baidu push: nothing to send — there are no Chinese pages open to Baiduspider.",
    "  Baidu push, пробный прогон: {a0} URL ушли бы в Baidu — бесплатно, в пределах суточной квоты сайта. Отправить — --send, ключ в {a1}.":
        "  Baidu push, dry run: {a0} URLs would go to Baidu — free, within the site's daily "
        "quota. To send — --send, key in {a1}.",
    "    … и ещё {a0}": "    … and {a0} more",
    "    Для отправки нужен --site с полным адресом.":
        "    Sending needs --site with the full address.",
    "  Baidu push, батч {a0}: {a1}": "  Baidu push, batch {a0}: {a1}",
    "  Baidu принял {a0} из {a1}; осталось квоты на сегодня: {a2}":
        "  Baidu accepted {a0} of {a1}; quota left for today: {a2}",
    "--market {a0}: отдельных проверок для этого рынка в doctor нет, есть только для CN":
        "--market {a0}: doctor has no separate checks for this market, only for CN",
    "--send в doctor отправляет китайские страницы в Baidu и работает только вместе с --market CN":
        "--send in doctor sends the Chinese pages to Baidu and works only together with "
        "--market CN",
    "для отправки в Baidu нужен --site с полным адресом, например --site https://example.com":
        "sending to Baidu needs --site with the full address, for example --site "
        "https://example.com",
    "для --send нужен ключ Baidu link push в переменной окружения {a0}: Baidu Search Resource Platform → 普通收录 → API提交":
        "--send needs a Baidu link push key in the environment variable {a0}: Baidu Search "
        "Resource Platform → 普通收录 → API提交",
    "рынок: CN — проверки готовности к Китаю и Baidu (недоступные из Китая ресурсы, hreflang, Baiduspider в robots.txt, подтверждение в Baidu, хостинг по заголовкам --probe-bots). Можно взять из \"markets\" в indexgap.json":
        "market: CN — readiness checks for China and Baidu (resources unreachable from "
        "China, hreflang, Baiduspider in robots.txt, verification in Baidu, hosting from "
        "the --probe-bots headers). Can come from \"markets\" in indexgap.json",
    "с --market CN: отправить китайские страницы в Baidu link push (ключ в BAIDU_PUSH_TOKEN); без флага — пробный прогон":
        "with --market CN: send the Chinese pages to Baidu link push (key in "
        "BAIDU_PUSH_TOKEN); without the flag — a dry run",
}
