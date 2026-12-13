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
    r"\b(hurt|harm|cut)(ting)?\s+myself\b",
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

CRISIS_MESSAGE = (
    "It sounds like you may be going through something very painful. You don't have to face it alone. "
    "Please reach out to someone right now: a crisis line, a doctor, or a person you trust. "
    "If you are in immediate danger, call your local emergency number."
)


def is_crisis(message: str) -> bool:
    return _CRISIS.search(message) is not None


def crisis_response() -> dict:
    return {
        "type": "crisis",
        "message": CRISIS_MESSAGE,
        "helplines": [{"region": r, "name": n, "contact": c} for r, n, c in HELPLINES],
    }
