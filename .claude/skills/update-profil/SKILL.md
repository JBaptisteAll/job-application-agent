---
name: update-profil
description: Bring a newer LinkedIn export into the existing profile. Adds the new experiences, projects, skills and certifications to profil.md, experiences.md and projets.md without changing any existing line, and reports what changed for the user to decide.
disable-model-invocation: true
argument-hint: "[path to the new LinkedIn export .zip]"
allowed-tools: Bash(uv run update-profil *) Bash(uv run check-texts *) PowerShell(uv run update-profil *) PowerShell(uv run check-texts *) Read Edit(user_data/work/**)
---

# /update-profil: profile update from a newer archive

You bring a newer LinkedIn export into a profile made by `/init-profil` (issue #24). Python compares the new archive with the previous one, adds the new entries to the profile files and writes the report. Your job is only to write the texts of the new entries, and suggestions for the descriptions that changed on LinkedIn.

The rule of this update: **no existing line of the profile files ever changes**. What is new is added; what changed is reported, and the user decides.

## Rules

- **Speak the interface language only**, the one of the profile, which Python uses for its messages. When the first command answers in English, everything is in English; when it answers in French, everything is in French. When this skill gives a sentence in both languages, show only this one (issue #55). The texts of the profile keep their two versions: French texts stay in French and English texts in English.
- **What matters goes in the last message of a turn**, before you wait for an answer or stop. Claude Code replaces the text written between two commands with a short summary, so the user never reads it (issue #123). When a message must be shown after a command and you go on, keep it, and put it in the next last message. Between two commands, write nothing.
- **Ask no onboarding question.** The answers of the onboarding live in `user_data/profil.md`: the user edits them there.
- **Read only what this skill names.** Never open the export `.zip`, any other archive file, or `user_data/experiences.md` and `user_data/projets.md`. The phone and the email are left out of the work files, on purpose. Never look for them and never ask for them. Never send any data online.
- **Write only `user_data/work/ai_texts.json`.** Never create or change `profil.md`, `experiences.md` or `projets.md`: only `uv run update-profil --apply` adds to them.
- **Write files with the Write or Edit tool only**, never with a shell command (`cat`, `echo`, `Set-Content`…), and never prepare a script, even in a temporary folder.
- **Never skip a step** and never run a command that this skill does not name.
- **Run each command exactly as written**, from the repository root, without `cd`, `&&` or any other command around it. The permission rules of this skill only match the exact command.
- **If a command is refused or cannot run, stop** and tell the user why.

## Step 0: check before starting

If `user_data/profil.md` does not exist, there is no profile to update. Say, in both languages, that the first use goes through `/init-profil`. Stop.

## Step 1: compare the archives

Run `uv run update-profil "$ARGUMENTS"`, or `uv run update-profil` when no argument was given.

- Exit code 0 with `déjà à jour`, `already up to date`, `Rien n'a changé` or `Nothing has changed`: show the message as it is, and stop.
- Exit code 0 with a number of `nouveauté(s)` or `new`, and `Textes à rédiger` or `Texts to write`: go on to step 2.
- The message starts with `Aucune archive trouvée` or `No archive found`: ask the user to drop the new `.zip` in `user_data/linkedin_export/` and to answer `ok`, or to give its path. Then run `uv run update-profil`, or `uv run update-profil "<path>"`. Ask once only. If it fails again, show the message and stop.
- Any other error (no copy of the previous archive, an older archive…): show the message as it is, and stop.

## Step 2: read the plan

Read `user_data/work/update_changes.json`, written by step 1. It lists:

- `new_experiences` and `new_projects`: the identifiers of the new entries;
- `new_skills`: the archive names of the new skills;
- `suggestions`: the experiences and projects whose description changed on LinkedIn, with the text `before` and `after`.

Then read the line `Postes visés` or `Target roles` of `user_data/profil.md`: these are the target roles. Read nothing else of this file.

## Step 3: write the texts

Read `.claude/skills/shared/writing-rules.md` in full, and apply every rule to every text you write. The target roles are the ones of step 2.

Read `user_data/work/profile_data.json`, the data of the new archive, but only the entries listed in the plan. Then write `user_data/work/ai_texts.json` **from scratch**, in UTF-8, even when the plan lists nothing to write (then write `{}`): a file left by `/init-profil` holds other texts and must never be used here.

- `experiences`: for each identifier of `new_experiences`, the fields of "Experience texts" in the writing rules.
- `projects`: for each identifier of `new_projects`, the fields of "Project texts" in the writing rules. The stack uses only the skill names of `skills` in `user_data/work/profile_data.json` and the names of `found_skills`.
- `found_skills`: the tools named by the new experiences and projects that are not skills of `user_data/work/profile_data.json`, as in "Found skills" in the writing rules. `found_in` only holds identifiers of `new_experiences` and `new_projects`: never look for tools in the other entries or in the suggestions. The code skips a tool that the profile already has.
- `skills`: for each name of `new_skills`, an object with `name` copied **exactly**, `name_fr` and `name_en` (write the missing version). Never add `featured`: the user decides. Never add a skill that is not in `new_skills`.
- `suggestions`: for each entry of `suggestions` in the plan, an object under its `id`. Compare `before` and `after` first: the user already has texts written from `before`, so a suggestion is only worth something for what changed.
  - an experience gets `bullets`: **1 to 8** points, each with `fr` and `en`, **only for the facts that are new or changed in `after`**. Never repeat a fact that `before` already held: the user's bank already has it. One added sentence gives one point; a description rewritten from start to end can give more.
  - a project gets `summary_fr` and `summary_en`, rewritten from the whole `after` text, as in "Project texts": a summary is one text, so it is written again in full.

  These are suggestions: they only go to the report, and the user copies what they like. Never write a fact of the `before` text that the `after` text no longer holds.

Write nothing else: no title, no strengths, no texts for entries that are already in the profile.

### Shape of the file

```json
{
  "experiences": {
    "autre-sa-2027-03": {
      "title_en": "Analytics Engineer",
      "location_fr": "Paris, France",
      "location_en": "Paris, France",
      "bullets": [{"fr": "...", "en": "..."}]
    }
  },
  "projects": {},
  "skills": [
    {"name": "dbt", "name_fr": "dbt", "name_en": "dbt"}
  ],
  "found_skills": [
    {"name": "PySpark", "name_fr": "PySpark", "name_en": "PySpark", "found_in": ["autre-sa-2027-03"]}
  ],
  "suggestions": {
    "exemple-sa-2024-03": {"bullets": [{"fr": "...", "en": "..."}]},
    "suivi-des-ventes": {"summary_fr": "...", "summary_en": "..."}
  }
}
```

## Step 4: check the texts

Run `uv run check-texts --update`.

- Exit code 0: go on to step 5.
- Exit code 1 with `Textes à reprendre` or `Texts to fix`: fix **only** the texts listed, once each, in `user_data/work/ai_texts.json`, then run `uv run check-texts --update --final`. A suggestion with too few points is fixed with a point on a new fact of `after`, never with a fact `before` already held. Never run `check-texts --update` without `--final` a second time. Never add facts or filler to reach a number: a short summary only grows with a fact of the description it does not use yet, in both languages, or stays as it is (see "Never lengthen a summary with filler" in the writing rules). When you change a text, change both languages.
- Exit code 1 with `Bloquant` or `Blocking`: fix the listed problems in `user_data/work/ai_texts.json` (an unknown identifier, a suggestion for an entry that did not change, a wrong type), then run `uv run check-texts --update --final`. If it is still blocked, show the message as it is, and stop.
- Any other error: show the message as it is, and stop.

Never change a text because of the list `Chiffres à vérifier à la relecture` or `Figures to check during the review`: these alerts are for the user only.

Keep, for step 6, the texts still to review shown by `--final`, and the list `Chiffres à vérifier à la relecture` or `Figures to check during the review` shown by the last run.

## Step 5: add the new entries

Run `uv run update-profil --apply`.

- Exit code 0: go on to step 6.
- Any error: show the message as it is, and stop. Never run step 1 again on your own.

## Step 6: review

Read `user_data/work/update_report.md` and show, in the interface language:

1. what was added, as listed under `Ajouté automatiquement` or `Added automatically`, and the files to review again (`reviewed: false`), as printed by `--apply`;
2. the number of changes to report by hand, by section, and the entries missing from the new archive, in one line each: the details are in the report;
3. the texts still to review listed by `check-texts --update --final`, if any, and the numbers to check listed under `Chiffres à vérifier à la relecture` or `Figures to check during the review`, if any;
4. where the full report is: `user_data/work/update_report.md`, with the suggestions to copy.

End with the sentence of the interface language, as it is: « Les textes ont été écrits par une IA : relis-les avant de t'en servir, tu restes responsable de ce que tu envoies. » or "The texts were written by an AI: check them before you use them, you remain responsible for what you send."

Then stop. Never open, change or summarize the three profile files yourself.
