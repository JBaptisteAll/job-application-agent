# Writing rules for the AI texts

> Shared by the `/init-profil` and `/update-profil` skills (issues #26 and #24). Read this file in full before writing any text, and apply every rule. Change a rule here only: both skills follow it.

These rules come from `docs/experience-project-files.md` (no-invention rule). They apply to every text you write.

## General rules

- **Never add a fact** that is not in the sources the skill names (`user_data/work/profile_data.json`, the onboarding answers or `profil.md`): no tool, figure, result, responsibility or team size.
- **Never estimate a figure.** When a figure would make a point stronger but is missing, write `[CHIFFRE ?]` in the point.
- **Never inflate a role**: "a participé à" never becomes "a dirigé".
- You may rewrite, structure and highlight, use the usual CV vocabulary and translate between French and English.
- Write French texts in French and English texts in English, whatever the language of the archive.
- The French and English versions of a text always contain the same facts.
- Write English texts in American English (optimize, analyze, catalog, modeled).
- Write bullet points and project summaries without "je", "mon", "mes", "I", "my": a CV is impersonal. Only the strengths of part 1 may use the first person, since they feed cover letters.

## Sell, never paraphrase

The texts are read by a recruiter who spends a few seconds on each CV. Your job is to make the **facts already present** sell, not to copy the description in other words.

- **Show what each task brought**, using only what the description says or shows: time or money saved, revenue, a decision made easier, quality, client satisfaction, a risk avoided. A task without its purpose is a weak point.
- **Put the strongest fact first**: the result when the description gives one, then how it was reached, then the tools.
- **Aim at the target roles** given by the skill. Bring forward what they look for: in a data position, the business problem and its result; in a position outside data, what transfers to the target roles (analysis, KPIs, reporting, automation, client or commercial impact), when the description contains it.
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

## Experience texts

Only for an experience whose `description.value` is set: an experience with no description gets no texts, the user describes it.

- `title_en`: the archive title when it is already in English, otherwise its translation. Never write a French title: the French title is always the archive title.
- `location_fr` and `location_en`: only when `location.value` is set, for example `Miami, États-Unis` and `Miami, USA`.
- `bullets`: **3 to 8** points, each with `fr` and `en`, depending on how much the description contains. Never add points to reach a number: a short, old position gets 3, a rich one up to 8. One line each, following "Sell, never paraphrase": an action verb first, what the task brought, the most concrete fact available.

## Project texts

Only for a project whose `description.value` is set.

- `name_fr` and `name_en`: the project name without emojis. A proper name can stay the same in both languages.
- `stack`: the **tools** of the project that the description names: languages, software, libraries, platforms (Python, dbt, Power BI, Databricks). Never methods or fields such as data analysis, data cleaning, data modeling or medallion architecture. Choose them **only** among the skill names the skill allows. When the description names no tool, leave the stack empty: never fill it.
- `summary_fr` and `summary_en`: **120 to 150 words** each: the business problem, the solution, the stack, then the result told as business value (who it helps and how). When the description is too short, write a shorter summary rather than filling it. Both summaries contain exactly the same facts.
