# -*- coding: utf-8 -*-
"""
3.3: robots.txt глазами Яндекса и web_search Алисы AI.

* `YandexAdditionalBot` — то же имя, что `YandexAdditional`: запрет для любого
  убирает материалы из ответов Алисы AI
  (https://yandex.ru/support/webmaster/ru/adding-site/indexing-prohibition).
* YandexComBot и YaComBot в bots.json; YandexComBot не соблюдает
  `User-agent: *`, и `robots-blocks-all` говорит об этом, когда robots.txt
  пишет о Яндексе. У роботов Яндекса — автономные системы AS13238, AS208722,
  AS212066 (https://yandex.ru/support/webmaster/ru/robot-workings/check-yandex-robots).
* `robots-yandex-unsupported` — больше 500 КБ, кириллица, Host и Crawl-delay
  (https://yandex.ru/support/webmaster/ru/controlling-robot/robots-txt).
* `robots-clean-param-invalid` и `robots-clean-param-redundant`
  (https://yandex.ru/support/webmaster/ru/robot-workings/clean-param).
* `cite.yandex`: регион, объём контекста и домены инструмента web_search.
* ГигаЧат: в API нет встроенной функции веб-поиска; краулера Сбер не называет.
"""

import os
import unittest
from unittest import mock

import language  # noqa: F401  — закрепляет русский язык вывода
from indexgap import aeo, cite, crawlers, findings, prompts, refdata
from indexgap.core import SourceError
from indexgap.findings_ru import WHY_RU

NEW_CODES = ("robots-yandex-unsupported", "robots-clean-param-invalid",
             "robots-clean-param-redundant")


def found(text, code=None):
    issues = aeo.check_robots(aeo.parse_robots(text))
    return [i for i in issues if code is None or i[2] == code]


class TestYandexAdditionalBot(unittest.TestCase):
    def test_bot_alias_fires_the_finding(self):
        (level, where, _, message), = found(
            "User-agent: *\nAllow: /\n\nUser-agent: YandexAdditionalBot\nDisallow: /\n",
            "yandex-additional-blocked")
        self.assertEqual((level, where), ("warning", "robots.txt"))
        self.assertIn("YandexAdditionalBot", message)
        self.assertIn("Алиса AI", message)

    def test_alias_is_not_counted_twice_or_as_ai_crawler(self):
        issues = found("User-agent: YandexAdditional\nUser-agent: YandexAdditionalBot\n"
                       "Disallow: /\n\nUser-agent: *\nAllow: /\n")
        codes = [i[2] for i in issues]
        self.assertEqual(codes.count("yandex-additional-blocked"), 1)
        self.assertNotIn("ai-crawler-blocked", codes)
        # Своё имя — прежний текст.
        message = [i[3] for i in issues if i[2] == "yandex-additional-blocked"][0]
        self.assertIn("закрывает YandexAdditional:", message)

    def test_parse_keeps_the_group_name(self):
        robots = aeo.parse_robots("User-agent: YandexAdditionalBot\nDisallow: /\n")
        self.assertIn("yandexadditionalbot", robots["rules"])
        self.assertEqual(aeo.ROBOTS_ALIASES["yandexadditionalbot"], "yandexadditional")

    def test_partial_disallow_does_not_fire(self):
        self.assertEqual(found("User-agent: YandexAdditionalBot\nDisallow: /private/\n",
                               "yandex-additional-blocked"), [])

    def test_content_signal_counts_the_alias(self):
        robots = aeo.parse_robots("User-agent: YandexAdditionalBot\n"
                                  "Content-Signal: ai-input=no\nAllow: /\n")
        codes = [i[2] for i in aeo.check_content_signals(robots)]
        self.assertIn("content-signal-blocks-ai-answers", codes)


