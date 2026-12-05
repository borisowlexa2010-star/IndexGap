# -*- coding: utf-8 -*-
"""
2.1: `build_parser` собран из построителей по группам команд. Каждая группа
добавляет свои команды, ни одна не теряется и не повторяется, а порядок
объявления (его видит `tools/build_docs.py`) — порядок групп.
"""

import argparse
import unittest

import language  # noqa: F401
from indexgap import cli

BUILDERS = (cli._add_setup_parsers, cli._add_build_parsers, cli._add_submit_parsers,
            cli._add_visibility_parsers, cli._add_index_parsers)


class ParserGroups(unittest.TestCase):
    def names_of(self, builder):
        sub = argparse.ArgumentParser().add_subparsers()
        builder(sub)
        return list(sub.choices)

    def test_groups_are_disjoint_and_cover_every_command(self):
        seen = []
        for builder in BUILDERS:
            names = self.names_of(builder)
            self.assertTrue(names, builder.__name__)
            seen += names
        self.assertEqual(len(seen), len(set(seen)))
        self.assertEqual(seen, list(cli.build_parser()._subparsers_map))

    def test_every_grouped_command_in_root_help_is_known(self):
        known = set(cli.build_parser()._subparsers_map)
        for _, names in cli.COMMAND_GROUPS:
            self.assertLessEqual(set(names), known)


if __name__ == "__main__":
    unittest.main()
