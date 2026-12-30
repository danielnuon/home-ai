"""Tests for suggestions metadata validation (queue task ag1)."""

import json
import stat
from pathlib import Path

import pytest

from aiplatform.aivault.changes import Edit
from aiplatform.aivault.suggestions import Suggestion, SuggestionError, save
from aiplatform.tool_server.identity import DataClass

SUG_ID = "sug-20250102-030405-abcdef"
FAKE_DIGEST = "a" * 64
SUGGESTION = Suggestion(
    id=SUG_ID,
    at="2025-01-02T03:04:05+00:00",
    cls=DataClass.INTERNAL,
    kind="note.edit",
    rel="notes/a.md",
    digest=FAKE_DIGEST,
    title="Edit note",
    did="Edited note",
    why="One correction",
    edits=(Edit("notes/a.md", "old", "new"),),
)


def _setup_system(tmp_path: Path) -> Path:
    """Create the _system folder with 0o700 permissions."""
    system = tmp_path / "_system"
    system.mkdir(mode=0o700)
    return system


def _write_json(tmp_path: Path, data: dict) -> Path:
    """Write *data* as JSON under _system/suggestions/<id>.json."""
    suggestions_dir = tmp_path / "_system" / "suggestions"
    suggestions_dir.mkdir(mode=0o700)
    path = suggestions_dir / f"{data['id']}.json"
    path.write_text(json.dumps(data, ensure_ascii=True), encoding="utf-8")
    return path


def test_successful_save(tmp_path: Path) -> None:
    """Save a valid suggestion and verify the JSON file."""
    system = _setup_system(tmp_path)
    save(system, SUGGESTION)
    suggestions_dir = system / "suggestions"
    assert suggestions_dir.is_dir()
    file_path = suggestions_dir / f"{SUG_ID}.json"
    assert file_path.is_file()
    raw = file_path.read_bytes()
    data = json.loads(raw)
    assert data["id"] == SUG_ID
    assert data["cls"] == "internal"
    assert data["version"] == 1


def test_load_rejects_uppercase_cls(tmp_path: Path) -> None:
    """A cls of 'RESTRICTED' must be rejected."""
    system = _setup_system(tmp_path)
    data = {
        "id": SUG_ID,
        "cls": "RESTRICTED",
        "version": 1,
        "at": "2025-01-02T03:04:05+00:00",
        "kind": "note.edit",
        "rel": "notes/a.md",
        "digest": FAKE_DIGEST,
        "title": "Edit note",
        "did": "Edited note",
        "why": "One correction",
        "edits": [{"rel": "notes/a.md", "before": "old", "after": "new"}],
    }
    _write_json(tmp_path, data)
    with pytest.raises(SuggestionError) as exc:
        from aiplatform.aivault.suggestions import load

        load(system, SUG_ID)
    assert str(exc.value) == "That suggestion can't be read."


def test_load_rejects_non_bool_version(tmp_path: Path) -> None:
    """A version of True must be rejected."""
    system = _setup_system(tmp_path)
    data = {
        "id": SUG_ID,
        "cls": "internal",
        "version": True,
        "at": "2025-01-02T03:04:05+00:00",
        "kind": "note.edit",
        "rel": "notes/a.md",
        "digest": FAKE_DIGEST,
        "title": "Edit note",
        "did": "Edited note",
        "why": "One correction",
        "edits": [{"rel": "notes/a.md", "before": "old", "after": "new"}],
    }
    _write_json(tmp_path, data)
    from aiplatform.aivault.suggestions import load

    with pytest.raises(SuggestionError) as exc:
        load(system, SUG_ID)
    assert str(exc.value) == "That suggestion can't be read."


def test_load_rejects_short_digest(tmp_path: Path) -> None:
    """A digest shorter than 64 hex chars must be rejected."""
    system = _setup_system(tmp_path)
    data = {
        "id": SUG_ID,
        "cls": "internal",
        "version": 1,
        "at": "2025-01-02T03:04:05+00:00",
        "kind": "note.edit",
        "rel": "notes/a.md",
        "digest": "aabb",
        "title": "Edit note",
        "did": "Edited note",
        "why": "One correction",
        "edits": [{"rel": "notes/a.md", "before": "old", "after": "new"}],
    }
    _write_json(tmp_path, data)
    from aiplatform.aivault.suggestions import load

    with pytest.raises(SuggestionError) as exc:
        load(system, SUG_ID)
    assert str(exc.value) == "That suggestion can't be read."


