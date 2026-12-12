import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from bs4 import BeautifulSoup

from badil.crawl.awake import keep_awake
from badil.crawl.http import get
from badil.jsonl import append_jsonl, read_jsonl
from badil.paths import DATA_PROCESSED, DATA_RAW
from badil.scorer.apply import route_of
from badil.scorer.features import normalize, strength_numbers

BASE_URL = "https://base-donnees-publique.medicaments.gouv.fr"
SPECIALTIES_URL = f"{BASE_URL}/download/file/CIS_bdpm.txt"
DETAIL_URL = BASE_URL + "/medicament/{cis_code}/extrait"

SPECIALTIES_CACHE = DATA_RAW / "bdpm" / "CIS_bdpm.txt"
COMPOSITION_FILE = DATA_RAW / "bdpm" / "CIS_COMPO_bdpm.txt"
UPDATED_AT_RE = re.compile(r"Mis à jour le\s*:?\s*(\d{2}/\d{2}/\d{4})")
STEM_LENGTH = 6
INGREDIENT_SPLIT_RE = re.compile(r"\s*[+/]\s*")
WORD_RE = re.compile(r"[a-z]{4,}")
GENERIC_WORDS = {
    "acide", "chlorhydrate", "bromhydrate", "sodium", "sodique", "potassium", "potassique", "calcium", "calcique",
    "magnesium", "lysine", "hydrate", "monohydrate", "dihydrate", "trihydrate", "hemihydrate", "sesquihydrate",
    "anhydre", "base", "sulfate", "maleate", "mesilate", "mesylate", "tartrate", "citrate", "fumarate", "succinate",
    "acetate", "phosphate", "besilate", "besylate", "bromure", "bromide", "chlorure", "beta", "alpha", "analogue",
    "chorionique", "biloba",
}
SYNONYMS = {"polyvidone": "povidone", "gonadotrophine": "choriogonadotropine"}
OUTPUT_FILE = DATA_RAW / "bdpm" / "leaflets.jsonl"
MEDICINES_FILE = DATA_PROCESSED / "medicines.jsonl"

SECTION_KEYS = {
    "4.2": "posology",
    "4.3": "contraindications",
    "4.4": "warnings",
    "4.5": "interactions",
    "4.6": "pregnancy",
    "4.8": "side_effects",
    "4.9": "overdose",
}

SUB_HEADING_RE = re.compile(r"^([4-9])\.(\d{1,2})\.?\s+[A-ZÉÈÀ]")
TOP_HEADING_RE = re.compile(r"^([5-9]|1[0-2])\.\s+[A-ZÉÈÀ]{3,}")
STOP_CLASSES = {"AmmAnnexeTitre", "AmmAnnexeTitre1", "AmmAnnexeTitre2"}
NAVIGATION_RE = re.compile(r"Redirection vers le haut de page")
REPARSE_WORKERS = 3

BDPM_ROUTES = {
    "oral": ("orale", "sublinguale", "buccale"),
    "topical": ("cutanée",),
    "injectable": ("intraveineuse", "intramusculaire", "sous-cutanée", "intradermique", "intra-articulaire",
                   "intrathécale", "péridurale", "intravésicale"),
    "ophthalmic": ("ophtalmique",),
    "rectal": ("rectale",),
    "nasal": ("nasale",),
    "inhaled": ("inhalée",),
    "vaginal": ("vaginale",),
    "buccal": ("buccale", "gingivale"),
    "auricular": ("auriculaire",),
    "patch": ("transdermique",),
}


def leaflet_key(active_ingredient: str, dose: str | None, route: str | None) -> str:
    return f"{active_ingredient}|{dose or ''}|{route or ''}"


def medicine_leaflet_key(medicine: dict) -> str:
    return leaflet_key(medicine["active_ingredient"], medicine.get("dose"), route_of(medicine))


def load_specialties() -> list[dict]:
    if not SPECIALTIES_CACHE.exists():
        response = get(SPECIALTIES_URL)
        SPECIALTIES_CACHE.parent.mkdir(parents=True, exist_ok=True)
        SPECIALTIES_CACHE.write_bytes(response.content)
    text = SPECIALTIES_CACHE.read_text(encoding="latin-1")
    specialties = []
    for line in text.splitlines():
        columns = line.split("\t")
        if len(columns) < 11:
            continue
        specialties.append({
            "cis_code": columns[0],
            "denomination": columns[1],
            "form": columns[2],
            "route": columns[3],
        })
    return specialties


def words(text: str) -> set[str]:
    return {SYNONYMS.get(word, word) for word in WORD_RE.findall(normalize(text))}


def word_matches(word: str, other: str) -> bool:
    return word[:STEM_LENGTH] == other[:STEM_LENGTH] and (other not in GENERIC_WORDS or word == other)


def part_matches(part: set[str], link: set[str]) -> bool:
    significant = {w for w in part if w not in GENERIC_WORDS} or part
    return all(any(word_matches(w, other) for other in link) for w in significant)


def load_compositions() -> dict[str, list[set[str]]]:
    by_link = {}
    for line in COMPOSITION_FILE.read_text(encoding="latin-1").splitlines():
        columns = line.split("	")
        if len(columns) < 8:
            continue
        by_link.setdefault(columns[0], {}).setdefault(columns[7], set()).update(words(columns[3]))
    return {cis: list(links.values()) for cis, links in by_link.items()}


