# Generation of the CV and the cover letter

> Status: implemented, except the skill. Related issues: #28 (this document), #17 (editable areas), #29 (offer analysis), #30 (CV length), #62 (cover letter rules).

Once the user decides to apply, the AI chooses and writes, and Python checks and creates the files. The rules of the content are in [`editable-areas.md`](editable-areas.md) and [`letter-rules.md`](letter-rules.md).

## Principles

1. **The AI never touches a document.** It writes its choices in one work file. Python fills the templates.
2. **Every problem at once.** The CV and the letter are checked in the same run, so that one correction is enough.
3. **Nothing is ever replaced.** A document the user may have edited in Word stays as it is.
4. **Nothing is ever sent.**

## Commands

| Command | Result |
| --- | --- |
| `uv run generate-documents <folder> --check` | Checks the texts and writes `user_data/work/preview.md`, for the second reading. No document is created. |
| `uv run generate-documents <folder>` | The same checks, then the files, and the summary shown to the user |
| `uv run export-pdf <folder>` | The PDF of each document that was changed in Word since its PDF |

None of them makes an AI call.

## The work file

`user_data/work/application_texts.json`, written by the AI:

```json
{
  "folder": "exemple-sa_2026-12-16",
  "cv": {
    "profile": "Data Analyst...",
    "skills": [{"category": "Langages", "skills": ["SQL", "Python"]}],
    "experiences": [
      {"id": "exemple-2025-03", "bullets": [{"id": "b2"}, {"id": "b1", "text": "..."}]}
    ],
    "projects": [{"id": "suivi-des-ventes", "synthesis": "..."}],
    "misc": ["Escalade et randonnée"]
  },
  "letter": {"body": ["...", "...", "..."], "recruiter": null, "city": "Lyon"}
}
```

- `folder` is the folder of the application. The texts of another offer are refused.
- `bullets`: without `text`, the point is copied from `experiences.md`. With it, it is a small adjustment.
- An experience that the AI does not name is shown with no point.
- `misc`: the text of an item of section 13 of `profil.md`, or the name of a volunteering organization.

## Problems, alerts and notes

| Kind | Example | What happens |
| --- | --- | --- |
| Problem | A missing skill, an invented number, an unknown identifier, a trap word | Nothing is created. The AI corrects. |
| Alert | A forbidden expression of the user, a letter too long | The AI corrects once. What remains is shown to the user. |
| Note | A number of years to check, a title with a seniority level | Shown to the user |

## The files

In `user_data/applications/<company>_<YYYY-MM-DD>/`, next to the analysis:

| File | Content |
| --- | --- |
| `CV_Camille_Martin_Data_Analyst.docx` and `.pdf` | The CV |
| `LM_Camille_Martin_Data_Analyst.docx` and `.pdf` | The cover letter (« lettre de motivation ») |
| `application_texts.json` | The texts of the last version, to start a later change from |

- A new generation ends with `_v2`, then `_v3`. Both documents always share their version.
- The PDF files need LibreOffice. Without it, the user exports them from Word.
- A PDF is no longer up to date once its Word file is edited: `export-pdf` creates it again from the edited file.

## The summary

It lists the files, what was removed to fit on one page, what the offer asks and the profile does not have, the skills of the user that the offer asks and that no document shows, the alerts and the notes. A missing skill appears **only** there, never in a document.
