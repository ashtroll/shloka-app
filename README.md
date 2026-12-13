# shloka-app

Find verses from Hindu scripture that speak to a question about your life, with the
Sanskrit text, transliteration and credited translations. Starting with the Bhagavad Gita.

Answers are grounded in retrieved verses only; the product never invents scripture.
Translations and explanations follow a public [translation policy](docs/translation_policy.md):
no caste or gender bias added to the text, and no verses softened or removed.

## Status

Phase 1 (data foundation) is complete: a pinned, validated, deterministic verse file.
Next: search and evaluation.

## Build the dataset

Requires Python 3.12+.

```bash
python -m venv .venv
.venv/Scripts/activate        # Windows;  source .venv/bin/activate on macOS/Linux
pip install -e ".[dev]"
pytest                        # offline unit tests
python scripts/build_dataset.py
```

`python scripts/audit_translations.py` then checks every English translation on the
verses where caste and gender bias usually enters.

The build downloads a pinned revision of the source dataset, validates it, cleans it
and writes `data/processed/gita_v1.jsonl` plus `manifest.json`. Running it twice gives
byte-identical output (same `output_sha256`).

## Data and licensing

Bhagavad Gita data sourced from VedicScriptures (MIT License), via the Hugging Face dataset
[`Voider22/bhagavad-gita-verses-sanskrit-translations`](https://huggingface.co/datasets/Voider22/bhagavad-gita-verses-sanskrit-translations).

That license covers the compilation. The individual translations and commentaries belong to
their authors and publishers, so the data is **not** committed to this repository, and no
translation is shown publicly until its rights are cleared. Status per source is tracked in
`src/shloka/data/field_map.py`.
