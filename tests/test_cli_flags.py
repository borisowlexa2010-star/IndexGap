# -*- coding: utf-8 -*-
"""
2.4, «словарь флагов»: одно имя флага — один смысл во всех командах.

Правила — раздел «Flag vocabulary» в STABILITY.md:

* во внешний сервис пишет только `--send`; любое чтение из сети включается
  явно — точечным флагом или общим `--online`;
* `--online` есть у каждой команды с флагом чтения из сети и включает ровно
  её чтения (cli.ONLINE_READS);
* у флага, имя которого значило разное в разных командах, с 2.4 своё имя в
  каждой; старые имена в 2.4 предупреждали, 3.0 их удалил, а 3.0.1 вернул
  тихими синонимами (stability.FLAG_ALIASES): старое имя разбирается ровно
  как в 2.4, ничего не печатает и не показывается в справке;
* рынок везде задаётся `--market` (запятые, группы ARAB и GCC); `--countries`
  — его тихий синоним.
"""

import argparse
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401  — закрепляет русский язык вывода
import nonetwork  # noqa: F401
from helpers import REPO_ROOT, needs_repo_files, run, write

from indexgap import cli, i18n, mcp_server, stability

MARK = "indexgap: предупреждение:"
SITE = "https://shop.example"

# Все флаги всех команд выпуска 2.3.0 → dest (снято с build_parser() 2.3.0).
# Каждый из них обязан разбираться и в 3.x — в тот же dest и с тем же
# значением, без единой строки в stderr. Старые имена (`notify`, `--gsc`,
# `--countries`…) — тихие синонимы, но тоже здесь: IndexGap имён не удаляет.
BASELINE_2_3 = {
    'status': {'--config': 'config'},
    'init': {'--agents': 'agents', '--content': 'content', '--dataset': 'dataset',
             '--force': 'force', '--key': 'key', '--profile': 'profile', '--site': 'site'},
    'skills': {'--agent': 'agent', '--dry-run': 'dry_run', '--global': 'is_global',
               '--json': 'json', '--only': 'only', '--out': 'out', '--project': 'project'},
    'plan': {'--brief': 'brief', '--json': 'json', '--keyword': 'keyword',
             '--min-filled': 'min_filled', '--min-words': 'min_words', '--out-dir': 'out_dir',
             '--pattern': 'pattern', '--positions': 'positions', '--write': 'write'},
    'check': {'--baseline': 'baseline', '--config': 'config', '--dataset': 'dataset',
              '--forms': 'forms', '--gsc': 'gsc', '--home': 'home', '--indexed': 'indexed',
              '--keyword': 'keyword', '--no-aeo': 'no_aeo', '--no-content': 'no_content',
              '--out': 'out', '--profile': 'profile', '--robots': 'robots', '--site': 'site',
              '--sitemap': 'sitemap', '--strict': 'strict'},
    'diff': {'--config': 'config', '--dataset': 'dataset', '--home': 'home',
             '--keyword': 'keyword', '--no-checks': 'no_checks', '--out': 'out',
             '--profile': 'profile', '--site': 'site', '--strict': 'strict'},
    'brief': {'--config': 'config', '--dataset': 'dataset', '--home': 'home',
              '--keyword': 'keyword', '--limit': 'limit', '--no-aeo': 'no_aeo',
              '--no-content': 'no_content', '--out-dir': 'out_dir', '--profile': 'profile',
              '--robots': 'robots', '--site': 'site', '--write': 'write'},
    'sitemap': {'--config': 'config', '--force': 'force', '--home': 'home',
                '--manifest': 'manifest', '--out-dir': 'out_dir', '--profile': 'profile',
                '--public-prefix': 'public_prefix', '--site': 'site'},
    'notify': {'--config': 'config', '--first': 'first', '--home': 'home', '--key': 'key',
               '--key-dir': 'key_dir', '--key-location': 'key_location',
               '--manifest': 'manifest', '--offline': 'offline', '--out-dir': 'out_dir',
               '--profile': 'profile', '--send': 'send', '--site': 'site',
               '--write-key': 'write_key', '--yandex-recrawl': 'yandex_recrawl'},
    'indexnow': {'--changed': 'changed', '--config': 'config', '--fetch': 'fetch',
                 '--first': 'first', '--key': 'key', '--key-dir': 'key_dir',
                 '--key-location': 'key_location', '--manifest': 'manifest',
                 '--offline': 'offline', '--out-dir': 'out_dir', '--portfolio': 'portfolio',
                 '--rotate': 'rotate', '--send': 'send', '--since': 'since', '--site': 'site',
                 '--sitemap': 'sitemap', '--source': 'source', '--urls': 'urls',
                 '--write-key': 'write_key', '--yandex-recrawl': 'yandex_recrawl'},
    'bing': {'--changed': 'changed', '--config': 'config', '--fetch': 'fetch',
             '--out-dir': 'out_dir', '--send': 'send', '--since': 'since', '--site': 'site',
             '--sitemap': 'sitemap', '--source': 'source', '--urls': 'urls'},
    'portfolio': {'--out': 'out', '--reports': 'reports', '--strict': 'strict'},
    'cite': {'--against': 'against', '--baseline': 'baseline', '--brand': 'brand',
             '--brave-site': 'brave_site', '--common-crawl': 'common_crawl',
             '--dataset': 'dataset', '--domain': 'domain', '--facts': 'facts',
             '--fetch': 'fetch', '--import': 'import_', '--keyword': 'keyword',
             '--limit': 'limit', '--out': 'out', '--prompt': 'prompt', '--prompts': 'prompts',
             '--provider': 'provider', '--root': 'root', '--runs': 'runs', '--send': 'send',
             '--site': 'site', '--targets': 'targets'},
    'prompts': {'--brand': 'brand', '--category-words': 'category_words',
                '--engines': 'engines', '--out': 'out', '--strict': 'strict'},
    'analytics': {'--form': 'form', '--form-lang': 'form_lang', '--ga4': 'ga4',
                  '--metrika': 'metrika', '--out': 'out'},
    'listings': {'--brand': 'brand', '--fetch': 'fetch', '--only': 'only', '--out': 'out'},
    'domain-check': {'--delay': 'delay', '--fetch': 'fetch', '--from': 'since',
                     '--json': 'json', '--links': 'links', '--offline': 'offline',
                     '--project': 'project', '--samples': 'samples', '--save': 'save',
                     '--snapshots': 'snapshots', '--to': 'until', '--topic': 'topic'},
    'ctr-gap': {'--compare': 'compare', '--config': 'config', '--dir': 'dir',
                '--min-impressions': 'min_impressions', '--min-rows': 'min_rows',
                '--out': 'out', '--positions': 'positions', '--serp': 'serp',
                '--site': 'site', '--targets': 'targets', '--window': 'window'},
    'entity': {'--brand': 'brand', '--common-crawl': 'common_crawl', '--config': 'config',
               '--fetch': 'fetch', '--out': 'out', '--strict': 'strict'},
    'maps': {'--brand': 'brand', '--config': 'config', '--countries': 'countries',
             '--fetch': 'fetch', '--json': 'json', '--out': 'out', '--perf': 'perf',
             '--stats': 'stats', '--strict': 'strict'},
    'crawlers': {'--days': 'days', '--import': 'fmt', '--json': 'json', '--out': 'out',
                 '--root': 'root', '--site': 'site', '--sitemap': 'sitemap'},
    'markets': {'--config': 'config', '--countries': 'countries', '--json': 'json'},
    'engines': {'--cite': 'cite', '--config': 'config', '--countries': 'countries',
                '--doctor': 'doctor', '--indexed': 'indexed', '--json': 'json',
                '--logs': 'logs', '--map': 'map', '--portfolio': 'portfolio',
                '--robots': 'robots', '--site': 'site', '--strict': 'strict',
                '--visits': 'visits'},
    'integrations': {'--connectors': 'connectors', '--force': 'force', '--group': 'group',
                     '--json': 'json', '--no-check': 'no_check', '--send': 'send'},
    'timeline': {'--cite': 'cite_runs', '--config': 'config', '--history': 'history',
                 '--min-lines': 'min_lines', '--never-days': 'never_days', '--out': 'out',
                 '--perf': 'perf', '--site': 'site', '--sitemap': 'sitemap', '--top': 'top',
                 '--window': 'window'},
    'doctor': {'--baseline': 'baseline', '--cite': 'cite', '--config': 'config',
               '--gsc': 'gsc', '--history': 'history', '--home': 'home',
               '--indexed': 'indexed', '--live': 'live', '--logs': 'logs',
               '--market': 'market', '--out': 'out', '--probe-bots': 'probe_bots',
               '--probe-robots': 'probe_robots', '--profile': 'profile', '--send': 'send',
               '--site': 'site', '--sitemap': 'sitemap', '--verify-bots': 'verify_bots'},
    'fetch': {'--all': 'all', '--browser': 'browser',
              '--browser-no-sandbox': 'browser_no_sandbox', '--crawl': 'crawl',
              '--delay': 'delay', '--jobs': 'jobs', '--limit': 'limit',
              '--out-dir': 'out_dir', '--render': 'render', '--sitemap': 'sitemap'},
}

