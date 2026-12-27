"""shloka.answer.invented: the guide may not tell a student things about themselves that they never said."""

import pytest

from shloka.answer.invented import invented_details
from shloka.answer.prompt import CHAT_EXAMPLE, CHAT_EXAMPLE_QUOTING
from tests.test_chat import ScriptedModel, svc, user


@pytest.mark.parametrize("student, sentence", [
    # Written by our guide to these messages (audit of 2026-12-27).
    ("I feel useless, everything I try fails.", "I hear how heavy this feels\u2014your body trembling, your mouth parched, that sense of being stuck."),
    ("I'm scared all the time", "It's completely okay to feel scared\u2014your body trembling, your mouth dry, your heart racing, that's real."),
    ("I'm scared all the time", "I hear you\u2014scared, trembling, like your body is holding on to something it can't hold."),
    ("Work stress is crushing me", "Patanjali says that grief and trembling come, and that's exactly what you're feeling [YS1.31]."),
    ("i'm so stressed about marks", "I hear you\u2014your body feels heavy, your mind is spinning, and you can't focus."),
    ("Isn't violence fine when someone wrongs you?", "What would you say to your neighbour if you could speak without wanting to see him hurt?"),
    ("How do I control my anger?", "What do you need to feel safe when your driveway is blocked?"),
    ("How do I control my anger?", "You're not angry because he parked there, you're angry because desire has taken root."),
    ("i'm so stressed about marks", "You're not alone in feeling that tremor, that dry mouth, that inability to focus."),
    ("i'm so stressed about marks", "Arjuna's body shakes when he's overwhelmed\u2014same as yours."),
    ("I'm 44 with two kids and I feel like I'm nobody.", "You're a man with two children, with strength and heart."),
    ("I drank again. Is all that effort wasted now?", "The verses you shared are from the Chandogya Upanishad, not the Bhagavad Gita."),
    ("I drank again. Is all that effort wasted now?", "Since no Gita verse was provided that speaks to this, I cannot teach from one."),
])
def test_borrowed_details_are_found(student, sentence):
    found = invented_details(f"That sounds hard. {sentence} What happened today?", student)
    assert found == [sentence.replace("YS1.31", "YS1:31")]  # as citations._sentence_spans writes citations


@pytest.mark.parametrize("student, reply", [
    ("My hands were shaking when I hit him", "Your hands were shaking, and you hit him. That frightens you now."),
    ("My neighbor plays loud music all night", "What would you say to your neighbour in the morning?"),
    ("I'm scared all the time", "Arjuna's limbs failed him and his mouth went dry [BG1.29]. Even he was afraid."),
    ("I'm scared all the time", 'Arjuna says, "My limbs are weakened, my mouth gets parched, my body trembles" [BG1.29]. You are not alone in fear.'),
    ("I'm scared all the time", "Arjuna's body shakes, and he says so. What would you say, if you could say it to a friend?"),
    ("My father died", "I hear how heavy your heart is right now."),
    ("I'm a mother of two and always tired", "You're a mother who gives a lot."),
    ("What does the verse I sent you mean?", "The verse you sent is about work without attachment."),
    ("I feel lost", "You're a person who cares, and that is worth something."),
    ("How can I work hard?", "It might mean not letting praise or failure shake your focus."),
    ("I drink every night", "The work isn't in staying dry, but in learning what brings you peace."),
])
def test_what_the_student_said_and_what_a_verse_says_may_be_repeated(student, reply):
    assert invented_details(reply, student) == []


def test_the_worked_examples_pass_with_their_own_student():
    for example in (CHAT_EXAMPLE, CHAT_EXAMPLE_QUOTING):
        student = "\n".join(s for s, _ in example)
        assert all(invented_details(reply, student) == [] for _, reply in example)


def test_an_invented_detail_is_sent_back_and_cut_if_it_stays():
    kept = ("Being afraid for so long wears a person down, and it makes sense that you want it to stop. "
            "What were you doing today when the fear was a little smaller?")
    stubborn = "I hear you\u2014your body trembling, your mouth dry. " + kept
    model = ScriptedModel(stubborn, kept)
    assert svc(model).chat([user("I'm scared all the time")])["reply"] == kept
    assert "never said" in model.calls[1][-1]["content"]
    result = svc(ScriptedModel(stubborn)).chat([user("I'm scared all the time")])
    assert (result["reply_status"], result["reply"]) == ("ok", kept)
