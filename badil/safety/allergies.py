import json
import re
from functools import lru_cache

from badil.jsonl import read_jsonl
from badil.paths import DATA, MEDICINES_FILE
from badil.text import normalize

FAMILIES_FILE = DATA / "reference" / "allergy_families.json"
WORD_RE = re.compile(r"[a-z][a-z-]+")
MIN_WORD = 5
MIN_PREFIX_TRIGGER = 6
GENERIC_WORDS = {"acide", "allergie", "allergique", "allergies", "medicament", "medicaments", "sodium", "potassium",
                 "calcium", "magnesium", "chlorhydrate", "sulfate", "vitamine", "base", "lysine"}


@lru_cache(maxsize=1)
def families() -> dict[str, dict]:
    return json.loads(FAMILIES_FILE.read_text(encoding="utf-8"))["families"]


@lru_cache(maxsize=1)
def brand_ingredients() -> dict[str, str]:
    brands = {}
    for medicine in read_jsonl(MEDICINES_FILE):
        words = WORD_RE.findall(normalize(medicine["brand_name"]))
        if words and len(words[0]) >= MIN_WORD and medicine.get("active_ingredient"):
            brands.setdefault(words[0], normalize(medicine["active_ingredient"]))
    return brands


def families_in(ingredient: str | None) -> set[str]:
    text = normalize(ingredient)
    return {name for name, family in families().items() if any(s in text for s in family["substances"])}


def trigger_named(trigger: str, text: str, words: set[str]) -> bool:
    if " " in trigger or "-" in trigger:
        return trigger in text
    return any(w in (trigger, trigger + "s") or (len(trigger) >= MIN_PREFIX_TRIGGER and w.startswith(trigger))
               for w in words)


def declared(allergy: str) -> tuple[set[str], set[str]]:
    text = normalize(allergy)
    words = set(WORD_RE.findall(text))
    named = {name for name, family in families().items() if any(trigger_named(t, text, words) for t in family["triggers"])}
    named |= families_in(text)
    substances = {w for w in words if len(w) >= MIN_WORD and w not in GENERIC_WORDS}
    for word in words & brand_ingredients().keys():
        named |= families_in(brand_ingredients()[word])
        substances |= {w for w in WORD_RE.findall(brand_ingredients()[word]) if len(w) >= MIN_WORD} - GENERIC_WORDS
    return named, substances


def conflicts(ingredient: str | None, allergies: list[str]) -> tuple[list[str], list[tuple[str, list[str]]]]:
    text = normalize(ingredient)
    present = families_in(text)
    excluded, cross_reactions = [], []
    for allergy in allergies:
        named, substances = declared(allergy)
        if named & present or any(s in text for s in substances):
            excluded.append(allergy)
            continue
        cross = sorted({c for n in named for c in families()[n]["cross"]} & present)
        if cross:
            cross_reactions.append((allergy, [families()[c]["label"] for c in cross]))
    return excluded, cross_reactions
