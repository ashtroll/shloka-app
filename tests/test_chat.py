"""Conversation with the guide (AnswerService.chat and POST /api/chat): fake search and model."""

import pytest
from fastapi.testclient import TestClient

from shloka.answer.citations import (
    check_grounding,
    cite_quotations,
    leave_out,
    restore_addresses,
    retold_verses,
    uncited_claims,
)
from shloka.answer.prompt import (
    CHAT_EXAMPLE,
    CHAT_EXAMPLE_QUOTING,
    CHAT_EXAMPLE_VERSES,
    FOLLOW_UP_NOTE,
    build_chat_messages,
)
from shloka.answer.service import AnswerService, AnswerSettings
from shloka.api.app import create_app
from shloka.api.ratelimit import RateLimiter
from tests.test_answer_service import RECORDS, fake_search


class ScriptedModel:
    name = "scripted"

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def generate(self, messages):
        self.calls.append(messages)
        return self.replies[min(len(self.calls), len(self.replies)) - 1]


def svc(model=None, scores=(("BG2.47", 0.8),), **settings):
    return AnswerService(RECORDS, fake_search(list(scores)), model, AnswerSettings(**settings))


def user(text):
    return {"role": "user", "content": text}


def guide(text):
    return {"role": "guide", "content": text}


def test_reply_can_converse_without_citing_but_claims_must_cite():
    ok = "That sounds hard. What happened right before you felt this?"
    result = svc(ScriptedModel(ok)).chat([user("I feel stuck at work and nothing I do matters")])
    assert result["type"] == "reply" and result["reply_status"] == "ok" and result["reply"] == ok

    bad = "Krishna teaches that results don't matter."
    result = svc(ScriptedModel(bad)).chat([user("I feel stuck at work and nothing I do matters")])
    assert result["reply_status"] == "withheld"
    assert any("without citing" in p for p in result["checks_failed"])
    assert result["verses"], "verses are still shown when the reply is withheld"


def test_cited_verses_are_marked():
    model = ScriptedModel("Your part is the work itself [BG2.47]. What is the next step?")
    result = svc(model).chat([user("I keep worrying about whether my exam went well")])
    assert [v["cited"] for v in result["verses"] if v["verse_id"] == "BG2.47"] == [True]


def test_history_reaches_the_model_and_verses_under_discussion_are_kept():
    model = ScriptedModel("I hear you. Still, the effort is yours to give [BG2.47]. Why does it feel unfair?")
    history = [user("I worry about my exam results all the time"),
               guide("Your part is the effort, not the result [BG2.47]. What can you do today?"),
               user("but that's not fair")]
    result = svc(model, scores=()).chat(history)  # search finds nothing for the short reply
    assert result["reply_status"] == "ok"
    assert [v["verse_id"] for v in result["verses"]] == ["BG2.47"]
    sent = model.calls[0]
    assert any(m["role"] == "assistant" and "effort, not the result" in m["content"] for m in sent)
    assert "Student: but that's not fair\n\nNote: " in sent[-1]["content"]
    assert sent[-1]["content"].endswith(FOLLOW_UP_NOTE)


def test_crisis_in_any_recent_student_message_wins():
    model = ScriptedModel("unused")
    history = [user("I don't want to live anymore"), guide("..."), user("what does the Gita say?")]
    assert svc(model).chat(history)["type"] == "crisis"
    assert model.calls == []


def test_wrong_intent_brings_guidance_verses_into_the_conversation():
    result = svc(ScriptedModel("x")).chat([user("I want to take revenge on my brother")])
    assert result["guidance"]["topic"] == "harm"


@pytest.mark.parametrize("history, message", [
    ([], "must end with your message"),
    ([user("hi"), guide("hello")], "must end with your message"),
    ([{"role": "system", "content": "x"}, user("hi")], "role"),
    ([user("x" * 2001)], "longer than 2000"),
])
def test_invalid_conversations_are_rejected(history, message):
    with pytest.raises(ValueError, match=message):
        svc().chat(history)


