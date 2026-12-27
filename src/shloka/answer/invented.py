"""Catch a reply that tells a student something about themselves that they never said.

A small guide borrows. When someone is afraid it gives them Arjuna's trembling body and dry mouth (1.29, 1.30), and
from the worked example in its own instructions it takes "your neighbour" and "your driveway". The student concludes
that nobody is listening. It also guesses whether the student is a man or a woman, and calls the verses it was given
"the verses you shared".
"""

import re

from shloka.answer.citations import QUOTE, sentences

_BODY = r"(?:body|limbs?|hands?|legs?|knees|mouth|lips|skin|hairs?)"
_STATE = (r"(trembl\w*|shak(?:es|ing|y)|quiver\w*|parched|dry|weak(?:ened)?|burn(?:s|ing)|heavy"
          r"|stand(?:s|ing)?\s+(?:erect|on\s+end))")
_PATTERNS = [re.compile(p, re.IGNORECASE) for p in (
    # prompt.CHAT_EXAMPLE: the neighbour who parks across a driveway
    r"\b(neighbou?rs?|driveways?|tyres|park(?:ed|ing))\b",
    r"\byou(?:'re|\s+are)\s+(?:still\s+|also\s+)?an?\s+(?:\w+\s+)?(man|woman|father|mother|husband|wife|son|daughter)\b",
    r"\b(verses?)\s+(?:that\s+)?you(?:'ve|\s+have)?\s+(?:shared|gave|sent|provided|listed)\b",
    r"\bno\s+(?:\w+\s+)?(verse)\s+(?:was|is|has\s+been)\s+(?:provided|given|shared)\b",
    rf"\byour\s+(?:own\s+)?{_BODY}\b(?!\s+(?:and\s+mind\s+)?(?:is|are)\s+not)[^.?!;:\u2014]{{0,30}}?\b{_STATE}\b",
    r"\byour\s+heart\b[^.?!;:\u2014]{0,15}\b(racing|races|pounding|pounds)\b",
    r"\bthat\s+(trembling|shaking|burning)\b[^.?!]*\b(?:you|your|you're)\b",
    r"\b(?:you're|you\s+are|you)\b[^.?!]{0,40}\b(tremors?|dry\s+mouth|parched)\b",
    r"\b(shakes|trembles)\b[^.?!]{0,40}\bsame\s+as\s+you",
    r"\b(trembling)\b[^.?!]{0,40}\b(?:you're|you\s+are|you)\s+feel",
    r"\bi\s+hear\b[^.?!]{0,40}\b(trembling|shaking)\b",
)]
_MENTIONED = 4  # letters that must agree: "tremble" covers "trembling"


def invented_details(answer: str, student: str) -> list[str]:
    """The answer's sentences that give the student such a detail. student: everything they wrote."""
    said = student.lower()
    found = []
    for sentence in sentences(answer):
        words = QUOTE.sub(" ", sentence)  # a verse may tremble
        details = [m.group(1).lower() for p in _PATTERNS for m in p.finditer(words)]
        if any(d[:_MENTIONED] not in said for d in details):
            found.append(sentence)
    return found
