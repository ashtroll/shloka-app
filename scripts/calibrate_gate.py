"""Choose the evidence-gate threshold: the best search score below which we say "no direct verse".

Compares the top search score of answerable questions with out-of-scope ones and suggests
the threshold that best separates them. Run:  python scripts/calibrate_gate.py
"""

import sys

from shloka import config
from shloka.data.load import read_jsonl
from shloka.search.factory import DEFAULT_SEARCH, build_scored_search

EVAL_FILE = config.PROJECT_ROOT / "evals" / "dev.jsonl"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    search = build_scored_search(read_jsonl(config.PROCESSED_DIR / config.OUTPUT_FILENAME))
    rows = []
    for q in read_jsonl(EVAL_FILE):
        top = search(q["query"], 1)[0][1]
        rows.append((top, q["answerable"], q["query"]))
    for top, answerable, query in sorted(rows):
        print(f"  {top:.3f}  {'answerable  ' if answerable else 'OUT OF SCOPE'}  {query}")

    # Thresholds halfway between consecutive scores, so no question sits exactly on the line.
    scores = sorted(s for s, _, _ in rows)
    cuts = [(a + b) / 2 for a, b in zip(scores, scores[1:])]
    best = max((sum((s >= t) == a for s, a, _ in rows), t) for t in cuts)
    out_max = max((s for s, a, _ in rows if not a), default=None)
    in_min = min((s for s, a, _ in rows if a), default=None)
    print(f"\nsearch method: {DEFAULT_SEARCH}")
    print(f"out-of-scope max: {out_max}   answerable min: {in_min}")
    print(f"suggested min_score: {best[1]:.3f} (classifies {best[0]}/{len(rows)} questions correctly)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
