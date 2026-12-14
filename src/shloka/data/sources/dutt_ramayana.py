"""Valmiki Ramayana in Manmatha Nath Dutt's English translation (Calcutta, 1891-94; public domain).

Text: the Itihasa corpus (Aralikatte et al., WAT 2021; Apache-2.0), which holds Dutt's translation
shloka by shloka with the Sanskrit of his edition, in book order but without verse numbers.
Numbers: each Itihasa line is matched, in order, to the numbered Sanskrit of the Valmiki Ramayana
in DharmicData (ODbL; kanda, sarga, shloka). Dutt's edition differs a little from that one, so
matching is fuzzy: an exact first half-line anchors it, and between anchors the next line is the
best match among the next few numbered shlokas. Lines that match nothing are left out rather
than guessed. Shown Sanskrit is Dutt's own, so it always agrees with the translation.

Not used: the English in DharmicData (part of it was machine-written) and IIT Kanpur's site
(its robots.txt opts out of AI use).
"""

import difflib
import json
import re
from pathlib import Path

from shloka.data.field_map import CLEARED
from shloka.data.sources.records import make_record, withhold_biased
from shloka.scriptures import BY_KEY

AUTHOR = "Manmatha Nath Dutt"
KEY = "dutt"
PROVENANCE = {"source": "Itihasa corpus (rahular/itihasa, Apache-2.0): M.N. Dutt's Ramayana",
              "numbering": "aligned to DharmicData ValmikiRamayana Sanskrit (ODbL)",
              "translator": AUTHOR, "year": "1891-1894",
              "license": "public domain (published 1891-94; translator died 1912)"}
NOTE = ("Verse number matched by the Sanskrit; Dutt's edition sometimes joins or splits verses, so a "
        "translation may run into a neighbouring verse.")
WINDOW, WIDE_WINDOW, MIN_QUICK, MIN_RATIO = 25, 300, 0.75, 0.6
# The Itihasa files go on into the Mahabharata; this many unmatched lines in a row ends the Ramayana.
END_AFTER_MISSES = 300


def normalize_sanskrit(text: str) -> str:
    text = re.sub(r"[॥।|0-9०-९\-\s.,;:!?'\"()ॐ‌‍]", "", text)
    return text.replace("ं", "म्")  # anusvara and m-virama are spelling variants


def _first_half(text: str, normalize=normalize_sanskrit) -> str:
    return normalize(re.split(r"[।|]", text)[0])[:30]


def load_numbered(folder: Path) -> list[tuple[tuple[int, int, int], str]]:
    """DharmicData kanda files -> [((kanda, sarga, shloka), normalized Sanskrit)] in book order."""
    numbered = []
    for path in sorted(folder.glob("[1-7]_*.json")):
        kanda = int(path.name.split("_")[0])
        rows = json.loads(path.read_text(encoding="utf-8"))
        for row in sorted(rows, key=lambda r: (r["sarg"], r["shloka"])):
            numbered.append(((kanda, row["sarg"], row["shloka"]), normalize_sanskrit(row["text"])))
    return numbered


def align(lines: list[str], numbered: list[tuple[tuple[int, int, int], str]], *, normalize=normalize_sanskrit,
          end_after_misses: int | None = END_AFTER_MISSES, start: int = 0) -> list[tuple[int, tuple, float]]:
    """[(line index, (kanda, sarga, shloka), similarity)] for the lines that match, in order.
    numbered holds text already put through normalize. Lines before start are skipped;
    end_after_misses unmatched lines in a row end the alignment (None: never)."""
    anchors: dict[str, int] = {}
    for i, (_, text) in enumerate(numbered):
        anchors.setdefault(text[:30], i)
    out, position, misses = [], None, 0

    def best_in(lo: int, hi: int, text: str) -> tuple[float, int | None]:
        best = (0.0, None)
        for j in range(max(0, lo), min(len(numbered), hi)):
            q = difflib.SequenceMatcher(None, text, numbered[j][1], autojunk=False).quick_ratio()
            if q > best[0]:
                best = (q, j)
        return best

    for i, line in enumerate(lines):
        if i < start:
            continue
        if end_after_misses is not None and misses >= end_after_misses:
            break
        text = normalize(line)
        anchor = anchors.get(_first_half(line, normalize))
        # A repeated half-line ("thus spoke Rama") can anchor far away; trust a distant anchor
        # only after the alignment has lost its place.
        if anchor is not None and (position is None or misses >= 3 or abs(anchor - position) < 400):
            out.append((i, numbered[anchor][0], 1.0))
            position, misses = anchor + 1, 0
            continue
        if position is None:
            continue
        quick, j = best_in(position - 3, position + WINDOW, text)
        if quick < MIN_QUICK and misses >= 3:
            quick, j = best_in(position, position + WIDE_WINDOW, text)
        if j is not None and quick >= MIN_QUICK:
            ratio = difflib.SequenceMatcher(None, text, numbered[j][1], autojunk=False).ratio()
            if ratio >= MIN_RATIO:
                out.append((i, numbered[j][0], ratio))
                position, misses = j + 1, 0
                continue
        misses += 1
    return out


# Transcription errors in the Itihasa copy of Dutt's text; each fix is listed on its record.
FIXES = {"caste away": "cast away", "The caste Shachi": "The chaste Shachi"}


def _clean_english(line: str) -> tuple[str, list[str]]:
    """One Itihasa line: Dutt's translation, with his footnotes ("...the machine* drawn...
    *Meaning the mountain Mandara.") removed, since they are his notes, not the verse."""
    edits = []
    text = line.strip()
    body = re.split(r"\s\*+\s?(?=\S)", text, maxsplit=1)[0]
    if body != text:
        edits.append("translator's footnote removed")
    cleaned = re.sub(r"(?<=\S)\*+", "", body)
    if cleaned != body and not edits:
        edits.append("footnote marker removed")
    for wrong, right in FIXES.items():
        if wrong in cleaned:
            cleaned = cleaned.replace(wrong, right)
            edits.append(f"transcription {wrong!r} -> {right!r}")
    return re.sub(r"\s+", " ", cleaned).strip(), edits


def build(itihasa_dir: Path, dharmic_dir: Path) -> list[dict]:
    numbered = load_numbered(dharmic_dir)
    order = {ref: i for i, (ref, _) in enumerate(numbered)}
    by_id: dict[tuple, dict] = {}
    for split in ("train", "dev", "test"):
        sanskrit = (itihasa_dir / f"{split}.sn.csv").read_text(encoding="utf-8").split("\n")
        english = (itihasa_dir / f"{split}.en.csv").read_text(encoding="utf-8").split("\n")
        for i, ref, _ in align(sanskrit, numbered):
            entry = by_id.setdefault(ref, {"sanskrit": [], "english": []})
            entry["sanskrit"].append(sanskrit[i].strip())
            entry["english"].append(english[i].strip())
    scripture = BY_KEY["valmiki_ramayana"]
    records = []
    for ref in sorted(by_id, key=order.__getitem__):
        entry = by_id[ref]
        cleaned = [_clean_english(line) for line in entry["english"]]
        text = " ".join(t for t, _ in cleaned)
        edits = list(dict.fromkeys(e for _, es in cleaned for e in es))
        records.append(make_record(scripture, ref, text, author=AUTHOR, contributor_key=KEY,
                                   license_status=CLEARED, provenance=PROVENANCE,
                                   sanskrit="\n".join(entry["sanskrit"]), edits=edits, note=NOTE))
    return withhold_biased(records)
