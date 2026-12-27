"""Project-wide constants: dataset source, pinned revision, folder paths and expected shape."""

from pathlib import Path

# --- Source dataset (pinned so the same code always sees the same bytes) ---
DATASET_ID = "Voider22/bhagavad-gita-verses-sanskrit-translations"
DATASET_FILENAME = "data/gita.jsonl"
DATASET_REVISION = "b57fa778a61d2f5b04e5c78d9d626aab91f68c35"
# The dataset is MIT-licensed as a compilation (from the VedicScriptures API).
# That does NOT clear the individual translations and commentaries: see field_map.SOURCES.
DATASET_LICENSE = "MIT (compilation only)"

# Every record carries the scripture it belongs to, so more texts can be added later.
SCRIPTURE = "bhagavad_gita"

# --- Paths ---
PROJECT_ROOT = Path(__file__).resolve().parents[2]  # src/shloka/config.py -> project root
RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
# Hand-checked public-domain translations for verses the source dataset lacks (see clean.add_supplements).
SUPPLEMENTS_DIR = PROJECT_ROOT / "data" / "supplements"
OUTPUT_FILENAME = "gita_v1.jsonl"
MANIFEST_FILENAME = "manifest.json"

# Version of the output record layout (not a product version).
SCHEMA_VERSION = 2  # 2: added "speaker" and per-text "qu_repairs" (words repaired, see data/repairs.py)

# --- Expected shape of the source ---
# Chapter 13 has 35 records: this edition includes the opening verse
# "Arjuna said: prakṛtiṁ puruṣaṁ caiva..." that many editions omit, hence 701, not 700.
EXPECTED_CHAPTER_COUNTS = {
    1: 47, 2: 72, 3: 43, 4: 42, 5: 29, 6: 47, 7: 30, 8: 28, 9: 34,
    10: 42, 11: 55, 12: 20, 13: 35, 14: 27, 15: 20, 16: 24, 17: 28, 18: 78,
}
EXPECTED_RECORD_COUNT = sum(EXPECTED_CHAPTER_COUNTS.values())  # 701
