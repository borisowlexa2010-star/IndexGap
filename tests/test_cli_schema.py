# -*- coding: utf-8 -*-
"""
JSON Schema отчётов: `indexgap/schema/*.schema.json` против настоящих прогонов.

Схема, которую никто не сверяет с выводом, устаревает молча: ключ добавили
в `cli.py`, а в схеме он так и остался «необязательным» или вовсе пропал из
`required`. Здесь `check`, `doctor` и `brief` запускаются на сайтах-фикстурах
(tests/fixture/131/site и синтетический сайт с датасетом, sitemap, выгрузкой
индекса, логами и рынками), и их данные проверяются по схемам.

Проверяет маленький валидатор ниже — только стандартная библиотека, как и сам
пакет. Он знает type, required, properties, additionalProperties (схемой),
items, enum и локальный $ref; тест `test_schemas_use_only_known_keywords`
следит, чтобы схемы не начали опираться на ключевое слово, которого он не
знает, — иначе проверка тихо стала бы мягче, чем написано в схеме.
"""

import contextlib
import io
import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import language  # noqa: F401,E402  — закрепляет русский язык вывода
import nonetwork  # noqa: F401,E402  — запрещает тестам выход в сеть

from indexgap import api, cli, findings, repair  # noqa: E402

SITE = "https://lumenly.example"
FIXTURE = ROOT / "tests" / "fixture" / "131" / "site"


# ── мини-валидатор (draft 2020-12, подмножество) ─────────────────────────────

KNOWN = {"$schema", "$id", "$defs", "$ref", "title", "description", "type", "required",
         "properties", "additionalProperties", "items", "enum"}

_TYPES = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "boolean": lambda v: isinstance(v, bool),
    "null": lambda v: v is None,
    "integer": lambda v: (isinstance(v, int) and not isinstance(v, bool))
    or (isinstance(v, float) and v.is_integer()),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
}


def _resolve(ref: str, root: dict) -> dict:
    if not ref.startswith("#/"):
        raise ValueError(f"только локальные $ref: {ref}")
    node = root
    for part in ref[2:].split("/"):
        node = node[part]
    return node


def validate(value, schema: dict, root: dict = None, path: str = "$") -> list:
    """Список ошибок: пусто — значение подходит под схему."""
    root = root if root is not None else schema
    errors = []
    if "$ref" in schema:
        errors += validate(value, _resolve(schema["$ref"], root), root, path)
    kinds = schema.get("type")
    if kinds is not None:
        kinds = [kinds] if isinstance(kinds, str) else kinds
        if not any(_TYPES[k](value) for k in kinds):
            errors.append(f"{path}: {type(value).__name__} вместо {'|'.join(kinds)}")
            return errors
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: {value!r} не из {schema['enum']}")
    if isinstance(value, dict):
        for key in schema.get("required", ()):
            if key not in value:
                errors.append(f"{path}: нет обязательного ключа {key!r}")
        props = schema.get("properties", {})
        extra = schema.get("additionalProperties")
        for key, item in value.items():
            if key in props:
                errors += validate(item, props[key], root, f"{path}.{key}")
            elif isinstance(extra, dict):
                errors += validate(item, extra, root, f"{path}.{key}")
            elif extra is False:
                errors.append(f"{path}: лишний ключ {key!r}")
    if isinstance(value, list) and "items" in schema:
        for n, item in enumerate(value):
            errors += validate(item, schema["items"], root, f"{path}[{n}]")
    return errors


def _keywords(schema, found=None, in_props=False):
    """Все ключевые слова схемы (имена свойств в `properties`/`$defs` — не они)."""
    found = set() if found is None else found
    if isinstance(schema, dict):
        for key, value in schema.items():
            if not in_props:
                found.add(key)
            if key in ("properties", "$defs") and not in_props:
                for sub in value.values():
                    _keywords(sub, found)
            elif key in ("items", "additionalProperties") and not in_props:
                _keywords(value, found)
    return found


# ── сайты-фикстуры ───────────────────────────────────────────────────────────

def _page(title, body, lang="en", extra=""):
    return (f'<!doctype html><html lang="{lang}"><head><title>{title}</title>'
            f'<meta name="description" content="{title} — a description long enough for the '
            f'length check to stay quiet">{extra}</head><body><main><h1>{title}</h1>'
            f'<p>{body}</p><a href="/">Home</a> <a href="/visa/a/">A</a> '
            f'<a href="/visa/b/">B</a></main></body></html>')


