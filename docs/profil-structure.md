# `profil.md` structure

> Status: phase 1 specification. Related issues: #14 (this document), #15 (archive files), #16 (onboarding), #24 (profile update), #25 (condensed texts and translations), #55 (English interface), #57 (experience and project files), #18 (CV template).

`profil.md` is the main profile file of the user. Every later step reads it: CV, cover letter and offer scoring. Experiences and projects are stored in two companion files, `experiences.md` and `projets.md` (see [`experience-project-files.md`](experience-project-files.md)). The three files live in `user_data/`, with every other personal file (#81). This document defines its layout, its sections and fields, the source of each value, and how missing or hidden values are handled.

## Principles

1. **Single source of truth.** `profil.md`, `experiences.md` and `projets.md` replace the three files of the current workflow (see [Replaced files](#replaced-files)). Every piece of information is written in one place only: `profil.md` points to the two other files instead of repeating their content.
2. **Pre-filled, then corrected by the user.** The agent fills everything it can from the LinkedIn archive (see [`archive-files.md`](archive-files.md)). The user corrects `profil.md` itself, never a generated CV or cover letter, so every later document stays consistent.
3. **Every value records its source.** The user knows what to review (`src: ai`), and the agent knows where each value comes from. A newer archive never rewrites a value: see [`profile-update.md`](profile-update.md) (#24).
4. **Facts once, texts in two languages.** Names, dates, links and contact details are written once. Texts used in documents have a French and an English version. The agent picks the version that matches the language of the job offer.
5. **Labels in the interface language.** Section titles, field labels and the "About this file" text are written in the interface language chosen at onboarding (`interface_language`, see [`onboarding.md`](onboarding.md)). Code never relies on a label: every field has a fixed internal key, mapped to its label in each language. A file is read with the labels of both languages, whatever the interface language (#55).
6. **No real data in the repository.** The real `profil.md` is never committed. This document only contains a fictional example.

## File layout

1. **Front matter** (YAML, between two `---` lines). It must be the very first thing in the file.
2. **"About this file" text**, in the interface language, explaining how to use the file.
3. **Sections 1 to 13**, in the order below.

## Front matter

| Field | Example | Meaning |
| --- | --- | --- |
| `schema_version` | `1` | Version of this structure, so future versions of the tool can migrate older files |
| `interface_language` | `fr` | Language of the labels and of everything the user reads: `fr` or `en`. Chosen at onboarding, `fr` by default. |
| `archive_date` | `2026-11-16` | Export date of the LinkedIn archive used |
| `generated_on` | `2026-11-20` | Date the agent generated the file |
| `reviewed` | `false` | Set to `true` by the user after the first review |

On the first run, the agent generates `profil.md` and stops, so that the user reviews it. Later, a file with `reviewed: false` never blocks generation: the agent lists it, with an advice, among the gaps of the profile (`uv run check-ready`, #25). `/candidature` recalls it in one line at its first step, and in its final summary (#107).

## "About this file" text

This exact text follows the front matter (French version):

```markdown
> **À propos de ce fichier**
>
> `profil.md` est la **source unique** de toutes tes candidatures : chaque CV et chaque lettre de motivation est généré à partir de ce fichier. Pour corriger une information (email, intitulé de poste, compétence…), corrige-la **ici**, jamais dans un CV ou une lettre déjà générés : la correction s'appliquera à tous les documents suivants.
>
> **Ce qu'il faut faire**
> - Remplace chaque `[INCOMPLETE]` : tant qu'une valeur est vide, elle n'apparaît sur aucun document.
> - Tu ne veux pas afficher une information (téléphone, projets…) ? Remplace sa valeur par `[INVISIBLE]` : elle n'apparaîtra sur aucun document. Seuls ton prénom, ton nom et au moins un moyen de contact (email, téléphone ou LinkedIn) sont obligatoires.
> - Relis les textes en français **et** en anglais.
> - Tes expériences et tes projets sont dans `experiences.md` et `projets.md` : relis-les aussi.
> - Quand tout est bon, passe `reviewed: false` à `reviewed: true`, tout en haut du fichier.
>
> **Les commentaires `<!-- src: ... -->`**
> Ils sont invisibles dans l'aperçu du fichier et indiquent d'où vient chaque information :
> - `src: linkedin` : lue dans ton archive LinkedIn (le nom du fichier source est précisé) ;
> - `src: user` : saisie par toi ;
> - `src: ai` : texte rédigé ou traduit par l'IA, à relire avec attention.
>
> Ils permettent à l'agent de savoir d'où vient chaque valeur. **Ne les supprime pas.** Tu n'as pas besoin de les modifier quand tu corriges une valeur. Quand tu apportes une archive LinkedIn plus récente avec `/update-profil`, aucune de tes lignes n'est modifiée : les nouveautés sont ajoutées et les changements te sont listés dans un rapport.
```

## Source comments

Each value is followed by an HTML comment giving its source. HTML comments are hidden when Markdown is rendered, but the agent reads them.

| Comment | Meaning |
| --- | --- |
| `<!-- src: linkedin, Positions.csv -->` | Read from the LinkedIn archive. The source file is named. |
| `<!-- src: user -->` | Written by the user, or a value the archive does not contain |
| `<!-- src: ai -->` | Written, condensed or translated by the AI. The user must review it. |

- For a single value, the comment is placed at the end of the line.
- For a block of text, the comment is placed at the end of the line that introduces the block.
- For a table row, the comment is placed inside the last cell, so the table still renders correctly.
- The user never has to edit these comments. When a newer archive is brought in, `/update-profil` compares it with the previous archive, never with the user's files, and never rewrites a line (see [`profile-update.md`](profile-update.md), #24).

## Placeholders and the required minimum

| Value | Meaning | Agent behaviour |
| --- | --- | --- |
| `[INCOMPLETE]` | Not answered yet | Never shown in a document: the value is left out, and the gap is listed with an advice (`uv run check-ready`) |
| `[INVISIBLE]` | The user chose not to show it | Leaves the value out of every document. As the name of a skill, school, certification, language or organization, it hides the whole row or entry (see [`profile-reading.md`](profile-reading.md), #27). `/update-profil` never rewrites it. |
| `N/A` | Optional field with nothing to say (for example no long-term ambition) | Never blocks generation. Written when an optional onboarding question is skipped. |

- **Required minimum:** first name, last name, and at least one contact method among email, phone and LinkedIn. If all three contact methods are hidden, the agent explains why it cannot generate a CV.
- Every other value is optional.
- A section with no entry is left out of the CV.
- A deleted line is not a valid way to hide a value: the agent cannot tell a choice from an oversight, so it writes `[INCOMPLETE]` again.

## Dates

Dates are written `YYYY-MM`. A current position or project has the end date `présent`. The agent converts the English month abbreviations of the archive, such as `Sep 2026`, into this format.

## Sections

### 1. Identité et contact

| Field | Source | Notes |
| --- | --- | --- |
| Prénom | `Profile.csv` | Required |
| Nom | `Profile.csv` | Required |
| Titre (FR) | ai | CV title, condensed from the LinkedIn headline |
| Titre (EN) | ai | Translation of the French title |
| Email | `Email Addresses.csv` | Primary address only |
| Téléphone | `PhoneNumbers.csv` | Duplicates removed |
| LinkedIn | user | Not in the archive |
| Portfolio | `Profile.csv` (Websites) | |
| GitHub | user | Not in the archive |

### 2. Recherche

All fields come from the user, through the onboarding questions (see [`onboarding.md`](onboarding.md)). They are used to score job offers. Only the CV location of the search zones is ever shown on a CV.

| Field | Format | Example |
| --- | --- | --- |
| Postes visés | 1 to 3 titles, by priority | Data Analyst, Analytics Engineer |
| Type de contrat | `CDI`, `CDD`, `freelance`, `alternance`, `stage` | CDI |
| Télétravail | `sur site`, `hybride`, `full remote`, `indifférent` | hybride |
| Disponibilité | `immédiate`, `préavis` | préavis |
| Ambition à long terme | Free text, or `N/A` | Data Engineer |
| Ce que je ne veux pas | Free text, or `N/A` | Postes sans stack technique moderne |

#### Zones de recherche

A table with one row per zone, 5 at most. The first row is pre-filled from `Profile.csv` (Geo Location) and confirmed at onboarding.

| Column | Shown on a CV | Example |
| --- | --- | --- |
| Zone | No | Bordeaux et alentours |
| Localisation (CV) | Yes | Bordeaux (mobilité) |

- A CV shows the location of the zone that contains the job offer.
- An offer outside every zone is **flagged, never rejected**. Its CV shows the location of the first zone.

### 3. Positionnement

| Field | Source | Notes |
| --- | --- | --- |
| Résumé LinkedIn | `Profile.csv` (Summary) | Full text, in its original language. Source material only, never copied as is into a document. |
| Points forts (FR) | ai suggestion | What makes the profile stand out, used in cover letters. Reviewed and corrected by the user. |
| Points forts (EN) | ai | Translation |

### 4. Expériences

A reference only. Positions, with their dates, locations and bullet point banks, are stored in `experiences.md` (see [`experience-project-files.md`](experience-project-files.md)). The section contains this single line:

```markdown
Voir [`experiences.md`](experiences.md).
```

### 5. Formation

| Field | Source | Notes |
| --- | --- | --- |
| École | `Education.csv` | |
| Diplôme (FR), Diplôme (EN) | `Education.csv`, or ai | One of them is the archive name, unchanged. The AI writes the other one, and the English version of a French degree keeps its French name in brackets (#136) |
| Domaine (FR), Domaine (EN) | user, or ai | Not in the archive: the answer to question 10, and its translation by the AI |
| Début, Fin | `Education.csv` | Often missing in the archive |
| Détails | `Education.csv` (Notes, Activities) | Optional |

A profile written before #136 has one line only, `Diplôme` and `Domaine`. It is read as the French version. An English CV then shows this version, and the summary asks the user to add the line `Diplôme (EN)`.

### 6. Compétences

A table with one row per skill.

| Column | Source | Notes |
| --- | --- | --- |
| Compétence (FR) | `Skills.csv`, or ai | Near-duplicates are merged by the AI and confirmed by the user |
| Compétence (EN) | `Skills.csv`, or ai | The archive mixes French and English names: the AI writes the missing version |
| Mise en avant | ai suggestion, then user | `oui` or `non`, chosen from the target roles. The order of `Skills.csv` is not used: it does not follow the "Top skills" of the profile. |

The AI only chooses among the names of the archive for these rows: it never adds a skill. A skill it forgets is still written under its archive name, with `[INCOMPLETE]` for the missing values.

**Skills found in the texts** (issue #75): a tool named in the title or description of an experience or a project, but absent from `Skills.csv`, gets a row after the archive skills. The AI proposes it, and the code keeps it only when its name appears as a whole word in the text of that entry (case ignored). The row is never featured, and its source names the entries: `<!-- src: ai, trouvée dans exemple-sa-2024-03 -->`. A rejected name is listed by `check-texts`.

Skills have no category here. The CV shows only 4 or 5 lines of skills, chosen for each offer, so the agent groups the chosen skills into categories when it builds each CV (see [`editable-areas.md`](editable-areas.md)).

**Safety rule:** a CV never shows a skill that is not in this section.

Skill levels are deliberately not recorded: they are never shown on a CV, and asking for one level per skill would make onboarding too long when the archive lists many skills.

### 7. Certifications

Nom, Organisme, Date, Lien, from `Certifications.csv`. A CV shows only those that cover a tool named in the offer, on one line at the end of the education section (see [`editable-areas.md`](editable-areas.md)).

### 8. Projets

A reference only. Projects, with their links, stacks and summaries, are stored in `projets.md` (see [`experience-project-files.md`](experience-project-files.md)). The section contains this single line:

```markdown
Voir [`projets.md`](projets.md).
```

### 9. Langues

A table with Langue, Niveau (FR) and Niveau (EN), from `Languages.csv`. The archive gives one of the five levels of LinkedIn. Code replaces it with the usual words of a CV, with a fixed table (no AI, #122):

| LinkedIn level | Niveau (FR) | Niveau (EN) |
| --- | --- | --- |
| Elementary proficiency | Notions | Basic |
| Limited working proficiency | Intermédiaire | Intermediate |
| Professional working proficiency | Avancé | Advanced |
| Full professional proficiency | Courant | Fluent |
| Native or bilingual proficiency, one language | Langue maternelle | Native |
| Native or bilingual proficiency, several languages | Bilingue | Bilingual |

LinkedIn does not tell a mother tongue from a bilingual level. With several languages at this level, the user corrects the table if one of them is their mother tongue. An unknown level is kept in English, and gives `[INCOMPLETE]` in French.

### 10. Bénévolat

Organisme, Rôle, Cause, Début, Fin, Description, from `Volunteering.csv`. The cause, an English code such as `environment`, is translated by code with a fixed table, and kept as it is when unknown. An empty end date is written `présent`. A CV can show volunteering as a miscellaneous line of the "Langues & divers" section (see [`editable-areas.md`](editable-areas.md)).

### 11. Références

| Field | Source | Notes |
| --- | --- | --- |
| Références sur demande | `Recommendations_Received.csv` (Status) | `oui` if at least one recommendation is `VISIBLE`. If `oui`, the CV ends with "Références disponibles sur demande" or "References available on request". Never mentioned in a cover letter. |

### 12. Style d'écriture

Optional. Left out when the user answered `aucun` to the style question. How the sources are selected and used is defined in [`onboarding.md`](onboarding.md#writing-style).

| Field | Source | Notes |
| --- | --- | --- |
| Sources | user | `posts`, `lettres` or `les deux` |
| Portrait | ai | Short description of the user's style: tone, sentence length, recurring words, structure of a letter. Reviewed by the user. Style only, never content. |

### 13. Divers

Optional. Items the LinkedIn archive does not contain, given by the user through an optional onboarding question (see [`onboarding.md`](onboarding.md)). Written `N/A` when the user skips the question. A CV can show them as miscellaneous lines of the "Langues & divers" section, as defined in [`editable-areas.md`](editable-areas.md).

A table with one row per item.

| Column | Source | Notes |
| --- | --- | --- |
| Type | user | `open source`, `concours` or `centre d'intérêt` |
| Texte (FR) | user | One short line, for example `Contributions à pandas (documentation)` or `Alpinisme et randonnée` |
| Texte (EN) | ai | Translation, reviewed by the user |

The no-invention rule of [`experience-project-files.md`](experience-project-files.md) applies: the agent translates these lines but never adds an item or a detail.

## Replaced files

`profil.md`, `experiences.md` and `projets.md` replace the three profile files of the current workflow:

| Current file | Content | New location |
| --- | --- | --- |
| `competences.txt` | Identity, search, stack, experiences, projects, positioning | `profil.md` sections 1 to 3 and 6, `experiences.md`, `projets.md` |
| `skills_completes.txt` | Full skill list with levels, soft skills, safety rule | `profil.md` section 6 and its safety rule. Levels are not kept. |
| `projets_portfolio.txt` | Projects in French and English | `projets.md` |

These files contradict each other and the LinkedIn archive on several values, such as the contact email or the number of learners coached. Writing each piece of information in one place only removes this risk.

## Fictional example

An extract of a generated `profil.md`. The person and all values are fictional.

```markdown
---
schema_version: 1
interface_language: fr
archive_date: 2026-11-16
generated_on: 2026-11-20
reviewed: false
---

> **À propos de ce fichier**
> (texte complet défini plus haut)

## 1. Identité et contact

- Prénom : Camille <!-- src: linkedin, Profile.csv -->
- Nom : Martin <!-- src: linkedin, Profile.csv -->
- Titre (FR) : Data Analyst | SQL · Python · Power BI <!-- src: ai -->
- Titre (EN) : Data Analyst | SQL · Python · Power BI <!-- src: ai -->
- Email : camille.martin@example.com <!-- src: linkedin, Email Addresses.csv -->
- Téléphone : [INVISIBLE] <!-- src: user -->
- LinkedIn : [INCOMPLETE] <!-- src: user -->
- Portfolio : https://example.com/camille <!-- src: linkedin, Profile.csv -->
- GitHub : [INCOMPLETE] <!-- src: user -->

## 2. Recherche

- Postes visés : Data Analyst, Analytics Engineer <!-- src: user -->
- Type de contrat : CDI <!-- src: user -->
- Télétravail : hybride <!-- src: user -->
- Disponibilité : [INCOMPLETE] <!-- src: user -->
- Ambition à long terme : N/A <!-- src: user -->
- Ce que je ne veux pas : N/A <!-- src: user -->

### Zones de recherche

| Zone | Localisation (CV) |
| --- | --- |
| Lyon et alentours | Lyon <!-- src: user --> |

## 4. Expériences

Voir [`experiences.md`](experiences.md).

## 6. Compétences

| Compétence (FR) | Compétence (EN) | Mise en avant |
| --- | --- | --- |
| SQL | SQL | oui <!-- src: linkedin, Skills.csv --> |
| Modélisation des données | Data Modeling | oui <!-- src: linkedin, Skills.csv --> |
| PySpark | PySpark | non <!-- src: ai, trouvée dans exemple-sa-2024-03 --> |

## 11. Références

- Références sur demande : oui <!-- src: linkedin, Recommendations_Received.csv -->

## 13. Divers

| Type | Texte (FR) | Texte (EN) |
| --- | --- | --- |
| concours | Advent of Code 2025, 30 étoiles | Advent of Code 2025, 30 stars <!-- src: ai --> |
| centre d'intérêt | Escalade et randonnée | Climbing and hiking <!-- src: ai --> |
```
