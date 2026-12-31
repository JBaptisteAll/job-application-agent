"""Build the content of a CV from the choices of the AI (issue #28).

The AI never writes a fact of the CV. It gives its choices and a few texts in
`user_data/work/application_texts.json`, under `cv`:

    "cv": {
      "profile": "Data Analyst avec...",
      "skills": [
        {"category": "Langages",
         "skills": ["SQL", {"name": "Python", "libraries": ["pandas"]}]}
      ],
      "practices": ["Modélisation de données"],
      "experiences": [
        {"id": "exemple-sa-2024-03", "bullets": [{"id": "b2"},
                                                 {"id": "b1", "text": "..."}]}
      ],
      "certifications": [{"name": "Certification Exemple", "tool": "SQL"}],
      "projects": [{"id": "suivi-des-ventes", "synthesis": "..."}],
      "misc": ["Escalade et randonnée"]
    }

Python does the rest, under the rules of `docs/editable-areas.md`:

- **copied** areas (name, contact details, titles, companies, dates,
  education, languages) come from `user_data/work/profile.json`, in the
  language of the offer;
- **selected** areas are named by the AI and must exist in the profile. Every
  experience is shown with at least one point, so the CV has no gap.
  Experiences are always in reverse chronological order. A practice or a
  certification is shown only when the offer asks for it;
- **written** areas are compared with their source (`document_checks.py`), and
  never hold a trap word of the offer. A name that the profile does not hold is
  shown to the user (#106).

`build_cv` returns the content `render_cv` expects, the problems the AI must
fix, and the notes for the user. With a problem, there is no content.
"""

import re
from dataclasses import dataclass, field
from typing import Any

from job_application_agent.cv import MAX_MISC_LINES
from job_application_agent.document_checks import (
    all_texts,
    check_signs,
    check_written,
    details_not_to_cite,
    durations_to_check,
    linked_names,
    names_to_check,
    skill_names,
    trap_words_in,
)
from job_application_agent.labels import LABELS, PRESENT
from job_application_agent.language import Text, tr
from job_application_agent.profile_reader import normalized

# Lines of tools. The line of practices comes on top.
MAX_CATEGORIES = 5
MAX_CATEGORY_LENGTH = 40
MAX_BULLETS = 3
MIN_PROJECTS = 2
# The CV template shows about 115 characters per line, 105 for a point.
LINE_LENGTH = 115
POINT_LENGTH = 105
# The name of a project and its stack share one line, with a gap between them.
PROJECT_LINE_LENGTH = 105
MAX_PROFILE_LENGTH = 5 * LINE_LENGTH
MAX_SYNTHESIS_LENGTH = 4 * LINE_LENGTH
# One line, with the title "Certifications : ".
MAX_CERTIFICATIONS_LENGTH = LINE_LENGTH - 17
# The names of the only line that holds general notions. Python writes it.
PRACTICES = {"fr": "Pratiques", "en": "Practices"}

WORDS = {
    "fr": {
        "present": "présent",
        "since": "depuis",
        "volunteering": "Bénévolat",
        "open source": "Open source",
        "concours": "Concours",
        "centre d'intérêt": "Centres d'intérêt",
    },
    "en": {
        "present": "Present",
        "since": "since",
        "volunteering": "Volunteering",
        "open source": "Open source",
        "concours": "Competitions",
        "centre d'intérêt": "Interests",
    },
}

# The profile holds one name per language, as written on LinkedIn. The other
# names are translated here; an unknown one is kept as it is.
LANGUAGE_NAMES = [
    ("Français", "French"),
    ("Anglais", "English"),
    ("Allemand", "German"),
    ("Espagnol", "Spanish"),
    ("Italien", "Italian"),
    ("Portugais", "Portuguese"),
    ("Néerlandais", "Dutch"),
    ("Polonais", "Polish"),
    ("Roumain", "Romanian"),
    ("Russe", "Russian"),
    ("Ukrainien", "Ukrainian"),
    ("Turc", "Turkish"),
    ("Arabe", "Arabic"),
    ("Hébreu", "Hebrew"),
    ("Chinois", "Chinese"),
    ("Japonais", "Japanese"),
    ("Coréen", "Korean"),
    ("Vietnamien", "Vietnamese"),
    ("Hindi", "Hindi"),
]

