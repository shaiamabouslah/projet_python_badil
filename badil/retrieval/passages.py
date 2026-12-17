import re
from collections import defaultdict
from functools import lru_cache

import numpy as np
from qdrant_client.models import FieldCondition, Filter, MatchValue

from badil.embedding.index import CHUNKS_COLLECTION, EXACT, PARAPHARMACY_COLLECTION, get_client
from badil.embedding.model import embed
from badil.retrieval.lexical import SCORERS
from badil.retrieval.translate import is_arabic, to_condition, to_french
from badil.text import normalize

POOL_SIZE = 30
RRF_K = 60
RERANK_POOL = 10
RELEVANT_DENSE = 0.60
MIN_DENSE_ONLY_CHARS = 60
STEM_LENGTH = 6
MIN_STEM_WORD = 4
RERANKER_NAME = "BAAI/bge-reranker-v2-m3"
LEXICAL = "bm25"
LEAFLET_POOL = 200
FRENCH_STOP_WORDS = set(
    ["le", "la", "les", "de", "des", "du", "un", "une", "pour", "contre", "et", "en", "au", "aux", "mon", "ma", "mes", "je", "ai", "a", "est", "que", "qui", "sur", "avec", "trop", "pas", "plus", "tres", "dans", "par", "chez", "ne", "arrive", "suis", "fait", "faire", "medicament", "medicaments", "traitement", "truc", "quoi", "prendre"]
)


VAGUE_WORDS = set(
    ["trouble", "troubles", "infection", "infections", "syndrome", "affection", "affections", "maladie", "maladies", "irritation", "inflammation", "chronique", "aigue", "severe", "severes", "symptome", "symptomes", "probleme", "problemes", "crise", "crises"]
)


DIGESTIVE_SITE = ("abdom", "ventr", "estom", "gastr", "digest", "intest", "colon", "coliq", "duode", "oeso", "bide")
OTHER_SENSES = [
    ("angin", ("angine de poitrine", "angor", "angineu"), ("poitrine", "angor", "cardiaque", "thorax")),
    ("tete", ("tete et du cou", "tete et cou"), ("cou", "cancer", "tumeur", "epithelioma")),
]


def tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z]+", normalize(text)) if t not in FRENCH_STOP_WORDS and len(t) > 2]


def stem(word: str) -> str:
    for suffix in ("s", "e"):
        if len(word) >= MIN_STEM_WORD and word.endswith(suffix):
            word = word[:-1]
    return word[:STEM_LENGTH]


def stems(text: str) -> set[str]:
    return {stem(t) for t in tokenize(text) if len(t) >= MIN_STEM_WORD and t not in VAGUE_WORDS}


def names_site(text_stems: set[str], site: tuple[str, ...]) -> bool:
    return any(s.startswith(site) for s in text_stems)


def digestive(text: str) -> bool:
    return names_site(stems(text), DIGESTIVE_SITE)


def is_relevant(passage: str, query_stems: set[str], lexical_hit: bool, dense_score: float) -> bool:
    if names_site(query_stems, DIGESTIVE_SITE):
        return names_site(stems(passage), DIGESTIVE_SITE)
    if query_stems & stems(passage):
        return True
    return dense_score >= RELEVANT_DENSE and len(passage) >= MIN_DENSE_ONLY_CHARS


def other_sense(query: str, passage: str) -> bool:
    query, passage = normalize(query), normalize(passage)
    return any(word in query and not any(m in query for m in query_markers)
               and any(m in passage for m in passage_markers)
               for word, passage_markers, query_markers in OTHER_SENSES)


def safe_translate(translate, text: str) -> str:
    try:
        return translate(text)
    except Exception:
        return text


def section_filter(section: str | None = None, leaflet_key: str | None = None) -> Filter | None:
    conditions = []
    if section:
        conditions.append(FieldCondition(key="sources[].section", match=MatchValue(value=section)))
    if leaflet_key:
        conditions.append(FieldCondition(key="sources[].leaflet_key", match=MatchValue(value=leaflet_key)))
    return Filter(must=conditions) if conditions else None


def scroll_all(flt: Filter | None, with_vectors: bool, collection: str = CHUNKS_COLLECTION) -> list:
    client = get_client()
    if not client.collection_exists(collection):
        return []
    points, offset = [], None
    while True:
        batch, offset = client.scroll(collection, scroll_filter=flt, limit=1000, offset=offset,
                                      with_payload=True, with_vectors=with_vectors)
        points += batch
        if offset is None:
            return points


