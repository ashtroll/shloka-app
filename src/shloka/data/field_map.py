"""What each contributor field in the source dataset actually contains, and whether we may show it.

Decided from reading real samples (see inspect_fields.py), not from the field names:
the same sub-key means different things for different contributors. For example
`et` is a verse translation for Swami Sivananda but an English rendering of the
commentary for Sri Shankaracharya, and `ec` is word-by-word meanings for Sivananda
but the purport for Prabhupada. So the map is keyed by (contributor, sub-key).
"""

# Top-level fields that are not contributor objects.
CORE_FIELDS = frozenset({"_id", "chapter", "verse", "slok", "transliteration"})

# Kinds of text.
TRANSLATION = "translation"        # a rendering of the verse itself
COMMENTARY = "commentary"          # explanation of the verse
WORD_MEANINGS = "word_meanings"    # word-by-word Sanskrit -> meaning
UNKNOWN = "unknown"                # never guessed: anything not listed below

FIELD_MAP: dict[tuple[str, str], dict[str, str]] = {
    # English verse translations
    ("siva", "et"): {"kind": TRANSLATION, "language": "en"},
    ("purohit", "et"): {"kind": TRANSLATION, "language": "en"},
    ("san", "et"): {"kind": TRANSLATION, "language": "en"},
    ("adi", "et"): {"kind": TRANSLATION, "language": "en"},
    ("gambir", "et"): {"kind": TRANSLATION, "language": "en"},
    ("prabhu", "et"): {"kind": TRANSLATION, "language": "en"},
    # Hindi verse translations
    ("tej", "ht"): {"kind": TRANSLATION, "language": "hi"},
    ("rams", "ht"): {"kind": TRANSLATION, "language": "hi"},
    # Word-by-word meanings
    ("siva", "ec"): {"kind": WORD_MEANINGS, "language": "en"},
    # English commentaries
    ("prabhu", "ec"): {"kind": COMMENTARY, "language": "en"},
    ("sankar", "et"): {"kind": COMMENTARY, "language": "en"},
    ("raman", "et"): {"kind": COMMENTARY, "language": "en"},
    ("abhinav", "et"): {"kind": COMMENTARY, "language": "en"},
    # Hindi commentaries
    ("chinmay", "hc"): {"kind": COMMENTARY, "language": "hi"},
    ("rams", "hc"): {"kind": COMMENTARY, "language": "hi"},
    ("sankar", "ht"): {"kind": COMMENTARY, "language": "hi"},
    # Classical Sanskrit commentaries
    **{
        (key, "sc"): {"kind": COMMENTARY, "language": "sa"}
        for key in (
            "sankar", "raman", "abhinav", "anand", "dhan", "jaya", "madhav",
            "ms", "neel", "puru", "srid", "vallabh", "venkat",
        )
    },
}

# --- Source and license register ---
# Status values:
#   "unverified" - not yet checked; may be used internally (search, evaluation), never shown publicly
#   "restricted" - known rights holder that guards the text; never shown without written permission
#   "cleared"    - permission or public-domain status confirmed and recorded in `note`
# Nothing is "cleared" yet. Clearing is a human task (see md/STRATEGY.md §8).
UNVERIFIED = "unverified"
RESTRICTED = "restricted"
CLEARED = "cleared"

SOURCES: dict[str, dict[str, str]] = {
    "prabhu": {
        "status": RESTRICTED,
        "note": "Bhagavad-gita As It Is; Bhaktivedanta Book Trust holds the copyright.",
    },
    "siva": {"status": UNVERIFIED, "note": "Swami Sivananda; check Divine Life Society terms."},
    "purohit": {"status": UNVERIFIED, "note": "Shri Purohit Swami (1935); possibly public domain, confirm per country."},
    "san": {"status": UNVERIFIED, "note": "Dr. S. Sankaranarayan; modern translation."},
    "adi": {"status": UNVERIFIED, "note": "Swami Adidevananda (Ramanuja's Gita Bhashya translation); Ramakrishna Math."},
    "gambir": {"status": UNVERIFIED, "note": "Swami Gambhirananda; Advaita Ashrama."},
    "tej": {"status": UNVERIFIED, "note": "Swami Tejomayananda; Chinmaya Mission."},
    "chinmay": {"status": UNVERIFIED, "note": "Swami Chinmayananda; Chinmaya Mission."},
    "rams": {"status": UNVERIFIED, "note": "Swami Ramsukhdas (Sadhak Sanjivani); Gita Press."},
    "telang": {"status": CLEARED, "note": "K.T. Telang, Sacred Books of the East vol. 8 (1882); public domain. Fills verses with no usable English translation (data/supplements/)."},
    "paramananda": {"status": CLEARED, "note": "Swami Paramananda, The Upanishads (1919); public domain (Gutenberg 3283)."},
    "vivekananda": {"status": CLEARED, "note": "Swami Vivekananda, Raja-Yoga (1896): Yoga Sutras; public domain."},
    "dutt": {"status": CLEARED, "note": "Manmatha Nath Dutt, Valmiki Ramayana (1891-94) and Mahabharata (1895-1905); public domain, via the Itihasa corpus."},
    "sitarama": {"status": CLEARED, "note": "S. Sitarama Sastri, The Upanishads and Sri Sankara's Commentary (Madras, 1898-1906): Mundaka, Prashna, Aitareya; public domain, transcribed from scans (data/transcriptions/)."},
    "dvivedi": {"status": CLEARED, "note": "Manilal N. Dvivedi, The Mandukyopanishad with Gaudapada's Karikas (Bombay: Tookaram Tatya, 1894); public domain, transcribed from a scan (data/transcriptions/)."},
    "sharvananda": {"status": UNVERIFIED, "note": "Swami Sharvananda (1885-1970), Upanishad Series (Madras: Ramakrishna Math, 1921): Taittiriya. Public domain in the US (published before 1931); in India copyright runs to the end of 2030 (life + 60), see md/LEGAL.md. Transcribed from scans (data/transcriptions/)."},
    "jha": {"status": CLEARED, "note": "Ganganatha Jha (1872-1941), The Chhandogya Upanishad with Sri Sankara's Commentary (Madras: V.C. Seshacharri, 1899-1923); public domain (translator died 1941, editions before 1931). Transcribed from scans (data/transcriptions/)."},
    "sankar": {"status": UNVERIFIED, "note": "Sanskrit text is classical; English/Hindi renderings have unknown translators."},
    "raman": {"status": UNVERIFIED, "note": "Sanskrit text is classical; English rendering has an unknown translator."},
    "abhinav": {"status": UNVERIFIED, "note": "Sanskrit text is classical; English rendering has an unknown translator."},
    **{
        key: {"status": UNVERIFIED, "note": "Classical Sanskrit commentary; confirm the digital edition."}
        for key in ("anand", "dhan", "jaya", "madhav", "ms", "neel", "puru", "srid", "vallabh", "venkat")
    },
}
