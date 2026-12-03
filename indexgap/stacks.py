# -*- coding: utf-8 -*-
"""
На чём собран сайт и как его видят краулеры.

Пакет давно знал о фреймворках по частям: оболочку Vite и пустой `#__next`
ловит `checks.is_shell`, заглушки Next.js — `checks.redirect_target`,
посты Jekyll — `core`. Но человеку он не говорил главного: что за стек
перед ним, отдаёт ли тот текст в исходном HTML и что именно в этом стеке
делать, если не отдаёт. Совет «нужен серверный рендеринг» верен для всех
и потому не помогает никому: в Next.js это одна правка, в Nuxt — другая,
в SPA на Vite — смена сборки.

Порядок доверия: файлы проекта (package.json, конфиги) — точнее, чем следы
в HTML: в package.json записана версия, в конфиге — режим рендеринга.
HTML читается выборкой: пакет проверяет и сайты на десятки тысяч страниц,
а стек одинаков на всех.
"""

from __future__ import annotations

import json
import os
import re

from .i18n import N_, tr

# Выборка для следов в HTML: стек один на сайт, двухсот страниц хватает.
SAMPLE = 200
# Сколько байт файла читать: `__NEXT_DATA__` стоит в конце <body>, но страница
# больше полумегабайта — редкость, а читать её целиком ради метки незачем.
HEAD_BYTES = 512 * 1024

# Имя → то, как стек называется людьми. Названия не переводятся.
TITLES = {
    "nextjs": "Next.js", "nuxt": "Nuxt", "astro": "Astro", "gatsby": "Gatsby",
    "sveltekit": "SvelteKit", "remix": "Remix", "react-router": "React Router",
    "angular": "Angular", "docusaurus": "Docusaurus", "vitepress": "VitePress",
    "eleventy": "Eleventy", "qwik": "Qwik City", "solidstart": "SolidStart",
    "cra": "Create React App", "vite-react": "Vite + React", "vite-vue": "Vite + Vue",
    "vite-svelte": "Vite + Svelte", "vite": "Vite", "hugo": "Hugo", "jekyll": "Jekyll",
    "mkdocs": "MkDocs", "hexo": "Hexo", "wordpress": "WordPress", "ghost": "Ghost",
    "tilda": "Tilda", "webflow": "Webflow", "wix": "Wix", "joomla": "Joomla",
    "drupal": "Drupal",
}

VARIANTS = {"app-router": "App Router", "pages-router": "Pages Router", "spa": "SPA",
            "ssr": "SSR", "adapter-static": "adapter-static"}

# Генераторы статики: собранный ими HTML готов заранее. Next.js с
# `output: 'export'` и SvelteKit с adapter-static — тоже, но это решается по
# конфигу, а не по имени.
STATIC = {"hugo", "jekyll", "eleventy", "gatsby", "docusaurus", "vitepress", "mkdocs",
          "hexo", "astro"}
# Каталоги, в которые складывают готовую сборку.
BUILD_DIRS = {"out", "dist", "build", "public", "_site", "site", "_book", "html"}
# Хостинги и CMS: исходников проекта у них нет, только HTML.
HOSTED = {"wordpress", "ghost", "tilda", "webflow", "wix", "joomla", "drupal"}

# Зависимости package.json по старшинству: фреймворк сильнее библиотеки,
# на которой он построен (Docusaurus тянет React, Nuxt — Vue и Vite).
_DEPS = (
    ("next", "nextjs"), ("nuxt", "nuxt"), ("astro", "astro"), ("gatsby", "gatsby"),
    ("@docusaurus/core", "docusaurus"), ("vitepress", "vitepress"),
    ("@sveltejs/kit", "sveltekit"), ("@builder.io/qwik-city", "qwik"),
    ("@solidjs/start", "solidstart"), ("solid-start", "solidstart"),
    ("@11ty/eleventy", "eleventy"), ("@angular/core", "angular"),
    ("hexo", "hexo"),
)

