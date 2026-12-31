"""Write `experiences.md` and `projets.md`, without AI.

The layout is defined in `docs/experience-project-files.md`. The facts come
from `user_data/work/profile_data.json` and the texts from `user_data/work/ai_texts.json`, where
the AI attaches each text to an entry by its identifier:

    {
      "experiences": {
        "exemple-sa-2024-03": {
          "title_en": "...",
          "location_fr": "...", "location_en": "...",
          "bullets": [{"fr": "...", "en": "..."}]
        }
      },
      "projects": {
        "suivi-ventes": {
          "name_fr": "...", "name_en": "...",
          "stack": ["Python", "SQL"],
          "summary_fr": "...", "summary_en": "..."
        }
      }
    }

Rules applied by the code:

- a French or English value identical to the archive is marked
  `src: linkedin`, a different one `src: ai`;
- the French job title is always the archive title, never a translation;
- the AI never fills a value missing from the archive: a missing title or
  location stays `[INCOMPLETE]`, and a position with no text gets no points,
  only an English title and a short location (issue #122);
- bullet points are numbered `b1`, `b2`… by the code, in the order given;
- a tool of the stack that is not a skill of the profile (archive skills
  and skills found in the archive texts, issue #75) is removed;
- a project with no text in the archive gets no AI summary and no stack.
"""

import unicodedata
from typing import Any

from job_application_agent.found_skills import sort_found_skills
from job_application_agent.labels import PRESENT_TEXT, colon, label, yes_no
from job_application_agent.language import Text, tr
from job_application_agent.markers import NONE, TO_COMPLETE
from job_application_agent.profile_writer import (
    SRC_AI,
    SRC_USER,
    front_matter,
    or_placeholder,
    skills_rows,
    src_of,
)

STACK_SEPARATOR = " · "

ABOUT_EXPERIENCES = Text(
    """\
> **À propos de ce fichier**
>
> Ce fichier contient **toutes tes expériences**, rédigées une fois pour toutes. Pour chaque offre, l'agent choisit les points les plus adaptés : un CV en affiche de 1 à 3 par expérience, selon leur lien avec l'offre. Pour corriger une information, corrige-la **ici**, jamais dans un CV déjà généré.
>
> **Ce qu'il faut faire**
> - Relis chaque point en français **et** en anglais. Tu peux en modifier, en supprimer ou en ajouter.
> - Remplace chaque `[XX ?]` par le vrai chiffre, ou reformule le point sans chiffre : tant qu'il en reste un, le point n'apparaît sur aucun CV.
> - Tu ne veux pas afficher une expérience ? Passe `Visible : oui` à `Visible : non`. Ne la supprime pas.
> - Le **Texte complet** reste une source : l'agent peut y prendre un détail pour ta lettre, même s'il n'est dans aucun point.
> - Un détail ne doit apparaître dans aucun CV ni aucune lettre ? Ajoute une ligne `- Exclusions : CTO` sous `Visible`. Sépare plusieurs détails par un point-virgule.
> - Ne modifie jamais les identifiants (`exemple-sa-2024-03`, `b1`…) : l'agent s'en sert pour retrouver chaque point.
> - Quand tout est bon, passe `reviewed: false` à `reviewed: true`, tout en haut du fichier.
>
> Les commentaires `<!-- src: ... -->` fonctionnent comme dans `profil.md`. **Ne les supprime pas.**""",
    """\
> **About this file**
>
> This file holds **all your experience**, written once and for all. For each offer, the agent chooses the points that fit best: a CV shows 1 to 3 of them per position, depending on their link with the offer. To correct something, correct it **here**, never in a CV already generated.
>
> **What to do**
> - Check each point in French **and** in English. You can change, delete or add points.
> - Replace each `[XX ?]` with the real figure, or rewrite the point without a figure: as long as one is left, the point appears on no CV.
> - Do you want to hide a position? Change `Visible: yes` to `Visible: no`. Do not delete it.
> - The **Full text** remains a source: the agent may take a detail from it for your letter, even when it is in no point.
> - Must a detail never appear in a CV or a letter? Add a line `- Exclusions: CTO` below `Visible`. Separate several details with a semicolon.
> - Never change the identifiers (`exemple-sa-2024-03`, `b1`…): the agent uses them to find each point.
> - When everything is right, change `reviewed: false` to `reviewed: true`, at the very top of the file.
>
> The `<!-- src: ... -->` comments work as in `profil.md`. **Do not delete them.**""",
)

