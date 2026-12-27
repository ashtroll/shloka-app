"""Verse ids across scriptures: the registry, citations and the checks that read them."""

import json
from pathlib import Path

import pytest

from shloka.answer.citations import check_grounding, cited_ids, normalize_citations, uncited_claims
from shloka.answer.prompt import format_verses
from shloka.answer.service import AnswerService
from shloka.data.sources.records import make_record, withhold_biased
from shloka.scriptures import BY_KEY, SCRIPTURES, make_id, named_verses, reference, scripture_of
from tests.test_answer_service import RECORDS, fake_search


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
    ("What does Bhishma say in Mahabharata 12.110.10?", ["MB12.110.10"]),
    ("What does chapter 2 verse 47 mean?", ["BG2.47"]),
    ("Gita chapter 4, shloka 13 and Gita 9.32", ["BG4.13", "BG9.32"]),
    ("explain Ch. 18 verse no. 66 please", ["BG18.66"]),
    ("2.47?", ["BG2.47"]),
    ("Gita shloka 2.47", ["BG2.47"]),
    # numbers that are not verses
    ("My GPA dropped from 3.41 to 2.47", []),
    ("I woke at 2:47 again", []),
    ("I am in chapter 2 of my life", []),
    ("Katha Upanishad chapter 1 verse 3", []),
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


def test_krishna_may_be_credited_with_mahabharata_verses_he_speaks_and_others_must_name_their_speaker():
    provided = {"MB5.39.57": ["That should not be done to others which is against the interest of one's self."],
                "MB6.3.1": ["Some verse Krishna speaks."]}
    speakers = {"MB5.39.57": "Vidura", "MB6.3.1": "Krishna"}
    assert not any("attributes" in p for p in check_grounding("Krishna tells him to act [MB6.3.1].", provided, speakers))
    problems = check_grounding("Krishna says do not harm others [MB5.39.57].", provided, speakers)
    assert any("attributes MB5.39.57 to Krishna" in p for p in problems)
    assert any("spoken by Vidura" in p for p in problems)
    assert check_grounding("In the Mahabharata, Vidura says not to do to others what hurts you [MB5.39.57].",
                           provided, speakers) == []


@pytest.mark.parametrize("line, name", [
    ("bhīṣma uvāca", "Bhishma"), ("śrībhagavān uvāca", "Krishna"), ("vāsudeva uvāca", "Krishna"),
    ("draupady uvāca", "Draupadi"), ("gurur uvāca", "the teacher"), ("vaiśaṁpāyana uvāca", ""),
    ("saṁjaya uvāca", ""), ("yudhiṣṭhira uvāca", "Yudhishthira"), ("cyavana uvāca", "Chyavana"),
])
def test_mahabharata_speakers_get_plain_names_and_narrators_none(line, name):
    from shloka.data.sources.dutt_mahabharata import speaker_name
    assert speaker_name(line) == name


def test_mahabharata_matching_ignores_how_words_are_joined():
    from shloka.data.sources.dutt_mahabharata import normalize
    assert normalize("पार्थिवाश च महाभागा") == normalize("पार्थिवाश्च महाभागा।")


# --- the service with more than one scripture ---


def _vr(numbers, text):
    return make_record(BY_KEY["valmiki_ramayana"], numbers, text, author="M.N. Dutt", contributor_key="dutt",
                       license_status="cleared", provenance={})


def test_a_named_scripture_is_searched_and_cards_carry_a_readable_reference():
    loyal = _vr((2, 33, 5), "Rama went on foot with Sita, and the people grieved.")
    service = AnswerService(RECORDS + [loyal], fake_search([("BG2.47", 0.7)]),
                            scripture_searches={"valmiki_ramayana": fake_search([("VR2.33.5", 0.8)])})
    plain = service.answer("What should I do about my work?")
    assert [v["verse_id"] for v in plain["verses"]] == ["BG2.47"]
    named = service.answer("What does the Ramayana teach about loyalty?")
    assert [v["verse_id"] for v in named["verses"]] == ["VR2.33.5", "BG2.47"]
    card = named["verses"][0]
    assert card["reference"] == "Valmiki Ramayana 2.33.5" and card["ref"] == [2, 33, 5]
    assert card["translation"]["translator"] == "M.N. Dutt"


