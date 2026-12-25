"""Tests for shloka.data.clean."""

import unicodedata

from shloka.data.clean import clean_record, extract_texts, is_placeholder, normalize_text

FIELD_MAP = {
    ("siva", "et"): {"kind": "translation", "language": "en"},
    ("sankar", "sc"): {"kind": "commentary", "language": "sa"},
}
SOURCES = {"siva": {"status": "unverified"}, "prabhu": {"status": "restricted"}}


# --- normalize_text ---

def test_nfc_makes_decomposed_and_composed_equal():
    composed = "क़"  # क़ as one code point; NFC turns both spellings into the same canonical form
    decomposed = unicodedata.normalize("NFD", composed)
    assert composed != decomposed
    assert normalize_text(composed) == normalize_text(decomposed)


def test_line_breaks_survive_and_crlf_becomes_lf():
    assert normalize_text("line one\r\nline two") == "line one\nline two"


def test_spaces_tabs_and_nbsp_collapse():
    assert normalize_text("  a  \t b  c  ") == "a b c"


def test_wording_is_not_changed():
    text = "2.47 Thy right is to work only, but never with its fruits;"
    assert normalize_text(text) == text


# --- is_placeholder ---

def test_placeholder_detected():
    assert is_placeholder("।।2.30।।Sri Jayatirtha did not comment on this sloka.")
    assert is_placeholder("13.1 Swami Gambhirananda has not translated this sloka.")
    assert is_placeholder("10.30. No such translation is available for this sloka.")
    assert is_placeholder("13.1 There is no such translation for this sloka.")


def test_real_text_is_not_placeholder():
    assert not is_placeholder("2.47 Your right is for action alone, never for the results.")


def test_long_text_mentioning_phrase_is_not_placeholder():
    assert not is_placeholder("Some commentators did not comment on this, but " + "x" * 500)


# --- extract_texts ---

RECORD = {
    "_id": "BG2.47", "chapter": 2, "verse": 47, "slok": "कर्मण्येवाधिकारस्ते", "transliteration": "karmaṇy",
    "siva": {"author": "Swami Sivananda", "et": "2.47 Thy right is to work only", "zz": "mystery"},
    "sankar": {"author": "Sri Shankaracharya", "sc": "।।2.47।। कर्मण्येव", "et": "   "},
    "prabhu": {"et": "You have a right"},
}


def test_extract_texts_order_labels_and_skips():
    texts = extract_texts(RECORD, FIELD_MAP, SOURCES)
    assert [(t["contributor_key"], t["field_type"]) for t in texts] == [
        ("prabhu", "et"), ("sankar", "sc"), ("siva", "et"), ("siva", "zz"),
    ]  # sankar.et is blank, so skipped


def test_unmapped_field_is_unknown_not_guessed():
    texts = extract_texts(RECORD, FIELD_MAP, SOURCES)
    zz = next(t for t in texts if t["field_type"] == "zz")
    assert (zz["kind"], zz["language"]) == ("unknown", "unknown")


def test_missing_author_becomes_unknown_and_license_comes_from_sources():
    texts = extract_texts(RECORD, FIELD_MAP, SOURCES)
    prabhu = next(t for t in texts if t["contributor_key"] == "prabhu")
    assert prabhu["author"] == "Unknown"
    assert prabhu["license_status"] == "restricted"
    sankar = next(t for t in texts if t["contributor_key"] == "sankar")
    assert sankar["license_status"] == "unverified"  # not in SOURCES -> unverified by default


# --- clean_record ---

def test_clean_record_schema():
    out = clean_record(RECORD, FIELD_MAP, SOURCES, {"dataset_id": "x"}, "bhagavad_gita")
    assert out["scripture"] == "bhagavad_gita"
    assert out["verse_id"] == "BG2.47"
    assert (out["chapter"], out["verse"]) == (2, 47)
    assert out["sanskrit"] == "कर्मण्येवाधिकारस्ते"
    assert out["transliteration"] == "karmaṇy"
    assert out["provenance"] == {"dataset_id": "x"}
    assert len(out["texts"]) == 4


def test_missing_transliteration_becomes_empty_string():
    record = {k: v for k, v in RECORD.items() if k != "transliteration"}
    out = clean_record(record, FIELD_MAP, SOURCES, {}, "bhagavad_gita")
    assert out["transliteration"] == ""
