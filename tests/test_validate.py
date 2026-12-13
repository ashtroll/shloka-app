"""Tests for shloka.data.validate."""

import pytest

from shloka.data.validate import (
    parse_verse_id,
    validate_clean_records,
    validate_raw_records,
    verse_sort_key,
)


def raw(verse_id="BG1.1", chapter=1, verse=1, slok="धर्मक्षेत्रे"):
    return {"_id": verse_id, "chapter": chapter, "verse": verse, "slok": slok}


def clean(verse_id="BG1.1", chapter=1, verse=1):
    return {
        "scripture": "bhagavad_gita",
        "verse_id": verse_id,
        "chapter": chapter,
        "verse": verse,
        "sanskrit": "धर्मक्षेत्रे",
        "transliteration": "dharmakṣetre",
        "speaker": "Dhritarashtra",
        "texts": [{
            "contributor_key": "siva", "author": "Swami Sivananda", "field_type": "et",
            "kind": "translation", "language": "en", "text": "1.1 Dhritarashtra said",
            "is_placeholder": False, "license_status": "unverified", "qu_repairs": 0,
        }],
        "provenance": {"dataset_id": "x"},
    }


# --- parse_verse_id / verse_sort_key ---

def test_parse_good_id():
    assert parse_verse_id("BG2.47") == (2, 47)


@pytest.mark.parametrize("bad", ["2.47", "BG247", "", "BG2.", "bg2.47", None])
def test_parse_bad_ids(bad):
    with pytest.raises(ValueError):
        parse_verse_id(bad)


def test_sort_key_orders_numerically():
    ids = ["BG2.10", "BG2.9", "BG10.1", "BG1.1"]
    assert sorted(ids, key=verse_sort_key) == ["BG1.1", "BG2.9", "BG2.10", "BG10.1"]


# --- validate_raw_records ---

def test_valid_raw_record_has_no_problems():
    assert validate_raw_records([raw()], expected_count=1) == []


def test_missing_key_reported():
    record = raw()
    del record["slok"]
    [problem] = validate_raw_records([record], expected_count=1)
    assert "missing keys ['slok']" in problem


def test_empty_slok_reported():
    [problem] = validate_raw_records([raw(slok="   ")], expected_count=1)
    assert "'slok' is empty" in problem


def test_id_mismatch_reported():
    [problem] = validate_raw_records([raw(verse_id="BG1.2")], expected_count=1)
    assert "id says 1.2 but fields say 1.1" in problem


def test_chapter_out_of_range_reported():
    problems = validate_raw_records([raw(verse_id="BG19.1", chapter=19)], expected_count=1)
    assert any("outside 1-18" in p for p in problems)


def test_duplicates_reported():
    problems = validate_raw_records([raw(), raw()], expected_count=2)
    assert any("duplicate _id 'BG1.1'" in p for p in problems)
    assert any("duplicate chapter/verse 1.1" in p for p in problems)


def test_wrong_count_reported():
    [problem] = validate_raw_records([raw()], expected_count=2)
    assert "expected 2 records, found 1" in problem


def test_chapter_counts_checked():
    problems = validate_raw_records([raw()], expected_count=1, expected_chapter_counts={1: 1, 2: 1})
    assert problems == ["chapter 2: expected 1 verses, found 0"]


# --- validate_clean_records ---

def test_valid_clean_records_have_no_problems():
    assert validate_clean_records([clean(), clean("BG1.2", 1, 2)]) == []


def test_clean_wrong_type_reported():
    record = clean()
    record["chapter"] = "1"
    assert any("'chapter' should be int" in p for p in validate_clean_records([record]))


def test_clean_empty_author_reported():
    record = clean()
    record["texts"][0]["author"] = " "
    assert any("empty author" in p for p in validate_clean_records([record]))


def test_clean_unknown_license_status_reported():
    record = clean()
    record["texts"][0]["license_status"] = "probably fine"
    assert any("unknown license_status" in p for p in validate_clean_records([record]))


def test_clean_order_checked():
    problems = validate_clean_records([clean("BG1.2", 1, 2), clean()])
    assert "records are not in verse order" in problems
