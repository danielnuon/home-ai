"""Tests for aiplatform.aivault.suggestions save/load/every with hard links, symlinks, and permissions."""

import json
import os
from pathlib import Path

import pytest

import aiplatform.aivault.suggestions as s
from aiplatform.aivault.changes import Edit
from aiplatform.tool_server.identity import DataClass

SUG_ID = "sug-20250102-030405-abcdef"
SUG_AT = "2025-01-02T03:04:05+00:00"
SUG_DIGEST = "a" * 64


def _make_suggestion(
    id: str = SUG_ID,
    at: str = SUG_AT,
    cls=DataClass.INTERNAL,
    kind: str = "note.edit",
    rel: str = "notes/a.md",
    digest: str = SUG_DIGEST,
    title: str = "Edit note",
    did: str = "Edited note",
    why: str = "One correction",
    edits: tuple | None = None,
    state: str = "open",
    moved: str = "",
    approval: str = "",
    change: str = "",
    problem: str = "",
) -> s.Suggestion:
    """Build a synthetic suggestion with defaults."""
    return s.Suggestion(
        id=id,
        at=at,
        cls=cls,
        kind=kind,
        rel=rel,
        digest=digest,
        title=title,
        did=did,
        why=why,
        edits=edits or (Edit("notes/a.md", "old", "new"),),
        state=state,
        moved=moved,
        approval=approval,
        change=change,
        problem=problem,
    )


def _build_system(tmp_path: Path) -> Path:
    """Create the _system directory with 0o700 permissions and return it."""
    system = tmp_path / "_system"
    system.mkdir(mode=0o700)
    return system


def _record_path(system: Path, suggestion: s.Suggestion) -> Path:
    """Return the expected file path for a suggestion."""
    return system / s.FOLDER / (suggestion.id + ".json")


def _save_json(system: Path, suggestion: s.Suggestion) -> None:
    """Manually write a suggestion JSON for testing link scenarios."""
    folder = system / s.FOLDER
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    record = {
        "version": s.VERSION,
        "id": suggestion.id,
        "at": suggestion.at,
        "cls": suggestion.cls.name.lower(),
        "kind": suggestion.kind,
        "rel": suggestion.rel,
        "digest": suggestion.digest,
        "title": suggestion.title,
        "did": suggestion.did,
        "why": suggestion.why,
        "edits": [{"rel": e.rel, "before": e.before, "after": e.after} for e in suggestion.edits],
        "state": suggestion.state,
        "moved": suggestion.moved,
        "approval": suggestion.approval,
        "change": suggestion.change,
        "problem": suggestion.problem,
    }
    target = folder / (suggestion.id + ".json")
    target.write_text(json.dumps(record))


class TestSaveLoadValid:
    """Test saving and loading a valid suggestion."""

    def test_save_and_load_valid_suggestion(self, tmp_path: Path) -> None:
        """Save and load a valid suggestion round-trips."""
        _build_system(tmp_path)
        sug = _make_suggestion()
        s.save(tmp_path, sug)
        loaded = s.load(tmp_path, SUG_ID)
        assert loaded.id == sug.id
        assert loaded.at == sug.at
        assert loaded.cls == sug.cls
        assert loaded.kind == sug.kind
        assert loaded.rel == sug.rel
        assert loaded.digest == sug.digest
        assert loaded.title == sug.title
        assert loaded.did == sug.did
        assert loaded.why == sug.why
        assert loaded.edits == sug.edits
        assert loaded.state == sug.state
        assert loaded.moved == sug.moved
        assert loaded.approval == sug.approval
        assert loaded.change == sug.change
        assert loaded.problem == sug.problem


class TestHardLink:
    """Test behavior when a hard link to a record exists."""

    def test_hard_link_causes_save_and_load_failure(self, tmp_path: Path) -> None:
        """Saving and loading must fail via SuggestionError when a hard link exists, and every must omit it."""
        system = _build_system(tmp_path)
        sug = _make_suggestion()

        # Save the suggestion first
        s.save(tmp_path, sug)

        # Create a hard link to the record in another directory inside tmp_path
        link_dir = tmp_path / "link_target"
        link_dir.mkdir()
        link_path = link_dir / f"{sug.id}.json"
        record_path = _record_path(system, sug)
        os.link(str(record_path), str(link_path))

        # Trying to save again should fail with SuggestionError
        with pytest.raises(s.SuggestionError):
            s.save(tmp_path, sug)

        # Trying to load should fail with SuggestionError
        with pytest.raises(s.SuggestionError):
            s.load(tmp_path, SUG_ID)

        # every must omit the hard-linked record
        all_sugs = s.every(tmp_path)
        assert len(all_sugs) == 0


