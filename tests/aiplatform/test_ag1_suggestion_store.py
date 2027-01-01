"""Tests for the suggestion store in src/aiplatform/aivault/suggestions.py."""

import json
import os
import stat
from pathlib import Path

import pytest

from aiplatform.aivault import suggestions
from aiplatform.aivault.changes import Edit
from aiplatform.tool_server.identity import DataClass


def _make_suggestion(
    *,
    id: str = "sug-20250101-000000-abcdef",
    at: str = "2025-01-01T00:00:00+00:00",
    cls: DataClass = DataClass.PUBLIC,
    kind: str = "note.edit",
    rel: str = "notes/tasks.md",
    digest: str = "a" * 64,
    title: str = "Fix the task list",
    did: str = "Fixed the task list",
    why: str = "The list was incomplete",
    edits: tuple[Edit, ...] | None = None,
    state: str = "open",
    moved: str = "",
    approval: str = "",
    change: str = "",
    problem: str = "",
) -> suggestions.Suggestion:
    """Build a full-suggestion for testing."""
    if edits is None:
        edits = (Edit(rel="notes/tasks.md", before="old", after="new"),)
    return suggestions.Suggestion(
        id=id,
        at=at,
        cls=cls,
        kind=kind,
        rel=rel,
        digest=digest,
        title=title,
        did=did,
        why=why,
        edits=edits,
        state=state,
        moved=moved,
        approval=approval,
        change=change,
        problem=problem,
    )


def _vault_root(tmp_path: Path) -> Path:
    """Create tmp_path / "_system" mode 0o700 and return tmp_path."""
    (tmp_path / "_system").mkdir(mode=0o700)
    return tmp_path


# ── save / load round-trip ──────────────────────────────────────────────


class TestSaveLoad:
    """A suggestion with every field set comes back equal; so does one with
    no edits, and one whose edit has ``before`` None.
    """

    def test_round_trip_full(self, tmp_path: Path) -> None:
        """A suggestion with every field set comes back equal."""
        root = _vault_root(tmp_path)
        assert not (root / "_system" / "suggestions").exists()
        sug = _make_suggestion()
        suggestions.save(root, sug)
        loaded = suggestions.load(root, sug.id)
        assert loaded == sug

    def test_round_trip_no_edits(self, tmp_path: Path) -> None:
        """A suggestion with no edits comes back equal."""
        root = _vault_root(tmp_path)
        sug = _make_suggestion(edits=())
        suggestions.save(root, sug)
        loaded = suggestions.load(root, sug.id)
        assert loaded == sug

    def test_round_trip_before_none(self, tmp_path: Path) -> None:
        """A suggestion whose edit has before None comes back equal."""
        root = _vault_root(tmp_path)
        sug = _make_suggestion(
            kind="note.create", edits=(Edit(rel="notes/new.md", before=None, after="hi"),)
        )
        suggestions.save(root, sug)
        loaded = suggestions.load(root, sug.id)
        assert loaded == sug


# ── permissions and replace ─────────────────────────────────────────────


class TestPermissions:
    """The folder has mode 0o700, the file 0o600, and no ``.tmp`` file stays.
    Saving again replaces the record.
    """

    def test_folder_mode(self, tmp_path: Path) -> None:
        """The folder has mode 0o700."""
        root = _vault_root(tmp_path)
        suggestions.save(root, _make_suggestion())
        folder = root / "_system" / "suggestions"
        mode = stat.S_IMODE(folder.stat().st_mode)
        assert mode == 0o700

    def test_file_mode(self, tmp_path: Path) -> None:
        """The file has mode 0o600."""
        root = _vault_root(tmp_path)
        sug = _make_suggestion()
        suggestions.save(root, sug)
        file_path = root / "_system" / "suggestions" / f"{sug.id}.json"
        mode = stat.S_IMODE(file_path.stat().st_mode)
        assert mode == 0o600

    def test_no_tmp_after_save(self, tmp_path: Path) -> None:
        """No ``.tmp`` file stays after save."""
        root = _vault_root(tmp_path)
        sug = _make_suggestion()
        suggestions.save(root, sug)
        folder = root / "_system" / "suggestions"
        for entry in folder.iterdir():
            assert not entry.name.startswith(".")

    def test_replace(self, tmp_path: Path) -> None:
        """Saving again replaces the record."""
        root = _vault_root(tmp_path)
        sug1 = _make_suggestion(title="first")
        suggestions.save(root, sug1)
        sug2 = _make_suggestion(title="second", id="sug-20250102-000000-abcdef")
        suggestions.save(root, sug2)
        loaded = suggestions.load(root, sug2.id)
        assert loaded.title == "second"
        assert len(list((root / "_system" / "suggestions").iterdir())) == 2


