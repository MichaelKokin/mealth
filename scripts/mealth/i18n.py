"""The words of MEALTH in every language: one dictionary per language in web/lang/<code>.json.

The page and this module read the same files. English (en.json) is the full reference: a missing key in another
language falls back to English, then to the key itself, so a half-translated language still works. To add a language,
copy en.json to <code>.json (an IETF code such as «de» or «pt-BR»), translate every value and set «_meta.name» to the
language's own name; it then appears in the page's language menu and in `init --language`.

Values are text with {placeholders}. A value that is an object with the plural categories (one, few, many, other…)
is chosen by its «count»: the page uses Intl.PluralRules, this module a small table for the languages it ships.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

LANG_DIR = Path(__file__).resolve().parent / "web" / "lang"
DEFAULT = "en"
CODE = re.compile(r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})?$")
PLURALS = {"zero", "one", "two", "few", "many", "other"}
_CACHE: dict = {}


def known(code) -> bool:
    return isinstance(code, str) and bool(CODE.match(code)) and (LANG_DIR / f"{code}.json").is_file()


def words(code: str) -> dict:
    """The dictionary of one language, read again when its file changes."""
    path = LANG_DIR / f"{code if known(code) else DEFAULT}.json"
    stamp = path.stat().st_mtime_ns
    cached = _CACHE.get(path)
    if not cached or cached[0] != stamp:
        cached = (stamp, json.loads(path.read_text(encoding="utf-8")))
        _CACHE[path] = cached
    return cached[1]


def available() -> list:
    """Every language with a dictionary: its code and its own name, English first."""
    result = []
    for path in sorted(LANG_DIR.glob("*.json")):
        if CODE.match(path.stem):
            meta = words(path.stem).get("_meta", {})
            result.append({"code": path.stem, "name": meta.get("name", path.stem), "locale": meta.get("locale", path.stem)})
    return sorted(result, key=lambda item: (item["code"] != DEFAULT, item["code"]))


def lookup(tree, key: str):
    node = tree
    for part in key.split("."):
        if isinstance(node, list) and part.isdigit() and int(part) < len(node):
            node = node[int(part)]
        elif isinstance(node, dict) and part in node:
            node = node[part]
        else:
            return None
    return node


def is_plural(value) -> bool:
    return isinstance(value, dict) and "other" in value and set(value) <= PLURALS


def plural_form(code: str, count) -> str:
    """CLDR cardinal categories for the shipped languages; other languages get «one» for 1, else «other»."""
    n = abs(count)
    if not float(n).is_integer():
        return "other"
    n = int(n)
    if code.split("-")[0] in ("ru", "uk", "be"):
        if n % 10 == 1 and n % 100 != 11:
            return "one"
        if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
            return "few"
        return "many"
    if code.split("-")[0] == "es" and n != 0 and n % 1000000 == 0:
        return "many"
    return "one" if n == 1 else "other"


def fill(text: str, params: dict) -> str:
    """Puts the values into {name}; braces that name nothing known stay as they are."""
    return re.sub(r"\{(\w+)\}", lambda m: str(params[m.group(1)]) if m.group(1) in params else m.group(0), text)


def say(code: str, key: str, **params) -> str:
    value = lookup(words(code), key)
    if value is None and code != DEFAULT:
        code, value = DEFAULT, lookup(words(DEFAULT), key)
    if value is None:
        return key
    if is_plural(value):
        value = value.get(plural_form(code, params.get("count", 0)), value["other"])
    return fill(value, params) if isinstance(value, str) else value
