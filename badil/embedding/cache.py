import hashlib
import os
import time
from pathlib import Path

import numpy as np

from badil.embedding.model import embed

BATCH_SIZE = 32


def text_key(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def load_cache(cache_dir: Path) -> dict[str, np.ndarray]:
    found = {}
    for shard in sorted(cache_dir.glob("shard_*.npz")):
        data = np.load(shard)
        found.update(zip(data["keys"].tolist(), data["vectors"]))
    return found


def save_shard(cache_dir: Path, keys: list[str], vectors: np.ndarray) -> None:
    name = f"shard_{time.time_ns()}_{os.getpid()}"
    final = cache_dir / f"{name}.npz"
    partial = cache_dir / f"{name}.partial"
    with partial.open("wb") as f:
        np.savez(f, keys=np.array(keys), vectors=vectors.astype(np.float32))
    os.replace(partial, final)


def embed_cached(texts: list[str], cache_dir: Path, known: dict[str, list[float]] | None = None) -> np.ndarray:
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached = load_cache(cache_dir)
    known = known or {}
    vectors = {t: known[t] for t in texts if t in known}
    vectors.update({t: cached[text_key(t)] for t in texts if t not in vectors and text_key(t) in cached})
    missing = [t for t in dict.fromkeys(texts) if t not in vectors]
    print(f"{len(vectors)} vectors ready, {len(missing)} to embed", flush=True)
    for i in range(0, len(missing), BATCH_SIZE):
        batch = missing[i:i + BATCH_SIZE]
        batch_vectors = np.array(embed(batch), dtype=np.float32)
        save_shard(cache_dir, [text_key(t) for t in batch], batch_vectors)
        vectors.update(zip(batch, batch_vectors))
        print(f"embedded {min(i + BATCH_SIZE, len(missing))}/{len(missing)}", flush=True)
    return np.array([vectors[t] for t in texts], dtype=np.float32)
