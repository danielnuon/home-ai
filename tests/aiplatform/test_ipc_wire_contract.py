"""Tests for the exact serialized request and remaining receive allowance in aiplatform.ipc.call."""

import json
from pathlib import Path

import pytest

from aiplatform.ipc import call
from tests.aiplatform.test_ipc_busy_reply import _fake_socket

busy = b'{"ok":false,"error":"busy"}\n'
request = {"op": "observe", "value": 27}
expected_wire = json.dumps(request, separators=(",", ":")).encode() + b"\n"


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
        recv_chunks = [busy + b"x"]
        with _fake_socket(recv_chunks) as mock, pytest.raises(BrokenPipeError):
            call(tmp_path / "example", request)
        mock.return_value.sendall.assert_called_once_with(expected_wire)
