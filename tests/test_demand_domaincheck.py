# -*- coding: utf-8 -*-
"""
1.33, `indexgap domain-check`: домен перед покупкой.

* CDX API Wayback Machine: output=json, fl, filter=statuscode:200,
  collapse=timestamp:6, from/to, limit; снимки — в сыром виде (id_).
* Тема проекта из brand.json, indexgap.json или сборки → high/medium/low.
* Следы спама: дорвей, смена языка, парковка, казино/фарма вне ниши, PBN.
* Ссылки — только из выгрузки: поля API Ahrefs или domain,anchor,first_seen →
  spam-anchors, link-spike.
* Вердикт buy-and-build / redirect-only / skip и заметка о политике Google.
* Сеть — только с --fetch; в тестах она подменена, а соединения запрещены.
"""

import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода и запрещает сеть
from helpers import needs_repo_files
from indexgap import checks, cli, domaincheck as D, i18n, repair, report

ROOT = Path(__file__).resolve().parent.parent
CODES = ("domain-doorway", "domain-spam-terms", "domain-pbn", "domain-lang-change",
         "domain-parked", "domain-topic-low", "domain-archive-gap", "spam-anchors", "link-spike")

DOCS_EN = ("Our documentation software helps teams publish a knowledge base. Technical writing "
           "tools for editors, reviewers and support staff. Versioned docs with search, "
           "templates and an API reference that stays in sync with releases. Writers keep "
           "style guides close at hand, and publishing takes one click from the editor. "
           "Pricing is per seat, with a free plan for open source projects and students. "
           "Integrations cover Git, Slack and the issue tracker your team already uses. "
           "Customers say onboarding new writers became faster and reviews got shorter. "
           "Read the changelog to see what shipped this month in the documentation platform.")
DOCS_DE = ("Unsere Software für Dokumentation hilft Teams, eine Wissensdatenbank zu "
           "veröffentlichen. Die Werkzeuge für technische Redakteure sind einfach und es gibt "
           "auch Vorlagen. Das Team kann mit dem Editor arbeiten, und die Suche ist schnell. "
           "Die Preise sind pro Platz, und für Projekte mit offenem Quellcode ist es kostenlos. "
           "Wir haben eine Schnittstelle, die mit jeder Version aktualisiert wird, und sie ist "
           "für alle Kunden verfügbar. Nach dem Update ist die Arbeit noch einfacher geworden.")
CASINO = ("Play online casino slots and poker with a welcome bonus. Roulette tables and "
          "blackjack run all night, and the jackpot grows every hour. Betting on football is "
          "open in the sportsbook section, with fast payouts to cards and wallets.")
PARKED = "This domain is for sale. Buy this domain today through our broker."
GARDEN = ("Gardening tips for tomatoes and roses in a small backyard. Compost, watering "
          "schedules and pruning advice from a hobby gardener who grows herbs on a balcony. "
          "Seasonal planting calendars help beginners pick seeds, soil and pots for spring.")


def page(title, text, lang="en", extra=""):
    return (f"<!doctype html><html lang=\"{lang}\"><head><title>{title}</title></head>"
            f"<body><main><p>{text}</p>{extra}</main></body></html>")


def cdx(timestamps, domain="oldocs.example"):
    rows = [["timestamp", "original", "statuscode", "mimetype", "digest"]]
    rows += [[ts, f"http://{domain}/", "200", "text/html", "D" + ts] for ts in timestamps]
    return json.dumps(rows)


YEARS = ["20120105101010", "20130101101010", "20140101101010", "20150101101010",
         "20160101101010", "20170101101010", "20180101101010", "20190101101010"]


