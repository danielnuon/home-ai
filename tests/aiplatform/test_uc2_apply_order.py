"""Tests for applying edits in safe order and rolling back on disk failure."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

import aiplatform.aivault.changes as journal
from aiplatform.aivault.changes import FOLDER, Edit, commit
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout
from tests.aiplatform.test_uc1a_read_and_save import _build_vault


def _now() -> datetime:
    """Return a fixed timezone-aware datetime."""
    return datetime(2025, 1, 1, 0, 0, 0, tzinfo=UTC)


class TestApplyOrderSuccess:
    """Successful application of edits in the correct order."""

    def test_applies_create_replace_remove_in_order(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Three edits are applied in create, replace, remove order."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        notes_dir = vault / layout.CLASS_DIRS[cls] / "notes"
        notes_dir.mkdir(parents=True, exist_ok=True)

        # Set up existing notes for deletion and replacement
        (notes_dir / "a.md").write_text("delete me", encoding="utf-8")
        (notes_dir / "b.md").write_text("replace me", encoding="utf-8")

        # Edits passed in order: remove, replace, create
        edits: tuple[Edit, ...] = (
            Edit(rel="notes/a.md", before="delete me", after=None),
            Edit(rel="notes/b.md", before="replace me", after="replaced"),
            Edit(rel="notes/c.md", before=None, after="new note"),
        )

        called: list[str] = []
        original = journal._apply_edit

        def fake_apply_edit(root: Path, cls: DataClass, edit: Edit) -> None:
            called.append(edit.rel)
            original(root, cls, edit)

        monkeypatch.setattr(journal, "_apply_edit", fake_apply_edit)

        commit(
            vault,
            cls,
            edits,
            actor="owner",
            kind="edit",
            now=_now(),
        )

        # Applied in create, replace, remove order
        assert called == ["notes/c.md", "notes/b.md", "notes/a.md"]

        # Verify actual disk state
        assert not (notes_dir / "a.md").exists()
        assert (notes_dir / "b.md").read_text(encoding="utf-8") == "replaced"
        assert (notes_dir / "c.md").read_text(encoding="utf-8") == "new note"

    def test_record_saved_on_success(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Change record is saved on the disk on success."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        notes_dir = vault / layout.CLASS_DIRS[cls] / "notes"
        notes_dir.mkdir(parents=True, exist_ok=True)
        (notes_dir / "a.md").write_text("delete me", encoding="utf-8")

        edits: tuple[Edit, ...] = (Edit(rel="notes/a.md", before="delete me", after=None),)

        commit(
            vault,
            cls,
            edits,
            actor="owner",
            kind="edit",
            now=_now(),
        )

        records_dir = vault / layout.SYSTEM / FOLDER
        assert records_dir.exists()
        json_files = [f for f in records_dir.iterdir() if f.suffix == ".json"]
        assert len(json_files) == 1
        record = json.loads((records_dir / json_files[0].name).read_text(encoding="utf-8"))
        assert record["edits"][0]["rel"] == "notes/a.md"


class TestApplyOrderFailure:
    """OSError during edit application rolls back and restores the starting tree."""

    def test_oserror_on_second_edit_restores_tree(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """OSError on the second edit rolls back the first and restores everything."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        notes_dir = vault / layout.CLASS_DIRS[cls] / "notes"
        notes_dir.mkdir(parents=True, exist_ok=True)

        (notes_dir / "a.md").write_text("delete me", encoding="utf-8")
        (notes_dir / "b.md").write_text("replace me", encoding="utf-8")

        # Edits: remove, replace, create
        edits: tuple[Edit, ...] = (
            Edit(rel="notes/a.md", before="delete me", after=None),
            Edit(rel="notes/b.md", before="replace me", after="replaced"),
            Edit(rel="notes/c.md", before=None, after="new note"),
        )

        call_count = 0
        original = journal._apply_edit

        def fake_apply_edit(root: Path, cls: DataClass, edit: Edit) -> None:
            nonlocal call_count
            call_count += 1
            if call_count == 2:
                raise OSError("disk failure on second edit")
            original(root, cls, edit)

        monkeypatch.setattr(journal, "_apply_edit", fake_apply_edit)

        with pytest.raises(OSError, match="disk failure on second edit"):
            commit(
                vault,
                cls,
                edits,
                actor="owner",
                kind="edit",
                now=_now(),
            )

        # Starting tree restored: a.md should be back with original content
        assert (notes_dir / "a.md").read_text(encoding="utf-8") == "delete me"
        # b.md should be back with original content
        assert (notes_dir / "b.md").read_text(encoding="utf-8") == "replace me"
        # c.md should not exist (created path is absent)
        assert not (notes_dir / "c.md").exists()

        # No records or hidden files remain
        records_dir = vault / layout.SYSTEM / FOLDER
        if records_dir.exists():
            json_files = [f for f in records_dir.iterdir() if f.suffix == ".json"]
            hidden_files = [f for f in records_dir.iterdir() if f.name.startswith(".")]
            assert len(json_files) == 0
            assert len(hidden_files) == 0
        # 2 forward edits + 1 inverse rollback = 3 calls
        assert call_count == 3

    def test_oserror_on_third_edit_restores_tree(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """OSError on the third edit rolls back all prior edits and restores everything."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        notes_dir = vault / layout.CLASS_DIRS[cls] / "notes"
        notes_dir.mkdir(parents=True, exist_ok=True)

        (notes_dir / "a.md").write_text("delete me", encoding="utf-8")
        (notes_dir / "b.md").write_text("replace me", encoding="utf-8")

        # Edits: remove, replace, create
        edits: tuple[Edit, ...] = (
            Edit(rel="notes/a.md", before="delete me", after=None),
            Edit(rel="notes/b.md", before="replace me", after="replaced"),
            Edit(rel="notes/c.md", before=None, after="new note"),
        )

        call_count = 0
        original = journal._apply_edit

        def fake_apply_edit(root: Path, cls: DataClass, edit: Edit) -> None:
            nonlocal call_count
            call_count += 1
            if call_count == 3:
                raise OSError("disk failure on third edit")
            original(root, cls, edit)

        monkeypatch.setattr(journal, "_apply_edit", fake_apply_edit)

        with pytest.raises(OSError, match="disk failure on third edit"):
            commit(
                vault,
                cls,
                edits,
                actor="owner",
                kind="edit",
                now=_now(),
            )

        # Starting tree restored
        assert (notes_dir / "a.md").read_text(encoding="utf-8") == "delete me"
        assert (notes_dir / "b.md").read_text(encoding="utf-8") == "replace me"
        assert not (notes_dir / "c.md").exists()

        # No records or hidden files remain
        records_dir = vault / layout.SYSTEM / FOLDER
        if records_dir.exists():
            json_files = [f for f in records_dir.iterdir() if f.suffix == ".json"]
            hidden_files = [f for f in records_dir.iterdir() if f.name.startswith(".")]
            assert len(json_files) == 0
            assert len(hidden_files) == 0
        # 3 forward edits + 2 inverse rollbacks = 5 calls
        assert call_count == 5

    def test_oserror_before_first_edit_no_changes(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """OSError before any edit leaves the tree completely intact."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        notes_dir = vault / layout.CLASS_DIRS[cls] / "notes"
        notes_dir.mkdir(parents=True, exist_ok=True)

        (notes_dir / "a.md").write_text("delete me", encoding="utf-8")
        (notes_dir / "b.md").write_text("replace me", encoding="utf-8")

        # Edits: remove, replace, create
        edits: tuple[Edit, ...] = (
            Edit(rel="notes/a.md", before="delete me", after=None),
            Edit(rel="notes/b.md", before="replace me", after="replaced"),
            Edit(rel="notes/c.md", before=None, after="new note"),
        )

        def fake_apply_edit(root: Path, cls: DataClass, edit: Edit) -> None:
            raise OSError("disk failure on first edit")

        monkeypatch.setattr(journal, "_apply_edit", fake_apply_edit)

        with pytest.raises(OSError, match="disk failure on first edit"):
            commit(
                vault,
                cls,
                edits,
                actor="owner",
                kind="edit",
                now=_now(),
            )

        # No changes: files should be untouched
        assert (notes_dir / "a.md").read_text(encoding="utf-8") == "delete me"
        assert (notes_dir / "b.md").read_text(encoding="utf-8") == "replace me"
        assert not (notes_dir / "c.md").exists()

        # No records or hidden files remain
        records_dir = vault / layout.SYSTEM / FOLDER
        if records_dir.exists():
            json_files = [f for f in records_dir.iterdir() if f.suffix == ".json"]
            hidden_files = [f for f in records_dir.iterdir() if f.name.startswith(".")]
            assert len(json_files) == 0
            assert len(hidden_files) == 0

    def test_no_hidden_files_on_failure(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """No hidden temporary files remain after a failure."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        notes_dir = vault / layout.CLASS_DIRS[cls] / "notes"
        notes_dir.mkdir(parents=True, exist_ok=True)

        (notes_dir / "a.md").write_text("delete me", encoding="utf-8")
        (notes_dir / "b.md").write_text("original", encoding="utf-8")

        # Edits: remove, replace
        edits: tuple[Edit, ...] = (
            Edit(rel="notes/a.md", before="delete me", after=None),
            Edit(rel="notes/b.md", before="original", after="replaced"),
        )

        def fake_apply_edit(root: Path, cls: DataClass, edit: Edit) -> None:
            raise OSError("failure")

        monkeypatch.setattr(journal, "_apply_edit", fake_apply_edit)

        with pytest.raises(OSError, match="failure"):
            commit(
                vault,
                cls,
                edits,
                actor="owner",
                kind="edit",
                now=_now(),
            )

        # Starting files still have their exact content after failure
        assert (notes_dir / "a.md").read_text(encoding="utf-8") == "delete me"
        assert (notes_dir / "b.md").read_text(encoding="utf-8") == "original"

        # Check for hidden files in notes dir
        hidden_in_notes = [f for f in notes_dir.iterdir() if f.name.startswith(".")]
        assert len(hidden_in_notes) == 0

        # Check for hidden files in records dir
        records_dir = vault / layout.SYSTEM / FOLDER
        if records_dir.exists():
            hidden_in_records = [f for f in records_dir.iterdir() if f.name.startswith(".")]
            assert len(hidden_in_records) == 0
