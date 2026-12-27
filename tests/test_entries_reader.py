"""Tests for the reading of the entry files (issue #27). Every value is fictional."""

import json
from pathlib import Path

import pytest

from job_application_agent import entries_writer, profile_writer
from job_application_agent.entries_reader import read_experiences, read_projects
from job_application_agent.entries_writer import render_experiences, render_projects
from job_application_agent.profile_reader import ReadError, has_placeholder

FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def written_by(render, data: dict | None = None, ai: dict | None = None) -> str:
    """The text of a file just written by `write-profile`."""
    return render(
        load("profile_data_fictif.json") if data is None else data,
        load("onboarding_answers_fictif.json"),
        load("ai_texts_fictif.json") if ai is None else ai,
        "2026-12-03",
    )


@pytest.fixture
def experiences():
    return written_by(render_experiences)


@pytest.fixture
def projects():
    return written_by(render_projects)


def reader(function, name, tmp_path, missing_figure=False):
    """Read a text. What `[CHIFFRE ?]` leaves out is not a line to correct, so
    it has its own fixtures: `left_out_exp` and `left_out_proj`."""

    def run(text: str) -> tuple[list[dict], list[str]]:
        path = tmp_path / name
        path.write_text(text, encoding="utf-8")
        _, entries, warnings = function(path, name)
        return entries, [
            str(item) for item in warnings if item.missing_figure is missing_figure
        ]

    return run


@pytest.fixture
def left_out_exp(tmp_path):
    return reader(read_experiences, "experiences.md", tmp_path, missing_figure=True)


@pytest.fixture
def left_out_proj(tmp_path):
    return reader(read_projects, "projets.md", tmp_path, missing_figure=True)


@pytest.fixture
def read_exp(tmp_path):
    return reader(read_experiences, "experiences.md", tmp_path)


@pytest.fixture
def read_proj(tmp_path):
    return reader(read_projects, "projets.md", tmp_path)


def edit(text: str, old: str, new: str) -> str:
    """Replace one part of the file, and check that it was there."""
    assert text.count(old) == 1, f"{text.count(old)} times: {old}"
    return text.replace(old, new)


def line_number(text: str, start: str) -> int:
    return next(
        number
        for number, line in enumerate(text.splitlines(), start=1)
        if line.startswith(start)
    )


def ids(items: list[dict]) -> list[str]:
    return [item["id"] for item in items]


# --- The files written by write-profile ---------------------------------------


def test_a_key_used_in_two_files_has_one_label():
    first, second = profile_writer.LABELS_FR, entries_writer.LABELS_FR
    assert all(first[key] == second[key] for key in first.keys() & second.keys())


def test_experiences_are_read_with_no_warning(read_exp, experiences):
    entries, warnings = read_exp(experiences)
    assert warnings == []
    assert entries == [
        {
            "id": "exemple-sa-2024-03",
            "company": "Exemple SA",
            "job_title_fr": "Data Analyst",
            "job_title_en": "Data Analyst",
            "location_fr": "Lyon",
            "location_en": "Lyon",
            "start": "2024-03",
            "end": "présent",
            "do_not_cite": [],
            "full_text": "Tableaux de bord",
            # b3 holds `[CHIFFRE ?]`: it is left out in both languages.
            "bullets": [
                {
                    "id": "b1",
                    "fr": "Conception de tableaux de bord pour les équipes "
                    "commerciales",
                    "en": "Designed dashboards for the sales teams",
                },
                {
                    "id": "b2",
                    "fr": "Suivi hebdomadaire des indicateurs de vente",
                    "en": "Tracked sales indicators every week",
                },
            ],
        }
    ]


def test_projects_are_read_with_no_warning(read_proj, projects):
    entries, warnings = read_proj(projects)
    assert warnings == []
    assert entries[0]["id"] == "suivi-des-ventes"
    assert entries[0]["name_en"] == "Sales Tracker"
    assert entries[0]["stack"] == ["Python", "Power BI"]
    assert entries[0]["summary_en"] == (
        "Sales dashboard built with Python and Power BI to track revenue by region."
    )
    assert entries[1] == {
        "id": "analyse-rh",
        "name_fr": "Analyse RH",
        "name_en": "HR Analysis",
        "start": None,
        "end": None,
        "url": None,
        "stack": [],
        "do_not_cite": [],
        "full_text": None,
        "summary_fr": None,
        "summary_en": None,
    }