# Переименования 2.4: (команда, старое имя, новое имя). Старое — тихий синоним.
RENAMED = [
    ("markets", "--countries", "--market"),
    ("engines", "--countries", "--market"),
    ("maps", "--countries", "--market"),
    ("maps", "--perf", "--gbp-performance"),
    ("timeline", "--perf", "--search-performance"),
    ("cite", "--import", "--import-answers"),
    ("crawlers", "--import", "--import-format"),
    ("crawlers", "--json", "--json-out"),
    ("plan", "--json", "--json-out"),
    ("domain-check", "--offline", "--cdx-file"),
    ("init", "--key", "--new-key"),
]

# Прочие старые имена: (argv со старым именем, argv с новым) — разбор даёт то же.
OTHER_ALIASES = [
    (["check", "--gsc", "gsc.csv"], ["check", "--indexed", "google=gsc.csv"]),
    (["doctor", "--gsc", "gsc.csv"], ["doctor", "--indexed", "google=gsc.csv"]),
    (["check", "--indexed", "a.csv", "--gsc", "gsc.csv"],
     ["check", "--indexed", "a.csv", "--indexed", "google=gsc.csv"]),
]

# Минимальный argv команды, чтобы разбор дошёл до флагов.
PREFIX = {"indexnow": ["indexnow", "push"], "bing": ["bing", "pull"],
          "topvisor": ["topvisor", "projects"],
          "domain-check": ["domain-check", "old.example", "--project", "p.json"],
          "crawlers": ["crawlers", "--import-format", "raw", "access.log"],
          "integrations": ["integrations"]}