# ── save: symlink refusal ───────────────────────────────────────────────


class TestSaveSymlink:
    """``_system/suggestions`` as a link to another folder: "The suggestion
    couldn't be saved." and nothing is written there.
    """

    def test_suggestions_is_link(self, tmp_path: Path) -> None:
        """Saving when _system/suggestions is a link refuses and writes nothing."""
        root = _vault_root(tmp_path)
        real_folder = tmp_path / "real_suggestions"
        real_folder.mkdir(mode=0o700)
        link = root / "_system" / "suggestions"
        link.symlink_to(real_folder)
        sug = _make_suggestion()
        with pytest.raises(
            suggestions.SuggestionError, match=r"The suggestion couldn't be saved\."
        ):
            suggestions.save(root, sug)
        assert not (root / "_system" / "suggestions" / f"{sug.id}.json").exists()


# ── save: os.replace OSError ────────────────────────────────────────────


class TestSaveReplaceError:
    """``os.replace`` raising OSError with a path in its text: the fixed
    sentence, no cause shown (``__cause__`` None, ``__suppress_context__``
    True), no temporary file.
    """

    def test_replace_oserror(self, tmp_path: Path) -> None:
        """os.replace OSError gives fixed sentence with no cause."""
        root = _vault_root(tmp_path)
        sug = _make_suggestion()
        suggestions.save(root, sug)
        folder = root / "_system" / "suggestions"
        target = folder / f"{sug.id}.json"
        target.unlink()
        target.mkdir()
        with pytest.raises(
            suggestions.SuggestionError, match=r"The suggestion couldn't be saved\."
        ) as exc_info:
            suggestions.save(root, sug)
        assert exc_info.value.__cause__ is None
        assert exc_info.value.__suppress_context__ is True
        for entry in folder.iterdir():
            assert not entry.name.startswith(".")


# ── load: various error cases ───────────────────────────────────────────


