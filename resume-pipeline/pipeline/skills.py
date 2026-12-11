import json
import re
from functools import cache
from pathlib import Path

ROOT = Path(__file__).parent
DATA = json.loads((ROOT / "skills.json").read_text())
ALIASES = {}
PARENTS = {}
CATEGORIES = {}
FORMS = {}
for name, aliases, parents, category in DATA["graph"]:
    PARENTS[name] = parents
    CATEGORIES[name] = category
    FORMS[name] = {name, *aliases}
    for alias in FORMS[name]:
        ALIASES.setdefault(alias, name)
for name, variants in DATA["variants"].items():
    FORMS.setdefault(name, {name}).update(variants)
    for alias in variants:
        ALIASES.setdefault(alias, name)


def pattern(skill):
    return re.compile(r"(?<!\w)" + re.escape(skill) + r"(?!\w)", re.IGNORECASE)


def contains(text, skill):
    return bool(skill and pattern(skill).search(text))


def canonical(skill):
    return ALIASES.get(skill.lower(), skill.lower())


def exact(text, skill):
    return any(contains(text, form) for form in FORMS.get(canonical(skill), [skill]))


def implied(text):
    stack = [name for name in PARENTS if exact(text, name)]
    found = set()
    while stack:
        name = stack.pop()
        if name not in found:
            found.add(name)
            stack.extend(PARENTS.get(name, []))
    return found


@cache
def taxonomy():
    return json.loads(
        (ROOT.parent / "src/validation/taxonomy/skills-taxonomy.json").read_bytes()
    )


def taxonomy_match(text, skill):
    data = taxonomy()
    uri = data["synonyms"].get(skill.lower())
    if not uri:
        return None
    for key in [uri, *data["skills"][uri]["narrower"]]:
        node = data["skills"].get(key)
        if node and any(
            contains(text, s) for s in [node["preferredLabel"], *node["altLabels"]]
        ):
            return True
    return False