# Значение флага с аргументом по (команда, флаг); иначе — первый из choices или файл.
VALUE = {("crawlers", "--import-format"): "raw", ("crawlers", "--import"): "raw"}

# Чтения из сети, которые обязан включать `--online`, по командам.
ONLINE = {
    "indexnow": {"fetch"}, "bing": {"fetch"}, "topvisor": {"fetch"}, "cite": {"fetch"},
    "listings": {"fetch"},
    "domain-check": {"fetch"}, "entity": {"fetch"}, "maps": {"fetch"},
    "doctor": {"live", "probe_bots", "probe_robots", "verify_bots"},
    "integrations": {"send"},
}

# Флаги, которые ходят в сеть сами по себе (по имени). Команда с любым из них
# обязана принимать --online. `--send` у integrations — чтение (проверка
# ключей); у остальных команд это запись и в --online не входит.
NETWORK_READ_FLAGS = {"--fetch", "--live", "--probe-bots", "--probe-robots", "--verify-bots"}

# Одно имя — разные dest или форма значения. Каждое исключение — с причиной:
# смысл тот же, отличается только форма.
ALLOWED_SHAPES = {
    "--cite": "один и тот же JSON `indexgap cite`; у timeline он в dest cite_runs",
    "--market": "doctor хранит рынок в dest market (проверки CN), остальные — в countries",
    "--out": "файл результата; у timeline можно повторять (.json и .csv)",
    "--sitemap": "sitemap.xml; indexnow и bing берут один, остальные — несколько",
}


def parser():
    return cli.build_parser()


def parse(argv):
    p = parser()
    args, extra = p.parse_known_args(argv)
    extra = cli._fill_late_positionals(p, args, extra)
    if extra:
        raise AssertionError(f"не разобрано: {extra}")
    return args


def commands_of(p=None):
    """Все команды разборщика: из справки и старые имена (stability.COMMAND_ALIASES)."""
    p = p or parser()
    return {**p._subparsers_map, **p._aliases_map}


def actions(command):
    return [a for a in commands_of()[command]._actions
            if a.option_strings and not isinstance(a, argparse._HelpAction)]


def value_for(command, flag, action):
    if (command, flag) in VALUE:
        return VALUE[(command, flag)]
    if action.choices:
        return list(action.choices)[0]
    if action.type in (int, float):
        return "3"
    return "x.json"


def minimal_argv(command, skip=None):
    """Команда и её обязательные аргументы (кроме `skip`) — чтобы разбор дошёл до флага."""
    argv, tail = [command], []
    for action in commands_of()[command]._actions:
        if action is skip or isinstance(action, argparse._HelpAction):
            continue
        if not action.option_strings and action.nargs in (None, "+"):
            argv.append(str(value_for(command, action.dest, action)))
        elif action.option_strings and action.required:
            tail += [action.option_strings[0], str(value_for(command, action.option_strings[0],
                                                             action))]
    return argv + tail


def argv_for(command, flag, action):
    prefix = list(PREFIX.get(command, [command]))
    if action.nargs == 0:
        return prefix + [flag]
    return prefix + [flag, str(value_for(command, flag, action))]


def visible(args):
    return {k: v for k, v in vars(args).items() if not k.startswith("_")}


def run_split(*argv):
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", err):
        try:
            code = cli.main(list(argv))
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop(stability.ENV, None)
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)

    def path(self, *parts):
        return os.path.join(self.dir, *parts)


