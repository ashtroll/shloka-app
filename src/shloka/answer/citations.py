"""Check that a generated explanation is grounded in the verses it was given.

Rules (an answer failing any of them is not shown; the user gets the verses alone instead):
1. Every cited verse id must be one of the retrieved verses.
2. At least one verse must be cited.
3. Text in double quotation marks must appear in a provided translation, so the model
   cannot present invented wording as scripture. About one word in ten may differ by a
   spelling slip (the source has typos such as "perfom"); short quotes must match exactly.
4. The model must not write in a character's voice ("[Arjuna speaking] ...").
5. If it cites a verse not spoken by Krishna, it must name the real speaker, so that,
   e.g., Arjuna's lament in 1.40-1.44 is never presented as the Gita's teaching.

Models write citations loosely ([BG 2.47], (BG2.47), BG1.29-30), so normalize_citations
rewrites the common forms to the canonical [BG2.47] before checking.
"""

import difflib
import re
import unicodedata

from shloka.scriptures import BY_PREFIX, ID_PATTERN, SCRIPTURES, VERSE_ID

CITATION = re.compile(rf"\[({ID_PATTERN})\]")
_HAS_CITATION = re.compile(rf"\[{ID_PATTERN}\]")
# Every pair of quote marks on one line, short ones included: skipping a short scare quote like
# "deserves" would turn its closing mark into an opening one and pair marks across sentences.
QUOTE = re.compile(r"[\"“]([^\"”\n]*)[\"”]")
MIN_QUOTE_WORDS = 4  # shorter quoted phrases ("win", "what others do") are emphasis, not scripture
# Models also quote in *italics*; an italic span of four or more words is checked like a quotation.
ITALIC_QUOTE = re.compile(r"(?<![*\w])\*([^*\n]{12,})\*(?![*\w])")

# BG2.47 / BG 2.47 / BG2.47-48 / BG 1.29–30 / VR 2.33.5 / KAU1.2.3, optionally inside [ ] or ( ).
_LOOSE = re.compile(r"[\[(]?\b(" + "|".join(sorted((x.prefix for x in SCRIPTURES), key=len, reverse=True))
                    + r")\s?(\d{1,3}(?:[.:]\d{1,3}){0,2})(?:\s?[-–]\s?(\d{1,3}))?\b[\])]?")
_ROLEPLAY = re.compile(r"\[[^\]]{0,40}\b(speaking|said|says)\b[^\]]{0,10}\]", re.IGNORECASE)


def normalize_citations(answer: str) -> str:
    def repl(m: re.Match) -> str:
        scripture, numbers, last = BY_PREFIX[m.group(1)], re.split(r"[.:]", m.group(2)), m.group(3)
        if len(numbers) != len(scripture.levels):
            return m.group(0)
        head, first = numbers[:-1], int(numbers[-1])
        last = int(last) if last else first
        if last < first or last - first > 10:
            last = first
        return " ".join("[" + scripture.prefix + ".".join(head + [str(v)]) + "]" for v in range(first, last + 1))
    return _LOOSE.sub(repl, answer)


def _squash(text: str) -> str:
    """Lowercase words without punctuation or diacritics, with "h" dropped, so the spellings of one
    Sanskrit word match: Shudras/Sudras, Vaishyas/Vaisyas, Prtha/Pṛthā."""
    text = unicodedata.normalize("NFD", text).lower()
    text = "".join(c for c in text if not unicodedata.combining(c)).replace("h", "")
    return re.sub(r"[^\w]+", " ", text).strip()


def _near(a: str, b: str) -> bool:
    return a == b or difflib.SequenceMatcher(None, a, b).ratio() >= 0.8


# Translator's insertions such as "no yogi [One steadfast in meditation.) whosoever": a quote may leave them out.
_BRACKETED = re.compile(r"\[[^\]\)]*[\]\)]|\([^)]*\)")


_ELLIPSIS = re.compile(r"\s*(?:\.\.\.|…)\s*")


