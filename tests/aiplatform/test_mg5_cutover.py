"""Tests for the cutover marker module."""

import json
import os
import stat
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import pytest

from aiplatform.vault.cutover import MOVED_TABLES, VERSION, moved, write_marker


class TestMoved:
    """Tests for the moved function."""

    def test_missing_file(self, tmp_path: Path) -> None:
        """Moved is False for a missing file."""
        marker = tmp_path / "nonexistent.json"
        assert moved(marker) is False

    def test_missing_folder(self, tmp_path: Path) -> None:
        """Moved is False for a missing folder."""
        marker = tmp_path / "nonexistent_dir" / "file.json"
        assert moved(marker) is False

    def test_existing_file(self, tmp_path: Path) -> None:
        """Moved is True for a file."""
        marker = tmp_path / "marker.json"
        marker.write_text("{}")
        assert moved(marker) is True

    def test_empty_file(self, tmp_path: Path) -> None:
        """Moved is True for an empty file."""
        marker = tmp_path / "marker.json"
        marker.touch()
        assert moved(marker) is True

    def test_folder(self, tmp_path: Path) -> None:
        """Moved is True for a folder."""
        marker = tmp_path / "marker_dir"
        marker.mkdir()
        assert moved(marker) is True

    def test_dangling_symlink(self, tmp_path: Path) -> None:
        """Moved is True for a dangling symlink at that path."""
        marker = tmp_path / "marker_link"
        marker.symlink_to(tmp_path / "nonexistent_target")
        assert moved(marker) is True

    def test_permission_error_raised(self, tmp_path: Path) -> None:
        """os.lstat patched to raise PermissionError: moved raises it."""
        marker = tmp_path / "marker.json"
        marker.touch()
        with (
            patch("os.lstat", side_effect=PermissionError("denied")),
            pytest.raises(PermissionError),
        ):
            moved(marker)


