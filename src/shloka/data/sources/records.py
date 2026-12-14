"""The record layout every scripture dataset shares with the Gita's (data/processed/*.jsonl)."""

from shloka.safety.bias import find_bias_flags
from shloka.scriptures import Scripture, make_id


def make_record(scripture: Scripture, numbers: tuple[int, ...], text: str, *, author: str,
                contributor_key: str, license_status: str, provenance: dict, sanskrit: str = "",
                speaker: str = "", edits: list[str] | None = None, note: str | None = None) -> dict:
    """One verse with one English translation. chapter/verse are the last two numbers of the
    reference (chapter is None for a one-level text like the Isha Upanishad); "ref" holds them all."""
    record = {
        "verse_id": make_id(scripture, *numbers),
        "scripture": scripture.key,
        "ref": list(numbers),
        "chapter": numbers[-2] if len(numbers) > 1 else None,
        "verse": numbers[-1],
        "speaker": speaker,
        "sanskrit": sanskrit,
        "transliteration": "",
        "texts": [{
            "author": author,
            "contributor_key": contributor_key,
            "field_type": "et",
            "is_placeholder": False,
            "kind": "translation",
            "language": "en",
            "license_status": license_status,
            "qu_repairs": 0,
            "text": text,
        }],
        "provenance": provenance,
    }
    if edits:
        record["texts"][0]["edits"] = edits
    if note:
        record["texts"][0]["note"] = note
    return record


def withhold_biased(records: list[dict], reviewed: dict[str, str] | None = None) -> list[dict]:
    """A translation the bias check flags ("caste" for varna, "weaker sex", a group ranked) is not
    shown or searched: it moves to "withheld" for a person to review (md/OWNER_TODO.md). The verse
    itself stays, with its Sanskrit: withholding a translator's added slant is not deleting scripture.
    reviewed: verse id -> why a person judged the flagged words faithful to the Sanskrit; kept and noted."""
    for record in records:
        if reviewed and record["verse_id"] in reviewed:
            for text in record["texts"]:
                text["bias_review"] = reviewed[record["verse_id"]]
            continue
        kept = []
        for text in record["texts"]:
            flags = find_bias_flags(text["text"])
            if flags:
                record.setdefault("withheld", []).append(
                    dict(text, reasons=[f"{f['rule']}: {f['match']!r}" for f in flags]))
            else:
                kept.append(text)
        record["texts"] = kept
    return records
