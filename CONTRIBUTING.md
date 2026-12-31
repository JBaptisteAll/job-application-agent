# Contributing

Thanks for your interest in improving job-application-agent. This guide explains how to propose a change.

## Before you start

- Every change starts with an issue. Check the [existing issues](https://github.com/JBaptisteAll/job-application-agent/issues) first, then open a new one with the **Task** or **Bug report** form if needed.
- Set up your environment by following the [development setup](#development-setup) below. The pre-commit hooks must be installed before your first commit.
- Never commit personal data: CVs, LinkedIn archives, or generated profiles. The hooks block the most common cases, but you remain responsible for what you push. In examples and tests, use invented people, companies and offers only: see the [anonymization checklist](docs/anonymization-checklist.md).

## Development setup

This repository uses [pre-commit](https://pre-commit.com) to run checks before every commit: formatting, linting, secret detection, and blocking of large or personal data files.

Prerequisites: Git and [uv](https://docs.astral.sh/uv/).

1. Install the project and its development dependencies:

   ```
   uv sync
   ```

2. Install pre-commit:

   ```
   uv tool install pre-commit
   ```

3. Activate the hooks in your clone of the repository:

   ```
   pre-commit install
   ```

4. Check that every file passes:

   ```
   pre-commit run --all-files
   ```

From then on, a commit that fails a check is blocked. Fix the reported issue, run `git add` again, then commit.

## Checking a change

| You changed | Run | Details |
| --- | --- | --- |
| Anything | `uv run pytest` | The tests that need LibreOffice are skipped when it is not installed. The CI runs them all. |
| The reading rules of the offers | `/test-lecture public`, in Claude Code | It reads fictional offers three times each and compares the result with the expected answers: see [offer readings](docs/offer-readings.md). |
| A skill | The whole flow with Camille Exemple, an invented person, in a separate clone | See [the fictional profile](docs/fictional-profile.md). |
| `README.md` or `docs/guide.md` | `uv run pytest tests/test_guides.py` | Change the French version too: both must hold the same parts. |

The CV template is `src/job_application_agent/templates/cv_template.docx`. It can be edited in Word: type each `{{ ... }}` or `{% ... %}` tag in one go, without changing its formatting in the middle, then run the tests to check that every tag still works.

## Who can open a pull request

Issues are open to everyone. Pull requests are limited to collaborators while the project is in its early stage.

To contribute code, open an issue first to discuss the change. If it fits the project, the maintainer may invite you as a collaborator so you can open a pull request.

## Branch naming

Never commit on `main`: a pre-commit hook refuses it. Create your branch from an up-to-date `main`, using the format `type/issue-number-short-summary`:

```
feat/14-parse-linkedin-archive
fix/27-encoding-error-in-profile
docs/9-community-files
```

## Commit messages

Commits follow the [Conventional Commits](https://www.conventionalcommits.org) format: `type: short description in the imperative mood`.

| Type | Use it for |
|---|---|
| `feat` | A new feature |
| `fix` | A bug fix |
| `docs` | Documentation only |
| `ci` | GitHub Actions workflows |
| `chore` | Maintenance that does not change behavior |
| `refactor` | Code changes that neither fix a bug nor add a feature |
| `test` | Adding or updating tests |

Example: `feat: add LinkedIn archive parser`

## Pull request process

1. Push your branch and open a pull request against `main`.
2. Fill in the pull request template, including `Closes #<issue-number>` so the issue closes automatically.
3. Make sure the CI checks pass.
4. The maintainer reviews the change and may ask for updates.
5. Once approved, the maintainer merges it with a merge commit.

## Reporting a security issue

Do not open a public issue for security vulnerabilities. Follow the process described in [SECURITY.md](SECURITY.md).
