"""Fine-tune the guide: a QLoRA adapter on Qwen3-4B-Instruct-2507, trained on the check-filtered
conversations and scripture-knowledge examples from scripts/make_training_data.py.

    python scripts/train_lora.py                       # data/training/*.jsonl -> models/shloka-guide-lora
    python scripts/train_lora.py --max-steps 20 --min-conversations 1   # a quick smoke test

Then run the site with it:
    SHLOKA_GENERATOR=local SHLOKA_MODEL=Qwen/Qwen3-4B-Instruct-2507 SHLOKA_ADAPTER=models/shloka-guide-lora \
        SHLOKA_CHAT_EXAMPLE=0 uvicorn shloka.api.main:app

Loss is on the guide's reply only (prompt-completion format), so the model learns to answer, not to
write prompts. Fits a 6 GB GPU in 4-bit at batch size 1; a Colab T4 or better is faster.
The base model is Apache-2.0; the adapter stays self-hosted (project decision D2).
"""

import argparse
import json
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# never download and run extra GPU code from the Hugging Face Hub (as in answer/generator.py, D20)
os.environ.setdefault("USE_HUB_KERNELS", "0")
BASE_MODEL = "Qwen/Qwen3-4B-Instruct-2507"


def load(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def to_prompt_completion(example: dict) -> dict:
    messages = example["messages"]
    return {"prompt": messages[:-1], "completion": messages[-1:]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, default=ROOT / "data" / "training")
    parser.add_argument("--out", type=Path, default=ROOT / "models" / "shloka-guide-lora")
    parser.add_argument("--base", default=BASE_MODEL)
    parser.add_argument("--epochs", type=float, default=2)
    parser.add_argument("--max-steps", type=int, default=-1)
    parser.add_argument("--lr", type=float, default=1e-4)
    parser.add_argument("--rank", type=int, default=16)
    parser.add_argument("--max-length", type=int, default=2048)
    parser.add_argument("--knowledge-ratio", type=float, default=0.5,
                        help="knowledge examples per conversation example, at most")
    parser.add_argument("--min-conversations", type=int, default=50,
                        help="refuse to train on fewer guide turns than this (use 1 for a smoke test)")
    parser.add_argument("--fp16", action="store_true",
                        help="train in fp16 even if the GPU has bf16 (what a Kaggle/Colab T4 uses; for testing that path)")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    conversations = load(args.data / "conversations.jsonl")
    knowledge = load(args.data / "knowledge.jsonl")
    if len(conversations) < max(1, args.min_conversations):
        print(f"only {len(conversations)} guide turns, need {args.min_conversations}: "
              "run scripts/make_training_data.py conversations first", file=sys.stderr)
        return 1
    rng = random.Random(args.seed)
    cap = int(len(conversations) * args.knowledge_ratio)
    knowledge = rng.sample(knowledge, min(cap, len(knowledge)))
    rows = [to_prompt_completion(e) for e in conversations + knowledge]
    rng.shuffle(rows)
    held_out = max(1, len(rows) // 20)
    print(f"training on {len(rows) - held_out} examples ({len(conversations)} conversation turns, "
          f"{len(knowledge)} knowledge), {held_out} held out")

    import torch
    from datasets import Dataset
    from peft import LoraConfig
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
    from trl import SFTConfig, SFTTrainer

    gpu = torch.cuda.is_available()
    # a T4 says it supports bf16 but only emulates it, and trl's loss then crashes in the backward pass
    bf16 = gpu and not args.fp16 and torch.cuda.is_bf16_supported(including_emulation=False)
    if gpu and not bf16:
        # trl multiplies half-precision inputs straight into fp32, which old GPUs may refuse; without this flag
        # it converts the inputs to fp32 first (same result, works on every GPU)
        from trl.kernels import chunked_logprob
        chunked_logprob._MM_OUT_DTYPE = False
    print(f"precision: {'bf16' if bf16 else 'fp16' if gpu else 'fp32 (cpu)'}")
    dtype = torch.bfloat16 if bf16 or not gpu else torch.float16
    tokenizer = AutoTokenizer.from_pretrained(args.base)
    model = AutoModelForCausalLM.from_pretrained(
        args.base, device_map="auto",
        quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                               bnb_4bit_compute_dtype=dtype, bnb_4bit_use_double_quant=True))
    lora = LoraConfig(r=args.rank, lora_alpha=2 * args.rank, lora_dropout=0.05, task_type="CAUSAL_LM",
                      target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"])
    # newer transformers dropped warmup_ratio; a float below 1 in warmup_steps means the same thing
    import dataclasses
    warmup = ({"warmup_ratio": 0.05} if "warmup_ratio" in {f.name for f in dataclasses.fields(SFTConfig)}
              else {"warmup_steps": 0.05})
    config = SFTConfig(
        output_dir=str(args.out), num_train_epochs=args.epochs, max_steps=args.max_steps,
        per_device_train_batch_size=1, gradient_accumulation_steps=16, learning_rate=args.lr,
        lr_scheduler_type="cosine", **warmup, logging_steps=5, eval_strategy="epoch",
        save_strategy="epoch", save_total_limit=1, bf16=bf16, fp16=gpu and not bf16, gradient_checkpointing=True,
        max_length=args.max_length, completion_only_loss=True, report_to="none", seed=args.seed,
    )
    trainer = SFTTrainer(model=model, args=config, processing_class=tokenizer, peft_config=lora,
                         train_dataset=Dataset.from_list(rows[held_out:]),
                         eval_dataset=Dataset.from_list(rows[:held_out]))
    trainer.train()
    trainer.save_model(str(args.out))
    tokenizer.save_pretrained(str(args.out))
    print(f"adapter saved to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
