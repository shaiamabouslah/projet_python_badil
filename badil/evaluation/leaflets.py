import json
import random
import re
import time
from collections import defaultdict

import numpy as np

from badil import llm
from badil.embedding.cache import embed_cached
from badil.embedding.chunks import LEAFLET_SECTIONS, split_text
from badil.embedding.index import CHUNKS_COLLECTION, close_client, get_client, point_id
from badil.embedding.model import embed
from badil.evaluation.stats import mcnemar, with_interval
from badil.jsonl import read_jsonl
from badil.paths import DATA, EVAL_DIR, LEAFLETS_FILE
from badil.retrieval.lexical import SCORERS
from badil.retrieval.passages import fuse, keyword_rescue, stems, tokenize
from badil.retrieval.translate import to_french

REPORT_FILE = EVAL_DIR / "leaflet_report.json"
QUESTIONS_FILE = EVAL_DIR / "leaflet_questions.json"
SEED = 7
PER_TEMPLATE = 5
SIZES = (500, 1000, 1500)
RETRIEVE_BATCH = 500
OFFLOAD_DIR = DATA / "offload" / "leaflet_eval"
CACHE_DIR = OFFLOAD_DIR / "cache"
TOP_K = 3
KEPT_SIZE = 1000
TEMPLATES = [
    ("alcool", r"alcool", "Est-ce que je peux boire de l'alcool pendant le traitement ?",
     "هل يمكنني شرب الكحول أثناء العلاج؟"),
    ("pamplemousse", r"pamplemousse", "Puis-je boire du jus de pamplemousse avec ce médicament ?",
     "هل يمكنني شرب عصير الجريب فروت مع هذا الدواء؟"),
    ("allaitement", r"allait", "Est-ce que je peux le prendre si j'allaite ?", "هل يمكنني تناوله أثناء الرضاعة؟"),
    ("grossesse", r"grossesse", "Puis-je le prendre pendant la grossesse ?", "هل يمكنني تناوله أثناء الحمل؟"),
    ("rein", r"insuffisan\w* r[ée]nale", "Faut-il adapter la dose en cas d'insuffisance rénale ?",
     "هل يجب تعديل الجرعة في حالة القصور الكلوي؟"),
    ("foie", r"insuffisan\w* h[ée]patique", "Peut-on le prendre si on a une maladie du foie ?",
     "هل يمكن تناوله في حالة مرض الكبد؟"),
    ("ains", r"anti-inflammatoire|\bAINS\b|ibuprof", "Puis-je prendre de l'ibuprofène en même temps ?",
     "هل يمكنني تناول الإيبوبروفين في نفس الوقت؟"),
    ("soleil", r"soleil|photosensib|solaire|\bUV", "Puis-je m'exposer au soleil pendant le traitement ?",
     "هل يمكنني التعرض للشمس أثناء العلاج؟"),
    ("oubli", r"oubli", "Que faire si j'oublie de prendre une dose ?", "ماذا أفعل إذا نسيت جرعة؟"),
    ("surdose", r"surdosage|dose excessive", "Que faire si j'en ai pris trop ?", "ماذا أفعل إذا تناولت جرعة زائدة؟"),
    ("enfant", r"enfant", "Peut-on le donner à un enfant ?", "هل يمكن إعطاؤه لطفل؟"),
    ("anticoagulant", r"anticoagul|warfarine|\bAVK\b", "Est-ce compatible avec un anticoagulant ?",
     "هل يتوافق مع مميعات الدم؟"),
    ("age", r"(sujets?|personnes?|patients?) âgé", "Faut-il une précaution chez la personne âgée ?",
     "هل هناك احتياطات لكبار السن؟"),
    ("nausee", r"naus[ée]e", "Est-ce que ça peut donner des nausées ?", "هل يمكن أن يسبب الغثيان؟"),
    ("cephalee", r"c[ée]phal[ée]e|maux de t[êe]te", "Est-ce que ça peut donner mal à la tête ?",
     "هل يمكن أن يسبب الصداع؟"),
]


def leaflet_text(leaflet: dict) -> str:
    return " ".join(leaflet.get(s) or "" for s in LEAFLET_SECTIONS)


def build_questions(leaflets: list[dict]) -> list[dict]:
    rng = random.Random(SEED)
    questions = []
    for name, pattern, french, arabic in TEMPLATES:
        regex = re.compile(pattern, re.IGNORECASE)
        pool = sorted(l["key"] for l in leaflets if regex.search(leaflet_text(l)))
        for key in rng.sample(pool, min(PER_TEMPLATE, len(pool))):
            questions.append({"template": name, "pattern": pattern, "leaflet_key": key, "language": "fr", "question": french})
            questions.append({"template": name, "pattern": pattern, "leaflet_key": key, "language": "ar", "question": arabic})
    return questions


def chunk_corpus(leaflets: dict[str, dict], keys: set[str], size: int) -> list[dict]:
    chunks = []
    for key in sorted(keys):
        for section in LEAFLET_SECTIONS:
            text = leaflets[key].get(section)
            if text:
                pieces = split_text(text, size)
                chunks += [{"leaflet_key": key, "section": section, "text": piece} for piece in pieces]
    return chunks


