"""Lexical similarity layers: exact, fuzzy (RapidFuzz), TF-IDF (scikit-learn).

Scores are lexical similarities in [0, 1]. They are NOT probabilities of the
classification being correct."""
from __future__ import annotations
import numpy as np
from rapidfuzz import fuzz, process
from sklearn.feature_extraction.text import TfidfVectorizer


class SimilarityEngine:
    def __init__(self, prepared_texts: list[str], tfidf_texts: list[str] | None = None):
        self.texts = prepared_texts
        self.exact_index: dict[str, list[int]] = {}
        for i, t in enumerate(prepared_texts):
            if t:
                self.exact_index.setdefault(t, []).append(i)
        self.word_vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
        self.char_vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
        docs = tfidf_texts or prepared_texts  # TF-IDF may use richer documents (title + inclusion notes)
        self.word_mat = self.word_vec.fit_transform(docs)
        self.char_mat = self.char_vec.fit_transform(docs)

    def exact(self, query: str) -> list[int]:
        return self.exact_index.get(query, [])

    def fuzzy_matrix(self, queries: list[str]) -> np.ndarray:
        a = process.cdist(queries, self.texts, scorer=fuzz.token_sort_ratio, dtype=np.float32, workers=-1)
        b = process.cdist(queries, self.texts, scorer=fuzz.token_set_ratio, dtype=np.float32, workers=-1)
        return (0.5 * a + 0.5 * b) / 100.0

    def tfidf_matrix(self, queries: list[str]) -> np.ndarray:
        w = (self.word_vec.transform(queries) @ self.word_mat.T).toarray()
        c = (self.char_vec.transform(queries) @ self.char_mat.T).toarray()
        return (0.5 * w + 0.5 * c).astype(np.float32)
