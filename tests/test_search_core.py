"""Tests for the search corpus, BM25, fusion and evaluation metrics (no model downloads)."""

import math

import pytest

from shloka.eval.metrics import hit_at_k, ndcg_at_k, recall_at_k, reciprocal_rank
from shloka.search.bm25 import BM25Index, tokenize
import numpy as np

from shloka.search.corpus import SearchDocument, build_documents, build_translation_documents, strip_verse_number
from shloka.search.semantic import best_per_verse
from shloka.search.fusion import reciprocal_rank_fusion


def text(key, body, kind="translation", language="en", placeholder=False, status="unverified"):
    return {"contributor_key": key, "kind": kind, "language": language, "text": body,
            "is_placeholder": placeholder, "license_status": status}


# --- corpus ---

def test_strip_verse_number():
    assert strip_verse_number("2.47 Thy right is to work") == "Thy right is to work"
    assert strip_verse_number("2.47. Let your claim") == "Let your claim"
    assert strip_verse_number("1.12  1.29  Sri Abhinavgupta") == "Sri Abhinavgupta"
    assert strip_verse_number("No number here 2.47") == "No number here 2.47"


def test_build_documents_keeps_only_usable_english_translations():
    record = {"verse_id": "BG2.47", "sanskrit": "कर्मण्येवाधिकारस्ते", "texts": [
        text("adi", "2.47 To work alone you have the right"),
        text("sankar", "2.47 Te, your; adhikarah, right", kind="commentary"),
        text("siva", "Swami Sivananda did not comment on this sloka", placeholder=True),
        text("prabhu", "You have a right to perform", status="restricted"),
        text("tej", "कर्म करने मात्र में", language="hi"),
    ]}
    [doc] = build_documents([record])
    assert doc == SearchDocument("BG2.47", "To work alone you have the right")


def test_build_documents_falls_back_to_sanskrit():
    [doc] = build_documents([{"verse_id": "BG1.1", "sanskrit": "धर्मक्षेत्रे", "texts": []}])
    assert doc.text == "धर्मक्षेत्रे"


def test_translation_documents_one_per_translation():
    record = {"verse_id": "BG2.47", "sanskrit": "x", "texts": [
        text("adi", "2.47 To work alone"), text("siva", "2.47 Thy right is to work"),
    ]}
    docs = build_translation_documents([record])
    assert docs == [SearchDocument("BG2.47", "To work alone"), SearchDocument("BG2.47", "Thy right is to work")]


def test_best_per_verse_keeps_each_verses_top_score():
    ids = ["A", "A", "B", "C"]
    scores = np.array([0.2, 0.9, 0.5, 0.5])
    assert best_per_verse(ids, scores, k=3) == [("A", 0.9), ("B", 0.5), ("C", 0.5)]
    assert best_per_verse(ids, scores, k=1) == [("A", 0.9)]


# --- BM25 ---

DOCS = [
    SearchDocument("BG2.47", "you have a right to work but not to the fruits of work"),
    SearchDocument("BG2.63", "from anger comes delusion and from delusion loss of memory"),
    SearchDocument("BG6.35", "the mind is restless but it is controlled by practice and detachment"),
]


def test_tokenize():
    assert tokenize("Anger, DELUSION & 2.63!") == ["anger", "delusion", "2", "63"]


def test_bm25_finds_keyword_match_first():
    index = BM25Index(DOCS)
    assert index.search("anger", k=1)[0][0] == "BG2.63"
    assert index.search("restless mind practice", k=1)[0][0] == "BG6.35"


def test_bm25_is_deterministic_on_ties():
    index = BM25Index(DOCS)
    assert [v for v, _ in index.search("zzz unknown words", k=3)] == ["BG2.47", "BG2.63", "BG6.35"]


# --- fusion ---

def test_rrf_rewards_agreement():
    fused = reciprocal_rank_fusion([["A", "B", "C"], ["B", "C", "A"]])
    assert fused[0][0] == "B"  # ranked 2nd and 1st beats 1st and 3rd


def test_rrf_scores_and_top_n():
    fused = reciprocal_rank_fusion([["A", "B"], ["A"]], k=60, top_n=1)
    assert fused == [("A", pytest.approx(2 / 61))]


def test_rrf_ties_broken_by_first_appearance():
    fused = reciprocal_rank_fusion([["A", "B"], ["B", "A"]])
    assert [v for v, _ in fused] == ["A", "B"]


# --- metrics ---

RELEVANT = {"BG2.47": 2, "BG3.19": 1, "BG2.48": 0}


def test_hit_at_k():
    assert hit_at_k(["X", "BG3.19"], RELEVANT, k=2) == 1.0
    assert hit_at_k(["X", "BG3.19"], RELEVANT, k=1) == 0.0
    assert hit_at_k(["BG3.19"], RELEVANT, k=1, min_grade=2) == 0.0
    assert hit_at_k(["BG2.48"], RELEVANT, k=1) == 0.0  # grade 0 doesn't count


def test_recall_at_k():
    assert recall_at_k(["BG2.47", "X"], RELEVANT, k=2) == 0.5
    assert recall_at_k(["X"], {}, k=1) == 0.0


def test_reciprocal_rank():
    assert reciprocal_rank(["X", "Y", "BG2.47"], RELEVANT) == pytest.approx(1 / 3)
    assert reciprocal_rank(["X"], RELEVANT) == 0.0


def test_ndcg_perfect_and_worse():
    assert ndcg_at_k(["BG2.47", "BG3.19"], RELEVANT, k=2) == pytest.approx(1.0)
    swapped = ndcg_at_k(["BG3.19", "BG2.47"], RELEVANT, k=2)
    expected = (1 / math.log2(2) + 3 / math.log2(3)) / (3 / math.log2(2) + 1 / math.log2(3))
    assert swapped == pytest.approx(expected)
    assert ndcg_at_k(["X"], {"X": 0}, k=1) == 0.0
