"""Investigate what each contributor field holds, to decide field_map.FIELD_MAP from evidence.

Run: python -m shloka.data.inspect_fields  (after the raw file has been downloaded)
"""

import sys
from collections import defaultdict

from shloka.config import DATASET_FILENAME, RAW_DIR
from shloka.data.field_map import CORE_FIELDS
from shloka.data.load import read_jsonl


def summarize_contributor_fields(records: list[dict]) -> dict:
    """For each contributor key: the author names found and how many records have each non-empty sub-key."""
    summary: dict = defaultdict(lambda: {"authors": set(), "fields": defaultdict(int)})
    for record in records:
        for key, value in record.items():
            if key in CORE_FIELDS or not isinstance(value, dict):
                continue
            entry = summary[key]
            for sub_key, text in value.items():
                if sub_key == "author":
                    entry["authors"].add(text)
                elif isinstance(text, str) and text.strip():
                    entry["fields"][sub_key] += 1
    return {
        key: {"authors": sorted(v["authors"]), "fields": dict(sorted(v["fields"].items()))}
        for key, v in sorted(summary.items())
    }


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    records = read_jsonl(RAW_DIR / DATASET_FILENAME.split("/")[-1])
    for key, info in summarize_contributor_fields(records).items():
        print(f"{key:10} {info['authors']} {info['fields']}")
    sample = next(r for r in records if r["_id"] == "BG2.47")
    print("\nSamples from BG2.47:")
    for key, value in sample.items():
        if isinstance(value, dict):
            for sub_key, text in value.items():
                if sub_key != "author":
                    print(f"  {key}.{sub_key}: {text[:100]!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
