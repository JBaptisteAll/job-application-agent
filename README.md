# job-application-agent

**English** | [Français](README.fr.md)

Generates CVs and cover letters tailored to each job offer from a LinkedIn archive, with human review.

> **Your responsibility.** The texts are written by an AI. Read every CV and every cover letter before you send it: you remain responsible for its content. The agent lists the numbers to check, but it never replaces your review.

## Your personal data

Every personal file lives in `user_data/`. Nothing you put there is sent to GitHub: `.gitignore` and a pre-commit hook keep only the `README.md` files that explain the folders.

| Folder or file | Content | Filled by |
| --- | --- | --- |
| `user_data/linkedin_export/` | Your LinkedIn export (`.zip`) | You |
| `user_data/cover_letters/` | Up to 5 former cover letters, PDF or DOCX (optional) | You |
| `user_data/profil.md`, `experiences.md`, `projets.md` | Your profile, to review and correct | `/init-profil`, then you, then `/update-profil` for each newer LinkedIn export |
| `user_data/regles_lettre.md` | Your writing rules for cover letters, to edit as you like | Created by the agent before your first letter, then you |
| `user_data/archive_snapshot.json` | A copy of the archive data your profile comes from, used by `/update-profil` to find what changed. Keep it. | The agent |
| `user_data/work/` | Work files of the commands | The agent |
| `user_data/applications/` | One folder per application, such as `decathlon_2026-12-08/`: CV, cover letter, offer analysis | The agent |

**PDF files.** Each CV and cover letter is a Word file. With [LibreOffice](https://www.libreoffice.org/) installed (free), the agent also creates the PDF and keeps the CV on one page. After a change in Word, `uv run export-pdf <folder>` creates the PDF again.

**A newer LinkedIn export?** Drop it in `user_data/linkedin_export/` and run `/update-profil`. New experiences, projects, skills and certifications are added to your profile without changing any line you wrote; everything else that changed is listed in `user_data/work/update_report.md`, for you to decide.

To delete every personal file and keep the `README.md` files, run from the repository root (this cannot be undone):

```bash
git clean -fdX user_data/
```

## Development setup

This repository uses [pre-commit](https://pre-commit.com) to run checks before every commit: formatting, linting, secret detection, and blocking of large or personal data files.

Prerequisites: Git and [uv](https://docs.astral.sh/uv/).

1. Install pre-commit:

   ```
   uv tool install pre-commit
   ```

2. Activate the hooks in your clone of the repository:

   ```
   pre-commit install
   ```

3. Check that every file passes:

   ```
   pre-commit run --all-files
   ```

From then on, a commit that fails a check is blocked. Fix the reported issue, run `git add` again, then commit.

## Running the tests

1. Install the project and its development dependencies:

   ```
   uv sync
   ```

2. Run the tests:

   ```
   uv run pytest
   ```

The CV template is `src/job_application_agent/templates/cv_template.docx`. It can be edited in Word: type each `{{ ... }}` or `{% ... %}` tag in one go, without changing its formatting in the middle, then run the tests to check that every tag still works.

## Contributing

Contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request, and [SECURITY.md](SECURITY.md) to report a vulnerability.
