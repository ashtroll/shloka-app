"""Tests for speaker detection in shloka.data.clean."""

import pytest

from shloka.data.clean import assign_speakers, speaker_heading


def test_heading_lines_detected():
    assert speaker_heading("धृतराष्ट्र उवाच |\nधर्मक्षेत्रे कुरुक्षेत्रे") == "Dhritarashtra"
    assert speaker_heading("श्रीभगवानुवाच |\nकुतस्त्वा कश्मलमिदं") == "Krishna"
    assert speaker_heading("अर्जुन उवाच\nप्रकृतिं पुरुषं चैव") == "Arjuna"


def test_narrative_uses_are_not_headings():
    # BG1.25: "uvāca" inside a narrative line ("he said: Partha, behold...")
    assert speaker_heading("भीष्मद्रोणप्रमुखतः सर्वेषां च महीक्षिताम् |\nउवाच पार्थ पश्यैतान्समवेतान्कुरूनिति ||१-२५||") is None
    assert speaker_heading("तमुवाच हृषीकेशः प्रहसन्निव भारत") is None


def test_speakers_carry_forward():
    records = [
        {"verse_id": "BG2.1", "sanskrit": "सञ्जय उवाच |\nतं तथा कृपयाविष्टम्"},
        {"verse_id": "BG2.2", "sanskrit": "श्रीभगवानुवाच |\nकुतस्त्वा"},
        {"verse_id": "BG2.3", "sanskrit": "क्लैब्यं मा स्म गमः पार्थ"},
    ]
    assign_speakers(records)
    assert [r["speaker"] for r in records] == ["Sanjaya", "Krishna", "Krishna"]


def test_missing_first_heading_is_an_error():
    with pytest.raises(ValueError, match="no speaker heading"):
        assign_speakers([{"verse_id": "BG1.1", "sanskrit": "धर्मक्षेत्रे"}])
