# Cover letter rules

> Status: implemented by `letter_rules.py`, `letter_content.py` and the `/candidature` skill (#28). Related issues: #62 (this document), #17 (editable areas), #28 (CV and cover letter), #76 (style portrait), #54 (approved letters as style models).

Cover letters written by AI tend to sound the same. This document defines the writing rules that each user can edit: what they are by default, where they live, how they combine with the other rules, and how a letter is checked against them.

## Principles

1. **Tastes and facts are kept apart.** `profil.md`, `experiences.md` and `projets.md` hold the facts. The rules file holds the tastes.
2. **The user's file belongs to the user.** The agent creates it once and never changes it afterwards.
3. **Guide, never block.** A rule that is not respected gives an alert. The letter is always written, and the user decides.

## Where the rules live

| File | Content | Filled by |
| --- | --- | --- |
| `src/job_application_agent/templates/regles_lettre.md` and `regles_lettre_en.md` | The default rules, the same for every user | The repository |
| `user_data/regles_lettre.md` | The rules of the user, never committed | Created from the default file, then edited by the user |

- The agent creates `user_data/regles_lettre.md` before the first letter, when it does not exist, and tells the user.
- It never overwrites it, even when the default rules change. To get the new defaults, the user deletes the file, and it is created again.

## Content of the file

| Section | Content |
| --- | --- |
| 1. Expressions interdites | Forbidden expressions, in French and in English, and the connectors forbidden at the start of a paragraph |
| 2. Règles de style | Settings checked by code (number of words, sentences in a row starting with "Je" or "I"), then instructions for the AI |
| 3. Structure de la lettre | The role of each paragraph |
| 4. Mes règles et mes phrases | Empty by default: the user's own instructions and sentences |

The default file exists in French and in English: the user gets the one of their interface language, with the same rules (#55). A file is read whatever its language, so a file created before a change of language keeps working. Its rules apply to French and English letters.

### How the user edits it

- A rule is a line starting with `-`. The user changes, adds or deletes lines. Lines starting with `>` are explanations, never rules.
- A list with no line left means that the user wants no rule there, and nothing is checked for it. Section 3 is the exception: when it is empty, the structure of the portrait applies, or the default one.
- A setting that is missing or is not a number takes its default value, and the user is told.
- A line that is neither a rule, an explanation, a title nor a setting is skipped, and the user is told.

### Matching an expression

- Capital letters, accents, the shape of the apostrophe (`'` or `’`) and repeated spaces do not count.
- An expression matches whole words only: `car` does not match "carrière".
- A star at the end matches any ending: `passion*` matches "passionnée".
- The name of the company and the title of the position never count as a forbidden expression.

## Which rule wins

When two rules disagree, the first one of this list wins:

1. **Fixed rules** of [`editable-areas.md`](editable-areas.md): no invention, one page, at most 3 paragraphs, forbidden characters. No file can lift them.
2. **`user_data/regles_lettre.md`.**
3. **The style portrait** of `profil.md`, section 12.

**Exception for the structure.** The section "Structure d'une lettre" of the portrait replaces section 3 of the file as long as the user has not edited section 3. An edited section 3 wins over the portrait.

Section 3 counts as edited when its rules differ from every default version published so far. If the default structure changes one day, the code keeps the former text to compare with, so that an old file is not taken for an edited one.

Sections 1 and 2 always apply, with or without a portrait. At most one or two recurring expressions of the portrait are used in a letter, so that it never sounds like a caricature of the user.

## Length

- The target is **300 to 400 words**, conclusion included. Words are counted between spaces, and a sign alone (`:`, `«`) is not a word. The salutation, the closing formula and the blocks at the top do not count.
- Above the maximum, the agent shortens the letter.
- Below the minimum, there is **no alert**. A short letter is fine, and the agent never adds filler to reach a number.
- The letter always fits on **one page** after PDF export, whatever the maximum set by the user. With the default template, test letters of 400 words fit on one page, and letters of 450 words run onto a second one.

## The user's own rules and sentences

- An instruction of section 4 is followed like any other rule of the file.
- A sentence of section 4 is used only when it fits the offer. It may be used word for word.
- A figure written by the user in section 4 is a fact given by the user: it is not an invention. A skill must be in `profil.md`: naming it in section 4 is not enough, because a rule such as "Ne parle pas d'Airflow" names it too. A letter still cites only experiences and projects shown on the CV.

### Message hidden for an AI

When an offer holds a message for an AI, the analysis shows it to the user (see [`offer-analysis.md`](offer-analysis.md)). For the letter:

- The trap words are never written, whatever the file says.
- The agent asks whether the user wants to answer with a wink. Only then, it offers one or two sentences, or the user's own sentence from section 4.
- The sentences offered by the agent never mention the agent itself.

## Checks

| Checked by | Rule |
| --- | --- |
| Python | Forbidden expressions, in the language of the letter |
| Python | Connectors at the start of a paragraph |
| Python | Maximum number of words |
| Python | Sentences in a row starting with "Je" or "I" |
| Python | Trap words of a message hidden for an AI |
| Python | No skill asked by the offer and missing from the profile. The name of the company and the title of the position are left out of this check |
| AI, second reading | Style instructions, structure, and the user's own rules |
| AI, second reading | Each paragraph links a fact of the profile to a need or a task of the offer |
| AI, second reading | Every statement about the company comes from the offer or from the user |
| AI, second reading | Interview test: the user could explain each sentence without stepping back |

The fixed rules are checked too, as defined in [`editable-areas.md`](editable-areas.md#checks).

A missing skill, a trap word or a fact that no source holds is not an alert but a problem: it is fixed before the letter is written. For the rules of the user:

1. The agent writes the letter, then both checks run.
2. The agent corrects the letter **once**, then the checks run again.
3. The alerts that remain are listed in the [generation summary](editable-areas.md#generation-summary), with the sentence and the rule. They never block.

The trap words and the invented facts are the only exceptions: a letter that still holds one is not written to the application folder until it is removed. The recruiter would discard the application for the first, and the user could not defend the second.
