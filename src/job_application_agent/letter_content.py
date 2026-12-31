"""Build the content of a cover letter from the texts of the AI (issue #28).

The AI writes the body in `user_data/work/application_texts.json`, under
`letter`, once the choices of the CV are made:

    "letter": {
      "body": ["...", "...", "..."],
      "recruiter": null,
      "city": "Lyon"
    }

Python takes everything else from the content of the CV (`cv_content.py`), so
both documents always show the same title, location and contact details, and
checks the body:

- its facts come from the profile, or from the offer when it speaks about the
  company. Only the experiences and projects **shown on the CV** count;
- a skill asked by the offer that the user does not have is **never named**:
  it goes in the generation summary only;
- a sentence that names an experience or a project is compared with this entry:
  a number of another entry is a problem, a skill of another entry is shown to
  the user (#106);
- a detail that the user marked `Exclusions` is a problem (#106);
- a number that only the offer gives is shown to the user: "vos 25 agences" is
  right, "j'ai géré 25 agences" is not, and code cannot tell them apart;
- a name that the profile does not hold is shown to the user (#106);
- no trap word, no forbidden sign, at most 3 paragraphs;
- the rules of the user (`letter_rules.py`) give alerts, not problems.
"""

import re
from dataclasses import dataclass, field
from typing import Any

from job_application_agent.cover_letter import FIXED_TEXTS, MAX_BODY_PARAGRAPHS
from job_application_agent.cv_content import item_facts, profile_source
from job_application_agent.document_checks import (
    all_texts,
    check_written,
    details_not_to_cite,
    durations_to_check,
    linked_names,
    names_to_check,
    skill_names,
    trap_words_in,
    unknown_skills,
    without_durations,
)
from job_application_agent.fact_checks import extract_numbers, invented_numbers
from job_application_agent.language import Text, tr
from job_application_agent.letter_rules import (
    LetterRules,
    check_rules,
    sentences,
    without_names,
)
from job_application_agent.profile_reader import normalized

# A CV can show a country, but a letter is not written "in France".
COUNTRIES = {
    "france",
    "belgique",
    "belgium",
    "suisse",
    "switzerland",
    "luxembourg",
    "canada",
    "allemagne",
    "germany",
    "espagne",
    "spain",
    "italie",
    "italy",
    "portugal",
    "pays-bas",
    "netherlands",
    "irlande",
    "ireland",
    "royaume-uni",
    "united kingdom",
    "etats-unis",
    "united states",
    "japon",
    "japan",
    "europe",
    "remote",
    "full remote",
    "teletravail",
}

_QUOTED = re.compile(r"«[^»]*»|“[^”]*”|\"[^\"]*\"")
# Signs refused in the letter only. An ellipsis is allowed in a quotation.
_LETTER_SIGNS = [
    (re.compile(r"[()]"), Text("parenthèses interdites", "parentheses not allowed")),
    (
        re.compile(r"^\s*[-•*]\s|•"),
        Text("liste à puces interdite", "bullet list not allowed"),
    ),
]


@dataclass
class LetterResult:
    """The content of the letter, or what is wrong with the texts of the AI."""

    # Ready for `render_cover_letter`. None when there is a problem.
    content: dict[str, Any] | None = None
    # For the AI: facts and fixed rules, to fix before the letter is written.
    problems: list[str] = field(default_factory=list)
    # The rules of the user: corrected once, then shown in the summary.
    alerts: list[str] = field(default_factory=list)
    # For the user: shown in the generation summary.
    notes: list[str] = field(default_factory=list)


def date_place(location: str | None) -> str | None:
    """The town of the date line: `"Paris (mobilité)"` gives `"Paris"`.

    None for a country or a remote search: the date is then shown alone.
    """
    if not location:
        return None
    place = re.sub(r"\s*\([^)]*\)", "", location).split(",")[0].strip()
    return None if not place or normalized(place) in COUNTRIES else place


def shown_on_cv(profile: dict[str, Any], cv: dict[str, Any]) -> dict[str, Any]:
    """The profile with only the experiences and projects of the CV."""
    shown = {item["id"] for item in [*cv["experiences"], *cv["projets"]]}
    kept = {
        section: [entry for entry in profile[section] if entry["id"] in shown]
        for section in ("experiences", "projects")
    }
    return profile | kept


def _names(name: str, text: str) -> bool:
    """Whether `text` holds this exact name, as a whole word."""
    return re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text) is not None


