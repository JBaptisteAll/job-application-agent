"""The archive reader must stay free of any AI call (issue #21).

The archive is read and cleaned by plain code, so the result is the same on
every run and no personal data leaves the computer at this step. This test
reads the imports of the modules and only accepts the standard library
modules listed below. Any other import, such as an AI client, fails the test.
"""

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).parents[1] / "src" / "job_application_agent"

ALLOWED_IMPORTS = {"csv", "html", "io", "pathlib", "re", "zipfile"}


def imported_modules(path: Path) -> set[str]:
    """Return the top-level names of every module imported by `path`."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module.split(".")[0])
    return modules


@pytest.mark.parametrize("module", ["archive.py", "cleaning.py"])
def test_module_imports_only_the_standard_library(module):
    assert imported_modules(SRC / module) <= ALLOWED_IMPORTS
