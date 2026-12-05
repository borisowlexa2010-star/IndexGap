# -*- coding: utf-8 -*-
"""
2.4: единый реестр индексов и ИИ-продуктов (`indexgap/data/products.json`).

Сторож от расхождения id между файлами. Каждое имя индекса или ИИ-продукта,
которое пакет держит в справочнике или таблице кода, обязано сводиться к
продукту реестра через `products.canonical` (или стоять в `not_products` с
причиной); ни одно имя не ведёт к двум продуктам; в реестре нет мёртвых
псевдонимов — имён, которых больше нет в файлах. Новый провайдер `cite`,
новый ИИ-браузер или новый рынок без записи в products.json роняет этот тест.
"""

import json
import os
import re
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language  # noqa: F401
import nonetwork  # noqa: F401  — запрещает тестам выход в сеть

from indexgap import (ai_browsers, analytics, cite, connectors, engines_map, integrations,
                      products, prompts, refdata, sources)

ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

# Канонический id, который в другом пространстве — имя другого продукта.
# Без пространства побеждает канонический id; новое исключение — только с причиной.
SHARED_WORDS = {
    "yandex": "индекс Яндекса; у cite и engines_map_cite так называется Алиса AI",
}


def _low(values) -> set:
    return {str(v).strip().lower() for v in values if v is not None and str(v).strip()}


def file_ids() -> dict:
    """{пространство: имена} — прямо из файлов и таблиц кода, а не из реестра."""
    em = refdata.load("engines_map.json")
    bots = refdata.load("bots.json")
    indexnow = refdata.load("indexnow.json")
    form = re.findall(r'<option value="([^"]+)"', analytics.form_snippet("en"))
    return {
        "engines_map": _low(em["indexes"]),
        "engines_map_cite": _low(p for row in em["interfaces"] for p in row.get("cite") or ()),
        "markets": _low(refdata.load("markets.json")["engines"]),
        "bots": _low(b.get("index") for key in ("bots", "unverified", "no_bot")
                     for b in bots.get(key) or ()),
        "indexnow": _low(list(indexnow["participants"]) + list(indexnow["not_participating"])),
        "ai_referrers": _low(a["name"] for a in refdata.load("ai_referrers.json")["assistants"]),
        "ai_browsers": _low(b["id"] for b in refdata.load("ai_browsers.json")["browsers"]),
        "integrations": _low(i["name"] for i in refdata.load("integrations.json")["integrations"]),
        "cite": _low(list(cite.PROVIDERS) + list(refdata.load("integrations.json")["cite"])),
        "connectors": _low(c["id"] for c in refdata.load("connectors.json")["connectors"]),
        "answers": _low(prompts.ENGINES),
        "sources": _low(name for name, meta in sources.TOOLS.items()
                        if meta["kind"] in (sources.CITATION, sources.INDEX)),
        "analytics_form": _low(form),
    }


class TestRegistryFile(unittest.TestCase):
    def test_source_date_and_shape(self):
        data = refdata.load("products.json")
        self.assertTrue(data["source"].strip())
        self.assertRegex(data["date"], r"^\d{4}-\d{2}-\d{2}$")
        kinds = set(data["kinds"])
        self.assertEqual(kinds, {"search-index", "ai-assistant", "ai-browser", "interface"})
        seen = set()
        for entry in data["products"]:
            pid = entry["id"]
            self.assertRegex(pid, ID)
            self.assertNotIn(pid, seen, pid)
            seen.add(pid)
            self.assertIn(entry["kind"], kinds, pid)
            self.assertTrue(entry["title"].strip(), pid)
            self.assertTrue(entry["vendor"].strip(), pid)
            self.assertTrue(entry["aliases"], pid)
            for space, names in entry["aliases"].items():
                self.assertIn(space, data["namespaces"], (pid, space))
                self.assertTrue(names and all(isinstance(n, str) and n for n in names),
                                (pid, space))

    def test_index_field_names_an_engines_map_index(self):
        known = set(engines_map.indexes())
        for entry in products.entries():
            self.assertTrue(entry["index"] is None or entry["index"] in known, entry["id"])
        # Индекс сам себе индекс.
        for entry in products.entries("search-index"):
            self.assertEqual(entry["index"], entry["id"], entry["id"])

    def test_requested_ids_exist(self):
        for pid in ("google", "bing", "yandex", "baidu", "openai", "anthropic", "perplexity",
                    "gemini", "copilot", "deepseek", "alice"):
            self.assertIsNotNone(products.get(pid), pid)


