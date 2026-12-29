"""Tests for aiplatform.aivault.__main__.history_forever retry loop and redaction."""

import threading
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

from aiplatform.aivault.history import HistoryError


def _make_snap(calls, statuses, stop: threading.Event, max_calls: int | None = None):
    """Create a fake snap callable that records calls and returns chosen statuses.

    Args:
        calls: List to append (root, now) tuples.
        statuses: Return values or exceptions (-1=HistoryError, -2/-3=OSError, 0/1=bool).
        stop: Event to set after max_calls are reached.
        max_calls: Number of snap calls before setting stop; None means set after every call.
    """
    call_index = 0

    def fake_snap(root, now):
        nonlocal call_index
        calls.append((root, now))
        call_index += 1
        if max_calls is None or call_index >= max_calls:
            stop.set()
        status = statuses[call_index - 1] if call_index - 1 < len(statuses) else 0
        if status == -1:
            raise HistoryError("add failed with 128")
        if status == -2:
            raise OSError(2, "No such file or directory: /sentinel/path/alpha")
        if status == -3:
            raise OSError(2, "No such file or directory: /sentinel/path/beta")
        return status == 0

    return fake_snap


class TestHistoryForeverBasic:
    """Tests for the history_forever retry loop."""

    def test_pre_set_stop_calls_nothing(self):
        """A pre-set stop must call nothing."""
        from aiplatform.aivault.__main__ import history_forever

        stop = threading.Event()
        stop.set()
        calls = []
        snap = _make_snap(calls, [], stop=stop)
        history_forever(Path("/tmp/vault"), stop, 0.0, snap=snap)
        assert len(calls) == 0

    def test_successful_snap_then_stop(self):
        """A successful snap followed by stop terminates the loop."""
        from aiplatform.aivault.__main__ import history_forever

        stop = threading.Event()
        calls = []
        snap = _make_snap(calls, [True], stop=stop, max_calls=1)
        history_forever(Path("/tmp/vault"), stop, 0.0, snap=snap)
        assert len(calls) == 1
        assert calls[0][0] == Path("/tmp/vault")
        assert isinstance(calls[0][1], datetime)
        assert calls[0][1].tzinfo is not None

    def test_supplied_root_passed_to_snap(self):
        """All snap calls must receive the supplied root path."""
        from aiplatform.aivault.__main__ import history_forever

        root = Path("/tmp/test_vault_root")
        stop = threading.Event()
        calls = []
        snap = _make_snap(calls, [True, True, True], stop=stop, max_calls=3)
        history_forever(root, stop, 0.0, snap=snap)
        for call_root, _ in calls:
            assert call_root == root

    def test_time_aware_utc(self):
        """All snap calls must receive timezone-aware UTC datetimes."""
        from aiplatform.aivault.__main__ import history_forever

        stop = threading.Event()
        calls = []
        snap = _make_snap(calls, [True], stop=stop, max_calls=1)
        history_forever(Path("/tmp/vault"), stop, 0.0, snap=snap)
        now = calls[0][1]
        assert now.tzinfo is not None
        assert now.tzinfo == UTC


class TestHistoryForeverRedaction:
    """Tests for error redaction in the retry loop."""

    def test_three_identical_history_errors_success_same_error(self):
        """Three identical HistoryError("add failed with 128") failures,
        success, same error again must produce just two matching failure
        records, each without traceback.

        The retry loop deduplicates identical HistoryError messages:
        three failures -> one log line, then success clears the dedup,
        then one more failure -> second log line.
        """
        from aiplatform.aivault.__main__ import history_forever

        stop = threading.Event()
        calls = []
        snap = _make_snap(calls, [-1, -1, -1, True, -1], stop=stop, max_calls=5)

        with patch("aiplatform.aivault.__main__.log") as mock_log:
            history_forever(Path("/tmp/vault"), stop, 0.0, snap=snap)

        error_calls = [c for c in mock_log.error.call_args_list if "failure" in str(c)]
        assert len(error_calls) == 2

        for call in error_calls:
            args = str(call)
            assert "add failed with 128" not in args
            assert "Traceback" not in args

    def test_two_distinct_oserrors_log_one_label(self):
        """Two distinct OSError messages with synthetic sentinel path data
        must log just one OSError label without exception text or traceback.
        """
        from aiplatform.aivault.__main__ import history_forever

        stop = threading.Event()
        calls = []
        snap = _make_snap(calls, [-2, -3], stop=stop, max_calls=2)

        with patch("aiplatform.aivault.__main__.log") as mock_log:
            history_forever(Path("/tmp/vault"), stop, 0.0, snap=snap)

        error_calls = [c for c in mock_log.error.call_args_list if "OSError" in str(c)]
        assert len(error_calls) == 1

        for call in error_calls:
            args = str(call)
            assert "/sentinel/path" not in args
            assert "Traceback" not in args


class TestHistoryForeverEdgeCases:
    """Edge-case tests for history_forever."""

    def test_snap_receives_datetime_not_string(self):
        """Snap must receive a datetime object, not a string."""
        from aiplatform.aivault.__main__ import history_forever

        stop = threading.Event()
        calls = []
        snap = _make_snap(calls, [True], stop=stop, max_calls=1)
        history_forever(Path("/tmp/vault"), stop, 0.0, snap=snap)
        assert isinstance(calls[0][1], datetime)

    def test_very_small_every_still_works(self):
        """every=0 should work (no sleep between passes)."""
        from aiplatform.aivault.__main__ import history_forever

        stop = threading.Event()
        calls = []
        snap = _make_snap(calls, [True, True], stop=stop, max_calls=2)
        history_forever(Path("/tmp/vault"), stop, 0.0, snap=snap)
        assert len(calls) == 2

    def test_history_error_clears_on_success(self):
        """A success must clear the last_error so the same error logs again."""
        from aiplatform.aivault.__main__ import history_forever

        stop = threading.Event()
        calls = []
        snap = _make_snap(calls, [-1, True, -1], stop=stop, max_calls=3)

        with patch("aiplatform.aivault.__main__.log") as mock_log:
            history_forever(Path("/tmp/vault"), stop, 0.0, snap=snap)

        error_calls = [c for c in mock_log.error.call_args_list if "failure" in str(c)]
        assert len(error_calls) == 2


class TestHistoryForeverImports:
    """Verify imports and availability of symbols."""

    def test_history_error_is_runtime_error(self):
        """HistoryError must be a RuntimeError subclass."""
        assert issubclass(HistoryError, RuntimeError)

    def test_history_forever_callable(self):
        """history_forever must be a callable."""
        from aiplatform.aivault.__main__ import history_forever

        assert callable(history_forever)
