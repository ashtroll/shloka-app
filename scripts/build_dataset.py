"""Build the cleaned verse file and manifest from the pinned source dataset.

Run: python scripts/build_dataset.py
Exit code 0 on success, 1 if validation finds problems (nothing is written in that case).
"""

import sys

from shloka import config
from shloka.data.clean import add_supplements, assign_speakers, clean_record, drop_merged_translations, drop_misfiled_texts, load_supplements
from shloka.data.download import download_raw_dataset, sha256_of_file
from shloka.data.field_map import FIELD_MAP, SOURCES
from shloka.data.load import read_jsonl
from shloka.data.validate import (
    summarize_clean_records,
    validate_clean_records,
    validate_raw_records,
    verse_sort_key,
)
from shloka.data.write import build_manifest, write_jsonl, write_manifest


def _report(title: str, problems: list[str]) -> None:
    print(f"{title}: {len(problems)} problem(s)", file=sys.stderr)
    for problem in problems:
        print(f"  - {problem}", file=sys.stderr)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")

    raw_path = download_raw_dataset(
        config.DATASET_ID, config.DATASET_FILENAME, config.DATASET_REVISION, config.RAW_DIR
    )
    source_sha256 = sha256_of_file(raw_path)
    raw_records = read_jsonl(raw_path)

    problems = validate_raw_records(raw_records, config.EXPECTED_RECORD_COUNT, config.EXPECTED_CHAPTER_COUNTS)
    if problems:
        _report("Raw validation failed", problems)
        return 1

    provenance = {
        "dataset_id": config.DATASET_ID,
        "revision": config.DATASET_REVISION,
        "source_sha256": source_sha256,
        "dataset_license": config.DATASET_LICENSE,
        "license_verified": False,
    }
    clean = [clean_record(r, FIELD_MAP, SOURCES, provenance, config.SCRIPTURE) for r in raw_records]
    clean.sort(key=lambda r: verse_sort_key(r["verse_id"]))
    assign_speakers(clean)
    dropped = drop_merged_translations(clean)
    print(f"Dropped {len(dropped)} merged translation(s): {', '.join(dropped[:3])}{' ...' if len(dropped) > 3 else ''}")
    misfiled = drop_misfiled_texts(clean)
    print(f"Dropped {len(misfiled)} text(s) filed under the wrong verse: "
          f"{', '.join(sorted({m.split(':')[0] for m in misfiled}))}")
    supplemented = add_supplements(clean, load_supplements(config.SUPPLEMENTS_DIR), SOURCES)
    print(f"Added {supplemented} supplement translation(s)")

    problems = validate_clean_records(clean)
    if problems:
        _report("Clean validation failed", problems)
        return 1

    output_path = config.PROCESSED_DIR / config.OUTPUT_FILENAME
    write_jsonl(clean, output_path)
    output_sha256 = sha256_of_file(output_path)
    summary = summarize_clean_records(clean)

    manifest = build_manifest(
        schema_version=config.SCHEMA_VERSION,
        scripture=config.SCRIPTURE,
        dataset_id=config.DATASET_ID,
        revision=config.DATASET_REVISION,
        source_sha256=source_sha256,
        output_sha256=output_sha256,
        record_count=len(clean),
        field_map=FIELD_MAP,
        sources=SOURCES,
        summary=summary,
    )
    write_manifest(manifest, config.PROCESSED_DIR / config.MANIFEST_FILENAME)

    print(f"Wrote {len(clean)} records to {output_path}")
    print(f"output_sha256 {output_sha256}")
    for key, value in summary.items():
        print(f"  {key}: {value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
