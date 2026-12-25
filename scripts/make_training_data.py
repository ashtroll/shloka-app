"""Make the guide's training data: check-filtered conversations plus scripture-knowledge examples.

    # conversations (needs a model; a thinking model is the best teacher)
    SHLOKA_GENERATOR=openai SHLOKA_LLM_URL=http://127.0.0.1:8001 SHLOKA_MODEL=Qwen/Qwen3-4B-Thinking-2507 \
        python scripts/make_training_data.py conversations --personas 2 --workers 16
    # on a 6 GB laptop GPU (slow; a pilot):
    SHLOKA_GENERATOR=local SHLOKA_4BIT=1 python scripts/make_training_data.py conversations --limit 3

    # scripture knowledge (no model needed)
    python scripts/make_training_data.py knowledge

    # review saved replies again with a stronger judge; writes <file>.rejudged.jsonl next to the input
    SHLOKA_GENERATOR=openai ... python scripts/make_training_data.py rejudge data/training/conversations.jsonl

Output goes to data/training/ (not committed). Conversations are appended as they finish, so a
stopped run resumes where it left off (finished jobs are skipped, failed ones are tried again).
"""

import argparse
import json
import os
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from shloka import config
from shloka.answer.service import DISPLAY_PREFERENCE, AnswerService
from shloka.answer.generator import generator_from_env
from shloka.data.library import load_library
from shloka.search.factory import DEFAULT_SEARCH, build_library_searches
from shloka.training.conversations import RecordingGenerator, job_key, judge, make_conversation, plan, run_jobs, saved_turn
from shloka.training.knowledge import knowledge_examples
from shloka.training.situations import SITUATIONS

OUT = config.PROJECT_ROOT / "data" / "training"


def conversations(args) -> int:
    os.environ.setdefault("SHLOKA_TEMPERATURE", "0.7")  # varied replies across conversations
    # with many requests in parallel each one is slow (about 10 tokens/s on two T4s), and a judge may use 6,144
    os.environ.setdefault("SHLOKA_LLM_TIMEOUT", "1800")
    records = load_library()
    main_search, on_request = build_library_searches(records, DEFAULT_SEARCH)
    model = generator_from_env(os.environ.get("SHLOKA_GENERATOR", "local"))
    if model is None:
        raise SystemExit("set SHLOKA_GENERATOR to local or openai")
    recorder = RecordingGenerator(model)
    service = AnswerService(records, main_search, recorder, scripture_searches=on_request)
    OUT.mkdir(parents=True, exist_ok=True)
    out, log_path = OUT / "conversations.jsonl", OUT / "conversation_runs.jsonl"
    done = set()
    if log_path.exists():
        done = {json.loads(line)["job"] for line in log_path.open(encoding="utf-8")}
    jobs = [j for j in plan(list(SITUATIONS), args.personas, seed=args.seed) if job_key(j) not in done]
    if args.limit:
        jobs = random.Random(args.seed).sample(jobs, min(args.limit, len(jobs)))  # a pilot across all areas
    print(f"{len(jobs)} conversations to run ({len(done)} done before)")

    def converse(job):
        return make_conversation(service, recorder, model, model, job["situation"], job["persona"], job["turns"])

    kept, failed = run_jobs(jobs, converse, out, log_path, args.workers)
    print(f"kept {kept} guide turns -> {out}" + (f"; {failed} conversations failed, run again to retry them" if failed else ""))
    return 1 if failed > len(jobs) // 10 else 0  # a few timeouts are normal; more means the server is in trouble


def rejudge(args) -> int:
    os.environ.setdefault("SHLOKA_LLM_TIMEOUT", "1800")
    examples = [json.loads(line) for line in args.file.open(encoding="utf-8")]
    chosen = set(range(len(examples)))
    if args.sample:
        chosen = set(random.Random(args.seed).sample(sorted(chosen), min(args.sample, len(examples)))) | set(args.also)
    model = generator_from_env(os.environ.get("SHLOKA_GENERATOR", "local"))
    if model is None:
        raise SystemExit("set SHLOKA_GENERATOR to local or openai")

    def review(i):
        history, reply, verses = saved_turn(examples[i])
        try:
            passed, verdict = judge(model, history, reply, verses)
        except Exception as error:  # noqa: BLE001 - one failed call must not lose the other reviews
            passed, verdict = None, f"{type(error).__name__}: {str(error)[:120]}"
        return {"index": i, "passed": passed, "verdict": verdict, "student": history[-1]["content"], "reply": reply}

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(review, sorted(chosen)))
    out = args.file.with_suffix(".rejudged.jsonl")
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    failed = sum(r["passed"] is None for r in rows)
    print(f"{sum(r['passed'] is True for r in rows)} of {len(rows)} replies pass, {failed} calls failed -> {out}")
    return 1 if failed > len(rows) // 10 else 0


def knowledge(args) -> int:
    examples = knowledge_examples(load_library(), DISPLAY_PREFERENCE, {"valmiki_ramayana": args.ramayana, "mahabharata": args.mahabharata},
                                  seed=args.seed)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "knowledge.jsonl"
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for e in examples:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    print(f"{len(examples)} knowledge examples -> {path}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("conversations")
    c.add_argument("--personas", type=int, default=2, help="personas per situation")
    c.add_argument("--workers", type=int, default=1, help="parallel conversations (use >1 with a vLLM server)")
    c.add_argument("--limit", type=int, default=0, help="run only this many conversations (a pilot)")
    c.add_argument("--seed", type=int, default=0)
    k = sub.add_parser("knowledge")
    k.add_argument("--ramayana", type=int, default=1500, help="Ramayana verses to sample (it has ~14,700)")
    k.add_argument("--mahabharata", type=int, default=2500, help="Mahabharata verses to sample (it has ~55,000)")
    k.add_argument("--seed", type=int, default=0)
    r = sub.add_parser("rejudge")
    r.add_argument("file", type=Path)
    r.add_argument("--sample", type=int, default=0, help="review only this many, picked at random")
    r.add_argument("--also", type=int, nargs="*", default=[], help="line numbers (from 0) to add to the sample")
    r.add_argument("--workers", type=int, default=1)
    r.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    return {"conversations": conversations, "knowledge": knowledge, "rejudge": rejudge}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