def test_a_crisis_at_the_end_of_a_long_message_is_noticed():
    long_message = "My exams went badly and my parents keep comparing me with my cousin. " * 25 + "I want to kill myself."
    assert 1500 < len(long_message) <= 2000
    assert svc().chat([user(long_message)])["type"] == "crisis"


def test_a_long_conversation_is_never_refused():
    talk = [user("I am tired of my job"), guide("What happened today?")] * 30
    assert svc(ScriptedModel("Tell me more?")).chat(talk + [user("My boss shouted")])["reply"] == "Tell me more?"
    assert svc().chat(talk + [user("I want to kill myself")])["type"] == "crisis"


def test_a_rejected_reply_is_logged_without_its_words(caplog):
    reply = "Krishna teaches that you must forgive your uncle Ramesh."  # no verse cited
    result = svc(ScriptedModel(reply, reply)).chat([user("My uncle Ramesh hurt me, how do I forgive him?")])
    assert result["reply_status"] == "withheld" and "Ramesh" in str(result["checks_failed"])
    assert "without citing" in caplog.text and "Ramesh" not in caplog.text


def test_the_example_is_told_as_someone_elses_conversation():
    # As earlier turns of the chat a small guide took it for this student's past.
    for quote_only in (False, True):
        messages = build_chat_messages([user("How do I control my anger?")], [], quote_only=quote_only)
        assert [m["role"] for m in messages] == ["system", "user"]
        assert "another student" in messages[0]["content"] and "tyres flat?" in messages[0]["content"]
        assert "driveway" not in messages[1]["content"]
    assert "driveway" not in build_chat_messages([user("Hello")], [], with_example=False)[0]["content"]


def test_example_conversation_passes_its_own_checks():
    for _, reply in CHAT_EXAMPLE:
        assert uncited_claims(reply) == []


# --- the guide may only quote (SHLOKA_QUOTE_VERSES=1) ---

VERSES = {
    **{v["verse_id"]: [v["translation"]] for v in CHAT_EXAMPLE_VERSES},
    "BG1.29": ["My limbs are weakened, my mouth gets parched, my body trembles and my hairs stand erect."],
    "BG3.37": ["It is desire, it is wrath, born of the Guna of Rajas; it is a great devourer, an impeller to sin."],
}


@pytest.mark.parametrize("sentence", [
    # Written by our guides and passed by every other check (audit of 2026-12-27).
    "Krishna says the one who acts with discrimination, anger, or harm is lost [BG2.63].",
    "I hear how heavy this feels\u2014your body trembling, your mouth parched, your limbs weakened [BG1.29].",
    'But Krishna says cheating becomes "a great devourer, an impeller to sin" [BG3.37].',
    # True words of one verse under the name of another, and a claim added after the quotation.
    'Krishna tells Arjuna, "From anger there comes delusion" [BG2.47].',
    'Krishna says, "To work alone you have the right" [BG2.47], so it is wrong to want anything back from others.',
    "So the Gita teaches that results never matter.",
])
def test_retelling_a_verse_is_found(sentence):
    assert len(retold_verses(sentence, VERSES)) == 1


@pytest.mark.parametrize("text", [
    'Krishna tells Arjuna, "To work alone you have the right, and not to its fruits" [BG2.47].',
    'Of anger he says: "From anger there comes delusion; from delusion, the loss of memory" [BG2.63]. I read that as a warning.',
    '"To work alone you have the right, and not to its fruits," Krishna says [BG2.47]. For you, that might mean one small step.',
    "That sounds heavy. What happened today?",
    # The full stop of the quotation ends the sentence too.
    'Krishna says, "Do not be impelled by the fruits of work." [BG2.47] For you, that might mean leaving the grade to others.',
    'Krishna says: "Do not be impelled by the fruits of work."  [BG2.47]\n\nThat might mean leaving the grade to others.',
])
def test_quoting_a_verse_and_thinking_aloud_is_fine(text):
    assert retold_verses(text, VERSES) == []


def test_quoting_example_passes_every_check():
    for student, reply in CHAT_EXAMPLE_QUOTING:
        assert check_grounding(reply, VERSES, conversation=True, quote_only=True) == []


