# -*- coding: utf-8 -*-
"""
1.33: языки — 145 языков в `langid`, письмо как решающий признак, длины и
предложения в письменностях без пробелов, турецкое «İ», коды hreflang по
ISO 639-1 / 15924 / 3166-1 и языки ИИ-ответов Google в `doctor`.
"""

import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import language  # noqa: F401  — закрепляет русский язык вывода
import lang_texts as T  # noqa: E402

from indexgap import (ai_languages, aeo, aeo_score, checks, cli, core, generate, hreflang,  # noqa: E402
                      i18n, langid, refdata, repair, report, settings, signals)

SITE = "https://lumenly.example"


def run(*argv):
    with mock.patch.object(sys, "stdout", io.StringIO()) as printed:
        try:
            code = cli.main(list(argv))
        except SystemExit as exc:
            code = exc.code
    return code or 0, printed.getvalue()


def html(lang, body, title="Lumenly — заявка и проверка документов онлайн"):
    lang_attr = f' lang="{lang}"' if lang else ""
    return (f'<!doctype html><html{lang_attr}><head><meta charset="utf-8"><title>{title}'
            f'</title><meta name="description" content="Lumenly: заявка, документы и ответ '
            f'за три дня для каждого клиента"></head><body><main><h1>Lumenly</h1>'
            f'<p>{body}</p></main></body></html>')


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-133lang-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.addCleanup(i18n.set_lang, "ru")

    def path(self, *parts):
        return os.path.join(self.dir, *parts)

    def write(self, rel, text):
        target = self.path(rel)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(text)
        return target

    def check(self, *extra):
        code, out = run("check", self.path("site"), "--site", SITE, "--out",
                        self.path("r.html"), "--no-content", *extra)
        with open(self.path("r.json"), encoding="utf-8") as fh:
            return json.load(fh)


# ── данные ───────────────────────────────────────────────────────────────────

class TestData(unittest.TestCase):
    def test_files_name_their_source_and_date(self):
        for name in ("languages.json", "hreflang.json", "google_ai.json"):
            data = refdata.load(name)
            self.assertTrue(data.get("source"), name)
            self.assertRegex(str(data.get("date")), r"^\d{4}-\d{2}-\d{2}$", name)

    def test_more_than_140_languages(self):
        self.assertGreaterEqual(len(langid.KNOWN), 140)
        self.assertGreaterEqual(len(langid.WORDS), 110)
        for code in ("ko", "ja", "zh", "th", "ka", "hy", "el", "km", "lo", "my", "si", "ta",
                     "te", "kn", "ml", "gu", "pa", "or", "am", "dv", "tr", "az", "uz", "kk",
                     "ky", "tg", "mn", "sr", "hr", "bs", "sl", "sk", "hu", "fi", "et", "lv",
                     "lt", "sq", "mk", "bg", "be", "ca", "gl", "eu", "cy", "ga", "is", "nb",
                     "af", "sw", "zu", "xh", "yo", "ig", "ha", "so", "tl", "jv", "su", "ceb",
                     "mt", "lb", "ku", "ps", "sd", "ne", "mr"):
            self.assertIn(code, langid.KNOWN, code)

    def test_stopwords_are_whole_tokens(self):
        """Слово, которое разбор режет на части, в списке ничего не ловит."""
        for lang, words in langid.WORDS.items():
            for word in words:
                self.assertEqual(core.tokenize(word), [word], (lang, word))

    def test_shared_scripts_are_never_named(self):
        self.assertEqual(langid.identify(T.BO * 4)[0], "")
        self.assertNotIn("tibetan", langid.UNIQUE)


# ── определение языка ────────────────────────────────────────────────────────

