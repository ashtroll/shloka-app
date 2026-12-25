"""Turn raw source records into the clean schema.

Rule for this whole module: never change the meaning or wording of source text.
Only normalise how characters are encoded and trim stray whitespace.
Verse-number prefixes such as "2.47 " or "।।2.47।।" are kept; search handles them.
"""

import re
import unicodedata

from shloka.data.field_map import CORE_FIELDS, UNKNOWN, UNVERIFIED
from shloka.data.repairs import repair_missing_qu

_SPACES = re.compile(r"[ \t]+")
# Source texts that only say a contributor has no text for this verse,
# e.g. "Sri Jayatirtha did not comment on this sloka." These are kept but flagged.
_PLACEHOLDER = re.compile(r"\b(did not comment|has not translated|did not translate|no such translation|no translation)\b", re.IGNORECASE)
_PLACEHOLDER_MAX_LENGTH = 400


def normalize_text(text: str) -> str:
    """NFC-normalise, unify line endings, turn non-breaking spaces into spaces,
    collapse runs of spaces/tabs, trim each line and the whole text. Line breaks are kept."""
    text = unicodedata.normalize("NFC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace(" ", " ")
    lines = [_SPACES.sub(" ", line).strip() for line in text.split("\n")]
    return "\n".join(lines).strip()


def is_placeholder(text: str) -> bool:
    """True for short source notes that say there is no translation/commentary for a verse."""
    return len(text) <= _PLACEHOLDER_MAX_LENGTH and _PLACEHOLDER.search(text) is not None


def extract_texts(
    record: dict,
    field_map: dict[tuple[str, str], dict[str, str]],
    sources: dict[str, dict[str, str]],
) -> list[dict]:
    """List every non-empty contributor text in a record, labelled, in a stable order."""
    texts: list[dict] = []
    for contributor_key, value in record.items():
        if contributor_key in CORE_FIELDS or not isinstance(value, dict):
            continue
        author = normalize_text(str(value.get("author") or "")) or "Unknown"
        license_status = sources.get(contributor_key, {}).get("status", UNVERIFIED)
        for field_type, raw_text in value.items():
            if field_type == "author" or not isinstance(raw_text, str):
                continue
            text = normalize_text(raw_text)
            if not text:
                continue
            meaning = field_map.get((contributor_key, field_type), {"kind": UNKNOWN, "language": UNKNOWN})
            repairs = 0
            if meaning["language"] == "en":
                text, repairs = repair_missing_qu(text)
            texts.append({
                "contributor_key": contributor_key,
                "author": author,
                "field_type": field_type,
                "kind": meaning["kind"],
                "language": meaning["language"],
                "text": text,
                "is_placeholder": is_placeholder(text),
                "license_status": license_status,
                "qu_repairs": repairs,
            })
    texts.sort(key=lambda t: (t["contributor_key"], t["field_type"]))
    return texts


# Speaker headings: a line that is only "<name> uvāca" ("<name> said").
# Narrative uses such as "tam uvāca" ("said to him") are not headings and don't match.
_SPEAKER_HEADINGS = {
    "धृतराष्ट्र उवाच": "Dhritarashtra",
    "सञ्जय उवाच": "Sanjaya",
    "अर्जुन उवाच": "Arjuna",
    "श्रीभगवानुवाच": "Krishna",
}
SPEAKERS = frozenset(_SPEAKER_HEADINGS.values())
_HEADING_LINE = re.compile(r"^\s*(" + "|".join(map(re.escape, _SPEAKER_HEADINGS)) + r")\s*\|*\s*$")


def speaker_heading(sanskrit: str) -> str | None:
    """The speaker named by a heading line in this verse, if any (the last one wins)."""
    found = None
    for line in sanskrit.split("\n"):
        match = _HEADING_LINE.match(line)
        if match:
            found = _SPEAKER_HEADINGS[match.group(1)]
    return found


def assign_speakers(records: list[dict]) -> None:
    """Set record["speaker"] on verse-ordered records: each heading's speaker carries forward."""
    current = None
    for record in records:
        current = speaker_heading(record["sanskrit"]) or current
        if current is None:
            raise ValueError(f"{record['verse_id']}: no speaker heading before this verse")
        record["speaker"] = current


def clean_record(
    raw: dict,
    field_map: dict[tuple[str, str], dict[str, str]],
    sources: dict[str, dict[str, str]],
    provenance: dict,
    scripture: str,
) -> dict:
    """Build one record of the output schema from one raw record."""
    return {
        "scripture": scripture,
        "verse_id": raw["_id"],
        "chapter": int(raw["chapter"]),
        "verse": int(raw["verse"]),
        "sanskrit": normalize_text(raw["slok"]),
        "transliteration": normalize_text(raw.get("transliteration") or ""),
        "texts": extract_texts(raw, field_map, sources),
        "provenance": dict(provenance),
    }


# In the source dataset, Adidevananda's field for BG8.2-8.28 holds Gambhirananda's translation, a
# second translation and Shankara's word gloss run together, each block starting "8.x". A translation
# with a second numbered block is several sources merged under one name, so it is dropped.
_SECOND_BLOCK = re.compile(r"\n\s*\n\s*\d+\.\d+")


def drop_merged_translations(records: list[dict]) -> list[str]:
    """Remove translations that hold more than one verse-numbered block. Returns "verse:contributor" ids."""
    dropped = []
    for record in records:
        keep = []
        for text in record["texts"]:
            if text["kind"] == "translation" and _SECOND_BLOCK.search(text["text"]):
                dropped.append(f"{record['verse_id']}:{text['contributor_key']}")
            else:
                keep.append(text)
        record["texts"] = keep
    return dropped


# The verse number a text opens with: "5.10 He who...", "।।5.10।। ...".
_LEADING_VERSE = re.compile(r"[\s।|]*(\d{1,2})\s*\.\s*\d")


def drop_misfiled_texts(records: list[dict]) -> list[str]:
    """Remove texts filed under the wrong verse. Returns "verse:contributor:field" ids.

    The source dataset put all of 5.10's translations and commentaries under 18.45. A translation that
    opens with another chapter's number gives such a record away; every text in that record numbered for
    another chapter is then dropped. A commentary alone doesn't count (one has a typo, "6.3" for 16.3)."""
    def misfiled(record: dict, text: dict) -> bool:
        match = _LEADING_VERSE.match(text["text"])
        return match is not None and int(match.group(1)) != record["chapter"]

    dropped = []
    for record in records:
        if any(t["kind"] == "translation" and misfiled(record, t) for t in record["texts"]):
            dropped += [f"{record['verse_id']}:{t['contributor_key']}:{t['field_type']}"
                        for t in record["texts"] if misfiled(record, t)]
            record["texts"] = [t for t in record["texts"] if not misfiled(record, t)]
    return dropped


def add_supplements(records: list[dict], supplements: dict[str, list[dict]], sources: dict[str, dict[str, str]]) -> int:
    """Add hand-checked translations (data/supplements/<contributor>_*.jsonl) to the records they belong to.
    Only for verses the source dataset lacks; the texts are added as they are. Returns how many were added."""
    by_id = {r["verse_id"]: r for r in records}
    added = 0
    for contributor_key, rows in sorted(supplements.items()):
        meta, entries = rows[0]["meta"], rows[1:]
        for entry in entries:
            record = by_id.get(entry["verse_id"])
            if record is None:
                raise ValueError(f"supplement {contributor_key}: unknown verse {entry['verse_id']}")
            record["texts"].append({
                "contributor_key": contributor_key,
                "author": f"{meta['translator']} ({meta['year']})",
                "field_type": "et",
                "kind": "translation",
                "language": "en",
                "text": normalize_text(entry["text"]),
                "is_placeholder": False,
                "license_status": sources[contributor_key]["status"],
                "qu_repairs": 0,
            })
            record["texts"].sort(key=lambda t: (t["contributor_key"], t["field_type"]))
            added += 1
    return added


def load_supplements(directory) -> dict[str, list[dict]]:
    """Read every <contributor>_*.jsonl in the supplements folder: a meta line, then one row per verse."""
    import json
    from pathlib import Path

    found: dict[str, list[dict]] = {}
    for path in sorted(Path(directory).glob("*.jsonl")):
        with path.open(encoding="utf-8") as f:
            found[path.stem.split("_")[0]] = [json.loads(line) for line in f if line.strip()]
    return found