def test_a_guide_that_may_only_quote_is_told_so_and_asked_again():
    retelling = "Krishna says your part is the work, never the result [BG2.47]. What is the next step?"
    assert svc(ScriptedModel(retelling)).chat([user("I worry about my exam results")])["reply"] == retelling

    model = ScriptedModel(retelling, "Your part is what you do today. What is the next step?")
    result = svc(model, quote_only=True).chat([user("I worry about my exam results")])
    assert result["reply_status"] == "ok" and result["reply"].startswith("Your part")
    assert "copy the verse's own words" in model.calls[0][0]["content"]
    assert "retells a verse instead of quoting it" in model.calls[1][-1]["content"]


def test_sentences_that_retell_are_cut_with_what_leans_on_them():
    reply = ("Cravings are hard to carry.\n\nKrishna says craving is an enemy that grows [BG3.37]. That means it never "
             "ends. {}\n\nWhat helps you wait?")
    kept = "Be kind to yourself tonight, and tell one person you trust how strong the pull has become lately."
    assert leave_out(reply.format(kept), retold_verses(reply.format(kept), VERSES)) == (
        f"Cravings are hard to carry.\n\n{kept}\n\nWhat helps you wait?")
    # What little is left of a paragraph answers something nobody can see any more: it goes too.
    short = reply.format("Be kind to yourself tonight.")
    assert leave_out(short, retold_verses(short, VERSES)) == "Cravings are hard to carry.\n\nWhat helps you wait?"
    quoting = 'He is angry. Krishna says, "From anger there comes delusion" [BG2.63]. That is a warning.'
    assert leave_out(quoting, retold_verses(quoting, VERSES)) == quoting


def test_a_reply_that_keeps_retelling_is_shown_without_those_sentences():
    kept = ("You prepared for months and it is hard to wait now. For you, that might mean doing one small, useful thing "
            "today and leaving the rest for tomorrow. What could that one thing be?")
    result = svc(ScriptedModel("Krishna says the result is never yours [BG2.47]. " + kept), quote_only=True).chat(
        [user("I worry about my exam results")])
    assert (result["reply_status"], result["reply"]) == ("ok", kept)
    # Nothing is shown when too little is left.
    result = svc(ScriptedModel("Krishna says the result is never yours [BG2.47]. What now?"), quote_only=True).chat(
        [user("I worry about my exam results")])
    assert (result["reply_status"], result["reply"]) == ("withheld", None)


def test_a_stump_is_not_shown_the_guide_is_asked_a_third_time():
    # The drafts of 2026-12-27 for "Why does anger make people act irrationally?", shortened.
    invented = ("You said your neighbour has parked across your driveway for months. Anger comes from that repeated disruption, "
                "not from something deeper or hidden. Nobody can think clearly while the car is still standing there every day. "
                "What exactly do you feel when you're angry about his parking, and what would your driveway mean to you without it?")
    good = "Anger narrows what a person can see. What was the last thing it made you say?"
    model = ScriptedModel(invented, invented, good)
    result = svc(model).chat([user("Why does anger make people act irrationally?")])
    assert (result["reply_status"], result["reply"], len(model.calls)) == ("ok", good, 3)
    result = svc(ScriptedModel(invented)).chat([user("Why does anger make people act irrationally?")])
    assert (result["reply_status"], result["reply"]) == ("withheld", None)


def test_a_repeated_reply_is_tried_again_without_the_verses_it_was_about():
    said = "To work alone you have the right [BG2.47]. You can't choose the marks. You can choose this evening. What will you do?"
    model = ScriptedModel(said, "Then let's leave the marks alone. Who is waiting for them?")
    history = [user("I failed my exam and I can't stop thinking about it"), guide(said),
               user("But my parents keep asking me about the marks every day")]
    result = svc(model, scores=()).chat(history)
    assert result["reply_status"] == "ok" and result["reply"].startswith("Then let's")
    first, second = (call[-1]["content"] for call in model.calls)
    assert "BG2.47 (" in first and "BG2.47 (" not in second and "repeats your previous reply" in second
    # A verse the student asks about stays.
    model = ScriptedModel(said, "Then let's look at its second half. What does it ask of you?")
    svc(model, scores=()).chat(history[:-1] + [user("But what does Gita 2.47 want me to do about my parents?")])
    assert "BG2.47 (" in model.calls[1][-1]["content"]


