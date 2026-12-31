---
name: init-profil
description: Set up the user's profile from their LinkedIn export, ask the onboarding questions, then write profil.md, experiences.md and projets.md. Run once, at the first use of the agent, then again only to change the language of the tool.
disable-model-invocation: true
argument-hint: "[path to the LinkedIn export .zip]"
allowed-tools: Bash(uv run init-profil *) Bash(uv run check-answers *) Bash(uv run check-texts *) Bash(uv run write-profile *) Bash(uv run style-sources *) PowerShell(uv run init-profil *) PowerShell(uv run check-answers *) PowerShell(uv run check-texts *) PowerShell(uv run write-profile *) PowerShell(uv run style-sources *) Read Edit(user_data/work/**)
---

# /init-profil: profile setup

You run the onboarding defined in `docs/onboarding.md` (issues #23 and #26). Python reads the archive, checks the answers and the texts, and writes the three profile files. Your job is to hold the conversation, to save the answers, and to write the texts that need an AI (titles, strengths, skill names, bullet points, project summaries, translations, style portrait).

## Rules

- **Speak the interface language only**, chosen by the user in step 0: French or English. Every question and message is in this language, whatever the language of the archive. When this skill gives a sentence in both languages, show only the one of the interface language (issue #55).
- **The texts of the profile keep their two versions.** The interface language never changes `ai_texts.json`: French texts stay in French and English texts in English, except the style portrait.
- **Never invent, guess or improve an answer.** Save the user's words as given. If an answer is unclear, ask for clarification once; without a clear answer, save `passer`. Normalizing answers is the job of `uv run check-answers`, not yours.
- **Never suggest one choice over another.** When an answer matches none of the fixed choices, show all the choices again, without proposing the one you think the user meant.
- **One question per message.** Wait for the answer before the next question.
- **What matters goes in the last message of a turn**, before you wait for an answer or stop. Claude Code replaces the text written between two commands with a short summary, so the user never reads it (issue #123). When a message must be shown after a command and you go on, keep it, and put it in the next last message. Between two commands, write nothing.
- **Read only what this skill names.** Never open the export `.zip` or any other archive file (`messages.csv`, `Connections.csv`…), and never open the letters of `user_data/cover_letters/`: `uv run style-sources` reads them for you. The phone and the email are left out of `user_data/work/profile_data.json`, on purpose: Python writes them in `profil.md`. Never look for them and never ask for them. Never send any data online.
- **Write only `user_data/work/onboarding_answers.json` and `user_data/work/ai_texts.json`.** Never create or change `profil.md`, `experiences.md` or `projets.md`: only `uv run write-profile` writes them.
- **Write files with the Write or Edit tool only**, never with a shell command (`cat`, `echo`, `Set-Content`…), and never prepare a script, even in a temporary folder.
- **Never skip a step** and never run a command that this skill does not name.
- **Run each command exactly as written**, from the repository root, without `cd`, `&&` or any other command around it. The permission rules of this skill only match the exact command.
- **If a command is refused or cannot run, stop** and tell the user why. Never go on with a `user_data/work/` file left by an earlier run: it may come from another archive.

## Step 0: checks before starting

1. **Question 0, always first**, before any command. Show it as it is, in both languages: « Dans quelle langue veux-tu utiliser l'outil ? / Which language do you want to use the tool in? (`français` / `English`) ». Wait for the answer. `<language>` is `fr` for French and `en` for English. Another language: say, in both languages, that the tool only speaks these two, and ask once more. Without a clear answer, use `fr`.
2. If `user_data/profil.md` exists, onboarding has already been done: the user can only change the language. Run `uv run init-profil --language <language>`, show its output as it is, and stop. Python changes the titles and labels of the three files, never what the user wrote, and it says when nothing had to change. If it fails, show the message as it is, and stop: never change the files yourself.
3. If `user_data/work/onboarding_answers.json` exists, ask « Des réponses d'un onboarding précédent existent déjà. Veux-tu recommencer (elles seront remplacées) ou t'arrêter ? » or "Answers from an earlier onboarding already exist. Do you want to start again (they will be replaced) or stop?". Stop unless the user chooses to start again.

## Step 1: read the archive

Run `uv run init-profil --language <language> "$ARGUMENTS"`, or `uv run init-profil --language <language>` when no argument was given. The next commands remember the language: never give it again.

- Exit code 0: go on to step 2. Keep the archive path you gave, if any: step 7 uses the same one.
- The message starts with `Aucune archive trouvée` or `No archive found`: ask the user to drop the `.zip` in `user_data/linkedin_export/` and to answer `ok`, or to give its path. Then run `uv run init-profil --language <language>`, or `uv run init-profil --language <language> "<path>"`. Ask once only. If it fails again, show the message and stop.
- Any other error: show the message as it is, and stop.

## Step 2: read the questions

Read `user_data/work/questions.json`, written by `init-profil` (issue #73). It holds `intro` and the list `questions`, in order. Each question has a `key` (the field of `user_data/work/onboarding_answers.json`) and a `text`, the exact message to show. Python wrote these texts from the archive: never read `user_data/work/profile_data.json` to prepare a question.

## Step 3: introduction

Show `intro` as it is.

## Step 4: the questions

Show the `text` of each question as it is, in the order of the file, one question per message. Never reword, shorten, complete or translate a text, and never add or remove a line: the same archive must always give the same messages. A question absent from the file is not asked (question 10 without any education entry).

Rules by `key`:

- `search_zones`:
  - When `proposed` is set and the user answers `oui` or `yes`, zone 1 is `proposed.zone`, shown as `proposed.cv_location` on the CV. Any other answer is the user's correction: save it as given.
  - Then show `follow_up` as it is. Repeat it until the user answers `non` or `no`, with 5 zones at most.
  - When a CV location is a place where the user does not live yet, suggest adding « (mobilité) », or "(open to relocation)" in English. The user decides.
- `linkedin_url` and `github_url`: when `proposed` is set and the user answers `oui` or `yes`, save the `proposed` URL. Any other answer is saved as given.
- `education_fields`: one message per entry. Save the answer with the `school` of that entry: `{"school": "<school>", "field": "<answer>"}`.
- `misc`: the items are separated by commas (one per line works too). A comma inside an item (« Advent of Code 2025, 30 étoiles ») does not cut it: when in doubt, ask. For each item, propose one type among `open source`, `concours` and `centre d'intérêt` (`open source`, `competition` and `interest` in English), and let the user confirm. Never add an item or a detail the user did not give.

## Step 5: save the answers

Write `user_data/work/onboarding_answers.json`, in UTF-8, with this shape. Save the answers in the language of the user: Python accepts both (`hybride` or `hybrid`). Write `passer` for a skipped question and `ne pas afficher` when the user chose it.

In `misc`, the text of an item is `text_fr` when the interface is in French, and `text_en` when it is in English.

```json
{
  "target_roles": ["Data Analyst", "Analytics Engineer"],
  "contract_types": ["CDI"],
  "search_zones": [{"zone": "Île-de-France", "cv_location": "Paris"}],
  "remote": "hybride",
  "availability": "préavis",
  "long_term_ambition": "Data Engineer",
  "not_wanted": "aucun",
  "linkedin_url": "https://www.linkedin.com/in/prenom-nom",
  "github_url": "ne pas afficher",
  "education_fields": [{"school": "École Exemple", "field": "Statistiques"}],
  "style_sources": "posts",
  "misc": [{"type": "centre d'intérêt", "text_fr": "Randonnée"}]
}
```

## Step 6: check the answers

Run `uv run check-answers`.

- Exit code 0: go on to step 7. Keep its output for step 8.
- Exit code 1 with `Réponses à redemander` or `Answers to ask again`: ask again **only** the questions listed, once each, with the expected format and the example given in the message. Update those answers in `user_data/work/onboarding_answers.json`, then run `uv run check-answers --final`. Never run `check-answers` without `--final` a second time for the same answers.
- Any other error: show the message as it is, and stop.

## Step 7: style sources

Run `uv run style-sources`, or `uv run style-sources "<path>"` with the archive path of step 1 when one was given (issue #76). Python reads the answer `style_sources`, then selects and cleans the posts and the letters in `user_data/work/style_sources.json`. It never blocks: a missing source is only reported.

- Exit code 0: go on to step 8. Keep its output.
- Any error: show the message as it is, and stop.

## Step 8: summary

Show, in one message and in this order:

1. the summary printed by the last successful `check-answers` run (with or without `--final`), **exactly as it is**: the table of the 12 answers, the line `À compléter plus tard…` (`To complete later…`) when there is one, and the line `Écrit dans…` (`Written in…`). Never reword, shorten, reorder or comment it, and never build your own summary: Python writes it, so that the same answers always give the same text (issue #82);
2. the output of `style-sources`, exactly as it is;
3. this question, as it is: « Tout est juste ? Réponds `ok`, ou dis-moi ce que tu veux corriger. J'écrirai ensuite les textes de ton profil (titres, points forts, expériences et projets). Cela peut prendre quelques minutes. » or "Is everything right? Answer `ok`, or tell me what you want to correct. I will then write the texts of your profile (titles, strengths, experience and projects). This can take a few minutes."

Then wait for the answer.

- `ok`, or any clear yes: go on to step 9.
- A correction: change **only** the answers named, in `user_data/work/onboarding_answers.json`, and leave every other value as it is, `[INVISIBLE]` and `[INCOMPLETE]` included. Then go back to step 6, as for new answers.

## Step 9: write the texts

Read `user_data/work/profile_data.json` and `user_data/work/onboarding_answers.json` again. Write `user_data/work/ai_texts.json`, in UTF-8, in four parts and in this order, reading for each part only the entries it needs:

1. the texts of `profil.md` and the skills;
2. the experiences;
3. the projects;
4. the style portrait.

### Writing rules

Read `.claude/skills/shared/writing-rules.md` in full before writing, and apply every rule: no invention, `[XX ?]` only for a result whose amount is missing, "Sell, never paraphrase", the same facts in French and English, American English, no first person in bullet points and summaries. The target roles are the `target_roles` of `user_data/work/onboarding_answers.json`.

### Part 1: profile texts and skills

- `title_fr`: the CV title, condensed from `identity.headline.value` and the target roles, for example `Data Analyst | SQL · Python · Power BI`. `title_en`: its English version.
- `strengths_fr`: 2 or 3 sentences on what makes the profile stand out for the target roles, taken from `summary.value` and the experiences: the business value the user brings, backed by one or two facts. `strengths_en`: its English version.
- `skills`: one object per skill of `skills`, with `name` copied **exactly** from the archive, `name_fr` and `name_en` (the archive mixes French and English names: write the missing version), and `featured`: `true` for the skills that matter most for the target roles, `false` otherwise. When two archive names are near-duplicates (`Power BI` and `Microsoft Power BI`), keep one object and list the other names in `merged`. Never add a skill that is not in the archive, and never forget one.
- `education`: one object per entry of `education` with a degree or a field of study, with `school` and `degree` copied **exactly** from the archive (`null` when there is no degree).
  - `degree_fr` and `degree_en`: one of them is the archive name, **unchanged**, and the other one is its translation. A French degree is unknown abroad: `degree_en` gives its closest English name, then its French name in brackets, "Professional Bachelor's Degree (Licence professionnelle)". Keep a level or a number as it is (« RNCP niveau 6 », "RNCP level 6"), and never write a level or an equivalence that the archive does not state.
  - `field_fr` and `field_en`: one of them is the `field` of this school in `education_fields` of the answers, **unchanged**, and the other one is its translation. Leave both out when the answer is `[INCOMPLETE]` or `[INVISIBLE]`.
- `misc_en`: the English version of each `text_fr` of `misc`, in the same order. When the items hold `text_en` instead (interface in English), write `misc_fr`, their French version. Leave both out when `misc` is `N/A`.

### Part 2: experiences

For **each** entry of `experiences`, add an object under its `id`, with the fields of "Experience texts" in the writing rules. An entry with no description (`description.value` is `null`) gets its title and its location, and no `bullets`: the user describes it.

While reading each entry, add to `found_skills` the tools its title or description names that are not archive skills, as in "Found skills" in the writing rules.

### Part 3: projects

For each entry of `projects` whose `description.value` is set, add an object under its `id`, with the fields of "Project texts" in the writing rules. Skip the others. Complete `found_skills` as in part 2: a tool already listed gets this project's identifier in its `found_in`. The stack uses only the skill names of part 1 and the names of `found_skills`, written as you named them there.

### Part 4: style portrait

If `user_data/work/style_sources.json` does not exist, or holds `"ready": false`, write no `style_portrait` and go on. Otherwise read it, then write `style_portrait` as in "Style portrait" in the writing rules. Read the posts and the letters of this file only: they are the only sources of the portrait.

### Shape of the file

```json
{
  "title_fr": "Data Analyst | SQL · Python · Power BI",
  "title_en": "Data Analyst | SQL · Python · Power BI",
  "strengths_fr": "...",
  "strengths_en": "...",
  "skills": [
    {"name": "Power BI", "name_fr": "Power BI", "name_en": "Power BI", "featured": true, "merged": ["Microsoft Power BI"]}
  ],
  "education": [
    {"school": "École Exemple", "degree": "Licence professionnelle", "degree_fr": "Licence professionnelle", "degree_en": "Professional Bachelor's Degree (Licence professionnelle)", "field_fr": "Statistiques", "field_en": "Statistics"}
  ],
  "found_skills": [
    {"name": "PySpark", "name_fr": "PySpark", "name_en": "PySpark", "found_in": ["exemple-sa-2024-03"]}
  ],
  "misc_en": ["Hiking"],
  "experiences": {
    "exemple-sa-2024-03": {
      "title_en": "Data Analyst",
      "location_fr": "Lyon, France",
      "location_en": "Lyon, France",
      "bullets": [{"fr": "...", "en": "..."}]
    }
  },
  "projects": {
    "suivi-des-ventes": {
      "name_fr": "Suivi des ventes",
      "name_en": "Sales Tracker",
      "stack": ["Python", "Power BI"],
      "summary_fr": "...",
      "summary_en": "..."
    }
  },
  "style_portrait": "..."
}
```

## Step 10: check the texts

Run `uv run check-texts`.

- Exit code 0: go on to step 11.
- Exit code 1 with `Textes à reprendre` or `Texts to fix`: fix **only** the texts listed, once each, in `user_data/work/ai_texts.json`, then run `uv run check-texts --final`. Never run `check-texts` without `--final` a second time. A short summary only grows with a fact of the description it does not use yet, in both languages, or stays as it is: never add filler or facts to reach a number (see "Never lengthen a summary with filler" in the writing rules). A portrait that copies a source: describe the habit instead of quoting the text. When you change a summary or a bullet point, change both languages: the French and English versions always contain the same facts.
- Exit code 1 with `Bloquant` or `Blocking`: fix the listed problems in `user_data/work/ai_texts.json` (an unknown identifier or a wrong type), then run `uv run check-texts --final`. If it is still blocked, show the message as it is, and stop.
- Any other error: show the message as it is, and stop.

Never change a text because of the list `Chiffres à vérifier à la relecture` (`Figures to check during the review`): these alerts are for the user only, and `check-texts` never asks you to fix them.

Keep, for step 12, the list of texts still to review shown by `check-texts --final`, and the list `Chiffres à vérifier à la relecture` shown by the last `check-texts` run.

## Step 11: write the profile files

Run `uv run write-profile`. Never add `--force`.

- Exit code 0: go on to step 12.
- Any error: show the message as it is, and stop.

## Step 12: review

Show, in the interface language:

1. the counts of `[INCOMPLETE]` and `[XX ?]` of each file, as written by `write-profile`;
2. the texts still to review listed by `check-texts --final`, if any;
3. the numbers to check listed under `Chiffres à vérifier à la relecture`, if any, with their identifiers: these numbers are not in the archive, or differ between French and English, so the user checks that each one is true;
4. the review steps: open `user_data/profil.md`, `user_data/experiences.md` and `user_data/projets.md`; check each text in French **and** in English; in `profil.md`, check that the style portrait of section 12 sounds like you, and correct it freely; replace each `[XX ?]` with the real figure, or rewrite the point without it; fill in the `[INCOMPLETE]`; then change `reviewed: false` to `reviewed: true` at the top of each file;
5. the useful figures, as explained below.

### The useful figures

A real figure makes a point stronger, and only the user knows it. Reread the `bullets` of `user_data/work/ai_texts.json`, and choose **5 points at most**, in the experiences that serve the target roles first: those where one figure would help a recruiter (a volume, a number of users, a time saved). Leave out the points that already hold a figure, and ask nothing when no point needs one.

Put this sentence above the list, as it is: « Un chiffre rendrait ces points plus forts. Ils sont déjà utilisables sur tes CV : si tu ne connais pas le chiffre, ne change rien. » or "A figure would make these points stronger. They can already be used on your CVs: if you do not know the figure, change nothing."

Write one line per point, with the company and the number of the point, counted from `b1` in the order of `bullets`: « Exemple SA, point `b3` : combien de fichiers contrôlés chaque semaine ? ». Then add: « Ajoute le chiffre dans `user_data/experiences.md`, en français et en anglais. » or "Add the figure in `user_data/experiences.md`, in French and in English."

- For a point that holds `[XX ?]`, ask for this figure first, and say that the point is on no CV without it.
- **Never propose a figure**, a range or an example of an answer: the user would keep it.
- Ask only about what the point says. « Combien d'heures gagnées ? » is allowed only when the point speaks of time saved.

End with this sentence, as it is: « Les textes ont été écrits par une IA : relis-les avant de t'en servir, tu restes responsable de ce que tu envoies. » or "The texts were written by an AI: check them before you use them, you remain responsible for what you send."

Then stop. Never open, change or summarize the three files yourself. If the user answers with figures, give each point again with its figure, in French and in English, ready to copy in `user_data/experiences.md`.
