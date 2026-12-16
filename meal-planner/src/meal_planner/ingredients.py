"""Deterministic ingredient matching.

Kept out of the LLM on purpose: "what is missing from the fridge" is a set
difference, and code does it exactly and instantly.
"""

import re

# Assumed always available; never added to the shopping list.
STAPLES = {
    "salt", "pepper", "black pepper", "olive oil", "oil", "vegetable oil", "sunflower oil",
    "water", "sugar", "flour", "vinegar",
}

_UNITS = r"(g|kg|ml|l|cl|tbsp|tsp|cup|cups|pinch|clove|cloves|can|cans|slice|slices)"
_LEADING_QTY = re.compile(rf"^\s*[\d/.,]+\s*{_UNITS}?\s*(of\s+)?", re.IGNORECASE)


def _singular(word: str) -> str:
    if len(word) <= 3 or word.endswith("ss"):
        return word
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith("oes"):
        return word[:-2]
    if word.endswith("s"):
        return word[:-1]
    return word


def normalize(name: str) -> str:
    """'2 Tomatoes' -> 'tomato', 'Fresh  Basil leaves' -> 'fresh basil leaf'."""
    text = _LEADING_QTY.sub("", name.lower().strip())
    text = re.sub(r"[^a-z\s-]", " ", text)
    return " ".join(_singular(w) for w in text.split())


def matches(a: str, b: str) -> bool:
    """True when one name's words are a subset of the other's ('cheddar' ~ 'cheddar cheese')."""
    wa, wb = set(normalize(a).split()), set(normalize(b).split())
    if not wa or not wb:
        return False
    return wa <= wb or wb <= wa


def is_staple(name: str) -> bool:
    return normalize(name) in {normalize(s) for s in STAPLES}


def missing(needed: list[str], pantry: list[str]) -> list[str]:
    """Needed ingredients not covered by the pantry nor staples, deduplicated, original spelling kept."""
    out: list[str] = []
    seen: set[str] = set()
    for item in needed:
        key = normalize(item)
        if not key or key in seen or is_staple(item):
            continue
        seen.add(key)
        if not any(matches(item, p) for p in pantry):
            out.append(item.strip())
    return out


def pantry_used(needed: list[str], pantry: list[str]) -> set[str]:
    """Pantry items that at least one needed ingredient refers to."""
    return {p for p in pantry if any(matches(n, p) for n in needed)}
