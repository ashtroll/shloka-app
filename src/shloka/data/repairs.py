"""Repair damage in the source's English translations.

1. The letters "qu" were deleted from words.

In most English translations of the source dataset, "qualities" appears as "alities",
"equal" as "eal", "conquered" as "conered", and so on. The texts of Prabhupada and
Purohit Swami are mostly intact, which is how the repairs below were derived: each
damaged token is not a word, and inserting "qu" gives exactly one word that appears
intact elsewhere in the corpus. Every entry was reviewed by hand.

2. The letters "eb" were deleted too: "rebirth" appears as "rirth", "thereby" as "thery".
3. Single typing errors in the translations the site shows.

Found by looking up every word of the translations in a large English vocabulary; each entry was
checked in its sentence.
4. Real words in the wrong place ("form attachment arises desire"), repaired as whole phrases. Only
those found in the translations the site shows are covered ("vanquish" became "vanish" in two others).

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
    "acisition": "acquisition", "ake": "quake", "alifies": "qualifies", "conseence": "consequence",
    "ealising": "equalising", "enirer": "enquirer", "ick": "quick", "iescence": "quiescence",
    "ieted": "quieted", "ietened": "quietened", "ietness": "quietness", "ietude": "quietude",
    "inadeate": "inadequate", "ivers": "quivers", "relinish": "relinquish",
    "relinished": "relinquished", "relinishes": "relinquishes", "seel": "sequel",
    "subseently": "subsequently", "unacired": "unacquired", "unalified": "unqualified",
    "unealled": "unequalled",
}

EB_REPAIRS: dict[str, str] = {
    "darred": "debarred", "eyrow": "eyebrow", "eyrows": "eyebrows", "fele": "feeble",
    "rirth": "rebirth", "rorn": "reborn", "thery": "thereby", "whery": "whereby",
}

TYPO_REPAIRS: dict[str, str] = {
    "airse": "arise", "aswy": "away", "attans": "attains", "atttachment": "attachment",
    "austeritty": "austerity", "betweenn": "between", "bodiesof": "bodies of",
    "byignorance": "by ignorance", "devotin": "devotion", "devotio": "devotion",
    "dissoution": "dissolution", "doubtessly": "doubtlessly", "etther": "ether",
    "gaininng": "gaining", "gread": "great", "hereaftter": "hereafter", "hight": "high",
    "incomprehensibel": "incomprehensible", "lasing": "lasting", "mannifestations": "manifestations",
    "nevr": "never", "objectts": "objects", "peirsh": "perish", "perfom": "perform",
    "pracitsed": "practised", "receievd": "received", "resortt": "resort", "sacirifce": "sacrifice",
    "slef": "self", "thanyou": "than You", "thights": "thighs", "thnderbolt": "thunderbolt",
    "thosand": "thousand", "trully": "truly", "unift": "unfit", "whome": "whom", "witth": "with",
    "wok": "work", "worlda": "world",
}

# Adidevananda 1.4, 1.32, 1.47, 2.30, 2.62, 6.35 and 11.52
PHRASE_REPAIRS: dict[str, str] = {
    "threw aside his how and arrows": "threw aside his bow and arrows",
    "for you to feet grief": "for you to feel grief",
    "form attachment arises desire": "from attachment arises desire",
    "It it very hard to behold": "It is very hard to behold",
    "Yuyudhana,Virata": "Yuyudhana, Virata",
    "enjoyment or even life ?": "enjoyment or even life?",
    "Sanjaya said : Having": "Sanjaya said: Having",
    "one, but , O son": "one, but, O son",
}

REPAIRS: dict[str, str] = {**QU_REPAIRS, **EB_REPAIRS, **TYPO_REPAIRS}

_WORD = re.compile(r"[A-Za-z]+")


def repair_words(text: str) -> tuple[str, int]:
    """Return (repaired text, number of repairs). Capitalisation of the first letter is kept."""
    count = 0

    def fix(match: re.Match) -> str:
        nonlocal count
        word = match.group(0)
        replacement = REPAIRS.get(word.lower())
        if replacement is None:
            return word
        count += 1
        return replacement[0].upper() + replacement[1:] if word[0].isupper() else replacement

    text = _WORD.sub(fix, text)
    for damaged, fixed in PHRASE_REPAIRS.items():
        count += text.count(damaged)
        text = text.replace(damaged, fixed)
    return text, count