def run(*argv):
    with mock.patch.object(sys, "stdout", io.StringIO()) as out, \
            mock.patch.object(sys, "stderr", io.StringIO()) as err:
        try:
            code = cli.main(list(argv))
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue() + err.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-133dom-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.brand = self.write("brand.json", json.dumps({
            "brand": "Lumenly", "domain": "lumenly.example",
            "category_words": ["documentation software", "technical writing tools",
                               "knowledge base for teams", "docs publishing", "editor"]}))

    def write(self, name, text, mode="w"):
        path = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, mode, encoding=None if "b" in mode else "utf-8") as fh:
            fh.write(text)
        return path

    def archive(self, pages, domain="oldocs.example", stamps=None):
        """Сохранённый ответ CDX и снимки: pages — {timestamp: html}."""
        stamps = stamps or sorted(pages)
        self.write(f"arch/{domain}.json", cdx(stamps, domain))
        for ts, html in pages.items():
            self.write(f"arch/{domain}/{ts}.html", html)
        return os.path.join(self.dir, "arch")

    def check(self, *extra, domain="oldocs.example", project=None):
        code, out = run("domain-check", domain, "--project", project or self.brand,
                        "--cdx-file", os.path.join(self.dir, "arch"), "--json", *extra)
        self.assertEqual(code, 0, out)
        return json.loads(out)[0]

    def codes(self, result):
        return {f["code"] for f in result["findings"]}


# ── данные и запрос к CDX ────────────────────────────────────────────────────

