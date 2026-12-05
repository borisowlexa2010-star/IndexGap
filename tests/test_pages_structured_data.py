# -*- coding: utf-8 -*-
"""
2.1, разметка, которой требует тип страницы: JobPosting на странице вакансии
(`job-markup-missing`), VideoObject на странице с плеером
(`video-markup-missing`), новостной sitemap издания (`news-sitemap`), условия
возврата и доставки у карточек товаров (`merchant-policy-missing`).
Справочник — indexgap/data/structured_data.json (документация Google, с датой).

Главное здесь — отсутствие ложных срабатываний: слово «видео» без плеера,
раздел «карьера» без вакансии, блог без новостей — не находки.

Сайты вымышленные (Lumenly на .example). Сеть выключена.
"""

import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import date, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import language  # noqa: F401,E402  — закрепляет русский язык вывода
import nonetwork  # noqa: F401,E402

from indexgap import checks, cli, doctor, findings, i18n, pagetypes, refdata, repair, report  # noqa: E402
from indexgap.core import Page  # noqa: E402

SITE = "https://lumenly.example"
FILL = " ".join(["Lumenly helps teams read their product data every day with clear "
                 "dashboards, alerts and short summaries for every role."] * 6)
CODES = ("job-markup-missing", "video-markup-missing", "news-sitemap", "merchant-policy-missing")
TODAY = date.today().isoformat()
LONG_AGO = (date.today() - timedelta(days=30)).isoformat()
NEXT_YEAR = (date.today() + timedelta(days=365)).isoformat()


def page(url, raw="", jsonld=(), text=FILL, title="Lumenly", links=()):
    return Page(path="x.html", url=SITE + url, title=title, text=text, raw=raw,
                headings=[(1, title)], jsonld=[json.dumps(x) for x in jsonld],
                links=[SITE + link for link in links])


def job(**extra):
    item = {"@context": "https://schema.org", "@type": "JobPosting",
            "title": "Data engineer", "description": "<p>Build pipelines.</p>",
            "datePosted": "2026-11-20",
            "hiringOrganization": {"@type": "Organization", "name": "Lumenly"},
            "jobLocation": {"@type": "Place", "address": {
                "@type": "PostalAddress", "addressLocality": "Berlin", "addressCountry": "DE"}}}
    item.update(extra)
    return {k: v for k, v in item.items() if v is not None}


def video(**extra):
    item = {"@context": "https://schema.org", "@type": "VideoObject", "name": "Lumenly tour",
            "thumbnailUrl": SITE + "/tour.jpg", "uploadDate": "2026-11-20T10:00:00+01:00",
            "embedUrl": "https://www.youtube.com/embed/abc123"}
    item.update(extra)
    return {k: v for k, v in item.items() if v is not None}


def codes(issues, code=None):
    return [(i[0], i[2]) for i in issues if code is None or i[2] == code]


# ── справочник и реестр ─────────────────────────────────────────────────────

class TestReference(unittest.TestCase):
    def test_data_names_google_docs_and_date(self):
        data = refdata.load("structured_data.json")
        self.assertRegex(data["date"], r"^\d{4}-\d{2}-\d{2}$")
        for key in ("job_posting", "video", "news_sitemap", "merchant_policy"):
            doc = data[key]["doc"]
            self.assertTrue(doc.startswith("https://developers.google.com/search/docs/"), key)
            self.assertIn(doc, data["source"], key)
        self.assertEqual(data["news_sitemap"]["max_per_file"], 1000)
        self.assertEqual(data["news_sitemap"]["max_age_days"], 2)
        self.assertEqual(set(data["video"]["required"]), {"name", "thumbnailurl", "uploaddate"})

    def test_codes_registered_in_one_family(self):
        for code in CODES:
            self.assertIn(code, checks.CODE_WEIGHT, code)
            self.assertIn(code, report.CODE_HELP, code)
            self.assertIn(code, repair.FIX, code)
            self.assertEqual(findings.family_of(code), "business", code)
            self.assertIn(code, pagetypes.CODES, code)
        self.assertIn("news-sitemap", repair.SITE_LEVEL)
        self.assertIn("merchant-policy-missing", repair.SITE_LEVEL)

    def test_help_and_fix_in_english(self):
        i18n.set_lang("en")
        try:
            for code in CODES:
                for text in (findings.get(code).help, findings.get(code).fix):
                    self.assertNotRegex(text, r"[А-Яа-яЁё]", code)
        finally:
            i18n.set_lang("ru")


# ── JobPosting ──────────────────────────────────────────────────────────────

