"""Patanjali's Yoga Sutras in Swami Vivekananda's translation, from "Raja-Yoga" (New York, 1896;
public domain), as transcribed on Wikisource in The Complete Works of Swami Vivekananda, vol. 1.

Layout per sutra: the Sanskrit ending in ॥N॥, then "N. <translation>", then Vivekananda's
commentary (not used: only his translation of the sutra is).
"""

import re
from pathlib import Path

from shloka.data.field_map import CLEARED
from shloka.data.sources.records import make_record, withhold_biased
from shloka.scriptures import BY_KEY

AUTHOR = "Swami Vivekananda"
KEY = "vivekananda"
PROVENANCE = {"source": "Wikisource: The Complete Works of Swami Vivekananda/Volume 1/Raja-Yoga "
                        "(Patanjali's Yoga Aphorisms, chapters I-IV)",
              "translator": AUTHOR, "year": 1896, "license": "public domain (published 1896; translator died 1902)"}
# Wikisource is open to anyone's edits. Every sutra line was compared with the first transcription
# (2007, pada*.first.wiki): all differences are diacritics, typo fixes and lines the first copy cut
# short, except one anonymous 2010 edit that replaced Vivekananda's words in 1.3.
FIXES = {
    "YS1.3": ("(After all waves have finished. This is nothing to take with concentration)the seer",
              "(the time of concentration) the seer",
              "restored Vivekananda's words, replaced by an anonymous Wikisource edit in 2010"),
}
# An editor's note on another reading, not part of the translation.
_EDITOR_NOTE = re.compile(r"\s*There is another reading.*$")
# Reviewed bias-check matches that are the scripture's own words, with the reason.
REVIEWED = {
    "YS2.31": "'caste' renders jāti, which is in the Sanskrit; the sutra says the great vows hold "
              "for everyone, unbroken by birth, place or time",
}
_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_SUTRA = re.compile(r"^(?P<sanskrit>[^\n]*?)\s*॥\s*(?P<n>[०-९0-9]+)\s*॥\s*\n\s*\n\s*(?P<m>\d+)\.\s+(?P<text>[^\n]+)", re.M)


def _plain(wikitext: str) -> str:
    text = re.sub(r"'''?", "", wikitext)
    text = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", text)
    text = text.replace("&mdash;", "—").replace("&ndash;", "–").replace("&nbsp;", " ")
    return re.sub(r"<[^>]+>", "", text)


def parse(folder: Path) -> list[dict]:
    scripture = BY_KEY["yoga_sutras"]
    records = []
    for pada in range(1, 5):
        text = _plain((folder / f"pada{pada}.wiki").read_text(encoding="utf-8"))
        for m in _SUTRA.finditer(text):
            n = int(m.group("n").translate(_DEVANAGARI_DIGITS))
            if n != int(m.group("m")):
                continue  # the Sanskrit and the English disagree on the number: leave it out
            verse_id, edits = f"YS{pada}.{n}", []
            translation = m.group("text").strip()
            if verse_id in FIXES:
                wrong, right, why = FIXES[verse_id]
                if wrong in translation:
                    translation = translation.replace(wrong, right)
                    edits.append(why)
            without_note = _EDITOR_NOTE.sub("", translation)
            if without_note != translation:
                translation, edits = without_note, edits + ["editor's note on another reading removed"]
            records.append(make_record(scripture, (pada, n), translation, author=AUTHOR,
                                       contributor_key=KEY, license_status=CLEARED, provenance=PROVENANCE,
                                       sanskrit=m.group("sanskrit").strip(), edits=edits))
    return withhold_biased(records, reviewed=REVIEWED)