class TestIdentify(unittest.TestCase):
    def test_every_language_by_function_words(self):
        for lang, text in T.WORDS.items():
            with self.subTest(lang):
                self.assertEqual(langid.identify(text * 2)[0], lang)

    def test_every_language_by_script(self):
        for lang, text in T.SCRIPT.items():
            with self.subTest(lang):
                self.assertEqual(langid.identify(text * 2)[0], lang)

    def test_one_text_is_one_language_or_none(self):
        """Без повтора текст короче — вердикт тот же или «не знаю», но не чужой язык."""
        for lang, text in list(T.WORDS.items()) + list(T.SCRIPT.items()):
            with self.subTest(lang):
                self.assertIn(langid.identify(text)[0], (lang, ""))

    def test_candidates_limit_the_answer(self):
        self.assertEqual(langid.identify(T.WORDS["de"] * 2, candidates=["en", "fr"])[0], "")
        self.assertEqual(langid.identify(T.SCRIPT["ko"] * 2, candidates=["ja"])[0], "")
        self.assertEqual(langid.identify(T.SCRIPT["ko"] * 2, candidates=["ko"])[0], "ko")

    def test_chinese_written_standards(self):
        self.assertEqual(langid.zh_variant(T.SCRIPT["zh"]), "Hans")
        self.assertEqual(langid.zh_variant(T.ZH_HANT), "Hant")
        self.assertEqual(langid.identify(T.ZH_HANT * 2)[0], "zh")
        self.assertEqual(langid.identify(T.YUE * 2)[0], "yue")
        self.assertEqual(langid.zh_variant("你好"), "")

    def test_japanese_needs_kana(self):
        kanji_only = "東京都新宿区西新宿二丁目八番一号東京都庁第一本庁舎" * 4
        self.assertEqual(langid.identify(kanji_only)[0], "zh")
        self.assertEqual(langid.identify(T.SCRIPT["ja"])[0], "ja")


class TestAbstain(unittest.TestCase):
    def test_short_text(self):
        self.assertEqual(langid.identify("Hello world")[0], "")
        self.assertEqual(langid.identify("안녕하세요")[0], "")
        self.assertEqual(langid.identify("สวัสดี")[0], "")

    def test_two_languages_side_by_side(self):
        self.assertEqual(langid.identify(T.WORDS["de"] + " " + T.WORDS["fr"])[0], "")

    def test_one_word_repeated_is_no_language(self):
        self.assertEqual(langid.identify("Pro " * 60)[0], "")

    def test_numbers_and_codes(self):
        self.assertEqual(langid.identify("SKU-1042 1299 USD 2026 " * 20)[0], "")

    def test_croatian_and_bosnian_are_not_told_apart_as_a_finding(self):
        text = ("Tim provjerava svaki zahtjev i odgovor ćete dobiti u roku od tri dana. "
                "Dokumente držite spremnim za sljedeći korak i pišite nam ako nešto nije "
                "jasno, to je također lako i brzo za sve koji to žele. ") * 2
        for declared in ("hr", "bs", "sr-Latn"):
            self.assertEqual(langid.mismatch(declared, text), "", declared)


class TestMismatch(unittest.TestCase):
    def test_untranslated_body(self):
        self.assertEqual(langid.mismatch("tr", T.WORDS["en"] * 2), "en")
        self.assertEqual(langid.mismatch("kk", T.WORDS["ru"] * 2), "ru")
        self.assertEqual(langid.mismatch("sw", T.WORDS["en"] * 2), "en")

    def test_same_language(self):
        for lang in ("tr", "fi", "ko", "th", "ka", "am"):
            text = T.WORDS.get(lang) or T.SCRIPT[lang]
            self.assertEqual(langid.mismatch(lang, text * 2), "", lang)

    def test_aliases(self):
        self.assertEqual(langid.canonical("iw-IL"), "he")
        self.assertEqual(langid.canonical("fil"), "tl")
        self.assertEqual(langid.canonical("no"), "nb")
        self.assertEqual(langid.mismatch("no", T.WORDS["nb"] * 2), "")
        self.assertEqual(langid.mismatch("fil-PH", T.WORDS["tl"] * 2), "")

    def test_chinese_region_and_characters(self):
        self.assertEqual(langid.mismatch("zh-TW", T.SCRIPT["zh"] * 2), "zh-Hans")
        self.assertEqual(langid.mismatch("zh-Hant", T.SCRIPT["zh"] * 2), "zh-Hans")
        self.assertEqual(langid.mismatch("zh-CN", T.ZH_HANT * 2), "zh-Hant")
        self.assertEqual(langid.mismatch("zh-HK", T.ZH_HANT * 2), "")
        self.assertEqual(langid.mismatch("zh", T.ZH_HANT * 2), "")
        self.assertEqual(langid.mismatch("zh-HK", T.YUE * 2), "")

    def test_unknown_language_is_silent(self):
        self.assertEqual(langid.mismatch("xx", T.WORDS["en"] * 2), "")
        self.assertEqual(langid.mismatch("bo", T.BO * 4), "")