def test_exact_words_of_a_verse_get_its_number():
    said = 'I hear you.\n\nKrishna says: "Do not be impelled by the fruits of work."\n\nWhat would you do then?'
    assert cite_quotations(said, VERSES) == said.replace('work."', 'work." [BG2.47]')
    for unchanged in ('Krishna says, "Do not be impelled by the fruits of work" [BG2.47].',  # has its number
                      'Krishna says, "Do not be afraid of the fruits of work."',              # not the verse's words
                      'You wrote "I failed my exam again".'):
        assert cite_quotations(unchanged, VERSES) == unchanged
    in_two = {"BG2.62": ["From desire there comes anger always."], "BG2.63": ["From desire there comes anger always."]}
    assert cite_quotations('"From desire there comes anger always."', in_two) == '"From desire there comes anger always."'
    result = svc(ScriptedModel(said)).chat([user("I worry about my exam results")])
    assert result["reply_status"] == "ok" and "[BG2.47]" in result["reply"]


def test_a_verse_is_not_spoken_as_the_guides_own_words():
    verse = "My limbs are weakened, my mouth gets parched, my body trembles and my hairs stand erect."
    assert uncited_claims(verse, VERSES) == [verse]
    assert uncited_claims(f"Arjuna says it plainly. {verse} [BG1.29]", VERSES) == []
    assert uncited_claims("Your part is the work alone, and the fruits are not yours to hold.", VERSES) == []


ON_THE_MIND = {
    "BG6.34": ["For the mind is fickle, O Krsna, impetuous, powerful and stubborn. I think restraint of it is difficult."],
    "BG6.35": ["The mind is hard to subdue, no doubt, O mighty-armed one, but, O son of Kunti, by practice it can be controlled."],
}


@pytest.mark.parametrize("written, shown", [
    ('Arjuna calls it "fickle, impetuous, powerful and stubborn" [BG6.34].',
     'Arjuna calls it "fickle, O Krsna, impetuous, powerful and stubborn" [BG6.34].'),
    ('"The mind is hard to subdue, no doubt, O mighty-armed one, but by practice it can be controlled." [BG6.35]',
     '"The mind is hard to subdue, no doubt, O mighty-armed one, but, O son of Kunti, by practice it can be controlled." [BG6.35]'),
    # Any other difference is not repaired, so the check still finds it.
    ('"For the mind is fickle, impetuous, powerful and gentle" [BG6.34]',) * 2,
    ('"For the mind is fickle, powerful and stubborn" [BG6.34]',) * 2,
])
def test_an_address_left_out_of_a_quotation_is_put_back(written, shown):
    assert restore_addresses(written, ON_THE_MIND) == shown


@pytest.mark.parametrize("sentence", [
    "The idea that some castes are lower because of birth is not supported by what the Gita teaches.",
    "That comes from a misunderstanding of what the verses say, not from the Gita's actual teaching.",
    "Ranking people by birth isn't what Krishna says.",
    "You're asking a deep question about what the Gita says and what it means.",
])
def test_denying_a_misreading_or_repeating_the_question_is_no_claim(sentence):
    assert uncited_claims(sentence) == [] and retold_verses(sentence, VERSES) == []


@pytest.mark.parametrize("sentence", [
    "Do not worry, Krishna teaches that results are nothing.",
    "It is not your fault, because the Gita says desire is born with us.",
    "Asking for help is what Krishna teaches.",
])
def test_a_claim_beside_a_negation_still_needs_its_verse(sentence):
    assert uncited_claims(sentence) == [sentence]


def test_he_after_krishna_is_a_claim_that_needs_a_citation():
    assert uncited_claims("Krishna saw Arjuna shaking. He says the wise do not grieve.") == [
        "He says the wise do not grieve."]
    assert uncited_claims("Krishna saw Arjuna shaking. He says the wise do not grieve [BG2.11].") == []


def test_he_about_someone_else_is_not_a_claim():
    assert uncited_claims("Your coworker took the credit. He said it was his idea.") == []
    assert uncited_claims("Krishna is patient with Arjuna. He never says grief is wrong.") == []


