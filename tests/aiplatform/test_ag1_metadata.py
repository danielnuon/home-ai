"""The suggestion store reads no record with a wrong field (queue task ag1)."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from aiplatform.aivault.changes import Edit
from aiplatform.aivault.suggestions import Suggestion, SuggestionError, every, load, save
from aiplatform.tool_server.identity import DataClass

SUG_ID = "sug-20250102-030405-abcdef"


def _suggestion(cls: DataClass = DataClass.INTERNAL) -> Suggestion:
    """A suggestion with every field that can be set."""
    return Suggestion(
        id=SUG_ID,
        at="2025-01-02T03:04:05+00:00",
        cls=cls,
        kind="note.edit",
        rel="notes/a.md",
        digest="a" * 64,
        title="Edit note",
        did="Edited note",
        why="x" * 240,
        edits=(Edit("notes/a.md", "old", "new"),),
        state="asked",
        moved="2025-01-03T00:00:00+00:00",
        approval="approval-1",
    )


@pytest.fixture
def record(tmp_path: Path) -> Path:
    """The file of a good record, which the store reads."""
    (tmp_path / "_system").mkdir(mode=0o700)
    save(tmp_path, _suggestion())
    assert load(tmp_path, SUG_ID) == _suggestion()
    return tmp_path / "_system" / "suggestions" / f"{SUG_ID}.json"


def _unreadable(root: Path, record: Path) -> None:
    """The record is refused with the fixed sentence, left out of the list and not touched."""
    before = record.read_bytes()
    with pytest.raises(SuggestionError) as caught:
        load(root, SUG_ID)
    assert str(caught.value) == "That suggestion can't be read."
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__ is True
    assert every(root) == []
    assert record.read_bytes() == before


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("version", 2),
        ("version", True),
        ("version", 1.0),
        ("version", "1"),
        ("id", "sug-20250102-030405-abcdee"),
        ("cls", "INTERNAL"),
        ("cls", "secret"),
        ("kind", "note.delete"),
        ("state", "approved"),
        ("digest", "a" * 63),
        ("digest", "g" * 64),
        ("digest", "A" * 64),
        ("digest", "a" * 64 + "\n"),
        ("at", "2025-01-02T03:04:05"),
        ("at", "2025-01-02T03:04:05+01:00"),
        ("at", "2025-01-02T03:04:05.5+00:00"),
        ("at", "2025-02-30T03:04:05+00:00"),
        ("at", ""),
        ("moved", "2025-02-30T00:00:00+00:00"),
        ("moved", None),
        ("why", "x" * 241),
        ("title", 5),
        ("title", "\udcff"),
        ("rel", "../a.md"),
        ("rel", "documents/a.md"),
        ("rel", "notes/a.txt"),
        ("edits", {}),
        ("edits", None),
        ("extra", "value"),
    ],
)
def test_one_wrong_field(tmp_path: Path, record: Path, field: str, value: object) -> None:
    """A good record with one field changed or added."""
    data = json.loads(record.read_text())
    record.write_text(json.dumps(data | {field: value}))
    _unreadable(tmp_path, record)


@pytest.mark.parametrize("field", ["version", "id", "cls", "edits", "moved", "problem"])
def test_one_missing_field(tmp_path: Path, record: Path, field: str) -> None:
    """A good record without one of its fields."""
    data = json.loads(record.read_text())
    del data[field]
    record.write_text(json.dumps(data))
    _unreadable(tmp_path, record)


@pytest.mark.parametrize("text", ["[]", "1", "", "[" * 100_000])
def test_not_an_object(tmp_path: Path, record: Path, text: str) -> None:
    """A file with something else in it, also when it is nested too deep."""
    record.write_text(text)
    _unreadable(tmp_path, record)


def test_repeated_field(tmp_path: Path, record: Path) -> None:
    """A field given twice, even with the same value."""
    record.write_text('{"kind": "note.edit", ' + record.read_text()[1:])
    _unreadable(tmp_path, record)


def test_restricted_record(tmp_path: Path) -> None:
    """The class is stored in lower case and read back, for restricted notes too."""
    (tmp_path / "_system").mkdir(mode=0o700)
    item = _suggestion(DataClass.RESTRICTED)
    save(tmp_path, item)
    [path] = (tmp_path / "_system" / "suggestions").iterdir()
    assert json.loads(path.read_text())["cls"] == "restricted"
    assert load(tmp_path, SUG_ID) == item


@pytest.mark.parametrize("mode", [0o720, 0o702])
def test_open_system_folder(tmp_path: Path, record: Path, mode: int) -> None:
    """Nothing is read or written when another account can change ``_system``."""
    record.parent.parent.chmod(mode)
    with pytest.raises(SuggestionError, match=r"^The suggestion couldn't be saved\.$"):
        save(tmp_path, _suggestion())
    _unreadable(tmp_path, record)


@pytest.mark.parametrize("mode", [0o710, 0o704])
def test_open_records_folder(tmp_path: Path, record: Path, mode: int) -> None:
    """Nothing is read or written when another account can look into the folder."""
    record.parent.chmod(mode)
    with pytest.raises(SuggestionError, match=r"^The suggestion couldn't be saved\.$"):
        save(tmp_path, _suggestion())
    _unreadable(tmp_path, record)


@pytest.mark.parametrize(
    ("kind", "edit"),
    [
        ("note.edit", Edit("notes/b.md", "old", "new")),
        ("note.done", Edit("notes/b.md", "old", "new")),
        ("note.edit", Edit("notes/a.md", None, "new")),
        ("note.create", Edit("notes/a.md", "old", "new")),
    ],
)
def test_edit_of_another_kind_or_note(tmp_path: Path, record: Path, kind: str, edit: Edit) -> None:
    """The title and the kind must fit the change, or an approval could cover another one."""
    with pytest.raises(SuggestionError, match=r"^The suggestion couldn't be saved\.$"):
        save(tmp_path, replace(_suggestion(), kind=kind, edits=(edit,)))
    data = json.loads(record.read_text()) | {"kind": kind}
    data["edits"] = [{"rel": edit.rel, "before": edit.before, "after": edit.after}]
    record.write_text(json.dumps(data))
    _unreadable(tmp_path, record)