def cited_experiences(body: list[str], experiences: list[dict[str, Any]]) -> set[str]:
    """The identifiers of the experiences of the CV whose company is named."""
    text = "\n".join(body)
    return {item["id"] for item in experiences if _names(item["entreprise"], text)}


def names_absent_from_cv(text: str, profile: dict, shown: dict) -> list[str]:
    """The companies and projects named in `text` that the CV does not show.

    The capital letters count: the project "Météo" is not the word "météo".
    """

    def names(source: dict[str, Any]) -> list[str]:
        found = [entry["company"] for entry in source["experiences"]]
        for entry in source["projects"]:
            found += [entry["name_fr"], entry["name_en"]]
        return list(dict.fromkeys(name for name in found if name))

    allowed = names(shown)
    return [
        name for name in names(profile) if name not in allowed and _names(name, text)
    ]


def _entry_names(entry: dict[str, Any]) -> list[str]:
    """How a letter names an experience (its company) or a project."""
    keys = ("company", "name_fr", "name_en")
    return [entry[key] for key in keys if entry.get(key)]


def check_links(
    text: str,
    shown: dict[str, Any],
    given: str,
    skills: dict[str, list[str]],
) -> tuple[list[str], list[str]]:
    """The facts of `text` linked to the wrong experience or project.

    Only a sentence that names an entry can be checked. `given` holds what does
    not belong to an entry: the offer and the rules of the user. Returns the
    problems (a number of another entry) and the notes (a skill of another
    entry, which may be right: "Après dix ans chez Exemple, je code en Python").
    """
    entries = [*shown["experiences"], *shown["projects"]]
    sections = ("education", "certifications", "languages", "volunteering", "misc")
    general = [item_facts(item) for section in sections for item in shown[section]]
    problems: list[str] = []
    notes: list[str] = []
    for sentence in sentences(text):
        named: list[dict[str, Any]] = []
        labels: list[str] = []
        for entry in entries:
            found = [name for name in _entry_names(entry) if _names(name, sentence)]
            if found:
                named.append(entry)
                labels += found[:1]
        if not named:
            continue
        label = tr(" et ", " and ").join(
            tr(f"« {name} »", f'"{name}"') for name in dict.fromkeys(labels)
        )
        source = all_texts([item_facts(entry) for entry in named])
        others = all_texts([item_facts(entry) for entry in entries])
        numbers = invented_numbers(
            without_durations(sentence), all_texts([source, general, given])
        )
        problems += [
            tr(
                f"le nombre {number} n'est pas dans tes textes sur {label}",
                f"the number {number} is not in your texts about {label}",
            )
            for number in numbers
            if number in extract_numbers(others)
        ]
        notes += [
            tr(
                f"« {name} », dans la lettre, est dans une phrase sur {label}, mais tes "
                "textes sur ce sujet ne le citent pas : est-ce vrai ?",
                f'"{name}", in the letter, is in a sentence about {label}, but your texts '
                "on this subject do not name it: is it true?",
            )
            for name in unknown_skills(sentence, source, skills)
        ]
    return problems, notes


def _given_by_offer(
    choices: dict[str, Any], key: str, offer: str, problems: list[str]
) -> str | None:
    """A name copied from the offer, or None when the offer gives none."""
    value = choices.get(key)
    if value is None or value == "":
        return None
    if not isinstance(value, str) or normalized(value) not in normalized(offer):
        problems.append(
            tr(
                f"{key} : « {value} » n'est pas dans l'offre, écris null",
                f'{key}: "{value}" is not in the offer, write null',
            )
        )
        return None
    return value.strip()


def _body(choices: dict[str, Any], problems: list[str]) -> list[str]:
    body = choices.get("body")
    if not isinstance(body, list) or not body:
        problems.append(
            tr(
                "body : liste de paragraphes attendue",
                "body: list of paragraphs expected",
            )
        )
        return []
    if len(body) > MAX_BODY_PARAGRAPHS:
        problems.append(
            tr(
                f"body : {len(body)} paragraphes, {MAX_BODY_PARAGRAPHS} au maximum",
                f"body: {len(body)} paragraphs, {MAX_BODY_PARAGRAPHS} at most",
            )
        )
    texts = [text.strip() for text in body if isinstance(text, str) and text.strip()]
    if len(texts) < len(body):
        problems.append(
            tr(
                "body : paragraphe vide, ou qui n'est pas un texte",
                "body: empty paragraph, or one that is not a text",
            )
        )
    return texts


