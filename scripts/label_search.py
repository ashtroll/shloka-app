"""Label search results by hand ("pooled" labelling).

For each question in evals/dev.jsonl, collects the top results of every search method,
shows each verse once, and asks for a grade:
  2 = directly answers the question   1 = related   0 = not relevant   s = skip   q = save and quit
Labels are saved to evals/judgments.jsonl after every answer, so you can stop and resume any time.
Run:  python scripts/label_search.py
"""

import json
import sys

from shloka import config
from shloka.data.load import read_jsonl
from shloka.search.factory import POOL_METHODS, build_methods

EVAL_FILE = config.PROJECT_ROOT / "evals" / "dev.jsonl"
JUDGMENTS_FILE = config.PROJECT_ROOT / "evals" / "judgments.jsonl"
POOL_DEPTH = 5
DISPLAY_CONTRIBUTOR = "adi"  # translation shown while labelling (cleanest on the bias audit)


def load_judgments() -> dict[tuple[str, str], int]:
    if not JUDGMENTS_FILE.exists():
        return {}
    return {(j["query_id"], j["verse_id"]): j["grade"] for j in read_jsonl(JUDGMENTS_FILE)}


def save_judgments(judgments: dict[tuple[str, str], int]) -> None:
    with open(JUDGMENTS_FILE, "w", encoding="utf-8", newline="\n") as f:
        for (query_id, verse_id), grade in sorted(judgments.items()):
            f.write(json.dumps({"query_id": query_id, "verse_id": verse_id, "grade": grade}) + "\n")


def verse_text(record: dict) -> str:
    for t in record["texts"]:
        if t["contributor_key"] == DISPLAY_CONTRIBUTOR and t["kind"] == "translation":
            return t["text"]
    return next((t["text"] for t in record["texts"] if t["kind"] == "translation" and t["language"] == "en"), "")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    records = {r["verse_id"]: r for r in read_jsonl(config.PROCESSED_DIR / config.OUTPUT_FILENAME)}
    methods = build_methods(list(records.values()), POOL_METHODS)
    judgments = load_judgments()

    questions = [q for q in read_jsonl(EVAL_FILE) if q["answerable"]]
    for n, question in enumerate(questions, start=1):
        pool: list[str] = []
        for run in methods.values():
            for verse_id in run(question["query"])[:POOL_DEPTH]:
                if verse_id not in pool:
                    pool.append(verse_id)
        for verse_id in question["relevant"]:
            if verse_id not in pool:
                pool.append(verse_id)
        todo = [v for v in pool if (question["id"], v) not in judgments]
        if not todo:
            continue
        print(f"\n=== [{n}/{len(questions)}] {question['query']}  ({len(todo)} to label)")
        for verse_id in todo:
            print(f"\n  {verse_id}: {verse_text(records[verse_id])}")
            while True:
                answer = input("  grade 2/1/0, s=skip, q=quit > ").strip().lower()
                if answer in {"0", "1", "2"}:
                    judgments[(question["id"], verse_id)] = int(answer)
                    save_judgments(judgments)
                    break
                if answer == "s":
                    break
                if answer == "q":
                    print(f"Saved {len(judgments)} labels to {JUDGMENTS_FILE}")
                    return 0
    print(f"\nAll done. {len(judgments)} labels in {JUDGMENTS_FILE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
