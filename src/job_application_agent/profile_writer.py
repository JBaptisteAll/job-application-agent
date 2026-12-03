"""Write `profil.md` from the three work files: `uv run write-profile`.

This is the last step of the `/init-profil` skill (issue #26). It reads:

- `work/profile_data.json`, the facts read from the archive (`init-profil`);
- `work/onboarding_answers.json`, the checked answers (`check-answers`);
- `work/ai_texts.json`, the texts written by the AI (titles, strengths,
  skill names and featured skills, translations, writing style portrait).

The AI never writes `profil.md` itself: it only fills `ai_texts.json`, and
this module writes every line of the file, as defined in
`docs/profil-structure.md`. No AI is called here.

Rules applied by the code:

- a missing value becomes `[À COMPLÉTER]`, an optional detail `aucun`;
- an empty end date of a volunteering entry becomes `présent`;
- every value is followed by a comment giving its source
  (`linkedin, <file>`, `user` or `ai`);
- the file starts with `reviewed: false`.

Labels are in French for now. Each field has a fixed English key, mapped to
its label in `LABELS_FR`, so English labels can be added later (#55).
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1

WORK = Path("work")
PROFILE_DATA_PATH = WORK / "profile_data.json"
ANSWERS_PATH = WORK / "onboarding_answers.json"
AI_TEXTS_PATH = WORK / "ai_texts.json"
OUTPUT_PATH = Path("profil.md")

TO_COMPLETE = "[À COMPLÉTER]"
NONE = "aucun"
PRESENT = "présent"

# LinkedIn proficiency levels (Languages.csv) -> French label. The archive
# gives the English label, which is kept for English documents.
PROFICIENCY_FR = {
    "elementary proficiency": "Notions",
    "limited working proficiency": "Compétence professionnelle limitée",
    "professional working proficiency": "Compétence professionnelle",
    "full professional proficiency": "Capacité professionnelle complète",
    "native or bilingual proficiency": "Bilingue ou langue natale",
}

# LinkedIn volunteering causes (Volunteering.csv) -> French label. An unknown
# cause is written as it is, so nothing is lost.
CAUSES_FR = {
    "animalwelfare": "Protection animale",
    "artsandculture": "Arts et culture",
    "childrenandyouth": "Enfance et jeunesse",
    "civilrights": "Droits civiques",
    "disasterandhumanitarianrelief": "Aide humanitaire",
    "economicempowerment": "Autonomie économique",
    "education": "Éducation",
    "environment": "Environnement",
    "health": "Santé",
    "humanrights": "Droits humains",
    "politics": "Politique",
    "povertyalleviation": "Lutte contre la pauvreté",
    "scienceandtechnology": "Sciences et technologies",
    "socialservices": "Services sociaux",
}

SRC_USER = "<!-- src: user -->"
SRC_AI = "<!-- src: ai -->"

LABELS_FR = {
    # Section titles
    "identity": "1. Identité et contact",
    "search": "2. Recherche",
    "search_zones": "Zones de recherche",
    "positioning": "3. Positionnement",
    "experiences": "4. Expériences",
    "education": "5. Formation",
    "skills": "6. Compétences",
    "certifications": "7. Certifications",
    "projects": "8. Projets",
    "languages": "9. Langues",
    "volunteering": "10. Bénévolat",
    "references": "11. Références",
    "style": "12. Style d'écriture",
    "misc": "13. Divers",
    # Section 1
    "first_name": "Prénom",
    "last_name": "Nom",
    "title_fr": "Titre (FR)",
    "title_en": "Titre (EN)",
    "email": "Email",
    "phone": "Téléphone",
    "linkedin_url": "LinkedIn",
    "portfolio": "Portfolio",
    "github_url": "GitHub",
    # Section 2
    "target_roles": "Postes visés",
    "contract_types": "Type de contrat",
    "remote": "Télétravail",
    "availability": "Disponibilité",
    "long_term_ambition": "Ambition à long terme",
    "not_wanted": "Ce que je ne veux pas",
    "zone": "Zone",
    "cv_location": "Localisation (CV)",
    # Section 3
    "summary": "Résumé LinkedIn",
    "strengths_fr": "Points forts (FR)",
    "strengths_en": "Points forts (EN)",
    # Sections 5, 7, 9 and 10
    "school": "École",
    "degree": "Diplôme",
    "field": "Domaine",
    "start": "Début",
    "end": "Fin",
    "details": "Détails",
    "skill_fr": "Compétence (FR)",
    "skill_en": "Compétence (EN)",
    "featured": "Mise en avant",
    "certification": "Nom",
    "authority": "Organisme",
    "certification_date": "Date",
    "url": "Lien",
    "language": "Langue",
    "proficiency_fr": "Niveau (FR)",
    "proficiency_en": "Niveau (EN)",
    "organization": "Organisme",
    "role": "Rôle",
    "cause": "Cause",
    "description": "Description",
    # Sections 11 to 13
    "references_on_request": "Références sur demande",
    "style_sources": "Sources",
    "style_portrait": "Portrait",
    "misc_type": "Type",
    "text_fr": "Texte (FR)",
    "text_en": "Texte (EN)",
    "yes": "oui",
    "no": "non",
}

ABOUT_FR = """\
> **À propos de ce fichier**
>
> `profil.md` est la **source unique** de toutes tes candidatures : chaque CV et chaque lettre de motivation est généré à partir de ce fichier. Pour corriger une information (email, intitulé de poste, compétence…), corrige-la **ici**, jamais dans un CV ou une lettre déjà générés : la correction s'appliquera à tous les documents suivants.
>
> **Ce qu'il faut faire**
> - Remplace chaque `[À COMPLÉTER]` : aucun CV n'est généré tant qu'il en reste un.
> - Tu ne veux pas afficher une information (téléphone, projets…) ? Remplace sa valeur par `[NE PAS AFFICHER]` : elle n'apparaîtra sur aucun document. Seuls ton prénom, ton nom et au moins un moyen de contact (email, téléphone ou LinkedIn) sont obligatoires.
> - Relis les textes en français **et** en anglais.
> - Tes expériences et tes projets sont dans `experiences.md` et `projets.md` : relis-les aussi.
> - Quand tout est bon, passe `reviewed: false` à `reviewed: true`, tout en haut du fichier.
>
> **Les commentaires `<!-- src: ... -->`**
> Ils sont invisibles dans l'aperçu du fichier et indiquent d'où vient chaque information :
> - `src: linkedin` : lue dans ton archive LinkedIn (le nom du fichier source est précisé) ;
> - `src: user` : saisie par toi ;
> - `src: ai` : texte rédigé ou traduit par l'IA, à relire avec attention.
>
> Ils permettent à l'agent de savoir d'où vient chaque valeur, et de te signaler une contradiction quand ton archive LinkedIn change. **Ne les supprime pas.** Tu n'as pas besoin de les modifier quand tu corriges une valeur : l'agent repère lui-même tes changements en comparant avec l'archive."""


