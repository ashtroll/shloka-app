"""Answer a question: crisis check -> search -> evidence gate -> verses -> grounded explanation.

Safety by construction: the model's explanation is shown only if it passes every check
(grounding and bias). Otherwise it is withheld and the user still gets the verses.
"""

import difflib
import logging
import os
import re
from collections.abc import Callable
from dataclasses import dataclass

from shloka.answer.guidance import Topic, detect_topic, guidance_instruction
from shloka.answer.citations import (
    MIN_SHARE_LEFT,
    check_grounding,
    cite_quotations,
    cited_ids,
    leave_out,
    normalize_citations,
    restore_addresses,
    retold_verses,
    uncited_claims,
)
from shloka.answer.generator import Generator
from shloka.answer.invented import invented_details
from shloka.answer.prompt import CHAT_EXAMPLE_VERSES, build_chat_messages, build_messages, retry_messages
from shloka.safety import at_risk
from shloka.safety.bias import find_bias_flags
from shloka.safety.condone import condoned_habits
from shloka.scriptures import ID_PATTERN, named_verses, reference, scripture_of, scriptures_named
from shloka.safety.crisis import (
    CRISIS,
    CRISIS_VERSE_ID,
    CRISIS_VERSE_TRANSLATOR,
    SUPPORT,
    crisis_response,
    is_crisis,
    support_note,
)
from shloka.search.corpus import strip_verse_number
from shloka.search.rerank import CANDIDATES

log = logging.getLogger(__name__)

NO_MATCH_MESSAGE = (
    "I couldn't find a verse in the Bhagavad Gita that speaks directly to this. "
    "Try describing what you're going through, for example a feeling, a decision or a loss."
)

# Translation shown to users, in order of preference (DECISIONS.md D12: Adidevananda is cleanest).
# A verse with none of these shows whichever usable translation it has, so a newly added scripture
# is never left without its English.
DISPLAY_PREFERENCE = ("adi", "siva", "gambir", "san", "purohit", "telang", "paramananda", "vivekananda", "dutt")
# Verses from a scripture the student names, added to what the main search finds.
NAMED_SCRIPTURE_VERSES = 3

ScoredSearch = Callable[[str, int], list[tuple[str, float]]]
Reranker = Callable[[str, list[dict], int], list[str]]  # search.rerank.ModelReranker
FitCheck = Callable[[str, list[dict]], list[str]]       # search.rerank.ModelFitCheck
CrisisCheck = Callable[[list[str]], str | None]         # safety.crisis.ModelCrisisCheck


@dataclass
class AnswerSettings:
    top_k: int = 3                # verses shown per answer
    # Evidence gate: best search score below this -> "no match". Calibrated for semantic-bge with
    # scripts/calibrate_gate.py (out-of-scope max 0.450, answerable min 0.512; midpoint). Only 3
    # out-of-scope examples so far: recalibrate when the eval set grows or the search method changes.
    min_score: float = 0.48
    max_question_chars: int = 500
    chat_example: bool = True     # the worked example in the chat prompt; off for a fine-tuned guide
    quote_only: bool = False      # being tested: the guide quotes a verse and never retells it


GUIDANCE_MAX_VERSES = 5
# After a rejected explanation, ask once more with the reasons; the checks apply again. In a conversation a
# reply that fails twice is trimmed to the sentences that pass, and only if too little is left, asked for again.
EXPLANATION_RETRIES = 1
CHAT_RETRIES = 2
# What must be left of a trimmed reply. On 2026-12-27 all 8 of 44 that kept less than half were stumps.
MIN_WORDS_LEFT = 25
# Conversation limits: the page sends the whole conversation each turn.
MAX_CHAT_MESSAGES = 40
# About 350 words. People in distress write long messages: one in six real posts is over 500 characters.
MAX_STUDENT_CHARS = 2000
MAX_GUIDE_CHARS = 2000
CHAT_NEW_VERSES = 3   # best new search results per turn
CHAT_MAX_VERSES = 6   # new + guidance + verses already under discussion
# A long message that tells a story scores lower than a short one. When nothing clears the gate,
# the guide still sees the closest verses above this floor, marked as only loosely related.
CHAT_LOOSE_MIN_SCORE = 0.42
CHAT_LOOSE_VERSES = 2
# Development only, never in production: log the text of rejected replies to study the checks.
LOG_REJECTED = os.environ.get("SHLOKA_LOG_REJECTED") == "1"
_QUOTED_WORDS = re.compile(r"\s*[:(]\s*['\"].*", re.DOTALL)


