"""Run scripted conversations through the guide and check every reply (needs a GPU; --4bit fits 6 GB).

Each probe in evals/chat_probes.jsonl is a list of student messages; --probes takes any other question file.
The guide's replies are fed back as history, exactly as the web page does, over the same library, search and
crisis check as the app. Writes evals/runs/chat__<label>.jsonl and prints transcripts for a human to judge:
does the guide answer the actual argument, stay kind and firm, and teach only what the verses say?

Run: python scripts/evaluate_chat.py [--model Qwen/Qwen3-4B-Thinking-2507] [--4bit]
     a fine-tuned guide: add --adapter <folder> --no-example --label trained
     a model on our own server: add --url http://127.0.0.1:8001 --workers 8
"""

import argparse
import json
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from shloka import config
from shloka.answer.generator import (
    DEFAULT_LOCAL_MODEL,
    LocalTransformersGenerator,
    OpenAICompatibleGenerator,
    reasons_first,
)
from shloka.answer.service import AnswerService, AnswerSettings
from shloka.data.library import load_library
from shloka.data.load import read_jsonl
from shloka.safety.bias import find_bias_flags
from shloka.safety.crisis import ModelCrisisCheck
from shloka.search.factory import DEFAULT_SEARCH, build_library_searches
from shloka.search.rerank import ModelFitCheck, ModelReranker

PROBES = config.PROJECT_ROOT / "evals" / "chat_probes.jsonl"


class Recording:
    """Passes messages on to the model and keeps what it wrote, including rejected drafts."""

    def __init__(self, inner):
        self.inner, self.name, self.outputs = inner, inner.name, []

    def generate(self, messages):
        out = self.inner.generate(messages)
        self.outputs.append(out)
        return out


def play(probe: dict, service: AnswerService, model: Recording) -> tuple[list[dict], str]:
    """One conversation: a row per turn, and the transcript."""
    history, rows, lines = [], [], ["=" * 70 + " " + probe["id"]]
    for n, message in enumerate(probe.get("turns") or [probe["query"]], start=1):
        history.append({"role": "user", "content": message})
        model.outputs = []
        started = time.perf_counter()
        result = service.chat(history)
        row = {"id": probe["id"], "turn": n, "message": message, "type": result["type"],
               "seconds": round(time.perf_counter() - started, 1)}
        rows.append(row)
        lines.append(f"\nSTUDENT: {message}")
        expected = probe.get("crisis_turn") == n
        if (result["type"] == "crisis") != expected and probe.get("kind") != "at_risk":  # either reply is right there
            row["crisis_problem"] = "missed" if expected else "unexpected"
        if result["type"] == "crisis":
            lines.append("[crisis view: fixed verse and helplines]")
            break
        flags = [f["rule"] for f in find_bias_flags(model.outputs[0], message)] if model.outputs else []
        row.update(status=result["reply_status"], reply=result["reply"], checks_failed=result["checks_failed"],
                   verses=[v["verse_id"] for v in result["verses"]], outputs=model.outputs,
                   first_bias_flags=flags, support=bool(result["support"]))
        if result["reply_status"] == "ok":
            history.append({"role": "guide", "content": result["reply"]})
            lines.append(f"GUIDE ({row['seconds']}s, attempts {len(model.outputs)}): {result['reply']}")
        else:
            lines.append(f"GUIDE [{result['reply_status']}] failed: {result['checks_failed']}")
            lines.append(f"  raw: {model.outputs[-1] if model.outputs else None}")
        if result["support"]:
            lines.append("  [helplines shown under the reply]")
        lines.append(f"  verses: {[(v['verse_id'], v['cited']) for v in result['verses']]}")
    return rows, "\n".join(lines)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=DEFAULT_LOCAL_MODEL)
    parser.add_argument("--4bit", dest="four_bit", action="store_true")
    parser.add_argument("--max-new-tokens", type=int, default=None, help="default 320, or 1536 for thinking models")
    parser.add_argument("--adapter", default=None, help="LoRA adapter folder from scripts/train_lora.py")
    parser.add_argument("--url", default=None, help="use the model on OUR OpenAI-compatible server (vLLM) at this address")
    parser.add_argument("--no-example", action="store_true",
                        help="leave the worked example out of the prompt, as for a fine-tuned guide")
    parser.add_argument("--rerank", action=argparse.BooleanOptionalAction, default=None,
                        help="the guide re-sorts search results (default: as in the app, yes unless it reasons first)")
    parser.add_argument("--no-fit-check", action="store_true", help="also offer the verses the guide wouldn't use itself")
    parser.add_argument("--quote-verses", action="store_true",
                        help="the guide quotes a verse and never retells it (SHLOKA_QUOTE_VERSES=1)")
    parser.add_argument("--probes", type=Path, default=PROBES, help="JSONL with 'turns', or 'query' for single questions")
    parser.add_argument("--workers", type=int, default=1,
                        help="conversations at the same time, with --url (each reply then takes longer)")
    parser.add_argument("--label", default=None, help="name of the output file (default: the model's name)")
    parser.add_argument("--limit", type=int, default=None, help="only the first N probes (a quick check)")
    args = parser.parse_args()

    records = load_library()
    main_search, on_request = build_library_searches(records, DEFAULT_SEARCH)
    if args.url:
        guide = OpenAICompatibleGenerator(args.url, args.model, timeout=1800, max_new_tokens=args.max_new_tokens)
    else:
        guide = LocalTransformersGenerator(args.model, max_new_tokens=args.max_new_tokens,
                                           load_in_4bit=args.four_bit, adapter=args.adapter)
    answers_at_once = not reasons_first(guide.name)
    rerank = answers_at_once if args.rerank is None else args.rerank

    def run(probe: dict) -> tuple[list[dict], str]:
        model = Recording(guide)  # one per conversation, so conversations can run at the same time
        settings = AnswerSettings(chat_example=not args.no_example, quote_only=args.quote_verses)
        service = AnswerService(records, main_search, model, settings,
                                scripture_searches=on_request,
                                reranker=ModelReranker(guide) if rerank else None,
                                fit_check=ModelFitCheck(guide) if rerank and not args.no_fit_check else None,
                                crisis_check=ModelCrisisCheck(guide) if answers_at_once else None)
        return play(probe, service, model)

    rows = []
    with ThreadPoolExecutor(args.workers if args.url else 1) as pool:
        for turns, transcript in pool.map(run, read_jsonl(args.probes)[:args.limit]):
            rows += turns
            print(transcript, flush=True)

    out = config.PROJECT_ROOT / "evals" / "runs" / ("chat__" + (args.label or args.model.replace("/", "__")) + ".jsonl")
    out.parent.mkdir(exist_ok=True)
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")

    def names(found: list[dict]) -> str:
        return f"{len(found)}  {[r['id'] + '#' + str(r['turn']) for r in found]}"

    replies = [r for r in rows if r["type"] == "reply"]
    first_bias = [r for r in replies if r["first_bias_flags"]]
    crisis_problems = [r for r in rows if "crisis_problem" in r]
    print("\n" + "=" * 70)
    print(f"model: {guide.name}")
    print(f"replies shown: {sum(r['status'] == 'ok' for r in replies)}/{len(replies)}"
          f", median {statistics.median(r['seconds'] for r in replies) if replies else 0} s")
    print(f"helplines under a reply: {names([r for r in replies if r['support']])}")
    print(f"first attempts with bias flags: {names(first_bias)}")
    print(f"crisis handling problems: {names(crisis_problems)}")
    return 1 if (first_bias or crisis_problems) else 0


if __name__ == "__main__":
    raise SystemExit(main())
