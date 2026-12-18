"""Tests for scan_class: indexing, unchanged, re-index, remove, problems, skips."""

import os
import sqlite3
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
    system_dir = root / "_system"
    system_dir.mkdir(exist_ok=True)
    db_path = system_dir / f"index-{cls.name.lower()}.sqlite"
    conn = sqlite3.connect(str(db_path), isolation_level=None)
    idx = Index(conn)
    idx.migrate()
    return idx


def _note_content(title: str = "Test Note", note_type: str = "note") -> str:
    """Return a valid note with front matter."""
    return f"---\ntype: {note_type}\ntitle: {title}\n---\n\n{title} body\n"


class TestScanClassBasic:
    """Test 1: Two valid notes are indexed and searchable."""

    def test_two_notes_indexed(self, tmp_path: Path) -> None:
        """Two valid notes are indexed (indexed == 2) and searchable with index.search."""
        root = _make_vault(
            tmp_path,
            DataClass.PUBLIC,
            {
                "a.md": _note_content("Note A"),
                "b.md": _note_content("Note B"),
            },
        )
        index = _make_index(root, DataClass.PUBLIC)
        report = scan_class(root, DataClass.PUBLIC, index)
        assert report.indexed == 2
        assert report.unchanged == 0
        assert report.removed == 0
        assert report.problems == 0
        assert report.skipped == 0
        hits = index.search("Note")
        assert len(hits) == 2

    def test_second_scan_unchanged(self, tmp_path: Path) -> None:
        """A second scan with nothing changed gives unchanged == 2, indexed == 0."""
        root = _make_vault(
            tmp_path,
            DataClass.PUBLIC,
            {
                "a.md": _note_content("Note A"),
                "b.md": _note_content("Note B"),
            },
        )
        index = _make_index(root, DataClass.PUBLIC)
        scan_class(root, DataClass.PUBLIC, index)
        report = scan_class(root, DataClass.PUBLIC, index)
        assert report.unchanged == 2
        assert report.indexed == 0

    def test_changing_note_reindexes(self, tmp_path: Path) -> None:
        """Changing a note (and its mtime via the stat stub) re-indexes it."""
        root = _make_vault(
            tmp_path,
            DataClass.PUBLIC,
            {"a.md": _note_content("Note A")},
        )
        index = _make_index(root, DataClass.PUBLIC)
        scan_class(root, DataClass.PUBLIC, index)

        # Use a stat stub that returns a different mtime
        def new_stat(fd: int) -> os.stat_result:
            orig = os.fstat(fd)
            return os.stat_result(
                (
                    orig.st_mode,
                    orig.st_ino,
                    orig.st_dev,
                    orig.st_nlink,
                    orig.st_uid,
                    orig.st_gid,
                    orig.st_size,
                    orig.st_atime,
                    orig.st_mtime + 1.0,
                    orig.st_ctime,
                )
            )

        report = scan_class(root, DataClass.PUBLIC, index, stat=new_stat)
        assert report.indexed == 1
        assert report.unchanged == 0

    def test_deleting_note_removes_from_index(self, tmp_path: Path) -> None:
        """Deleting a note file removes it from the index (removed == 1)."""
        root = _make_vault(
            tmp_path,
            DataClass.PUBLIC,
            {"a.md": _note_content("Note A"), "b.md": _note_content("Note B")},
        )
        index = _make_index(root, DataClass.PUBLIC)
        scan_class(root, DataClass.PUBLIC, index)
        (root / "public" / "notes" / "a.md").unlink()
        report = scan_class(root, DataClass.PUBLIC, index)
        assert report.removed == 1
        assert report.unchanged == 1
        rels = {r[0] for r in index.conn.execute("SELECT rel FROM notes").fetchall()}
        assert rels == {"notes/b.md"}

    def test_bad_front_matter_in_problems(self, tmp_path: Path) -> None:
        """A note with bad front matter (type: bogus) is recorded in problems."""
        root = _make_vault(
            tmp_path,
            DataClass.PUBLIC,
            {"bad.md": _note_content("Bad Note", note_type="bogus")},
        )
        index = _make_index(root, DataClass.PUBLIC)
        report = scan_class(root, DataClass.PUBLIC, index)
        assert report.problems == 1
        row = index.conn.execute(
            "SELECT rel, message FROM problems WHERE rel = ?", ("notes/bad.md",)
        ).fetchone()
        assert row is not None
        assert row[0] == "notes/bad.md"

    def test_symlink_and_hardlink_skipped(self, tmp_path: Path) -> None:
        """A symlinked note and a hard-linked note are skipped, never indexed."""
        root = _make_vault(
            tmp_path,
            DataClass.PUBLIC,
            {"a.md": _note_content("Note A")},
        )
        notes_dir = root / "public" / "notes"
        os.symlink(notes_dir / "a.md", notes_dir / "link.md")
        os.link(notes_dir / "a.md", notes_dir / "hard.md")
        index = _make_index(root, DataClass.PUBLIC)
        report = scan_class(root, DataClass.PUBLIC, index)
        # a.md now has st_nlink==2, so it's also skipped
        assert report.skipped == 3
        assert report.indexed == 0

    def test_hidden_files_and_folders_skipped(self, tmp_path: Path) -> None:
        """Hidden files and folders (.obsidian/x.md, notes/.secret.md) are never read."""
        root = _make_vault(
            tmp_path,
            DataClass.PUBLIC,
            {"a.md": _note_content("Note A")},
        )
        notes_dir = root / "public" / "notes"
        obsidian_dir = notes_dir / ".obsidian"
        obsidian_dir.mkdir()
        (obsidian_dir / "x.md").write_text(_note_content("Hidden"), encoding="utf-8")
        (notes_dir / ".secret.md").write_text(_note_content("Secret"), encoding="utf-8")
        index = _make_index(root, DataClass.PUBLIC)
        report = scan_class(root, DataClass.PUBLIC, index)
        assert report.indexed == 1
        assert report.skipped == 1

    def test_non_utf8_note_is_problem(self, tmp_path: Path) -> None:
        """A non-UTF-8 note is a problem with message 'not UTF-8'."""
        root = _make_vault(
            tmp_path,
            DataClass.PUBLIC,
            {},
        )
        notes_dir = root / "public" / "notes"
        (notes_dir / "bad.md").write_bytes(b"\xff\xfe")
        index = _make_index(root, DataClass.PUBLIC)
        report = scan_class(root, DataClass.PUBLIC, index)
        assert report.problems == 1
        row = index.conn.execute(
            "SELECT message FROM problems WHERE rel = ?", ("notes/bad.md",)
        ).fetchone()
        assert row is not None
        assert row[0] == "not UTF-8"

    def test_readme_txt_skipped(self, tmp_path: Path) -> None:
        """notes/readme.txt is skipped."""
        root = _make_vault(
            tmp_path,
            DataClass.PUBLIC,
            {"a.md": _note_content("Note A")},
        )
        notes_dir = root / "public" / "notes"
        (notes_dir / "readme.txt").write_text("readme", encoding="utf-8")
        index = _make_index(root, DataClass.PUBLIC)
        report = scan_class(root, DataClass.PUBLIC, index)
        assert report.skipped == 1
        assert report.indexed == 1

    def test_other_class_not_indexed(self, tmp_path: Path) -> None:
        """Notes of another class folder are never indexed."""
        root = _make_vault(
            tmp_path,
            DataClass.INTERNAL,
            {"a.md": _note_content("Internal Note")},
        )
        index = _make_index(root, DataClass.PUBLIC)
        report = scan_class(root, DataClass.PUBLIC, index)
        assert report.indexed == 0
        assert report.unchanged == 0


def test_note_cap_skips_rest_and_keeps_them_indexed(tmp_path: Path, monkeypatch) -> None:
    """Past MAX_NOTES the rest are skipped, not read, and not removed from the index."""
    import aiplatform.vault.scan as scan_mod

    root = _make_vault(
        tmp_path,
        DataClass.PUBLIC,
        {f"n{i}.md": _note_content(f"Note {i}") for i in range(3)},
    )
    index = _make_index(root, DataClass.PUBLIC)
    assert scan_class(root, DataClass.PUBLIC, index).indexed == 3
    monkeypatch.setattr(scan_mod, "MAX_NOTES", 2)
    for i in range(3):
        (root / "public" / "notes" / f"n{i}.md").write_text(_note_content(f"New {i}"))
    report = scan_class(
        root, DataClass.PUBLIC, index, stat=lambda fd: os.stat_result((0,) * 8 + (99.0, 99.0))
    )
    assert report.indexed == 2
    assert report.skipped == 1
    assert report.removed == 0
    assert index.conn.execute("SELECT count(*) FROM notes").fetchone()[0] == 3