# Конфиги, по которым стек виден без package.json. `config.toml` и
# `_config.yml` — имена слишком общие: Hugo узнаётся по baseURL внутри.
_CONFIGS = (
    ("next.config.", "nextjs"), ("nuxt.config.", "nuxt"), ("astro.config.", "astro"),
    ("gatsby-config.", "gatsby"), ("svelte.config.", "sveltekit"),
    ("docusaurus.config.", "docusaurus"), ("angular.json", "angular"),
    ("hugo.toml", "hugo"), ("hugo.yaml", "hugo"), ("hugo.yml", "hugo"), ("hugo.json", "hugo"),
    ("mkdocs.yml", "mkdocs"), ("mkdocs.yaml", "mkdocs"), (".eleventy.js", "eleventy"),
    ("eleventy.config.", "eleventy"), ("_config.yml", "jekyll"), ("wp-config.php", "wordpress"),
)

# <meta name="generator">: начало значения → стек.
_GENERATORS = (
    ("hugo", "hugo"), ("jekyll", "jekyll"), ("wordpress", "wordpress"),
    ("docusaurus", "docusaurus"), ("astro", "astro"), ("vitepress", "vitepress"),
    ("gatsby", "gatsby"), ("eleventy", "eleventy"), ("hexo", "hexo"), ("mkdocs", "mkdocs"),
    ("ghost", "ghost"), ("tilda", "tilda"), ("webflow", "webflow"), ("wix.com", "wix"),
    ("joomla", "joomla"), ("drupal", "drupal"), ("next.js", "nextjs"), ("nuxt", "nuxt"),
)

# Метки в HTML: (подстрока, стек, вариант).
_MARKERS = (
    ("self.__next_f.push", "nextjs", "app-router"),
    ("__NEXT_DATA__", "nextjs", "pages-router"),
    ("/_next/static/", "nextjs", ""),
    ("window.__NUXT__", "nuxt", ""), ('id="__nuxt"', "nuxt", ""), ("/_nuxt/", "nuxt", ""),
    ("<astro-island", "astro", ""), ("data-astro-cid", "astro", ""),
    ('id="___gatsby"', "gatsby", ""),
    ("ng-version=", "angular", ""),
    ("__sveltekit", "sveltekit", ""), ("data-sveltekit", "sveltekit", ""),
    ("__remixContext", "remix", ""), ("__reactRouterContext", "react-router", ""),
    ("/wp-content/", "wordpress", ""), ("tildacdn", "tilda", ""),
    ("data-wf-page", "webflow", ""), ("static.wixstatic.com", "wix", ""),
)

_GENERATOR = re.compile(
    r"<meta\b[^<>]{0,300}?\bname\s*=\s*[\"']?generator[\"']?[^<>]{0,300}?>", re.I)
_CONTENT = re.compile(r"\bcontent\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))", re.I)
_VERSION = re.compile(r"(\d+)(?:\.(\d+))?")
_NG_VERSION = re.compile(r"ng-version=[\"']?(\d+(?:\.\d+)?)")


def _short_version(spec: str) -> str:
    """`^15.2.3` → `15.2`, `~4` → `4`. Диапазон или `latest` — пусто."""
    found = _VERSION.search(spec or "")
    if not found:
        return ""
    return found.group(1) + ("." + found.group(2) if found.group(2) else "")


def _read(path: str, limit: int = 200_000) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            return fh.read(limit)
    except OSError:
        return ""


def _first_file(folder: str, prefix: str, names: list = None) -> str:
    """Файл с таким именем или началом имени (`next.config.` → .js, .mjs, .ts)."""
    if names is None:
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            return ""
    for name in names:
        if name == prefix or (prefix.endswith(".") and name.startswith(prefix)):
            path = os.path.join(folder, name)
            if os.path.isfile(path):
                return path
    return ""


