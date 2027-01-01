# -*- coding: utf-8 -*-
"""
1.33, атрибуция переходов из ИИ.

* `indexgap analytics`: регулярное выражение для своей группы каналов «AI» в
  GA4 (RE2, точки экранированы), условие сегмента Метрики по реферу, поле формы
  «Откуда вы о нас узнали?». Домены — `indexgap/data/ai_referrers.json`.
* `check --forms`: находка `no-source-field` (заметка) на форме заявки без
  такого поля. Формы поиска, подписки, входа, комментариев не в счёт.
* `doctor --logs`: переходы людей из ИИ-ассистентов по реферу и utm_source.
"""

import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода
from helpers import run
from helpers import write
from indexgap import analytics, checks, crawlers, i18n, repair, report

SITE = "https://lumenly.example"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def page(title, body):
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<title>{title} — Lumenly team page</title></head><body>'
            f'<nav><a href="/">Home</a> <a href="/contact/">Contact</a> '
            f'<a href="/about/">About</a></nav><main><h1>{title}</h1>'
            f'<p>Lumenly helps small teams publish documentation and answers the questions '
            f'buyers ask before they write to sales.</p>{body}</main></body></html>')


def kinds(html):
    return [analytics.form_kind(f) for f in analytics.forms_in(html)]


LEAD = ('<form action="/api/lead" method="post"><input name="name" placeholder="Name">'
        '<input type="email" name="email"><textarea name="message"></textarea>'
        '<button>Send</button></form>')


# ── данные ────────────────────────────────────────────────────────────────────

class TestReferrerData(unittest.TestCase):
    def test_the_file_has_a_source_and_a_date(self):
        data = analytics.referrers()
        self.assertTrue(data["source"])
        self.assertRegex(data["date"], r"^\d{4}-\d{2}-\d{2}$")

    def test_the_hosts_from_the_task_are_there(self):
        hosts = analytics.hosts()
        for host in ("chatgpt.com", "chat.openai.com", "perplexity.ai", "gemini.google.com",
                     "copilot.microsoft.com", "claude.ai", "meta.ai", "deepseek.com",
                     "chat.deepseek.com", "alice.yandex.ru", "giga.chat", "grok.com",
                     "kimi.com", "doubao.com"):
            self.assertIn(host, hosts)
        self.assertIn("yandex.ru/chat", analytics._paths())

    def test_a_broken_reference_file_is_a_clear_error(self):
        with mock.patch.object(analytics, "DATA_DIR", tempfile.gettempdir()):
            with self.assertRaises(analytics.SourceError):
                analytics.load_data("no-such-reference-file.json")


# ── GA4 и Метрика ─────────────────────────────────────────────────────────────

class TestGa4Regex(unittest.TestCase):
    def setUp(self):
        self.regex = analytics.ga4_regex()
        self.compiled = re.compile(self.regex)

    def test_it_is_valid_re2(self):
        """RE2 не знает lookaround, обратных ссылок и атомарных групп."""
        for construct in ("(?=", "(?!", "(?<=", "(?<!", "(?>", "(?P=", r"\1", r"\2"):
            self.assertNotIn(construct, self.regex)
        self.assertNotRegex(self.regex, r"[*+?}]\+")       # притяжательные кванторы

    def test_every_dot_is_escaped(self):
        """Неэкранированная точка — любой знак: `chatgpt.com` совпал бы с `chatgptxcom`."""
        bare = [m.start() for m in re.finditer(r"(?<!\\)\.", self.regex)]
        # Единственная «голая» точка — `.*` поддоменов.
        self.assertTrue(all(self.regex[i + 1] == "*" for i in bare), self.regex)
        self.assertIsNone(self.compiled.match("chatgptxcom"))

    def test_assistants_and_their_subdomains_match(self):
        for source in analytics.hosts() + ["www.perplexity.ai", "m.kimi.com"]:
            self.assertIsNotNone(self.compiled.match(source), source)

    def test_lookalikes_and_search_do_not_match(self):
        for source in ("notchatgpt.com", "chatgpt.com.evil.example", "google.com",
                       "yandex.ru", "bing.com", "perplexity.ai.example", "claude.ai2"):
            self.assertIsNone(self.compiled.match(source), source)

    def test_a_path_is_not_part_of_a_ga4_source(self):
        self.assertNotIn("yandex", self.regex.replace(r"alice\.yandex\.ru", ""))