def test_files_without_ai_texts_hold_no_placeholder(read_exp, read_proj):
    for read, render in ((read_exp, render_experiences), (read_proj, render_projects)):
        entries, warnings = read(written_by(render, ai={}))
        assert warnings == []
        assert entries
        assert not has_placeholder(json.dumps(entries, ensure_ascii=False))


def test_files_with_no_entry(read_exp, read_proj):
    data = load("profile_data_fictif.json") | {"experiences": [], "projects": []}
    assert read_exp(written_by(render_experiences, data)) == ([], [])
    assert read_proj(written_by(render_projects, data)) == ([], [])


def test_a_description_with_titles_and_lists_is_read_whole(read_proj):
    description = (
        "Contexte du projet.\n\n### Outils\n- Stack : Python\n- Suivi : Git\n\n"
        "**Résultat** : un rapport"
    )
    data = load("profile_data_fictif.json")
    data["projects"][0]["description"]["value"] = description
    entries, warnings = read_proj(written_by(render_projects, data))
    assert warnings == []
    assert ids(entries) == ["suivi-des-ventes", "analyse-rh"]
    assert entries[0]["full_text"] == description
    assert entries[0]["summary_fr"]


# --- Edits made by the user ---------------------------------------------------


def test_points_can_be_changed_added_and_removed(read_exp, experiences):
    lines = [line for line in experiences.splitlines() if not line.startswith("- `b1`")]
    text = "\n".join(lines).replace("[CHIFFRE ?]", "4")
    text += "\n\n-  b7  en :  Trained the team\n*  `B7` fr: Formation de\n  l'équipe\n"
    entries, warnings = read_exp(text)
    assert warnings == []
    assert ids(entries[0]["bullets"]) == ["b2", "b3", "b7"]
    assert entries[0]["bullets"][1]["en"] == "Cut manual reporting by 4 hours a week"
    assert entries[0]["bullets"][2] == {
        "id": "b7",
        "fr": "Formation de l'équipe",
        "en": "Trained the team",
    }


def test_a_point_in_one_language_only(read_exp, experiences):
    text = experiences + "- `b4` FR : Veille\n- `b4` EN : [À COMPLÉTER]\n"
    entries, warnings = read_exp(text)
    assert warnings == []
    assert entries[0]["bullets"][-1] == {"id": "b4", "fr": "Veille", "en": None}


def test_an_entry_added_after_a_horizontal_rule(read_proj, projects):
    text = projects + (
        "\n---\n\n### meteo : Météo\n\n- Nom (FR) : Météo\n- Stack : SQL, dbt\n\n"
        "**Résumé (FR) :** Suivi de la météo.\n"
    )
    entries, warnings = read_proj(text)
    assert warnings == []
    assert entries[1]["summary_en"] is None
    assert entries[2]["stack"] == ["SQL", "dbt"]
    assert entries[2]["summary_fr"] == "Suivi de la météo."


# --- What must never be shown -------------------------------------------------


@pytest.mark.parametrize("answer", ["non", "Non.", "NON", "[NE PAS AFFICHER]"])
def test_a_hidden_entry_is_left_out(read_exp, experiences, answer):
    text = edit(experiences, "- Afficher : oui", f"- Afficher : {answer}")
    assert read_exp(text) == ([], [])


def test_afficher_is_found_anywhere_in_the_entry(read_proj, projects):
    text = projects.rstrip().replace("- Afficher : oui <!-- src: user -->\n", "")
    entries, warnings = read_proj(f"{text}\n\n- Afficher : non\n")
    assert warnings == []
    assert ids(entries) == ["suivi-des-ventes"]