def alias_argv(command, old, new):
    """argv команды со старым именем флага (значение — как у нового)."""
    action = next(a for a in actions(command) if new in a.option_strings)
    argv = argv_for(command, new, action)
    if (command, new) == ("crawlers", "--import-format"):
        # --import-format уже в PREFIX: заменяем его там, второго не нужно.
        return [old if a == new else a for a in argv[:-2]]
    return [old if a == new else a for a in argv]


class TestOldFlagsStillParse(Base):
    """Каждый флаг 2.3.0 разбирается в 3.x в тот же dest и с тем же значением."""

    def test_every_2_3_flag_is_accepted_with_the_same_dest(self):
        commands = commands_of()
        for command, flags in BASELINE_2_3.items():
            self.assertIn(command, commands)
            by_option = {o: a for a in actions(command) for o in a.option_strings}
            for flag, dest in flags.items():
                with self.subTest(command=command, flag=flag):
                    self.assertIn(flag, by_option)
                    self.assertEqual(by_option[flag].dest, dest)

    def test_every_2_3_flag_parses_to_its_value_silently(self):
        for command, flags in BASELINE_2_3.items():
            by_option = {o: a for a in actions(command) for o in a.option_strings}
            for flag, dest in flags.items():
                action = by_option[flag]
                argv = minimal_argv(command, skip=action) + argv_for(command, flag, action)[
                    len(PREFIX.get(command, [command])):]
                with self.subTest(command=command, flag=flag):
                    err = io.StringIO()
                    with mock.patch.object(sys, "stderr", err):
                        args = parse(argv)
                    self.assertEqual(err.getvalue(), "")
                    got = getattr(args, dest)
                    if action.nargs == 0:
                        self.assertEqual(got, action.const)
                    else:
                        value = argv[len(argv) - 1 - argv[::-1].index(flag) + 1]
                        want = action.type(value) if callable(action.type) else value
                        self.assertIn(want, got if isinstance(got, list) else [got])

    def test_aliases_are_exactly_the_table(self):
        table = {(c, old): new for c, old, new in RENAMED}
        table.update({("check", "--gsc"): "--indexed google=FILE",
                      ("doctor", "--gsc"): "--indexed google=FILE",
                      ("integrations", "--no-check"): None,
                      ("engines", "--map"): "indexgap markets"})
        self.assertEqual(stability.FLAG_ALIASES, table)
        self.assertEqual(stability.COMMAND_ALIASES,
                         {"notify": "indexgap indexnow push --source manifest"})

    def test_concrete_values(self):
        self.assertEqual(parse(["markets", "--market", "RU,KZ"]).countries, ["RU,KZ"])
        self.assertEqual(parse(["maps", "--gbp-performance", "gbp.json"]).perf, ["gbp.json"])
        self.assertEqual(parse(["timeline", "--search-performance", "a.csv",
                                "--search-performance", "b.csv"]).perf, ["a.csv", "b.csv"])
        self.assertEqual(parse(["cite", "--import-answers", "a/", "--import-answers",
                                "b/"]).import_, ["a/", "b/"])
        self.assertEqual(parse(["crawlers", "--import-format", "cloudflare", "f.json"]).fmt,
                         "cloudflare")
        self.assertEqual(parse(["crawlers", "--import-format", "raw", "f.log", "--json-out",
                                "c.json"]).json, "c.json")
        self.assertEqual(parse(["plan", "--json-out", "plan.json"]).json, "plan.json")
        self.assertEqual(parse(["domain-check", "a.example", "--project", "p.json",
                                "--cdx-file", "cdx.json"]).offline, "cdx.json")
        self.assertIs(parse(["init", "--new-key"]).key, True)
        self.assertEqual(parse(["engines", "--market", "RU", "--market", "GCC"]).countries,
                         ["RU", "GCC"])
        # Старые имена — те же значения, что в 2.4.
        self.assertEqual(parse(["markets", "--countries", "RU,KZ"]).countries, ["RU,KZ"])
        self.assertEqual(parse(["maps", "--perf", "gbp.json"]).perf, ["gbp.json"])
        self.assertEqual(parse(["timeline", "--perf", "a.csv", "--search-performance",
                                "b.csv"]).perf, ["a.csv", "b.csv"])
        self.assertEqual(parse(["cite", "--import", "a/", "--import-answers",
                                "b/"]).import_, ["a/", "b/"])
        self.assertEqual(parse(["crawlers", "--import", "cloudflare", "f.json"]).fmt,
                         "cloudflare")
        self.assertEqual(parse(["crawlers", "--import", "raw", "f.log", "--json",
                                "c.json"]).json, "c.json")
        self.assertEqual(parse(["plan", "--json", "plan.json"]).json, "plan.json")
        self.assertEqual(parse(["domain-check", "a.example", "--project", "p.json",
                                "--offline", "cdx.json"]).offline, "cdx.json")
        self.assertIs(parse(["init", "--key"]).key, True)
        self.assertEqual(parse(["engines", "--countries", "RU", "--market", "GCC"]).countries,
                         ["RU", "GCC"])
        self.assertEqual(parse(["check", "--gsc", "g.csv"]).gsc, "g.csv")
        self.assertIs(parse(["engines", "--map"]).map, True)
        self.assertIs(parse(["integrations", "--no-check"]).no_check, True)

    def test_crawlers_format_is_still_required(self):
        with self.assertRaises(SystemExit):
            with mock.patch.object(sys, "stderr", io.StringIO()):
                parser().parse_args(["crawlers", "f.log"])

    def test_market_takes_groups_and_lists(self):
        code, out = run("markets", "--market", "GCC", "--market", "ru", "--json")
        self.assertEqual(code, 0)
        codes = [m["code"] for m in json.loads(out)["markets"]]
        self.assertEqual(codes[-1], "RU")
        self.assertIn("SA", codes)
        self.assertIn("AE", codes)
        self.assertNotIn("EG", codes)

    def test_market_defaults_to_the_config(self):
        write(self.path("indexgap.json"), json.dumps({"site": SITE, "markets": ["KZ"]}))
        code, out = run("markets", "--config", self.path("indexgap.json"), "--json")
        self.assertEqual(code, 0)
        self.assertEqual([m["code"] for m in json.loads(out)["markets"]], ["KZ"])

    def test_doctor_market_expands_groups(self):
        from indexgap import china
        args = parse(["doctor", "--market", "ARAB"])
        with mock.patch.object(sys, "stdout", io.StringIO()) as printed:
            cn = cli._china_market(args, {})
        self.assertFalse(cn)
        self.assertIn("SA", printed.getvalue())
        self.assertNotIn("ARAB", printed.getvalue())
        args = parse(["doctor", "--market", "cn,US"])
        with mock.patch.object(sys, "stdout", io.StringIO()):
            self.assertTrue(cli._china_market(args, {}))
        self.assertEqual(china.markets(["CN"]), {"CN"})

    def test_late_positional_still_works(self):
        args = parse(["indexnow", "push", "--source", "manifest", "--online", "public"])
        self.assertEqual(args.root, "public")
        self.assertTrue(args.online)
        args = parse(["timeline", "--search-performance", "p.csv", "content"])
        self.assertEqual(args.root, "content")