def test_load_rejects_nonhex_digest(tmp_path: Path) -> None:
    """A digest containing non-hex characters must be rejected."""
    system = _setup_system(tmp_path)
    data = {
        "id": SUG_ID,
        "cls": "internal",
        "version": 1,
        "at": "2025-01-02T03:04:05+00:00",
        "kind": "note.edit",
        "rel": "notes/a.md",
        "digest": "gg" * 32,
        "title": "Edit note",
        "did": "Edited note",
        "why": "One correction",
        "edits": [{"rel": "notes/a.md", "before": "old", "after": "new"}],
    }
    _write_json(tmp_path, data)
    from aiplatform.aivault.suggestions import load

    with pytest.raises(SuggestionError) as exc:
        load(system, SUG_ID)
    assert str(exc.value) == "That suggestion can't be read."


def test_load_rejects_naive_at(tmp_path: Path) -> None:
    """An at without timezone must be rejected."""
    system = _setup_system(tmp_path)
    data = {
        "id": SUG_ID,
        "cls": "internal",
        "version": 1,
        "at": "2025-01-02T03:04:05",
        "kind": "note.edit",
        "rel": "notes/a.md",
        "digest": FAKE_DIGEST,
        "title": "Edit note",
        "did": "Edited note",
        "why": "One correction",
        "edits": [{"rel": "notes/a.md", "before": "old", "after": "new"}],
    }
    _write_json(tmp_path, data)
    from aiplatform.aivault.suggestions import load

    with pytest.raises(SuggestionError) as exc:
        load(system, SUG_ID)
    assert str(exc.value) == "That suggestion can't be read."


def test_load_rejects_nonutc_at(tmp_path: Path) -> None:
    """An at with a non-UTC offset must be rejected."""
    system = _setup_system(tmp_path)
    data = {
        "id": SUG_ID,
        "cls": "internal",
        "version": 1,
        "at": "2025-01-02T03:04:05+01:00",
        "kind": "note.edit",
        "rel": "notes/a.md",
        "digest": FAKE_DIGEST,
        "title": "Edit note",
        "did": "Edited note",
        "why": "One correction",
        "edits": [{"rel": "notes/a.md", "before": "old", "after": "new"}],
    }
    _write_json(tmp_path, data)
    from aiplatform.aivault.suggestions import load

    with pytest.raises(SuggestionError) as exc:
        load(system, SUG_ID)
    assert str(exc.value) == "That suggestion can't be read."


def test_load_rejects_impossible_moved(tmp_path: Path) -> None:
    """A moved date with an impossible day must be rejected."""
    system = _setup_system(tmp_path)
    data = {
        "id": SUG_ID,
        "cls": "internal",
        "version": 1,
        "at": "2025-01-02T03:04:05+00:00",
        "kind": "note.edit",
        "rel": "notes/a.md",
        "digest": FAKE_DIGEST,
        "title": "Edit note",
        "did": "Edited note",
        "why": "One correction",
        "edits": [{"rel": "notes/a.md", "before": "old", "after": "new"}],
        "moved": "2025-02-30T00:00:00+00:00",
    }
    _write_json(tmp_path, data)
    from aiplatform.aivault.suggestions import load

    with pytest.raises(SuggestionError) as exc:
        load(system, SUG_ID)
    assert str(exc.value) == "That suggestion can't be read."


def test_load_rejects_why_too_long(tmp_path: Path) -> None:
    """A why of 241 characters must be rejected."""
    system = _setup_system(tmp_path)
    data = {
        "id": SUG_ID,
        "cls": "internal",
        "version": 1,
        "at": "2025-01-02T03:04:05+00:00",
        "kind": "note.edit",
        "rel": "notes/a.md",
        "digest": FAKE_DIGEST,
        "title": "Edit note",
        "did": "Edited note",
        "why": "x" * 241,
        "edits": [{"rel": "notes/a.md", "before": "old", "after": "new"}],
    }
    _write_json(tmp_path, data)
    from aiplatform.aivault.suggestions import load

    with pytest.raises(SuggestionError) as exc:
        load(system, SUG_ID)
    assert str(exc.value) == "That suggestion can't be read."


