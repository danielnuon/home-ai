"""Tests for the vault watch/scan cycle: class isolation, re-scan, rename and remove."""

import os
import sqlite3
from pathlib import Path

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.index import Index
from aiplatform.vault.layout import class_dir
from aiplatform.vault.scan import scan_class
from aiplatform.vault.watch import changed


def _make_vault(tmp_path: Path, cls: DataClass, notes: dict[str, str]) -> Path:
    """Create a vault root with notes in the class's notes folder."""
    root = tmp_path
    class_path = class_dir(root, cls)
    notes_dir = class_path / "notes"
    notes_dir.mkdir(parents=True, exist_ok=True)
    for rel, content in notes.items():
        parts = rel.rsplit("/", 1)
        if len(parts) == 2:
            (notes_dir / parts[0]).mkdir(parents=True, exist_ok=True)
        (notes_dir / rel).write_text(content, encoding="utf-8")
    return root


def _make_index(root: Path, cls: DataClass) -> Index:
    """Create a migrated Index for the given class."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    idx = Index(conn)
    idx.migrate()
    return idx


def _note_content(title: str, body: str) -> str:
    """Return a valid note with front matter."""
    return f"---\ntype: note\ntitle: {title}\n---\n\n{body}\n"


def _advance_file_mtime(file_path: Path) -> None:
    """Advance the mtime of a file by at least two seconds using os.utime."""
    current = os.path.getmtime(file_path)
    os.utime(file_path, (current + 2, current + 2))


class TestClassIsolation:
    """Test: two notes with the same rel in different classes are isolated."""

    def test_internal_and_restricted_isolated(self, tmp_path: Path) -> None:
        """Each class's index only returns its own note's terms."""
        # Create notes with the same rel but distinct synthetic terms
        internal_note = _note_content(
            "Shared Rel",
            "internal-only-synthetic-term-alpha",
        )
        restricted_note = _note_content(
            "Shared Rel",
            "restricted-only-synthetic-term-beta",
        )

        root = _make_vault(
            tmp_path,
            DataClass.INTERNAL,
            {"shared.md": internal_note},
        )
        _make_vault(
            tmp_path,
            DataClass.RESTRICTED,
            {"shared.md": restricted_note},
        )

        internal_index = _make_index(root, DataClass.INTERNAL)
        restricted_index = _make_index(root, DataClass.RESTRICTED)

        # Scan both classes
        scan_class(root, DataClass.INTERNAL, internal_index)
        scan_class(root, DataClass.RESTRICTED, restricted_index)

        # Internal index should find its term but not the restricted one
        internal_hits = internal_index.search("alpha")
        assert len(internal_hits) == 1
        assert "alpha" in internal_hits[0].snippet

        # Restricted index should find its term but not the internal one
        restricted_hits = restricted_index.search("beta")
        assert len(restricted_hits) == 1
        assert "beta" in restricted_hits[0].snippet

        # Cross-search: internal should not find beta, restricted should not find alpha
        assert internal_index.search("beta") == []
        assert restricted_index.search("alpha") == []


class TestRescanChangedClass:
    """Test: rewriting a note and rescanning updates the index correctly."""

    def test_rewrite_internal_note(self, tmp_path: Path) -> None:
        """Rewrite the internal note with different length and later mtime."""
        old_content = _note_content(
            "Old Title",
            "old-term-xyz",
        )
        new_content = _note_content(
            "New Title",
            "new-term-uvw-extra-long-body-text",
        )

        root = _make_vault(
            tmp_path,
            DataClass.INTERNAL,
            {"doc.md": old_content},
        )
        _make_vault(
            tmp_path,
            DataClass.RESTRICTED,
            {"other.md": _note_content("Other", "restricted-term-xyz")},
        )

        internal_index = _make_index(root, DataClass.INTERNAL)
        restricted_index = _make_index(root, DataClass.RESTRICTED)

        # Initial scan
        scan_class(root, DataClass.INTERNAL, internal_index)
        scan_class(root, DataClass.RESTRICTED, restricted_index)

        # Verify initial state
        assert len(internal_index.search("old-term-xyz")) == 1
        assert len(restricted_index.search("restricted-term-xyz")) == 1

        # Record the previous file timestamp before replacing its contents
        notes_dir = root / "internal" / "notes"
        notes_dir.mkdir(parents=True, exist_ok=True)
        file_path = notes_dir / "doc.md"
        previous_mtime = os.path.getmtime(file_path)

        # Rewrite the internal note with different content length
        file_path.write_text(new_content, encoding="utf-8")

        # Advance the file mtime by at least two seconds over the previous stamp
        os.utime(file_path, (previous_mtime + 2, previous_mtime + 2))

        # Use changed() to detect the changed class
        previous: dict[DataClass, tuple[int, int, int]] = {}
        changed_classes, _new_stamps = changed(root, previous)
        assert DataClass.INTERNAL in changed_classes

        # Scan the changed class
        scan_class(root, DataClass.INTERNAL, internal_index)

        # Old term should disappear, new term should appear
        assert internal_index.search("old-term-xyz") == []
        assert len(internal_index.search("new-term-uvw-extra-long-body-text")) == 1

        # The other index should be intact
        assert len(restricted_index.search("restricted-term-xyz")) == 1


class TestRenameAndRemove:
    """Test: renaming and removing notes in separate passes."""

    def test_rename_note(self, tmp_path: Path) -> None:
        """Rename a note: old rel disappears, new rel appears."""
        content = _note_content("Renamed Note", "rename-term-abc")

        root = _make_vault(
            tmp_path,
            DataClass.INTERNAL,
            {"old-name.md": content},
        )

        index = _make_index(root, DataClass.INTERNAL)
        scan_class(root, DataClass.INTERNAL, index)

        # Verify initial state
        assert len(index.search("rename-term-abc")) == 1

        # Rename: use rename instead of unlink+write, keep unchanged content
        old_path = root / "internal" / "notes" / "old-name.md"
        new_path = root / "internal" / "notes" / "new-name.md"
        old_path.rename(new_path)

        # Advance the directory timestamp so the scan detects the change
        notes_dir = root / "internal" / "notes"
        current = os.path.getmtime(notes_dir)
        os.utime(notes_dir, (current + 2, current + 2))

        # Scan again
        scan_class(root, DataClass.INTERNAL, index)

        # The original term should have exactly one hit at the new rel, no old rel
        hits = index.search("rename-term-abc")
        assert len(hits) == 1
        assert hits[0].rel == "notes/new-name.md"

        # Now change the text at the new path
        new_content = _note_content("New Name", "new-rename-term-xyz-extra")
        new_path.write_text(new_content, encoding="utf-8")

        # Advance the new file mtime by at least two seconds
        _advance_file_mtime(new_path)

        # Scan again
        scan_class(root, DataClass.INTERNAL, index)

        # Old rel should be gone, new rel should exist
        assert index.search("rename-term-abc") == []
        assert len(index.search("new-rename-term-xyz-extra")) == 1

    def test_remove_note(self, tmp_path: Path) -> None:
        """Remove a note: the rel disappears from the index."""
        content = _note_content("Removed Note", "remove-term-def")

        root = _make_vault(
            tmp_path,
            DataClass.INTERNAL,
            {"to-remove.md": content},
        )

        index = _make_index(root, DataClass.INTERNAL)
        scan_class(root, DataClass.INTERNAL, index)

        # Verify initial state
        assert len(index.search("remove-term-def")) == 1

        # Remove the file
        notes_dir = root / "internal" / "notes"
        notes_dir.joinpath("to-remove.md").unlink()

        # Scan again
        scan_class(root, DataClass.INTERNAL, index)

        # The note should be gone from the index
        assert index.search("remove-term-def") == []


class TestWatchScanCycle:
    """Test: the full watch/scan cycle with multiple classes."""

    def test_full_cycle(self, tmp_path: Path) -> None:
        """changed/scan_class isolates each class's terms end-to-end."""
        # Set up notes in both INTERNAL and RESTRICTED
        internal_content = _note_content("Internal Doc", "internal-synthetic-term-1")
        restricted_content = _note_content("Restricted Doc", "restricted-synthetic-term-2")

        root = _make_vault(
            tmp_path,
            DataClass.INTERNAL,
            {"doc.md": internal_content},
        )
        _make_vault(
            tmp_path,
            DataClass.RESTRICTED,
            {"doc.md": restricted_content},
        )

        internal_index = _make_index(root, DataClass.INTERNAL)
        restricted_index = _make_index(root, DataClass.RESTRICTED)

        # First scan cycle
        previous: dict[DataClass, tuple[int, int, int]] = {}
        changed_classes, new_stamps = changed(root, previous)
        for cls in changed_classes:
            idx = internal_index if cls == DataClass.INTERNAL else restricted_index
            scan_class(root, cls, idx)

        # Verify isolation
        assert len(internal_index.search("internal-synthetic-term-1")) == 1
        assert len(restricted_index.search("restricted-synthetic-term-2")) == 1
        assert internal_index.search("restricted-synthetic-term-2") == []
        assert restricted_index.search("internal-synthetic-term-1") == []

        # Second cycle: no changes
        changed_classes2, _ = changed(root, new_stamps)
        assert changed_classes2 == []

        # Third cycle: modify internal note
        notes_dir = root / "internal" / "notes"
        file_path = notes_dir / "doc.md"

        # Record the previous file timestamp before replacing its contents
        previous_mtime = os.path.getmtime(file_path)

        file_path.write_text(
            _note_content("Updated Doc", "new-synthetic-term-3"),
            encoding="utf-8",
        )

        # Advance the file mtime by at least two seconds over the previous stamp
        os.utime(file_path, (previous_mtime + 2, previous_mtime + 2))

        changed_classes3, _new_stamps3 = changed(root, new_stamps)
        assert DataClass.INTERNAL in changed_classes3
        assert DataClass.RESTRICTED not in changed_classes3

        scan_class(root, DataClass.INTERNAL, internal_index)

        # Old term gone, new term present, restricted intact
        assert internal_index.search("internal-synthetic-term-1") == []
        assert len(internal_index.search("new-synthetic-term-3")) == 1
        assert len(restricted_index.search("restricted-synthetic-term-2")) == 1
