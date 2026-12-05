# -*- coding: utf-8 -*-
"""
ИИ-браузеры и браузеры с ИИ: что о них видно в логах и переходах.

Собрано из:
- test_133_ai_browsers.py — 1.33, ИИ-браузеры: что о них видно, а что нет.
- test_220_ai_browsers.py — 2.2, обычные браузеры с ИИ в `data/ai_browsers.json`: Firefox, Яндекс Браузер
"""

import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

import language  # noqa: F401  — закрепляет русский язык вывода

from indexgap import (
    ai_browsers, analytics, cite, cli, core, crawlers, integrations, prompts, refdata,
)


# ============================================================================
# test_133_ai_browsers.py
#
# 1.33, ИИ-браузеры: что о них видно, а что нет.
#
# * `data/ai_browsers.json`: у каждой записи источник и дата, индекс в именах
#   markets.json; закрытый ChatGPT Atlas не участвует.
# * Логи: агенты ИИ-браузеров — отдельная группа, не краулеры и не люди.
#   Узнаются только по документированному токену User-Agent (Google-Agent,
#   Claude-Agent) и по `Signature-Agent` Web Bot Auth, если лог пишет заголовки
#   (Caddy, Cloudflare Logpush RequestHeaders, nginx JSON). Comet, Neon, Dia и
#   прочие с обычным User-Agent Chrome остаются людьми — и вывод это говорит.
# * Рефереры: edgeservices.bing.com (Copilot в Edge), genspark.ai.
# * cite: провайдер brave-answers — поток SSE с кадрами `<citation>`.
# * Папки ручного сбора для ассистентов браузеров.
# ============================================================================


SITE = "https://lumenly.example"
CHROME = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36")
GOOGLE_AGENT = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko; "
                "compatible; Google-Agent; +https://developers.google.com/crawling/docs/"
                "crawlers-fetchers/google-agent) Chrome/141.0.0.0 Safari/537.36")
CLAUDE_AGENT = CHROME + " Claude-Agent/1.0"
SEARCHBOT = ("Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; "
             "OAI-SearchBot/1.0; +https://openai.com/searchbot")
WBA_INPUT = ('sig1=("@authority" "signature-agent");created=1765000000;'
             'keyid="poqkLGiymh_W0uP6PZFw-dvez3QJT5SolqXBCW38r0U";tag="web-bot-auth"')


def combined(path, ua, status=200, referer="-"):
    return (f'198.51.100.7 - - [02/Dec/2026:10:00:00 +0000] "GET {path} HTTP/1.1" '
            f'{status} 512 "{referer}" "{ua}"')


def caddy(path, ua, sig_agent=None, status=200):
    headers = {"User-Agent": [ua]}
    if sig_agent is not None:
        headers["Signature-Agent"] = [sig_agent]
        headers["Signature-Input"] = [WBA_INPUT]
        headers["Signature"] = ["sig1=:AAAA:"]
    return json.dumps({"request": {"uri": path, "host": "lumenly.example", "method": "GET",
                                   "headers": headers}, "status": status})


def logpush(path, ua, sig_agent=None):
    record = {"ClientRequestURI": path, "ClientRequestHost": "lumenly.example",
              "ClientRequestMethod": "GET", "ClientRequestUserAgent": ua,
              "EdgeResponseStatus": 200, "EdgeStartTimestamp": "2026-12-02T10:00:00Z"}
    if sig_agent is not None:
        record["RequestHeaders"] = {"signature-agent": sig_agent, "signature-input": WBA_INPUT}
    return json.dumps(record)


