"""Tests for shloka.data.write."""

import json

from shloka.data.download import sha256_of_file
from shloka.data.load import read_jsonl
from shloka.data.write import build_manifest, write_jsonl, write_manifest

RECORDS = [{"verse_id": "BG1.1", "sanskrit": "धर्मक्षेत्रे", "b": 2, "a": 1}, {"verse_id": "BG1.2", "x": None}]


def test_same_records_give_identical_bytes(tmp_path):
    write_jsonl(RECORDS, tmp_path / "one.jsonl")
    write_jsonl(RECORDS, tmp_path / "two.jsonl")
    assert sha256_of_file(tmp_path / "one.jsonl") == sha256_of_file(tmp_path / "two.jsonl")


def test_round_trip(tmp_path):
    path = tmp_path / "out.jsonl"
    write_jsonl(RECORDS, path)
    assert read_jsonl(path) == RECORDS


def test_unix_line_endings_and_readable_devanagari(tmp_path):
    path = tmp_path / "out.jsonl"
    write_jsonl(RECORDS, path)
    data = path.read_bytes()
    assert b"\r\n" not in data
    assert "धर्मक्षेत्रे".encode("utf-8") in data  # not \u escapes


def test_manifest_is_deterministic_and_has_no_timestamp(tmp_path):
    kwargs = dict(
        schema_version=1, scripture="bhagavad_gita", dataset_id="d", revision="r",
        source_sha256="s", output_sha256="o", record_count=2,
        field_map={("siva", "et"): {"kind": "translation", "language": "en"}},
        sources={"siva": {"status": "unverified", "note": ""}}, summary={"verses": 2},
    )
    write_manifest(build_manifest(**kwargs), tmp_path / "m1.json")
    write_manifest(build_manifest(**kwargs), tmp_path / "m2.json")
    assert sha256_of_file(tmp_path / "m1.json") == sha256_of_file(tmp_path / "m2.json")
    manifest = json.loads((tmp_path / "m1.json").read_text(encoding="utf-8"))
    assert manifest["field_map"] == {"siva.et": {"kind": "translation", "language": "en"}}
    assert not any("time" in key or "date" in key for key in manifest)
