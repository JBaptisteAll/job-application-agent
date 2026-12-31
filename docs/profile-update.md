# Profile update from a newer archive

> Status: implemented. Related issues: #24 (this document), #14 (`profil.md` structure), #57 (experience and project files), #25 (fact checks).

The user made their profile with `/init-profil`, then corrected it by hand. Months later, they add a new position on LinkedIn and bring a newer export. `/update-profil` brings what is new into the profile **without changing any line the user wrote**.

## Principles

1. **Never rewrite, only insert.** Every existing line of `profil.md`, `experiences.md` and `projets.md` stays as it is, in the same order. Only three kinds of lines may change: `archive_date` and `reviewed` in the front matter, and a line that only says there is nothing yet (`N/A`, "Aucune expérience dans l'archive.", or its English version).
2. **Compare archives, never the user's files.** The new archive is compared with the copy of the previous one (`user_data/archive_snapshot.json`, saved by `write-profile`). The user's corrections play no part: they cannot be lost, and they are never questioned.
3. **Add what is new, report what changed.** The user decides, as with every text of the agent.
4. **Each change is reported once.** After the update, the copy is replaced by the new archive.

## What happens to each change

| Change in the new archive | What the agent does |
| --- | --- |
| New experience or project | Added to `experiences.md` or `projets.md`, with its AI texts, before the next known entry or at the end of the file |
| New skill | Row added at the end of the skills table, featured `non` or `no`. Skipped and listed in the report when the table already has it, under its French or English name, whatever the capital letters or the plural (#139) |
| Tool named in a new experience or project, absent from the skills | Row added at the end of the skills table, featured `non` or `no`, with the entries where it was found (#75). Skipped when the table already has it, under any of its names |
| New certification | Row added at the end of the certifications table |
| New education, language or volunteering | Listed in the report, for the user to add |
| Changed value (email, end date, title…) | Listed as "before → after", never written |
| Changed description of an experience or project | Listed with the text before and after, and AI suggestions for the new facts only (1 to 8 points, or a full project summary) |
| Entry missing from the new archive | Listed, never deleted |
| Section title renamed by the user, unknown in both languages | Nothing is inserted at random: the new rows are listed, ready to copy |

`reviewed` goes back to `false` in every file that got a new entry.

The messages, the report and the labels of the new entries are in the interface language. The sections are found by their title in French or in English, so a file written in either language can be updated (#55).

## Matching entries

| Section | Key |
| --- | --- |
| Experiences, projects | Their identifier (company and start date, or short title) |
| Skills | The name, without case |
| Certifications | Name and authority |
| Education | School and degree |
| Languages | Name |
| Volunteering | Organization and start date |

Extra spaces and line breaks are ignored. A company or a project renamed on LinkedIn changes its identifier: it is reported as one missing entry and one new entry.

## Steps

1. `uv run update-profil`: compares the archives and writes `user_data/work/update_changes.json` (what the AI writes) and `user_data/work/update_report.md`. No profile file changes. The AI reads this report, so a new phone or email is announced without its value, which is in `user_data/work/archive_contact.json` (#103).
2. The skill writes `user_data/work/ai_texts.json` from scratch: texts of the new entries and suggestions, following `.claude/skills/shared/writing-rules.md`.
3. `uv run check-texts --update`: checks only these texts.
4. `uv run update-profil --apply`: inserts the new entries, updates the front matters, replaces the copy of the archive and completes the report.

A profile made before this feature has no copy of the archive: the update explains it and changes nothing.
