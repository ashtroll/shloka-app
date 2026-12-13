"""Read JSON Lines files (one JSON object per line)."""

import json
from pathlib import Path


def read_jsonl(path: Path) -> list[dict]:
    """Return the objects in a JSONL file. Blank lines are skipped.

    Raises ValueError, naming the line number, for invalid JSON or a line that is not an object.
    """
    records: list[dict] = []
    with open(path, encoding="utf-8") as f:
        for line_number, line in enumerate(f, start=1):
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}: line {line_number} is not valid JSON: {exc.msg}") from exc
            if not isinstance(obj, dict):
                raise ValueError(f"{path}: line {line_number} is not a JSON object")
            records.append(obj)
    return records
