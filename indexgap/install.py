# -*- coding: utf-8 -*-
"""
Установка в проект: `indexgap init`.

Инструмент бесполезен, если о нём надо помнить. Ученик курса не будет держать
в голове семь команд и два десятка флагов — он работает с агентом в терминале.
Поэтому установка кладёт в проект скиллы, которые агент подхватывает сам,
и конфиг, в котором записано то, что отличает этот проект от любого другого.

**Что копируется и что нет — главное правило этого модуля.**

Копируются только скиллы: инструкции о том, какие команды бывают, что значат
коды находок и что говорить человеку. Они одинаковы для каталога виз,
афиши и ленты обсуждений — это знание об инструменте, а не о проекте.

Не копируется ничего проектного. Адрес сайта, каталог страниц, тип контента,
пороги — определяются из самого проекта или спрашиваются. Отдельно и особо:
**ключ IndexNow между проектами не переносится никогда.** Он привязан к домену
файлом в корне сайта; чужой ключ гарантированно даст 403. Установщик может
только сгенерировать новый — для этого проекта и больше ни для какого.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shlex
import shutil

from .core import SourceError, DEFAULT_EXTS, OWN_DIRS, SKIP_DIRS, read_text
from .i18n import tr

SKILL_DIR = os.path.join(".claude", "skills")
CONFIG_NAME = "indexgap.json"
# `check` читает и `.indexgap.json`: init, не видя его, писал рядом новый
# indexgap.json, и тот молча затенял настройки, сделанные руками.
CONFIG_NAMES = (CONFIG_NAME, ".indexgap.json")
GITIGNORE_MARK = "# indexgap"
AGENTS_START = "<!-- indexgap:start -->"
AGENTS_END = "<!-- indexgap:end -->"

# Каталоги, в которых обычно лежат страницы. Порядок — приоритет при равенстве.
LIKELY_CONTENT = ("content", "src/content", "app/content", "pages", "src/pages",
                  "posts", "_posts", "docs", "articles", "blog", "site")
# Куда генераторы кладут готовый сайт. Смотрится вторым: исходники, если они
# есть, важнее собственной сборки. Без этого списка проект на Next.js, где
# исходников в виде страниц нет вовсе, получал несуществующий `./content`.
# `dist/client` и `build/client` — статическая часть сборки Astro и React Router
# с сервером: стоят раньше `dist` и `build`, иначе адреса сдвигались на `/client/`.
LIKELY_BUILD = (".next/server/app", "out", "dist/client", "build/client", "dist", "public",
                "_site", "build", ".output/public", "docs/.vitepress/dist", ".vitepress/dist")

# Где обычно записан адрес сайта.
SITE_FILES = ("package.json", "astro.config.mjs", "astro.config.ts", "astro.config.js",
              "next.config.js", "next.config.mjs", "next-sitemap.config.js",
              "netlify.toml", "vercel.json", "gatsby-config.js", "nuxt.config.ts",
              "hugo.toml", "config.toml", "_config.yml", "mkdocs.yml", "CNAME")

SITE_RE = re.compile(r"https?://[a-z0-9.-]+\.[a-z]{2,}(?:/[^\s\"'<>,)]*)?", re.I)
KEYWORD_COLUMNS = ("keyword", "keywords", "ключ", "query", "term", "запрос")
# Поля, которые есть только у события. `date` и `published` сюда не входят:
# это дата публикации, она стоит у каждого поста Hugo и Jekyll, и по ней блог
# получал профиль «события» — после чего каждый пост старше двух недель
# объявлялся «тем, чего уже нет».
DATE_FIELDS = ("startdate", "start_date", "event_date", "eventdate",
               "enddate", "end_date", "starts", "begins")
_EVENT_MARKUP = re.compile(r'"@type"\s*:\s*"[A-Za-z]*Event"')


def _pages_in(directory: str) -> int:
    total = 0
    for dirpath, dirnames, filenames in os.walk(directory):
        dirnames[:] = [d for d in dirnames
                       if not d.startswith(".") and d not in SKIP_DIRS
                       and d not in OWN_DIRS]
        total += sum(1 for f in filenames if f.lower().endswith(DEFAULT_EXTS))
        if total > 5000:
            break
    return total


def detect_content_dir(root: str) -> str:
    """
    Ищет каталог, который отображается в корень сайта.

    Это самая частая ошибка при запуске вручную: человек указывает корень
    проекта, адреса сдвигаются на сегмент, и все страницы выглядят сиротами.
    Поэтому лучше угадать и показать, чем промолчать.
    """
    found = {}
    for names in (LIKELY_CONTENT, LIKELY_BUILD):
        candidates = {}
        for name in names:
            path = os.path.join(root, *name.split("/"))
            if os.path.isdir(path):
                count = _pages_in(path)
                if count:
                    candidates[name] = count
        if candidates:
            found[names] = max(candidates.items(),
                               key=lambda kv: (kv[1], -names.index(kv[0])))
    sources, build = found.get(LIKELY_CONTENT), found.get(LIKELY_BUILD)
    # Готовая сборка сильнее исходников: проверяется то, что увидит поисковик.
    # На Hugo из исходников каждая страница была сиротой, а `no-h1` стоял на
    # всех — ссылки и заголовки там появляются только при сборке. Сборка
    # считается готовой, если в ней есть главная и страниц не меньше половины
    # исходников; иначе это остаток старой сборки.
    # Заметки разработчика в docs/ — не исходники этой сборки: 25 ADR
    # перевешивали готовый out/ с главной, и терялся и каталог, и адрес.
    if build and _has_home(os.path.join(root, *build[0].split("/"))) and (
            not sources or build[1] >= sources[1] / 2 or sources[0] == "docs"):
        return os.path.join(".", *build[0].split("/"))
    # Корень с собранной главной — сам сайт: rent/ или blog/ внутри него —
    # раздел, а не каталог страниц. Иначе каждый адрес терял сегмент.
    if _built_home(root) and (not sources or _html_in(root) >= sources[1] / 2):
        return "."
    if sources or build:
        best = sources or build
        return os.path.join(".", *best[0].split("/"))

    # Ничего знакомого — берём подкаталог первого уровня с наибольшим числом страниц.
    best_name, best_count = "", 0
    for entry in sorted(os.listdir(root)):
        path = os.path.join(root, entry)
        if (not os.path.isdir(path) or entry.startswith(".") or entry in SKIP_DIRS
                or entry in OWN_DIRS):
            continue
        count = _pages_in(path)
        if count > best_count:
            best_name, best_count = entry, count
    if best_count >= 3:
        return os.path.join(".", best_name)
    return "." if _pages_in(root) else ""


def _built_home(path: str) -> bool:
    """Главная в каталоге — готовая страница, а не шаблон с фронтматтером."""
    for name in ("index.html", "index.htm"):
        page = os.path.join(path, name)
        if not os.path.isfile(page):
            continue
        try:
            text, _ = read_text(page)
        except SourceError:
            continue
        head = text[:4000].lstrip("\ufeff \t\r\n").lower()
        if not head.startswith("---") and ("<html" in head or "<!doctype" in head):
            return True
    return False


def _html_in(directory: str) -> int:
    total = 0
    for dirpath, dirnames, filenames in os.walk(directory):
        dirnames[:] = [d for d in dirnames
                       if not d.startswith(".") and d not in SKIP_DIRS
                       and d not in OWN_DIRS]
        total += sum(1 for f in filenames if f.lower().endswith((".html", ".htm")))
        if total > 5000:
            break
    return total


def _has_home(path: str) -> bool:
    return any(os.path.isfile(os.path.join(path, name))
               for name in ("index.html", "index.htm"))


# Адреса в конфигах, которые сайтом не бывают: схемы, реестры, git-хостинги.
_NOT_A_SITE = ("schema.org", "w3.org", "npmjs", "github.com", "gitlab.com", "bitbucket.org",
               "localhost", "example.com", "json-schema", "vercel.sh", "unpkg.com",
               "jsdelivr", "googleapis.com", "gstatic.com", "githubusercontent.com")


def _not_a_site(url: str) -> bool:
    """Хост из списка _NOT_A_SITE — по имени хоста, а не подстрокой адреса."""
    from urllib.parse import urlsplit
    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError:
        return True
    labels = host.split(".")
    return any(host == bad or host.endswith("." + bad) if "." in bad else bad in labels
               for bad in _NOT_A_SITE)


def _declared_site(path: str) -> str:
    """canonical или og:url главной собранного сайта — самый прямой ответ."""
    for name in ("index.html", "index.htm"):
        page = os.path.join(path, name)
        if not os.path.isfile(page):
            continue
        try:
            text, _ = read_text(page)
        except SourceError:
            continue
        for pattern in (r'<link[^>]{0,200}rel=["\']canonical["\'][^>]{0,200}href=["\']([^"\']+)',
                        r'<link[^>]{0,200}href=["\']([^"\']+)["\'][^>]{0,200}rel=["\']canonical',
                        r'<meta[^>]{0,200}property=["\']og:url["\'][^>]{0,200}content=["\']([^"\']+)'):
            found = re.search(pattern, text[:20000], re.I)
            if found and found.group(1).startswith(("http://", "https://")):
                origin = _origin(found.group(1))
                if origin and not _not_a_site(origin):
                    return _with_home_path(origin, found.group(1), text)
    return ""


_LOCALE_SEGMENT = re.compile(r"^[a-z]{2,3}([-_][a-z0-9]{2,4})?$", re.I)


def _with_home_path(origin: str, declared: str, text: str) -> str:
    """
    Адрес сайта вместе с путём, который главная объявляет своим.

    Сайт под `/docs/` объявляет canonical `https://host/docs/`; раньше путь
    отбрасывался, и в indexgap.json уезжал корень хоста — тогда каждая
    страница выглядела «canonical на другую», а sitemap не писался вовсе.
    Путь не берётся, если главная — переадресация (meta refresh) или
    смотрит на языковую версию (`/en/`): там корень сайта всё-таки корень.
    """
    from urllib.parse import unquote, urlsplit
    path = unquote(urlsplit(declared).path or "/")
    path = re.sub(r"/{2,}", "/", path)
    path = re.sub(r"(^|/)index\.html?$", r"\1", path, flags=re.I)
    segments = [seg for seg in path.split("/") if seg]
    if not segments:
        return origin
    if re.search(r'http-equiv=["\']?refresh', text[:20000], re.I):
        return origin
    if _LOCALE_SEGMENT.match(segments[-1]) or not all(_SAFE_SEGMENT.match(seg) for seg in segments):
        return origin
    return origin + "/".join(segments) + "/"


_SAFE_SEGMENT = re.compile(r"^[A-Za-z0-9._~-]+$")


def detect_site(root: str, content_dir: str = "") -> str:
    """Адрес сайта из собранных страниц, sitemap, robots.txt или конфига сборщика."""
    if content_dir:
        declared = _declared_site(os.path.join(root, content_dir))
        if declared:
            return declared
    for rel in ("public/sitemap.xml", "sitemap.xml", "out/sitemap.xml",
                "dist/sitemap.xml", "_site/sitemap.xml"):
        path = os.path.join(root, *rel.split("/"))
        if os.path.isfile(path):
            try:
                text, _ = read_text(path)
            except SourceError:
                continue
            found = re.search(r"<loc>\s*(https?://[^<\s]+)", text, re.I)
            # `localhost:3000` или относительный адрес — не ответ: дальше
            # ещё CNAME и конфиги сборщика.
            if found and _origin(found.group(1)):
                return _origin(found.group(1))

    for rel in ("public/robots.txt", "robots.txt", "static/robots.txt"):
        path = os.path.join(root, *rel.split("/"))
        if os.path.isfile(path):
            try:
                text, _ = read_text(path)
            except SourceError:
                continue
            found = re.search(r"^\s*sitemap\s*:\s*(\S+)", text, re.I | re.M)
            if found and _origin(found.group(1)):
                return _origin(found.group(1))

    for name in SITE_FILES:
        path = os.path.join(root, name)
        if not os.path.isfile(path):
            continue
        try:
            text, _ = read_text(path)
        except SourceError:
            continue
        if name == "CNAME":
            host = text.strip().splitlines()[0].strip() if text.strip() else ""
            # Только имя хоста. Строка отсюда попадает в напечатанную команду и
            # в блок ```bash``` в AGENTS.md — всё, что не хост, там лишнее.
            if _HOST.match(host):
                return f"https://{host.lower()}/"
            continue
        if name == "package.json":
            # Адрес автора в `author` стоял в файле раньше `homepage`.
            try:
                home = json.loads(text).get("homepage")
            except (ValueError, AttributeError):
                home = None
            if isinstance(home, str) and SITE_RE.match(home) and not _not_a_site(home) \
                    and _origin(home):
                return _origin(home)
        for match in SITE_RE.finditer(text):
            url = match.group(0)
            if _not_a_site(url):
                continue
            # `"$schema": "https://…"` — адрес схемы конфига, а не сайта.
            line_start = text.rfind("\n", 0, match.start()) + 1
            if "$schema" in text[line_start:match.start()]:
                continue
            return _origin(url)
    return ""


def _origin(url: str) -> str:
    from urllib.parse import urlsplit
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not _HOST.match(parts.netloc or ""):
        return ""
    return f"{parts.scheme}://{parts.netloc}/"


def detect_dataset(root: str) -> str:
    """CSV с семантикой: ищем колонку с ключом, а не просто любой csv."""
    best, best_rank = "", (0, 0)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames
                       if not d.startswith(".") and d not in SKIP_DIRS]
        if dirpath.count(os.sep) - root.count(os.sep) > 2:
            dirnames[:] = []
        for name in sorted(filenames):
            if not name.lower().endswith((".csv", ".tsv")):
                continue
            path = os.path.join(dirpath, name)
            try:
                text, _ = read_text(path)
            except SourceError:
                continue
            header = (text.splitlines() or [""])[0].lower()
            score = _keyword_header(header)
            if score:
                rel = os.path.join(".", os.path.relpath(path, root))
                rank = (score, -len(rel))
                if not best or rank > best_rank:
                    best, best_rank = rel, rank
    return best


def _keyword_header(header: str) -> int:
    """
    2 — колонка ключа названа точно (`keyword`), 1 — словом в имени
    (`search_query`, «ключевое слово»), 0 — ключа нет.

    Подстрока не годится: `term` находился в `payment_terms`, и датасетом
    объявлялся список счетов рядом с настоящим keywords.csv.
    """
    columns = [c.strip().strip('"\'').strip() for c in re.split(r"[,;\t|]", header.lstrip("\ufeff"))]
    # Выгрузка запросов из Search Console (query, clicks, impressions, ctr,
    # position) — статистика поиска, а не семантика страниц.
    if ("query" in columns and "keyword" not in columns
            and len({"clicks", "impressions", "ctr", "position"} & set(columns)) >= 2):
        return 0
    if any(c in KEYWORD_COLUMNS for c in columns):
        return 2
    for column in columns:
        words = re.findall(r"[^\W_]+", column, flags=re.UNICODE)
        if any(w in KEYWORD_COLUMNS or w.startswith("ключев") for w in words):
            return 1
    return 0


def detect_profile(root: str, content_dir: str, dataset: str) -> tuple:
    """
    Тип контента по форме проекта. Возвращает (профиль, на чём основан вывод).

    Вывод показывается человеку обязательно: угадывать молча — тот же грех,
    что и молчаливая автонастройка порогов.
    """
    path = os.path.join(root, content_dir) if content_dir else root
    if not os.path.isdir(path):
        return "catalog", tr("каталог страниц не найден, взят профиль по умолчанию")

    pages, dated, html, total, short = 0, 0, 0, 0, 0
    for dirpath, dirnames, filenames in os.walk(path):
        dirnames[:] = [d for d in dirnames
                       if not d.startswith(".") and d not in SKIP_DIRS]
        for name in sorted(filenames):
            if not name.lower().endswith(DEFAULT_EXTS):
                continue
            total += 1
            if total > 200:
                break
            if name.lower().endswith((".html", ".htm")):
                html += 1
            try:
                text, _ = read_text(os.path.join(dirpath, name))
            except SourceError:
                continue
            pages += 1
            head = text[:1200].lower()
            if (any(re.search(rf"^\s*{f}\s*:", head, re.M) for f in DATE_FIELDS)
                    or _EVENT_MARKUP.search(text)):
                dated += 1
            if len(re.findall(r"\w+", text, flags=re.UNICODE)) < 120:
                short += 1
        if total > 200:
            break

    if not pages:
        return "catalog", tr("страниц не найдено, взят профиль по умолчанию")
    if dated / pages >= 0.4:
        return "events", tr("у {a0} из {a1} страниц есть дата события", a0=dated, a1=pages)
    # Датасет рядом — это каталог, даже если страниц мало и все они HTML:
    # демо-сайт из README получал «лендинги», и один `thin` превращался в восемь.
    if dataset:
        return "catalog", tr("рядом лежит датасет {a0}", a0=os.path.basename(dataset))
    if pages <= 40 and html / pages >= 0.6:
        # `product` устарел (снимается в 3.0): те же пороги и проверка типов страниц — `saas`.
        return "saas", tr("{a0} страниц, почти все собранный HTML — похоже на лендинги", a0=pages)
    if short / pages >= 0.5:
        return "ugc", tr("датасета нет, {a0} из {a1} страниц короткие — похоже на ленту", a0=short, a1=pages)
    return "catalog", tr("{a0} страниц без явных признаков другого типа", a0=pages)


# ── запись ────────────────────────────────────────────────────────────────────

def skills_source() -> str:
    """Каталог со скиллами внутри установленного пакета."""
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "skills")
    if os.path.isdir(here):
        return here
    # Запуск из исходников репозитория, где скиллы лежат на уровень выше.
    fallback = os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "skills")
    if os.path.isdir(fallback):
        return fallback
    raise SourceError(tr("не найден каталог скиллов внутри пакета — переустанови indexgap"))


def _inside(root: str, path: str) -> str:
    """
    Путь, в который можно писать: он лежит внутри проекта и не ссылка.

    Клонированный репозиторий может прислать вместо `.gitignore`, `AGENTS.md`
    или каталога `.claude` символическую ссылку на что угодно. Запись по ней
    меняет файл за пределами проекта — этого `init` не делает.
    """
    real_root = os.path.realpath(root)
    real = os.path.realpath(path)
    if os.path.islink(path) or not (real == real_root or real.startswith(real_root + os.sep)):
        raise SourceError(tr(
            "{a0} — символическая ссылка или ведёт за пределы проекта. Писать по "
            "ней не стал: убери ссылку или положи на её место обычный файл.",
            a0=os.path.relpath(path, root)))
    return path


_HOST = re.compile(r"^(?=.{1,253}$)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
                   r"(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+(?::\d{1,5})?$", re.I)


def install_skills(target_root: str) -> list:
    """
    Кладёт скиллы в `.claude/skills/<имя>/SKILL.md`.

    Скиллы перезаписываются всегда: это знание об инструменте, оно обновляется
    вместе с ним и не содержит ничего, что человек мог бы там настроить.

    Язык берётся тот же, что у остального вывода. Рядом с русским `SKILL.md`
    лежит `SKILL.en.md`; если перевода для языка нет, ставится русский —
    скилл на понятном агенту языке лучше, чем отсутствие скилла.
    """
    from .i18n import get_lang

    source = skills_source()
    lang = get_lang()
    written = []
    for name in sorted(os.listdir(source)):
        skill_file = os.path.join(source, name, "SKILL.md")
        if lang != "ru":
            localized = os.path.join(source, name, f"SKILL.{lang}.md")
            if os.path.isfile(localized):
                skill_file = localized
        if not os.path.isfile(skill_file):
            continue
        destination = os.path.join(target_root, SKILL_DIR, name)
        _inside(target_root, destination)
        os.makedirs(destination, exist_ok=True)
        shutil.copyfile(skill_file, _inside(target_root, os.path.join(destination, "SKILL.md")))
        written.append(os.path.join(SKILL_DIR, name, "SKILL.md"))
    if not written:
        raise SourceError(tr("в пакете не оказалось ни одного скилла"))
    return written


def stale_skills(project_root: str) -> list:
    """
    Скиллы indexgap в проекте, которые не совпадают ни с одним языком
    установленной версии: init положил их раньше, а пакет с тех пор обновился.
    """
    source = skills_source()
    stale = []
    base = os.path.join(project_root, SKILL_DIR)
    if not os.path.isdir(base):
        return stale
    for name in sorted(os.listdir(source)):
        mine = os.path.join(base, name, "SKILL.md")
        if not name.startswith("indexgap-") or not os.path.isfile(mine):
            continue
        try:
            with open(mine, "rb") as fh:
                have = fh.read()
        except OSError:
            continue
        current = []
        for candidate in sorted(os.listdir(os.path.join(source, name))):
            if candidate.startswith("SKILL") and candidate.endswith(".md"):
                with open(os.path.join(source, name, candidate), "rb") as fh:
                    current.append(fh.read())
        # Git на Windows меняет концы строк — сравниваем без них.
        norm = lambda b: b.replace(b"\r\n", b"\n")
        if norm(have) not in {norm(c) for c in current}:
            stale.append(name)
    return stale


def _config_path(root: str) -> str:
    for name in CONFIG_NAMES:
        path = os.path.join(root, name)
        if os.path.isfile(path):
            return path
    return os.path.join(root, CONFIG_NAME)


def write_config(root: str, detected: dict, force: bool = False,
                 explicit: dict = None) -> tuple:
    """
    Пишет `indexgap.json`. Существующий не трогает без `--force`:
    там могут быть пороги, подобранные под проект руками. Значения, названные
    флагом явно (`--site`, `--profile`…), вписываются в него поверх: иначе
    init печатал новый адрес, а в конфиге оставался прежний пустой.
    """
    path = _config_path(root)
    if os.path.isfile(path) and not force:
        changes = {k: v for k, v in (explicit or {}).items() if v}
        if not changes:
            return path, False
        try:
            with open(path, encoding="utf-8-sig") as fh:
                loaded = json.load(fh)
        except (OSError, ValueError):
            return path, False
        if not isinstance(loaded, dict):
            return path, False
        changed = [k for k, v in changes.items() if loaded.get(k) != v]
        if not changed:
            return path, False
        loaded.update(changes)
        with open(_inside(root, path), "w", encoding="utf-8") as fh:
            json.dump(loaded, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        return path, changed
    _inside(root, path)

    config = {
        "_comment": tr("Настройки этого проекта. Профиль задаёт пороги по типу контента; всё, что написано здесь явно, сильнее профиля. Ключ IndexNow сюда не пишется: он свой у каждого сайта."),
        "profile": detected["profile"],
        "site": detected["site"],
        # `pages` — путь к страницам. Раздел настроек текстовых проверок
        # называется `content`, и путать их нельзя: одно имя на две разные
        # вещи роняло проверку с непонятной ошибкой.
        "pages": detected["content"],
    }
    if detected.get("dataset"):
        config["dataset"] = detected["dataset"]
    config["checks"] = {}
    config["content"] = {}
    config["aeo"] = {}

    with open(path, "w", encoding="utf-8") as fh:
        json.dump(config, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return path, True


# Манифеста здесь нет намеренно: в нём записано, когда страница менялась и что
# уже отправлено. Спрятанный от git, он пропадал при каждой чистой сборке, и
# CI считал весь сайт новым при каждом деплое.
GITIGNORE_LINES = ("indexgap-check.html", "indexgap-check.json",
                   "indexgap-doctor.html", "indexgap-doctor.json", "indexgap-portfolio.html",
                   "indexgap-portfolio.json", "indexgap-cite.json",
                   # Наряды перезаписываются каждым прогоном: держать их
                   # в истории — значит хранить устаревшие задания.
                   "indexgap-briefs/")


def update_gitignore(root: str) -> bool:
    """Служебные файлы не должны уезжать в сборку статического генератора."""
    path = os.path.join(root, ".gitignore")
    existing = ""
    if os.path.isfile(path):
        try:
            existing, _ = read_text(path)
        except SourceError:
            existing = ""
    if GITIGNORE_MARK in existing:
        return _refresh_gitignore_block(root, path, existing)
    missing = [line for line in GITIGNORE_LINES if line not in existing]
    if not missing:
        return False
    block = "\n" + GITIGNORE_MARK + "\n" + "\n".join(missing) + "\n"
    with open(_inside(root, path), "a", encoding="utf-8") as fh:
        fh.write(block)
    return True


# Строки, которые прежние версии писали в блок, а теперь писать нельзя.
_GITIGNORE_DROPPED = (".indexgap-manifest.json",)


def _refresh_gitignore_block(root: str, path: str, existing: str) -> bool:
    """
    Блок `# indexgap` от старой версии: манифест публикации в нём спрятан от
    git (и CI считал сайт новым при каждом деплое), а новых отчётов нет.
    Правится только сам блок — до первой пустой строки после метки.
    """
    lines = existing.splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == GITIGNORE_MARK) \
        if any(line.strip() == GITIGNORE_MARK for line in lines) else -1
    if start < 0:
        return False
    end = start + 1
    while end < len(lines) and lines[end].strip():
        end += 1
    block = [line for line in lines[start + 1:end] if line.strip() not in _GITIGNORE_DROPPED]
    rest = lines[:start + 1] + lines[end:]
    missing = [line for line in GITIGNORE_LINES
               if line not in block and line not in rest]
    new_block = block + missing
    if new_block == lines[start + 1:end]:
        return False
    updated = lines[:start + 1] + new_block + lines[end:]
    with open(_inside(root, path), "w", encoding="utf-8") as fh:
        fh.write("\n".join(updated) + "\n")
    return True


def update_agents_md(root: str, detected: dict, create: bool = False) -> str:
    """
    Codex читает `AGENTS.md`, а не `.claude/skills`. Если файл в проекте есть,
    дописываем в него короткий блок с маркерами — чтобы обновлять и удалять
    его можно было машинально, не задевая остальное.
    """
    path = os.path.join(root, "AGENTS.md")
    if not os.path.isfile(path) and not create:
        return ""
    block = (
        tr("{a0}\n## SEO-конвейер\n\nВ проекте установлен indexgap. Профиль контента — `{a1}`, страницы в `{a2}`.\n\nПеред публикацией сгенерированных страниц:\n\n```bash\nindexgap check {a3} --site {a4}{a5}\n```\n\nПолные инструкции — в `.claude/skills/indexgap-*/SKILL.md`: разбор семантики (`indexgap-plan`), проверка перед публикацией (`indexgap-review`), sitemap и IndexNow (`indexgap-publish`), несколько сайтов сразу (`indexgap-portfolio`), ИИ-поиск и цитирование (`indexgap-cite`), что чинить по замеру (`indexgap-aeo-fix`), какие индексы красные и что делать сегодня (`indexgap-engines`).\n{a6}", a0=AGENTS_START, a1=detected['profile'], a2=detected['content'], a3=shlex.quote(detected['content'].replace(os.sep, '/')), a4=shlex.quote(detected['site']) if detected['site'] else tr('<адрес сайта>'), a5=' --dataset ' + shlex.quote(detected['dataset'].replace(os.sep, '/')) if detected.get('dataset') else '', a6=AGENTS_END)
    )
    updated = merged_block(_existing_text(path), block, AGENTS_START, AGENTS_END)
    with open(_inside(root, path), "w", encoding="utf-8") as fh:
        fh.write(updated)
    return path


def _existing_text(path: str) -> str:
    if not os.path.isfile(path):
        return ""
    try:
        text, _ = read_text(path)
    except SourceError:
        return ""
    return text


def merged_block(existing: str, block: str, start: str, end: str) -> str:
    """
    Текст файла с блоком между маркерами `start` и `end`.

    Блок уже есть — заменяется только он, всё до и после остаётся как было;
    нет — дописывается в конец через пустую строку. Блок обязан начинаться
    маркером `start` и кончаться маркером `end`: тогда второй прогон находит
    его и не дописывает копию. Чужой текст файла не трогается никогда.
    """
    if start in existing and end in existing.partition(start)[2]:
        head, _, rest = existing.partition(start)
        _, _, tail = rest.partition(end)
        return head + block + tail
    return (existing.rstrip() + "\n\n" + block + "\n") if existing.strip() else block + "\n"


def new_indexnow_key() -> str:
    """
    Новый ключ для ЭТОГО проекта.

    Ключ привязан к домену файлом в корне сайта. Взятый у соседнего проекта
    он гарантированно даёт 403, поэтому переносить его нельзя — только выдать
    новый. Секретом он не является: файл лежит на сайте открыто.
    """
    return secrets.token_hex(16)


def _given_path(root: str, value: str, flag: str, want_dir: bool) -> str:
    """
    Путь из флага: от каталога проекта, а если там его нет — от рабочего
    каталога. В конфиг пишется путь от проекта; опечатка — ошибка со словами.
    """
    if not value:
        return value
    test = os.path.isdir if want_dir else os.path.isfile
    for base in (root, os.getcwd()):
        candidate = os.path.normpath(os.path.join(base, value))
        if test(candidate):
            rel = os.path.relpath(candidate, root)
            if rel == ".":
                return "."
            if rel.split(os.sep)[0] == os.pardir:
                return candidate
            return os.path.join(".", rel)
    raise SourceError(tr("{a0} {a1}: такого {a2} нет ни в {a3}, ни в рабочем каталоге.",
                         a0=flag, a1=value,
                         a2=tr("каталога") if want_dir else tr("файла"), a3=root))


def run(root: str, site: str = "", content: str = "", profile: str = "",
        dataset: str = "", force: bool = False, agents: bool = False) -> dict:
    """Собирает всё вместе. Возвращает отчёт о том, что сделано и что понято."""
    root = os.path.abspath(root or ".")
    if not os.path.isdir(root):
        raise SourceError(tr("Каталога {a0} нет.", a0=root))

    # Что уже записано в indexgap.json, заново не угадывается: там может
    # стоять выбор, сделанный руками, а повторный `init` после `brief --write`
    # называл страницами каталог собственных нарядов.
    # Флаги проверяются до записи: неизвестный профиль, адрес без схемы и
    # несуществующий путь уходили в конфиг, и каждый следующий check падал.
    if profile:
        from .profiles import get as _profile
        _profile(profile)
        profile = profile.strip().lower()
    if site:
        from .core import check_site_url
        check_site_url(site)
    content = _given_path(root, content, "--content", True)
    dataset = _given_path(root, dataset, "--dataset", False)
    explicit = {"site": site, "pages": content, "dataset": dataset, "profile": profile}

    known = {}
    config_file = _config_path(root)
    if os.path.isfile(config_file) and not force:
        try:
            with open(config_file, encoding="utf-8-sig") as fh:
                loaded = json.load(fh)
            known = loaded if isinstance(loaded, dict) else {}
        except (OSError, ValueError, RecursionError):
            # ValueError — и не-JSON, и не UTF-8: битый конфиг не роняет init.
            known = {}
    content = content or str(known.get("pages") or "")
    site = site or str(known.get("site") or "")
    dataset = dataset or str(known.get("dataset") or "")
    saved_profile = "" if profile else str(known.get("profile") or "")

    detected_content = content or detect_content_dir(root)
    detected_dataset = dataset or detect_dataset(root)
    detected_profile, why = ((profile, tr("задан флагом")) if profile
                             else (saved_profile, tr("записан в {a0}",
                                                     a0=os.path.basename(config_file)))
                             if saved_profile
                             else detect_profile(root, detected_content, detected_dataset))
    detected = {
        "content": detected_content,
        "site": site or detect_site(root, detected_content),
        "dataset": detected_dataset,
        "profile": detected_profile,
        "profile_why": why,
        "content_guessed": not content,
        "site_guessed": not site,
    }

    skills = install_skills(root)
    config_path, config_written = write_config(root, detected, force, explicit)
    gitignore = update_gitignore(root)
    agents_path = update_agents_md(root, detected, create=agents)

    return {
        "root": root,
        "detected": detected,
        "skills": skills,
        "config": config_path,
        "config_written": config_written,
        "gitignore": gitignore,
        "agents": agents_path,
    }
