"""Upanishads in S. Sitarama Sastri's translation, from "The Upanishads and Sri Sankara's
Commentary" (Madras: V.C. Seshacharri; vol. 1 1898, reprinted 1906). Public domain.

The books exist only as scans, and their OCR text is noisy (Sanskrit read as Latin letters,
"tbe" for "the", verses run into Shankara's commentary). So each Upanishad is transcribed once,
verse by verse, into data/transcriptions/sitarama_sastri_<name>.jsonl, from two scans of
different editions on archive.org, each word checked against both. Only the translation of
each verse is used, not the commentary. Where the two editions differ, the later one is followed;
where a reading needed a judgment, the record carries a note saying what was decided and why.
"""

import json
from pathlib import Path

from shloka.data.field_map import CLEARED
from shloka.data.sources.records import make_record, withhold_biased
from shloka.scriptures import BY_KEY

AUTHOR = "S. Sitarama Sastri"
KEY = "sitarama"
# name in the transcription file -> (scripture key, archive.org scans it was read from)
BOOKS = {
    "mundaka": ("mundaka_upanishad", ["UpanishadsAndSriSankarasCommentaryVol.1 (1906 reprint)",
                                      "in.ernet.dli.2015.283832 (1898)"]),
    "prashna": ("prashna_upanishad", ["kathaandprasnaup029591mbp (1928 reprint)", "in.ernet.dli.2015.214720 (1928)",
                                      "in.ernet.dli.2015.247598 (1923)"]),
}


def _provenance(scans: list[str]) -> dict:
    return {"source": "The Upanishads and Sri Sankara's Commentary (Madras: V.C. Seshacharri)",
            "transcribed_from": [f"archive.org/details/{s.split(' ')[0]}" for s in scans],
            "translator": AUTHOR, "year": "1898-1901; reprinted to 1928",
            "license": "public domain (first published in India 1898-1901)"}


def parse(folder: Path) -> list[dict]:
    records = []
    for name, (key, scans) in BOOKS.items():
        path = folder / f"sitarama_sastri_{name}.jsonl"
        for line in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            records.append(make_record(BY_KEY[key], tuple(row["ref"]), row["text"], author=AUTHOR,
                                       contributor_key=KEY, license_status=CLEARED,
                                       provenance=_provenance(scans), note=row.get("note")))
    return withhold_biased(records)
