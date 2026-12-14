"""Build named search methods over the verse records, shared by evaluation, labelling and the API.

Each method is a function: question -> ranked list of verse ids (best first, up to CANDIDATES).
"""

from collections.abc import Callable

from shloka import config
from shloka.search.bm25 import BM25Index
from shloka.search.corpus import (
    build_documents,
    build_situation_documents,
    build_translation_documents,
    load_situations,
)
from shloka.search.fusion import reciprocal_rank_fusion
from shloka.search.semantic import SemanticIndex

CANDIDATES = 30

# Methods whose top results are pooled for hand labelling.
POOL_METHODS = ("bm25", "semantic-minilm", "semantic-bge")

_QUERY_PREFIX_BGE = "Represent this sentence for searching relevant passages: "
SEMANTIC_MODELS = {
    "semantic-minilm": ("sentence-transformers/all-MiniLM-L6-v2", ""),
    "semantic-bge": ("BAAI/bge-base-en-v1.5", _QUERY_PREFIX_BGE),
    # Same model, also indexing generated situation lines (scripts/expand_documents.py).
    "semantic-bge-situations": ("BAAI/bge-base-en-v1.5", _QUERY_PREFIX_BGE),
}
SITUATIONS_FILE = config.PROJECT_ROOT / "data" / "expansions" / "gita_situations.jsonl"


def _semantic_documents(records: list[dict], name: str):
    documents = build_translation_documents(records)
    if name.endswith("-situations"):
        situations = load_situations(SITUATIONS_FILE)
        if not situations:
            raise FileNotFoundError(f"{name} needs {SITUATIONS_FILE}; run scripts/expand_documents.py")
        documents += build_situation_documents(situations)
    return documents

Method = Callable[[str], list[str]]


DEFAULT_SEARCH = "semantic-bge"


def build_scored_search(records: list[dict], name: str = DEFAULT_SEARCH) -> Callable[[str, int], list[tuple[str, float]]]:
    """Search returning (verse_id, score) pairs; scores feed the evidence gate."""
    if name not in SEMANTIC_MODELS:
        raise ValueError(f"scored search needs a semantic method, got {name!r}")
    model, prefix = SEMANTIC_MODELS[name]
    index = SemanticIndex(_semantic_documents(records, name), model,
                          cache_dir=config.PROCESSED_DIR / "cache", query_prefix=prefix)
    return index.search


def build_methods(records: list[dict], names: tuple[str, ...] | list[str]) -> dict[str, Method]:
    cache = config.PROCESSED_DIR / "cache"
    methods: dict[str, Method] = {}
    for name in names:
        if name == "bm25":
            index = BM25Index(build_documents(records))
            methods[name] = lambda q, index=index: [v for v, _ in index.search(q, CANDIDATES)]
        elif name in SEMANTIC_MODELS:
            model, prefix = SEMANTIC_MODELS[name]
            index = SemanticIndex(_semantic_documents(records, name), model, cache_dir=cache, query_prefix=prefix)
            methods[name] = lambda q, index=index: [v for v, _ in index.search(q, CANDIDATES)]
        elif name.startswith("hybrid:"):
            parts = name.removeprefix("hybrid:").split("+")
            inner = build_methods(records, parts)
            methods[name] = lambda q, inner=inner: [
                v for v, _ in reciprocal_rank_fusion([run(q) for run in inner.values()], top_n=CANDIDATES)
            ]
        else:
            raise ValueError(f"unknown search method {name!r}")
    return methods


def build_library_searches(records: list[dict], name: str = DEFAULT_SEARCH):
    """(main search, {scripture key: search}) for a library of scriptures: the main search covers the
    scriptures searched by default; every scripture but the Gita also gets its own search, used when a
    message names it, so "the Yoga Sutras say..." finds sutras even when Gita verses score higher."""
    from shloka.config import SCRIPTURE
    from shloka.scriptures import BY_KEY

    by_default = [r for r in records if BY_KEY[r["scripture"]].searched_by_default]
    on_request = {
        key: build_scored_search([r for r in records if r["scripture"] == key], name)
        for key in dict.fromkeys(r["scripture"] for r in records) if key != SCRIPTURE
    }
    return build_scored_search(by_default, name), on_request