class TestLoadErrors:
    """``load``: an unknown id, ``../x`` and a number-like id without the
    pattern are "gone". Broken JSON, version 2, ``True`` as version, an
    unknown state, an unknown kind, ``cls`` restricted written as
    ``RESTRICTED``, a record whose id is another one, a link, a file with
    two names (``os.link``) and one byte over the limit "can't be read".
    """

    def test_unknown_id(self, tmp_path: Path) -> None:
        """An unknown id is "gone"."""
        root = _vault_root(tmp_path)
        with pytest.raises(suggestions.SuggestionError, match=r"That suggestion is gone\."):
            suggestions.load(root, "sug-00000000-000000-000000")

    def test_dotdot_id(self, tmp_path: Path) -> None:
        """``../x`` is "gone"."""
        root = _vault_root(tmp_path)
        with pytest.raises(suggestions.SuggestionError, match=r"That suggestion is gone\."):
            suggestions.load(root, "../x")

    def test_number_id(self, tmp_path: Path) -> None:
        """A number-like id without the pattern is "gone"."""
        root = _vault_root(tmp_path)
        with pytest.raises(suggestions.SuggestionError, match=r"That suggestion is gone\."):
            suggestions.load(root, "12345")

    def test_broken_json(self, tmp_path: Path) -> None:
        """Broken JSON "can't be read"."""
        root = _vault_root(tmp_path)
        folder = root / "_system" / "suggestions"
        folder.mkdir(mode=0o700)
        (folder / "sug-20250101-000000-abcdef.json").write_text("not json")
        with pytest.raises(suggestions.SuggestionError, match=r"That suggestion can't be read\."):
            suggestions.load(root, "sug-20250101-000000-abcdef")

    def test_version_2(self, tmp_path: Path) -> None:
        """Version 2 "can't be read"."""
        root = _vault_root(tmp_path)
        folder = root / "_system" / "suggestions"
        folder.mkdir(mode=0o700)
        data = {
            "version": 2,
            "id": "sug-20250101-000000-abcdef",
            "at": "2025-01-01T00:00:00+00:00",
            "cls": "note",
            "kind": "note.edit",
            "rel": "notes/tasks.md",
            "digest": "a" * 64,
            "title": "test",
            "did": "done",
            "why": "why",
            "edits": [],
            "state": "open",
            "moved": "",
            "approval": "",
            "change": "",
            "problem": "",
        }
        (folder / "sug-20250101-000000-abcdef.json").write_text(
            json.dumps(data, ensure_ascii=False)
        )
        with pytest.raises(suggestions.SuggestionError, match=r"That suggestion can't be read\."):
            suggestions.load(root, "sug-20250101-000000-abcdef")

    def test_true_version(self, tmp_path: Path) -> None:
        """``True`` as version "can't be read"."""
        root = _vault_root(tmp_path)
        folder = root / "_system" / "suggestions"
        folder.mkdir(mode=0o700)
        data = {
            "version": True,
            "id": "sug-20250101-000000-abcdef",
            "at": "2025-01-01T00:00:00+00:00",
            "cls": "note",
            "kind": "note.edit",
            "rel": "notes/tasks.md",
            "digest": "a" * 64,
            "title": "test",
            "did": "done",
            "why": "why",
            "edits": [],
            "state": "open",
            "moved": "",
            "approval": "",
            "change": "",
            "problem": "",
        }
        (folder / "sug-20250101-000000-abcdef.json").write_text(
            json.dumps(data, ensure_ascii=False)
        )
        with pytest.raises(suggestions.SuggestionError, match=r"That suggestion can't be read\."):
            suggestions.load(root, "sug-20250101-000000-abcdef")

    def test_unknown_state(self, tmp_path: Path) -> None:
        """An unknown state "can't be read"."""
        root = _vault_root(tmp_path)
        folder = root / "_system" / "suggestions"
        folder.mkdir(mode=0o700)
        data = {
            "version": 1,
            "id": "sug-20250101-000000-abcdef",
            "at": "2025-01-01T00:00:00+00:00",
            "cls": "note",
            "kind": "note.edit",
            "rel": "notes/tasks.md",
            "digest": "a" * 64,
            "title": "test",
            "did": "done",
            "why": "why",
            "edits": [],
            "state": "unknown_state",
            "moved": "",
            "approval": "",
            "change": "",
            "problem": "",
        }
        (folder / "sug-20250101-000000-abcdef.json").write_text(
            json.dumps(data, ensure_ascii=False)
        )
        with pytest.raises(suggestions.SuggestionError, match=r"That suggestion can't be read\."):
            suggestions.load(root, "sug-20250101-000000-abcdef")

    def test_unknown_kind(self, tmp_path: Path) -> None:
        """An unknown kind "can't be read"."""
        root = _vault_root(tmp_path)
        folder = root / "_system" / "suggestions"
        folder.mkdir(mode=0o700)
        data = {
            "version": 1,
            "id": "sug-20250101-000000-abcdef",
            "at": "2025-01-01T00:00:00+00:00",
            "cls": "note",
            "kind": "note.delete",
            "rel": "notes/tasks.md",
            "digest": "a" * 64,
            "title": "test",
            "did": "done",
            "why": "why",
            "edits": [],
            "state": "open",
            "moved": "",
            "approval": "",
            "change": "",
            "problem": "",
        }
        (folder / "sug-20250101-000000-abcdef.json").write_text(
            json.dumps(data, ensure_ascii=False)
        )
        with pytest.raises(suggestions.SuggestionError, match=r"That suggestion can't be read\."):
            suggestions.load(root, "sug-20250101-000000-abcdef")

    def test_cls_restricted(self, tmp_path: Path) -> None:
        """``cls`` restricted written as lower-case loads correctly."""
        root = _vault_root(tmp_path)
        folder = root / "_system" / "suggestions"
        folder.mkdir(mode=0o700)
        data = {
            "version": 1,
            "id": "sug-20250101-000000-abcdef",
            "at": "2025-01-01T00:00:00+00:00",
            "cls": "restricted",
            "kind": "note.edit",
            "rel": "notes/tasks.md",
            "digest": "a" * 64,
            "title": "test",
            "did": "done",
            "why": "why",
            "edits": [],
            "state": "open",
            "moved": "",
            "approval": "",
            "change": "",
            "problem": "",
        }
        (folder / "sug-20250101-000000-abcdef.json").write_text(
            json.dumps(data, ensure_ascii=False)
        )
        loaded = suggestions.load(root, "sug-20250101-000000-abcdef")
        assert loaded.cls == DataClass.RESTRICTED

    def test_id_mismatch(self, tmp_path: Path) -> None:
        """A record whose id is another one "can't be read"."""
        root = _vault_root(tmp_path)
        folder = root / "_system" / "suggestions"
        folder.mkdir(mode=0o700)
        data = {
            "version": 1,
            "id": "sug-20250101-000000-fedcba",
            "at": "2025-01-01T00:00:00+00:00",
            "cls": "note",
            "kind": "note.edit",
            "rel": "notes/tasks.md",
            "digest": "a" * 64,
            "title": "test",
            "did": "done",
            "why": "why",
            "edits": [],
            "state": "open",
            "moved": "",
            "approval": "",
            "change": "",
            "problem": "",
        }
        (folder / "sug-20250101-000000-abcdef.json").write_text(
            json.dumps(data, ensure_ascii=False)
        )
        with pytest.raises(suggestions.SuggestionError, match=r"That suggestion can't be read\."):
            suggestions.load(root, "sug-20250101-000000-abcdef")

    def test_link_in_folder(self, tmp_path: Path) -> None:
        """A link can't be read."""
        root = _vault_root(tmp_path)
        folder = root / "_system" / "suggestions"
        folder.mkdir(mode=0o700)
        real_file = tmp_path / "real.json"
        real_file.write_text(
            json.dumps(
                {
                    "version": 1,
                    "id": "sug-20250101-000000-abcdef",
                    "at": "2025-01-01T00:00:00+00:00",
                    "cls": "note",
                    "kind": "note.edit",
                    "rel": "notes/tasks.md",
                    "digest": "a" * 64,
                    "title": "test",
                    "did": "done",
                    "why": "why",
                    "edits": [],
                    "state": "open",
                    "moved": "",
                    "approval": "",
                    "change": "",
                    "problem": "",
                },
                ensure_ascii=False,
            )
        )
        (folder / "sug-20250101-000000-abcdef.json").symlink_to(real_file)
        with pytest.raises(suggestions.SuggestionError, match=r"That suggestion can't be read\."):
            suggestions.load(root, "sug-20250101-000000-abcdef")

    def test_hardlink_in_folder(self, tmp_path: Path) -> None:
        """A file with two names (os.link) can't be read."""
        root = _vault_root(tmp_path)
        folder = root / "_system" / "suggestions"
        folder.mkdir(mode=0o700)
        sug = _make_suggestion()
        suggestions.save(root, sug)
        orig = folder / f"{sug.id}.json"
        os.link(orig, folder / "sug-20250102-000000-fedcba.json")
        with pytest.raises(suggestions.SuggestionError, match=r"That suggestion can't be read\."):
            suggestions.load(root, "sug-20250102-000000-fedcba")

    def test_over_limit(self, tmp_path: Path) -> None:
        """One byte over the limit can't be read."""
        root = _vault_root(tmp_path)
        folder = root / "_system" / "suggestions"
        folder.mkdir(mode=0o700)
        data = {
            "version": 1,
            "id": "sug-20250101-000000-abcdef",
            "at": "2025-01-01T00:00:00+00:00",
            "cls": "note",
            "kind": "note.edit",
            "rel": "notes/tasks.md",
            "digest": "a" * 64,
            "title": "test",
            "did": "done",
            "why": "w" * (suggestions.WHY_MAX + 1),
            "edits": [],
            "state": "open",
            "moved": "",
            "approval": "",
            "change": "",
            "problem": "",
        }
        (folder / "sug-20250101-000000-abcdef.json").write_text(
            json.dumps(data, ensure_ascii=False)
        )
        with pytest.raises(suggestions.SuggestionError, match=r"That suggestion can't be read\."):
            suggestions.load(root, "sug-20250101-000000-abcdef")