# "(H/F)", "F/H/X", "(m/w/d)": an offer addresses everyone, a CV one person.
_GENDER = re.compile(
    r"\s*[-–|,]?\s*(?:\(\s*[HFMWDX](?:\s*[/|-]\s*[HFMWDX]){1,3}\s*\)"
    r"|(?<!\w)[HFMWDX](?:/[HFMWDX]){1,3}(?!\w))",
    re.IGNORECASE,
)
_SENIORITY = re.compile(
    r"\b(senior|sénior|lead|confirmée?|experte?|principal|staff|head)\b",
    re.IGNORECASE,
)


@dataclass
class CvResult:
    """The content of the CV, or what is wrong with the choices of the AI."""

    # Ready for `render_cv`. None when there is a problem.
    content: dict[str, Any] | None = None
    # For the AI: to fix in `application_texts.json`.
    problems: list[str] = field(default_factory=list)
    # For the user: shown in the generation summary, never blocking.
    notes: list[str] = field(default_factory=list)
    # The content even with problems: the letter is checked in the same run.
    draft: dict[str, Any] = field(default_factory=dict)


# --- Copied areas ---------------------------------------------------------------------


def document_title(offer_title: str) -> str:
    """The title of the offer, word for word, without its gender marks."""
    title = _GENDER.sub("", offer_title)
    return " ".join(title.split()).strip(" -–|,") or offer_title.strip()


def in_language(item: dict[str, Any], key: str, language: str) -> str | None:
    """`item[key_fr]` or `item[key_en]`, the other one when it is missing."""
    other = "en" if language == "fr" else "fr"
    return item.get(f"{key}_{language}") or item.get(f"{key}_{other}")


def format_date(value: str | None, language: str) -> str | None:
    """`"2025-03"` gives `"03/2025"`, `"présent"` gives `"Present"` in English."""
    if value is None:
        return None
    if value == PRESENT:
        return WORDS[language]["present"]
    match = re.fullmatch(r"(\d{4})-(\d{2})", value)
    return f"{match[2]}/{match[1]}" if match else value


def format_period(item: dict[str, Any], language: str) -> str:
    """`"03/2025 – présent"`. A missing date is left out, with its dash."""
    dates = [format_date(item[key], language) for key in ("start", "end")]
    return " – ".join(dict.fromkeys(date for date in dates if date))


def displayed_location(profile: dict[str, Any], facts: dict[str, Any]) -> str | None:
    """The location of the zone that holds the offer, or of the first zone."""
    zones = profile["search"]["search_zones"]
    chosen = [zone for zone in zones if zone["zone"] == facts["zone"]] or zones
    return chosen[0]["cv_location"] if chosen else None


def web_link(url: str) -> str:
    """Word opens a link only when it has its protocol."""
    return url if re.match(r"https?://", url, re.IGNORECASE) else f"https://{url}"


def contact_items(identity: dict[str, Any], location: str | None) -> list[dict]:
    """The contact line. A hidden value is left out, with its separator."""
    items: list[dict[str, Any]] = []
    if identity["phone"]:
        items.append({"label": identity["phone"]})
    if identity["email"]:
        items.append({"label": identity["email"], "url": f"mailto:{identity['email']}"})
    if location:
        items.append({"label": location})
    for label, key in (
        ("LinkedIn", "linkedin_url"),
        ("GitHub", "github_url"),
        ("Portfolio", "portfolio"),
    ):
        if identity[key]:
            items.append({"label": label, "url": web_link(identity[key])})
    return items


def education_items(profile: dict[str, Any], language: str) -> list[dict[str, Any]]:
    items = []
    for entry in profile["education"]:
        degree = in_language(entry, "degree", language)
        subject = in_language(entry, "field", language)
        if degree and subject and normalized(subject) not in normalized(degree):
            degree = f"{degree}, {subject}"
        title = degree or subject
        items.append(
            {
                "diplome": title or entry["school"],
                "ecole": entry["school"] if title else None,
                "dates": format_period(entry, language),
            }
        )
    return [item for item in items if item["diplome"]]