class TestJobPosting(unittest.TestCase):
    def test_complete_posting_is_quiet(self):
        self.assertEqual(pagetypes._job_posting(page("/careers/data-engineer/",
                                                     jsonld=[job()])), [])

    def test_missing_required_properties(self):
        issues = pagetypes._job_posting(page("/careers/x/", jsonld=[
            job(hiringOrganization=None, jobLocation=None)]))
        self.assertEqual(codes(issues), [("warning", "job-markup-missing")])
        self.assertIn("hiringOrganization", issues[0][3])
        self.assertIn("jobLocation", issues[0][3])

    def test_remote_job_needs_requirements_and_telecommute(self):
        remote = job(jobLocation=None, jobLocationType="TELECOMMUTE",
                     applicantLocationRequirements={"@type": "Country", "name": "DE"})
        self.assertEqual(pagetypes._job_posting(page("/jobs/a/", jsonld=[remote])), [])
        half = job(jobLocation=None,
                   applicantLocationRequirements={"@type": "Country", "name": "DE"})
        issues = pagetypes._job_posting(page("/jobs/a/", jsonld=[half]))
        self.assertEqual(codes(issues), [("warning", "job-markup-missing")])
        self.assertIn("TELECOMMUTE", issues[0][3])

    def test_list_page_with_several_postings(self):
        graph = {"@context": "https://schema.org", "@graph": [job(), job(title="Designer")]}
        issues = pagetypes._job_posting(page("/careers/", jsonld=[graph]))
        self.assertEqual(codes(issues), [("warning", "job-markup-missing")])
        self.assertIn("одной вакансии", issues[0][3])

    def test_closed_job_needs_past_valid_through(self):
        text = FILL + " This position has been filled."
        issues = pagetypes._job_posting(page("/careers/a/", text=text,
                                             jsonld=[job(validThrough=NEXT_YEAR)]))
        self.assertEqual(codes(issues), [("warning", "job-markup-missing")])
        self.assertIn("validThrough", issues[0][3])
        self.assertEqual(pagetypes._job_posting(page("/careers/a/", text=text,
                                                     jsonld=[job(validThrough=LONG_AGO)])), [])
        # Открытая вакансия без validThrough — норма: Google просит его не ставить,
        # если срока нет.
        self.assertEqual(pagetypes._job_posting(page("/careers/a/", jsonld=[job()])), [])

    def test_job_page_without_markup(self):
        raw = '<a class="btn" href="/apply">Apply now</a>'
        issues = pagetypes._job_posting(page("/careers/data-engineer/", raw=raw))
        self.assertEqual(codes(issues), [("info", "job-markup-missing")])
        ats = '<a href="https://boards.greenhouse.io/lumenly/jobs/1">Bewerbung</a>'
        self.assertEqual(codes(pagetypes._job_posting(page("/karriere/data/", raw=ats))),
                         [("info", "job-markup-missing")])
        ru = '<button>Откликнуться</button>'
        self.assertEqual(codes(pagetypes._job_posting(page("/вакансии/аналитик/", raw=ru))),
                         [("info", "job-markup-missing")])

    def test_not_a_job_page(self):
        apply = '<a href="/apply">Apply now</a>'
        # Раздел «карьера» целиком — список, а не вакансия.
        self.assertEqual(pagetypes._job_posting(page("/careers/", raw=apply)), [])
        # Отдел со ссылками на свои вакансии — тоже список.
        self.assertEqual(pagetypes._job_posting(page(
            "/careers/engineering/", raw=apply,
            links=["/careers/engineering/data/", "/careers/engineering/web/"])), [])
        # Страница раздела без отклика — льготы, культура.
        self.assertEqual(pagetypes._job_posting(page("/careers/benefits/")), [])
        # Пост блога «мы нанимаем» — не вакансия.
        self.assertEqual(pagetypes._job_posting(page("/blog/we-are-hiring/", raw=apply)), [])
        micro = '<div itemscope itemtype="https://schema.org/JobPosting">' + apply + "</div>"
        self.assertEqual(pagetypes._job_posting(page("/careers/a/", raw=micro)), [])


# ── VideoObject ─────────────────────────────────────────────────────────────