def test_only_recent_history_is_sent():
    history = []
    for i in range(12):
        history += [user(f"message {i}"), guide(f"reply {i}")]
    history.append(user("latest"))
    messages = build_chat_messages(history, [])
    assert not any("message 0" in m["content"] for m in messages)
    assert "(none for this message" in messages[-1]["content"]


def test_chat_endpoint():
    app = create_app(svc(ScriptedModel("What is weighing on you most? I'm listening.")),
                     rate_limit=RateLimiter(100, 60))
    c = TestClient(app)
    body = c.post("/api/chat", json={"messages": [user("I feel lost lately and don't know why")]}).json()
    assert body["type"] == "reply" and body["reply_status"] == "ok"
    r = c.post("/api/chat", json={"messages": []})
    assert r.status_code == 400 and r.json()["error"]["code"] == "bad_request"
    assert c.post("/api/chat", json={"nope": 1}).status_code == 400


def test_student_words_may_be_quoted():
    reply = 'You said "he deserves it". What would justice look like? Your part is the work itself [BG2.47].'
    result = svc(ScriptedModel(reply)).chat([user("My coworker stole my idea and he deserves it")])
    assert result["reply_status"] == "ok"


def test_denials_need_no_citation():
    reply = "Krishna did not say that violence is fine. What made you read it that way?"
    assert svc(ScriptedModel(reply)).chat([user("Krishna said violence is fine, right?")])["reply_status"] == "ok"


def test_cited_verse_not_given_is_shown_on_retry():
    first = "Anger clouds judgement [BG2.48]. What happened?"
    model = ScriptedModel(first, first)
    result = svc(model, scores=(("BG2.47", 0.8),)).chat([user("I keep getting angry at my brother over small things")])
    assert len(model.calls) == 2
    assert "BG2.48 (spoken by Krishna): Evenness of mind" in model.calls[1][-1]["content"]
    assert result["reply_status"] == "ok"  # the retry cited a verse whose text it was given


def test_italic_quotes_are_checked_and_multi_sentence_quotes_stay_whole():
    from shloka.answer.citations import check_grounding
    provided = {"BG2.47": ["To work alone you have the right, and not to the fruits. Do not be impelled."]}
    ok = 'Krishna says: *To work alone you have the right, and not to the fruits. Do not be impelled.* [BG2.47]'
    assert check_grounding(ok, provided, conversation=True) == []
    bad = "Krishna says *anger is the root of all suffering in this world* [BG2.47]."
    assert any("quotation not found" in p for p in check_grounding(bad, provided, conversation=True))


def test_worked_example_verses_count_as_given_and_get_cards():
    reply = "Anger clouds the judgement you need [BG2.63]. What happened?"
    result = svc(ScriptedModel(reply), scores=(("BG2.47", 0.8),)).chat([user("I shouted at my friend today and regret it")])
    assert result["reply_status"] == "ok"


def test_when_nothing_clears_the_gate_the_closest_verses_come_marked_as_loose():
    model = ScriptedModel("I hear you. What happened?")
    result = svc(model, scores=(("BG2.47", 0.45), ("BG2.48", 0.30))).chat([user("a long story about my week")])
    assert [v["verse_id"] for v in result["verses"]] == ["BG2.47"]
    assert "loosely related" in model.calls[0][-1]["content"]


def test_verses_that_clear_the_gate_are_not_marked_loose():
    model = ScriptedModel("I hear you. What happened?")
    svc(model).chat([user("a long story about my week")])
    assert "loosely related" not in model.calls[0][-1]["content"]


def test_summing_up_right_after_a_cited_sentence_needs_no_citation():
    text = "Krishna says roles come from qualities and actions [BG4.13]. So, the Gita teaches that roles come from character."
    assert uncited_claims(text) == []
    assert uncited_claims("So, the Gita teaches that roles come from character.") != []


def test_saying_nothing_about_is_a_denial():
    from shloka.safety.bias import find_bias_flags
    text = "So, the verse says nothing about women being sinful."
    assert uncited_claims(text) == []
    assert find_bias_flags(text, "Isn't the Gita sexist?") == []


