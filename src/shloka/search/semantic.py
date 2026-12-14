"""Meaning-based search: verses and questions become vectors; nearby vectors mean similar meaning.

Several documents may share a verse id (one per translation); a verse then scores as its
best-matching document. Embeddings are cached on disk, keyed by the model name and a hash
of the documents, so they are recomputed only when the text or the model changes.
"""

import hashlib
import json
import threading
from pathlib import Path

import numpy as np

from shloka.search.corpus import SearchDocument

DEFAULT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"


def documents_fingerprint(documents: list[SearchDocument], model_name: str) -> str:
    payload = json.dumps([model_name, [[d.verse_id, d.text] for d in documents]], ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def best_per_verse(verse_ids: list[str], scores: np.ndarray, k: int) -> list[tuple[str, float]]:
    """Keep each verse's highest score; return the top-k verses, ties in document order."""
    best: dict[str, float] = {}
    for i in sorted(range(len(scores)), key=lambda i: (-float(scores[i]), i)):
        verse_id = verse_ids[i]
        if verse_id not in best:
            best[verse_id] = float(scores[i])
            if len(best) == k:
                break
    return list(best.items())


_MODELS: dict[str, object] = {}
_MODELS_LOCK = threading.Lock()


def shared_model(model_name: str):
    """One copy of each embedding model per process: every scripture's index uses the same one,
    which matters on a small GPU that also holds the answer model."""
    from sentence_transformers import SentenceTransformer  # heavy import, only when used

    with _MODELS_LOCK:
        if model_name not in _MODELS:
            _MODELS[model_name] = SentenceTransformer(model_name)
        return _MODELS[model_name]


class SemanticIndex:
    def __init__(
        self,
        documents: list[SearchDocument],
        model_name: str = DEFAULT_MODEL,
        cache_dir: Path | None = None,
        query_prefix: str = "",
    ):
        self.verse_ids = [d.verse_id for d in documents]
        self.query_prefix = query_prefix
        self._model = shared_model(model_name)
        cache = None
        if cache_dir is not None:
            cache = cache_dir / f"embeddings-{documents_fingerprint(documents, model_name)}.npy"
        if cache is not None and cache.exists():
            self._embeddings = np.load(cache)
        else:
            self._embeddings = self._model.encode(
                [d.text for d in documents], convert_to_numpy=True, normalize_embeddings=True,
                show_progress_bar=False, batch_size=64,
            ).astype(np.float32)
            if cache is not None:
                cache.parent.mkdir(parents=True, exist_ok=True)
                np.save(cache, self._embeddings)

    def search(self, query: str, k: int = 10) -> list[tuple[str, float]]:
        """Top-k (verse_id, cosine similarity), best first."""
        q = self._model.encode([self.query_prefix + query], convert_to_numpy=True, normalize_embeddings=True)[0]
        return best_per_verse(self.verse_ids, self._embeddings @ q, k)
