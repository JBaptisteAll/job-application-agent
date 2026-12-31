"""The labels of the profile files, in French and in English (issue #55).

Each field has a fixed English key. The code only knows the key:

- a file is written with the labels of the interface language (`label`);
- a file is read with the labels of both languages (`LABEL_FORMS`), so a file
  written in French, in English, or changed by hand in both, is always read.

The answers with a fixed list of choices (`CHOICES`) work the same way. The
French word is the value used by the code and the work files: the English one
is only shown and accepted.
"""

from job_application_agent.language import ENGLISH, FRENCH, Text, current_language, tr
from job_application_agent.markers import normalized

LABELS: dict[str, Text] = {
    # --- profil.md ---
    # Section titles
    "identity": Text("1. Identité et contact", "1. Identity and contact"),
    "search": Text("2. Recherche", "2. Job search"),
    "search_zones": Text("Zones de recherche", "Search areas"),
    "positioning": Text("3. Positionnement", "3. Positioning"),
    "experiences": Text("4. Expériences", "4. Experience"),
    "education": Text("5. Formation", "5. Education"),
    "skills": Text("6. Compétences", "6. Skills"),
    "certifications": Text("7. Certifications", "7. Certifications"),
    "projects": Text("8. Projets", "8. Projects"),
    "languages": Text("9. Langues", "9. Languages"),
    "volunteering": Text("10. Bénévolat", "10. Volunteering"),
    "references": Text("11. Références", "11. References"),
    "style": Text("12. Style d'écriture", "12. Writing style"),
    "misc": Text("13. Divers", "13. Other"),
    # Section 1
    "first_name": Text("Prénom", "First name"),
    "last_name": Text("Nom", "Last name"),
    "title_fr": Text("Titre (FR)", "Title (FR)"),
    "title_en": Text("Titre (EN)", "Title (EN)"),
    "email": Text("Email", "Email"),
    "phone": Text("Téléphone", "Phone"),
    "linkedin_url": Text("LinkedIn", "LinkedIn"),
    "portfolio": Text("Portfolio", "Portfolio"),
    "github_url": Text("GitHub", "GitHub"),
    # Section 2
    "target_roles": Text("Postes visés", "Target roles"),
    "contract_types": Text("Type de contrat", "Contract types"),
    "remote": Text("Télétravail", "Remote work"),
    "availability": Text("Disponibilité", "Availability"),
    "long_term_ambition": Text("Ambition à long terme", "Long-term ambition"),
    "not_wanted": Text("Ce que je ne veux pas", "What I do not want"),
    "zone": Text("Zone", "Area"),
    "cv_location": Text("Localisation (CV)", "Location (CV)"),
    # Section 3
    "summary": Text("Résumé LinkedIn", "LinkedIn summary"),
    "strengths_fr": Text("Points forts (FR)", "Strengths (FR)"),
    "strengths_en": Text("Points forts (EN)", "Strengths (EN)"),
    # Sections 5, 7, 9 and 10
    "school": Text("École", "School"),
    "degree_fr": Text("Diplôme (FR)", "Degree (FR)"),
    "degree_en": Text("Diplôme (EN)", "Degree (EN)"),
    "field_fr": Text("Domaine (FR)", "Field of study (FR)"),
    "field_en": Text("Domaine (EN)", "Field of study (EN)"),
    "start": Text("Début", "Start"),
    "end": Text("Fin", "End"),
    "details": Text("Détails", "Details"),
    "skill_fr": Text("Compétence (FR)", "Skill (FR)"),
    "skill_en": Text("Compétence (EN)", "Skill (EN)"),
    "featured": Text("Mise en avant", "Featured"),
    "certification": Text("Nom", "Name"),
    "authority": Text("Organisme", "Issuer"),
    "certification_date": Text("Date", "Date"),
    "url": Text("Lien", "Link"),
    "language": Text("Langue", "Language"),
    "proficiency_fr": Text("Niveau (FR)", "Level (FR)"),
    "proficiency_en": Text("Niveau (EN)", "Level (EN)"),
    "organization": Text("Organisme", "Organization"),
    "role": Text("Rôle", "Role"),
    "cause": Text("Cause", "Cause"),
    "description": Text("Description", "Description"),
    # Sections 11 to 13
    "references_on_request": Text("Références sur demande", "References on request"),
    "style_sources": Text("Sources", "Sources"),
    "style_portrait": Text("Portrait", "Portrait"),
    "misc_type": Text("Type", "Type"),
    "text_fr": Text("Texte (FR)", "Text (FR)"),
    "text_en": Text("Texte (EN)", "Text (EN)"),
    # --- experiences.md and projets.md ---
    "job_title_fr": Text("Poste (FR)", "Job title (FR)"),
    "job_title_en": Text("Poste (EN)", "Job title (EN)"),
    "location_fr": Text("Lieu (FR)", "Location (FR)"),
    "location_en": Text("Lieu (EN)", "Location (EN)"),
    "name_fr": Text("Nom (FR)", "Name (FR)"),
    "name_en": Text("Nom (EN)", "Name (EN)"),
    "stack": Text("Stack", "Stack"),
    # The same words in both languages, as for the marks (`markers.py`).
    "show": Text("Visible", "Visible"),
    "do_not_cite": Text("Exclusions", "Exclusions"),
    "full_text": Text("Texte complet", "Full text"),
    "bullets": Text("Banque de points", "Bullet point bank"),
    "summary_fr": Text("Résumé (FR)", "Summary (FR)"),
    "summary_en": Text("Résumé (EN)", "Summary (EN)"),
    "no_experience": Text(
        "Aucune expérience dans l'archive.", "No experience in the archive."
    ),
    "no_project": Text("Aucun projet dans l'archive.", "No project in the archive."),
    # --- Values ---
    "yes": Text("oui", "yes"),
    "no": Text("non", "no"),
}