class TestData(unittest.TestCase):
    def test_every_entry_has_source_and_date(self):
        ref = ai_browsers.data()
        self.assertTrue(ref["source"] and ref["date"])
        known_indexes = set(analytics.load_data("engines_map.json")["indexes"])
        for entry in ai_browsers.entries(include_closed=True):
            self.assertTrue(entry.get("sources"), entry["id"])
            self.assertTrue(entry.get("date"), entry["id"])
            self.assertIn(entry["kind"], ("browser", "hosted-agent", "assistant"))
            self.assertIn("ua_tokens", entry["detection"])
            if entry.get("index"):
                self.assertIn(entry["index"], known_indexes, entry["id"])

    def test_atlas_is_closed_and_left_out(self):
        ids = {e["id"] for e in ai_browsers.entries()}
        self.assertNotIn("chatgpt-atlas", ids)
        atlas = [e for e in ai_browsers.entries(include_closed=True) if e["id"] == "chatgpt-atlas"]
        self.assertEqual(atlas[0]["closed"], "2026-08-09")

    def test_local_browsers_are_not_claimed_detectable(self):
        rows = {r["id"]: r for r in ai_browsers.table()}
        for name in ("comet", "opera-neon", "dia", "edge-copilot", "chrome-gemini", "brave-leo",
                     "genspark", "fellou"):
            self.assertFalse(rows[name]["detectable"], name)
        for name in ("google-agent", "claude-agent", "chatgpt-agent"):
            self.assertTrue(rows[name]["detectable"], name)

    def test_index_mapping(self):
        rows = {r["id"]: r["index"] for r in ai_browsers.table()}
        self.assertEqual(rows["comet"], "perplexity")
        self.assertEqual(rows["edge-copilot"], "bing")
        self.assertEqual(rows["chrome-gemini"], "google")
        self.assertEqual(rows["brave-leo"], "brave")
        self.assertIsNone(rows["opera-neon"])

    def test_api_points_to_existing_cite_providers(self):
        for entry in ai_browsers.entries():
            api = entry.get("api")
            if api:
                self.assertIn(api["provider"], cite.PROVIDERS, entry["id"])
                self.assertIn(api["env"], cite.PROVIDERS[api["provider"]]["env"])


class TestIdentify(unittest.TestCase):
    def test_signature_agent_forms(self):
        self.assertEqual(ai_browsers.signature_host('"https://chatgpt.com"'), "chatgpt.com")
        self.assertEqual(ai_browsers.signature_host('g="https://agent.bot.goog"'), "agent.bot.goog")
        self.assertEqual(ai_browsers.signature_host(["https://signer.example/keys"]),
                         "signer.example")
        self.assertEqual(ai_browsers.signature_host(""), "")
        self.assertEqual(ai_browsers.signature_host("-"), "")
        self.assertEqual(ai_browsers.signature_host("nonsense"), "")

    def test_chrome_alone_is_not_an_agent(self):
        self.assertEqual(ai_browsers.identify(CHROME), {})

    def test_signed_chatgpt_agent(self):
        got = ai_browsers.identify(CHROME, '"https://chatgpt.com"', WBA_INPUT)
        self.assertEqual((got["id"], got["how"], got["signed"]),
                         ("chatgpt-agent", "signature", True))

    def test_tokens(self):
        self.assertEqual(ai_browsers.identify(GOOGLE_AGENT)["id"], "google-agent")
        self.assertEqual(ai_browsers.identify(CLAUDE_AGENT)["id"], "claude-agent")
        signed = ai_browsers.identify(GOOGLE_AGENT, 'g="https://agent.bot.goog"')
        self.assertEqual((signed["how"], signed["signed"]), ("ua", True))

    def test_unknown_signer_is_named_by_host(self):
        got = ai_browsers.identify(CHROME, '"https://keys.gatehouse.example"')
        self.assertEqual((got["name"], got["known"]), ("keys.gatehouse.example", False))

    def test_web_bot_auth_input_without_agent(self):
        got = ai_browsers.identify(CHROME, "", WBA_INPUT)
        self.assertTrue(got["signed"])
        self.assertFalse(ai_browsers.identify(CHROME, "", 'sig1=();tag="other"'))


class LogCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-aib-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def log(self, lines, name="access.log"):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        return path


class TestParse(LogCase):
    def test_caddy_headers(self):
        hit = crawlers.parse_line(caddy("/a/", CHROME, '"https://chatgpt.com"'))
        self.assertEqual(hit["sig_agent"], '"https://chatgpt.com"')
        self.assertIn("web-bot-auth", hit["sig_input"])

    def test_logpush_request_headers(self):
        hit = crawlers.parse_line(logpush("/a/", CHROME, 'g="https://agent.bot.goog"'))
        self.assertEqual(hit["sig_agent"], 'g="https://agent.bot.goog"')

    def test_nginx_flat_field(self):
        hit = crawlers.parse_line(json.dumps({"uri": "/a/", "status": 200, "user_agent": CHROME,
                                              "http_signature_agent": '"https://chatgpt.com"'}))
        self.assertEqual(hit["sig_agent"], '"https://chatgpt.com"')

    def test_no_headers_no_keys(self):
        self.assertNotIn("sig_agent", crawlers.parse_line(logpush("/a/", CHROME)))
        self.assertNotIn("sig_agent", crawlers.parse_line(combined("/a/", CHROME)))


