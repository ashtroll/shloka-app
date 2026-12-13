"""Situation lines: plain-English search keys generated for each verse.

See scripts/expand_documents.py. Lines are search keys only and are never shown to users.
"""

import re

from shloka.safety.bias import find_bias_flags

MAX_SITUATIONS = 5
_BLOCKED_WORDS = re.compile(r"\b(caste|castes|birth|born|women|woman|men|man|gender|varna|shudra|sudra|brahmin)\b", re.I)

SYSTEM = """You help people find relevant Bhagavad Gita verses. Given one verse, list 4 everyday situations, feelings or questions of a modern person that this verse speaks to.
Rules:
- Plain modern English, at most 12 words each, one per line, each line starting with "- ".
- Describe the person's situation (e.g. "- feeling anxious while waiting for exam results"), not the verse's doctrine.
- Never mention caste, birth, gender or any social group.
- If the verse has no personal relevance (lists of names, descriptions of a cosmic form), write only "- none"."""


def parse_situations(text: str) -> list[str]:
    lines = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("- "):
            continue
        line = line[2:].strip().rstrip(".")
        if not line or line.lower() == "none" or len(line) > 120:
            continue
        if _BLOCKED_WORDS.search(line) or find_bias_flags(line):
            continue
        lines.append(line)
    return list(dict.fromkeys(lines))[:MAX_SITUATIONS]
