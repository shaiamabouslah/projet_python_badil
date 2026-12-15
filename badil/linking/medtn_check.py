import json
import re
import sys
from collections import Counter

from badil.labels import form_of
from badil.linking.build import close, forms_conflict, parse_doses, strength_numbers, strengths_conflict
from badil.paths import CNAM_FILE, MEDTN_FILE
from badil.text import normalize

QUALIFIERS = {
    "extra": "extra", "plus": "plus", "fort": "fort", "forte": "fort", "rhume": "rhume", "grippe": "rhume",
    "enf": "enfant", "enfant": "enfant", "enfants": "enfant", "enft": "enfant", "nour": "nourrisson",
    "nourr": "nourrisson", "nourrisson": "nourrisson", "nourrissons": "nourrisson", "nrs": "nourrisson",
    "lp": "lp", "retard": "lp", "prolongee": "lp", "chrono": "lp", "codeine": "codeine", "vit": "vitamine",
    "vitamine": "vitamine", "junior": "junior", "bebe": "bebe", "baby": "bebe", "max": "max", "maxi": "max",
    "duo": "duo", "nuit": "nuit", "night": "nuit", "flash": "flash", "calcium": "calcium",
}
ROUTE_WORDS = {
    "rectal": {"suppo", "suppositoire", "suppositoires", "rect", "rectale", "lavement"},
    "injection": {"inj", "injectable", "perf", "perfusion", "ppi", "im", "iv"},
    "inhalation": {"inh", "inha", "inhal", "inhalat", "inhalation", "inhl", "aerosol", "turbuhaler", "diskus"},
    "eye": {"collyre", "opht", "ophtalmique"},
    "skin": {"der", "derm", "dermique", "creme", "pommade", "pde", "ext", "externe", "cutane", "cutanee"},
    "oral": {"comp", "cp", "gel", "gelule", "gelules", "caps", "capsule", "sach", "sachet", "sachets", "sirop", "buv",
             "buvable", "orale", "or", "croquer", "efferv", "eff"},
}
REQUIRED = {"extra", "plus", "fort", "rhume", "lp", "codeine", "vitamine", "max", "duo", "nuit", "flash", "calcium"}
NOT_LABS = {"adulte", "adultes", "enfant", "enfants", "sachet", "sachets", "flacon", "ampoule", "ampoules", "boite",
            "sodique", "potassique", "calcique", "chlorhydrate", "base", "simple", "compose", "composee"}
VOLUME_RE = re.compile(r"\d+(?:[.,]\d+)?\s*ml", re.IGNORECASE)
WORD_RE = re.compile(r"[a-z]+")
PACK_RE = re.compile(r"(?:bt|b|boite|fl)\s*/?\s*(\d+)", re.IGNORECASE)


def words(text: str | None) -> list[str]:
    return WORD_RE.findall(normalize(text or ""))


def qualifiers(text: str | None) -> set[str]:
    return {QUALIFIERS[w] for w in words(text) if w in QUALIFIERS}


def page_words(record: dict) -> list[str]:
    slug = (record.get("source_url") or "").rsplit("/", 1)[-1]
    return words(record.get("commercial_name")) + words(slug.replace("-", " "))


def pack_of(text: str | None) -> str | None:
    match = PACK_RE.search(text or "")
    return match.group(1) if match else None


def bare_dose_conflict(brand_name: str, dosage: str | None) -> bool:
    page = parse_doses(dosage)
    if parse_doses(brand_name) or len(page) != 1 or page[0][0] != "mass":
        return False
    numbers = [n for n in strength_numbers(VOLUME_RE.sub(" ", PACK_RE.sub(" ", brand_name))) if n >= 10]
    values = [page[0][1], *strength_numbers(dosage)[:1]]
    return bool(numbers) and not any(close(v, n) for v in values for n in numbers)


def brand_words(brand_name: str, name: list[str]) -> list[str]:
    return name[:2] if len(name) > 1 and re.match(r"\s*[a-z]{1,2}-", normalize(brand_name)) else name[:1]


