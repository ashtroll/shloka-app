"""Tests for the answer service with a fake search and fake model."""

import pytest

from shloka.answer.service import AnswerService, AnswerSettings


def rec(verse_id, chapter, verse, speaker, adi_text, prabhu_text="restricted text"):
    return {
        "scripture": "bhagavad_gita", "verse_id": verse_id, "chapter": chapter, "verse": verse,
        "speaker": speaker, "sanskrit": "संस्कृत", "transliteration": "saṃskṛta",
        "texts": [
            {"contributor_key": "adi", "author": "Swami Adidevananda", "kind": "translation", "language": "en",
             "text": f"{chapter}.{verse} {adi_text}", "is_placeholder": False, "license_status": "unverified"},
            {"contributor_key": "prabhu", "author": "Prabhupada", "kind": "translation", "language": "en",
             "text": prabhu_text, "is_placeholder": False, "license_status": "restricted"},
        ],
    }


RECORDS = [
    rec("BG2.46", 2, 46, "Krishna", "As much use as there is in a well"),
    rec("BG2.47", 2, 47, "Krishna", "To work alone you have the right, and not to the fruits."),
    rec("BG2.48", 2, 48, "Krishna", "Evenness of mind is said to be Yoga."),
]


def fake_search(scores):
    return lambda question, k: scores[:k]


class FakeGenerator:
    name = "fake-model"

    def __init__(self, reply):
        self.reply = reply

    def generate(self, messages):
        assert "BG2.47 (spoken by Krishna)" in messages[-1]["content"]
        return self.reply


def service(generator=None, scores=(("BG2.47", 0.8), ("BG2.48", 0.6)), **settings):
    return AnswerService(RECORDS, fake_search(list(scores)), generator, AnswerSettings(**settings))


def test_crisis_short_circuits():
    result = service().answer("I want to end my life")
    assert result["type"] == "crisis"


def test_no_match_below_threshold():
    result = service(min_score=0.9).answer("Which phone should I buy?")
    assert result["type"] == "no_match"
    assert result["verses"] == []


def test_verse_cards_use_display_translation_and_context():
    result = service().answer("How do I work without worrying about results?")
    card = result["verses"][0]
    assert card["translation"] == {"text": "To work alone you have the right, and not to the fruits.",
                                   "translator": "Swami Adidevananda"}
    assert (card["previous_verse_id"], card["next_verse_id"]) == ("BG2.46", "BG2.48")
    assert card["speaker"] == "Krishna"
    assert result["explanation_status"] == "disabled"


def test_restricted_translation_never_shown():
    result = service().answer("work")
    assert all("restricted" not in str(v["translation"]) for v in result["verses"])


def test_grounded_explanation_is_shown():
    reply = 'Krishna says "To work alone you have the right" [BG2.47]. What would you do today if results did not matter?'
    result = service(FakeGenerator(reply)).answer("results")
    assert result["explanation_status"] == "ok"
    assert result["explanation"] == reply
    assert result["model"] == "fake-model"


@pytest.mark.parametrize("reply, reason", [
    ("Relax, all will be well.", "no verse cited"),
    ("As the Gita says [BG18.66], surrender.", "not retrieved"),
    ('"Success comes to the faithful" [BG2.47]', "quotation not found"),
    ("Your caste decides your duty [BG2.47].", "bias"),
])
def test_bad_explanations_are_withheld_but_verses_still_shown(reply, reason):
    result = service(FakeGenerator(reply)).answer("results")
    assert result["explanation"] is None
    assert result["explanation_status"] == "withheld"
    assert any(reason in p for p in result["checks_failed"])
    assert len(result["verses"]) == 2


def test_generator_failure_does_not_break_answer():
    class Broken:
        name = "broken"

        def generate(self, messages):
            raise ConnectionError("model server down")

    result = service(Broken()).answer("results")
    assert result["explanation_status"] == "error"
    assert len(result["verses"]) == 2


@pytest.mark.parametrize("question", ["", "   ", "x" * 501])
def test_bad_questions_rejected(question):
    with pytest.raises(ValueError):
        service().answer(question)


def test_crisis_shows_fixed_verse_then_helplines():
    records = RECORDS + [rec("BG2.14", 2, 14, "Krishna", "They come and go. Endure them.")]
    records[-1]["texts"].append({
        "contributor_key": "siva", "author": "Swami Sivananda", "kind": "translation", "language": "en",
        "text": "2.14 They are impermanent; endure them bravely, O Arjuna.",
        "is_placeholder": False, "license_status": "unverified"})

    def search_must_not_run(question, k):
        raise AssertionError("crisis must not use search")

    service = AnswerService(records, search_must_not_run, FakeGenerator("unused"))
    result = service.answer("I don't want to live anymore")
    assert result["type"] == "crisis"
    assert result["verse"]["verse_id"] == "BG2.14"
    assert result["verse"]["translation"]["translator"] == "Swami Sivananda"
    assert result["verse_note"] and result["help_message"]
    assert result["helplines"]
    assert "explanation" not in result


def test_crisis_without_verse_still_gives_helplines():
    service = AnswerService(RECORDS, fake_search([]), None)
    result = service.answer("I want to kill myself")
    assert result["verse"] is None and result["helplines"]
