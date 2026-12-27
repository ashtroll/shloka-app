# shloka-app

Find verses from Hindu scripture that speak to a question about your life, with the
Sanskrit text and credited translations, and talk it through with a guide that teaches from them.
Scriptures so far: the Bhagavad Gita, the Isha, Katha, Kena, Mundaka, Prashna, Aitareya,
Mandukya, Taittiriya and Chandogya Upanishads,
Patanjali's Yoga Sutras, the Valmiki Ramayana and the Mahabharata. Every translation is by an Indian translator; see the table below.

Answers use retrieved verses only, and quotations are checked word for word. A paraphrase can still misread a verse; making those reliable is the main work now.
Translations and explanations follow a public [translation policy](docs/translation_policy.md):
no caste or gender bias added to the text, and no verses softened or removed.

## Status

- Phase 1, data: done. Pinned, validated, deterministic verse file. Five verses with no usable English
  translation in the source show K.T. Telang's 1882 public-domain translation (`data/supplements/`).
- Phase 2, search: semantic search (bge-base) with an evidence gate. Generated situation lines were tried
  and made search worse, so they are kept but not used. Gate (80% hit@5 on human labels) not yet met.
- Phase 3, answers: grounded explanations from a self-hosted open-weight model
  (Qwen3-4B-Instruct-2507, Apache 2.0), withheld if any citation, quote, speaker or bias check fails. The same model
  picks the best verses from the search results.
  Crisis messages get helplines and a fixed verse, found by word patterns and by the guide model itself
  (`python scripts/evaluate_crisis.py`). Possible signs add the helplines under the reply. Nobody is offered a verse on
  death before raising the subject. Questions about harming, cheating, cravings or envy get the verses where Krishna
  addresses them.
- Phase 4, API: done ([docs/api.md](docs/api.md)).
- Phase 5, web: question page, verse pages, topic pages (`/topics/`), answer feedback; checked at phone width.
- Phase 6, CI and Docker: tests run on every push; `Dockerfile` builds the app. Hosting not set up yet.
- More scriptures: one dataset per scripture with the same record layout, cited as `[BG2.47]`,
  `[KAU1.2.3]`, `[YS1.2]`, `[VR2.33.5]`, `[MB12.110.10]`. Translations the bias check flags are withheld for human review.
- Training: a pipeline makes check-filtered training conversations and fine-tunes the guide (below).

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

## More scriptures

```bash
python scripts/download_scriptures.py    # sources into data/raw/
python scripts/build_scriptures.py       # data/processed/<scripture>.jsonl
```

| Scripture | Translation | Verses |
|---|---|---|
| Isha, Katha, Kena Upanishads | Swami Paramananda (1919), public domain | 171 |
| Mundaka, Prashna, Aitareya Upanishads | S. Sitarama Sastri (Madras, 1898-1928), public domain; transcribed from scans, each word checked against two or three scans | 164 |
| Mandukya Upanishad | Manilal N. Dvivedi (Bombay, 1894), public domain; transcribed from a scan | 12 |
| Taittiriya Upanishad | Swami Sharvananda (Ramakrishna Math, Madras, 1921); transcribed from two scans. Cited by valli.anuvaka | 30 |
| Chandogya Upanishad | Ganganatha Jha (Madras: V.C. Seshacharri, 1899-1923), public domain; transcribed from scans of vols. 3 and 4, chapters 1-2 and 5-8 so far (Om, the udgitha and the Sama, the five fires and the two paths, Uddalaka and Svetaketu, Narada and Sanatkumara, Indra and Prajapati). Cited by chapter.section.verse | 455 |
| Yoga Sutras | Swami Vivekananda, *Raja-Yoga* (1896), public domain | 195 |
| Valmiki Ramayana | Manmatha Nath Dutt (1891-94), public domain, via the [Itihasa](https://huggingface.co/datasets/rahular/itihasa) corpus; verse numbers matched to the Sanskrit of [DharmicData](https://github.com/bhavykhatri/DharmicData) | 14,731 |
| Mahabharata | Manmatha Nath Dutt (1895-1905), public domain, via Itihasa; numbered by the Pune Critical Edition, with each verse's speaker (Bhishma, Vidura, Krishna...). The Gita chapters are left to the Gita itself | 55,210 |

The Ramayana and the Mahabharata are searched only when a message names them, so their story verses don't crowd out
teaching verses. Each record lists any edit made to a translator's words (footnotes removed,
transcription errors fixed, and one 2010 vandalism of Vivekananda's 1.3 on Wikisource undone).

## Train the guide

The guide should know how to guide, not follow one more rule per situation. So:

1. `python scripts/make_training_data.py knowledge`: examples of what each verse says and who says it.
2. `python scripts/make_training_data.py conversations`: a simulated student (about 125 life situations,
   8 personas) talks with the current guide. A reply is kept only if it passes every check and a judge
   reading it against the guide's principles (`src/shloka/training/conversations.py`).
3. `python scripts/train_lora.py`: a QLoRA adapter on Qwen3-4B-Instruct-2507, loss on the replies only.
4. Run the site with `SHLOKA_ADAPTER=models/shloka-guide-lora SHLOKA_CHAT_EXAMPLE=0`; the checks stay on.

`notebooks/colab_train.ipynb` runs all of it on a Colab GPU, with the teacher served by vLLM.

## Run the app

```bash
python scripts/build_dataset.py                  # once
uvicorn shloka.api.main:app --port 8000          # then open http://127.0.0.1:8000
```

By default the app shows verses only. To add explanations, run our own model server
(llama.cpp, vLLM or Ollama with `Qwen/Qwen3-4B-Instruct-2507`) and set
`SHLOKA_GENERATOR=openai`, `SHLOKA_LLM_URL` and `SHLOKA_MODEL`; or `SHLOKA_GENERATOR=local`
on a machine with a GPU (add `SHLOKA_4BIT=1` for a 6 GB card). A thinking model also works (its reasoning is stripped
before the checks), but it is too slow to recognise a crisis or pick verses. All settings are listed in
`src/shloka/api/main.py`. The project never sends questions to a third-party AI API.

With Docker: `docker build -t shloka . && docker run -p 8000:8000 shloka`. The image holds the Gita only for now.
Behind a hosting company's front server, set `FORWARDED_ALLOW_IPS` to that server's address (or `*` if nothing else can
reach the app). Without it, all visitors together share one limit of 20 messages a minute.

## Evaluate on a GPU (Kaggle, Google Colab)

- `notebooks/kaggle_checks.ipynb` runs the tests that need a graphics card on Kaggle's two free T4s, with both guide
  models at once: crisis check, test conversations, and replies to 60 questions for reading by hand.
- `notebooks/colab_answers.ipynb` compares answer models on the dev questions plus bias
  and crisis probes (`scripts/evaluate_answers.py`).
- `notebooks/colab_expand.ipynb` generates the situation lines used by search
  (`scripts/expand_documents.py`).

## Data and licensing

Bhagavad Gita data sourced from VedicScriptures (MIT License), via the Hugging Face dataset
[`Voider22/bhagavad-gita-verses-sanskrit-translations`](https://huggingface.co/datasets/Voider22/bhagavad-gita-verses-sanskrit-translations).

That license covers the compilation. The individual translations and commentaries belong to
their authors and publishers, so the data is **not** committed to this repository, and no
translation is shown publicly until its rights are cleared. Status per source is tracked in
`src/shloka/data/field_map.py`.
