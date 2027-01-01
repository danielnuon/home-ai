"""Tests for _bounded_output in aiplatform.operations.mini_macos.

Exercises the pure I/O boundary with an in-process os.pipe() and a stub
object whose stdout is the read side and wait(timeout=...) returns a chosen
int. Uses only unnamed pipes, never an actual process.
"""

import os
import subprocess
import time
from unittest.mock import MagicMock


def _make_stub(stdout_bytes: bytes | None, returncode: int = 0) -> tuple[MagicMock, int]:
    """Build a stub Popen whose stdout reads *stdout_bytes* and wait returns *returncode*."""
    read_fd, write_fd = os.pipe()
    write_end = os.fdopen(write_fd, "wb")
    stub = MagicMock(spec=subprocess.Popen)
    stub.stdout = os.fdopen(read_fd, "rb", closefd=False)
    stub.wait = MagicMock(return_value=returncode)
    write_end.write(stdout_bytes)
    write_end.close()
    return stub, read_fd


def _make_stub_stdout_none() -> MagicMock:
    """Build a stub Popen whose stdout is None."""
    stub = MagicMock(spec=subprocess.Popen)
    stub.stdout = None
    return stub


class TestBoundedOutputExactBound:
    """Test exact response at a bound of 16 bytes."""

    def test_exact_16_bytes_returns_all(self) -> None:
        """Exactly 16 bytes with limit 16 returns the full payload."""
        from aiplatform.operations.mini_macos import _bounded_output

        payload = b"0123456789abcdef"
        stub, read_fd = _make_stub(payload, returncode=0)
        try:
            deadline = time.monotonic() + 10.0
            result = _bounded_output(stub, limit=16, deadline=deadline)
            assert result == payload
        finally:
            stub.stdout.close()
            os.close(read_fd)

    def test_15_bytes_with_limit_16_returns_all(self) -> None:
        """15 bytes with limit 16 returns all 15 bytes."""
        from aiplatform.operations.mini_macos import _bounded_output

        payload = b"0123456789abcde"
        stub, read_fd = _make_stub(payload, returncode=0)
        try:
            deadline = time.monotonic() + 10.0
            result = _bounded_output(stub, limit=16, deadline=deadline)
            assert result == payload
        finally:
            stub.stdout.close()
            os.close(read_fd)


class TestBoundedOutputAboveLimit:
    """Test b"" when data exceeds the limit."""

    def test_20_bytes_with_limit_16_returns_empty(self) -> None:
        """20 bytes with limit 16 returns b""."""
        from aiplatform.operations.mini_macos import _bounded_output

        payload = b"0123456789abcdef0123"
        stub, read_fd = _make_stub(payload, returncode=0)
        try:
            deadline = time.monotonic() + 10.0
            result = _bounded_output(stub, limit=16, deadline=deadline)
            assert result == b""
        finally:
            stub.stdout.close()
            os.close(read_fd)


class TestBoundedOutputNonZeroReturnCode:
    """Test b"" for nonzero return code."""

    def test_nonzero_return_code_returns_empty(self) -> None:
        """A non-zero return code yields b""."""
        from aiplatform.operations.mini_macos import _bounded_output

        payload = b"some output"
        stub, read_fd = _make_stub(payload, returncode=1)
        try:
            deadline = time.monotonic() + 10.0
            result = _bounded_output(stub, limit=16, deadline=deadline)
            assert result == b""
        finally:
            stub.stdout.close()
            os.close(read_fd)


class TestBoundedOutputDeadlinePast:
    """Test b"" on a deadline already in the past."""

    def test_past_deadline_returns_empty(self) -> None:
        """A deadline in the past returns b""."""
        from aiplatform.operations.mini_macos import _bounded_output

        payload = b"some output"
        stub, read_fd = _make_stub(payload, returncode=0)
        try:
            deadline = time.monotonic() - 1.0
            result = _bounded_output(stub, limit=16, deadline=deadline)
            assert result == b""
        finally:
            stub.stdout.close()
            os.close(read_fd)


class TestBoundedOutputStdoutNone:
    """Test b"" if stdout is None."""

    def test_stdout_none_returns_empty(self) -> None:
        """When stdout is None, _bounded_output returns b""."""
        from aiplatform.operations.mini_macos import _bounded_output

        stub = _make_stub_stdout_none()
        deadline = time.monotonic() + 10.0
        result = _bounded_output(stub, limit=16, deadline=deadline)
        assert result == b""
