"""Mahabharata in Manmatha Nath Dutt's English translation (Calcutta, 1895-1905; public domain).

Text: the Itihasa corpus (Aralikatte et al., WAT 2021; Apache-2.0), in its original book-ordered
file (rahular/itihasa, gh-pages res/mahabharata.json): Dutt's translation shloka by shloka with
the Sanskrit of his edition. Dutt followed the Calcutta (vulgate) text, which numbers chapters
differently from the Pune Critical Edition that scholars cite and has about a fifth more verses.
Numbers: each line is matched, in order, to the numbered Sanskrit of the Critical Edition in
DharmicData (book, chapter, verse), the same way as the Ramayana (see dutt_ramayana). Verses of
the vulgate that the Critical Edition does not have match nothing and are left out.

Speaker: the Critical Edition marks where each speech begins ("bhīṣma uvāca", Bhishma said); a
verse belongs to the last speaker named in its chapter. The narrators (Vaishampayana, Sanjaya,
Sauti) are not given as speakers: their verses tell the story. Krishna's many names
(śrībhagavān, vāsudeva, keśava...) are all given as Krishna.

The Bhagavad Gita (Critical Edition 6.23-40) is left out: it is its own scripture here.
"""

import json
import re
import unicodedata
from pathlib import Path

from shloka.data.field_map import CLEARED
from shloka.data.sources.dutt_ramayana import _clean_english, align, normalize_sanskrit
from shloka.data.sources.records import make_record, withhold_biased
from shloka.scriptures import BY_KEY

AUTHOR = "Manmatha Nath Dutt"
KEY = "dutt"
PROVENANCE = {"source": "Itihasa corpus (rahular/itihasa, Apache-2.0): M.N. Dutt's Mahabharata",
              "numbering": "aligned to the Critical Edition Sanskrit in DharmicData (Mahabharata/Critical Edition)",
              "translator": AUTHOR, "year": "1895-1905",
              "license": "public domain (published 1895-1905; translator died 1912)"}
NOTE = ("Verse number from the Critical Edition, matched by the Sanskrit; Dutt translated the longer "
        "Calcutta text, so a translation may run into a neighbouring verse.")
GITA_CHAPTERS = (6, range(23, 41))
NARRATORS = {"vaishampayana", "samjaya", "sanjaya", "suta", "sauti", "ugrashravas", "lomaharshana"}
KRISHNA = {"shribhagavan", "bhagavan", "vasudeva", "krishna", "shrikrishna", "keshava", "janardana", "govinda",
           "madhava", "achyuta", "hari", "hrishikesha", "madhusudana", "devakiputra"}
# Names whose plain spelling differs from the transliteration, and speakers who are roles, not names.
SPELLING = {"bhishma": "Bhishma", "yudhishthira": "Yudhishthira", "dhritarashtra": "Dhritarashtra",
            "bhimasena": "Bhima", "ugrashravas": "Sauti", "ashvatthaman": "Ashvatthama", "drauni": "Ashvatthama",
            "maheshvara": "Shiva", "shri": "Shri", "yaksha": "the Yaksha", "brahmana": "a Brahmana",
            "brahmani": "a Brahmana woman", "rishi": "the sage", "muni": "the sage", "guru": "the teacher",
            "putra": "the son", "stri": "the woman", "deva": "a god", "devaduta": "the gods' messenger",
            "naga": "the serpent", "sarpa": "the serpent", "kita": "the worm", "jambuka": "the jackal",
            "gridhra": "the vulture", "shyena": "the hawk", "hamsa": "the swan", "vyadha": "the hunter",
            "shvashura": "the father-in-law", "siddha": "the Siddha", "gandharva": "the Gandharva",
            "pujani": "the bird Pujani", "satyaki": "Satyaki", "shakra": "Indra"}


def normalize(text: str) -> str:
    """Dutt's edition and the Critical Edition join words differently ("पार्थिवाश्च"/"पार्थिवाश च"):
    dropping viramas as well as spaces lets the two spellings meet."""
    return normalize_sanskrit(text).replace("्", "")


