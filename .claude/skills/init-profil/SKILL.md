---
name: init-profil
description: Set up the user's profile from their LinkedIn export, then ask the onboarding questions. Run once, at the first use of the agent.
disable-model-invocation: true
argument-hint: "[path to the LinkedIn export .zip]"
allowed-tools: Bash(uv run init-profil *) Bash(uv run check-answers *) PowerShell(uv run init-profil *) PowerShell(uv run check-answers *) Read Edit(work/**)
---

# /init-profil: profile setup

You run the first part of the onboarding defined in `docs/onboarding.md` (issue #23). Python reads the archive and checks the answers. Your job is only to hold the conversation and to save the answers.

## Rules

- **Speak French only.** Every question and message is in French. English texts are tracked in #55.
- **Never invent, guess or improve an answer.** Save the user's words as given. If an answer is unclear, ask for clarification once; without a clear answer, save `passer`. Normalizing answers is the job of `uv run check-answers`, not yours.
- **Never suggest one choice over another.** When an answer matches none of the fixed choices, show all the choices again, without proposing the one you think the user meant.
- **One question per message.** Wait for the answer before the next question.
- **Read only what this skill names.** Never open the export `.zip` or any other archive file (`messages.csv`, `Connections.csv`…). Never send any data online.
- **Write only `work/onboarding_answers.json`.** Never create or change `profil.md`, `experiences.md` or `projets.md`: they are generated later (#26).
- **Never skip a step** and never run a command that this skill does not name.
- **Run each command exactly as written**, from the repository root, without `cd`, `&&` or any other command around it. The permission rules of this skill only match the exact command.
- **If a command is refused or cannot run, stop** and tell the user why. Never go on with a `work/` file left by an earlier run: it may come from another archive.

## Step 0: checks before starting

1. If `profil.md` exists at the root of the repository, onboarding has already been done. Say so in French: the user edits `profil.md` directly to change an answer. Stop.
2. If `work/onboarding_answers.json` exists, ask: « Des réponses d'un onboarding précédent existent déjà. Veux-tu recommencer (elles seront remplacées) ou t'arrêter ? ». Stop unless the user chooses to start again.

## Step 1: read the archive

Run `uv run init-profil "$ARGUMENTS"`, or `uv run init-profil` when no argument was given.

- Exit code 0: go on to step 2.
- The message starts with `Aucune archive trouvée`: ask the user for the path of the `.zip`, then run `uv run init-profil "<path>"`. Ask once only. If it fails again, show the message and stop.
- Any other error: show the message as it is, and stop.

## Step 2: prepare the questions

Read `work/profile_data.json`. Use only:

- `identity.location.value`: the city proposed for zone 1 (question 3);
- `identity.websites`: a URL that starts with `https://github.com/`, proposed for question 9;
- `education`: the school and degree of each entry, for question 10.

## Step 3: introduction

Say, in French and in a few lines: there are 12 short questions, about 5 minutes; `passer` skips a question; `ne pas afficher` hides a value from documents (LinkedIn, GitHub and field of study only); every answer can be changed later in `profil.md`.

## Step 4: the questions

Ask them in this order, with the exact wording below. Show the accepted answers when the format is fixed.

| # | Question | Key | Accepted answers |
| --- | --- | --- | --- |
| 1 | Quels postes vises-tu ? (3 au maximum, par ordre de priorité) | `target_roles` | 1 to 3 titles, comma-separated |
| 2 | Quels types de contrat ? | `contract_types` | One or more of `CDI`, `CDD`, `freelance`, `alternance`, `stage` |
| 3 | Où cherches-tu ? | `search_zones` | See below |
| 4 | Quel rythme de télétravail ? | `remote` | `sur site`, `hybride`, `full remote`, `indifférent` |
| 5 | Quelle est ta disponibilité ? | `availability` | `immédiate`, `préavis` |
| 6 | As-tu une ambition à long terme ? | `long_term_ambition` | Free text, or `aucun` |
| 7 | Y a-t-il des postes ou des entreprises que tu ne veux pas ? | `not_wanted` | Free text, or `aucun` |
| 8 | Quelle est l'adresse de ton profil LinkedIn ? | `linkedin_url` | URL starting with `https://www.linkedin.com/in/` |
| 9 | As-tu un profil GitHub ? | `github_url` | URL starting with `https://github.com/` |
| 10 | Quel est le domaine d'études de « {formation} » ? | `education_fields` | Free text, once per education entry |
| 11 | Sur quoi puis-je m'appuyer pour reprendre ton style d'écriture ? | `style_sources` | `posts`, `lettres`, `les deux`, `aucun` |
| 12 | As-tu des centres d'intérêt, des participations à des concours de code ou des contributions open source à mettre sur ton CV ? | `misc` | One item per line, or `aucun` |

### Question 3: search zones

1. If `identity.location.value` is set, propose it: « Ton profil LinkedIn indique « {ville} ». Zone 1 : {zone}, affichée « {ville} » sur ton CV ? (`oui` ou ta correction) ». Otherwise, ask question 3 as written.
2. Then ask: « Une autre zone ? (`non`, ou `zone → localisation`) ». Repeat until the user answers `non`, with 5 zones at most.
3. When the CV location is a place where the user does not live yet, suggest adding « (mobilité) ». The user decides.

### Question 9: GitHub

If a GitHub URL was found in step 2, propose it: « J'ai trouvé {url} dans ton profil LinkedIn. C'est bien ton profil GitHub ? (`oui` ou ta correction) ».

### Question 10: field of study

Ask once per entry of `education`, naming it as « {degree}, {school} » (or the school alone without a degree). Skip the question when there is no entry.

### Question 11: writing style

Explain the four answers in one line each: `posts` (your LinkedIn posts), `lettres` (2 or 3 former cover letters that you place in `cover_letters/`), `les deux`, `aucun` (a neutral professional style).

### Question 12: miscellaneous

For each item, propose one type among `open source`, `concours` and `centre d'intérêt`, and let the user confirm. Never add an item or a detail the user did not give.

## Step 5: save the answers

Write `work/onboarding_answers.json`, in UTF-8, with this shape. Write `passer` for a skipped question and `ne pas afficher` when the user chose it.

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
- Exit code 1 with `Réponses à redemander`: ask again **only** the questions listed, once each, with the expected format and the example given in the message. Update those answers in `work/onboarding_answers.json`, then run `uv run check-answers --final`. Never run `check-answers` without `--final` a second time.
- Any other error: show the message as it is, and stop.

## Step 7: summary

Read `work/onboarding_answers.json` again and show, in French:

1. a table of the answers, as saved by `check-answers`;
2. the fields to complete later (`[À COMPLÉTER]`), as listed by `check-answers`;
3. the next step: « La génération de `profil.md`, `experiences.md` et `projets.md` arrivera avec la prochaine étape du projet (#26). »
