"""Tests for the exact serialized request and remaining receive allowance in aiplatform.ipc.call."""

import json
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch as _patch

import pytest

from aiplatform.ipc import call

busy = b'{"ok":false,"error":"busy"}\n'
request = {"op": "observe", "value": 27}
expected_wire = json.dumps(request, separators=(",", ":")).encode() + b"\n"


@contextmanager
def _fake_socket(recv_chunks: list[bytes]):
    """Yield a fake socket context manager with configured side effects."""
    with _patch("aiplatform.ipc.socket.socket") as mock:
        mock.return_value.__enter__ = lambda s: s
        mock.return_value.__exit__ = lambda *a: None
        mock.return_value.recv.side_effect = [*recv_chunks, b""]
        yield mock


class TestWireContract:
    """Verify exact serialized request and receive allowance tracking."""

    @pytest.mark.parametrize(
        "split",
        [
            1,
            7,
            len(busy) - 1,
        ],
    )
    def test_busy_refusal_sends_exact_request(self, tmp_path: Path, split: int) -> None:
        """A busy refusal must issue one sendall with the exact compact request."""
        recv_chunks = [busy[:split], busy[split:]]
        with _fake_socket(recv_chunks) as mock:
            result = call(tmp_path / "example", request)
        assert result == {"ok": False, "error": "busy"}
        mock.return_value.sendall.assert_called_once_with(expected_wire)
        from unittest.mock import call as _call

        assert mock.return_value.recv.call_args_list == [
            _call(len(busy) + 1),
            _call(len(busy) - split + 1),
        ]

    def test_trailing_bytes_propagate_broken_pipe(self, tmp_path: Path) -> None:
        """Trailing bytes after busy must propagate BrokenPipeError without another send."""
        recv_chunks = [busy, b"trailing"]
        with _fake_socket(recv_chunks) as mock, pytest.raises(BrokenPipeError):
            call(tmp_path / "example", request)
        mock.return_value.sendall.assert_called_once_with(expected_wire)