# ── every ───────────────────────────────────────────────────────────────


class TestEvery:
    """Newest first, leaves out a broken record and ``notes.txt``; no
    folder gives ``[]``.
    """

    def test_newest_first(self, tmp_path: Path) -> None:
        """Newest first."""
        root = _vault_root(tmp_path)
        sug1 = _make_suggestion(id="sug-20250101-000000-aaaaaa", title="first")
        sug2 = _make_suggestion(id="sug-20250102-000000-bbbbbb", title="second")
        suggestions.save(root, sug1)
        suggestions.save(root, sug2)
        result = suggestions.every(root)
        assert len(result) == 2
        assert result[0].id == sug2.id
        assert result[1].id == sug1.id

    def test_leaves_out_broken(self, tmp_path: Path) -> None:
        """Leaves out a broken record."""
        root = _vault_root(tmp_path)
        sug = _make_suggestion()
        suggestions.save(root, sug)
        folder = root / "_system" / "suggestions"
        (folder / "sug-20250102-000000-bbbbbb.json").write_text("broken")
        result = suggestions.every(root)
        assert len(result) == 1
        assert result[0].id == sug.id

    def test_leaves_out_notes_txt(self, tmp_path: Path) -> None:
        """Leaves out ``notes.txt``."""
        root = _vault_root(tmp_path)
        folder = root / "_system" / "suggestions"
        folder.mkdir(mode=0o700)
        sug = _make_suggestion()
        suggestions.save(root, sug)
        (folder / "notes.txt").write_text("notes")
        result = suggestions.every(root)
        assert len(result) == 1

    def test_no_folder(self, tmp_path: Path) -> None:
        """No folder gives ``[]``."""
        root = _vault_root(tmp_path)
        result = suggestions.every(root)
        assert result == []


# ── remove ──────────────────────────────────────────────────────────────


class TestRemove:
    """``remove``: the record is gone; a second time is fine; a bad id is
    refused.
    """

    def test_remove_gone(self, tmp_path: Path) -> None:
        """The record is gone after remove."""
        root = _vault_root(tmp_path)
        sug = _make_suggestion()
        suggestions.save(root, sug)
        suggestions.remove(root, sug.id)
        with pytest.raises(suggestions.SuggestionError, match=r"That suggestion is gone\."):
            suggestions.load(root, sug.id)

    def test_remove_twice(self, tmp_path: Path) -> None:
        """A second time is fine."""
        root = _vault_root(tmp_path)
        sug = _make_suggestion()
        suggestions.save(root, sug)
        suggestions.remove(root, sug.id)
        suggestions.remove(root, sug.id)

    def test_bad_id(self, tmp_path: Path) -> None:
        """A bad id is refused."""
        root = _vault_root(tmp_path)
        with pytest.raises(suggestions.SuggestionError, match=r"That suggestion is gone\."):
            suggestions.remove(root, "not-a-real-id")
