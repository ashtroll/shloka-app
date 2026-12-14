"""Scripture-knowledge examples, built straight from the verse datasets (no model writes them):
what a verse says, which text it is from and who speaks it. They teach the model the scriptures
themselves, so it cites the right verse and attributes it correctly.

They use the same chat format as the guide: the verse is in the prompt, as in production, and the
answer names the source, quotes the translator's words exactly and cites the id. A model that
learns this quotes faithfully instead of from a blurred memory.
"""

import random

from shloka.answer.prompt import CHAT_SYSTEM_PROMPT, format_verses
from shloka.safety.bias import find_bias_flags
from shloka.scriptures import reference, scripture_of
from shloka.search.corpus import strip_verse_number

ASKS = (
    "What does {ref} say?",
    "Can you tell me what {ref} means?",
    "I keep hearing about {ref}. What is it about?",
    "What is {ref}?",
)


def _translation(record: dict, preference: tuple[str, ...]) -> tuple[str, str] | None:
    usable = {t["contributor_key"]: t for t in record["texts"]
              if t["kind"] == "translation" and t["language"] == "en" and not t["is_placeholder"]
              and t["license_status"] != "restricted"}
    for key in preference:
        if key in usable:
            return strip_verse_number(usable[key]["text"]).strip(), usable[key]["author"]
    return None


def _answer(record: dict, text: str, translator: str) -> str:
    verse_id = record["verse_id"]
    speaker = record.get("speaker") or ""
    if not verse_id.startswith("BG"):
        title = scripture_of(verse_id).title
        opening = (f"This verse is from the {title}; {speaker} is speaking." if speaker
                   else f"This verse is from the {title}.")
    elif speaker == "Krishna":
        opening = "In this verse of the Bhagavad Gita, Krishna is speaking."
    elif speaker:
        opening = f"In this verse of the Bhagavad Gita, {speaker} is speaking, not Krishna."
    else:
        opening = "This verse is from the Bhagavad Gita."
    return f'{opening} In {translator}\'s translation: "{text}" [{verse_id}]\n\nWhat drew you to this verse?'


def knowledge_examples(records: list[dict], preference: tuple[str, ...], per_scripture_limit: dict[str, int],
                       seed: int = 0) -> list[dict]:
    """One example per verse (sampled down to per_scripture_limit for long texts)."""
    rng = random.Random(seed)
    by_scripture: dict[str, list[dict]] = {}
    for r in records:
        by_scripture.setdefault(r["scripture"], []).append(r)
    examples = []
    for key, group in by_scripture.items():
        limit = per_scripture_limit.get(key)
        chosen = rng.sample(group, limit) if limit and len(group) > limit else group
        for record in chosen:
            found = _translation(record, preference)
            if not found:
                continue
            text, translator = found
            if find_bias_flags(text):  # e.g. a reviewed "caste" for jāti: true to the text, but the live check
                continue               # would block the guide saying it, so don't teach it
            context = [{"verse_id": record["verse_id"], "speaker": record.get("speaker") or "", "translation": text}]
            ask = rng.choice(ASKS).format(ref=reference(record["verse_id"]))
            examples.append({
                "messages": [
                    {"role": "system", "content": CHAT_SYSTEM_PROMPT},
                    {"role": "user", "content": f"{format_verses(context)}\n\nStudent: {ask}"},
                    {"role": "assistant", "content": _answer(record, text, translator)},
                ],
                "meta": {"kind": "knowledge", "verse_id": record["verse_id"]},
            })
    return examples
