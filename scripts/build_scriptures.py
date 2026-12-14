"""Build one dataset per scripture beyond the Gita into data/processed/<key>.jsonl.

Sources must already be in data/raw/ (download commands in md/LEGAL.md and below). Every source
is by an Indian translator; each record lists any edit made to the translator's words, and
translations the bias check flags are withheld for review (see "withheld" in the records).

    python scripts/build_scriptures.py

Downloads:
  data/raw/paramananda_upanishads/pg3283.txt  https://www.gutenberg.org/cache/epub/3283/pg3283.txt
  data/raw/vivekananda_yoga_sutras/pada1-4.wiki  Wikisource (Complete Works vol. 1, Raja-Yoga)
  data/raw/itihasa/*.csv                       Hugging Face dataset rahular/itihasa
  data/raw/valmiki_ramayana/[1-7]_*.json       github.com/bhavykhatri/DharmicData/ValmikiRamayana
  data/raw/itihasa_original/mahabharata.json   github.com/rahular/itihasa (gh-pages res/, book order)
  data/raw/mahabharata_ce/MBh01-18.json        DharmicData Mahabharata/Critical Edition
"""

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from shloka import config
from shloka.data.sources import (dutt_mahabharata, dutt_ramayana, paramananda, sitarama_upanishads,
                                  vivekananda_yoga_sutras)


def write(records: list[dict], path: Path) -> str:
    lines = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in records)
    path.write_text(lines, encoding="utf-8", newline="\n")
    return hashlib.sha256(lines.encode("utf-8")).hexdigest()


def main() -> int:
    raw = config.RAW_DIR
    records = (paramananda.parse(raw / "paramananda_upanishads" / "pg3283.txt")
               + sitarama_upanishads.parse(config.PROJECT_ROOT / "data" / "transcriptions")
               + vivekananda_yoga_sutras.parse(raw / "vivekananda_yoga_sutras")
               + dutt_ramayana.build(raw / "itihasa", raw / "valmiki_ramayana")
               + dutt_mahabharata.build(raw / "itihasa_original" / "mahabharata.json", raw / "mahabharata_ce"))
    ids = [r["verse_id"] for r in records]
    if len(ids) != len(set(ids)):
        raise SystemExit("duplicate verse ids")
    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for key in dict.fromkeys(r["scripture"] for r in records):
        subset = [r for r in records if r["scripture"] == key]
        digest = write(subset, config.PROCESSED_DIR / f"{key}.jsonl")
        manifest[key] = {"records": len(subset), "with_translation": sum(bool(r["texts"]) for r in subset),
                         "withheld": [r["verse_id"] for r in subset if r.get("withheld")], "sha256": digest}
        print(f"{key}: {len(subset)} verses, {manifest[key]['with_translation']} with a translation, "
              f"{len(manifest[key]['withheld'])} withheld for review")
    (config.PROCESSED_DIR / "scriptures_manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    edits = Counter(e for r in records for t in r["texts"] for e in t.get("edits", []))
    print("edits:", dict(edits))
    return 0


if __name__ == "__main__":
    sys.exit(main())
