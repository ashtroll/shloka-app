"""Answer a question: crisis check -> search -> evidence gate -> verses -> grounded explanation.

Safety by construction: the model's explanation is shown only if it passes every check
(grounding and bias). Otherwise it is withheld and the user still gets the verses.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass

from shloka.answer.guidance import detect_topic, guidance_instruction
from shloka.answer.citations import check_grounding, normalize_citations
from shloka.answer.generator import Generator
from shloka.answer.prompt import build_messages, retry_messages
from shloka.safety.bias import find_bias_flags
from shloka.safety.crisis import CRISIS_VERSE_ID, CRISIS_VERSE_TRANSLATOR, crisis_response, is_crisis
from shloka.search.corpus import strip_verse_number

log = logging.getLogger(__name__)

NO_MATCH_MESSAGE = (
    "I couldn't find a verse in the Bhagavad Gita that speaks directly to this. "
    "Try describing what you're going through, for example a feeling, a decision or a loss."
)

# Translation shown to users, in order of preference (DECISIONS.md D12: Adidevananda is cleanest).
DISPLAY_PREFERENCE = ("adi", "siva", "gambir", "san", "purohit", "telang")

ScoredSearch = Callable[[str, int], list[tuple[str, float]]]


@dataclass
class AnswerSettings:
    top_k: int = 3                # verses shown per answer
    # Evidence gate: best search score below this -> "no match". Calibrated for semantic-bge with
    # scripts/calibrate_gate.py (out-of-scope max 0.450, answerable min 0.512; midpoint). Only 3
    # out-of-scope examples so far: recalibrate when the eval set grows or the search method changes.
    min_score: float = 0.48
    max_question_chars: int = 500


GUIDANCE_MAX_VERSES = 5
# After a rejected explanation, ask once more with the reasons; the checks apply again.
EXPLANATION_RETRIES = 1


class AnswerService:
    def __init__(self, records: list[dict], search: ScoredSearch, generator: Generator | None = None,
                 settings: AnswerSettings | None = None):
        self._records = {r["verse_id"]: r for r in records}
        self._order = [r["verse_id"] for r in records]
        self._search = search
        self._generator = generator
        self.settings = settings or AnswerSettings()

    @property
    def verse_ids(self) -> list[str]:
        return list(self._order)

    @property
    def explanations_enabled(self) -> bool:
        return self._generator is not None

    def speaker_of(self, verse_id: str) -> str:
        return self._records[verse_id]["speaker"]

    # --- verse presentation ---

    def display_translation(self, record: dict, prefer: str | None = None) -> dict | None:
        usable = {
            t["contributor_key"]: t for t in record["texts"]
            if t["kind"] == "translation" and t["language"] == "en" and not t["is_placeholder"]
            and t["license_status"] != "restricted"
        }
        for key in ((prefer,) if prefer else ()) + DISPLAY_PREFERENCE:
            if key in usable:
                return {"text": strip_verse_number(usable[key]["text"]), "translator": usable[key]["author"]}
        return None

    def verse_card(self, verse_id: str, score: float | None = None, translator: str | None = None) -> dict:
        record = self._records[verse_id]
        index = self._order.index(verse_id)
        return {
            "verse_id": verse_id,
            "scripture": record["scripture"],
            "chapter": record["chapter"],
            "verse": record["verse"],
            "speaker": record["speaker"],
            "sanskrit": record["sanskrit"],
            "transliteration": record["transliteration"],
            "translation": self.display_translation(record, prefer=translator),
            "previous_verse_id": self._order[index - 1] if index > 0 else None,
            "next_verse_id": self._order[index + 1] if index + 1 < len(self._order) else None,
            "score": None if score is None else round(score, 4),
        }

    def get_verse(self, verse_id: str) -> dict | None:
        return self.verse_card(verse_id) if verse_id in self._records else None

    def _crisis_verse(self) -> dict | None:
        if CRISIS_VERSE_ID not in self._records:
            return None
        return self.verse_card(CRISIS_VERSE_ID, translator=CRISIS_VERSE_TRANSLATOR)

    # --- answering ---

    def answer(self, question: str) -> dict:
        question = question.strip()
        if not question:
            raise ValueError("question is empty")
        if len(question) > self.settings.max_question_chars:
            raise ValueError(f"question is longer than {self.settings.max_question_chars} characters")

        if is_crisis(question):
            return crisis_response(self._crisis_verse())

        topic = detect_topic(question)
        results = self._search(question, self.settings.top_k)
        if topic is not None:
            # Wrong intent: the Gita's own verses on it come first, then search adds context.
            curated = [v for v in topic.verses if v in self._records]
            extra = [(v, s) for v, s in results if v not in curated]
            verses = [self.verse_card(v) for v in curated] + [
                self.verse_card(v, s) for v, s in extra[: max(0, GUIDANCE_MAX_VERSES - len(curated))]
            ]
        elif not results or results[0][1] < self.settings.min_score:
            return {"type": "no_match", "message": NO_MATCH_MESSAGE, "verses": []}
        else:
            verses = [self.verse_card(v, s) for v, s in results]

        explanation, status, problems = None, "disabled", []
        if self._generator is not None:
            explanation, status, problems = self._explain(
                question, verses, guidance_instruction(topic) if topic else None)
        return {
            "type": "answer",
            "guidance": None if topic is None else {
                "topic": topic.id, "label": topic.label, "help_message": topic.help_message},
            "verses": verses,
            "explanation": explanation,
            "explanation_status": status,  # ok | withheld | disabled | error
            "explanation_label": "AI-written explanation based on the verses above" if explanation else None,
            "model": self._generator.name if self._generator else None,
            "checks_failed": problems,
        }

    def _explain(self, question: str, verses: list[dict],
                 instruction: str | None = None) -> tuple[str | None, str, list[str]]:
        context = [
            {"verse_id": v["verse_id"], "speaker": v["speaker"], "translation": v["translation"]["text"]}
            for v in verses if v["translation"]
        ]
        provided = {c["verse_id"]: [c["translation"]] for c in context}
        speakers = {c["verse_id"]: c["speaker"] for c in context}

        def check(text: str) -> list[str]:
            problems = check_grounding(text, provided, speakers)
            return problems + [f"bias: {f['rule']} ({f['match']!r})" for f in find_bias_flags(text, question)]

        messages = build_messages(question, context, instruction)
        problems: list[str] = []
        for attempt in range(1 + EXPLANATION_RETRIES):
            if attempt:
                messages = retry_messages(messages, text, problems)
            try:
                text = normalize_citations(self._generator.generate(messages))
            except Exception:  # the model server being down must not break answers
                log.exception("explanation generation failed")
                return None, "error", ["generation failed"]
            problems = check(text)
            if not problems:
                return text, "ok", []
            log.warning("explanation rejected (attempt %d): %s", attempt + 1, problems)
        return None, "withheld", problems
