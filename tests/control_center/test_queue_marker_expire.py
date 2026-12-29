"""Tests for queue marker expiration without requiring another write."""

import json
import os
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
    """Fingerprint is stable until the file is touched; overview becomes stale."""
    path = tmp_path / "queue.json"
    data = json.dumps(_export([], counts=_counts(), updated=NOW.isoformat()))
    path.write_text(data)

    queue = FileLocalQueue(path)

    # At NOW: fingerprint is nonempty and repeated calls are identical.
    fp1 = queue.fingerprint()
    assert fp1 != ""
    assert queue.fingerprint() == fp1

    # Advance to NOW + STALE_AFTER: fingerprint unchanged (file not modified).
    Clock._now = NOW + STALE_AFTER
    assert queue.fingerprint() == fp1

    # One second later the file is touched, fingerprint changes.
    os.utime(path)
    fp2 = queue.fingerprint()
    assert fp2 != fp1

    # overview().stale is True because the synthetic clock is past STALE_AFTER.
    assert queue.overview().stale is True

    # A further 10 minutes leaves the expired marker stable.
    Clock._now = NOW + STALE_AFTER + timedelta(minutes=10)
    assert queue.fingerprint() == fp2
    assert queue.overview().stale is True

    # Removing the file yields empty string.
    path.unlink()
    assert queue.fingerprint() == ""