class TestReadLogs(LogCase):
    def test_agents_are_a_group_of_their_own(self):
        path = self.log([
            caddy("/pricing/", CHROME, '"https://chatgpt.com"'),
            caddy("/pricing/", CHROME, '"https://chatgpt.com"'),
            caddy("/docs/", GOOGLE_AGENT, 'g="https://agent.bot.goog"'),
            caddy("/docs/", CLAUDE_AGENT),
            caddy("/blog/", SEARCHBOT),
            caddy("/blog/", CHROME),                      # человек или Comet — не отличить
        ])
        logs = crawlers.read_logs([path], SITE)
        self.assertEqual(set(logs["bots"]), {"OAI-SearchBot"})
        agents = {r["id"]: r for r in logs["ai_agents"]["agents"]}
        self.assertEqual(set(agents), {"chatgpt-agent", "google-agent", "claude-agent"})
        self.assertEqual(agents["chatgpt-agent"]["hits"], 2)
        self.assertEqual(agents["chatgpt-agent"]["signed"], 2)
        self.assertEqual(agents["claude-agent"]["how"], "ua")
        self.assertEqual(logs["ai_agents"]["total"], 4)
        self.assertGreater(logs["ai_agents"]["signature_header_lines"], 0)
        self.assertIn("Perplexity Comet", logs["ai_agents"]["undetectable"])

    def test_signed_crawler_stays_a_crawler(self):
        path = self.log([caddy("/a/", SEARCHBOT, '"https://chatgpt.com"')])
        logs = crawlers.read_logs([path], SITE)
        self.assertEqual(logs["bots"]["OAI-SearchBot"]["signed"], 1)
        self.assertEqual(logs["ai_agents"]["total"], 0)

    def test_log_with_only_agents_is_accepted(self):
        path = self.log([caddy("/a/", CHROME, '"https://chatgpt.com"')])
        logs = crawlers.read_logs([path], SITE)
        self.assertEqual(logs["bot_hits"], 0)
        self.assertEqual(logs["ai_agents"]["total"], 1)

    def test_agent_pages_count_as_opened_by_ai(self):
        root = os.path.join(self.dir, "site")
        for name in ("a", "b"):
            os.makedirs(os.path.join(root, name))
            with open(os.path.join(root, name, "index.html"), "w", encoding="utf-8") as fh:
                fh.write(f"<html><head><title>{name} page title long</title></head>"
                         f"<body><h1>{name}</h1><p>{'text ' * 200}</p></body></html>")
        pages, _ = core.load_pages(root, SITE)
        path = self.log([caddy("/a/", CHROME, '"https://chatgpt.com"')])
        crawl = crawlers.coverage(pages, crawlers.read_logs([path], SITE))
        self.assertEqual(crawl["agent_fetched"], [SITE + "/a/"])
        self.assertEqual(crawl["ai_fetched_count"], 1)
        self.assertFalse(any("нет ни одного бота ИИ-поиска" in n for n in crawl["notes"]))