class TestWriteMarker:
    """Tests for the write_marker function."""

    def _make_counts(self) -> dict[str, int]:
        return {t: 1 for t in MOVED_TABLES}

    def _make_when(self) -> datetime:
        return datetime(2024, 1, 15, 10, 30, 0, tzinfo=UTC)

    def test_json_keys_and_structure(self, tmp_path: Path) -> None:
        """The JSON has exactly the right keys and structure."""
        marker = tmp_path / "marker.json"
        counts = self._make_counts()
        when = self._make_when()
        write_marker(counts, when, marker)

        data = json.loads(marker.read_text())
        assert set(data.keys()) == {"version", "migrated_at", "counts", "total"}
        assert data["version"] == VERSION
        assert data["total"] == sum(counts.values())
        assert list(data["counts"].keys()) == sorted(data["counts"].keys())

    def test_mode_is_0o644(self, tmp_path: Path) -> None:
        """The mode is 0o644."""
        marker = tmp_path / "marker.json"
        counts = self._make_counts()
        when = self._make_when()
        write_marker(counts, when, marker)
        mode = stat.S_IMODE(os.stat(marker).st_mode)
        assert mode == 0o644

    def test_moved_is_true_after_write(self, tmp_path: Path) -> None:
        """Moved is now True."""
        marker = tmp_path / "marker.json"
        counts = self._make_counts()
        when = self._make_when()
        write_marker(counts, when, marker)
        assert moved(marker) is True

    @pytest.mark.parametrize(
        ("counts", "when", "error_msg"),
        [
            ({"extra": 1}, None, "counts keys must be exactly MOVED_TABLES"),
            (
                {
                    "extra": 1,
                    "assets": 1,
                    "cases": 1,
                    "leads": 1,
                    "obligations": 1,
                    "projects": 1,
                },
                None,
                "counts keys must be exactly MOVED_TABLES",
            ),
            (
                {
                    "assets": -1,
                    "cases": 0,
                    "leads": 0,
                    "obligations": 0,
                    "projects": 0,
                },
                None,
                "count for assets is negative",
            ),
            (
                {
                    "assets": True,
                    "cases": 0,
                    "leads": 0,
                    "obligations": 0,
                    "projects": 0,
                },
                None,
                "count for assets is bool, not int",
            ),
            (
                {
                    "assets": 1.5,
                    "cases": 0,
                    "leads": 0,
                    "obligations": 0,
                    "projects": 0,
                },
                None,
                "count for assets is not int",
            ),
        ],
    )
    def test_value_errors_no_file_made(
        self, tmp_path: Path, counts: dict, when, error_msg: str
    ) -> None:
        """Parametrized ValueError with no file made."""
        marker = tmp_path / "marker.json"
        if when is None:
            when = self._make_when()
        with pytest.raises(ValueError, match=error_msg):
            write_marker(counts, when, marker)
        assert not marker.exists()

    def test_naive_when_raises(self, tmp_path: Path) -> None:
        """A time without a zone raises ValueError."""
        marker = tmp_path / "marker.json"
        counts = self._make_counts()
        when = datetime(2024, 1, 15, 10, 30, 0)  # naive
        with pytest.raises(ValueError, match="when must carry a time zone"):
            write_marker(counts, when, marker)
        assert not marker.exists()

    def test_file_already_exists(self, tmp_path: Path) -> None:
        """A file already there: FileExistsError, its bytes are unchanged."""
        marker = tmp_path / "marker.json"
        marker.write_text("original content")
        counts = self._make_counts()
        when = self._make_when()
        with pytest.raises(FileExistsError):
            write_marker(counts, when, marker)
        assert marker.read_text() == "original content"

    def test_symlink_already_exists(self, tmp_path: Path) -> None:
        """A symlink there: FileExistsError, its target is not made."""
        marker = tmp_path / "marker_link"
        target = tmp_path / "target"
        marker.symlink_to(target)
        counts = self._make_counts()
        when = self._make_when()
        with pytest.raises(FileExistsError):
            write_marker(counts, when, marker)
        assert not target.exists()

    def test_fsync_raises(self, tmp_path: Path) -> None:
        """os.fsync patched to raise OSError: it is raised and the file is gone."""
        marker = tmp_path / "marker.json"
        counts = self._make_counts()
        when = self._make_when()
        with (
            patch("os.fsync", side_effect=OSError("fsync failed")),
            pytest.raises(OSError, match="fsync failed"),
        ):
            write_marker(counts, when, marker)
        assert not marker.exists()

    def test_migrated_at_value(self, tmp_path: Path) -> None:
        """The migrated_at field is the ISO 8601 string with seconds."""
        marker = tmp_path / "marker.json"
        counts = self._make_counts()
        when = self._make_when()
        write_marker(counts, when, marker)
        data = json.loads(marker.read_text())
        assert data["migrated_at"] == "2024-01-15T10:30:00+00:00"

    def test_mode_with_umask(self, tmp_path: Path) -> None:
        """The mode is 0o644 even when umask is restrictive."""
        marker = tmp_path / "marker.json"
        counts = self._make_counts()
        when = self._make_when()
        old_umask = os.umask(0o077)
        try:
            write_marker(counts, when, marker)
        finally:
            os.umask(old_umask)
        mode = stat.S_IMODE(os.stat(marker).st_mode)
        assert mode == 0o644

    def test_os_write_partial(self, tmp_path: Path) -> None:
        """os.write writes at most 10 bytes per call: the JSON is whole."""
        marker = tmp_path / "marker.json"
        counts = self._make_counts()
        when = self._make_when()

        original_write = os.write

        def limited_write(fd: int, data: bytes) -> int:
            return original_write(fd, data[:10])

        with patch("os.write", side_effect=limited_write):
            write_marker(counts, when, marker)

        data = json.loads(marker.read_text())
        assert data["version"] == VERSION
        assert data["total"] == sum(counts.values())
        assert data["migrated_at"] == "2024-01-15T10:30:00+00:00"

    def test_os_fchmod_raises(self, tmp_path: Path) -> None:
        """os.fchmod raises OSError: it is raised and the file is gone."""
        marker = tmp_path / "marker.json"
        counts = self._make_counts()
        when = self._make_when()
        with (
            patch("os.fchmod", side_effect=OSError("fchmod failed")),
            pytest.raises(OSError, match="fchmod failed"),
        ):
            write_marker(counts, when, marker)
        assert not marker.exists()