class TestYandexBots(unittest.TestCase):
    def setUp(self):
        self.bots = {b["name"]: b for b in refdata.load("bots.json")["bots"]}

    def test_com_bots_are_registered(self):
        com, ya = self.bots["YandexComBot"], self.bots["YaComBot"]
        for bot in (com, ya):
            self.assertEqual(bot["index"], "yandex")
            self.assertEqual(bot["purpose"], "search")
            self.assertEqual(bot["rdns"], self.bots["YandexBot"]["rdns"])
            self.assertEqual(bot["checked"], "official-page")
        self.assertIs(com["follows_star"], False)
        self.assertIs(ya["follows_star"], True)
        self.assertEqual(crawlers.identify(
            "Mozilla/5.0 (compatible; YandexComBot/3.0; +http://ya.cc/bots)")[0], "YandexComBot")
        self.assertEqual(crawlers.identify(
            "Mozilla/5.0 (compatible; YaComBot/3.0; +http://ya.cc/bots)")[0], "YaComBot")
        # YandexBot узнаётся по-прежнему.
        self.assertEqual(crawlers.identify(
            "Mozilla/5.0 (compatible; YandexBot/3.0; +http://yandex.com/bots)")[0], "YandexBot")
        self.assertEqual(crawlers.RDNS["YandexComBot"], ("yandex.ru", "yandex.net", "yandex.com"))

    def test_yandex_entries_carry_asn(self):
        for name, bot in self.bots.items():
            if bot["operator"] == "Yandex":
                self.assertEqual(bot["asn"], ["AS13238", "AS208722", "AS212066"], name)
        self.assertEqual(self.bots["YandexAdditional"]["aliases"], ["YandexAdditionalBot"])
        # Новый ключ не мешает реестру: копия отдаётся целиком.
        self.assertIn("asn", {k for b in crawlers.registry() for k in b})

    def test_gigachat_is_unverified_like_xai(self):
        data = refdata.load("bots.json")
        giga = [u for u in data["unverified"] if u["index"] == "gigachat"][0]
        xai = [u for u in data["unverified"] if u["index"] == "xai"][0]
        self.assertLessEqual(set(xai), set(giga))
        self.assertNotIn("token", giga)
        self.assertIn("crawler name", giga["reason"])
        self.assertTrue(giga["source_url"].startswith("https://developers.sber.ru/"))
        self.assertNotIn("gigachat", set(crawlers.INDEX.values()))
        self.assertEqual(crawlers.identify("Mozilla/5.0 (compatible; GigaChat/1.0)"), ())

    def test_data_file_date(self):
        self.assertEqual(refdata.load("bots.json")["date"], "2026-12-21")


class TestBlocksAllAndYandexComBot(unittest.TestCase):
    STAR = "User-agent: *\nDisallow: /\n"

    def message(self, text):
        (_, _, _, message), = found(text, "robots-blocks-all")
        return message

    def test_plain_star_block_is_unchanged(self):
        self.assertEqual(self.message(self.STAR),
                         "Disallow: / для всех агентов — сайт закрыт от всех поисковиков целиком")

    def test_note_when_the_file_talks_about_yandex(self):
        message = self.message(self.STAR + "\nUser-agent: YandexAdditional\nDisallow: /\n")
        self.assertTrue(message.startswith("Disallow: / для всех агентов — сайт закрыт"))
        self.assertIn("YandexComBot", message)
        self.assertIn("User-agent: YandexComBot", message)
        message = self.message(self.STAR + "Clean-param: ref\n")
        self.assertIn("YandexComBot", message)

    def test_no_note_when_yandexcombot_has_its_own_group(self):
        message = self.message(self.STAR + "\nUser-agent: YandexComBot\nDisallow: /\n"
                               "\nUser-agent: YandexAdditional\nDisallow: /\n")
        self.assertNotIn("YandexComBot (", message)

    def test_no_note_when_yandex_is_open(self):
        message = self.message(self.STAR + "\nUser-agent: Yandex\nAllow: /\n")
        self.assertIn("кроме yandex", message)
        self.assertNotIn("YandexComBot", message)

    def test_own_yandexcombot_block_is_reported(self):
        issues = found("User-agent: *\nAllow: /\n\nUser-agent: YandexComBot\nDisallow: /\n",
                       "robots-blocks-all")
        self.assertEqual(len(issues), 1)
        self.assertIn("yandexcombot", issues[0][3])


class TestYandexUnsupported(unittest.TestCase):
    def test_host_and_crawl_delay(self):
        (level, _, _, message), = found("User-agent: *\nDisallow: /admin/\nCrawl-delay: 2\n"
                                        "Host: shop.example\nSitemap: https://shop.example/s.xml\n",
                                        "robots-yandex-unsupported")
        self.assertEqual(level, "info")
        self.assertIn("Crawl-delay, Host", message)
        self.assertIn("не называет", message)
        self.assertNotIn("игнор", message)

    def test_supported_and_content_signal_are_quiet(self):
        self.assertEqual(found("User-agent: *\nDisallow: /a/\nAllow: /a/b\n"
                               "Content-Signal: ai-train=no\nClean-param: sort\n"
                               "Sitemap: https://shop.example/s.xml\n",
                               "robots-yandex-unsupported"), [])

    def test_cyrillic(self):
        (_, _, _, message), = found("User-agent: *\nDisallow: /каталог/\n"
                                    "Sitemap: https://shop.example/s.xml\n",
                                    "robots-yandex-unsupported")
        self.assertIn("строки 2", message)
        self.assertIn("Punycode", message)
        self.assertEqual(found("User-agent: *\nDisallow: /%D0%BA/\n# каталог\n",
                               "robots-yandex-unsupported"), [])

    def test_size_over_500_kb(self):
        text = "User-agent: *\n" + "Disallow: /x/abcdefghij\n" * 25000
        robots = aeo.parse_robots(text)
        self.assertGreater(robots["size"], aeo.YANDEX_ROBOTS_LIMIT)
        messages = [i[3] for i in aeo.check_robots(robots)
                    if i[2] == "robots-yandex-unsupported"]
        self.assertEqual(len(messages), 1)
        self.assertIn("500 КБ", messages[0])
        self.assertIn("разрешающим всё", messages[0])
        small = aeo.parse_robots("User-agent: *\nDisallow: /x/\n")
        self.assertEqual([i for i in aeo.check_robots(small)
                          if i[2] == "robots-yandex-unsupported"], [])