class WriteError(Exception):
    """An expected problem, shown to the user as a plain message."""


# --- Small helpers ------------------------------------------------------------


def src_linkedin(file: str) -> str:
    return f"<!-- src: linkedin, {file} -->"


def src_of(item: dict[str, Any]) -> str:
    """The source comment of a value read from the archive."""
    return src_linkedin(item["source"]["file"])


def or_placeholder(text: Any, placeholder: str = TO_COMPLETE) -> str:
    """`text` as a string, or `placeholder` when it is missing or empty."""
    if text is None or (isinstance(text, str) and not text.strip()):
        return placeholder
    return str(text)


def joined(answer: Any) -> str:
    """An answer that may be a list (`["CDI", "CDD"]`) or a placeholder."""
    if isinstance(answer, list):
        return ", ".join(answer) if answer else TO_COMPLETE
    return or_placeholder(answer)


def cell(text: Any, placeholder: str = TO_COMPLETE) -> str:
    """A table cell: one line, with `|` escaped so the table still renders."""
    value = or_placeholder(text, placeholder)
    return " ".join(value.split()).replace("|", "\\|")


def line(key: str, text: Any, source: str, placeholder: str = TO_COMPLETE) -> str:
    """One `- Label : value <!-- src -->` line."""
    return f"- {LABELS_FR[key]} : {or_placeholder(text, placeholder)} {source}"


def row(cells: list[str], source: str) -> str:
    """A table row, with the source comment inside the last cell."""
    *first, last = cells
    return "| " + " | ".join([*first, f"{last} {source}"]) + " |"


def header(keys: list[str]) -> list[str]:
    labels = [LABELS_FR[key] for key in keys]
    return [
        "| " + " | ".join(labels) + " |",
        "| " + " | ".join("---" for _ in labels) + " |",
    ]


