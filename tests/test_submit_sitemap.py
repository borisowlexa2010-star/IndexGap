# -*- coding: utf-8 -*-
"""
Sitemap: чтение в check/doctor, команда sitemap, манифест и публикация.

Собрано из:
- test_129_g09.py — 1.29 (g09): чтение sitemap в check/doctor и вывод команды sitemap.
- test_130_sitemap.py — 1.30 (sitemap): хэш содержимого, вердикт поисковика и сравнение в HTML.
- test_review_publish.py — Публикация: находки ревью десяти агентов перед публичным запуском.
"""

import hashlib
import json
import os
import pathlib
import re
import shutil
import tempfile
import unittest
from unittest import mock
import zipfile

import language  # noqa: F401  — закрепляет русский язык вывода
from helpers import run, write

from indexgap import doctor, publish, core, report, checks


# ============================================================================
# test_129_g09.py
#
# 1.29 (g09): чтение sitemap в check/doctor и вывод команды sitemap.
#
# * Индекс с диска не подменяет пропавший дочерний файл посторонним с тем же
#   именем и не ходит за ним в сеть.
# * Повтор дочернего файла в индексе — не «индекс ссылается сам на себя».
# * Недочитанный sitemap и нарушения протокола (предел 50 000, пространство
#   имён, относительные <loc>, lastmod, http/www вместо --site) попадают в
#   JSON и HTML, а не только в консоль.
# * sitemap не затирает чужой sitemap-N.xml, кодирует --public-prefix и хост
#   IDN, понимает unavailable_after с датой RFC 822 и предупреждает о правилах
#   хостинга, canonical-form, обвале числа адресов и robots.txt.
# ============================================================================


SITE = "https://demo.example"
NS = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'


def urlset(*locs, lastmod="", ns=NS):
    extra = f"<lastmod>{lastmod}</lastmod>" if lastmod else ""
    return (f"<urlset {ns}>" + "".join(f"<url><loc>{u}</loc>{extra}</url>" for u in locs)
            + "</urlset>")


def index(*locs):
    return f"<sitemapindex {NS}>" + "".join(
        f"<sitemap><loc>{u}</loc></sitemap>" for u in locs) + "</sitemapindex>"


def page(title, body="Plain words about a small example topic for readers.", head=""):
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<title>{title}</title>{head}</head>'
            f'<body><main><h1>{title}</h1><p>{body}</p></main></body></html>')


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-129g09-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def path(self, *parts):
        return os.path.join(self.dir, *parts)

    def site(self, root, paths):
        for p in paths:
            write(os.path.join(root, p.strip("/"), "index.html") if p != "/"
                  else os.path.join(root, "index.html"), page(f"Page {p}"))


class TestReadSitemapIndex(Base):
    def test_missing_child_is_not_replaced_by_a_same_named_file(self):
        write(self.path("en", "sitemap.xml"), urlset(f"{SITE}/en/a/"))
        write(self.path("sitemap.xml"), urlset(f"{SITE}/stale/"))
        source = self.path("sitemap_index.xml")
        write(source, index(f"{SITE}/en/sitemap.xml", f"{SITE}/de/sitemap.xml"))
        result = doctor.read_sitemap(source)
        self.assertEqual(result["urls"], [f"{SITE}/en/a/"])
        self.assertIn("de/sitemap.xml", result["error"])

    def test_unique_name_still_falls_back_to_the_flat_copy(self):
        write(self.path("pages.xml"), urlset(f"{SITE}/a/"))
        source = self.path("index.xml")
        write(source, index(f"{SITE}/maps/pages.xml"))
        result = doctor.read_sitemap(source)
        self.assertEqual(result["urls"], [f"{SITE}/a/"])
        self.assertEqual(result["error"], "")

    def test_local_index_never_fetches_a_missing_child(self):
        source = self.path("idx.xml")
        write(source, index("http://127.0.0.1:9/internal.xml"))
        with mock.patch("urllib.request.urlopen") as opened:
            result = doctor.read_sitemap(source)
        opened.assert_not_called()
        self.assertEqual(result["urls"], [])
        self.assertIn("internal.xml", result["error"])

    def test_child_listed_twice_is_not_a_loop(self):
        write(self.path("a.xml"), urlset(f"{SITE}/a/"))
        source = self.path("idx.xml")
        write(source, index(f"{SITE}/a.xml", f"{SITE}/a.xml"))
        result = doctor.read_sitemap(source)
        self.assertEqual(result["urls"], [f"{SITE}/a/"])
        self.assertEqual(result["error"], "")

    def test_child_shared_by_two_indexes_is_not_a_loop(self):
        write(self.path("a.xml"), urlset(f"{SITE}/a/"))
        write(self.path("i1.xml"), index(f"{SITE}/a.xml"))
        write(self.path("i2.xml"), index(f"{SITE}/a.xml"))
        source = self.path("top.xml")
        write(source, index(f"{SITE}/i1.xml", f"{SITE}/i2.xml"))
        result = doctor.read_sitemap(source)
        self.assertEqual(result["urls"], [f"{SITE}/a/"])
        self.assertEqual(result["error"], "")

    def test_a_real_loop_is_still_reported(self):
        write(self.path("i1.xml"), index(f"{SITE}/i2.xml"))
        write(self.path("i2.xml"), index(f"{SITE}/i1.xml"))
        result = doctor.read_sitemap(self.path("i1.xml"))
        self.assertIn("сам на себя", result["error"])


