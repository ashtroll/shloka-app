"""Compare search methods on the evaluation set.

Run after build_dataset.py:
    python scripts/evaluate_search.py [--methods bm25 semantic-bge ...] [--details]
    python scripts/evaluate_search.py --questions evals/ai_labelled_60.jsonl   (AI labels: good for comparing
        methods, but they do not count toward the 80% gate)
Hand labels in evals/judgments.jsonl (from label_search.py) replace a question's draft labels.
"""

import argparse
import sys
from pathlib import Path

from shloka import config
from shloka.data.load import read_jsonl
from shloka.eval.metrics import hit_at_k, ndcg_at_k, recall_at_k, reciprocal_rank
from shloka.search.factory import build_methods

EVAL_FILE = config.PROJECT_ROOT / "evals" / "dev.jsonl"
JUDGMENTS_FILE = config.PROJECT_ROOT / "evals" / "judgments.jsonl"
DEFAULT_METHODS = ["bm25", "semantic-minilm", "semantic-bge", "hybrid:bm25+semantic-bge"]
K = 5


def load_questions(path: Path = EVAL_FILE) -> list[dict]:
    """Questions with human labels where available (label_status 'human'), else draft labels."""
    questions = read_jsonl(path)
    if JUDGMENTS_FILE.exists():
        human: dict[str, dict[str, int]] = {}
        for j in read_jsonl(JUDGMENTS_FILE):
            human.setdefault(j["query_id"], {})[j["verse_id"]] = j["grade"]
        for q in questions:
            if q["id"] in human:
                q["relevant"] = {v: g for v, g in human[q["id"]].items() if g > 0}
                q["label_status"] = "human"
    return questions


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--methods", nargs="+", default=DEFAULT_METHODS)
    parser.add_argument("--questions", type=Path, default=EVAL_FILE)
    parser.add_argument("--details", action="store_true", help="print top results per question")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    records = read_jsonl(config.PROCESSED_DIR / config.OUTPUT_FILENAME)
    methods = build_methods(records, args.methods)

    questions = load_questions(args.questions)
    answerable = [q for q in questions if q["answerable"]]
    human = sum(q["label_status"] == "human" for q in answerable)
    print(f"{len(answerable)} answerable questions ({human} human-labelled), "
          f"{len(questions) - len(answerable)} out of scope\n")

    names = ["hit@5", "strong_hit@5", "recall@5", "mrr", "ndcg@5"]
    totals = {m: dict.fromkeys(names, 0.0) for m in methods}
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
                print(f"  {name:26} {question['id']:14} {' '.join(marks)}")
        if args.details:
            print()

    width = max(len(m) for m in methods) + 2
    print(f"{'method':{width}}" + "".join(f"{n:>14}" for n in names))
    for name, t in totals.items():
        print(f"{name:{width}}" + "".join(f"{t[n] / len(answerable):>14.3f}" for n in names))
    print("\nhit@5 = a relevant verse (grade >= 1) in the top 5; strong_hit@5 = a grade-2 verse in the top 5.")
    print("Phase 2 gate: hit@5 >= 0.80 on human-labelled questions.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
