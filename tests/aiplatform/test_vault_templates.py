"""Tests that vault template files parse correctly (spec v2 section 7.1/7.2)."""

from pathlib import Path

import pytest

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.notes import TYPES, parse_note

TEMPLATES = Path(__file__).resolve().parents[2] / "config" / "vault" / "templates"


def test_templates_folder_has_exactly_one_per_type() -> None:
    """The folder holds exactly one <type>.md per entry of TYPES and nothing else."""
    files = {f.name for f in TEMPLATES.iterdir() if f.is_file()}
    expected = {f"{t}.md" for t in TYPES}
    assert files == expected


@pytest.mark.parametrize("t", TYPES)
def test_parse_note_type_and_title(t: str) -> None:
    """parse_note gives note.type == t and note.title == 'New ' + t."""
    text = (TEMPLATES / f"{t}.md").read_text()
    note = parse_note(text, rel=f"{t}.md", cls=DataClass.INTERNAL)
    assert note.type == t
    assert note.title == f"New {t}"


@pytest.mark.parametrize("t", ("project", "task"))
def test_project_task_have_first_step(t: str) -> None:
    """Project and task have exactly one open checklist task 'First step'."""
    text = (TEMPLATES / f"{t}.md").read_text()
    note = parse_note(text, rel=f"{t}.md", cls=DataClass.INTERNAL)
    open_tasks = [tk for tk in note.tasks if not tk.done]
    assert len(open_tasks) == 1
    assert open_tasks[0].text == "First step"


def test_obligation_fields() -> None:
    """Obligation has lead_days == 14 and repeat == 'FREQ=YEARLY'."""
    text = (TEMPLATES / "obligation.md").read_text()
    note = parse_note(text, rel="obligation.md", cls=DataClass.INTERNAL)
    assert note.lead_days == 14
    assert note.repeat == "FREQ=YEARLY"


def test_idea_status() -> None:
    """Idea has status someday."""
    text = (TEMPLATES / "idea.md").read_text()
    note = parse_note(text, rel="idea.md", cls=DataClass.INTERNAL)
    assert note.status == "someday"


def test_templates_under_2000_bytes_and_end_with_newline() -> None:
    """Every file is under 2000 bytes and ends with a newline."""
    for f in TEMPLATES.iterdir():
        if f.is_file():
            data = f.read_bytes()
            assert len(data) < 2000, f"{f.name} exceeds 2000 bytes"
            assert data.endswith(b"\n"), f"{f.name} does not end with newline"
