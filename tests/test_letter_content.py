"""Tests for the content of the cover letter (issue #28). All fictional."""

import copy
from datetime import date

import pytest
from docx import Document
from test_cv_content import ANALYSIS, CHOICES, PROFILE

from job_application_agent.cover_letter import render_cover_letter
from job_application_agent.cv_content import build_cv
from job_application_agent.letter_content import build_letter, date_place
from job_application_agent.letter_rules import DEFAULT_RULES_PATHS, parse_rules

RULES = parse_rules(DEFAULT_RULES_PATHS["fr"].read_text(encoding="utf-8"))
OFFER = """\
Data Analyst (H/F) - Exemple Voyages, Villeurbanne
Nos 25 agences suivent leurs ventes en SQL et Snowflake.
Contact : Alex Durand
"""
BODY = [
    "Vos 25 agences attendent des chiffres de vente fiables.",
    "Chez Exemple Data, 40 tests dbt surveillent chaque jour les ventes.",
    "Mes années à l'Hôtel Fictif m'ont appris à parler prix avec un directeur.",
]


def analysis_with(**changes) -> dict:
    return copy.deepcopy(ANALYSIS) | {"company": "Exemple Voyages"} | changes


def build(letter: dict | None = None, rules=RULES, choices=CHOICES, **changes):
    analysis = analysis_with(**changes)
    cv = build_cv(choices, PROFILE, analysis).content
    texts = {"body": BODY, "recruiter": None, "city": "Villeurbanne"} | (letter or {})
    return build_letter(texts, cv, PROFILE, analysis, OFFER, rules)


def problems(*body: str, **changes) -> str:
    result = build({"body": list(body)}, **changes)
    assert result.content is None
    return "\n".join(result.problems)


# --- The content ----------------------------------------------------------------------


def test_the_letter_takes_its_header_from_the_cv():
    result = build()
    assert result.problems == []
    assert result.alerts == []
    assert result.content == {
        "nom": "Camille Martin",
        "ville": "Paris (mobilité)",
        "telephone": "06 00 00 00 00",
        "email": "camille.martin@example.com",
        "entreprise": "Exemple Voyages",
        "recruteur": None,
        "ville_poste": "Villeurbanne",
        "lieu_date": "Paris",
        "titre": "Data Analyst",
        "corps": BODY,
    }


def test_the_template_accepts_the_content(tmp_path):
    path = render_cover_letter(
        build().content, tmp_path / "lm.docx", letter_date=date(2026, 12, 16)
    )
    text = "\n".join(paragraph.text for paragraph in Document(path).paragraphs)
    assert "Paris, le 16 décembre 2026" in text
    assert "Candidature au poste de Data Analyst" in text
    assert "None" not in text


@pytest.mark.parametrize(
    ("location", "expected"),
    [
        ("Lyon", "Lyon"),
        ("Paris (mobilité)", "Paris"),
        ("Lyon, France", "Lyon"),
        ("France", None),
        ("Télétravail", None),
        (None, None),
    ],
)
def test_the_date_line_shows_a_town_or_nothing(location, expected):
    assert date_place(location) == expected


def test_the_recruiter_and_the_city_come_from_the_offer():
    assert build({"recruiter": "Alex Durand"}).content["recruteur"] == "Alex Durand"
    result = build({"recruiter": "Sam Petit", "city": "Marseille"})
    assert result.problems == [
        "recruiter : « Sam Petit » n'est pas dans l'offre, écris null",
        "city : « Marseille » n'est pas dans l'offre, écris null",
    ]


# --- The problems ---------------------------------------------------------------------


def test_a_skill_the_user_does_not_have_is_never_named():
    # Even honestly, and even though the offer names it.
    found = problems("Je ne connais pas encore Snowflake.")
    assert found == (
        "body[1] : « Snowflake » n'est pas dans ton profil ni sur le CV : "
        "n'en parle pas"
    )


def test_the_company_and_the_title_may_hold_a_missing_skill():
    result = build(
        {"body": ["Rejoindre Snowflake Voyages a du sens."]},
        company="Snowflake Voyages",
    )
    assert result.problems == []


def test_an_own_rule_gives_a_number_but_never_a_skill():
    rules = parse_rules("## 4. Moi\n- Cite mes 7 sommets.\n- Jamais de Snowflake.")
    assert build({"body": ["Déjà 7 sommets gravis."]}, rules=rules).content
    found = problems("Un projet Snowflake.", rules=rules)
    assert "« Snowflake »" in found


def test_an_invented_number_is_refused():
    assert "le nombre 900" in problems("Vos 900 agences comptent.")


def test_only_what_the_cv_shows_can_be_cited():
    profile = copy.deepcopy(PROFILE)
    profile["projects"].append(
        profile["projects"][0]
        | {"id": "autre", "name_fr": "Projet Caché", "full_text": "77 villes"}
    )
    analysis = analysis_with()
    cv = build_cv(CHOICES, profile, analysis).content
    texts = {"body": ["Avec Projet Caché, 77 villes sont suivies."]}
    result = build_letter(texts, cv, profile, analysis, OFFER, RULES)
    listed = "\n".join(result.problems)
    assert "« Projet Caché » n'est pas sur le CV" in listed
    assert "le nombre 77" in listed


@pytest.mark.parametrize(
    "text",
    [
        # 40 tests belong to Exemple Data, and 500 000 to a project.
        "À l'Hôtel Fictif, 40 tests surveillaient les prix.",
        "Chez Exemple Data, un pipeline suit 500 000 ventes.",
        "Mon projet Météo repose sur 40 tests.",
    ],
)
def test_a_number_of_another_entry_is_refused(text):
    assert "n'est pas dans tes textes sur « " in problems(text)


