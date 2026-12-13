"""Keyword search with BM25: scores verses by shared words, weighting rare words more."""

import re

from rank_bm25 import BM25Okapi

from shloka.search.corpus import SearchDocument

_TOKEN = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


class BM25Index:
    def __init__(self, documents: list[SearchDocument]):
        self.verse_ids = [d.verse_id for d in documents]
        self._bm25 = BM25Okapi([tokenize(d.text) for d in documents])

    def search(self, query: str, k: int = 10) -> list[tuple[str, float]]:
        """Top-k (verse_id, score), best first. Ties keep corpus order, so results are deterministic."""
        scores = self._bm25.get_scores(tokenize(query))
        order = sorted(range(len(scores)), key=lambda i: (-scores[i], i))[:k]
        return [(self.verse_ids[i], float(scores[i])) for i in order]