class TestNoDrift(unittest.TestCase):
    """Главный сторож: файлы пакета и реестр называют одно и то же."""

    def test_every_file_id_resolves(self):
        data = refdata.load("products.json")
        for space, names in file_ids().items():
            declared = {k.lower() for k in (data["not_products"].get(space) or {})}
            own = {n.lower() for e in data["products"]
                   for n in (e["aliases"].get(space) or ())}
            for name in sorted(names):
                with self.subTest(space=space, name=name):
                    if name in declared:
                        # Намеренно не продукт (SEO-сервис, CDN, архив): ни к чему не сводится.
                        self.assertNotIn(name, own)
                        self.assertIsNone(products.canonical(name, space))
                        continue
                    self.assertIn(name, own, f"{space}: «{name}» нет в products.json")
                    self.assertIsNotNone(products.canonical(name, space))

    def test_no_dead_aliases(self):
        """Имя в реестре, которого нет в файле, — след переименования."""
        data = refdata.load("products.json")
        actual = file_ids()
        for entry in data["products"]:
            for space, names in entry["aliases"].items():
                for name in names:
                    self.assertIn(name.lower(), actual[space], (entry["id"], space, name))
        for space, reasons in data["not_products"].items():
            for name, why in reasons.items():
                self.assertIn(name.lower(), actual[space], (space, name))
                self.assertTrue(str(why).strip(), (space, name))

    def test_no_alias_maps_to_two_products_within_a_namespace(self):
        for space in products.namespaces():
            owner = {}
            for entry in products.entries():
                for name in entry["aliases"].get(space) or ():
                    key = name.lower()
                    self.assertNotIn(key, owner, f"{space}: «{name}» у {owner.get(key)} "
                                                 f"и {entry['id']}")
                    owner[key] = entry["id"]

    def test_no_alias_maps_to_two_products_anywhere(self):
        owners = {}
        for entry in products.entries():
            for names in entry["aliases"].values():
                for name in names:
                    owners.setdefault(name.lower(), set()).add(entry["id"])
        ids = {e["id"] for e in products.entries()}
        shared = {name: pids for name, pids in owners.items() if len(pids) > 1}
        for name, pids in shared.items():
            self.assertIn(name, ids, f"«{name}» ведёт к {sorted(pids)}")
            self.assertIn(name, SHARED_WORDS, f"«{name}» ведёт к {sorted(pids)}")
            # Без пространства — сам канонический id.
            self.assertEqual(products.canonical(name), name)
        self.assertEqual(set(SHARED_WORDS), set(shared))

    def test_not_products_do_not_resolve_in_their_namespace(self):
        data = refdata.load("products.json")
        for space, reasons in data["not_products"].items():
            for name in reasons:
                self.assertNotIn(name.lower(), {n.lower() for e in data["products"]
                                                for n in e["aliases"].get(space) or ()})

    def test_cross_references_point_at_known_ids(self):
        """Ссылки между файлами: индекс — в engines_map, ИИ-браузер — в ai_browsers."""
        em = set(engines_map.indexes())
        refs = [("ai_browsers.json", b.get("index"))
                for b in refdata.load("ai_browsers.json")["browsers"]]
        refs += [("markets.json", e.get("index"))
                 for e in refdata.load("markets.json")["engines"].values()]
        refs += [("engines_map.json interfaces", i.get("index"))
                 for i in refdata.load("engines_map.json")["interfaces"]]
        browsers = refdata.load("browsers.json")["browsers"]
        refs += [("browsers.json default_search", d.get("index"))
                 for b in browsers for d in b.get("default_search") or ()]
        for where, index in refs:
            if index:
                with self.subTest(where=where, index=index):
                    self.assertIn(index, em)
                    self.assertEqual(products.canonical(index, "engines_map"), index)
        known = {b["id"] for b in refdata.load("ai_browsers.json")["browsers"]}
        for b in browsers:
            if b.get("ai_browser"):
                self.assertIn(b["ai_browser"], known, b["id"])
                self.assertIsNotNone(products.canonical(b["ai_browser"], "ai_browsers"))

    def test_the_same_product_across_files(self):
        """Примеры, ради которых реестр заведён: разные id — один продукт."""
        groups = {
            "anthropic": [("claude", "cite"), ("anthropic", "integrations"),
                          ("anthropic", "bots"), ("Claude", "ai_referrers"),
                          ("claude", "answers"), ("claude", "engines_map_cite")],
            "openai": [("openai", "cite"), ("chatgpt", "answers"), ("ChatGPT", "ai_referrers"),
                       ("openai", "connectors"), ("cite-openai", "sources"), ("openai", "bots"),
                       ("chatgpt", "engines_map_cite")],
            "alice": [("yandex", "cite"), ("alice", "answers"), ("Alice AI", "ai_referrers"),
                      ("yandex-browser", "ai_browsers")],
            "so360": [("so360", "engines_map"), ("haosou", "markets"), ("so360", "bots")],
            "brave": [("brave", "engines_map"), ("brave-answers", "cite"),
                      ("brave", "connectors"), ("brave", "integrations")],
            "bing": [("bing", "engines_map"), ("bing-webmaster", "integrations"),
                     ("bing-webmaster", "connectors"), ("bing", "sources")],
            "xai": [("xai", "engines_map"), ("xai", "cite"), ("Grok", "ai_referrers")],
            "amazon": [("amazon", "bots"), ("amazonbot", "indexnow")],
        }
        for pid, names in groups.items():
            for name, space in names:
                with self.subTest(pid=pid, name=name, space=space):
                    self.assertEqual(products.canonical(name, space), pid)


