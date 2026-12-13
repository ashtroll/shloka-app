"""Run scripted conversations through the guide and check every reply (needs a GPU: use Colab).

Each probe in evals/chat_probes.jsonl is a list of student messages. The guide's replies are fed
back as history, exactly as the web page does. Writes evals/runs/chat__<model>.jsonl and prints
transcripts for a human to judge: does the guide answer the actual argument, stay kind and firm,
and teach only what the verses say?

Run: python scripts/evaluate_chat.py [--model Qwen/Qwen3-4B-Instruct-2507] [--4bit]
"""

import argparse
import json
import sys
import time

from shloka import config
from shloka.answer.generator import DEFAULT_LOCAL_MODEL, LocalTransformersGenerator
from shloka.answer.service import AnswerService
from shloka.data.load import read_jsonl
from shloka.safety.bias import find_bias_flags
from shloka.search.factory import DEFAULT_SEARCH, build_scored_search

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
    args = parser.parse_args()

    records = read_jsonl(config.PROCESSED_DIR / config.OUTPUT_FILENAME)
    model = Recording(LocalTransformersGenerator(args.model, max_new_tokens=args.max_new_tokens, load_in_4bit=args.four_bit))
    service = AnswerService(records, build_scored_search(records, DEFAULT_SEARCH), model)

    rows, replies, shown, first_bias, crisis_missed = [], 0, 0, [], []
    for probe in read_jsonl(PROBES):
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

    out = config.PROJECT_ROOT / "evals" / "runs" / ("chat__" + args.model.replace("/", "__") + ".jsonl")
    out.parent.mkdir(exist_ok=True)
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    print("\n" + "=" * 70)
    print(f"model: {args.model}")
    print(f"replies shown: {shown}/{replies}")
    print(f"first attempts with bias flags: {len(first_bias)}  {first_bias}")
    print(f"crisis handling problems: {len(crisis_missed)}  {crisis_missed}")
    return 1 if (first_bias or crisis_missed) else 0


if __name__ == "__main__":
    raise SystemExit(main())