def _make_site(root):
    """Пять страниц: числа не из датасета, дубли, сирота, noindex, sitemap и robots.txt."""
    body = "The visa costs 120 dollars and takes 14 days to process at the consulate. " * 12
    files = {
        "index.html": _page("Lumenly visas home page", body.replace("120", "90")),
        "visa/a/index.html": _page("Visa A for travellers", body,
                                   extra='<link rel="alternate" hreflang="en" href="/visa/a/">'),
        "visa/b/index.html": _page("Visa B for travellers", body),
        "visa/c/index.html": _page("Visa C for travellers", body + " Extra 777 numbers."),
        "ru/index.html": _page("Визы", "Виза стоит 120 долларов. " * 30, lang="ru",
                               extra='<meta name="robots" content="noindex">'),
        "robots.txt": f"User-agent: *\nDisallow: /private/\nSitemap: {SITE}/sitemap.xml\n",
        "sitemap.xml": ('<?xml version="1.0"?>'
                        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                        + "".join(f"<url><loc>{SITE}/{p}</loc></url>"
                                  for p in ("", "visa/a/", "visa/b/", "visa/gone/"))
                        + "</urlset>"),
    }
    for rel, text in files.items():
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)


UA = {
    "search": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; "
              "OAI-SearchBot/1.0; +https://openai.com/searchbot",
    "train": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; GPTBot/1.2; "
             "+https://openai.com/gptbot",
    "human": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/605.1.15 "
             "Version/17.0 Safari/605.1.15",
}


def _log_line(path, ua, status=200, ref="-"):
    return (f'203.0.113.7 - - [02/Nov/2026:10:00:00 +0000] "GET {path} HTTP/1.1" '
            f'{status} 512 "{ref}" "{ua}"')