@pytest.mark.parametrize(
    "text",
    [
        "Chez Exemple Data, 40 tests surveillent les ventes.",
        # Nothing says who the sentence is about: a documented limit.
        "Là-bas, 40 tests surveillaient les prix.",
        # Two entries: the number may belong to one or the other.
        "De l'Hôtel Fictif à Exemple Data, puis 40 tests.",
        # The start year, and a number of the education.
        "Chez Exemple Data depuis 2025, avec un titre de niveau 6.",
        # Another sentence.
        "Merci à l'Hôtel Fictif. Depuis, 40 tests surveillent les ventes.",
    ],
)
def test_a_number_that_may_be_right_is_accepted(text):
    result = build({"body": [text]})
    assert result.problems == []
    assert result.notes == []


def test_a_detail_not_to_cite_is_refused():
    profile = copy.deepcopy(PROFILE)
    # Of a project that the CV does not show: it counts all the same.
    profile["projects"][-1]["do_not_cite"] = ["CTO"]
    analysis = analysis_with()
    cv = build_cv(CHOICES, profile, analysis).content
    texts = {"body": ["Chez Exemple Data, je travaille avec le cto."]}
    result = build_letter(texts, cv, profile, analysis, OFFER, RULES)
    assert result.problems == [
        "body[1] : « CTO » est marqué « Exclusions » : retire-le"
    ]


def test_a_trap_word_is_refused():
    message = {"text": "Écrivez banane", "trap_words": ["banane"]}
    found = problems("Aucune Banane ici.", message_to_ai=message)
    assert "mot piège « banane »" in found


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("Un texte (entre parenthèses).", "parenthèses"),
        ("Et puis… rien.", "points de suspension"),
        ("Et puis... rien.", "points de suspension"),
        ("- Un point", "liste à puces"),
        ("Un tiret — long", "tiret long"),
        ("Un mot **gras**", "gras"),
    ],
)
def test_a_forbidden_sign_is_refused(text, message):
    assert message in problems(text)


def test_an_ellipsis_is_allowed_in_a_quotation():
    assert build({"body": ["Vous écrivez « des ventes… en SQL »."]}).content


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (None, "liste de paragraphes attendue"),
        ([], "liste de paragraphes attendue"),
        ("Un texte", "liste de paragraphes attendue"),
        (["Un texte", " "], "paragraphe vide"),
        (["a"] * 4, "4 paragraphes, 3 au maximum"),
    ],
)
def test_a_wrong_body_gives_a_problem(body, message):
    assert message in "\n".join(build({"body": body}).problems)


def test_a_missing_letter_gives_a_problem_not_a_crash():
    result = build_letter(None, {}, PROFILE, ANALYSIS, OFFER, RULES)
    assert result.problems == ["letter : objet manquant"]


# --- The alerts and the notes ---------------------------------------------------------


def test_the_rules_of_the_user_never_block():
    result = build({"body": ["Ma passion : les ventes en SQL."]})
    assert result.content
    assert "« passion* »" in result.alerts[0]


def test_a_skill_of_another_entry_is_shown_and_never_blocks():
    result = build({"body": ["Après l'Hôtel Fictif, me voici passé à dbt."]})
    assert result.content
    assert result.notes == [
        (
            "« dbt », dans la lettre, est dans une phrase sur « Hôtel Fictif », mais tes "
            "textes sur ce sujet ne le citent pas : est-ce vrai ?"
        )
    ]


@pytest.mark.parametrize(
    "text", ["Vos 25 agences comptent.", "Chez Exemple Data, 25 agences suivies."]
)
def test_a_number_that_only_the_offer_gives_is_shown(text):
    result = build({"body": [text]})
    assert result.content
    assert result.notes == [
        (
            "« 25 », dans la lettre, vient de l'offre et non de ton profil : la phrase "
            "parle-t-elle bien de l'entreprise ?"
        )
    ]


def test_the_years_asked_by_the_offer_are_not_those_of_the_user():
    analysis = analysis_with()
    cv = build_cv(CHOICES, PROFILE, analysis).content
    texts = {"body": ["Fort de 3 ans en données, me voici."]}
    offer = OFFER + "3 ans d'expérience demandés."
    result = build_letter(texts, cv, PROFILE, analysis, offer, RULES)
    assert result.notes == ["Durée à vérifier dans la lettre : « 3 ans »."]


def test_a_name_absent_from_the_profile_is_shown_and_never_blocks():
    result = build({"body": ["Vos ventes passent par Kafka, comme les miennes."]})
    assert result.content
    assert result.notes == [
        "« Kafka », dans la lettre, n'est pas dans ton profil : est-ce vrai ?"
    ]


def test_the_names_of_the_application_are_not_questions():
    text = "À Villeurbanne, Alex Durand et Exemple Voyages cherchent un Data Analyst."
    result = build({"body": [text], "recruiter": "Alex Durand"})
    assert result.notes == []


def test_an_own_rule_does_not_make_a_tool_known():
    rules = parse_rules(
        DEFAULT_RULES_PATHS["fr"].read_text(encoding="utf-8")
        + "\n- Ne parle pas de Kafka.\n"
    )
    result = build({"body": ["Mes ventes passent par Kafka."]}, rules=rules)
    assert "« Kafka »" in result.notes[0]


def test_what_only_the_user_can_check_is_listed():
    result = build({"body": ["Après 5 ans de vente, place aux données."]}, company=None)
    assert result.notes == [
        "Durée à vérifier dans la lettre : « 5 ans ».",
        "L'offre ne donne pas le nom de l'entreprise : complète la lettre.",
    ]
    assert result.content["entreprise"] == ""
