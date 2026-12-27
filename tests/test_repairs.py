"""Tests for shloka.data.repairs and its use in cleaning."""

from shloka.data.clean import extract_texts
from shloka.data.repairs import EB_REPAIRS, QU_REPAIRS, REPAIRS, TYPO_REPAIRS, repair_words


def test_repairs_real_damaged_sentence():
    # Adidevananda 6.6 as it appears in the source
    text = "The mind is the friend of him by whom the mind has been conered."
    assert repair_words(text) == ("The mind is the friend of him by whom the mind has been conquered.", 1)


def test_keeps_capitalisation_and_counts():
    assert repair_words("Eanimity is Yoga; the alities are three.") == (
        "Equanimity is Yoga; the qualities are three.", 2)


def test_only_whole_words_are_repaired():
    # "realities" contains "alities" but is a real word: must not change
    assert repair_words("realities and ideal") == ("realities and ideal", 0)


def test_every_repair_puts_back_exactly_the_missing_letters():
    for letters, table in (("qu", QU_REPAIRS), ("eb", EB_REPAIRS)):
        for damaged, fixed in table.items():
            assert fixed.replace(letters, "", 1) == damaged, damaged
    assert len(REPAIRS) == len(QU_REPAIRS) + len(EB_REPAIRS) + len(TYPO_REPAIRS), "a word is in two tables"


def test_the_missing_eb_and_typing_errors_are_repaired():
    # Adidevananda 2.51 and 6.39, Sivananda 5.27 as they appear in the source
    assert repair_words("freed from the bondage of rirth") == ("freed from the bondage of rebirth", 1)
    assert repair_words("no other remover of this doubt thanYou.") == ("no other remover of this doubt than You.", 1)
    assert repair_words("fixing the gaze between the eyrow, ealising the breaths") == (
        "fixing the gaze between the eyebrow, equalising the breaths", 2)


def test_real_words_in_the_wrong_place_are_repaired_as_phrases():
    # Adidevananda 2.62; "form" is right elsewhere, so the word alone must not change
    assert repair_words("there arises attachment to them; form attachment arises desire") == (
        "there arises attachment to them; from attachment arises desire", 1)
    assert repair_words("Your infinite form on all sides") == ("Your infinite form on all sides", 0)
    # Adidevananda 2.30, found because the guide kept correcting it in its quotations
    assert repair_words("it is not fit for you to feet grief for any being") == (
        "it is not fit for you to feel grief for any being", 1)


def test_only_english_texts_are_repaired():
    record = {"_id": "BG1.1", "x": {"author": "A", "et": "eal vision", "ht": "eal"}}
    field_map = {("x", "et"): {"kind": "translation", "language": "en"},
                 ("x", "ht"): {"kind": "translation", "language": "hi"}}
    texts = {t["field_type"]: t for t in extract_texts(record, field_map, {})}
    assert (texts["et"]["text"], texts["et"]["qu_repairs"]) == ("equal vision", 1)
    assert (texts["ht"]["text"], texts["ht"]["qu_repairs"]) == ("eal", 0)
