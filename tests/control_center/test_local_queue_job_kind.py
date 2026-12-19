"""Tests for the job kind and persona of each task in parse_export."""

from control_center.backends.local_queue import parse_export
from tests.control_center.test_local_queue import NOW, export


def test_valid_jobs_come_through_unchanged() -> None:
    """Job "draft", "triage" and "summarize" come through unchanged."""
    for job in ("draft", "triage", "summarize"):
        data = export()
        data["tasks"][0]["job"] = job
        task = parse_export(data, NOW).tasks[0]
        assert task.job == job


def test_missing_job_defaults_to_code() -> None:
    """A task with no job key reads as "code"."""
    data = export()
    task = parse_export(data, NOW).tasks[0]
    assert task.job == "code"


def test_unknown_job_defaults_to_code() -> None:
    """An unknown job ("deploy"), a non-string (3) and None each read as "code"."""
    for job in ("deploy", 3, None):
        data = export()
        data["tasks"][0]["job"] = job
        task = parse_export(data, NOW).tasks[0]
        assert task.job == "code"


def test_valid_persona_comes_through_unchanged() -> None:
    """A valid persona id comes through unchanged."""
    data = export()
    data["tasks"][0]["persona"] = "arc-1-blueprint"
    task = parse_export(data, NOW).tasks[0]
    assert task.persona == "arc-1-blueprint"


def test_invalid_personas_read_as_none() -> None:
    """A persona with capitals, a space, a slash or "../x", and a 65-char id each read as None."""
    for persona in ("Arc-1-Blueprint", "arc blueprint", "arc/1", "../x", "1" + "a" * 64):
        data = export()
        data["tasks"][0]["persona"] = persona
        task = parse_export(data, NOW).tasks[0]
        assert task.persona is None


def test_missing_persona_defaults_to_none() -> None:
    """A task with no persona key reads as None."""
    data = export()
    task = parse_export(data, NOW).tasks[0]
    assert task.persona is None