def test_an_answer_not_understood_hides_the_entry_with_a_warning(read_exp, experiences):
    text = edit(experiences, "- Afficher : oui", "- Afficher : nno")
    entries, warnings = read_exp(text)
    place = f"experiences.md, ligne {line_number(text, '- Afficher')}"
    assert entries == []
    assert warnings == [
        f"{place} : « oui » ou « non » attendu, lu « nno »",
        f"{place} : entrée masquée, car « Afficher » n'est pas compris",
    ]


def test_a_missing_figure_in_one_language_removes_both(read_exp, experiences):
    text = edit(experiences, "manuel de [CHIFFRE ?] heures", "manuel de 4 heures")
    entries, _ = read_exp(text)
    assert ids(entries[0]["bullets"]) == ["b1", "b2"]


def test_a_hidden_point_is_removed_in_both_languages(read_exp, experiences):
    text = edit(
        experiences, "Designed dashboards for the sales teams", "[NE PAS AFFICHER]"
    )
    entries, _ = read_exp(text)
    assert ids(entries[0]["bullets"]) == ["b2"]


def test_a_missing_figure_removes_one_sentence_of_a_summary(read_proj, projects):
    text = edit(
        projects,
        "to track revenue by region.",
        "to track revenue. Used by [CHIFFRE ?] teams. Updated daily.",
    )
    entries, warnings = read_proj(text)
    assert warnings == []
    assert entries[0]["summary_en"] == (
        "Sales dashboard built with Python and Power BI to track revenue. "
        "Updated daily."
    )


def test_a_point_left_out_is_listed_once_for_both_languages(left_out_exp, experiences):
    place = f"experiences.md, ligne {line_number(experiences, '- `b3` FR')}"
    _, left_out = left_out_exp(experiences)
    point = "Réduction du reporting manuel de [CHIFFRE ?] heures par semaine"
    assert left_out == [f"{place} : « {point} »"]

    # Only the English version misses its figure: this one is shown.
    text = edit(experiences, "manuel de [CHIFFRE ?] heures", "manuel de 4 heures")
    place = f"experiences.md, ligne {line_number(text, '- `b3` EN')}"
    assert left_out_exp(text)[1] == [
        f"{place} : « Cut manual reporting by [CHIFFRE ?] hours a week »"
    ]


def test_a_hidden_entry_lists_nothing_left_out(left_out_exp, experiences):
    text = edit(experiences, "- Afficher : oui", "- Afficher : non")
    assert left_out_exp(text) == ([], [])


def test_only_the_sentence_left_out_of_a_summary_is_listed(left_out_proj, projects):
    text = edit(
        projects,
        "to track revenue by region.",
        "to track revenue. Used by [CHIFFRE ?] teams. Updated daily.",
    )
    _, left_out = left_out_proj(text)
    assert [item.split(" : ", 1)[1] for item in left_out] == [
        "« Used by [CHIFFRE ?] teams. »"
    ]
    # The French summary says the same: one line is enough for both.
    text += (
        "\n### meteo : Météo\n\n- Nom (FR) : Météo\n\n"
        "**Résumé (FR) :** Suivi de [CHIFFRE ?] villes. Mis à jour.\n\n"
        "**Résumé (EN) :** Follows [CHIFFRE ?] cities. Updated.\n"
    )
    _, left_out = left_out_proj(text)
    assert left_out[1].endswith("« Suivi de [CHIFFRE ?] villes. »")
    assert len(left_out) == 2


def test_a_hidden_name_hides_the_entry_with_a_warning(read_exp, read_proj):
    text = edit(
        written_by(render_experiences), "03 : Exemple SA", "03 : [NE PAS AFFICHER]"
    )
    entries, warnings = read_exp(text)
    assert entries == []
    assert "entrée masquée, car son nom est [NE PAS AFFICHER]" in warnings[0]

    text = edit(
        written_by(render_projects),
        "Nom (EN) : HR Analysis",
        "Nom (EN) : [NE PAS AFFICHER]",
    )
    entries, warnings = read_proj(text)
    assert ids(entries) == ["suivi-des-ventes"]
    assert len(warnings) == 1


# --- Lines that are not understood --------------------------------------------


