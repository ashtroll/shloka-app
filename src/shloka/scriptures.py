"""The scriptures the guide can cite, each with its own dataset and verse-id prefix.

A verse id is a prefix and the verse's place in the text: "BG2.47" (chapter.verse),
"VR2.33.5" (kanda.sarga.shloka), "KAU1.2.3" (part.section.verse). The guide cites a verse as
the id in square brackets. Every dataset is built by its own script into
data/processed/<key>.jsonl with the same record layout as the Gita's.

Translations come from Indian translators within the tradition (md/LEGAL.md lists each source).
`searched_by_default`: whether the guide searches it for any message. Narrative texts (the
Ramayana's ~15,000 story verses) would crowd teaching verses out of everyday answers, so they
are searched only when the student names the text.
"""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Scripture:
    key: str                       # record["scripture"] and the dataset's file name
    prefix: str                    # verse-id prefix, upper-case letters
    title: str                     # "Bhagavad Gita"
    levels: tuple[str, ...]        # names of the numbers in an id: ("chapter", "verse")
    names: tuple[str, ...]         # how a student may name it, lower-case regex fragments
    searched_by_default: bool = True
    teacher_words: tuple[str, ...] = ()  # names whose "X says" is a claim about this text


SCRIPTURES: tuple[Scripture, ...] = (
    Scripture("bhagavad_gita", "BG", "Bhagavad Gita", ("chapter", "verse"),
              (r"(?:bhagavad\s+)?g[iī]t[aā]", r"bg"), teacher_words=("krishna", "kṛṣṇa", "the lord", "arjuna")),
    Scripture("isha_upanishad", "ISU", "Isha Upanishad", ("verse",),
              (r"[iī][sś]h?[aā]\s+upani[sṣ]h?ad", r"[iī][sś]h?[aā]v[aā]sya")),
    Scripture("kena_upanishad", "KEU", "Kena Upanishad", ("part", "verse"), (r"kena\s+upani[sṣ]h?ad",)),
    Scripture("katha_upanishad", "KAU", "Katha Upanishad", ("chapter", "section", "verse"),
              (r"ka[tṭ]h?a\s+upani[sṣ]h?ad", r"ka[tṭ]h?opani[sṣ]h?ad"), teacher_words=("yama", "nachiketa")),
    Scripture("mundaka_upanishad", "MUU", "Mundaka Upanishad", ("mundaka", "khanda", "verse"),
              (r"mu[nṇ][dḍ]aka(?:\s+upani[sṣ]h?ad)?", r"mu[nṇ][dḍ]akopani[sṣ]h?ad"), teacher_words=("angiras",)),
    Scripture("prashna_upanishad", "PRU", "Prashna Upanishad", ("question", "verse"),
              (r"pra[sś]h?na\s+upani[sṣ]h?ad", r"pra[sś]h?nopani[sṣ]h?ad"), teacher_words=("pippalada",)),
    Scripture("aitareya_upanishad", "AIU", "Aitareya Upanishad", ("chapter", "section", "verse"),
              (r"aitareya(?:\s+upani[sṣ]h?ad)?", r"aitareyopani[sṣ]h?ad")),
    Scripture("mandukya_upanishad", "MDU", "Mandukya Upanishad", ("verse",),
              (r"m[aā][nṇ][dḍ][uū]kya(?:\s+upani[sṣ]h?ad)?", r"m[aā][nṇ][dḍ][uū]kyopani[sṣ]h?ad")),
    Scripture("taittiriya_upanishad", "TAU", "Taittiriya Upanishad", ("valli", "anuvaka"),
              (r"tai?tt?[iī]r[iī]ya(?:\s+upani[sṣ]h?ad)?", r"tai?tt?[iī]r[iī]yopani[sṣ]h?ad"),
              teacher_words=("bhrigu",)),
    Scripture("chandogya_upanishad", "CHU", "Chandogya Upanishad", ("chapter", "section", "verse"),
              (r"chh?[aā]nd[oō]gya(?:\s+upani[sṣ]h?ad)?", r"chh?[aā]nd[oō]gyopani[sṣ]h?ad"),
              teacher_words=("uddalaka", "svetaketu", "shvetaketu", "sanatkumara", "prajapati")),
    Scripture("yoga_sutras", "YS", "Yoga Sutras of Patanjali", ("pada", "sutra"),
              (r"yoga\s+s[uū]tras?", r"patanjali"), teacher_words=("patanjali",)),
    Scripture("valmiki_ramayana", "VR", "Valmiki Ramayana", ("kanda", "sarga", "shloka"),
              (r"(?:valmiki\s+)?r[aā]m[aā]ya[nṇ]a?", r"valmiki"), searched_by_default=False,
              teacher_words=("rama", "sita", "valmiki", "hanuman", "lakshmana")),
    Scripture("mahabharata", "MB", "Mahabharata", ("book", "chapter", "verse"),
              (r"mah[aā]bh[aā]rata",), searched_by_default=False,
              teacher_words=("bhishma", "vidura", "yudhishthira", "vyasa", "draupadi")),
)