class TestMetrika(unittest.TestCase):
    def setUp(self):
        self.regex = analytics.metrika_regex()
        self.compiled = re.compile(self.regex)

    def test_no_backslashes_and_no_lookaround(self):
        self.assertNotIn("\\", self.regex)
        self.assertNotIn("(?", self.regex)

    def test_referrers_match(self):
        for ref in ("https://chatgpt.com/", "https://chatgpt.com/c/abc", "https://www.perplexity.ai/search?q=x",
                    "https://alice.yandex.ru/", "https://yandex.ru/chat", "https://yandex.ru/chat/123",
                    "http://chat.deepseek.com", "https://gemini.google.com/app"):
            self.assertIsNotNone(self.compiled.match(ref), ref)

    def test_search_and_lookalikes_do_not(self):
        for ref in ("https://yandex.ru/search/?text=chatgpt", "https://yandex.ru/chatter",
                    "https://notchatgpt.com/", "https://chatgpt.com.evil.example/",
                    "https://www.google.com/search?q=claude.ai", "https://chatgptxcom/"):
            self.assertIsNone(self.compiled.match(ref), ref)

    def test_api_filter_quotes_the_same_expression(self):
        self.assertEqual(analytics.metrika_filter(), "ym:s:referer=~'" + self.regex + "'")


class TestClassify(unittest.TestCase):
    def test_by_referrer(self):
        self.assertEqual(analytics.classify("https://chatgpt.com/"), "ChatGPT")
        self.assertEqual(analytics.classify("https://chat.openai.com/c/1"), "ChatGPT")
        self.assertEqual(analytics.classify("https://www.perplexity.ai/"), "Perplexity")
        self.assertEqual(analytics.classify("https://yandex.ru/chat/abc"), "Alice AI")

    def test_by_utm_source_when_the_referrer_is_empty(self):
        self.assertEqual(analytics.classify("-", "/pricing/?utm_source=chatgpt.com"), "ChatGPT")
        self.assertEqual(analytics.classify("", "/?utm_source=perplexity.ai&x=1"), "Perplexity")

    def test_by_the_mark_google_adds_in_the_uk(self):
        for target in ("/a/?googsrc=ai-uk", "/a/?type=x&googsrc=ai-uk"):
            self.assertEqual(analytics.classify("https://www.google.co.uk/", target),
                             "Google AI (UK)")
        self.assertEqual(analytics.classify("https://www.google.com/", "/a/?googsrc=other"), "")

    def test_not_an_assistant(self):
        for ref in ("-", "", "https://www.google.com/", "https://yandex.ru/search/?text=x",
                    "https://notchatgpt.com/", "https://claude.ai.example/", "::bad::"):
            self.assertEqual(analytics.classify(ref, "/a/"), "", ref)


