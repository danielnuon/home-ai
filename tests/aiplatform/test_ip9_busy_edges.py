"""Tests for busy-edge cases in aiplatform.ipc.call."""

from pathlib import Path
from unittest.mock import patch

import pytest

from aiplatform.ipc import call
from tests.aiplatform.test_ipc_busy_reply import _fake_socket


class TestSetblockingOSError:
    """setblocking raising OSError: call raises the original BrokenPipeError, recv not called."""

    def test_setblocking_raises_oserror(self, tmp_path: Path) -> None:
        """When setblocking raises OSError, the original BrokenPipeError propagates."""
        original_error = BrokenPipeError("early close")

        with patch("aiplatform.ipc.socket.socket") as mock:
            mock.return_value.__enter__ = lambda s: s
            mock.return_value.__exit__ = lambda *a: None
            mock.return_value.setblocking.side_effect = OSError("setblocking failed")
            mock.return_value.sendall.side_effect = original_error
            mock.return_value.recv.side_effect = [b'{"ok":false,"error":"busy"}\n']

            with pytest.raises(BrokenPipeError) as exc_info:
                call(tmp_path / "example", {"op": "x"})
            assert exc_info.value is original_error
            # recv should not have been called
            mock.return_value.recv.assert_not_called()


class TestSetblockingCalledOnce:
    """setblocking is called once, with False, before the first recv."""

    def test_setblocking_called_once_before_recv(self, tmp_path: Path) -> None:
        """Verify setblocking(False) is called once before any recv."""
        with _fake_socket([b'{"ok":false,"error":"busy"}\n']) as mock:
            call(tmp_path / "example", {"op": "x"})

        calls = mock.return_value.mock_calls
        # Find the setblocking call
        setblocking_calls = [c for c in calls if c[0] == "setblocking"]
        assert len(setblocking_calls) == 1
        assert setblocking_calls[0] == ("setblocking", (False,), {})

        # Find the first recv call
        recv_calls = [c for c in calls if c[0] == "recv"]
        assert len(recv_calls) >= 1

        # setblocking must come before first recv
        setblocking_idx = calls.index(setblocking_calls[0])
        first_recv_idx = calls.index(recv_calls[0])
        assert setblocking_idx < first_recv_idx


class TestSendallConnectionResetError:
    """sendall raising ConnectionResetError with/without busy line."""

    def test_connectionreset_with_busy_line(self, tmp_path: Path) -> None:
        """ConnectionResetError with busy line waiting returns busy."""
        with _fake_socket([b'{"ok":false,"error":"busy"}\n']) as mock:
            # Override the default BrokenPipeError with ConnectionResetError
            mock.return_value.sendall.side_effect = ConnectionResetError("reset")
            result = call(tmp_path / "example", {"op": "x"})
        assert result == {"ok": False, "error": "busy"}

    def test_connectionreset_no_busy_line(self, tmp_path: Path) -> None:
        """ConnectionResetError with no line waiting raises that same error."""
        original_error = ConnectionResetError("reset")

        with patch("aiplatform.ipc.socket.socket") as mock:
            mock.return_value.__enter__ = lambda s: s
            mock.return_value.__exit__ = lambda *a: None
            mock.return_value.sendall.side_effect = original_error
            mock.return_value.recv.side_effect = [b'{"ok":true}\n']

            with pytest.raises(ConnectionResetError) as exc_info:
                call(tmp_path / "example", {"op": "x"})
            assert exc_info.value is original_error


class TestSendallTimeoutError:
    """sendall raising TimeoutError with busy line waiting: TimeoutError, recv not called."""

    def test_timeouterror_with_busy_line(self, tmp_path: Path) -> None:
        """TimeoutError propagates even when busy line is waiting."""
        original_error = TimeoutError("timed out")

        with patch("aiplatform.ipc.socket.socket") as mock:
            mock.return_value.__enter__ = lambda s: s
            mock.return_value.__exit__ = lambda *a: None
            mock.return_value.sendall.side_effect = original_error
            mock.return_value.recv.side_effect = [b'{"ok":false,"error":"busy"}\n']

            with pytest.raises(TimeoutError) as exc_info:
                call(tmp_path / "example", {"op": "x"})
            assert exc_info.value is original_error
            # recv should not have been called
            mock.return_value.recv.assert_not_called()