class TestProtocolWarnings(Base):
    def warnings(self, text):
        source = self.path("s.xml")
        write(source, text)
        result = doctor.read_sitemaps([source])
        self.assertEqual(result["errors"], [])
        return " ".join(result["warnings"])

    def test_a_valid_file_gives_no_warnings(self):
        locs = [f"{SITE}/p{i}/" for i in range(12)]
        self.assertEqual(self.warnings(urlset(*locs, lastmod="2026-01-05")), "")

    def test_over_the_url_limit(self):
        locs = [f"{SITE}/p{i}/" for i in range(doctor.MAX_SITEMAP_URLS + 1)]
        self.assertIn("предела протокола", self.warnings(urlset(*locs)))

    def test_relative_locs_are_named(self):
        self.assertIn("не полные адреса", self.warnings(urlset("/", "/about/")))

    def test_missing_or_old_namespace(self):
        self.assertIn("пространстве имён", self.warnings(urlset(f"{SITE}/", ns="")))
        old = 'xmlns="http://www.google.com/schemas/sitemap/0.84"'
        self.assertIn("пространстве имён", self.warnings(urlset(f"{SITE}/", ns=old)))
        https = 'xmlns="https://www.sitemaps.org/schemas/sitemap/0.9"'
        self.assertEqual(self.warnings(urlset(f"{SITE}/", ns=https)), "")

    def test_bad_and_future_lastmod(self):
        self.assertIn("не дата W3C", self.warnings(urlset(f"{SITE}/", lastmod="2031-13-45")))
        self.assertIn("в будущем", self.warnings(urlset(f"{SITE}/", lastmod="2999-01-01")))
        self.assertEqual(self.warnings(urlset(f"{SITE}/", lastmod="2024-05")), "")

    def test_one_build_timestamp_on_every_url(self):
        # С 1.31 это не заметка, а находка `lastmod-fake` (test_ai_sitechecks):
        # в заметках её больше нет, чтобы не сказать одно и то же дважды.
        locs = [f"{SITE}/p{i}/" for i in range(12)]
        source = self.path("s.xml")
        write(source, urlset(*locs, lastmod="2026-01-05T03:00:00+00:00"))
        sm = doctor.read_sitemaps([source])
        self.assertNotIn("время сборки", " ".join(sm["warnings"]))
        self.assertEqual([i[2] for i in doctor.fake_lastmod(sm)], ["lastmod-fake"])
        # Голая одинаковая дата бывает честной: сайт выложен в один день.
        write(source, urlset(*locs, lastmod="2026-01-05"))
        os.utime(source, (1767571200 + 86400 * 30,) * 2)
        sm = doctor.read_sitemaps([source])
        self.assertEqual(self.warnings(urlset(*locs, lastmod="2026-01-05")), "")
        self.assertEqual(doctor.fake_lastmod(sm), [])


class TestNotesReachTheReport(Base):
    def setUp(self):
        super().setUp()
        self.root = self.path("site")
        self.site(self.root, ["/", "/a/", "/b/"])
        self.out = self.path("out", "r.html")

    def json(self):
        with open(self.path("out", "r.json"), encoding="utf-8") as fh:
            return json.load(fh)

    def test_unread_child_is_in_check_json_and_html(self):
        write(self.path("sm", "a.xml"), urlset(f"{SITE}/", f"{SITE}/a/"))
        write(self.path("sm", "idx.xml"), index(f"{SITE}/a.xml", f"{SITE}/b.xml"))
        code, _ = run("check", self.root, "--site", SITE,
                      "--sitemap", self.path("sm", "idx.xml"), "--out", self.out)
        notes = " ".join(self.json()["notes"])
        self.assertIn("b.xml", notes)
        self.assertIn("не целиком", notes)
        with open(self.out, encoding="utf-8") as fh:
            self.assertIn("b.xml", fh.read())

    def test_unread_child_is_in_doctor_json(self):
        write(self.path("sm", "a.xml"), urlset(f"{SITE}/", f"{SITE}/a/"))
        write(self.path("sm", "idx.xml"), index(f"{SITE}/a.xml", f"{SITE}/b.xml"))
        run("doctor", self.root, "--site", SITE,
            "--sitemap", self.path("sm", "idx.xml"), "--out", self.out)
        self.assertIn("b.xml", " ".join(self.json()["notes"]))

    def test_http_www_sitemap_for_an_https_apex_site(self):
        write(self.path("sm", "s.xml"), urlset("http://www.demo.example/",
                                               "http://www.demo.example/a/",
                                               "http://www.demo.example/b/"))
        run("doctor", self.root, "--site", SITE,
            "--sitemap", self.path("sm", "s.xml"), "--out", self.out)
        self.assertIn("другой схеме или хосте", " ".join(self.json()["notes"]))

    def test_matching_sitemap_adds_no_sitemap_notes(self):
        write(self.path("sm", "s.xml"), urlset(f"{SITE}/", f"{SITE}/a/", f"{SITE}/b/"))
        run("doctor", self.root, "--site", SITE,
            "--sitemap", self.path("sm", "s.xml"), "--out", self.out)
        notes = " ".join(self.json()["notes"])
        self.assertNotIn("sitemap прочитан", notes)
        self.assertNotIn("другой схеме", notes)


class TestExpired(unittest.TestCase):
    def test_rfc_dates_with_commas(self):
        class P:
            meta = {}

        for robots in ("unavailable_after: Mon, 21 Sep 2020 15:00:00 GMT",
                       "unavailable_after: Monday, 21-Sep-2020 15:00:00 GMT",
                       "noindex, unavailable_after: 2020-09-21",
                       "unavailable_after: Mon, 21 Sep 2020 15:00:00 GMT, nofollow"):
            p = P()
            p.robots = robots
            self.assertTrue(publish.is_expired(p, today="2026-01-01"), robots)
        p = P()
        p.robots = "unavailable_after: Mon, 21 Sep 2099 15:00:00 GMT"
        self.assertFalse(publish.is_expired(p, today="2026-01-01"))