class HybridIndex:
    def __init__(self, collection: str, flt: Filter | None, lexical: str | None = None):
        points = scroll_all(flt, with_vectors=True, collection=collection)
        self.passages = [{"id": str(p.id), "text": p.payload["text"], "sources": p.payload["sources"]} for p in points]
        self.vectors = np.array([p.vector for p in points], dtype=np.float32)
        scorer = SCORERS[lexical or LEXICAL]
        self.scorer = scorer([p["text"] for p in self.passages], tokenize) if self.passages else None

    def dense(self, text: str, k: int = POOL_SIZE) -> list[tuple[int, float]]:
        if not self.passages:
            return []
        scores = self.vectors @ np.array(embed([text])[0], dtype=np.float32)
        return [(int(i), float(scores[i])) for i in np.argsort(-scores)[:k]]

    def lexical(self, text: str, k: int = POOL_SIZE) -> list[int]:
        if not self.passages:
            return []
        scores = self.scorer.scores(text)
        return [i for i in np.argsort(-scores)[:k] if scores[i] > 0]


@lru_cache(maxsize=1)
def get_indication_index() -> HybridIndex:
    return HybridIndex(CHUNKS_COLLECTION, section_filter("indication"))


@lru_cache(maxsize=1)
def get_parapharmacy_index() -> HybridIndex:
    return HybridIndex(PARAPHARMACY_COLLECTION, None)


@lru_cache(maxsize=1)
def get_reranker():
    from sentence_transformers import CrossEncoder
    return CrossEncoder(RERANKER_NAME, max_length=256)


def fuse(rankings: list[list[int]]) -> list[int]:
    scores = defaultdict(float)
    for ranking in rankings:
        for position, item in enumerate(ranking):
            scores[item] += 1 / (RRF_K + position + 1)
    return sorted(scores, key=lambda item: -scores[item])


def search_indications(query: str, top_k: int = 5, use_reranker: bool = False, extract_condition: bool | None = None,
                       only_relevant: bool = False) -> dict:
    return hybrid_search(get_indication_index(), query, top_k, use_reranker, extract_condition, only_relevant)


def search_parapharmacy(query: str, top_k: int = 10, extract_condition: bool | None = None) -> dict:
    return hybrid_search(get_parapharmacy_index(), query, top_k, False, extract_condition, True)


def hybrid_search(index: HybridIndex, query: str, top_k: int, use_reranker: bool, extract_condition: bool | None,
                  only_relevant: bool) -> dict:
    if extract_condition is None:
        extract_condition = is_arabic(query)
    search_text = safe_translate(to_condition, query) if extract_condition else query
    dense_hits = dict(index.dense(search_text))
    lexical_hits = index.lexical(search_text)
    order = fuse([list(dense_hits), lexical_hits])
    if only_relevant:
        keyword_matches, query_stems = set(lexical_hits), stems(search_text)
        order = [i for i in order
                 if is_relevant(index.passages[i]["text"], query_stems, i in keyword_matches, dense_hits.get(i, 0.0))
                 and not other_sense(search_text, index.passages[i]["text"])]
    if use_reranker:
        pool = order[:RERANK_POOL]
        if not pool:
            return {"query": query, "search_text": search_text, "results": []}
        scores = get_reranker().predict([(search_text, index.passages[i]["text"]) for i in pool], show_progress_bar=False)
        order = [i for _, i in sorted(zip(scores, pool), key=lambda pair: -pair[0])]
    return {"query": query, "search_text": search_text, "results": [index.passages[i] for i in order[:top_k]]}


def keyword_rescue(texts: list[str], keywords: set[str], top_k: int) -> list[int]:
    order = list(range(len(texts)))
    found = [keywords & stems(text) for text in texts]
    if not keywords or any(found[i] for i in order[:top_k]):
        return order
    best = max(order, key=lambda i: (len(found[i]), -i))
    return [best] + [i for i in order if i != best] if found[best] else order


def search_leaflet(leaflet_key: str, question: str, top_k: int = 3, ignore: set[str] | None = None) -> dict:
    search_text = safe_translate(to_french, question) if is_arabic(question) else question
    points = get_client().query_points(
        CHUNKS_COLLECTION, query=embed([search_text])[0], query_filter=section_filter(leaflet_key=leaflet_key),
        limit=LEAFLET_POOL, search_params=EXACT,
    ).points
    keywords = stems(search_text) - (ignore or set()) if ignore is not None else set()
    order = keyword_rescue([p.payload["text"] for p in points], keywords, top_k)
    return {"query": question, "search_text": search_text, "keywords": keywords,
            "results": [{"id": str(points[i].id), "text": points[i].payload["text"],
                         "sources": points[i].payload["sources"]} for i in order[:top_k]]}
