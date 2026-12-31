# Onboarding

> Status: phase 1 specification. Related issues: #16 (this document), #14 (`profil.md` structure), #15 (archive files), #54 (approved cover letters as style models), #55 (English interface), #57 (experience and project files), #58 (GitHub repositories), #18 (CV template).

Onboarding is the short conversation the agent has with the user on the first run. It collects what the LinkedIn archive cannot tell, and writes the answers into `profil.md`. The same first run also builds `experiences.md` and `projets.md` (see [`experience-project-files.md`](experience-project-files.md)). This document defines when onboarding runs, the interface language, the questions, the expected answer formats, and how the writing style is captured.

## Principles

1. **Ask only what the archive cannot tell.** Everything the archive contains is pre-filled first (see [`archive-files.md`](archive-files.md)). The agent never asks for a value it already has.
2. **Answers go into `profil.md`.** The conversation is only a way to fill the file. `profil.md` remains the single source of truth and the only place to correct a value (see [`profil-structure.md`](profil-structure.md)). Every answer is written with `<!-- src: user -->`.
3. **Never blocking.** A required question the user skips, or a run with no one to answer (for example a script), leaves the field as `[INCOMPLETE]`. The user can fill it later in `profil.md`.
4. **A human always decides.** The agent asks, writes and reminds. It never acts on the user's behalf.
5. **Two separate languages.** The *interface language* is chosen once, at onboarding, and applies to everything the user reads: questions, `profil.md` labels, reminders and error messages. The *document language* always follows the language of the job offer. An English-speaking user can receive a French CV for a French offer.

## When onboarding runs