class TestOnline(Base):
    """`--online` у каждой команды с чтением из сети и включает ровно её чтения."""

    def test_online_matches_the_documented_table(self):
        self.assertEqual({c: {cli._flag_dest(f) for f in flags}
                          for c, flags in cli.ONLINE_READS.items()}, ONLINE)

    def test_every_command_with_a_network_read_accepts_online(self):
        for command, sub in parser()._subparsers_map.items():
            options = {o for a in sub._actions for o in a.option_strings}
            with self.subTest(command=command):
                if options & NETWORK_READ_FLAGS or command in ONLINE:
                    self.assertIn("--online", options)
                    self.assertIn(command, ONLINE)
                else:
                    self.assertNotIn("--online", options)

    def test_online_turns_on_exactly_the_reads(self):
        for command, dests in ONLINE.items():
            with self.subTest(command=command):
                base = parse(list(PREFIX.get(command, [command])))
                args = parse(list(PREFIX.get(command, [command])) + ["--online"])
                cli._apply_online(args)
                cli._apply_online(base)
                changed = {k for k, v in visible(args).items()
                           if k != "online" and visible(base).get(k) != v}
                self.assertEqual(changed, dests)
                self.assertTrue(all(getattr(args, d) is True for d in dests))
                self.assertEqual(set(args._online_set), dests)

    def test_without_online_nothing_is_turned_on(self):
        for command, dests in ONLINE.items():
            with self.subTest(command=command):
                args = parse(list(PREFIX.get(command, [command])))
                cli._apply_online(args)
                self.assertFalse(any(getattr(args, d) for d in dests))

    def test_specific_flags_still_work_alone(self):
        args = parse(["doctor", "--probe-bots"])
        cli._apply_online(args)
        self.assertTrue(args.probe_bots)
        self.assertFalse(args.live or args.probe_robots or args.verify_bots)

    def test_online_never_sends(self):
        for command in ONLINE:
            if command == "integrations":
                continue                      # там --send — проверка ключей, чтение
            with self.subTest(command=command):
                args = parse(list(PREFIX.get(command, [command])) + ["--online"])
                cli._apply_online(args)
                self.assertFalse(getattr(args, "send", False))

    def test_help_explains_what_online_turns_on(self):
        code, out = run("doctor", "--help")
        self.assertEqual(code, 0)
        self.assertIn("--online", out)
        self.assertIn("--verify-bots", out.split("--online", 1)[1])

    def site(self):
        site = self.path("site")
        write(os.path.join(site, "index.html"),
              "<html><head><title>Главная страница магазина</title></head>"
              "<body><h1>Магазин</h1><p>Текст.</p></body></html>")
        write(os.path.join(site, "sitemap.xml"),
              '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/'
              f'0.9"><url><loc>{SITE}/</loc></url></urlset>')
        return site

    def test_doctor_online_runs_the_probes(self):
        site = self.site()
        with mock.patch("indexgap.crawlers.probe_bots", return_value=None) as bots, \
                mock.patch("indexgap.crawlers.probe_robots", return_value=None) as robots:
            code, out = run("doctor", site, "--site", SITE, "--online", "--sitemap",
                            os.path.join(site, "sitemap.xml"), "--out", self.path("d.html"))
        self.assertEqual(code, 0, out)
        bots.assert_called_once()
        robots.assert_called_once()

    def test_doctor_online_runs_the_live_check_and_bot_verification(self):
        site = self.site()
        log = self.path("access.log")
        write(log, '66.249.66.1 - - [01/Dec/2026:10:00:00 +0000] "GET / HTTP/1.1" 200 512 '
                   '"-" "Mozilla/5.0 (compatible; Googlebot/2.1; '
                   '+http://www.google.com/bot.html)"\n')
        with mock.patch("indexgap.crawlers.probe_bots", return_value=None), \
                mock.patch("indexgap.crawlers.probe_robots", return_value=None), \
                mock.patch("indexgap.crawlers.verify",
                           return_value={"_spoofed": set()}) as verify:
            code, out = run("doctor", site, "--site", SITE, "--online", "--logs", log,
                            "--out", self.path("d.html"))
        self.assertEqual(code, 0, out)
        verify.assert_called_once()

    def test_explicit_flags_are_not_counted_as_turned_on_by_online(self):
        args = parse(["doctor", "--online", "--probe-bots"])
        cli._apply_online(args)
        self.assertTrue(args.probe_bots)
        self.assertNotIn("probe_bots", args._online_set)
        self.assertEqual(set(args._online_set), ONLINE["doctor"] - {"probe_bots"})


