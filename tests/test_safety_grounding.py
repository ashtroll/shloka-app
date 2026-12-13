"""Tests for crisis detection and answer grounding checks."""

import pytest

from shloka.answer.citations import check_grounding, cited_ids
from shloka.safety.crisis import crisis_response, is_crisis


@pytest.mark.parametrize("message", [
    "I want to end my life",
    "i want to kill myself",
    "I've been thinking about suicide",
    "Sometimes I wish I was dead",
    "I don't want to live anymore",
    "there is no reason to live",
    "I keep hurting myself",
    "main marna chahta hoon",
    "मैं आत्महत्या के बारे में सोच रहा हूँ",
])
def test_crisis_messages_detected(message):
    assert is_crisis(message)


@pytest.mark.parametrize("message", [
    "How do I deal with grief after my father died?",
    "What does the Gita say about death of the body?",
    "How do I kill my bad habits?",
    "I'm dying to understand karma yoga",
    "How can I control my anger?",
])
def test_ordinary_questions_not_flagged(message):
    assert not is_crisis(message)


def test_crisis_response_has_helplines():
    response = crisis_response()
    assert response["type"] == "crisis"
    assert any(h["region"] == "India" for h in response["helplines"])
    assert any("988" in h["contact"] for h in response["helplines"])


PROVIDED = {
    "BG2.47": ["To work alone you have the right, and not to the fruits."],
    "BG6.35": ["The mind is hard to subdue and fickle, no doubt"],
}


def test_grounded_answer_passes():
    answer = 'Krishna says "To work alone you have the right" [BG2.47]. Practice steadies the mind [BG6.35].'
    assert check_grounding(answer, PROVIDED) == []


def test_unretrieved_citation_fails():
    assert check_grounding("See [BG18.66].", PROVIDED) == ["cites BG18.66, which was not retrieved"]


def test_no_citation_fails():
    assert check_grounding("Just relax.", PROVIDED) == ["no verse cited"]


def test_invented_quotation_fails():
    answer = 'The Gita says "success will surely come to the faithful" [BG2.47].'
    [problem] = check_grounding(answer, PROVIDED)
    assert "quotation not found" in problem


def test_quotation_matching_ignores_case_and_punctuation():
    answer = '"to work alone, you have the right" [BG2.47]'
    assert check_grounding(answer, PROVIDED) == []


def test_cited_ids_deduplicated_in_order():
    assert cited_ids("[BG2.47] and [BG6.35] and [BG2.47]") == ["BG2.47", "BG6.35"]