def test_points_not_understood_are_listed(read_exp, experiences):
    text = experiences + "- `b1` FR : Encore\n- Un point sans numéro\n"
    entries, warnings = read_exp(text)
    last = len(text.splitlines())
    assert ids(entries[0]["bullets"]) == ["b1", "b2"]
    assert warnings == [
        f"experiences.md, ligne {last - 1} : point en double, ignoré : « b1 FR »",
        (
            f"experiences.md, ligne {last} : point sans identifiant, ignoré : "
            "« - Un point sans numéro ». Écris par exemple « - `b4` FR : … » puis "
            "« - `b4` EN : … »"
        ),
    ]


def test_an_identifier_used_twice_keeps_the_first_entry(read_proj, projects):
    text = edit(projects, "### analyse-rh :", "### suivi-des-ventes :")
    entries, warnings = read_proj(text)
    assert len(entries) == 1
    assert entries[0]["name_fr"] == "Suivi des ventes"
    assert "identifiant en double" in warnings[0]


def test_a_title_with_no_field_is_listed(read_proj, projects):
    _, warnings = read_proj(projects + "\n### meteo : Météo\n\nUn projet.\n")
    assert len(warnings) == 1
    assert "titre sans aucun champ" in warnings[0]


# --- Files that cannot be read at all -----------------------------------------


@pytest.mark.parametrize(
    ("title", "advice"),
    [
        ("### Exemple SA", "### exemple-sa-2024-03 : Exemple SA"),
        ("### : Exemple SA", "### exemple-sa-2024-03 : Exemple SA"),
        ("### Exemple SA 2024", "### exemple-sa-2024-2024-03 : Exemple SA 2024"),
    ],
)
def test_an_entry_without_identifier_stops_the_reading(
    read_exp, experiences, title, advice
):
    text = edit(experiences, "### exemple-sa-2024-03 : Exemple SA", title)
    with pytest.raises(ReadError) as error:
        read_exp(text)
    assert f"experiences.md, ligne {line_number(text, '### ')} : " in str(error.value)
    assert advice in str(error.value)


def test_missing_file(tmp_path):
    with pytest.raises(ReadError, match="projets.md : fichier introuvable"):
        read_projects(tmp_path / "projets.md", "projets.md")


def test_broken_front_matter(read_exp, experiences):
    with pytest.raises(ReadError, match="ligne 1"):
        read_exp(experiences.removeprefix("---\n"))


# --- What the user does not want to cite ----------------------------------------------


def test_the_details_not_to_cite_are_read(read_exp, experiences):
    text = edit(
        experiences,
        "- Afficher : oui",
        "- a ne pas citer : CTO ; budget de l'équipe, en euros ;\n- Afficher : oui",
    )
    entries, warnings = read_exp(text)
    assert warnings == []
    assert entries[0]["do_not_cite"] == ["CTO", "budget de l'équipe, en euros"]


def test_a_detail_below_a_text_never_becomes_a_source(read_proj, projects):
    text = projects.rstrip() + "\n\n- À ne pas citer : CTO\n- À ne pas citer : budget\n"
    entries, warnings = read_proj(text)
    assert warnings == []
    assert entries[-1]["do_not_cite"] == ["CTO", "budget"]
    assert "CTO" not in (entries[-1]["summary_en"] or "")


@pytest.mark.parametrize("value", ["", "aucun", "[À COMPLÉTER]"])
def test_an_empty_line_marks_nothing(read_exp, experiences, value):
    text = edit(
        experiences,
        "- Afficher : oui",
        f"- À ne pas citer : {value}\n- Afficher : oui",
    )
    assert read_exp(text)[0][0]["do_not_cite"] == []


@pytest.mark.parametrize(
    "about", [entries_writer.ABOUT_EXPERIENCES_FR, entries_writer.ABOUT_PROJECTS_FR]
)
def test_the_files_explain_the_full_text_and_the_line(about):
    assert "**Texte complet** reste une source" in about
    assert f"`- {entries_writer.LABELS_FR['do_not_cite']} : CTO`" in about