ABOUT_PROJECTS = Text(
    """\
> **À propos de ce fichier**
>
> Ce fichier contient **tous tes projets**, rédigés une fois pour toutes. Pour chaque offre, l'agent choisit les projets les plus adaptés et tire du résumé une synthèse de 2 à 4 lignes. Pour corriger une information, corrige-la **ici**, jamais dans un CV déjà généré.
>
> **Ce qu'il faut faire**
> - Relis chaque résumé en français **et** en anglais. Tu peux le modifier ou le compléter.
> - Remplace chaque `[XX ?]` par le vrai chiffre, ou reformule la phrase sans chiffre : tant qu'il en reste un, la phrase n'apparaît sur aucun CV.
> - Tu ne veux pas afficher un projet ? Passe `Visible : oui` à `Visible : non`. Ne le supprime pas.
> - Le **Texte complet** reste une source : l'agent peut y prendre un détail pour ton CV ou ta lettre, même s'il n'est pas dans le résumé.
> - Un détail ne doit apparaître dans aucun CV ni aucune lettre ? Ajoute une ligne `- Exclusions : CTO` sous `Visible`. Sépare plusieurs détails par un point-virgule.
> - Ne modifie jamais les identifiants (`suivi-ventes`…) : l'agent s'en sert pour retrouver chaque projet.
> - Quand tout est bon, passe `reviewed: false` à `reviewed: true`, tout en haut du fichier.
>
> Les commentaires `<!-- src: ... -->` fonctionnent comme dans `profil.md`. **Ne les supprime pas.**""",
    """\
> **About this file**
>
> This file holds **all your projects**, written once and for all. For each offer, the agent chooses the projects that fit best and takes 2 to 4 lines from the summary. To correct something, correct it **here**, never in a CV already generated.
>
> **What to do**
> - Check each summary in French **and** in English. You can change or complete it.
> - Replace each `[XX ?]` with the real figure, or rewrite the sentence without a figure: as long as one is left, the sentence appears on no CV.
> - Do you want to hide a project? Change `Visible: yes` to `Visible: no`. Do not delete it.
> - The **Full text** remains a source: the agent may take a detail from it for your CV or your letter, even when it is not in the summary.
> - Must a detail never appear in a CV or a letter? Add a line `- Exclusions: CTO` below `Visible`. Separate several details with a semicolon.
> - Never change the identifiers (`suivi-ventes`…): the agent uses them to find each project.
> - When everything is right, change `reviewed: false` to `reviewed: true`, at the very top of the file.
>
> The `<!-- src: ... -->` comments work as in `profil.md`. **Do not delete them.**""",
)


# --- Helpers ------------------------------------------------------------------


def without_emojis(text: str | None) -> str | None:
    """Remove emojis from a project title: `"📊 Ventes"` gives `"Ventes"`."""
    if text is None:
        return None
    kept = "".join(
        char
        for char in text
        if unicodedata.category(char) not in ("So", "Cs") and char not in "️‍"
    )
    return " ".join(kept.split()) or None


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


def labelled(key: str, text: str, source: str) -> str:
    return f"- {label(key)}{colon()}{text} {source}"


def text_block(key: str, text: Any, source: str, placeholder: str) -> list[str]:
    """A bold title carrying the source, followed by the text on the next line."""
    return [f"**{label(key)}** {source}", or_placeholder(text, placeholder)]


def document(front: list[str], about: str, entries: list[list[str]], empty: str) -> str:
    sections = [front, [about], *(entries or [[empty]])]
    return "\n\n".join("\n".join(section) for section in sections) + "\n"


# --- experiences.md -----------------------------------------------------------


def bullet_lines(description: str | None, bullets: Any) -> list[str]:
    """The bullet point bank, numbered by the code.

    A position with no text in the archive gets no points, whatever the AI
    wrote: the user describes it.
    """
    if not description or not isinstance(bullets, list) or not bullets:
        return [f"- {TO_COMPLETE}"]
    lines = []
    for number, bullet in enumerate(bullets, start=1):
        bullet = bullet if isinstance(bullet, dict) else {}
        lines.append(f"- `b{number}` FR{colon()}{or_placeholder(bullet.get('fr'))}")
        lines.append(f"- `b{number}` EN{colon()}{or_placeholder(bullet.get('en'))}")
    return lines


def experience_entry(item: dict[str, Any], ai: dict[str, Any]) -> list[str]:
    texts = (ai.get("experiences") or {}).get(item["id"]) or {}
    source = src_of(item["company"])
    # The French version of a job title is always the archive title: in
    # France, many titles are used in English (Data Analyst, Product Manager),
    # and a translation could be missed by an ATS. Only the English version
    # may be a translation.
    archive_title = item["title"]["value"]
    title_fr, title_en = bilingual(
        archive_title, source, archive_title, texts.get("title_en")
    )
    location_fr, location_en = bilingual(
        item["location"]["value"],
        source,
        texts.get("location_fr"),
        texts.get("location_en"),
    )
    description = item["description"]["value"]
    return [
        f"### {item['id']}{colon()}{or_placeholder(item['company']['value'])}",
        "",
        labelled("job_title_fr", *title_fr),
        labelled("job_title_en", *title_en),
        labelled("location_fr", *location_fr),
        labelled("location_en", *location_en),
        labelled("start", or_placeholder(item["start"]["value"]), source),
        labelled(
            "end", or_placeholder(item["end"]["value"], str(PRESENT_TEXT)), source
        ),
        labelled("show", yes_no(True), SRC_USER),
        "",
        *text_block("full_text", description, source, NONE),
        "",
        f"**{label('bullets')}** {SRC_AI}",
        *bullet_lines(description, texts.get("bullets")),
    ]


