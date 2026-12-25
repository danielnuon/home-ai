"""Tests for nonblocking read bounds and preserving failures without another send."""

from pathlib import Path
from unittest.mock import patch

import pytest

from aiplatform.ipc import call
from tests.aiplatform.test_ipc_busy_reply import _fake_socket

VALID_REPLY = b'{"ok":false,"error":"busy"}\n'
VALID_REPLY_LEN = len(VALID_REPLY)


class TestNonblockingReadBounds:
    """Verify setblocking(False) is called once before first recv and recv size is bounded."""

    def test_setblocking_called_once_before_first_recv(self, tmp_path: Path) -> None:
        """setblocking(False) must be called exactly once before the first recv."""
        with _fake_socket([VALID_REPLY]) as mock:
            call(tmp_path / "example", {"op": "x"})
        # Inspect method_calls to confirm setblocking(False) before recv
        calls = mock.return_value.method_calls
        setblocking_idx = None
        recv_idx = None
        for i, call_item in enumerate(calls):
            if call_item[0] == "setblocking" and call_item[1] == (False,):
                setblocking_idx = i
            if call_item[0] == "recv":
                recv_idx = i
                break
        assert setblocking_idx is not None, "setblocking(False) was not called"
        assert recv_idx is not None, "recv was not called"
        assert setblocking_idx < recv_idx, "setblocking must precede first recv"

    def test_recv_size_bounded(self, tmp_path: Path) -> None:
        """Each recv must use a strictly positive size <= len(valid_reply)+1."""
        with _fake_socket([VALID_REPLY]) as mock:
            call(tmp_path / "example", {"op": "x"})
        recv_calls = [c for c in mock.return_value.method_calls if c[0] == "recv"]
        for recv_call in recv_calls:
            size = recv_call[1][0]
            assert 0 < size <= VALID_REPLY_LEN + 1, (
                f"recv size {size} not in (0, {VALID_REPLY_LEN + 1}]"
            )

    def test_no_retries_of_sendall(self, tmp_path: Path) -> None:
        """Sendall must be called exactly once (no retries)."""
        with _fake_socket([VALID_REPLY]) as mock:
            call(tmp_path / "example", {"op": "x"})
        assert mock.return_value.sendall.call_count == 1

    def test_no_retries_of_connect(self, tmp_path: Path) -> None:
        """Connect must be called exactly once (no retries)."""
        with _fake_socket([VALID_REPLY]) as mock:
            call(tmp_path / "example", {"op": "x"})
        assert mock.return_value.connect.call_count == 1


class TestBlockingIOErrorPreservation:
    """Test that first recv raising BlockingIOError is handled."""

    def test_first_recv_raises_blocking_io_error(self, tmp_path: Path) -> None:
        """When first recv raises BlockingIOError, preserve the original BrokenPipeError."""
        with patch("aiplatform.ipc.socket.socket") as mock:
            mock.return_value.__enter__ = lambda s: s
            mock.return_value.__exit__ = lambda *a: None
            mock.return_value.sendall.side_effect = BrokenPipeError("early close")
            mock.return_value.recv.side_effect = BlockingIOError("would block")
            with pytest.raises(BrokenPipeError, match="early close"):
                call(tmp_path / "example", {"op": "x"})


class TestSetblockingOSError:
    """Test that setblocking raising OSError preserves the original BrokenPipeError."""

    def test_setblocking_raises_os_error(self, tmp_path: Path) -> None:
        """When setblocking raises OSError, the original BrokenPipeError should be preserved."""
        with patch("aiplatform.ipc.socket.socket") as mock:
            mock.return_value.__enter__ = lambda s: s
            mock.return_value.__exit__ = lambda *a: None
            mock.return_value.sendall.side_effect = BrokenPipeError("early close")
            mock.return_value.recv.side_effect = [VALID_REPLY, b""]

            def failing_setblocking(block: bool) -> None:
                raise OSError("setblocking failed")

            mock.return_value.setblocking = failing_setblocking
            with pytest.raises(BrokenPipeError, match="early close"):
                call(tmp_path / "example", {"op": "x"})


class TestMalformedBusyReply:
    """Test that malformed busy reply preserves the original BrokenPipeError."""

    def test_malformed_busy_preserves_broken_pipe(self, tmp_path: Path) -> None:
        """Malformed busy reply with missing brace should preserve BrokenPipeError."""
        malformed = b'{"ok":false,"error":"busy"\n'
        with _fake_socket([malformed]), pytest.raises(BrokenPipeError, match="early close"):
            call(tmp_path / "example", {"op": "x"})


class TestTimeoutErrorPropagates:
    """Test that sendall TimeoutError propagates directly without recv."""

    def test_sendall_timeout_error_propagates(self, tmp_path: Path) -> None:
        """A sendall TimeoutError propagates directly without recv, even with a fake busy line."""
        with patch("aiplatform.ipc.socket.socket") as mock:
            mock.return_value.__enter__ = lambda s: s
            mock.return_value.__exit__ = lambda *a: None
            mock.return_value.sendall.side_effect = TimeoutError("send timed out")
            mock.return_value.recv.side_effect = [VALID_REPLY, b""]
            with pytest.raises(TimeoutError, match="send timed out"):
                call(tmp_path / "example", {"op": "x"})
            # Verify recv was never called
            mock.return_value.recv.assert_not_called()
