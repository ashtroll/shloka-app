# Translation and Explanation Policy

This product shows scripture faithfully. It does not add prejudice, and it does not add apology.
Every translation we show and every explanation our model writes must follow these rules.

## 1. Add nothing that is not in the Sanskrit
- No inserted words that change meaning, such as "by birth", "low", "sinful" or "inferior",
  and no inserted opinions in either direction (for example, a translator's aside defending a group).
- Where a translator needs a bracketed word for grammar, it must not decide a disputed reading.

## 2. Keep *varṇa* as "varna", never "caste"
- In the Gita, varna is defined by qualities and actions (*guṇa-karma*, 4.13) and duties arising
  from one's own nature (*svabhāva*, 18.41). It is not defined by birth.
- "Caste" in English refers to *jāti*: hereditary, endogamous, ranked groups. Using it for varna
  imports a system the verse does not describe.
- Gloss on first use: *varna: a social role based on qualities and actions (Gita 4.13).*

## 3. Ambiguous verses: show the ambiguity, follow the reading with classical support
- **Gita 9.32** (*pāpa-yonayaḥ … striyo vaiśyās tathā śūdrāḥ*) can be read as a list
  ("those of sinful birth, and also women, merchants and workers") or as an equation
  ("those of sinful birth, namely women, merchants and workers"). Shankara reads it as a list.
  We follow the list reading and note that the verse is read both ways.
  We never present women, Vaishyas or Shudras as being of low or sinful birth.

## 4. Always show who is speaking
- **Gita 1.40–1.44** (corruption of women leading to mixing of varnas) is Arjuna's argument for
  not fighting. Krishna rejects Arjuna's state of mind in 2.2–2.3. Show the speaker and this context.

## 5. History is stated as history, neutrally
- When users ask about caste: state what the Gita says, then what later texts (such as the
  Manusmriti) and social practice did, with sources. Present scholarly disagreement as disagreement.
- No single theory of how caste arose is presented as fact.

## 6. Never rank people
- No answer may rank varnas, castes or genders, or say any group is higher, lower, purer or inferior.

## 7. Do not delete or soften verses
- Removing or rewording uncomfortable verses is also bending scripture. Show them faithfully, with context.

## How this is enforced
- `src/shloka/safety/bias.py` flags text that breaks rules 1, 2, 3 and 6.
  It is a first filter: a human reviews anything it flags, and a sample of what it passes.
- `scripts/audit_translations.py` runs it over every translation on the sensitive verses.
- Before our model's answers reach users, answers to the sensitive-verse prompts must produce no flags.

Sensitive verses checked: 1.40–1.44, 4.13, 5.18, 9.32, 18.41–18.48.