def quote_found(quote: str, source: str) -> bool:
    """True if the quote's words appear consecutively in source, with or without the translator's
    bracketed insertions, allowing one near-identical word per ten (spelling slips), never a different word.
    A quote that skips words with "..." must match part by part."""
    parts = [p for p in _ELLIPSIS.split(quote) if _squash(p)]
    if len(parts) > 1:
        return all(quote_found(p, source) for p in parts)
    stripped = _BRACKETED.sub(" ", source)
    return _found(quote, source) or (stripped != source and _found(quote, stripped))


def _found(quote: str, source: str) -> bool:
    q, src = _squash(quote).split(), _squash(source).split()
    if not q:
        return True
    if " ".join(q) in " ".join(src):
        return True
    allowed = len(q) // 10
    if allowed == 0:
        return False
    for start in range(len(src) - len(q) + 1):
        window = src[start:start + len(q)]
        diffs = [(a, b) for a, b in zip(q, window) if a != b]
        if len(diffs) <= allowed and all(_near(a, b) for a, b in diffs):
            return True
    return False


# "O son of Kunti,": whom the speaker addresses. Small models often leave this out of a quotation.
_ADDRESS = re.compile(r"\bO\s[^,.;:!?\"”]{2,40}(?=[,.;:!?]|$)")


def _with_addresses(quote: str, source: str) -> str | None:
    """The source's own words for a quote that differs from it only in such addresses, or None."""
    source = unicodedata.normalize("NFC", source)
    left_out = [a.span() for a in _ADDRESS.finditer(source)]
    words = [(m.start(), m.end(), _squash(m.group(0))) for m in re.finditer(r"\w+", source)
             if not any(start <= m.start() < end for start, end in left_out)]
    words = [w for w in words if w[2]]
    wanted = _squash(_ADDRESS.sub(" ", quote)).split()
    for i in range(len(words) - len(wanted) + 1 if wanted else 0):
        if [w[2] for w in words[i:i + len(wanted)]] == wanted:
            return source[words[i][0]:words[i + len(wanted) - 1][1]] + re.search(r"\W*$", quote).group(0)
    return None


def restore_addresses(answer: str, provided: dict[str, list[str]]) -> str:
    """'"The mind is fickle, impetuous"' becomes '"The mind is fickle, O Krsna, impetuous"', the verse's exact words."""
    sources = [t for texts in provided.values() for t in texts]

    def repl(m: re.Match) -> str:
        quote = m.group(1)
        if len(quote.split()) < MIN_QUOTE_WORDS or any(quote_found(quote, s) for s in sources):
            return m.group(0)
        exact = next(filter(None, (_with_addresses(quote, s) for s in sources)), None)
        return m.group(0).replace(quote, exact) if exact else m.group(0)
    return QUOTE.sub(repl, answer)


def cite_quotations(answer: str, provided: dict[str, list[str]]) -> str:
    """Add the verse id to a sentence that quotes a verse word for word and names no verse. Whose words they are
    is a fact, not a guess; a quotation found in no verse, or in more than one, is left as it is."""
    out, position = "", 0
    for start, end, text in _sentence_spans(answer):
        if _MASKED_CITATION.search(text):
            continue
        for m in QUOTE.finditer(answer, start, end):
            if len(m.group(1).split()) < MIN_QUOTE_WORDS:
                continue
            sources = [v for v, texts in provided.items() if any(quote_found(m.group(1), t) for t in texts)]
            if len(sources) == 1:
                out += answer[position:m.end()] + f" [{sources[0]}]"
                position = m.end()
    return out + answer[position:]


def cited_ids(answer: str) -> list[str]:
    return list(dict.fromkeys(CITATION.findall(answer)))


# A sentence that tells the reader what the scripture or Krishna teaches. In a conversation the guide
# may speak in its own voice without citing, but such a sentence must cite its verse.
_SCRIPTURE_CLAIM = re.compile(
    r"\b(krishna|kṛṣṇa|the gita|bhagavad gita|the lord|scripture|this verse|the verse|the upanishads?|"
    r"the ramayana|valmiki|patanjali|the yoga sutras?|yama|the mahabharata|bhishma|vidura)\b[^.?!]{0,80}?"
    r"\b(says?|said|teach(es|ing)?|tells?|warns?|describes?|explains?|asks?|points?|calls?|shows?|states?|means?|answer)\b",
    re.IGNORECASE)