BY_KEY = {s.key: s for s in SCRIPTURES}
BY_PREFIX = {s.prefix: s for s in SCRIPTURES}

# Longest prefix first, so "KAU" is never read as "KA" + "U".
_PREFIXES = "|".join(sorted((s.prefix for s in SCRIPTURES), key=len, reverse=True))
# A verse id: prefix, then one to three numbers joined by dots.
VERSE_ID = re.compile(rf"\b({_PREFIXES})(\d{{1,3}}(?:\.\d{{1,3}}){{0,2}})\b")
ID_PATTERN = rf"(?:{_PREFIXES})\d{{1,3}}(?:\.\d{{1,3}}){{0,2}}"


def scripture_of(verse_id: str) -> Scripture | None:
    m = VERSE_ID.fullmatch(verse_id)
    return BY_PREFIX.get(m.group(1)) if m else None


def make_id(scripture: Scripture, *numbers: int) -> str:
    if len(numbers) != len(scripture.levels):
        raise ValueError(f"{scripture.title} ids have {len(scripture.levels)} numbers, got {numbers}")
    return scripture.prefix + ".".join(str(n) for n in numbers)


def reference(verse_id: str) -> str:
    """'VR2.33.5' -> 'Valmiki Ramayana 2.33.5', for people to read."""
    m = VERSE_ID.fullmatch(verse_id)
    if not m:
        return verse_id
    return f"{BY_PREFIX[m.group(1)].title} {m.group(2)}"


def named_verses(message: str) -> list[str]:
    """Verse references in a student's message: "Gita 4.13", "verse 9.32", "BG 2:47", "chapter 2 verse 47",
    "2.47", "Katha Upanishad 1.2.3", "Ramayana 2.33.5". Without a scripture's name the Gita is meant,
    and bare numbers count only when they are the whole message ("2.47?"), as they could be anything."""
    found: list[tuple[int, str]] = []
    for s in SCRIPTURES:
        names = "|".join(s.names + (s.prefix.lower(),))
        numbers = r"[.:]".join([r"(\d{1,3})"] * len(s.levels))
        for m in re.finditer(rf"\b(?:{names})[\s,]*(?:verse\s*|sutra\s*|sh?loka\s*)?{numbers}\b", message, re.I):
            found.append((m.start(), make_id(s, *(int(g) for g in m.groups()))))
    gita = BY_PREFIX["BG"]
    others = [s for s in scriptures_named(message) if s is not gita]
    for m in re.finditer(r"\b(?:verses?|sh?lokas?)\s*(\d{1,2})[.:](\d{1,3})\b(?![.:]\d)"
                         r"|\b(?:chapter|ch\.?|adhyaya?)\s*(\d{1,2})[\s,.:;-]*(?:and\s+)?"
                         r"(?:verses?|v\.?|sh?lokas?|text)\s*(?:number\s*|no\.?\s*)?(\d{1,3})\b"
                         r"|^\W*(\d{1,2})[.:](\d{1,3})\W*$", message, re.I):
        chapter, verse = (int(g) for g in m.groups() if g is not None)
        if m.group(3) and others:
            continue  # "Katha Upanishad chapter 1 verse 3" is not a Gita verse
        found.append((m.start(), make_id(gita, chapter, verse)))
    return list(dict.fromkeys(verse_id for _, verse_id in sorted(found)))  # in the order they were written


_ANY_UPANISHAD = re.compile(r"\bupani[sṣ]h?ads?\b", re.I)


def scriptures_named(message: str) -> list[Scripture]:
    """Scriptures a message mentions by name ("what does the Ramayana say about loyalty?").
    "The Upanishads" without naming one means all of them."""
    named = [s for s in SCRIPTURES if re.search(rf"\b(?:{'|'.join(s.names)})\b", message, re.I)]
    if _ANY_UPANISHAD.search(message) and not any(s.key.endswith("_upanishad") for s in named):
        named += [s for s in SCRIPTURES if s.key.endswith("_upanishad")]
    return named
