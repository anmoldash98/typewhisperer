"""Ordered, literal whole-phrase replacements shared by the web and CLI clients."""
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

DICTIONARY = Path(__file__).with_name("dictionary.json")
DEFAULT = [["clawed", "Claude"]]


def validate(rules):
    if not isinstance(rules, list) or len(rules) > 500:
        raise ValueError("Use up to 500 rules.")
    seen = set()
    result = []
    for pair in rules:
        if not isinstance(pair, list) or len(pair) != 2 or not all(
            isinstance(s, str) and s.isprintable() and 0 < len(s.strip()) <= 120 for s in pair
        ):
            raise ValueError("Enter two phrases of up to 120 characters.")
        source, target = (s.strip() for s in pair)
        if source.casefold() in seen:
            raise ValueError("That phrase already has a correction. Edit its existing entry.")
        seen.add(source.casefold())
        result.append([source, target])
    return result


def read_rules():
    try:
        return validate(json.loads(DICTIONARY.read_text(encoding="utf-8")))
    except FileNotFoundError:
        return [pair.copy() for pair in DEFAULT]


def save_rules(rules):
    rules = validate(rules)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=DICTIONARY.parent, delete=False) as out:
        json.dump(rules, out, ensure_ascii=False, indent=2)
    Path(out.name).replace(DICTIONARY)


FILLER_SETTING = DICTIONARY.with_name("remove_fillers.json")
# Require a standalone token. Preserve explicit quotes, uh-oh, uh-huh and identifiers.
FILLER = re.compile(r"(?<!\S)u+(?:m+|h+)(?=[,;:.!?…]*(?:\s|$))", re.I)


def read_fillers():
    try:
        return FILLER_SETTING.read_text().strip() == "true"
    except FileNotFoundError:
        return False


def save_fillers(enabled):
    if type(enabled) is not bool:
        raise ValueError("Choose on or off for filler removal.")
    with NamedTemporaryFile("w", dir=FILLER_SETTING.parent, delete=False) as out:
        json.dump(enabled, out)
    Path(out.name).replace(FILLER_SETTING)


def strip_fillers(text):
    # Work only at deletion sites so unrelated punctuation and spacing survive.
    result = ""
    cursor = 0
    capitalize = False
    for match in FILLER.finditer(text):
        if match.start() < cursor:
            continue
        if match[0].lower() == "um" and re.search(r"\d\s+$", text[:match.start()]):
            continue  # e.g. 10 um
        part = text[cursor:match.start()]
        if capitalize and part:
            part = part[:1].upper() + part[1:]
        result = (result + part).rstrip()
        cursor = match.end()
        while cursor < len(text) and text[cursor] in ",;:.!?…":
            cursor += 1
        punctuation = text[match.end():cursor]
        while cursor < len(text) and text[cursor].isspace():
            cursor += 1
        capitalize = not result or result.endswith((".", "!", "?"))
        if result and not capitalize:
            result = result.rstrip(",")
            if punctuation == "." or punctuation.endswith(("!", "?")):
                result += punctuation
                capitalize = True
        if result and cursor < len(text):
            result += " "
    tail = text[cursor:]
    if capitalize:
        tail = tail[:1].upper() + tail[1:]
    return (result + tail).strip()


def clean_text(text, rules=None, *, remove_fillers=None):
    text = text.strip()
    if remove_fillers is None:
        remove_fillers = read_fillers()
    if remove_fillers:
        text = strip_fillers(text)
    text = text[:1].upper() + text[1:]
    for source, replacement in read_rules() if rules is None else rules:
        pattern = rf"(?<!\w){re.escape(source)}(?!\w)"
        text = re.sub(pattern, lambda _: replacement, text, flags=re.IGNORECASE)
    return text
