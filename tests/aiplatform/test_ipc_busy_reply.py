"""Tests for the early-close race after a failed send in aiplatform.ipc.call."""

from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import pytest

from aiplatform.ipc import call


@contextmanager
def _fake_socket(recv_chunks: list[bytes]):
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
    def test_one(self, tmp_path: Path, chunks: list[bytes]) -> None:
        """Busy response should be returned even when send fails."""
        with _fake_socket(chunks) as mock:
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
        ],
    )
    def test_two(self, tmp_path: Path, chunks: list[bytes]) -> None:
        """Non-busy responses should raise BrokenPipeError."""
        with _fake_socket(chunks) as mock, pytest.raises(BrokenPipeError):
            call(tmp_path / "example", {"op": "x"})
        mock.assert_called_once()
        mock.return_value.connect.assert_called_once()
        mock.return_value.sendall.assert_called_once()
