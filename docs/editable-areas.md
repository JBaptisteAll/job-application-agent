# Editable areas of the CV and cover letter

> Status: phase 1 specification, updated in phase 2. Related issues: #17 (this document), #14 (`profil.md` structure), #16 (onboarding), #18 (CV template), #19 (cover letter template), #57 (experience and project files), #62 (cover letter rules).

This document defines what the agent may change in the CV and the cover letter for each job offer, and what always stays untouched. It is the main safeguard against invented content: almost every rule below can be checked automatically.

## Principles

1. **Fixed templates.** The CV and the cover letter are built from fixed templates. The agent never changes the layout, the fonts or the order of the sections.
2. **Three levels of freedom.** Every area is either copied, selected or written (see [Levels](#levels)).
3. **No invention.** The no-invention rule of [`experience-project-files.md`](experience-project-files.md) applies to every written area of both documents: each tool, figure or result must come from `profil.md`, `experiences.md` or `projets.md`.
4. **Files are corrected, never documents.** A wrong value is corrected in the source files, as defined in [`profil-structure.md`](profil-structure.md). The agent never fixes a fact directly in a generated document.
5. **Consistent documents.** The CV and the cover letter of an application always show the same title and the same location. The letter shows a subset of the CV's contact details: name, phone and email.
6. **A human always decides.** The agent never blocks on a judgment call. It flags it in the generation summary, and the user decides (see [Generation summary](#generation-summary)).

## Levels

| Level | What the agent does | How it is checked |
| --- | --- | --- |
| Copied | Copies the value from the source files, unchanged | The text in the document is identical to the source |
| Selected | Chooses and orders existing items, without writing anything | Every item in the document has an identifier or a value that exists in the source files |
| Written | Writes a text, within the rules of its area | Every skill and every figure in the text exists in the source files; a result is checked in the second reading |

## CV

### Copied areas

| Area | Source | Rule |
| --- | --- | --- |
| Name and contact details | `profil.md`, section 1 | Phone, email, city, LinkedIn, GitHub and portfolio, on a single line. Links are shown as short clickable labels (`LinkedIn`, `GitHub`, `Portfolio`), not as full addresses. A hidden value is not shown, with its separator. |
| Company, job title, location and dates of each experience | `experiences.md` | Copied in the language of the offer |
| Education | `profil.md` | Copied unchanged |
| Languages | `profil.md`, section 9 | First line of the "Langues & divers" section |
| "References available on request" | `profil.md`, section 11 | Shown only if the value is `oui`, as defined in `profil-structure.md` |
| Layout | CV template | Never changed |

### Selected areas

| Area | Source | Rule |
| --- | --- | --- |
| Displayed location | Search zones from the onboarding (#16) | The zone that matches the offer. If the offer matches no zone, the agent uses the first zone and flags the offer as out of scope. |
| Skills | `profil.md`, section 6 | The agent filters and reorders the skills, starting with those named in the offer, then groups them into 3 to 5 lines of tools (for example Langages, Cloud, Visualisation). It never adds a skill and never renames one. See [Skill lines](#skill-lines). |
| Certifications | `profil.md`, section 7 | Optional: none is shown without a reason. See [Certifications](#certifications). |
| Experience bullet points | `experiences.md` | 1 to 3 points per position, chosen by identifier: 2 or 3 for relevant positions, 1 for old positions or positions unrelated to the offer. Experiences stay in reverse chronological order. |
| Projects | `projets.md` | The agent chooses and orders the projects that best match the offer. The stack stays on the line of the name: when it is too long, Python keeps the tools asked by the offer first. At least two projects are shown when two or more exist. |
| Miscellaneous lines | `profil.md`, sections 10 and 13 | Up to two lines below the languages, chosen among volunteering, open source contributions, coding competitions and interests (see [Page fit](#page-fit)). |
| Hidden items | `experiences.md`, `projets.md` | An experience or a project with `Afficher: non` never appears. |
| Old experiences | `experiences.md` | May be removed when the CV is too long (see [Removing an old experience](#removing-an-old-experience)). |

### Skill lines

- One line holds tools of **one kind** (languages, databases, orchestration, visualization...), under a name that says exactly what it holds. No category is added to reach a number of lines, and two kinds are never merged to save one. Five lines of tools at most; the line of practices comes on top.
- A library is shown with its language, in parentheses: "Python (pandas, Polars)". The AI names the link, and Python writes the parentheses and checks each name. A tool with a place of its own (dbt, Airflow, Streamlit) keeps its line.
- When the offer gives several tools as a choice ("AWS/GCP/Azure"), the CV shows only those that an experience or a project proves: the user must be able to defend each one in an interview. When none is proven, it shows one only, the first of the offer that the profile holds. A skill asked alone may be shown without a proof. The AI applies this rule and the second reading checks it.
- General notions (Data Modeling, Data Quality, Data Pipelines, Artificial Intelligence...) are never in a line of tools. Those that the offer asks for share one last line, "Pratiques" or "Practices". Without any, there is no such line.
- Python writes the line of practices and checks that the offer asks for each notion. The second reading checks that tools and notions are not mixed: code cannot tell them apart without a list that would never be complete.

### Certifications

- Shown only when the offer names the tool or platform that the certification covers. The AI names this tool, and Python checks that the offer asks for it.
- Only recognized certifications: issued by the publisher of the tool about its own tool, or by its official certification body. A certificate of completion of an online course (Coursera, Udemy, Google Data Analytics...) is never shown. The AI applies this rule and the second reading checks it, because the profile does not always say where a certificate comes from.
- One line at most, at the end of the education section, with the issuer: "Certifications : PL-300 (Microsoft)". The issuer is left out when the name already holds it, or when the profile does not give it.
- Never removed to fit on one page.

### Written areas

| Area | Source | Rule |
| --- | --- | --- |
| CV title | Job offer | The exact title of the offer, word for word, so that ATS filters match it. Only its gender marks (`(H/F)`, `F/H/X`, `(m/w/d)`) are removed, by code. If the title contains a seniority level (Senior, Lead, Confirmé…) or matches no target role in `profil.md`, the agent flags it. |
| Profile paragraph | `profil.md`, `experiences.md`, `projets.md` | At most 5 lines in the template. Uses the keywords of the offer and highlights the most relevant experience and skills. Facts only from the source files. |
| Project synthesis | `projets.md` | Never presents the scenario of an exercise as a real client or mission: a project is personal unless its text names a real organization the user worked for. 2 to 4 lines written from the 120 to 150 word summary: 2 or 3 lines by default, up to 4 when space remains (see [Page fit](#page-fit)). |
| Experience bullet points | `experiences.md` | Small adjustments only (see below). |

### Small adjustments

The agent may adjust a selected bullet point to match the offer, within these limits.

**Allowed:**

- Replace a word with the term used in the offer, when the meaning is identical. For example, "tableaux de bord" becomes "dashboards".
- Move a keyword to the start of the point.
- Shorten a point to save space.

**Forbidden:**

- Add a tool, a figure or a result.
- Change a figure.
- Make a verb stronger. For example, "participated in" never becomes "led".
- Merge two points into a new claim.

**Check:** every figure, and every skill of the profile or of the offer, in an adjusted point is present in the original point. Any other name is shown to the user (see [Names](#names)).

### Page fit

The CV always fits on one page. The agent fills the page in this order of priority:

1. Relevant experiences with 2 or 3 bullet points each.
2. At least two projects, when two or more exist.
3. Old or unrelated experiences, with 1 bullet point each. A position with no point in the profile, in the language of the offer, is shown on a single line, and the user is told to complete it.
4. If space remains: longer project syntheses (up to 4 lines, starting with the most relevant project), then more projects.
5. If space remains: up to two miscellaneous lines in "Langues & divers". Lines related to the offer come first (open source, coding competitions, data volunteering), then the others, such as interests.

#### When the CV is too long

Python counts the pages with LibreOffice and shortens the CV itself, without any AI call. It always removes content in this order, and stops as soon as the CV fits on one page:

1. the miscellaneous lines, the last one first;
2. the projects beyond two, the last chosen first;
3. the points of the positions unrelated to the offer beyond one each, from the oldest one;
4. the positions that ended more than 10 years ago, from the oldest one (see below);
5. the points of the related positions beyond two each;
6. the points of the related positions beyond one each, except for the two most recent ones;
7. the lines of tools beyond four skill lines, the last one first. The line of practices stays.

Each position shown keeps at least one point.

When something was removed, Python lists the points that take a second line. The AI shortens them once, without changing a fact, and Python fits the page again: each line won keeps more content.

When this is not enough, the AI shortens the longest texts once, to a length given by Python.

A position is related when the analysis counted it in the experience asked, or as a business asset. When the offer names no field, the most recent position counts as related. Everything removed is listed in the generation summary. If no version fits, the full CV is kept and the user is told.

Without LibreOffice, nothing is removed: the user is asked to check the length in Word.

### Removing an old experience

When space is missing, an old experience can be removed. To keep this choice predictable:

- Only an experience that **ended more than 10 years ago** can be removed. One without an end date stays.
- Python starts with the oldest one and stops at the first that must stay, so the timeline never has a gap in the middle.
- An experience related to the offer, or whose company is named in the cover letter, is never removed, nor is the only one.
- Each removal is listed in the generation summary, so the user can restore the experience.

## Cover letter

The cover letter uses the layout of a classic French letter, not the CV header. It shows no links, since the CV is attached.

### Layout

1. **Sender block**, at the top left: name in bold, then city, phone and email, one per line.
2. **Recipient block**, on the right: company in bold, then the recruiter name or "Service recrutement", then the city of the job.
3. **Place and date**, on the right.
4. **Subject line**.
5. **Salutation**, body, conclusion, closing formula and name.

### Copied areas

| Area | Source | Rule |
| --- | --- | --- |
| Sender block | `profil.md`, section 1 | Name, phone and email, with the same rules as the CV. A hidden value is not shown, and its line is removed. No postal address and no links. |
| Salutation | Cover letter template | "Madame, Monsieur," or "Dear Hiring Manager,". Kept even when the recruiter's name is known, so the agent never guesses a gender from a first name. |
| Conclusion | Cover letter template | One fixed sentence: "Je serais disponible pour un échange à votre convenance." or "I would be glad to discuss this at your convenience." The agent never writes its own conclusion. |
| Closing formula and name | Cover letter template | "Je vous prie d'agréer, Madame, Monsieur, l'expression de mes salutations distinguées." or "Kind regards,", followed by the name. The agent never writes its own closing formula. |
| Layout | Cover letter template | Never changed |

### Selected areas

| Area | Source | Rule |
| --- | --- | --- |
| Language | Job offer | French or English template, in the language of the offer |
| City in the sender block | Displayed location of the CV | Always the same as the CV |
| Place in the date line | Displayed location of the CV | "Lyon, le 22 novembre 2026" or "Lyon, 22 November 2026". If the displayed location is a country only, the date line shows the date alone. |

### Written areas

| Area | Source | Rule |
| --- | --- | --- |
| Company | Job offer | The company name, as written in the offer |
| Recruiter | Job offer | The recruiter's name, only if the offer gives it. Otherwise "Service recrutement" or "Recruitment team". |
| City of the job | Job offer | The city of the job. Left out if the offer gives none. |
| Date | System date | The date of the day |
| Subject line | CV title | "Candidature au poste de [title]" or "Application for the position of [title]", with exactly the same title as the CV |
| Body | Source files, job offer, style portrait (#16), rules of the user (#62) | At most 3 paragraphs. See [Writing rules](#writing-rules). A skill that the user does not have is never mentioned: it is listed in the [generation summary](#generation-summary). |

### Facts used in the cover letter

The cover letter is written after the CV. It cites only experiences and projects shown on the CV, but it may use all their content in the source files. This way, the letter adds something to the CV without repeating it, and everything it cites can be found on the CV.

| What the letter cites | Allowed | Reason |
| --- | --- | --- |
| A bullet point selected for the CV | Yes | The letter develops it |
| A bullet point not selected for the CV, for an experience shown on the CV | Yes | The recruiter finds the experience on the CV, and the letter adds a detail |
| Details from the full summary of a project shown on the CV | Yes | The CV synthesis has no room for them |
| A project not shown on the CV | No | If a project is strong enough for the letter, it belongs on the CV |
| An experience removed or hidden from the CV | No | If an experience is relevant enough for the letter, it belongs on the CV |

Recommendations are never mentioned in the cover letter, as defined in `profil-structure.md`.

### Writing rules

These rules apply to every user. They are universal formatting and quality rules.

- At most 3 body paragraphs.
- The letter fits on one page after PDF export.
- Every statement about the company comes from the offer or from the user, never from the memory of the AI.
- At least one concrete fact per paragraph, such as a figure, a tool or a precise context, taken from the source files.
- At least one direct reference to the offer: the company, its sector or its technical stack.
- The keywords of the offer are reused.
- No bullet points in the body.
- No parentheses.
- No ellipsis, except in a quotation.

These rules apply to every written area of the CV and the cover letter:

- Plain text: no bold and no italic. Only the templates format the documents. The user is free to add some in the Word file before sending it.
- No em dash (`—`).
- No double spaces.

The length in words, the forbidden expressions, the style and the structure of the letter are user preferences, not universal rules. They live in a file that each user can edit, as defined in [`letter-rules.md`](letter-rules.md).

## Names

The profile is the reference, so there is no list of tools to maintain. In a text written by the AI, Python lists each word with a capital letter that the profile does not hold ("Kafka", "Monte Carlo", "n8n"), and the generation summary asks the user whether it is true. It is a question, never a refusal: a right name can be absent from the profile.

**Limits:** a name written in lowercase ("pandas"), or with a single capital letter at the start of a sentence, is not listed. A skill that the offer asks for has no such limit: it is refused wherever it is written, unless the source of the text names it. The user still reads both documents before sending them.

## Facts linked to the right entry

A sentence of the letter that names an experience (by its company) or a project is compared with this entry, not only with the whole profile:

- a **figure** that belongs to another entry is refused: "Chez Exemple Data, 80 clients" while the 80 clients come from another position;
- a **skill** that belongs to another entry is shown to the user, because it may be right: "Après dix ans à l'Hôtel Fictif, je code en Python".

A figure that only the offer gives is shown to the user too: "vos 25 agences" is right, "j'ai géré 25 agences" is not, and code cannot tell them apart.

**Limits:** the sentence must hold the name exactly as written in `experiences.md` or `projets.md`. A sentence that only says "Là-bas, j'ai suivi 80 clients" is compared with the whole profile.

## Generation order

The agent works in this order for each offer. The CV comes first because it is the main document: it is built from a full review of all experiences and projects, and the cover letter then draws only from its content.

1. Read the offer and set the language, the displayed location and the CV title.
2. Build the whole CV:
   1. select the skills, the bullet points and the projects;
   2. write the profile paragraph, the project syntheses and the small adjustments.
3. Write the cover letter from the experiences and projects shown on the CV.
4. Run the checks of this document.
5. Write the generation summary.

## Generation summary

The agent never blocks on a judgment call. It lists these cases in the generation summary, and the user decides what to do:

- The CV title contains a seniority level or matches no target role in `profil.md`.
- The offer matches none of the search zones.
- An experience that ended more than 10 years ago was removed.
- An experience is shown without a point, because the profile has none in the language of the offer.
- Every requirement of the offer that the profile does not cover. The documents never name a missing skill, and never claim it.
- A number of years, in the profile paragraph or in the letter, that the profile does not give: the sum of several positions, or the years asked by the offer.
- In the letter, a figure that only the offer gives, and a skill linked to another experience or project (see [Facts linked to the right entry](#facts-linked-to-the-right-entry)).
- A word with a capital letter that the profile does not hold, in a text written by the AI: a tool the user never used, or a right name to keep. The company, the title of the offer, the recruiter and the city are left out.
- A rule of the cover letter is still not respected after one correction, with the sentence and the rule.

A `[CHIFFRE ?]` placeholder never blocks generation either: the point is left out of the CV, and the gap is listed with an advice, as defined in `experience-project-files.md`.

## Checks

Every rule of this document can be tested automatically, except the statements about the company, which the AI checks in a second reading:

| Check | Applies to |
| --- | --- |
| The text is identical to the source | Copied areas |
| Every identifier exists in `experiences.md` or `projets.md` | Bullet points and projects |
| Every skill exists in `profil.md`, section 6 | Skills |
| No item with `Afficher: non` appears | Experiences and projects |
| No detail marked `À ne pas citer` appears (see [`experience-project-files.md`](experience-project-files.md#what-must-not-be-cited)) | The whole CV, except its title, and the body of the letter |
| Every figure, and every skill of the profile or of the offer, exists in the source of the text | Written areas |
| Every other word with a capital letter that the profile does not hold is shown to the user (see [Names](#names)) | Written areas |
| No skill asked by the offer and missing from the profile is named, unless the source of the text names it | Written areas |
| Every figure, and every skill of the profile or of the offer, of an adjusted point exists in the original point | Small adjustments |
| Only experiences that ended more than 10 years ago are removed, from the oldest one | Experiences |
| Every experience shown has at least one point, when the profile has one | Experiences |
| Every practice, and the tool of every certification, is asked by the offer | Skills and certifications |
| At least two projects are shown when two or more exist | Projects |
| At most two miscellaneous lines are shown | Langues & divers |
| The CV fits on one page after PDF export | CV |
| Every experience and every project cited in the letter is shown on the CV | Cover letter and CV |
| A figure belongs to the experience or project named in its sentence | Cover letter |
| The CV title and the letter subject use the same title | CV and cover letter |
| The CV and the letter show the same location | CV and cover letter |
| At most 3 body paragraphs | Cover letter |
| The letter fits on one page after PDF export | Cover letter |
| The rules of the user, as defined in [`letter-rules.md`](letter-rules.md#checks) | Cover letter |
| No forbidden character (em dash, double space, and in the letter, parentheses, ellipsis, bullet points) | Written areas |
