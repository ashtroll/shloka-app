"""Retrieval quality metrics with graded relevance labels.

Labels: 2 = directly answers the question, 1 = related, 0 (or missing) = not relevant.
"""

import math


def hit_at_k(ranked: list[str], relevant: dict[str, int], k: int, min_grade: int = 1) -> float:
    """1.0 if any verse with grade >= min_grade is in the top k, else 0.0. (Our phase gate uses k=5.)"""
    return float(any(relevant.get(v, 0) >= min_grade for v in ranked[:k]))


def recall_at_k(ranked: list[str], relevant: dict[str, int], k: int, min_grade: int = 1) -> float:
    """Share of relevant verses (grade >= min_grade) found in the top k."""
    wanted = {v for v, g in relevant.items() if g >= min_grade}
    if not wanted:
        return 0.0
    return len(wanted & set(ranked[:k])) / len(wanted)


def reciprocal_rank(ranked: list[str], relevant: dict[str, int], min_grade: int = 1) -> float:
    """1 / position of the first relevant verse; 0.0 if none is ranked."""
    for position, verse_id in enumerate(ranked, start=1):
        if relevant.get(verse_id, 0) >= min_grade:
            return 1.0 / position
    return 0.0


def ndcg_at_k(ranked: list[str], relevant: dict[str, int], k: int) -> float:
    """Normalised discounted cumulative gain: rewards putting the most relevant verses first. 1.0 is perfect."""
    def dcg(grades: list[int]) -> float:
        return sum((2**g - 1) / math.log2(i + 2) for i, g in enumerate(grades))

    ideal = dcg(sorted(relevant.values(), reverse=True)[:k])
    if ideal == 0:
        return 0.0
    return dcg([relevant.get(v, 0) for v in ranked[:k]]) / ideal
