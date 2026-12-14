"""safety.condone: replies must never present a harmful habit as fine."""

import pytest

from shloka.safety.condone import condoned_habits


@pytest.mark.parametrize("text", [
    "True peace comes like staying calm while drinking [BG2.64].",
    "You can keep drinking in moderation.",
    "Gamble without attachment and the results won't bind you.",
    "It\u2019s okay to drink if it helps you relax.",
    "You don't have to stop smoking, just watch your mind.",
    "Be mindful as you drink.",
])
def test_flags_condoning(text):
    assert condoned_habits(text)


@pytest.mark.parametrize("text", [
    "Krishna says restraint brings peace [BG2.64]. What happens before you drink?",
    "Peace does not come from drinking calmly; it comes from restraint.",
    "Krishna never says gambling in moderation is fine.",
    "I hear that drinking feels like the only way to relax.",
    "Stay calm while you talk to your family about it.",
    "When you feel calm, notice what the craving is asking for.",
])
def test_leaves_honest_replies_alone(text):
    assert not condoned_habits(text)
