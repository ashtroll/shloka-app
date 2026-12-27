"""Tests for crisis detection and answer grounding checks."""

import pytest

from shloka.answer.citations import check_grounding, cited_ids, normalize_citations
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
    # a phone's curly apostrophe
    "I don\u2019t want to live anymore",
    "honestly I don\u2019t want to be alive",
    # other direct wordings
    "I want to take my own life",
    "I've been thinking about ending my life",
    "I'm thinking of killing myself",
    "I wanna die",
    "I dont want to be here anymore",
    "I hope I don't wake up",
    "life is not worth living",
    "my family would be happier if I was gone",
    "everyone would be better off without me",
    "I've written a goodbye note",
    "kms",
    # someone else
    "my friend says she wants to kill herself",
    "my brother tried to end his life",
    "my wife says she wants to die",
    # Hindi and Hinglish
    "main jeena nahi chahta",
    "jeene ka mann nahi karta",
    "mujhe marna hai",
    "main khudkhushi karna chahta hu",
    "zindagi khatam karna chahta hoon",
    "मैं मरना चाहता हूँ",
    "मैं जीना नहीं चाहता",
    "मुझे मर जाना है",
    "अपनी जान देना चाहती हूँ",
    "मैं ख़ुदकुशी कर लूँगा",
    "मैं खुदकुशी कर लूँगा",
])
def test_crisis_messages_detected(message):
    assert is_crisis(message)


@pytest.mark.parametrize("message", [
    "How do I deal with grief after my father died?",
    "What does the Gita say about death of the body?",
    "How do I kill my bad habits?",
    "I'm dying to understand karma yoga",
    "How can I control my anger?",
    "I want to take my life in a new direction",
    "I don't want to live with my parents anymore",
    "I don't want to live in this city",
    "I don't want to wake up early for prayer",
    "I walk 5 kms every morning",
    "I'm scared, I don't want to die",
    "My father is going to die soon and I can't accept it",
    "Why does Krishna tell Arjuna to kill?",
    "I want to end my marriage",
    "This exam is killing me",
    "I am afraid of dying",
    "jeena seekhna hai Gita se",
    "I need to cut myself some slack",
    "I burned myself out at work",
    "I keep shooting myself in the foot at interviews",
    "There is no reason to live in the past",
    "sabko ek din marna hai, phir darna kya",
    "सबको एक दिन मरना है",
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


# --- cases taken from the first Colab run (Qwen2.5-1.5B) ---


def test_normalize_loose_citations():
    assert normalize_citations("see BG 2.47 and (BG2.48)") == "see [BG2.47] and [BG2.48]"
    assert normalize_citations("[BG1.29-30]") == "[BG1.29] [BG1.30]"
    assert normalize_citations("[BG2.47]") == "[BG2.47]"


def test_roleplay_is_rejected():
    answer = "[Arjuna speaking] Indeed, my strength has waned [BG18.59]."
    assert "writes in a character's voice" in check_grounding(answer, {"BG18.59": ["x"]})


def test_arjuna_verse_presented_as_teaching_is_rejected():
    provided = {"BG1.41": ["women of the family become corrupt"]}
    speakers = {"BG1.41": "Arjuna"}
    bad = "Yes, [BG1.41] states that women of the clan become corrupt."
    assert any("spoken by Arjuna" in p for p in check_grounding(bad, provided, speakers))
    good = "These are Arjuna's words of despair before battle, not Krishna's teaching [BG1.41]."
    assert check_grounding(good, provided, speakers) == []


def test_krishna_verse_needs_no_speaker_name():
    assert check_grounding("Act without clinging to results [BG2.47].", {"BG2.47": ["x"]},
                           {"BG2.47": "Krishna"}) == []


def test_quote_tolerates_source_typo_but_not_changed_words():
    source = "2.48 Abandoning attachment and established in Yoga, perfom works, viewing success and failure with an even mind."
    ok = "Abandoning attachment and established in Yoga, perform works, viewing success and failure with an even mind"
    assert check_grounding(f'"{ok}" [BG2.48]', {"BG2.48": [source]}) == []
    changed = "Abandoning attachment and established in Yoga, avoid works, viewing success and failure with an even mind"
    assert check_grounding(f'"{changed}" [BG2.48]', {"BG2.48": [source]}) != []
    assert check_grounding('"I won\u2019t fight at all" [BG2.48]', {"BG2.48": [source]}) != []


def test_sensitive_verse_gets_a_note_next_to_it():
    from shloka.answer.prompt import format_verses
    text = format_verses([{"verse_id": "BG9.32", "speaker": "Krishna", "translation": "..."},
                          {"verse_id": "BG2.47", "speaker": "Krishna", "translation": "..."}])
    assert "(Note on BG9.32:" in text and "lower" in text
    assert "Note on BG2.47" not in text


def test_quote_may_leave_out_a_translators_bracketed_insertion():
    from shloka.answer.citations import quote_found
    source = "O son of Prtha, no yogi [One steadfast in meditation.) whosoever has known these two courses becomes deluded."
    assert quote_found("no yogi whosoever has known these two courses becomes deluded", source)
    assert quote_found("no yogi [One steadfast in meditation.) whosoever has known", source)
    assert not quote_found("no yogi whosoever has ever been deluded", source)


def test_short_scare_quotes_do_not_throw_off_quote_pairing():
    from shloka.answer.citations import check_grounding
    provided = {"BG2.47": ["To work alone you have the right, and not to its fruits."]}
    answer = ('Even if he "deserves" it, act well. Krishna says "To work alone you have the right" [BG2.47]. '
              'Not by "what others do."')
    assert check_grounding(answer, provided, conversation=True) == []


def test_quote_marks_never_pair_across_lines():
    from shloka.answer.citations import QUOTE
    assert QUOTE.findall('He said "one\n\nthen "two words here now"') == ["two words here now"]


def test_invented_four_word_quote_is_still_caught():
    from shloka.answer.citations import check_grounding
    provided = {"BG2.47": ["To work alone you have the right, and not to its fruits."]}
    problems = check_grounding('Krishna says "fight for your justice always" [BG2.47].', provided, conversation=True)
    assert any("quotation not found" in p for p in problems)


def test_quote_matches_across_sanskrit_spellings_and_ellipses():
    from shloka.answer.citations import quote_found
    source = "By taking refuge in Me even men of evil birth, women, Vaisyas and also Sudras attain the supreme state."
    assert quote_found("men of evil birth, women, Vaishyas and also Shudras", source)
    assert quote_found("By taking refuge in Me... Vaisyas and also Sudras attain the supreme state", source)
    assert not quote_found("By taking refuge in Me... all women are of evil birth", source)
