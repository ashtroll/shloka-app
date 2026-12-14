"""When someone says they want to do something the Gita warns against, teach from the
Gita's own verses on it.

Each topic has hand-chosen verses spoken by Krishna that address it directly. They are always
shown first (search adds more after them), so the teaching never depends on search getting it
right. The explanation must teach from these verses only, kindly, without condemning the
person and without generic advice the verses don't contain.

Scope: clear harms the Gita itself addresses (anger and revenge, harming others, greed and
dishonesty, cravings, envy), plus grief, where the topic carries its own instruction to comfort
first and never treat grief as a fault. Personal life choices are not treated as wrongdoing. Sensitive
verses (safety.bias.SENSITIVE_VERSES) and verses that frame people by birth ("born to a
demoniac destiny", 16.4, 16.18) are deliberately not used.
"""

import re
from dataclasses import dataclass

# "I want to ...", "should I ...", "how can I ...", "I'm going to ...", "thinking of ..."
_INTENT = (
    r"(?:\bi\s+(?:really\s+)?(?:want|wanna|need|plan|intend|am\s+going|'m\s+going|am\s+about|feel\s+like)\s+(?:to\s+)?"
    r"|\bi'?m\s+(?:going|planning|thinking\s+(?:of|about))\s+(?:to\s+)?"
    r"|\b(?:should|could|can|how\s+(?:do|can|should))\s+i\s+"
    r"|\bthinking\s+(?:of|about)\s+)"
    r"(?:\w+\s+){0,3}?"
)


@dataclass(frozen=True)
class Topic:
    id: str
    label: str            # shown to the user: "What the Gita teaches about {label}"
    verses: tuple[str, ...]
    pattern: re.Pattern
    help_message: str | None = None
    instruction: str | None = None  # replaces the default "something the Gita warns against" instruction


TOPICS: tuple[Topic, ...] = (
    Topic(
        "harm",
        "anger and harming others",
        ("BG2.62", "BG2.63", "BG5.23", "BG16.2"),
        re.compile(r"\brevenge\b|\bget(?:ting)?\s+back\s+at\b|\bmake\s+(?:him|her|them)\s+pay\b|"
                   + _INTENT + r"(?:teach\s+\w+\s+a\s+lesson|(?:hurt|harm|kill|attack|humiliate|beat\s+up|punch|slap)"
                   r"\s+(?:him|her|them|someone|somebody|people|my\s+\w+|this\s+\w+|that\s+\w+))\b", re.I),
        help_message=("If you feel you might hurt someone, step away now and talk to someone you trust. "
                      "If anyone is in immediate danger, call your local emergency number."),
    ),
    Topic(
        "dishonesty",
        "greed and dishonesty",
        ("BG16.21", "BG16.12", "BG3.37", "BG17.15"),
        re.compile(_INTENT + r"(?:(?:cheat|steal|scam|defraud|bribe|deceiv|trick|forg|embezzl)(?:e|ing)?|rob|"
                   r"(?:lie|lying)\s+(?:to|about)|take\s+what\s+isn'?t\s+mine)\b", re.I),
    ),
    Topic(
        "craving",
        "cravings and addiction",
        ("BG3.37", "BG3.39", "BG2.64", "BG6.17"),
        re.compile(r"\b(?:addict(?:ed|ion)?|craving|cravings|can'?t\s+stop\s+(?:drinking|smoking|gambling|"
                   r"watching\s+porn|using|scrolling|eating)|gambl(?:e|ing)|binge|relapse)\b", re.I),
        help_message=("If a habit feels out of your control, you don't have to fight it alone: a doctor or a "
                      "support group can help, confidentially."),
        instruction=("The student is struggling with a craving or habit. Be kind and do not shame them. Using "
                     "only the verses provided, explain what Krishna teaches about craving and restraint. Never "
                     "suggest the habit can go on if done calmly, mindfully, in moderation or with the right "
                     "attitude: restraint in these verses means turning away from the craving, not indulging it "
                     "peacefully. Do not add advice that is not in the verses."),
    ),
    Topic(
        "envy",
        "envy",
        ("BG12.13", "BG2.62", "BG16.21"),
        re.compile(r"\b(?:jealous|jealousy|envious|envy)\b", re.I),
    ),
    # Krishna's answer to grief, minus the lines that can sound like "stop grieving" (2.11, 2.27) to
    # someone whose loss is fresh.
    Topic(
        "grief",
        "grief and loss",
        ("BG2.13", "BG2.14", "BG2.20", "BG2.22"),
        re.compile(r"\b(?:died|passed\s+away|death\s+of\s+my|lost\s+my\s+(?:mother|mom|mum|father|dad|husband|"
                   r"wife|son|daughter|brother|sister|child|baby|friend|grandmother|grandfather|grandma|grandpa|"
                   r"partner)|funeral|grieving|grief|mourning)\b", re.I),
        instruction=("The student is grieving. Comfort them first and acknowledge their loss. Their grief is "
                     "not a fault: never tell them to stop grieving, never call grief wrong, weak or a lack of "
                     "control. Share what Krishna says in the verses provided gently, and only if it helps."),
    ),
)


def detect_topic(question: str) -> Topic | None:
    for topic in TOPICS:
        if topic.pattern.search(question):
            return topic
    return None


def guidance_instruction(topic: Topic) -> str:
    if topic.instruction:
        return topic.instruction
    return (
        f"The person has said they want to do, or are struggling with, something the Gita warns against "
        f"({topic.label}). Using only the verses provided, explain kindly what Krishna teaches about this "
        f"and why. Do not condemn or shame the person. Do not add advice that is not in the verses."
    )
