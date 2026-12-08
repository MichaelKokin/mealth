"""The language dictionaries (web/lang/*.json): every language has every key in the same shape, every word the code asks
for exists in English, plurals follow each language's rules, and a missing word falls back to English."""
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import _path  # noqa: F401

from mealth import connect, guide, i18n, metrics
from mealth.config import Config

LANG = i18n.LANG_DIR
WEB = LANG.parent
SHIPPED = ("en", "ru", "es")
# Every dictionary in the folder, the shipped ones and any the agent added on request: all are held to the same rules.
ALL = tuple(sorted({path.stem for path in LANG.glob("*.json")} | set(SHIPPED), key=lambda code: (code != "en", code)))


def load(code):
    return json.loads((LANG / f"{code}.json").read_text(encoding="utf-8"))


def leaves(node, path=""):
    """Every value with its dotted key: a string, a list of strings or a plural object."""
    if i18n.is_plural(node) or isinstance(node, str) or (isinstance(node, list) and all(isinstance(v, str) for v in node)):
        yield path, node
    elif isinstance(node, list):  # e.g. the guide's steps: objects in a list, keyed by their place
        for index, value in enumerate(node):
            yield from leaves(value, f"{path}.{index}")
    elif isinstance(node, dict):
        for key, value in node.items():
            yield from leaves(value, f"{path}.{key}" if path else key)


def shape(value):
    if i18n.is_plural(value):
        return "plural"
    if isinstance(value, list):
        return f"list of {len(value)}"
    return "text"


# Placeholders a translation may use instead of English's: the page passes both (minutes as «5» and as «05»).
SAME = {"mm": "m"}


def placeholders(value):
    parts = value.values() if i18n.is_plural(value) else value if isinstance(value, list) else [value]
    return {SAME.get(name, name) for part in parts for name in re.findall(r"\{(\w+)\}", part)} - {"count"}


class DictionaryTests(unittest.TestCase):
    def setUp(self):
        self.words = {code: load(code) for code in ALL}
        self.english = dict(leaves({k: v for k, v in self.words["en"].items() if k != "_meta"}))

    def test_the_shipped_languages_are_english_russian_and_spanish(self):
        self.assertEqual([item["code"] for item in i18n.available()][:1], ["en"])
        self.assertLessEqual(set(SHIPPED), {item["code"] for item in i18n.available()})
        self.assertEqual({item["code"] for item in i18n.available()}, set(ALL))
        for code in ALL:
            meta = self.words[code]["_meta"]
            self.assertTrue(meta["name"] and meta["locale"].split("-")[0] == code, code)
            self.assertTrue((LANG / f"{code}.json").read_text(encoding="utf-8").endswith("}\n"), code)

    def test_every_key_exists_in_every_language_in_the_same_shape(self):
        for code in ALL[1:]:
            own = dict(leaves({k: v for k, v in self.words[code].items() if k != "_meta"}))
            self.assertEqual(sorted(set(self.english) - set(own)), [], f"{code} lacks these keys")
            self.assertEqual(sorted(set(own) - set(self.english)), [], f"{code} has keys English does not")
            for key, value in self.english.items():
                self.assertEqual(shape(own[key]), shape(value), (code, key))
                self.assertEqual(placeholders(own[key]), placeholders(value), (code, key))

    def test_no_value_is_left_empty_or_untranslated_by_mistake(self):
        for code in ALL:
            for key, value in leaves(self.words[code]):
                parts = value.values() if i18n.is_plural(value) else value if isinstance(value, list) else [value]
                self.assertTrue(all(isinstance(part, str) and part.strip() for part in parts), (code, key))

    def test_plurals_have_each_languages_own_forms(self):
        needed = {"en": {"one", "other"}, "ru": {"one", "few", "many", "other"}, "es": {"one", "other"}}
        for code in ALL:
            for key, value in leaves(self.words[code]):
                if i18n.is_plural(value):
                    self.assertLessEqual(needed.get(code, {"other"}), set(value), (code, key))

    def test_every_word_the_page_asks_for_exists_in_english(self):
        missing = []
        for path in sorted(WEB.glob("*.js")):
            text = path.read_text(encoding="utf-8")
            for key in re.findall(r"\btr(?:List)?\(\s*\"([A-Za-z0-9_.]+)\"", text):
                if i18n.lookup(self.words["en"], key) is None:
                    missing.append(f"{path.name}: {key}")
            # Keys built as `prefix.${name}`: the prefix must at least exist.
            for prefix in re.findall(r"\btr\(\s*`([A-Za-z0-9_.]+)\.\$\{", text):
                if i18n.lookup(self.words["en"], prefix) is None:
                    missing.append(f"{path.name}: {prefix}.*")
        self.assertEqual(missing, [])

    def test_every_word_the_python_side_asks_for_exists_in_every_language(self):
        keys = {f"metrics.{metric}" for metric in metrics.CATALOG} | {f"groups.{group}" for group in metrics.GROUPS}
        keys |= {f"fix.{fix}" for fix in connect.FIXES} | {"fix.other", "demo.via", "food.pageSource", "privacy.title",
                                                             "privacy.heading", "privacy.lines"}
        with tempfile.TemporaryDirectory() as folder:
            config = Config(folder)

            def walk(node):
                if isinstance(node, dict):
                    if isinstance(node.get("key"), str) and "params" in node:
                        keys.add(node["key"])
                    for value in node.values():
                        walk(value)
                elif isinstance(node, list):
                    for value in node:
                        walk(value)
            walk(guide.sources(config))
            walk(guide.MAC_PITFALLS)
        self.assertGreater(len(keys), 100)
        for code in ALL:
            missing = sorted(key for key in keys if i18n.lookup(self.words[code], key) is None)
            self.assertEqual(missing, [], code)

    def test_every_section_of_the_page_has_its_name(self):
        for code in ALL:
            for view in ("about", "overview", "body", "charts", "medical", "labs", "agent"):
                self.assertTrue(i18n.lookup(self.words[code], f"nav.{view}"), (code, view))