def check_paragraph_signs(text: str) -> list[str]:
    found = [str(message) for pattern, message in _LETTER_SIGNS if pattern.search(text)]
    if re.search(r"…|\.\.\.", _QUOTED.sub("", text)):
        found.append(tr("points de suspension interdits", "ellipsis not allowed"))
    return found


def build_letter(
    choices: Any,
    cv: dict[str, Any],
    profile: dict[str, Any],
    analysis: dict[str, Any],
    offer: str,
    rules: LetterRules,
) -> LetterResult:
    """The content of the letter, from the texts of the AI and the CV.

    `choices` is the `letter` object of `application_texts.json`, `cv` the
    content returned by `build_cv` and `offer` the text of the offer.
    """
    if not isinstance(choices, dict):
        return LetterResult(
            problems=[tr("letter : objet manquant", "letter: missing object")]
        )
    result = LetterResult()
    problems = result.problems
    facts, language = analysis["facts"], analysis["facts"]["language"]
    company, title = analysis["company"], cv["titre_cv"]
    names = [company, title, analysis["title"]]
    body = _body(choices, problems)
    recruiter = _given_by_offer(choices, "recruiter", offer, problems)
    city = _given_by_offer(choices, "city", offer, problems)

    shown = shown_on_cv(profile, cv)
    career = profile_source(shown)
    # A number may also come from the offer, or from a sentence that the user
    # wrote in their own rules. A skill may not: "Ne parle pas d'Airflow" does
    # not give Airflow to the user.
    source = all_texts([career, offer, rules.own_rules])
    own_facts = all_texts([career, rules.own_rules])
    known_skills = skill_names(profile, facts)
    # The whole profile: what the CV does not show is checked on its own.
    given = [names, recruiter, city, cv["localisation"], linked_names(facts)]
    known = all_texts([profile_source(profile), given])
    for number, text in enumerate(body, start=1):
        where = f"body[{number}]"
        compared = without_names(text, names)
        messages = check_paragraph_signs(text)
        messages += check_written(text, source, {}, allow_durations=True)
        messages += [
            tr(
                f"« {name} » n'est pas dans ton profil ni sur le CV : n'en parle pas",
                f'"{name}" is not in your profile nor on the CV: do not speak about it',
            )
            for name in unknown_skills(compared, career, known_skills)
        ]
        messages += [
            tr(
                f"mot piège « {word} » : ne l'écris jamais",
                f'trap word "{word}": never write it',
            )
            for word in trap_words_in(text, analysis)
        ]
        messages += [
            tr(
                f"« {detail} » est marqué « Exclusions » : retire-le",
                f'"{detail}" is marked "Exclusions": remove it',
            )
            for detail in details_not_to_cite(text, profile)
        ]
        messages += [
            tr(f"« {name} » n'est pas sur le CV", f'"{name}" is not on the CV')
            for name in names_absent_from_cv(compared, profile, shown)
        ]
        link_problems, link_notes = check_links(
            compared, shown, all_texts([offer, rules.own_rules]), known_skills
        )
        messages += link_problems
        problems += [
            tr(f"{where} : {message}", f"{where}: {message}") for message in messages
        ]
        result.notes += [
            tr(
                f"Durée à vérifier dans la lettre : « {duration} ».",
                f'Duration to check in the letter: "{duration}".',
            )
            for duration in durations_to_check(text, own_facts)
        ]
        result.notes += [
            tr(
                f"« {number} », dans la lettre, vient de l'offre et non de ton profil : "
                "la phrase parle-t-elle bien de l'entreprise ?",
                f'"{number}", in the letter, comes from the offer and not from your '
                "profile: is the sentence really about the company?",
            )
            for number in invented_numbers(without_durations(compared), own_facts)
        ]
        result.notes += link_notes
        result.notes += names_to_check(tr("la lettre", "the letter"), text, known)
    if body:
        conclusion = FIXED_TEXTS[language]["conclusion"]
        result.alerts = check_rules(body, conclusion, language, rules, names)
    if not company:
        result.notes.append(
            tr(
                "L'offre ne donne pas le nom de l'entreprise : complète la lettre.",
                "The offer does not give the name of the company: complete the letter.",
            )
        )
    if problems:
        return result
    result.content = {
        "nom": cv["nom"],
        "ville": cv["localisation"],
        "telephone": profile["identity"]["phone"],
        "email": profile["identity"]["email"],
        "entreprise": company or "",
        "recruteur": recruiter,
        "ville_poste": city,
        "lieu_date": date_place(cv["localisation"]),
        "titre": title,
        "corps": body,
    }
    return result
