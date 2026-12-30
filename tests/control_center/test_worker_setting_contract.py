"""Worker concurrency status fields in the LocalQueueOverview contract."""

from datetime import UTC, datetime

from pydantic import ValidationError

from control_center.contract.local_queue import LocalQueueOverview

SAMPLE_NOW = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)


def _minimal() -> LocalQueueOverview:
    """Return a minimal valid LocalQueueOverview with no worker-setting fields."""
    return LocalQueueOverview(
        available=True,
        problem=None,
        updated=SAMPLE_NOW,
        stale=False,
        counts={"running": 1, "pending": 2},
        tasks=[],
        finished_total=0,
        events=[],
        workers=2,
        activity=[],
        reviews=[],
    )


def test_defaults_are_none() -> None:
    """New optional fields default to None on a minimal object."""
    obj = _minimal()
    assert obj.workers_pinned is None
    assert obj.workers_reason is None
    assert obj.workers_since is None


def test_explicit_false_vs_missing() -> None:
    """Explicit False is distinguishable from missing (None)."""
    obj = _minimal()
    obj.workers_pinned = False
    assert obj.workers_pinned is False

    old = {
        "available": True,
        "problem": None,
        "updated": SAMPLE_NOW.isoformat(),
        "stale": False,
        "counts": {"running": 1},
        "tasks": [],
        "finished_total": 0,
        "events": [],
        "workers": 2,
        "activity": [],
        "reviews": [],
    }
    obj2 = LocalQueueOverview.model_validate(old)
    assert obj2.workers_pinned is None


def test_pinned_with_reason() -> None:
    """workers_pinned True pairs with reason 'pinned'."""
    obj = _minimal()
    obj.workers_pinned = True
    obj.workers_reason = "pinned"
    assert obj.workers_pinned is True
    assert obj.workers_reason == "pinned"


def test_utc_timestamp_round_trip() -> None:
    """UTC timestamp survives model_dump_json and model_validate_json."""
    obj = _minimal()
    obj.workers_since = SAMPLE_NOW
    json_str = obj.model_dump_json()
    restored = LocalQueueOverview.model_validate_json(json_str)
    assert restored.workers_since == SAMPLE_NOW


def test_malformed_timestamp_rejected() -> None:
    """A malformed timestamp string raises on validation."""
    payload = {
        "available": True,
        "problem": None,
        "updated": SAMPLE_NOW.isoformat(),
        "stale": False,
        "counts": {"running": 1},
        "tasks": [],
        "finished_total": 0,
        "events": [],
        "workers": 2,
        "activity": [],
        "reviews": [],
        "workers_since": "not-a-date",
    }
    try:
        LocalQueueOverview.model_validate(payload)
    except ValidationError:
        pass
    else:
        raise AssertionError("expected validation error on bad timestamp")