def _plain(name: str) -> str:
    """IAST -> plain spelling: 'bhīṣma' -> 'bhishma', 'kr̥ṣṇa' -> 'krishna', 'cyavana' -> 'chyavana'."""
    name = name.lower().replace("r̥", "ri").replace("ṛ", "ri").replace("ṁ", "m").replace("ṃ", "m")
    name = name.replace("ś", "sh").replace("ṣ", "sh").replace("c", "ch").replace("chh", "chh")
    return "".join(c for c in unicodedata.normalize("NFD", name) if not unicodedata.combining(c))


def speaker_name(line: str) -> str:
    """'bhīṣma uvāca' -> 'Bhishma'; narrators -> ''; any of Krishna's names -> 'Krishna'."""
    words = _plain(re.sub(r"\buvāca\b", "", line)).split()
    if not words:
        return ""
    # Sandhi before "uvāca" changes a final i/u + h to r and a final ī to y: 'gurur', 'draupady'.
    key = re.sub(r"(?<=[iu])r$", "", words[0])
    key = re.sub(r"y$", "i", key)
    if key in NARRATORS:
        return ""
    if key in KRISHNA:
        return "Krishna"
    if key in SPELLING:
        return SPELLING[key]
    return key.capitalize()


def load_numbered(folder: Path) -> tuple[list[tuple[tuple[int, int, int], str]], dict[tuple, str]]:
    """Critical Edition books -> ([((book, chapter, verse), normalized Sanskrit)] in order,
    {(book, chapter, verse): speaker})."""
    numbered, speakers = [], {}
    for path in sorted(folder.glob("MBh[0-9][0-9].json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        verses: dict[tuple, list[str]] = {}
        speaker, chapter = "", None
        for key, value in data.items():
            m = re.fullmatch(r"(\d\d)(\d{3})(\d{3})([a-z]?)", key)
            if not m:
                continue
            ref = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
            if ref[:2] != chapter:
                speaker, chapter = "", ref[:2]
            line = value["text"]["ud"].strip()
            if not m.group(4):
                if re.search(r"\buvāca\b", value["text"]["ur"]):
                    speaker = speaker_name(value["text"]["ur"].strip())
                continue
            verses.setdefault(ref, []).append(line)
            speakers.setdefault(ref, speaker)
        for ref, lines in verses.items():
            if ref[0] == GITA_CHAPTERS[0] and ref[1] in GITA_CHAPTERS[1]:
                continue
            numbered.append((ref, normalize(" ".join(lines))))
    return numbered, speakers


def load_dutt(path: Path) -> tuple[list[str], list[str]]:
    """The book-ordered Itihasa file -> (Sanskrit lines, English lines), one per shloka."""
    data = json.loads(path.read_text(encoding="utf-8"))
    sanskrit, english = [], []
    for volume in data.values():
        for chapter in volume:
            sanskrit += chapter["sn"]
            english += chapter["en"]
    return sanskrit, english


def build(itihasa_file: Path, critical_dir: Path) -> list[dict]:
    numbered, speakers = load_numbered(critical_dir)
    order = {ref: i for i, (ref, _) in enumerate(numbered)}
    sanskrit, english = load_dutt(itihasa_file)
    by_id: dict[tuple, dict] = {}
    for i, ref, _ in align(sanskrit, numbered, normalize=normalize, end_after_misses=None):
        entry = by_id.setdefault(ref, {"sanskrit": [], "english": []})
        entry["sanskrit"].append(sanskrit[i].strip())
        entry["english"].append(english[i].strip())
    scripture = BY_KEY["mahabharata"]
    records = []
    for ref in sorted(by_id, key=order.__getitem__):
        entry = by_id[ref]
        cleaned = [_clean_english(line) for line in entry["english"]]
        text = " ".join(t for t, _ in cleaned)
        if not text:
            continue
        edits = list(dict.fromkeys(e for _, es in cleaned for e in es))
        records.append(make_record(scripture, ref, text, author=AUTHOR, contributor_key=KEY,
                                   license_status=CLEARED, provenance=PROVENANCE, speaker=speakers.get(ref, ""),
                                   sanskrit="\n".join(entry["sanskrit"]), edits=edits, note=NOTE))
    return withhold_biased(records)