class TestVideo(unittest.TestCase):
    def test_word_video_without_player_is_quiet(self):
        text = FILL + " Watch our video tour, video guide and video demo."
        raw = ('<p>Video tour</p><a href="https://www.youtube.com/watch?v=abc123">'
               'Watch the video on YouTube</a><img src="/video-thumb.jpg" alt="video">')
        self.assertEqual(pagetypes._video_object(page("/tour/", raw=raw, text=text)), [])

    def test_background_video_is_decoration(self):
        raw = '<video autoplay muted loop playsinline src="/hero.mp4"></video>'
        self.assertEqual(pagetypes._video_object(page("/", raw=raw)), [])

    def test_player_without_markup(self):
        iframe = '<iframe src="https://www.youtube-nocookie.com/embed/abc123"></iframe>'
        issues = pagetypes._video_object(page("/tour/", raw=iframe))
        self.assertEqual(codes(issues), [("info", "video-markup-missing")])
        self.assertIn("youtube-nocookie.com/embed/", issues[0][3])
        lazy = '<iframe data-src="https://player.vimeo.com/video/42" loading="lazy"></iframe>'
        self.assertEqual(codes(pagetypes._video_object(page("/tour/", raw=lazy))),
                         [("info", "video-markup-missing")])
        own = '<video controls preload="none"><source src="/tour.mp4"></video>'
        self.assertEqual(codes(pagetypes._video_object(page("/tour/", raw=own))),
                         [("info", "video-markup-missing")])
        # Карта или форма во фрейме — не видео.
        other = '<iframe src="https://www.google.com/maps/embed?pb=1"></iframe>'
        self.assertEqual(pagetypes._video_object(page("/contact/", raw=other)), [])

    def test_markup_required_and_recommended(self):
        iframe = '<iframe src="https://www.youtube.com/embed/abc123"></iframe>'
        self.assertEqual(pagetypes._video_object(page("/tour/", raw=iframe,
                                                      jsonld=[video()])), [])
        issues = pagetypes._video_object(page("/tour/", raw=iframe,
                                              jsonld=[video(thumbnailUrl=None)]))
        self.assertEqual(codes(issues), [("warning", "video-markup-missing")])
        self.assertIn("thumbnailUrl", issues[0][3])
        issues = pagetypes._video_object(page("/tour/", raw=iframe,
                                              jsonld=[video(embedUrl=None)]))
        self.assertEqual(codes(issues), [("info", "video-markup-missing")])
        self.assertIn("contentUrl", issues[0][3])

    def test_video_nested_in_article(self):
        article = {"@context": "https://schema.org", "@type": "Article", "headline": "Tour",
                   "video": video(uploadDate=None)}
        issues = pagetypes._video_object(page("/blog/tour/", jsonld=[article]))
        self.assertEqual(codes(issues), [("warning", "video-markup-missing")])
        self.assertIn("uploadDate", issues[0][3])

    def test_microdata_counts_as_markup(self):
        raw = ('<div itemscope itemtype="https://schema.org/VideoObject">'
               '<iframe src="https://www.youtube.com/embed/abc123"></iframe></div>')
        self.assertEqual(pagetypes._video_object(page("/tour/", raw=raw)), [])


# ── новостной sitemap ───────────────────────────────────────────────────────

NEWS_NS = 'xmlns:news="http://www.google.com/schemas/sitemap-news/0.9"'


def news_url(loc, name="Lumenly Daily", lang="en", when=TODAY, title="Story", extra=""):
    pub = ""
    if name is not None or lang is not None:
        pub = ("<news:publication>"
               + (f"<news:name>{name}</news:name>" if name is not None else "")
               + (f"<news:language>{lang}</news:language>" if lang is not None else "")
               + "</news:publication>")
    when = f"<news:publication_date>{when}</news:publication_date>" if when else ""
    return (f"<url><loc>{SITE}{loc}</loc><news:news>{pub}{when}"
            f"<news:title>{title}</news:title></news:news>{extra}</url>")


def urlset(*urls):
    return ('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/'
            f'schemas/sitemap/0.9" {NEWS_NS}>' + "".join(urls) + "</urlset>")


class NewsBase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-21news-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def write(self, name, text):
        path = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path


