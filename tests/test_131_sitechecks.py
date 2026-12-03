# -*- coding: utf-8 -*-
"""
1.31, проверки сайта для ИИ-поиска.

* Боты: YandexAdditional знаком и логам, и robots.txt; Google-Extended и
  Applebot-Extended — только имена в robots.txt.
* `ai-crawler-blocked`: Google-Extended — это ещё и ответы Gemini с опорой на
  источники (на AI Overviews не влияет), YandexAdditional — ответы Алисы AI;
  обе — «внимание», а не «инфо».
* `price-not-text`: страница цен по сегменту адреса, в исходном HTML которой
  нет ни одной цены. Цены узнаются так же, как в сверке фактов, на любом
  письме; пустую JS-оболочку называет только `js-shell`.
* `lastmod-fake`: у 90% адресов sitemap один lastmod — метка до секунды или
  день записи самого файла. Бывшая заметка doctor стала находкой и в `check`.
"""

import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from datetime import date
from unittest import mock

import language  # noqa: F401  — закрепляет русский язык вывода
from indexgap import aeo, checks, cli, content, crawlers, doctor, repair, report
from indexgap.core import load_page

SITE = "https://lumenly.example"
NS = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def html(title, body, head=""):
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<title>{title}</title>{head}</head><body>'
            f'<nav><a href="/">Lumenly</a> <a href="/pricing/">Pricing</a> '
            f'<a href="/blog/">Blog</a></nav>'
            f'<main>{body}</main></body></html>')


NO_PRICES = ("<h1>Plans and pricing</h1><p>Choose the plan that fits your team. Every plan "
             "includes unlimited projects, priority support and a 14-day trial.</p>"
             '<div id="plans"></div><script src="/plans.js"></script>')


def urlset(locs, stamps):
    rows = "".join(f"<url><loc>{u}</loc>" + (f"<lastmod>{s}</lastmod>" if s else "")
                   + "</url>" for u, s in zip(locs, stamps))
    return f"<urlset {NS}>{rows}</urlset>"


def run(*argv):
    with mock.patch.object(sys, "stdout", io.StringIO()) as printed:
        try:
            code = cli.main(list(argv))
        except SystemExit as exc:
            code = exc.code
    return code, printed.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-131site-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def path(self, *parts):
        return os.path.join(self.dir, *parts)

    def page(self, rel, text):
        target = self.path("site", *rel.strip("/").split("/"), "index.html") if rel != "/" \
            else self.path("site", "index.html")
        write(target, text)
        return load_page(target, self.path("site"), SITE)


# ── боты ──────────────────────────────────────────────────────────────────────

class TestBotList(unittest.TestCase):
    def test_every_named_bot_is_known(self):
        self.assertEqual(crawlers.identify(
            "Mozilla/5.0 (compatible; YandexAdditionalBot/3.0; +http://yandex.com/bots)")[:2],
            ("YandexAdditional", "Yandex"))
        for ua, name in (("Mozilla/5.0 ... Claude-User/1.0", "Claude-User"),
                         ("Mozilla/5.0 ... Perplexity-User/1.0", "Perplexity-User"),
                         ("meta-externalagent/1.1", "meta-externalagent")):
            self.assertEqual(crawlers.identify(ua)[0], name)
        # Robots-only: у них нет своего User-Agent, только имя в robots.txt.
        self.assertEqual(set(crawlers.ROBOTS_ONLY),
                         {"Google-Extended", "Applebot-Extended", "YandexAdditional"})
        for token in ("yandexadditional", "google-extended", "applebot-extended",
                      "meta-externalagent", "claude-user", "perplexity-user"):
            self.assertIn(token, aeo.AI_AGENTS)

    def test_yandex_additional_is_verified_by_dns(self):
        self.assertIn("YandexAdditional", crawlers.RDNS)