# ── письмо, длины, предложения ───────────────────────────────────────────────

class TestScripts(unittest.TestCase):
    def test_new_scripts(self):
        for lang, script in (("pa", "gurmukhi"), ("or", "oriya"), ("dv", "thaana")):
            self.assertEqual(signals.text_script(T.SCRIPT[lang])[0], script, lang)
        self.assertEqual(signals.text_script(T.BO)[0], "tibetan")
        self.assertEqual(signals.declared_scripts("or"), {"oriya"})
        self.assertEqual(signals.declared_scripts("pa-Guru"), {"gurmukhi"})
        self.assertEqual(signals.declared_scripts("bo"), {"tibetan"})

    def test_african_latin_letters_are_latin(self):
        script, share, _ = signals.text_script("Ɛyɛ adwuma pa ɔkwan so")
        self.assertEqual(script, "latin")
        self.assertEqual(share, 1.0)


class TestLength(unittest.TestCase):
    def test_cjk_is_twice_as_wide(self):
        self.assertEqual(settings.display_width("签证申请"), 8)
        self.assertEqual(settings.display_width("ビザ申請"), 8)
        self.assertEqual(settings.display_width("비자 신청"), 9)

    def test_thai_marks_take_no_width(self):
        # «กรุงเทพ»: 7 знаков, из них «ุ» — надстрочный/подстрочный знак.
        self.assertEqual(settings.display_width("กรุงเทพ"), 6)

    def test_title_length_is_measured_by_width(self):
        cfg = dict(checks.CONFIG)
        zh_title = "签证申请指南" * 6           # 36 знаков, ширина 72
        self.assertGreater(settings.display_width(zh_title), cfg["title_max"])

    def test_tibetan_volume_is_not_two_words(self):
        page = type("P", (), {"text": T.BO * 10, "word_count": 4})()
        self.assertGreater(settings.text_volume(page), 50)


class TestSentences(unittest.TestCase):
    def test_first_sentence_without_spaces(self):
        self.assertEqual(aeo._first_sentence("申请需要三天。请准备护照。"), "申请需要三天。")

    def test_first_sentence_in_other_scripts(self):
        self.assertEqual(aeo._first_sentence("आवेदन तीन दिन में। पासपोर्ट तैयार रखें।"),
                         "आवेदन तीन दिन में।")
        self.assertEqual(aeo._first_sentence("ማመልከቻው ሶስት ቀን ይወስዳል። ፓስፖርት ያዘጋጁ።"),
                         "ማመልከቻው ሶስት ቀን ይወስዳል።")
        self.assertEqual(aeo._first_sentence("درخواست تین دن لیتی ہے۔ پاسپورٹ تیار رکھیں۔"),
                         "درخواست تین دن لیتی ہے۔")

    def test_answer_sentences(self):
        parts = [s for _, s in aeo_score.sentences("ይህ ቀላል ነው። Lumenly ይረዳል። ሌላ")]
        self.assertEqual(len(parts), 3)
        parts = [s for _, s in aeo_score.sentences("ဒါက လွယ်ပါတယ်။ Lumenly ကူညီပါတယ်။")]
        self.assertEqual(len(parts), 2)


class TestTurkish(unittest.TestCase):
    def test_dotted_capital_i(self):
        self.assertEqual(core.tokenize("İstanbul"), ["istanbul"])
        self.assertEqual(core.fold("İSTANBUL"), core.fold("istanbul"))

    def test_dotless_i_for_turkish(self):
        self.assertEqual(core.fold("KAPI", "tr"), "kapı")
        self.assertEqual(core.fold("IŞIK", "tr-TR"), "ışık")
        self.assertEqual(core.fold("KAPI", "en"), "kapi")
        self.assertEqual(core.fold("İzmir", "az"), "izmir")


class TestSlug(unittest.TestCase):
    def test_cyrillic_beyond_russian(self):
        # «и» — по общей (русской) таблице; главное, что «ї» больше не выпадает:
        # раньше выходило `ki-v`.
        self.assertEqual(generate.slugify("Київ"), "kiyiv")
        self.assertEqual(generate.slugify("Қала"), "qala")
        self.assertEqual(generate.slugify("Ђак"), "djak")
        self.assertEqual(generate.slugify("İstanbul"), "istanbul")


