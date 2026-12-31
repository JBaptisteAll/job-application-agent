"""Write the exact text of every onboarding message (issue #73).

The `/init-profil` skill used to word the questions itself, from a table:
two runs on the same archive showed different texts, and the second one
proposed the whole LinkedIn location (`Paris, Île-de-France, France`) as the
location of the CV. Python now prepares every message from
`user_data/work/profile_data.json`, and the skill shows each one as it is.

- Question 3 proposes the city and the zone found in the archive, split by
  code: `Paris, Île-de-France, France` gives the city `Paris` and the zone
  `Île-de-France`.
- Questions 8 and 9 propose the LinkedIn and GitHub links found in the
  archive, if any (issue #124, see `profile_links.py`).
- Question 10 is asked once per education entry, and skipped without one.
- Every message ends with its accepted answers, special answers included.

The messages are in the interface language, chosen just before with question 0
(issue #55). No AI is called here.
"""

from typing import Any

from job_application_agent.language import Text, current_language, tr
from job_application_agent.onboarding_answers import GITHUB_PREFIX, LINKEDIN_PREFIX
from job_application_agent.profile_links import find_github, text_of

TOTAL_QUESTIONS = 12

INTRO = Text(
    "Bienvenue dans la configuration de ton profil ! Voici comment ça se passe :\n"
    "- 12 questions courtes, environ 5 minutes.\n"
    "- Réponds `passer` pour sauter une question.\n"
    "- Réponds `ne pas afficher` pour masquer une valeur de tes documents "
    "(uniquement pour LinkedIn, GitHub et le domaine d'études).\n"
    "- Tu pourras modifier chaque réponse plus tard dans `user_data/profil.md`.",
    "Welcome to the setup of your profile! Here is how it works:\n"
    "- 12 short questions, about 5 minutes.\n"
    "- Answer `skip` to skip a question.\n"
    "- Answer `do not show` to hide a value from your documents "
    "(only for LinkedIn, GitHub and the field of study).\n"
    "- You can change each answer later in `user_data/profil.md`.",
)

OTHER_ZONE = Text(
    "Une autre zone ?\n"
    "Réponse attendue : `non`, ou `zone → localisation affichée sur ton CV` "
    "(exemple : `Bordeaux et alentours → Bordeaux (mobilité)`).",
    "Another area?\n"
    "Expected answer: `no`, or `area → location shown on your CV` "
    "(example: `Bordeaux area → Bordeaux (open to relocation)`).",
)

HIDE_OR_SKIP = Text("`passer` ou `ne pas afficher`", "`skip` or `do not show`")


def split_location(location: str | None) -> dict[str, str] | None:
    """The city shown on the CV and the search zone, from a LinkedIn location.

    `"Paris, Île-de-France, France"` gives Paris and Île-de-France;
    `"Île-de-France, France"` gives Île-de-France twice; `"France"` gives
    France twice. A missing location gives `None`.
    """
    if not isinstance(location, str):
        return None
    parts = [part.strip() for part in location.split(",") if part.strip()]
    if not parts:
        return None
    zone = parts[1] if len(parts) >= 3 else parts[0]
    return {"cv_location": parts[0], "zone": zone}


def education_name(entry: dict[str, Any]) -> str | None:
    """`"Licence Statistiques, École Exemple"`, or the school alone."""
    school = (entry.get("school") or {}).get("value")
    degree = (entry.get("degree") or {}).get("value")
    if not school:
        return None
    return f"{degree}, {school}" if degree else school


def message(number: int, total: int, question: str, expected: str) -> str:
    return tr(
        f"Question {number}/{total} : {question}\nRéponse attendue : {expected}",
        f"Question {number}/{total}: {question}\nExpected answer: {expected}",
    )


