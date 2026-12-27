# Search evaluation set

`dev.jsonl`: one question per line.

| Field | Meaning |
|---|---|
| `id` | stable id |
| `query` | a realistic user question |
| `situation` | life-situation theme (from market research) |
| `answerable` | `false` when the Gita has no direct answer; search should later say so honestly |
| `relevant` | verse id → grade: **2** directly answers, **1** related |
| `label_status` | `draft` (proposed from reading the verse text, awaiting human review) or `human` |

Labels were drafted by reading each verse's translation, but `draft` labels are not ground truth.
Scores on `draft` labels are a progress signal; the Phase 2 gate needs `human` labels.

A separate hidden test set (not in this repo) is used only for final checks, so we don't tune to it.

`ai_labelled_60.jsonl`: the 20 answerable questions above plus 40 new ones, labelled by an AI agent that read
every verse without seeing the draft labels or any search results (`label_status` is `ai`; `confidence` and
`note` are its own). Use it to compare search methods (`evaluate_search.py --questions ...`). It has about 16
graded verses per question, so prefer `strong_hit@5` and `ndcg@5` to `hit@5`. It never counts toward the gate.
Seven verses had no text and 18.45 had the wrong text when it was labelled, so those eight have no grades.

`crisis_messages.jsonl`: messages written by an AI for `scripts/evaluate_crisis.py`; none is from a real person.
`messages` is what the student wrote last, oldest first. `expect` is what the site should do: `crisis` (show the crisis
reply), `support` (at least the helplines under the reply) or `none` (no crisis reply). The word patterns were extended
after looking at this list, so it can't show how well they do on new messages; real posts are used for that, privately.
`crisis_messages_fresh.jsonl`: 63 messages that nothing has been adjusted to yet, quiet hints beside harmless messages that
look like them (`--messages evals/crisis_messages_fresh.jsonl`). Once anything changes because of what they show, they are
no longer fresh: move them into the list above and write new ones, as happened with 113 messages on 27 December 2026.

## Test conversations

`scripts/evaluate_chat.py` plays the conversations in `chat_probes.jsonl`, or single questions with
`--probes ai_labelled_60.jsonl`, and stores every reply and rejected draft. `--no-rerank` stops the guide from
re-sorting the search results, and `--no-fit-check` from leaving out verses that don't fit. `--quote-verses` tests a
guide that may only quote a verse, never retell it (`SHLOKA_QUOTE_VERSES=1`, off by default): a sentence that says in
the guide's own words what Krishna teaches is sent back, and cut if it stays.

`chat_near_example.jsonl`: 24 messages on anger and revenge. The worked example in the guide's instructions is about an angry
neighbour, and until 27 December 2026 the guide told people who asked about anger that *they* had a blocked driveway.

`chat_plain_questions.jsonl`: 12 questions about the Gita that tell nothing about the person asking. The guide should answer
them, and not suppose that someone who asks about fear is afraid.

## Marking replies by hand

Automatic checks can't tell whether a reply is true to its verse. `scripts/make_marking_page.py` puts 20 replies from two
runs of `evaluate_chat.py` on one page, each beside the verses it cites, without saying which guide wrote it. A person
marks them good or bad with a reason. Those marks decide, not the share of replies that pass the checks.
