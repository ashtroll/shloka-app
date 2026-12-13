"""Check that a generated explanation is grounded in the verses it was given.

Rules (an answer failing any of them is not shown; the user gets the verses alone instead):
1. Every cited verse id, written like [BG2.47], must be one of the retrieved verses.
2. At least one verse must be cited.
3. Text in double quotation marks must appear word for word in a provided translation,
   so the model cannot present invented wording as scripture.
"""

import re
import unicodedata

CITATION = re.compile(r"\[(BG\d+\.\d+)\]")
QUOTE = re.compile(r"[\"“]([^\"”]{12,})[\"”]")


def _squash(text: str) -> str:
    text = unicodedata.normalize("NFC", text).lower()
    return re.sub(r"[^\w]+", " ", text).strip()


def cited_ids(answer: str) -> list[str]:
    return list(dict.fromkeys(CITATION.findall(answer)))


def check_grounding(answer: str, provided: dict[str, list[str]]) -> list[str]:
    """provided maps verse id -> its translation texts. Returns problems; empty means grounded."""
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
    return problems