# ── hreflang ─────────────────────────────────────────────────────────────────

class TestHreflangCodes(unittest.TestCase):
    def test_valid(self):
        for code in ("en", "en-GB", "zh-Hans", "zh-Hant-TW", "zh-Hans-US", "sr-Latn",
                     "sr-Latn-RS", "pt-BR", "de-BE", "x-default", "EN-us"):
            self.assertEqual(hreflang.check_tag(code), "", code)

    def test_un_region_is_not_supported(self):
        self.assertIn("es-MX", hreflang.check_tag("es-419"))

    def test_regions_from_iso_3166(self):
        self.assertIn("en-GB", hreflang.check_tag("en-UK"))
        self.assertTrue(hreflang.check_tag("en-ZZ"))
        self.assertTrue(hreflang.check_tag("sq-XK"))
        self.assertTrue(hreflang.check_tag("en-UN"))

    def test_scripts_from_iso_15924(self):
        self.assertTrue(hreflang.check_tag("zh-Hanx"))
        self.assertEqual(hreflang.check_tag("uz-Cyrl"), "")

    def test_country_in_the_language_slot(self):
        for code, meant in (("jp", "ja"), ("cn", "zh-CN"), ("dk", "da"), ("gr", "el"),
                            ("cz", "cs"), ("vn", "vi"), ("ua", "uk")):
            self.assertIn(meant, hreflang.check_tag(code), code)

    def test_withdrawn_and_three_letter_codes(self):
        self.assertIn("he", hreflang.check_tag("iw"))
        self.assertIn("hi-IN", hreflang.check_tag("in"))
        self.assertIn("`tl`", hreflang.check_tag("fil"))
        self.assertIn("zh-HK", hreflang.check_tag("yue"))
        self.assertIn("ISO 639-1", hreflang.check_tag("haw"))

    def test_language_codes_that_look_like_countries_pass_alone(self):
        for code in ("kr", "si", "se", "uk", "eu", "be"):
            self.assertEqual(hreflang.check_tag(code), "", code)

    def test_country_slip_needs_the_text(self):
        self.assertIn("ko-KR", hreflang._country_slip("kr", T.SCRIPT["ko"] * 2))
        self.assertIn("sl-SI", hreflang._country_slip("si", T.WORDS["sl"] * 2))
        self.assertEqual(hreflang._country_slip("si", T.SCRIPT["si"] * 2), "")
        self.assertEqual(hreflang._country_slip("kr", "Lumenly"), "")

    def test_zh_doubles(self):
        self.assertEqual(hreflang.zh_doubles(["zh-Hans", "zh-CN", "en"]), [("zh-Hans", "zh-CN")])
        self.assertEqual(hreflang.zh_doubles(["zh-Hant", "zh-HK"]), [])
        self.assertEqual(hreflang.zh_doubles(["zh-Hans-CN", "zh-CN"]), [])


class TestHreflangSite(Base):
    def cluster(self, codes, texts):
        links = "".join(f'<link rel="alternate" hreflang="{c}" href="{SITE}/{c.lower()}/">'
                        for c in codes)
        for code, text in zip(codes, texts):
            page = html(code, text).replace("</head>", links + "</head>")
            self.write(f"site/{code.lower()}/index.html", page)

    def test_kr_over_korean_text(self):
        self.cluster(["en", "kr"], [T.WORDS["en"] * 4, T.SCRIPT["ko"] * 4])
        data = self.check("--no-aeo")
        found = [i for i in data["issues"] if i["code"] == "hreflang-lang-mismatch"
                 and "ko-KR" in i["message"]]
        self.assertEqual(len(found), 1)

    def test_zh_hans_and_zh_cn_note(self):
        self.cluster(["en", "zh-Hans", "zh-CN"],
                     [T.WORDS["en"] * 4, T.SCRIPT["zh"] * 4, T.SCRIPT["zh"] * 3])
        code, out = run("check", self.path("site"), "--site", SITE, "--out",
                        self.path("r.html"), "--no-content", "--no-aeo")
        self.assertIn("`zh-Hans` и `zh-CN` ведут на разные страницы", out)


