"""Tests for the desk helpers: as_owner and tools_running."""

import pwd
import socket
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch

from aiplatform.vault import migration_run


class TestAsOwner:
    """Tests for the as_owner function."""

    def test_as_owner_calls_subprocess_run_with_correct_args(self) -> None:
        """as_owner passes argv as positional and the documented kwargs to subprocess.run."""
        mock_run = subprocess.CompletedProcess(
            args=["cmd"], returncode=0, stdout=b"out", stderr=b"err"
        )
        mock_getpwnam = pwd.struct_passwd(
            ("owner", "*", 1000, 1000, "", "/home/owner", "/bin/bash")
        )
        with (
            patch.object(subprocess, "run", return_value=mock_run) as mock_subprocess_run,
            patch("pwd.getpwnam", return_value=mock_getpwnam) as mock_getpwnam,
        ):
            result = migration_run.as_owner(["my", "cmd"], b"input data")

        assert result is mock_run
        mock_subprocess_run.assert_called_once_with(
            ["my", "cmd"],
            input=b"input data",
            user="owner",
            group=1000,
            extra_groups=["vault-internal"],
            env={"PATH": "/usr/bin:/bin"},
            cwd="/",
            capture_output=True,
            timeout=300,
            check=False,
        )
        mock_getpwnam.assert_called_once_with("owner")
        # Verify shell is not among the keyword arguments
        call_kwargs = mock_subprocess_run.call_args[1]
        assert "shell" not in call_kwargs

    def test_as_owner_returns_subprocess_result(self) -> None:
        """as_owner returns what subprocess.run returned."""
        mock_run = subprocess.CompletedProcess(
            args=["test"], returncode=1, stdout=b"", stderr=b"error"
        )
        mock_getpwnam = pwd.struct_passwd(
            ("owner", "*", 1000, 1000, "", "/home/owner", "/bin/bash")
        )
        with (
            patch.object(subprocess, "run", return_value=mock_run) as mock_subprocess_run,
            patch("pwd.getpwnam", return_value=mock_getpwnam),
        ):
            result = migration_run.as_owner(["test"], b"")

        mock_subprocess_run.assert_called_once()
        assert result.returncode == 1


class TestToolsRunning:
    """Tests for the tools_running function."""

    def test_tools_running_false_for_missing_path(self) -> None:
        """tools_running is False for a missing path."""
        result = migration_run.tools_running(Path("/nonexistent/path.sock"))
        assert result is False

    def test_tools_running_false_for_closed_listener(self) -> None:
        """tools_running is False for a socket file whose listener was closed."""
        with tempfile.TemporaryDirectory() as tmpdir:
            sock_path = Path(tmpdir) / "test.sock"
            # Create a socket file but don't listen
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.bind(str(sock_path))
                # Close without listening
            result = migration_run.tools_running(sock_path)
            assert result is False

    def test_tools_running_true_for_listening_socket(self) -> None:
        """tools_running is True for a listening socket."""
        with tempfile.TemporaryDirectory() as tmpdir:
            sock_path = Path(tmpdir) / "test.sock"
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.bind(str(sock_path))
                s.listen(1)
                result = migration_run.tools_running(sock_path)
                assert result is True

    def test_tools_running_true_for_permission_error(self) -> None:
        """tools_running is True when connect raises PermissionError."""
        mock_sock = patch("socket.socket")
        fake_sock = mock_sock.start()
        instance = fake_sock.return_value
        instance.__enter__ = lambda self: self
        instance.__exit__ = lambda self, *a: None
        instance.connect.side_effect = PermissionError("denied")
        try:
            result = migration_run.tools_running(Path("/some/path.sock"))
            assert result is True
        finally:
            mock_sock.stop()

    def test_tools_running_true_for_timeout_error(self) -> None:
        """tools_running is True when connect raises TimeoutError."""
        mock_sock = patch("socket.socket")
        fake_sock = mock_sock.start()
        instance = fake_sock.return_value
        instance.__enter__ = lambda self: self
        instance.__exit__ = lambda self, *a: None
        instance.connect.side_effect = TimeoutError("timed out")
        try:
            result = migration_run.tools_running(Path("/some/path.sock"))
            assert result is True
        finally:
            mock_sock.stop()
