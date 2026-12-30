"""Tests for recovering a future report when the clock catches up."""

from datetime import UTC, datetime, timedelta
from json import dumps

from control_center.backends.local_queue import FileLocalQueue
from tests.control_center.test_build_totals_export import NOW, _counts, _export

datetime_cls = type(
    "Clock",
    (datetime,),
    {
        "_offset": 0,
        "now": classmethod(
            lambda cls, tz=None: (
                datetime(2026, 12, 10, 19, 0, tzinfo=UTC) + timedelta(minutes=cls._offset)
            )
        ),
    },
)


def test_future_report_becomes_available(tmp_path, monkeypatch):
    """When the queue export has a future updated time, it is stale until the clock catches up."""
    monkeypatch.setattr("control_center.backends.local_queue.datetime", datetime_cls)

    path = tmp_path / "queue.json"
    updated = (NOW + timedelta(minutes=10)).isoformat()
    path.write_text(dumps(_export([], counts=_counts(), updated=updated)))

    queue = FileLocalQueue(path)

    # At NOW the marker is nonempty and stale
    fp1 = queue.fingerprint()
    assert fp1 != ""
    view = queue.overview()
    assert view.stale is True

    # At NOW + 4 minutes the marker is identical (file unchanged) and still stale
    datetime_cls._offset = 4
    fp2 = queue.fingerprint()
    assert fp2 == fp1
    view2 = queue.overview()
    assert view2.stale is True

    # At NOW + 6 minutes the marker changes and is no longer stale
    datetime_cls._offset = 6
    fp3 = queue.fingerprint()
    assert fp3 != fp1
    view3 = queue.overview()
    assert view3.stale is False

    # At NOW + 7 minutes it remains the same
    datetime_cls._offset = 7
    view4 = queue.overview()
    assert view4.stale is False