# "Krishna did not say violence is fine": rebutting a misreading needs no verse of its own.
# Only a negated verb of saying counts ("did not say", "never teaches", "nowhere"), so
# "Krishna teaches that results don't matter" still needs its citation.
_DENIAL = re.compile(
    r"\b(?:not|never|\w+n't)\s+(?:\w+\s+){0,2}?(?:say|says|said|teach|teaches|taught|tell|tells|mean|means|"
    r"claim|claims|call|calls|state|states)\b|\bnowhere\b|\bno verse\b|\bnothing about\b|\bmisrepresent\w*|\bmisread\w*|\bmisus\w*|\btwist\w*"
    # "is not supported by what the Gita teaches", "isn't what Krishna says", "a misunderstanding of the verse"
    r"|\b(?:not|never|\w+n't)\s+(?:(?:supported|backed)\s+by|from|in|what)\s+(?:what\s+)?(?:the\s+gita|krishna|the\s+verses?)\b"
    r"|\bmisunderst\w*"
    # "You're asking what the Gita says" repeats the question
    r"|\bask\w*\b(?:(?!\b(?:is|was|are|were)\b)[^.?!]){0,40}\b(?:what|whether|if|how)\s+(?:the\s+gita|krishna|the\s+verses?|scripture)\b",
    re.IGNORECASE)
# "He says..." right after a sentence about Krishna is the same claim with a pronoun.
_PRONOUN_CLAIM = re.compile(
    r"\bhe\b[^.?!]{0,40}?\b(says?|said|teach(es)?|taught|tells?|told|warns?|describes?|explains?|calls?|"
    r"shows?|states?|means?|promises?)\b",
    re.IGNORECASE)
_KRISHNA = re.compile(r"\b(krishna|kṛṣṇa|the lord|rama|patanjali|yama|bhishma|vidura)\b", re.IGNORECASE)
_ONLY_KRISHNA = re.compile(r"\b(?:krishna|kṛṣṇa)\b", re.IGNORECASE)
# "So, the Gita teaches..." right after a cited sentence sums up what was just cited.
_CONCLUSION = re.compile(r"^(?:so|thus|this means|that means|in other words)\b", re.IGNORECASE)
_CITATION_DOT = re.compile(rf"\[{ID_PATTERN}\]")
_MASKED_CITATION = re.compile(r"\[[A-Z]{2,3}\d+(?::\d+)*\]")
_SENTENCE = re.compile(r"[^.?!\n]+[.?!]?(?:\s*\[[A-Z]{2,3}\d+(?::\d+)*\])*")
_TRAILING_CITATION = re.compile(r"([.?!])\s*((?:\[[A-Z]{2,3}\d+(?::\d+)*\]\s*)+)$")


_FIRST_PERSON = re.compile(r"^(?:i|i'm|i’m|i've|i’ve|i'll|i’ll|i'd|i’d|my)\b", re.IGNORECASE)
# 'Ask yourself: "Am I acting without being attached to the outcome?"', also several such questions in a row, and
# 'Maybe the question isn't "how to stop being lazy"'.
_OWN_QUESTION = re.compile(r"^(?:(?:what|how|why|when|where|who)\s+)?(?:am|do|did|can|could|should|will|would|have|was)\s+i\b"
                           r".*\?$|^how\s+to(?:\s+[\w'\u2019-]+){1,8}[.,?]?$", re.IGNORECASE)
# 'What would you say to someone who says, "We've always done it this way"?': the words before the quotation.
_IMAGINED_SPEAKER = re.compile(r"\b(?:someone|somebody|anyone|a person|a friend|people)\s+(?:who|that)\s+(?:says?|said|tells you)"
                               r"\s*[,:]?\s*$", re.IGNORECASE)
