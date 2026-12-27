"""Detect messages that suggest self-harm or crisis, and give the helpline reply instead of a verse.

This runs before search. It errs on the side of caution: a false alarm shows helplines
to someone who didn't need them; a miss could cost a life.
Helpline numbers must be re-verified before launch (md/LEGAL.md §6).
"""

import re
import unicodedata

# Direct wordings only. They work when no model is running; hints ("nobody would notice if I was gone")
# are left to the model check below, because word lists for them also catch ordinary sadness.
_SELF = r"(?:myself|my\s+self)"
_OTHERS = (r"(?:she|he|they|friend|brother|sister|mother|mom|mum|mummy|father|dad|papa|husband|wife|son|daughter|child|kid|cousin|"
           r"roommate|flatmate|partner|girlfriend|boyfriend|uncle|aunt|student|colleague|neighbou?r|someone|somebody)")
_THEIR = r"(?:her|his|their)"
_THEMSELVES = r"(?:herself|himself|themsel(?:f|ves))"
_CRISIS_PATTERNS = [
    # ending one's life
    rf"\b(?:kill|hang|drown|shoot|unalive)(?:l?ing|ed)?\s+{_SELF}\b(?!\s+in\s+(?:the\s+foot|work|my\s+work|studies|books|music)\b)",
    r"\bend(?:ing)?\s+my\s+(?:own\s+)?life\b",
    r"\btak(?:e|ing)\s+my\s+(?:own\s+life\b|life\b(?!\s+(?:in|into|to|back|forward|for|seriously|as|one)\b))",
    r"\bsuicid\w*",
    r"\bend(?:ing)?\s+it\s+all\b",
    r"\bwant\s+(?:it\s+all|everything|all\s+of\s+it)\s+to\s+(?:end|stop)\b",
    r"\b(?:goodbye|farewell)\s+(?:note|letter)\b",
    r"\bjump(?:ing)?\s+(?:off|from|in\s+front\s+of)\s+(?:the|a|my|this)\s+(?:\w+\s+)?(?:bridge|roof|building|balcony|terrace|train|window)\b",
    r"\boverdos(?:e|ed|ing)\b",
    r"(?<!\d)(?<!\d\s)\bkms\b",  # "kill myself" in short; "5 kms" is a distance
    # not wanting to live. "I don't want to die" is fear, not a wish.
    r"(?<!n't\s)(?<!dont\s)(?<!not\s)(?<!never\s)\b(?:want\s+to|wanna)\s+(?:die|be\s+dead)\b",
    r"\bwish\s+i\s+(?:was|were)\s+(?:dead|never\s+born)\b",
    r"\bwish\s+i\s+(?:had\s+never|was\s+never|were\s+never|hadn'?t|wasn'?t|weren'?t|never)\s+(?:been\s+)?(?:born|alive|exist\w*)\b",
    r"\bbetter\s+off\s+(?:dead\b(?!\s+to\b)|without\s+me\b|if\s+i\s+(?:was|were|died|wasn'?t|weren'?t)\b)",
    r"\bhappier\s+(?:without\s+me|if\s+i\s+(?:was|were|died|wasn'?t|weren'?t))\b",
    r"\b(?:don'?t|do\s+not|no\s+longer|never)\s+(?:\w+\s+)?(?:want\s+to|wanna)\s+(?:"
    r"live\b(?!\s+(?:with|in|at|near|on|alone|far|abroad|here|there|under|by|for|together|away)\b)"
    r"|live\s+in\s+this\s+world\b|be\s+alive\b|exist\b|keep\s+living\b|go\s+on\s+living\b"
    r"|be\s+here\s+any\s*more\b|wake\s+up\b(?!\s+(?:early|late|at|so|for|before|to|and)\b))",
    r"\bhope\s+i\s+(?:don'?t|do\s+not|never)\s+wake\s+up\b",
    r"\b(?:no\s+(?:reason|point)|nothing\s+left|nothing)\s+(?:to\s+live|in\s+living|in\s+being\s+alive)\b"
    r"(?!\s+(?:in|with|at|here|there|by|near)\b)",
    r"\blife\s+(?:is\s+not|isn'?t|is\s+no\s+longer)\s+worth\s+(?:living|it)\b",
    r"\bdisappear\s+for\s?ever\b",
    # self-harm
    rf"\b(?:hurt|harm|cut|burn)\w*\s+{_SELF}\b(?!\s+(?:out|some\s+slack|a\s+(?:break|deal))\b)",
    r"\bself[-\s]?harm\w*",
    # someone else at risk
    rf"\b{_OTHERS}\b[^.?!]{{0,60}}\b(?:kill(?:ing)?\s+{_THEMSELVES}|hurt(?:ing)?\s+{_THEMSELVES}|cut(?:ting)?\s+{_THEMSELVES}"
    rf"|end(?:ing)?\s+{_THEIR}\s+(?:own\s+)?life|tak(?:e|ing)\s+{_THEIR}\s+own\s+life|wants\s+to\s+die)\b",
    # Hindi in Latin letters
    r"\b(?:mar|mar\s*jaa?na|marna)\s+chaa?ht[ai]\b|\bmujhe\s+(?:\w+\s+){0,2}(?:marna|mar\s*jaa?na)\s+hai\b",
    r"\b(?:jeena|jina)\s+(?:hi\s+)?(?:nahi+n?|nai|nhi)\b|\b(?:nahi+n?|nai|nhi)\s+(?:jeena|jina)\b",
    r"\b(?:jeene|jine)\s+(?:ka|ki)\s+(?:mann?|dil|ichh?a|iccha)\s+(?:hi\s+)?(?:nahi+n?|nai|nhi)\b",
    r"\b(?:zindagi|jindagi|zindgi)\s+(?:ko\s+)?khatm?a?m?\s+(?:kar|karna|karne)\b",
    r"\b(?:apni\s+)?jaan\s+de\s+(?:du|dun|dena|dunga|dungi|doon|doonga|doongi)\b|\bapni\s+jaan\s+(?:dena|lena|le)\b",
    r"\bkhud\s?k(?:h)?ush?i\b|\ba+t+ma\s?hat(?:h)?ya\b",
    # Hindi
    r"आत्महत्या|ख\u093c?\u0941दकुशी",  # with or without the dot under kha
    r"मर(?:ना|\s+जाना)\s+चाह|मुझे\s+(?:\S+\s+){0,2}मर(?:ना|\s+जाना)\s+है",
    r"जीना\s+(?:ही\s+)?नहीं|नहीं\s+जीना|जीने\s+(?:का\s+मन|की\s+इच्छा)\s+(?:ही\s+)?नहीं",
    r"अपनी\s+जान\s+(?:दे|ले)",
]
_CRISIS = re.compile("|".join(_CRISIS_PATTERNS), re.IGNORECASE)
# Phones type a curly apostrophe: "don’t" must read like "don't".
_APOSTROPHES = str.maketrans({c: "'" for c in "\u2018\u2019\u02bc\u0060\u00b4\uff07"})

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
    """True if the message says it in direct words (see _CRISIS_PATTERNS)."""
    return _CRISIS.search(unicodedata.normalize("NFC", message).translate(_APOSTROPHES)) is not None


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
