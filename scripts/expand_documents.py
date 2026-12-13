"""Generate plain-English "situations" for each of Krishna's verses, to help search (Phase 2).

People ask "work stress is crushing me"; translations say "perform action without attachment".
A local open-weight model lists everyday situations each verse speaks to, and search indexes
those lines alongside the translations. The lines are search keys only: they are never shown
to users, never sent to the answer model, and lines failing the bias rules are dropped.

Only Krishna's verses are expanded, so search leans toward his teaching rather than
battlefield narration or Arjuna's despair.

Run on a GPU (notebooks/colab_expand.ipynb):
    python scripts/expand_documents.py --model Qwen/Qwen3-4B-Instruct-2507
Output: data/expansions/gita_situations.jsonl (committed; rebuilt only when we change the model).
"""

import argparse
import json
import sys
import time

from shloka import config
from shloka.answer.generator import DEFAULT_LOCAL_MODEL
from shloka.answer.service import AnswerService
from shloka.data.load import read_jsonl
from shloka.search.situations import SYSTEM, parse_situations

OUT_FILE = config.PROJECT_ROOT / "data" / "expansions" / "gita_situations.jsonl"
def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=DEFAULT_LOCAL_MODEL)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    records = read_jsonl(config.PROCESSED_DIR / config.OUTPUT_FILENAME)
    service = AnswerService(records, lambda q, k: [], None)
    # Verses with no displayable English translation (only placeholders or restricted text)
    # are skipped: there is nothing safe to give the model.
    verses = [r for r in records if r["speaker"] == "Krishna"
              and service.verse_card(r["verse_id"])["translation"] is not None]
    skipped = sum(r["speaker"] == "Krishna" for r in records) - len(verses)
    print(f"{len(verses)} of Krishna's verses to expand ({skipped} skipped: no usable translation)")
    if args.limit:
        verses = verses[: args.limit]

    tokenizer = AutoTokenizer.from_pretrained(args.model, padding_side="left")
    model = AutoModelForCausalLM.from_pretrained(args.model, dtype=torch.float16).to("cuda").eval()

    rows, started = [], time.perf_counter()
    for i in range(0, len(verses), args.batch_size):
        batch = verses[i: i + args.batch_size]
        prompts = []
        for r in batch:
            translation = service.verse_card(r["verse_id"])["translation"]
            messages = [{"role": "system", "content": SYSTEM},
                        {"role": "user", "content": f"Verse {r['verse_id']} (spoken by Krishna): {translation['text']}"}]
            prompts.append(tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True))
        inputs = tokenizer(prompts, return_tensors="pt", padding=True).to("cuda")
        with torch.no_grad():
            out = model.generate(**inputs, max_new_tokens=100, do_sample=False, pad_token_id=tokenizer.eos_token_id)
        for r, seq in zip(batch, out):
            text = tokenizer.decode(seq[inputs["input_ids"].shape[1]:], skip_special_tokens=True)
            rows.append({"verse_id": r["verse_id"], "situations": parse_situations(text), "raw": text.strip()})
        print(f"{min(i + args.batch_size, len(verses))}/{len(verses)}  {time.perf_counter() - started:.0f}s", flush=True)

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with OUT_FILE.open("w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"meta": {"model": args.model, "verses": len(rows),
                                     "note": "search keys only; never shown to users"}}) + "\n")
        for row in rows:
            f.write(json.dumps({"verse_id": row["verse_id"], "situations": row["situations"]},
                               ensure_ascii=False) + "\n")
    empty = sum(not r["situations"] for r in rows)
    print(f"wrote {OUT_FILE} ({len(rows)} verses, {empty} with no situations)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