class TestData(unittest.TestCase):
    def test_reference_file(self):
        data = D.load()
        self.assertTrue(data["source"])
        self.assertRegex(data["date"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertEqual(data["cdx_endpoint"], "https://web.archive.org/cdx/search/cdx")
        self.assertIn("{timestamp}id_/", data["snapshot_url"])
        self.assertEqual(data["policy_url"],
                         "https://developers.google.com/search/docs/essentials/"
                         "spam-policies#expired-domains")
        self.assertEqual(set(data["spam_terms"]), set(D.CATEGORIES))

    def test_cdx_url_parameters(self):
        url = D.cdx_url("oldocs.example", "2015", "2020")
        from urllib.parse import parse_qs, urlsplit
        query = parse_qs(urlsplit(url).query)
        self.assertEqual(query["url"], ["oldocs.example"])
        self.assertEqual(query["output"], ["json"])
        self.assertEqual(query["fl"], ["timestamp,original,statuscode,mimetype,digest"])
        self.assertEqual(query["filter"], ["statuscode:200", "mimetype:text/html"])
        self.assertEqual(query["collapse"], ["timestamp:6"])
        self.assertEqual(query["from"], ["2015"])
        self.assertEqual(query["to"], ["2020"])
        self.assertTrue(int(query["limit"][0]) > 0)

    def test_snapshot_url_is_raw(self):
        row = {"timestamp": "20150101000000", "original": "http://oldocs.example/"}
        self.assertEqual(D.snapshot_url(row),
                         "https://web.archive.org/web/20150101000000id_/http://oldocs.example/")

    def test_parse_cdx(self):
        self.assertEqual(D.parse_cdx(""), [])
        self.assertEqual(D.parse_cdx("[]"), [])
        rows = json.loads(cdx(["20150101000000", "20140101000000"]))
        rows.append(["20160101000000", "http://oldocs.example/", "404", "text/html", "x"])
        parsed = D.parse_cdx(json.dumps(rows))
        self.assertEqual([r["timestamp"] for r in parsed], ["20140101000000", "20150101000000"])
        with self.assertRaises(D.SourceError):
            D.parse_cdx("<html>")
        with self.assertRaises(D.SourceError):
            D.parse_cdx('[["urlkey"], ["x"]]')

    def test_history_and_gaps(self):
        rows = D.parse_cdx(cdx(["20100101000000", "20100601000000", "20130101000000"]))
        hist = D.history(rows, 12)
        self.assertEqual(hist["first"], "2010-01-01")
        self.assertEqual(hist["last"], "2013-01-01")
        self.assertEqual(hist["years"], {"2010": 2, "2013": 1})
        self.assertEqual(hist["gaps"], [{"from": "2010-06-01", "to": "2013-01-01", "months": 31}])

    def test_sample_spreads_over_history(self):
        rows = [{"timestamp": f"20{10 + i:02d}0101000000"} for i in range(30)]
        picked = D.sample(rows, 8)
        self.assertEqual(len(picked), 8)
        self.assertEqual(picked[0], rows[0])
        self.assertEqual(picked[-1], rows[-1])
        self.assertEqual(D.sample(rows[:3], 8), rows[:3])

    def test_domain_normalized(self):
        self.assertEqual(D.normalize_domain("https://www.OldDocs.example/path"), "olddocs.example")
        with self.assertRaises(D.SourceError):
            D.normalize_domain("not a domain")


# ── без сети ─────────────────────────────────────────────────────────────────

class TestNoNetwork(Base):
    def test_dry_run_prints_requests_only(self):
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("network")):
            code, out = run("domain-check", "oldocs.example", "--project", self.brand)
        self.assertEqual(code, 0, out)
        self.assertIn("Сеть не трогалась", out)
        self.assertIn("web.archive.org/cdx/search/cdx?url=oldocs.example&output=json", out)
        self.assertIn("filter=statuscode%3A200", out)

    def test_samples_range(self):
        code, out = run("domain-check", "oldocs.example", "--project", self.brand,
                        "--samples", "12")
        self.assertEqual(code, 2)
        self.assertIn("--samples", out)

    def test_bad_date(self):
        code, out = run("domain-check", "oldocs.example", "--project", self.brand,
                        "--from", "2015-01")
        self.assertEqual(code, 2)

    def test_empty_topic_is_an_error(self):
        empty = self.write("empty.json", json.dumps({"brand": "Lumenly"}))
        code, out = run("domain-check", "oldocs.example", "--project", empty)
        self.assertEqual(code, 2)
        self.assertIn("--topic", out)


# ── тема и вердикт ───────────────────────────────────────────────────────────

class TestVerdict(Base):
    def test_clean_on_topic_history_is_buy_and_build(self):
        self.archive({ts: page("Lumen docs — documentation software", DOCS_EN) for ts in YEARS})
        result = self.check()
        self.assertEqual(result["topic"]["level"], "high")
        self.assertEqual(result["verdict"], "buy-and-build")
        self.assertFalse(result["findings"])
        self.assertEqual(len(result["snapshots"]), 8)
        self.assertEqual(result["history"]["count"], 8)

    def test_unrelated_topic_is_skip(self):
        self.archive({ts: page("Green garden", GARDEN) for ts in YEARS})
        result = self.check()
        self.assertEqual(result["topic"]["level"], "low")
        self.assertIn("domain-topic-low", self.codes(result))
        self.assertEqual(result["verdict"], "skip")

    def test_medium_topic_is_redirect_only(self):
        text = GARDEN + " Notes live in a simple editor, with a few tools for writing."
        self.archive({ts: page("Notes", text) for ts in YEARS})
        result = self.check()
        self.assertEqual(result["topic"]["level"], "medium", result["topic"])
        self.assertEqual(result["verdict"], "redirect-only")

    def test_casino_past_is_skip(self):
        pages = {ts: page("Lumen docs", DOCS_EN) for ts in YEARS[:5]}
        pages.update({ts: page("Best casino", CASINO) for ts in YEARS[5:]})
        self.archive(pages)
        result = self.check()
        self.assertIn("domain-spam-terms", self.codes(result))
        self.assertEqual(result["verdict"], "skip")

    def test_casino_in_niche_is_not_spam(self):
        niche = self.write("casino.json", json.dumps({
            "brand": "Keystone", "category_words": ["online casino reviews", "poker", "slots"]}))
        self.archive({ts: page("Best casino", CASINO) for ts in YEARS})
        result = self.check(project=niche)
        self.assertNotIn("domain-spam-terms", self.codes(result))

    def test_doorway_title(self):
        title = "docs, docs software, docs tools, docs editor, docs api, docs pricing"
        self.archive({ts: page(title, DOCS_EN) for ts in YEARS})
        result = self.check()
        self.assertIn("domain-doorway", self.codes(result))
        self.assertEqual(result["verdict"], "skip")

    def test_language_change_downgrades(self):
        pages = {ts: page("Lumen docs", DOCS_EN) for ts in YEARS[:4]}
        pages.update({ts: page("Lumen Doku", DOCS_DE + " " + DOCS_EN.split(".")[0], "de")
                      for ts in YEARS[4:]})
        self.archive(pages)
        result = self.check()
        self.assertIn("domain-lang-change", self.codes(result))
        message = next(f["message"] for f in result["findings"] if f["code"] == "domain-lang-change")
        self.assertIn("en", message)
        self.assertIn("de", message)
        self.assertNotEqual(result["verdict"], "buy-and-build")

    def test_parking_is_info(self):
        pages = {ts: page("Lumen docs", DOCS_EN) for ts in YEARS[:7]}
        pages[YEARS[7]] = page("oldocs.example", PARKED)
        self.archive(pages)
        result = self.check()
        parked = [f for f in result["findings"] if f["code"] == "domain-parked"]
        self.assertEqual(parked[0]["level"], "info")
        self.assertEqual(result["verdict"], "buy-and-build")

    def test_pbn_traces(self):
        links = "".join(f'<a href="https://site{i}.example/post">read {i}</a>' for i in range(25))
        self.archive({ts: page("Lumen docs", DOCS_EN, extra=links) for ts in YEARS})
        result = self.check()
        self.assertIn("domain-pbn", self.codes(result))
        self.assertEqual(result["verdict"], "redirect-only")

    def test_social_links_are_not_pbn(self):
        links = "".join(f'<a href="https://www.{h}/lumen">x</a>'
                        for h in ("facebook.com", "x.com", "github.com", "youtube.com"))
        self.archive({ts: page("Lumen docs", DOCS_EN, extra=links) for ts in YEARS})
        self.assertNotIn("domain-pbn", self.codes(self.check()))

    def test_archive_gap(self):
        stamps = ["20100101000000", "20100201000000", "20150101000000"]
        self.archive({ts: page("Lumen docs", DOCS_EN) for ts in stamps})
        result = self.check()
        gap = [f for f in result["findings"] if f["code"] == "domain-archive-gap"]
        self.assertEqual(gap[0]["level"], "info")
        self.assertIn("59", gap[0]["message"])

    def test_no_snapshots_at_all(self):
        self.write("arch/oldocs.example.json", "[]")
        result = self.check()
        self.assertEqual(result["history"]["count"], 0)
        self.assertEqual(result["verdict"], "buy-and-build")

    def test_unread_snapshots_are_not_judged(self):
        self.write("arch/oldocs.example.json", cdx(YEARS))
        result = self.check()
        self.assertEqual(result["topic"]["level"], "unknown")
        self.assertTrue(all(s["status"] == "?" for s in result["snapshots"]))
        self.assertEqual(result["verdict"], "skip")

    def test_samples_flag(self):
        self.archive({ts: page("Lumen docs", DOCS_EN) for ts in YEARS})
        self.assertEqual(len(self.check("--samples", "5")["snapshots"]), 5)

    def test_text_output_and_policy_note(self):
        self.archive({ts: page("Lumen docs", DOCS_EN) for ts in YEARS})
        code, out = run("domain-check", "oldocs.example", "--project", self.brand,
                        "--cdx-file", os.path.join(self.dir, "arch"))
        self.assertEqual(code, 0, out)
        self.assertIn("Вердикт: buy-and-build", out)
        self.assertIn("expired domain abuse", out)
        self.assertIn("spam-policies#expired-domains", out)
        self.assertIn("2012-01-05", out)
        self.assertIn("spam-anchors и link-spike не проверялись", out)

    def test_offline_file_for_one_domain(self):
        path = self.write("one.json", cdx(YEARS))
        code, out = run("domain-check", "oldocs.example", "--project", self.brand,
                        "--cdx-file", path, "--json")
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads(out)[0]["history"]["count"], 8)
        code, out = run("domain-check", "oldocs.example", "keystone.example",
                        "--project", self.brand, "--cdx-file", path)
        self.assertEqual(code, 2)