class TestCrawlerBlockedText(Base):
    def found(self, agent):
        robots = self.path("robots.txt")
        write(robots, f"User-agent: *\nAllow: /\n\nUser-agent: {agent}\nDisallow: /\n\n"
                      f"Sitemap: {SITE}/sitemap.xml\n")
        issues = aeo.check_robots(aeo.read_robots(robots))
        return [i for i in issues if i[2] == "ai-crawler-blocked"]

    def test_google_extended_is_gemini_grounding_too(self):
        (level, _, _, message), = self.found("Google-Extended")
        self.assertEqual(level, "warning")
        self.assertIn("grounding", message)
        self.assertIn("приложения Gemini", message)
        self.assertIn("AI Overviews не влияет", message)
        # Остальные уровни прежние: поиск — критично, обучение — справка.
        self.assertEqual(self.found("OAI-SearchBot")[0][0], "critical")
        self.assertEqual(self.found("GPTBot")[0][0], "info")
        self.assertEqual(self.found("Applebot-Extended")[0][0], "info")

    def test_yandex_additional_is_alice(self):
        (level, _, _, message), = self.found("YandexAdditional")
        self.assertEqual(level, "warning")
        self.assertIn("Алиса AI", message)
        self.assertIn("на поиск Яндекса не влияет", message)


# ── price-not-text ────────────────────────────────────────────────────────────

class TestPriceRecognition(unittest.TestCase):
    def test_prices_in_every_script(self):
        for text in ("Starter $29", "Pro 9.900 €", "الخطة ٩٩ دولار", "月額3万円",
                     "Тариф 1 990 ₽", "Plan S$35", "₹2,999 per seat", "99 zł",
                     "Team 29 / mo", "Бизнес — 490 в месяц", "from 12 USD"):
            self.assertTrue(content.has_price(text), text)

    def test_numbers_that_are_not_prices(self):
        for text in ("Plans for teams of 5", "Founded in 2019, 40 people",
                     "Support 24/7", "Free forever", "14-day trial"):
            self.assertFalse(content.has_price(text), text)


class TestPriceNotText(Base):
    def codes(self, page):
        return [i[2] for i in aeo.check_price_text(page)]

    def test_pricing_page_without_prices(self):
        page = self.page("/pricing/", html("Pricing — Lumenly", NO_PRICES))
        self.assertEqual(aeo.check_price_text(page)[0][:3],
                         ("warning", f"{SITE}/pricing/", "price-not-text"))

    def test_pricing_page_with_prices(self):
        page = self.page("/pricing/", html("Pricing — Lumenly",
                                           NO_PRICES + "<p>Team: $29 per user a month.</p>"))
        self.assertEqual(self.codes(page), [])

    def test_prices_written_in_other_scripts(self):
        for n, price in enumerate(("Pro — 9.900 €", "Pro — ٩٩ دولار", "Pro — 3万円",
                                   "Про — 1 990 ₽ в месяц")):
            page = self.page(f"/v{n}/pricing/", html("Pricing", NO_PRICES + f"<p>{price}</p>"))
            self.assertEqual(self.codes(page), [], price)

    def test_russian_and_compound_segments(self):
        for rel in ("/ru/тарифы/", "/ru/%D1%86%D0%B5%D0%BD%D1%8B/", "/plans-and-pricing/",
                    "/en/prices.html"):
            page = self.page(rel, html("Lumenly", NO_PRICES))
            page.url = SITE + rel
            self.assertEqual(self.codes(page), ["price-not-text"], rel)

    def test_not_a_pricing_page(self):
        for rel, title in (("/blog/how-we-set-prices/", "How we set prices"),
                           ("/blog/pricing/", "Posts about pricing"),
                           ("/docs/pricing/", "Pricing API"),
                           ("/pricing-calculator-guide/", "A guide"),
                           ("/plans/", "Floor plans of the Keystone tower")):
            page = self.page(rel, html(title, NO_PRICES.replace("Plans and pricing", title)))
            self.assertEqual(self.codes(page), [], rel)

    def test_plans_counts_when_the_page_talks_about_prices(self):
        page = self.page("/plans/", html("Plans and pricing — Lumenly", NO_PRICES))
        self.assertEqual(self.codes(page), ["price-not-text"])

    def test_js_shell_is_reported_once(self):
        write(self.path("site", "pricing", "index.html"),
              '<!doctype html><html><head><title>Pricing</title></head><body>'
              '<div id="root"></div><script type="module" src="/app.js"></script></body></html>')
        write(self.path("site", "index.html"), html("Lumenly", "<h1>Lumenly</h1><p>Home of "
              "Lumenly, a tool for small teams that keeps work in one place.</p>"))
        code, _ = run("check", self.path("site"), "--site", SITE,
                      "--out", self.path("out", "r.html"))
        with open(self.path("out", "r.json"), encoding="utf-8") as fh:
            codes = [(i["url"], i["code"]) for i in json.load(fh)["issues"]]
        self.assertIn((f"{SITE}/pricing/", "js-shell"), codes)
        self.assertNotIn((f"{SITE}/pricing/", "price-not-text"), codes)
        # Молчит она не потому, что адрес не узнан: это страница цен.
        shell = load_page(self.path("site", "pricing", "index.html"), self.path("site"), SITE)
        self.assertTrue(aeo.is_pricing_page(shell))

    def test_check_reports_it(self):
        write(self.path("site", "pricing", "index.html"), html("Pricing — Lumenly", NO_PRICES))
        write(self.path("site", "index.html"), html("Lumenly", "<h1>Lumenly</h1><p>Home of "
              "Lumenly, a tool for small teams that keeps work in one place.</p>"))
        code, out = run("check", self.path("site"), "--site", SITE,
                        "--out", self.path("out", "r.html"))
        with open(self.path("out", "r.json"), encoding="utf-8") as fh:
            found = [i for i in json.load(fh)["issues"] if i["code"] == "price-not-text"]
        self.assertEqual([(i["level"], i["url"]) for i in found],
                         [("warning", f"{SITE}/pricing/")])
        # --no-aeo выключает её вместе с остальными проверками машинной читаемости.
        self.assertIn("price-not-text", cli.AEO_CODES)


