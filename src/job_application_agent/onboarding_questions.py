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

No AI is called here. Messages are in French for now (see #55).
"""

from typing import Any

from job_application_agent.onboarding_answers import GITHUB_PREFIX, LINKEDIN_PREFIX
from job_application_agent.profile_links import find_github, text_of

TOTAL_QUESTIONS = 12

INTRO = (
    "Bienvenue dans la configuration de ton profil ! Voici comment ça se passe :\n"
    "- 12 questions courtes, environ 5 minutes.\n"
    "- Réponds `passer` pour sauter une question.\n"
    "- Réponds `ne pas afficher` pour masquer une valeur de tes documents "
    "(uniquement pour LinkedIn, GitHub et le domaine d'études).\n"
    "- Tu pourras modifier chaque réponse plus tard dans `user_data/profil.md`."
)

OTHER_ZONE = (
    "Une autre zone ?\n"
    "Réponse attendue : `non`, ou `zone → localisation affichée sur ton CV` "
    "(exemple : `Bordeaux et alentours → Bordeaux (mobilité)`)."
)

HIDE_OR_SKIP = "`passer` ou `ne pas afficher`"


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
    return f"Question {number}/{total} : {question}\nRéponse attendue : {expected}"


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
        "Quels postes vises-tu ? (3 au maximum, par ordre de priorité)",
        "1 à 3 intitulés, séparés par des virgules.",
    )
    add(
        "contract_types",
        "Quels types de contrat ?",
        "un ou plusieurs choix parmi `CDI`, `CDD`, `freelance`, `alternance`, "
        "`stage`, séparés par des virgules.",
    )
    if proposed_zone:
        location = profile["identity"]["location"]["value"]
        add(
            "search_zones",
            f"Où cherches-tu ? Ton profil LinkedIn indique « {location} ». "
            f"Zone 1 : {proposed_zone['zone']}, affichée « "
            f"{proposed_zone['cv_location']} » sur ton CV ?",
            "`oui`, ou ta correction sous la forme `zone → localisation "
            "affichée sur ton CV`.",
            proposed=proposed_zone,
            follow_up=OTHER_ZONE,
        )
    else:
        add(
            "search_zones",
            "Où cherches-tu ?",
            "`zone → localisation affichée sur ton CV` (exemple : "
            "`Île-de-France → Paris`).",
            proposed=None,
            follow_up=OTHER_ZONE,
        )
    add(
        "remote",
        "Quel rythme de télétravail ?",
        "`sur site`, `hybride`, `full remote` ou `indifférent`.",
    )
    add(
        "availability",
        "Quelle est ta disponibilité ?",
        "`immédiate` ou `préavis`.",
    )
    add(
        "long_term_ambition",
        "As-tu une ambition à long terme ?",
        "texte libre, ou `aucun`.",
    )
    add(
        "not_wanted",
        "Y a-t-il des postes ou des entreprises que tu ne veux pas ?",
        "texte libre, ou `aucun`.",
    )
    if linkedin:
        add(
            "linkedin_url",
            "Quelle est l'adresse de ton profil LinkedIn ? J'ai trouvé "
            f"{linkedin} dans ton export : c'est bien la tienne ?",
            f"`oui`, une autre URL qui commence par `{LINKEDIN_PREFIX}`, "
            f"{HIDE_OR_SKIP}.",
            proposed=linkedin,
        )
    else:
        add(
            "linkedin_url",
            "Quelle est l'adresse de ton profil LinkedIn ?",
            f"une URL qui commence par `{LINKEDIN_PREFIX}`, {HIDE_OR_SKIP}.",
            proposed=None,
        )
    if github:
        add(
            "github_url",
            f"As-tu un profil GitHub ? D'après ton export, ce serait {github} : "
            "c'est bien le tien ?",
            f"`oui`, une autre URL qui commence par `{GITHUB_PREFIX}`, {HIDE_OR_SKIP}.",
            proposed=github,
        )
    else:
        add(
            "github_url",
            "As-tu un profil GitHub ?",
            f"une URL qui commence par `{GITHUB_PREFIX}`, {HIDE_OR_SKIP}.",
            proposed=None,
        )
    for name, school in educations:
        add(
            "education_fields",
            f"Quel est le domaine d'études de « {name} » ?",
            f"texte libre, {HIDE_OR_SKIP}.",
            education=name,
            school=school,
        )
    add(
        "style_sources",
        "Sur quoi puis-je m'appuyer pour reprendre ton style d'écriture ?\n"
        "- `posts` : tes posts LinkedIn.\n"
        "- `lettres` : jusqu'à 5 anciennes lettres de motivation (les plus "
        "récentes), que tu places dans `user_data/cover_letters/`.\n"
        "- `les deux` : tes posts et tes lettres.\n"
        "- `aucun` : un style professionnel neutre.",
        "`posts`, `lettres`, `les deux` ou `aucun`.",
    )
    add(
        "misc",
        "As-tu des centres d'intérêt, des participations à des concours de code "
        "ou des contributions open source à mettre sur ton CV ?",
        "un ou plusieurs éléments, séparés par des virgules, ou `aucun`.",
    )
    return {"intro": INTRO, "questions": questions}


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
