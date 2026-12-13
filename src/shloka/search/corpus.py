"""Build the text that search runs over, one document per verse.

Search uses English verse *translations* only: not commentaries (which talk about many
topics and would pull in loosely related verses), not placeholders ("did not comment
on this sloka"), and not restricted sources. The stored text is never changed; only the
search copy drops the leading verse number ("2.47 ...") so it doesn't act as a search term.
"""

import re
from dataclasses import dataclass

from shloka.data.field_map import RESTRICTED, TRANSLATION

_VERSE_NUMBER_PREFIX = re.compile(r"^\s*\d+\.\d+(?:\s+\d+\.\d+)*\.?\s*")


@dataclass(frozen=True)
class SearchDocument:
    verse_id: str
    text: str


def strip_verse_number(text: str) -> str:
    """'2.47 Thy right is to work' -> 'Thy right is to work'."""
    return _VERSE_NUMBER_PREFIX.sub("", text, count=1)


def _usable_translations(record: dict, language: str) -> list[str]:
    return [
        strip_verse_number(t["text"])
        for t in record["texts"]
        if t["kind"] == TRANSLATION
        and t["language"] == language
        and not t["is_placeholder"]
        and t["license_status"] != RESTRICTED
    ]


def build_documents(records: list[dict], language: str = "en") -> list[SearchDocument]:
    """One document per verse: its usable translations joined, or the Sanskrit if there are none."""
    return [
        SearchDocument(r["verse_id"], " ".join(_usable_translations(r, language)) or r["sanskrit"])
        for r in records
    ]


def build_translation_documents(records: list[dict], language: str = "en") -> list[SearchDocument]:
    """One document per translation (several per verse). A verse scores as its best-matching
    translation, so one clear rendering isn't diluted by others."""
    documents = []
    for record in records:
        parts = _usable_translations(record, language) or [record["sanskrit"]]
        documents.extend(SearchDocument(record["verse_id"], text) for text in parts)
    return documents
