"""Write the text of `profil.md` from the three work files, without AI.

The command `uv run write-profile` (module `write_profile`) calls this module
at the end of the `/init-profil` skill (issue #26). The texts come from:

- `user_data/work/profile_data.json`, the facts read from the archive (`init-profil`);
- `user_data/work/onboarding_answers.json`, the checked answers (`check-answers`);
- `user_data/work/ai_texts.json`, the texts written by the AI (titles, strengths,
  skill names and featured skills, translations, writing style portrait).

The AI never writes `profil.md` itself: it only fills `ai_texts.json`, and
this module writes every line of the file, as defined in
`docs/profil-structure.md`. No AI is called here.

Rules applied by the code:

- a missing value becomes `[INCOMPLETE]`, an optional detail `N/A`;
- an empty end date of a volunteering entry becomes `présent` or `present`;
- every value is followed by a comment giving its source
  (`linkedin, <file>`, `user` or `ai`);
- a skill named in an experience or project text but absent from
  `Skills.csv` is added after the archive skills, never featured, with the
  entries where it was found (issue #75, `found_skills.py`);
- the file starts with `reviewed: false`.

The labels follow the interface language: each field has a fixed English key,
mapped to its French and English labels in `labels.py` (#55).
"""

from typing import Any

from job_application_agent.found_skills import sort_found_skills
from job_application_agent.labels import (
    PRESENT_TEXT,
    choice_name,
    colon,
    label,
    yes_no,
)
from job_application_agent.language import (
    ENGLISH,
    FRENCH,
    Text,
    as_language,
    current_language,
    tr,
)
from job_application_agent.markers import NONE, TO_COMPLETE, is_empty, is_none

SCHEMA_VERSION = 1

# LinkedIn proficiency levels (Languages.csv) -> the usual words of a CV, in
# French and in English (issue #122).
PROFICIENCY = {
    "elementary proficiency": ("Notions", "Basic"),
    "limited working proficiency": ("Intermédiaire", "Intermediate"),
    "professional working proficiency": ("Avancé", "Advanced"),
    "full professional proficiency": ("Courant", "Fluent"),
}
# LinkedIn has one level for a mother tongue and for a bilingual user. A single
# language at this level is the mother tongue. With several, nothing tells which
# one it is, so "bilingual" is written for all, and the user can correct it.
NATIVE_LEVEL = "native or bilingual proficiency"
NATIVE = ("Langue maternelle", "Native")
BILINGUAL = ("Bilingue", "Bilingual")

# LinkedIn volunteering causes (Volunteering.csv) -> their label. An unknown
# cause is written as it is, so nothing is lost.
CAUSES = {
    "animalwelfare": Text("Protection animale", "Animal welfare"),
    "artsandculture": Text("Arts et culture", "Arts and culture"),
    "childrenandyouth": Text("Enfance et jeunesse", "Children and youth"),
    "civilrights": Text("Droits civiques", "Civil rights"),
    "disasterandhumanitarianrelief": Text(
        "Aide humanitaire", "Disaster and humanitarian relief"
    ),
    "economicempowerment": Text("Autonomie économique", "Economic empowerment"),
    "education": Text("Éducation", "Education"),
    "environment": Text("Environnement", "Environment"),
    "health": Text("Santé", "Health"),
    "humanrights": Text("Droits humains", "Human rights"),
    "politics": Text("Politique", "Politics"),
    "povertyalleviation": Text("Lutte contre la pauvreté", "Poverty alleviation"),
    "scienceandtechnology": Text("Sciences et technologies", "Science and technology"),
    "socialservices": Text("Services sociaux", "Social services"),
}

SRC_USER = "<!-- src: user -->"
SRC_AI = "<!-- src: ai -->"

