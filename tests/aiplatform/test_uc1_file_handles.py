"""Tests that save closes every file descriptor it opens."""

import errno
import fcntl
import os
from contextlib import suppress
from pathlib import Path
from typing import Any

import pytest

from aiplatform.aivault.changes import Change, ChangeError, save
from tests.aiplatform.test_uc1a_read_and_save import _build_vault, _make_change

_REAL_OPEN = os.open


def _make_recording_open(fds_set: set[int]) -> Any:
    """Return a wrapper around os.open that records fds into *fds_set*."""

    def recording_open(*args: Any, **kwargs: Any) -> int:
        fd = _REAL_OPEN(*args, **kwargs)
        fds_set.add(fd)
        return fd

    return recording_open


def _make_change_with_edit(
    change_id: str = "chg-20250101-000000-aaaaaa",
) -> Change:
    """A minimal change record with one edit."""
    from aiplatform.aivault.changes import Edit

    return _make_change(
        edits=(Edit("notes/test.md", None, "sentinel"),),
        change_id=change_id,
    )


def _check_fds_closed(fds: set[int]) -> None:
    """Assert every recorded fd raises EBADF on fstat.

    Closes any leaked handles in a finally block to avoid leaks
    on the failing implementation.
    """
    try:
        for fd in fds:
            with pytest.raises(OSError) as excinfo:
                os.fstat(fd)
            assert excinfo.value.errno == errno.EBADF
    finally:
        for fd in fds:
            with suppress(OSError):
                os.close(fd)


class TestFileHandles:
    """Verify every fd opened by save is closed after the call returns."""

    def test_successful_save_closes_all_fds(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """All fds are closed after a successful save."""
        vault = _build_vault(tmp_path)
        change = _make_change_with_edit()

        fds: set[int] = set()
        with monkeypatch.context() as mp:
            mp.setattr(os, "open", _make_recording_open(fds), raising=False)
            save(vault, change)

        _check_fds_closed(fds)

    def test_fsync_error_closes_all_fds(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """All fds are closed when os.fsync raises."""
        monkeypatch.delattr(fcntl, "F_FULLFSYNC", raising=False)
        vault = _build_vault(tmp_path)
        change = _make_change_with_edit()

        fds: set[int] = set()
        with monkeypatch.context() as mp:
            mp.setattr(os, "open", _make_recording_open(fds), raising=False)
            mp.setattr(
                os,
                "fsync",
                lambda fd: (_ for _ in ()).throw(OSError("fsync fail")),
            )
            with pytest.raises(ChangeError, match="couldn't be recorded"):
                save(vault, change)

        _check_fds_closed(fds)

    def test_replace_error_closes_all_fds(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """All fds are closed when os.replace raises."""
        vault = _build_vault(tmp_path)
        change = _make_change_with_edit()

        fds: set[int] = set()
        with monkeypatch.context() as mp:
            mp.setattr(os, "open", _make_recording_open(fds), raising=False)
            mp.setattr(
                os,
                "replace",
                lambda *a, **kw: (_ for _ in ()).throw(OSError("replace fail")),
            )
            with pytest.raises(ChangeError, match="couldn't be recorded"):
                save(vault, change)

        _check_fds_closed(fds)

    def test_fsync_error_preserves_previous_record(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A fsync error leaves a previously saved record intact."""
        monkeypatch.delattr(fcntl, "F_FULLFSYNC", raising=False)
        vault = _build_vault(tmp_path)
        old_change = _make_change_with_edit(change_id="chg-20250101-000000-aaaaaa")
        save(vault, old_change)

        new_change = _make_change_with_edit(change_id="chg-20250101-000001-bbbbbb")

        fds: set[int] = set()
        with monkeypatch.context() as mp:
            mp.setattr(os, "open", _make_recording_open(fds), raising=False)
            mp.setattr(
                os,
                "fsync",
                lambda fd: (_ for _ in ()).throw(OSError("fsync fail")),
            )
            with pytest.raises(ChangeError, match="couldn't be recorded"):
                save(vault, new_change)

        # Old record still exists
        old_path = vault / "_system" / "changes" / f"{old_change.id}.json"
        assert old_path.exists()

        # No temp files
        changes_dir = vault / "_system" / "changes"
        tmp_files = list(changes_dir.glob(".*.tmp"))
        assert len(tmp_files) == 0

    def test_replace_error_preserves_previous_record(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A replace error leaves a previously saved record intact."""
        vault = _build_vault(tmp_path)
        old_change = _make_change_with_edit(change_id="chg-20250101-000000-aaaaaa")
        save(vault, old_change)

        new_change = _make_change_with_edit(change_id="chg-20250101-000001-bbbbbb")

        fds: set[int] = set()
        with monkeypatch.context() as mp:
            mp.setattr(os, "open", _make_recording_open(fds), raising=False)
            mp.setattr(
                os,
                "replace",
                lambda *a, **kw: (_ for _ in ()).throw(OSError("replace fail")),
            )
            with pytest.raises(ChangeError, match="couldn't be recorded"):
                save(vault, new_change)

        # Old record still exists
        old_path = vault / "_system" / "changes" / f"{old_change.id}.json"
        assert old_path.exists()

        # No temp files
        changes_dir = vault / "_system" / "changes"
        tmp_files = list(changes_dir.glob(".*.tmp"))
        assert len(tmp_files) == 0
