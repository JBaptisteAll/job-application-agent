---
name: init-profil
description: Set up the user's profile from their LinkedIn export, ask the onboarding questions, then write profil.md, experiences.md and projets.md. Run once, at the first use of the agent.
disable-model-invocation: true
argument-hint: "[path to the LinkedIn export .zip]"
allowed-tools: Bash(uv run init-profil *) Bash(uv run check-answers *) Bash(uv run check-texts *) Bash(uv run write-profile *) PowerShell(uv run init-profil *) PowerShell(uv run check-answers *) PowerShell(uv run check-texts *) PowerShell(uv run write-profile *) Read Edit(user_data/work/**)
---

# /init-profil: profile setup

You run the onboarding defined in `docs/onboarding.md` (issues #23 and #26). Python reads the archive, checks the answers and the texts, and writes the three profile files. Your job is to hold the conversation, to save the answers, and to write the texts that need an AI (titles, strengths, skill names, bullet points, project summaries, translations).

## Rules

- **Speak French only.** Every question and message is in French. English texts are tracked in #55.
- **Never invent, guess or improve an answer.** Save the user's words as given. If an answer is unclear, ask for clarification once; without a clear answer, save `passer`. Normalizing answers is the job of `uv run check-answers`, not yours.
- **Never suggest one choice over another.** When an answer matches none of the fixed choices, show all the choices again, without proposing the one you think the user meant.
- **One question per message.** Wait for the answer before the next question.
- **Read only what this skill names.** Never open the export `.zip` or any other archive file (`messages.csv`, `Connections.csv`…). Never send any data online.
- **Write only `user_data/work/onboarding_answers.json` and `user_data/work/ai_texts.json`.** Never create or change `profil.md`, `experiences.md` or `projets.md`: only `uv run write-profile` writes them.
- **Never skip a step** and never run a command that this skill does not name.
- **Run each command exactly as written**, from the repository root, without `cd`, `&&` or any other command around it. The permission rules of this skill only match the exact command.
- **If a command is refused or cannot run, stop** and tell the user why. Never go on with a `user_data/work/` file left by an earlier run: it may come from another archive.

## Step 0: checks before starting

1. If `user_data/profil.md` exists, onboarding has already been done. Say so in French: the user edits `user_data/profil.md` directly to change an answer. Stop.
2. If `user_data/work/onboarding_answers.json` exists, ask: « Des réponses d'un onboarding précédent existent déjà. Veux-tu recommencer (elles seront remplacées) ou t'arrêter ? ». Stop unless the user chooses to start again.

## Step 1: read the archive

Run `uv run init-profil "$ARGUMENTS"`, or `uv run init-profil` when no argument was given.

- Exit code 0: go on to step 2.
- The message starts with `Aucune archive trouvée`: ask the user to drop the `.zip` in `user_data/linkedin_export/` and to answer `ok`, or to give its path. Then run `uv run init-profil`, or `uv run init-profil "<path>"`. Ask once only. If it fails again, show the message and stop.
- Any other error: show the message as it is, and stop.

## Step 2: read the questions

Read `user_data/work/questions.json`, written by `init-profil` (issue #73). It holds `intro` and the list `questions`, in order. Each question has a `key` (the field of `user_data/work/onboarding_answers.json`) and a `text`, the exact message to show. Python wrote these texts from the archive: never read `user_data/work/profile_data.json` to prepare a question.

## Step 3: introduction

Show `intro` as it is.

## Step 4: the questions

Show the `text` of each question as it is, in the order of the file, one question per message. Never reword, shorten, complete or translate a text, and never add or remove a line: the same archive must always give the same messages. A question absent from the file is not asked (question 10 without any education entry).

Rules by `key`:

- `search_zones`:
  - When `proposed` is set and the user answers `oui`, zone 1 is `proposed.zone`, shown as `proposed.cv_location` on the CV. Any other answer is the user's correction: save it as given.
  - Then show `follow_up` as it is. Repeat it until the user answers `non`, with 5 zones at most.
  - When a CV location is a place where the user does not live yet, suggest adding « (mobilité) ». The user decides.
- `github_url`: when `proposed` is set and the user answers `oui`, save the `proposed` URL. Any other answer is saved as given.
- `education_fields`: one message per entry. Save the answer with the `school` of that entry: `{"school": "<school>", "field": "<answer>"}`.
- `misc`: for each item, propose one type among `open source`, `concours` and `centre d'intérêt`, and let the user confirm. Never add an item or a detail the user did not give.

## Step 5: save the answers

Write `user_data/work/onboarding_answers.json`, in UTF-8, with this shape. Write `passer` for a skipped question and `ne pas afficher` when the user chose it.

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

- Exit code 0: go on to step 7.
- Exit code 1 with `Réponses à redemander`: ask again **only** the questions listed, once each, with the expected format and the example given in the message. Update those answers in `user_data/work/onboarding_answers.json`, then run `uv run check-answers --final`. Never run `check-answers` without `--final` a second time.
- Any other error: show the message as it is, and stop.

## Step 7: summary

Read `user_data/work/onboarding_answers.json` again and show, in French:

1. a table of the answers, as saved by `check-answers`;
2. the fields to complete later (`[À COMPLÉTER]`), as listed by `check-answers`;
3. the next step, in one line: « J'écris maintenant les textes de ton profil (titres, points forts, expériences et projets). Cela peut prendre quelques minutes. »

Then go on to step 8, without waiting for an answer.

## Step 8: write the texts

Read `user_data/work/profile_data.json` and `user_data/work/onboarding_answers.json` again. Write `user_data/work/ai_texts.json`, in UTF-8, in three parts and in this order, reading for each part only the entries it needs:

1. the texts of `profil.md` and the skills;
2. the experiences;
3. the projects.

### Writing rules

These rules come from `docs/experience-project-files.md` (no-invention rule). They apply to every text you write.

- **Never add a fact** that is neither in `user_data/work/profile_data.json` nor in an answer: no tool, figure, result, responsibility or team size.
- **Never estimate a figure.** When a figure would make a point stronger but is missing, write `[CHIFFRE ?]` in the point.
- **Never inflate a role**: "a participé à" never becomes "a dirigé".
- You may rewrite, structure and highlight, use the usual CV vocabulary and translate between French and English.
- Write French texts in French and English texts in English, whatever the language of the archive.
- The French and English versions of a text always contain the same facts.
- Write English texts in American English (optimize, analyze, catalog, modeled).
- Write bullet points and project summaries without "je", "mon", "mes", "I", "my": a CV is impersonal. Only the strengths of part 1 may use the first person, since they feed cover letters.

### Sell, never paraphrase

The texts are read by a recruiter who spends a few seconds on each CV. Your job is to make the **facts already present** sell, not to copy the description in other words.

- **Show what each task brought**, using only what the description says or shows: time or money saved, revenue, a decision made easier, quality, client satisfaction, a risk avoided. A task without its purpose is a weak point.
- **Put the strongest fact first**: the result when the description gives one, then how it was reached, then the tools.
- **Aim at the target roles** of `target_roles`. Bring forward what they look for: in a data position, the business problem and its result; in a position outside data, what transfers to the target roles (analysis, KPIs, reporting, automation, client or commercial impact), when the description contains it.
- **Regroup and rank** the facts of the description. Never rewrite it sentence by sentence, in its order.
- **Use strong, precise verbs** (conçu, automatisé, réduit, fiabilisé, piloté when the role was leading). Avoid "Participé à", "Aidé à", "Chargé de" and "Responsable de": name the concrete contribution instead. Never turn a participation into a leading role.
- **Vary the openings.** Do not start every summary with a question, or every point with the same verb.

Example, from a fictional description: *"Création de tableaux de bord pour les équipes commerciales. Mise à jour chaque semaine des fichiers de ventes. Réponse aux demandes de chiffres de la direction."*

| Point | Verdict |
| --- | --- |
| Créé des tableaux de bord pour les équipes commerciales | Weak: the description, reworded |
| Donné aux équipes commerciales une vision des ventes mise à jour chaque semaine, grâce à des tableaux de bord dédiés | Good: same facts, what it brought first |
| Fourni à la direction les chiffres de vente nécessaires à ses décisions, en `[CHIFFRE ?]` jours au lieu de `[CHIFFRE ?]` | Good: the impact is asked, not invented |
| Augmenté les ventes de 15 % grâce à des tableaux de bord | Forbidden: result invented |

Example outside data, from *"Accueil des clients, gestion des réservations et traitement des réclamations."*: "Géré la relation client de la réservation au traitement des réclamations" sells the same facts better than "Accueilli les clients et géré les réservations".

### Part 1: profile texts and skills

- `title_fr`: the CV title, condensed from `identity.headline.value` and the target roles, for example `Data Analyst | SQL · Python · Power BI`. `title_en`: its English version.
- `strengths_fr`: 2 or 3 sentences on what makes the profile stand out for the target roles, taken from `summary.value` and the experiences: the business value the user brings, backed by one or two facts. `strengths_en`: its English version.
- `skills`: one object per skill of `skills`, with `name` copied **exactly** from the archive, `name_fr` and `name_en` (the archive mixes French and English names: write the missing version), and `featured`: `true` for the skills that matter most for the target roles, `false` otherwise. When two archive names are near-duplicates (`Power BI` and `Microsoft Power BI`), keep one object and list the other names in `merged`. Never add a skill that is not in the archive, and never forget one.
- `misc_en`: the English version of each `text_fr` of `misc`, in the same order. Leave it out when `misc` is `aucun`.

Do not write `style_portrait`: it comes later (#76).

### Part 2: experiences

For each entry of `experiences` whose `description.value` is set, add an object under its `id`. Skip the entries with no description: the user describes them.

- `title_en`: the archive title when it is already in English, otherwise its translation. Never write a French title: the French title is always the archive title.
- `location_fr` and `location_en`: only when `location.value` is set, for example `Miami, États-Unis` and `Miami, USA`.
- `bullets`: **3 to 8** points, each with `fr` and `en`, depending on how much the description contains. Never add points to reach a number: a short, old position gets 3, a rich one up to 8. One line each, following "Sell, never paraphrase": an action verb first, what the task brought, the most concrete fact available.

### Part 3: projects

For each entry of `projects` whose `description.value` is set, add an object under its `id`. Skip the others.

- `name_fr` and `name_en`: the project name without emojis. A proper name can stay the same in both languages.
- `stack`: the **tools** of the project that the description names: languages, software, libraries, platforms (Python, dbt, Power BI, Databricks). Never methods or fields such as data analysis, data cleaning, data modeling or medallion architecture. Choose them **only** among the skill names of part 1, written as you named them there. When the description names no tool, leave the stack empty: never fill it.
- `summary_fr` and `summary_en`: **120 to 150 words** each: the business problem, the solution, the stack, then the result told as business value (who it helps and how). When the description is too short, write a shorter summary rather than filling it. Both summaries contain exactly the same facts.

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
  }
}
```

## Step 9: check the texts

Run `uv run check-texts`.

- Exit code 0: go on to step 10.
- Exit code 1 with `Textes à reprendre`: fix **only** the texts listed, once each, in `user_data/work/ai_texts.json`, then run `uv run check-texts --final`. Never run `check-texts` without `--final` a second time. A summary that stays short because the description is short is fine: never add facts to reach a number. When you change a summary or a bullet point, change both languages: the French and English versions always contain the same facts.
- Exit code 1 with `Bloquant`: fix the listed problems in `user_data/work/ai_texts.json` (an unknown identifier or a wrong type), then run `uv run check-texts --final`. If it is still blocked, show the message as it is, and stop.
- Any other error: show the message as it is, and stop.

Never change a text because of the list `Chiffres à vérifier à la relecture`: these alerts are for the user only, and `check-texts` never asks you to fix them.

Keep, for step 11, the list of texts still to review shown by `check-texts --final`, and the list `Chiffres à vérifier à la relecture` shown by the last `check-texts` run.

## Step 10: write the profile files

Run `uv run write-profile`. Never add `--force`.

- Exit code 0: go on to step 11.
- Any error: show the message as it is, and stop.

## Step 11: review

Show, in French:

1. the counts of `[À COMPLÉTER]` and `[CHIFFRE ?]` of each file, as written by `write-profile`;
2. the texts still to review listed by `check-texts --final`, if any;
3. the numbers to check listed under `Chiffres à vérifier à la relecture`, if any, with their identifiers: these numbers are not in the archive, or differ between French and English, so the user checks that each one is true;
4. the review steps: open `user_data/profil.md`, `user_data/experiences.md` and `user_data/projets.md`; check each text in French **and** in English; replace each `[CHIFFRE ?]` with the real figure, or rewrite the point without it; fill in the `[À COMPLÉTER]`; then change `reviewed: false` to `reviewed: true` at the top of each file.

End with this sentence, as it is: « Les textes ont été écrits par une IA : relis-les avant de t'en servir, tu restes responsable de ce que tu envoies. »

Then stop. Never open, change or summarize the three files yourself.
