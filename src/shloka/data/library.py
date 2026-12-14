"""Load every scripture dataset that has been built: the Gita (scripts/build_dataset.py) and
the others (scripts/build_scriptures.py). A scripture whose file is missing is skipped."""

from pathlib import Path

from shloka import config
from shloka.data.load import read_jsonl
from shloka.scriptures import SCRIPTURES


def load_library(processed_dir: Path | None = None) -> list[dict]:
    """All records, the Gita first, then each other scripture in registry order."""
    folder = processed_dir or config.PROCESSED_DIR
    records = read_jsonl(folder / config.OUTPUT_FILENAME)
    for scripture in SCRIPTURES:
        if scripture.key == config.SCRIPTURE:
            continue
        path = folder / f"{scripture.key}.jsonl"
        if path.exists():
            records += read_jsonl(path)
    return records