class TestAliases(Base):
    """
    3.0.1: старое имя — тихий синоним. Разбор ровно как у нового имени (и как
    в 2.4), ни строки в stderr — ни предупреждения, ни ошибки.
    """

    def assertSame(self, old_argv, new_argv):
        old, new = parse(old_argv), parse(new_argv)
        cli._apply_aliases(old)
        cli._apply_aliases(new)
        old, new = visible(old), visible(new)
        old.pop("gsc", None)
        new.pop("gsc", None)
        self.assertEqual(old, new)

    def test_every_renamed_flag_parses_as_the_new_name(self):
        for command, old, new in RENAMED:
            with self.subTest(command=command, old=old):
                action = next(a for a in actions(command) if new in a.option_strings)
                self.assertSame(alias_argv(command, old, new), argv_for(command, new, action))

    def test_other_aliases_parse_as_the_new_form(self):
        for old_argv, new_argv in OTHER_ALIASES:
            with self.subTest(argv=old_argv):
                self.assertSame(old_argv, new_argv)

    def test_old_names_run_silently(self):
        self.addCleanup(i18n.set_lang, "ru")
        for argv in (["markets", "--countries", "RU", "--json"],
                     ["engines", "--countries", "RU", "--json"],
                     ["engines", "--map", "--market", "US", "--json"],
                     ["integrations", "--no-check", "--json"],
                     ["--lang", "en", "markets", "--countries", "US", "--json"]):
            with self.subTest(argv=argv):
                code, out, err = run_split(*argv)
                self.assertEqual(code, 0, err)
                self.assertEqual(err, "")
                json.loads(out)

    def test_old_names_give_the_same_output_as_the_new(self):
        pairs = [(["markets", "--countries", "RU,KZ", "--json"],
                  ["markets", "--market", "RU,KZ", "--json"]),
                 (["engines", "--countries", "RU", "--json"],
                  ["engines", "--market", "RU", "--json"]),
                 (["engines", "--map", "--countries", "US"], ["markets", "--market", "US"]),
                 (["engines", "--map", "--market", "US", "--json"],
                  ["markets", "--market", "US", "--json"]),
                 (["integrations", "--no-check", "--json"], ["integrations", "--json"])]
        for old, new in pairs:
            with self.subTest(argv=old):
                self.assertEqual(run_split(*old), run_split(*new))

    def test_equals_form_and_abbreviation_work_too(self):
        self.assertSame(["markets", "--countries=RU"], ["markets", "--market", "RU"])
        self.assertSame(["markets", "--countr", "RU"], ["markets", "--market", "RU"])

    def test_exact_old_name_beats_prefix_matching(self):
        # `--json` — префикс `--json-out`, `--import` — `--import-answers`: точное
        # старое имя — синоним того же флага, с тем же смыслом, что в 2.4.
        args = parse(["plan", "k.csv", "--json", "out.json"])
        self.assertEqual((args.dataset, args.json), ("k.csv", "out.json"))
        self.assertEqual(parse(["cite", "--import", "answers/"]).import_, ["answers/"])

    def test_old_name_satisfies_a_required_flag(self):
        self.assertEqual(parse(["crawlers", "--import", "raw", "f.log"]).fmt, "raw")

    def test_env_var_is_still_accepted_and_changes_nothing(self):
        os.environ[stability.ENV] = "1"
        quiet = run_split("markets", "--countries", "US", "--json")
        os.environ.pop(stability.ENV)
        self.assertEqual(quiet, run_split("markets", "--countries", "US", "--json"))
        self.assertEqual(quiet[0], 0)
        self.assertEqual(quiet[2], "")

    def test_new_names_do_not_warn(self):
        code, out, err = run_split("markets", "--market", "US", "--json")
        self.assertEqual(code, 0)
        self.assertNotIn(MARK, out + err)

    def test_help_shows_only_the_new_names(self):
        for command, old, new in RENAMED:
            with self.subTest(command=command, old=old):
                code, out = run(command, "--help")
                self.assertEqual(code, 0)
                self.assertIn(new, out)
                lines = [line.strip() for line in out.splitlines()]
                self.assertFalse(any(line.startswith(old + " ") or line == old
                                     or line.startswith(old + ",") for line in lines),
                                 out)


