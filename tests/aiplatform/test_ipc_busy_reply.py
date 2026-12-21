"""Tests for the early-close race after a failed send in aiplatform.ipc.call."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from aiplatform.ipc import call


@contextmanager
def _fake_socket(recv_chunks: list[bytes | OSError]) -> Iterator[MagicMock]:
    """Yield a fake socket context manager with configured side effects."""
    with patch("aiplatform.ipc.socket.socket") as mock:
        mock.return_value.__enter__ = lambda s: s
        mock.return_value.__exit__ = lambda *a: None
        mock.return_value.sendall.side_effect = BrokenPipeError("early close")
        mock.return_value.recv.side_effect = [*recv_chunks, b""]
        yield mock


class TestEarlyCloseRace:
    """Test the early-close race after a failed send."""

    @pytest.mark.parametrize(
        "chunks",
        [
            [b'{"ok":false,"error":"busy"}\n'],
            [b'{"ok":false,"error":"', b'busy"}\n'],
        ],
    )
    def test_one(self, tmp_path: Path, chunks: Sequence[bytes]) -> None:
        """Busy response should be returned even when send fails."""
        with _fake_socket(list(chunks)) as mock:
            result = call(tmp_path / "example", {"op": "x"})
        assert result == {"ok": False, "error": "busy"}
        mock.assert_called_once()
        mock.return_value.connect.assert_called_once()
        mock.return_value.sendall.assert_called_once()

    @pytest.mark.parametrize(
        "chunks",
        [
            [],
            [b'{"ok":tru'],
            [b"not json\n"],
            [b'{"ok":true}\n'],
            [b'{"ok":false,"error":"other"}\n'],
            [b'{"ok":false,"error":"busy","extra":1}\n'],
            [b'{"ok":0}\n'],
            [b'{"ok":false,"error":"busy"}'],
            [b'{"ok":false,"error":"busy"}\ntrailing'],
            [b'{"ok":0,"error":"busy"}\n'],
            [b'{"ok":false,"error":"bus', ConnectionResetError("reset")],
            [b'{"ok":false,"error":"bus', BlockingIOError("would block")],
        ],
    )
    def test_two(self, tmp_path: Path, chunks: Sequence[bytes | OSError]) -> None:
        """Non-busy responses should raise BrokenPipeError."""
        with _fake_socket(list(chunks)) as mock, pytest.raises(BrokenPipeError) as exc_info:
            call(tmp_path / "example", {"op": "x"})
        assert exc_info.value is mock.return_value.sendall.side_effect
        mock.assert_called_once()
        mock.return_value.connect.assert_called_once()
        mock.return_value.sendall.assert_called_once()

    def test_three_fragments(self, tmp_path: Path) -> None:
        """Three fragments with newline alone last should return busy."""
        chunks: list[bytes] = [b'{"ok":false,"error":"', b'busy"}', b"\n"]
        assert b"".join(chunks) == b'{"ok":false,"error":"busy"}\n'
        with _fake_socket(list(chunks)) as mock:
            result = call(tmp_path / "example", {"op": "x"})
        assert result == {"ok": False, "error": "busy"}
        mock.assert_called_once()
        mock.return_value.connect.assert_called_once()
        mock.return_value.sendall.assert_called_once()
