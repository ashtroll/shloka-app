"""Make the guide's training data: check-filtered conversations plus scripture-knowledge examples.

    # conversations (needs a model; a thinking model is the best teacher)
    SHLOKA_GENERATOR=openai SHLOKA_LLM_URL=http://127.0.0.1:8001 SHLOKA_MODEL=Qwen/Qwen3-4B-Thinking-2507 \
        python scripts/make_training_data.py conversations --personas 2 --workers 16
    # on a 6 GB laptop GPU (slow; a pilot):
    SHLOKA_GENERATOR=local SHLOKA_4BIT=1 python scripts/make_training_data.py conversations --limit 3

    # scripture knowledge (no model needed)
    python scripts/make_training_data.py knowledge

Output goes to data/training/ (not committed). Conversations are appended as they finish, so a
stopped run resumes where it left off (finished jobs are skipped, failed ones are tried again).
"""

import argparse
import json
import os
import sys

from shloka import config
from shloka.answer.service import DISPLAY_PREFERENCE, AnswerService
from shloka.answer.generator import generator_from_env
from shloka.data.library import load_library
from shloka.search.factory import DEFAULT_SEARCH, build_library_searches
from shloka.training.conversations import RecordingGenerator, job_key, make_conversation, plan, run_jobs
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
        jobs = jobs[:args.limit]
    print(f"{len(jobs)} conversations to run ({len(done)} done before)")

    def converse(job):
        return make_conversation(service, recorder, model, model, job["situation"], job["persona"], job["turns"])

    kept, failed = run_jobs(jobs, converse, out, log_path, args.workers)
    print(f"kept {kept} guide turns -> {out}" + (f"; {failed} conversations failed, run again to retry them" if failed else ""))
    return 1 if failed > len(jobs) // 10 else 0  # a few timeouts are normal; more means the server is in trouble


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
