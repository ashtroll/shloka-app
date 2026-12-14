"""Swami Paramananda, "The Upanishads" (Boston, 1919; first printed 1913-14): Isha, Katha and Kena.
Project Gutenberg ebook 3283, public domain. Paramananda (1884-1940) was a monk of the
Ramakrishna Order.

Layout: a Roman numeral on its own line, the verse as the next paragraph, then Paramananda's
commentary paragraphs (not used: only his translation of the verse is). Katha has "Part First"
to "Part Sixth", the standard 1.1 to 2.3; Kena has "Part First" to "Part fourth".
"""

import re
from pathlib import Path

from shloka.data.field_map import CLEARED
from shloka.data.sources.records import make_record
from shloka.scriptures import BY_KEY

AUTHOR = "Swami Paramananda"
KEY = "paramananda"
PROVENANCE = {"source": "Project Gutenberg ebook 3283 (pg3283.txt)", "translator": AUTHOR, "year": 1919,
              "license": "public domain (published 1919; translator died 1940)"}
# Corrections of the Gutenberg transcription, listed on the record.
FIXES = {"resected:": "reflected:"}
_PARTS = ("first", "second", "third", "fourth", "fifth", "sixth")
_ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50}


def roman(numeral: str) -> int:
    total = 0
    for a, b in zip(numeral, numeral[1:] + " "):
        total += -_ROMAN[a] if b != " " and _ROMAN[b] > _ROMAN[a] else _ROMAN[a]
    return total


def _paragraphs(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", text.replace("\r", "")) if p.strip()]


def _clean(paragraph: str) -> tuple[str, list[str]]:
    text = re.sub(r"\s+", " ", paragraph).strip()
    edits = []
    for wrong, right in FIXES.items():
        if wrong in text:
            text = text.replace(wrong, right)
            edits.append(f"transcription {wrong!r} -> {right!r}")
    return text, edits


def parse(path: Path) -> list[dict]:
    raw = path.read_text(encoding="utf-8")
    body = raw[raw.index("*** START"):raw.index("*** END")]
    # Each Upanishad starts at its second title line (the first is in the contents list) and
    # ends at "Here ends this Upanishad".
    sections = {"isha_upanishad": "Isa-Upanishad", "katha_upanishad": "Katha-Upanishad",
                "kena_upanishad": "Kena-Upanishad"}
    records = []
    for key, title in sections.items():
        scripture = BY_KEY[key]
        start = body.index(title, body.index(title, body.index(title) + 1))
        end = body.index("Here ends this Upanishad", start)
        part = 0
        paragraphs = _paragraphs(body[start:end])
        for i, p in enumerate(paragraphs):
            heading = re.fullmatch(r"Part (\w+)", p, re.I)
            if heading:
                part = _PARTS.index(heading.group(1).lower()) + 1
                continue
            if not re.fullmatch(r"[IVXL]+", p) or i + 1 >= len(paragraphs):
                continue
            text, edits = _clean(paragraphs[i + 1])
            n = roman(p)
            if key == "isha_upanishad":
                numbers = (n,)
            elif key == "katha_upanishad":  # Parts 1-6 are chapter 1 sections 1-3, chapter 2 sections 1-3
                numbers = ((part - 1) // 3 + 1, (part - 1) % 3 + 1, n)
            else:
                numbers = (part, n)
            records.append(make_record(scripture, numbers, text, author=AUTHOR, contributor_key=KEY,
                                       license_status=CLEARED, provenance=PROVENANCE, edits=edits))
    return records
