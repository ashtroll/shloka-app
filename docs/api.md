# API contract

Base path: `/api`. All bodies are JSON (UTF-8). Errors look like `{"error": {"code": "...", "message": "..."}}`.

## `POST /api/ask`
Request: `{"question": "How do I stop overthinking?"}` (1–500 characters after trimming).

Response: one of three types.

**`answer`**
```json
{
  "type": "answer",
  "verses": [VerseCard, ...],
  "explanation": "Krishna tells Arjuna ... [BG2.47] ...",
  "explanation_status": "ok",
  "explanation_label": "AI-written explanation based on the verses above",
  "model": "Qwen/Qwen2.5-1.5B-Instruct",
  "checks_failed": []
}
```
`guidance` is null, or `{"topic", "label", "help_message"}` when the question shows an intent the Gita
warns against (revenge or harming others, dishonesty, cravings, envy). Then the first verses are
hand-chosen verses where Krishna addresses it, and the evidence gate is skipped. Show
"What the Gita teaches about {label}" and, if present, `help_message` above the verses.

`explanation_status`: `ok` (shown) · `withheld` (failed a grounding or bias check; `explanation` is null) ·
`disabled` (no model configured) · `error` (model unavailable). Verses are always present.

**`no_match`**: `{"type": "no_match", "message": "...", "verses": []}`

**`crisis`**: `{"type": "crisis", "message": "...", "verse": VerseCard | null, "verse_note": "...", "help_message": "...", "helplines": [{"region", "name", "contact"}]}`
Show in this order: message, the verse with its note, then help_message and every helpline. The verse is
always BG2.14 (hand-chosen; never from search or a model), and there is never an AI explanation.

## `GET /api/verses/{verse_id}`
Returns one `VerseCard`, or 404. Example id: `BG2.47`.

## `GET /api/daily`
`{"date": "2026-12-13", "verse": VerseCard}`: the same verse for everyone on a given UTC date.

## `GET /health`
`{"status": "ok", "verses": 701, "explanations": "enabled" | "disabled"}`

## VerseCard
```json
{
  "verse_id": "BG2.47", "scripture": "bhagavad_gita", "chapter": 2, "verse": 47,
  "speaker": "Krishna",
  "sanskrit": "कर्मण्येवाधिकारस्ते ...", "transliteration": "karmaṇyevādhikāraste ...",
  "translation": {"text": "To work alone you have the right ...", "translator": "Swami Adidevananda"},
  "previous_verse_id": "BG2.46", "next_verse_id": "BG2.48",
  "score": 0.71
}
```
`translation` may be null if no displayable translation exists. `score` is null outside search results.

## Errors
| Status | `code` | When |
|---|---|---|
| 400 | `bad_request` | empty or too-long question, malformed JSON |
| 404 | `not_found` | unknown verse id |
| 429 | `rate_limited` | too many requests from one client (default 20 per minute) |
| 500 | `internal` | unexpected failure (details only in server logs) |

## Privacy
The server never logs question text, only its length and the response type.

## POST /api/feedback

"Did these verses help?" Body: `{"helpful": true, "verse_ids": ["BG2.47"], "answer_type": "answer",
"guidance_topic": null}` (at most 10 verse ids). Returns 204. Stored as one JSON line per item with
only the date, yes/no, the known verse ids and the topic: never the question, the IP address or the time.
File: `SHLOKA_FEEDBACK_FILE` (default `data/feedback/feedback.jsonl`, not in git).

## Topic pages

`GET /topics/` lists topics; `GET /topics/<slug>` is a server-rendered HTML page of Krishna's verses on one
situation (anger, grief, worry-about-results, restless-mind, envy, duty, feeling-alone, fear, cravings).
Verses only, no generated text; lists live in `src/shloka/api/topics.py`. `GET /sitemap.xml` and
`GET /robots.txt` use `SHLOKA_BASE_URL` for absolute links.