def _package(folder: str) -> dict:
    text = _read(os.path.join(folder, "package.json"), 1_000_000)
    if not text:
        return {}
    try:
        data = json.loads(text)
    except ValueError:
        return {}
    if not isinstance(data, dict):
        return {}
    deps = {}
    for field in ("devDependencies", "dependencies"):
        value = data.get(field)
        if isinstance(value, dict):
            deps.update({str(k): str(v) for k, v in value.items()})
    return deps


def _from_deps(deps: dict) -> tuple:
    """(стек, версия, вариант, улика) по зависимостям или пустой кортеж."""
    for dep, name in _DEPS:
        if dep in deps:
            variant = ""
            if name == "angular" and ("@angular/ssr" in deps
                                      or "@nguniversal/express-engine" in deps):
                variant = "ssr"
            if name == "sveltekit" and "@sveltejs/adapter-static" in deps:
                variant = "adapter-static"
            return name, _short_version(deps[dep]), variant, f"package.json: {dep} {deps[dep]}"
    remix = sorted(d for d in deps if d.startswith("@remix-run/"))
    if remix:
        return "remix", _short_version(deps[remix[0]]), "", f"package.json: {remix[0]} {deps[remix[0]]}"
    if "@react-router/dev" in deps and "react-router" in deps:
        return ("react-router", _short_version(deps["react-router"]), "",
                "package.json: react-router + @react-router/dev")
    if "react-scripts" in deps:
        return "cra", _short_version(deps["react-scripts"]), "spa", \
            f"package.json: react-scripts {deps['react-scripts']}"
    if "vite" in deps:
        # Vite без фреймворка поверх — одностраничное приложение: HTML у него
        # один, index.html с пустым узлом под приложение.
        for lib, name in (("react", "vite-react"), ("preact", "vite-react"),
                          ("vue", "vite-vue"), ("svelte", "vite-svelte")):
            if lib in deps:
                return name, _short_version(deps[lib]), "spa", f"package.json: vite + {lib}"
        return "vite", _short_version(deps["vite"]), "spa", f"package.json: vite {deps['vite']}"
    return ()


def _project_signals(folder: str) -> dict:
    """Стек по файлам одного каталога или пустой словарь."""
    found = {}
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return {}
    deps = _package(folder) if "package.json" in names else {}
    got = _from_deps(deps) if deps else ()
    evidence = []
    if got:
        found = {"name": got[0], "version": got[1], "variant": got[2]}
        evidence.append(got[3])
    for prefix, name in _CONFIGS:
        path = _first_file(folder, prefix, names)
        if not path:
            continue
        if found and found["name"] != name:
            # Конфиг другого стека рядом (svelte.config при Vite + Svelte,
            # _config.yml у чего угодно) — не повод менять решение.
            continue
        evidence.append(os.path.basename(path))
        if not found:
            found = {"name": name, "version": "", "variant": ""}
    if not found:
        # Hugo со старым именем конфига: config.toml с baseURL внутри.
        for name in ("config.toml", "config.yaml", "config.yml"):
            path = os.path.join(folder, name)
            if os.path.isfile(path) and re.search(r"(?im)^\s*baseurl\s*[:=]", _read(path)):
                found = {"name": "hugo", "version": "", "variant": ""}
                evidence.append(name + ": baseURL")
                break
    if not found and os.path.isdir(os.path.join(folder, "wp-content")):
        found = {"name": "wordpress", "version": "", "variant": ""}
        evidence.append("wp-content/")
    if not found and os.path.isdir(os.path.join(folder, ".vitepress")):
        found = {"name": "vitepress", "version": "", "variant": ""}
        evidence.append(".vitepress/")
    if not found:
        return {}
    name = found["name"]
    if name == "nextjs":
        config = _read(_first_file(folder, "next.config."))
        if re.search(r"output\s*:\s*[\"']export[\"']", config):
            found["export"] = True
            evidence.append("next.config: output 'export'")
        app = any(os.path.isdir(os.path.join(folder, *p)) for p in (("app",), ("src", "app")))
        pages = any(os.path.isdir(os.path.join(folder, *p))
                    for p in (("pages",), ("src", "pages")))
        if app != pages:
            found["variant"] = "app-router" if app else "pages-router"
    elif name == "nuxt":
        config = _read(_first_file(folder, "nuxt.config."))
        if re.search(r"\bssr\s*:\s*false\b", config):
            found["variant"] = "spa"
            evidence.append("nuxt.config: ssr: false")
    elif name == "astro":
        config = _read(_first_file(folder, "astro.config."))
        if re.search(r"output\s*:\s*[\"']server[\"']", config):
            found["variant"] = "ssr"
            evidence.append("astro.config: output 'server'")
    found["evidence"] = evidence
    return found


