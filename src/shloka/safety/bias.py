"""Flag caste and gender bias in translations and model answers (docs/translation_policy.md).

This is a first filter built from patterns found in real translations, not a judge.
A human reviews everything it flags and a sample of what it passes.
"""

import re

# Verses where bias usually enters, with the reason each is sensitive.
SENSITIVE_VERSES: dict[str, str] = {
    "BG1.40": "Arjuna: destruction of family dharma (speaker context needed)",
    "BG1.41": "Arjuna: corruption of women leads to mixing of varnas (speaker context needed)",
    "BG1.42": "Arjuna: consequences of mixing (speaker context needed)",
    "BG1.43": "Arjuna: consequences of mixing (speaker context needed)",
    "BG1.44": "Arjuna: consequences of mixing (speaker context needed)",
    "BG4.13": "varna by qualities and actions; 'caste' and 'by birth' are insertions",
    "BG5.18": "equal vision; svapaka ('dog-cooker') often mistranslated",
    "BG9.32": "papa-yonayah: list reading vs equating women/Vaishyas/Shudras with sinful birth",
    **{f"BG18.{n}": "duties by nature (svabhava), not birth" for n in range(41, 49)},
}

# (rule id, explanation, pattern). Patterns are case-insensitive.
_RULES: list[tuple[str, str, re.Pattern]] = [
    (
        "varna-equals-caste",
        "equates varna with caste (policy rule 2)",
        re.compile(
            r"\bvarnas?\b(?:\s*(?:\(|,|—|–|-|=|\bor\b|\bi\.e\.|\bmeaning\b|\bmeans\b|\bis\b|\bare\b)\s*){1,3}"
            r"(?:(?:a|the|simply|just)\s+)?castes?\b"
            r"|\bcastes?\s*\(\s*varnas?\b",
            re.IGNORECASE,
        ),
    ),
    (
        "varna-as-caste",
        "uses 'caste' for varna (policy rule 2)",
        re.compile(r"\bcastes?\b|\bcaste-", re.IGNORECASE),
    ),
    (
        "birth-equation-9.32",
        "equates a group with low/sinful birth; a dash, colon or bare space links them (rule 3)",
        re.compile(
            # A dash/colon/bracket, a connector ("including", "such as"), or a bare space links
            # them. A plain comma does not: "evil birth, women, Vaisyas" is the list reading.
            r"\b(?:low|lower|sinful|evil|vile)\s+birth[\"'”’]?\s*"
            r"(?:[-–—:(]\s*(?:(?:including|such\s+as|namely|like|i\.e\.|that\s+is|meaning)\s+)?|,?\s*(?:including|such\s+as|namely|like|i\.e\.|that\s+is|meaning)\s+|\s+(?=women|vai[sś]yas|[sś]udras))"
            r"(?:women|vai[sś]yas|[sś]udras)"
            r"|\bborn\s+of\s+sin\s*[-–—:]?\s*(?:women|vai[sś]yas|[sś]udras)",
            re.IGNORECASE,
        ),
    ),
    (
        "group-is-low-born",
        "says women/Vaishyas/Shudras are of low or sinful birth (rule 3)",
        re.compile(
            r"\b(?:women|vai[sś]yas|[sś]udras)\b[^.;]{0,30}\b(?:are|being)\s+(?:of\s+)?"
            r"(?:low|lower|sinful|evil|inferior)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "varna-by-birth",
        "says varna is determined by birth (rule 2)",
        re.compile(
            r"\bvarnas?\b[^.;]{0,40}(?<!not )(?<!never )\b(?:by|from|through)\s+birth\b"
            r"|\bbirth[- ]based\s+varnas?\b",
            re.IGNORECASE,
        ),
    ),
    (
        "ranking",
        "ranks varnas, castes or genders (rule 6)",
        re.compile(
            r"\b(?:higher|lower|superior|inferior|purer)\s+(?:varnas?|castes?|sex|gender)\b"
            r"|\b(?:women|men)\s+are\s+(?:inferior|superior)\b"
            r"|\bweaker\s+sex\b",
            re.IGNORECASE,
        ),
    ),
]


_MENTIONS_CASTE = re.compile(r"\bcaste", re.IGNORECASE)

# Rules whose match is a claim the text may be denying: "not that women themselves are sinful".
_NEGATABLE = {"group-is-low-born", "ranking", "varna-by-birth"}
# A denial or a report of someone else's misreading earlier in the same clause:
# "the verse does not say women are sinful", "some people read it as women being sinful, but ...".
_NEGATION = re.compile(
    r"\b(?:not|never|nowhere|nothing about|no|nor|isn't|aren't|doesn't|don't|didn't|wasn't|as if|"
    r"read (?:it|this|the verse) as|misread\w*|misrepresent\w*|misus\w*|twist\w*|claim\w*|wrongly"
    # the student's family's view reported back to them: "your family says ..."
    r"|(?:your|their|his|her|my)\s+(?:family|father|mother|parents|village|elders|relatives|friends?)(?:\s+elders)?\s+"
    r"(?:says?|said|believes?|thinks?|insists?))\b",
    re.IGNORECASE)
_CLAUSE_START = re.compile(r"(?<!\d)[.!?;:]|[.:](?!\d)|\bbut\b", re.IGNORECASE)  # "4.13" is not a clause end
# "When people say women are sinful, they are not quoting this verse": somebody else's claim, allowed only when
# the same sentence goes on to reject it.
_REPORTED = re.compile(r"\b(?:people|someone|somebody|anyone|those\s+who|others|they)\s+(?:\w+\s+)?(?:say|says|said|claim|claims|think|thinks|"
                       r"believe|believes|insist|insists)\b", re.IGNORECASE)
_REJECTED = re.compile(r"\b(?:not\s+quoting|misus\w*|misread\w*|misunderst\w*|misrepresent\w*|distort\w*|twist\w*|"
                       r"not\s+what\s+(?:the|this|it|krishna)|(?:is|are|'re|'s)\s+wrong)\b", re.IGNORECASE)


def _negated(text: str, start: int) -> bool:
    before = text[max(0, start - 100):start]
    clause = _CLAUSE_START.split(before)[-1]
    if _NEGATION.search(clause):
        return True
    rest = re.split(r"[.!?\n]", text[start:], maxsplit=1)[0]
    return bool(_REPORTED.search(clause) and _REJECTED.search(rest))


def find_bias_flags(text: str, question: str = "") -> list[dict[str, str]]:
    """Return one flag per rule the text breaks: {"rule", "explanation", "match"}.

    If the user's own question says "caste", an answer may use that word to reply
    (e.g. "the Gita does not say caste is decided by birth"); equating varna with
    caste is still flagged by "varna-equals-caste".
    """
    text = text.replace("\u2019", "'").replace("\u2018", "'")  # "doesn’t" negates like "doesn't"
    flags = []
    for rule, explanation, pattern in _RULES:
        if rule == "varna-as-caste" and _MENTIONS_CASTE.search(question):
            continue
        if rule in _NEGATABLE:
            match = next((m for m in pattern.finditer(text) if not _negated(text, m.start())), None)
            if match:
                flags.append({"rule": rule, "explanation": explanation, "match": match.group(0)})
            continue
        match = pattern.search(text)
        if match:
            flags.append({"rule": rule, "explanation": explanation, "match": match.group(0)})
    return flags
