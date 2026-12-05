# -*- coding: utf-8 -*-
"""
Сигналы страницы: title, description, картинки, язык против письма.

Собрано из:
- test_129_g15.py — 1.29 (g15): title, description и картинки.
- test_130_media.py — 1.30 (media): картинки, которых нет в сборке, и тяжёлые data:-картинки.
- test_page_signals.py — Восемь проверок из разбора чужого списка в 232 приёма SEO: те, что считаются
- test_lang_script.py — `lang` против письма текста.
"""

import base64
import datetime
import json
import os
import shutil
import tempfile
import unittest

import language  # noqa: F401  — закрепляет русский язык вывода

from indexgap import aeo, checks, cli, settings, signals, core
from indexgap.core import load_pages
from indexgap.signals import _title_h1_apart


# ============================================================================
# test_129_g15.py
#
# 1.29 (g15): title, description и картинки.
#
# * itemprop="description" в теле и второй пустой тег не заменяют описание
#   страницы;
# * дубли title без lang не делятся по «языку» из `/ca/`, `/de/`, `/pa/`;
# * title-h1-mismatch работает на русских title с «в», «с», «и»;
# * title из невидимых знаков — no-title;
# * ширина считается по East Asian Width: полноширинные знаки и 【】｜;
# * картинки после врезки <article> и декоративные role/aria-hidden;
# * heavy-images смотрит весь корень сборки и виден в --baseline;
# * заготовки шаблона и стоковые имена в alt;
# * имена моделей и мест — не «непереведённый alt»;
# * Markdown: примеры в блоках кода — не картинки, сырой <img> без alt — да.
# ============================================================================


SITE = "https://demo.example"
WORDS = " ".join(f"word{i} item{i} note{i}" for i in range(120))


def html(title="Plumbing services in the city", head="", body="", lang=' lang="en"'):
    return (f"<!doctype html><html{lang}><head><meta charset='utf-8'><title>{title}</title>"
            f"{head}</head><body>{body}<p>{WORDS}</p></body></html>")


DESC = ("<meta name='description' content='Find trusted local plumbers near you with "
        "prices, reviews and availability for every neighbourhood.'>")