class TestAnalyticsCommand(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-133an-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def test_prints_all_three_parts_by_default(self):
        code, out = run("analytics")
        self.assertEqual(code, 0)
        self.assertIn(analytics.ga4_regex(), out)
        self.assertIn(analytics.metrika_filter(), out)
        self.assertIn('name="lead_source"', out)
        self.assertIn("выше Referral", out)
        self.assertIn("не включает Perplexity", out)

    def test_google_ai_mark(self):
        out = run("analytics")[1]
        self.assertIn("googsrc=ai-uk", out)
        self.assertIn("ym:s:startURL=@'googsrc=ai-uk'", out)
        self.assertNotIn("googsrc", run("analytics", "--form")[1])
        self.assertNotIn("startURL", run("analytics", "--ga4")[1])

    def test_one_part_only(self):
        code, out = run("analytics", "--ga4")
        self.assertIn(analytics.ga4_regex(), out)
        self.assertNotIn("ym:s:referer", out)
        self.assertNotIn("<select", out)

    def test_out_json_and_markdown(self):
        target = os.path.join(self.dir, "ai.json")
        run("analytics", "--out", target)
        with open(target, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["ga4_regex"], analytics.ga4_regex())
        self.assertEqual(data["date"], analytics.referrers()["date"])
        target = os.path.join(self.dir, "ai.md")
        run("analytics", "--metrika", "--out", target)
        with open(target, encoding="utf-8") as fh:
            self.assertIn(analytics.metrika_regex(), fh.read())

    def test_form_language(self):
        _, out = run("analytics", "--form", "--form-lang", "en")
        self.assertIn("How did you hear about us?", out)
        self.assertNotIn("Откуда вы о нас узнали?</label>", out)

    def test_english_output_has_no_russian(self):
        try:
            _, out = run("analytics", "--lang", "en")
        finally:
            i18n.set_lang("ru")
        self.assertFalse(re.search(r"[А-Яа-яЁё]", out), out)

    def test_the_snippet_counts_as_a_source_field(self):
        """Поле, которое печатает пакет, находка сама же и признаёт."""
        for lang in ("ru", "en"):
            html = ('<form><input name="name"><input type="email" name="email">'
                    + analytics.form_snippet(lang) + "</form>")
            self.assertEqual(analytics.lead_forms_without_source(html), 0, lang)


# ── формы ─────────────────────────────────────────────────────────────────────

class TestFormKinds(unittest.TestCase):
    def test_a_contact_form_is_a_lead_form(self):
        self.assertEqual(kinds(LEAD), ["lead"])
        self.assertEqual(analytics.lead_forms_without_source(LEAD), 1)

    def test_a_russian_callback_form_with_one_phone_is_a_lead_form(self):
        html = ('<form><input name="phone" placeholder="Телефон">'
                '<button>Перезвоните мне</button></form>')
        self.assertEqual(kinds(html), ["lead"])
        html = '<form><input type="tel" name="x"><button>Call me</button></form>'
        self.assertEqual(kinds(html), ["lead"])

    def test_search_forms_are_not_lead_forms(self):
        for html in ('<form role="search" action="/search"><input name="q"></form>',
                     '<form><input type="search" name="text"><input type="email" name="e"></form>',
                     '<form action="/find"><input name="q"><button>Go</button></form>',
                     '<form action="/search" id="search"><input name="query"></form>'):
            self.assertNotEqual(kinds(html), ["lead"], html)
            self.assertEqual(analytics.lead_forms_without_source(html), 0, html)

    def test_subscription_forms_are_not_lead_forms(self):
        for html in ('<form><input type="email" name="email"><button>Go</button></form>',
                     '<form><input name="name"><input type="email" name="email">'
                     '<button>Подписаться на рассылку</button></form>',
                     '<form class="newsletter"><input name="first"><input type="email" '
                     'name="email"><input type="submit" value="Join"></form>',
                     '<form><input name="n"><input type="email" name="e">'
                     '<input type="submit" value="Subscribe"></form>'):
            self.assertEqual(kinds(html), ["subscribe"], html)

    def test_login_and_signup_forms_are_skipped(self):
        html = ('<form><input type="email" name="email"><input type="password" name="pw">'
                '<button>Log in</button></form>')
        self.assertEqual(kinds(html), ["login"])

    def test_comment_and_checkout_forms_are_skipped(self):
        html = ('<form id="commentform" action="/wp-comments-post.php"><input name="author">'
                '<input type="email" name="email"><textarea name="comment"></textarea></form>')
        self.assertEqual(kinds(html), ["other"])
        html = ('<form action="/checkout"><input name="name"><input type="email" '
                'name="billing_email"><input name="address"></form>')
        self.assertEqual(kinds(html), ["other"])

    def test_a_form_without_contact_fields_is_not_a_lead_form(self):
        html = '<form><select name="size"><option>S</option></select><input name="qty"></form>'
        self.assertEqual(kinds(html), ["no-contact"])

    def test_forms_in_template_noscript_and_comments_are_not_live(self):
        for wrap in ("<template>{}</template>", "<noscript>{}</noscript>", "<!-- {} -->"):
            self.assertEqual(analytics.lead_forms_without_source(wrap.format(LEAD)), 0, wrap)

    def test_source_field_variants(self):
        fields = (
            '<input name="lead_source">',
            '<select name="how_did_you_hear"><option>Google</option></select>',
            '<label>Как вы о нас узнали?<input name="x1"></label>',
            '<label for="w">Where did you hear about us?</label><input id="w" name="w">',
            '<input name="referral" placeholder="Who referred you?">',
            '<p>Источник</p><input name="src_free">',
            '<select name="channel"><option>ChatGPT</option><option>Perplexity</option>'
            '<option>Other</option></select>',
        )
        for field in fields:
            html = LEAD.replace("<button>", field + "<button>")
            self.assertEqual(analytics.lead_forms_without_source(html), 0, field)

    def test_a_hidden_utm_field_is_not_a_question(self):
        html = LEAD.replace("<button>", '<input type="hidden" name="utm_source" value="x">'
                                        "<button>")
        self.assertEqual(analytics.lead_forms_without_source(html), 1)

    def test_one_ai_option_alone_is_not_a_source_question(self):
        html = LEAD.replace("<button>", '<select name="topic"><option>Claude integration'
                                        "</option><option>Billing</option></select><button>")
        self.assertEqual(analytics.lead_forms_without_source(html), 1)

    def test_broken_markup_does_not_crash(self):
        self.assertIsInstance(analytics.lead_forms_without_source("<form><input name='a"), int)
        self.assertEqual(analytics.forms_in("<p>no forms</p>"), [])


class TestCheckForms(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-133forms-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        root = os.path.join(self.dir, "site")
        write(os.path.join(root, "index.html"), page(
            "Home", '<form><input type="email" name="email"><button>Subscribe</button></form>'))
        write(os.path.join(root, "contact", "index.html"), page("Contact", LEAD))
        write(os.path.join(root, "about", "index.html"), page(
            "About", LEAD.replace("<button>", '<input name="lead_source"><button>')))
        self.root = root

    def check(self, *extra):
        out = os.path.join(self.dir, "r.html")
        code, printed = run("check", self.root, "--site", SITE, "--out", out, *extra)
        with open(os.path.join(self.dir, "r.json"), encoding="utf-8") as fh:
            return json.load(fh), printed

    def test_only_with_the_flag(self):
        data, _ = self.check()
        self.assertFalse([i for i in data["issues"] if i["code"] == "no-source-field"])
        self.assertFalse(data["coverage"]["forms"])

    def test_the_lead_form_without_a_source_field_is_reported_as_info(self):
        data, _ = self.check("--forms")
        found = [(i["level"], i["url"]) for i in data["issues"] if i["code"] == "no-source-field"]
        self.assertEqual(found, [("info", f"{SITE}/contact/")])
        self.assertTrue(data["coverage"]["forms"])

    def test_a_run_without_the_flag_is_not_a_fix(self):
        """База с --forms, прогон без него: находка не исправлена, а не проверялась."""
        self.check("--forms")
        base = os.path.join(self.dir, "base.json")
        shutil.copy(os.path.join(self.dir, "r.json"), base)
        data, _ = self.check("--baseline", base)
        self.assertNotIn("no-source-field", [i["code"] for i in data["baseline"]["fixed"]])

    def test_the_code_is_registered(self):
        self.assertIn("no-source-field", report.CODE_HELP)
        self.assertIn("no-source-field", repair.FIX)
        self.assertIn("no-source-field", checks.CODE_WEIGHT)
        self.assertIn("indexgap analytics --form", repair._fix("no-source-field"))

    def test_the_finding_promises_nothing(self):
        issues = analytics.check_forms([])
        self.assertEqual(issues, [])
        text = report._help("no-source-field").lower()
        for word in ("гарант", "позици", "цитир"):
            self.assertNotIn(word, text)


# ── логи: люди из ИИ ──────────────────────────────────────────────────────────

BROWSER = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
           "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
GPTBOT = "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; GPTBot/1.2; +https://openai.com/gptbot)"


def combined(path, referer, ua, status=200, ip="203.0.113.7"):
    return (f'{ip} - - [04/Dec/2026:10:00:00 +0000] "GET {path} HTTP/1.1" {status} 512 '
            f'"{referer}" "{ua}"\n')


class TestReferrerInLogs(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-133logs-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def log(self, lines, name="access.log"):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("".join(lines))
        return path

    def test_combined_and_json_lines_carry_the_referrer(self):
        hit = crawlers.parse_line(combined("/a/", "https://chatgpt.com/", BROWSER))
        self.assertEqual(hit["referer"], "https://chatgpt.com/")
        hit = crawlers.parse_line(json.dumps({"path": "/a/", "status": 200, "userAgent": BROWSER,
                                              "referer": "https://claude.ai/"}))
        self.assertEqual(hit["referer"], "https://claude.ai/")
        hit = crawlers.parse_line(json.dumps({"ClientRequestPath": "/a/", "EdgeResponseStatus": 200,
                                              "ClientRequestUserAgent": BROWSER,
                                              "ClientRequestReferer": "https://perplexity.ai/"}))
        self.assertEqual(hit["referer"], "https://perplexity.ai/")
        hit = crawlers.parse_line(json.dumps({"request": {"uri": "/a/", "headers": {
            "User-Agent": [BROWSER], "Referer": ["https://grok.com/"]}}, "status": 200}))
        self.assertEqual(hit["referer"], "https://grok.com/")

    def test_people_from_assistants_are_counted(self):
        path = self.log([
            combined("/pricing/", "https://chatgpt.com/", BROWSER),
            combined("/pricing/", "https://www.perplexity.ai/search/x", BROWSER),
            combined("/docs/?utm_source=chatgpt.com", "-", BROWSER),
            combined("/", "https://www.google.com/", BROWSER),
            combined("/app.js", "https://chatgpt.com/", BROWSER),          # не страница
            combined("/gone/", "https://chatgpt.com/", BROWSER, status=404),
            combined("/pricing/", "https://chatgpt.com/", "curl/8.4.0"),     # не человек
            combined("/pricing/", "https://chatgpt.com/", GPTBOT),           # бот, не переход
        ])
        logs = crawlers.read_logs([path], site=SITE)
        ref = logs["ai_referrals"]
        self.assertEqual(ref["total"], 3)
        self.assertEqual(ref["assistants"][0], {"name": "ChatGPT", "visits": 2})
        self.assertIn({"path": "/pricing/", "visits": 2}, ref["pages"])
        self.assertIn("GPTBot", logs["bots"])

    def test_a_log_of_people_only_is_not_an_error(self):
        path = self.log([combined("/a/", "https://claude.ai/", BROWSER)])
        logs = crawlers.read_logs([path], site=SITE)
        self.assertEqual(logs["ai_referrals"]["total"], 1)
        self.assertEqual(logs["bots"], {})

    def test_a_log_with_neither_is_still_an_error(self):
        path = self.log([combined("/a/", "https://www.google.com/", BROWSER)])
        with self.assertRaises(crawlers.SourceError):
            crawlers.read_logs([path], site=SITE)

    def test_doctor_prints_and_saves_the_summary(self):
        root = os.path.join(self.dir, "site")
        write(os.path.join(root, "index.html"), page("Home", ""))
        write(os.path.join(root, "pricing", "index.html"), page("Pricing", ""))
        path = self.log([combined("/pricing/", "https://gemini.google.com/", BROWSER),
                         combined("/", "-", GPTBOT)])
        out = os.path.join(self.dir, "d.html")
        code, printed = run("doctor", root, "--site", SITE, "--logs", path, "--out", out)
        self.assertEqual(code, 0, printed)
        self.assertIn("Люди из ИИ-ассистентов", printed)
        self.assertIn("Gemini", printed)
        self.assertIn("нижняя граница", printed)
        with open(os.path.join(self.dir, "d.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["ai_referrals"]["total"], 1)

    def test_doctor_says_when_there_are_none(self):
        root = os.path.join(self.dir, "site")
        write(os.path.join(root, "index.html"), page("Home", ""))
        path = self.log([combined("/", "-", GPTBOT)])
        code, printed = run("doctor", root, "--site", SITE, "--logs", path,
                            "--out", os.path.join(self.dir, "d.html"))
        self.assertIn("Переходов людей из ИИ-ассистентов по реферу в логах нет", printed)


if __name__ == "__main__":
    unittest.main()