def indexed_vectors(texts: list[str]) -> dict[str, list[float]]:
    found = {}
    for i in range(0, len(texts), RETRIEVE_BATCH):
        batch = texts[i:i + RETRIEVE_BATCH]
        ids = {point_id(f"text:{t}"): t for t in batch}
        for point in get_client().retrieve(CHUNKS_COLLECTION, ids=list(ids), with_vectors=True):
            found[ids[str(point.id)]] = point.vector
    return found


def offloaded_vectors() -> dict[str, list[float]]:
    passages, vectors = OFFLOAD_DIR / "passages.jsonl", OFFLOAD_DIR / "vectors.npy"
    if not (passages.exists() and vectors.exists()):
        return {}
    return dict(zip((r["text"] for r in read_jsonl(passages)), np.load(vectors)))


def chunk_vectors(texts: list[str]) -> np.ndarray:
    known = {**offloaded_vectors(), **indexed_vectors(texts)}
    close_client()
    return embed_cached(texts, CACHE_DIR, known)


def rankings(chunks: list[dict], vectors: np.ndarray, scorers: dict, query: str, key: str) -> dict[str, list[int]]:
    ids = [i for i, c in enumerate(chunks) if c["leaflet_key"] == key]
    dense_scores = vectors[ids] @ np.array(embed([query])[0], dtype=np.float32)
    dense = [ids[i] for i in np.argsort(-dense_scores)]
    orders = {"dense": dense}
    from badil.service import QUESTION_STEMS
    rescued = keyword_rescue([chunks[i]["text"] for i in dense], stems(query) - QUESTION_STEMS, TOP_K)
    orders["dense_rescue"] = [dense[j] for j in rescued]
    for name, scorer in scorers.items():
        lexical_scores = scorer.scores(query, ids)
        lexical = [ids[i] for i in np.argsort(-lexical_scores) if lexical_scores[i] > 0]
        orders[f"lexical_{name}"] = lexical
        orders["hybrid" if name == "tfidf" else f"hybrid_{name}"] = fuse([dense, lexical])
    return orders


def score(order: list[int], chunks: list[dict], regex: re.Pattern) -> dict:
    gold = [rank for rank, i in enumerate(order) if regex.search(chunks[i]["text"])]
    first = gold[0] if gold else None
    return {"hit1": first == 0, "hit3": first is not None and first < TOP_K,
            "rr": 1 / (first + 1) if first is not None else 0.0,
            "chars": sum(len(chunks[i]["text"]) for i in order[:TOP_K])}


def summarize(rows: list[dict]) -> dict:
    summary = {"n": len(rows), "chars_top3": int(np.mean([r["chars"] for r in rows]))}
    for key, field in (("hit@1", "hit1"), ("hit@3", "hit3"), ("mrr", "rr")):
        with_interval(summary, key, [r[field] for r in rows])
    return summary


def export() -> None:
    leaflets = {l["key"]: l for l in read_jsonl(LEAFLETS_FILE)}
    keys = {q["leaflet_key"] for q in json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))}
    indexed = {c["text"] for c in chunk_corpus(leaflets, set(leaflets), 1000)}
    texts = dict.fromkeys(c["text"] for size in SIZES for c in chunk_corpus(leaflets, keys, size))
    missing = [t for t in texts if t not in indexed]
    OFFLOAD_DIR.mkdir(parents=True, exist_ok=True)
    with (OFFLOAD_DIR / "passages.jsonl").open("w", encoding="utf-8") as f:
        for text in missing:
            f.write(json.dumps({"text": text}, ensure_ascii=False) + "\n")
    print(f"exported {len(missing)} passages to {OFFLOAD_DIR}")


def main() -> None:
    llm.use_backup = False
    leaflets = {l["key"]: l for l in read_jsonl(LEAFLETS_FILE)}
    questions = build_questions(list(leaflets.values()))
    QUESTIONS_FILE.write_text(json.dumps(questions, ensure_ascii=False, indent=1), encoding="utf-8")
    for q in questions:
        q["search_text"] = to_french(q["question"]) if q["language"] == "ar" else q["question"]
    keys = {q["leaflet_key"] for q in questions}
    report = {"questions": len(questions), "leaflets": len(keys), "configs": {}}
    dense_hits = {}
    for size in SIZES:
        start = time.time()
        chunks = chunk_corpus(leaflets, keys, size)
        vectors = chunk_vectors([c["text"] for c in chunks])
        scorers = {name: scorer([c["text"] for c in chunks], tokenize) for name, scorer in SCORERS.items()}
        rows = defaultdict(list)
        for q in questions:
            regex = re.compile(q["pattern"], re.IGNORECASE)
            for method, order in rankings(chunks, vectors, scorers, q["search_text"], q["leaflet_key"]).items():
                result = score(order, chunks, regex)
                rows[(method, "all")].append(result)
                rows[(method, q["language"])].append(result)
        name = f"{size}_chars"
        report["configs"][name] = {
            "chunks": len(chunks), "embed_seconds": round(time.time() - start),
            **{f"{method}_{lang}": summarize(r) for (method, lang), r in rows.items()},
        }
        dense_hits[size] = [r["hit1"] for r in rows[("dense", "all")]]
        print(name, json.dumps(report["configs"][name], ensure_ascii=False), flush=True)
    report["mcnemar_dense_hit1_vs_kept"] = {
        f"{size}_chars": mcnemar(dense_hits[size], dense_hits[KEPT_SIZE]) for size in SIZES if size != KEPT_SIZE}
    REPORT_FILE.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    import sys

    export() if sys.argv[1:] == ["export"] else main()
