import json
import sys

import numpy as np
from qdrant_client.models import PointStruct

from badil.embedding.chunks import build_indication_records, build_leaflet_records, dedupe_by_text
from badil.embedding.index import CHUNKS_COLLECTION, VECTOR_SIZE, all_ids, ensure_collection, get_client, point_id
from badil.embedding.model import embed
from badil.jsonl import read_jsonl
from badil.paths import ROOT

OFFLOAD_DIR = ROOT / "data" / "offload"
PASSAGES_FILE = OFFLOAD_DIR / "passages.jsonl"
VECTORS_FILE = OFFLOAD_DIR / "vectors.npy"
UPSERT_BATCH = 256
CHECK_SAMPLE = 8
MIN_AGREEMENT = 0.99


def missing_records() -> list[dict]:
    ensure_collection(CHUNKS_COLLECTION)
    existing = all_ids(CHUNKS_COLLECTION)
    records = dedupe_by_text(build_indication_records() + build_leaflet_records())
    return [r for r in records if point_id(r["id"]) not in existing]


def export() -> None:
    records = missing_records()
    OFFLOAD_DIR.mkdir(parents=True, exist_ok=True)
    with PASSAGES_FILE.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"exported {len(records)} passages to {PASSAGES_FILE}")


def load() -> None:
    if not VECTORS_FILE.exists():
        sys.exit(f"{VECTORS_FILE} not found: run notebooks/embed_on_gpu.ipynb on Colab and put vectors.npy there")
    records = read_jsonl(PASSAGES_FILE)
    vectors = np.load(VECTORS_FILE)
    if vectors.shape != (len(records), VECTOR_SIZE):
        sys.exit(f"shape {vectors.shape} does not match {len(records)} passages x {VECTOR_SIZE}")
    sample = np.linspace(0, len(records) - 1, CHECK_SAMPLE).astype(int)
    local = np.array(embed([records[i]["text"] for i in sample]))
    agreement = (local * vectors[sample]).sum(axis=1)
    print(f"agreement with local model: min {agreement.min():.4f}")
    if agreement.min() < MIN_AGREEMENT:
        sys.exit("vectors differ from the local model, not loading")
    client = get_client()
    for i in range(0, len(records), UPSERT_BATCH):
        points = [
            PointStruct(id=point_id(r["id"]), vector=v.tolist(), payload={**r["payload"], "text": r["text"]})
            for r, v in zip(records[i:i + UPSERT_BATCH], vectors[i:i + UPSERT_BATCH])
        ]
        client.upsert(CHUNKS_COLLECTION, points)
    print(f"loaded {len(records)} vectors, {CHUNKS_COLLECTION} now has {client.count(CHUNKS_COLLECTION).count}")


if __name__ == "__main__":
    {"export": export, "load": load}[sys.argv[1]]()