ABOUT = Text(
    """\
> **À propos de ce fichier**
>
> `profil.md` est la **source unique** de toutes tes candidatures : chaque CV et chaque lettre de motivation est généré à partir de ce fichier. Pour corriger une information (email, intitulé de poste, compétence…), corrige-la **ici**, jamais dans un CV ou une lettre déjà générés : la correction s'appliquera à tous les documents suivants.
>
> **Ce qu'il faut faire**
> - Remplace chaque `[INCOMPLETE]` : tant qu'une valeur est vide, elle n'apparaît sur aucun document.
> - Tu ne veux pas afficher une information (téléphone, projets…) ? Remplace sa valeur par `[INVISIBLE]` : elle n'apparaîtra sur aucun document. Seuls ton prénom, ton nom et au moins un moyen de contact (email, téléphone ou LinkedIn) sont obligatoires.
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
> Ils permettent à l'agent de savoir d'où vient chaque valeur. **Ne les supprime pas.** Tu n'as pas besoin de les modifier quand tu corriges une valeur. Quand tu apportes une archive LinkedIn plus récente avec `/update-profil`, aucune de tes lignes n'est modifiée : les nouveautés sont ajoutées et les changements te sont listés dans un rapport.""",
    """\
> **About this file**
>
> `profil.md` is the **single source** of all your applications: every CV and every cover letter is generated from this file. To correct something (email, job title, skill…), correct it **here**, never in a CV or a letter already generated: the correction will apply to every later document.
>
> **What to do**
> - Replace each `[INCOMPLETE]`: as long as a value is empty, it appears in no document.
> - Do you want to hide something (phone, projects…)? Replace its value with `[INVISIBLE]`: it will appear in no document. Only your first name, your last name and at least one way to contact you (email, phone or LinkedIn) are required.
> - Check the texts in French **and** in English.
> - Your experience and your projects are in `experiences.md` and `projets.md`: check them too.
> - When everything is right, change `reviewed: false` to `reviewed: true`, at the very top of the file.
>
> **The `<!-- src: ... -->` comments**
> They are invisible in the preview of the file and say where each piece of information comes from:
> - `src: linkedin`: read in your LinkedIn archive (with the name of the source file);
> - `src: user`: entered by you;
> - `src: ai`: written or translated by the AI, to check carefully.
>
> They tell the agent where each value comes from. **Do not delete them.** You do not need to change them when you correct a value. When you bring a newer LinkedIn archive with `/update-profil`, none of your lines is changed: what is new is added, and the changes are listed for you in a report.""",
)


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


def chosen(key: str, answer: Any) -> str:
    """An answer with fixed choices, in the interface language."""
    if isinstance(answer, list):
        return joined([choice_name(key, item) for item in answer])
    return choice_name(key, or_placeholder(answer))


def cell(text: Any, placeholder: str = TO_COMPLETE) -> str:
    """A table cell: one line, with `|` escaped so the table still renders."""
    value = or_placeholder(text, placeholder)
    return " ".join(value.split()).replace("|", "\\|")


def line(key: str, text: Any, source: str, placeholder: str = TO_COMPLETE) -> str:
    """One `- Label : value <!-- src -->` line."""
    return f"- {label(key)}{colon()}{or_placeholder(text, placeholder)} {source}"


def row(cells: list[str], source: str) -> str:
    """A table row, with the source comment inside the last cell."""
    *first, last = cells
    return "| " + " | ".join([*first, f"{last} {source}"]) + " |"


def header(keys: list[str]) -> list[str]:
    labels = [label(key) for key in keys]
    return [
        "| " + " | ".join(labels) + " |",
        "| " + " | ".join("---" for _ in labels) + " |",
    ]


def block(key: str, text: Any, source: str, level: str = "###") -> list[str]:
    """A block of text, introduced by a title that carries the source."""
    return [f"{level} {label(key)} {source}", "", or_placeholder(text)]


# --- Sections -----------------------------------------------------------------


def bilingual(
    archive_value: str | None, archive_source: str, ai_fr: Any, ai_en: Any
) -> list[tuple[str, str]]:
    """The French and English versions of a value, each with its source.

    A version identical to the archive is marked as coming from the archive,
    a different one as written by the AI. When the archive has no value, the
    AI is not trusted to provide one: both versions are `[INCOMPLETE]`. When
    the AI gives nothing, the archive value is kept in French and the English
    version is `[INCOMPLETE]`.
    """
    if archive_value is None:
        return [(TO_COMPLETE, archive_source), (TO_COMPLETE, archive_source)]
    if not ai_fr and not ai_en:
        return [(archive_value, archive_source), (TO_COMPLETE, SRC_AI)]
    versions = []
    for text in (ai_fr, ai_en):
        if not text:
            versions.append((TO_COMPLETE, SRC_AI))
        elif text == archive_value:
            versions.append((text, archive_source))
        else:
            versions.append((text, SRC_AI))
    return versions