class TestNewsSitemap(NewsBase):
    def news_page(self):
        return page("/news/2026/storm/", jsonld=[{"@context": "https://schema.org",
                                                  "@type": "NewsArticle", "headline": "Storm"}])

    def test_reader_keeps_news_per_file(self):
        child = self.write("news.xml", urlset(news_url("/news/a/"), news_url("/news/b/")))
        index = self.write("index.xml", (
            '<?xml version="1.0"?><sitemapindex xmlns="http://www.sitemaps.org/schemas/'
            f'sitemap/0.9"><sitemap><loc>{child}</loc></sitemap></sitemapindex>'))
        sm = doctor.read_sitemaps([index])
        self.assertEqual(len(sm["news"]), 1)
        self.assertEqual([e["loc"] for e in sm["news"][0]["entries"]],
                         [SITE + "/news/a/", SITE + "/news/b/"])
        self.assertEqual(sm["news"][0]["entries"][0]["language"], "en")
        plain = self.write("plain.xml", urlset(f"<url><loc>{SITE}/a/</loc></url>"))
        self.assertEqual(doctor.read_sitemaps([plain])["news"], [])

    def test_valid_news_sitemap_is_quiet(self):
        path = self.write("news.xml", urlset(news_url("/news/a/"),
                                             news_url("/news/b/", lang="zh-cn"),
                                             news_url("/news/c/", when=TODAY + "T08:00:00+01:00")))
        sm = doctor.read_sitemaps([path])
        self.assertEqual(pagetypes._news_sitemap([self.news_page()], sm, "media"), [])

    def test_broken_rules_are_a_warning(self):
        path = self.write("news.xml", urlset(
            news_url("/news/a/", lang=None),
            news_url("/news/b/", lang="english"),
            news_url("/news/c/", when="05/12/2026"),
            news_url("/news/d/", extra="<news:news><news:title>x</news:title></news:news>")))
        issues = pagetypes._news_sitemap([], doctor.read_sitemaps([path]), "saas")
        self.assertEqual(codes(issues), [("warning", "news-sitemap")])
        text = issues[0][3]
        for part in ("news.xml", "<news:language>", "english", "05/12/2026",
                     "больше одного <news:news>"):
            self.assertIn(part, text)

    def test_more_than_1000_entries(self):
        path = self.write("news.xml", urlset(*(news_url(f"/news/{n}/") for n in range(1001))))
        issues = pagetypes._news_sitemap([], doctor.read_sitemaps([path]), "media")
        self.assertEqual(codes(issues), [("warning", "news-sitemap")])
        self.assertIn("1001", issues[0][3])

    def test_old_articles_are_info(self):
        path = self.write("news.xml", urlset(news_url("/news/a/"),
                                             news_url("/news/b/", when=LONG_AGO)))
        issues = pagetypes._news_sitemap([], doctor.read_sitemaps([path]), "media")
        self.assertEqual(codes(issues), [("info", "news-sitemap")])
        self.assertIn("двух дней", issues[0][3])

    def test_missing_news_sitemap_only_for_a_publisher(self):
        path = self.write("sitemap.xml", urlset(f"<url><loc>{SITE}/news/2026/storm/</loc></url>"))
        sm = doctor.read_sitemaps([path])
        issues = pagetypes._news_sitemap([self.news_page()], sm, "media")
        self.assertEqual(codes(issues), [("info", "news-sitemap")])
        self.assertEqual(issues[0][1], "")
        # Не издание, блог без новостей, sitemap не читался — молчим.
        self.assertEqual(pagetypes._news_sitemap([self.news_page()], sm, "saas"), [])
        blog = page("/blog/notes/", jsonld=[{"@context": "https://schema.org",
                                             "@type": "BlogPosting", "headline": "Notes"}])
        self.assertEqual(pagetypes._news_sitemap([blog], sm, "media"), [])
        self.assertEqual(pagetypes._news_sitemap([self.news_page()], None, "media"), [])

    def test_check_reads_a_news_sitemap_next_to_the_build(self):
        site = os.path.join(self.dir, "public")
        article = ('<!doctype html><html lang="en"><head><title>Storm over the bay</title>'
                   '<script type="application/ld+json">' + json.dumps({
                       "@context": "https://schema.org", "@type": "NewsArticle",
                       "headline": "Storm", "datePublished": TODAY,
                       "author": {"@type": "Person", "name": "A. Writer"}})
                   + f'</script></head><body><main><h1>Storm</h1><p>{FILL}</p></main>'
                   '</body></html>')
        self.write("public/news/storm/index.html", article)
        self.write("public/index.html", '<!doctype html><html lang="en"><head><title>Lumenly '
                   f'Daily</title></head><body><main><h1>Daily</h1><p>{FILL}</p>'
                   '<a href="/news/storm/">Storm</a></main></body></html>')
        self.write("public/sitemap.xml", urlset(f"<url><loc>{SITE}/</loc></url>",
                                                f"<url><loc>{SITE}/news/storm/</loc></url>"))
        out = os.path.join(self.dir, "r.html")
        argv = ["check", site, "--site", SITE, "--profile", "media", "--out", out,
                "--lang", "ru"]
        with mock.patch.object(sys, "stdout", io.StringIO()):
            try:
                cli.main(argv)
            except SystemExit:
                pass
        with open(os.path.join(self.dir, "r.json"), encoding="utf-8") as fh:
            found = [i for i in json.load(fh)["issues"] if i["code"] == "news-sitemap"]
        self.assertEqual([i["level"] for i in found], ["info"])
        # Отдельный news-sitemap.xml рядом со сборкой засчитывается.
        self.write("public/news-sitemap.xml", urlset(news_url("/news/storm/")))
        with mock.patch.object(sys, "stdout", io.StringIO()):
            try:
                cli.main(argv)
            except SystemExit:
                pass
        with open(os.path.join(self.dir, "r.json"), encoding="utf-8") as fh:
            found = [i for i in json.load(fh)["issues"] if i["code"] == "news-sitemap"]
        self.assertEqual(found, [])


