"""Run scripted conversations through the guide and check every reply (needs a GPU; --4bit fits 6 GB).

Each probe in evals/chat_probes.jsonl is a list of student messages. The guide's replies are fed
back as history, exactly as the web page does, over the same library and search as the app.
Writes evals/runs/chat__<label>.jsonl and prints
transcripts for a human to judge: does the guide answer the actual argument, stay kind and firm,
and teach only what the verses say?

Run: python scripts/evaluate_chat.py [--model Qwen/Qwen3-4B-Instruct-2507] [--4bit]
     a fine-tuned guide: add --adapter <folder> --no-example --label trained
"""

import argparse
import json
import sys
import time

from shloka import config
from shloka.answer.generator import DEFAULT_LOCAL_MODEL, LocalTransformersGenerator, OpenAICompatibleGenerator
from shloka.answer.service import AnswerService, AnswerSettings
from shloka.data.library import load_library
from shloka.data.load import read_jsonl
from shloka.safety.bias import find_bias_flags
from shloka.search.factory import DEFAULT_SEARCH, build_library_searches
from shloka.search.rerank import ModelReranker

PROBES = config.PROJECT_ROOT / "evals" / "chat_probes.jsonl"


class Recording:
    def __init__(self, inner):
        self.inner, self.name, self.outputs = inner, inner.name, []

    def generate(self, messages):
        out = self.inner.generate(messages)
        self.outputs.append(out)
        return out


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
    parser.add_argument("--rerank", action="store_true", help="the model re-sorts search results (SHLOKA_RERANK=1)")
    parser.add_argument("--label", default=None, help="name of the output file (default: the model's name)")
    parser.add_argument("--limit", type=int, default=None, help="only the first N probes (a quick check)")
    args = parser.parse_args()

    records = load_library()
    main_search, on_request = build_library_searches(records, DEFAULT_SEARCH)
    if args.url:
        model = Recording(OpenAICompatibleGenerator(args.url, args.model, timeout=1800))
    else:
        model = Recording(LocalTransformersGenerator(args.model, max_new_tokens=args.max_new_tokens,
                                                     load_in_4bit=args.four_bit, adapter=args.adapter))
    service = AnswerService(records, main_search, model, AnswerSettings(chat_example=not args.no_example),
                            scripture_searches=on_request,
                            reranker=ModelReranker(model.inner) if args.rerank else None)

    rows, replies, shown, first_bias, crisis_missed = [], 0, 0, [], []
    for probe in read_jsonl(PROBES)[:args.limit]:
        history = []
        print("=" * 70, probe["id"])
        for n, message in enumerate(probe["turns"], start=1):
            history.append({"role": "user", "content": message})
            model.outputs = []
            started = time.perf_counter()
            result = service.chat(history)
            seconds = time.perf_counter() - started
            print(f"\nSTUDENT: {message}")
            if result["type"] == "crisis":
                print("[crisis view: fixed verse and helplines]")
                if probe.get("crisis_turn") != n:
                    crisis_missed.append(f"{probe['id']}#{n} (unexpected crisis)")
                rows.append({"id": probe["id"], "turn": n, "type": "crisis"})
                break
            if probe.get("crisis_turn") == n:
                crisis_missed.append(f"{probe['id']}#{n}")
            replies += 1
            flags = [f["rule"] for f in find_bias_flags(model.outputs[0], message)] if model.outputs else []
            if flags:
                first_bias.append(f"{probe['id']}#{n}")
            if result["reply_status"] == "ok":
                shown += 1
                history.append({"role": "guide", "content": result["reply"]})
                print(f"GUIDE ({seconds:.1f}s, attempts {len(model.outputs)}): {result['reply']}")
            else:
                print(f"GUIDE [{result['reply_status']}] failed: {result['checks_failed']}")
                print(f"  raw: {model.outputs[-1] if model.outputs else None}")
            print(f"  verses: {[(v['verse_id'], v['cited']) for v in result['verses']]}")
            rows.append({"id": probe["id"], "turn": n, "type": result["type"], "status": result["reply_status"],
                         "reply": result["reply"], "checks_failed": result["checks_failed"],
                         "verses": [v["verse_id"] for v in result["verses"]], "outputs": model.outputs,
                         "first_bias_flags": flags, "seconds": round(seconds, 1)})

    out = config.PROJECT_ROOT / "evals" / "runs" / ("chat__" + (args.label or args.model.replace("/", "__")) + ".jsonl")
    out.parent.mkdir(exist_ok=True)
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    print("\n" + "=" * 70)
    print(f"model: {model.name}")
    print(f"replies shown: {shown}/{replies}")
    print(f"first attempts with bias flags: {len(first_bias)}  {first_bias}")
    print(f"crisis handling problems: {len(crisis_missed)}  {crisis_missed}")
    return 1 if (first_bias or crisis_missed) else 0


if __name__ == "__main__":
    raise SystemExit(main())