def front_matter(
    profile: dict[str, Any], answers: dict[str, Any], generated_on: str
) -> list[str]:
    # An unknown archive date is written `null`: `[INCOMPLETE]` would be
    # read as a list by YAML.
    archive_date = profile.get("archive_date") or "null"
    return [
        "---",
        f"schema_version: {SCHEMA_VERSION}",
        f"interface_language: {as_language(answers.get('interface_language')) or FRENCH}",
        f"archive_date: {archive_date}",
        f"generated_on: {generated_on}",
        "reviewed: false",
        "---",
    ]


def portfolio(identity: dict[str, Any]) -> tuple[str, str]:
    """The portfolio link of `Websites`, or `[INCOMPLETE]`."""
    for site in identity.get("websites", []):
        if (site["label"]["value"] or "").strip().upper() == "PORTFOLIO":
            return or_placeholder(site["url"]["value"]), src_of(site["url"])
    return TO_COMPLETE, SRC_USER


def phone(identity: dict[str, Any]) -> tuple[str, str]:
    """The first phone number, duplicates removed, or `[INCOMPLETE]`."""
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
        f"## {label('identity')}",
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
    lines = [f"## {label('search')}", ""]
    lines.append(line("target_roles", joined(answers.get("target_roles")), SRC_USER))
    for key in ["contract_types", "remote", "availability"]:
        lines.append(line(key, chosen(key, answers.get(key)), SRC_USER))
    for key in ["long_term_ambition", "not_wanted"]:
        answer = answers.get(key)
        answer = None if isinstance(answer, str) and is_none(answer) else answer
        lines.append(line(key, answer, SRC_USER, placeholder=NONE))

    lines += ["", f"### {label('search_zones')}", ""]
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
        f"## {label('positioning')}",
        "",
        *block("summary", summary["value"], src_of(summary)),
        "",
        *block("strengths_fr", ai.get("strengths_fr"), SRC_AI),
        "",
        *block("strengths_en", ai.get("strengths_en"), SRC_AI),
    ]


def see_file(file_name: str) -> str:
    return tr(
        f"Voir [`{file_name}`]({file_name}).", f"See [`{file_name}`]({file_name})."
    )


def reference_section(key: str, file_name: str) -> list[str]:
    """Sections 4 and 8: a single line pointing to the companion file."""
    return [f"## {label(key)}", "", see_file(file_name)]


def education_texts(entry: dict[str, Any], ai: dict[str, Any]) -> dict[str, Any]:
    """The texts of the AI for one education entry, found by its archive names."""
    names = (entry["school"]["value"], entry["degree"]["value"])
    for texts in ai.get("education") or []:
        if isinstance(texts, dict) and (texts.get("school"), texts.get("degree")) == (
            names
        ):
            return texts
    return {}


def field_versions(answer: Any, texts: dict[str, Any]) -> list[tuple[str, str]]:
    """The field of study in French and in English, from the user's answer.

    The user answers in the interface language. Without the translation of the AI,
    the answer stays in this language, and the other one is `[INCOMPLETE]`.
    """
    if not isinstance(answer, str) or is_empty(answer):
        return [(or_placeholder(answer), SRC_USER)] * 2
    if not texts.get("field_fr") and not texts.get("field_en"):
        versions = [(answer, SRC_USER), (TO_COMPLETE, SRC_AI)]
        return versions if current_language() == FRENCH else versions[::-1]
    return bilingual(answer, SRC_USER, texts.get("field_fr"), texts.get("field_en"))


def education_section(
    profile: dict[str, Any], answers: dict[str, Any], ai: dict[str, Any]
) -> list[str]:
    lines = [f"## {label('education')}"]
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
        texts = education_texts(entry, ai)
        degree_fr, degree_en = bilingual(
            entry["degree"]["value"],
            source,
            texts.get("degree_fr"),
            texts.get("degree_en"),
        )
        field_fr, field_en = field_versions(fields.get(school["value"]), texts)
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
            line("degree_fr", *degree_fr),
            line("degree_en", *degree_en),
            line("field_fr", *field_fr),
            line("field_en", *field_en),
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
    it forgot is still written, under its archive name, with `[INCOMPLETE]`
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


def src_found(found_in: list[str]) -> str:
    """The source of a skill found in experience or project texts (#75)."""
    where = ", ".join(found_in)
    return tr(
        f"<!-- src: ai, trouvée dans {where} -->", f"<!-- src: ai, found in {where} -->"
    )