def education_notes(profile: dict[str, Any], language: str) -> list[str]:
    """The degrees and fields of study shown in the other language (issue #136)."""
    notes = []
    for entry in profile["education"]:
        for key in ("degree", "field"):
            shown = in_language(entry, key, language)
            if not shown or entry[f"{key}_{language}"]:
                continue
            missing = LABELS[f"{key}_{language}"]
            notes.append(
                tr(
                    f"« {shown} » n'est pas traduit sur ce CV : remplis « {missing} » "
                    f"de « {entry['school']} » dans la section 5 de profil.md. Ajoute "
                    "la ligne si elle n'existe pas.",
                    f'"{shown}" is not translated on this CV: fill in "{missing}" of '
                    f'"{entry["school"]}" in section 5 of profil.md. Add the line if '
                    "it does not exist.",
                )
            )
    return notes


def language_name(name: str, language: str) -> str:
    for french, english in LANGUAGE_NAMES:
        if normalized(name) in (normalized(french), normalized(english)):
            return french if language == "fr" else english
    return name


def languages_line(profile: dict[str, Any], language: str) -> str:
    texts = []
    for item in profile["languages"]:
        level = in_language(item, "proficiency", language)
        name = language_name(item["language"], language)
        texts.append(f"{name} ({level})" if level else name)
    return ", ".join(texts)