class TestLangText(Base):
    def test_zh_tw_over_simplified(self):
        self.write("site/tw/index.html", html("zh-TW", T.SCRIPT["zh"] * 6))
        self.write("site/cn/index.html", html("zh-CN", T.SCRIPT["zh"] * 5))
        data = self.check("--no-aeo")
        found = [i for i in data["issues"] if i["code"] == "lang-text-mismatch"]
        self.assertEqual([i["url"].rstrip("/").rsplit("/", 1)[-1] for i in found], ["tw"])
        self.assertIn("упрощёнными иероглифами", found[0]["message"])

    def test_turkish_page_with_english_body(self):
        self.write("site/tr/index.html", html("tr", T.WORDS["en"] * 5))
        self.write("site/tr2/index.html", html("tr", T.WORDS["tr"] * 5))
        data = self.check("--no-aeo")
        found = [i["url"] for i in data["issues"] if i["code"] == "lang-text-mismatch"]
        self.assertEqual(len(found), 1)
        self.assertIn("/tr/", found[0])

    def test_turkish_titles_fold_into_one(self):
        self.write("site/a/index.html", html("tr", T.WORDS["tr"] * 4,
                                             title="İSTANBUL VİZE BAŞVURUSU REHBERİ 2026"))
        self.write("site/b/index.html", html("tr", T.WORDS["tr"] * 3 + " Lumenly",
                                             title="istanbul vize başvurusu rehberi 2026"))
        data = self.check("--no-aeo")
        self.assertIn("duplicate-title", {i["code"] for i in data["issues"]})


# ── языки ИИ-ответов Google ──────────────────────────────────────────────────

class Page:
    def __init__(self, lang, paragraphs=()):
        self.lang = lang
        self.paragraphs = list(paragraphs)


class TestGoogleAI(unittest.TestCase):
    def test_since(self):
        self.assertEqual(ai_languages.since("ai_overviews", "en-US"), "2024-05")
        self.assertTrue(ai_languages.since("ai_mode", "ko"))
        self.assertEqual(ai_languages.since("ai_overviews", "tt"), "")

    def test_coverage_counts_page_languages(self):
        pages = [Page("en"), Page("en-GB"), Page("tt"), Page("", [T.SCRIPT["ko"] * 2]),
                 Page("")]
        result = ai_languages.coverage(pages)
        rows = {r["lang"]: r for r in result["languages"]}
        self.assertEqual(rows["en"]["pages"], 2)
        self.assertEqual(rows["ko"]["pages"], 1)
        self.assertIsNone(rows["tt"]["ai_overviews"])
        self.assertEqual(result["unknown_pages"], 1)
        codes = [(i[0], i[2]) for i in result["issues"]]
        self.assertEqual(codes, [("info", "google-ai-language-unconfirmed")])
        self.assertIn("«tt»", result["issues"][0][3])

    def test_finding_is_honest(self):
        result = ai_languages.coverage([Page("tt")])
        text = result["issues"][0][3]
        self.assertIn("не может подтвердить", text)
        self.assertNotRegex(text.lower(), r"гарант|позици[яи] вырас|трафик вырас")

    def test_data_is_the_official_list(self):
        """2.1: списки переписаны со справки Google целиком, с адресом и датой чтения."""
        data = refdata.load("google_ai.json")
        self.assertEqual(data["verified"], "official-list")
        self.assertIn("support.google.com/websearch/answer/14901683", data["source"])
        self.assertIn("support.google.com/websearch/answer/16011537", data["source"])
        self.assertRegex(data["date"], r"^\d{4}-\d{2}-\d{2}$")
        for feature in ai_languages.FEATURES:
            entry = data["features"][feature]
            self.assertTrue(entry["help"].startswith("https://support.google.com/"), feature)
            # 98 названий в справке: китайский и сербский — по два письма на код.
            self.assertEqual(entry["listed"]["languages"], 98, feature)
            self.assertEqual(len(entry["languages"]), 96, feature)
            self.assertGreaterEqual(len(entry["countries"]), 240, feature)

    def test_codes_are_well_formed(self):
        data = refdata.load("google_ai.json")
        for feature in ai_languages.FEATURES:
            entry = data["features"][feature]
            for code, when in entry["languages"].items():
                self.assertRegex(code, r"^[a-z]{2,3}$", (feature, code))
                # Код — тот, которым язык зовёт сам пакет (no → nb — синоним).
                self.assertIn(langid.canonical(code), langid.KNOWN | {"rm"}, (feature, code))
                self.assertRegex(str(when), r"^(?:\d{4}-\d{2}|help)$", (feature, code))
            countries = entry["countries"]
            self.assertEqual(countries, sorted(set(countries)), feature)
            for code in countries:
                self.assertRegex(code, r"^[A-Z]{2}$", (feature, code))
            self.assertLessEqual(len(countries), entry["listed"]["countries"], feature)

    def test_languages_and_countries_from_the_help_pages(self):
        for code in ("ru", "uk", "kk", "de", "fr", "it", "pl", "he", "fa", "fi", "nl", "ko"):
            self.assertTrue(ai_languages.since("ai_overviews", code), code)
            self.assertTrue(ai_languages.since("ai_mode", code), code)
        self.assertEqual(ai_languages.since("ai_overviews", "nb-NO"), "help")
        self.assertEqual(ai_languages.since("ai_mode", "zh-Hant"), "2025-10")
        for country in ("US", "gb", "DE", "RU", "KZ", "JP", "BR", "IN", "XK"):
            self.assertTrue(ai_languages.available_in("ai_overviews", country), country)
            self.assertTrue(ai_languages.available_in("ai_mode", country), country)
        # Материковый Китай и Иран в справке не названы.
        for country in ("CN", "IR", "", "WW"):
            self.assertFalse(ai_languages.available_in("ai_overviews", country), country)

    def test_markets_in_the_block(self):
        result = ai_languages.coverage([Page("en")], ["US", "CN"])
        rows = {r["market"]: r for r in result["markets"]}
        self.assertTrue(rows["US"]["ai_overviews"] and rows["US"]["ai_mode"])
        self.assertFalse(rows["CN"]["ai_overviews"] or rows["CN"]["ai_mode"])
        # Рынок без ИИ-ответов — факт о рынке, не находка о сайте.
        self.assertEqual(result["issues"], [])
        with mock.patch.object(sys, "stdout", io.StringIO()) as printed:
            ai_languages.print_block(result)
        self.assertIn("ни AI Overviews, ни AI Mode по справке Google: CN", printed.getvalue())
        self.assertEqual(ai_languages.coverage([Page("en")])["markets"], [])

    def test_finding_is_registered(self):
        code = "google-ai-language-unconfirmed"
        self.assertIn(code, checks.CODE_WEIGHT)
        self.assertIn(code, report.CODE_HELP)
        self.assertIn(code, repair.FIX)
        self.assertIn(code, repair.SITE_LEVEL)


