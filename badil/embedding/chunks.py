import re

from badil.jsonl import read_jsonl
from badil.paths import DATA_PROCESSED, DATA_RAW

MEDICINES_FILE = DATA_PROCESSED / "medicines.jsonl"
LEAFLETS_FILE = DATA_RAW / "bdpm" / "leaflets.jsonl"
PARAPHARMACY_FILE = DATA_RAW / "parapharmacy" / "tunisiepara" / "products.jsonl"
PARAPHARMACY_SEARCHED = ("indications", "description")
MIN_PARAPHARMACY_CHARS = 20

LEAFLET_SECTIONS = ["posology", "contraindications", "warnings", "interactions", "pregnancy", "side_effects", "overdose"]
CHUNK_CHARS = 1000
OVERLAP_SENTENCES = 1
SENTENCE_RE = re.compile(r"(?<=[.!?;])\s+")


load_jsonl = read_jsonl


def word_windows(sentence: str, size: int = CHUNK_CHARS) -> list[str]:
    if len(sentence) <= size:
        return [sentence]
    parts, current = [], ""
    for word in sentence.split():
        if current and len(current) + 1 + len(word) > size:
            parts.append(current)
            current = word
        else:
            current = f"{current} {word}" if current else word
    if current:
        parts.append(current)
    return parts


def split_text(text: str, size: int = CHUNK_CHARS) -> list[str]:
    if len(text) <= size:
        return [text]
    units = [part for sentence in SENTENCE_RE.split(text) if sentence.strip() for part in word_windows(sentence, size)]
    chunks, current = [], []
    for unit in units:
        if current and len(" ".join(current + [unit])) > size:
            chunks.append(" ".join(current))
            overlap = current[-OVERLAP_SENTENCES:]
            current = overlap if len(" ".join(overlap + [unit])) <= size else []
        current.append(unit)
    if current:
        chunks.append(" ".join(current))
    return chunks


def dedupe_by_text(records: list[dict]) -> list[dict]:
    merged = {}
    for r in records:
        entry = merged.setdefault(r["text"], {"id": f"text:{r['text']}", "text": r["text"], "payload": {"sources": []}})
        entry["payload"]["sources"].append(r["payload"])
    return list(merged.values())


def build_name_records() -> list[dict]:
    medicines = load_jsonl(MEDICINES_FILE)
    records = []
    for m in medicines:
        text = m["brand_name"]
        if m.get("active_ingredient"):
            text = f"{text} ({m['active_ingredient']})"
        records.append({
            "id": m["pct_code"],
            "text": text,
            "payload": {
                "pct_code": m["pct_code"],
                "brand_name": m["brand_name"],
                "active_ingredient": m["active_ingredient"],
            },
        })
    return records


def build_indication_records() -> list[dict]:
    medicines = load_jsonl(MEDICINES_FILE)
    records = []
    for m in medicines:
        if not m.get("indication"):
            continue
        records.append({
            "id": f"indication:{m['pct_code']}",
            "text": m["indication"],
            "payload": {"pct_code": m["pct_code"], "brand_name": m["brand_name"], "section": "indication"},
        })
    return records


def build_parapharmacy_records() -> list[dict]:
    records = []
    for product in read_jsonl(PARAPHARMACY_FILE):
        sections = product.get("sections") or {}
        for section in PARAPHARMACY_SEARCHED:
            text = sections.get(section)
            if not text or len(text) < MIN_PARAPHARMACY_CHARS:
                continue
            for i, piece in enumerate(split_text(text)):
                records.append({
                    "id": f"para:{product['url']}:{section}:{i}",
                    "text": piece,
                    "payload": {"url": product["url"], "name": product["name"], "section": section},
                })
    return records


def build_leaflet_records() -> list[dict]:
    medicines = load_jsonl(MEDICINES_FILE)
    leaflets = {l["key"]: l for l in load_jsonl(LEAFLETS_FILE)}

    representative = {}
    for m in medicines:
        if m.get("leaflet_key"):
            representative.setdefault(m["leaflet_key"], {"pct_code": m["pct_code"], "brand_name": m["brand_name"]})

    records = []
    for key, leaflet in leaflets.items():
        rep = representative.get(key)
        if rep is None:
            continue
        for section in LEAFLET_SECTIONS:
            text = leaflet.get(section)
            if not text:
                continue
            for i, piece in enumerate(split_text(text)):
                records.append({
                    "id": f"leaflet:{key}:{section}:{i}",
                    "text": piece,
                    "payload": {
                        "leaflet_key": key,
                        "section": section,
                        "chunk_index": i,
                        "representative_pct_code": rep["pct_code"],
                        "representative_brand_name": rep["brand_name"],
                    },
                })
    return records
