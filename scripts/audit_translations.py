"""Audit every translation on the sensitive verses for caste and gender bias.

Run after build_dataset.py:  python scripts/audit_translations.py
Prints, per contributor, which sensitive verses were flagged and why, then a summary table.
Exit code is always 0: this is a report for human review, not a build gate.
"""

import sys
from collections import defaultdict

from shloka import config
from shloka.data.load import read_jsonl
from shloka.safety.bias import SENSITIVE_VERSES, find_bias_flags


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    records = {r["verse_id"]: r for r in read_jsonl(config.PROCESSED_DIR / config.OUTPUT_FILENAME)}

    flagged: dict[str, list[tuple[str, dict]]] = defaultdict(list)
    checked: dict[str, int] = defaultdict(int)
    authors: dict[str, str] = {}
    not_checked: set[str] = set()
    for verse_id in SENSITIVE_VERSES:
        for text in records[verse_id]["texts"]:
            if text["kind"] != "translation" or text["is_placeholder"]:
                continue
            if text["language"] != "en":  # patterns are English-only
                not_checked.add(f"{text['author']} [{text['contributor_key']}] ({text['language']})")
                continue
            key = text["contributor_key"]
            authors[key] = text["author"]
            checked[key] += 1
            for flag in find_bias_flags(text["text"]):
                flagged[key].append((verse_id, flag))

    for key in sorted(checked):
        print(f"\n{authors[key]} [{key}]")
        if not flagged[key]:
            print("  no flags")
        for verse_id, flag in flagged[key]:
            print(f"  {verse_id:8} {flag['rule']:20} {flag['match']!r}")

    print("\nSummary (sensitive verses checked / flags):")
    for key in sorted(checked, key=lambda k: (len(flagged[k]), k)):
        print(f"  {authors[key]:40} {checked[key]:3} checked  {len(flagged[key]):3} flags")
    print("\nNOT checked (patterns are English-only; needs human review):")
    for name in sorted(not_checked):
        print(f"  {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
