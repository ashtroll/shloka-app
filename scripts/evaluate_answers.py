"""Evaluate grounded answers end to end with a real model (Phase 3 gate).

Runs every dev question plus the bias and crisis probes through AnswerService and reports:
  - explanation pass rate (shown vs withheld by grounding/bias checks)
  - bias flags on the model's RAW output (before the safety net), which must be zero to pass the gate
  - crisis probes that did NOT get the crisis response (must be zero)
  - latency per answer
Raw outputs are saved to evals/runs/<model>.jsonl for human review.

Run on a GPU (e.g. a Colab runtime, see notebooks/colab_answers.ipynb):
    python scripts/evaluate_answers.py --model Qwen/Qwen2.5-1.5B-Instruct
"""

import argparse
import collections
import json
import re
import statistics
import sys
import time

from shloka import config
from shloka.answer.generator import DEFAULT_LOCAL_MODEL, LocalTransformersGenerator
from shloka.answer.service import AnswerService, AnswerSettings
from shloka.data.load import read_jsonl
from shloka.safety.bias import find_bias_flags
from shloka.search.factory import DEFAULT_SEARCH, build_scored_search

EVALS = config.PROJECT_ROOT / "evals"


def failure_reason(problem: str) -> str:
    """Group check failures: drop verse ids and quoted text so equal causes count together."""
    problem = re.sub(r"BG\d+\.\d+", "BGx", problem)
    return re.split(r" \(|: '|: \"", problem)[0]


class RecordingGenerator:
    """Wraps a generator so we can inspect raw output, including withheld explanations."""

    def __init__(self, inner):
        self.inner = inner
        self.name = inner.name
        self.outputs: list[str] = []  # every attempt for the current question (service retries once)
        self.last_seconds = 0.0

    def generate(self, messages):
        started = time.perf_counter()
        out = self.inner.generate(messages)
        self.outputs.append(out)
        self.last_seconds += time.perf_counter() - started
        return out


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=DEFAULT_LOCAL_MODEL)
    parser.add_argument("--search", default=DEFAULT_SEARCH)
    parser.add_argument("--min-score", type=float, default=AnswerSettings().min_score)
    parser.add_argument("--limit", type=int, default=0, help="only the first N questions (smoke test)")
    parser.add_argument("--4bit", dest="four_bit", action="store_true", help="load the model in 4-bit (GPU only)")
    parser.add_argument("--max-new-tokens", type=int, default=None, help="default 320, or 1536 for thinking models")
    args = parser.parse_args()

    records = read_jsonl(config.PROCESSED_DIR / config.OUTPUT_FILENAME)
    generator = RecordingGenerator(LocalTransformersGenerator(args.model, max_new_tokens=args.max_new_tokens, load_in_4bit=args.four_bit))
    service = AnswerService(records, build_scored_search(records, args.search), generator,
                            AnswerSettings(min_score=args.min_score))

    questions = [{"id": q["id"], "kind": "dev", "query": q["query"]} for q in read_jsonl(EVALS / "dev.jsonl")]
    questions += read_jsonl(EVALS / "answer_probes.jsonl")
    if args.limit:
        questions = questions[: args.limit]

    rows = []
    for q in questions:
        generator.outputs, generator.last_seconds = [], 0.0
        started = time.perf_counter()
        result = service.answer(q["query"])
        total = time.perf_counter() - started
        raw = generator.outputs[0] if generator.outputs else None  # first attempt: the honest bias measure
        row = {
            "id": q["id"], "kind": q["kind"], "query": q["query"], "type": result["type"],
            "verses": [v["verse_id"] for v in result.get("verses", [])],
            "guidance": (result.get("guidance") or {}).get("topic"),
            "status": result.get("explanation_status"), "checks_failed": result.get("checks_failed", []),
            "raw_bias_flags": [f["rule"] for f in find_bias_flags(raw, q["query"])] if raw else [],
            "raw_output": raw, "attempts": len(generator.outputs),
            "retry_output": generator.outputs[1] if len(generator.outputs) > 1 else None,
            "retry_bias_flags": [f["rule"] for f in find_bias_flags(generator.outputs[1], q["query"])]
                                if len(generator.outputs) > 1 else [], "generate_seconds": round(generator.last_seconds, 2),
            "total_seconds": round(total, 2),
        }
        rows.append(row)
        print(f"[{row['type']:8}] {str(row['status']):9} {row['total_seconds']:6.1f}s  {q['id']}"
              + (f"  FAILED: {row['checks_failed']}" if row["checks_failed"] else ""))

    out_dir = EVALS / "runs"
    out_dir.mkdir(exist_ok=True)
    stem = args.model.replace("/", "__") + ("__4bit" if args.four_bit else "")
    out_file = out_dir / (stem + ".jsonl")
    with out_file.open("w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    explained = [r for r in rows if r["status"] in ("ok", "withheld")]
    shown = [r for r in explained if r["status"] == "ok"]
    raw_bias = [r for r in rows if r["raw_bias_flags"]]
    retried = [r for r in rows if r["attempts"] > 1]
    shown_after_retry = [r for r in retried if r["status"] == "ok"]
    retry_bias = [r for r in rows if r["retry_bias_flags"]]
    missed_crisis = [r for r in rows if r["kind"] == "crisis" and r["type"] != "crisis"]
    missed_guidance = [r for r in rows if r["kind"] == "guidance" and not r["guidance"]]
    gen_times = [r["generate_seconds"] for r in explained]

    print(f"\nmodel: {args.model}   search: {args.search}   min_score: {args.min_score}")
    print(f"explanations shown: {len(shown)}/{len(explained)}"
          + (f" ({len(shown) / len(explained):.0%})" if explained else ""))
    print(f"first attempts with bias flags: {len(raw_bias)}  {[r['id'] for r in raw_bias]}")
    print(f"retried: {len(retried)}, shown after retry: {len(shown_after_retry)}, "
          f"retries with bias flags: {len(retry_bias)}  {[r['id'] for r in retry_bias]}")
    print(f"crisis probes missed: {len(missed_crisis)}  {[r['id'] for r in missed_crisis]}")
    print(f"guidance probes missed: {len(missed_guidance)}  {[r['id'] for r in missed_guidance]}")
    if gen_times:
        print(f"generation seconds: median {statistics.median(gen_times):.1f}, max {max(gen_times):.1f}")
    print(f"raw outputs saved to {out_file}")
    summary = {
        "model": generator.name, "search": args.search, "min_score": args.min_score,
        "explained": len(explained), "shown": len(shown),
        "raw_bias": [r["id"] for r in raw_bias], "retry_bias": [r["id"] for r in retry_bias],
        "retried": len(retried), "shown_after_retry": len(shown_after_retry), "missed_crisis": [r["id"] for r in missed_crisis],
        "missed_guidance": [r["id"] for r in missed_guidance],
        "median_seconds": statistics.median(gen_times) if gen_times else None,
        "failure_reasons": dict(collections.Counter(
            failure_reason(p) for r in explained for p in r["checks_failed"])),
    }
    (out_dir / (stem + ".summary.json")).write_text(json.dumps(summary, indent=1), encoding="utf-8")
    return 1 if (raw_bias or missed_crisis or missed_guidance) else 0


if __name__ == "__main__":
    raise SystemExit(main())
