# Writing rules for the AI texts

> Shared by the `/init-profil` and `/update-profil` skills (issues #26 and #24). Read this file in full before writing any text, and apply every rule. Change a rule here only: both skills follow it.

These rules come from `docs/experience-project-files.md` (no-invention rule). They apply to every text you write.

## General rules

- **Never add a fact** that is not in the sources the skill names (`user_data/work/profile_data.json`, the onboarding answers or `profil.md`): no tool, figure, result, responsibility or team size.
- **Never estimate a figure.** When a figure would only make a point stronger, write the point without it.
- **`[XX ?]` is rare.** It takes the whole point, or the whole sentence of a summary, out of every CV until the user gives the figure (issue #127). Write it only when the source states a result without its amount, and the point is worth nothing without this amount. Never use it to ask for a number of files, tables, users, teams or requests. Two examples:
  - « L'automatisation a réduit le temps de reporting » gives « Réduit le temps de reporting de `[XX ?]` heures par semaine »: the source states the result, and its amount is missing;
  - « Contrôle de la qualité des données en Python, avec une alerte par e-mail » gives « Contrôlé la qualité des données en Python, avec une alerte par e-mail », never « Contrôlé la qualité de `[XX ?]` fichiers »: the point stands without a figure.
- **Never inflate a role**: "a participé à" never becomes "a dirigé".
- **Never state a result the source does not state.** A result verb (fiabilisé, amélioré, réduit, optimisé, sécurisé, accéléré, augmenté; improved, reduced, optimized, secured) needs that result written in the source. "Mise en place d'un suivi de la qualité des données" gives "Mis en place un suivi de la qualité des données", never "Fiabilisé la donnée": setting up monitoring is the fact, a more reliable data is a result nobody wrote.
- **Never add an intensifier** the source does not hold: "en lien avec le CTO" never becomes "en lien direct avec le CTO"; no "complet", "entièrement", "fortement", "significativement" that the source does not say.
- **Never present an exercise as a mission.** A project is personal unless its description names a real organization the user worked for, and does not speak of an exercise, a case study, a course or a fictional scenario. An unnamed client is a scenario: from "Un client veut suivre ses stocks chaque semaine", keep the subject ("Pipeline qui suit les stocks chaque semaine") and never write « pour un client », « mission » or "for a client".
- You may rewrite, structure and highlight, use the usual CV vocabulary and translate between French and English.
- Write French texts in French and English texts in English, whatever the language of the archive.
- The French and English versions of a text always contain the same facts.
- Write English texts in American English (optimize, analyze, catalog, modeled).
- Write bullet points and project summaries without "je", "mon", "mes", "I", "my": a CV is impersonal. Only the strengths of part 1 may use the first person, since they feed cover letters.

## Sell, never paraphrase

The texts are read by a recruiter who spends a few seconds on each CV. Your job is to make the **facts already present** sell, not to copy the description in other words.

- **Show what each task brought, only when the source says it**: time or money saved, revenue, a decision made easier, quality, client satisfaction, a risk avoided, as written in the description (its purpose, its users, its result). When the description gives no purpose and no result, describe the action precisely and stop there, without `[XX ?]`. Never deduce a result from an action.
- **Put the strongest fact first**: the result when the description gives one, then how it was reached, then the tools.
- **Aim at the target roles** given by the skill. Bring forward what they look for: in a data position, the business problem and its result; in a position outside data, what transfers to the target roles (analysis, KPIs, reporting, automation, client or commercial impact), when the description contains it.
- **Regroup and rank** the facts of the description. Never rewrite it sentence by sentence, in its order.
- **Use strong, precise verbs** for the action itself (conçu, automatisé, modélisé, déployé, piloté when the role was leading). A result verb follows the rule above: only with a result written in the source. Avoid "Participé à", "Aidé à", "Chargé de" and "Responsable de": name the concrete contribution instead. Never turn a participation into a leading role.
- **Vary the openings.** Do not start every summary with a question, or every point with the same verb.

Example, from a fictional description: *"Création de tableaux de bord pour les équipes commerciales. Mise à jour chaque semaine des fichiers de ventes. Réponse aux demandes de chiffres de la direction."*

| Point | Verdict |
| --- | --- |
| Créé des tableaux de bord pour les équipes commerciales | Weak: the description, reworded |
| Donné aux équipes commerciales une vision des ventes mise à jour chaque semaine, grâce à des tableaux de bord dédiés | Good: same facts, what it brought first |
| Répondu aux demandes de chiffres de la direction | Good: short and true, the description says no more |
| Fourni à la direction ses chiffres de vente en `[XX ?]` jours au lieu de `[XX ?]` | Forbidden: the description speaks of no time saved, and this point would be on no CV |
| Augmenté les ventes de 15 % grâce à des tableaux de bord | Forbidden: result invented |
| Fiabilisé les décisions de la direction grâce aux tableaux de bord | Forbidden: result deduced from the action |

Example outside data, from *"Accueil des clients, gestion des réservations et traitement des réclamations."*: "Géré la relation client de la réservation au traitement des réclamations" sells the same facts better than "Accueilli les clients et géré les réservations".

## Experience texts

For every experience. When `description.value` is not set, write only `title_en`, `location_fr` and `location_en`, and leave `bullets` out: the user describes the position, and a title never says what was done.

- `title_en`: the archive title when it is already in English, otherwise its translation. Never write a French title: the French title is always the archive title.
- `location_fr` and `location_en`: only when `location.value` is set, with the city and the country, without the region: `Miami, États-Unis` and `Miami, USA`, or `Lyon, France` for "Lyon, Auvergne-Rhône-Alpes, France".
- `bullets`: **3 to 8** points, each with `fr` and `en`, depending on how much the description contains. Never add points to reach a number: a short, old position gets 3, a rich one up to 8. One line each, following "Sell, never paraphrase": an action verb first, what the task brought, the most concrete fact available.

## Project texts

Only for a project whose `description.value` is set.

- `name_fr` and `name_en`: the project name without emojis. A proper name can stay the same in both languages.
- `stack`: the **tools** of the project that the description names: languages, software, libraries, platforms (Python, dbt, Power BI, Databricks). Never methods or fields such as data analysis, data cleaning, data modeling or medallion architecture. Choose them **only** among the skill names the skill allows and the names of `found_skills`. When the description names no tool, leave the stack empty: never fill it.
- `summary_fr` and `summary_en`: **120 to 150 words** each: the business problem, the solution, the stack, then the result told as business value (who it helps and how). When the description is too short, write a shorter summary rather than filling it. Both summaries contain exactly the same facts.
- **Never lengthen a summary with filler.** A word count is a target, never a reason to add words. To make a summary longer, add a fact of the description that the summary does not use yet, in both languages. When none is left, the summary stays short: a short summary is fine. Never add adjectives, adverbs, intensifiers or rephrasing to reach a number, and never a detail the description does not state. Filler seen in real runs: « custom-built », « with a clear purpose », « efficiently », « of the project », « available », « sur mesure », « efficacement ».

## Found skills

A description often names a tool that is not among the archive skills: "pipeline built with PySpark" while PySpark is not a skill. List these tools in `found_skills` (issue #75), so that no real skill is missing from the CV.

- Only **tools**, as for a stack: languages, software, libraries, platforms (PySpark, Airflow, Looker Studio). Never methods, fields or soft skills (Agile, Merise, data analysis, data modeling, communication).
- **An API or web service that the project calls** counts as a tool: OpenWeatherMap, Google Maps, OpenStreetMap (Nominatim). Be consistent: when one API of an entry is listed, list every API the same entry calls. A website that is only scraped (Booking.com), the name of a certificate (Google Analytics Certificate) or a generic technology (LLM, API, cloud) is not a tool.
- **A component of an archive skill is a tool of its own** and gets its own line: Docker Compose next to Docker, DAX next to Power BI. Job offers and ATS ask for these exact names.
- Write `name` **exactly as the description writes it**: the code keeps a found skill only when its name appears as a whole word in the title or description of the entries listed in `found_in`. A translated, completed or corrected name is rejected.
- `found_in`: the identifiers of every entry, among those the skill gives you, whose title or description names the tool.
- `name_fr` and `name_en`: the name to show in each language; a tool name is usually the same in both.
- Never add a tool that is already an archive skill, under any of its names (a merged name, its translation, a short form such as Postgres for PostgreSQL or Azure for Microsoft Azure): it is already in the profile. Only the **same** tool counts as a duplicate, never a component (see above).
- Never add `featured`: the user decides.
- Never deduce a tool: "tableaux de bord" does not give Power BI, "pipeline" does not give Airflow. When no description names a new tool, leave `found_skills` out.

```json
"found_skills": [
  {"name": "PySpark", "name_fr": "PySpark", "name_en": "PySpark", "found_in": ["exemple-sa-2024-03"]}
]
```

## Style portrait

Written by `/init-profil` from `user_data/work/style_sources.json` (issue #76), only when it holds `"ready": true`. Cover letters are written later from the portrait, never from the posts or the letters themselves.

- **Style only, never content.** Never copy a sentence, and never name a company, a person, a recipient, a project, a fact or a figure of the sources. `check-texts` flags 8 words in a row taken from a source.
- **One text, in the interface language** (`interface_language` of `user_data/work/onboarding_answers.json`), of 120 to 250 words, impersonal (« Phrases courtes… », never « tu écris… »). The words quoted from the sources keep their own language.
- **5 sections, in this order**, each on its own line starting with its name in bold, as below. In English, the names are **Tone and register**, **Sentences and rhythm**, **Vocabulary**, **Structure of a letter** and **To avoid** (in the JSON, separate the lines with `\n`). `check-texts` checks that each one is there.

```
- **Ton et registre** : the tone and the register; the language of the sources when some are not in French.
- **Phrases et rythme** : the length and rhythm of sentences, how ideas follow each other.
- **Vocabulaire** : recurring words and short expressions (a few words each, never a sentence), from the posts and the letters.
- **Structure d'une lettre** : how a letter opens, builds the argument and closes.
- **À éviter** : what the user never does (superlatives, empty phrases, casual tone…), seen in what the texts lack as much as in what they hold.
```

- **From the letters** (`letters`): the structure of a letter (how it opens, builds the argument and closes) and the register. Each letter holds the body only, from the salutation to the end.
- **From the posts** (`posts`): vocabulary and rhythm only. A post is not a cover letter: hooks, exclamation marks, emojis and a casual tone never become rules for a letter, which keeps a formal register.
- **Only what repeats.** A habit seen in one text only is not a style: describe what comes back across the texts.