- **First run:** the agent parses the archive, pre-fills `profil.md`, asks the questions below and writes the answers. It then builds `experiences.md` (bullet point banks) and `projets.md` (project summaries), which needs no question. Finally, it stops and asks the user to review the three files. A file not reviewed yet never blocks generation: the agent lists it among the gaps of the profile, with an advice (`uv run check-ready`, #25).
- **Cost:** the first run is the most expensive one, because the AI writes every bullet point and summary once. Later runs only select and adapt this content, so they are cheaper.
- **Later runs:** no questions. The user edits `profil.md` directly. A newer LinkedIn archive is brought in with `/update-profil`, which asks no question either: new experiences, projects, skills and certifications are added, and everything else that changed is listed in a report (see [`profile-update.md`](profile-update.md), #24).

## Interface language

### Question 0

Asked first, in both languages, before anything else:

> Dans quelle langue veux-tu utiliser l'outil ? / Which language do you want to use the tool in? (`français` / `English`)

- The skill gives the answer to Python with `uv run init-profil --language fr` or `--language en`. The next commands remember it.
- The answer is stored in the front matter of `profil.md` as `interface_language: fr` or `interface_language: en`.
- With no answer, the default is `fr`, since the tool targets the French job market for now.

### Changing the language later

There is no other command to know: `/init-profil` asks question 0 every time. When a profile already exists, it asks nothing else (#55):

- **Same language:** nothing changes. The message recalls `/update-profil`.
- **Another language:** the messages and the three profile files change together. Python replaces the section titles, the labels, the fixed choices (`hybride` and `hybrid`) and the "About this file" text. It never translates what the user wrote, nor the texts of the AI, the style portrait included.

Three rules protect the profile: a word is replaced only where the reading looks for it, never inside a text; the new files are read again and compared with the former ones, and nothing is written if a single value differs; the former files are first copied in `user_data/backups/`. A note that the user added inside the "About this file" text is only kept in this copy.

### Label mapping

Code never searches for a label written in plain text, such as `Postes visés :`. Every field has a fixed internal key, and a mapping table gives its label in each language:

| Key | `fr` | `en` |
| --- | --- | --- |
| `target_roles` | Postes visés | Target roles |
| `contract_types` | Type de contrat | Contract types |
| `search_zones` | Zones de recherche | Search areas |

The full table covers every field of `profil.md`. A translated label therefore never breaks the parser: a file is always read with the labels of both languages, so a file written in French, in English or in both gives the same result. The table is in `labels.py`.

### Scope of this document

This document shows the questions in French. Their English version is next to the French one in `onboarding_questions.py`. In the code, every text is written in both languages at once (`tr("...", "...")` or `Text("...", "...")`, see `language.py`), and a test fails when one of them is missing.

The names of the files (`profil.md`, `projets.md`) and of the skills are the same in both languages: they are fixed points for the code, the skills and the documentation.

## Special answers

These answers are accepted for every question where they make sense, in French and in English whatever the interface language:

| Answer | Effect | Allowed for |
| --- | --- | --- |
| `passer` or `skip` | Required question: the field becomes `[INCOMPLETE]`. Optional question: the field becomes `N/A`, which never blocks generation. | All questions except 0 |
| `ne pas afficher` or `do not show` | The field becomes `[INVISIBLE]` and never appears in a document | Questions 8, 9 and 10 |

**Invalid answer:** the agent rephrases the question once, with an example. If the second answer is still invalid, it writes `[INCOMPLETE]` for a required question, or `N/A` for an optional one, and moves on. It never loops.

**Summary:** once the answers are checked, `uv run check-answers` prints a table of the 12 answers, with `[INCOMPLETE]`, `[INVISIBLE]` and `N/A` shown as they are, followed by the fields to complete later. Python writes it, and the skill shows it as it is, so the same answers always give the same summary (#82). The skill then waits: the user confirms, or corrects an answer before the AI writes the texts (#123).

## Questions

Asked in this order, after question 0. The search questions come first, because they matter most and the user is most attentive at the start.

The exact text of every message is written by Python in `user_data/work/questions.json` (`uv run init-profil`, #73), and the skill shows it as it is: two runs on the same archive always show the same messages. The location of the archive is split by code: `Paris, Île-de-France, France` proposes `Paris` on the CV and the zone `Île-de-France`.

### A. Recherche (section 2, never shown on a CV)

| # | Question asked | Field | Expected format | Required |
| --- | --- | --- | --- | --- |
| 1 | Quels postes vises-tu ? (3 au maximum, par ordre de priorité) | Postes visés | Comma-separated list, 1 to 3 titles | Yes |
| 2 | Quels types de contrat ? | Type de contrat | One or more of `CDI`, `CDD`, `freelance`, `alternance`, `stage` | Yes |
| 3 | Où cherches-tu ? | Zones de recherche | One or more zones, each with its CV location (see below) | Yes |
| 4 | Quel rythme de télétravail ? | Télétravail | One of `sur site`, `hybride`, `full remote`, `indifférent` | Yes |
| 5 | Quelle est ta disponibilité ? | Disponibilité | One of `immédiate`, `préavis` | Yes |
| 6 | As-tu une ambition à long terme ? | Ambition à long terme | Free text | No |
| 7 | Y a-t-il des postes ou des entreprises que tu ne veux pas ? | Ce que je ne veux pas | Free text list | No |

#### Question 3: search zones

A user can search in several areas, and the location shown on the CV depends on the area of the job offer. Each zone therefore has two values:

| Value | Example | Shown on the CV |
| --- | --- | --- |
| Zone | `Bordeaux et alentours` | No |
| Localisation (CV) | `Bordeaux (mobilité)` | Yes |

Flow:

1. The agent proposes the city and the zone found in the archive as the first zone: « Ton profil LinkedIn indique « Paris, Île-de-France, France ». Zone 1 : Île-de-France, affichée « Paris » sur ton CV ? » (`oui` or a correction)
2. Then it asks: « Une autre zone ? (`non`, ou `zone → localisation`) ». It repeats until the user answers `non`, with 5 zones at most.
3. When the CV location is a place where the user does not live yet, the agent suggests adding « (mobilité) ». The user decides.

Rules for job offers:

- An offer inside at least one zone uses the CV location of that zone.
- An offer outside every zone is **flagged, never rejected**: the analysis states that it is out of the search area, and the user decides. Its CV uses the location of the first zone.
- Zones are free text, so the AI judges whether an offer falls inside a zone.

### B. Compléments de profil (not in the archive)

| # | Question asked | Field | Expected format | Required |
| --- | --- | --- | --- | --- |
| 8 | Quelle est l'adresse de ton profil LinkedIn ? | LinkedIn (section 1) | URL starting with `https://www.linkedin.com/in/` | Yes |
| 9 | As-tu un profil GitHub ? | GitHub (section 1) | URL starting with `https://github.com/` | Yes |
| 10 | Quel est le domaine d'études de « {formation} » ? | Domaine (FR) or Domaine (EN) (section 5), the AI writes the other one | Free text, asked once per education entry. Skipped if there is none. | Yes |

Questions 8 and 9 propose the link found in the archive, if any, and `oui` is enough to accept it: « J'ai trouvé https://www.linkedin.com/in/prenom-nom dans ton export : c'est bien la tienne ? ». The user can also give another address, or answer `ne pas afficher`. Where the links are searched is defined in [`archive-files.md`](archive-files.md#allowed-files-and-columns). When no link is certain, the question is asked without a proposal.

When #58 is implemented, an optional question follows question 9: may the agent read the user's public repositories to enrich `projets.md`?

### C. Style d'écriture (section 12)

| # | Question asked | Field | Expected format | Required |
| --- | --- | --- | --- | --- |
| 11 | Sur quoi puis-je m'appuyer pour reprendre ton style d'écriture ? | Sources de style | One of `posts`, `lettres`, `les deux`, `aucun` | No |

See [Writing style](#writing-style) below.

### D. Divers (section 13)

| # | Question asked | Field | Expected format | Required |
| --- | --- | --- | --- | --- |
| 12 | As-tu des centres d'intérêt, des participations à des concours de code ou des contributions open source à mettre sur ton CV ? | Divers | Comma-separated list, or `aucun` | No |

- The agent proposes a type for each item (`open source`, `concours` or `centre d'intérêt`) and writes it in section 13, with the French text as given by the user. The AI translates it into English. The user reviews both in `profil.md`.
- The agent never adds an item or a detail the user did not give.
- These items are optional lines of the "Langues & divers" section of the CV. They are shown only when space remains, as defined in [`editable-areas.md`](editable-areas.md).

## Writing style

Cover letters written by AI tend to sound the same. The agent can instead follow the user's own style, taken from texts the user wrote.

### Sources

| Answer | Source | What it brings |
| --- | --- | --- |
| `posts` | `Shares.csv` from the archive | Vocabulary and rhythm |
| `lettres` | Up to 5 former cover letters (PDF or DOCX, the most recent ones) placed by the user in `user_data/cover_letters/` | Register and structure |
| `les deux` | Both | Letters for register and structure, posts for vocabulary and rhythm |
| `aucun` | None | Section 12 is left out, and cover letters use the default rules of [`letter-rules.md`](letter-rules.md) |

If the user answers `lettres` or `les deux` and `user_data/cover_letters/` is empty, the agent says so and never blocks. With `les deux`, the portrait is built from the posts alone.

### How posts are used

- `Shares.csv` is read **only** if the user answered `posts` or `les deux`.
- Code selects the 10 most recent posts with text written by the user. A repost with no text of its own is ignored. A short post counts: not every user writes long posts.
- Code removes emojis and links before any AI call. A line made only of hashtags is removed; inside a sentence, only the `#` is removed, so the sentence stays whole.
- A LinkedIn post is not a cover letter: posts give vocabulary and rhythm only. Hooks, emojis and hashtags never reach a cover letter, which keeps a formal register.

### How letters are used

- `user_data/cover_letters/` is read **only** if the user answered `lettres` or `les deux`.
- Code reads up to 5 letters (PDF or DOCX), the most recent ones by file date. Other formats, broken files and scanned PDFs with no text are listed as skipped.
- Only the body of each letter is useful for the style: it starts after the salutation (« Madame, Monsieur, », « Dear … »), or after the subject line when there is no salutation, and runs to the end. Without both, the whole letter is kept and the user is told.

### Preparing the sources

`uv run style-sources`, run by `/init-profil` before the summary of the answers, writes the selected texts in `user_data/work/style_sources.json`. The AI reads this file only, never the archive or the letters. The command never blocks: a missing source is reported, and `"ready": false` means no portrait.

### Style portrait

- The AI reads the selected sources **once** and writes a short style portrait in section 12 of `profil.md`, with `<!-- src: ai -->`: tone, sentence length, recurring words, structure of a letter. The rules are in `.claude/skills/shared/writing-rules.md`.
- The portrait has 5 fixed sections, each on its own line: **Ton et registre**, **Phrases et rythme**, **Vocabulaire**, **Structure d'une lettre** and **À éviter**. The sections make the AI cover every aspect, posts included, and let the user correct one section without rewriting the rest.
- `uv run check-texts` checks it: the 5 sections, 120 to 250 words, and no run of 8 words copied from a source.
- The user reviews it like the rest of the file.
- Cover letters are written from the portrait, **never from the sources themselves**.
- **Style only, never content.** No sentence, company name, recipient or fact from a source text is ever copied into a new letter.
- When no source can be used, the portrait stays `[INCOMPLETE]` and cover letters use a neutral professional style. `uv run check-ready` lists it, with an advice: drop letters in `user_data/cover_letters/`, or write a few lines about one's style.
- Rebuilding the portrait when the sources change is tracked in a separate issue, for `/update-profil`.

### Privacy

`user_data/cover_letters/` contains personal data (companies, recipients, addresses). Like the archive and the three profile files, it lives in `user_data/`, which is excluded by `.gitignore` and blocked by the pre-commit hook that prevents committing personal data files (#81).

### Later: approved generated letters

After each cover letter is generated, the agent displays a reminder: the user can copy the letter into `user_data/cover_letters/` if they want it to serve as a style model. The agent never copies it itself. Rules for these letters, including how the agent avoids imitating its own style, are tracked in #54.

## Example

An extract of `profil.md` after onboarding. The person and all values are fictional.

```markdown
---
schema_version: 1
interface_language: fr
archive_date: 2026-11-16
generated_on: 2026-11-20
reviewed: false
---

## 2. Recherche

- Postes visés : Data Analyst, Analytics Engineer <!-- src: user -->
- Type de contrat : CDI <!-- src: user -->
- Télétravail : hybride <!-- src: user -->
- Disponibilité : préavis <!-- src: user -->
- Ambition à long terme : Data Engineer <!-- src: user -->
- Ce que je ne veux pas : N/A <!-- src: user -->

### Zones de recherche

| Zone | Localisation (CV) |
| --- | --- |
| Lyon et alentours | Lyon <!-- src: user --> |
| Grenoble | Grenoble (mobilité) <!-- src: user --> |

## 12. Style d'écriture

- Sources : posts <!-- src: user -->

**Portrait** <!-- src: ai -->
Ton direct et chaleureux. Phrases courtes, souvent introduites par un verbe d'action. Exemples concrets chiffrés plutôt qu'adjectifs.

## 13. Divers

| Type | Texte (FR) | Texte (EN) |
| --- | --- | --- |
| centre d'intérêt | Escalade et randonnée | Climbing and hiking <!-- src: ai --> |
```