def newest_first(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Current positions first, then by end date, then by start date."""

    def key(entry: dict[str, Any]) -> tuple[str, str]:
        end = "9999" if entry["end"] == PRESENT else entry["end"] or entry["start"]
        return (end or "", entry["start"] or "")

    return sorted(entries, key=key, reverse=True)


def shown_stack(name: str, stack: list[str], asked: set[str]) -> list[str]:
    """The tools that fit beside the name of the project, on one line.

    The tools asked by the offer are kept first. The order of the profile
    does not change. At least one tool is always shown.
    """
    kept: list[str] = []
    for tool in sorted(stack, key=lambda tool: normalized(tool) not in asked):
        longer = " · ".join([*kept, tool])
        if not kept or len(name) + len(longer) <= PROJECT_LINE_LENGTH:
            kept.append(tool)
    return [tool for tool in stack if tool in kept]


def item_facts(item: dict[str, Any]) -> str:
    """Every fact of one item of the profile, such as an experience.

    The identifiers, months and links are left out: the `3` of `2024-03` must
    not prove "3 tableaux de bord". The years are kept. What the user does not
    want to cite is not a fact to use.
    """
    parts: list[Any] = []
    for key, value in item.items():
        if key in ("start", "end", "certification_date"):
            parts.append((value or "")[:4])
        elif key == "bullets":
            parts += [bullet[lang] for bullet in value for lang in ("fr", "en")]
        elif key not in ("id", "url", "do_not_cite"):
            parts.append(value)
    return all_texts(parts)


def profile_source(profile: dict[str, Any]) -> str:
    """Every fact a text about the whole career may use.

    The search criteria are wishes, not facts: an ambition is not a skill. The
    phone is left out as well.
    """
    facts = ["positioning", "education", "skills", "certifications", "languages"]
    facts += ["volunteering", "misc", "experiences", "projects"]
    parts = [profile["identity"]["title_fr"], profile["identity"]["title_en"]]
    for section in facts:
        content = profile[section]
        parts += map(item_facts, content if isinstance(content, list) else [content])
    return all_texts(parts)


# --- Selected and written areas -------------------------------------------------------


def trap_message(word: str) -> str:
    return tr(
        f"mot piège « {word} » : ne l'écris jamais",
        f'trap word "{word}": never write it',
    )


def not_in_profile(name: Any) -> str:
    return tr(f"« {name} » n'est pas dans le profil", f'"{name}" is not in the profile')


class _Builder:
    """Reads the choices of the AI one area at a time, and lists the problems."""

    def __init__(
        self, choices: Any, profile: dict[str, Any], analysis: dict[str, Any]
    ) -> None:
        self.choices = choices if isinstance(choices, dict) else {}
        self.profile = profile
        self.analysis = analysis
        self.facts = analysis["facts"]
        self.language = self.facts["language"]
        self.names = skill_names(profile, self.facts)
        # The skills asked by the offer, under every name they have.
        self.asked = {
            normalized(name)
            for skill in self.facts["skills"]
            for name in [*skill["names"], skill["profile_skill"]]
            if name
        }
        # What a written text may name without a question to the user.
        offered = [
            analysis.get("company"),
            analysis["title"],
            linked_names(self.facts),
        ]
        location = displayed_location(profile, self.facts)
        self.known = all_texts([profile_source(profile), offered, location])
        self.problems: list[str] = []
        self.notes: list[str] = []
        if not isinstance(choices, dict):
            self.problem("cv", tr("objet manquant", "missing object"))

    def problem(self, where: str, message: str) -> None:
        self.problems.append(tr(f"{where} : {message}", f"{where}: {message}"))

    def items(self, key: str, kind: type, required: bool = True) -> list[Any]:
        """The list `key` of the AI, without the items of another type."""
        value = self.choices.get(key)
        if value is None and not required:
            return []
        if not isinstance(value, list):
            self.problem(key, tr("liste attendue", "list expected"))
            return []
        kept = [item for item in value if isinstance(item, kind)]
        if len(kept) < len(value):
            expected = Text("des textes", "texts")
            if kind is dict:
                expected = Text("des objets", "objects")
            self.problem(
                key,
                tr(
                    f"la liste doit contenir seulement {expected}",
                    f"the list must only hold {expected}",
                ),
            )
        return kept

    def text(self, where: str, value: Any, limit: int) -> str | None:
        """A written text of the right type and length."""
        if not isinstance(value, str) or not value.strip():
            self.problem(where, tr("texte manquant", "missing text"))
            return None
        text = value.strip()
        if len(text) > limit:
            self.problem(
                where,
                tr(
                    f"{len(text)} caractères, {limit} au maximum",
                    f"{len(text)} characters, {limit} at most",
                ),
            )
        return text

    def written(
        self, where: str, text: str, source: str, allow_durations: bool = False
    ) -> None:
        for message in check_written(text, source, self.names, allow_durations):
            self.problem(where, message)
        for word in trap_words_in(text, self.analysis):
            self.problem(where, trap_message(word))

    def pick(
        self, key: str, entries: list[dict[str, Any]]
    ) -> list[tuple[dict[str, Any], dict[str, Any]]]:
        """The entries of the profile chosen by the AI, each one once."""
        known = {entry["id"]: entry for entry in entries}
        picked = []
        seen = set()
        for choice in self.items(key, dict, required=key == "projects"):
            identifier = choice.get("id")
            if not isinstance(identifier, str) or identifier not in known:
                self.problem(
                    key,
                    tr(
                        f"identifiant inconnu « {identifier} »",
                        f'unknown identifier "{identifier}"',
                    ),
                )
            elif identifier in seen:
                self.problem(
                    key,
                    tr(
                        f"« {identifier} » est choisi deux fois",
                        f'"{identifier}" is chosen twice',
                    ),
                )
            else:
                seen.add(identifier)
                picked.append((choice, known[identifier]))
        return picked

    def profile_paragraph(self) -> str | None:
        text = self.text("profile", self.choices.get("profile"), MAX_PROFILE_LENGTH)
        if text is None:
            return None
        source = profile_source(self.profile)
        self.written("profile", text, source, allow_durations=True)
        self.notes += [
            tr(
                f"Durée à vérifier dans le profil du CV : « {duration} ».",
                f'Duration to check in the profile of the CV: "{duration}".',
            )
            for duration in durations_to_check(text, source)
        ]
        self.notes += names_to_check(
            tr("le profil du CV", "the profile of the CV"), text, self.known
        )
        return text

    def skills(self) -> list[dict[str, str]]:
        """The lines of tools, then the line of practices, always the last."""
        known: dict[str, str] = {}
        for skill in self.profile["skills"]:
            shown = in_language(skill, "skill", self.language)
            for key in ("skill_fr", "skill_en"):
                if skill[key]:
                    known[normalized(skill[key])] = shown
        groups = self.items("skills", dict)
        practices = self.items("practices", str, required=False)
        if len(groups) > MAX_CATEGORIES:
            self.problem(
                "skills",
                tr(
                    f"{len(groups)} catégories, {MAX_CATEGORIES} au maximum",
                    f"{len(groups)} categories, {MAX_CATEGORIES} at most",
                ),
            )
        result = []
        seen: set[str] = set()

        def shown_skills(where: str, names: list[Any]) -> list[str]:
            shown = []
            for name in names:
                if isinstance(name, dict):
                    shown += with_libraries(where, name)
                    continue
                skill = known.get(normalized(name)) if isinstance(name, str) else None
                if skill is None:
                    self.problem(where, not_in_profile(name))
                elif skill in seen:
                    self.problem(
                        where,
                        tr(
                            f"« {skill} » est choisie deux fois",
                            f'"{skill}" is chosen twice',
                        ),
                    )
                else:
                    seen.add(skill)
                    shown.append(skill)
            return shown

        def with_libraries(where: str, choice: dict[str, Any]) -> list[str]:
            """A language and its libraries, such as "Python (pandas, Polars)"."""
            language = shown_skills(where, [str(choice.get("name"))])
            libraries = choice.get("libraries") or []
            if not isinstance(libraries, list) or not all(
                isinstance(name, str) for name in libraries
            ):
                self.problem(
                    where,
                    tr(
                        "« libraries » doit être une liste de textes",
                        '"libraries" must be a list of texts',
                    ),
                )
                return language
            shown = shown_skills(where, libraries)
            if not language or not shown:
                return language
            return [f"{language[0]} ({', '.join(shown)})"]

        for number, group in enumerate(groups, start=1):
            where = f"skills[{number}]"
            category = self.text(where, group.get("category"), MAX_CATEGORY_LENGTH)
            for message in check_signs(category or ""):
                self.problem(where, message)
            for word in trap_words_in(category or "", self.analysis):
                self.problem(where, trap_message(word))
            if normalized(category or "") in map(normalized, PRACTICES.values()):
                self.problem(
                    where,
                    tr(
                        "écris les notions générales dans « practices »",
                        'write the general notions in "practices"',
                    ),
                )
            names = group.get("skills")
            if not isinstance(names, list) or not names:
                self.problem(
                    where,
                    tr(
                        "aucune compétence dans cette catégorie",
                        "no skill in this category",
                    ),
                )
                continue
            shown = shown_skills(where, names)
            result.append({"categorie": category, "liste": ", ".join(shown)})
        shown = shown_skills("practices", practices)
        for skill in shown:
            names = {
                normalized(item[key])
                for item in self.profile["skills"]
                if in_language(item, "skill", self.language) == skill
                for key in ("skill_fr", "skill_en")
                if item[key]
            }
            if not names & self.asked:
                self.problem(
                    "practices",
                    tr(
                        f"« {skill} » n'est pas demandé par l'offre",
                        f'"{skill}" is not asked by the offer',
                    ),
                )
        if shown:
            result.append(
                {"categorie": PRACTICES[self.language], "liste": ", ".join(shown)}
            )
        if known and not groups:
            self.problem("skills", tr("aucune catégorie", "no category"))
        return result

    def certifications(self) -> str:
        """The line of certifications, each one with its issuer.

        The line is optional: nothing is shown unless the AI chose it. The AI
        names the tool that each certification covers, since its name does not
        always say it, and the offer must ask for this tool.
        """
        known = {
            normalized(item["certification"]): item
            for item in self.profile["certifications"]
            if item["certification"]
        }
        shown = []
        for choice in self.items("certifications", dict, required=False):
            name, tool = choice.get("name"), choice.get("tool")
            item = known.get(normalized(name)) if isinstance(name, str) else None
            if item is None:
                self.problem("certifications", not_in_profile(name))
                continue
            if not isinstance(tool, str) or normalized(tool) not in self.asked:
                self.problem(
                    "certifications",
                    tr(
                        f"« {name} » : l'outil « {tool} » n'est pas demandé par l'offre, "
                        "retire cette certification",
                        f'"{name}": the tool "{tool}" is not asked by the offer, remove '
                        "this certification",
                    ),
                )
                continue
            text, issuer = item["certification"], item["authority"]
            if issuer and normalized(issuer) not in normalized(text):
                text = f"{text} ({issuer})"
            if text not in shown:
                shown.append(text)
        line = ", ".join(shown)
        if len(line) > MAX_CERTIFICATIONS_LENGTH:
            self.problem(
                "certifications",
                tr(
                    f"{len(line)} caractères, {MAX_CERTIFICATIONS_LENGTH} au maximum : "
                    "garde les plus utiles à l'offre",
                    f"{len(line)} characters, {MAX_CERTIFICATIONS_LENGTH} at most: keep "
                    "the most useful for the offer",
                ),
            )
        return line

    def bullets(self, choice: dict[str, Any], entry: dict[str, Any]) -> list[str]:
        where = f"experiences, {entry['id']}"
        chosen = choice.get("bullets") or []
        if not isinstance(chosen, list):
            self.problem(
                where, tr("« bullets » doit être une liste", '"bullets" must be a list')
            )
            return []
        if len(chosen) > MAX_BULLETS:
            self.problem(
                where,
                tr(
                    f"{len(chosen)} points, {MAX_BULLETS} au maximum",
                    f"{len(chosen)} points, {MAX_BULLETS} at most",
                ),
            )
        bank = {bullet["id"]: bullet for bullet in entry["bullets"]}
        texts = []
        seen = set()
        for bullet in chosen:
            identifier = bullet.get("id") if isinstance(bullet, dict) else None
            if not isinstance(identifier, str) or identifier not in bank:
                self.problem(
                    where,
                    tr(
                        f"point inconnu « {identifier} »",
                        f'unknown point "{identifier}"',
                    ),
                )
                continue
            if identifier in seen:
                self.problem(
                    where,
                    tr(
                        f"le point {identifier} est choisi deux fois",
                        f"the point {identifier} is chosen twice",
                    ),
                )
                continue
            seen.add(identifier)
            original = bank[identifier][self.language]
            if not original:
                self.problem(
                    where,
                    tr(
                        f"le point {identifier} n'existe pas dans la langue de l'offre",
                        f"the point {identifier} does not exist in the language of the offer",
                    ),
                )
                continue
            adjusted = bullet.get("text")
            if adjusted is None or adjusted == original:
                texts.append(original)
                continue
            place = f"{where}, {identifier}"
            text = self.text(place, adjusted, max(len(original) + 20, LINE_LENGTH))
            if text:
                self.written(place, text, original)
                self.notes += names_to_check(
                    tr(
                        f"le point {identifier} de « {entry['id']} »",
                        f'the point {identifier} of "{entry["id"]}"',
                    ),
                    text,
                    self.known,
                )
                texts.append(text)
        return texts

    def experiences(self) -> list[dict[str, Any]]:
        entries = self.profile["experiences"]
        picked = self.pick("experiences", entries)
        chosen = {entry["id"]: self.bullets(choice, entry) for choice, entry in picked}
        # A wrong point is already a problem: no need to ask for another one.
        with_points = {entry["id"] for choice, entry in picked if choice.get("bullets")}
        result = []
        for entry in newest_first(entries):
            title = in_language(entry, "job_title", self.language)
            if not title or not entry["company"]:
                self.notes.append(
                    tr(
                        f"Expérience « {entry['id']} » absente du CV : il manque son "
                        "poste ou son entreprise dans experiences.md.",
                        f'Position "{entry["id"]}" not on the CV: its job title or its '
                        "company is missing in experiences.md.",
                    )
                )
                continue
            # The French title always comes from the archive.
            if self.language == "en" and not entry["job_title_en"]:
                self.notes.append(
                    tr(
                        f"Poste « {title} » non traduit sur ce CV en anglais : remplis "
                        f"« Poste (EN) » de « {entry['id']} » dans experiences.md.",
                        f'Job title "{title}" not translated on this English CV: fill in '
                        f'"Job title (EN)" of "{entry["id"]}" in experiences.md.',
                    )
                )
            if not any(bullet[self.language] for bullet in entry["bullets"]):
                self.notes.append(
                    tr(
                        f"Expérience « {entry['id']} » affichée sans point : elle n'en a "
                        "aucun dans la langue de l'offre. Complète-la dans experiences.md.",
                        f'Position "{entry["id"]}" shown without any point: it has none in '
                        "the language of the offer. Complete it in experiences.md.",
                    )
                )
            elif entry["id"] not in with_points:
                self.problem(
                    f"experiences, {entry['id']}",
                    tr(
                        "choisis au moins un point, chaque poste affiché en garde un",
                        "choose at least one point, each position shown keeps one",
                    ),
                )
            result.append(
                {
                    "id": entry["id"],
                    "intitule": title,
                    "dates": format_period(entry, self.language),
                    "fin": entry["end"],
                    "entreprise": entry["company"],
                    "lieu": in_language(entry, "location", self.language),
                    "points": chosen.get(entry["id"], []),
                }
            )
        return result

    def projects(self) -> list[dict[str, Any]]:
        def source_of(entry: dict[str, Any]) -> str:
            keys = ("full_text", "summary_fr", "summary_en")
            return all_texts([entry[key] for key in keys])

        entries = self.profile["projects"]
        usable = [entry for entry in entries if source_of(entry)]
        picked = self.pick("projects", entries)
        minimum = min(MIN_PROJECTS, len(usable))
        if len(picked) < minimum:
            self.problem(
                "projects",
                tr(f"{minimum} projet(s) au minimum", f"{minimum} project(s) at least"),
            )
        result = []
        for choice, entry in picked:
            where = f"projects, {entry['id']}"
            if entry not in usable:
                self.problem(
                    where,
                    tr(
                        "ce projet n'a aucun texte, choisis-en un autre",
                        "this project has no text, choose another one",
                    ),
                )
                continue
            text = self.text(where, choice.get("synthesis"), MAX_SYNTHESIS_LENGTH)
            names = [entry["name_fr"], entry["name_en"], entry["stack"]]
            if text:
                self.written(where, text, all_texts([source_of(entry), names]))
                self.notes += names_to_check(
                    tr(f"le projet « {entry['id']} »", f'the project "{entry["id"]}"'),
                    text,
                    self.known,
                )
            name = in_language(entry, "name", self.language) or ""
            result.append(
                {
                    "id": entry["id"],
                    "nom": name,
                    "stack": " · ".join(shown_stack(name, entry["stack"], self.asked)),
                    "synthese": text,
                }
            )
        return result

    def misc_lines(self) -> list[dict[str, str]]:
        """The miscellaneous lines: items of one type share a line."""
        words = WORDS[self.language]
        known: dict[str, tuple[str, str]] = {}
        for item in self.profile["misc"]:
            label = words.get(item["misc_type"] or "", item["misc_type"])
            text = in_language(item, "text", self.language)
            if not label or not text:
                continue
            for key in ("text_fr", "text_en"):
                if item[key]:
                    known[normalized(item[key])] = (label, text)
        for item in self.profile["volunteering"]:
            if item["organization"]:
                known[normalized(item["organization"])] = (
                    words["volunteering"],
                    self.volunteering_text(item),
                )
        lines: dict[str, list[str]] = {}
        for name in self.items("misc", str, required=False):
            if normalized(name) not in known:
                self.problem("misc", not_in_profile(name))
                continue
            label, text = known[normalized(name)]
            if text not in lines.setdefault(label, []):
                lines[label].append(text)
        if len(lines) > MAX_MISC_LINES:
            self.problem(
                "misc",
                tr(
                    f"{len(lines)} lignes, {MAX_MISC_LINES} au maximum",
                    f"{len(lines)} lines, {MAX_MISC_LINES} at most",
                ),
            )
        return [
            {"libelle": label, "texte": ", ".join(texts)}
            for label, texts in lines.items()
        ]

    def details_not_to_cite(self, content: dict[str, Any]) -> None:
        """Refuse what the user marked `Exclusions`, in the whole CV.

        The title comes from the offer, and the contact details are not facts
        about an entry.
        """
        jobs, projects = content["experiences"], content["projets"]
        chosen = [
            ("profile", content["profil"]),
            ("skills", content["competences"]),
            ("certifications", content["certifications"]),
            ("misc", content["divers"]),
            *((f"experiences, {job['id']}", job["points"]) for job in jobs),
            *((f"projects, {item['id']}", item["synthese"]) for item in projects),
        ]
        for where, texts in chosen:
            for detail in details_not_to_cite(all_texts(texts), self.profile):
                self.problem(
                    where,
                    tr(
                        f"« {detail} » est marqué « Exclusions » : retire-le",
                        f'"{detail}" is marked "Exclusions": remove it',
                    ),
                )
        copied = [
            content["formation"],
            content["langues"],
            [[job["intitule"], job["entreprise"], job["lieu"]] for job in jobs],
            [[item["nom"], item["stack"]] for item in projects],
        ]
        for detail in details_not_to_cite(all_texts(copied), self.profile):
            self.problem(
                "profil",
                tr(
                    f"« {detail} » est marqué « Exclusions », mais Python le copie "
                    "d'un titre, d'un nom ou d'une stack de ton profil : à toi de "
                    "changer l'un des deux dans tes fichiers",
                    f'"{detail}" is marked "Exclusions", but Python copies it from a '
                    "title, a name or a stack of your profile: it is up to you to change "
                    "one of them in your files",
                ),
            )

    def volunteering_text(self, item: dict[str, Any]) -> str:
        text = ", ".join(part for part in (item["role"], item["organization"]) if part)
        if item["end"] == PRESENT and item["start"]:
            since = WORDS[self.language]["since"]
            return f"{text} ({since} {format_date(item['start'], self.language)})"
        period = format_period(item, self.language) if item["start"] else ""
        return f"{text} ({period})" if period else text

    def judgment_notes(self, title: str) -> None:
        """What the user must know before sending, decided by nobody else."""
        if self.facts["zone"] is None:
            self.notes.append(
                tr(
                    "L'offre ne correspond à aucune de tes zones de recherche : le CV "
                    "affiche la localisation de la première.",
                    "The offer is in none of your search areas: the CV shows the location of "
                    "the first one.",
                )
            )
        identity = self.profile["identity"]
        links = (("LinkedIn", "linkedin_url"), ("GitHub", "github_url"))
        hidden = identity.get("hidden_links", [])
        missing = [
            label for label, key in links if not identity[key] and key not in hidden
        ]
        if missing:
            self.notes.append(
                tr(
                    f"Lien absent du CV : {', '.join(missing)}. Pour l'afficher, "
                    "remplis-le dans profil.md, section 1.",
                    f"Link not on the CV: {', '.join(missing)}. To show it, fill it in "
                    "in profil.md, section 1.",
                )
            )
        seniority = _SENIORITY.search(title)
        if seniority:
            self.notes.append(
                tr(
                    f"Le titre du CV contient un niveau : « {seniority[0]} ». Vérifie "
                    "qu'il te correspond.",
                    f'The title of the CV holds a level: "{seniority[0]}". Check that it '
                    "fits you.",
                )
            )
        if not self.facts["context"]["target_role"]:
            self.notes.append(
                tr(
                    "Le titre du CV ne correspond à aucun de tes postes visés.",
                    "The title of the CV matches none of your target roles.",
                )
            )


def build_cv(
    choices: Any, profile: dict[str, Any], analysis: dict[str, Any]
) -> CvResult:
    """The content of the CV, from the choices of the AI and the profile.

    `choices` is the `cv` object of `application_texts.json`, `profile` is
    `profile.json` and `analysis` is the `analysis.json` of the application.
    """
    builder = _Builder(choices, profile, analysis)
    language, identity = builder.language, profile["identity"]
    title = document_title(analysis["title"])
    location = displayed_location(profile, builder.facts)
    name = " ".join(
        part for part in (identity["first_name"], identity["last_name"]) if part
    )
    if not name:
        builder.notes.append(
            tr(
                "Ton nom manque dans profil.md : complète-le.",
                "Your name is missing in profil.md: fill it in.",
            )
        )
    content = {
        "nom": name,
        "titre_cv": title,
        "contact": contact_items(identity, location),
        "localisation": location,
        "profil": builder.profile_paragraph(),
        "competences": builder.skills(),
        "certifications": builder.certifications(),
        "experiences": builder.experiences(),
        "projets": builder.projects(),
        "formation": education_items(profile, language),
        "langues": languages_line(profile, language),
        "divers": builder.misc_lines(),
        "references": profile["references_on_request"] is True,
    }
    builder.notes += education_notes(profile, language)
    builder.details_not_to_cite(content)
    builder.judgment_notes(title)
    problems = builder.problems
    if not problems:
        # Nobody wrote these words for the offer: they come from the profile.
        builder.notes += [
            tr(
                f"Ton CV contient « {word} », un mot que l'offre utilise comme piège "
                "pour les IA. Il vient de ton profil : vérifie s'il faut le retirer.",
                f'Your CV holds "{word}", a word that the offer uses as a trap for AIs. It '
                "comes from your profile: check whether to remove it.",
            )
            for word in trap_words_in(all_texts(content), analysis)
        ]
    return CvResult(None if problems else content, problems, builder.notes, content)