class TestCleanParam(unittest.TestCase):
    def test_collected_with_lines(self):
        robots = aeo.parse_robots("User-agent: Yandex\nDisallow:\nClean-param: ref /some_dir/\n"
                                  "Clean-param: sid&sort\n")
        self.assertEqual(robots["clean_params"], [{"line": 3, "value": "ref /some_dir/"},
                                                  {"line": 4, "value": "sid&sort"}])
        # Clean-param закрывает перечисление агентов, как и прежде.
        self.assertEqual(robots["rules"]["yandex"], {"disallow": [""], "allow": []})

    def test_valid_rules_are_quiet(self):
        for rule in ("ref", "s&ref /forum*/showthread.php", "sid /index.php",
                     "abc /forum/showthread.php", "sort&order /catalog/-x_y.z"):
            self.assertEqual(aeo.clean_param_problem(rule), "", rule)

    def test_invalid_rules(self):
        cases = {"": "нет ни одного параметра",
                 "ref /a/ extra": "лишнее",
                 "a&&b": "пустой параметр",
                 "ref /каталог/": "A-Za-z0-9",
                 "ref /a?b": "A-Za-z0-9",
                 "p" * 501: "500"}
        for rule, needle in cases.items():
            self.assertIn(needle, aeo.clean_param_problem(rule), rule)
        issues = found("User-agent: Yandex\nDisallow:\nClean-param: ref /a?b\n",
                       "robots-clean-param-invalid")
        (level, _, _, message), = issues
        self.assertEqual(level, "warning")
        self.assertIn("строка 3", message)

    def test_redundant_auto_dropped_tags(self):
        (level, _, _, message), = found(
            "User-agent: Yandex\nDisallow:\nClean-param: utm_source&utm_medium&ysclid\n"
            "Clean-param: yrclid /catalog/\nClean-param: utm_source&sort\n",
            "robots-clean-param-redundant")
        self.assertEqual(level, "info")
        self.assertIn("строки 3, 4", message)
        self.assertEqual(found("User-agent: *\nDisallow:\nClean-param: utm_source&sort\n",
                               "robots-clean-param-redundant"), [])


class TestFindingRecords(unittest.TestCase):
    def test_records_and_russian_why(self):
        for code in NEW_CODES:
            record = findings.get(code)
            self.assertEqual(record.family, "robots", code)
            self.assertEqual(record.scope, "site", code)
            self.assertTrue(record.why and WHY_RU[code], code)
        self.assertEqual(findings.get("robots-clean-param-invalid").stability, "stable")


ENV = {"YANDEX_API_KEY": "k", "YANDEX_FOLDER_ID": "b1gfolder"}
REPLY = {"id": "r", "output": [{"type": "message", "content": [
    {"type": "output_text", "text": "Lumenly.", "annotations": [
        {"type": "url_citation", "url": "https://bestapps.example/ru"}]}]}]}


def tools(cfg=None):
    with mock.patch.object(cite, "_post", return_value=REPLY) as post:
        cite.ask("yandex", "best invoicing tool", cfg, ENV)
    return post.call_args[0][1]["tools"]


class TestYandexWebSearch(unittest.TestCase):
    def test_default_request_is_unchanged(self):
        self.assertEqual(tools(), [{"type": "web_search"}])
        self.assertEqual(tools({"yandex": {"model": "yandexgpt/latest"}}), [{"type": "web_search"}])

    def test_options_are_passed(self):
        got = tools({"yandex": {"region": 213, "search_context_size": "High",
                                "allowed_domains": ["shop.example", "docs.example"]}})
        self.assertEqual(got, [{"type": "web_search", "user_location": {"region": "213"},
                                "search_context_size": "high",
                                "filters": {"allowed_domains": ["shop.example", "docs.example"]}}])

    def test_api_shaped_keys(self):
        got = tools({"yandex": {"user_location": {"region": "2"},
                                "filters": {"allowed_domains": "shop.example"}}})
        self.assertEqual(got, [{"type": "web_search", "user_location": {"region": "2"},
                                "filters": {"allowed_domains": ["shop.example"]}}])

    def test_bad_values_are_errors(self):
        with self.assertRaises(SourceError):
            tools({"yandex": {"search_context_size": "huge"}})
        with self.assertRaises(SourceError):
            tools({"yandex": {"allowed_domains": [f"d{i}.example" for i in range(6)]}})
        with self.assertRaises(SourceError):
            tools({"yandex": {"allowed_domains": {"a": 1}}})


class TestGigaChatNote(unittest.TestCase):
    def test_note_names_the_builtin_functions(self):
        note = prompts.ENGINES["gigachat"][1]
        self.assertIn("встроенной функции веб-поиска", note)
        fixture = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixture", "131", "prompts.csv")
        text = prompts.pack(prompts.read_prompts(fixture))
        self.assertIn("text2image, get_file_content и text2model3d", text)
        self.assertIn("только в приложении", text)


if __name__ == "__main__":
    unittest.main()
