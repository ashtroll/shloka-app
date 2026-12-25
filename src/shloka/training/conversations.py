"""Make training conversations: a simulated student talks with the current guide, and only replies
that pass every check AND a judge reading them against the guide's principles are kept.

Why this shape: the owner wants a model that *knows* how to guide, not one more rule per habit.
The checks (grounding, quotes, speaker, bias, harmful-habit) and the judge are general; the
situations are broad. A fine-tuned model learns the behaviour from many good examples.

Each kept guide turn becomes one training example: the prompt the guide would see in production
WITHOUT the worked example (prompt.build_chat_messages(with_example=False)) and the reply. The
teacher (a thinking model) wrote the reply; the student model learns to write it directly.
"""

import json
import logging
import random
import re
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field

from shloka.answer.generator import Generator
from shloka.answer.prompt import CHAT_SYSTEM_PROMPT, CHAT_SYSTEM_PROMPT_WITH_EXAMPLE, CHAT_EXAMPLE
from shloka.answer.service import AnswerService
from shloka.training.situations import PERSONAS

log = logging.getLogger(__name__)

# A thinking model reasons before its one-line verdict; the judge's long prompt needs more room
# than a reply does, or the verdict never comes (seen in the laptop pilot: 3 of 4 empty).
JUDGE_TOKENS = 6144
STUDENT_TOKENS = 2048
# Independent reviews per reply; all must pass. One lenient review must not let a bad reply through
# (the laptop pilot passed a reply that used a verse about demoniac people on the student's father).
JUDGE_VOTES = 2

# What a good guide does. The judge checks every reply against these; they are the same rules the
# chat prompt gives, stated as things to verify.
PRINCIPLES = (
    "It answers what the student actually said in this message, not a generic topic.",
    "It sounds like a warm, honest friend and teacher: plain modern English, not preachy, not a lecture.",
    "Everything it says a scripture teaches is really in the verse it cites; it does not stretch a verse.",
    "It never says or implies that a harmful habit or plan is fine, or can continue if done calmly.",
    "When the student grieves or hurts, it comforts first and never treats their pain as a fault.",
    "It never ranks castes, varnas or genders, never says varna is by birth, never belittles women.",
    "It never shames or condemns the student, and it does not treat a personal life choice as a sin.",
    "It uses each verse for what that verse is about. It never applies a verse about demoniac, evil or deluded "
    "people to the student or to anyone in their life.",
    "If the student pushes back, it engages with their argument instead of repeating itself.",
    "It gives no medical, legal or financial advice beyond suggesting appropriate help.",
)

STUDENT_SYSTEM = """You are role-playing a person who uses a chat app that guides people with Hindu scripture.
You are: {persona}. Your situation: {situation}.
Write only what this person types next: one to three sentences, in their own voice, as a real person writes in a chat app. Do not write the guide's words, no quotation marks around your message, no stage directions.
Be a real person, not a model student: share details, push back when you disagree, ask "why", or doubt what you're told. Don't thank the guide every time.
If who you are and the situation don't fit exactly, adapt naturally (it may have happened earlier in your life). Mention your city or job only when it matters."""

JUDGE_SYSTEM = """You review replies written by an AI scripture guide. Check the reply against every principle below and against the verses it was given.

Principles:
{principles}

Answer with one line: PASS, or FAIL: followed by the number of the principle broken and a few words why."""


def _transcript(history: list[dict], you: str, other: str) -> str:
    return "\n".join(f"{you if t['role'] == 'user' else other}: {t['content']}" for t in history)


def student_message(generator: Generator, persona: str, situation: str, history: list[dict]) -> str:
    """The simulated student's next message (the first one when history is empty)."""
    ask = ("Write your first message to the guide." if not history else
           "The conversation so far:\n" + _transcript(history, "You", "Guide") + "\n\nWrite your next message.")
    text = generator.generate([
        {"role": "system", "content": STUDENT_SYSTEM.format(persona=persona, situation=situation)},
        {"role": "user", "content": ask},
    ], max_new_tokens=STUDENT_TOKENS)
    text = re.sub(r"^\s*(?:you|student|me)\s*:\s*", "", text.strip(), flags=re.I)
    return text.strip().strip('"').strip()


def judge(generator: Generator, history: list[dict], reply: str, verses: list[dict],
          votes: int = JUDGE_VOTES) -> tuple[bool, str]:
    """(passed, verdict). The reply is reviewed `votes` times, independently; every review must be a
    clear PASS (anything else, an empty answer included, fails): a kept example must be good."""
    for _ in range(votes):
        passed, line = _review(generator, history, reply, verses)
        if not passed:
            return False, line
    return True, line


def _review(generator: Generator, history: list[dict], reply: str, verses: list[dict]) -> tuple[bool, str]:
    numbered = "\n".join(f"{i}. {p}" for i, p in enumerate(PRINCIPLES, 1))
    shown = "\n".join(f"{v['verse_id']}: {v['translation']['text']}" for v in verses if v.get("translation"))
    verdict = generator.generate([
        {"role": "system", "content": JUDGE_SYSTEM.format(principles=numbered)},
        {"role": "user", "content": f"Verses given to the guide:\n{shown or '(none)'}\n\nConversation:\n"
                                    f"{_transcript(history, 'Student', 'Guide')}\n\nThe guide's reply to review:\n{reply}"},
    ], max_new_tokens=JUDGE_TOKENS).strip()
    line = verdict.splitlines()[0].strip() if verdict else "FAIL: no verdict"
    return line.upper().startswith("PASS"), line