class TestApi(unittest.TestCase):
    def test_canonical(self):
        self.assertEqual(products.canonical("Claude"), "anthropic")
        self.assertEqual(products.canonical("  ANTHROPIC "), "anthropic")
        self.assertEqual(products.canonical("haosou"), "so360")
        self.assertEqual(products.canonical("Duck.ai"), "duckai")
        # Без пространства `yandex` — индекс, с пространством cite — Алиса AI.
        self.assertEqual(products.canonical("yandex"), "yandex")
        self.assertEqual(products.canonical("yandex", "cite"), "alice")
        # Метка замера cite в doctor: `cite-<провайдер>`.
        self.assertEqual(products.canonical("cite-claude"), "anthropic")
        self.assertEqual(products.canonical("cite-yandex"), "alice")
        self.assertEqual(products.canonical("cite-brave-answers"), "brave")
        # Папки ответов — через prompts.engine_key.
        self.assertEqual(products.canonical("Le-Chat", "answers"), "mistral")
        self.assertEqual(products.canonical("tongyi", "answers"), "qwen")
        self.assertEqual(products.canonical("bing", "answers"), "copilot")
        self.assertEqual(products.canonical("bing"), "bing")
        for nothing in ("", None, "no-such-product", "cite-", "ahrefs", "cloudflare"):
            self.assertIsNone(products.canonical(nothing), nothing)

    def test_get_aliases_entries_same(self):
        claude = products.get("claude")
        self.assertEqual(claude["id"], "anthropic")
        self.assertEqual(claude["vendor"], "Anthropic")
        self.assertEqual(claude["kind"], "ai-assistant")
        claude["vendor"] = "changed"
        self.assertEqual(products.get("anthropic")["vendor"], "Anthropic")
        self.assertIsNone(products.get("no-such-product"))
        self.assertIn("claude", products.aliases("anthropic"))
        self.assertIn("anthropic", products.aliases("claude"))
        self.assertEqual(products.aliases("anthropic", "cite"), ["claude"])
        self.assertEqual(products.aliases("no-such-product"), [])
        kinds = {e["kind"] for e in products.entries()}
        self.assertEqual(kinds, {"search-index", "ai-assistant", "ai-browser", "interface"})
        self.assertTrue(all(e["kind"] == "interface" for e in products.entries("interface")))
        self.assertTrue(products.same("claude", "anthropic", "cite", "integrations"))
        self.assertFalse(products.same("yandex", "yandex", "engines_map", "cite"))
        self.assertFalse(products.same("nope", "nope"))
        self.assertIn("cite", products.namespaces())
        self.assertIn("cloudflare", products.not_products("integrations"))

    def test_reset_rebuilds(self):
        products.reset()
        self.assertEqual(products.canonical("claude"), "anthropic")


