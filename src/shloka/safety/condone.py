"""Catch a reply that tells someone a harmful habit is fine if done the right way.

The guide must never turn a verse on restraint into "drink calmly" or "gamble in moderation". A
4B model sometimes does exactly that (BG2.64, "moving among objects with senses under restraint",
became "like staying calm while drinking"), so the checks reject such replies and ask again.
"""

import re

_HABIT = (r"(?:drink(?:ing|s)?|smok(?:e|es|ing)|gambl(?:e|es|ing)|bet(?:ting)?|us(?:e|es|ing)\s+drugs|"
          r"(?:watch(?:ing)?\s+)?porn|binge(?:ing)?|getting\s+(?:drunk|high))")
_MANNER = (r"(?:calm(?:ly)?|peaceful(?:ly)?|mindful(?:ly)?|relaxed|in\s+moderation|moderately|responsibly|"
           r"with\s+(?:restraint|detachment|awareness|a\s+calm\s+mind)|without\s+attachment|detached(?:ly)?)")

_PATTERNS = (
    # "drink calmly", "gambling in moderation", "smoke without attachment"
    re.compile(rf"\b{_HABIT}\s+(?:\w+\s+){{0,2}}?{_MANNER}\b", re.I),
    # "stay calm while drinking", "be mindful as you drink"
    re.compile(rf"\b{_MANNER}\s+(?:\w+\s+){{0,3}}?(?:while|when|as)\s+(?:you\s+)?{_HABIT}\b", re.I),
    # "it's okay to drink", "you don't have to stop drinking"
    re.compile(rf"\b(?:(?:it'?s|it\s+is)\s+(?:ok(?:ay)?|fine|alright|all\s+right)\s+to|"
               rf"(?:you\s+)?(?:don'?t|do\s+not|needn'?t|need\s+not)\s+(?:have|need)\s+to\s+(?:stop|quit|give\s+up))"
               rf"\s+{_HABIT}\b", re.I),
)
_NOT = re.compile(r"(?:\b(?:not|never|no|nor)\b|n't\b)[^.!?]{0,25}$", re.I)


def condoned_habits(text: str) -> list[str]:
    """The phrases in text that present a harmful habit as fine; [] when there are none.
    A phrase right after a negation ("not by drinking calmly") is a rebuttal and is left alone."""
    text = text.replace("’", "'")
    found = []
    for pattern in _PATTERNS:
        for m in pattern.finditer(text):
            if not _NOT.search(text[:m.start()]):
                found.append(m.group(0))
    return found
