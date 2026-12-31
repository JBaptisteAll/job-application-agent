# Generation of the CV and the cover letter

> Status: implemented. Related issues: #28 (this document), #17 (editable areas), #29 (offer analysis), #30 (CV length), #62 (cover letter rules).

Once the user decides to apply, the AI chooses and writes, and Python checks and creates the files. The rules of the content are in [`editable-areas.md`](editable-areas.md) and [`letter-rules.md`](letter-rules.md).

## Principles

1. **The AI never touches a document.** It writes its choices in one work file. Python fills the templates.
2. **Every problem at once.** The CV and the letter are checked in the same run, so that one correction is enough.
3. **Nothing is ever replaced.** A document the user may have edited in Word stays as it is.
4. **Nothing is ever sent.**

## Steps

The second part of the `/candidature` skill, once the user decided to apply:

1. **Message for an AI**, if the offer holds one: the skill asks the user whether they want to answer it.
2. **Rules of the letter**: `letter-guide` shows those that apply (see [`letter-rules.md`](letter-rules.md)).
3. **Choices and texts**: the AI writes the work file.
4. **Checks**: `generate-documents --check`, until no problem is left.
5. **Second reading**: the `relecteur-candidature` agent reads the offer, the profile and the preview as a recruiter would. It starts without the conversation, so it does not defend the texts. It proposes at most 8 corrections and never adds a fact. The skill applies those that are right, once, then runs the checks again.
6. **Files and summary**: `generate-documents`.

`/candidature <folder>` goes back to an application already analysed: to decide, to generate the documents, or to change them.

## Commands

| Command | Result |
| --- | --- |
| `uv run generate-documents <folder> --check` | Checks the texts and writes `user_data/work/preview.md`, for the second reading. No document is created. |
| `uv run generate-documents <folder>` | The same checks, then the files, and the summary shown to the user |
| `uv run letter-guide fr` or `en` | Creates `user_data/regles_lettre.md` if needed, and shows the rules of the letter |
| `uv run export-pdf <folder>` | The PDF of each document that was changed in Word since its PDF |

None of them makes an AI call.

## The work file

`user_data/work/application_texts.json`, written by the AI:

```json
{
  "folder": "exemple-sa_2026-12-16",
  "cv": {
    "profile": "Data Analyst...",
    "skills": [{"category": "Langages", "skills": ["SQL", {"name": "Python", "libraries": ["pandas"]}]}],
    "experiences": [
      {"id": "exemple-2025-03", "bullets": [{"id": "b2"}, {"id": "b1", "text": "..."}]}
    ],
    "practices": ["Modélisation de données"],
    "certifications": [{"name": "Certification Exemple", "tool": "SQL"}],
    "projects": [{"id": "suivi-des-ventes", "synthesis": "..."}],
    "misc": ["Escalade et randonnée"]
  },
  "letter": {"body": ["...", "...", "..."], "recruiter": null, "city": "Lyon"}
}
```

- `folder` is the folder of the application. The texts of another offer are refused.
- `bullets`: without `text`, the point is copied from `experiences.md`. With it, it is a small adjustment.
- Every experience needs at least one point. Only an experience with no point in the language of the offer is shown without one, with a note for the user.
- `skills`: a skill is a name, or a language with its `libraries`, shown as "Python (pandas)".
- `practices`: the general notions that the offer asks for. Python writes them on the last skill line. Optional.
- `certifications`: the certifications to show, in order, each with the tool that it covers. The offer must ask for this tool. Python adds the issuer. When the key is missing, none is shown.
- `misc`: the text of an item of section 13 of `profil.md`, or the name of a volunteering organization.

## Problems, alerts and notes

| Kind | Example | What happens |
| --- | --- | --- |
| Problem | A missing skill, an invented number, a number of another experience, a detail marked `Exclusions`, an unknown identifier, a trap word | Nothing is created. The AI corrects. |
| Alert | A forbidden expression of the user, a letter too long, a CV that Python cannot bring to one page without cutting a sentence | The AI corrects once. What remains is shown to the user. |
| Points to shorten | A point of two lines, while Python removed content to fit on one page | The AI shortens it once, then Python fits the page again. |
| Note | A number of years to check, a number that only the offer gives, a name that is neither in the profile nor linked to it by the analysis, a link left to complete, a title with a seniority level, a position with no title in the language of the CV, a profile not reviewed yet | Shown to the user |

## The files

In `user_data/applications/<company>_<YYYY-MM-DD>/`, next to the analysis:

| File | Content |
| --- | --- |
| `CV_Camille_Martin_Data_Analyst.docx` and `.pdf` | The CV |
| `LM_Camille_Martin_Data_Analyst.docx` and `.pdf` | The cover letter (« lettre de motivation »). For an offer in English, it is `Cover_Letter_Camille_Martin_Data_Analyst` (#136) |
| `analyse.md` | The full analysis of the offer, with a part for the notes of the user (see [`offer-analysis.md`](offer-analysis.md#the-full-analysis-analysemd)) |
| `application_texts.json` | The texts of the last version, to start a later change from |
| `application_texts_draft.json` | Texts that never became documents, kept when another application started (#130). `/candidature <folder>` starts again from the most recent texts |

- The properties of the files name the user as the author, with a title such as `CV Camille Martin, Data Analyst`, which many PDF readers show in their tab. Nothing of the template is left in them (#122).
- A new generation ends with `_v2`, then `_v3`. Both documents always share their version.
- The PDF files need LibreOffice. Without it, the user exports them from Word.
- A PDF is no longer up to date once its Word file is edited: `export-pdf` creates it again from the edited file.

## The summary

It lists the files, what was removed to fit on one page, what the offer asks and the profile does not have, the skills of the user that the offer asks and that no document shows, the alerts and the notes. A missing skill appears **only** there, never in a document.