# ── тема проекта ─────────────────────────────────────────────────────────────

class TestProjectTopic(Base):
    def build(self):
        os.makedirs(os.path.join(self.dir, "out", "pricing"), exist_ok=True)
        self.write("out/index.html", page("Documentation software for teams",
                                          "<h1>Technical writing tools</h1>" + DOCS_EN))
        self.write("out/pricing/index.html", page("Pricing of the docs editor",
                                                  "<h1>Knowledge base plans</h1>" + DOCS_EN))
        return os.path.join(self.dir, "out")

    def test_from_build_folder(self):
        topic = D.project_topic(self.build())
        self.assertTrue({"documentation", "writing", "knowledge"} & set(topic), topic)

    def test_from_indexgap_json(self):
        self.build()
        config = self.write("indexgap.json", json.dumps({"site": "https://lumenly.example",
                                                         "pages": "out"}))
        topic = D.project_topic(config)
        self.assertIn("documentation", topic)

    def test_from_brand_and_topic_flag(self):
        topic = D.project_topic(self.brand, "ракета космос")
        self.assertIn("documentation", topic)
        self.assertTrue(any(t.startswith("ракет") for t in topic), topic)

    def test_cjk_terms(self):
        terms = D.terms("文档软件帮助团队发布知识库")
        self.assertIn("文档", terms)


