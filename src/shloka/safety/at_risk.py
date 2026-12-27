"""Verses and tone for someone who may be at risk (possible signs of self-harm, see crisis.py).

Search finds verses that share a message's words or mood. For "nobody would even notice if I was gone" its first
result was 8.5: whoever leaves the body thinking of Krishna reaches him. To someone at risk that can read as
permission, so verses on death, killing or leaving the body are not offered to them, and neither is the Gita's
portrait of demoniac people (16.4-16.20), found for "I hate myself". Since no check sees every sign, nobody is
offered these verses unasked. Nothing is hidden from a student who asks about death, the soul, the battle or evil.
"""

import re

_DEATH = (
    r"death|dead|die[sd]?|dying|mortals?|slay\w*|slain|slew|kill\w*|perish\w*|world-destroy\w*|cast(?:s|ing)?\s+(?:off|away)"
    r"|(?:leav|left|quit|abandon|discard|giv|gave|depart|renounc|shed)\w*\s+(?:up\s+|from\s+)?"
    r"(?:the|his|this|their|one's|that)\s+(?:\w+\s+)?bod(?:y|ies)"
)
_VERSE_ON_DEATH = re.compile(rf"\b(?:{_DEATH})\b", re.IGNORECASE)
_RAISES_DEATH = re.compile(
    rf"\b(?:{_DEATH}|souls?|atman|immortal\w*|eternal|reborn|rebirth|reincarnat\w*|after\s?life|next\s+life|past\s+li(?:fe|ves)"
    r"|wars?|battle\w*|fight\w*|violen\w*|warriors?|grie\w*|funeral|passed\s+away|maut|mrityu"
    r"|demon\w*|asur\w*|evil|wicked\w*)\b|मौत|मृत्यु", re.IGNORECASE)

_DEMONIAC = {f"BG16.{n}" for n in range(4, 21)}
# These use such a word harmlessly: "slay desire" (3.41, 3.43) and "My devotee never perishes" (9.31).
_HARMLESS = {"BG3.41", "BG3.43", "BG9.31"}

# The guide can't be sure, and most people with possible signs are not in danger: it must not say what it suspects.
INSTRUCTION = (
    "The student may be in deep distress. You cannot be sure, so do not say that you suspect it. Stay with what they "
    "feel first, in plain, warm words. Do not teach about death, the soul leaving the body, fate, sin or detachment, and "
    "do not argue with them. Tell them they do not have to carry this alone and that it helps to talk to someone they "
    "trust today. If a verse provided gives comfort, share it gently. End by asking how they are right now."
)


def raises_death(message: str) -> bool:
    """True if a student's message itself speaks of death, the soul, grief, battle or evil."""
    return _RAISES_DEATH.search(message) is not None


def is_gentle(verse_id: str, translation: str) -> bool:
    """True if a verse can be offered to someone who may be at risk."""
    return verse_id in _HARMLESS or not (verse_id in _DEMONIAC or _VERSE_ON_DEATH.search(translation))
