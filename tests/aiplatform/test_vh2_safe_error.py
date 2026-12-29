"""Tests that history_forever never leaks failure details into logs.

Each test injects a fake snap that raises an exception, sets stop before
raising so only one iteration runs, and verifies the log contains only a
fixed failure message with no marker, path or newline from the exception.
"""

import threading
from pathlib import Path

import pytest

from aiplatform.aivault import __main__ as vault_app
from aiplatform.aivault.history import HistoryError


def _make_snap(raise_exc: Exception) -> callable:
    """Return a fake snap that raises the given exception immediately."""

    def snap() -> None:
        raise raise_exc

    return snap


def _untrusted_history_error() -> HistoryError:
    """A HistoryError whose message contains a made-up path, newline and title."""
    msg = "snapshot failed\n/Users/owner/Vault/public/notes/secret.md\nSECRET_TITLE"
    return HistoryError(msg)


def _untrusted_runtime_error() -> RuntimeError:
    """A RuntimeError whose message contains the same untrusted details."""
    msg = "snapshot failed\n/Users/owner/Vault/public/notes/secret.md\nSECRET_TITLE"
    return RuntimeError(msg)


class TestHistoryForeverHistoryError:
    """history_forever handles HistoryError without leaking exception details."""

    def test_history_error_logged_without_details(self, caplog: pytest.LogCaptureFixture) -> None:
        """HistoryError raises once; stop is set; log has fixed message only."""
        snap = _make_snap(_untrusted_history_error())
        stop = threading.Event()

        # Set stop before the first iteration so history_forever returns quickly.
        stop.set()

        with caplog.at_level("ERROR", logger="aiplatform.aivault"):
            vault_app.history_forever(Path("/tmp"), snap, stop, every=0)

        assert len(caplog.records) == 1
        record = caplog.records[0]
        assert "history pass failed" in record.message
        # The log must NOT contain the untrusted path
        assert "/Users/owner/Vault/public/notes/secret.md" not in record.message
        # The log must NOT contain the newline from the exception
        assert "\n" not in record.message
        # The log must NOT contain the pretend title
        assert "SECRET_TITLE" not in record.message


class TestHistoryForeverRuntimeError:
    """history_forever handles RuntimeError without leaking exception details."""

    def test_runtime_error_logged_without_details(self, caplog: pytest.LogCaptureFixture) -> None:
        """RuntimeError raises once; stop is set; log has fixed message only."""
        snap = _make_snap(_untrusted_runtime_error())
        stop = threading.Event()

        stop.set()

        with caplog.at_level("ERROR", logger="aiplatform.aivault"):
            vault_app.history_forever(Path("/tmp"), snap, stop, every=0)

        assert len(caplog.records) == 1
        record = caplog.records[0]
        assert "history pass failed" in record.message
        # The log must NOT contain the untrusted path
        assert "/Users/owner/Vault/public/notes/secret.md" not in record.message
        # The log must NOT contain the newline from the exception
        assert "\n" not in record.message
        # The log must NOT contain the pretend title
        assert "SECRET_TITLE" not in record.message


class TestHistoryForeverValidStatus:
    """Valid operation and status strings may be logged exactly."""

    def test_valid_status_message_allowed(self, caplog: pytest.LogCaptureFixture) -> None:
        """HistoryError('diff failed with status 128') is logged as-is."""
        snap = _make_snap(HistoryError("diff failed with status 128"))
        stop = threading.Event()
        stop.set()

        with caplog.at_level("ERROR", logger="aiplatform.aivault"):
            vault_app.history_forever(Path("/tmp"), snap, stop, every=0)

        assert len(caplog.records) == 1
        record = caplog.records[0]
        # Status strings are allowed to appear in the log
        assert "diff failed with status 128" in record.message