# ── lastmod-fake ──────────────────────────────────────────────────────────────

class TestFakeLastmod(Base):
    LOCS = [f"{SITE}/p{i}/" for i in range(20)]
    OLD = time.mktime((2026, 2, 10, 12, 0, 0, 0, 0, -1))

    def sitemap(self, stamps, mtime=None, name="sitemap.xml"):
        source = self.path(name)
        write(source, urlset(self.LOCS[:len(stamps)], stamps))
        if mtime is not None:
            os.utime(source, (mtime, mtime))
        return doctor.read_sitemaps([source])

    def test_one_timestamp_on_ninety_percent(self):
        stamps = ["2026-01-05T03:12:44+00:00"] * 18 + ["2025-11-02", "2025-10-01"]
        (level, where, code, message), = doctor.fake_lastmod(self.sitemap(stamps, self.OLD))
        self.assertEqual((level, where, code), ("warning", "sitemap.xml", "lastmod-fake"))
        self.assertIn("18 из 20", message)
        self.assertIn("2026-01-05T03:12:44+00:00", message)

    def test_below_ninety_percent_or_small_site(self):
        stamps = ["2026-01-05T03:12:44+00:00"] * 17 + ["2025-11-02"] * 3
        self.assertEqual(doctor.fake_lastmod(self.sitemap(stamps, self.OLD)), [])
        stamps = ["2026-01-05T03:12:44+00:00"] * 9
        self.assertEqual(doctor.fake_lastmod(self.sitemap(stamps, self.OLD)), [])

    def test_bare_date_only_on_the_build_day(self):
        # Тот же день, что и запись файла, — дата сборки.
        stamps = ["2026-02-10"] * 12
        (_, _, code, message), = doctor.fake_lastmod(self.sitemap(stamps, self.OLD))
        self.assertEqual(code, "lastmod-fake")
        self.assertIn("записан сам sitemap", message)
        # Другой день — сайт выложен за один день, это бывает честно.
        stamps = ["2026-01-05"] * 12
        self.assertEqual(doctor.fake_lastmod(self.sitemap(stamps, self.OLD)), [])
        # Полночь со временем — та же голая дата.
        stamps = ["2026-01-05T00:00:00+00:00"] * 12
        self.assertEqual(doctor.fake_lastmod(self.sitemap(stamps, self.OLD)), [])

    def test_remote_sitemap_stamped_with_the_day_it_is_read(self):
        today = date.today().isoformat()
        data = urlset(self.LOCS[:12], [today] * 12).encode("utf-8")
        sm = doctor.read_sitemaps([f"{SITE}/sitemap.xml"], fetcher=lambda source: data)
        (_, where, code, _), = doctor.fake_lastmod(sm)
        self.assertEqual((where, code), (f"{SITE}/sitemap.xml", "lastmod-fake"))

    def test_index_children_are_counted_together(self):
        write(self.path("a.xml"), urlset(self.LOCS[:6], ["2026-01-05T03:12:44Z"] * 6))
        write(self.path("b.xml"), urlset(self.LOCS[6:12], ["2026-01-05T03:12:44Z"] * 6))
        write(self.path("index.xml"), f"<sitemapindex {NS}><sitemap><loc>{SITE}/a.xml</loc>"
                                      f"</sitemap><sitemap><loc>{SITE}/b.xml</loc></sitemap>"
                                      "</sitemapindex>")
        sm = doctor.read_sitemaps([self.path("index.xml")])
        self.assertEqual([i[1:3] for i in doctor.fake_lastmod(sm)],
                         [("index.xml", "lastmod-fake")])

    def test_note_is_gone_from_sitemap_warnings(self):
        stamps = ["2026-01-05T03:12:44+00:00"] * 12
        self.assertEqual(self.sitemap(stamps, self.OLD)["warnings"], [])


