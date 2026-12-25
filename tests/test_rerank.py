import pytest

from shloka.answer.service import AnswerService
from shloka.search.rerank import ModelReranker
from tests.test_answer_service import RECORDS, fake_search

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
