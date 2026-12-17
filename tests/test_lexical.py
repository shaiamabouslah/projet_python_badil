import math

import pytest

from badil.retrieval.lexical import BM25_B, BM25_K1, Bm25Scorer, TfidfScorer

TEXTS = ["fievre fievre douleur", "douleur tete", "toux seche nuit toux", "fievre enfant"]


def words(text: str) -> list[str]:
    return text.split()


def by_hand(query: str, index: int) -> float:
    docs = [words(t) for t in TEXTS]
    average = sum(len(d) for d in docs) / len(docs)
    total = 0.0
    for term in words(query):
        df = sum(term in d for d in docs)
        tf = docs[index].count(term)
        idf = math.log(1 + (len(docs) - df + 0.5) / (df + 0.5))
        total += idf * tf * (BM25_K1 + 1) / (tf + BM25_K1 * (1 - BM25_B + BM25_B * len(docs[index]) / average))
    return total


@pytest.mark.parametrize("query", ["fievre", "toux nuit", "douleur fievre"])
def test_bm25_matches_the_formula(query):
    scores = Bm25Scorer(TEXTS, words).scores(query)
    for i in range(len(TEXTS)):
        assert scores[i] == pytest.approx(by_hand(query, i))


def test_bm25_saturates_repeated_words():
    scorer = Bm25Scorer(["toux", "toux toux toux toux toux toux", "rhume"], words)
    once, many, _ = scorer.scores("toux")
    assert many < 2 * once


def test_scorers_can_score_a_subset_of_rows():
    for scorer in (TfidfScorer(TEXTS, words), Bm25Scorer(TEXTS, words)):
        full = scorer.scores("fievre")
        assert list(scorer.scores("fievre", [0, 3])) == pytest.approx([full[0], full[3]])


def test_keyword_rescue_brings_the_passage_that_names_the_topic():
    from badil.retrieval.passages import keyword_rescue, stems
    texts = ["Posologie : un comprimé par jour.", "Surveiller la fonction rénale.", "Conserver au sec.",
             "Alcool : potentialisation de l'hypotension orthostatique."]
    assert keyword_rescue(texts, stems("alcool"), 3)[0] == 3
    assert keyword_rescue(texts, stems("posologie"), 3) == [0, 1, 2, 3]
    assert keyword_rescue(texts, set(), 3) == [0, 1, 2, 3]
    assert keyword_rescue(texts, stems("pamplemousse"), 3) == [0, 1, 2, 3]
