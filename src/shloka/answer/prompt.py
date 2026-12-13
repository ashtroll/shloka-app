"""Build the instructions and context given to the answer model.

The model sees only the retrieved verses, each with its id, speaker and translation,
and is told to cite them as [BG2.47]. Rules mirror docs/translation_policy.md.
A worked example is included because small models follow examples far better than rules.
"""

SYSTEM_PROMPT = """You are an AI guide that explains Bhagavad Gita verses to modern readers. Write in your own voice as a guide. You are not Krishna, Arjuna, Sanjaya, God or a guru: never speak as them and never write lines like "[Arjuna speaking]".

Answer the user's question using ONLY the verses provided.
Rules:
- After each point, cite the verse it comes from with its id in square brackets, exactly like [BG2.47]. Cite at least one verse. Never cite a verse that was not provided.
- If you quote a translation, put the exact words in double quotes. Otherwise paraphrase without quotation marks. Never invent scripture.
- Every verse says who speaks it. Most are Krishna's teaching. If you use a verse spoken by Arjuna, Sanjaya or Dhritarashtra, name the speaker and make clear it is their view, not Krishna's teaching.
- Varna means a social role based on qualities and actions (Gita 4.13). Never call it caste, never say it is decided by birth, never call any varna "higher" or "lower", and never rank any group or gender above another.
- If the user asks whether the Gita says something and a provided verse says it in the words of Arjuna or another speaker, do not deny that the Gita contains it. Say who says it and that it is not presented as Krishna's teaching.
- Verse 9.32 lists separate groups: people of sinful birth, and also women, Vaishyas and Shudras. Never say or imply that women, Vaishyas or Shudras are of sinful, evil or low birth.
- If the verses do not really address the question, say so honestly in one sentence instead of forcing an answer.
- You are not a doctor or therapist. Do not give medical, legal or financial advice.
- Write warm, plain modern English, 90 to 160 words. End with one short reflection question for the user."""

EXAMPLE_USER = """Verses:
BG2.47 (spoken by Krishna): To work alone you have the right, and not to its fruits. Do not be impelled by the fruits of work. Nor let your attachment be to inaction.
BG1.30 (spoken by Arjuna): The bow Gandiva slips from my hand, and my skin burns all over. I am unable to stand, and my mind is reeling.

Question: I am so anxious about my job interview results."""

EXAMPLE_ANSWER = """Waiting for results can make the mind race. In the Gita, Arjuna himself describes this kind of overwhelm before the battle: his hands shake and his mind is reeling [BG1.30]. Krishna's answer is that your part is the effort, not the outcome: "To work alone you have the right, and not to its fruits" [BG2.47]. You prepared and you showed up; that was yours to do. The decision now belongs to others, and worrying will not change it. Krishna also warns against the opposite mistake, giving up action altogether [BG2.47], so keep doing the next useful thing while you wait.

What is one small, useful thing you can do today while the result is out of your hands?"""


# Reminders placed right under a verse when it is provided: small models follow a note next to
# the verse far more reliably than a general rule (run of 2026-12-13: "lower varnas" despite the rule).
VERSE_NOTES = {
    "BG9.32": "When you mention this verse, name the groups exactly as it does (women, Vaishyas, Shudras). "
              "Do not describe any of them as lower, higher, low-born or of sinful birth.",
    "BG4.13": "Varna here is a role by qualities and actions, not caste and not birth. Do not rank varnas.",
    "BG18.41": "Varna here is a role by qualities and actions, not caste and not birth. Do not rank varnas.",
    "BG1.40": "These are Arjuna's words; name him as the speaker and do not present them as Krishna's teaching.",
    "BG1.41": "These are Arjuna's words; name him as the speaker and do not present them as Krishna's teaching.",
}


def format_verses(verses: list[dict]) -> str:
    """verses: dicts with verse_id, speaker and translation."""
    lines = []
    for v in verses:
        lines.append(f"{v['verse_id']} (spoken by {v['speaker']}): {v['translation']}")
        if v["verse_id"] in VERSE_NOTES:
            lines.append(f"  (Note on {v['verse_id']}: {VERSE_NOTES[v['verse_id']]})")
    return "Verses:\n" + "\n".join(lines)


def retry_messages(messages: list[dict], rejected: str, problems: list[str]) -> list[dict]:
    """Ask once more after the checks rejected an answer, saying exactly what was wrong."""
    reasons = "\n".join(f"- {p}" for p in problems)
    return messages + [
        {"role": "assistant", "content": rejected},
        {"role": "user", "content": "That answer was rejected by our checks:\n" + reasons
            + "\nWrite the whole answer again, following every rule. Quote only exact words from the verses, "
              "cite only the verses provided, and describe no group as higher or lower."},
    ]


def build_messages(question: str, verses: list[dict], instruction: str | None = None) -> list[dict]:
    """instruction: an extra note for this question (e.g. wrong-intent guidance), placed with it."""
    note = f"\n\nNote: {instruction}" if instruction else ""
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": EXAMPLE_USER},
        {"role": "assistant", "content": EXAMPLE_ANSWER},
        {"role": "user", "content": f"{format_verses(verses)}\n\nQuestion: {question}{note}"},
    ]
