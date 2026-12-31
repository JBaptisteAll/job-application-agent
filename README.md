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
| `user_data/backups/` | A copy of your profile files, made before each change of language | `/init-profil` |
| `user_data/applications/` | One folder per application, such as `exemple-sa_2026-12-08/`: CV, cover letter, offer analysis | The agent |

**PDF files.** Each CV and cover letter is a Word file. With [LibreOffice](https://www.libreoffice.org/) installed (free), the agent also creates the PDF and keeps the CV on one page. After a change in Word, `uv run export-pdf <folder>` creates the PDF again.

**French or English?** `/init-profil` asks which language the tool speaks. To change it later, run `/init-profil` again: it only asks for the language, then changes the messages and the titles of your profile files, never what you wrote. The CV and the letter follow the language of each offer.

**A newer LinkedIn export?** Drop it in `user_data/linkedin_export/` and run `/update-profil`. New experiences, projects, skills and certifications are added to your profile without changing any line you wrote; everything else that changed is listed in `user_data/work/update_report.md`, for you to decide.

To delete every personal file and keep the `README.md` files, run from the repository root (this cannot be undone):

```bash
git clean -fdX user_data/
```

### What is sent to Anthropic

The skills run in Claude Code. What Claude reads leaves your computer and is sent to Anthropic, which makes Claude.

| Claude reads | Claude does not receive |
| --- | --- |
| Your name, your public links (LinkedIn, GitHub, portfolio), your experiences, education, skills, projects and the rest of your profile | Your phone and your email: Python takes them out of the work files, then adds them to the CV and the letter |
| Your answers to the questions of `/init-profil` | Your LinkedIn export itself, with its messages, invitations and contacts. From the invitations, Python only keeps the address of your own profile |
| The text of your recent posts and former cover letters, only if you choose them as a model for your style | The final Word and PDF files |
| The job offers, and the texts of your applications | |

- **`profil.md` still holds your phone and your email**, because this is where you correct them. The skills never ask Claude to read these lines, but nothing technical prevents it: do not give this file to Claude yourself.
- **A link is opened only after you accept it.** Claude Code shows it to you first. Refuse it when it is not exactly the link of the offer.
- **Your Claude account decides how long this data is kept**, and whether it can be used to train the models. See [how Claude Code uses data](https://code.claude.com/docs/en/data-usage) and your [privacy settings](https://claude.ai/settings/data-privacy-controls).
- **Claude Code also keeps your conversations on your computer**, in `~/.claude/projects/`. The command above does not delete them.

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

## Measuring the reading of the offers

In Claude Code, `/test-lecture public` reads fictional offers three times each and compares the result with the expected answers. Run it after a change of the reading rules: see [docs/offer-readings.md](docs/offer-readings.md).

## Trying the agent with a fictional profile

`uv run fictional-archive` creates the LinkedIn export of Camille Exemple, an invented person. In a separate clone, you can then run `/init-profil` and `/candidature` without any real data: see [docs/fictional-profile.md](docs/fictional-profile.md).

## Contributing

Contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request, and [SECURITY.md](SECURITY.md) to report a vulnerability.