class TestSymlinkOriginal:
    """Test behavior when the original record is replaced by a symbolic link."""

    def test_symlink_to_valid_file_causes_failure(self, tmp_path: Path) -> None:
        """Replacing the original with a symlink to a valid regular file must cause failures."""
        system = _build_system(tmp_path)
        sug = _make_suggestion()

        # Save the suggestion first
        s.save(tmp_path, sug)

        # Create a valid regular file to link to
        tmp_valid = tmp_path / "valid_target.json"
        tmp_valid.write_text(
            json.dumps(
                {
                    "version": s.VERSION,
                    "id": sug.id,
                    "at": sug.at,
                    "cls": sug.cls.name.lower(),
                    "kind": sug.kind,
                    "rel": sug.rel,
                    "digest": sug.digest,
                    "title": sug.title,
                    "did": sug.did,
                    "why": sug.why,
                    "edits": [
                        {"rel": e.rel, "before": e.before, "after": e.after} for e in sug.edits
                    ],
                    "state": sug.state,
                    "moved": sug.moved,
                    "approval": sug.approval,
                    "change": sug.change,
                    "problem": sug.problem,
                }
            )
        )

        # Replace the original record with a symlink to the valid file
        record_path = _record_path(system, sug)
        record_path.unlink()
        os.symlink(str(tmp_valid), str(record_path))

        # Loading must fail with SuggestionError
        with pytest.raises(s.SuggestionError):
            s.load(tmp_path, SUG_ID)

        # Saving must fail with SuggestionError
        with pytest.raises(s.SuggestionError):
            s.save(tmp_path, sug)


class TestBadPermissions:
    """Test behavior with preexisting suggestions folder with wrong permissions."""

    def test_folder_mode_0777_causes_save_failure(self, tmp_path: Path) -> None:
        """A preexisting suggestions folder set to mode 0777 must cause save to raise SuggestionError."""
        system = _build_system(tmp_path)
        sug = _make_suggestion()

        # Create the suggestions folder with mode 0777
        folder = system / s.FOLDER
        folder.mkdir(mode=0o777)

        # Save must raise SuggestionError
        with pytest.raises(s.SuggestionError):
            s.save(tmp_path, sug)

        # Nothing should be created inside the folder
        assert len(list(folder.iterdir())) == 0


class TestSymlinkTmpFile:
    """Test that symlinks at the temporary path are not followed on save failure."""

    def test_symlink_at_tmp_path_not_followed_on_save_failure(self, tmp_path: Path) -> None:
        """A symlink at the temporary path must not be followed, deleted, or modified on save failure."""
        system = _build_system(tmp_path)
        sug = _make_suggestion()

        # Create a valid target file
        tmp_valid = tmp_path / "valid_target.json"
        tmp_valid.write_text(
            json.dumps(
                {
                    "version": s.VERSION,
                    "id": sug.id,
                    "at": sug.at,
                    "cls": sug.cls.name.lower(),
                    "kind": sug.kind,
                    "rel": sug.rel,
                    "digest": sug.digest,
                    "title": sug.title,
                    "did": sug.did,
                    "why": sug.why,
                    "edits": [
                        {"rel": e.rel, "before": e.before, "after": e.after} for e in sug.edits
                    ],
                    "state": sug.state,
                    "moved": sug.moved,
                    "approval": sug.approval,
                    "change": sug.change,
                    "problem": sug.problem,
                }
            )
        )
        original_content = tmp_valid.read_text()

        # Create a symlink at the .tmp path
        tmp_path_link = tmp_path / f".{sug.id}.tmp"
        os.symlink(str(tmp_valid), str(tmp_path_link))

        # Create the suggestions folder with mode 0777 to force save failure
        folder = system / s.FOLDER
        folder.mkdir(mode=0o777)

        # Save must raise SuggestionError
        with pytest.raises(s.SuggestionError):
            s.save(tmp_path, sug)

        # The symlink must not have been followed, deleted, or modified
        assert tmp_path_link.exists()
        assert os.path.islink(str(tmp_path_link))
        assert tmp_valid.read_text() == original_content


class TestEveryNewestFirst:
    """Test that every returns records newest first."""

    def test_every_returns_newest_first(self, tmp_path: Path) -> None:
        """every returns suggestions sorted newest first."""
        _build_system(tmp_path)

        sug1 = _make_suggestion(id="sug-20250101-030405-abcdef")
        sug2 = _make_suggestion(id="sug-20250102-030405-abcdef")

        s.save(tmp_path, sug1)
        s.save(tmp_path, sug2)

        all_sugs = s.every(tmp_path)
        assert len(all_sugs) == 2
        assert all_sugs[0].id == "sug-20250102-030405-abcdef"
        assert all_sugs[1].id == "sug-20250101-030405-abcdef"


class TestEveryEmpty:
    """Test that every returns empty list when no records exist."""

    def test_every_empty_no_records(self, tmp_path: Path) -> None:
        """every returns empty list when no records exist."""
        _build_system(tmp_path)
        assert s.every(tmp_path) == []