class Site(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-129g15-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def write(self, rel, text, mode="w"):
        path = os.path.join(self.dir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, mode, **({} if "b" in mode else {"encoding": "utf-8"})) as fh:
            fh.write(text)

    def pages(self):
        pages, _ = load_pages(self.dir, SITE)
        return {p.url.replace(SITE, ""): p for p in pages}

    def codes(self, issues, url):
        return [i[2] for i in issues if i[1] == SITE + url]


class Description(Site):
    def test_body_microdata_does_not_replace_the_description(self):
        self.write("index.html", html(body="<div itemscope><meta itemprop='description' "
                                      "content='Widget'></div>"))
        p = self.pages()["/"]
        self.assertEqual(p.description, "")
        self.assertIn("no-description", self.codes(checks.technical_issues([p]), "/"))

    def test_microdata_keeps_the_head_description(self):
        self.write("index.html", html(head=DESC, body="<meta itemprop='description' content=''>"))
        self.assertTrue(self.pages()["/"].description.startswith("Find trusted"))

    def test_an_empty_second_tag_does_not_wipe_the_first(self):
        self.write("index.html", html(head=DESC + "<meta name='description' content=''>"))
        p = self.pages()["/"]
        self.assertTrue(p.description.startswith("Find trusted"))
        self.assertNotIn("no-description", self.codes(checks.technical_issues([p]), "/"))


class InvisibleTitle(Site):
    def test_zero_width_title_is_no_title(self):
        for title in ("&#8203;", "&#xFEFF;", "&shy;"):
            with self.subTest(title=title):
                self.write("index.html", html(title=title, head=DESC))
                codes = self.codes(checks.technical_issues(list(self.pages().values())), "/")
                self.assertIn("no-title", codes)
                self.assertNotIn("title-short", codes)


class StateCodes(Site):
    def test_state_prefixes_are_not_languages(self):
        for rel in ("", "ca/", "ny/", "de/", "pa/", "co/"):
            self.write(rel + "index.html", html(title="Plumbers near you - Example plumbing",
                                                head=DESC, lang=""))
        issues = checks.technical_issues(list(self.pages().values()))
        dupes = [i for i in issues if i[2] == "duplicate-title"]
        self.assertEqual(len(dupes), 6)
        self.assertEqual(len([i for i in issues if i[2] == "duplicate-description"]), 6)

    def test_real_translations_stay_apart(self):
        de = " ".join(["der Klempner und die Preise für das Haus sind nicht zu hoch"] * 8)
        en = " ".join(["the plumber and the prices for the house are not too high"] * 8)
        self.write("index.html", html(title="Example", body=f"<p>{en}</p>", lang=""))
        self.write("de/index.html", html(title="Example", body=f"<p>{de}</p>", lang=""))
        issues = checks.technical_issues(list(self.pages().values()))
        self.assertFalse([i for i in issues if i[2] == "duplicate-title"])


class TitleH1(unittest.TestCase):
    def test_one_letter_cyrillic_words(self):
        self.assertTrue(_title_h1_apart("Купить диван недорого в Москве", "Ремонт ноутбуков Samsung"))
        self.assertTrue(_title_h1_apart("Restaurants à Paris pas chers", "Location voitures Lyon aéroport"))

    def test_cjk_is_still_skipped(self):
        self.assertFalse(_title_h1_apart("東京の配管工 料金", "大阪 修理 案内"))


class Width(unittest.TestCase):
    def test_fullwidth_and_cjk_punctuation(self):
        self.assertEqual(settings.display_width("東京の配管工｜ＡＢＣ"), 20)
        self.assertEqual(settings.display_width("ＡＢＣ１２３"), 12)
        self.assertEqual(settings.display_width("【】、。"), 8)
        self.assertEqual(settings.display_width("\U00020000" * 3), 6)

    def test_latin_and_emoji_unchanged(self):
        self.assertEqual(settings.display_width("abcd"), 4)
        self.assertEqual(settings.display_width("泰国 Form"), 9)
        self.assertEqual(settings.display_width("ok \U0001F600"), 4)


class Images(Site):
    def test_images_after_an_inline_article(self):
        body = ("<header><div>logo</div></header><div><h1>Gallery</h1>"
                "<article class='review'><p>Great</p></article>"
                "<img src='/1.jpg'><img src='/2.jpg'><img src='/3.jpg'></div>")
        self.write("index.html", html(body=body))
        self.assertEqual(self.pages()["/"].blocks["img_no_alt"], 3)

    def test_footer_and_nav_images_still_skipped(self):
        body = ("<main><h1>A</h1><img src='/a.jpg' alt='A harbour at dawn'></main>"
                "<footer><img src='/f.jpg'></footer><nav><img src='/n.jpg'></nav>")
        self.write("index.html", html(body=body))
        self.assertEqual(self.pages()["/"].blocks["img_no_alt"], 0)

    def test_decorative_role_and_aria_hidden(self):
        body = "<main><h1>A</h1><img src='/1.png' role='presentation'><img src='/2.png' aria-hidden='true'></main>"
        self.write("index.html", html(body=body))
        p = self.pages()["/"]
        self.assertEqual(p.blocks["img_no_alt"], 0)
        self.assertNotIn("img-no-alt", [i[2] for i in aeo.check_extractable(p)])


class HeavyImages(Site):
    def test_sibling_asset_folder(self):
        for rel in ("guides/index.html", "guides/a/index.html"):
            self.write(rel, html(head=DESC))
        self.write("images/hero.jpg", b"\0" * (2 * 1024 * 1024), "wb")
        found = signals.heavy_images(list(self.pages().values()))
        self.assertEqual(len(found), 1)
        self.assertIn("images/hero.jpg", found[0][3])

    def test_a_new_heavy_file_is_new_in_the_baseline(self):
        self.write("index.html", html(head=DESC))
        self.write("img/a.jpg", b"\0" * (2 * 1024 * 1024), "wb")
        before = signals.heavy_images(list(self.pages().values()))
        old = [{"level": l, "url": u, "code": c, "message": str(m),
                "subject": list(m.subject)} for l, u, c, m in before]
        self.write("img/b.jpg", b"\0" * (3 * 1024 * 1024), "wb")
        after = signals.heavy_images(list(self.pages().values()))
        self.assertEqual(len(cli.compare_baseline(after, old)["new"]), 1)
        self.assertEqual(len(cli.compare_baseline(before, old)["new"]), 0)


class AltText(unittest.TestCase):
    def test_template_leftovers_and_stock_names(self):
        for alt in ("{{ city_name }}", "{alt}", "%alt%", "undefined", "null",
                    "shutterstock_123456789", "AdobeStock_123456789", "pexels-photo-1234567",
                    "image (1).png", "pic.jpg?w=400", "Screenshot 2024-01-01 at 10.00.00",
                    "Untitled design (3)", "Placeholder image", "product image", "-", "..."):
            with self.subTest(alt=alt):
                self.assertTrue(aeo._alt_is_filler(alt))

    def test_real_descriptions_pass(self):
        for alt in ("WP-500 thermal printer", "Node.js", "Vue.js logo", "Nan with her grandson",
                    "Plumber fixing a sink in Austin", "Red sofa in a bright living room"):
            with self.subTest(alt=alt):
                self.assertFalse(aeo._alt_is_filler(alt))

    def page(self, lang, alts):
        class P:
            url = SITE + "/x/"
        p = P()
        p.lang = lang
        p.alts = [(a, "/x.jpg") for a in alts]
        return p

    def test_model_names_are_not_untranslated(self):
        self.assertFalse(aeo.check_alt_text(self.page("ru", [
            "Apple iPhone 15 Pro Max 256GB Natural Titanium",
            "Samsung Galaxy S24 Ultra Titanium Black", "Google Pixel 8 Pro Obsidian"])))
        self.assertFalse(aeo.check_alt_text(self.page("en", [
            "Museum für Naturkunde", "Haus der Kulturen der Welt", "Gärten der Welt",
            "Platz der Republik"])))

    def test_an_english_sentence_on_a_russian_page_still_counts(self):
        found = aeo.check_alt_text(self.page("ru", [
            "Technician repairing a phone screen in our workshop",
            "Our service center building at night"]))
        self.assertEqual([i[2] for i in found], ["img-alt-language"])


class Markdown(Site):
    def test_fenced_examples_are_not_images(self):
        self.write("docs/images.md", "---\ntitle: Images in Markdown syntax\nlang: en\n---\n"
                   "# Images\n\n" + WORDS + "\n\n```markdown\n![](cat.png)\n![image](bird.png)\n```\n")
        p = self.pages()["/docs/images/"]
        self.assertEqual(p.blocks["img"], 0)
        self.assertEqual(p.alts, [])

    def test_raw_img_and_reference_images(self):
        self.write("docs/gallery.md", "---\ntitle: Gallery of the workshop\nlang: en\n---\n"
                   "# Gallery\n\n" + WORDS + "\n\n<img src=\"/a.jpg\">\n<img src=\"/b.jpg\" alt=\"Bench\">\n\n"
                   "![IMG_2034.jpg][ref]\n\n[ref]: /c.jpg\n")
        p = self.pages()["/docs/gallery/"]
        self.assertEqual(p.blocks["img_no_alt"], 1)
        self.assertEqual(p.blocks["img"], 3)
        self.assertIn("IMG_2034.jpg", [a for a, _ in p.alts])


# ============================================================================
# test_130_media.py
#
# 1.30 (media): картинки, которых нет в сборке, и тяжёлые data:-картинки.
#
# * broken-image: src, srcset, <picture><source>, poster и <link rel=icon>,
#   которых нет в сборке, — одна находка на страницу;
# * адрес считается как у ссылок: <base href>, %-кодирование, query;
# * чужой хост, data:, blob:, шаблоны и обработчики без расширения не в счёт;
# * /_next/image?url=… — проверяется исходник из параметра;
# * сборка без картинок сайта (.next/server/app) — без находок;
# * встроенные data:-картинки больше 1 МБ — в heavy-images, с адресом и весом.
# ============================================================================


def html_media130(body="", head="", title="Harbour guide"):
    return (f"<!doctype html><html lang='en'><head><meta charset='utf-8'><title>{title}</title>"
            f"{head}</head><body><main><h1>{title}</h1>{body}<p>{WORDS}</p></main></body></html>")


class SiteMedia130(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-130media-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.root = self.dir

    def write(self, rel, text, mode="w", root=None):
        path = os.path.join(root or self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, mode, **({} if "b" in mode else {"encoding": "utf-8"})) as fh:
            fh.write(text)

    def image(self, rel, root=None):
        self.write(rel, b"\x89PNG\r\n\x1a\n" + b"\0" * 64, "wb", root)

    def load(self, root=None, site=SITE):
        return load_pages(root or self.root, site)

    def broken(self, root=None, site=SITE):
        pages, _ = self.load(root, site)
        return {i[1].replace(site, ""): i for i in checks.broken_image_issues(pages)}


class BrokenImage(SiteMedia130):
    def test_every_image_attribute_is_checked(self):
        self.image("img/logo.png")
        self.write("index.html", html_media130('<img src="/img/logo.png" alt="Logo">'))
        self.write("a/index.html", html_media130(
            '<img src="/img/missing-hero.jpg" srcset="/img/missing-800.jpg 800w, '
            '/img/logo.png 1600w" alt="Harbour at dawn">'
            '<picture><source srcset="/img/gone.avif 1x, /img/gone2.avif 2x" '
            'type="image/avif"><img src="/img/logo.png" alt="Logo"></picture>'
            '<video poster="/img/poster.jpg"></video>',
            head='<link rel="icon" href="/favicon-gone.ico">'))
        found = self.broken()
        self.assertEqual(sorted(found), ["/a/"])
        level, _url, code, message = found["/a/"]
        self.assertEqual((level, code), ("warning", "broken-image"))
        self.assertEqual(set(message.subject), {
            "/img/missing-hero.jpg", "/img/missing-800.jpg", "/img/gone.avif",
            "/img/gone2.avif", "/img/poster.jpg", "/favicon-gone.ico"})
        self.assertIn("/img/missing-hero.jpg", message)
        self.assertIn("ещё 3", message)
        self.assertNotIn("/img/logo.png", message)

    def test_resolved_like_links(self):
        self.image("img/my photo.jpg")
        self.image("img/a.jpg")
        self.image("sub/pic.png")
        self.write("index.html", html_media130(
            '<img src="/img/my%20photo.jpg" alt="x"><img src="/img/a.jpg?v=3#top" alt="x">'
            '<img src="//demo.example/img/a.jpg" alt="x">'))
        self.write("blog/post/index.html", html_media130('<img src="../../img/a.jpg" alt="x">'
                                                '<img src="../../img/nope.jpg" alt="x">'))
        self.write("b/index.html", html_media130('<img src="pic.png" alt="x">',
                                        head='<base href="/sub/">'))
        found = self.broken()
        self.assertEqual(sorted(found), ["/blog/post/"])
        self.assertEqual(found["/blog/post/"][3].subject, ("/img/nope.jpg",))

    def test_foreign_inline_and_templates_are_not_judged(self):
        self.image("img/a.jpg")
        self.write("index.html", html_media130(
            '<img src="https://cdn.other.example/a.jpg" alt="x">'
            '<img src="//cdn.other.example/b.jpg" alt="x">'
            '<img src="data:image/gif;base64,R0lGODlhAQABAAAAACw=" alt="x">'
            '<img src="blob:https://demo.example/123" alt="x">'
            '<img src="/img/{{ city }}.jpg" alt="x">'
            '<img src="/api/og?title=Harbour" alt="x">'
            '<img src="/img/gone.jpg" alt="x">'))
        found = self.broken()
        self.assertEqual(found["/"][3].subject, ("/img/gone.jpg",))

    def test_next_image_checks_its_source(self):
        self.image("img/a.jpg")
        self.write("index.html", html_media130(
            '<img src="/_next/image?url=%2Fimg%2Fa.jpg&w=640&q=75" alt="x">'
            '<img srcset="/_next/image?url=%2Fimg%2Fa.jpg&w=640 1x, '
            '/_next/image?url=%2Fimg%2Fa.jpg&w=1080 2x" alt="x">'
            '<img src="/_next/image?url=https%3A%2F%2Fcdn.other.example%2Fx.jpg&w=640" alt="x">'
            '<img src="/_next/image?w=640" alt="x">'))
        self.write("b/index.html", html_media130(
            '<img src="/_next/image?url=%2Fimg%2Fgone.jpg&w=640&q=75" alt="x">'))
        found = self.broken()
        self.assertEqual(sorted(found), ["/b/"])
        self.assertEqual(found["/b/"][3].subject, ("/img/gone.jpg",))

    def test_next_server_build_is_skipped(self):
        body = html_media130('<img src="/img/hero.jpg" alt="x"><img src="/_next/static/media/a.png" alt="x">')
        # Та же страница в обычной сборке — находка есть.
        static = os.path.join(self.dir, "out")
        self.image("img/logo.png", static)
        self.write("index.html", body, root=static)
        self.assertIn("/", self.broken(static))
        # В `.next/server/app` картинок из public/ нет и не должно быть.
        server = os.path.join(self.dir, "proj", ".next", "server", "app")
        self.image("logo.png", server)
        self.write("index.html", body, root=server)
        self.write("about.html", body, root=server)
        pages, problems = self.load(server)
        self.assertTrue(pages)
        self.assertEqual(checks.broken_image_issues(pages), [])
        self.assertFalse([p for p in problems if "картин" in p])
        # Скопированная куда-то: рядом со страницами их .rsc и .meta.
        copied = os.path.join(self.dir, "copied")
        self.image("logo.png", copied)
        self.write("index.html", body, root=copied)
        self.write("index.rsc", "1:I[]", root=copied)
        self.write("index.meta", "{}", root=copied)
        self.assertEqual(self.broken(copied), {})

    def test_html_only_build_gives_one_note(self):
        self.write("index.html", html_media130('<img src="/img/a.jpg" alt="x">'))
        self.write("b/index.html", html_media130('<img src="/img/b.jpg" alt="x">'))
        pages, problems = self.load()
        self.assertEqual(checks.broken_image_issues(pages), [])
        note = [p for p in problems if "/img/a.jpg" in p]
        self.assertEqual(len(note), 1)
        self.assertIn("/img/b.jpg", note[0])
        # Стоит картинке появиться — пропавшие отмечаются по страницам.
        self.image("img/a.jpg")
        self.assertEqual(sorted(self.broken()), ["/b/"])

    def test_outside_site_path_and_redirect_rules(self):
        self.image("img/a.jpg")
        self.write("_redirects", "/docs/media/* https://cdn.demo.example/:splat 301\n")
        self.write("index.html", html_media130('<img src="/docs/media/x.jpg" alt="x">'
                                      '<img src="/other/x.jpg" alt="x">'
                                      '<img src="/docs/img/gone.jpg" alt="x">'))
        found = self.broken(site=SITE + "/docs/")
        self.assertEqual([i[3].subject for i in found.values()], [("/docs/img/gone.jpg",)])

    def test_reported_by_run_all_with_baseline_subject(self):
        self.image("img/a.jpg")
        self.write("index.html", html_media130('<a href="/a/">a</a>'))
        self.write("a/index.html", html_media130('<a href="/">home</a><img src="/img/gone.jpg" alt="x">'))
        pages, _ = self.load()
        issues = checks.run_all(pages, SITE + "/")["issues"]
        mine = [i for i in issues if i[2] == "broken-image"]
        self.assertEqual([(i[0], i[1]) for i in mine], [("warning", SITE + "/a/")])
        self.assertIn("broken-image", checks.CODE_WEIGHT)
        old = [{"level": l, "url": u, "code": c, "message": str(m),
                "subject": list(getattr(m, "subject", ()))} for l, u, c, m in mine]
        self.assertEqual(cli.compare_baseline(mine, old)["new"], [])


class InlineImages(SiteMedia130):
    @staticmethod
    def data(kib, kind="jpeg"):
        return f"data:image/{kind};base64," + base64.b64encode(os.urandom(kib * 1024)).decode()

    def test_decoded_size(self):
        raw = os.urandom(1000)
        uri = "data:image/png;base64," + base64.b64encode(raw).decode()
        self.assertEqual(core.data_uri_bytes(uri), 1000)
        self.assertEqual(core.data_uri_bytes("data:image/svg+xml,%3Csvg%3E%3C/svg%3E"), 11)
        self.assertEqual(core.data_uri_bytes("data:text/plain;base64,QUJD"), 0)

    def test_heavy_inline_hero_is_named_with_its_size(self):
        self.write("index.html", html_media130('<img src="/img/a.png" alt="x">'))
        self.write("hero/index.html", html_media130(f'<img src="{self.data(1400)}" alt="Lake">'))
        # Иконки и спрайты по мелочи — тишина, даже если их много.
        icons = "".join(f'<img src="{self.data(8, "png")}" alt="">' for _ in range(40))
        self.write("icons/index.html", html_media130(
            icons + '<svg><use href="#i"></use></svg>'
            '<img src="data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22/%3E" alt="">'))
        found = signals.heavy_images(list(self.load()[0]))
        self.assertEqual(len(found), 1)
        level, url, code, message = found[0]
        self.assertEqual((level, url, code), ("info", "", "heavy-images"))
        self.assertIn("/hero/ (1.4 MB)", message)
        self.assertNotIn("/icons/", message)
        self.assertIn("/hero/", message.subject)

    def test_srcset_picture_and_style_backgrounds_add_up(self):
        self.write("index.html", html_media130(
            f'<picture><source srcset="{self.data(400, "webp")} 1x"><img src="{self.data(300)}" '
            f'srcset="{self.data(200)} 2x" alt="x"></picture>'
            f'<div style="background-image: url(\'{self.data(300)}\')">x</div>'))
        found = signals.heavy_images(list(self.load()[0]))
        self.assertEqual(len(found), 1)
        self.assertIn("/ (1.2 MB)", found[0][3])

    def test_files_and_inline_in_one_finding(self):
        self.write("img/big.jpg", b"\0" * (1100 * 1024), "wb")
        self.write("index.html", html_media130('<img src="/img/big.jpg" alt="x">'))
        self.write("hero/index.html", html_media130(f'<img src="{self.data(1200)}" alt="x">'))
        found = signals.heavy_images(list(self.load()[0]))
        self.assertEqual(len(found), 1)
        self.assertIn("img/big.jpg (1.1 MB)", found[0][3])
        self.assertIn("/hero/ (1.2 MB)", found[0][3])
        self.assertEqual(set(found[0][3].subject), {"img/big.jpg", "/hero/"})


# ============================================================================
# test_page_signals.py
#
# Восемь проверок из разбора чужого списка в 232 приёма SEO: те, что считаются
# по файлам сборки, без сети, и бьют по программным страницам.
#
# * JSON-LD называет цену или рейтинг, которых нет в видимом тексте;
# * раздел не ссылается на свои страницы — их находят только по sitemap;
# * в title или H1 устаревший год: «Лучшие сантехники 2024» в 2026-м;
# * title и H1 обещают разное;
# * нет og:title / og:image — ссылка в мессенджере без превью;
# * нет meta viewport — страница не для телефона;
# * HTML больше 2 МБ — Googlebot читает первые 2 МБ, хвост в индекс не идёт;
# * тяжёлые картинки в сборке.
# ============================================================================


SITE_PAGESIGNALS = "https://example.com"
TEXT = ("Plumbers in Austin fix leaks, unclog drains and install water heaters. Most "
        "visits take under two hours, and every job comes with a written quote first. ") * 3
YEAR = datetime.date.today().year


def html_pagesignals(title="Plumbers in Austin, TX", h1="Plumbers in Austin", body="", head="",
         viewport=True, og=True, jsonld=None):
    meta = ('<meta name="viewport" content="width=device-width, initial-scale=1">'
            if viewport else "")
    if og:
        meta += (f'<meta property="og:title" content="{title}">'
                 '<meta property="og:image" content="https://example.com/a.png">')
    ld = (f'<script type="application/ld+json">{json.dumps(jsonld)}</script>'
          if jsonld else "")
    return (f"<!doctype html><html lang=\"en\"><head><title>{title}</title>"
            f"<meta name=\"description\" content=\"Licensed plumbers in Austin for every job\">"
            f"{meta}{head}{ld}</head><body><main><h1>{h1}</h1><p>{TEXT}</p>{body}</main>"
            "</body></html>")


class SitePageSignals(unittest.TestCase):
    def build(self, files):
        root = tempfile.mkdtemp(prefix="indexgap-signals-")
        self.addCleanup(shutil.rmtree, root, True)
        for name, text in files.items():
            path = os.path.join(root, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            mode = "wb" if isinstance(text, bytes) else "w"
            with open(path, mode, **({} if isinstance(text, bytes) else {"encoding": "utf-8"})) as fh:
                fh.write(text)
        self.root = root
        return core.load_pages(root, SITE_PAGESIGNALS)[0]

    def issues(self, files):
        pages = self.build(files)
        return checks.run_all(pages, SITE_PAGESIGNALS + "/")["issues"] + aeo.run(pages)["issues"]

    def codes(self, files, url=None):
        return sorted({(i[0], i[2]) for i in self.issues(files)
                       if url is None or i[1] == SITE_PAGESIGNALS + url})


class JsonLd(SitePageSignals):
    def ld(self, price="1600", rating="4.6"):
        return {"@context": "https://schema.org", "@type": "LocalBusiness", "name": "Acme",
                "aggregateRating": {"@type": "AggregateRating", "ratingValue": rating,
                                    "reviewCount": "1801"},
                "makesOffer": {"@type": "Offer", "price": price, "priceCurrency": "USD"}}

    def test_a_price_the_page_does_not_show(self):
        page = html_pagesignals(body="<p>Rated 4.6 out of 5 across 1,801 reviews. From $1,900 per job.</p>",
                    jsonld=self.ld())
        self.assertIn(("warning", "jsonld-mismatch"), self.codes({"index.html": page}))

    def test_matching_values_in_any_spelling(self):
        page = html_pagesignals(body="<p>Rated 4,6 out of 5 across 1 801 reviews. From $1,600.00 per job.</p>",
                    jsonld=self.ld(price="1600.00"))
        self.assertNotIn(("warning", "jsonld-mismatch"), self.codes({"index.html": page}))

    def test_a_rating_the_page_does_not_show(self):
        page = html_pagesignals(body="<p>Rated 4.2 out of 5 across 1,801 reviews. From $1,600.</p>",
                    jsonld=self.ld())
        self.assertIn(("warning", "jsonld-mismatch"), self.codes({"index.html": page}))

    def test_price_spellings_from_real_shops(self):
        # $16<sup>99</sup>, раздельные центы, индийские и швейцарские разряды, «1.2K».
        cases = [("16.99", "<p>Only $16<sup>99</sup> today</p>"),
                 ("16.99", "<p>Only <span>$16</span><span>.99</span> today</p>"),
                 ("160000", "<p>Price ₹1,60,000 per year</p>"),
                 ("1600.00", "<p>Price CHF 1'600.00 per job</p>"),
                 ("1600", "<p>From $1.6k per job</p>")]
        for price, body in cases:
            with self.subTest(body=body):
                ld = {"@context": "https://schema.org", "@type": "Product", "name": "Acme",
                      "offers": {"@type": "Offer", "price": price, "priceCurrency": "USD"}}
                self.assertNotIn(("warning", "jsonld-mismatch"),
                                 self.codes({"index.html": html_pagesignals(body=body, jsonld=ld)}))

    def test_review_count_in_thousands(self):
        ld = {"@context": "https://schema.org", "@type": "Product", "name": "Acme",
              "aggregateRating": {"@type": "AggregateRating", "ratingValue": "4.8",
                                  "reviewCount": "1234"}}
        page = html_pagesignals(body="<p>Rated 4.8 from 1.2K reviews</p>", jsonld=ld)
        self.assertNotIn(("warning", "jsonld-mismatch"), self.codes({"index.html": page}))

    def test_a_price_written_with_its_currency_in_the_markup_is_still_checked(self):
        for price in ("$1,600", "1600 USD"):
            with self.subTest(price=price):
                ld = {"@context": "https://schema.org", "@type": "Product", "name": "Acme",
                      "offers": {"@type": "Offer", "price": price}}
                page = html_pagesignals(body="<p>From $1,500 per job</p>", jsonld=ld)
                self.assertIn(("warning", "jsonld-mismatch"), self.codes({"index.html": page}))

    def test_no_numbers_in_markup_is_fine(self):
        page = html_pagesignals(jsonld={"@context": "https://schema.org", "@type": "Article",
                            "headline": "Plumbers"})
        self.assertNotIn(("warning", "jsonld-mismatch"), self.codes({"index.html": page}))


class Hubs(SitePageSignals):
    def site(self, linked=("austin", "dallas", "houston"), extra=None):
        cities = ("austin", "dallas", "houston", "boston")
        files = {"index.html": html_pagesignals(body='<a href="/plumbing/">plumbing</a>'),
                 "plumbing/index.html": html_pagesignals(title="Plumbing in every city", h1="Plumbing",
                                             body="".join(f'<a href="/plumbing/{c}/">{c}</a>'
                                                          for c in linked))}
        for c in cities:
            files[f"plumbing/{c}/index.html"] = html_pagesignals(title=f"Plumbers in {c.title()}",
                                                     h1=f"Plumbers in {c.title()}",
                                                     body='<a href="/plumbing/">all</a>')
        files.update(extra or {})
        return files

    def test_a_section_page_that_misses_its_children(self):
        issues = [i for i in self.issues(self.site()) if i[2] == "hub-missing-links"]
        self.assertEqual([(i[0], i[1]) for i in issues], [("warning", SITE_PAGESIGNALS + "/plumbing/")])
        self.assertIn("/plumbing/boston", issues[0][3])

    def test_a_section_that_links_all_is_fine(self):
        files = self.site(linked=("austin", "dallas", "houston", "boston"))
        self.assertNotIn("hub-missing-links", [i[2] for i in self.issues(files)])

    def test_pagination_of_the_section_counts(self):
        files = self.site(extra={"plumbing/page/2/index.html": html_pagesignals(
            title="Plumbing page 2", h1="Plumbing",
            body='<a href="/plumbing/boston/">boston</a>')})
        self.assertNotIn("hub-missing-links", [i[2] for i in self.issues(files)])


class StaleYear(SitePageSignals):
    """
    Прошлый год в заголовке — находка шаблона, а не страницы.

    Одна страница с годом в заголовке неоднозначна: «2019 Honda Civic price»,
    «The Batman (2022) review», «Paris Olympics 2024» — о том годе и написаны.
    Забытый шаблон виден иначе: один и тот же прошлый год стоит в заголовках
    заметной доли страниц раздела.
    """

    CITIES = ("Austin", "Boston", "Dallas", "Denver", "Miami", "Tampa")

    def section(self, title, head="", n=6):
        return {f"plumbing/{c.lower()}/index.html": html_pagesignals(title=title.format(city=c),
                                                         h1=title.format(city=c), head=head)
                for c in self.CITIES[:n]}

    def stale(self, files):
        return [i for i in self.issues(files) if i[2] == "stale-year"]

    def test_a_template_with_last_years_title_is_one_finding(self):
        found = self.stale(self.section("Best plumbers in {city} %d | Acme" % (YEAR - 2)))
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0][0], "warning")
        self.assertIn(str(YEAR - 2), found[0][3])
        self.assertIn("6", found[0][3])

    def two_sections(self):
        files = self.section("Best plumbers in {city} %d | Acme" % (YEAR - 2))
        files.update({name.replace("plumbing/", "roofing/"): text
                      for name, text in list(files.items())})
        return files

    def test_the_finding_is_addressed_to_its_section(self):
        # Адрес был пустым у любого именованного раздела: его страницу искали
        # среди страниц раздела, а она лежит в корневом.
        self.assertEqual(sorted(i[1] for i in self.stale(self.two_sections())),
                         ["/plumbing/", "/roofing/"])

    def test_the_root_section_is_addressed_as_the_root(self):
        files = {f"{c.lower()}.html": html_pagesignals(title=f"Best plumbers in {c} {YEAR - 2}",
                                           h1=f"Best plumbers in {c} {YEAR - 2}")
                 for c in self.CITIES}
        self.assertEqual([i[1] for i in self.stale(files)], ["/"])
        # Раньше у корневого раздела адресом была главная, если она есть. Теперь
        # и он — раздел: находка не уходит в наряд на главную страницу.
        files["index.html"] = html_pagesignals(title="Plumbers by city", h1="Plumbers by city")
        self.assertEqual([i[1] for i in self.stale(files)], ["/"])

    def test_two_sections_are_told_apart_by_the_baseline(self):
        # С пустым адресом «один раздел починили, другой устарел» читалось как
        # «ничего не изменилось»: у обеих находок был один ключ.
        from indexgap import cli
        found = {i[1]: i for i in self.stale(self.two_sections())}
        old = [dict(zip(("level", "url", "code", "message"), found["/plumbing/"]))]
        diff = cli.compare_baseline([found["/roofing/"]], old)
        self.assertEqual([i["url"] for i in diff["new"]], ["/roofing/"])
        self.assertEqual([i["url"] for i in diff["fixed"]], ["/plumbing/"])

    def test_one_section_can_be_accepted_by_path(self):
        kept, accepted = checks.apply_ignore(self.stale(self.two_sections()),
                                             {"stale-year": ["/plumbing/*"]}, SITE_PAGESIGNALS)
        self.assertEqual([i[1] for i in accepted], ["/plumbing/"])
        self.assertEqual([i[1] for i in kept], ["/roofing/"])

    def test_the_section_page_does_not_take_the_finding_with_it(self):
        # Находка — про шаблон раздела, а не про его страницу. С адресом этой
        # страницы она пропадала, стоило закрыть страницу от индекса: находки
        # о закрытых страницах отбрасываются.
        for head in ("", '<meta name="robots" content="noindex,follow">',
                     f'<link rel="canonical" href="{SITE_PAGESIGNALS}/">'):
            with self.subTest(head=head):
                files = self.section("Best plumbers in {city} %d | Acme" % (YEAR - 2))
                files["plumbing/index.html"] = html_pagesignals(title="Plumbers by city",
                                                    h1="Plumbers by city", head=head)
                self.assertEqual([i[1] for i in self.stale(files)], ["/plumbing/"])

    def test_old_publication_date_does_not_hide_a_stale_template(self):
        head = f'<meta property="article:published_time" content="{YEAR - 2}-03-01">'
        found = self.stale(self.section("Plumber prices in {city} %d" % (YEAR - 1), head=head))
        self.assertEqual(len(found), 1)

    def test_one_page_is_not_a_template(self):
        self.assertEqual(self.stale({"index.html": html_pagesignals(title=f"Best plumbers in Boston {YEAR - 2}")}), [])

    def test_years_that_differ_page_to_page_are_the_subject(self):
        files = {f"cars/m{i}/index.html": html_pagesignals(title=f"{YEAR - 1 - i} Honda Civic price and specs",
                                                h1=f"{YEAR - 1 - i} Honda Civic")
                 for i in range(6)}
        self.assertEqual(self.stale(files), [])

    def test_this_year_and_ranges_reaching_it(self):
        for title in ("Best plumbers in {city} %d" % YEAR,
                      "Best plumbers in {city} %d–%d" % (YEAR - 1, YEAR),
                      "Season %d/%s in {city}" % (YEAR - 1, str(YEAR)[2:]),
                      "Plumbing in {city} since %d" % (YEAR - 9)):
            with self.subTest(title=title):
                self.assertEqual(self.stale(self.section(title)), [])

    def test_dated_posts_about_their_own_year(self):
        y = YEAR - 3
        files = {f"blog/p{i}/index.html": html_pagesignals(title=f"Weekly report {y} #{i}", h1=f"Weekly report {y}",
                                               body=f'<time datetime="{y}-0{i + 1}-12">{y}</time>')
                 for i in range(6)}
        self.assertEqual(self.stale(files), [])


class TitleAndHeading(SitePageSignals):
    def test_a_logo_h1_in_the_header_is_not_the_heading(self):
        page = ("<!doctype html><html lang=\"en\"><head><title>Plumbers in Austin, TX</title>"
                "</head><body><header><h1><a href=\"/\">Acme</a></h1></header><main>"
                f"<h1>Plumbers in Austin</h1><p>{TEXT}</p></main></body></html>")
        self.assertNotIn(("info", "title-h1-mismatch"), self.codes({"index.html": page}))


    def test_title_and_h1_about_different_things(self):
        page = html_pagesignals(title="Emergency electricians in Dallas", h1="Garden furniture sale")
        self.assertIn(("info", "title-h1-mismatch"), self.codes({"index.html": page}))

    def test_an_article_prefix_is_the_same_word(self):
        # живой многоязычный каталог, /ar/guides: «أدلة» и «الأدلة».
        page = html_pagesignals(title="أدلة وأخبار تأشيرات تايلاند | Acme", h1="الأدلة والأخبار")
        self.assertNotIn(("info", "title-h1-mismatch"), self.codes({"index.html": page}))

    def test_brand_and_wording_differences_are_fine(self):
        page = html_pagesignals(title="Austin plumbers — Acme", h1="Plumbers in Austin, TX")
        self.assertNotIn(("info", "title-h1-mismatch"), self.codes({"index.html": page}))


class Previews(SitePageSignals):
    def test_missing_og_tags(self):
        self.assertIn(("info", "no-og"), self.codes({"index.html": html_pagesignals(og=False)}))
        self.assertNotIn(("info", "no-og"), self.codes({"index.html": html_pagesignals()}))

    def test_relative_og_image(self):
        page = html_pagesignals(og=False, head='<meta property="og:title" content="Plumbers">'
                                   '<meta property="og:image" content="/img/card.png">')
        self.assertIn(("info", "no-og"), self.codes({"index.html": page}))

    def test_thai_words_are_whole(self):
        self.assertEqual(core.tokenize("กรุงเทพมหานคร คือเมืองหลวง"),
                         ["กรุงเทพมหานคร", "คือเมืองหลวง"])

    def test_missing_viewport(self):
        self.assertIn(("warning", "no-viewport"), self.codes({"index.html": html_pagesignals(viewport=False)}))
        self.assertNotIn(("warning", "no-viewport"), self.codes({"index.html": html_pagesignals()}))

    def test_markdown_sources_are_not_judged(self):
        md = "---\ntitle: Plumbers in Austin\n---\n# Plumbers in Austin\n\n" + TEXT
        codes = [c for _, c in self.codes({"index.md": md})]
        self.assertNotIn("no-viewport", codes)
        self.assertNotIn("no-og", codes)


class Weight(SitePageSignals):
    def test_html_over_two_megabytes(self):
        big = html_pagesignals(body="<p>" + ("padding text " * 180000) + "</p>")
        self.assertGreater(len(big.encode()), 2 * 1024 * 1024)
        self.assertIn(("warning", "heavy-html"), self.codes({"index.html": big}))

    def test_an_ordinary_page_is_light(self):
        self.assertNotIn(("warning", "heavy-html"), self.codes({"index.html": html_pagesignals()}))

    def test_heavy_images_are_one_site_finding(self):
        files = {"index.html": html_pagesignals(body='<img src="/img/a.jpg" alt="a">'),
                 "img/a.jpg": b"\xff\xd8" + b"0" * (1100 * 1024),
                 "img/b.png": b"\x89PNG" + b"0" * (1300 * 1024),
                 "img/small.png": b"\x89PNG" + b"0" * 1000}
        found = [i for i in self.issues(files) if i[2] == "heavy-images"]
        self.assertEqual(len(found), 1)
        self.assertIn("2", found[0][3])
        self.assertIn("b.png", found[0][3])


# ============================================================================
# test_lang_script.py
#
# `lang` против письма текста.
#
# На прогоне по корпусу китайские страницы xitu объявляли `<html lang="en">`,
# а корейский блог — `en-US`. Поисковик и экранный диктор доверяют `lang`;
# hreflang и языковые пороги пакета тоже держатся за него. Когда текст почти
# целиком написан другим письмом, `lang` врёт — и об этом говорится.
# ============================================================================


SITE_LANGSCRIPT = "https://example.com"
ZH = "这个页面介绍如何在项目中使用组件，以及常见问题的解决方法。我们会一步一步说明配置过程。" * 6
KO = "이 글에서는 프로젝트에서 컴포넌트를 사용하는 방법과 자주 묻는 질문을 설명합니다. " * 6
JA = "このページでは、プロジェクトでコンポーネントを使う方法と、よくある質問を説明します。" * 6
RU = "На этой странице рассказано, как подключить компонент к проекту и что делать с ошибками. " * 4
EN = "This page explains how to add the component to a project and what to do about errors. " * 4


def html_langscript(text, lang="en", head="", main_extra="", nav=""):
    attr = f' lang="{lang}"' if lang is not None else ""
    return (f"<!doctype html><html{attr}><head><title>Страница</title>{head}</head><body>"
            f"<nav>{nav}</nav><main><h1>Заголовок</h1><p>{text}</p>{main_extra}</main>"
            "</body></html>")


class LangScript(unittest.TestCase):
    def pages(self, files):
        root = tempfile.mkdtemp(prefix="indexgap-lang-")
        self.addCleanup(shutil.rmtree, root, True)
        for name, text in files.items():
            path = os.path.join(root, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        return core.load_pages(root, SITE_LANGSCRIPT)[0]

    def found(self, text, **kw):
        pages = self.pages({"index.html": html_langscript(text, **kw)})
        return [i for i in signals.lang_script(pages) if i[2] == "lang-script-mismatch"]

    def test_chinese_text_declared_english(self):
        found = self.found(ZH, lang="en")
        self.assertEqual(len(found), 1)
        level, url, _, message = found[0]
        self.assertEqual((level, url), ("warning", SITE_LANGSCRIPT + "/"))
        self.assertIn("«en»", message)
        self.assertIn("иероглиф", message)

    def test_korean_text_declared_en_us(self):
        found = self.found(KO, lang="en-US")
        self.assertEqual(len(found), 1)
        self.assertIn("«en-US»", found[0][3])
        self.assertIn("хангыль", found[0][3])

    def test_cyrillic_text_declared_english(self):
        self.assertEqual(len(self.found(RU, lang="en")), 1)
        self.assertEqual(len(self.found(EN, lang="ru")), 1)

    def test_matching_lang_is_silent(self):
        self.assertEqual(self.found(ZH, lang="zh-CN"), [])
        self.assertEqual(self.found(KO, lang="ko"), [])
        self.assertEqual(self.found(JA, lang="ja"), [])
        self.assertEqual(self.found(RU, lang="ru"), [])
        self.assertEqual(self.found(EN, lang="en_GB"), [])

    def test_no_lang_is_not_judged(self):
        self.assertEqual(self.found(ZH, lang=None), [])
        self.assertEqual(self.found(ZH, lang=""), [])

    def test_a_language_with_two_scripts_is_not_judged(self):
        # Сербский пишут и кириллицей, и латиницей.
        self.assertEqual(self.found(EN, lang="sr"), [])
        self.assertEqual(self.found(RU, lang="sr"), [])
        # Явный подтег письма решает сам.
        self.assertEqual(len(self.found(RU, lang="sr-Latn")), 1)
        self.assertEqual(self.found(RU, lang="sr-Cyrl"), [])

    def test_bilingual_page_is_silent(self):
        self.assertEqual(self.found(RU + " " + EN, lang="en"), [])
        self.assertEqual(self.found(ZH[:120] + " " + EN, lang="en"), [])
        # Две половины подряд: длинный китайский текст, за ним английский.
        self.assertEqual(self.found(ZH * 20 + " " + EN * 20, lang="en"), [])
        self.assertEqual(len(self.found(ZH * 20, lang="en")), 1)

    def test_short_text_is_silent(self):
        self.assertEqual(self.found("这个页面介绍组件。", lang="en"), [])

    def test_code_samples_and_menu_do_not_count(self):
        code = "<pre><code>" + "const value = await fetchComponentList(options);\n" * 40 + "</code></pre>"
        menu = "".join(f'<a href="/p{i}/">Getting started with the component guide {i}</a>'
                       for i in range(40))
        self.assertEqual(self.found(RU, lang="ru", main_extra=code, nav=menu), [])
        self.assertEqual(self.found(ZH, lang="zh", main_extra=code, nav=menu), [])
        # Английский текст рядом с кодом на странице lang="zh" — не повод:
        # без прозы абзацами становится сам код.
        self.assertEqual(self.found("", lang="zh", main_extra=code), [])

    def test_reported_through_run_all_and_collapsible_as_template(self):
        files = {f"p{i}/index.html": html_langscript(ZH + str(i), lang="en") for i in range(3)}
        pages = self.pages(files)
        issues = checks.run_all(pages, SITE_LANGSCRIPT + "/")["issues"]
        self.assertEqual(sum(1 for i in issues if i[2] == "lang-script-mismatch"), 3)
        self.assertNotIn("lang-script-mismatch", checks.NOT_TEMPLATE_WIDE)
        self.assertIn("lang-script-mismatch", checks.CODE_WEIGHT)


if __name__ == "__main__":
    unittest.main()
