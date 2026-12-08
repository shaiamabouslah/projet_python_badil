import json
import random
import re
from collections import defaultdict

from badil.embedding.chunks import build_name_records
from badil.evaluation.retrieval import DOSE_RE, EVAL_DIR, load_medicines, make_typo, name_cases
from badil.paths import ROOT
from badil.retrieval.names import WORD_RE, brand_word
from badil.scorer.features import normalize
from badil.tribunal.llm import ask

OUT_DIR = ROOT / "data" / "finetune"
SPELLINGS_FILE = OUT_DIR / "arabic_spellings.json"
SEED = 13
HELD_OUT_SHARE = 0.15
SPELLING_BATCH = 40
MIN_BRAND = 4
TYPOS_PER_BRAND = 2
ARABIC_RE = re.compile(r"^[؀-ۿ ]+$")
SPELLING_SYSTEM = (
    "You receive a JSON list of medicine brand names sold in Tunisia. For each, give the spelling a Tunisian "
    "would type in Arabic script, as it sounds in French. Answer with a JSON object mapping each name to its "
    "Arabic spelling, nothing else. Example: {\"DOLIPRANE\": \"دوليبران\", \"AUGMENTIN\": \"أوجمنتين\"}"
)


def arabic_spellings(brands: list[str]) -> dict[str, str]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    known = json.loads(SPELLINGS_FILE.read_text(encoding="utf-8")) if SPELLINGS_FILE.exists() else {}
    missing = [b for b in brands if b not in known]
    for i in range(0, len(missing), SPELLING_BATCH):
        batch = missing[i:i + SPELLING_BATCH]
        try:
            answer = json.loads(ask(SPELLING_SYSTEM, json.dumps(batch), json_mode=True, temperature=0))
        except Exception as error:
            print(f"batch {i // SPELLING_BATCH}: failed ({error})", flush=True)
            continue
        known.update({b: answer[b].strip() for b in batch if isinstance(answer.get(b), str)
                      and ARABIC_RE.match(answer[b].strip())})
        SPELLINGS_FILE.write_text(json.dumps(known, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"spellings: {len(known)}/{len(brands)}", flush=True)
    return known


def split_brands(brand_words: list[str], rng: random.Random) -> tuple[set[str], set[str]]:
    medicines = load_medicines()
    cases = name_cases(medicines)
    reserved = {c["brand"] for c in cases if c.get("brand")}
    reserved |= {w for c in cases if c["kind"] == "arabic" and c.get("ingredient")
                 for w in WORD_RE.findall(normalize(c["ingredient"]))}
    rest = sorted(set(brand_words) - reserved)
    held_out = set(rng.sample(rest, int(len(rest) * HELD_OUT_SHARE)))
    return set(rest) - held_out, held_out | (reserved & set(brand_words))


def queries_for(brand: str, record: dict, arabic: str | None, rng: random.Random) -> list[tuple[str, str]]:
    queries = [("brand", brand)]
    queries += [("typo", make_typo(brand, rng)) for _ in range(TYPOS_PER_BRAND) if len(brand) > 4]
    dose = DOSE_RE.search(record["payload"]["brand_name"])
    if dose:
        queries.append(("brand_dose", f"{brand} {dose.group(1)}"))
    if arabic:
        queries.append(("arabic", arabic))
        if dose:
            queries.append(("arabic_dose", f"{arabic} {dose.group(1)}"))
    return queries


def build() -> None:
    rng = random.Random(SEED)
    records = build_name_records()
    by_brand = defaultdict(list)
    for r in records:
        word = brand_word(r["payload"]["brand_name"])
        if len(word) >= MIN_BRAND:
            by_brand[word].append(r)
    train_brands, test_brands = split_brands(sorted(by_brand), rng)
    spellings = arabic_spellings([b.upper() for b in sorted(by_brand)])
    hand_queries = {item["query"] for item in json.loads((EVAL_DIR / "arabic_names.json").read_text(encoding="utf-8"))}
    colliding = {b for b in train_brands if spellings.get(b.upper()) in hand_queries}
    train_brands, test_brands = train_brands - colliding, test_brands | colliding
    train, test = [], []
    for brand in sorted(by_brand):
        arabic = spellings.get(brand.upper())
        gold = [r["text"] for r in by_brand[brand]]
        for record in by_brand[brand]:
            for kind, query in queries_for(brand, record, arabic, rng):
                if brand in train_brands:
                    train.append({"anchor": query, "positive": record["text"]})
                else:
                    target = [record["text"]] if kind.endswith("dose") else gold
                    test.append({"kind": kind, "query": query, "gold": target})
    test = list({(t["kind"], t["query"]): t for t in test}.values())
    train = list({(t["anchor"], t["positive"]): t for t in train}.values())
    rng.shuffle(train)
    hand = [{"kind": "arabic_hand", "query": item["query"], "brand": (item.get("brand") or "").lower() or None,
             "ingredient": item.get("ingredient")}
            for item in json.loads((EVAL_DIR / "arabic_names.json").read_text(encoding="utf-8"))]
    leaked = {t["anchor"] for t in train} & {h["query"] for h in hand}
    assert not leaked, f"hand-written test queries found in training: {leaked}"
    for name, rows in (("train", train), ("test", test), ("test_hand", hand), ("corpus", records)):
        with (OUT_DIR / f"{name}.jsonl").open("w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"train {len(train)} pairs from {len(train_brands)} brands, test {len(test)} queries from "
          f"{len(test_brands)} brands, {len(hand)} hand-written Arabic queries, corpus {len(records)}")


if __name__ == "__main__":
    build()