# ── ссылки ───────────────────────────────────────────────────────────────────

class TestLinks(Base):
    def setUp(self):
        super().setUp()
        self.archive({ts: page("Lumen docs", DOCS_EN) for ts in YEARS})

    def test_ahrefs_anchors_fields(self):
        path = self.write("anchors.csv", "anchor,refdomains,first_seen,is_spam\n"
                          "documentation software,4,2016-03-01T00:00:00Z,false\n"
                          "best online casino bonus,2,2019-05-02T00:00:00Z,false\n")
        result = self.check("--links", path)
        spam = [f for f in result["findings"] if f["code"] == "spam-anchors"]
        self.assertEqual(spam[0]["level"], "critical")
        self.assertIn("best online casino bonus", spam[0]["message"])
        self.assertEqual(result["verdict"], "skip")

    def test_ahrefs_refdomains_is_spam_tab_separated(self):
        path = self.write("refdomains.csv", "domain\tdomain_rating\tfirst_seen\tis_spam\n"
                          "blog.example\t40\t2016-03-01\ttrue\n"
                          "news.example\t50\t2017-03-01\tfalse\n")
        result = self.check("--links", path)
        spam = [f for f in result["findings"] if f["code"] == "spam-anchors"]
        self.assertEqual(spam[0]["level"], "warning")

    def test_simple_csv_and_spike(self):
        lines = ["domain,anchor,first_seen"]
        for month in range(1, 13):
            lines.append(f"site{month}.example,lumen docs,2016-{month:02d}-10")
        for i in range(30):
            lines.append(f"burst{i}.example,documentation,2017-01-{i % 28 + 1:02d}")
        path = self.write("links.csv", "\n".join(lines) + "\n")
        result = self.check("--links", path)
        spike = [f for f in result["findings"] if f["code"] == "link-spike"]
        self.assertIn("2017-01", spike[0]["message"])
        self.assertNotIn("spam-anchors", self.codes(result))
        self.assertEqual(result["verdict"], "redirect-only")

    def test_unknown_columns_rejected(self):
        path = self.write("ui.csv", "Referring domain,Anchor text,First seen date\na,b,c\n")
        code, out = run("domain-check", "oldocs.example", "--project", self.brand,
                        "--cdx-file", os.path.join(self.dir, "arch"), "--links", path)
        self.assertEqual(code, 2)
        self.assertIn("domain,anchor,first_seen", out)

    def test_links_for_several_domains(self):
        self.archive({ts: page("Lumen docs", DOCS_EN) for ts in YEARS}, domain="keystone.example")
        path = self.write("links.csv", "domain,anchor,first_seen\na.example,cheap viagra pharmacy,2018-01-01\n")
        code, out = run("domain-check", "oldocs.example", "keystone.example",
                        "--project", self.brand, "--cdx-file", os.path.join(self.dir, "arch"),
                        "--links", path)
        self.assertEqual(code, 2)
        code, out = run("domain-check", "oldocs.example", "keystone.example",
                        "--project", self.brand, "--cdx-file", os.path.join(self.dir, "arch"),
                        "--links", f"keystone.example={path}", "--json")
        self.assertEqual(code, 0, out)
        results = {r["domain"]: r for r in json.loads(out)}
        self.assertEqual(results["keystone.example"]["verdict"], "skip")
        self.assertEqual(results["oldocs.example"]["verdict"], "buy-and-build")


# ── сеть: подменённая ────────────────────────────────────────────────────────