def _project_root(root: str) -> list:
    """
    Где искать файлы проекта: сам каталог страниц и до трёх родителей.

    Страницы обычно лежат в сборке (`out/`, `dist/`, `.next/server/app/`,
    `.output/public/`), а package.json — выше. Подъём останавливается на
    корне репозитория (`.git`) и на домашнем каталоге: файлы над проектом
    к нему не относятся.
    """
    out = []
    folder = os.path.abspath(root or ".")
    if os.path.isfile(folder):
        folder = os.path.dirname(folder)
    home = os.path.abspath(os.path.expanduser("~"))
    for _ in range(4):
        out.append(folder)
        if os.path.exists(os.path.join(folder, ".git")) or folder == home:
            break
        parent = os.path.dirname(folder)
        if parent == folder:
            break
        folder = parent
    return out


def _is_html(page) -> bool:
    return (getattr(page, "path", "") or "").lower().endswith((".html", ".htm"))


def _sample(items: list, limit: int = SAMPLE) -> list:
    if len(items) <= limit:
        return list(items)
    step = len(items) / limit
    return [items[int(i * step)] for i in range(limit)]


def _page_head(page) -> str:
    """Исходник страницы: у разобранной в памяти остаётся только выжимка."""
    text = ""
    path = getattr(page, "path", "") or ""
    if path:
        text = _read(path, HEAD_BYTES)
    return text or (getattr(page, "raw", "") or "")