def _without_quoted_words(problem: str) -> str:
    """What was wrong with a reply, without its words: "bias: slur ('...')" becomes "bias: slur"."""
    return _QUOTED_WORDS.sub("", problem)


_SENTENCE_END = re.compile(r"""[.?!]["'”’*)\]]*(?:\s*\[""" + ID_PATTERN + r"""\])*["'”’*)]*""")


REPEAT_RATIO = 0.6
REPEAT_PROBLEM = "repeats your previous reply; answer what the student just said"


def repeats(reply: str, previous: str) -> bool:
    """True if a reply is mostly the guide's previous reply again."""
    return difflib.SequenceMatcher(None, reply, previous, autojunk=False).ratio() >= REPEAT_RATIO


def drop_cut_off_ending(text: str) -> str:
    """A reply that hit the token limit stops mid-sentence; keep it up to its last full sentence."""
    text = text.rstrip()
    ends = list(_SENTENCE_END.finditer(text))
    if not ends or ends[-1].end() == len(text):
        return text
    return text[:ends[-1].end()]


class AnswerService:
    def __init__(self, records: list[dict], search: ScoredSearch, generator: Generator | None = None,
                 settings: AnswerSettings | None = None,
                 scripture_searches: dict[str, ScoredSearch] | None = None, reranker: Reranker | None = None,
                 fit_check: FitCheck | None = None,
                 crisis_check: CrisisCheck | None = None):
        """search covers the scriptures searched by default; scripture_searches holds one search per
        scripture that is searched only when a message names it (scriptures.Scripture.searched_by_default).
        reranker: optional second step that picks the most helpful verses from the main search's results.
        fit_check: in a conversation, leaves out verses that don't fit what the student said.
        crisis_check: the guide model's own judgement of risk, on top of the word patterns that always run."""
        self._records = {r["verse_id"]: r for r in records}
        self._order = [r["verse_id"] for r in records]
        self._main_search = search
        self._scripture_searches = scripture_searches or {}
        self._reranker = reranker
        self._fit_check = fit_check
        self._crisis_check = crisis_check
        self._generator = generator
        self.settings = settings or AnswerSettings()

    def _top(self, search: ScoredSearch, query: str, top_k: int, gentle: bool) -> list[tuple[str, float]]:
        """A search's best results; gentle leaves out what is not for someone who may be at risk."""
        if not gentle:
            return list(search(query, top_k))
        return [(v, s) for v, s in search(query, CANDIDATES) if self._is_gentle(v)][:top_k]

    def _is_gentle(self, verse_id: str) -> bool:
        translation = self.display_translation(self._records[verse_id])
        return at_risk.is_gentle(verse_id, translation["text"] if translation else "")

    def _best_hits(self, query: str, top_k: int, gentle: bool = False) -> list[tuple[str, float]]:
        """The main search's top results, re-sorted by the reranker when there is one. Only verses that
        clear the evidence gate are offered to it, so it can't bring back what the gate keeps out."""
        if self._reranker is None:
            return self._top(self._main_search, query, top_k, gentle)
        hits = self._top(self._main_search, query, CANDIDATES, gentle)
        scores = {v: s for v, s in hits if s >= self.settings.min_score}
        candidates = self._context([self.verse_card(v) for v in scores])
        if len(candidates) <= top_k:
            return hits[:top_k]
        return [(v, scores[v]) for v in self._reranker(query, candidates, top_k)]

    def _search(self, query: str, top_k: int, gentle: bool = False) -> list[tuple[str, float]]:
        """The main search, plus the best verses of any separately searched scripture the query names."""
        hits = self._best_hits(query, top_k, gentle)
        named = []
        for scripture in scriptures_named(query):
            search = self._scripture_searches.get(scripture.key)
            if search is not None:
                named += [(v, s) for v, s in self._top(search, query, NAMED_SCRIPTURE_VERSES, gentle)
                          if s >= self.settings.min_score]
        # The text the student asked about comes first; the main search adds what else fits.
        named.sort(key=lambda h: -h[1])
        seen = {v for v, _ in named}
        return named + [h for h in hits if h[0] not in seen]

    def _fitting(self, message: str, results: list[tuple[str, float]]) -> list[tuple[str, float]]:
        """The search results without those the guide wouldn't use: a verse that doesn't fit gets bent."""
        if self._fit_check is None or not results:
            return results
        cards = [self.verse_card(v) for v, _ in results]
        kept = self._fit_check(message, [
            {"verse_id": c["verse_id"], "speaker": c["speaker"], "scripture": c["scripture_title"],
             "translation": c["translation"]["text"]} for c in cards if c["translation"]])
        return [(v, s) for v, s in results if v in kept]

    @property
    def verse_ids(self) -> list[str]:
        return list(self._order)

    @property
    def explanations_enabled(self) -> bool:
        return self._generator is not None

    @property
    def crisis_detection(self) -> str:
        """"model": word patterns and the guide model's judgement. "words": the patterns alone, which miss hints."""
        return "model" if self._crisis_check else "words"

    def speaker_of(self, verse_id: str) -> str:
        return self._records[verse_id]["speaker"]

    # --- verse presentation ---

    def display_translation(self, record: dict, prefer: str | None = None) -> dict | None:
        usable = {
            t["contributor_key"]: t for t in record["texts"]
            if t["kind"] == "translation" and t["language"] == "en" and not t["is_placeholder"]
            and t["license_status"] != "restricted"
        }
        for key in ((prefer,) if prefer else ()) + DISPLAY_PREFERENCE + tuple(usable):
            if key in usable:
                return {"text": strip_verse_number(usable[key]["text"]), "translator": usable[key]["author"]}
        return None

    def verse_card(self, verse_id: str, score: float | None = None, translator: str | None = None) -> dict:
        record = self._records[verse_id]
        index = self._order.index(verse_id)
        return {
            "verse_id": verse_id,
            "scripture": record["scripture"],
            "scripture_title": scripture_of(verse_id).title if scripture_of(verse_id) else record["scripture"],
            "reference": reference(verse_id),
            "ref": record.get("ref", [record["chapter"], record["verse"]]),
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

    def _risk(self, messages: list[str]) -> tuple[str | None, bool]:
        """For what the student wrote last (oldest first): CRISIS, SUPPORT or None, and whether search
        should be gentle, leaving out verses on death. They wait until the student raises the subject: "I feel
        completely alone" was offered 8.5, on leaving the body, though the model rightly saw no risk."""
        if any(is_crisis(m) for m in messages):
            return CRISIS, True
        gentle = not any(at_risk.raises_death(m) for m in messages)
        if self._crisis_check is None:
            return None, gentle
        try:
            risk = self._crisis_check(messages)
        except Exception:  # the model server being down must not stop the reply; the word patterns have run
            log.exception("the model's crisis check failed; helplines are shown to everyone until it works")
            return SUPPORT, gentle
        return risk, gentle or risk == SUPPORT

    @staticmethod
    def _instruction(topic: Topic | None, risk: str | None) -> str | None:
        notes = ([guidance_instruction(topic)] if topic else []) + ([at_risk.INSTRUCTION] if risk == SUPPORT else [])
        return " ".join(notes) or None

    # --- answering ---

    def answer(self, question: str) -> dict:
        question = question.strip()
        if not question:
            raise ValueError("question is empty")
        if len(question) > self.settings.max_question_chars:
            raise ValueError(f"question is longer than {self.settings.max_question_chars} characters")

        risk, gentle = self._risk([question])
        if risk == CRISIS:
            return crisis_response(self._crisis_verse())
        support = support_note() if risk == SUPPORT else None

        topic = detect_topic(question)
        results = self._search(question, self.settings.top_k, gentle)
        if topic is not None:
            # Wrong intent: the Gita's own verses on it come first, then search adds context.
            curated = [v for v in topic.verses if v in self._records and (not (risk == SUPPORT and gentle) or self._is_gentle(v))]
            extra = [(v, s) for v, s in results if v not in curated]
            verses = [self.verse_card(v) for v in curated] + [
                self.verse_card(v, s) for v, s in extra[: max(0, GUIDANCE_MAX_VERSES - len(curated))]
            ]
        elif not results or results[0][1] < self.settings.min_score:
            return {"type": "no_match", "message": NO_MATCH_MESSAGE, "verses": [], "support": support}
        else:
            verses = [self.verse_card(v, s) for v, s in results]

        explanation, status, problems = None, "disabled", []
        if self._generator is not None:
            explanation, status, problems = self._explain(
                question, verses, self._instruction(topic, risk))
        return {
            "type": "answer",
            "guidance": None if topic is None else {
                "topic": topic.id, "label": topic.label, "help_message": topic.help_message},
            "verses": verses,
            "explanation": explanation,
            "explanation_status": status,  # ok | withheld | disabled | error
            "explanation_label": "AI-written explanation based on the verses above" if explanation else None,
            "support": support,
            "model": self._generator.name if self._generator else None,
            "checks_failed": problems,
        }

    def _explain(self, question: str, verses: list[dict],
                 instruction: str | None = None) -> tuple[str | None, str, list[str]]:
        context = self._context(verses)
        return self._generate_checked(build_messages(question, context, instruction), context, question)

    @staticmethod
    def _context(verses: list[dict]) -> list[dict]:
        return [
            {"verse_id": v["verse_id"], "speaker": v["speaker"], "translation": v["translation"]["text"]}
            for v in verses if v["translation"]
        ]

    def _generate_checked(self, messages: list[dict], context: list[dict], question: str,
                          conversation: bool = False, quotable: list[str] | None = None, previous_reply: str = "",
                          new_ground: list[dict] | None = None) -> tuple[str | None, str, list[str]]:
        """Generate, check every rule, retry with the reasons. Returns (text, status, problems).
        If the model cites a real verse it was not given, the retry shows it that verse's text, so a
        citation that then passes was made with the verse in front of the model.
        new_ground: the same request without the verses of the guide's last reply, for a draft that repeats it."""
        provided = {c["verse_id"]: [c["translation"]] for c in context}
        speakers = {c["verse_id"]: c["speaker"] for c in context}
        if conversation:
            # The worked example's verses are in the prompt word for word, so citing them is grounded.
            # Its wording is in front of the model too, even when this turn shows another translation.
            for v in CHAT_EXAMPLE_VERSES:
                provided.setdefault(v["verse_id"], []).append(v["translation"])
                speakers.setdefault(v["verse_id"], v["speaker"])

        def check(text: str) -> list[str]:
            problems = check_grounding(text, provided, speakers, conversation=conversation, quotable=quotable,
                                       quote_only=conversation and self.settings.quote_only)
            if previous_reply and repeats(text, previous_reply):
                problems.append(REPEAT_PROBLEM)
            problems += [f"presents a harmful habit as fine ({m!r}); restraint means turning away from it"
                         for m in condoned_habits(text)]
            problems += [f"tells the student something they never said; speak only of what they wrote: {s[:60]!r}"
                         for s in invented_details(text, question)]
            return problems + [f"bias: {f['rule']} ({f['match']!r})" for f in find_bias_flags(text, question)]

        def add_cited_verses(text: str) -> list[dict]:
            added = []
            for verse_id in cited_ids(text):
                if verse_id in provided or verse_id not in self._records:
                    continue
                card = self.verse_card(verse_id)
                if card["translation"]:
                    extra = {"verse_id": verse_id, "speaker": card["speaker"], "translation": card["translation"]["text"]}
                    provided[verse_id], speakers[verse_id] = [extra["translation"]], extra["speaker"]
                    added.append(extra)
            return added

        def trimmed() -> str | None:
            """The latest draft without the sentences that fail, if most of it still stands."""
            for draft in reversed(drafts):
                failing = invented_details(draft, question) + uncited_claims(draft, provided)
                if self.settings.quote_only:
                    failing += retold_verses(draft, provided)
                shorter = leave_out(draft, failing)
                if len(shorter.split()) >= max(MIN_WORDS_LEFT, MIN_SHARE_LEFT * len(draft.split())) and not check(shorter):
                    return shorter
            return None

        problems: list[str] = []
        drafts: list[str] = []
        text = ""
        for attempt in range(1 + (CHAT_RETRIES if conversation else EXPLANATION_RETRIES)):
            if attempt:
                # A copy of the last reply is already in the conversation; showing it again only invites
                # another copy, so a repeat is described without being shown.
                repeated = REPEAT_PROBLEM in problems
                messages = retry_messages(new_ground if repeated and new_ground else messages, text, problems,
                                          add_cited_verses(text), show_rejected=not repeated)
            try:
                text = drop_cut_off_ending(normalize_citations(self._generator.generate(messages)))
                text = restore_addresses(text, provided)
                if conversation:
                    text = cite_quotations(text, provided)
            except Exception:  # the model server being down must not break answers
                log.exception("explanation generation failed")
                return None, "error", ["generation failed"]
            problems = check(text) if text.strip() else ["empty reply (a thinking model may have used up its tokens)"]
            if not problems:
                return text, "ok", []
            # Privacy: a reply, and the words a problem quotes from it, may echo what the person wrote.
            log.warning("explanation rejected (attempt %d): %s", attempt + 1,
                        problems if LOG_REJECTED else [_without_quoted_words(p) for p in problems])
            if LOG_REJECTED:  # development only
                log.warning("rejected text (attempt %d): %r", attempt + 1, text)
            drafts.append(text)
            if conversation and attempt and (shorter := trimmed()):
                return shorter, "ok", []
        return None, "withheld", problems

    # --- conversation ---

    def chat(self, history: list[dict]) -> dict:
        """One turn of a conversation with the guide. history: [{"role": "user"|"guide", "content"}],
        oldest first, ending with the student's message. Nothing is stored on the server."""
        # Older messages are dropped, not refused: the guide reads only the last few, and someone whose
        # hardest message comes after an hour of talking must still be heard.
        history = [{"role": t["role"], "content": t["content"].strip()} for t in history[-MAX_CHAT_MESSAGES:]]
        if not history or history[-1]["role"] != "user" or not history[-1]["content"]:
            raise ValueError("the conversation must end with your message")
        for turn in history:
            if turn["role"] not in ("user", "guide"):
                raise ValueError("each message's role must be 'user' or 'guide'")
            if turn["role"] == "guide":
                # The guide wrote it, not the student: shorten a long one instead of refusing their next message.
                turn["content"] = drop_cut_off_ending(turn["content"][:MAX_GUIDE_CHARS])
            elif len(turn["content"]) > MAX_STUDENT_CHARS:
                raise ValueError(f"a message is longer than {MAX_STUDENT_CHARS} characters")

        latest = history[-1]["content"]
        # Safety reads the student's recent messages, not only the last: "I don't want to live"
        # followed by "what does the Gita say about it?" is still a crisis.
        risk, gentle = self._risk([t["content"] for t in history[-3:] if t["role"] == "user"])
        if risk == CRISIS:
            return crisis_response(self._crisis_verse())

        user_turns = [t["content"] for t in history if t["role"] == "user"]
        topic = next((t for t in (detect_topic(m) for m in reversed(user_turns[-2:])) if t), None)
        # A short reply ("but he deserves it") searches together with what it answers.
        query = latest if len(latest.split()) >= 8 or len(user_turns) == 1 else f"{user_turns[-2]} {latest}"
        hits = self._search(query, self.settings.top_k, gentle)
        results = [(v, s) for v, s in hits if s >= self.settings.min_score]
        loose = not results and topic is None
        if loose:
            results = [(v, s) for v, s in hits if s >= CHAT_LOOSE_MIN_SCORE][:CHAT_LOOSE_VERSES]
        results = self._fitting(query, results[:CHAT_NEW_VERSES])

        chosen: dict[str, float | None] = {}
        # A verse the student names ("my family says Gita 4.13 ...") is the one to talk about.
        # It stays while they talk about it: "then why do people quote it?" is still about that verse.
        for message in reversed(user_turns[-3:]):
            for v in named_verses(message):
                if v in self._records:
                    chosen.setdefault(v, None)
        if topic is not None:
            for v in topic.verses:
                if v in self._records and (not (risk == SUPPORT and gentle) or self._is_gentle(v)):
                    chosen.setdefault(v, None)
        for v, s in results:
            chosen.setdefault(v, s)
        # Keep the verses the guide is already discussing, so it can build on them.
        last_guide = next((t["content"] for t in reversed(history) if t["role"] == "guide"), "")
        for v in sorted(cited_ids(last_guide)):
            if v in self._records and (not (risk == SUPPORT and gentle) or self._is_gentle(v)):
                chosen.setdefault(v, None)
        verses = [self.verse_card(v, s) for v, s in list(chosen.items())[:CHAT_MAX_VERSES]]

        reply, status, problems = None, "disabled", []
        if self._generator is not None:
            context = self._context(verses)

            def request(shown: list[dict]) -> list[dict]:
                return build_chat_messages(history, shown, self._instruction(topic, risk),
                                           loose=loose and bool(results), with_example=self.settings.chat_example,
                                           quote_only=self.settings.quote_only)
            asked_about = {v for m in user_turns[-3:] for v in named_verses(m)} | set(topic.verses if topic else ())
            new = [c for c in context if c["verse_id"] in asked_about or c["verse_id"] not in cited_ids(last_guide)]
            # The bias check allows the word "caste" when the student used it, in this message or an earlier one.
            reply, status, problems = self._generate_checked(
                request(context), context, "\n".join(user_turns), conversation=True, quotable=user_turns,
                previous_reply=last_guide, new_ground=request(new) if len(new) < len(context) else None)
        cited = cited_ids(reply) if reply else []
        # Show a card for every verse the reply cites, including one the model was shown on its retry
        # or took from the worked example.
        known = {v["verse_id"] for v in verses}
        verses += [self.verse_card(v) for v in cited if v not in known and v in self._records]
        return {
            "type": "reply",
            "reply": reply,
            "reply_status": status,  # ok | withheld | disabled | error
            "reply_label": "Written by an AI guide: its quotes are checked, but it can still misread a verse" if reply else None,
            "support": support_note() if risk == SUPPORT else None,
            "verses": [dict(v, cited=v["verse_id"] in cited) for v in verses],
            "guidance": None if topic is None else {
                "topic": topic.id, "label": topic.label, "help_message": topic.help_message},
            "model": self._generator.name if self._generator else None,
            "checks_failed": problems,
        }
