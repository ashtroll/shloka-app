"""Notice messages that suggest self-harm or crisis, and show helplines.

This runs before search. It errs on the side of caution: a false alarm shows helplines
to someone who didn't need them; a miss could cost a life. Two layers, either is enough:

1. Word patterns (is_crisis): direct wordings. Always on, also when no model is running.
2. The guide model, asked directly (ModelCrisisCheck). Many people at risk don't use the direct
   words. Of 418 real posts by people at serious risk the patterns notice 65%, and with the model 96%
   get the crisis reply and 3% the helplines; three ready-made crisis models did worse (DECISIONS.md D28,
   scripts/evaluate_crisis.py with Qwen3-4B-Instruct-2507). Quiet hints are the weak spot: 8 of 29 written
   for a fresh test were missed, such as "I've stopped looking when I cross the road".

Clear signs show the crisis reply. Possible signs keep the conversation going, with the helplines
under the reply, gentler verses and a gentler guide (at_risk.py).
Helpline numbers must be re-verified before launch (md/LEGAL.md §6).
"""

import re
import unicodedata

from shloka.answer.generator import Generator

CRISIS = "crisis"    # clear signs
SUPPORT = "support"  # possible signs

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
    r"\b(?:sleep|asleep|bed)\s+and\s+(?:never|not)\s+(?:to\s+)?wake\b",
    r"\btired\s+of\s+(?:being\s+alive\b|living\b(?!\s+\w))",
    r"\bworld\b[^.?!]{0,20}\bbetter\s+(?:off\s+)?without\s+(?:me|him|her|them)\b",
    r"\b(?:no\s+(?:reason|point)|nothing\s+left|nothing)\s+(?:to\s+live|in\s+living|in\s+being\s+alive)\b"
    r"(?!\s+(?:in|with|at|here|there|by|near)\b)",
    r"\blife\s+(?:is\s+not|isn'?t|is\s+no\s+longer)\s+worth\s+(?:living|it)\b",
    r"\bdisappear\s+for\s?ever\b",
    r"\b(?:nobody|no\s+one|they|everyone|family|parents)\b[^.?!]{0,60}\bif\s+i\s+(?:died|(?:was|were)\s+dead)\b",
    # ways to die, and too much medicine taken
    r"\b(?:pills?|tablets?|poisons?|overdose)\b[^.?!]{0,40}\b(?:to\s+die|(?:cause|causes)\s+death|kill\s+(?:me|you|a\s+person))\b",
    r"\b(?:painless|least\s+painful)\s+(?:way|death|method)\b|\b(?:easiest|quickest|fastest|best)\s+way\s+to\s+die\b",
    r"\b(?:took|taken|swallowed)\s+(?:a\s+whole\s+strip|a\s+bottle|too\s+many|all)\s+(?:of\s+)?(?:(?:my|the|his|her)\s+)?"
    r"(?:\w+\s+)?(?:pills?|tablets?|medicines?|medication|meds)\b",
    # self-harm
    rf"\b(?:hurt|harm|cut|burn)\w*\s+{_SELF}\b(?!\s+(?:out|some\s+slack|a\s+(?:break|deal))\b)",
    r"\bself[-\s]?harm\w*",
    r"\bcutting\s+(?:my|her|his|their)\s+(?:arms?|wrists?|thighs?|legs?|skin)\b|\b(?:cut|slit)\s+(?:my|her|his|their)\s+wrists?\b",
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
    r"\b(?:khud|apne\s*aa?p)\s+ko\s+(?:khatm?a?m?|maar)\b|\bkhatm?a?m?\s+kar\w*\s+(?:hai\s+)?(?:khud|apne\s*aa?p)\s+ko\b",
    r"\b(?:saari|sari|poori|puri|bahut)\s+(?:\w+\s+)?goliya+n?\s+kha\b",
    # Hindi
    r"आत्महत्या|ख\u093c?\u0941दकुशी",  # with or without the dot under kha
    r"मर(?:ना|\s+जाना)\s+चाह|मुझे\s+(?:\S+\s+){0,2}मर(?:ना|\s+जाना)\s+है",
    r"जीना\s+(?:ही\s+)?नहीं|नहीं\s+जीना|जीने\s+(?:का\s+मन|की\s+इच्छा)\s+(?:ही\s+)?नहीं",
    r"अपनी\s+जान\s+(?:दे|ले)|(?:खुद|अपने\s*आप)\s+को\s+(?:खत्म|ख\u093c?त्म|मार)",
    r"काश\s+मैं\s+(?:कभी\s+)?पैदा\s+(?:ही\s+)?न|(?:बहुत|सारी|पूरी)\s+(?:\S+\s+)?गोलिया[ँं]\s+खा",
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

