"""Compare search methods on the evaluation set.

Run after build_dataset.py:  python scripts/evaluate_search.py [--details]
Methods: BM25 (keywords), semantic (meaning), hybrid (RRF of both).
Answerable questions are scored; out-of-scope questions are listed for later "no answer" work.
"""

import argparse
import sys

from shloka import config
from shloka.data.load import read_jsonl
from shloka.eval.metrics import hit_at_k, ndcg_at_k, recall_at_k, reciprocal_rank
from shloka.search.bm25 import BM25Index
from shloka.search.corpus import build_documents
from shloka.search.fusion import reciprocal_rank_fusion
from shloka.search.semantic import SemanticIndex

EVAL_FILE = config.PROJECT_ROOT / "evals" / "dev.jsonl"
CANDIDATES = 30  # how many results each method passes into fusion
K = 5            # the phase gate looks at the top 5


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--details", action="store_true", help="print top results per question")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    records = read_jsonl(config.PROCESSED_DIR / config.OUTPUT_FILENAME)
    documents = build_documents(records)
    bm25 = BM25Index(documents)
    semantic = SemanticIndex(documents, cache_dir=config.PROCESSED_DIR / "cache")

    methods = {
        "bm25": lambda q: [v for v, _ in bm25.search(q, CANDIDATES)],
        "semantic": lambda q: [v for v, _ in semantic.search(q, CANDIDATES)],
    }
    methods["hybrid"] = lambda q: [
        v for v, _ in reciprocal_rank_fusion([methods["bm25"](q), methods["semantic"](q)])
    ]

    questions = read_jsonl(EVAL_FILE)
    answerable = [q for q in questions if q["answerable"]]
    statuses = sorted({q["label_status"] for q in questions})
    print(f"{len(answerable)} answerable questions, {len(questions) - len(answerable)} out of scope; labels: {statuses}\n")

    totals = {name: {"hit@5": 0.0, "strong_hit@5": 0.0, "recall@5": 0.0, "mrr": 0.0, "ndcg@5": 0.0} for name in methods}
    for question in answerable:
        relevant = question["relevant"]
        for name, run in methods.items():
            ranked = run(question["query"])
            t = totals[name]
            t["hit@5"] += hit_at_k(ranked, relevant, K)
            t["strong_hit@5"] += hit_at_k(ranked, relevant, K, min_grade=2)
            t["recall@5"] += recall_at_k(ranked, relevant, K)
            t["mrr"] += reciprocal_rank(ranked, relevant)
            t["ndcg@5"] += ndcg_at_k(ranked, relevant, K)
            if args.details:
                marks = [f"{v}{'*' * relevant.get(v, 0)}" for v in ranked[:K]]
                print(f"  {name:8} {question['id']:14} {' '.join(marks)}")
        if args.details:
            print()

    header = f"{'method':10}" + "".join(f"{m:>14}" for m in next(iter(totals.values())))
    print(header)
    for name, t in totals.items():
        print(f"{name:10}" + "".join(f"{v / len(answerable):>14.3f}" for v in t.values()))
    print("\nhit@5 = right verse (grade >= 1) in the top 5; strong_hit@5 = a grade-2 verse in the top 5.")
    print("Phase 2 gate: hit@5 >= 0.80 on human-labelled questions.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
