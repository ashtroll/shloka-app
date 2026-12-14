"""Verse ids across scriptures: the registry, citations and the checks that read them."""

import pytest

from shloka.answer.citations import check_grounding, cited_ids, normalize_citations, uncited_claims
from shloka.scriptures import SCRIPTURES, make_id, named_verses, reference, scripture_of


def test_prefixes_are_unique_and_ids_round_trip():
    assert len({s.prefix for s in SCRIPTURES}) == len(SCRIPTURES)
    for s in SCRIPTURES:
        verse_id = make_id(s, *range(1, len(s.levels) + 1))
        assert scripture_of(verse_id) is s


def test_reference_reads_like_a_book_reference():
    assert reference("VR2.33.5") == "Valmiki Ramayana 2.33.5"
    assert reference("BG2.47") == "Bhagavad Gita 2.47"


@pytest.mark.parametrize("message, ids", [
    ("What does Katha Upanishad 1.2.3 mean?", ["KAU1.2.3"]),
    ("In Ramayana 2.33.5 the people grieve", ["VR2.33.5"]),
    ("Yoga sutra 1.2 says yoga stills the mind; compare Gita 6.35", ["YS1.2", "BG6.35"]),
    ("Isha Upanishad 1 is my favourite", ["ISU1"]),
])
def test_named_verses_across_scriptures(message, ids):
    assert named_verses(message) == ids


def test_citations_of_every_scripture_are_read_and_normalized():
    assert cited_ids("See [VR2.33.5] and [KAU1.2.3] and [BG2.47].") == ["VR2.33.5", "KAU1.2.3", "BG2.47"]
    assert normalize_citations("as (VR 2.33.5-6) says") == "as [VR2.33.5] [VR2.33.6] says"
    assert normalize_citations("KAU 1.2.3") == "[KAU1.2.3]"
    assert normalize_citations("BG 2.47") == "[BG2.47]"
    # The wrong number of parts for the scripture is left alone, not mangled.
    assert normalize_citations("VR 2.33") == "VR 2.33"


def test_a_cited_sentence_with_a_multi_part_id_is_not_split():
    reply = "The Upanishad says the Self is beyond the senses [KAU1.3.10]. What do you notice?"
    assert uncited_claims(reply) == []


def test_krishna_is_not_credited_with_other_scriptures():
    provided = {"KAU1.2.3": ["The good and the pleasant approach man."]}
    problems = check_grounding("Krishna says the good and the pleasant both approach us [KAU1.2.3].", provided)
    assert any("attributes KAU1.2.3 to Krishna" in p for p in problems)
    assert check_grounding("The Katha Upanishad says the good and the pleasant both approach us [KAU1.2.3].",
                           provided) == []