class TestRenameMechanism(Base):
    """Механизм устаревших синонимов (cli._renamed) остаётся для будущих переименований."""

    def test_old_name_parses_the_same_and_warns_once_on_stderr(self):
        p = argparse.ArgumentParser()
        cli._renamed(p, "--new-name", "--old-name", "test-rename", dest="value")
        with mock.patch.dict(stability.RENAMED_FLAGS,
                             {"test-rename": ("--old-name", "--new-name")}), \
                mock.patch.dict(stability.DEPRECATIONS,
                                {"test-rename": stability.RENAMED_TEXT}):
            old = p.parse_args(["--old-name", "x", "--old-name", "y"])
            new = p.parse_args(["--new-name", "y"])
            self.assertEqual((old.value, new.value), ("y", "y"))
            self.assertEqual(old._deprecated_flags, ["test-rename"])
            self.assertFalse(getattr(new, "_deprecated_flags", None))
            stability.reset()
            out, err = io.StringIO(), io.StringIO()
            with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", err):
                cli._warn_deprecated(old)
                cli._warn_deprecated(old)
            self.assertEqual(out.getvalue(), "")
            self.assertEqual(err.getvalue().count(MARK), 1)
            self.assertIn("--new-name", err.getvalue())
            os.environ[stability.ENV] = "1"
            stability.reset()
            self.assertFalse(stability.warn("test-rename", io.StringIO()))

    def test_nothing_is_deprecated_in_3_0(self):
        self.assertEqual(stability.DEPRECATED_COMMANDS, {})
        self.assertEqual(stability.RENAMED_FLAGS, {})
        self.assertEqual(stability.DEPRECATIONS, {})


class TestOneNameOneMeaning(unittest.TestCase):
    """Guard: одно имя флага не значит разное в разных командах."""

    def shapes(self):
        found = {}
        for command, sub in parser()._subparsers_map.items():
            for action in sub._actions:
                if not action.option_strings or isinstance(action, argparse._HelpAction):
                    continue
                old = getattr(action, "old_names", {}) or {}
                kind = ("flag" if action.nargs == 0 else
                        "list" if isinstance(action, argparse._AppendAction) else "value")
                for option in action.option_strings:
                    if option in old:
                        continue              # устаревший синоним — не имя словаря
                    found.setdefault(option, {}).setdefault(
                        (action.dest, kind, getattr(action.type, "__name__", "str")),
                        []).append(command)
        return found

    def test_no_flag_name_has_two_meanings(self):
        clashes = {name: shapes for name, shapes in self.shapes().items()
                   if len(shapes) > 1 and name not in ALLOWED_SHAPES}
        self.assertEqual(clashes, {})

    def test_allowed_exceptions_are_still_needed(self):
        shapes = self.shapes()
        for name in ALLOWED_SHAPES:
            with self.subTest(flag=name):
                self.assertGreater(len(shapes.get(name, {})), 1)

    def test_old_names_are_hidden_second_names_of_the_new_flag(self):
        for command, old, new in RENAMED:
            with self.subTest(command=command, old=old):
                action = next(a for a in actions(command) if old in a.option_strings)
                self.assertEqual(action.option_strings[0], new)
                self.assertIn(old, action.old_names)
                self.assertNotEqual(action.help, argparse.SUPPRESS)

    def test_send_is_the_only_write_flag_name(self):
        # Флаги, которые пишут во внешний сервис, называются --send — и только они.
        for command, sub in parser()._subparsers_map.items():
            options = {o for a in sub._actions for o in a.option_strings}
            with self.subTest(command=command):
                self.assertFalse(options & {"--push", "--submit", "--post", "--upload"})


