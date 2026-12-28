"""Reject a partial note before indexing or storing a digest.

RED cases against a truncated scan: a note padded to exactly MAX_NOTE_BYTES
succeeds, one byte over fails with a generic problem, and a guarded reader
that returns at most 37 bytes per os.read still indexes correctly.
"""

import hashlib
import os
from pathlib import Path

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.index import Index
from aiplatform.vault.layout import class_dir
from aiplatform.vault.notes import MAX_NOTE_BYTES
from aiplatform.vault.scan import scan_class

# Helpers copied from test_same_stamp_edit.py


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


class TestCompleteBytesExactLimit:
    """A well-formed note padded to exactly MAX_NOTE_BYTES succeeds."""

    def test_exact_max_bytes_succeeds(self, tmp_path: Path) -> None:
        """A note padded to exactly MAX_NOTE_BYTES is indexed with a full digest."""
        base = _note_content("Limit Note", "content")
        body = "x" * (MAX_NOTE_BYTES - len(base.encode("utf-8")))
        full_text = base + body
        assert len(full_text.encode("utf-8")) == MAX_NOTE_BYTES

        root = _make_vault(
            tmp_path,
            DataClass.INTERNAL,
            {"doc.md": full_text},
        )
        index = _make_index(root, DataClass.INTERNAL)
        report = scan_class(root, DataClass.INTERNAL, index)

        assert report.indexed == 1
        assert report.problems == 0
        assert report.unchanged == 0

        hits = index.search("content")
        assert len(hits) == 1
        assert hits[0].rel == "notes/doc.md"

        # The indexed digest covers every byte of the file
        rows = index.conn.execute(
            "SELECT digest, body FROM notes WHERE rel = ?", ("notes/doc.md",)
        ).fetchall()
        assert len(rows) == 1
        stored_digest, _stored_body = rows[0]

        file_path = root / "internal" / "notes" / "doc.md"
        actual_bytes = file_path.read_bytes()
        expected_digest = hashlib.sha256(actual_bytes).hexdigest()
        assert stored_digest == expected_digest


