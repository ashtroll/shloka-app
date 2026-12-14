"""Upanishads transcribed from scans of Indian translations:

- S. Sitarama Sastri, "The Upanishads and Sri Sankara's Commentary" (Madras: V.C. Seshacharri;
  vol. 1 1898, reprinted 1906; vol. 5 1901): Mundaka, Prashna and Aitareya. Public domain.
- Manilal N. Dvivedi, "The Mandukyopanishad with Gaudapada's Karikas and the Bhashya of Sankara"
  (Bombay: Tookaram Tatya, for the Bombay Theosophical Publication Fund, 1894): Mandukya. Public domain.
- Swami Sharvananda, Upanishad Series (Madras: Ramakrishna Math): Taittiriya (1921). Only his
  "English Rendering" of each section is used, not the word-for-word gloss or the comments.

The books exist only as scans, and their OCR text is noisy (Sanskrit read as Latin letters,
"tbe" for "the", verses run into Shankara's commentary). So each Upanishad is transcribed once,
verse by verse, into data/transcriptions/sitarama_sastri_<name>.jsonl, from two scans of
different editions on archive.org, each word checked against both. Only the translation of
each verse is used, not the commentary. Where the two editions differ, the later one is followed;
where a reading needed a judgment, the record carries a note saying what was decided and why.
"""

import json
from pathlib import Path

from shloka.data.field_map import SOURCES
from shloka.data.sources.records import make_record, withhold_biased
from shloka.scriptures import BY_KEY

SITARAMA = {"author": "S. Sitarama Sastri", "key": "sitarama",
            "source": "The Upanishads and Sri Sankara's Commentary (Madras: V.C. Seshacharri)",
            "year": "1898-1901; reprinted to 1928",
            "license": "public domain (first published in India 1898-1901)"}
DVIVEDI = {"author": "Manilal N. Dvivedi", "key": "dvivedi",
           "source": "The Mandukyopanishad with Gaudapada's Karikas and the Bhashya of Sankara (Bombay: Tookaram Tatya)",
           "year": "1894", "license": "public domain (published in India 1894; translator died 1898)"}
SHARVANANDA = {"author": "Swami Sharvananda", "key": "sharvananda",
               "source": "Upanishad Series (Madras: Ramakrishna Math)", "year": "1921",
               "license": "public domain in the US (published 1921); see md/LEGAL.md for India"}
JHA = {"author": "Ganganatha Jha", "key": "jha",
       "source": "The Chhandogya Upanishad, with Sri Sankara's Commentary (Madras: V.C. Seshacharri)",
       "year": "1899 (vol. 3); 1923 reprint (vol. 4)",
       "license": "public domain (published in India 1899-1923; translator died 1941)"}

# transcription file -> (translator, scripture key, archive.org scans it was read from)
BOOKS = {
    "sitarama_sastri_mundaka": (SITARAMA, "mundaka_upanishad",
                                ["UpanishadsAndSriSankarasCommentaryVol.1 (1906 reprint)",
                                 "in.ernet.dli.2015.283832 (1898)"]),
    "sitarama_sastri_prashna": (SITARAMA, "prashna_upanishad",
                                ["kathaandprasnaup029591mbp (1928 reprint)", "in.ernet.dli.2015.214720 (1928)",
                                 "in.ernet.dli.2015.247598 (1923)"]),
    "sitarama_sastri_aitareya": (SITARAMA, "aitareya_upanishad",
                                 ["in.ernet.dli.2015.47354 (1901)", "in.ernet.dli.2015.195519 (1901)"]),
    "dvivedi_mandukya": (DVIVEDI, "mandukya_upanishad", ["mandukyopanisha00agoog (1894)"]),
    "sharvananda_taittiriya": (SHARVANANDA, "taittiriya_upanishad",
                               ["hsba_taittiriya-upanishad-translated-with-notes-by-swami-sharvananda (1921)",
                                "taittiriya_upanishad (1921)"]),
    "jha_chandogya": (JHA, "chandogya_upanishad",
                      ["UpanishadsAndSriSankarasCommentaryVol.3 (vol. 3)",
                       "ChandogyaUpanishadWithShankaraBhashya-EnglishTranslationPart1 (vol. 3, Madras reprint)",
                       "in.ernet.dli.2015.106211 (vol. 3)", "in.ernet.dli.2015.99618 (vol. 3, 1899)",
                       "ChandogyaUpanishadWithShankaraBhashya-EnglishTranslationPart2 (vol. 4, Madras reprint)",
                       "in.ernet.dli.2015.106212 (vol. 4)", "in.ernet.dli.2015.195978 (vol. 4, 1923)"]),
}


def _provenance(who: dict, scans: list[str]) -> dict:
    return {"source": who["source"],
            "transcribed_from": [f"archive.org/details/{s.split(' ')[0]}" for s in scans],
            "translator": who["author"], "year": who["year"], "license": who["license"]}


def parse(folder: Path) -> list[dict]:
    records = []
    for name, (who, key, scans) in BOOKS.items():
        path = folder / f"{name}.jsonl"
        for line in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            records.append(make_record(BY_KEY[key], tuple(row["ref"]), row["text"], author=who["author"],
                                       contributor_key=who["key"], license_status=SOURCES[who["key"]]["status"],
                                       provenance=_provenance(who, scans), note=row.get("note")))
    return withhold_biased(records)