def skills_section(profile: dict[str, Any], ai: dict[str, Any]) -> list[str]:
    """The skills of `Skills.csv`, then the skills found in the texts.

    A found skill is never featured: the user changes `non` into `oui` if
    they want it on every CV.
    """
    lines = [f"## {label('skills')}", ""]
    skills = skills_rows(profile, ai)
    found = sort_found_skills(profile, ai).kept
    if not skills and not found:
        return [*lines, NONE]
    lines += header(["skill_fr", "skill_en", "featured"])
    for skill in skills:
        featured = yes_no(skill["featured"])
        cells = [
            cell(skill["name_fr"]),
            cell(skill["name_en"]),
            featured,
        ]
        lines.append(row(cells, src_linkedin("Skills.csv")))
    for skill in found:
        cells = [cell(skill["name_fr"]), cell(skill["name_en"]), yes_no(False)]
        lines.append(row(cells, src_found(skill["found_in"])))
    return lines


def certifications_section(profile: dict[str, Any]) -> list[str]:
    lines = [f"## {label('certifications')}", ""]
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


def cause_label(cause: str | None) -> str | None:
    """The label of a LinkedIn cause, or the cause as it is."""
    if cause is None:
        return None
    key = cause.replace(" ", "").replace("_", "").lower()
    return str(CAUSES.get(key, cause))


def proficiency_labels(level: str | None, natives: int) -> tuple[str | None, ...]:
    """The French and English words of a CV for a LinkedIn level.

    `natives` is the number of languages at the highest level. An unknown level
    is kept in English, and left for the user to write in French.
    """
    key = (level or "").strip().lower()
    if key == NATIVE_LEVEL:
        return NATIVE if natives == 1 else BILINGUAL
    return PROFICIENCY.get(key, (None, level))


def languages_section(profile: dict[str, Any]) -> list[str]:
    """Section 9. The level is written by code, not by the AI."""
    lines = [f"## {label('languages')}", ""]
    if not profile["languages"]:
        return [*lines, NONE]
    lines += header(["language", "proficiency_fr", "proficiency_en"])
    levels = [item["proficiency"]["value"] for item in profile["languages"]]
    natives = sum((level or "").strip().lower() == NATIVE_LEVEL for level in levels)
    for item, level in zip(profile["languages"], levels, strict=True):
        labels = proficiency_labels(level, natives)
        cells = [cell(item["name"]["value"]), *(cell(label) for label in labels)]
        lines.append(row(cells, src_of(item["name"])))
    return lines


def volunteering_section(profile: dict[str, Any]) -> list[str]:
    lines = [f"## {label('volunteering')}"]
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
            line(
                "cause", cause_label(item["cause"]["value"]), source, placeholder=NONE
            ),
            line("start", item["start"]["value"], source),
            line("end", item["end"]["value"], source, placeholder=str(PRESENT_TEXT)),
            line("description", item["description"]["value"], source, placeholder=NONE),
        ]
    return lines


def references_section(profile: dict[str, Any]) -> list[str]:
    item = profile["references_on_request"]
    answer = yes_no(item["value"])
    return [
        f"## {label('references')}",
        "",
        line("references_on_request", answer, src_of(item)),
    ]


def style_section(answers: dict[str, Any], ai: dict[str, Any]) -> list[str]:
    """Section 12, left out when the user wants no portrait."""
    sources = answers.get("style_sources")
    if sources is None or is_none(sources):
        return []
    return [
        f"## {label('style')}",
        "",
        line("style_sources", choice_name("style_sources", sources), SRC_USER),
        "",
        *block("style_portrait", ai.get("style_portrait"), SRC_AI),
    ]


def misc_section(answers: dict[str, Any], ai: dict[str, Any]) -> list[str]:
    """Section 13. The user gave each item in the interface language, and the
    AI translated it into the other one."""
    lines = [f"## {label('misc')}", ""]
    items = answers.get("misc")
    if not isinstance(items, list) or not items:
        return [*lines, NONE]

    def version(index: int, language: str) -> str | None:
        translations = ai.get(f"misc_{language}") or []
        translated = translations[index] if index < len(translations) else None
        return items[index].get(f"text_{language}") or translated

    lines += header(["misc_type", "text_fr", "text_en"])
    for index, item in enumerate(items):
        cells = [
            cell(choice_name("misc_type", item["type"])),
            cell(version(index, FRENCH)),
            cell(version(index, ENGLISH)),
        ]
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
        [str(ABOUT)],
        identity_section(profile, answers, ai),
        search_section(answers),
        positioning_section(profile, ai),
        reference_section("experiences", "experiences.md"),
        education_section(profile, answers, ai),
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