# Labels written before #55 and #136, still read. The degree and the field of study
# had one line only: it is read as the French version.
FORMER_LABELS = {
    "show": ["Afficher"],
    "do_not_cite": ["À ne pas citer"],
    "degree_fr": ["Diplôme", "Degree"],
    "field_fr": ["Domaine", "Field of study"],
}

# Every way to write a label, ready to be compared.
LABEL_FORMS: dict[str, set[str]] = {
    key: {normalized(form) for form in (*text.versions(), *FORMER_LABELS.get(key, []))}
    for key, text in LABELS.items()
}

# The end date of a current position. The code compares the French word.
PRESENT = "présent"
PRESENT_TEXT = Text(PRESENT, "present")

# The fixed choices of the onboarding: the French value, and its English name.
CHOICES: dict[str, dict[str, str]] = {
    "contract_types": {
        "CDI": "permanent",
        "CDD": "fixed-term",
        "freelance": "freelance",
        "alternance": "apprenticeship",
        "stage": "internship",
    },
    "remote": {
        "sur site": "on site",
        "hybride": "hybrid",
        "full remote": "full remote",
        "indifférent": "no preference",
    },
    "availability": {"immédiate": "immediate", "préavis": "notice period"},
    "style_sources": {
        "posts": "posts",
        "lettres": "letters",
        "les deux": "both",
        "aucun": "none",
    },
    "misc_type": {
        "open source": "open source",
        "concours": "competition",
        "centre d'intérêt": "interest",
    },
}


def label(key: str) -> str:
    """The label of a field, in the interface language."""
    return str(LABELS[key])


def label_key(text: str, keys: list[str]) -> str | None:
    """The key of a label written in any language, among `keys`."""
    compared = normalized(text).strip("*_ ")
    return next((key for key in keys if compared in LABEL_FORMS[key]), None)


def colon() -> str:
    """A space before the colon in French, none in English."""
    return tr(" : ", ": ")


def yes_no(value: object) -> str:
    return label("yes") if value else label("no")


def loose(text: str) -> str:
    """`"On-site"` and `"on site"` are the same choice."""
    return normalized(text).replace("-", " ").strip(" .!?;:,…")


def choice_value(key: str, text: str) -> str | None:
    """The value of a choice written in any language, or None."""
    for value, english in CHOICES[key].items():
        if loose(text) in (loose(value), loose(english)):
            return value
    return None


def choice_name(key: str, value: str, language: str | None = None) -> str:
    """The name of a choice in the interface language, or the text as it is."""
    if (language or current_language()) == ENGLISH:
        return CHOICES[key].get(value, value)
    return value


def choice_names(key: str) -> Text:
    """Every choice, separated by commas, in both languages."""
    return Text(
        ", ".join(choice_name(key, value, FRENCH) for value in CHOICES[key]),
        ", ".join(choice_name(key, value, ENGLISH) for value in CHOICES[key]),
    )
