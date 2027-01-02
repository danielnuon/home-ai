"""Suggested edits: note.done and note.file behaviour against the real fixture."""

from datetime import UTC, datetime

from aiplatform.aivault import filing
from aiplatform.aivault.changes import Edit
from aiplatform.aivault.suggested_edits import EditError
from aiplatform.aivault.suggested_edits import build as se_build
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import class_dir
from tests.aiplatform.test_aivault_service import vault  # noqa: F401


def _snap(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def _note(nt, area, title, **e):
    lines = [f"type: {nt}", f"area: {area}"] + [f"{k}: {v}" for k, v in e.items()]
    return "---\n" + "\n".join(lines) + f"\n---\n\n# {title}\n\nBody of {title}.\n"


NOW = datetime(2026, 12, 23, 14, 0, tzinfo=UTC)


def test_note_done_roof(vault):  # noqa: F811
    """note.done on the fixture's Roof note gives one edit swapping active to done."""
    before = _snap(vault.root)
    rel = "projects/roof.md"
    result = se_build(vault.root, DataClass.INTERNAL, "note.done", rel, {}, now=NOW)
    after = _snap(vault.root)
    assert before == after
    assert len(result.edits) == 1
    edit = result.edits[0]
    assert isinstance(edit, Edit) and edit.rel == rel
    assert edit.before is not None and edit.after is not None
    assert "status: active" in edit.before and "status: done" in edit.after
    assert edit.before != edit.after
    assert result.title == 'Mark "Roof" done'
    assert result.did == 'Marked "Roof" done'


def test_note_done_repeats(vault):  # noqa: F811
    """A note with repeat: monthly raises EditError from note.done."""
    rel = "projects/gutter.md"
    vault.root.joinpath(class_dir(vault.root, DataClass.INTERNAL), rel).write_text(
        _note("task", "home-yard", "Gutter", repeat="monthly")
    )
    before = _snap(vault.root)
    try:
        se_build(vault.root, DataClass.INTERNAL, "note.done", rel, {}, now=NOW)
    except EditError as exc:
        assert str(exc) == "That note repeats, so mark it done yourself."
    else:
        raise AssertionError("Expected EditError")
    assert _snap(vault.root) == before


def test_note_done_done_and_dropped(vault):  # noqa: F811
    """Already done and dropped notes are refused by note.done."""
    for status in ("done", "dropped"):
        rel = f"projects/{status}-task.md"
        vault.root.joinpath(class_dir(vault.root, DataClass.INTERNAL), rel).write_text(
            _note("task", "home-yard", f"{status.title()} Task", status=status)
        )
        try:
            se_build(vault.root, DataClass.INTERNAL, "note.done", rel, {}, now=NOW)
        except EditError:
            pass
        else:
            raise AssertionError(f"Expected EditError for {status}")


def test_note_file_garden(vault):  # noqa: F811
    """note.file on a Garden capture returns two edits matching filing.filing_edits."""
    cap_rel = "captures/2026-12-23-garden-a1b2c3.md"
    vault.root.joinpath(class_dir(vault.root, DataClass.INTERNAL), cap_rel).write_text(
        _note("note", "home-yard", "Garden")
    )
    rel = cap_rel
    result = se_build(
        vault.root,
        DataClass.INTERNAL,
        "note.file",
        rel,
        {"type": "task", "area": "home-yard"},
        now=NOW,
    )
    expected = filing.filing_edits(
        vault.root, DataClass.INTERNAL, rel, "task", "home-yard", "2027-01-01"
    )
    assert len(result.edits) == 2
    assert result.edits[0].rel == expected[0].rel and result.edits[0].after == expected[0].after
    assert result.edits[1].rel == expected[1].rel and result.edits[1].before == expected[1].before


def test_note_file_project_refused(vault):  # noqa: F811
    """note.file with a project path as rel raises EditError."""
    rel = "projects/roof.md"
    try:
        se_build(
            vault.root,
            DataClass.INTERNAL,
            "note.file",
            rel,
            {"type": "note", "area": "home-yard"},
            now=NOW,
        )
    except EditError:
        pass
    else:
        raise AssertionError("Expected EditError")