def block(key: str, text: Any, source: str, level: str = "###") -> list[str]:
    """A block of text, introduced by a title that carries the source."""
    return [f"{level} {LABELS_FR[key]} {source}", "", or_placeholder(text)]


# --- Sections -----------------------------------------------------------------


def front_matter(
    profile: dict[str, Any], answers: dict[str, Any], generated_on: str
) -> list[str]:
    # An unknown archive date is written `null`: `[À COMPLÉTER]` would be
    # read as a list by YAML.
    archive_date = profile.get("archive_date") or "null"
    return [
        "---",
        f"schema_version: {SCHEMA_VERSION}",
        f"interface_language: {answers.get('interface_language', 'fr')}",
        f"archive_date: {archive_date}",
        f"generated_on: {generated_on}",
        "reviewed: false",
        "---",
    ]


def portfolio(identity: dict[str, Any]) -> tuple[str, str]:
    """The portfolio link of `Websites`, or `[À COMPLÉTER]`."""
    for site in identity.get("websites", []):
        if (site["label"]["value"] or "").strip().upper() == "PORTFOLIO":
            return or_placeholder(site["url"]["value"]), src_of(site["url"])
    return TO_COMPLETE, SRC_USER


def phone(identity: dict[str, Any]) -> tuple[str, str]:
    """The first phone number, duplicates removed, or `[À COMPLÉTER]`."""
    numbers = [item for item in identity.get("phones", []) if item["value"]]
    if not numbers:
        return TO_COMPLETE, SRC_USER
    return numbers[0]["value"], src_of(numbers[0])


def identity_section(
    profile: dict[str, Any], answers: dict[str, Any], ai: dict[str, Any]
) -> list[str]:
    identity = profile["identity"]
    phone_value, phone_source = phone(identity)
    portfolio_value, portfolio_source = portfolio(identity)
    return [
        f"## {LABELS_FR['identity']}",
        "",
        line(
            "first_name",
            identity["first_name"]["value"],
            src_of(identity["first_name"]),
        ),
        line(
            "last_name", identity["last_name"]["value"], src_of(identity["last_name"])
        ),
        line("title_fr", ai.get("title_fr"), SRC_AI),
        line("title_en", ai.get("title_en"), SRC_AI),
        line("email", identity["email"]["value"], src_of(identity["email"])),
        line("phone", phone_value, phone_source),
        line("linkedin_url", answers.get("linkedin_url"), SRC_USER),
        line("portfolio", portfolio_value, portfolio_source),
        line("github_url", answers.get("github_url"), SRC_USER),
    ]


def search_section(answers: dict[str, Any]) -> list[str]:
    lines = [f"## {LABELS_FR['search']}", ""]
    for key in ["target_roles", "contract_types", "remote", "availability"]:
        lines.append(line(key, joined(answers.get(key)), SRC_USER))
    for key in ["long_term_ambition", "not_wanted"]:
        lines.append(line(key, answers.get(key), SRC_USER, placeholder=NONE))

    lines += ["", f"### {LABELS_FR['search_zones']}", ""]
    lines += header(["zone", "cv_location"])
    zones = answers.get("search_zones")
    if not isinstance(zones, list) or not zones:
        zones = [{"zone": None, "cv_location": None}]
    for zone in zones:
        lines.append(row([cell(zone["zone"]), cell(zone["cv_location"])], SRC_USER))
    return lines


def positioning_section(profile: dict[str, Any], ai: dict[str, Any]) -> list[str]:
    summary = profile["summary"]
    return [
        f"## {LABELS_FR['positioning']}",
        "",
        *block("summary", summary["value"], src_of(summary)),
        "",
        *block("strengths_fr", ai.get("strengths_fr"), SRC_AI),
        "",
        *block("strengths_en", ai.get("strengths_en"), SRC_AI),
    ]


def reference_section(key: str, file_name: str) -> list[str]:
    """Sections 4 and 8: a single line pointing to the companion file."""
    return [f"## {LABELS_FR[key]}", "", f"Voir [`{file_name}`]({file_name})."]


def education_section(profile: dict[str, Any], answers: dict[str, Any]) -> list[str]:
    lines = [f"## {LABELS_FR['education']}"]
    fields = {
        entry["school"]: entry["field"]
        for entry in answers.get("education_fields") or []
        if isinstance(entry, dict)
    }
    if not profile["education"]:
        return [*lines, "", NONE]
    for entry in profile["education"]:
        school = entry["school"]
        source = src_of(school)
        details = [
            text
            for text in (entry["notes"]["value"], entry["activities"]["value"])
            if text
        ]
        lines += [
            "",
            f"### {or_placeholder(school['value'])}",
            "",
            line("school", school["value"], source),
            line("degree", entry["degree"]["value"], source),
            line("field", fields.get(school["value"]), SRC_USER),
            line("start", entry["start"]["value"], source),
            line("end", entry["end"]["value"], source),
            line("details", " ".join(details), source, placeholder=NONE),
        ]
    return lines


