"""Training data: conversations are kept only when every check and the judge pass."""

import json

from shloka.answer.prompt import CHAT_SYSTEM_PROMPT, CHAT_SYSTEM_PROMPT_WITH_EXAMPLE, build_chat_messages
from shloka.answer.service import AnswerService
from shloka.training.conversations import (
    RecordingGenerator, Result, job_key, make_conversation, plan, run_jobs, saved_turn, training_prompt,
)
from shloka.training.knowledge import knowledge_examples
from shloka.training.situations import PERSONAS, SITUATIONS
from tests.test_answer_service import RECORDS, fake_search

GOOD = "That sounds hard. Krishna says your part is the work, not the fruits [BG2.47]. What is in your hands today?"


class Scripted:
    """Plays the student, the guide and the judge, telling them apart by their system prompt."""
    name = "scripted"

    def __init__(self, guide_replies, verdicts=("PASS",)):
        self.guide_replies, self.verdicts = list(guide_replies), list(verdicts)

    def generate(self, messages, max_new_tokens=None):
        system = messages[0]["content"]
        if system.startswith("You are role-playing"):
            return "Student: I failed my exam again and my father is angry."
        if system.startswith("You review replies"):
            return self.verdicts.pop(0) if len(self.verdicts) > 1 else self.verdicts[0]
        return self.guide_replies.pop(0) if len(self.guide_replies) > 1 else self.guide_replies[0]


def run(model, turns=2):
    recorder = RecordingGenerator(model)
    service = AnswerService(RECORDS, fake_search([("BG2.47", 0.8)]), recorder)
    return make_conversation(service, recorder, model, model, ("study", "failed an exam twice"), PERSONAS[0], turns)


def test_good_turns_become_examples_without_the_worked_example():
    second = "I hear you. The same verse asks you to keep acting without fixing on results [BG2.47]. What would one step look like?"
    result = run(Scripted([GOOD, second]))
    assert len(result.examples) == 2 and not result.stopped
    first = result.examples[0]["messages"]
    assert first[0]["content"] == CHAT_SYSTEM_PROMPT  # the example note and turns are gone
    assert first[1]["content"].endswith("Student: I failed my exam again and my father is angry.")
    assert first[-1] == {"role": "assistant", "content": GOOD}
    assert result.examples[0]["meta"]["cited"] == ["BG2.47"]


def test_a_withheld_turn_ends_the_conversation():
    invented = 'Krishna says "failure is a gift from the gods" [BG2.47].'
    result = run(Scripted([invented]))
    assert result.examples == [] and result.stopped.startswith("withheld")


def test_the_judge_can_reject_a_reply_that_passed_the_checks():
    result = run(Scripted([GOOD], verdicts=["FAIL: 2 lectures the student"]))
    assert result.examples == [] and result.stopped == "judge: FAIL: 2 lectures the student"


def test_training_prompt_leaves_other_prompts_alone():
    messages = [{"role": "system", "content": "other"}, {"role": "user", "content": "hi"}]
    assert training_prompt(messages) == messages
    asked = [{"role": "user", "content": "I failed."}]
    assert training_prompt(build_chat_messages(asked, [])) == build_chat_messages(asked, [], with_example=False)
    assert CHAT_SYSTEM_PROMPT_WITH_EXAMPLE.startswith(CHAT_SYSTEM_PROMPT)


def test_plan_covers_every_situation_with_different_personas():
    jobs = plan(list(SITUATIONS), personas_per_situation=2)
    assert len(jobs) == 2 * len(SITUATIONS)
    first_two = jobs[:2]
    assert first_two[0]["situation"] == first_two[1]["situation"]
    assert first_two[0]["persona"] != first_two[1]["persona"]


def test_knowledge_examples_quote_the_translation_and_name_the_speaker():
    examples = knowledge_examples(RECORDS, ("adi", "siva", "gambir", "san", "purohit"), {})
    assert examples
    for e in examples:
        answer = e["messages"][-1]["content"]
        assert f"[{e['meta']['verse_id']}]" in answer and "Krishna is speaking" in answer


def test_a_saved_turn_can_be_judged_again():
    verses = [{"verse_id": "BG2.47", "speaker": "Krishna", "translation": "To work alone: you have the right."},
              {"verse_id": "BG9.32", "speaker": "Krishna", "translation": "By taking refuge in Me..."}]
    history = [{"role": "user", "content": "I failed."}, {"role": "guide", "content": "That hurts."},
               {"role": "user", "content": "Why try?\n\nReally."}]
    example = {"messages": build_chat_messages(history, verses, "a note", with_example=False)
               + [{"role": "assistant", "content": "Because."}]}
    got_history, reply, got_verses = saved_turn(example)
    assert got_history == history and reply == "Because."
    assert [(v["verse_id"], v["translation"]["text"]) for v in got_verses] == [
        ("BG2.47 (spoken by Krishna)", "To work alone: you have the right."),
        ("BG9.32 (spoken by Krishna)", "By taking refuge in Me...")]


def test_every_review_must_pass():
    result = run(Scripted([GOOD], verdicts=["PASS", "FAIL: 10 applies a verse about the demoniac to the father", "PASS"]))
    assert result.examples == [] and "demoniac" in result.stopped


def test_one_failed_conversation_does_not_lose_the_others(tmp_path):
    jobs = plan(list(SITUATIONS), personas_per_situation=1)[:12]
    out, log_path = tmp_path / "conversations.jsonl", tmp_path / "runs.jsonl"

    def converse(job):
        if job is jobs[0]:  # the first to finish: everything after it used to be thrown away
            raise TimeoutError("timed out")
        return Result(examples=[{"messages": [], "meta": {"job": job_key(job)}}])

    assert run_jobs(jobs, converse, out, log_path, workers=4) == (11, 1)
    assert len(out.read_text(encoding="utf-8").splitlines()) == 11
    logged = {json.loads(line)["job"] for line in log_path.read_text(encoding="utf-8").splitlines()}
    assert logged == {job_key(j) for j in jobs[1:]}  # the failed one is not marked done, so a rerun retries it


def test_the_model_server_timeout_can_be_raised(monkeypatch):
    from shloka.answer.generator import generator_from_env
    monkeypatch.setenv("SHLOKA_LLM_URL", "http://127.0.0.1:8001")
    monkeypatch.setenv("SHLOKA_MODEL", "m")
    monkeypatch.delenv("SHLOKA_LLM_TIMEOUT", raising=False)
    assert generator_from_env("openai")._timeout == 300
    monkeypatch.setenv("SHLOKA_LLM_TIMEOUT", "1800")
    assert generator_from_env("openai")._timeout == 1800