# ── возврат и доставка ──────────────────────────────────────────────────────

def product(**offer_extra):
    offer = {"@type": "Offer", "price": "49.00", "priceCurrency": "EUR",
             "availability": "https://schema.org/InStock"}
    offer.update(offer_extra)
    return {"@context": "https://schema.org", "@type": "Product", "name": "Lamp",
            "image": SITE + "/lamp.jpg", "offers": offer}


STORE = {"@context": "https://schema.org", "@type": "OnlineStore", "name": "Lumenly",
         "hasMerchantReturnPolicy": {"@type": "MerchantReturnPolicy",
                                     "applicableCountry": "DE",
                                     "returnPolicyCategory":
                                         "https://schema.org/MerchantReturnFiniteReturnWindow",
                                     "merchantReturnDays": 30},
         "hasShippingService": {"@type": "ShippingService",
                                "shippingConditions": {"@type": "ShippingConditions"}}}


class TestMerchantPolicy(unittest.TestCase):
    def run_shop(self, *pages, expects=None):
        expects = expects or {"product": "warning"}
        result = pagetypes.run(list(pages), "ecommerce", expects, site=SITE)
        return [i for i in result["issues"] if i[2] == "merchant-policy-missing"]

    def test_no_policy_anywhere(self):
        issues = self.run_shop(page("/", jsonld=[{"@context": "https://schema.org",
                                                  "@type": "Organization", "name": "Lumenly"}]),
                               page("/products/lamp/", jsonld=[product()]),
                               page("/products/desk/", jsonld=[product()]))
        self.assertEqual(codes(issues), [("info", "merchant-policy-missing")])
        self.assertEqual(issues[0][1], "")
        self.assertIn("hasMerchantReturnPolicy", issues[0][3])
        self.assertIn("shippingDetails", issues[0][3])

    def test_organization_level_policy(self):
        self.assertEqual(self.run_shop(page("/", jsonld=[STORE]),
                                       page("/products/lamp/", jsonld=[product()])), [])

    def test_offer_level_policy(self):
        lamp = product(hasMerchantReturnPolicy={"@id": SITE + "/#returns"},
                       shippingDetails={"@type": "OfferShippingDetails",
                                        "hasShippingService": {"@id": SITE + "/#shipping"}})
        self.assertEqual(self.run_shop(page("/products/lamp/", jsonld=[lamp])), [])

    def test_only_shipping_missing(self):
        store = dict(STORE)
        store.pop("hasShippingService")
        issues = self.run_shop(page("/", jsonld=[store]),
                               page("/products/lamp/", jsonld=[product()]))
        self.assertEqual(codes(issues), [("info", "merchant-policy-missing")])
        self.assertNotIn("hasMerchantReturnPolicy)", issues[0][3])
        self.assertIn("shippingDetails", issues[0][3])

    def test_product_without_offer_is_left_to_product_markup(self):
        bare = {"@context": "https://schema.org", "@type": "Product", "name": "Lamp"}
        self.assertEqual(self.run_shop(page("/products/lamp/", jsonld=[bare])), [])

    def test_profile_without_products_does_not_judge(self):
        self.assertEqual(self.run_shop(page("/products/lamp/", jsonld=[product()]),
                                       expects={"pricing": "warning"}), [])


class TestEnglish(unittest.TestCase):
    def test_findings_in_english(self):
        i18n.set_lang("en")
        try:
            issues = []
            issues += pagetypes._job_posting(page("/careers/a/", raw="<a>Apply now</a>"))
            issues += pagetypes._job_posting(page("/careers/a/", jsonld=[job(title=None)]))
            issues += pagetypes._video_object(page("/t/", raw='<video controls src="/a.mp4">'))
            issues += TestMerchantPolicy().run_shop(page("/products/lamp/", jsonld=[product()]))
            self.assertEqual(len(issues), 4)
            for issue in issues:
                self.assertNotRegex(issue[3], r"[А-Яа-яЁё]", issue[2])
        finally:
            i18n.set_lang("ru")


if __name__ == "__main__":
    unittest.main()