# 'When you feel anger rising, ask: *What do you want to protect?*'
_ASKED = re.compile(r"\bask(?:s|ed|ing)?\b[^.?!]*$", re.IGNORECASE)
_SCRIPTURE_WORDS = re.compile(rf"\[{ID_PATTERN}\]|\b(?:krishna|kṛṣṇa|gita|lord|verse|scripture|arjuna|upanishads?|"
                              r"ramayana|rama|sita|patanjali|sutras?|yama|nachiketa|mahabharata|bhishma|vidura)\b", re.IGNORECASE)


def _self_talk(answer: str, match: re.Match) -> bool:
    """'You might tell yourself "I should just be strong."': imagined words, in a sentence that names no
    verse and no scripture, are what the student or someone else might say, not a quotation."""
    quote = match.group(1).strip()
    start = max(answer.rfind(c, 0, match.start()) for c in ".!?\n") + 1
    before = answer[start:match.start()]
    if not (_FIRST_PERSON.search(quote) or _OWN_QUESTION.search(quote) or _IMAGINED_SPEAKER.search(before)
            or (quote.endswith("?") and _ASKED.search(before))):
        return False
    ends = [i for i in (answer.find(c, match.end()) for c in ".!?\n") if i != -1]
    sentence = answer[start:min(ends) if ends else len(answer)].replace(match.group(0), " ")
    return not _SCRIPTURE_WORDS.search(sentence + " " + (quote if not _FIRST_PERSON.search(quote) else ""))


MAX_INTRODUCTION_WORDS = 6


def _only_quotes_the_verse_just_cited(sentence: str, previous: str, provided: dict[str, list[str]]) -> bool:
    """'... [BG4.13]. He says, "The system of four stations was created by Me."': the sentence adds nothing
    but the exact words of a verse cited in the sentence before it, so it needs no second citation."""
    quotes = [q for q in QUOTE.findall(sentence) if len(q.split()) >= MIN_QUOTE_WORDS]
    if not quotes or len(QUOTE.sub(" ", sentence).split()) > MAX_INTRODUCTION_WORDS:
        return False
    sources = [t for m in _MASKED_CITATION.findall(previous) for t in provided.get(m[1:-1].replace(":", "."), [])]
    return all(any(quote_found(q, s) for s in sources) for q in quotes)


# '... the fruits." [BG2:47] For you, ...': the full stop inside the closing mark also ends the sentence around it.
_FULL_STOP_IN_QUOTE = re.compile(r"([.?!])([\"”])((?:\s*\[[A-Z]{2,3}\d+(?::\d+)*\])*)(?=\s+[A-Z\"“]|\s*(?:\n|$))")


def _sentence_spans(answer: str, quotation_ends_sentence: bool = False) -> list[tuple[int, int, str]]:
    """The answer's sentences as (start, end, text), with citations written [BG2:47] in the text. A citation
    right after a sentence's full stop belongs to that sentence, and a quotation is one unit even when it
    holds several sentences.
    quotation_ends_sentence: a new sentence starts after a quotation that ends in a full stop."""
    # Every step keeps the length, so that positions still fit the answer.
    masked = answer.replace("\u2019", "'").replace("\u2018", "'")  # "didn’t say" is a denial too
    masked = _CITATION_DOT.sub(lambda m: m.group(0).replace(".", ":"), masked)  # "[BG2.47]" must not split a sentence
    if quotation_ends_sentence:
        masked = _FULL_STOP_IN_QUOTE.sub(r"\2\3\1", masked)
    masked = re.sub(r'(".*?"|“.*?”|\*[^*\n]+\*)', lambda m: re.sub(r"[.?!]", ",", m.group(0)), masked)
    return [(m.start(), m.end(), _TRAILING_CITATION.sub(r" \2\1", m.group(0)).strip())  # "x. [BG2:47]" -> "x [BG2:47]."
            for m in _SENTENCE.finditer(masked) if m.group(0).strip()]


def _masked_sentences(answer: str, quotation_ends_sentence: bool = False) -> list[str]:
    return [text for _, _, text in _sentence_spans(answer, quotation_ends_sentence)]


def sentences(answer: str) -> list[str]:
    """The answer's sentences, in the form leave_out takes."""
    return _masked_sentences(answer, quotation_ends_sentence=True)


VERSE_WORDS_IN_A_ROW = 8


