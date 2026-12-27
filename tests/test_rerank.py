import pytest

from shloka.answer.prompt import NO_VERSES_NOTE
from shloka.answer.service import AnswerService
from shloka.search.rerank import ModelFitCheck, ModelReranker
from tests.test_answer_service import RECORDS, fake_search
from tests.test_chat import ScriptedModel, user

VERSES = [{"verse_id": f"BG1.{n}", "speaker": "Krishna", "translation": f"Teaching {n}."} for n in range(1, 8)]


class Says:
    name = "fake"

    def __init__(self, answer):
        self.answer, self.calls = answer, []

    def generate(self, messages, max_new_tokens=None):
        self.calls.append(messages)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


@pytest.mark.parametrize("answer,expected", [
    ("5, 2, 7", ["BG1.5", "BG1.2", "BG1.7"]),
    ("5, 2, 7\n\n**Explanation:** the person is 3", ["BG1.5", "BG1.2", "BG1.7"]),
    ("5, 5, 99", ["BG1.5", "BG1.1", "BG1.2"]),                      # repeats and unknown numbers: filled in search order
    ("The person is 7 and feels behind", ["BG1.1", "BG1.2", "BG1.3"]),  # not a choice: search order stands
    ("7 years is a long time", ["BG1.1", "BG1.2", "BG1.3"]),
    ("", ["BG1.1", "BG1.2", "BG1.3"]),
    (RuntimeError("server down"), ["BG1.1", "BG1.2", "BG1.3"]),
])
def test_the_models_choice_is_used_only_when_it_is_a_list_of_numbers(answer, expected):
    assert ModelReranker(Says(answer))("I feel behind", VERSES, 3) == expected


def test_the_service_offers_only_verses_that_clear_the_gate():
    ids = [r["verse_id"] for r in RECORDS]
    seen = []

    def last_first(message, verses, k):
        seen.append([v["verse_id"] for v in verses])
        return [v["verse_id"] for v in reversed(verses)][:k]

    scores = [(ids[0], 0.9), (ids[1], 0.8), (ids[2], 0.1)]
    service = AnswerService(RECORDS, fake_search(scores), reranker=last_first)
    assert service._best_hits("q", 1) == [(ids[1], 0.8)]
    assert seen == [[ids[0], ids[1]]]


class SaysInTurn(Says):
    """One answer per call."""

    def generate(self, messages, max_new_tokens=None):
        self.calls.append(messages)
        return self.answer[len(self.calls) - 1]


def test_only_verses_the_guide_would_use_are_kept():
    model = SaysInTurn(["Yes", "no.", "Yes, because it helps"])
    assert ModelFitCheck(model)("I feel behind", VERSES[:3]) == ["BG1.1", "BG1.3"]
    question = model.calls[1][-1]["content"]
    assert "I feel behind" in question and "Teaching 2." in question and "Teaching 1." not in question


def test_a_verse_stays_when_the_model_is_down_or_does_not_answer():
    assert ModelFitCheck(Says(RuntimeError("server down")))("q", VERSES[:2]) == ["BG1.1", "BG1.2"]
    assert ModelFitCheck(Says(""))("q", VERSES[:2]) == ["BG1.1", "BG1.2"]


BOTH_FOUND = fake_search([("BG2.47", 0.9), ("BG2.48", 0.8)])
STUCK = "I feel stuck at work and nothing I do matters"


def test_in_a_conversation_a_verse_that_does_not_fit_never_reaches_the_guide():
    asked = []

    def only_the_second(message, verses):
        asked.append((message, [v["verse_id"] for v in verses]))
        return ["BG2.48"]

    model = ScriptedModel("That sounds hard. What happened right before you felt this?")
    service = AnswerService(RECORDS, BOTH_FOUND, model, fit_check=only_the_second)
    assert [v["verse_id"] for v in service.chat([user(STUCK)])["verses"]] == ["BG2.48"]
    assert asked == [(STUCK, ["BG2.47", "BG2.48"])]
    assert "BG2.48" in model.calls[0][-1]["content"] and "BG2.47" not in model.calls[0][-1]["content"]


def test_without_a_fitting_verse_the_guide_talks_without_one():
    model = ScriptedModel("That sounds hard. What happened right before you felt this?")
    service = AnswerService(RECORDS, BOTH_FOUND, model, fit_check=lambda message, verses: [])
    result = service.chat([user(STUCK)])
    assert result["reply_status"] == "ok" and result["verses"] == []
    assert NO_VERSES_NOTE in model.calls[0][-1]["content"]
    named = service.chat([user("What does Gita 2.47 mean for my job?")])
    assert [v["verse_id"] for v in named["verses"]] == ["BG2.47"], "a verse the student names is always given"
