# -*- coding: utf-8 -*-
"""stacks — English. Стек сайта, кто что видит и советы под стек."""

MESSAGES = {
    "Стек: {a0}": "Stack: {a0}",
    "страницы собраны статически": "pages are built statically",
    "HTML страниц отдаёт сервер": "the server returns the pages' HTML",
    "страницы рисует JavaScript в браузере": "pages are drawn by JavaScript in the browser",
    "часть страниц рисует JavaScript в браузере":
        "some pages are drawn by JavaScript in the browser",
    "текст в исходном HTML — у {a0} из {a1} страниц":
        "text in the source HTML on {a0} of {a1} pages",
    "Для {a0}: {a1}": "For {a0}: {a1}",

    "исполняет JavaScript; рендеринг может откладываться":
        "executes JavaScript; rendering can be delayed",
    "увидит текст после рендеринга": "will see the text once rendered",
    "исполняют JavaScript, но менее надёжно": "execute JavaScript, less reliably",
    "скорее всего увидят, но не наверняка": "will probably see it, but not for certain",
    "JavaScript не исполняют — для них есть только исходный HTML":
        "do not execute JavaScript — only the source HTML exists for them",
    "текст есть у {a0} из {a1} страниц": "text on {a0} of {a1} pages",
    "только то, что в исходном HTML": "only what is in the source HTML",
    "Так пишут сами компании и так видно по логам; рендеринг меняется без объявлений. Проверь на своём сайте: --logs покажет, кто приходил, --probe-bots — что сайт отдаёт ботам.":
        "This is what the vendors document and what logs commonly show; rendering "
        "changes without notice. Confirm it on your own site: --logs shows who came, "
        "--probe-bots what the site returns to bots.",

    "в App Router страница или layout помечены 'use client', а данные грузятся в useEffect — сервер отдаёт пустую оболочку. Перенеси загрузку данных в серверный компонент (async-компонент страницы без 'use client'), клиентскими оставь только интерактивные части; для динамических маршрутов добавь generateStaticParams, чтобы страницы собирались при сборке. Содержимое внутри next/dynamic с ssr: false в HTML тоже не попадает.":
        "in the App Router the page or layout is marked 'use client' and data is loaded "
        "in useEffect — the server sends an empty shell. Move data fetching into a server "
        "component (an async page component without 'use client') and keep only the "
        "interactive parts as client components; for dynamic routes add "
        "generateStaticParams so the pages are built at build time. Content inside "
        "next/dynamic with ssr: false does not reach the HTML either.",
    "в Pages Router данные грузятся на клиенте (useEffect, SWR) — в HTML их нет. Отдай их через getStaticProps (с getStaticPaths для динамических маршрутов) или getServerSideProps. Содержимое внутри next/dynamic с ssr: false в HTML тоже не попадает.":
        "in the Pages Router data is loaded on the client (useEffect, SWR) — it is not "
        "in the HTML. Provide it through getStaticProps (with getStaticPaths for dynamic "
        "routes) or getServerSideProps. Content inside next/dynamic with ssr: false does "
        "not reach the HTML either.",
    "данные страницы грузятся на клиенте. В App Router перенеси загрузку в серверный компонент (без 'use client') и добавь generateStaticParams для динамических маршрутов; в Pages Router — getStaticProps или getServerSideProps вместо загрузки в useEffect.":
        "the page's data is loaded on the client. In the App Router move fetching into a "
        "server component (without 'use client') and add generateStaticParams for dynamic "
        "routes; in the Pages Router use getStaticProps or getServerSideProps instead of "
        "loading in useEffect.",
    "ssr: false в nuxt.config или <ClientOnly> вокруг содержимого оставляют HTML пустым. Включи SSR или пререндери маршруты: nitro.prerender.routes или routeRules с prerender: true. Данные загружай через useFetch или useAsyncData, а не в onMounted.":
        "ssr: false in nuxt.config or <ClientOnly> around the content leaves the HTML "
        "empty. Turn SSR on or prerender the routes: nitro.prerender.routes or routeRules "
        "with prerender: true. Load data with useFetch or useAsyncData, not in onMounted.",
    "это одностраничное приложение: у сборки один index.html с пустым узлом, серверного HTML нет ни у одной страницы. Пререндери маршруты при сборке (React Router в режиме фреймворка с prerender, vite-ssg для Vue) или перенеси сайт на фреймворк с SSG или SSR — Next.js, Nuxt, SvelteKit, Astro.":
        "this is a single-page app: the build is one index.html with an empty mount node, "
        "and no page has server HTML. Prerender the routes at build time (React Router "
        "in framework mode with prerender, vite-ssg for Vue) or move the site to a "
        "framework with SSG or SSR — Next.js, Nuxt, SvelteKit, Astro.",
    "Angular без серверного рендеринга отдаёт пустой <app-root>. Добавь @angular/ssr (ng add @angular/ssr) и пререндери маршруты при сборке.":
        "Angular without server rendering returns an empty <app-root>. Add @angular/ssr "
        "(ng add @angular/ssr) and prerender the routes at build time.",
    "export const ssr = false в +layout или +page (режим SPA) оставляет HTML пустым — убери его или добавь export const prerender = true. Данные загружай в load (+page.js, +page.server.js), а не в onMount.":
        "export const ssr = false in +layout or +page (SPA mode) leaves the HTML empty — "
        "remove it or add export const prerender = true. Load data in load (+page.js, "
        "+page.server.js), not in onMount.",
    "содержимое внутри острова client:only рисуется только в браузере. Отрисуй его в самом .astro-компоненте, а острова оставь для интерактивности (client:load и client:visible отдают HTML с сервера).":
        "content inside a client:only island is drawn only in the browser. Render it in "
        "the .astro component itself and keep islands for interactivity (client:load and "
        "client:visible send server HTML).",
    "данные грузятся в браузере (useEffect или clientLoader). Перенеси их в loader маршрута — тогда сервер отдаст их в HTML.":
        "data is loaded in the browser (useEffect or clientLoader). Move it into the "
        "route's loader — then the server sends it in the HTML.",
    "ssr: false в react-router.config или данные в clientLoader и useEffect оставляют HTML пустым. Включи SSR или пререндери маршруты (prerender в react-router.config), данные отдавай из loader.":
        "ssr: false in react-router.config or data in clientLoader and useEffect leaves "
        "the HTML empty. Turn SSR on or prerender the routes (prerender in "
        "react-router.config), and serve data from loader.",
    "данные грузятся в браузере (useVisibleTask$). Перенеси их в routeLoader$ — тогда сервер отдаст их в HTML.":
        "data is loaded in the browser (useVisibleTask$). Move it into routeLoader$ — "
        "then the server sends it in the HTML.",
    "проверь, не выключен ли SSR (ssr: false в конфиге приложения) и не грузятся ли данные только на клиенте; включи SSR или пререндер маршрутов.":
        "check whether SSR is turned off (ssr: false in the app config) and whether data "
        "is loaded only on the client; turn SSR or route prerendering on.",
    "генератор собирает страницы статически, так что пустая страница — это содержимое, которое подгружает скрипт или виджет в браузере (каталог, поиск, встроенное приложение). Отрисуй его при сборке, из файлов данных.":
        "the generator builds pages statically, so an empty page is content that a "
        "script or widget loads in the browser (a catalogue, search, an embedded app). "
        "Render it at build time from data files.",
    "это хостинг или CMS: ищи блок или виджет, который рисуется только скриптом (каталог, лента, встраиваемый код), или плагин отложенной загрузки и оптимизации, который прячет текст до исполнения JavaScript. Такому блоку нужна версия, которую сервер отдаёт в HTML.":
        "this is a hosted builder or CMS: look for a block or widget drawn only by a "
        "script (a catalogue, a feed, an embed) or a lazy-load or optimisation plugin "
        "that hides text until JavaScript runs. Such a block needs a version the server "
        "sends in the HTML.",
}