def render_experiences(
    profile: dict[str, Any],
    answers: dict[str, Any],
    ai: dict[str, Any],
    generated_on: str,
) -> str:
    """Return the full text of `experiences.md`. Nothing is written to disk."""
    return document(
        front_matter(profile, answers, generated_on),
        str(ABOUT_EXPERIENCES),
        [experience_entry(item, ai) for item in profile["experiences"]],
        label("no_experience"),
    )


# --- projets.md ---------------------------------------------------------------


def allowed_skills(
    profile: dict[str, Any], ai: dict[str, Any], ids: list[str] | None = None
) -> dict[str, str]:
    """The names a stack may use, in lowercase, mapped to how they are written.

    These are the skills of `profil.md`, section 6, in French and English,
    the skills found in the archive texts included (issue #75).
    The archive name of a skill and the names merged into it are accepted
    too, and written with the name shown in section 6: the AI often writes
    `Microsoft Power BI` in a stack after naming the skill `Power BI`.
    With `ids`, only the skills found in these entries are accepted (the new
    entries of `/update-profil`).
    """
    names: dict[str, str] = {}
    for skill in skills_rows(profile, ai):
        for name in (skill["name_fr"], skill["name_en"]):
            if name:
                names.setdefault(name.lower(), name)
    for skill in sort_found_skills(profile, ai, ids).kept:
        for name in (skill["name_fr"], skill["name_en"], skill["name"]):
            if name:
                names.setdefault(name.lower(), skill["name_fr"])
    for skill in ai.get("skills") or []:
        shown = names.get((skill.get("name_fr") or skill.get("name") or "").lower())
        if shown is None:
            continue
        for alias in [skill.get("name"), *(skill.get("merged") or [])]:
            if isinstance(alias, str) and alias:
                names.setdefault(alias.lower(), shown)
    return names


def stack_line(stack: Any, allowed: dict[str, str]) -> str:
    """The stack, without the tools that are not skills of the profile."""
    if not isinstance(stack, list):
        return TO_COMPLETE
    kept = [
        allowed[tool.lower()]
        for tool in stack
        if isinstance(tool, str) and tool.lower() in allowed
    ]
    kept = list(dict.fromkeys(kept))
    return STACK_SEPARATOR.join(kept) or TO_COMPLETE


def shown_name(french: str, english: str) -> str:
    """The name of a project in the interface language, when it is known."""
    return french if english == TO_COMPLETE else tr(french, english)


def project_entry(
    item: dict[str, Any], ai: dict[str, Any], allowed: dict[str, str]
) -> list[str]:
    texts = (ai.get("projects") or {}).get(item["id"]) or {}
    source = src_of(item["title"])
    title = without_emojis(item["title"]["value"])
    name_fr, name_en = bilingual(
        title, source, texts.get("name_fr"), texts.get("name_en")
    )
    start = item["start"]["value"]
    end = item["end"]["value"] or (str(PRESENT_TEXT) if start else None)
    description = item["description"]["value"]
    # With no text in the archive, there is nothing to summarize and no
    # stack to find: the AI texts are ignored and the user fills them in.
    summaries = (
        (texts.get("summary_fr"), texts.get("summary_en"))
        if description
        else (None, None)
    )
    stack = texts.get("stack") if description else None
    return [
        f"### {item['id']}{colon()}{shown_name(name_fr[0], name_en[0])}",
        "",
        labelled("name_fr", *name_fr),
        labelled("name_en", *name_en),
        labelled("start", or_placeholder(start, NONE), source),
        labelled("end", or_placeholder(end, NONE), source),
        labelled("url", or_placeholder(item["url"]["value"], NONE), source),
        labelled("stack", stack_line(stack, allowed), SRC_AI),
        labelled("show", yes_no(True), SRC_USER),
        "",
        *text_block("full_text", description, source, NONE),
        "",
        *text_block("summary_fr", summaries[0], SRC_AI, TO_COMPLETE),
        "",
        *text_block("summary_en", summaries[1], SRC_AI, TO_COMPLETE),
    ]


def render_projects(
    profile: dict[str, Any],
    answers: dict[str, Any],
    ai: dict[str, Any],
    generated_on: str,
) -> str:
    """Return the full text of `projets.md`. Nothing is written to disk."""
    allowed = allowed_skills(profile, ai)
    return document(
        front_matter(profile, answers, generated_on),
        str(ABOUT_PROJECTS),
        [project_entry(item, ai, allowed) for item in profile["projects"]],
        label("no_project"),
    )
