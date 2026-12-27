# Experience and project files

> Status: phase 1 specification. Related issues: #57 (this document), #14 (`profil.md` structure), #16 (onboarding), #17 (editable areas), #18 (CV template), #24 (profile update), #58 (GitHub repositories).

Experiences and projects are stored in two dedicated files, `experiences.md` and `projets.md`, next to `profil.md` in `user_data/`. The agent builds them once, at onboarding, with more content than a single CV needs. Each later application only selects, orders and adapts this content, so every CV comes from the same reviewed base. This document defines the layout and fields of both files, their identifiers, and the rule that keeps enriched texts true.

## Principles

1. **Built once, selected many times.** Onboarding writes rich content: a bank of bullet points for each experience, a full summary for each project. For each job offer, the agent picks the most relevant content. What it may change on a CV is defined in #17.
2. **Each piece of information in one place.** Company names, job titles, locations and dates of positions are written only in `experiences.md`. Project names, links and dates are written only in `projets.md`. `profil.md` only points to these files (see [`profil-structure.md`](profil-structure.md)).
3. **Enriched, never invented.** The agent may rewrite and highlight, but every fact comes from the archive or from the user (see [No-invention rule](#no-invention-rule)).
4. **Reviewed, never blocked.** The user reviews the three files and stays responsible for what they send. A file with `reviewed: false` or a placeholder never blocks generation: the agent lists each gap with an advice (`uv run check-ready`, #25), and a placeholder never ends up in a CV.
5. **Same conventions as `profil.md`.** Front matter, "About this file" text, `<!-- src: ... -->` comments, placeholders, `YYYY-MM` dates, labels in the interface language with fixed internal keys, French and English texts. Everything defined in [`profil-structure.md`](profil-structure.md) applies here unless this document says otherwise.
6. **No real data in the repository.** Like `profil.md`, the real files are never committed. This document only contains fictional examples.

## Front matter

Both files use the same front matter as `profil.md`: `schema_version`, `interface_language`, `archive_date`, `generated_on` and `reviewed`. The agent keeps `interface_language` identical in the three files.

## "About this file" text

This text follows the front matter of `experiences.md` (French version). `projets.md` uses the same text adapted to projects: the agent chooses projects and draws a 2 to 4 line synthesis from each summary, and the identifier example is `suivi-ventes`.

```markdown
> **À propos de ce fichier**
>
> Ce fichier contient **toutes tes expériences**, rédigées une fois pour toutes. Pour chaque offre, l'agent choisit les points les plus adaptés : un CV en affiche de 1 à 3 par expérience, selon leur lien avec l'offre. Pour corriger une information, corrige-la **ici**, jamais dans un CV déjà généré.
>
> **Ce qu'il faut faire**
> - Relis chaque point en français **et** en anglais. Tu peux en modifier, en supprimer ou en ajouter.
> - Remplace chaque `[CHIFFRE ?]` par le vrai chiffre, ou reformule le point sans chiffre : tant qu'il en reste un, le point n'apparaît sur aucun CV.
> - Tu ne veux pas afficher une expérience ? Passe `Afficher : oui` à `Afficher : non`. Ne la supprime pas.
> - Le **Texte complet** reste une source : l'agent peut y prendre un détail pour ta lettre, même s'il n'est dans aucun point.
> - Un détail ne doit apparaître dans aucun CV ni aucune lettre ? Ajoute une ligne `- À ne pas citer : CTO` sous `Afficher`. Sépare plusieurs détails par un point-virgule.
> - Ne modifie jamais les identifiants (`exemple-sa-2024-03`, `b1`…) : l'agent s'en sert pour retrouver chaque point.
> - Quand tout est bon, passe `reviewed: false` à `reviewed: true`, tout en haut du fichier.
>
> Les commentaires `<!-- src: ... -->` fonctionnent comme dans `profil.md`. **Ne les supprime pas.**
```

## Identifiers

Every experience, project and bullet point has an identifier. CV generation and tests (#17) refer to content by identifier, never by position in the file.

| Content | Format | Example |
| --- | --- | --- |
| Experience | Company and start date | `exemple-sa-2024-03` |
| Project | Main title of the project, 40 characters at most | `suivi-ventes` |
| Bullet point | Experience identifier, then `b` and a number | `exemple-sa-2024-03.b2` |

- An identifier is lowercase, uses only `a-z`, `0-9` and hyphens, with accents, emojis and punctuation removed.
- It is created once and **never changes**, even when the user renames a project or edits a job title. A new archive with a new position adds a new identifier without shifting the others.
- If two entries would get the same identifier, the second one ends with `-2`.
- A project identifier only keeps the main title: the text before the first `:`, `|` or dash with spaces around it (` - `, ` – `, ` — `). A dash inside a word, as in `E-commerce`, is kept. The result is cut to 40 characters, between two words, so that `Behind the Stream: Analyzing Netflix's Catalogue` gives `behind-the-stream`.
- Identifiers are created by code, in `init-profil`, before the AI writes any text, so that each text is attached to the right entry. A missing company gives `experience`, a missing start date is left out, and a project name with no letter or digit gives `projet`.
- When #58 is implemented, a project linked to a GitHub repository uses the repository name as its identifier.
- Bullet numbers are never reused: if the user deletes `b3`, the next bullet added is `b7`, not `b3`.

## `experiences.md`

One entry per position from `Positions.csv`, most recent first. Each entry starts with a level-3 heading that contains its identifier and the company name, for example `### exemple-sa-2024-03 : Exemple SA`.

| Field | Source | Notes |
| --- | --- | --- |
| Entreprise | `Positions.csv` | In the heading, written once |
| Poste (FR) / Poste (EN) | `Positions.csv`, then ai | Poste (FR) is always the archive title, never translated: in France, many titles are used in English (Data Analyst, Product Manager), and a translation could be missed by an ATS or a recruiter. Poste (EN) is the archive title when it is already in English, otherwise a translation. |
| Lieu (FR) / Lieu (EN) | `Positions.csv`, then ai | The city and the country, without the region. For example `Miami, États-Unis` / `Miami, USA` |
| Début, Fin | `Positions.csv` | `YYYY-MM` or `présent` |
| Afficher | user | `oui` by default. `non` hides the position from every document without deleting it. An answer not understood hides it too, with a warning (see [`profile-reading.md`](profile-reading.md), #27). |
| À ne pas citer | user | Optional, not written by the agent. The details that no document may hold, separated by `;`, for example `CTO ; budget de l'équipe`. See [What must not be cited](#what-must-not-be-cited). |
| Texte complet | `Positions.csv` (Description) | Original language. Source material for bullet points and cover letters, never copied as is into a document. |
| Banque de points | ai, reviewed by the user | 3 to 8 bullet points, see below |

### Bullet point bank

- **3 to 8 bullet points per position**, depending on how much the full text contains. The agent never adds points to reach a number: a short, old position gets 3, a rich, recent one up to 8.
- At least 3 points give the agent a real choice when a CV shows up to 3 of them. A CV shows 1 to 3 points per position, depending on its relevance to the offer, as defined in [`editable-areas.md`](editable-areas.md).
- Each point is written in French **and** English under the same identifier. Selecting `b2` for an offer gives the same content in a French or an English CV, and the user can check each translation line by line.
- Points are written for a CV: one line, an action verb first, what the task brought to the business, the most concrete fact available. They **sell** the facts of the full text (result first, aimed at the target roles) instead of paraphrasing it. The full rules and examples are in the `/init-profil` skill.
- The user can edit, delete or add points. A point written by the user gets `<!-- src: user -->`.
- If the full text is empty, the agent writes no points and adds `[À COMPLÉTER]` in the bank, so the user can describe the position. It still writes the English title and the short location, which only translate or shorten the archive (#122).

## `projets.md`

One entry per project from `Projects.csv`. Each entry starts with a level-3 heading that contains its identifier and the project name in the interface language, for example `### suivi-ventes : Suivi des ventes`.

| Field | Source | Notes |
| --- | --- | --- |
| Nom (FR) / Nom (EN) | `Projects.csv` (Title), then ai | Emojis removed. A proper name can stay the same in both languages. |
| Début, Fin | `Projects.csv` | `YYYY-MM` or `présent`. Optional, often missing in the archive: a missing value is written `aucun`, not `[À COMPLÉTER]`, and an end date is `présent` only when there is a start date. |
| Lien | `Projects.csv` (Url) | Often empty in the archive, written `aucun`. Filled from GitHub when #58 is implemented. |
| Stack | ai suggestion | Main tools, for example `Python · dbt · GitHub Actions` |
| Afficher | user | `oui` by default, same as for experiences |
| À ne pas citer | user | Optional, same as for experiences |
| Texte complet | `Projects.csv` (Description) | Original language, source material |
| Résumé (FR) / Résumé (EN) | ai, reviewed by the user | Full summary, see below |

### Project summary

- **120 to 150 words per language.** It covers the business problem, the solution, the stack and the result, told as business value.
- This length is a target, not an obligation. When the full text is too short, the agent writes a shorter summary and says so, rather than filling it. The user can complete it.
- **Never filler** (#87). A summary only grows with a fact of the full text that it does not use yet, in both languages, never with adjectives, adverbs or rephrasing. `check-texts` flags a summary under 120 words only when both languages are under 120: when one version reaches 120, the gap comes from the language, and a fact can only be added to both versions at once.
- The summary is not shown on a CV as is. For each offer, the agent writes a 2 to 4 line synthesis from it, depending on the space left on the page, under the rules of [`editable-areas.md`](editable-areas.md).
- **Stack safety rule:** the stack only lists skills present in section 6 of `profil.md`, in French or English, including the skills found in the texts (issue #75). The code removes any other tool. A tool named in the full text but absent from `Skills.csv` is first added to section 6 as a found skill, once the code has checked that the text names it.
- A project with no text in the archive gets no summary and no stack: both stay `[À COMPLÉTER]`, for the user to fill in.

## What must not be cited

The full text is a source: a detail that the user removed from the bullet points can come back in a letter. The optional line `- À ne pas citer : CTO` prevents it.

- The detail is refused in the **whole** CV and the **whole** letter, not only in the texts about this entry.
- Python looks for the exact words, without the accents and the capital letters. A short expression works best: "CTO" also stops "with the CTO" and "avec notre CTO", while "en lien avec le CTO" stops only this expression. For applications in both languages, write both versions: `équipe commerciale ; sales team`.
- A detail in a title, a company name or a stack is copied by Python, so the AI cannot remove it: the user is asked to change one of the two lines.
- The line of an entry with `Afficher : non` is not read.

## How the files are written

`uv run write-profile` writes `profil.md`, `experiences.md` and `projets.md` in one go, from the work files (#26). Python writes every line; the AI only provides its texts in `user_data/work/ai_texts.json`, attached to each entry by its identifier. For a location or a project name, the AI gives both versions; for a job title, only the English version, since the French version is always the archive title. In each case, a version identical to the archive is marked `src: linkedin`, a different one `src: ai`. The AI never fills a value missing from the archive. Bullet points are numbered `b1`, `b2`… by the code, in the order the AI gives them.

If one of the three files already exists, none is written without `--force`, so that the user's corrections are never lost.

## No-invention rule

This rule applies to every text the AI writes in both files: bullet points, project summaries, translations.

**The agent may:**

- rewrite, structure and highlight;
- use CV vocabulary, such as action verbs and the usual terms of the field;
- translate between French and English.

**The agent never:**

- adds a fact that is neither in the archive nor in a user answer: a tool, a figure, a result, a responsibility, a team size;
- estimates a figure. When a figure would only make a point stronger, the point is written without it, and `/init-profil` ends with 5 questions at most about the useful figures. The agent writes `[CHIFFRE ?]` only when the source states a result without its amount, and the point is worth nothing without it (#127);
- inflates a role: "took part in" never becomes "led";
- uses a skill missing from section 6 of `profil.md`.

### Number alerts

Before the files are written, `uv run check-texts` lists the numbers to check during the review (#25):

- a number of a French text that its source does not hold: the experience's description, company, title, location and dates, the project's title and description, or the whole archive for the title and strengths;
- a number that differs between an English text and its French version.

The same number written another way is not listed: `825 000+`, `825,000` and `plus de 825 000` give the same value, and a unit glued after a number is ignored (`138K`, `4h`, `10x`).

These are **alerts for the user**, never fixed by the AI and never blocking. Known limits: numbers written in words (`trois`) are not read, and a suffix is not a multiplier (`825k` is read as `825`).

Names (tools, companies, places) are not checked by code: they change between languages (`Japon` and `Japan`, `SI` and `IT`, `J+1` and `D+1`), and a test on a real archive gave mostly false alerts. The user's review covers them.

Example, from the archive text *"Création de tableaux de bord pour les équipes commerciales"*:

| Bullet point | Verdict |
| --- | --- |
| Conception de tableaux de bord de suivi commercial pour les équipes de vente | Allowed: rewording |
| Conception de tableaux de bord pour `[CHIFFRE ?]` équipes commerciales | To avoid: the point stands without the figure, and would be on no CV until the user gives it |
| Conception de 12 tableaux de bord Power BI utilisés par 50 commerciaux | Forbidden: figures and tool invented |

`[CHIFFRE ?]` is right for *"L'automatisation a réduit le temps de reporting"*: « Réduction du temps de reporting de `[CHIFFRE ?]` heures par semaine ». The result is in the source, and only its amount is missing.

### Placeholders

These files add one placeholder to those of [`profil-structure.md`](profil-structure.md#placeholders-and-the-required-minimum):

| Value | Meaning | Agent behaviour |
| --- | --- | --- |
| `[CHIFFRE ?]` | The amount of a result, which the source does not give | The point or sentence is left out of every CV while one remains, and the gap is listed with an advice. The user replaces it with the real figure, or rewrites the point without it. |

## Later runs

A newer archive is brought in with `/update-profil` (#24, see [`profile-update.md`](profile-update.md)):

- A new position or project adds a new entry, with its own identifier, its AI texts and `reviewed` set back to `false` in the file concerned. It is inserted at its place, before the next known entry, or at the end of the file.
- The agent never overwrites a point, a summary or a value written or corrected by the user. When the archive text of an existing entry changes, the report shows the text before and after, with AI suggestions for the new facts only. The user copies what they want.
- An entry missing from the new archive is listed, never deleted: the user can set `Afficher : non`.

## Fictional examples

The person and all values are fictional.

### `experiences.md`

```markdown
---
schema_version: 1
interface_language: fr
archive_date: 2026-11-16
generated_on: 2026-11-21
reviewed: false
---

> **À propos de ce fichier**
> (texte complet défini plus haut)

### exemple-sa-2024-03 : Exemple SA

- Poste (FR) : Data Analyst <!-- src: linkedin, Positions.csv -->
- Poste (EN) : Data Analyst <!-- src: linkedin, Positions.csv -->
- Lieu (FR) : Lyon, France <!-- src: linkedin, Positions.csv -->
- Lieu (EN) : Lyon, France <!-- src: ai -->
- Début : 2024-03 <!-- src: linkedin, Positions.csv -->
- Fin : présent <!-- src: linkedin, Positions.csv -->
- Afficher : oui <!-- src: user -->

**Texte complet** <!-- src: linkedin, Positions.csv -->
Analyse des ventes pour trois équipes commerciales, création de tableaux de bord et automatisation du reporting hebdomadaire en Python, qui a réduit le temps de reporting manuel.

**Banque de points** <!-- src: ai -->
- `b1` FR : Conception de tableaux de bord de suivi commercial pour 3 équipes de vente
- `b1` EN : Designed sales monitoring dashboards for 3 sales teams
- `b2` FR : Automatisation du reporting hebdomadaire en Python
- `b2` EN : Automated the weekly reporting in Python
- `b3` FR : Analyse des ventes pour orienter les priorités commerciales, réduisant le reporting manuel de `[CHIFFRE ?]` heures par semaine
- `b3` EN : Analysed sales to guide commercial priorities, cutting manual reporting by `[CHIFFRE ?]` hours a week
```

### `projets.md`

```markdown
---
schema_version: 1
interface_language: fr
archive_date: 2026-11-16
generated_on: 2026-11-21
reviewed: false
---

> **À propos de ce fichier**
> (texte complet défini plus haut)

### suivi-ventes : Suivi des ventes

- Nom (FR) : Suivi des ventes <!-- src: ai -->
- Nom (EN) : Sales Tracker <!-- src: linkedin, Projects.csv -->
- Début : 2025-01 <!-- src: linkedin, Projects.csv -->
- Fin : 2025-03 <!-- src: linkedin, Projects.csv -->
- Lien : [NE PAS AFFICHER] <!-- src: user -->
- Stack : Python · SQL · Power BI <!-- src: ai -->
- Afficher : oui <!-- src: user -->

**Texte complet** <!-- src: linkedin, Projects.csv -->
Sales tracking project built during a bootcamp...

**Résumé (FR)** <!-- src: ai -->
(120 à 150 mots : problème métier, solution, stack, résultat)

**Résumé (EN)** <!-- src: ai -->
(120 to 150 words: business problem, solution, stack, result)
```
