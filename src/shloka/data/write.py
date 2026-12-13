"""Write cleaned records and their manifest deterministically (byte-identical on every run and OS)."""

import json
from pathlib import Path


def write_jsonl(records: list[dict], path: Path) -> None:
    """One JSON object per line, keys sorted, Devanagari kept readable, '\\n' line endings."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def build_manifest(
    *,
    schema_version: int,
    scripture: str,
    dataset_id: str,
    revision: str,
    source_sha256: str,
    output_sha256: str,
    record_count: int,
    field_map: dict[tuple[str, str], dict[str, str]],
    sources: dict[str, dict[str, str]],
    summary: dict[str, int],
) -> dict:
    """Describe exactly what was built and from what. No timestamp, so reruns produce the same file."""
    return {
        "schema_version": schema_version,
        "scripture": scripture,
        "dataset_id": dataset_id,
        "revision": revision,
        "source_sha256": source_sha256,
        "output_sha256": output_sha256,
        "record_count": record_count,
        # JSON keys must be strings, so (contributor, sub_key) becomes "contributor.sub_key".
        "field_map": {f"{c}.{s}": meaning for (c, s), meaning in sorted(field_map.items())},
        "sources": dict(sorted(sources.items())),
        "summary": summary,
    }


def write_manifest(manifest: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