def test_the_model_is_told_which_text_a_verse_comes_from():
    text = format_verses([{"verse_id": "KAU1.2.2", "speaker": "", "translation": "The good and the pleasant."},
                          {"verse_id": "BG2.47", "speaker": "Krishna", "translation": "To work alone."}])
    assert "KAU1.2.2 (Katha Upanishad): The good" in text
    assert "BG2.47 (spoken by Krishna): To work" in text


def test_flagged_translations_are_withheld_but_the_verse_stays():
    records = withhold_biased([_vr((1, 25, 2), "How can one of the weaker sex have such strength?"),
                               _vr((1, 25, 3), "Rama listened to the sage.")])
    assert records[0]["texts"] == [] and records[0]["withheld"][0]["reasons"]
    assert records[1]["texts"]
    kept = withhold_biased([_vr((1, 25, 2), "the weaker sex")], reviewed={"VR1.25.2": "checked"})
    assert kept[0]["texts"][0]["bias_review"] == "checked"


def test_built_datasets_follow_the_shared_layout():
    folder = Path(__file__).resolve().parents[1] / "data" / "processed"
    built = [p for p in folder.glob("*.jsonl") if p.stem in BY_KEY and p.stem != "bhagavad_gita"]
    if not built:
        pytest.skip("scripts/build_scriptures.py has not been run")
    for path in built:
        first = json.loads(path.open(encoding="utf-8").readline())
        assert scripture_of(first["verse_id"]) is BY_KEY[path.stem]
        assert {"verse_id", "scripture", "ref", "chapter", "verse", "speaker", "sanskrit", "texts"} <= first.keys()


def test_the_upanishads_in_general_means_all_of_them_and_one_named_means_that_one():
    from shloka.scriptures import scriptures_named
    upanishads = {s.key for s in SCRIPTURES if s.key.endswith("_upanishad")}
    assert {"isha_upanishad", "kena_upanishad", "katha_upanishad", "mundaka_upanishad"} <= upanishads
    assert {s.key for s in scriptures_named("What do the Upanishads say about the Self?")} == upanishads
    assert [s.key for s in scriptures_named("What does the Mundaka say about the two birds?")] == ["mundaka_upanishad"]
    assert named_verses("Mundaka Upanishad 3.1.6: truth alone wins") == ["MUU3.1.6"]
    assert named_verses("Prashna Upanishad 4.7, the birds and the tree") == ["PRU4.7"]
    assert named_verses("Taittiriya Upanishad 1.11: let thy mother be a god") == ["TAU1.11"]
    assert [s.key for s in scriptures_named("What does the Taittiriya say about bliss?")] == ["taittiriya_upanishad"]
    assert named_verses("Aitareya Upanishad 3.1.3: wisdom is Brahman") == ["AIU3.1.3"]
    assert named_verses("Mandukya Upanishad 7 on the Fourth") == ["MDU7"]
    assert [s.key for s in scriptures_named("What does the Mandukya say about Om?")] == ["mandukya_upanishad"]
    assert named_verses("Chandogya Upanishad 6.8.7: that thou art") == ["CHU6.8.7"]
    assert [s.key for s in scriptures_named("What does the Chhandogya say about the salt in water?")] == ["chandogya_upanishad"]
    assert [s.key for s in scriptures_named("In the Katha Upanishad, Yama teaches Nachiketa")] == ["katha_upanishad"]


def test_verses_of_the_named_scripture_come_first_even_when_the_gita_scores_higher():
    sutra = make_record(BY_KEY["yoga_sutras"], (1, 2), "Yoga is restraining the mind-stuff.", author="Swami Vivekananda",
                        contributor_key="vivekananda", license_status="cleared", provenance={})
    service = AnswerService(RECORDS + [sutra], fake_search([("BG2.47", 0.9)]),
                            scripture_searches={"yoga_sutras": fake_search([("YS1.2", 0.6)])})
    answer = service.answer("How do the Yoga Sutras say to calm the mind?")
    assert [v["verse_id"] for v in answer["verses"]][:2] == ["YS1.2", "BG2.47"]
