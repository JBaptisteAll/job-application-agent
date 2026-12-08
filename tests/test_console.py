"""Tests for the UTF-8 output of the commands (issue #73)."""

import io
import sys

import pytest

from job_application_agent import (
    init_profile,
    onboarding_answers,
    readiness,
    text_checks,
    write_profile,
)
from job_application_agent.console import use_utf8_output


def windows_pipe() -> io.TextIOWrapper:
    """An output read by another program on Windows, in the system code page."""
    return io.TextIOWrapper(io.BytesIO(), encoding="cp1252")


def test_accents_are_written_in_utf8(monkeypatch):
    stdout, stderr = windows_pipe(), windows_pipe()
    monkeypatch.setattr(sys, "stdout", stdout)
    monkeypatch.setattr(sys, "stderr", stderr)
    use_utf8_output()
    print("expérience → Île-de-France")
    print("Réponses à redemander", file=sys.stderr)
    stdout.flush()
    stderr.flush()
    # Lines are compared without their end: Windows writes `\r\n`, Linux `\n`.
    out = stdout.buffer.getvalue().decode("utf-8").splitlines()
    err = stderr.buffer.getvalue().decode("utf-8").splitlines()
    assert out == ["expérience → Île-de-France"]
    assert err == ["Réponses à redemander"]


def test_a_stream_that_cannot_change_is_left_as_it_is(monkeypatch):
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stream)
    use_utf8_output()
    print("expérience")
    assert stream.getvalue().splitlines() == ["expérience"]


@pytest.mark.parametrize(
    "module", [init_profile, onboarding_answers, readiness, text_checks, write_profile]
)
def test_every_command_writes_in_utf8(module, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    stdout, stderr = windows_pipe(), windows_pipe()
    monkeypatch.setattr(sys, "stdout", stdout)
    monkeypatch.setattr(sys, "stderr", stderr)
    module.main([])
    assert sys.stdout.encoding == "utf-8"
    assert sys.stderr.encoding == "utf-8"
