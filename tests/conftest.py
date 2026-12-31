"""Shared by every test."""

import pytest

from job_application_agent.language import set_language


@pytest.fixture(autouse=True)
def french_interface():
    """A test that chooses English never changes the next one."""
    set_language("fr")
    yield
    set_language("fr")
