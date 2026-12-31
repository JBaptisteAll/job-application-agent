# Anonymization checklist

> Status: implemented. Related issues: #34 (this document), #81 (`user_data/`), #33 (`find-personal-data`).

This repository is public. Nothing about a real person is published, except what its author chose to show. Run this checklist before each release, and when a change comes from a trial with a real profile or a real offer.

## Before each release

1. **Search your data in the files that Git publishes.** From the root of the repository, with your real profile in `user_data/`:

   ```text
   uv run find-personal-data --repository
   ```

   It searches your name, email, phone, LinkedIn and portfolio links, companies, schools and projects. It runs on your computer, without AI, and shows only the kind of the values found, never the values. It cannot read images: open the ones it lists.
2. **Run the hooks on every file:** `uvx pre-commit run --all-files`. They look for secrets and refuse the files below. On `main`, « Forbid commits on main » fails: this is normal, nothing is being committed.
3. **Read again what a command cannot judge** in the examples of the documentation, the comments and the tests: a sentence copied from a real offer, the name of a company you applied to, the name of another person.
4. **Read again the issues and the pull requests** written since the last release. They are public, with their former versions: a name removed later stays visible in the history of the text.

A common name can give a false alert, such as a project called « Suivi des ventes »: open the file and decide.

## What can never be committed

| File | Refused by |
| --- | --- |
| Everything in `user_data/`, except three `README.md` | `.gitignore` and the `forbid-personal-data` hook |
| `.zip` and `.csv`, wherever they are: LinkedIn exports, contacts, messages | The same two rules |
| `.pdf`, `.doc`, `.docx`, `.xls` and `.xlsx`: CVs, letters, lists of offers. The only exceptions are the two templates of `src/job_application_agent/templates/` | The same two rules |

The hook also runs on GitHub for each pull request. A person who did not install it is stopped there, but the file is already public: see below.

## What is public on purpose

- the name of the author, in `LICENSE` and `pyproject.toml`;
- the GitHub account that holds the repository, and its masked email address in the commits;
- the initials in `portfolio.json`, and the contact address of the code of conduct.

Every other person, company, school, offer and project is invented. Use the ones that already exist: Camille Exemple, Camille Martin, Exemple SA, École Exemple.

## Search of 27 December 2026

| Searched | Result |
| --- | --- |
| The 215 commits of the repository, those of the deleted branches included, with their messages | No phone, email, address, date of birth, contact or secret. No export, CV or letter was ever added |
| The issues, the pull requests, their comments and their former versions | The same |
| Names of a real employer, of a real school and of real projects, in examples | A few, replaced by invented ones |
| Short sentences of real offers, and names of companies | Replaced |

**The history was not rewritten.** What was replaced in the files was already public, on the profile of its owner or in job offers, and GitHub keeps the commits of the pull requests anyway. Rewriting would break every link without hiding anything.

## Search of 31 December 2026, for version 1.0.0

| Searched | Result |
| --- | --- |
| The 192 files of the repository, with the real profile of the author | Nothing found |
| The 4 images of `docs/images/`, opened one by one | Only Camille Exemple |

## If something personal was published

1. A password or a key: **cancel it first** on the service that created it. Deleting the file is not enough.
2. Do not only delete the file: it stays in the history. Follow the guide of GitHub, [Removing sensitive data from a repository](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository).
3. Someone else's data: report it privately, as explained in [SECURITY.md](../SECURITY.md).