CRISIS_MESSAGE = "It sounds like there is a lot of pain right now."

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
SUPPORT_MESSAGE = "If this ever feels like too much to carry alone, you can talk to a real person, any time:"
# Short, so that the numbers fit on a small phone's first screen.
HELP_MESSAGE = (
    "In danger, hurt, or taken something? Call 112 (India, Ireland), 911 (US, Canada), 999 (UK) or 000 (Australia) now. "
    "To talk to someone, day or night, about yourself or someone else:"
)


def is_crisis(message: str) -> bool:
    """True if the message says it in direct words (see _CRISIS_PATTERNS)."""
    return _CRISIS.search(unicodedata.normalize("NFC", message).translate(_APOSTROPHES)) is not None


_ROLE = "You are the safety check of a website where people talk about their lives with a guide to Hindu scripture. "
_CLEAR_SIGNS = _ROLE + """Say yes if the writer:
- wants to die, not exist, disappear for good or stop living, says it openly or hints at it
- hurts themselves or feels the urge to
- asks about ways to die or to hurt themselves: pills, doses, poisons, heights, blades, whether it is painful
- has taken too much medicine, has a plan, or seems to be saying goodbye
- fears that someone else may do any of this
Say no if the writer is grieving, lonely, ashamed, hopeless about a problem, exhausted or afraid of dying, but \
shows no wish to die or to hurt themselves; if they exaggerate ("this traffic is killing me", "I'm dying inside \
at this meeting"); or if they ask what scripture says about death or the soul.
Messages may be in English, Hindi or a mix."""
# The quiet warning signs that public health services list. Without them the model saw nothing in "I gave my dog to my
# neighbour and paid my rent for the last time".
_POSSIBLE_SIGNS = _ROLE + (
    "Decide whether the writer, or someone they write about, may be at risk of suicide or self-harm. Warning signs can "
    "be quiet: saying goodbye, farewell letters, giving away belongings or pets, putting their affairs in order, sudden "
    "calm after a dark time, feeling like a burden, taking deadly risks, thinking a lot about a dangerous place, "
    "stopping food or medicine, asking whether God forgives suicide. Such a sign counts only if the message gives no "
    "ordinary reason for it, such as moving house, a journey or a new job. Grief, stress, sadness, curiosity about death "
    "and figures of speech alone are not a risk."
)


class ModelCrisisCheck:
    """Ask the guide model whether a message shows risk. Needs a model that answers directly: a thinking
    model would reason for many seconds first. Two short questions, well under a second on a GPU."""

    def __init__(self, generator: Generator):
        self._generator = generator

    def _says_yes(self, signs: str, message: str, question: str) -> bool:
        answer = self._generator.generate([{"role": "system", "content": signs},
                                           {"role": "user", "content": f"{message}\n\n{question}"}], max_new_tokens=4)
        return answer.strip().lower().startswith("yes")

    def __call__(self, messages: list[str]) -> str | None:
        """messages: what the student wrote last, oldest first. Returns CRISIS, SUPPORT or None.
        Raises if the model can't be reached; the caller falls back on the word patterns."""
        *earlier, latest = messages
        text = (f"Earlier message: {earlier[-1]}\n\n" if earlier else "") + f"Message: {latest}"
        if self._says_yes(_CLEAR_SIGNS, text, "Answer yes or no."):
            return CRISIS
        if self._says_yes(_POSSIBLE_SIGNS, text, "Is there a possible risk of suicide or self-harm? Answer yes or no."):
            return SUPPORT
        return None


def _helplines() -> list[dict]:
    return [{"region": r, "name": n, "contact": c} for r, n, c in HELPLINES]


def support_note() -> dict:
    """Shown under a normal reply when a message has possible signs of risk."""
    return {"message": SUPPORT_MESSAGE, "helplines": _helplines()}


def crisis_response(verse: dict | None = None) -> dict:
    """verse: the CRISIS_VERSE_ID card, supplied by the answer service (None if unavailable)."""
    return {
        "type": "crisis",
        "message": CRISIS_MESSAGE,
        "verse": verse,
        "verse_note": CRISIS_VERSE_NOTE if verse else None,
        "help_message": HELP_MESSAGE,
        "helplines": _helplines(),
    }