class FakeResponse(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class TestFetch(Base):
    def test_fetch_is_polite_and_saves(self):
        seen, sleeps = [], []
        pages = {ts: page("Lumen docs", DOCS_EN) for ts in YEARS}

        def opener(req, timeout=None):
            seen.append((req.full_url, req.get_header("User-agent")))
            if "/cdx/search/cdx" in req.full_url:
                if len(seen) == 1:
                    raise urllib.error.HTTPError(req.full_url, 429, "slow down", {}, None)
                return FakeResponse(cdx(YEARS).encode())
            ts = req.full_url.split("/web/")[1][:14]
            return FakeResponse(pages[ts].encode())

        save = os.path.join(self.dir, "saved")
        with mock.patch("urllib.request.urlopen", opener), \
                mock.patch("indexgap.domaincheck.time.sleep", sleeps.append):
            code, out = run("domain-check", "oldocs.example", "--project", self.brand,
                            "--fetch", "--save", save, "--json", "--delay", "1.5")
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads(out)[0]["verdict"], "buy-and-build")
        self.assertEqual(len(seen), 1 + 1 + 8)              # 429, повтор, восемь снимков
        self.assertTrue(all("id_/http://oldocs.example/" in u for u, _ in seen[2:]))
        agent = seen[0][1]
        self.assertTrue(agent.startswith("indexgap/"))
        self.assertNotIn("@", agent)
        self.assertEqual(len(sleeps), len(seen) - 1)
        self.assertIn(1.5, sleeps)
        self.assertGreaterEqual(max(sleeps), 10)            # после 429 — длинная пауза
        # Сохранённое читается в --offline тем же результатом.
        code, out = run("domain-check", "oldocs.example", "--project", self.brand,
                        "--cdx-file", save, "--json")
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads(out)[0]["history"]["count"], 8)
        self.assertEqual(json.loads(out)[0]["verdict"], "buy-and-build")

    def test_cdx_failure_is_an_error(self):
        def opener(req, timeout=None):
            raise urllib.error.URLError("offline")
        with mock.patch("urllib.request.urlopen", opener), \
                mock.patch("indexgap.domaincheck.time.sleep"):
            code, out = run("domain-check", "oldocs.example", "--project", self.brand, "--fetch")
        self.assertEqual(code, 2)
        self.assertIn("CDX", out)


# ── регистрация, документация, английский ────────────────────────────────────

class TestRegistration(unittest.TestCase):
    def test_codes_are_registered(self):
        for code in CODES:
            self.assertIn(code, checks.CODE_WEIGHT)
            self.assertIn(code, report.CODE_HELP)
            self.assertIn(code, repair.FIX)

    @needs_repo_files("docs")
    def test_docs_pages(self):
        for code in CODES:
            self.assertTrue((ROOT / "docs" / "checks" / f"{code}.html").is_file(), code)
        command = (ROOT / "docs" / "commands" / "domain-check.html").read_text(encoding="utf-8")
        self.assertIn("expired domain abuse", command)
        self.assertIn("collapse=timestamp:6", command)

    def test_no_position_promises(self):
        source = (ROOT / "indexgap" / "domaincheck.py").read_text(encoding="utf-8")
        self.assertNotIn("гарантир", source)


class TestEnglish(Base):
    def tearDown(self):
        os.environ["INDEXGAP_LANG"] = "ru"
        i18n.set_lang("ru")

    def test_output_is_english(self):
        import re
        pages = {ts: page("Lumen docs", DOCS_EN) for ts in YEARS[:5]}
        pages.update({ts: page("Best casino", CASINO) for ts in YEARS[5:]})
        self.archive(pages)
        path = self.write("links.csv", "domain,anchor,first_seen\na.example,casino slots bonus,2018-01-01\n")
        os.environ["INDEXGAP_LANG"] = "en"
        i18n.set_lang("en")
        code, out = run("domain-check", "oldocs.example", "--project", self.brand,
                        "--cdx-file", os.path.join(self.dir, "arch"), "--links", path,
                        "--lang", "en")
        self.assertEqual(code, 0, out)
        self.assertIn("Verdict: skip", out)
        self.assertFalse(re.search(r"[А-Яа-яЁё]", out), out)


if __name__ == "__main__":
    unittest.main()