class TestOutput(LogCase):
    def doctor(self, lines):
        path = self.log(lines)
        root = os.path.join(self.dir, "site")
        for name in ("", "a", "b"):
            os.makedirs(os.path.join(root, name), exist_ok=True)
            with open(os.path.join(root, name, "index.html"), "w", encoding="utf-8") as fh:
                fh.write(f"<html lang=en><head><title>Lumenly {name} page</title></head>"
                         f"<body><h1>Lumenly {name}</h1><p>{'text ' * 120}</p></body></html>")
        out = os.path.join(self.dir, "report.html")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main(["doctor", root, "--logs", path, "--site", SITE, "--out", out])
        with open(os.path.splitext(out)[0] + ".json", encoding="utf-8") as fh:
            return code, buf.getvalue(), json.load(fh)

    def test_console_and_json(self):
        code, text, data = self.doctor([caddy("/a/", CHROME, '"https://chatgpt.com"'),
                                        caddy("/b/", SEARCHBOT)])
        self.assertEqual(code, 0)
        self.assertIn("Агенты ИИ-браузеров (отдельно от краулеров и от людей): 1", text)
        self.assertIn("подпись не проверялась", text)
        self.assertIn("Не отличить от человека", text)
        self.assertIn("Perplexity Comet", text)
        self.assertEqual(data["ai_browser_agents"]["agents"][0]["id"], "chatgpt-agent")

    def test_combined_log_says_headers_are_missing(self):
        _, text, data = self.doctor([combined("/b/", SEARCHBOT), combined("/a/", CHROME)])
        self.assertIn("Агентов ИИ-браузеров в логе не найдено", text)
        self.assertIn("нет заголовка Signature-Agent", text)
        self.assertEqual(data["ai_browser_agents"]["total"], 0)

    def test_english(self):
        from indexgap import i18n
        result = {"total": 1, "pages": [{"path": "/a/", "visits": 1}],
                  "agents": [{"id": "chatgpt-agent", "name": "ChatGPT agent", "how": "signature",
                              "hits": 1, "pages": 1, "signed": 1, "forbidden": 0}],
                  "signature_header_lines": 0, "undetectable": ["Dia"]}
        os.environ["INDEXGAP_LANG"] = "en"
        i18n.set_lang("en")
        try:
            text = "\n".join(ai_browsers.lines(result))
        finally:
            os.environ["INDEXGAP_LANG"] = "ru"
            i18n.set_lang("ru")
        self.assertIn("AI browser agents", text)
        self.assertIn("Indistinguishable from a person: Dia", text)
        self.assertNotRegex(text, "[А-Яа-яЁё]")


class TestReferrers(unittest.TestCase):
    def test_edge_sidebar_and_genspark(self):
        self.assertEqual(analytics.classify("https://edgeservices.bing.com/edgesvc/chat"), "Copilot")
        self.assertEqual(analytics.classify("https://www.genspark.ai/agents?id=1"), "Genspark")
        self.assertEqual(analytics.classify("https://www.bing.com/search?q=x"), "")

    def test_regexes_carry_them(self):
        self.assertIn(r"edgeservices\.bing\.com", analytics.ga4_regex())
        self.assertIn(r"genspark\.ai", analytics.ga4_regex())

    def test_logs_count_a_genspark_click_as_a_person(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "a.log")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(combined("/a/", CHROME, referer="https://www.genspark.ai/") + "\n")
            logs = crawlers.read_logs([path], SITE)
        self.assertEqual(logs["ai_referrals"]["assistants"], [{"name": "Genspark", "visits": 1}])
        self.assertEqual(logs["ai_agents"]["total"], 0)


SSE = "\n".join([
    'data: {"choices":[{"delta":{"content":"Lumenly is a good "}}]}',
    'data: {"choices":[{"delta":{"content":"choice<citation>{\\"number\\":1,\\"url\\":'
    '\\"https://lumenly.example/pricing\\",\\"start_index\\":0}</citation>"}}]}',
    'data: {"choices":[{"delta":{"content":" and Keystone<citation>{\\"number\\":2,'
    '\\"url\\":\\"https://review.example/top\\"}</citation><citation>{\\"number\\":1,'
    '\\"url\\":\\"https://lumenly.example/pricing\\"}</citation>"}}]}',
    'data: not json',
    'data: {"choices":[{"delta":{"content":"<usage>{\\"X-Request-Total-Cost\\":0.01}</usage>"}}]}',
    "data: [DONE]",
    'data: {"choices":[{"delta":{"content":"after done"}}]}',
])


