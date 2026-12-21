"""Tests for call() when a daemon closes before a client sends a busy reply."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from aiplatform.ipc import call


def _make_mock_socket(reply_chunks: list[bytes]) -> MagicMock:
    """Build a MagicMock socket that yields *reply_chunks* on recv, then b''.

    The socket is used as a context manager.  sendall is recorded but never
    raises.  recv returns each chunk in order and finally b''.
    """
    sock = MagicMock()
    sock.__enter__ = MagicMock(return_value=sock)
    sock.__exit__ = MagicMock(return_value=False)
    sock.sendall = MagicMock()
    idx = 0

    def recv(_size: int = 65536) -> bytes:
        nonlocal idx
        if idx < len(reply_chunks):
            result = reply_chunks[idx]
            idx += 1
            return result
        return b""

    sock.recv = MagicMock(side_effect=recv)
    return sock


def _make_mock_socket_broken_pipe() -> MagicMock:
    """Build a MagicMock socket that raises BrokenPipeError on sendall.

    recv yields the busy reply then b''.
    """
    sock = MagicMock()
    sock.__enter__ = MagicMock(return_value=sock)
    sock.__exit__ = MagicMock(return_value=False)

    def sendall(data: bytes) -> None:
        raise BrokenPipeError("daemon closed")

    sock.sendall = MagicMock(side_effect=sendall)
    busy = b'{"ok":false,"error":"busy"}\n'
    sock.recv = MagicMock(side_effect=[busy, b""])
    return sock


class TestBusyReplySuccess:
    """call() returns the busy reply when the daemon sends it."""

    def test_single_chunk_busy_reply(self, tmp_path: Path) -> None:
        """A single recv chunk with the busy reply is returned."""
        busy = b'{"ok":false,"error":"busy"}\n'
        mock_sock = _make_mock_socket([busy])
        with patch("aiplatform.ipc.socket.socket", return_value=mock_sock):
            result = call(tmp_path / "example", {"op": "x"})
        assert result == {"ok": False, "error": "busy"}
        mock_sock.sendall.assert_called_once()
        mock_sock.recv.assert_called()

    def test_two_chunk_busy_reply(self, tmp_path: Path) -> None:
        """The busy reply split across two recv chunks is returned."""
        busy = b'{"ok":false,"error":"busy"}\n'
        mid = len(busy) // 2
        mock_sock = _make_mock_socket([busy[:mid], busy[mid:]])
        with patch("aiplatform.ipc.socket.socket", return_value=mock_sock):
            result = call(tmp_path / "example", {"op": "x"})
        assert result == {"ok": False, "error": "busy"}
        mock_sock.sendall.assert_called_once()

    def test_sendall_called_exactly_once(self, tmp_path: Path) -> None:
        """Sendall is called exactly once with the request."""
        busy = b'{"ok":false,"error":"busy"}\n'
        mock_sock = _make_mock_socket([busy])
        with patch("aiplatform.ipc.socket.socket", return_value=mock_sock):
            call(tmp_path / "example", {"op": "x"})
        assert mock_sock.sendall.call_count == 1

    def test_no_second_connection(self, tmp_path: Path) -> None:
        """socket.socket is instantiated exactly once."""
        busy = b'{"ok":false,"error":"busy"}\n'
        mock_sock = _make_mock_socket([busy])
        with patch("aiplatform.ipc.socket.socket", return_value=mock_sock):
            call(tmp_path / "example", {"op": "x"})
        assert mock_sock.__enter__.call_count == 1


class TestBrokenPipeBeforeSend:
    """call() raises OSError when sendall fails with BrokenPipeError."""

    def test_broken_pipe_raises_oserror(self, tmp_path: Path) -> None:
        """BrokenPipeError on sendall becomes OSError."""
        mock_sock = _make_mock_socket_broken_pipe()
        with (
            patch("aiplatform.ipc.socket.socket", return_value=mock_sock),
            pytest.raises(OSError),
        ):
            call(tmp_path / "example", {"op": "x"})

    def test_broken_pipe_no_successful_result(self, tmp_path: Path) -> None:
        """No successful result is returned on BrokenPipeError."""
        mock_sock = _make_mock_socket_broken_pipe()
        with patch("aiplatform.ipc.socket.socket", return_value=mock_sock):
            try:
                call(tmp_path / "example", {"op": "x"})
            except OSError:
                pass
            else:
                raise AssertionError("expected OSError")


class TestEmptyReply:
    """call() raises OSError when the daemon sends no data."""

    def test_empty_recv(self, tmp_path: Path) -> None:
        """Empty recv yields ConnectionError (subclass of OSError)."""
        mock_sock = _make_mock_socket([b""])
        with (
            patch("aiplatform.ipc.socket.socket", return_value=mock_sock),
            pytest.raises(OSError),
        ):
            call(tmp_path / "example", {"op": "x"})

    def test_missing_newline_before_eof(self, tmp_path: Path) -> None:
        """Reply without trailing newline before EOF raises OSError."""
        mock_sock = _make_mock_socket([b'{"ok":false,"error":"busy"}'])
        with (
            patch("aiplatform.ipc.socket.socket", return_value=mock_sock),
            pytest.raises(OSError),
        ):
            call(tmp_path / "example", {"op": "x"})


class TestInvalidReply:
    """call() raises OSError for invalid reply formats."""

    def test_invalid_json(self, tmp_path: Path) -> None:
        """Non-JSON reply raises OSError."""
        mock_sock = _make_mock_socket([b"not json\n"])
        with (
            patch("aiplatform.ipc.socket.socket", return_value=mock_sock),
            pytest.raises(OSError),
        ):
            call(tmp_path / "example", {"op": "x"})

    def test_success_reply(self, tmp_path: Path) -> None:
        """A success reply (ok=True) raises OSError."""
        mock_sock = _make_mock_socket([b'{"ok":true}\n'])
        with (
            patch("aiplatform.ipc.socket.socket", return_value=mock_sock),
            pytest.raises(OSError),
        ):
            call(tmp_path / "example", {"op": "x"})

    def test_error_other_than_busy(self, tmp_path: Path) -> None:
        """An error other than 'busy' raises OSError."""
        mock_sock = _make_mock_socket([b'{"ok":false,"error":"timeout"}\n'])
        with (
            patch("aiplatform.ipc.socket.socket", return_value=mock_sock),
            pytest.raises(OSError),
        ):
            call(tmp_path / "example", {"op": "x"})

    def test_busy_with_extra_fields(self, tmp_path: Path) -> None:
        """A busy reply with extra fields raises OSError."""
        mock_sock = _make_mock_socket([b'{"ok":false,"error":"busy","extra":"x"}\n'])
        with (
            patch("aiplatform.ipc.socket.socket", return_value=mock_sock),
            pytest.raises(OSError),
        ):
            call(tmp_path / "example", {"op": "x"})

    def test_busy_ok_is_zero(self, tmp_path: Path) -> None:
        """A busy reply with ok=0 (not False) raises OSError."""
        mock_sock = _make_mock_socket([b'{"ok":0,"error":"busy"}\n'])
        with (
            patch("aiplatform.ipc.socket.socket", return_value=mock_sock),
            pytest.raises(OSError),
        ):
            call(tmp_path / "example", {"op": "x"})


class TestConnectionResetAfterReply:
    """recv may raise ConnectionResetError after the reply is complete."""

    def test_connection_reset_after_reply(self, tmp_path: Path) -> None:
        """ConnectionResetError after the busy reply is returned."""
        busy = b'{"ok":false,"error":"busy"}\n'
        mock_sock = MagicMock()
        mock_sock.__enter__ = MagicMock(return_value=mock_sock)
        mock_sock.__exit__ = MagicMock(return_value=False)
        mock_sock.sendall = MagicMock()
        mock_sock.recv = MagicMock(side_effect=[busy, ConnectionResetError("reset")])
        with patch("aiplatform.ipc.socket.socket", return_value=mock_sock):
            result = call(tmp_path / "example", {"op": "x"})
        assert result == {"ok": False, "error": "busy"}
        mock_sock.sendall.assert_called_once()
