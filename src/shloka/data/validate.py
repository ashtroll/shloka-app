"""Check raw and cleaned records.

Validators return a list of problem messages instead of stopping at the first one,
so a single run shows every problem. An empty list means everything passed.
"""

import re
from collections import Counter

from shloka.data.field_map import CLEARED, RESTRICTED, UNVERIFIED

_VERSE_ID = re.compile(r"BG(\d+)\.(\d+)")
_REQUIRED_RAW_KEYS = ("_id", "chapter", "verse", "slok")
_LICENSE_STATUSES = {CLEARED, RESTRICTED, UNVERIFIED}


def parse_verse_id(verse_id: str) -> tuple[int, int]:
    """Turn "BG2.47" into (2, 47). Raise ValueError for anything malformed."""
    match = _VERSE_ID.fullmatch(verse_id) if isinstance(verse_id, str) else None
    if match is None:
        raise ValueError(f"malformed verse id: {verse_id!r}")
    return int(match.group(1)), int(match.group(2))


def verse_sort_key(verse_id: str) -> tuple[int, int]:
    """Sort key that puts BG2.9 before BG2.10 (a plain string sort does not)."""
    return parse_verse_id(verse_id)


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def validate_raw_records(
    records: list[dict],
    expected_count: int,
    expected_chapter_counts: dict[int, int] | None = None,
) -> list[str]:
    """Check the source records before cleaning."""
    problems: list[str] = []
    seen_ids: Counter = Counter()
    seen_pairs: Counter = Counter()
    per_chapter: Counter = Counter()

    for index, record in enumerate(records):
        label = f"record {index} ({record.get('_id', '?')})"

        missing = [key for key in _REQUIRED_RAW_KEYS if key not in record]
        if missing:
            problems.append(f"{label}: missing keys {missing}")
            continue

        slok = record["slok"]
        if not isinstance(slok, str) or not slok.strip():
            problems.append(f"{label}: 'slok' is empty or not text")

        chapter, verse = record["chapter"], record["verse"]
        if not (_is_int(chapter) and _is_int(verse)):
            problems.append(f"{label}: chapter and verse must be integers")
            continue
        if not 1 <= chapter <= 18:
            problems.append(f"{label}: chapter {chapter} is outside 1-18")

        try:
            id_chapter, id_verse = parse_verse_id(record["_id"])
        except ValueError as exc:
            problems.append(f"{label}: {exc}")
        else:
            if (id_chapter, id_verse) != (chapter, verse):
                problems.append(f"{label}: id says {id_chapter}.{id_verse} but fields say {chapter}.{verse}")

        seen_ids[record["_id"]] += 1
        seen_pairs[(chapter, verse)] += 1
        per_chapter[chapter] += 1

    problems += [f"duplicate _id {vid!r} ({n} times)" for vid, n in seen_ids.items() if n > 1]
    problems += [f"duplicate chapter/verse {c}.{v} ({n} times)" for (c, v), n in seen_pairs.items() if n > 1]

    if len(records) != expected_count:
        problems.append(f"expected {expected_count} records, found {len(records)}")
    if expected_chapter_counts is not None:
        for chapter, expected in sorted(expected_chapter_counts.items()):
            if per_chapter[chapter] != expected:
                problems.append(f"chapter {chapter}: expected {expected} verses, found {per_chapter[chapter]}")
    return problems


# Field name -> required type for cleaned records.
_CLEAN_SCHEMA = {
    "scripture": str,
    "verse_id": str,
    "chapter": int,
    "verse": int,
    "sanskrit": str,
    "transliteration": str,
    "speaker": str,
    "texts": list,
    "provenance": dict,
}
_TEXT_SCHEMA = {
    "contributor_key": str,
    "author": str,
    "field_type": str,
    "kind": str,
    "language": str,
    "text": str,
    "is_placeholder": bool,
    "license_status": str,
    "qu_repairs": int,
}


def validate_clean_records(records: list[dict]) -> list[str]:
    """Check cleaned records: schema, types, non-empty text, and verse order."""
    problems: list[str] = []
    for index, record in enumerate(records):
        label = f"clean record {index} ({record.get('verse_id', '?')})"
        for field, expected_type in _CLEAN_SCHEMA.items():
            if field not in record:
                problems.append(f"{label}: missing field {field!r}")
            elif not isinstance(record[field], expected_type) or isinstance(record[field], bool):
                problems.append(f"{label}: {field!r} should be {expected_type.__name__}")
        if not str(record.get("sanskrit", "x")).strip():
            problems.append(f"{label}: empty sanskrit")

        for t_index, entry in enumerate(record.get("texts", [])):
            t_label = f"{label} text {t_index}"
            for field, expected_type in _TEXT_SCHEMA.items():
                if field not in entry:
                    problems.append(f"{t_label}: missing field {field!r}")
                elif not isinstance(entry[field], expected_type):
                    problems.append(f"{t_label}: {field!r} should be {expected_type.__name__}")
            if not str(entry.get("author", "")).strip():
                problems.append(f"{t_label}: empty author")
            if not str(entry.get("text", "")).strip():
                problems.append(f"{t_label}: empty text")
            if entry.get("license_status") not in _LICENSE_STATUSES:
                problems.append(f"{t_label}: unknown license_status {entry.get('license_status')!r}")

    try:
        keys = [verse_sort_key(r["verse_id"]) for r in records]
    except (KeyError, ValueError) as exc:
        problems.append(f"cannot check order: {exc}")
    else:
        if keys != sorted(keys):
            problems.append("records are not in verse order")
    return problems


def summarize_clean_records(records: list[dict]) -> dict[str, int]:
    """Counts (not failures) worth reading after every build."""
    def has(record, kind, language):
        return any(
            t["kind"] == kind and t["language"] == language and not t["is_placeholder"]
            for t in record["texts"]
        )

    all_texts = [t for r in records for t in r["texts"]]
    return {
        "verses": len(records),
        "verses_with_english_translation": sum(has(r, "translation", "en") for r in records),
        "verses_with_hindi_translation": sum(has(r, "translation", "hi") for r in records),
        "texts_total": len(all_texts),
        "texts_placeholder": sum(t["is_placeholder"] for t in all_texts),
        "texts_unknown_kind": sum(t["kind"] == "unknown" for t in all_texts),
        "texts_restricted": sum(t["license_status"] == RESTRICTED for t in all_texts),
        "texts_cleared": sum(t["license_status"] == CLEARED for t in all_texts),
        "texts_with_qu_repairs": sum(t["qu_repairs"] > 0 for t in all_texts),
        "words_qu_repaired": sum(t["qu_repairs"] for t in all_texts),
    }
