"""The README and the user guide, in English and in French (issue #35).

Both versions must say the same thing, and no link may lead nowhere: a new user
has nothing else to rely on.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
DOCS = ROOT / "docs"
# The same page in both languages: English first, then French.
PAGES = {
    "readme": (ROOT / "README.md", ROOT / "README.fr.md"),
    "guide": (DOCS / "guide.md", DOCS / "guide.fr.md"),
}
FILES = [path for pair in PAGES.values() for path in pair]
OTHERS = [
    ROOT / "CONTRIBUTING.md",
    ROOT / "user_data" / "README.md",
    ROOT / "user_data" / "linkedin_export" / "README.md",
    ROOT / "user_data" / "cover_letters" / "README.md",
]

CODE_BLOCK = re.compile(r"^ *```.*?^ *```$", re.DOTALL | re.MULTILINE)
HEADING = re.compile(r"^(#+) (.+)$", re.MULTILINE)
LINK = re.compile(r"\]\(([^)\s]+)\)")
SKILL = re.compile(r"/(?:init-profil|candidature|update-profil)\b")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def headings(text: str) -> list[tuple[str, str]]:
    """The level and the title of each heading, without the code blocks."""
    return HEADING.findall(CODE_BLOCK.sub("", text))


def anchor(title: str) -> str:
    """The address that GitHub gives to a heading."""
    return re.sub(r"[^\w\- ]", "", title.strip().lower()).replace(" ", "-")


def commands(text: str) -> list[str]:
    """The commands of the code blocks, without the names that differ."""
    lines = [
        line.strip()
        for block in CODE_BLOCK.findall(text)
        for line in block.splitlines()
    ]
    kept = [line for line in lines if line and not line.startswith("```")]
    renamed = [line.replace("essai-camille", "camille-trial") for line in kept]
    return [line.replace("exemple-sante", "exemple-energy") for line in renamed]


@pytest.mark.parametrize("page", PAGES)
def test_both_versions_have_the_same_parts(page):
    english, french = ([level for level, _ in headings(read(p))] for p in PAGES[page])
    assert english == french


@pytest.mark.parametrize("page", PAGES)
def test_both_versions_give_the_same_commands(page):
    english, french = (commands(read(path)) for path in PAGES[page])
    assert english == french


@pytest.mark.parametrize("page", PAGES)
def test_both_versions_have_as_many_table_rows(page):
    english, french = (read(path).count("\n|") for path in PAGES[page])
    assert english == french


def leads_somewhere(link: str, path: Path) -> bool:
    """True when the file of a local link exists, and its heading too."""
    name, _, part = link.partition("#")
    target = (path.parent / name).resolve() if name else path
    if not target.is_file():
        return False
    return not part or part in {anchor(title) for _, title in headings(read(target))}


def name_of(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


@pytest.mark.parametrize("path", [*FILES, *OTHERS], ids=name_of)
def test_every_local_link_leads_somewhere(path):
    local = [link for link in LINK.findall(read(path)) if "://" not in link]
    assert [link for link in local if not leads_somewhere(link, path)] == []


@pytest.mark.parametrize("path", FILES, ids=name_of)
def test_every_command_exists(path):
    text = read(path)
    declared = read(ROOT / "pyproject.toml")
    for name in set(re.findall(r"uv run ([a-z-]+)", text)):
        assert f"\n{name} = " in declared, name
    skills = {found.lstrip("/") for found in SKILL.findall(text)}
    assert skills == {"init-profil", "candidature", "update-profil"}
    for name in skills:
        assert (ROOT / ".claude" / "skills" / name / "SKILL.md").is_file(), name


def test_every_image_is_used():
    used = {link for path in FILES for link in LINK.findall(read(path))}
    images = {name_of(path) for path in (DOCS / "images").iterdir()}
    assert images <= used
