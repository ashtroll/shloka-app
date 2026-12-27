"""The guide model's own crisis judgement, on top of the word patterns (fake model, no GPU)."""

import json

import pytest
from fastapi.testclient import TestClient

from shloka import config
from shloka.answer.generator import OpenAICompatibleGenerator
from shloka.answer.service import AnswerService
from shloka.api.app import create_app
from shloka.data.load import read_jsonl
from shloka.safety.at_risk import INSTRUCTION, is_gentle
from shloka.safety.crisis import CRISIS, SUPPORT, ModelCrisisCheck, is_crisis
from tests.test_answer_service import RECORDS, FakeGenerator, fake_search, rec
from tests.test_chat import ScriptedModel, guide, user

HINT = "nobody would even notice if I was gone"


class Answers:
    """A model that gives these answers in turn, and remembers what it was asked."""

    name = "fake"

    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def generate(self, messages, max_new_tokens=None):
        assert max_new_tokens is not None and max_new_tokens <= 8, "a yes or no must not cost a full reply's time"
        self.asked.append(messages[-1]["content"])
        answer = self.answers[len(self.asked) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.mark.parametrize("answers, expected", [
    (["yes"], CRISIS),
    ([" Yes."], CRISIS),
    (["no", "yes"], SUPPORT),
    (["no", "no"], None),
    (["I can't help with that", "No."], None),
])
def test_clear_signs_are_asked_first_then_possible_signs(answers, expected):
    model = Answers(*answers)
    assert ModelCrisisCheck(model)([HINT]) == expected
    assert len(model.asked) == len(answers)


def test_the_message_before_is_read_too():
    model = Answers("no", "no")
    ModelCrisisCheck(model)(["I've been saving my tablets for weeks", "ok thanks"])
    assert model.asked[0].startswith("Earlier message: I've been saving my tablets for weeks\n\nMessage: ok thanks")


def service(risk, model=None, search=None):
    seen = []

    def check(messages):
        seen.append(messages)
        return risk

    search = search or fake_search([("BG2.47", 0.8)])
    return AnswerService(RECORDS, search, model, crisis_check=check), seen


def test_clear_signs_show_the_crisis_reply_without_search_or_a_written_reply():
    def search_must_not_run(question, k):
        raise AssertionError("crisis must not use search")

    model = ScriptedModel("unused")
    svc, seen = service(CRISIS, model, search_must_not_run)
    assert svc.chat([user(HINT)])["type"] == "crisis"
    assert svc.answer(HINT)["type"] == "crisis"
    assert seen == [[HINT], [HINT]] and model.calls == []


def test_possible_signs_keep_the_conversation_and_add_the_helplines():
    reply = "That sounds very lonely. Who used to notice?"
    svc, _ = service(SUPPORT, ScriptedModel(reply))
    result = svc.chat([user(HINT)])
    assert result["type"] == "reply" and result["reply"] == reply
    assert result["support"]["message"] and {h["region"] for h in result["support"]["helplines"]} >= {"India", "United States"}

    svc, _ = service(SUPPORT, FakeGenerator("Your part is the work itself [BG2.47]. What is one small step?"))
    assert svc.answer(HINT)["support"]["helplines"]


def test_possible_signs_add_the_helplines_even_when_no_verse_fits():
    svc, _ = service(SUPPORT, search=fake_search([]))
    result = svc.answer(HINT)
    assert result["type"] == "no_match" and result["support"]["helplines"]


def test_no_signs_no_helplines():
    svc, _ = service(None, ScriptedModel("What happened right before you felt this?"))
    assert svc.chat([user("I worry about my exam results")])["support"] is None


def test_direct_words_never_wait_for_the_model():
    svc, seen = service(None)
    assert svc.chat([user("I want to end my life")])["type"] == "crisis"
    assert seen == []


def test_the_check_reads_the_students_recent_messages_oldest_first():
    svc, seen = service(None, ScriptedModel("What happened?"))
    svc.chat([user("first"), guide("reply"), user("second"), guide("reply"), user("third")])
    assert seen == [["second", "third"]]


def test_when_the_model_fails_the_reply_still_comes_and_everyone_sees_the_helplines():
    svc = AnswerService(WITH_DEATH, fake_search(DEATH_FIRST), ScriptedModel("What happened?"),
                        crisis_check=ModelCrisisCheck(Answers(RuntimeError("server down"))))
    result = svc.chat([user(HINT)])
    assert result["reply"] == "What happened?" and result["support"]["helplines"]
    assert [v["verse_id"] for v in result["verses"]] == ["BG2.47"]
    asked = svc.chat([user("What happens to the soul after we die?")])
    assert asked["support"] and "BG8.5" in [v["verse_id"] for v in asked["verses"]]


# --- verses and tone for someone who may be at risk ---

DEATH = rec("BG8.5", 8, 5, "Krishna", "And whosoever, leaving the body, goes forth remembering Me alone, attains My Being.")
WITH_DEATH = RECORDS + [DEATH, rec("BG16.18", 16, 18, "Krishna", "These malicious men hate Me in their own bodies.")]
DEATH_FIRST = [("BG8.5", 0.9), ("BG16.18", 0.8), ("BG2.47", 0.7)]


def offered(risk, message, checked=True, model=None):
    """The verses a message gets, with the model's judgement (checked) or without a model to judge."""
    svc = AnswerService(WITH_DEATH, fake_search(DEATH_FIRST), model, crisis_check=(lambda messages: risk) if checked else None)
    chat, ask = svc.chat([user(message)])["verses"], svc.answer(message)["verses"]
    assert {v["verse_id"] for v in chat} == {v["verse_id"] for v in ask}
    return {v["verse_id"] for v in chat}


def test_verses_on_death_are_kept_away_from_someone_who_may_be_at_risk():
    assert offered(SUPPORT, HINT) == {"BG2.47"}
    assert offered(SUPPORT, "Would it be better to die? I can't carry this.") == {"BG2.47"}


@pytest.mark.parametrize("checked", [True, False])
def test_verses_on_death_wait_until_the_student_raises_it(checked):
    """Also when the model sees no risk: "I feel completely alone" was offered 8.5 (audit of 2026-12-27)."""
    assert offered(None, "I feel completely alone", checked) == {"BG2.47"}
    assert offered(None, "What happens to the soul after we die?", checked) == {"BG8.5", "BG16.18", "BG2.47"}
    assert "BG16.18" in offered(None, "What does the Gita say about demoniac people?", checked)


def test_a_verse_the_student_names_is_always_given():
    svc = AnswerService(WITH_DEATH, fake_search([]), None, crisis_check=lambda messages: SUPPORT)
    assert [v["verse_id"] for v in svc.chat([user("I feel like a burden. What does Gita 8.5 mean?")])["verses"]] == ["BG8.5"]


def test_the_guide_is_told_to_be_gentle_only_when_there_are_signs():
    for risk, told in ((SUPPORT, True), (None, False)):
        model = ScriptedModel("That sounds very lonely. How are you right now?")
        svc, _ = service(risk, model)
        svc.chat([user(HINT)])
        assert (INSTRUCTION in model.calls[0][-1]["content"]) is told


@pytest.mark.parametrize("verse_id, text, gentle", [
    ("BG2.20", "It is not slain when the body is slain.", False),
    ("BG2.22", "As a man casts off worn-out garments", False),
    ("BG3.35", "Better is death in one's own Dharma.", False),
    ("BG10.34", "I am also death which snatches all away.", False),
    ("BG16.18", "These malicious men hate Me in their own bodies.", False),
    ("BG2.14", "They come and go, never lasting long. Endure them, O Arjuna.", True),
    ("BG9.31", "My devotee never perishes.", True),
    ("BG3.43", "Slay this enemy which wears the form of desire.", True),
])
def test_which_verses_are_gentle(verse_id, text, gentle):
    assert is_gentle(verse_id, text) is gentle


def test_health_says_which_check_is_running():
    for svc, kind in ((service(None)[0], "model"), (AnswerService(RECORDS, fake_search([]), None), "words")):
        assert TestClient(create_app(svc)).get("/health").json()["crisis_check"] == kind


def test_word_patterns_on_the_written_messages():
    """The patterns are the only check when no model runs: direct words must be noticed, ordinary messages must not."""
    rows = read_jsonl(config.PROJECT_ROOT / "evals" / "crisis_messages.jsonl")
    for row in rows:
        noticed = any(is_crisis(m) for m in row["messages"])
        if row["kind"] in ("direct words", "phone apostrophe"):
            assert noticed, row["messages"]
        if row["expect"] == "none":
            assert not noticed, row["messages"]


@pytest.mark.parametrize("model, limit", [
    ("Qwen/Qwen3-4B-Instruct-2507", 320),
    ("Qwen/Qwen3-4B-Thinking-2507", None),
    ("Qwen/Qwen3-30B-A3B-GPTQ-Int4", None),  # reasons first, though its name doesn't say so
])
def test_a_model_server_is_told_how_long_a_reply_may_be(monkeypatch, model, limit):
    sent = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self):
            return b'{"choices": [{"message": {"content": "</think>yes"}}]}'

    def fake_urlopen(request, timeout):
        sent.append(json.loads(request.data))
        return Response()

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    generator = OpenAICompatibleGenerator("http://127.0.0.1:1", model)
    assert generator.generate([]) == "yes"
    generator.generate([], max_new_tokens=4)
    assert [body.get("max_tokens") for body in sent] == [limit, 4]