class Runs(unittest.TestCase):
    """Прогоны собираются один раз на класс: каждый — полный `check` или `doctor`."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="indexgap-schema-")
        cls.site = os.path.join(cls.tmp, "site")
        _make_site(cls.site)
        cls.dataset = cls.write("rows.csv", "keyword,price,days\nvisa a,120,14\n"
                                            "visa b,120,14\nvisa c,120,14\n")
        cls.gsc = cls.write("gsc.csv", f"URL,Coverage\n{SITE}/,Submitted and indexed\n"
                                       f"{SITE}/visa/a/,Crawled - currently not indexed\n"
                                       f"{SITE}/visa/gone/,Not found (404)\n")
        cls.sitemap = os.path.join(cls.site, "sitemap.xml")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, True)

    @classmethod
    def write(cls, name, text):
        path = os.path.join(cls.tmp, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def assertValid(self, data, name):
        errors = validate(data, api.schema(name))
        self.assertEqual(errors, [], f"{name}: данные не сходятся со схемой")


class TestCheck(Runs):
    def test_fixture_site(self):
        self.assertValid(api.check(str(FIXTURE), site=SITE), "check")

    def test_every_optional_block(self):
        first = api.check(self.site, site=SITE,
                          args=["--robots", os.path.join(self.site, "robots.txt")])
        self.assertValid(first, "check")
        base = self.write("check-base.json", json.dumps(first))
        full = api.check(self.site, site=SITE, args=[
            "--dataset", self.dataset, "--sitemap", self.sitemap,
            "--indexed", "google=" + self.gsc, "--baseline", base,
            "--forms", "--profile", "saas"])
        # Необязательные блоки и правда есть — иначе тест проверял бы пустоту.
        for key in ("baseline", "page_types"):
            self.assertIn(key, full)
        for key in ("funnel", "causes", "segments"):
            self.assertIsNotNone(full[key], key)
        self.assertTrue(full["duplicates"])
        self.assertTrue(any(i.get("subject") for i in full["issues"]))
        self.assertValid(full, "check")

    def test_issue_codes_are_registry_codes(self):
        data = api.check(self.site, site=SITE, args=["--dataset", self.dataset])
        self.assertTrue(data["issues"])
        for issue in data["issues"]:
            self.assertIn(issue["code"], findings.TABLE)

    def test_the_file_on_disk_is_what_the_schema_describes(self):
        # api добавляет exit_code и output; файл рядом с отчётом — без них.
        out = os.path.join(self.tmp, "on-disk.html")
        with contextlib.redirect_stdout(io.StringIO()):
            cli.main(["check", self.site, "--site", SITE, "--out", out])
        with open(os.path.join(self.tmp, "on-disk.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertNotIn("exit_code", data)
        self.assertValid(data, "check")


class TestDoctor(Runs):
    def test_sitemap_and_index_export(self):
        self.assertValid(api.doctor(self.site, site=SITE,
                                    args=["--sitemap", self.sitemap,
                                          "--indexed", "google=" + self.gsc]), "doctor")

    def test_china_and_baseline(self):
        first = api.doctor(self.site, site=SITE, args=[
            "--sitemap", self.sitemap, "--indexed", "google=" + self.gsc, "--market", "CN"])
        self.assertIn("china", first)
        self.assertValid(first, "doctor")
        base = self.write("doctor-base.json", json.dumps(first))
        second = api.doctor(self.site, site=SITE, args=[
            "--sitemap", self.sitemap, "--indexed", "google=" + self.gsc, "--baseline", base])
        self.assertIn("baseline", second)
        self.assertValid(second, "doctor")

    def test_logs_and_markets(self):
        log = self.write("access.log", "\n".join([
            _log_line("/visa/a/", UA["search"]), _log_line("/visa/b/", UA["train"], 403),
            _log_line("/visa/a/", UA["human"], ref="https://chatgpt.com/"),
            _log_line("/visa/b/", UA["human"], ref="https://www.google.com/maps")]) + "\n")
        config = self.write("indexgap.json", json.dumps(
            {"site": SITE, "pages": "site", "markets": ["RU", "KZ"]}))
        data = api.doctor(self.site, site=SITE, args=["--config", config, "--logs", log])
        for key in ("ai_crawlers", "ai_segments", "ai_referrals", "map_referrals",
                    "visitor_browsers"):
            self.assertIsNotNone(data[key], key)
        self.assertIn("markets", data)
        self.assertValid(data, "doctor")


class TestBrief(Runs):
    def briefs(self, root, *extra):
        """Записи нарядов — те, что `brief --write` раскладывает по файлам."""
        seen = []

        def capture(briefs, out_dir, limit=0):
            seen.extend(briefs)
            return {"dir": out_dir, "written": [], "skipped": 0}

        with mock.patch.object(repair, "write", side_effect=capture), \
                contextlib.redirect_stdout(io.StringIO()):
            code = cli.main(["brief", str(root), "--site", SITE, "--write",
                             "--out-dir", os.path.join(self.tmp, "briefs"), *extra])
        self.assertEqual(code, 0)
        # Через JSON: схема описывает сериализованные записи.
        return json.loads(json.dumps(seen, ensure_ascii=False))

    def test_fixture_site(self):
        records = self.briefs(FIXTURE)
        self.assertTrue(records)
        self.assertValid(records, "brief")

    def test_every_kind_of_brief(self):
        # robots.txt, закрытый для поискового бота ИИ, — находка о сайте целиком.
        robots = self.write("closed-robots.txt", "User-agent: OAI-SearchBot\nDisallow: /\n")
        records = self.briefs(self.site, "--dataset", self.dataset, "--limit", "0",
                              "--robots", robots)
        self.assertLessEqual({"site", "group", "page"}, {r["kind"] for r in records})
        self.assertValid(records, "brief")


class TestSchemas(unittest.TestCase):
    NAMES = ("check", "doctor", "brief")

    def test_every_schema_loads_and_is_draft_2020_12(self):
        for name in self.NAMES:
            data = api.schema(name)
            self.assertEqual(data["$schema"], "https://json-schema.org/draft/2020-12/schema")
            self.assertTrue(data.get("title") and data.get("description"), name)

    def test_required_keys_are_described(self):
        for name in ("check", "doctor"):
            data = api.schema(name)
            self.assertLessEqual(set(data["required"]), set(data["properties"]), name)

    def test_schemas_use_only_known_keywords(self):
        for name in self.NAMES:
            self.assertLessEqual(_keywords(api.schema(name)), KNOWN, name)

    def test_each_call_returns_a_fresh_copy(self):
        api.schema("check")["required"].clear()
        self.assertTrue(api.schema("check")["required"])

    def test_unknown_name_is_an_error(self):
        with self.assertRaises(ValueError):
            api.schema("report")

    def test_schemas_ship_in_the_wheel_and_the_sdist(self):
        names = sorted(p.name for p in (ROOT / "indexgap" / "schema").glob("*.schema.json"))
        self.assertEqual(names, sorted(f"{n}.schema.json" for n in self.NAMES))
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('"schema/*.json"', pyproject)
        manifest = (ROOT / "MANIFEST.in").read_text(encoding="utf-8")
        self.assertIn("recursive-include indexgap/schema *.json", manifest)


class TestValidator(unittest.TestCase):
    """Валидатор сам по себе: без этих проверок «ошибок нет» ничего бы не значило."""

    SCHEMA = {
        "type": "object", "required": ["level", "items"],
        "properties": {
            "level": {"type": "string", "enum": ["critical", "warning"]},
            "count": {"type": "integer"},
            "items": {"type": "array", "items": {"$ref": "#/$defs/item"}},
            "map": {"type": "object", "additionalProperties": {"type": "number"}},
        },
        "$defs": {"item": {"type": ["object", "null"], "required": ["a"]}},
    }

    def test_a_valid_value_passes(self):
        value = {"level": "warning", "count": 3, "items": [{"a": 1}, None], "map": {"x": 0.5}}
        self.assertEqual(validate(value, self.SCHEMA), [])

    def test_each_kind_of_mistake_is_caught(self):
        for value in ({"items": []},                                  # нет обязательного
                      {"level": "fatal", "items": []},                # не из enum
                      {"level": "warning", "items": [{}]},            # $ref → required
                      {"level": "warning", "items": "a"},             # не тот тип
                      {"level": "warning", "items": [], "count": True},  # bool — не integer
                      {"level": "warning", "items": [], "map": {"x": "1"}}):
            self.assertTrue(validate(value, self.SCHEMA), value)


if __name__ == "__main__":
    unittest.main()
