"""Reciprocal Rank Fusion (RRF): merge several ranked lists into one.

Each list gives a verse 1 / (k + rank). Verses ranked well by several methods rise to the top.
It uses only ranks, so the different score scales of BM25 and embeddings don't matter.
"""


def reciprocal_rank_fusion(rankings: list[list[str]], k: int = 60, top_n: int | None = None) -> list[tuple[str, float]]:
    """Fuse ranked lists of verse ids. Returns (verse_id, fused score), best first.

    Ties are broken by first appearance across the input lists, so the output is deterministic.
    """
    scores: dict[str, float] = {}
    first_seen: dict[str, int] = {}
    position = 0
    for ranking in rankings:
        for rank, verse_id in enumerate(ranking, start=1):
            scores[verse_id] = scores.get(verse_id, 0.0) + 1.0 / (k + rank)
            if verse_id not in first_seen:
                first_seen[verse_id] = position
                position += 1
    fused = sorted(scores.items(), key=lambda item: (-item[1], first_seen[item[0]]))
    return fused[:top_n] if top_n is not None else fused
