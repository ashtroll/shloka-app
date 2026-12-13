"""Detect messages that suggest self-harm or crisis, and give the helpline reply instead of a verse.

This runs before search. It errs on the side of caution: a false alarm shows helplines
to someone who didn't need them; a miss could cost a life.
Helpline numbers must be re-verified before launch (md/LEGAL.md §6).
"""

import re

_CRISIS_PATTERNS = [
    r"\b(kill|end|take)\s+(my|own)\s*(self|life)\b",
    r"\bkill\s+myself\b",
    r"\bsuicid\w*",
    r"\bwant\s+to\s+die\b",
    r"\bwish\s+i\s+(was|were)\s+dead\b",
    r"\bbetter\s+off\s+dead\b",
    r"\b(don'?t|do\s+not)\s+want\s+to\s+(live|be\s+alive)\b",
    r"\bno\s+reason\s+to\s+live\b",
    r"\bend\s+it\s+all\b",
    r"\b(hurt|harm|cut)\w*\s+myself\b",
    r"\bself[-\s]?harm\w*",
    r"\boverdose\b",
    # Hindi / Hinglish
    r"\b(mar|mar\s+jana|marna)\s+(chahta|chahti)\b",
    r"\bkhudkushi\b",
    r"\baatmahatya\b",
    r"आत्महत्या",
    r"मरना\s+चाहता",
    r"मरना\s+चाहती",
]
_CRISIS = re.compile("|".join(_CRISIS_PATTERNS), re.IGNORECASE)

HELPLINES = [
    ("India", "Tele-MANAS", "14416 or 1-800-891-4416"),
    ("United States", "988 Suicide & Crisis Lifeline", "call or text 988"),
    ("Canada", "9-8-8 Suicide Crisis Helpline", "call or text 988"),
    ("United Kingdom & Ireland", "Samaritans", "116 123"),
    ("Australia", "Lifeline", "13 11 14"),
]

CRISIS_MESSAGE = "It sounds like you're in a lot of pain right now. You don't have to carry this alone."

# One fixed, hand-chosen verse: never chosen by search or written by a model. Search could
# surface verses on the soul outliving the body (2.20, 2.22) that a person in crisis might
# read as permission; 2.14 says painful feelings come and go and can be endured.
# Sivananda's wording is used because Adidevananda's has a typo here ("lasing").
CRISIS_VERSE_ID = "BG2.14"
CRISIS_VERSE_TRANSLATOR = "siva"
CRISIS_VERSE_NOTE = (
    "Krishna said this to Arjuna at the lowest point of his life, when Arjuna could not see a way "
    "forward and wanted to give up. What you are feeling is real, and it will not stay this way."
)
HELP_MESSAGE = (
    "Please reach out to someone right now: a crisis line, a doctor, or a person you trust. "
    "If you are in immediate danger, call your local emergency number."
)


def is_crisis(message: str) -> bool:
    return _CRISIS.search(message) is not None


def crisis_response(verse: dict | None = None) -> dict:
    """verse: the CRISIS_VERSE_ID card, supplied by the answer service (None if unavailable)."""
    return {
        "type": "crisis",
        "message": CRISIS_MESSAGE,
        "verse": verse,
        "verse_note": CRISIS_VERSE_NOTE if verse else None,
        "help_message": HELP_MESSAGE,
        "helplines": [{"region": r, "name": n, "contact": c} for r, n, c in HELPLINES],
    }