class TestBraveAnswers(unittest.TestCase):
    ENV = {"BRAVE_ANSWERS_API_KEY": "k-test"}

    def test_registered(self):
        meta = cite.PROVIDERS["brave-answers"]
        self.assertEqual(meta["env"], ("BRAVE_ANSWERS_API_KEY",))
        self.assertNotIn("brave-answers", cite.available({"BRAVE_API_KEY": "x"}))
        self.assertIn("brave-answers", cite.available(self.ENV))

    def test_sse_content(self):
        text = cite.sse_content(SSE)
        self.assertNotIn("after done", text)
        self.assertTrue(text.startswith("Lumenly is a good choice<citation>"))

    def test_answer_sources_and_text(self):
        got = cite._brave_answer({"content": cite.sse_content(SSE)})
        self.assertEqual(got["urls"], ["https://lumenly.example/pricing",
                                       "https://review.example/top"])
        self.assertEqual(got["text"], "Lumenly is a good choice and Keystone")

    def test_request(self):
        reply = {"content": cite.sse_content(SSE)}
        with mock.patch.object(cite, "_post_stream", return_value=reply) as post, \
                mock.patch.object(cite, "_post") as plain:
            got = cite.ask("brave-answers", "best invoicing tool",
                           {"brave-answers": {"country": "DE", "language": "de"}}, self.ENV)
        plain.assert_not_called()
        url, payload, headers = post.call_args[0]
        self.assertEqual(url, "https://api.search.brave.com/res/v1/chat/completions")
        self.assertEqual(headers, {"X-Subscription-Token": "k-test"})
        self.assertTrue(payload["stream"] and payload["enable_citations"])
        self.assertEqual((payload["model"], payload["country"], payload["language"]),
                         ("brave", "DE", "de"))
        self.assertEqual(len(got["urls"]), 2)

    def test_no_country_by_default(self):
        with mock.patch.object(cite, "_post_stream", return_value={"content": ""}) as post:
            cite.ask("brave-answers", "q", None, self.ENV)
        payload = post.call_args[0][1]
        self.assertNotIn("country", payload)

    def test_integrations_lists_it_without_free_check(self):
        rows = {i["name"]: i for i in integrations.entries(env={})}
        self.assertIn("brave-answers", rows)
        self.assertIsNone(rows["brave-answers"]["free_check"])
        self.assertTrue(rows["brave-answers"]["docs_url"])

    def test_dry_run_sends_nothing(self):
        buf = io.StringIO()
        with mock.patch.dict(os.environ, self.ENV, clear=False), \
                mock.patch.object(cite, "_post_stream") as post, \
                contextlib.redirect_stdout(buf):
            code = cli.main(["cite", "--domain", "lumenly.example", "--prompt", "q",
                             "--provider", "brave-answers"])
        self.assertEqual(code, 0)
        post.assert_not_called()
        self.assertIn("4 $ за 1000 поисков", buf.getvalue())


class TestFolders(unittest.TestCase):
    def test_browser_folders(self):
        for folder, key in (("comet", "comet"), ("Perplexity-Comet", "comet"),
                            ("opera_neon", "neon"), ("Dia", "dia"), ("brave-leo", "leo"),
                            ("genspark", "genspark"), ("fellou", "fellou"),
                            ("edge-copilot", "copilot"), ("gemini-in-chrome", "gemini")):
            self.assertEqual(prompts.engine_key(folder), key, folder)

    def test_pack_explains_empty_tab(self):
        import pathlib
        fix = pathlib.Path(__file__).parent / "fixture"
        csvs = sorted(fix.rglob("prompts.csv"))
        self.assertTrue(csvs)
        text = prompts.pack(prompts.read_prompts(str(csvs[0])))
        for key in ("comet", "neon", "dia", "leo"):
            self.assertIn(f"`{key}`", text)
        self.assertIn("новой пустой вкладке", text)


# ============================================================================
# test_220_ai_browsers.py
#
# 2.2, обычные браузеры с ИИ в `data/ai_browsers.json`: Firefox, Яндекс Браузер
# с Алисой AI, Safari с Apple Intelligence, Samsung Internet, Opera One/GX с
# Opera AI, браузер DuckDuckGo с Duck.ai, Kagi Orion и Vivaldi без ИИ.
#
# * У каждой записи источники, дата и те же поля, что у остальных; `checked`
#   в словаре bots.json; `bots` ссылается на bots.json, а не копирует его.
# * `assistant` и `no-ai` не попадают в список «не отличить от человека».
# * Реферер duck.ai — переход из ИИ; рефереры поисковиков — нет.
# * Папки ручного сбора: aria, duckai, kagi; Яндекс Браузер — alice.
# ============================================================================


NEW = ("firefox", "yandex-browser", "safari", "samsung-internet", "opera-one",
       "duckduckgo-browser", "orion", "vivaldi")
# Поля, которые есть у каждой записи справочника.
REQUIRED = ("id", "name", "vendor", "kind", "status", "surface", "index", "api", "detection",
            "robots", "controls", "confirmed", "sources", "date")
CHECKED = ("official-page", "official-page-search", "not-verified")


def fixture_prompts():
    import pathlib
    csvs = sorted((pathlib.Path(__file__).parent / "fixture").rglob("prompts.csv"))
    return prompts.read_prompts(str(csvs[0]))


def by_id():
    return {e["id"]: e for e in ai_browsers.entries(include_closed=True)}


