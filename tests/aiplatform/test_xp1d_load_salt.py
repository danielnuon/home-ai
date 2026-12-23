"""Tests for export_privacy: load_salt."""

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
        salt_path.write_bytes(b"0" * 31)
        os.chmod(salt_path, 0o600)
        with pytest.raises(OSError) as exc_info:
            export_privacy.load_salt(tmp_path)
        assert b"0" not in str(exc_info.value).encode()

    def test_wrong_size_33_bytes(self, tmp_path: Path) -> None:
        """A 33-byte file raises OSError (too long is not cut and accepted)."""
        salt_path = tmp_path / ".export-salt"
        salt_path.write_bytes(b"0" * 33)
        os.chmod(salt_path, 0o600)
        with pytest.raises(OSError) as exc_info:
            export_privacy.load_salt(tmp_path)
        assert b"0" not in str(exc_info.value).encode()

    def test_readable_by_others(self, tmp_path: Path) -> None:
        """Mode 0o644 raises OSError."""
        salt_path = tmp_path / ".export-salt"
        salt_path.write_bytes(b"0" * 32)
        os.chmod(salt_path, 0o644)
        with pytest.raises(OSError) as exc_info:
            export_privacy.load_salt(tmp_path)
        assert b"0" not in str(exc_info.value).encode()

    def test_symlink(self, tmp_path: Path) -> None:
        """A symlink to a valid 32-byte file raises OSError."""
        target = tmp_path / ".export-salt.target"
        target.write_bytes(b"0" * 32)
        os.chmod(target, 0o600)
        salt_path = tmp_path / ".export-salt"
        salt_path.symlink_to(target)
        with pytest.raises(OSError) as exc_info:
            export_privacy.load_salt(tmp_path)
        assert b"0" not in str(exc_info.value).encode()

    def test_directory(self, tmp_path: Path) -> None:
        """A directory raises OSError."""
        salt_path = tmp_path / ".export-salt"
        salt_path.mkdir()
        with pytest.raises(OSError) as exc_info:
            export_privacy.load_salt(tmp_path)
        assert b"0" not in str(exc_info.value).encode()

    def test_fifo(self, tmp_path: Path) -> None:
        """A FIFO raises OSError (the call must return at once)."""
        salt_path = tmp_path / ".export-salt"
        os.mkfifo(str(salt_path))
        with pytest.raises(OSError) as exc_info:
            signal.alarm(5)
            try:
                export_privacy.load_salt(tmp_path)
            finally:
                signal.alarm(0)
        assert b"0" not in str(exc_info.value).encode()

    def test_missing_root(self) -> None:
        """A missing root raises OSError."""
        with pytest.raises(OSError):
            export_privacy.load_salt(Path("/nonexistent/path"))
