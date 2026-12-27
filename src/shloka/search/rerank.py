"""Second step of search: a language model reads the best candidates and picks the verses that help.

Meaning search matches a message's feeling as readily as a teaching that answers it: "I'm scared all
the time" finds Arjuna trembling. The right verse is usually among its first 30 results, just not on
top, so our own guide model reads those and chooses. DECISIONS.md D26 and D27 have the measurements.

For a conversation it is then asked, verse by verse, whether it would use it (ModelFitCheck). A guide that is handed a
verse that doesn't fit bends it until it does: of 120 replies read on 2026-12-27, 13% got something wrong when a clearly
fitting verse was offered, and 47% when none was (D33).
"""

import logging
import re

from shloka.answer.generator import Generator

log = logging.getLogger(__name__)

CANDIDATES = 30
_MAX_VERSE_CHARS = 400
_ANSWER_TOKENS = 24

SYSTEM = (
    "You help a teacher of Hindu scripture choose verses. Given what a person said and a numbered list of "
    "verses, choose the {k} verses whose teaching would best help this person or answer their question. Judge "
    "what each verse teaches, not whether it shares words or a mood with the message. Reply with only the {k} "
    "numbers, best first, separated by commas."
)
# Only an answer that starts as a list of numbers counts: a number inside a sentence ("I'm 32") is not a choice.
_NUMBERS = re.compile(r"\s*(\d+(?:\s*,\s*\d+)*)\s*(?:[.\n]|$)")


FIT_SYSTEM = (
    "You are a careful teacher of Hindu scripture. You only use a verse when its plain meaning clearly helps the person "
    "in front of you. You leave out verses that would have to be bent, that are about something else, or that only "
    "share a word with the message."
)


class ModelReranker:
    """Use a model that answers directly: a thinking model would reason for many seconds first."""

    def __init__(self, generator: Generator):
        self._generator = generator

    def __call__(self, message: str, verses: list[dict], k: int) -> list[str]:
        """verses: dicts with verse_id, speaker and translation, in search order. Returns up to k verse
        ids, best first. If the model fails or doesn't answer with numbers, the search order stands."""
        fallback = [v["verse_id"] for v in verses[:k]]
        listed = "\n".join(f"{i}. ({v['speaker'] or 'narration'}) {v['translation'][:_MAX_VERSE_CHARS]}"
                           for i, v in enumerate(verses, 1))
        example = ", ".join(("3", "17", "8", "21", "5")[:k])
        try:
            answer = self._generator.generate([
                {"role": "system", "content": SYSTEM.format(k=k)},
                {"role": "user", "content": f"Verses:\n{listed}\n\nThe person said: {message}\n\nReply with only "
                                            f"the numbers of the {k} best verses, best first, like this: {example}"},
            ], max_new_tokens=_ANSWER_TOKENS)
        except Exception:  # the model server being down must not break search
            log.exception("re-sorting failed")
            return fallback
        match = _NUMBERS.match(answer)
        chosen = [int(n) for n in re.findall(r"\d+", match.group(1))] if match else []
        ids = [verses[n - 1]["verse_id"] for n in dict.fromkeys(chosen) if 1 <= n <= len(verses)]
        return (ids + [v for v in fallback if v not in ids])[:k]


class ModelFitCheck:
    """Leaves out the verses the guide itself wouldn't use for this person. None may be left: the guide can talk
    without a verse. One short question per verse, for a model that answers directly."""

    def __init__(self, generator: Generator):
        self._generator = generator

    def __call__(self, message: str, verses: list[dict]) -> list[str]:
        """verses: dicts with verse_id, speaker or scripture, and translation. Returns the ids to keep, in the same
        order. If the model fails, all of them."""
        kept = []
        for v in verses:
            try:
                answer = self._generator.generate([
                    {"role": "system", "content": FIT_SYSTEM},
                    {"role": "user", "content": f"The person said: {message}\n\nVerse ({v['speaker'] or v['scripture']}): "
                                                f"{v['translation']}\n\nWould you use this verse for this person? "
                                                "Answer yes or no."},
                ], max_new_tokens=4)
            except Exception:  # the model server being down must not empty the conversation
                log.exception("the check whether a verse fits failed")
                return [v["verse_id"] for v in verses]
            if not answer.strip().lower().startswith("no"):
                kept.append(v["verse_id"])
        return kept
