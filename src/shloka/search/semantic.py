"""Meaning-based search: verses and questions become vectors; nearby vectors mean similar meaning.

Embeddings are cached on disk, keyed by the model name and a hash of the documents,
so they are recomputed only when the text or the model changes.
"""

import hashlib
import json
from pathlib import Path

import numpy as np

from shloka.search.corpus import SearchDocument

DEFAULT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"


def documents_fingerprint(documents: list[SearchDocument], model_name: str) -> str:
    payload = json.dumps([model_name, [[d.verse_id, d.text] for d in documents]], ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


class SemanticIndex:
    def __init__(self, documents: list[SearchDocument], model_name: str = DEFAULT_MODEL, cache_dir: Path | None = None):
        from sentence_transformers import SentenceTransformer  # heavy import, only when used

        self.verse_ids = [d.verse_id for d in documents]
        self._model = SentenceTransformer(model_name)
        cache = None
        if cache_dir is not None:
            cache = cache_dir / f"embeddings-{documents_fingerprint(documents, model_name)}.npy"
        if cache is not None and cache.exists():
            self._embeddings = np.load(cache)
        else:
            self._embeddings = self._model.encode(
                [d.text for d in documents], convert_to_numpy=True, normalize_embeddings=True,
                show_progress_bar=False,
            ).astype(np.float32)
            if cache is not None:
                cache.parent.mkdir(parents=True, exist_ok=True)
                np.save(cache, self._embeddings)

    def search(self, query: str, k: int = 10) -> list[tuple[str, float]]:
        """Top-k (verse_id, cosine similarity), best first; ties keep corpus order."""
        q = self._model.encode([query], convert_to_numpy=True, normalize_embeddings=True)[0]
        scores = self._embeddings @ q
        order = sorted(range(len(scores)), key=lambda i: (-float(scores[i]), i))[:k]
        return [(self.verse_ids[i], float(scores[i])) for i in order]