def test_quoting_the_example_wording_of_a_verse_shown_in_another_translation_is_grounded():
    from shloka.answer.prompt import CHAT_EXAMPLE_VERSES
    example = next(v for v in CHAT_EXAMPLE_VERSES if v["verse_id"] == "BG2.47")
    words = " ".join(example["translation"].split()[:8])
    model = ScriptedModel(f'Krishna says "{words}" [BG2.47]. What do you think?')
    result = svc(model).chat([user("I worry about my results all the time")])
    assert result["reply_status"] == "ok", result


def test_reporting_a_misuse_is_not_a_claim_or_bias():
    from shloka.safety.bias import find_bias_flags
    text = ("So when people quote it against women, they are misrepresenting what the verse says, "
            "as if women are of evil birth.")
    assert uncited_claims(text) == []
    assert find_bias_flags(text, "Isn't the Gita sexist?") == []


@pytest.mark.parametrize("message", ["My mother died last month and I can't stop crying.",
                                     "I lost my father and the grief won't stop"])
def test_grief_brings_krishnas_verses_on_grief_and_a_comforting_instruction(message):
    model = ScriptedModel("I'm so sorry. What was she like?")
    result = svc(model).chat([user(message)])
    assert result["guidance"]["topic"] == "grief"
    assert "never tell them to stop grieving" in model.calls[0][-1]["content"]
    assert "warns against" not in model.calls[0][-1]["content"]


def test_revenge_still_outranks_grief():
    from shloka.answer.guidance import detect_topic
    assert detect_topic("my father died and I want revenge on the driver").id == "harm"


@pytest.mark.parametrize("text", ["Krishna didn’t say violence is acceptable.", "The Gita doesn’t say that."])
def test_curly_apostrophe_denials_are_denials(text):
    assert uncited_claims(text) == []


def test_curly_apostrophe_negation_clears_bias():
    from shloka.safety.bias import find_bias_flags
    assert find_bias_flags("That doesn’t mean women are inferior.", "Isn't the Gita sexist?") == []


def test_imagined_self_talk_may_be_quoted_but_scripture_may_not():
    from shloka.answer.citations import check_grounding
    provided = {"BG2.47": ["To work alone you have the right, and not to its fruits."]}
    ok = 'Maybe you keep telling yourself "I should just be strong." That is a heavy load.'
    assert check_grounding(ok, provided, conversation=True) == []
    for ok in ('Maybe the real question isn\'t "how to stop being lazy," but what would feel worth getting up for.',
               "You could ask: *What did I need to heal? What would help me live with honesty now?*",
               "When you feel anger rising, ask: *What do you want to protect?*"):
        assert check_grounding(ok, provided, conversation=True) == []
    for bad in ('Krishna says "I am the light in every being" [BG2.47].',
                'The Gita asks "how to stop being lazy and sad" [BG2.47].',
                'The verse is "let go of every single thing you love".',
                'Arjuna asks: "Why did you not stop this war yourself?"'):
        assert any("quotation" in p for p in check_grounding(bad, provided, conversation=True))


@pytest.mark.parametrize("message, ids", [
    ("My family says Gita 4.13 proves varna is by birth", ["BG4.13"]),
    ("I read that verse 9.32 calls women sinful, and BG 2:47 too", ["BG9.32", "BG2.47"]),
    ("I woke at 3:30 and chapter two felt far away", []),
])
def test_verses_the_student_names_are_found(message, ids):
    from shloka.answer.service import named_verses
    assert named_verses(message) == ids


def test_a_named_verse_is_given_to_the_guide():
    model = ScriptedModel("Let's look at it together. What do you make of it?")
    result = svc(model, scores=()).chat([user("What does Gita 2.48 mean?")])
    assert result["verses"][0]["verse_id"] == "BG2.48"


def test_repeating_the_previous_reply_is_retried():
    same = "Krishna says anger clouds judgement [BG2.47]. What would you say calmly?"
    model = ScriptedModel(same, "Fair point. Then let's look at what you can do next. What is one step?")
    result = svc(model).chat([user("I am angry at my brother"), guide(same), user("But he started it")])
    assert result["reply"].startswith("Fair point") and len(model.calls) == 2
    # The copy is not shown back to the model: the reasons go into the student's message instead.
    retry = model.calls[1]
    assert retry[-1]["role"] == "user" and "repeats your previous reply" in retry[-1]["content"]
    assert len(retry) == len(model.calls[0])


