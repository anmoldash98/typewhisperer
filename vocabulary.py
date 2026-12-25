"""Local Parakeet word hints. No transcript replacements."""
from functools import lru_cache
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
import unicodedata

ROOT = Path(__file__).resolve().parent
SETTINGS = ROOT / "vocabulary.json"
TOKENS = ROOT / "models" / "parakeet" / "tokens.txt"
SCORES = {"low": 0.5, "medium": 1.5, "strong": 3.0}


@lru_cache(maxsize=1)
def pieces():
    return {line.rsplit(" ", 1)[0] for line in TOKENS.read_text(encoding="utf8").splitlines()
            if line and not line.startswith("<")}


def encode(term):
    # sherpa-onnx accepts explicit word-start pieces. Pick the longest
    # matching piece at each position, including the initial word boundary.
    tokens = pieces()
    result = []
    for word in term.split():
        rest = "▁" + word
        while rest:
            piece = next((rest[:n] for n in range(len(rest), 0, -1) if rest[:n] in tokens), None)
            if not piece:
                raise ValueError("This spelling contains a character the model cannot use.")
            result.append(piece)
            rest = rest[len(piece):]
    return " ".join(result)


def validate(data):
    if not isinstance(data, dict) or type(data.get("enabled")) is not bool:
        raise ValueError("Choose whether to use vocabulary.")
    strength, words = data.get("strength"), data.get("words")
    if not isinstance(strength, str) or strength not in SCORES:
        raise ValueError("Choose a valid vocabulary strength.")
    if not isinstance(words, list) or len(words) > 100:
        raise ValueError("Use up to 100 vocabulary entries.")
    result, seen = [], set()
    for word in words:
        if not isinstance(word, str) or not word.isprintable():
            raise ValueError("Enter a word or short phrase.")
        term = unicodedata.normalize("NFC", " ".join(word.split()))
        if not 1 <= len(term) <= 64 or len(term.split()) > 6 or not any(c.isalpha() for c in term):
            raise ValueError("Use up to six words and 64 characters, including at least one letter.")
        if any(not (c.isalnum() or c in " .'-") for c in term):
            raise ValueError("Use letters, numbers, spaces, periods, apostrophes or hyphens.")
        if term.casefold() in seen:
            raise ValueError("This term is already in Personal Vocabulary.")
        encode(term)
        seen.add(term.casefold())
        result.append(term)
    return dict(enabled=data["enabled"], strength=strength, words=result)


def read():
    if not SETTINGS.exists():
        return validate(dict(enabled=True, strength="strong", words=["auth"]))
    return validate(json.loads(SETTINGS.read_text(encoding="utf8")))


def save(data):
    settings = validate(data)
    with NamedTemporaryFile("w", dir=SETTINGS.parent, encoding="utf8", delete=False) as tmp:
        json.dump(settings, tmp, ensure_ascii=False, indent=2)
    Path(tmp.name).replace(SETTINGS)


def hints(settings):
    if not settings["enabled"] or not settings["words"]:
        return None
    score = SCORES[settings["strength"]]
    return "/".join(f"{encode(term)} :{score:g}" for term in settings["words"])
