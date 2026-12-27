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

`support` (in `answer`, `no_match` and the chat `reply`) is null, or `{"message", "helplines"}` when the message
has possible signs of self-harm risk. Show it under the reply, once per conversation: the web page keeps it at the
latest reply that has it.

**`no_match`**: `{"type": "no_match", "message": "...", "verses": [], "support": null}`

**`crisis`**: `{"type": "crisis", "message": "...", "verse": VerseCard | null, "verse_note": "...", "help_message": "...", "helplines": [{"region", "name", "contact"}]}`
Show in this order: message, help_message and every helpline, then the verse with its note. The verse is
always BG2.14 (hand-chosen; never from search or a model), and there is never an AI explanation.

## `GET /api/verses/{verse_id}`
Returns one `VerseCard`, or 404. Example id: `BG2.47`.

## `GET /api/daily`
`{"date": "2026-12-13", "verse": VerseCard}`: the same verse for everyone on a given UTC date.

## `GET /health`
`{"status": "ok", "verses": 701, "explanations": "enabled" | "disabled", "crisis_check": "model" | "words"}`

`crisis_check` is `words` when only word patterns look for a crisis (no guide model, or a thinking model, which is too
slow for it). They notice direct words but miss most hints, so a public site should show `model`.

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

## POST /api/chat

One turn of a conversation with the guide. The client keeps the conversation and sends all of it
each time; the server stores nothing and never logs the text.

Request: `{"messages": [{"role": "user", "content": "..."}, {"role": "guide", "content": "..."}, ...]}`,
oldest first, ending with the student's message. Only the latest 40 messages are read; a student message is at most
2000 characters; a longer guide message than 2000 is shortened. Send back the guide's `reply` text as `role: "guide"`;
leave out turns that had no reply.

Response (`type: "reply"`):

| field | meaning |
|---|---|
| `reply` | the guide's reply, or null when withheld, disabled or failed |
| `reply_status` | `ok`, `withheld` (no draft passed the checks), `disabled` (no model), `error` |
| `verses` | verse cards the guide was given this turn, each with `cited: true/false`; empty when it would use none of the verses found |
| `guidance` | as in `/api/ask`, when the student's recent messages show an intent the Gita warns against |
| `support` | as in `/api/ask`: helplines to show under the reply, or null |
| `checks_failed` | why a reply was withheld |

Clear signs of a crisis in the last student messages return the crisis response of `/api/ask`
(`type: "crisis"`) instead; start a fresh conversation after it.

Checks on every reply: the guide may speak in its own voice without citing, but any sentence about
what Krishna or the Gita teaches must cite a verse it was given; quotes must match a translation;
non-Krishna speakers must be named; bias rules apply. A rejected reply is written
again; if that fails too, it is shown without the failing sentences when most of it is left, and otherwise tried a third time.