def doses_conflict(brand_name: str, dosage: str | None) -> bool:
    dosage = VOLUME_RE.sub(" ", dosage or "")
    page = strength_numbers(dosage)
    masses = [v for kind, v in parse_doses(dosage) if kind == "mass"]
    named = strength_numbers(VOLUME_RE.sub(" ", PACK_RE.sub(" ", brand_name)))
    if len(page) < 2 or len(named) < 2:
        return False
    return not all(any(close(v, n) for n in named) for v in page) \
        and not (len(masses) >= 2 and all(any(close(v, n) for n in named) for v in masses))


def routes(text: str | None) -> set[str]:
    found = set(words(text))
    return {route for route, keys in ROUTE_WORDS.items() if found & keys}


def routes_conflict(brand_name: str, record: dict) -> bool:
    slug = (record.get("source_url") or "").rsplit("/", 1)[-1].replace("-", " ")
    a, b = routes(brand_name), routes(f"{record.get('form') or ''} {slug}")
    if "skin" in a and "oral" in a:
        a = a - {"oral"}
    if "skin" in b and "oral" in b:
        b = b - {"oral"}
    return bool(a and b) and not a & b


def link_problems(brand_name: str, dci: str | None, record: dict) -> list[str]:
    name = words(brand_name)
    page = page_words(record)
    problems = []
    if not name or any(w not in page for w in brand_words(brand_name, name)):
        problems.append("autre marque")
    dci_words = set(words(dci))
    if name and name[0] in dci_words and len(name) > 1 and name[1] not in QUALIFIERS and len(name[1]) >= 4 \
            and form_of(name[1]) is None and name[1] not in NOT_LABS and name[1] not in page and name[1] not in words(record.get("laboratory")):
        problems.append("autre laboratoire")
    page_text = f"{record.get('commercial_name', '')} {(record.get('source_url') or '').rsplit('/', 1)[-1]}"
    extra = qualifiers(page_text.replace("-", " ")) - qualifiers(brand_name)
    if extra:
        problems.append("variante " + "/".join(sorted(extra)))
    missing = (qualifiers(brand_name) & REQUIRED) - qualifiers(page_text.replace("-", " "))
    if missing:
        problems.append("variante absente " + "/".join(sorted(missing)))
    if strengths_conflict(brand_name, record.get("dosage")) or bare_dose_conflict(brand_name, record.get("dosage")) \
            or doses_conflict(brand_name, record.get("dosage")):
        problems.append("autre dosage")
    if forms_conflict(brand_name, record.get("form")) or routes_conflict(brand_name, record):
        problems.append("autre forme")
    return problems


def score(brand_name: str, record: dict) -> int:
    page_text = f"{record.get('commercial_name', '')} {(record.get('source_url') or '').rsplit('/', 1)[-1]}"
    shared = len(qualifiers(brand_name) & qualifiers(page_text.replace("-", " ")))
    pack = pack_of(brand_name)
    same_pack = pack is not None and pack == pack_of(record.get("presentation"))
    return 2 * shared + int(same_pack)


def cnam_rows() -> dict[str, dict]:
    import pandas as pd
    table = pd.read_csv(CNAM_FILE, dtype={"pct_code": str})
    return {row["pct_code"]: row for row in table.to_dict("records")}


def report() -> dict:
    cnam = cnam_rows()
    problems = Counter()
    bad = 0
    total = 0
    with MEDTN_FILE.open(encoding="utf-8") as handle:
        for line in handle:
            record = json.loads(line)
            row = cnam.get(record["pct_code"])
            if row is None:
                continue
            total += 1
            found = link_problems(row["brand_name"], row.get("active_ingredient"), record)
            bad += bool(found)
            problems.update(" ".join(p.split(" ")[:-1]) if p.startswith("variante") else p for p in found)
    return {"links": total, "wrong": bad, "by_problem": dict(problems)}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(report(), ensure_ascii=False, indent=1))