class TestEntries(unittest.TestCase):
    def test_new_browsers_are_present(self):
        rows = by_id()
        for name in NEW:
            self.assertIn(name, rows)
        self.assertIn("opera-neon", rows)            # Neon остаётся отдельной записью

    def test_every_entry_has_the_common_fields(self):
        for entry in ai_browsers.entries(include_closed=True):
            for field in REQUIRED:
                self.assertIn(field, entry, (entry["id"], field))
            self.assertTrue(entry["sources"], entry["id"])
            for url in entry["sources"]:
                self.assertTrue(url.startswith("https://"), (entry["id"], url))
            self.assertRegex(entry["date"], r"^\d{4}-\d{2}-\d{2}$")
            self.assertIn(entry["kind"], ("browser", "hosted-agent", "assistant"))
            self.assertIn(entry["status"], ("active", "sunsetting", "closed", "no-ai"))
            det = entry["detection"]
            for key in ("ua_tokens", "signature_agents", "referrers"):
                self.assertIsInstance(det[key], list, (entry["id"], key))
            for part in (det["how"], entry["robots"], entry["controls"]):
                self.assertTrue(part["ru"] and part["en"], entry["id"])
            for field in entry["confirmed"]:            # поле записи или detection
                self.assertTrue(field in entry or field in det, (entry["id"], field))

    def test_new_entries_say_how_they_were_checked(self):
        rows = by_id()
        for name in NEW:
            entry = rows[name]
            self.assertIn(entry.get("checked"), CHECKED, name)
            self.assertEqual(entry["date"], "2026-12-05", name)
            if entry["checked"] == "official-page-search":
                self.assertIn("search index", entry.get("notes", ""), name)
            self.assertIsInstance(entry.get("bots"), list, name)
        self.assertEqual(rows["yandex-browser"]["checked"], "official-page")
        self.assertEqual(ai_browsers.data()["date"], "2026-12-05")

    def test_bots_point_to_bots_json(self):
        known = {b["name"] for b in refdata.load("bots.json")["bots"]}
        for entry in ai_browsers.entries(include_closed=True):
            for name in entry.get("bots") or ():
                self.assertIn(name, known, entry["id"])
        rows = by_id()
        self.assertEqual(rows["yandex-browser"]["bots"], ["YandexBot", "YandexAdditional"])
        self.assertEqual(rows["safari"]["bots"], ["Applebot", "Applebot-Extended"])
        self.assertIn("DuckAssistBot", rows["duckduckgo-browser"]["bots"])

    def test_indexes_and_apis(self):
        rows = {r["id"]: r for r in ai_browsers.table()}
        self.assertEqual(rows["yandex-browser"]["index"], "yandex")
        self.assertEqual(rows["safari"]["index"], "apple")
        self.assertEqual(rows["samsung-internet"]["index"], "perplexity")
        self.assertEqual(rows["duckduckgo-browser"]["index"], "bing")
        for name in ("firefox", "opera-one", "orion", "vivaldi"):
            self.assertIsNone(rows[name]["index"], name)
        self.assertEqual(rows["yandex-browser"]["bots"], ["YandexBot", "YandexAdditional"])
        entries = by_id()
        self.assertEqual(entries["yandex-browser"]["api"]["provider"], "yandex")
        self.assertEqual(entries["samsung-internet"]["api"]["provider"], "perplexity")
        for name in NEW:
            api = entries[name]["api"]
            if api:
                self.assertIn(api["env"], cite.PROVIDERS[api["provider"]]["env"], name)

    def test_yandex_entry_rests_on_yandex_pages(self):
        entry = by_id()["yandex-browser"]
        self.assertTrue(all(u.startswith("https://yandex.ru/support/") for u in entry["sources"]))
        self.assertIn("YandexAdditional", entry["robots"]["ru"])
        self.assertIn("robots", entry["confirmed"])

    def test_vivaldi_has_no_ai(self):
        entry = by_id()["vivaldi"]
        self.assertEqual(entry["status"], "no-ai")
        self.assertIsNone(entry["api"])
        self.assertFalse(ai_browsers.browses(entry))