def test_load_rejects_title_surrogate(tmp_path: Path) -> None:
    """A title containing an escaped lone surrogate must be rejected."""
    system = _setup_system(tmp_path)
    surrogate = "\udcff"
    data = {
        "id": SUG_ID,
        "cls": "internal",
        "version": 1,
        "at": "2025-01-02T03:04:05+00:00",
        "kind": "note.edit",
        "rel": "notes/a.md",
        "digest": FAKE_DIGEST,
        "title": surrogate,
        "did": "Edited note",
        "why": "One correction",
        "edits": [{"rel": "notes/a.md", "before": "old", "after": "new"}],
    }
    _write_json(tmp_path, data)
    from aiplatform.aivault.suggestions import load

    with pytest.raises(SuggestionError) as exc:
        load(system, SUG_ID)
    assert str(exc.value) == "That suggestion can't be read."


def test_load_rejects_unexpected_top_level_key(tmp_path: Path) -> None:
    """An unexpected top-level key must be rejected."""
    system = _setup_system(tmp_path)
    data = {
        "id": SUG_ID,
        "cls": "internal",
        "version": 1,
        "at": "2025-01-02T03:04:05+00:00",
        "kind": "note.edit",
        "rel": "notes/a.md",
        "digest": FAKE_DIGEST,
        "title": "Edit note",
        "did": "Edited note",
        "why": "One correction",
        "edits": [{"rel": "notes/a.md", "before": "old", "after": "new"}],
        "unexpected_key": "value",
    }
    _write_json(tmp_path, data)
    from aiplatform.aivault.suggestions import load

    with pytest.raises(SuggestionError) as exc:
        load(system, SUG_ID)
    assert str(exc.value) == "That suggestion can't be read."


def test_load_rejects_repeated_json_id_key(tmp_path: Path) -> None:
    """A JSON file with a repeated id key must be rejected."""
    system = _setup_system(tmp_path)
    suggestions_dir = system / "suggestions"
    suggestions_dir.mkdir(mode=0o700)
    file_path = suggestions_dir / f"{SUG_ID}.json"
    raw = (
        '{"id": "sug-20250102-030405-abcdef", "id": "sug-20250102-030405-abcdef", "cls": "internal", "version": 1, "at": "2025-01-02T03:04:05+00:00", "kind": "note.edit", "rel": "notes/a.md", "digest": "'
        + FAKE_DIGEST
        + '", "title": "Edit note", "did": "Edited note", "why": "One correction", "edits": [{"rel": "notes/a.md", "before": "old", "after": "new"}]}'
    )
    file_path.write_text(raw, encoding="utf-8")
    from aiplatform.aivault.suggestions import load

    with pytest.raises(SuggestionError) as exc:
        load(system, SUG_ID)
    assert str(exc.value) == "That suggestion can't be read."


def test_every_returns_empty_for_invalid(tmp_path: Path) -> None:
    """every() returns [] and leaves bytes unchanged for invalid data."""
    system = _setup_system(tmp_path)
    data = {
        "id": SUG_ID,
        "cls": "RESTRICTED",
        "version": 1,
        "at": "2025-01-02T03:04:05+00:00",
        "kind": "note.edit",
        "rel": "notes/a.md",
        "digest": FAKE_DIGEST,
        "title": "Edit note",
        "did": "Edited note",
        "why": "One correction",
        "edits": [{"rel": "notes/a.md", "before": "old", "after": "new"}],
    }
    path = _write_json(tmp_path, data)
    original_bytes = path.read_bytes()
    from aiplatform.aivault.suggestions import every

    result = every(system)
    assert result == []
    assert path.read_bytes() == original_bytes


def test_valid_restricted_control(tmp_path: Path) -> None:
    """A valid lower-case restricted suggestion is accepted."""
    system = _setup_system(tmp_path)
    restricted_sug = Suggestion(
        id=SUG_ID,
        at="2025-01-02T03:04:05+00:00",
        cls=DataClass.RESTRICTED,
        kind="note.edit",
        rel="notes/a.md",
        digest=FAKE_DIGEST,
        title="Edit note",
        did="Edited note",
        why="One correction",
        edits=(Edit("notes/a.md", "old", "new"),),
    )
    save(system, restricted_sug)
    suggestions_dir = system / "suggestions"
    file_path = suggestions_dir / f"{SUG_ID}.json"
    assert file_path.is_file()
    raw = file_path.read_bytes()
    data = json.loads(raw)
    assert data["cls"] == "restricted"


def test_save_creates_folder_with_0o700(tmp_path: Path) -> None:
    """The suggestions folder is created with 0o700 permissions."""
    system = _setup_system(tmp_path)
    save(system, SUGGESTION)
    suggestions_dir = system / "suggestions"
    mode = stat.S_IMODE(suggestions_dir.stat().st_mode)
    assert mode == 0o700
