"""Tests for queue marker expiration without requiring another write."""

import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from control_center.backends.local_queue import STALE_AFTER, FileLocalQueue
from tests.control_center.test_build_totals_export import NOW, _counts, _export


class Clock(datetime):
    """Synthetic clock backed by a mutable local variable."""

    _now: datetime = NOW

    @classmethod
    def now(cls, tz=None):
        """Return the synthetic current time."""
        return cls._now


@pytest.fixture(autouse=True)
def _patch_datetime(monkeypatch):
    """Replace datetime.now with Clock.now for the duration of the test."""
    monkeypatch.setattr("control_center.backends.local_queue.datetime", Clock)


def test_queue_marker_expires_after_stale_period(tmp_path: Path) -> None:
    """Fingerprint is stable until the clock advances; overview becomes stale."""
    path = tmp_path / "queue.json"
    data = json.dumps(_export([], counts=_counts(), updated=NOW.isoformat()))
    path.write_text(data)

    queue = FileLocalQueue(path)

    # Reset clock to NOW before any fingerprint call.
    Clock._now = NOW

    # At NOW: fingerprint is nonempty and repeated calls are identical.
    fp1 = queue.fingerprint()
    assert fp1 != ""
    assert queue.fingerprint() == fp1

    # Record the file's mtime_ns after the initial write.
    before = path.stat().st_mtime_ns

    # Advance to NOW + STALE_AFTER: fingerprint unchanged (file not modified).
    Clock._now = NOW + STALE_AFTER
    assert queue.fingerprint() == fp1

    # One second later the clock advances; no file write occurs, fingerprint changes.
    Clock._now = NOW + STALE_AFTER + timedelta(seconds=1)
    fp2 = queue.fingerprint()
    assert fp2 != fp1

    # The file's timestamp must remain unchanged (no touch or modification).
    assert path.stat().st_mtime_ns == before

    # overview().stale is True because the synthetic clock is past STALE_AFTER.
    assert queue.overview().stale is True

    # A further 10 minutes leaves the expired marker stable.
    Clock._now = NOW + STALE_AFTER + timedelta(minutes=10)
    assert queue.fingerprint() == fp2
    assert queue.overview().stale is True

    # Removing the file yields empty string.
    path.unlink()
    assert queue.fingerprint() == ""