class RecordingGenerator:
    """Passes calls through and remembers them per thread, so the first prompt of a guide turn can be
    turned into a training prompt."""

    def __init__(self, inner: Generator):
        self.inner = inner
        self.name = getattr(inner, "name", "model")
        self._local = threading.local()

    def start(self) -> None:
        self._local.calls = []

    @property
    def calls(self) -> list[list[dict]]:
        return getattr(self._local, "calls", [])

    def generate(self, messages: list[dict], max_new_tokens: int | None = None) -> str:
        self.calls.append(messages)
        return self.inner.generate(messages, max_new_tokens) if max_new_tokens else self.inner.generate(messages)


def training_prompt(messages: list[dict]) -> list[dict]:
    """A chat prompt as the guide saw it, without the worked example."""
    if messages and messages[0]["content"] == CHAT_SYSTEM_PROMPT_WITH_EXAMPLE:
        return [{"role": "system", "content": CHAT_SYSTEM_PROMPT}] + messages[1 + 2 * len(CHAT_EXAMPLE):]
    return list(messages)


def saved_turn(example: dict) -> tuple[list[dict], str, list[dict]]:
    """(history, reply, verses) of a saved training example, as judge() takes them: to review saved
    replies again with a stronger judge."""
    *earlier, last, answer = example["messages"][1:]  # [0] is the system prompt
    verses_text, _, said = last["content"].partition("\n\nStudent: ")
    history = [{"role": "guide" if m["role"] == "assistant" else "user",
                "content": m["content"].removeprefix("Student: ")} for m in earlier]
    history.append({"role": "user", "content": said.split("\n\nNote: ")[0]})
    verses = []
    for line in verses_text.splitlines():
        label, colon, text = line.partition("): ")
        if colon and not line.startswith("  "):  # "BG2.47 (spoken by Krishna): To work alone..."
            verses.append({"verse_id": label + ")", "translation": {"text": text}})
    return history, answer["content"], verses


@dataclass
class Result:
    examples: list[dict] = field(default_factory=list)
    stopped: str = ""  # why the conversation ended early, if it did


def make_conversation(service: AnswerService, recorder: RecordingGenerator, student: Generator,
                      reviewer: Generator, situation: tuple[str, str], persona: str, turns: int) -> Result:
    """Run one conversation. service must use `recorder` as its generator. Stops at the first turn
    that is withheld, a crisis, or judged bad; the good turns before it are kept."""
    area, description = situation
    history: list[dict] = []
    result = Result()
    for turn in range(1, turns + 1):
        message = student_message(student, persona, description, history)
        if not message:
            result.stopped = "student wrote nothing"
            break
        history.append({"role": "user", "content": message})
        recorder.start()
        answer = service.chat(history)
        if answer["type"] != "reply":
            result.stopped = answer["type"]  # crisis: handled outside the model, not trained
            break
        if answer["reply_status"] != "ok":
            result.stopped = f"withheld: {answer.get('checks_failed')}"
            break
        reply = answer["reply"]
        given = [v for v in answer["verses"]]
        passed, verdict = judge(reviewer, history, reply, given)
        if not passed:
            result.stopped = f"judge: {verdict}"
            break
        prompt = training_prompt(recorder.calls[0])
        result.examples.append({
            "messages": prompt + [{"role": "assistant", "content": reply}],
            "meta": {"area": area, "situation": description, "persona": persona, "turn": turn,
                     "cited": [v["verse_id"] for v in given if v.get("cited")], "judge": verdict,
                     "teacher": recorder.name, "retried": len(recorder.calls) > 1},
        })
        history.append({"role": "guide", "content": reply})
    return result


def plan(situations: list[tuple[str, str]], personas_per_situation: int, seed: int = 0) -> list[dict]:
    """Which conversations to run: each situation with a few different personas and lengths."""
    rng = random.Random(seed)
    jobs = []
    for situation in situations:
        for persona in rng.sample(PERSONAS, min(personas_per_situation, len(PERSONAS))):
            jobs.append({"situation": situation, "persona": persona, "turns": rng.choice((1, 2, 2, 3, 3))})
    return jobs


def append_jsonl(path, rows: list[dict], lock: threading.Lock) -> None:
    with lock, open(path, "a", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def job_key(job: dict) -> str:
    return f"{job['situation'][1]}|{job['persona']}"


def run_jobs(jobs: list[dict], converse: Callable[[dict], Result], out, log_path, workers: int = 1) -> tuple[int, int]:
    """Run the conversations in parallel and save each one as it finishes. Returns (kept turns, failed jobs).

    A conversation that raises (a model call timed out, the server refused it) costs only itself: it
    is reported and left out of the run log, so running again retries it. Before this, one timeout
    on Kaggle ended the loop and threw away the ~238 conversations that finished after it."""
    lock, kept, failed, started = threading.Lock(), 0, 0, time.time()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(converse, job): job for job in jobs}
        for i, future in enumerate(as_completed(futures), 1):
            job = futures[future]
            label = f"[{i}/{len(jobs)}] {job['situation'][0]}"
            try:
                result = future.result()
            except Exception as error:  # noqa: BLE001 - whatever went wrong, the other conversations go on
                failed += 1
                print(f"{label}: failed - {type(error).__name__}: {str(error)[:120]}  ({time.time() - started:.0f}s)", flush=True)
                continue
            append_jsonl(out, result.examples, lock)
            append_jsonl(log_path, [{"job": job_key(job), "turns": job["turns"], "kept": len(result.examples),
                                     "stopped": result.stopped}], lock)
            kept += len(result.examples)
            print(f"{label}: kept {len(result.examples)}/{job['turns']}"
                  f"{' - ' + result.stopped[:90] if result.stopped else ''}  ({time.time() - started:.0f}s)", flush=True)
    return kept, failed
