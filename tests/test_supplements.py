import json

import pytest

from shloka import config
from shloka.answer.service import DISPLAY_PREFERENCE
from shloka.data.clean import add_supplements, load_supplements
from shloka.data.field_map import CLEARED, SOURCES
from shloka.safety.bias import find_bias_flags


def _record(verse_id):
    return {"verse_id": verse_id, "texts": [{"contributor_key": "prabhu", "field_type": "et", "kind": "translation",
                                              "language": "en", "text": "x", "is_placeholder": False,
                                              "license_status": "restricted", "qu_repairs": 0}]}


def test_add_supplements_appends_cleared_translation():
    records = [_record("BG4.33")]
    supplements = {"telang": [{"meta": {"translator": "K.T. Telang", "year": 1882}},
                              {"verse_id": "BG4.33", "text": "The sacrifice  of knowledge"}]}
    assert add_supplements(records, supplements, SOURCES) == 1
    added = [t for t in records[0]["texts"] if t["contributor_key"] == "telang"][0]
    assert added["text"] == "The sacrifice of knowledge"
    assert added["author"] == "K.T. Telang (1882)"
    assert added["license_status"] == CLEARED and added["kind"] == "translation" and added["language"] == "en"


def test_add_supplements_rejects_unknown_verse():
    supplements = {"telang": [{"meta": {"translator": "T", "year": 1}}, {"verse_id": "BG99.1", "text": "x"}]}
    with pytest.raises(ValueError):
        add_supplements([_record("BG4.33")], supplements, SOURCES)


def test_repo_supplements_are_well_formed():
    supplements = load_supplements(config.SUPPLEMENTS_DIR)
    assert "telang" in supplements and "telang" in DISPLAY_PREFERENCE
    meta, rows = supplements["telang"][0]["meta"], supplements["telang"][1:]
    assert meta["year"] == 1882 and "public domain" in meta["license"]
    for row in rows:
        assert row["verse_id"].startswith("BG") and row["text"].strip()
        assert row["edits"], f"{row['verse_id']}: every row lists its edits"
        assert not find_bias_flags(row["text"]), row["verse_id"]
    assert "BG8.1" not in {r["verse_id"] for r in rows}  # see meta.not_included


def test_translation_with_merged_sources_is_dropped():
    from shloka.data.clean import drop_merged_translations
    merged = {"kind": "translation", "contributor_key": "adi",
              "text": "8.27 First translation.\n\n8.27 Second translation.\n\n8.27 Word gloss."}
    single = {"kind": "translation", "contributor_key": "siva", "text": "8.27 Knowing these paths, no Yogi is deluded."}
    gloss = {"kind": "commentary", "contributor_key": "sankar", "text": "8.27 A.\n\n8.27 B."}
    records = [{"verse_id": "BG8.27", "texts": [merged, single, gloss]}]
    assert drop_merged_translations(records) == ["BG8.27:adi"]
    assert records[0]["texts"] == [single, gloss]


def test_texts_filed_under_the_wrong_verse_are_dropped():
    from shloka.data.clean import drop_misfiled_texts

    def text(kind, contributor, words):
        return {"kind": kind, "contributor_key": contributor, "field_type": "et", "text": words}

    unnumbered = text("translation", "prabhu", "By following his qualities of work...")
    spanning = text("translation", "rams", "।।18.51 -- 18.53।। one text for three verses")
    typo = text("commentary", "abhinav", "6.3 See Comment under 16.5")
    records = [
        {"verse_id": "BG18.45", "chapter": 18, "texts": [
            text("translation", "adi", "5.10 He who acts without attachment"), unnumbered,
            text("commentary", "sankar", "।।5.10।। ...")]},
        {"verse_id": "BG18.52", "chapter": 18, "texts": [spanning]},
        {"verse_id": "BG16.3", "chapter": 16, "texts": [typo]},
    ]
    assert drop_misfiled_texts(records) == ["BG18.45:adi:et", "BG18.45:sankar:et"]
    assert [r["texts"] for r in records] == [[unnumbered], [spanning], [typo]]
