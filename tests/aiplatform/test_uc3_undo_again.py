"""Tests for undo of an undo and undo after forget in the change journal."""

from datetime import datetime
from pathlib import Path

import aiplatform.aivault.changes as journal
from aiplatform.aivault.changes import FOLDER, Edit
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout

from .test_uc1a_read_and_save import _build_vault


def _now(s: str = "2025-01-01T00:00:00+00:00") -> datetime:
    """Parse a fixed timezone-aware datetime string."""
    return datetime.fromisoformat(s)


def _write_note(vault: Path, cls: DataClass, rel: str, text: str) -> None:
    """Write a note file with the given text."""
    class_dir = vault / layout.CLASS_DIRS[cls]
    rel_path = class_dir / rel
    rel_path.parent.mkdir(parents=True, exist_ok=True)
    rel_path.write_text(text, encoding="utf-8")


class TestUndoOfUndo:
    """Test undoing an undo restores the original state."""

    def test_undo_then_undo_again_restores_original(self, tmp_path: Path) -> None:
        """Commit a replacement, undo it, then undo the undo and verify exact bytes again."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        rel = "notes/a.md"
        original = "first text\n"
        replacement = "second text\n"

        # Write the original note
        _write_note(vault, cls, rel, original)

        # Step 1: Commit a replacement (kind=edit)
        edit1 = Edit(rel=rel, before=original, after=replacement)
        now1 = _now("2025-01-01T00:00:00+00:00")
        change1 = journal.commit(
            vault,
            cls,
            (edit1,),
            actor="owner",
            kind="edit",
            now=now1,
        )
        change_id_1 = change1.id

        # Verify the note now has the replacement text
        assert (vault / layout.CLASS_DIRS[cls] / rel).read_text(encoding="utf-8") == replacement

        # Verify change1 record is saved as "done"
        loaded1 = journal.load(vault, change_id_1)
        assert loaded1.state == "done"
        assert loaded1.kind == "edit"

        # Step 2: Undo the first change
        now2 = _now("2025-01-02T00:00:00+00:00")
        change2 = journal.undo(vault, change_id_1, actor="owner", now=now2)
        change_id_2 = change2.id

        # Verify the note is restored to original
        assert (vault / layout.CLASS_DIRS[cls] / rel).read_text(encoding="utf-8") == original

        # Verify change2 has kind "undo" and undoes change1
        assert change2.kind == "undo"
        assert change2.undoes == change_id_1

        # Verify change1 is now "undone"
        loaded1_after = journal.load(vault, change_id_1)
        assert loaded1_after.state == "undone"

        # Verify change2 record is saved as "done"
        loaded2 = journal.load(vault, change_id_2)
        assert loaded2.state == "done"

        # Step 3: Undo the undo (undo change2)
        now3 = _now("2025-01-03T00:00:00+00:00")
        change3 = journal.undo(vault, change_id_2, actor="owner", now=now3)
        change_id_3 = change3.id

        # Verify the note still has the replacement text (undo of undo restores)
        assert (vault / layout.CLASS_DIRS[cls] / rel).read_text(encoding="utf-8") == replacement

        # Verify change3 has kind "undo" and undoes change2
        assert change3.kind == "undo"
        assert change3.undoes == change_id_2

        # Verify change2 is now "undone"
        loaded2_after = journal.load(vault, change_id_2)
        assert loaded2_after.state == "undone"

        # Verify change3 record is saved
        loaded3 = journal.load(vault, change_id_3)
        assert loaded3.state == "done"

        # Verify all records exist in the journal folder
        journal_folder = vault / layout.SYSTEM / FOLDER
        record_files = sorted(journal_folder.glob("*.json"))
        ids_in_folder = {f.stem for f in record_files}
        assert change_id_1 in ids_in_folder
        assert change_id_2 in ids_in_folder
        assert change_id_3 in ids_in_folder

    def test_undo_first_again_restores_prior_text(self, tmp_path: Path) -> None:
        """Undo the first change again and require prior text restored."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        rel = "notes/a.md"
        original = "first text\n"
        replacement = "second text\n"

        # Write the original note
        _write_note(vault, cls, rel, original)

        # Commit a replacement
        edit1 = Edit(rel=rel, before=original, after=replacement)
        now1 = _now("2025-01-01T00:00:00+00:00")
        change1 = journal.commit(
            vault,
            cls,
            (edit1,),
            actor="owner",
            kind="edit",
            now=now1,
        )
        change_id_1 = change1.id

        # Undo the first change
        now2 = _now("2025-01-02T00:00:00+00:00")
        change2 = journal.undo(vault, change_id_1, actor="owner", now=now2)
        change_id_2 = change2.id

        # Verify the note is back to original
        assert (vault / layout.CLASS_DIRS[cls] / rel).read_text(encoding="utf-8") == original

        # Redo by undoing the undo (change2) to restore the replacement text
        now3 = _now("2025-01-03T00:00:00+00:00")
        change3 = journal.undo(vault, change_id_2, actor="owner", now=now3)

        # Verify the note now has the replacement text again
        assert (vault / layout.CLASS_DIRS[cls] / rel).read_text(encoding="utf-8") == replacement

        # Verify change3 has kind "undo" and undoes change2
        assert change3.kind == "undo"
        assert change3.undoes == change_id_2

        # Verify change1 is now in "done" state
        loaded1 = journal.load(vault, change_id_1)
        assert loaded1.state == "done"

        # Undo the original change_id_1 once more to restore the original text
        now4 = _now("2025-01-04T00:00:00+00:00")
        change4 = journal.undo(vault, change_id_1, actor="owner", now=now4)

        # Verify the original text is restored
        assert (vault / layout.CLASS_DIRS[cls] / rel).read_text(encoding="utf-8") == original

        # Verify change4 undoes change_id_1
        assert change4.undoes == change_id_1