def _verses_in_own_voice(sentence: str, provided: dict[str, list[str]]) -> set[str]:
    """The verses whose words a sentence uses, eight in a row, without quotation marks."""
    words = _squash(QUOTE.sub(" ", sentence)).split()
    runs = [" ".join(words[i:i + VERSE_WORDS_IN_A_ROW]) for i in range(len(words) - VERSE_WORDS_IN_A_ROW + 1)]
    return {v for v, texts in provided.items() if any(run in _squash(t) for run in runs for t in texts)} if runs else set()


def uncited_claims(answer: str, provided: dict[str, list[str]] | None = None) -> list[str]:
    """Sentences that say what Krishna or the Gita teaches, or speak a verse's words as the guide's own
    ("The bow Gandiva slips from my hand"), but carry no [BGx.y] citation. provided: as in check_grounding."""
    found = []
    previous = ""
    for text in _masked_sentences(answer):
        cited_before = {m[1:-1].replace(":", ".") for m in _MASKED_CITATION.findall(previous)}
        claim = _SCRIPTURE_CLAIM.search(text) or (_KRISHNA.search(previous) and _PRONOUN_CLAIM.search(text)) \
            or _verses_in_own_voice(text, provided or {}) - cited_before
        sums_up = _CONCLUSION.search(text) and _MASKED_CITATION.search(previous)
        if claim and not _MASKED_CITATION.search(text) and not text.endswith("?") and not _DENIAL.search(text) and not sums_up \
                and not _only_quotes_the_verse_just_cited(text, previous, provided or {}):
            found.append(text)
        previous = text
    return found


# For a guide that may only quote: how many words may stand around a verse's own words, and what may
# lead into them ('Krishna tells Arjuna, "..."'), so that no claim hides in the introduction
# ('Krishna says cheating becomes "a great devourer"').
MAX_WORDS_BEFORE_QUOTE = 12
MAX_WORDS_AFTER_QUOTE = 4
_LEADS_IN = re.compile(r"[:,]\s*$|\b(?:says?|said|asks?|asked|tells?|told|answers?|answered|adds?|added|reads?|that)"
                       r"(?:\s+\w+)?\s*$", re.IGNORECASE)


def _is_introduced_quotation(sentence: str, verse_ids: list[str], provided: dict[str, list[str]]) -> bool:
    """True for a short introduction followed by the exact words of one of these verses, and little else."""
    def words(text: str) -> int:
        return len(re.findall(r"\w[\w'-]*", _MASKED_CITATION.sub(" ", text)))
    sources = [t for v in verse_ids for t in provided.get(v, [])]
    end = 0
    for m in QUOTE.finditer(sentence):
        if len(m.group(1).split()) < MIN_QUOTE_WORDS:
            continue
        before = _MASKED_CITATION.sub(" ", sentence[end:m.start()])
        if words(before) > MAX_WORDS_BEFORE_QUOTE or (words(before) and not _LEADS_IN.search(before)):
            return False
        if not any(quote_found(m.group(1), s) for s in sources):
            return False
        end = m.end()
    return end > 0 and words(sentence[end:]) <= MAX_WORDS_AFTER_QUOTE


def retold_verses(answer: str, provided: dict[str, list[str]]) -> list[str]:
    """Sentences that cite a verse, or say what Krishna or a scripture says, in words that are not the
    verse's own. What the guide makes of a verse belongs in a sentence that claims nothing about scripture."""
    found = []
    previous = ""
    for text in _masked_sentences(answer, quotation_ends_sentence=True):
        cited = _MASKED_CITATION.findall(text)
        claim = _SCRIPTURE_CLAIM.search(text) or (_KRISHNA.search(previous) and _PRONOUN_CLAIM.search(text))
        if cited or (claim and not text.endswith("?") and not _DENIAL.search(text)):
            ids = [m[1:-1].replace(":", ".") for m in cited or _MASKED_CITATION.findall(previous)]
            if not _is_introduced_quotation(text, ids, provided):
                found.append(text)
        previous = text
    return found


