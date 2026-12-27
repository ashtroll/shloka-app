"""Meaning-based search: verses and questions become vectors; nearby vectors mean similar meaning.

Several documents may share a verse id (one per translation); a verse then scores as its
best-matching document. Embeddings are cached on disk, keyed by the model name and a hash
of the documents. When some documents change, only those are computed; the vectors of the others
are taken from the older files in the cache.
"""

import hashlib
import json
import logging
import threading
from pathlib import Path

import numpy as np

from shloka.search.corpus import SearchDocument

DEFAULT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
log = logging.getLogger(__name__)


def documents_fingerprint(documents: list[SearchDocument], model_name: str) -> str:
    payload = json.dumps([model_name, [[d.verse_id, d.text] for d in documents]], ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def text_keys(texts: list[str], model_name: str) -> np.ndarray:
    """One short key per text, so its vector can be found again in another index of the same model."""
    return np.array([hashlib.sha256(f"{model_name}\0{t}".encode()).hexdigest()[:24] for t in texts], dtype="S24")


def _keys_file(cache: Path) -> Path:
    return cache.with_suffix(".keys.npy")


def _save(path: Path, array: np.ndarray) -> None:
    """Write to a temporary file first: a start that is interrupted must not leave half a file behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".partial")
    with partial.open("wb") as f:
        np.save(f, array)
    partial.replace(path)


def known_vectors(cache_dir: Path, wanted: set[bytes]) -> dict[bytes, np.ndarray]:
    """Vectors of the wanted texts that an earlier index already computed."""
    found: dict[bytes, np.ndarray] = {}
    for keys_file in sorted(cache_dir.glob("embeddings-*.keys.npy")):
        vectors_file = keys_file.with_name(keys_file.name.replace(".keys.npy", ".npy"))
        if len(found) == len(wanted) or not vectors_file.exists():
            continue
        keys, vectors = np.load(keys_file), np.load(vectors_file, mmap_mode="r")
        if len(keys) == len(vectors):
            found.update({key: np.array(vectors[i]) for i, key in enumerate(keys.tolist())
                          if key in wanted and key not in found})
    return found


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
        texts = [d.text for d in documents]
        if cache_dir is None:
            self._embeddings = self._embed(texts)
            return
        cache = cache_dir / f"embeddings-{documents_fingerprint(documents, model_name)}.npy"
        keys = text_keys(texts, model_name)
        if cache.exists():
            self._embeddings = np.load(cache)
        else:
            known = known_vectors(cache_dir, set(keys.tolist()))
            missing = list(dict.fromkeys(t for t, key in zip(texts, keys.tolist()) if key not in known))
            log.info("search index: %d texts, %d of them new", len(texts), len(missing))
            if missing:
                known.update(zip(text_keys(missing, model_name).tolist(), self._embed(missing)))
            self._embeddings = np.stack([known[key] for key in keys.tolist()])
            _save(cache, self._embeddings)
        if not _keys_file(cache).exists():
            _save(_keys_file(cache), keys)

    def _embed(self, texts: list[str]) -> np.ndarray:
        return self._model.encode(texts, convert_to_numpy=True, normalize_embeddings=True,
                                  show_progress_bar=False, batch_size=64).astype(np.float32)

    def search(self, query: str, k: int = 10) -> list[tuple[str, float]]:
        """Top-k (verse_id, cosine similarity), best first."""
        q = self._model.encode([self.query_prefix + query], convert_to_numpy=True, normalize_embeddings=True)[0]
        return best_per_verse(self.verse_ids, self._embeddings @ q, k)