class TestDoctor(Base):
    def test_block_and_json(self):
        self.write("site/en/index.html", html("en", T.WORDS["en"] * 4))
        self.write("site/tt/index.html", html("tt", T.WORDS["en"] * 3 + " Lumenly"))
        self.write("sitemap.xml", '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/'
                   f'schemas/sitemap/0.9"><url><loc>{SITE}/en/</loc></url>'
                   f'<url><loc>{SITE}/tt/</loc></url></urlset>')
        code, out = run("doctor", self.path("site"), "--site", SITE, "--sitemap",
                        self.path("sitemap.xml"), "--out", self.path("d.html"))
        self.assertIn("Языки сайта и ИИ-ответы Google", out)
        self.assertRegex(out, r"\? tt ")
        with open(self.path("d.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        block = data["google_ai_languages"]
        self.assertEqual({r["lang"] for r in block["languages"]}, {"en", "tt"})
        self.assertNotIn("issues", block)
        # 3.7: исключение сайта из ответов ИИ по страницам не видно — только напоминание.
        self.assertIn("search.google.com/search-console/settings/search-gen-ai", out)
        self.assertIn("Google-Extended", out)
        self.assertTrue(block["control_url"].startswith("https://search.google.com/"))
        found = [i for i in data["issues"] if i["code"] == "google-ai-language-unconfirmed"]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["level"], "info")

    def test_block_in_english(self):
        i18n.set_lang("en")
        result = ai_languages.coverage([Page("en"), Page("tt")])
        with mock.patch.object(sys, "stdout", io.StringIO()) as printed:
            ai_languages.print_block(result)
        self.assertNotRegex(printed.getvalue(), r"[А-Яа-яЁё]")
        self.assertIn("since 2024-05", printed.getvalue())


if __name__ == "__main__":
    unittest.main()