class TestCompleteBytesOverLimit:
    """A note one byte over MAX_NOTE_BYTES is rejected."""

    def test_one_byte_over_fails(self, tmp_path: Path) -> None:
        """A note exceeding MAX_NOTE_BYTES by one byte is rejected with a problem."""
        # Build a synthetic note of exactly MAX_NOTE_BYTES containing
        # baseline-term, the Over Limit Note title, and content marker.
        preamble = _note_content("Over Limit Note", "baseline-term content")
        filler = "x" * (MAX_NOTE_BYTES - len(preamble.encode("utf-8")))
        full_text = preamble + filler
        assert len(full_text.encode("utf-8")) == MAX_NOTE_BYTES

        root = _make_vault(
            tmp_path,
            DataClass.INTERNAL,
            {"doc.md": full_text},
        )
        index = _make_index(root, DataClass.INTERNAL)

        # First scan: the exact-limit note should succeed.
        report = scan_class(root, DataClass.INTERNAL, index)
        assert report.indexed == 1
        assert report.problems == 0
        assert report.unchanged == 0

        hits = index.search("baseline-term")
        assert len(hits) == 1
        assert hits[0].rel == "notes/doc.md"

        # Save mtime_ns before appending.
        file_path = root / "internal" / "notes" / "doc.md"
        stat_before = os.stat(file_path)
        mtime_ns_before = stat_before.st_mtime_ns

        # Append exactly one ASCII space byte.
        with open(file_path, "ab") as f:
            f.write(b" ")

        # Restore the original mtime so the timestamp is unchanged.
        os.utime(file_path, ns=(mtime_ns_before, mtime_ns_before))

        # Assert exact byte count and unchanged timestamp.
        stat_after = os.stat(file_path)
        assert stat_after.st_size == MAX_NOTE_BYTES + 1
        assert stat_after.st_mtime_ns == mtime_ns_before

        # Scan again: now it is over-limit and should fail.
        report2 = scan_class(root, DataClass.INTERNAL, index)
        assert report2.problems == 1
        assert report2.indexed == 0
        assert report2.unchanged == 0

        # Old note and FTS term are gone.
        old_hits = index.search("baseline-term")
        assert len(old_hits) == 0

        # Problem message is short and generic, no title or note contents.
        rows = index.conn.execute(
            "SELECT message FROM problems WHERE rel = ?", ("notes/doc.md",)
        ).fetchall()
        assert len(rows) == 1
        msg = rows[0][0]
        assert len(msg) < 100
        assert "content" not in msg
        assert "Over Limit Note" not in msg

    def test_partial_read_over_limit_fails(self, tmp_path: Path, monkeypatch) -> None:
        """A note of MAX_NOTE_BYTES + 20 bytes with short reads is rejected with a problem."""
        # Build a synthetic note of MAX_NOTE_BYTES + 20 bytes.
        preamble = _note_content("Over Limit Note", "baseline-term content")
        filler_len = MAX_NOTE_BYTES + 20 - len(preamble.encode("utf-8"))
        assert filler_len > 0
        full_text = preamble + "x" * filler_len
        assert len(full_text.encode("utf-8")) == MAX_NOTE_BYTES + 20

        root = _make_vault(
            tmp_path,
            DataClass.INTERNAL,
            {"doc.md": full_text},
        )
        index = _make_index(root, DataClass.INTERNAL)

        # Wrap os.read to return at most 8192 bytes per call, only for the note's inode.
        original_read = os.read
        call_log: list[tuple[int, int, int]] = []

        def limited_read(fd: int, n: int) -> bytes:
            """Read at most 8192 bytes, tracking calls for the note's inode."""
            stats = os.fstat(fd)
            call_log.append((stats.st_ino, n, 0))
            data = original_read(fd, min(n, 8192))
            call_log[-1] = (stats.st_ino, n, len(data))
            return data

        # Scope the monkeypatch with monkeypatch.context around the scan only.
        with monkeypatch.context() as mp:
            mp.setattr(os, "read", limited_read)
            report = scan_class(root, DataClass.INTERNAL, index)

        # Assert multiple calls were made to os.read.
        assert len(call_log) > 1

        # Each call requests a positive n at most MAX_NOTE_BYTES + 1 minus bytes already returned.
        bytes_so_far = 0
        for _ino, n, returned in call_log:
            assert n > 0
            assert n <= MAX_NOTE_BYTES + 1 - bytes_so_far
            bytes_so_far += returned

        # Exactly MAX_NOTE_BYTES + 1 bytes returned in total.
        total_returned = sum(r for _, _, r in call_log)
        assert total_returned == MAX_NOTE_BYTES + 1

        # The scan should have exactly one problem.
        assert report.problems == 1
        assert report.indexed == 0

        # Problem message is nonblank and generic, no note body.
        rows = index.conn.execute(
            "SELECT message FROM problems WHERE rel = ?", ("notes/doc.md",)
        ).fetchall()
        assert len(rows) == 1
        msg = rows[0][0]
        assert len(msg) > 0
        assert "content" not in msg
        assert "Over Limit Note" not in msg


class TestCompleteBytesTruncatedRead:
    """A guarded reader that returns at most 37 bytes per os.read still indexes correctly."""

    def test_truncated_read_indexes_correctly(self, tmp_path: Path, monkeypatch) -> None:
        """os.read returning at most 37 bytes per call still indexes a note with a unique term."""
        unique_word = "truncated-search-term-xyz"
        base = _note_content("Truncated Note", f"some preamble {unique_word}")
        # A modest note, well under the cap
        assert len(base.encode("utf-8")) < 10_000

        root = _make_vault(
            tmp_path,
            DataClass.INTERNAL,
            {"doc.md": base},
        )

        index = _make_index(root, DataClass.INTERNAL)

        # Wrap os.read to return at most 37 bytes per call
        original_read = os.read

        def limited_read(fd: int, n: int) -> bytes:
            """Read at most 37 bytes regardless of n."""
            return original_read(fd, min(n, 37))

        # Scope the monkeypatch with monkeypatch.context around the scan only.
        with monkeypatch.context() as mp:
            mp.setattr(os, "read", limited_read)
            report = scan_class(root, DataClass.INTERNAL, index)

        assert report.indexed == 1
        assert report.problems == 0

        # The indexed digest covers every byte of the file
        rows = index.conn.execute(
            "SELECT digest, body FROM notes WHERE rel = ?", ("notes/doc.md",)
        ).fetchall()
        assert len(rows) == 1
        stored_digest, _stored_body = rows[0]

        # Read the actual file bytes and verify digest
        file_path = root / "internal" / "notes" / "doc.md"
        actual_bytes = file_path.read_bytes()
        expected_digest = hashlib.sha256(actual_bytes).hexdigest()
        assert stored_digest == expected_digest

        # Search returns the note
        hits = index.search(unique_word)
        assert len(hits) == 1
        assert hits[0].rel == "notes/doc.md"