def skills_rows(profile: dict[str, Any], ai: dict[str, Any]) -> list[dict[str, Any]]:
    """The skills of the archive, with the names and merges of the AI.

    For each skill, the AI gives its name in French and in English, and
    whether to feature it on a CV given the target roles. It
    only chooses names that exist in the archive: an invented name is
    ignored. A skill it merged into another one is not repeated, and a skill
    it forgot is still written, under its archive name, with `[À COMPLÉTER]`
    for the English name. Rows keep the order of
    `Skills.csv`.
    """
    archive_names = [item["value"] for item in profile["skills"] if item["value"]]
    archive_names = list(dict.fromkeys(archive_names))
    position = {name: index for index, name in enumerate(archive_names)}

    chosen: dict[str, dict[str, Any]] = {}
    merged: set[str] = set()
    for skill in ai.get("skills") or []:
        name = skill.get("name")
        if name not in position:
            continue
        chosen[name] = skill
        merged.update(other for other in skill.get("merged") or [] if other != name)

    kept = [name for name in archive_names if name not in merged or name in chosen]
    kept.sort(key=position.__getitem__)
    return [
        {
            "name_fr": chosen.get(name, {}).get("name_fr") or name,
            "name_en": chosen.get(name, {}).get("name_en"),
            "featured": chosen.get(name, {}).get("featured") is True,
        }
        for name in kept
    ]


def skills_section(profile: dict[str, Any], ai: dict[str, Any]) -> list[str]:
    lines = [f"## {LABELS_FR['skills']}", ""]
    skills = skills_rows(profile, ai)
    if not skills:
        return [*lines, NONE]
    lines += header(["skill_fr", "skill_en", "featured"])
    for skill in skills:
        featured = LABELS_FR["yes"] if skill["featured"] else LABELS_FR["no"]
        cells = [
            cell(skill["name_fr"]),
            cell(skill["name_en"]),
            featured,
        ]
        lines.append(row(cells, src_linkedin("Skills.csv")))
    return lines


def certifications_section(profile: dict[str, Any]) -> list[str]:
    lines = [f"## {LABELS_FR['certifications']}", ""]
    if not profile["certifications"]:
        return [*lines, NONE]
    lines += header(["certification", "authority", "certification_date", "url"])
    for item in profile["certifications"]:
        cells = [
            cell(item["name"]["value"]),
            cell(item["authority"]["value"]),
            cell(item["start"]["value"]),
            cell(item["url"]["value"], placeholder=NONE),
        ]
        lines.append(row(cells, src_of(item["name"])))
    return lines


def cause_fr(cause: str | None) -> str | None:
    """The French label of a LinkedIn cause, or the cause as it is."""
    if cause is None:
        return None
    key = cause.replace(" ", "").replace("_", "").lower()
    return CAUSES_FR.get(key, cause)


def languages_section(profile: dict[str, Any]) -> list[str]:
    """Section 9. The French level is translated by code, not by the AI."""
    lines = [f"## {LABELS_FR['languages']}", ""]
    if not profile["languages"]:
        return [*lines, NONE]
    lines += header(["language", "proficiency_fr", "proficiency_en"])
    for item in profile["languages"]:
        level = item["proficiency"]["value"]
        cells = [
            cell(item["name"]["value"]),
            cell(PROFICIENCY_FR.get((level or "").strip().lower())),
            cell(level),
        ]
        lines.append(row(cells, src_of(item["name"])))
    return lines


def volunteering_section(profile: dict[str, Any]) -> list[str]:
    lines = [f"## {LABELS_FR['volunteering']}"]
    if not profile["volunteering"]:
        return [*lines, "", NONE]
    for item in profile["volunteering"]:
        source = src_of(item["organization"])
        lines += [
            "",
            f"### {or_placeholder(item['organization']['value'])}",
            "",
            line("organization", item["organization"]["value"], source),
            line("role", item["role"]["value"], source),
            line("cause", cause_fr(item["cause"]["value"]), source, placeholder=NONE),
            line("start", item["start"]["value"], source),
            line("end", item["end"]["value"], source, placeholder=PRESENT),
            line("description", item["description"]["value"], source, placeholder=NONE),
        ]
    return lines


