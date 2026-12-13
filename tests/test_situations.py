"""Tests for generated situation lines used as search keys."""

import json

from shloka.search.corpus import build_situation_documents, load_situations
from shloka.search.situations import parse_situations


def test_parse_keeps_dash_lines_and_drops_the_rest():
    raw = "Here you go:\n- feeling anxious about exam results.\n- worrying about a promotion\nnot a bullet\n- none"
    assert parse_situations(raw) == ["feeling anxious about exam results", "worrying about a promotion"]


def test_parse_drops_social_group_lines_and_duplicates():
    raw = "- wondering if caste decides my worth\n- feeling unworthy because of my birth\n- stuck in a job\n- stuck in a job"
    assert parse_situations(raw) == ["stuck in a job"]


def test_parse_caps_count_and_length():
    raw = "\n".join(f"- situation number {i}" for i in range(10)) + "\n- " + "x" * 200
    assert len(parse_situations(raw)) == 5


def test_load_and_build_documents(tmp_path):
    path = tmp_path / "s.jsonl"
    path.write_text(json.dumps({"meta": {"model": "m"}}) + "\n"
                    + json.dumps({"verse_id": "BG2.47", "situations": ["exam stress", "job worry"]}) + "\n",
                    encoding="utf-8")
    situations = load_situations(path)
    assert situations == {"BG2.47": ["exam stress", "job worry"]}
    assert [d.text for d in build_situation_documents(situations)] == ["exam stress", "job worry"]
    assert load_situations(tmp_path / "missing.jsonl") == {}
