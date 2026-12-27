"""The search index on disk: only texts that changed are computed again."""

import numpy as np
import pytest

from shloka.search import semantic
from shloka.search.corpus import SearchDocument


class CountingModel:
    """Turns a text into a small vector and remembers which texts it was asked for."""

    def __init__(self):
        self.seen: list[str] = []

    def encode(self, texts, **_):
        self.seen += texts
        vectors = np.array([[len(t), t.count("a") + 1, t.count("e") + 1] for t in texts], dtype=np.float64)
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


@pytest.fixture
def model(monkeypatch):
    fake = CountingModel()
    monkeypatch.setattr(semantic, "shared_model", lambda name: fake)
    return fake


def docs(*texts):
    return [SearchDocument(f"BG1.{i}", t) for i, t in enumerate(texts, 1)]


def test_only_changed_texts_are_computed_again(model, tmp_path):
    semantic.SemanticIndex(docs("anger", "form attachment", "peace"), "m", tmp_path)
    model.seen.clear()
    index = semantic.SemanticIndex(docs("anger", "from attachment", "peace", "anger"), "m", tmp_path)
    assert model.seen == ["from attachment"]
    fresh = semantic.SemanticIndex(docs("anger", "from attachment", "peace", "anger"), "m")
    assert np.allclose(index._embeddings, fresh._embeddings)


def test_an_unchanged_index_is_read_from_disk(model, tmp_path):
    semantic.SemanticIndex(docs("anger", "peace"), "m", tmp_path)
    model.seen.clear()
    semantic.SemanticIndex(docs("anger", "peace"), "m", tmp_path)
    assert model.seen == []


def test_another_models_vectors_are_never_reused(model, tmp_path):
    semantic.SemanticIndex(docs("anger", "peace"), "m", tmp_path)
    model.seen.clear()
    semantic.SemanticIndex(docs("anger", "peace"), "other", tmp_path)
    assert model.seen == ["anger", "peace"]


def test_an_older_file_without_keys_gets_them_when_it_is_read(model, tmp_path):
    semantic.SemanticIndex(docs("anger", "peace"), "m", tmp_path)
    for f in tmp_path.glob("*.keys.npy"):
        f.unlink()
    semantic.SemanticIndex(docs("anger", "peace"), "m", tmp_path)
    model.seen.clear()
    semantic.SemanticIndex(docs("anger", "peace", "duty"), "m", tmp_path)
    assert model.seen == ["duty"]
    assert not list(tmp_path.glob("*.partial"))
