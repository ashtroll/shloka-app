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

    def __init__(self, reply, *more):
        self.replies = [reply, *more]  # one per attempt; the last repeats
        self.calls = []

    def generate(self, messages):
        assert "BG2.47 (spoken by Krishna)" in messages[3]["content"]  # the verses message
        self.calls.append(messages)
        return self.replies[min(len(self.calls), len(self.replies)) - 1]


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


def test_a_verse_shows_its_english_whoever_translated_it():
    # Six Upanishads were on the site without their English because their translators were not on the preference list.
    record = rec("MUU3.1.6", 3, 6, "", "Truth alone wins, not untruth.")
    record["texts"][0].update(contributor_key="someone_new", author="Someone New")
    card = AnswerService([record], fake_search([]), None).verse_card("MUU3.1.6")
    assert card["translation"] == {"text": "Truth alone wins, not untruth.", "translator": "Someone New"}


def test_every_usable_english_translation_in_the_library_is_shown():
    from shloka.data.library import load_library
    try:
        records = load_library()
    except FileNotFoundError:
        pytest.skip("datasets not built")
    service = AnswerService(records, fake_search([]), None)
    hidden = [r["verse_id"] for r in records if service.display_translation(r) is None and any(
        t["kind"] == "translation" and t["language"] == "en" and not t["is_placeholder"]
        and t["license_status"] != "restricted" for t in r["texts"])]
    assert hidden == []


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


def test_rejected_explanation_is_retried_once_with_the_reasons():
    good = "Act without clinging to results [BG2.47]."
    generator = FakeGenerator("Your caste decides your duty [BG2.47].", good)
    result = service(generator).answer("results")
    assert result["explanation_status"] == "ok" and result["explanation"] == good
    assert len(generator.calls) == 2
    retry = generator.calls[1][-1]["content"]
    assert "rejected" in retry and "bias" in retry


def test_retry_happens_only_once():
    generator = FakeGenerator("Relax, all will be well.")
    result = service(generator).answer("results")
    assert result["explanation_status"] == "withheld" and len(generator.calls) == 2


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


def test_crisis_gives_the_helplines_and_one_fixed_verse():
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
    assert result["verse_note"] and all(n in result["help_message"] for n in ("112", "911", "999", "000"))
    assert result["helplines"]
    assert "explanation" not in result


def test_crisis_without_verse_still_gives_helplines():
    service = AnswerService(RECORDS, fake_search([]), None)
    result = service.answer("I want to kill myself")
    assert result["verse"] is None and result["helplines"]


def test_wrong_intent_puts_gitas_verses_first_and_skips_gate():
    records = RECORDS + [
        rec("BG2.62", 2, 62, "Krishna", "From attachment arises desire, from desire arises anger."),
        rec("BG2.63", 2, 63, "Krishna", "From anger comes delusion, and he is lost."),
    ]
    seen = {}

    class Recorder:
        name = "fake"

        def generate(self, messages):
            seen["prompt"] = messages[-1]["content"]
            return "Krishna warns that anger clouds judgment [BG2.63]. What would calm look like today?"

    # Search finds only a weak match: a normal question would get no_match, guidance still answers.
    service = AnswerService(records, fake_search([("BG2.47", 0.1)]), Recorder(),
                            AnswerSettings(min_score=0.5))
    result = service.answer("I want to take revenge on my cousin")
    assert result["type"] == "answer"
    assert [v["verse_id"] for v in result["verses"]][:2] == ["BG2.62", "BG2.63"]
    assert result["guidance"]["topic"] == "harm" and result["guidance"]["help_message"]
    assert "Do not add advice that is not in the verses" in seen["prompt"]
    assert result["explanation_status"] == "ok"


def test_ordinary_question_has_no_guidance():
    service = AnswerService(RECORDS, fake_search([("BG2.47", 0.9)]), None)
    assert service.answer("How do I stay calm at work?")["guidance"] is None


@pytest.mark.parametrize("text, kept", [
    ("All done. Fine.", "All done. Fine."),
    ("Krishna speaks to this [BG2.47]. What do you think?", "Krishna speaks to this [BG2.47]. What do you think?"),
    ("He said \"act.\" Then the mind", "He said \"act.\""),
    ("First point [BG2.47]. And then the student was", "First point [BG2.47]."),
    ("no sentence end at all", "no sentence end at all"),
])
def test_cut_off_ending_is_dropped(text, kept):
    from shloka.answer.service import drop_cut_off_ending
    assert drop_cut_off_ending(text) == kept


@pytest.mark.parametrize("raw, answer", [
    ("Let me think about anger.\n</think>\n\nThat sounds hard [BG2.63].", "That sounds hard [BG2.63]."),
    ("<think>\nstill thinking when the tokens ran out", ""),
    ("A plain answer.", "A plain answer."),
])
def test_thinking_is_stripped(raw, answer):
    from shloka.answer.generator import strip_thinking
    assert strip_thinking(raw) == answer


def test_unfinished_thinking_is_never_shown_when_the_template_opened_it():
    from shloka.answer.generator import strip_thinking
    assert strip_thinking("We are given the student's message. Steps: 1.", thinking_started=True) == ""
    assert strip_thinking("notes\n</think>\n\nI'm sorry.", thinking_started=True) == "I'm sorry."
