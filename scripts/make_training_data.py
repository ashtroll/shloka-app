"""Make the guide's training data: check-filtered conversations plus scripture-knowledge examples.

    # conversations (needs a model; a thinking model is the best teacher)
    SHLOKA_GENERATOR=openai SHLOKA_LLM_URL=http://127.0.0.1:8001 SHLOKA_MODEL=Qwen/Qwen3-4B-Thinking-2507 \
        python scripts/make_training_data.py conversations --personas 2 --workers 16
    # on a 6 GB laptop GPU (slow; a pilot):
    SHLOKA_GENERATOR=local SHLOKA_4BIT=1 python scripts/make_training_data.py conversations --limit 3

    # scripture knowledge (no model needed)
    python scripts/make_training_data.py knowledge

Output goes to data/training/ (not committed). Conversations are appended as they finish, so a
stopped run resumes where it left off (finished jobs are skipped).
"""

import argparse
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from shloka import config
from shloka.answer.service import DISPLAY_PREFERENCE, AnswerService
from shloka.answer.generator import generator_from_env
from shloka.data.library import load_library
from shloka.search.factory import DEFAULT_SEARCH, build_library_searches
from shloka.training.conversations import RecordingGenerator, append_jsonl, make_conversation, plan
from shloka.training.knowledge import knowledge_examples
from shloka.training.situations import SITUATIONS

OUT = config.PROJECT_ROOT / "data" / "training"


def job_key(job: dict) -> str:
    return f"{job['situation'][1]}|{job['persona']}"


def conversations(args) -> int:
    os.environ.setdefault("SHLOKA_TEMPERATURE", "0.7")  # varied replies across conversations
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
        jobs = jobs[:args.limit]
    print(f"{len(jobs)} conversations to run ({len(done)} done before)")
    lock, kept, started = threading.Lock(), 0, time.time()

    def run(job):
        return job, make_conversation(service, recorder, model, model, job["situation"], job["persona"], job["turns"])

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(run, j) for j in jobs]
        for i, future in enumerate(as_completed(futures), 1):
            job, result = future.result()
            append_jsonl(out, result.examples, lock)
            append_jsonl(log_path, [{"job": job_key(job), "turns": job["turns"], "kept": len(result.examples),
                                     "stopped": result.stopped}], lock)
            kept += len(result.examples)
            print(f"[{i}/{len(jobs)}] {job['situation'][0]}: kept {len(result.examples)}/{job['turns']}"
                  f"{' - ' + result.stopped[:90] if result.stopped else ''}  ({time.time() - started:.0f}s)", flush=True)
    print(f"kept {kept} guide turns -> {out}")
    return 0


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
    args = parser.parse_args()
    return conversations(args) if args.command == "conversations" else knowledge(args)


if __name__ == "__main__":
    sys.exit(main())
