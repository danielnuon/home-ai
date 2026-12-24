"""Tests for export_privacy: load_salt."""

import errno
import importlib.util
import os
import signal
import stat
import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
spec = importlib.util.spec_from_file_location("export_privacy", LOCAL_CODER / "export_privacy.py")
assert spec is not None and spec.loader is not None
export_privacy = importlib.util.module_from_spec(spec)
sys.modules["export_privacy"] = export_privacy
spec.loader.exec_module(export_privacy)

KEY = b"K7" * 16
"""A made-up key whose text would show if an error held it."""


class TestLoadSalt:
    """Tests for load_salt function."""

    def test_create_and_reuse(self, tmp_path: Path) -> None:
        """First call creates .export-salt with 32 bytes and mode 0o600.

        A second call returns the same bytes, and no .export-salt.tmp.* file is left.
        """
        salt1 = export_privacy.load_salt(tmp_path)
        assert len(salt1) == 32
        salt_path = tmp_path / ".export-salt"
        assert salt_path.exists()
        mode = stat.S_IMODE(salt_path.stat().st_mode)
        assert mode == 0o600
        salt2 = export_privacy.load_salt(tmp_path)
        assert salt2 == salt1
        for f in tmp_path.iterdir():
            assert not f.name.startswith(".export-salt.tmp.")

    def test_existing_valid_file_not_replaced(self, tmp_path: Path) -> None:
        """A valid file that is already there (32 bytes, mode 600) is read, not replaced."""
        salt_path = tmp_path / ".export-salt"
        salt_path.write_bytes(b"0" * 32)
        os.chmod(salt_path, 0o600)
        salt = export_privacy.load_salt(tmp_path)
        assert salt == b"0" * 32

    def test_wrong_size_31_bytes(self, tmp_path: Path) -> None:
        """A 31-byte file raises OSError."""
        salt_path = tmp_path / ".export-salt"
        salt_path.write_bytes(KEY[:31])
        os.chmod(salt_path, 0o600)
        with pytest.raises(OSError) as exc_info:
            export_privacy.load_salt(tmp_path)
        assert "K7K7" not in str(exc_info.value)

    def test_wrong_size_33_bytes(self, tmp_path: Path) -> None:
        """A 33-byte file raises OSError (too long is not cut and accepted)."""
        salt_path = tmp_path / ".export-salt"
        salt_path.write_bytes(KEY + b"K")
        os.chmod(salt_path, 0o600)
        with pytest.raises(OSError) as exc_info:
            export_privacy.load_salt(tmp_path)
        assert "K7K7" not in str(exc_info.value)

    @pytest.mark.parametrize("mode", [0o644, 0o640, 0o620, 0o604])
    def test_readable_by_others(self, tmp_path: Path, mode: int) -> None:
        """Any group or other permission raises OSError."""
        salt_path = tmp_path / ".export-salt"
        salt_path.write_bytes(KEY)
        os.chmod(salt_path, mode)
        with pytest.raises(OSError) as exc_info:
            export_privacy.load_salt(tmp_path)
        assert "K7K7" not in str(exc_info.value)

    def test_symlink(self, tmp_path: Path) -> None:
        """A symlink to a valid 32-byte file raises OSError."""
        target = tmp_path / ".export-salt.target"
        target.write_bytes(KEY)
        os.chmod(target, 0o600)
        salt_path = tmp_path / ".export-salt"
        salt_path.symlink_to(target)
        with pytest.raises(OSError) as exc_info:
            export_privacy.load_salt(tmp_path)
        assert "K7K7" not in str(exc_info.value)

    def test_directory(self, tmp_path: Path) -> None:
        """A directory raises OSError."""
        salt_path = tmp_path / ".export-salt"
        salt_path.mkdir()
        with pytest.raises(OSError):
            export_privacy.load_salt(tmp_path)

    def test_fifo(self, tmp_path: Path) -> None:
        """A FIFO raises OSError (the call must return at once)."""
        salt_path = tmp_path / ".export-salt"
        os.mkfifo(str(salt_path))
        with pytest.raises(OSError):
            signal.alarm(5)
            try:
                export_privacy.load_salt(tmp_path)
            finally:
                signal.alarm(0)

    def test_missing_root(self) -> None:
        """A missing root raises OSError."""
        with pytest.raises(OSError):
            export_privacy.load_salt(Path("/nonexistent/path"))

    def test_os_write_enospc(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """os.write raises ENOSPC: load_salt raises OSError and tmp_path is empty."""

        def failing_write(fd: int, data: bytes) -> int:
            raise OSError(errno.ENOSPC, "full")

        monkeypatch.setattr(os, "write", failing_write)
        with pytest.raises(OSError, match="full"):
            export_privacy.load_salt(tmp_path)
        assert list(tmp_path.iterdir()) == []

    def test_os_link_enospc(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """os.link raises the same error: same two assertions."""

        def failing_link(src: str, dst: str) -> None:
            raise OSError(errno.ENOSPC, "full")

        monkeypatch.setattr(os, "link", failing_link)
        with pytest.raises(OSError, match="full"):
            export_privacy.load_salt(tmp_path)
        assert list(tmp_path.iterdir()) == []

    def test_os_write_short(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """os.write writes at most 10 bytes: key has 32 bytes and equals file bytes."""
        real_write = os.write

        def short_write(fd: int, data: bytes) -> int:
            return real_write(fd, data[:10])

        monkeypatch.setattr(os, "write", short_write)
        salt = export_privacy.load_salt(tmp_path)
        assert len(salt) == 32
        salt_path = tmp_path / ".export-salt"
        assert salt == salt_path.read_bytes()

    def test_os_link_creates_target(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """os.link creates target first: load_salt returns b'R' * 32, only .export-salt remains."""
        real_link = os.link

        def link_creates_target(src: str, dst: str) -> None:
            salt_path = tmp_path / ".export-salt"
            if not salt_path.exists():
                salt_path.write_bytes(b"R" * 32)
                os.chmod(salt_path, 0o600)
            real_link(src, dst)

        monkeypatch.setattr(os, "link", link_creates_target)
        salt = export_privacy.load_salt(tmp_path)
        assert salt == b"R" * 32
        files = [f.name for f in tmp_path.iterdir()]
        assert files == [".export-salt"]

    def test_wrong_owner(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """os.getuid patched to real uid + 1: raises OSError matching 'wrong owner'."""
        salt_path = tmp_path / ".export-salt"
        salt_path.write_bytes(KEY)
        os.chmod(salt_path, 0o600)
        real_uid = os.getuid()

        monkeypatch.setattr(os, "getuid", lambda: real_uid + 1)
        with pytest.raises(OSError, match="wrong owner") as exc_info:
            export_privacy.load_salt(tmp_path)
        assert "K7K7" not in str(exc_info.value)
