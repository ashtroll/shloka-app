"""Tests for shloka.data.repairs and its use in cleaning."""

from shloka.data.clean import extract_texts
from shloka.data.repairs import QU_REPAIRS, repair_missing_qu


def test_repairs_real_damaged_sentence():
    # Adidevananda 6.6 as it appears in the source
    text = "The mind is the friend of him by whom the mind has been conered."
    assert repair_missing_qu(text) == ("The mind is the friend of him by whom the mind has been conquered.", 1)


def test_keeps_capitalisation_and_counts():
    assert repair_missing_qu("Eanimity is Yoga; the alities are three.") == (
        "Equanimity is Yoga; the qualities are three.", 2)


def test_only_whole_words_are_repaired():
    # "realities" contains "alities" but is a real word: must not change
    assert repair_missing_qu("realities and ideal") == ("realities and ideal", 0)


def test_every_repair_inserts_exactly_qu():
    for damaged, fixed in QU_REPAIRS.items():
        assert fixed.replace("qu", "", 1) == damaged, damaged


def test_only_english_texts_are_repaired():
    record = {"_id": "BG1.1", "x": {"author": "A", "et": "eal vision", "ht": "eal"}}
    field_map = {("x", "et"): {"kind": "translation", "language": "en"},
                 ("x", "ht"): {"kind": "translation", "language": "hi"}}
    texts = {t["field_type"]: t for t in extract_texts(record, field_map, {})}
    assert (texts["et"]["text"], texts["et"]["qu_repairs"]) == ("equal vision", 1)
    assert (texts["ht"]["text"], texts["ht"]["qu_repairs"]) == ("eal", 0)