class TestFakeLastmodInCommands(Base):
    def setUp(self):
        super().setUp()
        self.locs = [SITE + "/"] + [f"{SITE}/p{i}/" for i in range(11)]
        write(self.path("site", "index.html"),
              html("Lumenly", "<h1>Lumenly</h1><p>Home of Lumenly, a tool for small teams.</p>"
                   + "".join(f'<a href="/p{i}/">Page {i}</a> ' for i in range(11))))
        for i in range(11):
            write(self.path("site", f"p{i}", "index.html"),
                  html(f"Page {i} — Lumenly", f"<h1>Page {i}</h1><p>Words about topic {i} "
                       "for the readers of this small example site.</p>"))

    def json(self, name):
        with open(self.path("out", name), encoding="utf-8") as fh:
            return json.load(fh)

    def test_check_with_sitemap(self):
        source = self.path("sm.xml")
        write(source, urlset(self.locs, ["2026-01-05T03:12:44+00:00"] * 12))
        code, _ = run("check", self.path("site"), "--site", SITE, "--sitemap", source,
                      "--out", self.path("out", "r.html"))
        data = self.json("r.json")
        found = [(i["level"], i["url"]) for i in data["issues"] if i["code"] == "lastmod-fake"]
        self.assertEqual(found, [("warning", "sm.xml")])
        self.assertFalse(any("lastmod" in n for n in data["notes"]))
        with open(self.path("out", "r.html"), encoding="utf-8") as fh:
            self.assertIn("lastmod-fake", fh.read())

    def test_check_reads_the_build_sitemap(self):
        write(self.path("site", "sitemap.xml"),
              urlset(self.locs, ["2026-01-05T03:12:44+00:00"] * 12))
        code, _ = run("check", self.path("site"), "--site", SITE,
                      "--out", self.path("out", "r.html"))
        found = [i["url"] for i in self.json("r.json")["issues"] if i["code"] == "lastmod-fake"]
        self.assertEqual(found, ["sitemap.xml"])

    def test_doctor_turns_the_note_into_a_finding(self):
        source = self.path("sm.xml")
        write(source, urlset(self.locs, ["2026-01-05T03:12:44+00:00"] * 12))
        code, out = run("doctor", self.path("site"), "--site", SITE, "--sitemap", source,
                        "--out", self.path("out", "d.html"))
        self.assertEqual(code, 0)
        data = self.json("d.json")
        self.assertEqual([i["url"] for i in data["issues"] if i["code"] == "lastmod-fake"],
                         ["sm.xml"])
        self.assertFalse(any("lastmod" in n for n in data["notes"]))
        # В консоли — одной строкой, как печаталась заметка.
        self.assertEqual(out.count("<lastmod> 2026-01-05T03:12:44+00:00"), 1)

    def test_honest_sitemap_gives_nothing(self):
        source = self.path("sm.xml")
        write(source, urlset(self.locs, [f"2025-{m:02d}-01" for m in range(1, 13)]))
        run("check", self.path("site"), "--site", SITE, "--sitemap", source,
            "--out", self.path("out", "r.html"))
        self.assertFalse(any(i["code"] == "lastmod-fake" for i in self.json("r.json")["issues"]))
        self.assertEqual(doctor.fake_lastmod(doctor.read_sitemaps([source])), [])


class TestRegistration(unittest.TestCase):
    def test_new_codes_are_registered(self):
        for code in ("price-not-text", "lastmod-fake"):
            self.assertIn(code, checks.CODE_WEIGHT)
            self.assertIn(code, report.CODE_HELP)
            self.assertIn(code, repair.FIX)
        self.assertIn("lastmod-fake", repair.SITE_LEVEL)
        self.assertIn("price-not-text", checks.SHELL_DEPENDENT)


if __name__ == "__main__":
    unittest.main()