def references_section(profile: dict[str, Any]) -> list[str]:
    item = profile["references_on_request"]
    answer = LABELS_FR["yes"] if item["value"] else LABELS_FR["no"]
    return [
        f"## {LABELS_FR['references']}",
        "",
        line("references_on_request", answer, src_of(item)),
    ]


def style_section(answers: dict[str, Any], ai: dict[str, Any]) -> list[str]:
    """Section 12, left out when the user answered `aucun`."""
    sources = answers.get("style_sources")
    if sources in (None, NONE):
        return []
    return [
        f"## {LABELS_FR['style']}",
        "",
        line("style_sources", sources, SRC_USER),
        "",
        *block("style_portrait", ai.get("style_portrait"), SRC_AI),
    ]


def misc_section(answers: dict[str, Any], ai: dict[str, Any]) -> list[str]:
    lines = [f"## {LABELS_FR['misc']}", ""]
    items = answers.get("misc")
    if not isinstance(items, list) or not items:
        return [*lines, NONE]
    translations = ai.get("misc_en") or []
    lines += header(["misc_type", "text_fr", "text_en"])
    for index, item in enumerate(items):
        text_en = translations[index] if index < len(translations) else None
        cells = [cell(item["type"]), cell(item["text_fr"]), cell(text_en)]
        lines.append(row(cells, SRC_AI))
    return lines


# --- The whole file -----------------------------------------------------------


def render_profil(
    profile: dict[str, Any],
    answers: dict[str, Any],
    ai: dict[str, Any],
    generated_on: str,
) -> str:
    """Return the full text of `profil.md`. Nothing is written to disk."""
    sections = [
        front_matter(profile, answers, generated_on),
        [ABOUT_FR],
        identity_section(profile, answers, ai),
        search_section(answers),
        positioning_section(profile, ai),
        reference_section("experiences", "experiences.md"),
        education_section(profile, answers),
        skills_section(profile, ai),
        certifications_section(profile),
        reference_section("projects", "projets.md"),
        languages_section(profile),
        volunteering_section(profile),
        references_section(profile),
        style_section(answers, ai),
        misc_section(answers, ai),
    ]
    # The front matter must be the very first thing in the file, followed by
    # the "About this file" text. Sections are separated by a blank line.
    return "\n\n".join("\n".join(section) for section in sections if section) + "\n"


def read_json(path: Path, required: bool = True) -> dict[str, Any]:
    """Read a work file. An optional missing file gives an empty dictionary."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        if not required:
            return {}
        raise WriteError(f"Fichier introuvable : {path.as_posix()}") from None
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, dict):
        raise WriteError(
            f"Ce fichier n'est pas un objet JSON valide : {path.as_posix()}"
        )
    return data


def main(argv: list[str] | None = None) -> int:
    """Run the command and return its exit code (0 on success, 1 on error)."""
    parser = argparse.ArgumentParser(
        prog="write-profile",
        description="Écrit profil.md à partir des fichiers de travail.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="remplace un profil.md existant (tes corrections seraient perdues)",
    )
    args = parser.parse_args(argv)

    if OUTPUT_PATH.exists() and not args.force:
        print(
            f"{OUTPUT_PATH.as_posix()} existe déjà : il n'est pas remplacé, "
            "pour ne pas perdre tes corrections.",
            file=sys.stderr,
        )
        return 1

    try:
        profile = read_json(PROFILE_DATA_PATH)
        answers = read_json(ANSWERS_PATH)
        ai = read_json(AI_TEXTS_PATH, required=False)
    except WriteError as error:
        print(error, file=sys.stderr)
        return 1

    text = render_profil(
        profile, answers, ai, datetime.now().astimezone().date().isoformat()
    )
    OUTPUT_PATH.write_text(text, encoding="utf-8")

    if not ai:
        print(
            f"Aucun texte IA trouvé ({AI_TEXTS_PATH.as_posix()}) : "
            "les textes IA sont marqués [À COMPLÉTER]."
        )
    # The "About this file" text itself mentions the placeholder once.
    count = text.count(TO_COMPLETE) - ABOUT_FR.count(TO_COMPLETE)
    print(
        f"{OUTPUT_PATH.as_posix()} écrit, avec {count} valeur(s) [À COMPLÉTER]. "
        "Relis-le, puis passe reviewed à true."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