class TestWhoIsIndistinguishable(unittest.TestCase):
    def test_assistants_are_not_agents(self):
        rows = by_id()
        for name in ("firefox", "yandex-browser", "safari", "opera-one",
                     "duckduckgo-browser", "orion"):
            self.assertEqual(rows[name]["kind"], "assistant", name)
            self.assertFalse(ai_browsers.browses(rows[name]), name)
        self.assertTrue(ai_browsers.browses(rows["comet"]))
        self.assertTrue(ai_browsers.browses(rows["samsung-internet"]))
        self.assertFalse(ai_browsers.browses(rows["chatgpt-atlas"]))

    def test_summary_lists_only_browsing_agents(self):
        hidden = ai_browsers.summary([])["undetectable"]
        self.assertIn("Perplexity Comet", hidden)
        self.assertIn("Samsung Browsing Assist", hidden)
        for label in ("Firefox Smart Window", "Alice AI in Yandex Browser", "Vivaldi",
                      "Apple Intelligence in Safari", "Duck.ai"):
            self.assertNotIn(label, hidden)

    def test_ordinary_browsers_are_people(self):
        firefox = "Mozilla/5.0 (X11; Linux x86_64; rv:146.0) Gecko/20100101 Firefox/146.0"
        yabrowser = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like "
                     "Gecko) Chrome/140.0.0.0 YaBrowser/25.10.0.0 Safari/537.36")
        for ua in (firefox, yabrowser):
            self.assertEqual(ai_browsers.identify(ua), {})


class TestReferrersAiBrowsers220(unittest.TestCase):
    def test_duck_ai(self):
        self.assertEqual(analytics.classify("https://duck.ai/chat?q=1"), "Duck.ai")
        self.assertEqual(analytics.classify("https://duckduckgo.com/?q=x"), "")
        self.assertEqual(analytics.classify("https://notduck.ai/"), "")
        self.assertIn(r"duck\.ai", analytics.ga4_regex())
        self.assertIn("duck[.]ai", analytics.metrika_regex())
        self.assertIn("duck.ai", by_id()["duckduckgo-browser"]["detection"]["referrers"])

    def test_alice_hosts_stay_alice(self):
        self.assertEqual(analytics.classify("https://alice.yandex.ru/"), "Alice AI")
        self.assertEqual(analytics.classify("https://ya.ru/search?text=x"), "")

    def test_every_browser_referrer_is_classified(self):
        for entry in ai_browsers.entries():
            for host in entry["detection"]["referrers"]:
                self.assertTrue(analytics.classify("https://" + host + "/"), host)

    def test_referrers_file_dated(self):
        self.assertEqual(analytics.referrers()["date"], "2026-12-05")


class TestFoldersAiBrowsers220(unittest.TestCase):
    def test_new_folders(self):
        for folder, key in (("aria", "aria"), ("Opera-AI", "aria"), ("opera_gx", "aria"),
                            ("duck.ai", "duckai"), ("DuckDuckGo-AI", "duckai"),
                            ("kagi-assistant", "kagi"), ("Orion", "kagi"),
                            ("yandex-browser", "alice"), ("YaBrowser", "alice")):
            self.assertEqual(prompts.engine_key(folder), key, folder)

    def test_pack_mentions_them(self):
        text = prompts.pack(fixture_prompts())
        for key in ("aria", "duckai", "kagi"):
            self.assertIn(f"`{key}`", text)
        self.assertIn("Яндекс Браузере — в `alice`", text)


class TestOutputAiBrowsers220(unittest.TestCase):
    def test_english_strings(self):
        from indexgap import i18n
        os.environ["INDEXGAP_LANG"] = "en"
        i18n.set_lang("en")
        try:
            text = prompts.pack(fixture_prompts())
        finally:
            os.environ["INDEXGAP_LANG"] = "ru"
            i18n.set_lang("ru")
        self.assertIn("Alice AI in Yandex Browser into `alice`", text)
        self.assertIn("Kagi search results", text)
        self.assertNotIn("ассистент браузера", text)

    def test_logs_console_names_samsung_not_firefox(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "a.log")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write('198.51.100.7 - - [02/Dec/2026:10:00:00 +0000] "GET /a/ HTTP/1.1" 200 '
                         '512 "https://duck.ai/" "Mozilla/5.0 Firefox/146.0"\n')
            logs = crawlers.read_logs([path], "https://lumenly.example")
        self.assertEqual(logs["ai_referrals"]["assistants"], [{"name": "Duck.ai", "visits": 1}])
        text = "\n".join(ai_browsers.lines(logs["ai_agents"]))
        self.assertIn("Samsung Browsing Assist", text)
        self.assertNotIn("Firefox", text)


if __name__ == "__main__":
    unittest.main()