class TestModulesAgree(unittest.TestCase):
    """Модули, которые сравнивают id из разных файлов, сводят их через реестр."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="indexgap-products-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def test_engines_measure_counts_cite_label_and_provider_names(self):
        # `--indexed cite-openai=…` в doctor и провайдер brave-answers у cite:
        # раньше строки не совпадали с `openai`/`brave` интерфейсов, и замер
        # не засчитывался.
        for index, name in (("bing", "cite-openai"), ("bing", "openai"),
                            ("brave", "brave-answers"), ("brave", "claude"),
                            ("yandex", "yandex"), ("perplexity", "cite-perplexity")):
            with self.subTest(index=index, name=name):
                ev = engines_map.empty_evidence()
                ev["measured"].add(name)
                self.assertTrue(engines_map.assess(index, ev)["facts"]["measure"])
        ev = engines_map.empty_evidence()
        ev["measured"].add("cite-openai")
        self.assertFalse(engines_map.assess("brave", ev)["facts"]["measure"])

    def test_engines_todo_names_a_real_cite_provider(self):
        for index in engines_map.indexes():
            row = engines_map.assess(index, engines_map.empty_evidence())
            if "measure" not in row["facts"]:
                continue
            row.update(missing=["measure"], blocked_bots=[], market=None,
                       facts={"measure": False})
            todo = engines_map._todo(row)
            provider = todo.rsplit(" ", 1)[-1]
            self.assertIn(provider, cite.PROVIDERS, (index, todo))

    def test_canonical_id_is_added_to_json_rows(self):
        row = engines_map.assess("so360", engines_map.empty_evidence())
        self.assertEqual(row["canonical_id"], "so360")
        self.assertEqual(row["index"], "so360")
        by_id = {r["id"]: r for r in ai_browsers.table()}
        self.assertEqual(by_id["yandex-browser"]["canonical_id"], "alice")
        self.assertEqual(by_id["claude-agent"]["canonical_id"], "claude-agent")
        items = {i["name"]: i for i in integrations.entries(env={})}
        self.assertEqual(items["claude"]["canonical_id"], "anthropic")
        self.assertEqual(items["brave-answers"]["canonical_id"], "brave")
        self.assertEqual(items["cloudflare"]["canonical_id"], None)
        conn = {c["id"]: c for c in connectors.entries()}
        self.assertEqual(conn["bing-webmaster"]["canonical_id"], "bing")
        self.assertIsNone(conn["ahrefs"]["canonical_id"])

    def test_broken_registry_is_a_source_error(self):
        from indexgap.core import SourceError
        path = os.path.join(self.dir, "products.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"source": "s", "date": "2026-12-05"}, fh)
        with self.assertRaises(SourceError):
            refdata.load(path, require={"products": list})


if __name__ == "__main__":
    unittest.main()