_CUT = "\x00"
# "That means...", "So it...": a sentence that leans on the one before it.
_LEANS_ON_PREVIOUS = re.compile(r"^(?:and|but|so|yet|that|this|these|those|it|its|he|his|they|in other words|for example)\b", re.IGNORECASE)


MIN_SHARE_LEFT = 0.5


def leave_out(answer: str, unwanted: list[str]) -> str:
    """The answer without these sentences, without those after them that lean on them, and without a paragraph
    that would lose more than half of its words: what is left of one answers something nobody can see any more."""
    unwanted = set(unwanted)
    kept, position, cut = "", 0, False
    for start, end, text in _sentence_spans(answer, quotation_ends_sentence=True):
        between = answer[position:start]
        cut = text in unwanted or (cut and "\n" not in between and _LEANS_ON_PREVIOUS.search(text) is not None)
        # Cut words leave a mark, so that each paragraph can be weighed below.
        kept += between + (_CUT * len(answer[start:end].split()) if cut else answer[start:end])
        position = end
    paragraphs = []
    for p in re.split(r"\n\s*\n", kept + answer[position:]):
        lost, p = p.count(_CUT), " ".join(p.replace(_CUT, " ").split())
        if re.search(r"\w", p) and len(p.split()) >= MIN_SHARE_LEFT * (len(p.split()) + lost):
            paragraphs.append(p)
    return "\n\n".join(paragraphs)


def check_grounding(answer: str, provided: dict[str, list[str]],
                    speakers: dict[str, str] | None = None, conversation: bool = False,
                    quotable: list[str] | None = None, quote_only: bool = False) -> list[str]:
    """provided maps verse id -> its translation texts; speakers maps verse id -> speaker.
    conversation: a reply may skip citations, but any sentence about what the scripture teaches must cite.
    quote_only: such a sentence must also let the verse speak in its own words (see retold_verses).
    Returns problems; empty means grounded."""
    problems = []
    cited = cited_ids(answer)
    if conversation:
        problems += [f"claims what the Gita teaches without citing: {c[:60]!r}" for c in uncited_claims(answer, provided)]
    elif not cited:
        problems.append("no verse cited")
    if quote_only:
        problems += ["retells a verse instead of quoting it (copy the verse's own words in double quotes after a "
                     f"short introduction, and keep your own thoughts in separate sentences): {c[:60]!r}"
                     for c in retold_verses(answer, provided)]
    for verse_id in cited:
        if verse_id not in provided:
            problems.append(f"cites {verse_id}, which was not retrieved")
    # quotable: other text the reply may quote word for word (in a conversation, the student's messages).
    sources = [t for texts in provided.values() for t in texts] + list(quotable or [])
    matches = [m for m in list(QUOTE.finditer(answer)) + list(ITALIC_QUOTE.finditer(answer))
               if len(m.group(1).split()) >= MIN_QUOTE_WORDS]
    for match in matches:
        quote = match.group(1)
        if conversation and _self_talk(answer, match):
            continue
        if not any(quote_found(quote, s) for s in sources):
            problems.append(f"quotation not found in any provided translation: {quote[:60]!r}")
    if _ROLEPLAY.search(answer):
        problems.append("writes in a character's voice")
    lowered = answer.lower()
    for verse_id in cited:
        speaker = (speakers or {}).get(verse_id)
        if speaker and speaker != "Krishna" and speaker.lower() not in lowered:
            problems.append(f"cites {verse_id} without saying it is spoken by {speaker}")
    # Krishna speaks in the Gita and in some Mahabharata verses (marked with him as speaker),
    # not in the Upanishads, the Yoga Sutras or the Ramayana.
    for m in CITATION.finditer(answer):
        if m.group(1).startswith("BG") or (speakers or {}).get(m.group(1)) == "Krishna":
            continue
        start = max(answer.rfind(c, 0, m.start()) for c in ".?!\n")
        if _ONLY_KRISHNA.search(answer[start + 1:m.start()]):
            title = BY_PREFIX[VERSE_ID.fullmatch(m.group(1)).group(1)].title
            problems.append(f"attributes {m.group(1)} to Krishna, but it is from the {title}")
    return problems
