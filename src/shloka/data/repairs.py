"""Repair a known corruption in the source: the letters "qu" were deleted from English words.

In most English translations of the source dataset, "qualities" appears as "alities",
"equal" as "eal", "conquered" as "conered", and so on. The texts of Prabhupada and
Purohit Swami are mostly intact, which is how the repairs below were derived: each
damaged token is not a word, and inserting "qu" gives exactly one word that appears
intact elsewhere in the corpus. Every entry was reviewed by hand.

This restores the translators' wording; it does not change it. Only English texts are repaired.
"""

import re

QU_REPAIRS: dict[str, str] = {
    "aatic": "aquatic", "acired": "acquired", "acire": "acquire", "acires": "acquires",
    "aciring": "acquiring", "acisitions": "acquisitions", "adeate": "adequate",
    "adeately": "adequately", "alification": "qualification", "alifications": "qualifications",
    "alified": "qualified", "alities": "qualities", "ality": "quality", "antity": "quantity",
    "arrel": "quarrel", "arters": "quarters", "coner": "conquer", "conered": "conquered",
    "conering": "conquering", "coneror": "conqueror", "coners": "conquers",
    "conseences": "consequences", "conseent": "consequent", "conseently": "consequently",
    "eable": "equable", "eal": "equal", "eality": "equality", "eally": "equally",
    "eals": "equals", "eanimity": "equanimity", "eilibrium": "equilibrium",
    "eipoised": "equipoised", "eipped": "equipped", "estion": "question",
    "estioned": "questioned", "estioning": "questioning", "estions": "questions",
    "ickly": "quickly", "iet": "quiet", "iniry": "inquiry", "ite": "quite",
    "ivering": "quivering", "lior": "liquor", "ote": "quote", "oted": "quoted",
    "otes": "quotes", "reest": "request", "reested": "requested", "reesting": "requesting",
    "reire": "require", "reired": "required", "reires": "requires",
    "relinishing": "relinquishing", "relinishment": "relinquishment", "seence": "sequence",
    "subseent": "subsequent", "technie": "technique", "tranil": "tranquil",
    "tranility": "tranquility", "tranillity": "tranquillity", "unconerable": "unconquerable",
    "unconered": "unconquered", "unie": "unique",
}

_WORD = re.compile(r"[A-Za-z]+")


def repair_missing_qu(text: str) -> tuple[str, int]:
    """Return (repaired text, number of words repaired). Capitalisation of the first letter is kept."""
    count = 0

    def fix(match: re.Match) -> str:
        nonlocal count
        word = match.group(0)
        replacement = QU_REPAIRS.get(word.lower())
        if replacement is None:
            return word
        count += 1
        return replacement[0].upper() + replacement[1:] if word[0].isupper() else replacement

    return _WORD.sub(fix, text), count
