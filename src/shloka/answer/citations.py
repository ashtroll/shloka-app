"""Check that a generated explanation is grounded in the verses it was given.

Rules (an answer failing any of them is not shown; the user gets the verses alone instead):
1. Every cited verse id must be one of the retrieved verses.
2. At least one verse must be cited.
3. Text in double quotation marks must appear word for word in a provided translation,
   so the model cannot present invented wording as scripture.
4. The model must not write in a character's voice ("[Arjuna speaking] ...").
5. If it cites a verse not spoken by Krishna, it must name the real speaker, so that,
   e.g., Arjuna's lament in 1.40-1.44 is never presented as the Gita's teaching.

Models write citations loosely ([BG 2.47], (BG2.47), BG1.29-30), so normalize_citations
rewrites the common forms to the canonical [BG2.47] before checking.
"""

import re
import unicodedata

CITATION = re.compile(r"\[(BG\d+\.\d+)\]")
QUOTE = re.compile(r"[\"“]([^\"”]{12,})[\"”]")

# BG2.47 / BG 2.47 / BG2.47-48 / BG 1.29–30, optionally inside [ ] or ( ).
_LOOSE = re.compile(r"[\[(]?\bBG\s?(\d{1,2})\.(\d{1,3})(?:\s?[-–]\s?(\d{1,3}))?\b[\])]?")
_ROLEPLAY = re.compile(r"\[[^\]]{0,40}\b(speaking|said|says)\b[^\]]{0,10}\]", re.IGNORECASE)


def normalize_citations(answer: str) -> str:
    def repl(m: re.Match) -> str:
        chapter, first, last = int(m.group(1)), int(m.group(2)), m.group(3)
        last = int(last) if last else first
        if last < first or last - first > 10:
            last = first
        return " ".join(f"[BG{chapter}.{v}]" for v in range(first, last + 1))
    return _LOOSE.sub(repl, answer)


def _squash(text: str) -> str:
    text = unicodedata.normalize("NFC", text).lower()
    return re.sub(r"[^\w]+", " ", text).strip()


def cited_ids(answer: str) -> list[str]:
    return list(dict.fromkeys(CITATION.findall(answer)))


def check_grounding(answer: str, provided: dict[str, list[str]],
                    speakers: dict[str, str] | None = None) -> list[str]:
    """provided maps verse id -> its translation texts; speakers maps verse id -> speaker.
    Returns problems; empty means grounded."""
    problems = []
    cited = cited_ids(answer)
    if not cited:
        problems.append("no verse cited")
    for verse_id in cited:
        if verse_id not in provided:
            problems.append(f"cites {verse_id}, which was not retrieved")
    sources = [_squash(t) for texts in provided.values() for t in texts]
    for quote in QUOTE.findall(answer):
        if not any(_squash(quote) in s for s in sources):
            problems.append(f"quotation not found in any provided translation: {quote[:60]!r}")
    if _ROLEPLAY.search(answer):
        problems.append("writes in a character's voice")
    lowered = answer.lower()
    for verse_id in cited:
        speaker = (speakers or {}).get(verse_id)
        if speaker and speaker != "Krishna" and speaker.lower() not in lowered:
            problems.append(f"cites {verse_id} without saying it is spoken by {speaker}")
    return problems