def build_questions(profile: dict[str, Any]) -> dict[str, Any]:
    """Every onboarding message, in order, ready to be shown as it is."""
    educations = [
        (name, item["school"]["value"])
        for item in profile.get("education") or []
        if (name := education_name(item))
    ]
    total = TOTAL_QUESTIONS if educations else TOTAL_QUESTIONS - 1
    proposed_zone = split_location(
        (profile.get("identity", {}).get("location") or {}).get("value")
    )
    linkedin = text_of(profile.get("identity", {}), "linkedin_url")
    github = find_github(profile)

    questions: list[dict[str, Any]] = []

    def add(key: str, question: str, expected: str, **extra: Any) -> None:
        number = 10 if key == "education_fields" else _next_number(questions)
        questions.append(
            {
                "number": number,
                "key": key,
                "text": message(number, total, question, expected),
                **extra,
            }
        )

    add(
        "target_roles",
        tr(
            "Quels postes vises-tu ? (3 au maximum, par ordre de priorité)",
            "Which jobs are you looking for? (3 at most, by order of priority)",
        ),
        tr(
            "1 à 3 intitulés, séparés par des virgules.",
            "1 to 3 job titles, separated by commas.",
        ),
    )
    add(
        "contract_types",
        tr("Quels types de contrat ?", "Which types of contract?"),
        tr(
            "un ou plusieurs choix parmi `CDI`, `CDD`, `freelance`, `alternance`, "
            "`stage`, séparés par des virgules.",
            "one or more choices among `permanent` (CDI), `fixed-term` (CDD), "
            "`freelance`, `apprenticeship` (alternance), `internship` (stage), "
            "separated by commas.",
        ),
    )
    if proposed_zone:
        location = profile["identity"]["location"]["value"]
        zone, shown = proposed_zone["zone"], proposed_zone["cv_location"]
        add(
            "search_zones",
            tr(
                f"Où cherches-tu ? Ton profil LinkedIn indique « {location} ». "
                f"Zone 1 : {zone}, affichée « {shown} » sur ton CV ?",
                f'Where are you looking? Your LinkedIn profile says "{location}". '
                f'Area 1: {zone}, shown as "{shown}" on your CV?',
            ),
            tr(
                "`oui`, ou ta correction sous la forme `zone → localisation "
                "affichée sur ton CV`.",
                "`yes`, or your correction written `area → location shown on your CV`.",
            ),
            proposed=proposed_zone,
            follow_up=str(OTHER_ZONE),
        )
    else:
        add(
            "search_zones",
            tr("Où cherches-tu ?", "Where are you looking?"),
            tr(
                "`zone → localisation affichée sur ton CV` (exemple : "
                "`Île-de-France → Paris`).",
                "`area → location shown on your CV` (example: "
                "`Île-de-France → Paris`).",
            ),
            proposed=None,
            follow_up=str(OTHER_ZONE),
        )
    add(
        "remote",
        tr("Quel rythme de télétravail ?", "How much remote work?"),
        tr(
            "`sur site`, `hybride`, `full remote` ou `indifférent`.",
            "`on site`, `hybrid`, `full remote` or `no preference`.",
        ),
    )
    add(
        "availability",
        tr("Quelle est ta disponibilité ?", "When are you available?"),
        tr("`immédiate` ou `préavis`.", "`immediate` or `notice period`."),
    )
    add(
        "long_term_ambition",
        tr("As-tu une ambition à long terme ?", "Do you have a long-term ambition?"),
        tr("texte libre, ou `aucun`.", "free text, or `none`."),
    )
    add(
        "not_wanted",
        tr(
            "Y a-t-il des postes ou des entreprises que tu ne veux pas ?",
            "Are there jobs or companies that you do not want?",
        ),
        tr("texte libre, ou `aucun`.", "free text, or `none`."),
    )
    if linkedin:
        add(
            "linkedin_url",
            tr(
                "Quelle est l'adresse de ton profil LinkedIn ? J'ai trouvé "
                f"{linkedin} dans ton export : c'est bien la tienne ?",
                "What is the address of your LinkedIn profile? I found "
                f"{linkedin} in your export: is it yours?",
            ),
            tr(
                f"`oui`, une autre URL qui commence par `{LINKEDIN_PREFIX}`, "
                f"{HIDE_OR_SKIP}.",
                f"`yes`, another URL that starts with `{LINKEDIN_PREFIX}`, "
                f"{HIDE_OR_SKIP}.",
            ),
            proposed=linkedin,
        )
    else:
        add(
            "linkedin_url",
            tr(
                "Quelle est l'adresse de ton profil LinkedIn ?",
                "What is the address of your LinkedIn profile?",
            ),
            tr(
                f"une URL qui commence par `{LINKEDIN_PREFIX}`, {HIDE_OR_SKIP}.",
                f"a URL that starts with `{LINKEDIN_PREFIX}`, {HIDE_OR_SKIP}.",
            ),
            proposed=None,
        )
    if github:
        add(
            "github_url",
            tr(
                f"As-tu un profil GitHub ? D'après ton export, ce serait {github} : "
                "c'est bien le tien ?",
                f"Do you have a GitHub profile? Your export points to {github}: "
                "is it yours?",
            ),
            tr(
                f"`oui`, une autre URL qui commence par `{GITHUB_PREFIX}`, "
                f"{HIDE_OR_SKIP}.",
                f"`yes`, another URL that starts with `{GITHUB_PREFIX}`, "
                f"{HIDE_OR_SKIP}.",
            ),
            proposed=github,
        )
    else:
        add(
            "github_url",
            tr("As-tu un profil GitHub ?", "Do you have a GitHub profile?"),
            tr(
                f"une URL qui commence par `{GITHUB_PREFIX}`, {HIDE_OR_SKIP}.",
                f"a URL that starts with `{GITHUB_PREFIX}`, {HIDE_OR_SKIP}.",
            ),
            proposed=None,
        )
    for name, school in educations:
        add(
            "education_fields",
            tr(
                f"Quel est le domaine d'études de « {name} » ?",
                f'What is the field of study of "{name}"?',
            ),
            tr(f"texte libre, {HIDE_OR_SKIP}.", f"free text, {HIDE_OR_SKIP}."),
            education=name,
            school=school,
        )
    add(
        "style_sources",
        tr(
            "Sur quoi puis-je m'appuyer pour reprendre ton style d'écriture ?\n"
            "- `posts` : tes posts LinkedIn.\n"
            "- `lettres` : jusqu'à 5 anciennes lettres de motivation (les plus "
            "récentes), que tu places dans `user_data/cover_letters/`.\n"
            "- `les deux` : tes posts et tes lettres.\n"
            "- `aucun` : un style professionnel neutre.",
            "What can I use to follow your writing style?\n"
            "- `posts`: your LinkedIn posts.\n"
            "- `letters`: up to 5 former cover letters (the most recent ones), "
            "which you place in `user_data/cover_letters/`.\n"
            "- `both`: your posts and your letters.\n"
            "- `none`: a neutral professional style.",
        ),
        tr(
            "`posts`, `lettres`, `les deux` ou `aucun`.",
            "`posts`, `letters`, `both` or `none`.",
        ),
    )
    add(
        "misc",
        tr(
            "As-tu des centres d'intérêt, des participations à des concours de code "
            "ou des contributions open source à mettre sur ton CV ?",
            "Do you have interests, coding competitions or open source "
            "contributions to put on your CV?",
        ),
        tr(
            "un ou plusieurs éléments, séparés par des virgules, ou `aucun`.",
            "one or more items, separated by commas, or `none`.",
        ),
    )
    return {
        "interface_language": current_language(),
        "intro": str(INTRO),
        "questions": questions,
    }


def _next_number(questions: list[dict[str, Any]]) -> int:
    """The number of the next question: one more than the last distinct one.

    Question 10 may be asked several times (one per education entry) and
    keeps its number; without any education entry, question 11 becomes 10.
    """
    numbers = []
    for question in questions:
        if question["number"] not in numbers:
            numbers.append(question["number"])
    return len(numbers) + 1
