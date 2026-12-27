# LinkedIn archive files

> Status: phase 1 specification. Related issues: #15 (this document), #21 (archive reader), #22 (output format), #14 (`profil.md` structure), #16 (onboarding), #44 (contacts feature), #50 (differences between exports), #54 (approved cover letters as style models).

This document defines which files and columns of the LinkedIn data export the agent may read, how it finds them, and what it does when one is missing. Any file or column not listed here is ignored by design.

## Principles

1. **Allowlist only.** The agent reads only the files listed below. Any other file, including new files added by LinkedIn in future exports, is ignored automatically.
2. **Only useful columns.** In an allowed file, the agent reads only the columns needed for the CV, the cover letter or an optional feature.
3. **Every file is optional.** LinkedIn adds, removes and renames files between exports (see #50). A missing file never stops the agent.
4. **Filter in code before any AI call.** Files are parsed and filtered by code. Only the data needed for a task is sent to the AI model, to reduce cost and noise.
5. **A human always decides.** The agent prepares documents and drafts. It never sends a message or submits an application by itself.

These choices are made for usefulness, cost and reliability. The user processes their own export for their own job search, which is a personal use.

## Data sources

- **The LinkedIn data export** (`Complete_LinkedInDataExport_<MM-DD-YYYY>.zip`) is the main data source.
- **Former cover letters** (PDF or DOCX) that the user may place in `user_data/cover_letters/`. They are optional, and only used to capture the writing style (see [`onboarding.md`](onboarding.md#writing-style)).
- **The profile PDF** downloaded from LinkedIn is not read by the agent. It is used only as a reference in tests (#31). Comparing it with the export showed two gaps: the field of study, which the user gives during the onboarding, and the LinkedIn profile URL, which is only in `Invitations.csv` (#124).

## Allowed files and columns

| File | Columns read | Used for |
| --- | --- | --- |
| `Profile.csv` | First Name, Last Name, Headline, Summary, Geo Location, Websites | Name, headline, summary, city (pre-fills the first search zone), portfolio link |
| `Email Addresses.csv` | Email Address, Primary | Contact email: the primary address only |
| `PhoneNumbers.csv` | Number, Type | Contact phone number |
| `Positions.csv` | Company Name, Title, Description, Location, Started On, Finished On | Experience |
| `Education.csv` | School Name, Start Date, End Date, Notes, Degree Name, Activities | Education |
| `Skills.csv` | Name | Skills, in file order |
| `Certifications.csv` | Name, Url, Authority, Started On, Finished On | Certifications |
| `Projects.csv` | Title, Description, Url, Started On, Finished On | Projects section |
| `Languages.csv` | Name, Proficiency | Languages |
| `Volunteering.csv` | Company Name, Role, Cause, Started On, Finished On, Description | Volunteering |
| `Recommendations_Received.csv` | Status | Recommendations rule below |
| `Invitations.csv` | Direction, inviterProfileUrl, inviteeProfileUrl | Address of the user's own LinkedIn profile. See the invitations rule below |

**Recommendations rule:** if at least one recommendation has the status `VISIBLE`, the CV ends with "References available on request". The names and text of recommendations are never read, and recommendations are never mentioned in the cover letter.

**Invitations rule (#124):** each row holds two addresses, the one of the user and the one of another person. `Direction` tells which one is the user's: the inviter of an invitation sent (`OUTGOING`), the invitee of an invitation received (`INCOMING`). Code keeps this one only, when it is the same on every row. The addresses of the other people are never written in a file and never sent to the AI. Their names and the messages are never read.

**GitHub account (#124):** it has no column of its own. Code searches it in `Websites`, then in the `Url` and `Description` of the projects, then in a website such as `name.github.io`. The first place that names an account decides. When it names two different accounts, nothing is proposed.

### Files used only by optional features

| File | Columns read | Used for |
| --- | --- | --- |
| `Connections.csv` | All | Contacts feature (#44) |
| `Shares.csv` | Date, ShareCommentary | Writing style (section 12 of `profil.md`) |

#### `Connections.csv`

- This file is read **only** by the contacts feature, never during profile generation.
- Code filters connections by the target company before any AI call.
- Messages are drafted only. The user always sends them manually, since LinkedIn's terms forbid automated messaging.
- The file starts with a few lines of notes before the header row. The parser skips them.

#### `Shares.csv`

- This file contains the user's own posts. It is read **only** if the user answered `posts` or `les deux` to the writing style question of the onboarding (see [`onboarding.md`](onboarding.md#writing-style)).
- Code selects up to 10 recent posts with at least 500 characters, and removes emojis, hashtags and links before any AI call.
- The AI writes a style portrait from them once. The posts themselves are never copied into a document.

### Pending decision

The `Jobs/` folder, including `Job Seeker Preferences.csv`, was present in the 2026-08-30 export and absent from the 2026-11-16 export. Its status will be decided once #50 confirms why.

## Excluded columns in allowed files

| File | Excluded columns | Reason |
| --- | --- | --- |
| `Profile.csv` | Maiden Name, Address, Birth Date, Zip Code, Industry, Twitter Handles, Instant Messengers | Not useful for a CV or cover letter. A French CV shows the city only. |
| `Email Addresses.csv` | Confirmed, Updated On | Not needed |
| `PhoneNumbers.csv` | Extension | Not needed |
| `Certifications.csv` | License Number | Not needed, and sometimes a copy of the URL |
| `Recommendations_Received.csv` | All except Status | See the recommendations rule |
| `Invitations.csv` | From, To, Sent At, Message | See the invitations rule |

## Files never read

Any file that is not listed above is ignored. This includes private files such as `messages.csv`, the other message files, `SearchQueries.csv`, `Logins.csv`, `Security Challenges.csv`, `Private_identity_asset.csv` and the advertising files.

Two files were reviewed and deliberately left out:

- `Profile Summary.csv`: empty in both exports reviewed; the `Summary` column of `Profile.csv` holds the summary.
- `Endorsement_Received_Info.csv`: every skill was endorsed once, often under a name that differs from `Skills.csv`, so it adds no useful signal.

## File name matching

- Names are compared **without regard to letter case**.
- An optional suffix made of an underscore and digits before `.csv` is accepted, because older exports used names such as `Comments_<member_id>.csv`.
- Files are searched at the root of the archive. Subfolders are only used for files explicitly listed with their folder.

## Missing files and missing values

- A missing file never stops the agent. The fields it would have filled are written as `[À COMPLÉTER]` in `profil.md`, so the user can complete them or choose not to show them.
- How `profil.md` handles missing values, hidden values and the required minimum is defined in [`profil-structure.md`](profil-structure.md).

## Known data quality issues

Found in real exports. They are handled in two places.

**Cleaned by code** in `src/job_application_agent/archive.py` and `cleaning.py` (#21), with the same result on every run:

- HTML entities remain in text, such as `&amp;` instead of `&`.
- `Websites` uses a special format: `[LABEL:https://...]`.
- Values may have extra spaces at the end or double spaces inside.
- Dates use English month abbreviations, such as `Sep 2026`, and `Connections.csv` uses `15 Nov 2026`. Dates are converted to ISO format (`2026-09`, `2026-11-15`). An empty end date means "present". A date in an unknown format is kept unchanged.
- Some dates are missing, for example education dates. They stay empty.
- Empty rows, such as in `PhoneNumbers.csv`, are dropped.
- Links in `Websites` can carry tracking parameters (`utm_source`, `utm_medium`…). They are removed, other parameters are kept.
- Project URLs can be empty. They stay empty.
- In `Shares.csv`, line breaks inside a post appear as a quote, a line break and a quote (`"` + new line + `"`), which must be cleaned before the text is used.

**Left to the profile generation step**, because fixing them needs judgment that a fixed rule cannot make reliably:

- Line breaks are removed from long texts, so section titles are glued to the next sentence.
- The same phone number can appear several times in different formats.
- `Skills.csv` contains near-duplicates, such as `Python` and `Python (langage de programmation)`, in several languages.
- Project titles can contain emojis.

## Output format

`build_profile_data` (`src/job_application_agent/profile_data.py`, #22) turns the files read from the archive into one profile structure. The init command (milestone 4) uses it to write `profil.md`, `experiences.md` and `projets.md`. No AI is used at this step.

**Every value records its source:**

```json
{"value": "Data Analyst", "source": {"file": "Positions.csv", "column": "Title"}}
```

- The source uses the standard file name (`Positions.csv`, even if the archive holds `Positions_123456.csv`) and the column name of this document, even if the archive used an alias. It stays the same from one export to the next.
- A missing or empty value is `null`. The init command writes it as `[À COMPLÉTER]` with `<!-- src: user -->`; a value with a source is written with `<!-- src: linkedin, <file> -->`.
- The output only holds objects, lists, strings, booleans and `null`, so it can be saved as JSON.

**Structure** (`V` is a value with its source):

| Key | Content | Rule |
| --- | --- | --- |
| `schema_version` | `1` | |
| `archive_date` | `YYYY-MM-DD` | Read in the name of the `.zip`, `null` if absent |
| `identity` | `first_name`, `last_name`, `headline`, `location`, `email`, `phones` (list), `websites` (list of `label` and `url`), `linkedin_url` | Primary email only. Every phone row is kept: duplicates are handled at profile generation. The commands save `email` and `phones` apart, in `archive_contact.json`, so that the AI never reads them (#103). |
| `summary` | `V` | |
| `experiences` | `id`, `company`, `title`, `location`, `start`, `end`, `description` | Most recent first. An empty end date means "present". `id` is a plain string, created from the company and the start date (see [`experience-project-files.md`](experience-project-files.md#identifiers)). |
| `education` | `school`, `degree`, `start`, `end`, `notes`, `activities` | |
| `skills` | list of `V` | File order kept. It does not follow the "Top skills" of the profile, so featured skills are chosen at profile generation. |
| `certifications` | `name`, `authority`, `url`, `start`, `end` | |
| `projects` | `id`, `title`, `description`, `url`, `start`, `end` | Archive order. `id` is a plain string, created from the title. |
| `languages` | `name`, `proficiency` | |
| `volunteering` | `organization`, `role`, `cause`, `start`, `end`, `description` | |
| `references_on_request` | `V` with `true` or `false` | `true` if at least one recommendation is `VISIBLE` |

Keys are fixed and in English, as required by [`profil-structure.md`](profil-structure.md). `Connections.csv` and `Shares.csv` are not in this structure: they feed optional features, which read them directly from the archive reader.

## Open questions

- **`Jobs/` folder:** see the pending decision above and #50.