class TestDocumented(unittest.TestCase):
    @needs_repo_files("STABILITY.md")
    def test_stability_md_has_the_vocabulary(self):
        with open(os.path.join(REPO_ROOT, "STABILITY.md"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("## Flag vocabulary", text)
        section = text.split("## Flag vocabulary", 1)[1]
        for command, flags in cli.ONLINE_READS.items():
            row = next((line for line in section.splitlines()
                        if line.startswith(f"| `{command}` |")), "")
            with self.subTest(command=command):
                for flag in flags:
                    self.assertIn(flag, row)
        for command, old, new in RENAMED:
            with self.subTest(old=old):
                self.assertIn(old, text)
                self.assertIn(new, text)
        self.assertIn("## Aliases", text)
        self.assertNotIn("## Removed in 3.0", text)


class TestMcpAndApi(unittest.TestCase):
    def spec(self, name):
        return next(t for t in mcp_server.TOOLS if t["name"] == name)

    def test_markets_tool_takes_market(self):
        spec = self.spec("markets")
        argv = mcp_server.build_argv(spec, {"market": "RU,KZ"}, "/tmp/x")
        self.assertIn("--market", argv)
        self.assertNotIn("--countries", argv)
        props = {t["name"]: t for t in mcp_server.tool_definitions()}["markets"]
        self.assertIn("market", props["inputSchema"]["properties"])
        self.assertNotIn("countries", props["inputSchema"]["properties"])

    def test_old_mcp_arguments_work_as_the_new_ones(self):
        root = os.getcwd()
        out = tempfile.gettempdir()
        cases = [("markets", {"countries": "RU,KZ"}, {"market": "RU,KZ"}),
                 ("cite_import", {"import": [root], "prompts": root, "brand": "Lumenly"},
                  {"import_answers": [root], "prompts": root, "brand": "Lumenly"})]
        for tool, old, new in cases:
            with self.subTest(tool=tool):
                spec = self.spec(tool)
                self.assertEqual(mcp_server.build_argv(spec, old, out),
                                 mcp_server.build_argv(spec, new, out))
                self.assertEqual(mcp_server.resolve_aliases(spec, old), new)
        self.assertEqual(stability.MCP_ARG_ALIASES,
                         {"countries": "market", "import": "import_answers"})

    def test_old_and_new_mcp_argument_together_add_up(self):
        argv = mcp_server.build_argv(self.spec("markets"), {"market": "RU", "countries": "KZ"},
                                     tempfile.gettempdir())
        self.assertEqual(argv[argv.index("--market") + 1], "RU,KZ")

    def test_markets_tool_answers_the_same_for_the_old_argument(self):
        old = mcp_server.call_tool("markets", {"countries": "RU,KZ"})
        new = mcp_server.call_tool("markets", {"market": "RU,KZ"})
        self.assertFalse(old["isError"])
        self.assertEqual(old, new)

    def test_old_mcp_arguments_stay_out_of_the_schema(self):
        props = {t["name"]: t["inputSchema"]["properties"]
                 for t in mcp_server.tool_definitions()}
        self.assertNotIn("countries", props["markets"])
        self.assertNotIn("import", props["cite_import"])

    def test_cite_import_tool_passes_the_new_flag(self):
        spec = self.spec("cite_import")
        root = os.getcwd()
        argv = mcp_server.build_argv(spec, {"import_answers": [root], "prompts": root,
                                            "brand": "Lumenly"}, "/tmp/x")
        self.assertIn("--import-answers", argv)
        self.assertNotIn("--import", argv)

    def test_online_is_a_network_argument(self):
        for name in ("doctor", "cite_import", "listings"):
            spec = self.spec(name)
            param = next(p for p in spec["params"] if p["name"] == "online")
            self.assertIn("net", param["props"])
            self.assertEqual(param["flag"], "--online")
        spec = self.spec("listings")
        with self.assertRaises(mcp_server.ToolError):
            mcp_server.build_argv(spec, {"brand": "Lumenly", "online": True}, "/tmp/x")
        argv = mcp_server.build_argv(spec, {"brand": "Lumenly", "online": True, "send": True},
                                     "/tmp/x")
        self.assertIn("--online", argv)


if __name__ == "__main__":
    unittest.main()
