import numpy as np
from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer

BM25_K1 = 1.5
BM25_B = 0.75


class TfidfScorer:
    def __init__(self, texts: list[str], tokenizer):
        self.vectorizer = TfidfVectorizer(tokenizer=tokenizer, lowercase=False, sublinear_tf=True, token_pattern=None)
        self.matrix = self.vectorizer.fit_transform(texts)

    def scores(self, query: str, rows: list[int] | None = None) -> np.ndarray:
        matrix = self.matrix if rows is None else self.matrix[rows]
        return (matrix @ self.vectorizer.transform([query]).T).toarray().ravel()


class Bm25Scorer:
    def __init__(self, texts: list[str], tokenizer, k1: float = BM25_K1, b: float = BM25_B):
        self.vectorizer = CountVectorizer(tokenizer=tokenizer, lowercase=False, token_pattern=None)
        counts = self.vectorizer.fit_transform(texts).tocsr().astype(np.float64)
        lengths = np.asarray(counts.sum(axis=1)).ravel()
        average = lengths.mean() if lengths.size and lengths.mean() > 0 else 1.0
        norm = k1 * (1 - b + b * lengths / average)
        df = np.bincount(counts.indices, minlength=counts.shape[1])
        self.idf = np.log1p((counts.shape[0] - df + 0.5) / (df + 0.5))
        rows = np.repeat(np.arange(counts.shape[0]), np.diff(counts.indptr))
        counts.data = self.idf[counts.indices] * counts.data * (k1 + 1) / (counts.data + norm[rows])
        self.matrix = counts

    def scores(self, query: str, rows: list[int] | None = None) -> np.ndarray:
        matrix = self.matrix if rows is None else self.matrix[rows]
        return (matrix @ self.vectorizer.transform([query]).T).toarray().ravel()


SCORERS = {"tfidf": TfidfScorer, "bm25": Bm25Scorer}
