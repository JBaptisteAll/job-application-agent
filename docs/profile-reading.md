# Reading the profile

> Status: implemented. Related issues: #27 (this document), #14 (`profil.md` structure), #57 (experience and project files), #29 (offer analysis), #28 (CV and cover letter).

`uv run read-profile` reads `profil.md`, `experiences.md` and `projets.md`, and writes `user_data/work/profile.json`. Every later step of an application reads this file only: never the LinkedIn archive, and never the three Markdown files. The reading is plain Python, with no AI.

The command never changes the three files. It is run again at the start of each application, so the latest corrections of the user always count. Nobody edits `profile.json` by hand.

### The start of an application

`user_data/work/` holds one application at a time. The command also prepares it (#130):

| Command | Used by `/candidature` | Work files of the application |
| --- | --- | --- |
| `uv run read-profile --new-application` | With a new offer | Cleared: the link, the text of the offer, its hidden text, its facts, the texts of the CV and the letter, the preview |
| `uv run read-profile --resume <folder>` | With the folder of an application, or its name | Cleared, then the offer, its facts and the latest texts of this application are put back |
| `uv run read-profile` | During an application, when the user corrected their profile | Never changed |

So the AI never reads what it wrote for another company. Before the files are cleared, texts that never became documents are kept in the folder of their application, as `application_texts_draft.json`, then `_2`, `_3`. Nothing in `user_data/applications/` is ever deleted or replaced. Only an offer that was never analysed is lost, since it has no folder yet.

## Principles

1. **The user's version is the only one.** What the user corrected, added or deleted is what the next steps see.
2. **Nothing hidden or missing gets through.** No placeholder, hidden value or hidden entry is ever in the result.
3. **Guide, never block.** A line that is not understood is skipped and listed, with its file and line number. `reviewed: false` never stops the reading: when a file is not reviewed, or has values to complete, the command ends with one line that says so, and `uv run check-ready` gives the details.
4. **One source for the labels.** The labels, in French and in English, are those of `write-profile` (`labels.py`). The result uses their fixed English keys.

## What is left out

| In the files | In the result |
| --- | --- |
| `<!-- src: ... -->` and any other comment | Removed |
| `[INCOMPLETE]`, `[INVISIBLE]`, `N/A`, or an empty value | `null`, or left out of a list |
| A short value that holds a placeholder among other words | `null` |
| `[INVISIBLE]` in a long text | The whole text is `null`, even if the former text is still below |
| `[XX ?]` in a bullet point, in French or in English | The point is left out in both languages |
| `[XX ?]` or `[INCOMPLETE]` in a long text (project summary, strengths, description…) | Only its sentence is left out |
| `Visible : non` | The experience or project is left out |
| `Exclusions : CTO ; budget` | Kept apart in `do_not_cite`, so that no document holds these details |
| `[INVISIBLE]` as the name of a skill, certification, language, miscellaneous item, school, organization, company or project | The whole row or entry is left out |

Whatever `[XX ?]` leaves out of `experiences.md` and `projets.md` is named each time: `read-profile` ends with « Écarté de tes CV, car il manque un chiffre », then the file, the line and the text, for 5 of them at most. A point written in both languages is listed once. Each one needs the real figure, or a sentence without it. These figures are not counted a second time among the values to complete.

The marks are the same words in French and in English, so there is only one to know (#55). The former French ones (`[À COMPLÉTER]`, `[NE PAS AFFICHER]`, `[CHIFFRE ?]`, `aucun`, `Afficher`, `À ne pas citer`) are still read: a profile written before keeps working, and what it hides stays hidden. Marks are recognised without their accents or capital letters. Without brackets, `INCOMPLETE` and `INVISIBLE` count only in capitals and as the whole value, since « Invisible » may be the name of a company. `[XX]` and `[XX %]` count as `[XX ?]`.

Labels, `oui` and `yes`, and the fixed choices are read in both languages. `profile.json` always holds the French value of a choice (`hybride`, `CDI`, `présent`), so the next steps, the score included, never depend on the language of the files.

An `Exclusions` line inside the full text of an entry is read as plain text, with a warning, because LinkedIn may use the same word: it must be placed below `Visible`.

 An answer to `Visible` that is neither `oui`, `yes`, `non` nor `no` hides the entry, with a warning: nothing the user meant to hide is ever shown.

## What the user can change

Spaces, blank lines, letter case, the order of the fields and of the table columns do not matter. A source comment can be missing. A section whose title was changed is found by its number (`## 5. Mes études`).

| Problem | What the command does |
| --- | --- |
| Unknown line, unknown section, wrong number of columns | Skipped and listed |
| Field, point or identifier written twice | The first one is kept, the other is listed |
| Bullet point without an identifier | Skipped, with the next free number to use |
| Missing file, empty file, broken front matter, no known section | Stops |
| Experience or project without an identifier | Stops, with an identifier to copy |

When it stops, the command names every file concerned, with the line, and deletes the `profile.json` of a former run, so that an outdated profile is never used.

## The phone and the email

The skills read `profile.json`, so what it holds is sent to the AI. The phone and the email are never useful to it: `read-profile` writes them in `user_data/work/contact.json` instead (#103). `generate-documents` adds them to the CV and the letter, once the texts of the AI are ready.

- The `deny` rules of `.claude/settings.json` forbid Claude to read this file.
- A line of `profil.md` that is not understood is listed with its phone and email hidden, because the AI reads the messages of the commands too.
- The user still corrects both values in `profil.md`, the only source. The skills do not read these lines, but no rule prevents it: `/update-profil` needs another line of this file.

`init-profil` and `update-profil` do the same with the data of the archive: `archive_contact.json` holds what is taken out of `profile_data.json`.

## Format of `profile.json`

Every key is always there: a missing value is `null`, a missing list is `[]`. Dates are kept as written (`YYYY-MM`, or `présent`).

| Key | Content |
| --- | --- |
| `front_matter` | One object per file (`profil`, `experiences`, `projects`): `schema_version`, `interface_language`, `archive_date`, `generated_on`, `reviewed` |
| `identity` | `first_name`, `last_name`, `title_fr`, `title_en`, `linkedin_url`, `portfolio`, `github_url`, and `hidden_links`: the list of these three links marked `[INVISIBLE]`, so that a choice of the user is not taken for a missing value (#123) |
| `search` | `target_roles` and `contract_types` (lists), `remote`, `availability`, `long_term_ambition`, `not_wanted`, `search_zones` (list of `zone`, `cv_location`) |
| `positioning` | `summary`, `strengths_fr`, `strengths_en` |
| `education` | List of `school`, `degree_fr`, `degree_en`, `field_fr`, `field_en`, `start`, `end`, `details` |
| `skills` | List of `skill_fr`, `skill_en`, `featured` (`true`, `false`, or `null` when not understood) |
| `certifications` | List of `certification`, `authority`, `certification_date`, `url` |
| `languages` | List of `language`, `proficiency_fr`, `proficiency_en` |
| `volunteering` | List of `organization`, `role`, `cause`, `start`, `end`, `description` |
| `references_on_request` | `true`, `false` or `null` |
| `style` | `style_sources`, `style_portrait` |
| `misc` | List of `misc_type`, `text_fr`, `text_en` |
| `experiences` | List of `id`, `company`, `job_title_fr`, `job_title_en`, `location_fr`, `location_en`, `start`, `end`, `do_not_cite` (list), `full_text`, `bullets` (list of `id`, `fr`, `en`) |
| `projects` | List of `id`, `name_fr`, `name_en`, `start`, `end`, `url`, `stack` (list), `do_not_cite` (list), `full_text`, `summary_fr`, `summary_en` |

`full_text` and `positioning.summary` are the original LinkedIn texts. They serve to check the facts of what the AI writes, and are never copied as they are into a document.

Fictional extract:

```json
{
  "experiences": [
    {
      "id": "exemple-sa-2024-03",
      "company": "Exemple SA",
      "job_title_fr": "Data Analyst",
      "job_title_en": "Data Analyst",
      "location_fr": "Lyon, France",
      "location_en": "Lyon, France",
      "start": "2024-03",
      "end": "présent",
      "do_not_cite": ["CTO"],
      "full_text": "Analyse des ventes pour trois équipes commerciales...",
      "bullets": [
        {
          "id": "b2",
          "fr": "Automatisation du reporting hebdomadaire en Python",
          "en": "Automated the weekly reporting in Python"
        }
      ]
    }
  ]
}
```