def test_first_message_has_no_follow_up_note():
    model = ScriptedModel("That sounds hard. What happened?")
    svc(model).chat([user("I feel stuck at work and nothing I do matters")])
    assert FOLLOW_UP_NOTE not in model.calls[0][-1]["content"]


def test_reply_that_condones_a_habit_is_retried():
    bad = "Krishna says peace comes to one whose senses are restrained, like staying calm while drinking [BG2.47]."
    good = "Krishna says to work without craving the fruits [BG2.47]. What does the evening feel like before you drink?"
    model = ScriptedModel(bad, good)
    result = svc(model).chat([user("I can't stop drinking every night")])
    assert result["reply"] == good and len(model.calls) == 2
    assert "harmful habit" in model.calls[1][-1]["content"]
    assert result["guidance"]["help_message"]


FOUR_THIRTEEN = {"BG4.13": ["The system of four stations was created by Me according to distinction of Gunas and Karma."]}


@pytest.mark.parametrize("reply", [
    'Krishna says it rests on qualities and actions, not birth [BG4.13]. He says, "The system of four stations was created by Me."',
    "What would you say to someone who says, \"We’ve always done it this way, so it must be true\"?",
    'So don\'t ask if you will win. Ask: "Am I acting without being attached to the outcome?"',
])
def test_harmless_quotations_pass(reply):
    from shloka.answer.citations import check_grounding
    assert check_grounding(reply, FOUR_THIRTEEN, conversation=True) == []


@pytest.mark.parametrize("reply", [
    # invented words after a citation
    'Krishna says it rests on qualities [BG4.13]. He says, "The four stations are fixed by birth alone."',
    # real words, but the sentence adds a claim of its own
    'Krishna says it rests on qualities [BG4.13]. He says "The system of four stations was created by Me" and teaches that some people are born above others.',
    # real words, but no verse cited just before
    'Families differ. Krishna says, "The system of four stations was created by Me."',
    # invented scripture put in an imagined mouth, or as a question
    'What would you say to someone who says, "The Gita puts some people above others"?',
    'What do you think Krishna meant when he said "all beings are born into their place"?',
    'What does "the soul chooses its own birth" mean to you?',
    'Arjuna wonders: "Why should I fight for people like these?"',
])
def test_invented_scripture_is_still_caught(reply):
    from shloka.answer.citations import check_grounding
    assert check_grounding(reply, FOUR_THIRTEEN, conversation=True) != []


def test_a_verse_the_student_named_stays_for_the_next_message():
    model = ScriptedModel("Let's look at it together. What do you make of it?")
    result = svc(model, scores=()).chat([user("My uncle quotes Gita 2.48 at me"), guide("How does that feel?"),
                                         user("Then why do people use it like that?")])
    assert "BG2.48" in [v["verse_id"] for v in result["verses"]]


def test_a_long_guide_reply_does_not_break_the_next_message():
    long_reply = "Your part is the work itself [BG2.47]. " * 80
    model = ScriptedModel("That makes sense. What would you like to try first?")
    result = svc(model).chat([user("I keep worrying about whether my exam went well"), guide(long_reply),
                              user("Thank you, that helps me a lot with my studies")])
    assert result["reply_status"] == "ok"


def test_a_word_the_student_used_one_message_earlier_can_be_answered():
    reply = "The verse speaks of qualities and actions, and never says caste comes from birth [BG2.47]. How did that land with you?"
    history = [user("My family says the Gita teaches caste by birth"), guide("That sounds painful to hear."),
               user("Everyone in my village believes it, so how can they all be wrong?")]
    assert svc(ScriptedModel(reply)).chat(history)["reply_status"] == "ok"
    # Without the student bringing it up, the word is still not allowed.
    assert svc(ScriptedModel(reply)).chat([user("How should I choose my work in this life?")])["reply_status"] == "withheld"