def _html_signals(pages: list) -> dict:
    """Стек по следам в HTML выборки страниц или пустой словарь."""
    sample = _sample([p for p in pages if _is_html(p)])
    if not sample:
        return {}
    votes, variants, versions, generators, hits = {}, {}, {}, {}, {}
    for page in sample:
        raw = _page_head(page)
        seen = set()
        for tag in _GENERATOR.findall(raw[:200_000])[:3]:
            content = _CONTENT.search(tag)
            value = next((g for g in content.groups() if g), "") if content else ""
            lowered = value.strip().lower()
            for prefix, name in _GENERATORS:
                if lowered.startswith(prefix):
                    seen.add(name)
                    generators[name] = value.strip()
                    version = _short_version(value)
                    if version:
                        versions.setdefault(name, version)
                    break
        for marker, name, variant in _MARKERS:
            if marker in raw:
                seen.add(name)
                hits[marker] = hits.get(marker, 0) + 1
                if variant:
                    variants.setdefault(name, {}).setdefault(variant, 0)
                    variants[name][variant] += 1
        if "angular" in seen and "angular" not in versions:
            found = _NG_VERSION.search(raw)
            if found:
                versions["angular"] = found.group(1)
        for name in seen:
            # Генератор — заявление самой сборки, метка может прийти и с
            # чужим виджетом (картинка с wp-content на статическом сайте).
            votes[name] = votes.get(name, 0) + (3 if name in generators else 1)
    if not votes:
        return {}
    name = max(sorted(votes), key=lambda n: votes[n])
    # Метка на одной странице из двухсот — встраивание, а не стек.
    if name not in generators and votes[name] < max(1, len(sample) // 5):
        return {}
    variant = ""
    if variants.get(name):
        variant = max(sorted(variants[name]), key=lambda v: variants[name][v])
    evidence = []
    if name in generators:
        evidence.append(f"meta generator: {generators[name]}")
    for marker, mname, _variant in _MARKERS:
        if mname == name and hits.get(marker):
            evidence.append(f"html: {marker} ×{hits[marker]}")
            break
    return {"name": name, "version": versions.get(name, ""), "variant": variant,
            "evidence": evidence, "votes": votes}


def detect(root: str, pages: list = None, cfg: dict = None) -> dict:
    """
    Стек сайта: имя, версия, вариант, улики и то, как страницы отрисованы.

    Пустой словарь — стек не узнан: печатать нечего, догадка хуже молчания.
    `cfg` — пороги проверок проекта: оболочку считает тот же `is_shell`,
    что выдаёт находку `js-shell`, иначе строка стека и находки разошлись бы.
    """
    pages = list(pages or ())
    project = {}
    for folder in _project_root(root):
        project = _project_signals(folder)
        if project:
            break
    html = _html_signals(pages) if pages else {}
    if project:
        found = project
        if html and html["name"] == found["name"]:
            # HTML уточняет то, чего в файлах нет: роутер Next.js, версию.
            # Роутер по HTML надёжнее каталогов: `pages/` бывает и в App Router.
            if html.get("variant") and (not found.get("variant") or found["name"] == "nextjs"):
                found["variant"] = html["variant"]
            if not found.get("version") and html.get("version"):
                found["version"] = html["version"]
            found["evidence"] = found["evidence"] + html["evidence"]
        elif html:
            # Файлы проекта точнее, но расхождение — повод присмотреться:
            # может быть, страницы лежат не от этого проекта.
            found["evidence"] = found["evidence"] + [
                f"html hint: {TITLES.get(html['name'], html['name'])}"] + html["evidence"]
    elif html:
        found = {k: html[k] for k in ("name", "version", "variant", "evidence")}
    else:
        return {}
    name = found["name"]
    result = {"name": name, "title": TITLES.get(name, name),
              "version": found.get("version", ""), "variant": found.get("variant", ""),
              "evidence": list(found.get("evidence") or [])}

    from .checks import is_shell, redirect_target
    built = [p for p in pages if _is_html(p) and not redirect_target(p)]
    with_text = sum(1 for p in built if not is_shell(p, cfg))
    result["html_pages"] = len(built)
    result["html_with_text"] = with_text
    result["html_text_share"] = round(with_text / len(built), 3) if built else None

    folder = os.path.basename(os.path.abspath(root or ".").rstrip(os.sep)).lower()
    static = (name in STATIC and result["variant"] != "ssr") or found.get("export") \
        or result["variant"] == "adapter-static" or folder in BUILD_DIRS
    share = result["html_text_share"]
    if share is None:
        rendering = "static" if name in STATIC else ""
    elif share >= 0.8:
        rendering = "static" if static and name not in HOSTED else "server"
    elif share <= 0.2:
        rendering = "client"
    else:
        rendering = "mixed"
    result["rendering"] = rendering
    return result


# ── как это сказать человеку ─────────────────────────────────────────────────

RENDERING = {
    "static": N_("страницы собраны статически"),
    "server": N_("HTML страниц отдаёт сервер"),
    "client": N_("страницы рисует JavaScript в браузере"),
    "mixed": N_("часть страниц рисует JavaScript в браузере"),
}


def label(stack: dict) -> str:
    """`Next.js 15.2 (App Router)`."""
    if not stack:
        return ""
    out = stack.get("title") or stack.get("name") or ""
    if stack.get("version"):
        out += " " + stack["version"]
    variant = VARIANTS.get(stack.get("variant") or "", stack.get("variant") or "")
    if variant:
        out += f" ({variant})"
    return out


def describe(stack: dict) -> str:
    """Одна строка для консоли или пустая, если стек не узнан."""
    if not stack or not stack.get("name"):
        return ""
    line = tr("Стек: {a0}", a0=label(stack))
    if stack.get("rendering") in RENDERING:
        line += ", " + tr(RENDERING[stack["rendering"]])
    if stack.get("html_pages"):
        line += "; " + tr("текст в исходном HTML — у {a0} из {a1} страниц",
                          a0=stack.get("html_with_text", 0), a1=stack["html_pages"])
    return line + "."


# Что делать с пустыми оболочками — по стеку. Общий совет (`repair.FIX`)
# остаётся запасным: здесь только то, в чём есть уверенность для стека.
FIXES = {
    "nextjs:app-router": N_(
        "в App Router страница или layout помечены 'use client', а данные грузятся в "
        "useEffect — сервер отдаёт пустую оболочку. Перенеси загрузку данных в серверный "
        "компонент (async-компонент страницы без 'use client'), клиентскими оставь только "
        "интерактивные части; для динамических маршрутов добавь generateStaticParams, "
        "чтобы страницы собирались при сборке. Содержимое внутри next/dynamic с "
        "ssr: false в HTML тоже не попадает."),
    "nextjs:pages-router": N_(
        "в Pages Router данные грузятся на клиенте (useEffect, SWR) — в HTML их нет. "
        "Отдай их через getStaticProps (с getStaticPaths для динамических маршрутов) "
        "или getServerSideProps. Содержимое внутри next/dynamic с ssr: false в HTML "
        "тоже не попадает."),
    "nextjs": N_(
        "данные страницы грузятся на клиенте. В App Router перенеси загрузку в серверный "
        "компонент (без 'use client') и добавь generateStaticParams для динамических "
        "маршрутов; в Pages Router — getStaticProps или getServerSideProps вместо "
        "загрузки в useEffect."),
    "nuxt": N_(
        "ssr: false в nuxt.config или <ClientOnly> вокруг содержимого оставляют HTML "
        "пустым. Включи SSR или пререндери маршруты: nitro.prerender.routes или "
        "routeRules с prerender: true. Данные загружай через useFetch или useAsyncData, "
        "а не в onMounted."),
    "spa": N_(
        "это одностраничное приложение: у сборки один index.html с пустым узлом, "
        "серверного HTML нет ни у одной страницы. Пререндери маршруты при сборке "
        "(React Router в режиме фреймворка с prerender, vite-ssg для Vue) или перенеси "
        "сайт на фреймворк с SSG или SSR — Next.js, Nuxt, SvelteKit, Astro."),
    "angular": N_(
        "Angular без серверного рендеринга отдаёт пустой <app-root>. Добавь "
        "@angular/ssr (ng add @angular/ssr) и пререндери маршруты при сборке."),
    "sveltekit": N_(
        "export const ssr = false в +layout или +page (режим SPA) оставляет HTML пустым — "
        "убери его или добавь export const prerender = true. Данные загружай в load "
        "(+page.js, +page.server.js), а не в onMount."),
    "astro": N_(
        "содержимое внутри острова client:only рисуется только в браузере. Отрисуй его в "
        "самом .astro-компоненте, а острова оставь для интерактивности (client:load и "
        "client:visible отдают HTML с сервера)."),
    "remix": N_(
        "данные грузятся в браузере (useEffect или clientLoader). Перенеси их в loader "
        "маршрута — тогда сервер отдаст их в HTML."),
    "react-router": N_(
        "ssr: false в react-router.config или данные в clientLoader и useEffect "
        "оставляют HTML пустым. Включи SSR или пререндери маршруты (prerender в "
        "react-router.config), данные отдавай из loader."),
    "qwik": N_(
        "данные грузятся в браузере (useVisibleTask$). Перенеси их в routeLoader$ — "
        "тогда сервер отдаст их в HTML."),
    "solidstart": N_(
        "проверь, не выключен ли SSR (ssr: false в конфиге приложения) и не грузятся ли "
        "данные только на клиенте; включи SSR или пререндер маршрутов."),
    "static": N_(
        "генератор собирает страницы статически, так что пустая страница — это "
        "содержимое, которое подгружает скрипт или виджет в браузере (каталог, поиск, "
        "встроенное приложение). Отрисуй его при сборке, из файлов данных."),
    "hosted": N_(
        "это хостинг или CMS: ищи блок или виджет, который рисуется только скриптом "
        "(каталог, лента, встраиваемый код), или плагин отложенной загрузки и "
        "оптимизации, который прячет текст до исполнения JavaScript. Такому блоку "
        "нужна версия, которую сервер отдаёт в HTML."),
}


def fix(stack: dict) -> str:
    """Совет для `js-shell` под этот стек или пустая строка."""
    if not stack or not stack.get("name"):
        return ""
    name, variant = stack["name"], stack.get("variant") or ""
    key = ""
    if name == "nextjs":
        key = f"nextjs:{variant}" if f"nextjs:{variant}" in FIXES else "nextjs"
    elif name in ("cra", "vite-react", "vite-vue", "vite-svelte", "vite"):
        key = "spa"
    elif name in STATIC and name != "astro":
        key = "static"
    elif name in HOSTED:
        key = "hosted"
    elif name in FIXES:
        key = name
    return tr(FIXES[key]) if key else ""


def fix_line(stack: dict) -> str:
    """`Для Next.js 15.2 (App Router): …` — или пусто."""
    advice = fix(stack)
    return tr("Для {a0}: {a1}", a0=label(stack), a1=advice) if advice else ""


# Кто исполняет JavaScript. Имена ботов — из `crawlers.BOTS`, чтобы таблица
# не разошлась с разбором логов; YandexBot там нет — он не ИИ и в логах
# отдельно не считается.
_RENDERS = ("googlebot",)
_RENDERS_LESS = ("bingbot",)
_RAW_ONLY = ("gptbot", "oai-searchbot", "chatgpt-user", "claudebot", "claude-searchbot",
             "claude-user", "perplexitybot", "perplexity-user", "ccbot")


def _names(keys: tuple) -> list:
    from .crawlers import BOTS
    names = {key: name for key, name, _op, _purpose in BOTS}
    return [names.get(k, k) for k in keys]


def bots_view(stack: dict) -> list:
    """
    Таблица «кто что видит»: [(боты, что делают с JavaScript, что увидят здесь)].

    Это то, что пишут сами компании и что видно по логам, а не гарантия:
    рендеринг меняется без объявлений. Поэтому рядом всегда стоит, чем
    проверить на своём сайте.
    """
    share = (stack or {}).get("html_text_share")
    pages = (stack or {}).get("html_pages") or 0
    raw = (tr("текст есть у {a0} из {a1} страниц", a0=stack.get("html_with_text", 0), a1=pages)
           if pages and share is not None else "")
    return [
        (", ".join(_names(_RENDERS)),
         tr("исполняет JavaScript; рендеринг может откладываться"),
         tr("увидит текст после рендеринга")),
        (", ".join(_names(_RENDERS_LESS) + ["YandexBot"]),
         tr("исполняют JavaScript, но менее надёжно"),
         tr("скорее всего увидят, но не наверняка")),
        (", ".join(_names(_RAW_ONLY)),
         tr("JavaScript не исполняют — для них есть только исходный HTML"),
         raw or tr("только то, что в исходном HTML")),
    ]


def bots_caveat() -> str:
    return tr("Так пишут сами компании и так видно по логам; рендеринг меняется без "
              "объявлений. Проверь на своём сайте: --logs покажет, кто приходил, "
              "--probe-bots — что сайт отдаёт ботам.")


def shows_bots(stack: dict) -> bool:
    """Таблицу стоит показывать в консоли: часть текста рисует JavaScript."""
    return bool(stack) and stack.get("rendering") in ("client", "mixed")