class TestSitemapCommand(Base):
    def test_foreign_shard_is_not_overwritten(self):
        root = self.path("big")
        with mock.patch.object(publish, "MAX_URLS_PER_FILE", 2):
            self.site(root, ["/", "/a/", "/b/"])
            foreign = '<?xml version="1.0"?>' + urlset("https://demo.example/news-1/")
            write(os.path.join(root, "sitemap-1.xml"), foreign)
            code, _ = run("sitemap", root, "--site", SITE)
            self.assertNotEqual(code, 0)
            with open(os.path.join(root, "sitemap-1.xml"), encoding="utf-8") as fh:
                self.assertEqual(fh.read(), foreign)
            self.assertFalse(os.path.exists(os.path.join(root, "sitemap.xml")))
            code, _ = run("sitemap", root, "--site", SITE, "--force")
            self.assertEqual(code, 0)

    def test_own_shards_are_rewritten_without_force(self):
        root = self.path("big")
        with mock.patch.object(publish, "MAX_URLS_PER_FILE", 2):
            self.site(root, ["/", "/a/", "/b/"])
            self.assertEqual(run("sitemap", root, "--site", SITE)[0], 0)
            self.assertEqual(run("sitemap", root, "--site", SITE)[0], 0)

    def test_public_prefix_is_encoded_and_full_urls_refused(self):
        root = self.path("big")
        with mock.patch.object(publish, "MAX_URLS_PER_FILE", 2):
            self.site(root, ["/", "/a/", "/b/"])
            code, _ = run("sitemap", root, "--site", SITE, "--out-dir", self.path("o1"),
                          "--public-prefix", "site maps/карта")
            self.assertEqual(code, 0)
            with open(self.path("o1", "sitemap.xml"), encoding="utf-8") as fh:
                text = fh.read()
            self.assertIn(f"{SITE}/site%20maps/%D0%BA%D0%B0%D1%80%D1%82%D0%B0/sitemap-1.xml",
                          text)
            code, _ = run("sitemap", root, "--site", SITE, "--out-dir", self.path("o2"),
                          "--public-prefix", "https://cdn.example/maps/")
            self.assertNotEqual(code, 0)
            self.assertFalse(os.path.exists(self.path("o2", "sitemap.xml")))

    def test_idn_host_is_punycode_in_loc(self):
        root = self.path("idn")
        self.site(root, ["/", "/кот/"])
        self.assertEqual(run("sitemap", root, "--site", "https://пример.example/")[0], 0)
        with open(os.path.join(root, "sitemap.xml"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("<loc>https://xn--e1afmkfd.example/</loc>", text)
        self.assertIn("https://xn--e1afmkfd.example/%D0%BA%D0%BE%D1%82/", text)
        self.assertNotIn("пример", text)

    def test_ascii_url_keeps_port_and_plain_hosts(self):
        self.assertEqual(publish.ascii_url("https://example.com/a/"), "https://example.com/a/")
        self.assertEqual(publish.ascii_url("https://пример.example:8080/a"),
                         "https://xn--e1afmkfd.example:8080/a")

    def test_host_redirect_rule_is_named(self):
        root = self.path("v")
        self.site(root, ["/", "/old/", "/new/"])
        write(os.path.join(root, "vercel.json"), json.dumps(
            {"redirects": [{"source": "/old/", "destination": "/new/", "permanent": True}]}))
        code, out = run("sitemap", root, "--site", SITE)
        self.assertEqual(code, 0)
        self.assertIn("правило хостинга", out)
        self.assertIn(f"{SITE}/old/", out)

    def test_plain_site_has_no_new_warnings(self):
        root = self.path("plain")
        self.site(root, ["/", "/a/", "/b/"])
        write(os.path.join(root, "robots.txt"), f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n")
        code, out = run("sitemap", root, "--site", SITE)
        self.assertEqual(code, 0)
        for text in ("правило хостинга", "canonical-form", "объявляет другой sitemap",
                     "в прошлый раз", "кода ответа"):
            self.assertNotIn(text, out)

    def test_robots_declares_another_sitemap(self):
        root = self.path("r")
        self.site(root, ["/", "/a/"])
        write(os.path.join(root, "robots.txt"),
              f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap_index.xml\n")
        code, out = run("sitemap", root, "--site", SITE)
        self.assertEqual(code, 0)
        self.assertIn("объявляет другой sitemap", out)

    def test_collapse_against_the_previous_run_is_named(self):
        root = self.path("c")
        paths = ["/", "/about/"] + [f"/rent/c{i}/" for i in range(6)]
        self.site(root, paths)
        self.assertEqual(run("sitemap", root, "--site", SITE)[0], 0)
        for p in paths[2:]:
            write(os.path.join(root, p.strip("/"), "index.html"),
                  page(f"Page {p}", head='<meta name="robots" content="noindex">'))
        code, out = run("sitemap", root, "--site", SITE)
        self.assertEqual(code, 0)
        self.assertIn("в прошлый раз было 8", out)

    def test_canonical_form_is_named(self):
        root = self.path("cf")
        self.site(root, ["/"])
        write(os.path.join(root, "c4", "index.html"),
              page("C4", head=f'<link rel="canonical" href="{SITE}/c4">'))
        code, out = run("sitemap", root, "--site", SITE)
        self.assertEqual(code, 0)
        self.assertIn("canonical-form", out)

    def test_unlinked_page_under_a_status_code_directory_is_named(self):
        root = self.path("e")
        self.site(root, ["/", "/http/404/"])
        code, out = run("sitemap", root, "--site", SITE)
        self.assertEqual(code, 0)
        self.assertIn("кода ответа", out)
        self.assertIn("/http/404/", out)


# ============================================================================
# test_130_sitemap.py
#
# 1.30 (sitemap): хэш содержимого, вердикт поисковика и сравнение в HTML.
#
# * хэш не видел знаков: $900 → €900, -5 → +5 и 1,500 → 1.500 не двигали
#   `lastmod` и не ставили страницу в очередь IndexNow. Версия 2 знаки видит,
#   а манифест со старыми хэшами переходит на неё молча — без нового `lastmod`
#   и без отправки всего сайта;
# * выгрузка, где поисковик называет все адреса не проиндексированными,
#   убирала шаг индекса из воронки: отчёт зеленел, а --baseline молчал;
# * HTML-отчёт doctor не показывал сравнения с прошлым прогоном.
# ============================================================================


SITE_SITEMAP130 = "https://example.com"
KEY = "0123456789abcdef0123456789abcdef"
TEXT = "Средняя аренда $900 в месяц, минимум -5 C, залог 1,500."


def html_page(title, body):
    return (f'<!doctype html><html lang="ru"><head><meta charset="utf-8">'
            f'<title>{title}</title></head>'
            f'<body><main><h1>{title}</h1><p>{body}</p></main></body></html>')


def legacy_hash(page):
    """Хэш версии 1 — как его писали пакеты до 1.30."""
    payload = "\x00".join([(page.title or "").strip(), (page.description or "").strip(),
                           " ".join(re.findall(r"\w+", (page.text or "").lower()))])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


class BaseSitemap130(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-130-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def path(self, *parts):
        return os.path.join(self.dir, *parts)


# ── #147: хэш содержимого версии 2 ─────────────────────────────────────────────

class TestHashSeesSigns(unittest.TestCase):
    def page(self, text):
        return core.Page(path="a.html", url=SITE_SITEMAP130 + "/a/", text=text, title="Цена")

    def test_currency_sign_and_decimal_changes_change_the_hash(self):
        base = self.page(TEXT).content_hash
        for changed in (TEXT.replace("$900", "€900"), TEXT.replace("-5", "+5"),
                        TEXT.replace("1,500", "1.500")):
            self.assertNotEqual(self.page(changed).content_hash, base, changed)

    def test_hash_carries_its_version(self):
        self.assertTrue(self.page(TEXT).content_hash.startswith("v2:"))

    def test_invisible_characters_and_spacing_do_not_change_it(self):
        base = self.page(TEXT).content_hash
        self.assertEqual(self.page(TEXT.replace("аренда", "арен­да")).content_hash, base)
        self.assertEqual(self.page(TEXT.replace(" ", "  \n")).content_hash, base)

    def test_legacy_hash_is_the_old_algorithm(self):
        page = self.page(TEXT)
        self.assertEqual(page.legacy_content_hash, legacy_hash(page))


class TestManifestUpgrade(BaseSitemap130):
    def pages(self, text):
        write(self.path("site", "index.html"), html_page("Главная", "Обычный текст главной."))
        write(self.path("site", "price", "index.html"), html_page("Цена", text))
        pages, _ = core.load_pages(self.path("site"), SITE_SITEMAP130)
        return pages

    def old_manifest(self, pages):
        """Манифест пакета до 1.30: хэши без версии, всё отправлено."""
        return {p.url: {"hash": legacy_hash(p), "lastmod": "2025-01-01",
                        "notified": legacy_hash(p)} for p in pages}

    def test_old_manifest_keeps_lastmod_and_queues_nothing(self):
        pages = self.pages(TEXT)
        manifest = self.old_manifest(pages)
        result = publish.build_sitemap(pages, self.path("out"), SITE_SITEMAP130, manifest=manifest,
                                       today="2026-11-27")
        with open(self.path("out", "sitemap.xml"), encoding="utf-8") as fh:
            xml = fh.read()
        self.assertNotIn("2026-11-27", xml)
        self.assertEqual(xml.count("<lastmod>2025-01-01</lastmod>"), 2)
        for p in pages:
            entry = result["manifest"][p.url]
            # Тихо переведено на новый хэш — и отметка об отправке тоже.
            self.assertEqual(entry["hash"], p.content_hash)
            self.assertEqual(entry["notified"], p.content_hash)
            self.assertEqual(entry["lastmod"], "2025-01-01")
        diff = publish.diff_changed(pages, manifest)
        self.assertEqual((diff["new"], diff["changed"]), ([], []))
        diff = publish.diff_changed(pages, result["manifest"])
        self.assertEqual((diff["new"], diff["changed"]), ([], []))

        # После перехода смена знака — уже изменение.
        changed = self.pages(TEXT.replace("$900", "€900"))
        again = publish.build_sitemap(changed, self.path("out"), SITE_SITEMAP130,
                                      manifest=result["manifest"], today="2026-11-28")
        price = SITE_SITEMAP130 + "/price/"
        self.assertEqual(again["manifest"][price]["lastmod"], "2026-11-28")
        self.assertEqual(again["manifest"][SITE_SITEMAP130 + "/"]["lastmod"], "2025-01-01")
        self.assertEqual(publish.diff_changed(changed, again["manifest"])["changed"], [price])

    def test_old_hash_that_no_longer_matches_is_a_real_change(self):
        pages = self.pages(TEXT)
        manifest = self.old_manifest(pages)
        price = SITE_SITEMAP130 + "/price/"
        reworded = self.pages(TEXT.replace("Средняя аренда", "Обычная аренда"))
        result = publish.build_sitemap(reworded, self.path("out"), SITE_SITEMAP130, manifest=manifest,
                                       today="2026-11-27")
        self.assertEqual(result["manifest"][price]["lastmod"], "2026-11-27")
        self.assertTrue(result["manifest"][price]["hash"].startswith("v2:"))
        # Отметка об отправке не переписана: страница ещё не отправлена.
        self.assertEqual(result["manifest"][price]["notified"], manifest[price]["notified"])
        self.assertEqual(publish.diff_changed(reworded, result["manifest"])["changed"], [price])

    def test_mark_notified_upgrades_matching_entries(self):
        pages = self.pages(TEXT)
        manifest = self.old_manifest(pages)
        out = publish.mark_notified(manifest, pages, [SITE_SITEMAP130 + "/price/"])
        for p in pages:
            self.assertEqual(out[p.url]["notified"], p.content_hash)
            self.assertTrue(out[p.url]["notified"].startswith("v2:"))

    def test_cli_sitemap_and_notify_on_an_old_manifest(self):
        pages = self.pages(TEXT)
        manifest_path = self.path("manifest.json")
        with open(manifest_path, "w", encoding="utf-8") as fh:
            json.dump(self.old_manifest(pages), fh)
        site = self.path("site")
        code, out = run("sitemap", site, "--site", SITE_SITEMAP130, "--manifest", manifest_path)
        self.assertEqual(code, 0, out)
        with open(os.path.join(site, "sitemap.xml"), encoding="utf-8") as fh:
            self.assertEqual(fh.read().count("2025-01-01"), 2)
        code, out = run("indexnow", "push", site, "--source", "manifest", "--site", SITE_SITEMAP130, "--key", KEY,
                        "--manifest", manifest_path)
        self.assertIn("Отправлять нечего", out)
        self.pages(TEXT.replace("-5", "+5"))
        code, out = run("indexnow", "push", site, "--source", "manifest", "--site", SITE_SITEMAP130, "--key", KEY,
                        "--manifest", manifest_path)
        self.assertIn(SITE_SITEMAP130 + "/price/", out)
        self.assertIn("Изменённых: 1", out)

    def test_notify_send_with_nothing_to_send_saves_the_upgrade(self):
        pages = self.pages(TEXT)
        manifest_path = self.path("manifest.json")
        with open(manifest_path, "w", encoding="utf-8") as fh:
            json.dump(self.old_manifest(pages), fh)
        code, out = run("indexnow", "push", self.path("site"), "--source", "manifest", "--site", SITE_SITEMAP130, "--key", KEY,
                        "--manifest", manifest_path, "--send")
        self.assertEqual(code, 0, out)
        with open(manifest_path, encoding="utf-8") as fh:
            saved = json.load(fh)
        self.assertTrue(all(saved[p.url]["notified"].startswith("v2:") for p in pages))


# ── #270: вердикт поисковика «не в индексе» ────────────────────────────────────

def page_sitemap130(slug):
    return core.Page(path=f"{slug}.html", url=f"{SITE_SITEMAP130}/{slug}/", text="текст " * 50,
                     title=slug)


REASON = "Crawled - currently not indexed"


class TestRejectedFunnel(unittest.TestCase):
    def setUp(self):
        self.pages = [page_sitemap130(s) for s in "abcdefg"]
        self.sitemap = [p.url for p in self.pages]

    def test_rejection_only_export_keeps_the_index_step(self):
        rejected = {"google": {f"{SITE_SITEMAP130}/{s}/": REASON for s in "abcd"}}
        f = doctor.funnel(self.pages, self.sitemap, rejected=rejected)
        step = [s for s in f["steps"] if s["id"] == "indexed"]
        self.assertEqual(len(step), 1)
        self.assertEqual((step[0]["lost"], step[0]["count"]), (4, 3))
        self.assertTrue(step[0]["partial"])
        self.assertTrue(f["has_index"])
        # Неназванные страницы потерянными не считаются.
        self.assertEqual(f["not_indexed"], [f"{SITE_SITEMAP130}/{s}/" for s in "abcd"])
        self.assertEqual(f["not_indexed_reasons"], {f"{SITE_SITEMAP130}/{s}/": REASON for s in "abcd"})
        self.assertTrue(any("ничего не говорит" in n for n in f["foreign"]), f["foreign"])

    def test_mixed_export_attaches_reasons_to_lost_pages(self):
        f = doctor.funnel(self.pages, self.sitemap, by_engine={"google": [f"{SITE_SITEMAP130}/a/"]},
                          rejected={"google": {f"{SITE_SITEMAP130}/b/": REASON}})
        self.assertEqual(f["not_indexed_reasons"], {f"{SITE_SITEMAP130}/b/": REASON})
        self.assertFalse(f["index_partial"])
        self.assertEqual(len(f["not_indexed"]), 6)

    def test_page_indexed_elsewhere_is_not_lost(self):
        f = doctor.funnel(self.pages, self.sitemap, by_engine={"bing": [f"{SITE_SITEMAP130}/a/"]},
                          rejected={"google": {f"{SITE_SITEMAP130}/a/": REASON}})
        self.assertNotIn(f"{SITE_SITEMAP130}/a/", f["not_indexed"])
        self.assertEqual(f["not_indexed_reasons"], {})

    def test_baseline_reports_the_rejected_pages_as_dropped(self):
        before = doctor.funnel(self.pages, self.sitemap,
                               by_engine={"google": [f"{SITE_SITEMAP130}/{s}/" for s in "abcd"]})
        after = doctor.funnel(self.pages, self.sitemap,
                              rejected={"google": {f"{SITE_SITEMAP130}/{s}/": REASON for s in "abcd"}})
        trend = doctor.compare_runs({"funnel": after}, {"funnel": before})
        self.assertEqual(trend["newly_not_indexed"], [f"{SITE_SITEMAP130}/{s}/" for s in "abcd"])
        self.assertEqual(trend["not_compared"], [])
        self.assertIsNone(trend["index_sources"])
        # «Не отклонено» и «в индексе» — разные счёты, их разница не движение.
        self.assertNotIn("indexed", [s["id"] for s in trend["steps"]])
        self.assertTrue(doctor.valid_run({"funnel": after}))

    def test_two_rejection_only_runs_do_not_invent_drops(self):
        one = doctor.funnel(self.pages, self.sitemap,
                            rejected={"google": {f"{SITE_SITEMAP130}/a/": REASON}})
        two = doctor.funnel(self.pages, self.sitemap,
                            rejected={"google": {f"{SITE_SITEMAP130}/{s}/": REASON for s in "ab"}})
        trend = doctor.compare_runs({"funnel": two}, {"funnel": one})
        self.assertEqual(trend["newly_not_indexed"], [])
        self.assertEqual(trend["recovered"], [])


class TestRejectedDoctor(BaseSitemap130):
    def setUp(self):
        super().setUp()
        for s in ("", "a", "b", "c", "d", "e"):
            write(self.path("site", s, "index.html"),
                  html_page(f"Страница {s or 'главная'}", "Текст страницы. " * 40))
        urls = [f"{SITE_SITEMAP130}/{s}/" if s else f"{SITE_SITEMAP130}/" for s in ("", "a", "b", "c", "d", "e")]
        write(self.path("sitemap.xml"),
              '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
              + "".join(f"<url><loc>{u}</loc></url>" for u in urls) + "</urlset>")
        self.listed = urls[1:5]
        write(self.path("run1.csv"), "URL,Coverage\n" + "".join(
            f"{u},Submitted and indexed\n" for u in self.listed))
        self.zip = self.path("example.com-Coverage-Drilldown-2026-11-10.zip")
        with zipfile.ZipFile(self.zip, "w") as archive:
            archive.writestr("Table.csv", "URL,Last crawled\n" + "".join(
                f"{u},2026-11-01\n" for u in self.listed))
            archive.writestr("Metadata.csv", f"Property,Value\nIssue,{REASON}\n")

    def doctor(self, gsc, out, *extra):
        return run("doctor", self.path("site"), "--site", SITE_SITEMAP130, "--sitemap",
                   self.path("sitemap.xml"), "--indexed", f"google={gsc}", "--out", out, *extra)

    def test_everything_rejected_is_lost_and_dropped(self):
        code, out = self.doctor(self.path("run1.csv"), self.path("r1.html"))
        self.assertEqual(code, 0, out)
        code, out = self.doctor(self.zip, self.path("r2.html"),
                                "--baseline", self.path("r1.json"))
        self.assertEqual(code, 0, out)
        self.assertIn("Выпали из индекса (4)", out)
        with open(self.path("r2.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        step = [s for s in data["funnel"]["steps"] if s["id"] == "indexed"][0]
        self.assertEqual(step["lost"], 4)
        self.assertEqual(sorted(data["funnel"]["not_indexed_reasons"]), sorted(self.listed))
        self.assertEqual(sorted(data["baseline"]["newly_not_indexed"]), sorted(self.listed))
        with open(self.path("r2.html"), encoding="utf-8") as fh:
            page_html = fh.read()
        self.assertIn(REASON, page_html)
        self.assertIn("Не отклонено поисковиком", page_html)


# ── #298: сравнение с прошлым прогоном в HTML ──────────────────────────────────

class TestTrendInHtml(BaseSitemap130):
    def test_doctor_html_shows_the_comparison(self):
        site = self.path("site")
        for s in ("", "a", "b"):
            write(os.path.join(site, s, "index.html"), html_page(f"Страница {s}", "Текст. " * 40))
        full = [f"{SITE_SITEMAP130}/", f"{SITE_SITEMAP130}/a/", f"{SITE_SITEMAP130}/b/"]
        for name, urls in (("sm1.xml", full), ("sm2.xml", full[:2])):
            write(self.path(name), '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                  + "".join(f"<url><loc>{u}</loc></url>" for u in urls) + "</urlset>")
        code, out = run("doctor", site, "--site", SITE_SITEMAP130, "--sitemap", self.path("sm1.xml"),
                        "--out", self.path("r1.html"))
        self.assertEqual(code, 0, out)
        code, out = run("doctor", site, "--site", SITE_SITEMAP130, "--sitemap", self.path("sm2.xml"),
                        "--baseline", self.path("r1.json"), "--out", self.path("r2.html"))
        self.assertEqual(code, 0, out)
        with open(self.path("r2.html"), encoding="utf-8") as fh:
            page_html = fh.read()
        self.assertIn("С прошлого прогона", page_html)
        self.assertIn("Выпали из sitemap (1)", page_html)
        self.assertIn(f"{SITE_SITEMAP130}/b/", page_html.split("С прошлого прогона", 1)[1])

    def test_lists_are_capped_and_notes_shown(self):
        urls = [f"{SITE_SITEMAP130}/p{i}/" for i in range(25)]
        trend = {"steps": [{"id": "in-sitemap", "name": "В sitemap", "before": 30,
                            "after": 5, "delta": -25}],
                 "newly_not_indexed": [], "recovered": [], "newly_off_sitemap": urls,
                 "back_in_sitemap": [f"{SITE_SITEMAP130}/x/"], "not_compared": ["index"],
                 "segments": {}, "ai_segments": {}, "bots": {}}
        got = report._trend_html(trend, "r1.json")
        self.assertIn("Выпали из sitemap (25)", got)
        self.assertIn("… и ещё 5", got)
        self.assertIn(f"{SITE_SITEMAP130}/p19/", got)
        self.assertNotIn(f"{SITE_SITEMAP130}/p20/", got)
        self.assertIn("Вернулись в sitemap (1)", got)
        self.assertIn("только в одном из прогонов", got)
        self.assertIn("-25", got)

    def test_quiet_trend_says_so(self):
        trend = {"steps": [], "not_compared": [], "segments": {}, "ai_segments": {},
                 "bots": {}}
        self.assertIn("Ничего не изменилось", report._trend_html(trend))


# ============================================================================
# test_review_publish.py
#
# Публикация: находки ревью десяти агентов перед публичным запуском.
#
# В sitemap и в очередь IndexNow попадало то, что страницей не является:
# `404.html`, заглушка-редирект, черновик Hugo с `draft: true`, запись Jekyll
# с `published: false`. Поисковику отправлялся адрес, по которому либо ничего
# нет, либо лежит недописанное.
# ============================================================================


SITE_REVIEWPUBLISH = "https://example.com"
TEXT_REVIEWPUBLISH = "<p>" + "слово " * 150 + "</p>"


def html(title, links=("/",)):
    anchors = "".join(f'<a href="{h}">ссылка</a>' for h in links)
    return (f"<html><head><title>{title} — страница сайта</title></head><body><main>"
            f"<h1>{title}</h1>{TEXT_REVIEWPUBLISH}{anchors}</main></body></html>")


def md(title, extra=""):
    return f"---\ntitle: {title}\n{extra}---\n\n# {title}\n\n" + "слово " * 150 + "\n"


class Fixture(unittest.TestCase):
    def pages(self, files):
        root = tempfile.mkdtemp(prefix="indexgap-pub-")
        self.addCleanup(shutil.rmtree, root, True)
        for rel, text in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        self.root = root
        return core.load_pages(root, SITE_REVIEWPUBLISH)[0]

    def sitemap(self, pages):
        out = tempfile.mkdtemp(prefix="indexgap-out-")
        self.addCleanup(shutil.rmtree, out, True)
        publish.build_sitemap(pages, out, SITE_REVIEWPUBLISH, today="2026-10-01")
        text = pathlib.Path(out, "sitemap.xml").read_text(encoding="utf-8")
        return sorted(u.replace(SITE_REVIEWPUBLISH, "") for u in
                      __import__("re").findall(r"<loc>([^<]+)</loc>", text))


class TestNotPages(Fixture):
    def test_error_page_404_html_is_not_a_page(self):
        pages = self.pages({
            "index.html": html("Главная", ["/a/"]),
            "a/index.html": html("Страница"),
            "404.html": html("Не найдено"),
            "500.html": html("Ошибка"),
            "_not-found.html": html("Не найдено"),
            "404/index.html": html("Не найдено"),
        })
        self.assertEqual(sorted(p.url.replace(SITE_REVIEWPUBLISH, "") for p in pages), ["/", "/a/"])
        result = checks.run_all(pages, SITE_REVIEWPUBLISH + "/")
        self.assertEqual([i for i in result["issues"] if i[2] == "orphan"], [])

    def test_a_page_about_error_404_is_still_a_page(self):
        pages = self.pages({"index.html": html("Главная", ["/blog/404-errors/"]),
                            "blog/404-errors/index.html": html("Про ошибку 404")})
        self.assertEqual(len(pages), 2)

    def test_sitemap_excludes_stubs_and_ssg_drafts(self):
        stub = ('<html><head><title>/a/</title><meta http-equiv="refresh" '
                'content="0; url=/a/"></head></html>')
        pages = self.pages({
            "index.md": md("Главная"),
            "a.md": md("Готовая"),
            "hugo-draft.md": md("Черновик Hugo", "draft: true\n"),
            "jekyll-off.md": md("Снято в Jekyll", "published: false\n"),
            "later.md": md("Отложенная", "publishDate: 2099-01-01\n"),
            "status-draft.md": md("Черновик по статусу", "status: draft\n"),
            "event.md": md("Будущее событие", "date: 2099-01-01\n"),
        })
        self.assertEqual(self.sitemap(pages), ["/", "/a/", "/event/"])
        queue = publish.diff_changed(pages, {})
        self.assertEqual(sorted(u.replace(SITE_REVIEWPUBLISH, "") for u in queue["new"]), ["/", "/a/", "/event/"])

        stubbed = self.pages({"index.html": html("Главная", ["/a/"]),
                              "a/index.html": html("Страница"), "old/index.html": stub})
        self.assertEqual(self.sitemap(stubbed), ["/", "/a/"])


class Cli(Fixture):
    def run_cli(self, argv, cwd=None):
        import contextlib, io
        from indexgap import cli
        out = io.StringIO()
        here = os.getcwd()
        os.chdir(cwd or here)
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                try:
                    code = cli.main(argv)
                except SystemExit as exc:
                    code = exc.code
        finally:
            os.chdir(here)
        return code, out.getvalue()

    def project(self):
        self.pages({"indexgap.json": '{"site": "https://example.com", "pages": "./content"}',
                    "content/index.md": md("Главная"), "content/a.md": md("Страница")})
        return self.root


class TestSitemapCommandReviewPublish(Cli):
    def test_a_foreign_sitemap_is_not_overwritten(self):
        """Все остальные команды записи по умолчанию ничего не пишут; `sitemap`
        молча заменял sitemap.xml, который написал не он."""
        root = self.project()
        mine = os.path.join(root, "content", "sitemap.xml")
        with open(mine, "w", encoding="utf-8") as fh:
            fh.write("<urlset><url><loc>https://example.com/hand-written.html</loc></url></urlset>")
        code, out = self.run_cli(["sitemap"], cwd=root)
        self.assertEqual(code, 2)
        self.assertIn("hand-written", pathlib.Path(mine).read_text(encoding="utf-8"))
        self.assertIn("--force", out)
        code, _ = self.run_cli(["sitemap", "--force"], cwd=root)
        self.assertEqual(code, 0)
        self.assertNotIn("hand-written", pathlib.Path(mine).read_text(encoding="utf-8"))
        # Свой файл переписывается без вопросов.
        self.assertEqual(self.run_cli(["sitemap"], cwd=root)[0], 0)

    def test_fresh_checkout_keeps_lastmod_and_queue(self):
        """Манифест лежит рядом с indexgap.json и не прячется от git: сборка в CI
        начинает с чистого каталога, и без манифеста каждая страница была бы
        «новой» при каждом деплое."""
        root = self.project()
        self.assertEqual(self.run_cli(["sitemap"], cwd=root)[0], 0)
        self.assertTrue(os.path.isfile(os.path.join(root, ".indexgap-manifest.json")))
        self.assertFalse(os.path.exists(os.path.join(root, "content", ".indexgap-manifest.json")))
        from indexgap import install
        self.assertNotIn(".indexgap-manifest.json", install.GITIGNORE_LINES)

    def test_a_missing_manifest_is_said_out_loud(self):
        root = self.project()
        _, out = self.run_cli(["sitemap"], cwd=root)
        self.assertIn("первый прогон", out)
        _, again = self.run_cli(["sitemap"], cwd=root)
        self.assertNotIn("первый прогон", again)

    def test_send_without_a_manifest_needs_a_word(self):
        from unittest import mock
        root = self.project()
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("сеть")), \
                mock.patch("urllib.request.OpenerDirector.open", side_effect=AssertionError("сеть")):
            code, out = self.run_cli(["indexnow", "push", "--source", "manifest", "--key", "k" * 32, "--send", "--offline"], cwd=root)
        self.assertEqual(code, 2)
        self.assertIn("--first", out)

    def test_an_old_manifest_beside_the_pages_is_still_found(self):
        root = self.project()
        old = os.path.join(root, "content", ".indexgap-manifest.json")
        with open(old, "w", encoding="utf-8") as fh:
            fh.write('{"_shards": ["sitemap.xml"]}')
        self.assertEqual(self.run_cli(["sitemap"], cwd=root)[0], 0)
        self.assertFalse(os.path.exists(os.path.join(root, ".indexgap-manifest.json")))


class TestFlatUrls(Fixture):
    def test_sitemap_uses_declared_html_url_for_flat_files(self):
        """`/about/` для `about.html` — 404 на GitHub Pages, S3 и обычном nginx."""
        pages = self.pages({
            "index.html": html("Главная", ["about.html"]),
            "about.html": html("О нас", ["index.html"]).replace(
                "<head>", '<head><link rel="canonical" href="https://example.com/about.html">'),
            "team.html": html("Команда", ["index.html"]),
        })
        # team.html без canonical и без ссылок — `team.html`: эта форма работает
        # на любом статическом хостинге, `/team/` — нет.
        self.assertEqual(self.sitemap(pages), ["/", "/about.html", "/team.html"])
        self.assertEqual([i for i in checks.run_all(pages, SITE_REVIEWPUBLISH + "/")["issues"]
                          if i[2] == "canonical-elsewhere"], [])


class TestIndexNowAnswers(unittest.TestCase):
    def submit(self, status=200, location=None):
        import urllib.error
        from unittest import mock

        class Opener:
            def open(self, request, timeout=None):
                if status >= 300:
                    raise urllib.error.HTTPError(request.full_url, status, "x",
                                                 {"Location": location or ""}, None)
                response = mock.MagicMock()
                response.status = status
                response.__enter__.return_value = response
                return response

        with mock.patch("urllib.request.build_opener", lambda *a: Opener()), \
                mock.patch("urllib.request.urlopen", side_effect=AssertionError("редирект пройден")):
            return publish.submit_indexnow([SITE_REVIEWPUBLISH + "/a/"], SITE_REVIEWPUBLISH, "k" * 32, dry_run=False)

    def test_redirected_post_is_not_acceptance(self):
        outcome = self.submit(302, "https://elsewhere.example/")
        self.assertEqual(outcome["accepted"], [])

    def test_202_is_accepted_and_called_pending(self):
        outcome = self.submit(202)
        self.assertEqual(outcome["accepted"], [SITE_REVIEWPUBLISH + "/a/"])
        self.assertTrue(outcome.get("pending"))

    def test_http_403_marks_nothing(self):
        self.assertEqual(self.submit(403)["accepted"], [])


class TestManifestSurvivesAnAddressForm(Fixture):
    def test_an_entry_under_the_old_form_of_the_address_is_still_the_page(self):
        """Адрес страницы стал таким, каким его объявляет canonical. Манифест,
        записанный прежней версией, хранит его со слэшем — и без сверки по
        ключу каждая страница после обновления считалась бы новой: сегодняшний
        `lastmod` и повторная отправка всего сайта."""
        pages = self.pages({
            "index.html": html("Главная", ["/a"]),
            "a/index.html": html("Страница").replace(
                "<head>", '<head><link rel="canonical" href="https://example.com/a">'),
        })
        page = next(p for p in pages if p.url.endswith("/a"))
        old = {SITE_REVIEWPUBLISH + "/a/": {"hash": page.content_hash, "lastmod": "2026-01-15",
                              "notified": page.content_hash},
               SITE_REVIEWPUBLISH + "/": {"hash": pages[0].content_hash, "lastmod": "2026-01-10",
                            "notified": pages[0].content_hash}}
        out = tempfile.mkdtemp(prefix="indexgap-out-")
        self.addCleanup(shutil.rmtree, out, True)
        result = publish.build_sitemap(pages, out, SITE_REVIEWPUBLISH, manifest=old, today="2026-10-01")
        text = pathlib.Path(out, "sitemap.xml").read_text(encoding="utf-8")
        self.assertIn("<loc>https://example.com/a</loc><lastmod>2026-01-15</lastmod>", text)
        self.assertNotIn(SITE_REVIEWPUBLISH + "/a/", result["manifest"])
        diff = publish.diff_changed(pages, old)
        self.assertEqual((diff["new"], diff["changed"], diff["removed"]), ([], [], []))


if __name__ == "__main__":
    unittest.main()
