"""Detect an equal-length note replacement with the timestamp preserved.

Regression: mtime alone does not prove contents are unchanged. When a file is
replaced atomically with the same byte count and the same mtime, the scanner
must still detect the content change and update the index.
"""

import os
from pathlib import Path

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.index import Index
from aiplatform.vault.layout import class_dir
from aiplatform.vault.scan import scan_class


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
    import sqlite3

    conn = sqlite3.connect(":memory:", isolation_level=None)
    idx = Index(conn)
    idx.migrate()
    return idx


def _note_content(title: str, body: str) -> str:
    """Return a valid note with front matter."""
    return f"---\ntype: note\ntitle: {title}\n---\n\n{body}\n"


class TestSameStampEdit:
    """Test: replacing a note with same byte count and same mtime is detected."""

    def test_same_byte_count_same_mtime_detected(self, tmp_path: Path) -> None:
        """Replacing a note with identical byte count and mtime updates the index.

        This is a red regression: the scanner must detect content changes even
        when the mtime is preserved (e.g. by an editor that keeps the original
        timestamp). The old term should be absent and the new term should be found.
        """
        # Create a note with a unique initial search term
        old_body = "old-unique-term-alpha-xyz"
        old_content = _note_content("Same Stamp Note", old_body)

        root = _make_vault(
            tmp_path,
            DataClass.INTERNAL,
            {"doc.md": old_content},
        )

        index = _make_index(root, DataClass.INTERNAL)

        # Initial scan
        scan_class(root, DataClass.INTERNAL, index)

        # Verify initial state: old term is found
        hits = index.search("old-unique-term-alpha-xyz")
        assert len(hits) == 1
        assert hits[0].rel == "notes/doc.md"

        # Record the original mtime
        notes_dir = root / "internal" / "notes"
        file_path = notes_dir / "doc.md"
        original_mtime_ns = os.stat(file_path).st_mtime_ns

        # Create a replacement note with the same byte count but different content
        new_body = "new-unique-term-beta-uvw"
        new_content = _note_content("Same Stamp Note", new_body)

        # Ensure same byte count by padding or truncating
        old_bytes = old_content.encode("utf-8")
        new_bytes = new_content.encode("utf-8")

        if len(new_bytes) < len(old_bytes):
            # Pad with spaces to match byte count
            new_bytes = new_bytes + b" " * (len(old_bytes) - len(new_bytes))
        elif len(new_bytes) > len(old_bytes):
            # Truncate body to match byte count
            excess = len(new_bytes) - len(old_bytes)
            # Find a safe truncation point in the body (after front matter)
            fm_end = new_content.index("\n\n") + 2
            new_content = new_content[:fm_end] + new_body[: len(new_body) - excess] + "\n"
            new_bytes = new_content.encode("utf-8")

        # Write the replacement file
        file_path.write_bytes(new_bytes)

        # Reset file mtime exactly to the original using os.utime(ns=...)
        os.utime(file_path, ns=(int(original_mtime_ns), int(original_mtime_ns)))

        # Scan again - the scanner must detect the content change
        scan_class(root, DataClass.INTERNAL, index)

        # After the fix: old term should be absent, new term should be found
        old_hits = index.search("old-unique-term-alpha-xyz")
        assert len(old_hits) == 0, "Old term should be absent after content replacement"

        new_hits = index.search("new-unique-term-beta-uvw")
        assert len(new_hits) == 1, "New term should be found after content replacement"
        assert new_hits[0].rel == "notes/doc.md"

    def test_subsequent_unchanged_scan(self, tmp_path: Path) -> None:
        """A subsequent unedited scan reports unchanged after same-stamp edit."""
        old_body = "old-unique-term-gamma-123"
        old_content = _note_content("Unchanged Scan Note", old_body)

        root = _make_vault(
            tmp_path,
            DataClass.INTERNAL,
            {"doc.md": old_content},
        )

        index = _make_index(root, DataClass.INTERNAL)

        # Initial scan
        scan_class(root, DataClass.INTERNAL, index)

        # Verify initial state
        assert len(index.search("old-unique-term-gamma-123")) == 1

        # Record the original mtime
        notes_dir = root / "internal" / "notes"
        file_path = notes_dir / "doc.md"
        original_mtime_ns = os.stat(file_path).st_mtime_ns

        # Replace with same byte count, same mtime
        new_body = "new-unique-term-delta-456"
        new_content = _note_content("Unchanged Scan Note", new_body)

        old_bytes = old_content.encode("utf-8")
        new_bytes = new_content.encode("utf-8")

        if len(new_bytes) < len(old_bytes):
            new_bytes = new_bytes + b" " * (len(old_bytes) - len(new_bytes))
        elif len(new_bytes) > len(old_bytes):
            excess = len(new_bytes) - len(old_bytes)
            fm_end = new_content.index("\n\n") + 2
            new_content = new_content[:fm_end] + new_body[: len(new_body) - excess] + "\n"
            new_bytes = new_content.encode("utf-8")

        file_path.write_bytes(new_bytes)
        os.utime(file_path, ns=(int(original_mtime_ns), int(original_mtime_ns)))

        # Scan again - should detect the change
        scan_class(root, DataClass.INTERNAL, index)

        # Old term gone, new term present
        assert len(index.search("old-unique-term-gamma-123")) == 0
        assert len(index.search("new-unique-term-delta-456")) == 1

        # A subsequent scan without any changes should report unchanged
        scan_class(root, DataClass.INTERNAL, index)

        # State should be stable
        assert len(index.search("old-unique-term-gamma-123")) == 0
        assert len(index.search("new-unique-term-delta-456")) == 1

    def test_in_place_body_change_same_size_mtime(self, tmp_path: Path) -> None:
        """In-place body change matching original file size and mtime is detected.

        Demonstrates that writing in-place (same file, same size, same mtime)
        is also detected by the scanner.
        """
        old_body = "old-unique-term-epsilon-789"
        old_content = _note_content("InPlace Note", old_body)

        root = _make_vault(
            tmp_path,
            DataClass.INTERNAL,
            {"doc.md": old_content},
        )

        index = _make_index(root, DataClass.INTERNAL)

        # Initial scan
        scan_class(root, DataClass.INTERNAL, index)

        # Verify initial state
        assert len(index.search("old-unique-term-epsilon-789")) == 1

        # Record the original mtime
        notes_dir = root / "internal" / "notes"
        file_path = notes_dir / "doc.md"
        original_mtime_ns = os.stat(file_path).st_mtime_ns

        # Create replacement with same byte count
        new_body = "new-unique-term-zeta-012"
        new_content = _note_content("InPlace Note", new_body)

        old_bytes = old_content.encode("utf-8")
        new_bytes = new_content.encode("utf-8")

        if len(new_bytes) < len(old_bytes):
            new_bytes = new_bytes + b" " * (len(old_bytes) - len(new_bytes))
        elif len(new_bytes) > len(old_bytes):
            excess = len(new_bytes) - len(old_bytes)
            fm_end = new_content.index("\n\n") + 2
            new_content = new_content[:fm_end] + new_body[: len(new_body) - excess] + "\n"
            new_bytes = new_content.encode("utf-8")

        # In-place write: open the file and write directly
        with open(file_path, "wb") as f:
            f.write(new_bytes)

        # Reset mtime exactly to original
        os.utime(file_path, ns=(int(original_mtime_ns), int(original_mtime_ns)))

        # Scan again - should detect the change
        scan_class(root, DataClass.INTERNAL, index)

        # Old term should be absent, new term should be found
        old_hits = index.search("old-unique-term-epsilon-789")
        assert len(old_hits) == 0, "Old term should be absent after in-place content replacement"

        new_hits = index.search("new-unique-term-zeta-012")
        assert len(new_hits) == 1, "New term should be found after in-place content replacement"
        assert new_hits[0].rel == "notes/doc.md"
