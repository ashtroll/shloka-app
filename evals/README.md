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