class TestForgetAndUndoUndo:
    """Test undo of undo after forgetting the original."""

    def test_undo_undo_after_forget_restores_later_note(self, tmp_path: Path) -> None:
        """Forget the original after the first undo, then undo the undo."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        rel = "notes/a.md"
        original = "first text\n"
        replacement = "second text\n"

        # Write the original note
        _write_note(vault, cls, rel, original)

        # Commit a replacement
        edit1 = Edit(rel=rel, before=original, after=replacement)
        now1 = _now("2025-01-01T00:00:00+00:00")
        change1 = journal.commit(
            vault,
            cls,
            (edit1,),
            actor="owner",
            kind="edit",
            now=now1,
        )
        change_id_1 = change1.id

        # Verify the note has the replacement text
        assert (vault / layout.CLASS_DIRS[cls] / rel).read_text(encoding="utf-8") == replacement

        # Undo the first change
        now2 = _now("2025-01-02T00:00:00+00:00")
        change2 = journal.undo(vault, change_id_1, actor="owner", now=now2)
        change_id_2 = change2.id

        # Verify the note is back to original
        assert (vault / layout.CLASS_DIRS[cls] / rel).read_text(encoding="utf-8") == original

        # Forget the original change (change1) after the first undo
        journal.forget(vault, change_id_1)

        # Verify change1 record is removed
        journal_folder = vault / layout.SYSTEM / FOLDER
        record_files = list(journal_folder.glob("*.json"))
        ids_in_folder = {f.stem for f in record_files}
        assert change_id_1 not in ids_in_folder

        # Undo the undo (change2)
        # The later note (replacement) should be restored without recreating the forgotten record
        now3 = _now("2025-01-03T00:00:00+00:00")
        change3 = journal.undo(vault, change_id_2, actor="owner", now=now3)
        change_id_3 = change3.id

        # Verify the note now has the replacement text
        assert (vault / layout.CLASS_DIRS[cls] / rel).read_text(encoding="utf-8") == replacement

        # Verify change3 has kind "undo" and undoes change2
        assert change3.kind == "undo"
        assert change3.undoes == change_id_2

        # Verify change2 is now "undone"
        loaded2 = journal.load(vault, change_id_2)
        assert loaded2.state == "undone"

        # Verify change3 record is saved
        loaded3 = journal.load(vault, change_id_3)
        assert loaded3.state == "done"