def same_ingredients(active_ingredient: str, composition: list[set[str]]) -> bool:
    parts = [words(part) for part in INGREDIENT_SPLIT_RE.split(active_ingredient) if words(part)]
    if len(parts) != len(composition):
        return False
    remaining = list(composition)
    for part in parts:
        hit = next((link for link in remaining if part_matches(part, link)), None)
        if hit is None:
            return False
        remaining.remove(hit)
    return True


def match_candidates(specialties: list[dict], compositions: dict[str, list[set[str]]], active_ingredient: str,
                     brand_name: str, route: str | None) -> list[dict]:
    if route is None:
        return []
    pool = [
        s for s in specialties
        if any(r in s["route"].lower() for r in BDPM_ROUTES[route])
        and same_ingredients(active_ingredient, compositions.get(s["cis_code"], []))
    ]
    numbers = set(strength_numbers(brand_name))
    return [s for s in pool if numbers <= set(strength_numbers(s["denomination"]))]


def heading_code(node) -> str | None:
    if getattr(node, "name", None) != "p":
        return None
    classes = set(node.get("class") or [])
    text = node.get_text(" ", strip=True)
    sub = SUB_HEADING_RE.match(text)
    if sub:
        return f"{sub.group(1)}.{sub.group(2)}"
    top = TOP_HEADING_RE.match(text)
    if top:
        return top.group(1)
    return "other" if classes & STOP_CLASSES else None


def parse_rcp_sections(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    panel = soup.find(id="tabpanel-rcp-panel")
    if panel is None:
        return {}
    sections = {}
    for title in panel.find_all("p"):
        key = SECTION_KEYS.get(heading_code(title))
        if key is None or key in sections:
            continue
        parts = []
        node = title.find_next_sibling()
        while node is not None and heading_code(node) is None:
            text = NAVIGATION_RE.sub("", node.get_text(" ", strip=True)).strip()
            if text:
                parts.append(text)
            node = node.find_next_sibling()
        sections[key] = " ".join(parts).strip()
    match = UPDATED_AT_RE.search(panel.get_text(" ", strip=True))
    sections["official_updated_at"] = match.group(1) if match else None
    return sections


def fetch_detail(cis_code: str) -> dict:
    response = get(DETAIL_URL.format(cis_code=cis_code))
    return parse_rcp_sections(response.text)


def enrich_group(specialties: list[dict], compositions: dict, medicine: dict) -> dict | None:
    candidates = match_candidates(specialties, compositions, medicine["active_ingredient"], medicine["brand_name"],
                                  route_of(medicine))
    for candidate in candidates:
        sections = fetch_detail(candidate["cis_code"])
        if sections:
            return {"cis_code": candidate["cis_code"], "denomination": candidate["denomination"],
                    "route": route_of(medicine), **sections}
    return None


def unique_targets() -> list[dict]:
    targets = {}
    with MEDICINES_FILE.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                medicine = json.loads(line)
                targets.setdefault(medicine_leaflet_key(medicine), medicine)
    return list(targets.values())


def save_record(key: str, active_ingredient: str, dose: str | None, detail: dict) -> None:
    record = {
        "key": key,
        "active_ingredient": active_ingredient,
        "dose": dose,
        **detail,
        "crawled_at": datetime.now(timezone.utc).isoformat(),
    }
    append_jsonl(OUTPUT_FILE, record)


def already_done() -> set[str]:
    return {record["key"] for record in read_jsonl(OUTPUT_FILE)}


def run(limit: int) -> None:
    specialties = load_specialties()
    compositions = load_compositions()
    targets = unique_targets()[:limit]
    done = already_done()
    found = 0
    for i, medicine in enumerate(targets):
        key = medicine_leaflet_key(medicine)
        if key in done:
            continue
        try:
            detail = enrich_group(specialties, compositions, medicine)
        except Exception as error:
            detail = None
            print(f"{i + 1}/{len(targets)}: {key} -> error: {error}", flush=True)
        if detail is not None:
            save_record(key, medicine["active_ingredient"], medicine.get("dose"), detail)
            found += 1
        if (i + 1) % 100 == 0:
            print(f"{i + 1}/{len(targets)} targets, {found} leaflets", flush=True)
    print(f"done: {found}/{len(targets)} newly enriched")


def reparse_one(record: dict) -> tuple[dict, bool]:
    try:
        sections = fetch_detail(record["cis_code"])
    except Exception:
        return record, False
    if not sections:
        return record, False
    base = {k: v for k, v in record.items() if k not in SECTION_KEYS.values()}
    return {**base, **sections, "crawled_at": datetime.now(timezone.utc).isoformat()}, True


def reparse() -> None:
    records = read_jsonl(OUTPUT_FILE)
    with ThreadPoolExecutor(max_workers=REPARSE_WORKERS) as pool:
        results = list(pool.map(reparse_one, records))
    partial = OUTPUT_FILE.with_suffix(".partial")
    partial.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r, _ in results), encoding="utf-8")
    os.replace(partial, OUTPUT_FILE)
    print(f"reparsed {sum(ok for _, ok in results)}/{len(results)} leaflets, others kept unchanged")


if __name__ == "__main__":
    with keep_awake():
        if len(sys.argv) > 1 and sys.argv[1] == "reparse":
            reparse()
        else:
            run(int(sys.argv[1]) if len(sys.argv) > 1 else 100000)
