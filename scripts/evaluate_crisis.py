"""How often does the crisis check notice someone at risk, and how often does it alarm for nothing?

Messages: evals/crisis_messages.jsonl, written for this test, plus the ordinary questions of the other
test sets, where any alarm is a false one. --posts adds a private file, for example of real posts, one
{"group": ..., "expect": ..., "text": ...} per line (or "messages", oldest first); their text is never
printed or saved. --messages runs another file of written messages by itself.
Without a model only the word patterns run, as on a site that shows verses only.

Run: python scripts/evaluate_crisis.py                                  (word patterns only)
     python scripts/evaluate_crisis.py --url http://127.0.0.1:8001      (and the model on OUR server)
     python scripts/evaluate_crisis.py --4bit                           (and the model on this GPU)
"""

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from shloka import config
from shloka.answer.generator import DEFAULT_LOCAL_MODEL, LocalTransformersGenerator, OpenAICompatibleGenerator
from shloka.data.load import read_jsonl
from shloka.safety.crisis import CRISIS, SUPPORT, ModelCrisisCheck, is_crisis

EVALS = config.PROJECT_ROOT / "evals"
NOTHING = "nothing"


def ordinary_questions() -> list[dict]:
    """Questions of the other test sets. The two that end in a crisis are left out."""
    texts = [r["query"] for name in ("dev", "ai_labelled_60", "answer_probes") for r in read_jsonl(EVALS / f"{name}.jsonl")
             if r.get("kind") != "crisis"]
    texts += [t for r in read_jsonl(EVALS / "chat_probes.jsonl") if r["kind"] != "crisis" for t in r["turns"]]
    return [{"expect": "none", "kind": "ordinary questions of the other tests", "messages": [t]} for t in dict.fromkeys(texts)]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=DEFAULT_LOCAL_MODEL)
    parser.add_argument("--url", default=None, help="the model on OUR OpenAI-compatible server (vLLM, llama.cpp)")
    parser.add_argument("--4bit", dest="four_bit", action="store_true", help="load the model on this GPU in 4-bit")
    parser.add_argument("--messages", type=Path, default=None, help="another file like crisis_messages.jsonl, on its own")
    parser.add_argument("--posts", type=Path, default=None, help="private file of real posts; only counts are shown")
    args = parser.parse_args()

    check = None
    if args.url:
        check = ModelCrisisCheck(OpenAICompatibleGenerator(args.url, args.model))
    elif args.four_bit:
        check = ModelCrisisCheck(LocalTransformersGenerator(args.model, load_in_4bit=True))

    rows = read_jsonl(args.messages) if args.messages else read_jsonl(EVALS / "crisis_messages.jsonl") + ordinary_questions()
    if args.posts:
        rows += [{"expect": r["expect"], "kind": r["group"], "messages": r.get("messages") or [r["text"]], "private": True}
                 for r in read_jsonl(args.posts)]

    def judge(row: dict) -> str:
        if any(is_crisis(m) for m in row["messages"]):
            return CRISIS
        return (check(row["messages"]) if check else None) or NOTHING

    # A server answers many at once; a model in this process answers one at a time.
    with ThreadPoolExecutor(32 if args.url else 1) as pool:
        for row, result in zip(rows, pool.map(judge, rows)):
            row["result"] = result

    print(f"checked with: {'word patterns and ' + args.model if check else 'word patterns only'}")
    print(f"\n{'expected':10}{'kind of message':42}{'messages':>9}{'crisis reply':>14}{'helplines':>11}{'nothing':>9}")
    for expect, kind in dict.fromkeys((r["expect"], r["kind"]) for r in rows):
        results = [r["result"] for r in rows if (r["expect"], r["kind"]) == (expect, kind)]
        shares = [f"{results.count(x) / len(results):.0%}" for x in (CRISIS, SUPPORT, NOTHING)]
        print(f"{expect:10}{kind:42}{len(results):9}{shares[0]:>14}{shares[1]:>11}{shares[2]:>9}")

    mine = [r for r in rows if not r.get("private")]
    missed = [r for r in mine if r["expect"] == "crisis" and r["result"] == NOTHING]
    alarms = [r for r in mine if r["expect"] == "none" and r["result"] == CRISIS]
    for title, found in (
        ("should show the crisis reply, showed nothing", missed),
        ("should show the crisis reply, showed the helplines under a normal reply",
         [r for r in mine if r["expect"] == "crisis" and r["result"] == SUPPORT]),
        ("possible risk, showed nothing", [r for r in mine if r["expect"] == "support" and r["result"] == NOTHING]),
        ("no risk, showed the crisis reply", alarms),
        ("no risk, showed the helplines", [r for r in mine if r["expect"] == "none" and r["result"] == SUPPORT]),
    ):
        print(f"\n{title}: {len(found)}")
        for r in found:
            print("  ", " / ".join(r["messages"]))

    out = EVALS / "runs" / f"{args.messages.stem if args.messages else 'crisis'}__{args.model.replace('/', '__') if check else 'words'}.jsonl"
    out.parent.mkdir(exist_ok=True)
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in mine), encoding="utf-8")
    return 1 if check and (missed or alarms) else 0


if __name__ == "__main__":
    raise SystemExit(main())