class SayTests(unittest.TestCase):
    def test_plural_forms_follow_each_language(self):
        forms = [(code, n, i18n.plural_form(code, n)) for code in ("ru", "en", "es") for n in (1, 2, 5, 11, 21, 22, 1.5)]
        self.assertEqual([form for code, _, form in forms if code == "ru"], ["one", "few", "many", "many", "one", "few", "other"])
        self.assertEqual([form for code, _, form in forms if code == "en"], ["one", "other", "other", "other", "other", "other", "other"])
        self.assertEqual(i18n.say("ru", "units.days", count=21), i18n.lookup(load("ru"), "units.days")["one"].replace("{count}", "21"))

    def test_a_missing_word_falls_back_to_english_then_to_the_key(self):
        self.assertEqual(i18n.say("xx", "nav.about"), load("en")["nav"]["about"])
        self.assertEqual(i18n.say("ru", "no.such.key"), "no.such.key")
        self.assertEqual(i18n.fill("{a} and {b}", {"a": 1}), "1 and {b}")

    def test_the_config_keeps_only_a_language_with_a_dictionary(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Config(folder)
            self.assertEqual(config.language, "en")
            for code, expected in (("es", "es"), ("ru", "ru"), ("../en", "en"), ("de", "en"), (7, "en")):
                config.data["language"] = code
                self.assertEqual(config.language, expected, code)

    def test_a_new_language_is_a_translated_copy_of_english(self):
        # What SKILL.md tells the agent: copy en.json, translate the values, set _meta. Then it is listed and used.
        words = load("en")
        words["_meta"] = {"name": "Test", "locale": "zz"}
        words["nav"]["about"] = "Zz"
        del words["nav"]["labs"]  # a key the translation lacks comes from English
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(i18n, "LANG_DIR", Path(folder)):
            for code in SHIPPED:
                shutil.copy(LANG / f"{code}.json", Path(folder) / f"{code}.json")
            (Path(folder) / "zz.json").write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
            self.assertIn({"code": "zz", "name": "Test", "locale": "zz"}, i18n.available())
            self.assertEqual((i18n.say("zz", "nav.about"), i18n.say("zz", "nav.labs")), ("Zz", load("en")["nav"]["labs"]))
            config = Config(folder)
            config.data["language"] = "zz"
            self.assertEqual(config.language, "zz")
        self.assertNotIn("zz", [item["code"] for item in i18n.available()])


if __name__ == "__main__":
    unittest.main()
