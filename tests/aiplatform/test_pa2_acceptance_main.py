"""Tests for the main function in the Phase 2 acceptance check (spec v2 10, pa2)."""

import sys
from io import StringIO
from pathlib import Path
from unittest.mock import MagicMock, patch

from aiplatform.vault import acceptance


class FakeCheck:
    """A fake Check for testing main's output."""

    def __init__(self, name: str, ok: bool, detail: str = "") -> None:
        """A fake check."""
        self.name = name
        self.ok = ok
        self.detail = detail


def test_two_passing_checks_one_with_detail() -> None:
    """Two passing checks, one with a detail: returns 0 and prints exactly."""
    checks = [
        FakeCheck("edit shows", True, "2.1 s"),
        FakeCheck("delete shows", True),
    ]
    buf = StringIO()
    with (
        patch.object(acceptance, "run", return_value=checks),
        patch.object(acceptance, "os", geteuid=MagicMock(return_value=1000)),
        patch.object(acceptance.client, "AivaultClient"),
        patch.object(sys, "stdout", buf),
    ):
        result = acceptance.main([])
        assert result == 0
        assert buf.getvalue() == "PASS  edit shows (2.1 s)\nPASS  delete shows\n"


def test_one_failing_check() -> None:
    """One failing check: returns 1 and its line starts with FAIL  ."""
    checks = [
        FakeCheck("edit shows", False, "unavailable"),
    ]
    buf = StringIO()
    with (
        patch.object(acceptance, "run", return_value=checks),
        patch.object(acceptance, "os", geteuid=MagicMock(return_value=1000)),
        patch.object(acceptance.client, "AivaultClient"),
        patch.object(sys, "stdout", buf),
    ):
        result = acceptance.main([])
        assert result == 1
        first_line = buf.getvalue().strip().split("\n")[0]
        assert first_line.startswith("FAIL  ")


def test_geteuid_of_zero() -> None:
    """geteuid of 0: returns 1 and run is not called."""
    buf = StringIO()
    err = StringIO()
    with (
        patch.object(acceptance, "os", geteuid=MagicMock(return_value=0)),
        patch.object(acceptance, "run") as mock_run,
        patch.object(sys, "stdout", buf),
        patch.object(sys, "stderr", err),
    ):
        result = acceptance.main([])
        assert result == 1
        assert mock_run.call_count == 0
        assert err.getvalue() == "Run this as the Owner, not with sudo.\n"


def test_run_permission_error() -> None:
    """run raising PermissionError("secret"): returns 1, stderr has PermissionError and not secret."""
    err = StringIO()
    with (
        patch.object(
            acceptance,
            "run",
            side_effect=PermissionError("secret"),
        ),
        patch.object(acceptance, "os", geteuid=MagicMock(return_value=1000)),
        patch.object(acceptance.client, "AivaultClient"),
        patch.object(sys, "stderr", err),
    ):
        result = acceptance.main([])
        assert result == 1
        stderr_text = err.getvalue()
        assert "PermissionError" in stderr_text
        assert "secret" not in stderr_text


def test_root_and_socket_reach_run() -> None:
    """--root and --socket reach run; two calls use different tokens of 16 characters."""
    captured_args: dict[str, object] = {}

    def capture_run(vault, root, token, *, clock, sleep):
        captured_args["root"] = root
        captured_args["socket"] = vault
        captured_args["token"] = token
        return []

    with (
        patch.object(acceptance, "run", side_effect=capture_run),
        patch.object(acceptance, "os", geteuid=MagicMock(return_value=1000)),
        patch.object(acceptance.client, "AivaultClient") as MockClient,
        patch.object(sys, "stdout", StringIO()),
    ):
        root_path = "/custom/root"
        socket_path = "/custom/socket"
        MockClient.return_value = MagicMock()
        acceptance.main(["--root", root_path, "--socket", socket_path])
        assert captured_args["root"] == Path(root_path)
        assert captured_args["socket"] == MockClient.return_value

    # Second call with different tokens
    captured_args2: dict[str, object] = {}

    def capture_run2(vault, root, token, *, clock, sleep):
        captured_args2["token"] = token
        return []

    with (
        patch.object(acceptance, "run", side_effect=capture_run2),
        patch.object(acceptance, "os", geteuid=MagicMock(return_value=1000)),
        patch.object(acceptance.client, "AivaultClient"),
        patch.object(sys, "stdout", StringIO()),
    ):
        acceptance.main([])
        assert len(captured_args2["token"]) == 16

    with (
        patch.object(acceptance, "run", side_effect=capture_run2),
        patch.object(acceptance, "os", geteuid=MagicMock(return_value=1000)),
        patch.object(acceptance.client, "AivaultClient"),
        patch.object(sys, "stdout", StringIO()),
    ):
        acceptance.main([])
        assert len(captured_args2["token"]) == 16
        assert captured_args2["token"] != captured_args.get("token", "")
